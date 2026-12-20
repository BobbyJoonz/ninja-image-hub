"""Operator assisted web providers. No scraping, account pooling, or implicit fallback."""
from datetime import datetime
import hashlib
import math
import os
import shutil
import threading
from typing import Literal
import uuid

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Integer, String, Table, Text, select, func
from sqlalchemy.exc import IntegrityError

from . import media, uploads

SITES = {
    "gemini": "https://gemini.google.com/app",
    "qwen": "https://chat.qwen.ai/",
    "bing": "https://www.bing.com/images/create",
    "leonardo": "https://app.leonardo.ai/",
    "chatgpt": "https://chatgpt.com/",
}


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: Literal["gemini", "qwen", "bing", "leonardo", "chatgpt"]
    language: Literal["fa", "en"]
    prompt: str = Field(min_length=3, max_length=4000)
    aspect_ratio: Literal["1:1", "4:5", "5:4", "4:3", "3:4", "16:9", "9:16", "3:2", "2:3"] = "1:1"
    n: int = Field(default=1, ge=1, le=10, strict=True)
    idempotency_key: str = Field(pattern=r"^[a-zA-Z0-9._:-]{8,128}$")
    upload_id: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$")


class Import(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upload_id: str = Field(pattern=r"^[0-9a-f-]{36}$")


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["accept", "reject"]


def schema(ctx):
    ctx.handoff_guard = threading.Lock()
    # Additive table so existing one-image rows and replay keys stay valid.
    ctx.handoff_parts = Table(
        "provider_parts", ctx.meta,
        Column("task_id", String(36), primary_key=True),
        Column("batch_id", String(36), nullable=False, index=True),
        Column("position", Integer, nullable=False),
    )
    ctx.handoffs = Table(
        "provider_handoffs", ctx.meta,
        Column("id", String(36), primary_key=True),
        Column("key_hash", String(64), unique=True, nullable=False),
        Column("fingerprint", String(64), nullable=False),
        Column("provider", String(16), nullable=False),
        Column("language", String(4), nullable=False),
        Column("prompt", Text, nullable=False),
        Column("aspect_ratio", String(8), nullable=False),
        Column("status", String(24), nullable=False),
        Column("created", String(40), nullable=False, index=True),
        Column("updated", String(40), nullable=False),
        Column("reference", String(64)),
        Column("reference_size", Integer),
        Column("sha256", String(64), unique=True),
        Column("width", Integer), Column("height", Integer), Column("size", Integer),
    )


def performance(ctx):
    j = ctx.jobs.c
    with ctx.engine.connect() as c:
        rows = c.execute(select(j.priority, j.status, j.created_at, j.started_at, j.finished_at)
                         .order_by(j.created_at.desc()).limit(500)).all()
        counts = dict(c.execute(select(j.priority, func.count()).where(
            j.status == "queued").group_by(j.priority)).all())
    def quantile(values, q):
        return round(sorted(values)[math.ceil(len(values)*q)-1], 3) if values else None
    def report(group):
        queue, generation, total = [], [], []
        for r in group:
            try:
                a, b, d = map(datetime.fromisoformat, (r.created_at, r.started_at, r.finished_at))
                if r.status == "completed" and a <= b <= d:
                    queue.append((b-a).total_seconds())
                    generation.append((d-b).total_seconds())
                    total.append((d-a).total_seconds())
            except (TypeError, ValueError):
                continue
        return dict(samples=len(total), queue_p95_s=quantile(queue, .95),
                    generation_p95_s=quantile(generation, .95),
                    total_p50_s=quantile(total, .50), total_p95_s=quantile(total, .95))
    return dict(sample_window=len(rows), completed=report(rows),
                classes=[dict(priority=i, queued=counts.get(i, 0),
                              **report([r for r in rows if r.priority == i])) for i in range(4)],
                sampled_rss_mb=sum(getattr(ctx, "worker_samples", {}).values()))


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(262144), b""):
            result.update(chunk)
    return result.hexdigest()


def artifact(ctx, sha):
    directory = ctx.DATA / "provider-deliveries"
    if directory.is_symlink() or not sha or len(sha) != 64 or set(sha) - set("0123456789abcdef"):
        raise HTTPException(404, "Invalid artifact.")
    return directory / sha


def verify(ctx, sha):
    target = artifact(ctx, sha)
    if target.is_symlink() or not target.is_file() or digest(target) != sha:
        raise HTTPException(409, "Artifact missing or changed. Check storage before continuing.")
    return target


def preserve(ctx, upload_id, ratio=None):
    directory = uploads.upload_root(ctx.DATA) / upload_id
    if directory.is_symlink() or (directory / "meta.json").is_symlink():
        raise HTTPException(422, "Unsafe upload.")
    record = ctx.load_upload(upload_id)
    if not record or len(record["files"]) != 1:
        raise HTTPException(422, "Attach exactly one fresh image per handoff.")
    item = record["files"][0]
    source = item["path"]
    if source.is_symlink() or source.parent != directory or source.stat().st_size != item["bytes"]:
        raise HTTPException(422, "Upload changed.")
    size = item["bytes"]
    if getattr(ctx, "disk_low", False) or shutil.disk_usage(ctx.DATA).free < size + 128*1024**2:
        raise HTTPException(507, "Insufficient disk space.")
    if ratio:
        x, y = map(int, ratio.split(":"))
        w, h = item["width"], item["height"]
        if min(w, h) < 512 or abs(w*y/(h*x)-1) > .035:
            raise HTTPException(422, "Incorrect dimensions. Minimum short edge 512px, ratio tolerance 3.5%.")
    if digest(source) != item["sha256"]:
        raise HTTPException(422, "Invalid upload digest.")
    target = artifact(ctx, item["sha256"])
    target.parent.mkdir(exist_ok=True, mode=0o700)
    if not target.exists():
        try:
            limit = int(os.environ.get("HUB_HANDOFF_LIMIT_MB", "512"))
        except ValueError:
            limit = 0
        if sum(f.stat().st_size for f in target.parent.iterdir() if f.is_file()) + size > limit*1024**2:
            raise HTTPException(507, "Handoff storage full.")
    try:
        # Keep a hard link to the immutable upload even after upload cleanup.
        os.link(source, target, follow_symlinks=False)
    except FileExistsError:
        pass
    except OSError as exc:
        raise HTTPException(507, "Cannot retain image on this volume.") from exc
    verify(ctx, item["sha256"])
    _, meta = media.validate_image(target)
    w, h = meta["image_width"], meta["image_height"]
    if ratio:
        x, y = map(int, ratio.split(":"))
        if min(w, h) < 512 or abs(w*y/(h*x)-1) > .035:
            raise HTTPException(422, "Incorrect dimensions. Minimum short edge 512px, ratio tolerance 3.5%.")
    return item["sha256"], size, w, h


def register(app, ctx):
    admin = [Depends(ctx.require_admin)]
    change = [Depends(ctx.csrf_admin)]
    agent = [Depends(ctx.require_agent)]
    t = ctx.handoffs

    def get(tid):
        with ctx.engine.connect() as c:
            row = c.execute(select(t).where(t.c.id == tid)).mappings().first()
        if not row:
            raise HTTPException(404, "Unknown provider task.")
        return dict(row)

    parts = ctx.handoff_parts

    def metadata(conn, ids):
        groups = {}
        selected = select(parts.c.batch_id).where(parts.c.task_id.in_(ids))
        for tid, group, _ in conn.execute(
            select(parts).where(parts.c.batch_id.in_(selected)).order_by(parts.c.position)
        ):
            groups.setdefault(group, []).append(tid)
        return {tid: dict(batch_id=group, image_index=i, n=len(members), task_ids=members)
                for group, members in groups.items() for i, tid in enumerate(members, 1)}

    def public(row, batches=None):
        if batches is None:
            with ctx.engine.connect() as conn:
                batches = metadata(conn, [row["id"]])
        data = {k: v for k, v in row.items() if k not in ("fingerprint", "key_hash")}
        return {**data, **batches.get(row["id"], {"n": 1, "image_index": 1, "task_ids": [row["id"]]})}

    def transition(row, **values):
        try:
            with ctx.engine.begin() as c:
                result = c.execute(t.update().where(t.c.id == row["id"], t.c.status == row["status"])
                                   .values(updated=ctx.now(), **values))
                if not result.rowcount:
                    raise HTTPException(409, "Task changed. Refresh first.")
        except IntegrityError as exc:
            raise HTTPException(409, "Image already used for a different task.") from exc
        return public(get(row["id"]))

    @app.get("/api/queue-performance", dependencies=admin)
    def metrics():
        return performance(ctx)

    @app.get("/api/provider-tasks", dependencies=admin)
    def recent():
        with ctx.engine.connect() as c:
            rows = c.execute(select(t).where(t.c.status != "retired").order_by(t.c.status.in_(["waiting", "review"]).desc(),
                                                t.c.created.desc()).limit(100)).mappings().all()
            batches = metadata(c, [r["id"] for r in rows])
            return dict(sites=SITES, mode="manual", quota=None, tasks=[public(r, batches) for r in rows])

    @app.post("/v1/provider-tasks", dependencies=agent, status_code=202)
    @app.post("/api/provider-tasks", dependencies=change, status_code=202)
    def create(body: Task):
        key = hashlib.sha256(body.idempotency_key.encode()).hexdigest()
        if body.n > 1 and body.provider not in {"gemini", "qwen"}:
            raise HTTPException(422, "Multiple images require Gemini or Qwen.")
        fp = hashlib.sha256(body.model_dump_json(exclude={"n"} if body.n == 1 else set()).encode()).hexdigest()
        with ctx.handoff_guard:
            with ctx.engine.connect() as c:
                row = c.execute(select(t).where(t.c.key_hash == key)).mappings().first()
                if row:
                    if row["fingerprint"] != fp:
                        raise HTTPException(409, "Key used with different parameters.")
                    return public(row, metadata(c, [row["id"]]))
                if body.n + c.scalar(select(func.count()).select_from(t).where(t.c.status.in_(["waiting", "review"]))) > 80:
                    raise HTTPException(429, "Review pending handoffs first.")
            values = body.model_dump(exclude={"idempotency_key", "upload_id", "n"})
            if body.upload_id:
                sha, size, _, _ = preserve(ctx, body.upload_id)
                values.update(reference=sha, reference_size=size)
            ids = [str(uuid.uuid4()) for _ in range(body.n)]
            with ctx.engine.begin() as c:
                for index, tid in enumerate(ids, 1):
                    subkey = key if index == 1 else hashlib.sha256(f"part/{key}/{index}".encode()).hexdigest()
                    c.execute(t.insert().values(**values, id=tid, key_hash=subkey, fingerprint=fp,
                                                 status="waiting", created=ctx.now(), updated=ctx.now()))
                    if body.n > 1:
                        c.execute(parts.insert().values(task_id=tid, batch_id=ids[0], position=index))
            return public(get(ids[0]))

    @app.get("/v1/provider-tasks/{tid}", dependencies=agent)
    @app.get("/api/provider-tasks/{tid}", dependencies=admin)
    def status(tid: str):
        return public(get(tid))

    @app.post("/api/provider-tasks/{tid}/import", dependencies=change)
    def receive(tid: str, body: Import):
        with ctx.handoff_guard:
            row = get(tid)
            if row["status"] not in ("waiting", "review"):
                raise HTTPException(409, "Task already closed.")
            sha, size, w, h = preserve(ctx, body.upload_id, row["aspect_ratio"])
            if sha == row["reference"]:
                raise HTTPException(409, "The reference is not an output.")
            if row["status"] == "review":
                if row["sha256"] == sha:
                    return public(row)
                raise HTTPException(409, "A different image is in review.")
            return transition(row, sha256=sha, width=w, height=h, size=size, status="review")

    @app.post("/api/provider-tasks/{tid}/review", dependencies=change)
    def review(tid: str, body: Review):
        with ctx.handoff_guard:
            row = get(tid)
            if row["status"] != "review" or row["sha256"] != body.sha256:
                raise HTTPException(409, "Stale or invalid review.")
            if body.decision == "accept":
                verify(ctx, body.sha256)
                return transition(row, status="accepted")
            return transition(row, status="rejected")

    @app.post("/api/provider-tasks/{tid}/cancel", dependencies=change)
    def cancel(tid: str):
        with ctx.handoff_guard:
            row = get(tid)
            if row["status"] != "waiting":
                raise HTTPException(409, "Task already changed.")
            return transition(row, status="cancelled")

    @app.delete("/api/provider-tasks/{tid}", dependencies=change)
    def retire(tid: str):
        # Keep the replay tombstone, remove prompt and unreferenced retained bytes.
        with ctx.handoff_guard:
            row = get(tid)
            if row["status"] not in ("accepted", "rejected", "cancelled"):
                raise HTTPException(409, "Close the task before retiring it.")
            result = transition(row, status="retired", prompt="", reference=None, sha256=None,
                                size=None, reference_size=None)
            for sha in {row["sha256"], row["reference"]} - {None}:
                with ctx.engine.connect() as c:
                    used = c.scalar(select(t.c.id).where((t.c.sha256 == sha) | (t.c.reference == sha)).limit(1))
                if not used:
                    artifact(ctx, sha).unlink(missing_ok=True)
            return result

    def send(sha):
        path = verify(ctx, sha)
        ext, _ = media.validate_image(path)
        return FileResponse(path, filename=f"{sha[:16]}.{ext}", content_disposition_type="inline",
                            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @app.get("/api/provider-tasks/{tid}/reference", dependencies=admin)
    def reference(tid: str):
        return send(get(tid)["reference"])

    @app.get("/api/provider-tasks/{tid}/image", dependencies=admin)
    def preview(tid: str):
        return send(get(tid)["sha256"])

    @app.get("/v1/provider-tasks/{tid}/image", dependencies=agent)
    def download(tid: str):
        row = get(tid)
        if row["status"] != "accepted":
            raise HTTPException(409, "Operator review required.")
        return send(row["sha256"])
