"""One VPS Qwen profile. Only explicit checks and desktop closure launch Chrome."""
import asyncio
import json
import logging
import math
import time
from pathlib import Path

from fastapi import Depends, HTTPException, Request

CHECK = Path("/run/nih-qwen-check.sock")
PLANS = {"free", "plus", "pro", "premium", "business", "max", "team", "enterprise", "unknown"}
STATES = {"session_ready", "login_required", "session_unverified", "challenge", "rate_limited",
          "origin_changed", "input_missing", "worker_error", "unavailable", "unchecked"}
MAX_AGE = 86400


def parse(line):
    fields = line.decode("ascii", errors="replace").strip().split()
    if len(fields) == 2 and fields[0] == "session_ready" and fields[1] in PLANS:
        return fields[0], fields[1]
    if len(fields) == 1 and fields[0] in STATES - {"session_ready", "unchecked"}:
        return fields[0], "unknown"
    return "unavailable", "unknown"


def timestamp(value):
    if type(value) in (float, int) and 0 < value < 1e11 and math.isfinite(value):
        return value
    return None


class Profile:
    def __init__(self, data, socket=CHECK):
        self.path = Path(data) / "qwen-profile.json"
        self.socket = socket
        self.job = None
        self.last_start = None
        self.save_error = False
        self.reading = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("status") in STATES and raw.get("plan") in PLANS:
                self.reading = dict(status=raw["status"], plan=raw["plan"],
                                    checked_at=timestamp(raw.get("checked_at")),
                                    verified_at=timestamp(raw.get("verified_at")))
        except (ValueError, OSError, TypeError):
            pass

    @property
    def busy(self):
        return self.job is not None and not self.job.done()

    def snapshot(self):
        item = self.reading
        verified = item.get("verified_at")
        status = item.get("status", "unchecked")
        if status == "session_ready" and (not verified or not 0 <= time.time()-verified < MAX_AGE):
            status = "stale"
        return dict(registered=bool(verified), checking=self.busy, status=status,
                    plan=item.get("plan", "unknown") if status == "session_ready" else "unknown",
                    checked_at=item.get("checked_at"), verified_at=verified, save_error=self.save_error)

    def start(self, after_login=False):
        if self.busy:
            return
        now = time.monotonic()
        if not after_login and self.last_start is not None and now-self.last_start < 30:
            raise HTTPException(429, "Please wait 30 seconds between checks.")
        self.last_start = now
        self.job = asyncio.create_task(self.check(after_login))

    async def check(self, after_login=False):
        if after_login:
            # Allow Chrome to flush and the login service to release the profile lock.
            for _ in range(32):
                await asyncio.sleep(.5)
                if not Path("/run/nih-panel-qwen/rfb").exists():
                    break
        status, plan = "unavailable", "unknown"
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_unix_connection(str(self.socket), limit=128), 4)
            try:
                status, plan = parse(await asyncio.wait_for(reader.readline(), 100))
            finally:
                writer.close()
        except (OSError, TimeoutError, ValueError):
            pass
        now = time.time()
        self.reading = dict(status=status, plan=plan, checked_at=now,
                            verified_at=now if status == "session_ready" else self.reading.get("verified_at"))
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.reading), encoding="utf-8")
            tmp.replace(self.path)
            self.save_error = False
        except OSError:
            logging.warning("Qwen profile status could not be saved")
            self.save_error = True
        return self.snapshot()


def register(app, ctx, login):
    profile = ctx.qwen_profile = Profile(ctx.DATA)

    @app.post("/api/providers/qwen/check", dependencies=[Depends(ctx.csrf_admin)], status_code=202)
    async def check(request: Request):
        if request.headers.get("origin") != login.origin:
            raise HTTPException(403, "Use the private Hub address.")
        if login.busy or Path("/run/nih-desk-qwen/rfb").exists():
            raise HTTPException(409, "Disconnect the Qwen desktop before checking.")
        if not profile.socket.is_socket():
            raise HTTPException(503, "Qwen profile checks are unavailable.")
        profile.start()
        return profile.snapshot()

    return profile
