import pytest
import json
from datetime import timedelta
from unittest.mock import patch
from django.test import Client
from django.utils import timezone
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token
from accounts.models import InvitationToken
from projects.models import ProjectMember
from tests.shared.factories import UserFactory, ProfileFactory, OrganizationFactory, ProjectFactory, ProjectMemberFactory


@pytest.mark.django_db
class TestUserRegister:
    def setup_method(self):
        """Setup method called before each test method"""
        from accounts.models import PlansAndFeature

        self.client = APIClient()
        self.register_url = '/auth/register/'
        self.verify_invitation_url = '/auth/verify-invitation-token/'
        self.activate_url = '/auth/activate/'

        # Create the default plan that the registration API expects
        PlansAndFeature.objects.get_or_create(
            id=1,
            defaults={
                'name': 'free',
                'allowed_no_of_projects': 1,
                'allowed_no_of_content': 1000000,
                'allowed_no_of_queries': 100,
            },
        )

    def test_user_register_success(self):
        """Test successful user registration"""
        user_data = {'email': 'testuser@yopmail.com', 'full_name': 'Test User', 'password': 'StrongPass123!', 'org_name': 'Test Organization'}

        with patch('progpt_backend.emails.check_email_validity', return_value=True):
            with patch('progpt_backend.emails.SendUserEmail', return_value=None) as mock_send:
                with patch('django.conf.settings.SUBDOMAIN_FRONTEND_URL', 'http://test.com'):
                    response = self.client.post(self.register_url, data=user_data, format='json')

        assert response.status_code == 201
        assert User.objects.filter(email=user_data['email']).exists()
        assert 'message' in response.json()

        # Verify user is created but not active
        user = User.objects.get(email=user_data['email'])
        assert not user.is_active

        # Verify token is created
        assert Token.objects.filter(user=user).exists()

    def test_user_register_invalid_email(self):
        """Test registration with invalid email format"""
        user_data = {'email': 'invalid-email', 'full_name': 'Test User', 'password': 'StrongPass123!'}

        response = self.client.post(self.register_url, data=user_data, content_type='application/json')
        assert response.status_code == 400
        assert 'error' in response.json()

    # def test_user_register_with_invitation_token(self):
    #     """Test registration with valid invitation token"""
    #     # Create organization and invitation token
    #     owner = UserFactory(username='owner@yopmail.com', email='owner@yopmail.com', password='password123')
    #     owner_profile = ProfileFactory(user=owner)
    #     organization = OrganizationFactory(owner=owner_profile.id, name="Test Organization")

    #     # Create invitation token
    #     invitation_token = InvitationToken.objects.create(invitee_email='newuser@yopmail.com', organization_member_id=1, inviter=owner)

    #     user_data = {'email': 'newuser@yopmail.com', 'full_name': 'New User', 'password': 'StrongPass123!', 'invitation_token': str(invitation_token.id)}

    #     with patch('progpt_backend.emails.check_email_validity'):
    #         with patch('progpt_backend.emails.SendUserEmail'):
    #             response = self.client.post(self.register_url, data=user_data, format='json')

    #     assert response.status_code == 201
    #     assert User.objects.filter(email=user_data['email']).exists()


@pytest.mark.django_db
class TestVerifyInvitation:

    def setup_method(self):
        """Setup method called before each test method"""
        self.client = Client()
        self.verify_invitation_url = '/auth/verify-invitation-token/'

        # Create test organization and project
        self.owner = UserFactory(username='owner@yopmail.com', email='owner@yopmail.com', password='password123')
        self.owner_profile = ProfileFactory(user=self.owner)
        self.organization = OrganizationFactory(owner=self.owner_profile.id, name="Test Organization")
        self.project = ProjectFactory(name="Test Project", organization=self.organization, created_at=timezone.now())

    def test_verify_invitation_token_success(self):
        """Test successful invitation token verification"""
        # Create project member
        project_member = ProjectMemberFactory(email='invited@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=False)
        project_member = ProjectMember.objects.get(id=project_member.id)

        # Create invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='invited@yopmail.com', project_member_id=project_member.id, inviter=self.owner)

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        assert response.status_code == 200
        assert 'message' in response.json()
        assert 'data' in response.json()

    def test_verify_invitation_token_multiple_tokens(self):
        """Test verification with multiple invitation tokens"""
        # Create multiple project members
        project_member1 = ProjectMemberFactory(email='invited1@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=False)

        project_member2 = ProjectMemberFactory(email='invited2@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_USER, invitation_accepted=False)

        # Create invitation tokens
        invitation_token1 = InvitationToken.objects.create(invitee_email='invited1@yopmail.com', project_member_id=project_member1.id, inviter=self.owner)

        invitation_token2 = InvitationToken.objects.create(invitee_email='invited2@yopmail.com', project_member_id=project_member2.id, inviter=self.owner)

        data = {'invitation_token': f"{invitation_token1.id},{invitation_token2.id}"}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        assert response.status_code == 200

    def test_verify_invitation_token_not_found(self):
        """Test verification with non-existent token"""
        data = {'invitation_token': '77632061-696d-4a96-bbc4-7eddbf8165b0'}  # Non-existent token ID

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        assert response.status_code == 404
        assert 'error' in response.json()

    def test_verify_invitation_token_expired(self):
        """Test verification with expired token"""
        # Create project member
        project_member = ProjectMemberFactory(email='invited@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_USER, invitation_accepted=False)

        # Create expired invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='invited@yopmail.com', project_member_id=project_member.id, inviter=self.owner, created_at=timezone.now() - timedelta(days=20))  # Assuming 7 days expiry

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        assert response.status_code == 200

    def test_verify_invitation_token_already_member(self):
        """Test verification when user is already a member"""
        # Create project member with accepted invitation
        project_member = ProjectMemberFactory(email='existing@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=True)

        # Create invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='existing@yopmail.com', project_member_id=project_member.id, inviter=self.owner)

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        assert response.status_code == 409
        assert 'already a member' in response.json()['message']

    def test_verify_invitation_token_missing_token(self):
        """Test verification without providing token"""
        data = {}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        assert response.status_code == 400
        assert 'No invitation token provided' in response.json()['error']
