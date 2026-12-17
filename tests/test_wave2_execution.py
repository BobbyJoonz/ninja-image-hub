"""Wave-2 execution safety: quality skips, overlay failures and queue_full requeue.

Hermetic: no real gateway, no provider. The real runtime (SQLite + config) is built by
the shared ``loaded`` fixture; only the upstream calls in ``hub.execution`` are faked.
"""

import base64
import io
import json
from contextlib import contextmanager
from types import SimpleNamespace

from PIL import Image
from sqlalchemy import update

from helpers import auth
from hub import execution, media


def _png(color="#278c76"):
    stream = io.BytesIO()
    Image.new("RGB", (80, 60), color).save(stream, "PNG")
    return stream.getvalue()


def _b64(raw):
    return base64.b64encode(raw).decode("ascii")


def _make_account(client, headers, name):
    response = client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _queue_job(client, headers, account, **body):
    payload = {"account_id": account["id"], "prompt": "wave2 probe", **body}
    response = client.post("/api/generate", json=payload, headers=headers)
    assert response.status_code == 202, response.text
    return response.json()["id"]


def _mark_running(ctx, job_id):
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id)
            .values(status="running", started_at=ctx.now())
        )


def _prepare(loaded, monkeypatch, name):
    """Stop dispatch, create one account and wire the pre-send probe to success."""
    client, ctx = loaded
    headers = auth(client)
    ctx.stop_scheduler()
    account = _make_account(client, headers, name)
    monkeypatch.setattr(ctx, "process_state", lambda a: "running")
    monkeypatch.setattr(ctx, "upstream_probe", lambda a: True)
    return client, ctx, headers, account


def _run(ctx, client, account, job_id, prompt="wave2 probe", n=1):
    ctx.execute_job(job_id, ctx.query_account(account["id"]), prompt, "1:1", "balanced", n)
    return client.get(f"/api/jobs/{job_id}").json()


def _no_review(*args, **kwargs):
    raise AssertionError("the quality reviewer must not run when the gate is skipped")


def _fake_image_stream(raw_by_name):
    """Serve ``media.httpx.stream`` responses from memory (no network for kept URLs)."""

    class Response:
        status_code = 200

        def __init__(self, raw):
            self._raw = raw
            self.headers = {"content-length": str(len(raw))}

        def raise_for_status(self):
            pass

        def iter_bytes(self, size):
            yield self._raw

    @contextmanager
    def stream(method, url, **kwargs):
        yield Response(raw_by_name[url.rsplit("/", 1)[-1]])

    return stream


# --------------------------------------------------------------------------- quality skip


def test_quality_skip_without_conversation_handle_is_recorded(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Quality skip")
    job_id = _queue_job(client, headers, account, quality_rounds=2)
    _mark_running(ctx, job_id)
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200, headers={}, data={"data": [{"b64_json": _b64(_png())}]}
        ),
    )
    monkeypatch.setattr(execution, "request_chat", _no_review)

    job = _run(ctx, client, account, job_id)
    assert job["status"] == "completed"
    assert job["quality_verdict"] == "skipped"
    assert job["quality_score"] is None
    assert json.loads(job["quality_meta"]) == {
        "quality_loop": True,
        "error": "no conversation handle; review skipped",
    }
    assert len(job["images"]) == 1


def test_global_quality_gate_skip_without_conversation_handle_is_recorded(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Global quality skip")
    patched = client.patch("/api/control", json={"quality_gate": 2}, headers=headers)
    assert patched.status_code == 200, patched.text
    job_id = _queue_job(client, headers, account)  # quality_rounds=0, global gate on
    _mark_running(ctx, job_id)
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200, headers={}, data={"data": [{"b64_json": _b64(_png())}]}
        ),
    )
    monkeypatch.setattr(execution, "request_chat", _no_review)

    job = _run(ctx, client, account, job_id)
    assert job["status"] == "completed"
    assert job["quality_verdict"] == "skipped"
    assert job["quality_score"] is None
    assert json.loads(job["quality_meta"]) == {
        "quality_loop": True,
        "error": "no conversation handle; review skipped",
    }


def test_independent_multi_image_records_skipped_quality_gate(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Independent quality skip")
    # The API rejects independent multi-image + per-job quality_rounds (it would be
    # silently skipped). The skip must still be recorded when the GLOBAL quality gate is
    # enabled, which cannot be rejected at queue time the same way.
    job_id = _queue_job(
        client, headers, account, n=3, independent_images=True, quality_rounds=0
    )
    with ctx.engine.begin() as conn:
        conn.execute(
            update(ctx.control_settings)
            .where(ctx.control_settings.c.key == "quality_gate")
            .values(value="2")
        )
    with ctx.config_guard:
        ctx.config_cache["quality_gate"] = 2
    _mark_running(ctx, job_id)
    images = [_png(color) for color in ("#278c76", "#8c2727", "#27278c")]

    def fake_generate(url, secret, payload, n, files=None):
        return SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"b64_json": _b64(raw)} for raw in images]},
        )

    monkeypatch.setattr(execution, "request_generation", fake_generate)
    monkeypatch.setattr(execution, "request_chat", _no_review)

    job = _run(ctx, client, account, job_id, n=3)
    assert job["status"] == "completed"
    assert len(job["images"]) == 3
    assert job["quality_verdict"] == "skipped"
    assert job["quality_score"] is None
    assert json.loads(job["quality_meta"]) == {
        "quality_loop": True,
        "error": "quality review is not supported for independent multi-image turns",
    }


# --------------------------------------------------------------------------- overlay safety


def test_text_overlay_reports_download_failure_per_item(tmp_path, monkeypatch):
    ctx = SimpleNamespace(DATA=tmp_path / "data")
    raw = _png()
    body = {
        "data": [
            {"url": "http://127.0.0.1:41000/images/a.png"},
            {"url": "http://127.0.0.1:41000/images/b.png"},
            {"url": "http://127.0.0.1:41000/images/c.png"},
        ]
    }
    monkeypatch.setattr(
        execution,
        "_download_image_bytes",
        lambda url: None if url.endswith("b.png") else (raw, "image/png"),
    )
    monkeypatch.setattr(execution.typography, "render", lambda image, texts: image + b"-text")

    errors = execution._apply_text_overlay(ctx, body, ["EXACT-42"], "job-overlay-unit")

    assert len(errors) == 1
    assert "image #2" in errors[0] and "download" in errors[0]
    # Items that succeeded carry composed bytes; the failed item keeps its original URL.
    assert "b64_json" in body["data"][0] and "url" not in body["data"][0]
    assert body["data"][1] == {"url": "http://127.0.0.1:41000/images/b.png"}
    assert "b64_json" in body["data"][2]


def test_text_overlay_reports_render_exception_and_keeps_original(tmp_path, monkeypatch):
    ctx = SimpleNamespace(DATA=tmp_path / "data")
    body = {"data": [{"url": "http://127.0.0.1:41000/images/a.png"}]}
    monkeypatch.setattr(
        execution, "_download_image_bytes", lambda url: (_png(), "image/png")
    )

    def boom(image, texts):
        raise RuntimeError("font missing")

    monkeypatch.setattr(execution.typography, "render", boom)

    errors = execution._apply_text_overlay(ctx, body, ["EXACT-42"], "job-overlay-render")

    assert len(errors) == 1
    assert "image #1" in errors[0] and "render" in errors[0]
    assert body == {"data": [{"url": "http://127.0.0.1:41000/images/a.png"}]}


def test_partial_text_overlay_is_not_reported_completed(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Partial overlay")
    port = ctx.query_account(account["id"])["port"]
    prompt = "A banner with «EXACT-42»"
    job_id = _queue_job(client, headers, account, prompt=prompt, n=2, text_overlay=True)
    _mark_running(ctx, job_id)
    raw_a, raw_b, overlaid = _png("#278c76"), _png("#8c2727"), _png("#77278c")
    urls = {
        "a.png": f"http://127.0.0.1:{port}/images/a.png",
        "b.png": f"http://127.0.0.1:{port}/images/b.png",
    }
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"url": urls["a.png"]}, {"url": urls["b.png"]}]},
        ),
    )
    monkeypatch.setattr(
        execution,
        "_download_image_bytes",
        lambda url: (raw_a, "image/png") if url.endswith("a.png") else None,
    )
    monkeypatch.setattr(execution.typography, "render", lambda image, texts: overlaid)
    monkeypatch.setattr(
        media.httpx, "stream", _fake_image_stream({"a.png": raw_a, "b.png": raw_b})
    )

    job = _run(ctx, client, account, job_id, prompt=prompt, n=2)

    assert job["status"] == "partial", job
    assert "Text overlay failed for 1 of 2 images" in job["error"]
    assert "1 of 2 overlaid" in job["error"]
    assert "image #2" in job["error"]
    assert len(job["images"]) == 2  # the raw image is kept even though overlay failed


def test_total_text_overlay_failure_marks_job_failed_and_keeps_images(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Failed overlay")
    port = ctx.query_account(account["id"])["port"]
    prompt = "A banner with «EXACT-42»"
    job_id = _queue_job(client, headers, account, prompt=prompt, n=2, text_overlay=True)
    _mark_running(ctx, job_id)
    raw_a, raw_b = _png("#278c76"), _png("#8c2727")
    urls = {
        "a.png": f"http://127.0.0.1:{port}/images/a.png",
        "b.png": f"http://127.0.0.1:{port}/images/b.png",
    }
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"url": urls["a.png"]}, {"url": urls["b.png"]}]},
        ),
    )
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: None)
    monkeypatch.setattr(
        media.httpx, "stream", _fake_image_stream({"a.png": raw_a, "b.png": raw_b})
    )

    job = _run(ctx, client, account, job_id, prompt=prompt, n=2)

    assert job["status"] == "failed", job
    assert "Text overlay failed for 2 of 2 images" in job["error"]
    assert "0 of 2 overlaid" in job["error"]
    assert len(job["images"]) == 2


def test_text_overlay_render_failure_is_not_silent(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Render failure overlay")
    port = ctx.query_account(account["id"])["port"]
    prompt = "A banner with «EXACT-42»"
    job_id = _queue_job(client, headers, account, prompt=prompt, n=1, text_overlay=True)
    _mark_running(ctx, job_id)
    raw = _png()
    url = f"http://127.0.0.1:{port}/images/a.png"
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=200, headers={}, data={"data": [{"url": url}]}
        ),
    )
    monkeypatch.setattr(execution, "_download_image_bytes", lambda link: (raw, "image/png"))

    def boom(image, texts):
        raise RuntimeError("font missing")

    monkeypatch.setattr(execution.typography, "render", boom)
    monkeypatch.setattr(media.httpx, "stream", _fake_image_stream({"a.png": raw}))

    job = _run(ctx, client, account, job_id, prompt=prompt, n=1)

    assert job["status"] == "failed", job
    assert "Text overlay failed for 1 of 1 images" in job["error"]
    assert "render failed" in job["error"] and "font missing" in job["error"]
    assert len(job["images"]) == 1


def test_progressive_partial_text_overlay_is_partial(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Progressive overlay")
    port = ctx.query_account(account["id"])["port"]
    prompt = "A banner with «EXACT-42»"
    job_id = _queue_job(
        client,
        headers,
        account,
        prompt=prompt,
        n=2,
        independent_images=True,
        text_overlay=True,
    )
    _mark_running(ctx, job_id)
    raw_a, raw_b, overlaid = _png("#278c76"), _png("#8c2727"), _png("#77278c")
    urls = {
        "a.png": f"http://127.0.0.1:{port}/images/a.png",
        "b.png": f"http://127.0.0.1:{port}/images/b.png",
    }

    def fake_generate(url, secret, payload, n, files=None):
        return SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"url": urls["a.png"]}, {"url": urls["b.png"]}]},
        )

    monkeypatch.setattr(execution, "request_generation", fake_generate)
    monkeypatch.setattr(
        execution,
        "_download_image_bytes",
        lambda url: (raw_a, "image/png") if url.endswith("a.png") else None,
    )
    monkeypatch.setattr(execution.typography, "render", lambda image, texts: overlaid)
    monkeypatch.setattr(
        media.httpx, "stream", _fake_image_stream({"a.png": raw_a, "b.png": raw_b})
    )

    job = _run(ctx, client, account, job_id, prompt=prompt, n=2)

    assert job["status"] == "partial", job
    assert "Text overlay failed for 1 of 2 images" in job["error"]
    assert "1 of 2 overlaid" in job["error"]
    assert len(job["images"]) == 2


def test_progressive_total_text_overlay_failure_is_failed_not_partial(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Progressive failed overlay")
    port = ctx.query_account(account["id"])["port"]
    prompt = "A banner with «EXACT-42»"
    job_id = _queue_job(
        client,
        headers,
        account,
        prompt=prompt,
        n=2,
        independent_images=True,
        text_overlay=True,
    )
    _mark_running(ctx, job_id)
    raw_a, raw_b = _png("#278c76"), _png("#8c2727")
    urls = {
        "a.png": f"http://127.0.0.1:{port}/images/a.png",
        "b.png": f"http://127.0.0.1:{port}/images/b.png",
    }

    def fake_generate(url, secret, payload, n, files=None):
        return SimpleNamespace(
            status_code=200,
            headers={},
            data={"data": [{"url": urls["a.png"]}, {"url": urls["b.png"]}]},
        )

    monkeypatch.setattr(execution, "request_generation", fake_generate)
    monkeypatch.setattr(execution, "_download_image_bytes", lambda url: None)
    monkeypatch.setattr(
        media.httpx, "stream", _fake_image_stream({"a.png": raw_a, "b.png": raw_b})
    )

    job = _run(ctx, client, account, job_id, prompt=prompt, n=2)

    # The raw images stay stored, but with zero overlaid the job must not be "partial".
    assert job["status"] == "failed", job
    assert "Text overlay failed for 2 of 2 images" in job["error"]
    assert "0 of 2 overlaid" in job["error"]
    assert len(job["images"]) == 2


# --------------------------------------------------------------------------- queue_full / rate limit


def test_queue_full_429_requeues_job_without_cooldown(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Queue full normal")
    job_id = _queue_job(client, headers, account)
    _mark_running(ctx, job_id)
    cooldowns = []
    monkeypatch.setattr(
        execution,
        "_cooldown",
        lambda *a, **k: cooldowns.append(1) or "never",
    )
    monkeypatch.setattr(
        execution,
        "request_generation",
        lambda *a, **k: SimpleNamespace(
            status_code=429,
            headers={"retry-after": "5"},
            data={
                "ok": False,
                "error_kind": "queue_full",
                "error": {"message": "local pool is full"},
            },
        ),
    )

    job = _run(ctx, client, account, job_id)

    assert job["status"] == "queued", job
    assert job["started_at"] is None and job["finished_at"] is None
    assert job["error"] is None
    assert cooldowns == []  # no provider cooldown was set
    assert not (ctx.query_account(account["id"]).get("cooldown_until"))
    assert not list((ctx.DATA / "gallery").iterdir())


def test_queue_full_429_requeues_progressive_job_without_cooldown(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Queue full progressive")
    job_id = _queue_job(client, headers, account, n=3, independent_images=True)
    _mark_running(ctx, job_id)
    cooldowns = []
    monkeypatch.setattr(
        execution,
        "_cooldown",
        lambda *a, **k: cooldowns.append(1) or "never",
    )

    def fake_generate(url, secret, payload, n, files=None):
        return SimpleNamespace(
            status_code=429,
            headers={"retry-after": "5"},
            data={
                "ok": False,
                "error_kind": "queue_full",
                "error": {"message": "local pool is full"},
            },
        )

    monkeypatch.setattr(execution, "request_generation", fake_generate)

    job = _run(ctx, client, account, job_id, n=3)

    assert job["status"] == "queued", job
    assert job["started_at"] is None and job["finished_at"] is None
    assert job["error"] is None
    assert cooldowns == []
    assert not (ctx.query_account(account["id"]).get("cooldown_until"))
    assert not list((ctx.DATA / "gallery").iterdir())


def test_progressive_rate_limit_still_cools_down_and_marks_rate_limited(loaded, monkeypatch):
    client, ctx, headers, account = _prepare(loaded, monkeypatch, "Rate limit progressive")
    job_id = _queue_job(client, headers, account, n=3, independent_images=True)
    _mark_running(ctx, job_id)

    def fake_generate(url, secret, payload, n, files=None):
        return SimpleNamespace(
            status_code=429,
            headers={"retry-after": "5"},
            data={
                "ok": False,
                "error_kind": "rate_limit",
                "error": {"message": "slow down"},
            },
        )

    monkeypatch.setattr(execution, "request_generation", fake_generate)

    job = _run(ctx, client, account, job_id, n=3)

    assert job["status"] == "rate_limited", job
    assert "rate_limit" in job["error"]
    assert ctx.query_account(account["id"]).get("cooldown_until")
    assert not list((ctx.DATA / "gallery").iterdir())
