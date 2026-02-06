from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User, Group
from rest_framework.permissions import IsAuthenticated
from super_admin.utils import apply_filters_and_pagination
from super_admin.serializers import SuperAdminUserSerializer, SuperAdminUserUpdateSerializer
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from progpt_backend.emails import SendUserEmail
from accounts.models import Organization


class SuperAdminUsersAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, pk=None):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)
            if pk:
                superuser = get_object_or_404(User.objects.filter(groups__name='super admin').distinct(), pk=pk)
                serializer = SuperAdminUserSerializer(superuser)
                return Response(serializer.data)

            search_fields = ['email', 'first_name', 'last_name']
            filter_fields = {'is_active': 'is_active', 'is_superuser': 'is_superuser'}
            ordering_fields = ['date_joined', 'email', 'first_name', 'is_active']

            queryset = User.objects.filter(groups__name='super admin').distinct()
            page, paginator = apply_filters_and_pagination(queryset, request, search_fields, filter_fields, ordering_fields, '-date_joined')

            serializer = SuperAdminUserSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)
            serializer = SuperAdminUserSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            email = serializer.validated_data.get('email').lower()
            if User.objects.filter(email=email).exists():
                return Response({'error': 'User with this email already exists'}, status=status.HTTP_409_CONFLICT)

            user = serializer.save()
            user.username = email
            user.is_active = True
            user.save()

            group = Group.objects.get(name='super admin')

            user.groups.add(group)

            SendUserEmail(
                to_email=email,
                email_type='super_admin:add_super_admin',
                username=user.first_name,
                Extra_info={
                    'password': serializer.validated_data.get('password', ''),
                },
            )

            org, created = Organization.objects.get_or_create(name='super_admin', owner=-1, subdomain='super-admin', defaults={'is_active': True})

            return Response({'message': 'Super admin user created successfully', 'user_id': user.id}, status=status.HTTP_201_CREATED)

        except Group.DoesNotExist:
            return Response({'error': 'Super Admin group does not exist'}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)
            user = get_object_or_404(User.objects.filter(groups__name='super admin').distinct(), pk=pk)

            serializer = SuperAdminUserUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            validated_data = serializer.validated_data
            new_email = validated_data.get('email')
            new_password = validated_data.get('password')
            old_password = validated_data.get('old_password')

            # Check email uniqueness
            if new_email and new_email.lower() != user.email.lower():
                if User.objects.filter(email=new_email.lower()).exists():
                    return Response({'error': 'User with this email already exists'}, status=status.HTTP_409_CONFLICT)

            # Handle password update
            if new_password:
                if not old_password:
                    return Response({'error': 'Old password is required to set new password'}, status=status.HTTP_400_BAD_REQUEST)
                if not user.check_password(old_password):
                    return Response({'error': 'Old password is incorrect'}, status=status.HTTP_400_BAD_REQUEST)

                # Validate new password strength
                try:
                    validate_password(new_password, user)
                except ValidationError as e:
                    return Response({'error': e.messages}, status=status.HTTP_400_BAD_REQUEST)

                user.set_password(new_password)

            if new_email:
                user.email = new_email.lower()
                user.username = new_email.lower()

            for field in ('first_name', 'last_name'):
                if field in validated_data:
                    setattr(user, field, validated_data[field])

            user.save()

            return Response({'message': 'User updated successfully'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)
            user = get_object_or_404(User.objects.filter(groups__name='super admin').distinct(), pk=pk)
            user.is_active = False
            user.save(update_fields=['is_active'])
            return Response({'message': 'User deactivated successfully'}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
