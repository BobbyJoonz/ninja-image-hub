"""Host-sleep prevention helper (keep_awake.py): pure scheduling tests + host hints.

Live context: the 24h soak on 2026-12-18 lost 310 minutes to an idle Windows host sleep
(``data/soak/soak.csv`` gap 00:21Z->05:31Z). A busy soak process is not a user-input
activity, so Windows still sleeps on its AC idle timeout. ``scripts/keep_awake.py`` holds
ES_SYSTEM_REQUIRED|ES_CONTINUOUS for a bounded number of hours and clears it on exit;
``--dry-run`` and non-Windows hosts never sleep.
"""
import importlib.util
import io
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("keep_awake_mod", ROOT / "scripts" / "keep_awake.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_flags_are_continuous_system_required():
    ka = _load()
    assert ka.ES_CONTINUOUS == 0x80000000
    assert ka.ES_SYSTEM_REQUIRED == 0x00000001
    assert ka.KEEP_AWAKE_FLAGS == 0x80000001
    # AWAYMODE is deliberately not requested (it is for media/recording, not for a soak).
    assert ka.ES_AWAYMODE_REQUIRED == 0x00000040
    assert not (ka.KEEP_AWAKE_FLAGS & ka.ES_AWAYMODE_REQUIRED)


def test_run_holds_then_clears_request_and_logs_heartbeats(tmp_path):
    ka = _load()
    clock = {"t": 0.0}
    calls = []

    def set_state(flags):
        calls.append(flags)
        return 1

    def fake_sleep(seconds):
        clock["t"] += seconds

    log = tmp_path / "keep_awake.log"
    out = io.StringIO()
    rc = ka.run(
        2,
        set_state=set_state,
        sleep=fake_sleep,
        now=lambda: clock["t"],
        log_path=str(log),
        tick=1800.0,
        out=out,
    )
    assert rc == 0
    # Request held at start, cleared with ES_CONTINUOUS on exit; never slept past the deadline.
    assert calls[0] == ka.KEEP_AWAKE_FLAGS
    assert calls[-1] == ka.ES_CONTINUOUS
    assert len(calls) == 2
    assert clock["t"] == 7200.0
    text = log.read_text(encoding="utf-8")
    assert "start hours=2" in text and "stop (request cleared)" in text
    assert "remaining_min=" in text
    assert "released" in out.getvalue()


def test_run_clears_request_when_interrupted():
    ka = _load()
    calls = []

    def set_state(flags):
        calls.append(flags)
        return 1

    def boom(_seconds):
        raise KeyboardInterrupt

    try:
        ka.run(1, set_state=set_state, sleep=boom, now=lambda: 0.0, out=io.StringIO())
    except KeyboardInterrupt:
        pass
    else:  # pragma: no cover - KeyboardInterrupt must propagate for main() to handle
        raise AssertionError("KeyboardInterrupt was swallowed")
    assert calls[0] == ka.KEEP_AWAKE_FLAGS
    assert calls[-1] == ka.ES_CONTINUOUS


def test_non_windows_prints_hint_and_never_sleeps():
    ka = _load()
    called = []
    out = io.StringIO()
    original = ka.IS_WINDOWS
    try:
        ka.IS_WINDOWS = False
        rc = ka.run(5, out=out, sleep=lambda s: called.append(s))
    finally:
        ka.IS_WINDOWS = original
    assert rc == 0 and called == []
    assert "systemd-inhibit" in out.getvalue() and "caffeinate" in out.getvalue()


def test_dry_run_prints_plan_without_sleeping(capsys):
    ka = _load()
    calls = []
    rc = ka.main(["--hours", "3", "--dry-run"], sleep=lambda s: calls.append(s))
    assert rc == 0 and calls == []
    captured = capsys.readouterr().out
    assert "dry-run" in captured and "0x80000001" in captured and "hours=3" in captured


def test_main_rejects_non_positive_hours():
    ka = _load()
    try:
        ka.main(["--hours", "0", "--dry-run"])
    except SystemExit as exc:
        assert exc.code == 2
    else:  # pragma: no cover
        raise AssertionError("expected argparse error")
