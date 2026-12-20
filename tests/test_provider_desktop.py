"""Exercise file intake on a real Hub test database, without a provider session."""
import io
import sqlite3
import time
import os

from PIL import Image
import pytest
from fastapi import HTTPException
from helpers import auth
from test_plan_policy import hub
from test_providers30 import BODY, URL
from scripts.desk_inbox import accept, pending
from scripts.provider_desktop import finished
from scripts.provider_login import unit


def png(size=(640,640)):
    f = io.BytesIO()
    Image.new("RGB", size, "blue").save(f, "PNG")
    return f.getvalue()


@pytest.mark.parametrize("provider", ["gemini","qwen"])
def test_scoped_intake(hub,provider):
    http,ctx=hub
    headers=auth(http)
    tid=http.post(URL,json=dict(BODY,provider=provider),headers=headers).json()["id"]
    other="qwen" if provider=="gemini" else "gemini"
    db=sqlite3.connect(ctx.engine.url.database)
    db.row_factory=sqlite3.Row
    try:
        assert pending(db,other)==[]
        assert pending(db,provider)[0]["id"]==tid
        with pytest.raises(ValueError):
            accept(db,ctx.DATA,other,tid,png())
        with pytest.raises(HTTPException):
            accept(db,ctx.DATA,provider,tid,png((720,520)))
        with pytest.raises(ValueError):
            accept(db,ctx.DATA,provider,tid,b"")
        result=accept(db,ctx.DATA,provider,tid,png())
        assert result["status"]=="review" and result["width"]==640
        assert not pending(db,provider)
        with pytest.raises(ValueError):
            accept(db,ctx.DATA,provider,tid,png())
        assert http.get(URL+"/"+tid+"/image").content==png()
    finally:
        db.close()


def test_download_selection(tmp_path):
    p=tmp_path/"foo.png"
    p.write_bytes(png())
    assert finished(tmp_path) is None
    os.utime(p,(time.time()-10,)*2)
    assert finished(tmp_path)==p
    (tmp_path/"partial.crdownload").write_bytes(b"partial")
    assert finished(tmp_path) is None


def test_private_desktop():
    with pytest.raises(ValueError):
        unit("other","script")
    for p in ("gemini","qwen"):
        args=unit(p,"script")
        assert "StateDirectory=nih-desk-"+p in args
        assert "DynamicUser=yes" in args
        assert "PrivateTmp=yes" in args
        assert "ProtectHome=yes" in args
        assert "StateDirectoryMode=0700" in args
        assert "RuntimeMaxSec=1260" in args


def test_private_ticket(tmp_path):
    import hashlib
    from hub.provider_view import valid
    t = "b"*48
    assert not valid(tmp_path,t)
    p=tmp_path/"ticket"
    p.write_bytes(hashlib.sha256(t.encode()).digest())
    os.utime(p,(time.time()-1,)*2)
    assert valid(tmp_path,t)
    assert not valid(tmp_path,"a"*48)
    assert not valid(tmp_path,"")
    os.utime(p,(time.time()-101,)*2)
    assert not valid(tmp_path,t)


def test_qwen_desktop_targets_chat_not_marketing_site(hub):
    from scripts.provider_desktop import SITES
    from hub.provider_view import PAGE
    http, _ = hub
    auth(http)
    sites = http.get("/api/provider-tasks").json()["sites"]
    assert SITES["qwen"] == sites["qwen"] == "https://chat.qwen.ai/"
    assert SITES["gemini"] == "https://gemini.google.com/app"
    assert PAGE.index("history.replaceState") < PAGE.index("await import(")
    assert "if(panel) location.replace('/#qwen')" in PAGE
