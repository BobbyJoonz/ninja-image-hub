import sqlite3

import pytest

from scripts.qwen_gateway import read_task, worker_cmd


def test_gemini_desktop_isolated():
    args = worker_cmd("gemini")
    assert "StateDirectory=nih-desk-gemini" in args
    assert "User=nih-desk-gemini" in args
    assert "/var/lib/nih-desk-gemini/.desktop.lock" in args
    assert args[-1] == "gemini"
    assert "MemoryMax=1050M" in args
    assert "PrivateTmp=yes" in args
    with pytest.raises(ValueError):
        worker_cmd("../qwen")


@pytest.mark.parametrize("owner,status,ratio,reference", [
    ("gemini", "waiting", "1:1", None),
    ("qwen", "waiting", "1:1", None),
    ("gemini", "review", "1:1", None),
    ("gemini", "waiting", "4:5", None),
    ("gemini", "waiting", "1:1", "reference"),
])
def test_gemini_tasks(owner, status, ratio, reference):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.execute("CREATE TABLE provider_handoffs(id,provider,prompt,status,aspect_ratio,reference)")
        db.execute("INSERT INTO provider_handoffs VALUES ('id',?,'prompt',?,?,?)",
                   (owner, status, ratio, reference))
        if (owner, status, ratio, reference) == ("gemini", "waiting", "1:1", None):
            assert read_task(db, "id", "gemini")["prompt"] == "prompt"
            with pytest.raises(ValueError):
                read_task(db, "id")
        else:
            with pytest.raises(ValueError):
                read_task(db, "id", "gemini")
    finally:
        db.close()


def test_windows_gemini_selection(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import qwen_operator as op
    tid = "12345678-1000-4000-abcd-000000000001"
    calls = []
    monkeypatch.setattr(op, "base", lambda: "/test")
    def intake(folder, provider):
        assert provider == "gemini"
        return [{"id": tid, "aspect_ratio": "1:1", "language": "fa", "prompt": "test"}]
    monkeypatch.setattr(op, "intake", intake)
    monkeypatch.setattr(op.sp, "call", lambda cmd, **kw: calls.append(cmd) or 0)
    answers = iter(["1", "", "1", "RUN"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    op.main("gemini")
    assert not calls
    op.main("gemini")
    assert len(calls) == 1
    assert calls[0][-1].endswith("--provider gemini --task " + tid)
