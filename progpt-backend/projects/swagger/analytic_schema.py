from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from rest_framework import status


analytics_view_schema = swagger_auto_schema(
    operation_description="**Description:** Returns analytics data for a given project including conversations, members, word consumption, daily and weekly trends, and lead collection.",
    manual_parameters=[
        openapi.Parameter(
            name="project_id",
            in_=openapi.IN_PATH,
            type=openapi.TYPE_INTEGER,
            description="ID of the project for which analytics data is being fetched.",
            required=True,
        ),
        openapi.Parameter(
            name="daily_peak",
            in_=openapi.IN_QUERY,
            type=openapi.TYPE_STRING,
            description="Date filter for daily peak conversation analysis. Accepts 'today', 'yesterday', or 'YYYY-MM-DD' format.",
            required=False,
            default="today",
        ),
        openapi.Parameter(
            name="step_size",
            in_=openapi.IN_QUERY,
            type=openapi.TYPE_INTEGER,
            description="Step size (in hours) for segmenting daily peak conversation analysis.",
            required=False,
            default=2,
        ),
        openapi.Parameter(
            name="weekly_insights",
            in_=openapi.IN_QUERY,
            type=openapi.TYPE_STRING,
            description="Filter for weekly insights. Accepts 'this week', 'previous week', or 'YYYY-MM-DD' format.",
            required=False,
            default="this week",
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successful response with analytics data.",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "total_conversation": openapi.Schema(type=openapi.TYPE_INTEGER),
                    "total_members": openapi.Schema(type=openapi.TYPE_INTEGER),
                    "total_words_consumed": openapi.Schema(type=openapi.TYPE_STRING),
                    "day_peek_conversation": openapi.Schema(
                        type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_OBJECT)
                    ),
                    "weekly_conversation": openapi.Schema(
                        type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_OBJECT)
                    ),
                    "lead_collected": openapi.Schema(type=openapi.TYPE_OBJECT),
                    "is_collecting_leads": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request due to invalid input."
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Server error occurred while fetching analytics."
        ),
    },
)
