"""Report plan changes without deleting accounts, sessions or queued work."""
import time

from sqlalchemy import select

from . import notices, plans

PLAN_POLICY_INTERVAL_SECONDS = 15
NO_PAID_MESSAGE = (
    "هیچ اکانت پولی تأییدشده‌ای فعال نیست. حساب‌های رایگان حفظ شده‌اند و برای ساخت تصویر "
    "به احراز هویت و مجوز روزانه نیاز دارند."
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


def enforce_plan_policy(ctx):
    """Legacy return value counts removals. A plan transition is never a delete."""
    now = time.time()
    if now - getattr(ctx, "plan_policy_at", 0.0) < PLAN_POLICY_INTERVAL_SECONDS:
        return 0
    ctx.plan_policy_at = now
    if paid_accounts(ctx):
        notices.resolve_kind(ctx, "no_paid_accounts")
    else:
        with ctx.engine.connect() as conn:
            exists = conn.execute(select(ctx.accounts.c.id).limit(1)).first()
        if exists:
            notices.create_notice(ctx, "no_paid_accounts", NO_PAID_MESSAGE, {"paid_accounts": 0})
    return 0
