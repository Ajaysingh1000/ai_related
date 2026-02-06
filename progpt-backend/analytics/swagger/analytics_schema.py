from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from rest_framework import status


response_report_view_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve a report of liked and disliked messages for lead users and anonymous conversations.",
    manual_parameters=[
        openapi.Parameter(
            name="search_filter",
            in_=openapi.IN_QUERY,
            type=openapi.TYPE_STRING,
            description="Filter results by name or email",
            required=False,
        ),
        openapi.Parameter(
            name="resolution",
            in_=openapi.IN_QUERY,
            type=openapi.TYPE_STRING,
            description="Filter by resolution ('like' or 'dislike')",
            required=False,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successful Response",
            examples={
                "application/json": {
                    "response_report": [
                        {"conversation_id": 1, "name": "John Doe", "email": "john@example.com", "count": 3, "message_ids": [101, 102, 103], "last_conversation": "2024-03-10T12:00:00Z", "resolution": "like"},
                        {"conversation_id": 2, "name": "Anonymous 1", "email": "anonymous@example.com", "count": 2, "message_ids": [104, 105], "last_conversation": "2024-03-09T14:30:00Z", "resolution": "dislike"},
                    ]
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad Request", examples={"application/json": {"error": "Invalid input data"}}),
    },
)
