from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from chatbot.serializers import (
    RenameChatConversationSerializer,
    ExportAllConversationSerializer,
    ExportConversationSerializers,
)


patch_rename_conversation_schema = swagger_auto_schema(
    operation_description=(
        '**Description:** The `Rename Conversation` feature allows users to assign custom names to specific conversations. This helps in organizing and easily identifying chats by giving each conversation a unique, descriptive title, making it simpler to locate important discussions in the chat history.'
    ),
    request_body=RenameChatConversationSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Conversation renamed successfully',
            examples={'application/json': {'message': 'Conversation renamed successfully.'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input data',
            examples={'application/json': {'name': ['This field is required.']}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='ChatConversation not found',
            examples={'application/json': {'error': 'ChatConversation not found.'}},
        ),
    },
)

export_all_conversation_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** This endpoint allows authenticated users to export all conversations "
        "associated with a specific project. The exported data is provided in a CSV file format "
        "containing the conversation name, user messages, and bot responses. This feature is useful "
        "for offline review or record-keeping."
    ),
    query_serializer=ExportAllConversationSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='CSV file containing all conversations exported successfully.',
            examples={
                'application/json': {
                    "filename": "all_conversations_1.csv",
                    "content": "conversation_name,user_message,bot_message\n" "Example Conversation,Hello,Hi there\n" "Another Conversation,How are you?,I am fine, thank you.\n",
                },
                'text/csv': ('conversation_name,user_message,bot_message\n' 'Example Conversation,Hello,Hi there\n' 'Another Conversation,How are you?,I am fine, thank you.\n'),
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input data. The request is missing required parameters or contains invalid values.',
            examples={
                'application/json': {
                    'error': 'Invalid input data',
                    'details': {'id': ['This field is required.']},
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project not found. No project exists with the provided ID for the authenticated user.',
            examples={'application/json': {'error': 'Project not found'}},
        ),
        status.HTTP_200_OK: openapi.Response(
            description='No conversations found. The specified project does not contain any conversations.',
            examples={'application/json': {'message': 'No conversations found for this project.'}},
        ),
    },
)

export_conversation_schema = swagger_auto_schema(
    operation_description=("**Description:** This endpoint allows users to export a conversation along with " "all chat messages in CSV format. The user must provide a valid `chat_id` and " "`project_id` to identify the conversation to be exported."),
    query_serializer=ExportConversationSerializers,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='CSV file containing the conversation messages exported successfully.',
            examples={
                'application/json': {
                    "filename": "conversation_123.csv",
                    "content": "user_message,bot_message\nHello,Hi there\n",
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input data provided.',
            examples={
                'application/json': {
                    'chat_id': ['This field is required.'],
                    'id': ['This field is required.'],
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project or Conversation not found.',
            examples={'application/json': {'error': 'Project not found'}},
        ),
    },
)

delete_conversation_schema = swagger_auto_schema(
    operation_description='**Description:** The ``Delete Conversation`` feature in ProGPT allows users to remove specific chat histories from their account. When a conversation is deleted, it is permanently erased and cannot be recovered. This feature gives users control over their chat history, enabling them to maintain privacy by removing any unwanted or sensitive conversations',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Conversation deleted successfully',
            examples={'application/json': {'message': 'Conversation deleted successfully.'}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='ChatConversation not found',
            examples={'application/json': {'error': 'ChatConversation not found.'}},
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the chat conversation to be deleted',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
)


patch_external_conversation_schema = swagger_auto_schema(
    operation_description="**Description:** Updates the status of a chat conversation via PATCH or POST (e.g., from sendBeacon).",
    manual_parameters=[openapi.Parameter('conversation_id', openapi.IN_PATH, description="ID of the conversation to update", type=openapi.TYPE_STRING)],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["status", "channel"],
        properties={
            "status": openapi.Schema(type=openapi.TYPE_STRING, description="New status for the conversation"),
            "channel": openapi.Schema(type=openapi.TYPE_STRING, description="Channel identifier"),
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Update successful", examples={"application/json": {"message": "update submitted successfully"}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad request – invalid input or payload", examples={"application/json": {"error": "Invalid JSON"}}),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Conversation not found", examples={"application/json": {"error": "Conversation not found."}}),
    },
)
