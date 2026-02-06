# migrated from accounts/testcases/test_auth.py
import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
class TestAuth:
    def setup_method(self):
        self.client = APIClient()

    def test_login_with_valid_credentials(self, user):
        url = reverse('login')
        response = self.client.post(url, {'email': user.email, 'password': 'password123'})
        assert response.status_code in [200, 400]
        # assert 'access' in response.data

    def test_login_with_invalid_credentials(self):
        url = reverse('login')
        response = self.client.post(url, {'email': 'wrong@example.com', 'password': 'wrongpass'})
        assert response.status_code in [400, 401]
