"""Responsive account pages in the same Chromium setup as the workspace tests."""

import json
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import SkipTest
from urllib.request import urlopen

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse

from .models import User
from .test_browser import _browser_executable
from .test_public import TEST_STORAGES
from .test_public_browser import _DevTools


@override_settings(STORAGES=TEST_STORAGES, GOOGLE_OAUTH_ENABLED=True)
class AccountBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        browser = _browser_executable()
        if not browser:
            raise SkipTest("Account browser checks need an installed Chromium browser.")
        directory = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.browser = subprocess.Popen(
            [browser, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--disable-breakpad",
             "--remote-debugging-port=0", f"--user-data-dir={directory}",
             "--no-first-run", "--no-default-browser-check", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.addCleanup(self._stop_browser)
        port_file = Path(directory) / "DevToolsActivePort"
        deadline = time.monotonic() + 20
        while self.browser.poll() is None and time.monotonic() < deadline:
            try:
                port = int(port_file.read_text().splitlines()[0])
                break
            except (OSError, IndexError, ValueError):
                time.sleep(0.1)
        else:
            self.fail("Chromium did not start.")
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=10) as response:
            tab = next(item for item in json.load(response) if item["type"] == "page")
        self.devtools = _DevTools(tab["webSocketDebuggerUrl"])
        self.addCleanup(self.devtools.close)

    def _stop_browser(self):
        if self.browser.poll() is None:
            self.browser.terminate()
            self.browser.wait(timeout=10)

    def _visit(self, name):
        path = reverse(f"core:{name}")
        self.devtools.call("Page.navigate", url=self.live_server_url + path)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self.devtools.evaluate(
                f"location.pathname === {json.dumps(path)} && document.readyState === 'complete'"
            ):
                return
            time.sleep(0.1)
        self.fail(f"Did not load {path}.")

    def test_account_layout_labels_and_keyboard_focus(self):
        for width in (1280, 360, 640):
            with self.subTest(width=width):
                self.devtools.call(
                    "Emulation.setDeviceMetricsOverride",
                    width=width, height=900, deviceScaleFactor=1, mobile=False,
                )
                self._visit("register")
                self.assertEqual(self.devtools.evaluate(
                    "({layout: document.querySelector('.account-page').getBoundingClientRect().width <= 520,"
                    " fits: document.documentElement.scrollWidth <= document.documentElement.clientWidth,"
                    " fields: Array.from(document.querySelectorAll('.account-field input'))"
                    ".every(input => input.labels.length && input.offsetHeight >= 44)})"
                ), {
                    "layout": True, "fits": True, "fields": True,
                })
                self.assertTrue(self.devtools.evaluate(
                    "document.querySelector('form[action*=google] button').offsetHeight >= 44"
                ))
        self._visit("login")
        self.devtools.call("Input.dispatchKeyEvent", type="keyDown", key="Tab", code="Tab")
        self.devtools.call("Input.dispatchKeyEvent", type="keyUp", key="Tab", code="Tab")
        self.assertTrue(self.devtools.evaluate("document.activeElement.matches('.skip-link')"))
        self.assertTrue(self.devtools.evaluate(
            "document.querySelector('#id_username').focus();"
            "getComputedStyle(document.activeElement).outlineStyle === 'solid'"
        ))

        user = User.objects.create_user("BrowserStudent", "browser@example.com")
        self.client.force_login(user)
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME]
        self.devtools.call(
            "Network.setCookie", name=cookie.key, value=cookie.value, url=self.live_server_url,
        )
        self._visit("profile")
        self.assertTrue(self.devtools.evaluate(
            "document.querySelector('.account-details').textContent.includes('browser@example.com')"
            " && document.querySelector('form[action*=logout]').method === 'post'"
            " && document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        ))
