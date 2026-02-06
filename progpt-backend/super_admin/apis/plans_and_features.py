from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.db.models import Count
from accounts.models import PlansAndFeature
from super_admin.serializers import PlansAndFeatureSerializer
from super_admin.utils import apply_filters_and_pagination
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup


class PlansAndFeatureAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, pk=None):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if pk:
                plan = get_object_or_404(PlansAndFeature.objects.annotate(user_count=Count('featureaccess')), pk=pk)
                serializer = PlansAndFeatureSerializer(plan)
                return Response(serializer.data)

            search_fields = ['name']
            filter_fields = {'is_active': 'is_active'}
            ordering_fields = ['name', 'price', 'is_active']

            queryset = PlansAndFeature.objects.annotate(user_count=Count('featureaccess'))
            page, paginator = apply_filters_and_pagination(queryset, request, search_fields, filter_fields, ordering_fields, 'name')

            serializer = PlansAndFeatureSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            serializer = PlansAndFeatureSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response({"msg": "Plan created successfully", "data": serializer.data}, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            plan = get_object_or_404(PlansAndFeature, pk=pk)
            serializer = PlansAndFeatureSerializer(plan, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response({"msg": "Plan updated successfully", "data": serializer.data}, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if not PlansAndFeature.objects.filter(pk=pk, is_active=True).exists():
                return Response({'error': 'Plan not found or already inactive'}, status=status.HTTP_404_NOT_FOUND)

            plan = get_object_or_404(PlansAndFeature, pk=pk)
            plan.is_active = False
            plan.save(update_fields=['is_active'])
            return Response({"msg": "Plan deactivated successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
