"""Run on the administrator PC. No cookies, passwords or API keys cross the SSH control channel."""
import base64
import hashlib
import json
import re
import shlex
import subprocess as sp
import sys
import threading
import uuid
import webbrowser

SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ConnectTimeout=12", "-o", "ServerAliveInterval=12", "-o", "ServerAliveCountMax=3"]
HOST = "ninja-vps-public"


def unit(provider,script):
 if provider not in ('gemini','qwen'): raise ValueError('Provider')
 name="nih-desk-"+provider
 return ["systemd-run","--quiet","--pipe","--collect","--wait","--unit=nih-provider-desktop","-p","DynamicUser=yes","-p","User="+name,"-p","StateDirectory="+name,"-p","StateDirectoryMode=0700","-p","RuntimeDirectory="+name,"-p","RuntimeDirectoryMode=0700","-p","PrivateTmp=yes","-p","ProtectHome=yes","-p","MemoryMax=1050M","-p","TasksMax=256","-p","RuntimeMaxSec=1260","-p","UMask=0077","/usr/bin/python3","-B",script,provider]


def base():
    folder = sp.check_output(SSH+[HOST, "systemctl show ninja-image-hub -p WorkingDirectory --value"],
                             timeout=20).decode().strip()
    if not re.fullmatch(r"/opt/ninja-image-hub/releases/[a-zA-Z0-9_-]+",folder):
        raise RuntimeError("Unexpected install directory")
    return folder


def intake(folder, provider, task=None, bits=None):
    cmd = ["runuser","-u","ninja-image","--",folder+"/.venv/bin/python","-B",
           "-m","scripts.desk_inbox",provider]
    if task:
        cmd.append(str(uuid.UUID(task)))
    return json.loads(sp.check_output(SSH+[HOST, "cd "+shlex.quote(folder)+" && "+shlex.join(cmd)],
                                     input=bits, timeout=100))


def panel():
    config = json.loads(sp.check_output(SSH+[HOST,"tailscale serve status --json"],timeout=20))
    for host, settings in config.get("Web",{}).items():
        if re.fullmatch(r"[a-z0-9.-]+\.ts\.net:[0-9]{1,5}",host) and settings.get("Handlers",{}).get("/",{}).get("Proxy","").rstrip("/")=="http://127.0.0.1:18882":
            return "https://"+host
    raise RuntimeError("Private panel unavailable")


def desktop_command(folder, provider, task):
    cmd = unit(provider, folder+"/scripts/provider_desktop.py")
    if task and provider == "qwen":
        # Only the selected, validated task crosses the local pipe on the VPS.
        # Neither the prompt nor file content enters shell history or argv.
        tid = str(uuid.UUID(task))
        read = ["runuser", "-u", "ninja-image", "--", folder+"/.venv/bin/python", "-B",
                "-m", "scripts.qwen_gateway", "--provider", "qwen", "--read", tid]
        return ("cd " + shlex.quote(folder) + " && (" + shlex.join(read) + " && cat) | "
                + shlex.join(cmd + ["guide", tid]))
    return shlex.join(cmd + (["collect"] if task else []))


def run(provider, probe=False, login_only=False):
    if provider not in ("gemini","qwen"):
        raise ValueError("Unsupported provider")
    folder = base()
    origin = panel()
    tasks = [] if login_only or probe else intake(folder,provider)
    task = None
    if tasks and not probe:
        print("Enter = sign in only. Or select one waiting task to import its download.")
        for i, t in enumerate(tasks,1):
            print(i, t["id"][:8], t["language"], t["aspect_ratio"], "part", t.get("image_index", 1),
                  "with reference" if t.get("has_reference") else "", ascii(t["prompt"][:40]))
        n = input("Task number or Enter: ").strip()
        if n:
            if not n.isdecimal() or not 1 <= int(n) <= len(tasks):
                raise ValueError("Task number")
            task = tasks[int(n)-1]["id"]
    print("Starting the private server browser. Only one desktop can run at a time.",flush=True)
    command = desktop_command(folder, provider, task)
    desk = sp.Popen(SSH+[HOST,command],stdin=sp.PIPE,stdout=sp.PIPE)
    stop = threading.Event()
    closing = b"exit\n"
    try:
        info = json.loads(desk.stdout.readline(4096))
        if not re.fullmatch("[0-9a-f]{48}",info["nonce"]):
            raise RuntimeError("Invalid desktop ticket")
        if probe:
            import asyncio, websockets
            async def check():
                async with websockets.connect(origin.replace("https:","wss:")+"/desk-stream",
                        origin=origin, subprotocols=["binary","desk."+info["nonce"]]) as ws:
                    header = await asyncio.wait_for(ws.recv(),8)
                    if not header.startswith(b"RFB"):
                        raise RuntimeError("Display handshake failed")
            asyncio.run(check())
            print("Private server display ready.")
            return
        if not webbrowser.open_new_tab(origin+"/provider-desktop#"+info["nonce"]):
            raise RuntimeError("Could not open browser")
        print("Check the provider address. Sign in there. Never type passwords into this window.")
        print("If Chrome is not focused, click its window first. Clipboard sharing is off.")
        if task and provider == "qwen":
            print("Open the local guide tab. Check both model labels in Qwen before sending.")
        if task:
            print("Use the provider's Download button for one original. Wait for the Hub receipt.")
        print("When finished return here and press ENTER to disconnect. Limit: 20 minutes.")
        def listen():
            try:
                if sys.platform == "win32":
                    import msvcrt
                    while msvcrt.getwch() != "\r":
                        pass
                else:
                    input()
            finally:
                stop.set()
        threading.Thread(target=listen,daemon=True).start()
        line = []
        def read():
            line.append(desk.stdout.readline(29*1024**2))
            stop.set()
        threading.Thread(target=read,daemon=True).start()
        while not stop.wait(3):
            if desk.poll() is not None:
                break
            desk.stdin.write(b"ping\n")
            desk.stdin.flush()
        if task and line and line[0].startswith(b"ORIGINAL "):
            bits = base64.b64decode(line[0].split()[1],validate=True)
            if not 0 < len(bits) <= 20*1024**2:
                raise RuntimeError("Invalid file length")
            result = intake(folder,provider,task,bits)
            if result["sha256"] != hashlib.sha256(bits).hexdigest() or result["id"] != task:
                raise RuntimeError("Receipt mismatch. Review the existing task.")
            print("Verified original in Studio > Web providers > Review:",task)
            closing = b"done\n"
        elif task:
            print("No confirmed import. Check Studio before retrying.")
    finally:
        if desk.poll() is None:
            try:
                desk.stdin.write(closing)
                desk.stdin.close()
                desk.wait(timeout=22)
            except (OSError,sp.TimeoutExpired):
                desk.terminate()


if __name__ == "__main__":
    try:
        run(sys.argv[1], sys.argv[2:] == ["--probe"], sys.argv[2:] == ["--login-only"])
    except Exception as exc:
        print("Desktop unavailable:",type(exc).__name__,". Close other Hub desktops and check SSH.")
        sys.exit(1)