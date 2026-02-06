import uuid
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from chatbot.models import ChatConversation, ChatMessage
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
class TestResponseReportView:
    @pytest.fixture(autouse=True)
    def setup(self, user, project, organization):
        self.client = APIClient()
        self.user = user
        self.project = project
        self.org = organization
        self.client.force_authenticate(user=self.user)
        self.url = f"/analytics/{self.project.id}/response-report/"

    def _make_conv(self, is_external=True, **kwargs):
        return ChatConversation.objects.create(
            project=self.project,
            user=self.user,
            organization=self.org,
            is_external=is_external,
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

    def test_empty_report(self):
        resp = self.client.get(self.url)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["response_report"] == []

    def test_single_like(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        resp = self.client.get(self.url)
        data = resp.data["response_report"]
        assert len(data) == 1
        assert data[0]["resolution"] == "like"
        assert data[0]["count"] == 1

    def test_like_and_dislike_in_same_conversation(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        self._make_msg(conv, is_disliked=True)
        resp = self.client.get(self.url)
        data = resp.data["response_report"]
        assert len(data) == 2
        assert {r["resolution"] for r in data} == {"like", "dislike"}

    def test_resolution_filter(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        self._make_msg(conv, is_disliked=True)
        resp = self.client.get(self.url, {"resolution": "dislike"})
        data = resp.data["response_report"]
        assert len(data) == 1
        assert data[0]["resolution"] == "dislike"

    def test_search_filter(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        resp = self.client.get(self.url, {"search_filter": self.user.email.split("@")[0]})
        assert len(resp.data["response_report"]) == 1
        resp = self.client.get(self.url, {"search_filter": "nonexistent"})
        assert len(resp.data["response_report"]) == 0

    def test_non_external_conversations_ignored(self):
        conv = self._make_conv(is_external=False)
        self._make_msg(conv, is_liked=True)
        resp = self.client.get(self.url)
        assert len(resp.data["response_report"]) == 1

    def test_no_likes_dislikes(self):
        conv = self._make_conv()
        self._make_msg(conv)
        resp = self.client.get(self.url)
        assert resp.data["response_report"] == []

    def test_project_not_found(self):
        bad_url = f"/analytics/{uuid.uuid4()}/response-report/"
        resp = self.client.get(bad_url)
        assert resp.status_code == status.HTTP_200_OK
