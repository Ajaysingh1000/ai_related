import pytest
import json
from rest_framework import status
from django.urls import reverse
from unittest.mock import patch, MagicMock
from chatbot.models import ChatConversation


# Fixture for setup (acting as 'setUp' method)
@pytest.fixture(autouse=True)
def setup(client):
    """This fixture will run before each test automatically"""
    # Initialize the conversation ID and URL here (as part of 'setup')
    conversation_id = "123e4567-e89b-12d3-a456-426614174000"
    url = reverse('chatbot:external-conversation', kwargs={'conversation_id': conversation_id})

    # Define valid and invalid payloads for reuse
    valid_payload = {"status": "completed", "channel": "chat_box"}
    invalid_payload = {"status": "UNKNOWN"}
    invalid_status_payload = {"status": "not_started"}
    missing_status_payload = {"channel": "chat_box"}

    # Mock Conversation and Serializer classes using unittest.mock
    mock_conversation = MagicMock(spec=ChatConversation)
    mock_serializer = MagicMock()

    # Setup mock return values and behaviors
    mock_conversation.status = ChatConversation.Status.LIVE
    mock_serializer.is_valid.return_value = True
    mock_serializer.validated_data = valid_payload

    # Patch the necessary methods
    with patch('chatbot.apis.chat.ChatConversation.objects.get', return_value=mock_conversation) as mock_get, patch('chatbot.serializers.ExternalConversationStatusUpdateSerializer', return_value=mock_serializer) as mock_serializer_class:

        # Provide these values as the "setup" for each test (using a dictionary)
        yield {
            'url': url,
            'valid_payload': valid_payload,
            'invalid_payload': invalid_payload,
            'invalid_status_payload': invalid_status_payload,
            'missing_status_payload': missing_status_payload,
            'mock_get': mock_get,
            'mock_serializer_class': mock_serializer_class,
            'mock_conversation': mock_conversation,
            'mock_serializer': mock_serializer,
        }


# Test cases
@pytest.mark.django_db
def test_patch_valid_data(client, setup):
    """Test valid patch request"""
    response = client.patch(setup['url'], data=json.dumps(setup['valid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_200_OK
    assert 'message' in response.data


@pytest.mark.django_db
def test_patch_invalid_data(client, setup):
    """Test invalid status value in patch request"""
    response = client.patch(setup['url'], data=json.dumps(setup['invalid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert 'status' in response.data


@pytest.mark.django_db
def test_patch_invalid_status(client, setup):
    """Test patch request with unsupported status value"""
    response = client.patch(setup['url'], data=json.dumps(setup['invalid_status_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert 'status' in response.data


@pytest.mark.django_db
def test_patch_missing_status(client, setup):
    """Test patch request with missing required status field"""
    response = client.patch(setup['url'], data=json.dumps(setup['missing_status_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert 'status' in response.data


@pytest.mark.django_db
def test_patch_invalid_json(client, setup):
    """Test patch request with invalid JSON format"""
    response = client.patch(setup['url'], data='{"status": "completed"', content_type='application/json')  # Invalid JSON (missing closing brace)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_patch_unauthorized(client, setup):
    """Test unauthorized patch request"""
    # Since the API doesn't enforce authentication, it returns 200
    response = client.patch(setup['url'], data=json.dumps(setup['valid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_post_uses_patch_logic(client, setup):
    """Test POST request using same logic as PATCH"""
    response = client.post(setup['url'], data=json.dumps(setup['valid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_200_OK
    assert 'message' in response.data


@pytest.mark.django_db
def test_patch_invalid_conversation(client, setup):
    """Test patch request with invalid conversation ID (conversation not found)"""
    # Simulate conversation not found by patching `get` method to raise a `DoesNotExist` error
    with patch('chatbot.apis.chat.ChatConversation.objects.get', side_effect=ChatConversation.DoesNotExist):
        response = client.patch(setup['url'], data=json.dumps(setup['valid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert 'error' in response.data


@pytest.mark.django_db
def test_patch_wrong_channel(client, setup):
    """Test patch request with wrong channel value"""
    wrong_channel_payload = {"status": "completed", "channel": "unknown_channel"}
    response = client.patch(setup['url'], data=json.dumps(wrong_channel_payload), content_type='application/json')
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert 'channel' in response.data


@pytest.mark.django_db
def test_patch_inactive_conversation(client, setup):
    """Test patch request for an inactive conversation"""
    # Mock conversation status to simulate a completed conversation (not live)
    setup['mock_conversation'].status = ChatConversation.Status.COMPLETED
    response = client.patch(setup['url'], data=json.dumps(setup['valid_payload']), content_type='application/json')
    assert response.status_code == status.HTTP_200_OK
    assert 'message' in response.data
