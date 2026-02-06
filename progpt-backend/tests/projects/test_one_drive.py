import pytest
from unittest.mock import patch
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
import uuid

from tests.shared.factories import OrganizationFactory, ProjectFactory, MicrosoftTokenFactory, PlansAndFeatureFactory, FeatureAccessFactory
from projects.models import MicrosoftToken


@pytest.mark.django_db
class TestOneDriveRedirect:
    """Test OneDrive authentication redirect functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.url = reverse('projects:onedrive-redirect')

    # @patch('projects.apis.onedrive.requests.get')
    def test_redirect_to_onedrive_with_temp_project_id(self):
        """Test redirect to OneDrive with temporary project ID"""
        temp_project_id = str(uuid.uuid4())
        params = {'temp_project_id_onedrive': temp_project_id}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert 'auth_url' in response.data
        assert 'login.microsoftonline.com' in response.data['auth_url']
        assert 'temp_onedrive' in response.data['auth_url']

    # @patch('projects.apis.onedrive.requests.get')
    def test_redirect_to_onedrive_with_project_id(self):
        """Test redirect to OneDrive with existing project ID"""
        project = ProjectFactory(user=self.user)
        params = {'project_id': str(project.id)}
        response = self.client.get(self.url, params)
        assert response.status_code == status.HTTP_200_OK
        assert 'auth_url' in response.data
        assert 'login.microsoftonline.com' in response.data['auth_url']
        assert 'project_id' in response.data['auth_url']

    # @patch('projects.apis.onedrive.requests.get')
    def test_redirect_to_onedrive_unauthorized(self):
        """Test redirect to OneDrive without authentication"""
        client = APIClient()
        response = client.get(self.url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestOneDriveCallback:
    """Test OneDrive callback functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, user):
        self.user = user
        self.client = APIClient()
        self.url = reverse('projects:onedrive-callback')

    @patch('projects.apis.onedrive.requests.post')
    @patch('projects.apis.onedrive.requests.get')
    def test_onedrive_callback_success_with_temp_project(self, mock_get, mock_post):
        """Test successful OneDrive callback with temporary project"""
        # Mock token exchange
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {'access_token': 'test_access_token', 'refresh_token': 'test_refresh_token', 'expires_in': 3600}

        # Mock Microsoft Graph API call
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = {'mail': 'test@example.com'}

        temp_project_id = str(uuid.uuid4())
        state = f"user_id={self.user.id}&temp_onedrive={temp_project_id}"
        params = {'code': 'test_auth_code', 'state': state}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert MicrosoftToken.objects.filter(user=self.user, temp_project_id=temp_project_id).exists()

    @patch('projects.apis.onedrive.requests.post')
    @patch('projects.apis.onedrive.requests.get')
    def test_onedrive_callback_success_with_project_id(self, mock_get, mock_post):
        """Test successful OneDrive callback with existing project"""
        project = ProjectFactory(user=self.user)

        # Mock token exchange
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {'access_token': 'test_access_token', 'refresh_token': 'test_refresh_token', 'expires_in': 3600}

        # Mock Microsoft Graph API call
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = {'mail': 'test@example.com'}

        state = f"user_id={self.user.id}&project_id={project.id}"
        params = {'code': 'test_auth_code', 'state': state}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert MicrosoftToken.objects.filter(user=self.user, project_id=project).exists()

    def test_onedrive_callback_missing_code(self):
        """Test OneDrive callback with missing code parameter"""
        params = {'state': 'test_state'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_onedrive_callback_missing_state(self):
        """Test OneDrive callback with missing state parameter"""
        params = {'code': 'test_code'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_onedrive_callback_invalid_user_id(self):
        """Test OneDrive callback with invalid user ID"""
        params = {'code': 'test_code', 'state': 'user_id=999999&temp_onedrive=test'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'error' in response.data

    @patch('projects.apis.onedrive.requests.post')
    def test_onedrive_callback_token_exchange_failed(self, mock_post):
        """Test OneDrive callback when token exchange fails"""
        mock_post.return_value.status_code = 400
        mock_post.return_value.json.return_value = {'error': 'invalid_grant'}

        state = f"user_id={self.user.id}&temp_onedrive=test"
        params = {'code': 'test_code', 'state': state}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    @patch('projects.apis.onedrive.requests.post')
    @patch('projects.apis.onedrive.requests.get')
    def test_onedrive_callback_existing_connection(self, mock_get, mock_post):
        """Test OneDrive callback when connection already exists"""
        temp_project_id = str(uuid.uuid4())
        MicrosoftTokenFactory(user=self.user, user_email='test@example.com', temp_project_id=temp_project_id)

        # Mock token exchange
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {'access_token': 'test_access_token', 'refresh_token': 'test_refresh_token', 'expires_in': 3600}

        # Mock Microsoft Graph API call
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = {'mail': 'test@example.com'}

        state = f"user_id={self.user.id}&temp_onedrive={temp_project_id}"
        params = {'code': 'test_code', 'state': state}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestOneDriveConnectionStatus:
    """Test OneDrive connection status functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.url = reverse('projects:onedrive-connected')

    def test_get_connection_status_not_connected(self):
        """Test getting connection status when not connected"""
        params = {'project_id': str(uuid.uuid4())}
        response = self.client.get(self.url, params)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_onedrive_connected'] is False
        assert response.data['email'] is None

    def test_get_connection_status_connected_with_project(self):
        """Test getting connection status when connected to project"""
        project = ProjectFactory(user=self.user)
        MicrosoftTokenFactory(user=self.user, project_id=project, user_email='test@example.com')
        params = {'project_id': str(project.id)}
        response = self.client.get(self.url, params)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_onedrive_connected'] is True
        assert 'test@example.com' in response.data['email']

    def test_get_connection_status_connected_with_temp_project(self):
        """Test getting connection status when connected to temp project"""
        temp_project_id = str(uuid.uuid4())
        MicrosoftTokenFactory(user=self.user, temp_project_id=temp_project_id, user_email='test@example.com')

        params = {'temp_project_id_onedrive': temp_project_id}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_onedrive_connected'] is True
        assert 'test@example.com' in response.data['email']

    def test_delete_connection_success_with_project(self):
        """Test deleting connection for project"""
        project = ProjectFactory(user=self.user)
        MicrosoftTokenFactory(user=self.user, project_id=project, user_email='test@example.com')

        url = f"{self.url}?project_id={project.id}&email=test@example.com"

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'Successfully disconnected' in response.data['message']
        assert not MicrosoftToken.objects.filter(user=self.user, project_id=project, user_email='test@example.com').exists()


@pytest.mark.django_db
class TestOneDriveDownloadLink:
    """Test OneDrive file download functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = OrganizationFactory(owner=self.profile.id)
        self.project = ProjectFactory(user=self.user, organization=self.organization)

        # Create enterprise plan with OneDrive access
        enterprise_plan = PlansAndFeatureFactory(name='enterprise', can_access_one_drive=True)
        self.feature_access = FeatureAccessFactory(profile_user=self.profile, plan_name=enterprise_plan)

    def test_download_link_invalid_request_data(self):
        """Test download link with invalid request data"""
        url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
        data = {'files': 'invalid_data'}

        response = self.client.post(url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_download_link_too_many_files(self):
        """Test download link with too many files"""
        url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
        data = {'files': {'test@example.com': ['file1', 'file2', 'file3', 'file4', 'file5', 'file6', 'file7', 'file8', 'file9', 'file10', 'file11']}}

        response = self.client.post(url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Maximum of 10 files' in response.data['error']

    def test_download_link_project_not_found(self):
        """Test download link with non-existent project"""
        url = reverse('projects:onedrive-download-link', kwargs={'project_id': str(uuid.uuid4())})
        data = {'files': {'test@example.com': ['file1']}}

        response = self.client.post(url, data, format='json')

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'error' in response.data

    def test_download_link_plan_does_not_have_access(self):
        """Test download link when plan doesn't have OneDrive access"""
        # Create a plan without OneDrive access and update the feature access
        basic_plan = PlansAndFeatureFactory(name='basic', can_access_one_drive=False)
        self.feature_access.plan_name = basic_plan
        self.feature_access.save()

        url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
        data = {'files': {'test@example.com': ['file1']}}

        response = self.client.post(url, data, format='json')

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert 'does not have access to One Drive features' in response.data['error']

    # @patch('projects.apis.onedrive.refresh_microsoft_token')
    # @patch('projects.apis.onedrive.requests.get')
    # def test_download_link_success(self, mock_get, mock_refresh):
    #     """Test successful file download from OneDrive"""
    #     # Mock token refresh
    #     mock_refresh.return_value = ('test_access_token', None)

    #     # Mock Microsoft Graph API calls
    #     mock_get.return_value.status_code = 200
    #     mock_get.return_value.json.return_value = {'name': 'test.pdf', '@microsoft.graph.downloadUrl': 'https://example.com/download', 'size': 1024}

    #     # Mock file download
    #     mock_get.return_value.content = b'test file content'

    #     MicrosoftTokenFactory(user=self.user, project_id=self.project, user_email='test@example.com')

    #     url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
    #     data = {'files': {'test@example.com': [{'id': 'file123', 'name': 'test.pdf'}]}}

    #     response = self.client.post(url, data, format='json')

    #     assert response.status_code == status.HTTP_200_OK
    #     assert 'files' in response.data

    @patch('projects.apis.onedrive.refresh_microsoft_token')
    def test_download_link_no_token_found(self, mock_refresh):
        """Test download link when no token is found"""
        mock_refresh.return_value = (None, 'No token record')

        url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
        data = {'files': {'test@example.com': [{'id': 'file123', 'name': 'test.pdf'}]}}

        response = self.client.post(url, data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert 'files' in response.data
        assert len(response.data['files']) > 0
        assert 'error' in response.data['files'][0]

    def test_download_link_unauthorized(self):
        """Test download link without authentication"""
        client = APIClient()
        url = reverse('projects:onedrive-download-link', kwargs={'project_id': self.project.id})
        data = {'files': {'test@example.com': ['file1']}}

        response = client.post(url, data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestOneDriveIntegration:
    """Integration tests for OneDrive functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = OrganizationFactory(owner=self.profile.id)
        self.project = ProjectFactory(user=self.user, organization=self.organization)

    def test_full_onedrive_workflow(self):
        """Test complete OneDrive workflow from connection to file processing"""
        # Step 1: Check initial connection status
        url = reverse('projects:onedrive-connected')
        params = {'project_id': str(self.project.id)}

        response = self.client.get(url, params)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_onedrive_connected'] is False

        # Step 2: Create Microsoft token
        MicrosoftTokenFactory(user=self.user, project_id=self.project, user_email='test@example.com')

        # Step 3: Check connection status after token creation
        response = self.client.get(url, params)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_onedrive_connected'] is True
        assert 'test@example.com' in response.data['email']

        # Step 4: Delete connection
        params['email'] = 'test@example.com'
        response = self.client.delete(url, params)
        assert response.status_code == status.HTTP_200_OK
        assert 'Successfully disconnected' in response.data['message']
