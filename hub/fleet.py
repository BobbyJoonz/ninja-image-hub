"""Passive capacity observations. No waking or loading session material."""
import time
from sqlalchemy import select, func
from . import admission, plans


def sample(ctx):
    now = time.monotonic()
    if now < getattr(ctx, "next_ram_sample", 0):
        return
    ctx.next_ram_sample = now + 12
    with ctx.proc_guard:
        live = [k for k, p in ctx.processes.items() if p.poll() is None]
    peaks = dict(getattr(ctx, "worker_peaks", {}))
    current = {}
    for aid in live:
        rss = ctx.worker_rss_mb(aid)
        if rss is not None:
            current[aid] = rss
            peaks[aid] = max(peaks.get(aid, 0), rss)
    with ctx.proc_guard:
        for key in list(getattr(ctx, "rss_observations", {})):
            if key not in live:
                ctx.rss_observations.pop(key, None)
    ctx.worker_peaks = peaks
    ctx.worker_samples = current


def idle_seconds(ctx, aid, default):
    rss = getattr(ctx, "worker_samples", {}).get(aid, 0)
    state = getattr(ctx, "hub_budget", {})
    if getattr(ctx, "browser_waiting", ()) or state.get("reason") == "memory_pressure":
        return min(default, 30)
    if rss >= 1024:
        return min(default, 60)
    if rss >= 512:
        return min(default, 120)
    return default


def account(ctx, a, used=None, queued=0):
    aid = a["id"]
    paid = plans.account_plan_status(a) == "paid"
    limit = admission.free_limit(ctx, a) if not paid else None
    if used is None and limit:
        with ctx.engine.connect() as c:
            t = ctx.free_usage
            used = c.execute(select(func.count()).select_from(t).where(
                t.c.account_id == aid, t.c.day == ctx.now()[:10])).scalar_one()
    left = max(0, limit - (used or 0)) if limit is not None else None
    running = ctx.active_per_account.get(aid, 0)
    parallel = min(int(ctx.setting("gateway_max_tabs")), int(a.get("parallel_limit") or 1) if paid else 1)
    live = ctx.process_state(a) == "running"
    ready = bool(ctx.health_cache.get(aid)) and live
    block = None
    if a.get("archived_at") or not a.get("dispatch_enabled", 1):
        block = "disabled"
    elif aid in ctx.suppressed_workers and aid not in ctx.idle_stopped:
        block = "stopped"
    elif a.get("identity_state") not in {"verified", "confirmed"} or not a.get("identity_email"):
        block = "identity_unverified"
    elif aid == getattr(ctx, "recovering_aid", None):
        block = "recovering"
    elif live and not ready:
        block = "worker_unready"
    else:
        block = admission.cooldown(a.get("cooldown_until")) or admission.plan_gate(ctx, a)
    room = max(0, parallel - running - queued)
    if left is not None:
        room = min(room, max(0, left-queued))
    return dict(id=aid, plan=plans.account_plan_status(a), checked_at=a.get("plan_checked_at"),
                enabled=bool(a.get("dispatch_enabled", 1)), blocked=block,
                health="ready" if ready else "unready" if live else "offline",
                retry_after=a.get("cooldown_until") if admission.cooldown(a.get("cooldown_until")) == "cooldown" else None,
                local_limit=limit, local_remaining=left, provider_remaining=None,
                active=running, queued=queued, room=0 if block else room,
                rss_mb=getattr(ctx, "worker_samples", {}).get(aid) if live else None,
                peak_rss_mb=getattr(ctx, "worker_peaks", {}).get(aid))


def snapshot(ctx):
    t, j = ctx.free_usage, ctx.jobs
    with ctx.engine.connect() as c:
        accounts = c.execute(select(ctx.accounts).where(ctx.accounts.c.archived_at.is_(None))).mappings().all()
        used = dict(c.execute(select(t.c.account_id, func.count()).where(
            t.c.day == ctx.now()[:10]).group_by(t.c.account_id)).all())
        queued = dict(c.execute(select(j.c.account_id, func.count()).where(
            j.c.status == "queued").group_by(j.c.account_id)).all())
    rows = [account(ctx, a, used.get(a["id"], 0), queued.get(a["id"], 0)) for a in accounts]
    state = admission.budget(ctx)
    slots = max(0, state["slots"] - len(ctx.active_jobs) - sum(queued.values()))
    if ctx.setting("dispatch_paused") or state["gallery_full"] or getattr(ctx, "disk_low", False):
        slots = 0
    with ctx.proc_guard:
        alive = {k for k,p in ctx.processes.items() if p.poll() is None}
    if not admission.room(ctx, alive):
        for row in rows:
            if row["health"] == "offline":
                row.update(room=0, blocked=row["blocked"] or "no_browser_slot")
    return dict(at=ctx.now(), slots=min(slots, sum(r["room"] for r in rows)),
                accounts=rows, reason=state["reason"])
