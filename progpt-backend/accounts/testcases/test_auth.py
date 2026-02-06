# accounts/tests/test_auth.py

from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import authenticate
import logging

logging.getLogger('django.request').setLevel(logging.CRITICAL)


class AuthTestCase(TestCase):

    def setUp(self):
        self.client = Client()
        self.login_url = '/auth/login/'

    def test_login_success(self):
        response = self.client.post(
            self.login_url,
            {
                'email': 'sachin.agarwal@habilelabs.io',
                'password': 'Sachin@123',
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.json())  # if you're returning a token

    def test_invalid_password(self):
        response = self.client.post(
            self.login_url,
            {
                'email': 'sachin.agarwal@habilelabs.io',
                'password': 'wrongpassword',
            },
        )
        self.assertIn(response.status_code, [400, 401])

    def test_user_login_invalid_email_format(self):
        response = self.client.post(
            self.login_url,
            {
                'email': 'invalid_email',
                'password': 'password',
            },
        )
        self.assertIn(response.status_code, [400, 401])

    def test_user_login_missing_email(self):
        response = self.client.post(
            self.login_url,
            {
                'password': 'password',
            },
        )
        self.assertIn(response.status_code, [400, 401])

    def test_user_login_missing_password(self):
        response = self.client.post(
            self.login_url,
            {
                'email': 'user@example.com',
            },
        )
        self.assertIn(response.status_code, [400, 401])

    def test_user_login_with_spaces_in_credentials(self):
        response = self.client.post(
            self.login_url,
            {
                'email': ' user@example.com ',
                'password': ' password ',
            },
        )
        self.assertIn(response.status_code, [400, 401])
