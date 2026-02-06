from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status

get_suburls_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve a list of sub-URLs for a given data source ID, excluding errors and ordering by status and updated time.",
    manual_parameters=[
        openapi.Parameter(
            name="id",
            in_=openapi.IN_PATH,
            type=openapi.TYPE_INTEGER,
            description="ID of the data source",
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successful Response",
            examples={"application/json": {"title": "suburls", "data": [{"id": 1, "url": "https://example.com", "status": "Pending", "updated_at": "2024-03-10T12:00:00Z"}, {"id": 2, "url": "https://example2.com", "status": "Crawled", "updated_at": "2024-03-09T14:30:00Z"}]}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad Request", examples={"application/json": {"error": "Invalid ID"}}),
    },
)
