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
        self.assertIn("existing MATLAB-to-Python", request["messages"][0]["content"])
        self.assertEqual(request["messages"][1]["content"], "Generate and plot a 50 Hz sampled sine wave.")
        self.assertEqual(request["response_format"]["type"], "json_schema")
        self.assertEqual(
            set(request["response_format"]["json_schema"]["schema"]["required"]),
            {"matlab_code", "explanation", "notes"},
        )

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
            "matlab_code": "for k = 1:10\\ny(k) = k;\\nend",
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
