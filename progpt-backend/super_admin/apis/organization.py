from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from accounts.models import Organization, OrganizationMember
from super_admin.serializers import OrganizationSerializer, OrganizationMemberSerializer
from super_admin.utils import apply_filters_and_pagination
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup


class OrganizationAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, pk=None):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if pk:
                org = get_object_or_404(Organization, pk=pk)
                serializer = OrganizationSerializer(org)
                return Response(serializer.data)

            search_fields = ['name']
            filter_fields = {}
            ordering_fields = ['name', 'created_at', 'updated_at']

            page, paginator = apply_filters_and_pagination(Organization, request, search_fields, filter_fields, ordering_fields, '-created_at')

            serializer = OrganizationSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            serializer = OrganizationSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            org = get_object_or_404(Organization, pk=pk)
            serializer = OrganizationSerializer(org, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            org = get_object_or_404(Organization, pk=pk)
            org.is_active = False
            org.save(update_fields=['is_active'])
            return Response({"msg": "Organization deleted successfully"}, status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class OrganizationMemberAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, pk=None):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if pk:
                member = get_object_or_404(OrganizationMember.objects.select_related('user__user', 'organization'), pk=pk)
                serializer = OrganizationMemberSerializer(member)
                return Response(serializer.data)

            search_fields = ['email', 'user__user__first_name', 'user__user__last_name', 'organization__name']
            filter_fields = {'role': 'role', 'invitation_accepted': 'invitation_accepted', 'organization_id': 'organization'}
            ordering_fields = ['email', 'role', 'added_to_organization', 'invitation_accepted']

            queryset = OrganizationMember.objects.select_related('user__user', 'organization')
            page, paginator = apply_filters_and_pagination(queryset, request, search_fields, filter_fields, ordering_fields, '-added_to_organization')

            serializer = OrganizationMemberSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
