from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from accounts.serializers import AddMembersSerializer


get_organization_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve the user's organization information and associated members.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Organization data and list of members",
            examples={
                "application/json": {
                    "organization": {
                        "organization_id": 1,
                        "organization_name": "Your Organization",
                        "email": "user@example.com",
                        "image": "url/to/logo",
                    },
                    "organizations": [
                        {
                            "organization_id": 2,
                            "organization_name": "Organization 2",
                            "role": "USER",
                        }
                    ],
                    "members_of_users_organization": [
                        {
                            "member_id": 3,
                            "name": "John Doe",
                            "email": "johndoe@example.com",
                            "role": "ADMIN",
                        }
                    ],
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: "Organization not found",
        status.HTTP_400_BAD_REQUEST: "Bad request",
    },
)

patch_organization_schema = swagger_auto_schema(
    operation_description="**Description:** Update the organization's name.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'new_organization_name': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="The new name for the organization",
            )
        },
        required=['new_organization_name'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Organization name updated successfully",
            examples={"application/json": {"message": "Organization name updated successfully"}},
        ),
        status.HTTP_404_NOT_FOUND: "Organization not found",
        status.HTTP_400_BAD_REQUEST: "Bad request",
    },
)


get_organization_member_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve a list of members in a specific organization. Users can optionally filter members by a search term.",
    manual_parameters=[
        openapi.Parameter(
            'organization_id',
            openapi.IN_PATH,
            description="ID of the organization",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'search_name',
            openapi.IN_QUERY,
            description="Optional search term to filter members by name",
            type=openapi.TYPE_STRING,
            required=False,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="List of members in the organization",
            examples={
                "application/json": {
                    "members": [
                        {
                            "member_id": 1,
                            "name": "John Doe",
                            "email": "john@example.com",
                            "role": "ADMIN",
                        },
                        {
                            "member_id": 2,
                            "name": "Jane Smith",
                            "email": "jane@example.com",
                            "role": "USER",
                        },
                    ]
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: "User does not have permission to access this organization",
        status.HTTP_400_BAD_REQUEST: "Bad request",
    },
)

patch_organization_member_schema = swagger_auto_schema(
    operation_description="**Description:** Update the role of an organization member.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="The ID of the organization member whose role is being updated.",
                example=123,
            ),
            'role': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="The new role to assign to the member. Must be one of ['OWNER', 'ADMIN', 'USER'].",
                example="ADMIN",
            ),
        },
        required=['id', 'role'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Role updated successfully",
            examples={"application/json": {"message": "Role updated successfully"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input or other error",
            examples={"application/json": {"error": "Invalid role"}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Permission denied",
            examples={"application/json": {"error": "You do not have permission to access this organization"}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Member not found or invitation not accepted",
            examples={
                "application/json": {
                    "error": "Not found",
                    "detail": "Member not found or invitation not accepted",
                }
            },
        ),
    },
)


post_add_member_organization_schema = swagger_auto_schema(
    operation_description="**Description:** Add one or more members to an organization. Only users with OWNER or ADMIN roles can perform this action.",
    manual_parameters=[
        openapi.Parameter(
            'organization_id',
            openapi.IN_PATH,
            description="ID of the organization",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    request_body=AddMembersSerializer(many=True),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Email sent to the specified users",
            examples={"application/json": {"message": "Email Sent"}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden: User lacks permission to access this organization",
            examples={"application/json": {"error": "You do not have permission to access this organization"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request: validation errors or unexpected issues",
            examples={"application/json": {"error": {"email": ["This field is required."]}}},
        ),
    },
)


delete_member_organization_schema = swagger_auto_schema(
    operation_description="**Description:** Delete a member from an organization.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Member deleted from the organization.",
            examples={"application/json": {"message": "member deleted from the organization."}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Permission denied",
            examples={
                "application/json": {
                    "error": "Permission denied",
                    "detail": "You are not an admin or owner of this organization.",
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="No matching organization member found or profile/organization not found",
            examples={"application/json": {"error": "No matching organization member found."}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="An unexpected error occurred",
            examples={"application/json": {"error": "An unexpected error occurred"}},
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            "organization_id",
            openapi.IN_PATH,
            description="ID of the organization",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            "member_id",
            openapi.IN_PATH,
            description="ID of the member to be deleted",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
)


delete_leave_organization_schema = swagger_auto_schema(
    operation_description=("**Description:** Allows an authenticated user to leave an organization. If the user is the sole owner, " "they must assign another owner before leaving."),
    manual_parameters=[
        openapi.Parameter(
            "organization_id",
            openapi.IN_PATH,
            description="ID of the organization the user wants to leave",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successfully left the organization.",
            examples={"application/json": {"message": "You have successfully left the organization and all associated projects."}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden: User is the sole owner of the organization.",
            examples={
                "application/json": {
                    "error": "You are the sole owner in the organization.",
                    "detail": ("Please assign another owner before leaving the organization 'Org Name'."),
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Not Found: Organization or membership not found.",
            examples={
                "application/json": {
                    "error": "You are not a member of this organization.",
                    "detail": "Membership not found for the requested organization.",
                }
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal Server Error",
            examples={"application/json": {"error": "Something went wrong: Error message here"}},
        ),
    },
)

post_send_model_activation_schema = swagger_auto_schema(
    operation_description=("**Description:** Allows an authenticated user to request activation for a specific model. " "The user must have the required privileges within the organization."),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "model_id": openapi.Schema(
                type=openapi.TYPE_STRING,
                description="ID of the model to request activation for.",
                example="123e4567-e89b-12d3-a456-426614174000",
            ),
            "organization_id": openapi.Schema(
                type=openapi.TYPE_STRING,
                description="ID of the organization the user belongs to.",
                example="456e7891-e89b-12d3-a456-426614174111",
            ),
        },
        required=["model_id", "organization_id"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Request sent successfully.",
            examples={"application/json": {"message": "Request sent successfully! Our team will review it and get back to you shortly."}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad Request: Missing or invalid input.",
            examples={"application/json": {"error": "Please provide a valid model ID."}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden: Insufficient privileges.",
            examples={"application/json": {"error": "You do not have the privilege to request model access."}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Not Found: Model or organization not found.",
            examples={"application/json": {"error": "Model not found."}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal Server Error: Unexpected error.",
            examples={"application/json": {"error": "An unexpected error occurred: Error message here"}},
        ),
    },
)

get_model_status_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve the status of a specific model within an organization. User must be an owner or admin of the organization.",
    manual_parameters=[
        openapi.Parameter(
            'model_id',
            openapi.IN_PATH,
            description="ID of the model to retrieve status for.",
            type=openapi.TYPE_STRING,
        ),
        openapi.Parameter(
            'org_id',
            openapi.IN_PATH,
            description="ID of the organization.",
            type=openapi.TYPE_STRING,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Model status retrieved successfully.",
            examples={"application/json": {"status": "enabled"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid request or model ID.",
            examples={"application/json": {"error": "Model Id is invalid."}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Unauthorized access.",
            examples={"application/json": {"error": "You do not have permission to access this organization"}},
        ),
    },
)

patch_model_status_schema = swagger_auto_schema(
    operation_description="**Description:** Enable or disable the status of a specific model within an organization. Only admins or owners can update model status.",
    manual_parameters=[
        openapi.Parameter(
            'model_id',
            openapi.IN_PATH,
            description="ID of the model to update.",
            type=openapi.TYPE_STRING,
        ),
        openapi.Parameter(
            'org_id',
            openapi.IN_PATH,
            description="ID of the organization.",
            type=openapi.TYPE_STRING,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Model status updated successfully.",
            examples={"application/json": {"model_id": "123", "updated_status": "enabled"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid request or model ID.",
            examples={"application/json": {"error": "Model Id is invalid."}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Unauthorized access.",
            examples={"application/json": {"error": "You do not have the privilege to request model access."}},
        ),
    },
)

get_event_log_organization_schema = swagger_auto_schema(
    operation_description=("**Description:** Fetches all event logs for a specified organization. " "Only accessible to users with 'OWNER' or 'ADMIN' roles in the organization."),
    manual_parameters=[
        openapi.Parameter(
            "organization_id",
            openapi.IN_PATH,
            description="ID of the organization whose logs are being retrieved",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successfully retrieved event logs.",
            examples={
                "application/json": {
                    "all_logs": [
                        {
                            "message": "User X created a new project",
                            "date": "2024-12-31T15:04:05Z",
                            "type": "CREATE",
                            "created_by": "John Doe",
                        },
                        {
                            "message": "User Y updated project settings",
                            "date": "2024-12-30T10:15:00Z",
                            "type": "UPDATE",
                            "created_by": "Jane Smith",
                        },
                    ],
                    "project_id": 1,
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="User does not have permission to access this organization's logs.",
            examples={"application/json": {"error": "You do not have permission to access this project"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad request or unexpected error.",
            examples={"application/json": {"error": "An unexpected error occurred"}},
        ),
    },
)


patch_switch_organization_schema = swagger_auto_schema(
    operation_description="**Description:** Switch the currently active organization for the authenticated user.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=["organization_id"],
        properties={
            'organization_id': openapi.Schema(type=openapi.TYPE_INTEGER, description='ID of the organization to switch to'),
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Organization switched successfully",
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(type=openapi.TYPE_STRING),
                    'organization': openapi.Schema(
                        type=openapi.TYPE_OBJECT,
                        properties={
                            'id': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'name': openapi.Schema(type=openapi.TYPE_STRING),
                            'logo': openapi.Schema(type=openapi.TYPE_STRING, format='uri'),
                        },
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Bad Request"),
        status.HTTP_403_FORBIDDEN: openapi.Response(description="Forbidden - Not a member of the organization"),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Organization not found"),
    },
)
