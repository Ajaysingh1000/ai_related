from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from django.contrib.auth.models import User
from django.urls import reverse
from unittest.mock import patch, MagicMock
import uuid
import json
import datetime
from django.utils.timezone import now
from progpt_backend.utils import get_response_messages


from chatbot.models import Project, ChatConversation, ChatMessage
from projects.models import ProjectSetting, ProjectMember, DataSource
from accounts.models import Profile, Organization, FeatureAccess, PlansAndFeature


class TestChatScreenAPI(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = APIClient()

        # Create a user and organization
        cls.user = User.objects.create_user(username='testuser', email='test@example.com', password='password123')
        cls.org = Organization.objects.create(name="Test Org")

        # Create a user profile
        cls.profile = Profile.objects.create(
            user=cls.user,
            created_organization=cls.org,
            is_plan_expired=False,
            is_query_limit_expired=False,
        )

        cls.plan_and_feature = PlansAndFeature.objects.create(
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

        cls.plan = FeatureAccess.objects.create(plan_name=cls.plan_and_feature, profile_user=cls.profile)

        # Create a project
        cls.project = Project.objects.create(user=cls.user, name='Test Project', organization=cls.org, created_at=datetime.datetime.now())

        # Link project setting
        cls.project_setting = ProjectSetting.objects.create(
            project=cls.project,
            is_sharing_enabled=True,
            custom_prompt='Custom prompt here',
            logo_image_url='/media/logo.png',
            background_image_url='/media/bg.png',
            theme_color='#ffffff',
            is_progpt_branding_enabled=True,
            citation_view_type='always-show',
        )

        # Add project member
        ProjectMember.objects.create(project=cls.project, user=cls.profile, organization=cls.org, email=cls.user.email, role=ProjectMember.PROJECT_USER, invitation_accepted=True)

        # Create chat conversation
        cls.chat_conversation = ChatConversation.objects.create(project=cls.project, user=cls.user, is_share_enabled=True, conversation_name="Test Conversation", name_show="testuser")

        # Create a message
        cls.chat_message = ChatMessage.objects.create(conversation=cls.chat_conversation, user=cls.user, user_message="Hi", bot_message=json.dumps({'text': 'Hello there!'}))

        cls.chat_url = reverse('chatbot:chat_scrren', kwargs={'conversation_id': cls.chat_conversation.id})

    def login(self):
        self.client.login(username='testuser', password='password123')

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_authenticated_user_can_access_chat(self, mock_presign):
        self.login()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('chats', response.data)
        self.assertEqual(response.data['chats'][0]['bot_message']['text'], 'Hello there!')

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_unauthenticated_user_can_access_shared_chat(self, mock_presign):
        self.client.logout()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['is_anonymous'], 'yes')

    def test_unauthenticated_user_denied_when_sharing_disabled(self):
        self.chat_conversation.is_share_enabled = False
        self.project_setting.is_sharing_enabled = True
        self.chat_conversation.save()
        self.project_setting.save()

        self.client.logout()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 400)
        self.assertIn('message', response.data)

    def test_conversation_does_not_exist_returns_400(self):
        fake_id = uuid.uuid4()
        url = reverse('chatbot:chat_scrren', kwargs={'conversation_id': fake_id})
        self.login()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 400)

    def test_no_messages_returns_empty_list(self):
        ChatMessage.objects.all().delete()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['chats'], [])

    def test_missing_project_setting_returns_400(self):
        self.project_setting.delete()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 400)

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_invalid_bot_message_json(self, mock_presign):
        msg = ChatMessage.objects.first()
        msg.bot_message = "{bad json"
        msg.save()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertIn(response.status_code, [200, 400])

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_upload_source_message_gets_file_url(self, mock_presign):
        data_source = DataSource.objects.create(project=self.project, type=DataSource.Uploads, name="upload.pdf", data_url="uploads/upload.pdf")
        msg = ChatMessage.objects.first()
        msg.bot_message = json.dumps({'text': 'Here is a file', 'data_source_id': str(data_source.id), 'citation': 'upload.pdf'})
        msg.save()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('file_url', response.data['chats'][0]['bot_message'])

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_expired_user_plan_sets_flag(self, mock_presign):
        self.profile.is_plan_expired = True
        self.profile.save()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertTrue(response.data['is_expired'])

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_query_limit_reached_sets_flag(self, mock_presign):
        self.profile.is_query_limit_expired = True
        self.profile.save()
        self.login()
        response = self.client.get(self.chat_url)
        self.assertTrue(response.data['query_reached'])

    @patch('chatbot.apis.chat.s3_instance.presigned_url', return_value='http://presigned.url/file')
    def test_authenticated_other_user_sees_shared_chat(self, mock_presign):
        other_user = User.objects.create_user(username='other', email='other@example.com', password='pass')
        self.client.login(username='other', password='pass')
        response = self.client.get(self.chat_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['is_anonymous'], 'yes')


MESSAGES = get_response_messages()


class GetChatResponseTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client = APIClient()

        cls.user = User.objects.create_user(username='testuser', email='test@example.com', password='password123')
        cls.org = Organization.objects.create(name="Test Org")

        cls.profile = Profile.objects.create(user=cls.user, created_organization=cls.org, is_plan_expired=False, is_query_limit_expired=False, plan_expiry_at=now() + datetime.timedelta(days=30), no_of_content=0, no_of_queries=0, no_of_conversations=0)

        cls.plan_and_feature = PlansAndFeature.objects.create(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='10000',
            allowed_no_of_queries='100',
            allowed_no_of_suburls='100',
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
        )

        cls.plan = FeatureAccess.objects.create(plan_name=cls.plan_and_feature, profile_user=cls.profile)

        cls.project = Project.objects.create(user=cls.user, name='Test Project', organization=cls.org, created_at=now())

        cls.project_setting = ProjectSetting.objects.create(
            project=cls.project,
            is_sharing_enabled=True,
            custom_prompt='Custom prompt here',
            logo_image_url='/media/logo.png',
            background_image_url='/media/bg.png',
            theme_color='#ffffff',
            is_progpt_branding_enabled=True,
            citation_view_type='always-show',
        )

        ProjectMember.objects.create(project=cls.project, user=cls.profile, organization=cls.org, email=cls.user.email, role=ProjectMember.PROJECT_USER, invitation_accepted=True)

        cls.chat_conversation = ChatConversation.objects.create(project=cls.project, user=cls.user, is_share_enabled=True, conversation_name="Test Conversation", name_show="testuser")

        cls.chat_message = ChatMessage.objects.create(conversation=cls.chat_conversation, user=cls.user, user_message="Hi", bot_message=json.dumps({'text': 'Hello there!'}))

        cls.url = reverse('chatbot:chat-response')

    def setUp(self):
        self.client.force_authenticate(user=self.user)

    @patch('chatbot.apis.chat.ProjectMember.objects.filter')
    def test_unauthorized_access_to_private_project(self, mock_filter):
        """Test unauthorized access to a non-shared project"""
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()

        mock_filter.return_value.exists.return_value = False

        data = {
            'id': str(self.project.id),
            'user_message': 'What is this?',
        }

        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('error', response.data)

    @patch('chatbot.apis.chat.Profile.objects.get')
    def test_expired_free_plan(self, mock_profile_get):
        """Test chat endpoint blocks expired free plan"""
        self.profile.plan_expiry_at = now() - datetime.timedelta(days=1)
        self.profile.subscription.plan_name.name = 'free'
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
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('message', response.data)

    def authenticate(self):
        self.client.force_authenticate(user=self.user)

    def test_invalid_project_id(self):
        self.authenticate()
        payload = {"id": 9999, "user_message": "Test?"}  # non-existent project
        response = self.client.post(reverse('chatbot:chat-response'), payload, format='json')
        self.assertEqual(response.status_code, 400)

    @patch('chatbot.apis.chat.Profile.objects.get')
    def test_expired_plan(self, mock_profile_get):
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
        response = self.client.post(reverse('chatbot:chat-response'), payload, format='json')
        self.assertEqual(response.status_code, 403)

    def test_exceed_content_limit(self):
        self.authenticate()
        self.profile.no_of_content = '1001'  # exceed allowed
        self.profile.no_of_queries = '50'
        self.profile.save()

        payload = {"id": self.project.id, "user_message": "Too many words "}
        response = self.client.post(reverse('chatbot:chat-response'), payload, format='json')
        self.assertEqual(response.status_code, 400)

    def test_non_member_access_denied_when_sharing_disabled(self):
        self.project_setting.is_sharing_enabled = False
        self.project_setting.save()
        diff_user = User.objects.create_user(username='outsider', email='outsider@example.com', password='test123')
        diff_org = Organization.objects.create(name="diff Org")
        diff_profile = Profile.objects.create(user=diff_user, created_organization=diff_org, is_plan_expired=False, is_query_limit_expired=False, plan_expiry_at=now() + datetime.timedelta(days=30), no_of_content=0, no_of_queries=0, no_of_conversations=0)
        self.client.force_authenticate(user=diff_profile)

        payload = {"id": self.project.id, "user_message": "Hello outsider"}
        response = self.client.post(reverse('chatbot:chat-response'), payload, format='json')
        self.assertEqual(response.status_code, 403)
