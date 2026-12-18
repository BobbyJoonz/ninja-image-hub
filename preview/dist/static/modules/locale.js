// Locale-aware formatting for the UI (Phase 3 + RTL phase). Pure helpers are unit-tested;
// DOM access is guarded so the module can be imported in Node.
//
// English stays the default UI language. Choosing Persian sets the document direction to
// RTL (the whole layout mirrors: sidebar, tables, drawer, dialogs, mobile nav), formats
// numbers with Persian digits and dates with the Jalali calendar via Intl (fa-IR), and
// lets Vazirmatn render Persian text; prompts and account names already use dir="auto".

const STORAGE_KEY = "ninja.locale";
const memory = { locale: null };

export const LOCALES = [
  { id: "en", label: "English — Latin digits, Gregorian dates" },
  { id: "fa", label: "فارسی — ارقام فارسی، تاریخ شمسی" },
];

export function normalizeLocale(value) {
  return value === "fa" ? "fa" : "en";
}

/** Layout direction for a locale: Persian is a real RTL layout, not just digits. */
export function layoutDir(locale = getLocale()) {
  return normalizeLocale(locale) === "fa" ? "rtl" : "ltr";
}

export function getLocale() {
  if (memory.locale) return memory.locale;
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      memory.locale = normalizeLocale(stored);
      return memory.locale;
    }
  } catch {
    /* storage can be unavailable (private mode, Node tests) */
  }
  memory.locale = "en";
  return memory.locale;
}

/** Set the active locale. Persists by default and announces "ninja:locale". */
export function setLocale(value, { persist = true, notify = true } = {}) {
  const next = normalizeLocale(value);
  memory.locale = next;
  if (persist) {
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* ignore quota/security errors */
    }
  }
  if (typeof document !== "undefined" && document.documentElement) {
    document.documentElement.lang = next === "fa" ? "fa" : "en";
    document.documentElement.dir = layoutDir(next);
    if (notify && typeof document.dispatchEvent === "function")
      document.dispatchEvent(new Event("ninja:locale"));
  }
  return next;
}

/** BCP-47 tag used with Intl. */
export function localeTag(locale = getLocale()) {
  return normalizeLocale(locale) === "fa" ? "fa-IR" : "en-US";
}

function parseDate(value) {
  if (value == null) return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** Grouped integer/decimal formatting ("1,250" / "۱٬۲۵۰"). */
export function formatNumber(value, { locale = getLocale(), maximumFractionDigits } = {}) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  const options = {};
  if (maximumFractionDigits != null) options.maximumFractionDigits = maximumFractionDigits;
  try {
    return new Intl.NumberFormat(localeTag(locale), options).format(number);
  } catch {
    return String(number);
  }
}

/** Compact number for counters (1.2k-style stays readable in both locales). */
export function formatCompact(value, locale = getLocale()) {
  const number = Number(value || 0);
  if (!Number.isFinite(number)) return "—";
  if (normalizeLocale(locale) !== "fa") {
    return Math.round(number).toLocaleString("en-US");
  }
  try {
    if (Math.abs(number) >= 1000) {
      return new Intl.NumberFormat("fa-IR", {
        notation: "compact",
        maximumFractionDigits: 1,
      }).format(number);
    }
    return new Intl.NumberFormat("fa-IR").format(Math.round(number));
  } catch {
    return formatNumber(number, { locale });
  }
}

export function formatDate(value, locale = getLocale()) {
  const date = parseDate(value);
  if (!date) return "—";
  try {
    return new Intl.DateTimeFormat(localeTag(locale), {
      year: "numeric",
      month: normalizeLocale(locale) === "fa" ? "long" : "short",
      day: "numeric",
    }).format(date);
  } catch {
    return date.toISOString().slice(0, 10);
  }
}

export function formatDateTime(value, locale = getLocale()) {
  const date = parseDate(value);
  if (!date) return "—";
  try {
    return new Intl.DateTimeFormat(localeTag(locale), {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
  } catch {
    return date.toISOString();
  }
}

/** "just now" / "5m ago" / "3h ago" … in the active locale. */
export function relativeLabel(value, now = Date.now(), locale = getLocale()) {
  const date = parseDate(value);
  if (!date) return "—";
  const diff = Math.max(0, now - date.getTime());
  const sec = Math.floor(diff / 1000);
  const fa = normalizeLocale(locale) === "fa";
  const num = (n) => (fa ? formatNumber(n, { locale }) : String(n));
  if (sec < 45) return fa ? "همین حالا" : "just now";
  const min = Math.floor(sec / 60);
  if (min < 60) return fa ? `${num(Math.max(1, min))} دقیقه پیش` : `${Math.max(1, min)}m ago`;
  const hours = Math.floor(min / 60);
  if (hours < 24) return fa ? `${num(hours)} ساعت پیش` : `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return fa ? `${num(days)} روز پیش` : `${days}d ago`;
  return fa
    ? formatDate(date, locale)
    : date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}
