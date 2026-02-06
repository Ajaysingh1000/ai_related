from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

browse_plans_schema = swagger_auto_schema(
    operation_description="**Description:** The `billing & plans` feature in ProGPT allows users to view their current subscription plan, monitor usage, and manage payments. Users can check their plan's details, such as billing cycles and limits, and upgrade or downgrade to different plans based on their needs. It offers a clear overview of costs, usage history, and available options for enhanced service tiers.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successfully retrieved plans and selected plan.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'data': openapi.Schema(
                        type=openapi.TYPE_OBJECT,
                        properties={
                            'plans': openapi.Schema(
                                type=openapi.TYPE_ARRAY,
                                items=openapi.Schema(
                                    type=openapi.TYPE_OBJECT,
                                    properties={
                                        'id': openapi.Schema(
                                            type=openapi.TYPE_INTEGER,
                                            description='Plan ID',
                                        ),
                                        'name': openapi.Schema(
                                            type=openapi.TYPE_STRING,
                                            description='Plan name',
                                        ),
                                        'features': openapi.Schema(
                                            type=openapi.TYPE_STRING,
                                            description='Plan features',
                                        ),
                                    },
                                ),
                            ),
                            'selected_plan': openapi.Schema(
                                type=openapi.TYPE_STRING,
                                description='Name of the selected plan',
                            ),
                            'selected_plan_data': openapi.Schema(
                                type=openapi.TYPE_OBJECT,
                                description='Serialized data of the selected plan',
                                properties={
                                    'id': openapi.Schema(
                                        type=openapi.TYPE_INTEGER,
                                        description='Selected plan ID',
                                    ),
                                    'name': openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                        description='Selected plan name',
                                    ),
                                    'features': openapi.Schema(
                                        type=openapi.TYPE_STRING,
                                        description='Features of the selected plan',
                                    ),
                                },
                            ),
                        },
                    )
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request or profile error'
        ),
    },
)

get_profile_billing_schema = swagger_auto_schema(
    operation_description="**Description:** The `Billing` feature in ProGPT provides users with detailed information about their current subscription plan, including usage metrics, billing history, and payment details. This feature allows users to track their consumption, view charges, and manage their plan efficiently for better cost control and transparency.",
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Successful response with billing and plan details.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'billing': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='ID of the selected subscription plan',
                    ),
                    'total_projects': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Total allowed projects based on the plan',
                    ),
                    'existing_projects': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Number of existing projects by the user',
                    ),
                    'total_queries': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Total allowed queries based on the plan',
                    ),
                    'existing_queries': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Number of existing queries used by the user',
                    ),
                    'total_words': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Total allowed words in the plan, abbreviated',
                    ),
                    'existing_words': openapi.Schema(
                        type=openapi.TYPE_INTEGER,
                        description='Number of existing words used by the user',
                    ),
                    'plan_name': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Name of the subscription plan',
                    ),
                    'plan_price': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Price of the subscription plan',
                    ),
                    'sub_text': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Subtitle or additional text related to the plan',
                    ),
                    'total_time': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description="Time period for the plan, e.g., '/month'",
                    ),
                    'expire_date': openapi.Schema(
                        type=openapi.FORMAT_DATETIME,
                        description='Expiration date of the plan',
                    ),
                    'is_expired': openapi.Schema(
                        type=openapi.TYPE_BOOLEAN,
                        description='Indicates if the plan is expired',
                    ),
                    'expired_bool': openapi.Schema(
                        type=openapi.TYPE_BOOLEAN,
                        description='Boolean value indicating if the plan is expired',
                    ),
                    'free_plan_used': openapi.Schema(
                        type=openapi.TYPE_BOOLEAN,
                        description='Indicates if the user has used a free plan',
                    ),
                },
            ),
        ),
        status.HTTP_400_BAD_REQUEST: openapi.Response(
            description='Bad request due to missing selected plan or expired plan.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING, description='Error message'
                    ),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Profile or selected plan not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'error': openapi.Schema(
                        type=openapi.TYPE_STRING, description='Error message'
                    ),
                },
            ),
        ),
    },
)

patch_billing_schema = swagger_auto_schema(
    operation_description="**Description:** Update the user's subscription plan based on the provided plan ID.",
    request_body=openapi.Schema(
        type=openapi.TYPE_OBJECT,
        properties={
            # Define any required input fields in the request body if necessary
            # Here no specific fields are required except plan_id passed via URL path
        },
        required=[],
    ),
    responses={
        status.HTTP_200_OK: openapi.Response(
            description='Free Plan Selected successfully.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Success message indicating the plan selection.',
                    ),
                },
            ),
        ),
        status.HTTP_402_PAYMENT_REQUIRED: openapi.Response(
            description='Free Plan Expired.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating the free plan expiration.',
                    ),
                },
            ),
        ),
        status.HTTP_404_NOT_FOUND: openapi.Response(
            description='Plan or user not found.',
            schema=openapi.Schema(
                type=openapi.TYPE_OBJECT,
                properties={
                    'message': openapi.Schema(
                        type=openapi.TYPE_STRING,
                        description='Error message indicating missing resources.',
                    ),
                },
            ),
        ),
    },
)
