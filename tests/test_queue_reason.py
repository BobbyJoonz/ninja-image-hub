"""Server-side reasons for queued jobs: every dispatch gate gets a readable explanation.

The reason must mirror the scheduler's real gates (global pause, low disk, account
pause/archive/identity, worker stopped, cooldown, worker starting, capacity) so the
Jobs table can explain why a job is waiting instead of showing a bare "queued".
"""
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import auth, build_hub  # noqa: E402
from hub import jobs as jobs_module  # noqa: E402


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        # Tests steer dispatch gates by hand; a live tick could rewrite health_cache.
        ctx.stop_scheduler()
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _create(client, headers, name="Reason account"):
    response = client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _set_account(ctx, account_id, **values):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts).where(ctx.accounts.c.id == account_id).values(**values)
        )


def _set_control(ctx, key, value):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.control_settings)
            .where(ctx.control_settings.c.key == key)
            .values(value=str(value))
        )
    with ctx.config_guard:
        ctx.config_cache[key] = value


def _insert_job(ctx, account_id, *, status="queued", job_id=None, **values):
    jid = job_id or str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=jid,
                account_id=account_id,
                prompt="queued reason probe",
                aspect_ratio="1:1",
                quality_preference="balanced",
                n=1,
                status=status,
                created_at=ctx.now(),
                **values,
            )
        )
    return jid


def _detail(client, headers, job_id):
    response = client.get(f"/api/jobs/{job_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _future(minutes=30):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def _past(minutes=30):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def _running_worker(ctx, monkeypatch, account_id, healthy=True):
    """Pretend the worker process is running and its health probe succeeded."""
    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    ctx.health_cache[account_id] = healthy


# ------------------------------------------------------------ global gates first
def test_dispatch_paused_wins_over_every_other_gate(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _set_control(ctx, "dispatch_paused", 1)
    ctx.disk_low = True
    _set_account(
        ctx,
        aid,
        archived_at=ctx.now(),
        dispatch_enabled=0,
        identity_state="mismatch",
        cooldown_until=_future(),
    )
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "dispatch_paused"
    assert "paused" in job["queue_reason_text"].lower()


def test_disk_low_wins_over_account_blockers(hub):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    ctx.disk_low = True
    _set_account(
        ctx,
        aid,
        archived_at=ctx.now(),
        dispatch_enabled=0,
        identity_state="workspace_changed",
    )
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "disk_low"
    assert "disk" in job["queue_reason_text"].lower()


# ---------------------------------------------------------------- account gates
@pytest.mark.parametrize("missing", [False, True])
def test_archived_or_missing_account(hub, missing):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    if missing:
        aid = str(uuid.uuid4())  # no such account row
    else:
        _set_account(ctx, aid, archived_at=ctx.now())
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "account_archived"
    assert "archived" in job["queue_reason_text"].lower() or "missing" in job[
        "queue_reason_text"
    ].lower()


def test_account_paused_beats_identity_cooldown_and_stopped_worker(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _set_account(
        ctx,
        aid,
        dispatch_enabled=0,
        identity_state="mismatch",
        cooldown_until=_future(),
    )
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "account_paused"
    assert "paused" in job["queue_reason_text"].lower()


@pytest.mark.parametrize("state", ["mismatch", "workspace_changed"])
def test_identity_blocked_beats_cooldown_and_stopped_worker(hub, monkeypatch, state):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _set_account(ctx, aid, identity_state=state, cooldown_until=_future())
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "identity_blocked"
    assert "identity" in job["queue_reason_text"].lower() or "confirm" in job[
        "queue_reason_text"
    ].lower()


def test_worker_stopped_beats_cooldown(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _set_account(ctx, aid, cooldown_until=_future())
    ctx.health_cache[aid] = True
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "worker_stopped"
    assert "worker" in job["queue_reason_text"].lower()


# ------------------------------------------------------------- cooldown / worker
def test_cooldown_includes_time_and_beats_worker_starting(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    until = _future()
    _set_account(ctx, aid, cooldown_until=until)
    _running_worker(ctx, monkeypatch, aid, healthy=False)
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "cooldown"
    assert until in job["queue_reason_text"]


def test_expired_cooldown_is_not_a_reason(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _set_account(ctx, aid, cooldown_until=_past())
    _running_worker(ctx, monkeypatch, aid, healthy=True)
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "waiting_capacity"


def test_worker_starting_when_health_missing_or_false(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    ctx.health_cache.pop(aid, None)
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "worker_starting"
    assert "starting" in job["queue_reason_text"].lower()

    ctx.health_cache[aid] = False
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "worker_starting"


def test_waiting_capacity_when_everything_is_ready(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _running_worker(ctx, monkeypatch, aid, healthy=True)
    jid = _insert_job(ctx, aid)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] == "waiting_capacity"
    assert "capacity" in job["queue_reason_text"].lower() or "slot" in job[
        "queue_reason_text"
    ].lower()


# ---------------------------------------------------------- serialization contract
def test_list_jobs_includes_reason_and_non_queued_have_none(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    _running_worker(ctx, monkeypatch, aid, healthy=True)
    queued_id = _insert_job(ctx, aid, status="queued")
    completed_id = _insert_job(ctx, aid, status="completed")
    rows = {row["id"]: row for row in client.get("/api/jobs", headers=headers).json()}
    queued = rows[queued_id]
    assert queued["queue_reason"] == "waiting_capacity"
    assert queued["queue_reason_text"]
    completed = rows[completed_id]
    assert completed["queue_reason"] is None
    assert completed["queue_reason_text"] is None
    # Existing fields are preserved untouched.
    assert completed["status"] == "completed"
    assert completed["prompt"] == "queued reason probe"
    assert completed["images"] == []
    assert completed["image_count"] == 0


@pytest.mark.parametrize(
    "status", ["running", "completed", "partial", "failed", "unknown", "rate_limited", "canceled"]
)
def test_non_queued_statuses_have_no_reason(hub, status):
    client, ctx = hub
    headers = auth(client)
    aid = _create(client, headers)
    jid = _insert_job(ctx, aid, status=status)
    job = _detail(client, headers, jid)
    assert job["queue_reason"] is None
    assert job["queue_reason_text"] is None


# --------------------------------------------------------------- defensive ctx use
def _row(status="queued", account_id="acc-1"):
    return {
        "id": str(uuid.uuid4()),
        "account_id": account_id,
        "prompt": "probe",
        "aspect_ratio": "1:1",
        "quality_preference": "balanced",
        "n": 1,
        "status": status,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def test_minimal_ctx_without_helpers_falls_back_to_unknown():
    serialized = jobs_module.serialize_job(SimpleNamespace(), _row(), image_rows=[])
    assert serialized["queue_reason"] == "unknown"
    assert serialized["queue_reason_text"]
    assert serialized["status"] == "queued"
    assert serialized["images"] == []


def test_minimal_ctx_with_only_account_lookup_is_unknown():
    class Ctx:
        def query_account(self, account_id):
            return {
                "id": account_id,
                "dispatch_enabled": 1,
                "identity_state": "unknown",
                "plan_meta": json.dumps({"plan": "plus", "active": True, "is_free": False, "signed_in": True, "checked_at": datetime.now(timezone.utc).isoformat()}),
            }

    # Missing setting/process_state/health_cache: do not invent a "waiting_capacity".
    serialized = jobs_module.serialize_job(Ctx(), _row(), image_rows=[])
    assert serialized["queue_reason"] == "unknown"


def test_sparse_ctx_with_all_required_helpers_reaches_waiting_capacity():
    row = _row(account_id="acc-sparse")

    class Ctx:
        disk_low = False
        health_cache = {"acc-sparse": True}

        def setting(self, key):
            return 0

        def query_account(self, account_id):
            return {
                "id": account_id,
                "dispatch_enabled": 1,
                "identity_state": "unknown",
                "plan_meta": json.dumps({"plan": "plus", "active": True, "is_free": False, "signed_in": True, "checked_at": datetime.now(timezone.utc).isoformat()}),
            }

        def process_state(self, acc):
            return "running"

    serialized = jobs_module.serialize_job(Ctx(), row, image_rows=[])
    assert serialized["queue_reason"] == "waiting_capacity"


def test_missing_process_state_falls_back_to_unknown():
    row = _row(account_id="acc-no-process")

    class Ctx:
        disk_low = False
        health_cache = {"acc-no-process": True}

        def setting(self, key):
            return 0

        def query_account(self, account_id):
            return {
                "id": account_id,
                "dispatch_enabled": 1,
                "identity_state": "unknown",
                "plan_meta": json.dumps({"plan": "plus", "active": True, "is_free": False, "signed_in": True, "checked_at": datetime.now(timezone.utc).isoformat()}),
            }

    serialized = jobs_module.serialize_job(Ctx(), row, image_rows=[])
    assert serialized["queue_reason"] == "unknown"


def test_broken_helpers_fall_back_to_unknown():
    class Ctx:
        disk_low = False

        def setting(self, key):
            raise RuntimeError("no config cache")

        def query_account(self, account_id):
            raise RuntimeError("database unavailable")

    serialized = jobs_module.serialize_job(Ctx(), _row(), image_rows=[])
    assert serialized["queue_reason"] == "unknown"


def test_non_queued_minimal_ctx_still_returns_none():
    serialized = jobs_module.serialize_job(
        SimpleNamespace(), _row(status="completed"), image_rows=[]
    )
    assert serialized["queue_reason"] is None
    assert serialized["queue_reason_text"] is None
