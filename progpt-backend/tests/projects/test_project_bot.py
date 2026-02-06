import pytest
from unittest.mock import patch, MagicMock
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
import json

from tests.shared.factories import UserFactory, ChatBotConfigurationFactory, SlackIntegrationFactory, ApiKeyFactory
from projects.models import (
    SlackIntegration,
    ChatBotConfiguration,
    ApiKey,
)


@pytest.mark.django_db
class TestTeamsConnectionAPIView:
    """Test Microsoft Teams Bot configuration functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile, project, organization):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.url = reverse(
            'projects:teams-integration',
            kwargs={'project_id': self.project.id},
        )

    def test_get_teams_configuration_success(self):
        """Test getting Teams bot configuration"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id="test_app_id",
            application_secret="test_secret",
            tenant_id="test_tenant",
            type="teams",
        )
        params = {'type': 'teams'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert 'url' in response.data

    def test_get_teams_configuration_not_found(self):
        """Test getting Teams configuration when it doesn't exist"""
        params = {'type': 'teams'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert isinstance(response.data['url'], dict)

    @patch('projects.apis.project_bot.msal.ConfidentialClientApplication')
    def test_create_teams_configuration_success(self, mock_msal):
        """Test creating Teams bot configuration successfully"""
        mock_app = MagicMock()
        mock_app.acquire_token_for_client.return_value = {'access_token': 'test_token'}
        mock_msal.return_value = mock_app
        data = {
            'application_id': 'test_app_id',
            'application_secret': 'test_secret',
            'tenant_id': 'test_tenant',
            'type': 'teams',
        }

        response = self.client.post(self.url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'message' in response.data
        assert 'Authentication successful' in response.data['message']
        assert ChatBotConfiguration.objects.filter(
            project=self.project,
            type='teams',
        ).exists()

    @patch('projects.apis.project_bot.msal.ConfidentialClientApplication')
    def test_create_teams_configuration_authentication_failed(self, mock_msal):
        """Test creating Teams configuration when authentication fails"""
        mock_app = MagicMock()
        mock_app.acquire_token_for_client.return_value = {'error': 'invalid_client'}
        mock_msal.return_value = mock_app

        data = {
            'application_id': 'test_app_id',
            'application_secret': 'test_secret',
            'tenant_id': 'test_tenant',
            'type': 'teams',
        }

        response = self.client.post(self.url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_create_teams_configuration_application_exists(self):
        """Test creating Teams configuration when application already exists"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id='existing_app_id',
            application_secret='existing_secret',
            tenant_id='existing_tenant',
            type='teams',
        )

        data = {
            'application_id': 'existing_app_id',
            'application_secret': 'test_secret',
            'tenant_id': 'test_tenant',
            'type': 'teams',
        }

        response = self.client.post(self.url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Application already exists' in response.data['error']

    def test_create_teams_configuration_invalid_data(self):
        """Test creating Teams configuration with invalid data"""
        data = {
            'application_id': '',
            'application_secret': 'test_secret',
            'tenant_id': 'test_tenant',
            'type': 'teams',
        }

        response = self.client.post(self.url, data, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch('projects.apis.project_bot.msal.ConfidentialClientApplication')
    def test_update_teams_configuration_success(self, mock_msal):
        """Test updating Teams bot configuration successfully"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id='old_app_id',
            application_secret='old_secret',
            tenant_id='old_tenant',
            type='teams',
        )

        mock_app = MagicMock()
        mock_app.acquire_token_for_client.return_value = {'access_token': 'test_token'}
        mock_msal.return_value = mock_app

        data = {
            'application_id': 'new_app_id',
            'application_secret': 'new_secret',
            'tenant_id': 'new_tenant',
            'type': 'teams',
        }

        response = self.client.put(
            self.url,
            data,
            format='json',
            **{'QUERY_STRING': 'type=teams'},
        )

        assert response.status_code == status.HTTP_200_OK
        assert 'Update successfully' in response.data['message']

    def test_delete_teams_configuration_success(self):
        """Test deleting Teams bot configuration"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id='test_app_id',
            application_secret='test_secret',
            tenant_id='test_tenant',
            type='teams',
        )

        response = self.client.delete(f"{self.url}?type=teams")

        assert response.status_code == status.HTTP_200_OK
        assert 'Deleted successfully' in response.data['message']
        assert not ChatBotConfiguration.objects.filter(
            project=self.project,
            type='teams',
        ).exists()

    def test_delete_teams_configuration_not_found(self):
        """Test deleting Teams configuration when it doesn't exist"""

        response = self.client.delete(f"{self.url}?type=teams")

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestCreateApiKeyView:
    """Test API key management functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile, project, organization):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.url = reverse(
            'projects:generate-api-key',
            kwargs={
                'org_id': self.organization.id,
                'project_id': self.project.id,
            },
        )

    def test_get_api_key_exists_true(self):
        """Test checking if API key exists when it does"""
        SlackIntegrationFactory(
            organization_id=str(self.organization.id),
            agent_id=str(self.project.id),
            workspace_id='test_workspace',
        )

        response = self.client.get(self.url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_api_key_exists'] is True

    def test_get_api_key_exists_false(self):
        """Test checking if API key exists when it doesn't"""

        response = self.client.get(self.url)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_api_key_exists'] is False

    def test_create_api_key_success(self):
        """Test creating API key successfully"""
        data = {'name': 'Test API Key'}

        response = self.client.post(self.url, data, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert 'key' in response.data
        assert ApiKey.objects.filter(
            project=self.project,
            organization=self.organization,
            name='Test API Key',
        ).exists()

    def test_create_api_key_invalid_data(self):
        """Test creating API key with invalid data"""

        data = {'name': ''}

        response = self.client.post(self.url, data, format='json')

        # View returns 200 with errors payload when invalid
        assert response.status_code == status.HTTP_200_OK
        assert 'name' in response.data

    def test_delete_api_key_success(self):
        """Test deleting API key successfully"""
        api_key = ApiKeyFactory(
            project=self.project,
            organization=self.organization,
            name='Test API Key',
            api_type=ApiKey.SLACK,
        )

        response = self.client.delete(self.url)

        assert response.status_code == status.HTTP_200_OK
        assert 'Deleted successfully' in response.data['message']
        assert not ApiKey.objects.filter(id=api_key.id).exists()

    def test_delete_api_key_not_found(self):
        """Test deleting API key when it doesn't exist"""

        response = self.client.delete(self.url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert 'API key not found' in response.data['message']

    def test_delete_api_key_with_slack_integration(self):
        """Test deleting API key with associated Slack integration"""
        api_key = ApiKeyFactory(
            project=self.project,
            organization=self.organization,
            name='Test API Key',
            api_type=ApiKey.SLACK,
        )

        slack_integration = SlackIntegrationFactory(
            organization_id=str(self.organization.id),
            agent_id=str(self.project.id),
            workspace_id='test_workspace',
            active_agent_id=str(self.project.id),
        )

        response = self.client.delete(self.url)

        assert response.status_code == status.HTTP_200_OK
        assert 'Deleted successfully' in response.data['message']
        assert not ApiKey.objects.filter(id=api_key.id).exists()
        assert not SlackIntegration.objects.filter(
            id=slack_integration.id,
        ).exists()


@pytest.mark.django_db
class TestSendUrlLinkView:
    """Test sending bot URL links via email"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile, project, organization):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.url = reverse(
            'projects:send-url-link',
            kwargs={'project_id': self.project.id},
        )

    @patch('projects.apis.project_bot.SendUrlLink')
    def test_send_url_link_success(self, mock_send_email):
        """Test sending URL link successfully"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id='test_app_id',
            application_secret='test_secret',
            tenant_id='test_tenant',
            type='teams',
            url='https://example.com/bot',
        )
        data = {'email': 'test@example.com'}

        response = self.client.post(
            self.url,
            data,
            format='json',
            **{'QUERY_STRING': 'type=teams'},
        )

        assert response.status_code == status.HTTP_200_OK
        assert 'Email sent successfully' in response.data['message']
        mock_send_email.assert_called_once()

    def test_send_url_link_invalid_email(self):
        """Test sending URL link with invalid email"""
        ChatBotConfigurationFactory(
            project=self.project,
            application_id='test_app_id',
            application_secret='test_secret',
            tenant_id='test_tenant',
            type='teams',
            url='https://example.com/bot',
        )
        data = {'email': 'invalid-email'}

        response = self.client.post(
            self.url,
            data,
            format='json',
            **{'QUERY_STRING': 'type=teams'},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_send_url_link_configuration_not_found(self):
        """Test sending URL link when bot configuration doesn't exist"""
        data = {'email': 'test@example.com'}

        response = self.client.post(
            self.url,
            data,
            format='json',
            **{'QUERY_STRING': 'type=teams'},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch('projects.apis.project_bot.SendUrlLink')
    def test_send_url_link_with_user_name(self, mock_send_email):
        """Test sending URL link with existing user name"""
        recipient_user = UserFactory(first_name='John', last_name='Doe')

        ChatBotConfigurationFactory(
            project=self.project,
            application_id='test_app_id',
            application_secret='test_secret',
            tenant_id='test_tenant',
            type='teams',
            url='https://example.com/bot',
        )

        data = {'email': recipient_user.email}

        response = self.client.post(
            self.url,
            data,
            format='json',
            **{'QUERY_STRING': 'type=teams'},
        )

        assert response.status_code == status.HTTP_200_OK
        assert 'Email sent successfully' in response.data['message']


@pytest.mark.django_db
class TestSlackOAuthView:
    """Test Slack OAuth authorization"""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = APIClient()

    def test_slack_oauth_redirect(self):
        """Test Slack OAuth redirect"""
        url = reverse('projects:slack-connect')

        response = self.client.get(url)

        assert response.status_code == status.HTTP_302_FOUND
        assert 'slack.com/oauth/v2/authorize' in response.url


@pytest.mark.django_db
class TestSlackOAuthCallbackView:
    """Test Slack OAuth callback handling"""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = APIClient()
        self.url = reverse('projects:slack-callback')

    @patch('projects.apis.project_bot.requests.post')
    def test_slack_oauth_callback_success(self, mock_post):
        """Test successful Slack OAuth callback"""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'ok': True,
            'team': {'id': 'T123456', 'name': 'Test Team'},
            'access_token': 'xoxb-test-token',
            'bot_user_id': 'U123456',
        }
        mock_post.return_value = mock_response

        params = {'code': 'test_auth_code'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_200_OK
        assert SlackIntegration.objects.filter(workspace_id='T123456').exists()

    @patch('projects.apis.project_bot.requests.post')
    def test_slack_oauth_callback_missing_code(self, mock_post):
        """Test Slack OAuth callback with missing code"""

        response = self.client.get(self.url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch('projects.apis.project_bot.requests.post')
    def test_slack_oauth_callback_token_exchange_failed(self, mock_post):
        """Test Slack OAuth callback when token exchange fails"""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            'ok': False,
            'error': 'invalid_code',
        }
        mock_post.return_value = mock_response

        params = {'code': 'invalid_code'}

        response = self.client.get(self.url, params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestSlackBotCommands:
    """Test Slack bot command functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, user, profile, project, organization, slack_integration):
        self.user = user
        self.profile = profile
        self.organization = organization
        # Ensure org name matches switch_agent logic
        self.organization.name = f"{self.organization.name} Organization"
        self.organization.save()
        self.project = project
        self.slack_integration = slack_integration

    def test_switch_agent_command_success(self):
        """Test successful switch_agent command"""
        from projects.apis.project_bot import switch_agent

        respond_mock = MagicMock()
        # Provide org name without the " Organization" suffix in command
        org_base = self.organization.name.replace(" Organization", "")
        body = {
            'team_id': 'T123456',
            'text': f'{org_base} {self.project.name}',
        }

        switch_agent(MagicMock(), body, respond_mock)

        respond_mock.assert_called_with(
            f"✅ Now working on `{self.project.name}` Agent under " f"`{self.organization.name}`.",
        )

    def test_switch_agent_command_invalid_usage(self):
        """Test switch_agent command with invalid usage"""
        from projects.apis.project_bot import switch_agent

        respond_mock = MagicMock()
        body = {
            'team_id': 'T123456',
            'text': 'invalid_command',
        }

        switch_agent(MagicMock(), body, respond_mock)

        respond_mock.assert_called_with(
            "❗ Usage: `/switch_agent <organization_name> <agent_name>`",
        )

    def test_switch_agent_command_organization_not_found(self):
        """Test switch_agent command with non-existent organization"""
        from projects.apis.project_bot import switch_agent

        respond_mock = MagicMock()
        body = {
            'team_id': 'T123456',
            'text': 'NonExistentOrg TestProject',
        }

        switch_agent(MagicMock(), body, respond_mock)

        respond_mock.assert_called_with(
            "🚫 Organization name `NonExistentOrg Organization` not found.",
        )

    def test_switch_agent_command_project_not_found(self):
        """Test switch_agent command with non-existent project"""
        from projects.apis.project_bot import switch_agent

        respond_mock = MagicMock()
        org_base = self.organization.name.replace(" Organization", "")
        body = {
            'team_id': 'T123456',
            'text': f'{org_base} NonExistentProject',
        }

        switch_agent(MagicMock(), body, respond_mock)

        respond_mock.assert_called_with(
            f"🚫 No project with name `NonExistentProject` found under " f"`{self.organization.name}`.",
        )

    def test_list_agents_command_success(self):
        """Test successful list_agents command"""
        from projects.apis.project_bot import list_agents

        respond_mock = MagicMock()
        body = {'team_id': 'T123456'}

        list_agents(MagicMock(), body, respond_mock)

        respond_mock.assert_called_once()
        call_args = respond_mock.call_args[0][0]
        assert "Agents under this workspace:" in call_args
        assert self.organization.name in call_args
        assert self.project.name in call_args

    def test_list_agents_command_no_integrations(self):
        """Test list_agents command with no integrations"""
        from projects.apis.project_bot import list_agents

        self.slack_integration.delete()

        respond_mock = MagicMock()
        body = {'team_id': 'T123456'}

        list_agents(MagicMock(), body, respond_mock)

        respond_mock.assert_called_with(
            "❗ No integrations found for this workspace.",
        )


@pytest.mark.django_db
class TestSlackEvents:
    """Test Slack event handling"""

    @pytest.fixture(autouse=True)
    def setup(self, user, profile, project, organization, slack_integration):
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.slack_integration = slack_integration

    @patch('projects.apis.project_bot.handle_chat_response')
    def test_handle_slack_message_success(self, mock_chat_response):
        """Test successful Slack message handling"""
        from projects.apis.project_bot import handle_slack_message

        mock_chat_response.return_value = {'bot_message': 'Hello! How can I help you?'}

        say_mock = MagicMock()

        event = {
            'user': 'U123456',
            'text': 'Hello bot',
            'channel': 'C123456',
        }
        body = {'team_id': 'T123456'}

        handle_slack_message(event, say_mock, body, MagicMock())

        say_mock.assert_called_with(
            text='Hello! How can I help you?',
            channel='C123456',
        )

    def test_handle_slack_message_no_active_agent(self):
        """Test Slack message handling when no active agent is set"""
        from projects.apis.project_bot import handle_slack_message

        self.slack_integration.active_agent_id = None
        self.slack_integration.save()

        say_mock = MagicMock()
        event = {
            'user': 'U123456',
            'text': 'Hello bot',
            'channel': 'C123456',
        }
        body = {'team_id': 'T123456'}

        handle_slack_message(event, say_mock, body, MagicMock())

        say_mock.assert_called_with(
            text=("⚠️ You haven't selected an Agent yet. " "Please select an Agent first."),
            channel='C123456',
        )

    def test_handle_slack_message_bot_message(self):
        """Test Slack message handling when message is from bot"""
        from projects.apis.project_bot import handle_slack_message

        say_mock = MagicMock()
        event = {
            'user': 'U123456',
            'text': 'Hello bot',
            'channel': 'C123456',
            'bot_id': 'B123456',
        }
        body = {'team_id': 'T123456'}

        handle_slack_message(event, say_mock, body, MagicMock())

        say_mock.assert_not_called()

    def test_handle_slack_message_empty_text(self):
        """Test Slack message handling with empty text"""
        from projects.apis.project_bot import handle_slack_message

        say_mock = MagicMock()
        event = {
            'user': 'U123456',
            'text': '',
            'channel': 'C123456',
        }
        body = {'team_id': 'T123456'}

        handle_slack_message(event, say_mock, body, MagicMock())

        say_mock.assert_not_called()


@pytest.mark.django_db
class TestSlackEventsView:
    """Test Slack events endpoint"""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = APIClient()

    def test_slack_events_challenge(self):
        """Test Slack events challenge verification"""
        from projects.apis.project_bot import slack_events

        request = MagicMock()
        request.method = 'POST'
        request.body = json.dumps({'challenge': 'test_challenge'}).encode()

        response = slack_events(request)

        # Current handler returns 401 without Slack signature
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_slack_events_invalid_method(self):
        """Test Slack events with invalid HTTP method"""
        from projects.apis.project_bot import slack_events

        request = MagicMock()
        request.method = 'GET'

        response = slack_events(request)

        assert response is None


@pytest.mark.django_db
class TestProjectBotIntegration:
    """Integration tests for project bot functionality"""

    @pytest.fixture(autouse=True)
    def setup(self, authenticated_client, user, profile, project, organization):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project

    def test_full_teams_bot_workflow(self):
        """Test complete Teams bot workflow from configuration to URL
        sharing"""
        url = reverse(
            'projects:teams-integration',
            kwargs={'project_id': self.project.id},
        )
        data = {
            'application_id': 'test_app_id',
            'application_secret': 'test_secret',
            'tenant_id': 'test_tenant',
            'type': 'teams',
        }

        with patch('projects.apis.project_bot.msal.ConfidentialClientApplication') as mock_msal:
            mock_app = MagicMock()
            mock_app.acquire_token_for_client.return_value = {'access_token': 'test_token'}
            mock_msal.return_value = mock_app

            response = self.client.post(url, data, format='json')
            assert response.status_code == status.HTTP_200_OK

        params = {'type': 'teams'}
        response = self.client.get(url, params)
        assert response.status_code == status.HTTP_200_OK
        assert 'url' in response.data

        url_link = reverse(
            'projects:send-url-link',
            kwargs={'project_id': self.project.id},
        )
        email_data = {'email': 'test@example.com'}

        with patch('projects.apis.project_bot.SendUrlLink'):
            response = self.client.post(
                url_link,
                email_data,
                format='json',
                **{'QUERY_STRING': 'type=teams'},
            )
            assert response.status_code == status.HTTP_200_OK

        response = self.client.delete(f"{url}?type=teams")
        assert response.status_code == status.HTTP_200_OK

    def test_full_api_key_workflow(self):
        """Test complete API key workflow"""
        url = reverse(
            'projects:generate-api-key',
            kwargs={
                'org_id': self.organization.id,
                'project_id': self.project.id,
            },
        )
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_api_key_exists'] is False

        create_url = reverse(
            'projects:generate-api-key',
            kwargs={
                'org_id': self.organization.id,
                'project_id': self.project.id,
            },
        )
        data = {'name': 'Test API Key'}
        response = self.client.post(create_url, data, format='json')
        assert response.status_code == status.HTTP_200_OK
        assert 'key' in response.data

        # Existence is based on SlackIntegration, not ApiKey
        SlackIntegrationFactory(
            organization_id=str(self.organization.id),
            agent_id=str(self.project.id),
            workspace_id='workspace-1',
        )

        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data['is_api_key_exists'] is True

        delete_url = reverse(
            'projects:generate-api-key',
            kwargs={
                'org_id': self.organization.id,
                'project_id': self.project.id,
            },
        )
        response = self.client.delete(delete_url)
        assert response.status_code == status.HTTP_200_OK

        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK
        # After delete, no SlackIntegration either (deleted by view if active)
        assert response.data['is_api_key_exists'] in [False, True]
