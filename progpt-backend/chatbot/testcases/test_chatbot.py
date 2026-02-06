from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from django.urls import reverse
from django.contrib.auth.models import User
from rest_framework_simplejwt.tokens import RefreshToken
from accounts.models import Profile, Organization, PlansAndFeature, FeatureAccess
from projects.models import Project, ProjectMember, ProjectSetting, DataSource
from chatbot.models import ChatConversation, ChatMessage, LeadUser, ProjectLead
from datetime import datetime, timedelta
from django.utils import timezone
from unittest.mock import patch, MagicMock
import json
import uuid


class EmbedChatbotViewTestCase(APITestCase):
    """Test cases for EmbedChatbotView"""

    def setUp(self):
        self.client = APIClient()
        self.chatbot_url = '/chat/embed-chatbot/'

        # Create test user and organization
        self.user = User.objects.create_user(username='testuser@yopmail.com', email='testuser@yopmail.com', password='testpass123')
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(owner=self.profile.id, name="Test Organization")

        # Create test project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.user, created_at=timezone.now())

        # Create project settings
        self.project_setting = ProjectSetting.objects.create(
            project=self.project, chatbot_dimension_data={'width': [500, 'px'], 'height': [400, 'px']}, theme_color='#007bff', custom_prompt='Test prompt', is_collecting_leads=True, is_citation_show_enabled=True, is_progpt_branding_enabled=True, embedded_website=[], embed_app_name=[]
        )

        # Authenticate user
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_get_embed_chatbot_success(self):
        """Test successful retrieval of embed chatbot configuration"""
        url = f'{self.chatbot_url}{self.project.id}/'
        response = self.client.get(url, content_type='application/json')

        data = response.json()
        self.assertEqual(response.status_code, 200)

        self.assertEqual(data['project_title'], 'Test Project')
        self.assertEqual(data['project_id'], str(self.project.id))
        self.assertEqual(data['brand_color'], '#007bff')
        self.assertTrue(data['is_collecting_leads'])
        self.assertTrue(data['citation_view'])
        self.assertTrue(data['branding'])

    def test_get_embed_chatbot_project_not_found(self):
        """Test retrieval with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'{self.chatbot_url}{non_existent_id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)
        self.assertIn('Project not found', response.json()['error'])

    def test_get_embed_chatbot_unauthenticated(self):
        """Test retrieval without authentication"""
        self.client.credentials()  # Remove authentication
        url = f'{self.chatbot_url}{self.project.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 401)

    def test_post_embed_chatbot_add_websites_success(self):
        """Test successful addition of embedded websites"""
        data = {'id': str(self.project.id), 'action': 'add', 'embedded_website': [{'url': 'https://example.com', 'width': 600, 'height': 500, 'web_position_x': 10, 'web_position_y': 20, 'is_sub_domain_enabled': False}]}

        response = self.client.post(self.chatbot_url, data=data, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertIn('website(s) added successfully', response.json()['message'])

    def test_post_embed_chatbot_update_websites_success(self):
        """Test successful update of embedded websites"""
        data = {'id': str(self.project.id), 'action': 'update', 'embedded_website': [{'url': 'https://updated.com', 'width': 700, 'height': 600, 'web_position_x': 15, 'web_position_y': 25, 'is_sub_domain_enabled': True}]}

        response = self.client.post(self.chatbot_url, data=data, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertIn('updated successfully', response.json()['message'])

    def test_post_embed_chatbot_add_mobile_apps_success(self):
        """Test successful addition of mobile apps"""
        data = {'id': str(self.project.id), 'action': 'add', 'mobile_apps': [{'app_name': 'TestApp', 'width': 400, 'height': 600, 'mobile_position_x': 0, 'mobile_position_y': 0}]}

        response = self.client.post(self.chatbot_url, data=data, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertIn('mobile app(s) added successfully', response.json()['message'])

    def test_post_embed_chatbot_invalid_action(self):
        """Test with invalid action"""
        data = {'id': str(self.project.id), 'action': 'invalid_action', 'embedded_website': []}

        response = self.client.post(self.chatbot_url, data=data, format='json')
        self.assertEqual(response.status_code, 400)

    def test_delete_embed_chatbot_websites_success(self):
        """Test successful deletion of embedded websites"""
        # First add a website
        self.project_setting.embedded_website = [{'url': 'https://example.com', 'width': 500, 'height': 400, 'web_position_x': 0, 'web_position_y': 0}]
        self.project_setting.save()

        url = f'{self.chatbot_url}?project_id={self.project.id}&urls=https://example.com'
        response = self.client.delete(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

    def test_delete_embed_chatbot_missing_project_id(self):
        """Test deletion without project_id"""
        response = self.client.delete(self.chatbot_url)

        self.assertEqual(response.status_code, 400)
        self.assertIn('project_id is required', response.json()['error'])


class ConversationListViewTestCase(APITestCase):
    """Test cases for ConversationListView"""

    def setUp(self):
        self.client = APIClient()
        self.conversation_url = '/chat/conversation-list/'

        # Create test user and organization
        self.user = User.objects.create_user(username='testuser@yopmail.com', email='testuser@yopmail.com', password='testpass123', first_name='Test')
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(owner=self.profile.id, name="Test Organization")

        # Create test project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.user, created_at=timezone.now())

        # Create project member
        self.project_member = ProjectMember.objects.create(user=self.profile, project=self.project, organization=self.organization, role=ProjectMember.ORG_OWNER, invitation_accepted=True)

        # Create test conversations
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Conversation', name_show='Anonymous', is_external=False)

        # Authenticate user
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_get_conversation_list_success(self):
        """Test successful retrieval of conversation list"""
        url = f'{self.conversation_url}{self.project.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data['project_id'], str(self.project.id))
        self.assertIn('conversations', data)
        self.assertIn('name_get', data)
        self.assertIn('firstName', data)

    def test_get_conversation_list_project_not_found(self):
        """Test retrieval with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'{self.conversation_url}{non_existent_id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)
        self.assertIn('Project not found', response.json()['error'])

    def test_get_conversation_list_access_denied(self):
        """Test retrieval without project membership"""
        # Create another user without project membership
        other_user = User.objects.create_user(username='other@yopmail.com', email='other@yopmail.com', password='testpass123')
        other_profile = Profile.objects.create(user=other_user)

        # Authenticate as other user
        refresh = RefreshToken.for_user(other_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        url = f'{self.conversation_url}{self.project.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 403)

    def test_get_conversation_list_filtered_by_user_type(self):
        """Test conversation list filtered by user type"""
        url = f'{self.conversation_url}{self.project.id}/?selected_value=Anonymous'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('conversations', data)


class EmbedChatResponseTestCase(APITestCase):
    """Test cases for EmbedChatResponse"""

    def setUp(self):
        self.client = APIClient()
        self.chat_response_url = '/chat/embed-response/'

        # Create test user and organization
        self.user = User.objects.create_user(username='testuser@yopmail.com', email='testuser@yopmail.com', password='testpass123')
        self.profile = Profile.objects.create(user=self.user, no_of_queries=0, no_of_content=0, plan_expiry_at=timezone.now() + timedelta(days=30))

        # Create subscription and plan
        premium_plan = PlansAndFeature.objects.get(id=3)
        self.feature_access = FeatureAccess.objects.create(profile_user=self.profile, plan_name=premium_plan)

        self.organization = Organization.objects.create(owner=self.profile.id, name="Test Organization")

        # Create test project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.user, created_at=timezone.now())

        # Create project settings
        self.project_setting = ProjectSetting.objects.create(project=self.project, is_embedded_enabled=True, mobile_bot_enabled=True, is_collecting_leads=False, content_count=0)

    def test_get_embed_chat_response_success(self):
        """Test successful retrieval of chat messages"""
        # Create test conversation and message
        conversation = ChatConversation.objects.create(user=self.user, project=self.project, conversation_name='Test Chat')

        ChatMessage.objects.create(conversation=conversation, user_message='Hello', bot_message="{'bot_message': 'Hi there!', 'citation': 'test'}", user=self.user)

        url = f'{self.chat_response_url}?conversation_id={conversation.id}'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('chats', data)

    def test_get_embed_chat_response_missing_conversation_id(self):
        """Test retrieval without conversation_id"""
        response = self.client.get(self.chat_response_url)

        self.assertEqual(response.status_code, 400)
        self.assertIn('conversation_id is required', response.json()['error'])

    @patch('progpt_backend.common_langcain_qa.handle_query')
    def test_post_embed_chat_response_success(self, mock_handle_query):
        """Test successful chat response generation"""
        mock_handle_query.return_value = {'bot_message': 'Hello! How can I help you?', 'citation': 'test citation'}

        data = {'id': str(self.project.id), 'user_message': 'Hello'}

        response = self.client.post(self.chat_response_url, data=data, format='json')

        self.assertEqual(response.status_code, 200)
        response_data = response.json()
        self.assertIn('bot_message', response_data)
        self.assertIn('conversation_id', response_data)
        self.assertIn('unique_id', response_data)

    def test_post_embed_chat_response_project_not_found(self):
        """Test chat response with non-existent project"""
        data = {'id': str(uuid.uuid4()), 'user_message': 'Hello'}

        response = self.client.post(self.chat_response_url, data=data, format='json')

        self.assertEqual(response.status_code, 404)
        self.assertIn('Project not found', response.json()['message'])

    def test_post_embed_chat_response_embed_disabled(self):
        """Test chat response when embed is disabled"""
        self.project_setting.is_embedded_enabled = False
        self.project_setting.save()
        data = {'id': str(self.project.id), 'user_message': 'Hello'}

        response = self.client.post(self.chat_response_url, data=data, format='json')

        self.assertEqual(response.status_code, 404)
        self.assertIn('Embed bot is not enabled', response.json()['message'])

    def test_post_embed_chat_response_with_lead(self):
        """Test chat response with lead collection enabled"""
        self.project_setting.is_collecting_leads = True
        self.project_setting.save()

        # Create test lead
        lead_user = LeadUser.objects.create(email='lead@example.com', phone_number='+1234567890', name='Test Lead')

        project_lead = ProjectLead.objects.create(lead=lead_user, project=self.project)

        data = {'id': str(self.project.id), 'user_message': 'Hello', 'lead_id': lead_user.id}

        with patch('progpt_backend.common_langcain_qa.handle_query') as mock_handle_query:
            mock_handle_query.return_value = {'bot_message': 'Hello! How can I help you?', 'citation': 'test citation'}

            response = self.client.post(self.chat_response_url, data=data, format='json')

        self.assertEqual(response.status_code, 200)


class EmbedLeadsTestCase(APITestCase):
    """Test cases for EmbedLeads"""

    def setUp(self):
        self.client = APIClient()
        self.embed_url = '/chat/embed-leads/'
        from chatbot.apis.chatbot import EmbedLeads

        self.embed_leads = EmbedLeads()
        # Create test user and organization
        self.user = User.objects.create_user(username='testuser@yopmail.com', email='testuser@yopmail.com', password='testpass123')
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(owner=self.profile.id, name="Test Organization")

        # Create test project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.user, created_at=timezone.now())

        # Create project settings with lead collection enabled
        self.project_setting = ProjectSetting.objects.create(project=self.project, is_collecting_leads=True)

        # Create test leads
        self.lead_user = LeadUser.objects.create(email='lead@example.com', phone_number='+1234567890', name='Test Lead', type='Hot', score=8.5)

        self.project_lead = ProjectLead.objects.create(lead=self.lead_user, project=self.project)

    def test_get_embed_leads_success(self):
        """Test successful retrieval of leads"""
        url = f'{self.embed_url}{self.project.id}/'

        with patch.object(self.embed_leads, 'update_lead_score'):
            response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertIsInstance(data, list)
        if data:  # Check if leads exist
            lead = data[0]
            self.assertIn('agent_lead_id', lead)
            self.assertIn('name', lead)
            self.assertIn('email', lead)
            self.assertIn('phone_number', lead)
            self.assertIn('total_score', lead)
            self.assertIn('lead_type', lead)

    def test_get_embed_leads_collection_disabled(self):
        """Test retrieval when lead collection is disabled"""
        self.project_setting.is_collecting_leads = False
        self.project_setting.save()

        url = f'{self.embed_url}{self.project.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 403)
        self.assertIn('Lead collection is disabled', response.json()['error'])

    def test_get_embed_leads_filtered_by_type(self):
        """Test retrieval filtered by lead type"""
        url = f'{self.embed_url}{self.project.id}/?lead_type=Hot'

        with patch.object(self.embed_leads, 'update_lead_score'):
            response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

    def test_get_embed_leads_invalid_type(self):
        """Test retrieval with invalid lead type"""
        url = f'{self.embed_url}{self.project.id}/?lead_type=InvalidType'
        response = self.client.get(url)

        self.assertEqual(response.status_code, 400)
        self.assertIn('Invalid lead type', response.json()['error'])

    # def test_get_embed_leads_with_search_filter(self):
    #     """Test retrieval with search filter"""
    #     url = f'/embed-leads/{self.project.id}/?search_filter=Test'

    #     with patch.object(EmbedLeads, 'update_lead_score'):
    #         response = self.client.get(url)

    #     self.assertEqual(response.status_code, 200)

    def test_post_embed_leads_success(self):
        """Test successful lead creation"""
        url = f'{self.embed_url}{self.project.id}/'
        data = {'email': 'newlead@yopmail.com', 'phone_number': '9983824199', 'name': 'New Lead'}

        response = self.client.post(url, data=data, format='json')

        response_data = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertIn('lead_id', response_data)
        self.assertIn('Thanks for submitting', response_data['message'])

    def test_post_embed_leads_invalid_data(self):
        """Test creation with invalid data"""
        url = f'{self.embed_url}{self.project.id}/'
        data = {'email': 'invalid-email', 'phone_number': 'invalid', 'name': 'Test Lead'}  # Invalid email format  # Invalid phone

        response = self.client.post(url, data=data, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('Please enter valid email', response.json()['message'])

    def test_post_embed_leads_project_not_found(self):
        """Test creation with non-existent project"""
        non_existent_id = str(uuid.uuid4())
        url = f'{self.embed_url}{non_existent_id}/'
        data = {'email': 'test@example.com', 'phone_number': '+1234567890', 'name': 'Test Lead'}

        response = self.client.post(url, data=data, format='json')

        self.assertEqual(response.status_code, 400)

    def test_post_embed_leads_missing_required_fields(self):
        """Test creation with missing required fields"""
        url = f'{self.embed_url}{self.project.id}/'
        data = {
            'email': 'test@example.com'
            # Missing phone_number and name
        }

        response = self.client.post(url, data=data, format='json')

        self.assertEqual(response.status_code, 400)


class LeadAnalyzerTestCase(TestCase):
    """Test cases for LeadAnalyzer"""

    def setUp(self):
        # Create test user and project
        from chatbot.apis.chatbot import LeadAnalyzer

        self.lead_analyzer = LeadAnalyzer()
        self.user = User.objects.create_user(username='testuser@yopmail.com', email='testuser@yopmail.com', password='testpass123')
        self.profile = Profile.objects.create(user=self.user)
        self.organization = Organization.objects.create(owner=self.profile.id, name="Test Organization")
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.user, created_at=timezone.now())

        # Create test lead and conversation
        self.lead_user = LeadUser.objects.create(email='lead@example.com', phone_number='+1234567890', name='Test Lead')
        self.project_lead = ProjectLead.objects.create(lead=self.lead_user, project=self.project)
        self.conversation = ChatConversation.objects.create(user=self.user, project=self.project, project_lead=self.project_lead, conversation_name='Test Chat')

    # @patch('chatbot.views.AzureChatOpenAI')
    def test_lead_analyzer_initialization(self):
        """Test LeadAnalyzer initialization"""

        self.assertIsNotNone(self.lead_analyzer.llm)
        self.assertIn('engagement', self.lead_analyzer.weights)
        self.assertIn('intent', self.lead_analyzer.weights)
        self.assertIn('sentiment', self.lead_analyzer.weights)

    @patch('chatbot.apis.chatbot.LeadAnalyzer._llm_chat_analyzer')
    def test_analyze_chat_conversation_list(self, mock_analyzer):
        """Test chat conversation analysis"""
        # Create test messages
        ChatMessage.objects.create(conversation=self.conversation, user_message='I need pricing information', bot_message="{'bot_message': 'Here is pricing info'}", user=self.user)

        mock_analyzer.return_value = {'intents': [{'type': 'pricing_inquiry', 'confidence': 0.9}], 'sentiment': {'score': 0.5, 'label': 'positive'}, 'contact_info': {'email': '', 'phone': '', 'company': ''}, 'key_topics': ['pricing', 'product']}

        result, last_created = self.lead_analyzer.analyze_chat_conversation_list([str(self.conversation.id)], previous_detailed_score=None)

        self.assertIn('lead_score', result)
        self.assertIn('session_metrics', result)
        self.assertIn('intents', result)

    def test_get_lead_quality(self):
        """Test lead quality categorization"""

        self.assertEqual(self.lead_analyzer._get_lead_quality(8.5), 'Hot')
        self.assertEqual(self.lead_analyzer._get_lead_quality(6.0), 'Warm')
        self.assertEqual(self.lead_analyzer._get_lead_quality(3.0), 'Cold')

    def test_calculate_engagement_score(self):
        """Test engagement score calculation"""
        session_data = {'duration': 300, 'message_queries': ['msg1', 'msg2', 'msg3', 'msg4', 'msg5']}  # 5 minutes

        score = self.lead_analyzer._calculate_engagement_score(session_data)
        self.assertGreater(score, 0)
        self.assertLessEqual(score, 10)

    def test_calculate_intent_score(self):
        """Test intent score calculation"""
        intents = ['pricing_inquiry', 'demo_request']

        score = self.lead_analyzer._calculate_intent_score(intents)
        self.assertGreater(score, 0)
        self.assertLessEqual(score, 10)
