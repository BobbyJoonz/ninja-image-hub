// Mission Control runtime: alerts, queue rail/explainer, activity feed, live SSE stream,
// command palette, and delegated UX actions (open job, copy/use prompt, regenerate,
// use-as-reference, verify identity, dispatch pause).
import { S } from "./state.js";
import {
  $,
  esc,
  trunc,
  uiIcon,
  toast,
  copyText,
  uniqueId,
  relativeTime,
} from "./dom.js";
import { api } from "./api.js";
import { switchView, refreshData } from "./controller.js";
import {
  deriveAlerts,
  queueSummary,
  paletteEntries,
  filterPaletteEntries,
  REASONS,
} from "./command_model.js";
import { openJobDetail, currentJob } from "./job_detail.js";
import { openLightbox } from "./lightbox.js";
import { openAccountDetails, onAccountAction } from "./accounts.js";
import { applyOptions, openPresetDialog, applyPreset } from "./presets.js";
import { addReferenceFromImage } from "./studio.js";
import { renderJobs } from "./views.js";
import { startTour, showChecklist } from "./onboarding.js";
import { openHelp } from "./help.js";

let liveSource = null;
let reconnectTimer = null;
let refreshTimer = null;
let paletteState = { entries: [], filtered: [], index: 0, open: false };

function accountName(id) {
  return (S.accounts.find((a) => a.id === id) || {}).name || "account";
}

function setLiveBadge(state) {
  S.live = state;
  const badge = $("liveBadge");
  if (!badge) return;
  badge.dataset.live = state;
  const label = badge.querySelector(".live-text");
  if (label)
    label.textContent =
      state === "live" ? "LIVE" : state === "polling" ? "POLLING" : "OFFLINE";
  badge.title =
    state === "live"
      ? "Live updates via server-sent events"
      : state === "polling"
        ? "Live stream unavailable — polling every 7.5 seconds"
        : "Not connected";
}

function scheduleRefresh() {
  if (refreshTimer) return;
  refreshTimer = setTimeout(() => {
    refreshTimer = null;
    refreshData().catch(() => {});
  }, 160);
}

function stopLive() {
  if (liveSource) {
    liveSource.close();
    liveSource = null;
  }
  clearTimeout(reconnectTimer);
  reconnectTimer = null;
  clearTimeout(refreshTimer);
  refreshTimer = null;
  setLiveBadge("off");
}

function startLive() {
  if (typeof EventSource !== "function" || !S.csrf) {
    setLiveBadge("polling");
    return;
  }
  if (liveSource) liveSource.close();
  setLiveBadge("polling");
  const source = new EventSource("/api/events");
  liveSource = source;
  source.addEventListener("open", () => {
    if (liveSource === source) setLiveBadge("live");
  });
  source.addEventListener("revision", () => {
    if (liveSource !== source) return;
    setLiveBadge("live");
    scheduleRefresh();
  });
  source.addEventListener("error", () => {
    if (liveSource !== source) return;
    setLiveBadge("polling");
    if (source.readyState === 2) {
      source.close();
      if (liveSource === source) liveSource = null;
      clearTimeout(reconnectTimer);
      reconnectTimer = setTimeout(() => {
        if (S.csrf && !$("app").hidden) startLive();
      }, 12000);
    }
  });
}

// ---------------------------------------------------------------- alerts

function actionButton(action) {
  const label = esc(action.label);
  if (action.kind === "go")
    return `<button type="button" class="small-action" data-go="${esc(action.value)}">${label}</button>`;
  if (action.kind === "action")
    return `<button type="button" class="small-action accent" data-action="${esc(action.value)}" data-id="${esc(action.id || "")}">${label}</button>`;
  return `<button type="button" class="small-action accent" data-ux-action="${esc(action.value)}" data-id="${esc(action.id || "")}">${label}</button>`;
}

function alertsHtml(alerts) {
  return alerts
    .map(
      (alert) => `<div class="alert ${esc(alert.tone)}" role="${alert.tone === "bad" ? "alert" : "status"}">
        <span class="alert-icon">${uiIcon(alert.icon || "alert")}</span>
        <div class="alert-text"><strong>${esc(alert.title)}</strong><span>${esc(alert.detail)}</span></div>
        <div class="alert-actions">${(alert.actions || []).map(actionButton).join("")}</div>
      </div>`,
    )
    .join("");
}

function renderAlertRail() {
  const alerts = deriveAlerts({
    health: S.health || {},
    accounts: S.accounts || [],
    jobs: S.jobs || [],
    now: Date.now(),
  });
  const html = alertsHtml(alerts);
  for (const id of ["missionAlerts", "accountsAlerts"]) {
    const rail = $(id);
    if (rail) rail.innerHTML = html;
  }
}

// ---------------------------------------------------------------- queue rail + explainer

function renderQueueRail(summary) {
  const rail = $("queueRail");
  if (!rail) return;
  const queued = (S.jobs || []).filter((j) => j.status === "queued");
  const shown = queued.slice(0, 12);
  const pips = shown
    .map(
      (job, i) =>
        `<button type="button" class="queue-pip" data-ux-action="open-job" data-job-id="${esc(job.id)}"
          data-reason="${esc(job.queue_reason || "waiting")}"
          title="${esc(`${trunc(job.prompt, 70)} — ${job.queue_message || job.queue_reason_text || REASONS[job.queue_reason]?.label || "queued"}`)}"
          aria-label="Open queued job ${esc(job.id.slice(0, 8))}">
          <span class="qp-no">${String(i + 1).padStart(2, "0")}</span>
          <span class="qp-main"><b class="qp-text">${esc(trunc(job.prompt, 46))}</b><small class="qp-why">${esc(accountName(job.account_id))} · ${esc(job.queue_message || job.queue_reason_text || REASONS[job.queue_reason]?.label || "queued")}</small></span>
        </button>`,
    )
    .join("");
  const more =
    queued.length > shown.length
      ? `<span class="queue-pips-empty">+${queued.length - shown.length} more</span>`
      : "";
  const running = Number(S.queue?.running || 0);
  const slots = Number(S.queue?.max_global_inflight || S.control?.config?.global_max_inflight || 0);
  rail.innerHTML = `
    <div class="queue-rail-label"><span class="live-dot" aria-hidden="true"></span> Waiting <b>${queued.length}</b></div>
    <div class="queue-pips" role="group" aria-label="Queued jobs">
      ${
        queued.length
          ? pips + more
          : '<span class="queue-pips-empty">Nothing waiting. New jobs line up here with the dispatcher\'s reason.</span>'
      }
    </div>
    <div class="queue-rail-total">${summary.total} waiting${summary.blocked ? ` · ${summary.blocked} blocked` : ""}${slots ? ` · ${running}/${slots} slots busy` : ""}</div>`;
}

// ---------------------------------------------------------------- contact sheet (signature)

const seenFrameIds = new Set();
let framesPrimed = false;

function frameMark(job) {
  const score = job.quality_score != null ? Number(job.quality_score) : null;
  if (score != null)
    return `<span class="frame-mark">Q ${esc(Number.isInteger(score) ? score : score.toFixed(1))}</span>`;
  if (job.status === "partial") return '<span class="frame-mark partial">PARTIAL</span>';
  return '<span class="frame-mark ok">OK</span>';
}

/**
 * Render the contact sheet of recent originals. A newly completed job gets one
 * entrance: the frame develops in and its mark stamps on (the product's signature).
 * The first render is static so screenshots and reduced-motion users see it settled.
 */
function renderContactSheet() {
  const host = $("contactFrames");
  if (!host) return;
  const jobs = S.jobs || [];
  const done = jobs
    .filter(
      (j) =>
        ["completed", "partial"].includes(j.status) &&
        Array.isArray(j.images) &&
        j.images.length,
    )
    .slice(0, 5);
  const running = jobs.filter((j) => j.status === "running").slice(0, 1);
  const ids = new Set([...done, ...running].map((j) => j.id));
  const newIds = new Set();
  if (framesPrimed) {
    for (const id of ids) if (!seenFrameIds.has(id)) newIds.add(id);
  }
  framesPrimed = true;
  seenFrameIds.clear();
  for (const id of ids) seenFrameIds.add(id);

  const count = $("contactCount");
  if (count) {
    const totalFrames = done.reduce((n, j) => n + j.images.length, 0);
    count.textContent = totalFrames
      ? `${totalFrames} frame${totalFrames > 1 ? "s" : ""} on disk${running.length ? " · 1 developing" : ""}`
      : running.length
        ? "1 developing"
        : "";
  }

  if (!done.length && !running.length) {
    host.innerHTML = `<div class="sheet-empty">
      <div class="sheet-empty-copy">
        <b>No frames yet</b>
        <span>Open Studio to expose the first one. Finished originals land here on the bench with their job sheet one click away.</span>
      </div>
      <button type="button" class="btn primary sm" data-go="studio">${uiIcon("studio")} Open Studio</button>
    </div>`;
    return;
  }

  const frames = done.map((job, index) => {
    const jos = job.images
      .slice(0, 4)
      .map((im, position) => {
        const src = im.preview_url || `/api/previews/${encodeURIComponent(job.id)}/${position}`;
        return `<img src="${esc(src)}" alt="${esc(trunc(job.prompt, 90))}" loading="lazy" decoding="async" />`;
      })
      .join("");
    const extra =
      job.images.length > 1 ? `<span class="frame-multi">${job.images.length} frames</span>` : "";
    return `<button type="button" class="frame${newIds.has(job.id) ? " is-new" : ""}" data-ux-action="open-job" data-job-id="${esc(job.id)}"
      aria-label="Open job sheet for ${esc(trunc(job.prompt, 70))}">
      <span class="frame-shot">${jos}<span class="frame-no">${String(index + 1).padStart(2, "0")}</span>${frameMark(job)}${extra}</span>
      <span class="frame-cap"><b>${esc(trunc(job.prompt, 96))}</b><small><bdi>${esc(accountName(job.account_id))}</bdi> · <bdi>${esc(relativeTime(job.created_at))}</bdi>${job.aspect_ratio ? ` · <bdi>${esc(job.aspect_ratio)}</bdi>` : ""}</small></span>
    </button>`;
  });

  const developing = running
    .map(
      (job) => `<button type="button" class="frame frame-developing" data-ux-action="open-job" data-job-id="${esc(job.id)}"
        aria-label="Open developing job ${esc(job.id.slice(0, 8))}">
        <span class="frame-shot"><span class="developing-mark">${uiIcon("loading")} Developing</span></span>
        <span class="frame-cap"><b>${esc(trunc(job.prompt, 96))}</b><small><bdi>${esc(accountName(job.account_id))}</bdi> · in the darkroom now</small></span>
      </button>`,
    )
    .join("");

  host.innerHTML = frames.join("") + developing;
}

function groupActions(group) {
  const buttons = [];
  if (group.code === "identity_blocked") {
    for (const accId of group.accounts.slice(0, 2)) {
      buttons.push(
        `<button type="button" class="small-action danger" data-action="details" data-id="${esc(accId)}">Review ${esc(accountName(accId))}</button>`,
        `<button type="button" class="small-action accent" data-ux-action="verify-identity" data-id="${esc(accId)}">Verify ${esc(accountName(accId))}</button>`,
      );
    }
  } else if (group.action?.perAccount) {
    for (const accId of group.accounts.slice(0, 2)) {
      buttons.push(
        `<button type="button" class="small-action accent" data-action="${esc(group.action.value)}" data-id="${esc(accId)}">${esc(group.action.label)} · ${esc(accountName(accId))}</button>`,
      );
    }
  } else if (group.action?.kind === "ux") {
    buttons.push(
      `<button type="button" class="small-action accent" data-ux-action="${esc(group.action.value)}">${esc(group.action.label)}</button>`,
    );
  } else if (group.action?.kind === "go") {
    buttons.push(
      `<button type="button" class="small-action" data-go="${esc(group.action.value)}">${esc(group.action.label)}</button>`,
    );
  }
  if (group.accounts.length > 2) {
    buttons.push(`<span class="fine-print">+${group.accounts.length - 2} more account(s)</span>`);
  }
  return buttons.join("");
}

function renderQueueExplainer(summary) {
  const box = $("queueExplainer");
  if (!box) return;
  if (!summary.groups.length) {
    box.innerHTML = `<div class="queue-empty">${uiIcon("check")} <span>Nothing is waiting. Every queued job will show its reason here.</span></div>`;
    return;
  }
  box.innerHTML = `<div class="queue-groups">${summary.groups
    .map(
      (group) => `<div class="queue-group tone-${esc(group.tone)}" data-reason="${esc(group.code)}">
        <div class="queue-group-main">
          <div class="queue-group-title">${uiIcon(group.icon)} ${esc(group.label)} <span class="chip ${group.tone === "bad" ? "bad" : group.tone === "warn" ? "warn" : "info"}">${group.jobs.length}</span> <code>${esc(group.code)}</code></div>
          ${group.message ? `<div class="queue-group-detail">${esc(group.message)}</div>` : ""}
          <div class="queue-examples">${esc(
            group.jobs
              .slice(0, 2)
              .map((job) => `“${trunc(job.prompt, 48)}”`)
              .join(" · "),
          )}${group.jobs.length > 2 ? ` · +${group.jobs.length - 2}` : ""}</div>
        </div>
        <div class="queue-group-actions">${groupActions(group)}</div>
      </div>`,
    )
    .join("")}</div>`;
}

// ---------------------------------------------------------------- activity

function renderActivity() {
  const box = $("activityFeed");
  if (!box) return;
  const jobs = (S.jobs || []).slice(0, 6);
  if (!jobs.length) {
    box.innerHTML =
      '<div class="activity-empty">Nothing on the bench yet. <button type="button" class="text-button" data-go="studio">Open Studio</button></div>';
    return;
  }
  box.innerHTML = `<div class="activity-list">${jobs
    .map(
      (job) => `<button type="button" class="activity-row" data-ux-action="open-job" data-job-id="${esc(job.id)}">
        <span class="activity-dot" data-status="${esc(job.status)}" aria-hidden="true"></span>
        <span class="activity-main">
          <span class="activity-prompt">${esc(trunc(job.prompt, 64))}</span>
          <span class="activity-meta"><bdi>${esc(accountName(job.account_id))}</bdi> · <bdi>${esc(job.status)}</bdi> · <bdi>${esc(job.image_count || 0)}/${esc(job.n || 1)}</bdi> images</span>
        </span>
        <span class="activity-time" title="${esc(job.created_at || "")}">${esc(relativeTime(job.created_at))}</span>
      </button>`,
    )
    .join("")}</div>`;
}


export function renderCommand() {
  renderAlertRail();
  const summary = queueSummary(S.jobs || [], S.accounts || []);
  renderQueueRail(summary);
  renderQueueExplainer(summary);
  renderContactSheet();
  renderActivity();
}

// ---------------------------------------------------------------- palette

const PALETTE_ICON = {
  view: "arrow-right",
};

function buildPaletteEntries() {
  return paletteEntries({
    accounts: S.accounts || [],
    jobs: S.jobs || [],
    presets: S.presets || [],
    dispatchPaused: Boolean(S.health?.dispatch_paused ?? S.control?.config?.dispatch_paused),
    view: S.view,
  });
}

function renderPalette(query) {
  const list = $("paletteList");
  const input = $("paletteInput");
  if (!list || !input) return;
  paletteState.filtered = filterPaletteEntries(paletteState.entries, query);
  paletteState.index = Math.min(paletteState.index, Math.max(0, paletteState.filtered.length - 1));
  if (!paletteState.filtered.length) {
    list.innerHTML = `<div class="palette-empty">No matches for “${esc(query)}”. Try a view name, account or “refresh”.</div>`;
    input.removeAttribute("aria-activedescendant");
    return;
  }
  let html = "";
  let lastGroup = null;
  paletteState.filtered.forEach((entry, index) => {
    if (entry.group !== lastGroup) {
      if (lastGroup !== null) html += "</div>";
      html += `<div class="palette-group-label" role="presentation">${esc(entry.group)}</div><div role="group" aria-label="${esc(entry.group)}">`;
      lastGroup = entry.group;
    }
    const selected = index === paletteState.index;
    html += `<button type="button" class="palette-item" id="pal-opt-${index}" role="option"
      aria-selected="${selected}" data-palette-index="${index}">
      ${uiIcon(entry.icon || PALETTE_ICON.view)}
      <span class="palette-label">${esc(entry.label)}</span>
      <span class="palette-hint">${esc(entry.hint || "")}</span>
    </button>`;
  });
  if (lastGroup !== null) html += "</div>";
  list.innerHTML = html;
  input.setAttribute("aria-activedescendant", `pal-opt-${paletteState.index}`);
  const active = list.querySelector('[aria-selected="true"]');
  active?.scrollIntoView({ block: "nearest" });
}

function openPalette(query = "") {
  const dialog = $("commandPalette");
  const input = $("paletteInput");
  if (!dialog || !input) return;
  paletteState.entries = buildPaletteEntries();
  paletteState.index = 0;
  paletteState.open = true;
  input.value = query;
  renderPalette(query);
  if (!dialog.open) dialog.showModal();
  input.focus();
  input.select();
}

function closePalette() {
  const dialog = $("commandPalette");
  paletteState.open = false;
  if (dialog && dialog.open) dialog.close();
}

function runPaletteIndex(index) {
  const entry = paletteState.filtered[index];
  if (!entry) return;
  closePalette();
  runEntry(entry);
}

function runEntry(entry) {
  const run = entry.run || {};
  if (run.kind === "view") {
    switchView(run.value);
  } else if (run.kind === "preset") {
    applyPreset(run.value);
  } else if (run.kind === "ux") {
    performUx(run.value, run.id || "", null);
  }
}

function movePalette(delta) {
  if (!paletteState.filtered.length) return;
  const next =
    (paletteState.index + delta + paletteState.filtered.length) %
    paletteState.filtered.length;
  paletteState.index = next;
  const input = $("paletteInput");
  const list = $("paletteList");
  list?.querySelectorAll(".palette-item").forEach((item) => {
    const selected = Number(item.dataset.paletteIndex) === next;
    item.setAttribute("aria-selected", String(selected));
    if (selected) item.scrollIntoView({ block: "nearest" });
  });
  input?.setAttribute("aria-activedescendant", `pal-opt-${next}`);
}

function initPalette() {
  const dialog = $("commandPalette");
  const input = $("paletteInput");
  const list = $("paletteList");
  if (!dialog || !input || !list) return;
  $("paletteOpen")?.addEventListener("click", () => openPalette());
  input.addEventListener("input", () => {
    paletteState.index = 0;
    renderPalette(input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      movePalette(1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      movePalette(-1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      runPaletteIndex(paletteState.index);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closePalette();
    }
  });
  list.addEventListener("click", (event) => {
    const item = event.target.closest("[data-palette-index]");
    if (item) runPaletteIndex(Number(item.dataset.paletteIndex));
  });
  dialog.addEventListener("close", () => {
    paletteState.open = false;
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closePalette();
  });
}

// ---------------------------------------------------------------- ux actions

async function performUx(action, id, element) {
  try {
    if (action === "refresh") {
      await refreshData(true);
    } else if (action === "open-job") {
      await openJobDetail(id);
    } else if (action === "open-account") {
      switchView("accounts");
      openAccountDetails?.(id);
    } else if (action === "copy-prompt") {
      const job = (S.jobs || []).find((j) => j.id === id) || currentJob();
      if (!job?.prompt) {
        toast("Prompt is not available yet.", true);
        return;
      }
      const ok = await copyText(job.prompt);
      toast(ok ? "Prompt copied to the clipboard." : "Clipboard is unavailable — open the job to select the prompt.", !ok);
    } else if (action === "use-prompt") {
      const job = (S.jobs || []).find((j) => j.id === id) || currentJob();
      if (!job?.prompt) {
        toast("Prompt is not available yet.", true);
        return;
      }
      switchView("studio");
      applyOptions({
        prompt: job.prompt,
        aspect_ratio: job.aspect_ratio,
        quality_preference: job.quality_preference,
        n: job.n,
        quality_rounds: job.quality_rounds,
        text_overlay: job.text_overlay,
        independent_images: job.independent_images,
      });
      toast("Job settings loaded into Image Studio.");
    } else if (action === "regenerate") {
      if (!id) return;
      const button = element;
      if (button) button.disabled = true;
      try {
        const result = await api(`/api/jobs/${encodeURIComponent(id)}/regenerate`, {
          method: "POST",
          body: JSON.stringify({ idempotency_key: "regen-" + uniqueId() }),
        });
        if (result?.id) S.latestJobId = result.id;
        toast(`New job ${String(result?.id || "").slice(0, 8)} queued — the original is kept.`);
        await refreshData();
      } finally {
        if (button) button.disabled = false;
      }
    } else if (action === "use-reference") {
      const button = element;
      if (button) button.disabled = true;
      try {
        const url = `/api/images/${encodeURIComponent(id)}/${encodeURIComponent(Number(element?.dataset.position || 0))}`;
        const ok = await addReferenceFromImage(url, `reference-${String(id).slice(0, 8)}-${Number(element?.dataset.position || 0) + 1}`);
        if (ok) {
          switchView("studio");
          toast("Added to reference images — it will upload with the next job.");
        }
      } finally {
        if (button) button.disabled = false;
      }
    } else if (action === "verify-identity") {
      if (!id) return;
      const button = element;
      if (button) button.disabled = true;
      try {
        await api(`/api/accounts/${encodeURIComponent(id)}/identity/verify`, { method: "POST" });
        toast("Identity read from the browser.");
        await refreshData();
      } finally {
        if (button) button.disabled = false;
      }
    } else if (action === "resume-dispatch" || action === "toggle-dispatch") {
      const paused = Boolean(S.health?.dispatch_paused ?? S.control?.config?.dispatch_paused);
      const next = action === "resume-dispatch" ? false : !paused;
      await api("/api/control", {
        method: "PATCH",
        body: JSON.stringify({ dispatch_paused: next }),
      });
      toast(next ? "Dispatch paused — new jobs stay queued." : "Dispatch resumed.");
      await refreshData();
    } else if (action === "open-problems") {
      switchView("jobs");
      S.jobsFilter = "problems";
      S.jobQuery = "";
      const search = $("jobSearch");
      if (search) search.value = "";
      $("jobFilters")
        ?.querySelectorAll(".chip")
        .forEach((chip) => {
          const active = chip.dataset.status === "problems";
          chip.classList.toggle("active", active);
          chip.setAttribute("aria-pressed", String(active));
        });
      renderJobs();
    } else if (action === "save-preset") {
      openPresetDialog();
    } else if (action === "open-tour") {
      startTour();
    } else if (action === "open-help") {
      openHelp();
    } else if (action === "show-checklist") {
      showChecklist();
    } else if (action === "open-lightbox") {
      const data = element?.dataset || {};
      openLightbox({
        url: data.url,
        title: data.title,
        caption: data.caption,
        downloadUrl: data.download || "",
      });
    }
  } catch (err) {
    toast(err?.message || "Action failed.", true);
  }
}

// ---------------------------------------------------------------- wiring

function isTypingTarget(target) {
  if (!target || !(target instanceof Element)) return false;
  return Boolean(target.closest("input, textarea, select, [contenteditable='true']"));
}

function initGlobalHandlers() {
  document.body.addEventListener("click", (event) => {
    const ux = event.target.closest("[data-ux-action]");
    if (ux) {
      event.preventDefault();
      performUx(ux.dataset.uxAction, ux.dataset.jobId || ux.dataset.id || "", ux);
      return;
    }
    const row = event.target.closest("tr.job-row[data-job-id]");
    if (
      row &&
      !event.target.closest("a, button, input, select, textarea, summary, details, [data-action], [data-ux-action]")
    ) {
      openJobDetail(row.dataset.jobId);
    }
  });
  document.body.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const row = event.target.closest?.("tr.job-row[data-job-id]");
    if (row && event.target === row) {
      event.preventDefault();
      openJobDetail(row.dataset.jobId);
    }
  });
  document.addEventListener("keydown", (event) => {
    const mod = event.ctrlKey || event.metaKey;
    if (mod && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (paletteState.open) closePalette();
      else openPalette();
      return;
    }
    if (event.key === "?" && !mod && !event.altKey && !isTypingTarget(event.target)) {
      if (document.querySelector("dialog[open]")) return;
      event.preventDefault();
      openPalette();
    }
  });
  document.addEventListener("ninja:session-ready", () => {
    startLive();
    renderCommand();
  });
  document.addEventListener("ninja:session-lost", stopLive);
  document.addEventListener("ninja:data", renderCommand);
  document.addEventListener("ninja:view", (event) => {
    if (event.detail?.view === "studio" && !S.presets.length) {
      // presets module loads itself on the same event; nothing else to do here.
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (S.csrf && !$("app").hidden) {
      refreshData().catch(() => {});
      if (!liveSource) startLive();
    }
  });
}

export function initCommand() {
  initGlobalHandlers();
  initPalette();
  setLiveBadge("off");
  renderCommand();
}

export { onAccountAction };
