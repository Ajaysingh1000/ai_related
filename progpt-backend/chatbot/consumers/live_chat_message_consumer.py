from . import AsyncWebsocketConsumer, database_sync_to_async, ChatConversation, ProjectMember, ChatMessage, json, StopConsumer
import os
import traceback
import ast
import mimetypes
from progpt_backend.aws import S3
from django.db.models import Prefetch
from django.core.exceptions import ObjectDoesNotExist
from projects.models import DataSource
from datetime import datetime

s3_instance = S3()


class LiveChatMessageConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        user = self.scope['user']

        if user.is_anonymous:
            await self.close(code=4001, reason="Authentication required")
            return

        # Check if conversation exists and user has access
        can_access, conversation_exists = await self.validate_access(user)

        if not conversation_exists:
            await self.close(code=4004, reason="Conversation not found")
            return

        if not can_access:
            await self.close(code=4003, reason="Not authorized for this conversation")
            return

        # Setup channel group and accept connection
        self.group_name = f"live_conversation_{self.conversation_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # Send complete message history
        await self.send_message_history()

    @database_sync_to_async
    def validate_access(self, user):
        """Validate if conversation exists and user has access"""
        try:
            conversation = ChatConversation.objects.select_related('project').get(id=self.conversation_id)
            self.project = conversation.project
            self.conversation = conversation

            # Check user's access rights
            has_access = ProjectMember.objects.filter(project_id=conversation.project_id, user=user.profile, invitation_accepted=True).exists()

            return has_access, True
        except ChatConversation.DoesNotExist:
            return False, False
        except Exception:
            return False, False

    @database_sync_to_async
    def get_message_history(self):
        """Get all messages for the conversation with optimized query"""
        try:
            # Fetch all messages at once - no pagination
            messages = ChatMessage.objects.filter(conversation_id=self.conversation_id).order_by('created_at')

            serialized_messages = []
            for message in messages:
                serialized_messages.append(
                    {
                        'id': str(message.id),
                        'conversation_id': str(message.conversation.id),
                        'user_message': message.user_message,
                        'bot_message': self.bot_message_serializer(message.bot_message),
                        'user_id': message.user.pk,
                        'created_at': str(message.created_at),
                        'is_liked': message.is_liked,
                        'is_disliked': message.is_disliked,
                    }
                )

            # Prepare complete response
            return {
                'conversation_info': {
                    'conversation_id': str(self.conversation.id),
                    'project_name': self.conversation.project.name,
                    'project_id': str(self.conversation.project.id),
                    'status': self.conversation.get_status_display(),
                    'channel': self.conversation.get_channel_display(),
                    'started_on': str(self.conversation.created_at.isoformat()),
                    'ended_on': str(self.conversation.updated_at.isoformat()) if self.conversation.status != ChatConversation.Status.LIVE else None,
                    'summary': self.conversation.summary,
                    'title': self.conversation.conversation_name,
                    'sentiment': self.conversation.sentiment,
                    'has_summary': True if self.conversation.summary else False,
                },
                'chats': serialized_messages,
            }
        except ObjectDoesNotExist:
            return {'conversation_info': {}, 'chats': []}

    def bot_message_serializer(self, bot_message_str):
        """Serialize complex bot message with S3 URL generation"""
        try:
            bot_message_dict = bot_message_str
            if not isinstance(bot_message_str, dict):
                bot_message_dict = ast.literal_eval(bot_message_str)
        except (ValueError, SyntaxError):
            return {}

        data_source_id = bot_message_dict.get('data_source_id', '')
        image_url = bot_message_dict.get('image_url', '')
        csv_url = bot_message_dict.get('csv_url', '')

        # Process image URL if present
        if image_url:
            mime_type, _ = mimetypes.guess_type(image_url)
            profile_path = s3_instance.presigned_url(image_url, 'projects', 'inline', mime_type)
            bot_message_dict['image_url'] = profile_path
        else:
            bot_message_dict['image_url'] = ''

        # Generate presigned URL for CSV if present
        if csv_url:
            mime_type, _ = mimetypes.guess_type(csv_url)
            profile_path = s3_instance.presigned_url(csv_url, 'projects', 'inline', mime_type)
            bot_message_dict['csv_url'] = profile_path
        else:
            bot_message_dict['csv_url'] = ''

        # Handle data source references
        if data_source_id:
            try:
                data_instance = DataSource.objects.get(id=data_source_id)
                if data_instance.type == DataSource.Uploads:
                    source = os.path.basename(bot_message_dict.get('citation', ''))
                    if source:
                        mime_type, _ = mimetypes.guess_type(source)
                        profile_path = s3_instance.presigned_url(f'{self.project.id}/{source}', 'projects', 'inline', mime_type)
                        bot_message_dict['file_name'] = source
                        bot_message_dict['file_url'] = profile_path
                else:
                    bot_message_dict['file_name'] = bot_message_dict.get('citation', '')
                    bot_message_dict['file_url'] = bot_message_dict.get('citation', '')
            except DataSource.DoesNotExist:
                bot_message_dict['citation'] = None
                bot_message_dict['file_name'] = None
                bot_message_dict['file_url'] = None
        return bot_message_dict

    async def send_message_history(self):
        """Send complete message history to client"""
        try:
            complete_history = await self.get_message_history()
            await self.send(text_data=json.dumps({'type': 'chat_history', 'data': complete_history}))
        except Exception as e:
            traceback.print_exc()
            await self.send(text_data=json.dumps({'type': 'error', 'error': f"Failed to load chat history: {str(e)}"}))

    async def receive(self, text_data):
        """Handle messages from client"""
        # You mentioned you don't need this functionality yet
        # Implementation can be added later if needed
        pass

    async def chat_message(self, event):
        """Handle new messages and broadcast to clients"""
        conversation_info = {
            'conversation_id': str(self.conversation.id),
            'project_name': self.conversation.project.name,
            'project_id': str(self.conversation.project.id),
            'status': self.conversation.get_status_display(),
            'channel': self.conversation.get_channel_display(),
            'started_on': str(self.conversation.created_at.isoformat()),
            'ended_on': str(self.conversation.updated_at.isoformat()) if self.conversation.status != ChatConversation.Status.LIVE else None,
            'summary': self.conversation.summary,
            'title': self.conversation.conversation_name,
            'sentiment': self.conversation.sentiment,
            'has_summary': True if self.conversation.summary else False,
        }

        event['data']['bot_message'] = self.bot_message_serializer(event['data']['bot_message'])
        await self.send(text_data=json.dumps({'type': 'new_message', 'data': event['data'], 'conversation_info': conversation_info}))

    async def summary_generated(self, event):
        await self.send(text_data=json.dumps({'type': 'summary_generated', 'data': event['data']}))

    async def disconnect(self, close_code):
        """Handle client disconnection"""
        # Remove from the group
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        raise StopConsumer()
