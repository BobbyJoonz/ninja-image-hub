import hmac
import math
import secrets
import threading
import time
from fastapi import Header, HTTPException, Request
from .schemas import LoginBody


# Admin login throttle: 6 failed attempts per IP inside a 10-minute rolling window.
# The counters live in memory only (single Uvicorn worker), so a panel restart resets
# them; that is accepted because the panel is a loopback/SSH-tunnel UI.
LOGIN_MAX_FAILURES = 6
LOGIN_WINDOW_SECONDS = 600
LOGIN_MAX_TRACKED_IPS = 1000
_LOGIN_LOCK = threading.Lock()


def secret_bytes(value) -> bytes:
    """UTF-8 bytes for constant-time comparison.

    ``hmac.compare_digest`` raises TypeError for non-ASCII *str* arguments, and a lone
    surrogate from a crafted JSON escape raises UnicodeEncodeError. Both turned an
    invalid credential into HTTP 500 (and skipped the failed-attempt accounting), so all
    secret comparisons go through this helper and compare bytes.
    """
    return str(value).encode("utf-8", "surrogatepass")


def _client_ip(request) -> str:
    """Caller address, or ``"unknown"`` when the transport exposes none."""
    client = getattr(request, "client", None)
    host = getattr(client, "host", None) if client is not None else None
    host = str(host or "").strip()
    return host or "unknown"


def _prune_login_failures(failures: dict, now: float) -> None:
    """Drop expired attempts and bound memory by keeping the most recent IPs only."""
    for ip in list(failures):
        recent = [t for t in failures[ip] if now - t < LOGIN_WINDOW_SECONDS]
        if recent:
            failures[ip] = recent
        else:
            failures.pop(ip, None)
    overflow = len(failures) - LOGIN_MAX_TRACKED_IPS
    if overflow > 0:
        oldest = sorted(failures, key=lambda ip: max(failures[ip]))[:overflow]
        for ip in oldest:
            failures.pop(ip, None)


def _retry_after_seconds(recent: list[float], now: float) -> int:
    """Seconds until the oldest counted failure leaves the rolling window."""
    oldest = min(recent)
    return max(1, math.ceil(oldest + LOGIN_WINDOW_SECONDS - now))


def require_admin(ctx, request: Request):
    if request.session.get("admin") is not True:
        raise HTTPException(status_code=401, detail="Please sign in.")


def csrf_admin(ctx, request: Request):
    ctx.require_admin(request)
    val = request.headers.get("x-csrf-token", "")
    if not val or not hmac.compare_digest(
        secret_bytes(request.session.get("csrf", "")), secret_bytes(val)
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")


def require_agent(ctx, authorization: str | None = Header(default=None)):
    if (
        not ctx.AGENT_API_KEY
        or not authorization
        or (not authorization.startswith("Bearer "))
    ):
        raise HTTPException(status_code=401, detail="Invalid agent token.")
    if not hmac.compare_digest(
        secret_bytes(authorization[7:]), secret_bytes(ctx.AGENT_API_KEY)
    ):
        raise HTTPException(status_code=401, detail="Invalid agent token.")


def login(ctx, body: LoginBody, request: Request):
    ip = _client_ip(request)
    with _LOGIN_LOCK:
        now = time.time()
        _prune_login_failures(ctx.login_failures, now)
        recent = ctx.login_failures.get(ip, [])
        if len(recent) >= LOGIN_MAX_FAILURES:
            retry_after = _retry_after_seconds(recent, now)
            raise HTTPException(
                429,
                f"Too many attempts; retry after {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )
        if not hmac.compare_digest(
            secret_bytes(body.password), secret_bytes(ctx.ADMIN_PASSWORD)
        ):
            ctx.login_failures[ip] = recent + [now]
            _prune_login_failures(ctx.login_failures, now)
            raise HTTPException(401, "Incorrect password.")
        ctx.login_failures.pop(ip, None)
    request.session.clear()
    request.session.update({"admin": True, "csrf": secrets.token_urlsafe(32)})
    return {"ok": True, "csrf": request.session["csrf"]}


def me(ctx, request: Request):
    return {
        "authenticated": request.session.get("admin") is True,
        "csrf": (
            request.session.get("csrf", "") if request.session.get("admin") else None
        ),
    }


def logout(ctx, request: Request):
    request.session.clear()
    return {"ok": True}
