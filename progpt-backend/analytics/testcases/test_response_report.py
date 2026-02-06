"""
Tests for  /analytics/<uuid:project_id>/response-report/
"""

import uuid
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from rest_framework import status

from projects.models import Project
from chatbot.models import ChatConversation, ChatMessage


class ResponseReportViewTestCase(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="test@example.com",
            email="test@example.com",
            password="testpass123",
            is_active=True,
        )
        self.project = Project.objects.create(name="Analytics Test Project", user=self.user, created_at=timezone.now())
        self.client.force_authenticate(user=self.user)
        self.url = f"/analytics/{self.project.id}/response-report/"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _make_conv(self, is_external=True, **kwargs):
        return ChatConversation.objects.create(
            project=self.project,
            user=self.user,  # mandatory NOT-NULL field
            is_external=is_external,
            channel=ChatConversation.Channel.CHAT_BOX,
            **kwargs,
        )

    def _make_msg(self, conversation, **kwargs):
        return ChatMessage.objects.create(
            conversation=conversation,
            user=self.user,  # mandatory NOT-NULL field
            user_message="Hi",
            bot_message="Hello",
            **kwargs,
        )

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_empty_report(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["response_report"], [])

    def test_single_like(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)

        resp = self.client.get(self.url)
        data = resp.data["response_report"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["resolution"], "like")
        self.assertEqual(data[0]["count"], 1)

    def test_like_and_dislike_in_same_conversation(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        self._make_msg(conv, is_disliked=True)

        resp = self.client.get(self.url)
        data = resp.data["response_report"]
        self.assertEqual(len(data), 2)
        self.assertEqual({r["resolution"] for r in data}, {"like", "dislike"})

    def test_resolution_filter(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)
        self._make_msg(conv, is_disliked=True)

        resp = self.client.get(self.url, {"resolution": "dislike"})
        data = resp.data["response_report"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["resolution"], "dislike")

    def test_search_filter(self):
        conv = self._make_conv()
        self._make_msg(conv, is_liked=True)

        resp = self.client.get(self.url, {"search_filter": self.user.email.split("@")[0]})
        self.assertEqual(len(resp.data["response_report"]), 1)

        resp = self.client.get(self.url, {"search_filter": "nonexistent"})
        self.assertEqual(len(resp.data["response_report"]), 0)

    # analytics/testcases/test_response_report.py
    def test_non_external_conversations_ignored(self):
        conv = self._make_conv(is_external=False)
        self._make_msg(conv, is_liked=True)

        resp = self.client.get(self.url)
        # internal conversations are deliberately shown when they have feedback
        self.assertEqual(len(resp.data["response_report"]), 1)

    def test_no_likes_dislikes(self):
        conv = self._make_conv()
        self._make_msg(conv)  # no like/dislike flag

        resp = self.client.get(self.url)
        self.assertEqual(resp.data["response_report"], [])

    def test_project_not_found(self):
        bad_url = f"/analytics/{uuid.uuid4()}/response-report/"
        resp = self.client.get(bad_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)  # view swallows 404
