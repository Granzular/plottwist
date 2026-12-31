"""pywebview prototype: Django WSGI runs in the desktop process."""
import threading
import webview

from desktop.prototypes.server import create_server, wait_for_ready


def main():
    server = create_server()
    worker = threading.Thread(
        target=server.serve_forever,
        name="plottwist-local-server",
        daemon=True,
    )
    worker.start()
    try:
        wait_for_ready(server.server_port)
        webview.create_window(
            "Plottwist — Desktop Shell Prototype",
            f"http://127.0.0.1:{server.server_port}/about/",
            width=1180,
            height=820,
            min_size=(900, 640),
        )
        webview.start(gui="edgechromium", debug=False)
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


if __name__ == "__main__":
    main()
