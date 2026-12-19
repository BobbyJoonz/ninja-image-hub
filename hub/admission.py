"""Common gates for queue, dispatcher and browser startup. No provider calls."""
import hashlib
import json
import os
import time
from datetime import datetime, timezone

import psutil
from sqlalchemy import select, func

from . import plans

MIB = 1024 ** 2


def cooldown(value):
    if not value:
        return None
    try:
        until = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if until.tzinfo is None:
            return "invalid_cooldown"
        return "cooldown" if until > datetime.now(timezone.utc) else None
    except (TypeError, ValueError, OverflowError):
        return "invalid_cooldown"


def fingerprint(acc):
    fields = [acc["id"], (acc.get("identity_email") or "").strip().casefold(),
              acc.get("identity_workspace") or "", acc.get("workspace_id") or ""]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def free_limit(ctx, acc):
    """Short-lived operator attestation for a verified workspace with image access."""
    if (os.getenv("NINJA_HUB_LOW_RESOURCE") == "1" or not acc.get("identity_email")
            or acc.get("identity_state") not in {"verified", "confirmed"}):
        return 0
    try:
        meta = plans.summary(acc)
        if not plans.free_confirmed(meta) or meta.get("signed_in") is not True:
            return 0
        now = datetime.now(timezone.utc)
        checked = datetime.fromisoformat(acc["identity_checked_at"].replace("Z", "+00:00"))
        if not 0 <= (now - checked).total_seconds() <= plans.PLAN_MAX_AGE_SECONDS:
            return 0
        if meta.get("session_expires") and datetime.fromisoformat(
                meta["session_expires"].replace("Z", "+00:00")) <= now:
            return 0
        # The path is derived from a digest, never from user input.
        path = ctx.DATA / "free-grants" / (fingerprint(acc) + ".json")
        if path.is_symlink() or path.stat().st_size > 512:
            return 0
        grant = json.loads(path.read_text(encoding="utf-8"))
        count = grant["images"]
        if (type(count) is int and 1 <= count <= 20
                and grant["day"] == now.date().isoformat()):
            return count
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return 0


def plan_gate(ctx, acc, job=None, conn=None):
    if plans.account_plan_stale(acc):
        return "plan_stale"
    status = plans.account_plan_status(acc)
    if status == "paid":
        meta = plans.summary(acc) or {}
        if meta.get("signed_in") is False or meta.get("active") is False:
            return "plan_unverified"
        return None
    if status != "free" or not plans.free_confirmed(plans.summary(acc)):
        return "plan_unverified"
    limit = free_limit(ctx, acc)
    if not limit:
        return "plan_free"
    if job is not None and (int(job.get("n") or 1) != 1 or job.get("quality_rounds")):
        return "free_single_only"
    if conn is None:
        with ctx.engine.connect() as c:
            return plan_gate(ctx, acc, job, c)
    usage = ctx.free_usage
    used = conn.execute(select(func.count()).select_from(usage).where(
        usage.c.account_id == acc["id"], usage.c.day == ctx.now()[:10])).scalar_one()
    return "free_budget" if used >= limit else None


def measure():
    ram = psutil.virtual_memory().available // MIB
    swap = psutil.swap_memory()
    return ram, swap.free // MIB if swap.total else None


def budget(ctx, *, refresh=False):
    """Only throttle NEW work. Recover after two healthy observations."""
    limit = int(ctx.setting("global_max_inflight"))
    guard = int(ctx.setting("min_free_memory_mb") or 0)
    active = len(ctx.active_jobs)
    prior = getattr(ctx, "hub_budget", {})
    now = time.monotonic()
    if not refresh and prior and now - prior["at"] < 1:
        return dict(prior, slots=min(prior["slots"], limit))
    try:
        ram, swap = measure()
        # Cold browser startup costs far more than a new job on a warm worker.
        hot = ram < max(256, guard // 2) or (swap is not None and swap < 96 and ram < max(768, guard))
        slots = 0 if hot else min(limit, active + max(1, (ram - guard) // 256))
        cold_cost = max(768, int(max(getattr(ctx, "worker_peaks", {}).values(), default=0)))
        starts = 0 if hot or ram < guard else min(2, max(1, (ram - guard) // cold_cost))
        reason = "memory_pressure" if hot else None
    except (OSError, ValueError, psutil.Error):
        ram = swap = None
        slots = starts = 0
        reason = "memory_probe_failed"
    if getattr(ctx, "resource_paused", False):
        reason = "memory_pressure"
        slots = starts = 0
    if not reason and prior.get("reason") and prior.get("reason") != "recovering":
        reason = "recovering"
        slots = starts = 0
    try:
        quota = max(0, int(os.getenv("HUB_GALLERY_LIMIT_MB", "0") or 0))
    except ValueError:
        quota = 0
        reason = "invalid_gallery_limit"
        slots = starts = 0
    if quota and (not prior or prior.get("quota") != quota or now - prior["disk_at"] >= 15):
        with ctx.engine.connect() as c:
            total = c.execute(select(func.sum(ctx.job_images.c.image_bytes))).scalar_one() or 0
        disk_at = now
    else:
        total, disk_at = prior.get("bytes", 0), prior.get("disk_at", now)
    ctx.hub_budget = dict(at=now, quota=quota, slots=slots, starts=starts, reason=reason,
                          available_mb=ram, swap_free_mb=swap, bytes=total, disk_at=disk_at,
                          gallery_full=bool(quota and total >= quota * MIB))
    return ctx.hub_budget


def room(ctx, alive):
    state = budget(ctx)
    if state["gallery_full"] or ctx.setting("dispatch_paused") or getattr(ctx, "disk_low", False):
        return 0
    return max(0, min(state["starts"], int(ctx.setting("max_running_accounts")) - len(alive)))
