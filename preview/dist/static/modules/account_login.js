import { S } from "./state.js";
import { $, esc, toast } from "./dom.js";
import { api } from "./api.js";
import { refreshData } from "./controller.js";
import { DISPLAY_HINTS, planSummary } from "./account_shared.js";


let loginAccountId = null;

function loginIdentityText(acc) {
  if (!acc) return "Identity: not checked yet";
  const expected = (acc.email_label || "").trim();
  const expectedHint =
    expected && acc.identity_email && expected.toLowerCase() !== acc.identity_email.toLowerCase()
      ? ` · expected ${expected}`
      : "";
  if (!acc.identity_email) {
    return (
      "Identity: not checked yet — press Verify after signing in." +
      (expected ? ` Expected: ${expected}` : "")
    );
  }
  const state = acc.identity_state || "unknown";
  const blocked = state === "mismatch" || state === "workspace_changed";
  return `Identity: ${acc.identity_email}${
    acc.identity_workspace ? ` · workspace ${String(acc.identity_workspace).slice(0, 8)}` : ""
  } · ${blocked ? `identity blocked (${state.replace("_", " ")})` : state.replace("_", " ")}${expectedHint}`;
}

function autoLoginStateText(configured) {
  return configured
    ? "✓ Credentials are configured for this account (password is never shown)."
    : "Not configured — remote page or visible window login still works.";
}

function autoTotpStateText(hasTotp) {
  return hasTotp
    ? "TOTP: configured — leave blank to keep the saved secret."
    : "TOTP: not set — leave blank unless 2FA is enabled on this account.";
}

function setAutoLoginError(message) {
  const el = $("autoLoginError");
  if (!el) return;
  el.textContent = message || "";
  el.hidden = !message;
}

/** Paint every auto-login status field from one status/response payload. */
function applyAutoLoginState(state) {
  const error = state && state.error ? String(state.error) : "";
  if (error) {
    // A corrupt/hand-edited file would silently disable auto-login on the next start.
    $("autoLoginState").textContent =
      "Stored credentials are unreadable; save them again.";
    setAutoLoginError(error);
  } else {
    $("autoLoginState").textContent = autoLoginStateText(
      Boolean(state && state.configured),
    );
    setAutoLoginError("");
  }
  $("autoTotpState").textContent = autoTotpStateText(Boolean(state && state.has_totp));
  // Never prefill the password or the TOTP secret; only the saved email is shown.
  const email = state && state.email ? String(state.email) : "";
  if (email && !$("autoEmail").value.trim()) {
    $("autoEmail").value = email;
  }
}

async function loadAutoLoginState(id) {
  try {
    const state = await api(`/api/accounts/${id}/auto-login`);
    if (loginAccountId !== id) return; // dialog was reopened for another account
    applyAutoLoginState(state);
  } catch (e) {
    $("autoLoginState").textContent = e.message;
    setAutoLoginError("");
  }
}

export function initLoginDialog() {
  $("closeLogin").addEventListener("click", () => $("loginDialog").close());
  $("openLiveView").addEventListener("click", () => {
    if (!loginAccountId) return;
    window.open(`/accounts/${loginAccountId}/live`, "_blank", "noopener,noreferrer");
  });
  $("openRemoteLogin").addEventListener("click", () => {
    if (!loginAccountId) return;
    window.open(
      `/accounts/${loginAccountId}/login`,
      "_blank",
      "noopener,noreferrer",
    );
  });
  $("verifyLoginIdentity").addEventListener("click", async () => {
    if (!loginAccountId) return;
    const button = $("verifyLoginIdentity");
    button.disabled = true;
    try {
      await api(`/api/accounts/${loginAccountId}/identity/verify`, {
        method: "POST",
      });
      await refreshData(true);
      const acc = S.accounts.find((x) => x.id === loginAccountId);
      $("loginIdentity").textContent = loginIdentityText(acc);
      toast("Identity read from the browser.");
    } catch (err) {
      toast(err.message, true);
    } finally {
      button.disabled = false;
    }
  });
  $("refreshLoginStatus").addEventListener("click", async () => {
    await refreshData(true);
    toast("Account status refreshed.");
  });
  $("autoLoginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!loginAccountId) return;
    const button = $("saveAutoLogin");
    button.disabled = true;
    try {
      // Blank TOTP means "keep the saved secret" (the dialog never shows it);
      // only a non-empty value replaces it, and clear_totp removes it explicitly.
      const clearTotp = Boolean($("autoClearTotp").checked);
      const totp = clearTotp ? "" : $("autoTotp").value.trim();
      const payload = {
        email: $("autoEmail").value.trim(),
        password: $("autoPassword").value,
      };
      if (totp) payload.totp_secret = totp;
      if (clearTotp) payload.clear_totp = true;
      const saved = await api(`/api/accounts/${loginAccountId}/auto-login`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      $("autoPassword").value = "";
      $("autoTotp").value = "";
      $("autoClearTotp").checked = false;
      applyAutoLoginState(saved);
      toast("Auto-login saved. Stop → Start the worker to apply it.");
      await refreshData();
    } catch (err) {
      setAutoLoginError(err.message || "Credentials could not be saved.");
      toast(err.message, true);
    } finally {
      button.disabled = false;
    }
  });
  $("refreshPlan").addEventListener("click", async () => {
    if (!loginAccountId && !S.editingAccountId) return;
    const accountId = S.editingAccountId || loginAccountId;
    const button = $("refreshPlan");
    button.disabled = true;
    try {
      const plan = await api(`/api/accounts/${accountId}/plan`);
      $("detectedPlan").textContent = planSummary(plan);
      toast(`Plan: ${plan.label}${plan.days_left != null ? ` · ${plan.days_left} day(s) left` : ""}`);
      await refreshData(true);
    } catch (err) {
      toast(err.message, true);
    } finally {
      button.disabled = false;
    }
  });
  $("restartForAutoLogin").addEventListener("click", async () => {
    if (!loginAccountId) return;
    const button = $("restartForAutoLogin");
    button.disabled = true;
    try {
      await api(`/api/accounts/${loginAccountId}/stop`, { method: "POST" });
      await new Promise((resolve) => setTimeout(resolve, 1200));
      await api(`/api/accounts/${loginAccountId}/start`, { method: "POST" });
      toast("Worker restarted — the gateway will use the saved credentials.");
      await refreshData(true);
    } catch (err) {
      toast(err.message, true);
    } finally {
      button.disabled = false;
    }
  });
  $("clearAutoLogin").addEventListener("click", async () => {
    if (!loginAccountId) return;
    if (!confirm("Remove the stored auto-login credentials for this account?"))
      return;
    try {
      await api(`/api/accounts/${loginAccountId}/auto-login`, {
        method: "DELETE",
      });
      $("autoPassword").value = "";
      $("autoTotp").value = "";
      $("autoClearTotp").checked = false;
      applyAutoLoginState({ configured: false, has_totp: false, email: "" });
      toast("Auto-login credentials removed.");
      await refreshData();
    } catch (err) {
      toast(err.message, true);
    }
  });
}


function setLoginHints(acc) {
  const mode =
    (S.settings && S.settings.display_mode) ||
    (S.settings && S.settings.worker_policy ? "desktop" : "desktop");
  $("displayHint").textContent = DISPLAY_HINTS[mode] || DISPLAY_HINTS.desktop;
  const hint = $("loginSessionHint");
  if (acc && acc.session_blocker) {
    hint.hidden = false;
    hint.textContent =
      "Gateway reports a login blocker: “" +
      acc.session_blocker +
      "”. Fix the credentials/2FA, then reopen the login page.";
  } else {
    hint.hidden = true;
    hint.textContent = "";
  }
}


export function openLoginDialog(id) {
  const acc = S.accounts.find((a) => a.id === id);
  if (!acc) return;
  loginAccountId = id;
  $("loginTitle").textContent = `Connect: ${acc.name}`;
  $("autoLoginForm").reset();
  setAutoLoginError("");
  $("autoTotpState").textContent = autoTotpStateText(false);
  $("autoLoginState").textContent = autoLoginStateText(
    Boolean(acc.auto_login_configured),
  );
  setLoginHints(acc);
  $("loginIdentity").textContent = loginIdentityText(acc);
  $("loginDialog").showModal();
  // Loads the saved email and TOTP state; a corrupt file shows the warning instead
  // of the generic "Not configured" text (the card already reports it as not saved).
  loadAutoLoginState(id);
}
