from . import admission
import re
import httpx
from . import plans
import psutil

from .accounts import _expected_identity_email, _identity_state, read_auto_login
from .gateway_errors import blocker_guidance

from .worker_process import (  # re-exported: one import surface for the runtime/tests
    WORKER_ENV_ALLOWLIST,
    _identity_after_start,
    _kill_tree,
    _read_auto_login,
    allocate_port,
    display_mode,
    display_state,
    ensure_worker_copy,
    focus_worker_window,
    listening,
    port_available,
    process_state,
    reclaim_orphan_worker,
    runtime_installed,
    start_worker,
    start_worker_async,
    stop_worker,
    touch_account,
    upstream,
    upstream_probe,
    wake_worker_async,
    worker_command,
    worker_env,
    worker_rss_mb,
)  # noqa: F401 - re-exported for the runtime and tests

from .worker_setup import (  # noqa: F401 - re-exported for the runtime/tests
    WORKER_ENV_ALLOWLIST,
    _read_auto_login,
    display_mode,
    display_state,
    ensure_worker_copy,
    runtime_installed,
    worker_command,
    worker_env,
)

from .gateway_patches import (  # re-exported for compatibility and tests
    FAST_INSERT_MARKER,
    PATCH_MARKERS,
    _patch_fast_prompt_insert,
    _patch_image_failure_detect,
    _patch_launch_args,
    _patch_live_view,
    _patch_login_diagnostics,
    _patch_plan_probe,
    _patch_popup_follow,
    _patch_project_url,
    _patch_settings_probe,
    apply_worker_patches,
)  # noqa: F401 - re-exported for the runtime and tests



def safe_account(ctx, acc):
    account = {
        k: acc.get(k)
        for k in [
            "id",
            "name",
            "email_label",
            "workspace_id",
            "workspace_name",
            "workspace_kind",
            "autostart",
            "created_at",
            "archived_at",
            "plan_label",
            "plan_checked_at",
            "parallel_limit",
            "cooldown_until",
            "dispatch_enabled",
            "project_url",
            "plan_meta",
            "identity_email",
            "identity_workspace",
            "identity_checked_at",
            "identity_state",
        ]
    } | ctx.account_status(acc)
    account["plan"] = plans.summary(acc)
    from . import fleet
    account["capacity"] = fleet.account(ctx, acc)
    account["plan_status"] = plans.account_plan_status(acc)
    account["plan_gate"] = admission.plan_gate(ctx, acc)
    account["free_image_limit"] = admission.free_limit(ctx, acc) if account["plan_status"] == "free" else 0
    account["cooldown_state"] = admission.cooldown(acc.get("cooldown_until"))
    account["plan_stale"] = plans.account_plan_stale(acc)
    # A corrupt/hand-edited file does not configure auto-login (read_auto_login would
    # return None and the worker would start without credentials), so the card must not
    # claim it is saved just because a file exists. The dialog surfaces the error.
    account["auto_login_configured"] = read_auto_login(ctx, acc["id"]) is not None
    return account


















def _parse_metrics(text):
    """Session state plus the last login blocker, from the gateway's Prometheus output."""
    state = "unknown"
    match = re.search(
        "^gpt_web_gateway_session_valid\\s+([01])(?:\\.0)?\\s*$", text, re.M
    )
    if match:
        state = "connected" if match.group(1) == "1" else "unverified"
    blocker = None
    failures = re.findall(
        r'^gpt_web_gateway_login_failures_total\{blocker="([a-z_]+)"\}\s+([0-9.]+)\s*$',
        text,
        re.M,
    )
    for name, value in failures:
        try:
            if float(value) > 0:
                blocker = name
                break
        except ValueError:
            continue
    return {"state": state, "blocker": blocker if state != "connected" else None}


def session_snapshot(ctx, acc):
    """One /metrics call: session validity plus why the gateway considers it invalid."""
    try:
        r = httpx.get(trust_env=False, url=ctx.upstream(acc) + "/metrics", timeout=1.6)
        if r.status_code != 200:
            return {"state": "unknown", "blocker": None}
        return _parse_metrics(r.text)
    except httpx.RequestError:
        return {"state": "unknown", "blocker": None}


def session_probe(ctx, acc):
    return session_snapshot(ctx, acc)["state"]


def settings_plan(ctx, acc):
    """Read the plan from Settings -> Account (workspace plans live here)."""
    try:
        response = httpx.get(
            trust_env=False,
            url=ctx.upstream(acc) + "/login/settings",
            headers={"Authorization": f"Bearer {acc['api_secret']}"},
            timeout=45,
        )
    except httpx.RequestError:
        return None
    if response.status_code != 200:
        return None
    try:
        payload = response.json()
    except ValueError:
        return None
    return plans.parse_settings(payload)


def expected_identity(ctx, acc):
    """Who should be signed in: auto-login e-mail, else a real e-mail label."""
    return {"email": _expected_identity_email(ctx, acc)}


def identity_state_for(ctx, acc, detected_email, detected_workspace):
    """Compare the browser's identity with what this account is supposed to be.

    Single implementation shared with accounts.save_detected_plan: matching logic,
    confirmation and the "no expected e-mail => unknown" rule live in accounts.py.
    """
    account = dict(acc)
    account["_expected_email"] = _expected_identity_email(ctx, account)
    return _identity_state(
        account, {"email": detected_email, "workspace": detected_workspace}
    )


def plan_snapshot(ctx, acc):
    """Read the plan from ChatGPT through the worker (sync; run off the event loop).

    The per-account entitlement endpoint reports the *personal* plan, so a member of
    a Business/Pro workspace can look "Free" there. When that happens we ask the
    Settings page, which shows the active workspace's plan.
    """
    try:
        response = httpx.get(
            trust_env=False,
            url=ctx.upstream(acc) + "/login/plan",
            headers={"Authorization": f"Bearer {acc['api_secret']}"},
            timeout=20,
        )
    except httpx.RequestError:
        return None
    if response.status_code != 200:
        return None
    try:
        raw = response.json()
    except ValueError:
        return None
    base = plans.parse_entitlement(raw)
    if not base.get("signed_in"):
        # A logged-out page answers with the guest entitlement; never record that as the
        # account's plan (it would look like Free and auto-remove a paid account).
        return None
    # The personal entitlement endpoint can report guest/Free for a member whose active
    # workspace is Plus (live 2026-12-17). Ask the Settings page (the active workspace
    # plan) — retry once because it is the authority for a Free verdict; if it cannot be
    # read, never persist an entitlement-only Free snapshot (a transient failure there
    # must never auto-remove a paid account).
    detected = None
    for _attempt in range(2):
        detected = settings_plan(ctx, acc)
        if detected:
            break
    if detected:
        base = plans.merge(base, detected)
        base["identity"] = {
            "email": detected.get("email"),
            "workspace": detected.get("workspace_id"),
            "checked_at": detected.get("checked_at"),
        }
        return base
    if plans.plan_status(base) == "free":
        return None
    return base


def plan_snapshot_for_account(ctx, account_id):
    acc = ctx.query_account(account_id)
    if not acc:
        return None
    return plan_snapshot(ctx, acc)


def worker_display(ctx, acc):
    """The X display the worker browser runs on (Linux), for the operator's VNC access.

    Returns None on Windows/macOS or when the process is not running. x11vnc against this
    display is the only way to complete providers that need a real browser (Google SSO,
    CAPTCHA) on a headless server.
    """
    with ctx.proc_guard:
        process = ctx.processes.get(acc["id"])
    if not process or process.poll() is not None:
        return None
    try:
        return psutil.Process(process.pid).environ().get("DISPLAY") or None
    except psutil.Error:
        return None


def account_status(ctx, acc):
    if acc.get("archived_at"):
        return {
            "runtime": "archived",
            "session": "unknown",
            "memory_mb": None,
            "restart_required": False,
            "display": None,
        }
    state = ctx.process_state(acc)
    if state == "stopped":
        return {
            "runtime": "stopped",
            "session": "unknown",
            "memory_mb": None,
            "restart_required": False,
            "display": None,
        }
    launch = ctx.worker_launch_settings.get(acc["id"])
    drift = bool(
        launch
        and launch != (ctx.setting("gateway_max_tabs"), ctx.setting("max_batch_images"))
    )
    if not ctx.upstream_probe(acc):
        return {
            "runtime": "starting",
            "session": "unknown",
            "memory_mb": ctx.worker_rss_mb(acc["id"]),
            "restart_required": drift,
            "display": None,
        }
    snapshot = ctx.session_snapshot(acc)
    blocker = snapshot.get("blocker")
    status = {
        "runtime": "online",
        "session": snapshot["state"],
        "session_blocker": blocker,
        "memory_mb": ctx.worker_rss_mb(acc["id"]),
        "restart_required": drift,
        "display": worker_display(ctx, acc),
    }
    if blocker:
        status["session_blocker_hint"] = blocker_guidance(blocker)
    return status
































