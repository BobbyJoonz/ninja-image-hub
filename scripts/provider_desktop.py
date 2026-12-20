"""Temporary SSH-only VNC desktop for interactive provider login and download."""
import json
import base64
import os
from pathlib import Path
import secrets
import select
import hashlib
import subprocess as sp
import sys
import time

SITES = {"gemini": "https://gemini.google.com/app", "qwen": "https://chat.qwen.ai/"}


def finished(inbox):
    files = list(inbox.iterdir())
    if len(files) != 1:
        return None
    path = files[0]
    if (path.is_symlink() or not path.is_file() or path.suffix.lower() not in
            (".jpg", ".jpeg", ".png", ".webp") or time.time()-path.stat().st_mtime < 2):
        return None
    if not 0 < path.stat().st_size <= 20*1024**2:
        return None
    return path


def run(provider, collect=False, guide_id=None):
    import fcntl
    if provider not in SITES or os.getuid() == 0:
        raise RuntimeError("Run as a dedicated desktop user.")
    os.umask(0o077)
    home = Path(os.environ["STATE_DIRECTORY"])
    tmp = Path(os.environ["RUNTIME_DIRECTORY"])
    lock = (home / ".desktop.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.environ.update(HOME=str(home), DISPLAY=":71", XAUTHORITY=str(tmp/"auth"),
                      XDG_RUNTIME_DIR=str(tmp), LANG="C.UTF-8")
    (tmp/"auth").touch()
    sp.run(["xauth", "source", "-"], input="add :71 . "+secrets.token_hex(16)+"\n",
           text=True, check=True, stdout=sp.DEVNULL)
    uds = tmp/"rfb"
    token = secrets.token_hex(24)
    (tmp/"ticket").write_bytes(hashlib.sha256(token.encode()).digest())
    profile = home/"browser"
    default = profile/"Default"
    default.mkdir(mode=0o700, parents=True, exist_ok=True)
    inbox = home/"inbox"/secrets.token_hex(12)
    inbox.mkdir(mode=0o700, parents=True)
    prefs = default/"Preferences"
    settings = json.loads(prefs.read_text()) if prefs.is_file() else {}
    settings.setdefault("download", {}).update(default_directory=str(inbox), prompt_for_download=False)
    settings.setdefault("savefile", {})["default_directory"] = str(inbox)
    settings["credentials_enable_service"] = False
    settings.setdefault("profile", {})["password_manager_enabled"] = False
    temp = prefs.with_suffix(".new")
    temp.write_text(json.dumps(settings))
    temp.replace(prefs)
    children = []

    def start(args):
        p = sp.Popen(args, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        children.append(p)
        return p

    try:
        display = start(["Xtigervnc", ":71", "-auth", str(tmp/"auth"), "-nolisten", "tcp",
                         "-geometry", "1200x780", "-depth", "24", "-localhost", "yes",
                         "-SecurityTypes", "None", "-rfbport", "-1", "-rfbunixpath", str(uds),
                         "-rfbunixmode", "0600", "-AlwaysShared=0", "-NeverShared=1",
                         "-SendCutText=0", "-AcceptCutText=0"])
        for _ in range(60):
            if uds.is_socket():
                break
            time.sleep(.1)
        if display.poll() is not None or not uds.is_socket():
            raise RuntimeError("Private display failed")
        if f"pid={display.pid}," in sp.check_output(["ss","-ltnp"], text=True):
            raise RuntimeError("Unexpected TCP display")
        for path, rights in ((tmp,"x"),(uds,"rw"),(tmp/"ticket","r")):
            sp.run(["setfacl","-m","u:ninja-image:"+rights,str(path)],check=True)
        tabs = [SITES[provider]]
        if guide_id:
            if provider != "qwen" or not collect:
                raise ValueError("Unexpected guide")
            from qwen_guide import prepare
            tabs.append(prepare(tmp, sys.stdin.buffer, guide_id).as_uri())
        browser = start(["google-chrome", "--user-data-dir="+str(profile), "--no-first-run",
                         "--no-default-browser-check", "--disable-dev-shm-usage",
                         "--window-position=0,0", "--window-size=1200,780", "--lang=en-US",
                         *tabs])
        for _ in range(80):
            if any(p.poll() is not None for p in children):
                raise RuntimeError("Desktop component failed")
            windows = sp.check_output(["xwininfo","-root","-tree"],text=True,stderr=sp.DEVNULL)
            if "Google-chrome" in windows or "google-chrome" in windows.lower():
                break
            time.sleep(.25)
        else:
            raise RuntimeError("Browser did not start")
        print(json.dumps({"nonce":token}),flush=True)
        end = time.monotonic()+1200
        while time.monotonic()<end and all(p.poll() is None for p in children):
            if collect:
                path = finished(inbox)
                if path:
                    with path.open("rb") as f:
                        data = f.read(20*1024**2+1)
                    if len(data) <= 20*1024**2:
                        print("ORIGINAL "+base64.b64encode(data).decode("ascii"), flush=True)
                        collect = False
            if select.select([sys.stdin],[],[],1)[0]:
                cmd = sys.stdin.readline().strip()
                if cmd == "done":
                    path = finished(inbox)
                    if path:
                        if not collect and "data" in locals() and path.read_bytes() == data:
                            path.unlink()
                    break
                if cmd != "ping":
                    break
        print("CLOSED",flush=True)
    finally:
        for p in reversed(children):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=6)
                except sp.TimeoutExpired:
                    p.kill()
                    p.wait()
        try:
            inbox.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[2] == "guide":
        run(sys.argv[1], True, sys.argv[3])
    else:
        run(sys.argv[1], sys.argv[2:] == ["collect"])