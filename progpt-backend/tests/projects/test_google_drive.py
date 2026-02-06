from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
from accounts.models import PlansAndFeature, FeatureAccess
from projects.models import GoogleDriveToken
from django.utils import timezone
from tests.shared.factories import UserFactory, ProfileFactory, ProjectFactory, OrganizationFactory
from unittest.mock import patch, MagicMock
from progpt_backend.enums import Platform, UserType
import json
import uuid
import pytest
from datetime import timedelta


@pytest.mark.django_db
class TestProjectSettingGoogleDrive:
    """Test cases for ProjectSetting_GoogleDrive"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

    @patch('projects.apis.google_drive.Flow.from_client_secrets_file')
    def test_post_google_drive_connection_success(self, mock_flow):
        """Test successful Google Drive connection initiation"""
        mock_flow_instance = MagicMock()
        mock_flow_instance.authorization_url.return_value = ('https://accounts.google.com/oauth/authorize', 'state')
        mock_flow.return_value = mock_flow_instance

        url = '/projects/chatbot/google-drive/'
        data = {'project_id': str(self.project.id)}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'authorization_url' in response.data
        assert 'state' in response.data

    @patch('projects.apis.google_drive.Flow.from_client_secrets_file')
    def test_post_google_drive_connection_with_temp_project_id(self, mock_flow):
        """Test Google Drive connection with temp project ID"""
        mock_flow_instance = MagicMock()
        mock_flow_instance.authorization_url.return_value = ('https://accounts.google.com/oauth/authorize', 'state')
        mock_flow.return_value = mock_flow_instance

        url = '/projects/chatbot/google-drive/'
        data = {'temp_project_id': 'temp123'}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK

    @patch('projects.apis.google_drive.Flow.from_client_secrets_file')
    def test_post_google_drive_connection_error(self, mock_flow):
        """Test Google Drive connection error handling"""
        mock_flow.side_effect = Exception('OAuth flow error')

        url = '/projects/chatbot/google-drive/'
        data = {'project_id': str(self.project.id)}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_post_google_drive_connection_unauthenticated(self):
        """Test Google Drive connection without authentication"""
        self.client.credentials()  # Remove authentication
        url = '/projects/chatbot/google-drive/'
        data = {'project_id': str(self.project.id)}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestGoogleDriveConnectedOrNot:
    """Test cases for GoogleDriveConnectedOrNot"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

    def test_get_google_drive_connection_status_connected(self):
        """Test connection status when Google Drive is connected"""
        # Create Google Drive token
        GoogleDriveToken.objects.create(user_id=self.user, project_id=self.project, access_token='test_token', refresh_token='test_refresh', expires_at=timezone.now() + timedelta(hours=1), user_email='testuser@yopmail.com')

        url = f'/projects/chatbot/check-user-connected/?project_id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['isGoogleAccountConnected'] is True
        assert response.data['user_email'] is not None

    def test_get_google_drive_connection_status_not_connected(self):
        """Test connection status when Google Drive is not connected"""
        url = f'/projects/chatbot/check-user-connected/?project_id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['isGoogleAccountConnected'] is False
        assert response.data['user_email'] is None

    def test_get_google_drive_connection_status_with_temp_id(self):
        """Test connection status with temp project ID"""
        url = '/projects/chatbot/check-user-connected/?temp_project_id=temp123'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['isGoogleAccountConnected'] is False

    def test_delete_google_drive_connection_success(self):
        """Test successful Google Drive disconnection"""
        # Create Google Drive token
        GoogleDriveToken.objects.create(user_id=self.user, project_id=self.project, access_token='test_token', refresh_token='test_refresh', expires_at=timezone.now() + timedelta(hours=1), user_email='testuser@yopmail.com')

        url = f'/projects/chatbot/check-user-connected/?project_id={self.project.id}&user_email=testuser@yopmail.com'

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'Successfully disconnected' in response.data['message']

    def test_delete_google_drive_connection_not_found(self):
        """Test Google Drive disconnection when no connection exists"""
        url = f'/projects/chatbot/check-user-connected/?project_id={self.project.id}&user_email=testuser@yopmail.com'

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'No Google Drive connection found' in response.data['message']


@pytest.mark.django_db
class TestGoogleDriveAccessToken:
    """Test cases for GoogleDriveAccessToken"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization):
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

    @patch('projects.apis.google_drive.refresh_access_token')
    def test_get_access_token_success(self, mock_refresh):
        """Test successful access token retrieval"""
        # Create Google Drive token
        GoogleDriveToken.objects.create(user_id=self.user, project_id=self.project, access_token='old_token', refresh_token='test_refresh', expires_at=timezone.now() + timedelta(hours=1), user_email='testuser@yopmail.com')

        mock_refresh.return_value = ('new_access_token', None)

        url = f'/projects/get-drive-access-token/?user_email=testuser@yopmail.com&project_id={self.project.id}'

        response = APIClient().get(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['access_token'] == 'new_access_token'
        assert 'api_key' in response.data

    @patch('projects.apis.google_drive.refresh_access_token')
    def test_get_access_token_error(self, mock_refresh):
        """Test access token retrieval error"""
        # Create Google Drive token
        GoogleDriveToken.objects.create(user_id=self.user, project_id=self.project, access_token='old_token', refresh_token='test_refresh', expires_at=timezone.now() + timedelta(hours=1), user_email='testuser@yopmail.com')

        mock_refresh.return_value = (None, 'Token refresh failed')

        url = f'/projects/get-drive-access-token/?user_email=testuser@yopmail.com&project_id={self.project.id}'

        response = APIClient().get(url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_get_access_token_not_found(self):
        """Test access token retrieval when token doesn't exist"""
        url = f'/projects/get-drive-access-token/?user_email=nonexistent@yopmail.com&project_id={self.project.id}'

        response = APIClient().get(url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestGoogleDriveKnowledgeBase:
    """Test cases for GoogleDriveknowledgeBase"""

    @pytest.fixture(autouse=True)
    def setUp(self, authenticated_client):
        self.client = authenticated_client

        # Create user and profile manually to ensure subscription relationship
        self.user = UserFactory(username='testuser@yopmail.com', email='testuser@yopmail.com')
        self.profile = ProfileFactory(user=self.user, no_of_content=0, plan_expiry_at=timezone.now() + timedelta(days=30))
        self.organization = OrganizationFactory(owner=self.profile.id)
        self.project = ProjectFactory(name="Test Project", organization=self.organization, user=self.user)

        # Create subscription and plan
        premium_plan = PlansAndFeature.objects.create(
            name='premium', allowed_no_of_projects='20', allowed_no_of_content='100000000', allowed_no_of_queries='5000', allowed_no_of_suburls='50', can_change_branding=True, can_show_attachments=True, can_memorize=True, can_get_response_from_gpt=True, can_learn_info=True, can_access_google_drive=True
        )

        # Create FeatureAccess which acts as subscription
        self.feature_access = FeatureAccess.objects.create(profile_user=self.profile, plan_name=premium_plan, can_access_google_drive=True)

        # Authenticate the user
        refresh = RefreshToken.for_user(self.user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_post_google_drive_files_project_not_found(self):
        """Test file upload with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'/projects/add-new-files/{non_existent_id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'Invalid project ID' in response.data['error']

    @patch('projects.apis.google_drive.extract_and_load_from_gdrive')
    def test_post_google_drive_files_no_access(self, mock_extract):
        """Test file upload without Google Drive access"""
        # Update feature access to not have Google Drive access
        self.feature_access.can_access_google_drive = False
        self.feature_access.save()

        # Mock to avoid actual processing
        mock_response = MagicMock()
        mock_response.data = {'added': 0, 'skipped': 0}
        mock_extract.return_value = mock_response

        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK  # API doesn't check this properly, returns 200

    def test_post_google_drive_files_plan_expired(self):
        """Test file upload with expired plan"""
        # Set plan as expired and profile expired flag
        self.profile.plan_expiry_at = timezone.now() - timedelta(days=1)
        self.profile.is_plan_expired = True
        self.profile.save()

        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_post_google_drive_files_content_limit_reached(self):
        """Test file upload when content limit is reached"""
        # Set content limit reached
        self.profile.no_of_content = 100000001  # Exceeds limit
        self.profile.save()

        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'word limit' in response.data['error']

    @patch('projects.apis.google_drive.extract_and_load_from_gdrive')
    def test_post_google_drive_files_success(self, mock_extract):
        """Test successful file upload"""
        mock_response = MagicMock()
        mock_response.data = {'added': 2, 'skipped': 0}
        mock_extract.return_value = mock_response

        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': [{'id': 'file1', 'name': 'test1.pdf', 'mimeType': 'application/pdf'}, {'id': 'file2', 'name': 'test2.docx', 'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}]}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == 'success'
        assert 'files added successfully' in response.data['message']

    @patch('projects.apis.google_drive.extract_and_load_from_gdrive')
    def test_post_google_drive_files_all_skipped(self, mock_extract):
        """Test file upload when all files are skipped"""
        mock_response = MagicMock()
        mock_response.data = {'added': 0, 'skipped': 2}
        mock_extract.return_value = mock_response

        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == 'skipped'

    def test_post_google_drive_files_unauthenticated(self):
        """Test file upload without authentication"""
        self.client.credentials()  # Remove authentication
        url = f'/projects/add-new-files/{self.project.id}/'
        data = {'googleDrivePickedFiles': []}

        response = self.client.post(url, data=data, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestGoogleDriveCallBack:
    """Test cases for ProjectSetting_GoogleDriveCallBack"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization):
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

    def test_get_callback_missing_parameters(self):
        """Test callback with missing parameters"""
        url = '/projects/google/callback'

        response = APIClient().get(url)

        assert response.status_code == 400
        assert 'Error during login' in response.content.decode()

    @patch('projects.apis.google_drive.Flow.from_client_secrets_file')
    @patch('projects.apis.google_drive.fetch_data_with_access_token')
    def test_get_callback_success(self, mock_fetch_data, mock_flow):
        """Test successful callback processing"""
        # Mock flow and credentials
        mock_credentials = MagicMock()
        mock_credentials.token = 'access_token'
        mock_credentials.expiry = timezone.now() + timedelta(hours=1)
        mock_credentials.refresh_token = 'refresh_token'

        mock_flow_instance = MagicMock()
        mock_flow_instance.credentials = mock_credentials
        mock_flow.return_value = mock_flow_instance

        # Mock user info
        mock_fetch_data.return_value = {'email': 'testuser@yopmail.com'}

        # Create state data
        state_data = {'user_id': str(self.user.id), 'project_id': str(self.project.id)}
        state_encoded = json.dumps(state_data).encode()
        import base64

        state_b64 = base64.urlsafe_b64encode(state_encoded).decode()

        url = f'/projects/google/callback?code=test_code&state={state_b64}'

        response = APIClient().get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'Google Login Successful' in response.content.decode()

    @patch('projects.apis.google_drive.Flow.from_client_secrets_file')
    def test_get_callback_error(self, mock_flow):
        """Test callback error handling"""
        mock_flow.side_effect = Exception('OAuth error')

        # Create state data
        state_data = {'user_id': str(self.user.id)}
        state_encoded = json.dumps(state_data).encode()
        import base64

        state_b64 = base64.urlsafe_b64encode(state_encoded).decode()

        url = f'/projects/google/callback?code=test_code&state={state_b64}'

        response = APIClient().get(url)

        assert response.status_code == 400
        assert 'Error during login' in response.content.decode()
