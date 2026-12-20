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
    if item["aspect_ratio"] not in {"1:1", "4:5", "5:4", "4:3", "3:4", "16:9", "9:16", "3:2", "2:3"}:
        raise ValueError("Invalid ratio")
    return str(uuid.UUID(item["id"]))


def main(provider="qwen"):
    if provider not in ("qwen", "gemini"):
        raise ValueError("Unknown provider")
    label = "Gemini" if provider == "gemini" else "Qwen"
    folder = base()
    tasks = intake(folder, provider)
    if not tasks:
        print(f"No waiting {label} tasks. Create an image task in Studio > Web providers.")
        return
    print(f"{label} web. Select one set of waiting images. Never enter login details here.")
    groups = {}
    for item in tasks:
        groups.setdefault(item.get("batch_id") or item["id"], []).append(item)
    choices = list(groups.values())
    heads = [group[0] for group in choices]
    for i, t in enumerate(heads, 1):
        print(i, (t.get("batch_id") or t["id"])[:8], t["language"], t["aspect_ratio"],
              len(choices[i-1]), "waiting", "with reference" if t.get("has_reference") else "",
              ascii(t["prompt"][:60]))
    choice = input("Number or Enter to exit: ").strip()
    if not choice:
        return
    select_task(heads, choice)
    group = choices[int(choice)-1]
    ids = [select_task([item], "1") for item in group]
    if len(ids) > 10 or len(ids) != len(set(ids)):
        raise ValueError("Invalid group")
    if provider == "qwen":
        print("Qwen web terms prohibit automated interaction and downloads.")
    else:
        print("Respect Google terms and machine-readable access restrictions.")
    print("Use only with provider authorization. This can spend account quota.")
    print("Maximum submissions:", len(ids), "one image each. Stops on first unverified result.")
    if input("Type RUN to submit this selection: ").strip() != "RUN":
        return
    for index, tid in enumerate(ids, 1):
        cmd = [folder+"/.venv/bin/python", "-B", "-m", "scripts.qwen_gateway",
               "--provider", provider, "--task", tid]
        print(f"Image {index}/{len(ids)} - {tid[:8]}", flush=True)
        code = sp.call(SSH+[HOST, "cd "+shlex.quote(folder)+" && "+shlex.join(cmd)], timeout=650)
        if code:
            sys.exit(f"Stopped after {index-1} receipts. Check {tid[:8]} before resuming.")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "qwen")
    except (OSError, ValueError, sp.SubprocessError):
        sys.exit("Check task, SSH and server status. No receipt confirmed.")
