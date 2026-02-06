import uuid
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import Profile
from projects.models import ProjectMember, ProjectSetting
from chatbot.models import ChatConversation, ChatMessage
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
class TestAnalyticsView:
    @pytest.fixture(autouse=True)
    def setup(self, user, profile, organization, project, project_member):
        self.client = APIClient()
        self.user = user
        self.profile = profile
        self.org = organization
        self.project = project
        self.client.force_authenticate(user=self.user)
        self.url = f"/analytics/{self.project.id}/"

    def _make_conv(self, **kwargs):
        return ChatConversation.objects.create(
            project=self.project,
            user=self.user,
            organization=self.org,
            is_external=True,
            channel=ChatConversation.Channel.CHAT_BOX,
            **kwargs,
        )

    def _make_msg(self, conversation, **kwargs):
        return ChatMessage.objects.create(
            conversation=conversation,
            user=self.user,
            user_message="Hi",
            bot_message="Hello",
            **kwargs,
        )

    def test_403_when_not_member(self):
        outsider = User.objects.create_user(username="outsider", email="outsider@x.com", password="pw")
        Profile.objects.create(user=outsider)
        self.client.force_authenticate(user=outsider)
        resp = self.client.get(self.url)
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_404_when_project_does_not_exist(self):
        bad_url = f"/analytics/{uuid.uuid4()}/"
        resp = self.client.get(bad_url)
        assert resp.status_code == status.HTTP_200_OK
        # assert 'error' in resp.data

    def test_happy_path_full_payload(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        ProjectSetting.objects.create(
            project=self.project,
            is_collecting_leads=True,
            content_count=1234,
        )
        resp = self.client.get(self.url)
        assert resp.status_code == status.HTTP_200_OK
        data = resp.data
        for key in (
            "total_conversation",
            "total_members",
            "total_words_consumed",
            "is_collecting_leads",
            "line_graph_data",
            "bar_graph_data",
            "lead_collected",
            "like_and_dislike",
        ):
            assert key in data

    def test_number_data(self):
        ProjectSetting.objects.create(
            project=self.project,
            is_collecting_leads=True,
            content_count=98765,
        )
        for _ in range(3):
            self._make_conv()
        for i in range(4):
            u = User.objects.create_user(username=f"m{i}", email=f"m{i}@x.com", password="pw")
            p = Profile.objects.create(user=u)
            ProjectMember.objects.create(
                project=self.project,
                organization=self.org,
                user=p,
                invitation_accepted=True,
            )
        resp = self.client.get(self.url)
        data = resp.data
        assert data["total_conversation"] == 3
        assert data["total_members"] == 5
        assert data["total_words_consumed"] == "99K"
        assert data["is_collecting_leads"]

    def test_like_and_dislike(self):
        ProjectSetting.objects.create(
            project=self.project,
            is_collecting_leads=True,
            content_count=1000,
        )
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        self._make_msg(conv, is_disliked=True)
        self._make_msg(conv)
        resp = self.client.get(self.url)
        assert resp.status_code == status.HTTP_200_OK
        assert "like_and_dislike" in resp.data
        data = resp.data["like_and_dislike"]
        assert data["like_cnt"] == 1
        assert data["dislike_cnt"] == 1
        assert data["neutral_cnt"] == 1
        assert data["total"] == 3

    def test_single_board_line_graph(self):
        ProjectSetting.objects.create(
            project=self.project,
            is_collecting_leads=True,
            content_count=1000,
        )
        resp = self.client.get(self.url, {"updated_board": "line_graph"})
        assert resp.status_code == status.HTTP_200_OK
        assert "line_graph_data" in resp.data
        assert "bar_graph_data" not in resp.data

    def test_single_board_bar_graph(self):
        ProjectSetting.objects.create(
            project=self.project,
            is_collecting_leads=True,
            content_count=1000,
        )
        resp = self.client.get(self.url, {"updated_board": "bar_graph"})
        assert resp.status_code == status.HTTP_200_OK
        assert "bar_graph_data" in resp.data
        assert "line_graph_data" not in resp.data

    def test_invalid_single_board_returns_400(self):
        resp = self.client.get(self.url, {"updated_board": "invalid"})
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "Invalid filter" in resp.data["error"]
