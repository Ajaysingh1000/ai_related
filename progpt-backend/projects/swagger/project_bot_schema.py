from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from rest_framework import status
from projects.serializers import ChatBotConfigurationSerializer
from projects.serializers import ApiKeySerializer

get_project_teams_bot_view_schema = swagger_auto_schema(
    operation_description="**Description:** Fetches the chatbot configuration for a specific project.",
    manual_parameters=[
        openapi.Parameter('type', openapi.IN_QUERY, description="Type of chatbot configuration", type=openapi.TYPE_STRING),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response("Successful Response", openapi.Schema(type=openapi.TYPE_OBJECT, properties={"url": openapi.Schema(type=openapi.TYPE_OBJECT)})),
        status.HTTP_400_BAD_REQUEST: openapi.Response("Bad Request"),
    },
)

post_project_teams_bot_view_schema = swagger_auto_schema(
    operation_description="**Description:** Creates a new chatbot configuration for Microsoft Teams.",
    request_body=ChatBotConfigurationSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            "Chatbot created successfully",
            openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "url": openapi.Schema(type=openapi.TYPE_OBJECT),
                    "message": openapi.Schema(type=openapi.TYPE_STRING, description="Success message"),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response("Bad Request"),
    },
)

put_project_teams_bot_view_schema = swagger_auto_schema(
    operation_description="**Description:** Updates an existing chatbot configuration.",
    request_body=ChatBotConfigurationSerializer,
    manual_parameters=[
        openapi.Parameter('type', openapi.IN_QUERY, description="Type of chatbot configuration", type=openapi.TYPE_STRING),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response("Chatbot updated successfully"),
        status.HTTP_400_BAD_REQUEST: openapi.Response("Bad Request"),
    },
)

delete_project_teams_bot_view_schema = swagger_auto_schema(
    operation_description="**Description:** Deletes an existing chatbot configuration.",
    manual_parameters=[
        openapi.Parameter('type', openapi.IN_QUERY, description="Type of chatbot configuration", type=openapi.TYPE_STRING),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response("Chatbot deleted successfully"),
        status.HTTP_400_BAD_REQUEST: openapi.Response("Bad Request"),
    },
)

post_send_url_email_schema = swagger_auto_schema(
    operation_description="**Description:** Sends an email with the chatbot's URL link to a specified user.",
    manual_parameters=[
        openapi.Parameter('type', openapi.IN_QUERY, description="Type of chatbot configuration", type=openapi.TYPE_STRING),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "email": openapi.Schema(type=openapi.TYPE_STRING, format=openapi.FORMAT_EMAIL, description="Recipient email address"),
        },
        required=["email"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response("Email sent successfully"),
        status.HTTP_400_BAD_REQUEST: openapi.Response("Invalid email or request error"),
    },
)


get_api_key_exists_schema = swagger_auto_schema(
    operation_description="**Description:** Check if API Key exists",
    manual_parameters=[
        openapi.Parameter('org_id', openapi.IN_PATH, description="Organization ID", type=openapi.TYPE_INTEGER),
        openapi.Parameter('project_id', openapi.IN_PATH, description="Project ID", type=openapi.TYPE_INTEGER),
    ],
    responses={status.HTTP_200_OK: openapi.Response(description="Status of API key existence", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={'is_api_key_exists': openapi.Schema(type=openapi.TYPE_BOOLEAN)}))},
)

post_create_api_key_schema = swagger_auto_schema(
    operation_description="**Description:** Create a new API Key",
    request_body=ApiKeySerializer,
    manual_parameters=[
        openapi.Parameter('org_id', openapi.IN_PATH, description="Organization ID", type=openapi.TYPE_INTEGER),
        openapi.Parameter('project_id', openapi.IN_PATH, description="Project ID", type=openapi.TYPE_INTEGER),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response("API Key created", ApiKeySerializer),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Validation Error"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Project or Organization not found"),
    },
)

delete_api_key_schema = swagger_auto_schema(
    operation_description="**Description:** Delete API Key and Slack Integration",
    manual_parameters=[
        openapi.Parameter('org_id', openapi.IN_PATH, description="Organization ID", type=openapi.TYPE_INTEGER),
        openapi.Parameter('project_id', openapi.IN_PATH, description="Project ID", type=openapi.TYPE_INTEGER),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(description="Deleted successfully"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="API key not found"),
    },
)
