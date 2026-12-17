"""Regression: httpx.Timeout must be constructed with a default or all four fields.

httpx 0.28 raises ``ValueError: httpx.Timeout must either include a default, or set all
four parameters explicitly`` at construction time. The overlay/refinement helpers caught
that exception and silently returned None, so a live text-overlay job failed with
"image download failed", the edit fallback never ran, and every digest comparison was
"unverifiable". These tests call the real helpers against a local HTTP server instead of
monkeypatching them, so a bad timeout can never hide behind a mock again.
"""

import hashlib
import io
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image

from hub import execution, gateway


def _png(color="#278c76"):
    stream = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(stream, "PNG")
    return stream.getvalue()


PNG = _png()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401 - silence test server
        return

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/images/"):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(PNG)))
            self.end_headers()
            self.wfile.write(PNG)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            self.rfile.read(length)
        body = b'{"ok":true,"data":[{"url":"http://127.0.0.1/x.png"}]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def test_download_image_bytes_real_fetch(local_server):
    result = execution._download_image_bytes(local_server + "/images/a.png")
    assert result is not None, "download helper returned None (httpx.Timeout bug?)"
    raw, mime = result
    assert raw == PNG
    assert mime == "image/png"


def test_image_digest_real_fetch(local_server):
    digest = execution._image_digest(local_server + "/images/a.png")
    assert digest == hashlib.sha256(PNG).hexdigest()


def test_request_edit_real_post(local_server):
    response = gateway.request_edit(
        local_server + "/v1/images/edits",
        "secret",
        PNG,
        "image/png",
        "original.png",
        "fix the text",
    )
    assert response.status_code == 200
    assert response.data["ok"] is True


def test_edit_refinement_uses_real_download_and_edit(local_server):
    """End-to-end (no HTTP mocks): download the original, POST it to /edits."""
    response = execution._edit_refinement(
        type("Ctx", (), {"upstream": lambda self, acc: local_server})(),
        {"api_secret": "secret"},
        {"data": [{"url": local_server + "/images/original.png"}]},
        "make a blue circle",
        {"issues": ["text"]},
        "extended",
    )
    assert response is not None, "edit refinement failed; timeout or download bug"
    body, prompt = response
    assert body.status_code == 200
    assert "text" in prompt
