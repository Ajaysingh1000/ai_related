import mimetypes
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from super_admin.models import Ticket
from super_admin.serializers import TicketSerializer
from super_admin.utils import apply_filters_and_pagination
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup
from progpt_backend.aws import S3


class TicketAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, pk=None):
        try:
            if pk:
                ticket = get_object_or_404(Ticket.objects.select_related('profile__user'), pk=pk)
                serializer = TicketSerializer(ticket)
                data = serializer.data

                # Add presigned URLs for images
                if ticket.image_urls:
                    s3_instance = S3()
                    image_urls = []
                    org_id = ticket.profile.created_organization.id if ticket.profile.created_organization else None
                    for filename in ticket.image_urls:
                        try:
                            mime_type, _ = mimetypes.guess_type(filename)
                            image_url = s3_instance.presigned_url(filename, f'tickets/{org_id}/{ticket.id}', 'inline', mime_type)
                            image_urls.append(image_url)
                        except Exception as e:
                            print(f'Error generating presigned URL for {filename}: {e}')
                    data['image_urls'] = image_urls
                else:
                    data['image_urls'] = []

                return Response(data)

            search_fields = ['title', 'description', 'profile__user__email', 'profile__user__first_name']
            filter_fields = {'contact_type': 'contact_type', 'profile': 'profile'}
            ordering_fields = ['title', 'contact_type', 'created_at', 'updated_at']

            queryset = Ticket.objects.select_related('profile__user')
            page, paginator = apply_filters_and_pagination(queryset, request, search_fields, filter_fields, ordering_fields, '-created_at')

            serializer = TicketSerializer(page, many=True)

            # Add presigned URLs for images in list view
            s3_instance = S3()
            tickets_dict = {ticket.id: ticket for ticket in page}
            for ticket_data in serializer.data:
                ticket = tickets_dict[ticket_data['id']]
                if ticket.image_urls:
                    image_urls = []
                    org_id = ticket.profile.created_organization.id if ticket.profile.created_organization else None
                    for filename in ticket.image_urls:
                        try:
                            mime_type, _ = mimetypes.guess_type(filename)
                            image_url = s3_instance.presigned_url(filename, f'tickets/{org_id}/{ticket.id}', 'inline', mime_type)
                            image_urls.append(image_url)
                        except Exception as e:
                            print(f'Error generating presigned URL for {filename}: {e}')
                    ticket_data['image_urls'] = image_urls
                else:
                    ticket_data['image_urls'] = []

            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            serializer = TicketSerializer(data=request.data)
            if serializer.is_valid():
                serializer.save()
                return Response({"msg": "Ticket created successfully", "data": serializer.data}, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request, pk):
        try:
            ticket = get_object_or_404(Ticket, pk=pk)
            serializer = TicketSerializer(ticket, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response({"msg": "Ticket updated successfully", "data": serializer.data}, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # def delete(self, request, pk):
    #     try:
    #         ticket = get_object_or_404(Ticket, pk=pk)
    #         ticket.delete()
    #         return Response(status=status.HTTP_204_NO_CONTENT)
    #     except Exception as e:
    #         return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
