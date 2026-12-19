"""Runtime patches applied to the vendored gateway workspace.

The vendored gateway is pinned but its Playwright selectors are not an API; every patch is a
literal anchor replacement and must stay idempotent and fail-open (an upstream change keeps
the worker usable, just without the optimisation). Keeping them in one registry lets the
doctor verify the same markers that the worker applies.
"""

import pathlib
import re
import sys

PATCH_ORDER = (
    "_patch_popup_follow",
    "_patch_project_url",
    "_patch_login_diagnostics",
    "_patch_plan_probe",
    "_patch_settings_probe",
    "_patch_live_view",
    "_patch_launch_args",
    "_patch_browser_env",
    "_patch_image_failure_detect",
    "_patch_gateway_error_kinds",
    "_patch_fast_prompt_insert",
    "_patch_quality_gate",
    "_patch_quality_gate_v2",
    "_patch_refine_no_stale_extract",
    "_patch_refine_text_reply_fastfail",
    "_patch_workspace_choose",
    "_patch_login_modal_fallback",
    "_patch_reference_output_scope",
    "_patch_single_image_turn",
    "_patch_ready_image",
    "_patch_password_fallback",
    "_patch_password_fallback_v2",
    "_patch_password_fallback_v3",
    "_patch_password_fallback_v4",
    "_patch_password_fallback_v5",
    "_patch_totp_all_frames",
    "_patch_password_fallback_v6",
    "_patch_password_fallback_v7",
)

PATCH_MARKERS = {
    "popup_follow": "ninja:popup-follow",
    "fast_prompt_insert": "ninja:fast-prompt-insert",
    "project_url": "ninja:project-url",
    "login_diagnostics": "ninja:pages-routes",
    "plan_probe": "ninja:plan-probe",
    "settings_probe": "ninja:settings-probe",
    "live_view": "ninja:live-view",
    "launch_args": "ninja:no-occlusion-throttle",
    "image_failure": "ninja:image-failure-detect",
    "gateway_error_kinds": "ninja:typed-error-kinds",
    "reference_output": "ninja:reference-output-scope",
    "quality_gate": "ninja:quality-gate",
    "quality_gate_v2": "ninja:quality-gate-v2",
    "single_image_turn": "ninja:single-image-turn",
    "ready_image": "ninja:ready-image",
    "refine_no_stale": "ninja:refine-no-stale-extract",
    "refine_text_reply": "ninja:refine-text-reply-fastfail",
    "workspace_choose": "ninja:workspace-choose",
    "login_modal_fallback": "ninja:login-modal-fallback",
    "password_fallback": "ninja:password-fallback",
    "totp_all_frames": "ninja:totp-all-frames",
    "totp_all_frames_v2": "ninja:totp-all-frames-v2",
    "browser_clean_env": "ninja:browser-clean-env",
}


_ASSET_DIR = pathlib.Path(__file__).resolve().parent / "patches"


def _asset(name):
    """Load JS injected into the vendored gateway, keeping this module readable."""
    return (_ASSET_DIR / name).read_text(encoding="utf-8")


DIAGNOSTICS_JS = _asset("diagnostics.js")
PLAN_PROBE_JS = _asset("plan_probe.js")
SETTINGS_PROBE_JS = _asset("settings_probe.js")
LIVE_VIEW_JS = _asset("live_view.js")
PASSWORD_FALLBACK_JS = _asset("password_fallback.js")
PASSWORD_FALLBACK_V2_JS = _asset("password_fallback_v2.js")
PASSWORD_FALLBACK_V3_JS = _asset("password_fallback_v3.js")
PASSWORD_FALLBACK_V5_JS = _asset("password_fallback_v5.js")
TOTP_ALL_FRAMES_JS = _asset("totp_all_frames.js")
BROWSER_CLEAN_ENV_JS = _asset("browser_clean_env.js")


POPUP_FOLLOW_MARKER = "ninja:popup-follow"


def _patch_popup_follow(worker):
    """Let the remote login page follow OAuth popups (Google/Apple/phone).

    Upstream keeps one stored page and screenshots/clicks it. Clicking
    "Continue with Google" opens a popup in the same browser context, so the remote
    page stayed on the old tab and the user could not finish signing in. This small,
    guarded patch makes getLoginPage() prefer the newest open page. When upstream
    changes, the pattern simply does not match and the worker is left untouched.
    """
    path = pathlib.Path(worker) / "src" / "routes" / "login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if POPUP_FOLLOW_MARKER in content:
        return False
    old = (
        "async function getLoginPage() {\n"
        "  if (loginPage && !loginPage.isClosed()) return loginPage;\n"
    )
    if content.count(old) != 1:
        return False
    new = (
        "async function getLoginPage() {\n"
        "  // ninja:popup-follow — follow the newest open page so OAuth popups work.\n"
        "  try {\n"
        "    const context = await getContext();\n"
        "    const open = context.pages().filter((p) => p && !p.isClosed());\n"
        "    const newest = open[open.length - 1];\n"
        "    if (newest && newest !== loginPage) loginPage = newest;\n"
        "  } catch (err) {}\n"
        "  if (loginPage && !loginPage.isClosed()) return loginPage;\n"
    )
    path.write_text(content.replace(old, new, 1), encoding="utf-8")
    return True



FAST_INSERT_MARKER = "ninja:fast-prompt-insert"


def _patch_fast_prompt_insert(worker):
    """Insert the prompt in one CDP call when attachments must be preserved.

    `fill()` would wipe ChatGPT attachments, so upstream falls back to per-key typing at
    TYPE_DELAY_MS plus CDP round-trip overhead. Measured on this host: a 3,126-character
    prompt took 95.5 s to type and dominated the whole job (144.9 s gateway time).
    `keyboard.insertText` dispatches the same input events in one call and keeps the
    composer's attachment chips; if the text does not land the upstream verification path
    still falls back to per-key typing, so this patch is fail-open.
    """
    path = pathlib.Path(worker) / "src" / "chatgpt.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if FAST_INSERT_MARKER in content:
        return False
    old = (
        "      typedPerKey = true;\n"
        "      await typeLines(text,\n"
        "        (line) => p.keyboard.type(line, { delay: TYPE_DELAY_MS }),\n"
        "        () => p.keyboard.press('Shift+Enter'));"
    )
    if content.count(old) != 1:
        return False
    new = (
        "      typedPerKey = true;\n"
        "      // ninja:fast-prompt-insert — keep attachments, skip the per-key delay.\n"
        "      const __insertStart = Date.now();\n"
        "      await typeLines(text,\n"
        "        (line) => p.keyboard.insertText(line),\n"
        "        () => p.keyboard.press('Shift+Enter'));\n"
        "      console.log(`[fast-insert] ${text.length} chars in ${Date.now() - __insertStart} ms`);"
    )
    path.write_text(content.replace(old, new, 1), encoding="utf-8")
    return True


PROJECT_URL_MARKER = "ninja:project-url"


def _patch_project_url(worker):
    """Route every new ChatGPT conversation into the account's project.

    Upstream opens a new chat by navigating to the CHATGPT_URL constant. Rewriting that
    one constant to honour CHATGPT_PROJECT_URL keeps every generation inside the project
    instead of the normal chat list. Guarded and idempotent: an upstream change simply
    skips the patch.
    """
    path = pathlib.Path(worker) / "src" / "chatgpt.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PROJECT_URL_MARKER in content:
        return False
    old = "const CHATGPT_URL = 'https://chatgpt.com';"
    if content.count(old) != 1:
        return False
    new = (
        "// ninja:project-url — new conversations open inside the configured project.\n"
        "const CHATGPT_URL = process.env.CHATGPT_PROJECT_URL || 'https://chatgpt.com';"
    )
    path.write_text(content.replace(old, new, 1), encoding="utf-8")
    return True


PAGES_PATCH_MARKER = "ninja:pages-routes"


# The first release wrote enterManualLogin() into a variable; upgrade those copies.
BROKEN_URL_ROUTE = (
    "    const p = await enterManualLogin({ acquire: false });\n"
    "    res.json({ url: p.url(), title: await p.title().catch(() => '') });"
)
FIXED_URL_ROUTE = (
    "    await enterManualLogin({ acquire: false });\n"
    "    const page = await getLoginPage();\n"
    "    res.json({ url: page.url(), title: await page.title().catch(() => '') });"
)


def _patch_login_diagnostics(worker):
    """Expose the login page URL and every open page of the browser context.

    Lets the operator confirm that generation chats land inside the configured project
    and read the project URL after opening it. Guarded: any upstream change leaves the
    worker untouched.
    """
    path = pathlib.Path(worker) / "src" / "routes" / "login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PAGES_PATCH_MARKER in content:
        if BROKEN_URL_ROUTE in content:
            path.write_text(content.replace(BROKEN_URL_ROUTE, FIXED_URL_ROUTE, 1), encoding="utf-8")
            return True
        return False
    anchor = "module.exports = router;"
    if content.count(anchor) != 1:
        return False
    path.write_text(content.replace(anchor, DIAGNOSTICS_JS, 1), encoding="utf-8")
    return True


PLAN_PROBE_MARKER = "ninja:plan-probe-v2"

_RE_ROUTE_BLOCK = re.compile(r"// ninja:(plan-probe|settings-probe)[\s\S]*?\n\}\);\n")


def _strip_probe_routes(content, family):
    """Remove previously generated route blocks of one family only."""
    pattern = re.compile(r"// ninja:" + family + r"[\s\S]*?\n\}\);\n")
    return pattern.sub("", content)



SETTINGS_PROBE_MARKER = "ninja:settings-probe-v2"



LIVE_VIEW_MARKER = "ninja:live-view"



def _patch_live_view(worker):
    """Install the live-view routes once; both routes belong to the same block."""
    path = pathlib.Path(worker) / "src" / "routes" / "login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if LIVE_VIEW_MARKER in content:
        # v3 marker: cursors + quality presets. Older blocks get upgraded once.
        if "/login/cursor" in content and "LIVE_PRESETS" in content:
            return False
        start = content.index("// ninja:live-view")
        end = content.index("module.exports = router;", start)
        content = (
            content[:start]
            + "module.exports = router;"
            + content[end + len("module.exports = router;") :]
        )
    anchor = "module.exports = router;"
    if content.count(anchor) != 1:
        return False
    path.write_text(content.replace(anchor, LIVE_VIEW_JS, 1), encoding="utf-8")
    return True


def _install_probe(worker, js, marker, family):
    path = pathlib.Path(worker) / "src" / "routes" / "login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    stripped = _strip_probe_routes(content, family)
    if marker in stripped and stripped == content:
        return False
    anchor = "module.exports = router;"
    if stripped.count(anchor) != 1:
        return False
    path.write_text(stripped.replace(anchor, js, 1), encoding="utf-8")
    return True


def _patch_plan_probe(worker):
    return _install_probe(worker, PLAN_PROBE_JS, PLAN_PROBE_MARKER, "plan-probe")


def _patch_settings_probe(worker):
    return _install_probe(worker, SETTINGS_PROBE_JS, SETTINGS_PROBE_MARKER, "settings-probe")


OCCLUSION_MARKER = "ninja:no-occlusion-throttle"


def _patch_launch_args(worker):
    """Disable Chrome's occlusion/renderer backgrounding for live streaming + timers."""
    path = pathlib.Path(worker) / "src" / "browser-fingerprint.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if OCCLUSION_MARKER in content:
        return False
    old = (
        "function launchArgs(engine = 'stealth') {\n"
        "  return engine === 'patchright'\n"
        "    ? COMMON_CHROMIUM_ARGS.filter((a) => !a.startsWith('--disable-blink-features='))\n"
        "    : [...COMMON_CHROMIUM_ARGS];\n"
        "}"
    )
    if content.count(old) != 1:
        return False
    new = (
        "// ninja:no-occlusion-throttle — keep painting and timers alive when the window\n"
        "// is covered or minimized, so the live screencast stays smooth and automation\n"
        "// timers do not get backgrounded.\n"
        "const NINJA_LIVE_ARGS = [\n"
        "  '--disable-backgrounding-occluded-windows',\n"
        "  '--disable-renderer-backgrounding',\n"
        "  '--disable-background-timer-throttling',\n"
        "  '--disable-features=CalculateNativeWinOcclusion',\n"
        "];\n"
        "\n"
        "function launchArgs(engine = 'stealth') {\n"
        "  const base = engine === 'patchright'\n"
        "    ? COMMON_CHROMIUM_ARGS.filter((a) => !a.startsWith('--disable-blink-features='))\n"
        "    : [...COMMON_CHROMIUM_ARGS];\n"
        "  return [\n"
        "    ...base.filter((arg) => !NINJA_LIVE_ARGS.includes(arg)),\n"
        "    ...NINJA_LIVE_ARGS,\n"
        "  ];\n"
        "}"
    )
    path.write_text(content.replace(old, new, 1), encoding="utf-8")
    return True


BROWSER_CLEAN_ENV_MARKER = "ninja:browser-clean-env"

_BROWSER_ENV_HELPER_RE = re.compile(
    r"(?ms)^// ninja:browser-clean-env\n.*?^function cleanEnv\(source\) \{\n.*?^}\n"
)


def _patch_browser_env(worker):
    """Keep gateway secrets out of the environment Playwright hands to Chrome children.

    Playwright launches inherit ``process.env`` unless an explicit ``env`` is passed, so
    Chrome (and every renderer) used to receive API_KEY / CHATGPT_PASSWORD /
    CHATGPT_TOTP_SECRET / APP_SECRET and friends from the gateway process. Both launch
    call sites now pass a filtered copy. Guarded, idempotent and upgrade-aware: an
    upstream shape change simply skips the patch (fail-open).
    """
    path = pathlib.Path(worker) / "src" / "browser.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    initial = content
    asset = BROWSER_CLEAN_ENV_JS.rstrip()

    if BROWSER_CLEAN_ENV_MARKER in content:
        content, replaced = _BROWSER_ENV_HELPER_RE.subn(
            lambda match: asset + "\n", content, count=1
        )
        if replaced != 1:
            return False
    else:
        top_anchor = "const os = require('os');\n"
        if content.count(top_anchor) != 1:
            return False
        content = content.replace(top_anchor, top_anchor + "\n" + asset + "\n", 1)

    # Mode 3: default Playwright Chromium launch.
    launch_anchor = (
        "  browser = await getChromium().launch({\n"
        "    headless,\n"
        "    args: launchArgs(browserEngine()),\n"
    )
    launch_at = content.find(launch_anchor)
    if launch_at == -1:
        return False
    launch_end = content.find("  });", launch_at)
    if launch_end == -1:
        return False
    if "env: cleanEnv(process.env)" not in content[launch_at:launch_end]:
        content = (
            content[: launch_at + len(launch_anchor)]
            + "    // ninja:browser-clean-env — do not hand gateway secrets to the browser child.\n"
            + "    env: cleanEnv(process.env),\n"
            + content[launch_at + len(launch_anchor) :]
        )

    # Mode 2: persistent Chrome profile launch.
    persistent_anchor = (
        "    context = await getChromium().launchPersistentContext(tmpUserDataDir, {\n"
    )
    persistent_at = content.find(persistent_anchor)
    if persistent_at == -1:
        return False
    persistent_end = content.find("    });\n    browser = context;", persistent_at)
    if persistent_end == -1:
        return False
    if "env: cleanEnv(process.env)" not in content[persistent_at:persistent_end]:
        viewport_anchor = "      viewport: { width: 1280, height: 800 },\n"
        viewport_at = content.find(viewport_anchor, persistent_at, persistent_end)
        if viewport_at == -1:
            return False
        insert_at = viewport_at + len(viewport_anchor)
        content = (
            content[:insert_at]
            + "      // ninja:browser-clean-env — do not hand gateway secrets to the browser child.\n"
            + "      env: cleanEnv(process.env),\n"
            + content[insert_at:]
        )

    if BROWSER_CLEAN_ENV_MARKER not in content or "function cleanEnv(source)" not in content:
        return False
    if content == initial:
        return False
    path.write_text(content, encoding="utf-8")
    return True


IMAGE_FAILURE_MARKER = "ninja:image-failure-detect"

_IMAGE_FAILURE_PROBE_LEGACY = (
    "  // ninja:image-failure-detect — provider-side failure must beat the image count: "
    "the failed card\n"
    "  // can contain a large <img>, and a stale image must never look like success.\n"
    "  if (tailChanged) {\n"
    "    const failedPhrases = ['image generation failed', 'generation failed', "
    "'не удалось создать изображение', 'не удалось сгенерировать изображение'];\n"
    "    if (failedPhrases.some((phrase) => isNew(phrase))) return 'generation_failed';\n"
    "  }\n\n"
)

# The failure probe must only read the newest ASSISTANT turn. The legacy version used
# isNew(), whose scan falls back to the whole body tail when no turn structure is
# readable; a user prompt containing "Image generation failed" would then fail the job
# before the provider answered.
_IMAGE_FAILURE_PROBE = (
    "  // ninja:image-failure-detect — provider-side failure must beat the image count: "
    "the failed card\n"
    "  // can contain a large <img>, and a stale image must never look like success. "
    "Scoped to\n"
    "  // the newest ASSISTANT turn only: a user prompt or composer mentioning the phrase "
    "must\n"
    "  // never fail a job before the provider answers.\n"
    "  if (tailChanged && lastAssistantRaw) {\n"
    "    const assistantFailureText = normApos(lastAssistantRaw.slice(-600));\n"
    "    const failedPhrases = ['image generation failed', 'generation failed', "
    "'не удалось создать изображение', 'не удалось сгенерировать изображение'];\n"
    "    if (assistantFailureText && failedPhrases.some((phrase) => "
    "assistantFailureText.includes(phrase) && !prevTextLower.includes(phrase))) "
    "return 'generation_failed';\n"
    "  }\n\n"
)

_IMAGE_FAILURE_PROGRESS_ANCHOR = (
    "    const refusal = /i'm not able to|i am not able to|i can't|i cannot|unable to "
    "(generate|create|edit|help)|can't help|cannot help|i won't|i will not|не могу|"
    "не получится|не в состоянии/i;"
)
_IMAGE_FAILURE_REGEX = (
    "    const generationFailed = /image generation failed|generation failed|"
    "не удалось (создать|сгенерировать) изображение/i;"
)
_IMAGE_FAILURE_ASSISTANT_MATCHER = (
    "    const assistantLower = normApos(readLastAssistantText());\n"
    "    const isNewAssistantMatch = (re) => {\n"
    "      const m = assistantLower.match(re);\n"
    "      return !!(m && !prevLower.includes(m[0]));\n"
    "    };"
)


def _patch_image_failure_detect(worker):
    """Treat ChatGPT's 'Image generation failed' card as a failure, not a success.

    The failed turn can still render a large <img>, so the plain image count in
    imageOutcomePredicate would report success and a stale/failed image could be
    delivered. Detection is textual and scoped to the newest ASSISTANT turn only (never
    the user prompt, composer or body-tail fallback), guarded/idempotent and
    upgrade-aware; an upstream change simply skips the patch.
    """
    chatgpt = pathlib.Path(worker) / "src" / "chatgpt.js"
    images = pathlib.Path(worker) / "src" / "routes" / "images.js"
    if not chatgpt.is_file() or not images.is_file():
        return False
    content = chatgpt.read_text(encoding="utf-8")
    images_content = images.read_text(encoding="utf-8")
    initial_content = content
    initial_images = images_content

    if IMAGE_FAILURE_MARKER in content:
        # Upgrade a v1 copy whose failure probe fell back to the body tail.
        if _IMAGE_FAILURE_PROBE_LEGACY in content:
            content = content.replace(_IMAGE_FAILURE_PROBE_LEGACY, _IMAGE_FAILURE_PROBE, 1)
        elif _IMAGE_FAILURE_PROBE not in content:
            return False
    else:
        success_anchor = "  // --- Success -------------------------------------------------------------------------"
        if content.count(success_anchor) != 1:
            return False
        content = content.replace(success_anchor, _IMAGE_FAILURE_PROBE + success_anchor, 1)

    # readProgressIndicators: detect the same failure during adaptive waits. The
    # generation failure scan uses the assistant-turn text only; refusal/policy keep
    # their existing fallback behaviour.
    if "isNewAssistantMatch" not in content:
        if content.count(_IMAGE_FAILURE_PROGRESS_ANCHOR) != 1:
            return False
        extra = "\n" + _IMAGE_FAILURE_ASSISTANT_MATCHER
        if _IMAGE_FAILURE_REGEX not in content:
            extra += "\n" + _IMAGE_FAILURE_REGEX
        content = content.replace(_IMAGE_FAILURE_PROGRESS_ANCHOR, _IMAGE_FAILURE_PROGRESS_ANCHOR + extra, 1)

    content = content.replace(
        "      generationFailed: isNewMatch(generationFailed),",
        "      generationFailed: isNewAssistantMatch(generationFailed),",
        1,
    )
    if "generationFailed: isNewAssistantMatch(generationFailed)," not in content:
        old_return = "      refusalLikely: false,\n      activeGeneration: stopBtn || activeText,"
        if content.count(old_return) != 1:
            return False
        content = content.replace(
            old_return,
            "      refusalLikely: false,\n"
            "      generationFailed: isNewAssistantMatch(generationFailed),\n"
            "      activeGeneration: stopBtn || activeText,",
            1,
        )

    adaptive_first = (
        "    if (progress.generationFailed) {\n"
        "      clearInterval(waitInterval);\n"
        "      await saveDebugSnapshot(p, 'generation_failed').catch(() => {});\n"
        "      throw buildError('image_generation_failed', "
        "'ChatGPT reported \"Image generation failed\" — no image was produced', "
        "await readLastAssistantMessage(p));\n"
        "    }\n"
    )
    first_refusal_anchor = "\n    if (progress.refusalLikely) {"
    if "\n    if (progress.generationFailed) {" not in content:
        if content.count(first_refusal_anchor) != 1:
            return False
        content = content.replace(
            first_refusal_anchor, "\n" + adaptive_first + first_refusal_anchor, 1
        )

    adaptive_anchor = "            if (progress.refusalLikely) {"
    if "            if (progress.generationFailed) {" not in content:
        if content.count(adaptive_anchor) != 1:
            return False
        content = content.replace(
            adaptive_anchor,
            "            if (progress.generationFailed) {\n"
            "              clearInterval(waitInterval);\n"
            "              await saveDebugSnapshot(p, 'generation_failed').catch(() => {});\n"
            "              throw buildError('image_generation_failed', "
            "'ChatGPT reported \"Image generation failed\" — no image was produced', "
            "await readLastAssistantMessage(p));\n"
            "            }\n"
            + adaptive_anchor,
            1,
        )

    # Result handling (non-success outcome map).
    if "      generation_failed:\n" not in content:
        refused_msg = "      refused: 'ChatGPT refused to generate this image',"
        if content.count(refused_msg) != 1:
            return False
        content = content.replace(
            refused_msg,
            refused_msg
            + "\n      generation_failed:\n"
            "        'ChatGPT reported \"Image generation failed\" — no usable image was produced. "
            "Open the chat and press Try again, or retry the job.',",
            1,
        )
    if "result_type === 'refused' || result_type === 'generation_failed'" not in content:
        refused_check = "    if (result_type === 'policy' || result_type === 'refused') {"
        if content.count(refused_check) != 1:
            return False
        content = content.replace(
            refused_check,
            "    if (result_type === 'policy' || result_type === 'refused' || result_type === 'generation_failed') {",
            1,
        )
    if "generation_failed: 'image_generation_failed'" not in content:
        code_anchor = "    const codeMap = { policy: 'policy_violation', refused: 'refused', limit: limitKind };"
        if content.count(code_anchor) != 1:
            return False
        content = content.replace(
            code_anchor,
            "    const codeMap = { policy: 'policy_violation', refused: 'refused', limit: limitKind, generation_failed: 'image_generation_failed' };",
            1,
        )
    if "generation_failed: tail || ''" not in content:
        model_anchor = "      refused: tail || '',"
        if content.count(model_anchor) != 1:
            return False
        content = content.replace(
            model_anchor, model_anchor + "\n      generation_failed: tail || '',", 1
        )

    if "image_generation_failed: 422" not in images_content:
        status_anchor = "  const statusByKind = {\n    refused: 422,"
        if images_content.count(status_anchor) != 1:
            return False
        images_content = images_content.replace(
            status_anchor,
            status_anchor
            + "\n    // Definitive provider-side failure: the image was not produced. 422 means\n"
            "    // 'do not auto-retry' for shipped clients, which is what we want.\n"
            "    image_generation_failed: 422,",
            1,
        )

    if content == initial_content and images_content == initial_images:
        return False
    if IMAGE_FAILURE_MARKER not in content:
        return False
    chatgpt.write_text(content, encoding="utf-8")
    if images_content != initial_images:
        images.write_text(images_content, encoding="utf-8")
    return True


GATEWAY_ERROR_KINDS_MARKER = "ninja:typed-error-kinds"
_TYPED_ERROR_KINDS = ("image_generation_failed", "generation_failed", "no_new_image")


def _patch_gateway_error_kinds(worker):
    """Give the gateway explicit 422 error kinds and metrics series for image failures.

    ``classifyError`` only honours ``err.code`` when ``errors_total[code]`` exists; without
    these keys ``no_new_image`` / ``image_generation_failed`` degraded to ``server_error``
    and HTTP 500, which the Hub cannot treat as a proven no-image outcome. Guarded and
    upgrade-aware: older worker copies already carry the image-failure patch and only lack
    the new keys.
    """
    metrics = pathlib.Path(worker) / "src" / "metrics.js"
    images = pathlib.Path(worker) / "src" / "routes" / "images.js"
    if not metrics.is_file() or not images.is_file():
        return False
    metrics_content = metrics.read_text(encoding="utf-8")
    images_content = images.read_text(encoding="utf-8")
    changed_metrics = False
    changed_images = False

    errors_match = re.search(r"  errors_total: \{\n([\s\S]*?)\n  \},", metrics_content)
    if not errors_match:
        return False
    errors_block = errors_match.group(1)
    additions = [
        key
        for key in _TYPED_ERROR_KINDS
        if not re.search(r"(?m)^\s*" + re.escape(key) + r":\s*0,", errors_block)
    ]
    marker_present = GATEWAY_ERROR_KINDS_MARKER in errors_block
    if additions or not marker_present:
        lines = []
        if not marker_present:
            lines.append(
                "    // ninja:typed-error-kinds — typed provider/refine failures "
                "(HTTP 422, never retried)"
            )
        lines.extend(f"    {key}: 0," for key in additions)
        metrics_content = (
            metrics_content[: errors_match.start(1)]
            + errors_block
            + "\n"
            + "\n".join(lines)
            + metrics_content[errors_match.end(1) :]
        )
        changed_metrics = True

    labels_match = re.search(
        r"(const DURATION_LABELS = \[\n)([\s\S]*?)(\n\];)", metrics_content
    )
    if not labels_match:
        return False
    labels = labels_match.group(2)
    label_additions = [key for key in _TYPED_ERROR_KINDS if f"'{key}'" not in labels]
    if label_additions:
        new_labels = labels.rstrip()
        if not new_labels.endswith(","):
            new_labels += ","
        new_labels += " " + ", ".join(f"'{key}'" for key in label_additions) + ","
        metrics_content = (
            metrics_content[: labels_match.start(2)]
            + new_labels
            + metrics_content[labels_match.end(2) :]
        )
        changed_metrics = True

    status_match = re.search(r"(  const statusByKind = \{\n)([\s\S]*?)(\n  \};)", images_content)
    if not status_match:
        return False
    status_block = status_match.group(2)
    status_additions = [
        key
        for key in _TYPED_ERROR_KINDS
        if not re.search(r"(?m)^\s*" + re.escape(key) + r":\s*\d+,", status_block)
    ]
    if status_additions:
        lines = [f"    {key}: 422," for key in status_additions]
        images_content = (
            images_content[: status_match.start(2)]
            + status_block
            + "\n"
            + "\n".join(lines)
            + images_content[status_match.end(2) :]
        )
        changed_images = True

    if not changed_metrics and not changed_images:
        return False
    if GATEWAY_ERROR_KINDS_MARKER not in metrics_content:
        return False
    if changed_metrics:
        metrics.write_text(metrics_content, encoding="utf-8")
    if changed_images:
        images.write_text(images_content, encoding="utf-8")
    return True


QUALITY_GATE_MARKER = "ninja:quality-gate"


def _patch_quality_gate(worker):
    """Let image turns continue an existing conversation and report its real id."""
    chatgpt_path = pathlib.Path(worker) / "src" / "chatgpt.js"
    route_path = pathlib.Path(worker) / "src" / "routes" / "images.js"
    if not chatgpt_path.is_file() or not route_path.is_file():
        return False
    content = chatgpt_path.read_text(encoding="utf-8")
    route = route_path.read_text(encoding="utf-8")
    if QUALITY_GATE_MARKER in content and QUALITY_GATE_MARKER in route:
        return False

    anchor = (
        "  let p = await ensureLoggedIn(slot);\n"
        "\n"
        "  if (!options.reuseChat) await ensureNewChat(p);\n"
        "  else await composerPreflight(p);"
    )
    if content.count(anchor) != 2:
        return False
    replacement = (
        "  let p = await ensureLoggedIn(slot);\n"
        "\n"
        "  // ninja:quality-gate — continue an existing conversation when asked.\n"
        "  if (options.conversationId) {\n"
        "    await openConversation(p, options.conversationId);\n"
        "    options.reuseChat = true;\n"
        "  }\n"
        "\n"
        "  if (!options.reuseChat) await ensureNewChat(p);\n"
        "  else await composerPreflight(p);"
    )
    content = content.replace(anchor, replacement)

    return_anchor = "  return {\n    ...result,\n    applied: {"
    if content.count(return_anchor) not in (1, 2):
        return False
    content = content.replace(
        return_anchor,
        "  return {\n    ...result,\n    // ninja:quality-gate — the chat this turn actually used.\n"
        "    conversationId: result.conversationId || conversationIdFromUrl(p.url()),\n"
        "    applied: {",
    )
    chatgpt_path.write_text(content, encoding="utf-8")

    route_anchor = "    let firstApplied = null;"
    if route.count(route_anchor) != 1:
        return False
    route = route.replace(
        route_anchor,
        "    let firstApplied = null;\n    let firstConversationId = conversationId;",
        1,
    )
    route = route.replace(
        "            reuseChat: i > 0,",
        "            reuseChat: i > 0,\n            conversationId: i === 0 ? conversationId : undefined,",
        1,
    )
    route = route.replace(
        "          if (i === 0 && result.applied) firstApplied = result.applied;",
        "          if (i === 0 && result.applied) firstApplied = result.applied;\n"
        "          if (i === 0 && result.conversationId) firstConversationId = result.conversationId;",
        1,
    )
    route = route.replace(
        "        conversation_id: conversationId,",
        "        conversation_id: firstConversationId || conversationId,",
        1,
    )
    route_path.write_text(route, encoding="utf-8")
    return True


QUALITY_GATE_V2_MARKER = "ninja:quality-gate-v2"

QUALITY_GATE_HELPERS = "// ninja:quality-gate-v2 — project-aware conversation URLs.\n// Project chats live at /g/<project>/c/<uuid>; opening /c/<uuid> returns 404.\nfunction normalizeConversationUrl(raw) {\n  try {\n    const url = new URL(String(raw || ''));\n    if (url.hostname !== 'chatgpt.com') return null;\n    if (!/^(\\/g\\/[^/]+)?\\/c\\/[0-9a-f-]{36}$/i.test(url.pathname)) return null;\n    return url.origin + url.pathname;\n  } catch (err) {\n    return null;\n  }\n}\n\nfunction conversationUrlFromPage(raw) {\n  return normalizeConversationUrl(raw);\n}\n\nasync function openConversationUrl(page, raw) {\n  const target = normalizeConversationUrl(raw);\n  if (!target) {\n    const err = new Error('Invalid conversation_url');\n    err.status = 400;\n    err.code = 'invalid_request';\n    throw err;\n  }\n  const response = await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 45000 });\n  if (!response || response.status() >= 400) {\n    const err = new Error('Conversation did not load (project-aware URL)');\n    err.status = 404;\n    err.code = 'conversation_not_found';\n    throw err;\n  }\n  return target;\n}\n\n"




def _patch_quality_gate_v2(worker):
    """Upgrade the v1 quality-gate patch to project-aware conversation URLs.

    v1 recorded only the UUID and reopened /c/<uuid>, which 404s for chats that live
    inside a ChatGPT project (/g/<project>/c/<uuid>). v2 carries the full page URL
    from generation through review and refinement. Every fragment is guarded, so this
    also upgrades already-patched worker copies.
    """
    chatgpt_path = pathlib.Path(worker) / "src" / "chatgpt.js"
    route_path = pathlib.Path(worker) / "src" / "routes" / "images.js"
    if not chatgpt_path.is_file() or not route_path.is_file():
        return False
    content = chatgpt_path.read_text(encoding="utf-8")
    route = route_path.read_text(encoding="utf-8")
    changed = False

    helper_anchor = "async function completeText(prompt, options = {}) {"
    if QUALITY_GATE_HELPERS not in content and content.count(helper_anchor) == 1:
        content = content.replace(helper_anchor, QUALITY_GATE_HELPERS + helper_anchor, 1)
        changed = True

    v1_block = (
        "  // ninja:quality-gate — continue an existing conversation when asked.\n"
        "  if (options.conversationId) {\n"
        "    await openConversation(p, options.conversationId);\n"
        "    options.reuseChat = true;\n"
        "  }\n"
    )
    v2_block = (
        "  // ninja:quality-gate-v2 — continue an existing conversation when asked (project-aware).\n"
        "  if (options.conversationUrl) {\n"
        "    await openConversationUrl(p, options.conversationUrl);\n"
        "    options.reuseChat = true;\n"
        "  } else if (options.conversationId) {\n"
        "    await openConversation(p, options.conversationId);\n"
        "    options.reuseChat = true;\n"
        "  }\n"
    )
    if v1_block in content:
        content = content.replace(v1_block, v2_block)
        changed = True

    return_line = (
        "    conversationId: result.conversationId || conversationIdFromUrl(p.url()),"
    )
    if return_line in content and "conversationUrl: result.conversationUrl" not in content:
        content = content.replace(
            return_line,
            return_line
            + "\n    conversationUrl: result.conversationUrl || conversationUrlFromPage(p.url()),",
        )
        changed = True

    text_open = "      if (options.conversationId) await openConversation(p, options.conversationId);"
    text_at = content.find(text_open)
    if text_at != -1 and "openConversationUrl(p, options.conversationUrl)" not in content[text_at:text_at + 400]:
        # Scope the guard to this call site: other handlers already reference
        # openConversationUrl, so a file-wide check silently skipped the text turn
        # (the review chat kept reopening /c/<uuid> and 404ing inside a project).
        content = content[:text_at] + (
            "      if (options.conversationUrl) await openConversationUrl(p, options.conversationUrl);\n"
            "      else if (options.conversationId) await openConversation(p, options.conversationId);"
        ) + content[text_at + len(text_open):]
        changed = True

    chat_conv = "  const conversationId = req.body.conversation_id ?? null;"
    if chat_conv in route and "req.body.conversation_url" not in route:
        route = route.replace(
            chat_conv,
            chat_conv
            + "\n  const conversationUrl = typeof req.body.conversation_url === 'string' ? req.body.conversation_url : null;",
            1,
        )
        changed = True
    if "      conversationUrl,\n" not in route:
        route = route.replace(
            "      conversationId,\n      job,",
            "      conversationId,\n      conversationUrl,\n      job,",
        )
        changed = True
    response_line = "      conversation_id: result.conversation_id || null,"
    if response_line in route and "conversation_url: result.conversation_url" not in route:
        route = route.replace(
            response_line,
            response_line
            + "\n      conversation_url: result.conversation_url || conversationUrl || null,",
            1,
        )
        changed = True

    gen_conv = "  const conversationId = req.body.conversation_id || null;"
    gen_at = route.find(gen_conv)
    if gen_at != -1 and "const conversationUrl" not in route[gen_at:gen_at + 1500]:
        # Scope the check to this handler: the edits route already declares the
        # variable, so a file-wide guard silently skipped the generations route
        # and every image job died with "conversationUrl is not defined".
        route = route.replace(
            gen_conv,
            gen_conv
            + "\n  const conversationUrl = typeof req.body.conversation_url === 'string' ? req.body.conversation_url : null;",
            1,
        )
        changed = True
    option_line = "            conversationId: i === 0 ? conversationId : undefined,"
    if option_line in route and "conversationUrl: i === 0" not in route:
        route = route.replace(
            option_line,
            option_line + "\n            conversationUrl: i === 0 ? conversationUrl : undefined,",
            1,
        )
        changed = True
    first_line = "    let firstConversationId = conversationId;"
    if first_line in route and "firstConversationUrl" not in route:
        route = route.replace(
            first_line, first_line + "\n    let firstConversationUrl = conversationUrl;", 1
        )
        changed = True
    capture = "          if (i === 0 && result.conversationId) firstConversationId = result.conversationId;"
    if capture in route and "result.conversationUrl" not in route:
        route = route.replace(
            capture,
            capture
            + "\n          if (i === 0 && result.conversationUrl) firstConversationUrl = result.conversationUrl;",
            1,
        )
        changed = True
    gen_response = "        conversation_id: firstConversationId || conversationId,"
    if gen_response in route and "conversation_url: firstConversationUrl" not in route:
        route = route.replace(
            gen_response,
            gen_response + "\n        conversation_url: firstConversationUrl || conversationUrl,",
            1,
        )
        changed = True

    if changed:
        chatgpt_path.write_text(content, encoding="utf-8")
        route_path.write_text(route, encoding="utf-8")
    return changed


REFINE_NO_STALE_MARKER = "ninja:refine-no-stale-extract"
REFINE_NO_STALE_JS = _asset("refine_no_stale_extract.js")
REFINE_TEXT_REPLY_MARKER = "ninja:refine-text-reply-fastfail"
USAGE_LIMIT_TEXT_MARKER = "ninja:usage-limit-text-fastfail"
REFINE_REFUSAL_LINE = (
    "  if (tailChanged && refusalPatterns.some(pattern => isNew(pattern))) return 'refused';"
)
REFINE_TEXT_REPLY_JS = _asset("refine_text_reply_fastfail.js")

_REFINE_CONTEXT_RE = re.compile(
    r"  (?:const |let )?result = await waitAndExtractImage\(p, beforeState, \{\n"
    r"    prompt,\n"
    r"    thinkingMode: thinkingState\.mode \|\| thinkingMode,\n"
    r"    refs: (referencesConfirmed|referencesAttached),\n"
    r"(?P<extra>(?:    [^\n]*\n)*?)"
    r"  \}\);"
)
_REFINE_FALLBACK_FRESH = (
    "  const newImageId = newImageIds.length > 0\n"
    "    ? newImageIds[newImageIds.length - 1]\n"
    "    : await p.evaluate(() => {"
)
_REFINE_FALLBACK_LEGACY = (
    "  let newImageId = newImageIds.length > 0\n"
    "    ? newImageIds[newImageIds.length - 1]\n"
    "    : await p.evaluate(() => {"
)
# In reuse mode the old "last existing container" fallback always returned the previous
# image's id, so the reuse wait/throw branch below was unreachable. Selecting null forces
# the wait branch to run and raise no_new_image when nothing new appeared.
_REFINE_FALLBACK_GUARDED = (
    "  let newImageId = newImageIds.length > 0\n"
    "    ? newImageIds[newImageIds.length - 1]\n"
    "    : context.reuseChat ? null : await p.evaluate(() => {"
)


def _patch_refine_no_stale_extract(worker):
    """A reused chat already shows the previous image.

    The upstream extraction fell back to "last image in DOM" when it saw no NEW container.
    In reuse mode that is the OLD image, so a refinement looked successful while returning
    identical bytes. Reuse mode now skips that fallback, waits for a genuinely new
    container and otherwise raises ``no_new_image`` (the Hub then performs a real image
    edit). Fresh chats keep the historical fallback. Upgrade-aware: a v1 worker already
    carries the marker and the wait branch, so the guard is repaired in place.

    Also installs the text-reply fast-fail (same verdict class): when the LAST assistant
    turn in an existing chat newly asks for the image to be uploaded, the model will never
    produce a new image, so waiting the full generation window only ends in an uncertain
    504 that blocks the Hub's deterministic edit fallback. The predicate reports
    ``text_reply`` and this patch maps it to the typed 422 ``no_new_image``.
    """
    chatgpt_path = pathlib.Path(worker) / "src" / "chatgpt.js"
    route_path = pathlib.Path(worker) / "src" / "routes" / "images.js"
    if not chatgpt_path.is_file() or not route_path.is_file():
        return False
    content = chatgpt_path.read_text(encoding="utf-8")
    route = route_path.read_text(encoding="utf-8")
    initial_content = content

    def add_reuse(match):
        block = match.group(0)
        if re.search(r"(?m)^    reuseChat:", match.group("extra")):
            return block
        refs = match.group(1)
        return block.replace(
            f"    refs: {refs},\n",
            f"    refs: {refs},\n    reuseChat: !!options.reuseChat,\n",
            1,
        )

    content, replaced = _REFINE_CONTEXT_RE.subn(add_reuse, content)
    if replaced != 2:
        return False

    if _REFINE_FALLBACK_GUARDED not in content:
        if _REFINE_FALLBACK_LEGACY in content:
            content = content.replace(_REFINE_FALLBACK_LEGACY, _REFINE_FALLBACK_GUARDED, 1)
        elif _REFINE_FALLBACK_FRESH in content:
            content = content.replace(_REFINE_FALLBACK_FRESH, _REFINE_FALLBACK_GUARDED, 1)
        else:
            return False

    # Install/refresh the wait+throw else-branch: upgrade a v1-injected block (marker +
    # comments + wait branch + trailing fallback log) or replace the fresh fallback log.
    asset = REFINE_NO_STALE_JS.rstrip()
    if REFINE_NO_STALE_MARKER in content:
        asset_re = re.compile(
            r"(?ms)^[ \t]*// ninja:refine-no-stale-extract\n.*?^  \} else \{\n"
            r"    console\.log\('\[extract\] No new image container found vs beforeState[^\n]*\n"
            r"  \}$"
        )
        content, replaced = asset_re.subn(lambda match: asset, content, count=1)
        if replaced != 1:
            return False
    else:
        fresh_tail_re = re.compile(
            r"  \} else \{\n"
            r"    console\.log\('\[extract\] No new image container found vs beforeState[^\n]*\n"
            r"  \}"
        )
        content, replaced = fresh_tail_re.subn(lambda match: asset, content, count=1)
        if replaced != 1:
            return False
    if REFINE_NO_STALE_MARKER not in content:
        return False

    changed = content != initial_content
    if changed:
        chatgpt_path.write_text(content, encoding="utf-8")

    route_changed = False
    edits_start = route.find("router.post('/v1/images/edits'")
    edits_end = route.find("function normalizeMessageContent")
    if edits_start != -1 and edits_end > edits_start:
        segment = route[edits_start:edits_end]
        anchor = "        ab_selected_index: applied.ab_selected_index || null,\n      },"
        if anchor in segment and "conversation_url: result.conversationUrl" not in segment:
            segment = segment.replace(
                anchor,
                "        ab_selected_index: applied.ab_selected_index || null,\n"
                "        conversation_url: result.conversationUrl || null,\n"
                "      },",
                1,
            )
            route = route[:edits_start] + segment + route[edits_end:]
            route_changed = True
            route_path.write_text(route, encoding="utf-8")
    return changed or route_changed


def _patch_refine_text_reply_fastfail(worker):
    """Fast-fail a reuse turn whose model replies with text asking for the image upload.

    Live evidence (v0.18.1): in a reused chat after a review turn, ChatGPT sometimes
    answers the correction prompt with "Please upload the previously generated banner…"
    and never renders a new image. The gateway then waited the full 240 s generation
    window and returned 504 (timeout = uncertain), which correctly blocked the Hub's
    Image-Edit fallback and kept the original. That outcome is actually deterministic:
    no new image was produced. ``imageOutcomePredicate`` now reports ``text_reply`` when
    the LAST assistant turn in a chat with an existing image newly asks for an upload;
    this patch maps it to the typed 422 ``no_new_image`` (already known to the Hub as a
    certain no-image result that permits the deterministic edit fallback).

    The asset also carries ``ninja:usage-limit-text-fastfail`` (a plain "not enough usage
    available" / "image generation limit" reply maps to the existing 'limit' outcome ->
    gateway rate_limit/429 -> Hub rate_limited + account cooldown, instead of a 240s
    timeout -> unknown) and preserves upstream's refusalPatterns -> 'refused' line that
    v0.18.2-v0.21.4 had accidentally replaced. Upgrade-aware: a worker carrying the old
    refine block is rewritten in place on its next start; an already-current block is a
    no-op. Idempotent; fail-open when anchors drift.
    """
    chatgpt_path = pathlib.Path(worker) / "src" / "chatgpt.js"
    if not chatgpt_path.is_file():
        return False
    content = chatgpt_path.read_text(encoding="utf-8")
    initial = content
    current_asset = REFINE_TEXT_REPLY_JS.rstrip()

    if REFINE_TEXT_REPLY_MARKER in content:
        # Upgrade path: older workers carry the refine marker, but their injected block
        # replaced upstream's refusalPatterns line and predates the usage-limit fast-fail.
        # Replace the injected block in place when it is not current; current is a no-op.
        if USAGE_LIMIT_TEXT_MARKER in content and REFINE_REFUSAL_LINE in content:
            return False
        start = content.find("  // ninja:refine-text-reply-fastfail")
        end = content.find("\n\n  return false;\n}", start)
        if start == -1 or end == -1:
            return False
        content = content[:start] + current_asset + content[end:]
        if (
            REFINE_TEXT_REPLY_MARKER not in content
            or USAGE_LIMIT_TEXT_MARKER not in content
            or REFINE_REFUSAL_LINE not in content
        ):
            return False
        chatgpt_path.write_text(content, encoding="utf-8")
        return True

    predicate_anchor = (
        "  if (tailChanged && refusalPatterns.some(pattern => isNew(pattern))) return 'refused';\n"
        "\n"
        "  return false;\n"
        "}"
    )
    if content.count(predicate_anchor) != 1:
        return False
    content = content.replace(
        predicate_anchor,
        current_asset + "\n\n  return false;\n}",
        1,
    )

    # Read the last assistant message for logging/model_message on text_reply too.
    old_cond = "if (result_type === 'policy' || result_type === 'refused') {"
    old_cond_gen = (
        "if (result_type === 'policy' || result_type === 'refused'"
        " || result_type === 'generation_failed') {"
    )
    if old_cond_gen in content:
        content = content.replace(
            old_cond_gen,
            "if (result_type === 'policy' || result_type === 'refused'"
            " || result_type === 'generation_failed' || result_type === 'text_reply') {",
            1,
        )
    elif old_cond in content:
        content = content.replace(
            old_cond,
            "if (result_type === 'policy' || result_type === 'refused'"
            " || result_type === 'text_reply') {",
            1,
        )
    else:
        return False

    err_anchor = "      refused: 'ChatGPT refused to generate this image',\n"
    if content.count(err_anchor) != 1:
        return False
    content = content.replace(
        err_anchor,
        err_anchor
        + "      text_reply:\n"
        + "        'ChatGPT replied with text asking for the image upload instead of generating a new image (no new image produced).',\n",
        1,
    )

    code_map_re = re.compile(r"    const codeMap = \{([^}]*)\};")
    match = code_map_re.search(content)
    if not match:
        return False
    if "text_reply:" not in match.group(1):
        new_map = match.group(1).rstrip()
        if not new_map.endswith(","):
            new_map += ","
        new_map += " text_reply: 'no_new_image' "
        content = content[: match.start(1)] + new_map + content[match.end(1) :]

    model_anchor = "      refused: tail || '',\n"
    if content.count(model_anchor) != 1:
        return False
    content = content.replace(
        model_anchor,
        model_anchor + "      text_reply: tail || '',\n",
        1,
    )

    if REFINE_TEXT_REPLY_MARKER not in content:
        return False
    chatgpt_path.write_text(content, encoding="utf-8")
    return content != initial


WORKSPACE_CHOOSE_MARKER = "ninja:workspace-choose"
WORKSPACE_SCAN_MARKER = "ninja:workspace-scan"
WORKSPACE_SESSION_MARKER = "ninja:workspace-session-snapshot"
WORKSPACE_SESSION_V2_MARKER = "ninja:workspace-session-snapshot-v2"
WORKSPACE_CHOOSE_JS = _asset("workspace_choose.js")
_WORKSPACE_CHOOSER_BLOCK = re.compile(
    r"// ninja:workspace-choose[^\n]*\n(?://[^\n]*\n)*async function ninjaChoosePersonalWorkspace\(page\) \{[\s\S]*?\n\}\n(?:\n)*"
)
_WORKSPACE_SCAN_BLOCK = re.compile(
    r"// ninja:workspace-scan[^\n]*\n(?://[^\n]*\n)*async function ninjaScanWorkspacePlans\(page\) \{[\s\S]*?\n\}\n(?:\n)*"
)
WORKSPACE_CHOICE_BLOCKER = "workspace_choice_required"
LOGIN_MODAL_MARKER = "ninja:login-modal-fallback"


def _patch_login_modal_fallback(worker):
    """Recover when ``/auth/login`` renders an empty shell.

    Live evidence (2026-12-17, Thomas Plus): ``https://chatgpt.com/auth/login`` sometimes
    loads with only the title and no DOM (the SPA never boots). Auto-login then waits
    the full field timeout and reports ``login_form_changed``. The home page renders, and
    its "Log in" button opens a modal whose email input (placeholder "Email address") and
    exact "Continue" button carry the same flow. This patch broadens the email selector
    for that modal, falls back home → Log in → modal once when the direct login page has
    no form, and accepts an exact "Continue" button as the submit.
    Idempotent; fail-open on anchor drift.
    """
    auto = pathlib.Path(worker) / "src" / "auto-login.js"
    if not auto.is_file():
        return False
    content = auto.read_text(encoding="utf-8")
    if LOGIN_MODAL_MARKER in content:
        return False
    initial = content

    old_sel = (
        "    const emailInput = page.locator(\n"
        "      'input[name=\"username\"], input[id=\"username\"], input[type=\"email\"], "
        "input[name=\"email\"], input[id=\"email\"]'\n"
        "    ).first();"
    )
    new_sel = (
        "    // ninja:login-modal-fallback — also match the home login modal's email input.\n"
        "    const emailInput = page.locator(\n"
        "      'input[name=\"username\"], input[id=\"username\"], input[type=\"email\"], "
        "input[name=\"email\"], input[id=\"email\"], input[placeholder*=\"Email\"], "
        "input[aria-label*=\"Email\"]'\n"
        "    ).first();"
    )
    if old_sel in content:
        content = content.replace(old_sel, new_sel, 1)
    elif new_sel not in content:
        return False

    old_hit = (
        "      if (hit < 0) {\n"
        "        throw new Error(\n"
        "          `neither the email field nor a Log in button appeared within ` +\n"
        "            `${Math.round(FIELD_TIMEOUT_MS / 1000)}s`,\n"
        "        );\n"
        "      }"
    )
    new_hit = (
        "      if (hit < 0) {\n"
        "        // ninja:login-modal-fallback — /auth/login can boot as an empty shell\n"
        "        // (title only, no DOM, observed 2026-12-17). The home page renders and its\n"
        "        // \"Log in\" button opens a modal with the email field; recover once there.\n"
        "        console.log('[auto-login] /auth/login showed no form — recovering via home Log in modal');\n"
        "        await gotoWithChallengeRetry(page, 'https://chatgpt.com/', { attempts: 1, label: 'auto-login' });\n"
        "        await page.waitForTimeout(2500);\n"
        "        const homeLogin = page.locator('button:has-text(\"Log in\"), a:has-text(\"Log in\")').first();\n"
        "        if (await homeLogin.isVisible({ timeout: 15000 }).catch(() => false)) {\n"
        "          await homeLogin.click().catch(() => {});\n"
        "          await page.waitForTimeout(1500);\n"
        "          if (await waitForThroughChallenge(page, emailInput, { timeout: FIELD_TIMEOUT_MS, label: 'auto-login' })) {\n"
        "            console.log('[auto-login] Email field visible in home login modal');\n"
        "            return;\n"
        "          }\n"
        "        }\n"
        "        throw new Error(\n"
        "          `neither the email field nor a Log in button appeared within ` +\n"
        "            `${Math.round(FIELD_TIMEOUT_MS / 1000)}s`,\n"
        "        );\n"
        "      }"
    )
    if old_hit in content:
        content = content.replace(old_hit, new_hit, 1)
    elif new_hit not in content:
        return False

    old_submit = "      const emailSubmit = page.locator('button[type=\"submit\"]').first();"
    new_submit = (
        "      // ninja:login-modal-fallback — the modal submit may not be type=submit.\n"
        "      const emailSubmit = page.locator('button[type=\"submit\"], button:text-is(\"Continue\")').first();"
    )
    if old_submit in content:
        content = content.replace(old_submit, new_submit, 1)
    elif new_submit not in content:
        return False

    if LOGIN_MODAL_MARKER not in content:
        return False
    auto.write_text(content, encoding="utf-8")
    return content != initial


def _patch_workspace_choose(worker):
    """Select the target workspace at login, probe every workspace, save PAID sessions.

    Multi-workspace accounts land on ``auth.openai.com/workspace`` after TOTP. Entries are
    buttons ``button[name="workspace_id"]`` with a workspace UUID value (live 2026-12-18:
    "Không gian làm việc của GDC" Business plan and "H Personal account HCY" Plus plan).
    The injected helper records every entry to ``auth/workspaces.json``; the
    ``CHATGPT_WORKSPACE`` env (from the account row's ``workspace_id``) selects the target
    ("personal"/"" = personal/normal workspace; a UUID = that exact entry; a missing target
    fails with ``workspace_choice_required`` instead of logging into the wrong/Free
    workspace). After chat-ready and before ``saveSession``, ``workspace-scan`` switches
    the ``_account`` cookie once per workspace (personal via ``_account=personal``,
    business via its chooser UUID), reads Settings -> Account, and restores the selected
    workspace cookie. Only a Settings-confirmed PAID workspace gets its Playwright storage
    state saved under ``auth/workspaces/<key>.json`` (0600); Free/unknown workspaces keep
    no session and stale snapshot files are removed. Hub then starts each paid sibling
    from its saved session (no second full login) and only paid workspaces may dispatch.
    Fail-open/idempotent: older helper blocks (including duplicate scan definitions from
    earlier upgrade paths) are removed before the current asset is inserted once.
    """
    auto = pathlib.Path(worker) / "src" / "auto-login.js"
    diag = pathlib.Path(worker) / "src" / "login-diagnostics.js"
    if not auto.is_file() or not diag.is_file():
        return False
    content = auto.read_text(encoding="utf-8")
    diag_content = diag.read_text(encoding="utf-8")
    initial, initial_diag = content, diag_content
    current_helper = (
        WORKSPACE_CHOOSE_MARKER in content
        and WORKSPACE_SCAN_MARKER in content
        and WORKSPACE_SESSION_MARKER in content
        and WORKSPACE_SESSION_V2_MARKER in content
        and "CHATGPT_WORKSPACE" in content
        and "ninjaScanWorkspacePlans" in content
        and "step(page, 'workspace-choose'" in content
        and "step(page, 'workspace-scan'" in content
    )
    if not current_helper:
        # Remove every previous workspace helper block (including the duplicate scan
        # definitions older upgrade paths left behind), then insert the current asset once.
        content = _WORKSPACE_CHOOSER_BLOCK.sub("", content)
        content = _WORKSPACE_SCAN_BLOCK.sub("", content)
        if "step(page, 'workspace-choose'" not in content:
            step_anchor = "    // Step 6: Wait for ChatGPT to be ready (composer editor visible).\n"
            if content.count(step_anchor) != 1:
                return False
            step = (
                '    // ninja:workspace-choose — multi-workspace accounts land on "Choose a\n'
                '    // workspace" after TOTP; pick the target workspace before chat-ready.\n'
                "    await step(page, 'workspace-choose', async () => {\n"
                "      const picked = await ninjaChoosePersonalWorkspace(page);\n"
                "      if (picked) console.log('[auto-login] Workspace selected — continuing to chat');\n"
                "    });\n\n"
            )
            content = content.replace(step_anchor, step + step_anchor, 1)
        if "step(page, 'workspace-scan'" not in content:
            scan_anchor = "    // Step 7: Save session\n"
            if content.count(scan_anchor) != 1:
                return False
            scan_step = (
                "    // ninja:workspace-scan — after login, probe each recorded workspace's\n"
                "    // Settings -> Account plan (switching _account temporarily, then restoring\n"
                "    // the selected workspace) and save only the PAID workspace sessions.\n"
                "    await step(page, 'workspace-scan', async () => {\n"
                "      await ninjaScanWorkspacePlans(page);\n"
                "    });\n\n"
            )
            content = content.replace(scan_anchor, scan_step + scan_anchor, 1)
        anchor = "async function autoLogin(context) {"
        if content.count(anchor) != 1:
            return False
        content = content.replace(
            anchor, WORKSPACE_CHOOSE_JS.rstrip() + "\n\n" + anchor, 1
        )
    if (
        WORKSPACE_CHOOSE_MARKER not in content
        or WORKSPACE_SCAN_MARKER not in content
        or WORKSPACE_SESSION_MARKER not in content
        or WORKSPACE_SESSION_V2_MARKER not in content
        or "step(page, 'workspace-scan'" not in content
        or "step(page, 'workspace-choose'" not in content
    ):
        return False

    old_blockers = "  'login_form_changed',\n  'unknown',\n];"
    if WORKSPACE_CHOICE_BLOCKER not in diag_content:
        if old_blockers not in diag_content:
            return False
        diag_content = diag_content.replace(
            old_blockers,
            "  'login_form_changed',\n  '"
            + WORKSPACE_CHOICE_BLOCKER
            + "',\n  'unknown',\n];",
            1,
        )
    if "blocker: '" + WORKSPACE_CHOICE_BLOCKER + "'" not in diag_content:
        rule_anchor = (
            "    re: /two.?factor|2fa|multi.?factor|authenticator app|one.?time (code|password)|enter the (6|six).?digit|verification code|код подтверждения/i,\n"
            "  },\n];"
        )
        if rule_anchor not in diag_content:
            return False
        rule = (
            "    re: /two.?factor|2fa|multi.?factor|authenticator app|one.?time (code|password)|enter the (6|six).?digit|verification code|код подтверждения/i,\n"
            "  },\n"
            "  {\n"
            "    // Workspace chooser, not a broken login form: password+TOTP succeeded and\n"
            "    // OpenAI asks which workspace to open. Auto-login picks the target workspace;\n"
            "    // this rule keeps the failure named when that selection cannot be made.\n"
            "    blocker: 'workspace_choice_required',\n"
            "    re: /choose a workspace|chọn không gian làm việc|انتخاب فضای کاری|auth\\.openai\\.com\\/workspace/i,\n"
            "  },\n];"
        )
        diag_content = diag_content.replace(rule_anchor, rule, 1)
    if "blocker: '" + WORKSPACE_CHOICE_BLOCKER + "'" not in diag_content:
        return False
    if content != initial:
        auto.write_text(content, encoding="utf-8")
    if diag_content != initial_diag:
        diag.write_text(diag_content, encoding="utf-8")
    return content != initial or diag_content != initial_diag

PASSWORD_FALLBACK_MARKER = "ninja:password-fallback"


def _patch_password_fallback(worker):
    """Click 'Continue with password' when OpenAI shows the email-verification screen.

    The verification page (title "Check your inbox") offers an official alternative
    "Continue with password" button. Auto-login used to fail there with a
    device_verification blocker. This patch injects a small helper and calls it at the
    start of the password-field step, just before waiting for the password input.
    """
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_MARKER in content:
        return False

    helper_anchor = "async function autoLogin("
    if helper_anchor not in content:
        return False
    content = content.replace(
        helper_anchor,
        PASSWORD_FALLBACK_JS.rstrip() + "\n\n" + helper_anchor,
        1,
    )

    step_anchor = "    await step(page, 'password-field', async () => {\n"
    if content.count(step_anchor) != 1:
        return False
    content = content.replace(
        step_anchor,
        step_anchor
        + "      // ninja:password-fallback — use the provider's own password path when\n"
        + "      // an email-verification screen is shown instead of the password field.\n"
        + "      await clickContinueWithPassword(page);\n",
        1,
    )
    if PASSWORD_FALLBACK_MARKER not in content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V2_MARKER = "ninja:password-fallback-v2"


def _patch_password_fallback_v2(worker):
    """Replace the one-shot v1 helper with a polling version that waits for the screen."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V2_MARKER in content:
        return False
    helper_re = re.compile(
        r"// ninja:password-fallback\nasync function clickContinueWithPassword\([^)]*\) \{[\s\S]*?\n\}\n\n"
    )
    if helper_re.search(content):
        content = helper_re.sub(PASSWORD_FALLBACK_V2_JS.rstrip() + "\n\n", content, count=1)
    else:
        helper_anchor = "async function autoLogin("
        if helper_anchor not in content:
            return False
        content = content.replace(
            helper_anchor, PASSWORD_FALLBACK_V2_JS.rstrip() + "\n\n" + helper_anchor, 1
        )
    # v1 call has no argument; v2 accepts an optional timeout, so it stays compatible.
    if "await clickContinueWithPassword(page);" not in content:
        step_anchor = "    await step(page, 'password-field', async () => {\n"
        if content.count(step_anchor) != 1:
            return False
        content = content.replace(
            step_anchor,
            step_anchor
            + "      // ninja:password-fallback-v2 — poll for the provider's password path\n"
            + "      await clickContinueWithPassword(page, 12000);\n",
            1,
        )
    if PASSWORD_FALLBACK_V2_MARKER not in content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V3_MARKER = "ninja:password-fallback-v3"


def _patch_password_fallback_v3(worker):
    """Replace v2 with an all-frames search for the password fallback button."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V3_MARKER in content:
        return False
    helper_re = re.compile(
        r"// ninja:password-fallback[\s\S]*?async function clickContinueWithPassword\([^)]*\) \{[\s\S]*?\n\}\n\n"
    )
    if helper_re.search(content):
        content = helper_re.sub(PASSWORD_FALLBACK_V3_JS.rstrip() + "\n\n", content, count=1)
    else:
        helper_anchor = "async function autoLogin("
        if helper_anchor not in content:
            return False
        content = content.replace(
            helper_anchor, PASSWORD_FALLBACK_V3_JS.rstrip() + "\n\n" + helper_anchor, 1
        )
    if "clickContinueWithPassword(page" not in content:
        step_anchor = "    await step(page, 'password-field', async () => {\n"
        if content.count(step_anchor) != 1:
            return False
        content = content.replace(
            step_anchor,
            step_anchor
            + "      // ninja:password-fallback-v3 — search all frames for the password path\n"
            + "      await clickContinueWithPassword(page, 12000);\n",
            1,
        )
    if PASSWORD_FALLBACK_V3_MARKER not in content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V4_MARKER = "ninja:password-fallback-v4"


def _patch_password_fallback_v4(worker):
    """Give the button-poller the whole password wait window (60s)."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V4_MARKER in content:
        return False
    changed = False
    for old in (
        "await clickContinueWithPassword(page);",
        "await clickContinueWithPassword(page, 12000);",
    ):
        if old in content:
            content = content.replace(
                old,
                "// ninja:password-fallback-v4 — poll the whole password wait window\n"
                "      await clickContinueWithPassword(page, FIELD_TIMEOUT_MS);",
                1,
            )
            changed = True
            break
    if changed and PASSWORD_FALLBACK_V4_MARKER not in content:
        # mark on the helper line so node --check and doctor can verify it
        content = content.replace(
            "// ninja:password-fallback-v3",
            "// ninja:password-fallback-v3 (v4: full window)",
            1,
        )
    if PASSWORD_FALLBACK_V4_MARKER not in content:
        content = content.replace(
            "async function clickContinueWithPassword",
            "// ninja:password-fallback-v4\nasync function clickContinueWithPassword",
            1,
        )
    if not changed and "// ninja:password-fallback-v4" not in content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V5_MARKER = "ninja:password-fallback-v5"


def _patch_password_fallback_v5(worker):
    """Remove duplicate helper definitions; keep one text-based all-frame clicker."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V5_MARKER in content:
        return False
    # Remove every existing helper definition (v1..v4), including its leading comment.
    pattern = re.compile(
        r"(?:\n)?// ninja:password-fallback[^\n]*\n"
        r"async function clickContinueWithPassword\([^)]*\) \{[\s\S]*?\n\}\n"
    )
    content, removed = pattern.subn("\n", content)
    anchor = "async function autoLogin("
    if anchor not in content:
        return False
    content = content.replace(
        anchor, PASSWORD_FALLBACK_V5_JS.rstrip() + "\n\n" + anchor, 1
    )
    if "clickContinueWithPassword(page" not in content.split(anchor)[1][:4000]:
        # the call site may have been removed with a helper; restore it
        step = "    await step(page, 'password-field', async () => {\n"
        if step not in content:
            return False
        content = content.replace(
            step,
            step
            + "      // ninja:password-fallback-v5 — use the provider's password path\n"
            + "      await clickContinueWithPassword(page, FIELD_TIMEOUT_MS);\n",
            1,
        )
    if PASSWORD_FALLBACK_V5_MARKER not in content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


TOTP_ALL_FRAMES_MARKER = "ninja:totp-all-frames"
TOTP_ALL_FRAMES_V2_MARKER = "ninja:totp-all-frames-v2"

_TOTP_FIELD_ANCHOR = "async function findCodeField(page) {"
_TOTP_ASSET_RE = re.compile(
    r"(?ms)^// ninja:totp-all-frames\n.*?(?=^async function findCodeField\(page\) \{)"
)
_TOTP_SINGLE_LEGACY = "  const single = await findSingleField(page);"
_TOTP_SINGLE_PATCHED = (
    "  // ninja:totp-all-frames — look in every frame, not just the main one\n"
    "  const single = await ninjaFindCodeField(page) || await findSingleField(page);"
)
_TOTP_SUBMIT_ANCHOR = (
    "async function submitCode(page, lastField) {\n"
    "  const buttons = page.locator('button[type=\"submit\"]');"
)
_TOTP_SUBMIT_PATCHED = (
    "async function submitCode(page, lastField, frame) {\n"
    "  // ninja:totp-all-frames-v2 — submit through the frame that owns the code field.\n"
    "  if (await ninjaSubmitCode(page, lastField, frame)) return;\n"
    "  const buttons = page.locator('button[type=\"submit\"]');"
)
_TOTP_ENTER_ANCHOR = "  await submitCode(page, found.fields[found.fields.length - 1]);"
_TOTP_ENTER_PATCHED = (
    "  // ninja:totp-all-frames-v2 — pass the owning frame through to submitCode.\n"
    "  await submitCode(page, found.fields[found.fields.length - 1], found.frame);"
)


def _patch_totp_all_frames(worker):
    """Find/fill the MFA code field in any frame, including six-segment inputs.

    v2 extends the v1 all-frames single-field search with six visible maxlength=1
    inputs in a row and submits through the owning frame (its own submit button, then
    Enter on the last segment and its form button) instead of only the main frame.
    v1 copies are upgraded in place; every step is guarded so an upstream restructure
    leaves the worker untouched (fail-open).
    """
    path = pathlib.Path(worker) / "src" / "totp-step.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    initial = content
    asset = TOTP_ALL_FRAMES_JS.rstrip()

    if TOTP_ALL_FRAMES_MARKER in content:
        content, replaced = _TOTP_ASSET_RE.subn(lambda match: asset + "\n\n", content, count=1)
        if replaced != 1:
            return False
    else:
        if content.count(_TOTP_FIELD_ANCHOR) != 1:
            return False
        content = content.replace(_TOTP_FIELD_ANCHOR, asset + "\n\n" + _TOTP_FIELD_ANCHOR, 1)

    if _TOTP_SINGLE_PATCHED not in content:
        if content.count(_TOTP_SINGLE_LEGACY) != 1:
            return False
        content = content.replace(_TOTP_SINGLE_LEGACY, _TOTP_SINGLE_PATCHED, 1)

    if "async function submitCode(page, lastField, frame) {" not in content:
        if content.count(_TOTP_SUBMIT_ANCHOR) != 1:
            return False
        content = content.replace(_TOTP_SUBMIT_ANCHOR, _TOTP_SUBMIT_PATCHED, 1)

    if _TOTP_ENTER_PATCHED not in content:
        if content.count(_TOTP_ENTER_ANCHOR) != 1:
            return False
        content = content.replace(_TOTP_ENTER_ANCHOR, _TOTP_ENTER_PATCHED, 1)

    if (
        TOTP_ALL_FRAMES_MARKER not in content
        or TOTP_ALL_FRAMES_V2_MARKER not in content
        or "ninjaSubmitCode(page, lastField, frame)" not in content
        or "function frameUrlSafe(" not in content
    ):
        return False
    if content == initial:
        return False
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V6_MARKER = "ninja:password-fallback-v6"


def _patch_password_fallback_v6(worker):
    """Remove duplicate password-fallback helpers/calls; keep exactly one of each."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V6_MARKER in content:
        return False

    # 1) Remove ALL helper defs (with their leading ninja comments), including v5.
    helper_re = re.compile(
        r"\n?// ninja:password-fallback[^\n]*\n"
        r"async function clickContinueWithPassword\([^)]*\) \{[\s\S]*?\n\}\n"
    )
    content, removed_helpers = helper_re.subn("\n", content)

    # 2) Remove ALL call lines and their ninja comments near the password step.
    call_re = re.compile(
        r"^[ \t]*// ninja:password-fallback[^\n]*\n"
        r"(?:[ \t]*//[^\n]*\n)*"
        r"[ \t]*await clickContinueWithPassword\(page[^\n]*\);\n",
        re.MULTILINE,
    )
    content, removed_calls = call_re.subn("", content)
    # Any bare calls left without a comment (defensive).
    content = re.sub(
        r"^[ \t]*await clickContinueWithPassword\(page[^\n]*\);\n",
        "",
        content,
        flags=re.MULTILINE,
    )

    # 3) Re-add exactly one helper (v5 implementation) before autoLogin.
    anchor = "async function autoLogin("
    if anchor not in content:
        return False
    content = content.replace(
        anchor, PASSWORD_FALLBACK_V5_JS.rstrip() + "\n\n" + anchor, 1
    )
    # 4) Re-add exactly one call at the password step.
    step = "    await step(page, 'password-field', async () => {\n"
    if content.count(step) != 1:
        return False
    content = content.replace(
        step,
        step
        + "      // ninja:password-fallback-v6 — single password-path fallback\n"
        + "      await clickContinueWithPassword(page, FIELD_TIMEOUT_MS);\n",
        1,
    )
    if PASSWORD_FALLBACK_V6_MARKER not in content:
        # v5 JS already has its own marker; add v6 marker to the call comment.
        content = content.replace(
            "// ninja:password-fallback-v6 — single password-path fallback",
            "// ninja:password-fallback-v6 — single password-path fallback",
            1,
        )
    path.write_text(content, encoding="utf-8")
    return True


PASSWORD_FALLBACK_V7_MARKER = "ninja:password-fallback-v7"


def _patch_password_fallback_v7(worker):
    """Collapse all password-fallback helpers/calls; handle multi-line comment blocks."""
    path = pathlib.Path(worker) / "src" / "auto-login.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    if PASSWORD_FALLBACK_V7_MARKER in content:
        return False
    before_defs = content.count("async function clickContinueWithPassword")
    before_calls = content.count("await clickContinueWithPassword(page")

    helper_re = re.compile(
        r"\n?// ninja:password-fallback[^\n]*\n"
        r"(?://[^\n]*\n)*"
        r"async function clickContinueWithPassword\([^)]*\) \{[\s\S]*?\n\}\n"
    )
    content, _ = helper_re.subn("\n", content)

    call_re = re.compile(
        r"^[ \t]*// ninja:password-fallback[^\n]*\n"
        r"(?:[ \t]*//[^\n]*\n)*"
        r"[ \t]*await clickContinueWithPassword\(page[^\n]*\);\n",
        re.MULTILINE,
    )
    content, _ = call_re.subn("", content)
    content = re.sub(
        r"^[ \t]*await clickContinueWithPassword\(page[^\n]*\);\n",
        "", content, flags=re.MULTILINE,
    )

    anchor = "async function autoLogin("
    if anchor not in content or content.count(anchor) != 1:
        return False
    content = content.replace(
        anchor, PASSWORD_FALLBACK_V5_JS.rstrip() + "\n\n" + anchor, 1
    )
    step = "    await step(page, 'password-field', async () => {\n"
    if content.count(step) != 1:
        return False
    content = content.replace(
        step,
        step
        + "      // ninja:password-fallback-v7 — one password-path fallback\n"
        + "      await clickContinueWithPassword(page, FIELD_TIMEOUT_MS);\n",
        1,
    )
    after_defs = content.count("async function clickContinueWithPassword")
    after_calls = content.count("await clickContinueWithPassword(page")
    if after_defs != 1 or after_calls != 1:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def _patch_reference_output_scope(worker):
    """Require assistant ownership for reference generations and edits."""
    path = pathlib.Path(worker) / "src" / "chatgpt.js"
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    initial=content
    check = _asset("reference_output_scope.js").rstrip()
    if PATCH_MARKERS["reference_output"] in content:
        # Replace the whole injected block (comment + submittedTurn/helper + fromAssistant).
        # The first two-space closing line after the marker ends fromAssistant; an older
        # inline definition ended in "  );". Both shapes upgrade in place, and re-writing
        # an already-current block is a no-op (idempotent).
        asset_re = re.compile(r"(?ms)^  // ninja:reference-output-scope\n.*?^  (?:\};|\);)$")
        content, count = asset_re.subn(lambda match: check, content)
        if count != 2:
            return False
        return _write_reference_output_patch(path, initial, content)
    replacements = (
        ("function canvasExtractInPage({ targetId, prevSrcs }) {",
         "function canvasExtractInPage({ targetId, prevSrcs, requireAssistant = false }) {\n" + check),
        ("function imageOutcomePredicate({ previousImageIds, previousLargeImages, previousTailText }) {",
         "function imageOutcomePredicate({ previousImageIds, previousLargeImages, previousTailText, requireAssistant = false }) {\n" + check),
        ("    previousTailText: beforeState.tailText || '',",
         "    previousTailText: beforeState.tailText || '',\n    requireAssistant: !!context.requireAssistant,"),
        ("    referencesAttached = await uploadPrimaryAndRefs(p, null, options.references);",
         """    referencesAttached = await uploadPrimaryAndRefs(p, null, options.references);
    if (referencesAttached !== options.references.length) {
      await removePendingAttachments(p).catch(() => {});
      const err = new Error('ChatGPT did not confirm every requested reference attachment');
      err.code = 'upload_failed';
      throw err;
    }"""),
        ("    refs: referencesAttached,\n", "    refs: referencesAttached,\n    requireAssistant: referencesAttached > 0,\n"),
        ("    refs: referencesConfirmed,\n", "    refs: referencesConfirmed,\n    requireAssistant: !!imageInput || refs.length > 0,\n"),
        ("      if (hasBtn) {\n        const downloadResult",
         "      if (hasBtn && !predicateArgs.requireAssistant) {\n        const downloadResult"),
        ("{ targetId: newImageId, prevSrcs: previousLargeImages }",
         "{ targetId: newImageId, prevSrcs: previousLargeImages, requireAssistant: predicateArgs.requireAssistant }"),
    )
    for anchor, replacement in replacements:
        if content.count(anchor) != 1:
            return False
        content = content.replace(anchor, replacement, 1)
    first=content.index("function imageOutcomePredicate(")
    last=content.index("async function readProgressIndicators(",first)
    predicate=content[first:last]
    if content.count("if (inUserTurn(img)) continue;") != 2 or predicate.count(".filter(notInUserTurn)") != 2:
        return False
    content = content.replace("if (inUserTurn(img)) continue;", "if (inUserTurn(img) || !fromAssistant(img)) continue;")
    predicate=predicate.replace(".filter(notInUserTurn)", ".filter(el => notInUserTurn(el) && fromAssistant(el))")
    predicate=predicate.replace("  if (tailChanged && (isNew('image", "  if (!requireAssistant && tailChanged && (isNew('image")
    predicate=predicate.replace("  if (tailChanged && (isNew('изображение", "  if (!requireAssistant && tailChanged && (isNew('изображение")
    first=content.index("function imageOutcomePredicate(")
    last=content.index("async function readProgressIndicators(",first)
    content=content[:first]+predicate+content[last:]
    # A container may be a user upload with a new selector; canvas should still
    # search the current assistant turn when the shortlisted container was wrong.
    scoped = "  const scope = targetId ? document.getElementById(targetId) : document;"
    if content.count(scoped) != 1:
        return False
    content = content.replace(scoped, """
  let scope = targetId ? document.getElementById(targetId) : document;
  if (requireAssistant && (!scope || !fromAssistant(scope))) {
    scope = document;
    targetId = null;
  }""".lstrip("\n"), 1)
    return _write_reference_output_patch(path,initial,content)


def _write_reference_output_patch(path,initial,content):
    """Use the new loading card as positive confirmation of a submitted image turn."""
    if "ninja:match-image-turn-prompt" not in content:
        replacements=(
            ("function canvasExtractInPage({ targetId, prevSrcs, requireAssistant = false }) {",
             "// ninja:match-image-turn-prompt\nfunction canvasExtractInPage({ targetId, prevSrcs, requireAssistant = false, hubPrompt = '' }) {"),
            ("function imageOutcomePredicate({ previousImageIds, previousLargeImages, previousTailText, requireAssistant = false }) {",
             "function imageOutcomePredicate({ previousImageIds, previousLargeImages, previousTailText, requireAssistant = false, hubPrompt = '' }) {"),
            ("    requireAssistant: !!context.requireAssistant,",
             "    requireAssistant: !!context.requireAssistant,\n    hubPrompt: context.hubPrompt || '',"),
            ("requireAssistant: predicateArgs.requireAssistant }",
             "requireAssistant: predicateArgs.requireAssistant, hubPrompt: predicateArgs.hubPrompt }"),
        )
        for anchor,replacement in replacements:
            if content.count(anchor)!=1:
                return False
            content=content.replace(anchor,replacement,1)
    if "ninja:image-submit-evidence" not in content:
        replacements=(
            ("""[data-message-author-role="user"], [data-content-search-unit-key$=":user"]').length""",
             """[data-message-author-role="user"], [data-content-search-unit-key$=":user"], [data-turn="user"], [data-testid="user-message"]').length"""),
            ("  const stopBefore = !!(await p.$(STOP_BTN).catch(() => null));",
             """  const stopBefore = !!(await p.$(STOP_BTN).catch(() => null));
  // ninja:image-submit-evidence
  const imageLoading = '[data-testid="image-gen-loading-game-board"]';
  const isImageTurn = /^(?:Generate an image|Edit this image):/.test(text);
  const loadingBefore = isImageTurn && !!(await p.$(imageLoading).catch(() => null));"""),
            ("  const submitDeadline = Date.now() + 12000;",
             "  const submitDeadline = Date.now() + (isImageTurn ? 25000 : 12000);"),
            ("    if (capture?.postAccepted) { submitted = true; break; }",
             """    if (capture?.postAccepted) { submitted = true; break; }
    if (isImageTurn && !loadingBefore && (await p.$(imageLoading).catch(() => null))) { submitted = true; break; }"""),
            ("    const err = new Error('Prompt submit not confirmed (no new user turn, composer unchanged)');\n    err.code = 'page_load_failed';",
             """    const err = new Error('Prompt submit not confirmed (no new user turn, composer unchanged)');
    err.code = isImageTurn ? 'server_error' : 'page_load_failed';"""),
        )
        for anchor,replacement in replacements:
            if content.count(anchor)!=1:
                return False
            content=content.replace(anchor,replacement,1)
    if content==initial:
        return False
    path.write_text(content,encoding="utf-8")
    return True


def _patch_single_image_turn(worker):
    root=pathlib.Path(worker)/"src"
    chat=root/"chatgpt.js"
    route=root/"routes"/"images.js"
    if not chat.is_file() or not route.is_file():
        return False
    source=chat.read_text(encoding="utf-8")
    routing=route.read_text(encoding="utf-8")
    marker="ninja:single-image-turn"
    old_context="requireAssistant: referencesAttached > 0 || !!options.hubJobId,"
    context=old_context+"\n    hubPrompt: options.hubJobId ? finalPrompt : '',"
    if marker in source and marker in routing:
        patched=source
        if source.count(old_context)==1 and context not in source:
            patched=source.replace(old_context,context,1)
        begin=patched.index("// ninja:single-image-turn")
        end=patched.index("async function generateImage(",begin)
        patched=patched[:begin]+_asset("single_image_turn.js").rstrip()+"\n\n"+patched[end:]
        if patched!=source:
            chat.write_text(patched,encoding="utf-8")
        return patched!=source
    if marker not in source:
        first=source.index("async function generateImage(")
        end=source.index("async function editImage(",first)
        section=source[first:end]
        begin="  await typeAndSubmit(p, finalPrompt, preserveAttachments);"
        complete="  if (thinkingState.verified) markHealthyCompletion(slot);"
        if section.count(begin)!=1 or section.count(complete)!=1 or "requireAssistant: referencesAttached > 0" not in section:
            return False
        section=section.replace(begin,"""  const previousLoading = await p.locator('[data-testid="image-gen-loading-game-board"]').count().catch(() => 0);
  const stopProgress = startHubImageProgress(p, options.hubJobId, previousLoading);
  let result;
  try {
    await typeAndSubmit(p, finalPrompt, preserveAttachments);""")
        section=section.replace("  const result = await waitAndExtractImage","  result = await waitAndExtractImage")
        section=section.replace("requireAssistant: referencesAttached > 0,",context)
        section=section.replace(complete,"""    if (options.hubOutputCount > 1) {
      result.batch_images = await collectHubGallery(p, options.hubOutputCount, beforeState.largeImages || [], result);
    }
  } finally { stopProgress(); }
"""+complete)
        source=source[:first]+_asset("single_image_turn.js").rstrip()+"\n\n"+section+source[end:]
    if marker not in routing:
        first=routing.index("router.post('/v1/images/generations'")
        end=routing.index("// Conditional middleware for /edits",first)
        section=routing[first:end]
        anchors=("  const n = clampN(req.body.n);","            reuseChat: i > 0,","          const item = {};")
        if any(section.count(anchor)!=1 for anchor in anchors):
            return False
        section=section.replace(anchors[0],"""  // ninja:single-image-turn
  const hubJobId = /^[a-f0-9-]{36}$/.test(req.body.hub_job_id || '') ? req.body.hub_job_id : null;
  const hubOutputCount = hubJobId ? Math.max(1, Math.min(4, Number(req.body.hub_output_count) || 1)) : 1;
  const turn = hubOutputCount > 1;
  const n = turn ? 1 : clampN(req.body.n);""")
        section=section.replace(anchors[1],anchors[1]+"\n            hubJobId, hubOutputCount,")
        section=section.replace(anchors[2],"""          if (turn) {
            const batch = result.batch_images || [result];
            for (const output of batch.slice(0, hubOutputCount)) {
              if (!output.b64_json) continue;
              if (response_format === 'b64_json') out.push({b64_json:output.b64_json});
              else {
                const filename = saveImage(output.b64_json,output.contentType,output_format);
                out.push({url:`${host}/images/${filename}`});
              }
            }
            return out;
          }
"""+anchors[2])
        section=section.replace("results.length < n","results.length < (turn ? hubOutputCount : n)").replace("n_requested: n","n_requested: turn ? hubOutputCount : n")
        routing=routing[:first]+section+routing[end:]
    chat.write_text(source,encoding="utf-8")
    route.write_text(routing,encoding="utf-8")
    return True


_READY_IMAGE_PATH_BLOCK = """  const detectionMs = Date.now() - waitStart;
  const renderStarted = performance.now();
  if (context.singleHubImage && context.hubPrompt) {
    const ready = await waitForReadyGeneratedImage(p,{
      previous:beforeState.largeImages || [],prompt:context.hubPrompt,
      deadline:renderStarted+RENDER_WAIT_MS,
    }).catch(() => null);
    if (ready) {
      console.log(`[image-latency] path=ready_card detect_ms=${detectionMs} extract_ms=${Math.round(performance.now()-renderStarted)}`);
      return ready;
    }
  }
  const renderRemaining = Math.max(0, RENDER_WAIT_MS-(performance.now()-renderStarted));
  if (renderRemaining) await p.waitForTimeout(renderRemaining).catch(() => {});"""


def _patch_ready_image(worker):
    """Try the completed single-image card within the existing render budget.

    Upgrade-aware: an installed workspace already carrying ``// ninja:ready-image`` gets
    its probe block replaced in place (the probe is deliberately conservative and must
    be updatable without a fresh workspace copy). A second call is a no-op. Missing
    anchors leave the file untouched (fail-open).
    """
    path=pathlib.Path(worker)/"src"/"chatgpt.js"
    if not path.is_file():
        return False
    source=path.read_text(encoding="utf-8")
    initial=source
    marker="// ninja:ready-image"
    asset=_asset("ready_image.js").rstrip()
    if "ninja:single-image-turn" not in source or "ninja:match-image-turn-prompt" not in source:
        return False
    wait_anchor="async function waitAndExtractImage("
    if source.count(wait_anchor)!=1:
        return False
    if marker in source:
        begin=source.index(marker)
        end=source.index(wait_anchor,begin)
        source=source[:begin]+asset+"\n\n"+source[end:]
    else:
        source=source.replace(wait_anchor,asset+"\n\n"+wait_anchor,1)

    hub_anchor="    hubPrompt: options.hubJobId ? finalPrompt : '',"
    if "singleHubImage: !!options.hubJobId && options.hubOutputCount === 1," not in source:
        if source.count(hub_anchor)!=1:
            return False
        source=source.replace(
            hub_anchor,
            hub_anchor+"\n    singleHubImage: !!options.hubJobId && options.hubOutputCount === 1,",
            1,
        )
    if "path=ready_card" not in source:
        render_anchor="  await p.waitForTimeout(RENDER_WAIT_MS).catch(() => console.log('Page navigated during render wait — continuing anyway'));"
        if source.count(render_anchor)!=1:
            return False
        source=source.replace(render_anchor,_READY_IMAGE_PATH_BLOCK,1)
    if "path=download_button" not in source:
        download_anchor="    console.log('Downloaded via button:', download.suggestedFilename());"
        if source.count(download_anchor)!=1:
            return False
        source=source.replace(
            download_anchor,
            "    console.log(`[image-latency] path=download_button detect_ms=${detectionMs} extract_ms=${Math.round(performance.now()-renderStarted)}`);",
            1,
        )
    if "path=legacy_canvas" not in source:
        canvas_anchor="      console.log('Canvas extraction successful.');"
        if source.count(canvas_anchor)!=1:
            return False
        source=source.replace(
            canvas_anchor,
            "      console.log(`[image-latency] path=legacy_canvas detect_ms=${detectionMs} extract_ms=${Math.round(performance.now()-renderStarted)}`);",
            1,
        )
    if marker not in source:
        return False
    if source==initial:
        return False
    path.write_text(source,encoding="utf-8")
    return True


def _patch_receipts(worker):
    chat = pathlib.Path(worker) / "src/chatgpt.js"
    router = chat.parent / "routes/images.js"
    if not chat.is_file() or not router.is_file():
        return False
    src, routes = chat.read_text(encoding="utf-8"), router.read_text(encoding="utf-8")
    marker = "// ninja:single-image-turn"
    if marker not in src or "hubOutputCount" not in routes or "ninja:ready-image" not in src:
        return False
    updated = src
    if "// ninja:durable-turn-v1" in src:
        updated = src[:src.index("// ninja:durable-turn-v1")] + src[src.index(marker):]
    updated = updated.replace(marker, _asset("recover_turn.js").rstrip() + "\n\n" + marker, 1)
    if "const finishReceipt =" not in updated:
        anchor = "  const stopProgress = startHubImageProgress("
        end = "} finally { stopProgress(); }"
        if updated.count(anchor) != 1 or updated.count(end) != 1:
            return False
        updated = updated.replace(anchor, "  const finishReceipt = hubCapture(p, options.hubJobId, finalPrompt, options.hubOutputCount, conversationIdFromUrl(p.url()));\n" + anchor)
        updated = updated.replace(end, "} finally { stopProgress(); finishReceipt(result); }")
    if "module.exports.hubReadTurn =" not in updated:
        updated = updated.rstrip() + "\nmodule.exports.hubReadTurn = hubReadTurn;\n"
    route = routes
    if "// ninja:recovery-route" in route:
        start = route.index("// ninja:recovery-route")
        route = route[:start] + route[route.index("module.exports = router;", start):]
    if "module.exports = router;" in route:
        route = route.replace("module.exports = router;", """// ninja:recovery-route
router.post('/v1/hub/read-turn', async (req,res) => {
  const id = req.body?.job;
  if (!/^[a-f0-9-]{36}$/.test(id || '')) return res.sendStatus(400);
  if (checkQueueFull(res,Date.now())) return;
  try {
    const saved = await submitJob(ctx => require('../chatgpt').hubReadTurn(id,ctx));
    return res.json({saved:saved===true, reason:typeof saved==='string'?saved:null});
  } catch { return res.status(409).json({saved:false}); }
});
module.exports = router;""", 1)
    if route != routes:
        router.write_text(route, encoding="utf-8")
    if src != updated:
        chat.write_text(updated, encoding="utf-8")
    return src != updated or route != routes


def apply_worker_patches(worker):
    """Apply every patch to ``worker``; never raises, returns the applied names."""
    applied = []
    for name in (*PATCH_ORDER, "_patch_receipts"):
        function = globals()[name]
        try:
            if function(worker):
                applied.append(name)
        except Exception as exc:  # noqa: BLE001 - a patch must never break the worker
            print(f"[patches] {name} failed (ignored): {exc}", file=sys.stderr)
    return applied
