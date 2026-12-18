"""Strict read-only self-test of the live panel.

Verifies the production contract end to end without mutating anything: the panel is
reachable, the gateway is installed, disk is not low, every non-archived account has a
*confirmed paid and fresh* plan (Free/Guest or stale readings are failures), no identity
is blocked, online workers are actually connected, at least one account is usable, the
owner has no open "no paid account" notice and the gallery API answers.

Usage:
  python scripts/selftest.py --password "$ADMIN_PASSWORD"
  python scripts/selftest.py --password ... --json
  set NINJA_ADMIN_PASSWORD=...   # or --password; NINJA_PANEL_URL overrides the URL

Exit code 0 only when no FAIL check is reported (warnings never fail).
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts._panel import Panel, PanelError, password_from, write_json

DEFAULT_URL = "http://127.0.0.1:8081"
IDENTITY_BLOCKED = ("mismatch", "workspace_changed")


def evaluate(health, accounts, notices=None, gallery_ok=None):
    """Pure check evaluation; returns a list of ``{level, name, detail}`` dicts."""
    checks = []

    def add(level, name, detail):
        checks.append({"level": level, "name": name, "detail": str(detail)[:300]})

    health = health or {}
    accounts = accounts or []

    ok = health.get("ok") is True
    add(
        "PASS" if ok else "FAIL",
        "panel_health",
        f"ok={ok} version={health.get('version', '?')}",
    )
    installed = health.get("gateway_installed")
    add(
        "PASS" if installed else "FAIL",
        "gateway_installed",
        "installed" if installed else "gateway runtime missing (run scripts/prepare_gateway.py)",
    )
    disk_low = bool(health.get("disk_low"))
    add(
        "FAIL" if disk_low else "PASS",
        "disk_space",
        f"free={health.get('disk_free_mb')} MB disk_low={disk_low}",
    )
    if health.get("dispatch_paused"):
        add("WARN", "dispatch_paused", "dispatch is paused by the operator; queued work waits")
    else:
        add("PASS", "dispatch_paused", "dispatch is active")

    blocked = int(health.get("accounts_identity_blocked") or 0)
    add(
        "FAIL" if blocked else "PASS",
        "identity_blocked",
        f"{blocked} identity-blocked account(s)" if blocked else "none",
    )
    stale_count = int(health.get("accounts_plan_stale") or 0)
    add(
        "FAIL" if stale_count else "PASS",
        "accounts_plan_stale",
        f"{stale_count} account plan reading(s) older than 24h"
        if stale_count
        else "all plan readings fresh",
    )

    active = [a for a in accounts if not a.get("archived_at")]
    if not active:
        add("FAIL", "accounts", "no non-archived account configured")
    else:
        add("PASS", "accounts", f"{len(active)} active account(s)")

    usable = []
    cooling = []
    now = datetime.now(timezone.utc)

    def _cooldown_until(value):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed if parsed > now else None

    for account in active:
        label = account.get("name") or str(account.get("id") or "?")[:8]
        plan_status = account.get("plan_status")
        plan_stale = bool(account.get("plan_stale"))
        if plan_status != "paid":
            add(
                "FAIL",
                f"account:{label}:plan",
                f"plan_status={plan_status!r} (must be 'paid'; Free/Guest/unknown/stale may not generate)",
            )
        elif plan_stale:
            add("FAIL", f"account:{label}:plan", "paid snapshot is stale (>24h); refresh before use")
        else:
            add(
                "PASS",
                f"account:{label}:plan",
                f"paid ({account.get('plan_label') or 'paid'}, workspace={account.get('identity_workspace') or '?'})",
            )
        identity = account.get("identity_state")
        if identity in IDENTITY_BLOCKED:
            add("FAIL", f"account:{label}:identity", f"identity_state={identity}")
        runtime = account.get("runtime")
        session = account.get("session")
        if runtime == "online":
            if session == "connected":
                add("PASS", f"account:{label}:session", "online + connected")
            else:
                hint = account.get("session_blocker_hint") or account.get("session_blocker") or ""
                add(
                    "FAIL",
                    f"account:{label}:session",
                    f"worker online but session={session} {str(hint)[:120]}".strip(),
                )
        elif runtime == "starting":
            add("WARN", f"account:{label}:runtime", "worker is starting")
        else:
            add(
                "WARN",
                f"account:{label}:runtime",
                "worker stopped (on-demand: wakes on the next queued job or login)",
            )
        cooldown = _cooldown_until(account.get("cooldown_until"))
        if cooldown is not None:
            cooling.append(label)
            add(
                "WARN",
                f"account:{label}:cooldown",
                f"provider cooldown until {cooldown.isoformat(timespec='seconds')} "
                "(dispatch waits; no automatic retry)",
            )
        if (
            plan_status == "paid"
            and not plan_stale
            and identity not in IDENTITY_BLOCKED
        ):
            usable.append(label)

    if active:
        if usable:
            add("PASS", "usable_accounts", f"{len(usable)} usable paid account(s): {', '.join(usable[:5])}")
            cooling_usable = [label for label in cooling if label in usable]
            if cooling_usable and len(cooling_usable) >= len(usable):
                add(
                    "WARN",
                    "provider_cooldown",
                    f"all {len(usable)} usable account(s) are in provider cooldown; "
                    "dispatch waits until cooldown expiry (no automatic retry)",
                )
            elif cooling_usable:
                add(
                    "WARN",
                    "provider_cooldown",
                    f"{len(cooling_usable)} of {len(usable)} usable account(s) in provider cooldown",
                )
            else:
                add("PASS", "provider_cooldown", "no usable account in provider cooldown")
        else:
            add("FAIL", "usable_accounts", "no usable paid/fresh/non-blocked account")
    if health.get("no_paid_accounts"):
        add("FAIL", "no_paid_accounts", "health reports no paid account")
    else:
        add("PASS", "no_paid_accounts", "at least one paid account is recognised")

    if notices is not None:
        open_notices = [
            n for n in (notices.get("items") or []) if not n.get("acknowledged_at")
        ]
        kinds = [n.get("kind") for n in open_notices]
        if "no_paid_accounts" in kinds:
            add("FAIL", "owner_notices", "unread 'no_paid_accounts' notice is open")
        elif open_notices:
            add("WARN", "owner_notices", f"{len(open_notices)} unread owner notice(s): {', '.join(str(k) for k in kinds)}")
        else:
            add("PASS", "owner_notices", "no unread owner notices")

    if gallery_ok is not None:
        add(
            "PASS" if gallery_ok else "FAIL",
            "gallery_api",
            "gallery answers" if gallery_ok else "gallery API failed",
        )

    queued = int(health.get("queued") or 0)
    if queued:
        add("WARN", "queue", f"{queued} queued job(s) waiting")
    else:
        add("PASS", "queue", "queue empty")
    # Resolved unknown jobs stay status="unknown" (the resolve endpoint never rewrites
    # status); operator action is only needed for still-unresolved ones.
    unknown = int(health.get("unresolved_unknown", health.get("unknown")) or 0)
    if unknown:
        add("WARN", "unknown_jobs", f"{unknown} unresolved unknown job(s) need operator reconciliation")
    else:
        add("PASS", "unknown_jobs", "no unresolved unknown jobs")
    return checks


def summarize(checks):
    failed = sum(1 for c in checks if c["level"] == "FAIL")
    warned = sum(1 for c in checks if c["level"] == "WARN")
    passed = sum(1 for c in checks if c["level"] == "PASS")
    return {
        "ok": failed == 0,
        "passed": passed,
        "warnings": warned,
        "failures": failed,
        "checks": checks,
    }


def run(base_url, password, timeout=20.0):
    with Panel(base_url, password, timeout=timeout) as panel:
        health = panel.health()
        panel.login()
        accounts = panel.get_json("/api/accounts")
        notices = panel.get_json("/api/notices")
        try:
            panel.request("GET", "/api/gallery?limit=1")
            gallery_ok = True
        except PanelError:
            gallery_ok = False
    return summarize(evaluate(health, accounts, notices, gallery_ok))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", default=os.getenv("NINJA_PANEL_URL", DEFAULT_URL))
    parser.add_argument("--password", default=None)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--json", action="store_true", help="print the JSON summary")
    args = parser.parse_args(argv)
    password = password_from(args)
    try:
        result = run(args.panel, password, args.timeout)
    except PanelError as exc:
        print(f"[FAIL] panel: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - network/parse failures are a failed self-test
        print(f"[FAIL] panel unreachable: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    if args.json:
        write_json(result)
    else:
        for item in result["checks"]:
            print(f"[{item['level']}] {item['name']}: {item['detail']}")
        print(
            f"{result['passed']} passed, {result['warnings']} warnings, "
            f"{result['failures']} failures"
        )
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
