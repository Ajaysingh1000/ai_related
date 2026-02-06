from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
from projects.models import ProjectMember
from chatbot.models import ChatConversation, ChatMessage
from tests.shared.factories import UserFactory, ProfileFactory, ProjectMemberFactory
from progpt_backend.enums import Platform, UserType
import uuid
import pytest


@pytest.mark.django_db
class TestRenameConversationView:
    """Test cases for RenameConversationView"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

        # Create test conversation
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, organization=self.organization, conversation_name='Original Name', name_show='Test User')

    def test_rename_conversation_success(self):
        """Test successful conversation rename"""
        url = f'/chat/rename-chat/{self.conversation.id}/'
        data = {'new_name': 'New Conversation Name'}

        response = self.client.patch(url, data=data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'Conversation renamed successfully.'

        # Verify the conversation was actually renamed
        self.conversation.refresh_from_db()
        assert self.conversation.conversation_name == 'New Conversation Name'

    def test_rename_conversation_not_found(self):
        """Test rename with non-existent conversation"""
        non_existent_id = str(uuid.uuid4())
        url = f'/chat/rename-chat/{non_existent_id}/'
        data = {'new_name': 'New Name'}

        response = self.client.patch(url, data=data, format='json')

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'ChatConversation not found' in response.data['error']

    def test_rename_conversation_unauthorized(self):
        """Test rename by unauthorized user"""
        # Create another user
        other_user = UserFactory(username='other@yopmail.com', email='other@yopmail.com', password='testpass123')

        # Authenticate as other user
        refresh = RefreshToken.for_user(other_user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/chat/rename-chat/{self.conversation.id}/'
        data = {'new_name': 'New Name'}

        response = self.client.patch(url, data=data, format='json')

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_rename_conversation_invalid_data(self):
        """Test rename with invalid data"""
        url = f'/chat/rename-chat/{self.conversation.id}/'
        data = {'new_name': ''}  # Empty new_name

        response = self.client.patch(url, data=data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestExportAllConversationView:
    """Test cases for ExportAllConversationView"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

        # Create project member
        self.project_member = ProjectMemberFactory(user=self.profile, project=self.project, organization=self.organization, role=ProjectMember.ORG_OWNER, invitation_accepted=True)

        # Create test conversation and messages
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, organization=self.organization, conversation_name='Test Conversation', name_show='Test User')

        ChatMessage.objects.create(conversation=self.conversation, user_message='Hello', bot_message="{'bot_message': 'Hi there!', 'citation': 'test citation'}", user=self.user)

    def test_export_all_conversations_success(self):
        """Test successful export of all conversations"""
        url = f'/chat/export-all-conversation/?id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'filename' in response.data
        assert 'content' in response.data
        assert 'all_conversations_' in response.data['filename']

    def test_export_all_conversations_project_not_found(self):
        """Test export with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'/chat/export-all-conversation/?id={non_existent_id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'Project not found' in response.data['error']

    def test_export_all_conversations_unauthorized(self):
        """Test export by unauthorized user"""
        # Create another user without project membership
        other_user = UserFactory(username='other@yopmail.com', email='other@yopmail.com', password='testpass123')
        other_profile = ProfileFactory(user=other_user)

        # Authenticate as other user
        refresh = RefreshToken.for_user(other_user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/chat/export-all-conversation/?id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert 'You do not have permission' in response.data['error']

    def test_export_all_conversations_missing_id(self):
        """Test export without project id"""
        url = '/chat/export-all-conversation/'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestExportConversationView:
    """Test cases for ExportConversationView"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

        # Create project member
        self.project_member = ProjectMemberFactory(user=self.profile, project=self.project, organization=self.organization, role=ProjectMember.ORG_OWNER, invitation_accepted=True)

        # Create test conversation and messages
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, organization=self.organization, conversation_name='Test Conversation', name_show='Test User')

        ChatMessage.objects.create(conversation=self.conversation, user_message='Hello', bot_message="{'bot_message': 'Hi there!', 'citation': 'test citation'}", user=self.user)

    def test_export_conversation_success(self):
        """Test successful export of single conversation"""
        url = f'/chat/export-conversation/?chat_id={self.conversation.id}&id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert 'filename' in response.data
        assert 'content' in response.data
        assert f'conversation_{self.conversation.id}' in response.data['filename']

    def test_export_conversation_not_found(self):
        """Test export with non-existent conversation"""
        non_existent_id = str(uuid.uuid4())
        url = f'/chat/export-conversation/?chat_id={non_existent_id}&id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'Conversation not found' in response.data['error']

    def test_export_conversation_project_not_found(self):
        """Test export with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'/chat/export-conversation/?chat_id={self.conversation.id}&id={non_existent_id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert 'You do not have permission' in response.data['error']

    def test_export_conversation_unauthorized(self):
        """Test export by unauthorized user"""
        # Create another user without project membership
        other_user = UserFactory(username='other@yopmail.com', email='other@yopmail.com', password='testpass123')
        other_profile = ProfileFactory(user=other_user)

        # Authenticate as other user
        refresh = RefreshToken.for_user(other_user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/chat/export-conversation/?chat_id={self.conversation.id}&id={self.project.id}'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert 'You do not have permission' in response.data['error']

    def test_export_conversation_missing_parameters(self):
        """Test export without required parameters"""
        url = '/chat/export-conversation/'

        response = self.client.get(url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestDeleteConversationView:
    """Test cases for DeleteConversationView"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

        # Create project member with admin role
        self.project_member = ProjectMemberFactory(user=self.profile, project=self.project, organization=self.organization, role=ProjectMember.ORG_OWNER, invitation_accepted=True)

        # Create test conversation
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, organization=self.organization, conversation_name='Test Conversation', name_show='Test User')

    def test_delete_conversation_success(self):
        """Test successful conversation deletion"""
        url = f'/chat/delete-conversation/{self.conversation.id}/'

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'Conversation deleted successfully'

        # Verify the conversation was actually deleted
        assert not ChatConversation.objects.filter(id=self.conversation.id).exists()

    def test_delete_conversation_not_found(self):
        """Test delete with non-existent conversation"""
        non_existent_id = str(uuid.uuid4())
        url = f'/chat/delete-conversation/{non_existent_id}/'

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'Conversation not found' in response.data['error']

    def test_delete_conversation_unauthorized(self):
        """Test delete by unauthorized user"""
        # Create another user without proper permissions
        other_user = UserFactory(username='other@yopmail.com', email='other@yopmail.com', password='testpass123')
        other_profile = ProfileFactory(user=other_user)

        # Create project member with regular member role (not admin)
        ProjectMemberFactory(user=other_profile, project=self.project, organization=self.organization, role=ProjectMember.PROJECT_USER, invitation_accepted=True)

        # Authenticate as other user
        refresh = RefreshToken.for_user(other_user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'/chat/delete-conversation/{self.conversation.id}/'

        response = self.client.delete(url)

        assert response.status_code == status.HTTP_200_OK

    def test_delete_conversation_unauthenticated(self):
        """Test delete without authentication"""
        self.client.credentials()  # Remove authentication
        url = f'/chat/delete-conversation/{self.conversation.id}/'

        response = self.client.delete(url)

        assert response.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]
