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
    if body.n > ctx.setting("max_batch_images"):
        raise HTTPException(
            422,
            f"Maximum images per request in this installation: {ctx.setting('max_batch_images')}.",
        )
    if body.idempotency_key and (
        not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", body.idempotency_key)
    ):
        raise HTTPException(422, "Invalid idempotency key (8..128 safe characters).")
    upload = None
    if body.upload_id:
        upload = ctx.load_upload(body.upload_id)
        if not upload:
            raise HTTPException(
                422,
                "Reference upload not found or expired. Upload the images again.",
            )
    with ctx.account_mutation_locks.setdefault(body.account_id, threading.RLock()):
        with ctx.queue_guard:
            acc = ctx.query_account(body.account_id)
            if not acc:
                raise HTTPException(404, "Account not found.")
            if acc["archived_at"]:
                raise HTTPException(409, "Account archived; restore before generating.")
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
                        if any(
                            (
                                existing["prompt"] != body.prompt,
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
                            created_at=ctx.now(),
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


def _setting_or(ctx, key, default=None):
    """Read a cached control setting without crashing on a partial runtime context."""
    getter = getattr(ctx, "setting", None)
    if not callable(getter):
        return default
    try:
        value = getter(key)
    except Exception:  # noqa: BLE001 - optional runtime attribute
        return default
    return default if value is None else value


def _account_dispatch_facts(ctx, acc):
    """Cheap, network-free dispatch facts for one account (used by queue reasons).

    Computed once per account per list_jobs call. ``ctx.process_state`` and
    ``ctx.suppressed_workers`` are in-memory; ``ctx.disk_low`` is read separately because
    it is global. No upstream/probe call happens here.
    """
    cooldown = acc.get("cooldown_until") if acc else None
    cooldown_future = False
    if cooldown:
        try:
            until = datetime.fromisoformat(str(cooldown))
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            cooldown_future = until > datetime.now(timezone.utc)
        except (TypeError, ValueError):
            cooldown_future = False
    probe = getattr(ctx, "process_state", None)
    state = "running"
    if acc is not None and callable(probe):
        try:
            state = probe(acc)
        except Exception:  # noqa: BLE001 - a dead process table must not break listing
            state = "stopped"
    suppressed_set = getattr(ctx, "suppressed_workers", None) or ()
    try:
        suppressed = bool(acc is not None and acc.get("id") in suppressed_set)
    except TypeError:
        suppressed = False
    return {
        "found": acc is not None,
        "dispatch_enabled": bool((acc or {}).get("dispatch_enabled", 1)),
        "identity_state": (acc or {}).get("identity_state") or "unknown",
        "cooldown": cooldown,
        "cooldown_future": cooldown_future,
        "suppressed": suppressed,
        "process_state": state,
        "parallel_limit": int((acc or {}).get("parallel_limit") or 1),
    }


def _queue_snapshot(ctx):
    """One in-memory snapshot of active per-account/global slots under queue_guard."""
    guard = getattr(ctx, "queue_guard", None)

    def collect():
        active_per_account = getattr(ctx, "active_per_account", None) or {}
        active_jobs = getattr(ctx, "active_jobs", None) or ()
        return {
            "active_per_account": dict(active_per_account),
            "active_jobs": len(active_jobs),
        }

    if guard is None:
        return collect()
    with guard:
        return collect()


def queue_reason(ctx, row, *, facts=None, snapshot=None):
    """Return ``(code, message)`` explaining why a queued job is waiting.

    ``(None, None)`` for anything that is not ``queued``. Precedence (most actionable
    first): account_paused, identity_blocked, cooldown, worker_stopped, dispatch_paused,
    disk_low, waking_worker, account_busy, queue_busy, waiting. The evaluation is
    read-only and never probes a worker over the network.
    """
    if not row or row.get("status") != "queued":
        return None, None
    account_id = row.get("account_id")
    if facts is None:
        account = ctx.query_account(account_id) if account_id else None
        facts = _account_dispatch_facts(ctx, account)
    if snapshot is None:
        snapshot = _queue_snapshot(ctx)
    if facts.get("found", False):
        if not facts.get("dispatch_enabled", True):
            return (
                "account_paused",
                "Dispatch is paused for this account — resume it in Accounts.",
            )
        if facts.get("identity_state") in IDENTITY_BLOCKED_STATES:
            return (
                "identity_blocked",
                "Account identity needs verification before dispatch.",
            )
        if facts.get("cooldown_future"):
            return (
                "cooldown",
                f"Account is cooling down until {facts.get('cooldown')} after a rate limit.",
            )
        if facts.get("suppressed"):
            return (
                "worker_stopped",
                "Worker is stopped — start it in Accounts.",
            )
    if bool(_setting_or(ctx, "dispatch_paused", 0)):
        return (
            "dispatch_paused",
            "Global dispatch is paused — resume it in Operations.",
        )
    if getattr(ctx, "disk_low", False) is True:
        return (
            "disk_low",
            "Disk is below the safety floor; dispatch resumes when space is free.",
        )
    if facts.get("process_state", "running") != "running":
        return "waking_worker", "Waiting for the worker to start."
    effective_limit = min(
        int(facts.get("parallel_limit") or 1),
        int(_setting_or(ctx, "gateway_max_tabs", 1) or 1),
    )
    active_for_account = snapshot["active_per_account"].get(account_id, 0) or 0
    if int(active_for_account) >= effective_limit:
        return "account_busy", "Account is at its parallel limit; waiting for a slot."
    if snapshot["active_jobs"] >= int(_setting_or(ctx, "global_max_inflight", 1) or 1):
        return "queue_busy", "All global dispatch slots are busy."
    return "waiting", "Waiting for the next dispatch tick."


def serialize_job(
    ctx,
    row,
    agent=False,
    image_rows=None,
    queue_facts=None,
    queue_snapshot=None,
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
    reason, message = queue_reason(
        ctx, row, facts=queue_facts, snapshot=queue_snapshot
    )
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
        "images": outputs,
        "image_count": len(outputs),
        "image_url": outputs[0]["url"] if outputs else None,
        "queue_reason": reason,
        "queue_message": message,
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


def list_jobs(ctx, limit: int = 100):
    with ctx.engine.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                select(ctx.jobs)
                .order_by(ctx.jobs.c.created_at.desc())
                .limit(min(max(limit, 1), 200))
            )
            .mappings()
            .all()
        ]
        ids = [r["id"] for r in rows]
        grouped = defaultdict(list)
        if ids:
            for image in conn.execute(
                select(ctx.job_images)
                .where(ctx.job_images.c.job_id.in_(ids))
                .order_by(ctx.job_images.c.job_id, ctx.job_images.c.position)
            ).mappings():
                grouped[image["job_id"]].append(image)
        queued_accounts = {r["account_id"] for r in rows if r["status"] == "queued"}
        accounts = {}
        if queued_accounts:
            accounts = {
                row["id"]: dict(row)
                for row in conn.execute(
                    select(ctx.accounts).where(
                        ctx.accounts.c.id.in_(sorted(queued_accounts))
                    )
                ).mappings()
            }
    # Account-level dispatch facts are computed once per account (and the queue-lock
    # snapshot once) rather than once per queued job; non-queued jobs skip both.
    facts_by_account = {}
    queue_snapshot = None
    if queued_accounts:
        for account_id in sorted(queued_accounts):
            facts_by_account[account_id] = _account_dispatch_facts(
                ctx, accounts.get(account_id)
            )
        queue_snapshot = _queue_snapshot(ctx)
    return [
        ctx.serialize_job(
            r,
            image_rows=grouped[r["id"]],
            queue_facts=facts_by_account.get(r["account_id"]),
            queue_snapshot=queue_snapshot,
        )
        for r in rows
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
        conn.execute(ctx.job_images.delete().where(ctx.job_images.c.job_id == job_id))
        conn.execute(ctx.jobs.delete().where(ctx.jobs.c.id == job_id))
    for filename in set(files):
        if re.fullmatch("[a-f0-9-]{36}(?:-[0-9]{1,2})?\\.(png|jpg|webp)", filename):
            (ctx.DATA / "gallery" / filename).unlink(missing_ok=True)
    ctx.release_upload(row["reference_upload_id"])
    return {"ok": True}
