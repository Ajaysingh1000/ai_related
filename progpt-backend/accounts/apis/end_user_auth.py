from django.contrib.auth.models import User
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenViewBase
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from datetime import datetime, timedelta
from accounts.serializers import LoginSerializer
from accounts.models import Profile, InvitationToken
from progpt_backend.utils import get_response_messages, is_valid_verification_link, token_has_expired, get_urls_subdomain
from rest_framework.decorators import api_view
from accounts.models import OrganizationMember, Organization
from projects.models import ProjectMember, Project
from accounts.serializers import ProfileSecurityBodySerializer
from django.contrib.auth.hashers import check_password
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import EndUserPlatformJWTAuthentication
from progpt_backend.custom_permissions import IsEndUser
from progpt_backend.enums import Platform, UserType

from urllib.parse import urlparse

MESSAGES = get_response_messages()


class EndUserLoginView(APIView):
    def post(self, request):
        try:
            email = request.data.get('email').lower()
            password = request.data.get('password')
            origin_url = request.headers.get("origin")
            subdomain = get_urls_subdomain(origin_url)
            organization_id = Organization.objects.get(subdomain=subdomain).id

            if not email or not password:
                return Response({'error': 'Email and password required'}, status=status.HTTP_400_BAD_REQUEST)

            user = authenticate(request, username=email, password=password)

            if not user:
                return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)

            if not OrganizationMember.objects.filter(organization_id=organization_id, user=user.profile, invitation_accepted=True).exists():
                return Response({'error': 'You are not authorized.'}, status=status.HTTP_401_UNAUTHORIZED)
            # ALLOW BOTH user types for end user platform
            try:
                profile = Profile.objects.get(user=user)
                is_end_user = profile.is_end_user
                # organization = Organization.objects.filter(owner=profile.pk)
                user_type = 'end_user' if is_end_user else 'main_user'
            except Profile.DoesNotExist:
                return Response({'error': 'User profile not found'}, status=status.HTTP_403_FORBIDDEN)

            # Generate JWT token with platform claim = 'enduser'
            refresh = RefreshToken.for_user(user)
            refresh['platform'] = Platform.ENDUSER  # Platform-specific claim
            refresh['user_type'] = UserType.END_USER if is_end_user else UserType.MAIN_USER
            refresh['username'] = user.username
            refresh['email'] = user.email
            refresh.set_exp(lifetime=timedelta(days=7))

            # Update last login
            user.last_login = datetime.now()
            user.save()

            # Set refresh token in HTTP-only cookie
            response = Response({'success': True, 'access_token': str(refresh.access_token), 'organization_id': organization_id, 'user_id': user.id, 'email': user.email, 'is_end_user': is_end_user, 'platform': Platform.ENDUSER}, status=status.HTTP_200_OK)

            response.set_cookie('refreshToken', str(refresh), httponly=True, secure=True, samesite='None', max_age=int(timedelta(days=7).total_seconds()), path='/')

            return response
        except Exception as e:
            return Response({'error': f'something went wrong {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PATCH'])
def end_user_verification(request):
    try:
        token_id = request.data.get('invitation_token')
        if not token_id:
            return Response({'error': 'Invitation token is required'}, status=status.HTTP_400_BAD_REQUEST)

        origin_url = request.headers.get("origin")
        subdomain = get_urls_subdomain(origin_url)

        organization = Organization.objects.filter(subdomain=subdomain).first()
        if not organization:
            return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)

        organization_id = organization.id

        invitation_token = InvitationToken.objects.filter(id=token_id).first()
        if not invitation_token:
            return Response({'error': 'Invitation token not found'}, status=status.HTTP_404_NOT_FOUND)

        if token_has_expired(invitation_token.created_at):
            invitation_token.delete()
            return Response({'error': 'Invitation token expired'}, status=status.HTTP_400_BAD_REQUEST)

        # Handle organization member
        if invitation_token.organization_member_id:
            org_member = OrganizationMember.objects.filter(id=invitation_token.organization_member_id).first()

            if not org_member or org_member.organization_id != organization_id:
                return Response({'error': 'Access denied'}, status=status.HTTP_403_FORBIDDEN)

            org_member.invitation_accepted = True
            org_member.save(update_fields=['invitation_accepted'])

        # Handle project member
        if invitation_token.project_member_id:
            project_member = ProjectMember.objects.filter(id=invitation_token.project_member_id).first()

            if not project_member or project_member.organization_id != organization_id:
                return Response({'error': 'Access denied'}, status=status.HTTP_403_FORBIDDEN)

            project_member.invitation_accepted = True
            project_member.save(update_fields=['invitation_accepted'])

        # Activate user
        User.objects.filter(email=invitation_token.invitee_email, is_active=False).update(is_active=True)

        invitation_token.delete()
        return Response({"success": True, "message": "Invitation verified successfully"}, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({'error': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EndUserChangePassword(APIView):
    authentication_classes = [EndUserPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsEndUser]

    def post(self, request):
        email = request.user.email
        serializer = ProfileSecurityBodySerializer(data=request.data)

        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        old_password = serializer.validated_data.get('old_password')
        new_password = serializer.validated_data.get('new_password')
        confirm_password = serializer.validated_data.get('confirm_password')

        try:
            user_instance = User.objects.get(email=email)

            if not check_password(old_password, user_instance.password):
                return Response(
                    {'error': MESSAGES.get('profile.password-invalid', '')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if new_password != confirm_password:
                return Response(
                    {'error': MESSAGES.get('profile.match-password-val', '')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user = request.user
            user.set_password(new_password)
            user.save()

            return Response(
                {'success': MESSAGES.get('success.updated-msg', '')},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class EndUserTokenRefreshView(TokenViewBase):
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get('refreshToken') or request.data.get('refresh')

        if not refresh_token:
            return Response({'error': 'Refresh token required'}, status=status.HTTP_400_BAD_REQUEST)

        # Add refresh token to request data
        data = {'refresh': refresh_token}
        serializer = TokenRefreshSerializer(data=data)

        try:
            serializer.is_valid(raise_exception=True)
            return Response(serializer.validated_data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': 'Invalid or expired refresh token'}, status=status.HTTP_401_UNAUTHORIZED)
