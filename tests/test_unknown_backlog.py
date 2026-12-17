"""Unknown backlog pagination: the resolver must see every page, not only the newest 200.

Live incident 2026-12-18: 102 unresolved unknown jobs existed but resolve_unknown.py
selected only 36 because /api/jobs was called once with limit=200; the older 66 were
silently invisible. The list route now supports offset/status and the resolver walks pages.
"""

import uuid

from helpers import auth, build_hub
from scripts import resolve_unknown, selftest


def _job(ctx, account_id, status, created_at, **extra):
    row = {
        "id": str(uuid.uuid4()),
        "account_id": account_id,
        "prompt": f"job {status} {created_at}",
        "aspect_ratio": "1:1",
        "quality_preference": "best",
        "n": 1,
        "status": status,
        "created_at": created_at,
    }
    row.update(extra)
    with ctx.engine.begin() as conn:
        conn.execute(ctx.jobs.insert().values(**row))
    return row["id"]


def test_jobs_api_filters_and_paginates(loaded):
    client, ctx = loaded
    h = auth(client)
    acc = client.post("/api/accounts", json={"name": "Unknowns", "autostart": False}, headers=h).json()
    aid = acc["id"]
    u1 = _job(ctx, aid, "unknown", "2026-11-01T00:00:00+00:00")
    u2 = _job(ctx, aid, "unknown", "2026-11-02T00:00:00+00:00")
    u3 = _job(ctx, aid, "unknown", "2026-11-03T00:00:00+00:00")
    _job(ctx, aid, "completed", "2026-11-04T00:00:00+00:00")
    _job(ctx, aid, "completed", "2026-11-05T00:00:00+00:00")

    page1 = client.get("/api/jobs?status=unknown&limit=2&offset=0", headers=h).json()
    assert [j["id"] for j in page1] == [u3, u2]
    page2 = client.get("/api/jobs?status=unknown&limit=2&offset=2", headers=h).json()
    assert [j["id"] for j in page2] == [u1]
    page3 = client.get("/api/jobs?status=unknown&limit=2&offset=4", headers=h).json()
    assert page3 == []
    completed = client.get("/api/jobs?status=completed", headers=h).json()
    assert [j["status"] for j in completed] == ["completed", "completed"]
    # No filter keeps the historical newest-first behavior across all statuses.
    everything = client.get("/api/jobs?limit=10", headers=h).json()
    assert len(everything) == 5
    assert client.get("/api/jobs?status=bogus", headers=h).status_code == 422


class _PagedPanel:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def jobs(self, limit=200, offset=0, status=""):
        self.calls.append((limit, offset, status))
        return self.pages.get(offset, [])


def test_collect_unknown_walks_all_pages_and_dedupes():
    jobs = [{"id": f"j{i}", "status": "unknown"} for i in range(5)]
    panel = _PagedPanel({0: jobs[0:2], 2: [jobs[1], jobs[2], jobs[3]], 5: []})
    collected = resolve_unknown.collect_unknown(panel, page_size=2)
    assert [j["id"] for j in collected] == [j["id"] for j in jobs[:4]]
    # The first two pages were requested with status=unknown; short page stops the loop.
    assert panel.calls[0] == (2, 0, "unknown")
    assert panel.calls[1] == (2, 2, "unknown")
    assert panel.calls[-1] == (2, 4, "unknown")


def test_collect_unknown_empty_backlog():
    panel = _PagedPanel({0: []})
    assert resolve_unknown.collect_unknown(panel) == []
    assert panel.calls == [(200, 0, "unknown")]


def test_filter_excludes_already_resolved_unknown():
    rows = [
        {"id": "a", "status": "unknown", "created_at": "2026-11-01T00:00:00+00:00"},
        {
            "id": "b",
            "status": "unknown",
            "created_at": "2026-11-01T00:00:00+00:00",
            "resolution": "abandoned",
        },
        {"id": "c", "status": "completed", "created_at": "2026-11-01T00:00:00+00:00"},
    ]
    assert [j["id"] for j in resolve_unknown.filter_unknown(rows)] == ["a"]


def test_selftest_warns_only_for_unresolved_unknowns():
    account = {
        "id": "a1",
        "name": "Plus",
        "archived_at": None,
        "runtime": "online",
        "session": "connected",
        "plan_status": "paid",
        "plan_stale": False,
        "identity_state": "verified",
        "identity_workspace": "personal",
    }
    health = {
        "ok": True,
        "version": "0.21.0",
        "gateway_installed": True,
        "disk_low": False,
        "dispatch_paused": False,
        "accounts_identity_blocked": 0,
        "accounts_plan_stale": 0,
        "accounts_paid": 1,
        "no_paid_accounts": False,
        "queued": 0,
        "unknown": 102,
        "unresolved_unknown": 0,
    }
    result = selftest.summarize(selftest.evaluate(health, [account], {"items": []}, True))
    names = {c["name"]: c["level"] for c in result["checks"]}
    assert names["unknown_jobs"] == "PASS"
    assert result["warnings"] == 0

    health["unresolved_unknown"] = 5
    result = selftest.summarize(selftest.evaluate(health, [account], {"items": []}, True))
    names = {c["name"]: c["level"] for c in result["checks"]}
    assert names["unknown_jobs"] == "WARN"
