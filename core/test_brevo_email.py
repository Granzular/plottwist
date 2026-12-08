import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from io import BytesIO

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from .brevo_email import BrevoAPIError, send_via_brevo_api


@override_settings(
    BREVO_API_KEY="test-brevo-api-key",
    BREVO_SENDER_NAME="Plottwist",
    DEFAULT_FROM_EMAIL="Plottwist <verified@example.com>",
)
class BrevoEmailGatewayTests(SimpleTestCase):
    @patch("core.brevo_email.urlopen")
    def test_sends_html_and_plain_text_through_brevo_api(self, urlopen):
        response = MagicMock()
        response.status = 201
        urlopen.return_value.__enter__.return_value = response

        sent = send_via_brevo_api(
            subject="Verify your Plottwist email",
            text_body="Your code is 123456.",
            html_body="<p>Your code is 123456.</p>",
            recipient="person@example.com",
        )

        self.assertEqual(sent, 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Api-key"), "test-brevo-api-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["sender"], {"name": "Plottwist", "email": "verified@example.com"})
        self.assertEqual(payload["to"], [{"email": "person@example.com"}])
        self.assertEqual(payload["subject"], "Verify your Plottwist email")
        self.assertEqual(payload["textContent"], "Your code is 123456.")
        self.assertEqual(payload["htmlContent"], "<p>Your code is 123456.</p>")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 10)

    @patch("core.brevo_email.urlopen")
    def test_http_rejection_exposes_safe_provider_diagnostics(self, urlopen):
        urlopen.side_effect = HTTPError(
            "https://api.brevo.com/v3/smtp/email", 401, "Unauthorized", {},
            BytesIO(b'{"code":"unauthorized","message":"Invalid API key"}'),
        )
        with self.assertRaisesRegex(BrevoAPIError, "HTTP 401") as caught:
            send_via_brevo_api(
                subject="Subject", text_body="Text", html_body="<p>HTML</p>",
                recipient="person@example.com",
            )
        self.assertEqual(caught.exception.status_code, 401)
        self.assertEqual(caught.exception.provider_code, "unauthorized")
        self.assertIn("Invalid API key", str(caught.exception))

    @patch("core.brevo_email.urlopen")
    def test_provider_error_does_not_expose_api_key(self, urlopen):
        urlopen.side_effect = HTTPError(
            "https://api.brevo.com/v3/smtp/email", 400, "Bad Request", {},
            BytesIO(b'{"code":"invalid_parameter","message":"Rejected test-brevo-api-key"}'),
        )
        with self.assertRaises(BrevoAPIError) as caught:
            send_via_brevo_api(
                subject="Subject", text_body="Text", html_body="<p>HTML</p>",
                recipient="person@example.com",
            )
        self.assertNotIn("test-brevo-api-key", str(caught.exception))
        self.assertIn("[redacted]", str(caught.exception))

    @patch("core.brevo_email.urlopen", side_effect=URLError("private connection detail"))
    def test_connection_error_is_sanitized(self, urlopen):
        with self.assertRaisesRegex(BrevoAPIError, "Could not connect"):
            send_via_brevo_api(
                subject="Subject", text_body="Text", html_body="<p>HTML</p>",
                recipient="person@example.com",
            )

    @override_settings(BREVO_API_KEY="")
    def test_missing_api_key_is_a_configuration_error(self):
        with self.assertRaises(ImproperlyConfigured):
            send_via_brevo_api(
                subject="Subject", text_body="Text", html_body="<p>HTML</p>",
                recipient="person@example.com",
            )
