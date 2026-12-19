# Agent development contract — Ninja Image Hub

Read these before changing behaviour, in order:

1. `docs/ARCHITECTURE_FA.md` — module layout, data flow, `ctx` composition.
2. `docs/FILE_PIPELINE_FA.md` — reception, storage, previews, ZIP, budgets.
3. `docs/OPERATIONS_FA.md` — capacity, failure modes, on-demand workers, monitoring.
4. `REPORT_FA.md` — current release state, evidence, known gaps.

The docs above are the current description. Older versioned documents were removed on purpose; do not re-introduce versioned copies (`REPORT_V5_FA.md`, `START_HERE_V3_FA.md`, …). Current state lives in the files listed here and in `README.md`.

## Non-negotiable invariants

1. Preserve every image of a multi-image request; never return only `data[0]`.
2. `account_count`, `jobs_per_account` and `images_per_job` are independent dimensions. No multiplication yields guaranteed concurrent output.
3. Store queued jobs durably; never submit all waiting jobs to the thread pool at once.
4. Dispatch with global and per-account caps, round-robin fairness and account cooldown. Do not switch accounts automatically after a rate limit.
5. Never auto-retry an upstream-uncertain request; report `unknown` and preserve partial artifacts.
6. Require `idempotency_key` reuse across ambiguous retries: same payload → same job, conflicting payload → HTTP 409.
7. Keep browser sessions isolated per account; never log or export cookies, credentials, CSRF tokens or worker API keys.
8. `Best` / `Balanced` / `Draft` are **prompt guidance only**, not upstream API quality parameters. Preserve original upstream bytes.
9. Keep backward compatibility with legacy SQL data and the one-image download route.
10. Single Uvicorn process: `--workers 1`, no `--reload` while jobs are active.
11. Never circumvent rate limits, anti-abuse systems, MFA or CAPTCHA. UI automation is unofficial and may breach provider terms; this is not a production SLA.

## Concurrency and dispatch

- Plan readings expire after 24h (`plans.PLAN_MAX_AGE_SECONDS`): a stale paid/free
  snapshot is treated as `unknown` (`queue_reason: plan_stale`, `accounts_plan_stale` in
  health) and blocks dispatch; a stale Free snapshot is never used to auto-remove. A Free
  verdict requires the Settings page (`settings_confirmed`); an entitlement-only guest/Free
  reading is blocked but NEVER auto-removed, and `plan_snapshot` retries the Settings probe
  and returns None when entitlement says Free while Settings is unreadable (live incident
  2026-12-17: an entitlement-only Free snapshot auto-removed a workspace-Plus account).
- A stale snapshot blocks dispatch but is still woken to re-verify: queued work wakes a
  stale paid/free account (`_wake_for_queue`; fresh Free and never-verified accounts are
  not woken), and `_audit_stale_plans` wakes stopped stale accounts at most once per
  `PLAN_AUDIT_RETRY_SECONDS` (6h); an operator Stop (`suppressed_workers`) is never
  auto-woken. Dispatch stays gated until a fresh signed-in reading is saved, so a stale
  idle account can neither deadlock a queued job nor escape a later Free downgrade.
- A stopped/idle-reaped worker must NOT keep a cached "connected" session state:
  `_track_session_states` drops non-running ids from `ctx.session_states` before its
  early return, so a later wake (idle reap, stale-plan audit, queued job, manual Start)
  sees None -> connected and schedules the signed-in plan/identity probe. Without this
  the v0.21.2 wake path deadlocks again: the stale account stays plan_stale until the
  6h `_refresh_plans` (live 2026-12-18: fixed, probe refreshed to paid 15s after wake).
- A provider cooldown (`cooldown_until` after a rate_limited/429 or usage-limit reply) must be
  visible without leaking details: `/api/health` exposes the counter `accounts_cooldown`
  (non-archived accounts with a future cooldown; counters/booleans only) and
  `scripts/selftest.py` WARNs per cooling account and when all usable accounts are cooling.
  Cooldown never changes plan status, never triggers auto-removal and never auto-retries;
  dispatch simply waits until expiry (live 2026-12-18: two paid accounts were cooling while
  `accounts_paid=2`; selftest now reports the cooldown WARNs instead of a misleading clean run).
  `scripts/watch.py` raises a `provider_cooldown` alert only when every paid account is
  cooling (`accounts_cooldown >= accounts_paid > 0`); a partial cooldown or an older panel
  without the counters does not alert, and the alert combines with the other watch
  conditions (unresolved unknown, identity, disk, queue stall). It can also watch the
  local OS system drive (C: on Windows) via the opt-in `--system-drive-min-mb` (default 0
  = off): below the threshold it raises `system_drive_low`; the watcher process reads its
  own drive (not panel health), so the Hub's data volume being fine does not hide a full C:.
  `system_drive_free_mb`/`system_drive_label` are read-only helpers; tests cover the
  opt-in gate, threshold, unknown value and unreachable-wins behavior in `test_wave4_ops.py`.
- Idle-reaped workers (`idle_stopped`) are NOT revived by the crash supervisor; they wait
  for queued work, the login page or a manual Start. Only real crashes of non-idle
  autostart workers are restarted.
- Multi-workspace sync (`hub/workspaces.py`) writes the cloned credentials, the paid
  session snapshot (when available) and account folder BEFORE inserting the account row;
  a credential-store/snapshot/insert failure skips that workspace, removes any partial
  folder and never leaves an orphan row (a row that could never auto-login and that a
  later scan would skip as "existing"). Failures are per workspace, so one bad sibling
  never aborts the others; a recovered retry still adds it.
- Multi-workspace accounts land on `auth.openai.com/workspace` after TOTP. One auto-login
  records every chooser entry to `auth/workspaces.json` and picks the account row's target
  workspace (`CHATGPT_WORKSPACE`: ""/"personal" = personal/normal; a chooser UUID = that
  exact entry; a missing target fails `workspace_choice_required`, never guesses a
  business/Free workspace). The `workspace-scan` step switches `_account` once per
  workspace using its exact **chooser UUID** (never the `personal` alias while switching:
  live 2026-12-18 that alias made the personal probe read Business and mis-set the source
  plan), probes each workspace's own Settings plan, restores the selected workspace and
  saves the Playwright storage state ONLY for Settings-confirmed PAID workspaces under
  `auth/workspaces/<key>.json` (0600; key = `personal` or the workspace UUID; free/unknown/
  stale snapshot files are deleted). The scan reuses one temporary page and polls for the
  plan text instead of a fixed sleep. Hub (`hub/workspaces.py`) validates the snapshot
  `_account` cookie (personal accepts its chooser UUID or `personal`; business its UUID),
  prunes non-paid snapshots, and adds one account row per **PAID** workspace (only
  `PAID_PLANS`; Free/unknown skipped) with cloned DPAPI-sealed auto-login credentials and
  its own session/worker/port, installing the snapshot as the sibling's
  `gateway/auth/session.json` before its row insert/start (no second full login). An
  existing stopped sibling without `session.json` is repaired from the snapshot; a
  running worker's session is never overwritten. Missing/invalid snapshots keep the
  targeted auto-login fallback. A Free personal workspace is never used/added (its own
  row is auto-removed while a paid Business sibling survives). Only paid workspaces
  dispatch; images are generated in normal Chat, never the Work section
  (`ninja:workspace-choose` / `ninja:workspace-scan` / `ninja:workspace-session-snapshot-v2`).
  `/auth/login` can boot as an empty shell; recover through the home page's Log in modal
  (`ninja:login-modal-fallback`).
- Only a confirmed PAID plan may dispatch: Free/Guest accounts (including accounts that
  were previously Plus and are now Free) must never generate. A plan snapshot is trusted
  only from a signed-in probe (`signed_in`; a logged-out guest entitlement is never saved);
  Settings -> Account shows the active workspace plan, which can be Plus while the personal
  entitlement reports guest. Confirmed-Free accounts are removed automatically (queued jobs
  canceled, credentials/workspace removed, job history/gallery preserved) and the owner is
  notified through `owner_notices` when no usable account remains. See `hub/plan_policy.py`,
  `hub/notices.py`, `frontend/modules/notices_ui.js` and `docs/OPERATIONS_FA.md`.
- Keep the queue state machine: `queued → running → completed | partial | failed | unknown | rate_limited | canceled`.
- A pre-send probe failure must **requeue** (`queued`, `started_at=None`), never terminally fail; nothing was submitted upstream.
- Health probes run outside the queue lock and in parallel; never do network I/O while holding `queue_guard`.
- The crash supervisor restarts autostart workers with 30/120/600/1800 s backoff, gives up after 8 attempts, and must respect `suppressed_workers` (an operator `stop_worker` must never be revived by the supervisor). Keep loop order: supervise → wake for queue → reap idle → audit stale plans → refresh health → dispatch.
- On-demand workers are the default: `idle_worker_shutdown_minutes` (default 20, 0 = always-on) stops idle browsers; the next queued job or the login page wakes them with exponential backoff (20 s → 300 s). Never reap an account with active or queued jobs.
- Orphan reclaim must only touch processes that provably belong to that account's workspace, and must kill the whole Node + Chrome tree.
- Keep the job pool at least as large as the maximum `global_max_inflight` (currently 32), and keep `min_free_memory_mb` enforced before starting a browser.
- Keep the maintenance tick after `_refresh_health()` and before dispatch: supervise → wake → reap → audit stale plans → refresh health → maintenance → dispatch.
- Maintenance may delete only derived/regenerable files (WebP previews, export ZIPs, `.incoming-*` spools, logs of **stopped** workers). Never originals, `gateway/auth/`, `auto-login.json`, the database or the audit. Audit only counts, never paths.
- A low disk (`min_free_disk_mb`) must pause **new** dispatch, keep queued jobs, and surface `disk_low`/`disk_free_mb` in `/api/health`; it must never delete data to make room.
- `POST /api/jobs/{id}/resolve` is the only reconciliation path: allowed only for `status="unknown"`, one-shot (`resolved_at` set), audited without the operator note, and it must never re-submit or rewrite status.

## Reasoning effort

- Text overlay ink is confirmed on the exact rectangle the glyphs cover (dark ink on light,
  white ink on dark; threshold 136) — never a fixed white fill: a white poster with a fixed
  white fill produced invisible text while the job reported `completed` (live 2026-12-18 job
  `4df70721`: composed vs raw differed by max 2/255 per channel, zero visible pixels). A busy
  rectangle (luminance stddev >= 35, e.g. illustration/photo behind the text) gets a 2 px
  opposite-colour outline; flat light/dark bands stay stroke-free. Keep the deterministic
  tests in `tests/test_text_overlay_contrast.py` and `tests/test_text_overlay_busy.py`.
- Every image generation must send the configured `thinking_mode` (default `high` → gateway
  `extended`) in the gateway payload. Never inherit the UI's previous tier and never treat
  effort as prompt guidance: it is a real ChatGPT web-UI control.
- Persist the gateway echo per job: `thinking_requested`, `thinking_applied`,
  `thinking_verified`, `thinking_fallback`, `thinking_mixed`. The applied tier is
  untrusted input; compare canonical tiers and treat a missing echo as unknown, never as
  success.
- A downgrade must be surfaced (job badge, 24h health counters, watchdog alert) and must
  never be retried, silently hidden, or converted into deleting/refusing a delivered
  image. `/api/health` exposes counts only.
- `thinking_effort` is a validated enum setting seeded by `THINKING_EFFORT`; unknown
  values fall back to the safe default (High), never below it.

## Reference uploads

- Validate every reference before storing it: count ≤ 10, magic bytes in {PNG, JPEG, WEBP},
  decodable, not animated, ≤ 16,777,216 pixels and within the configured per-file/total
  limits. Never trust the filename or the client's Content-Type.
- Preserve the uploaded original bytes exactly; never re-encode, resize or transcode them.
  Store them privately under `data/uploads/<uuid>/` (mode 0600) with a sha256 manifest and
  never log their contents.
- The 64 KiB JSON gate must stay for every other route; upload paths get one explicit cap
  derived from the live setting, and the route re-checks each file and the total before
  anything touches disk.
- A job references exactly one upload; `upload_id` is part of the idempotency fingerprint
  (same key + different upload → 409). A missing upload is a pre-send failure: fail the job
  with a clear error, never dispatch without the references.
- Terminal jobs delete their upload directory; `unknown` keeps it for reconciliation and
  the hourly sweep removes it after `upload_retention_hours`. The sweep must never touch an
  upload referenced by a queued/running job. Terminal cleanup must never delete gallery
  originals.
- Send references to the gateway as multipart `reference_images` only when present; the
  no-reference path stays the historical JSON request (tests and integrations patch that
  signature).
- Stream each upload to disk while hashing; never hold a whole request in memory. Reject a
  missing `Content-Length` with `411` (chunked multipart could fill the spool), and keep the
  directory at 0700/files at 0600.
- Multipart filenames must be unique per job (`<index>-<name>`); preserve the operator's
  display name only as metadata. Validate the stored `file` field in `meta.json` against the
  strict `<n>-<sha12>.<ext>` pattern before opening it.
- Keep `_patch_fast_prompt_insert` (marker `ninja:fast-prompt-insert`): it replaces the
  per-key typing path with `keyboard.insertText` when attachments must survive, and must stay
  fail-open (the upstream verification still falls back to typing). Never remove the patch or
  its idempotence marker; after an upgrade, workers must be Stop→Start-ed to receive it.
- Browser previews for references must stay bounded (96 px thumbnails); never hold ten
  decoded full-resolution images in the DOM. The uploaded File/bytes stay untouched.
- Reference downscaling is **opt-in** and client-side only (explicit `optimizeRefs` toggle,
  ≤2048 px WebP, only when the result is smaller). The server never re-encodes; with the
  toggle off the selected bytes are uploaded unchanged.
- `render_wait_sec` is a hard cap on the post-generation render wait (default 8, min 3, max
  60) passed to the gateway as `RENDER_WAIT_SEC`. It replaced a fixed 15 s sleep; the
  extraction path already polls until the image is usable, so lowering it is safe but must
  be re-verified after gateway upgrades. An adaptive DOM-readiness probe was tried and
  rejected: with backend read/canvas extraction the assistant image is not a stable
  full-size `<img>` early enough, so the probe only ever hit the cap.
- Canceling a queued job, deleting a settled/unknown job and purging an account must all
  release the job's upload workspace. Half-written `.incoming-*` workspaces are swept after
  one hour even when retention is disabled.

## Failure classification and operator tooling

- `scripts/selftest.py` is the read-only live readiness check (panel health, gateway,
  disk, paid+fresh plan per active account, connected session for online workers, no
  identity block, usable account, open owner notices, gallery API). `scripts/audit_integrity.py`
  is the read-only DB/file audit (missing gallery files, orphan job_images rows, duplicate
  ports are FAIL; historical jobs of removed accounts, unknown jobs, orphan files are WARN).
  Neither mutates state; `scripts/_panel.py` uses `trust_env=False` so localhost traffic is
  never proxied. Run both after upgrades and before/after operator cleanup.
- A gateway HTTP 5xx must be classified from its body (`error_kind`/`login_blocker`/message),
  not blanket `unknown`: page-load, login, composer-upload, validation, policy/refusal,
  explicit `generation_failed`, `tier_limit` (503: gateway exhausted its own fallback tiers for
  a quota-limited tier; nothing delivered; a whole-account cooldown would be wrong) and
  `empty_turn` (502: reasoning-only turn with no answer, already retried once in a fresh chat)
  outcomes are known failures and become `failed` with the real reason; only `timeout`,
  `server_error` and an unparseable/empty kind stay `unknown`. Never auto-retry either state.
  `tier_limit`/`empty_turn` never set a provider cooldown; the operator may resubmit with a
  lower `thinking_effort` for a tier limit. Live 2026-12-18: the ChatGPT plan usage-limit text
  was mapped to `rate_limit` (429) for High tier; the Pro tier path can return `tier_limit`.
- A plan/usage-limit text reply is a **known limit**, not `unknown`: `imageOutcomePredicate`
  (asset `hub/patches/refine_text_reply_fastfail.js`, marker `ninja:usage-limit-text-fastfail`)
  maps a NEW assistant text such as "not enough usage available" / "image generation
  limit" to the existing `limit` outcome -> gateway `rate_limit` / HTTP 429 -> Hub job
  `rate_limited` + account cooldown, with no automatic retry. Live 2026-12-18: 27s to
  `rate_limited` instead of a 240s timeout -> `unknown`. Keep upstream's
  `refusalPatterns -> 'refused'` line in the predicate
  (`ninja:refine-text-reply-preserve-refusal`; the v0.18.2-v0.21.4 refine patch had
  replaced it). `_patch_refine_text_reply_fastfail` is upgrade-aware and rewrites an old
  worker block on its next Start; never leave an installed worker on the old asset.
- `scripts/resolve_unknown.py` is the only bulk reconciliation path: read-only by default,
  mutates only with `--yes`, only for still-unresolved `unknown` jobs. It must walk every
  page of `GET /api/jobs?status=unknown&offset=...` (never a single `limit=200`): a
  2026-12-18 live backlog had 102 unresolved unknowns and the newest page held only 36.
  Resolving a job releases its reference workspace; the resolve endpoint remains one-shot
  and audited. `selftest.py` counts `unresolved_unknown` (operator action), not the total
  `unknown` status which also contains already-resolved history. `GET /api/jobs` supports
  `limit` (1..200), `offset` and a validated `status` filter; keep that pagination contract
  stable for operator tools.
- `scripts/doctor.py` must warn when an installed worker workspace lacks the
  `ninja:fast-prompt-insert` marker or when a running gateway's `RENDER_WAIT_SEC` differs from
  the `render_wait_sec` setting; warnings must not fail the doctor (exit 0). It also warns when
  the OS system drive (C: on Windows, / elsewhere) has < 4096 MB free: the Hub's data can live on
  another volume while pip/npm/vendor/Chrome temp files still fill the system drive (the
  2026-12-17 outage started with a full C:). This is a WARN, never a FAIL; `system_drive_warning`
  is a pure helper in `tests/test_doctor_system_drive.py`.
- Tests allocate worker ports from `GATEWAY_PORT_BASE` (default 41000; tests use 43000) so a
  live panel's workers cannot collide with a test run.

## File pipeline

- Preserve original bytes; previews are derived and separate. Never substitute a preview for an original download.
- Keep the budgets distinct: 64 KiB control JSON, 32 MiB upstream JSON envelope, 64 MiB per image, 24 MP preview decode cap, ZIP ≤ 10 files / 640 MiB.
- Keep atomic no-clobber publication (`os.link` after fsync) and database-rollback cleanup; acknowledge the crash gap between filesystem and SQL.
- Keep URL loopback + account-port allowlisting, no redirects, no environment proxy for local gateway traffic, and authentication on originals, previews and exports.
- Gallery pagination uses immutable `(job_id, position)` ordering — never claim it is chronological.
- `scripts/audit_gallery.py` stays read-only.

## Security

- Admin routers require the session cookie; every mutation additionally requires CSRF; `/v1/*` uses the Bearer agent key.
- `GET /api/health` stays unauthenticated and limited to counters/booleans: no paths, prompts, labels, keys or cookies (cooldowns appear only as the `accounts_cooldown` count, never as timestamps or names).
- The worker environment comes from `WORKER_ENV_ALLOWLIST` via `worker_env()` only. Never pass `dict(os.environ)` to the gateway or its browser children.
- Password and agent-key comparisons use UTF-8 bytes; non-ASCII input must yield 401/403, never HTTP 500.
- Optional auto-login credentials live per account in `data/accounts/<id>/auto-login.json`
  (mode 0600 / owner ACL), are passed to the worker only as `CHATGPT_EMAIL/PASSWORD/TOTP_SECRET`,
  are never returned by the API (status exposes `configured`/`has_totp` only) and are audited
  without secrets. Never log them or move them into the database. On Windows the file is
  **DPAPI-sealed** (current-user scope, `{"v":1,"dpapi":"…"}` via `hub/secure_store.py`),
  so a copied data dir/backup without the Windows user profile is unreadable; legacy
  plaintext files are read and migrated on read. Non-Windows hosts keep plaintext 0600
  JSON (documented host limitation). Both `accounts.read_auto_login` and
  `worker_setup._read_auto_login` decode through `secure_store`; never write a second
  decoder.
- Keep SQLite `journal_mode=WAL`, `busy_timeout=15000`, `synchronous=NORMAL` and a 15 s connect timeout.
- Control mutations persist to `control_settings`, are validated server-side and audited without secrets. `.env` is not a live control plane.

## Code layout

- Gateway runtime patches live in `hub/gateway_patches.py` as an idempotent registry
  (`PATCH_ORDER`, `PATCH_MARKERS`, `apply_worker_patches`); the injected JS itself lives in
  `hub/patches/*.js` and is loaded read-only. Doctor imports the same marker names, never a
  literal. Worker child-process lifecycle is `hub/worker_process.py`; workspace copy, env
  allowlist, launch command and display are `hub/worker_setup.py`; diagnostics/status stay
  in `hub/workers.py`, which re-exports both for the runtime/tests.
- Plan policy and owner notifications live in `hub/plan_policy.py` and
  `hub/notices.py`; their UI is `frontend/modules/notices_ui.js` + `#ownerNotice`.
- Multi-workspace scan/sync lives in `hub/workspaces.py` (parses `workspaces.json` with
  `plans.parse_settings`; saves/validates/installs paid session snapshots, adds only paid
  workspace rows and repairs an existing stopped sibling missing `session.json`;
  idempotent per e-mail+workspace, fail-open; called from `accounts.save_detected_plan`
  and before Free auto-removal). Paid snapshots live under
  `gateway/auth/workspaces/<key>.json` (0700/0600; only Settings-confirmed paid workspaces;
  Free/unknown/stale files removed). Account rows carry
  `workspace_id`/`workspace_name`/`workspace_kind`; e-mail and auto-login uniqueness is
  scoped per workspace (`accounts.workspace_key`: "" ≡ personal), because workspace
  siblings share one login e-mail by design. Never log credentials or snapshot contents.
- Credential-at-rest sealing lives in `hub/secure_store.py` (stdlib DPAPI envelope +
  pure encode/decode helpers; deterministic fake-seal tests in `tests/test_secure_store.py`,
  real DPAPI roundtrip tested on Windows). Never log credential values.
- A job's single execution lives in `hub/execution.py`; the scheduler keeps dispatch,
  health, wake/reap and supervision. Failure classification lives in `hub/gateway_errors.py`.
- Shared test scaffolding lives in `tests/conftest.py` + `tests/helpers.py` (`build_hub`,
  `auth`, `fake_gateway`, `start_mock_account`, `all_css`). Do not copy fixtures or fake
  gateway servers into individual test modules.
- The version comes from `hub/version.py` (which reads `package.json`); never add a second
  version literal.
- Operator scripts share `scripts/_panel.py` for login/CSRF/JSON. Never duplicate that
  handshake in a new script. Capacity claims come only from `scripts/capacity_report.py`
  runs recorded in `docs/MEASUREMENTS_FA.md`; soak/session evidence comes from
  `scripts/soak.py`. Never describe arithmetic from software limits as measured capacity.
  Never report soak wall time as continuous coverage: a suspended host leaves a gap;
  `soak.py --analyze CSV --interval ...` reports host-sleep gaps (`gap_s=` is also
  noted live) and `effective_hours`/coverage, which are the only honest soak numbers.
- A busy soak process does not count as user input on Windows: the host can sleep on its AC idle
  timeout and create a gap (live 2026-12-18: 310-minute gap during the 24h soak). Run
  `python scripts/keep_awake.py --hours <h> --log <file>` alongside a long soak to hold
  `ES_SYSTEM_REQUIRED|ES_CONTINUOUS` for a bounded time and clear it on exit/Ctrl+C; it needs no
  administrator rights and changes no system power setting. On Linux use
  `systemd-inhibit --what=sleep:idle -- python scripts/soak.py ...`; on macOS `caffeinate -i`.
  `soak.py --analyze` remains the source of truth: it always reports real host-sleep gaps and
  `effective_hours`/coverage. `keep_awake.py --dry-run` prints the flags without sleeping, and
  non-Windows hosts only print the POSIX hint. Tests: `tests/test_keep_awake.py`.
- Styles are `frontend/styles/base.css` + `features.css` + `command.css` (Mission Control /
  Studio Pro layer) + `craft.css` (tokens, contrast/density/motion, onboarding/tour, help,
  preferences) + `darkroom.css` (the Night Darkroom direction: warm ground, safelight
  accent, film-rebate tags, contact sheet, develop signature); `index.html` links all five
  in that order and `style.css` remains an aggregating `@import` entry point for
  compatibility. Tests read `all_css()`.
- Type is self-hosted in `frontend/fonts` (OFL): Big Shoulders Display (display), Public
  Sans (UI), IBM Plex Mono (IDs/data) and Vazirmatn (Persian fallback). No Google Fonts or
  CDN imports. `docs/design/DIRECTION.md` explains every choice and the refused defaults
  (no glows/gradients/dot grids/KPI-row hero/default-reach fonts); keep `darkroom.css`
  gradient-free and the develop signature (`frame.is-new`, `frame-develop`/`mark-stamp`)
  reduced-motion safe. `shoot.mjs`/`matrix.mjs` results live in `docs/design/CRITIQUE.md`.
- `frontend/app.js` is only the entrypoint: bootstrap/login/nav/account wiring lives in
  `modules/bootstrap.js`, generation in `modules/generate.js`, gallery/operations/jobs
  toolbars in their own modules, account dialogs in `account_login.js` /
  `resolve_dialog.js`, and each large view renderer in its own `*_view.js`. Mission Control
  lives in `command.js` + `command_model.js` (+ `job_detail.js`, `compare.js`, `lightbox.js`),
  Studio Pro in `presets.js` / `prompt_lint.js`, Phase 3 craft in `onboarding.js` /
  `onboarding_model.js` / `tour_model.js` / `help.js` / `preferences.js` / `locale.js`, and
  Phase 5 phone navigation in `mobile_nav.js` (More bottom sheet + floating Studio CTA). Do
  not grow app.js, accounts.js or views.js back into god files.
- Persian locale is a real RTL layout: `locale.js` exports `layoutDir()` and
  `setLocale`/`applyPreferences` set `document.documentElement.dir` to `rtl` (Persian) or
  `ltr` (English). Keep `darkroom.css` `html[dir="rtl"]` mirroring for the sidebar edge/nav
  marker, alerts/notices/blocked cards, bench separators, tables, Job drawer, toast, frame
  corners and the mobile CTA, and keep `unicode-bidi: plaintext` / `<bdi>` isolation on
  mixed English + Persian metadata so numbers and punctuation do not jump. Persian digits
  in data columns need the Vazirmatn fallback in `--font-mono`. Tests pin this in
  `frontend.test.mjs` (`layoutDir`, mobile/RTL contract), `test_wave3_frontend.py`, and
  `browser_smoke.mjs` (dir + mirrored borders/table, More sheet, CTA).
- On phones (<=800px) the bottom bar is exactly six items — Overview, Accounts, Image
  Studio, Jobs, Gallery, More. Analytics/Operations/Settings live in `#moreSheet` with
  Search/Help/Tour tools; `#navMore` carries `aria-expanded`/`aria-current`; the floating
  `#mobileStudioCta` shows on every view except Studio. Close the More sheet in the capture
  phase before a `[data-view]` click starts a View Transition, and keep desktop nav intact.
- `tests/vendor/axe.min.js` (axe-core 4.10.3, MPL-2.0, license alongside) is test-only: never
  reference it from `frontend/`. `tests/browser_smoke.mjs` injects it and fails on any
  serious/critical WCAG 2 A/AA violation across the 8 views plus Help, palette and the job
  drawer; it also covers RTL, the mobile More sheet and the floating CTA; keep the audit
  green when touching markup.
- `.github/workflows/ci.yml` runs static checks (ruff real errors, strict mypy for the pure
  modules in `pyproject.toml`, compile, JS syntax, node tests, icons, seal, offline test
  subset), the full suite with a coverage gate, a pip-audit of the runtime lock, and a
  headless browser smoke (8 views, zero exceptions, screenshot artifact) — all required.
  The browser job seeds a fresh panel through the real plan gate: `scripts/fake_gateway.py`
  answers `/login/plan` + `/login/settings` as a signed-in Plus member (workspace personal),
  and `scripts/seed_demo.py` sets `email_label=demo@example.test`, calls
  `GET /api/accounts/{id}/plan`, asserts `plan_status == "paid"` before generating. Keep
  those fake payloads in sync with `plans.parse_entitlement` / `parse_settings`.
  Reproducible installs use hash-pinned `requirements.lock` / `requirements-dev.lock`.

## Frontend and preview

- `frontend/` is native ES modules; the only entry point is `/static/app.js`. Keep `app.py` a thin ASGI entrypoint and compose routes explicitly in `hub/factory.py`.
- Pin the JavaScript MIME mapping in `hub/factory.py`; on some Windows hosts `.js` maps to `text/plain` and the dashboard never boots without it.
- `preview/demo.js` must never be loaded by the real FastAPI page. Sample data must be identifiable and never written to the live database.
- Icons come from the bundled Lucide sprite `frontend/icons/sprite.svg` (ISC, generated by `scripts/build_icons.py`). No CDN URLs, no Unicode glyph fallbacks and no hand-authored SVG artwork; keep `python scripts/build_icons.py --check` green and reference icons through `uiIcon()` / `<use href="/static/icons/sprite.svg#lc-NAME">`.
- Keep `preview/dist` byte-identical to `frontend/` (rebuild with `python preview/build.py`); `scripts/serve_preview.py` serves it with correct MIME types.
- Browser QA at 1440 and 390 CSS px must identify sample data; never describe the preview as a real provider integration.

## Linux deployment

- The browser stays **headed** (never set `HEADLESS=true`); each worker gets its own Xvfb via `worker_command()` / `display_mode()`. Never share one display between accounts.
- Keep `deploy/install_linux.sh` and `deploy/ninja-image-hub.service` in sync (single process, `--workers 1`, loopback bind, SSH tunnel for access).
- Keep `docs/LOGIN_FA.md` (three login methods, step by step) and `docs/DEPLOY_LINUX_FA.md` accurate; the remote-login flow is **Open ChatGPT → sign in → Save Session**.
- `deploy/ninja-backup.*` and `deploy/ninja-watch.service` are the operational timers; keep their paths, `.env` usage and the verified-backup `ExecStartPost` in sync with the scripts.
- `scripts/capacity_report.py` is the only accepted way to claim throughput; never turn its read-only snapshot into a performance claim, and never call mock-gateway tests real provider capacity.

## Required checks

```bash
python -m pytest -q          # 557 passed, 2 skipped (local Windows)
# Linux CI: 558 passed, 1 skipped (the Windows-only DPAPI roundtrip test is skipped there;
# local Windows skips are the symlink and POSIX file-mode tests)
node --test tests/frontend.test.mjs
node --check frontend/app.js # plus all frontend modules and preview/demo.js
python scripts/doctor.py     # exit 0 = ready
```

Unit and integration tests use mock gateways and synthetic images. They must never be described as verified ChatGPT Plus behaviour. An implementation change is not complete without updating the relevant doc and adding a negative test for the behaviour that used to fail.

## Repository hygiene

- `vendor/` is ignored but its provenance is recorded locally: `vendor/PINNED_COMMIT.txt`
  (upstream tag + commit, e.g. v2.16.11 = 40dca726992f3d2d91cef175620e4c4c52f3a63f). Keep
  the checkout pristine for that revision: deliberate behavior changes live in
  `hub/gateway_patches.py` / `hub/patches/`, never as ad-hoc vendor edits (a v0.20 host
  edit was retired when the vendor was reinstalled pristine on 2026-12-18). Reinstall
  with `scripts/prepare_gateway.py`, which defaults to the pinned tag + verified commit
  (tarball fallback by commit; a mismatched commit aborts) and resolves Windows
  `npm`/`npx` via `which`; `--revision`/`GATEWAY_REVISION` is only for a deliberate
  upgrade after the patch tests pass. `python scripts/doctor.py` must report the gateway
  revision (only the host RAM budget may remain a warning). `data/` lives on the data
  volume: never collect it with pytest (`testpaths` enforced in `pyproject.toml`) and
  keep the system drive free (the 2026-12-17 outage/removed-vendor incident started
  with a full C:).
- No historical versioned documents, no sample databases, no fake statistics, no secrets in the tree (`.env`, `data/`, `vendor/` are ignored).
- `MANIFEST_SHA256.json` is a release seal regenerated by the release owner after the tree is final; it excludes `.env`, `data/`, `vendor/` and `backups/`. Use `python scripts/seal_manifest.py` (and `--check`), never a raw byte hash: text files are normalised CRLF→LF so Linux and Windows clones verify identically.
