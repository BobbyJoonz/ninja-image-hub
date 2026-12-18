"""Long-running soak monitor for a live panel.

Polls health/session/queue every interval and writes one CSV row per cycle. Optionally
submits a small number of real jobs so auto-login/session behaviour is exercised without
burning quota. Never fabricates results: a cycle that cannot reach the panel is recorded as
unreachable.

    python scripts/soak.py --password "$ADMIN_PASSWORD" --hours 48
    python scripts/soak.py --password ... --cycles 2 --interval 1   # smoke the monitor
    python scripts/soak.py --password ... --hours 48 --submit --yes --jobs 3
    python scripts/soak.py --analyze data/soak/soak.csv --interval 300

The script is deliberately quota-safe: --submit requires --yes and --jobs, and no more than
that many jobs are ever submitted.

``--analyze`` reads an existing CSV without touching the panel. Host sleep/suspend produces
a wall-clock gap that must not be reported as continuous monitoring: analyze_rows reports
``window_hours``, each gap, ``effective_hours`` and ``cycle_coverage_percent`` so a 24h wall
window with a 5h sleep gap is honestly ~19h of coverage, not 24h. A live gap is recorded in
the next row's ``note`` as ``gap_s=<seconds>``.
"""

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _panel import Panel, PanelError, password_from  # noqa: E402

FIELDS = (
    "ts_utc",
    "reachable",
    "version",
    "accounts",
    "workers",
    "sessions_connected",
    "sessions_unverified",
    "sessions_out",
    "queued",
    "running",
    "unknown",
    "disk_free_mb",
    "disk_low",
    "login_issue",
    "effort_below_24h",
    "effort_mixed_24h",
    "note",
)


def build_row(health, accounts, queue, ts=None):
    """Pure row builder so the monitor's arithmetic is testable without a panel."""
    ts = ts or datetime.now(timezone.utc).isoformat()
    accounts = accounts or []
    sessions = [str(a.get("session") or "unknown") for a in accounts if not a.get("archived_at")]
    online_sessions = [
        str(a.get("session") or "unknown")
        for a in accounts
        if not a.get("archived_at") and a.get("runtime") in ("online", "running")
    ]
    connected = sum(1 for s in sessions if s == "connected")
    unverified = sum(1 for s in sessions if s == "unverified")
    out = sum(1 for s in sessions if s == "out")
    return {
        "ts_utc": ts,
        "reachable": True,
        "version": str((health or {}).get("version") or ""),
        "accounts": len(sessions),
        "workers": (health or {}).get("running_workers", 0),
        "sessions_connected": connected,
        "sessions_unverified": unverified,
        "sessions_out": out,
        "queued": (queue or {}).get("queued", 0),
        "running": (queue or {}).get("running", 0),
        "unknown": (health or {}).get("unresolved_unknown", 0),
        "disk_free_mb": (health or {}).get("disk_free_mb", ""),
        "disk_low": bool((health or {}).get("disk_low")),
        # A stopped worker is not a login failure; only an online worker that is not
        # connected to ChatGPT is worth alerting on during a soak.
        "login_issue": any(s != "connected" for s in online_sessions),
        "effort_below_24h": (health or {}).get("effort_below_requested_24h", 0),
        "effort_mixed_24h": (health or {}).get("effort_mixed_24h", 0),
        "note": "",
    }


def unreachable_row(error, ts=None):
    ts = ts or datetime.now(timezone.utc).isoformat()
    row = {field: "" for field in FIELDS}
    row.update({"ts_utc": ts, "reachable": False, "note": str(error)[:180]})
    return row


def summarize(rows):
    rows = list(rows or [])
    if not rows:
        return {"cycles": 0, "reachable": 0, "availability": 0.0, "login_issues": 0}
    reachable = sum(1 for row in rows if row.get("reachable") in (True, "True", "true", 1))
    issues = sum(1 for row in rows if str(row.get("login_issue")).lower() in ("true", "1"))
    return {
        "cycles": len(rows),
        "reachable": reachable,
        "availability_percent": round(100.0 * reachable / len(rows), 2),
        "login_issue_cycles": issues,
        "first_cycle": rows[0].get("ts_utc"),
        "last_cycle": rows[-1].get("ts_utc"),
        "max_unknown": max(int(row.get("unknown") or 0) for row in rows),
        "max_disk_low": any(str(row.get("disk_low")).lower() in ("true", "1") for row in rows),
        "max_effort_below": max(int(row.get("effort_below_24h") or 0) for row in rows),
    }


def _parse_ts(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def read_rows(path):
    path = Path(path)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def analyze_rows(rows, interval_seconds=300.0, gap_factor=2.5):
    """Coverage analysis of a soak CSV: wall window, host-sleep gaps, effective hours.

    A gap is a spacing longer than ``gap_factor * interval_seconds`` (min 60s). Rows are
    matched in timestamp order; rows without a parseable timestamp still count in the
    cycle/availability totals but are skipped for gap arithmetic.
    """
    rows = list(rows or [])
    result = summarize(rows)
    result["submitted_probes"] = sum(
        1 for row in rows if "submitted" in str(row.get("note") or "")
    )
    result["unreachable_cycles"] = len(rows) - result.get("reachable", 0)
    result["online_worker_cycles"] = sum(
        1 for row in rows if int(row.get("workers") or 0) > 0
    )
    result["probe_cycles"] = sum(
        1 for row in rows if "submitted" in str(row.get("note") or "")
    )
    parsed = []
    for row in rows:
        stamp = _parse_ts(row.get("ts_utc"))
        if stamp is not None:
            parsed.append((stamp, row))
    parsed.sort(key=lambda pair: pair[0])
    if not parsed:
        return result
    first, last = parsed[0][0], parsed[-1][0]
    window = max(0.0, (last - first).total_seconds())
    threshold = max(float(interval_seconds) * gap_factor, 60.0)
    gaps = []
    for (a, row_a), (b, row_b) in zip(parsed, parsed[1:]):
        delta = (b - a).total_seconds()
        if delta > threshold:
            gaps.append(
                {
                    "from": row_a.get("ts_utc"),
                    "to": row_b.get("ts_utc"),
                    "gap_seconds": round(delta, 1),
                    "gap_minutes": round(delta / 60.0, 1),
                }
            )
    gap_total = sum(gap["gap_seconds"] for gap in gaps)
    effective = max(0.0, window - gap_total)
    expected = int(window // interval_seconds) + 1 if interval_seconds > 0 else len(parsed)
    result.update(
        {
            "first_cycle": parsed[0][1].get("ts_utc"),
            "last_cycle": parsed[-1][1].get("ts_utc"),
            "window_seconds": round(window, 1),
            "window_hours": round(window / 3600.0, 2),
            "interval_seconds": interval_seconds,
            "expected_cycles": expected,
            "cycle_coverage_percent": round(100.0 * len(parsed) / expected, 2)
            if expected
            else None,
            "gaps": gaps,
            "gap_count": len(gaps),
            "gap_seconds": round(gap_total, 1),
            "gap_minutes": round(gap_total / 60.0, 1),
            "effective_seconds": round(effective, 1),
            "effective_hours": round(effective / 3600.0, 2),
            "effective_coverage_percent": round(100.0 * effective / window, 2)
            if window > 0
            else None,
            "max_gap_minutes": max((gap["gap_minutes"] for gap in gaps), default=0.0),
        }
    )
    return result


def _gap_note(row, gap_seconds):
    """Append a host-sleep gap marker to a row's note (keeps other notes)."""
    marker = f"gap_s={int(round(gap_seconds))}"
    note = str(row.get("note") or "")
    row["note"] = f"{note} | {marker}" if note else marker


def write_rows(path, rows, append=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if not append:
            writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in FIELDS})
        handle.flush()
        os.fsync(handle.fileno())
    return path


def _submit_probe(panel, accounts, prompt, n=1):
    """Submit one tiny real job to the first connected/started account. Quota-aware."""
    target = next(
        (
            account
            for account in accounts
            if not account.get("archived_at")
            and account.get("runtime") in ("online", "running")
            and account.get("session") == "connected"
        ),
        None,
    )
    if target is None:
        return None
    return panel.post_json(
        "/api/generate",
        {
            "account_id": target["id"],
            "prompt": prompt,
            "aspect_ratio": "1:1",
            "n": n,
            "idempotency_key": "soak-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", default="http://127.0.0.1:8081")
    parser.add_argument("--password", default=None)
    parser.add_argument("--hours", type=float, default=48, help="target duration (default 48)")
    parser.add_argument(
        "--cycles", type=int, default=0, help="stop after N cycles instead of --hours (testing)"
    )
    parser.add_argument("--interval", type=float, default=900, help="seconds between cycles")
    parser.add_argument("--out", default="logs/soak.csv", help="CSV output path")
    parser.add_argument("--summary", default="", help="optional JSON summary path")
    parser.add_argument("--submit", action="store_true", help="submit real probe jobs")
    parser.add_argument("--yes", action="store_true", help="confirm quota consumption")
    parser.add_argument(
        "--jobs", type=int, default=0, help="maximum number of probe jobs to submit in total"
    )
    parser.add_argument("--prompt", default="soak probe: a plain red square")
    parser.add_argument(
        "--analyze",
        metavar="CSV",
        default="",
        help="read an existing soak CSV and print window/gap/coverage analysis (no panel access)",
    )
    parser.add_argument(
        "--gap-factor",
        type=float,
        default=2.5,
        help="a spacing above interval*gap-factor (min 60s) counts as a host-sleep gap",
    )
    args = parser.parse_args(argv)

    if args.analyze:
        rows = read_rows(args.analyze)
        print(
            json.dumps(
                analyze_rows(
                    rows,
                    interval_seconds=args.interval,
                    gap_factor=args.gap_factor,
                ),
                indent=2,
            )
        )
        return 0

    if args.submit and (not args.yes or args.jobs <= 0):
        sys.exit("--submit requires --yes and a positive --jobs budget (real quota).")
    if args.cycles <= 0 and args.hours <= 0:
        sys.exit("Either --hours or --cycles must be positive.")

    password = password_from(args)
    out = Path(args.out)
    deadline = time.monotonic() + (args.cycles * args.interval if args.cycles else args.hours * 3600)
    rows = []
    submitted = 0
    errors = 0
    last_wall = time.time()
    # Resume a soak that was restarted (service reboot, crash) without duplicating the CSV
    # header. Every row is fsynced, so a partial line is not expected.
    first_cycle = not out.exists() or out.stat().st_size == 0
    with Panel(args.panel, password) as panel:
        panel.login()
        while True:
            ts = datetime.now(timezone.utc).isoformat()
            wall = time.time()
            gap_seconds = wall - last_wall if args.cycles or rows else 0.0
            gap_threshold = max(float(args.interval) * args.gap_factor, 60.0)
            try:
                health = panel.health()
                accounts = panel.get_json("/api/accounts")
                queue = panel.queue()
                row = build_row(health, accounts, queue, ts)
                errors = 0
                if args.submit and submitted < args.jobs:
                    try:
                        job = _submit_probe(panel, accounts, args.prompt)
                        if job:
                            submitted += 1
                            row["note"] = f"submitted {str(job.get('id'))[:8]}"
                    except PanelError as exc:
                        row["note"] = f"submit failed: {str(exc)[:120]}"
            except Exception as exc:  # noqa: BLE001 - a soak must survive transient errors
                errors += 1
                row = unreachable_row(exc, ts)
                if errors >= 3:
                    print(
                        f"[soak] WARNING: panel unreachable {errors} cycles: {str(exc)[:120]}",
                        file=sys.stderr,
                    )
            if gap_seconds > gap_threshold:
                # Host suspend/sleep: time.sleep() does not account for wall-clock jumps.
                # Record it so the CSV proves effective coverage instead of implying
                # uninterrupted monitoring.
                _gap_note(row, gap_seconds)
                print(
                    f"[soak] WARNING: host sleep gap {int(gap_seconds)}s before {ts} "
                    "(effective coverage is lower than wall time)",
                    file=sys.stderr,
                )
            last_wall = wall
            rows.append(row)
            write_rows(out, [row], append=not first_cycle)
            first_cycle = False
            print(
                f"[soak] {ts} reachable={row['reachable']} workers={row['workers']} "
                f"connected={row['sessions_connected']}/{row['accounts']} "
                f"queued={row['queued']} unknown={row['unknown']}",
                flush=True,
            )
            if args.cycles:
                if len(rows) >= args.cycles:
                    break
            elif time.monotonic() >= deadline:
                break
            time.sleep(max(0.0, args.interval))

    summary = summarize(rows)
    summary["submitted_jobs"] = submitted
    summary["csv"] = str(out)
    if args.summary:
        Path(args.summary).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
