// Pure Mission-Control models: no DOM, no network. Unit-tested in tests/frontend.test.mjs.

export const VIEWS = [
  { view: "overview", label: "Overview", icon: "overview" },
  { view: "analytics", label: "Analytics", icon: "analytics" },
  { view: "operations", label: "Operations", icon: "operations" },
  { view: "accounts", label: "Accounts", icon: "accounts" },
  { view: "studio", label: "Image Studio", icon: "studio" },
  { view: "jobs", label: "Jobs", icon: "jobs" },
  { view: "gallery", label: "Gallery", icon: "gallery" },
  { view: "settings", label: "Settings", icon: "settings" },
];

export const REASONS = {
  dispatch_paused: {
    label: "Dispatch paused globally",
    tone: "bad",
    icon: "pause",
    action: { kind: "ux", value: "resume-dispatch", label: "Resume dispatch" },
  },
  disk_low: {
    label: "Disk below the safety floor",
    tone: "bad",
    icon: "alert",
    action: { kind: "go", value: "operations", label: "Open Operations" },
  },
  account_paused: {
    label: "Account dispatch paused",
    tone: "bad",
    icon: "pause",
    action: { kind: "action", value: "resume-dispatch", label: "Resume account", perAccount: true },
  },
  identity_blocked: {
    label: "Account identity needs verification",
    tone: "bad",
    icon: "alert",
    action: { kind: "action", value: "details", label: "Review account", perAccount: true },
  },
  cooldown: {
    label: "Account cooling down after a rate limit",
    tone: "warn",
    icon: "clock",
  },
  worker_stopped: {
    label: "Worker is stopped",
    tone: "bad",
    icon: "stop",
    action: { kind: "action", value: "start", label: "Start worker", perAccount: true },
  },
  waking_worker: {
    label: "Waking the worker",
    tone: "info",
    icon: "loading",
  },
  account_busy: {
    label: "Account is at its parallel limit",
    tone: "info",
    icon: "clock",
  },
  queue_busy: {
    label: "All global dispatch slots are busy",
    tone: "info",
    icon: "clock",
  },
  waiting: {
    label: "Waiting for the next dispatch tick",
    tone: "info",
    icon: "hourglass",
  },
  // Canonical server codes (hub/jobs.py::queue_reason) that the UI also understands:
  account_archived: {
    label: "Account is missing or archived",
    tone: "bad",
    icon: "archive",
    action: { kind: "go", value: "accounts", label: "Open Accounts" },
  },
  worker_starting: {
    label: "Worker is starting",
    tone: "info",
    icon: "loading",
  },
  waiting_capacity: {
    label: "Waiting for a free dispatch slot",
    tone: "info",
    icon: "clock",
  },
  unknown: {
    label: "Queue reason unavailable",
    tone: "warn",
    icon: "alert",
  },
};

const BLOCKING = new Set([
  "dispatch_paused",
  "disk_low",
  "account_archived",
  "account_paused",
  "identity_blocked",
  "worker_stopped",
  "cooldown",
]);

function parseTime(value) {
  if (!value) return NaN;
  const t = Date.parse(value);
  return Number.isNaN(t) ? NaN : t;
}

/** Account-level block code in the same precedence the dispatcher/queue reasons use. */
export function accountBlockCode(acc, now = Date.now()) {
  if (!acc) return "missing_account";
  if (acc.archived_at) return "archived";
  if (Number(acc.dispatch_enabled) === 0) return "account_paused";
  if (["mismatch", "workspace_changed"].includes(acc.identity_state)) return "identity_blocked";
  const until = parseTime(acc.cooldown_until);
  if (!Number.isNaN(until) && until > now) return "cooldown";
  return null;
}

/** Group queued jobs by their server-provided queue_reason (fallback: account state). */
export function queueGroups(jobs = [], accounts = [], now = Date.now()) {
  const byId = Object.fromEntries(accounts.map((a) => [a.id, a]));
  const groups = new Map();
  for (const job of jobs || []) {
    if (job.status !== "queued") continue;
    let reason = job.queue_reason || null;
    if (!reason) {
      const acc = byId[job.account_id];
      const block = accountBlockCode(acc, now);
      reason =
        block === "account_paused" || block === "identity_blocked" || block === "cooldown"
          ? block
          : block === "archived"
            ? "account_archived"
            : acc && acc.runtime === "stopped"
              ? "worker_stopped"
              : "waiting";
    }
    const meta = REASONS[reason] || REASONS.waiting;
    let group = groups.get(reason);
    if (!group) {
      group = {
        code: reason,
        label: meta.label,
        tone: meta.tone,
        icon: meta.icon,
        jobs: [],
        accounts: [],
        message: job.queue_message || job.queue_reason_text || "",
        action: meta.action || null,
      };
      groups.set(reason, group);
    }
    group.jobs.push(job);
    if (job.account_id && !group.accounts.includes(job.account_id)) group.accounts.push(job.account_id);
    const readable = job.queue_message || job.queue_reason_text || "";
    if (!group.message && readable) group.message = readable;
  }
  const order = { bad: 0, warn: 1, info: 2 };
  return [...groups.values()].sort(
    (a, b) =>
      (order[a.tone] ?? 3) - (order[b.tone] ?? 3) ||
      b.jobs.length - a.jobs.length ||
      a.label.localeCompare(b.label),
  );
}

export function queueSummary(jobs = [], accounts = [], now = Date.now()) {
  const groups = queueGroups(jobs, accounts, now);
  return {
    total: groups.reduce((sum, g) => sum + g.jobs.length, 0),
    blocked: groups.filter((g) => BLOCKING.has(g.code)).reduce((sum, g) => sum + g.jobs.length, 0),
    groups,
  };
}

export function formatAge(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
  return `${Math.floor(s / 86400)}d ${Math.floor((s % 86400) / 3600)}h`;
}

/**
 * Derive operator alerts from health counters + account/job state.
 * Action shapes: {kind:"go", value:view, label} | {kind:"action", value, id, label}
 * | {kind:"ux", value, id, label}.
 */
export function deriveAlerts({ health = {}, accounts = [], jobs = [], now = Date.now() } = {}) {
  const alerts = [];
  const active = (accounts || []).filter((a) => !a.archived_at);

  if (health.disk_low) {
    alerts.push({
      id: "disk_low",
      tone: "bad",
      icon: "alert",
      title: "Disk is below the safety floor",
      detail: `${health.disk_free_mb == null ? "Free space unknown" : `${health.disk_free_mb} MB free`} — new dispatch is paused. Originals are never deleted to make room.`,
      actions: [{ kind: "go", value: "operations", label: "Open Operations" }],
    });
  }
  if (health.dispatch_paused) {
    alerts.push({
      id: "dispatch_paused",
      tone: "warn",
      icon: "pause",
      title: "Dispatch is paused",
      detail: "New jobs wait in the queue; running jobs continue.",
      actions: [
        { kind: "ux", value: "resume-dispatch", label: "Resume dispatch" },
        { kind: "go", value: "operations", label: "Operations" },
      ],
    });
  }

  const blocked = active.filter((a) =>
    ["mismatch", "workspace_changed"].includes(a.identity_state),
  );
  if (blocked.length || Number(health.accounts_identity_blocked) > 0) {
    const first = blocked[0];
    const n = blocked.length || Number(health.accounts_identity_blocked) || 0;
    alerts.push({
      id: "identity_blocked",
      tone: "bad",
      icon: "alert",
      title: `${n} account${n > 1 ? "s" : ""} blocked by an identity check`,
      detail: "Dispatch is stopped for the affected account(s) until the signed-in identity is verified or confirmed.",
      actions: [
        { kind: "go", value: "accounts", label: "Review accounts" },
        ...(first
          ? [{ kind: "ux", value: "verify-identity", id: first.id, label: `Verify ${first.name}` }]
          : []),
      ],
    });
  }

  const summary = queueSummary(jobs, accounts, now);
  const healthStuck = Number(health.queued_stuck) || 0;
  const stuck = summary.blocked || healthStuck;
  if (stuck > 0) {
    const parts = summary.groups
      .filter((g) => BLOCKING.has(g.code))
      .map((g) => `${g.label} (${g.jobs.length})`);
    const first = summary.groups.find((g) => BLOCKING.has(g.code));
    const actions = [{ kind: "go", value: "jobs", label: "Open Jobs" }];
    if (first?.action) {
      const accId = first.accounts?.[0];
      if (first.action.kind === "action" && accId)
        actions.unshift({ kind: "action", value: first.action.value, id: accId, label: first.action.label });
      else if (first.action.kind === "ux") actions.unshift({ kind: "ux", value: first.action.value, label: first.action.label });
      else if (first.action.kind === "go") actions.unshift({ kind: "go", value: first.action.value, label: first.action.label });
    }
    alerts.push({
      id: "queued_stuck",
      tone: "bad",
      icon: "hourglass",
      title: `${Math.max(stuck, summary.total)} queued job${Math.max(stuck, summary.total) > 1 ? "s" : ""} blocked`,
      detail: parts.length
        ? parts.join(" · ")
        : "Queued jobs are waiting on paused or blocked accounts.",
      actions,
    });
  }

  for (const acc of active.filter((a) => a.session_blocker && a.session !== "connected").slice(0, 2)) {
    alerts.push({
      id: `blocker:${acc.id}`,
      tone: "warn",
      icon: "login",
      title: `${acc.name}: login blocker “${acc.session_blocker}”`,
      detail: "Gateways reports the browser session is not usable. Open Login to complete verification or update credentials.",
      actions: [
        { kind: "action", value: "login", id: acc.id, label: "Open Login" },
        { kind: "ux", value: "verify-identity", id: acc.id, label: "Verify identity" },
      ],
    });
  }

  if (Number(health.unresolved_unknown) > 0) {
    const n = Number(health.unresolved_unknown);
    alerts.push({
      id: "unresolved_unknown",
      tone: "warn",
      icon: "alert",
      title: `${n} unknown job${n > 1 ? "s" : ""} need a verdict`,
      detail: "The upstream outcome is uncertain. Nothing is retried automatically — reconcile manually in Jobs → Problems.",
      actions: [{ kind: "ux", value: "open-problems", label: "Open Problems" }],
    });
  }

  if (Number(health.oldest_queued_age_sec) >= 300) {
    alerts.push({
      id: "queue_age",
      tone: "info",
      icon: "clock",
      title: `Oldest queued job has waited ${formatAge(health.oldest_queued_age_sec)}`,
      detail: "Check queue reasons in Jobs or free a dispatch slot.",
      actions: [{ kind: "go", value: "jobs", label: "Open Jobs" }],
    });
  }

  if (Number(health.accounts_plan_expiring) > 0) {
    const n = Number(health.accounts_plan_expiring);
    alerts.push({
      id: "plan_expiring",
      tone: "info",
      icon: "clock",
      title: `${n} account plan${n > 1 ? "s" : ""} expire within 3 days`,
      detail: "Refresh the plan or renew upstream before generation starts failing.",
      actions: [{ kind: "go", value: "accounts", label: "Open Accounts" }],
    });
  }

  const toneOrder = { bad: 0, warn: 1, info: 2 };
  return alerts.sort((a, b) => (toneOrder[a.tone] ?? 3) - (toneOrder[b.tone] ?? 3));
}

function shortId(id) {
  return String(id || "").slice(0, 8);
}

function snippet(text, max = 56) {
  const value = String(text || "").replace(/\s+/g, " ").trim();
  return value.length > max ? value.slice(0, max - 1) + "…" : value;
}

/** All command-palette entries (views, actions, presets, accounts, recent jobs). */
export function paletteEntries({
  accounts = [],
  jobs = [],
  presets = [],
  dispatchPaused = false,
  view = "overview",
} = {}) {
  const entries = [];
  for (const v of VIEWS) {
    entries.push({
      id: `view:${v.view}`,
      group: "Navigate",
      label: v.label,
      hint: v.view === view ? "current view" : "View",
      icon: v.icon,
      run: { kind: "view", value: v.view },
    });
  }
  entries.push({
    id: "ux:refresh",
    group: "Actions",
    label: "Refresh data",
    hint: "Sync now",
    icon: "refresh",
    run: { kind: "ux", value: "refresh" },
  });
  entries.push({
    id: "ux:toggle-dispatch",
    group: "Actions",
    label: dispatchPaused ? "Resume dispatch" : "Pause dispatch",
    hint: dispatchPaused ? "Start dispatching queued jobs" : "Hold new jobs only",
    icon: dispatchPaused ? "play" : "pause",
    run: { kind: "ux", value: "toggle-dispatch" },
  });
  entries.push({
    id: "ux:open-problems",
    group: "Actions",
    label: "Show problem jobs",
    hint: "Failed, unknown, rate-limited",
    icon: "alert",
    run: { kind: "ux", value: "open-problems" },
  });
  entries.push({
    id: "ux:new-preset",
    group: "Actions",
    label: "Save current prompt as preset",
    hint: "Studio library",
    icon: "sparkles",
    run: { kind: "ux", value: "save-preset" },
  });
  entries.push({
    id: "ux:open-tour",
    group: "Actions",
    label: "Run quick tour",
    hint: "Guided walkthrough",
    icon: "sparkles",
    run: { kind: "ux", value: "open-tour" },
  });
  entries.push({
    id: "ux:open-help",
    group: "Actions",
    label: "Help & keyboard shortcuts",
    hint: "Reference",
    icon: "logs",
    run: { kind: "ux", value: "open-help" },
  });
  entries.push({
    id: "ux:show-checklist",
    group: "Actions",
    label: "Show setup checklist",
    hint: "Onboarding",
    icon: "check",
    run: { kind: "ux", value: "show-checklist" },
  });
  for (const preset of presets || []) {
    entries.push({
      id: `preset:${preset.id}`,
      group: "Presets",
      label: preset.name,
      hint: "Apply preset",
      icon: "sparkles",
      run: { kind: "preset", value: preset.id },
    });
  }
  for (const acc of accounts || []) {
    if (acc.archived_at) continue;
    entries.push({
      id: `account:${acc.id}`,
      group: "Accounts",
      label: acc.name,
      hint: `${acc.runtime || "stopped"} · ${acc.session || "unknown"}`,
      icon: "account",
      run: { kind: "ux", value: "open-account", id: acc.id },
    });
  }
  for (const job of (jobs || []).slice(0, 10)) {
    entries.push({
      id: `job:${job.id}`,
      group: "Recent jobs",
      label: snippet(job.prompt, 64) || shortId(job.id),
      hint: `${job.status} · ${shortId(job.id)}`,
      icon: "jobs",
      run: { kind: "ux", value: "open-job", id: job.id },
    });
  }
  return entries;
}

export function filterPaletteEntries(entries, query, limit = 40) {
  const q = String(query || "").trim().toLowerCase();
  if (!q) return entries.slice(0, limit);
  const terms = q.split(/\s+/).filter(Boolean);
  const scored = [];
  for (const entry of entries) {
    const hay = `${entry.label} ${entry.hint || ""} ${entry.group || ""}`.toLowerCase();
    if (!terms.every((term) => hay.includes(term))) continue;
    const label = entry.label.toLowerCase();
    const score = label.startsWith(q) ? 0 : label.includes(q) ? 1 : 2;
    scored.push({ entry, score });
  }
  scored.sort((a, b) => a.score - b.score);
  return scored.slice(0, limit).map((item) => item.entry);
}
