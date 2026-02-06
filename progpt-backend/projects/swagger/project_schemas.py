from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi


get_project_view_schema = swagger_auto_schema(
    operation_description="**Description:** `Projects` in ProGPT refer to organized workspaces where users can manage various tasks, files, and conversations related to a specific topic or goal. Each project provides a structured environment for collaboration, enabling users to upload files, set settings, and track progress, facilitating efficient management and streamlined workflows",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="User's billing and plan details.",
            examples={"application/json": {"billing": True, "bool_value": True}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="User or plan not found.",
            examples={"application/json": {"error": "User not found."}},
        ),
    },
)

create_project_view_schema = swagger_auto_schema(
    operation_description=(
        '**Description:** `Projects` in ProGPT refer to organized workspaces where users can manage various tasks, files, and conversations related to a specific topic or goal. Each project provides a structured environment for collaboration, enabling users to upload files, set settings, and track progress, facilitating efficient management and streamlined workflows.'
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'project_name': openapi.Schema(type=openapi.TYPE_STRING, description='The name of the project'),
            'url_keys': openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'url': openapi.Schema(
                            type=openapi.TYPE_STRING,
                            description='The URL to be processed',
                        ),
                        'key': openapi.Schema(
                            type=openapi.TYPE_STRING,
                            default='False',
                            description='Whether to fetch attachments',
                        ),
                    },
                    required=['url'],
                ),
                description='List of URLs to be processed',
            ),
            'api_key': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='API key for Confluence integration',
            ),
            'username': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='Username for Confluence integration',
            ),
            'space_keys_json': openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'space_key': openapi.Schema(
                            type=openapi.TYPE_STRING,
                            description='Confluence space key',
                        ),
                        'key': openapi.Schema(
                            type=openapi.TYPE_STRING,
                            default='False',
                            description='Whether to fetch attachments',
                        ),
                    },
                    required=['space_key'],
                ),
                description='List of Confluence space keys',
            ),
            'hidden_files': openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_FILE),
                description='List of files to be uploaded',
            ),
        },
        required=['project_name'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Project created successfully',
            examples={'application/json': {'message': 'Project created successfully'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request, validation errors or other issues',
            examples={'application/json': {'error': 'Error message'}},
        ),
    },
)

delete_project_view_schema = swagger_auto_schema(
    operation_description="**Description:** The `Delete Project` feature in ProGPT allows users to permanently remove an entire project, including its associated data and settings. This feature provides a straightforward way to manage and clean up projects that are no longer needed, ensuring efficient organization and storage.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Project and related data deleted successfully.",
            examples={"application/json": {"message": "Project and related data deleted successfully."}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Project not found.",
            examples={"application/json": {"error": "Project not found."}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="An unexpected error occurred.",
            examples={"application/json": {"error": "An unexpected error occurred."}},
        ),
    },
)

project_list_schema = swagger_auto_schema(
    operation_description='**Description:** The project list page displays all created projects along with their creation dates. Users can view, manage, and access details for each project from this page, providing an organized overview of their ongoing and completed work.',
    manual_parameters=[
        openapi.Parameter(
            'selected_value',
            openapi.IN_QUERY,
            description='Filter value (e.g., last_15_days, last_7_days, last_month, last_3_month)',
            type=openapi.TYPE_STRING,
        ),
        openapi.Parameter(
            'search_name',
            openapi.IN_QUERY,
            description='Search project by name.',
            type=openapi.TYPE_STRING,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='List of projects with additional information.',
            examples={
                'application/json': {
                    'projects': [
                        {
                            'id': '1',
                            'data': '1',
                            'logo': 'http://example.com/logo.png',
                            'total_queries': 5,
                            'found_tems': 12,
                            'name': 'Project Name',
                            'description': 'Project description.',
                            'created_at': '2024-09-05T12:34:56Z',
                            # Add other fields as required from the ProjectNameSerializer
                        }
                    ],
                    'filter': 'last_7_days',
                    'billing': {'plan_name': 'Pro Plan'},
                    'MEDIA_URL': 'http://example.com/media/',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description='Invalid input data or error during processing.'),
    },
)


project_rename_schema = swagger_auto_schema(
    operation_description='**Description:** The `Project Rename` feature in ProGPT allows users to easily change the name of an existing project. This feature helps in better organization and clarity by enabling users to update project titles to reflect changes in focus or purpose.',
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'name': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='New name of the project',
                example='New Project Name',
            )
        },
        required=['name'],  # Specifies that the 'name' field is required
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Project renamed successfully',
            examples={'application/json': {'message': 'Project renamed successfully'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid data provided',
            examples={'application/json': {'error': 'Project with this name already exists'}},
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Authentication credentials were not provided.',
            examples={'application/json': {'detail': 'Authentication credentials were not provided.'}},
        ),
    },
)

project_page_get_schema = swagger_auto_schema(
    operation_description='**Description:** The `Pages` feature in ProGPT provides users with a centralized view of all uploaded files, URLs, and Confluence pages. From this interface, users can manage content by re-crawling to update data or deleting entries as needed, offering streamlined control over their resources for efficient use in conversations.',
    manual_parameters=[
        openapi.Parameter(
            'search_name',
            openapi.IN_QUERY,
            description='Filter data sources by name',
            type=openapi.TYPE_STRING,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful response',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'title': openapi.Schema(type=openapi.TYPE_STRING),
                    'LUnique': openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                'data_source_id': openapi.Schema(type=openapi.TYPE_INTEGER),
                                'name': openapi.Schema(type=openapi.TYPE_STRING),
                                'path': openapi.Schema(type=openapi.TYPE_STRING),
                                'type': openapi.Schema(type=openapi.TYPE_STRING),
                                'updated_date': openapi.Schema(type=openapi.FORMAT_DATETIME),
                                'crawl': openapi.Schema(type=openapi.TYPE_STRING),
                                'index': openapi.Schema(type=openapi.TYPE_STRING),
                                'confluence_username': openapi.Schema(type=openapi.TYPE_STRING, nullable=True),
                                'confluence_api_key': openapi.Schema(type=openapi.TYPE_STRING, nullable=True),
                            },
                        ),
                    ),
                    'project_id': openapi.Schema(type=openapi.TYPE_INTEGER),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(description='Project not found'),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(description='Internal server error'),
    },
)

project_page_delete_schema = swagger_auto_schema(
    operation_description='**Description:** The `Pages` feature in ProGPT provides users with a centralized view of all uploaded files, URLs, and Confluence pages. From this interface, users can manage content by re-crawling to update data or deleting entries as needed, offering streamlined control over their resources for efficient use in conversations.',
    manual_parameters=[
        openapi.Parameter(
            'data_source_id',
            openapi.IN_QUERY,
            description='ID of the data source to delete',
            type=openapi.TYPE_INTEGER,
            # required=True
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(description='Data source deleted successfully'),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Project doesn't exist or bad request"),
    },
)

post_project_limit_view_schema = swagger_auto_schema(
    operation_description=("**Description:** Checks if the number of projects under an organization has reached the limit allowed by the owner's subscription plan."),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "organization_id": openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="ID of the organization to validate project limits for.",
            )
        },
        required=["organization_id"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Validation passed. Project creation is allowed.",
            examples={"application/json": {"message": "Project limit validation passed."}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Validation failed due to subscription limits or missing data.",
            examples={"application/json": {"error": "Project limit exceeded for the owner's current plan."}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Unexpected error occurred during validation.",
            examples={"application/json": {"error": "An unexpected error occurred."}},
        ),
    },
)


get_extract_sitemap_view_schema = swagger_auto_schema(
    operation_description="**Description:** Fetches and extracts all URLs from a given sitemap.xml file.",
    responses={
        status.HTTP_200_OK: openapi.Response(description="List of extracted URLs", examples={"application/json": {"urls": ["https://example.com/page1", "https://example.com/page2"]}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad Request (Missing or Invalid Sitemap URL)", examples={"application/json": {"error": "The sitemap url is required."}}),
        status.HTTP_422_UNPROCESSABLE_ENTITY: openapi.Response(description="Error Processing the Sitemap", examples={"application/json": {"error": "Error processing the sitemap: Invalid format"}}),
    },
)

patch_auto_crawl_view_schema = swagger_auto_schema(
    operation_description=("**Description:** Update auto crawl frequency for a given data source"),
    manual_parameters=[openapi.Parameter('datasource_id', openapi.IN_PATH, description="ID of the data source", type=openapi.TYPE_INTEGER)],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["url_crawl"],
        properties={'url_crawl': openapi.Schema(type=openapi.TYPE_STRING, description="Crawl frequency. One of: never, 1_days, 7_days, every_month, every_quarter, every_year", enum=['never', '1_days', '7_days', 'every_month', 'every_quarter', 'every_year'])},
    ),
    responses={status.HTTP_200_OK: openapi.Response(description="Auto crawl updated successfully"), status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid auto crawl time or other error"), status.HTTP_404_NOT_FOUND: openapi.Response(description="Datasource not found")},
)
