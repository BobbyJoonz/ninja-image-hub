"""Interactive noVNC display, available only with a short-lived SSH or panel capability."""
import asyncio
import hashlib
import hmac
from pathlib import Path
import re
import time

from fastapi import WebSocket
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path("/run")
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ninja Image Hub | Private server desktop</title>
<style>body{background:#101820;color:#eef6fa;margin:0;font:15px system-ui}
header{height:56px;display:flex;align-items:center;gap:15px;padding:0 20px}
button{color:#10202a;background:#9cedcb;padding:8px 18px;border:0;border-radius:8px;margin-left:auto}
main{width:100vw;height:calc(100vh - 56px)}small{color:#a1bbcf}</style>
<header><b>Ninja Image Hub</b><span id="state">Connecting…</span>
<small>Sign in only in Chrome. Disconnect closes the panel browser and keeps its profile.</small>
<button id="close">Disconnect</button></header><main></main>
<script type="module">
import RFB from '/desk-assets/core/rfb.js';
const fragment = location.hash.slice(1);
const panel = fragment.startsWith('panel.');
const ticket = panel ? fragment.slice(6) : fragment;
history.replaceState(null, '', location.pathname);
const state = document.getElementById('state');
if (/^[a-f0-9]{48}$/.test(ticket)) {
 const display = new RFB(document.querySelector('main'), 'wss://' + location.host + '/desk-stream',
                  {wsProtocols:['binary',(panel ? 'panel.' : 'desk.')+ticket]});
 display.scaleViewport=true;
 display.resizeSession=false;
 display.addEventListener('connect',()=>{state.textContent='Connected · private server browser'});
 display.addEventListener('disconnect',()=>{state.textContent=panel?'Disconnected · reopen from Accounts':'Disconnected · reopen the launcher to sign in'});
 document.getElementById('close').onclick=()=>display.disconnect();
} else {state.textContent='Open the VPS launcher to connect.'}
</script></html>"""


def valid(folder, ticket):
    if not re.fullmatch(r"[a-f0-9]{48}",ticket):
        return False
    try:
        receipt = folder/"ticket"
        if not 0 <= time.time()-receipt.stat().st_mtime < 100:
            return False
        return hmac.compare_digest(receipt.read_bytes(),hashlib.sha256(ticket.encode()).digest())
    except OSError:
        return False


async def relay(ws, folder):
    reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(str(folder/"rfb")),3)
    async def to_browser():
        while data := await reader.read(65536):
            await ws.send_bytes(data)
    async def to_server():
        async for data in ws.iter_bytes():
            if len(data)>65536:
                return
            writer.write(data)
            await writer.drain()
    tasks = set()
    try:
        await ws.accept(subprotocol="binary")
        tasks = {asyncio.create_task(to_browser()),asyncio.create_task(to_server())}
        await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED,timeout=1200)
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        writer.close()
        await writer.wait_closed()


def register(app, ctx):
    assets = Path("/usr/share/novnc")
    cfg = ctx.DATA/"desktop-origin"
    if not cfg.is_file() or not (assets/"core/rfb.js").is_file():
        return
    origin = cfg.read_text().strip()
    if not re.fullmatch(r"https://[a-z0-9.-]+\.ts\.net:[0-9]{1,5}",origin):
        return
    app.mount("/desk-assets", StaticFiles(directory=str(assets)), name="desk-assets")
    from . import qwen_login
    panel = qwen_login.register(app, ctx, origin, valid)
    active = set()

    @app.get("/provider-desktop")
    def desktop():
        return HTMLResponse(PAGE, headers={
            "Cache-Control":"no-store", "Referrer-Policy":"no-referrer",
            "X-Frame-Options":"DENY", "X-Content-Type-Options":"nosniff",
            "Content-Security-Policy":"default-src 'self'; connect-src 'self' "+origin.replace("https:","wss:")+
            "; frame-ancestors 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"})

    @app.websocket("/desk-stream")
    async def connect(ws: WebSocket):
        protocols = ws.scope.get("subprotocols",[])
        if (ws.headers.get("origin")!=origin or len(protocols)!=2 or protocols[0]!="binary"
                or not protocols[1].startswith(("desk.", "panel."))):
            return await ws.close(code=1008)
        if protocols[1].startswith("panel."):
            return await panel.connect(ws, protocols[1][6:], relay)
        ticket = protocols[1][5:]
        for name in ("gemini","qwen"):
            folder = ROOT/("nih-desk-"+name)
            if valid(folder,ticket) and name not in active:
                active.add(name)
                try:
                    await relay(ws,folder)
                except (OSError, RuntimeError, TimeoutError):
                    pass
                finally:
                    active.discard(name)
                return
        await ws.close(code=1008)
