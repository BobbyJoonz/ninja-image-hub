"""Runtime reaper for jobs stuck in "running" after a failed terminal status write.

When execute_job's final DB update fails (SQLite busy, disk full), the executor still
ends and removes the job id from ctx.active_jobs, so the row would stay "running" until
the next restart. The scheduler tick must move old abandoned rows to "unknown" (never
requeue: the execution may already have reached the provider) and audit only the count.
"""

import json
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import auth, build_hub  # noqa: E402
from hub import scheduler  # noqa: E402


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        # The reaper is exercised manually; a live tick must not race the fixtures.
        ctx.stop_scheduler()
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _account(client, headers):
    response = client.post(
        "/api/accounts", json={"name": "Reaper", "autostart": False}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _insert_job(
    ctx,
    account_id,
    *,
    status="running",
    started_at=None,
    created_at=None,
    job_id=None,
    prompt="reaper probe",
    **values,
):
    jid = job_id or str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=jid,
                account_id=account_id,
                prompt=prompt,
                aspect_ratio="1:1",
                quality_preference="balanced",
                n=1,
                status=status,
                created_at=created_at or ctx.now(),
                started_at=started_at,
                **values,
            )
        )
    return jid


def _row(ctx, job_id):
    with ctx.engine.connect() as conn:
        return dict(
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )


def _audits(ctx):
    with ctx.engine.connect() as conn:
        return [
            dict(row)
            for row in conn.execute(
                select(ctx.control_audit).where(
                    ctx.control_audit.c.action == "jobs.stale_reaped"
                )
            ).mappings()
        ]


def _at(seconds_ago):
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat()


def test_old_abandoned_running_rows_become_unknown_and_audit_counts_once(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    account_id = _account(client, headers)
    monkeypatch.setattr(scheduler, "STALE_RUNNING_SECONDS", 60)

    first = _insert_job(
        ctx,
        account_id,
        started_at=_at(300),
        created_at=_at(600),
        prompt="secret prompt-alpha",
    )
    second = _insert_job(
        ctx,
        account_id,
        started_at=_at(120),
        created_at=_at(600),
        prompt="secret prompt-beta",
    )
    before = datetime.now(timezone.utc)
    ctx.queue_wakeup.clear()

    assert scheduler._reap_stale_running(ctx) == 2

    after = datetime.now(timezone.utc)
    for jid in (first, second):
        row = _row(ctx, jid)
        assert row["status"] == "unknown"
        assert row["error"] == scheduler.STALE_RUNNING_ERROR
        assert "never auto-retry" in row["error"]
        assert row["finished_at"] is not None
        finished = datetime.fromisoformat(row["finished_at"])
        assert before - timedelta(seconds=5) <= finished <= after + timedelta(seconds=5)

    audits = _audits(ctx)
    assert len(audits) == 1
    assert json.loads(audits[0]["detail"]) == {"count": 2}
    # Audit carries the count only: no job ids and no prompts.
    assert first not in audits[0]["detail"]
    assert second not in audits[0]["detail"]
    assert "secret prompt-alpha" not in audits[0]["detail"]
    assert "secret prompt-beta" not in audits[0]["detail"]
    assert ctx.queue_wakeup.is_set()

    # Idempotent: the rows are no longer "running", so a second tick changes nothing,
    # adds no audit row and does not wake the queue again.
    finished_before = {jid: _row(ctx, jid)["finished_at"] for jid in (first, second)}
    ctx.queue_wakeup.clear()
    assert scheduler._reap_stale_running(ctx) == 0
    assert len(_audits(ctx)) == 1
    assert not ctx.queue_wakeup.is_set()
    for jid in (first, second):
        again = _row(ctx, jid)
        assert again["status"] == "unknown"
        assert again["finished_at"] == finished_before[jid]


def test_reaper_skips_active_recent_unparseable_and_non_running_rows(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    account_id = _account(client, headers)
    monkeypatch.setattr(scheduler, "STALE_RUNNING_SECONDS", 60)

    active_id = _insert_job(ctx, account_id, started_at=_at(3600), created_at=_at(3600))
    ctx.active_jobs.add(active_id)
    recent_id = _insert_job(ctx, account_id, started_at=_at(5), created_at=_at(3600))
    unparseable_id = _insert_job(
        ctx, account_id, started_at="not-a-timestamp", created_at=_at(3600)
    )
    queued_id = _insert_job(
        ctx, account_id, status="queued", started_at=_at(3600), created_at=_at(3600)
    )
    completed_id = _insert_job(
        ctx,
        account_id,
        status="completed",
        started_at=_at(3600),
        created_at=_at(3600),
        finished_at=_at(3500),
    )
    failed_id = _insert_job(
        ctx,
        account_id,
        status="failed",
        started_at=_at(3600),
        created_at=_at(3600),
        finished_at=_at(3500),
    )
    unknown_id = _insert_job(
        ctx,
        account_id,
        status="unknown",
        started_at=_at(3600),
        created_at=_at(3600),
        finished_at=_at(3500),
        error="already unknown",
    )
    ctx.queue_wakeup.clear()

    assert scheduler._reap_stale_running(ctx) == 0
    assert _audits(ctx) == []
    assert not ctx.queue_wakeup.is_set()

    assert _row(ctx, active_id)["status"] == "running"
    assert _row(ctx, active_id)["finished_at"] is None
    assert _row(ctx, recent_id)["status"] == "running"
    assert _row(ctx, recent_id)["finished_at"] is None
    assert _row(ctx, unparseable_id)["status"] == "running"
    assert _row(ctx, unparseable_id)["finished_at"] is None

    # Non-running statuses are never rewritten and keep their original terminal data.
    expected = {
        queued_id: "queued",
        completed_id: "completed",
        failed_id: "failed",
        unknown_id: "unknown",
    }
    for jid, status in expected.items():
        assert _row(ctx, jid)["status"] == status
    assert _row(ctx, unknown_id)["error"] == "already unknown"
    # The queued job still has no finished_at, and completed/failed/unknown keep theirs.
    assert _row(ctx, queued_id)["finished_at"] is None
    for jid in (completed_id, failed_id, unknown_id):
        assert _row(ctx, jid)["finished_at"] is not None


def test_reaper_falls_back_to_created_at_when_started_at_missing(hub, monkeypatch):
    client, ctx = hub
    headers = auth(client)
    account_id = _account(client, headers)
    monkeypatch.setattr(scheduler, "STALE_RUNNING_SECONDS", 60)

    old_id = _insert_job(ctx, account_id, started_at=None, created_at=_at(300))
    fresh_id = _insert_job(ctx, account_id, started_at=None, created_at=_at(5))
    empty_old_id = _insert_job(ctx, account_id, started_at="", created_at=_at(300))
    both_bad_id = _insert_job(ctx, account_id, started_at="", created_at="not-a-date")

    assert scheduler._reap_stale_running(ctx) == 2
    assert _row(ctx, old_id)["status"] == "unknown"
    assert _row(ctx, empty_old_id)["status"] == "unknown"
    assert _row(ctx, old_id)["error"] == scheduler.STALE_RUNNING_ERROR
    assert _row(ctx, old_id)["finished_at"] is not None
    assert _row(ctx, fresh_id)["status"] == "running"
    assert _row(ctx, both_bad_id)["status"] == "running"


def test_reaper_never_raises_when_database_is_unavailable(capsys):
    class _BrokenEngine:
        def connect(self):
            raise RuntimeError("database is locked")

    ctx = SimpleNamespace(engine=_BrokenEngine())
    assert scheduler._reap_stale_running(ctx) == 0
    assert "stale running reaper error" in capsys.readouterr().err


class _WakeAfterTick:
    """queue_wakeup stand-in that ends scheduler_loop after exactly one tick."""

    def __init__(self, stop):
        self.stop = stop

    def wait(self, timeout=None):
        self.stop.set()
        return True

    def clear(self):
        return None

    def set(self):
        return None


def test_scheduler_loop_calls_stale_reaper_between_reap_and_health(monkeypatch):
    order = []
    stop = threading.Event()
    ctx = SimpleNamespace(
        queue_stop=stop,
        queue_wakeup=_WakeAfterTick(stop),
        _supervise_workers=lambda: order.append("supervise"),
        _wake_for_queue=lambda: order.append("wake"),
        _reap_idle_workers=lambda: order.append("reap_idle"),
        _refresh_health=lambda: order.append("refresh_health"),
        _refresh_plans=lambda: order.append("refresh_plans"),
        _run_maintenance=lambda: order.append("maintenance"),
        _dispatch_available=lambda: order.append("dispatch"),
    )
    monkeypatch.setattr(
        scheduler, "_reap_stale_running", lambda c: order.append("reap_stale")
    )
    monkeypatch.setattr(
        scheduler, "_enforce_plan_policy", lambda c: order.append("plan_policy")
    )

    monkeypatch.setattr(scheduler.admission, "budget", lambda c, **kwargs: {})
    scheduler.scheduler_loop(ctx)

    assert order == [
        "supervise",
        "wake",
        "reap_idle",
        "reap_stale",
        "refresh_health",
        "refresh_plans",
        "plan_policy",
        "maintenance",
        "dispatch",
    ]
