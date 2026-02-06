from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status


post_upload_google_drive_files_schema = swagger_auto_schema(
    operation_description="""
        **Description:** Uploads and processes selected Google Drive files for the given project.
        Validates billing plan, file size, and avoids duplicates.
        """,
    manual_parameters=[openapi.Parameter('project_id', openapi.IN_PATH, description="ID of the project to which files are to be uploaded", type=openapi.TYPE_INTEGER)],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["googleDrivePickedFiles"],
        properties={
            "googleDrivePickedFiles": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                description="List of selected Google Drive file metadata",
                items=openapi.Items(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "id": openapi.Schema(type=openapi.TYPE_STRING, description="Google Drive file ID"),
                        "name": openapi.Schema(type=openapi.TYPE_STRING, description="File name"),
                        "mimeType": openapi.Schema(type=openapi.TYPE_STRING, description="File MIME type"),
                    },
                ),
            )
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Files successfully added or skipped", examples={"application/json": {"status": "success", "message": "3 files added successfully."}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Request rejected due to validation or plan limits", examples={"application/json": {"error": "You have reached the word limit of your plan."}}),
        status.HTTP_403_FORBIDDEN: openapi.Response(description="Forbidden – plan does not support Google Drive integration", examples={"application/json": {"error": "Your plan does not have access to Google Drive features."}}),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Invalid project ID", examples={"application/json": {"error": "Invalid project ID."}}),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(description="Unexpected error during processing", examples={"application/json": {"error": "Unexpected error occurred."}}),
    },
)


get_google_drive_connection_status_schema = swagger_auto_schema(
    operation_description="**Description:** Returns whether the authenticated user's Google Drive is connected.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Connection status retrieved",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    "isGoogleAccountConnected": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                    "user_email": openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_STRING), description="List of connected Google account emails"),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad request"),
    },
)

delete_google_drive_connection_status_schema = swagger_auto_schema(
    operation_description="**Description:** Deletes the Google Drive token for the authenticated user using their email.",
    manual_parameters=[openapi.Parameter('user_email', openapi.IN_QUERY, description="Email of the Google account to disconnect", required=True, type=openapi.TYPE_STRING)],
    responses={
        status.HTTP_200_OK: openapi.Response(description="Disconnected successfully", examples={"application/json": {"message": "Successfully disconnected from Google Drive."}}),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="No token found", examples={"application/json": {"message": "No Google Drive connection found."}}),
    },
)


post_google_drive_connection_schema = swagger_auto_schema(
    operation_description="""
        **Description:** Starts the OAuth 2.0 flow for Google Drive integration.
        Returns a Google authorization URL and a base64-encoded state parameter.
        """,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Authorization URL created",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'authorization_url': openapi.Schema(type=openapi.TYPE_STRING, description="URL to redirect user for Google Drive authorization"),
                    'state': openapi.Schema(type=openapi.TYPE_STRING, description="Base64 encoded state to track the OAuth flow"),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Error generating authorization URL", examples={"application/json": {"error": "some error message"}}),
    },
)


get_google_drive_access_token_schema = swagger_auto_schema(
    operation_description="**Description:** Returns a new access token and API key using the stored refresh token for the given Google user email.",
    manual_parameters=[openapi.Parameter('user_email', openapi.IN_QUERY, description="Google user email used to fetch the refresh token", type=openapi.TYPE_STRING, required=True)],
    responses={
        status.HTTP_200_OK: openapi.Response(description="Access token generated successfully", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"access_token": openapi.Schema(type=openapi.TYPE_STRING), "api_key": openapi.Schema(type=openapi.TYPE_STRING)})),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Invalid request or token error", examples={"application/json": {"error": "Invalid refresh token or user_email missing"}}),
    },
)


get_google_drive_callback_schema = swagger_auto_schema(
    operation_description="""
            **Description:** Handles the OAuth2 callback after Google authorization.
            Decodes the `state` parameter to identify the user and exchanges the code for tokens.
            If the Google account is already connected, an HTML warning is returned.
        """,
    manual_parameters=[
        openapi.Parameter('code', openapi.IN_QUERY, description="Authorization code returned by Google", type=openapi.TYPE_STRING, required=True),
        openapi.Parameter('state', openapi.IN_QUERY, description="Base64-encoded state containing user_id", type=openapi.TYPE_STRING, required=True),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(description="Google Drive connected successfully", examples={"text/html": "<h1>✅ Google Login Successful!. You may close this window.</h1>"}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Error in callback or duplicate account", examples={"text/html": "<p>⚠️ The account ... is already associated ...</p>"}),
    },
)

get_one_drive_auth_url_schema = swagger_auto_schema(
    operation_description="**Description:** Returns a URL to redirect the user to Microsoft login for OneDrive access.",
    responses={status.HTTP_200_OK: openapi.Response(description="Successfully generated OneDrive auth URL", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"auth_url": openapi.Schema(type=openapi.TYPE_STRING, description="Microsoft OAuth authorization URL")}))},
)


get_one_drive_callback_schema = swagger_auto_schema(
    operation_description="**Description:** Returns a URL to redirect the user to Microsoft login for OneDrive access.",
    responses={status.HTTP_200_OK: openapi.Response(description="Successfully generated OneDrive auth URL", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"auth_url": openapi.Schema(type=openapi.TYPE_STRING, description="Microsoft OAuth authorization URL")}))},
)


get_one_drive_connection_status_schema = swagger_auto_schema(
    operation_description="**Description:** Returns whether the authenticated user has a OneDrive account connected.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Connection status", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"is_onedrive_connected": openapi.Schema(type=openapi.TYPE_BOOLEAN), "email": openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_STRING))})
        )
    },
)


delete_one_drive_connection_status_schema = swagger_auto_schema(
    operation_description="**Description:** Removes OneDrive connection for the specified email of the authenticated user.",
    manual_parameters=[openapi.Parameter('email', openapi.IN_QUERY, description="OneDrive account email to disconnect", type=openapi.TYPE_STRING, required=True)],
    responses={
        status.HTTP_200_OK: openapi.Response(description="Disconnection successful", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"message": openapi.Schema(type=openapi.TYPE_STRING)})),
    },
)

post_one_drive_download_link_schema = swagger_auto_schema(
    operation_description="**Description:** Given a mapping of email to file IDs, this generates download links for OneDrive files if within plan limits.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "files": openapi.Schema(
                type=openapi.TYPE_OBJECT,
                additional_properties=openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"id": openapi.Schema(type=openapi.TYPE_STRING, description="File ID")})),
                example={"user@example.com": [{"id": "abc123"}, {"id": "def456"}]},
            )
        },
        required=["files"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(description="Download links processed", schema=openapi.Schema(type=openapi.TYPE_OBJECT, properties={"files": openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Schema(type=openapi.TYPE_OBJECT))})),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Validation error"),
        status.HTTP_403_FORBIDDEN: openapi.Response(description="Plan does not allow OneDrive"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Project not found"),
    },
)
