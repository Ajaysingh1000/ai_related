from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

register_schema = swagger_auto_schema(
    operation_description=(
        '**Description:** The `register user` page enables new users to create an account by providing their name, a valid email address, and a password. The email is often verified through a confirmation link to ensure it is legitimate, while the password must typically meet certain security requirements. This process helps set up a secure, personalized account for the use'
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'full_name': openapi.Schema(
                type=openapi.TYPE_STRING, description="The user's full name.", example='John Doe'
            ),
            'email': openapi.Schema(
                type=openapi.TYPE_STRING,
                format='email',
                description="The user's email address, used for account activation.",
                example='johndoe@example.com',
            ),
            'password': openapi.Schema(
                type=openapi.TYPE_STRING,
                format='password',
                description="A secure password that meets the application's requirements.",
                example='Str0ngP@ssw0rd!',
            ),
            'invitation_token': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="Optional. A token received in an invitation email, granting access to specific organization features upon registration.",
                example='8f102d0f-af36-46a1-a4a7-ecee65cb3665',
            ),
        },
        required=['full_name', 'email', 'password'],
    ),
    responses={
        status.HTTP_201_CREATED: openapi.Response(
            description='User registered successfully. An activation email has been sent.',
            examples={
                'application/json': {
                    'message': 'Account created successfully',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input. Provides details of any validation errors.',
            examples={
                'application/json': {
                    'error': {
                        'email': ['This field is required.'],
                        'password': ['This password is too common.'],
                    }
                }
            },
        ),
        status.HTTP_409_CONFLICT: openapi.Response(
            description='A user with this email address already exists.',
            examples={'application/json': {'error': 'User already exists'}},
        ),
    },
)

activate_user_account_schema = swagger_auto_schema(
    method='patch',
    operation_description=(
        "**Description:** This endpoint is used to verify a user's email address during the account registration process or to confirm acceptance of an organization invitation. "
        "It requires either an `activation token` or an `invitation_token`. "
        "If a valid `invitation_token` is provided, the user is added to the inviting organization with appropriate access."
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            'token': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="Activation token for verifying the user's email. Required if `invitation_token` is not provided.",
                example='8f102d0f-af36-46a1-a4a7-ecee65cb3665',
            ),
            'invitation_token': openapi.Schema(
                type=openapi.TYPE_STRING,
                description="Optional invitation token used to join an organization. "
                "If provided, this will link the user to the specified organization.",
                example='8f102d0f-af36-46a1-a4a7-ecee65cb3665',
            ),
        },
        required=['token'],  # Either 'token' or 'invitation_token' should be provided
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Success - Email verified or invitation accepted',
            examples={
                'application/json': {'message': 'Your account has been successfully verified.'}
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad Request - Invalid token or invitation expired',
            examples={'application/json': {'error': 'Invitation token has expired.'}},
        ),
        status.HTTP_401_UNAUTHORIZED: openapi.Response(
            description='Unauthorized - Verification link expired',
            examples={'application/json': {'error': 'The verification link has expired.'}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Not Found - Token or invitation token not found',
            examples={
                'application/json': {
                    'error': 'Verification link expired or invitation token not found.'
                }
            },
        ),
        status.HTTP_409_CONFLICT: openapi.Response(
            description='Conflict - Account already verified',
            examples={'application/json': {'error': 'Your email is already verified.'}},
        ),
    },
)

resend_verification_email_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** The `resend verification` email feature allows users who previously created an account but didn't verify their email to request a new verification link. By clicking this option, a fresh email is sent to the registered address, enabling users to complete the verification process and activate their account. This ensures users can still access their accounts if the original email was missed or expire"
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={'email': openapi.Schema(type=openapi.TYPE_STRING, example='user@example.com')},
        required=['email'],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Verification email sent or already verified.',
            examples={
                'application/json': {
                    'message': 'Check your email for verification instructions.',
                    'error': 'Entered email is already registered and verified.',
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Invalid input data.',
            examples={'application/json': {'error': {'email': ['This field is required.']}}},
        ),
    },
)

patch_verify_invitation_token_schema = swagger_auto_schema(
    operation_description=(
        "**Description:** Processes one or more invitation tokens to verify and accept invitations for agent members."
    ),
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        required=['invitation_token'],
        properties={
            'invitation_token': openapi.Schema(
                type=openapi.TYPE_STRING,
                description=(
                    "Comma-separated invitation tokens to verify. "
                    "Example: `token1,token2,token3`"
                ),
            ),
        },
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description="Tokens processed successfully.",
            examples={
                "application/json": {
                    "message": "Tokens processed successfully",
                    "data": [
                        {
                            "project_member_id": 1,
                            "email": "example@example.com",
                            "invitation_accepted": True,
                        },
                        {
                            "project_member_id": 2,
                            "email": "test@example.com",
                            "invitation_accepted": False,
                            "error": "Agent member not found.",
                        },
                    ],
                }
            },
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description="Invalid input or missing tokens.",
            examples={"application/json": {"error": "No invitation token provided."}},
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description="Invalid token encountered.",
            examples={"application/json": {"error": "Invalid invitation token: token123"}},
        ),
    },
)
