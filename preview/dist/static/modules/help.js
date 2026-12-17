// Help & shortcuts dialog (Phase 3).
import { S } from "./state.js";
import { $, uiIcon } from "./dom.js";
import { startTour, showChecklist } from "./onboarding.js";

let populated = false;

function shortcut(k, label) {
  return `<div class="shortcut-row"><span class="shortcut-keys">${k
    .split(" ")
    .map((key) => `<kbd>${key}</kbd>`)
    .join(" ")}</span><span>${label}</span></div>`;
}

function populate() {
  const body = $("helpBody");
  if (!body || populated) return;
  populated = true;
  const version = S.health?.version ? `v${S.health.version}` : "";
  body.innerHTML = `
    <div class="help-grid">
      <section class="help-section" aria-labelledby="helpKeysTitle">
        <h3 id="helpKeysTitle">Keyboard shortcuts</h3>
        ${shortcut("Ctrl K", "Open the command palette (⌘K on macOS)")}
        ${shortcut("?", "Open the palette when you are not typing in a field")}
        ${shortcut("Esc", "Close the palette, drawer, dialogs or the tour")}
        ${shortcut("Enter", "Open the focused job row or run the selected palette item")}
        ${shortcut("ArrowUp ArrowDown", "Move through palette results")}
        ${shortcut("ArrowLeft ArrowRight", "Move through tour steps or the compare slider")}
      </section>
      <section class="help-section" aria-labelledby="helpFlowTitle">
        <h3 id="helpFlowTitle">Daily flow</h3>
        <ol class="help-list">
          <li><strong>Accounts</strong> — each account is an isolated browser workspace. Start it, then use Login (remote page, visible window or saved auto-login).</li>
          <li><strong>Studio</strong> — prompt + account + optional reference images. The prompt coach warns about exact-text requests and invalid option mixes before you queue.</li>
          <li><strong>Quality Loop</strong> — reviews and repairs each image against strict text/number rules; the result panel shows the score and a before/after slider when the original is still on the worker.</li>
          <li><strong>Jobs</strong> — every queued job shows the dispatcher's reason. Click a row for prompt, error, images, quality history and actions.</li>
          <li><strong>Gallery</strong> — originals only; previews are derived. Use an output as the next reference or open it full size.</li>
        </ol>
      </section>
      <section class="help-section" aria-labelledby="helpGuardTitle">
        <h3 id="helpGuardTitle">Guardrails worth knowing</h3>
        <ul class="help-list">
          <li><strong>Unknown never auto-retries.</strong> If the upstream outcome is uncertain, the job stays <code>unknown</code> until you reconcile it. A regenerate action always creates a brand new job.</li>
          <li><strong>Originals are never modified.</strong> Previews/ZIPs are derived; retention never deletes originals, sessions or the database.</li>
          <li><strong>Rate limits stop, not rotate.</strong> An account in cooldown keeps its queue; jobs are not silently moved to another account.</li>
          <li><strong>Identity gates dispatch.</strong> Mismatch/workspace-change blocks the account until you verify or confirm the right account in Details.</li>
          <li><strong>Effort is a real control.</strong> The requested reasoning effort is sent to the gateway and verified per job; downgrades are surfaced, never hidden.</li>
        </ul>
      </section>
      <section class="help-section" aria-labelledby="helpDocsTitle">
        <h3 id="helpDocsTitle">More documentation</h3>
        <ul class="help-list help-docs">
          <li><code>docs/UX_MISSION_CONTROL_FA.md</code> — Mission Control + Studio Pro + craft features and limits.</li>
          <li><code>docs/QUALITY_LOOP_FA.md</code> — rubric, master prompt and repair rules.</li>
          <li><code>docs/OPERATIONS_FA.md</code> — capacity, on-demand workers, monitoring.</li>
          <li><code>docs/LOGIN_FA.md</code> — three login methods and troubleshooting.</li>
          <li><code>docs/FIRST_RUN_FA.md</code> — fresh install walkthrough.</li>
        </ul>
        <p class="fine-print">Panel version ${version || "unknown"} · Local-first, single process. UI automation is unofficial; provider terms apply.</p>
      </section>
    </div>`;
}

export function openHelp() {
  const dialog = $("helpDialog");
  if (!dialog) return;
  populate();
  if (!dialog.open) dialog.showModal();
  $("helpClose")?.focus();
}

export function closeHelp() {
  const dialog = $("helpDialog");
  if (dialog && dialog.open) dialog.close();
}

export function initHelp() {
  $("helpOpen")?.addEventListener("click", openHelp);
  $("helpClose")?.addEventListener("click", closeHelp);
  const dialog = $("helpDialog");
  if (!dialog) return;
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeHelp();
  });
  $("helpTour")?.addEventListener("click", () => {
    closeHelp();
    startTour();
  });
  $("helpChecklist")?.addEventListener("click", () => {
    closeHelp();
    showChecklist();
  });
}
