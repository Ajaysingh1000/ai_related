import traceback
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework import status
from chatbot.models import ChatMessage, ProjectLead, ChatConversation
from django.db.models import Count, Q
from analytics.swagger import response_report_view_schema
from progpt_backend.custom_permissions import IsMainPlatformUser


class ResponseReportView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @response_report_view_schema
    def get(self, request, project_id, *args, **kwargs):
        try:
            search_filter = request.query_params.get('search_filter', '').lower()
            resolution_filter = request.query_params.get('resolution', '')

            # Get all external conversations in a single query
            external_conversations = ChatConversation.objects.filter(project_id=project_id, is_external=True, channel__in=[ChatConversation.Channel.CHAT_BOX, ChatConversation.Channel.CHAT_PAGE]).select_related('project_lead', 'project_lead__lead', 'user')

            response_data = []
            conversation_ids = [conv.id for conv in external_conversations]

            conversation_stats = {}
            message_stats = ChatMessage.objects.filter(conversation_id__in=conversation_ids).filter(Q(is_liked=True) | Q(is_disliked=True)).values('conversation_id', 'id', 'is_liked', 'created_at')

            # Group message stats by conversation
            for msg in message_stats:
                conv_id = msg['conversation_id']
                if conv_id not in conversation_stats:
                    conversation_stats[conv_id] = {'liked_ids': [], 'disliked_ids': [], 'like_count': 0, 'dislike_count': 0, 'last_created_at': None}

                stats = conversation_stats[conv_id]

                # Update last message time
                if stats['last_created_at'] is None or msg['created_at'] > stats['last_created_at']:
                    stats['last_created_at'] = msg['created_at']

                # Track liked and disliked messages
                if msg['is_liked']:
                    stats['liked_ids'].append(msg['id'])
                    stats['like_count'] += 1
                else:
                    stats['disliked_ids'].append(msg['id'])
                    stats['dislike_count'] += 1

            # Process conversations using the pre-computed stats
            for conversation in external_conversations:
                stats = conversation_stats.get(conversation.id)
                if not stats:
                    continue  # Skip if no likes/dislikes

                # Common data for all entries
                conv_id_str = str(conversation.id)
                last_conversation = stats['last_created_at'].astimezone() if stats['last_created_at'] else None

                if conversation.project_lead and hasattr(conversation.project_lead, 'lead'):
                    # Process conversations with project lead
                    name = conversation.project_lead.lead.name
                    email = getattr(conversation.project_lead.lead, 'email', '')
                    agent_lead_id = conversation.project_lead.id
                else:
                    # Process anonymous conversations
                    name = 'Anonymous'
                    email = getattr(conversation.user, 'email', '') if hasattr(conversation, 'user') else ''
                    agent_lead_id = None

                # Add record for liked messages if any
                if stats['like_count']:
                    response_data.append({'conversation_id': conv_id_str, 'name': name, 'email': email, 'count': stats['like_count'], 'message_ids': stats['liked_ids'], 'last_conversation': last_conversation, 'resolution': 'like', 'agent_lead_id': agent_lead_id})

                # Add record for disliked messages if any
                if stats['dislike_count']:
                    response_data.append({'conversation_id': conv_id_str, 'name': name, 'email': email, 'count': stats['dislike_count'], 'message_ids': stats['disliked_ids'], 'last_conversation': last_conversation, 'resolution': 'dislike', 'agent_lead_id': agent_lead_id})

            # Apply filters - only compute once
            if search_filter or resolution_filter:
                filtered_data = []
                for item in response_data:
                    name_email = (item["name"] + item["email"]).lower()
                    if (not resolution_filter or item["resolution"] == resolution_filter) and (not search_filter or search_filter in name_email):
                        filtered_data.append(item)
                response_data = filtered_data

            return Response({'response_report': response_data}, status=status.HTTP_200_OK)

        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
