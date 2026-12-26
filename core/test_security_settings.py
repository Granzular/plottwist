"""Production security defaults for session and CSRF cookies."""

import os
from pathlib import Path
from runpy import run_path
from unittest import TestCase
from unittest.mock import patch


class SecureCookieSettingsTests(TestCase):
    def load_settings(self, *, debug, secure_flag=None):
        environment = {
            "DJANGO_SECRET_KEY": "test-secret-key",
            "DJANGO_DEBUG": debug,
        }
        with patch.dict(os.environ, environment, clear=False):
            if secure_flag is None:
                os.environ.pop("DJANGO_SECURE_COOKIES", None)
            else:
                os.environ["DJANGO_SECURE_COOKIES"] = secure_flag
            return run_path(str(Path(__file__).resolve().parents[1] / "config" / "settings.py"))

    def test_production_enables_secure_cookies_by_default(self):
        settings = self.load_settings(debug="False")
        self.assertTrue(settings["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings["CSRF_COOKIE_SECURE"])

    def test_production_flag_cannot_disable_secure_cookies(self):
        settings = self.load_settings(debug="False", secure_flag="False")
        self.assertTrue(settings["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings["CSRF_COOKIE_SECURE"])

    def test_local_http_development_keeps_secure_cookies_disabled_by_default(self):
        settings = self.load_settings(debug="True")
        self.assertFalse(settings["SESSION_COOKIE_SECURE"])
        self.assertFalse(settings["CSRF_COOKIE_SECURE"])

    def test_local_https_development_can_opt_in(self):
        settings = self.load_settings(debug="True", secure_flag="True")
        self.assertTrue(settings["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings["CSRF_COOKIE_SECURE"])
