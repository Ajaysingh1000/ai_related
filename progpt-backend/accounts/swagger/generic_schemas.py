from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from accounts.serializers import ProfileSecurityBodySerializer

profile_security_schema = swagger_auto_schema(
    method='post',
    operation_description=(
        '**Description:** A `security page` allows users to manage and update their account security settings, such as changing their password. Users typically need to enter their current password and then set a new one, often following guidelines for password strength.'
    ),
    request_body=ProfileSecurityBodySerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Password updated successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'success': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message indicating the password update.',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Validation error or mismatched passwords.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message detailing the validation issue.',
                    ),
                },
            ),
        ),
    },
)

delete_account_schema = swagger_auto_schema(
    operation_description="**Description:** Deleting your account will permanently erase all associated data, including your conversation history and account details. This action is irreversible, so ensure you're ready before proceeding.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Account deleted successfully.',
            examples={
                'application/json': {'message': 'Account deleted successfully.'}
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request or error in the deletion process.',
            examples={
                'application/json': {
                    'error': 'Error details if any issue occurs during deletion.'
                }
            },
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized access.',
            examples={
                'application/json': {
                    'message': 'Authentication credentials were not provided.'
                }
            },
        ),
    },
)
