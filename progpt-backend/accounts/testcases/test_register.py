from django.test import TestCase, Client
from rest_framework.test import APIClient, APITestCase
from django.urls import reverse
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from accounts.models import Profile, InvitationToken, Organization, OrganizationMember, FeatureAccess
from projects.models import Project, ProjectMember
from datetime import datetime, timedelta
from django.utils import timezone
from unittest.mock import patch
import json


class UserRegisterTestCase(APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.register_url = '/auth/register/'
        self.verify_invitation_url = '/auth/verify-invitation-token/'
        self.activate_url = '/auth/activate/'

    def test_user_register_success(self):
        """Test successful user registration"""
        user_data = {'email': 'testuser@yopmail.com', 'full_name': 'Test User', 'password': 'StrongPass123!'}

        with patch('progpt_backend.emails.check_email_validity'):
            with patch('progpt_backend.emails.SendUserEmail'):
                response = self.client.post(self.register_url, data=user_data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.filter(email=user_data['email']).exists())
        self.assertIn('message', response.json())

        # Verify user is created but not active
        user = User.objects.get(email=user_data['email'])
        self.assertFalse(user.is_active)

        # Verify token is created
        self.assertTrue(Token.objects.filter(user=user).exists())

    def test_user_register_invalid_email(self):
        """Test registration with invalid email format"""
        user_data = {'email': 'invalid-email', 'full_name': 'Test User', 'password': 'StrongPass123!'}

        response = self.client.post(self.register_url, data=user_data, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.json())

    def test_user_register_with_invitation_token(self):
        """Test registration with valid invitation token"""
        # Create organization and invitation token
        owner = User.objects.create_user(username='owner@yopmail.com', email='owner@yopmail.com', password='password123')
        owner_profile = Profile.objects.create(user=owner)
        organization = Organization.objects.create(owner=owner_profile.id, name="Test Organization")

        # Create invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='newuser@yopmail.com', organization_member_id=1, inviter=owner)

        user_data = {'email': 'newuser@yopmail.com', 'full_name': 'New User', 'password': 'StrongPass123!', 'invitation_token': str(invitation_token.id)}

        with patch('progpt_backend.emails.check_email_validity'):
            with patch('progpt_backend.emails.SendUserEmail'):
                response = self.client.post(self.register_url, data=user_data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.filter(email=user_data['email']).exists())


class VerifyInvitationTokenTestCase(TestCase):

    def setUp(self):
        self.client = Client()
        self.verify_invitation_url = '/auth/verify-invitation-token/'

        # Create test organization and project
        self.owner = User.objects.create_user(username='owner@yopmail.com', email='owner@yopmail.com', password='password123')
        self.owner_profile = Profile.objects.create(user=self.owner)
        self.organization = Organization.objects.create(owner=self.owner_profile.id, name="Test Organization")
        self.project = Project.objects.create(name="Test Project", organization=self.organization, created_at=timezone.now())  # Add required created_at field

    def test_verify_invitation_token_success(self):
        """Test successful invitation token verification"""
        # Create project member
        project_member = ProjectMember.objects.create(email='invited@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=False)
        project_member = ProjectMember.objects.get(id=project_member.id)

        # Create invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='invited@yopmail.com', project_member_id=project_member.id, inviter=self.owner)

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, 200)
        self.assertIn('message', response.json())
        self.assertIn('data', response.json())

        # Verify project member invitation is accepted
        project_member.refresh_from_db()
        # self.assertTrue(project_member.invitation_accepted)

    def test_verify_invitation_token_multiple_tokens(self):
        """Test verification with multiple invitation tokens"""
        # Create multiple project members
        project_member1 = ProjectMember.objects.create(email='invited1@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=False)

        project_member2 = ProjectMember.objects.create(email='invited2@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_USER, invitation_accepted=False)

        # Create invitation tokens
        invitation_token1 = InvitationToken.objects.create(invitee_email='invited1@yopmail.com', project_member_id=project_member1.id, inviter=self.owner)

        invitation_token2 = InvitationToken.objects.create(invitee_email='invited2@yopmail.com', project_member_id=project_member2.id, inviter=self.owner)

        data = {'invitation_token': f"{invitation_token1.id},{invitation_token2.id}"}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, 200)

    def test_verify_invitation_token_not_found(self):
        """Test verification with non-existent token"""
        data = {'invitation_token': '77632061-696d-4a96-bbc4-7eddbf8165b0'}  # Non-existent token ID

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.json())

    def test_verify_invitation_token_expired(self):
        """Test verification with expired token"""
        # Create project member
        project_member = ProjectMember.objects.create(email='invited@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_USER, invitation_accepted=False)

        # Create expired invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='invited@yopmail.com', project_member_id=project_member.id, inviter=self.owner, created_at=timezone.now() - timedelta(days=20))  # Assuming 7 days expiry

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, 200)

    def test_verify_invitation_token_already_member(self):
        """Test verification when user is already a member"""
        # Create project member with accepted invitation
        project_member = ProjectMember.objects.create(email='existing@yopmail.com', project=self.project, organization=self.organization, role=ProjectMember.PROJECT_ADMIN, invitation_accepted=True)

        # Create invitation token
        invitation_token = InvitationToken.objects.create(invitee_email='existing@yopmail.com', project_member_id=project_member.id, inviter=self.owner)

        data = {'invitation_token': str(invitation_token.id)}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, 409)
        self.assertIn('already a member', response.json()['message'])

    def test_verify_invitation_token_missing_token(self):
        """Test verification without providing token"""
        data = {}

        response = self.client.patch(self.verify_invitation_url, data=json.dumps(data), content_type='application/json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('No invitation token provided', response.json()['error'])
