"""Backend contract tests for the UX Mission Control / Studio Pro upgrade.

Covers: server-side queue reasons, cancel-queued-for-account, prompt-library presets,
regenerate-as-new-job, before/after original-image serving, health stuck-queue counters
and the SSE revision stream. Every section includes negative/security cases.
"""

import asyncio
import json
import re
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from helpers import AGENT_KEY, auth, build_hub
from hub import events as hub_events
from hub import jobs as hub_jobs
from scripts.fake_gateway import png_bytes


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(
        monkeypatch,
        tmp_path,
        runtime_installed=False,
        vendor=tmp_path / "vendor-not-installed",
    )
    with TestClient(module.app) as client:
        # These tests exercise handlers/serializers directly. Stop the background
        # scheduler so its ticks cannot wake workers or race assertions; the lifespan
        # teardown still shuts its pools down normally.
        ctx.queue_stop.set()
        ctx.queue_wakeup.set()
        if ctx.dispatcher_thread and ctx.dispatcher_thread.is_alive():
            ctx.dispatcher_thread.join(5)
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


# --------------------------------------------------------------------- helpers
def _account(client, headers, name="UX account", **extra):
    response = client.post(
        "/api/accounts",
        json={"name": name, "autostart": False, **extra},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _queue(client, headers, account_id, prompt="UX backend prompt", **extra):
    response = client.post(
        "/api/generate",
        json={"account_id": account_id, "prompt": prompt, **extra},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _upload(client, headers):
    response = client.post(
        "/api/uploads",
        files=[("files", ("ref.png", png_bytes(), "image/png"))],
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["upload_id"]


def _job(client, job_id):
    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _job_row(ctx, job_id):
    with ctx.engine.connect() as conn:
        row = (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )
    assert row is not None
    return dict(row)


def _update_job(ctx, job_id, **values):
    with ctx.engine.begin() as conn:
        conn.execute(update(ctx.jobs).where(ctx.jobs.c.id == job_id).values(**values))


def _update_account(ctx, account_id, **values):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts).where(ctx.accounts.c.id == account_id).values(**values)
        )


def _audits(ctx, action):
    with ctx.engine.connect() as conn:
        rows = conn.execute(
            select(ctx.control_audit)
            .where(ctx.control_audit.c.action == action)
            .order_by(ctx.control_audit.c.created_at)
        ).mappings()
        return [dict(row) for row in rows]


def _job_count(ctx):
    with ctx.engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(ctx.jobs)).scalar_one()


def _upload_dir(ctx, upload_id):
    return ctx.DATA / "uploads" / upload_id


# ----------------------------------------------------------- 1. queue reasons
# The server contract is the canonical wave-3 queue_reason/queue_reason_text pair
# (hub/jobs.py::queue_reason); Phase 1 adds queue_message as an exact alias so the
# UI and integrations can use either field without copying logic.
def test_queue_reason_chain_precedence_and_messages(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    account = _account(client, h, "Queue reasons")
    job_id = _queue(client, h, account)

    def reason():
        return _job(client, job_id)

    # Fresh queued job: worker not running yet -> worker_stopped (beats cooldown).
    job = reason()
    assert job["status"] == "queued"
    assert job["queue_reason"] == "worker_stopped"
    assert job["queue_message"] == job["queue_reason_text"]
    assert "worker" in job["queue_message"].lower()
    assert job["queue_reason_text"]

    cooldown = (
        datetime.now(timezone.utc) + timedelta(minutes=20)
    ).isoformat()
    # Stack every blocker; precedence mirrors the dispatcher: global switches first,
    # then account gates, then worker/cooldown state, then capacity.
    client.post(f"/api/accounts/{account}/dispatch/pause", headers=h).raise_for_status()
    _update_account(ctx, account, identity_state="mismatch", cooldown_until=cooldown)
    ctx.suppressed_workers.add(account)
    client.patch(
        "/api/control", json={"dispatch_paused": True}, headers=h
    ).raise_for_status()
    monkeypatch.setattr(ctx, "disk_low", True)
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")

    job = reason()
    assert job["queue_reason"] == "dispatch_paused"
    assert "paused" in job["queue_message"].lower()
    assert job["queue_message"] == job["queue_reason_text"]

    client.patch(
        "/api/control", json={"dispatch_paused": False}, headers=h
    ).raise_for_status()
    job = reason()
    assert job["queue_reason"] == "disk_low"
    assert "disk" in job["queue_message"].lower()

    monkeypatch.setattr(ctx, "disk_low", False)
    job = reason()
    assert job["queue_reason"] == "account_paused"
    assert "paused" in job["queue_message"].lower()

    client.post(f"/api/accounts/{account}/dispatch/resume", headers=h).raise_for_status()
    job = reason()
    assert job["queue_reason"] == "identity_blocked"
    assert "identity" in job["queue_message"].lower() or "confirm" in job[
        "queue_message"
    ].lower()

    # A broken timestamp blocks this account even while stopped. Show the real
    # reason automatic wake cannot proceed instead of suggesting a restart.
    _update_account(ctx, account, identity_state="unknown", cooldown_until="not-a-date")
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    assert reason()["queue_reason"] == "invalid_cooldown"
    _update_account(ctx, account, cooldown_until=None)
    assert reason()["queue_reason"] == "worker_stopped"

    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    _update_account(ctx, account, cooldown_until=cooldown)
    job = reason()
    assert job["queue_reason"] == "cooldown"
    assert cooldown in job["queue_message"]
    assert job["queue_message"] == job["queue_reason_text"]

    _update_account(ctx, account, cooldown_until="2000-01-01T00:00:00+00:00")
    ctx.health_cache.pop(account, None)
    job = reason()
    assert job["queue_reason"] == "worker_starting"
    assert "starting" in job["queue_message"].lower()

    ctx.health_cache[account] = True
    job = reason()
    assert job["queue_reason"] == "waiting_capacity"
    assert job["queue_message"] == job["queue_reason_text"]
    assert "capacity" in job["queue_message"].lower() or "slot" in job[
        "queue_message"
    ].lower()

    # list_jobs and the agent job serializer carry the same fields and alias.
    listed = [j for j in client.get("/api/jobs").json() if j["id"] == job_id][0]
    assert listed["queue_reason"] == "waiting_capacity"
    assert listed["queue_message"] == listed["queue_reason_text"]
    agent = client.get(
        f"/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {AGENT_KEY}"}
    )
    assert agent.status_code == 200, agent.text
    assert agent.json()["queue_reason"] == "waiting_capacity"
    assert agent.json()["queue_message"] == agent.json()["queue_reason_text"]

    # Non-queued jobs expose no reason at all (None, not a stale code).
    _update_job(ctx, job_id, status="completed", finished_at=ctx.now())
    for serialized in (
        _job(client, job_id),
        [j for j in client.get("/api/jobs").json() if j["id"] == job_id][0],
        client.get(
            f"/v1/jobs/{job_id}", headers={"Authorization": f"Bearer {AGENT_KEY}"}
        ).json(),
    ):
        assert serialized["queue_reason"] is None
        assert serialized["queue_message"] is None
        assert serialized["queue_reason_text"] is None


def test_capacity_is_reported_as_waiting_capacity_under_busy_slots(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    account = _account(client, h, "Busy account", parallel_limit=3)
    job_id = _queue(client, h, account)
    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    ctx.health_cache[account] = True

    # Effective limits (parallel_limit/tabs/global slots) are a dispatcher concern:
    # once every gate is open the server reports waiting_capacity, never a stale blocker.
    ctx.active_per_account[account] = 2
    job = _job(client, job_id)
    assert job["queue_reason"] == "waiting_capacity"
    assert job["queue_message"] == job["queue_reason_text"]
    ctx.active_per_account[account] = 3
    assert _job(client, job_id)["queue_reason"] == "waiting_capacity"

    client.patch("/api/control", json={"gateway_max_tabs": 1}, headers=h).raise_for_status()
    ctx.active_per_account[account] = 1
    assert _job(client, job_id)["queue_reason"] == "waiting_capacity"

    client.patch(
        "/api/control", json={"global_max_inflight": 1}, headers=h
    ).raise_for_status()
    ctx.active_jobs.add("only-slot")
    assert _job(client, job_id)["queue_reason"] == "waiting_capacity"
    ctx.active_jobs.clear()
    ctx.active_per_account[account] = 0

    # A future cooldown and a global pause still win over capacity.
    cooldown = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    _update_account(ctx, account, cooldown_until=cooldown)
    assert _job(client, job_id)["queue_reason"] == "cooldown"
    _update_account(ctx, account, cooldown_until="2000-01-01T00:00:00+00:00")
    assert _job(client, job_id)["queue_reason"] == "waiting_capacity"
    client.patch(
        "/api/control", json={"dispatch_paused": True}, headers=h
    ).raise_for_status()
    assert _job(client, job_id)["queue_reason"] == "dispatch_paused"


def test_list_jobs_reports_reasons_without_probing_workers(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)
    account_a = _account(client, h, "List A")
    account_b = _account(client, h, "List B")
    account_c = _account(client, h, "List C")
    jobs_a = [_queue(client, h, account_a, f"List prompt A{i}") for i in range(3)]
    jobs_b = [_queue(client, h, account_b, f"List prompt B{i}") for i in range(2)]
    done_id = _queue(client, h, account_c, "Completed job for list")
    _update_job(ctx, done_id, status="completed", finished_at=ctx.now())

    def _no_probe(*args, **kwargs):
        raise AssertionError("list_jobs must not probe workers upstream")

    monkeypatch.setattr(ctx, "upstream_probe", _no_probe)
    monkeypatch.setattr(ctx, "session_probe", _no_probe)
    monkeypatch.setattr(ctx, "plan_snapshot", _no_probe)
    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    ctx.health_cache[account_a] = True
    ctx.health_cache[account_b] = True

    response = client.get("/api/jobs")
    assert response.status_code == 200, response.text
    jobs = {job["id"]: job for job in response.json()}
    for job_id in jobs_a + jobs_b:
        assert jobs[job_id]["queue_reason"] == "waiting_capacity"
        assert jobs[job_id]["queue_message"] == jobs[job_id]["queue_reason_text"]
        assert jobs[job_id]["queue_message"]
    assert jobs[done_id]["queue_reason"] is None
    assert jobs[done_id]["queue_message"] is None

    # Single-job serialization carries the same contract.
    detail = _job(client, jobs_a[0])
    assert detail["queue_reason"] == "waiting_capacity"
    assert detail["queue_message"] == detail["queue_reason_text"]


# ------------------------------------------------------ 2. cancel queued jobs
def test_cancel_queued_for_account_only_touches_its_queued_jobs(hub):
    client, ctx = hub
    h = auth(client)
    account_a = _account(client, h, "Cancel A")
    account_b = _account(client, h, "Cancel B")

    upload_a1 = _upload(client, h)
    job_a1 = _queue(client, h, account_a, "Cancel queued A1", upload_id=upload_a1)
    upload_a2 = _upload(client, h)
    job_a2 = _queue(client, h, account_a, "Cancel queued A2", upload_id=upload_a2)
    upload_running = _upload(client, h)
    job_running = _queue(
        client, h, account_a, "Cancel running A", upload_id=upload_running
    )
    _update_job(ctx, job_running, status="running", started_at=ctx.now())
    upload_done = _upload(client, h)
    job_done = _queue(client, h, account_a, "Cancel finished A", upload_id=upload_done)
    _update_job(ctx, job_done, status="completed", finished_at=ctx.now())
    upload_b = _upload(client, h)
    job_b = _queue(client, h, account_b, "Cancel queued B", upload_id=upload_b)

    url = f"/api/accounts/{account_a}/cancel-queued"
    response = client.post(url, headers=h)
    assert response.status_code == 200, response.text
    assert response.json() == {"ok": True, "canceled": 2}

    for job_id in (job_a1, job_a2):
        row = _job_row(ctx, job_id)
        assert row["status"] == "canceled"
        assert row["finished_at"]
    assert not _upload_dir(ctx, upload_a1).exists()
    assert not _upload_dir(ctx, upload_a2).exists()

    # Running, finished and other-account jobs are untouched, uploads included.
    assert _job_row(ctx, job_running)["status"] == "running"
    assert _job_row(ctx, job_running)["finished_at"] is None
    assert _upload_dir(ctx, upload_running).is_dir()
    assert _job_row(ctx, job_done)["status"] == "completed"
    assert _upload_dir(ctx, upload_done).is_dir()
    assert _job_row(ctx, job_b)["status"] == "queued"
    assert _upload_dir(ctx, upload_b).is_dir()

    audits = _audits(ctx, "account.cancel_queued")
    assert len(audits) == 1
    detail = json.loads(audits[0]["detail"])
    assert detail == {"account_id": account_a, "count": 2}
    # Audit never contains paths or upload ids.
    assert str(ctx.DATA) not in audits[0]["detail"]
    assert upload_a1 not in audits[0]["detail"]
    assert upload_a2 not in audits[0]["detail"]

    # Second call: nothing left to cancel, finished_at is not rewritten.
    before = _job_row(ctx, job_a1)["finished_at"]
    again = client.post(url, headers=h)
    assert again.status_code == 200
    assert again.json() == {"ok": True, "canceled": 0}
    assert _job_row(ctx, job_a1)["finished_at"] == before
    assert _job_row(ctx, job_a1)["status"] == "canceled"

    # Missing account is 404.
    assert (
        client.post(f"/api/accounts/{uuid.uuid4()}/cancel-queued", headers=h).status_code
        == 404
    )

    # Auth / CSRF.
    client.cookies.clear()
    assert client.post(url).status_code == 401
    h = auth(client)
    upload_c = _upload(client, h)
    account_c = _account(client, h, "Cancel C")
    job_c = _queue(client, h, account_c, "Cancel auth C", upload_id=upload_c)
    assert client.post(f"/api/accounts/{account_c}/cancel-queued").status_code == 403
    assert _job_row(ctx, job_c)["status"] == "queued"
    assert _upload_dir(ctx, upload_c).is_dir()


def test_cancel_queued_races_are_decided_by_conditional_update(hub):
    client, ctx = hub
    h = auth(client)
    account = _account(client, h, "Cancel race")
    upload_one = _upload(client, h)
    job_one = _queue(client, h, account, "Race job one", upload_id=upload_one)
    upload_two = _upload(client, h)
    job_two = _queue(client, h, account, "Race job two", upload_id=upload_two)

    # Hold the queue lock like a dispatch tick would, then make job_one running before
    # the cancel thread can enter. The conditional UPDATE must cancel only job_two.
    ctx.queue_guard.acquire()
    outcome = {}

    def cancel():
        try:
            outcome["result"] = hub_jobs.cancel_queued_for_account(ctx, account)
        except BaseException as exc:  # noqa: BLE001 - surfaced by the assertions below
            outcome["error"] = exc

    thread = threading.Thread(target=cancel)
    thread.start()
    time.sleep(0.15)
    _update_job(ctx, job_one, status="running", started_at=ctx.now())
    ctx.queue_guard.release()
    thread.join(5)
    assert not thread.is_alive()
    assert "error" not in outcome, outcome.get("error")
    assert outcome["result"] == {"ok": True, "canceled": 1}
    assert _job_row(ctx, job_one)["status"] == "running"
    assert _job_row(ctx, job_two)["status"] == "canceled"
    assert _upload_dir(ctx, upload_one).is_dir()
    assert not _upload_dir(ctx, upload_two).exists()

    # Two concurrent callers on the same account: every queued job is canceled exactly
    # once and the audit counts add up to the number of canceled jobs.
    uploads = [_upload(client, h) for _ in range(5)]
    job_ids = [
        _queue(client, h, account, f"Concurrent cancel {i}", upload_id=uploads[i])
        for i in range(5)
    ]
    barrier = threading.Barrier(2)
    results = []
    errors = []
    lock = threading.Lock()

    def caller():
        barrier.wait(5)
        try:
            result = hub_jobs.cancel_queued_for_account(ctx, account)
            with lock:
                results.append(result)
        except BaseException as exc:  # noqa: BLE001
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=caller) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert all(not thread.is_alive() for thread in threads)
    assert not errors, errors
    assert sum(item["canceled"] for item in results) == 5
    for job_id in job_ids:
        assert _job_row(ctx, job_id)["status"] == "canceled"
    audits = _audits(ctx, "account.cancel_queued")
    assert sum(json.loads(item["detail"])["count"] for item in audits) == 6


# --------------------------------------------------------------- 3. presets
def test_presets_crud_roundtrip_ordering_and_audit(hub, monkeypatch):
    client, ctx = hub
    client.cookies.clear()
    assert client.get("/api/presets").status_code == 401
    assert (
        client.post(
            "/api/presets", json={"name": "Unauth", "prompt": "Unauthorized prompt"}
        ).status_code
        == 401
    )
    h = auth(client)

    # Authenticated without CSRF is refused for every mutation.
    minimal = {"name": "Portrait", "prompt": "A studio portrait with soft window light"}
    assert client.post("/api/presets", json=minimal).status_code == 403

    clock = {"t": 0}

    def tick():
        clock["t"] += 1
        return f"2026-01-01T00:00:{clock['t']:02d}+00:00"

    monkeypatch.setattr(ctx, "now", tick)

    first = client.post("/api/presets", json=minimal, headers=h)
    assert first.status_code == 201, first.text
    p1 = first.json()
    assert p1["id"] and p1["name"] == "Portrait"
    assert p1["prompt"] == minimal["prompt"]
    assert p1["aspect_ratio"] == "1:1"
    assert p1["quality_preference"] == "best"
    assert p1["n"] == 1
    assert p1["independent_images"] is False
    assert p1["quality_rounds"] == 0
    assert p1["text_overlay"] is False
    assert p1["created_at"] == "2026-01-01T00:00:01+00:00"
    assert p1["updated_at"] == p1["created_at"]

    full = {
        "name": "Cinematic 16:9",
        "prompt": "Wide cinematic shot of a neon street after rain",
        "aspect_ratio": "16:9",
        "quality_preference": "balanced",
        "n": 2,
        "independent_images": True,
        "quality_rounds": 0,
        "text_overlay": True,
    }
    second = client.post("/api/presets", json=full, headers=h)
    assert second.status_code == 201, second.text
    p2 = second.json()
    for key in ("name", "prompt", "aspect_ratio", "quality_preference", "n"):
        assert p2[key] == full[key]
    assert p2["independent_images"] is True
    assert p2["quality_rounds"] == 0
    assert p2["text_overlay"] is True

    third = client.post(
        "/api/presets",
        json={
            "name": "Quality loop",
            "prompt": "A diagram with exact labels and numbers",
            "quality_rounds": 2,
        },
        headers=h,
    )
    assert third.status_code == 201, third.text
    p3 = third.json()
    assert p3["quality_rounds"] == 2
    assert p3["n"] == 1

    listing = client.get("/api/presets", headers=h)
    assert listing.status_code == 200
    body = listing.json()
    assert body["max"] == 100
    assert [p["name"] for p in body["presets"]] == [
        "Quality loop",
        "Cinematic 16:9",
        "Portrait",
    ]

    # Update p1 with a full replacement; created_at stays, updated_at moves and the
    # ordering follows updated_at desc.
    replacement = {
        "name": "Portrait v2",
        "prompt": "A tight editorial portrait with rim light",
        "aspect_ratio": "9:16",
        "quality_preference": "draft",
        "n": 4,
        "independent_images": False,
        "quality_rounds": 3,
        "text_overlay": False,
    }
    assert (
        client.put(f"/api/presets/{p1['id']}", json=replacement).status_code == 403
    )
    updated = client.put(f"/api/presets/{p1['id']}", json=replacement, headers=h)
    assert updated.status_code == 200, updated.text
    p1u = updated.json()
    assert p1u["id"] == p1["id"]
    assert p1u["created_at"] == p1["created_at"]
    assert p1u["updated_at"] == "2026-01-01T00:00:04+00:00"
    for key in ("name", "prompt", "aspect_ratio", "quality_preference", "n",
                "independent_images", "quality_rounds", "text_overlay"):
        assert p1u[key] == replacement[key]
    assert [p["name"] for p in client.get("/api/presets", headers=h).json()["presets"]] == [
        "Portrait v2",
        "Quality loop",
        "Cinematic 16:9",
    ]

    # Delete and 404s.
    assert client.delete(f"/api/presets/{p2['id']}").status_code == 403
    deleted = client.delete(f"/api/presets/{p2['id']}", headers=h)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"ok": True, "preset_id": p2["id"]}
    names = [p["name"] for p in client.get("/api/presets", headers=h).json()["presets"]]
    assert names == ["Portrait v2", "Quality loop"]
    assert client.delete(f"/api/presets/{p2['id']}", headers=h).status_code == 404
    assert (
        client.put(f"/api/presets/{uuid.uuid4()}", json=replacement, headers=h).status_code
        == 404
    )

    # Audits carry only preset_id/name, never prompt text.
    save_audits = _audits(ctx, "preset.save")
    delete_audits = _audits(ctx, "preset.delete")
    assert len(save_audits) == 4  # 3 creates + 1 update
    assert len(delete_audits) == 1
    prompts = [
        minimal["prompt"],
        full["prompt"],
        "A diagram with exact labels and numbers",
        replacement["prompt"],
    ]
    for entry in save_audits + delete_audits:
        detail = json.loads(entry["detail"])
        assert set(detail) == {"preset_id", "name"}
        for prompt in prompts:
            assert prompt not in entry["detail"]
    delete_detail = json.loads(delete_audits[0]["detail"])
    assert delete_detail == {"preset_id": p2["id"], "name": "Cinematic 16:9"}


def test_presets_duplicates_validation_and_limit(hub):
    client, ctx = hub
    h = auth(client)

    created = client.post(
        "/api/presets",
        json={"name": "Cinematic", "prompt": "A cinematic prompt for testing"},
        headers=h,
    )
    assert created.status_code == 201, created.text
    first_id = created.json()["id"]

    # Case-insensitive duplicate names are refused, including surrounding whitespace.
    for duplicate in ("cinematic", " CINEMATIC ", "Cinematic"):
        response = client.post(
            "/api/presets",
            json={"name": duplicate, "prompt": "Another prompt that should not save"},
            headers=h,
        )
        assert response.status_code == 409, response.text
        assert "Duplicate preset name" in response.text
    assert len(client.get("/api/presets", headers=h).json()["presets"]) == 1

    other = client.post(
        "/api/presets",
        json={"name": "Noir", "prompt": "A black and white noir prompt"},
        headers=h,
    )
    assert other.status_code == 201
    other_id = other.json()["id"]
    duplicate_update = client.put(
        f"/api/presets/{other_id}",
        json={"name": "cinematic", "prompt": "A black and white noir prompt"},
        headers=h,
    )
    assert duplicate_update.status_code == 409
    kept = {
        preset["id"]: preset
        for preset in client.get("/api/presets", headers=h).json()["presets"]
    }
    assert kept[other_id]["name"] == "Noir"
    # Same preset re-casing its own name is allowed (self is excluded from duplicate check).
    self_case = client.put(
        f"/api/presets/{first_id}",
        json={"name": "CINEMATIC", "prompt": "A cinematic prompt for testing"},
        headers=h,
    )
    assert self_case.status_code == 200, self_case.text
    assert self_case.json()["name"] == "CINEMATIC"

    before = len(client.get("/api/presets", headers=h).json()["presets"])
    invalid_bodies = [
        {"name": "Bad aspect", "prompt": "Valid prompt", "aspect_ratio": "2:1"},
        {"name": "Bad quality", "prompt": "Valid prompt", "quality_preference": "ultra"},
        {
            "name": "Too many independent",
            "prompt": "Valid prompt",
            "independent_images": True,
            "n": 5,
        },
        {
            "name": "Independent plus quality",
            "prompt": "Valid prompt",
            "independent_images": True,
            "n": 2,
            "quality_rounds": 1,
        },
        {"name": "Short prompt", "prompt": "ab"},
        {"name": "Long prompt", "prompt": "x" * 4001},
        {"name": "", "prompt": "Valid prompt"},
        {"name": "x" * 81, "prompt": "Valid prompt"},
        {"name": "Zero images", "prompt": "Valid prompt", "n": 0},
        {"name": "Too many images", "prompt": "Valid prompt", "n": 11},
        {"name": "Too many rounds", "prompt": "Valid prompt", "quality_rounds": 4},
        {"name": "Round type", "prompt": "Valid prompt", "n": "many"},
    ]
    for body in invalid_bodies:
        response = client.post("/api/presets", json=body, headers=h)
        assert response.status_code == 422, (body, response.status_code, response.text)
    assert len(client.get("/api/presets", headers=h).json()["presets"]) == before
    # Invalid update leaves the existing row unchanged.
    bad_update = client.put(
        f"/api/presets/{first_id}",
        json={"name": "CINEMATIC", "prompt": "Valid prompt", "aspect_ratio": "2:1"},
        headers=h,
    )
    assert bad_update.status_code == 422
    stored = [p for p in client.get("/api/presets", headers=h).json()["presets"] if p["id"] == first_id][0]
    assert stored["prompt"] == "A cinematic prompt for testing"

    # Valid edge combinations are accepted.
    for body in (
        {
            "name": "Four independent",
            "prompt": "Four independent images",
            "independent_images": True,
            "n": 4,
        },
        {
            "name": "Two independent",
            "prompt": "Two independent images",
            "independent_images": True,
            "n": 2,
            "quality_rounds": 0,
        },
        {
            "name": "Ten with quality",
            "prompt": "Ten images with quality loop",
            "n": 10,
            "quality_rounds": 3,
        },
    ):
        response = client.post("/api/presets", json=body, headers=h)
        assert response.status_code == 201, (body, response.text)

    # Cap: exactly 100 presets. Fill directly to 99, add one via API, refuse the 101st.
    with ctx.engine.begin() as conn:
        conn.execute(delete(ctx.prompt_presets))
        for index in range(99):
            stamp = f"2026-01-01T00:00:{index:02d}+00:00"
            conn.execute(
                ctx.prompt_presets.insert().values(
                    id=str(uuid.uuid4()),
                    name=f"Seed preset {index}",
                    prompt=f"Seed prompt {index}",
                    aspect_ratio="1:1",
                    quality_preference="best",
                    n=1,
                    independent_images=0,
                    quality_rounds=0,
                    text_overlay=0,
                    created_at=stamp,
                    updated_at=stamp,
                )
            )
    hundredth = client.post(
        "/api/presets",
        json={"name": "The hundredth", "prompt": "The hundredth preset prompt"},
        headers=h,
    )
    assert hundredth.status_code == 201, hundredth.text
    assert len(client.get("/api/presets", headers=h).json()["presets"]) == 100
    refused = client.post(
        "/api/presets",
        json={"name": "The hundred and first", "prompt": "One too many preset prompts"},
        headers=h,
    )
    assert refused.status_code in (409, 422), refused.text
    assert "100" in refused.text and "limit" in refused.text.lower()
    assert len(client.get("/api/presets", headers=h).json()["presets"]) == 100
    # Deleting one frees a slot again.
    assert client.delete(f"/api/presets/{hundredth.json()['id']}", headers=h).status_code == 200
    replacement = client.post(
        "/api/presets",
        json={"name": "Replacement", "prompt": "A replacement preset prompt"},
        headers=h,
    )
    assert replacement.status_code == 201, replacement.text
    assert len(client.get("/api/presets", headers=h).json()["presets"]) == 100


# ------------------------------------------------------------- 4. regenerate
def test_regenerate_copies_fields_and_leaves_source_unchanged(hub):
    client, ctx = hub
    client.cookies.clear()
    missing = uuid.uuid4()
    assert client.post(f"/api/jobs/{missing}/regenerate", json={}).status_code == 401
    h = auth(client)
    account = _account(client, h, "Regenerate account")
    upload_id = _upload(client, h)
    source_id = _queue(
        client,
        h,
        account,
        prompt="Regenerate this exact prompt",
        aspect_ratio="16:9",
        quality_preference="draft",
        n=2,
        independent_images=True,
        text_overlay=True,
        quality_rounds=0,
        upload_id=upload_id,
    )
    source_before = _job_row(ctx, source_id)

    assert (
        client.post(f"/api/jobs/{source_id}/regenerate", json={}).status_code == 403
    )
    assert _job_count(ctx) == 1

    response = client.post(f"/api/jobs/{source_id}/regenerate", json={}, headers=h)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["source_job_id"] == source_id
    assert body["status"] == "queued"
    assert body["n"] == 2
    assert body["deduplicated"] is False
    new_id = body["id"]
    assert new_id != source_id

    new_row = _job_row(ctx, new_id)
    assert new_row["account_id"] == account
    assert new_row["prompt"] == source_before["prompt"]
    assert new_row["aspect_ratio"] == "16:9"
    assert new_row["quality_preference"] == "draft"
    assert new_row["n"] == 2
    assert new_row["independent_images"] == 1
    assert new_row["text_overlay"] == 1
    assert new_row["quality_rounds"] == 0
    assert new_row["reference_upload_id"] == upload_id
    assert new_row["reference_count"] == source_before["reference_count"]
    assert new_row["status"] == "queued"
    assert new_row["idempotency_key"] is None

    # Source row (status, prompt, options, upload) is byte-for-byte unchanged.
    assert _job_row(ctx, source_id) == source_before

    audits = _audits(ctx, "job.regenerate")
    assert len(audits) == 1
    assert json.loads(audits[0]["detail"]) == {
        "source_job_id": source_id,
        "new_job_id": new_id,
    }
    assert "Regenerate this exact prompt" not in audits[0]["detail"]

    # Quality-loop options copy too; a body-less POST is accepted (idempotency optional).
    source2 = _queue(
        client,
        h,
        account,
        prompt="Regenerate with quality loop",
        n=1,
        quality_rounds=2,
        text_overlay=False,
        independent_images=False,
    )
    source2_before = _job_row(ctx, source2)
    response2 = client.post(f"/api/jobs/{source2}/regenerate", headers=h)
    assert response2.status_code == 202, response2.text
    body2 = response2.json()
    assert body2["status"] == "queued" and body2["n"] == 1
    new2 = _job_row(ctx, body2["id"])
    assert new2["quality_rounds"] == 2
    assert new2["independent_images"] == 0
    assert new2["text_overlay"] == 0
    assert new2["reference_upload_id"] is None
    assert new2["prompt"] == "Regenerate with quality loop"
    assert _job_row(ctx, source2) == source2_before


def test_regenerate_negative_cases_and_idempotency(hub):
    client, ctx = hub
    h = auth(client)

    # Unknown source job.
    missing = client.post(f"/api/jobs/{uuid.uuid4()}/regenerate", json={}, headers=h)
    assert missing.status_code == 404

    # Archived account: 409 and no new job.
    archived_account = _account(client, h, "Regenerate archived")
    archived_source = _queue(client, h, archived_account, "Archived source prompt")
    _update_job(ctx, archived_source, status="completed", finished_at=ctx.now())
    archived = client.post(
        f"/api/accounts/{archived_account}/archive", headers=h
    )
    assert archived.status_code == 200, archived.text
    count_before = _job_count(ctx)
    response = client.post(
        f"/api/jobs/{archived_source}/regenerate", json={}, headers=h
    )
    assert response.status_code == 409
    assert "archived" in response.text.lower()
    assert _job_count(ctx) == count_before

    # Missing account row (job left behind): 409, not 500/404.
    gone_account = _account(client, h, "Regenerate gone")
    gone_source = _queue(client, h, gone_account, "Gone account source prompt")
    with ctx.engine.begin() as conn:
        conn.execute(ctx.accounts.delete().where(ctx.accounts.c.id == gone_account))
    response = client.post(f"/api/jobs/{gone_source}/regenerate", json={}, headers=h)
    assert response.status_code == 409
    assert "account" in response.text.lower()
    assert _job_count(ctx) == count_before + 1

    # Expired reference upload: pre-checked before queueing -> clear 409, no new job.
    account = _account(client, h, "Regenerate upload")
    upload_id = _upload(client, h)
    upload_source = _queue(
        client, h, account, "Source with references", upload_id=upload_id
    )
    ctx.release_upload(upload_id)
    assert not _upload_dir(ctx, upload_id).exists()
    count_before = _job_count(ctx)
    response = client.post(
        f"/api/jobs/{upload_source}/regenerate",
        json={"idempotency_key": "regen-expired-0001"},
        headers=h,
    )
    assert response.status_code == 409, response.text
    assert (
        response.json()["detail"]
        == "Reference images from the original job expired; re-attach them in Studio."
    )
    assert _job_count(ctx) == count_before
    assert not _audits(ctx, "job.regenerate")

    # Idempotency: same key + same payload dedupes; audit only records a real creation.
    source = _queue(client, h, account, "Idempotent regenerate source")
    first = client.post(
        f"/api/jobs/{source}/regenerate",
        json={"idempotency_key": "regen-dedupe-0001"},
        headers=h,
    )
    assert first.status_code == 202, first.text
    first_body = first.json()
    assert first_body["deduplicated"] is False
    count_after_first = _job_count(ctx)
    second = client.post(
        f"/api/jobs/{source}/regenerate",
        json={"idempotency_key": "regen-dedupe-0001"},
        headers=h,
    )
    assert second.status_code == 202, second.text
    second_body = second.json()
    assert second_body["id"] == first_body["id"]
    assert second_body["deduplicated"] is True
    assert second_body["status"] == "queued"
    assert second_body["n"] == first_body["n"]
    assert _job_count(ctx) == count_after_first
    regen_audits = _audits(ctx, "job.regenerate")
    assert len(regen_audits) == 1
    assert json.loads(regen_audits[0]["detail"])["new_job_id"] == first_body["id"]

    # Same key with a different payload (different source prompt/options) -> 409.
    other_source = _queue(
        client, h, account, "Different regenerate source", aspect_ratio="16:9"
    )
    count_before_conflict = _job_count(ctx)
    conflict = client.post(
        f"/api/jobs/{other_source}/regenerate",
        json={"idempotency_key": "regen-dedupe-0001"},
        headers=h,
    )
    assert conflict.status_code == 409
    assert "idempotency" in conflict.text.lower()
    assert _job_count(ctx) == count_before_conflict

    # Key validation: too short -> schema 422; bad characters -> queue validation 422.
    assert (
        client.post(
            f"/api/jobs/{source}/regenerate",
            json={"idempotency_key": "short"},
            headers=h,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/jobs/{source}/regenerate",
            json={"idempotency_key": "bad key with spaces"},
            headers=h,
        ).status_code
        == 422
    )


# --------------------------------------------------------- 5. original images
def _write_original(ctx, account_id, filename, data):
    folder = ctx.DATA / "accounts" / account_id / "gateway" / "public" / "images"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    path.write_bytes(data)
    return path


def _set_original_urls(ctx, job_id, urls):
    _update_job(ctx, job_id, quality_meta=json.dumps({"original_urls": urls}))


def test_original_image_serves_only_valid_local_files(hub):
    client, ctx = hub
    h = auth(client)
    account = _account(client, h, "Original account")
    port = ctx.query_account(account)["port"]
    job_id = _queue(client, h, account, "Quality compare job")

    # Media types by extension; Cache-Control private/no-store and filename disposition.
    for extension, media_type in (
        ("png", "image/png"),
        ("jpg", "image/jpeg"),
        ("jpeg", "image/jpeg"),
        ("webp", "image/webp"),
    ):
        filename = f"{uuid.uuid4()}.{extension}"
        data = f"original-bytes-{extension}".encode()
        _write_original(ctx, account, filename, data)
        _set_original_urls(
            ctx, job_id, [f"http://127.0.0.1:{port}/images/{filename}"]
        )
        response = client.get(f"/api/jobs/{job_id}/original/0", headers=h)
        assert response.status_code == 200, (extension, response.text)
        assert response.content == data
        assert response.headers["content-type"].startswith(media_type)
        assert response.headers["cache-control"] == "private, no-store"
        assert filename in response.headers.get("content-disposition", "")

    # localhost is accepted as well as 127.0.0.1.
    filename = f"{uuid.uuid4()}.png"
    data = png_bytes()
    _write_original(ctx, account, filename, data)
    _set_original_urls(ctx, job_id, [f"http://localhost:{port}/images/{filename}"])
    response = client.get(f"/api/jobs/{job_id}/original/0", headers=h)
    assert response.status_code == 200
    assert response.content == data

    # A valid-shaped URL for a file under a *different* account's directory -> 404.
    other_account = _account(client, h, "Other original account")
    other_name = f"{uuid.uuid4()}.png"
    _write_original(ctx, other_account, other_name, b"other account bytes")
    _set_original_urls(ctx, job_id, [f"http://127.0.0.1:{port}/images/{other_name}"])
    assert client.get(f"/api/jobs/{job_id}/original/0", headers=h).status_code == 404

    # Traversal / wrong host / wrong port / wrong scheme / bad shape / non-image.
    escape_path = ctx.DATA / "accounts" / account / "gateway" / "public" / "secret.png"
    escape_path.write_bytes(b"must not be served")
    _write_original(ctx, account, f"{uuid.uuid4()}.gif", b"gif")
    bad_urls = [
        f"http://127.0.0.1:{port}/images/../secret.png",
        f"http://127.0.0.1:{port}/images/%2e%2e/secret.png",
        f"http://127.0.0.1:{port}/images/../../secret.png",
        f"http://evil.example:{port}/images/{filename}",
        f"http://127.0.0.1:{port + 1}/images/{filename}",
        f"https://127.0.0.1:{port}/images/{filename}",
        f"http://127.0.0.1/images/{filename}",
        f"http://user@127.0.0.1:{port}/images/{filename}",
        f"file:///c:/windows/win.ini",
        f"http://127.0.0.1:{port}/images/not-a-uuid.png",
        f"http://127.0.0.1:{port}/images/{uuid.uuid4()}.gif",
        f"http://127.0.0.1:{port}/images/{uuid.uuid4()}.png/extra",
    ]
    for bad in bad_urls:
        _set_original_urls(ctx, job_id, [bad])
        response = client.get(f"/api/jobs/{job_id}/original/0", headers=h)
        assert response.status_code == 404, (bad, response.status_code, response.text)
        assert b"must not be served" not in response.content
    _set_original_urls(ctx, job_id, [f"http://127.0.0.1:{port}/images/{filename}"])

    # Position bounds and malformed meta.
    _set_original_urls(
        ctx,
        job_id,
        [
            f"http://127.0.0.1:{port}/images/{filename}",
            f"http://127.0.0.1:{port}/images/{filename}",
        ],
    )
    assert client.get(f"/api/jobs/{job_id}/original/1", headers=h).status_code == 200
    assert client.get(f"/api/jobs/{job_id}/original/2", headers=h).status_code == 404
    assert client.get(f"/api/jobs/{job_id}/original/-1", headers=h).status_code == 404
    assert client.get(f"/api/jobs/{job_id}/original/abc", headers=h).status_code == 422
    _update_job(ctx, job_id, quality_meta="not-json")
    assert client.get(f"/api/jobs/{job_id}/original/0", headers=h).status_code == 404
    _update_job(ctx, job_id, quality_meta=json.dumps({"original_urls": "nope"}))
    assert client.get(f"/api/jobs/{job_id}/original/0", headers=h).status_code == 404
    _update_job(ctx, job_id, quality_meta=None)
    assert client.get(f"/api/jobs/{job_id}/original/0", headers=h).status_code == 404

    # Missing file on the worker -> exact message.
    ghost = f"{uuid.uuid4()}.png"
    _set_original_urls(ctx, job_id, [f"http://127.0.0.1:{port}/images/{ghost}"])
    missing_file = client.get(f"/api/jobs/{job_id}/original/0", headers=h)
    assert missing_file.status_code == 404
    assert (
        missing_file.json()["detail"]
        == "The original image is no longer available on this worker."
    )

    # Unknown job and authentication.
    assert (
        client.get(f"/api/jobs/{uuid.uuid4()}/original/0", headers=h).status_code == 404
    )
    _write_original(ctx, account, filename, data)
    _set_original_urls(ctx, job_id, [f"http://127.0.0.1:{port}/images/{filename}"])
    client.cookies.clear()
    assert client.get(f"/api/jobs/{job_id}/original/0").status_code == 401


# ----------------------------------------------------------- 6. health counters
def test_health_reports_queued_stuck_and_oldest_queued_age(hub):
    client, ctx = hub
    # No queued jobs -> counters are zero/None and no account labels leak.
    empty = client.get("/api/health")
    assert empty.status_code == 200
    assert empty.json()["queued_stuck"] == 0
    assert empty.json()["oldest_queued_age_sec"] is None

    h = auth(client)
    healthy = _account(client, h, "Healthy labels")
    paused = _account(client, h, "Paused labels")
    blocked = _account(client, h, "Blocked labels")
    archived = _account(client, h, "Archived labels")

    jobs = {
        "healthy": _queue(client, h, healthy, "Healthy queued"),
        "paused": _queue(client, h, paused, "Paused queued"),
        "blocked": _queue(client, h, blocked, "Blocked queued"),
        "archived": _queue(client, h, archived, "Archived queued"),
    }
    # Paused dispatch, identity mismatch and archived account (all direct DB setup; the
    # queued jobs already exist) plus one old job for the age counter.
    _update_account(ctx, paused, dispatch_enabled=0)
    _update_account(ctx, blocked, identity_state="mismatch")
    _update_account(ctx, archived, archived_at=ctx.now())
    old_iso = (datetime.now(timezone.utc) - timedelta(seconds=130)).isoformat()
    _update_job(ctx, jobs["paused"], created_at=old_iso)
    # A completed job must not count as queued or stuck.
    done = _queue(client, h, healthy, "Done queued")
    _update_job(ctx, done, status="completed", finished_at=ctx.now())

    body = client.get("/api/health").json()
    assert body["queued"] == 4
    assert body["queued_stuck"] == 3
    assert isinstance(body["oldest_queued_age_sec"], int)
    assert 128 <= body["oldest_queued_age_sec"] <= 200
    # Counters only: no account names or paths in the health payload.
    text = client.get("/api/health").text
    for name in ("Healthy labels", "Paused labels", "Blocked labels", "Archived labels"):
        assert name not in text
    assert str(ctx.DATA) not in text

    # Global dispatch pause / low disk keep jobs waiting but are not "account stuck".
    client.patch(
        "/api/control", json={"dispatch_paused": True}, headers=h
    ).raise_for_status()
    ctx.disk_low = True
    still = client.get("/api/health").json()
    assert still["queued_stuck"] == 3

    # Un-sticking the three accounts returns the counter to 0; the age counter remains
    # for the still-queued jobs.
    _update_account(ctx, paused, dispatch_enabled=1, cooldown_until=None)
    _update_account(ctx, blocked, identity_state="unknown")
    _update_account(ctx, archived, archived_at=None)
    assert client.get("/api/health").json()["queued_stuck"] == 0
    assert client.get("/api/health").json()["oldest_queued_age_sec"] is not None


# ------------------------------------------------------------- 7. SSE stream
class _FakeRequest:
    def __init__(self, disconnect_after=None):
        self.calls = 0
        self.disconnect_after = disconnect_after

    async def is_disconnected(self):
        self.calls += 1
        return self.disconnect_after is not None and self.calls >= self.disconnect_after


def test_snapshot_revision_changes_on_mutations_and_is_stable(hub, monkeypatch):
    client, ctx = hub

    def _no_probe(*args, **kwargs):
        raise AssertionError("snapshot_revision must not probe workers upstream")

    monkeypatch.setattr(ctx, "upstream_probe", _no_probe)
    monkeypatch.setattr(ctx, "session_probe", _no_probe)
    monkeypatch.setattr(ctx, "plan_snapshot", _no_probe)

    revision = ctx.snapshot_revision()
    assert re.fullmatch(r"[0-9a-f]{16}", revision)
    assert ctx.snapshot_revision() == revision

    h = auth(client)
    account = _account(client, h, "Revision account")
    after_account = ctx.snapshot_revision()
    assert after_account != revision

    # Every account field in the revision contract is observed.
    for key, value in (
        ("name", "Revision account renamed"),
        ("archived_at", "2030-01-01T00:00:00+00:00"),
        ("dispatch_enabled", 0),
        ("cooldown_until", "2030-01-01T00:00:00+00:00"),
        ("identity_state", "mismatch"),
        ("identity_email", "operator@example.com"),
        ("plan_label", "plus"),
        ("plan_checked_at", "2030-01-01T00:00:00+00:00"),
        ("project_url", "https://chatgpt.com/g/g-p-abc123/project"),
    ):
        before = ctx.snapshot_revision()
        _update_account(ctx, account, **{key: value})
        after = ctx.snapshot_revision()
        assert after != before, key
    # Un-archive so the account can accept the jobs used by the remaining assertions.
    _update_account(ctx, account, archived_at=None)

    # process_state is part of the per-account tuple (in-memory, no probes).
    before = ctx.snapshot_revision()
    monkeypatch.setattr(ctx, "process_state", lambda acc: "running")
    after = ctx.snapshot_revision()
    assert after != before
    monkeypatch.setattr(ctx, "process_state", lambda acc: "stopped")
    assert ctx.snapshot_revision() == before

    # Job creation changes counts/latest; every serialized latest-job field is observed.
    job_id = _queue(client, h, account, "Revision job")
    after_job = ctx.snapshot_revision()
    assert after_job != after
    for key, value in (
        ("error", "some error text"),
        ("started_at", "2030-01-01T00:01:00+00:00"),
        ("finished_at", "2030-01-01T00:02:00+00:00"),
        ("quality_score", 8),
        ("resolved_at", "2030-01-01T00:03:00+00:00"),
    ):
        before = ctx.snapshot_revision()
        _update_job(ctx, job_id, **{key: value})
        after = ctx.snapshot_revision()
        assert after != before, key
    before = ctx.snapshot_revision()
    _update_job(ctx, job_id, status="completed")
    assert ctx.snapshot_revision() != before

    # Fields deliberately not in the revision payload do not churn the hash.
    before = ctx.snapshot_revision()
    _update_job(
        ctx,
        job_id,
        prompt="Changed prompt that is not hashed",
        thinking_requested="high",
        thinking_applied="high",
    )
    assert ctx.snapshot_revision() == before

    # Only the 3 newest jobs are fingerprinted: changing an older job's error keeps the
    # revision stable, changing the newest job's error changes it.
    old_jobs = []
    for index in range(4):
        old_jobs.append(_queue(client, h, account, f"Revision cap job {index}"))
        _update_job(
            ctx,
            old_jobs[-1],
            created_at=f"2031-01-0{index + 1}T00:00:00+00:00",
        )
    capped = ctx.snapshot_revision()
    _update_job(ctx, old_jobs[0], error="oldest job error")  # 4th newest, not in top 3
    assert ctx.snapshot_revision() == capped
    _update_job(ctx, old_jobs[-1], error="newest job error")  # in top 3
    assert ctx.snapshot_revision() != capped

    # Settings in the revision contract change the hash.
    for payload in (
        {"global_max_inflight": 5},
        {"max_pending_jobs": 500},
        {"gateway_max_tabs": 2},
        {"dispatch_paused": True},
    ):
        before = ctx.snapshot_revision()
        response = client.patch("/api/control", json=payload, headers=h)
        assert response.status_code == 200, response.text
        assert ctx.snapshot_revision() != before, payload

    # In-memory active job count (under queue_guard) changes the hash; removing it
    # restores the earlier revision exactly.
    before = ctx.snapshot_revision()
    with ctx.queue_guard:
        ctx.active_jobs.add("active-revision-job")
    assert ctx.snapshot_revision() != before
    with ctx.queue_guard:
        ctx.active_jobs.discard("active-revision-job")
    assert ctx.snapshot_revision() == before


def test_stream_events_yields_initial_then_changed_revision(hub):
    client, ctx = hub
    h = auth(client)
    account = _account(client, h, "SSE account")
    request = _FakeRequest()

    async def run():
        initial = ctx.snapshot_revision()

        async def mutate():
            await asyncio.sleep(0.06)
            with ctx.engine.begin() as conn:
                conn.execute(
                    update(ctx.accounts)
                    .where(ctx.accounts.c.id == account)
                    .values(name="SSE account renamed")
                )

        task = asyncio.create_task(mutate())
        chunks = []
        async for chunk in hub_events.stream_events(
            ctx,
            request,
            interval=0.02,
            heartbeat=0.5,
            max_events=2,
            max_seconds=2.0,
        ):
            chunks.append(chunk)
        await task
        return initial, chunks

    initial, chunks = asyncio.run(run())
    assert len(chunks) == 2, chunks
    assert chunks[0] == (
        f"event: revision\ndata: {json.dumps({'rev': initial})}\n\n"
    ).encode("utf-8")
    second = json.loads(chunks[1].decode("utf-8").split("data: ", 1)[1])
    assert second["rev"] != initial
    assert second["rev"] == ctx.snapshot_revision()


def test_stream_events_bounds_heartbeat_disconnect_and_route(hub, monkeypatch):
    client, ctx = hub
    h = auth(client)

    # max_events caps emitted revision events (the initial event counts).
    async def collect(request, **kwargs):
        return [chunk async for chunk in hub_events.stream_events(ctx, request, **kwargs)]

    single = asyncio.run(
        collect(
            _FakeRequest(),
            interval=0.01,
            heartbeat=0.02,
            max_events=1,
            max_seconds=2.0,
        )
    )
    assert len(single) == 1
    assert single[0].startswith(b"event: revision\ndata: ")

    # max_seconds bounds the stream; silence emits serve-time keep-alives.
    started = time.monotonic()
    bounded = asyncio.run(
        collect(
            _FakeRequest(),
            interval=0.02,
            heartbeat=0.05,
            max_events=None,
            max_seconds=0.22,
        )
    )
    elapsed = time.monotonic() - started
    assert bounded[0].startswith(b"event: revision")
    assert b": keep-alive\n\n" in bounded
    assert 0.15 <= elapsed < 3.0, elapsed

    # A disconnected client ends the generator promptly.
    started = time.monotonic()
    disconnected = asyncio.run(
        collect(
            _FakeRequest(disconnect_after=1),
            interval=0.01,
            heartbeat=10.0,
            max_events=None,
            max_seconds=5.0,
        )
    )
    elapsed = time.monotonic() - started
    assert len(disconnected) == 1
    assert elapsed < 1.5, elapsed

    # StreamingResponse contract: SSE media type + anti-buffering headers.
    response = hub_events.stream_route(ctx, _FakeRequest())
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["connection"] == "keep-alive"

    # Route requires the admin session; an unauthenticated request is refused before
    # the generator is ever consumed.
    client.cookies.clear()
    assert client.get("/api/events").status_code == 401

    # With a bounded fake generator (so TestClient never hangs on a live stream), an
    # authenticated GET goes through the real route and SSE headers.
    async def finite_stream(ctx, request, **kwargs):
        yield b"event: revision\ndata: {\"rev\": \"test\"}\n\n"

    monkeypatch.setattr(hub_events, "stream_events", finite_stream)
    h = auth(client)
    stream = client.get("/api/events", headers=h)
    assert stream.status_code == 200, stream.text
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert stream.headers["cache-control"] == "no-cache"
    assert stream.headers["x-accel-buffering"] == "no"
    assert "event: revision" in stream.text


def test_login_and_live_pages_use_night_darkroom_palette():
    """The standalone remote-login and live-view pages must match the Darkroom theme.

    They are served outside the SPA shell, so they carry their own CSS; the old navy/lime
    palette (#080f1e tile, #b9f85c accent) would otherwise flash a 2023 dashboard when the
    operator opens a worker. Keep the shared self-hosted type and the warm tokens.
    """
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for name in ("live_page.py", "login_page.py"):
        src = (root / "hub" / name).read_text(encoding="utf-8")
        assert "/static/fonts/fonts.css" in src, f"{name} must load the self-hosted fonts"
        assert "Big Shoulders Display" in src and "Public Sans" in src
        for token in ("#0d0c0b", "#ff5d3d", "#f4eee4", "#ff5d3d"):
            assert token in src, f"{name} missing Darkroom token {token}"
        for legacy in ("#080f1e", "#0f1b2d", "#b9f85c", "#172940", "#0a1220", "system-ui, sans-serif"):
            assert legacy not in src, f"{name} still uses legacy palette/font {legacy}"
