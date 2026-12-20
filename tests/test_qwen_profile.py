import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from hub import qwen_profile as q


@pytest.mark.parametrize("reply", [b"session_ready", b"session_ready custom", b"data", b"session_ready free extra", b"", b"\xff"])
def test_fail_closed(reply):
    assert q.parse(reply) == ("unavailable", "unknown")


def test_saved_check_and_failure(tmp_path):
    async def run():
        profile = q.Profile(tmp_path)
        reader = AsyncMock()
        writer = MagicMock()
        with patch.object(asyncio, "open_unix_connection", AsyncMock(return_value=(reader, writer)), create=True) as connection:
            reader.readline.return_value = b"session_ready free\n"
            profile.start()
            job = profile.job
            profile.start()
            assert profile.busy and profile.job == job
            await job
            assert connection.await_count == 1
            assert writer.close.call_count == 1
            assert profile.snapshot()["plan"] == "free"
            assert q.Profile(tmp_path).snapshot()["registered"]
            with pytest.raises(HTTPException) as err:
                profile.start()
            assert err.value.status_code == 429
            with patch.object(time, "time", return_value=time.time()+86401):
                assert profile.snapshot()["status"] == "stale"
            reader.readline.return_value = b"login_required\n"
            await profile.check()
            assert profile.snapshot()["registered"]
            assert profile.snapshot()["plan"] == "unknown"
            assert profile.snapshot()["status"] == "login_required"
            connection.side_effect = TimeoutError()
            await profile.check()
            assert q.Profile(tmp_path).snapshot()["status"] == "unavailable"
            assert set(json.loads(profile.path.read_text())) == {"verified_at","checked_at","status","plan"}
    asyncio.run(run())


def test_no_profile_for_failed_check(tmp_path):
    p = q.Profile(tmp_path)
    p.path.write_text("invalid")
    assert not q.Profile(tmp_path).snapshot()["registered"]
    with patch.object(asyncio, "open_unix_connection", AsyncMock(side_effect=OSError()), create=True):
        asyncio.run(p.check())
    assert not p.snapshot()["registered"]


def test_check_guards(tmp_path):
    app = FastAPI()
    login = SimpleNamespace(origin="https://private.example",busy=True)
    def guard():
        raise HTTPException(401)
    profile = q.register(app, SimpleNamespace(DATA=tmp_path,csrf_admin=guard),login)
    url = "/api/providers/qwen/check"
    with TestClient(app) as c:
        assert c.post(url).status_code == 401
        app.dependency_overrides[guard] = lambda: None
        assert c.post(url).status_code == 403
        c.headers.update({"Origin":login.origin})
        assert c.post(url).status_code == 409
        login.busy = False
        profile.socket = tmp_path/"missing"
        assert c.post(url).status_code == 503
