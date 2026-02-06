from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from unittest.mock import patch, MagicMock
from django.urls import reverse
from chatbot.models import ChatConversation
import json


class ExternalConversationApiTest(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.conversation_id = "123e4567-e89b-12d3-a456-426614174000"
        self.url = reverse('chatbot:external-conversation', kwargs={'conversation_id': self.conversation_id})
        self.valid_payload = {"status": "completed", "channel": "chat_box"}
        self.invalid_payload = {
            "status": "UNKNOWN",
        }

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_patch_valid_data(self, mock_serializer_class, mock_get):
        mock_conversation = MagicMock(spec=ChatConversation)
        mock_conversation.status = ChatConversation.Status.LIVE
        mock_get.return_value = mock_conversation

        mock_serializer = MagicMock()
        mock_serializer.is_valid.return_value = True
        mock_serializer.validated_data = self.valid_payload
        mock_serializer_class.return_value = mock_serializer

        response = self.client.patch(self.url, data=json.dumps(self.valid_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_patch_invalid_data(self, mock_serializer_class, mock_get):
        mock_serializer = MagicMock()
        mock_serializer.is_valid.return_value = False
        mock_serializer.errors = {"status": ["Invalid value."]}
        mock_serializer_class.return_value = mock_serializer

        response = self.client.patch(self.url, data=json.dumps(self.invalid_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('status', response.data)

    def test_patch_invalid_json(self):
        response = self.client.patch(self.url, data='{"status": "completed"', content_type='application/json')  # Invalid JSON
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_post_uses_patch_logic(self, mock_serializer_class, mock_get):
        # Simulate same behavior as PATCH
        mock_conversation = MagicMock(spec=ChatConversation)
        mock_conversation.status = ChatConversation.Status.LIVE
        mock_get.return_value = mock_conversation

        mock_serializer = MagicMock()
        mock_serializer.is_valid.return_value = True
        mock_serializer.validated_data = self.valid_payload
        mock_serializer_class.return_value = mock_serializer

        response = self.client.post(self.url, data=json.dumps(self.valid_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_patch_missing_channel_field(self, mock_serializer_class, mock_get):
        """
        Test PATCH with missing required field `channel`
        """
        mock_serializer = MagicMock()
        mock_serializer.is_valid.return_value = False
        mock_serializer.errors = {"channel": ["This field is required."]}
        mock_serializer_class.return_value = mock_serializer

        payload = {"status": "COMPLETED"}  # missing channel
        response = self.client.patch(self.url, data=json.dumps(payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('channel', response.data)

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_internal_exception_handling(self, mock_serializer_class, mock_get):
        """
        Simulate an unexpected exception and ensure 400 with error message
        """
        mock_get.side_effect = Exception("Database error")

        response = self.client.patch(self.url, data=json.dumps(self.valid_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
        self.assertEqual(response.data['error'], 'Database error')

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    @patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer')
    def test_patch_with_additional_unexpected_fields(self, mock_serializer_class, mock_get):
        """
        Test PATCH where payload contains additional unused fields
        """
        extra_payload = {"status": "completed", "channel": "chat_box", "extra_field": "should_be_ignored"}

        mock_conversation = MagicMock()
        mock_conversation.status = 'live'
        mock_get.return_value = mock_conversation

        mock_serializer = MagicMock()
        mock_serializer.is_valid.return_value = True
        mock_serializer.validated_data = self.valid_payload  # Only valid fields used
        mock_serializer_class.return_value = mock_serializer

        response = self.client.patch(self.url, data=json.dumps(extra_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['message'], 'update submitted successfully')

    @patch('chatbot.apis.chat.ChatConversation.objects.get')
    def test_conversation_not_found(self, mock_get):
        mock_get.side_effect = ChatConversation.DoesNotExist

        response = self.client.patch(self.url, data=json.dumps(self.valid_payload), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('error', response.data)

    def test_options_request(self):
        response = self.client.options(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Access-Control-Allow-Origin'], '*')
        self.assertEqual(response['Access-Control-Allow-Methods'], 'PATCH, OPTIONS')

    def test_options_response_headers(self):
        """
        Test that OPTIONS request returns proper CORS headers
        """
        response = self.client.options(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
        self.assertIn("PATCH", response["Access-Control-Allow-Methods"])
        self.assertIn("Authorization", response["Access-Control-Allow-Headers"])
