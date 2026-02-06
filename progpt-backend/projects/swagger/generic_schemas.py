from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from projects.serializers import DataSourceSerializer

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

get_contact_us_schema = swagger_auto_schema(
    method='get',
    operation_description='**Description:** The `Contact Us` page allows users to request a phone call by submitting their contact information and preferred time. This feature facilitates direct communication with support or service teams, ensuring users can receive personalized assistance or answers to their inquiries via a phone call.',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Contact Us Information',
            examples={
                'application/json': {
                    'user_name': 'John Doe',
                    'user_email': 'john.doe@example.com',
                    'plans_name': 'Premium Plan',
                    'number_required': 'Contact number is required.',
                    'number_length': 'The phone number must be 10 digits long.',
                    'thanks_msg': 'Thank you for reaching out to us.',
                }
            },
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='User Profile Not Found',
            examples={'application/json': {'detail': 'Not found.'}},
        ),
    },
)

post_bulk_recrawl_schema = swagger_auto_schema(
    operation_description='**Description:** The `Bulk Recrawl` feature allows users to reprocess or refresh multiple files simultaneously. This feature is useful for updating or analyzing large volumes of files at once, ensuring that the data is current and accurately reflects any changes or improvements made to the system.',
    request_body=DataSourceSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Recrawl Successful',
            examples={'application/json': {'message': 'Recrawl completed successfully.'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request',
            examples={'application/json': {'error': 'Invalid input data.'}},
        ),
        status.HTTP_403_FORBIDDEN: openapi.Response(
            description='Plan Expired',
            examples={'application/json': {'error': 'Your plan has expired.'}},
        ),
    },
)

post_bulk_delete_schema = swagger_auto_schema(
    operation_description='**Description:** The `Bulk Delete` feature allows users to select and delete multiple conversations at once, rather than removing them individually. This feature streamlines the process of managing chat history, enabling quicker cleanup and improved organization by removing several conversations in one action.',
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(
                type=openapi.TYPE_INTEGER,
                description='ID of the project',
            ),
            'data_id_list': openapi.Schema(
                type=openapi.TYPE_ARRAY,
                items=openapi.Schema(type=openapi.TYPE_INTEGER),
                description='List of IDs of the data sources to be deleted',
            ),
        },
        required=['id', 'data_id_list'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Data sources deleted successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request if the input data is invalid.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'detail': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error details',
                    ),
                },
            ),
        ),
    },
)

post_recrawl_schema = swagger_auto_schema(
    operation_description="**Description:** The `Recrawl` feature in ProGPT allows users to refresh and update previously crawled files, URLs, and Confluence spaces. By initiating a recrawl, users ensure that the most current data is retrieved, enhancing the accuracy and relevance of information available during conversations and improving overall user experience.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'id': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='The ID of the data source to recrawl',
            )
        },
        required=['id'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='File is Recrawled',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={'message': openapi.Schema(type=openapi.TYPE_STRING)},
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={'error': openapi.Schema(type=openapi.TYPE_OBJECT)},
            ),
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={'detail': openapi.Schema(type=openapi.TYPE_STRING)},
            ),
        ),
    },
)

get_profile_schema = swagger_auto_schema(
    operation_description="**Description:** This endpoint allows authenticated users to retrieve detailed profile information, including their current subscription plan, remaining time until the plan expires, and personal information like name, email, and address. Additionally, it provides metadata related to profile images, such as the image path and allowed file extensions. In case of a successful request, the response will include a well-structured JSON object containing all this information",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful retrieval of profile data',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'title': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Title of the profile data',
                    ),
                    'current_plan_id': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='ID of the current plan',
                    ),
                    'current_plan_name': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Name of the current plan',
                    ),
                    'remaining_time_to_expire': openapi.Schema(
                        type=openapi.TYPE_OBJECT,
                        properties={
                            'years': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'months': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'days': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'hours': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'minutes': openapi.Schema(type=openapi.TYPE_INTEGER),
                            'seconds': openapi.Schema(type=openapi.TYPE_INTEGER),
                        },
                        description='Time remaining until subscription expiration',
                    ),
                    'remaining_days_to_expire': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Days remaining until subscription expiration',
                    ),
                    'formatted_expiry_date': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Formatted expiration date of the subscription',
                    ),
                    'name': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Full name of the user',
                    ),
                    'email': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Email of the user',
                    ),
                    'address': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Address of the user',
                    ),
                    'profile_img_path': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Path to the profile image',
                    ),
                    'firstName': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='First name of the user',
                    ),
                    'lastName': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Last name of the user',
                    ),
                    'MEDIA_URL': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Base URL for media files',
                    ),
                    'file_extension': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Allowed file extensions for profile images',
                    ),
                    'profile_update_success_msg': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message for profile update',
                    ),
                    'first_name_req': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Message indicating that first name is required',
                    ),
                    'account_delete_success_msg': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message for account deletion',
                    ),
                    'account_delete_loader': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Loader message during account deletion',
                    ),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Profile not found',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={'error': openapi.Schema(type=openapi.TYPE_STRING, description='Error message')},
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={'error': openapi.Schema(type=openapi.TYPE_STRING, description='Error message')},
            ),
        ),
    },
)

patch_profile_schema = swagger_auto_schema(
    operation_description="**Description:** This endpoint allows authenticated users to update their profile information, including their first name, last name, and profile image. The request accepts firstname, lastname, and an optional profile_image",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'firstname': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='First name of the user',
            ),
            'lastname': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='Last name of the user',
            ),
            'profile_image': openapi.Schema(type=openapi.TYPE_FILE, description='Profile image file'),
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Profile updated successfully',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message',
                    ),
                    'image': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='URL of the updated profile image',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message',
                    )
                },
            ),
        ),
    },
)

delete_profile_schema = swagger_auto_schema(
    operation_description='**Description:** Delete Profile Image',
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Profile image deleted successfully.',
            examples={'application/json': {'message': 'Deleted successfully'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Error occurred while deleting the profile image.',
            examples={'application/json': {'error': 'Profile image not found or another error occurred'}},
        ),
    },
)


get_feature_access_schema = swagger_auto_schema(
    operation_description="""
        **Description:** Returns a list of feature access flags (`can_*`) and call support status
        for the given organization ID, based on the subscription plan.
        """,
    manual_parameters=[
        openapi.Parameter(
            'org_id',
            openapi.IN_PATH,
            description="ID of the organization",
            type=openapi.TYPE_INTEGER,
            required=True,
        )
    ],
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Feature access retrieved successfully",
            schema=openapi.Schema(type=openapi.TYPE_OBJECT, additional_properties=openapi.Schema(type=openapi.TYPE_BOOLEAN), properties={'is_call_support_enabled': openapi.Schema(type=openapi.TYPE_BOOLEAN, description="Whether call support is enabled in the plan")}),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(description="Profile or plan not found", examples={"application/json": {"error": "Profile not found"}}),
        status.HTTP_400_BAD_REQUEST: openapi.Response(description="Unexpected error", examples={"application/json": {"error": "Something went wrong"}}),
    },
)
