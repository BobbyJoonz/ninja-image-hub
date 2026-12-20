import getpass
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import uuid
from urllib.parse import urlsplit
from fastapi import HTTPException
from sqlalchemy import func, select, update
from . import secure_store
from .schemas import AccountBody, AccountUpdate, AutoLoginBody, ConfirmRemove


AUTO_LOGIN_FILENAME = "auto-login.json"
PROJECT_PATH_PATTERN = re.compile(r"^/g/g-p-[A-Za-z0-9][A-Za-z0-9._-]*/project/?$")
IDENTITY_BLOCKED_STATES = ("mismatch", "workspace_changed")


def _auto_login_path(ctx, account_id):
    return ctx.DATA / "accounts" / account_id / AUTO_LOGIN_FILENAME


def _restrict_file_permissions(path, directory: bool = False) -> None:
    """Best-effort owner-only permissions for credentials and the account directory.

    On POSIX ``chmod`` 0600/0700 is enough. On Windows ``os.chmod`` only toggles the
    read-only bit, so the file would keep inheriting the account directory's ACL; there
    we run ``icacls`` (no shell, 5 s timeout) to remove inheritance and grant full
    control to the current user only. Never raises and never logs the command or its
    output: a missing/broken ``icacls`` must not stop credentials from being saved.
    The command line carries only a path, never an e-mail, password or TOTP secret.
    """
    try:
        if os.name != "nt":
            os.chmod(path, 0o700 if directory else 0o600)
            return
        user = (os.getenv("USERNAME") or "").strip()
        if not user:
            try:
                user = (getpass.getuser() or "").strip()
            except Exception:
                user = ""
        if not user:
            return
        subprocess.run(
            [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"{user}:(F)",
            ],
            capture_output=True,
            check=False,
            timeout=5,
        )
    except Exception:
        pass


def _write_auto_login_file(path, payload):
    """Atomically store credentials; DPAPI-sealed on Windows, plaintext JSON elsewhere.

    The account folder already exists and is owner-restricted by account creation /
    set_auto_login; this writes the restricted temporary file and replaces the target.
    """
    folder = path.parent
    temporary = folder / (AUTO_LOGIN_FILENAME + ".tmp")
    encoded = secure_store.encode_credentials(payload)
    temporary.write_text(json.dumps(encoded), encoding="utf-8")
    _restrict_file_permissions(temporary)
    os.replace(temporary, path)
    _restrict_file_permissions(path)


def read_auto_login(ctx, account_id):
    """Stored auto-login credentials for a worker, or None. Never log the result.

    On Windows the file is a DPAPI envelope; legacy plaintext files are migrated to the
    sealed format on read (best-effort; a read-only data dir still works). The returned
    dict is the plaintext credential payload and must only be handed to ``worker_env``.
    """
    path = _auto_login_path(ctx, account_id)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    creds = secure_store.decode_credentials(data)
    if not isinstance(creds, dict) or not creds.get("email") or not creds.get("password"):
        return None
    if not secure_store.is_protected(data):
        encoded = secure_store.encode_credentials(creds)
        if secure_store.is_protected(encoded):
            try:
                # Legacy plaintext file: upgrade in place once protection is available.
                _write_auto_login_file(path, creds)
            except OSError:
                pass
    return creds


def auto_login_status(ctx, account_id):
    if not ctx.query_account(account_id):
        raise HTTPException(404, "Account not found.")
    path = _auto_login_path(ctx, account_id)
    if not path.is_file():
        return {"configured": False, "email": None, "has_totp": False}
    data = read_auto_login(ctx, account_id)
    if not data:
        # A corrupt/hand-edited file would silently disable auto-login on the next start.
        return {
            "configured": False,
            "email": None,
            "has_totp": False,
            "error": "stored credentials are unreadable; save them again",
        }
    return {
        "configured": True,
        "email": data.get("email"),
        "has_totp": bool(data.get("totp_secret")),
    }


def set_auto_login(ctx, account_id, body: AutoLoginBody):
    """Store optional auto-login credentials for a worker (0600 file, never returned).

    The gateway signs in by itself when the session expires, so a server can survive
    multi-day operation without a human opening the remote login page. Credentials are
    kept per account in the data directory, not in the database, and are never logged.

    TOTP handling: the dialog never shows the stored secret, so an empty ``totp_secret``
    means "keep the existing secret" rather than "delete it". Only an explicit
    ``clear_totp=True`` (or a non-empty replacement, which is validated) changes it;
    otherwise saving a new password would silently wipe 2FA and break the next login.
    """
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    if acc["archived_at"]:
        raise HTTPException(409, "Restore the account before editing it.")
    email = body.email.strip()
    if "@" not in email or "\n" in email or "\r" in email:
        raise HTTPException(422, "A valid email address is required.")
    password = body.password
    if not password or "\n" in password or "\r" in password:
        raise HTTPException(422, "A single-line password is required.")
    totp = re.sub(r"\s+", "", body.totp_secret or "").upper()
    if totp and not re.fullmatch(r"[A-Z2-7]{16,64}", totp):
        raise HTTPException(
            422, "Invalid TOTP secret (base32, 16-64 characters, optional spaces)."
        )
    _ensure_unique_auto_login_email(ctx, account_id, email)
    existing = read_auto_login(ctx, account_id) or {}
    if body.clear_totp:
        stored_totp = ""
    elif totp:
        stored_totp = totp
    else:
        # Blank field = keep the secret already stored on disk (the dialog never shows
        # it). A hand-edited non-base32 value is dropped instead of being carried over.
        previous = re.sub(r"\s+", "", str(existing.get("totp_secret") or "")).upper()
        stored_totp = previous if re.fullmatch(r"[A-Z2-7]{16,64}", previous) else ""
    folder = ctx.DATA / "accounts" / account_id
    folder.mkdir(parents=True, exist_ok=True)
    _restrict_file_permissions(folder, directory=True)
    path = _auto_login_path(ctx, account_id)
    payload = {
        "email": email,
        "password": password,
        "totp_secret": stored_totp,
        "updated_at": ctx.now(),
    }
    _write_auto_login_file(path, payload)
    ctx.record_audit(
        "account.auto_login", {"account_id": account_id, "has_totp": bool(stored_totp)}
    )
    return {
        "ok": True,
        "configured": True,
        "email": email,
        "has_totp": bool(stored_totp),
    }


def clear_auto_login(ctx, account_id):
    if not ctx.query_account(account_id):
        raise HTTPException(404, "Account not found.")
    _auto_login_path(ctx, account_id).unlink(missing_ok=True)
    ctx.record_audit("account.auto_login_cleared", {"account_id": account_id})
    return {"ok": True, "configured": False, "email": None, "has_totp": False}



def overview(ctx):
    with ctx.engine.connect() as c:
        acc_count = c.execute(
            select(func.count())
            .select_from(ctx.accounts)
            .where(ctx.accounts.c.archived_at.is_(None))
        ).scalar_one()
        total_jobs = c.execute(select(func.count()).select_from(ctx.jobs)).scalar_one()
        complete = c.execute(
            select(func.count())
            .select_from(ctx.jobs)
            .where(ctx.jobs.c.status == "completed")
        ).scalar_one()
        queued = c.execute(
            select(func.count())
            .select_from(ctx.jobs)
            .where(ctx.jobs.c.status.in_(["queued", "running"]))
        ).scalar_one()
    return {
        "accounts": acc_count,
        **({"qwen": ctx.qwen_profile.snapshot()} if getattr(ctx, "qwen_profile", None) else {}),
        "jobs": total_jobs,
        "completed": complete,
        "active": queued,
        "runtime_installed": ctx.runtime_installed(),
    }


def list_accounts(ctx, include_archived: bool = True):
    stmt = select(ctx.accounts).order_by(ctx.accounts.c.created_at)
    if not include_archived:
        stmt = stmt.where(ctx.accounts.c.archived_at.is_(None))
    with ctx.engine.connect() as c:
        rows = [dict(r) for r in c.execute(stmt).mappings()]
    return list(ctx.status_pool.map(ctx.safe_account, rows))


def _clean_project_url(value):
    """Validate the optional per-account ChatGPT project URL (empty = normal chat list).

    Only a plain https://chatgpt.com/g/g-p-.../project URL is accepted: no credentials,
    port, query string or fragment. This keeps a pasted tracking/redirect URL from
    pointing the worker at another host.
    """
    url = (value or "").strip()
    if not url:
        return ""
    message = (
        "Project URL must be exactly https://chatgpt.com/g/g-p-.../project "
        "(https, host chatgpt.com, no user info, port, query or fragment). "
        "Open the project in ChatGPT and copy the address bar."
    )
    if len(url) > 500 or any(ch.isspace() for ch in url) or "\\" in url:
        raise HTTPException(422, message)
    if "?" in url or "#" in url:
        raise HTTPException(422, message)
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise HTTPException(422, message)
    if (
        parts.scheme != "https"
        or parts.hostname != "chatgpt.com"
        or parts.username is not None
        or parts.password is not None
        or port is not None
        or parts.query
        or parts.fragment
        or not PROJECT_PATH_PATTERN.fullmatch(parts.path)
    ):
        raise HTTPException(422, message)
    return url


def _expected_identity_email(ctx, acc):
    """Who should be signed in: auto-login e-mail, else a real e-mail label."""
    try:
        creds = read_auto_login(ctx, acc["id"]) or {}
    except Exception:
        creds = {}
    email = (creds.get("email") or "").strip()
    if not email:
        label = (acc.get("email_label") or "").strip()
        if "@" in label:
            email = label
    return email


def workspace_key(value):
    """Normalise a workspace target: legacy "" and "personal" are the personal workspace."""
    raw = value.get("workspace_id") if isinstance(value, dict) else value
    text = str(raw or "").strip()
    return "personal" if text in ("", "personal") else text


def _claimed_emails(ctx, acc):
    """Every e-mail address this account already claims (auto-login and e-mail label)."""
    emails = set()
    expected = _expected_identity_email(ctx, acc)
    if expected:
        emails.add(expected.casefold())
    label = (acc.get("email_label") or "").strip()
    if "@" in label:
        emails.add(label.casefold())
    return emails


def _accounts_snapshot(ctx):
    with ctx.engine.connect() as c:
        return [dict(r) for r in c.execute(select(ctx.accounts)).mappings()]


def _ensure_unique_account_fields(ctx, name, email_label, exclude_id=None, workspace_id=""):
    """Reject duplicate names and duplicate e-mails *in the same workspace* with 409.

    One ChatGPT login can legitimately back several workspace rows (personal Plus and a
    Business workspace): those rows share the same e-mail label, so e-mail uniqueness is
    scoped by workspace target; names stay globally unique.
    """
    name_key = name.strip().casefold()
    label = email_label.strip()
    label_key = label.casefold()
    scope = workspace_key(workspace_id)
    for other in _accounts_snapshot(ctx):
        if exclude_id and other["id"] == exclude_id:
            continue
        if (other.get("name") or "").strip().casefold() == name_key:
            raise HTTPException(
                409,
                f"Duplicate account name: {name.strip()!r} is already used by another account.",
            )
        if not label_key or workspace_key(other) != scope:
            continue
        if (other.get("email_label") or "").strip().casefold() == label_key:
            raise HTTPException(
                409,
                f"Duplicate e-mail label: {label!r} is already used by another account.",
            )
        if label_key in _claimed_emails(ctx, other):
            raise HTTPException(
                409,
                f"Duplicate e-mail: {label!r} is already used by another account.",
            )

def _ensure_unique_auto_login_email(ctx, account_id, email):
    """A second account must not claim the same e-mail in the same workspace.

    Workspace siblings of one login (e.g. Personal Plus + Business) share the e-mail on
    purpose; each worker logs into its own workspace target with the same credentials.
    """
    wanted = email.strip().casefold()
    target = ctx.query_account(account_id) or {}
    scope = workspace_key(target)
    for other in _accounts_snapshot(ctx):
        if other["id"] == account_id:
            continue
        if workspace_key(other) != scope:
            continue
        if wanted in _claimed_emails(ctx, other):
            raise HTTPException(
                409,
                f"Duplicate auto-login e-mail: {email.strip()!r} is already used by another account.",
            )

def _identity_state(acc, identity):
    """Compare the browser's identity with what this account is supposed to be.

    "verified" only means something when an expected e-mail is known (auto-login address
    or an e-mail label). Without one there is nothing to compare, so the state falls back
    to "unknown" (an operator-confirmed identity stays "confirmed", and a workspace change
    is still reported as "workspace_changed" so it keeps blocking dispatch).
    """
    email = (identity.get("email") or "").strip()
    workspace = (identity.get("workspace") or "").strip()
    if not email:
        return "unknown"
    expected = (acc.get("identity_expected_email") or "").strip()
    if not expected:
        expected = (acc.get("_expected_email") or "").strip()
    if not expected:
        label = (acc.get("email_label") or "").strip()
        expected = label if "@" in label else ""
    if expected and expected.lower() != email.lower():
        return "mismatch"
    previous_ws = (acc.get("identity_workspace") or "").strip()
    if previous_ws and workspace and previous_ws != workspace:
        return "workspace_changed"
    if acc.get("identity_state") == "confirmed" and email == (
        acc.get("identity_email") or ""
    ):
        return "confirmed"
    if not expected:
        return "unknown"
    return "verified"


def save_detected_plan(ctx, account_id, plan):
    """Persist the plan and the detected identity ChatGPT reports for this account."""
    payload = json.dumps(plan or {}, ensure_ascii=False, sort_keys=True)[:1900]
    checked = (plan or {}).get("checked_at")
    identity = (plan or {}).get("identity") or {}
    account = ctx.query_account(account_id)
    state = "unknown"
    identity_email = ""
    identity_workspace = ""
    identity_checked = ""
    if identity and account:
        identity_email = (identity.get("email") or "").strip()
        identity_workspace = (identity.get("workspace") or "").strip()
        identity_checked = identity.get("checked_at") or checked or ctx.now()
        account = dict(account)
        account["_expected_email"] = _expected_identity_email(ctx, account)
        state = _identity_state(account, identity)
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts)
            .where(ctx.accounts.c.id == account_id)
            .values(
                plan_label=(plan or {}).get("plan") or "unknown",
                plan_checked_at=checked,
                plan_meta=payload,
                identity_email=identity_email or (account or {}).get("identity_email") or "",
                identity_workspace=identity_workspace
                or (account or {}).get("identity_workspace")
                or "",
                identity_checked_at=identity_checked
                or (account or {}).get("identity_checked_at")
                or "",
                identity_state=state
                if identity_email
                else (account or {}).get("identity_state") or "unknown",
            )
        )
    # A multi-workspace login writes auth/workspaces.json with every workspace's plan
    # (captured by auto-login). Add/refresh sibling account rows for the PAID workspaces
    # and skip free/unknown ones. Fail-open: plan persistence must never depend on it.
    try:
        from . import workspaces

        workspaces.sync_workspace_accounts(ctx, account_id)
    except Exception as exc:  # noqa: BLE001 - optional sibling sync
        print(f"[workspaces] sync failed (ignored): {str(exc)[:200]}", file=sys.stderr)


def store_auto_login(ctx, account_id, creds):
    """Write the (already validated) auto-login credentials for a cloned workspace row."""
    folder = ctx.DATA / "accounts" / account_id
    folder.mkdir(parents=True, exist_ok=True)
    _restrict_file_permissions(folder, directory=True)
    _write_auto_login_file(folder / AUTO_LOGIN_FILENAME, creds)


def confirm_identity(ctx, account_id):
    """Operator says: yes, this is the account/workspace I intended."""
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    if not (acc.get("identity_email") or ""):
        raise HTTPException(409, "No identity detected yet — verify the account first.")
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.accounts)
            .where(ctx.accounts.c.id == account_id)
            .values(identity_state="confirmed", identity_checked_at=ctx.now())
        )
    ctx.record_audit("account.identity_confirmed", {"account_id": account_id})
    return ctx.safe_account(ctx.query_account(account_id))


def mark_identity_verified(ctx, account_id):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    plan = ctx.plan_snapshot(acc)
    if not plan:
        raise HTTPException(
            502, "Could not read the account identity from the browser yet."
        )
    ctx.save_detected_plan(account_id, plan)
    return ctx.safe_account(ctx.query_account(account_id))


def add_account(ctx, body: AccountBody):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Account name required.")
    email_label = body.email_label.strip()
    project_url = _clean_project_url(body.project_url)
    workspace_id = (body.workspace_id or "").strip()
    _ensure_unique_account_fields(
        ctx, name, email_label, workspace_id=workspace_id
    )
    aid = str(uuid.uuid4())
    acc = {
        "id": aid,
        "name": name,
        "email_label": email_label,
        "workspace_id": workspace_id,
        "workspace_name": "",
        "workspace_kind": "personal" if workspace_id in ("", "personal") else "business",
        "port": ctx.allocate_port(),
        "api_secret": secrets.token_urlsafe(38),
        "autostart": int(body.autostart),
        "archived_at": None,
        # Plan is detected from ChatGPT's own payload, never typed by the operator.
        "plan_label": "unknown",
        "plan_checked_at": None,
        "created_at": ctx.now(),
        "parallel_limit": body.parallel_limit,
        "cooldown_until": None,
        "dispatch_enabled": 1,
        "project_url": project_url,
    }
    with ctx.engine.begin() as c:
        c.execute(ctx.accounts.insert().values(**acc))
    folder = ctx.DATA / "accounts" / aid
    folder.mkdir(parents=True, exist_ok=True)
    _restrict_file_permissions(folder, directory=True)
    if acc["autostart"] and ctx.runtime_installed():
        ctx.start_worker_async(acc)
    return ctx.safe_account(acc)


def edit_account(ctx, account_id: str, body: AccountUpdate):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    if acc["archived_at"]:
        raise HTTPException(409, "Restore the account before editing.")
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Account name required.")
    email_label = body.email_label.strip()
    project_url = _clean_project_url(body.project_url)
    _ensure_unique_account_fields(
        ctx, name, email_label, exclude_id=account_id, workspace_id=acc.get("workspace_id") or ""
    )
    with ctx.engine.begin() as c:
        c.execute(
            update(ctx.accounts)
            .where(ctx.accounts.c.id == account_id)
            .values(
                name=name,
                email_label=email_label,
                autostart=int(body.autostart),
                parallel_limit=body.parallel_limit,
                project_url=project_url,
            )
        )
    return ctx.safe_account(ctx.query_account(account_id))


def start_account(ctx, account_id: str):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    if acc["archived_at"]:
        raise HTTPException(409, "Restore the account before starting it.")
    if not ctx.runtime_installed():
        raise HTTPException(
            409, "Install gateway runtime first: python scripts/prepare_gateway.py"
        )
    try:
        ctx.start_worker(acc)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    ctx.queue_wakeup.set()
    return {"ok": True}


def stop_account(ctx, account_id: str):
    with ctx.account_mutation_locks.setdefault(account_id, threading.RLock()):
        with ctx.queue_guard:
            if not ctx.query_account(account_id):
                raise HTTPException(404, "Account not found.")
            ctx.ensure_no_running_jobs(account_id)
            ctx.stop_worker(account_id)
    ctx.queue_wakeup.set()
    return {"ok": True}


def ensure_no_running_jobs(ctx, account_id):
    with ctx.engine.connect() as c:
        n = c.execute(
            select(func.count())
            .select_from(ctx.jobs)
            .where(ctx.jobs.c.account_id == account_id, ctx.jobs.c.status == "running")
        ).scalar_one()
    if n:
        raise HTTPException(
            409,
            f"{n} running job(s): cannot stop browser mid-generation. Wait for completion.",
        )


def ensure_no_active_jobs(ctx, account_id):
    with ctx.engine.connect() as c:
        n = c.execute(
            select(func.count())
            .select_from(ctx.jobs)
            .where(
                ctx.jobs.c.account_id == account_id,
                ctx.jobs.c.status.in_(["queued", "running"]),
            )
        ).scalar_one()
    if n:
        raise HTTPException(
            409, f"{n} active job(s). Wait until they finish before archiving/deleting."
        )


def account_dispatch_mode(ctx, account_id: str, mode: str):
    if mode not in ("pause", "resume"):
        raise HTTPException(422, "Expected pause or resume.")
    with ctx.account_mutation_locks.setdefault(account_id, threading.RLock()):
        acc = ctx.query_account(account_id)
        if not acc:
            raise HTTPException(404, "Account not found.")
        if acc["archived_at"]:
            raise HTTPException(409, "Archived account cannot dispatch.")
        with ctx.engine.begin() as conn:
            conn.execute(
                update(ctx.accounts)
                .where(ctx.accounts.c.id == account_id)
                .values(dispatch_enabled=int(mode == "resume"))
            )
        ctx.record_audit("account.dispatch", {"account_id": account_id, "mode": mode})
    ctx.queue_wakeup.set()
    return {
        "ok": True,
        "dispatch_enabled": bool(mode == "resume"),
        "note": "Only new jobs are affected. Running jobs continue. Cooldowns are never bypassed.",
    }


def archive_account(ctx, account_id: str):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    with ctx.account_mutation_locks.setdefault(account_id, threading.RLock()):
        with ctx.queue_guard:
            ctx.ensure_no_active_jobs(account_id)
            ctx.stop_worker(account_id)
            with ctx.engine.begin() as c:
                c.execute(
                    update(ctx.accounts)
                    .where(ctx.accounts.c.id == account_id)
                    .values(archived_at=ctx.now(), autostart=0)
                )
    return {
        "ok": True,
        "message": "Archived: worker stopped, jobs and images retained.",
    }


def restore_account(ctx, account_id: str):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    with ctx.engine.begin() as c:
        c.execute(
            update(ctx.accounts)
            .where(ctx.accounts.c.id == account_id)
            .values(archived_at=None, autostart=0)
        )
    ctx.queue_wakeup.set()
    return {
        "ok": True,
        "message": "Restored. Start the worker and verify login manually.",
    }


def permanently_remove_account(ctx, account_id: str, body: ConfirmRemove):
    acc = ctx.query_account(account_id)
    if not acc:
        raise HTTPException(404, "Account not found.")
    if not acc["archived_at"]:
        raise HTTPException(409, "Archive account first.")
    if body.confirmation != "DELETE " + acc["name"]:
        raise HTTPException(
            422, "Confirmation must exactly match DELETE <account name>."
        )
    with ctx.queue_guard:
        ctx.ensure_no_active_jobs(account_id)
        ctx.stop_worker(account_id)
    if str(uuid.UUID(account_id)) != account_id:
        raise HTTPException(422, "Invalid account ID.")
    with ctx.engine.connect() as c:
        job_ids = [
            r[0]
            for r in c.execute(
                select(ctx.jobs.c.id).where(ctx.jobs.c.account_id == account_id)
            )
        ]
        images = [
            r[0]
            for r in c.execute(
                select(ctx.job_images.c.image_file)
                .join(ctx.jobs, ctx.jobs.c.id == ctx.job_images.c.job_id)
                .where(ctx.jobs.c.account_id == account_id)
            )
        ]
        images.extend(
            (
                r[0]
                for r in c.execute(
                    select(ctx.jobs.c.image_file).where(
                        ctx.jobs.c.account_id == account_id
                    )
                )
                if r[0]
            )
        )
        uploads = [
            r[0]
            for r in c.execute(
                select(ctx.jobs.c.reference_upload_id).where(
                    ctx.jobs.c.account_id == account_id,
                    ctx.jobs.c.reference_upload_id.is_not(None),
                )
            )
        ]
    with ctx.engine.begin() as c:
        c.execute(
            ctx.job_images.delete().where(
                ctx.job_images.c.job_id.in_(
                    select(ctx.jobs.c.id).where(ctx.jobs.c.account_id == account_id)
                )
            )
        )
        c.execute(ctx.jobs.delete().where(ctx.jobs.c.account_id == account_id))
        c.execute(ctx.accounts.delete().where(ctx.accounts.c.id == account_id))
    for filename in images:
        if re.fullmatch("[a-f0-9-]{36}(?:-[0-9]{1,2})?\\.(png|jpg|webp)", filename):
            (ctx.DATA / "gallery" / filename).unlink(missing_ok=True)
    for upload_id in set(uploads):
        ctx.release_upload(upload_id)
    overlay_root = ctx.DATA / "overlay_originals"
    for job_id in job_ids:
        # Job ids are server-generated UUIDs; only a plain path segment may be removed.
        if (
            not job_id
            or job_id in (".", "..")
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", job_id)
        ):
            continue
        target = overlay_root / job_id
        if target.is_symlink() or target.is_file():
            target.unlink(missing_ok=True)
        elif target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
    worker_dir = ctx.DATA / "accounts" / account_id
    if worker_dir.exists():
        shutil.rmtree(worker_dir)
    return {
        "ok": True,
        "message": "Account, job records, gallery files and local session directory removed. This is not a secure disk wipe.",
    }


def deprecated_delete_account(ctx, account_id: str):
    raise HTTPException(
        410,
        "Use Archive from the dashboard, then Delete Forever with confirmation if needed.",
    )


def worker_logs(ctx, account_id: str):
    if not ctx.query_account(account_id):
        raise HTTPException(404, "Account not found.")
    path = ctx.DATA / "accounts" / account_id / "worker.log"
    if not path.exists():
        return {"logs": "No logs yet."}
    with path.open("rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 10000))
        text = f.read().decode("utf-8", errors="replace")
    text = re.sub("(?i)(bearer\\s+)[^\\s]+", "\\1[REDACTED]", text)
    text = re.sub(
        "(?i)(password|token|secret|cookie)\\s*[=:]\\s*[^\\s,]+", "\\1=[REDACTED]", text
    )
    return {"logs": text[-8000:]}
