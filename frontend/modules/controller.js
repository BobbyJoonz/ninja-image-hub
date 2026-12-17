import { S } from "./state.js";
import { $, toast } from "./dom.js";
import { api } from "./api.js";
import { renderAll, renderGallery } from "./views.js";

export function showAuth() {
  S.csrf = "";
  $("authScreen").hidden = false;
  $("app").hidden = true;
  clearInterval(S.poll);
  document
    .querySelectorAll("dialog[open]")
    .forEach((dialog) => dialog.open && dialog.close());
  document.dispatchEvent(new Event("ninja:session-lost"));
}

export function showApp() {
  $("authScreen").hidden = true;
  $("app").hidden = false;
  startPolling();
  document.dispatchEvent(new Event("ninja:session-ready"));
}

export function startPolling() {
  clearTimeout(S.poll);
  const tick = async () => {
    try {
      if (!document.hidden) await refreshData();
    } catch (e) {
      $("runtimeBadge").textContent = "● Connection interrupted";
    } finally {
      if (S.csrf) S.poll = setTimeout(tick, 7500);
    }
  };
  S.poll = setTimeout(tick, 7500);
}

export async function boot() {
  try {
    const a = await api("/api/auth/me");
    if (a.authenticated) {
      S.csrf = a.csrf;
      showApp();
      await refreshData();
    } else showAuth();
  } catch {
    showAuth();
  }
}

export function switchView(name) {
  S.view = name;
  if (name === "gallery")
    loadGallery(!S.galleryLoaded).catch((e) => toast(e.message, true));
  else if (name === "analytics" || name === "operations")
    refreshData().catch((e) => toast(e.message, true));
  document
    .querySelectorAll("[data-page]")
    .forEach((v) => (v.hidden = v.dataset.page !== name));
  document.querySelectorAll(".nav-link").forEach((b) => {
    const isActive = b.dataset.view === name;
    b.classList.toggle("active", isActive);
    if (isActive) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("viewCrumb").textContent =
    {
      overview: "Overview",
      accounts: "Accounts",
      studio: "Image Studio",
      jobs: "Jobs",
      gallery: "Gallery",
      analytics: "Analytics",
      operations: "Operations",
      settings: "Settings",
    }[name] || name;
  const reduce =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
  document.dispatchEvent(new CustomEvent("ninja:view", { detail: { view: name } }));
}

let pendingRefresh = null;
const REFRESH_ENDPOINTS = {
  overview: "/api/overview",
  accounts: "/api/accounts",
  jobs: "/api/jobs?limit=100",
  settings: "/api/settings",
  queue: "/api/queue",
  control: "/api/control",
  health: "/api/health",
};

export function refreshData(showToast = false) {
  if (pendingRefresh) return pendingRefresh;
  pendingRefresh = (async () => {
    const keys = Object.keys(REFRESH_ENDPOINTS);
    const results = await Promise.allSettled(
      keys.map((key) => api(REFRESH_ENDPOINTS[key])),
    );
    const failed = [];
    const next = {};
    results.forEach((result, index) => {
      if (result.status === "fulfilled") next[keys[index]] = result.value;
      else failed.push(result.reason);
    });
    if (failed.length && failed.some((err) => err && err.status === 401)) {
      throw failed.find((err) => err && err.status === 401);
    }
    if (failed.length === keys.length) throw failed[0];
    Object.assign(S, {
      overview: next.overview ?? S.overview,
      accounts: next.accounts ?? S.accounts,
      jobs: next.jobs ?? S.jobs,
      settings: next.settings ?? S.settings,
      queue: next.queue ?? S.queue,
      control: next.control ?? S.control,
      health: next.health ?? S.health,
    });
    try {
      if (S.view === "analytics" || !S.analytics.series)
        S.analytics = await api("/api/analytics?hours=" + S.analyticsHours);
    } catch (err) {
      failed.push(err);
    }
    try {
      if (S.view === "operations")
        S.audit = await api("/api/control/audit?limit=12");
    } catch (err) {
      failed.push(err);
    }
    const unauthorized = failed.find((err) => err && err.status === 401);
    if (unauthorized) throw unauthorized;
    renderAll();
    // Let Mission Control (alerts, live rail, activity) and an open job drawer react
    // to the freshly rendered data without duplicating the view renderers here.
    document.dispatchEvent(new CustomEvent("ninja:data"));
    // First successful refresh ends the skeleton phase (Bundle B).
    document.body.classList.remove("booting");
    const overviewAccounts = $("overviewAccounts");
    if (overviewAccounts) overviewAccounts.setAttribute("aria-busy", "false");
    if (showToast) {
      if (failed.length)
        toast(
          `Some panels could not refresh: ${failed[0].message || "request failed"}`,
          true,
        );
      else toast("Everything is up to date.");
    }
  })().finally(() => {
    pendingRefresh = null;
  });
  return pendingRefresh;
}

export async function loadGallery(reset = false) {
  const button = $("galleryMore");
  if (button.disabled) return;
  button.disabled = true;
  try {
    const page = await api(
      "/api/gallery?limit=24" +
        (!reset && S.galleryCursor
          ? "&cursor=" + encodeURIComponent(S.galleryCursor)
          : ""),
    );
    const unique = new Map(
      (reset ? [] : S.gallery).map((i) => [i.job_id + ":" + i.position, i]),
    );
    page.items.forEach((i) => unique.set(i.job_id + ":" + i.position, i));
    S.gallery = [...unique.values()];
    S.galleryCursor = page.next_cursor;
    S.galleryLoaded = true;
    renderGallery();
  } finally {
    button.disabled = false;
  }
}
