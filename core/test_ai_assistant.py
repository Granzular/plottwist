import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import User


@override_settings(
    GROQ_API_KEY="test-api-key",
    GROQ_MODEL="test-model",
    GROQ_TIMEOUT_SECONDS="12.5",
    GROQ_MAX_COMPLETION_TOKENS="4096",
    GROQ_RESPONSE_FORMAT="json_schema",
)
class AIAssistantTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="assistant-user", email="assistant@example.com", password="test-password-123",
        )
        self.client.force_login(self.user)
        self.url = reverse("core:ai_assistant_generate")
        self.groq_patch = patch("core.ai_assistant.Groq")
        self.groq = self.groq_patch.start()
        self.addCleanup(self.groq_patch.stop)
        self.create = self.groq.return_value.__enter__.return_value.chat.completions.create

    def respond(self, payload, finish_reason="stop"):
        self.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=json.dumps(payload)),
            )],
        )

    def test_authenticated_request_generates_structured_matlab_solution(self):
        payload = {
            "matlab_code": "% Generate a sampled sine wave\nfs = 1000;\nt = 0:1/fs:0.1;\nx = sin(2*pi*50*t);\nplot(t,x);",
            "explanation": "The script samples a 50 Hz sine wave and plots it against time.",
            "notes": ["The sampling frequency is 1 kHz.", "The time vector includes its endpoint."],
        }
        self.respond(payload)

        response = self.client.post(
            self.url, data=json.dumps({"question": "Generate and plot a 50 Hz sampled sine wave."}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), payload)
        self.assertIn("no-store", response["Cache-Control"])
        self.groq.assert_called_once_with(api_key="test-api-key", timeout=12.5, max_retries=0)
        request = self.create.call_args.kwargs
        self.assertEqual(request["model"], "test-model")
        self.assertEqual(request["temperature"], 0)
        self.assertEqual(request["max_completion_tokens"], 4096)
        self.assertEqual(request["messages"][0]["role"], "system")
        self.assertIn("Answer the actual request", request["messages"][0]["content"])
        self.assertIn("MATLAB CODE CAPABILITY BOUNDARY", request["messages"][0]["content"])
        self.assertEqual(request["messages"][1]["content"], "Generate and plot a 50 Hz sampled sine wave.")
        self.assertEqual(request["response_format"]["type"], "json_schema")
        self.assertEqual(
            set(request["response_format"]["json_schema"]["schema"]["required"]),
            {"matlab_code", "explanation", "notes"},
        )

    def test_conceptual_question_returns_explanation_without_forcing_code(self):
        payload = {
            "matlab_code": "",
            "explanation": "readmatrix returns numeric data as an array. readtable imports tabular data and preserves column names and mixed types.",
            "notes": ["Use readmatrix for homogeneous numeric data.", "Use readtable when column names or mixed data types matter."],
        }
        self.respond(payload)
        response = self.client.post(
            self.url, data=json.dumps({"question": "Compare readmatrix and readtable."}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), payload)
        self.assertEqual(self.create.call_args.kwargs["response_format"]["json_schema"]["schema"]["required"],
                         ["matlab_code", "explanation", "notes"])

    def test_mixed_request_can_return_code_and_explanation_together(self):
        payload = {
            "matlab_code": "x = data(:,1);\nplot(x);",
            "explanation": "The script selects and plots the first column from an existing numeric matrix. CSV import is outside the supported execution subset; handle missing values explicitly before plotting.",
            "notes": ["File-reading support depends on the Plottwist execution contract."],
        }
        self.respond(payload)
        response = self.client.post(
            self.url, data=json.dumps({"question": "Assuming CSV data is already loaded, plot its first column and explain how missing values should be handled."}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), payload)

    def test_follow_up_generation_receives_recent_conversation_context(self):
        self.respond({"matlab_code": "y = conv(x, h);", "explanation": "Convolution.", "notes": []})
        response = self.client.post(
            self.url,
            data=json.dumps({
                "question": "Now explain the output length.",
                "history": [
                    {"role": "user", "content": "Explain discrete convolution."},
                    {"role": "assistant", "content": "It combines two sequences."},
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        messages = self.create.call_args.kwargs["messages"]
        self.assertEqual(messages[1]["content"], "Explain discrete convolution.")
        self.assertEqual(messages[2]["content"], "It combines two sequences.")
        self.assertEqual(messages[3]["content"], "Now explain the output length.")

    def test_generation_requires_authentication(self):
        self.client.logout()
        response = self.client.post(
            self.url, data=json.dumps({"question": "Design a low-pass filter."}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 302)
        self.groq.assert_not_called()

    def test_invalid_and_oversized_questions_do_not_call_provider(self):
        for payload, expected_status in (
            ({}, 400),
            ({"question": " "}, 400),
            ({"question": "x" * 8001}, 413),
            ({"question": "question", "extra": "field"}, 400),
            ({"question": "valid", "history": [{"role": "user", "content": "x" * 8001}]}, 400),
        ):
            with self.subTest(expected_status=expected_status):
                response = self.client.post(self.url, data=json.dumps(payload), content_type="application/json")
                self.assertEqual(response.status_code, expected_status)
        self.groq.assert_not_called()

    def test_malformed_provider_payload_is_rejected(self):
        self.respond({"matlab_code": "x = 1;", "explanation": "A solution.", "notes": [], "extra": "field"})
        response = self.client.post(
            self.url, data=json.dumps({"question": "Generate a signal."}), content_type="application/json",
        )
        self.assertEqual(response.status_code, 502)
        self.assertIn("unexpected response format", response.json()["error"])

    def test_provider_never_receives_untrusted_browser_user_id(self):
        self.respond({"matlab_code": "x = 1;", "explanation": "A scalar assignment.", "notes": []})
        self.client.post(
            self.url, data=json.dumps({"question": "x = 1;", "user_id": 999}),
            content_type="application/json",
        )
        self.groq.assert_not_called()


    def test_generated_control_flow_is_not_returned_as_supported_code(self):
        self.respond({
            "matlab_code": "for k = 1:10\ny(k) = k;\nend",
            "explanation": "This loop generates a sequence.",
            "notes": [],
        })
        response = self.client.post(
            self.url, data=json.dumps({"question": "Generate a sequence using a loop."}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["matlab_code"], "")
        self.assertIn("outside Plottwist", response.json()["explanation"])



class WorkspaceAssistantConversationTests(TestCase):
    def setUp(self):
        from .models import Workspace
        self.user = User.objects.create_user(username="conversation-user", email="conversation@example.com", password="test-password-123")
        self.other_user = User.objects.create_user(username="other-conversation-user", email="other-conversation@example.com", password="test-password-123")
        self.workspace = Workspace.objects.create(user=self.user, name="DSP workspace", matlab_code="x = 1;", python_code="x = 1")
        self.url = reverse("core:workspace_assistant_conversation", args=[self.workspace.pk])
        self.client.force_login(self.user)
        session = self.client.session
        session["active_workspace_id"] = self.workspace.pk
        session.save()

    def post_message(self, role, content, metadata=None, reply_to=None):
        payload = {"role": role, "content": content, "metadata": metadata or {}}
        if reply_to is not None:
            payload["reply_to"] = reply_to
        return self.client.post(self.url, data=json.dumps(payload), content_type="application/json")

    def test_messages_are_appended_and_returned_in_order(self):
        from .models import WorkspaceAssistantConversation, WorkspaceAssistantMessage
        self.assertEqual(self.post_message("user", "Explain convolution.").status_code, 201)
        solution = {"matlab_code": "y = conv(x, h);", "explanation": "Convolution combines sequences.", "notes": []}
        self.assertEqual(self.post_message("assistant", solution["explanation"], {"solution": solution}).status_code, 201)
        restored = self.client.get(self.url)
        self.assertEqual([item["role"] for item in restored.json()["messages"]], ["user", "assistant"])
        self.assertEqual(WorkspaceAssistantConversation.objects.count(), 1)
        self.assertEqual(WorkspaceAssistantMessage.objects.count(), 2)

    def test_regeneration_links_to_previous_assistant_message(self):
        from .models import WorkspaceAssistantMessage
        first = self.post_message("assistant", "First answer.")
        first_id = first.json()["message"]["id"]
        second = self.post_message("assistant", "Regenerated answer.", reply_to=first_id)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(WorkspaceAssistantMessage.objects.get(pk=second.json()["message"]["id"]).reply_to_id, first_id)

    def test_history_lists_only_the_current_users_workspaces(self):
        from .models import Workspace, WorkspaceAssistantConversation, WorkspaceAssistantMessage
        own_conversation = WorkspaceAssistantConversation.objects.create(workspace=self.workspace)
        WorkspaceAssistantMessage.objects.create(conversation=own_conversation, role="user", content="Own question")
        other = Workspace.objects.create(user=self.other_user, name="Private", matlab_code="x=2;")
        WorkspaceAssistantConversation.objects.create(workspace=other)
        response = self.client.get(reverse("core:assistant_conversation_history"))
        self.assertEqual([item["workspace_name"] for item in response.json()["conversations"]], ["DSP workspace"])

    def test_historical_detail_is_read_only_and_owner_scoped(self):
        from .models import WorkspaceAssistantConversation, WorkspaceAssistantMessage
        conversation = WorkspaceAssistantConversation.objects.create(workspace=self.workspace)
        WorkspaceAssistantMessage.objects.create(conversation=conversation, role="user", content="Question")
        url = reverse("core:assistant_conversation_detail", args=[conversation.pk])
        self.assertTrue(self.client.get(url).json()["read_only"])
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_message_writes_require_the_workspace_to_be_active(self):
        session = self.client.session
        session.pop("active_workspace_id", None)
        session.save()
        self.assertEqual(self.post_message("user", "Not loaded").status_code, 409)

    def test_workspace_conversation_api_enforces_ownership(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.post_message("user", "Private question").status_code, 404)

    def test_invalid_messages_and_cross_conversation_reply_targets_are_rejected(self):
        from .models import Workspace, WorkspaceAssistantConversation, WorkspaceAssistantMessage
        self.assertEqual(self.post_message("system", "Invalid role").status_code, 400)
        self.assertEqual(self.post_message("user", "x" * 32001).status_code, 400)
        other = Workspace.objects.create(user=self.user, name="Other", matlab_code="y=2;")
        conversation = WorkspaceAssistantConversation.objects.create(workspace=other)
        target = WorkspaceAssistantMessage.objects.create(conversation=conversation, role="assistant", content="Other answer")
        self.assertEqual(self.post_message("assistant", "Invalid reply", reply_to=target.pk).status_code, 400)

    def test_workspace_deletion_cascades_conversation_and_messages(self):
        from .models import WorkspaceAssistantConversation, WorkspaceAssistantMessage
        conversation = WorkspaceAssistantConversation.objects.create(workspace=self.workspace)
        WorkspaceAssistantMessage.objects.create(conversation=conversation, role="user", content="Question")
        self.workspace.delete()
        self.assertFalse(WorkspaceAssistantConversation.objects.exists())
        self.assertFalse(WorkspaceAssistantMessage.objects.exists())
