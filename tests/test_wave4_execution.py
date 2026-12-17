"""Wave-4 execution safety: overlay+quality skip and resilient terminal status writes."""

import io
from types import SimpleNamespace

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from helpers import auth
from hub import execution


def _png(color="#278c76"):
    stream = io.BytesIO()
    Image.new("RGB", (120, 90), color).save(stream, "PNG")
    return stream.getvalue()


def _prepare(loaded, monkeypatch, name):
    client, ctx = loaded
    headers = auth(client)
    ctx.stop_scheduler()
    account = client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=headers
    ).json()
    monkeypatch.setattr(ctx, "process_state", lambda a: "running")
    monkeypatch.setattr(ctx, "upstream_probe", lambda a: True)
    return client, ctx, headers, account


def _queue(client, headers, account, **body):
    payload = {"account_id": account["id"], "prompt": "wave4 probe", **body}
    response = client.post("/api/generate", json=payload, headers=headers)
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    with client.app.state.hub.engine.begin() as conn:
        conn.execute(
            update(client.app.state.hub.jobs)
            .where(client.app.state.hub.jobs.c.id == job_id)
            .values(status="running", started_at=client.app.state.hub.now())
        )
    return job_id


def test_text_overlay_job_skips_quality_gate(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Overlay quality skip")
    job_id = _queue(
        client,
        headers,
        account,
        prompt="A banner with the exact text «QUALITY SKIP 42»",
        quality_rounds=1,
        text_overlay=True,
    )

    def no_review(*args, **kwargs):
        raise AssertionError("quality gate must be skipped for text-overlay jobs")

    monkeypatch.setattr(execution, "_apply_quality_gate", no_review)
    raw = _png()
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"url": "http://127.0.0.1:41000/images/raw.png"}]},
        ),
    )
    monkeypatch.setattr(
        execution, "_download_image_bytes", lambda url: (raw, "image/png")
    )

    execution.execute_job(
        ctx, job_id, ctx.query_account(account["id"]),
        "A banner with the exact text «QUALITY SKIP 42»", "1:1", "balanced", 1,
    )
    row = client.get(f"/api/jobs/{job_id}").json()
    assert row["status"] == "completed", row
    assert row["image_count"] == 1
    assert row["quality_verdict"] == "skipped"
    assert "text overlay job" in row["quality_meta"]
    assert row["quality_score"] is None


class _FlakyEngine:
    def __init__(self, real, fail_times):
        self.real = real
        self.fail_times = fail_times
        self.calls = 0

    def begin(self):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise OperationalError("UPDATE jobs", {}, Exception("database is locked"))
        return self.real.begin()


def test_settle_job_recovers_after_transient_lock(loaded, monkeypatch):
    client, ctx = loaded
    sleeps = []
    monkeypatch.setattr(execution.time, "sleep", lambda s: sleeps.append(s))
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Settle retry", "autostart": False}, headers=headers
    ).json()
    # Insert a running row directly (no worker dispatch involved).
    import uuid

    job_id = str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=job_id,
                account_id=account["id"],
                prompt="settle probe",
                aspect_ratio="1:1",
                quality_preference="best",
                n=1,
                status="running",
                created_at=ctx.now(),
                started_at=ctx.now(),
            )
        )
    flaky = _FlakyEngine(ctx.engine, fail_times=2)
    fake = SimpleNamespace(engine=flaky, jobs=ctx.jobs)
    ok = execution._settle_job(
        fake, job_id, {"status": "completed", "finished_at": ctx.now(), "error": None}
    )
    assert ok is True
    assert flaky.calls == 3  # two failures, third attempt succeeded
    assert sleeps == [0.2, 0.4]
    row = client.get(f"/api/jobs/{job_id}").json()
    assert row["status"] == "completed"


def test_settle_job_falls_back_to_minimal_columns(loaded, monkeypatch):
    client, ctx = loaded
    monkeypatch.setattr(execution.time, "sleep", lambda s: None)
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Settle minimal", "autostart": False}, headers=headers
    ).json()
    import uuid

    job_id = str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=job_id,
                account_id=account["id"],
                prompt="settle minimal",
                aspect_ratio="1:1",
                quality_preference="best",
                n=1,
                status="running",
                created_at=ctx.now(),
                started_at=ctx.now(),
            )
        )
    flaky = _FlakyEngine(ctx.engine, fail_times=3)
    fake = SimpleNamespace(engine=flaky, jobs=ctx.jobs)
    ok = execution._settle_job(
        fake,
        job_id,
        {
            "status": "partial",
            "finished_at": ctx.now(),
            "error": "Only 1 of 2",
            "quality_score": 9,
            "quality_verdict": "pass",
        },
    )
    assert ok is True
    assert flaky.calls == 4  # three full attempts + one minimal attempt
    row = client.get(f"/api/jobs/{job_id}").json()
    assert row["status"] == "partial"
    assert row["error"] == "Only 1 of 2"
    assert row["quality_score"] is None  # minimal fallback dropped optional echo fields


def test_settle_job_never_raises_when_database_stays_locked(loaded, monkeypatch):
    client, ctx = loaded
    monkeypatch.setattr(execution.time, "sleep", lambda s: None)
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Settle dead", "autostart": False}, headers=headers
    ).json()
    import uuid

    job_id = str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=job_id,
                account_id=account["id"],
                prompt="settle dead",
                aspect_ratio="1:1",
                quality_preference="best",
                n=1,
                status="running",
                created_at=ctx.now(),
                started_at=ctx.now(),
            )
        )
    always = _FlakyEngine(ctx.engine, fail_times=99)
    fake = SimpleNamespace(engine=always, jobs=ctx.jobs)
    ok = execution._settle_job(
        fake, job_id, {"status": "failed", "finished_at": ctx.now(), "error": "boom"}
    )
    assert ok is False
    assert always.calls == 4
    # The row stays running on purpose: the scheduler stale-running reaper turns it into
    # unknown (never a mislabeled failed/partial) once the age threshold passes.
    with ctx.engine.connect() as conn:
        status = conn.execute(
            select(ctx.jobs.c.status).where(ctx.jobs.c.id == job_id)
        ).scalar_one()
    assert status == "running"
