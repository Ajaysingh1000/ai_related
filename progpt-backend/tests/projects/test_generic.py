import pytest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.models import Group
from tests.shared.factories import UserFactory, ProfileFactory, ProjectFactory, DataSourceFactory, PlansAndFeatureFactory, FeatureAccessFactory, OrganizationFactory
from projects.models import DataSource


@pytest.mark.django_db
class TestContactUs:

    def test_contact_us_premium_user(self):
        """Test contact us for premium user"""
        user = UserFactory()
        organization = OrganizationFactory()
        profile = ProfileFactory(user=user)
        plan = PlansAndFeatureFactory(name='premium')
        FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/contact/'
        response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['visible'] is True
        assert response.data['plans_name'] == 'premium'

    def test_contact_us_free_user(self):
        """Test contact us for free user"""
        user = UserFactory()
        organization = OrganizationFactory()
        profile = ProfileFactory(user=user)
        plan = PlansAndFeatureFactory(name='free')
        FeatureAccessFactory(profile_user=profile, plan_name=plan)

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/contact/'
        response = client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['visible'] is False
        assert response.data['plans_name'] == 'free'

    def test_contact_us_no_profile(self):
        """Test contact us when subscription doesn't exist"""
        user = UserFactory()
        profile = ProfileFactory(user=user)
        # No FeatureAccess created - this will cause the subscription error

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/contact/'

        with pytest.raises(Exception):
            client.get(url)

    def test_contact_us_unauthenticated(self):
        """Test contact us without authentication"""
        client = APIClient()

        url = '/projects/contact/'
        response = client.get(url)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestRecrawlData:

    @patch('projects.apis.generic.trigger_lambda')
    @patch('projects.apis.generic.delete_embeddings')
    @patch('projects.apis.generic.confluence_dataChunk_creation')
    def test_recrawl_data_web_url_success(self, mock_confluence_chunk, mock_delete_embeddings, mock_trigger):
        """Test successful recrawl of web URL data source"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        organization = OrganizationFactory()
        profile = ProfileFactory(user=user, no_of_content=1000, plan_expiry_at=datetime.now(timezone.utc) + timedelta(days=30))
        plan = PlansAndFeatureFactory(name='premium', allowed_no_of_content=100000)
        FeatureAccessFactory(profile_user=profile, plan_name=plan, allowed_no_of_content=100000)
        project = ProjectFactory(user=user, organization=organization)
        data_source = DataSourceFactory(project=project, type=DataSource.WebURL, data_url='https://example.com')

        organization.owner = profile.id
        organization.save()

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/recrawl/'
        data = {'id': data_source.id, 'data_source_type': DataSource.WebURL}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'File is Recrawled'
        mock_trigger.assert_called_once()

    @patch('projects.apis.generic.trigger_lambda')
    @patch('projects.apis.generic.delete_embeddings')
    def test_recrawl_data_upload_success(self, mock_delete_embeddings, mock_trigger):
        """Test successful recrawl of upload data source"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        organization = OrganizationFactory()
        profile = ProfileFactory(user=user, no_of_content=1000, plan_expiry_at=datetime.now(timezone.utc) + timedelta(days=30))
        plan = PlansAndFeatureFactory(name='premium', allowed_no_of_content=100000)
        FeatureAccessFactory(profile_user=profile, plan_name=plan, allowed_no_of_content=100000)
        project = ProjectFactory(user=user, organization=organization)
        data_source = DataSourceFactory(project=project, type=DataSource.Uploads, data_url='/upload/test_file.pdf')

        organization.owner = profile.id
        organization.save()

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/recrawl/'
        data = {'id': data_source.id}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'File is Recrawled'

    def test_recrawl_data_expired_plan(self):
        """Test recrawl with expired plan"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        organization = OrganizationFactory()
        profile = ProfileFactory(user=user, is_plan_expired=True, plan_expiry_at=datetime.now(timezone.utc) - timedelta(days=1))
        plan = PlansAndFeatureFactory(name='free')
        FeatureAccessFactory(profile_user=profile, plan_name=plan)
        project = ProjectFactory(user=user, organization=organization)
        data_source = DataSourceFactory(project=project, type=DataSource.WebURL)

        organization.owner = profile.id
        organization.save()

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/recrawl/'
        data = {'id': data_source.id}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_recrawl_data_invalid_data(self):
        """Test recrawl with invalid data"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        ProfileFactory(user=user)  # Create profile for permission check

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/recrawl/'
        data = {'id': 999999}  # Non-existent ID

        with pytest.raises(DataSource.DoesNotExist):
            client.post(url, data, format='json')

    def test_recrawl_data_unauthenticated(self):
        """Test recrawl without authentication"""
        client = APIClient()

        url = '/projects/recrawl/'
        data = {'id': 1}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestBulkRecrawl:

    @patch('projects.apis.generic.trigger_lambda')
    @patch('projects.apis.generic.delete_embeddings')
    @patch('projects.apis.generic.confluence_dataChunk_creation')
    def test_bulk_recrawl_success(self, mock_confluence_chunk, mock_delete_embeddings, mock_trigger):
        """Test successful bulk recrawl"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        organization = OrganizationFactory()
        profile = ProfileFactory(user=user, no_of_content=1000, plan_expiry_at=datetime.now(timezone.utc) + timedelta(days=30))
        plan = PlansAndFeatureFactory(name='premium', allowed_no_of_content=100000)
        FeatureAccessFactory(profile_user=profile, plan_name=plan, allowed_no_of_content=100000)
        project = ProjectFactory(user=user, organization=organization)
        data_source1 = DataSourceFactory(project=project, type=DataSource.WebURL)
        data_source2 = DataSourceFactory(project=project, type=DataSource.Uploads)

        organization.owner = profile.id
        organization.save()

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/bulk-recrawl/'
        data = {'id': str(project.id), 'data_id_list': [data_source1.id, data_source2.id]}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert mock_trigger.call_count == 2

    def test_bulk_recrawl_expired_plan(self):
        """Test bulk recrawl with expired plan"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        organization = OrganizationFactory()
        profile = ProfileFactory(user=user, is_plan_expired=True, plan_expiry_at=datetime.now(timezone.utc) - timedelta(days=1))
        plan = PlansAndFeatureFactory(name='free')
        FeatureAccessFactory(profile_user=profile, plan_name=plan)
        project = ProjectFactory(user=user, organization=organization)
        data_source = DataSourceFactory(project=project, type=DataSource.WebURL)

        organization.owner = profile.id
        organization.save()

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/bulk-recrawl/'
        data = {'id': str(project.id), 'data_id_list': [data_source.id]}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_bulk_recrawl_invalid_data(self):
        """Test bulk recrawl with invalid data"""
        user = UserFactory()
        # Add user to super admin group
        super_admin_group, _ = Group.objects.get_or_create(name='super admin')
        user.groups.add(super_admin_group)

        ProfileFactory(user=user)  # Create profile for permission check

        client = APIClient()
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType

        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = '/projects/bulk-recrawl/'
        data = {}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_bulk_recrawl_unauthenticated(self):
        """Test bulk recrawl without authentication"""
        client = APIClient()

        url = '/projects/bulk-recrawl/'
        data = {'id': 'test-id', 'data_id_list': [1, 2]}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
