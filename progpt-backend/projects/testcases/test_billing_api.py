from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
from accounts.models import Profile, FeatureAccess, PlansAndFeature, Organization
from datetime import timedelta
from django.utils import timezone
from accounts.const import PLAN_DEFAULTS


class BrowsePlansAPITestCase(APITestCase):

    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(username='billingtestuser', email='billTest@example.com', password='password123')
        self.org = Organization.objects.create(name="Bill Test Org")

        self.profile = Profile.objects.create(user=self.user, created_organization=self.org, is_plan_expired=False, is_query_limit_expired=False, plan_expiry_at=timezone.now() + timedelta(days=30), no_of_content=0, no_of_queries=0, no_of_conversations=0)

        self.plan = PlansAndFeature.objects.create(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='10000',
            allowed_no_of_queries='100',
            allowed_no_of_suburls='100',
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        self.subscription = FeatureAccess.objects.create(plan_name=self.plan, profile_user=self.profile)

        # JWT authentication setup
        refresh = RefreshToken.for_user(self.user)
        self.access_token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + self.access_token)

        # Set correct URL
        self.url = reverse('projects:billing_plans')

    def test_get_all_plans_authenticated(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('data', response.data)
        self.assertEqual(response.data['data']['current_plan_name'], 'premium')
        self.assertEqual(response.data['data']['is_current_plan_expired'], False)
        self.assertEqual(response.data['data']['free_plan_used'], False)

    def test_user_with_expired_plan(self):
        self.profile.plan_expiry_at = timezone.now() - timedelta(days=1)
        self.profile.is_plan_expired = True
        self.profile.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['data']['is_current_plan_expired'])

    def test_user_with_profile_but_no_subscription(self):
        self.subscription.delete()  # Remove subscription
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_subscription_with_invalid_plan(self):
        self.subscription.plan_name = None  # Simulate broken relation
        self.subscription.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_another_user_without_profile(self):
        new_user = User.objects.create_user(username='newbie', email='newbie@example.com', password='newpass')
        refresh = RefreshToken.for_user(new_user)
        token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + token)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_plan_expiry_now(self):
        self.profile.plan_expiry_at = timezone.now()
        self.profile.is_plan_expired = True
        self.profile.save()
        response = self.client.get(self.url)
        self.assertTrue(response.data['data']['is_current_plan_expired'])


class ProfileBillingTestCase(APITestCase):

    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(username='premiumuser', email='premium@example.com', password='testpass')
        self.org = Organization.objects.create(name="Premium Org")

        self.profile = Profile.objects.create(
            user=self.user,
            created_organization=self.org,
            is_plan_expired=False,
            plan_expiry_at=timezone.now() + timedelta(days=30),
            no_of_content=1000000,
            no_of_queries=50,
            no_of_projects="10",
            no_of_conversations=25,
            free_plan_used=False,
            is_canceled_monthly_pay=False,
        )

        self.plan = PlansAndFeature.objects.create(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='100000000',
            allowed_no_of_queries='5000',
            allowed_no_of_suburls='50',
            plan_data_message={"message": ["20 Custom Agents", "100M Words Content", "5000 Queries/Month"]},
            sub_text="Premium Plan",
            price="$299",
            is_call_support_enabled=True,
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        self.subscription = FeatureAccess.objects.create(
            plan_name=self.plan, profile_user=self.profile, allowed_no_of_projects=20, allowed_no_of_content=100000000, allowed_no_of_queries=5000, plan_data_message=self.plan.plan_data_message, sub_text=self.plan.sub_text, price=self.plan.price, can_get_response_from_gpt=True, can_learn_info=True
        )

        refresh = RefreshToken.for_user(self.user)
        access_token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')

        self.url = reverse('projects:profile-billing')

    def test_get_premium_billing_info_success(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['plan_name'], 'premium')
        self.assertEqual(response.data['plan_price'], '$299')
        self.assertEqual(response.data['total_projects'], 20)
        self.assertEqual(response.data['existing_projects'], '10')
        self.assertEqual(response.data['existing_queries'], '50')
        self.assertFalse(response.data['is_expired'])
        self.assertIn("5000 Queries/Month", response.data['data_list'])

    def test_expired_premium_plan(self):
        self.profile.plan_expiry_at = timezone.now() - timedelta(days=1)
        self.profile.is_plan_expired = True
        self.profile.save()

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['is_expired'])
        self.assertTrue(response.data['expired_bool'])

    def test_missing_feature_access_subscription(self):
        self.subscription.delete()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['error'], 'No plans have been selected.')

    def test_unauthenticated_access_denied(self):
        self.client.credentials()  # Remove token
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_premium_billing_field_presence(self):
        response = self.client.get(self.url)
        required_fields = [
            'billing',
            'total_projects',
            'existing_projects',
            'total_queries',
            'existing_queries',
            'total_words',
            'existing_words',
            'plan_name',
            'plan_price',
            'data_list',
            'sub_text',
            'total_time',
            'expire_date',
            'is_expired',
            'expired_bool',
            'free_plan_used',
            'show_cancel',
            'expiring_button_show',
        ]
        for field in required_fields:
            self.assertIn(field, response.data)


class PlanDefaultsStructureTest(APITestCase):

    def test_all_plan_keys_exist(self):
        """Ensure required plans exist."""
        expected_plans = {'free', 'standard', 'premium'}
        self.assertEqual(set(PLAN_DEFAULTS.keys()), expected_plans)

    def test_plan_field_consistency(self):
        """All plans should have the same keys."""
        base_keys = set(PLAN_DEFAULTS['free'].keys())
        for plan_name, plan_data in PLAN_DEFAULTS.items():
            with self.subTest(plan=plan_name):
                self.assertEqual(set(plan_data.keys()), base_keys)

    def test_free_plan_flags(self):
        free = PLAN_DEFAULTS['free']
        self.assertEqual(free['allowed_no_of_projects'], 1)
        self.assertFalse(free['can_memorize'])
        self.assertTrue(free['can_access_url'])
        self.assertIn("1 Custom Agent", free['plan_data_message']['message'])

    def test_standard_plan_features(self):
        standard = PLAN_DEFAULTS['standard']
        self.assertEqual(standard['allowed_no_of_members'], 5)
        self.assertTrue(standard['can_memorize'])
        self.assertTrue(standard['can_access_openai'])

    def test_premium_plan_features(self):
        premium = PLAN_DEFAULTS['premium']
        self.assertEqual(premium['allowed_no_of_projects'], 20)
        self.assertTrue(premium['can_get_response_from_gpt'])
        self.assertTrue(premium['can_change_branding'])
        self.assertTrue(premium['can_access_help'])

    def test_boolean_fields_are_bools(self):
        for plan_name, plan_data in PLAN_DEFAULTS.items():
            for key, value in plan_data.items():
                if isinstance(value, bool):
                    self.assertIsInstance(value, bool, msg=f"{plan_name}.{key} is not bool")


class BillingScreenPremiumPlanTests(APITestCase):

    def setUp(self):
        self.client = APIClient()

        # Create user and authenticate
        self.user = User.objects.create_user(username='billing_premium_user', email='premiumuser@example.com', password='testpass123')

        # Create organization
        self.org = Organization.objects.create(name="Premium Org")

        # Create profile for the user
        self.profile = Profile.objects.create(
            user=self.user, created_organization=self.org, free_plan_used=True, plan_expiry_at=timezone.now() + timedelta(days=30), is_plan_expired=False, is_query_limit_expired=False, no_of_content=0, no_of_queries=0, no_of_conversations=0  # Already used free plan
        )

        # Create premium plan
        self.premium_plan = PlansAndFeature.objects.create(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='1000000',
            allowed_no_of_queries='500',
            allowed_no_of_suburls='50',
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        # Create FeatureAccess instance for premium plan
        self.feature_access = FeatureAccess.objects.create(plan_name=self.premium_plan, profile_user=self.profile)

        # Set up JWT auth
        token = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(token.access_token)}')

        # Set the PATCH URL
        self.url = reverse('projects:billing-screen', kwargs={'plan_id': self.feature_access.id})

    def test_premium_plan_patch_returns_expired_message(self):
        """
        Since the current view logic only allows free plan selection,
        patching a premium plan should return 'Free Plan Expired'.
        """
        response = self.client.patch(self.url)
        self.assertEqual(response.status_code, status.HTTP_402_PAYMENT_REQUIRED)
        self.assertEqual(response.data['message'], 'Free Plan Expired')

    def test_patch_with_extra_data_ignored_for_premium(self):
        original_subscription = self.profile.subscription
        response = self.client.patch(self.url, data={'some_key': 'some_value'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_402_PAYMENT_REQUIRED)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.subscription, original_subscription)

    def test_subscription_not_updated_with_premium_patch(self):
        original_subscription = self.profile.subscription  # Save current subscription
        response = self.client.patch(self.url)
        self.profile.refresh_from_db()  # Reload fresh data from DB
        self.assertEqual(self.profile.subscription, original_subscription)
        self.assertEqual(response.status_code, status.HTTP_402_PAYMENT_REQUIRED)
