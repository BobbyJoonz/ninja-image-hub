"""Offline SQLite inspector. Never boots the scheduler or opens a browser."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hub import admission, plans


def attest(data, acc, count):
    directory = data / "free-grants"
    if directory.is_symlink():
        raise ValueError("Invalid grant directory")
    path = directory / (admission.fingerprint(acc) + ".json")
    if count == 0:
        path.unlink(missing_ok=True)
        return
    if not (1 <= count <= 20 and plans.account_plan_status(acc) == "free"
            and plans.free_confirmed(plans.summary(acc)) and not acc["archived_at"]
            and acc["identity_state"] in ("verified", "confirmed") and acc["identity_email"]):
        raise ValueError("Verify the Free account and its image entitlement first")
    directory.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", delete=False, dir=directory) as out:
        json.dump({"images": count, "day": datetime.now(timezone.utc).date().isoformat()}, out)
    os.replace(out.name, path)
    if admission.free_limit(SimpleNamespace(DATA=data), acc) != count:
        path.unlink(missing_ok=True)
        raise ValueError("No current verified signed-in session or Free disabled")


def evidence(data, db, row):
    files = []
    gallery = data / "gallery"
    for r in db.execute("SELECT * FROM job_images WHERE job_id=? ORDER BY position", (row["id"],)):
        name = r["image_file"] or ""
        path = gallery / name
        state = "unverified"
        if (name and name == Path(name).name and not path.is_symlink()
                and not gallery.is_symlink() and path.is_file() and r["image_sha256"]):
            try:
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                state = "matched" if digest == r["image_sha256"] else "mismatch"
            except OSError:
                state = "unreadable"
        files.append({"position": r["position"], "digest": state})
    return {"job": row["id"], "account": row["account_id"], "expected": row["n"],
            "status": row["status"], "has_conversation": bool(row["conversation_id"]),
            "files": files, "action": "manual_review" if row["status"] == "unknown" else "inspect"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Local folder containing hub.db")
    parser.add_argument("--account")
    parser.add_argument("--attest-free-images", type=int, choices=range(21),
                        help="After confirming Free image access, set today's UTC budget (0 revokes)")
    args = parser.parse_args()
    data = args.data.resolve(strict=True)
    with sqlite3.connect((data / "hub.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        if args.attest_free_images is not None:
            acc = db.execute("SELECT * FROM accounts WHERE id=?", (args.account,)).fetchone()
            if acc is None:
                parser.error("Provide a valid --account")
            attest(data, dict(acc), args.attest_free_images)
            print("Local allowance saved. No generation submitted.")
            return
        for r in db.execute("SELECT * FROM jobs WHERE (status='unknown' AND resolved_at IS NULL) "
                            "OR status='partial' ORDER BY created_at"):
            print(json.dumps(evidence(data, db, r)))


if __name__ == "__main__":
    main()
