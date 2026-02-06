from django.contrib.auth.models import User
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from datetime import datetime

# from progpt_backend.common_langcain_qa import delete_projects
from progpt_backend.emails import SendUserEmail
from progpt_backend.utils import (
    get_response_messages,
    is_valid_verification_link,
)

from accounts.serializers import UserSerializer, LoginSerializer
from accounts.const import (
    EMAIL_DESCRIPTION_FORGET_PASSWORD,
    EMAIL_DESCRIPTION_REGISTER_USER,
    EMAIL_DESCRIPTION_RESEND_VERIFICATION_MAIL,
)
from accounts.swagger import login_schema
from accounts.models import Profile
from progpt_backend.enums import Platform, UserType

MESSAGES = get_response_messages()


class LoginView(APIView):
    def get(self, request):
        if request.user.is_authenticated:
            return Response({'message': 'Logged in'}, status=status.HTTP_200_OK)
        else:
            return Response({'message': 'Logged in'}, status=status.HTTP_200_OK)

    @login_schema
    def post(self, request):
        try:
            user_serializer = LoginSerializer(data=request.data)

            if not user_serializer.is_valid():
                return Response(
                    {'error': user_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            email = user_serializer.validated_data.get('email').lower()
            password = user_serializer.validated_data.get('password')

            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                return Response(
                    {'error': MESSAGES.get('chat.user-not-found')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                profile_instance = Profile.objects.get(user=user)
                if profile_instance.is_account_deleted:
                    return Response(
                        {'error': MESSAGES.get('chat.user-not-found')},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if not profile_instance.is_active:
                    profile_instance.is_active = True
                    profile_instance.save(update_fields=['is_active'])
            except Exception as e:
                return Response({'error': MESSAGES.get('sign-in.email-verify-error')}, status=status.HTTP_400_BAD_REQUEST)

            if profile_instance.is_end_user:
                return Response(
                    {'error': MESSAGES.get('chat.user-not-found')},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # check password is correct
            authenticated_user = authenticate(request, username=email, password=password)
            if authenticated_user is None:
                return Response(
                    {'error': MESSAGES.get('sign-in.invalid-credentials')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # check is verified
            if not user.is_active:
                return Response(
                    {'error': MESSAGES.get('sign-in.email-verify-error')},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            refresh = RefreshToken.for_user(authenticated_user)

            # refresh = RefreshToken.for_user(user)
            refresh['platform'] = Platform.MAIN  # Platform-specific claim
            refresh['user_type'] = UserType.MAIN_USER
            is_first_login = user.last_login is None
            user.last_login = datetime.now()
            user.save()

            # Get the last selected organization if any
            last_selected_org = None
            if hasattr(user, 'profile') and user.profile.last_selected_organization:
                org = user.profile.last_selected_organization
                last_selected_org = {'id': str(org.id), 'name': org.name, 'logo': org.logo}

            return Response({'refresh': str(refresh), 'access': str(refresh.access_token), 'is_first_login': is_first_login, 'last_selected_organization': last_selected_org})
        except Exception as e:
            return Response(
                {'error': f'something went wrong \n {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )
