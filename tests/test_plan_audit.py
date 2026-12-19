"""Stale plan snapshots must not deadlock: wake to re-verify, dispatch stays gated.

Live gap: a worker idle-stopped after the plan TTL would have `plan_status=unknown` and was
skipped by `_wake_for_queue`, so queued work could never trigger the signed-in plan probe
that refreshes a paid snapshot (or confirms a Free account for auto-removal). A repeated
audit also wakes stale stopped accounts (at most once per retry window), respecting an
operator Stop. Fresh never-verified accounts keep the old manual Start/login flow.
"""

import json
import time
import uuid
from datetime import datetime, timedelta, timezone

from starlette.testclient import TestClient

from helpers import auth, build_hub

PAID = {
    "plan": "plus",
    "label": "Plus",
    "active": True,
    "is_free": False,
    "plan_type": "plus",
    "subscription_plan": "chatgptplusplan",
    "source": "chatgpt-account-entitlement",
    "signed_in": True,
    "session_expires": "2027-03-17T00:00:00.000Z",
    "settings_confirmed": True,
}
FREE = {
    "plan": "free",
    "label": "Free",
    "active": False,
    "is_free": True,
    "plan_type": "guest",
    "subscription_plan": "chatgptguestplan",
    "source": "chatgpt-settings-page",
    "signed_in": True,
    "settings_confirmed": True,
}


def _meta(base, hours_ago=0.0):
    out = dict(base)
    out["checked_at"] = (
        datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    ).isoformat()
    return out


class _Ctx:
    pass


def _hub(monkeypatch, tmp_path):
    module, ctx = build_hub(
        monkeypatch, tmp_path, runtime_installed=False, plan_gate=True
    )
    return module, ctx


def _add(client, h, name):
    return client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=h
    ).json()["id"]


def _set_plan(ctx, aid, meta):
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.accounts.update()
            .where(ctx.accounts.c.id == aid)
            .values(
                plan_meta=json.dumps(meta),
                plan_label=(meta or {}).get("plan") or "unknown",
                plan_checked_at=(meta or {}).get("checked_at"),
            )
        )


def _queue(client, h, aid):
    res = client.post(
        "/api/generate",
        json={
            "account_id": aid,
            "prompt": f"audit probe {uuid.uuid4().hex[:6]}",
            "aspect_ratio": "1:1",
            "idempotency_key": uuid.uuid4().hex,
        },
        headers=h,
    )
    assert res.status_code in (200, 202), res.text
    return res.json()["id"]


def _job(client, h, jid):
    return client.get(f"/api/jobs/{jid}", headers=h).json()


def test_wake_for_queue_refreshes_stale_only_and_respects_operator_stop(monkeypatch, tmp_path):
    # Test the two eligible accounts with two cold-start slots, independent
    # of memory pressure on the CI host. Constrained slots have a separate test.
    monkeypatch.setattr("hub.admission.measure", lambda: (8192, 4096))
    module, ctx = _hub(monkeypatch, tmp_path)
    client = TestClient(module.app)
    if True:
        h = auth(client)
        stale_paid = _add(client, h, "Stale paid")
        stale_free = _add(client, h, "Stale free")
        fresh_free = _add(client, h, "Fresh free")
        unknown = _add(client, h, "Never verified")
        stopped = _add(client, h, "Operator stopped stale")
        _set_plan(ctx, stale_paid, _meta(PAID, 48))
        _set_plan(ctx, stale_free, _meta(FREE, 48))
        _set_plan(ctx, fresh_free, _meta(FREE, 1))
        _set_plan(ctx, stopped, _meta(PAID, 48))
        jobs = {
            name: _queue(client, h, aid)
            for name, aid in (
                ("stale_paid", stale_paid),
                ("stale_free", stale_free),
                ("fresh_free", fresh_free),
                ("unknown", unknown),
                ("stopped", stopped),
            )
        }
        for aid in (stale_paid, stale_free, fresh_free, unknown, stopped):
            ctx.health_cache[aid] = True
        ctx.suppressed_workers.add(stopped)
        woken = []
        monkeypatch.setattr(
            ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
        )
        submitted = []
        monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))

        assert ctx._wake_for_queue() == 2
        assert set(woken) == {stale_paid, stale_free}
        assert stopped not in woken
        # Stale/free/unknown never dispatch; only a fresh paid account could (none here).
        assert ctx._dispatch_available() == 0
        assert submitted == []
        assert _job(client, h, jobs["stale_paid"])["queue_reason"] == "plan_stale"
        assert _job(client, h, jobs["stale_free"])["queue_reason"] == "plan_stale"
        assert _job(client, h, jobs["fresh_free"])["queue_reason"] == "plan_free"
        assert _job(client, h, jobs["unknown"])["queue_reason"] == "plan_unverified"


def test_audit_wakes_stale_stopped_once_per_retry_window(monkeypatch, tmp_path):
    # Test the two eligible accounts with two cold-start slots, independent
    # of memory pressure on the CI host. Constrained slots have a separate test.
    monkeypatch.setattr("hub.admission.measure", lambda: (8192, 4096))
    module, ctx = _hub(monkeypatch, tmp_path)
    client = TestClient(module.app)
    if True:
        h = auth(client)
        stale_paid = _add(client, h, "Stale paid")
        stale_free = _add(client, h, "Stale free")
        fresh_paid = _add(client, h, "Fresh paid")
        unknown = _add(client, h, "Never verified")
        stopped = _add(client, h, "Operator stopped")
        archived = _add(client, h, "Archived stale")
        _set_plan(ctx, stale_paid, _meta(PAID, 48))
        _set_plan(ctx, stale_free, _meta(FREE, 48))
        _set_plan(ctx, fresh_paid, _meta(PAID, 1))
        _set_plan(ctx, stopped, _meta(PAID, 48))
        _set_plan(ctx, archived, _meta(PAID, 48))
        with ctx.engine.begin() as conn:
            conn.execute(
                ctx.accounts.update()
                .where(ctx.accounts.c.id == archived)
                .values(archived_at=datetime.now(timezone.utc).isoformat())
            )
        ctx.suppressed_workers.add(stopped)
        woken = []
        monkeypatch.setattr(
            ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
        )

        assert ctx._audit_stale_plans() == 2
        assert set(woken) == {stale_paid, stale_free}
        assert fresh_paid not in woken and unknown not in woken
        assert stopped not in woken and archived not in woken

        # One attempt per retry window: an immediate second tick must not churn browsers.
        assert ctx._audit_stale_plans() == 0
        assert set(woken) == {stale_paid, stale_free}

        # A running worker is skipped (it refreshes its own plan via _refresh_plans).
        class _Alive:
            def poll(self):
                return None

        ctx.plan_audit_attempts.clear()
        ctx.processes[stale_paid] = _Alive()
        assert ctx._audit_stale_plans() == 1
        assert set(woken) == {stale_paid, stale_free}  # only stale_free was woken again
        assert len(woken) == 3
        ctx.processes.pop(stale_paid, None)


def test_audit_is_bound_and_an_operator_stop_is_never_woken(monkeypatch, tmp_path):
    module, ctx = _hub(monkeypatch, tmp_path)
    client = TestClient(module.app)
    if True:
        h = auth(client)
        aid = _add(client, h, "Stopped stale")
        _set_plan(ctx, aid, _meta(PAID, 48))
        ctx.suppressed_workers.add(aid)
        woken = []
        monkeypatch.setattr(
            ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
        )
        assert hasattr(ctx, "_audit_stale_plans")
        assert ctx._audit_stale_plans() == 0
        assert woken == []


def test_fresh_probe_after_audit_restores_dispatch(monkeypatch, tmp_path):
    """Once the woken worker's probe saves a fresh paid snapshot, dispatch proceeds."""
    module, ctx = _hub(monkeypatch, tmp_path)
    client = TestClient(module.app)
    if True:
        h = auth(client)
        aid = _add(client, h, "Recovering")
        _set_plan(ctx, aid, _meta(PAID, 48))
        jid = _queue(client, h, aid)
        ctx.health_cache[aid] = True
        submitted = []
        monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
        woken = []
        monkeypatch.setattr(
            ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
        )
        assert ctx._audit_stale_plans() == 1 and woken == [aid]
        assert ctx._dispatch_available() == 0

        # The signed-in probe saves a fresh paid reading.
        _set_plan(ctx, aid, _meta(PAID, 0))
        assert ctx._audit_stale_plans() == 0
        assert ctx._dispatch_available() == 1
        assert len(submitted) == 1
        assert _job(client, h, jid)["status"] == "running"


def test_wake_after_stop_reprobes_plan_and_identity(monkeypatch, tmp_path):
    """A stopped/idle-reaped worker must not keep a cached 'connected' session state.

    Regression (2026-12-18 live): the audit woke a stale idle account, but session_states
    still cached 'connected' from before the reap, so connected -> connected produced no
    transition, no plan/identity refresh was scheduled, and the account stayed plan_stale
    until _refresh_plans 6h later. _track_session_states now drops non-running ids.
    """
    from hub import scheduler

    module, ctx = _hub(monkeypatch, tmp_path)
    with TestClient(module.app) as client:
        h = auth(client)
        aid = _add(client, h, "Woken stale")
        # Before the reap the scheduler observed a connected session for this worker.
        ctx.session_states = {aid: "connected"}
        # Worker stopped/reaped: no running targets -> cached state must be dropped.
        scheduler._track_session_states(ctx, [])
        assert aid not in ctx.session_states

        refreshed = []
        monkeypatch.setattr(
            scheduler,
            "_schedule_identity_refresh",
            lambda c, account_id: refreshed.append(account_id),
        )
        monkeypatch.setattr(ctx, "session_snapshot", lambda acc: {"state": "connected"})
        ctx.session_probe_active = False
        scheduler._track_session_states(ctx, [ctx.query_account(aid)])
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not refreshed:
            time.sleep(0.02)
        assert refreshed == [aid]
        assert ctx.session_states.get(aid) == "connected"

        # A tick that still sees the worker running does NOT re-trigger the refresh
        # (no repeated probes while connected -> connected).
        refreshed.clear()
        ctx.session_probe_active = False
        scheduler._track_session_states(ctx, [ctx.query_account(aid)])
        deadline = time.monotonic() + 0.5
        time.sleep(0.1)
        while time.monotonic() < deadline and refreshed:
            time.sleep(0.02)
        assert refreshed == []


def test_stale_free_account_preserved_after_fresh_probe(monkeypatch, tmp_path):
    """A stale Free reading is audited; once the fresh probe confirms Free it is preserved."""
    module, ctx = _hub(monkeypatch, tmp_path)
    client = TestClient(module.app)
    if True:
        h = auth(client)
        aid = _add(client, h, "Downgraded")
        _set_plan(ctx, aid, _meta(FREE, 48))
        woken = []
        monkeypatch.setattr(
            ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
        )
        assert ctx._audit_stale_plans() == 1 and woken == [aid]
        # Fresh signed-in Free -> sweep removes it (same as v0.20 behavior).
        _set_plan(ctx, aid, _meta(FREE, 0))
        from hub import plan_policy

        ctx.plan_policy_at = 0.0
        assert plan_policy.enforce_plan_policy(ctx) == 0
        assert aid in [a["id"] for a in client.get("/api/accounts", headers=h).json()]
