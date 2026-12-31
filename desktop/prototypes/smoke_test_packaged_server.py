"""Smoke-test the frozen Django server executable used by both shells."""
import json
import os
import queue
import subprocess
import sys
import threading
from urllib.request import urlopen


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
        while True:
            try:
                line = lines.get(timeout=20)
            except queue.Empty:
                raise RuntimeError("Packaged Django server did not report readiness within 20 seconds.")
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("event") == "ready":
                break
            if process.poll() is not None:
                raise RuntimeError(f"Packaged Django server exited early: {line.strip()}")

        with urlopen(message["url"], timeout=10) as response:
            body = response.read().lower()
            if response.status != 200 or b"plottwist" not in body:
                raise RuntimeError("Packaged Django About page did not render correctly.")
        print("Packaged Django server readiness and About-page smoke test passed.")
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
