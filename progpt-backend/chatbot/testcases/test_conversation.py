from unittest.mock import patch, MagicMock
from django.contrib.auth.models import User
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.urls import reverse
from projects.models import Project, ProjectMember
from chatbot.models import ChatConversation, ChatMessage
from accounts.models import Profile, Organization
import uuid
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken


class RenameConversationViewTestCase(APITestCase):
    """Test cases for RenameConversationView"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(name='Test Org', owner=self.profile.id)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now(), organization=self.organization)
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Old Name')
        self.client.force_authenticate(user=self.user)
        self.url = reverse('chatbot:rename-conversation', kwargs={'id': self.conversation.id})

    def test_rename_conversation_success(self):
        """Test successful renaming of a conversation"""
        data = {'new_name': 'New Name'}
        response = self.client.patch(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Conversation renamed successfully.')
        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.conversation_name, 'New Name')

    def test_rename_conversation_not_found(self):
        """Test renaming a non-existent conversation"""
        url = reverse('chatbot:rename-conversation', kwargs={'id': uuid.uuid4()})
        data = {'new_name': 'New Name'}
        response = self.client.patch(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_rename_conversation_invalid_data(self):
        """Test renaming with invalid data"""
        data = {'new_name': ''}
        response = self.client.patch(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class ExportAllConversationViewTestCase(APITestCase):
    """Test cases for ExportAllConversationView"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(name='Test Org', owner=self.profile.id)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now())
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Conversation')
        self.chat_message = ChatMessage.objects.create(conversation=self.conversation, user_message='Hello', bot_message='{"bot_message": "Hi there!"}')
        self.url = reverse('chatbot:export_all')

    @patch('chatbot.apis.conversation.log_event')
    def test_export_all_conversations_success(self, mock_log_event):
        """Test successful export of all conversations"""
        ProjectMember.objects.create(project=self.project, user=self.profile, invitation_accepted=True, email=self.user.email, role=ProjectMember.PROJECT_USER, organization=self.organization)
        response = self.client.get(self.url, {'id': str(self.project.id)}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('filename', response.data)
        self.assertIn('content', response.data)
        mock_log_event.assert_called_once()

    def test_export_all_conversations_unauthorized(self):
        """Test export all conversations without authorization"""
        response = self.client.get(self.url, {'id': str(self.project.id)}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_export_all_conversations_project_not_found(self):
        """Test export all conversations with non-existent project"""
        # Create a ProjectMember for the existing project to ensure user is authorized
        ProjectMember.objects.create(project=self.project, user=self.profile, invitation_accepted=True, email=self.user.email, role=ProjectMember.PROJECT_USER, organization=self.organization)
        # Test with a non-existent project ID
        response = self.client.get(self.url, {'id': str(uuid.uuid4())}, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ExportConversationViewTestCase(APITestCase):
    """Test cases for ExportConversationView"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(name='Test Org', owner=self.profile.id)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now(), organization=self.organization)
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Conversation')
        self.chat_message = ChatMessage.objects.create(conversation=self.conversation, user_message='Hello', bot_message='{"bot_message": "Hi there!"}')
        self.client.force_authenticate(user=self.user)
        self.url = reverse('chatbot:export_conversation')

    def test_export_conversation_success(self):
        """Test successful export of a conversation"""
        ProjectMember.objects.create(project=self.project, user=self.profile, invitation_accepted=True, email=self.user.email, role=ProjectMember.PROJECT_USER, organization=self.organization)
        response = self.client.get(self.url, {'chat_id': str(self.conversation.id), 'id': str(self.project.id)}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('filename', response.data)
        self.assertIn('content', response.data)

    def test_export_conversation_unauthorized(self):
        """Test export conversation without authorization"""
        response = self.client.get(self.url, {'chat_id': str(self.conversation.id), 'id': str(self.project.id)}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_export_conversation_not_found(self):
        """Test export conversation with non-existent conversation"""
        # First create project member to pass authorization check
        ProjectMember.objects.create(project=self.project, user=self.profile, invitation_accepted=True, email=self.user.email, role=ProjectMember.PROJECT_USER, organization=self.organization)
        response = self.client.get(self.url, {'chat_id': str(uuid.uuid4()), 'id': str(self.project.id)}, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class DeleteConversationViewTestCase(APITestCase):
    """Test cases for DeleteConversationView"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(name='Test Org', owner=self.profile.id)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now(), organization=self.organization)
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Conversation')
        self.client.force_authenticate(user=self.user)
        self.url = reverse('chatbot:delete_conversation', kwargs={'id': self.conversation.id})

    def test_delete_conversation_success(self):
        """Test successful deletion of a conversation"""
        ProjectMember.objects.create(project=self.project, user=self.profile, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=True, email=self.user.email, organization=self.organization)
        response = self.client.delete(self.url, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Conversation deleted successfully.')

    def test_delete_conversation_unauthorized(self):
        """Test delete conversation without authorization"""
        response = self.client.delete(self.url, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_conversation_not_found(self):
        """Test delete conversation with non-existent conversation"""
        url = reverse('chatbot:delete_conversation', kwargs={'id': uuid.uuid4()})
        response = self.client.delete(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
