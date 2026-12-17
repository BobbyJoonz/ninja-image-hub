"""Idle-reaped autostart workers must stay stopped until an on-demand wake."""

import threading

from helpers import auth


def test_supervisor_does_not_revive_idle_reaped_autostart_worker(loaded, monkeypatch):
    client, ctx = loaded
    ctx.stop_scheduler()
    ctx.queue_stop = threading.Event()  # unset: manual calls must proceed
    h = auth(client)
    started = []
    # Install the recorder before the account is created so autostart cannot spawn a real
    # browser during the test (add_account starts autostart accounts asynchronously).
    monkeypatch.setattr(
        ctx, "start_worker_async", lambda account, **kw: started.append(account["id"])
    )
    monkeypatch.setattr(ctx, "runtime_installed", lambda: True)
    acc = client.post(
        "/api/accounts",
        json={"name": "Idle autostart", "autostart": True},
        headers=h,
    ).json()
    aid = acc["id"]
    started.clear()
    ctx.processes.pop(aid, None)
    ctx.worker_restart_state.clear()

    # The idle reaper stopped this autostart worker to save RAM: the crash supervisor must
    # NOT revive it (it would churn a browser every idle window and re-run plan probes).
    ctx.idle_stopped.add(aid)
    assert ctx._supervise_workers() == 0
    assert started == []

    # A queued job/login wake clears the idle marker; from then on a crash is restarted.
    ctx.idle_stopped.discard(aid)
    ctx.worker_restart_state.clear()
    assert ctx._supervise_workers() == 1
    assert started == [aid]

    # Operator stop still wins.
    ctx.worker_restart_state.clear()
    ctx.idle_stopped.discard(aid)
    ctx.suppressed_workers.add(aid)
    assert ctx._supervise_workers() == 0
    assert started == [aid]
    ctx.suppressed_workers.discard(aid)
