from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from rest_framework import status
from chatbot.serializers import SendEmbedLinkSerializer


get_like_respone = swagger_auto_schema(
    operation_description="**Description:** Marks a chat message as liked and updates its embeddings in the system.",
    manual_parameters=[
        openapi.Parameter(
            'chat_id',
            openapi.IN_PATH,
            description="ID of the chat message to like.",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'user_message': openapi.Schema(
                type=openapi.TYPE_STRING, description="User's message content."
            ),
            'bot_message': openapi.Schema(
                type=openapi.TYPE_STRING, description="Bot's response message content."
            ),
        },
        required=[],
        example={
            "user_message": "Can you explain neural networks?",
            "bot_message": "Neural networks are a set of algorithms modeled loosely after the human brain.",
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Message Liked",
            examples={"application/json": {"message": "Message Liked"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Error occurred",
            examples={"application/json": {"error": "Something is wrong"}},
        ),
    },
)


patch_like_response_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** Marks a specific chat message as liked, updates the chat message data, "
        "and processes the embedding for the message."
    ),
    manual_parameters=[
        openapi.Parameter(
            "chat_id",
            openapi.IN_PATH,
            description="The unique ID of the chat message",
            type=openapi.TYPE_STRING,
            required=True,
        ),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "is_liked": openapi.Schema(
                type=openapi.TYPE_BOOLEAN,
                description="Marks the message as liked (default: true).",
            ),
        },
        required=[],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Message successfully marked as liked.",
            examples={"application/json": {"message": "Message Liked"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input or error occurred.",
            examples={"application/json": {"error": "Something is wrong"}},
        ),
    },
)

post_send_embed_link_view_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** This endpoint allows authenticated users to send an embed link to a specified email. "
        "The email includes the embed link, recipient name, and sender's name."
    ),
    request_body=SendEmbedLinkSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Email sent successfully.",
            examples={"application/json": {"message": "Email sent successfully"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request. Either the email is invalid, or some other error occurred.",
            examples={
                "application/json": {
                    "error": "Invalid email",
                    "type": "DomainException",
                    "error-detail": "Domain does not exist",
                }
            },
        ),
    },
)
