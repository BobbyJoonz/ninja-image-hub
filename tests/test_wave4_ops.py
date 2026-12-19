"""Wave 4 operator hardening: encrypted-store warnings / credential exclusion in backups,
owner-only archive permissions, and watch identity-blocked alerts.
"""

import importlib.util
import json
import os
import sqlite3
import stat
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_script(name):
    location = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_wave4", location)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_backup(monkeypatch):
    """Load scripts/backup.py without letting its dotenv import touch the real .env."""
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: None)
    return _load_script("backup")


def _make_data(tmp_path):
    """Data dir with DB, gallery original, credentials, session and a fake .env."""
    data = tmp_path / "data"
    (data / "gallery").mkdir(parents=True)
    original = data / "gallery" / "00000000-0000-0000-0000-000000000001-1.png"
    original.write_bytes(b"png-original")
    account = data / "accounts" / "abc"
    (account / "gateway" / "auth").mkdir(parents=True)
    (account / "auto-login.json").write_bytes(b'{"email":"operator@example.test"}')
    (account / "gateway" / "auth" / "session.json").write_bytes(b'{"cookies":[]}')
    connection = sqlite3.connect(str(data / "hub.db"))
    connection.execute("CREATE TABLE t (id TEXT)")
    connection.execute("INSERT INTO t VALUES ('x')")
    connection.commit()
    connection.close()

    root = tmp_path / "root"
    root.mkdir()
    (root / ".env").write_bytes(b"ADMIN_PASSWORD=dummy\nAPP_SECRET=dummy\n")
    return data, root


def _args(dest, **overrides):
    values = {
        "dest": str(dest),
        "force": False,
        "include_derived": False,
        "exclude_credentials": False,
    }
    values.update(overrides)
    return Namespace(**values)


def _setup_backup(tmp_path, monkeypatch):
    backup = _load_backup(monkeypatch)
    data, root = _make_data(tmp_path)
    monkeypatch.setattr(backup, "ROOT", root)
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("DATABASE_URL", "")
    return backup, data, root


def _archive_files(destination):
    """Every file in the archive except the manifest itself, as POSIX relative paths."""
    return {
        p.relative_to(destination).as_posix()
        for p in destination.rglob("*")
        if p.is_file() and p.name != "backup.json"
    }


# ------------------------------------------------------------------ backup security
def test_backup_default_includes_credentials_and_warns(tmp_path, monkeypatch, capsys):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    destination = tmp_path / "backup-default"
    assert backup.create(_args(destination)) == 0
    captured = capsys.readouterr()

    metadata = json.loads((destination / "backup.json").read_text(encoding="utf-8"))
    listed = {item["path"] for item in metadata["files"]}
    assert "hub.db" in listed
    assert ".env" in listed
    assert "data/gallery/00000000-0000-0000-0000-000000000001-1.png" in listed
    assert "data/accounts/abc/auto-login.json" in listed
    assert "data/accounts/abc/gateway/auth/session.json" in listed
    assert metadata["includes_credentials"] is True
    assert metadata["excluded_credentials"] is False
    assert "encrypted" in metadata["note"].lower() or "private" in metadata["note"].lower()
    # Manifest lists exactly the files present in the archive (no phantoms, no omissions).
    assert listed == _archive_files(destination)
    # Default create warns clearly on stderr that the archive has plaintext secrets.
    assert "contains secrets" in captured.err
    assert "not encrypted" in captured.err
    assert "owner-only" in captured.err


def test_backup_exclude_credentials_skips_credentials_and_keeps_data(
    tmp_path, monkeypatch, capsys
):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    destination = tmp_path / "backup-clean"
    assert backup.create(_args(destination, exclude_credentials=True)) == 0
    captured = capsys.readouterr()

    metadata = json.loads((destination / "backup.json").read_text(encoding="utf-8"))
    listed = {item["path"] for item in metadata["files"]}
    assert "hub.db" in listed
    assert "data/gallery/00000000-0000-0000-0000-000000000001-1.png" in listed
    assert not any(p.endswith("auto-login.json") for p in listed)
    assert not any("/gateway/auth/" in p for p in listed)
    assert metadata["includes_credentials"] is False
    assert metadata["excluded_credentials"] is True
    # Nothing credential-shaped is on disk either, and the manifest still matches the archive.
    assert not (destination / "data" / "accounts" / "abc" / "auto-login.json").exists()
    assert not (destination / "data" / "accounts" / "abc" / "gateway" / "auth").exists()
    assert listed == _archive_files(destination)
    assert "credentials/session excluded" in captured.out
    # The credentials/session warning must not fire for an archive without them; .env is
    # still copied when present, so its own warning is reported instead.
    assert "passwords/TOTP/session cookies" not in captured.err
    assert "not encrypted" in captured.err

    # verify accepts the credential-free archive and restore works from whatever it has.
    assert backup.verify(Namespace(path=str(destination))) == 0
    target = tmp_path / "restored-clean"
    restore_args = Namespace(
        path=str(destination), target=str(target), force=False, dry_run=False
    )
    assert backup.restore(restore_args) == 0
    assert (target / "hub.db").is_file()
    assert (target / "gallery" / "00000000-0000-0000-0000-000000000001-1.png").is_file()
    assert not (target / "accounts" / "abc" / "auto-login.json").exists()


def test_backup_exclude_credentials_without_env_has_no_secret_warning(
    tmp_path, monkeypatch, capsys
):
    backup, _, root = _setup_backup(tmp_path, monkeypatch)
    (root / ".env").unlink()
    destination = tmp_path / "backup-no-env"
    assert backup.create(_args(destination, exclude_credentials=True)) == 0
    captured = capsys.readouterr()
    assert "contains secrets" not in captured.err
    assert "not encrypted" not in captured.err
    metadata = json.loads((destination / "backup.json").read_text(encoding="utf-8"))
    assert metadata["includes_credentials"] is False
    assert ".env" not in {item["path"] for item in metadata["files"]}


def test_backup_force_exclude_credentials_warns_about_stale_files(
    tmp_path, monkeypatch, capsys
):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    destination = tmp_path / "backup-reused"
    assert backup.create(_args(destination)) == 0
    capsys.readouterr()
    assert backup.create(_args(destination, force=True, exclude_credentials=True)) == 0
    captured = capsys.readouterr()
    assert "credential/session file(s) from an earlier backup remain" in captured.err
    metadata = json.loads((destination / "backup.json").read_text(encoding="utf-8"))
    listed = {item["path"] for item in metadata["files"]}
    assert not any(p.endswith("auto-login.json") for p in listed)
    assert not any("/gateway/auth/" in p for p in listed)
    assert metadata["excluded_credentials"] is True
    assert metadata["includes_credentials"] is False


def test_backup_create_calls_permission_hardening(tmp_path, monkeypatch):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(
        backup, "restrict_archive_permissions", lambda root: calls.append(Path(root))
    )
    destination = tmp_path / "backup-perms"
    assert backup.create(_args(destination)) == 0
    assert calls == [destination]


def test_backup_restrict_permissions_helper_is_best_effort(tmp_path, monkeypatch):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    # A missing tree or a failing chmod/icacls must never raise: permissions are hardening,
    # and a backup that was written correctly must not be reported as failed.
    backup.restrict_archive_permissions(tmp_path / "missing")

    def _deny(*args, **kwargs):
        raise OSError("permission denied")

    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "file.txt").write_text("x", encoding="utf-8")
    if os.name == "nt":
        monkeypatch.setattr(backup, "_owner_only_windows_acl", _deny)
    else:
        monkeypatch.setattr(backup.os, "chmod", _deny)
    backup.restrict_archive_permissions(tree)


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes are not meaningful on Windows")
def test_backup_archive_files_are_owner_only_on_posix(tmp_path, monkeypatch):
    backup, _, _ = _setup_backup(tmp_path, monkeypatch)
    destination = tmp_path / "backup-posix"
    assert backup.create(_args(destination)) == 0
    for path in destination.rglob("*"):
        mode = stat.S_IMODE(path.stat().st_mode)
        if path.is_dir():
            assert mode == 0o700, f"{path} dir mode {oct(mode)}"
        else:
            assert mode == 0o600, f"{path} file mode {oct(mode)}"


# ------------------------------------------------------------------ watch alerts
def _watch():
    return _load_script("watch")


def test_watch_identity_blocked_alert_present_and_absent():
    watch = _watch()
    clean = {
        "accounts": 2,
        "queued": 0,
        "running_workers": 2,
        "disk_free_mb": 9000,
        "disk_low": False,
        "unresolved_unknown": 0,
        "accounts_identity_blocked": 0,
    }
    assert watch.evaluate(clean) == []
    # A missing counter (older panel) is treated as 0, never as an alert.
    without_counter = {k: v for k, v in clean.items() if k != "accounts_identity_blocked"}
    assert watch.evaluate(without_counter) == []

    blocked = dict(clean, accounts_identity_blocked=2)
    alerts = watch.evaluate(blocked)
    assert [a["key"] for a in alerts] == ["identity_blocked"]
    assert alerts[0]["text"] == (
        "2 account(s) are blocked by identity verification; queued jobs wait until resolved."
    )


def test_watch_identity_blocked_combines_with_existing_alerts_and_unreachable():
    watch = _watch()
    blocked = {
        "accounts": 2,
        "queued": 3,
        "running_workers": 0,
        "disk_free_mb": 9000,
        "disk_low": False,
        "unresolved_unknown": 1,
        "accounts_identity_blocked": 1,
    }
    alerts = watch.evaluate(blocked)
    assert [a["key"] for a in alerts] == [
        "unresolved_unknown",
        "identity_blocked",
        "workers_down",
    ]
    # Unreachable stays terminal: only the unreachable alert is produced.
    assert [a["key"] for a in watch.evaluate(None)] == ["unreachable"]


def test_watch_provider_cooldown_alert_only_when_all_paid_accounts_cooling():
    watch = _watch()
    clean = {
        "accounts": 2,
        "accounts_paid": 2,
        "accounts_cooldown": 0,
        "queued": 0,
        "running_workers": 2,
        "disk_free_mb": 9000,
        "disk_low": False,
        "unresolved_unknown": 0,
        "accounts_identity_blocked": 0,
    }
    assert watch.evaluate(clean) == []
    # Missing counters (older panel) never alert.
    older = {k: v for k, v in clean.items() if k not in ("accounts_paid", "accounts_cooldown")}
    assert watch.evaluate(older) == []
    # One of two cooling: a partial cooldown is not an "all accounts" alert.
    partial = dict(clean, accounts_cooldown=1)
    assert watch.evaluate(partial) == []
    # All paid accounts cooling -> provider_cooldown; no auto-retry tension.
    all_cooling = dict(clean, accounts_cooldown=2)
    alerts = watch.evaluate(all_cooling)
    assert [a["key"] for a in alerts] == ["provider_cooldown"]
    assert alerts[0]["text"] == (
        "All 2 paid account(s) are in provider cooldown; dispatch waits until "
        "cooldown expiry (no automatic retry)."
    )
    # No paid accounts: nothing claims a provider cooldown (no_paid uses its own path).
    assert watch.evaluate(dict(clean, accounts_paid=0, accounts_cooldown=0)) == []
    # Combines with other alerts (e.g. unresolved unknown) rather than replacing them.
    combined = dict(clean, accounts_cooldown=2, unresolved_unknown=1)
    assert [a["key"] for a in watch.evaluate(combined)] == [
        "unresolved_unknown",
        "provider_cooldown",
    ]

def test_watch_system_drive_alert_only_when_opted_in_and_below_threshold():
    watch = _watch()
    clean = {
        "accounts": 2,
        "accounts_paid": 2,
        "accounts_cooldown": 0,
        "queued": 0,
        "running_workers": 2,
        "disk_free_mb": 9000,
        "disk_low": False,
        "unresolved_unknown": 0,
        "accounts_identity_blocked": 0,
    }
    # Default: system-drive check is off; a low C: must not alert unless opted in.
    assert watch.evaluate(clean, system_drive_free_mb=2500) == []
    assert watch.evaluate(clean, system_drive_free_mb=2500, options={"system_drive_min_mb": 0}) == []
    # Opted in and below threshold -> system_drive_low (with the local drive label).
    alerts = watch.evaluate(
        clean, system_drive_free_mb=2500,
        options={"system_drive_min_mb": 4096}, system_drive_label="C:\\",
    )
    assert [a["key"] for a in alerts] == ["system_drive_low"]
    assert "C:\\ has only 2500 MB free" in alerts[0]["text"]
    assert "< 4096 MB" in alerts[0]["text"]
    assert "data volume" in alerts[0]["text"]
    # At/above threshold or unknown free space -> no alert.
    assert watch.evaluate(clean, system_drive_free_mb=4096, options={"system_drive_min_mb": 4096}) == []
    assert watch.evaluate(clean, system_drive_free_mb=None, options={"system_drive_min_mb": 4096}) == []
    assert watch.evaluate(clean, system_drive_free_mb="bad", options={"system_drive_min_mb": 4096}) == []
    # Unreachable stays terminal even with a low system drive.
    assert [a["key"] for a in watch.evaluate(
        None, system_drive_free_mb=100, options={"system_drive_min_mb": 4096}
    )] == ["unreachable"]


def test_watch_system_drive_helper_returns_mb_or_none(monkeypatch, tmp_path):
    watch = _watch()
    from types import SimpleNamespace

    monkeypatch.setattr(watch.shutil, "disk_usage", lambda _p: SimpleNamespace(free=5 * 1024**3))
    assert watch.system_drive_free_mb() == 5120
    monkeypatch.setattr(watch.shutil, "disk_usage", lambda _p: (_ for _ in ()).throw(OSError("no drive")))
    assert watch.system_drive_free_mb() is None
    assert ":" in watch.system_drive_label() or watch.system_drive_label() == "/"
