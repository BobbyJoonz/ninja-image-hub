import base64
import hashlib
import sqlite3

import pytest

from scripts.qwen_gateway import read_task, verified, worker_cmd


@pytest.mark.parametrize("provider,status,ratio,ref", [
    ("gemini", "waiting", "1:1", None),
    ("qwen", "review", "1:1", None),
    ("qwen", "waiting", "16:7", None),
    ("qwen", "waiting", "1:1", "reference"),
    ("qwen", "waiting", "1:1", None),
])
def test_task_filter(provider, status, ratio, ref):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.execute("CREATE TABLE provider_handoffs(id,provider,prompt,status,aspect_ratio,reference)")
        db.execute("INSERT INTO provider_handoffs VALUES ('id',?,'prompt',?,?,?)",
                   (provider, status, ratio, ref))
        if provider == "qwen" and status == "waiting" and ratio == "1:1" and not ref:
            assert read_task(db, "id")["prompt"] == "prompt"
        else:
            with pytest.raises(ValueError):
                read_task(db, "id")
    finally:
        db.close()


def test_gateway_file_integrity():
    payload = b"fixture"
    reply = b"image " + hashlib.sha256(payload).hexdigest().encode() + b" " + base64.b64encode(payload)
    assert verified(reply) == payload
    for invalid in [reply[:-4], b"unknown", reply.replace(b"image ", b"data "), reply + b"!"]:
        with pytest.raises(ValueError):
            verified(invalid)


def test_same_desktop_unit_and_lock():
    cmd = worker_cmd()
    assert "--unit=nih-provider-desktop" in cmd
    assert "User=nih-desk-qwen" in cmd
    assert "/var/lib/nih-desk-qwen/.desktop.lock" in cmd
    assert "ProtectHome=yes" in cmd
    assert "-nolisten tcp" in " ".join(cmd)


def test_operator_requires_explicit_selection(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import qwen_operator as op
    tid = "12345678-1000-4000-abcd-000000000001"
    tasks = [{"id": tid, "aspect_ratio": "1:1", "language": "en", "prompt": "test"}]
    assert op.select_task(tasks, "1") == tid
    for bad in ["0", "2", "-1", "", "1;"]:
        with pytest.raises(ValueError):
            op.select_task(tasks, bad)
    with pytest.raises(ValueError):
        op.select_task([dict(tasks[0], aspect_ratio="4:0")], "1")
    monkeypatch.setattr(op, "base", lambda: "/test")
    monkeypatch.setattr(op, "intake", lambda *_: tasks)
    called = []
    monkeypatch.setattr(op.sp, "call", lambda cmd, **kw: called.append(cmd) or 0)
    replies = iter(["1", "", "1", "RUN"])
    monkeypatch.setattr("builtins.input", lambda *_: next(replies))
    op.main()
    assert not called
    op.main()
    assert len(called) == 1 and called[0][-1].endswith("--task " + tid)
