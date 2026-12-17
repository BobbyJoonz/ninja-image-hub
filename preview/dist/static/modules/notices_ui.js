import { S } from "./state.js";
import { $, esc } from "./dom.js";
import { api } from "./api.js";

/**
 * Owner notice banner. Shown across every view while a durable owner notice is
 * unacknowledged (e.g. "no usable paid account left; Free accounts were removed") or
 * while /api/health reports no_paid_accounts. Dismissing acknowledges every notice.
 */
export function renderOwnerNotices() {
  const box = $("ownerNotice");
  if (!box) return;
  const items =
    S.notices && Array.isArray(S.notices.items) ? S.notices.items : [];
  const open = items.filter((n) => n && !n.acknowledged_at);
  const noPaid = Boolean(S.health && S.health.no_paid_accounts);
  const parts = [];
  if (noPaid && !open.some((n) => n.kind === "no_paid_accounts")) {
    parts.push(
      "هیچ اکانت قابل‌استفاده‌ای نداریم: هیچ اکانت غیرفری (Plus/Pro/…) تأیید نشده است. یک اکانت Plus اضافه کنید.",
    );
  }
  for (const n of open.slice(0, 3)) {
    parts.push(String(n.message || "").trim());
  }
  const messages = parts.filter(Boolean);
  if (!messages.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const unread = Number(
    (S.notices && S.notices.unread) || open.length || messages.length,
  );
  box.hidden = false;
  box.innerHTML =
    `<div class="owner-notice-text"><strong>اعلان مالک</strong>${messages
      .map((m) => `<div>${esc(m)}</div>`)
      .join("")}</div>` +
    `<button type="button" class="btn secondary sm" id="ownerNoticeAck">` +
    `خواندم و بستم${unread > 1 ? ` (${unread})` : ""}</button>`;
  const button = $("ownerNoticeAck");
  if (!button) return;
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await api("/api/notices/ack-all", { method: "POST" });
      if (S.notices) S.notices.unread = 0;
      if (S.notices && Array.isArray(S.notices.items)) {
        for (const item of S.notices.items) {
          if (item && !item.acknowledged_at) {
            item.acknowledged_at = new Date().toISOString();
          }
        }
      }
      renderOwnerNotices();
    } catch (err) {
      button.disabled = false;
      button.textContent = "خطا در بستن اعلان — دوباره تلاش کنید";
    }
  });
}
