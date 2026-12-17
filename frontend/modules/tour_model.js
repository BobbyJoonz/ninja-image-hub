// Pure guided-tour step model (Phase 3). The DOM/spotlight lives in onboarding.js.

export const TOUR_STEPS = [
  {
    id: "overview",
    view: "overview",
    target: '[data-view="overview"]',
    title: "Your control room",
    body: "Overview puts fleet health, the live queue and recent activity on one screen. The sidebar is always one click away.",
  },
  {
    id: "alerts",
    view: "overview",
    target: "#missionAlerts",
    title: "Alerts that explain themselves",
    body: "Disk pressure, paused dispatch, blocked identities and stuck queue jobs appear here with the exact action to fix them — no guessing.",
  },
  {
    id: "studio",
    view: "studio",
    target: "#genPrompt",
    title: "Describe it once",
    body: "Write the prompt, pick an account and optional reference images. Ready accounts (online, connected, not blocked) are chosen for you.",
  },
  {
    id: "coach",
    view: "studio",
    target: "#promptCoach",
    title: "The prompt coach watches your back",
    body: "It warns when exact text is requested without Guaranteed text, when Quality Loop conflicts with an independent multi-image turn, and what quality settings will cost in time.",
  },
  {
    id: "quality",
    view: "studio",
    target: "#qualityRounds",
    title: "Quality Loop & guaranteed text",
    body: "Quality Loop reviews and repairs each image against strict text/number rules; Guaranteed text typesets exact strings in «…» or \"…\". The result panel shows the score and a before/after slider.",
  },
  {
    id: "jobs",
    view: "jobs",
    target: "#jobsTable",
    title: "Every job, and why it waits",
    body: "Queued jobs show the dispatcher's own reason. Click any row to open the job drawer: prompt, error, images, quality review and actions.",
  },
  {
    id: "accounts",
    view: "accounts",
    target: "#accountList",
    title: "Accounts and identity",
    body: "Each account is an isolated browser. If the signed-in e-mail mismatches the expected one, dispatch stops and the card says so; Verify or confirm in Details.",
  },
  {
    id: "palette",
    view: "overview",
    target: "#paletteOpen",
    title: "Jump anywhere with the palette",
    body: "Press Ctrl/⌘+K (or ? when not typing) to navigate views, find accounts or jobs, pause dispatch, save a preset or reopen this tour.",
  },
];

export function tourCount(steps = TOUR_STEPS) {
  return steps.length;
}

export function clampStep(index, total = TOUR_STEPS.length) {
  const max = Math.max(0, total - 1);
  const value = Number(index);
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(max, Math.trunc(value)));
}

export function getStep(index, steps = TOUR_STEPS) {
  return steps[clampStep(index, steps.length)] || null;
}

export function stepLabel(index, steps = TOUR_STEPS) {
  return `Step ${clampStep(index, steps.length) + 1} of ${steps.length}`;
}

export function isLastStep(index, steps = TOUR_STEPS) {
  return clampStep(index, steps.length) === steps.length - 1;
}

export function nextIndex(index, steps = TOUR_STEPS) {
  return clampStep(clampStep(index, steps.length) + 1, steps.length);
}

export function prevIndex(index, steps = TOUR_STEPS) {
  return clampStep(clampStep(index, steps.length) - 1, steps.length);
}
