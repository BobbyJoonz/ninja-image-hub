"""Passive SQLite endurance monitor. Never restarts a worker or generates images."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import time

import psutil

if __package__:
    from .fleet_report import summarize
else:
    from fleet_report import summarize


def observe(data, start, cost, pid):
    uri = (data / "hub.db").resolve(strict=True).as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=3) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        jobs = summarize(db.execute("""SELECT status,created_at,started_at,finished_at,n,
            (SELECT COUNT(*) FROM job_images WHERE job_id=jobs.id) FROM jobs WHERE created_at>=?""",
            (start,)), cost)
        jobs["recovered"] = db.execute(
            "SELECT count(*) FROM jobs WHERE created_at>=? AND resolution='recovered'", (start,)).fetchone()[0]
        jobs["errors"] = dict(db.execute("""SELECT CASE
            WHEN lower(error) LIKE '%timeout%' OR lower(error) LIKE '%timed out%' THEN 'timeout'
            WHEN lower(error) LIKE '%browser%' THEN 'browser'
            WHEN lower(error) LIKE '%connect%' OR lower(error) LIKE '%network%' THEN 'network'
            ELSE 'other' END, COUNT(*) FROM jobs WHERE created_at>=? AND error IS NOT NULL GROUP BY 1""",(start,)))
        busy = db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
    sample = dict(available_mb=psutil.virtual_memory().available//1048576,
                  swap_mb=psutil.swap_memory().used//1048576, busy=busy, pid=pid, rss_mb=None)
    try:
        proc = psutil.Process(pid)
        children = proc.children(recursive=True)
        rss = proc.memory_info().rss
        for child in children:
            try:
                rss += child.memory_info().rss
            except psutil.NoSuchProcess:
                pass
        sample.update(rss_mb=round(rss/1048576,1), children=len(children))
    except (ValueError,psutil.Error):
        pass
    return sample, jobs


def coverage(path, interval=30):
    observed = longest = 0.0
    valid = False
    start = previous = None
    with path.open(encoding="utf-8") as rows:
        for line in rows:
            sample = json.loads(line)
            current = datetime.fromisoformat(sample["time"])
            start = start or current
            healthy = sample.get("rss_mb") is not None
            if previous:
                delta = (current-previous).total_seconds()
                longest = max(longest, delta)
                if valid and healthy and 0 < delta <= 1.5*interval:
                    observed += delta
            previous, valid = current, healthy
    wall = (previous-start).total_seconds() if previous else 0
    return dict(effective_hours=round(observed/3600,4),largest_gap_s=round(longest,2),
                coverage=round(observed/wall,4) if wall > 0 else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pid",type=int)
    p.add_argument("--hours",type=int,choices=range(24,73),default=24)
    p.add_argument("--interval",type=int,default=30)
    p.add_argument("--period-cost",type=Decimal)
    args = p.parse_args()
    cost = args.period_cost
    if not 10 <= args.interval <= 300 or (cost is not None and (not cost.is_finite() or cost < 0)):
        p.error("invalid interval/cost")
    os.umask(0o077)
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    start = datetime.now(timezone.utc).isoformat()
    end = time.monotonic() + args.hours*3600
    stats = dict(start=start, hours=args.hours, samples=0, failed_reads=0, missing_process=0,
                 pid_changes=0, peak_rss_mb=0, max_swap_mb=0, idle_samples=0)
    prev = None
    while True:
        import subprocess
        final = time.monotonic() >= end
        stamp = datetime.now(timezone.utc).isoformat()
        try:
            pid = args.pid or int(subprocess.check_output(
                ["systemctl","show","ninja-image-hub","-p","MainPID","--value"],timeout=5))
            sample, jobs = observe(args.data, start, cost if final else None, pid)
            stats["samples"] += 1
            stats["jobs"] = jobs
            stats["pid_changes"] += int(prev is not None and pid != prev)
            prev = pid
            rss = sample["rss_mb"]
            if rss is None:
                stats["missing_process"] += 1
            elif not sample["busy"] and not sample["children"]:
                stats["idle_samples"] += 1
                stats["idle_delta_mb"] = round(rss-stats.setdefault("first_idle_mb",rss),1)
            stats["peak_rss_mb"] = max(stats["peak_rss_mb"],rss or 0)
            stats["max_swap_mb"] = max(stats["max_swap_mb"],sample["swap_mb"])
            stats["min_available_mb"] = min(stats.get("min_available_mb",sample["available_mb"]),sample["available_mb"])
            stats["latest"] = sample
        except (sqlite3.Error, OSError, ValueError, subprocess.SubprocessError) as exc:
            stats["failed_reads"] += 1
            sample = {"error":type(exc).__name__}
        with (args.out/"samples.jsonl").open("a") as out:
            print(json.dumps(dict(time=stamp,**sample)),file=out)
        if final:
            stats.update(coverage(args.out/"samples.jsonl",args.interval))
        tmp = args.out/"progress.tmp"
        tmp.write_text(json.dumps(dict(until=stamp,finished=final,**stats)),encoding="utf-8")
        tmp.replace(args.out/"progress.json")
        if final:
            break
        time.sleep(max(0,min(end-time.monotonic(),args.interval)))


if __name__ == "__main__":
    main()
