import { S } from "./state.js";
import { $, toast } from "./dom.js";
import { api } from "./api.js";
import { showAuth, showApp, refreshData, switchView } from "./controller.js";
import {
  onAccountAction,
  openAdd,
  initAccountDetails,
  initLoginDialog,
  initResolveDialog,
} from "./accounts.js";
import { initStudio } from "./studio.js";
import { initQualityPrompt } from "./operations_view.js";
import { initCommand } from "./command.js";
import { initJobDetail } from "./job_detail.js";
import { initPresets } from "./presets.js";
import { initLightbox } from "./lightbox.js";
import { initOnboarding } from "./onboarding.js";
import { initHelp } from "./help.js";
import { initPreferences } from "./preferences.js";

// Same rule as hub/accounts.py::_clean_project_url: https chatgpt.com project URL only,
// no user info, port, query, fragment or whitespace.
const PROJECT_URL_PATTERN =
  /^https:\/\/chatgpt\.com\/g\/g-p-[A-Za-z0-9][A-Za-z0-9._-]*\/project\/?$/;

function setAccountFormError(message, fieldId = "") {
  const el = $("accountFormError");
  if (el) {
    el.textContent = message || "";
    el.hidden = !message;
  }
  for (const id of ["accName", "accEmail", "accProject"]) {
    const input = $(id);
    if (!input) continue;
    if (message && id === fieldId) {
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", "accountFormError");
    } else {
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
    }
  }
  if (message && fieldId) {
    const field = $(fieldId);
    if (field) field.focus();
  }
}

function projectUrlError(raw) {
  const url = (raw || "").trim();
  if (!url) return "";
  if (
    url.length > 500 ||
    /\s/.test(url) ||
    url.includes("\\") ||
    url.includes("?") ||
    url.includes("#") ||
    !PROJECT_URL_PATTERN.test(url)
  ) {
    return "Project URL must be exactly https://chatgpt.com/g/g-p-.../project (https, host chatgpt.com, no user info, port, query or fragment). Open the project in ChatGPT and copy the address bar.";
  }
  return "";
}

function accountErrorField(message, fieldErrors = []) {
  const text = String(message || "").toLowerCase();
  if (text.includes("project")) return "accProject";
  if (text.includes("e-mail") || text.includes("email")) return "accEmail";
  if (text.includes("duplicate") || text.includes("name")) return "accName";
  for (const fieldError of fieldErrors || []) {
    const field = String((fieldError && fieldError.field) || "").toLowerCase();
    if (field.includes("project")) return "accProject";
    if (field.includes("email")) return "accEmail";
    if (field.includes("name")) return "accName";
  }
  return "";
}

export function initBootstrap() {
  initStudio();
  initQualityPrompt();
  initLoginDialog();
  initResolveDialog();
  initAccountDetails();
  initJobDetail();
  initCommand();
  initPresets();
  initLightbox();
  initPreferences();
  initOnboarding();
  initHelp();

  $("loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("authError").textContent = "";
      try {
        const r = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ password: $("password").value }),
        });
        S.csrf = r.csrf;
        $("password").value = "";
        showApp();
        await refreshData();
      } catch (err) {
        $("authError").textContent = err.message;
      }
    });
    $("logoutBtn").addEventListener("click", async () => {
      try {
        await api("/api/auth/logout", { method: "POST" });
      } catch {}
      showAuth();
    });
    document
      .querySelectorAll("[data-view]")
      .forEach((btn) =>
        btn.addEventListener("click", () => switchView(btn.dataset.view)),
      );
    document.body.addEventListener("click", (e) => {
      const go = e.target.closest("[data-go]");
      if (go) {
        switchView(go.dataset.go);
        return;
      }
      const act = e.target.closest("[data-action]");
      if (act) {
        onAccountAction(act.dataset.action, act.dataset.id);
        const menu = act.closest("details.action-menu");
        if (menu) menu.removeAttribute("open");
        return;
      }
      // Clicking anywhere else closes any open account action menu.
      if (!e.target.closest(".action-menu"))
        document
          .querySelectorAll("details.action-menu[open]")
          .forEach((d) => d.removeAttribute("open"));
    });
    ["headerNew", "accountsAdd"].forEach((id) =>
      $(id).addEventListener("click", openAdd),
    );
    $("showArchived").addEventListener("change", () => {
      $("archivedList").hidden = !$("showArchived").checked;
    });
    ["refreshBtn", "accountsRefresh", "jobsRefresh"].forEach((id) =>
      $(id).addEventListener("click", () =>
        refreshData(true).catch((e) => toast(e.message, true)),
      ),
    );
    ["cancelModal", "cancelModal2"].forEach((id) =>
      $(id).addEventListener("click", () => $("addDialog").close()),
    );
    $("closeLogs").addEventListener("click", () => $("logsDialog").close());
    $("addForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const saveButton = $("saveAccountBtn");
      // Guard double-submit while the request is in flight (the DB has no unique index).
      if (saveButton && saveButton.disabled) return;
      setAccountFormError("");
      const projectUrl = $("accProject").value.trim();
      const projectError = projectUrlError(projectUrl);
      if (projectError) {
        // Reject the same malformed URL the server would reject, without a round trip.
        setAccountFormError(projectError, "accProject");
        return;
      }
      const body = {
        name: $("accName").value,
        email_label: $("accEmail").value,
        autostart: $("accAutostart").checked,
        parallel_limit: Number($("accParallel").value),
        project_url: projectUrl,
      };
      if (saveButton) saveButton.disabled = true;
      try {
        if (S.editingAccountId) {
          await api(`/api/accounts/${S.editingAccountId}`, {
            method: "PATCH",
            body: JSON.stringify(body),
          });
        } else {
          await api("/api/accounts", {
            method: "POST",
            body: JSON.stringify(body),
          });
        }
      } catch (err) {
        // Keep the dialog open; 409/422 errors used to be a transient toast only. Focus
        // the field named by the server message so the operator can fix it immediately.
        const message = (err && err.message) || "Could not save the account.";
        setAccountFormError(
          message,
          accountErrorField(message, err && err.fieldErrors),
        );
        toast(message, true);
        return;
      } finally {
        if (saveButton) saveButton.disabled = false;
      }
      const edited = Boolean(S.editingAccountId);
      $("addDialog").close();
      setAccountFormError("");
      toast(edited ? "Account updated." : "Account created. Start it and open Login.");
      S.editingAccountId = null;
      await refreshData();
      switchView("accounts");
    });
    document.querySelectorAll("[data-ratio]").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.classList.contains("active")));
      b.addEventListener("click", () => {
        S.ratio = b.dataset.ratio;
        document
          .querySelectorAll("[data-ratio]")
          .forEach((a) => {
            const active = a === b;
            a.classList.toggle("active", active);
            a.setAttribute("aria-pressed", String(active));
          });
        document.dispatchEvent(new Event("ninja:options"));
      });
    });
    $("genPrompt").addEventListener("input", () => {
      $("charCount").textContent = $("genPrompt").value.length + " / 4000";
    });

  document.addEventListener("session-expired", showAuth);
}
