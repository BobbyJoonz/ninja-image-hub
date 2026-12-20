"""Narrow SSH intake for a selected pending task. No access to the browser profile."""
import asyncio
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile

from hub import providers, uploads


def pending(db, provider):
    return [dict(row) for row in db.execute(
        "SELECT h.id,h.language,h.aspect_ratio,h.prompt,(h.reference IS NOT NULL) AS has_reference,"
        "p.batch_id,coalesce(p.position,1) AS image_index FROM provider_handoffs h "
        "LEFT JOIN provider_parts p ON h.id=p.task_id "
        "WHERE h.provider=? AND h.status='waiting' ORDER BY h.created,p.position LIMIT 80", (provider,))]


def accept(db, data, provider, task, bits):
    if str(uuid.UUID(task)) != task or not 1 <= len(bits) <= 20 * 1024**2:
        raise ValueError("Invalid input")
    cfg = dict(db.execute("SELECT key,value FROM control_settings WHERE key LIKE 'upload_max_%'"))
    ctx = SimpleNamespace(DATA=data, setting=cfg.get, record_audit=lambda *_: None)
    ctx.load_upload = lambda uid: uploads.load_upload(ctx, uid)
    row = db.execute("SELECT * FROM provider_handoffs WHERE provider=? AND id=?",
                     (provider,task)).fetchone()
    if not row or row["status"] != "waiting":
        raise ValueError("No matching waiting task")
    item = uploads.probe_image(bits)
    if row["reference"] == item["sha256"]:
        raise ValueError("Reference cannot be an output")
    file = UploadFile(io.BytesIO(bits), filename="original."+item["ext"])
    uid = asyncio.run(uploads.create_upload(ctx, [file]))["upload_id"]
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM provider_handoffs WHERE id=? AND provider=? AND status='waiting'",
                              (task,provider)).fetchone():
                raise ValueError("Task changed")
            sha, size, w, h = providers.preserve(ctx, uid, row["aspect_ratio"])
            db.execute("UPDATE provider_handoffs SET status='review',sha256=?,width=?,height=?,size=?,updated=? "
                       "WHERE id=? AND status='waiting'",
                       (sha,w,h,size,datetime.now(timezone.utc).isoformat(),task))
        return {"id":task,"sha256":sha,"width":w,"height":h,"status":"review"}
    finally:
        uploads.release_upload(ctx,uid)


def main():
    os.umask(0o077)
    data = Path("/var/lib/ninja-image-hub/data")
    provider = sys.argv[1]
    if provider not in ("gemini", "qwen"):
        raise ValueError("Invalid provider")
    db = sqlite3.connect((data/"hub.db").as_uri()+"?mode=rw", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        if len(sys.argv) == 2:
            print(json.dumps(pending(db,provider)))
        else:
            print(json.dumps(accept(db,data,provider,sys.argv[2],sys.stdin.buffer.read(20*1024**2+1))))
    finally:
        db.close()


if __name__ == "__main__":
    main()
