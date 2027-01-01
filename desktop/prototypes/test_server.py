"""HTTP and lifecycle checks for the shared prototype Django server."""
import os
import tempfile
import threading
import unittest
from urllib.request import urlopen

from desktop.prototypes.server import create_server, wait_for_ready


class DesktopServerTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = tempfile.TemporaryDirectory(prefix="plottwist-shell-test-")
        os.environ["PLOTTWIST_PROTOTYPE_DATA_DIR"] = self.data_dir.name
        self.server = create_server()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertTrue(wait_for_ready(self.server.server_port))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.data_dir.cleanup()
        os.environ.pop("PLOTTWIST_PROTOTYPE_DATA_DIR", None)

    def test_about_page_renders(self):
        with urlopen(f"http://127.0.0.1:{self.server.server_port}/about/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"plottwist", response.read().lower())

    def test_database_migrations_are_applied(self):
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_migrations")
            self.assertGreater(cursor.fetchone()[0], 0)

    def test_static_css_is_served(self):
        with urlopen(
            f"http://127.0.0.1:{self.server.server_port}/static/css/app.css"
        ) as response:
            self.assertEqual(response.status, 200)
            self.assertGreater(int(response.headers["Content-Length"]), 0)


if __name__ == "__main__":
    unittest.main()
