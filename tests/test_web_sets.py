"""No provider, no network. Exercise real Studio routes, operator selection and retained originals."""
from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
import sqlite3

import pytest
from helpers import auth
from test_plan_policy import hub
from test_providers30 import BODY, URL, image, AGENT
from scripts.desk_inbox import accept, pending
from scripts.qwen_gateway import read_task, RATIOS


@pytest.mark.parametrize("provider", ["qwen", "gemini"])
def test_batch(hub, provider):
    http, ctx = hub
    headers = auth(http)
    ref, raw = image(http, headers, "red")
    payload = dict(BODY, upload_id=ref, provider=provider, n=3, aspect_ratio="4:5")
    def create(_):
        res = http.post(URL, headers=headers, json=payload)
        assert res.status_code == 202, res.text
        return tuple(res.json()["task_ids"])
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups = set(pool.map(create, range(6)))
    assert len(groups) == 1
    ids = groups.pop()
    assert len(set(ids)) == 3
    assert http.post(URL, headers=headers, json=dict(payload, n=2)).status_code == 409
    db = sqlite3.connect(ctx.engine.url.database)
    db.row_factory = sqlite3.Row
    try:
        assert len(pending(db, provider)) == 3
        for i, tid in enumerate(ids, 1):
            task = read_task(db, tid, provider, ctx.DATA)
            assert base64.b64decode(task["attachment"]["payload"]) == raw
            row = http.get(URL+"/"+tid).json()
            assert row["batch_id"] == ids[0] and row["image_index"] == i and row["n"] == 3
            assert "attachment" not in row
        with pytest.raises(ValueError):
            accept(db, ctx.DATA, provider, ids[0], raw)
        _, output = image(http, headers, "green", (640, 800))
        receipt = accept(db, ctx.DATA, provider, ids[0], output)
        assert receipt["status"] == "review"
        with pytest.raises(sqlite3.IntegrityError):
            accept(db, ctx.DATA, provider, ids[1], output)
        assert [x["id"] for x in pending(db, provider)] == list(ids[1:])
        assert http.get("/v1/provider-tasks/"+ids[0]+"/image", headers=AGENT).status_code == 409
        path = URL+"/"+ids[0]
        assert http.post(path+"/review", headers=headers, json={
            "sha256": receipt["sha256"], "decision":"accept"}).status_code == 200
        assert http.delete(path, headers=headers).status_code == 200
        assert http.get(URL+"/"+ids[1]+"/reference").content == raw
        assert create(None) == ids
        (ctx.DATA/"provider-deliveries"/hashlib.sha256(raw).hexdigest()).write_bytes(b"damaged")
        with pytest.raises(ValueError, match="invalid_reference"):
            read_task(db, ids[1], provider, ctx.DATA)
    finally:
        db.close()


@pytest.mark.parametrize("n", [0, 11, 1.5, True, "2"])
def test_invalid_count(hub, n):
    http, _ = hub
    assert http.post(URL, headers=auth(http), json=dict(BODY, n=n)).status_code == 422


def test_all_ratios_capacity_and_old_replay(hub):
    http, _ = hub
    headers = auth(http)
    old = http.post(URL, headers=headers, json=BODY).json()
    assert old["id"] == http.post(URL, headers=headers, json=dict(BODY, n=1)).json()["id"]
    for i, ratio in enumerate(sorted(RATIOS)):
        res = http.post(URL, headers=headers, json=dict(
            BODY, aspect_ratio=ratio, idempotency_key=f"set-test-{i}", n=10))
        if i < 7:
            assert res.status_code == 202 and len(res.json()["task_ids"]) == 10
        else:
            assert res.status_code == 429
    assert len(http.get(URL).json()["tasks"]) == 71
    assert http.post(URL, headers=headers, json=dict(BODY, provider="bing", n=2)).status_code == 422


def test_set_stops_after_first_unverified(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import qwen_operator as op
    items=[dict(id=f"12345678-1000-4000-abcd-00000000000{i}", aspect_ratio="16:9",
                language="en", prompt="test", batch_id="set", has_reference=True) for i in range(3)]
    monkeypatch.setattr(op, "base", lambda: "/test")
    monkeypatch.setattr(op, "intake", lambda *_: items)
    answers = iter(["1", "RUN"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    calls = []
    monkeypatch.setattr(op.sp, "call", lambda cmd, **kw: calls.append(cmd) or int(len(calls)==2))
    with pytest.raises(SystemExit, match="Stopped after 1"):
        op.main("gemini")
    assert len(calls) == 2
