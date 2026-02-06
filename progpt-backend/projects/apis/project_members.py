import traceback
from rest_framework.views import APIView
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from projects.models import ProjectMember, Project, EventLog
from accounts.models import (
    OrganizationMember,
    InvitationToken,
    Organization,
    Profile,
    OrganizationEventLog,
)
from projects.serializers import ProfileModelAllSerializer
from django.contrib.auth.models import User
from django.db.models import Q
from django.db import transaction
from progpt_backend.aws import S3
from progpt_backend.emails import SendUserEmail, SendUserEmailTomember, send_project_added_notification, DomainException
from projects.swagger import (
    post_add_member_to_project_schema,
    get_project_member_schema,
    patch_project_member_schema,
    post_add_members_to_multiple_projects_schema,
    delete_project_member_schema,
    post_member_to_projects_from_org,
)
from projects.serializers import (
    ProjectMemberSerializer,
    AddMembersToMultipleProjectsSerializer,
    AddMembersToProjectSerializer,
    AddMemberToProjectsSerializer,
)
from progpt_backend.utils import log_event, organization_log_event, get_response_messages, build_frontend_url
from progpt_backend.custom_permissions import IsMainPlatformUser
from django.conf import settings
import secrets
import string
from django.contrib.auth.hashers import make_password


s3_instance = S3()

MESSAGES = get_response_messages()


class ProjectMemberView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_project_member_schema
    def get(self, request, project_id):
        try:
            is_user_authorized = ProjectMember.objects.filter(
                project_id=project_id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.ORG_OWNER,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()
            project_instance = Project.objects.get(id=project_id)
            project_members = ProjectMember.objects.filter(
                project_id=project_id,
            )
            available_members = project_members.count()
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'error': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                billing_instance = Profile.objects.select_related('subscription').get(id=request.user.profile.last_selected_organization.owner)
            else:
                billing_instance = Profile.objects.get(id=project_instance.organization.owner)
            # plan_id = getattr(billing_instance, 'subscription', None)
            plan_id = billing_instance.subscription.plan_name
            max_members = billing_instance.subscription.allowed_no_of_members if billing_instance.subscription else 0

            pending_org_member_admin_and_owner = OrganizationMember.objects.filter(
                organization_id=project_instance.organization.id,
                role__in=[
                    OrganizationMember.ADMIN,
                    OrganizationMember.OWNER,
                ],
                invitation_accepted=False,
            ).count()
            remaining_to_add_members = (max_members - project_members.count()) - pending_org_member_admin_and_owner
            organization_members = OrganizationMember.objects.filter(organization_id=project_instance.organization.id, invitation_accepted=True)
            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )
            search_name = request.query_params.get('search_name', '')
            role_filter = request.query_params.get('role', '')

            if search_name:
                project_members = project_members.filter(Q(user__user__first_name__icontains=search_name) | Q(email__icontains=search_name) | Q(role__icontains=search_name))

            if role_filter:
                project_members = project_members.filter(role=role_filter)
            members_list = []
            for member in project_members:
                user_instance = member.user
                profile_path, profile_data = '', None
                if user_instance:
                    profile_data = ProfileModelAllSerializer(user_instance).data
                    profile_img = profile_data.get('profile_image_url', None)
                    if profile_img:
                        profile_path = s3_instance.presigned_url(profile_img, 'profile', '', '')
                    else:
                        profile_path = ''

                members_list.append(
                    {
                        'member_id': member.id,
                        'name': member.user.user.first_name if member.user else member.email,
                        'email': member.user.user.email if member.user else member.email,
                        'role': member.role,
                        'request_accepted': member.invitation_accepted,
                        'profile_path': profile_path if user_instance else '',
                        'is_active': (profile_data.get('is_active', False) if profile_data else False),
                    }
                )

            members_list.sort(
                key=lambda member: (
                    member['email'] != request.user.email,
                    {
                        ProjectMember.ORG_OWNER: 0,
                        ProjectMember.ORG_ADMIN: 1,
                        ProjectMember.PROJECT_ADMIN: 2,
                        ProjectMember.PROJECT_USER: 3,
                        None: 4,
                    }.get(member['role'], 5),
                )
            )
            non_project_members_list = []
            project_member_ids = {member.email for member in project_members}
            for org_member in organization_members:
                if org_member.email not in project_member_ids:
                    user_instance = org_member.user
                    if user_instance:
                        profile_data = ProfileModelAllSerializer(user_instance).data
                        profile_img = profile_data.get('profile_image_url', None)
                        if profile_img:
                            profile_path = s3_instance.presigned_url(profile_img, 'profile', '', '')
                        else:
                            profile_path = ''
                    non_project_members_list.append(
                        {
                            'name': (org_member.user.user.first_name if org_member.user else org_member.email),
                            'email': (org_member.user.user.email if org_member.user else org_member.email),
                            'role': org_member.role,
                            'profile_path': profile_path,
                            'is_active': profile_data.get('is_active'),
                        }
                    )
            return Response(
                {
                    'project_members': members_list,
                    'non_project_members': non_project_members_list,
                    'remaining_to_add_members': remaining_to_add_members,
                    'available_members': available_members,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {'error': f'Something went wrong {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @patch_project_member_schema
    def patch(self, request, project_id):
        try:
            project_member = ProjectMember.objects.filter(
                project_id=project_id,
                user=request.user.profile,
                invitation_accepted=True,
            ).first()

            if not project_member:
                return Response(
                    {'error': MESSAGES['error.agent.not_member']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Check if the user has permissions to update roles
            if project_member.role not in [
                ProjectMember.ORG_OWNER,
                ProjectMember.ORG_ADMIN,
                ProjectMember.PROJECT_ADMIN,
            ]:
                return Response(
                    {'error': 'You do not have permission to update member roles.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Get the target member to update
            member_id = request.data.get('member_id')
            member_to_update = ProjectMember.objects.filter(id=member_id, project_id=project_id).first()

            if not member_to_update:
                return Response(
                    {'error': MESSAGES['error.agent.member_not_found']},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Serialize and validate the new role data
            serializer = ProjectMemberSerializer(member_to_update, data=request.data, partial=True)
            if serializer.is_valid():
                member_to_update.role = serializer.validated_data.get('role', member_to_update.role)
                member_to_update.save()
                log_event(
                    project=project_member.project,
                    event_type=EventLog.UPDATED,
                    user=project_member.user.user,
                    message=f'The role of {member_to_update.user.user.first_name} {member_to_update.user.user.last_name} has been updated  ',
                )

                return Response(
                    {'message': 'Member role updated successfully.'},
                    status=status.HTTP_200_OK,
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            # print(traceback.format_exc())
            return Response(
                {'error': f'Something went wrong: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class DeleteProjectMemberAPI(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @delete_project_member_schema
    def delete(self, request, org_id, project_id, member_id):
        try:
            request_user = User.objects.get(email=request.user.email)
            is_user_authorized = ProjectMember.objects.filter(
                project_id=project_id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.ORG_OWNER,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )
            # Fetch the organization and project
            organization = Organization.objects.get(id=org_id)
            project = Project.objects.get(id=project_id)

            # Check if the user is part of the organization and has sufficient permissions
            is_user_authorized = OrganizationMember.objects.filter(
                organization=organization,
                user=request.user.profile,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()

            # Fetch the project member to delete
            member_to_delete = ProjectMember.objects.filter(id=member_id, project=project).first()
            invitation_token = InvitationToken.objects.filter(project_member_id=member_to_delete.id)
            if invitation_token and invitation_token.first().organization_member_id:
                OrganizationMember.objects.filter(id=invitation_token.first().organization_member_id, invitation_accepted=False).delete()
            invitation_token.delete()

            if is_user_authorized:
                member_to_delete.delete()
                if member_to_delete.invitation_accepted:
                    log_event(
                        project=project,
                        event_type=EventLog.DELETED,
                        user=request_user,
                        message=f'{member_to_delete.user.user.first_name} {member_to_delete.user.user.last_name} has been removed ',
                    )
                return Response(
                    {'message': MESSAGES['succes.agent_deleted']},
                    status=status.HTTP_200_OK,
                )

            if not member_to_delete:
                return Response(
                    {'error': MESSAGES['error.agent.member_not_found']},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Fetch the requesting user's project membership
            user_project_member = ProjectMember.objects.filter(
                project=project,
                user=request.user.profile,
                role__in=[ProjectMember.PROJECT_ADMIN],
            ).first()

            if not user_project_member:
                return Response(
                    {'error': MESSAGES['error.agent.member_delete_permission']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Delete the member from the project
            member_to_delete.delete()
            if member_to_delete.invitation_accepted:
                log_event(
                    project=member_to_delete.project,
                    event_type=EventLog.DELETED,
                    user=request_user,
                    message=f'{member_to_delete.user.user.first_name} {member_to_delete.user.user.last_name} has been removed ',
                )

            return Response(
                {'message': 'Agent member deleted successfully'},
                status=status.HTTP_200_OK,
            )

        except Organization.DoesNotExist:
            return Response(
                {'error': 'Organization not found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Project.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent_not_exist']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {'error': f'Something went wrong: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AddMemberToProject(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request, organization_id, project_id):
        try:
            if not Project.objects.filter(id=project_id, organization_id=organization_id).exists():
                return Response(
                    {'error': 'Project not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            is_user_authorized = ProjectMember.objects.filter(
                organization_id=organization_id,
                project_id=project_id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_OWNER,
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()

            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            name = request.query_params.get('name', '')
            email = request.query_params.get('email', '')

            org_members = OrganizationMember.objects.filter(
                organization_id=organization_id,
                invitation_accepted=True,
            ).select_related('user')

            if name:
                org_members = org_members.filter(Q(user__user__first_name__icontains=name) | Q(user__user__last_name__icontains=name))
            if email:
                org_members = org_members.filter(Q(user__user__email__icontains=email))

            # Exclude members already in project
            project_member_emails = ProjectMember.objects.filter(project_id=project_id).values_list('email', flat=True)

            org_members = org_members.exclude(email__in=project_member_emails)

            members_list = []
            for member in org_members:
                profile_path = ''
                if member.user:
                    profile_data = ProfileModelAllSerializer(member.user).data
                    profile_img = profile_data.get('profile_image_url', None)
                    if profile_img:
                        profile_path = s3_instance.presigned_url(profile_img, 'profile', '', '')

                members_list.append(
                    {
                        'name': member.user.user.first_name if member.user else member.email,
                        'email': member.user.user.email if member.user else member.email,
                        'role': member.role,
                        'profile_path': profile_path,
                    }
                )

            return Response({'members': members_list}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {'error': f'Something went wrong: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def add_member_to_project(self, request, project_id, organization_id, email, role, organization_instance, name=''):
        try:
            with transaction.atomic():
                existing_user_profile = Profile.objects.filter(user__email=email).first()
                if existing_user_profile:
                    project_member, created = ProjectMember.objects.get_or_create(
                        project_id=project_id,
                        user=existing_user_profile,
                        organization_id=organization_id,
                        role=role,
                    )
                    # existing_org_member = OrganizationMember.objects.filter(
                    #     organization_id=organization_id,
                    #     user=existing_user_profile,
                    #     invitation_accepted=True,
                    # ).first()
                    organization_member, created = OrganizationMember.objects.get_or_create(
                        organization_id=organization_id,
                        user=existing_user_profile,
                        defaults={'role': OrganizationMember.END_USER if role == ProjectMember.END_USER else OrganizationMember.USER},
                    )

                    # organization_member = None
                    # if not existing_org_member:
                    #     organization_member, created = OrganizationMember.objects.get_or_create(
                    #         organization_id=organization_id,
                    #         role=OrganizationMember.USER,
                    #         user=existing_user_profile,
                    #     )
                    try:
                        invitation_token = InvitationToken.objects.get(
                            project_member_id=project_member.id,
                            organization_member_id=organization_member.id,
                        )
                    except InvitationToken.DoesNotExist:
                        invitation_token = InvitationToken.objects.create(
                            project_member_id=project_member.id,
                            organization_member_id=organization_member.id,
                            inviter=request.user,
                            invitee_email=email,
                        )
                    # Handle end_user role differently for existing users
                    if role == ProjectMember.END_USER:
                        # Determine FRONTEND_URL based on role
                        frontend_url = build_frontend_url(subdomain=organization_instance.subdomain)

                        if existing_user_profile.user and not existing_user_profile.user.is_active and not organization_member.invitation_accepted:
                            # 1. Generate new password
                            password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(6))
                            # 2. Update password in user
                            existing_user_profile.user.password = make_password(password)
                            existing_user_profile.user.is_active = False
                            existing_user_profile.user.save()

                            # 3. Send email with updated password
                            SendUserEmail(
                                to_email=email,
                                email_type='project_invitation:end_user',
                                username=existing_user_profile.user.get_full_name(),
                                Invitation_token=str(invitation_token.id),
                                Extra_info={
                                    'organization_id': organization_member.organization.id,
                                    'organization_name': organization_member.organization.name,
                                    'organization_role': organization_member.role,
                                    'project_name': project_member.project.name,
                                    'project_role': project_member.role,
                                    'invited_by': request.user.first_name,
                                    'password': password,
                                    'org_subdoamin': organization_instance.subdomain,
                                    'frontend_url': frontend_url,
                                },
                            )
                        else:
                            # Send email without password for active users or already accepted invitations
                            SendUserEmail(
                                to_email=email,
                                email_type='project_invitation:Existing_user',
                                username=existing_user_profile.user.get_full_name(),
                                Invitation_token=str(invitation_token.id),
                                Extra_info={
                                    'organization_id': organization_member.organization.id,
                                    'organization_name': organization_member.organization.name,
                                    'organization_role': organization_member.role,
                                    'project_name': project_member.project.name,
                                    'project_role': project_member.role,
                                    'invited_by': request.user.first_name,
                                    'org_subdoamin': organization_instance.subdomain,
                                    'frontend_url': frontend_url,
                                },
                            )
                    else:
                        SendUserEmail(
                            to_email=email,
                            email_type='project_invitation:Active_user',
                            username=existing_user_profile.user.get_full_name(),
                            Invitation_token=str(invitation_token.id),
                            Extra_info={
                                'organization_id': organization_member.organization.id,
                                'organization_name': organization_member.organization.name,
                                'organization_role': organization_member.role,
                                'project_name': project_member.project.name,
                                'project_role': project_member.role,
                                'invited_by': request.user.first_name,
                                'org_subdoamin': organization_instance.subdomain,
                            },
                        )

                else:
                    unregister_project_member, created = ProjectMember.objects.get_or_create(
                        project_id=project_id,
                        # user=None,
                        organization_id=organization_id,
                        email=email,
                        role=role,
                    )
                    # Set organization role based on project role
                    org_role = OrganizationMember.END_USER if role == ProjectMember.END_USER else OrganizationMember.USER

                    unregister_org_member, created = OrganizationMember.objects.get_or_create(
                        organization_id=organization_id,
                        # user=None,
                        email=email,
                        role=org_role,
                    )
                    try:
                        invitation_token = InvitationToken.objects.get(
                            project_member_id=unregister_project_member.id,
                            organization_member_id=unregister_org_member.id,
                        )
                    except InvitationToken.DoesNotExist:
                        invitation_token = InvitationToken.objects.create(
                            inviter=request.user,
                            project_member_id=unregister_project_member.id,
                            organization_member_id=unregister_org_member.id,
                            invitee_email=email,
                        )

                    # Handle end_user role differently
                    if role == ProjectMember.END_USER:
                        # Generate random 6-digit password
                        password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(6))
                        # Extract first name from email
                        first_name = name if name else email.split('@')[0]

                        # Check if user already exists
                        existing_user = User.objects.filter(email=email).first()
                        if not existing_user:
                            user = User.objects.create(email=email, username=email, first_name=first_name, password=make_password(password), is_active=False)
                            profile_instance = Profile.objects.create(user=user, is_end_user=True)
                        else:
                            # Update password for existing user
                            existing_user.password = make_password(password)
                            existing_user.save()
                            profile_instance = existing_user.profile

                        # Update project and organization members with the created user
                        unregister_project_member.user = profile_instance
                        unregister_project_member.save()

                        unregister_org_member.user = profile_instance
                        unregister_org_member.save()

                        # Determine FRONTEND_URL based on role
                        if role == ProjectMember.END_USER:
                            frontend_url = build_frontend_url(subdomain=organization_instance.subdomain)
                        else:
                            frontend_url = settings.FRONTEND_URL

                        # Send email using standard SendUserEmail function
                        SendUserEmail(
                            to_email=email,
                            email_type='project_invitation:end_user',
                            username='User',
                            Invitation_token=str(invitation_token.id),
                            Extra_info={
                                'organization_id': unregister_org_member.organization.id,
                                'organization_name': unregister_org_member.organization.name,
                                'organization_role': unregister_org_member.role,
                                'project_name': unregister_project_member.project.name,
                                'project_role': unregister_project_member.role,
                                'invited_by': request.user.first_name,
                                'password': password,
                                'org_subdoamin': organization_instance.subdomain,
                                'frontend_url': frontend_url,
                            },
                        )
                    else:
                        SendUserEmail(
                            to_email=email,
                            email_type='project_invitation:Unregistered_user',
                            username=name if name else 'User',
                            Invitation_token=str(invitation_token.id),
                            Extra_info={
                                'organization_id': unregister_org_member.organization.id,
                                'organization_name': unregister_org_member.organization.name,
                                'organization_role': unregister_org_member.role,
                                'project_name': unregister_project_member.project.name,
                                'project_role': unregister_project_member.role,
                                'invited_by': request.user.first_name,
                                'org_subdoamin': organization_instance.subdomain,
                                'name': name,
                            },
                        )

        except Exception as e:
            raise e

    @post_add_member_to_project_schema
    def post(self, request, organization_id, project_id):
        try:
            request_user = User.objects.get(email=request.user.email)
            is_user_authorized = ProjectMember.objects.filter(
                organization_id=organization_id,
                project_id=project_id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_OWNER,
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()

            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )
            organization_instance = Organization.objects.get(id=organization_id)
            print(request.data)
            serializer = AddMembersToProjectSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            error_list = []
            member_already_exist = []
            project_instance = Project.objects.get(id=project_id)

            # for user_to_add in serializer.validated_data:
            users = serializer.validated_data.get('users')
            role = serializer.validated_data.get('role')
            # check for max member limit
            emails = [user_data.get('email') for user_data in users]
            is_max_member_limit_reached, plan_name, error_msg, error_details = self.check_max_member_limit_reached(emails=emails, organization_id=organization_id, project_id=project_id)
            if is_max_member_limit_reached:
                return Response(
                    {
                        'error': error_msg,
                        'error_details': error_details,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            for user_data in users:
                email = user_data.get('email')
                name = user_data.get('name', '')
                existing_member = ProjectMember.objects.filter(project_id=project_id, email=email).first()
                if existing_member:
                    member_already_exist.append(
                        {
                            'email': email,
                            'role': role,
                            'original_role': existing_member.role,
                            'error': MESSAGES['error.agent.member_already_exist'],
                        }
                    )
                    # will skip , if user is already added, other user will be added
                    continue
                # check for invitation already sent for org admin or org owner role
                org_admin_or_owner = OrganizationMember.objects.filter(
                    organization_id=organization_id,
                    email=email,
                    role__in=[
                        OrganizationMember.OWNER,
                        OrganizationMember.ADMIN,
                    ],
                    invitation_accepted=False,
                )
                if org_admin_or_owner.exists():
                    member_already_exist.append(
                        {
                            'email': email,
                            'role': role,
                            'original_role': org_admin_or_owner.first().role,
                            'error': 'Org invitation pending, agents will be assigned after acceptance',
                        }
                    )
                    continue
                try:
                    self.add_member_to_project(
                        request=request,
                        project_id=project_id,
                        organization_id=organization_id,
                        email=email,
                        role=role,
                        organization_instance=organization_instance,
                        name=name,
                    )
                    log_event(
                        project=project_instance,
                        event_type=EventLog.USER_ADDED,
                        user=request_user,
                        message=(f'{email} has been invited as {role} '),
                    )
                    organization_log_event(
                        organization=organization_instance,
                        event_type=OrganizationEventLog.ADDED,
                        user=request_user,
                        message=f'{email}  has been invited as a member ',
                    )
                except DomainException as e:
                    error_list.append(
                        {
                            'email': email,
                            'role': role if role != OrganizationMember.USER else 'member',
                            'type': 'DomainException',
                            'error': 'Failed to send email (invalid email)',
                            'error-details': f'{str(e)}',
                        }
                    )
                except Exception as e:
                    error_list.append(
                        {
                            'email': email,
                            'role': role,
                            'error': 'Failed to send invitation email',
                            'error-details': f'{str(e)}',
                        }
                    )
            return Response(
                {
                    'error-list': error_list,
                    'member_already_exist': member_already_exist,
                    'message': 'Email invitation sent successfully!',
                    'successfully-added-members': len(users) - len(error_list) - len(member_already_exist),
                    'total-members': len(users),
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            print(traceback.format_exc())
            return Response(
                {'message': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def check_max_member_limit_reached(self, emails, organization_id, project_id):
        try:
            organization = Organization.objects.get(id=organization_id)
            billing_instance = Profile.objects.get(id=organization.owner)
            # plan_id = getattr(billing_instance, 'subscription', None)
            plan_id = billing_instance.subscription.plan_name
            max_members = billing_instance.subscription.allowed_no_of_members if billing_instance.subscription else 0

            project_members = ProjectMember.objects.filter(
                project_id=project_id,
                organization_id=organization_id,
            ).count()
            is_max_member_limit_reached = project_members + len(emails) > max_members

            if is_max_member_limit_reached:
                return (
                    is_max_member_limit_reached,
                    plan_id.name,
                    f'Exceeded the maximum number of members for the {plan_id.name} plan.',
                    f'allowed max members for {plan_id.name} plan is {max_members} and current agent members are {project_members}',
                )
            already_in_org = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user__user__email__in=emails,
                # invitation_accepted=True,
            ).count()
            cur_org_members = OrganizationMember.objects.filter(
                organization_id=organization_id,
                # role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                # invitation_accepted=True,
            ).count()
            is_max_member_limit_reached = cur_org_members + len(emails) - already_in_org > max_members

            return (
                is_max_member_limit_reached,
                plan_id.name,
                f'Exceeded the maximum number of members for the {plan_id.name} plan in the organization.',
                f'allowed max members for {plan_id.name} plan is {max_members} and current organization members are {cur_org_members}',
            )

        except Exception as e:
            print(traceback.format_exc())
            raise Exception(f'An unexpected error occurred(check_max_member_limit_reached): {str(e)}')


class AddMembersToMultipleProjects(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def add_single_member(self, request, project_id, organization_id, email, role):
        try:
            request_user = User.objects.get(email=request.user.email)
            organization_instance = Organization.objects.get(id=organization_id)
            with transaction.atomic():
                existing_user_profile = Profile.objects.filter(user__email=email).first()
                if existing_user_profile:

                    project_member, created = ProjectMember.objects.get_or_create(
                        project_id=project_id,
                        user=existing_user_profile,
                        organization_id=organization_id,
                        role=role,
                    )
                    existing_org_member = OrganizationMember.objects.filter(
                        organization_id=organization_id,
                        user=existing_user_profile,
                        invitation_accepted=True,
                    ).first()

                    if existing_org_member:
                        project_member.invitation_accepted = True
                        project_member.save()

                        SendUserEmail(
                            to_email=email,
                            email_type='project_invitation:organization_member',
                            username=existing_user_profile.user.username,
                            Extra_info={
                                'organization_name': existing_org_member.organization.name,
                                'organization_role': existing_org_member.role,
                                'project_name': project_member.project.name,
                                'project_role': project_member.role,
                                'invited_by': request.user.first_name,
                                'org_subdoamin': organization_instance.subdomain,
                            },
                        )
                    else:
                        organization_member, created = OrganizationMember.objects.get_or_create(
                            organization_id=organization_id,
                            role=OrganizationMember.USER,
                            user=existing_user_profile,
                        )
                        # organization_instance = Organization.objects.get(id=organization_id)
                        try:
                            invitation_token = InvitationToken.objects.get(
                                project_member_id=project_member.id,
                                organization_member_id=organization_member.id,
                            )
                        except InvitationToken.DoesNotExist:
                            invitation_token = InvitationToken.objects.create(
                                project_member_id=project_member.id,
                                organization_member_id=organization_member.id,
                                inviter=request.user,
                                invitee_email=email,
                            )
                        organization_log_event(
                            organization=organization_instance,
                            event_type=OrganizationEventLog.ADDED,
                            user=request_user,
                            message=f'{existing_user_profile.user.first_name} {existing_user_profile.user.last_name}  has been invited as a member ',
                        )
                        SendUserEmail(
                            to_email=email,
                            email_type='project_invitation:Active_user',
                            username=existing_user_profile.user.username,
                            Invitation_token=str(invitation_token.id),
                            Extra_info={
                                'organization_name': organization_member.organization.name,
                                'organization_role': organization_member.role,
                                'project_name': project_member.project.name,
                                'project_role': project_member.role,
                                'invited_by': request.user.first_name,
                                'org_subdoamin': organization_instance.subdomain,
                            },
                        )

                else:
                    unregister_project_member, created = ProjectMember.objects.get_or_create(
                        project_id=project_id,
                        user=None,
                        organization_id=organization_id,
                        email=email,
                        role=role,
                    )
                    unregister_org_member, created = OrganizationMember.objects.get_or_create(
                        organization_id=organization_id,
                        user=None,
                        email=email,
                        role=role,
                    )
                    try:
                        invitation_token = InvitationToken.objects.get(
                            project_member_id=unregister_project_member.id,
                            organization_member_id=unregister_org_member.id,
                        )
                    except InvitationToken.DoesNotExist:
                        invitation_token = InvitationToken.objects.create(
                            inviter=request.user,
                            project_member_id=unregister_project_member.id,
                            organization_member_id=unregister_org_member.id,
                            invitee_email=email,
                        )

                    organization_log_event(
                        organization=organization_instance,
                        event_type=OrganizationEventLog.ADDED,
                        user=request_user,
                        message=f'{email}  has been invited as a member ',
                    )
                    SendUserEmail(
                        to_email=email,
                        email_type='project_invitation:Unregistered_user',
                        username='',
                        Invitation_token=str(invitation_token.id),
                        Extra_info={
                            'organization_name': unregister_org_member.organization.name,
                            'organization_role': unregister_org_member.role,
                            'project_name': unregister_project_member.project.name,
                            'project_role': unregister_project_member.role,
                            'invited_by': request.user.first_name,
                            'org_subdoamin': organization_instance.subdomain,
                        },
                    )

        except Exception as e:
            raise e

    @transaction.atomic
    @post_add_members_to_multiple_projects_schema
    def post(self, request, organization_id):
        try:
            request_user = User.objects.get(email=request.user.email)
            is_user_authorized = ProjectMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.ORG_OWNER,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            serializer = AddMembersToMultipleProjectsSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            project_ids = serializer.validated_data['project_id_list']
            error_list, member_already_exist = [], []
            for project_id in project_ids:
                for user_to_add in serializer.validated_data['users_to_add']:
                    try:
                        project_instance = Project.objects.get(id=project_id)
                        email = user_to_add.get('email')
                        role = user_to_add.get('role')
                        existing_member = ProjectMember.objects.filter(project_id=project_id, user__user__email=email, invitation_accepted=True).first()
                        if existing_member:
                            member_already_exist.append(
                                {
                                    'email': email,
                                    'role': role,
                                    'error': MESSAGES['error.agent.member_already_exist'],
                                }
                            )
                            continue
                        self.add_single_member(
                            request=request,
                            project_id=project_id,
                            organization_id=organization_id,
                            email=email,
                            role=role,
                        )
                        log_event(
                            project=project_instance,
                            event_type=EventLog.USER_ADDED,
                            user=request_user,
                            message=(f'{user_to_add["email"]} has been invited as {role} '),
                        )

                    except Exception as e:
                        error_list.append(
                            {
                                'email': email,
                                'role': role,
                                'project_id': project_id,
                                'organization_id': organization_id,
                                'error': 'Failed to send invitation email',
                                'error-details': f'{str(e)}',
                            }
                        )

            return Response(
                {
                    'error-list': error_list,
                    'member-already-exist': member_already_exist,
                    'message': 'Members added successfully',
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            print(traceback.format_exc())
            return Response(
                {'message': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AddMemberToProjectsFromOrg(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @post_member_to_projects_from_org
    def post(self, request, organization_id, member_id):
        request_user = User.objects.get(email=request.user.email)
        serializer = AddMemberToProjectsSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {'error': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            project_ids = serializer.validated_data['projects']
            role = serializer.validated_data['role']

            requester_org_member = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                role__in=[OrganizationMember.ADMIN, OrganizationMember.OWNER],
            )
            if not requester_org_member.exists():
                return Response(
                    {'error': MESSAGES['error.agent.not_allowed_to_add_member']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            projects_name = []
            with transaction.atomic():
                organization_member = OrganizationMember.objects.get(
                    organization_id=organization_id,
                    id=member_id,
                )
                existing_user_profile = organization_member.user

                for project_id in project_ids:
                    project_member, created = ProjectMember.objects.get_or_create(
                        project_id=project_id,
                        email=organization_member.email,
                        defaults={
                            'user': existing_user_profile,
                            'organization_id': organization_id,
                            'role': role,
                        },
                    )

                    # Grant immediate access for existing organization members
                    if existing_user_profile and organization_member.invitation_accepted:
                        project_member.invitation_accepted = True
                        project_member.save()

                    project_name = Project.objects.get(id=project_id)
                    projects_name.append(project_name.name)

                    log_event(
                        project=project_name,
                        event_type=EventLog.USER_ADDED,
                        user=request_user,
                        message=(f'{existing_user_profile.user.first_name} {existing_user_profile.user.last_name} has been added as {role}'),
                    )

            organization_name = Organization.objects.get(id=organization_id)
            projects_list = ', '.join(projects_name)

            organization_log_event(
                organization=organization_name,
                event_type=OrganizationEventLog.ADDED,
                user=request_user,
                message=f'{existing_user_profile.user.first_name} {existing_user_profile.user.last_name} was added to {projects_list} as {role}',
            )

            # Send notification email (no accept link needed)
            send_project_added_notification(to_email=organization_member.email, username=existing_user_profile.user.get_full_name(), organization_name=organization_name.name, projects_name=projects_name, role=role, invited_by=request.user.first_name)

            return Response({'message': 'Members added to projects successfully.'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
