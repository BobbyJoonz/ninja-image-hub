"""Regression tests for the P1 identity gate and account-integrity hardening.

Every test covers a failure that used to pass silently: dispatch while the signed-in
account was wrong, "verified" without an expected e-mail, no identity re-read after a
mid-run auto-login, duplicate accounts, loose project URLs and leftover overlay originals.
"""
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import auth, build_hub  # noqa: E402


class _FakeProc:
    """Minimal stand-in for a running worker process (the scheduler only calls poll)."""

    pid = 424242

    def poll(self):
        return None

    def terminate(self):
        return None

    def kill(self):
        return None

    def wait(self, timeout=None):
        return 0


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        # Tests drive the scheduler by hand; a live tick would race health_cache and the
        # identity transitions asserted below.
        ctx.stop_scheduler()
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _create(client, headers, **payload):
    payload.setdefault("autostart", False)
    return client.post("/api/accounts", json=payload, headers=headers)


def _account_ids(client):
    return {row["name"]: row["id"] for row in client.get("/api/accounts").json()}


def _set_account(ctx, account_id, **values):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts).where(ctx.accounts.c.id == account_id).values(**values)
        )


def _queue(client, headers, account_id, prompt="queued integrity job"):
    response = client.post(
        "/api/generate",
        json={"account_id": account_id, "prompt": prompt, "aspect_ratio": "1:1"},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _job_status(client, job_id):
    return client.get(f"/api/jobs/{job_id}").json()["status"]


# --------------------------------------------------------------- 1. identity gate
@pytest.mark.parametrize("state", ["mismatch", "workspace_changed"])
def test_identity_blocked_accounts_never_dispatch_or_wake(hub, monkeypatch, state):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Blocked").json()["id"]
    jid = _queue(client, h, aid)
    _set_account(ctx, aid, identity_state=state)

    submitted = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
    ctx.health_cache[aid] = True
    assert ctx._dispatch_available() == 0
    assert submitted == []
    assert _job_status(client, jid) == "queued"  # the job waits, it is not failed

    woken = []
    monkeypatch.setattr(
        ctx, "wake_worker_async", lambda acc, **k: woken.append(acc["id"]) or True
    )
    assert ctx._wake_for_queue() == 0
    assert woken == []


@pytest.mark.parametrize("state", ["unknown", "verified", "confirmed"])
def test_unknown_identity_is_not_a_dispatch_gate(hub, monkeypatch, state):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name=f"Allowed {state}").json()["id"]
    jid = _queue(client, h, aid)
    _set_account(ctx, aid, identity_state=state)

    submitted = []
    monkeypatch.setattr(ctx.pool, "submit", lambda *a, **k: submitted.append(a))
    ctx.health_cache[aid] = True
    assert ctx._dispatch_available() == 1
    assert len(submitted) == 1
    assert _job_status(client, jid) == "running"


def test_health_counts_identity_blocked_accounts(hub):
    client, ctx = hub
    h = auth(client)
    for name in ("Mismatched", "Workspace changed", "Unknown identity"):
        _create(client, h, name=name)
    ids = _account_ids(client)
    _set_account(ctx, ids["Mismatched"], identity_state="mismatch")
    _set_account(ctx, ids["Workspace changed"], identity_state="workspace_changed")
    body = client.get("/api/health").json()
    assert body["accounts_identity_blocked"] == 2
    assert "Mismatched" not in client.get("/api/health").text


# ----------------------------------------------------- 2. verified needs an expected e-mail
def test_verified_requires_an_expected_email(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="No expected identity").json()["id"]
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: {
            "plan": "plus",
            "identity": {
                "email": "someone@example.com",
                "workspace": "ws-1",
                "checked_at": "2026-01-01T00:00:00+00:00",
            },
        },
    )
    res = client.post(f"/api/accounts/{aid}/identity/verify", headers=h)
    assert res.status_code == 200, res.text
    row = res.json()
    assert row["identity_email"] == "someone@example.com"
    assert row["identity_state"] == "unknown"  # previously falsely "verified"


def test_operator_confirmed_identity_survives_without_expected_email(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Confirmed manually").json()["id"]
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: {
            "plan": "plus",
            "identity": {
                "email": "someone@example.com",
                "workspace": "ws-1",
                "checked_at": "2026-01-01T00:00:00+00:00",
            },
        },
    )
    assert (
        client.post(f"/api/accounts/{aid}/identity/verify", headers=h).json()[
            "identity_state"
        ]
        == "unknown"
    )
    confirmed = client.post(f"/api/accounts/{aid}/identity/confirm", headers=h)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["identity_state"] == "confirmed"
    again = client.post(f"/api/accounts/{aid}/identity/verify", headers=h)
    assert again.json()["identity_state"] == "confirmed"


def test_workspace_change_still_blocks_without_expected_email(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Workspace drift").json()["id"]
    detected = {"workspace": "ws-1"}
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: {
            "plan": "plus",
            "identity": {
                "email": "someone@example.com",
                "workspace": detected["workspace"],
                "checked_at": "2026-01-01T00:00:00+00:00",
            },
        },
    )
    first = client.post(f"/api/accounts/{aid}/identity/verify", headers=h).json()
    assert first["identity_state"] == "unknown"
    assert first["identity_workspace"] == "ws-1"

    detected["workspace"] = "ws-2"
    second = client.post(f"/api/accounts/{aid}/identity/verify", headers=h).json()
    assert second["identity_state"] == "workspace_changed"


def test_expected_email_mismatch_wins_even_after_confirmation(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(
        client, h, name="Expected wins", email_label="expected@example.com"
    ).json()["id"]
    detected = {"email": "other@example.com"}
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: {
            "plan": "plus",
            "identity": {
                "email": detected["email"],
                "workspace": "ws-1",
                "checked_at": "2026-01-01T00:00:00+00:00",
            },
        },
    )
    assert (
        client.post(f"/api/accounts/{aid}/identity/verify", headers=h).json()[
            "identity_state"
        ]
        == "mismatch"
    )
    assert (
        client.post(f"/api/accounts/{aid}/identity/confirm", headers=h).json()[
            "identity_state"
        ]
        == "confirmed"
    )
    detected["email"] = "third@example.com"
    assert (
        client.post(f"/api/accounts/{aid}/identity/verify", headers=h).json()[
            "identity_state"
        ]
        == "mismatch"
    )


def test_worker_identity_helper_delegates_to_the_shared_rule(hub):
    """workers.expected_identity / identity_state_for are a thin wrapper now."""
    from hub.workers import expected_identity, identity_state_for

    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Worker helper").json()["id"]
    account = ctx.query_account(aid)
    assert expected_identity(ctx, account) == {"email": ""}
    assert identity_state_for(ctx, account, "someone@example.com", "ws-1") == "unknown"

    labelled = _create(
        client, h, name="Worker labelled", email_label="right@example.com"
    ).json()["id"]
    account = ctx.query_account(labelled)
    assert expected_identity(ctx, account) == {"email": "right@example.com"}
    assert identity_state_for(ctx, account, "RIGHT@example.com", "ws-1") == "verified"
    assert identity_state_for(ctx, account, "wrong@example.com", "ws-1") == "mismatch"


# --------------------------------------- 3. identity refresh after a mid-run auto-login
def test_health_does_not_refresh_identity_without_a_worker(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="No worker").json()["id"]
    calls = []
    monkeypatch.setattr(
        ctx, "session_snapshot", lambda account: {"state": "connected", "blocker": None}
    )
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: calls.append(account["id"]) or {"plan": "plus"},
    )
    monkeypatch.setattr(
        ctx,
        "save_detected_plan",
        lambda account_id, plan: calls.append(("saved", account_id)),
    )
    for _ in range(2):
        ctx._refresh_health()
    time.sleep(0.1)
    assert calls == []
    assert ctx.health_cache.get(aid) is False


def test_mid_run_auto_login_schedules_background_identity_refresh(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Auto login").json()["id"]
    ctx.processes[aid] = _FakeProc()
    monkeypatch.setattr(ctx, "upstream_probe", lambda account: True)
    session = {"state": "unverified", "blocker": "credentials_rejected"}
    monkeypatch.setattr(ctx, "session_snapshot", lambda account: dict(session))

    started = threading.Event()
    saved = threading.Event()
    gate = threading.Event()
    results = []

    def slow_plan(account):
        started.set()
        assert gate.wait(3.0)
        return {
            "plan": "plus",
            "identity": {
                "email": "a@example.com",
                "workspace": "ws-1",
                "checked_at": "2026-01-01T00:00:00+00:00",
            },
        }

    def save(account_id, plan):
        results.append((account_id, plan))
        saved.set()

    monkeypatch.setattr(ctx, "plan_snapshot", slow_plan)
    monkeypatch.setattr(ctx, "save_detected_plan", save)

    # First tick: the session is still unverified, so nothing is scheduled.
    ctx._refresh_health()
    assert not started.wait(0.3)

    # Auto-login completes: the session flips to connected.
    session["state"] = "connected"
    session["blocker"] = None
    before = time.monotonic()
    ctx._refresh_health()
    elapsed = time.monotonic() - before
    assert elapsed < 1.0, "the scheduler tick must not wait for the upstream plan read"
    assert started.wait(2.0), "identity refresh was not scheduled in the background"
    gate.set()
    assert saved.wait(2.0), "identity refresh did not persist the detected plan"
    assert results and results[0][0] == aid
    assert results[0][1]["identity"]["email"] == "a@example.com"
    ctx.processes.pop(aid, None)


def test_background_identity_refresh_skips_when_worker_disappeared(hub, monkeypatch):
    from hub import scheduler as scheduler_module

    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Gone worker").json()["id"]
    calls = []
    monkeypatch.setattr(
        ctx,
        "plan_snapshot",
        lambda account: calls.append(account["id"]) or {"plan": "plus"},
    )
    monkeypatch.setattr(
        ctx,
        "save_detected_plan",
        lambda account_id, plan: calls.append(("saved", account_id)),
    )
    # The account exists but no worker is running: the background refresh is a no-op.
    assert scheduler_module._refresh_identity_now(ctx, aid) is False
    scheduler_module._schedule_identity_refresh(ctx, aid)
    time.sleep(0.15)
    assert calls == []

    # With a running worker it reads and saves the plan.
    ctx.processes[aid] = _FakeProc()
    assert scheduler_module._refresh_identity_now(ctx, aid) is True
    assert calls == [aid, ("saved", aid)]
    ctx.processes.pop(aid, None)


# ------------------------------------------------------------- 4. duplicate accounts
def test_duplicate_account_name_is_rejected(hub):
    client, ctx = hub
    h = auth(client)
    first = _create(client, h, name="Studio")
    assert first.status_code == 201, first.text
    dup = _create(client, h, name="Studio")
    assert dup.status_code == 409
    assert "already" in dup.json()["detail"].lower()
    assert _create(client, h, name="  studio  ").status_code == 409
    assert len(client.get("/api/accounts").json()) == 1

    second = _create(client, h, name="Other").json()
    res = client.patch(
        f"/api/accounts/{second['id']}", json={"name": "Studio"}, headers=h
    )
    assert res.status_code == 409
    current = next(
        a for a in client.get("/api/accounts").json() if a["id"] == second["id"]
    )
    assert current["name"] == "Other"


def test_duplicate_email_label_is_rejected_case_insensitively(hub):
    client, ctx = hub
    h = auth(client)
    assert _create(client, h, name="First", email_label="Lab@Example.com").status_code == 201
    dup = _create(client, h, name="Second", email_label="lab@example.com")
    assert dup.status_code == 409
    assert "already" in dup.json()["detail"].lower()

    # Empty labels are not identities and may repeat.
    third = _create(client, h, name="Third", email_label="").json()
    fourth = _create(client, h, name="Fourth", email_label="").json()
    assert third["email_label"] == "" and fourth["email_label"] == ""
    # Editing onto a taken label is rejected too.
    res = client.patch(
        f"/api/accounts/{third['id']}",
        json={"name": "Third", "email_label": "LAB@example.com"},
        headers=h,
    )
    assert res.status_code == 409
    current = next(
        a for a in client.get("/api/accounts").json() if a["id"] == third["id"]
    )
    assert current["email_label"] == ""


def test_duplicate_name_and_label_checks_include_archived_accounts(hub):
    client, ctx = hub
    h = auth(client)
    first = _create(client, h, name="Archived name", email_label="arch@example.com").json()
    assert client.post(f"/api/accounts/{first['id']}/archive", headers=h).status_code == 200
    assert _create(client, h, name="Archived name").status_code == 409
    assert (
        _create(client, h, name="Fresh name", email_label="ARCH@example.com").status_code
        == 409
    )


def test_duplicate_auto_login_email_is_rejected(hub):
    client, ctx = hub
    h = auth(client)
    a = _create(client, h, name="Auto A").json()
    b = _create(client, h, name="Auto B", email_label="label-b@example.com").json()
    ok = client.put(
        f"/api/accounts/{a['id']}/auto-login",
        headers=h,
        json={"email": "Bot@Example.com", "password": "first-secret"},
    )
    assert ok.status_code == 200, ok.text
    dup = client.put(
        f"/api/accounts/{b['id']}/auto-login",
        headers=h,
        json={"email": "bot@example.com", "password": "second-secret"},
    )
    assert dup.status_code == 409
    assert "already" in dup.json()["detail"].lower()
    assert not (ctx.DATA / "accounts" / b["id"] / "auto-login.json").exists()

    # The same account may still update its own credentials.
    again = client.put(
        f"/api/accounts/{a['id']}/auto-login",
        headers=h,
        json={"email": "BOT@example.com", "password": "updated-secret"},
    )
    assert again.status_code == 200, again.text

    # Another account's e-mail label is the same identity and blocks auto-login too.
    client.patch(
        f"/api/accounts/{b['id']}",
        headers=h,
        json={"name": "Auto B", "email_label": "right-b@example.com"},
    )
    labelled = client.put(
        f"/api/accounts/{a['id']}/auto-login",
        headers=h,
        json={"email": "right-b@example.com", "password": "x"},
    )
    assert labelled.status_code == 409

    # And a new account may not take an e-mail another account uses for auto-login.
    clash = _create(client, h, name="Auto C", email_label="bot@example.com")
    assert clash.status_code == 409


# ------------------------------------------------------------ 5. strict project_url
@pytest.mark.parametrize(
    "bad",
    [
        "https://chatgpt.com/x?next=/g/",
        "https://evil.chatgpt.com/g/g-p-abc123/project",
        "https://chatgpt.com.evil.example/g/g-p-abc123/project",
        "http://chatgpt.com/g/g-p-abc123/project",
        "https://user:pass@chatgpt.com/g/g-p-abc123/project",
        "https://user@chatgpt.com/g/g-p-abc123/project",
        "https://chatgpt.com/g/g-p-abc123/project?foo=1",
        "https://chatgpt.com/g/g-p-abc123/project?",
        "https://chatgpt.com/g/g-p-abc123/project#fragment",
        "https://chatgpt.com/g/g-p-abc123/project#",
        "https://chatgpt.com:443/g/g-p-abc123/project",
        "https://chatgpt.com/",
        "https://chatgpt.com/g/",
        "https://chatgpt.com/g/not-a-project",
        "https://chatgpt.com/g/g-p-abc123/c/conv-1",
        "https://chatgpt.com/g/g-p-abc123/project/extra",
        "https://chatgpt.com/g/g-p-%2e%2e/project",
        "https://chatgpt.com/g/g-p-abc123/project\nnext",
        "https://chatgpt.com\\@evil.example/g/g-p-abc123/project",
        "javascript:alert(1)//chatgpt.com/g/g-p-abc123/project",
    ],
)
def test_project_url_rejects_loose_or_redirect_urls(hub, bad):
    client, ctx = hub
    h = auth(client)
    res = _create(client, h, name="Bad project", project_url=bad)
    assert res.status_code == 422, (bad, res.text)
    assert client.get("/api/accounts").json() == []


@pytest.mark.parametrize(
    "good",
    [
        "https://chatgpt.com/g/g-p-abc123-ninja-image-hub/project",
        "https://chatgpt.com/g/g-p-682d0b1a1234567890abcdef/project",
        "https://chatgpt.com/g/g-p-abc123/project/",
        "  https://chatgpt.com/g/g-p-ABC_123-x/project  ",
    ],
)
def test_project_url_accepts_strict_project_urls(hub, good):
    client, ctx = hub
    h = auth(client)
    res = _create(client, h, name="Good project", project_url=good)
    assert res.status_code == 201, res.text
    assert res.json()["project_url"] == good.strip()


def test_edit_account_rejects_a_loose_project_url(hub):
    client, ctx = hub
    h = auth(client)
    good = "https://chatgpt.com/g/g-p-abc123/project"
    aid = _create(client, h, name="Project edit", project_url=good).json()["id"]
    res = client.patch(
        f"/api/accounts/{aid}",
        json={"name": "Project edit", "project_url": "https://chatgpt.com/x?next=/g/"},
        headers=h,
    )
    assert res.status_code == 422
    current = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert current["project_url"] == good


# --------------------------------------------------------- 6. purge removes overlay originals
def test_purge_account_removes_its_overlay_originals_only(hub):
    client, ctx = hub
    h = auth(client)
    a = _create(client, h, name="Purge overlay").json()
    b = _create(client, h, name="Keep overlay").json()
    job_a = str(uuid.uuid4())
    job_b = str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        for job_id, account in ((job_a, a), (job_b, b)):
            conn.execute(
                ctx.jobs.insert().values(
                    id=job_id,
                    account_id=account["id"],
                    prompt="overlay raw model image",
                    aspect_ratio="1:1",
                    quality_preference="best",
                    status="completed",
                    created_at=ctx.now(),
                )
            )
    for job_id in (job_a, job_b):
        folder = ctx.DATA / "overlay_originals" / job_id
        folder.mkdir(parents=True)
        (folder / "original.png").write_bytes(b"raw-model-bytes")

    assert client.post(f"/api/accounts/{a['id']}/archive", headers=h).status_code == 200
    res = client.post(
        f"/api/accounts/{a['id']}/purge",
        headers=h,
        json={"confirmation": "DELETE Purge overlay"},
    )
    assert res.status_code == 200, res.text
    assert not (ctx.DATA / "overlay_originals" / job_a).exists()
    kept = ctx.DATA / "overlay_originals" / job_b / "original.png"
    assert kept.read_bytes() == b"raw-model-bytes"
