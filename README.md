<div align="center">

<img src="docs/images/example-output.png" alt="Example image produced by the pipeline" width="150" />

# Ninja Image Hub

**A self-hosted control plane that turns ChatGPT's web UI into a multi-account image factory — durable queue, fair dispatch, isolated browser workers, private originals.**

[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Node.js](https://img.shields.io/badge/node-22%2B-339933?logo=nodedotjs&logoColor=white)](https://nodejs.org/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/wal.html)
[![Tests](https://img.shields.io/badge/tests-482%20passed%20%C2%B7%202%20skipped-2ea043)](#verification)
[![Accounts](https://img.shields.io/badge/accounts-1%20to%2016-8957e5)](#multi-account-model)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-linux%20%7C%20windows-6e7681)](#quick-start)
[![CI](https://github.com/BobbyJoonz/ninja-image-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/BobbyJoonz/ninja-image-hub/actions/workflows/ci.yml)

[Quick start](#quick-start) · [Multi-account](#multi-account-model) · [Every option](#complete-option-reference) · [Capacity](#capacity-and-sizing) · [API](#http-api-reference) · [Docs](#documentation)

</div>

---

## Table of contents

1. [What it is](#what-it-is)
2. [Screens](#screens)
3. [Architecture](#architecture)
4. [Multi-account model](#multi-account-model) ← the core of this project
5. [Capacity and sizing](#capacity-and-sizing)
6. [Queue semantics](#queue-semantics)
7. [On-demand workers](#on-demand-workers)
8. [Quick start](#quick-start)
9. [Complete option reference](#complete-option-reference)
10. [HTTP API reference](#http-api-reference)
11. [Scripts, files and storage](#scripts-files-and-storage)
12. [Operations](#operations)
13. [Verification](#verification)
14. [Documentation](#documentation)
15. [Honest limitations](#honest-limitations)
16. [License](#license)

---

## What it is

One FastAPI process owns a **durable job queue**; each ChatGPT account is a **separate, isolated browser worker** (Node gateway + real headed Chrome, plus its own virtual display on Linux). The dispatcher hands work to accounts under global and per-account caps, with round-robin fairness and per-account cooldowns. Generated images are stored as **original bytes** and served privately: previews, Range downloads, per-job ZIP, and a Bearer agent API for automation.

> **Images only.** There is no video pipeline. The queue/worker layer is provider-agnostic, but the only adapter that ships speaks the OpenAI-compatible image API of the bundled gateway.

**Offline-first interface.** Every icon is a bundled **Lucide** SVG (ISC) served from `/static/icons/sprite.svg` — no CDN, no Unicode fallbacks, one optical size and inherited colour. Jobs are searchable and filterable (status chips), the mobile layout turns tables into cards, account actions collapse into a keyboard-friendly overflow menu, first paint uses skeletons instead of empty boxes, and notifications stack with icons and dismiss buttons. Accessibility: skip link, `aria-current` navigation, labelled icon-only buttons, AA contrast and `prefers-reduced-motion` support. Regenerate icons with `python scripts/build_icons.py`.

**Operational safety.** A background housekeeping tick only ever removes derived data
(WebP previews, leftover export ZIPs, interrupted `.incoming-*` spools, rotated worker
logs); originals, sessions and the database are never deleted. Below `min_free_disk_mb`
the dispatcher stops taking new work instead of failing on a full disk. Unknown upstream
outcomes can be reconciled once (`POST /api/jobs/{id}/resolve`) — recording what the
operator verified without ever retrying. `scripts/backup.py` takes a WAL-safe snapshot
(originals + sessions + `.env`) and re-hashes it; `scripts/watch.py` alerts on unresolved
jobs, low disk and stalls; `scripts/capacity_report.py` measures real throughput, queue
wait and generation time instead of estimating it.
**Verified reasoning effort.** Image generation always asks ChatGPT for the configured
thinking tier (High by default) instead of inheriting whatever the chat window showed
last. The gateway returns what the UI actually selected, and each job stores
`thinking_requested`, `thinking_applied`, `thinking_verified`, `thinking_fallback` and
`thinking_mixed`; the Jobs view shows `High ✓`, `High → Medium`, `High · mixed` or
`High ?`. A downgrade is surfaced and counted in `/api/health`
(`effort_below_requested_24h`) so the watchdog can alert — it is never retried, never
silently hidden and never turns a saved image into a failure.

**Reference images.** A prompt can carry up to **10 reference images** (PNG/JPEG/WebP)
straight from Image Studio — drag-and-drop or pick — and the panel forwards them to the
gateway as multipart `reference_images` next to the prompt, aspect ratio, batch size and
effort tier. Limits are the conservative intersection of OpenAI's image-input rules
(10 images, PNG/JPEG/WEBP, ≤ 16 MP per image), the ChatGPT composer (~20 MiB per file) and
the pinned gateway's 50 MiB buffered envelope: **10 files, 20 MiB each, 50 MiB total**,
validated by magic bytes server-side and configurable in Operations. Uploads are private
(`data/uploads/<uuid>/`, mode 0600), never re-encoded, referenced by one job, and deleted
when that job settles — except `unknown`, which is kept for reconciliation and swept after
`upload_retention_hours`.

**Reference performance.** Attaching references forces ChatGPT's composer into the
per-key typing path (attachments are wiped by `fill()`), which measured ~30 ms per character
on this host: a 3,126-character prompt took **95.5 s** just to type. The bundled worker patch
switches that path to one CDP `insertText` call (fail-open: the upstream verification still
falls back to typing), so the same prompt now types in **0.76 s** and the whole gateway
request dropped from **144.9 s to 74.0 s**. Studio chips render 96 px thumbnails instead of
decoding ten full-resolution images in the browser. The old fixed 15 s render sleep is now a
configurable hard cap (`render_wait_sec`, default 8 s; a real job at 5 s completed in 54 s).
An opt-in Studio toggle downscales large references to <=2048 px WebP before upload
(measured 4.1 MiB PNG -> 1.0 MiB WebP; two references 8.2 -> 2.1 MiB); it is off by default,
so the selected bytes are uploaded unchanged unless enabled. Uploads stream to disk: 40 MiB
of references are stored in ~0.56 s with the panel's RSS unchanged (+0.1 MiB).

**Honest failure classification.** The scheduler now reads the gateway's structured
error body (`error_kind`, `should_retry`, `login_blocker`, message) instead of turning every
HTTP 5xx into `unknown`. Page-load/login/composer-upload/validation failures and explicit
provider refusals or "generation failed" turns become `failed` with the real kind and message
("nothing was delivered; safe to re-submit"), while only genuinely ambiguous outcomes
(`timeout`, `server_error`, empty kind) stay `unknown`. `scripts/resolve_unknown.py` lists
those unresolved jobs and applies an operator verdict (dry-run by default, `--yes` to write),
and a resolution now releases the job's reference workspace. `doctor.py` also checks that
each worker workspace still carries the prompt-insert patch and that running workers received
`RENDER_WAIT_SEC`, so a gateway upgrade cannot silently disable the optimisations.

### Why this exists

A script that fires ten prompts in parallel "works" until the first `429`, the first timeout, or the first crash — then nobody knows which image belongs to which request, or whether one was charged twice. This project makes the hard parts explicit: idempotent jobs, bounded fairness across accounts, unknown-outcome handling that never silently re-generates, and per-account failure isolation.

---

## Screens

<table>
<tr>
<td width="50%">
<a href="docs/images/overview.png"><img src="docs/images/overview.png" alt="Overview dashboard with two accounts" /></a>
<br/><sub><b>Overview</b> — queue state, per-account health, plan and RAM, delivery target</sub>
</td>
<td width="50%">
<a href="docs/images/accounts.png"><img src="docs/images/accounts.png" alt="Accounts view" /></a>
<br/><sub><b>Accounts</b> — every browser session is an independent account</sub>
</td>
</tr>
<tr>
<td width="50%">
<a href="docs/images/studio.png"><img src="docs/images/studio.png" alt="Image Studio" /></a>
<br/><sub><b>Image Studio</b> — prompt, aspect ratio, batch size, quality guidance</sub>
</td>
<td width="50%">
<a href="docs/images/gallery.png"><img src="docs/images/gallery.png" alt="Gallery" /></a>
<br/><sub><b>Gallery</b> — originals preserved, private previews, per-job ZIP</sub>
</td>
</tr>
<tr>
<td colspan="2">
<a href="docs/images/operations.png"><img src="docs/images/operations.png" alt="Operations and runtime configuration" /></a>
<br/><sub><b>Operations</b> — every runtime limit is a live, validated setting with an audit trail</sub>
</td>
</tr>
<tr>
<td width="50%">
<a href="docs/images/accounts-add.png"><img src="docs/images/accounts-add.png" alt="Add account dialog with existing accounts" /></a>
<br/><sub><b>Add account</b> — existing accounts with runtime/session/plan/project, detected automatically</sub>
</td>
<td width="50%">
<a href="docs/images/login-interaction.png"><img src="docs/images/login-interaction.png" alt="Remote login interaction" /></a>
<br/><sub><b>Remote login</b> — click the streamed browser, type directly, the green ring shows each click</sub>
</td>
</tr>
<tr>
<td width="50%">
<a href="docs/images/account-details.png"><img src="docs/images/account-details.png" alt="Account details dialog" /></a>
<br/><sub><b>Account details</b> — plan, renewal, session, project and runtime in one categorized panel</sub>
</td>
<td width="50%">
</td>
</tr>
<tr>
<td width="50%">
<a href="docs/images/live-view.png"><img src="docs/images/live-view.png" alt="Live view with real cursor" /></a>
<br/><sub><b>Live view</b> — real-time stream, real cursor, trusted click/drag/typing</sub>
</td>
<td width="50%"></td>
</tr>
</table>

<p align="center"><img src="docs/images/overview-mobile.png" alt="Mobile layout" width="300" /><br/>
<sub>The same dashboard at a 390 px viewport.</sub></p>

---

## Architecture

```mermaid
flowchart LR
    UI["Dashboard<br/>vanilla ES modules"] -->|session + CSRF| API["FastAPI control plane<br/>single Uvicorn process"]
    AGENT["Agent / script"] -->|Bearer| API
    API --> Q[("Durable queue<br/>SQLite WAL<br/>idempotency keys")]
    Q --> D{"Fair dispatcher<br/>global + per-account caps<br/>round-robin · cooldown"}
    D --> W1["Worker A<br/>Node gateway :41000"]
    D --> W2["Worker B<br/>Node gateway :41001"]
    D --> WN["Worker N<br/>Node gateway :4100N"]
    W1 --> C1["Chrome A<br/>own profile"]
    W2 --> C2["Chrome B<br/>own profile"]
    WN --> CN["Chrome N<br/>own profile"]
    C1 & C2 & CN -->|headed browser| GPT["chatgpt.com"]
    API --> S[("data/<br/>originals · previews · ZIP<br/>accounts · hub.db")]
```

| Layer | Responsibility |
|---|---|
| `app.py` | 5-line ASGI entrypoint; only `create_app()` builds the instance |
| `hub/factory.py`, `hub/runtime.py` | Explicit composition, per-instance `ctx`, JS MIME pin, route table, thread pools |
| `hub/jobs.py` | Queue insert, idempotency, validation, serialization |
| `hub/scheduler.py` | Fair dispatch, health snapshot, wake/reap, crash supervisor (loop + policy only) |
| `hub/execution.py`, `hub/gateway_errors.py` | One job execution and the honest failure classification, testable independently of the loop |
| `hub/accounts.py` | Account CRUD, archive/purge, plan/identity storage |
| `hub/workers.py`, `hub/worker_process.py`, `hub/worker_setup.py` | Diagnostics/status · child-process lifecycle · workspace/env/launch command |
| `hub/gateway_patches.py`, `hub/patches/*.js` | Idempotent, fail-open runtime patches for the pinned gateway; injected JS lives in reviewable asset files |
| `hub/gateway_patches.py` | Idempotent, fail-open runtime patches for the pinned gateway; one registry the doctor can verify |
| `hub/gateway.py` | Upstream HTTP contract (bounded JSON envelope, no replay) |
| `hub/media.py`, `hub/storage.py`, `hub/delivery.py` | Chunked budgets, atomic publish, previews, ZIP, Range |
| `hub/security.py`, `hub/limits.py` | Session/CSRF/Bearer, UTF-8-safe comparisons, body caps |
| `hub/control.py`, `hub/system.py`, `hub/telemetry.py` | Live settings + audit, health, analytics |
| 
| `frontend/` | Native ES modules: entrypoint + bootstrap/generate/gallery/jobs/operations, studio, account dialogs/forms, per-view renderers · `styles/` · `icons/sprite.svg` |
| `deploy/` | Linux installer + systemd unit |
| `scripts/` | doctor, gateway installer, preview server, bootstrap, audit, benchmark, `resolve_unknown`, shared `_panel` client |

---

## Multi-account model

This is the heart of the project: **accounts are isolated execution slots, not rows in a table.**

### What one account actually is

| Piece | Detail |
|---|---|
| **Worker process** | `node src/server.js`, one per running account, started by the Hub |
| **Port** | allocated from `41000–41999`, unique per account, bound to `127.0.0.1` only |
| **Browser** | a real **headed** Chrome with its own persistent profile directory |
| **Display (Linux)** | each worker gets its **own Xvfb** (`xvfb-run -a -s "-screen 0 1440x900x24"`); never shared |
| **Secret** | per-account `api_secret` used as `Authorization: Bearer` between Hub and gateway |
| **Session** | saved to `data/accounts/<id>/gateway/auth/session.json` by **Save Session**; survives restarts and idle shutdown |
| **Logs** | `data/accounts/<id>/worker.log` (token/password redaction on read) |
| **Workspace** | `data/accounts/<id>/gateway/` — a private copy of the gateway sources per account |
| **Live view** | real-time CDP screencast inside the worker: real cursor, click/drag/wheel/typing as trusted input, FPS+latency badges, classic-snapshot fallback; no extra ports, no VNC server |
| **Quality Loop / Project** | review and repair turns carry the project-aware conversation URL (`/g/<project>/c/<id>`); a bare UUID 404s for project chats, which the v2 gateway patch fixes |
| **Quality Loop** | optional per-generation review: the generated image goes back to ChatGPT in the same chat, text/numbers are scored strictly and up to N same-chat repairs run only when a literal is wrong; first image kept, no loops, no auto-fail |
| **Plan awareness** | reads the real plan from ChatGPT's own account API and the signed-in Settings page: Plus/Pro/Free, renewal/cancellation dates, days left, will-renew; `GET /api/accounts/<id>/plan`, `Refresh plan` in the dialog, health counters `accounts_paid`/`accounts_free_plan`/`accounts_plan_expiring`. **Paid-only policy:** only a confirmed paid plan may dispatch; confirmed Free/Guest accounts are removed automatically (queued jobs canceled, history/gallery preserved, "Deleted account" in Jobs) and the owner gets a durable banner notice when no usable account remains. Multi-workspace logins pick the Personal workspace (never Business); images are generated in normal Chat, not Work |
| **Project (optional)** | a per-account **ChatGPT project URL**: new generation chats open inside that project (e.g. *Ninja Image Hub*) instead of the normal chat list — guarded gateway patch, applied on worker start |

### Isolation guarantees

- **Environment isolation.** The worker inherits only an allowlist of OS variables (`PATH`, `HOME`, `TEMP`, locale, display). `APP_SECRET`, `ADMIN_PASSWORD`, `AGENT_API_KEY` and `DATABASE_URL` are **never** passed to the gateway or its browser children.
- **Cookie isolation.** Each account's Chrome profile is separate; cookies are never logged, exported through the UI, or shared between workers.
- **Failure isolation.** One worker crashing shows up as that account being `stopped`; other accounts keep producing. The supervisor restarts each account independently.
- **Rate-limit isolation.** A `429` puts **only that account** in cooldown. The Hub never rotates accounts to dodge limits.
- **Resource isolation.** Each worker has its own port, process, display and profile. A hung Chrome cannot block another account's dispatch (health probes are parallel and time-bounded).

### How a job is routed

```mermaid
flowchart TD
    J["POST /api/generate<br/>account_id + prompt + n"] --> V{"validate<br/>n ≤ max_batch_images<br/>aspect ratio · idempotency"}
    V -->|invalid| E[["422 / 409"]]
    V -->|ok| Q[("status = queued")]
    Q --> D{"dispatcher tick"}
    D -->|"global slots free?"| G{"healthy worker?<br/>cooldown clear?<br/>dispatch_enabled?"}
    G -->|no| Q
    G -->|yes| R["status = running"]
    R --> X["browser submits to ChatGPT"]
    X -->|"all n stored"| C[["completed"]]
    X -->|"some stored"| P[["partial"]]
    X -->|"429"| L[["rate_limited<br/>account cooldown"]]
    X -->|"5xx / timeout after submit"| U[["unknown<br/>never auto-retried"]]
    X -->|"rejected / unrecoverable"| F[["failed"]]
```

**There is no automatic account switching and no automatic replay.** The job is bound to the account you named; fairness decides *when*, not *where*.

### Fairness rules

| Rule | Behaviour |
|---|---|
| Global concurrency | `global_max_inflight` slots shared by all accounts |
| Per-account concurrency | `min(account.parallel_limit, gateway_max_tabs)` requests per account |
| Round-robin | candidate iteration continues from the last served account, so a busy account cannot starve a quiet one |
| Candidate window | per-account `row_number() ≤ global_max_inflight` — bounded SQL, no full-table scans |
| Cooldown | an account with `cooldown_until > now` is skipped, and its jobs stay queued |
| Paused dispatch | `dispatch_paused` stops **new** dispatch only; running jobs finish, queued jobs are kept |
| Cap changes | lowering `max_pending_jobs` never deletes or starves existing queued work |

### The 10-account recipe (design target — **not yet measured**)

A live worker costs **≈ 0.8–1.3 GB RAM** (Node + Chrome). Idle workers stop after `idle_worker_shutdown_minutes`, so the fleet only pays for browsers that are actually working.

| Setting | Value for 10 accounts | Why |
|---|---|---|
| `max_running_accounts` | `10` | hard ceiling on live browsers |
| `global_max_inflight` | `10` (max `32`) | executor is 32 threads, so accounting and capacity agree |
| `gateway_max_tabs` | `1` | each tab is a full ChatGPT page; 1 per account keeps RAM predictable |
| `parallel_limit` (per account) | `1–2` | total across accounts must stay under the global cap |
| `idle_worker_shutdown_minutes` | `10–15` | frees RAM between bursts |
| `min_free_memory_mb` | `800` | refuses a new browser instead of letting the kernel OOM the box |
| `provider_cooldown_minutes` | `30` | account-level penalty after a rate limit |
| Server | **16 GB RAM, 8+ cores** | 10 × 1.0–1.3 GB + panel |

**Expected throughput (arithmetic from software limits, not provider measurement).**
These numbers are *not* a capacity claim: see [docs/MEASUREMENTS_FA.md](docs/MEASUREMENTS_FA.md)
for the measurement method and the honest current status. The gateway paces upstream turns itself (`MIN_JOB_GAP_SEC=60`, `MIN_TURN_STAGGER_SEC=10`), so a single account tops out at roughly one job per minute. Ten healthy accounts therefore reach the order of **~10 jobs/min**; with `n=4` images per job that is ~40 images/min *if the provider cooperates*. Software limits never imply provider quota — the Hub cannot create capacity that ChatGPT does not offer.

### What happens at the edges

| Event | Effect on a 10-account fleet |
|---|---|
| One account gets `429` | that account cools down; the other nine keep working; its jobs stay queued |
| One Chrome dies | supervisor restarts it (30/120/600/1800 s backoff, gives up after 8 attempts, manual Start re-arms) |
| Panel hard-killed | next start reclaims only gateways that provably belong to that account, killing the whole Node + Chrome tree |
| Free RAM below guard | new worker start is refused with a clear error; running accounts keep working |
| Queue fills to `max_pending_jobs` | `POST /api/generate` returns `429` with "retry later without changing the idempotency key" |
| Job waits while its account is stopped | it stays `queued` forever — by design, operator stop is respected |

---

## Capacity and sizing

| Target | RAM | CPU | Suggested configuration |
|---|---|---|---|
| 1 account | 2 GB | 2 cores | `max_running_accounts=1`, `global_max_inflight=2`, `gateway_max_tabs=2`, `idle=20` |
| 3 accounts | 6 GB | 4 cores | `max_running_accounts=3`, `global_max_inflight=6`, `gateway_max_tabs=2`, `idle=15` |
| **10 accounts** | **16 GB** | **8+ cores** | `max_running_accounts=10`, `global_max_inflight=10`, `gateway_max_tabs=1`, `parallel_limit=1`, `idle=10–15`, `min_free_memory_mb=800` |
| 16 accounts (max) | 24 GB+ | 16 cores | same shape, `max_running_accounts=16`, `global_max_inflight=16` |

Disk: ≈ 2–5 MB per original PNG; a 1 000-image library is ≈ 3–5 GB plus small WebP previews and temporary export ZIPs. Previews are capped at 640 × 640; preview generation refuses images above 24 megapixels.

---

## Queue semantics

| Situation | Behaviour |
|---|---|
| Same `idempotency_key`, same payload | returns the original job (`deduplicated: true`), no second generation |
| Same key, different payload | `409 Conflict` |
| Upstream timeout / 5xx **after** submission | job becomes `unknown`; never retried; inspect manually |
| Worker unreachable **before** send | job returns to `queued` (nothing was submitted) |
| Rate limit `429` | account cooldown (≥ `provider_cooldown_minutes`, longer `Retry-After` wins) |
| Gateway returns fewer images | `partial`, with the missing count and any save error recorded |
| Gateway returns an unusable image | `failed` with a bounded error string; other outputs of the job are kept |
| Operator deletes a queued job | `canceled`, job retained for auditing |
| Operator deletes a settled job | row and files removed; `running` deletion is refused |

**Job statuses:** `queued` → `running` → `completed` · `partial` · `failed` · `unknown` · `rate_limited` · `canceled`.

---

## On-demand workers

Browsers are expensive; idle ones are stopped by default.

- `idle_worker_shutdown_minutes` (default **20**, `0` = always-on) stops a worker that has no active job, no queued job, and no recent login-page use.
- The **next queued job** or **opening the login page** wakes it automatically. Wake attempts back off 20 s → 40 s → … → 300 s, so a broken install cannot spawn processes every tick.
- The session comes back from `auth/session.json`; idle shutdown does not burn the login.
- An account stopped by the operator is **never** auto-woken.
- `GET /api/health` reports `running_workers`, `idle_workers` and `worker_policy` so monitoring can tell "idle by design" from "broken".

Measured on the validation host: idle reap after 37 s (`running_workers: 0, idle_workers: 1`), then a new job woke the worker and completed normally.

---

## Quick start

### Windows

```powershell
git clone https://github.com/BobbyJoonz/ninja-image-hub.git
cd ninja-image-hub
pip install -r requirements.txt
python scripts/bootstrap.py        # unique secrets, printed once — save the admin password
python scripts/doctor.py           # pre-flight; fix every FAIL it lists
python scripts/prepare_gateway.py  # third-party gateway + browser binaries (Node 22 + Git required)
start_windows.bat                  # or: python -m uvicorn app:app --host 127.0.0.1 --port 8081 --workers 1
```

Open **http://127.0.0.1:8081**.

### Linux server

```bash
sudo bash deploy/install_linux.sh        # packages, Node 22, Chrome, Xvfb, venv, .env, systemd
sudo -u ninja -i && cd /opt/ninja-image-hub
.venv/bin/python scripts/doctor.py
.venv/bin/python scripts/prepare_gateway.py --yes
sudo systemctl restart ninja-image-hub
```

The panel stays on loopback; reach it through a tunnel:

```bash
ssh -N -L 8081:127.0.0.1:8081 user@server
# browse http://127.0.0.1:8081
```

### First account and first image

1. **Accounts → Add account → Start** — the worker boots its own browser (and its own Xvfb on Linux).
2. **Accounts → Login → Open ChatGPT** — sign in; credentials are typed straight into the worker browser and never stored by the Hub.
3. **Save Session** — persists the session to `data/accounts/<id>/gateway/auth/session.json`.
4. **Image Studio → prompt → Generate** — results land in **Gallery**; `Download original` returns untouched bytes, `Job ZIP` bundles one job.

> On a headless server there is no monitor: the login page streams the server-side browser and forwards clicks/typing. If it says *"login session is not active"*, press **Open ChatGPT** first.

---

## Complete option reference

### A. Runtime settings (Operations panel, stored in the database)

All of these are **live** unless marked *restart*. Every change requires admin session + CSRF and is appended to the control audit (without secrets).

| Setting | Default | Range | Applies | What it does |
|---|---|---|---|---|
| `target_images` | `500` | 1–100000 | immediately | Demand goal used only for the delivery projection; it does **not** allocate provider quota |
| `target_window_hours` | `5` | 1–24 | immediately | Window for the projection and throughput display |
| `global_max_inflight` | `4` | 1–**32** | next tick | Maximum active requests across all accounts |
| `gateway_max_tabs` | `3` | 1–5 | **restart** | Tabs one worker may run concurrently; also caps per-account parallelism |
| `max_running_accounts` | `2` | 1–16 | next tick | Hard ceiling on live browser workers (RAM safety) |
| `max_batch_images` | `4` | 1–10 | **restart** | Maximum `n` per request (also drives the Studio selector) |
| `max_pending_jobs` | `1000` | 1–10000 | immediately | Backpressure ceiling; existing queued work is preserved |
| `provider_cooldown_minutes` | `30` | 1–240 | next tick | Minimum cooldown after a rate limit; a longer `Retry-After` always wins |
| `idle_worker_shutdown_minutes` | `20` | 0–1440 | next tick | Stop an idle browser; `0` = always-on |
| `thinking_effort` | `high` | `high` / `extra_high` / `medium` / `instant` / `pro` | next job | Reasoning tier requested for **every** image; the applied tier is verified and recorded per job |
| `upload_max_files` | `10` | 1–10 | next upload | Reference images per request (provider cap) |
| `upload_max_file_mb` | `20` | 1–50 | next upload | Per-file cap; 20 matches the ChatGPT composer, 50 the gateway envelope |
| `upload_max_total_mb` | `50` | 1–200 | next upload | Combined bytes per upload; above ~50 MiB raises gateway RAM use |
| `upload_retention_hours` | `24` | 0–720 | hourly sweep | Delete orphaned upload workspaces; `0` disables. Terminal jobs clean up immediately |
| `render_wait_sec` | `8` | 3–60 | next start | Hard cap for the image-render wait; the worker continues as soon as the image is extracted (upstream used a fixed 15 s) |
| `min_free_memory_mb` | `600` | 0–65536 | next start | Refuse to start a browser when free RAM is below this; `0` disables the guard |
| `dispatch_paused` | `0` | 0/1 | next tick | Pause **new** dispatch only; running jobs finish, queued jobs are kept |

*restart* = the worker must be restarted (Stop → Start) for the value to reach the gateway. The API returns `restart_required` in the response and the UI shows it.

### B. Environment variables (`.env`)

| Variable | Required | Meaning |
|---|---|---|
| `APP_SECRET` | **yes**, ≥ 32 chars | Session-cookie signing key (`bootstrap.py` generates it) |
| `ADMIN_PASSWORD` | **yes**, ≥ 12 chars | Panel password; non-ASCII (e.g. Persian) is supported |
| `AGENT_API_KEY` | optional | Enables the Bearer `/v1/*` agent API |
| `COOKIE_SECURE` | optional | `true` when the panel is behind HTTPS |
| `DATA_DIR` | optional | Data root (default `./data`) |
| `DATABASE_URL` | optional | SQLite by default; PostgreSQL is *not* validated |
| `GLOBAL_MAX_INFLIGHT`, `GATEWAY_MAX_TABS`, `MAX_PENDING_JOBS`, `MAX_BATCH_IMAGES`, `PROVIDER_COOLDOWN_MINUTES`, `MAX_RUNNING_ACCOUNTS`, `IDLE_WORKER_SHUTDOWN_MINUTES`, `MIN_FREE_MEMORY_MB`, `PREVIEW_RETENTION_DAYS`, `EXPORT_RETENTION_HOURS`, `WORKER_LOG_MAX_MB`, `MIN_FREE_DISK_MB`, `THINKING_EFFORT`, `UPLOAD_MAX_FILES`, `UPLOAD_MAX_FILE_MB`, `UPLOAD_MAX_TOTAL_MB`, `UPLOAD_RETENTION_HOURS`, `RENDER_WAIT_SEC` | optional | Seed values for a **fresh** database only; afterwards the DB/panel wins |

### C. CLI scripts

| Command | Flags | Purpose |
|---|---|---|
| `python scripts/bootstrap.py` | — | Create `.env` with unique secrets once; refuses to overwrite an existing one |
| `python scripts/doctor.py` | `--json` | Pre-flight checklist: Python/Node/Chrome, packages, secrets, JS MIME, data dir, WAL, gateway + browser binaries, RAM budget, ports, Linux display/libraries/fonts. Exit `0` = ready, `1` = at least one FAIL with the fixing command |
| `python scripts/prepare_gateway.py` | `--yes`, `--skip-browsers` | Complete gateway install: lockfile refusal, pinned revision, `npm ci`, `npx playwright install chromium`, `npx patchright install chrome`. Falls back to a `codeload.github.com` tarball when GitHub is blocked, and tolerates a geo-blocked browser CDN when system Chrome exists |
| `python scripts/build_icons.py` | `--check` | Regenerates the bundled Lucide icon sprite (`frontend/icons/sprite.svg`, ISC) and the favicon from a pinned version; `--check` verifies every icon the UI references |
| `python scripts/backup.py` | `create`, `verify`, `restore` | WAL-safe SQLite snapshot + originals + per-account sessions + `.env`; `verify` re-hashes every file; `restore` requires an empty target or `--force` |
| `python scripts/watch.py` | `--once`, `--interval`, `--webhook` | Alerts on unresolved unknown jobs, low disk, queue stalls and an unreachable panel; de-duplicated via a state file; JSON webhook payload |
| `python scripts/resolve_unknown.py` | `--match`, `--older-than-hours`, `--resolution`, `--yes` | Lists unresolved `unknown` jobs and records an operator verdict through the one-shot resolve endpoint; read-only unless `--yes`; never re-submits upstream; resolving releases the job's reference workspace |
| `python scripts/capacity_report.py` | `--submit --yes`, `--accounts`, `--out` | Read-only capacity snapshot by default; with `--submit` measures real wall time, queue wait, generation p50/p95 and sustained images/hour against a real panel; `--out` saves the JSON evidence |
| `python scripts/soak.py` | `--hours`, `--interval`, `--submit --yes --jobs` | 48h monitor: health/session/queue CSV every interval; optional quota-capped real probe jobs; never auto-retries |
| `python scripts/serve_preview.py` | `--host`, `--port` | Serves `preview/dist` with correct MIME types (the sample-data preview) |
| `python scripts/audit_gallery.py` | — | **Read-only** report of missing/unindexed files; never deletes anything |
| `python scripts/seal_manifest.py` | `--check` | Regenerates or verifies `MANIFEST_SHA256.json`; text is hashed after CRLF→LF normalisation so a Linux clone and a Windows checkout agree |
| `python scripts/benchmark_transfer.py` | — | Synthetic memory benchmark of the storage stage |
| `sudo bash deploy/install_linux.sh` | `--upgrade` | Install/upgrade on Linux: packages, Node 22, Chrome, Xvfb, venv, `.env`, systemd |
| `start_windows.bat` / `start_linux.sh` | — | Create `.env` if missing, then serve `127.0.0.1:8081 --workers 1` |

### D. Delivery budgets (hard limits, not configuration)

| Limit | Value |
|---|---|
| Control JSON body | 64 KiB |
| Upstream generation JSON envelope | 32 MiB (spooled to disk; exceeded → `unknown`) |
| Single image | 64 MiB, ≤ 90 megapixels |
| Preview decode cap | 24 megapixels (preview refused, original still downloadable) |
| ZIP export per job | ≤ 10 files, ≤ 640 MiB, ZIP_STORED, disk-backed |
| Concurrent preview renders | 2 |
| Concurrent ZIP exports | 2 |
| Reference images per job | ≤ 10 (gateway/provider cap) |
| Reference image format | PNG, JPEG, WebP — validated by magic bytes, not by filename |
| Reference image size | ≤ 20 MiB and ≤ 16,777,216 pixels each (20 MiB = ChatGPT composer cap, 16 MP = provider input cap) |
| Reference upload total | ≤ 50 MiB per request (gateway buffers it) |
| Upload request header | `Content-Length` required; chunked multipart is rejected with `411` before parsing |
| Upload storage | Streamed to disk while hashing — a 50 MiB upload does not sit in RAM; `data/uploads/<uuid>/` is 0700, files 0600 |
| Uploaded files kept | Until the job settles; `unknown` keeps them until `upload_retention_hours` |

---

## HTTP API reference

**Auth:** admin routes need the session cookie (`POST /api/auth/login`) plus `x-csrf-token` on mutations. Agent routes need `Authorization: Bearer $AGENT_API_KEY`.

| Method & path | Auth | Purpose |
|---|---|---|
| `POST /api/auth/login` | — | `{password}` → `{ok, csrf}`; 6 attempts / 10 min per IP |
| `GET /api/auth/me` | — | `{authenticated, csrf}` |
| `POST /api/auth/logout` | CSRF | Clear the session |
| `GET /api/health` | — | Public readiness counters (no paths/secrets) |
| `GET /api/overview` | admin | Counts for the dashboard |
| `GET /api/accounts` | admin | Accounts + runtime/session/memory status |
| `POST /api/accounts` | CSRF | `{name, plan_label?, parallel_limit?, autostart?, email_label?}` |
| `PATCH /api/accounts/{id}` | CSRF | Rename / plan / parallel limit / autostart |
| `POST /api/accounts/{id}/start` \| `/stop` | CSRF | Start or stop the worker |
| `POST /api/accounts/{id}/dispatch/{pause\|resume}` | CSRF | Toggle new dispatch for one account |
| `POST /api/accounts/{id}/archive` \| `/restore` \| `/purge` | CSRF | Archive, restore, or permanently delete (purge needs `DELETE <name>` confirmation) |
| `GET /api/accounts/{id}/logs` | admin | Tail of the worker log (redacted) |
| `GET /accounts/{id}/login` | admin | Remote-login page (streams the server browser) |
| `GET /api/accounts/{id}/remote/{init\|screenshot}` | admin | Start/refresh the login session, grab a frame |
| `POST /api/accounts/{id}/remote/{click\|type\|key\|navigate\|save}` | CSRF | Drive the browser and persist the session |
| `POST /api/uploads` | CSRF | multipart `files` (1–10 images, `Content-Length` required) → `201 {upload_id, files, limits}` |
| `DELETE /api/uploads/{id}` | CSRF | Drop an unused upload (409 while a queued/running job uses it) |
| `POST /v1/uploads` | Bearer | Same upload for agent automation |
| `POST /api/generate` | CSRF | `{account_id, prompt, aspect_ratio, quality_preference, n, upload_id?, idempotency_key?}` → `202` |
| `GET /api/jobs?limit=` | admin | Recent jobs (≤ 200) with image metadata |
| `GET /api/jobs/{id}` | admin | One job with all outputs |
| `DELETE /api/jobs/{id}` | CSRF | Cancel queued / delete settled job |
| `POST /api/jobs/{id}/resolve` | CSRF | `{resolution: "delivered_manually" \| "not_delivered" \| "abandoned", note?}` — one-shot reconciliation of an `unknown` job; never retries upstream |
| `GET /api/gallery?limit=&cursor=` | admin | Keyset page of individual outputs (≤ 100) |
| `GET /api/images/{job}/{pos}` | admin | Original bytes; `?download=true` for attachment; supports Range |
| `GET /api/images/{job}` | admin | First output (legacy-compatible route) |
| `GET /api/previews/{job}/{pos}` | admin | Derived WebP preview (≤ 640 px) |
| `GET /api/exports/jobs/{id}.zip` | admin | Disk-backed ZIP of one job's originals |
| `GET /api/queue` | admin | Live queue counters and capacity |
| `GET /api/analytics?hours=5\|24\|168\|720` | admin | Window analytics (images counted at `stored_at`) |
| `GET /api/control` | admin | All runtime settings + restart hints |
| `PATCH /api/control` | CSRF | Change settings (validated, audited) |
| `GET /api/control/audit?limit=` | admin | Change history without secrets |
| `GET /api/settings` | admin | Environment snapshot (gateway, DB, paths) |
| `POST /v1/images/generations` | Bearer | Agent create — same body as `/api/generate` (including `upload_id`), returns `202` |
| `GET /v1/jobs/{id}` | Bearer | Agent job status |
| `GET /v1/images/{job}[/{pos}]` | Bearer | Agent download |
| `GET /v1/exports/jobs/{id}.zip` | Bearer | Agent ZIP export |

Example — queue a two-image job:

```bash
curl -s -X POST http://127.0.0.1:8081/api/generate \
  -H "Content-Type: application/json" -H "x-csrf-token: $CSRF" \
  -d '{"account_id":"<id>","prompt":"flat green ninja icon","aspect_ratio":"1:1",
       "quality_preference":"balanced","n":2,"idempotency_key":"batch-2026-11-06-001"}'
```

Example — upload two references, then generate from them:

```bash
UP=$(curl -s -X POST http://127.0.0.1:8081/api/uploads \
  -H "x-csrf-token: $CSRF" \
  -F "files=@ring.png;type=image/png" -F "files=@square.webp;type=image/webp")
UPLOAD_ID=$(echo "$UP" | python -c 'import json,sys;print(json.load(sys.stdin)["upload_id"])')

curl -s -X POST http://127.0.0.1:8081/api/generate \
  -H "Content-Type: application/json" -H "x-csrf-token: $CSRF" \
  -d "{\"account_id\":\"<id>\",\"prompt\":\"combine both references into one flat icon\",
       \"aspect_ratio\":\"1:1\",\"n\":1,\"upload_id\":\"$UPLOAD_ID\",
       \"idempotency_key\":\"refs-2026-11-07-001\"}"
```

Example — agent API:

```bash
curl -s -X POST http://127.0.0.1:8081/v1/images/generations \
  -H "Authorization: Bearer $AGENT_API_KEY" -H "Content-Type: application/json" \
  -d '{"account_id":"<id>","prompt":"a minimal blue circle","n":1,"idempotency_key":"agent-0001"}'
```

---

## Scripts, files and storage

```
data/
  hub.db (+ -wal/-shm)      SQLite database (WAL)
  gallery/<job>-<pos>.png   original bytes, atomic no-clobber publish
  previews/*.webp           derived previews (safe to delete)
  exports/                  temporary ZIPs (deleted after download)
  accounts/<id>/gateway/    per-account gateway copy + auth/session.json
  accounts/<id>/worker.log  per-account gateway log
  server.log / server.err   panel log when started by the launcher
```

Backup: stop the panel, then copy `.env` **and the whole `data/` directory** (WAL means `hub.db` alone is incomplete), or use `sqlite3 .backup`.

---

## Operations

```bash
# status / logs
curl -s http://127.0.0.1:8081/api/health | jq
journalctl -u ninja-image-hub -f                    # systemd
tail -f data/accounts/*/worker.log                  # per-browser logs

# safe restart (single process!)
sudo systemctl restart ninja-image-hub              # Linux
python -m uvicorn app:app --host 127.0.0.1 --port 8081 --workers 1   # manual
```

Guardrails:

- **One Uvicorn process.** `--workers 1`. The queue, dispatch locks and supervisor live in-process; a second process corrupts them.
- **Loopback only.** Use an SSH tunnel; if you must expose it, add HTTPS, authentication and a firewall, and set `COOKIE_SECURE=true`.
- **Dedicated ChatGPT account.** UI automation may violate OpenAI's Terms of Use and risk suspension. Never use a main account; never bypass MFA/CAPTCHA/rate limits.
- **Keep the browser headed.** Headless is an anti-bot signal; on Linux each worker runs under its own Xvfb.

---

## Verification

```bash
python -m pytest -q --cov=hub --cov-fail-under=83   # 482 passed, 2 skipped, coverage 86.78%
node --test tests/frontend.test.mjs                 # 26 passed
node --check frontend/app.js                        # + all modules + preview/demo.js
node tests/browser_smoke.mjs                        # headless: 8 views, 0 exceptions, artifacts
pip-audit -r requirements.lock                      # no known vulnerabilities
python scripts/doctor.py                            # exit 0 = ready
python scripts/selftest.py --password ...           # live: paid+fresh plan, connected session, notices
python scripts/audit_integrity.py                   # read-only DB/file integrity audit
```

CI runs static checks, the full suite with a **coverage gate**, a dependency audit, and a
headless browser smoke against a fresh panel (screenshot artifact). Reproducible installs use
the hash-pinned `requirements.lock` / `requirements-dev.lock`; `requirements.txt` stays the
human-readable range file for operators.

Covered by the suite: account lifecycle, CSRF/Bearer auth, legacy SQL migration, fairness and caps, a 500-job queue, multi-image responses, partial/unknown outcomes, cooldown without rotation, byte-identical originals, Range requests, paginated gallery, ZIP export, redirect/symlink/SSRF rejection, size budgets and rollback cleanup, plus hardening regressions (JS MIME, worker env, SQLite WAL, requeue, supervisor, RAM guard, Xvfb command, deploy assets, on-demand wake/reap), and Phase 4 operations: unknown reconciliation (one-shot, audit without note, health counter), retention that provably never touches originals/sessions/db, live-worker log protection, disk-low dispatch stop, backup create/verify/restore round-trip, alert evaluation and capacity math.

Live smoke tests on a real account: `n=2` job → `completed` with two distinct originals, gallery and ZIP verified; worker killed mid-flight → automatic recovery; idle worker reaped in 37 s → next job woke it and completed.

Tests use **mock gateways and synthetic images** — they are not a claim of verified ChatGPT Plus behaviour.

---

### Signing in to ChatGPT

Open **Accounts → ↗ Login** and pick one of three methods: the **remote login page** (works on a headless Linux server), the **visible Chrome window** (easiest on a desktop), or **automatic login** with stored per-account credentials (best for long runs and 10-account fleets). Step-by-step guide with screenshots and troubleshooting: [docs/LOGIN_FA.md](docs/LOGIN_FA.md).

Credentials from the iframe form are stored only in `data/accounts/<id>/auto-login.json` (mode 0600), are never returned by the API, and are audited without secrets.

## Documentation

| Document | Contents |
|---|---|
| [START_HERE_FA.md](START_HERE_FA.md) | Persian quickstart + troubleshooting table |
| [REPORT_FA.md](REPORT_FA.md) | Release report: what was broken, what changed, evidence |
| [docs/FIRST_RUN_FA.md](docs/FIRST_RUN_FA.md) | Deep first-run: doctor, gateway, login, first image, backup |
| [docs/HARDENING_PHASES_FA.md](docs/HARDENING_PHASES_FA.md) | Strict P0–P7 hardening plan, executed waves, evidence and honest remaining limits |
| [docs/QUALITY_LOOP_FA.md](docs/QUALITY_LOOP_FA.md) | Quality Loop: per-job review/repair rounds, strict text/number rubric, master prompt + `{request}` customization, API |
| [docs/UX_MISSION_CONTROL_FA.md](docs/UX_MISSION_CONTROL_FA.md) | Mission Control + Studio Pro + Craft: live SSE feed, alerts, queue reasons, job drawer, command palette, prompt presets/coach, before/after compare, lightbox, reference reuse, regenerate-as-new-job, onboarding checklist/guided tour, help, locale-aware numbers/dates, contrast/density/motion preferences, axe accessibility |
| [docs/UX_GALLERY_FA.md](docs/UX_GALLERY_FA.md) | Screenshot gallery of the Night Darkroom redesign (desktop views, contact sheet, job drawer, palette, help, tour, Persian locale, high contrast, mobile) captured from a seeded fake-gateway demo |
| [docs/design/DIRECTION.md](docs/design/DIRECTION.md) | Design brief, three rendered directions, chosen Night Darkroom tokens/typography/signature and keep-inventory; [CRITIQUE.md](docs/design/CRITIQUE.md) holds the honest critique and scan/matrix results |
| [docs/OPERATIONS_FA.md](docs/OPERATIONS_FA.md) | Capacity, failure modes, monitoring, on-demand workers |
| [docs/MEASUREMENTS_FA.md](docs/MEASUREMENTS_FA.md) | Measured capacities, 10-account method, soak procedure, current honest status |
| [docs/DEPLOY_LINUX_FA.md](docs/DEPLOY_LINUX_FA.md) | Linux deployment, Xvfb, systemd, headless login, reuse in other automations |
| [docs/ARCHITECTURE_FA.md](docs/ARCHITECTURE_FA.md) | Module layout and data flow |
| [AGENTS.md](AGENTS.md) | Development contract and non-negotiable invariants |

---

## Honest limitations

- The browser gateway is a **third-party, unofficial** adapter (`stufently/gpt-web-gateway`, MIT). It is not bundled; `prepare_gateway.py` installs a pinned revision.
- **No SLA.** ChatGPT UI changes, Cloudflare challenges, session expiry, 2FA and account-level limits are outside this software's control. Ten accounts do not create provider quota.
- **PostgreSQL and multiple replicas are not supported.** Single process, single SQLite file (WAL).
- `Best` / `Balanced` / `Draft` are **prompt guidance only**, not upstream API quality parameters.
- Plans are read from ChatGPT's own account payload; a manual label can never override it. The cached plan refreshes every 6 h or on demand, so it may briefly lag behind the provider.
- **No video generation.**

---

## License

[MIT](LICENSE) © 2026 Amirali (BobbyJoonz)

Not affiliated with, endorsed by, or sponsored by OpenAI. "ChatGPT" is a trademark of its owner; this project only automates a browser session you own.
