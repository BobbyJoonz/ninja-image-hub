"""Concurrent IO against real queue, SQL, file store, API and synthetic upstream."""
import base64
from collections import Counter
import hashlib
import io
import json
import os
import threading
import time
from types import SimpleNamespace

import httpx
from PIL import Image
from sqlalchemy import select

from helpers import auth
from test_plan_policy import hub, _add, _set_plan, PAID
from test_fleet import free
from hub import admission, execution, jobs
from hub.schemas import GenerateBody


def test_parallel_delivery_and_failure(hub, monkeypatch):
    http, ctx = hub
    headers = auth(http)
    accounts = [_add(http, headers, "worker-" + str(i), parallel_limit=1) for i in range(4)]
    for aid in accounts:
        _set_plan(ctx, aid, PAID)
    free(ctx, accounts[0], 5)
    monkeypatch.setattr(ctx, "process_state", lambda a: "running")
    monkeypatch.setattr(ctx, "upstream_probe", lambda a: True)
    monkeypatch.setattr(admission, "measure", lambda: (4096, None))
    admission.budget(ctx, refresh=True)
    ctx.health_cache.update(dict.fromkeys(accounts, True))
    lock = threading.Lock()
    calls = Counter()
    files = {}
    barrier = threading.Barrier(4, timeout=15)
    batches = min(100, max(2, int(os.environ.get("HUB_IO_BATCHES", "2"))))
    active = peak = 0

    def upstream(url, key, payload, n):
        nonlocal active, peak
        jid = payload["hub_job_id"]
        with lock:
            calls[jid] += 1
            index = len(calls)
            active += 1
            peak = max(active, peak)
        try:
            if index <= 4:
                barrier.wait()
            if "lost-reply" in payload["prompt"]:
                raise httpx.ReadTimeout("simulated lost reply")
            stream = io.BytesIO()
            Image.new("RGB", (64, 64), "#" + jid[:6]).save(stream, "PNG")
            files[jid] = stream.getvalue()
            data = {"data": [{"b64_json": base64.b64encode(files[jid]).decode()}]}
            return SimpleNamespace(status_code=200, data=data, headers={})
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(execution, "request_generation", upstream)
    start = time.monotonic()
    for b in range(batches):
        receipts = {}
        for i, aid in enumerate(accounts):
            if b >= 5 and not i:
                _set_plan(ctx, aid, PAID)
            lost = i == 2 and b == 0
            req = GenerateBody(account_id=aid, prompt="lost-reply" if lost else f"test {b}-{i}",
                               idempotency_key=f"test-key-{b}-{i}")
            receipts[jobs.queue_image(ctx, req)["id"]] = (lost, req)
        assert ctx._dispatch_available() == 4
        deadline = time.monotonic() + 30
        while ctx.active_jobs and time.monotonic() < deadline:
            time.sleep(.02)
        assert not ctx.active_jobs
        for jid, (lost, req) in receipts.items():
            detail = jobs.agent_job(ctx, jid)
            assert jobs.queue_image(ctx, req)["id"] == jid
            if lost:
                assert detail["needs_reconciliation"] and not detail["images"]
            else:
                assert detail["output_complete"], detail
                original = http.get(f"/api/images/{jid}/0", headers=headers)
                assert original.content == files[jid]
                assert hashlib.sha256(files[jid]).hexdigest() == detail["images"][0]["image_sha256"]
        assert not ctx._dispatch_available()
    assert len(calls) == batches * 4 and max(calls.values()) == 1
    assert peak == 4
    print(json.dumps(dict(synthetic=True, peak=peak, files=len(files), unknown=1,
                          calls=len(calls), seconds=round(time.monotonic()-start, 3))))


def test_unsubmitted_free_reservation_is_released(hub, monkeypatch):
    http, ctx = hub
    aid = _add(http, auth(http), "preflight")
    free(ctx, aid, 1)
    ctx.health_cache[aid] = True
    monkeypatch.setattr(ctx, "process_state", lambda a: "stopped")
    jid = jobs.queue_image(ctx, GenerateBody(account_id=aid, prompt="single image"))["id"]
    assert ctx._dispatch_available() == 1
    deadline = time.monotonic() + 10
    while ctx.active_jobs and time.monotonic() < deadline:
        time.sleep(.02)
    assert jobs.agent_job(ctx, jid)["queue_reason"] == "pre_send_backoff"
    with ctx.engine.connect() as conn:
        assert not conn.execute(select(ctx.free_usage)).first()
    assert ctx._dispatch_available() == 0
