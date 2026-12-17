// Job detail drawer: prompt, settings, timeline, full error, images, quality review,
// before/after compare, and the actions (resolve / cancel / regenerate / copy).
import { S } from "./state.js";
import { $, esc, trunc, uiIcon, relativeTime, fmtWhen, copyText, toast } from "./dom.js";
import { api } from "./api.js";
import { mountCompare } from "./compare.js";
import {
  parseQualityMeta,
  qualityBadge,
  effortBadge,
  hasQualityCompare,
} from "./badges.js";

let lastJob = null;
let lastFingerprint = "";
let loadingId = null;

const QUALITY_FIELDS = [
  ["text_score", "Text"],
  ["numbers_score", "Numbers"],
  ["spelling_score", "Spelling"],
  ["layout_score", "Layout"],
];

function accountName(id) {
  return (S.accounts.find((a) => a.id === id) || {}).name || "Deleted account";
}

function toneFor(score) {
  if (score == null) return "muted";
  return score >= 8 ? "good" : score >= 6 ? "warn" : "bad";
}

function qualitySection(job) {
  const meta = parseQualityMeta(job);
  if (!meta && job.quality_score == null) return "";
  const review = meta?.review || null;
  const score = job.quality_score ?? meta?.score ?? review?.overall;
  const verdict = job.quality_verdict || meta?.verdict || review?.verdict || "";
  const issues = review?.issues || meta?.issues || [];
  const history = Array.isArray(meta?.history) ? meta.history : [];
  const scoreRows = review
    ? QUALITY_FIELDS.map(
        ([key, label]) =>
          `<span class="chip ${toneFor(review[key])}">${label} ${esc(review[key] ?? "—")}</span>`,
      ).join("")
    : "";
  const issueList = issues.length
    ? `<ul class="issue-list">${issues.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`
    : "";
  const rounds = history.length
    ? `<ul class="round-list">${history
        .map((round) => {
          const label =
            round.attempt === 0
              ? "Initial review"
              : `Repair attempt ${round.attempt}`;
          const bits = [
            `overall ${round.overall ?? "—"}`,
            round.text != null ? `text ${round.text}` : "",
            round.numbers != null ? `numbers ${round.numbers}` : "",
            round.verdict ? String(round.verdict) : "",
          ]
            .filter(Boolean)
            .join(" · ");
          return `<li><strong>${esc(label)}</strong><span>${esc(bits)}</span></li>`;
        })
        .join("")}</ul>`
    : "";
  const notes = [];
  if (meta?.refined === true) notes.push("A repaired image replaced the original after a better review score.");
  if (meta?.refined === false && meta?.error) notes.push(String(meta.error));
  if (job.quality_verdict === "skipped")
    notes.push("Quality Loop was requested but could not run for this job (see error/meta).");
  const noteHtml = notes.length
    ? `<p class="quality-note">${esc(notes.join(" "))}</p>`
    : "";
  return `
    <section class="drawer-section" aria-label="Quality Loop review">
      <h4>Quality Loop</h4>
      <div class="quality-card">
        <div class="quality-head">
          <span class="quality-score ${toneFor(score)}">${score == null ? "—" : esc(score)}<small>/10</small></span>
          <span class="chip ${verdict === "pass" ? "good" : verdict === "fix" ? "warn" : "muted"}">${esc(verdict || "no verdict")}</span>
          ${meta?.refined ? '<span class="chip good">repaired</span>' : ""}
          ${meta?.attempts ? `<span class="chip muted">${esc(meta.attempts)} attempt(s)</span>` : ""}
        </div>
        ${scoreRows ? `<div class="quality-scores">${scoreRows}</div>` : ""}
        ${issueList}
        ${rounds}
        ${noteHtml}
      </div>
    </section>`;
}

function imagesSection(job) {
  const images = Array.isArray(job.images) ? job.images : [];
  if (!images.length) return "";
  return `
    <section class="drawer-section" aria-label="Output images">
      <h4>Output · ${images.length} image${images.length > 1 ? "s" : ""}</h4>
      <div class="drawer-images">
        ${images
          .map(
            (im) => `
          <div class="drawer-image">
            <button type="button" class="zoom" data-ux-action="open-lightbox"
              data-url="/api/images/${esc(job.id)}/${esc(im.position)}"
              data-title="${esc(trunc(job.prompt, 70))} · #${esc(im.position + 1)}"
              data-download="/api/images/${esc(job.id)}/${esc(im.position)}?download=true"
              aria-label="Open image ${esc(im.position + 1)} full size">
              <img loading="lazy" decoding="async" src="${esc(im.preview_url || im.url)}" alt="Generated output ${esc(im.position + 1)}" />
            </button>
            <div class="drawer-image-actions">
              <a class="small-action" href="/api/images/${esc(job.id)}/${esc(im.position)}?download=true">${uiIcon("download")} Original</a>
              <button type="button" class="small-action accent" data-ux-action="use-reference" data-job-id="${esc(job.id)}" data-position="${esc(im.position)}">
                ${uiIcon("image")} Use as reference
              </button>
            </div>
          </div>`,
          )
          .join("")}
      </div>
    </section>`;
}

function compareSection(job) {
  const meta = parseQualityMeta(job);
  if (!hasQualityCompare(job, meta)) return "";
  return `
    <section class="drawer-section" aria-label="Before and after quality compare">
      <h4>Before / after Quality Loop</h4>
      <div id="drawerCompare" data-job-id="${esc(job.id)}"></div>
    </section>`;
}

function errorSection(job) {
  if (!job.error) return "";
  return `
    <section class="drawer-section" aria-label="Error">
      <h4>Error</h4>
      <div class="error-block">${esc(job.error)}</div>
    </section>`;
}

function resolutionSection(job) {
  if (!job.resolution) return "";
  return `
    <section class="drawer-section" aria-label="Resolution">
      <h4>Operator verdict</h4>
      <div class="resolution-block">
        <strong>${esc(String(job.resolution).replaceAll("_", " "))}</strong>
        ${job.resolved_at ? ` · ${esc(fmtWhen(job.resolved_at))}` : ""}
        ${job.resolution_note ? `<div>${esc(job.resolution_note)}</div>` : ""}
      </div>
    </section>`;
}

function metaSection(job) {
  const rows = [
    ["Account", esc(accountName(job.account_id))],
    ["Job ID", `<code>${esc(job.id)}</code>`],
    ["Created", `${esc(relativeTime(job.created_at))} <span class="fine-print">· ${esc(fmtWhen(job.created_at))}</span>`],
    ["Started", job.started_at ? esc(fmtWhen(job.started_at)) : "—"],
    ["Finished", job.finished_at ? esc(fmtWhen(job.finished_at)) : "—"],
    ["Requested images", `${esc(job.n || 1)} · ${esc(job.image_count || 0)} delivered`],
    ["Aspect ratio", esc(job.aspect_ratio || "—")],
    ["Visual quality", esc(job.quality_preference || "—")],
    ["Quality rounds", esc(job.quality_rounds ?? 0)],
    ["Guaranteed text", job.text_overlay ? "enabled" : "off"],
    ["Independent turn", job.independent_images ? "enabled" : "off"],
    ["References", job.reference_count ? `${esc(job.reference_count)} attached` : "none"],
  ];
  return `<dl class="meta-grid">${rows
    .map(([k, v]) => `<div class="meta-item"><dt>${esc(k)}</dt><dd>${v}</dd></div>`)
    .join("")}</dl>`;
}

function reasonLine(job) {
  if (job.status !== "queued" || !job.queue_reason) return "";
  return `<div class="queue-reason" data-reason="${esc(job.queue_reason)}">${uiIcon("hourglass")} ${esc(job.queue_message || job.queue_reason_text || job.queue_reason)}</div>`;
}

function actionsFor(job) {
  const buttons = [];
  buttons.push(
    `<button type="button" class="btn secondary sm" data-ux-action="copy-prompt" data-job-id="${esc(job.id)}">${uiIcon("logs")} Copy prompt</button>`,
  );
  buttons.push(
    `<button type="button" class="btn secondary sm" data-ux-action="use-prompt" data-job-id="${esc(job.id)}">${uiIcon("studio")} Open in Studio</button>`,
  );
  buttons.push(
    `<button type="button" class="btn primary sm" data-ux-action="regenerate" data-job-id="${esc(job.id)}">${uiIcon("refresh")} Queue as new job</button>`,
  );
  if (job.status === "unknown" && !job.resolution) {
    buttons.push(
      `<button type="button" class="btn secondary sm" data-action="resolve-job" data-id="${esc(job.id)}">${uiIcon("sparkles")} Resolve unknown</button>`,
    );
  } else if (job.status === "queued") {
    buttons.push(
      `<button type="button" class="btn ghost sm danger" data-action="delete-job" data-id="${esc(job.id)}">${uiIcon("x")} Cancel queued</button>`,
    );
  } else if (job.status !== "running") {
    buttons.push(
      `<button type="button" class="btn ghost sm danger" data-action="delete-job" data-id="${esc(job.id)}">${uiIcon("trash")} Delete job</button>`,
    );
  }
  return buttons.join("");
}

function fingerprint(job) {
  return JSON.stringify([
    job.id,
    job.status,
    job.error,
    job.resolution,
    job.resolution_note,
    job.quality_score,
    job.quality_verdict,
    job.quality_meta,
    job.images,
    job.queue_reason,
    job.queue_message,
    job.started_at,
    job.finished_at,
  ]);
}

function renderDrawer(job) {
  const title = $("jobDrawerTitle");
  const body = $("jobDrawerBody");
  const actions = $("jobDrawerActions");
  const badges = $("jobDrawerBadges");
  if (!title || !body || !actions) return;
  title.textContent = `Job ${String(job.id).slice(0, 8)}`;
  if (badges) {
    badges.innerHTML = `<span class="pill ${esc(job.status)}">${esc(job.status)}</span>${effortBadge(job)}${qualityBadge(job)}`;
  }
  const scrollTop = body.scrollTop;
  body.innerHTML = `
    <section class="drawer-section" aria-label="Prompt">
      <h4>Prompt</h4>
      <div class="prompt-block">
        <p class="prompt-text" dir="auto">${esc(job.prompt)}</p>
        <div class="prompt-block-actions">
          <button type="button" class="small-action" data-ux-action="copy-prompt" data-job-id="${esc(job.id)}">${uiIcon("logs")} Copy</button>
          <button type="button" class="small-action" data-ux-action="use-prompt" data-job-id="${esc(job.id)}">${uiIcon("studio")} Edit in Studio</button>
        </div>
      </div>
      ${reasonLine(job)}
    </section>
    ${errorSection(job)}
    ${resolutionSection(job)}
    ${imagesSection(job)}
    ${compareSection(job)}
    ${qualitySection(job)}
    <section class="drawer-section" aria-label="Details">
      <h4>Details</h4>
      ${metaSection(job)}
    </section>`;
  body.scrollTop = scrollTop;
  actions.innerHTML = actionsFor(job);
  const compareBox = $("drawerCompare");
  if (compareBox && Array.isArray(job.images) && job.images.length) {
    mountCompare(compareBox, {
      beforeUrl: `/api/jobs/${encodeURIComponent(job.id)}/original/0`,
      afterUrl: job.images[0].url || `/api/images/${encodeURIComponent(job.id)}/0`,
      beforeLabel: "original before repair",
      afterLabel: "repaired output",
    });
  }
}

export async function refreshJobDrawer(force = false) {
  const dialog = $("jobDrawer");
  const id = S.drawerJobId;
  if (!dialog || !id || !dialog.open) return;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(id)}`);
    if (S.drawerJobId !== id) return;
    const mark = fingerprint(job);
    if (!force && mark === lastFingerprint) return;
    lastFingerprint = mark;
    lastJob = job;
    renderDrawer(job);
  } catch (err) {
    if (String(err.message || "").includes("not found")) {
      closeJobDetail();
      toast("That job no longer exists.", true);
    }
  }
}

export async function openJobDetail(jobId) {
  const dialog = $("jobDrawer");
  if (!dialog || !jobId) return;
  S.drawerJobId = jobId;
  lastFingerprint = "";
  if (!dialog.open) {
    try {
      dialog.showModal();
    } catch {
      dialog.setAttribute("open", "");
    }
  }
  const body = $("jobDrawerBody");
  if (body && loadingId !== jobId) {
    body.innerHTML =
      '<div class="result-generating">' + uiIcon("loading") + " Loading job details…</div>";
    $("jobDrawerActions").innerHTML = "";
  }
  loadingId = jobId;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
    if (S.drawerJobId !== jobId) return;
    lastFingerprint = fingerprint(job);
    lastJob = job;
    $("jobDrawerTitle").textContent = `Job ${String(job.id).slice(0, 8)}`;
    renderDrawer(job);
    $("jobDrawerRefresh")?.focus?.();
  } catch (err) {
    if (body) {
      body.innerHTML = `<div class="error-block">${esc(err.message || "Could not load this job.")}</div>`;
    }
  } finally {
    if (loadingId === jobId) loadingId = null;
  }
}

export function closeJobDetail() {
  const dialog = $("jobDrawer");
  S.drawerJobId = null;
  lastFingerprint = "";
  lastJob = null;
  if (dialog && dialog.open) dialog.close();
}

export function initJobDetail() {
  const dialog = $("jobDrawer");
  if (!dialog) return;
  $("jobDrawerClose")?.addEventListener("click", closeJobDetail);
  $("jobDrawerRefresh")?.addEventListener("click", () => {
    refreshJobDrawer(true).catch(() => {});
  });
  dialog.addEventListener("close", () => {
    S.drawerJobId = null;
    lastFingerprint = "";
    lastJob = null;
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeJobDetail();
  });
  document.addEventListener("ninja:data", () => {
    if (dialog.open && S.drawerJobId) refreshJobDrawer().catch(() => {});
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && dialog.open && event.target === dialog) closeJobDetail();
  });
}

export function currentJob() {
  return lastJob;
}

export { copyText };
