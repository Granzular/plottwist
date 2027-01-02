"""Local Django WSGI server shared by the desktop shell prototypes."""
import argparse
import json
import os
import time
from socketserver import ThreadingMixIn
from urllib.request import urlopen
from wsgiref.simple_server import WSGIServer, make_server

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "desktop.prototypes.settings")
os.environ.setdefault("MPLBACKEND", "Agg")


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


class DesktopHealthMiddleware:
    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") == "/__desktop_health__":
            body = b'{"status":"ready"}'
            start_response("200 OK", [
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
            ])
            return [body]
        return self.application(environ, start_response)


def is_initial_database_setup(applied_migrations, migration_plan):
    """Return whether this launch is creating the database schema for the first time."""
    return bool(migration_plan) and not applied_migrations


def initialize_database(on_prepare=None):
    """Apply pending migrations before either shell reports the server ready."""
    import django
    from django.db import connections
    from django.db.migrations.executor import MigrationExecutor

    django.setup()
    try:
        executor = MigrationExecutor(connections["default"])
        targets = executor.loader.graph.leaf_nodes()
        migration_plan = executor.migration_plan(targets)
        first_initialization = is_initial_database_setup(
            executor.loader.applied_migrations,
            migration_plan,
        )
        if on_prepare is not None:
            on_prepare(first_initialization)
        # A clean subsequent launch only checks migration state. Avoid invoking
        # the migration runner unless this app version actually has work to do.
        if migration_plan:
            executor.migrate(targets)
    finally:
        # Release the migration connection before the server starts. This is
        # important on Windows, where an open SQLite handle prevents cleanup
        # and replacement of the database file.
        connections.close_all()


def create_server(on_database_prepare=None):
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.wsgi import get_wsgi_application

    initialize_database(on_prepare=on_database_prepare)
    application = StaticFilesHandler(get_wsgi_application())
    return make_server(
        "127.0.0.1", 0, DesktopHealthMiddleware(application),
        server_class=ThreadedWSGIServer,
    )


def wait_for_ready(port, timeout=30):
    url = f"http://127.0.0.1:{port}/__desktop_health__"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=0.5) as response:
                return response.status == 200 and response.read() == b'{"status":"ready"}'
        except OSError:
            time.sleep(0.1)
    raise TimeoutError("The local Plottwist server did not become ready.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-ready", action="store_true")
    args = parser.parse_args()

    def report_database_preparation(first_initialization):
        if args.json_ready:
            print(json.dumps({
                "event": "starting",
                "message": (
                    "Initializing the local database."
                    if first_initialization else ""
                ),
            }), flush=True)

    server = create_server(on_database_prepare=report_database_preparation)
    port = server.server_port
    if args.json_ready:
        print(json.dumps({
            "event": "ready",
            "url": f"http://127.0.0.1:{port}/workspace/",
            "health_url": f"http://127.0.0.1:{port}/__desktop_health__",
        }), flush=True)
    else:
        print(f"Plottwist prototype listening on 127.0.0.1:{port}", flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
