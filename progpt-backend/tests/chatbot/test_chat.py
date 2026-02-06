from tests.shared.factories import PlansAndFeatureFactory, FeatureAccessFactory, DataSourceFactory, DataSource, UserFactory, OrganizationFactory, ProfileFactory
from django.urls import reverse
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from progpt_backend.enums import Platform, UserType
import uuid
from unittest.mock import patch, MagicMock
import json
from django.utils.timezone import now
import datetime


@pytest.mark.django_db
class TestChatScreenAPI:
    @pytest.fixture(autouse=True)
    def setup(self, user, profile, organization, project, chat_converation, project_setting, chat_message, project_member, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.project_member = project_member
        self.conversation = chat_converation
        self.chat_message = chat_message
        self.project_setting = project_setting

        refresh = RefreshToken.for_user(self.user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        access_token = str(refresh.access_token)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")

        self.plan_and_feature = PlansAndFeatureFactory(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='1000000000',
            allowed_no_of_queries='100',
            allowed_no_of_suburls='100',
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        self.plan = FeatureAccessFactory(plan_name=self.plan_and_feature, profile_user=self.profile)

        self.chat_url = reverse('chatbot:chat_scrren', kwargs={'conversation_id': self.conversation.id})

        msg = self.conversation.chatmessage_set.first()
        msg.bot_message = '{"text": "Hello there!"}'  # JSON string with expected structure
        msg.save()

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_authenticated_user_can_access_chat(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        response = self.client.get(self.chat_url)

        print(f"Response data 1 : {response.data}")

        assert response.status_code == 200
        assert 'chats' in response.data
        assert response.data['chats'][0]['bot_message']['text'] == 'Hello there!'

    def test_conversation_does_not_exist_returns_400(self):
        fake_id = uuid.uuid4()
        url = reverse('chatbot:chat_scrren', kwargs={'conversation_id': fake_id})

        response = self.client.get(url)

        assert response.status_code == 404

    def test_no_messages_returns_empty_list(self):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()
        self.conversation.chatmessage_set.all().delete()

        response = self.client.get(self.chat_url)

        print(f"Response data 2 : {response.data}")

        assert response.status_code == 200
        assert response.data['chats'] == []

    def test_missing_project_setting_returns_400(self):
        self.project_setting.delete()

        response = self.client.get(self.chat_url)

        assert response.status_code == 400

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_invalid_bot_message_json(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        msg = self.conversation.chatmessage_set.first()
        msg.bot_message = "{bad json"
        msg.save()

        response = self.client.get(self.chat_url)

        assert response.status_code in [200, 400]

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_upload_source_message_gets_file_url(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        data_source = DataSourceFactory(project=self.project, type=DataSource.Uploads, name="upload.pdf", data_url="uploads/upload.pdf")

        msg = self.conversation.chatmessage_set.first()
        msg.bot_message = json.dumps({'text': 'Here is a file', 'data_source_id': str(data_source.id), 'citation': 'upload.pdf'})
        msg.save()

        response = self.client.get(self.chat_url)

        print(f"Response data 3 : {response.data}")

        assert response.status_code == 200
        assert 'file_url' in response.data['chats'][0]['bot_message']

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_expired_user_plan_sets_flag(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        self.profile.is_plan_expired = True
        self.profile.save()

        response = self.client.get(self.chat_url)

        print(f"Response data 4 : {response.data}")

        assert response.data['is_expired'] is True

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_query_limit_reached_sets_flag(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        self.profile.is_query_limit_expired = True
        self.profile.save()

        response = self.client.get(self.chat_url)

        print(f"Response data 5 : {response.data}")

        assert response.data['query_reached'] is True

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_authenticated_other_user_sees_shared_chat(self, mock_presign):
        # Enable sharing for the conversation
        self.conversation.is_share_enabled = True
        self.conversation.save()

        other_user = UserFactory(username='other', email='other@example.com', password='pass')
        self.client.login(username='other', password='pass')

        response = self.client.get(self.chat_url)

        print(f"Response data 6 : {response.data}")

        assert response.status_code == 200
        assert response.data['is_anonymous'] == 'no'

    def test_unauthenticated_user_denied_when_sharing_disabled(self):
        self.conversation.is_share_enabled = False
        self.project_setting.is_sharing_enabled = False

        self.conversation.save()
        self.project_setting.save()

        self.client.logout()
        response = self.client.get(self.chat_url)

        print(f"Response data 7 : {response.data}")

        assert response.status_code == 403
        assert 'error' in response.data

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_unauthenticated_user_can_access_shared_chat(self, mock_presign):
        self.conversation.is_share_enabled = True
        self.project_setting.is_sharing_enabled = True
        self.conversation.save()
        self.project_setting.save()

        self.client.logout()
        response = self.client.get(self.chat_url)

        print(f"Response data 8 : {response.data}")

        assert response.status_code == 200
        assert response.data['is_anonymous'] == 'yes'


@pytest.mark.django_db
class TestChatResponseAPI:
    @pytest.fixture(autouse=True)
    def setup(self, user, profile, organization, project, project_setting, chat_converation, chat_message, project_member):
        self.client = APIClient()
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.project_member = project_member
        self.conversation = chat_converation
        self.chat_message = chat_message
        self.project_setting = project_setting

        # Auth token
        refresh = RefreshToken.for_user(self.user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        access_token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")

        # Plan + Access
        self.plan_and_feature = PlansAndFeatureFactory(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='1000000000',
            allowed_no_of_queries='100',
            allowed_no_of_suburls='100',
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        self.plan = FeatureAccessFactory(plan_name=self.plan_and_feature, profile_user=self.profile)

        # Fix message format
        msg = self.conversation.chatmessage_set.first()
        msg.bot_message = json.dumps({"text": "Hello there!"})
        msg.save()

        # Chat endpoint
        self.url = reverse('chatbot:chat-response')

    @patch('chatbot.apis.chat.ProjectMember.objects.filter')
    def test_unauthorized_access_to_private_project(self, mock_filter):
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()

        mock_filter.return_value.exists.return_value = False

        data = {
            'id': str(self.project.id),
            'user_message': 'What is this?',
        }

        response = self.client.post(self.url, data, format='json')
        assert response.status_code == 403
        assert 'error' in response.data

    @patch('chatbot.apis.chat.Profile.objects.get')
    def test_expired_free_plan(self, mock_profile_get):
        data_source = DataSourceFactory(project=self.project, type=DataSource.Uploads, name="upload.pdf", data_url="uploads/upload.pdf")

        self.profile.plan_expiry_at = now() - datetime.timedelta(days=1)
        self.profile.save()

        mock_profile = MagicMock()
        mock_profile.subscription.plan_name.name = 'free'
        mock_profile.plan_expiry_at = now() - datetime.timedelta(days=1)
        mock_profile.no_of_content = 0
        mock_profile.no_of_queries = 0
        mock_profile.is_plan_expired = False
        mock_profile_get.return_value = mock_profile

        data = {'id': str(self.project.id), 'user_message': 'test expired plan'}

        response = self.client.post(self.url, data, format='json')
        assert response.status_code == 403
        assert 'message' in response.data

    def test_invalid_project_id(self):
        payload = {"id": 9999, "user_message": "Test?"}  # non-existent project
        response = self.client.post(self.url, payload, format='json')
        assert response.status_code == 400

    @patch('chatbot.apis.chat.Profile.objects.get')
    def test_expired_plan(self, mock_profile_get):
        data_source = DataSourceFactory(project=self.project, type=DataSource.Uploads, name="upload.pdf", data_url="uploads/upload.pdf")

        self.profile.plan_expiry_at = now() - datetime.timedelta(days=1)
        self.profile.save()

        mock_profile = MagicMock()
        mock_profile.subscription.plan_name.name = 'free'
        mock_profile.plan_expiry_at = now() - datetime.timedelta(days=1)
        mock_profile.no_of_content = 0
        mock_profile.no_of_queries = 0
        mock_profile.is_plan_expired = False
        mock_profile_get.return_value = mock_profile

        payload = {"id": self.project.id, "user_message": "Test plan expired"}
        response = self.client.post(self.url, payload, format='json')
        assert response.status_code == 403

    def test_exceed_content_limit(self):
        self.profile.no_of_content = 1001  # exceed allowed
        self.profile.no_of_queries = 50
        self.profile.save()

        payload = {"id": self.project.id, "user_message": "Too many words "}
        response = self.client.post(self.url, payload, format='json')
        assert response.status_code == 400

    def test_non_member_access_denied_when_sharing_disabled(self):
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()

        outsider_user = UserFactory(username='outsider', email='outsider@example.com')
        outsider_org = OrganizationFactory()
        outsider_profile = ProfileFactory(user=outsider_user, created_organization=outsider_org)

        refresh = RefreshToken.for_user(outsider_user)
        token = str(refresh.access_token)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        payload = {"id": self.project.id, "user_message": "Hello outsider"}
        response = self.client.post(self.url, payload, format='json')
        assert response.status_code == 403
