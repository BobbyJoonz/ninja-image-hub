import hashlib
import json
import re
import threading
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from .accounts import IDENTITY_BLOCKED_STATES
from .schemas import GenerateBody, RegenerateBody, ResolveBody
from . import plans, admission, quality_gate


IDENTITY_BLOCKED_STATES = ("mismatch", "workspace_changed")


def _queue_unavailable():
    return "unknown", "Queue reason unavailable."


def _cooldown_active(value):
    """True when ``cooldown_until`` is a timestamp in the future (malformed = not active)."""
    if not value:
        return False
    try:
        until = datetime.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        return False
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until > datetime.now(timezone.utc)


def queue_reason(ctx, row):
    """Why a queued job is still waiting, computed from the same gates dispatch uses.

    Order mirrors the dispatcher and the operator's mental model: global switches first,
    then account gates (paused / identity blocked / worker stopped) before a cooldown,
    then worker readiness and finally capacity. ``ctx`` may be minimal in tests, so every
    external lookup is guarded and an unanswerable state falls back to ``unknown``.
    """
    try:
        if row.get("status") != "queued":
            return None, None
        aid = row.get("account_id")

        setting = getattr(ctx, "setting", None)
        if not callable(setting):
            return _queue_unavailable()
        try:
            dispatch_paused = setting("dispatch_paused")
        except Exception:
            return _queue_unavailable()
        if dispatch_paused:
            return (
                "dispatch_paused",
                "Dispatch is paused in Settings; queued jobs wait until it is resumed.",
            )
        if getattr(ctx, "disk_low", False):
            return (
                "disk_low",
                "Disk space is low; new dispatch is paused until space is freed.",
            )
        query = getattr(ctx, "query_account", None)
        if not callable(query):
            return _queue_unavailable()
        try:
            acc = query(aid)
        except Exception:
            return _queue_unavailable()
        if not acc or acc.get("archived_at"):
            return (
                "account_archived",
                "Account is missing or archived; restore it before jobs can dispatch.",
            )
        if plans.account_plan_stale(acc):
            return (
                "plan_stale",
                "Account plan check is older than 24h; waiting for a fresh signed-in "
                "plan check before anything can dispatch.",
            )
        reason = admission.plan_gate(ctx, acc, row)
        if reason == "plan_free":
            return reason, "Free plan requires verified identity and a current image grant."
        if reason == "free_budget":
            return reason, "Daily Free image allowance reached. Waiting for renewed access."
        if reason == "free_single_only":
            return reason, "Free grants support one image without quality retries."
        if reason:
            return reason, "Waiting for a fresh signed-in account plan check."
        if not acc.get("dispatch_enabled", 1):
            return (
                "account_paused",
                "Account queue dispatch is paused; resume it to dispatch queued jobs.",
            )
        identity_state = acc.get("identity_state")
        if identity_state in IDENTITY_BLOCKED_STATES:
            if identity_state == "workspace_changed":
                text = (
                    "Identity blocked: the signed-in workspace changed; "
                    "confirm the right account in Details."
                )
            else:
                text = (
                    "Identity blocked: the signed-in e-mail does not match the expected "
                    "account; confirm the right account in Details."
                )
            return "identity_blocked", text
        if admission.cooldown(acc.get("cooldown_until")) == "invalid_cooldown":
            return "invalid_cooldown", "Invalid cooldown timestamp. Verify account before dispatch."
        if row.get("id") in getattr(ctx, "pre_send_until", {}):
            return "pre_send_backoff", "Local gateway unavailable before submission. Waiting to retry."
        state = getattr(ctx, "hub_budget", {})
        if state.get("gallery_full"):
            return "gallery_full", "Gallery budget reached. Review stored originals."
        if state.get("reason"):
            return state["reason"], "Waiting for safe memory headroom."
        process_state = getattr(ctx, "process_state", None)
        if not callable(process_state):
            return _queue_unavailable()
        try:
            worker_state = process_state(acc)
        except Exception:
            return _queue_unavailable()
        if worker_state != "running":
            return (
                "worker_stopped",
                "Worker is not running (stopped); start it to dispatch queued jobs.",
            )
        cooldown = acc.get("cooldown_until")
        if _cooldown_active(cooldown):
            return "cooldown", f"Account cooldown active until {cooldown}."
        health = getattr(ctx, "health_cache", None)
        if not isinstance(health, dict):
            return _queue_unavailable()
        if not health.get(aid):
            return (
                "worker_starting",
                "Worker is starting; waiting for the first health check to succeed.",
            )
        return (
            "waiting_capacity",
            "Waiting for a free dispatch slot or account capacity.",
        )
    except Exception:
        return _queue_unavailable()


def queue_image(ctx, body: GenerateBody):
    if body.independent_images and body.n>4:
        raise HTTPException(422,"A single image turn supports at most four images.")
    if body.independent_images and body.n > 1 and body.quality_rounds > 0:
        # The independent multi-image path is one single turn that returns before the
        # Quality Loop runs, so accepting quality_rounds here would silently skip review.
        raise HTTPException(
            422,
            "Quality Loop is not supported with independent multi-image turns; "
            "set quality_rounds=0 or disable independent_images.",
        )
    if body.aspect_ratio not in {"1:1", "16:9", "9:16", "4:3", "3:4"}:
        raise HTTPException(422, "Unsupported aspect ratio.")
    if body.quality_preference not in {"draft", "balanced", "best"}:
        raise HTTPException(422, "Unsupported quality preference.")
    if body.idempotency_key and (
        not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", body.idempotency_key)
    ):
        raise HTTPException(422, "Invalid idempotency key (8..128 safe characters).")
    # Settled jobs release their input files. A matching replay only needs the
    # durable receipt. Keep the disk read outside the queue lock as before.
    upload = ctx.load_upload(body.upload_id) if body.upload_id else None
    with ctx.account_mutation_locks.setdefault(body.account_id, threading.RLock()):
        with ctx.queue_guard:
            acc = ctx.query_account(body.account_id)
            if not acc:
                raise HTTPException(404, "Account not found.")
            with ctx.engine.begin() as conn:
                if body.idempotency_key:
                    existing = (
                        conn.execute(
                            select(ctx.jobs).where(
                                ctx.jobs.c.account_id == acc["id"],
                                ctx.jobs.c.idempotency_key == body.idempotency_key,
                            )
                        )
                        .mappings()
                        .first()
                    )
                    if existing:
                        if (existing["n"] or 1) != body.n and body.n > ctx.setting("max_batch_images"):
                            raise HTTPException(422, "Maximum images per request exceeded.")
                        if any(
                            (
                                existing["prompt"] != body.prompt,
                                existing["priority"] != body.priority,
                                existing["aspect_ratio"] != body.aspect_ratio,
                                existing["quality_preference"]
                                != body.quality_preference,
                                (existing["n"] or 1) != body.n,
                                (existing["reference_upload_id"] or None)
                                != (body.upload_id or None),
                                (existing["quality_rounds"] or 0)
                                != body.quality_rounds,
                                bool(existing["independent_images"]) != body.independent_images,
                                bool(existing["text_overlay"] or 0)
                                != bool(body.text_overlay),
                            )
                        ):
                            raise HTTPException(
                                409,
                                "Idempotency key reused with different image request.",
                            )
                        return {
                            "id": existing["id"],
                            "status": existing["status"],
                            "n": existing["n"],
                            "deduplicated": True,
                        }
                    ledger = ctx.retired_requests
                    digest = hashlib.sha256(body.idempotency_key.encode()).hexdigest()
                    if conn.execute(select(ledger.c.key_hash).where(
                            ledger.c.account_id == acc["id"], ledger.c.key_hash == digest)).first():
                        raise HTTPException(409, "Receipt retired. This request cannot be replayed.")
                if acc["archived_at"]:
                    raise HTTPException(409, "Account archived; restore before generating.")
                if body.n > ctx.setting("max_batch_images"):
                    raise HTTPException(
                        422,
                        f"Maximum images per request in this installation: {ctx.setting('max_batch_images')}.",
                    )
                if body.upload_id and not upload:
                    raise HTTPException(
                        422,
                        "Reference upload not found or expired. Upload the images again.",
                    )
                if (plans.account_plan_status(acc) == "free" and admission.free_limit(ctx, acc)
                        and (body.n != 1 or body.quality_rounds)):
                    raise HTTPException(422, "Free grants support one image without quality retries.")
                pending = conn.execute(
                    select(func.count())
                    .select_from(ctx.jobs)
                    .where(ctx.jobs.c.status == "queued")
                ).scalar_one()
                if pending >= ctx.setting("max_pending_jobs"):
                    raise HTTPException(
                        429,
                        "Queue full; wait for existing jobs. Retry later without changing the idempotency key.",
                    )
                jid = str(uuid.uuid4())
                from datetime import datetime as dt, timedelta as delta
                created = ctx.now()
                # Virtual arrival, never a delay. A lower class catches up in one minute.
                dispatch_at = (dt.fromisoformat(created) + delta(seconds=60 * (body.priority - 2))).isoformat()
                try:
                    conn.execute(
                        ctx.jobs.insert().values(
                            id=jid,
                            account_id=acc["id"],
                            prompt=body.prompt,
                            aspect_ratio=body.aspect_ratio,
                            quality_preference=body.quality_preference,
                            n=body.n,
                            idempotency_key=body.idempotency_key,
                            reference_upload_id=body.upload_id,
                            quality_rounds=body.quality_rounds,
                            independent_images=int(body.independent_images),
                            text_overlay=int(bool(body.text_overlay)),
                            reference_count=int((upload or {}).get("count") or 0)
                            or None,
                            status="queued",
                            created_at=created,
                            priority=body.priority,
                            dispatch_at=dispatch_at,
                        )
                    )
                except IntegrityError:
                    raise HTTPException(
                        409,
                        "Concurrent idempotency conflict. Request the job with the original key.",
                    )
            ctx.queue_wakeup.set()
    return {"id": jid, "status": "queued", "n": body.n, "deduplicated": False}


def generate(ctx, body: GenerateBody):
    return ctx.queue_image(body)


def agent_generate(ctx, body: GenerateBody):
    return ctx.queue_image(body)


def serialize_job(
    ctx,
    row,
    agent=False,
    image_rows=None,
):
    if image_rows is None:
        with ctx.engine.connect() as conn:
            image_rows = (
                conn.execute(
                    select(ctx.job_images)
                    .where(ctx.job_images.c.job_id == row["id"])
                    .order_by(ctx.job_images.c.position)
                )
                .mappings()
                .all()
            )
    prefix = "/v1" if agent else "/api"
    outputs = [
        {
            "position": r["position"],
            "preview_url": (
                f"/api/previews/{row['id']}/{r['position']}" if not agent else None
            ),
            "url": f"{prefix}/images/{row['id']}/{r['position']}",
            **{
                k: r[k]
                for k in (
                    "image_width",
                    "image_height",
                    "image_format",
                    "image_bytes",
                    "image_sha256",
                )
            },
        }
        for r in image_rows
    ]
    if not outputs and row.get("image_file"):
        outputs = [
            {
                "position": 0,
                "url": f"{prefix}/images/{row['id']}/0",
                **{
                    k: row.get(k)
                    for k in (
                        "image_width",
                        "image_height",
                        "image_format",
                        "image_bytes",
                        "image_sha256",
                    )
                },
            }
        ]
    for image in outputs:
        image["image_id"] = f"{row['id']}:{image['position']}"
    complete = row.get("status") == "completed" and len(outputs) == (row.get("n") or 1)
    reviewed = row.get("quality_verdict")
    passed = False
    if complete and reviewed == "pass" and row.get("quality_meta"):
        try:
            meta = json.loads(row["quality_meta"])
            review = meta.get("review")
            passed = bool(review and not meta.get("error") and not quality_gate.needs_refinement(
                review, int(meta.get("threshold") or 8)))
        except (ValueError, TypeError, AttributeError):
            pass
    queue_reason_key, queue_reason_text = queue_reason(ctx, row)
    return {
        k: row.get(k)
        for k in [
            "id",
            "account_id",
            "prompt",
            "aspect_ratio",
            "quality_preference",
            "status",
            "error",
            "created_at",
            "priority",
            "dispatch_at",
            "started_at",
            "finished_at",
            "n",
            "image_width",
            "image_height",
            "image_format",
            "image_bytes",
            "image_sha256",
            "resolution",
            "resolved_at",
            "resolution_note",
            "thinking_requested",
            "thinking_applied",
            "thinking_verified",
            "thinking_fallback",
            "thinking_mixed",
            "conversation_id",
            "quality_score",
            "quality_verdict",
            "quality_rounds",
            "text_overlay",
            "quality_meta",
            "reference_upload_id",
            "reference_count",
        ]
    } | {
        "output_complete": complete,
        "review_status": reviewed or (("pending" if row.get("status") in {"queued", "running"} else "unverified")
                                       if row.get("quality_rounds") else "not_requested"),
        "review_passed": passed,
        "needs_reconciliation": row.get("status") == "unknown" and not row.get("resolved_at"),
        "queue_reason": queue_reason_key,
        "queue_reason_text": queue_reason_text,
        "queue_message": queue_reason_text,
        "images": outputs,
        "image_count": len(outputs),
        "image_url": outputs[0]["url"] if outputs else None,
    }


def unresolved_unknown(ctx):
    """Jobs whose upstream outcome is unknown and that nobody has reconciled yet."""
    with ctx.engine.connect() as conn:
        return conn.execute(
            select(func.count())
            .select_from(ctx.jobs)
            .where(
                ctx.jobs.c.status == "unknown",
                ctx.jobs.c.resolved_at.is_(None),
            )
        ).scalar_one()


def resolve_job(ctx, job_id: str, body: ResolveBody):
    """Record the operator's verdict on an unknown job. Never retries upstream."""
    with ctx.engine.begin() as conn:
        row = (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "Job not found.")
        if row["status"] != "unknown":
            raise HTTPException(
                409,
                f"Only unknown jobs need reconciliation (this job is {row['status']}).",
            )
        if row["resolved_at"]:
            raise HTTPException(409, "This job is already resolved.")
        # One-shot reconciliation: the conditional update makes concurrent resolves race
        # safely. A second writer waits for the first commit, re-evaluates the WHERE and
        # gets rowcount 0 instead of overwriting the operator's verdict.
        changed = conn.execute(
            update(ctx.jobs)
            .where(
                ctx.jobs.c.id == job_id,
                ctx.jobs.c.status == "unknown",
                ctx.jobs.c.resolved_at.is_(None),
            )
            .values(
                resolution=body.resolution,
                resolved_at=ctx.now(),
                resolution_note=(body.note or None),
            )
        ).rowcount
        if changed != 1:
            current = conn.execute(
                select(ctx.jobs.c.status, ctx.jobs.c.resolved_at).where(
                    ctx.jobs.c.id == job_id
                )
            ).first()
            if not current:
                raise HTTPException(404, "Job not found.")
            if current[1]:
                raise HTTPException(409, "This job is already resolved.")
            raise HTTPException(
                409,
                f"Job status changed concurrently (this job is {current[0]}).",
            )
    ctx.record_audit(
        "job.resolve", {"job_id": job_id, "resolution": body.resolution}
    )
    # A reconciled job is closed: its reference workspace is no longer needed. Keeping it
    # would leak private reference bytes until the retention sweep (or forever when
    # retention is disabled), and the operator already made the delivery decision.
    ctx.release_upload(row["reference_upload_id"])
    return ctx.job_detail(job_id)


JOB_STATUSES = (
    "queued",
    "running",
    "completed",
    "partial",
    "failed",
    "unknown",
    "rate_limited",
    "canceled",
)


def list_jobs(ctx, limit: int = 100, offset: int = 0, status: str = ""):
    """Newest-first job page (limit 1..200, optional status filter).

    ``offset`` + ``status`` let operator tools (resolve_unknown.py) walk every unknown job
    instead of silently seeing only the newest 200 rows.
    """
    status = (status or "").strip().lower()
    if status and status not in JOB_STATUSES:
        raise HTTPException(422, f"Unknown job status: {status}")
    stmt = select(ctx.jobs)
    if status:
        stmt = stmt.where(ctx.jobs.c.status == status)
    stmt = (
        stmt.order_by(ctx.jobs.c.created_at.desc(), ctx.jobs.c.id.desc())
        .limit(min(max(int(limit), 1), 200))
        .offset(max(int(offset), 0))
    )
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(stmt).mappings().all()]
        ids = [r["id"] for r in rows]
        grouped = defaultdict(list)
        if ids:
            for image in conn.execute(
                select(ctx.job_images)
                .where(ctx.job_images.c.job_id.in_(ids))
                .order_by(ctx.job_images.c.job_id, ctx.job_images.c.position)
            ).mappings():
                grouped[image["job_id"]].append(image)
    return [
        ctx.serialize_job(r, image_rows=grouped[r["id"]]) for r in rows
    ]


def job_detail(ctx, job_id: str):
    with ctx.engine.connect() as conn:
        row = (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(404, "Job not found.")
    return ctx.serialize_job(dict(row))


def agent_job(ctx, job_id: str):
    with ctx.engine.connect() as conn:
        row = (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(404, "Job not found.")
    result=ctx.serialize_job(dict(row), agent=True)
    if row["status"] == "unknown":
        with ctx.engine.connect() as conn:
            t = ctx.receipt_tasks
            task = conn.execute(select(t.c.state, t.c.attempts).where(t.c.job_id == job_id)).first()
        result["recovery"] = {"state": task[0], "reads": task[1]} if task else {"state":"no_receipt"}
    if row["status"]=="running" and row["independent_images"]:
        path=progress_path(ctx,row["account_id"],job_id)
        if path and not path.is_symlink():
            try:
                with path.open("rb") as stream:
                    observed=json.loads(stream.read(160)).get("percent")
                if type(observed) is int and 0<=observed<=100:
                    result["generation_percent"]=observed
            except (OSError,ValueError,AttributeError):
                pass
    return result


def progress_path(ctx,account_id,job_id):
    if not all(re.fullmatch(r"[0-9a-f-]{36}",value or "") for value in (account_id,job_id)):
        return None
    return ctx.DATA/"accounts"/account_id/"gateway"/"runtime-progress"/(job_id+".json")


def _job_row(ctx, job_id: str):
    with ctx.engine.connect() as conn:
        return (
            conn.execute(select(ctx.jobs).where(ctx.jobs.c.id == job_id))
            .mappings()
            .first()
        )


def cancel_queued_for_account(ctx, account_id: str):
    """Cancel every queued job of one account; running/finished jobs are untouched.

    Runs under the per-account mutation lock and the queue guard, and trusts the
    conditional UPDATE's returning rows: a job that becomes ``running`` concurrently is
    never canceled and its reference upload is never released. Only changed rows count.
    """
    with ctx.account_mutation_locks.setdefault(account_id, threading.RLock()):
        with ctx.queue_guard:
            if not ctx.query_account(account_id):
                raise HTTPException(404, "Account not found.")
            with ctx.engine.begin() as conn:
                changed = conn.execute(
                    update(ctx.jobs)
                    .where(
                        ctx.jobs.c.account_id == account_id,
                        ctx.jobs.c.status == "queued",
                    )
                    .values(status="canceled", finished_at=ctx.now())
                    .returning(ctx.jobs.c.id, ctx.jobs.c.reference_upload_id)
                ).all()
    upload_ids = []
    seen = set()
    for _job_id, upload_id in sorted(changed, key=lambda item: item[0]):
        if upload_id and upload_id not in seen:
            seen.add(upload_id)
            upload_ids.append(upload_id)
    for upload_id in upload_ids:
        ctx.release_upload(upload_id)
    count = len(changed)
    ctx.record_audit(
        "account.cancel_queued", {"account_id": account_id, "count": count}
    )
    return {"ok": True, "canceled": count}


def regenerate_job(ctx, job_id: str, body: RegenerateBody | None = None):
    """Queue a new job from an existing job's prompt and options. Never mutates source."""
    body = body or RegenerateBody()
    source = _job_row(ctx, job_id)
    if not source:
        raise HTTPException(404, "Job not found.")
    account = ctx.query_account(source["account_id"])
    if not account:
        raise HTTPException(
            409, "Account for the original job no longer exists; cannot regenerate."
        )
    if account.get("archived_at"):
        raise HTTPException(
            409, "Account is archived; restore it before regenerating."
        )
    upload_id = source["reference_upload_id"] or None
    if upload_id and not ctx.load_upload(upload_id):
        raise HTTPException(
            409,
            "Reference images from the original job expired; re-attach them in Studio.",
        )
    payload = GenerateBody(
        account_id=source["account_id"],
        prompt=source["prompt"],
        priority=source["priority"],
        aspect_ratio=source["aspect_ratio"],
        quality_preference=source["quality_preference"] or "best",
        n=source["n"] or 1,
        independent_images=bool(source["independent_images"]),
        idempotency_key=body.idempotency_key,
        quality_rounds=source["quality_rounds"] or 0,
        text_overlay=bool(source["text_overlay"]),
        upload_id=upload_id,
    )
    queue = getattr(ctx, "queue_image", None)
    try:
        result = queue(payload) if callable(queue) else queue_image(ctx, payload)
    except HTTPException as exc:
        # A race can delete the upload between the pre-check and queue_image; surface the
        # same operator-facing 409 as an already-expired reference workspace.
        if exc.status_code == 422 and "Reference upload" in str(exc.detail):
            raise HTTPException(
                409,
                "Reference images from the original job expired; re-attach them in Studio.",
            ) from exc
        raise
    new_id = result["id"]
    deduplicated = bool(result.get("deduplicated", False))
    if not deduplicated:
        ctx.record_audit(
            "job.regenerate", {"source_job_id": job_id, "new_job_id": new_id}
        )
    return {
        "id": new_id,
        "status": result.get("status") or "queued",
        "n": result.get("n", payload.n),
        "source_job_id": job_id,
        "deduplicated": deduplicated,
    }


_ORIGINAL_PATH_RE = re.compile(
    r"^/images/([0-9a-fA-F-]{36}\.(?:png|jpg|jpeg|webp))$"
)
_ORIGINAL_MEDIA_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def job_original_image(ctx, job_id: str, position: int = 0):
    """Serve the pre-optimization original for a job's before/after quality compare.

    The URL stored in ``quality_meta.original_urls`` is untrusted JSON, so it is never
    fetched: it must be plain ``http://127.0.0.1|localhost:<account port>/images/
    <36 hex/dash chars>.(png|jpg|jpeg|webp)`` and is mapped to the account's gateway
    public images directory. Path resolution rejects traversal and escaping symlinks.
    """
    row = _job_row(ctx, job_id)
    if not row:
        raise HTTPException(404, "Job not found.")
    try:
        meta = json.loads(row["quality_meta"] or "{}")
        if not isinstance(meta, dict):
            meta = {}
    except (TypeError, ValueError):
        meta = {}
    original_urls = meta.get("original_urls") or []
    unavailable = HTTPException(404, "The original image is not available for this job.")
    if not isinstance(original_urls, list):
        raise unavailable
    if (
        not isinstance(position, int)
        or isinstance(position, bool)
        or position < 0
        or position >= len(original_urls)
    ):
        raise unavailable
    account_id = row["account_id"]
    if (
        not account_id
        or len(account_id) > 100
        or account_id in (".", "..")
        or "/" in account_id
        or "\\" in account_id
        or "\x00" in account_id
    ):
        raise unavailable
    account = ctx.query_account(account_id)
    if not account:
        raise HTTPException(
            404, "The original image is no longer available on this worker."
        )
    url = original_urls[position]
    if not isinstance(url, str):
        raise unavailable
    try:
        parts = urlsplit(url)
        url_port = parts.port
    except ValueError:
        raise unavailable
    if (
        parts.scheme != "http"
        or parts.hostname not in ("127.0.0.1", "localhost")
        or url_port is None
        or url_port != int(account["port"])
        or parts.username is not None
        or parts.password is not None
    ):
        raise unavailable
    match = _ORIGINAL_PATH_RE.fullmatch(parts.path)
    if not match:
        raise unavailable
    filename = match.group(1)
    if (
        "/" in filename
        or "\\" in filename
        or filename != Path(filename).name
        or ".." in filename
    ):
        raise unavailable
    accounts_root = (ctx.DATA / "accounts").resolve()
    base = (accounts_root / account_id / "gateway" / "public" / "images").resolve()
    target = (base / filename).resolve()
    if (
        not base.is_relative_to(accounts_root)
        or target.parent != base
        or not target.is_relative_to(base)
        or not target.is_file()
    ):
        raise HTTPException(
            404, "The original image is no longer available on this worker."
        )
    extension = filename.rsplit(".", 1)[-1].lower()
    return FileResponse(
        target,
        media_type=_ORIGINAL_MEDIA_TYPES[extension],
        headers={"Cache-Control": "private, no-store"},
        filename=filename,
    )


def delete_job(ctx, job_id: str):
    row = _job_row(ctx, job_id)
    if not row:
        raise HTTPException(404, "Job not found.")
    if row["status"] == "running":
        raise HTTPException(
            409, "Cannot delete a running job; upstream outcome may already be pending."
        )
    if row["status"] == "queued":
        # Cancel is a race with the scheduler: it may mark the job running between our
        # read and the update. Re-read and update under the queue lock, and trust the
        # conditional UPDATE's rowcount instead of the stale snapshot.
        with ctx.queue_guard:
            with ctx.engine.begin() as conn:
                current = conn.execute(
                    select(ctx.jobs.c.status).where(ctx.jobs.c.id == job_id)
                ).scalar_one_or_none()
                if current is None:
                    raise HTTPException(404, "Job not found.")
                if current == "running":
                    raise HTTPException(
                        409,
                        "Cannot delete a running job; upstream outcome may already be pending.",
                    )
                if current == "queued":
                    changed = conn.execute(
                        update(ctx.jobs)
                        .where(
                            ctx.jobs.c.id == job_id, ctx.jobs.c.status == "queued"
                        )
                        .values(status="canceled", finished_at=ctx.now())
                    ).rowcount
                    if changed != 1:
                        raise HTTPException(
                            409,
                            "Job dispatch changed concurrently; refresh and try again.",
                        )
            ctx.queue_wakeup.set()
            ctx.release_upload(row["reference_upload_id"])
            return {
                "ok": True,
                "message": "Queued job canceled before provider dispatch; job retained for auditing.",
            }
        # Status moved to a terminal state while we waited; delete it normally below.
        row = _job_row(ctx, job_id)
        if not row:
            raise HTTPException(404, "Job not found.")
        if row["status"] == "running":
            raise HTTPException(
                409, "Cannot delete a running job; upstream outcome may already be pending."
            )
    files = []
    with ctx.engine.connect() as conn:
        files = [
            r[0]
            for r in conn.execute(
                select(ctx.job_images.c.image_file).where(
                    ctx.job_images.c.job_id == job_id
                )
            )
        ]
    if row["image_file"]:
        files.append(row["image_file"])
    with ctx.engine.begin() as conn:
        if row.get("idempotency_key"):
            digest = hashlib.sha256(row["idempotency_key"].encode()).hexdigest()
            conn.execute(ctx.retired_requests.insert().values(
                account_id=row["account_id"], key_hash=digest))
        conn.execute(ctx.job_images.delete().where(ctx.job_images.c.job_id == job_id))
        conn.execute(ctx.jobs.delete().where(ctx.jobs.c.id == job_id))
    for filename in set(files):
        if re.fullmatch("[a-f0-9-]{36}(?:-[0-9]{1,2})?\\.(png|jpg|webp)", filename):
            (ctx.DATA / "gallery" / filename).unlink(missing_ok=True)
    ctx.release_upload(row["reference_upload_id"])
    return {"ok": True}
