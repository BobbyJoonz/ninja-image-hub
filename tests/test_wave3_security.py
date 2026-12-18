"""Wave 3 security hardening: Windows ACL for auto-login files and login throttling.

Two gaps are covered here:

* ``os.chmod(0o600)`` is effectively a no-op on Windows (the file kept inheriting the
  account directory's ACL). ``hub.accounts._restrict_file_permissions`` now runs
  ``icacls`` there to leave only the current user with full control, and stays
  best-effort so a missing/broken ``icacls`` can never break saving credentials.
* The admin login throttle kept an unbounded per-IP dict and gave no retry hint. It now
  prunes expired attempts, caps tracked IPs, reports retry-after seconds and treats a
  request without a client address as ``unknown``.
"""

import getpass
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import ADMIN_PASSWORD, auth, build_hub  # noqa: E402


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        ctx.stop_scheduler()
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _create_account(client, headers, name="ACL account"):
    response = client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _save_auto_login(client, headers, account_id, password="s3cret-pass"):
    return client.put(
        f"/api/accounts/{account_id}/auto-login",
        headers=headers,
        json={
            "email": "acl@example.com",
            "password": password,
            "totp_secret": "JBSWY3DPEHPK3PXP",
        },
    )


def _stored(ctx, account_id):
    """Decoded stored credentials (DPAPI-sealed on Windows, legacy plaintext otherwise)."""
    from hub import accounts

    return accounts.read_auto_login(ctx, account_id) or {}


# --------------------------------------------------------------------------- Windows ACL


def _icacls_calls(recorded):
    return [
        (command, kwargs)
        for command, kwargs in recorded
        if command and str(command[0]).lower() == "icacls"
    ]


def test_windows_auto_login_files_get_owner_only_acl(hub, monkeypatch):
    """On Windows the file/tmp/dir must be restricted with icacls, not chmod."""
    from hub import accounts

    client, ctx = hub
    h = auth(client)
    aid = _create_account(client, h, "ACL files")  # on Windows this already runs real icacls
    password = "s3cret-pass-value"
    recorded = []

    def fake_run(command, *args, **kwargs):
        recorded.append((list(command), kwargs))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(accounts.subprocess, "run", fake_run)
    monkeypatch.setattr(
        getpass, "getuser", lambda: (recorded.append((["getpass"], {})) or "tester")
    )
    monkeypatch.delenv("USERNAME", raising=False)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        saved = _save_auto_login(client, h, aid, password)
    assert saved.status_code == 200, saved.text

    calls = _icacls_calls(recorded)
    assert len(calls) == 3, calls  # account dir, tmp file, final file
    folder = ctx.DATA / "accounts" / aid
    targets = [Path(command[1]) for command, _ in calls]
    assert targets == [
        folder,
        folder / "auto-login.json.tmp",
        folder / "auto-login.json",
    ]
    for command, kwargs in calls:
        assert command[0] == "icacls"
        assert "/inheritance:r" in command
        assert "/grant:r" in command
        assert "tester:(F)" in command
        assert any(str(part).startswith("/grant:r") for part in command)
        # No shell, bounded time, captured (and discarded) output, never raises on failure.
        assert kwargs.get("shell", False) is False
        assert kwargs.get("capture_output") is True
        assert kwargs.get("check") is False
        assert kwargs.get("timeout") == 5
        joined = " ".join(str(part) for part in command)
        assert password not in joined
        assert "acl@example.com" not in joined
        assert "JBSWY3DPEHPK3PXP" not in joined
    # The directory grant also used the current user, and getpass was the fallback.
    assert any(command[0] == "getpass" for command, _ in recorded)
    assert _stored(ctx, aid)["password"] == password
    assert client.get(f"/api/accounts/{aid}/auto-login").json()["configured"] is True


def test_windows_directory_acl_runs_when_the_account_is_created(hub, monkeypatch):
    from hub import accounts

    client, _ = hub
    h = auth(client)
    recorded = []

    def fake_run(command, *args, **kwargs):
        recorded.append((list(command), kwargs))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(accounts.subprocess, "run", fake_run)
    monkeypatch.setattr(getpass, "getuser", lambda: "tester")
    monkeypatch.delenv("USERNAME", raising=False)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        aid = _create_account(client, h, "ACL dir")
    calls = _icacls_calls(recorded)
    assert len(calls) == 1, calls
    command, kwargs = calls[0]
    assert command[0] == "icacls"
    assert Path(command[1]) == client.app.state.hub.DATA / "accounts" / aid
    assert "/inheritance:r" in command
    assert "tester:(F)" in command
    assert kwargs.get("capture_output") is True and kwargs.get("check") is False


def test_username_env_wins_over_getpass(hub, monkeypatch):
    from hub import accounts

    client, _ = hub
    h = auth(client)
    aid = _create_account(client, h, "ACL env")
    recorded = []

    def fake_run(command, *args, **kwargs):
        recorded.append((list(command), kwargs))
        return subprocess.CompletedProcess(command, 0, "", "")

    def unexpected_getuser():
        raise AssertionError("getpass.getuser must not be called when USERNAME is set")

    monkeypatch.setattr(accounts.subprocess, "run", fake_run)
    monkeypatch.setattr(getpass, "getuser", unexpected_getuser)
    monkeypatch.setenv("USERNAME", "envuser")
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        assert _save_auto_login(client, h, aid).status_code == 200
    calls = _icacls_calls(recorded)
    assert calls and all("envuser:(F)" in command for command, _ in calls)


def test_acl_failure_never_breaks_saving_or_reading_credentials(hub, monkeypatch):
    """A missing icacls (OSError), non-zero exit or timeout must not stop the save."""
    from hub import accounts

    client, ctx = hub
    h = auth(client)
    aid = _create_account(client, h, "ACL failure")

    monkeypatch.setattr(getpass, "getuser", lambda: "tester")
    monkeypatch.delenv("USERNAME", raising=False)
    modes = iter(["raise", "nonzero", "timeout"])

    def failing_run(command, *args, **kwargs):
        mode = next(modes)
        if mode == "raise":
            raise FileNotFoundError("icacls is not available")
        if mode == "nonzero":
            return subprocess.CompletedProcess(
                command, 5, "ERROR: Access is denied.\r\n", "icacls failed\r\n"
            )
        raise subprocess.TimeoutExpired(command, 5)

    monkeypatch.setattr(accounts.subprocess, "run", failing_run)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        first = _save_auto_login(client, h, aid, "first-password")
        second = _save_auto_login(client, h, aid, "second-password")
        third = _save_auto_login(client, h, aid, "third-password")
    for response in (first, second, third):
        assert response.status_code == 200, response.text
        assert response.json()["configured"] is True
        assert "password" not in response.text
    assert _stored(ctx, aid)["password"] == "third-password"
    status = client.get(f"/api/accounts/{aid}/auto-login")
    assert status.status_code == 200 and status.json()["configured"] is True


def test_empty_username_skips_icacls_but_saves(hub, monkeypatch):
    from hub import accounts

    client, ctx = hub
    h = auth(client)
    aid = _create_account(client, h, "ACL no user")
    recorded = []

    def fake_run(command, *args, **kwargs):
        recorded.append((list(command), kwargs))
        return subprocess.CompletedProcess(command, 0, "", "")

    def no_user():
        raise KeyError("no username")

    monkeypatch.setattr(accounts.subprocess, "run", fake_run)
    monkeypatch.setattr(getpass, "getuser", no_user)
    monkeypatch.delenv("USERNAME", raising=False)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        saved = _save_auto_login(client, h, aid)
    assert saved.status_code == 200, saved.text
    assert _icacls_calls(recorded) == []
    assert _stored(ctx, aid)["email"] == "acl@example.com"


def test_non_windows_auto_login_uses_chmod_0600_and_0700(hub, monkeypatch):
    """POSIX path: chmod, never icacls; file 0600, directory 0700."""
    from hub import accounts

    client, _ = hub
    h = auth(client)
    aid = _create_account(client, h, "POSIX perms")
    chmod_calls = []
    run_calls = []

    def fake_chmod(path, mode):
        # os.name is patched, so Path(path) would flip flavour; compare path strings.
        chmod_calls.append((str(path), mode))

    def fake_run(command, *args, **kwargs):
        run_calls.append(list(command))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(accounts.os, "chmod", fake_chmod)
    monkeypatch.setattr(accounts.subprocess, "run", fake_run)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "posix")
        saved = _save_auto_login(client, h, aid)
    assert saved.status_code == 200, saved.text
    folder = client.app.state.hub.DATA / "accounts" / aid
    assert chmod_calls == [
        (str(folder), 0o700),
        (str(folder / "auto-login.json.tmp"), 0o600),
        (str(folder / "auto-login.json"), 0o600),
    ]
    assert run_calls == []


def test_restrict_file_permissions_helper_rejects_missing_username(tmp_path, monkeypatch):
    from hub import accounts

    target = tmp_path / "auto-login.json"
    target.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(getpass, "getuser", lambda: "")
    monkeypatch.delenv("USERNAME", raising=False)
    with monkeypatch.context() as scoped:
        scoped.setattr(os, "name", "nt")
        # No exception, no call when there is no user to grant access to.
        accounts._restrict_file_permissions(target)
        accounts._restrict_file_permissions(tmp_path, directory=True)


# --------------------------------------------------------------------------- login throttle


def _wrong(client, password="wrong-password"):
    return client.post("/api/auth/login", json={"password": password})


def _retry_seconds(response):
    match = re.search(r"retry after (\d+) seconds", response.json()["detail"])
    assert match, response.text
    return int(match.group(1))


def test_six_wrong_passwords_block_even_the_correct_one(hub):
    client, ctx = hub
    for _ in range(6):
        assert _wrong(client).status_code == 401
    blocked = client.post("/api/auth/login", json={"password": ADMIN_PASSWORD})
    assert blocked.status_code == 429, blocked.text
    assert blocked.json()["detail"].startswith("Too many attempts; retry after ")
    seconds = _retry_seconds(blocked)
    assert 1 <= seconds <= 600
    assert blocked.headers["retry-after"] == str(seconds)
    assert len(ctx.login_failures) == 1
    assert len(next(iter(ctx.login_failures.values()))) == 6


def test_retry_after_counts_down_with_the_oldest_failure(hub):
    client, ctx = hub
    now = time.time()
    ctx.login_failures["testclient"] = [now - 590] * 6
    blocked = _wrong(client)
    assert blocked.status_code == 429
    seconds = _retry_seconds(blocked)
    # 590 s elapsed of the 600 s window => about 10 s left.
    assert 8 <= seconds <= 11, seconds
    assert blocked.headers["retry-after"] == str(seconds)


def test_attempts_are_allowed_again_after_the_window(hub):
    client, ctx = hub
    for _ in range(6):
        assert _wrong(client).status_code == 401
    ip = next(iter(ctx.login_failures))
    assert _wrong(client).status_code == 429
    ctx.login_failures[ip] = [t - 601 for t in ctx.login_failures[ip]]
    allowed = client.post("/api/auth/login", json={"password": ADMIN_PASSWORD})
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["csrf"]
    assert ip not in ctx.login_failures


def test_successful_login_resets_the_failure_counter(hub):
    client, ctx = hub
    for _ in range(5):
        assert _wrong(client).status_code == 401
    assert ctx.login_failures
    ok = client.post("/api/auth/login", json={"password": ADMIN_PASSWORD})
    assert ok.status_code == 200
    assert ctx.login_failures == {}
    # A fresh series of five failures must not inherit the earlier five.
    for _ in range(5):
        assert _wrong(client).status_code == 401
    assert client.post("/api/auth/login", json={"password": ADMIN_PASSWORD}).status_code == 200


def test_non_ascii_password_is_401_then_429_never_500(hub):
    client, _ = hub
    for _ in range(6):
        res = _wrong(client, "رمز-غلط-فارسی-۱۲۳")
        assert res.status_code == 401, res.text
    blocked = _wrong(client, "رمز-غلط-دیگر")
    assert blocked.status_code == 429, blocked.text
    assert "retry after" in blocked.json()["detail"].lower()


def test_stale_entries_are_pruned_and_tracked_ips_are_capped(hub):
    from hub import security

    client, ctx = hub
    now = time.time()
    ctx.login_failures["stale-ip"] = [now - 601]
    ctx.login_failures["empty-ip"] = []
    for i in range(1200):
        ctx.login_failures[f"10.1.{i // 250}.{i % 250}"] = [now - 5]
    res = _wrong(client)
    assert res.status_code == 401, res.text
    assert "stale-ip" not in ctx.login_failures
    assert "empty-ip" not in ctx.login_failures
    assert len(ctx.login_failures) == security.LOGIN_MAX_TRACKED_IPS == 1000
    # The newest tracker (this request) survives; the oldest extra IPs were dropped.
    assert "testclient" in ctx.login_failures
    assert "10.1.0.0" not in ctx.login_failures


def test_missing_client_address_is_tracked_as_unknown(hub):
    from hub import security
    from hub.schemas import LoginBody

    _, ctx = hub
    ctx.login_failures.clear()
    assert security._client_ip(SimpleNamespace(client=None)) == "unknown"
    assert security._client_ip(SimpleNamespace(client=SimpleNamespace())) == "unknown"
    assert (
        security._client_ip(SimpleNamespace(client=SimpleNamespace(host="127.0.0.1")))
        == "127.0.0.1"
    )
    request = SimpleNamespace(client=None, session={})
    for _ in range(6):
        with pytest.raises(HTTPException) as excinfo:
            security.login(ctx, LoginBody(password="wrong"), request)
        assert excinfo.value.status_code == 401
    with pytest.raises(HTTPException) as excinfo:
        security.login(ctx, LoginBody(password=ADMIN_PASSWORD), request)
    assert excinfo.value.status_code == 429
    assert "retry after" in excinfo.value.detail.lower()
    assert (excinfo.value.headers or {}).get("Retry-After")
    assert list(ctx.login_failures) == ["unknown"]
    # After the window the right password succeeds and clears the tracker.
    ctx.login_failures["unknown"] = [t - 601 for t in ctx.login_failures["unknown"]]
    result = security.login(ctx, LoginBody(password=ADMIN_PASSWORD), request)
    assert result["ok"] is True and result["csrf"]
    assert request.session["admin"] is True
    assert "unknown" not in ctx.login_failures
