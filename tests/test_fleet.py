"""Exercise the actual SQL queue and scheduler, with no external credentials."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
import time
import uuid

import psutil
import pytest
from sqlalchemy import update

from helpers import auth
from test_plan_policy import hub, _add, _set_plan, _queue, PAID, FREE
from hub import admission, jobs
from hub.schemas import GenerateBody
from scripts.hub_audit import attest


def set_account(ctx, aid, **fields):
    with ctx.engine.begin() as conn:
        conn.execute(update(ctx.accounts).where(ctx.accounts.c.id == aid).values(**fields))


def free(ctx, aid, count):
    expiry = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    _set_plan(ctx, aid, FREE | {"session_expires": expiry, "checked_at": ctx.now()})
    set_account(ctx, aid, identity_email="demo@example.test", identity_workspace="personal",
                identity_state="verified", identity_checked_at=ctx.now())
    attest(ctx.DATA, ctx.query_account(aid), count)


def test_free_grant_budget_binding_and_expiry(hub, monkeypatch):
    http, ctx = hub
    headers = auth(http)
    aid = _add(http, headers, "Free")
    free(ctx, aid, 1)
    original = ctx.query_account(aid)
    assert admission.plan_gate(ctx, original) is None
    assert admission.plan_gate(ctx, original, {"n": 2}) == "free_single_only"
    for change in ({"identity_state": "mismatch"}, {"identity_email": "other@example.test"},
                   {"identity_workspace": "business"}, {"identity_checked_at": "bad"}):
        assert admission.plan_gate(ctx, original | change) == "plan_free"
    monkeypatch.setenv("NINJA_HUB_LOW_RESOURCE", "1")
    assert admission.plan_gate(ctx, original) == "plan_free"
    monkeypatch.delenv("NINJA_HUB_LOW_RESOURCE")
    for i in range(2):
        _queue(http, headers, aid, f"one {i}")
    ctx.health_cache[aid] = True
    sent = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *args: sent.append(args[1]))
    assert ctx._dispatch_available() == 1
    ctx.active_jobs.clear()
    ctx.active_per_account.clear()
    assert admission.plan_gate(ctx, original) == "free_budget"
    assert ctx._dispatch_available() == 0
    assert len(sent) == 1
    attest(ctx.DATA, original, 0)
    assert admission.plan_gate(ctx, original) == "plan_free"


def test_replay_key_survives_policy_change_and_deletion(hub, monkeypatch):
    http, ctx = hub
    aid = _add(http, auth(http), "Replay")
    _set_plan(ctx, aid, PAID)
    body = GenerateBody(account_id=aid, prompt="sample", idempotency_key="receipt-001", n=2)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda i: jobs.queue_image(ctx, body), range(32)))
    assert sum(not r["deduplicated"] for r in results) == 1
    jid = results[0]["id"]
    assert {r["id"] for r in results} == {jid}
    with ctx.engine.begin() as conn:
        conn.execute(update(ctx.jobs).where(ctx.jobs.c.id == jid).values(status="unknown"))
    assert jobs.agent_job(ctx, jid)["needs_reconciliation"]
    set_account(ctx, aid, archived_at=ctx.now())
    base = ctx.setting
    monkeypatch.setattr(ctx, "setting", lambda k: 1 if k == "max_batch_images" else base(k))
    assert jobs.queue_image(ctx, body)["status"] == "unknown"
    set_account(ctx, aid, archived_at=None)
    jobs.delete_job(ctx, jid)
    with pytest.raises(jobs.HTTPException) as exc:
        jobs.queue_image(ctx, body)
    assert exc.value.status_code == 409


def test_pressure_and_recovery(hub, monkeypatch):
    http, ctx = hub
    monkeypatch.setattr(admission, "measure", lambda: (450, 15))
    assert admission.budget(ctx, refresh=True)["slots"] == 0
    assert http.get("/api/health").json()["resource_reason"] == "memory_pressure"
    monkeypatch.setattr(admission, "measure", lambda: (4096, None))
    assert admission.budget(ctx, refresh=True)["slots"] == 0
    assert admission.budget(ctx, refresh=True)["slots"] == ctx.setting("global_max_inflight")
    monkeypatch.setenv("HUB_GALLERY_LIMIT_MB", "bad")
    assert admission.budget(ctx, refresh=True)["slots"] == 0
    assert admission.cooldown("2034-01-01T10:00:00") == "invalid_cooldown"
    assert admission.cooldown("oops") == "invalid_cooldown"


def test_review_and_identity(hub):
    http, ctx = hub
    row = dict(id="sample", status="completed", n=1, quality_rounds=1, quality_verdict="pass")
    img = dict(position=0, image_sha256="hash", image_width=10, image_height=10,
               image_format="png", image_bytes=100)
    for score in (3, 10):
        meta = {"review": {"overall": 10, "numbers_score": score, "verdict": "pass"}}
        out = jobs.serialize_job(ctx, row | {"quality_meta": json.dumps(meta)}, image_rows=[img])
        assert out["output_complete"] and out["images"][0]["image_id"] == "sample:0"
        assert out["review_passed"] == (score == 10)
    assert not jobs.serialize_job(ctx, row, image_rows=[])["output_complete"]


def test_mixed_fleet(hub, monkeypatch):
    http, ctx = hub
    now = ctx.now()
    rows = []
    ids = []
    for i in range(32):
        aid = str(uuid.uuid4())
        ids.append(aid)
        rows.append(dict(id=aid, name=f"demo-{i}", port=47000+i, api_secret="mock",
                         created_at=now, autostart=0, parallel_limit=1,
                         plan_meta=json.dumps(PAID), plan_label="plus", plan_checked_at=now))
    with ctx.engine.begin() as conn:
        conn.execute(ctx.accounts.insert(), rows)
    for aid in ids[:8]:
        free(ctx, aid, 20)
    set_account(ctx, ids[28], cooldown_until="2027-01-03T14:00:00")
    set_account(ctx, ids[29], identity_state="mismatch")
    set_account(ctx, ids[30], dispatch_enabled=0)
    set_account(ctx, ids[31], cooldown_until=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat())
    depth = min(20, max(2, int(os.environ.get("FLEET_DEPTH", "2"))))
    work = [dict(id=str(uuid.uuid4()), account_id=aid, prompt="sample",
                 status="queued", created_at=ctx.now(), aspect_ratio="1:1", n=1)
            for _ in range(depth) for aid in ids]
    with ctx.engine.begin() as conn:
        conn.execute(ctx.jobs.insert(), work)
    monkeypatch.setattr(admission, "measure", lambda: (4096, 1024))
    admission.budget(ctx, refresh=True)
    wakes = []
    monkeypatch.setattr(ctx, "wake_worker_async", lambda a: wakes.append(a["id"]) or True)
    assert ctx._wake_for_queue() == 2 and len(set(wakes)) == 2
    ctx.browser_waiting = []
    ctx.health_cache.update(dict.fromkeys(ids, True))
    seen = {}
    waves = []
    start = time.monotonic()
    proc = psutil.Process()
    initial = peak = proc.memory_info().rss
    def submit(fn, jid, account, *args):
        assert jid not in seen
        seen[jid] = account["id"]
    monkeypatch.setattr(ctx.pool, "submit", submit)
    while True:
        t = time.monotonic()
        n = ctx._dispatch_available()
        if not n:
            break
        waves.append(1000 * (time.monotonic() - t))
        assert n <= ctx.setting("global_max_inflight")
        assert max(ctx.active_per_account.values()) == 1
        with ctx.engine.begin() as conn:
            conn.execute(ctx.jobs.update().where(ctx.jobs.c.id.in_(ctx.active_jobs)).values(
                status="completed", finished_at=ctx.now()))
        ctx.active_jobs.clear()
        ctx.active_per_account.clear()
        peak = max(peak, proc.memory_info().rss)
    assert Counter(seen.values()) == Counter({a: depth for a in ids[:28]})
    assert http.get("/api/health").json()["accounts_invalid_cooldown"] == 1
    print(json.dumps(dict(simulated=True, accounts=32, submitted=len(seen), blocked=len(work)-len(seen),
                          seconds=round(time.monotonic()-start, 3), waves=len(waves),
                          p95_wave_ms=round(sorted(waves)[int(.95*(len(waves)-1))], 2),
                          peak_delta_mb=round((peak-initial)/1048576, 2))))
