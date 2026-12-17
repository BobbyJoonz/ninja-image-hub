import { S } from "./state.js";
import { $, esc, trunc, uiIcon } from "./dom.js";
import { mountCompare } from "./compare.js";
import { parseQualityMeta, hasQualityCompare } from "./badges.js";

function qualityCard(job, meta) {
  if (!meta && job.quality_score == null) return "";
  if (job.quality_verdict === "skipped" && !meta?.error) {
    return `<div class="quality-card"><p class="quality-note">Quality Loop was requested but could not run for this job.</p></div>`;
  }
  const review = meta?.review || null;
  const score = job.quality_score ?? meta?.score ?? review?.overall;
  const tone = score == null ? "muted" : score >= 8 ? "good" : score >= 6 ? "warn" : "bad";
  const verdict = job.quality_verdict || meta?.verdict || review?.verdict || "";
  const issues = Array.isArray(review?.issues) ? review.issues : [];
  return `<div class="quality-card">
    <div class="quality-head">
      <span class="quality-score ${tone}">${score == null ? "—" : esc(score)}<small>/10</small></span>
      <span class="chip ${verdict === "pass" ? "good" : verdict === "fix" ? "warn" : "muted"}">Quality Loop · ${esc(verdict || "no verdict")}</span>
      ${meta?.refined ? `<span class="chip good">repaired${meta.attempts ? ` · ${esc(meta.attempts)} attempt(s)` : ""}</span>` : ""}
      ${meta?.error ? `<span class="chip warn" title="${esc(meta.error)}">note</span>` : ""}
    </div>
    ${issues.length ? `<ul class="issue-list">${issues.slice(0, 4).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : ""}
    ${meta?.error && !meta?.refined ? `<p class="quality-note">${esc(meta.error)}</p>` : ""}
  </div>`;
}

function resultToolbar(job, allowRegenerate = true) {
  const id = esc(job.id);
  return `<div class="result-toolbar">
    <button type="button" class="btn secondary sm" data-ux-action="copy-prompt" data-job-id="${id}">${uiIcon("logs")} Copy prompt</button>
    <button type="button" class="btn secondary sm" data-ux-action="use-prompt" data-job-id="${id}">${uiIcon("studio")} Edit in Studio</button>
    ${
      allowRegenerate
        ? `<button type="button" class="btn primary sm" data-ux-action="regenerate" data-job-id="${id}">${uiIcon("refresh")} Queue as new job</button>`
        : ""
    }
    <button type="button" class="btn ghost sm" data-ux-action="open-job" data-job-id="${id}">${uiIcon("external")} Details</button>
  </div>`;
}

function imagesGrid(job) {
  return `<div class="result-grid">${job.images
    .map((im) => {
      const full = `/api/images/${encodeURIComponent(job.id)}/${encodeURIComponent(im.position)}`;
      const title = `${trunc(job.prompt, 60)} · #${im.position + 1}`;
      return `<div class="result-card">
        <button type="button" class="result-image" data-ux-action="open-lightbox"
          data-url="${esc(full)}" data-download="${esc(full)}?download=true"
          data-title="${esc(title)}"
          data-caption="${esc(`${im.image_width} × ${im.image_height} · ${im.image_format || "PNG"} · ${((im.image_bytes || 0) / 1048576).toFixed(2)} MiB`)}"
          aria-label="Open image ${esc(im.position + 1)} full size">
          <img loading="lazy" decoding="async" src="${esc(im.preview_url || im.url)}" alt="Generated output ${esc(im.position + 1)}" />
        </button>
        <div class="result-card-actions">
          <a class="small-action" href="${esc(full)}?download=true">${uiIcon("download")} Original</a>
          <button type="button" class="small-action accent" data-ux-action="use-reference" data-job-id="${esc(job.id)}" data-position="${esc(im.position)}">${uiIcon("image")} Use as reference</button>
        </div>
      </div>`;
    })
    .join("")}</div>`;
}

export function renderLatest() {
  let j = S.jobs.find((j) => j.id === S.latestJobId) || S.jobs[0];
  const statusEl = $("latestStatus");
  const previewEl = $("latestPreview");
  if (previewEl && previewEl.classList) previewEl.classList.toggle("has-result", Boolean(j));
  if (!j) {
    renderLatest.fingerprint = null;
    if (statusEl) statusEl.textContent = "No active generation";
    if (previewEl)
      previewEl.innerHTML =
        '<div class="preview-graphic">' + uiIcon("mask") + '</div><h2>Ready when you are.</h2><p>Your next image will appear here when the job completes.</p>';
    return;
  }
  const fingerprint = JSON.stringify([
    j.id,
    j.status,
    j.error,
    j.images,
    j.quality_score,
    j.quality_verdict,
    j.quality_meta,
    j.queue_reason,
    j.queue_reason_text,
    j.queue_message,
    j.n,
  ]);
  if (renderLatest.fingerprint === fingerprint) return;
  renderLatest.fingerprint = fingerprint;
  const meta = parseQualityMeta(j);
  if (statusEl) {
    const parts = [
      `Job ${String(j.id).slice(0, 8)}`,
      j.status,
      `${j.image_count || 0}/${j.n || 1} images`,
    ];
    if (j.status === "queued" && (j.queue_message || j.queue_reason_text))
      parts.push(j.queue_message || j.queue_reason_text);
    if (j.error && j.status !== "completed") parts.push(trunc(j.error, 90));
    statusEl.textContent = parts.join(" · ");
  }
  if (!previewEl) return;
  renderLatest.compareJob = null;

  if (j.status === "queued" || j.status === "running") {
    const reasonText = j.queue_message || j.queue_reason_text || "";
    const reason =
      j.status === "queued" && reasonText
        ? `<div class="result-queued">${uiIcon("hourglass")}<div><strong>Waiting in queue</strong><br>${esc(reasonText)}</div></div>`
        : `<div class="result-generating">${uiIcon("loading")}<div><strong>Generating…</strong><br>This can take a minute or two. Reference counting and stays in this panel when it finishes.</div></div>`;
    previewEl.innerHTML = `<div class="result-wrap">
      ${reason}
      <div class="result-summary"><span class="pill ${esc(j.status)}">${esc(j.status)}</span><span class="muted fine-print">${esc(trunc(j.prompt, 120))}</span></div>
      ${j.status === "queued" ? resultToolbar(j, false) : ""}
    </div>`;
    return;
  }

  const images = Array.isArray(j.images) ? j.images : [];
  const compare = hasQualityCompare(j, meta);
  const errorBlock = j.error ? `<div class="result-error">${esc(j.error)}</div>` : "";
  previewEl.innerHTML = `<div class="result-wrap">
    ${images.length ? imagesGrid(j) : ""}
    ${errorBlock}
    ${compare ? `<div id="latestCompare"></div>` : ""}
    ${qualityCard(j, meta)}
    ${resultToolbar(j)}
  </div>`;
  if (compare) {
    const box = $("latestCompare");
    if (box) {
      mountCompare(box, {
        beforeUrl: `/api/jobs/${encodeURIComponent(j.id)}/original/0`,
        afterUrl: images[0]?.url || `/api/images/${encodeURIComponent(j.id)}/0`,
        beforeLabel: "original before repair",
        afterLabel: "repaired output",
      });
    }
  }
}
