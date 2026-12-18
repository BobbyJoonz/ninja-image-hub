"""Auto-login TOTP preservation and corrupt-file reporting.

Audit finding: the login dialog opens with an empty TOTP field, so saving a new
password sent ``totp_secret: ""`` and ``set_auto_login`` overwrote the stored secret
with an empty string. The next auto-login then failed 2FA. Empty now means "keep the
secret already stored"; only ``clear_totp=True`` (or a non-empty replacement) changes it.
"""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import auth, build_hub  # noqa: E402

TOTP = "JBSWY3DPEHPK3PXP"
OTHER_TOTP = "GEZDGNBVGY3TQOJQ"


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        ctx.stop_scheduler()
        yield client, ctx
    ctx.engine.dispose()
    sys.modules.pop("app", None)


def _create(client, headers, **payload):
    payload.setdefault("autostart", False)
    response = client.post("/api/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _put(client, headers, account_id, **body):
    return client.put(
        f"/api/accounts/{account_id}/auto-login", headers=headers, json=body
    )


def _stored(ctx, account_id):
    """Decoded stored credentials (DPAPI-sealed on Windows, legacy plaintext otherwise)."""
    from hub import accounts

    return accounts.read_auto_login(ctx, account_id) or {}


def _account_row(client, account_id):
    rows = client.get("/api/accounts").json()
    return next(row for row in rows if row["id"] == account_id)


def test_saving_a_new_password_keeps_the_stored_totp(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Totp keep")["id"]

    first = _put(
        client,
        h,
        aid,
        email="bot@example.com",
        password="old password",
        totp_secret="JBSW Y3DP EHPK 3PXP",
    )
    assert first.status_code == 200, first.text
    assert first.json()["has_totp"] is True
    assert _stored(ctx, aid)["totp_secret"] == TOTP

    # The dialog never shows the secret: saving a new password sends an empty field.
    second = _put(
        client, h, aid, email="bot@example.com", password="new password", totp_secret=""
    )
    assert second.status_code == 200, second.text
    assert second.json()["has_totp"] is True
    stored = _stored(ctx, aid)
    assert stored["totp_secret"] == TOTP
    assert stored["password"] == "new password"

    # Omitting the field entirely means the same thing as an empty field.
    third = _put(client, h, aid, email="bot@example.com", password="newest password")
    assert third.status_code == 200, third.text
    assert third.json()["has_totp"] is True
    assert _stored(ctx, aid)["totp_secret"] == TOTP

    status = client.get(f"/api/accounts/{aid}/auto-login")
    assert status.status_code == 200
    assert status.json() == {
        "configured": True,
        "email": "bot@example.com",
        "has_totp": True,
    }
    # The worker environment still receives the preserved secret.
    from hub.workers import worker_env

    env = worker_env(ctx, ctx.query_account(aid))
    assert env["CHATGPT_TOTP_SECRET"] == TOTP
    assert env["CHATGPT_PASSWORD"] == "newest password"


def test_clear_totp_removes_the_secret_and_wins_over_a_replacement(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Totp clear")["id"]
    assert _put(
        client, h, aid, email="clear@example.com", password="pw", totp_secret=TOTP
    ).status_code == 200

    # clear_totp=True stores an empty TOTP even if a secret is also sent.
    cleared = _put(
        client,
        h,
        aid,
        email="clear@example.com",
        password="pw",
        totp_secret=OTHER_TOTP,
        clear_totp=True,
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["has_totp"] is False
    assert _stored(ctx, aid)["totp_secret"] == ""
    assert client.get(f"/api/accounts/{aid}/auto-login").json()["has_totp"] is False

    # A later blank save must not resurrect a secret (there is none to keep).
    again = _put(client, h, aid, email="clear@example.com", password="pw2")
    assert again.status_code == 200, again.text
    assert again.json()["has_totp"] is False
    assert _stored(ctx, aid)["totp_secret"] == ""


def test_new_non_empty_totp_replaces_and_invalid_values_are_rejected(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Totp replace")["id"]
    assert _put(
        client, h, aid, email="replace@example.com", password="pw", totp_secret=TOTP
    ).status_code == 200

    bad = _put(
        client,
        h,
        aid,
        email="replace@example.com",
        password="pw",
        totp_secret="not base32 !!!",
    )
    assert bad.status_code == 422
    assert _stored(ctx, aid)["totp_secret"] == TOTP

    replaced = _put(
        client,
        h,
        aid,
        email="replace@example.com",
        password="pw",
        totp_secret="gezd gnbv gy3t qojq",
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["has_totp"] is True
    assert _stored(ctx, aid)["totp_secret"] == OTHER_TOTP

    status = client.get(f"/api/accounts/{aid}/auto-login").json()
    assert status["has_totp"] is True and status["configured"] is True


def test_email_and_password_validation_still_applies(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Totp validate")["id"]
    assert _put(client, h, aid, email="not-an-email", password="pw").status_code == 422
    assert _put(client, h, aid, email="a@b.co", password="").status_code == 422
    assert (
        _put(client, h, aid, email="a@b.co", password="line\nbreak").status_code == 422
    )
    assert (
        _put(client, h, aid, email="a@b.co", password="pw", totp_secret="!!").status_code
        == 422
    )
    path = ctx.DATA / "accounts" / aid / "auto-login.json"
    assert not path.exists()


def test_corrupt_file_reports_an_error_and_is_not_configured(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Corrupt")["id"]
    assert _put(
        client, h, aid, email="corrupt@example.com", password="pw", totp_secret=TOTP
    ).status_code == 200
    path = ctx.DATA / "accounts" / aid / "auto-login.json"
    path.write_text("{this is not json", encoding="utf-8")

    status = client.get(f"/api/accounts/{aid}/auto-login")
    assert status.status_code == 200
    payload = status.json()
    assert payload["configured"] is False
    assert payload["has_totp"] is False
    assert payload["email"] is None
    assert "unreadable" in payload["error"].lower()
    assert "save them again" in payload["error"].lower()

    # The card must not claim auto-login is saved while the file cannot be read.
    assert _account_row(client, aid)["auto_login_configured"] is False

    # A valid file (even without TOTP) is configured; a file only missing the password
    # is not, because read_auto_login would refuse it too.
    path.write_text('{"email": "corrupt@example.com"}', encoding="utf-8")
    assert _account_row(client, aid)["auto_login_configured"] is False
    path.write_text(
        json.dumps({"email": "corrupt@example.com", "password": "pw"}),
        encoding="utf-8",
    )
    row = client.get(f"/api/accounts/{aid}/auto-login").json()
    assert row["configured"] is True and row["has_totp"] is False
    assert _account_row(client, aid)["auto_login_configured"] is True

    # Saving over a corrupt file works and reports the real TOTP state.
    fixed = _put(
        client, h, aid, email="corrupt@example.com", password="pw", totp_secret=TOTP
    )
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["has_totp"] is True
    assert client.get(f"/api/accounts/{aid}/auto-login").json()["configured"] is True
    assert _account_row(client, aid)["auto_login_configured"] is True


def test_hand_edited_invalid_totp_is_not_carried_forward(hub):
    client, ctx = hub
    h = auth(client)
    aid = _create(client, h, name="Hand edited")["id"]
    assert _put(
        client, h, aid, email="hand@example.com", password="pw", totp_secret=TOTP
    ).status_code == 200
    path = ctx.DATA / "accounts" / aid / "auto-login.json"
    path.write_text(
        json.dumps(
            {"email": "hand@example.com", "password": "pw", "totp_secret": "!!!not-totp"}
        ),
        encoding="utf-8",
    )

    # The stored value is unusable; a blank save drops it instead of copying garbage.
    saved = _put(client, h, aid, email="hand@example.com", password="pw")
    assert saved.status_code == 200, saved.text
    assert saved.json()["has_totp"] is False
    assert _stored(ctx, aid)["totp_secret"] == ""


def test_secrets_never_appear_in_status_responses_or_audit(hub):
    client, _ = hub
    h = auth(client)
    aid = _create(client, h, name="Secrets")["id"]
    password = "correct horse battery staple"
    saved = _put(
        client,
        h,
        aid,
        email="secret@example.com",
        password=password,
        totp_secret=TOTP,
    )
    assert saved.status_code == 200
    status = client.get(f"/api/accounts/{aid}/auto-login")
    accounts = client.get("/api/accounts")
    audit = client.get("/api/control/audit?limit=20")
    for response in (saved, status, accounts, audit):
        assert password not in response.text
        assert TOTP not in response.text
    assert "password" not in status.text
    entries = [a for a in audit.json() if a["action"] == "account.auto_login"]
    assert entries, audit.text
    detail = json.loads(entries[0]["detail"])
    assert detail == {"account_id": aid, "has_totp": True}


def test_duplicate_email_rules_still_hold_for_other_accounts(hub):
    client, ctx = hub
    h = auth(client)
    a = _create(client, h, name="Dup A")["id"]
    b = _create(client, h, name="Dup B")["id"]
    assert _put(
        client, h, a, email="shared@example.com", password="one", totp_secret=TOTP
    ).status_code == 200
    # A second account cannot save auto-login for the same e-mail, with or without TOTP.
    dup = _put(
        client, h, b, email="SHARED@example.com", password="two", totp_secret=OTHER_TOTP
    )
    assert dup.status_code == 409
    assert "already" in dup.json()["detail"].lower()
    assert not (ctx.DATA / "accounts" / b / "auto-login.json").exists()
    # The owning account can still update its own credentials (blank TOTP keeps it).
    own = _put(client, h, a, email="shared@example.com", password="three")
    assert own.status_code == 200, own.text
    assert own.json()["has_totp"] is True
    assert _stored(ctx, a)["totp_secret"] == TOTP
