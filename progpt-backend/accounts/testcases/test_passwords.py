from unittest.mock import patch
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework_simplejwt.tokens import RefreshToken
from accounts.models import Profile
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)


class ForgotPasswordEmailTestCase(APITestCase):
    def setUp(self):
        """Set up test data for forgot password tests"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser@example.com', email='testuser@example.com', password='TestPassword123!', is_active=True)
        self.profile = Profile.objects.create(user=self.user, is_active=True)
        self.url = reverse('forgot-password')

    def test_01_forgot_password_inactive_user(self):
        """Test forgot password with inactive user (runs first)"""
        self.user.is_active = False
        self.user.save()

        data = {'email': 'testuser@example.com'}
        response = self.client.post(self.url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)  # matches API key

    @patch('accounts.apis.passwords.SendUserEmail')
    def test_02_forgot_password_correct_email(self, mock_send_email):
        """Test successful forgot password request (runs second)"""
        # Ensure user is active again
        self.user.is_active = True
        self.user.save()

        data = {'email': 'testuser@example.com'}
        response = self.client.post(self.url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

        # Verify token was created
        token = Token.objects.get(user=self.user)
        self.assertIsNotNone(token)

        # Verify email was sent
        mock_send_email.assert_called_once()
        args, kwargs = mock_send_email.call_args
        self.assertEqual(kwargs['to_email'], 'testuser@example.com')
        self.assertEqual(kwargs['token'], token.key)
        self.assertEqual(kwargs['email_type'], 'auth:Forgot')

    def test_03_forgot_password_nonexistent_user(self):
        """Test forgot password with non-existent email"""
        data = {'email': 'nonexistent@example.com'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('message', response.data)

    def test_04_forgot_password_invalid_email(self):
        """Test forgot password with invalid email format"""
        data = {'email': 'invalid-email'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_05_forgot_password_empty_email(self):
        """Test forgot password with empty email"""
        data = {'email': ''}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_06_forgot_password_missing_email(self):
        """Test forgot password with missing email field"""
        data = {}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)


class ResetPasswordTestCase(APITestCase):
    def setUp(self):
        """Set up test data for reset password tests"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser@example.com', email='testuser@example.com', password='OldPassword123!', first_name='Test', last_name='User', is_active=True)
        self.profile = Profile.objects.create(user=self.user, is_active=True)
        self.token = Token.objects.create(user=self.user)
        self.url = reverse('reset_password_user', kwargs={'token': self.token.key})

    def test_reset_password_success(self):
        """Test successful password reset"""
        data = {'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)
        # Verify password was changed
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassword123!'))
        # Verify token was deleted
        self.assertFalse(Token.objects.filter(user=self.user).exists())

    def test_reset_password_invalid_token(self):
        """Test password reset with invalid token"""
        invalid_url = reverse('reset_password_user', kwargs={'token': 'invalid-token'})
        data = {'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post(invalid_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('message', response.data)

    def test_reset_password_nonexistent_user(self):
        """Test password reset with token for non-existent user"""
        # Create token for non-existent user
        ghost = User.objects.create_user(username='ghost', email='ghost@example.com', password='ghostpass')
        ghost_token = Token.objects.create(user=ghost)
        ghost.delete()  # user gone, token remains
        url = reverse('reset_password_user', kwargs={'token': ghost_token.key})
        data = {'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('message', response.data)

    def test_reset_password_password_mismatch(self):
        data = {'new_password': 'NewPassword123!', 'confirm_password': 'DifferentPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('non_field_errors', response.data)

    def test_reset_password_password_with_spaces(self):
        """Test password reset with password containing spaces"""
        data = {'new_password': 'New Password 123!', 'confirm_password': 'New Password 123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('message', response.data)

    def test_reset_password_missing_fields(self):
        """Test password reset with missing fields"""
        data = {'new_password': 'NewPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('confirm_password', response.data)

    def test_reset_password_empty_fields(self):
        """Test password reset with empty fields"""
        data = {'new_password': '', 'confirm_password': ''}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_password_invalid_data_types(self):
        """Test password reset with invalid data types"""
        data = {'new_password': 123, 'confirm_password': None}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class AccountDeactivationViewTestCase(APITestCase):
    def setUp(self):
        """Set up test data for account deactivation tests"""
        self.client = APIClient()
        self.user = User.objects.create_user(username='testuser@example.com', email='testuser@example.com', password='TestPassword123!', is_active=True)
        self.profile = Profile.objects.create(user=self.user, is_active=True)
        # Generate JWT token
        refresh = RefreshToken.for_user(self.user)
        self.access_token = str(refresh.access_token)
        # Set up API client with authentication
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.access_token}')
        self.url = reverse('account-deactivate')

    def test_account_deactivation_invalid_password(self):
        """Test account deactivation with incorrect password"""
        data = {'password': 'WrongPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)
        self.assertEqual(response.data['error'], 'Incorrect password. Please try again.')

    def test_account_deactivation_missing_password(self):
        """Test account deactivation with missing password"""
        data = {}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_account_deactivation_empty_password(self):
        """Test account deactivation with empty password"""
        data = {'password': ''}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('error', response.data)

    def test_account_deactivation_unauthenticated(self):
        """Test account deactivation without authentication"""
        self.client.credentials()  # Remove authentication
        data = {'password': 'TestPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_account_deactivation_profile_not_found(self):
        """Test account deactivation when profile doesn't exist"""
        # Delete the profile
        self.profile.delete()
        data = {'password': 'TestPassword123!'}
        response = self.client.post(self.url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn('error', response.data)
        self.assertEqual(response.data['error'], 'An error occurred during account deactivation. Please try again.')
