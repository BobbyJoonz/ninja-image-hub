from types import SimpleNamespace
import pytest
from helpers import build_hub, TestClient
from hub import security


def test_salted_panel_login(monkeypatch, tmp_path):
    supplied = "fixture!"
    value = security.admin_verifier(supplied)
    second = security.admin_verifier(supplied)
    assert value != second and supplied not in value
    _, ctx = build_hub(monkeypatch, tmp_path, password=value)
    def key(v):
        return security.panel_session_key(SimpleNamespace(ADMIN_PASSWORD=v, SESSION_SECRET="a"*64))
    assert key(value) != key(second)
    with TestClient(ctx.app) as client:
        for invalid in [value, "wrong"]:
            assert client.post("/api/auth/login", json={"password":invalid}).status_code == 401
        assert client.post("/api/auth/login", json={"password":supplied}).status_code == 200
        assert client.get("/api/auth/me").json()["authenticated"] is True


def test_invalid_verifier():
    with pytest.raises(ValueError):
        security.admin_verifier("")
    with pytest.raises(ValueError):
        security.panel_session_key(SimpleNamespace(ADMIN_PASSWORD="nih-scrypt-v1:invalid"))
