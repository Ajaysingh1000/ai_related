from django.urls import reverse
import pytest
from rest_framework import status


@pytest.mark.django_db
class TestProfileSecurity:
    @pytest.fixture(autouse=True)
    def setup(self, user, profile, organization, project, project_member, authenticated_client):
        self.client = authenticated_client
        self.user = user
        self.profile = profile
        self.organization = organization
        self.project = project
        self.project_member = project_member
        self.url = reverse("profile_security")

    def test_update_password_success(self):
        payload = {"old_password": "password123", "new_password": "new_secure_password123", "confirm_password": "new_secure_password123"}
        response = self.client.post(self.url, data=payload)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["success"] == "Updated successfully"

    def test_profile_security_invalid_old_password(self):
        """Test password change with incorrect old password"""
        data = {'old_password': 'WrongPassword123!', 'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_profile_security_password_mismatch(self):
        """Test password change with mismatched new and confirm passwords"""
        data = {'old_password': 'OldPassword123!', 'new_password': 'NewPassword123!', 'confirm_password': 'DifferentPassword123!'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_profile_security_invalid_data(self):
        """Test password change with invalid data"""
        data = {'old_password': '', 'new_password': '', 'confirm_password': ''}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data

    def test_profile_security_missing_fields(self):
        """Test password change with missing required fields"""
        data = {'old_password': 'OldPassword123!'}
        response = self.client.post(self.url, data, format='json')
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'error' in response.data
