"""Smoke-test the frozen Django server executable used by both shells."""
import json
import os
import queue
import subprocess
import sys
import threading
from urllib.request import urlopen


def fetch(url):
    with urlopen(url, timeout=15) as response:
        body = response.read()
        if response.status != 200 or not body:
            raise RuntimeError(f"Unexpected response from {url}: HTTP {response.status}")
        return response, body


def main():
    executable = sys.argv[1]
    process = subprocess.Popen(
        [executable, "--json-ready"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=os.environ.copy(),
    )
    lines = queue.Queue()

    def read_output():
        for line in process.stdout:
            lines.put(line)

    threading.Thread(target=read_output, daemon=True).start()
    try:
        message = None
        while message is None:
            try:
                line = lines.get(timeout=180)
            except queue.Empty:
                raise RuntimeError(
                    "Packaged Django server did not report readiness within 180 seconds."
                )
            try:
                candidate = json.loads(line)
            except json.JSONDecodeError:
                if process.poll() is not None:
                    raise RuntimeError(
                        f"Packaged Django server exited early: {line.strip()}"
                    )
                continue
            if candidate.get("event") == "ready":
                message = candidate

        fetch(message["health_url"])
        _, page = fetch(message["url"])
        if b"plottwist" not in page.lower():
            raise RuntimeError("Packaged Django About page did not render correctly.")

        base_url = message["url"].split("/about/", 1)[0]
        for path in (
            "/static/css/app.css",
            "/static/js/dist/workspace.js",
        ):
            fetch(base_url + path)

        print(
            "Packaged Django server readiness, migrations, About page, CSS, "
            "and workspace JavaScript smoke tests passed."
        )
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
