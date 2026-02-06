import pytest
import uuid
from tests.shared.factories import UserFactory, EventLogFactory, ProjectFactory, DataSourceFactory
from datetime import timedelta
from rest_framework import status
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

User = get_user_model()


@pytest.mark.django_db
class TestPageLogViewTests:
    """Comprehensive test cases for PageLogView"""

    @pytest.fixture(autouse=True)
    def setUp(self, user, project, data_source, authenticated_client):
        """Set up test data with proper authentication and test objects"""
        self.client = authenticated_client
        self.user = user
        self.other_user = UserFactory(email="otheruser@example.com", username="otheruser@example.com", password="testpass123", is_active=True)
        self.project = project
        self.data_source = data_source
        self.log1 = EventLogFactory(project=self.project, data_source=self.data_source, message="Log entry 1 - Info message", event_type="INFO", user=self.user, created_at=timezone.now() - timedelta(hours=2))
        self.log2 = EventLogFactory(project=self.project, data_source=self.data_source, message="Log entry 2 - Error message", event_type="ERROR", user=self.user, created_at=timezone.now() - timedelta(hours=1))
        self.log3 = EventLogFactory(project=self.project, data_source=self.data_source, message="Log entry 3 - Warning message", event_type="WARNING", user=self.user, created_at=timezone.now())
        # URL for testing
        self.url = reverse("chatbot:page-logs", kwargs={"id": self.project.id})

    def test_get_logs_success(self):
        """Test successful retrieval of logs with proper data structure"""
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        assert response.status_code == status.HTTP_200_OK
        assert 'data' in response.data
        assert 'project_id' in response.data
        assert 'data_source_id' in response.data

        assert response.data['project_id'] == self.project.id
        assert response.data['data_source_id'] == str(self.data_source.id)
        assert len(response.data['data']) == 3

        first_log = response.data['data'][0]
        assert 'message' in first_log
        assert 'type' in first_log

    def test_get_logs_empty_project(self):
        """Test logs retrieval for project with no logs"""
        new_project = ProjectFactory(name="Empty Project", created_at=timezone.now())
        new_data_source = DataSourceFactory(name="Empty Source", project=new_project)
        url = reverse("chatbot:page-logs", kwargs={"id": new_project.id})
        response = self.client.get(url, {'data_source_id': new_data_source.id})
        assert response.status_code == status.HTTP_200_OK
        assert response.data['data'] == []
        assert response.data['project_id'] == new_project.id

    def test_get_logs_invalid_data_source(self):
        """Test logs retrieval with invalid data source ID"""
        response = self.client.get(self.url, {'data_source_id': uuid.uuid4()})
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_get_logs_authentication_required(self):
        """Test that authentication is required for accessing logs"""
        # Remove authentication
        self.client.credentials()
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_logs_invalid_token(self):
        """Test logs retrieval with invalid authentication token"""
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid_token')
        response = self.client.get(self.url, {'data_source_id': self.data_source.id})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
