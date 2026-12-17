// Pure first-run checklist model (Phase 3). No DOM, no network: unit-tested.

const REQUIRED = new Set(["gateway", "account", "session", "image"]);

/**
 * Build the setup checklist from live state. Required steps gate "ready to generate";
 * optional steps improve reliability/convenience and never block completion.
 *
 * Action shapes: { kind: "go", value: view, label } | { kind: "ux", value, id?, label }.
 */
export function setupSteps({
  settings = {},
  accounts = [],
  jobs = [],
  presets = [],
} = {}) {
  const active = (accounts || []).filter((a) => !a.archived_at);
  const connected = active.some((a) => a.session === "connected");
  const autoLogin = active.some((a) => a.auto_login_configured);
  const firstImage = (jobs || []).some(
    (j) =>
      j.status === "completed" &&
      (Number(j.image_count) > 0 || (Array.isArray(j.images) && j.images.length > 0)),
  );
  const gateway = Boolean(settings.gateway_installed);
  const hasPreset = (presets || []).length > 0;

  const steps = [
    {
      id: "gateway",
      title: "Gateway runtime is installed",
      detail: gateway
        ? "The browser gateway workspace is ready for workers."
        : "Run the one-time gateway preparation from Settings (installs the pinned gateway source).",
      done: gateway,
      required: true,
      action: gateway
        ? null
        : { kind: "go", value: "settings", label: "Open Settings" },
    },
    {
      id: "account",
      title: "Add an account",
      detail:
        active.length > 0
          ? `${active.length} active account${active.length > 1 ? "s" : ""} — each one gets an isolated browser workspace.`
          : "An account is one isolated browser session with its own cookies and limits.",
      done: active.length > 0,
      required: true,
      action:
        active.length > 0
          ? null
          : { kind: "ux", value: "add-account", label: "Add account" },
    },
    {
      id: "session",
      title: "Connect a ChatGPT session",
      detail: connected
        ? "At least one account reports a connected session."
        : active.length
          ? "Open Login on an account (remote page, visible window or auto-login) and finish sign-in."
          : "Add an account first, then use Login to sign in.",
      done: connected,
      required: true,
      action: connected
        ? null
        : active.length
          ? {
              kind: "ux",
              value: "open-login",
              id: (active.find((a) => a.runtime === "online") || active[0]).id,
              label: "Open Login",
            }
          : { kind: "ux", value: "add-account", label: "Add account" },
    },
    {
      id: "image",
      title: "Generate your first image",
      detail: firstImage
        ? "A completed job is in your private archive — original bytes preserved."
        : "Describe it in Image Studio, optionally attach references, and queue your first job.",
      done: firstImage,
      required: true,
      action: firstImage
        ? null
        : { kind: "go", value: "studio", label: "Open Image Studio" },
    },
    {
      id: "auto_login",
      title: "Save auto-login for hands-off sessions",
      detail: autoLogin
        ? "Credentials are stored per account (mode 0600) and never returned by the API."
        : "Optional: let the worker sign in by itself (e-mail, password, TOTP). Credentials stay in auto-login.json per account (owner-only file permissions/ACL) and are never returned by the API.",
      done: autoLogin,
      required: false,
      action: autoLogin
        ? null
        : active.length
          ? {
              kind: "ux",
              value: "open-login",
              id: active[0].id,
              label: "Configure",
            }
          : { kind: "ux", value: "add-account", label: "Add account" },
    },
    {
      id: "preset",
      title: "Save a prompt preset",
      detail: hasPreset
        ? "Your prompt + settings are reusable from the Studio library."
        : "Optional: keep your best prompt, aspect ratio, quality and Quality Loop settings one click away.",
      done: hasPreset,
      required: false,
      action: hasPreset
        ? null
        : { kind: "go", value: "studio", label: "Open Studio" },
    },
  ];
  return steps;
}

export function setupProgress(steps = []) {
  const required = steps.filter((s) => s.required !== false);
  const requiredDone = required.filter((s) => s.done).length;
  const done = steps.filter((s) => s.done).length;
  const percent = required.length
    ? Math.round((requiredDone / required.length) * 100)
    : 100;
  return {
    done,
    total: steps.length,
    requiredDone,
    requiredTotal: required.length,
    percent,
    complete: requiredDone === required.length,
  };
}

/** Next action to offer: first undone required step, else first undone optional. */
export function nextSetupStep(steps = []) {
  return (
    steps.find((s) => s.required !== false && !s.done) ||
    steps.find((s) => s.required === false && !s.done) ||
    null
  );
}

export function isRequiredStep(step) {
  return Boolean(step && REQUIRED.has(step.id));
}
