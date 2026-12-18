"""System-drive free-space warning in doctor (C: on Windows): the 2026-12-17 outage
started with a full C:, while the Hub's own data volume looked fine."""
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("doctor_sysdrive", ROOT / "scripts" / "doctor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.RESULTS.clear()
    return module


def test_system_drive_warning_thresholds():
    doc = _load()
    assert doc.system_drive_warning(8192) is None
    assert doc.system_drive_warning(4096) is None  # exactly the threshold is fine
    warn = doc.system_drive_warning(4095)
    assert "4095 MB free" in warn and "< 4096 MB" in warn
    # 2700 MB (the live C: level on 2026-12-18) warns; custom threshold + bad input
    # never raises.
    assert "2700 MB free" in (doc.system_drive_warning(2700) or "")
    assert doc.system_drive_warning(600, warn_mb=512) is None
    assert doc.system_drive_warning("bad") is None
    assert doc.system_drive_warning(None) is None


def test_check_system_drive_records_warn_and_ok(monkeypatch):
    doc = _load()
    monkeypatch.setattr(doc.shutil, "disk_usage", lambda _p: SimpleNamespace(free=2700 * 1024 * 1024))
    doc.check_system_drive()
    assert len(doc.RESULTS) == 1
    entry = doc.RESULTS[0]
    assert entry["level"] == "warn" and entry["name"] == "system drive"
    assert "2700 MB free" in entry["detail"] and "free the system drive" in entry["fix"]

    doc.RESULTS.clear()
    monkeypatch.setattr(doc.shutil, "disk_usage", lambda _p: SimpleNamespace(free=50 * 1024**3))
    doc.check_system_drive()
    entry = doc.RESULTS[0]
    assert entry["level"] == "ok" and "MB free" in entry["detail"]


def test_check_system_drive_handles_unreadable_drive(monkeypatch):
    doc = _load()

    def boom(_path):
        raise OSError("drive not ready")

    monkeypatch.setattr(doc.shutil, "disk_usage", boom)
    doc.check_system_drive()
    entry = doc.RESULTS[0]
    assert entry["level"] == "warn" and "cannot read free space" in entry["detail"]


def test_system_drive_check_is_registered_in_main(monkeypatch, capsys):
    doc = _load()
    seen = []
    monkeypatch.setattr(doc, "load_env", lambda: True)
    for name in (
        "check_python", "check_node", "check_secrets", "check_mime", "check_data_dir",
        "check_database", "check_memory", "check_gateway", "check_worker_patches",
        "check_linux_host", "check_ports",
    ):
        monkeypatch.setattr(doc, name, lambda *a, **k: None)
    monkeypatch.setattr(doc, "check_system_drive", lambda: seen.append("called"))
    monkeypatch.setattr(doc.sys, "argv", ["doctor.py"])
    assert doc.main() == 0
    assert seen == ["called"]
