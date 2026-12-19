"""Private coordinator. Run centrally, using one durable ledger for all callers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urlsplit
import uuid

import httpx


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


class Fleet:
    def __init__(self, path, nodes, transport=None):
        self.path = path
        self.nodes = {}
        self.transport = transport
        if not 1 <= len(nodes) <= 64:
            raise ValueError("node count")
        for node in nodes:
            url = node["url"].rstrip("/")
            u = urlsplit(url)
            if (not u.hostname or u.username is not None or u.path or u.query or u.fragment
                    or not (u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "::1")))
                    or url in self.nodes or not re.fullmatch("[A-Za-z0-9_-]{1,48}", node["name"])
                    or any(v["name"] == node["name"] for v in self.nodes.values())):
                raise ValueError("invalid or duplicate node")
            self.nodes[url] = node
        with closing(sqlite3.connect(path, timeout=10)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS routes(
                k TEXT PRIMARY KEY, payload TEXT NOT NULL, url TEXT NOT NULL, aid TEXT NOT NULL,
                job TEXT, terminal INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("CREATE INDEX IF NOT EXISTS pending ON routes(terminal,url,aid)")

    def request(self, url, method, path, **kwargs):
        key = os.environ[self.nodes[url]["token_env"]]
        if not key.strip():
            raise ValueError("empty key")
        with httpx.Client(transport=self.transport, trust_env=False, timeout=8,
                          follow_redirects=False, headers={"Authorization":"Bearer " + key}) as c:
            r = c.request(method, url + path, **kwargs)
            r.raise_for_status()
            return r.json()

    def status(self):
        def probe(url):
            try:
                s = self.request(url, "GET", "/v1/fleet/capacity")
                if type(s.get("slots")) is int and isinstance(s["accounts"], list):
                    for a in s["accounts"]:
                        uuid.UUID(a["id"])
                        if type(a["room"]) is not int:
                            raise ValueError("invalid capacity")
                    return url, s
            except (httpx.HTTPError, KeyError, TypeError, AttributeError, ValueError, AssertionError):
                pass
            return url, {"slots":0, "accounts":[], "unreachable":True}
        with ThreadPoolExecutor(max_workers=6) as pool:
            return dict(pool.map(probe, self.nodes))

    def reconcile(self):
        """Release completed reservations via reads, even when the caller crashed."""
        with closing(sqlite3.connect(self.path,timeout=10)) as db:
            rows = db.execute("""SELECT k,url,aid,job FROM routes
                WHERE terminal=0 AND created < datetime('now','-15 seconds')
                ORDER BY random() LIMIT 64""").fetchall()
            def poll(row):
                k,url,aid,jid = row
                try:
                    out = self.request(url,"POST","/v1/fleet/lookup",json={
                        "account_id":aid,"idempotency_key":"fleet-"+k})
                    actual = str(uuid.UUID(out["id"]))
                    if not jid or jid == actual:
                        return actual, int(out["status"] in ("failed","rate_limited","completed","canceled","partial")), k
                except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError):
                    pass
                return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = [r for r in pool.map(poll,rows) if r]
            db.executemany("UPDATE routes SET job=?,terminal=? WHERE k=? AND terminal=0",results)
            db.commit()
        return len(results)

    def download(self,key,path):
        """Fetch only a verified single image from its pinned node. Never overwrite."""
        with closing(sqlite3.connect(self.path)) as db:
            url,jid = db.execute("SELECT url, job FROM routes WHERE k=?", (digest(key),)).fetchone() or (None,None)
        if not jid or url not in self.nodes:
            raise RuntimeError("no pinned job")
        out = self.request(url,"GET","/v1/jobs/"+jid)
        if out.get("status") != "completed" or out.get("id") != jid or out.get("n") != 1:
            raise RuntimeError("not complete")
        token = os.environ[self.nodes[url]["token_env"]]
        sha = hashlib.sha256()
        tmp = path.with_name("."+uuid.uuid4().hex+".part")
        try:
            with httpx.Client(transport=self.transport,trust_env=False,timeout=30,follow_redirects=False) as c:
                with c.stream("GET",url+"/v1/images/"+jid,headers={"Authorization":"Bearer "+token}) as r:
                    r.raise_for_status()
                    with tmp.open("xb") as f:
                        for chunk in r.iter_bytes(65536):
                            if f.tell()+len(chunk)>67108864:
                                raise ValueError("too large")
                            sha.update(chunk)
                            f.write(chunk)
            if not tmp.stat().st_size or sha.hexdigest()!=out.get("image_sha256"):
                raise ValueError("receipt mismatch")
            os.link(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)
        return dict(job=jid,sha256=sha.hexdigest())

    def submit(self, key, payload, allow_free=False):
        if not isinstance(key, str) or not 8 <= len(key) <= 128:
            raise ValueError("stable key required")
        if (set(payload) - {"prompt","aspect_ratio","quality_preference","priority"} or
                type(payload.get("priority", 2)) is not int or
                not 0 <= payload.get("priority", 2) <= 3 or
                not 3 <= len(payload["prompt"]) <= 4000):
            raise ValueError("single text-to-image requests only")
        k = digest(key)
        fingerprint = digest(json.dumps([payload,allow_free], sort_keys=True))
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            inventory = {}
            if not db.execute("SELECT 1 FROM routes WHERE k=?", (k,)).fetchone():
                self.reconcile()
                inventory = self.status()
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload,url,aid,job FROM routes WHERE k=?", (k,)).fetchone()
            fresh = row is None
            if row:
                old,url,aid,jid = row
                if old != fingerprint:
                    raise ValueError("key conflict")
                if url not in self.nodes:
                    raise RuntimeError("pinned node unavailable")
            else:
                pending = db.execute("SELECT url,aid,count(*) FROM routes WHERE terminal=0 GROUP BY url,aid").fetchall()
                choices = []
                for url, snap in inventory.items():
                    used = {a:n for u,a,n in pending if u == url}
                    # Reservations already reported as active/queued consume capacity once.
                    pending_extra = {a["id"]:max(0,used.get(a["id"],0) - a.get("active",0) - a.get("queued",0))
                                     for a in snap["accounts"]}
                    available = snap["slots"] - sum(pending_extra.values())
                    for a in snap["accounts"]:
                        room = min(available, a["room"] - pending_extra[a["id"]])
                        if room > 0 and not a.get("blocked") and (a["plan"] == "paid" or (allow_free and a["plan"] == "free")):
                            choices.append((room, a["health"]=="ready", digest(k+url+a["id"]), url, a["id"]))
                if not choices:
                    raise RuntimeError("no eligible capacity")
                _,_,_,url,aid = max(choices)
                db.execute("INSERT INTO routes(k,payload,url,aid) VALUES(?,?,?,?)",(k,fingerprint,url,aid))
                jid = None
            db.commit()
            body = {**payload, "account_id":aid, "idempotency_key":"fleet-"+k}
            try:
                if fresh:
                    out = self.request(url,"POST","/v1/images/generations",json=body)
                elif jid:
                    out = self.request(url,"GET","/v1/jobs/"+jid)
                else:
                    out = self.request(url,"POST","/v1/fleet/lookup",json={
                        "account_id":aid,"idempotency_key":"fleet-"+k})
                verified = str(uuid.UUID(out["id"]))
                if jid and jid != verified:
                    raise ValueError("wrong receipt")
                done = out["status"] in ("failed","rate_limited","completed","canceled","partial")
                db.execute("UPDATE routes SET job=?, terminal=max(terminal,?) WHERE k=?", (verified,int(done),k))
                db.commit()
                return {"node":self.nodes[url]["name"],"job":verified,"status":out["status"]}
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return {"node":self.nodes[url]["name"],"job":jid,"status":"unconfirmed"}


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--key", help="omit for inventory, repeat with identical stdin to poll")
    parser.add_argument("--allow-free", action="store_true")
    parser.add_argument("--download", type=Path)
    args = parser.parse_args()
    client = Fleet(args.ledger, json.loads(args.nodes.read_text(encoding="utf-8")))
    if args.download:
        if not args.key:
            parser.error("--download requires --key")
        print(json.dumps(client.download(args.key,args.download)))
    elif args.key:
        print(json.dumps(client.submit(args.key,json.load(sys.stdin),args.allow_free)))
    else:
        client.reconcile()
        print(json.dumps(client.status()))
