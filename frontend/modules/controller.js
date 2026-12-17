import { S } from "./state.js";
import { $, toast, prefersReducedMotion } from "./dom.js";
import { api } from "./api.js";
import { renderAll, renderGallery } from "./views.js";

function closeOpenDialogs() {
  if (typeof document.querySelectorAll !== "function") return;
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
}

export function showAuth() {
  S.csrf = "";
  S.accounts = [];
  S.jobs = [];
  closeOpenDialogs();
  $("authScreen").hidden = false;
  $("app").hidden = true;
  clearInterval(S.poll);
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

const VIEW_LABELS = {
  overview: "Overview",
  accounts: "Accounts",
  studio: "Image Studio",
  jobs: "Jobs",
  gallery: "Gallery",
  analytics: "Analytics",
  operations: "Operations",
  settings: "Settings",
};

let activeTransition = null;

function applyView(name) {
  document
    .querySelectorAll("[data-page]")
    .forEach((v) => (v.hidden = v.dataset.page !== name));
  document
    .querySelectorAll(".nav-link")
    .forEach((b) => {
      const isActive = b.dataset.view === name;
      b.classList.toggle("active", isActive);
      if (isActive) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
  const label = VIEW_LABELS[name] || name;
  $("viewCrumb").textContent = label;
  document.title = `${label} · Ninja Image Hub`;
  const announcer = $("a11yAnnouncer");
  if (announcer) announcer.textContent = `${label} view selected`;
  const reduceMotion = prefersReducedMotion();
  window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
  // Mission Control (alerts, queue rail, presets, onboarding, tour) reacts to the view change.
  document.dispatchEvent(new CustomEvent("ninja:view", { detail: { view: name } }));
}

export function switchView(name) {
  S.view = name;
  if (name === "gallery")
    loadGallery(!S.galleryLoaded).catch((e) => toast(e.message, true));
  else if (name === "analytics" || name === "operations")
    refreshData().catch((e) => toast(e.message, true));
  const reduceMotion = prefersReducedMotion();
  if (
    typeof document.startViewTransition === "function" &&
    !reduceMotion &&
    !document.hidden &&
    !activeTransition
  ) {
    try {
      // Phase 3 motion: native View Transitions cross-fade between views. The DOM
      // swap happens inside the callback (so the browser snapshots old/new states).
      const transition = document.startViewTransition(() => applyView(name));
      activeTransition = transition;
      const clear = () => {
        if (activeTransition === transition) activeTransition = null;
      };
      transition.finished.then(clear, clear);
      // Safety net: if a newer navigation superseded this transition before the
      // update callback ran, still paint the requested view.
      setTimeout(() => {
        const page = document.querySelector(`[data-page="${name}"]`);
        if (S.view === name && page && page.hidden) applyView(name);
      }, 240);
      return;
    } catch {
      /* fall through to an immediate swap */
    }
  }
  applyView(name);
}

let pendingRefresh = null;
let lastRefreshFailure = "";
const REFRESH_ENDPOINTS = [
  ["overview", "/api/overview"],
  ["accounts", "/api/accounts"],
  ["jobs", "/api/jobs?limit=100"],
  ["settings", "/api/settings"],
  ["queue", "/api/queue"],
  ["control", "/api/control"],
  ["health", "/api/health"],
  ["notices", "/api/notices"],
];
export function refreshData(showToast = false) {
  if (pendingRefresh) return pendingRefresh;
  pendingRefresh = (async () => {
    // One broken endpoint must not hide the others: settle every core request, then
    // render whatever succeeded. Auth failures are handled by showAuth (401 -> session-
    // expired event), so stale/partial data is never painted after a logout.
    const settled = await Promise.allSettled(
      REFRESH_ENDPOINTS.map(([, path]) => api(path)),
    );
    const fresh = {};
    const failures = [];
    settled.forEach((result, index) => {
      const [key, path] = REFRESH_ENDPOINTS[index];
      if (result.status === "fulfilled") fresh[key] = result.value;
      else
        failures.push({
          key,
          path,
          status: result.reason && result.reason.status,
          message: (result.reason && result.reason.message) || "Request failed",
        });
    });
    if (failures.some((failure) => failure.status === 401)) {
      // api.js already dispatched session-expired; calling showAuth here as well keeps
      // the state clean even when no listener is wired (e.g. unit tests).
      showAuth();
      return;
    }
    Object.assign(S, fresh);
    if (S.view === "analytics" || !S.analytics.series) {
      try {
        S.analytics = await api("/api/analytics?hours=" + S.analyticsHours);
      } catch (err) {
        failures.push({
          key: "analytics",
          path: "/api/analytics",
          status: err.status,
          message: err.message,
        });
      }
    }
    if (S.view === "operations") {
      try {
        S.audit = await api("/api/control/audit?limit=12");
      } catch (err) {
        failures.push({
          key: "audit",
          path: "/api/control/audit",
          status: err.status,
          message: err.message,
        });
      }
    }
    renderAll();
    // Let Mission Control (alerts, queue rail, activity, tour, an open job drawer) react
    // to the freshly rendered data without duplicating the renderers here.
    document.dispatchEvent(new CustomEvent("ninja:data"));
    // First successful refresh ends the skeleton phase (Bundle B).
    document.body.classList.remove("booting");
    const overviewAccounts = $("overviewAccounts");
    if (overviewAccounts) overviewAccounts.setAttribute("aria-busy", "false");
    if (failures.length) {
      const summary = failures.map((failure) => failure.key).join(", ");
      // Polling every 7.5s must not spam the same error toast; a changed failure set or a
      // manual refresh surfaces it immediately.
      if (showToast || summary !== lastRefreshFailure) {
        toast(
          `Some data could not be refreshed (${summary}): ${failures[0].message}`,
          true,
        );
        lastRefreshFailure = summary;
      }
      return;
    }
    lastRefreshFailure = "";
    if (showToast) toast("Everything is up to date.");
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
