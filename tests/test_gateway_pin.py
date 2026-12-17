"""The gateway installer must install the pinned, patch-tested upstream revision.

CI proved why (v0.20.0): ``prepare_gateway.py`` cloned upstream ``main`` (2.18.0), four
DOM-patch anchors drifted and the full suite failed 14 tests while the host was pinned to
2.16.11. The default is now the known-good tag + verified commit; a deliberate upgrade
uses ``--revision`` after the patch tests pass.
"""

import importlib.util
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "prepare_gateway_module", ROOT / "scripts" / "prepare_gateway.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pinned_revision_constants():
    module = _load()
    assert module.PINNED_TAG == "v2.16.11"
    assert module.PINNED_COMMIT == "40dca726992f3d2d91cef175620e4c4c52f3a63f"
    script = (ROOT / "scripts" / "prepare_gateway.py").read_text(encoding="utf-8")
    assert '"--branch"' in script
    assert "GATEWAY_REVISION" in script
    assert "--revision" in script
    assert "refusing to install an unverified gateway revision" in script


def test_tarball_defaults_to_pinned_commit(monkeypatch, tmp_path):
    module = _load()
    vendor = tmp_path / "vendor" / "gpt-web-gateway"
    monkeypatch.setattr(module, "VENDOR", vendor)
    seen = {}

    class FakeTar:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extractall(self, path, filter=None):
            root = Path(path) / "gpt-web-gateway-2.16.11"
            (root / "src").mkdir(parents=True, exist_ok=True)
            (root / "package-lock.json").write_text("{}", encoding="utf-8")

    def fake_urlretrieve(url, archive):
        seen["url"] = url
        Path(archive).write_bytes(b"tar")

    monkeypatch.setattr(urllib.request, "urlretrieve", fake_urlretrieve)
    monkeypatch.setattr(tarfile, "open", lambda path: FakeTar())
    revision = module.install_from_tarball()
    assert revision == module.PINNED_COMMIT
    assert module.PINNED_COMMIT in seen["url"]
    assert "refs/heads/main" not in seen["url"]
    assert (vendor / "src").is_dir()

    revision = module.install_from_tarball("v2.17.2")
    assert revision.startswith("tarball v2.17.2")
    assert seen["url"].endswith("/v2.17.2")


def _fake_env(module, monkeypatch, tmp_path, *, head):
    vendor = tmp_path / "vendor" / "gpt-web-gateway"
    calls = []
    monkeypatch.setattr(module, "VENDOR", vendor)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "already_installed", lambda v: False)
    monkeypatch.setattr(module.shutil, "which", lambda name: "stub")

    def fake_run(cmd, cwd=None):
        calls.append(cmd)
        if cmd[:2] == ["git", "clone"]:
            vendor.mkdir(parents=True, exist_ok=True)
            (vendor / "src").mkdir(exist_ok=True)
            (vendor / "package-lock.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(module, "run", fake_run)

    def fake_output(cmd, **kw):
        if cmd[0] == "node":
            return "v22.0.0"
        if "rev-parse" in cmd:
            return head
        raise AssertionError(f"unexpected command: {cmd}")

    monkeypatch.setattr(module.subprocess, "check_output", fake_output)
    monkeypatch.setattr(module, "system_chrome", lambda: "/usr/bin/google-chrome")
    return vendor, calls


def test_default_install_clones_pinned_tag_and_verifies_commit(monkeypatch, tmp_path):
    module = _load()
    vendor, calls = _fake_env(module, monkeypatch, tmp_path, head=module.PINNED_COMMIT)
    module.main(["--yes", "--skip-browsers"])
    clone = [c for c in calls if c[:2] == ["git", "clone"]]
    assert clone and "--branch" in clone[0] and module.PINNED_TAG in clone[0]
    # The exact commit is verified after checkout (and printed/recorded), not in argv.
    pin = tmp_path / "vendor" / "PINNED_COMMIT.txt"
    assert pin.read_text(encoding="utf-8").strip() == module.PINNED_COMMIT
    assert any(c[1:] == ["ci"] for c in calls), calls


def test_revision_override_installs_requested_ref(monkeypatch, tmp_path):
    module = _load()
    vendor, calls = _fake_env(module, monkeypatch, tmp_path, head="b" * 40)
    module.main(["--yes", "--skip-browsers", "--revision", "v2.17.2"])
    clone = [c for c in calls if c[:2] == ["git", "clone"]]
    assert clone and "v2.17.2" in clone[0]
    pin = tmp_path / "vendor" / "PINNED_COMMIT.txt"
    assert pin.read_text(encoding="utf-8").strip() == "b" * 40


def test_commit_mismatch_aborts_install(monkeypatch, tmp_path):
    module = _load()
    vendor, calls = _fake_env(module, monkeypatch, tmp_path, head="0" * 40)
    try:
        module.main(["--yes", "--skip-browsers"])
    except SystemExit as exc:
        message = str(exc)
    else:
        raise AssertionError("mismatched upstream commit was accepted")
    assert "expected 40dca726" in message
    assert not (tmp_path / "vendor" / "PINNED_COMMIT.txt").exists()
    assert ["npm", "ci"] not in calls
    assert not vendor.exists()
