// Phone navigation (Phase 5): a "More" bottom-sheet for views that do not fit the
// 6-item bottom bar, and a floating "Open Studio" CTA that stays out of the way while
// the operator is already in Studio. Desktop keeps the full sidebar; nothing here runs
// until the user opens the sheet or switches view.

import { $ } from "./dom.js";
import { S } from "./state.js";

const SHEET_VIEWS = ["analytics", "operations", "settings"];

function syncNav(view = S.view || "overview") {
  const more = $("navMore");
  if (more) {
    const active = SHEET_VIEWS.includes(view);
    more.classList.toggle("active", active);
    if (active) more.setAttribute("aria-current", "page");
    else more.removeAttribute("aria-current");
  }
  const sheet = $("moreSheet");
  if (sheet) {
    sheet.querySelectorAll(".more-item[data-view]").forEach((item) => {
      const current = item.dataset.view === view;
      item.classList.toggle("is-current", current);
      if (current) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    });
  }
  const cta = $("mobileStudioCta");
  if (cta) cta.hidden = view === "studio";
}

export function initMobileNav() {
  const more = $("navMore");
  const sheet = $("moreSheet");
  const cta = $("mobileStudioCta");
  if (more && sheet) {
    more.addEventListener("click", () => {
      if (sheet.open) return;
      if (typeof sheet.showModal === "function") sheet.showModal();
      more.setAttribute("aria-expanded", "true");
    });
    $("moreClose")?.addEventListener("click", () => sheet.close());
    sheet.addEventListener("close", () => {
      more.setAttribute("aria-expanded", "false");
    });
    // A click on the backdrop closes the sheet. Clicks on a view or tool item are
    // handled by the global [data-view] / [data-ux-action] delegation; close after them.
    sheet.addEventListener(
      "click",
      (event) => {
        const item = event.target.closest(".more-item");
        if (item) {
          // Close before the delegated [data-view] handler starts a View Transition:
          // an open top-layer dialog aborts the transition's DOM update.
          if (sheet.open) sheet.close();
          if (item.dataset.moreAction === "palette") {
            setTimeout(() => $("paletteOpen")?.click(), 0);
          }
          return;
        }
        if (event.target === sheet) sheet.close();
      },
      true,
    );
  }
  syncNav();
  document.addEventListener("ninja:view", (event) => syncNav(event.detail?.view));
  document.addEventListener("ninja:session-ready", () => syncNav());
  // The CTA never covers an open dialog; the native top layer already sits above it,
  // so only the hidden state on the Studio view needs syncing (done above).
  if (cta) cta.addEventListener("click", () => syncNav("studio"));
}
