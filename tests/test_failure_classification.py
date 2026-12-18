"""Failure classification: pre-submit/known failures are failed, true ambiguity is unknown."""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from helpers import auth
from hub import execution

def _failed_job(client, ctx, monkeypatch, response, account):
    h = auth(client)
    ctx.stop_scheduler()
    job = client.post(
        "/api/generate",
        json={"account_id": account["id"], "prompt": "failure classification probe"},
        headers=h,
    ).json()
    monkeypatch.setattr(ctx, "process_state", lambda a: "running")
    monkeypatch.setattr(ctx, "upstream_probe", lambda a: True)
    monkeypatch.setattr(execution, "request_generation", lambda *a, **k: response)
    ctx.execute_job(job["id"], ctx.query_account(account["id"]), "probe", "1:1", "draft", 1)
    return client.get(f"/api/jobs/{job['id']}").json()


@pytest.mark.parametrize(
    "kind",
    [
        "page_load_failed",
        "invalid_request",
        "upload_failed",
        "policy_violation",
        "image_generation_failed",
        "no_new_image",
        "conversation_not_found",
    ],
)
def test_certain_gateway_failures_are_failed(loaded, monkeypatch, kind):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Fail", "autostart": False}, headers=h).json()
    response = SimpleNamespace(
        status_code=500,
        headers={},
        data={"ok": False, "error_kind": kind, "error": {"message": f"{kind} happened"}},
    )
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "failed", job
    assert kind in job["error"]
    assert "safe to re-submit" in job["error"]
    assert "Nothing was delivered" in job["error"]


@pytest.mark.parametrize(
    "kind",
    ["timeout", "server_error", ""],
)
def test_ambiguous_gateway_failures_stay_unknown(loaded, monkeypatch, kind):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Unknown", "autostart": False}, headers=h).json()
    data = {"ok": False, "error": {"message": "gateway broke"}}
    if kind:
        data["error_kind"] = kind
    response = SimpleNamespace(status_code=504, headers={}, data=data)
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "unknown", job
    assert "before retry" in job["error"]
    if kind:
        assert kind in job["error"]


def test_explicit_generation_failure_in_generic_gateway_response():
    from hub.gateway_errors import parse_gateway_failure

    body={"error_kind":"server_error","error":{"message":'ChatGPT reported "Image generation failed" — no usable image was produced.'}}
    assert parse_gateway_failure(500,body)["certain_failure"]
    body["error"]["message"]="Socket closed after the request was sent"
    assert not parse_gateway_failure(500,body)["certain_failure"]


def test_login_blocker_is_surfaced(loaded, monkeypatch):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Blocker", "autostart": False}, headers=h).json()
    response = SimpleNamespace(
        status_code=500,
        headers={},
        data={
            "ok": False,
            "error_kind": "page_load_failed",
            "login_blocker": "captcha",
            "error": {"message": "ChatGPT page did not load"},
        },
    )
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "failed"
    assert "captcha" in job["error"]


def test_older_gateway_message_fallback():
    from hub import scheduler

    parsed = scheduler.parse_gateway_failure(
        500, {"error": {"message": "ChatGPT page did not load"}}
    )
    assert parsed["kind"] == "page_load_failed" and parsed["certain_failure"] is True
    parsed = scheduler.parse_gateway_failure(502, {"error": {"message": "boom"}})
    assert parsed["kind"] == "" and parsed["certain_failure"] is False


def test_rate_limit_uses_top_level_error_kind(loaded, monkeypatch):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Limit", "autostart": False}, headers=h).json()
    response = SimpleNamespace(
        status_code=429,
        headers={"retry-after": "5"},
        data={"ok": False, "error_kind": "rate_limit", "error": {"message": "slow down"}},
    )
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "rate_limited", job
    account = [a for a in client.get("/api/accounts").json() if a["id"] == acc["id"]][0]
    assert account["cooldown_until"]


@pytest.mark.parametrize(
    ("status", "kind", "message"),
    [
        (503, "tier_limit", "ChatGPT reported the pro tier limit for this account: limit reached"),
        (502, "empty_turn", "ChatGPT ended the turn without an answer: the reply stream closed with no answer text"),
    ],
)
def test_tier_limit_and_empty_turn_are_known_failures_not_unknown(loaded, monkeypatch, status, kind, message):
    """Known provider-side no-delivery outcomes must not create unknown/resolve work.

    tier_limit: the gateway exhausted its own fallback tiers for a quota-limited tier and
    returned 503 after retries; nothing was delivered and a whole-account rate-limit cooldown
    would be wrong (the service is fine, only that tier is out of quota). empty_turn: the
    gateway already retried the empty turn in a fresh chat before returning 502.
    """
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Known", "autostart": False}, headers=h).json()
    response = SimpleNamespace(
        status_code=status,
        headers={},
        data={"ok": False, "error_kind": kind, "error": {"message": message}},
    )
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "failed", job
    assert kind in job["error"]
    assert "Nothing was delivered" in job["error"]
    assert "safe to re-submit" in job["error"]
    # Neither is a rate limit: the account must not be cooled down.
    account = [a for a in client.get("/api/accounts").json() if a["id"] == acc["id"]][0]
    assert not account["cooldown_until"]


def test_older_gateway_tier_limit_and_empty_turn_message_fallback():
    from hub.gateway_errors import parse_gateway_failure

    parsed = parse_gateway_failure(
        503, {"error": {"message": "ChatGPT reported the pro tier limit for this account"}}
    )
    assert parsed["kind"] == "tier_limit" and parsed["certain_failure"] is True
    parsed = parse_gateway_failure(
        502, {"error": {"message": "ChatGPT ended the turn without an answer: reasoning only"}}
    )
    assert parsed["kind"] == "empty_turn" and parsed["certain_failure"] is True
    # A generic 502 with no recognizable message still stays unknown (never guessed).
    plain = parse_gateway_failure(502, {"error": {"message": "boom"}})
    assert plain["kind"] == "" and plain["certain_failure"] is False
