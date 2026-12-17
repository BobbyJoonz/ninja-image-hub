"""ChatGPT plan and subscription awareness.

ChatGPT's own account-check payload (fetched from inside the signed-in worker browser)
contains the authoritative plan: plan_type, plan_display_name, subscription_plan,
has_active_subscription, expires_at / renews_at / cancels_at, will_renew and whether the
account ever paid. This module normalises that into a small, cacheable summary.
"""
import json
import re
from datetime import datetime, timedelta, timezone

PLAN_MATCHERS = (
    ("pro", ("pro",)),
    ("team", ("team", "business", "enterprise")),
    ("plus", ("plus",)),
    ("free", ("guest", "free")),
)

# Only a confirmed paid plan may dispatch or stay in the panel. "Free" accounts (including
# accounts that were previously Plus and are now Free/Guest) are removed automatically.
PAID_PLANS = frozenset({"plus", "pro", "team", "business", "enterprise"})
FREE_PLANS = frozenset({"free", "guest"})

# A paid snapshot older than this is not trusted for dispatch: the account may have
# downgraded since. Running workers are refreshed every 6h and every session connect
# triggers a signed-in plan probe, so a live account stays fresh; a stopped account whose
# snapshot is older than this waits for a fresh signed-in plan check instead of generating
# on stale data (and a stale Free reading is never used to auto-remove an account that may
# have been upgraded since).
PLAN_MAX_AGE_SECONDS = 24 * 60 * 60


def _parse_dt(value):
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _days_left(end):
    if end is None:
        return None
    delta = end - datetime.now(timezone.utc)
    return max(0, delta.days + (1 if delta.seconds else 0))


def _plan_name(subscription_plan, plan_type, display):
    blob = " ".join(x for x in (subscription_plan, plan_type) if x).lower()
    for name, needles in PLAN_MATCHERS:
        if any(needle in blob for needle in needles):
            return name
    return (display or "unknown").strip().lower() or "unknown"


def parse_entitlement(payload):
    """Normalise the raw `/login/plan` payload; safe with partial/absent data."""
    payload = payload or {}
    check = ((payload.get("check") or {}).get("body") or {})
    accounts = check.get("accounts") or {}
    entry = {}
    if isinstance(accounts, dict):
        candidates = [v for v in accounts.values() if isinstance(v, dict)]
        default = accounts.get("default")
        personal = next(
            (
                v
                for v in candidates
                if str(((v.get("account") or {}).get("structure")) or "").lower()
                == "personal"
            ),
            None,
        )
        candidate = (
            default
            if isinstance(default, dict)
            else (personal or (candidates[0] if candidates else {}))
        )
        entry = candidate

    entitlement = entry.get("entitlement") or {}
    account = entry.get("account") or {}
    last = entry.get("last_active_subscription") or {}

    # A logged-out page still answers `/accounts/check` with a guest entitlement. That
    # must never be recorded as "the account is Free" (it would auto-remove a paid account
    # before its session exists). Signed-in proof comes from /api/auth/session's user or a
    # real /backend-api/me e-mail.
    session_raw = payload.get("session") if isinstance(payload.get("session"), dict) else {}
    user_raw = session_raw.get("user") if isinstance(session_raw.get("user"), dict) else {}
    me_raw = (payload.get("me") or {}).get("body") if isinstance(payload.get("me"), dict) else {}
    me_raw = me_raw if isinstance(me_raw, dict) else {}
    signed_in = bool(
        int(session_raw.get("status") or 0) == 200
        and (str(user_raw.get("id") or "").strip() or str(user_raw.get("email") or "").strip())
    ) or bool(str(me_raw.get("email") or "").strip())

    plan_type = str(account.get("plan_type") or "").strip()
    subscription = str(entitlement.get("subscription_plan") or "").strip()
    display = str(account.get("plan_display_name") or "").strip()

    active = bool(entitlement.get("has_active_subscription"))
    expires = _parse_dt(entitlement.get("expires_at"))
    renews = _parse_dt(entitlement.get("renews_at"))
    cancels = _parse_dt(entitlement.get("cancels_at"))
    end = expires or cancels
    plan = _plan_name(subscription, plan_type, display)

    return {
        "plan": plan,
        "label": display or plan,
        "active": active,
        "is_free": plan in ("free", "guest") or not active,
        "plan_type": plan_type or None,
        "subscription_plan": subscription or None,
        "renews_at": renews.isoformat() if renews else None,
        "expires_at": expires.isoformat() if expires else None,
        "cancels_at": cancels.isoformat() if cancels else None,
        "ends_at": end.isoformat() if end else None,
        "days_left": _days_left(end),
        "will_renew": bool(last.get("will_renew")),
        "previously_paid": bool(account.get("has_previously_paid_subscription")),
        "signed_in": signed_in,
        "structure": str(account.get("structure") or "").strip().lower() or None,
        "session_expires": (payload.get("session") or {}).get("expires"),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "source": "chatgpt-account-entitlement",
    }


def summary(account):
    """Cached summary from the account row, with days_left recomputed for today."""
    raw = (account or {}).get("plan_meta")
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    data["days_left"] = _days_left(_parse_dt(data.get("ends_at")))
    return data

PLAN_RANK = {
    "unknown": -1,
    "free": 0,
    "guest": 0,
    "plus": 1,
    "pro": 2,
    "business": 3,
    "team": 3,
    "enterprise": 4,
}

SETTINGS_PLAN_WORDS = (
    ("enterprise", "enterprise"),
    ("business", "business"),
    ("team", "team"),
    ("pro", "pro"),
    ("plus", "plus"),
    ("free", "free"),
    ("guest", "free"),
)


def parse_settings(payload):
    """Read the plan from ChatGPT's Settings -> Account page text.

    Workspace members see the workspace plan here (e.g. Business) even when the
    per-account entitlement endpoint still reports the personal Free plan.
    """
    texts = []
    workspace_id = None
    if isinstance(payload, dict):
        for value in payload.values():
            if not isinstance(value, dict):
                continue
            if value.get("workspaceId"):
                workspace_id = value["workspaceId"]
            if value.get("text"):
                texts.append(str(value["text"]))
    joined = "\n".join(texts)
    if not joined.strip():
        return None
    email_match = re.search(r"Email\s*\n\s*([^\s@]+@[^\s@]+)", joined, re.IGNORECASE)
    if email_match:
        email = email_match.group(1).strip()
    else:
        fallback_email = re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", joined)
        email = fallback_email.group(0).strip() if fallback_email else None
    # Current Settings -> Account layout (2026-12): "Plan\n<one-line description>\nPlus".
    # The old regex only allowed non-word characters between "Plan" and the value, so the
    # description line made the workspace plan unreadable and every plan probe failed.
    match = re.search(
        r"\bPlan\b[\s\S]{0,160}?\b(Enterprise|Business|Team|Pro|Plus|Free|Guest)\b",
        joined,
        re.IGNORECASE,
    )
    if not match:
        return None
    word = match.group(1).lower()
    plan = next((key for needle, key in SETTINGS_PLAN_WORDS if needle == word), "unknown")
    return {
        "plan": plan,
        "label": match.group(1).title(),
        "source": "chatgpt-settings-page",
        "workspace_id": workspace_id,
        "workspace_plan": plan in ("business", "team", "enterprise"),
        "email": email,
        "checked_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(),
    }


def _rank(plan):
    return PLAN_RANK.get(str(plan or "").lower(), -1)


def needs_workspace_check(base):
    """The account API reports the personal (default) entitlement; workspaces differ."""
    return str((base or {}).get("plan") or "").lower() in ("free", "guest", "unknown")


def merge(base, detected):
    """Prefer the stronger plan; keep dates and mark the source honestly."""
    base = dict(base or {})
    detected = dict(detected or {})
    if _rank(detected.get("plan")) > _rank(base.get("plan")) or needs_workspace_check(base):
        if _rank(detected.get("plan")) >= 0:
            base.update(
                {
                    "plan": detected.get("plan"),
                    "label": detected.get("label") or detected.get("plan"),
                    "is_free": detected.get("plan") in ("free", "guest"),
                    "active": detected.get("plan") not in ("free", "guest", "unknown"),
                    "source": detected.get("source"),
                    "workspace_plan": bool(detected.get("workspace_plan")),
                    "workspace_id": detected.get("workspace_id") or base.get("workspace_id"),
                    "settings_checked_at": detected.get("checked_at"),
                    # The Settings page is the only place that shows the active workspace
                    # plan; the personal entitlement endpoint can report guest/Free for a
                    # member whose workspace is actually Plus. Only a Settings-confirmed
                    # reading may prove Free (and trigger automatic removal).
                    "settings_confirmed": True,
                }
            )
    return base


def with_workspace_id(base, workspace_id):
    if workspace_id:
        base = dict(base or {})
        base["workspace_id"] = workspace_id
    return base


def plan_status(meta) -> str:
    """Classify a cached plan summary: ``paid`` | ``free`` | ``unknown``.

    Paid requires a known paid plan and no ``is_free`` marker. Free covers Free/Guest
    (including formerly-Plus accounts that now report Free). Anything missing/unparseable
    stays unknown: unknown is never dispatched (only a confirmed paid plan may generate)
    and is never auto-removed (never delete on an unverified reading).
    """
    if isinstance(meta, str):
        meta = summary({"plan_meta": meta})
    if not isinstance(meta, dict) or not meta:
        return "unknown"
    plan = str(meta.get("plan") or "").strip().lower()
    if plan in PAID_PLANS and meta.get("is_free") is not True:
        return "paid"
    if plan in FREE_PLANS or meta.get("is_free") is True:
        return "free"
    return "unknown"


def plan_checked_time(meta):
    """Latest plan-check timestamp in a summary (``checked_at``/``settings_checked_at``)."""
    if not isinstance(meta, dict) or not meta:
        return None
    latest = None
    for key in ("checked_at", "settings_checked_at"):
        parsed = _parse_dt(meta.get(key))
        if parsed is not None and (latest is None or parsed > latest):
            latest = parsed
    return latest


def plan_is_stale(meta, max_age_seconds=None) -> bool:
    """True when a plan summary exists but its latest check is older than the TTL."""
    if not isinstance(meta, dict) or not meta:
        return False
    limit = PLAN_MAX_AGE_SECONDS if max_age_seconds is None else max_age_seconds
    checked = plan_checked_time(meta)
    if checked is None:
        return True
    return (datetime.now(timezone.utc) - checked).total_seconds() > limit


def account_plan_stale(account, max_age_seconds=None) -> bool:
    """True when the account's stored plan reading is too old to trust."""
    meta = summary(account)
    if isinstance(meta, dict) and meta:
        return plan_is_stale(meta, max_age_seconds)
    checked = _parse_dt((account or {}).get("plan_checked_at"))
    if checked is None:
        return False  # no reading at all: unknown, not stale
    limit = PLAN_MAX_AGE_SECONDS if max_age_seconds is None else max_age_seconds
    return (datetime.now(timezone.utc) - checked).total_seconds() > limit


def account_plan_status(account, max_age_seconds=None) -> str:
    """Plan status from a stored account row (``plan_meta``, else ``plan_label``).

    A stale paid/free snapshot returns ``"unknown"`` so dispatch waits for a fresh
    signed-in check. Callers that want to tell "stale" from "never verified" use
    ``account_plan_stale``.
    """
    meta = summary(account)
    if isinstance(meta, dict) and meta:
        status = plan_status(meta)
        if status != "unknown" and plan_is_stale(meta, max_age_seconds):
            return "unknown"
        return status
    label = str((account or {}).get("plan_label") or "").strip().lower()
    if label in PAID_PLANS or label in FREE_PLANS:
        checked = _parse_dt((account or {}).get("plan_checked_at"))
        limit = PLAN_MAX_AGE_SECONDS if max_age_seconds is None else max_age_seconds
        if checked is None or (datetime.now(timezone.utc) - checked).total_seconds() > limit:
            return "unknown"
        return "paid" if label in PAID_PLANS else "free"
    return "unknown"


def free_confirmed(meta, max_age_seconds=None) -> bool:
    """True only when a FRESH plan snapshot proves a signed-in Free/Guest plan.

    A logged-out probe also answers with the guest entitlement, so legacy snapshots
    (before ``signed_in`` existed) need the account-level session expiry recorded by the
    same probe. Stale readings are not proof either: an account upgraded since must never
    be auto-removed on an old Free snapshot. Most importantly, the personal entitlement
    endpoint can report guest/Free while the active workspace is Plus (live 2026-12-17),
    so Free must be confirmed by the Settings page (``settings_confirmed``); an
    entitlement-only Free reading stays blocked but is never auto-removed.
    """
    if not isinstance(meta, dict):
        return False
    if plan_status(meta) != "free":
        return False
    if plan_is_stale(meta, max_age_seconds):
        return False
    if meta.get("settings_confirmed") is not True:
        return False
    if meta.get("signed_in") is True:
        return True
    return bool(meta.get("session_expires")) and meta.get("source") in (
        "chatgpt-account-entitlement",
        "chatgpt-settings-page",
    )
