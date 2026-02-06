import pytest
from django.urls import reverse
from unittest.mock import patch
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from tests.shared.factories import (
    UserFactory,
    ProfileFactory,
    OrganizationMemberFactory,
    ProjectMemberFactory,
    PlansAndFeatureFactory,
    FeatureAccessFactory,
)
from projects.models import ProjectMember
from accounts.models import OrganizationMember, InvitationToken
from progpt_backend.enums import Platform, UserType


@pytest.mark.django_db
class TestProjectMembersAPI:
    @pytest.fixture(autouse=True)
    def setup(
        self,
        authenticated_client,
        user,
        profile,
        project,
        organization,
    ):
        self.client: APIClient = authenticated_client
        self.user = user
        self.profile = profile
        self.project = project
        self.organization = organization

        # Ensure owner plan exists (required by endpoints)
        plan = PlansAndFeatureFactory(name='premium', allowed_no_of_members=10)
        FeatureAccessFactory(profile_user=self.profile, plan_name=plan, allowed_no_of_members=10)

        # Mark organization owner
        self.organization.owner = self.profile.id
        self.organization.save()

        # Create additional users
        self.admin_user = UserFactory()
        self.member_user = UserFactory()
        self.outsider_user = UserFactory()

        self.admin_profile = ProfileFactory(user=self.admin_user)
        self.member_profile = ProfileFactory(user=self.member_user)
        self.outsider_profile = ProfileFactory(user=self.outsider_user)

        # Organization members
        OrganizationMemberFactory(
            organization=self.organization,
            user=self.profile,
            role=OrganizationMember.OWNER,
            invitation_accepted=True,
        )
        OrganizationMemberFactory(
            organization=self.organization,
            user=self.admin_profile,
            role=OrganizationMember.ADMIN,
            invitation_accepted=True,
        )
        OrganizationMemberFactory(
            organization=self.organization,
            user=self.member_profile,
            role=OrganizationMember.USER,
            invitation_accepted=True,
        )

        # Project members
        self.owner_pm = ProjectMemberFactory(
            project=self.project,
            organization=self.organization,
            user=self.profile,
            role=ProjectMember.ORG_OWNER,
            invitation_accepted=True,
        )
        self.admin_pm = ProjectMemberFactory(
            project=self.project,
            organization=self.organization,
            user=self.admin_profile,
            role=ProjectMember.ORG_ADMIN,
            invitation_accepted=True,
        )
        self.member_pm = ProjectMemberFactory(
            project=self.project,
            organization=self.organization,
            user=self.member_profile,
            role=ProjectMember.PROJECT_USER,
            invitation_accepted=True,
        )

        # URLs
        self.members_url = reverse(
            'projects:members-list',
            kwargs={'project_id': self.project.id},
        )
        self.delete_url = lambda member_id: reverse(
            'projects:delete_project_member',
            kwargs={
                'org_id': self.organization.id,
                'project_id': self.project.id,
                'member_id': member_id,
            },
        )
        self.add_member_url = reverse(
            'projects:add-member',
            kwargs={
                'organization_id': self.organization.id,
                'project_id': self.project.id,
            },
        )

    def _become(self, user):
        refresh = RefreshToken.for_user(user)
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        token = str(refresh.access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_get_members_list_authorized(self):
        resp = self.client.get(self.members_url)
        assert resp.status_code == status.HTTP_200_OK
        assert 'project_members' in resp.data
        assert 'non_project_members' in resp.data
        assert 'remaining_to_add_members' in resp.data
        assert 'available_members' in resp.data
        assert len(resp.data['project_members']) >= 3

    def test_get_members_list_unauthorized(self):
        self._become(self.outsider_user)
        resp = self.client.get(self.members_url)
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_patch_update_role_success(self):
        payload = {
            'member_id': self.member_pm.id,
            'role': ProjectMember.PROJECT_ADMIN,
        }
        resp = self.client.patch(self.members_url, payload, format='json')
        assert resp.status_code == status.HTTP_200_OK

    def test_patch_update_role_invalid_role(self):
        payload = {
            'member_id': self.member_pm.id,
            'role': 'invalid',
        }
        resp = self.client.patch(self.members_url, payload, format='json')
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_update_role_no_permission(self):
        self._become(self.member_user)
        payload = {
            'member_id': self.admin_pm.id,
            'role': ProjectMember.PROJECT_ADMIN,
        }
        resp = self.client.patch(self.members_url, payload, format='json')
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_delete_member_by_org_admin(self):
        self._become(self.admin_user)
        # Create a pending org member linked to an invitation
        pending = OrganizationMember.objects.create(
            organization=self.organization,
            user=None,
            email='pending@example.com',
            role=OrganizationMember.USER,
            invitation_accepted=False,
        )
        token = InvitationToken.objects.create(
            inviter=self.admin_user,
            organization_member_id=pending.id,
            project_member_id=self.member_pm.id,
            invitee_email=pending.email,
        )
        resp = self.client.delete(self.delete_url(self.member_pm.id))
        assert resp.status_code == status.HTTP_200_OK
        assert not InvitationToken.objects.filter(id=token.id).exists()
        assert not OrganizationMember.objects.filter(id=pending.id).exists()

    def test_delete_member_no_permission(self):
        self._become(self.outsider_user)
        resp = self.client.delete(self.delete_url(self.admin_pm.id))
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_delete_member_not_found(self):
        self._become(self.admin_user)
        resp = self.client.delete(self.delete_url(999999))
        assert resp.status_code in (
            status.HTTP_404_NOT_FOUND,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    @patch('projects.apis.project_members.SendUserEmail')
    def test_add_member_success(self, mock_send):
        payload = {
            'users': [{'email': 'newuser@example.com', 'name': ''}],
            'role': ProjectMember.PROJECT_USER,
        }
        resp = self.client.post(self.add_member_url, payload, format='json')
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data['successfully-added-members'] == 1
        assert len(resp.data['member_already_exist']) == 0
        mock_send.assert_called()

    @patch('projects.apis.project_members.SendUserEmail')
    def test_add_member_already_exists(self, mock_send):
        payload = {
            'users': [{'email': 'exists@example.com', 'name': ''}],
            'role': ProjectMember.PROJECT_USER,
        }
        first = self.client.post(self.add_member_url, payload, format='json')
        assert first.status_code == status.HTTP_200_OK
        resp = self.client.post(self.add_member_url, payload, format='json')
        assert resp.status_code == status.HTTP_200_OK
        assert len(resp.data['member_already_exist']) == 1

    def test_add_member_unauthorized(self):
        self._become(self.outsider_user)
        payload = {
            'users': [{'email': 'x@example.com', 'name': ''}],
            'role': ProjectMember.PROJECT_USER,
        }
        resp = self.client.post(self.add_member_url, payload, format='json')
        assert resp.status_code == status.HTTP_403_FORBIDDEN
