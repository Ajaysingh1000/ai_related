from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from projects.serializers import (
    ProjectSettingSerializer,
    ProjectSettingChatbotCustompersonaSerializer,
    ConfluenceProjectSerializer,
    URLProjectSerializer,
    ProjectSettingChatbotConversationSerializer,
)

from chatbot.serializers import ChatConversationSerializer

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

get_project_setting_chatbot_ui_schema = swagger_auto_schema(
    operation_description='**Description:**  The `Project Settings` feature in ProGPT allows users to configure and manage specific settings for each project. Users can customize preferences such as project name, access controls, integrations, and other options to tailor the project environment to their needs. This feature ensures better organization and control over individual project configurations.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful retrieval of project settings.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'logo': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Path to the logo image.',
                    ),
                    'color': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Theme color of the chatbot UI.',
                    ),
                    'background_img': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Path to the background image.',
                    ),
                    'prompt': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Custom prompt for the chatbot.',
                    ),
                    'MEDIA_URL': openapi.Schema(type=openapi.TYPE_STRING, description='Base media URL.'),
                    'File_size_msg': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message about file size limitations.',
                    ),
                    'file_select': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message indicating file selection status.',
                    ),
                    'file_not_select': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message indicating no file was selected.',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Project or project settings not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Error message'),
                },
            ),
        ),
    },
)

patch_project_setting_chatbot_ui_schema = swagger_auto_schema(
    operation_description='**Description:** The `Project Settings` feature in ProGPT allows users to configure and manage specific settings for each project. Users can customize preferences such as project name, access controls, integrations, and other options to tailor the project environment to their needs. This feature ensures better organization and control over individual project configurations.',
    request_body=ProjectSettingSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful update of project settings.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message.',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Validation error or bad request.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message.',
                    ),
                },
            ),
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description='Unexpected server error.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Unexpected error message.',
                    ),
                },
            ),
        ),
    },
)

delete_background_or_logo_project_setting_chatbot_ui_schema = swagger_auto_schema(
    operation_description='**Description:** The `Project Settings` feature in ProGPT allows users to configure and manage specific settings for each project. Users can customize preferences such as project name, access controls, integrations, and other options to tailor the project environment to their needs. This feature ensures better organization and control over individual project configurations.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Image deleted successfully',
            examples={'application/json': {'message': 'Logo or backround image has been removed successfully.'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request',
            examples={'application/json': {'message': 'Project setting not found for the given ID.'}},
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized',
            examples={'application/json': {'message': 'You do not have permission to access this project.'}},
        ),
    },
)


get_project_setting_chatbot_custompersona = swagger_auto_schema(
    operation_description='**Description:** The `Chatbot Persona` feature allows users to define a specific personality or style for the chatbot by setting custom prompts or instructions. This feature ensures that the chatbot responds in a manner that aligns with the desired tone or behavior, tailoring its answers to match the defined persona.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Custom prompt retrieved successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'project_id': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='ID of the project',
                    ),
                    'custom_prompt': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Custom prompt for the project',
                    ),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project or project setting not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating missing resources.',
                    ),
                },
            ),
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description='Unexpected error occurred.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating an unexpected error.',
                    ),
                },
            ),
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the project',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
)

patch_project_setting_chatbot_custompersona = swagger_auto_schema(
    operation_description='**Description:** The `Chatbot Persona` feature allows users to define a specific personality or style for the chatbot by setting custom prompts or instructions. This feature ensures that the chatbot responds in a manner that aligns with the desired tone or behavior, tailoring its answers to match the defined persona.',
    request_body=ProjectSettingChatbotCustompersonaSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Custom prompt updated successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'project_id': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='ID of the project',
                    ),
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message',
                    ),
                    'custom_prompt': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Updated custom prompt for the project',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid request data.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_OBJECT,
                        description='Validation errors',
                    ),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project or project setting not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating missing resources.',
                    ),
                },
            ),
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description='Unexpected error occurred.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating an unexpected error.',
                    ),
                },
            ),
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the project',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
)

get_project_setting_manage_files_schema = swagger_auto_schema(
    operation_description='**Description:** The `Delete Files` feature allows users to permanently remove selected files from their system. Once deleted, the files are irretrievably erased and no longer available for access or recovery.',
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
            description='PDF files retrieved successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'data': openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                'name': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Name of the file',
                                ),
                                'id': openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                    description='ID of the file',
                                ),
                                'updated_at': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Last update timestamp of the file',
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
            description='Bad request if project ID is not provided or invalid.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message',
                    ),
                },
            ),
        ),
    },
)

delete_project_setting_manage_files_schema = swagger_auto_schema(
    operation_description='**Description:** The `Delete Files` feature allows users to remove selected files from their system or storage. This feature permanently deletes the files, ensuring they are no longer accessible or stored in the system.',
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the file to be deleted',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='File deleted successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message',
                    ),
                    'status_code': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='HTTP status code',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request if file ID is not provided or file not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message',
                    ),
                },
            ),
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized access if the user does not own the project.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message',
                    ),
                },
            ),
        ),
    },
)

get_project_setting_confluence = swagger_auto_schema(
    operation_description='**Description:** Check the plan expiration status for the current user.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Returns whether the user’s plan is expired and if they can add a sub-URL.',
            examples={'application/json': {'is_plan_expired': True, 'can_add_sub_url': False}},
        ),
    },
)

post_project_setting_confluence = swagger_auto_schema(
    operation_description='**Description:** The `Add Confluence Data` feature allows users to integrate and incorporate data from Confluence, a collaboration and documentation platform, into their chatbot or system. This feature enables the chatbot to access and utilize information stored in Confluence, enhancing its ability to provide accurate and relevant responses based on the integrated content.',
    request_body=ConfluenceProjectSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Confluence project settings saved successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'success': openapi.Schema(type=openapi.TYPE_BOOLEAN, description='Success status'),
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Success message'),
                    'bool_attach': openapi.Schema(
                        type=openapi.TYPE_BOOLEAN,
                        description='Indicates if attachments are allowed based on the plan',
                    ),
                    'loader_msg': openapi.Schema(type=openapi.TYPE_STRING, description='Loader message'),
                    'blank_field_msg': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message for blank fields',
                    ),
                    'invalid_email': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message for invalid email',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request due to validation errors or expired plan.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'success': openapi.Schema(type=openapi.TYPE_BOOLEAN, description='Success status'),
                    'error': openapi.Schema(type=openapi.TYPE_STRING, description='Error message'),
                },
            ),
        ),
    },
)

get_project_setting_manage_confluence_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Manage Confluence` feature allows users to view and organize the Confluence data they have added. This feature provides an overview of all integrated Confluence content, enabling users to manage, update, or remove the data as needed for optimal chatbot performance and relevance.',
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
            description='Confluence files retrieved successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'data': openapi.Schema(
                        type=openapi.TYPE_ARRAY,
                        items=openapi.Schema(
                            type=openapi.TYPE_OBJECT,
                            properties={
                                'space_key': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Space key of the Confluence file',
                                ),
                                'name': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Data URL of the Confluence file',
                                ),
                                'updated_at': openapi.Schema(
                                    type=openapi.TYPE_STRING,
                                    description='Last updated timestamp in ISO 8601 format',
                                ),
                                'id': openapi.Schema(
                                    type=openapi.TYPE_INTEGER,
                                    description='ID of the Confluence file',
                                ),
                                'crawled_status': openapi.Schema(
                                    type=openapi.TYPE_BOOLEAN,
                                    description='Whether the Confluence file is crawled',
                                ),
                                'is_attachment_enabled': openapi.Schema(
                                    type=openapi.TYPE_BOOLEAN,
                                    description='Whether attachments are enabled for the Confluence file',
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
            description='Bad request if the project ID is not provided.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Error message'),
                },
            ),
        ),
    },
)

delete_project_setting_manage_confluence_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Delete Confluence` feature allows users to remove integrated Confluence data from their system. This action permanently deletes the specified Confluence content, ensuring that it no longer influences or appears in chatbot responses or other integrated functionalities.',
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='ID of the Confluence file',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Confluence file deleted successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Success message'),
                    'status_code': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='HTTP status code',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request if the file ID is not provided or not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Error message'),
                },
            ),
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized if the user does not have access to the project.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING, description='Error message'),
                },
            ),
        ),
    },
)

post_project_setting_upload_files_schema = swagger_auto_schema(
    operation_description='**Description:** The `Upload Files` feature allows users to upload various file types, such as PDFs, DOCs, Excel spreadsheets, and images. Once uploaded, users can ask questions related to the content of these files, and the chatbot will provide answers based on the information within the uploaded documents.',
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(type=openapi.TYPE_STRING, description='Project ID'),
            'file_value': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="File value, e.g., 'Keep Both' or 'Replace'",
            ),
            'hidden_files': openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_FILE),
                description='List of files to upload',
            ),
        },
        required=['id', 'file_value', 'hidden_files'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Files uploaded successfully',
            examples={
                'application/json': {
                    'Upload_success': 'File uploaded successfully',
                    'project': 'project_id',
                    'file_upload_loader_msg': 'File upload loader message',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input or other errors',
            examples={
                'application/json': {
                    'File_Error': 'Detailed error message',
                    'project': 'project_id',
                    'file_upload_loader_msg': 'File upload loader message',
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Access forbidden due to plan expiry or other reasons',
            examples={
                'application/json': {
                    'File_Error': 'Plan expired or other access issues',
                    'project': 'project_id',
                    'file_upload_loader_msg': 'File upload loader message',
                }
            },
        ),
    },
)

post_project_setting_url_files_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Add URL`feature on the Conversation page in ProGPT allows users to input and submit URLs for the chatbot to access and reference. This feature enables the AI to gather information from the provided link, enhancing the quality and relevance of responses during the conversation.',
    request_body=URLProjectSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='URL(s) added successfully.',
            examples={
                'application/json': {
                    'success': True,
                    'message': 'URLs added successfully.',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request, invalid input data.',
            examples={
                'application/json': {
                    'success': False,
                    'error': 'Invalid URL or other input errors.',
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Forbidden, plan expired or invalid plan.',
            examples={
                'application/json': {
                    'success': False,
                    'error': 'Your plan has expired or is invalid.',
                }
            },
        ),
    },
)

get_project_setting_url_files_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Manage Files` feature in ProGPT allows users to view and manage uploaded files within the conversation. Users can check the list of previously uploaded files, ensuring easy access, organization, and management of content for seamless reference and use during interactions with the chatbot.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='List of URLs associated with the project.',
            examples={
                'application/json': {
                    'project_id': 1,
                    'data': [
                        {
                            'url': 'http://example.com',
                            'updated_at': '2024-09-12T12:00:00Z',
                            'crawled_status': True,
                            'id': 123,
                            'is_attachment_enabled': False,
                        }
                    ],
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request, project ID not found.',
            examples={'application/json': {'message': 'Project ID not found in query.'}},
        ),
    },
)

delete_project_setting_url_files_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Manage Files` feature in ProGPT allows users to view and manage uploaded files within the conversation. Users can check the list of previously uploaded files, ensuring easy access, organization, and management of content for seamless reference and use during interactions with the chatbot.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='URL deleted successfully.',
            examples={
                'application/json': {
                    'message': 'URL deleted successfully.',
                    'status_code': status.HTTP_200_OK,
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request, URL ID not found or URL not found.',
            examples={'application/json': {'message': 'URL ID not found in parameters or URL not found.'}},
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized, user does not have permission to delete this URL.',
            examples={'application/json': {'message': 'Cannot access this data.'}},
        ),
    },
)

get_project_setting_database_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Manage Database` feature in ProGPT allows users to view the list of database connections associated with a project. This feature provides detailed information about the database configuration, including type, host, port, username, and database name, ensuring users can easily manage their database connections for the project.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='List of database connections associated with the project.',
            examples={
                'application/json': {
                    'project_id': 1,
                    'database_details': [
                        {
                            'db_type': 'mysql',
                            'db_host': 'progptdatabase.cvocw2w2idlp.ap-south-1.rds.amazonaws.com',
                            'db_port': '3306',
                            'db_username': 'admin',
                            'db_password': 'mysql123',
                            'db': 'KIPL',
                        }
                    ],
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request, project ID not found in the query.',
            examples={'application/json': {'message': 'Project ID not found in query.'}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Project not found.',
            examples={'application/json': {'message': 'The specified project does not exist.'}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Forbidden, user does not have access to this project.',
            examples={'application/json': {'message': 'You do not have permission to access this project.'}},
        ),
    },
)


get_project_setting_share_link_view = swagger_auto_schema(
    operation_description='**Description:** The `Share Link` feature allows users to generate and distribute a link that enables anonymous chatting. By using this link, recipients can interact with the chatbot or participate in the conversation without revealing their identity.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Returns whether sharing is enabled for the chat conversation.',
            examples={'application/json': {'enable': True}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Project or chat conversation not found.',
            examples={'application/json': {'message': 'Project not found.'}},
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='Project ID',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
)

patch_project_setting_share_link_view = swagger_auto_schema(
    operation_description='**Description:** The `Share Link` feature allows users to generate and distribute a link that enables anonymous chatting. By using this link, recipients can interact with the chatbot or participate in the conversation without revealing their identity.',
    request_body=ChatConversationSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Sharing settings updated successfully.',
            examples={'application/json': {'message': 'Sharing is enabled.'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid data provided.',
            examples={'application/json': {'error': 'Detailed validation errors.'}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Chat conversation not found.',
            examples={'application/json': {'message': 'Chat conversation not found.'}},
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'id',
            openapi.IN_PATH,
            description='Chat Conversation ID',
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
)

post_citation_view_schema = swagger_auto_schema(
    operation_description='**Description:** The `Citations View` feature allows users to see references and sources for information provided in responses. When a file is attached, this feature displays the relevant citations or references from the file, helping users trace the origins of the information used in the chatbot’s answers.',
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description='ID associated with the file',
            ),
            'file_name': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='Name of the file with extension',
            ),
        },
        required=['id', 'file_name'],
    ),
    responses={
        status.HTTP_200_OK: 'File processed successfully.',
        status.HTTP_400_BAD_REQUEST: 'Bad Request - Invalid file type or error reading the file.',
        status.HTTP_500_INTERNAL_SERVER_ERROR: 'Internal Server Error - File reading error.',
    },
)


get_project_setting_chatbot_conversation_schema = swagger_auto_schema(
    # operation_summary="Retrieve chatbot conversation settings",
    operation_description='**Description:** The `Chatbot Conversation` feature in ProGPT allows users to customize various aspects of the interaction, including handling citations, branding, and memorization. Users can manage how responses are displayed with references, apply custom branding for a personalized look, enable memory to retain conversation context, and configure tailored responses from the AI, including custom welcome or feedback messages. This flexibility offers a highly personalized and controlled chatbot experience.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful Response',
            examples={
                'application/json': {
                    'subscription_plan': 'Premium',
                    'bot_ending_msg': 'Thank you for using our service.',
                    'branding': True,
                    'citation_view': 'default',
                    'memorizing': True,
                    'gpt_response': False,
                    'bool_memory': True,
                    'bool_response': True,
                    'bool_branding': True,
                    'project_id': 1,
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: 'Project not found or bad request',
        status.HTTP_401_UNAUTHORIZED: 'Unauthorized access',
    },
)

patch_project_setting_chatbot_conversation_schema = swagger_auto_schema(
    # operation_summary="Update chatbot conversation settings",
    operation_description='**Description:** The `Chatbot Conversation` feature in ProGPT allows users to customize various aspects of the interaction, including handling citations, branding, and memorization. Users can manage how responses are displayed with references, apply custom branding for a personalized look, enable memory to retain conversation context, and configure tailored responses from the AI, including custom welcome or feedback messages. This flexibility offers a highly personalized and controlled chatbot experience.',
    request_body=ProjectSettingChatbotConversationSerializer,
    responses={
        status.HTTP_200_OK: 'Values updated successfully',
        status.HTTP_400_BAD_REQUEST: 'Invalid data or project not found',
        status.HTTP_401_UNAUTHORIZED: 'Unauthorized access',
    },
)


get_project_setting_update_qamodel_schema = swagger_auto_schema(
    operation_description=('**Description:** Fetch the QA model ID currently set for a specific project and a list of available models ' 'for the organization.'),
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description='ID of the project.',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'org_id',
            openapi.IN_PATH,
            description='ID of the organization.',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful retrieval of QA model settings.',
            examples={
                'application/json': {
                    'qa_model_id': 1,
                    'model_list': [
                        {
                            'model_id': 1,
                            'model_name': 'Model A',
                            'model_provider': 'Provider X',
                        },
                        {
                            'model_id': 2,
                            'model_name': 'Model B',
                            'model_provider': 'Provider Y',
                        },
                    ],
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Resource not found.',
            examples={
                'application/json': {
                    'message': 'Project not found or Organization not found.',
                }
            },
        ),
    },
)
patch_project_setting_update_qamodel_schema = swagger_auto_schema(
    operation_description='**Description:** Update the QA model ID for a specific project.',
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description='ID of the project.',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'org_id',
            openapi.IN_PATH,
            description='ID of the organization.',
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'qa_model_id': openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description='ID of the QA model to set for the project.',
                example=1,
            ),
        },
        required=['qa_model_id'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='QA model updated successfully.',
            examples={
                'application/json': {'message': 'qa_model_id updated successfully.'},
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Resource not found or invalid model ID.',
            examples={
                'application/json': {
                    'message': 'Project not found.',
                    'details': 'Organization not found or invalid model ID.',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input data.',
            examples={
                'application/json': {'qa_model_id': ['This field is required.']},
            },
        ),
    },
)


get_project_rename_and_update_qamodel_schema = swagger_auto_schema(
    operation_description="**Description:** Fetch the project name, database connection status, QA model ID, and available QA models for the given project.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successful response",
            examples={
                "application/json": {
                    "project_name": "Example Project",
                    "is_database_connection": True,
                    "qa_model_id": 1,
                    "model_list": [
                        {
                            "model_id": 1,
                            "model_name": "Model A",
                            "model_provider": "Provider X",
                        }
                    ],
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Project or Organization not found",
            examples={"application/json": {"message": "Project not found."}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request",
            examples={"application/json": {"error": "Some error message"}},
        ),
    },
)


patch_project_rename_and_update_qamodel_schema = swagger_auto_schema(
    operation_description="**Description:** Rename a project or update its QA model ID if provided in the request body.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "name": openapi.Schema(type=openapi.TYPE_STRING, description="New project name"),
            "qa_model_id": openapi.Schema(type=openapi.TYPE_INTEGER, description="New QA model ID"),
        },
        required=[],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Updated successfully",
            examples={"application/json": {"message": "Updated successfully."}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request",
            examples={"application/json": {"error": "Some error message"}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Project not found",
            examples={"application/json": {"error": "Project not found"}},
        ),
    },
)


post_project_add_sitemap_urls_schema = swagger_auto_schema(
    operation_description="**Description:** Add a list of sitemap URLs to a given project after validating the user's subscription plan.",
    manual_parameters=[
        openapi.Parameter(
            name="project_id",
            in_=openapi.IN_PATH,
            type=openapi.TYPE_INTEGER,
            description="Project ID",
            required=True,
        ),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "id": openapi.Schema(type=openapi.TYPE_INTEGER, description="Project ID"),
            "sitemap_key": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "sitemap": openapi.Schema(type=openapi.TYPE_STRING, description="Sitemap URL"),
                        "sitemap_urls": openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Schema(type=openapi.TYPE_STRING), description="List of URLs in the sitemap"),
                    },
                ),
                description="List of sitemaps to be added",
            ),
        },
        required=["id", "sitemap_key"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Sitemap URLs added successfully", examples={"application/json": {"success": True, "message": "Sitemap URLs added successfully"}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad Request", examples={"application/json": {"error": "Invalid project ID"}}),
        status.HTTP_403_FORBIDDEN: openapi.Response(description="Plan Expired", examples={"application/json": {"success": False, "error": "Your plan has expired"}}),
        status.HTTP_409_CONFLICT: openapi.Response(description="Duplicate Sitemap", examples={"application/json": {"message": [{"sitemap_url": "https://example.com/sitemap.xml"}]}}),
    },
)


get_project_setting_aws_s3_schema = swagger_auto_schema(
    operation_description="**Description:** Returns whether the current plan has expired and if S3 attachments are allowed.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Plan status and attachment permission",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'is_plan_expired': openapi.Schema(type=openapi.TYPE_BOOLEAN),
                    'can_attach': openapi.Schema(type=openapi.TYPE_BOOLEAN),
                },
            ),
        )
    },
)


post_project_setting_aws_s3_schema = swagger_auto_schema(
    operation_description="**Description:** Uploads and processes selected AWS S3 files for the given project, validating the user's plan and resource limits.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["id", "aws_keys"],
        properties={
            "id": openapi.Schema(type=openapi.TYPE_INTEGER, description="Project ID"),
            "aws_keys": openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_STRING), description="List of AWS S3 file keys or URLs"),
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Files successfully processed", examples={"application/json": {"success": True, "message": "3 files added successfully.", "added": 3, "skipped": 0}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid input or plan limit reached", examples={"application/json": {"error": "You have reached the word limit of your plan."}}),
        status.HTTP_403_FORBIDDEN: openapi.Response(description="Forbidden – Plan doesn't support S3", examples={"application/json": {"error": "Your plan does not have access to Amazon S3 features."}}),
    },
)


get_project_setting_prompt_schema = swagger_auto_schema(
    operation_description="**Description:** Returns whether context prompts are enabled and the current context prompt data (heading and prompt list).",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Context prompt data retrieved successfully",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'is_context_prompt_enabled': openapi.Schema(type=openapi.TYPE_BOOLEAN),
                    'context_prompt': openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Schema(type=openapi.TYPE_STRING)),
                    'heading': openapi.Schema(type=openapi.TYPE_STRING),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Agent not found"),
    },
)

post_project_setting_prompt_schema = swagger_auto_schema(
    operation_description="**Description:** Adds a new context prompt to the project setting.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
        ),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=['context_prompt'],
        properties={
            'context_prompt': openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'prompt': openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Schema(type=openapi.TYPE_STRING)),
                    'heading': openapi.Schema(type=openapi.TYPE_STRING),
                },
                example={"prompt": ["Prompt 1", "Prompt 2"], "heading": "Example Heading"},
            )
        },
    ),
    responses={
        status.HTTP_201_CREATED: openapi.Response(description="Context prompt added successfully"),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid input"),
    },
)

patch_project_setting_prompt_schema = swagger_auto_schema(
    operation_description="**Description:** Updates the `is_context_prompt_enabled` flag for a project.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
        ),
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=['is_context_prompt_enabled'],
        properties={
            'is_context_prompt_enabled': openapi.Schema(type=openapi.TYPE_BOOLEAN),
        },
        example={"is_context_prompt_enabled": True},
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Context prompt status updated"),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid input"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Agent not found"),
    },
)


delete_project_setting_prompt_schema = swagger_auto_schema(
    operation_description="**Description:** Deletes the context prompt setting for the specified project.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
        ),
    ],
    responses={
        status.HTTP_204_NO_CONTENT: openapi.Response(description="Context prompt setting deleted successfully"),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid request"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Project or setting not found"),
    },
)
