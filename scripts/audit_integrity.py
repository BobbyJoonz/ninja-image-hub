"""Read-only integrity audit of the Hub database and on-disk artifacts.

Checks the invariants that matter for an operator after automatic Free-account removals
and long use:

- account ports are unique and inside the worker range; no duplicate account names;
- every job with a terminal image has its file on disk and a ``job_images`` row;
- every ``job_images`` row points at an existing job and an existing gallery file;
- no gallery files are missing (FAIL) or unreferenced (WARN — e.g. manual cleanup);
- dangling ``jobs.account_id`` references are a WARN: automatic Free-account removal
  deliberately keeps historical jobs/gallery with a removed account ("Deleted account");
- unresolved ``unknown`` jobs and old ``running`` rows are WARNs for operator action;
- ``overlay_originals/<job>`` dirs and uploads for missing jobs are WARNs.

Never mutates anything (SQLite is opened read-only). Exit 0 unless a FAIL is found (or
``--strict`` also treats warnings as failure). ``--json`` prints the summary.
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERMINAL = ("completed", "partial", "failed")


def _parse_ts(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _age_seconds(value, now):
    parsed = _parse_ts(value)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds())


def _connect_readonly(db_path):
    if not db_path.is_file():
        raise FileNotFoundError(str(db_path))
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _resolve_db_path(data_dir, db_path=None):
    if db_path:
        return Path(db_path)
    url = os.getenv("DATABASE_URL", "")
    prefix = "sqlite:///"
    if url.startswith(prefix):
        candidate = url[len(prefix) :]
        if candidate:
            return Path(candidate)
    return Path(data_dir) / "hub.db"


def audit_data_dir(data_dir, now=None, db_path=None):
    """Run every check; returns ``{ok, passed, warnings, failures, checks, counts}``."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    checks = []

    def add(level, name, detail):
        checks.append({"level": level, "name": name, "detail": str(detail)[:300]})

    db_path = _resolve_db_path(data_dir, db_path)
    try:
        conn = _connect_readonly(db_path)
    except (OSError, sqlite3.Error) as exc:
        add("FAIL", "database", f"cannot open {db_path.name} read-only: {exc}")
        return _summarize(checks, {})

    try:
        accounts = [dict(r) for r in conn.execute("select * from accounts")]
        jobs = [dict(r) for r in conn.execute("select * from jobs")]
        images = [dict(r) for r in conn.execute("select * from job_images")]
    except sqlite3.Error as exc:
        conn.close()
        add("FAIL", "database", f"schema query failed: {exc}")
        return _summarize(checks, {})
    finally:
        pass
    conn.close()

    account_ids = {a["id"] for a in accounts}
    job_ids = {j["id"] for j in jobs}
    gallery_dir = data_dir / "gallery"
    gallery_files = (
        {p.name for p in gallery_dir.iterdir() if p.is_file()}
        if gallery_dir.is_dir()
        else set()
    )

    # ---- accounts -------------------------------------------------------------
    ports = {}
    for acc in accounts:
        ports.setdefault(acc.get("port"), []).append(acc.get("name") or acc.get("id"))
    dup_ports = {p: names for p, names in ports.items() if len(names) > 1}
    add(
        "FAIL" if dup_ports else "PASS",
        "account_ports_unique",
        f"duplicate ports: {dup_ports}" if dup_ports else "all worker ports unique",
    )
    port_base = int(os.getenv("GATEWAY_PORT_BASE", "41000") or 41000)
    bad_ports = [
        (a.get("name") or a.get("id"), a.get("port"))
        for a in accounts
        if not isinstance(a.get("port"), int)
        or not port_base <= a["port"] <= port_base + 999
    ]
    add(
        "FAIL" if bad_ports else "PASS",
        "account_port_range",
        f"outside {port_base}-{port_base + 999}: {bad_ports[:5]}"
        if bad_ports
        else f"every port in {port_base}-{port_base + 999}",
    )
    names = {}
    for acc in accounts:
        key = str(acc.get("name") or "").strip().lower()
        names.setdefault(key, []).append(acc.get("id"))
    dup_names = {k: v for k, v in names.items() if k and len(v) > 1}
    add(
        "FAIL" if dup_names else "PASS",
        "account_names_unique",
        f"duplicate names: {list(dup_names)[:5]}" if dup_names else "all account names unique",
    )

    # ---- jobs -----------------------------------------------------------------
    dangling_account = sorted({j["account_id"] for j in jobs if j.get("account_id") not in account_ids})
    dangling_job_count = sum(1 for j in jobs if j.get("account_id") not in account_ids)
    # Expected after automatic Free-account removal: history stays with a removed account.
    add(
        "WARN" if dangling_job_count else "PASS",
        "jobs_removed_account",
        f"{dangling_job_count} historical job(s) belong to removed accounts "
        f"({len(dangling_account)} account id(s)); displayed as Deleted account"
        if dangling_job_count
        else "every job references an existing account",
    )

    referenced_images = {img.get("image_file") for img in images if img.get("image_file")}
    legacy_job_images = {j.get("image_file") for j in jobs if j.get("image_file")}
    referenced_images |= legacy_job_images

    missing_for_jobs = [
        j["id"]
        for j in jobs
        if j.get("status") in TERMINAL
        and j.get("image_file")
        and j["image_file"] not in gallery_files
    ]
    missing_job_images = [
        img.get("image_file")
        for img in images
        if img.get("image_file") and img["image_file"] not in gallery_files
    ]
    missing_files = sorted(set(missing_for_jobs) | set(missing_job_images))
    add(
        "FAIL" if missing_files else "PASS",
        "gallery_files_present",
        f"{len(missing_files)} referenced image file(s) missing from gallery/ (e.g. {missing_files[:3]})"
        if missing_files
        else "every referenced image file exists in gallery/",
    )

    orphan_images = sorted(
        img.get("image_file")
        for img in images
        if img.get("job_id") not in job_ids
    )
    add(
        "FAIL" if orphan_images else "PASS",
        "job_images_parent",
        f"{len(orphan_images)} job_images row(s) reference a missing job (e.g. {orphan_images[:3]})"
        if orphan_images
        else "every job_images row has a parent job",
    )

    orphan_gallery = sorted(f for f in gallery_files if f not in referenced_images)
    add(
        "WARN" if orphan_gallery else "PASS",
        "gallery_orphans",
        f"{len(orphan_gallery)} unreferenced file(s) in gallery/ (e.g. {orphan_gallery[:3]})"
        if orphan_gallery
        else "no unreferenced gallery files",
    )

    unknown_unresolved = [
        j for j in jobs if j.get("status") == "unknown" and not j.get("resolved_at")
    ]
    oldest_unknown = min(
        (j.get("created_at") for j in unknown_unresolved if j.get("created_at")),
        default=None,
    )
    oldest_age = _age_seconds(oldest_unknown, now)
    add(
        "WARN" if unknown_unresolved else "PASS",
        "unknown_unresolved",
        f"{len(unknown_unresolved)} unresolved unknown job(s)"
        + (
            f"; oldest {int(oldest_age // 86400)} day(s) old — resolve with resolve_unknown.py --yes"
            if oldest_age is not None
            else ""
        )
        if unknown_unresolved
        else "no unresolved unknown jobs",
    )

    old_running = [
        j
        for j in jobs
        if j.get("status") == "running"
        and (_age_seconds(j.get("started_at") or j.get("created_at"), now) or 0) > 1800
    ]
    add(
        "WARN" if old_running else "PASS",
        "stale_running",
        f"{len(old_running)} running job(s) older than 30 min (the reaper converts abandoned "
        "rows to unknown after 120s when not in active_jobs)"
        if old_running
        else "no stale running jobs",
    )

    queued = [j for j in jobs if j.get("status") == "queued"]
    add(
        "WARN" if queued else "PASS",
        "queued_jobs",
        f"{len(queued)} queued job(s)"
        if queued
        else "no queued jobs",
    )

    # ---- overlay originals / uploads -----------------------------------------
    overlay_root = data_dir / "overlay_originals"
    overlay_orphans = []
    if overlay_root.is_dir():
        for entry in overlay_root.iterdir():
            if entry.is_dir() and entry.name not in job_ids:
                overlay_orphans.append(entry.name)
    add(
        "WARN" if overlay_orphans else "PASS",
        "overlay_originals",
        f"{len(overlay_orphans)} overlay_original dir(s) without a job"
        if overlay_orphans
        else "overlay originals reference existing jobs",
    )

    uploads_root = data_dir / "uploads"
    upload_refs = {j.get("reference_upload_id") for j in jobs if j.get("reference_upload_id")}
    upload_orphans = []
    if uploads_root.is_dir():
        for entry in uploads_root.iterdir():
            if entry.is_dir() and entry.name not in upload_refs:
                upload_orphans.append(entry.name)
    add(
        "WARN" if upload_orphans else "PASS",
        "uploads_orphans",
        f"{len(upload_orphans)} upload workspace(s) not referenced by a job"
        if upload_orphans
        else "upload workspaces are referenced or clean",
    )

    counts = {
        "accounts": len(accounts),
        "jobs": len(jobs),
        "job_images": len(images),
        "gallery_files": len(gallery_files),
        "jobs_of_removed_accounts": dangling_job_count,
        "unknown_unresolved": len(unknown_unresolved),
        "queued": len(queued),
        "orphan_gallery_files": len(orphan_gallery),
        "missing_gallery_files": len(missing_files),
    }
    return _summarize(checks, counts)


def _summarize(checks, counts):
    passed = sum(1 for c in checks if c["level"] == "PASS")
    warnings = sum(1 for c in checks if c["level"] == "WARN")
    failures = sum(1 for c in checks if c["level"] == "FAIL")
    return {
        "ok": failures == 0,
        "passed": passed,
        "warnings": warnings,
        "failures": failures,
        "checks": checks,
        "counts": counts,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        default=os.getenv("DATA_DIR", str(ROOT / "data")),
        help="Hub data directory (default: DATA_DIR or ./data)",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite database path (default: DATABASE_URL or <data-dir>/hub.db)",
    )
    parser.add_argument("--json", action="store_true", help="print the JSON summary")
    parser.add_argument(
        "--strict", action="store_true", help="exit 1 on warnings too (default: only FAIL)"
    )
    args = parser.parse_args(argv)
    result = audit_data_dir(args.data_dir, db_path=args.db)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for item in result["checks"]:
            print(f"[{item['level']}] {item['name']}: {item['detail']}")
        print(
            f"{result['passed']} passed, {result['warnings']} warnings, "
            f"{result['failures']} failures"
        )
    if not result["ok"]:
        return 1
    if args.strict and result["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
