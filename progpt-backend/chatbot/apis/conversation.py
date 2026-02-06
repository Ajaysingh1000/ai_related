import os
import csv
import io
import json
import ast
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication, BothPlatformAuthentication
from rest_framework.permissions import IsAuthenticated
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from progpt_backend.utils import log_event, get_response_messages
from projects.models import EventLog
from progpt_backend.custom_permissions import IsMainPlatformUser, AllowBothUserTypes
from progpt_backend.enums import Platform
from accounts.models import OrganizationMember

MESSAGES = get_response_messages()
from chatbot.swagger import (
    patch_rename_conversation_schema,
    export_all_conversation_schema,
    export_conversation_schema,
    delete_conversation_schema,
)
from chatbot.models import ChatConversation, ChatMessage, ChatUnanswered
from chatbot.serializers import (
    RenameChatConversationSerializer,
    ExportAllConversationSerializer,
    ExportConversationSerializers,
)
from projects.models import Project, ProjectSetting, ProjectMember


class RenameConversationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @patch_rename_conversation_schema
    def patch(self, request, id):
        try:
            chat_instance = ChatConversation.objects.get(id=id, user=request.user)
        except ChatConversation.DoesNotExist:
            return Response(
                {'error': 'ChatConversation not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = RenameChatConversationSerializer(chat_instance, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(
                {'message': 'Conversation renamed successfully.'},
                status=status.HTTP_200_OK,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ExportAllConversationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @export_all_conversation_schema
    def get(self, request):
        data = request.query_params
        serializer = ExportAllConversationSerializer(data=data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        id = serializer.validated_data.get('id')
        user = request.user

        # First check if project exists
        try:
            project = Project.objects.get(id=id)
        except Project.DoesNotExist:
            return Response({'error': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        # Then check authorization
        is_user_authorized = ProjectMember.objects.filter(project_id=id, user=user.profile, invitation_accepted=True).exists()

        if not is_user_authorized:
            return Response(
                {'error': 'You do not have permission to access this project'},
                status=status.HTTP_403_FORBIDDEN,
            )

        conversations = ChatConversation.objects.filter(project=project)

        csv_buffer = io.StringIO()
        csv_writer = csv.writer(csv_buffer)
        csv_writer.writerow(['conversation_name', 'user_message', 'bot_message', 'citation'])

        for conversation in conversations:
            messages = ChatMessage.objects.filter(conversation=conversation).order_by('created_at')
            for message in messages:
                message_dict = ast.literal_eval(str(message.bot_message))
                csv_writer.writerow(
                    [
                        conversation.conversation_name,
                        message.user_message,
                        message_dict['bot_message'],
                        message_dict.get('citation', ''),
                    ]
                )

        csv_string = csv_buffer.getvalue()
        csv_buffer.close()
        csv_file_name = f'all_conversations_{id}.csv'
        log_event(user=request.user, project=project, event_type=EventLog.EXPORT, message='Conversation exported')
        return Response({"filename": csv_file_name, "content": csv_string}, status=status.HTTP_200_OK)


class ExportConversationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @export_conversation_schema
    def get(self, request):
        data = request.query_params
        reqSerializer = ExportConversationSerializers(data=data)

        if not reqSerializer.is_valid():
            return Response(reqSerializer.errors, status=status.HTTP_400_BAD_REQUEST)

        chat_id = reqSerializer.validated_data.get('chat_id')
        id = reqSerializer.validated_data.get('id')
        user = request.user
        is_user_authorized = ProjectMember.objects.filter(project_id=id, user=user.profile, invitation_accepted=True).exists()

        if not is_user_authorized:
            return Response(
                {'error': 'You do not have permission to access this project'},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            project = Project.objects.get(id=id)
        except Project.DoesNotExist:
            return Response({'error': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        try:
            conversation = ChatConversation.objects.get(id=chat_id, project=project)
        except ChatConversation.DoesNotExist:
            return Response(
                {'error': 'Conversation not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        csv_buffer = io.StringIO()
        csv_writer = csv.writer(csv_buffer)
        csv_writer.writerow(['user_message', 'bot_message', 'citation'])

        messages = ChatMessage.objects.filter(conversation=conversation).order_by('created_at')

        for message in messages:
            message_dict = ast.literal_eval(str(message.bot_message))
            csv_writer.writerow(
                [
                    message.user_message,
                    message_dict['bot_message'],
                    message_dict.get('citation', ''),
                ]
            )
        csv_string = csv_buffer.getvalue()
        csv_buffer.close()
        csv_file_name = f'conversation_{chat_id}.csv'
        return Response({"filename": csv_file_name, "content": csv_string}, status=status.HTTP_200_OK)


class DeleteConversationView(APIView):
    authentication_classes = [BothPlatformAuthentication]
    permission_classes = [AllowBothUserTypes]

    @delete_conversation_schema
    def delete(self, request, id):
        if not request.user.is_authenticated:
            return Response(
                {'error': 'Authentication required'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            conversation_instance = ChatConversation.objects.get(id=id)
        except ChatConversation.DoesNotExist:
            return Response(
                {'error': 'Conversation not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Determine organization_id
        if conversation_instance.project:
            organization_id = conversation_instance.project.organization_id
        else:
            # Global conversation - get org from conversation user's profile
            organization_id = conversation_instance.organization.pk

        # Check platform and permissions
        platform = getattr(request.user, 'platform', None) if request.user.is_authenticated else None

        if platform == Platform.ENDUSER:
            # End users can only delete their own conversations
            if conversation_instance.user.id != request.user.id:
                return Response(
                    {'error': 'You can only delete your own conversations'},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            # Main platform - check org/project permissions
            org_member = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user=request.user.profile,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).first()

            if org_member:
                # Org owners/admins can delete any conversation
                pass
            elif conversation_instance.project is None:
                # Global conversation - only org owners/admins can delete
                return Response(
                    {'error': 'Only organization owners and admins can delete global conversations'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            else:
                # Project conversation - check project membership
                is_project_member = ProjectMember.objects.filter(
                    project=conversation_instance.project,
                    user=request.user.profile,
                    invitation_accepted=True,
                ).exists()

                if not is_project_member:
                    return Response(
                        {'error': MESSAGES['error.agent.access_denied']},
                        status=status.HTTP_403_FORBIDDEN,
                    )

        conversation_instance.delete()
        return Response(
            {'success': True, 'message': 'Conversation deleted successfully'},
            status=status.HTTP_200_OK,
        )
