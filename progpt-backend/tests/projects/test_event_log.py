from unittest.mock import patch
from django.urls import reverse
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone

from projects.models import ProjectMember, EventLog
from tests.shared.factories import UserFactory, ProjectMemberFactory, EventLogFactory
from progpt_backend.enums import Platform, UserType
import pytest


@pytest.mark.django_db
class TestEventLogView:
    """Test cases for EventLogView API endpoint"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, profile, project, organization, authenticated_client):
        """Set up test data"""
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization
        self.project_member = ProjectMemberFactory(project=self.project, organization=self.project.organization, user=self.profile, invitation_accepted=True)
        self.event_log1 = EventLogFactory(project=self.project, event_type=EventLog.ADDED, message='File test.pdf has been added', created_at=timezone.now(), user=self.user)
        self.event_log2 = EventLogFactory(project=self.project, event_type=EventLog.CRAWLED, message='File test.pdf has been crawled', created_at=timezone.now(), user=self.user)
        self.url = reverse('projects:event_log', kwargs={'id': self.project.id})

    def test_get_event_logs_success(self):
        """Test successful retrieval of event logs"""
        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_200_OK
        assert 'all_logs' in response.data
        assert 'project_id' in response.data
        assert len(response.data['all_logs']) == 2

        log = response.data['all_logs'][0]
        assert 'message' in log
        assert 'type' in log
        assert 'date' in log
        assert 'created_by' in log

    def test_get_event_logs_unauthorized_user(self):
        """Test that unauthorized users cannot access event logs"""
        unauthorized_user = UserFactory(username='unauthorized@example.com', email='unauthorized@example.com', password='testpass123', first_name='Unauthorized', last_name='User')
        refresh = RefreshToken.for_user(unauthorized_user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_get_event_logs_invalid_project_id(self):
        """Test handling of invalid project ID"""
        import uuid

        invalid_project_id = uuid.uuid4()
        url = reverse('projects:event_log', kwargs={'id': invalid_project_id})
        response = self.client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_get_event_logs_different_roles(self):
        """Test access with different project member roles"""
        self.project_member.role = ProjectMember.ORG_OWNER
        self.project_member.save()

        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_200_OK

        self.project_member.role = ProjectMember.ORG_ADMIN
        self.project_member.save()

        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_200_OK

        self.project_member.role = ProjectMember.PROJECT_USER
        self.project_member.save()

        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_get_event_logs_invitation_not_accepted(self):
        """Test that users with unaccepted invitations cannot access"""
        self.project_member.invitation_accepted = False
        self.project_member.save()
        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @patch('projects.apis.event_log.get_response_messages')
    def test_get_event_logs_exception_handling(self, mock_get_messages):
        """Test exception handling in the view"""
        mock_get_messages.return_value = {'error.agent_not_allowed': 'Access denied'}
        with patch('projects.apis.event_log.ProjectMember.objects.filter') as mock_filter:
            mock_filter.side_effect = Exception("Database error")
            response = self.client.get(self.url)
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert 'error' in response.data

    def test_event_logs_ordering(self):
        """Test that event logs are ordered by updated_at descending"""
        EventLogFactory(project=self.project, event_type=EventLog.UPDATED, message='Newer event', created_at=timezone.now(), user=self.user)
        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_200_OK
        logs = response.data['all_logs']
        assert logs[0]['message'] == 'Newer event'

    def test_authentication_required(self):
        """Test that authentication is required"""
        self.client.credentials()
        response = self.client.get(self.url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
