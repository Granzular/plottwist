"""HTTP, migration, and lifecycle checks for the shared prototype server."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from desktop.prototypes.server import (
    create_server,
    database_startup_message,
    initialize_database,
    is_first_database_launch,
    wait_for_ready,
)


class DesktopServerTests(unittest.TestCase):
    def test_first_database_launch_is_based_on_persistent_database_presence(self):
        with tempfile.TemporaryDirectory(prefix="plottwist-first-run-") as data_dir:
            self.assertTrue(is_first_database_launch(data_dir))
            self.assertEqual(
                database_startup_message(data_dir),
                "Initializing the local database.",
            )
            (Path(data_dir) / "prototype.sqlite3").touch()
            self.assertFalse(is_first_database_launch(data_dir))
            self.assertEqual(database_startup_message(data_dir), "")

    @classmethod
    def setUpClass(cls):
        # Django settings are process-global. Use one isolated database for
        # this test class rather than changing its path between test methods.
        cls.data_dir = tempfile.TemporaryDirectory(prefix="plottwist-shell-test-")
        cls.previous_data_dir = os.environ.get("PLOTTWIST_PROTOTYPE_DATA_DIR")
        os.environ["PLOTTWIST_PROTOTYPE_DATA_DIR"] = cls.data_dir.name

    @classmethod
    def tearDownClass(cls):
        from django.db import connections

        connections.close_all()
        if cls.previous_data_dir is None:
            os.environ.pop("PLOTTWIST_PROTOTYPE_DATA_DIR", None)
        else:
            os.environ["PLOTTWIST_PROTOTYPE_DATA_DIR"] = cls.previous_data_dir
        cls.data_dir.cleanup()

    def setUp(self):
        self.server = create_server()
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name="plottwist-test-server",
            daemon=True,
        )
        self.thread.start()
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertTrue(wait_for_ready(self.server.server_port))

    def tearDown(self):
        from django.db import connections

        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        connections.close_all()

    def test_about_page_renders(self):
        with urlopen(f"http://127.0.0.1:{self.server.server_port}/about/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"plottwist", response.read().lower())

    def test_database_migrations_are_applied_and_idempotent(self):
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_migrations")
            first_count = cursor.fetchone()[0]
        self.assertGreater(first_count, 0)

        with patch("django.db.migrations.executor.MigrationExecutor.migrate") as migrate:
            initialize_database()
            migrate.assert_not_called()

        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_migrations")
            second_count = cursor.fetchone()[0]
        self.assertEqual(second_count, first_count)

    def test_workspace_page_is_the_desktop_destination(self):
        with urlopen(f"http://127.0.0.1:{self.server.server_port}/workspace/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"workspace", response.read().lower())

    def test_health_endpoint_is_loopback_ready(self):
        with urlopen(
            f"http://127.0.0.1:{self.server.server_port}/__desktop_health__"
        ) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b'{"status":"ready"}')

    def test_static_css_and_workspace_bundle_are_served(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        for path in (
            "/static/css/app.css",
            "/static/js/dist/workspace.js",
        ):
            with self.subTest(path=path), urlopen(base + path) as response:
                self.assertEqual(response.status, 200)
                self.assertGreater(int(response.headers["Content-Length"]), 0)
                self.assertTrue(response.read())


if __name__ == "__main__":
    unittest.main()
