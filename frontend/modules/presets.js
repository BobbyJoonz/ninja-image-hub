// Prompt library + live prompt coach for Image Studio (Phase 2).
import { S } from "./state.js";
import { $, esc, toast, uiIcon, uniqueId } from "./dom.js";
import { api } from "./api.js";
import { switchView } from "./controller.js";
import { extractOverlayLiterals, lintPrompt } from "./prompt_lint.js";

let loaded = false;
let saving = false;

export function currentOptions() {
  return {
    prompt: $("genPrompt")?.value || "",
    aspect_ratio: S.ratio || "1:1",
    quality_preference: $("qualityPreference")?.value || "best",
    n: Number($("genCount")?.value || 1),
    quality_rounds: Number($("qualityRounds")?.value || 0),
    text_overlay: Boolean($("textOverlay")?.checked),
    independent_images: Boolean($("independentImages")?.checked),
  };
}

export function applyOptions(options = {}) {
  const opts = options || {};
  const prompt = $("genPrompt");
  if (prompt && opts.prompt != null) {
    prompt.value = String(opts.prompt);
    prompt.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (opts.aspect_ratio) {
    const value =
      typeof CSS !== "undefined" && typeof CSS.escape === "function"
        ? CSS.escape(opts.aspect_ratio)
        : String(opts.aspect_ratio).replace(/"/g, "");
    const btn = document.querySelector(`[data-ratio="${value}"]`);
    if (btn) btn.click();
  }
  if (opts.quality_preference != null && $("qualityPreference"))
    $("qualityPreference").value = String(opts.quality_preference);
  if (opts.n != null && $("genCount")) {
    const value = String(Math.max(1, Math.min(10, Number(opts.n) || 1)));
    const select = $("genCount");
    const has = [...select.options].some((o) => o.value === value && !o.disabled);
    select.value = has ? value : select.options[0].value;
  }
  if (opts.quality_rounds != null && $("qualityRounds"))
    $("qualityRounds").value = String(Math.max(0, Math.min(3, Number(opts.quality_rounds) || 0)));
  if ($("textOverlay")) $("textOverlay").checked = Boolean(opts.text_overlay);
  if ($("independentImages")) $("independentImages").checked = Boolean(opts.independent_images);
  updatePromptCoach();
}

export function renderPresetBar() {
  const bar = $("presetBar");
  if (!bar) return;
  const presets = S.presets || [];
  bar.innerHTML = `
    <span class="preset-bar-title">Prompt library</span>
    ${
      presets.length
        ? presets
            .map(
              (preset) =>
                `<span class="preset-chip">
                  <button type="button" class="apply" data-preset-apply="${esc(preset.id)}"
                    title="${esc(`${preset.name} · ${preset.aspect_ratio} · ${preset.n} image(s)${preset.quality_rounds ? " · Quality Loop " + preset.quality_rounds : ""}${preset.text_overlay ? " · guaranteed text" : ""}`)}">${esc(preset.name)}</button>
                  <button type="button" class="remove" data-preset-delete="${esc(preset.id)}"
                    aria-label="Delete preset ${esc(preset.name)}" title="Delete preset">${uiIcon("x")}</button>
                </span>`,
            )
            .join("")
        : '<span class="preset-empty">No saved presets yet — save this prompt to reuse it.</span>'
    }
    <span class="spacer"></span>
    <button type="button" class="small-action primary-soft" id="presetSave">${uiIcon("plus")} Save current as preset</button>`;
}

export async function loadPresets(force = false) {
  if (loaded && !force) return;
  try {
    const data = await api("/api/presets");
    S.presets = Array.isArray(data.presets) ? data.presets : [];
    S.presetMax = Number(data.max) || 100;
    loaded = true;
    renderPresetBar();
  } catch (err) {
    const bar = $("presetBar");
    if (bar) bar.innerHTML = `<span class="preset-empty">Could not load presets: ${esc(err.message)}</span>`;
  }
}

export function applyPreset(id) {
  const preset = (S.presets || []).find((item) => item.id === id);
  if (!preset) return false;
  applyOptions(preset);
  toast(`Preset “${preset.name}” applied.`);
  return true;
}

export function updatePromptCoach() {
  const box = $("promptCoach");
  if (!box) return;
  const opts = currentOptions();
  const hints = lintPrompt({
    ...opts,
    textOverlay: opts.text_overlay,
    qualityRounds: opts.quality_rounds,
    independentImages: opts.independent_images,
    maxBatch: Number(S.settings?.max_batch_images || 10),
  });
  box.innerHTML = hints
    .map(
      (hint) =>
        `<div class="coach-item ${esc(hint.tone)}">${uiIcon(
          hint.tone === "ok" ? "check" : hint.tone === "info" ? "sparkles" : "alert",
        )}<span>${esc(hint.text)}</span></div>`,
    )
    .join("");
}

export function openPresetDialog() {
  const dialog = $("presetDialog");
  if (!dialog) return;
  switchView("studio");
  const opts = currentOptions();
  if (!String(opts.prompt || "").trim()) {
    toast("Write a prompt first, then save it as a preset.", true);
    $("genPrompt")?.focus();
    return;
  }
  $("presetError").hidden = true;
  $("presetError").textContent = "";
  $("presetName").value = "";
  if (!dialog.open) dialog.showModal();
  $("presetName").focus();
}

async function persistPreset() {
  if (saving) return;
  const name = ($("presetName").value || "").trim();
  const errorEl = $("presetError");
  if (!name) {
    errorEl.textContent = "Give the preset a name (it must be unique).";
    errorEl.hidden = false;
    $("presetName").focus();
    return;
  }
  const opts = currentOptions();
  if (!opts.prompt.trim()) {
    errorEl.textContent = "A preset needs a prompt.";
    errorEl.hidden = false;
    return;
  }
  saving = true;
  const button = $("savePresetBtn");
  if (button) button.disabled = true;
  try {
    const created = await api("/api/presets", {
      method: "POST",
      body: JSON.stringify({ name, ...opts }),
    });
    $("presetDialog").close();
    toast(`Preset “${created.name || name}” saved.`);
    await loadPresets(true);
  } catch (err) {
    errorEl.textContent = err.message || "Could not save the preset.";
    errorEl.hidden = false;
    if (err.status === 409) $("presetName").setAttribute("aria-invalid", "true");
  } finally {
    saving = false;
    if (button) button.disabled = false;
  }
}

async function removePreset(id) {
  const preset = (S.presets || []).find((item) => item.id === id);
  if (!preset) return;
  if (!confirm(`Delete the preset “${preset.name}”? The prompt text is not affected.`)) return;
  try {
    await api(`/api/presets/${encodeURIComponent(id)}`, { method: "DELETE" });
    toast(`Preset “${preset.name}” deleted.`);
    await loadPresets(true);
  } catch (err) {
    toast(err.message, true);
  }
}

export function initPresets() {
  renderPresetBar();
  updatePromptCoach();
  const bar = $("presetBar");
  bar?.addEventListener("click", (event) => {
    const apply = event.target.closest("[data-preset-apply]");
    if (apply) {
      applyPreset(apply.dataset.presetApply);
      return;
    }
    const remove = event.target.closest("[data-preset-delete]");
    if (remove) {
      removePreset(remove.dataset.presetDelete);
      return;
    }
    if (event.target.closest("#presetSave")) openPresetDialog();
  });
  const dialog = $("presetDialog");
  $("presetForm")?.addEventListener("submit", (event) => {
    event.preventDefault();
    persistPreset();
  });
  $("presetCancel")?.addEventListener("click", () => $("presetDialog").close());
  $("presetClose")?.addEventListener("click", () => $("presetDialog").close());
  $("presetName")?.addEventListener("input", () => {
    $("presetName").removeAttribute("aria-invalid");
    $("presetError").hidden = true;
  });
  for (const id of [
    "genPrompt",
    "genCount",
    "qualityPreference",
    "qualityRounds",
    "textOverlay",
    "independentImages",
  ]) {
    $(id)?.addEventListener("input", updatePromptCoach);
    $(id)?.addEventListener("change", updatePromptCoach);
  }
  document.addEventListener("ninja:options", updatePromptCoach);
  document.addEventListener("ninja:view", (event) => {
    if (event.detail?.view === "studio") {
      loadPresets().catch(() => {});
      updatePromptCoach();
    }
  });
}

// Exposed for tests / other modules.
export { extractOverlayLiterals, uniqueId };
