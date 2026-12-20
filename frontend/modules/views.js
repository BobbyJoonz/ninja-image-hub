import { qwenCard, profileLabel } from "./qwen_account.js";
import { S } from "./state.js";
import { uiIcon } from "./dom.js";
import {
  $,
  esc,
  trunc,
  compact,
  fmtSec,
  relativeMinutes,
  relativeTime,
  fmtWhen,
  setCounter,
} from "./dom.js";
import { filterJobs } from "./jobs.js";
import { chartHasData, renderAnalytics } from "./analytics_view.js";
import { renderOperations } from "./operations_view.js";
import { renderLatest } from "./latest_view.js";
import { renderOwnerNotices } from "./notices_ui.js";

export { chartHasData, renderAnalytics, renderOperations, renderLatest };

export { filterJobs } from "./jobs.js";

export const IDENTITY_BLOCKED_STATES = ["mismatch", "workspace_changed"];

export function identityBlocked(a) {
  return Boolean(a) && IDENTITY_BLOCKED_STATES.includes(a.identity_state);
}

/** dispatch_enabled is an integer 0/1 from the API; never compare it to false. */
export function dispatchEnabled(a) {
  if (!a || a.dispatch_enabled === undefined || a.dispatch_enabled === null)
    return true;
  return Boolean(Number(a.dispatch_enabled));
}

function cooldownActive(a) {
  if (!a || !a.cooldown_until) return false;
  const until = new Date(a.cooldown_until);
  return !Number.isNaN(until.getTime()) && until.getTime() > Date.now();
}

function cooldownLabel(a) {
  if (!a || !a.cooldown_until) return "";
  const until = new Date(a.cooldown_until);
  if (Number.isNaN(until.getTime())) return String(a.cooldown_until);
  return until.toLocaleString();
}

function blockedIdentityTitle(a) {
  const state = String(a.identity_state || "unknown").replace("_", " ");
  const detected = a.identity_email
    ? `signed in as ${a.identity_email}`
    : "no signed-in e-mail detected yet";
  const expected = a.email_label ? `; expected ${a.email_label}` : "";
  return `Identity blocked (${state}): ${detected}${expected}. Confirm the right account in Details.`;
}

function pickDefaultAccount(active) {
  const usable = (a) => !identityBlocked(a) && dispatchEnabled(a);
  return (
    active.find(
      (a) =>
        a.runtime === "online" && a.session === "connected" && usable(a),
    ) ||
    active.find((a) => a.runtime === "online" && usable(a)) ||
    active.find((a) => a.runtime === "starting" && usable(a)) ||
    active.find((a) => a.runtime === "online" && a.session === "connected") ||
    active.find((a) => a.runtime === "online") ||
    active.find((a) => a.runtime === "starting") ||
    active.find(usable) ||
    active[0]
  );
}

function renderGenAccountHint(a) {
  const hint = $("genAccountHint");
  if (!hint) return;
  if (!a) {
    hint.hidden = true;
    hint.textContent = "";
    return;
  }
  if (identityBlocked(a)) {
    hint.hidden = false;
    hint.textContent = `Heads-up: “${a.name}” is blocked by an identity mismatch. Jobs stay queued until you confirm this is the right account in Details.`;
    return;
  }
  if (!dispatchEnabled(a)) {
    hint.hidden = false;
    hint.textContent = `Heads-up: “${a.name}” has queue dispatch paused. New jobs stay queued until you resume the queue.`;
    return;
  }
  hint.hidden = true;
  hint.textContent = "";
}

export function renderAll() {
  const active = S.accounts.filter((a) => !a.archived_at),
    archived = S.accounts.filter((a) => a.archived_at);
  const profile = S.overview.qwen;
  const webCard = qwenCard(profile);
  const count = active.length + Number(Boolean(webCard));
  $("navAccountCount").textContent = count;
  $("accountCount").textContent = count;
  if ($("qwenSummary")) {
    $("qwenSummary").textContent = profile
      ? profileLabel(profile) + (webCard ? " · Listed in Active accounts" : " · Private VPS browser")
      : "Open the private server browser to sign in at chat.qwen.ai.";
    $("qwenCheck").hidden = !profile;
    $("qwenCheck").disabled = Boolean(profile?.checking);
    $("qwenOpen").textContent = profile?.status === "session_ready" ? "Open Qwen on VPS →" : "Sign in to Qwen on VPS →";
  }
  $("archivedCount").textContent = archived.length;
  setCounter($("statAccounts"), count);
  setCounter($("statComplete"), S.overview.completed || 0);
  setCounter($("statJobs"), S.overview.jobs || 0);
  setCounter($("statActive"), S.overview.active || 0);
  const needs = [
    Number(S.health?.unresolved_unknown || 0),
    Number(S.health?.accounts_identity_blocked || 0),
    S.health?.disk_low ? 1 : 0,
    S.health?.dispatch_paused ? 1 : 0,
  ].reduce((sum, n) => sum + n, 0);
  setCounter($("benchWaiting"), Number(S.queue?.queued || 0));
  setCounter($("benchNeeds"), needs);
  $("runtimeBadge").textContent = S.settings.gateway_installed
    ? "● Gateway runtime installed"
    : "● Gateway runtime missing";
  $("runtimeBadge").style.color = S.settings.gateway_installed
    ? "#9cecba"
    : "#e4b977";
  $("runtimeNotice").textContent = S.settings.gateway_installed
    ? ""
    : "The image gateway is not installed yet. You can still explore the panel and add accounts. Run the one-time gateway preparation command in Settings before using Login or Generate.";
  renderOwnerNotices();
    const queuedByAccount = {};
  for (const job of S.jobs || []) {
    if (job.status === "queued")
      queuedByAccount[job.account_id] =
        (queuedByAccount[job.account_id] || 0) + 1;
  }
  const withWeb = items => (items.length || !webCard ? accountCards(items, false, queuedByAccount) : "") + webCard;
  $("overviewAccounts").innerHTML = withWeb(active.slice(0, webCard ? 3 : 4));
  $("accountList").innerHTML = withWeb(active);
  $("archivedList").innerHTML = accountCards(archived, true, queuedByAccount);
  $("archivedList").hidden = !$("showArchived").checked;
  const select = $("genAccount");
  const selected = select.value;
  select.innerHTML =
    '<option value="">Select an account</option>' +
    active
      .map(
        (a) =>
          `<option value="${a.id}">${esc(a.name)} (${esc(a.session)})</option>`,
      )
      .join("");
  let current = active.find((a) => a.id === selected) || null;
  if (!current && active.length) {
    // Convenience: prefer an online (then starting) account that can actually dispatch.
    // account_status reports online/starting/stopped/archived, never "running".
    current = pickDefaultAccount(active);
    select.value = current.id;
  } else if (current) {
    select.value = current.id;
  }
  renderGenAccountHint(current);
  select.onchange = () => {
    const picked = active.find((a) => a.id === select.value) || null;
    renderGenAccountHint(picked);
  };
  const uploadCaps = S.settings.upload_limits;
  if (uploadCaps && $("fileLimits"))
    $("fileLimits").textContent =
      `PNG · JPEG · WebP · up to ${uploadCaps.max_files} images · ` +
      `${uploadCaps.max_file_mb} MiB each · ${uploadCaps.max_total_mb} MiB total`;
  if ($("queueNotice")) {
    const stuck = Number(S.health?.queued_stuck || 0);
    $("queueNotice").textContent =
      `Queue: ${S.queue.queued || 0} waiting${stuck ? ` (${stuck} blocked on account state)` : ""} · ${S.queue.running || 0}/${S.queue.max_global_inflight || "?"} dispatched · ${S.queue.completed || 0} completed · ${S.queue.partial || 0} partial · ${S.queue.unknown || 0} unknown. Account cooldowns and provider quotas are respected.`;
  }
  if (S.settings.max_batch_images) {
    const sel = $("genCount");
    [...sel.options].forEach(
      (o) => (o.disabled = Number(o.value) > S.settings.max_batch_images),
    );
    if (Number(sel.value) > S.settings.max_batch_images)
      sel.value = String(S.settings.max_batch_images);
  }
  renderJobs();
  renderSettings();
  renderLatest();
  renderAnalytics();
  renderOperations();
}

function qualityBadge(j) {
  if (j.quality_score == null) return "";
  const score = Number(j.quality_score);
  const tone = score >= 8 ? "good" : score >= 6 ? "warn" : "bad";
  const refined =
    j.quality_meta && String(j.quality_meta).includes('"refined": true')
      ? " · fixed"
      : "";
  return `<span class="chip ${tone}" title="Quality gate score">Q ${score}/10${refined}</span>`;
}

export function accountCards(arr, archived = false, queuedByAccount = {}) {
  if (!arr.length)
    return archived
      ? '<div class="empty"><p>No archived accounts.</p></div>'
      : `<div class="empty"><h2>No active accounts yet</h2><p>Add an account to create an isolated browser workspace.</p><button class="btn primary" data-action="add">${uiIcon("plus")} Add account</button></div>`;
  return arr
    .map((a) => {
      const p = a.plan || null;
      const planText = p
        ? `${String(p.label || p.plan || "unknown").toUpperCase()}${
            p.is_free ? " · no subscription" : ""
          }${p.days_left != null ? ` · ${p.days_left}d left` : ""}`
        : "— not detected yet";
      const planTone = p ? (p.is_free ? "warn" : "good") : "muted";
      const project = projectLabel(a.project_url);
      const blocked = identityBlocked(a);
      const canDispatch = dispatchEnabled(a);
      const dispatchFact = blocked
        ? '<span class="chip warn">blocked by identity</span>'
        : canDispatch
          ? "dispatching"
          : "paused";
      const queued = Number(queuedByAccount[a.id] || 0);
      const cooldownChip = cooldownActive(a)
        ? `<span class="chip warn" title="Cooldown until ${esc(cooldownLabel(a))}">cooldown</span>`
        : "";
      const blockedChip = blocked
        ? `<span class="chip bad" title="${esc(blockedIdentityTitle(a))}">${uiIcon("alert")} identity blocked</span>`
        : "";
      const queuedNote = queued
        ? `<div class="account-queued-note">${uiIcon("hourglass")} ${queued} queued${blocked ? " — waiting on this account" : ""}</div>`
        : "";
      const buttons = archived
        ? `<button class="small-action accent" data-action="restore" data-id="${a.id}">${uiIcon("restore")} Restore</button><button class="small-action danger" data-action="purge" data-id="${a.id}">${uiIcon("trash")} Delete forever</button>`
        : `<button class="small-action primary-soft" data-action="details" data-id="${a.id}">${uiIcon("logs")} Details</button><button class="small-action" data-action="edit" data-id="${a.id}">${uiIcon("pencil")} Edit</button>${
            a.runtime === "stopped"
              ? `<button class="small-action accent" data-action="start" data-id="${a.id}">${uiIcon("play")} Start</button>`
              : `<button class="small-action" data-action="stop" data-id="${a.id}">${uiIcon("stop")} Stop</button>`
          }<button class="small-action accent" data-action="login" data-id="${a.id}">${uiIcon("login")} Login</button><details class="action-menu"><summary aria-label="More actions for ${esc(a.name)}" title="More actions">${uiIcon("more")}</summary><div class="action-menu-list"><button class="small-action" data-action="${canDispatch ? "pause-dispatch" : "resume-dispatch"}" data-id="${a.id}">${canDispatch ? uiIcon("pause") + " Pause queue" : uiIcon("play") + " Resume queue"}</button>${
            queued
              ? `<button class="small-action danger" data-action="cancel-queued" data-id="${a.id}">${uiIcon("x")} Cancel ${queued} queued</button>`
              : ""
          }<button class="small-action" data-action="logs" data-id="${a.id}">${uiIcon("logs")} Logs</button><button class="small-action danger" data-action="archive" data-id="${a.id}">${uiIcon("archive")} Archive</button></div></details>`;
      return `<article class="account-card${blocked ? " is-blocked" : ""}" data-account="${a.id}" data-blocked="${blocked ? esc(a.identity_state || "blocked") : ""}">
        <div class="account-top">
          <div class="account-icon">${uiIcon("account")}</div>
          <div class="identity">
            <div class="account-name">${esc(a.name)}</div>
            <div class="account-email">${esc(a.email_label || "No email label")}</div>
          </div>
          <div class="account-pill"><span class="pill ${esc(a.runtime)}">● ${esc(a.runtime)}</span><span class="pill ${esc(a.session)}">${esc(a.session)}</span>${cooldownChip}${blockedChip}</div>
        </div>
        <dl class="account-facts">
          <div class="account-fact"><dt>Plan</dt><dd><span class="chip ${planTone}">${esc(planText)}</span></dd></div>
          <div class="account-fact"><dt>Parallel</dt><dd>${a.parallel_limit || 1} job(s) · ${dispatchFact}${queuedNote}</dd></div>
          <div class="account-fact"><dt>Project</dt><dd>${esc(project)}</dd></div>
          <div class="account-fact"><dt>Login</dt><dd>${a.auto_login_configured ? "Auto-login saved" : "Manual / remote"}${a.session_blocker ? ` · <span class="chip warn">${esc(a.session_blocker)}</span>` : ""}</dd></div>
          <div class="account-fact"><dt>Identity</dt><dd>${identityChip(a)}${a.identity_email && a.identity_email !== a.email_label ? ` <span class="fine-print">detected: ${esc(a.identity_email)}</span>` : ""}</dd></div>
        </dl>
        <div class="account-buttons">${buttons}</div>
      </article>`;
    })
    .join("");
}

function identityChip(a) {
  const state = a.identity_state || "unknown";
  if (identityBlocked(a))
    return `<span class="chip warn" title="${esc(blockedIdentityTitle(a))}">identity blocked</span>`;
  if (state === "verified" || state === "confirmed")
    return `<span class="chip good">${state}${a.identity_email ? ` · ${esc(a.identity_email)}` : ""}</span>`;
  if (a.identity_email) {
    // A detected e-mail with state "unknown" means there was no expected address to
    // compare against (or the check never ran) — do not claim it was never checked.
    const hint = a.email_label
      ? `detected ${a.identity_email}; expected ${a.email_label}`
      : "No expected e-mail set: add an e-mail label or auto-login e-mail to verify identity.";
    return `<span class="chip muted" title="${esc(hint)}">not verified · ${esc(a.identity_email)}</span>`;
  }
  return '<span class="chip muted">not checked yet</span>';
}

function projectLabel(url) {
  if (!url) return "— (normal chat list)";
  try {
    const parts = new URL(url).pathname.split("/").filter(Boolean);
    const slug = parts[parts.length - 2] || "";
    const name = slug.replace(/^g-p-[a-z0-9]+-?/i, "").replace(/-/g, " ").trim();
    if (name) return name;
    const id = slug.replace(/^g-p-/i, "").slice(0, 8);
    return id ? `ChatGPT project · ${id}` : "ChatGPT project";
  } catch {
    return "ChatGPT project";
  }
}

export { projectLabel };

export function statusPill(v) {
  return `<span class="pill ${esc(v)}">${esc(v)}</span>`;
}

const EFFORT_LABELS = {
  high: "High",
  extra_high: "Extra High",
  medium: "Medium",
  instant: "Instant",
  pro: "Pro",
};

function effortBadge(j) {
  if (!j.thinking_requested) return "";
  const want = EFFORT_LABELS[j.thinking_requested] || j.thinking_requested;
  const got = EFFORT_LABELS[j.thinking_applied] || j.thinking_applied || "unknown";
  const downgraded =
    j.thinking_mixed === 1 ||
    (j.thinking_applied && j.thinking_applied !== j.thinking_requested) ||
    j.thinking_verified === 0;
  const verified = j.thinking_verified === 1 && !downgraded;
  const label = j.thinking_mixed
    ? `${want} · mixed`
    : j.thinking_applied && j.thinking_applied !== j.thinking_requested
      ? `${want} → ${got}`
      : verified
        ? `${want} ✓`
        : `${want} ?`;
  const detail = `Requested ${want}; applied ${got}; verified ${
    j.thinking_verified === 1
      ? "yes"
      : j.thinking_verified === 0
        ? "no"
        : "unknown"
  }${j.thinking_fallback ? `; fallback ${j.thinking_fallback}` : ""}`;
  return `<span class="effort-badge ${downgraded ? "warn" : verified ? "ok" : "unknown"}" title="${esc(detail)}" aria-label="${esc(detail)}">${uiIcon("sparkles")} ${esc(label)}</span>`;
}

export function renderJobs() {
  const map = Object.fromEntries(S.accounts.map((a) => [a.id, a.name]));
  const all = S.jobs || [];
  const filtered = filterJobs(all, S.jobsFilter, S.jobQuery, map);
  const count = $("jobCount");
  if (count)
    count.textContent = all.length
      ? `${filtered.length} of ${all.length} jobs`
      : "0 jobs";
  $("jobsTable").innerHTML = filtered.length
    ? filtered
        .map((j) => {
          const resolved = Boolean(j.resolution);
          const resolutionLabel = resolved
            ? String(j.resolution).replaceAll("_", " ")
            : "";
          const action =
            j.status === "unknown" && !resolved
              ? `<button class="small-action accent" data-action="resolve-job" data-id="${j.id}">${uiIcon("sparkles")} Resolve</button>`
              : j.status === "queued"
                ? `<button class="small-action danger" data-action="delete-job" data-id="${j.id}">Cancel</button>`
                : j.status !== "running"
                  ? `<button class="small-action" data-action="delete-job" data-id="${j.id}">Delete</button>`
                  : "";
          const resolution = resolved
            ? `<span class="job-resolution">resolved · <strong>${esc(resolutionLabel)}</strong>${
                j.resolved_at
                  ? " · " + esc(fmtWhen(j.resolved_at))
                  : ""
              }</span>`
            : "";
          const queueReason =
            j.status === "queued"
              ? `<div class="queue-reason" data-reason="${esc(j.queue_reason || "waiting")}" title="${esc(j.queue_reason_text || j.queue_reason || "Queued; reason not reported")}">${uiIcon("hourglass")} <span class="fine-print">${esc(j.queue_message || j.queue_reason_text || j.queue_reason || "waiting for dispatch")}</span></div>`
              : "";
          const output = j.image_url
            ? `<a href="${esc(j.image_url)}" target="_blank" rel="noopener">${uiIcon("external")} View ${j.image_count || 1} image(s)</a>`
            : `<span class="job-out-error" title="${esc(j.error || "—")}">${esc(trunc(j.error || "—", 60))}</span>`;
          const effort = effortBadge(j);
          const quality = qualityBadge(j);
          const badgeRow =
            effort || quality
              ? `<div class="status-badges">${effort}${quality}</div>`
              : "";
          return `<tr class="job-row" data-job-id="${esc(j.id)}" tabindex="0" aria-label="Open job ${esc(j.id.slice(0, 8))} details">
            <td data-label="JOB / PROMPT"><div class="job-prompt" title="${esc(j.prompt)}">${esc(trunc(j.prompt, 90))}</div><div class="job-id">${esc(j.id.slice(0, 8))}${j.reference_count ? " · " + j.reference_count + " ref image(s)" : ""}${j.text_overlay ? " · guaranteed text" : ""}</div></td>
            <td data-label="ACCOUNT">${esc(map[j.account_id] || "Deleted account")}</td>
            <td data-label="STATUS"><div class="status-stack">${statusPill(j.status)}${queueReason}<div class="job-id">${j.image_count || 0}/${j.n || 1} images</div>${badgeRow}${resolution}</div></td>
            <td data-label="CREATED"><span title="${esc(fmtWhen(j.created_at))}">${esc(relativeTime(j.created_at))}</span><span class="job-time">${esc(fmtWhen(j.created_at))}</span></td>
            <td data-label="OUTPUT">${output}</td>
            <td data-label="ACTION"><div class="job-actions">${action}<button type="button" class="small-action" data-ux-action="open-job" data-job-id="${esc(j.id)}" aria-label="Open details for job ${esc(j.id.slice(0, 8))}">${uiIcon("external")} Details</button></div></td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="6" class="jobs-empty">${
        all.length
          ? "No jobs match this filter or search."
          : "No jobs yet. Open Image Studio to create one."
      }</td></tr>`;
}

export function renderGallery() {
  const items = S.gallery;
  $("galleryGrid").innerHTML = items.length
    ? items
        .map((im) => {
          const full = `/api/images/${encodeURIComponent(im.job_id)}/${encodeURIComponent(im.position)}`;
          const title = trunc(im.prompt, 80);
          return `<article class="gallery-item" data-job-id="${esc(im.job_id)}" data-position="${esc(im.position)}">
            <a href="${esc(im.url)}" target="_blank" rel="noopener" data-ux-action="open-lightbox" data-url="${esc(full)}" data-download="${esc(full)}?download=true" data-title="${esc(title)}" data-caption="${esc(`${im.image_width} × ${im.image_height} · ${im.image_format} · ${(im.image_bytes / 1048576).toFixed(2)} MiB`)}"><img alt="${esc(title)}" src="${esc(im.preview_url || im.url)}" loading="lazy" decoding="async" width="640" height="480"></a>
            <div class="gallery-meta">
              <div class="asset-kicker">ORIGINAL · ${esc(im.image_format)} <span>#${esc(im.position + 1)}</span></div>
              <h2 title="${esc(im.prompt)}">${esc(trunc(im.prompt, 100))}</h2>
              <p>${im.image_width} × ${im.image_height} · ${(im.image_bytes / 1048576).toFixed(2)} MiB</p>
              <div class="asset-actions gallery-actions">
                <a class="text-button" href="${esc(im.url)}?download=true">${uiIcon("download")} Download original</a>
                <a class="text-button" href="/api/exports/jobs/${esc(im.job_id)}.zip">${uiIcon("zip")} Job ZIP</a>
                <button type="button" class="text-button" data-ux-action="use-reference" data-job-id="${esc(im.job_id)}" data-position="${esc(im.position)}">${uiIcon("image")} Use as reference</button>
                <button type="button" class="text-button" data-ux-action="open-job" data-job-id="${esc(im.job_id)}">${uiIcon("jobs")} Open job</button>
              </div>
            </div>
          </article>`;
        })
        .join("")
    : '<div class="empty"><h2>Your private image archive</h2><p>Original files and their metadata will appear here after a job finishes.</p><button class="btn secondary" data-go="studio">Create your first image</button></div>';
  $("galleryMore").hidden = !S.galleryCursor;
  $("galleryCount").textContent = items.length + " images loaded";
}

export function renderSettings() {
  const s = S.settings;
  const rows = [
    ["Gateway runtime", s.gateway_installed ? "Installed" : "Not installed"],
    ["Max live workers", s.max_running_accounts],
    [
      "Worker policy",
      s.worker_policy ||
        (Number(s.idle_worker_shutdown_minutes) > 0 ? "on-demand" : "always-on"),
    ],
    ["Idle shutdown", s.idle_worker_shutdown_minutes + " min"],
    ["Database", s.database_type],
    ["Agent API", s.agent_api_enabled ? "Enabled" : "Not configured"],
    ["Secure cookies", s.cookie_secure ? "HTTPS only" : "Local HTTP only"],
    ["Gateway source", "stufently/gpt-web-gateway"],
    ["Data directory", s.data_path],
    [
      "Disk free",
      (s.disk_free_mb == null ? "unknown" : compact(s.disk_free_mb) + " MB") +
        (s.disk_low ? " · LOW (dispatch paused)" : ""),
    ],
    ["Preview retention", s.preview_retention_days + " days"],
    ["Export retention", s.export_retention_hours + " hours"],
    ["Worker log limit", s.worker_log_max_mb + " MB"],
    ["Render wait cap", (s.render_wait_sec ?? 15) + " s"],
    [
      "Image effort",
      (s.thinking_effort_label || s.thinking_effort || "High") +
        (s.effort_below_requested_24h
          ? " · " + s.effort_below_requested_24h + " fallback(s) in 24h"
          : ""),
    ],
    [
      "Reference uploads",
      s.upload_limits
        ? `${s.upload_limits.max_files} files · ${s.upload_limits.max_file_mb} MiB each · ${s.upload_limits.max_total_mb} MiB total`
        : "10 files",
    ],
    [
      "Upload workspace",
      s.upload_usage
        ? `${s.upload_usage.count} upload(s) · ${(s.upload_usage.bytes / 1048576).toFixed(1)} MiB`
        : "—",
    ],
  ];
  $("settingsList").innerHTML = rows
    .map(
      ([k, v]) =>
        `<div class="setting-item"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`,
    )
    .join("");
}

export { fmtSec, relativeMinutes, fmtWhen };
