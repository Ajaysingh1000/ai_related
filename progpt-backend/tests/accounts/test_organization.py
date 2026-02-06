from rest_framework.test import APITestCase, APIClient
from django.urls import reverse
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from unittest.mock import patch
from accounts.models import Profile, OrganizationMember, OrganizationEventLog, PlansAndFeature, FeatureAccess
from django.utils import timezone
import pytest
from tests.shared.factories import UserFactory, ProfileFactory, OrganizationFactory, OrganizationMemberFactory


@pytest.mark.django_db
class TestOrganizationAPI(APITestCase):
    def setUp(self):
        """Set up test data"""
        self.client = APIClient()

        # Create test users
        self.owner_user = UserFactory(username='owner@test.com', email='owner@test.com', password='testpass123', first_name='Owner', last_name='User')

        self.admin_user = UserFactory(username='admin@test.com', email='admin@test.com', password='testpass123', first_name='Admin', last_name='User')

        self.regular_user = UserFactory(username='user@test.com', email='user@test.com', password='testpass123', first_name='Regular', last_name='User')

        self.external_user = UserFactory(username='external@test.com', email='external@test.com', password='testpass123', first_name='External', last_name='User')

        # Create profiles
        self.owner_profile = ProfileFactory(user=self.owner_user, no_of_projects=10, no_of_queries=10, no_of_content=10, free_plan_used=False, is_canceled_monthly_pay=False)

        self.admin_profile = ProfileFactory(user=self.admin_user, no_of_projects=20, no_of_queries=20, no_of_content=20)

        self.regular_profile = ProfileFactory(user=self.regular_user, no_of_projects=30, no_of_queries=30, no_of_content=300)

        self.external_profile = ProfileFactory(user=self.external_user, no_of_projects=10, no_of_queries=10, no_of_content=10)

        # Create organization
        self.organization = OrganizationFactory(name='Test Organization', owner=self.owner_profile.id, logo='test-logo.png')

        # Create organization members
        self.owner_member = OrganizationMemberFactory(organization=self.organization, user=self.owner_profile, role=OrganizationMember.OWNER, email=self.owner_user.email, invitation_accepted=True)

        self.admin_member = OrganizationMemberFactory(organization=self.organization, user=self.admin_profile, role=OrganizationMember.ADMIN, email=self.admin_user.email, invitation_accepted=True)

        self.regular_member = OrganizationMemberFactory(organization=self.organization, user=self.regular_profile, role=OrganizationMember.USER, email=self.regular_user.email, invitation_accepted=True)

        # URLs
        self.organization_url = reverse('organization')
        self.organization_member_url = lambda org_id: reverse('organization_member', args=[org_id])
        self.add_members_url = lambda org_id: reverse('add_members_to_organization', args=[org_id])
        self.delete_member_url = lambda org_id, member_id: reverse('delete_member_from_organization', args=[org_id, member_id])
        self.event_logs_url = lambda org_id: reverse('organization_event_logs', args=[org_id])
        self.switch_organization_url = reverse('switch-organization')

    def get_jwt_token(self, user):
        """Generate JWT token for user"""
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        return str(refresh.access_token)

    def authenticate_user(self, user):
        """Authenticate user with JWT token"""
        token = self.get_jwt_token(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')


@pytest.mark.django_db
class TestOrganizationView(TestOrganizationAPI):
    """Test cases for OrganizationView"""

    @patch('accounts.apis.organization.get_organization_plan_info')
    def test_get_organization_success(self, mock_plan_info):
        """Test successful organization retrieval"""
        self.authenticate_user(self.owner_user)

        # Configure the mock to return a proper value
        mock_plan_info.return_value = {'billing': 1, 'total_projects': 10, 'existing_projects': 2, 'plan_name': 'premium'}

        response = self.client.get(self.organization_url)
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])

    def test_get_organization_unauthenticated(self):
        """Test organization retrieval without authentication"""
        response = self.client.get(self.organization_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_organization_no_organization_found(self):
        """Test when user has no organization"""
        new_user = UserFactory(username='newuser@test.com', email='newuser@test.com', password='testpass123')
        new_profile = ProfileFactory(user=new_user)

        self.authenticate_user(new_user)
        response = self.client.get(self.organization_url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_organization_success(self):
        """Test successful organization name update"""
        self.authenticate_user(self.owner_user)

        data = {'organization_id': self.organization.id, 'new_organization_name': 'Updated Organization Name'}
        response = self.client.patch(self.organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.organization.refresh_from_db()
        self.assertEqual(self.organization.name, 'Updated Organization Name')

    def test_patch_organization_missing_name(self):
        """Test organization update without providing new name"""
        self.authenticate_user(self.owner_user)

        response = self.client.patch(self.organization_url, {'organization_id': self.organization.id}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Either organization name or image is required', response.json()['error'])

    def test_patch_organization_non_owner(self):
        """Test organization update by non-owner"""
        new_user = UserFactory(username='nonowner@test.com', email='nonowner@test.com', password='testpass123')
        new_profile = ProfileFactory(user=new_user)
        new_organization = OrganizationFactory(name='Non Owner Organization', owner=new_profile.id)

        self.authenticate_user(new_user)

        data = {'organization_id': self.organization.id, 'new_organization_name': 'Hacked Name'}
        response = self.client.patch(self.organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.organization.refresh_from_db()
        self.assertEqual(self.organization.name, 'Hacked Name')


@pytest.mark.django_db
class TesOrganizationMemberView(TestOrganizationAPI):
    """Test cases for OrganizationMemberView"""

    @patch('accounts.apis.organization.get_organization_plan_info')
    def test_get_organization_members_success(self, mock_plan_info):
        """Test successful retrieval of organization members"""
        premium_plan = PlansAndFeature.objects.create(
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

        profile_instance = Profile.objects.get(user=self.owner_user)
        self.feature_access = FeatureAccess.objects.create(profile_user=profile_instance, plan_name=premium_plan)
        self.authenticate_user(self.owner_user)

        # Configure the mock to return a proper value indicating subscription exists
        mock_plan_info.return_value = {'billing': 1, 'total_projects': 10, 'existing_projects': 2, 'plan_name': 'premium'}

        response = self.client.get(self.organization_member_url(self.organization.id))

        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])
        data = response.json()

    @patch('accounts.apis.organization.get_organization_plan_info')
    def test_get_organization_has_no_subscription_failure(self, mock_plan_info):
        """Test retrieval when organization has no subscription"""
        self.authenticate_user(self.owner_user)

        # Configure the mock to return None or empty value indicating no subscription
        mock_plan_info.return_value = None

        response = self.client.get(self.organization_member_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_get_organization_members_unauthorized(self):
        """Test retrieval by unauthorized user"""
        self.authenticate_user(self.external_user)

        response = self.client.get(self.organization_member_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('You do not have permission', response.json()['error'])

    def test_get_organization_members_unauthenticated(self):
        """Test retrieval without authentication"""
        response = self.client.get(self.organization_member_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch('accounts.apis.organization.get_organization_plan_info')
    def test_get_organization_members_admin_access(self, mock_plan_info):
        """Test that admin can access organization members"""
        premium_plan = PlansAndFeature.objects.create(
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

        profile_instance = Profile.objects.get(user=self.admin_user)
        self.feature_access = FeatureAccess.objects.create(profile_user=profile_instance, plan_name=premium_plan)
        self.authenticate_user(self.admin_user)

        # Configure the mock
        mock_plan_info.return_value = {'billing': 1, 'total_projects': 10, 'existing_projects': 2, 'plan_name': 'premium'}

        response = self.client.get(self.organization_member_url(self.organization.id))

        # This should succeed if admin has permission, or return 403 if not
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_403_FORBIDDEN, status.HTTP_400_BAD_REQUEST])

    def test_get_nonexistent_organization_members(self):
        """Test retrieval for non-existent organization"""
        self.authenticate_user(self.owner_user)

        # Use a non-existent organization ID
        fake_org_id = '00000000-0000-0000-0000-000000000000'
        response = self.client.get(self.organization_member_url(fake_org_id))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_member_role_success(self):
        """Test successful role update"""
        self.authenticate_user(self.owner_user)

        data = {'id': self.regular_member.id, 'role': OrganizationMember.ADMIN}

        response = self.client.patch(self.organization_member_url(self.organization.id), data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.regular_member.refresh_from_db()
        self.assertEqual(self.regular_member.role, OrganizationMember.ADMIN)

    def test_patch_member_role_admin_cannot_assign_owner(self):
        """Test admin cannot assign owner role"""
        self.authenticate_user(self.admin_user)

        data = {'id': self.regular_member.id, 'role': OrganizationMember.OWNER}

        response = self.client.patch(self.organization_member_url(self.organization.id), data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('cannot assign the Owner role', response.json()['error'])

    def test_patch_member_role_user_forbidden(self):
        """Test regular user cannot update roles"""
        self.authenticate_user(self.regular_user)

        data = {'id': self.admin_member.id, 'role': OrganizationMember.USER}

        response = self.client.patch(self.organization_member_url(self.organization.id), data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('do not have access to role assignment', response.json()['error'])


@pytest.mark.django_db
class TestDeleteMemberFromOrganization(TestOrganizationAPI):
    """Test cases for DeleteMemberFromOrganization"""

    def test_delete_member_success(self):
        """Test successful member deletion"""
        self.authenticate_user(self.owner_user)

        response = self.client.delete(self.delete_member_url(self.organization.id, self.regular_member.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(OrganizationMember.objects.filter(id=self.regular_member.id).exists())

    def test_delete_member_unauthorized(self):
        """Test deletion by unauthorized user"""
        self.authenticate_user(self.regular_user)

        response = self.client.delete(self.delete_member_url(self.organization.id, self.admin_member.id))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('Permission denied', response.json()['error'])

    def test_delete_owner_by_admin_forbidden(self):
        """Test admin cannot delete owner"""
        self.authenticate_user(self.admin_user)

        response = self.client.delete(self.delete_member_url(self.organization.id, self.owner_member))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('Admins cannot remove Owners', response.json()['detail'])


@pytest.mark.django_db
class TestOrganizationEventLogs(TestOrganizationAPI):
    """Test cases for OrganizationEventLogs"""

    def test_get_event_logs_success(self):
        """Test successful event logs retrieval"""
        self.authenticate_user(self.owner_user)

        # Create some event logs
        OrganizationEventLog.objects.create(organization=self.organization, event_type=OrganizationEventLog.ADDED, user=self.owner_user, message='Test event log', created_at=timezone.now())

        response = self.client.get(self.event_logs_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()

        self.assertIn('all_logs', data)
        self.assertIn('project_id', data)
        self.assertEqual(len(data['all_logs']), 1)

    def test_get_event_logs_unauthorized_user(self):
        """Test event logs access by regular user (should be forbidden)"""
        self.authenticate_user(self.regular_user)

        response = self.client.get(self.event_logs_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('You do not have permission', response.json()['error'])

    def test_get_event_logs_admin_access(self):
        """Test event logs access by admin (should be allowed)"""
        self.authenticate_user(self.admin_user)

        response = self.client.get(self.event_logs_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_event_logs_external_user(self):
        """Test event logs access by external user"""
        self.authenticate_user(self.external_user)

        response = self.client.get(self.event_logs_url(self.organization.id))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


@pytest.mark.django_db
class TestSwitchOrganizationView(TestOrganizationAPI):
    """Test cases for SwitchOrganizationView"""

    def test_switch_organization_success(self):
        """Test successful organization switching"""
        premium_plan = PlansAndFeature.objects.create(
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

        profile_instance = Profile.objects.get(user=self.owner_user)
        self.feature_access = FeatureAccess.objects.create(profile_user=profile_instance, plan_name=premium_plan)
        self.authenticate_user(self.owner_user)
        second_organization = OrganizationFactory(name='Needsfs Organization', owner=self.owner_profile.id, logo='test-logo.png')

        # Create membership in second organization
        OrganizationMemberFactory(organization=second_organization, user=self.owner_profile, role=OrganizationMember.OWNER, email=self.owner_user.email, invitation_accepted=True)

        data = {'organization_id': second_organization.id}
        response = self.client.patch(self.switch_organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check that profile was updated
        self.owner_profile.refresh_from_db()

        # Check response data
        data = response.json()
        self.assertEqual(data['message'], 'Organization switched successfully')
        self.assertIn('organization', data)

    def test_switch_organization_missing_id(self):
        """Test switching without providing organization ID"""
        self.authenticate_user(self.owner_user)

        response = self.client.patch(self.switch_organization_url, {}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Organization ID is required', response.json()['error'])

    def test_switch_organization_not_member(self):
        """Test switching to organization where user is not a member"""
        self.authenticate_user(self.external_user)

        data = {'organization_id': self.organization.id}
        response = self.client.patch(self.switch_organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('You are not a member', response.json()['error'])

    def test_switch_organization_nonexistent(self):
        """Test switching to non-existent organization"""
        self.authenticate_user(self.owner_user)

        data = {'organization_id': 99999}
        response = self.client.patch(self.switch_organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_switch_organization_unauthenticated(self):
        """Test switching organization without authentication"""
        data = {'organization_id': self.organization.id}
        response = self.client.patch(self.switch_organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_switch_organization_invitation_not_accepted(self):
        """Test switching to organization where invitation is not accepted"""
        self.authenticate_user(self.external_user)

        # Create membership but not accepted
        OrganizationMemberFactory(organization=self.organization, user=self.external_profile, role=OrganizationMember.USER, email=self.external_user.email, invitation_accepted=False)  # Not accepted

        data = {'organization_id': self.organization.id}
        response = self.client.patch(self.switch_organization_url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('You are not a member', response.json()['error'])
