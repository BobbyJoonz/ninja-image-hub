// User interface preferences (Phase 3): contrast, density, motion and number/date locale.
// Persisted in localStorage; applied to <html data-*> so CSS can react without a reload.
import { LOCALES, getLocale, normalizeLocale, setLocale } from "./locale.js";
import { toast } from "./dom.js";
import { refreshData } from "./controller.js";

const KEYS = {
  contrast: "ninja.contrast",
  density: "ninja.density",
  motion: "ninja.motion",
};

const DEFAULTS = {
  contrast: "standard",
  density: "comfortable",
  motion: "system",
  locale: "en",
};

export function normalizePreferences(raw = {}) {
  return {
    contrast: raw.contrast === "high" ? "high" : "standard",
    density: raw.density === "compact" ? "compact" : "comfortable",
    motion: raw.motion === "reduce" ? "reduce" : "system",
    locale: normalizeLocale(raw.locale),
  };
}

function read(key, fallback) {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* ignore quota/security errors */
  }
}

export function getPreferences() {
  return normalizePreferences({
    contrast: read(KEYS.contrast, DEFAULTS.contrast),
    density: read(KEYS.density, DEFAULTS.density),
    motion: read(KEYS.motion, DEFAULTS.motion),
    locale: getLocale(),
  });
}

export function applyPreferences(prefs = getPreferences()) {
  const normalized = normalizePreferences(prefs);
  if (typeof document === "undefined") return normalized;
  const root = document.documentElement;
  root.dataset.contrast = normalized.contrast;
  root.dataset.density = normalized.density;
  root.dataset.motion = normalized.motion;
  if (normalized.locale !== getLocale())
    setLocale(normalized.locale, { persist: true, notify: false });
  root.lang = normalized.locale === "fa" ? "fa" : "en";
  root.dir = normalized.locale === "fa" ? "rtl" : "ltr";
  return normalized;
}

/** Persist + apply one preference; re-renders locale-dependent values when needed. */
export function updatePreference(name, value) {
  const prefs = getPreferences();
  if (name in KEYS) {
    prefs[name] = value;
    write(KEYS[name], normalizePreferences({ [name]: value })[name]);
  } else if (name === "locale") {
    prefs.locale = normalizeLocale(value);
    setLocale(prefs.locale, { persist: true, notify: false });
  } else {
    return getPreferences();
  }
  const applied = applyPreferences(prefs);
  document.dispatchEvent(
    new CustomEvent("ninja:prefs", { detail: { name, value: applied[name] } }),
  );
  if (name === "locale") {
    document.dispatchEvent(new Event("ninja:locale"));
    refreshData().catch(() => {});
    toast(
      applied.locale === "fa"
        ? "اعداد و تاریخ‌ها حالا فارسی نمایش داده می‌شوند."
        : "Numbers and dates are back to English formatting.",
    );
  }
  return applied;
}

export function renderPreferences() {
  const prefs = getPreferences();
  const contrast = document.getElementById("prefContrast");
  const density = document.getElementById("prefDensity");
  const motion = document.getElementById("prefMotion");
  const locale = document.getElementById("localeSelect");
  if (contrast) contrast.value = prefs.contrast;
  if (density) density.value = prefs.density;
  if (motion) motion.value = prefs.motion;
  if (locale) locale.value = prefs.locale;
  return prefs;
}

export function initPreferences() {
  applyPreferences();
  const locale = document.getElementById("localeSelect");
  if (locale && locale.options.length === 0) {
    locale.innerHTML = LOCALES.map(
      (item) => `<option value="${item.id}">${item.label}</option>`,
    ).join("");
  }
  renderPreferences();
  for (const [id, name] of [
    ["prefContrast", "contrast"],
    ["prefDensity", "density"],
    ["prefMotion", "motion"],
    ["localeSelect", "locale"],
  ]) {
    document.getElementById(id)?.addEventListener("change", (event) => {
      updatePreference(name, event.target.value);
    });
  }
}
