import uuid
import pandas as pd
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication, EndUserPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from django.db import transaction
from projects.apis.project_members import AddMemberToProject
from projects.models import ProjectMember, Project, UserFavoriteProject
from django.contrib.auth.models import User
import logging
from progpt_backend.custom_permissions import IsMainPlatformUser, IsEndUser, AllowBothUserTypes
from progpt_backend.utils import get_urls_subdomain
from accounts.models import Organization, MicrosoftAppConfigSSO, CaptchaConfig, MicrosoftAppConfigSSOUser
from progpt_backend.aws import S3
from projects.utils.utils import generate_captcha_code
from accounts.apis.organization import AddMemberToOrganization
from django.db.models import Q
from super_admin.models import SuperAgentMap


logger = logging.getLogger(__name__)


class EndUserInvite(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def post(self, request, organization_id, project_id):
        try:
            # Check if file is uploaded
            uploaded_files = request.FILES.getlist('file') or [request.FILES.get('file')] if request.FILES.get('file') else []

            if uploaded_files:
                # Handle file upload (XLSX)
                return self._process_file_upload(request, uploaded_files, organization_id, project_id)
            else:
                # Handle direct input
                return self._process_direct_input(request, organization_id, project_id)

        except Exception as e:
            logger.error(f"Error in EndUserInvite: {str(e)}")
            return Response({"error": "An unexpected error occurred", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _process_file_upload(self, request, uploaded_files, organization_id, project_id):
        """Process multiple CSV/XLSX files upload and invite users"""
        try:
            all_users_to_invite = []
            user_names = {}

            for uploaded_file in uploaded_files:
                # Validate file format
                if not uploaded_file.name.endswith(('.xlsx', '.xls', '.csv')):
                    return Response({"error": f"Invalid file format for {uploaded_file.name}. Please upload CSV or Excel files (.csv, .xlsx, .xls)"}, status=status.HTTP_400_BAD_REQUEST)

                # Read file based on extension
                try:
                    if uploaded_file.name.endswith('.csv'):
                        df = pd.read_csv(uploaded_file)
                    else:
                        df = pd.read_excel(uploaded_file)
                except Exception as e:
                    return Response({"error": f"Unable to read file {uploaded_file.name}", "details": str(e)}, status=status.HTTP_400_BAD_REQUEST)

                # Create column mapping (handle case variations)
                column_mapping = {}
                for col in df.columns:
                    col_lower = col.lower().strip()
                    if col_lower in ['email', 'email_address']:
                        column_mapping['email'] = col
                    elif col_lower in ['name', 'user_name', 'username', 'full_name']:
                        column_mapping['name'] = col
                    elif col_lower in ['role', 'user_role', 'position']:
                        column_mapping['role'] = col

                # Extract users from current file
                for index, row in df.iterrows():
                    email = str(row.get(column_mapping.get('email', 'email'), '')).strip()
                    name = str(row.get(column_mapping.get('name', 'name'), '')).strip()
                    role = str(row.get(column_mapping.get('role', 'role'), ProjectMember.END_USER)).strip()

                    if email and email.lower() != 'nan':
                        all_users_to_invite.append(email)
                        if name and name.lower() != 'nan':
                            user_names[email] = name

            # Use AddMemberToProject functionality
            add_member_instance = AddMemberToProject()

            # Prepare data for bulk invite
            bulk_data = {'emails': list(set(all_users_to_invite)), 'role': ProjectMember.END_USER, 'user_names': user_names}

            request._full_data = bulk_data
            response = add_member_instance.post(request, organization_id, project_id)

            # Modify response format
            if response.status_code == 200 and response.data:
                existing_count = len(response.data.get('member_already_exist', []))

                if existing_count > 0:
                    summary_msg = f"{existing_count} email Already a member of this agent. and other send check invitation"
                    response.data['member_already_exist'] = [{"error": summary_msg}]

            return response

        except Exception as e:
            logger.error(f"Error processing file upload: {str(e)}")
            return Response({"error": "Error processing files", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _process_direct_input(self, request, organization_id, project_id):
        """Process direct input invitation"""
        try:
            data = request.data

            # Handle users array with name and email
            if 'users' in data and isinstance(data['users'], list):
                emails = [user.get('email') for user in data['users'] if user.get('email')]
                user_names = {user.get('email'): user.get('name', '') for user in data['users'] if user.get('email')}

                bulk_data = {'emails': emails, 'role': ProjectMember.END_USER, 'user_names': user_names}

                add_member_instance = AddMemberToProject()
                request._full_data = bulk_data
                response = add_member_instance.post(request, organization_id, project_id)

                # Modify response format
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member_already_exist', []))

                    if existing_count > 0:
                        summary_msg = f"{existing_count} email Already a member of this agent. and other send check invitation"
                        response.data['member_already_exist'] = [{"error": summary_msg}]

                return response

            # Handle emails array
            elif 'emails' in data and isinstance(data['emails'], list):
                bulk_data = {'emails': data.get('emails'), 'role': data.get('role', ProjectMember.END_USER)}

                add_member_instance = AddMemberToProject()
                request._full_data = bulk_data
                response = add_member_instance.post(request, organization_id, project_id)

                # Modify response format
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member_already_exist', []))

                    if existing_count > 0:
                        summary_msg = f"{existing_count} email Already a member of this agent. and other send check invitation"
                        response.data['member_already_exist'] = [{"error": summary_msg}]

                return response

            # Single user invite
            elif 'email' in data:
                user_data = {'emails': [data.get('email')], 'role': data.get('role', ProjectMember.END_USER)}

                add_member_instance = AddMemberToProject()
                request._full_data = user_data
                response = add_member_instance.post(request, organization_id, project_id)

                # Add summary message
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member_already_exist', []))
                    new_count = response.data.get('successfully-added-members', 0)

                    if existing_count > 0 and new_count > 0:
                        response.data['summary'] = f"{existing_count} members already exist and {new_count} new members added"
                    elif existing_count > 0:
                        response.data['summary'] = f"{existing_count} members already exist"
                    elif new_count > 0:
                        response.data['summary'] = f"{new_count} new members added"

                return response

            else:
                return Response({"error": "Invalid input format. Provide 'users' array with name/email objects, 'emails' array, or 'email' for single invite"}, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            logger.error(f"Error processing direct input: {str(e)}")
            return Response({"error": "Error processing invite", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EndUserInviteOrg(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def post(self, request, organization_id):
        """Add end users to organization"""
        try:
            # Check if file is uploaded
            uploaded_files = request.FILES.getlist('file') or [request.FILES.get('file')] if request.FILES.get('file') else []

            if uploaded_files:
                # Handle file upload (XLSX)
                return self._process_file_upload(request, uploaded_files, organization_id)
            else:
                # Handle direct input
                return self._process_direct_input(request, organization_id)

        except Exception as e:
            logger.error(f"Error in EndUserInviteOrg: {str(e)}")
            return Response({"error": "An unexpected error occurred", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _process_file_upload(self, request, uploaded_files, organization_id):
        """Process multiple CSV/XLSX files upload and invite users to organization"""
        try:
            all_users_to_invite = []

            for uploaded_file in uploaded_files:
                # Validate file format
                if not uploaded_file.name.endswith(('.xlsx', '.xls', '.csv')):
                    return Response({"error": f"Invalid file format for {uploaded_file.name}. Please upload CSV or Excel files (.csv, .xlsx, .xls)"}, status=status.HTTP_400_BAD_REQUEST)

                # Read file based on extension
                try:
                    if uploaded_file.name.endswith('.csv'):
                        df = pd.read_csv(uploaded_file)
                    else:
                        df = pd.read_excel(uploaded_file)
                except Exception as e:
                    return Response({"error": f"Unable to read file {uploaded_file.name}", "details": str(e)}, status=status.HTTP_400_BAD_REQUEST)

                # Create column mapping (handle case variations)
                column_mapping = {}
                for col in df.columns:
                    col_lower = col.lower().strip()
                    if col_lower in ['email', 'email_address']:
                        column_mapping['email'] = col
                    elif col_lower in ['name', 'user_name', 'username', 'full_name']:
                        column_mapping['name'] = col

                # Extract users from current file
                for index, row in df.iterrows():
                    email = str(row.get(column_mapping.get('email', 'email'), '')).strip()
                    name = str(row.get(column_mapping.get('name', 'name'), '')).strip()

                    if email and email.lower() != 'nan':
                        user_data = {'email': email, 'name': name if name and name.lower() != 'nan' else ''}
                        all_users_to_invite.append(user_data)

            # Use AddMemberToOrganization functionality
            add_member_instance = AddMemberToOrganization()

            # Remove duplicates based on email
            unique_users = {user['email']: user for user in all_users_to_invite}.values()
            bulk_data = {'users': list(unique_users), 'role': 'end_user'}

            request._full_data = bulk_data
            response = add_member_instance.post(request, organization_id)

            # Add summary message
            if response.status_code == 200 and response.data:
                existing_count = len(response.data.get('member-already-exist', []))
                new_count = response.data.get('successfully-added-members', 0)

                if existing_count > 0 and new_count > 0:
                    response.data['summary'] = f"{existing_count} users already exist, {new_count} new users received invitations"
                    response.data['message'] = f"{existing_count} users already exist, no email sent to them. {new_count} new users received invitation emails."
                elif existing_count > 0:
                    response.data['summary'] = "Email already exist"
                    response.data['message'] = "Email already exist"
                elif new_count > 0:
                    response.data['summary'] = "Email Invitation Sent Successfully"
                    response.data['message'] = "Email Invitation Sent Successfully"

            return response

        except Exception as e:
            logger.error(f"Error processing file upload: {str(e)}")
            return Response({"error": "Error processing files", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _process_direct_input(self, request, organization_id):
        """Process direct input invitation to organization"""
        try:
            data = request.data

            # Handle users array with name and email
            if 'users' in data and isinstance(data['users'], list):
                bulk_data = {'users': data['users'], 'role': 'end_user'}

                add_member_instance = AddMemberToOrganization()
                request._full_data = bulk_data
                response = add_member_instance.post(request, organization_id)

                # Add summary message
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member-already-exist', []))
                    new_count = response.data.get('successfully-added-members', 0)

                    if existing_count > 0 and new_count > 0:
                        response.data['summary'] = f"{existing_count} users already exist, {new_count} new users received invitations"
                        response.data['message'] = f"{existing_count} users already exist, no email sent to them. {new_count} new users received invitation emails."
                    elif existing_count > 0:
                        response.data['summary'] = "users already exist"
                        response.data['message'] = "users already exist, no email sent to them."
                    elif new_count > 0:
                        response.data['summary'] = "Email Invitation Sent Successfully"
                        response.data['message'] = "Email Invitation Sent Successfully"

                return response

            # Handle emails array
            elif 'emails' in data and isinstance(data['emails'], list):
                users_list = [{'email': email, 'name': ''} for email in data.get('emails')]
                bulk_data = {'users': users_list, 'role': 'end_user'}

                add_member_instance = AddMemberToOrganization()
                request._full_data = bulk_data
                response = add_member_instance.post(request, organization_id)

                # Add summary message
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member-already-exist', []))
                    new_count = response.data.get('successfully-added-members', 0)

                    if existing_count > 0 and new_count > 0:
                        response.data['summary'] = f"{existing_count} users already exist, {new_count} new users received invitations"
                        response.data['message'] = f"{existing_count} users already exist, no email sent to them. {new_count} new users received invitation emails."
                    elif existing_count > 0:
                        response.data['summary'] = "users already exist"
                        response.data['message'] = "users already exist, no email sent to them."
                    elif new_count > 0:
                        response.data['summary'] = "Email Invitation Sent Successfully"
                        response.data['message'] = "Email Invitation Sent Successfully"

                return response

            # Single user invite
            elif 'email' in data:
                user_data = {'users': [{'email': data.get('email'), 'name': ''}], 'role': 'end_user'}

                add_member_instance = AddMemberToOrganization()
                request._full_data = user_data
                response = add_member_instance.post(request, organization_id)

                # Add summary message
                if response.status_code == 200 and response.data:
                    existing_count = len(response.data.get('member-already-exist', []))
                    new_count = response.data.get('successfully-added-members', 0)

                    if existing_count > 0 and new_count > 0:
                        response.data['summary'] = f"{existing_count} users already exist, {new_count} new users received invitations"
                        response.data['message'] = f"{existing_count} users already exist, no email sent to them. {new_count} new users received invitation emails."
                    elif existing_count > 0:
                        response.data['summary'] = "users already exist"
                        response.data['message'] = "users already exist, no email sent to them."
                    elif new_count > 0:
                        response.data['summary'] = "Email Invitation Sent Successfully"
                        response.data['message'] = "Email Invitation Sent Successfully"

                return response

            else:
                return Response({"error": "Invalid input format. Provide 'users' array with name/email objects, 'emails' array, or 'email' for single invite"}, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            logger.error(f"Error processing direct input: {str(e)}")
            return Response({"error": "Error processing invite", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EndUserProjects(APIView):
    authentication_classes = [EndUserPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, AllowBothUserTypes]

    def get(self, request, organization_id):
        subdomain = get_urls_subdomain(request.headers.get("origin"))
        origin_organization = Organization.objects.filter(subdomain=subdomain).first()
        if origin_organization.id != organization_id:
            return Response({"error": "You don't have access to this organization"}, status=status.HTTP_403_FORBIDDEN)
        user = request.user

        # Get private projects where user is explicitly invited (current organization only)
        private_project_members = ProjectMember.objects.filter(user=user.profile, invitation_accepted=True, project__is_public=False, organization_id=organization_id).select_related('project', 'project__projectsetting')

        # Get public projects from current organization only
        public_projects = Project.objects.filter(is_public=True, organization_id=organization_id).select_related('projectsetting')

        # Get Super Admin agents deployed to this organization
        deployed_agent_ids = list(SuperAgentMap.objects.filter(assigned_orgs=origin_organization).values_list('agent_id', flat=True))
        sa_agents = Project.objects.filter(id__in=deployed_agent_ids, is_sa_agent=True, is_active=True).select_related('projectsetting') if deployed_agent_ids else Project.objects.none()

        projects_data = []

        # Get user's favorite projects
        favorite_project_ids = set(UserFavoriteProject.objects.filter(user=user.profile, organization_id=organization_id).values_list('project_id', flat=True))

        # Add private projects (user is explicitly invited)
        for member in private_project_members:
            project_setting = getattr(member.project, 'projectsetting', None)
            projects_data.append(
                {
                    'project_id': str(member.project.id),
                    'project_name': member.project.name,
                    'persona_type': project_setting.custom_persona_type if project_setting else None,
                    'role': member.role,
                    'assigned_at': member.assigned_at,
                    'is_public': False,
                    'has_setting': project_setting is not None,
                    'conversation_enabled': project_setting.is_conversation_plateform_enabled if project_setting else False,
                    'is_favourite': member.project.id in favorite_project_ids,
                }
            )

        # Add public projects (available to all users)
        for project in public_projects:
            project_setting = getattr(project, 'projectsetting', None)
            # Check if already added as private project
            if not any(p['project_id'] == str(project.id) for p in projects_data):
                projects_data.append(
                    {
                        'project_id': str(project.id),
                        'project_name': project.name,
                        'persona_type': project_setting.custom_persona_type if project_setting else None,
                        'role': 'end_user',
                        'assigned_at': None,
                        'is_public': True,
                        'has_setting': project_setting is not None,
                        'conversation_enabled': project_setting.is_conversation_plateform_enabled if project_setting else False,
                        'is_favourite': project.id in favorite_project_ids,
                    }
                )

        # Add Super Admin agents
        for project in sa_agents:
            project_setting = getattr(project, 'projectsetting', None)
            # Check if already added
            if not any(p['project_id'] == str(project.id) for p in projects_data):
                projects_data.append(
                    {
                        'project_id': str(project.id),
                        'project_name': project.name,
                        'persona_type': project_setting.custom_persona_type if project_setting else None,
                        'role': 'end_user',
                        'assigned_at': None,
                        'is_public': True,
                        'has_setting': project_setting is not None,
                        'conversation_enabled': project_setting.is_conversation_plateform_enabled if project_setting else False,
                        'is_favourite': project.id in favorite_project_ids,
                    }
                )

        # Sort projects: favorites first, then others
        projects_data.sort(key=lambda x: (not x['is_favourite'], x['project_name']))

        return Response({'success': True, 'projects': projects_data, 'total_count': len(projects_data)}, status=status.HTTP_200_OK)


class ProjectEndUsers(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request, organization_id, project_id):
        try:
            # Get all end users for the project
            end_users = ProjectMember.objects.filter(project_id=project_id, organization_id=organization_id, role=ProjectMember.END_USER).select_related('user')

            # Format response data
            users_data = []
            for member in end_users:
                if member.user:  # User has profile (registered)
                    users_data.append(
                        {
                            'id': member.user.id,
                            'user_id': member.user.user.id,
                            'email': member.user.user.email,
                            'first_name': member.user.user.first_name,
                            'last_name': member.user.user.last_name,
                            'is_active': member.user.user.is_active,
                            'invitation_accepted': member.invitation_accepted,
                            'date_joined': member.assigned_at,
                        }
                    )
                else:  # Pending invitation (no user profile yet)
                    users_data.append({'id': member.id, 'user_id': None, 'email': member.email, 'first_name': member.email.split('@')[0], 'last_name': '', 'is_active': False, 'invitation_accepted': member.invitation_accepted, 'date_joined': member.assigned_at})

            return Response({'project_id': project_id, 'organization_id': organization_id, 'end_users': users_data, 'total_count': len(users_data)}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error fetching project end users: {str(e)}")
            return Response({"error": "Error fetching project end users", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DeleteEndUser(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def delete(self, request, organization_id, project_id, user_id):
        try:
            from accounts.models import OrganizationMember, InvitationToken, Profile

            # Get user profile
            user_profile = Profile.objects.filter(user_id=user_id).first()
            if not user_profile:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

            # Delete from project
            project_member = ProjectMember.objects.filter(project_id=project_id, organization_id=organization_id, user=user_profile, role=ProjectMember.END_USER).first()

            if project_member:
                project_member.delete()

            return Response({"message": "End user deleted successfully"}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error deleting end user: {str(e)}")
            return Response({"error": "Error deleting end user", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class OrganizationLogoView(APIView):
    """
    GET API to retrieve organization logo for end user platform login page
    """

    def get(self, request):
        try:

            origin_url = request.headers.get("origin")
            if not origin_url:
                return Response({'error': 'Origin header is required'}, status=status.HTTP_400_BAD_REQUEST)

            subdomain = get_urls_subdomain(origin_url)
            if not subdomain:
                return Response({'error': 'Invalid subdomain'}, status=status.HTTP_400_BAD_REQUEST)

            organization = Organization.objects.filter(subdomain=subdomain).first()
            sso_conf = MicrosoftAppConfigSSO.objects.filter(organization=organization).first()
            captcha_config = CaptchaConfig.objects.filter(organization=organization).first()

            is_sso_enabled = sso_conf.is_sso_enabled if sso_conf else False
            is_sso_only_login = sso_conf.require_sso_login if sso_conf else False
            is_captcha_enabled = captcha_config.is_captcha_enabled if captcha_config else False
            captcha_string = ''
            if is_captcha_enabled:
                captcha_string = generate_captcha_code()

            if not organization:
                return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)

            # Generate presigned URL for logo
            logo_url = ''
            if organization.logo:
                s3_instance = S3()
                logo_url = s3_instance.presigned_url(organization.logo, 'organization-logos', '', '')

            return Response(
                {
                    'organization_id': str(organization.id),
                    'organization_name': organization.name,
                    'logo': logo_url,
                    'subdomain': organization.subdomain,
                    'is_sso_enabled': is_sso_enabled,
                    'is_sso_only_login': is_sso_only_login,
                    'is_captcha_enabled': is_captcha_enabled,
                    'captcha_string': captcha_string,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({'error': 'Internal server error ' + str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EndUserProfileView(APIView):
    """
    GET and PATCH API for end user profile information
    """

    authentication_classes = [EndUserPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, AllowBothUserTypes]

    def get(self, request):
        try:
            user = request.user
            profile = user.profile

            microsoft_user = MicrosoftAppConfigSSOUser.objects.filter(user=user).first()
            profile_image_url = ''
            if profile.profile_image_url:
                try:
                    s3_instance = S3()
                    profile_image_url = s3_instance.presigned_url(profile.profile_image_url, 'profile-images', '', '')
                except Exception as s3_error:
                    logger.error(f"Error generating presigned URL for {profile.profile_image_url}: {str(s3_error)}")
                    profile_image_url = ''
            elif microsoft_user and microsoft_user.profile_image_url:
                try:
                    s3_instance = S3()
                    profile_image_url = s3_instance.presigned_url(microsoft_user.profile_image_url, 'profile', '', '')
                except Exception as s3_error:
                    logger.error(f"Error generating presigned URL for {microsoft_user.profile_image_url}: {str(s3_error)}")

            profile_data = {
                'user_id': user.id,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'address': profile.address,
                'profile_image_url': profile_image_url,
                'is_end_user': profile.is_end_user,
                'is_active': user.is_active,
                'date_joined': user.date_joined,
                'last_login': user.last_login,
            }

            return Response({'success': True, 'profile': profile_data}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error fetching profile: {str(e)}")
            return Response({'error': 'Error fetching profile'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request):
        try:
            user = request.user
            profile = user.profile

            # Update user fields
            if 'first_name' in request.data:
                user.first_name = request.data['first_name']
            if 'last_name' in request.data:
                user.last_name = request.data['last_name']

            # Update profile fields
            if 'address' in request.data:
                profile.address = request.data['address']

            # Handle profile image - support both file upload and URL string
            if 'profile_image' in request.FILES:
                try:

                    image_file = request.FILES['profile_image']
                    file_extension = image_file.name.split('.')[-1]
                    unique_filename = f"{uuid.uuid4()}.{file_extension}"

                    s3_instance = S3()
                    s3_instance.post(unique_filename, image_file, 'profile-images')
                    profile.profile_image_url = unique_filename
                except Exception as upload_error:
                    logger.error(f"Error uploading image: {str(upload_error)}")
            elif 'profile_image_url' in request.data:
                profile.profile_image_url = request.data['profile_image_url']

            user.save()
            profile.save()

            return Response({'success': True, 'message': 'Profile updated successfully'}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error updating profile: {str(e)}")
            return Response({'error': 'Error updating profile'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class FavouriteProject(APIView):
    authentication_classes = [EndUserPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, AllowBothUserTypes]

    def patch(self, request, organization_id, project_id):
        try:
            user = request.user
            is_favourite = request.data.get('is_favourite', False)

            if is_favourite:
                # Add to favorites
                UserFavoriteProject.objects.get_or_create(user=user.profile, project_id=project_id, organization_id=organization_id)
            else:
                # Remove from favorites
                UserFavoriteProject.objects.filter(user=user.profile, project_id=project_id, organization_id=organization_id).delete()

            return Response({'success': True, 'is_favourite': is_favourite, 'message': 'Added to favourites' if is_favourite else 'Removed from favourites'}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error toggling favourite: {str(e)}")
            return Response({'error': 'Error updating favourite status'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
