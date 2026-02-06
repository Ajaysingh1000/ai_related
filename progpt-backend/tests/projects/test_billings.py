import pytest
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from tests.shared.factories import UserFactory, ProfileFactory, PlansAndFeatureFactory, FeatureAccessFactory, OrganizationFactory
from progpt_backend.enums import Platform, UserType


@pytest.mark.django_db
class TestBrowsePlansAPI:

    def test_get_browse_plans_success(self):
        """Test successful retrieval of browse plans"""
        user = UserFactory()
        profile = ProfileFactory(user=user)
        organization = OrganizationFactory(owner=profile.id)
        plan = PlansAndFeatureFactory(name='free')
        FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/billing-plans/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'data' in response.data
        assert 'all_plans' in response.data['data']
        assert 'current_plan_name' in response.data['data']
        assert 'is_current_plan_expired' in response.data['data']
        assert 'free_plan_used' in response.data['data']

    def test_get_browse_plans_unauthenticated(self):
        """Test browse plans without authentication"""
        organization = OrganizationFactory()
        client = APIClient()

        url = f'/projects/billing-plans/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_browse_plans_no_profile(self):
        """Test browse plans when profile doesn't exist"""
        user = UserFactory()
        organization = OrganizationFactory(owner=999)  # Non-existent profile ID
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/billing-plans/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert 'detail' in response.data


@pytest.mark.django_db
class TestProfileBillingAPIView:

    def test_get_profile_billing_success(self):
        """Test successful retrieval of profile billing"""
        user = UserFactory()
        profile = ProfileFactory(user=user)
        organization = OrganizationFactory(owner=profile.id)
        plan = PlansAndFeatureFactory(name='free', plan_data_message={})
        FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/profile-billing/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        required_fields = ['billing', 'total_projects', 'existing_projects', 'total_queries', 'existing_queries', 'total_words', 'existing_words', 'plan_name', 'plan_price', 'data_list', 'sub_text', 'total_time', 'is_expired']
        for field in required_fields:
            assert field in response.data

    def test_get_profile_billing_no_plan(self):
        """Test profile billing without feature access"""
        user = UserFactory()
        profile = ProfileFactory(user=user)
        organization = OrganizationFactory(owner=profile.id)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/profile-billing/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'No plans have been selected' in response.data['error']

    def test_get_profile_billing_unauthenticated(self):
        """Test profile billing without authentication"""
        organization = OrganizationFactory()
        client = APIClient()

        url = f'/projects/profile-billing/{organization.id}/'
        response = client.get(url)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestBillingScreen:

    def test_patch_billing_free_plan_success(self):
        """Test successful free plan selection"""
        user = UserFactory()
        profile = ProfileFactory(user=user, free_plan_used=False)
        plan = PlansAndFeatureFactory(name='free')
        feature_access = FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/billing/{feature_access.id}/'
        response = client.patch(url, {})

        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'Free Plan Selected'

    def test_patch_billing_free_plan_already_used(self):
        """Test free plan selection when already used"""
        user = UserFactory()
        profile = ProfileFactory(user=user, free_plan_used=True)
        plan = PlansAndFeatureFactory(name='free')
        feature_access = FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/billing/{feature_access.id}/'
        response = client.patch(url, {})

        assert response.status_code == status.HTTP_402_PAYMENT_REQUIRED
        assert response.data['message'] == 'Free Plan Expired'

    def test_patch_billing_non_free_plan(self):
        """Test billing with non-free plan"""
        user = UserFactory()
        profile = ProfileFactory(user=user, free_plan_used=False)
        plan = PlansAndFeatureFactory(name='premium')
        feature_access = FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/projects/billing/{feature_access.id}/'
        response = client.patch(url, {})

        assert response.status_code == status.HTTP_402_PAYMENT_REQUIRED
        assert response.data['message'] == 'Free Plan Expired'

    def test_patch_billing_unauthenticated(self):
        """Test billing without authentication"""
        profile = ProfileFactory()
        plan = PlansAndFeatureFactory(name='free')
        feature_access = FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        url = f'/projects/billing/{feature_access.id}/'
        response = client.patch(url, {})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_patch_billing_invalid_plan_id(self):
        """Test billing with non-existent plan ID"""
        user = UserFactory()
        ProfileFactory(user=user)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/billing/999/'

        with pytest.raises(Exception):
            response = client.patch(url, {})
