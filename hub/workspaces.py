"""Multi-workspace accounts: discover every workspace at login and keep only paid ones.

Live evidence (2026-12-18, one ChatGPT login): after TOTP the chooser at
``auth.openai.com/workspace`` listed two workspaces —

* ``Không gian làm việc của GDC`` (button ``name="workspace_id"`` value
  ``ae73f19f-…``) — its Settings -> Account page shows **Business** (paid);
* ``H Personal account HCY`` (value ``7dc061e0-…``) — Settings shows **Plus** (paid).

The personal entitlement endpoint reports guest/Free in both cases, so each workspace's
plan is read from its own Settings page after switching the ``_account`` cookie to that
workspace's chooser id. The gateway auto-login helper records the chooser entries and
scans every workspace's Settings text into ``gateway/auth/workspaces.json`` (see
``hub/patches/workspace_choose.js``).

Policy (user rule): only PAID workspaces may be added/used. If the personal workspace is
Free it is skipped — and the existing automatic Free removal applies to its own account
row — while a paid Business workspace gets its own account row. A row per workspace gives
each paid workspace its own session/worker/port, so images can be generated from all of
them. This module parses the scan and creates the missing paid-workspace sibling rows,
cloning the source account's DPAPI-sealed auto-login credentials (never logged).
"""

import json
import os
import re
import secrets
import shutil
import sys
import uuid

from sqlalchemy import update

from . import accounts, plans

WORKSPACE_SCAN_FILENAME = "workspaces.json"
WORKSPACE_SESSIONS_DIR = "workspaces"
KINDS = ("personal", "business")


def scan_path(ctx, account_id):
    return (
        ctx.DATA
        / "accounts"
        / str(account_id)
        / "gateway"
        / "auth"
        / WORKSPACE_SCAN_FILENAME
    )


def read_scan(ctx, account_id):
    """The latest login-time workspace scan for an account, or None."""
    path = scan_path(ctx, account_id)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None



def _session_key(target):
    key = accounts.workspace_key(target)
    return re.sub(r"[^A-Za-z0-9_-]", "_", key)[:80] or "workspace"


def workspace_session_path(ctx, account_id, target):
    """Private per-workspace session snapshot written by one login's workspace scan."""
    return (
        ctx.DATA
        / "accounts"
        / str(account_id)
        / "gateway"
        / "auth"
        / WORKSPACE_SESSIONS_DIR
        / (_session_key(target) + ".json")
    )


def _read_paid_snapshot(ctx, source_account_id, info):
    """A saved storage state for a Settings-confirmed paid workspace, or None.

    Validation is deliberately strict: only a JSON storage state whose ``_account`` cookie
    is the workspace target (personal -> its chooser UUID or "personal", business -> its
    UUID) is accepted. A Free/unknown or malformed snapshot is never used.
    """
    if not info.get("paid"):
        return None
    key = accounts.workspace_key(info.get("target"))
    path = workspace_session_path(ctx, source_account_id, info.get("target"))
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("cookies"), list):
        return None
    if key == "personal":
        expected = {"personal", str(info.get("id") or "")}
        expected.discard("")
    else:
        expected = {str(info.get("target") or "")}
        expected.discard("")
    if not expected or not any(
        isinstance(cookie, dict)
        and cookie.get("name") == "_account"
        and str(cookie.get("value")) in expected
        for cookie in data["cookies"]
    ):
        return None
    return data


def _prune_session_snapshots(ctx, source_account_id, paid_targets):
    """Keep snapshots only for paid workspaces; remove Free/unknown/stale files."""
    snap_dir = (
        ctx.DATA
        / "accounts"
        / str(source_account_id)
        / "gateway"
        / "auth"
        / WORKSPACE_SESSIONS_DIR
    )
    if not snap_dir.is_dir():
        return
    keep = {_session_key(target) for target in paid_targets}
    try:
        entries = list(snap_dir.iterdir())
    except OSError:
        return
    for path in entries:
        if path.is_file() and path.suffix == ".json" and path.stem not in keep:
            try:
                path.unlink()
            except OSError:
                pass


def _install_session_snapshot(ctx, account_id, snapshot):
    """Atomically install a validated storage state as an account's saved session."""
    temporary = None
    try:
        auth_dir = ctx.DATA / "accounts" / str(account_id) / "gateway" / "auth"
        auth_dir.mkdir(parents=True, exist_ok=True)
        accounts._restrict_file_permissions(auth_dir, directory=True)
        target = auth_dir / "session.json"
        temporary = auth_dir / ".session.snapshot.tmp"
        temporary.write_text(
            json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        accounts._restrict_file_permissions(temporary)
        os.replace(temporary, target)
        accounts._restrict_file_permissions(target)
        return True
    except Exception as exc:  # noqa: BLE001 - snapshot is an optimization, auto-login stays
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        print(
            f"[workspaces] session snapshot install skipped ({type(exc).__name__})",
            file=sys.stderr,
        )
        return False

def classify_entry(entry):
    """Normalise one scanned workspace: plan verdict from its own Settings page."""
    entry = entry if isinstance(entry, dict) else {}
    kind = str(entry.get("kind") or "").strip().lower()
    if kind not in KINDS:
        kind = "business"
    wid = str(entry.get("id") or "").strip()
    page = {
        "workspaceId": entry.get("workspaceId")
        or ("personal" if kind == "personal" else wid),
        "url": str(entry.get("url") or ""),
        "title": str(entry.get("title") or ""),
        "text": str(entry.get("text") or ""),
    }
    parsed = plans.parse_settings({"page": page}) if page["text"] else None
    plan_name = str((parsed or {}).get("plan") or "unknown").lower()
    status = plans.plan_status({"plan": plan_name}) if parsed else "unknown"
    name = str(entry.get("name") or entry.get("title") or "").strip()[:160]
    if not name:
        name = "Personal workspace" if kind == "personal" else "Workspace"
    return {
        "id": wid,
        "name": name,
        "kind": kind,
        # "personal" selects the personal chooser entry; any other workspace selects by
        # its auth.openai.com/workspace button value (UUID).
        "target": "personal" if kind == "personal" else wid,
        "plan": plan_name,
        "label": str((parsed or {}).get("label") or plan_name),
        "workspace_plan": bool((parsed or {}).get("workspace_plan")),
        "workspaceId": str(page["workspaceId"] or ""),
        "paid": status == "paid",
        "error": entry.get("error"),
    }


def summarize_scan(ctx, account_id):
    """Parsed workspace list for an account (empty when no login scan exists)."""
    data = read_scan(ctx, account_id)
    if not data:
        return []
    out = []
    for entry in data.get("plans") or data.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        info = classify_entry(entry)
        if info["id"] or info["target"] == "personal":
            out.append(info)
    return out


def _unique_name(ctx, base):
    base = (base or "Workspace")[:80]
    used = {
        (row.get("name") or "").strip().casefold()
        for row in accounts._accounts_snapshot(ctx)
    }
    if base.casefold() not in used:
        return base
    for n in range(2, 100):
        suffix = f" ({n})"
        candidate = (base[: 80 - len(suffix)] + suffix).strip()
        if candidate.casefold() not in used:
            return candidate
    return base


def _match_source(src, infos, data):
    """Which scanned workspace is the source account's own current workspace?"""
    src_key = accounts.workspace_key(src)
    meta = plans.summary(src) or {}
    identity = str(src.get("identity_workspace") or "").strip()
    meta_ws = str(meta.get("workspace_id") or "").strip()
    selected = str((data or {}).get("selected") or "").strip()
    for info in infos:
        targets = {info["target"], info["id"], info["workspaceId"]}
        targets.discard("")
        if src_key in targets and src_key != "personal":
            return info
    for info in infos:
        if info["kind"] == "personal" and src_key == "personal":
            return info
    for info in infos:
        if (identity and identity in {info["id"], info["workspaceId"]}) or (
            meta_ws and meta_ws in {info["id"], info["workspaceId"]}
        ):
            return info
    if selected:
        for info in infos:
            if info["id"] == selected:
                return info
    return None


def _source_emails(ctx, row):
    return {str(e).strip().casefold() for e in accounts._claimed_emails(ctx, row) if e}


def sync_workspace_accounts(ctx, source_account_id):
    """Add missing PAID workspace rows for a login from its login-time workspace scan.

    Returns the ids of newly created workspace accounts. Idempotent: existing rows for the
    same e-mail + workspace (including the source's own workspace) are not duplicated.
    Free/unknown workspaces are never added. Fail-open: callers wrap this; any unexpected
    data is skipped rather than breaking plan persistence.
    """
    source = ctx.query_account(source_account_id)
    if not source or source.get("archived_at"):
        return []
    data = read_scan(ctx, source_account_id)
    if not data:
        return []
    infos = []
    for entry in data.get("plans") or []:
        if not isinstance(entry, dict):
            continue
        info = classify_entry(entry)
        if info["id"] or info["target"] == "personal":
            infos.append(info)
    if not infos:
        return []

    # Record the source row's own workspace metadata (legacy rows start with "").
    own = _match_source(source, infos, data)
    if own is not None:
        new_target = own["target"]
        with ctx.engine.begin() as conn:
            conn.execute(
                update(ctx.accounts)
                .where(ctx.accounts.c.id == source_account_id)
                .values(
                    workspace_id=new_target,
                    workspace_name=own["name"][:160],
                    workspace_kind=own["kind"][:16],
                )
            )
        source = ctx.query_account(source_account_id) or source

    creds = accounts.read_auto_login(ctx, source_account_id)
    if not creds or not creds.get("email") or not creds.get("password"):
        # No auto-login credentials: a sibling could not sign in by itself.
        return []
    email = str(creds["email"]).strip().casefold()

    existing_workspaces = set()
    existing_accounts = {}
    for row in accounts._accounts_snapshot(ctx):
        if email in _source_emails(ctx, row):
            row_key = accounts.workspace_key(row)
            existing_workspaces.add(row_key)
            existing_accounts.setdefault(row_key, []).append(row)
    source_key = accounts.workspace_key(source)
    existing_workspaces.add(source_key)
    existing_accounts.setdefault(source_key, []).append(source)

    paid_targets = [info["target"] for info in infos if info["paid"]]
    # Defense in depth: the gateway helper only writes paid snapshots, and Hub also
    # deletes any Free/unknown/stale snapshot before using the scan.
    _prune_session_snapshots(ctx, source_account_id, paid_targets)

    created = []
    for info in infos:
        if not info["paid"]:
            # Only paid workspaces are added/used; a Free personal workspace is skipped
            # (and its own source row is auto-removed by the Free plan policy).
            continue
        key = accounts.workspace_key(info["target"])
        snapshot = _read_paid_snapshot(ctx, source_account_id, info)
        if key in existing_workspaces:
            # An existing row without a session (e.g. removed with the old session) can
            # take the snapshot from this one login instead of running a second login.
            if snapshot is not None:
                for existing in existing_accounts.get(key, []):
                    if existing.get("archived_at"):
                        continue
                    eid = existing["id"]
                    session_file = (
                        ctx.DATA
                        / "accounts"
                        / str(eid)
                        / "gateway"
                        / "auth"
                        / "session.json"
                    )
                    proc = getattr(ctx, "processes", {}).get(eid)
                    running = (
                        proc is not None
                        and getattr(proc, "poll", lambda: 1)() is None
                    )
                    if not session_file.exists() and not running:
                        _install_session_snapshot(ctx, eid, snapshot)
            continue
        aid = str(uuid.uuid4())
        base_name = f"{source.get('name') or 'Account'} · {info['name']}"
        name = _unique_name(ctx, base_name)
        acc = {
            "id": aid,
            "name": name,
            "email_label": source.get("email_label") or "",
            "workspace_id": info["target"],
            "workspace_name": info["name"][:160],
            "workspace_kind": info["kind"][:16],
            "port": ctx.allocate_port(),
            "api_secret": secrets.token_urlsafe(38),
            "autostart": int(source.get("autostart") or 0),
            "archived_at": None,
            "plan_label": "unknown",
            "plan_checked_at": None,
            "created_at": ctx.now(),
            "parallel_limit": source.get("parallel_limit") or 2,
            "cooldown_until": None,
            "dispatch_enabled": source.get("dispatch_enabled", 1),
            "project_url": "",
        }
        folder = ctx.DATA / "accounts" / aid
        try:
            # Write the cloned credentials first, then insert the row: a failure while
            # storing credentials must never leave an account row that looks usable but
            # can never auto-login (and that a later scan would skip as "existing").
            folder.mkdir(parents=True, exist_ok=True)
            accounts._restrict_file_permissions(folder, directory=True)
            accounts.store_auto_login(ctx, aid, creds)
            if snapshot is not None:
                _install_session_snapshot(ctx, aid, snapshot)
            with ctx.engine.begin() as conn:
                conn.execute(ctx.accounts.insert().values(**acc))
        except Exception as exc:  # noqa: BLE001 - one workspace failure must not abort the rest
            print(
                f"[workspaces] skipping workspace {str(info.get('name') or '?')[:80]}: "
                f"{type(exc).__name__}",
                file=sys.stderr,
            )
            try:
                shutil.rmtree(folder, ignore_errors=True)
            except Exception:  # noqa: BLE001 - cleanup is best-effort
                pass
            continue
        existing_workspaces.add(key)
        created.append(aid)
        ctx.record_audit(
            "account.workspace_added",
            {
                "source_account_id": source_account_id,
                "account_id": aid,
                "workspace": info["name"][:120],
                "kind": info["kind"],
                "plan": info["plan"],
                "session_snapshot": snapshot is not None,
            },
        )
        if acc["autostart"] and ctx.runtime_installed():
            try:
                ctx.start_worker_async(acc)
            except Exception:  # noqa: BLE001 - supervisor retries next tick
                pass
    return created
