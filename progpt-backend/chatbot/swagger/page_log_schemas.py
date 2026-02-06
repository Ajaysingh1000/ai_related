from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

get_page_log_schema = swagger_auto_schema(
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the project',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'data_source_id',
            openapi.IN_QUERY,
            description='ID of the data source',
            type=openapi.TYPE_STRING,
        ),
    ],
    operation_description=(
        '**Description:** The `page log` provides users with a detailed activity history related to file and document management. It displays records of actions such as files added, documents created, updated, deleted, and recrawled. This feature helps users track changes and maintain an audit trail for all content-related activities within the system.'
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Logs retrieved successfully',
            examples={
                'application/json': {
                    'title': 'Page Logs',
                    'data': [
                        {
                            'message': 'Log message',
                            'date': '2024-09-05T12:34:56.789Z',
                            'type': 'event type',
                        }
                    ],
                    'project_id': 1,
                    'data_source_id': 'source_id',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request',
            examples={'application/json': {'error': 'Error message'}},
        ),
    },
)
