from django.contrib.auth.models import User
from datetime import datetime, timezone, timedelta
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework import status
from progpt_backend.custom_permissions import IsMainPlatformUser
from projects.swagger import (
    browse_plans_schema,
    get_profile_billing_schema,
    patch_billing_schema,
)
from progpt_backend.utils import get_response_messages
from accounts.models import Profile, PlansAndFeature, FeatureAccess, Organization
from progpt_backend.utils import abbreviate_number

from projects.serializers import PlanFeaturesSerializer, ProfileModelAllSerializer, PlanFeaturesAllModelSerializer, FeatureAccessModelSerializer

MESSAGES = get_response_messages()


class BrowsePlansAPI(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @browse_plans_schema
    def get(self, request, org_id):
        try:
            # user = request.user
            all_plans_data = PlansAndFeature.objects.all()

            # try:
            #     profile_instance = Profile.objects.get(user=user)
            # except Exception as e:
            #     return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

            org_instance = Organization.objects.get(id=org_id)
            profile_instance = Profile.objects.get(id=org_instance.owner)

            selected_plan = profile_instance.subscription if profile_instance.subscription else None

            serialized_plans = PlanFeaturesSerializer(all_plans_data, many=True).data
            # if selected_plan:
            #     serialized_selected_plan = PlanFeaturesSerializer(selected_plan).data if selected_plan else None
            # else:
            #     serialized_selected_plan=''

            is_plan_expired = profile_instance.is_plan_expired
            response_data = {
                'all_plans': serialized_plans,
                'current_plan_name': selected_plan.plan_name.name if selected_plan else '',
                'current_plan_id': selected_plan.id if selected_plan else '',
                'is_current_plan_expired': is_plan_expired,
                'free_plan_used': profile_instance.free_plan_used,
            }
            return Response({'data': response_data}, status=status.HTTP_200_OK)

        except Profile.DoesNotExist:
            return Response(
                {'error': 'Profile not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Organization.DoesNotExist:
            return Response(
                {'error': 'Organization not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProfileBillingAPIView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_profile_billing_schema
    def get(self, request, org_id):
        try:
            # user = request.user
            # profile_instance = Profile.objects.get(user=user)
            # profile_data = ProfileModelAllSerializer(profile_instance).data

            org_instance = Organization.objects.get(id=org_id)
            profile_instance = Profile.objects.get(id=org_instance.owner)

            # selected_plan_id = profile_data.get('subscription')

            try:
                selected_plan_id = FeatureAccess.objects.get(profile_user=profile_instance)
            except FeatureAccess.DoesNotExist as e:
                selected_plan_id = ''

            if selected_plan_id:
                selected_plan_data = FeatureAccessModelSerializer(selected_plan_id).data
            else:
                selected_plan_data = None

            is_plan_expired = profile_instance.is_plan_expired or (profile_instance.plan_expiry_at and profile_instance.plan_expiry_at < datetime.now(timezone.utc))

            if selected_plan_data and not is_plan_expired:
                response_data = {
                    'billing': selected_plan_data.get('id'),
                    'total_projects': selected_plan_data.get('allowed_no_of_projects'),
                    'existing_projects': profile_instance.no_of_projects,
                    'total_queries': selected_plan_data.get('allowed_no_of_queries'),
                    'existing_queries': profile_instance.no_of_queries,
                    'total_words': abbreviate_number(selected_plan_data.get('allowed_no_of_content')),
                    'existing_words': profile_instance.no_of_content,
                    'plan_name': selected_plan_id.plan_name.name if selected_plan_id else '',
                    'plan_price': selected_plan_data.get('price'),
                    'data_list': (selected_plan_data.get('plan_data_message', {}).get('message', []) if selected_plan_data else []),
                    'sub_text': selected_plan_data.get('sub_text'),
                    'total_time': '/month',
                    'expire_date': profile_instance.plan_expiry_at,
                    'is_expired': is_plan_expired,
                    'expired_bool': profile_instance.is_plan_expired,
                    'free_plan_used': profile_instance.free_plan_used,
                    'show_cancel': profile_instance.is_canceled_monthly_pay,
                    'expiring_button_show': profile_instance.is_canceled_monthly_pay,
                }
                return Response(response_data, status=status.HTTP_200_OK)

            if not selected_plan_id:
                return Response(
                    {'error': 'No plans have been selected.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # if is_plan_expired:
            #     return Response(
            #         {'error': MESSAGES.get('plan-expired')},
            #         status=status.HTTP_400_BAD_REQUEST,
            #     )
            if is_plan_expired:
                response_data = {
                    'billing': selected_plan_data.get('id'),
                    'total_projects': selected_plan_data.get('allowed_no_of_projects'),
                    'existing_projects': profile_instance.no_of_projects,
                    'total_queries': selected_plan_data.get('allowed_no_of_queries'),
                    'existing_queries': profile_instance.no_of_queries,
                    'total_words': abbreviate_number(selected_plan_data.get('allowed_no_of_content')),
                    'existing_words': profile_instance.no_of_content,
                    'plan_name': selected_plan_id.plan_name.name if selected_plan_id else '',
                    'plan_price': selected_plan_data.get('price'),
                    'data_list': (selected_plan_data.get('plan_data_message', {}).get('message', []) if selected_plan_data else []),
                    'sub_text': selected_plan_data.get('sub_text'),
                    'total_time': '/month',
                    'expire_date': profile_instance.plan_expiry_at,
                    'is_expired': is_plan_expired,
                    'expired_bool': profile_instance.is_plan_expired,
                    'free_plan_used': profile_instance.free_plan_used,
                    'show_cancel': profile_instance.is_canceled_monthly_pay,
                    'expiring_button_show': profile_instance.is_canceled_monthly_pay,
                }
                return Response(response_data, status=status.HTTP_200_OK)

        except Profile.DoesNotExist:
            return Response(
                {'error': 'Profile not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except PlansAndFeature.DoesNotExist:
            return Response(
                {'error': 'Selected plan not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Organization.DoesNotExist:
            return Response(
                {'error': 'Organization not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class BillingScreen(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @patch_billing_schema
    def patch(self, request, plan_id):
        data = request.data
        email = request.user.email
        plan_id = plan_id

        # plan_instance = PlansAndFeature.objects.get(id=int(plan_id))
        plan_instance = FeatureAccess.objects.get(id=int(plan_id))
        user_instance = User.objects.get(email=email)
        bill_instance = Profile.objects.get(user=user_instance)
        old_plan = bill_instance.subscription
        if plan_instance.plan_name.name == 'free' and bill_instance.free_plan_used is False:
            bill_instance.plan_created_at = datetime.now()
            bill_instance.subscription = plan_instance
            bill_instance.free_plan_used = True
            bill_instance.plan_expiry_at = datetime.now() + timedelta(days=30)
            bill_instance.save()
            return Response({'message': 'Free Plan Selected'}, status=status.HTTP_200_OK)
        else:
            return Response(
                {'message': 'Free Plan Expired'},
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )
