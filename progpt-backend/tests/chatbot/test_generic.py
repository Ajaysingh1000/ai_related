import uuid
from unittest.mock import patch, MagicMock
from django.contrib.auth.models import User
from rest_framework import status
from django.urls import reverse
import pytest


@pytest.mark.django_db
class TestSaveExtraDataView:
    @pytest.fixture(autouse=True)
    def setup(self, user, project, authenticated_client):
        self.user = user
        self.client = authenticated_client
        self.project = project
        self.url = reverse("chatbot:save_extra_data")

    @patch('chatbot.apis.generic.add_new_data')
    @patch('chatbot.apis.generic.OpenAIEmbeddings')
    def test_save_extra_data_success(self, mock_embeddings, mock_add_data):
        mock_embeddings.return_value = MagicMock()
        mock_add_data.return_value = None
        data = {"jsonData": {"userMessage": "Hello", "previousUserMessage": "Hi", "project_id": str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'success'
        mock_add_data.assert_called_once()

    def test_save_extra_data_invalid_json(self):
        data = {"jsonData": "invalid string"}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert 'error' in response.data

    def test_save_extra_data_missing_project(self):
        data = {"jsonData": {"userMessage": "Hello", "previousUserMessage": "Hi", "project_id": str(uuid.uuid4())}}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'error' in response.data

    def test_save_extra_data_invalid_serializer(self):
        data = {"jsonData": {"userMessage": "", "project_id": str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    # @patch('chatbot.apis.generic.add_new_data')
    # def test_save_extra_data_without_previous_message(self, mock_add_data):
    #     mock_add_data.return_value = None
    #     data = {"jsonData": {"userMessage": "Hello", "project_id": str(self.project.id)}}
    #     response = self.client.post(self.url, data, format='json')
    #     assert response.status_code == status.HTTP_200_OK
    #     assert response.data['message'] == 'success'
    #     mock_add_data.assert_called_once()

    @patch('chatbot.apis.generic.add_new_data')
    def test_save_extra_data_exception_handling(self, mock_add_data):
        mock_add_data.side_effect = Exception("Test exception")
        data = {"jsonData": {"userMessage": "Hello", "project_id": str(self.project.id)}}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert 'error' in response.data


@pytest.mark.django_db
class TestLikeMessage:
    @pytest.fixture(autouse=True)
    def setup(self, user, project, project_setting, chat_message, chat_converation, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.project = project
        self.conversation = chat_converation
        self.chat_message = chat_message
        self.project_setting = project_setting
        self.url = reverse("chatbot:like-message", kwargs={"chat_id": self.chat_message.id})

    @patch("chatbot.apis.generic.add_liked_embedding")
    def test_like_message_success(self, mock_add_liked):
        mock_add_liked.return_value = None
        response = self.client.patch(self.url, {'is_liked': True}, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'Message Liked'
        self.chat_message.refresh_from_db()
        assert self.chat_message.is_liked is True
        mock_add_liked.assert_called_once()

    def test_like_message_not_found(self):
        url = reverse("chatbot:like-message", kwargs={"chat_id": uuid.uuid4()})
        response = self.client.patch(url, {'is_liked': True}, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_like_message_with_ref_header_sharing_disabled(self):
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()
        response = self.client.patch(self.url, {'is_liked': True}, format='json', HTTP_REF='some-ref')
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'error' in response.data

    def test_like_message_with_ref_header_project_setting_not_found(self):
        self.project_setting.delete()
        response = self.client.patch(self.url, {'is_liked': True}, format='json', HTTP_REF='some-ref')
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'error' in response.data

    @patch("chatbot.apis.generic.add_liked_embedding")
    def test_like_message_exception_handling(self, mock_add_liked):
        mock_add_liked.side_effect = Exception("Test exception")
        response = self.client.patch(self.url, {'is_liked': True}, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data


@pytest.mark.django_db
class TestSendEmbedLinkView:
    @pytest.fixture(autouse=True)
    def setup(self, user, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.url = reverse("chatbot:send-embed-link")

    @patch("chatbot.apis.generic.SendEmbedLink")
    def test_send_embed_link_success(self, mock_send_email):
        mock_send_email.return_value = None
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert response.data['message'] == 'Email sent successfully'
        mock_send_email.assert_called_once()

    def test_send_embed_link_invalid_email(self):
        data = {'email': 'invalid-email', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_send_embed_link_missing_fields(self):
        data = {'email': 'recipient@example.com'}  # Missing embed_link
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    @patch("chatbot.apis.generic.SendEmbedLink")
    def test_send_embed_link_domain_exception(self, mock_send_email):
        from chatbot.apis.generic import DomainException

        mock_send_email.side_effect = DomainException("Invalid domain")
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data.get('error') == 'Invalid email'
        assert response.data.get('error-detail') == 'Invalid domain'
        assert response.data.get('type') == 'DomainException'

    @patch("chatbot.apis.generic.SendEmbedLink")
    def test_send_embed_link_general_exception(self, mock_send_email):
        mock_send_email.side_effect = Exception("General error")
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    @patch("chatbot.apis.generic.SendEmbedLink")
    def test_send_embed_link_user_not_found(self, mock_send_email):
        mock_send_email.return_value = None
        data = {'email': 'nonexistent@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_200_OK

    @patch("chatbot.apis.generic.SendEmbedLink")
    def test_send_embed_link_with_user_name(self, mock_send_email):
        User.objects.create_user(username='recipient@example.com', email='recipient@example.com', password='test123')
        mock_send_email.return_value = None
        data = {'email': 'recipient@example.com', 'embed_link': 'https://example.com/embed'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_200_OK
        mock_send_email.assert_called_once()
