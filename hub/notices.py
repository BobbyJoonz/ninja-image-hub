"""Durable owner notifications, acknowledged explicitly by the operator.

The owner asked to be told when there is no usable account left (for example after every
Free account was removed automatically). Notices are admin-only (never exposed by the
unauthenticated ``/api/health`` beyond a counter), stored in ``owner_notices`` and
acknowledged via the notices API.
"""

import json
import uuid

from fastapi import HTTPException
from sqlalchemy import func, select, update


def _decode(row):
    try:
        detail = json.loads(row.get("detail") or "{}")
    except (TypeError, ValueError):
        detail = {}
    if not isinstance(detail, dict):
        detail = {}
    return {
        "id": row["id"],
        "kind": row["kind"],
        "message": row["message"],
        "detail": detail,
        "created_at": row["created_at"],
        "acknowledged_at": row.get("acknowledged_at"),
    }


def create_notice(ctx, kind, message, detail=None, *, dedupe=True):
    """Create (or refresh) an unacknowledged notice of ``kind``; returns its id."""
    now = ctx.now()
    blob = json.dumps(detail or {}, ensure_ascii=False)[:4000]
    with ctx.engine.begin() as conn:
        if dedupe:
            existing = conn.execute(
                select(ctx.owner_notices.c.id)
                .where(
                    ctx.owner_notices.c.kind == kind,
                    ctx.owner_notices.c.acknowledged_at.is_(None),
                )
                .order_by(ctx.owner_notices.c.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if existing:
                conn.execute(
                    update(ctx.owner_notices)
                    .where(ctx.owner_notices.c.id == existing)
                    .values(message=message[:1200], detail=blob, created_at=now)
                )
                return existing
        notice_id = str(uuid.uuid4())
        conn.execute(
            ctx.owner_notices.insert().values(
                id=notice_id,
                kind=str(kind)[:60],
                message=message[:1200],
                detail=blob,
                created_at=now,
            )
        )
        return notice_id


def list_notices(ctx, limit=20):
    with ctx.engine.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                select(ctx.owner_notices)
                .order_by(ctx.owner_notices.c.created_at.desc())
                .limit(min(max(int(limit or 20), 1), 50))
            ).mappings()
        ]
        unread = conn.execute(
            select(func.count())
            .select_from(ctx.owner_notices)
            .where(ctx.owner_notices.c.acknowledged_at.is_(None))
        ).scalar_one()
    return {"items": [_decode(r) for r in rows], "unread": int(unread)}


def ack_notice(ctx, notice_id):
    with ctx.engine.begin() as conn:
        exists = conn.execute(
            select(ctx.owner_notices.c.id).where(ctx.owner_notices.c.id == notice_id)
        ).scalar_one_or_none()
        if not exists:
            raise HTTPException(404, "Notice not found.")
        changed = conn.execute(
            update(ctx.owner_notices)
            .where(
                ctx.owner_notices.c.id == notice_id,
                ctx.owner_notices.c.acknowledged_at.is_(None),
            )
            .values(acknowledged_at=ctx.now())
        ).rowcount
    return {"ok": True, "id": notice_id, "changed": int(changed or 0)}


def ack_all_notices(ctx):
    with ctx.engine.begin() as conn:
        changed = conn.execute(
            update(ctx.owner_notices)
            .where(ctx.owner_notices.c.acknowledged_at.is_(None))
            .values(acknowledged_at=ctx.now())
        ).rowcount
    return {"ok": True, "changed": int(changed or 0)}


def unread_count(ctx):
    with ctx.engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(ctx.owner_notices)
                .where(ctx.owner_notices.c.acknowledged_at.is_(None))
            ).scalar_one()
        )


def resolve_kind(ctx, kind):
    """Auto-acknowledge open notices of ``kind`` (e.g. once a paid account is usable)."""
    with ctx.engine.begin() as conn:
        changed = conn.execute(
            update(ctx.owner_notices)
            .where(
                ctx.owner_notices.c.kind == kind,
                ctx.owner_notices.c.acknowledged_at.is_(None),
            )
            .values(acknowledged_at=ctx.now())
        ).rowcount
    return int(changed or 0)
