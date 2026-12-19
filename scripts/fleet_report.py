"""Read-only local SQLite fleet sampler. No panel login or provider requests."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import math
from pathlib import Path
import sqlite3
import time

import psutil


def timestamp(raw):
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, AttributeError, OverflowError):
        return None


def percentile(values, p):
    return round(sorted(values)[math.ceil(len(values) * p) - 1], 3) if values else None


def summarize(rows, cost=None):
    counts, waits, durations = {}, [], []
    complete = images = 0
    for status, created, started, finished, expected, actual in rows:
        counts[status] = counts.get(status, 0) + 1
        a, b, c = map(timestamp, (created, started, finished))
        if a and b and b >= a:
            waits.append((b - a).total_seconds())
        if status == "completed" and expected == actual and actual > 0:
            images += actual
            complete += 1
            if b and c and c >= b:
                durations.append((c - b).total_seconds())
    terminal = sum(n for k, n in counts.items() if k not in ("queued", "running", "canceled"))
    return dict(statuses=counts, complete=complete, recorded_images=images,
                success_fraction=round(complete / terminal, 4) if terminal else None,
                known_cost_per_recorded_image=str(cost / images) if cost is not None and images else None,
                wait_samples=len(waits), wait_p95_s=percentile(waits, .95),
                generation_samples=len(durations), generation_p95_s=percentile(durations, .95))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--lookback-hours", type=float, default=24)
    parser.add_argument("--minutes", type=int, default=0, help="sample host memory before reporting")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--period-cost", type=Decimal, help="known total spend for this exact cohort")
    args = parser.parse_args()
    if not (0 <= args.minutes <= 10080 and 1 <= args.interval <= 3600 and
            0 <= args.lookback_hours <= 8760):
        parser.error("Invalid sampling window")
    if args.period_cost is not None and (not args.period_cost.is_finite() or args.period_cost < 0):
        parser.error("Invalid cost")
    start = datetime.now(timezone.utc) - timedelta(hours=args.lookback_hours)
    uri = (args.data / "hub.db").resolve(strict=True).as_uri() + "?mode=ro"
    stop = time.monotonic() + args.minutes * 60
    low = high = None
    samples = 0
    while True:
        ram = psutil.virtual_memory().available // 1048576
        swap = psutil.swap_memory().used // 1048576
        low = min(ram, low) if samples else ram
        high = max(swap, high) if samples else swap
        samples += 1
        left = stop - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(args.interval, left))
    end = datetime.now(timezone.utc)
    with sqlite3.connect(uri, uri=True) as db:
        rows = db.execute("""SELECT status,created_at,started_at,finished_at,n,
            (SELECT COUNT(*) FROM job_images WHERE job_id=jobs.id)
            FROM jobs WHERE created_at>=? AND created_at<=?""",
            (start.isoformat(), end.isoformat()))
        result = summarize(rows, args.period_cost)
    print(json.dumps(dict(jobs_created_since=start.isoformat(), until=end.isoformat(),
                          memory_samples=samples, host_min_available_mb=low,
                          host_peak_swap_used_mb=high, **result)))


if __name__ == "__main__":
    main()
