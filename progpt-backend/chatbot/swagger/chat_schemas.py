from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from chatbot.serializers import ChatMessageSerializer

post_chat_schema = swagger_auto_schema(
    request_body=ChatMessageSerializer,
    operation_description=(
        '**Description:** The `Response` feature in ProGPT provides users with instant and relevant replies to their queries. The AI processes user inputs and generates informative, context-aware responses, helping users get accurate answers, solve problems, or engage in meaningful conversations efficiently.'
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Chat response retrieved successfully',
            examples={
                'application/json': {
                    'id': 'project_id',
                    'message': 'Hello! How can I assist you today?',
                    'refrence': 'citation_value',
                    'conversation_id': 'conversation_id',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request due to content/query limits',
            examples={
                'application/json': {
                    'message': 'No response found',
                    'unique_id': '',
                    'status': '500',
                    'toaster_msg': 'Query limit exceeded',
                }
            },
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized request',
            examples={
                'application/json': {
                    'message': 'No response found',
                    'unique_id': '',
                    'status': '401',
                    'toaster_msg': 'User not found',
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Forbidden request due to plan expiry',
            examples={
                'application/json': {
                    'message': 'No response found',
                    'unique_id': '',
                    'status': '403',
                    'toaster_msg': 'Plan expired',
                }
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description='Internal server error',
            examples={
                'application/json': {
                    'message': 'An unexpected error occurred',
                    'unique_id': '',
                    'status': '500',
                    'toaster_msg': 'Internal server error',
                }
            },
        ),
    },
)

get_chat_screen = swagger_auto_schema(
    operation_description=(
        '**Description:** This endpoint retrieves chat messages for a specific conversation and '
        'returns the context including project and user settings. The response includes details '
        'such as brand logo, background image, brand color, default prompt, and other relevant '
        'information. The endpoint handles both authenticated and anonymous users, with different '
        "responses based on the user's authentication status and project settings."
    ),
    manual_parameters=[
        openapi.Parameter(
            'conversation_id',
            in_=openapi.IN_PATH,
            description='ID of the conversation to retrieve chat messages for',
            type=openapi.TYPE_STRING,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Chat messages and project settings retrieved successfully',
            examples={
                'application/json': {
                    'project_title': 'example_project',
                    'user': 'username',
                    'chats': [
                        {
                            'id': 1,
                            'message': 'Hello, how can I help you?',
                            'created_at': '2024-09-12T12:00:00Z',
                            'sender': 'user',
                        }
                    ],
                    'id': 'conversation_id',
                    'brand_logo': 'path/to/logo.png',
                    'brand_color': '#FFFFFF',
                    'back_img': 'path/to/background.png',
                    'prompt': 'What can I do for you today?',
                    'icon': 'yes',
                    'enable': 'yes',
                    'is_anonymous': 'no',
                    'request_user': 'user_id',
                    'get_name': 'U',
                    'branding': True,
                    'citation_view': 'type',
                    'profile': 'path/to/profile.png',
                    'bool_learn_info': True,
                    'is_expired': False,
                    'query_reached': False,
                    'MEDIA_URL': '/media/',
                    'enable_share_msg': 'Share enabled',
                    'link_copy': 'Copy link',
                    'query_reached_msg': 'Query limit reached',
                    'plan_expired_msg': 'Plan expired',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Error retrieving chat messages or project settings',
            examples={'application/json': {'message': 'Error message'}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Conversation or project not found',
            examples={
                'application/json': {'message': 'Conversation not found'}
            },
        ),
    },
)
