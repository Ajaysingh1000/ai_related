from rest_framework.test import APITestCase, APIClient
from django.urls import reverse
from django.utils import timezone
from accounts.models import Profile, Organization, PlansAndFeature, FeatureAccess
from projects.models import Project
from notifications.models import LeadNotification, LeadTypeOption
from notifications.serializers import LeadNotificationSerializer
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
import json
import uuid

CUSTOM_PLAN = "custom"
PREMIUM_PLAN = "premium"


class ConfigureLeadNotificationTestCase(APITestCase):
    def setUp(self):

        # Create user and token
        self.user = User.objects.create_user(username='testuser', email='testuser@yopmail.com', password='StrongPass123!')
        self.client = APIClient()
        self.configure_url = '/notifications/configure-lead-notification/'
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        # Create organization and profile
        self.organization = Organization.objects.create(name="Test Org")
        self.profile = Profile.objects.create(user=self.user, created_organization=self.organization)

        # ✅ Create a plan and assign it to FeatureAccess
        user_plan = PlansAndFeature.objects.get(id=3)
        self.feature_access = FeatureAccess.objects.create(profile_user=self.profile, plan_name=user_plan)

        # Create project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, created_at=timezone.now())

    def test_configure_notifications_success(self):
        payload = {"project_id": str(self.project.id), "email": ["lead1@example.com", "lead2@example.com"], "lead_types": ["cold", "warm"], "is_enabled": True, "time_period": "7_days"}

        response = self.client.post(self.configure_url, data=payload, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertIn("message", response.data)
        self.assertEqual(response.data["message"], "Notifications configured successfully!")

        # Verify that the notifications are created
        for email in payload["email"]:
            self.assertTrue(LeadNotification.objects.filter(email=email, project=self.project).exists())
            notification = LeadNotification.objects.get(email=email, project=self.project)
            self.assertEqual(notification.time_period, "7_days")
            self.assertTrue(notification.is_enabled)
            self.assertEqual(set(notification.lead_types.values_list("name", flat=True)), set(payload["lead_types"]))

    def test_configure_notifications_unauthenticated(self):
        """Test configuration without authentication"""
        # Remove authentication
        self.client.credentials()

        data = {"project_id": str(self.project.id), "email": ["test@example.com"], "lead_types": ["contact_form"], "is_enabled": True, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_configure_notifications_invalid_project(self):
        """Test configuration with invalid project ID"""
        data = {"project_id": str(uuid.uuid4()), "email": ["test@example.com"], "lead_types": ["cold"], "is_enabled": True, "time_period": "1_days"}  # Random UUID

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid project ID', response.json()['error'])

    def test_configure_notifications_insufficient_plan(self):
        """Test configuration with basic plan (should fail)"""
        # Update subscription to basic plan
        basic_plan = PlansAndFeature.objects.get(id=1)
        self.feature_access.plan_name = basic_plan
        self.feature_access.save()

        data = {"project_id": str(self.project.id), "email": ["test@example.com"], "lead_types": ["cold"], "is_enabled": True, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('premium or enterprise', response.json()['error'])

    def test_configure_notifications_invalid_time_period(self):
        """Test configuration with invalid time period"""
        data = {"project_id": str(self.project.id), "email": ["test@example.com"], "lead_types": ["cold"], "is_enabled": True, "time_period": "invalid_period"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid time period', response.json()['error'])

    def test_configure_notifications_invalid_lead_type(self):
        """Test configuration with invalid time period"""
        data = {"project_id": str(self.project.id), "email": ["test@example.com"], "lead_types": ["contact_form"], "is_enabled": True, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid lead type', response.json()['error'])

    def test_configure_notifications_remove_emails(self):
        """Test removing emails from notifications"""
        # Create initial notifications
        LeadNotification.objects.create(email="keep@example.com", project=self.project, is_enabled=True, time_period="1_days", last_sent_at=timezone.now())
        LeadNotification.objects.create(email="remove@example.com", project=self.project, is_enabled=True, time_period="1_days", last_sent_at=timezone.now())

        # Update with only one email
        data = {"project_id": str(self.project.id), "email": ["keep@example.com"], "lead_types": ["warm"], "is_enabled": True, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify one notification was removed
        notifications = LeadNotification.objects.filter(project=self.project)
        self.assertEqual(notifications.count(), 1)
        self.assertEqual(notifications.first().email, "keep@example.com")

    def test_get_sales_details_success(self):
        """Test successful retrieval of sales details"""
        # Create test notifications
        data = {"project_id": str(self.project.id), "email": ["test@example.com"], "lead_types": ["cold"], "is_enabled": True, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')
        get_details_url = f'/notifications/get-lead-notifications-details/{self.project.id}/'
        response = self.client.get(get_details_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response_data = response.json()
        self.assertIn('email', response_data)
        self.assertIn('lead_types', response_data)
        self.assertIn('is_enabled', response_data)
        self.assertIn('time_period', response_data)

        # Check emails
        self.assertEqual(set(response_data['email']), {"test@example.com"})

        # Check lead types
        self.assertEqual(set(response_data['lead_types']), {"cold"})

        # Check other fields
        self.assertTrue(response_data['is_enabled'])
        self.assertEqual(response_data['time_period'], "1_days")

    def test_get_sales_details_no_notifications(self):
        """Test retrieval when no notifications exist"""
        get_details_url = f'/notifications/get-lead-notifications-details/{self.project.id}/'
        response = self.client.get(get_details_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response_data = response.json()
        self.assertEqual(response_data['email'], [])
        self.assertEqual(response_data['lead_types'], [])
        self.assertFalse(response_data['is_enabled'])
        self.assertEqual(response_data['time_period'], "1_days")

    def test_get_sales_details_invalid_project(self):
        """Test retrieval with invalid project ID"""
        invalid_project_id = uuid.uuid4()
        get_details_url = f'/notifications/get-lead-notifications-details/{invalid_project_id}/'
        response = self.client.get(get_details_url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Agent does not exists', response.json()['error'])

    def test_configure_notifications_disabled(self):
        """Test configuration with disabled notifications"""
        data = {"project_id": str(self.project.id), "email": ["disabled@example.com"], "lead_types": ["cold"], "is_enabled": False, "time_period": "1_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify notification is disabled
        notification = LeadNotification.objects.get(email="disabled@example.com", project=self.project)
        self.assertFalse(notification.is_enabled)

    def test_configure_notifications_multiple_lead_types(self):
        """Test configuration with multiple lead types"""
        # Create additional lead types

        data = {"project_id": str(self.project.id), "email": ["multi@example.com"], "lead_types": ["cold", "hot", "warm"], "is_enabled": True, "time_period": "14_days"}

        response = self.client.post(self.configure_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify all lead types are associated
        notification = LeadNotification.objects.get(email="multi@example.com", project=self.project)
        lead_type_names = set(notification.lead_types.values_list('name', flat=True))
        expected_types = {"cold", "hot", "warm"}
        self.assertEqual(lead_type_names, expected_types)
