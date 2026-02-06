from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from accounts.serializers import AddMembersSerializer
from rest_framework import status
from projects.serializers import AddMemberToProjectsSerializer

get_project_member_schema = swagger_auto_schema(
    operation_description="**Description:** Retrieve a list of members in a specific project.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Successful Response - List of Project Members",
            examples={
                "application/json": {
                    "project_members": [
                        {
                            "member_id": 1,
                            "name": "John Doe",
                            "email": "johndoe@example.com",
                            "role": "admin",
                        },
                        {
                            "member_id": 2,
                            "name": "Jane Smith",
                            "email": "janesmith@example.com",
                            "role": "Request Pending",
                        },
                    ]
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden - User lacks permission to access the project",
            examples={
                "application/json": {"error": "You do not have permission to access this project"}
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal Server Error - Something went wrong",
            examples={"application/json": {"error": "Something went wrong: error details here"}},
        ),
    },
)

patch_project_member_schema = swagger_auto_schema(
    operation_description="**Description:** Update the role of a project member.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'member_id': openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description="The ID of the project member whose role is being updated.",
                example=1,
            ),
            'role': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="The new role for the project member. Allowed values are ['OWNER', 'ADMIN', 'USER'].",
                example="ADMIN",
            ),
        },
        required=['member_id', 'role'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Member role updated successfully",
            examples={"application/json": {"message": "Member role updated successfully"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid request data",
            examples={"application/json": {"error": "Invalid role or missing fields"}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Permission denied",
            examples={
                "application/json": {"error": "You do not have permission to update member roles."}
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Member not found",
            examples={"application/json": {"error": "Member not found in the project"}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal server error",
            examples={"application/json": {"error": "Something went wrong: <error message>"}},
        ),
    },
)
post_add_member_to_project_schema = swagger_auto_schema(
    operation_description="**Description:** Add members to a specific project within an organization.",
    manual_parameters=[
        openapi.Parameter(
            'project_id',
            openapi.IN_PATH,
            description="ID of the project to which members are being added",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'organization_id',
            openapi.IN_PATH,
            description="ID of the organization associated with the project",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    request_body=AddMembersSerializer(many=True),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Members added successfully",
            examples={"application/json": {"message": "Members added successfully"}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input data",
            examples={
                "application/json": {
                    "error": {
                        "email": ["This field is required."],
                        "role": ["Invalid role specified."],
                    }
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden, user does not have permission to add members to this project",
            examples={
                "application/json": {"error": "You do not have permission to access this project"}
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal server error",
            examples={"application/json": {"message": "An unexpected error occurred"}},
        ),
    },
)


post_add_members_to_multiple_projects_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** Allows organization owners or admins to add multiple users to multiple projects within the organization."
    ),
    manual_parameters=[
        openapi.Parameter(
            "organization_id",
            openapi.IN_PATH,
            description="ID of the organization where projects belong.",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "project_id_list": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Items(type=openapi.TYPE_INTEGER),
                description="List of project IDs to which members are to be added.",
                example=[101, 102, 103],
            ),
            "users_to_add": openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Items(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "email": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            format="email",
                            description="Email of the user to be added.",
                            example="user@example.com",
                        ),
                        "role": openapi.Schema(
                            type=openapi.TYPE_STRING,
                            description="Role to assign to the user in the project.",
                            example="MEMBER",
                        ),
                    },
                ),
                description="List of users to add with their emails and roles.",
            ),
        },
        required=["project_id_list", "users_to_add"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Members added successfully.",
            examples={
                "application/json": {
                    "error-list": [],
                    "member-already-exist": [],
                    "message": "Members added successfully",
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input data.",
            examples={
                "application/json": {
                    "project_id_list": ["This field is required."],
                    "users_to_add": ["This field is required."],
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="User does not have permission to access the organization.",
            examples={
                "application/json": {
                    "error": "You do not have permission to access this organization",
                    "detail": "User is not a member of the requested organization",
                }
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Unexpected error occurred.",
            examples={
                "application/json": {"message": "An unexpected error occurred: Error message"}
            },
        ),
    },
)

delete_project_member_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** Deletes a member from a project within an organization. "
        "Only users with the 'OWNER' or 'ADMIN' role in the organization, or agent admins, can delete members."
    ),
    manual_parameters=[
        openapi.Parameter(
            "org_id",
            openapi.IN_PATH,
            description="ID of the organization.",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            "project_id",
            openapi.IN_PATH,
            description="ID of the project.",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            "member_id",
            openapi.IN_PATH,
            description="ID of the agent member to delete.",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Agent member deleted successfully.",
            examples={"application/json": {"message": "Agent member deleted successfully"}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Insufficient permissions to delete the member.",
            examples={
                "application/json": {
                    "error": "You do not have permission to delete members from this project."
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Member, project, or organization not found.",
            examples={
                "application/json": {
                    "error": "Member not found in the project, Organization not found, or Project not found."
                }
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Internal server error.",
            examples={"application/json": {"error": "Something went wrong"}},
        ),
    },
)


post_member_to_projects_from_org = swagger_auto_schema(
    operation_description=(
        "**Description:** This endpoint allows an organization admin or owner to add a member "
        "to multiple projects within the organization."
    ),
    manual_parameters=[
        openapi.Parameter(
            'organization_id',
            openapi.IN_PATH,
            description="The ID of the organization.",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
        openapi.Parameter(
            'member_id',
            openapi.IN_PATH,
            description="The ID of the organization member to be added to projects.",
            type=openapi.TYPE_INTEGER,
            required=True,
        ),
    ],
    request_body=AddMemberToProjectsSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Invitations sent successfully.",
            examples={"application/json": {"message": "Invitations sent successfully."}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Bad Request - Validation errors",
            examples={
                "application/json": {
                    "error": {
                        "projects": ["This field is required."],
                        "role": ["This field is required."],
                    }
                }
            },
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description="Forbidden - Insufficient permissions",
            examples={
                "application/json": {
                    "error": "You do not have permission to add members to projects."
                }
            },
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="Server Error",
            examples={"application/json": {"error": "An unexpected error occurred."}},
        ),
    },
)
