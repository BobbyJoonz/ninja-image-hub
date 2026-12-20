import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from hub import qwen_login as q


ORIGIN = "https://hub.example.ts.net:9443"


def test_access_and_origin(monkeypatch):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-key")
    @app.get("/test")
    def sign_in(request: Request):
        request.session.update(admin=True, csrf="ok")

    def guard(request: Request):
        if request.session.get("admin") is not True:
            raise HTTPException(401)
        if request.headers.get("x-csrf-token") != request.session["csrf"]:
            raise HTTPException(403)

    monkeypatch.setattr(q, "SOCKET", MagicMock(is_socket=lambda: False))
    q.register(app, SimpleNamespace(csrf_admin=guard), ORIGIN, lambda *_: False)
    url = "/api/providers/qwen/login"
    with TestClient(app) as c:
        assert c.get(url).status_code == 405
        assert c.post(url).status_code == 401
        c.get("/test")
        assert c.post(url).status_code == 403
        c.headers.update({"x-csrf-token": "ok"})
        assert c.post(url, headers={"Origin": "https://bad.example"}).status_code == 403
        assert c.post(url, headers={"Origin": ORIGIN}).status_code == 503


def test_ticket_and_cleanup(monkeypatch):
    async def check():
        request = SimpleNamespace(session=dict(admin=True, csrf="ok"), headers=dict(origin=ORIGIN))
        monkeypatch.setattr(q, "SOCKET", MagicMock(is_socket=lambda: True))
        reader = AsyncMock()
        writer = MagicMock()
        monkeypatch.setattr(asyncio, "open_unix_connection", AsyncMock(return_value=(reader, writer)), raising=False)
        reader.readline.return_value = b'{}'
        login = q.QwenLogin(ORIGIN, lambda path, nonce: nonce == "valid")
        with pytest.raises(HTTPException) as bad:
            await login.start(request)
        assert bad.value.status_code == 503 and not login.busy
        writer.close.assert_called_once()
        reader.readline.return_value = b'{"nonce":"valid"}'
        response = await login.start(request)
        assert response.headers["cache-control"] == "no-store"
        token = json.loads(response.body)["ticket"]
        assert len(token) == 48
        with pytest.raises(HTTPException) as busy:
            await login.start(request)
        assert busy.value.status_code == 409
        relay = AsyncMock()
        ws = SimpleNamespace(scope=dict(session=dict(admin=True,csrf="other")),close=AsyncMock())
        await login.connect(ws,token,relay)
        ws.scope["session"] = request.session
        await login.connect(ws,"x"*48,relay)
        assert ws.close.await_count == 2 and not relay.called
        await login.connect(ws,token,relay)
        assert not login.busy
        await login.connect(ws,token,relay)
        relay.assert_awaited_once_with(ws,q.DIRECTORY)
        assert ws.close.await_count == 3 and writer.close.call_count == 2
        await login.start(request)
        login.close()
        assert login.pending is None and not login.busy and writer.close.call_count == 3
    asyncio.run(check())
