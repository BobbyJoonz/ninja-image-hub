"""CI browser seed: a fresh panel with the real plan gate must reach a paid account.

v0.20.0 CI failed in the browser job because the fake gateway answered only generic
``/login/*`` JSON: the seeded account stayed ``plan unknown``, the real paid-only gate never
dispatched, and ``seed_demo.py`` timed out waiting for its job. The fake gateway now
answers ``/login/plan`` + ``/login/settings`` like a signed-in Plus member and the seeder
triggers the real probe explicitly; these tests lock that path.
"""

import time

import httpx

from helpers import auth, build_hub, start_mock_account


def test_fake_gateway_answers_plan_and_settings_probes(monkeypatch, tmp_path):
    module, ctx = build_hub(monkeypatch, tmp_path, plan_gate=True)
    client = __import__("starlette.testclient", fromlist=["TestClient"]).TestClient(module.app)
    h = auth(client)
    account, _capture = start_mock_account(client, h, ctx, monkeypatch, tmp_path)
    acc = ctx.query_account(account["id"])
    base = f"http://127.0.0.1:{acc['port']}"
    headers = {"Authorization": f"Bearer {acc['api_secret']}"}
    with httpx.Client(timeout=10, trust_env=False) as http:
        plan = http.get(base + "/login/plan", headers=headers)
        settings = http.get(base + "/login/settings", headers=headers)
    assert plan.status_code == 200
    payload = plan.json()
    assert payload["session"]["user"]["email"] == "demo@example.test"
    entitlement = payload["check"]["body"]["accounts"]["default"]["entitlement"]
    assert entitlement["subscription_plan"] == "chatgptplusplan"
    assert entitlement["has_active_subscription"] is True
    assert settings.status_code == 200
    assert "Plus" in settings.json()["page"]["text"]


def test_fresh_panel_plan_probe_unlocks_real_dispatch(monkeypatch, tmp_path):
    """The exact CI browser-seed path: unknown plan -> POST plan probe -> paid -> job runs."""
    module, ctx = build_hub(monkeypatch, tmp_path, plan_gate=True)
    from starlette.testclient import TestClient

    with TestClient(module.app) as client:
        h = auth(client)
        account, _capture = start_mock_account(client, h, ctx, monkeypatch, tmp_path)
        aid = account["id"]
        # Start_mock_account creates without email_label; a real seed sets demo@example.test,
        # so identity verification is exercised only when the label exists.
        state = [a for a in client.get("/api/accounts", headers=h).json() if a["id"] == aid][0]
        assert state["plan_status"] == "unknown"

        plan = client.get(f"/api/accounts/{aid}/plan", headers=h)
        assert plan.status_code == 200, plan.text
        assert plan.json()["plan"] == "plus"
        # A paid entitlement is already authoritative; the Settings probe still supplies the
        # signed-in identity (workspace personal from the fake Settings page).
        assert plan.json()["identity"]["email"] == "demo@example.test"
        assert plan.json()["identity"]["workspace"] == "personal"

        state = [a for a in client.get("/api/accounts", headers=h).json() if a["id"] == aid][0]
        assert state["plan_status"] == "paid"
        assert state["plan_stale"] is False
        assert state["identity_workspace"] == "personal"

        # The lifespan scheduler loop caches the healthy worker (the real panel does this
        # continuously); wait for the first health probe before expecting dispatch.
        health_deadline = time.monotonic() + 15
        while time.monotonic() < health_deadline and not ctx.health_cache.get(aid):
            time.sleep(0.1)
        assert ctx.health_cache.get(aid), "worker health probe did not succeed"

        # The job is dispatched and completes through the fake gateway (this is the CI seed).
        created = client.post(
            "/api/generate",
            json={
                "account_id": aid,
                "prompt": "fresh panel job after plan probe",
                "aspect_ratio": "1:1",
                "idempotency_key": "post-probe-1",
            },
            headers=h,
        )
        assert created.status_code in (200, 202), created.text
        jid = created.json()["id"]
        deadline = time.monotonic() + 30
        job = None
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{jid}", headers=h).json()
            if job["status"] in ("completed", "partial", "failed", "unknown"):
                break
            time.sleep(0.1)
        assert job is not None and job["status"] == "completed", {
            k: job.get(k) for k in ("status", "queue_reason", "queue_message", "error", "started_at")
        }
        assert job["image_count"] == 1


def test_probe_marks_plan_stale_field_false_and_health_paid(monkeypatch, tmp_path):
    module, ctx = build_hub(monkeypatch, tmp_path, plan_gate=True)
    from starlette.testclient import TestClient

    with TestClient(module.app) as client:
        h = auth(client)
        account, _capture = start_mock_account(client, h, ctx, monkeypatch, tmp_path)
        aid = account["id"]
        assert client.get(f"/api/accounts/{aid}/plan", headers=h).status_code == 200
        health = client.get("/api/health").json()
        assert health["accounts_paid"] == 1
        assert health["accounts_plan_stale"] == 0
        assert health["no_paid_accounts"] is False
