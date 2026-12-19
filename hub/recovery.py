"""Read-only retrieval of one original turn. Never generates or switches accounts."""
import hashlib
import json
import os
import re
import sys
import time
import uuid

import httpx
from sqlalchemy import select, update

from . import admission, media

UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
SHA = re.compile("[a-f0-9]{64}")


def bind(ctx, conn, jid, account):
    table = ctx.receipt_tasks
    conn.execute(table.delete().where(table.c.job_id == jid))
    conn.execute(table.insert().values(job_id=jid, worker_id=account["id"],
                 owner=admission.fingerprint(account), state="watch", attempts=0,
                 due=int(time.time()), born=int(time.time())))


def location(ctx, aid, jid):
    if not all(UUID.fullmatch(x or "") for x in (aid, jid)):
        raise ValueError("invalid identifiers")
    base = ctx.DATA / "accounts"
    root = base / aid / "gateway" / "runtime-recovery" / jid
    if root.resolve() != base.resolve() / aid / "gateway" / "runtime-recovery" / jid:
        raise ValueError("invalid spool")
    return root


def read_receipt(root, row):
    file = root / "receipt.json"
    if file.is_symlink() or not file.is_file() or file.stat().st_size > 2048:
        return None
    data = json.loads(file.read_bytes())
    if (not isinstance(data, dict) or data.get("job") != row["id"]
            or not UUID.fullmatch(str(data.get("conversation", "")))
            or not SHA.fullmatch(str(data.get("prompt", "")))
            or row.get("conversation_id") not in (None, "", data["conversation"])
            or data.get("expected") != row["n"] or not 1 <= row["n"] <= 4
            or not isinstance(data.get("files"), list)):
        return None
    hashes = data["files"]
    if any(not SHA.fullmatch(str(v)) for v in hashes) or len(set(hashes)) != len(hashes):
        return None
    return data


def restore(ctx, root, row, data):
    """Atomically join verified originals to a still-unresolved job, no overwrite."""
    jid = row["id"]
    if row["text_overlay"] or len(data["files"]) != row["n"]:
        return False
    files = []
    gallery = ctx.DATA / "gallery"
    # Private spool and gallery live on the same volume. No full-size base64 copies.
    for i, digest in enumerate(data["files"]):
        src = root / f"{i}.bin"
        if src.is_symlink() or not src.is_file() or not 0 < src.stat().st_size <= media.MAX_IMAGE_BYTES:
            return False
        with src.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                return False
        ext, meta = media.validate_image(src)
        meta.update(image_bytes=src.stat().st_size, image_sha256=digest)
        files.append((src, f"{jid}-{i + 1}.{ext}", meta))
    created = []
    try:
        with ctx.engine.begin() as conn:
            jobs = ctx.jobs
            changed = conn.execute(update(jobs).where(
                jobs.c.id == jid, jobs.c.account_id == row["account_id"],
                jobs.c.status == "unknown", jobs.c.resolved_at.is_(None),
                jobs.c.image_file.is_(None),
                ~select(ctx.job_images.c.id).where(ctx.job_images.c.job_id == jid).exists(),
            ).values(status="completed", finished_at=ctx.now(), error=None,
                     conversation_id=data["conversation"], image_file=files[0][1],
                     resolution="recovered", resolved_at=ctx.now(), quality_verdict="skipped",
                     resolution_note="Original turn recovered. Review separately.",
                     **files[0][2])).rowcount
            if changed != 1:
                return False
            for i, (src, filename, meta) in enumerate(files):
                dst = gallery / filename
                if dst.exists():
                    if dst.is_symlink() or not os.path.samefile(src, dst):
                        raise ValueError("existing original")
                else:
                    os.link(src, dst)
                    created.append(dst)
                conn.execute(ctx.job_images.insert().values(
                    id=str(uuid.uuid4()), job_id=jid, position=i, image_file=filename,
                    stored_at=ctx.now(), **meta))
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    ctx.queue_wakeup.set()
    return True


def cleanup(root):
    if not root.is_dir():
        return
    for name in ("receipt.json", "0.bin", "1.bin", "2.bin", "3.bin"):
        for suffix in ("", ".tmp"):
            (root / (name + suffix)).unlink(missing_ok=True)
    root.rmdir()


def _try_read(ctx, task, row, account, now):
    aid = task["worker_id"]
    jid = task["job_id"]
    root = location(ctx, aid, jid)
    age = now - task["born"]
    if not row or row["resolved_at"] or row["status"] not in ("unknown", "running"):
        cleanup(root)
        return "done", 0
    if row["status"] == "running" or jid in ctx.active_jobs:
        return "watch", 10
    if age > 86400:
        cleanup(root)
        return "expired", 0
    if not account or admission.fingerprint(account) != task["owner"] or account.get("archived_at"):
        return "owner_check", 600
    data = read_receipt(root, row)
    if not data:
        return "missing_receipt", 30 if age < 1800 else 600
    if row["text_overlay"]:
        return "overlay_review", 600
    if data["files"]:
        if restore(ctx, root, row, data):
            cleanup(root)
            return "recovered", 0
        return "file_review", 600
    if row["n"] != 1 or task["attempts"] >= 3 or age > 3600:
        return "await_original", 120
    if (not account.get("dispatch_enabled") or admission.cooldown(account.get("cooldown_until"))
            or account.get("identity_state") not in ("verified", "confirmed")
            or not account.get("identity_email") or admission.plan_gate(ctx, account)
            or ctx.setting("dispatch_paused") or getattr(ctx, "resource_paused", False)
            or not admission.budget(ctx)["slots"] or getattr(ctx, "disk_low", False)):
        return "blocked", 60
    if ctx.active_per_account.get(aid) or aid in ctx.suppressed_workers:
        return "busy", 25
    if ctx.process_state(account) != "running":
        with ctx.proc_guard:
            alive = {a for a, p in ctx.processes.items() if p.poll() is None}
        if admission.room(ctx, alive) and not ctx.active_jobs:
            ctx.wake_worker_async(account)
        return "waiting_browser", 20
    if not ctx.health_cache.get(aid):
        return "waiting_browser", 15
    with ctx.engine.begin() as conn:
        t = ctx.receipt_tasks
        if not conn.execute(update(t).where(t.c.job_id == jid, t.c.attempts == task["attempts"])
                            .values(attempts=t.c.attempts + 1, due=now+120)).rowcount:
            return "busy", 30
    with ctx.queue_guard:
        if ctx.active_per_account.get(aid) or aid in ctx.suppressed_workers:
            return "busy", 25
        ctx.recovering_aid = aid
        ctx.touch_account(aid)
    try:
        with httpx.Client(timeout=70, trust_env=False, follow_redirects=False) as client:
            reply = client.post(ctx.upstream(account) + "/v1/hub/read-turn",
                        headers={"Authorization":"Bearer " + account["api_secret"]}, json={"job":jid})
    finally:
        with ctx.queue_guard:
            ctx.recovering_aid = None
    data = read_receipt(root, row)
    if data and data["files"] and restore(ctx, root, row, data):
        cleanup(root)
        return "recovered", 0
    reason = reply.json().get("reason") if reply.status_code == 200 else None
    if reason not in ("turn_not_unique", "turn_changed", "not_ready", "prompt_mismatch"):
        reason = "read_unconfirmed"
    return reason, (45, 120, 300)[task["attempts"]]


def sweep(ctx):
    t = ctx.receipt_tasks
    now = int(time.time())
    with ctx.engine.connect() as conn:
        tasks = conn.execute(select(t).where(t.c.due > 0, t.c.due <= now)
                             .order_by(t.c.due, t.c.job_id).limit(12)).mappings().all()
    for task in tasks:
        try:
            with ctx.engine.connect() as conn:
                row = conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == task["job_id"])).mappings().first()
            state, delay = _try_read(ctx, task, row, ctx.query_account(task["worker_id"]), now)
        except Exception as exc:
            state, delay = "recovery_error", 120
            print("[recovery]", task["job_id"][:8], type(exc).__name__, file=sys.stderr)
        with ctx.engine.begin() as conn:
            scope = (t.c.job_id == task["job_id"]) & (t.c.born == task["born"])
            if state == "done":
                conn.execute(t.delete().where(scope))
            else:
                conn.execute(update(t).where(scope).values(state=state, due=int(time.time())+delay if delay else 0))


def tick(ctx):
    future = getattr(ctx, "recovery_future", None)
    if future and not future.done():
        return
    if time.monotonic() < getattr(ctx, "next_recovery", 0):
        return
    ctx.next_recovery = time.monotonic()+4
    if future and future.exception():
        print("[recovery] worker error", type(future.exception()).__name__, file=sys.stderr)
    ctx.recovery_future = ctx.status_pool.submit(sweep, ctx)
