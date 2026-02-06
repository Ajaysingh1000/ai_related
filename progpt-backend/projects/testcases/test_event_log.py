from datetime import datetime
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone

from projects.models import Project, ProjectMember, EventLog, Organization
from accounts.models import Profile
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)


class EventLogViewTestCase(APITestCase):
    """Test cases for EventLogView API endpoint"""

    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser', email='test@example.com', password='testpass123', is_active=True)
        self.profile = Profile.objects.create(user=self.user)
        self.project = Project.objects.create(name='Test Project', user=self.user, created_at=timezone.now())
        self.organization = Organization.objects.create(name='Test Organization', owner=self.profile.id)
        self.project_member = ProjectMember.objects.create(project=self.project, user=self.user.profile, organization=self.organization, email='test@example.com', role=ProjectMember.PROJECT_ADMIN, invitation_accepted=True)
        self.event_log1 = EventLog.objects.create(project=self.project, event_type=EventLog.ADDED, message='File test.pdf has been added', created_at=timezone.now(), user=self.user)
        self.event_log2 = EventLog.objects.create(project=self.project, event_type=EventLog.CRAWLED, message='File test.pdf has been crawled', created_at=timezone.now(), user=self.user)
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        self.url = reverse('projects:event_log', kwargs={'id': self.project.id})

    def test_get_event_logs_success(self):
        """Test successful retrieval of event logs"""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('all_logs', response.data)
        self.assertIn('project_id', response.data)

        logs = response.data['all_logs']
        self.assertEqual(len(logs), 2)

        first_log = logs[0]
        self.assertIn('message', first_log)
        self.assertIn('date', first_log)
        self.assertIn('type', first_log)
        self.assertIn('created_by', first_log)

    def test_get_event_logs_unauthorized_user(self):
        """Test that unauthorized users cannot access event logs"""
        unauthorized_user = User.objects.create_user(username='unauthorized@example.com', email='unauthorized@example.com', password='testpass123', first_name='Unauthorized', last_name='User')
        refresh = RefreshToken.for_user(unauthorized_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_get_event_logs_invalid_project_id(self):
        """Test handling of invalid project ID"""
        import uuid

        invalid_project_id = uuid.uuid4()
        url = reverse('projects:event_log', kwargs={'id': invalid_project_id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_event_logs_different_roles(self):
        """Test access with different project member roles"""
        self.project_member.role = ProjectMember.ORG_OWNER
        self.project_member.save()

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.project_member.role = ProjectMember.ORG_ADMIN
        self.project_member.save()

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.project_member.role = ProjectMember.PROJECT_USER
        self.project_member.save()

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_event_logs_invitation_not_accepted(self):
        """Test that users with unaccepted invitations cannot access"""
        self.project_member.invitation_accepted = False
        self.project_member.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @patch('projects.apis.event_log.get_response_messages')
    def test_get_event_logs_exception_handling(self, mock_get_messages):
        """Test exception handling in the view"""
        mock_get_messages.return_value = {'error.agent_not_allowed': 'Access denied'}
        with patch('projects.apis.event_log.ProjectMember.objects.filter') as mock_filter:
            mock_filter.side_effect = Exception("Database error")
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('error', response.data)

    def test_event_logs_ordering(self):
        """Test that event logs are ordered by updated_at descending"""
        EventLog.objects.create(project=self.project, event_type=EventLog.UPDATED, message='Newer event', created_at=timezone.now(), user=self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        logs = response.data['all_logs']
        self.assertEqual(logs[0]['message'], 'Newer event')

    def test_authentication_required(self):
        """Test that authentication is required"""
        self.client.credentials()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
