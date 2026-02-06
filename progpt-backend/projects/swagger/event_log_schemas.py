from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

get_event_log_schema = swagger_auto_schema(
    operation_description='**Description:** The `Event Log Page` feature provides users with a detailed record of system events and actions. It tracks and displays events such as user activities, update, delete, re-crawl allowing users to monitor and review the history of interactions and operations within the system.',
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the project',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Event logs retrieved successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'all_logs': openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                'message': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Log message',
                                ),
                                'date': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Log date in ISO 8601 format',
                                ),
                                'type': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Type of the event',
                                ),
                            },
                        ),
                    ),
                    'project_id': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='ID of the project',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request if there's an error processing the request.",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING, description='Error message'
                    ),
                },
            ),
        ),
    },
)
