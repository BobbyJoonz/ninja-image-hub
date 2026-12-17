"""Server-Sent Events for the live Mission Control view.

The stream is a cheap revision watcher: ``snapshot_revision`` hashes a compact,
network-free summary of job counts, the three newest jobs, account dispatch facts,
live settings and the in-memory active-job count. The browser only needs to know that
something changed, then refetches its normal authenticated endpoints.

Security: the stream carries no prompts, labels, paths or secrets - only a 16-hex-char
digest; the route requires the admin session like every other ``/api/*`` read.
"""

import asyncio
import hashlib
import inspect
import json

from fastapi import Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select


def _setting(ctx, key, default=0):
    getter = getattr(ctx, "setting", None)
    if not callable(getter):
        return default
    try:
        value = getter(key)
    except Exception:  # noqa: BLE001 - revision snapshots must never crash the stream
        return default
    return default if value is None else value


def _process_state(ctx, acc):
    probe = getattr(ctx, "process_state", None)
    if not callable(probe):
        return "unknown"
    try:
        return probe(acc)
    except Exception:  # noqa: BLE001 - a dead worker must not break the revision hash
        return "unknown"


def snapshot_revision(ctx) -> str:
    """A cheap, stable hash of everything the dashboard needs to refresh for.

    No HTTP/worker probes: only SQL reads, cached settings and the in-process process
    table. The digest changes when any job status count, one of the 3 newest jobs, an
    account's dispatch identity/plan fields, a live dispatch setting or the number of
    active jobs changes.
    """
    with ctx.engine.connect() as conn:
        counts = sorted(
            (str(status), int(count))
            for status, count in conn.execute(
                select(ctx.jobs.c.status, func.count()).group_by(ctx.jobs.c.status)
            ).all()
        )
        latest = [
            [
                row["id"],
                row["status"],
                row["error"],
                row["started_at"],
                row["finished_at"],
                row["quality_score"],
                row["resolved_at"],
            ]
            for row in conn.execute(
                select(
                    ctx.jobs.c.id,
                    ctx.jobs.c.status,
                    ctx.jobs.c.error,
                    ctx.jobs.c.started_at,
                    ctx.jobs.c.finished_at,
                    ctx.jobs.c.quality_score,
                    ctx.jobs.c.resolved_at,
                )
                .order_by(ctx.jobs.c.created_at.desc(), ctx.jobs.c.id.desc())
                .limit(3)
            ).mappings()
        ]
        accounts = [
            [
                row["id"],
                row["name"],
                row["archived_at"],
                row["dispatch_enabled"],
                row["cooldown_until"],
                row["identity_state"],
                row["identity_email"],
                row["plan_label"],
                row["plan_checked_at"],
                row["project_url"],
                _process_state(ctx, dict(row)),
            ]
            for row in conn.execute(
                select(
                    ctx.accounts.c.id,
                    ctx.accounts.c.name,
                    ctx.accounts.c.archived_at,
                    ctx.accounts.c.dispatch_enabled,
                    ctx.accounts.c.cooldown_until,
                    ctx.accounts.c.identity_state,
                    ctx.accounts.c.identity_email,
                    ctx.accounts.c.plan_label,
                    ctx.accounts.c.plan_checked_at,
                    ctx.accounts.c.project_url,
                ).order_by(ctx.accounts.c.id)
            ).mappings()
        ]
    queue_guard = getattr(ctx, "queue_guard", None)
    if queue_guard is not None:
        with queue_guard:
            active_jobs = len(getattr(ctx, "active_jobs", ()) or ())
    else:
        active_jobs = len(getattr(ctx, "active_jobs", ()) or ())
    payload = {
        "counts": counts,
        "latest": latest,
        "accounts": accounts,
        "settings": {
            "dispatch_paused": bool(_setting(ctx, "dispatch_paused")),
            "global_max_inflight": int(_setting(ctx, "global_max_inflight")),
            "max_pending_jobs": int(_setting(ctx, "max_pending_jobs")),
            "gateway_max_tabs": int(_setting(ctx, "gateway_max_tabs")),
        },
        "active_jobs": active_jobs,
    }
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha1(encoded.encode("utf-8")).hexdigest()[:16]


def _revision_event(revision):
    return f"event: revision\ndata: {json.dumps({'rev': revision})}\n\n".encode("utf-8")


async def stream_events(
    ctx,
    request,
    *,
    interval=1.5,
    heartbeat=15.0,
    max_events=None,
    max_seconds=None,
):
    """Yield SSE bytes: one initial revision, then one event per observed change.

    ``request.is_disconnected()`` is awaited between sleeps so a closed browser socket
    ends the generator. ``max_events`` (counts the initial event) and ``max_seconds``
    bound the stream for tests; ``: keep-alive`` comments are emitted at ``heartbeat``
    seconds of silence. This generator never touches the network itself.
    """
    if max_events is not None and max_events <= 0:
        return
    loop = asyncio.get_running_loop()
    started = loop.time()
    revision = snapshot_revision(ctx)
    emitted = 1
    last_emit = started
    yield _revision_event(revision)
    if max_events is not None and emitted >= max_events:
        return
    while True:
        now = loop.time()
        if max_seconds is not None and now - started >= max_seconds:
            return
        # Sleep until the next poll, but wake early enough for a keep-alive or the
        # max_seconds deadline so both are honored even when interval is larger.
        wait = max(0.0, float(interval))
        if heartbeat and heartbeat > 0:
            wait = min(wait, max(0.0, float(heartbeat) - (now - last_emit)))
        if max_seconds is not None:
            wait = min(wait, max(0.0, float(max_seconds) - (now - started)))
        await asyncio.sleep(wait)
        try:
            disconnected = request.is_disconnected()
            if inspect.isawaitable(disconnected):
                disconnected = await disconnected
        except Exception:  # noqa: BLE001 - a broken socket ends the stream
            return
        if disconnected:
            return
        now = loop.time()
        if max_seconds is not None and now - started >= max_seconds:
            return
        current = snapshot_revision(ctx)
        if current != revision:
            revision = current
            emitted += 1
            last_emit = now
            yield _revision_event(revision)
            if max_events is not None and emitted >= max_events:
                return
        elif heartbeat and heartbeat > 0 and now - last_emit >= float(heartbeat):
            last_emit = now
            yield b": keep-alive\n\n"


def stream_route(ctx, request: Request) -> StreamingResponse:
    return StreamingResponse(
        stream_events(ctx, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
