from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from progpt_backend.enums import Platform


class SuperAdminLoginAPIView(APIView):
    def post(self, request):
        try:
            email = request.data.get('email')
            password = request.data.get('password')

            if not email or not password:
                return Response({'error': 'Email and password required'}, status=status.HTTP_400_BAD_REQUEST)

            # Validate email format
            try:
                validate_email(email)
            except ValidationError:
                return Response({'error': 'Invalid email format'}, status=status.HTTP_400_BAD_REQUEST)

            # Normalize email and verify user exists
            email = email.lower().strip()
            if not User.objects.filter(email=email).exists():
                return Response({'error': 'User not exist'}, status=status.HTTP_401_UNAUTHORIZED)

            user = authenticate(request, username=email, password=password)

            if not user:
                return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)

            if not user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if not user.groups.filter(name='super admin').exists():
                return Response({'error': 'Access denied. Super admin privileges required'}, status=status.HTTP_403_FORBIDDEN)

            user.last_login = timezone.now()
            user.save(update_fields=['last_login'])

            refresh = RefreshToken.for_user(user)
            refresh['platform'] = Platform.SUPERADMIN   # Platform-specific claim for super admin

            return Response(
                {
                    'message': 'Login successful',
                    'access_token': str(refresh.access_token),
                    'refresh_token': str(refresh),
                    'user': {
                        'email': user.email,
                        'first_name': user.first_name,
                        'last_name': user.last_name,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
