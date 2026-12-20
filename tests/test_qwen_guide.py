"""Check the Qwen worksheet and SSH command without accessing a provider."""
import base64
import hashlib
import io
import json
import uuid

import pytest

from scripts.provider_login import desktop_command
from scripts.qwen_guide import prepare


def sample():
    bits = b"fixture"
    return dict(id=str(uuid.uuid4()), status="waiting", prompt="</textarea><script>alert(1)</script>",
                aspect_ratio="4:5", language="fa", position=3, reference=hashlib.sha256(bits).hexdigest(),
                attachment=dict(mime="image/png", payload=base64.b64encode(bits).decode()))


def stream(item):
    return io.BytesIO(json.dumps(item).encode() + b"\nping\n")


def test_private_worksheet(tmp_path):
    item = sample()
    source = stream(item)
    page = prepare(tmp_path, source, item["id"])
    html = page.read_text(encoding="utf-8")
    assert source.readline() == b"ping\n"
    assert (page.parent / "reference.png").read_bytes() == b"fixture"
    assert item["prompt"] not in html and "&lt;script&gt;" in html
    assert "Qwen4-Max" in html and "Qwen-Image-3.0" in html
    assert "4:5" in html and "Persian" in html and "Variation C" in html
    assert "default-src 'none'" in html and "https://" not in html


@pytest.mark.parametrize("change", [
    {"reference": "a"*64}, {"reference": None}, {"language": "bad"}, {"position": 11},
    {"status": "accepted"}, {"aspect_ratio": "0:0"}, {"id": str(uuid.uuid4())},
])
def test_bad_worksheet(tmp_path, change):
    item = sample()
    with pytest.raises(ValueError):
        prepare(tmp_path, stream(dict(item, **change)), item["id"])
    assert not list(tmp_path.rglob("guide.html"))


def test_text_task_and_truncated_frame(tmp_path):
    item = sample()
    del item["attachment"]
    item.update(reference=None, language="en", position=None)
    page = prepare(tmp_path, stream(item), item["id"])
    assert "English" in page.read_text(encoding="utf-8")
    assert list(page.parent.iterdir()) == [page]
    with pytest.raises(ValueError):
        prepare(tmp_path, io.BytesIO(json.dumps(item).encode()), item["id"])


def test_scoped_command():
    folder = "/opt/test"
    uid = str(uuid.uuid4())
    cmd = desktop_command(folder, "qwen", uid)
    assert "--provider qwen --read "+uid in cmd and cmd.endswith("guide "+uid)
    assert "qwen_gateway" not in desktop_command(folder, "qwen", None)
    assert "qwen_gateway" not in desktop_command(folder, "gemini", uid)
    with pytest.raises(ValueError):
        desktop_command(folder, "qwen", "invalid; exit 0")
