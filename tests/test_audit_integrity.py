"""Tests for the read-only integrity audit (scripts/audit_integrity.py)."""

import json
import uuid

from helpers import auth
from scripts import audit_integrity


def _levels(result):
    return {c["name"]: c["level"] for c in result["checks"]}


def _insert_job(ctx, account_id, **values):
    job_id = str(uuid.uuid4())
    row = {
        "id": job_id,
        "account_id": account_id,
        "prompt": "audit probe",
        "aspect_ratio": "1:1",
        "quality_preference": "best",
        "n": 1,
        "status": "completed",
        "created_at": ctx.now(),
        "started_at": ctx.now(),
        "finished_at": ctx.now(),
    }
    row.update(values)
    with ctx.engine.begin() as conn:
        conn.execute(ctx.jobs.insert().values(**row))
    return job_id


def _insert_image(ctx, job_id, image_file, position=0):
    with ctx.engine.begin() as conn:
        conn.execute(
            ctx.job_images.insert().values(
                id=str(uuid.uuid4()),
                job_id=job_id,
                position=position,
                image_file=image_file,
                stored_at=ctx.now(),
                image_format="png",
                image_bytes=8,
            )
        )


def _gallery_file(ctx, name):
    (ctx.DATA / "gallery").mkdir(parents=True, exist_ok=True)
    (ctx.DATA / "gallery" / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    return name


def test_clean_database_passes(loaded):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Audit A", "autostart": False}, headers=h).json()
    jid = _insert_job(ctx, acc["id"], image_file="clean-job-1.png")
    _gallery_file(ctx, "clean-job-1.png")
    _insert_image(ctx, jid, "clean-job-1.png")
    result = audit_integrity.audit_data_dir(ctx.DATA)
    levels = _levels(result)
    assert result["ok"] is True, result["checks"]
    assert levels["account_ports_unique"] == "PASS"
    assert levels["account_port_range"] == "PASS"
    assert levels["gallery_files_present"] == "PASS"
    assert levels["job_images_parent"] == "PASS"
    assert levels["gallery_orphans"] == "PASS"
    assert levels["unknown_unresolved"] == "PASS"
    assert levels["jobs_removed_account"] == "PASS"
    assert result["counts"]["accounts"] == 1
    assert result["counts"]["jobs"] == 1


def test_dangling_removed_account_is_a_warning_not_failure(loaded):
    client, ctx = loaded
    _insert_job(ctx, "00000000-0000-0000-0000-000000000000", status="completed")
    result = audit_integrity.audit_data_dir(ctx.DATA)
    assert result["ok"] is True
    levels = _levels(result)
    assert levels["jobs_removed_account"] == "WARN"
    assert result["counts"]["jobs_of_removed_accounts"] == 1


def test_missing_gallery_file_and_orphan_image_row_are_failures(loaded):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Audit B", "autostart": False}, headers=h).json()
    # A terminal job whose image_file has no gallery file and no job_images row.
    _insert_job(ctx, acc["id"], image_file="missing-on-disk.png")
    # A job_images row for a job that does not exist.
    _insert_image(ctx, str(uuid.uuid4()), _gallery_file(ctx, "orphan-row.png"))
    result = audit_integrity.audit_data_dir(ctx.DATA)
    assert result["ok"] is False
    levels = _levels(result)
    assert levels["gallery_files_present"] == "FAIL"
    assert levels["job_images_parent"] == "FAIL"
    # That orphan file is referenced by a row, so it is not counted as an orphan file.
    assert levels["gallery_orphans"] == "PASS"


def test_orphan_gallery_file_and_overlay_and_upload_warn(loaded):
    client, ctx = loaded
    _gallery_file(ctx, "unreferenced.png")
    (ctx.DATA / "overlay_originals" / "ghost-job").mkdir(parents=True)
    (ctx.DATA / "uploads" / str(uuid.uuid4())).mkdir(parents=True)
    _insert_job(ctx, "00000000-0000-0000-0000-000000000000", status="unknown")
    result = audit_integrity.audit_data_dir(ctx.DATA)
    levels = _levels(result)
    assert result["ok"] is True
    assert levels["gallery_orphans"] == "WARN"
    assert levels["overlay_originals"] == "WARN"
    assert levels["uploads_orphans"] == "WARN"
    assert levels["unknown_unresolved"] == "WARN"
    assert result["counts"]["unknown_unresolved"] == 1


def test_bad_account_port_fails(loaded):
    client, ctx = loaded
    h = auth(client)
    a = client.post("/api/accounts", json={"name": "Port A", "autostart": False}, headers=h).json()
    with ctx.engine.begin() as conn:
        conn.execute(ctx.accounts.update().where(ctx.accounts.c.id == a["id"]).values(port=1234))
    result = audit_integrity.audit_data_dir(ctx.DATA)
    assert result["ok"] is False
    assert _levels(result)["account_port_range"] == "FAIL"
    assert result["counts"]["accounts"] == 1


def test_duplicate_ports_fail_even_if_schema_did_not_enforce_it(tmp_path):
    """The real schema has UNIQUE(port); the audit still catches duplicates defensively."""
    import sqlite3

    db = tmp_path / "dup.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        """
        create table accounts(id text, name text, port integer);
        create table jobs(id text, account_id text, status text, image_file text,
                          created_at text, started_at text, resolved_at text,
                          reference_upload_id text);
        create table job_images(id text, job_id text, position integer, image_file text);
        insert into accounts values ('a1', 'One', 41000), ('a2', 'Two', 41000);
        """
    )
    conn.commit()
    conn.close()
    result = audit_integrity.audit_data_dir(tmp_path, db_path=db)
    assert result["ok"] is False
    assert _levels(result)["account_ports_unique"] == "FAIL"
    assert result["counts"]["accounts"] == 2


def test_missing_database_is_a_failure(tmp_path):
    result = audit_integrity.audit_data_dir(tmp_path)
    assert result["ok"] is False
    assert _levels(result)["database"] == "FAIL"


def test_cli_json_and_exit_codes(loaded, capsys):
    client, ctx = loaded
    result = audit_integrity.audit_data_dir(ctx.DATA)
    assert result["ok"] is True
    assert (
        audit_integrity.main(
            ["--data-dir", str(ctx.DATA), "--json", "--strict"]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["counts"]["accounts"] == 0
    # A database that does not exist -> failure -> exit 1.
    assert (
        audit_integrity.main(
            ["--data-dir", str(ctx.DATA / "nope"), "--db", str(ctx.DATA / "nope" / "hub.db")]
        )
        == 1
    )
    capsys.readouterr()
