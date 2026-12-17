// First-run checklist + guided spotlight tour (Phase 3).
// The pure step models live in onboarding_model.js / tour_model.js.
import { S } from "./state.js";
import { $, esc, uiIcon, prefersReducedMotion, toast } from "./dom.js";
import { switchView } from "./controller.js";
import { openAdd, openLoginDialog } from "./accounts.js";
import {
  setupSteps,
  setupProgress,
  nextSetupStep,
} from "./onboarding_model.js";
import {
  TOUR_STEPS,
  clampStep,
  getStep,
  isLastStep,
  nextIndex,
  prevIndex,
  stepLabel,
} from "./tour_model.js";

const DISMISS_KEY = "ninja.onboarding.dismissed";
const TOUR_KEY = "ninja.tour.done";

let tourIndex = 0;
let tourOpen = false;
let tourTarget = null;
let tourPrevFocus = null;

function storageGet(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function storageSet(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage can be unavailable */
  }
}

export function isChecklistDismissed() {
  return storageGet(DISMISS_KEY) === "1";
}

export function dismissChecklist() {
  storageSet(DISMISS_KEY, "1");
  renderOnboarding();
}

export function showChecklist() {
  try {
    localStorage.removeItem(DISMISS_KEY);
  } catch {
    /* ignore */
  }
  switchView("overview");
  renderOnboarding();
  const host = $("onboardingCard");
  if (host && typeof host.scrollIntoView === "function")
    host.scrollIntoView({
      block: "start",
      behavior: prefersReducedMotion() ? "auto" : "smooth",
    });
}

// ---------------------------------------------------------------- checklist

export function renderOnboarding() {
  const host = $("onboardingCard");
  if (!host) return;
  if (isChecklistDismissed()) {
    host.hidden = true;
    host.innerHTML = "";
    return;
  }
  const steps = setupSteps({
    settings: S.settings || {},
    accounts: S.accounts || [],
    jobs: S.jobs || [],
    presets: S.presets || [],
  });
  const progress = setupProgress(steps);
  const next = nextSetupStep(steps);
  host.hidden = false;
  host.dataset.complete = progress.complete ? "1" : "0";
  host.innerHTML = `
    <div class="onboarding-head">
      <div>
        <div class="eyebrow">GETTING STARTED</div>
        <h2 id="onboardingTitle">${
          progress.complete
            ? "Setup complete — you are in control."
            : `Finish setup — ${progress.requiredDone} of ${progress.requiredTotal} required steps done`
        }</h2>
      </div>
      <div class="onboarding-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${progress.percent}" aria-label="Setup progress">
        <span class="progress-track"><i style="width:${progress.percent}%"></i></span><span>${progress.percent}%</span>
      </div>
    </div>
    <ol class="onboarding-steps">
      ${steps
        .map(
          (step) => `<li class="onboarding-step ${step.done ? "done" : "todo"}${step.required === false ? " optional" : ""}">
            <span class="step-mark" aria-hidden="true">${uiIcon(
              step.done ? "check" : step.required === false ? "plus" : "clock",
            )}</span>
            <span class="step-copy">
              <strong>${esc(step.title)}${
                step.required === false
                  ? ' <em class="optional-tag">optional</em>'
                  : ""
              }</strong>
              <small>${esc(step.detail)}</small>
            </span>
            ${
              step.action
                ? `<button type="button" class="small-action ${step.required === false ? "" : "accent"}" data-onboarding-action="${esc(step.action.kind)}" data-onboarding-value="${esc(step.action.value)}"${
                    step.action.id
                      ? ` data-onboarding-id="${esc(step.action.id)}"`
                      : ""
                  }>${esc(step.action.label)}</button>`
                : `<span class="step-done-tag" role="img" aria-label="Done">${uiIcon("check")}</span>`
            }
          </li>`,
        )
        .join("")}
    </ol>
    <div class="onboarding-foot">
      <button type="button" class="btn primary sm" data-onboarding-action="ux" data-onboarding-value="open-tour">${uiIcon("sparkles")} Run the ${TOUR_STEPS.length}-step tour</button>
      <span class="fine-print">${
        next
          ? `Next: ${esc(next.title)}`
          : "Everything essential is done. The tour shows the remaining power features."
      }</span>
      <span class="spacer"></span>
      <button type="button" class="btn ghost sm" data-onboarding-action="dismiss">Hide checklist</button>
    </div>`;
}

async function runOnboardingAction(kind, value, id) {
  if (kind === "dismiss") {
    dismissChecklist();
    return;
  }
  if (kind === "go") {
    switchView(value);
    return;
  }
  if (kind !== "ux") return;
  if (value === "add-account") {
    openAdd();
    return;
  }
  if (value === "open-login") {
    const active = (S.accounts || []).filter((a) => !a.archived_at);
    const account = active.find((a) => a.id === id) || active[0];
    if (account) openLoginDialog(account.id);
    else openAdd();
    return;
  }
  if (value === "open-tour") {
    startTour();
  }
}

// ---------------------------------------------------------------- tour

function clearTourTarget() {
  if (tourTarget) tourTarget.classList.remove("tour-target");
  tourTarget = null;
}

function findTourTarget(step) {
  const fallback = ["#queueRail", ".hero", "main"];
  for (const selector of [step.target, ...fallback]) {
    const el = document.querySelector(selector);
    if (el && el.getClientRects && el.getClientRects().length) return el;
  }
  return null;
}

async function resolveTourTarget(step) {
  // Give the view swap / View Transition time to paint the real target before
  // falling back to a nearby visible block.
  for (let attempt = 0; attempt < 10; attempt += 1) {
    const el = document.querySelector(step.target);
    if (el && el.getClientRects().length) return el;
    await new Promise((resolve) => setTimeout(resolve, 60));
  }
  return findTourTarget(step);
}

async function activateTourStep(index, { scroll = true } = {}) {
  tourIndex = clampStep(index, TOUR_STEPS.length);
  const step = getStep(tourIndex);
  if (!step) return;
  clearTourTarget();
  if (S.view !== step.view) switchView(step.view);
  // Wait for the view swap / View Transition callback to paint before measuring.
  await new Promise((resolve) => setTimeout(resolve, 170));
  if (!tourOpen) return;
  const target = await resolveTourTarget(step);
  if (!tourOpen) return;
  if (target) {
    tourTarget = target;
    target.classList.add("tour-target");
    if (scroll && typeof target.scrollIntoView === "function")
      target.scrollIntoView({
        block: "center",
        inline: "nearest",
        behavior: prefersReducedMotion() ? "auto" : "smooth",
      });
  }
  renderTourCard(step);
}

function renderTourCard(step) {
  const dialog = $("tourDialog");
  if (!dialog) return;
  $("tourStepLabel").textContent = stepLabel(tourIndex, TOUR_STEPS);
  $("tourTitle").textContent = step.title;
  $("tourBody").textContent = step.body;
  $("tourNext").textContent = isLastStep(tourIndex, TOUR_STEPS) ? "Finish" : "Next";
  $("tourPrev").disabled = tourIndex === 0;
  $("tourDots").innerHTML = TOUR_STEPS.map(
    (s, i) =>
      `<span class="tour-dot${i === tourIndex ? " active" : ""}" aria-hidden="true"></span>`,
  ).join("");
  dialog.dataset.tourStep = step.id;
}

export async function startTour(index = 0) {
  const dialog = $("tourDialog");
  if (!dialog) return;
  tourPrevFocus = document.activeElement;
  tourOpen = true;
  tourIndex = clampStep(index, TOUR_STEPS.length);
  if (!dialog.open) {
    try {
      dialog.show();
    } catch {
      dialog.setAttribute("open", "");
    }
  }
  await activateTourStep(tourIndex);
  $("tourNext")?.focus();
}

export function endTour({ completed = false } = {}) {
  const dialog = $("tourDialog");
  tourOpen = false;
  clearTourTarget();
  if (dialog && dialog.open) dialog.close();
  if (completed) storageSet(TOUR_KEY, "1");
  try {
    tourPrevFocus?.focus?.();
  } catch {
    /* ignore */
  }
  tourPrevFocus = null;
  if (completed)
    toast("Tour finished — reopen it from Help or the command palette.");
}

export function isTourOpen() {
  return tourOpen;
}

export function tourCompleted() {
  return storageGet(TOUR_KEY) === "1";
}

export function initOnboarding() {
  renderOnboarding();
  document.body.addEventListener("click", (event) => {
    const button = event.target.closest("[data-onboarding-action]");
    if (!button) return;
    event.preventDefault();
    runOnboardingAction(
      button.dataset.onboardingAction,
      button.dataset.onboardingValue,
      button.dataset.onboardingId,
    );
  });
  document.addEventListener("ninja:data", () => {
    if (!tourOpen) renderOnboarding();
  });
  document.addEventListener("ninja:view", (event) => {
    if (event.detail?.view === "overview" && !tourOpen) renderOnboarding();
  });
  $("tourNext")?.addEventListener("click", () => {
    if (isLastStep(tourIndex, TOUR_STEPS)) endTour({ completed: true });
    else activateTourStep(nextIndex(tourIndex, TOUR_STEPS));
  });
  $("tourPrev")?.addEventListener("click", () => {
    if (tourIndex > 0) activateTourStep(prevIndex(tourIndex, TOUR_STEPS));
  });
  for (const id of ["tourSkip", "tourClose"]) {
    $(id)?.addEventListener("click", () => endTour());
  }
  document.addEventListener("keydown", (event) => {
    if (!tourOpen) return;
    if (event.key === "Escape") {
      event.preventDefault();
      endTour();
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      if (isLastStep(tourIndex, TOUR_STEPS)) endTour({ completed: true });
      else activateTourStep(nextIndex(tourIndex, TOUR_STEPS));
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (tourIndex > 0) activateTourStep(prevIndex(tourIndex, TOUR_STEPS));
    }
  });
}
