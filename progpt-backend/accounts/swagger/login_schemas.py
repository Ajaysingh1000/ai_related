from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

login_schema = swagger_auto_schema(
    operation_description=(
        '**Description:** The `login` feature allows users to securely access an application or website by entering their credentials, typically a username or email and a password. It verifies user identity, ensuring that only authorized users can access personal accounts or restricted content.'
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'email': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='User email address',
                example='user@example.com',
            ),
            'password': openapi.Schema(
                type=openapi.TYPE_STRING,
                description='User password',
                example='StrongPassword123!',
            ),
        },
        required=['email', 'password'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Login successful',
            examples={
                'application/json': {
                    'refresh': 'refresh_token',
                    'access': 'access_token',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request, invalid credentials or other errors',
            examples={'application/json': {'error': 'Error message'}},
        ),
    },
)
