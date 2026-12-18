"""Hold a Windows host awake for long soaks (no administrator rights needed).

Windows idle sleep is driven by user input, not by a busy Python/Node process: a 24-hour
soak on a laptop can silently sleep and leave a gap in ``data/soak/soak.csv`` (live
2026-12-18: the host slept for 310 minutes during the 24h soak). This helper keeps
``ES_SYSTEM_REQUIRED | ES_CONTINUOUS`` set via ``SetThreadExecutionState`` for ``--hours``
and clears the request on exit (normally or via Ctrl+C). It does not touch the panel,
workers, database or any system power setting.

    python scripts/keep_awake.py --hours 10 --log D:\\tmp\\keep_awake.log
    python scripts/keep_awake.py --dry-run          # print the plan and exit

On non-Windows hosts this command prints the POSIX alternative and exits 0 without
sleeping: use ``systemd-inhibit --what=sleep:idle ...`` on Linux or ``caffeinate -i`` on
macOS around the soak. ``soak.py --analyze`` still reports real host-sleep gaps; this
tool only reduces the chance of a gap on a Windows laptop.
"""

import argparse
import ctypes
import sys
import time
from datetime import datetime, timezone

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_AWAYMODE_REQUIRED = 0x00000040
KEEP_AWAKE_FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED
IS_WINDOWS = __import__("os").name == "nt"


def _windows_set_state(flags):
    """SetThreadExecutionState wrapper; raises OSError if the API refuses."""
    kernel32 = ctypes.windll.kernel32
    kernel32.SetThreadExecutionState.restype = ctypes.c_uint
    result = kernel32.SetThreadExecutionState(ctypes.c_uint(flags))
    if not result:
        raise OSError("SetThreadExecutionState failed")
    return int(result)


def run(hours, *, set_state=None, sleep=time.sleep, now=time.monotonic,
        log_path=None, tick=60.0, out=sys.stdout):
    """Hold the host awake for ``hours``; returns 0 on success.

    ``set_state``/``sleep``/``now`` are injectable for tests. On non-Windows hosts with no
    injected ``set_state`` this prints the POSIX hint and returns 0 immediately.
    """
    if hours <= 0:
        raise ValueError("hours must be > 0")
    if set_state is None:
        if not IS_WINDOWS:
            print(
                "keep_awake: only supported on Windows; on Linux use "
                "`systemd-inhibit --what=sleep:idle -- python scripts/soak.py ...` or on "
                "macOS `caffeinate -i python scripts/soak.py ...`.",
                file=out,
            )
            return 0
        set_state = _windows_set_state
    deadline = now() + hours * 3600.0
    log = None
    if log_path:
        try:
            log = open(log_path, "a", encoding="utf-8")
        except OSError:
            log = None
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(
        f"keep_awake: holding ES_SYSTEM_REQUIRED|ES_CONTINUOUS for {hours:g}h "
        f"(started {started})",
        file=out,
    )
    if log is not None:
        log.write(f"{started} start hours={hours:g} flags=0x{KEEP_AWAKE_FLAGS:x}\n")
        log.flush()
    set_state(KEEP_AWAKE_FLAGS)
    try:
        while True:
            remaining = deadline - now()
            if remaining <= 0:
                break
            sleep(min(tick, remaining))
            if log is not None:
                stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
                log.write(f"{stamp} awake remaining_min={max(0.0, (deadline - now()) / 60):.1f}\n")
                log.flush()
    finally:
        try:
            set_state(ES_CONTINUOUS)
        except Exception:  # noqa: BLE001 - clearing is best-effort on shutdown
            pass
        if log is not None:
            try:
                stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
                log.write(f"{stamp} stop (request cleared)\n")
                log.close()
            except OSError:
                pass
    print("keep_awake: released (ES_CONTINUOUS only)", file=out)
    return 0


def main(argv=None, **kwargs):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=12.0,
                        help="how long to hold the sleep request (default 12)")
    parser.add_argument("--tick", type=float, default=60.0,
                        help="heartbeat/log interval in seconds (default 60)")
    parser.add_argument("--log", default="", help="append heartbeat lines to this file")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the request flags and exit without sleeping")
    args = parser.parse_args(argv)
    if args.hours <= 0:
        parser.error("--hours must be > 0")
    if args.tick <= 0:
        parser.error("--tick must be > 0")
    if args.dry_run:
        print(
            f"keep_awake dry-run: windows={IS_WINDOWS} flags=0x{KEEP_AWAKE_FLAGS:x} "
            f"hours={args.hours:g} tick={args.tick:g}s log={args.log or '(none)'}"
        )
        return 0
    try:
        return run(
            args.hours,
            log_path=args.log or None,
            tick=args.tick,
            **kwargs,
        )
    except KeyboardInterrupt:
        print("keep_awake: interrupted; request cleared", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
