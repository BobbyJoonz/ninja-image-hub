"""Race-condition tests for job lifecycle operations.

The scheduler and HTTP handlers run in different threads, so cancel/delete and resolve
must be decided by conditional SQL updates (rowcount), not by a stale snapshot read
before the lock. These tests reproduce the old TOCTOU windows deterministically.
"""

import threading
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from helpers import auth, build_hub
from hub.jobs import delete_job, resolve_job
from hub.schemas import ResolveBody
from scripts.fake_gateway import png_bytes


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(
        monkeypatch,
        tmp_path,
        runtime_installed=None,
        vendor=tmp_path / "vendor-not-installed",
    )
    with TestClient(module.app) as client:
        yield client, ctx
    ctx.engine.dispose()


def _account(client, headers, name="Race account"):
    response = client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _upload(client, headers):
    response = client.post(
        "/api/uploads",
        files=[("files", ("ref.png", png_bytes(), "image/png"))],
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["upload_id"]


def _queued_job(client, headers, account_id, upload_id=None):
    body = {"account_id": account_id, "prompt": "Race fixture prompt"}
    if upload_id:
        body["upload_id"] = upload_id
    response = client.post("/api/generate", json=body, headers=headers)
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _job(ctx, job_id):
    with ctx.engine.connect() as conn:
        return (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )


def _upload_dir(ctx, upload_id):
    return Path(ctx.DATA) / "uploads" / upload_id


def test_queued_cancel_racing_dispatch_returns_409_and_keeps_upload(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    upload_id = _upload(client, headers)
    job_id = _queued_job(client, headers, account, upload_id)
    assert _upload_dir(ctx, upload_id).is_dir()

    # Hold the queue lock the way a dispatch tick would. delete_job must wait, re-read
    # the status under the lock and see the job became running; it must not report a
    # cancel or release the reference workspace.
    ctx.queue_guard.acquire()
    outcome = {}

    def cancel():
        try:
            outcome["result"] = delete_job(ctx, job_id)
        except HTTPException as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=cancel)
    thread.start()
    # Give the thread time to pass its initial read and block on the queue lock.
    for _ in range(50):
        if _job(ctx, job_id) is not None:
            break
        threading.Event().wait(0.02)
    threading.Event().wait(0.2)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id)
            .values(status="running", started_at=ctx.now())
        )
    ctx.queue_guard.release()
    thread.join(5)
    assert not thread.is_alive()
    assert "result" not in outcome, outcome
    error = outcome["error"]
    assert error.status_code == 409
    assert "running" in error.detail.lower()
    assert _job(ctx, job_id)["status"] == "running"
    assert _upload_dir(ctx, upload_id).is_dir()


def test_normal_queued_cancel_marks_canceled_and_releases_upload(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    upload_id = _upload(client, headers)
    job_id = _queued_job(client, headers, account, upload_id)

    response = client.delete(f"/api/jobs/{job_id}", headers=headers)
    assert response.status_code == 200, response.text
    assert "Queued job canceled" in response.json()["message"]
    assert _job(ctx, job_id)["status"] == "canceled"
    assert not _upload_dir(ctx, upload_id).exists()


def test_delete_running_job_is_refused(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    job_id = _queued_job(client, headers, account)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id)
            .values(status="running", started_at=ctx.now())
        )
    response = client.delete(f"/api/jobs/{job_id}", headers=headers)
    assert response.status_code == 409
    assert _job(ctx, job_id)["status"] == "running"


def test_concurrent_resolve_allows_exactly_one_winner(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    upload_id = _upload(client, headers)
    job_id = _queued_job(client, headers, account, upload_id)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id)
            .values(status="unknown", error="upstream outcome unknown")
        )

    barrier = threading.Barrier(2)
    outcomes = []
    lock = threading.Lock()

    def resolve(resolution):
        barrier.wait(5)
        try:
            result = resolve_job(
                ctx, job_id, ResolveBody(resolution=resolution, note=resolution)
            )
            with lock:
                outcomes.append(("ok", result.get("resolution")))
        except HTTPException as exc:
            with lock:
                outcomes.append(("error", exc.status_code))

    threads = [
        threading.Thread(target=resolve, args=("delivered_manually",)),
        threading.Thread(target=resolve, args=("abandoned",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert all(not thread.is_alive() for thread in threads)

    winners = [item for item in outcomes if item[0] == "ok"]
    losers = [item for item in outcomes if item[0] == "error"]
    assert len(winners) == 1, outcomes
    assert len(losers) == 1 and losers[0][1] == 409, outcomes
    final = _job(ctx, job_id)
    assert final["resolution"] == winners[0][1]
    assert final["resolved_at"]
    with ctx.engine.connect() as conn:
        audits = conn.execute(
            select(func.count())
            .select_from(ctx.control_audit)
            .where(ctx.control_audit.c.action == "job.resolve")
        ).scalar_one()
    assert audits == 1
    assert not _upload_dir(ctx, upload_id).exists()


def test_resolve_is_one_shot_for_sequential_calls(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    job_id = _queued_job(client, headers, account)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id)
            .values(status="unknown", error="upstream outcome unknown")
        )
    first = resolve_job(ctx, job_id, ResolveBody(resolution="delivered_manually"))
    assert first["resolved_at"]
    with pytest.raises(HTTPException) as exc:
        resolve_job(ctx, job_id, ResolveBody(resolution="abandoned"))
    assert exc.value.status_code == 409
    assert _job(ctx, job_id)["resolution"] == "delivered_manually"


def test_resolve_rejects_non_unknown_jobs(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    job_id = _queued_job(client, headers, account)
    with pytest.raises(HTTPException) as exc:
        resolve_job(ctx, job_id, ResolveBody(resolution="abandoned"))
    assert exc.value.status_code == 409
    assert "unknown" in exc.value.detail.lower()


def test_independent_multi_image_with_quality_loop_is_rejected(hub):
    client, ctx = hub
    headers = auth(client)
    account = _account(client, headers)
    base = {
        "account_id": account,
        "prompt": "Race fixture prompt",
        "n": 2,
        "independent_images": True,
        "idempotency_key": "race-independent-quality",
    }
    rejected = client.post("/api/generate", json=base | {"quality_rounds": 1}, headers=headers)
    assert rejected.status_code == 422
    assert "independent multi-image" in rejected.text
    # Nothing was queued for the rejected combination.
    with ctx.engine.connect() as conn:
        count = conn.execute(select(func.count()).select_from(ctx.jobs)).scalar_one()
    assert count == 0

    accepted = client.post("/api/generate", json=base, headers=headers)
    assert accepted.status_code == 202, accepted.text
    # quality_rounds=0 with independent multi-image is still allowed, and n=1 with
    # quality_rounds>0 remains valid (normal single-image Quality Loop).
    single = client.post(
        "/api/generate",
        json={
            "account_id": account,
            "prompt": "Race fixture prompt",
            "n": 1,
            "quality_rounds": 1,
            "idempotency_key": "race-single-quality",
        },
        headers=headers,
    )
    assert single.status_code == 202, single.text
