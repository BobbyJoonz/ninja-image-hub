"""Poll the Hub and alert on the conditions that actually cost money or data.

    python scripts/watch.py --once                       # cron/systemd-timer friendly
    python scripts/watch.py --interval 60 --webhook https://example/hook
    NINJA_ADMIN_PASSWORD=... python scripts/watch.py     # also checks queue age

Conditions (each can be tuned or disabled with 0):

* panel unreachable for N consecutive polls
* free disk below the Hub's own min_free_disk_mb (or --disk-min-mb)
* system drive (C: on Windows) free below --system-drive-min-mb (opt-in, default 0/off):
  the Hub's data volume can be fine while pip/npm/Chrome temp files fill the system drive
* unresolved ``unknown`` jobs (upstream outcome uncertain, nobody reconciled)
* queue not draining: queued work while zero workers run
* oldest queued job older than --queued-age-min (needs admin password)
* accounts blocked by identity verification (``accounts_identity_blocked`` > 0)
* every paid account in provider cooldown (``accounts_cooldown`` >= ``accounts_paid`` > 0):
  dispatch waits until cooldown expiry and nothing auto-retries

Alerts are de-duplicated through a state file and re-sent after --repeat-min minutes.
The webhook receives JSON ``{"text": ..., "alerts": [...], "health": {...}}``.
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

try:
    import httpx
except ImportError:  # pragma: no cover
    sys.exit("httpx is required (pip install -r requirements.txt)")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _panel import Panel  # noqa: E402


def evaluate(health, queue=None, options=None, *, system_drive_free_mb=None,
             system_drive_label="system drive"):
    """Pure alert evaluation; returns a list of alert dicts.

    ``system_drive_free_mb`` is the local OS system drive's free space (collected by the
    watcher process, not from the panel); it is only evaluated when
    ``options["system_drive_min_mb"] > 0``.
    """
    options = options or {}
    alerts = []
    if health is None:
        alerts.append(
            {
                "key": "unreachable",
                "text": "Panel is unreachable; the control plane may be down.",
            }
        )
        return alerts
    disk_min = int(options.get("disk_min_mb", 0) or 0)
    free = health.get("disk_free_mb")
    if disk_min and free is not None and free < disk_min:
        alerts.append(
            {
                "key": "disk_low",
                "text": f"Low disk: {free} MB free (< {disk_min} MB). Dispatch is paused.",
            }
        )
    elif health.get("disk_low"):
        alerts.append(
            {
                "key": "disk_low",
                "text": f"Hub reports low disk ({health.get('disk_free_mb')} MB free).",
            }
        )
    unresolved = int(health.get("unresolved_unknown") or 0)
    unresolved_min = int(options.get("unresolved_min", 1) or 0)
    if unresolved_min and unresolved >= unresolved_min:
        alerts.append(
            {
                "key": "unresolved_unknown",
                "text": f"{unresolved} unknown job(s) awaiting reconciliation; check for a delivered image before re-submitting.",
            }
        )
    identity_blocked = int(health.get("accounts_identity_blocked") or 0)
    if identity_blocked > 0:
        alerts.append(
            {
                "key": "identity_blocked",
                "text": (
                    f"{identity_blocked} account(s) are blocked by identity verification; "
                    "queued jobs wait until resolved."
                ),
            }
        )
    cooldown = int(health.get("accounts_cooldown") or 0)
    paid = int(health.get("accounts_paid") or 0)
    if paid > 0 and cooldown >= paid:
        # A provider cooldown (rate_limited after 429/usage-limit) is visible but not a
        # failure: alert only when it covers every paid account, so dispatch waits for the
        # expiry instead of silently appearing ready.
        alerts.append(
            {
                "key": "provider_cooldown",
                "text": (
                    f"All {paid} paid account(s) are in provider cooldown; dispatch waits "
                    "until cooldown expiry (no automatic retry)."
                ),
            }
        )
    queued = int(health.get("queued") or 0)
    workers = int(health.get("running_workers") or 0)
    accounts = int(health.get("accounts") or 0)
    if int(options.get("workers_down_min", 2) or 0):
        # Zero workers with queued work for N consecutive polls is a stall, not idleness.
        if queued > 0 and workers == 0 and accounts > 0:
            alerts.append(
                {
                    "key": "workers_down",
                    "text": f"{queued} job(s) queued but no browser worker is running.",
                }
            )
    effort_below = int(health.get("effort_below_requested_24h") or 0)
    effort_min = int(options.get("effort_below_min", 1) or 0)
    if effort_min and effort_below >= effort_min:
        alerts.append(
            {
                "key": "effort_downgrade",
                "text": f"{effort_below} image job(s) in 24h ran below the requested thinking effort; check the Jobs badges before trusting output quality.",
            }
        )
    system_drive_min = int(options.get("system_drive_min_mb", 0) or 0)
    if system_drive_min and system_drive_free_mb is not None:
        try:
            free_sys = int(system_drive_free_mb)
        except (TypeError, ValueError):
            free_sys = None
        if free_sys is not None and free_sys < system_drive_min:
            alerts.append(
                {
                    "key": "system_drive_low",
                    "text": (
                        f"{system_drive_label} has only {free_sys} MB free (< {system_drive_min} MB); "
                        "pip/npm/Chrome temp files can fail when it fills. The Hub's data volume "
                        "may still be fine."
                    ),
                }
            )
    age_limit = float(options.get("queued_age_min", 0) or 0)
    for key, message in (
        ("accounts_invalid_cooldown", "Malformed account cooldown. Check timestamps."),
        ("gallery_full", "Gallery budget reached. Review originals before resuming."),
        ("resource_reason", "Memory admission paused. Running jobs are preserved."),
    ):
        if health.get(key) and (key != "resource_reason" or queued):
            alerts.append({"key": key, "text": message})
    if queue and age_limit:
        oldest = queue.get("oldest_queued_age_min")
        if oldest is not None and oldest > age_limit:
            alerts.append(
                {
                    "key": "queue_age",
                    "text": f"Oldest queued job is {oldest} min old (> {age_limit} min).",
                }
            )
    return alerts


def load_state(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    try:
        Path(path).write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def system_drive_free_mb():
    """Free MB on the local OS system drive (C: on Windows, / elsewhere), or None.

    The watcher runs on the Hub host, so it can see the drive that the panel's
    ``disk_free_mb`` (the data volume) does not cover. Read-only and never raises.
    """
    drive = os.getenv("SystemDrive", "") if os.name == "nt" else ""
    target = (drive + os.sep) if drive else os.sep
    try:
        return shutil.disk_usage(target).free // (1024 * 1024)
    except OSError:
        return None


def system_drive_label():
    drive = os.getenv("SystemDrive", "") if os.name == "nt" else ""
    return (drive + os.sep) if drive else "/"


def fetch_health(base):
    response = httpx.get(base.rstrip("/") + "/api/health", timeout=10)
    response.raise_for_status()
    return response.json()


def send_webhook(url, text, alerts, health):
    payload = {"text": text, "alerts": alerts, "health": health}
    response = httpx.post(url, json=payload, timeout=15)
    response.raise_for_status()
    return response.status_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", default="http://127.0.0.1:8081")
    parser.add_argument("--interval", type=int, default=60, help="seconds between polls")
    parser.add_argument("--once", action="store_true", help="single poll; exit 1 if alerts fired")
    parser.add_argument(
        "--webhook",
        default=os.getenv("NINJA_WEBHOOK_URL", ""),
        help="POST JSON alerts to this URL (default: NINJA_WEBHOOK_URL)",
    )
    parser.add_argument("--state", default=str(Path.home() / ".ninja-hub-watch.json"))
    parser.add_argument("--repeat-min", type=float, default=30)
    parser.add_argument("--disk-min-mb", type=int, default=0, help="override; 0 uses the Hub value")
    parser.add_argument(
        "--system-drive-min-mb",
        type=int,
        default=0,
        help="warn when the local OS system drive has less free space (0 = off; e.g. 4096)",
    )
    parser.add_argument("--unresolved-min", type=int, default=1)
    parser.add_argument("--queued-age-min", type=float, default=15)
    parser.add_argument("--effort-below-min", type=int, default=1)
    parser.add_argument("--password", default=os.getenv("NINJA_ADMIN_PASSWORD", ""))
    args = parser.parse_args()

    state = load_state(args.state)
    unreachable_streak = 0
    options = {
        "disk_min_mb": args.disk_min_mb,
        "unresolved_min": args.unresolved_min,
        "queued_age_min": args.queued_age_min,
        "workers_down_min": 2,
        "effort_below_min": args.effort_below_min,
        "system_drive_min_mb": args.system_drive_min_mb,
    }
    panel = None
    while True:
        health = None
        queue = None
        try:
            health = fetch_health(args.panel)
            unreachable_streak = 0
            if args.password:
                if panel is None:
                    panel = Panel(args.panel, args.password, timeout=15)
                    panel.login()
                queue = panel.queue()
        except Exception as exc:  # noqa: BLE001 - any failure is "unreachable"
            unreachable_streak += 1
            panel = None
            if unreachable_streak >= 2:
                health = None
            print(f"[watch] poll failed ({unreachable_streak}): {exc}", file=sys.stderr)

        alerts = evaluate(
            health,
            queue,
            options,
            system_drive_free_mb=(
                system_drive_free_mb() if args.system_drive_min_mb > 0 else None
            ),
            system_drive_label=system_drive_label(),
        )
        now = time.time()
        fresh = []
        for alert in alerts:
            last = state.get(alert["key"], 0)
            if now - last >= args.repeat_min * 60:
                fresh.append(alert)
                state[alert["key"]] = now
        if fresh:
            text = "Ninja Image Hub alert:\n- " + "\n- ".join(a["text"] for a in fresh)
            print(text)
            if args.webhook:
                try:
                    send_webhook(args.webhook, text, fresh, health or {})
                except Exception as exc:  # noqa: BLE001
                    print(f"[watch] webhook failed: {exc}", file=sys.stderr)
            save_state(args.state, state)
        else:
            print(f"[watch] ok ({len(alerts)} alert(s), {len(fresh)} new)")

        if args.once:
            return 1 if fresh else 0
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    sys.exit(main())
