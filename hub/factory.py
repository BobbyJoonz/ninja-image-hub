"""Application composition. Domain modules receive an explicit per-app runtime."""

import mimetypes
from contextlib import asynccontextmanager
from functools import partial
from fastapi import FastAPI, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from .runtime import create_runtime
from .version import VERSION
from .limits import RequestBodyLimit
from . import (
    control,
    database,
    security,
    workers,
    telemetry,
    accounts,
    login,
    maintenance,
    storage,
    scheduler,
    jobs,
    presets,
    events,
    system,
    uploads,
    notices,
)
import os
import threading
from . import delivery


# The Windows registry can map .js to text/plain (HKCU\Software\Classes\.js). Browsers
# refuse to execute an ES module served with a non-JS MIME type, which leaves the panel
# stuck on the sign-in shell while every click silently does nothing. Pin the mapping so
# the dashboard boots on a fresh Windows host without touching the registry.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")


def create_app():
    ctx = create_runtime()
    ctx.preview_slots = threading.BoundedSemaphore(2)
    ctx.export_slots = threading.BoundedSemaphore(2)
    for name in (
        "cfg_int",
        "setting",
        "record_audit",
        "get_control",
        "update_control",
        "read_control_audit",
    ):
        setattr(ctx, name, partial(getattr(control, name), ctx))
    from . import quality_prompt

    for name in ("template_info", "save_prompt", "reset_prompt"):
        setattr(ctx, name, partial(getattr(quality_prompt, name), ctx))
    ctx.quality_prompt_template = lambda: quality_prompt.current_template(ctx)
    for name in ("list_notices", "ack_notice", "ack_all_notices"):
        setattr(ctx, name, partial(getattr(notices, name), ctx))
    for name in ("now", "query_account"):
        setattr(ctx, name, partial(getattr(database, name), ctx))
    for name in (
        "require_admin",
        "csrf_admin",
        "require_agent",
        "login",
        "me",
        "logout",
    ):
        setattr(ctx, name, partial(getattr(security, name), ctx))
    for name in (
        "safe_account",
        "worker_rss_mb",
        "upstream",
        "runtime_installed",
        "listening",
        "port_available",
        "allocate_port",
        "process_state",
        "upstream_probe",
        "session_probe",
        "session_snapshot",
        "plan_snapshot",
        "account_status",
        "ensure_worker_copy",
        "start_worker",
        "stop_worker",
        "start_worker_async",
        "wake_worker_async",
        "reclaim_orphan_worker",
        "touch_account",
        "display_state",
        "focus_worker_window",
    ):
        setattr(ctx, name, partial(getattr(workers, name), ctx))
    for name in ("index", "queue_metrics", "analytics"):
        setattr(ctx, name, partial(getattr(telemetry, name), ctx))
    for name in (
        "overview",
        "list_accounts",
        "add_account",
        "edit_account",
        "save_detected_plan",
        "confirm_identity",
        "mark_identity_verified",
        "start_account",
        "stop_account",
        "ensure_no_running_jobs",
        "ensure_no_active_jobs",
        "account_dispatch_mode",
        "archive_account",
        "restore_account",
        "permanently_remove_account",
        "deprecated_delete_account",
        "worker_logs",
        "auto_login_status",
        "set_auto_login",
        "clear_auto_login",
    ):
        setattr(ctx, name, partial(getattr(accounts, name), ctx))
    for name in (
        "login_page",
        "live_page",
        "live_stream",
        "live_input",
        "live_focus",
        "live_cursor",
        "upstream_login_call",
        "remote_init",
        "remote_shot",
        "remote_click",
        "remote_type",
        "remote_key",
        "remote_nav",
        "remote_save",
        "remote_url",
        "remote_pages",
        "remote_plan_probe",
        "remote_plan",
        "remote_settings_probe",
    ):
        setattr(ctx, name, partial(getattr(login, name), ctx))
    for name in (
        "write_image_payload",
        "record_image_batch",
        "read_image_file",
        "image_index_download",
        "agent_index_download",
        "image_download",
        "agent_image_download",
    ):
        setattr(ctx, name, partial(getattr(storage, name), ctx))
    for name in (
        "execute_job",
        "_candidate_jobs",
        "_dispatch_available",
        "_refresh_health",
        "_wake_for_queue",
        "_reap_idle_workers",
        "_audit_stale_plans",
        "scheduler_loop",
        "start_scheduler",
        "stop_scheduler",
        "startup_workers",
        "shutdown_workers",
        "_supervise_workers",
    ):
        setattr(ctx, name, partial(getattr(scheduler, name), ctx))
    for name in (
        "queue_image",
        "generate",
        "agent_generate",
        "serialize_job",
        "list_jobs",
        "job_detail",
        "agent_job",
        "delete_job",
        "resolve_job",
        "unresolved_unknown",
        "cancel_queued_for_account",
        "regenerate_job",
        "job_original_image",
    ):
        setattr(ctx, name, partial(getattr(jobs, name), ctx))
    for name in (
        "list_presets",
        "save_preset",
        "update_preset",
        "delete_preset",
    ):
        setattr(ctx, name, partial(getattr(presets, name), ctx))
    for name in ("snapshot_revision", "stream_events"):
        setattr(ctx, name, partial(getattr(events, name), ctx))
    for name in ("settings", "health"):
        setattr(ctx, name, partial(getattr(system, name), ctx))
    ctx._run_maintenance = partial(maintenance.run_maintenance, ctx)
    for name in (
        "create_upload",
        "delete_upload",
        "load_upload",
        "release_upload",
        "sweep_uploads",
    ):
        setattr(ctx, name, partial(getattr(uploads, name), ctx))
    ctx.ProviderLimit = scheduler.ProviderLimit
    ctx.LOGIN_ACTIONS = {"screenshot", "click", "type", "key", "navigate", "save"}

    @asynccontextmanager
    async def lifespan(app):
        ctx.startup_workers()
        try:
            yield
        finally:
            ctx.shutdown_workers()
            ctx.engine.dispose()

    app = FastAPI(
        title="Ninja Image Hub",
        version=VERSION,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.hub = ctx
    app.add_middleware(
        RequestBodyLimit,
        upload_paths=("/api/uploads", "/v1/uploads"),
        # Header-level cap only; the route enforces per-file/total limits before storing.
        upload_limit=lambda: (ctx.setting("upload_max_total_mb") + 2) * 1024 * 1024,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=security.panel_session_key(ctx),
        session_cookie="ninja_session",
        same_site="strict",
        https_only=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        max_age=28800,
    )
    app.mount(
        "/static", StaticFiles(directory=str(ctx.ROOT / "frontend")), name="static"
    )
    app.get("/api/control", dependencies=[Depends(ctx.require_admin)])(ctx.get_control)
    app.patch("/api/control", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.update_control
    )
    app.get("/api/notices", dependencies=[Depends(ctx.require_admin)])(
        ctx.list_notices
    )
    app.post("/api/notices/ack-all", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.ack_all_notices
    )
    app.post("/api/notices/{notice_id}/ack", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.ack_notice
    )
    app.get("/api/control/audit", dependencies=[Depends(ctx.require_admin)])(
        ctx.read_control_audit
    )
    app.get(
        "/api/quality/prompt", dependencies=[Depends(ctx.require_admin)]
    )(ctx.template_info)
    app.put("/api/quality/prompt", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.save_prompt
    )
    app.delete("/api/quality/prompt", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.reset_prompt
    )
    app.get("/api/presets", dependencies=[Depends(ctx.require_admin)])(
        ctx.list_presets
    )
    app.post(
        "/api/presets", dependencies=[Depends(ctx.csrf_admin)], status_code=201
    )(ctx.save_preset)
    app.put("/api/presets/{preset_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.update_preset
    )
    app.delete("/api/presets/{preset_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.delete_preset
    )
    app.post("/api/auth/login")(ctx.login)
    app.get("/api/auth/me")(ctx.me)
    app.post("/api/auth/logout", dependencies=[Depends(ctx.csrf_admin)])(ctx.logout)
    app.get("/")(ctx.index)
    app.get("/api/queue", dependencies=[Depends(ctx.require_admin)])(ctx.queue_metrics)
    app.get("/api/analytics", dependencies=[Depends(ctx.require_admin)])(ctx.analytics)
    app.get("/api/overview", dependencies=[Depends(ctx.require_admin)])(ctx.overview)
    app.get("/api/accounts", dependencies=[Depends(ctx.require_admin)])(
        ctx.list_accounts
    )
    app.post("/api/accounts", dependencies=[Depends(ctx.csrf_admin)], status_code=201)(
        ctx.add_account
    )
    app.patch("/api/accounts/{account_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.edit_account
    )
    app.post(
        "/api/accounts/{account_id}/start", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.start_account)
    app.post("/api/accounts/{account_id}/stop", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.stop_account
    )
    app.post(
        "/api/accounts/{account_id}/dispatch/{mode}",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.account_dispatch_mode)
    app.post(
        "/api/accounts/{account_id}/cancel-queued",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.cancel_queued_for_account)
    app.post(
        "/api/accounts/{account_id}/archive", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.archive_account)
    app.post(
        "/api/accounts/{account_id}/restore", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.restore_account)
    app.post(
        "/api/accounts/{account_id}/purge", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.permanently_remove_account)
    app.delete("/api/accounts/{account_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.deprecated_delete_account
    )
    app.get(
        "/api/accounts/{account_id}/logs", dependencies=[Depends(ctx.require_admin)]
    )(ctx.worker_logs)
    app.get(
        "/api/accounts/{account_id}/auto-login",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.auto_login_status)
    app.put(
        "/api/accounts/{account_id}/auto-login",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.set_auto_login)
    app.delete(
        "/api/accounts/{account_id}/auto-login",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.clear_auto_login)
    app.get(
        "/accounts/{account_id}/login",
        response_class=HTMLResponse,
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.login_page)
    app.get(
        "/accounts/{account_id}/live",
        response_class=HTMLResponse,
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.live_page)
    app.get(
        "/api/accounts/{account_id}/remote/init",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_init)
    app.get(
        "/api/accounts/{account_id}/remote/screenshot",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_shot)
    app.get(
        "/api/accounts/{account_id}/remote/live",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.live_stream)
    app.post(
        "/api/accounts/{account_id}/remote/input",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.live_input)
    app.get(
        "/api/accounts/{account_id}/remote/cursor",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.live_cursor)
    app.post(
        "/api/accounts/{account_id}/remote/focus",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.live_focus)
    app.get(
        "/api/accounts/{account_id}/remote/url",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_url)
    app.get(
        "/api/accounts/{account_id}/remote/pages",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_pages)
    app.get(
        "/api/accounts/{account_id}/remote/plan",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_plan_probe)
    app.get(
        "/api/accounts/{account_id}/plan",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_plan)
    app.post(
        "/api/accounts/{account_id}/identity/verify",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.mark_identity_verified)
    app.post(
        "/api/accounts/{account_id}/identity/confirm",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.confirm_identity)
    app.get(
        "/api/accounts/{account_id}/remote/settings",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.remote_settings_probe)
    app.post(
        "/api/accounts/{account_id}/remote/click",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.remote_click)
    app.post(
        "/api/accounts/{account_id}/remote/type", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.remote_type)
    app.post(
        "/api/accounts/{account_id}/remote/key", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.remote_key)
    app.post(
        "/api/accounts/{account_id}/remote/navigate",
        dependencies=[Depends(ctx.csrf_admin)],
    )(ctx.remote_nav)
    app.post(
        "/api/accounts/{account_id}/remote/save", dependencies=[Depends(ctx.csrf_admin)]
    )(ctx.remote_save)
    app.get(
        "/api/images/{job_id}/{position}", dependencies=[Depends(ctx.require_admin)]
    )(ctx.image_index_download)
    app.get(
        "/v1/images/{job_id}/{position}", dependencies=[Depends(ctx.require_agent)]
    )(ctx.agent_index_download)
    app.get("/api/images/{job_id}", dependencies=[Depends(ctx.require_admin)])(
        ctx.image_download
    )
    app.get("/v1/images/{job_id}", dependencies=[Depends(ctx.require_agent)])(
        ctx.agent_image_download
    )
    app.post(
        "/api/uploads",
        dependencies=[Depends(ctx.csrf_admin)],
        status_code=201,
    )(ctx.create_upload)
    app.delete("/api/uploads/{upload_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.delete_upload
    )
    app.post(
        "/v1/uploads",
        dependencies=[Depends(ctx.require_agent)],
        status_code=201,
    )(ctx.create_upload)
    app.post("/api/generate", dependencies=[Depends(ctx.csrf_admin)], status_code=202)(
        ctx.generate
    )
    app.post(
        "/v1/images/generations",
        dependencies=[Depends(ctx.require_agent)],
        status_code=202,
    )(ctx.agent_generate)
    from . import fleet
    app.get("/v1/fleet/capacity", dependencies=[Depends(ctx.require_agent)])(lambda: fleet.snapshot(ctx))

    @app.post("/v1/fleet/lookup", dependencies=[Depends(ctx.require_agent)])
    def lookup_receipt(body: dict):
        from fastapi import HTTPException
        from sqlalchemy import select
        import re
        j = ctx.jobs
        key, aid = body.get("idempotency_key"), body.get("account_id")
        if not isinstance(key, str) or not re.fullmatch("fleet-[0-9a-f]{64}", key) or not isinstance(aid, str):
            raise HTTPException(422, "Invalid receipt")
        with ctx.engine.connect() as c:
            row = c.execute(select(j.c.id, j.c.status).where(
                j.c.account_id == aid, j.c.idempotency_key == key)).mappings().first()
        if not row:
            raise HTTPException(404, "Unconfirmed")
        return dict(row)
    from . import providers
    providers.register(app, ctx)
    from . import provider_view
    provider_view.register(app, ctx)
    app.get("/api/jobs", dependencies=[Depends(ctx.require_admin)])(ctx.list_jobs)
    app.get("/api/jobs/{job_id}", dependencies=[Depends(ctx.require_admin)])(
        ctx.job_detail
    )
    app.get("/v1/jobs/{job_id}", dependencies=[Depends(ctx.require_agent)])(
        ctx.agent_job
    )
    app.delete("/api/jobs/{job_id}", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.delete_job
    )
    # Operator reconciliation of an unknown outcome. Never retries upstream.
    app.post("/api/jobs/{job_id}/resolve", dependencies=[Depends(ctx.csrf_admin)])(
        ctx.resolve_job
    )
    # Queue a fresh job from an existing job's prompt/options (new job id; source intact).
    app.post(
        "/api/jobs/{job_id}/regenerate",
        dependencies=[Depends(ctx.csrf_admin)],
        status_code=202,
    )(ctx.regenerate_job)
    # Pre-optimization original for before/after quality compare (local file only;
    # the stored URL is validated and never fetched over the network).
    app.get(
        "/api/jobs/{job_id}/original/{position}",
        dependencies=[Depends(ctx.require_admin)],
    )(ctx.job_original_image)
    app.get("/api/settings", dependencies=[Depends(ctx.require_admin)])(ctx.settings)
    # Unauthenticated liveness/readiness probe on the loopback interface only. It exposes
    # counters and booleans, never paths, secrets or prompts.
    app.get("/api/health")(ctx.health)
    # Live Mission Control revision stream (admin session required; SSE).
    app.get("/api/events", dependencies=[Depends(ctx.require_admin)])(
        partial(events.stream_route, ctx)
    )
    app.get(
        "/api/previews/{job_id}/{position}", dependencies=[Depends(ctx.require_admin)]
    )(partial(delivery.preview_image, ctx))
    app.get("/api/gallery", dependencies=[Depends(ctx.require_admin)])(
        partial(delivery.gallery_page, ctx)
    )
    app.get(
        "/api/exports/jobs/{job_id}.zip", dependencies=[Depends(ctx.require_admin)]
    )(partial(delivery.export_job, ctx))
    app.get("/v1/exports/jobs/{job_id}.zip", dependencies=[Depends(ctx.require_agent)])(
        partial(delivery.export_job, ctx)
    )
    return app
