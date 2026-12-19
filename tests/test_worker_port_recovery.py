"""Use real loopback sockets and an isolated mock gateway. No provider traffic."""
import socket
import time
from types import SimpleNamespace

import pytest

from helpers import auth, fake_gateway
from hub import worker_process as wp


def account(client, ctx, headers, name="Recovery"):
    resp = client.post("/api/accounts", headers=headers, json={"name": name, "autostart": False})
    return ctx.query_account(resp.json()["id"])


def test_occupied_worker_port_recovers_queued_job_once(loaded, monkeypatch, tmp_path):
    client, ctx = loaded
    headers = auth(client)
    vendor, _ = fake_gateway(tmp_path)
    monkeypatch.setattr(ctx, "VENDOR", vendor)
    monkeypatch.setenv("DISPLAY", ":test-mock-only")
    acc = account(client, ctx, headers)
    other = account(client, ctx, headers, "Another")
    request = dict(account_id=acc["id"], prompt="single image", aspect_ratio="1:1",
                   idempotency_key="port-recovery-check")
    with socket.socket() as foreign:
        foreign.bind(("127.0.0.1", acc["port"]))
        foreign.listen(16)
        first = client.post("/api/generate", json=request, headers=headers)
        assert first.status_code == 202, first.text
        job_id = first.json()["id"]
        end = time.monotonic() + 30
        while time.monotonic() < end:
            status = client.get("/api/jobs/" + job_id, headers=headers).json()["status"]
            if status not in ("queued", "running"):
                break
            time.sleep(0.15)
        assert status == "completed"
        moved = ctx.query_account(acc["id"])
        assert moved["port"] not in (acc["port"], other["port"])
        assert moved["api_secret"] == acc["api_secret"]
        assert ctx.upstream(acc) == ctx.upstream(moved)
        assert ctx.upstream_probe(acc)
        assert ctx.listening(acc["port"])
        assert client.post("/api/generate", json=request, headers=headers).json()["id"] == job_id
        assert ctx.query_account(other["id"])["port"] == other["port"]
        with ctx.engine.connect() as conn:
            assert len(conn.execute(ctx.jobs.select()).all()) == 1


def test_port_change_requires_matching_row_and_no_active_job(loaded, monkeypatch):
    client, ctx = loaded
    acc = account(client, ctx, auth(client))
    monkeypatch.setattr(ctx, "port_available", lambda p: p != acc["port"])
    monkeypatch.setattr(ctx, "reclaim_orphan_worker", lambda a: False)
    ctx.active_per_account[acc["id"]] = 1
    with pytest.raises(RuntimeError, match="active jobs"):
        wp._launch_address(ctx, acc)
    ctx.active_per_account.clear()
    with ctx.engine.begin() as conn:
        conn.execute(ctx.accounts.update().values(archived_at="2026-12-19"))
    with pytest.raises(RuntimeError, match="account or running jobs changed"):
        wp._launch_address(ctx, acc)
    assert ctx.query_account(acc["id"])["port"] == acc["port"]


def test_transient_port_release_preserves_assignment(loaded, monkeypatch):
    client, ctx = loaded
    acc = account(client, ctx, auth(client))
    checks = iter([False, True])
    monkeypatch.setattr(ctx, "port_available", lambda p: next(checks))
    monkeypatch.setattr(ctx, "reclaim_orphan_worker", lambda a: False)
    assert wp._launch_address(ctx, acc) == acc


def test_similar_command_does_not_authorize_termination(loaded, monkeypatch):
    client, ctx = loaded
    acc = account(client, ctx, auth(client))
    directory = str(ctx.DATA / "accounts" / acc["id"] / "gateway")
    proc = SimpleNamespace(pid=1234, info={"name": "node", "cmdline": ["node", "src/server.js", directory]},
                           cwd=lambda: directory + "-other", net_connections=lambda **kw: [])
    monkeypatch.setattr(ctx, "port_available", lambda p: False)
    monkeypatch.setattr(wp.psutil, "process_iter", lambda attrs: [proc])
    monkeypatch.setattr(wp, "_kill_tree", lambda pid: pytest.fail("foreign process terminated"))
    assert not wp.reclaim_orphan_worker(ctx, acc)
    proc.cwd = lambda: directory
    assert not wp.reclaim_orphan_worker(ctx, acc)
