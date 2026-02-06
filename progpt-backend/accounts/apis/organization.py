import logging
import traceback
from rest_framework.views import APIView
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework import status
from django.db.models import Q
from rest_framework.permissions import IsAuthenticated
from accounts.models import Profile, OrganizationMember, InvitationToken, OrganizationEventLog, Organization, PlansAndFeature, CaptchaConfig
from chatbot.serializers import OrganizationEventLogsModelSerializer
from accounts.serializers import ProfileSerializer, OrganizationMemberSerializer, AddMembersSerializer, OrganizationSerializer, RoleUpdateSerializer, OrganizationDetailsSerializer, OrganizationCaptchaSerializer
from projects.serializers import (
    ProfileModelAllSerializer,
)
from django.db import transaction
from progpt_backend.aws import S3
from django.contrib.auth.models import User
from django.utils import timezone
from progpt_backend.emails import SendUserEmail, SendEmailForModelActivation, DomainException
from progpt_backend.custom_permissions import IsMainPlatformUser
from projects.models import ProjectMember, ModelDetails, Project, EventLog
from accounts.swagger import (
    get_organization_schema,
    patch_organization_schema,
    get_organization_member_schema,
    post_add_member_organization_schema,
    delete_member_organization_schema,
    patch_organization_member_schema,
    delete_leave_organization_schema,
    post_send_model_activation_schema,
    get_model_status_schema,
    patch_model_status_schema,
    get_event_log_organization_schema,
    patch_switch_organization_schema,
)
from progpt_backend.utils import log_event, organization_log_event, build_frontend_url, validate_subdomain, validate_organization_name
from django.conf import settings
from rest_framework.generics import UpdateAPIView, RetrieveAPIView

s3_instance = S3()
logger = logging.getLogger(__name__)


def get_organization_plan_info(profile_id):
    try:
        if not profile_id:
            return None
        profile_instance = Profile.objects.filter(id=profile_id).first()
        if not profile_instance:
            return None
        plan_info = profile_instance.subscription
        return {
            'billing': plan_info.id if plan_info else None,
            'total_projects': plan_info.allowed_no_of_projects if plan_info else None,
            'existing_projects': profile_instance.no_of_projects,
            'total_queries': plan_info.allowed_no_of_queries if plan_info else None,
            'existing_queries': profile_instance.no_of_queries,
            'total_words': plan_info.allowed_no_of_content if plan_info else None,
            'existing_words': profile_instance.no_of_content,
            'plan_name': plan_info.plan_name.name if plan_info else None,
            'plan_price': plan_info.price if plan_info else None,
            'data_list': (plan_info.plan_data_message.get('message', []) if plan_info and plan_info.plan_data_message else []),
            'sub_text': plan_info.sub_text if plan_info else None,
            'total_time': '/month',
            'expire_date': profile_instance.plan_expiry_at if profile_instance else None,
            'is_expired': profile_instance.is_plan_expired if profile_instance else None,
            'expired_bool': profile_instance.is_plan_expired if profile_instance else None,
            'free_plan_used': profile_instance.free_plan_used,
            'show_cancel': profile_instance.is_canceled_monthly_pay,
            'expiring_button_show': profile_instance.is_canceled_monthly_pay,
        }
    except Exception as e:
        return None


class OrganizationView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_organization_schema
    def get(self, request):
        try:
            profile_instance = Profile.objects.get(user=request.user)
            organization_instance = Organization.objects.get(owner=profile_instance.id)

            if not organization_instance:
                return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)
            org_serializer = OrganizationSerializer(organization_instance)
            organization_data = org_serializer.data

            org_id = organization_data.get('id', None)
            org_name = organization_data.get('name', None)
            org_image = organization_data.get('logo', '')
            org_subdomain = organization_data.get('subdomain', '')
            base_url = settings.CONVERSATION_FRONTEND_URL
            end_user_plateform_url = base_url.replace('://', f'://{org_subdomain}.') if base_url else None

            # 1. list of all organizations belongs to user
            organization_list = OrganizationMember.objects.filter(user=profile_instance, invitation_accepted=True)
            serializer_organization_list = OrganizationMemberSerializer(organization_list, many=True)
            organization_list_data = serializer_organization_list.data

            organizations_of_user_list = []
            for org in organization_list_data:
                try:
                    cur_org_id = org.get('organization', None)
                    organization_instance = Organization.objects.get(id=cur_org_id)
                    is_profile_active = Profile.objects.get(id=organization_instance.owner).is_active
                except Exception as e:
                    continue

                organizations_of_user_list.append(
                    {
                        'organization_id': organization_instance.id,
                        'organization_name': organization_instance.name,
                        'role': org.get('role', None),
                        'is_active': is_profile_active,
                    }
                )

            # 3. members of users organization
            organization_members = OrganizationMember.objects.filter(organization=org_id)
            serializer_organization_members = OrganizationMemberSerializer(organization_members, many=True)

            members_list = []
            for member in serializer_organization_members.data:
                profile_id = member.get('user', '')
                user_instance = None

                if profile_id:
                    user_instance = Profile.objects.get(id=profile_id).user

                members_list.append(
                    {
                        'member_id': member.get('id', ''),
                        'name': (user_instance.first_name if user_instance else member.get('email', '')),
                        'email': user_instance.email if user_instance else member.get('email', ''),
                        'role': member.get('role', None),
                        'request_accepted': member.get('invitation_accepted', False),
                    }
                )
            members_list.sort(
                key=lambda member: (
                    member['email'] != request.user.email,
                    {
                        OrganizationMember.OWNER: 0,
                        OrganizationMember.ADMIN: 1,
                        OrganizationMember.USER: 2,
                        None: 3,
                    }.get(member['role'], 4),
                )
            )
            return Response(
                {
                    'organization': {
                        'organization_id': org_id,
                        'organization_name': org_name,
                        'email': request.user.email,
                        'image': org_image,
                        'subdomain': org_subdomain,
                        'domain': str(settings.CONVERSATION_FRONTEND_URL).split('//')[1],
                        'end_user_plateform_url': end_user_plateform_url,
                        'plan_info': get_organization_plan_info(profile_instance.id),
                    },
                    'organizations': organizations_of_user_list,
                    'members_of_users_organization': members_list,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            traceback.format_exc()
            return Response({'error': f'{str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

    @patch_organization_schema
    def patch(self, request):
        try:
            request_user = User.objects.get(email=request.user.email)
            org_id = request.data.get('organization_id', None)
            organization_instance = Organization.objects.filter(id=org_id).first()
            if not organization_instance:
                return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)

            new_organization_name = request.data.get('new_organization_name')
            organization_image = request.FILES.get('organization_image')
            subdomain = request.data.get('subdomain', '').strip()

            # Validate subdomain
            if subdomain:
                error_message = validate_subdomain(subdomain, organization_instance.id)
                if error_message:
                    return Response({'error': error_message}, status=status.HTTP_400_BAD_REQUEST)
                organization_instance.subdomain = subdomain

            if new_organization_name:
                error_message = validate_organization_name(new_organization_name, organization_instance.id)
                if error_message:
                    return Response({'error': error_message}, status=status.HTTP_400_BAD_REQUEST)
                organization_instance.name = new_organization_name

            if organization_image:
                import os

                image_extension = os.path.splitext(organization_image.name)[1].lower()
                filename = f"{organization_instance.id}_logo{image_extension}"
                s3_instance.post(file=organization_image, filename=filename, filepath='organization-logos')
                organization_instance.logo = filename

            if not new_organization_name and not organization_image:
                return Response(
                    {'error': 'Either organization name or image is required'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            organization_instance.save()
            organization_log_event(
                organization=organization_instance,
                event_type=OrganizationEventLog.UPDATED,
                user=request_user,
                message='Organization settings were updated',
            )
            return Response({'message': 'Organization updated successfully'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': f'{str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request):
        try:
            org_id = request.query_params.get('organization_id', None)
            organization_instance = Organization.objects.filter(id=org_id).first()
            if not organization_instance:
                return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)

            if organization_instance.logo:
                s3_instance.delete(organization_instance.logo, 'organization-logos')
                organization_instance.logo = ''
                organization_instance.save()

                organization_log_event(
                    organization=organization_instance,
                    event_type=OrganizationEventLog.UPDATED,
                    user=request.user,
                    message='Organization logo deleted',
                )

            return Response({'message': 'Organization logo deleted successfully'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': f'{str(e)}'}, status=status.HTTP_400_BAD_REQUEST)


class OrganizationMemberView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_organization_member_schema
    def get(self, request, organization_id):
        try:

            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {
                        'error': 'You do not have permission to access this organization',
                        'detail': 'User is not a member of the requested organization',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            search_name = request.query_params.get('search_name', '')
            role_filter = request.query_params.get('role', '')
            organization_members = OrganizationMember.objects.filter(organization_id=organization_id)
            available_members = organization_members.count()
            member_owner = Organization.objects.get(id=organization_id).owner
            profile_of_owner = Profile.objects.get(id=member_owner)
            plan_details = profile_of_owner.subscription
            remaining_to_add_members = 0
            # if not hasattr(plan_details, 'plan_name'):
            #     remaining_to_add_members = 0
            # elif plan_details.plan_name.name == 'free':
            #     remaining_to_add_members = plan_details.allowed_no_of_members - available_members
            # elif plan_details.plan_name.name == 'standard':
            #     remaining_to_add_members = plan_details.allowed_no_of_members - available_members
            # elif plan_details.plan_name.name == 'premium':
            #     remaining_to_add_members = plan_details.allowed_no_of_members - available_members
            # elif plan_details.plan_name.name == 'custom':
            #     remaining_to_add_members = plan_details.allowed_no_of_members - available_members

            remaining_to_add_members = plan_details.allowed_no_of_members - available_members if plan_details else 0

            if search_name:
                organization_members = organization_members.filter(Q(user__user__first_name__icontains=search_name) | Q(email__icontains=search_name) | Q(role__icontains=search_name))

            if role_filter:
                organization_members = organization_members.filter(role=role_filter)

            serializer = OrganizationMemberSerializer(organization_members, many=True)

            members_list = []
            for member in serializer.data:
                profile_id = member.get('user', '')

                user_instance, profile_path, profile_instance = None, '', None

                message = 'account exist'
                if not profile_id:
                    message = 'account not exist'
                if profile_id:
                    profile_instance = Profile.objects.get(id=profile_id)
                    user_instance = profile_instance.user
                    profile_img = getattr(profile_instance, 'profile_image_url', None)

                    if profile_img:
                        profile_path = s3_instance.presigned_url(profile_img, 'profile', '', '')
                    else:
                        profile_path = ''

                members_list.append(
                    {
                        'member_id': member.get('id', ''),
                        'profile_image': profile_path,
                        'name': (user_instance.first_name if user_instance else member.get('name', '')),
                        'email': user_instance.email if user_instance else member.get('email', ''),
                        'role': member.get('role', None),
                        'request_accepted': member.get('invitation_accepted', False),
                        'is_active': getattr(profile_instance, 'is_active', False),
                        'message': message,
                    }
                )
            members_list.sort(
                key=lambda member: (
                    member['email'] != request.user.email,
                    {
                        OrganizationMember.OWNER: 0,
                        OrganizationMember.ADMIN: 1,
                        OrganizationMember.USER: 2,
                        None: 3,
                    }.get(member['role'], 4),
                )
            )
            organization_instance = Organization.objects.get(id=organization_id)
            profile_instance = Profile.objects.get(id=organization_instance.owner)

            # Generate presigned URL for organization logo
            org_logo = organization_instance.logo
            if org_logo:
                org_image = s3_instance.presigned_url(org_logo, 'organization-logos', '', '')
            else:
                org_image = ''

            base_url = settings.CONVERSATION_FRONTEND_URL
            end_user_plateform_url = base_url.replace('://', f'://{organization_instance.subdomain}.') if base_url else None

            return Response(
                {
                    'organization': {
                        'organization_id': organization_id,
                        'organization_name': organization_instance.name,
                        'email': profile_instance.user.email,
                        'organization_image': org_image,
                        'org_image': org_logo,
                        'subdomain': organization_instance.subdomain,
                        'domain': str(settings.CONVERSATION_FRONTEND_URL).split('//')[1],
                        'end_user_plateform_url': end_user_plateform_url,
                        'plan_info': get_organization_plan_info(profile_instance.id),
                    },
                    'members': members_list,
                    'remaining_to_add_members': remaining_to_add_members,
                    'available_members': available_members,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': f'{str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

    @patch_organization_member_schema
    def patch(self, request, organization_id):
        try:
            # Verify requester membership
            request_user = User.objects.get(email=request.user.email)
            organization_instance = Organization.objects.get(id=organization_id)
            requester_membership = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                invitation_accepted=True,
            ).first()

            if not requester_membership:
                return Response(
                    {
                        'error': 'User is not a member of the requested organization',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            serializer = RoleUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            member_id = serializer.validated_data.get('id')
            new_role = serializer.validated_data.get('role')

            # Handle owner self-demotion
            if requester_membership.role == OrganizationMember.OWNER:
                if requester_membership.id == member_id and new_role in [
                    OrganizationMember.ADMIN,
                    OrganizationMember.USER,
                ]:
                    # Count other owners
                    other_owners_count = (
                        OrganizationMember.objects.filter(
                            organization_id=organization_id,
                            role=OrganizationMember.OWNER,
                            is_deleted=False,
                        )
                        .exclude(id=member_id)
                        .count()
                    )

                    if other_owners_count == 0:
                        return Response(
                            {'error': 'You cannot demote yourself from the Owner role as there must be at least one existing Owner in the organization.'},
                            status=status.HTTP_403_FORBIDDEN,
                        )

            # Fetch the target member and enforce role assignment restrictions
            target_member = OrganizationMember.objects.filter(
                id=member_id,
                organization_id=organization_id,
                invitation_accepted=True,
            ).first()

            if not target_member:
                return Response(
                    {'error': 'Member not found or invitation not accepted'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Admin restrictions on Owner role assignment
            if requester_membership.role == OrganizationMember.ADMIN:
                if new_role == OrganizationMember.OWNER:
                    return Response(
                        {'error': 'You cannot assign the Owner role. Only existing Owners can assign this role.'},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if target_member.role == OrganizationMember.OWNER:
                    return Response(
                        {'error': 'You cannot modify the permissions of Owner roles.'},
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # User role restrictions
            if requester_membership.role == OrganizationMember.USER:
                return Response(
                    {'error': 'You do not have access to role assignment or modification options.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Validate the new role
            if new_role not in dict(OrganizationMember.ROLES):
                return Response(
                    {'error': 'Invalid role'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Sync roles across projects if necessary
            if new_role in [
                OrganizationMember.OWNER,
                OrganizationMember.ADMIN,
                OrganizationMember.USER,
            ]:
                sync_response = self.sync_role_across_projects(target_member.user, organization_id, new_role, request_user)
                if sync_response:
                    return sync_response  # Return any error responses from sync

            # Update the target member's role
            old_role = target_member.role
            target_member.role = new_role
            target_member.save()
            organization_log_event(
                organization=organization_instance,
                event_type=OrganizationEventLog.UPDATED,
                user=request_user,
                message=f'The role of {target_member.user.user.first_name} {target_member.user.user.last_name} has been updated from  {old_role} to {new_role}',
            )
            return Response(
                {'message': 'Role updated successfully'},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @transaction.atomic
    def sync_role_across_projects(self, user_profile, organization_id, new_role, request_user):
        role_mapping = {
            OrganizationMember.OWNER: ProjectMember.ORG_OWNER,
            OrganizationMember.ADMIN: ProjectMember.ORG_ADMIN,
        }

        organization = Organization.objects.get(id=organization_id)

        # Handle the case for downgrading to Organization User
        if new_role == OrganizationMember.USER:
            # Remove user from all projects under this organization
            added_projects = ProjectMember.objects.filter(organization_id=organization_id, user=user_profile)
            for added_project in added_projects:
                log_event(
                    project=added_project.project,
                    event_type=EventLog.DELETED,
                    user=request_user,
                    message=(f'Agent member {user_profile.user.first_name} {user_profile.user.last_name} has been removed '),
                )
            added_projects.delete()
            return None

        # Handle the case for upgrading to Organization Admin or Owner
        if new_role in role_mapping:
            project_role = role_mapping[new_role]
            # Fetch all projects within the organization
            projects = Project.objects.filter(organization=organization)
            for project in projects:
                # Update or create the project membership
                org_member = OrganizationMember.objects.get(organization=organization, user=user_profile)
                log_event(
                    project=project,
                    event_type='Added',
                    user=request_user,
                    message=(f'{user_profile.user.first_name} {user_profile.user.last_name} has been added ' f'as {project_role} '),
                )
                ProjectMember.objects.update_or_create(
                    project=project,
                    email=org_member.email,
                    defaults={
                        'organization': organization,
                        'user': user_profile,
                        'role': project_role,
                        'invitation_accepted': True,
                    },
                )

            return None


class OrganizationEventLogs(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_event_log_organization_schema
    def get(self, request, organization_id):
        try:
            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile.id,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {'error': 'You do not have permission to access this project'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            event_logs_instance = OrganizationEventLog.objects.filter(organization_id=organization_id).order_by('-updated_at')
            event_logs_serializer = OrganizationEventLogsModelSerializer(event_logs_instance, many=True).data

            all_logs = []
            for event_log in event_logs_serializer:
                formatted_date = event_log.get('updated_at', '')
                if event_log.get('user', ''):
                    user_object = User.objects.get(id=event_log.get('user', ''))
                    requestUser = f'{user_object.first_name} {user_object.last_name}'
                else:
                    requestUser = ''

                all_logs.append(
                    {
                        'message': event_log.get('message', ''),
                        'date': formatted_date,
                        'type': event_log.get('event_type', ''),
                        'created_by': requestUser,
                    }
                )

            return Response(
                {'all_logs': all_logs, 'project_id': organization_id},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class DeleteMemberFromOrganization(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @delete_member_organization_schema
    def delete(self, request, organization_id, member_id):
        try:
            request_user = User.objects.get(email=request.user.email)
            profile_instance = Profile.objects.get(user=request.user)
            organization_instance = Organization.objects.get(id=organization_id)
            requester_membership = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=profile_instance,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).first()

            if not requester_membership:
                return Response(
                    {
                        'error': 'Permission denied',
                        'detail': 'You must be an Admin or Owner of this organization to remove a member.',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            target_member = OrganizationMember.objects.filter(organization_id=organization_id, id=member_id).first()
            InvitationToken.objects.filter(organization_member_id=target_member.id).delete()
            if requester_membership.role == OrganizationMember.ADMIN and target_member.role == OrganizationMember.OWNER:
                return Response(
                    {
                        'error': 'Permission denied',
                        'detail': 'Admins cannot remove Owners from the organization.',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            project_members = ProjectMember.objects.filter(
                organization_id=organization_id,
                email=target_member.email,
            )
            if not target_member:
                return Response(
                    {'error': 'No matching organization member found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            for project_member in project_members:
                project_instance = project_member.project
                if target_member.invitation_accepted:
                    log_event(
                        project=project_instance,
                        event_type=EventLog.DELETED,
                        user=request_user,
                        message=f'Agent Member {project_member.user.user.first_name} {project_member.user.user.last_name} has been removed ',
                    )
            project_members.delete()
            message = f'{target_member.user.user.first_name} {target_member.user.user.last_name} has been removed' if target_member.user and target_member.user.user else f'{target_member.email} has been removed'
            organization_log_event(
                organization=organization_instance,
                event_type=OrganizationEventLog.DELETED,
                user=request_user,
                message=message,
            )
            target_member.delete()

            return Response(
                {
                    'message': 'Member removed from the organization.',
                },
                status=status.HTTP_200_OK,
            )

        except Profile.DoesNotExist:
            return Response(
                {'error': 'Profile not found for the current user.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Organization.DoesNotExist:
            return Response(
                {'error': 'Organization not found for the current user.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception as e:
            return Response(
                {'error': f'An unexpected error occurred {e}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AddMemberToOrganization(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_add_member_organization_schema
    def post(self, request, organization_id):
        try:
            request_user = User.objects.get(email=request.user.email)
            organization_instance = Organization.objects.get(id=organization_id)
            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile.id,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
            ).first()

            if not is_user_authorized or not is_user_authorized.invitation_accepted:
                return Response(
                    {
                        'error': 'You do not have permission to access this organization',
                        'error_detail': ('Inviter has not accepted invitation' if not is_user_authorized.invitation_accepted else 'Inviter is not a member of the requested organization'),
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            # print(request.data)
            serializer = AddMembersSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            member_already_exist = []
            error_list = []
            print(len(serializer.validated_data))
            # plan = OrganizationMember.objects.get(
            #     organization_id=organization_id, user=request.user.profile.id
            # ).organization.plan
            org = Organization.objects.get(id=organization_id)
            profile_details = Profile.objects.get(id=org.owner)
            plan = profile_details.subscription.plan_name.name
            max_members = profile_details.subscription.allowed_no_of_members if profile_details.subscription else 0

            if len(serializer.validated_data.get('users', [])) + OrganizationMember.objects.filter(organization_id=organization_id).count() > max_members:
                return Response(
                    {'error': 'Exceeded the maximum number of members for the %s plan.' % plan},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            role = serializer.validated_data.get('role')
            for user_data in serializer.validated_data.get('users', []):
                email = user_data.get('email')
                name = user_data.get('name', '')
                if role == OrganizationMember.OWNER and is_user_authorized.role != OrganizationMember.OWNER:
                    error_list.append(
                        {
                            'email': email,
                            'role': role,
                            'error': 'Your are not an owner of this organization',
                        }
                    )
                    continue
                existing_member = OrganizationMember.objects.filter(
                    organization_id=organization_id,
                    email=email,
                ).first()
                if existing_member:
                    member_already_exist.append(
                        {
                            'email': email,
                            'role': role if role != OrganizationMember.USER else 'member',
                            'original_role': existing_member.role,
                            'error': 'Already a member in this organization',
                        }
                    )
                    continue
                existing_user = User.objects.filter(email=email).first()
                try:
                    with transaction.atomic():
                        if existing_user and existing_user.is_active:
                            # Handle end_user role - convert to USER role for organization
                            # org_role = OrganizationMember.END_USER if role == 'end_user' else OrganizationMember.USER

                            organization_member, created = OrganizationMember.objects.get_or_create(
                                organization_id=organization_id,
                                role=role,
                                user_id=existing_user.profile.id,
                                defaults={'name': name if name else existing_user.first_name}
                            )
                            try:
                                invitation_token = InvitationToken.objects.get(organization_member_id=organization_member.id)
                            except InvitationToken.DoesNotExist:
                                invitation_token = InvitationToken.objects.create(
                                    inviter=request.user,
                                    organization_member_id=organization_member.id,
                                    invitee_email=email,
                                )

                            organization_log_event(
                                organization=organization_instance,
                                event_type=OrganizationEventLog.ADDED,
                                user=request_user,
                                message=f'{existing_user.first_name} {existing_user.last_name} has been invited as {role}  ',
                            )

                            # Handle end_user role differently for existing users
                            if role == 'end_user':
                                import secrets
                                import string
                                from django.conf import settings

                                # Generate random 6-digit password
                                password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(6))

                                # Determine FRONTEND_URL based on role
                                frontend_url = build_frontend_url(organization_instance.subdomain)
                                # Send email using standard SendUserEmail function
                                SendUserEmail(
                                    to_email=email,
                                    email_type='organization_invitation:Existing_user',
                                    username=existing_user.get_full_name(),
                                    Invitation_token=str(invitation_token.id),
                                    Extra_info={
                                        'organization_id': organization_member.organization.id,
                                        'organization_name': organization_member.organization.name,
                                        'organization_role': organization_member.role,
                                        'invited_by': request.user.profile.user.first_name,
                                        'password': password,
                                        'frontend_url': frontend_url,
                                    },
                                )
                            else:
                                SendUserEmail(
                                    to_email=email,
                                    email_type='organization_invitation:Active_user',
                                    username=existing_user.get_full_name(),
                                    Invitation_token=str(invitation_token.id),
                                    Extra_info={
                                        'organization_id': organization_member.organization.id,
                                        'organization_name': organization_member.organization.name,
                                        'organization_role': organization_member.role,
                                        'invited_by': request.user.profile.user.first_name,
                                        'org_subdoamin': organization_instance.subdomain,
                                    },
                                )

                        else:
                            # Handle end_user role - convert to USER role for organization
                            # org_role = OrganizationMember.END_USER if role == 'end_user' else OrganizationMember.USER

                            unregister_member, created = OrganizationMember.objects.get_or_create(
                                organization_id=organization_id,
                                role=role,
                                email=email,
                                defaults={'name': name if name else email.split('@')[0]}
                            )
                            try:
                                invitation_token = InvitationToken.objects.get(organization_member_id=unregister_member.id)
                            except InvitationToken.DoesNotExist:
                                invitation_token = InvitationToken.objects.create(
                                    inviter=request.user,
                                    organization_member_id=unregister_member.id,
                                    invitee_email=email,
                                )

                            organization_log_event(
                                organization=organization_instance,
                                event_type=OrganizationEventLog.ADDED,
                                user=request_user,
                                message=f'{email} has been invited as {role}  ',
                            )

                            # Handle end_user role differently
                            if role == 'end_user':
                                import secrets
                                import string
                                from django.conf import settings
                                from django.contrib.auth.hashers import make_password

                                # Generate random 6-digit password
                                password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(6))

                                # Extract first name from email or use provided name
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

                                # Update organization member with the created user
                                unregister_member.user = profile_instance
                                unregister_member.save()

                                # Determine FRONTEND_URL based on role
                                frontend_url = build_frontend_url(subdomain=organization_instance.subdomain)
                                # Send email using standard SendUserEmail function
                                SendUserEmail(
                                    to_email=email,
                                    email_type='project_invitation:end_user',
                                    username=first_name,
                                    Invitation_token=str(invitation_token.id),
                                    Extra_info={
                                        'organization_id': unregister_member.organization.id,
                                        'organization_name': unregister_member.organization.name,
                                        'organization_role': unregister_member.role,
                                        'project_name': unregister_member.organization.name,
                                        'project_role': unregister_member.role,
                                        'invited_by': request.user.profile.user.first_name,
                                        'password': password,
                                        'email': email,
                                        'frontend_url': frontend_url,
                                    },
                                )
                            else:
                                SendUserEmail(
                                    to_email=email,
                                    email_type='organization_invitation:unregister_user',
                                    username=name if name else 'User',
                                    Invitation_token=str(invitation_token.id),
                                    Extra_info={
                                        'organization_id': unregister_member.organization.id,
                                        'organization_name': unregister_member.organization.name,
                                        'organization_role': unregister_member.role,
                                        'invited_by': request.user.profile.user.first_name,
                                        'org_subdoamin': organization_instance.subdomain,
                                        'name': name,
                                    },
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
                            'role': role if role != OrganizationMember.USER else 'member',
                            'type': 'Exception',
                            'error': 'Failed to send invitation email',
                            'error-details': f'{str(e)}',
                        }
                    )
            return Response(
                {
                    'error-list': error_list,
                    'member-already-exist': member_already_exist,
                    'message': 'Email invitation sent successfully!',
                    'successfully-added-members': len(serializer.validated_data.get('users', [])) - len(error_list) - len(member_already_exist),
                    'total-members': len(serializer.validated_data.get('users', [])),
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            print('error-logs:=>', traceback.format_exc())
            return Response({'error': f'{str(e)}'}, status=status.HTTP_400_BAD_REQUEST)


# class LeaveOrganizationAPI(APIView):
#     permission_classes = [IsAuthenticated, IsMainPlatformUser]
#     authentication_classes = [MainPlatformJWTAuthentication]

#     @delete_leave_organization_schema
#     def delete(self, request, organization_id):
#         try:
#             # Get the user's profile
#             profile_instance = Profile.objects.get(user=request.user)

#             # Fetch the user's organization membership
#             org_member = OrganizationMember.objects.filter(
#                 organization_id=organization_id,
#                 user=profile_instance,
#             ).first()

#             if not org_member:
#                 return Response(
#                     {
#                         'error': 'You are not a member of this organization.',
#                         'detail': 'Membership not found for the requested organization.',
#                     },
#                     status=status.HTTP_404_NOT_FOUND,
#                 )

#             # Check if the user is the sole owner
#             if org_member.role == OrganizationMember.OWNER:
#                 other_owners = OrganizationMember.objects.filter(
#                     organization_id=organization_id,
#                     role=OrganizationMember.OWNER,
#                 ).exclude(id=org_member.id)

#                 if not other_owners.exists():
#                     organization_name = org_member.organization.name
#                     return Response(
#                         {
#                             'error': 'You are the sole owner in the organization.',
#                             'detail': f'Please assign another owner before leaving the organization "{organization_name}".',
#                         },
#                         status=status.HTTP_403_FORBIDDEN,
#                     )

#             # Remove the member from the organization
#             email_to_remove = org_member.email
#             org_member.delete()

#             # Remove the member from all associated projects
#             ProjectMember.objects.filter(
#                 organization_id=organization_id, email=email_to_remove
#             ).delete()

#             return Response(
#                 {
#                     'message': 'You have successfully left the organization and all associated projects.'
#                 },
#                 status=status.HTTP_200_OK,
#             )

#         except Profile.DoesNotExist:
#             return Response(
#                 {'error': 'Profile not found for the current user.'},
#                 status=status.HTTP_404_NOT_FOUND,
#             )

#         except Organization.DoesNotExist:
#             return Response(
#                 {'error': 'Organization not found.'},
#                 status=status.HTTP_404_NOT_FOUND,
#             )

#         except Exception as e:
#             return Response(
#                 {'error': f'Something went wrong: {str(e)}'},
#                 status=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             )


class SendModelActivationRequest(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request):
        return Response({'Message': 'Send Model Request - Progpt'}, status=status.HTTP_200_OK)

    @post_send_model_activation_schema
    def post(self, request):
        try:
            request_user = User.objects.get(email=request.user.email)
            model_id = request.data.get('model_id', '')
            if not model_id:
                return Response(
                    {'error': 'Please provide correct model Id'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            organization_id = request.data.get('organization_id', '')
            if not organization_id:
                return Response(
                    {'error': 'Please provide correct Organization Id'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {
                        'error': 'You do not have permission to access this organization',
                        'detail': 'User is not a member of the requested organization',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            org_instance = Organization.objects.get(id=organization_id)

            if org_instance.model_status[str(model_id)] in ['enabled', 'disabled']:
                return Response(
                    {'message': 'The organization already has the access to this model.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            elif org_instance.model_status[str(model_id)] == 'requested':
                return Response({'message': 'You have already requested for this model, please wait for the approval.'})
            else:
                model_instance = ModelDetails.objects.get(id=int(model_id))
                model_name = model_instance.name

                user_instance = request.user
                username = user_instance.get_full_name()

                organization_name = org_instance.name
                submission_date = timezone.localtime(timezone.now()).strftime('%b %d, %Y %I:%M %p')
                subject = f'New {model_name} model activation request.'

                SendEmailForModelActivation(
                    subject,
                    'info@progpt.biz',
                    model_name,
                    submission_date,
                    username,
                    organization_id,
                    organization_name,
                )

                model_status = org_instance.model_status
                model_status[str(model_id)] = 'requested'
                org_instance.model_status = model_status
                org_instance.save()

                return Response(
                    {'message': 'Request sent successfully! Our team will review it and get back to you shortly.'},
                    status=status.HTTP_200_OK,
                )
        except ModelDetails.DoesNotExist:
            return Response({'error': 'Model not found.'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ModelStatus(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_model_status_schema
    def get(self, request, org_id):
        try:
            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=org_id,
                user=request.user.profile,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {
                        'error': 'You do not have permission to access this organization',
                        'detail': 'User is not a member of the requested organization',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            org_instance = Organization.objects.get(id=org_id)
            model_status = org_instance.model_status
            member_owner = Organization.objects.get(id=org_id).owner
            profile_of_owner = Profile.objects.get(id=member_owner)
            plan_details = profile_of_owner.subscription
            plan_name = plan_details.plan_name.name
            if plan_name:
                filtered_status = {key: value for key, value in model_status.items() if value in ["disabled", "enabled"]}
                return Response({"model_list": filtered_status}, status=status.HTTP_200_OK)
            else:
                return Response(
                    {'error': 'Invalid plan for the organization'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Organization.DoesNotExist:
            return Response({'error': 'Organization not found.'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @patch_model_status_schema
    def patch(self, request, org_id):
        try:
            model_id = request.data.get('model_id')
            org_member = OrganizationMember.objects.get(organization_id=org_id, user__user=request.user)
            if org_member.role == 'user':
                return Response(
                    {'error': 'You do not have the privilege to request model access.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            org_instance = Organization.objects.get(id=org_id)
            model_status = org_instance.model_status
            if str(model_id) not in model_status:
                return Response({'error': 'Model Id is invalid.'}, status=status.HTTP_400_BAD_REQUEST)
            #  fetch owner plan
            member_owner = Organization.objects.get(id=org_id).owner
            profile_of_owner = Profile.objects.get(id=member_owner)
            plan_details = profile_of_owner.subscription
            plan_name = plan_details.plan_name.name
            if plan_name == 'free' and model_id in [20, 21]:
                current_status = model_status.get(str(model_id))
                if current_status == 'enabled':
                    model_status[str(model_id)] = 'disabled'
                elif current_status == 'disabled':
                    model_status[str(model_id)] = 'enabled'
                else:
                    return Response(
                        {'error': f"Invalid status for model {model_id} in 'free' plan."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            elif plan_name in ['standard', 'premium', 'custom'] and str(model_id) in model_status:
                current_status = model_status.get(str(model_id))
                if current_status == 'enabled':
                    model_status[str(model_id)] = 'disabled'
                elif current_status == 'disabled':
                    model_status[str(model_id)] = 'enabled'
                else:
                    return Response(
                        {'error': f"Invalid status for model {model_id} in '{plan_name}' plan."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            else:
                return Response(
                    {'error': 'The organization does not have access to this model.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            org_instance.model_status = model_status
            org_instance.save()

            return Response(
                {'model_id': model_id, 'updated_status': model_status[str(model_id)]},
                status=status.HTTP_200_OK,
            )

        except Organization.DoesNotExist:
            return Response({'error': 'Organization not found.'}, status=status.HTTP_400_BAD_REQUEST)
        except OrganizationMember.DoesNotExist:
            return Response({'error': 'Organization member not found.'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class SwitchOrganizationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @patch_switch_organization_schema
    def patch(self, request):
        try:
            organization_id = request.data.get('organization_id')
            if not organization_id:
                return Response({'error': 'Organization ID is required'}, status=status.HTTP_400_BAD_REQUEST)

            # Check if user is a member of the organization
            is_member = OrganizationMember.objects.filter(organization_id=organization_id, user=request.user.profile, invitation_accepted=True).exists()

            if not is_member:
                return Response({'error': 'You are not a member of this organization'}, status=status.HTTP_403_FORBIDDEN)

            # Update the user's last selected organization
            profile = request.user.profile
            profile.last_selected_organization_id = organization_id
            profile.save()

            # Get organization details
            organization = Organization.objects.get(id=organization_id)

            return Response({'message': 'Organization switched successfully', 'organization': {'id': organization.id, 'name': organization.name, 'logo': organization.logo}}, status=status.HTTP_200_OK)

        except Organization.DoesNotExist:
            return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class OrganizationDetailsView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request):
        try:
            profile_instance = Profile.objects.get(user=request.user)
            organization_instance = Organization.objects.get(owner=profile_instance.id)

            serializer = OrganizationDetailsSerializer(organization_instance)
            return Response(serializer.data, status=status.HTTP_200_OK)

        except Organization.DoesNotExist:
            return Response({"success": False, "error": {"message": "Organization not found."}}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({"success": False, "error": {"message": str(e)}}, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request):
        try:
            profile_instance = Profile.objects.get(user=request.user)
            organization_instance = Organization.objects.get(owner=profile_instance.id)

            serializer = OrganizationDetailsSerializer(organization_instance, data=request.data, partial=True)

            if serializer.is_valid():
                serializer.save()
                return Response({"success": True, "message": "Organization updated successfully.", **serializer.data}, status=status.HTTP_200_OK)

            # Extract first serializer error
            first_error = next(iter(serializer.errors.values()))[0]

            return Response({"success": False, "error": {"message": first_error}}, status=status.HTTP_400_BAD_REQUEST)

        except Organization.DoesNotExist:
            return Response({"success": False, "error": {"message": "Organization not found."}}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Unexpected error updating organization: {str(e)}")
            return Response({"success": False, "error": {"message": "An unexpected error occurred."}}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class OrganizationCaptchaView(UpdateAPIView, RetrieveAPIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    serializer_class = OrganizationCaptchaSerializer
    queryset = CaptchaConfig.objects.all()

    def get_object(self):
        organization_id = self.kwargs.get('org_id')
        organization = Organization.objects.get(id=organization_id)
        captcha_config, _ = CaptchaConfig.objects.get_or_create(organization=organization)
        return captcha_config

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializer.data, status=status.HTTP_200_OK)
