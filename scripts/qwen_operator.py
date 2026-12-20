"""Private Windows launcher. Explicit job selection, no keys, browser data or public server."""
import shlex
import subprocess as sp
import sys
import uuid

from provider_login import HOST, SSH, base, intake


def select_task(tasks, answer):
    if not answer.isascii() or not answer.isdecimal() or not 1 <= int(answer) <= len(tasks):
        raise ValueError("Invalid selection")
    item = tasks[int(answer)-1]
    if item["aspect_ratio"] != "1:1":
        raise ValueError("Square only")
    return str(uuid.UUID(item["id"]))


def main():
    folder = base()
    tasks = intake(folder, "qwen")
    if not tasks:
        print("No waiting Qwen tasks. Create a square text-only task in Studio > Web providers.")
        return
    print("Qwen web, one square text-only request. Never enter login details here.")
    for i, t in enumerate(tasks, 1):
        print(i, t["id"][:8], t["language"], t["aspect_ratio"], ascii(t["prompt"][:60]))
    choice = input("Number or Enter to exit: ").strip()
    if not choice:
        return
    tid = select_task(tasks, choice)
    print("Qwen web terms prohibit automated interaction and downloads.")
    print("Use only with provider authorization. This can spend account quota.")
    if input("Type RUN to submit this one authorized job: ").strip() != "RUN":
        return
    cmd = [folder+"/.venv/bin/python", "-B", "-m", "scripts.qwen_gateway", "--task", tid]
    print("Waiting for one receipt. If interrupted, check the SAME task in Studio.", flush=True)
    code = sp.call(SSH+[HOST, "cd "+shlex.quote(folder)+" && "+shlex.join(cmd)], timeout=650)
    if code:
        sys.exit("No verified receipt. Do not create a replacement. Check the original task.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sp.SubprocessError):
        sys.exit("Check task, SSH and server status. No receipt confirmed.")
