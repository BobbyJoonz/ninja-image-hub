"""VPS operator CLI for one explicitly selected Qwen or Gemini web task. No public socket."""
import argparse
import base64
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess as sp
import sys
import uuid

from scripts.provider_login import unit

ROOT = Path(__file__).resolve().parents[1]
DATA = Path("/var/lib/ninja-image-hub/data")


def provider_name(provider):
    if provider not in ("qwen", "gemini"):
        raise ValueError("unsupported_provider")
    return provider


RATIOS = {"1:1", "4:5", "5:4", "4:3", "3:4", "16:9", "9:16", "3:2", "2:3"}


def read_task(db, tid, provider="qwen", data=DATA):
    row = db.execute(
        "SELECT id, prompt, aspect_ratio, reference, status FROM provider_handoffs "
        "WHERE provider=? AND id=?", (provider_name(provider), tid)
    ).fetchone()
    if not row or row["status"] != "waiting":
        raise ValueError("not_waiting")
    if row["aspect_ratio"] not in RATIOS:
        raise ValueError("unsupported_task")
    result = dict(row)
    if row["reference"] is not None:
        from hub.uploads import probe_image
        sha = row["reference"]
        if not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("invalid_reference")
        path = data / "provider-deliveries" / sha
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
            raise ValueError("missing_reference")
        with path.open("rb") as source:
            bits = source.read(20 * 1024**2 + 1)
        if len(bits) > 20 * 1024**2 or hashlib.sha256(bits).hexdigest() != sha:
            raise ValueError("invalid_reference")
        info = probe_image(bits)
        result["attachment"] = dict(mime=info["mime"], payload=base64.b64encode(bits).decode())
    return result


def selected(tid, provider="qwen"):
    import sqlite3
    db = sqlite3.connect((DATA / "hub.db").as_uri() + "?mode=ro", uri=True, timeout=15)
    try:
        db.row_factory = sqlite3.Row
        item = read_task(db, tid, provider, DATA)
        part = db.execute(
            "SELECT h.language,p.position FROM provider_handoffs h "
            "LEFT JOIN provider_parts p ON h.id=p.task_id WHERE h.id=? AND h.status='waiting'",
            (tid,)
        ).fetchone()
        if not part:
            raise ValueError("task_changed")
        item.update(language=part["language"], position=part["position"])
        return item
    finally:
        db.close()


def worker_cmd(provider="qwen"):
    args = unit(provider_name(provider), "unused")
    return args[:args.index("/usr/bin/python3")] + [
        "/usr/bin/flock", "-n", f"/var/lib/nih-desk-{provider}/.desktop.lock",
        "/usr/bin/xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp",
        "/usr/local/bin/node", str(ROOT / "scripts/qwen/worker.mjs"), provider,
    ]


def verified(reply):
    prefix, sha, payload = reply.strip().split(b" ", 2)
    if prefix != b"image" or len(payload) > 28 * 1024**2:
        raise ValueError("invalid_reply")
    bits = base64.b64decode(payload, validate=True)
    if not 0 < len(bits) <= 20 * 1024**2 or hashlib.sha256(bits).hexdigest().encode() != sha:
        raise ValueError("invalid_image")
    return bits


def run(tid, provider="qwen"):
    provider_name(provider)
    if os.getuid() != 0:
        raise RuntimeError("operator_only")
    reader = ["runuser", "-u", "ninja-image", "--", str(ROOT / ".venv/bin/python"),
              "-B", "-m"]
    request = b'{"probe":true}' if not tid else sp.check_output(
        reader + ["scripts.qwen_gateway", "--provider", provider, "--read", tid], cwd=ROOT, timeout=25
    )
    result = sp.run(worker_cmd(provider), input=request, stdout=sp.PIPE, timeout=480)
    reply = result.stdout.strip()
    if result.returncode or not tid:
        allowed = {b"login_required", b"session_unverified", b"challenge", b"rate_limited",
                   b"origin_changed", b"input_missing", b"not_fresh", b"existing_draft",
                   b"unknown", b"unsupported_task", b"conflict", b"reference_failed", b"worker_error"}
        if not result.returncode and not tid and reply == b"session_ready":
            print("session_ready")
            return
        print(reply.decode() if reply in allowed else "busy_or_unknown")
        raise SystemExit(1)
    bits = verified(reply)
    receipt = json.loads(sp.check_output(
        reader + ["scripts.desk_inbox", provider, tid], input=bits, cwd=ROOT, timeout=90
    ))
    if (receipt["id"] != tid or receipt["status"] != "review"
            or receipt["sha256"] != hashlib.sha256(bits).hexdigest()):
        raise RuntimeError("receipt_mismatch")
    print(json.dumps(receipt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("qwen", "gemini"), default="qwen")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--probe", action="store_true")
    mode.add_argument("--read", type=uuid.UUID, help=argparse.SUPPRESS)
    mode.add_argument("--task", type=uuid.UUID, help="One authorized image job")
    args = parser.parse_args()
    if args.read:
        if not os.getuid():
            raise SystemExit("use the hub service identity")
        print(json.dumps(selected(str(args.read), args.provider)))
    else:
        run(str(args.task) if args.task else None, args.provider)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sp.SubprocessError):
        sys.exit("No receipt. Check the same task before any further action.")
