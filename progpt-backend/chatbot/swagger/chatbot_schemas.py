from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from chatbot.serializers import (
    RenameChatConversationSerializer,
    ExportAllConversationSerializer,
    ExportConversationSerializers,
    EmbedChatbotSerializer,
    LeadFormSerializer,
)


get_embed_chatbot_schema = swagger_auto_schema(
    operation_description='**Description:** The `Embedded Chatbot` feature in ProGPT allows users to copy and paste a code snippet to easily integrate the chatbot into websites or applications. This enables seamless interaction with the AI directly within a desired platform, providing customized support, real-time assistance, or enhanced user engagement without requiring complex setup.',
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the project',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Configuration retrieved successfully',
            examples={
                'application/json': {
                    'project_title': 'Sample Project',
                    'user': 'username',
                    'brand_logo': 'path/to/logo.png',
                    'project_id': 1,
                    'brand_color': '#ff0000',
                    'back_img': 'path/to/background.jpg',
                    'prompt': 'Welcome to the chatbot!',
                    'citation_view': True,
                    'branding': True,
                    'MEDIA_URL': '/media/',
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project or settings not found',
            examples={'application/json': {'error': 'Project not found.'}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description='Internal server error',
            examples={'application/json': {'error': 'An unexpected error occurred: error_message'}},
        ),
    },
)

post_embed_chatbot_schema = swagger_auto_schema(
    operation_description="**Description:** The `Embedded Chatbot` feature in ProGPT allows users to copy and paste a code snippet to easily integrate the chatbot into websites or applications. This enables seamless interaction with the AI directly within a desired platform, providing customized support, real-time assistance, or enhanced user engagement without requiring complex setup.",
    request_body=EmbedChatbotSerializer,
    responses={
        200: openapi.Response(
            description="Embed chatbot data updated successfully",
            examples={
                'application/json': {
                    "Success": "Updated successfully",
                    "json_data": {"width": ["400", "px"], "height": ["600", "px"]},
                    "project_id": 1,
                }
            },
        ),
        400: openapi.Response(
            description="Invalid request data",
            examples={
                'application/json': {
                    "id": ["This field is required."],
                    "width": ["This field is required."],
                }
            },
        ),
        404: openapi.Response(
            description="Project or user experience settings not found",
            examples={'application/json': {"error": "Project not found."}},
        ),
    },
)

get_chatbot_component = swagger_auto_schema(
    operation_description='**Description:** The `Conversation List` feature in ProGPT displays a list of past interactions, allowing users to easily revisit previous conversations. This feature helps users keep track of ongoing discussions, reference old information, or pick up where they left off, providing a more organized and efficient chat experience.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful retrieval of chatbot components.',
            examples={
                'application/json': {
                    'title': 'Ask Now - ProGPT',
                    'project_id': '1',
                    'profile': '/path/to/profile_image.jpg',
                    'name_get': 'username',
                    'conversations': [{'id': 1, 'name_show': 'Anonymous'}],
                    'firstName': 'A',
                    'heading': '1',
                    'boolean_length': True,
                    'MEDIA_URL': '/media/',
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project not found.',
            examples={'application/json': {'error': 'Project not found'}},
        ),
    },
)


post_embed_chat_response_schema = swagger_auto_schema(
    operation_description="The `Embed Chat Response` feature allows users to embed a chatbot that can answer questions directly on their website. By copying and pasting a provided code snippet into the site's code, users can add an interactive chatbot that responds to visitor queries in real-time. This feature enhances user engagement by offering a dynamic, AI-powered Q&A tool, improving customer support and interaction on the website.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(type=openapi.TYPE_STRING, description='Project ID'),
            'user_message': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='User message for the chat response',
            ),
            'conversation_id': openapi.Schema(
                type=openapi.TYPE_STRING, description='conersation id'
            ),
        },
        required=['id', 'conversation_id', 'user_message'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful response with bot message and citation reference.',
            examples={
                'application/json': {
                    'message': 'Response message from the bot.',
                    'unique_id': '123456',
                    'reference': 'Citation details if available.',
                }
            },
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized access or project/user not found.',
            examples={
                'application/json': {
                    'message': 'Unauthorized access.',
                    'unique_id': '',
                    'status': '401',
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Exceeded limit or plan expired.',
            examples={
                'application/json': {
                    'message': 'You have exceeded your limit, please update your plan.',
                    'unique_id': '',
                    'status': '403',
                }
            },
        ),
    },
)

get_embed_leads_schema = swagger_auto_schema(
    operation_description="**Description:** Fetches the list of leads associated with a specific project, along with their details and chat conversation analysis scores.",
    manual_parameters=[
        openapi.Parameter(
            "project_id",
            openapi.IN_PATH,
            description="The ID of the project to fetch leads for.",
            type=openapi.TYPE_STRING,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="List of leads associated with the project.",
            examples={
                "application/json": [
                    {
                        "name": "John Doe",
                        "phone_number": "1234567890",
                        "email": "john.doe@example.com",
                        "chat_conversation_ids": ["conversation123"],
                        "score": 85,
                    }
                ]
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Error occurred while fetching leads.",
            examples={
                "application/json": {"message": "Failed to save conversation: Error details"}
            },
        ),
    },
)

post_embed_leads_schema = swagger_auto_schema(
    operation_description="**Description:** Creates or updates a lead based on email and phone number, then associates the lead with the specified project.",
    manual_parameters=[
        openapi.Parameter(
            "project_id",
            openapi.IN_PATH,
            description="The ID of the project to add the lead to.",
            type=openapi.TYPE_STRING,
            required=True,
        )
    ],
    request_body=LeadFormSerializer,
    responses={
        status.HTTP_201_CREATED: openapi.Response(
            description="Lead successfully created and associated with the project.",
            examples={
                "application/json": {
                    "message": "Thanks for submitting your information. now you can continue with chatbot.",
                    "lead_id": 1,
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input data or other errors.",
            examples={
                "application/json": {
                    "message": "Please enter valid email and phone number",
                    "error-details": {
                        "email": ["Enter a valid email address."],
                        "phone_number": ["This field is required."],
                    },
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Project not found.",
            examples={"application/json": {"error": "Project not found."}},
        ),
    },
)
