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
<style>
*{box-sizing:border-box}body{background:#101820;color:#eef6fa;margin:0;font:15px system-ui;
height:100vh;height:100dvh;display:flex;flex-direction:column}
header{display:flex;align-items:center;flex-wrap:wrap;gap:10px;padding:10px 14px}
button,a{font:inherit;color:#10202a;background:#9cedcb;padding:8px 14px;border:0;border-radius:8px;
cursor:pointer;text-decoration:none}#close{margin-left:auto}#size{background:#d4e3ee}
main{width:100%;min-height:0;flex:1;overflow:hidden}small{color:#c1d2df}
@media(max-width:700px){header{font-size:13px}small{width:100%}}
</style>
<header><b id="brand">Ninja Image Hub</b><span id="state" role="status">Connecting…</span>
<small id="hint">Sign in inside Chrome. Disconnect when done.</small>
<button id="size" hidden>100%</button><button id="close" hidden>Disconnect</button>
<a id="back" href="/" hidden>Back to Hub</a></header><main></main>
<script type="module">
const fragment = location.hash.slice(1);
history.replaceState(null, '', location.pathname);
const panel = fragment.startsWith('panel.');
const ticket = panel ? fragment.slice(6) : fragment;
const state = document.getElementById('state'), back = document.getElementById('back');
const close = document.getElementById('close'), size = document.getElementById('size');
const hint = document.getElementById('hint');
if (panel) {
 document.getElementById('brand').textContent='Qwen · VPS';
 hint.textContent='Check chat.qwen.ai in Chrome. Sign in, confirm your account there, then disconnect.';
 back.href='/#qwen';
 close.textContent='Disconnect & return';
}
let ended=false, display;
function finish(message) {
 if (ended) return;
 ended=true;
 state.textContent=message;
 close.hidden=size.hidden=true;
 hint.textContent=panel?'Reopen the browser from Accounts to check your sign-in.':'Reopen the launcher to connect.';
 back.hidden=false;
 document.querySelector('main').replaceChildren();
}
async function connect() {
 if (!/^[a-f0-9]{48}$/.test(ticket)) return finish('This link is missing or expired.');
 const timeout=setTimeout(()=>{
   finish('Display connection timed out.');
   display?.disconnect();
 }, 20000);
 try {
   const {default:RFB}=await import('/desk-assets/core/rfb.js');
   if (ended) return;
   display = new RFB(document.querySelector('main'), 'wss://' + location.host + '/desk-stream',
                    {wsProtocols:['binary',(panel ? 'panel.' : 'desk.')+ticket]});
   display.scaleViewport=true;
   display.resizeSession=false;
   display.addEventListener('connect',()=>{
     clearTimeout(timeout);
     if (ended) return;
     state.textContent='Browser connected';
     close.hidden=size.hidden=false;
     display.focus();
   });
   display.addEventListener('disconnect',()=>{
     clearTimeout(timeout);
     finish('Browser disconnected.');
   });
   size.onclick=()=>{
     display.scaleViewport=!display.scaleViewport;
     size.textContent=display.scaleViewport?'100%':'Fit';
     display.focus();
   };
   close.onclick=()=>{
     display.disconnect();
     if(panel) location.replace('/#qwen');
   };
   window.addEventListener('pagehide',()=>display.disconnect(),{once:true});
 } catch {
   clearTimeout(timeout);
   finish('Could not load the private display.');
   display?.disconnect();
 }
}
connect();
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
