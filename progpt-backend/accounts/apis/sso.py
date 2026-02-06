import jwt
import msal
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from accounts.serializers import MicrosoftAppConfigSSOSerializer
from progpt_backend.utils import encrypt_data
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from django.contrib.auth.models import User
import requests
from django.conf import settings
from progpt_backend.custom_permissions import IsMainPlatformUser
from accounts.models import MicrosoftAppConfigSSO, MicrosoftAppConfigSSOUser
from urllib.parse import urlencode
from jwt.algorithms import RSAAlgorithm
from rest_framework_simplejwt.tokens import RefreshToken
from django.shortcuts import get_object_or_404, redirect
from progpt_backend.enums import Platform, UserType
from datetime import timedelta
from django.http import HttpResponse
from progpt_backend.utils import build_frontend_url, get_urls_subdomain
from accounts.models import Organization, OrganizationMember
import logging

logger = logging.getLogger(__name__)


SSO_CLIENT_ID = settings.MS_GRAPH_CLIENT_ID
SSO_REDIRECT_URI = settings.SSO_REDIRECT_URI
SSO_CLIENT_SECRET = settings.MS_GRAPH_CLIENT_SECRET


# MSAL (Microsoft Authentication Library)
class SSOConnectionAPIView(APIView):
    """
    Manage Microsoft SSO configuration for an organization.
    """

    # authentication_classes = [MainPlatformJWTAuthentication]
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def _validate_microsoft_app_credentials(self, app_id: str, tenant_id: str, app_secret: str) -> tuple[bool, str]:
        """
        Validate given Microsoft App credentials by requesting a token.
        Returns (True, None) if valid, otherwise (False, error_message).
        """
        try:
            app = msal.ConfidentialClientApplication(client_id=app_id, authority=f"https://login.microsoftonline.com/{tenant_id}", client_credential=app_secret)
            result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])

            if "access_token" in result:
                return True, None
            return False, result.get("error_description", "Unknown error")
        except Exception as e:
            return False, str(e)

    def get(self, request, org_id):
        """
        Retrieve the Microsoft SSO configuration for an organization.
        """
        # config = get_object_or_404(MicrosoftAppConfigSSO, organization_id=org_id)
        config = MicrosoftAppConfigSSO.objects.filter(organization_id=org_id).first()
        if not config:
            return Response({"is_sso_enabled": False}, status=status.HTTP_200_OK)
        serializer = MicrosoftAppConfigSSOSerializer(config)

        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request, org_id):
        """
        Create a new Microsoft SSO configuration.
        """
        serializer = MicrosoftAppConfigSSOSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        app_id = serializer.validated_data["application_id"]
        app_secret = serializer.validated_data["application_secret"]
        tenant_id = serializer.validated_data["tenant_id"]

        if MicrosoftAppConfigSSO.objects.filter(application_id=app_id).exists():
            return Response({"error": "Application already exists"}, status=status.HTTP_400_BAD_REQUEST)

        is_valid, error_msg = self._validate_microsoft_app_credentials(app_id, tenant_id, app_secret)
        if not is_valid:
            return Response({"error": error_msg}, status=status.HTTP_400_BAD_REQUEST)

        serializer.save(organization_id=org_id)

        return Response(
            {"data": serializer.data, "message": "Authentication successful"},
            status=status.HTTP_200_OK,
        )

    def patch(self, request, org_id):
        """
        Update Microsoft SSO configuration.
        """
        config = get_object_or_404(MicrosoftAppConfigSSO, organization_id=org_id)
        serializer = MicrosoftAppConfigSSOSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        # If trying to disable SSO, return early
        if "is_sso_enabled" in serializer.validated_data and not serializer.validated_data["is_sso_enabled"]:
            config.is_sso_enabled = False
            config.save(update_fields=["is_sso_enabled"])
            return Response({"message": "SSO disabled successfully", "is_sso_enabled": False}, status=status.HTTP_200_OK)

        # Extract updated or existing values
        app_id = serializer.validated_data.get("application_id", config.application_id)
        app_secret = serializer.validated_data.get("application_secret", config.application_secret)
        tenant_id = serializer.validated_data.get("tenant_id", config.tenant_id)

        # Check if any sensitive field changed — validate only if necessary
        needs_validation = any(field in serializer.validated_data for field in ["application_id", "application_secret", "tenant_id"])

        if needs_validation:
            is_valid, error_msg = self._validate_microsoft_app_credentials(app_id, tenant_id, app_secret)
            if not is_valid:
                return Response({"error": error_msg}, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()

        return Response(
            {"data": serializer.data, "message": "Updated successfully"},
            status=status.HTTP_200_OK,
        )


class MicrosoftLoginAPIView(APIView):
    """
    GET: Returns the Microsoft login URL for redirecting the user.
    """

    def get(self, request):
        auth_url = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
        sub_domain = get_urls_subdomain(request.headers.get("origin"))
        org = Organization.objects.filter(subdomain=sub_domain).first()
        sso = MicrosoftAppConfigSSO.objects.filter(organization=org).first()
        params = {"client_id": sso.application_id, "response_type": "code", "redirect_uri": sso.redirect_uri, "scope": "openid profile email offline_access User.Read", "response_mode": "query", "prompt": "select_account", "state": sub_domain}
        url = f"{auth_url}?{urlencode(params)}"
        return Response({"auth_url": url}, status=status.HTTP_200_OK)


# Helper to issue DRF JWT for a user
def issue_jwt_for_user(user):
    refresh = RefreshToken.for_user(user)
    refresh["user_type"] = UserType.END_USER
    refresh["platform"] = Platform.ENDUSER
    refresh["username"] = user.username
    refresh["email"] = user.email
    refresh.set_exp(lifetime=timedelta(days=7))
    access_token = str(refresh.access_token)  # Must convert to string
    refresh_token = str(refresh)  # Must convert to string
    return access_token, refresh_token


# ----------------------
# First-time login: Microsoft OAuth Callback
# ----------------------


# ✅ Microsoft OAuth2 Callback API
class MicrosoftCallbackAPIView(APIView):
    """
    Handles Microsoft OAuth2 callback — exchanges code, validates token,
    creates user, issues JWTs, and returns HTML page to frontend popup.
    """

    # FRONTEND_REDIRECT_URI = settings.CONVERSATION_FRONTEND_URL

    def get(self, request):
        code = request.GET.get("code")
        if not code:
            return HttpResponse("Missing 'code' parameter", status=400)
        subdomain = request.GET.get("state")

        # return Response()

        # Exchange authorization code for tokens
        organization_id = Organization.objects.filter(subdomain=subdomain).first()
        tenant_config = MicrosoftAppConfigSSO.objects.filter(organization_id=organization_id).first()
        token_url = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
        data = {
            "client_id": tenant_config.application_id,
            "client_secret": tenant_config.application_secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": tenant_config.redirect_uri,
        }

        token_resp = requests.post(token_url, data=data)
        tokens = token_resp.json()

        if "error" in tokens:
            return HttpResponse(f"Token exchange failed: {tokens.get('error_description')}", status=400)

        id_token = tokens.get("id_token")
        if not id_token:
            return HttpResponse("No ID token received", status=400)

        # Decode JWT header + payload (without signature yet)
        decoded_header = jwt.get_unverified_header(id_token)
        decoded_payload = jwt.decode(id_token, options={"verify_signature": False})
        tid = decoded_payload.get("tid")
        oid = decoded_payload.get("oid")
        email = decoded_payload.get("preferred_username")
        name = decoded_payload.get("name")
        organization_id = Organization.objects.get(subdomain=subdomain).id
        FRONTEND_URL = build_frontend_url(subdomain)

        if not OrganizationMember.objects.filter(organization_id=organization_id, email=email).exists():
            return redirect(f"{FRONTEND_URL}/microsoft-callback?error=UserNotRegistered")

        # Validate tenant configuration
        # tenant_config = MicrosoftAppConfigSSO.objects.filter(organization_id=organization_id, tenant_id=tid).first()
        if not tenant_config:
            return redirect(f"{FRONTEND_URL}/microsoft-callback?error=TenantNotRegistered")
        if not tenant_config.is_sso_enabled:
            return redirect(f"{FRONTEND_URL}/microsoft-callback?error=SSODisabled")

        # ✅ Verify signature using Microsoft JWKS
        try:
            discovery_url = f"https://login.microsoftonline.com/{tid}/v2.0/.well-known/openid-configuration"
            config_resp = requests.get(discovery_url).json()
            jwks = requests.get(config_resp["jwks_uri"]).json()
            issuer = config_resp["issuer"]

            public_key = None
            for key in jwks["keys"]:
                # print(key)
                if key["kid"] == decoded_header["kid"]:
                    public_key = RSAAlgorithm.from_jwk(key)
                    break

            if not public_key:
                raise Exception("Public key not found")

            jwt.decode(id_token, key=public_key, algorithms=["RS256"], audience=tenant_config.application_id, issuer=issuer)
        except Exception as e:
            print(str(e))
            return redirect(f"{FRONTEND_URL}/microsoft-callback?error=TokenValidationFailed")

        user = User.objects.filter(email=email).first()

        def get_ms_profile_photo(user_access_token, microsoft_user_instance):
            import requests
            from io import BytesIO
            from progpt_backend.aws import S3

            url = "https://graph.microsoft.com/v1.0/me/photo/$value"
            headers = {"Authorization": f"Bearer {user_access_token}"}

            resp = requests.get(url, headers=headers)

            if resp.status_code == 200:
                img_bytes = resp.content
                file_obj = BytesIO(img_bytes)
                file_obj.seek(0)

                # Build filename
                filename = f"sso-{user.email}.jpg"

                s3 = S3()
                if microsoft_user_instance.profile_image_url:
                    s3.delete(microsoft_user_instance.profile_image_url, filepath='profile')  # optional
                s3.post(filename=filename, file=file_obj, filepath='profile', to_be_compressed=True)  # optional
                return filename
            elif resp.status_code == 404:
                return None
            else:
                logger.error(f"Failed to fetch Microsoft profile photo: {resp.status_code} - {resp.text}")
                return None

        user = User.objects.get(email=email)
        obj, _ = MicrosoftAppConfigSSOUser.objects.update_or_create(
            user=user,
            defaults={
                "oid": oid,
                "tenant": tenant_config,
                "email": email,
                "name": name,
            },
        )
        try:
            file_name = get_ms_profile_photo(tokens["access_token"], obj)
            if file_name:
                obj.profile_image_url = file_name
                obj.save()
        except Exception as e:
            logger.error(f"Failed to fetch profile photo for user {email}: {str(e)}")
            # Continue with login process even if profile photo fetch fails

        # Issue JWT tokens
        access_token, refresh_token = issue_jwt_for_user(user)

        # Redirect to frontend with access token in query params
        query_params = urlencode({"success": True, "access_token": access_token, "user_email": email, "user_name": name, "organization_id": tenant_config.organization_id})
        response = redirect(f"{FRONTEND_URL}/microsoft-callback?{query_params}")

        # Set HttpOnly refresh token cookie
        cookie_max_age = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
        response.set_cookie(key='refreshToken', value=str(refresh_token), httponly=True, secure=getattr(settings, 'SECURE_COOKIE', False), samesite='Strict', max_age=cookie_max_age)

        return response
