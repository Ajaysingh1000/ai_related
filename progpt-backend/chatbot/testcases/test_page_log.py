import uuid
from datetime import timedelta
from unittest.mock import patch
from rest_framework.test import APITestCase, APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from projects.models import EventLog, DataSource, Project
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)

User = get_user_model()


class PageLogViewTests(APITestCase):
    """Comprehensive test cases for PageLogView"""

    def setUp(self):
        """Set up test data with proper authentication and test objects"""
        self.client = APIClient()
        # Create test user
        self.user = User.objects.create_user(email="testuser@example.com", username="testuser@example.com", password="testpass123", is_active=True)
        # Create another user for permission tests
        self.other_user = User.objects.create_user(email="otheruser@example.com", username="otheruser@example.com", password="testpass123", is_active=True)
        # Set up authentication
        self.token = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token}')
        # Create test project and data source
        self.project = Project.objects.create(name="Test Project", created_at=timezone.now())
        self.data_source = DataSource.objects.create(name="Test Source", project=self.project)
        # Create test logs with different timestamps
        self.log1 = EventLog.objects.create(project=self.project, data_source=self.data_source, message="Log entry 1 - Info message", event_type="INFO", user=self.user, created_at=timezone.now() - timedelta(hours=2))
        self.log2 = EventLog.objects.create(project=self.project, data_source=self.data_source, message="Log entry 2 - Error message", event_type="ERROR", user=self.user, created_at=timezone.now() - timedelta(hours=1))
        self.log3 = EventLog.objects.create(project=self.project, data_source=self.data_source, message="Log entry 3 - Warning message", event_type="WARNING", user=self.user, created_at=timezone.now())
        # URL for testing
        self.url = reverse("chatbot:page-logs", kwargs={"id": self.project.id})

    def test_get_logs_success(self):
        """Test successful retrieval of logs with proper data structure"""
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('data', response.data)
        self.assertIn('project_id', response.data)
        self.assertIn('data_source_id', response.data)

        # Verify data structure
        self.assertEqual(response.data['project_id'], self.project.id)
        self.assertEqual(response.data['data_source_id'], str(self.data_source.id))
        self.assertEqual(len(response.data['data']), 3)

        # Verify log data structure
        first_log = response.data['data'][0]
        self.assertIn('message', first_log)
        self.assertIn('type', first_log)

    def test_get_logs_empty_project(self):
        """Test logs retrieval for project with no logs"""
        new_project = Project.objects.create(name="Empty Project", created_at=timezone.now())
        new_data_source = DataSource.objects.create(name="Empty Source", project=new_project)
        url = reverse("chatbot:page-logs", kwargs={"id": new_project.id})
        response = self.client.get(url, {'data_source_id': new_data_source.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['data'], [])
        self.assertEqual(response.data['project_id'], new_project.id)

    def test_get_logs_invalid_data_source(self):
        """Test logs retrieval with invalid data source ID"""
        response = self.client.get(self.url, {'data_source_id': uuid.uuid4()})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    # def test_get_logs_missing_data_source_id(self):
    #     """Test logs retrieval without required data_source_id parameter"""
    #     response = self.client.get(self.url)
    #     self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    #     self.assertIn('error', response.data)
    #     self.assertIn('data_source_id', response.data['error'])

    # def test_get_logs_invalid_project_id(self):
    #     """Test logs retrieval with non-existent project ID"""
    #     non_existent_id = uuid.uuid4()
    #     url = reverse("chatbot:page-logs", kwargs={"id": non_existent_id})
    #     response = self.client.get(url, {'data_source_id': self.data_source.id})
    #     self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
    #     self.assertIn('error', response.data)

    # def test_get_logs_with_user_permissions(self):
    #     """Test logs retrieval with different user permissions"""
    #     # Test with user who has access to the project
    #     response = self.client.get(self.url, {'data_source_id': self.data_source.id})
    #     self.assertEqual(response.status_code, status.HTTP_200_OK)
    #     # Test with user who doesn't have access
    #     other_token = str(RefreshToken.for_user(self.other_user).access_token)
    #     self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {other_token}')
    #     response = self.client.get(self.url, {'data_source_id': self.data_source.id})
    #     # Should return 403 or 404 depending on implementation
    #     self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND])

    def test_get_logs_authentication_required(self):
        """Test that authentication is required for accessing logs"""
        # Remove authentication
        self.client.credentials()
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_logs_invalid_token(self):
        """Test logs retrieval with invalid authentication token"""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid_token')
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # def test_get_logs_expired_token(self):
    #     """Test logs retrieval with expired authentication token"""
    #     # Create an expired token
    #     expired_token = RefreshToken.for_user(self.user)
    #     expired_token.set_exp(lifetime=timedelta(seconds=-1))  # Expired 1 second ago
    #     self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(expired_token.access_token)}')
    #     response = self.client.get(self.url, {'data_source_id': self.data_source.id})
    #     self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
