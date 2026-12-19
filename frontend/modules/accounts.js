import { S } from "./state.js";
import { $, esc, toast } from "./dom.js";
import { api } from "./api.js";
import {
  projectLabel,
  identityBlocked,
  dispatchEnabled,
} from "./views.js";
import { refreshData, switchView } from "./controller.js";
import { initLoginDialog, openLoginDialog } from "./account_login.js";
import { initResolveDialog, openResolveDialog } from "./resolve_dialog.js";
import { planSummary } from "./account_shared.js";
import { formatDate, formatDateTime } from "./locale.js";

export { initLoginDialog, openLoginDialog, initResolveDialog, openResolveDialog };

let detailsAccountId = null;

function fmtDay(value) {
  if (!value) return "—";
  return formatDate(value);
}

function detailRow(label, valueHtml) {
  return `<div class="detail-row"><span class="detail-label">${label}</span><span class="detail-value">${valueHtml}</span></div>`;
}

function clearAccountFormError() {
  const el = $("accountFormError");
  if (!el) return;
  el.textContent = "";
  el.hidden = true;
}

function identityStateChip(state, a) {
  state = state || "unknown";
  if (state === "verified" || state === "confirmed")
    return `<span class="chip good">${esc(state)}</span>`;
  if (state === "mismatch" || state === "workspace_changed")
    return `<span class="chip bad">identity blocked</span> <span class="fine-print">${esc(state.replace("_", " "))}</span>`;
  if (a && a.identity_email)
    return '<span class="chip muted">not verified</span> <span class="fine-print">no expected e-mail set</span>';
  return '<span class="chip muted">not checked yet</span>';
}

function expectedIdentityText(acc) {
  const label = String(acc.email_label || "").trim();
  if (label.includes("@"))
    return `${esc(label)} <span class="fine-print">(email label)</span>`;
  if (acc.auto_login_configured)
    return 'saved auto-login e-mail <span class="fine-print">(not shown here)</span>';
  return '<span class="fine-print">not configured — set an email label or save auto-login</span>';
}

function identityHelpText(acc) {
  const state = acc.identity_state || "unknown";
  if (state === "mismatch")
    return "Dispatch for this account is blocked until the signed-in account matches the expected e-mail. Open Login, sign in with the right account, then Verify now.";
  if (state === "workspace_changed")
    return "The active workspace changed. Dispatch is blocked; confirm this is intended or sign in again.";
  if (state === "unknown" && acc.identity_email)
    return "The signed-in e-mail was detected but no expected e-mail is configured, so it cannot be verified. Set an email label or save auto-login for this account.";
  if (state === "unknown")
    return "No identity has been detected yet. Verify now reads it from the browser.";
  if (state === "verified")
    return "The signed-in e-mail matches the expected one; dispatch is allowed.";
  if (state === "confirmed") return "You confirmed this is the right account.";
  return "";
}

function cooldownDetail(a) {
  if (!a.cooldown_until) return "—";
  const until = new Date(a.cooldown_until);
  if (Number.isNaN(until.getTime())) return esc(String(a.cooldown_until));
  if (until.getTime() > Date.now())
    return `<span class="chip warn">cooldown active until ${esc(formatDateTime(until))}</span>`;
  return `<span class="fine-print">expired ${esc(formatDateTime(until))}</span>`;
}

function planSourceText(plan) {
  if (!plan) return "—";
  if (plan.source === "chatgpt-settings-page")
    return plan.workspace_plan ? "Settings page (workspace plan)" : "Settings page";
  if (plan.source === "chatgpt-account-entitlement") return "ChatGPT account API";
  return esc(plan.source || "—");
}

function planWorkspaceText(plan) {
  if (!plan) return "—";
  if (!plan.workspace_id) return plan.workspace_plan ? "workspace" : "personal";
  return `<code>${esc(String(plan.workspace_id).slice(0, 8))}</code>${plan.workspace_plan ? " · workspace" : " · personal"}`;
}
function planChip(plan, planLabel, checkedAt) {
  if (!plan) {
    const when = checkedAt ? ` · checked ${fmtDay(checkedAt)}` : "";
    return `<span class="chip muted">not detected yet</span><span class="fine-print">${when}</span>`;
  }
  const tone = plan.is_free ? "warn" : "good";
  const bits = [String(plan.label || plan.plan || "unknown").toUpperCase()];
  if (plan.is_free) bits.push("no active subscription");
  if (plan.days_left != null) bits.push(`${plan.days_left} day(s) left`);
  return `<span class="chip ${tone}">${esc(bits.join(" · "))}</span>`;
}

function renewalText(plan) {
  if (!plan) return "—";
  if (plan.ends_at) return `${fmtDay(plan.ends_at)} (ends)`;
  if (plan.renews_at) return `${fmtDay(plan.renews_at)} (next renewal)`;
  if (plan.workspace_plan) return "managed by the workspace — not exposed to members";
  return plan.active ? "unknown" : "no renewal — free plan";
}

function projectLink(url) {
  if (!url) return '<span class="fine-print">normal chat list</span>';
  const label = esc(projectLabel(url));
  return `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
}

export function openAccountDetails(id) {
  const a = S.accounts.find((x) => x.id === id);
  if (!a) return;
  detailsAccountId = id;
  $("accountDetailsTitle").textContent = a.name;
  const plan = a.plan || null;
  const blocked = identityBlocked(a);
  const detectedEmail = a.identity_email ? esc(a.identity_email) : "not checked yet";
  const expectedHint = a.email_label
    ? `<div class="fine-print">expected: ${esc(a.email_label)}</div>`
    : "";
  const confirmAttrs = a.identity_email
    ? ' title="Confirm this is the intended account"'
    : ' disabled title="Verify the account first: no signed-in e-mail detected yet"';
  $("accountDetailsBody").innerHTML = `
    <div class="detail-grid">
      <section class="detail-section">
        <h3>ChatGPT account</h3>
        ${detailRow("Plan", planChip(plan, a.plan_label, a.plan_checked_at))}
        ${detailRow("Renewal / expiry", esc(renewalText(plan)))}
        ${detailRow("Plan checked", a.plan_checked_at ? esc(fmtDay(a.plan_checked_at)) : "never")}
        ${detailRow("Plan source", planSourceText(plan))}
        ${detailRow("Workspace", planWorkspaceText(plan))}
        ${detailRow("Session", `<span class="pill ${esc(a.session)}">${esc(a.session)}</span>${a.session_blocker ? ` <span class="chip warn">${esc(a.session_blocker)}</span>` : ""}`)}
        ${detailRow("Browser session", plan && plan.session_expires ? esc(fmtDay(plan.session_expires)) : "—")}
        ${detailRow("Project", projectLink(a.project_url))}
        ${detailRow("Credentials", a.auto_login_configured ? "auto-login saved" : "manual / remote login")}
      </section>
      <section class="detail-section">
        <h3>Identity</h3>
        ${detailRow("Signed-in e-mail", `${detectedEmail}${expectedHint}`)}
        ${detailRow("Expected e-mail", expectedIdentityText(a))}
        ${detailRow("Workspace", a.identity_workspace ? `<code>${esc(String(a.identity_workspace).slice(0, 8))}</code>` : "—")}
        ${detailRow("Checked", a.identity_checked_at ? esc(fmtDay(a.identity_checked_at)) : "never")}
        ${detailRow("State", identityStateChip(a.identity_state, a))}
        ${identityHelpText(a) ? `<p class="fine-print">${esc(identityHelpText(a))}</p>` : ""}
        <div class="detail-actions detail-actions-inline">
          <button type="button" class="btn secondary btn-small" data-detail-action="verify-identity">Verify now</button>
          <button type="button" class="btn secondary btn-small" data-detail-action="confirm-identity"${confirmAttrs}>This is the right account</button>
        </div>
      </section>
      <section class="detail-section detail-section-wide">
        <h3>Runtime</h3>
        ${detailRow("Status", `<span class="pill ${esc(a.runtime)}">● ${esc(a.runtime)}</span>`)}
        ${detailRow("Memory", a.memory_mb == null ? "—" : esc(`${a.memory_mb} MiB`))}
        ${detailRow("Parallel jobs", esc(String(a.parallel_limit || 1)))}
        ${detailRow("Worker / dispatch", esc([a.capacity?.health || "unknown", a.capacity?.blocked || (a.capacity?.enabled ? "enabled" : "off")].join(" · ")))}
        ${detailRow("Provider quota", "Not reported")}
        ${detailRow("Local grant left (UTC)", a.capacity?.local_limit == null ? "—" : esc(a.capacity.local_remaining + " / " + a.capacity.local_limit))}
        ${detailRow("Next eligibility check", esc(a.capacity?.retry_after || "—"))}
        ${detailRow("Worker RSS / peak (MiB)", esc([a.capacity?.rss_mb ?? "—", a.capacity?.peak_rss_mb ?? "—"].join(" / ")))}
        ${detailRow("Dispatch", blocked ? '<span class="chip warn">blocked by identity</span>' : dispatchEnabled(a) ? "on" : "paused")}
        ${detailRow("Cooldown", cooldownDetail(a))}
        ${detailRow("Autostart", a.autostart ? "on" : "off")}
        ${detailRow("Display", a.display ? `<code>${esc(a.display)}</code>` : "—")}
        ${detailRow("Restart required", a.restart_required ? '<span class="chip warn">yes</span>' : "no")}
      </section>
    </div>
    <div class="detail-actions">
      <button type="button" class="btn secondary btn-small" data-detail-action="refresh-plan">Refresh plan</button>
      <button type="button" class="btn secondary btn-small" data-detail-action="login">Login</button>
      <button type="button" class="btn secondary btn-small" data-detail-action="edit">Edit</button>
      <button type="button" class="btn secondary btn-small" data-detail-action="logs">Logs</button>
      <button type="button" class="btn secondary btn-small" data-detail-action="toggle">${a.runtime === "stopped" ? "Start" : "Stop"}</button>
    </div>`;
  $("accountDetailsDialog").showModal();
}

async function detailAction(action) {
  if (!detailsAccountId) return;
  const acc = S.accounts.find((x) => x.id === detailsAccountId);
  try {
    if (action === "refresh-plan") {
      await api(`/api/accounts/${detailsAccountId}/plan`);
      toast("Plan refreshed from ChatGPT.");
      await refreshData(true);
      openAccountDetails(detailsAccountId);
      return;
    }
    if (action === "verify-identity") {
      await api(`/api/accounts/${detailsAccountId}/identity/verify`, {
        method: "POST",
      });
      toast("Identity read from the browser.");
      await refreshData(true);
      return openAccountDetails(detailsAccountId);
    }
    if (action === "confirm-identity") {
      if (!acc || !acc.identity_email) {
        toast(
          "Verify the account identity first: no signed-in e-mail has been detected yet.",
          true,
        );
        return;
      }
      await api(`/api/accounts/${detailsAccountId}/identity/confirm`, {
        method: "POST",
      });
      toast("Identity confirmed for this account.");
      await refreshData(true);
      return openAccountDetails(detailsAccountId);
    }
    $("accountDetailsDialog").close();
    if (action === "login") return openLoginDialog(detailsAccountId);
    if (action === "edit") return openEdit(detailsAccountId);
    if (action === "logs") return onAccountAction("logs", detailsAccountId);
    if (action === "toggle") {
      const verb = acc && acc.runtime === "stopped" ? "start" : "stop";
      await api(`/api/accounts/${detailsAccountId}/${verb}`, { method: "POST" });
      toast(verb === "start" ? "Worker starting." : "Worker stopped.");
      await refreshData(true);
      return;
    }
  } catch (err) {
    toast(err.message, true);
  }
}

export function initAccountDetails() {
  $("closeAccountDetails").addEventListener("click", () =>
    $("accountDetailsDialog").close(),
  );
  $("accountDetailsBody").addEventListener("click", (event) => {
    const button = event.target.closest("[data-detail-action]");
    if (button) detailAction(button.dataset.detailAction);
  });
}

const PLAN_TONE = (plan) => {
  if (!plan) return "";
  if (plan.is_free) return "warn";
  if (plan.days_left != null && plan.days_left <= 3) return "warn";
  return "good";
};

function statusChips(acc) {
  const chips = [];
  const runtime = acc.runtime || "stopped";
  const runtimeTone =
    runtime === "online" ? "good" : runtime === "starting" ? "warn" : "";
  chips.push(
    `<span class="chip ${runtimeTone}"><span class="dot ${runtimeTone}"></span>${esc(runtime)}</span>`,
  );
  if (acc.session && acc.session !== "unknown")
    chips.push(
      `<span class="chip ${acc.session === "connected" ? "good" : "warn"}">${esc(acc.session)}</span>`,
    );
  const plan = acc.plan;
  if (plan) {
    const days = plan.days_left != null ? ` · ${plan.days_left}d` : "";
    chips.push(
      `<span class="chip ${PLAN_TONE(plan)}">${esc(String(plan.label || plan.plan).toUpperCase())}${days}</span>`,
    );
  }
  if (acc.project_url) chips.push('<span class="chip muted">project</span>');
  if (acc.auto_login_configured) chips.push('<span class="chip muted">auto-login</span>');
  if (identityBlocked(acc)) {
    chips.push('<span class="chip warn">identity blocked</span>');
  } else if (
    acc.identity_state === "verified" ||
    acc.identity_state === "confirmed"
  ) {
    chips.push(`<span class="chip good">identity ${esc(acc.identity_state)}</span>`);
  }
  if (!dispatchEnabled(acc))
    chips.push('<span class="chip muted">dispatch paused</span>');
  return chips.join("");
}

function renderExistingAccounts() {
  const list = $("existingAccounts");
  if (!list) return;
  const accounts = (S.accounts || []).filter((a) => !a.archived_at);
  $("existingCount").textContent = String(accounts.length);
  if (!accounts.length) {
    list.innerHTML =
      '<p class="existing-empty">No accounts yet — this will be the first one.</p>';
    return;
  }
  list.innerHTML = accounts
    .map(
      (a) => `
      <div class="existing-row${a.plan && a.plan.is_free ? " is-free" : ""}">
        <span class="existing-name">${esc(a.name)}</span>
        <span class="existing-chips">${statusChips(a)}</span>
      </div>`,
    )
    .join("");
}

export async function onAccountAction(action, id) {
  try {
    if (action === "add") {
      openAdd();
      return;
    }
    if (action === "edit") {
      openEdit(id);
      return;
    }
    if (action === "details") {
      openAccountDetails(id);
      return;
    }
    if (action === "login") {
      openLoginDialog(id);
      return;
    }
    if (action === "cancel-queued") {
      const acc = S.accounts.find((a) => a.id === id);
      if (
        !confirm(
          `Cancel every queued job for ${acc?.name || "this account"}? Running jobs are untouched and stay accounted for.`,
        )
      )
        return;
      const result = await api(`/api/accounts/${id}/cancel-queued`, {
        method: "POST",
      });
      toast(`${result.canceled || 0} queued job(s) canceled.`);
      await refreshData();
      return;
    }
    if (action === "pause-dispatch" || action === "resume-dispatch") {
      await api(
        `/api/accounts/${id}/dispatch/${action === "pause-dispatch" ? "pause" : "resume"}`,
        { method: "POST" },
      );
      toast(
        action === "pause-dispatch"
          ? "This account will receive no new jobs."
          : "Account dispatch resumed; cooldown still applies.",
      );
      await refreshData();
      return;
    }
    if (action === "logs") {
      const acc = S.accounts.find((a) => a.id === id);
      $("logsTitle").textContent = (acc?.name || "Worker") + " logs";
      $("logsContent").textContent = "Loading…";
      $("logsDialog").showModal();
      const data = await api(`/api/accounts/${id}/logs`);
      $("logsContent").textContent = data.logs;
      return;
    }
    if (action === "archive") {
      if (
        !confirm(
          "Archive this account? Worker will stop, and all jobs/images/session files stay safe. You can restore it later.",
        )
      )
        return;
      await api(`/api/accounts/${id}/archive`, { method: "POST" });
      toast("Account archived. Data preserved.");
    } else if (action === "restore") {
      await api(`/api/accounts/${id}/restore`, { method: "POST" });
      toast("Account restored. Start and verify login.");
    } else if (action === "purge") {
      const acc = S.accounts.find((a) => a.id === id);
      if (!acc) return;
      const phrase = "DELETE " + acc.name;
      const confirmation = prompt(
        "PERMANENT REMOVAL\n\nThis deletes local session files, related jobs and images. Cannot undo.\n\nType exactly: " +
          phrase,
      );
      if (confirmation === null) return;
      await api(`/api/accounts/${id}/purge`, {
        method: "POST",
        body: JSON.stringify({ confirmation }),
      });
      toast("Account and all local data removed.");
    } else if (action === "delete-job") {
      if (
        !confirm(
          "Cancel queued work or delete the finished job and its outputs? This cannot be undone.",
        )
      )
        return;
      await api(`/api/jobs/${id}`, { method: "DELETE" });
      toast("Job and image deleted.");
    } else if (action === "resolve-job") {
      openResolveDialog(id);
      return;
    } else {
      await api(`/api/accounts/${id}/${action}`, { method: "POST" });
      toast(
        action === "start" ? "Worker startup requested." : "Worker stopped.",
      );
    }
    await refreshData();
  } catch (e) {
    toast(e.message, true);
  }
}

export function openAdd() {
  S.editingAccountId = null;
  clearAccountFormError();
  $("addForm").reset();
  $("accAutostart").checked = false;
  $("accParallel").value = "2";
  $("accProject").value = "";
  $("detectedPlan").textContent = "Detected plan: — (available after the first refresh)";
  $("detectedPlanRow").hidden = true;
  $("existingAccountsSection").hidden = false;
  renderExistingAccounts();
  $("accountDialogTitle").textContent = "Add an account";
  $("saveAccountBtn").textContent = "Create account";
  $("addDialog").showModal();
  $("accName").focus();
}

export function openEdit(id) {
  const a = S.accounts.find((x) => x.id === id);
  if (!a) return;
  S.editingAccountId = id;
  clearAccountFormError();
  $("addForm").reset();
  $("accName").value = a.name;
  $("accEmail").value = a.email_label || "";
  $("accParallel").value = String(a.parallel_limit || 2);
  $("accProject").value = a.project_url || "";
  $("detectedPlan").textContent = planSummary(a.plan);
  $("detectedPlanRow").hidden = false;
  $("existingAccountsSection").hidden = true;
  $("accAutostart").checked = Boolean(a.autostart);
  $("accountDialogTitle").textContent = "Edit account";
  $("saveAccountBtn").textContent = "Save changes";
  $("addDialog").showModal();
  $("accName").focus();
}
