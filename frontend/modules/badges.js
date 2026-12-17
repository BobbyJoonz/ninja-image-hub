import { esc, uiIcon } from "./dom.js";

export const EFFORT_LABELS = {
  high: "High",
  extra_high: "Extra High",
  medium: "Medium",
  instant: "Instant",
  pro: "Pro",
};

export function statusPill(v) {
  return `<span class="pill ${esc(v)}">${esc(v)}</span>`;
}

export function effortBadge(j) {
  if (!j || !j.thinking_requested) return "";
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

export function qualityBadge(j) {
  if (!j || j.quality_score == null) return "";
  const score = Number(j.quality_score);
  const tone = score >= 8 ? "good" : score >= 6 ? "warn" : "bad";
  const meta = parseQualityMeta(j);
  const refined = meta && meta.refined ? " · fixed" : "";
  const verdict = j.quality_verdict ? ` · ${j.quality_verdict}` : "";
  return `<span class="chip ${tone}" title="Quality Loop score${j.quality_verdict ? ` (${esc(j.quality_verdict)})` : ""}">${uiIcon("sparkles")} Q ${score}/10${refined}${esc(verdict)}</span>`;
}

/** Parse job.quality_meta (JSON string) defensively; returns object or null. */
export function parseQualityMeta(job) {
  let raw = job && job.quality_meta;
  if (!raw) return null;
  if (typeof raw === "object") return raw;
  try {
    const value = JSON.parse(String(raw));
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

/** True when the Quality Loop kept a before/after pair we can show. */
export function hasQualityCompare(job, meta = parseQualityMeta(job)) {
  return Boolean(
    meta &&
      meta.refined &&
      Array.isArray(meta.original_urls) &&
      meta.original_urls.length > 0 &&
      job &&
      job.image_count > 0,
  );
}
