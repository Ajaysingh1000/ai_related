import traceback
from django.contrib.auth.models import User
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view
from accounts.models import OrganizationMember, Organization
from projects.models import ProjectMember, Project
from super_admin.models import SuperAgentMap
from datetime import datetime, timedelta
import re

# from progpt_backend.common_langcain_qa import delete_projects
from progpt_backend.emails import SendUserEmail, check_email_validity, DomainException
from progpt_backend.utils import (
    get_response_messages,
    is_valid_verification_link,
    token_has_expired,
)

from accounts.serializers import UserSerializer, ResendVerificationSerializer
from accounts.const import (
    EMAIL_DESCRIPTION_FORGET_PASSWORD,
    EMAIL_DESCRIPTION_REGISTER_USER,
    EMAIL_DESCRIPTION_RESEND_VERIFICATION_MAIL,
)
from accounts.swagger import (
    register_schema,
    activate_user_account_schema,
    resend_verification_email_schema,
    patch_verify_invitation_token_schema,
)
from accounts.models import Profile, InvitationToken, FeatureAccess
from django.core.exceptions import ValidationError


MESSAGES = get_response_messages()


class RegisterUser(APIView):

    def directly_verify_user(self, token, invitation_token, **kwargs):
        try:
            response_activation = verify_account_activation_token(token, **kwargs)
            if response_activation.get('status') != status.HTTP_200_OK:
                return False, response_activation

            user_profile = response_activation.get('profile')
            response_message = response_activation.get('response_message')

            response_invitation = verify_invitation_token(invitation_token, user_profile=user_profile, has_token=True)
            if response_invitation.get('status') != status.HTTP_200_OK:
                return False, response_invitation
            if response_activation.get('has_plan', False):
                response_invitation['has_plan'] = True
            return True, response_invitation
        except Exception as e:
            return False, {}

    # def slugify_org_name(self, org_name):
    #     slug = org_name.lower().replace(' ', '-')
    #     generated_subdomain = slug
    #     while Organization.objects.filter(subdomain=generated_subdomain).exists():
    #         suffix = str(int(datetime.now().timestamp()))[-3:]  # 3-digit suffix
    #         generated_subdomain = f"{slug}-{suffix}"

    # slug = re.sub(r'\s+', '-', slug)  # spaces → hyphens
    # slug = re.sub(r'[^a-z0-9-]', '', slug)  # remove special chars
    # slug = slug.strip('-')  # remove leading/trailing hyphens

    # # Validate minimum length
    # if len(slug) < 3:
    #     raise ValidationError("Organization name must be at least 3 characters when converted to subdomain")

    # # Check for reserved subdomains
    # reserved = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']
    # if slug in reserved:
    #     raise ValidationError(f"'{slug}' is a reserved subdomain name")

    # return generated_subdomain

    def slugify_org_name(self, org_name):
        slug = org_name.lower().replace(' ', '-')
        generated_subdomain = slug
        max_retries = 10
        retry_count = 0

        while Organization.objects.filter(subdomain=generated_subdomain).exists() and retry_count < max_retries:
            import uuid

            suffix = str(uuid.uuid4())[:8]  # Use UUID for better uniqueness
            generated_subdomain = f"{slug}-{suffix}"
            retry_count += 1

        if retry_count >= max_retries:
            raise ValidationError("Unable to generate unique subdomain after multiple attempts")

        return generated_subdomain

    @register_schema
    def post(self, request):
        try:
            # check dns first
            check_email_validity(request.data.get('email'))

            user_serializer = UserSerializer(data=request.data)

            if not user_serializer.is_valid():
                return Response(
                    {'error': user_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            email = user_serializer.validated_data.get('email').lower()
            user_found = User.objects.filter(email=email.lower()).first()

            is_account_deleted = False
            if user_found:
                try:
                    profile_instance = Profile.objects.get(user=user_found)
                    is_account_deleted = profile_instance.is_account_deleted
                except Exception as e:
                    pass
                    # print(f"new user account: {str}")

                if not is_account_deleted:
                    return Response(
                        {'error': MESSAGES.get('sign-up.user-exist', '')},
                        status=status.HTTP_409_CONFLICT,
                    )
                is_account_deleted = profile_instance.is_account_deleted
            user = user_found
            if not is_account_deleted:
                user = user_serializer.save()
            else:
                profile_instance.is_account_deleted = False
                profile_instance.save()

            try:
                token = Token.objects.get(user=user)
            except Exception as e:
                token = Token.objects.create(user=user)

            # enqueue register mail task
            email_description = EMAIL_DESCRIPTION_REGISTER_USER
            invitation_token = user_serializer.validated_data.get('invitation_token', None)

            if invitation_token:
                try:
                    invitation_token_instance = InvitationToken.objects.get(id=invitation_token)
                    if invitation_token_instance.invitee_email == user.email:
                        is_success, result = self.directly_verify_user(
                            token, invitation_token, org_name=user_serializer.validated_data.get('org_name'), subdomain=self.slugify_org_name(user_serializer.validated_data.get('org_name')), org_name_generated=user_serializer.validated_data.get("org_name_generated", False)
                        )
                        if is_success:
                            return Response(
                                {
                                    'message': result.get("response_message", ""),
                                    'organization_id': result.get("organization_id", ""),
                                    'email': user.email,
                                    'has_plan': result.get("has_plan", False),
                                },
                                status=status.HTTP_200_OK,
                            )
                except Exception as e:
                    print(traceback.format_exc())
                    pass

            if invitation_token:
                token = f'?token={token}&invitation-token={invitation_token}'
            else:
                token = f'?token={token}'

            profile, is_created = Profile.objects.get_or_create(
                user=user,
            )
            organization, is_created = Organization.objects.get_or_create(owner=profile.id, name=user_serializer.validated_data.get('org_name'), subdomain=self.slugify_org_name(user_serializer.validated_data.get('org_name')))

            features, _ = FeatureAccess.objects.get_or_create(
                profile_user=profile,
                defaults={
                    'plan_name_id': 1,
                    "price": "$0.0",
                    "allowed_no_of_projects": 1,
                    "allowed_no_of_content": 1000000,
                    "allowed_no_of_queries": 100,
                    "can_change_branding": False,
                    "can_show_attachments": False,
                    "can_memorize": False,
                    "can_get_response_from_gpt": False,
                    "can_learn_info": False,
                    "sub_text": "All the basics for businesses that are just getting started.",
                    "is_call_support_enabled": False,
                    "can_access_url": True,
                    "can_access_files": True,
                    "plan_data_message": {
                        "message": [
                            "1 Custom Agent",
                            "OpenAI API",
                            "The organization can have up to 1 member.",
                            "1M Words Content",
                            "100 Queries/Month",
                            "Basic Analytics",
                            "All Type Of Document Support",
                            "URL’s Support",
                            "Model Support: Azure",
                            "Confluence Integration",
                            "Help Desk(FAQ,Email Support)",
                        ]
                    },
                },
            )

            profile.created_organization = organization
            profile.save()

            try:
                SendUserEmail(
                    to_email=user.email,
                    email_type='auth:account-activate',
                    token=token,
                    username=user.get_full_name(),
                )
            except Exception as e:
                # Log or handle the failure gracefully
                print(f"Failed to send activation email to {user.email}: {e}")

            return Response(
                {
                    'message': MESSAGES.get('success.account-created', ''),
                },
                status=status.HTTP_201_CREATED,
            )
        except DomainException as e:
            return Response(
                {'error': 'Invalid email', 'error-detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


def verify_account_activation_token(token, **kwargs):
    try:
        token = Token.objects.get(key=token)
        user = token.user

        if user.is_active:
            return {
                'data': {'error': MESSAGES.get('error.email-verified', '')},
                'status': status.HTTP_409_CONFLICT,
            }

        if not is_valid_verification_link(token, user):
            return {
                'data': {'error': MESSAGES.get('verify-email.link-expired', '')},
                'status': status.HTTP_401_UNAUTHORIZED,
            }
        org_name = kwargs.get('org_name', None)
        subdomain = kwargs.get('subdomain', None)

        user.is_active = True
        user.save()
        profile, is_created = Profile.objects.get_or_create(
            user=user,
            defaults={'free_plan_used': True, 'plan_created_at': datetime.now(), 'plan_expiry_at': datetime.now() + timedelta(days=31), 'is_active': True},
        )
        if not is_created and not profile.is_active:
            profile.free_plan_used = True
            profile.plan_created_at = datetime.now()
            profile.plan_expiry_at = datetime.now() + timedelta(days=31)
            profile.is_active = True
            profile.save()

        features, _ = FeatureAccess.objects.get_or_create(
            profile_user=profile,
            defaults={
                'plan_name_id': 1,
                "price": "$0.0",
                "allowed_no_of_projects": 1,
                "allowed_no_of_content": 1000000,
                "allowed_no_of_queries": 100,
                "can_change_branding": False,
                "can_show_attachments": False,
                "can_memorize": False,
                "can_get_response_from_gpt": False,
                "can_learn_info": False,
                "sub_text": "All the basics for businesses that are just getting started.",
                "is_call_support_enabled": False,
                "can_access_url": True,
                "can_access_files": True,
                "plan_data_message": {
                    "message": ["1 Custom Agent", "OpenAI API", "The organization can have up to 1 member.", "1M Words Content", "100 Queries/Month", "Basic Analytics", "All Type Of Document Support", "URL’s Support", "Model Support: Azure", "Confluence Integration", "Help Desk(FAQ,Email Support)"]
                },
            },
        )

        organization, is_created = Organization.objects.get_or_create(owner=profile.id, defaults={'name': org_name, 'subdomain': subdomain, 'is_active': True})
        OrganizationMember.objects.get_or_create(
            user=profile,
            organization=organization,
            role=OrganizationMember.OWNER,
            invitation_accepted=True,
        )
        profile.created_organization = organization
        profile.save()
        return {'data': {'message': MESSAGES.get('success.email-verified', '')}, 'status': status.HTTP_200_OK, 'profile': profile, 'organization': organization, 'response_message': MESSAGES.get('success.email-verified', ''), 'has_plan': True}

    except Token.DoesNotExist:
        return {
            'data': {'error': MESSAGES.get('verify-email.verification-link-expired', '')},
            'status': status.HTTP_404_NOT_FOUND,
        }

    except Exception as e:
        return {
            'data': {'error': str(e)},
            'status': status.HTTP_400_BAD_REQUEST,
        }


def verify_invitation_token(invitation_token, user_profile=None, has_token=False, **kwargs):
    try:
        invitation_token = InvitationToken.objects.get(id=invitation_token)
        if token_has_expired(invitation_token.created_at):
            invitation_token.delete()
            return {
                'data': {'error': 'Invitation token has expired.'},
                'status': status.HTTP_400_BAD_REQUEST,
            }
        organization_member_id = getattr(invitation_token, 'organization_member_id', None)
        project_member_id = getattr(invitation_token, 'project_member_id', None)
        organization_id, organization_name, project_name = None, None, None
        if organization_member_id:
            organization_member = OrganizationMember.objects.get(id=organization_member_id)
            organization_id = organization_member.organization.id
            organization_name = organization_member.organization.name
            if not organization_member.user and user_profile:
                organization_member.user = user_profile
            organization_member.invitation_accepted = True
            organization_member.save()
            if organization_member.role in [OrganizationMember.ADMIN, OrganizationMember.OWNER]:

                projects_in_organization = Project.objects.filter(organization_id=organization_member.organization_id).values_list('id', flat=True)

                for project_id in projects_in_organization:
                    project_member, is_created = ProjectMember.objects.get_or_create(
                        user=organization_member.user,
                        project_id=project_id,
                        organization=organization_member.organization,
                        role=(ProjectMember.ORG_OWNER if organization_member.role == OrganizationMember.OWNER else ProjectMember.ORG_ADMIN),
                        invitation_accepted=True,
                    )
                ## marketplace project assignment, at invitation of admin and owner
                marketplace_projects = SuperAgentMap.objects.filter(assigned_orgs_id=organization_id)

                for mapping in marketplace_projects:
                    project = mapping.agent
                    profile = organization_member.user
                    email = profile.user.email

                    role = ProjectMember.ORG_OWNER if organization_member.role == OrganizationMember.OWNER else ProjectMember.ORG_ADMIN

                    ProjectMember.objects.get_or_create(
                        project=project,
                        email=email,
                        defaults={
                            "user": profile,
                            "organization": organization_member.organization,
                            "role": role,
                            "invitation_accepted": True,
                        },
                    )

        if project_member_id:
            project_member = ProjectMember.objects.get(id=project_member_id)
            project_name = project_member.project.name
            organization_name = project_member.organization.name
            if not project_member.user and user_profile:
                project_member.user = user_profile
            project_member.invitation_accepted = True
            project_member.save()

        if has_token:
            if organization_member_id and project_member_id:
                response_message = f'Account activated successfully, and you are a member of {project_name} in {organization_name}.'
            elif organization_member_id:
                response_message = f'Account activated successfully, and you are a member of {organization_name}.'
            elif project_member_id:
                response_message = f'Account activated successfully, and you are assigned to the {project_name} project.'
        else:
            if organization_member_id and project_member_id:
                response_message = f'You are a member of {project_name} in {organization_name}.'
            elif organization_member_id:
                response_message = f'You are a member of {organization_name}.'
            elif project_member_id:
                response_message = f'You are a member of {project_name} in {organization_name}.'
        invitation_token.delete()
        if kwargs.get('org_name_generated', False):
            user_profile.last_selected_organization_id = organization_id
            user_profile.save()
        return {
            'data': {'message': response_message},
            'status': status.HTTP_200_OK,
            'response_message': response_message,
            'organization_id': organization_id,
        }

    except InvitationToken.DoesNotExist:
        return {
            'data': {'error': 'This link is no longer active.'},
            'status': status.HTTP_404_NOT_FOUND,
        }
    except Exception as e:
        return {
            'data': {'error': str(e)},
            'status': status.HTTP_400_BAD_REQUEST,
        }


@activate_user_account_schema
@api_view(['PATCH'])
def VerifyActivation(request):
    try:
        token = request.data.get('token', '')
        invitation_token = request.data.get('invitation_token', '')
        user_profile, response_message, has_plan = None, '', False
        if token:
            result = verify_account_activation_token(token)
            if result.get('status') != status.HTTP_200_OK:
                return Response(result.get('data'), status=result.get('status'))

            user_profile = result.get('profile')
            response_message = result.get('response_message')
            has_plan = result.get('has_plan')

        organization_id = None
        if invitation_token:
            result = verify_invitation_token(invitation_token, user_profile, has_token=(token != ''))
            if result.get('status') != status.HTTP_200_OK:
                return Response(result.get('data'), status=result.get('status'))

            response_message = result.get('response_message')
            organization_id = result.get('organization_id')
        return Response(
            {'message': response_message, 'organization_id': organization_id, 'has_plan': has_plan},
            status=status.HTTP_200_OK,
        )
    except Exception as e:
        print(traceback.format_exc())
        return Response(
            {'error': f'An unexpected error occurred: {str(e)}'},
            status=status.HTTP_400_BAD_REQUEST,
        )


class ResendVerificationMail(APIView):
    def get(self, request):
        return Response({'title': 'Verify Email - ProGPT'}, status=status.HTTP_200_OK)

    @resend_verification_email_schema
    def post(self, request):
        try:
            serializer = ResendVerificationSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            email = serializer.validated_data.get('email').lower()

            user = User.objects.filter(email__iexact=email).first()

            if user is None:
                return Response(
                    {'error': MESSAGES.get('verify-email.send-email-msg')},
                    status=status.HTTP_200_OK,
                )

            if hasattr(user, 'profile') and user.profile.is_account_deleted:
                return Response(
                    {'message': MESSAGES.get('verify-email.send-email-msg')},
                    status=status.HTTP_200_OK,
                )

            if user.is_active:
                return Response(
                    {'error': 'Entered email is already registered and verified.'},
                    status=status.HTTP_200_OK,
                )

            try:
                token = Token.objects.get(user=user)
                if token_has_expired(token.created):
                    token.delete()
                    token = Token.objects.create(user=user)
            except Token.DoesNotExist:
                token = Token.objects.create(user=user)

            email_description = EMAIL_DESCRIPTION_RESEND_VERIFICATION_MAIL
            try:
                SendUserEmail(
                    to_email=user.email,
                    email_type='auth:Verify',
                    token=f'?token={token}',
                    username=user.get_full_name(),
                )
            except Exception:
                pass

            return Response(
                {'message': MESSAGES.get('verify-email.check-email-msg')},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {
                    'error': str(e),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class VerifyInvitationToken(APIView):

    @patch_verify_invitation_token_schema
    def patch(self, request):
        invitation_token = request.data.get('invitation_token', '')
        if not invitation_token:
            return Response({'error': 'No invitation token provided.'}, status=status.HTTP_400_BAD_REQUEST)

        splited_token = invitation_token.split(',')
        response_data = []

        for token in splited_token:
            try:
                invite_token = InvitationToken.objects.get(id=token)
            except InvitationToken.DoesNotExist:
                return Response(
                    {'error': 'You no longer have permission to join this project.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if token_has_expired(invite_token.created_at):
                invite_token.delete()
                return Response(
                    {'error': 'Invitation token has expired.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            member_id = getattr(invite_token, 'organization_member_id', None)
            email = getattr(invite_token, 'invitee_email', None)
            project_member_id = getattr(invite_token, 'project_member_id', None)
            is_project_member_exists = ProjectMember.objects.filter(id=project_member_id, email=email, invitation_accepted=True).exists()
            if is_project_member_exists:
                return Response(
                    {"message": "You're already a member of this project."},
                    status=status.HTTP_409_CONFLICT,
                )
            if member_id:
                project_member = ProjectMember.objects.filter(id=project_member_id).first()
                if project_member:
                    project_member.invitation_accepted = True
                    project_member.save()

                response_data.append(
                    {
                        'project_member_id': project_member.id,
                        'email': email,
                        'invitation_accepted': (project_member.invitation_accepted if project_member else False),
                    }
                )

        return Response(
            {
                'message': 'Invitation accepted successfully! You’re now part of the agent.',
                'data': response_data,
            },
            status=status.HTTP_200_OK,
        )
