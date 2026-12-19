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


    def test_saved_workspace_turn_persists_both_messages_and_uses_database_context(self):
        from unittest.mock import patch

        self.client.force_login(self.owner)
        session = self.client.session
        session["active_workspace_id"] = self.workspace.pk
        session.save()
        self.conversation.messages.create(
            role="user", content="Explain sampling.", metadata={}
        )
        self.conversation.messages.create(
            role="assistant",
            content="Sampling converts a continuous signal to discrete values.",
            metadata={"response": {
                "matlab_code": "",
                "explanation": "Sampling converts a continuous signal to discrete values.",
                "notes": [],
            }},
        )
        url = reverse("core:workspace_assistant_turn", args=[self.workspace.pk])
        generated = {
            "success": True,
            "matlab_code": "x = 1;",
            "explanation": "This is the generated response.",
            "notes": ["Check the sampling frequency."],
        }

        with patch("core.ai_assistant_views.generate_dsp_solution", return_value=generated) as generate:
            response = self.client.post(
                url,
                data=json.dumps({"question": "Now explain aliasing."}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["user_message"]["content"], "Now explain aliasing.")
        self.assertEqual(payload["assistant_message"]["content"], generated["explanation"])
        self.assertEqual(payload["assistant_message"]["metadata"]["response"]["matlab_code"], "x = 1;")
        self.assertEqual(payload["assistant_message"]["metadata"]["solution"]["matlab_code"], "x = 1;")
        self.assertEqual(generate.call_args.args[0], "Now explain aliasing.")
        self.assertEqual(generate.call_args.args[1], [
            {"role": "user", "content": "Explain sampling."},
            {"role": "assistant", "content": "Sampling converts a continuous signal to discrete values."},
        ])
        self.assertEqual(self.conversation.messages.count(), 4)

        # A fresh page load reads the completed turn from the server, without
        # replaying either message from browser storage.
        restored = self.client.get(self.conversation_url)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(
            [message["content"] for message in restored.json()["messages"][-2:]],
            ["Now explain aliasing.", "This is the generated response."],
        )

    def test_failed_generation_keeps_the_user_question_in_history(self):
        from unittest.mock import patch

        self.client.force_login(self.owner)
        session = self.client.session
        session["active_workspace_id"] = self.workspace.pk
        session.save()
        url = reverse("core:workspace_assistant_turn", args=[self.workspace.pk])

        with patch("core.ai_assistant_views.generate_dsp_solution", return_value={
            "success": False, "error": "The provider is unavailable."
        }):
            response = self.client.post(
                url,
                data=json.dumps({"question": "Explain convolution."}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["user_message"]["content"], "Explain convolution.")
        self.assertEqual(self.conversation.messages.count(), 1)
        self.assertEqual(self.conversation.messages.first().role, "user")

    def test_saved_workspace_turn_requires_active_workspace(self):
        self.client.force_login(self.owner)
        url = reverse("core:workspace_assistant_turn", args=[self.workspace.pk])

        response = self.client.post(
            url,
            data=json.dumps({"question": "Explain convolution."}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.conversation.messages.count(), 0)
