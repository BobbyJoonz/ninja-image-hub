"""Use the real HTTP app and SQL queue with no provider credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import io
import time

from PIL import Image
import pytest
from sqlalchemy import update, select
from helpers import auth, AGENT_KEY
from test_plan_policy import hub, _add, _set_plan, PAID
from hub import admission, scheduler, providers

AGENT = {"Authorization": "Bearer " + AGENT_KEY}
URL = "/api/provider-tasks"
BODY = dict(provider="gemini", language="fa", prompt="یک گلدان آبی", idempotency_key="flower-001")


def image(http, headers, color, size=(640, 640)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    r = http.post("/api/uploads", headers=headers, files=[("files", ("a.png", buf.getvalue(), "image/png"))])
    assert r.status_code == 201, r.text
    return r.json()["upload_id"], buf.getvalue()


@pytest.mark.parametrize("provider", list(providers.SITES))
def test_flow(hub, provider):
    http, ctx = hub
    assert http.get(URL).status_code in (401, 403)
    headers = auth(http)
    ref, raw = image(http, headers, "red")
    payload = dict(BODY, provider=provider, upload_id=ref)
    assert http.post(URL, json=payload).status_code in (401, 403)
    def create(_):
        return http.post(URL, headers=headers, json=payload).json()["id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = set(pool.map(create, range(8)))
    assert len(ids) == 1
    tid = ids.pop()
    path = URL + "/" + tid
    api = path.replace("/api/", "/v1/")
    assert http.get(api, headers=AGENT).json()["status"] == "waiting"
    assert http.get(path + "/reference").content == raw
    assert http.post(URL, headers=headers, json=dict(payload, language="en")).status_code == 409
    def receive(uid):
        return http.post(path + "/import", headers=headers, json={"upload_id": uid})
    assert receive(ref).status_code == 409
    assert receive(image(http, headers, "blue", (640, 513))[0]).status_code == 422
    uid, bits = image(http, headers, "green")
    received = receive(uid)
    assert received.status_code == 200, received.text
    assert receive(uid).json() == received.json()
    sha = received.json()["sha256"]
    assert http.get(api + "/image", headers=AGENT).status_code == 409
    def review(digest):
        return http.post(path + "/review", headers=headers, json=dict(sha256=digest, decision="accept"))
    assert review("0"*64).status_code == 409
    assert review(sha).json()["status"] == "accepted"
    assert http.get(api + "/image", headers=AGENT).content == bits
    assert review(sha).status_code == 409
    assert receive(uid).status_code == 409
    other = http.post(URL, headers=headers, json=dict(payload, language="en", idempotency_key="flower-002")).json()
    assert http.post(URL+"/"+other["id"]+"/import", headers=headers, json=dict(upload_id=uid)).status_code == 409
    assert http.post(URL+"/"+other["id"]+"/cancel", headers=headers).status_code == 200
    assert http.delete(URL+"/"+other["id"], headers=headers).status_code == 200
    assert http.get(path + "/reference").content == raw
    providers.artifact(ctx, sha).write_bytes(b"damaged")
    assert http.get(api + "/image", headers=AGENT).status_code == 409
    assert http.delete(path, headers=headers).status_code == 200
    assert not providers.artifact(ctx, sha).exists()
    assert http.post(URL, headers=headers, json=payload).json()["status"] == "retired"
    with ctx.engine.connect() as c:
        assert c.execute(select(ctx.jobs)).first() is None


def test_reject(hub, monkeypatch):
    http, ctx = hub
    headers = auth(http)
    assert http.post(URL, headers=headers, json=dict(BODY, provider="evil")).status_code == 422
    assert http.post(URL, headers=headers, json=dict(BODY, password="example")).status_code == 422
    tid = http.post("/v1/provider-tasks", headers=AGENT, json=BODY).json()["id"]
    path = URL+"/"+tid
    uid, _ = image(http, headers, "orange")
    monkeypatch.setenv("HUB_HANDOFF_LIMIT_MB", "0")
    assert http.post(path+"/import", headers=headers, json=dict(upload_id=uid)).status_code == 507
    monkeypatch.setenv("HUB_HANDOFF_LIMIT_MB", "2")
    sha = http.post(path+"/import", headers=headers, json=dict(upload_id=uid)).json()["sha256"]
    r = http.post(path+"/review", headers=headers, json=dict(decision="reject", sha256=sha))
    assert r.json()["status"] == "rejected"
    assert http.get("/v1/provider-tasks/"+tid+"/image", headers=AGENT).status_code == 409


def test_queue(hub):
    http, ctx = hub
    headers = auth(http)
    aid = _add(http, headers, "Queue")
    _set_plan(ctx, aid, PAID)
    def enqueue(i, key):
        return http.post("/api/generate", json=dict(account_id=aid, priority=i,
                         prompt="green fern", idempotency_key="queue-"+str(key)), headers=headers)
    assert enqueue(4, 444).status_code == 422
    first = enqueue(3, 333).json()["id"]
    second = enqueue(0, 111).json()["id"]
    assert enqueue(0, 111).json()["id"] == second
    assert enqueue(1, 111).status_code == 409
    def head():
        return scheduler._candidate_jobs(ctx)[0][aid][0]["id"]
    assert head() == second
    ctx.pre_send_until = {second: time.monotonic()+3600}
    assert head() == first
    ctx.pre_send_until.clear()
    with ctx.engine.begin() as c:
        c.execute(update(ctx.jobs).where(ctx.jobs.c.id == first).values(
            dispatch_at=(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()))
    assert head() == first
    r = http.get("/api/queue-performance").json()
    assert r["classes"][0]["queued"] == r["classes"][3]["queued"] == 1
    assert r["completed"]["total_p95_s"] is None


def test_1000_memory_observations(hub, monkeypatch):
    http, ctx = hub
    ctx.worker_peaks = {"sample": 1200}
    guard = int(ctx.setting("min_free_memory_mb") or 0)
    for step in range(1000):
        ram = [0, guard+1300, guard+1300, guard+2800][step%4]
        monkeypatch.setattr(admission, "measure", lambda: (ram, None))
        state = admission.budget(ctx, refresh=True)
        assert state["starts"] == [0, 0, 1, 2][step%4]


def test_tight_ram_limits_cold_starts(hub, monkeypatch):
    http, ctx = hub
    monkeypatch.setattr(admission, "measure", lambda: (615, 4096))
    assert admission.budget(ctx, refresh=True)["starts"] == 1
    monkeypatch.setattr(admission, "measure", lambda: (200, 4096))
    assert admission.budget(ctx, refresh=True)["starts"] == 0
    monkeypatch.setattr(admission, "measure", lambda: (8192, 4096))
    assert admission.budget(ctx, refresh=True)["starts"] == 0
    assert admission.budget(ctx, refresh=True)["starts"] == 2
