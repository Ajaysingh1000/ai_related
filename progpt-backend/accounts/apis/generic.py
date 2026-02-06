import os
from django.contrib.auth.models import User
import mimetypes

# from datetime import datetime
from rest_framework.response import Response
from rest_framework import status
from django.contrib.auth.hashers import check_password
from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
)
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from progpt_backend.custom_permissions import IsMainPlatformUser
from rest_framework.views import APIView

from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.utils import get_response_messages, log_event
from accounts.serializers import ProfileSecurityBodySerializer, TicketSerializer, PublicContactSerializer
from accounts.swagger import profile_security_schema, delete_account_schema
from projects.models import DataSource, Project
from chatbot.models import ChatConversation
from rest_framework.authtoken.models import Token
from accounts.models import Profile, Organization, OrganizationMember
from progpt_backend.aws import S3
from super_admin.models import Ticket
from progpt_backend.emails import SendUserEmail
from django.conf import settings


MESSAGES = get_response_messages()


@profile_security_schema
@api_view(['POST'])
@permission_classes([IsAuthenticated, IsMainPlatformUser])
@authentication_classes([MainPlatformJWTAuthentication])
def profile_security(request):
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


class DeleteAccountView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def delete_all_data_source(self, user):
        try:
            data_source_ids_list = DataSource.objects.filter(project__user=user).values_list('id', flat=True)
            for ds_id in data_source_ids_list:
                data_source_instance = DataSource.objects.get(id=ds_id)
                if data_source_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
                    file_path = data_source_instance.data_url
                    delete_embeddings(data_source_instance)

                    if os.path.exists(file_path):
                        os.remove(file_path)
                        print({'message': 'In datasource delete override File deleted successfully.'})
                    else:
                        print({'detail': 'File not found.'})
                elif data_source_instance.type == DataSource.Confluence:
                    to_delete = data_source_instance.data_url
                    delete_embeddings(data_source_instance)
                elif data_source_instance.type == DataSource.WebURL:
                    delete_embeddings(data_source_instance)
                request_user = User.objects.get(email=user.email)
                log_event(
                    data_source=data_source_instance,
                    project=(data_source_instance.project if data_source_instance else None),
                    event_type='deleted',
                    user=request_user,
                )

                data_source_instance.delete()

        except Exception as e:
            raise Exception(str(e))

    @delete_account_schema
    def delete(self, request):
        try:
            user = request.user

            # 1. delete all data source + delete embeddings + created event logs
            self.delete_all_data_source(user)

            try:
                profile_instance = Profile.objects.get(user=user)
                path_profile_img = profile_instance.profile_image_url
                s3_instance = S3()
                s3_instance.delete(path_profile_img, 'profile')
            except Exception as e:
                print(f'error: In profile image delete {str(e)}')
            # 2. cascaded delete projects, others
            Project.objects.filter(user=user).delete()
            ChatConversation.objects.filter(user=user).delete()
            Token.objects.filter(user=user).delete()
            Profile.objects.filter(user=user).delete()

            Profile.objects.create(
                user=user,
                is_account_deleted=True,
                free_plan_used=True,
            )

            user.is_active = False
            user.save()

            # user.delete()
            return Response(
                {'message': 'Account deleted successfully.'},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class CreateTicketView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request):
        try:
            profile = Profile.objects.get(user=request.user)
            tickets = Ticket.objects.filter(profile=profile).order_by('-created_at')
            serializer = TicketSerializer(tickets, many=True)

            # Add presigned URLs for images
            s3_instance = S3()
            tickets_dict = {ticket.id: ticket for ticket in tickets}
            for ticket_data in serializer.data:
                ticket = tickets_dict[ticket_data['id']]
                if ticket.image_urls:
                    image_urls = []
                    for filename in ticket.image_urls:
                        try:
                            mime_type, _ = mimetypes.guess_type(filename)
                            org_id = ticket.profile.created_organization.id if ticket.profile.created_organization else None
                            image_url = s3_instance.presigned_url(filename, f'tickets/{org_id}/{ticket.id}', 'inline', mime_type)
                            image_urls.append(image_url)
                        except Exception as e:
                            print(f'Error generating presigned URL for {filename}: {e}')
                    ticket_data['image_urls'] = image_urls
                else:
                    ticket_data['image_urls'] = []

            return Response({'data': serializer.data}, status=status.HTTP_200_OK)
        except Profile.DoesNotExist:
            return Response({'error': 'Profile does not exist.'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            profile = Profile.objects.get(user=request.user)
            serializer = TicketSerializer(data=request.data)

            if not serializer.is_valid():
                return Response(
                    {'error': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            validated_data = serializer.validated_data

            # Check organization membership if organization_id is provided
            organization = None
            member_role = None
            organization_id = validated_data.get('organization_id')
            if organization_id:
                try:
                    organization = Organization.objects.get(id=organization_id)
                    org_member = OrganizationMember.objects.filter(user=profile, organization=organization).first()
                    if not org_member:
                        return Response({'error': 'You are not a member of this organization.'}, status=status.HTTP_403_FORBIDDEN)
                    member_role = org_member.role
                except Organization.DoesNotExist:
                    return Response({'error': 'Organization does not exist.'}, status=status.HTTP_404_NOT_FOUND)

            if validated_data['contact_type'] == Ticket.ContactType.CALL and not validated_data.get('phone_number'):
                return Response(
                    {'error': 'Phone number is required for call request.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if validated_data['contact_type'] == Ticket.ContactType.PLAN_REQUEST and not validated_data.get('plan_name'):
                return Response(
                    {'error': 'Plan name is required for plan request.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            ticket = Ticket.objects.create(
                profile=profile,
                title=validated_data.get('title', ''),
                description=validated_data['description'],
                contact_type=validated_data['contact_type'],
                plan_name=validated_data.get('plan_name', ''),
            )

            # Handle image uploads
            image_filenames = []
            image_urls = []
            images = request.FILES.getlist('images')
            if images:
                s3_instance = S3()
                for image in images:
                    s3_instance.post(image.name, image, f'tickets/{organization_id}/{ticket.id}')
                    image_filenames.append(image.name)
                    image_url = s3_instance.presigned_url(image.name, f'tickets/{organization_id}/{ticket.id}', 'inline', image.content_type)
                    image_urls.append(image_url)

                ticket.image_urls = image_filenames
                ticket.save()

            # Send email to support
            try:
                SendUserEmail(
                    to_email=settings.SUPPORT_EMAIL,
                    email_type='ticket',
                    username=request.user.get_full_name(),
                    Extra_info={
                        'email': profile.user.email,
                        'ticket': ticket,
                        'phone_number': validated_data.get('phone_number', ''),
                        'org_name': organization.name if organization else '',
                        'member_role': member_role if member_role else '',
                        'plan_name': validated_data.get('plan_name', ''),
                        'image_urls': image_urls,
                    },
                )
            except Exception as e:
                print(f'Failed to send support email: {e}')

            return Response(
                {
                    'message': 'Ticket created successfully.',
                    'ticket_id': ticket.id,
                },
                status=status.HTTP_201_CREATED,
            )

        except Profile.DoesNotExist:
            return Response({'error': 'Profile does not exist.'}, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class PublicContactView(APIView):

    def post(self, request):
        try:
            serializer = PublicContactSerializer(data=request.data)

            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            validated_data = serializer.validated_data

            Ticket.objects.create(
                profile=None, contact_type=Ticket.ContactType.CONTACT_FORM, title=validated_data['subject'], description=f"Name: {validated_data['name']}\nEmail: {validated_data['email']}\nContact: {validated_data.get('contact_number', 'N/A')}\n\nMessage:\n{validated_data['message']}"
            )

            return Response({'message': 'Your query has been submitted successfully'}, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
