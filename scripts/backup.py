"""Back up and restore the Hub's durable state (SQLite + originals + account sessions).

    python scripts/backup.py create --dest D:\\backups                # snapshot now
    python scripts/backup.py create --dest D:\\backups --exclude-credentials
    python scripts/backup.py verify --path D:\\backups\\2026-11-06_1200
    python scripts/backup.py restore --path ... --target D:\\new-data --force

What is included: an online SQLite snapshot of ``hub.db`` (WAL-safe), ``.env`` (mode
0600), ``gallery/`` originals, and — unless ``--exclude-credentials`` is given —
per-account ``auto-login.json`` + ``gateway/auth/`` session state. What is **not**
included by default: WebP previews, temporary export ZIPs and worker logs — they are
derived/regenerable and can be huge.

The archive is sensitive and **not encrypted** by this script: by default it contains
passwords/TOTP secrets, ChatGPT session cookies and ``.env`` keys. ``create`` warns on
stderr when credentials/session state is included, lists only the files actually
included in ``backup.json``, and makes the archive owner-only (0600 files / 0700
directories on POSIX; best-effort owner-only ACL via ``icacls`` on Windows). Store it
on an encrypted, owner-only volume. ``--exclude-credentials`` skips ``auto-login.json``
and ``gateway/auth/`` (``.env`` is still copied when present); ``restore`` works from
either archive shape.

``verify`` re-hashes every file against ``backup.json``; ``restore`` refuses a non-empty
target unless ``--force`` is given and never touches the source. With ``--force`` into
an existing destination, files from an earlier backup that are not in the new manifest
stay on disk (``--exclude-credentials`` warns about stale credential files).
"""

import argparse
import getpass
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
except ImportError:  # pragma: no cover - dotenv is a runtime dependency
    pass


def data_dir():
    return Path(os.getenv("DATA_DIR", str(ROOT / "data"))).resolve()


def db_path():
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("sqlite:///"):
        return Path(url[len("sqlite:///") :]).resolve()
    return data_dir() / "hub.db"


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_sqlite(source, destination):
    """Consistent copy of a live SQLite database (WAL included) via the backup API."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
    destination_conn = sqlite3.connect(str(destination))
    try:
        source_conn.backup(destination_conn)
    finally:
        destination_conn.close()
        source_conn.close()


def is_credential_path(relative):
    """True when a data-relative path holds account credentials or session state."""
    parts = Path(relative).parts
    if len(parts) < 3 or parts[0] != "accounts":
        return False
    if parts[2] == "auto-login.json":
        return True
    return len(parts) >= 5 and parts[2] == "gateway" and parts[3] == "auth"


def collect_files(data, include_derived=False, include_credentials=True):
    """Relative paths of everything worth backing up (sorted, deterministic)."""
    files = []
    gallery = data / "gallery"
    if gallery.is_dir():
        files.extend(sorted(gallery.glob("*")))
    if include_derived:
        previews = data / "previews"
        if previews.is_dir():
            files.extend(sorted(previews.glob("*.webp")))
    accounts = data / "accounts"
    if accounts.is_dir() and include_credentials:
        for account in sorted(accounts.iterdir()):
            if not account.is_dir():
                continue
            for name in ("auto-login.json",):
                candidate = account / name
                if candidate.is_file():
                    files.append(candidate)
            auth = account / "gateway" / "auth"
            if auth.is_dir():
                files.extend(sorted(p for p in auth.rglob("*") if p.is_file()))
    return files


def _owner_only_windows_acl(root):
    """Best-effort owner-only ACL for the archive on Windows (mirrors accounts.py).

    Two passes are needed: ``(OI)(CI)F`` on a *file* is not a valid inheritance
    mask and icacls then leaves the file with an empty DACL (unreadable, even for
    its owner), so directories first get the inheritable grant and files then get
    a plain full-control grant. Both passes are ``/T`` so one call each is enough.
    """
    try:
        user = (os.getenv("USERNAME") or "").strip()
        if not user:
            try:
                user = (getpass.getuser() or "").strip()
            except Exception:
                user = ""
        if not user:
            return
        base = ["icacls", str(root), "/inheritance:r", "/grant:r"]
        subprocess.run(
            [*base, f"{user}:(OI)(CI)F", "/T"],
            capture_output=True,
            check=False,
            timeout=30,
        )
        subprocess.run(
            ["icacls", str(root), "/grant:r", f"{user}:(F)", "/T"],
            capture_output=True,
            check=False,
            timeout=30,
        )
    except Exception:
        pass


def restrict_archive_permissions(root):
    """Best-effort owner-only permissions for a finished backup archive.

    On POSIX every directory becomes 0700 and every file 0600. On Windows
    ``os.chmod`` only toggles the read-only bit, so we run ``icacls`` to remove
    inheritance and grant the current user only (the same approach as
    ``hub/accounts.py``; two passes are needed, see ``_owner_only_windows_acl``).
    This is a permission boundary, not encryption: the archive still holds
    plaintext secrets. Never raises.
    """
    try:
        if os.name == "nt":
            _owner_only_windows_acl(root)
            return
        for current, _dirs, names in os.walk(root):
            try:
                os.chmod(current, 0o700)
            except OSError:
                pass
            for name in names:
                try:
                    os.chmod(os.path.join(current, name), 0o600)
                except OSError:
                    pass
    except Exception:
        pass


def existing_credential_files(destination):
    """Credential/session files already on disk in a --force destination."""
    data = destination / "data"
    if not data.is_dir():
        return []
    return sorted(
        p.relative_to(data).as_posix()
        for p in data.rglob("*")
        if p.is_file() and is_credential_path(p.relative_to(data))
    )


SECRETS_WARNING = (
    "warning: backup contains secrets (passwords/TOTP/session cookies) and is not "
    "encrypted - store it encrypted and owner-only."
)
ENV_SECRETS_WARNING = (
    "warning: .env was copied and contains secrets; the backup is not encrypted - "
    "store it encrypted and owner-only."
)
STALE_CREDENTIALS_WARNING = (
    "warning: {count} credential/session file(s) from an earlier backup remain in "
    "this destination; they are not in the new manifest - use a fresh --dest for a "
    "credential-free archive."
)


def create(args):
    data = data_dir()
    if not data.is_dir():
        sys.exit(f"Data directory not found: {data}")
    database = db_path()
    destination = Path(args.dest).resolve()
    if destination.exists() and any(destination.iterdir()):
        if not args.force:
            sys.exit(f"{destination} is not empty; pass --force to add another backup there")
    destination.mkdir(parents=True, exist_ok=True)

    entries = []
    credential_entries = []
    include_credentials = not getattr(args, "exclude_credentials", False)
    stale_credentials = existing_credential_files(destination) if not include_credentials else []
    env_copied = False
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if database.is_file():
        target = destination / "hub.db"
        snapshot_sqlite(database, target)
        entries.append(
            {"path": "hub.db", "bytes": target.stat().st_size, "sha256": sha256_of(target)}
        )
        print(f"database snapshot: {target} ({target.stat().st_size} bytes)")
    else:
        print(f"warning: no SQLite database at {database}; skipping it")

    env_file = ROOT / ".env"
    if env_file.is_file():
        target = destination / ".env"
        shutil.copy2(env_file, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        env_copied = True
        entries.append(
            {"path": ".env", "bytes": target.stat().st_size, "sha256": sha256_of(target)}
        )
        print("secrets file copied (mode 0600)")

    for source in collect_files(
        data, include_derived=args.include_derived, include_credentials=include_credentials
    ):
        relative = source.relative_to(data)
        target = destination / "data" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        entry = {
            "path": str(Path("data") / relative).replace("\\", "/"),
            "bytes": target.stat().st_size,
            "sha256": sha256_of(target),
        }
        entries.append(entry)
        if is_credential_path(relative):
            credential_entries.append(entry["path"])
    includes_credentials = bool(credential_entries)
    total = sum(item["bytes"] for item in entries)
    if includes_credentials:
        note = (
            "Contains ChatGPT session state/credentials and .env secrets. Store encrypted "
            "and private."
        )
    elif env_copied:
        note = (
            "Created with --exclude-credentials (no auto-login.json or gateway/auth/ session "
            "state); .env is still included and contains secrets. Store encrypted and private."
        )
    else:
        note = (
            "Created with --exclude-credentials; no auto-login.json, gateway/auth/ session "
            "state or .env secrets are included."
        )
    metadata = {
        "format": 1,
        "created_at": started,
        "source_data_dir": str(data),
        "files": entries,
        "file_count": len(entries),
        "total_bytes": total,
        "includes_derived": bool(args.include_derived),
        "includes_credentials": includes_credentials,
        "excluded_credentials": not include_credentials,
        "note": note,
    }
    (destination / "backup.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    restrict_archive_permissions(destination)
    if includes_credentials:
        print(SECRETS_WARNING, file=sys.stderr)
    elif env_copied:
        print(ENV_SECRETS_WARNING, file=sys.stderr)
    if stale_credentials:
        print(STALE_CREDENTIALS_WARNING.format(count=len(stale_credentials)), file=sys.stderr)
    print(f"backup written: {destination}")
    print(f"files: {len(entries)} | bytes: {total}")
    if not include_credentials:
        print("credentials/session excluded (--exclude-credentials)")
    return 0


def verify(args):
    path = Path(args.path).resolve()
    metadata_file = path / "backup.json"
    if not metadata_file.is_file():
        sys.exit(f"{metadata_file} is missing; not a backup directory")
    metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    bad = []
    for item in metadata.get("files", []):
        target = path / item["path"]
        if not target.is_file():
            bad.append((item["path"], "missing"))
            continue
        if target.stat().st_size != item["bytes"]:
            bad.append((item["path"], "size"))
            continue
        if sha256_of(target) != item["sha256"]:
            bad.append((item["path"], "sha256"))
    if bad:
        print(f"BACKUP CORRUPT: {len(bad)} problem(s)")
        for name, why in bad[:20]:
            print(f"  {why}: {name}")
        return 1
    print(
        f"backup OK: {metadata.get('file_count')} files, "
        f"{metadata.get('total_bytes')} bytes, created {metadata.get('created_at')}"
    )
    return 0


def restore(args):
    path = Path(args.path).resolve()
    target = Path(args.target).resolve()
    metadata_file = path / "backup.json"
    if not metadata_file.is_file():
        sys.exit(f"{metadata_file} is missing; not a backup directory")
    if target == data_dir() and not args.force:
        sys.exit("Refusing to restore over the live data directory without --force")
    if target.exists() and any(target.iterdir()) and not args.force:
        sys.exit(f"{target} is not empty; stop the panel, empty it, or pass --force")
    if args.dry_run:
        print(f"would restore {metadata_file.parent} -> {target}")
        return 0
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path / "hub.db", target / "hub.db")
    if (path / ".env").is_file() and not (ROOT / ".env").exists():
        shutil.copy2(path / ".env", ROOT / ".env")
        try:
            os.chmod(ROOT / ".env", 0o600)
        except OSError:
            pass
        print("restored .env (it was missing)")
    for source in sorted((path / "data").rglob("*")) if (path / "data").is_dir() else []:
        if source.is_file():
            destination = target / source.relative_to(path / "data")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    print(f"restored into {target}. Start the panel with DATA_DIR={target}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    create_parser = sub.add_parser("create", help="write a backup directory")
    create_parser.add_argument(
        "--dest",
        default=str(ROOT / "backups" / time.strftime("%Y%m%d-%H%M%S")),
        help="destination directory (default: ./backups/<timestamp>)",
    )
    create_parser.add_argument(
        "--include-derived",
        action="store_true",
        help="also copy WebP previews (regenerable, can be large)",
    )
    create_parser.add_argument(
        "--exclude-credentials",
        action="store_true",
        help=(
            "skip per-account auto-login.json and gateway/auth/ session state "
            "(the archive still contains .env when present and is not encrypted)"
        ),
    )
    create_parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "write into a non-empty directory; files from an earlier backup that are not "
            "in the new manifest remain on disk"
        ),
    )
    create_parser.set_defaults(func=create)

    verify_parser = sub.add_parser("verify", help="re-hash a backup")
    verify_parser.add_argument("--path", required=True)
    verify_parser.set_defaults(func=verify)

    restore_parser = sub.add_parser("restore", help="restore into a directory")
    restore_parser.add_argument("--path", required=True)
    restore_parser.add_argument("--target", required=True, help="data directory to restore into")
    restore_parser.add_argument("--dry-run", action="store_true")
    restore_parser.add_argument("--force", action="store_true")
    restore_parser.set_defaults(func=restore)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
