from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from accounts.serializers import (
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
)

forgot_password_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** The `Forget Password` functionality allows users to reset their password if they can't remember it. By clicking a 'Forgot Password' link, users are prompted to enter their registered email or username. A password reset link or verification code is sent to the user’s email or phone. After verifying, the user is directed to a secure page to set a new password, ensuring it meets security requirements. Once completed, the system confirms the password reset, allowing the user to log in with the new credentials. This process ensures both convenience and security for account recovery."
    ),
    request_body=ForgotPasswordSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Password reset email sent successfully',
            examples={
                'application/json': {
                    'message': 'A password reset link has been sent to your email.'
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid request data or email not found',
            examples={
                'application/json': {'message': 'Invalid email address or other error details.'}
            },
        ),
    },
)

reset_password_schema = swagger_auto_schema(
    operation_description='**Description:** Reset the password for a user using a token.',
    request_body=ResetPasswordSerializer,
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Password reset successful.',
            examples={'application/json': {'message': 'Password reset successfully.'}},
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request with validation errors.',
            examples={
                'application/json': {
                    'message': 'Password is required.',
                }
            },
        ),
    },
    manual_parameters=[
        openapi.Parameter(
            'token',
            openapi.IN_PATH,
            description='Authentication token for resetting password.',
            type=openapi.TYPE_STRING,
        )
    ],
)

post_account_deactivate_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** Allows authenticated users to deactivate their account by verifying their password. "
        "Deactivated accounts will no longer be accessible until reactivated by the admin."
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            "password": openapi.Schema(
                type=openapi.TYPE_STRING,
                description="Password of the user for verification.",
            ),
        },
        required=["password"],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Account deactivated successfully.",
            examples={
                "application/json": {"message": "Your account has been deactivated successfully."}
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid password or request data.",
            examples={"application/json": {"error": "Incorrect password. Please try again."}},
        ),
        status.HTTP_500_INTERNAL_SERVER_ERROR: openapi.Response(
            description="An error occurred during account deactivation.",
            examples={
                "application/json": {
                    "error": "An error occurred during account deactivation. Please try again."
                }
            },
        ),
    },
)
