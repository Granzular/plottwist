from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from .account_emails import send_account_code


class AccountEmailTests(SimpleTestCase):
    @patch("core.account_emails.EmailMultiAlternatives")
    def test_each_account_purpose_sends_html_and_plain_text(self, email_class):
        message = email_class.return_value
        message.send.return_value = 1
        cases = {
            "signup": "Verify your email address",
            "reset": "Reset your password",
            "email": "Confirm your new email address",
            "delete": "Confirm account deletion",
        }

        for purpose, heading in cases.items():
            with self.subTest(purpose=purpose):
                email_class.reset_mock()
                message.reset_mock()
                message.send.return_value = 1

                self.assertEqual(send_account_code(purpose, "person@example.com", "012345"), 1)

                kwargs = email_class.call_args.kwargs
                self.assertIn("Plottwist", kwargs["subject"])
                self.assertEqual(kwargs["from_email"], settings.DEFAULT_FROM_EMAIL)
                self.assertEqual(kwargs["to"], ["person@example.com"])
                self.assertIn("012345", kwargs["body"])
                message.attach_alternative.assert_called_once()
                html, content_type = message.attach_alternative.call_args.args
                self.assertEqual(content_type, "text/html")
                self.assertIn(heading, html)
                self.assertIn("012345", html)
                self.assertIn("10 minutes", html)
                self.assertIn("Privacy", html)
                self.assertIn("Terms", html)

    @override_settings(EMAIL_PROVIDER="brevo_api")
    @patch("core.account_emails.send_via_brevo_api", return_value=1)
    def test_brevo_api_gateway_receives_both_email_formats(self, send_api):
        sent = send_account_code("signup", "person@example.com", "012345")

        self.assertEqual(sent, 1)
        kwargs = send_api.call_args.kwargs
        self.assertEqual(kwargs["recipient"], "person@example.com")
        self.assertEqual(kwargs["subject"], "Verify your Plottwist email")
        self.assertIn("012345", kwargs["text_body"])
        self.assertIn("012345", kwargs["html_body"])

    def test_unknown_purpose_is_rejected(self):
        with self.assertRaises(KeyError):
            send_account_code("unknown", "person@example.com", "012345")
