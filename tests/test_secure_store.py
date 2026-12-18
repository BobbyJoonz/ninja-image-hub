"""Auto-login credentials at rest: DPAPI envelope, legacy migration and API hygiene.

The file is owner-only already; on Windows it must additionally be sealed with DPAPI so a
copied data directory / backup without the user profile is unreadable. The envelope and
legacy plaintext read path are tested deterministically with a fake protector on every
platform; the real DPAPI roundtrip runs only on Windows.
"""

import json
import os

import pytest
from starlette.testclient import TestClient

from helpers import auth, build_hub
from hub import accounts, secure_store, worker_setup

EMAIL = "person@example.test"
PASSWORD = "S3cret-Value-123!"
TOTP = "JBSWY3DPEHPK3PXP"


def _fake_protect(data: bytes) -> bytes:
    return b"SEAL:" + bytes(data)[::-1]


def _fake_unprotect(data: bytes) -> bytes | None:
    if not data.startswith(b"SEAL:"):
        return None
    return data[5:][::-1]


@pytest.fixture()
def fake_seal(monkeypatch):
    monkeypatch.setattr(secure_store, "protect_bytes", _fake_protect)
    monkeypatch.setattr(secure_store, "unprotect_bytes", _fake_unprotect)
    return secure_store


def _hub(monkeypatch, tmp_path):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    return module, ctx


def _add(client, h, name="Sealed"):
    return client.post(
        "/api/accounts", json={"name": name, "autostart": False}, headers=h
    ).json()["id"]


def _path(ctx, aid):
    return ctx.DATA / "accounts" / aid / accounts.AUTO_LOGIN_FILENAME


def _put(client, h, aid, email=EMAIL, password=PASSWORD, totp=TOTP):
    return client.put(
        f"/api/accounts/{aid}/auto-login",
        json={"email": email, "password": password, "totp_secret": totp},
        headers=h,
    )


def test_envelope_roundtrip_hides_plaintext(fake_seal):
    payload = {"email": EMAIL, "password": PASSWORD, "totp_secret": TOTP}
    encoded = secure_store.encode_credentials(payload)
    assert secure_store.is_protected(encoded)
    assert encoded["v"] == secure_store.ENVELOPE_VERSION
    blob = json.dumps(encoded)
    assert PASSWORD not in blob and TOTP not in blob and EMAIL not in blob
    assert secure_store.decode_credentials(encoded) == payload


def test_legacy_plaintext_and_bad_envelopes(fake_seal):
    plain = {"email": EMAIL, "password": PASSWORD, "totp_secret": ""}
    assert secure_store.decode_credentials(plain) == plain  # legacy file still readable
    assert secure_store.is_protected(plain) is False
    assert secure_store.decode_credentials(None) is None
    assert secure_store.decode_credentials([1, 2]) is None
    assert secure_store.decode_credentials({"v": 2, "dpapi": "x"}) is None
    assert secure_store.decode_credentials({"v": 1, "dpapi": "!!!not-base64"}) is None
    assert secure_store.decode_credentials({"v": 1, "dpapi": "AAAA"}) is None  # bad seal
    # Wrong/failed unprotect -> None, never an exception.
    fake_seal.unprotect_bytes = lambda data: None
    encoded = {"v": 1, "dpapi": "QUJD"}
    assert secure_store.decode_credentials(encoded) is None
    # Valid seal with non-JSON inner payload -> None.
    fake_seal.unprotect_bytes = lambda data: b"not-json"
    assert secure_store.decode_credentials(encoded) is None


def test_encode_falls_back_to_plaintext_without_protection(monkeypatch, fake_seal):
    monkeypatch.setattr(secure_store, "protect_bytes", lambda data: None)
    payload = {"email": EMAIL, "password": PASSWORD, "totp_secret": TOTP}
    encoded = secure_store.encode_credentials(payload)
    assert encoded == payload and "dpapi" not in encoded


def test_set_auto_login_seals_file_and_api_never_returns_secrets(fake_seal, monkeypatch, tmp_path):
    module, ctx = _hub(monkeypatch, tmp_path)
    with TestClient(module.app) as client:
        h = auth(client)
        aid = _add(client, h)
        res = _put(client, h, aid)
        assert res.status_code == 200
        body = res.json()
        assert body["configured"] is True and body["has_totp"] is True
        assert PASSWORD not in json.dumps(body) and TOTP not in json.dumps(body)
        raw_text = _path(ctx, aid).read_text(encoding="utf-8")
        raw = json.loads(raw_text)
        assert raw["v"] == 1 and "dpapi" in raw
        assert PASSWORD not in raw_text and TOTP not in raw_text and EMAIL not in raw_text

        status = client.get(f"/api/accounts/{aid}/auto-login", headers=h)
        assert status.status_code == 200
        info = status.json()
        assert info["configured"] is True and info["has_totp"] is True
        assert PASSWORD not in json.dumps(info) and TOTP not in json.dumps(info)

        # worker_env decrypts the sealed file and passes only the CHATGPT_* values.
        acc = ctx.query_account(aid)
        env = worker_setup.worker_env(ctx, acc)
        assert env["CHATGPT_EMAIL"] == EMAIL
        assert env["CHATGPT_PASSWORD"] == PASSWORD
        assert env["CHATGPT_TOTP_SECRET"] == TOTP
        assert "APP_SECRET" not in env and "ADMIN_PASSWORD" not in env
        assert "DATABASE_URL" not in env and "AGENT_API_KEY" not in env

        # Uniqueness check reads through the seal.
        other = _add(client, h, "Other")
        dup = _put(client, h, other, email=EMAIL, password="another-password!")
        assert dup.status_code == 409

        # Keeping the TOTP with a blank replacement still works on the sealed file.
        keep = client.put(
            f"/api/accounts/{aid}/auto-login",
            json={"email": EMAIL, "password": "new-password-value"},
            headers=h,
        )
        assert keep.status_code == 200 and keep.json()["has_totp"] is True
        assert accounts.read_auto_login(ctx, aid)["password"] == "new-password-value"
        assert accounts.read_auto_login(ctx, aid)["totp_secret"] == TOTP


def test_legacy_plaintext_file_is_migrated_on_read(fake_seal, monkeypatch, tmp_path):
    module, ctx = _hub(monkeypatch, tmp_path)
    with TestClient(module.app) as client:
        h = auth(client)
        aid = _add(client, h)
        path = _path(ctx, aid)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"email": EMAIL, "password": PASSWORD, "totp_secret": TOTP}),
            encoding="utf-8",
        )
        info = client.get(f"/api/accounts/{aid}/auto-login", headers=h).json()
        assert info["configured"] is True and info["email"] == EMAIL
        raw_text = path.read_text(encoding="utf-8")
        raw = json.loads(raw_text)
        assert raw["v"] == 1 and "dpapi" in raw
        assert PASSWORD not in raw_text and EMAIL not in raw_text
        assert accounts.read_auto_login(ctx, aid)["password"] == PASSWORD


def test_corrupt_sealed_file_is_reported_but_never_crashes(fake_seal, monkeypatch, tmp_path):
    module, ctx = _hub(monkeypatch, tmp_path)
    with TestClient(module.app) as client:
        h = auth(client)
        aid = _add(client, h)
        path = _path(ctx, aid)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"v": 1, "dpapi": "QUJD"}), encoding="utf-8"
        )
        info = client.get(f"/api/accounts/{aid}/auto-login", headers=h).json()
        assert info["configured"] is False
        assert "unreadable" in (info.get("error") or "")
        assert accounts.read_auto_login(ctx, aid) is None
        # worker_env simply passes empty credentials.
        env = worker_setup.worker_env(ctx, ctx.query_account(aid))
        assert env["CHATGPT_EMAIL"] == "" and env["CHATGPT_PASSWORD"] == ""


def test_plaintext_fallback_when_dpapi_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(secure_store, "protect_bytes", lambda data: None)
    monkeypatch.setattr(secure_store, "unprotect_bytes", lambda data: None)
    module, ctx = _hub(monkeypatch, tmp_path)
    with TestClient(module.app) as client:
        h = auth(client)
        aid = _add(client, h)
        assert _put(client, h, aid).status_code == 200
        raw = json.loads(_path(ctx, aid).read_text(encoding="utf-8"))
        # Non-Windows fallback: plaintext payload, still owner-only on POSIX (0600).
        assert "dpapi" not in raw and raw["email"] == EMAIL
        if os.name != "nt":
            assert oct(_path(ctx, aid).stat().st_mode & 0o777) == "0o600"
        assert accounts.read_auto_login(ctx, aid)["password"] == PASSWORD


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI only")
def test_real_dpapi_roundtrip_and_tamper_failure():
    raw = b'{"email":"a@b.test","password":"secret"}'
    sealed = secure_store.protect_bytes(raw)
    assert sealed and sealed != raw and b"secret" not in sealed
    assert secure_store.unprotect_bytes(sealed) == raw
    assert secure_store.unprotect_bytes(sealed[:-1] + bytes([sealed[-1] ^ 0xFF])) is None
    assert secure_store.unprotect_bytes(b"not-a-dpapi-blob") is None
