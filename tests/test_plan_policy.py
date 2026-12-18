"""Plan policy: only confirmed paid accounts may generate; Free accounts are removed
automatically; the owner is notified when no usable account remains.

These tests use ``build_hub(plan_gate=True)`` so the real ``plans`` classification and
purge sweep run (the shared fixture disables the gate for unrelated legacy tests).
"""

import json
import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from helpers import auth, build_hub
from hub import notices, plan_policy, plans, scheduler, workers


def _now():
    return datetime.now(timezone.utc).isoformat()


def _paid_meta(plan="plus"):
    return {
        "plan": plan,
        "label": plan.title(),
        "active": True,
        "is_free": False,
        "plan_type": plan,
        "subscription_plan": f"chatgpt{plan}plan",
        "signed_in": True,
        "session_expires": "2027-03-17T16:58:54.613Z",
        "source": "chatgpt-account-entitlement",
        "checked_at": _now(),
    }


def _free_meta(signed_in=True, session_expires="2027-03-17T16:58:54.613Z"):
    return {
        "plan": "free",
        "label": "Free",
        "active": False,
        "is_free": True,
        "plan_type": "guest",
        "subscription_plan": "chatgptguestplan",
        "previously_paid": False,
        "signed_in": signed_in,
        "session_expires": session_expires if signed_in else None,
        "source": "chatgpt-account-entitlement",
        "settings_confirmed": True,
        "checked_at": _now(),
    }


FREE = _free_meta()
PAID = _paid_meta()


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False, plan_gate=True)
    with TestClient(module.app) as http:
        ctx.stop_scheduler()
        yield http, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _add(http, headers, name, **payload):
    payload.setdefault("autostart", False)
    payload.setdefault("name", name)
    response = http.post("/api/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _set_plan(ctx, aid, meta, label=None):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts)
            .where(ctx.accounts.c.id == aid)
            .values(
                plan_meta=json.dumps(meta) if meta is not None else "",
                plan_label=label or (meta or {}).get("plan") or "unknown",
                plan_checked_at=(meta or {}).get("checked_at") or ctx.now(),
            )
        )


def _queue(http, headers, aid, prompt="plan policy job"):
    response = http.post(
        "/api/generate",
        json={"account_id": aid, "prompt": prompt, "aspect_ratio": "1:1"},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _sweep(ctx):
    ctx.plan_policy_at = 0.0
    return scheduler._enforce_plan_policy(ctx)


def _job(http, jid):
    return http.get(f"/api/jobs/{jid}").json()


# ---------------------------------------------------------------- pure classification
def test_plan_status_and_free_confirmation():
    assert plans.plan_status(PAID) == "paid"
    assert plans.plan_status(FREE) == "free"
    assert plans.plan_status({"plan": "unknown"}) == "unknown"
    assert plans.plan_status(None) == "unknown"
    assert plans.plan_status({"plan": "plus", "is_free": True}) == "free"

    # Auto-removal requires signed-in proof: a logged-out guest reading is never enough.
    assert plans.free_confirmed(FREE) is True
    assert plans.free_confirmed(_free_meta(signed_in=False)) is False
    assert plans.free_confirmed({**_free_meta(signed_in=False), "source": "other"}) is False
    legacy = dict(FREE)  # pre-signed_in snapshot that proved a session (session_expires)
    legacy.pop("signed_in")
    assert plans.free_confirmed(legacy) is True
    no_settings = dict(FREE)
    no_settings.pop("settings_confirmed")
    assert plans.free_confirmed(no_settings) is False  # entitlement-only Free never removes
    legacy_no_session = dict(legacy)
    legacy_no_session["session_expires"] = None
    legacy_no_session["source"] = "other"
    assert plans.free_confirmed(legacy_no_session) is False
    assert plans.free_confirmed(PAID) is False


def test_parse_entitlement_requires_signed_in_proof():
    guest = {
        "me": {"status": 200, "body": {"id": "ua-guest", "email": ""}},
        "check": {
            "status": 200,
            "body": {
                "accounts": {
                    "default": {
                        "account": {
                            "plan_type": "guest",
                            "plan_display_name": "Free",
                            "structure": "personal",
                            "has_previously_paid_subscription": False,
                        },
                        "entitlement": {
                            "subscription_plan": "chatgptguestplan",
                            "has_active_subscription": False,
                        },
                    }
                }
            },
        },
        "session": {"status": 200, "expires": None, "user": None},
    }
    parsed = plans.parse_entitlement(guest)
    assert parsed["signed_in"] is False
    assert plans.plan_status(parsed) == "free"
    assert plans.free_confirmed(parsed) is False

    signed = dict(guest)
    signed["session"] = {
        "status": 200,
        "expires": "2027-03-17T16:58:54.613Z",
        "user": {"id": "user-1", "email": "person@example.test"},
    }
    parsed_signed = plans.parse_entitlement(signed)
    assert parsed_signed["signed_in"] is True
    # Entitlement-only guest/Free is NOT enough (the personal endpoint can report guest
    # for a workspace-Plus member) — it must never trigger auto-removal.
    assert plans.free_confirmed(parsed_signed) is False

    settings_free = plans.merge(
        parsed_signed,
        {
            "plan": "free",
            "label": "Free",
            "source": "chatgpt-settings-page",
            "checked_at": _now(),
        },
    )
    assert settings_free["settings_confirmed"] is True
    assert plans.free_confirmed(settings_free) is True

    # Workspace settings override: a personal Free reading + Plus workspace plan = paid.
    merged = plans.merge(
        parsed_signed,
        {
            "plan": "plus",
            "label": "Plus",
            "source": "chatgpt-settings-page",
            "checked_at": _now(),
        },
    )
    assert plans.plan_status(merged) == "paid"
    assert merged["signed_in"] is True


def test_parse_settings_current_layout_and_email_fallback():
    """Current Settings -> Account text has a description line between Plan and its value.

    The old regex required only non-word characters between "Plan" and the plan word, so
    the real page ("Plan / The plan for your current workspace / Plus") was unreadable —
    every plan probe raised inside the email fallback too and no account was ever
    verified as Paid.
    """
    payload = {
        "page": {
            "workspaceId": "personal",
            "url": "https://chatgpt.com/settings/account",
            "title": "Settings",
            "text": (
                "Skip to content\nBack to app\nProfile\nHCY\nPlan\nThe plan for your "
                "current workspace\nPlus\nGPT builder profile\nEmail\nThe email address "
                "linked to your account\nperson@example.test\n"
            ),
        }
    }
    parsed = plans.parse_settings(payload)
    assert parsed["plan"] == "plus" and parsed["label"] == "Plus"
    assert parsed["workspace_id"] == "personal"
    assert parsed["email"] == "person@example.test"
    assert parsed["workspace_plan"] is False

    business = {
        "page": {
            "workspaceId": "ws-org-1",
            "text": "Plan\nThe plan for your current workspace\nBusiness\nEmail\norg@example.test\n",
        }
    }
    parsed_business = plans.parse_settings(business)
    assert parsed_business["plan"] == "business"
    assert parsed_business["workspace_plan"] is True
    assert parsed_business["email"] == "org@example.test"

    # No e-mail on the page: still readable, and the fallback regex must not crash.
    no_email = plans.parse_settings({"page": {"text": "Plan\nYour plan\nPlus"}})
    assert no_email["plan"] == "plus" and no_email["email"] is None

    # Legacy short layout keeps working.
    legacy = plans.parse_settings({"page": {"text": "Plan\nPlus\nEmail\nold@example.test"}})
    assert legacy["plan"] == "plus" and legacy["email"] == "old@example.test"

    assert plans.parse_settings({"page": {"text": "Settings only, no plan row"}}) is None


def test_plan_snapshot_merges_personal_plus_workspace_from_settings(monkeypatch):
    """Live scenario: entitlement says guest, Settings shows current workspace Plus."""
    entitlement_guest = {
        "me": {"status": 200, "body": {"id": "ua-1", "email": ""}},
        "check": {
            "status": 200,
            "body": {
                "accounts": {
                    "default": {
                        "account": {
                            "plan_type": "guest",
                            "plan_display_name": "Free",
                            "structure": "personal",
                        },
                        "entitlement": {
                            "subscription_plan": "chatgptguestplan",
                            "has_active_subscription": False,
                        },
                    }
                }
            },
        },
        "session": {
            "status": 200,
            "expires": "2027-03-17T18:57:31.270Z",
            "user": {"id": "user-1", "email": "person@example.test"},
        },
    }
    settings_payload = {
        "page": {
            "workspaceId": "personal",
            "url": "https://chatgpt.com/settings/account",
            "title": "Settings",
            "text": (
                "Plan\nThe plan for your current workspace\nPlus\nEmail\nThe email "
                "address linked to your account\nperson@example.test\n"
            ),
        }
    }

    def fake_get(url, **kwargs):
        if url.endswith("/login/plan"):
            return _FakeResponse(entitlement_guest)
        if url.endswith("/login/settings"):
            return _FakeResponse(settings_payload)
        return _FakeResponse({}, status=404)

    monkeypatch.setattr(workers.httpx, "get", fake_get)
    ctx = type("Ctx", (), {"upstream": lambda self, acc: "http://127.0.0.1:41000"})()
    acc = {"id": "acc-1", "api_secret": "secret", "port": 41000}
    plan = workers.plan_snapshot(ctx, acc)
    assert plan is not None
    assert plans.plan_status(plan) == "paid"
    assert plan["plan"] == "plus"
    assert plan["signed_in"] is True
    assert plan["workspace_id"] == "personal"
    assert plan["identity"]["email"] == "person@example.test"
    assert plan["identity"]["workspace"] == "personal"


class _FakeResponse:
    def __init__(self, data, status=200):
        self.status_code = status
        self._data = data

    def json(self):
        return self._data


def test_plan_snapshot_skips_logged_out_probe(monkeypatch):
    guest_payload = {
        "me": {"status": 200, "body": {"id": "ua-guest", "email": ""}},
        "check": {
            "status": 200,
            "body": {
                "accounts": {
                    "default": {
                        "account": {
                            "plan_type": "guest",
                            "plan_display_name": "Free",
                            "structure": "personal",
                        },
                        "entitlement": {
                            "subscription_plan": "chatgptguestplan",
                            "has_active_subscription": False,
                        },
                    }
                }
            },
        },
        "session": {"status": 200, "expires": None, "user": None},
    }
    calls = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs.get("url") or (args[0] if args else ""))
        return _FakeResponse(guest_payload)

    monkeypatch.setattr(workers.httpx, "get", fake_get)
    ctx = type(
        "Ctx",
        (),
        {"upstream": lambda self, acc: "http://127.0.0.1:41000"},
    )()
    acc = {"id": "acc-1", "api_secret": "secret", "port": 41000}
    assert workers.plan_snapshot(ctx, acc) is None
    assert len(calls) == 1  # never asked the settings page for a logged-out probe

    # A signed-in reading is accepted (free + settings unavailable).
    signed_payload = json.loads(json.dumps(guest_payload))
    signed_payload["session"] = {
        "status": 200,
        "expires": "2027-03-17T16:58:54.613Z",
        "user": {"id": "user-1", "email": "person@example.test"},
    }

    def fake_get_signed(url, **kwargs):
        if url.endswith("/login/plan"):
            return _FakeResponse(signed_payload)
        return _FakeResponse({"error": "x"}, status=500)

    monkeypatch.setattr(workers.httpx, "get", fake_get_signed)
    # Entitlement guest + unavailable Settings page: never persist an entitlement-only Free
    # snapshot (that exact path auto-removed a live Plus account on 2026-12-17).
    assert workers.plan_snapshot(ctx, acc) is None


def test_plan_snapshot_free_needs_settings_confirmation(monkeypatch):
    """Settings page must explicitly confirm Free; retries cover a transient miss."""
    entitlement_guest = {
        "me": {"status": 200, "body": {"id": "ua-1", "email": ""}},
        "check": {
            "status": 200,
            "body": {
                "accounts": {
                    "default": {
                        "account": {
                            "plan_type": "guest",
                            "plan_display_name": "Free",
                            "structure": "personal",
                        },
                        "entitlement": {
                            "subscription_plan": "chatgptguestplan",
                            "has_active_subscription": False,
                        },
                    }
                }
            },
        },
        "session": {
            "status": 200,
            "expires": "2027-03-17T18:57:31.270Z",
            "user": {"id": "user-1", "email": "person@example.test"},
        },
    }
    settings_free = {
        "page": {
            "workspaceId": "personal",
            "url": "https://chatgpt.com/settings/account",
            "title": "Settings",
            "text": "Plan\nThe plan for your current workspace\nFree\nEmail\nperson@example.test\n",
        }
    }
    calls = []

    def fake_get(url, **kwargs):
        if url.endswith("/login/plan"):
            return _FakeResponse(entitlement_guest)
        calls.append(url)
        if len(calls) == 1:
            return _FakeResponse({"error": "transient"}, status=502)  # first settings try fails
        return _FakeResponse(settings_free)

    monkeypatch.setattr(workers.httpx, "get", fake_get)
    ctx = type("Ctx", (), {"upstream": lambda self, acc: "http://127.0.0.1:41000"})()
    acc = {"id": "acc-1", "api_secret": "secret", "port": 41000}
    plan = workers.plan_snapshot(ctx, acc)
    assert len(calls) == 2  # retried the Settings page once
    assert plan is not None
    assert plan["plan"] == "free"
    assert plan["settings_confirmed"] is True
    assert plan["identity"]["email"] == "person@example.test"
    assert plans.free_confirmed(plan) is True


# ---------------------------------------------------------------- dispatch gate
def test_only_paid_accounts_dispatch_and_wake(hub, monkeypatch):
    http, ctx = hub
    h = auth(http)
    paid = _add(http, h, "Paid A")
    free = _add(http, h, "Free B")
    pending = _add(http, h, "Pending C")
    legacy_free = _add(http, h, "Legacy free D")
    _set_plan(ctx, paid, PAID)
    _set_plan(ctx, free, FREE)
    _set_plan(ctx, legacy_free, _free_meta(signed_in=False) | {"session_expires": None})
    jobs = {name: _queue(http, h, aid) for name, aid in (
        ("paid", paid), ("free", free), ("pending", pending), ("legacy", legacy_free)
    )}

    submitted = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
    for aid in (paid, free, pending, legacy_free):
        ctx.health_cache[aid] = True

    # Wake only considers queued work: only the paid account's queued job wakes it.
    woken = []
    monkeypatch.setattr(
        ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
    )
    assert ctx._wake_for_queue() == 1
    assert woken == [paid]

    assert ctx._dispatch_available() == 1
    assert len(submitted) == 1
    assert submitted[0][1] == jobs["paid"]
    assert _job(http, jobs["paid"])["status"] == "running"
    for key in ("free", "pending", "legacy"):
        assert _job(http, jobs[key])["status"] == "queued"

    # Queue reasons mirror the gate (paid job is now running, not queued).
    assert _job(http, jobs["free"])["queue_reason"] == "plan_free"
    assert _job(http, jobs["pending"])["queue_reason"] == "plan_unverified"
    assert _job(http, jobs["legacy"])["queue_reason"] == "plan_unverified"


# ---------------------------------------------------------------- auto-removal
def test_auto_removes_free_account_keeps_history_and_notifies_owner(hub):
    http, ctx = hub
    h = auth(http)
    paid = _add(http, h, "Paid keeper")
    _set_plan(ctx, paid, PAID)
    free = _add(http, h, "Free leaver")
    http.put(
        f"/api/accounts/{free}/auto-login",
        json={
            "email": "free@example.test",
            "password": "x" * 12,
            "totp_secret": "JBSWY3DPEHPK3PXP",
        },
        headers=h,
    )
    _set_plan(ctx, free, FREE)
    queued = _queue(http, h, free, "queued on free")

    # A historical completed job with a gallery file on the free account.
    hist_id = "11111111-2222-3333-4444-555555555555"
    image_file = f"{hist_id}-1.png"
    (ctx.DATA / "gallery").mkdir(parents=True, exist_ok=True)
    (ctx.DATA / "gallery" / image_file).write_bytes(b"\x89PNG\r\n\x1a\nhistory")
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=hist_id,
                account_id=free,
                prompt="old delivered image",
                aspect_ratio="1:1",
                quality_preference="best",
                n=1,
                status="completed",
                image_file=image_file,
                created_at=ctx.now(),
                finished_at=ctx.now(),
            )
        )
        conn.execute(
            ctx.job_images.insert().values(
                id="22222222-3333-4444-5555-666666666666",
                job_id=hist_id,
                position=0,
                image_file=image_file,
                stored_at=ctx.now(),
                image_format="png",
                image_bytes=15,
            )
        )

    assert (ctx.DATA / "accounts" / free / "auto-login.json").is_file()
    assert _sweep(ctx) == 1

    ids = [a["id"] for a in http.get("/api/accounts", headers=h).json()]
    assert free not in ids and paid in ids
    assert not (ctx.DATA / "accounts" / free).exists()
    assert not (ctx.DATA / "accounts" / free / "auto-login.json").exists()

    canceled = _job(http, queued)
    assert canceled["status"] == "canceled"
    assert plan_policy.FREE_REMOVED_ERROR in canceled["error"]
    assert canceled["finished_at"]

    # History and gallery files survive the account removal.
    history = _job(http, hist_id)
    assert history["status"] == "completed"
    assert (ctx.DATA / "gallery" / image_file).is_file()
    gallery = http.get("/api/gallery", headers=h).json()
    assert any(item["job_id"] == hist_id for item in gallery["items"])

    # Audit (counts only) + owner notice.
    with ctx.engine.connect() as conn:
        audits = [
            dict(r)
            for r in conn.execute(
                select(ctx.control_audit).where(
                    ctx.control_audit.c.action == "account.auto_removed_free"
                )
            ).mappings()
        ]
    assert audits and json.loads(audits[-1]["detail"])["count"] == 1
    assert json.loads(audits[-1]["detail"])["queued_canceled"] == 1

    notices_body = http.get("/api/notices", headers=h).json()
    kinds = [n["kind"] for n in notices_body["items"]]
    assert "free_accounts_removed" in kinds
    open_no_paid = [
        n
        for n in notices_body["items"]
        if n["kind"] == "no_paid_accounts" and n["acknowledged_at"] is None
    ]
    assert open_no_paid == [], "a paid account is usable, so no open no-paid notice may exist"
    assert notices_body["unread"] >= 1
    assert http.get("/api/health").json()["accounts_paid"] == 1
    assert http.get("/api/health").json()["no_paid_accounts"] is False


def test_free_account_with_running_job_is_deferred_then_removed(hub):
    http, ctx = hub
    h = auth(http)
    free = _add(http, h, "Busy free")
    _set_plan(ctx, free, FREE)
    jid = _queue(http, h, free)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs).where(ctx.jobs.c.id == jid).values(status="running", started_at=ctx.now())
        )
    assert _sweep(ctx) == 0
    assert free in [a["id"] for a in http.get("/api/accounts", headers=h).json()]
    assert _job(http, jid)["status"] == "running"

    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs).where(ctx.jobs.c.id == jid).values(status="completed", finished_at=ctx.now())
        )
    assert _sweep(ctx) == 1
    assert free not in [a["id"] for a in http.get("/api/accounts", headers=h).json()]
    assert _job(http, jid)["status"] == "completed"


def test_logged_out_free_reading_is_never_auto_removed(hub):
    http, ctx = hub
    h = auth(http)
    aid = _add(http, h, "Unproven free")
    _set_plan(ctx, aid, _free_meta(signed_in=False) | {"session_expires": None})
    jid = _queue(http, h, aid)
    assert _sweep(ctx) == 0
    assert aid in [a["id"] for a in http.get("/api/accounts", headers=h).json()]
    assert _job(http, jid)["queue_reason"] == "plan_unverified"
    ctx.health_cache[aid] = True
    monkeypatch = pytest.MonkeyPatch()
    submitted = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
    try:
        assert ctx._dispatch_available() == 0
    finally:
        monkeypatch.undo()
    assert submitted == []


def test_no_paid_accounts_notice_and_health_then_resolved(hub):
    http, ctx = hub
    h = auth(http)
    a = _add(http, h, "Free one")
    b = _add(http, h, "Free two")
    _set_plan(ctx, a, FREE)
    _set_plan(ctx, b, FREE)

    assert _sweep(ctx) == 2
    assert http.get("/api/accounts", headers=h).json() == []
    health = http.get("/api/health").json()
    assert health["accounts_paid"] == 0
    assert health["no_paid_accounts"] is True
    assert health["notices_unread"] >= 1

    body = http.get("/api/notices", headers=h).json()
    no_paid = [n for n in body["items"] if n["kind"] == "no_paid_accounts"]
    assert no_paid and "هیچ اکانت" in no_paid[0]["message"]

    # Adding a verified paid account auto-resolves the "no account" notice.
    c = _add(http, h, "Paid back")
    _set_plan(ctx, c, PAID)
    assert _sweep(ctx) == 0
    health = http.get("/api/health").json()
    assert health["accounts_paid"] == 1 and health["no_paid_accounts"] is False
    remaining = [n for n in http.get("/api/notices", headers=h).json()["items"] if n["kind"] == "no_paid_accounts"]
    assert all(n["acknowledged_at"] is not None for n in remaining)


def test_notices_api_requires_admin_and_acknowledges(hub):
    http, ctx = hub
    h = auth(http)
    a = _add(http, h, "Free only")
    _set_plan(ctx, a, FREE)
    _sweep(ctx)

    with TestClient(http.app) as anon:
        assert anon.get("/api/notices").status_code == 401
        assert anon.post("/api/notices/ack-all").status_code == 401

    body = http.get("/api/notices", headers=h).json()
    assert body["unread"] >= 1
    notice_id = body["items"][0]["id"]
    # The session cookie alone is not enough for mutations: CSRF is required too.
    assert http.post("/api/notices/ack-all", headers={}).status_code == 403
    assert http.post(f"/api/notices/{notice_id}/ack", headers={}).status_code == 403
    ack = http.post(f"/api/notices/{notice_id}/ack", headers={"x-csrf-token": h["x-csrf-token"]})
    assert ack.status_code == 200 and ack.json()["ok"] is True
    assert http.post("/api/notices/ack-all", headers=h).status_code == 200
    after = http.get("/api/notices", headers=h).json()
    assert after["unread"] == 0
    assert http.get("/api/health").json()["notices_unread"] == 0
    assert http.post("/api/notices/does-not-exist/ack", headers=h).status_code == 404


def test_enforce_plan_policy_interval_and_errors_are_fail_open(hub, monkeypatch):
    http, ctx = hub
    h = auth(http)
    free = _add(http, h, "Free interval")
    _set_plan(ctx, free, FREE)
    ctx.plan_policy_at = 0.0
    # First call removes; an immediate second call is throttled by the interval.
    assert scheduler._enforce_plan_policy(ctx) == 1
    assert scheduler._enforce_plan_policy(ctx) == 0

    class _BrokenEngine:
        def connect(self):
            raise RuntimeError("db down")

    broken = type("Ctx", (), {"engine": _BrokenEngine(), "plan_policy_at": 0.0})()
    assert scheduler._enforce_plan_policy(broken) == 0

# ---------------------------------------------------------------- plan staleness (24h TTL)
def _stale(meta, hours=48):
    out = dict(meta)
    out["checked_at"] = (
        datetime.now(timezone.utc) - timedelta(hours=hours)
    ).isoformat()
    return out


def test_stale_snapshots_are_not_trusted():
    stale_paid = _stale(PAID)
    stale_free = _stale(FREE)
    assert plans.plan_status(stale_paid) == "paid"  # pure classification ignores age
    assert plans.plan_status(stale_free) == "free"
    assert plans.plan_is_stale(stale_paid) is True
    assert plans.plan_is_stale(_stale(FREE, hours=1)) is False
    assert plans.account_plan_status({"plan_meta": json.dumps(stale_paid)}) == "unknown"
    assert plans.account_plan_stale({"plan_meta": json.dumps(stale_paid)}) is True
    assert plans.free_confirmed(stale_free) is False  # never delete on a stale Free reading
    assert plans.free_confirmed(_stale(FREE, hours=1)) is True
    # Missing timestamps: a plan summary without a check time is treated as stale.
    no_time = {k: v for k, v in PAID.items() if k != "checked_at"}
    assert plans.plan_is_stale(no_time) is True
    assert plans.account_plan_status({"plan_meta": json.dumps(no_time)}) == "unknown"
    # No snapshot at all is "unknown", not "stale".
    assert plans.account_plan_stale({"plan_meta": ""}) is False


def test_stale_paid_snapshot_blocks_dispatch_but_wakes_for_recheck(hub, monkeypatch):
    """Dispatch waits for a fresh probe, but the stale worker IS woken to refresh it.

    A stale idle account must not deadlock: queued work wakes it so the signed-in probe can
    save a fresh paid reading (or confirm Free for auto-removal), then dispatch proceeds.
    """
    http, ctx = hub
    h = auth(http)
    aid = _add(http, h, "Stale paid")
    _set_plan(ctx, aid, _stale(PAID))
    jid = _queue(http, h, aid)

    ctx.health_cache[aid] = True
    submitted = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
    woken = []
    monkeypatch.setattr(
        ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
    )

    assert ctx._dispatch_available() == 0
    assert submitted == []
    assert ctx._wake_for_queue() == 1
    assert woken == [aid]
    assert _job(http, jid)["status"] == "queued"
    assert _job(http, jid)["queue_reason"] == "plan_stale"

    account = [a for a in http.get("/api/accounts", headers=h).json() if a["id"] == aid][0]
    assert account["plan_status"] == "unknown"
    assert account["plan_stale"] is True
    health = http.get("/api/health").json()
    assert health["accounts_paid"] == 0
    assert health["accounts_plan_stale"] == 1
    assert health["no_paid_accounts"] is True

    # A fresh signed-in reading restores dispatchability.
    _set_plan(ctx, aid, PAID)
    assert ctx._dispatch_available() == 1
    assert len(submitted) == 1
    assert _job(http, jid)["status"] == "running"
    health = http.get("/api/health").json()
    assert health["accounts_paid"] == 1
    assert health["accounts_plan_stale"] == 0
    assert health["no_paid_accounts"] is False


def test_stale_free_snapshot_is_not_auto_removed(hub):
    http, ctx = hub
    h = auth(http)
    aid = _add(http, h, "Stale free")
    _set_plan(ctx, aid, _stale(FREE))
    jid = _queue(http, h, aid)

    assert _sweep(ctx) == 0
    assert aid in [a["id"] for a in http.get("/api/accounts", headers=h).json()]
    assert _job(http, jid)["queue_reason"] == "plan_stale"
    health = http.get("/api/health").json()
    assert health["accounts_plan_stale"] == 1
    assert health["accounts_paid"] == 0

    # Once refreshed, a confirmed Free account is removed as usual.
    _set_plan(ctx, aid, FREE)
    assert _sweep(ctx) == 1
    assert http.get("/api/accounts", headers=h).json() == []
