import {
  formatCompact,
  formatDateTime,
  formatNumber,
  getLocale,
  relativeLabel,
} from "./locale.js";

export const $ = (id) => document.getElementById(id);
export const esc = (val) =>
  String(val ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const trunc = (v, n = 60) =>
  String(v ?? "").length > n
    ? String(v).slice(0, n - 1) + "…"
    : String(v ?? "");
/**
 * Stacked, dismissible notifications. Falls back to a no-op without the region.
 * Errors stay until dismissed (they usually need a decision); confirmations auto-dismiss.
 */
export function toast(message, error = false) {
  const region = document.getElementById("toastRegion");
  if (!region) return;
  const el = document.createElement("div");
  el.className = error ? "toast error" : "toast";
  el.setAttribute("role", error ? "alert" : "status");
  if (error) el.dataset.persistent = "1";
  el.innerHTML =
    uiIcon(error ? "alert" : "check") +
    `<span class="toast-msg">${esc(message)}</span>` +
    `<button type="button" class="toast-close" aria-label="Dismiss notification">${uiIcon("x")}</button>`;
  el.querySelector(".toast-close").addEventListener("click", () => el.remove());
  region.appendChild(el);
  while (region.children.length > 5) {
    const oldest =
      [...region.children].find((child) => child.dataset.persistent !== "1") ||
      region.firstElementChild;
    oldest.remove();
  }
  if (!error) setTimeout(() => el.remove(), 4500);
  return el;
}
export function compact(v) {
  return formatCompact(v, getLocale());
}
export function fmtSec(x) {
  if (x == null) return getLocale() === "fa" ? "بدون نمونه" : "No samples";
  const fa = getLocale() === "fa";
  const num = (v, digits) =>
    formatNumber(v, { maximumFractionDigits: digits });
  return x < 60
    ? `${num(x, 1)} ${fa ? "ثانیه" : "sec"}`
    : `${num(x / 60, 1)} ${fa ? "دقیقه" : "min"}`;
}
export function relativeMinutes(x) {
  if (x == null) return getLocale() === "fa" ? "هیچ در صف نیست" : "None queued";
  const fa = getLocale() === "fa";
  return `${formatNumber(x, { maximumFractionDigits: 1 })} ${fa ? "دقیقه" : "min"}`;
}

/** True when the OS or the in-app preference asks for reduced motion. */
export function prefersReducedMotion() {
  try {
    if (
      typeof document !== "undefined" &&
      document.documentElement &&
      document.documentElement.dataset.motion === "reduce"
    )
      return true;
    if (typeof window !== "undefined" && typeof window.matchMedia === "function")
      return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    /* ignore */
  }
  return false;
}

/**
 * Animate a stat counter from its previous value to the new one (skipped when the
 * value is unchanged, motion is reduced, or rAF is unavailable). Locale-aware.
 */
export function setCounter(el, value) {
  if (!el) return;
  const target = Number(value) || 0;
  const previous = el.dataset.counterValue != null ? Number(el.dataset.counterValue) : null;
  el.dataset.counterValue = String(target);
  const finish = () => {
    el.textContent = formatNumber(target);
  };
  if (
    previous == null ||
    previous === target ||
    prefersReducedMotion() ||
    typeof requestAnimationFrame !== "function"
  ) {
    finish();
    return;
  }
  const start = performance.now();
  const duration = 340;
  const step = (now) => {
    const progress = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - progress, 3);
    el.textContent = formatNumber(Math.round(previous + (target - previous) * eased));
    if (progress < 1) requestAnimationFrame(step);
    else finish();
  };
  requestAnimationFrame(step);
}

export function uniqueId() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = [...bytes].map((x) => x.toString(16).padStart(2, "0")).join("");
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join("-");
}


/** Relative time near now ("12m ago" / "۱۲ دقیقه پیش"), absolute date further back. */
export function relativeTime(value, now = Date.now()) {
  if (!value) return "—";
  if (Number.isNaN(Date.parse(value))) return "—";
  return relativeLabel(value, now, getLocale());
}

/** Absolute local timestamp for tooltips and the job drawer (locale-aware). */
export function fmtWhen(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return formatDateTime(d, getLocale());
}

/** Copy text to the clipboard; returns true on success (falls back for older browsers). */
export async function copyText(text) {
  const value = String(text ?? "");
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {
    /* fall through to legacy path */
  }
  try {
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

/** Inline reference to the bundled Lucide sprite; colour follows currentColor. */
export function uiIcon(name, extra = "") {
  return `<svg class="icon${extra ? " " + extra : ""}" aria-hidden="true" focusable="false"><use href="/static/icons/sprite.svg#lc-${name}"></use></svg>`;
}
