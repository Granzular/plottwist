import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Workspace, WorkspaceAssistantConversation


class WorkspaceAssistantIsolationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="assistant-owner", email="owner@example.com", password="test-password")
        self.other = User.objects.create_user(username="assistant-other", email="other@example.com", password="test-password")
        self.workspace = Workspace.objects.create(user=self.owner, name="Owner workspace", matlab_code="x = 1;")
        self.conversation = WorkspaceAssistantConversation.objects.create(workspace=self.workspace)
        self.conversation_url = reverse("core:workspace_assistant_conversation", args=[self.workspace.pk])

    def test_response_and_solution_metadata_are_both_persisted(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_workspace_id"] = self.workspace.pk
        session.save()
        response_data = {
            "matlab_code": "x = 1;",
            "explanation": "This is the complete assistant explanation.",
            "notes": ["A supplementary note."],
        }
        payload = {
            "role": "assistant",
            "content": response_data["explanation"],
            "metadata": {"response": response_data, "solution": response_data},
        }

        response = self.client.post(
            self.conversation_url,
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        stored = response.json()["message"]
        self.assertEqual(stored["content"], response_data["explanation"])
        self.assertEqual(stored["metadata"]["response"], response_data)
        self.assertEqual(stored["metadata"]["solution"], response_data)

    def test_conceptual_only_response_metadata_is_persisted(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_workspace_id"] = self.workspace.pk
        session.save()
        response_data = {
            "matlab_code": "",
            "explanation": "A conceptual explanation without generated code.",
            "notes": [],
        }
        payload = {
            "role": "assistant",
            "content": response_data["explanation"],
            "metadata": {"response": response_data},
        }

        response = self.client.post(
            self.conversation_url,
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["message"]["metadata"]["response"], response_data)

    def test_another_account_cannot_list_or_open_conversation(self):
        self.client.force_login(self.other)

        history = self.client.get(reverse("core:assistant_conversation_history"))
        detail = self.client.get(
            reverse("core:assistant_conversation_detail", args=[self.conversation.pk])
        )
        workspace_conversation = self.client.get(self.conversation_url)

        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["conversations"], [])
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(workspace_conversation.status_code, 404)
