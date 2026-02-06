import uuid
from unittest.mock import patch, MagicMock
from django.contrib.auth.models import User
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.urls import reverse
from django.utils import timezone
from chatbot.models import ChatConversation, ChatMessage
from projects.models import Project, ProjectSetting
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)


class SaveExtraDataViewTestCase(APITestCase):
    """Test cases for SaveExtraDataView"""

    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now())
        self.client.force_authenticate(user=self.user)
        self.url = reverse('chatbot:save_extra_data')

    @patch('chatbot.apis.generic.add_new_data')
    @patch('chatbot.apis.generic.OpenAIEmbeddings')
    def test_save_extra_data_success(self, mock_embeddings, mock_add_data):
        """Test successful saving of extra data"""
        mock_embeddings.return_value = MagicMock()
        mock_add_data.return_value = None
        data = {'jsonData': {'userMessage': 'Hello, how are you?', 'previousUserMessage': 'Hi there', 'project_id': str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'success')
        mock_add_data.assert_called_once()

    def test_save_extra_data_invalid_json(self):
        """Test handling of invalid JSON data"""
        data = {'jsonData': 'invalid json string'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn('error', response.data)

    def test_save_extra_data_missing_project(self):
        """Test handling of non-existent project"""
        data = {'jsonData': {'userMessage': 'Hello, how are you?', 'previousUserMessage': 'Hi there', 'project_id': str(uuid.uuid4())}}  # Non-existent project ID
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('error', response.data)

    def test_save_extra_data_invalid_serializer(self):
        """Test handling of invalid serializer data"""
        data = {'jsonData': {'userMessage': '', 'project_id': str(self.project.id)}}  # Empty message
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    @patch('chatbot.apis.generic.add_new_data')
    def test_save_extra_data_without_previous_message(self, mock_add_data):
        """Test saving data without previous user message"""
        mock_add_data.return_value = None
        data = {'jsonData': {'userMessage': 'Hello, how are you?', 'project_id': str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_add_data.assert_called_once()

    @patch('chatbot.apis.generic.add_new_data')
    def test_save_extra_data_exception_handling(self, mock_add_data):
        """Test exception handling in save extra data"""
        mock_add_data.side_effect = Exception("Test exception")
        data = {'jsonData': {'userMessage': 'Hello, how are you?', 'project_id': str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn('error', response.data)


class LikeMessageTestCase(APITestCase):
    """Test cases for LikeMessage view"""

    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now())
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Conversation')
        self.chat_message = ChatMessage.objects.create(conversation=self.conversation, user_message='Hello', bot_message='Hi there!', user=self.user)
        self.project_setting = ProjectSetting.objects.create(project=self.project, is_sharing_enabled=True)
        self.like_message_url = reverse('chatbot:like-message', kwargs={'chat_id': self.chat_message.id})

    @patch('chatbot.apis.generic.add_liked_embedding')
    def test_like_message_success(self, mock_add_liked):
        """Test successful liking of a message"""
        mock_add_liked.return_value = None
        response = self.client.patch(self.like_message_url, {'is_liked': True}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Message Liked')
        updated_message = ChatMessage.objects.get(id=self.chat_message.id)
        self.assertTrue(updated_message.is_liked)
        mock_add_liked.assert_called_once()

    def test_like_message_not_found(self):
        """Test liking a non-existent message"""
        non_existent_url = reverse('chatbot:like-message', kwargs={'chat_id': uuid.uuid4()})
        response = self.client.patch(non_existent_url, {'is_liked': True}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_like_message_with_ref_header_sharing_disabled(self):
        """Test liking message with ref header when sharing is disabled"""
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()
        response = self.client.patch(self.like_message_url, {'is_liked': True}, format='json', HTTP_REF='some-ref')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('error', response.data)

    def test_like_message_with_ref_header_project_setting_not_found(self):
        """Test liking message with ref header when project setting doesn't exist"""
        self.project_setting.delete()
        response = self.client.patch(self.like_message_url, {'is_liked': True}, format='json', HTTP_REF='some-ref')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('error', response.data)

    @patch('chatbot.apis.generic.add_liked_embedding')
    def test_like_message_exception_handling(self, mock_add_liked):
        """Test exception handling in like message"""
        mock_add_liked.side_effect = Exception("Test exception")
        response = self.client.patch(self.like_message_url, {'is_liked': True}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_like_message_with_dict_bot_message(self):
        """Test liking message with dictionary bot message"""
        self.chat_message.bot_message = {'response': 'Hi there!'}
        self.chat_message.save()
        response = self.client.patch(self.like_message_url, {'is_liked': True}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class SendEmbedLinkViewTestCase(APITestCase):
    """Test cases for SendEmbedLinkView"""

    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='test@example.com', email='test@example.com', password='testpass123', is_active=True)
        self.client.force_authenticate(user=self.user)
        self.url = reverse('chatbot:send-embed-link')

    @patch('chatbot.apis.generic.SendEmbedLink')
    def test_send_embed_link_success(self, mock_send_email):
        """Test successful sending of embed link email"""
        mock_send_email.return_value = None
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'Email sent successfully')
        mock_send_email.assert_called_once()

    def test_send_embed_link_invalid_email(self):
        """Test sending embed link with invalid email"""
        data = {'email': 'invalid-email', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_send_embed_link_missing_fields(self):
        """Test sending embed link with missing fields"""
        data = {
            'email': 'recipient@example.com'
            # Missing embed_link
        }
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    @patch('chatbot.apis.generic.SendEmbedLink')
    def test_send_embed_link_domain_exception(self, mock_send_email):
        """Test handling of DomainException"""
        from progpt_backend.emails import DomainException

        mock_send_email.side_effect = DomainException("Invalid domain")
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data.get('error'), 'Invalid email')
        self.assertEqual(response.data.get('error-detail'), 'Invalid domain')
        self.assertEqual(response.data.get('type'), 'DomainException')

    @patch('chatbot.apis.generic.SendEmbedLink')
    def test_send_embed_link_general_exception(self, mock_send_email):
        """Test handling of general exceptions"""
        mock_send_email.side_effect = Exception("General error")
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    @patch('chatbot.apis.generic.SendEmbedLink')
    def test_send_embed_link_user_not_found(self, mock_send_email):
        """Test sending embed link when recipient user doesn't exist"""
        mock_send_email.return_value = None
        data = {'email': 'nonexistent@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch('chatbot.apis.generic.SendEmbedLink')
    def test_send_embed_link_with_user_name(self, mock_send_email):
        """Test sending embed link with existing user"""
        mock_send_email.return_value = None
        # Create recipient user
        User.objects.create_user(username='recipient@example.com', email='recipient@example.com', password='testpass123')
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_send_email.assert_called_once()
