"""One job execution: references, upstream call, honest outcome, cleanup.

Kept separate from dispatch/supervision so the failure classification and cleanup logic can
be tested without starting the scheduler loop.
"""

import hashlib
import pathlib
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from . import effort as effort_tier
import json

from . import quality_gate as quality
from . import text_overlay as typography
from .gateway import request_chat, request_edit, request_generation, ResponseBudgetError
from .gateway_errors import gateway_failure_text, parse_gateway_failure


def execute_job(ctx, job_id, acc, prompt, aspect, quality_preference, n=1):
    """Run once. No automatic replay after uncertain upstream outcomes."""
    upload = None
    upload_id = None
    handles = []
    saved_count = 0
    progressive=False
    try:
        if ctx.process_state(acc) != "running" or not ctx.upstream_probe(acc):
            # Nothing was submitted upstream, so returning the job to the queue is safe.
            # Hard-failing here silently dropped a job the provider never saw.
            _requeue_job(ctx, job_id)
            return
        if quality_preference == "best":
            prompt += "\n\nProduction guidance: preserve requested details faithfully; aim for clean edges, intentional composition, readable text when requested, and a polished final result. Do not add unrelated objects."
        # Reference images: read from the private upload workspace. An expired upload is a
        # pre-send failure (nothing was submitted), so failing the job is honest and safe.
        # The upload id is read from the job row so execute_job keeps its historical
        # signature (tests and callbacks patch it with exactly these arguments).
        with ctx.engine.connect() as conn:
            job_row = conn.execute(
                select(
                    ctx.jobs.c.reference_upload_id, ctx.jobs.c.quality_rounds,
                    ctx.jobs.c.text_overlay, ctx.jobs.c.independent_images,
                ).where(ctx.jobs.c.id == job_id)
            ).first()
        upload_id = job_row[0] if job_row else None
        quality_rounds = int((job_row[1] if job_row else 0) or 0)
        overlay_enabled = bool(job_row[2]) if job_row else False
        progressive = bool(job_row and job_row[3] and n>1)
        # Quality requested either per job (quality_rounds) or by the global gate. A skip
        # (no conversation handle / independent multi-image turn) is recorded explicitly.
        # A Free grant permits a single image. A global refinement policy must
        # never silently submit a second generation against that reservation.
        from . import plans
        quality_requested = (plans.account_plan_status(acc) != "free" and
                             (quality_rounds > 0 or int(ctx.setting("quality_gate") or 0) > 0))
        overlay_texts = typography.extract_literals(prompt) if overlay_enabled else []
        files = None
        if upload_id:
            upload = ctx.load_upload(upload_id)
            if not upload:
                with ctx.engine.begin() as conn:
                    conn.execute(
                        update(ctx.jobs)
                        .where(ctx.jobs.c.id == job_id)
                        .values(
                            status="failed",
                            error="Reference images expired before dispatch; nothing was sent upstream.",
                            finished_at=ctx.now(),
                        )
                    )
                return
            files = []
            for item in upload["files"]:
                handle = open(item["path"], "rb")
                handles.append(handle)
                files.append(
                    (
                        "reference_images",
                        (
                            item.get("safe_name") or item.get("name") or "reference",
                            handle,
                            item.get("mime") or "image/png",
                        ),
                    )
                )
        # Reasoning effort is a real ChatGPT web-UI control ("Thinking effort"), not a
        # prompt hint. We always ask for the configured tier (High by default) and read
        # back what the UI actually applied; a downgrade is recorded and surfaced but the
        # delivered image is never discarded or retried.
        thinking_effort = ctx.setting("thinking_effort")
        thinking_mode = effort_tier.gateway_mode(thinking_effort)
        if overlay_texts:
            prompt = typography.no_text_guidance(prompt, overlay_texts)
        payload = {
            "prompt": prompt,
            "aspect_ratio": aspect,
            "n": n,
            "response_format": "url",
        }
        if thinking_mode:
            payload["thinking_mode"] = thinking_mode
        if n == 1:
            payload["hub_job_id"] = job_id
        if progressive:
            url = ctx.upstream(acc) + "/v1/images/generations"
            payload.update(n=1,hub_job_id=job_id,hub_output_count=n,prompt=(
                prompt + f"\n\nDeliver exactly {n} separate finished images in this single response. "
                "Use the requested variations. Each image is a standalone file, not a collage."
            ))
            # Independent multi-image turns return before the quality gate; record the skip
            # so the job never silently carries no quality metadata.
            progressive_quality_meta = (
                {
                    "quality_loop": True,
                    "error": "quality review is not supported for independent multi-image turns",
                }
                if quality_requested
                else None
            )
            progressive_quality_verdict = "skipped" if quality_requested else None
            try:
                response = (request_generation(url, acc["api_secret"], payload, 1, files=files)
                            if files else request_generation(url, acc["api_secret"], payload, 1))
            except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.WriteError,
                    httpx.RemoteProtocolError, httpx.ReadError, ResponseBudgetError):
                _finish_progressive(ctx, job_id, 0, n, thinking_effort, [],
                                    "unknown", "Gateway outcome unknown. No automatic replay.",
                                    quality_meta=progressive_quality_meta,
                                    quality_verdict=progressive_quality_verdict)
                return
            if response.status_code >= 400:
                failure = parse_gateway_failure(response.status_code, response.data)
                if failure["kind"] == "queue_full":
                    # The gateway's local pool is full and nothing was sent upstream:
                    # requeue like a pre-send failure, with no provider cooldown.
                    _requeue_job(ctx, job_id)
                    return
                state = ("rate_limited" if response.status_code == 429 or failure["kind"] == "rate_limit"
                         else "unknown" if response.status_code >= 500 and not failure["certain_failure"] else "failed")
                if state == "rate_limited":
                    _cooldown(ctx, acc, response.headers)
                _finish_progressive(ctx, job_id, 0, n, thinking_effort, [],state,gateway_failure_text(failure),
                                    quality_meta=progressive_quality_meta,
                                    quality_verdict=progressive_quality_verdict)
                return
            body = response.data
            if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                _finish_progressive(ctx, job_id, 0, n, thinking_effort, [],
                                    "unknown", "Gateway response unreadable. No automatic replay.",
                                    quality_meta=progressive_quality_meta,
                                    quality_verdict=progressive_quality_verdict)
                return
            overlay_errors = (
                _apply_text_overlay(ctx, body, overlay_texts, job_id) or []
                if overlay_texts else []
            )
            overlay_total = len(body["data"])
            overlay_applied = max(0, overlay_total - len(overlay_errors))
            overlay_failure = (
                _overlay_error_text(overlay_errors, overlay_total) if overlay_errors else None
            )
            stored, gallery_error = ctx.record_image_batch(
                {**body,"data":body["data"][:n]}, job_id, acc["port"], n,unique=True,
            )
            saved_count=len(stored)
            state = "completed" if saved_count==n else "failed"
            detail = gallery_error
            if overlay_failure:
                # Never report a text-overlay failure as a silent "completed": keep the
                # stored images, mark partial when at least one image was overlaid and
                # failed when none was (the raw images still stay stored).
                state = "partial" if (stored and overlay_applied > 0) else "failed"
                detail = overlay_failure if not detail else f"{overlay_failure} {detail}"
            _finish_progressive(ctx, job_id, saved_count, n, thinking_effort, [body.get("applied") or {}],
                                state, detail,
                                quality_meta=progressive_quality_meta,
                                quality_verdict=progressive_quality_verdict,
                                upgrade_partial=(overlay_failure is None or overlay_applied > 0))
            return
        try:
            url = ctx.upstream(acc) + "/v1/images/generations"
            if files:
                r = request_generation(
                    url, acc["api_secret"], payload, n, files=files
                )
            else:
                # Keep the no-reference path a plain 4-argument call: existing tests and
                # integrations monkeypatch request_generation with that signature.
                r = request_generation(url, acc["api_secret"], payload, n)
        except (
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.WriteError,
            httpx.RemoteProtocolError,
            httpx.ReadError,
            ResponseBudgetError,
        ) as e:
            with ctx.engine.begin() as conn:
                conn.execute(
                    update(ctx.jobs)
                    .where(ctx.jobs.c.id == job_id)
                    .values(
                        status="unknown",
                        error="Response lost after request submission; upstream outcome unknown. Check manually. Do not auto-retry.",
                        finished_at=ctx.now(),
                    )
                )
            return
        if r.status_code >= 400:
            failure = parse_gateway_failure(r.status_code, r.data)
            if failure["kind"] == "queue_full":
                # The gateway's local pool is full and nothing was sent upstream: requeue
                # like a pre-send failure instead of burning a provider cooldown.
                _requeue_job(ctx, job_id)
                return
        if r.status_code >= 500:
            failure = parse_gateway_failure(r.status_code, r.data)
            detail = gateway_failure_text(failure)
            state = "failed" if failure["certain_failure"] else "unknown"
            print(
                f"[gateway] job {str(job_id)[:8]} HTTP {r.status_code} kind={failure['kind'] or '?'} -> {state}",
                file=sys.stderr,
            )
            with ctx.engine.begin() as conn:
                conn.execute(
                    update(ctx.jobs)
                    .where(ctx.jobs.c.id == job_id)
                    .values(status=state, error=detail, finished_at=ctx.now())
                )
            return
        if r.status_code >= 400:
            failure = parse_gateway_failure(r.status_code, r.data)
            detail = (
                failure["message"]
                or f"Gateway rejected the image request ({failure['kind'] or 'HTTP ' + str(r.status_code)})."
            )
            if failure["blocker"]:
                detail += f" [login blocker: {failure['blocker']}]"
            kind = failure["kind"]
            if r.status_code == 429 or kind == "rate_limit":
                until = _cooldown(ctx, acc, r.headers)
                raise ctx.ProviderLimit(
                    f"Provider rate-limited this account; paused until {until}. No automatic retry."
                )
            raise RuntimeError(str(detail)[:250])
        try:
            response_body = r.data
            if not isinstance(response_body, dict):
                raise ValueError("Invalid gateway response")
        except ValueError:
            with ctx.engine.begin() as conn:
                conn.execute(
                    update(ctx.jobs)
                    .where(ctx.jobs.c.id == job_id)
                    .values(
                        status="unknown",
                        error="Gateway response was unreadable after successful request; outcome is unknown.",
                        finished_at=ctx.now(),
                    )
                )
            return
        quality_meta = None
        quality_score = None
        quality_verdict = None
        applied = response_body.get("applied") or {}
        conversation_id = applied.get("conversation_id")
        conversation_url = applied.get("conversation_url")
        if quality_requested and overlay_texts:
            # Overlay jobs ask the model for an image WITHOUT text and typeset the literal
            # strings afterwards. A reviewer given the original literal prompt would flag
            # the intentionally missing text and trigger a regeneration/edit that then gets
            # text drawn over it. Skip the loop explicitly instead.
            quality_meta = {
                "quality_loop": True,
                "error": "text overlay job: quality review skipped (text is typeset after generation)",
            }
            quality_verdict = "skipped"
        elif quality_requested and (conversation_url or conversation_id):
            response_body, quality_meta = _apply_quality_gate(
                ctx, acc, prompt, conversation_id, conversation_url,
                response_body, payload, url, thinking_mode, n,
                rounds=quality_rounds,
            )
            if quality_meta:
                quality_score = quality_meta.get("score")
                quality_verdict = quality_meta.get("verdict")
                conversation_id = quality_meta.get("conversation_id") or conversation_id
        elif quality_requested:
            # Quality was requested but this turn gave no chat handle to review in.
            # Record the skip explicitly instead of silently leaving quality fields empty.
            quality_meta = {
                "quality_loop": True,
                "error": "no conversation handle; review skipped",
            }
            quality_verdict = "skipped"
        overlay_errors = (
            _apply_text_overlay(ctx, response_body, overlay_texts, job_id) or []
            if overlay_texts else []
        )
        overlay_total = len(response_body.get("data") or [])
        overlay_applied = max(0, overlay_total - len(overlay_errors))
        overlay_failure = (
            _overlay_error_text(overlay_errors, overlay_total) if overlay_errors else None
        )
        stored, save_error = ctx.record_image_batch(
            response_body, job_id, acc["port"], n
        )
        effort_summary = effort_tier.summarize(
            response_body.get("applied"), thinking_effort
        )
        if effort_summary["degraded"] or effort_summary["verified"] is False:
            print(
                f"[effort] account {str(acc['id'])[:8]}: requested "
                f"{effort_summary['requested']}, applied "
                f"{effort_summary['applied'] or 'unknown'} "
                f"(verified={effort_summary['verified']}, mixed={effort_summary['mixed']}); "
                "image kept, nothing retried",
                file=sys.stderr,
            )
        if overlay_failure:
            # Keep the stored images, but never let a text-overlay failure be silently
            # reported as completed: partial when at least one image was overlaid, failed
            # when none was.
            status = "partial" if (stored and overlay_applied > 0) else "failed"
        else:
            status = (
                "completed"
                if len(stored) == n and (not save_error)
                else "partial" if stored else "failed"
            )
        detail = save_error or (
            f"Only {len(stored)} of {n} requested images returned. No automatic replay."
            if len(stored) < n
            else None
        )
        if overlay_failure:
            detail = overlay_failure if not detail else f"{overlay_failure} {detail}"
        _settle_job(
            ctx,
            job_id,
            {
                "status": status,
                "finished_at": ctx.now(),
                "error": detail,
                "thinking_requested": effort_summary["requested"],
                "thinking_applied": effort_summary["applied"],
                "thinking_verified": (
                    None
                    if effort_summary["verified"] is None
                    else int(effort_summary["verified"])
                ),
                "thinking_fallback": effort_summary["fallback"] or None,
                "thinking_mixed": 1 if effort_summary["mixed"] else 0,
                "conversation_id": conversation_id,
                "quality_score": quality_score,
                "quality_verdict": quality_verdict,
                "quality_meta": (
                    _quality_meta_json(quality_meta) if quality_meta else None
                ),
            },
        )
    except ctx.ProviderLimit as e:
        with ctx.engine.begin() as conn:
            conn.execute(
                update(ctx.jobs)
                .where(ctx.jobs.c.id == job_id)
                .values(
                    status="rate_limited", error=str(e)[:350], finished_at=ctx.now()
                )
            )
    except Exception as e:
        with ctx.engine.begin() as conn:
            conn.execute(
                update(ctx.jobs)
                .where(ctx.jobs.c.id == job_id)
                .values(status="partial" if saved_count else "failed", error=str(e)[:350], finished_at=ctx.now())
            )
    finally:
        if progressive:
            from .jobs import progress_path
            path=progress_path(ctx,acc["id"],job_id)
            if path:
                for file in (path,path.with_suffix(".json.tmp")):
                    try:
                        file.unlink(missing_ok=True)
                    except OSError:
                        pass
        for handle in handles:
            try:
                handle.close()
            except OSError:
                pass
        if upload_id:
            try:
                with ctx.engine.connect() as conn:
                    state = conn.execute(
                        select(ctx.jobs.c.status).where(ctx.jobs.c.id == job_id)
                    ).scalar_one_or_none()
                if state in (
                    "completed",
                    "partial",
                    "failed",
                    "rate_limited",
                    "canceled",
                ):
                    ctx.release_upload(upload_id)
            except Exception:  # noqa: BLE001 - cleanup must never mask the job outcome
                pass
        with ctx.queue_guard:
            ctx.active_jobs.discard(job_id)
            ctx.active_per_account[acc["id"]] = max(
                0, ctx.active_per_account[acc["id"]] - 1
            )
            ctx.queue_wakeup.set()
        # A finished job counts as recent activity: do not reap the browser in the same
        # minute the account just produced an image.
        ctx.touch_account(acc["id"])

def _settle_job(ctx, job_id, values):
    """Write the terminal job state with a few bounded retries.

    SQLite can answer a write with "database is locked" or "disk is full" for a moment.
    A dropped terminal write used to leave the job ``running`` forever: the scheduler's
    stale-running reaper now converts such rows to ``unknown`` after 120 s, but the normal
    path should survive a transient busy. The full update is retried with a short backoff;
    the last attempt writes only the terminal columns (status/finished_at/error). If even
    that fails the job is left ``running`` (never mislabeled failed/partial) for the reaper.
    """
    last = None
    for attempt in range(3):
        try:
            with ctx.engine.begin() as conn:
                conn.execute(
                    update(ctx.jobs).where(ctx.jobs.c.id == job_id).values(**values)
                )
            return True
        except OperationalError as exc:  # locked / disk full / transient IO
            last = exc
            time.sleep(0.2 * (attempt + 1))
    minimal = {
        key: values.get(key)
        for key in ("status", "finished_at", "error")
        if key in values
    }
    try:
        with ctx.engine.begin() as conn:
            conn.execute(
                update(ctx.jobs).where(ctx.jobs.c.id == job_id).values(**minimal)
            )
        return True
    except Exception:  # noqa: BLE001 - the stale-running reaper owns this outcome
        print(
            f"[execution] job {str(job_id)[:8]} terminal write failed: {str(last)[:160]}",
            file=sys.stderr,
        )
        return False


def _requeue_job(ctx, job_id):
    """Return a job to the queue after a pre-send refusal (nothing reached the provider).

    The queue state machine treats it exactly like a queued job that never started: no
    ``finished_at``, no error, no provider cooldown.
    """
    with ctx.engine.begin() as conn:
        changed = conn.execute(
            update(ctx.jobs)
            .where(ctx.jobs.c.id == job_id, ctx.jobs.c.status == "running")
            .values(status="queued", started_at=None, finished_at=None, error=None)
        ).rowcount
        if changed:
            conn.execute(ctx.free_usage.delete().where(ctx.free_usage.c.job_id == job_id))
    if changed:
        with ctx.queue_guard:
            if not hasattr(ctx, "pre_send_until"):
                ctx.pre_send_until = {}
            ctx.pre_send_until[job_id] = time.monotonic() + 5


def _cooldown(ctx, account, headers):
    retry_after = headers.get("retry-after", "")
    try:
        seconds = int(retry_after)
    except (ValueError, TypeError):
        try:
            seconds = (parsedate_to_datetime(retry_after).astimezone(timezone.utc)
                       - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            seconds = 0
    duration = max(ctx.setting("provider_cooldown_minutes") * 60, seconds)
    until = (datetime.now(timezone.utc) + timedelta(seconds=duration)).isoformat()
    with ctx.engine.begin() as conn:
        conn.execute(update(ctx.accounts).where(ctx.accounts.c.id == account["id"]).values(cooldown_until=until))
    return until


def _finish_progressive(ctx, job_id, saved, requested, effort, turns, state, detail, *,
                        quality_meta=None, quality_verdict=None, quality_score=None,
                        upgrade_partial=True):
    if upgrade_partial and saved and state in {"failed", "rate_limited"}:
        state = "partial"
    summaries = [effort_tier.summarize(applied, effort) for applied in turns]
    first = summaries[0] if summaries else effort_tier.summarize({}, effort)
    verified = [entry["verified"] for entry in summaries]
    applied = {entry["applied"] for entry in summaries}
    with ctx.engine.begin() as conn:
        conn.execute(update(ctx.jobs).where(ctx.jobs.c.id == job_id).values(
            status=state, finished_at=ctx.now(),
            error=None if state == "completed" else (detail or f"Only {saved} of {requested} images were stored.")[:350],
            thinking_requested=first["requested"], thinking_applied=first["applied"],
            thinking_verified=0 if False in verified else 1 if verified and None not in verified else None,
            thinking_fallback=next((entry["fallback"] for entry in summaries if entry["fallback"]), None),
            thinking_mixed=int(len(applied)>1 or any(entry["mixed"] for entry in summaries)),
            conversation_id=next((turn.get("conversation_id") for turn in turns if turn.get("conversation_id")), None),
            quality_score=quality_score,
            quality_verdict=quality_verdict,
            quality_meta=_quality_meta_json(quality_meta) if quality_meta else None,
        ))


def _apply_quality_gate(ctx, acc, prompt, conversation_id, conversation_url, body,
                        payload, url, thinking_mode, n, rounds=0):
    """Quality Loop: review the image in its own chat and regenerate up to ``rounds`` times.

    A per-job ``rounds`` value (1..3) opts this job in even when the global gate is off.
    Each round = one correction generation in the same conversation, followed by a fresh
    review; only an improved image replaces the current one. Never raises, never loops
    indefinitely, and never fails the job.

    Refinement safety: the image-edit fallback is a *second* generation, so it is used
    only when the same-chat attempt deterministically proved it produced no new usable
    image (certain gateway failure, identical bytes, partial batch, stale URL). A timeout,
    read error, uncertain HTTP 5xx or unverifiable image bytes keeps the image already held
    and records ``refine_uncertain`` - a prompt that may have reached the provider must
    never be sent a second time automatically.
    """
    mode = int(ctx.setting("quality_gate") or 0)
    threshold = int(ctx.setting("quality_threshold") or 8)
    refines_allowed = max(0, min(3, rounds if rounds > 0 else (1 if mode >= 2 else 0)))
    meta = {
        "quality_loop": True,
        "mode": mode,
        "rounds_requested": rounds,
        "refines_allowed": refines_allowed,
        "threshold": threshold,
        "conversation_id": conversation_id,
        "conversation_url": conversation_url,
        "history": [],
        "original_urls": [item.get("url") for item in (body.get("data") or []) if item.get("url")],
    }
    try:
        url_chat = ctx.upstream(acc) + "/v1/chat/completions"
        current = body
        template = (
            ctx.quality_prompt_template()
            if hasattr(ctx, "quality_prompt_template")
            else None
        )
        current_review = quality.parse_review(
            _review_chat(
                url_chat, acc, conversation_id, conversation_url,
                quality.build_review_prompt(prompt, template),
            )
        )
        meta["history"].append(_history_entry(0, current_review))
        best_body, best_review = body, current_review
        for attempt in range(1, refines_allowed + 1):
            if not quality.needs_refinement(current_review, threshold):
                break
            correction = quality.build_correction_prompt(
                prompt, current_review.get("issues")
            )
            refined_payload = dict(payload)
            refined_payload["prompt"] = correction
            refined_payload["conversation_id"] = conversation_id
            if conversation_url:
                refined_payload["conversation_url"] = conversation_url
            refined = None
            refine_method = None
            same_chat_problem = "same-chat regeneration unavailable"
            edit_allowed = False
            uncertain = False
            try:
                same_chat = request_generation(url, acc["api_secret"], refined_payload, n)
            except Exception as exc:  # noqa: BLE001 - classified below, never auto-replayed
                same_chat = None
                same_chat_problem = (
                    f"same-chat outcome uncertain ({type(exc).__name__}: {str(exc)[:120]})"
                )
                meta["refine_same_chat_error"] = same_chat_problem
                uncertain = True
            if same_chat is not None:
                status = int(getattr(same_chat, "status_code", 0) or 0)
                if status == 200:
                    state = _classify_refinement(body, same_chat.data)
                    if state == "ok":
                        refined, refine_method = same_chat, "same_chat"
                    else:
                        same_chat_problem = (
                            _refinement_problem(body, same_chat.data)
                            or "refinement did not produce a new image; original kept"
                        )
                        meta["refine_same_chat_error"] = same_chat_problem
                        if state in _REFINEMENT_EDIT_SAFE:
                            # Deterministic proof the same-chat turn returned no new usable
                            # image (identical bytes, partial batch, stale URL): the real
                            # image edit is a safe repair path.
                            edit_allowed = True
                        else:
                            # Bytes could not be verified (or the body was unreadable):
                            # never send a second generation on an unproven outcome.
                            uncertain = True
                elif status >= 400:
                    failure = parse_gateway_failure(status, same_chat.data)
                    same_chat_problem = f"same-chat HTTP {status}"
                    if failure["kind"]:
                        same_chat_problem += f" ({failure['kind']})"
                    meta["refine_same_chat_error"] = same_chat_problem
                    if failure["certain_failure"]:
                        # Proven pre-send/known failure: nothing usable was delivered, so
                        # the deterministic image-edit fallback is allowed.
                        edit_allowed = True
                    else:
                        # server_error / timeout / empty kind: the request may have reached
                        # the provider; keep the image held and do NOT regenerate.
                        uncertain = True
                else:
                    same_chat_problem = f"same-chat HTTP {status} without a usable body"
                    meta["refine_same_chat_error"] = same_chat_problem
                    uncertain = True
            if refined is None and edit_allowed:
                # Reused chats can answer without rendering a NEW image (the DOM still
                # holds the old one). A real image edit always renders one from the
                # attached image, so use it only when the same-chat failure is certain.
                edited = _edit_refinement(
                    ctx, acc, body, prompt, current_review, thinking_mode
                )
                if edited is not None:
                    edited_response, edit_prompt_used = edited
                    edit_problem = _refinement_problem(body, edited_response.data)
                    if edit_problem is None:
                        refined, refine_method = edited_response, "edit"
                        meta["edit_prompt"] = edit_prompt_used[:300]
                    else:
                        meta["refine_edit_error"] = edit_problem
            if refined is None:
                if uncertain:
                    # Preserve the image already held; never claim a refinement.
                    meta["refine_uncertain"] = True
                    meta["error"] = (
                        "same-chat refinement outcome uncertain; original kept"
                        + (f" ({same_chat_problem})" if same_chat_problem else "")
                    )[:300]
                    if meta.get("refined") is not True:
                        meta["refined"] = False
                else:
                    meta["error"] = (
                        meta.get("refine_edit_error")
                        or same_chat_problem
                        or "refinement did not produce a new image; original kept"
                    )
                    meta["refined"] = False
                break
            meta["refine_method"] = refine_method
            refined_applied = refined.data.get("applied") or {}
            latest_url = refined_applied.get("conversation_url") or conversation_url
            if latest_url:
                conversation_url = latest_url
                meta["conversation_url"] = latest_url
            try:
                refined_review = quality.parse_review(
                    _review_chat(
                        url_chat, acc, conversation_id, conversation_url,
                        quality.build_review_prompt(prompt, template),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                refined_review = None
            meta["history"].append(_history_entry(attempt, refined_review))
            if refined_review and quality.improved(current_review, refined_review):
                current = refined.data
                current_review = refined_review
                best_body, best_review = refined.data, refined_review
                meta["refined"] = True
                meta["refined_urls"] = [
                    item.get("url")
                    for item in (refined.data.get("data") or [])
                    if item.get("url")
                ]
            else:
                break
        meta["attempts"] = len(meta["history"]) - 1
        meta["score"] = (best_review or {}).get("overall")
        meta["verdict"] = (best_review or {}).get("verdict")
        meta["review"] = best_review
        meta["refined"] = bool(meta.get("refined"))
        return best_body, meta
    except Exception as exc:  # noqa: BLE001 - advisory only
        meta["error"] = str(exc)[:200]
        return body, meta


def _history_entry(attempt, review):
    if not review:
        return {"attempt": attempt, "error": "review unavailable"}
    return {
        "attempt": attempt,
        "overall": review.get("overall"),
        "text": review.get("text_score"),
        "numbers": review.get("numbers_score"),
        "verdict": review.get("verdict"),
        "issues": (review.get("issues") or [])[:5],
    }


def _review_chat(url_chat, acc, conversation_id, conversation_url, prompt):
    """Ask the model to audit the image it just produced (same conversation).

    ``conversation_url`` is the project-aware page URL (/g/<project>/c/<id>) captured
    from the generation turn; the UUID alone 404s for chats inside a project.
    """
    payload = {"messages": [{"role": "user", "content": prompt}]}
    if conversation_url:
        payload["conversation_url"] = conversation_url
    if conversation_id:
        payload["conversation_id"] = conversation_id
    response = request_chat(
        url_chat,
        acc["api_secret"],
        payload,
        timeout=180.0,
    )
    if response.status_code != 200 or not isinstance(response.data, dict):
        raise RuntimeError(f"review HTTP {response.status_code}")
    choices = response.data.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        content = ((choices[0].get("message") or {}).get("content") or "")
    if not content:
        raise RuntimeError("review returned no text")
    return content


def _quality_meta_json(meta, limit=3900):
    """Serialise quality metadata without ever writing truncated (invalid) JSON."""

    def compact(value):
        if not isinstance(value, dict):
            return value
        out = dict(value)
        history = out.get("history")
        if isinstance(history, list):
            out["history"] = [
                {
                    key: entry.get(key)
                    for key in ("attempt", "overall", "text", "numbers", "verdict")
                    if entry.get(key) is not None
                }
                | ({"issues": (entry.get("issues") or [])[:3]} if entry.get("issues") else {})
                for entry in history[:4]
            ]
        for key in ("review", "refined_review"):
            review = out.get(key)
            if isinstance(review, dict):
                out[key] = {
                    field: review.get(field)
                    for field in (
                        "overall", "text_score", "numbers_score", "spelling_score",
                        "layout_score", "verdict",
                    )
                    if review.get(field) is not None
                } | ({"issues": (review.get("issues") or [])[:3]} if review.get("issues") else {})
        for key in ("original_urls", "refined_urls"):
            urls = out.get(key)
            if isinstance(urls, list):
                out[key] = urls[:10]
        return out

    payload = compact(meta)
    encoded = json.dumps(payload, ensure_ascii=False)
    if len(encoded) <= limit:
        return encoded
    payload.pop("history", None)
    payload.pop("review", None)
    payload.pop("refined_review", None)
    encoded = json.dumps(payload, ensure_ascii=False)
    if len(encoded) <= limit:
        return encoded
    fallback = {
        key: payload.get(key)
        for key in ("quality_loop", "mode", "rounds_requested", "refines_allowed",
                    "threshold", "conversation_id", "conversation_url", "attempts",
                    "score", "verdict", "refined", "error")
        if payload.get(key) is not None
    }
    fallback["truncated"] = True
    encoded = json.dumps(fallback, ensure_ascii=False)
    return encoded[:limit] if len(encoded) <= limit else json.dumps(
        {"truncated": True, "score": payload.get("score"), "verdict": payload.get("verdict")}
    )


def _image_digest(url):
    """sha256 of a gateway-local image URL, or None when it cannot be verified."""
    try:
        with httpx.Client(
            trust_env=False,
            timeout=httpx.Timeout(30.0, connect=5, write=10, pool=5),
        ) as client:
            response = client.get(url)
    except Exception:  # noqa: BLE001 - verification is best-effort
        return None
    if response.status_code != 200 or not response.content:
        return None
    return hashlib.sha256(response.content).hexdigest()


def _image_urls(body):
    """Image URLs of a gateway body, or None when the ``data`` list is malformed."""
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return None
    return [item.get("url") if isinstance(item, dict) else None for item in items]


def _same_image_bytes(original_body, refined_body):
    """True when every refined image has the same bytes as the original; None unknown.

    ``None`` means the comparison could not be verified (missing URL or unreadable
    bytes). Callers must treat it as NOT equal and never accept the refinement.
    """
    original = _image_urls(original_body) or []
    refined = _image_urls(refined_body) or []
    if not original or not refined or len(original) != len(refined):
        return None
    if any(not url for url in original + refined):
        return None
    original_digests = [_image_digest(url) for url in original]
    refined_digests = [_image_digest(url) for url in refined]
    if any(digest is None for digest in original_digests + refined_digests):
        return None
    return original_digests == refined_digests


def _download_image_bytes(url):
    """Fetch a gateway-local image once; returns (bytes, mime) or None."""
    try:
        with httpx.Client(
            trust_env=False,
            timeout=httpx.Timeout(60.0, connect=5, write=15, pool=5),
        ) as client:
            response = client.get(url)
    except Exception:  # noqa: BLE001
        return None
    if response.status_code != 200 or not response.content:
        return None
    mime = (response.headers.get("content-type") or "image/png").split(";")[0].strip()
    return response.content, mime


_REFINEMENT_EDIT_SAFE = frozenset({"identical", "partial", "same_url"})


def _classify_refinement(original_body, refined_body):
    """Classify a same-chat refinement candidate against the original batch.

    Returns one of:
    - ``"ok"``: a complete batch whose bytes are verified different from the original;
    - ``"identical"``: every image has the same verified bytes (the stale image);
    - ``"partial"``: fewer images than the original batch (or flagged ``partial``);
    - ``"same_url"``: a refined URL is one of the original URLs (same image, stale);
    - ``"unverifiable"``: URLs/bytes cannot be checked, so the outcome is NOT proven
      to be a non-image; a second generation must never be sent on top of it.

    Only the deterministic "no new usable image" states in ``_REFINEMENT_EDIT_SAFE``
    may fall back to the image-edit path; ``"unverifiable"`` keeps the original.
    """
    if not isinstance(refined_body, dict):
        return "unverifiable"
    original_urls = _image_urls(original_body)
    refined_urls = _image_urls(refined_body)
    if not original_urls or refined_urls is None:
        return "unverifiable"
    if refined_body.get("partial") or len(refined_urls) < len(original_urls):
        return "partial"
    if len(refined_urls) != len(original_urls):
        return "unverifiable"
    # A URL that is shared with the original batch is the same image: reject it before
    # any digest fetch, so a stale URL can never slip through a best-effort check.
    original_set = {url for url in original_urls if url}
    if any(url and url in original_set for url in refined_urls):
        return "same_url"
    if any(not url for url in original_urls) or any(not url for url in refined_urls):
        return "unverifiable"
    same = _same_image_bytes(original_body, refined_body)
    if same is None:
        return "unverifiable"
    return "identical" if same else "ok"


def _refinement_problem(original_body, refined_body):
    """Why a refinement result must not replace the original (or None when okay)."""
    if not isinstance(refined_body, dict):
        return "invalid refinement response"
    state = _classify_refinement(original_body, refined_body)
    if state == "ok":
        return None
    if state == "identical":
        return "refinement returned identical image bytes"
    if state == "partial":
        original_count = len(original_body.get("data") or [])
        refined_count = len(refined_body.get("data") or [])
        return f"refinement returned {refined_count}/{original_count} images"
    if state == "same_url":
        return "refinement returned an image URL from the original batch"
    return "refinement image bytes could not be verified; original kept"


def _edit_refinement(ctx, acc, body, prompt, review, thinking_mode):
    """Real image edit with the original image as input (new image guaranteed)."""
    if len(body.get("data") or []) != 1:
        return None
    url = (body["data"][0] or {}).get("url")
    if not url:
        return None
    downloaded = _download_image_bytes(url)
    if not downloaded:
        return None
    raw, mime = downloaded
    ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")
    edit_prompt = quality.build_edit_prompt(prompt, (review or {}).get("issues") or [])
    try:
        response = request_edit(
            ctx.upstream(acc) + "/v1/images/edits",
            acc["api_secret"],
            raw,
            mime,
            f"original.{ext}",
            edit_prompt,
            thinking_mode=thinking_mode,
        )
    except Exception:  # noqa: BLE001
        return None
    if response.status_code != 200 or not isinstance(response.data, dict):
        return None
    return response, edit_prompt


def _overlay_error_text(errors, total):
    """Per-item text-overlay failures as one bounded job error (with the applied count)."""
    applied = max(0, int(total) - len(errors))
    prefix = f"Text overlay failed for {len(errors)} of {total} images: "
    tail = f" ({applied} of {total} overlaid)"
    detail = "; ".join(str(item) for item in errors)
    room = max(0, 350 - len(prefix) - len(tail))
    return prefix + detail[:room] + tail


def _apply_text_overlay(ctx, body, texts, job_id):
    """Compose guaranteed text into the gateway response before storage.

    Composed bytes travel as ``b64_json`` so the normal storage path keeps its
    anti-SSRF URL checks; the raw model image is kept as an audit copy.

    Per-item safe: a download or render failure is reported (with the 1-based image
    index) in the returned list of error messages and the remaining images are still
    composed; one bad item never raises or silently disappears. An empty list means
    every image was overlaid.
    """
    import base64

    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return []
    audit = pathlib.Path(ctx.DATA) / "overlay_originals" / job_id
    errors = []
    for position, item in enumerate(items):
        index = position + 1
        if not isinstance(item, dict):
            errors.append(f"image #{index}: invalid image entry")
            continue
        url = item.get("url")
        if not url:
            errors.append(f"image #{index}: no image URL to overlay")
            continue
        try:
            downloaded = _download_image_bytes(url)
        except Exception as exc:  # noqa: BLE001 - one image must not abort the batch
            errors.append(f"image #{index}: download failed ({str(exc)[:120]})")
            continue
        if not downloaded:
            errors.append(f"image #{index}: image download failed")
            continue
        raw, mime = downloaded
        try:
            composed = typography.render(raw, texts)
        except Exception as exc:  # noqa: BLE001 - keep the un-composed original
            errors.append(f"image #{index}: text render failed ({str(exc)[:120]})")
            continue
        try:
            audit.mkdir(parents=True, exist_ok=True)
            (audit / f"original-{index}.bin").write_bytes(raw)
        except OSError:
            pass
        item.pop("url", None)
        item["b64_json"] = base64.b64encode(composed).decode("ascii")
    return errors
