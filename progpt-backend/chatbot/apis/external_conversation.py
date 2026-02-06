import traceback
import ast
import json
import asyncio
import logging
from asgiref.sync import sync_to_async
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from chatbot.models import ChatConversation, ChatMessage, ChatUnanswered
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from progpt_backend.prompts import GENERATE_SUMMARY_PROMPT_TEMPLATE
from chatbot.utils import update_external_conversation
from chatbot.serializers import ExternalConversationStatusUpdateSerializer
from chatbot.swagger import (
    patch_external_conversation_schema,
)

logger = logging.getLogger(__name__)


from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator


# Add CSRF exemption to support sendBeacon requests
@method_decorator(csrf_exempt, name='dispatch')
class ExternalConversationApi(APIView):

    def options(self, request, *args, **kwargs):
        response = Response()
        response["Access-Control-Allow-Origin"] = "*"  # Or your frontend domain
        response["Access-Control-Allow-Methods"] = "PATCH, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    @patch_external_conversation_schema
    def patch(self, request, conversation_id):
        try:
            logger.info(f'At Start of Complete api: {conversation_id}')

            # Handle both JSON and Form-data requests
            try:
                if request.content_type and 'application/json' in request.content_type:
                    data = request.data
                else:
                    # For sendBeacon, data might be in different format
                    data = request.data
                    if not data and request.body:
                        try:
                            data = json.loads(request.body.decode('utf-8'))
                        except json.JSONDecodeError:
                            logger.error(f'Failed to parse request body for {conversation_id}')
                            return Response({'error': 'Invalid JSON'}, status=status.HTTP_400_BAD_REQUEST)
            except Exception as e:
                logger.error(f'Error parsing request data: {str(e)}')
                data = request.data  # Fall back to request.data

            serializer = ExternalConversationStatusUpdateSerializer(data=data)

            if not serializer.is_valid():
                logger.error(f'serializer.errors {conversation_id} => {serializer.errors}')
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            logger.info(f'At Start of Complete api: update submitted successfully {conversation_id}')
            conversation_status = serializer.validated_data['status']
            channel = serializer.validated_data['channel']
            # generate_summary = conversation_status == ChatConversation.Status.COMPLETED
            conversation = ChatConversation.objects.get(id=conversation_id)

            if conversation.status == ChatConversation.Status.LIVE:
                conversation.status = conversation_status

            # conversation.channel = channel
            conversation.save(update_fields=['status'])
            logger.info(f'At End of Complete api: update submitted successfully {conversation_id}, =>{conversation.status}, {conversation.channel}, {conversation}')
            return Response({'message': 'update submitted successfully'}, status=status.HTTP_200_OK)

        except ChatConversation.DoesNotExist:
            logger.error(f'Conversation not found: {conversation_id}')
            return Response({'error': 'Conversation not found.'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(traceback.format_exc())
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    # Also add support for POST method since sendBeacon often uses POST
    @patch_external_conversation_schema
    def post(self, request, conversation_id):
        """Handle POST requests from sendBeacon"""
        return self.patch(request, conversation_id)


# async def update_external_conversation_async(conversation_id, conversation_status, channel, generate_summary):
#     # This assumes `update_external_conversation` is a sync function
#     await sync_to_async(update_external_conversation)(conversation_id=conversation_id, conversation_status=conversation_status, channel=channel, generate_summary=generate_summary)
