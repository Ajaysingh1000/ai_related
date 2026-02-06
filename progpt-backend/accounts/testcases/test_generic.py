from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Profile
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)


class ProfileSecurityTestCase(APITestCase):

    def setUp(self):
        """Set up test data for profile security tests"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser@example.com', password='OldPassword123!')
        self.profile = Profile.objects.create(user=self.user, is_active=True)
        refresh = RefreshToken.for_user(self.user)
        self.access_token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.access_token}')
        self.url = reverse('profile_security')  # You'll need to add this URL pattern

    def test_profile_security_invalid_old_password(self):
        """Test password change with incorrect old password"""
        data = {'old_password': 'WrongPassword123!', 'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_profile_security_password_mismatch(self):
        """Test password change with mismatched new and confirm passwords"""
        data = {'old_password': 'OldPassword123!', 'new_password': 'NewPassword123!', 'confirm_password': 'DifferentPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_profile_security_invalid_data(self):
        """Test password change with invalid data"""
        data = {'old_password': '', 'new_password': '', 'confirm_password': ''}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_profile_security_missing_fields(self):
        """Test password change with missing required fields"""
        data = {'old_password': 'OldPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
