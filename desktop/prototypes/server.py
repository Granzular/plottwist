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


def initialize_database():
    """Apply pending migrations before either shell reports the server ready."""
    import django
    from django.db import connections
    from django.db.migrations.executor import MigrationExecutor

    django.setup()
    try:
        executor = MigrationExecutor(connections["default"])
        targets = executor.loader.graph.leaf_nodes()
        # A clean launch only needs the migration-state check. Avoid invoking
        # the migration runner unless this app version actually has work to do.
        if executor.migration_plan(targets):
            executor.migrate(targets)
    finally:
        # Release the migration connection before the server starts. This is
        # important on Windows, where an open SQLite handle prevents cleanup
        # and replacement of the database file.
        connections.close_all()


def create_server():
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.wsgi import get_wsgi_application

    initialize_database()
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

    if args.json_ready:
        print(json.dumps({
            "event": "starting",
            "message": "Checking for required database updates and preparing the application server.",
        }), flush=True)

    server = create_server()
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
