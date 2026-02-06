from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication.api_key_authentication import BothPlatformAuthentication, MainPlatformJWTAuthentication, EndUserPlatformJWTAuthentication
from progpt_backend.custom_permissions.IsEndUser import AllowBothUserTypes, IsEndUser
from progpt_backend.custom_permissions.IsMainPlatformUser import IsMainPlatformUser
from progpt_backend.enums import Platform, UserType
from chatbot.models import ChatConversation, ChatMessage
from accounts.models import Profile
from django.db.models import Q
from projects.models import Project


class AllConversationList(APIView):
    permission_classes = [IsAuthenticated, AllowBothUserTypes]
    authentication_classes = [BothPlatformAuthentication]

    def get(self, request, organization_id):
        try:
            channel_filter = request.query_params.get('channel', None)
            agent_filter = request.query_params.get('agent_title', None)
            status_filter = request.query_params.get('status', None)

            all_conversations = ChatConversation.objects.select_related(
                'user', 'project', 'project_lead'
            ).filter(organization_id=organization_id).order_by('-updated_at')

            # Filter by user if end user platform
            if hasattr(request.user, 'platform') and request.user.platform == Platform.ENDUSER:
                all_conversations = all_conversations.filter(user=request.user)

            if channel_filter:
                all_conversations = all_conversations.filter(channel=channel_filter)

            if agent_filter:
                if agent_filter == 'global':
                    all_conversations = all_conversations.filter(project=None)
                else:
                    all_conversations = all_conversations.filter(project__name=agent_filter)

            if status_filter:
                all_conversations = all_conversations.filter(status=status_filter)

            chat_conversation_list = [
                {
                    "channel": conversation.get_channel_display(),
                    "channel_conversation_id": conversation.channel_conversation_id,
                    "summary": conversation.summary,
                    "is_external": conversation.is_external,
                    "id": str(conversation.id),
                    "user_id": conversation.user.id if conversation.user else None,
                    "project_id": str(conversation.project.id) if conversation.project else None,
                    "project_name": str(conversation.project.name) if conversation.project else 'Global',
                    "created_at": conversation.created_at.isoformat(),
                    "updated_at": conversation.updated_at.isoformat(),
                    "conversation_name": conversation.conversation_name,
                    "name_show": conversation.name_show,
                    "project_lead_id": conversation.project_lead.id if conversation.project_lead else None,
                    "is_share_enabled": conversation.is_share_enabled,
                    "status": conversation.status,
                }
                for conversation in all_conversations
            ]
            agent_filter_options = list(Project.objects.filter(organization_id=organization_id).values_list('name', flat=True))
            agent_filter_options.append('global')

            return Response({"success": True, "data": chat_conversation_list, 'agent_filter_options': agent_filter_options}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ConversationDetail(APIView):
    permission_classes = [IsAuthenticated, AllowBothUserTypes]
    authentication_classes = [BothPlatformAuthentication]

    def get(self, request, organization_id, conversation_id):
        try:
            conversation = ChatConversation.objects.get(id=conversation_id, project__organization_id=organization_id)

            # Filter by user if end user platform
            if hasattr(request.user, 'platform') and request.user.platform == Platform.ENDUSER:
                if conversation.user != request.user:
                    return Response({'error': 'Access denied'}, status=status.HTTP_403_FORBIDDEN)

            messages = ChatMessage.objects.filter(conversation=conversation).order_by('created_at')

            conversation_data = {
                "id": str(conversation.id),
                "conversation_name": conversation.conversation_name,
                "channel": conversation.channel,
                "status": conversation.status,
                "created_at": conversation.created_at.isoformat(),
                "messages": [{"id": str(msg.id), "user_message": msg.user_message, "bot_message": msg.bot_message, "created_at": msg.created_at.isoformat(), "is_liked": msg.is_liked, "is_disliked": msg.is_disliked} for msg in messages],
            }

            return Response(conversation_data, status=status.HTTP_200_OK)
        except ChatConversation.DoesNotExist:
            return Response({'error': 'Conversation not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EndUserConversationList(APIView):
    permission_classes = [IsAuthenticated, IsEndUser]
    authentication_classes = [EndUserPlatformJWTAuthentication]

    def get(self, request, organization_id):
        try:
            conversations = ChatConversation.objects.filter(project__organization_id=organization_id, user=request.user).order_by('-updated_at')

            conversation_list = []
            for conversation in conversations:
                conversation_list.append(
                    {"id": str(conversation.id), "conversation_name": conversation.conversation_name, "channel": conversation.channel, "created_at": conversation.created_at.isoformat(), "updated_at": conversation.updated_at.isoformat(), "is_share_enabled": conversation.is_share_enabled}
                )

            return Response(conversation_list, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class MainPlatformConversationList(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request, organization_id):
        try:
            conversations = ChatConversation.objects.filter(project__organization_id=organization_id).order_by('-updated_at')

            conversation_list = []
            for conversation in conversations:
                conversation_list.append(
                    {
                        "id": str(conversation.id),
                        "conversation_name": conversation.conversation_name,
                        "name_show": conversation.name_show,
                        "channel": conversation.channel,
                        "status": conversation.status,
                        "is_external": conversation.is_external,
                        "user_id": conversation.user.id if conversation.user else None,
                        "project_id": str(conversation.project.id) if conversation.project else None,
                        "created_at": conversation.created_at.isoformat(),
                        "updated_at": conversation.updated_at.isoformat(),
                        "feedback_score": conversation.feedback_score,
                        "is_share_enabled": conversation.is_share_enabled,
                    }
                )

            return Response(conversation_list, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
