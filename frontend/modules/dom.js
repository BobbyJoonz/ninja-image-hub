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
  return Number(v || 0).toLocaleString("en-US");
}
export function fmtSec(x) {
  return x == null
    ? "No samples"
    : x < 60
      ? `${x.toFixed(1)} sec`
      : `${(x / 60).toFixed(1)} min`;
}
export function relativeMinutes(x) {
  return x == null ? "None queued" : `${x.toFixed(1)} min`;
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


/** Relative time near now ("12m ago"), absolute date further back. */
export function relativeTime(value, now = Date.now()) {
  if (!value) return "—";
  const t = Date.parse(value);
  if (Number.isNaN(t)) return "—";
  const diff = Math.max(0, now - t);
  const sec = Math.floor(diff / 1000);
  if (sec < 45) return "just now";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${Math.max(1, min)}m ago`;
  const hours = Math.floor(min / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  try {
    return new Date(t).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  } catch {
    return new Date(t).toISOString().slice(0, 10);
  }
}

/** Absolute local timestamp for tooltips and the job drawer. */
export function fmtWhen(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  try {
    return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  } catch {
    return d.toISOString();
  }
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
