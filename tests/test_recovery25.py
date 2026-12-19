import hashlib
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from PIL import Image
from sqlalchemy import select, update
from helpers import AGENT_KEY, auth
from test_plan_policy import hub, _add, _queue, _set_plan, PAID
from test_fleet import free
from hub import fleet, recovery
from scripts.fleet_dispatch import Fleet
from scripts.fleet_soak import observe


def fixture(http, ctx):
    headers = auth(http)
    aid = _add(http, headers, "receipt")
    _set_plan(ctx, aid, PAID)
    jid = _queue(http, headers, aid)
    with ctx.engine.begin() as c:
        c.execute(update(ctx.jobs).where(ctx.jobs.c.id == jid).values(status="unknown"))
        recovery.bind(ctx, c, jid, ctx.query_account(aid))
    path = recovery.location(ctx, aid, jid)
    path.mkdir(parents=True,exist_ok=True)
    Image.new("RGB",(64,64),"blue").save(path/"0.bin","PNG")
    sha = hashlib.sha256((path/"0.bin").read_bytes()).hexdigest()
    rec = dict(job=jid, conversation=str(uuid.uuid4()), expected=1, files=[sha], prompt="1"*64)
    return path,rec,aid


@pytest.mark.parametrize("error",["wrong_job","wrong_conversation","wrong_owner","digest","count","operator","partial","malformed","ok"])
def test_restore(hub,error):
    http,ctx = hub
    path,rec,aid = fixture(http,ctx)
    jid = rec["job"]
    if error=="wrong_job":
        rec["job"]=str(uuid.uuid4())
    if error=="digest":
        rec["files"]=["e"*64]
    if error=="count":
        rec["expected"]=2
    with ctx.engine.begin() as c:
        if error=="wrong_owner":
            c.execute(update(ctx.accounts).values(identity_email="unrelated@test.invalid"))
        if error=="wrong_conversation":
            c.execute(update(ctx.jobs).values(conversation_id=str(uuid.uuid4())))
        if error=="operator":
            c.execute(update(ctx.jobs).values(resolved_at=ctx.now()))
        if error=="partial":
            c.execute(update(ctx.jobs).values(image_file="existing.png"))
    (path/"receipt.json").write_text(json.dumps(rec) if error!="malformed" else "[]")
    recovery.sweep(ctx)
    recovery.sweep(ctx)
    with ctx.engine.connect() as c:
        row=c.execute(select(ctx.jobs)).mappings().one()
        images=c.execute(select(ctx.job_images)).mappings().all()
    if error=="ok":
        assert row["status"]=="completed" and row["resolution"]=="recovered"
        assert len(images)==1 and images[0]["image_sha256"]==rec["files"][0]
        assert (ctx.DATA/"gallery"/row["image_file"]).is_file()
        assert not path.exists()
    else:
        assert row["status"]=="unknown" and not images


def test_inventory(hub):
    http,ctx=hub
    headers=auth(http)
    aid=_add(http,headers,"Demo")
    free(ctx,aid,3)
    assert http.get("/v1/fleet/capacity").status_code != 200
    agent={"Authorization":"Bearer "+AGENT_KEY}
    resp=http.get("/v1/fleet/capacity",headers=agent)
    assert resp.status_code==200 and "email" not in resp.text
    a=resp.json()["accounts"][0]
    assert a["local_remaining"]==3 and a["provider_remaining"] is None
    assert http.post("/v1/fleet/lookup",headers=agent,json={"account_id":aid,"idempotency_key":"fleet-"+"a"*64}).status_code==404
    assert fleet.idle_seconds(ctx,aid,600)==600
    ctx.worker_samples={aid:1100}
    assert fleet.idle_seconds(ctx,aid,600)==60


def test_ambiguous_network_two_nodes(tmp_path,monkeypatch):
    nodes=[dict(name=k,url="https://"+k,token_env=k) for k in ("east","west")]
    for n in nodes:
        monkeypatch.setenv(n["name"],"test")
    posts=[]
    ids=[str(uuid.uuid4()) for _ in range(50)]
    def handle(req):
        if req.url.path.endswith("capacity"):
            accounts=[dict(id=k,plan="paid",room=1,health="ready") for k in ids]
            return httpx.Response(200,json=dict(slots=1,accounts=accounts))
        if req.url.path.endswith("generations"):
            posts.append(req.url.host)
            raise httpx.ReadTimeout("simulated lost response")
        assert req.url.path.endswith("lookup")
        return httpx.Response(404)
    client=Fleet(tmp_path/"ledger",nodes,httpx.MockTransport(handle))
    def submit(k):
        return client.submit(k,{"prompt":"a simple photograph"})
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(r["status"]=="unconfirmed" for r in pool.map(submit,["first-job"]*16))
    assert len(posts)==1
    submit("second-job")
    assert set(posts)=={"east","west"}
    with pytest.raises(RuntimeError):
        submit("third-job")
    with pytest.raises(ValueError):
        client.submit("first-job",{"prompt":"another photo"})
    with pytest.raises(ValueError):
        Fleet(tmp_path/"ledger",[dict(nodes[0],url="http://remote.test")])


def test_sampling(tmp_path):
    import sqlite3
    with sqlite3.connect(tmp_path/"hub.db") as db:
        db.execute("CREATE TABLE jobs(id,status,created_at,started_at,finished_at,n,resolution,error)")
        db.execute("CREATE TABLE job_images(job_id)")
        db.execute("INSERT INTO jobs VALUES(1,'completed','2026',NULL,NULL,1,'recovered',NULL)")
        db.execute("INSERT INTO job_images VALUES(1)")
    sample,jobs=observe(tmp_path,"2025",None,os.getpid())
    assert jobs["recovered"]==jobs["recorded_images"]==1 and sample["rss_mb"]>0
    assert jobs["known_cost_per_recorded_image"] is None


def test_coverage_gap(tmp_path):
    from scripts.fleet_soak import coverage
    log=tmp_path/"samples"
    log.write_text("".join(json.dumps(dict(time="2026-01-01T00:"+t+"+00:00",rss_mb=100))+"\n"
                           for t in ("00:00","00:30","04:30","05:00")))
    assert coverage(log)["coverage"]==.2


def test_verified_download(tmp_path,monkeypatch):
    import sqlite3
    monkeypatch.setenv("TEST_NODE","demo")
    aid,jid=str(uuid.uuid4()),str(uuid.uuid4())
    image=b"test-original"
    key="original-key"
    def handle(req):
        if req.url.path.endswith("capacity"):
            return httpx.Response(200,json=dict(slots=1,accounts=[dict(id=aid,room=1,plan="paid",health="ready")]))
        if req.url.path.startswith("/v1/images/") and req.method=="GET":
            return httpx.Response(200,content=image)
        obj=dict(id=jid,status="queued" if req.url.path.endswith("generations") else "completed",
                 n=1,image_sha256=hashlib.sha256(b"test-original").hexdigest())
        return httpx.Response(200,json=obj)
    f=Fleet(tmp_path/"ledger",[dict(name="node",url="https://node.test",token_env="TEST_NODE")],httpx.MockTransport(handle))
    f.submit(key,{"prompt":"test file"})
    with sqlite3.connect(f.path) as db:
        db.execute("UPDATE routes SET created='2000-01-01'")
    assert f.reconcile()==1
    f.download(key,tmp_path/"img")
    assert (tmp_path/"img").read_bytes()==image
    with pytest.raises(FileExistsError):
        f.download(key,tmp_path/"img")
    image=b"corrupt"
    with pytest.raises(ValueError):
        f.download(key,tmp_path/"second")
    assert not (tmp_path/"second").exists()


def test_many_accounts_no_wakeup(hub):
    http,ctx=hub
    with ctx.engine.begin() as c:
        for i in range(60):
            c.execute(ctx.accounts.insert().values(id=str(uuid.uuid4()),name=str(i),port=40100+i,
                      api_secret="synthetic",identity_state="unknown",created_at=ctx.now()))
    headers={"Authorization":"Bearer "+AGENT_KEY}
    snap=http.get("/v1/fleet/capacity",headers=headers).json()
    assert len(snap["accounts"])==60 and snap["slots"]==0 and not ctx.processes
    assert all(a["blocked"]=="identity_unverified" for a in snap["accounts"])
