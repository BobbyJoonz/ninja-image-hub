"""Tests for the strict live self-test (scripts/selftest.py)."""

import json
from datetime import datetime, timedelta, timezone

from scripts import selftest
from scripts._panel import PanelError


def _health(**overrides):
    base = {
        "ok": True,
        "version": "0.20.0",
        "gateway_installed": True,
        "disk_low": False,
        "disk_free_mb": 4096,
        "dispatch_paused": False,
        "accounts_paid": 1,
        "accounts_identity_blocked": 0,
        "accounts_plan_stale": 0,
        "no_paid_accounts": False,
        "queued": 0,
        "unknown": 0,
    }
    base.update(overrides)
    return base


def _account(**overrides):
    base = {
        "id": "acc-1",
        "name": "Plus One",
        "archived_at": None,
        "runtime": "online",
        "session": "connected",
        "plan_label": "plus",
        "plan_status": "paid",
        "plan_stale": False,
        "identity_state": "verified",
        "identity_workspace": "personal",
    }
    base.update(overrides)
    return base


def _levels(result):
    return [(c["name"], c["level"]) for c in result["checks"]]


def test_healthy_panel_passes_with_no_warnings():
    result = selftest.summarize(
        selftest.evaluate(_health(), [_account()], {"items": [], "unread": 0}, True)
    )
    assert result["ok"] is True
    assert result["failures"] == 0
    assert result["warnings"] == 0
    assert result["passed"] >= 8


def test_free_account_fails_the_policy_check():
    acc = _account(plan_label="free", plan_status="free")
    result = selftest.summarize(
        selftest.evaluate(
            _health(accounts_paid=0, no_paid_accounts=True),
            [acc],
            {"items": [{"kind": "no_paid_accounts", "acknowledged_at": None}]},
            True,
        )
    )
    assert result["ok"] is False
    names = dict(_levels(result))
    assert names["account:Plus One:plan"] == "FAIL"
    assert names["usable_accounts"] == "FAIL"
    assert names["no_paid_accounts"] == "FAIL"
    assert names["owner_notices"] == "FAIL"


def test_stale_paid_snapshot_fails():
    acc = _account(plan_status="unknown", plan_stale=True)
    result = selftest.summarize(
        selftest.evaluate(
            _health(
                accounts_paid=0,
                accounts_plan_stale=1,
                no_paid_accounts=True,
            ),
            [acc],
        )
    )
    assert result["ok"] is False
    names = dict(_levels(result))
    assert names["accounts_plan_stale"] == "FAIL"
    assert names["account:Plus One:plan"] == "FAIL"
    assert names["usable_accounts"] == "FAIL"


def test_online_worker_without_connected_session_and_identity_block_fail():
    unverified = _account(session="unverified", session_blocker_hint="MFA needed")
    blocked = _account(
        id="acc-2", name="Blocked", identity_state="mismatch"
    )
    result = selftest.summarize(
        selftest.evaluate(_health(accounts_identity_blocked=1), [unverified, blocked])
    )
    assert result["ok"] is False
    names = dict(_levels(result))
    assert names["account:Plus One:session"] == "FAIL"
    assert names["identity_blocked"] == "FAIL"
    assert names["account:Blocked:identity"] == "FAIL"
    # The first account is still paid/fresh, so usable_accounts passes despite session fail.
    assert names["usable_accounts"] == "PASS"


def test_stopped_worker_is_only_a_warning_and_still_usable():
    acc = _account(runtime="stopped", session="unknown")
    result = selftest.summarize(selftest.evaluate(_health(), [acc], {"items": []}, True))
    assert result["ok"] is True
    names = dict(_levels(result))
    assert names["account:Plus One:runtime"] == "WARN"
    assert names["usable_accounts"] == "PASS"


def test_no_accounts_is_a_failure():
    result = selftest.summarize(
        selftest.evaluate(_health(accounts_paid=0, no_paid_accounts=True), [])
    )
    assert result["ok"] is False
    names = dict(_levels(result))
    assert names["accounts"] == "FAIL"
    assert names["no_paid_accounts"] == "FAIL"


def test_warnings_do_not_fail_the_selftest():
    result = selftest.summarize(
        selftest.evaluate(
            _health(dispatch_paused=True, queued=2, unknown=3),
            [_account()],
            {"items": [{"kind": "free_accounts_removed", "acknowledged_at": None}]},
            True,
        )
    )
    assert result["ok"] is True
    assert result["failures"] == 0
    names = dict(_levels(result))
    assert names["dispatch_paused"] == "WARN"
    assert names["queue"] == "WARN"
    assert names["unknown_jobs"] == "WARN"
    assert names["owner_notices"] == "WARN"


def test_gateway_missing_low_disk_and_gallery_failure_are_failures():
    result = selftest.summarize(
        selftest.evaluate(
            _health(gateway_installed=False, disk_low=True),
            [_account()],
            {"items": []},
            False,
        )
    )
    assert result["ok"] is False
    names = dict(_levels(result))
    assert names["gateway_installed"] == "FAIL"
    assert names["disk_space"] == "FAIL"
    assert names["gallery_api"] == "FAIL"


def test_cli_json_output_and_exit_codes(monkeypatch, capsys):
    healthy = selftest.summarize(selftest.evaluate(_health(), [_account()], {"items": []}, True))
    monkeypatch.setattr(selftest, "run", lambda *a, **k: healthy)
    assert selftest.main(["--password", "x", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["failures"] == 0

    broken = selftest.summarize(selftest.evaluate(_health(no_paid_accounts=True), []))
    monkeypatch.setattr(selftest, "run", lambda *a, **k: broken)
    assert selftest.main(["--password", "x"]) == 1
    text = capsys.readouterr().out
    assert "[FAIL] accounts" in text and "failures" in text


def test_cli_unreachable_panel_returns_one(monkeypatch, capsys):
    def boom(*a, **k):
        raise PanelError(503, "down")

    monkeypatch.setattr(selftest, "run", boom)
    assert selftest.main(["--password", "x"]) == 1
    assert "[FAIL] panel" in capsys.readouterr().err

def test_provider_cooldown_warns_but_does_not_fail():
    future = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    # One of two usable accounts cooling -> WARN only, overall ok.
    accs = [_account(cooldown_until=future), _account(id="acc-2", name="Plus Two")]
    result = selftest.summarize(
        selftest.evaluate(_health(), accs, {"items": []}, True)
    )
    names = dict(_levels(result))
    assert result["ok"] is True
    assert names["account:Plus One:cooldown"] == "WARN"
    assert names["provider_cooldown"] == "WARN"
    assert "account:Plus Two:cooldown" not in names
    assert any("1 of 2" in c["detail"] for c in result["checks"] if c["name"] == "provider_cooldown")

    # All usable accounts cooling -> still WARN with the "all" wording.
    accs = [_account(cooldown_until=future), _account(id="acc-2", name="Plus Two", cooldown_until=future)]
    result = selftest.summarize(selftest.evaluate(_health(), accs, {"items": []}, True))
    assert result["ok"] is True
    assert any("all 2" in c["detail"] for c in result["checks"] if c["name"] == "provider_cooldown")

    # Expired cooldown is not a warning.
    result = selftest.summarize(selftest.evaluate(_health(), [_account(cooldown_until=past)], {"items": []}, True))
    names = dict(_levels(result))
    assert names["provider_cooldown"] == "PASS"
    assert "account:Plus One:cooldown" not in names
    assert result["warnings"] == 0


def test_health_exposes_accounts_cooldown_counter_only(monkeypatch, tmp_path):
    from starlette.testclient import TestClient

    from helpers import auth, build_hub

    module, ctx = build_hub(monkeypatch, tmp_path, runtime_installed=False)
    with TestClient(module.app) as client:
        h = auth(client)
        a = client.post("/api/accounts", json={"name": "Cool A", "autostart": False}, headers=h).json()["id"]
        b = client.post("/api/accounts", json={"name": "Cool B", "autostart": False}, headers=h).json()["id"]
        c = client.post("/api/accounts", json={"name": "Cool C", "autostart": False}, headers=h).json()["id"]
        future = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        with ctx.engine.begin() as conn:
            conn.execute(ctx.accounts.update().where(ctx.accounts.c.id == a).values(cooldown_until=future))
            conn.execute(ctx.accounts.update().where(ctx.accounts.c.id == b).values(cooldown_until=past))
            conn.execute(ctx.accounts.update().where(ctx.accounts.c.id == c).values(cooldown_until=future, archived_at=ctx.now()))
        health = client.get("/api/health").json()
        assert health["ok"] is True
        assert health["accounts_cooldown"] == 1  # only non-archived future cooldown
        raw = json.dumps(health)
        assert "cooldown_until" not in raw and future not in raw  # counters only, no timestamps
        assert "Cool A" not in raw
