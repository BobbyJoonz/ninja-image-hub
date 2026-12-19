import sys
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from sqlalchemy import select, update, func

from . import plan_policy, plans, admission
from . import recovery


class ProviderLimit(Exception):
    pass


# Backoff for restarting a crashed browser worker. The first retry is quick, the rest
# slow down so a broken install (no Chrome, bad gateway patch) cannot spin tightly. After
# MAX_RESTART_ATTEMPTS the supervisor stops and waits for an explicit operator Start.
RESTART_BACKOFF_SEC = (30, 120, 600, 1800)
MAX_RESTART_ATTEMPTS = 8

# A job can stay in "running" forever when its final DB status write fails (SQLite busy,
# disk full): execute_job ends and removes the id from ctx.active_jobs, but nothing reaps
# the row until a restart. Any running row with no live execution that is older than this
# threshold is moved to "unknown" (never requeued: the execution may have reached the
# provider). Tests monkeypatch this module attribute to avoid waiting.
STALE_RUNNING_SECONDS = 120
STALE_RUNNING_ERROR = (
    "Job execution ended without a terminal status (stale running); upstream outcome "
    "unknown. Check manually; never auto-retry."
)

# Gateway error kinds that prove nothing usable was delivered: validation/login/page-load/
# composer-upload failures happen before the prompt is sent, and policy/refusal or an
# explicit "generation failed" turn means the provider itself reported no image. These are
# terminal failures, not upstream-uncertain outcomes. Anything else (timeout, server_error,
from .execution import execute_job
from .accounts import IDENTITY_BLOCKED_STATES
from . import fleet
from .gateway_errors import (
    CERTAIN_GATEWAY_FAILURE_KINDS,
    gateway_failure_text,
    parse_gateway_failure,
)




def _candidate_jobs(ctx):
    """Select round-robin across accounts (not oldest 100 jobs from one account)."""
    with ctx.engine.connect() as conn:
        now = time.monotonic()
        deferred = [jid for jid, until in getattr(ctx, "pre_send_until", {}).copy().items() if until > now]
        arrival = func.coalesce(ctx.jobs.c.dispatch_at, ctx.jobs.c.created_at)
        ranked = (
            select(
                ctx.jobs.c.id,
                func.row_number()
                .over(
                    partition_by=ctx.jobs.c.account_id,
                    order_by=(arrival, ctx.jobs.c.created_at, ctx.jobs.c.id),
                )
                .label("queue_rank"),
            )
            .where(ctx.jobs.c.status == "queued", ctx.jobs.c.id.not_in(deferred) if deferred else True)
            .subquery()
        )
        rows = (
            conn.execute(
                select(ctx.jobs).join(ranked, ranked.c.id == ctx.jobs.c.id)
                .where(ranked.c.queue_rank <= ctx.setting("global_max_inflight"))
                .order_by(arrival, ctx.jobs.c.created_at, ctx.jobs.c.id)
            )
            .mappings()
            .all()
        )
        if not rows:
            return {}, {}
        # The deployment router may need the standby account even if its queue is empty.
        accs = {r["id"]: dict(r) for r in conn.execute(select(ctx.accounts)).mappings()}
    by_acc = defaultdict(deque)
    for row in rows:
        if row["account_id"] in accs and (not accs[row["account_id"]]["archived_at"]):
            by_acc[row["account_id"]].append(dict(row))
    return (by_acc, accs)


PLAN_REFRESH_SECONDS = 6 * 60 * 60


def _refresh_plans(ctx):
    """Refresh plan/expiry for online workers every few hours (outside the queue lock)."""
    now = time.time()
    if now - getattr(ctx, "plan_refresh_at", 0) < PLAN_REFRESH_SECONDS:
        return 0
    ctx.plan_refresh_at = now
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(ctx.accounts)).mappings()]
    targets = [
        acc
        for acc in rows
        if not acc["archived_at"] and ctx.process_state(acc) == "running"
    ]
    if not targets:
        return 0

    def probe(acc):
        try:
            return acc["id"], ctx.plan_snapshot(acc)
        except Exception:
            return acc["id"], None

    refreshed = 0
    try:
        for aid, plan in ctx.health_pool.map(probe, targets, timeout=25):
            if plan:
                ctx.save_detected_plan(aid, plan)
                refreshed += 1
    except Exception:
        pass
    return refreshed


SESSION_PROBE_WAIT_SEC = 0.3


def _apply_session_states(ctx, sessions):
    """Record observed session states; schedule identity re-verification when connected.

    A transition from a non-connected state to "connected" is a mid-run auto-login. The
    first observation of "connected" is treated the same way: a tick can miss the brief
    unverified window, and re-reading identity once after a worker comes online is cheap
    insurance against a wrong-account sign-in.
    """
    if not sessions:
        return []
    states = getattr(ctx, "session_states", None)
    if states is None:
        states = {}
        ctx.session_states = states
    previous = {aid: states.get(aid) for aid in sessions}
    states.update(sessions)
    refreshed = []
    for aid, state in sessions.items():
        if state == "connected" and previous.get(aid) != "connected":
            refreshed.append(aid)
            _schedule_identity_refresh(ctx, aid)
    return refreshed


def _track_session_states(ctx, targets):
    """Read worker session states for auto-login detection without stalling the tick.

    The /metrics probe is local and normally instant, so a fast result updates the state
    cache and schedules any identity refresh before this function returns. An unresponsive
    gateway must never delay dispatch, so after a short wait the probe continues on its
    daemon thread and records the transition there.

    Workers that are no longer running must not keep a cached "connected" state: an
    idle-reaped or operator-stopped account woken later (queued job, stale-plan audit,
    manual Start) would otherwise go connected -> connected with no transition and never
    schedule the signed-in plan/identity refresh (2026-12-18 live: stale idle account
    stayed plan_stale after being woken). Drop non-running ids before the early return.
    """
    states = getattr(ctx, "session_states", None)
    target_ids = {target.get("id") for target in (targets or [])}
    if isinstance(states, dict):
        for aid in list(states):
            if aid not in target_ids:
                states.pop(aid, None)
    if not targets or getattr(ctx, "session_probe_active", False):
        return
    ctx.session_probe_active = True
    accounts = [dict(acc) for acc in targets]
    done = threading.Event()

    def probe(acc):
        try:
            info = ctx.session_snapshot(acc)
        except Exception:
            info = None
        state = info.get("state") if isinstance(info, dict) else None
        return acc["id"], state or "unknown"

    def run():
        try:
            sessions = {}
            try:
                for aid, state in ctx.health_pool.map(probe, accounts, timeout=6):
                    sessions[aid] = state
            except Exception:
                pass
            _apply_session_states(ctx, sessions)
        finally:
            ctx.session_probe_active = False
            done.set()

    try:
        threading.Thread(target=run, daemon=True, name="session-probe").start()
    except RuntimeError:
        ctx.session_probe_active = False
        return
    done.wait(SESSION_PROBE_WAIT_SEC)


def _refresh_health(ctx):
    """Probe every live worker OUTSIDE the queue lock, in parallel.

    Sequential 0.6 s probes added up to multi-second stalls with many accounts; a small
    pool keeps the snapshot fresh for a 10-account box. Session state is followed off the
    critical path so a mid-run auto-login (session flipping to "connected") can trigger a
    background identity re-verification without blocking this tick.
    """
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(ctx.accounts)).mappings()]
    snapshot = {}
    targets = []
    for acc in rows:
        if acc["archived_at"]:
            continue
        if ctx.process_state(acc) != "running":
            snapshot[acc["id"]] = False
            continue
        snapshot[acc["id"]] = False
        targets.append(acc)

    def probe(acc):
        try:
            return acc["id"], bool(ctx.upstream_probe(acc))
        except Exception:
            return acc["id"], False

    if targets:
        try:
            for aid, healthy in ctx.health_pool.map(probe, targets, timeout=6):
                snapshot[aid] = healthy
        except Exception:
            # Timeout: keep the fail-closed snapshot (False) for anything unanswered.
            pass
    with ctx.queue_guard:
        ctx.health_cache = snapshot
    _track_session_states(ctx, [acc for acc in targets if snapshot.get(acc["id"])])


def _refresh_identity_now(ctx, account_id):
    """Read and record plan/identity for a running worker; never raises for the caller."""
    try:
        account = ctx.query_account(account_id)
        if not account or account.get("archived_at"):
            return False
        if ctx.process_state(account) != "running":
            return False
        plan = ctx.plan_snapshot(account)
        if not plan:
            return False
        ctx.save_detected_plan(account_id, plan)
        return True
    except Exception:
        return False


def _schedule_identity_refresh(ctx, account_id):
    """Re-verify identity after a mid-run auto-login without blocking the scheduler tick.

    The gateway signs in with the stored auto-login credentials when the session expires;
    the scheduler only sees the session flip to "connected". Reading plan/identity touches
    the settings page upstream, so it runs on a daemon thread and re-checks that the worker
    is still running before making any request.
    """

    def run():
        _refresh_identity_now(ctx, account_id)

    try:
        threading.Thread(
            target=run, daemon=True, name="identity-refresh"
        ).start()
    except RuntimeError:
        pass


def _supervise_workers(ctx):
    """Restart autostart workers that died, with backoff. Operator stops are respected."""
    if ctx.queue_stop.is_set() or not ctx.runtime_installed():
        return 0
    with ctx.proc_guard:
        dead = {aid for aid, proc in ctx.processes.items() if proc.poll() is not None}
    for aid in dead:
        with ctx.proc_guard:
            ctx.processes.pop(aid, None)
            handle = ctx.log_handles.pop(aid, None)
        if handle:
            try:
                handle.close()
            except OSError:
                pass
    with ctx.engine.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                select(ctx.accounts).where(ctx.accounts.c.autostart == 1)
            ).mappings()
        ]
    now = time.monotonic()
    restarted = 0
    with ctx.proc_guard:
        running = {aid for aid, proc in ctx.processes.items() if proc.poll() is None}
    starts = admission.room(ctx, running)
    for acc in rows:
        aid = acc["id"]
        if acc["archived_at"] or aid in ctx.suppressed_workers:
            continue
        if aid in ctx.idle_stopped:
            # The idle reaper stopped this worker to save RAM; it is woken on demand by a
            # queued job or the login page. Reviving it here would defeat on-demand
            # workers and churn a browser every idle window.
            continue
        process = ctx.processes.get(aid)
        if process is not None and process.poll() is None:
            ctx.worker_restart_state.pop(aid, None)
            continue
        state = ctx.worker_restart_state.get(aid)
        if state and now < state["next"]:
            continue
        attempts = state["attempts"] if state else 0
        if attempts >= MAX_RESTART_ATTEMPTS:
            # Stop the automatic retries. The account stays stopped and visible; a manual
            # Start clears this state and re-arms supervision.
            if not state.get("exhausted"):
                state["exhausted"] = True
                print(
                    f"[scheduler] worker {aid} failed to start {attempts} times; "
                    "automatic restart stopped, Start it manually after fixing the install.",
                    file=sys.stderr,
                )
            continue
        if restarted >= starts or admission.cooldown(acc.get("cooldown_until")):
            continue
        delay = RESTART_BACKOFF_SEC[min(attempts, len(RESTART_BACKOFF_SEC) - 1)]
        ctx.worker_restart_state[aid] = {"attempts": attempts + 1, "next": now + delay}
        ctx.start_worker_async(acc)
        restarted += 1
    ctx.supervisor_starts = restarted
    return restarted


def _wake_for_queue(ctx):
    """Start the browser for accounts that have queued work but no live worker.

    This is what makes on-demand workers possible: an idle-reaped account costs nothing
    until a job arrives, and then it is brought back automatically. An account the operator
    stopped explicitly is NOT woken (the job waits, visible in the queue).
    """
    with ctx.engine.connect() as conn:
        now = time.monotonic()
        deferred = [jid for jid, until in getattr(ctx, "pre_send_until", {}).copy().items() if until > now]
        pending = dict(
            conn.execute(
                select(ctx.jobs.c.account_id, func.min(func.coalesce(ctx.jobs.c.dispatch_at, ctx.jobs.c.created_at)))
                .where(ctx.jobs.c.status == "queued", ctx.jobs.c.id.not_in(deferred) if deferred else True)
                .group_by(ctx.jobs.c.account_id)
            ).all()
        )
        if not pending:
            ctx.browser_waiting = []
            ctx.browser_starts = 0
            return 0
        accounts = {
            r["id"]: dict(r) for r in conn.execute(select(ctx.accounts)).mappings()
        }
    with ctx.proc_guard:
        alive = {aid for aid, proc in ctx.processes.items() if proc.poll() is None}
    woke = 0
    slots = admission.room(ctx, alive) - getattr(ctx, "supervisor_starts", 0)
    ids = sorted(pending)
    last = getattr(ctx, "last_woken", None)
    if last in ids:
        at = ids.index(last) + 1
        ids = ids[at:] + ids[:at]
    # Preserve round robin within each virtual minute.
    ids.sort(key=lambda aid: pending[aid][:16])
    waiting = []
    for aid in ids:
        if aid in alive:
            continue
        acc = accounts.get(aid)
        if not acc or acc["archived_at"] or not acc.get("dispatch_enabled", 1):
            continue
        if admission.cooldown(acc.get("cooldown_until")):
            continue
        if admission.plan_gate(ctx, acc) not in (None, "plan_stale"):
            continue
        if acc.get("identity_state") in IDENTITY_BLOCKED_STATES:
            # A mismatch/workspace change blocks dispatch like dispatch_enabled=0:
            # do not spend a browser start on work that cannot be sent yet.
            continue
        if aid in ctx.suppressed_workers and aid not in ctx.idle_stopped:
            continue
        if woke >= slots:
            waiting.append(aid)
        elif ctx.wake_worker_async(acc):
            ctx.last_woken = aid
            woke += 1
    ctx.browser_waiting = waiting
    ctx.browser_starts = woke
    return woke


# A stopped worker whose plan snapshot aged past PLAN_MAX_AGE_SECONDS is woken to run the
# signed-in plan probe (so a stale paid account can refresh and a downgraded Free account
# can be recognized). One audit attempt per account per this window; a failed probe keeps
# the snapshot stale and blocks dispatch until the next attempt (or a queued job wake).
PLAN_AUDIT_RETRY_SECONDS = 6 * 3600


def _audit_stale_plans(ctx):
    """Wake stopped workers whose plan snapshot is stale so they re-verify.

    Only stale snapshots (a previous signed-in reading older than the TTL) are audited:
    never-verified accounts keep their existing manual Start/login flow, and confirmed-Free
    or fresh-unknown accounts are not woken. Operator-stopped workers are respected; an
    already-running worker refreshes its own plan (`_refresh_plans`). Dispatch stays gated
    by `plans.account_plan_status` until a fresh reading is saved.
    """
    now = time.monotonic()
    attempts = getattr(ctx, "plan_audit_attempts", None)
    if attempts is None:
        attempts = {}
        ctx.plan_audit_attempts = attempts
    with ctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(ctx.accounts)).mappings()]
    with ctx.proc_guard:
        alive = {aid for aid, proc in ctx.processes.items() if proc.poll() is None}
    woke = 0
    slots = (admission.room(ctx, alive) - getattr(ctx, "browser_starts", 0)
             - getattr(ctx, "supervisor_starts", 0))
    for acc in rows:
        if woke >= slots:
            break
        aid = acc["id"]
        if admission.cooldown(acc.get("cooldown_until")) or not acc.get("dispatch_enabled", 1):
            continue
        if acc["archived_at"] or not plans.account_plan_stale(acc):
            continue
        if aid in alive or aid in ctx.suppressed_workers:
            continue
        last = attempts.get(aid)
        if last is not None and now - last < PLAN_AUDIT_RETRY_SECONDS:
            continue
        attempts[aid] = now
        if ctx.wake_worker_async(acc):
            woke += 1
    return woke


def _reap_idle_workers(ctx):
    """Stop browsers that have no work, so idle accounts do not hold RAM forever."""
    minutes = int(ctx.setting("idle_worker_shutdown_minutes"))
    if minutes <= 0:
        return 0
    timeout = minutes * 60
    now = time.monotonic()
    with ctx.engine.connect() as conn:
        queued = dict(
            conn.execute(
                select(ctx.jobs.c.account_id, func.count())
                .where(ctx.jobs.c.status == "queued")
                .group_by(ctx.jobs.c.account_id)
            ).all()
        )
    with ctx.proc_guard:
        running = [aid for aid, proc in ctx.processes.items() if proc.poll() is None]
    reaped = 0
    for aid in running:
        if ctx.active_per_account.get(aid, 0) > 0:
            continue
        if queued.get(aid):
            continue
        last = ctx.account_activity.get(aid, now)
        # A drained browser yields earlier when another account needs its slot.
        grace = fleet.idle_seconds(ctx, aid, timeout)
        if now - last < grace:
            continue
        with ctx.queue_guard:
            if aid == getattr(ctx, "recovering_aid", None) or ctx.account_activity.get(aid, now) != last:
                continue
            ctx.suppressed_workers.add(aid)
        ctx.stop_worker(aid)
        # A reaped worker is not an operator stop: convert the suppression into an idle
        # marker so the next queued job or login page can wake it again.
        ctx.suppressed_workers.discard(aid)
        ctx.idle_stopped.add(aid)
        reaped += 1
        print(
            f"[scheduler] reaped idle worker {aid} after {minutes} min without work",
            file=sys.stderr,
        )
    return reaped


def _parse_utc_timestamp(value):
    """Parse an ISO-8601 timestamp to an aware UTC datetime, or None when unparseable."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError, AttributeError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _reap_stale_running(ctx):
    """Move abandoned "running" rows to "unknown" after the stale threshold.

    A job stays "running" forever when its final status write fails (SQLite busy/disk
    full): the executor ends and drops the id from ctx.active_jobs, but no other code
    revisits the database row until the next startup. This tick selects running rows,
    ignores any job still tracked in ctx.active_jobs (regardless of age), and flips old
    rows to "unknown" with a conditional UPDATE so a concurrent status change wins.

    It never requeues: an execution that ended without a terminal write may already have
    reached the provider, so an automatic retry could duplicate a generation. The error
    text tells the operator to check manually. Returns the number of rows changed.
    """
    try:
        with ctx.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(
                        ctx.jobs.c.id,
                        ctx.jobs.c.started_at,
                        ctx.jobs.c.created_at,
                    ).where(ctx.jobs.c.status == "running")
                )
                .mappings()
                .all()
            )
        now = datetime.now(timezone.utc)
        with ctx.queue_guard:
            active_jobs = set(ctx.active_jobs)
        stale_ids = []
        for row in rows:
            jid = row["id"]
            if jid in active_jobs:
                continue
            started = _parse_utc_timestamp(row["started_at"])
            if started is None and not str(row["started_at"] or "").strip():
                started = _parse_utc_timestamp(row["created_at"])
            if started is None:
                # Unparseable timestamps are left untouched; never guess an age.
                continue
            if (now - started).total_seconds() < STALE_RUNNING_SECONDS:
                continue
            stale_ids.append(jid)
        updated = 0
        if stale_ids:
            # One transaction: either every stale row is reaped or none is, so the audit
            # count can never disagree with what actually committed. The conditional
            # status predicate lets any concurrent terminal write win.
            with ctx.engine.begin() as conn:
                for jid in stale_ids:
                    updated += (
                        conn.execute(
                            update(ctx.jobs)
                            .where(
                                ctx.jobs.c.id == jid,
                                ctx.jobs.c.status == "running",
                            )
                            .values(
                                status="unknown",
                                error=STALE_RUNNING_ERROR,
                                finished_at=ctx.now(),
                            )
                        ).rowcount
                        or 0
                    )
        if updated:
            try:
                ctx.record_audit("jobs.stale_reaped", {"count": updated})
            except Exception as exc:  # noqa: BLE001 - rows are already reaped
                print(
                    "[scheduler] stale reaper audit error:", str(exc)[:300], file=sys.stderr
                )
            finally:
                ctx.queue_wakeup.set()
        return updated
    except Exception as exc:  # noqa: BLE001 - the scheduler tick must survive a bad reap
        print("[scheduler] stale running reaper error:", str(exc)[:300], file=sys.stderr)
        return 0


def _dispatch_available(ctx):
    with ctx.queue_guard:
        state = admission.budget(ctx)
        if state["gallery_full"]:
            return 0
        free = state["slots"] - len(ctx.active_jobs)
        if ctx.setting("dispatch_paused"):
            return 0
        if getattr(ctx, "disk_low", False):
            # Fail safe instead of queueing work that cannot be stored: running jobs finish,
            # queued jobs stay queued, and /api/health reports disk_low.
            return 0
        if free <= 0:
            return 0
        by_acc, accs = ctx._candidate_jobs()
        ids = list(by_acc)
        if not ids:
            return 0
        if ctx.last_served_account in ids:
            at = ids.index(ctx.last_served_account)
            ids = ids[at + 1 :] + ids[: at + 1]
        ids.sort(key=lambda aid: (by_acc[aid][0].get("dispatch_at") or by_acc[aid][0].get("created_at") or "")[:16])
        submitted = 0
        eligible = {}
        for aid in ids:
            acc = accs[aid]
            if getattr(ctx, "recovering_aid", None) == aid:
                continue
            parallel = min(
                max(1, int(acc.get("parallel_limit") or 1)),
                ctx.setting("gateway_max_tabs"),
            )
            remaining = parallel - ctx.active_per_account[aid]
            if remaining <= 0:
                continue
            if admission.cooldown(acc.get("cooldown_until")) or admission.plan_gate(ctx, acc):
                continue
            if plans.account_plan_status(acc) == "free":
                remaining = min(remaining, 1 - ctx.active_per_account[aid])
            if remaining <= 0:
                continue
            if not acc.get("dispatch_enabled", 1):
                continue
            if acc.get("identity_state") in IDENTITY_BLOCKED_STATES:
                # Identity mismatch/workspace change is a hard dispatch gate (same effect as
                # dispatch_enabled=0): queued jobs wait until the account is re-verified or
                # confirmed. "unknown" is deliberately NOT gated - there is no mismatch proof.
                continue
            if not ctx.health_cache.get(aid):
                continue
            eligible[aid] = remaining
        while free > 0 and eligible:
            progressed = False
            for aid in list(ids):
                if aid not in eligible or free <= 0:
                    continue
                if not by_acc[aid] or eligible[aid] <= 0:
                    eligible.pop(aid, None)
                    continue
                row = by_acc[aid].popleft()
                jid = row["id"]
                if getattr(ctx, "pre_send_until", {}).get(jid, 0) > time.monotonic():
                    continue
                getattr(ctx, "pre_send_until", {}).pop(jid, None)
                acc = accs[aid]
                with ctx.engine.begin() as conn:
                    current = conn.execute(select(ctx.accounts).where(ctx.accounts.c.id == aid)).mappings().first()
                    if not current:
                        continue
                    acc = dict(current)
                    if (acc.get("archived_at") or not acc.get("dispatch_enabled", 1)
                            or acc.get("identity_state") in IDENTITY_BLOCKED_STATES
                            or admission.cooldown(acc.get("cooldown_until"))
                            or admission.plan_gate(ctx, acc, row, conn)):
                        continue
                    changed = conn.execute(
                        update(ctx.jobs)
                        .where(ctx.jobs.c.id == jid, ctx.jobs.c.status == "queued")
                        .values(status="running", started_at=ctx.now())
                    ).rowcount
                    if changed and (row.get("n") == 1 or row.get("independent_images")):
                        recovery.bind(ctx, conn, jid, acc)
                    if changed and plans.account_plan_status(acc) == "free":
                        conn.execute(ctx.free_usage.insert().values(
                            account_id=aid, job_id=jid, day=ctx.now()[:10]))
                if not changed:
                    continue
                ctx.active_jobs.add(jid)
                ctx.active_per_account[aid] += 1
                submitted += 1
                free -= 1
                eligible[aid] -= 1
                ctx.last_served_account = aid
                ctx.touch_account(aid)
                progressed = True
                try:
                    ctx.pool.submit(
                        ctx.execute_job,
                        jid,
                        acc,
                        row["prompt"],
                        row["aspect_ratio"],
                        row["quality_preference"],
                        row.get("n") or 1,
                    )
                except RuntimeError:
                    ctx.active_jobs.discard(jid)
                    ctx.active_per_account[aid] -= 1
                    with ctx.engine.begin() as conn:
                        conn.execute(
                            update(ctx.jobs)
                            .where(ctx.jobs.c.id == jid)
                            .values(status="queued", started_at=None)
                        )
                        conn.execute(ctx.free_usage.delete().where(ctx.free_usage.c.job_id == jid))
                    raise
            if not progressed:
                break
        return submitted


def _enforce_plan_policy(ctx):
    """Run one account plan-policy sweep: retain all accounts and tell
    the owner when no usable paid account remains. Wrapped so a policy failure never
    breaks the dispatch/health/maintenance tick.
    """
    try:
        return plan_policy.enforce_plan_policy(ctx)
    except Exception as exc:  # noqa: BLE001 - policy must never wedge the scheduler
        print("[plan_policy] sweep failed (ignored):", str(exc)[:300], file=sys.stderr)
        return 0


def scheduler_loop(ctx):
    while not ctx.queue_stop.is_set():
        try:
            admission.budget(ctx, refresh=True)
            if hasattr(ctx, "worker_rss_mb"):
                fleet.sample(ctx)
            if getattr(ctx, "pre_send_until", None):
                with ctx.queue_guard:
                    ctx.pre_send_until = {k: t for k, t in ctx.pre_send_until.items()
                                          if t > time.monotonic()}
            ctx._supervise_workers()
            ctx._wake_for_queue()
            ctx._reap_idle_workers()
            # A stopped account whose plan snapshot exceeded the 24h TTL is woken for a
            # signed-in re-verification (at most once per retry window; operator stops are
            # respected). Dispatch stays blocked until the fresh reading arrives.
            getattr(ctx, "_audit_stale_plans", lambda: 0)()
            # Reap abandoned "running" rows only after idle workers are settled and
            # before health/maintenance/dispatch, so a stuck job cannot hold a worker
            # open or hide the queue state from the next snapshot.
            _reap_stale_running(ctx)
            ctx._refresh_health()
            getattr(ctx, "_refresh_plans", lambda: 0)()
            _enforce_plan_policy(ctx)
            ctx._run_maintenance()
            if hasattr(ctx, "receipt_tasks"):
                recovery.tick(ctx)
            ctx._dispatch_available()
        except Exception as exc:
            print("[scheduler] dispatch error:", str(exc)[:300], file=sys.stderr)
        ctx.queue_wakeup.wait(0.65 if getattr(ctx, "browser_starts", 0) else 2.0)
        ctx.queue_wakeup.clear()


def start_scheduler(ctx):
    ctx.queue_stop.clear()
    if not ctx.dispatcher_thread or not ctx.dispatcher_thread.is_alive():
        ctx.dispatcher_thread = threading.Thread(
            target=ctx.scheduler_loop, daemon=True, name="fair-image-dispatcher"
        )
        ctx.dispatcher_thread.start()


def stop_scheduler(ctx):
    ctx.queue_stop.set()
    ctx.queue_wakeup.set()
    if ctx.dispatcher_thread and ctx.dispatcher_thread.is_alive():
        ctx.dispatcher_thread.join(timeout=3)


def startup_workers(ctx):
    if not ctx.runtime_installed():
        ctx.start_scheduler()
        return
    with ctx.engine.connect() as c:
        rows = [
            dict(r)
            for r in c.execute(
                select(ctx.accounts).where(ctx.accounts.c.autostart == 1)
            ).mappings()
        ]
    # Never race the supervisor by starting the same worker on a second thread.
    live = [a for a in rows if not a["archived_at"]]
    if len(live) > ctx.setting("max_running_accounts"):
        ctx.idle_stopped.update(a["id"] for a in live)
    ctx.start_scheduler()


def shutdown_workers(ctx):
    ctx.stop_scheduler()
    ctx.pool.shutdown(wait=True, cancel_futures=False)
    ctx.status_pool.shutdown(wait=True, cancel_futures=False)
    ctx.health_pool.shutdown(wait=True, cancel_futures=False)
    with ctx.proc_guard:
        ids = list(ctx.processes)
    for aid in ids:
        ctx.stop_worker(aid)
