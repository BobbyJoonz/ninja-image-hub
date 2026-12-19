"""Worker process lifecycle: ports, environment, launch, stop and orphan reclaim.

The diagnostics/status helpers stay in workers.py; this module owns the child-process
side only. Both are re-exported from workers.py so the runtime and tests keep one entry point.
"""

import os
import shutil
import socket
import subprocess
import sys
import threading
import time

import httpx
import psutil
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .gateway_patches import apply_worker_patches
from .worker_setup import (
    WORKER_ENV_ALLOWLIST,
    _read_auto_login,
    display_mode,
    display_state,
    ensure_worker_copy,
    runtime_installed,
    worker_command,
    worker_env,
)



def worker_rss_mb(ctx, account_id):
    with ctx.proc_guard:
        p = ctx.processes.get(account_id)
    if not p or p.poll() is not None:
        return None
    try:
        import time as clock
        cached = getattr(ctx, "rss_observations", {}).get(account_id)
        if cached and cached[0] is p and clock.monotonic() - cached[1] < 5:
            return cached[2]
        parent = psutil.Process(p.pid)
        tree = [parent] + parent.children(recursive=True)
        total = 0
        for child in tree:
            try:
                total += child.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        rss = round(total / 1048576, 1)
        with ctx.proc_guard:
            if not hasattr(ctx, "rss_observations"):
                ctx.rss_observations = {}
            ctx.rss_observations[account_id] = (p, clock.monotonic(), rss)
        return rss
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def upstream(ctx, acc):
    # A login/probe may have captured the account before an asynchronous wake.
    # Never point that caller at the old, potentially foreign listener.
    port = getattr(ctx, "relocated_ports", {}).get(acc.get("id"), acc["port"])
    return f"http://127.0.0.1:{port}"




def listening(ctx, port: int):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def port_available(ctx, port):
    if ctx.listening(port):
        return False
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def allocate_port(ctx):
    """Pick a free worker port.

    GATEWAY_PORT_BASE isolates tests (and a second dev instance) from the live panel's
    41000-41999 range instead of racing it for ports.
    """
    try:
        base = int(os.getenv("GATEWAY_PORT_BASE", "41000"))
    except ValueError:
        base = 41000
    if not 1024 <= base <= 65535 - 999:
        raise HTTPException(503, "Invalid local worker port range.")
    with ctx.engine.connect() as c:
        used = {r[0] for r in c.execute(select(ctx.accounts.c.port))}
    for p in range(base, base + 1000):
        if p not in used and ctx.port_available(p):
            return p
    raise HTTPException(503, "No free local worker port.")


def process_state(ctx, acc):
    with ctx.proc_guard:
        p = ctx.processes.get(acc["id"])
        if p is not None and p.poll() is None:
            return "running"
    return "stopped"


def upstream_probe(ctx, acc):
    try:
        r = httpx.get(trust_env=False, url=ctx.upstream(acc) + "/health", timeout=0.6)
        return r.status_code == 200
    except httpx.RequestError:
        return False










def _kill_tree(pid, timeout=6):
    """Terminate a process and its children (Chrome is a child of the Node gateway)."""
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
    except psutil.Error:
        return
    for child in children:
        try:
            child.terminate()
        except psutil.Error:
            pass
    try:
        parent.terminate()
    except psutil.Error:
        pass
    done, alive = psutil.wait_procs([parent] + children, timeout=timeout)
    for proc in alive:
        try:
            proc.kill()
        except psutil.Error:
            pass


def reclaim_orphan_worker(ctx, acc):
    """Kill a gateway left behind by a hard-killed panel so the port can be rebound.

    A previous process that died without its shutdown hook (taskkill /F, OOM, container
    stop) leaves `node src/server.js` and its Chrome children running. They hold the
    account port, so the next start is refused forever. Only processes that provably
    belong to this account's workspace are touched.
    """
    if ctx.port_available(acc["port"]):
        return False
    worker_dir = str(ctx.DATA / "accounts" / acc["id"] / "gateway")
    killed = 0
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name not in ("node", "node.exe", "nodejs"):
                continue
            argv = proc.info.get("cmdline") or []
            if not any(os.path.normpath(arg) in (
                os.path.normpath("src/server.js"), os.path.join(worker_dir, "src", "server.js")
            ) for arg in argv[1:]):
                continue
            try:
                cwd = proc.cwd()
            except psutil.Error:
                cwd = ""
            if not cwd or os.path.realpath(cwd) != os.path.realpath(worker_dir):
                continue
            # A matching command line alone does not establish port ownership.
            connections = getattr(proc, "net_connections", None) or proc.connections
            if not any(s.status == psutil.CONN_LISTEN and s.laddr.port == acc["port"]
                       for s in connections(kind="tcp")):
                continue
            _kill_tree(proc.pid)
            killed += 1
        except psutil.Error:
            continue
    if not killed:
        return False
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if ctx.port_available(acc["port"]):
            return True
        time.sleep(0.25)
    return ctx.port_available(acc["port"])


def touch_account(ctx, account_id):
    """Record real use of an account's browser, so the idle reaper leaves it alone."""
    ctx.account_activity[account_id] = time.monotonic()


def wake_worker_async(ctx, acc):
    """Start a worker on demand (queued job, login page) without fighting the operator.

    Deliberately separate from the crash supervisor: an operator Stop is respected unless
    the account is only idle-reaped, and repeated failed wake attempts back off so a broken
    install cannot spawn a process every two seconds.
    """
    aid = acc["id"]
    now = time.monotonic()
    state = ctx.wake_state.get(aid)
    if state and now < state["next"]:
        return False
    attempts = (state["attempts"] if state else 0) + 1
    # Back off (20s, 40s, ... up to 5 min) so a broken install cannot spawn a process every
    # scheduler tick. After many failures it keeps a slow retry instead of giving up.
    delay = min(20 * (2 ** (attempts - 1)), 300)
    ctx.wake_state[aid] = {"attempts": attempts, "next": now + delay}
    ctx.idle_stopped.discard(aid)
    ctx.suppressed_workers.discard(aid)
    ctx.worker_restart_state.pop(aid, None)
    touch_account(ctx, aid)
    ctx.start_worker_async(acc, manual=False)
    return True








def _launch_address(ctx, acc):
    """Called under proc_guard. Change only the stopped worker's local endpoint."""
    aid, old = acc["id"], acc["port"]
    if ctx.port_available(old):
        return acc
    if ctx.active_per_account.get(aid, 0):
        raise RuntimeError("Port recovery deferred while the account has active jobs.")
    accounts, jobs = ctx.accounts, ctx.jobs
    running = select(jobs.c.id).where(
        jobs.c.account_id == aid, jobs.c.status == "running"
    ).exists()
    with ctx.engine.connect() as conn:
        if conn.scalar(select(running)):
            raise RuntimeError("Port recovery deferred while the account has running jobs.")
    ctx.reclaim_orphan_worker(acc)
    if ctx.port_available(old):
        return acc
    for _ in range(3):
        try:
            new = ctx.allocate_port()
        except HTTPException as error:
            raise RuntimeError(
                f"Port {old} unavailable. No free local worker port in configured range."
            ) from error
        if new == old or not ctx.port_available(new):
            continue
        try:
            with ctx.engine.begin() as conn:
                result = conn.execute(accounts.update().where(
                    accounts.c.id == aid,
                    accounts.c.port == old,
                    accounts.c.archived_at.is_(None),
                    ~running,
                ).values(port=new))
                if result.rowcount != 1:
                    raise RuntimeError("Port recovery deferred: account or running jobs changed.")
        except IntegrityError:
            # A concurrent account registration can win the unique port constraint.
            continue
        if not hasattr(ctx, "relocated_ports"):
            ctx.relocated_ports = {}
        ctx.relocated_ports[aid] = new
        ctx.health_cache.pop(aid, None)
        getattr(ctx, "session_states", {}).pop(aid, None)
        return dict(acc, port=new)
    raise RuntimeError("Worker port contention: retry on the next scheduled wake.")


def start_worker(ctx, acc, manual=True):
    with ctx.proc_guard:
        latest = ctx.query_account(acc["id"])
        if not latest or latest["archived_at"]:
            raise RuntimeError("Account archived or removed; worker start cancelled.")
        if manual:
            # An explicit Start clears the operator stop and re-arms crash supervision.
            ctx.suppressed_workers.discard(acc["id"])
            ctx.worker_restart_state.pop(acc["id"], None)
        elif acc["id"] in ctx.suppressed_workers:
            # A stop landed while this automatic start was queued; never override it.
            return
        existing = ctx.processes.get(acc["id"])
        if existing and existing.poll() is None:
            return
        running = sum((1 for worker in ctx.processes.values() if worker.poll() is None))
        cap = ctx.setting("max_running_accounts")
        if not manual and running:
            # Browser children can take several seconds to allocate RAM. Reserve their
            # unobserved peak until the first samples are available.
            import time as clock
            born = getattr(ctx, "cold_started", {})
            held = 0
            for aid, proc in ctx.processes.items():
                if proc.poll() is not None or clock.monotonic() - born.get(aid, -60) >= 20:
                    continue
                estimate = max(768, getattr(ctx, "worker_peaks", {}).get(aid, 0))
                held += max(0, estimate - getattr(ctx, "worker_samples", {}).get(aid, 0))
            if held and psutil.virtual_memory().available // 1048576 < held + 768 + int(ctx.setting("min_free_memory_mb") or 0):
                return
        if running >= cap:
            raise RuntimeError(
                f"Safety limit: at most {cap} browser workers may run. Stop another worker or increase MAX_RUNNING_ACCOUNTS after checking available RAM."
            )
        # RAM guard: with 10 accounts a single OOM kill takes down every worker and the
        # dashboard with it. Refuse the start instead of letting the kernel decide.
        guard_mb = int(ctx.setting("min_free_memory_mb") or 0)
        if guard_mb:
            available_mb = psutil.virtual_memory().available // (1024 * 1024)
            if available_mb < guard_mb:
                raise RuntimeError(
                    f"Not enough free RAM to start another browser: {available_mb} MB "
                    f"available, min_free_memory_mb={guard_mb}. Stop an idle account, lower "
                    "max_running_accounts, or lower idle_worker_shutdown_minutes."
                )
        if display_mode() == "missing":
            raise RuntimeError(
                "Linux browser display unavailable: install xvfb (apt install xvfb) so "
                "each worker gets its own virtual display, or run under a real DISPLAY."
            )
        acc = _launch_address(ctx, latest)
        worker = ctx.ensure_worker_copy(acc)
        env = worker_env(ctx, acc)
        cmd = worker_command()
        log_path = ctx.DATA / "accounts" / acc["id"] / "worker.log"
        h = open(log_path, "ab", buffering=0)
        try:
            if acc["port"] != latest["port"]:
                h.write(f"\n[manager] worker port recovered {latest['port']} -> {acc['port']}\n".encode())
            p = subprocess.Popen(
                cmd,
                cwd=str(worker),
                env=env,
                stdout=h,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=(
                    subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
                ),
                start_new_session=os.name != "nt",
            )
        except Exception:
            h.close()
            raise
        ctx.processes[acc["id"]] = p
        import time as clock
        ctx.cold_started = {key: value for key, value in getattr(ctx, "cold_started", {}).items()
                            if clock.monotonic() - value < 20}
        ctx.cold_started[acc["id"]] = clock.monotonic()
        ctx.log_handles[acc["id"]] = h
        ctx.worker_launch_settings[acc["id"]] = (
            ctx.setting("gateway_max_tabs"),
            ctx.setting("max_batch_images"),
        )
        ctx.idle_stopped.discard(acc["id"])
        ctx.wake_state.pop(acc["id"], None)
        touch_account(ctx, acc["id"])


def stop_worker(ctx, account_id):
    with ctx.proc_guard:
        # Remember the intentional stop so the crash supervisor does not immediately
        # bring this worker back.
        ctx.suppressed_workers.add(account_id)
        p = ctx.processes.pop(account_id, None)
        ctx.worker_restart_state.pop(account_id, None)
        ctx.worker_launch_settings.pop(account_id, None)
        h = ctx.log_handles.pop(account_id, None)
        if p and p.poll() is None:
            if os.name != "nt":
                import signal

                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            else:
                # Terminating Node alone orphans its Chrome children and leaves them
                # holding RAM/display. Kill the whole tree.
                try:
                    children = psutil.Process(p.pid).children(recursive=True)
                except psutil.Error:
                    children = []
                for child in children:
                    try:
                        child.terminate()
                    except psutil.Error:
                        pass
                try:
                    p.terminate()
                except OSError:
                    pass
            try:
                p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                if os.name != "nt":
                    import signal

                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    p.kill()
                p.wait(timeout=3)
            if os.name == "nt":
                psutil.wait_procs(children, timeout=3)
        if h:
            h.close()


def focus_worker_window(ctx, acc):
    """Bring the worker's Chrome window to the foreground (Windows only).

    A minimized/occluded window makes captureScreenshot slow and CDP screencast
    return black frames. Linux/Xvfb has no such state, so this is a no-op there.
    """
    if sys.platform != "win32":
        return False
    import ctypes
    import ctypes.wintypes as wt

    with ctx.proc_guard:
        process = ctx.processes.get(acc["id"])
    if not process or process.poll() is not None:
        return False
    try:
        pids = {process.pid}
        pids.update(child.pid for child in psutil.Process(process.pid).children(recursive=True))
    except psutil.Error:
        return False
    try:
        user32 = ctypes.windll.user32
    except AttributeError:
        return False
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _lparam):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    restored = False
    for hwnd in found:
        try:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            restored = True
        except Exception:
            continue
    return restored


def _identity_after_start(ctx, acc):
    """Give the worker a moment, then read who actually signed in."""
    try:
        for _ in range(120):
            if ctx.process_state(acc) != "running":
                return
            if ctx.upstream_probe(acc):
                break
            time.sleep(0.5)
        plan = ctx.plan_snapshot(acc)
        if plan:
            ctx.save_detected_plan(acc["id"], plan)
    except Exception:
        pass


def start_worker_async(ctx, acc, manual=False):

    def start():
        try:
            ctx.start_worker(acc, manual=manual)
            with ctx.proc_guard:
                proc = ctx.processes.get(acc["id"])
                if not proc or proc.poll() is not None:
                    return
            ctx.queue_wakeup.set()
            threading.Thread(
                target=_identity_after_start, args=(ctx, acc), daemon=True
            ).start()
        except Exception as e:
            (ctx.DATA / "accounts" / acc["id"]).mkdir(parents=True, exist_ok=True)
            with (ctx.DATA / "accounts" / acc["id"] / "worker.log").open(
                "a", encoding="utf8"
            ) as f:
                f.write(f"\n[manager] startup failed: {e}\n")

    threading.Thread(target=start, daemon=True, name="worker-start").start()

