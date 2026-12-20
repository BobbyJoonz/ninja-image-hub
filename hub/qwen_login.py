"""Launch only the isolated Qwen sign-in desktop via a fixed, private Unix socket."""
import asyncio
import hashlib
import hmac
import json
from pathlib import Path
import secrets

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

SOCKET = Path("/run/nih-qwen-login.sock")
DIRECTORY = Path("/run/nih-panel-qwen")


def owner(session):
    csrf = session.get("csrf")
    if session.get("admin") is not True or not isinstance(csrf, str) or not csrf:
        return None
    return hashlib.sha256(csrf.encode()).digest()


class QwenLogin:
    def __init__(self, origin, validate):
        self.origin = origin
        self.validate = validate
        self.profile = None
        self.busy = False
        self.pending = None
        self.writer = None
        self.timeout = None

    def close(self):
        if self.timeout:
            self.timeout.cancel()
        if self.writer:
            self.writer.close()  # EOF stops the desktop, preserving only its profile.
        self.pending = self.writer = self.timeout = None
        self.busy = False

    async def start(self, request: Request):
        identity = owner(request.session)
        if not identity or request.headers.get("origin") != self.origin:
            raise HTTPException(403, "Use your private Hub address and sign in again.")
        if (self.profile and self.profile.busy) or self.busy or any((Path("/run") / ("nih-desk-" + name) / "rfb").exists()
                            for name in ("qwen", "gemini")):
            raise HTTPException(409, "A private browser is open. Close it before trying again.")
        if not SOCKET.is_socket():
            raise HTTPException(503, "Server sign-in is unavailable. Use Qwen-Login.cmd on your PC.")
        self.busy = True
        ready = False
        try:
            reader, self.writer = await asyncio.wait_for(asyncio.open_unix_connection(str(SOCKET)), 4)
            line = await asyncio.wait_for(reader.readline(), 32)
            nonce = json.loads(line).get("nonce")
            if not isinstance(nonce, str) or not self.validate(DIRECTORY, nonce):
                raise ValueError("Invalid desktop")
            ticket = secrets.token_hex(24)
            self.pending = (ticket, identity)
            self.timeout = asyncio.get_running_loop().call_later(60, self.close)
            ready = True
            return JSONResponse({"ticket": ticket}, headers={"Cache-Control": "no-store"})
        except (OSError, ValueError, TimeoutError, AttributeError) as exc:
            raise HTTPException(503, "Could not open Qwen. Close other VPS browsers and retry.") from exc
        finally:
            if not ready:
                self.close()

    async def connect(self, ws, ticket, relay):
        identity = owner(ws.scope.get("session", {}))
        if (not self.pending or not identity or not ticket.isascii()
                or not hmac.compare_digest(self.pending[0], ticket)
                or not hmac.compare_digest(self.pending[1], identity)):
            return await ws.close(code=1008)
        self.pending = None
        self.timeout.cancel()
        try:
            await relay(ws, DIRECTORY)
        except (OSError, RuntimeError, TimeoutError):
            pass
        finally:
            self.close()
            if self.profile:
                self.profile.start(after_login=True)


def register(app, ctx, origin, validate):
    login = QwenLogin(origin, validate)
    app.post("/api/providers/qwen/login", dependencies=[Depends(ctx.csrf_admin)])(login.start)
    if hasattr(ctx, "DATA"):
        from . import qwen_profile
        login.profile = qwen_profile.register(app, ctx, login)
    return login
