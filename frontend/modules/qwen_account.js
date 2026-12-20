import { esc, uiIcon } from "./dom.js";

const messages = {
  session_ready: "Signed in",
  login_required: "Sign in required",
  session_unverified: "Could not verify sign-in",
  challenge: "Verification required",
  rate_limited: "Temporarily limited",
  origin_changed: "Unexpected site",
  input_missing: "Chat unavailable",
  stale: "Check again",
  unchecked: "Not checked",
};

export function profileLabel(profile) {
  if (profile?.checking) return "Checking session…";
  return messages[profile?.status] || "Check unavailable";
}

export function qwenCard(profile) {
  if (profile?.registered !== true) return "";
  const ready = profile.status === "session_ready" && !profile.checking;
  const when = seconds => seconds ? new Date(seconds * 1000).toLocaleString() : "—";
  const action = ready ? "Open browser" : "Sign in";
  const plan = ready && profile.plan ? profile.plan.toUpperCase() : "UNKNOWN";
  return `<article class="account-card" data-web-account="qwen">
    <div class="account-top">
      <div class="account-icon">${uiIcon("account")}</div>
      <div class="identity"><div class="account-name">Qwen · VPS</div>
        <div class="account-email">chat.qwen.ai</div></div>
      <div class="account-pill"><span class="chip ${ready ? "good" : "warn"}">${esc(profileLabel(profile))}</span></div>
    </div>
    <dl class="account-facts">
      <div class="account-fact"><dt>Plan</dt><dd><span class="chip muted">${esc(plan)}</span></dd></div>
      <div class="account-fact"><dt>Mode</dt><dd>Web · manual</dd></div>
      <div class="account-fact"><dt>Checked</dt><dd>${esc(when(profile.checked_at))}</dd></div>
      ${!ready ? `<div class="account-fact"><dt>Last sign-in check passed</dt><dd>${esc(when(profile.verified_at))}</dd></div>` : ""}
    </dl>
    ${profile.save_error ? '<p role="alert">Could not save the last check.</p>' : ""}
    <div class="account-buttons">
      <button class="small-action primary-soft" data-qwen-action="tasks">Qwen tasks</button>
      <button class="small-action" data-qwen-action="check" ${profile.checking ? "disabled" : ""}>Check session</button>
      <button class="small-action" data-qwen-action="open" ${profile.checking ? "disabled" : ""}>${action}</button>
    </div>
  </article>`;
}
