from django.contrib.auth.models import User
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.authtoken.models import Token
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated

from progpt_backend.emails import SendUserEmail
from progpt_backend.utils import get_response_messages, token_has_expired, get_urls_subdomain, build_frontend_url

from accounts.serializers import (
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    AccountDeactivationSerializer,
)
from accounts.const import EMAIL_DESCRIPTION_FORGET_PASSWORD
from accounts.swagger import (
    forgot_password_schema,
    reset_password_schema,
    post_account_deactivate_schema,
)
from accounts.models import Profile, OrganizationMember, Organization
from progpt_backend.custom_permissions import IsMainPlatformUser

MESSAGES = get_response_messages()


class ForgotPasswordEmail(APIView):

    @forgot_password_schema
    def post(self, request):
        data = request.data
        serializer = ForgotPasswordSerializer(data=data)

        # Validate input data
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email = serializer.validated_data.get('email')

        # Check if the user exists
        user = User.objects.filter(email__iexact=email).last()
        if not user:
            return Response(
                {'success': False, 'message': MESSAGES.get('forgot-password.password-reset-email', '')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user.is_active:
            return Response(
                {'error': MESSAGES.get('forgot-password.email-not-verified')},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Retrieve or create the token for the user
        try:
            token = Token.objects.get(user=user)
            if token_has_expired(token.created):
                token.delete()
                token = Token.objects.create(user=user)
        except Token.DoesNotExist:
            token = Token.objects.create(user=user)

        # Check if this is an end user request (from subdomain)
        origin_url = request.headers.get("origin")
        subdomain = get_urls_subdomain(origin_url)
        extra_info = {}

        if subdomain:
            try:
                organization = Organization.objects.get(subdomain=subdomain)
                # Check if user is member of this organization for end user requests
                if not OrganizationMember.objects.filter(organization=organization, user=user.profile, invitation_accepted=True).exists():
                    return Response(
                        {'error': 'You are not authorized for this organization'},
                        status=status.HTTP_401_UNAUTHORIZED,
                    )
                # Use subdomain-specific frontend URL
                frontend_url = build_frontend_url(subdomain)
                extra_info['frontend_url'] = frontend_url
            except Organization.DoesNotExist:
                pass

        SendUserEmail(
            to_email=user.email,
            token=token.key,
            email_type='auth:Forgot',
            username=user.get_full_name(),
            Extra_info=extra_info if extra_info else None,
        )

        return Response(
            {'success': True, 'message': MESSAGES.get('forgot-password.reset-link', '')},
            status=status.HTTP_200_OK,
        )


class ResetPassword(APIView):

    @reset_password_schema
    def post(self, request, token):
        # Check if this is an end user request (from subdomain)
        origin_url = request.headers.get("origin")
        subdomain = get_urls_subdomain(origin_url)

        if subdomain:
            try:
                organization = Organization.objects.get(subdomain=subdomain)
            except Organization.DoesNotExist:
                return Response(
                    {'error': 'Organization not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

        try:
            token_obj = Token.objects.get(key=token)
            user = User.objects.get(id=token_obj.user_id)
        except (Token.DoesNotExist, User.DoesNotExist):
            return Response(
                {'success': False, 'message': MESSAGES.get('forgot-password.link-expired', '')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Additional validation for end user requests
        if subdomain:
            if not OrganizationMember.objects.filter(organization=organization, user=user.profile, invitation_accepted=True).exists():
                return Response(
                    {'error': 'You are not authorized for this organization'},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        serializer = ResetPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        new_password = serializer.validated_data.get('new_password')
        confirm_password = serializer.validated_data.get('confirm_password')

        # Password validation
        if ' ' in new_password:
            return Response(
                {'success': False, 'message': MESSAGES.get('forgot-password.space-in-password', '')},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if new_password != confirm_password:
            return Response(
                {'success': False, 'message': MESSAGES.get('forgot-password.password-match-msg', '')},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Update the user's password
        user.set_password(new_password)
        user.save()
        token_obj.delete()
        return Response(
            {'success': True, 'message': MESSAGES.get('success.reset-password', '')},
            status=status.HTTP_200_OK,
        )


class AccountDeactivationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_account_deactivate_schema
    def post(self, request):
        serializer = AccountDeactivationSerializer(data=request.data, context={'request': request})
        # serializer.is_valid(raise_exception=True)
        if not serializer.is_valid():
            return Response(
                {"error": "Incorrect password. Please try again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile_detail = Profile.objects.get(user=request.user)
            profile_detail.is_active = False
            profile_detail.save()
            return Response(
                {"message": "Your account has been deactivated successfully."},
                status=status.HTTP_200_OK,
            )
        except Exception:
            return Response(
                {"error": "An error occurred during account deactivation. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
