"""Gateway error classification, independent of scheduling.

`unknown` used to swallow every 5xx. These helpers turn the gateway's structured body into
either a proven failure (nothing usable was delivered) or a genuine unknown.
"""

from collections.abc import Mapping
from typing import TypedDict

# Gateway error kinds that prove nothing usable was delivered: validation/login/page-load/
# composer-upload failures happen before the prompt is sent, and policy/refusal or an
# explicit "generation failed" turn means the provider itself reported no image. These are
# terminal failures, not upstream-uncertain outcomes. Anything else (timeout, server_error,
# empty kind) stays `unknown` so it is never re-submitted automatically.
CERTAIN_GATEWAY_FAILURE_KINDS: frozenset[str] = frozenset(
    {
        "invalid_request",
        "unauthorized",
        "page_load_failed",
        "login_failed",
        "login_required",
        "upload_failed",
        "queue_full",
        "policy_violation",
        "refused",
        "image_generation_failed",
        "generation_failed",
        # Reuse/refine turn produced no new container: the old image is still in the chat
        # and nothing usable was delivered, so the Hub can switch to the real edit path.
        "no_new_image",
        # The requested conversation could not be opened (404) — deterministic, nothing
        # was submitted to the model, so a quality fallback to a real edit is safe.
        "conversation_not_found",
        # Playwright could not launch/keep the browser (500 server_error with a
        # browserType.launch / "Target page, context or browser has been closed" body).
        # The request never reached the provider, so it is a certain pre-send failure.
        "browser_launch_failed",
        # Gateway exhausted its own fallback tiers for a quota-limited tier (e.g. Pro image
        # quota reached): it reports HTTP 503 `tier_limit` only after its internal retry made
        # no usable image. Nothing was delivered; a whole-account 30-min rate-limit cooldown
        # would be wrong (the service itself is fine, only one tier is out of quota), so the
        # Hub records a known `failed` with no auto-retry and no cooldown. Live 2026-12-18:
        # the usage-limit text was reported as `rate_limit` (429) for the default High tier;
        # this covers the Pro-tier path (`thinking_effort=pro` -> gateway `tier_limit`).
        "tier_limit",
        # ChatGPT ended the turn with reasoning only (the reply stream closed with no answer
        # text and the conversation stopped changing). The gateway already retried once in a
        # fresh chat and returned `empty_turn` (HTTP 502) only after that: no image exists,
        # so it is a known provider-side failure, not an uncertain timeout; no auto-retry.
        "empty_turn",
    }
)

# Operator guidance for the gateway login blockers surfaced as ``session_blocker``.
# Persian, because the operator-facing docs are Persian; UI labels stay in English.
BLOCKER_GUIDANCE: dict[str, str] = {
    "device_verification": (
        "OpenAI تأیید ایمیل (e-mail verification) را خواسته است — در صفحهٔ ورود "
        "«Continue with password» را بزنید یا ایمیل را تأیید کنید"
    ),
    "mfa_required": (
        "کد 2FA خواسته یا رد شده است — رمز TOTP ذخیره‌شده را بررسی کنید "
        "یا MFA را در صفحهٔ ورود کامل کنید"
    ),
    "cloudflare_challenge": "چالش Cloudflare — /login را باز کنید و آن را دستی کامل کنید",
    "credentials_rejected": (
        "ایمیل/رمز ذخیره‌شده رد شد — اطلاعات ورود خودکار (auto-login) را به‌روزرسانی کنید"
    ),
    "session_unverifiable": (
        "نشست تأیید نشد — «Refresh status» را بزنید یا دوباره وارد شوید"
    ),
    "workspace_choice_required": (
        "صفحهٔ انتخاب ورک‌اسپیس نمایش داده شد و ورک‌اسپیس شخصی/عادی خودکار پیدا نشد — "
        "از /login ورک‌اسپیس Personal (نه Business) را انتخاب کنید"
    ),
}

BLOCKER_GUIDANCE_GENERIC: str = (
    "علت مسدود بودن ورود مشخص نیست — صفحهٔ /login را باز کنید و وضعیت را بررسی کنید"
)


def blocker_guidance(blocker: str | None) -> str:
    """Short operator hint for a login blocker; unknown/empty falls back to generic."""
    normalized = str(blocker or "").strip().lower()
    return BLOCKER_GUIDANCE.get(normalized, BLOCKER_GUIDANCE_GENERIC)


class GatewayFailure(TypedDict):
    status: int
    kind: str
    message: str
    blocker: str
    certain_failure: bool


def parse_gateway_failure(status: int, data: object) -> GatewayFailure:
    """Extract error_kind/message/login_blocker from a gateway error body.

    The gateway returns these at the top level; older builds only had `error.message`, so
    a couple of narrow message fallbacks keep the classification useful after upgrades.
    Deliberately conservative: an unknown kind must stay unknown.
    """
    body: Mapping[str, object] = data if isinstance(data, Mapping) else {}
    error_raw = body.get("error")
    error: Mapping[str, object] = error_raw if isinstance(error_raw, Mapping) else {}
    kind = str(body.get("error_kind") or "").strip().lower()
    message = str(error.get("message") or "").strip()
    blocker = str(body.get("login_blocker") or "").strip()
    if kind in {"","server_error"} and message.lower().startswith(
        'chatgpt reported "image generation failed"'
    ):
        kind = "image_generation_failed"
    if kind in {"", "server_error"} and "no new image was generated" in message.lower():
        kind = "no_new_image"
    if kind in {"", "server_error"} and message:
        lowered_message = message.lower()
        if (
            "browsertype.launch" in lowered_message
            or "browser has been closed" in lowered_message
            or "target page, context or browser has been closed" in lowered_message
        ):
            # Playwright launch/close failure: nothing was sent upstream, so the Hub can
            # mark the job failed (safe to re-submit) instead of unknown.
            kind = "browser_launch_failed"
    if not kind and message:
        lowered = message.lower()
        if "ended the turn without an answer" in lowered or "answer stopped unfinished" in lowered:
            # Older gateway builds only had the message for an empty turn (HTTP 502).
            kind = "empty_turn"
        elif "pro tier limit" in lowered:
            # Older gateway builds only had the message for an exhausted Pro tier.
            kind = "tier_limit"
        elif "page did not load" in lowered or "content failed to load" in lowered:
            kind = "page_load_failed"
        elif "not logged in" in lowered or "login required" in lowered:
            kind = "login_failed"
        elif "upload failed" in lowered or "could not attach" in lowered:
            kind = "upload_failed"
    return {
        "status": int(status),
        "kind": kind,
        "message": message[:300],
        "blocker": blocker[:120],
        "certain_failure": kind in CERTAIN_GATEWAY_FAILURE_KINDS,
    }


def gateway_failure_text(failure: GatewayFailure) -> str:
    label = failure["kind"] or "gateway_error"
    detail = f"Gateway {label} (HTTP {failure['status']})"
    if failure["message"]:
        detail += f": {failure['message']}"
    if failure["blocker"]:
        detail += f" [login blocker: {failure['blocker']}]"
    if failure["certain_failure"]:
        detail += ". Nothing was delivered to the gallery; safe to re-submit this prompt."
    else:
        detail += ". Outcome uncertain; check the account manually before retry."
    return detail[:350]
