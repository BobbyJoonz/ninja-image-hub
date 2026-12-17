"""Prompt library: saved prompts plus the generation options they carry.

CRUD over the ``prompt_presets`` table, capped at 100 rows. Uniqueness of names is
case-insensitive and enforced here (in Python, over at most 100 rows) rather than by a
DB collation or unique index, so SQLite and PostgreSQL behave identically. Mutations are
serialized by a process-wide lock (the hub runs as one process) so two concurrent saves
cannot create duplicate names or exceed the cap.

Audit entries carry only ``preset_id`` and ``name`` - never prompt text.
"""

import threading
import uuid

from fastapi import HTTPException
from sqlalchemy import delete, select, update

from .schemas import PresetBody

MAX_PRESETS = 100
ASPECT_RATIOS = frozenset({"1:1", "16:9", "9:16", "4:3", "3:4"})
QUALITY_PREFERENCES = frozenset({"draft", "balanced", "best"})

# Single process (--workers 1); this serializes check-then-write for name/cap rules.
_PRESET_GUARD = threading.RLock()


def _serialize(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "prompt": row["prompt"],
        "aspect_ratio": row["aspect_ratio"] or "1:1",
        "quality_preference": row["quality_preference"] or "best",
        "n": int(row["n"] or 1),
        "independent_images": bool(row["independent_images"]),
        "quality_rounds": int(row["quality_rounds"] or 0),
        "text_overlay": bool(row["text_overlay"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _clean_name(raw):
    name = (raw or "").strip()
    if not name:
        raise HTTPException(422, "Preset name required.")
    if len(name) > 80:
        raise HTTPException(422, "Preset name is too long (max 80 characters).")
    return name


def _validate_options(body):
    # Same combinations the queue rejects, checked before saving so a preset can never
    # store a request that POST /api/generate would refuse.
    if body.independent_images and body.n > 4:
        raise HTTPException(422, "A single image turn supports at most four images.")
    if body.independent_images and body.n > 1 and body.quality_rounds > 0:
        raise HTTPException(
            422,
            "Quality Loop is not supported with independent multi-image turns; "
            "set quality_rounds=0 or disable independent_images.",
        )
    if body.aspect_ratio not in ASPECT_RATIOS:
        raise HTTPException(422, "Unsupported aspect ratio.")
    if body.quality_preference not in QUALITY_PREFERENCES:
        raise HTTPException(422, "Unsupported quality preference.")


def _name_key(name):
    return (name or "").strip().casefold()


def _select_preset(ctx, conn, preset_id):
    return (
        conn.execute(
            select(ctx.prompt_presets).where(ctx.prompt_presets.c.id == preset_id)
        )
        .mappings()
        .first()
    )


def list_presets(ctx):
    with ctx.engine.connect() as conn:
        rows = (
            conn.execute(
                select(ctx.prompt_presets).order_by(ctx.prompt_presets.c.updated_at.desc())
            )
            .mappings()
            .all()
        )
    return {"presets": [_serialize(dict(row)) for row in rows], "max": MAX_PRESETS}


def save_preset(ctx, body: PresetBody):
    name = _clean_name(body.name)
    _validate_options(body)
    key = _name_key(name)
    stamp = ctx.now()
    preset_id = str(uuid.uuid4())
    with _PRESET_GUARD:
        with ctx.engine.begin() as conn:
            existing = conn.execute(
                select(ctx.prompt_presets.c.id, ctx.prompt_presets.c.name)
            ).mappings().all()
            if any(_name_key(row["name"]) == key for row in existing):
                raise HTTPException(
                    409,
                    f"Duplicate preset name: {name!r} is already used by another preset.",
                )
            if len(existing) >= MAX_PRESETS:
                raise HTTPException(
                    409,
                    f"Preset limit reached ({MAX_PRESETS}); delete a preset before saving a new one.",
                )
            conn.execute(
                ctx.prompt_presets.insert().values(
                    id=preset_id,
                    name=name,
                    prompt=body.prompt,
                    aspect_ratio=body.aspect_ratio,
                    quality_preference=body.quality_preference,
                    n=body.n,
                    independent_images=int(bool(body.independent_images)),
                    quality_rounds=body.quality_rounds,
                    text_overlay=int(bool(body.text_overlay)),
                    created_at=stamp,
                    updated_at=stamp,
                )
            )
            saved = _select_preset(ctx, conn, preset_id)
    ctx.record_audit("preset.save", {"preset_id": preset_id, "name": name})
    return _serialize(dict(saved))


def update_preset(ctx, preset_id: str, body: PresetBody):
    with _PRESET_GUARD:
        with ctx.engine.begin() as conn:
            current = _select_preset(ctx, conn, preset_id)
            if not current:
                raise HTTPException(404, "Preset not found.")
            name = _clean_name(body.name)
            _validate_options(body)
            key = _name_key(name)
            others = conn.execute(
                select(ctx.prompt_presets.c.id, ctx.prompt_presets.c.name).where(
                    ctx.prompt_presets.c.id != preset_id
                )
            ).mappings().all()
            if any(_name_key(row["name"]) == key for row in others):
                raise HTTPException(
                    409,
                    f"Duplicate preset name: {name!r} is already used by another preset.",
                )
            updated_at = ctx.now()
            conn.execute(
                update(ctx.prompt_presets)
                .where(ctx.prompt_presets.c.id == preset_id)
                .values(
                    name=name,
                    prompt=body.prompt,
                    aspect_ratio=body.aspect_ratio,
                    quality_preference=body.quality_preference,
                    n=body.n,
                    independent_images=int(bool(body.independent_images)),
                    quality_rounds=body.quality_rounds,
                    text_overlay=int(bool(body.text_overlay)),
                    updated_at=updated_at,
                )
            )
            saved = _select_preset(ctx, conn, preset_id)
    ctx.record_audit("preset.save", {"preset_id": preset_id, "name": name})
    return _serialize(dict(saved))


def delete_preset(ctx, preset_id: str):
    with _PRESET_GUARD:
        with ctx.engine.begin() as conn:
            row = _select_preset(ctx, conn, preset_id)
            if not row:
                raise HTTPException(404, "Preset not found.")
            conn.execute(
                delete(ctx.prompt_presets).where(ctx.prompt_presets.c.id == preset_id)
            )
    ctx.record_audit("preset.delete", {"preset_id": preset_id, "name": row["name"]})
    return {"ok": True, "preset_id": preset_id}
