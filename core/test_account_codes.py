from smtplib import SMTPAuthenticationError
from unittest.mock import patch

from django.test import TestCase, override_settings

from . import account_codes
from .models import AccountCode


class AccountCodeEmailLoggingTests(TestCase):
    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "username": "smtp-user@example.com",
                    "password": "smtp-secret",
                },
            },
        },
    )
    @patch("core.account_codes.cleanup")
    @patch("core.account_codes.allow", return_value=True)
    @patch(
        "core.account_codes.send_account_code",
        side_effect=SMTPAuthenticationError(
            535, b"Authentication failed for person@example.com using smtp-user@example.com smtp-secret"
        ),
    )
    def test_send_failure_is_logged_without_addresses_or_credentials(
        self, _send_account_code, _allow, _cleanup
    ):
        with self.assertLogs("core.account_codes", level="ERROR") as captured:
            challenge, sent = account_codes.send_code(
                "signup", "person@example.com", "127.0.0.1",
                payload={"username": "person", "password": "encoded-password-hash"},
            )

        self.assertFalse(sent)
        failed_challenge = AccountCode.objects.get(pk=challenge.pk)
        self.assertEqual(failed_challenge.digest, "")
        self.assertEqual(failed_challenge.payload, {})

        record = captured.records[0]
        self.assertEqual(record.exception_type, "SMTPAuthenticationError")
        self.assertEqual(record.provider_code, 535)
        self.assertIn("[redacted-email]", record.error)
        self.assertNotIn("person@example.com", record.error)
        self.assertNotIn("smtp-user@example.com", record.error)
        self.assertNotIn("smtp-secret", record.error)
