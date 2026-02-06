from rest_framework import authentication, exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import AuthenticationFailed
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from projects.models import ApiKey, ProjectSetting
from accounts.models import Profile
from progpt_backend.utils import decrypt_data
from progpt_backend.enums import Platform, UserType
from cryptography.fernet import InvalidToken


class ApiKeyAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):

        custom_token = request.headers.get('ref')

        if not custom_token:
            raise exceptions.AuthenticationFailed('Unauthorized user')

        try:
            custom_token = decrypt_data(custom_token)

            api_key_instance = ApiKey.objects.get(key=custom_token)

        except InvalidToken:
            raise exceptions.AuthenticationFailed('Unauthorized user')

        except ApiKey.DoesNotExist:
            raise exceptions.AuthenticationFailed('Share chat is not enabled')
        user = AnonymousUser()

        return (user, api_key_instance)


class MainPlatformJWTAuthentication(JWTAuthentication):
    """
    JWT Authentication for Main Platform only.
    Rejects end users and EndUserToken tokens.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None

        user, token = result

        # Check platform claim - Allow MAIN or SUPERADMIN platforms
        if token.get('platform') not in [Platform.MAIN, Platform.SUPERADMIN]:
            raise AuthenticationFailed('This token is not valid for main platform')

        return (user, token)


class EndUserPlatformJWTAuthentication(JWTAuthentication):
    """
    JWT Authentication for End User Platform ONLY.
    Checks that token has 'platform: enduser' claim
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None

        user, token = result

        # Check platform claim - REJECT tokens without 'enduser' platform
        if token.get('platform') != Platform.ENDUSER:
            raise AuthenticationFailed('This token is not valid for end user platform')

        return (user, token)

    # def authenticate(self, request):
    #     auth_header = get_authorization_header(request).decode('utf-8')

    #     # Expecting: "Bearer <token>"
    #     if not auth_header.startswith('Bearer '):
    #         return None

    #     token_key = auth_header.split(' ')[1] if len(auth_header.split(' ')) > 1 else None

    #     if not token_key:
    #         return None

    #     return self.authenticate_credentials(token_key)

    # def authenticate_credentials(self, token_key):
    #     try:
    #         token = EndUserToken.objects.get(key=token_key)
    #     except EndUserToken.DoesNotExist:
    #         raise AuthenticationFailed(_('Invalid token.'))

    #     if not token.user.is_active:
    #         raise AuthenticationFailed(_('User inactive or deleted.'))

    #     # Check if token expired
    #     if token.is_expired():
    #         raise AuthenticationFailed(_('Token has expired.'))

    #     # ALLOW BOTH user types for end user platform
    #     # No restriction here - both main users and end users can access

    #     return (token.user, token)


class BothPlatformAuthentication(BaseAuthentication):
    """
    Authentication that allows both main platform JWT tokens and end user tokens.
    Use this for APIs that need to support both user types.
    """

    def authenticate(self, request):
        # Try main platform JWT authentication first
        main_auth = MainPlatformJWTAuthentication()
        try:
            result = main_auth.authenticate(request)
            if result is not None:
                user, token = result
                # Mark the user type for later use in views
                user.auth_type = UserType.MAIN_USER
                user.platform = Platform.MAIN
                return (user, token)
        except AuthenticationFailed:
            pass  # Continue to try end user authentication

        # Try end user token authentication
        end_user_auth = EndUserPlatformJWTAuthentication()
        try:
            result = end_user_auth.authenticate(request)
            if result is not None:
                user, token = result
                # Mark the user type for later use in views
                user.auth_type = UserType.END_USER
                user.platform = Platform.ENDUSER
                return (user, token)
        except AuthenticationFailed:
            pass

        # If both fail, return None (no authentication)
        return None
