"""P3/P5 regressions: overlay-original cleanup and doctor live-DB RAM budget.

The maintenance sweep may delete ``data/overlay_originals/<job_id>/`` only for jobs that
are already terminal and older than the retention window; queued/running/unknown jobs,
recent directories and orphan directories must survive. Doctor's RAM warning must read
the live ``control_settings`` rows instead of a stale env value.
"""
import importlib.util
import json
import os
import sqlite3
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from helpers import auth  # noqa: E402

TERMINAL_STATUSES = ("completed", "partial", "failed", "canceled", "rate_limited")


def _settings(**values):
    return lambda key: values.get(key, 0)


def _load_doctor():
    spec = importlib.util.spec_from_file_location(
        "doctor_maintenance_test", ROOT / "scripts" / "doctor.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _add_job(ctx, account_id, status):
    job_id = str(uuid.uuid4())
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.jobs.insert().values(
                id=job_id,
                account_id=account_id,
                prompt="overlay cleanup test",
                aspect_ratio="1:1",
                status=status,
                created_at=ctx.now(),
            )
        )
    return job_id


def _overlay_dir(ctx, job_id, mtime):
    directory = ctx.DATA / "overlay_originals" / job_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "original-1.bin").write_bytes(b"raw-model-bytes")
    os.utime(directory, (mtime, mtime))
    return directory


@pytest.fixture()
def quiet_hub(loaded_offline):
    """Offline hub with the scheduler stopped, so maintenance only runs on demand."""
    client, ctx = loaded_offline
    from hub.scheduler import stop_scheduler

    stop_scheduler(ctx)
    return client, ctx


# ------------------------------------------------------------------ overlay cleanup
def test_overlay_cleanup_reaps_only_old_terminal_jobs(quiet_hub, monkeypatch):
    client, ctx = quiet_hub
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Overlay cleanup", "autostart": False}, headers=headers
    ).json()
    account_id = account["id"]
    old = time.time() - 3 * 86400
    fresh = time.time()

    old_terminal = {status: _add_job(ctx, account_id, status) for status in TERMINAL_STATUSES}
    live = {
        status: _add_job(ctx, account_id, status)
        for status in ("queued", "running", "unknown")
    }
    recent = _add_job(ctx, account_id, "completed")
    orphan = str(uuid.uuid4())  # directory whose job row does not exist

    directories = {}
    for job_id in [*old_terminal.values(), *live.values(), orphan]:
        directories[job_id] = _overlay_dir(ctx, job_id, old)
    directories[recent] = _overlay_dir(ctx, recent, fresh)

    # A same-named path outside overlay_originals must never be touched.
    outside = ctx.DATA / "gallery" / old_terminal["completed"]
    outside.mkdir(parents=True, exist_ok=True)
    (outside / "original.png").write_bytes(b"gallery-original")
    stray_file = ctx.DATA / "overlay_originals" / "not-a-job.bin"
    stray_file.write_bytes(b"keep")

    monkeypatch.setattr(
        ctx,
        "setting",
        _settings(
            preview_retention_days=0,
            export_retention_hours=0,
            worker_log_max_mb=0,
            upload_retention_hours=0,
            min_free_disk_mb=0,
        ),
    )
    ctx.last_maintenance = 0
    result = ctx._run_maintenance()

    assert result["overlays_removed"] == len(old_terminal)
    for status, job_id in old_terminal.items():
        assert not directories[job_id].exists(), status
    for status, job_id in live.items():
        assert directories[job_id].exists(), status
        assert (directories[job_id] / "original-1.bin").exists()
    assert directories[recent].exists()
    assert directories[orphan].exists()
    assert (outside / "original.png").exists()
    assert stray_file.exists()

    # The audit reports a count only: never a path or job id.
    audit = client.get("/api/control/audit?limit=20").json()
    entry = next(a for a in audit if a["action"] == "maintenance.cleanup")
    detail = json.loads(entry["detail"])
    assert detail["overlays_removed"] == len(old_terminal)
    for job_id in (*old_terminal.values(), *live.values(), recent, orphan):
        assert job_id not in entry["detail"]
    assert "overlay_originals" not in entry["detail"]
    assert str(ctx.DATA) not in entry["detail"]


def test_overlay_retention_reuses_export_window_with_24h_floor(quiet_hub, monkeypatch):
    client, ctx = quiet_hub
    headers = auth(client)
    account = client.post(
        "/api/accounts", json={"name": "Overlay window", "autostart": False}, headers=headers
    ).json()
    older = _add_job(ctx, account["id"], "completed")
    recent = _add_job(ctx, account["id"], "completed")
    older_dir = _overlay_dir(ctx, older, time.time() - 2 * 3600)
    recent_dir = _overlay_dir(ctx, recent, time.time() - 30 * 60)

    # A live export window (1 h) is reused for terminal overlay copies.
    monkeypatch.setattr(ctx, "setting", _settings(export_retention_hours=1, min_free_disk_mb=0))
    ctx.last_maintenance = 0
    assert ctx._run_maintenance()["overlays_removed"] == 1
    assert not older_dir.exists()
    assert recent_dir.exists()

    # Disabling export retention falls back to the 24 h floor: a 12 h old copy stays.
    kept = _add_job(ctx, account["id"], "failed")
    kept_dir = _overlay_dir(ctx, kept, time.time() - 12 * 3600)
    monkeypatch.setattr(ctx, "setting", _settings(export_retention_hours=0, min_free_disk_mb=0))
    ctx.last_maintenance = 0
    assert ctx._run_maintenance()["overlays_removed"] == 0
    assert kept_dir.exists()


def test_overlay_sweep_ignores_paths_outside_its_root(quiet_hub):
    _, ctx = quiet_hub
    from hub import maintenance

    root = ctx.DATA / "overlay_originals"
    root.mkdir(parents=True, exist_ok=True)
    inside = root / "inside"
    inside.mkdir()
    outside = ctx.DATA / "gallery" / "outside"
    outside.mkdir(parents=True)
    plain_file = root / "plain.bin"
    plain_file.write_bytes(b"x")

    assert maintenance._is_direct_child_dir(root, inside) is True
    assert maintenance._is_direct_child_dir(root, outside) is False
    assert maintenance._is_direct_child_dir(root, plain_file) is False


# ------------------------------------------------------------------ doctor RAM budget
def _write_control_db(data_dir, **values):
    data_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(data_dir / "hub.db"))
    try:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS control_settings ("
            "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        for key, value in values.items():
            connection.execute(
                "INSERT OR REPLACE INTO control_settings (key, value, updated_at) "
                "VALUES (?, ?, ?)",
                (key, str(value), "2026-01-01T00:00:00+00:00"),
            )
        connection.commit()
    finally:
        connection.close()


def test_doctor_ram_budget_reads_live_database_not_env(tmp_path):
    doctor = _load_doctor()
    data = tmp_path / "data"
    _write_control_db(data, max_running_accounts="3", min_free_memory_mb="900")
    env = {"MAX_RUNNING_ACCOUNTS": "7", "MIN_FREE_MEMORY_MB": "100"}

    budget = doctor.live_ram_settings(data, env=env)
    assert budget["max_running_accounts"] == 3
    assert budget["min_free_memory_mb"] == 900
    assert budget["max_running_accounts_source"] == "database"
    assert budget["min_free_memory_mb_source"] == "database"

    # Out-of-range rows are clamped exactly like the server schema.
    _write_control_db(data, max_running_accounts="99", min_free_memory_mb="-5")
    budget = doctor.live_ram_settings(data, env=env)
    assert budget["max_running_accounts"] == 16
    assert budget["min_free_memory_mb"] == 0


def test_doctor_ram_budget_falls_back_to_env_then_default(tmp_path):
    doctor = _load_doctor()
    data = tmp_path / "missing-data"
    env = {"MAX_RUNNING_ACCOUNTS": "4", "MIN_FREE_MEMORY_MB": "not-a-number"}

    budget = doctor.live_ram_settings(data, env=env)
    assert budget["max_running_accounts"] == 4
    assert budget["max_running_accounts_source"] == "env"
    assert budget["min_free_memory_mb"] == 600
    assert budget["min_free_memory_mb_source"] == "default"

    # A database without the key still falls back; it does not invent a value.
    _write_control_db(data, global_max_inflight="4", render_wait_sec="8")
    budget = doctor.live_ram_settings(data, env=env)
    assert budget["max_running_accounts"] == 4
    assert budget["max_running_accounts_source"] == "env"

    budget = doctor.live_ram_settings(data, env={})
    assert budget["max_running_accounts"] == 2
    assert budget["max_running_accounts_source"] == "default"
    assert budget["min_free_memory_mb"] == 600


def test_doctor_ram_warning_uses_live_database_value(tmp_path, monkeypatch):
    doctor = _load_doctor()
    import psutil

    data = tmp_path / "data"
    _write_control_db(data, max_running_accounts="3", min_free_memory_mb="600")
    monkeypatch.setenv("MAX_RUNNING_ACCOUNTS", "2")
    # 3.5 GB fits the env value (2 workers) but not the live DB value (3 workers).
    fake = SimpleNamespace(total=8 * 1024**3, available=int(3.5 * 1024**3))
    monkeypatch.setattr(psutil, "virtual_memory", lambda: fake)
    monkeypatch.setattr(doctor, "RESULTS", [])
    monkeypatch.setattr(doctor, "QUIET", True)

    doctor.check_memory(data)

    ram = [item for item in doctor.RESULTS if item["name"] == "ram budget"]
    assert ram and ram[0]["level"] == "warn"
    assert "max_running_accounts=3" in ram[0]["detail"]
    assert "min_free_memory_mb" not in ram[0]["detail"]


def test_doctor_ram_warning_reports_min_free_memory_guard(tmp_path, monkeypatch):
    doctor = _load_doctor()
    import psutil

    data = tmp_path / "data"
    _write_control_db(data, max_running_accounts="1", min_free_memory_mb="1400")
    monkeypatch.delenv("MAX_RUNNING_ACCOUNTS", raising=False)
    fake = SimpleNamespace(total=8 * 1024**3, available=1350 * 1024 * 1024)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: fake)
    monkeypatch.setattr(doctor, "RESULTS", [])
    monkeypatch.setattr(doctor, "QUIET", True)

    doctor.check_memory(data)

    ram = [item for item in doctor.RESULTS if item["name"] == "ram budget"]
    assert ram and ram[0]["level"] == "warn"
    assert "min_free_memory_mb=1400" in ram[0]["detail"]
    assert "max_running_accounts" not in ram[0]["detail"]
