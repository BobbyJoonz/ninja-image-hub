"""Account plan policy: only confirmed paid accounts may generate; Free accounts are
removed automatically and the owner is notified when no usable account remains.

Rules (owner instruction, 2026-12-17):
- Never generate on a Free/Guest account, including accounts that were previously Plus and
  are now Free. Dispatch requires a confirmed PAID plan snapshot.
- Remove confirmed-Free accounts automatically (account row, credentials, worker workspace,
  queued jobs canceled). Historical jobs/images stay in the gallery; the Jobs view labels
  their removed account as "Deleted account".
- Never remove an account on an unverified/logged-out reading: a logged-out probe answers
  with the guest entitlement, so removal needs signed-in proof (`plans.free_confirmed`).
- Tell the owner when no usable paid account is left (durable notice + health counter).
"""

import shutil
import sys
import threading
import time

from sqlalchemy import func, select, update

from . import notices, plans

PLAN_POLICY_INTERVAL_SECONDS = 15
FREE_REMOVED_ERROR = (
    "Account removed automatically: its ChatGPT plan is Free/Guest. Queued work was "
    "canceled; nothing was sent upstream."
)
NO_PAID_MESSAGE = (
    "هیچ اکانت قابل‌استفاده‌ای نداریم: هیچ اکانت غیرفری (Plus/Pro/…) تأیید نشده است. "
    "اکانت‌های فری به‌صورت خودکار حذف می‌شوند؛ برای ادامه یک اکانت Plus اضافه کنید."
)


def paid_accounts(ctx):
    """Non-archived accounts whose confirmed plan is paid."""
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(ctx.accounts)).mappings()]
    return [
        row
        for row in rows
        if not row.get("archived_at") and plans.account_plan_status(row) == "paid"
    ]


def _auto_remove(ctx, acc, meta):
    """Remove one confirmed-Free account; returns (removed, queued_canceled)."""
    aid = acc["id"]
    locks = getattr(ctx, "account_mutation_locks", None)
    lock = locks.setdefault(aid, threading.RLock()) if isinstance(locks, dict) else None
    if lock is not None:
        lock.acquire()
    try:
        fresh = ctx.query_account(aid)
        if not fresh:
            return False, 0
        fresh_meta = plans.summary(fresh) or meta
        if not plans.free_confirmed(fresh_meta):
            return False, 0
        with ctx.queue_guard:
            with ctx.engine.connect() as conn:
                running = conn.execute(
                    select(ctx.jobs.c.id)
                    .where(
                        ctx.jobs.c.account_id == aid,
                        ctx.jobs.c.status == "running",
                    )
                    .limit(1)
                ).scalar_one_or_none()
            if running:
                return False, 0
            # A login can back several workspaces: before removing this confirmed-Free
            # row, add sibling rows for any PAID workspace from its login scan so the
            # paid workspaces stay usable (a Free personal workspace is never used).
            try:
                from . import workspaces

                workspaces.sync_workspace_accounts(ctx, aid)
            except Exception as exc:  # noqa: BLE001 - removal must not depend on it
                print(f"[plan_policy] workspace sync failed (ignored): {str(exc)[:200]}", file=sys.stderr)
            queued_ids = []
            with ctx.engine.begin() as conn:
                queued_ids = [
                    r[0]
                    for r in conn.execute(
                        select(ctx.jobs.c.id).where(
                            ctx.jobs.c.account_id == aid,
                            ctx.jobs.c.status == "queued",
                        )
                    )
                ]
                if queued_ids:
                    conn.execute(
                        update(ctx.jobs)
                        .where(
                            ctx.jobs.c.id.in_(queued_ids),
                            ctx.jobs.c.status == "queued",
                        )
                        .values(
                            status="canceled",
                            error=FREE_REMOVED_ERROR,
                            finished_at=ctx.now(),
                        )
                    )
            try:
                ctx.stop_worker(aid)
            except Exception:  # noqa: BLE001 - removal must not depend on a dead process
                pass
            with ctx.engine.begin() as conn:
                conn.execute(ctx.accounts.delete().where(ctx.accounts.c.id == aid))
        # Credentials and the worker workspace are never kept for a removed account.
        try:
            from .accounts import _auto_login_path

            _auto_login_path(ctx, aid).unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass
        worker_dir = ctx.DATA / "accounts" / aid
        if worker_dir.exists():
            shutil.rmtree(worker_dir, ignore_errors=True)
        suppressed = getattr(ctx, "suppressed_workers", None)
        idle = getattr(ctx, "idle_stopped", None)
        active = getattr(ctx, "active_per_account", None)
        if isinstance(suppressed, set):
            suppressed.discard(aid)
        if isinstance(idle, set):
            idle.discard(aid)
        if isinstance(active, dict):
            active.pop(aid, None)
        health = getattr(ctx, "health_cache", None)
        if isinstance(health, dict):
            health.pop(aid, None)
        try:
            ctx.queue_wakeup.set()
        except Exception:  # noqa: BLE001
            pass
        return True, len(queued_ids)
    finally:
        if lock is not None:
            lock.release()


def enforce_plan_policy(ctx):
    """One sweep. Returns the number of accounts removed automatically."""
    now = time.time()
    if now - getattr(ctx, "plan_policy_at", 0.0) < PLAN_POLICY_INTERVAL_SECONDS:
        return 0
    ctx.plan_policy_at = now
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(ctx.accounts)).mappings()]

    removed = []
    canceled = 0
    for acc in rows:
        meta = plans.summary(acc)
        if not plans.free_confirmed(meta):
            continue
        did_remove, queued = _auto_remove(ctx, acc, meta)
        if did_remove:
            removed.append(
                {
                    "id": acc["id"],
                    "name": acc.get("name") or "",
                    "plan": str((meta or {}).get("plan") or "free"),
                }
            )
            canceled += queued

    if removed:
        ctx.record_audit(
            "account.auto_removed_free",
            {
                "count": len(removed),
                "account_ids": [r["id"] for r in removed],
                "plans": sorted({r["plan"] for r in removed}),
                "queued_canceled": canceled,
            },
        )
        names = "، ".join(r["name"] for r in removed if r["name"]) or f"{len(removed)} حساب"
        notices.create_notice(
            ctx,
            "free_accounts_removed",
            f"اکانت‌های فری به‌صورت خودکار حذف شدند: {names} ({len(removed)} مورد).",
            {
                "account_ids": [r["id"] for r in removed],
                "names": [r["name"] for r in removed],
                "plans": sorted({r["plan"] for r in removed}),
                "queued_canceled": canceled,
            },
        )

    with ctx.engine.connect() as conn:
        total_accounts = int(
            conn.execute(select(func.count()).select_from(ctx.accounts)).scalar_one()
        )
    usable = paid_accounts(ctx)
    if not usable and (removed or total_accounts > 0):
        # Tell the owner there is nothing usable (all accounts Free/removed or not yet
        # verified as paid). A brand-new empty panel does not need a notice on first boot;
        # the dashboard banner still shows health.no_paid_accounts.
        notices.create_notice(ctx, "no_paid_accounts", NO_PAID_MESSAGE, {"paid_accounts": 0})
    elif usable:
        # A verified paid account is usable again: close the stale "no account" notice.
        notices.resolve_kind(ctx, "no_paid_accounts")
    return len(removed)
