"""Wave-3 gateway hardening tests.

Covers: six-segment TOTP inputs inside the auth iframe (plus owning-frame submit and
sanitized frame logging), browser launch failures classified as certain pre-send
failures, gateway secrets stripped from the Playwright launch environment, and the
login-blocker guidance exposed by ``account_status``. Every JS check runs against a
temp copy of the vendored gateway; the real vendor/ directory is never modified.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from hub import gateway_patches as patches
from hub.gateway_errors import (
    CERTAIN_GATEWAY_FAILURE_KINDS,
    blocker_guidance,
    parse_gateway_failure,
)

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "gpt-web-gateway"
NODE = shutil.which("node")


def _fresh_worker(tmp_path):
    if not NODE or not (VENDOR / "src" / "totp-step.js").is_file():
        pytest.skip("vendored gateway and Node are required")
    worker = tmp_path / "gateway"
    shutil.copytree(VENDOR / "src", worker / "src")
    return worker


def _node_check(path):
    result = subprocess.run(
        [NODE, "--check", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, f"node --check failed for {path}:\n{result.stderr}"


def _run_node(script):
    result = subprocess.run(
        [NODE, "-"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, f"node fixture failed:\n{result.stdout}\n{result.stderr}"


# --------------------------------------------------------------------------- registry
def test_patch_registry_includes_wave3_markers():
    assert patches.PATCH_MARKERS["totp_all_frames"] == "ninja:totp-all-frames"
    assert patches.PATCH_MARKERS["totp_all_frames_v2"] == "ninja:totp-all-frames-v2"
    assert patches.PATCH_MARKERS["browser_clean_env"] == "ninja:browser-clean-env"
    assert "_patch_totp_all_frames" in patches.PATCH_ORDER
    assert "_patch_browser_env" in patches.PATCH_ORDER


def test_apply_worker_patches_fresh_copy_installs_every_registered_marker(tmp_path):
    worker = _fresh_worker(tmp_path)
    applied = patches.apply_worker_patches(worker)
    assert "_patch_totp_all_frames" in applied
    assert "_patch_browser_env" in applied
    text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (worker / "src").rglob("*.js")
    )
    missing = [key for key, marker in patches.PATCH_MARKERS.items() if marker not in text]
    assert missing == []
    _node_check(worker / "src" / "totp-step.js")
    _node_check(worker / "src" / "browser.js")


# ------------------------------------------------------------------ TOTP / iframe (1,5)
TOTP_NODE_FIXTURE = r"""
const assert = require('node:assert/strict');
const { fillTotpStep } = require(__TOTP_PATH__);
const CODE = '123456';
const generateTOTP = () => CODE;
const AUTH_FRAME_URL = 'https://auth.openai.com/mfa-challenge?error=totp&state=secret#frag';
// The patched helper logs the sanitized frame URL with console.log directly; capture
// those lines so the fixture can assert on exactly what an operator would see.
const consoleLines = [];
console.log = (...args) => { consoleLines.push(args.map(String).join(' ')); };

function attrMatches(el, selector) {
  const tag = selector.startsWith('button') ? 'button' : 'input';
  if ((el.tag || 'input') !== tag) return false;
  const attrs = [...selector.matchAll(/\[([^\]=]+)="([^"]*)"\]/g)];
  return attrs.every((m) => String(el[m[1]] == null ? '' : el[m[1]]) === m[2]);
}

function buildPage({ mainButtons = [], iframeButtons = [], iframeInputs = [], mainInputs = [], withFrames = true } = {}) {
  const state = { clock: 0, url: AUTH_FRAME_URL, fills: [], clicks: [], presses: [], logs: [] };
  function handle(frameName, el) {
    return {
      async isVisible() { return el.visible !== false; },
      async getAttribute(name) {
        if (el[name] == null || el[name] === '') return null;
        return String(el[name]);
      },
      async fill(value) { state.fills.push({ frame: frameName, id: el.id, value: String(value) }); },
      async press(key) { state.presses.push({ frame: frameName, id: el.id, key }); },
      async click() {
        state.clicks.push(el.id);
        if (el.submit) state.url = 'https://chatgpt.com/';
      },
      async evaluate(fn) {
        return fn({ closest: (selector) => (selector === 'form' ? (el.form || null) : null) });
      },
    };
  }
  function makeFrame(name, inputs, buttons) {
    function listed(selector) {
      if (selector === 'input') return inputs;
      if (selector === 'body') return [];
      if (selector.startsWith('button')) {
        return buttons.filter((b) => attrMatches({ tag: 'button', ...b }, selector));
      }
      return inputs.filter((el) => attrMatches(el, selector));
    }
    return {
      locator(selector) {
        return {
          async count() { return listed(selector).length; },
          nth(i) { const el = listed(selector)[i]; return el ? handle(name, el) : null; },
        };
      },
      url() { return name === 'main' ? 'https://chatgpt.com/?q=chat' : AUTH_FRAME_URL; },
    };
  }
  const mainFrame = makeFrame('main', mainInputs, mainButtons);
  const iframeFrame = makeFrame('iframe', iframeInputs, iframeButtons);
  const page = {
    url: () => state.url,
    locator(selector) { return mainFrame.locator(selector); },
    waitForTimeout(ms) { state.clock += ms; },
  };
  if (withFrames) page.frames = () => [mainFrame, iframeFrame];
  return { state, page };
}

function segments() {
  return Array.from({ length: 6 }, (_, i) => ({
    id: 'seg' + i, tag: 'input', type: 'tel', maxlength: '1', inputmode: 'numeric', visible: true,
  }));
}

async function fill(page, state) {
  await fillTotpStep(page, 'SECRET', {
    now: () => state.clock,
    log: (line) => state.logs.push(String(line)),
    generateTOTP,
  });
}

(async () => {
  // A) Six segment boxes inside the auth iframe: digits go to the iframe and its own
  // submit button is clicked (the main-frame decoy button must not be).
  {
    const { state, page } = buildPage({
      mainButtons: [{ id: 'main-submit', type: 'submit', visible: true, submit: true }],
      iframeButtons: [{ id: 'iframe-submit', type: 'submit', visible: true, submit: true }],
      iframeInputs: segments(),
    });
    await fill(page, state);
    assert.deepStrictEqual(state.fills.map((f) => f.value), CODE.split(''), 'one digit per segment');
    assert.ok(state.fills.every((f) => f.frame === 'iframe'), 'digits must be filled in the iframe');
    assert.deepStrictEqual(state.clicks, ['iframe-submit'], 'owning frame button, not main-frame decoy');
    assert.deepStrictEqual(state.presses, []);
    const log = consoleLines.find((line) => line.includes('TOTP code field found in frame:'));
    assert.ok(log, 'frame log missing');
    assert.ok(!log.includes('?') && !log.includes('error=totp') && !log.includes('#frag'), log);
    assert.ok(log.endsWith('https://auth.openai.com/mfa-challenge'), log);
  }

  // B) No submit button in the owning frame: Enter on the last segment, then its form
  // button is clicked from that same last segment.
  {
    const inputs = segments();
    const { state, page } = buildPage({
      mainButtons: [{ id: 'main-submit', type: 'submit', visible: true, submit: true }],
      iframeButtons: [],
      iframeInputs: inputs,
    });
    let formClicks = 0;
    const form = {
      querySelector(selector) {
        if (selector !== 'button[type="submit"]') return null;
        return { click() { formClicks += 1; state.url = 'https://chatgpt.com/'; } };
      },
    };
    inputs[5].form = form;
    await fill(page, state);
    assert.deepStrictEqual(state.fills.map((f) => f.value), CODE.split(''));
    assert.deepStrictEqual(state.presses, [{ frame: 'iframe', id: 'seg5', key: 'Enter' }]);
    assert.equal(formClicks, 1, 'the form submit button was not clicked from the last segment');
    assert.deepStrictEqual(state.clicks, [], 'a main-frame button must not be clicked');
  }

  // C) Single-field code input inside the iframe (historical shape) still submits there.
  {
    const { state, page } = buildPage({
      mainButtons: [{ id: 'main-submit', type: 'submit', visible: true, submit: true }],
      iframeButtons: [{ id: 'iframe-submit', type: 'submit', visible: true, submit: true }],
      iframeInputs: [{ id: 'iframe-code', tag: 'input', name: 'code', type: 'text', visible: true }],
    });
    await fill(page, state);
    assert.deepStrictEqual(state.fills.map((f) => f.value), [CODE]);
    assert.deepStrictEqual(state.clicks, ['iframe-submit']);
  }

  // D) Legacy page object without frames(): segment boxes + main-frame submit still work
  // through the upstream fallback (fail-open).
  {
    const { state, page } = buildPage({
      mainButtons: [{ id: 'main-submit', type: 'submit', visible: true, submit: true }],
      mainInputs: segments(),
      withFrames: false,
    });
    await fill(page, state);
    assert.deepStrictEqual(state.fills.map((f) => f.value), CODE.split(''));
    assert.deepStrictEqual(state.clicks, ['main-submit']);
  }

  // E) Same fallback for a main-frame single field.
  {
    const { state, page } = buildPage({
      mainButtons: [{ id: 'main-submit', type: 'submit', visible: true, submit: true }],
      mainInputs: [{ id: 'main-code', tag: 'input', name: 'code', type: 'text', visible: true }],
      withFrames: false,
    });
    await fill(page, state);
    assert.deepStrictEqual(state.fills.map((f) => f.value), [CODE]);
    assert.deepStrictEqual(state.clicks, ['main-submit']);
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""


def test_totp_all_frames_patch_fills_iframe_segments_and_submits(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_totp_all_frames(worker) is True
    totp_path = worker / "src" / "totp-step.js"
    _node_check(totp_path)
    content = totp_path.read_text(encoding="utf-8")
    assert content.count("function ninjaFindCodeField(") == 1
    assert content.count("function frameUrlSafe(") == 1
    assert content.count("function ninjaSubmitCode(") == 1
    assert "async function submitCode(page, lastField, frame) {" in content
    assert "await submitCode(page, found.fields[found.fields.length - 1], found.frame);" in content
    assert "console.log('[auto-login] TOTP code field found in frame:', frame.url())" not in content
    assert "ninja:totp-all-frames-v2" in content

    script = TOTP_NODE_FIXTURE.replace("__TOTP_PATH__", json.dumps(str(totp_path)))
    _run_node(script)

    assert patches._patch_totp_all_frames(worker) is False
    assert totp_path.read_text(encoding="utf-8") == content


def _v1_totp_source(source):
    """The v1 worker copy: single-field all-frames search only, main-frame submit."""
    v1_asset = (
        "// ninja:totp-all-frames\n"
        "async function ninjaFindCodeField(page) {\n"
        "  return null;\n"
        "}\n\n"
    )
    anchor = "async function findCodeField(page) {"
    assert source.count(anchor) == 1
    content = source.replace(anchor, v1_asset + anchor, 1)
    old = "  const single = await findSingleField(page);"
    assert content.count(old) == 1
    return content.replace(
        old,
        "  // ninja:totp-all-frames — look in every frame, not just the main one\n"
        "  const single = await ninjaFindCodeField(page) || await findSingleField(page);",
        1,
    )


def test_totp_all_frames_patch_upgrades_v1_copy_and_is_idempotent(tmp_path):
    worker = _fresh_worker(tmp_path)
    totp_path = worker / "src" / "totp-step.js"
    fresh = totp_path.read_text(encoding="utf-8")
    v1 = _v1_totp_source(fresh)
    assert "ninja:totp-all-frames" in v1
    assert "ninja:totp-all-frames-v2" not in v1
    assert "ninjaSubmitCode" not in v1
    totp_path.write_text(v1, encoding="utf-8")

    assert patches._patch_totp_all_frames(worker) is True
    upgraded = totp_path.read_text(encoding="utf-8")
    assert "ninja:totp-all-frames-v2" in upgraded
    assert "function ninjaFindCodeField(" in upgraded
    assert "frameUrlSafe" in upgraded
    assert "async function submitCode(page, lastField, frame) {" in upgraded
    assert "await submitCode(page, found.fields[found.fields.length - 1], found.frame);" in upgraded
    baseline = _fresh_worker(tmp_path / "baseline")
    assert patches._patch_totp_all_frames(baseline) is True
    assert upgraded == (baseline / "src" / "totp-step.js").read_text(encoding="utf-8")
    _node_check(totp_path)
    assert patches._patch_totp_all_frames(worker) is False
    assert totp_path.read_text(encoding="utf-8") == upgraded


def test_totp_all_frames_patch_fails_open_on_unknown_upstream(tmp_path):
    worker = _fresh_worker(tmp_path)
    totp_path = worker / "src" / "totp-step.js"
    changed = totp_path.read_text(encoding="utf-8").replace(
        "async function findCodeField(page) {", "async function locateCodeField(page) {", 1
    )
    totp_path.write_text(changed, encoding="utf-8")
    assert patches._patch_totp_all_frames(worker) is False
    assert totp_path.read_text(encoding="utf-8") == changed


def test_frame_url_helper_strips_query_and_hash():
    asset = (ROOT / "hub" / "patches" / "totp_all_frames.js").read_text(encoding="utf-8")
    start = asset.index("function frameUrlSafe(")
    end = asset.index("\n}", start) + 2
    helper = asset[start:end]
    script = (
        helper
        + "\nconst assert = require('node:assert/strict');\n"
        "assert.equal(frameUrlSafe({ url: () => 'https://auth.openai.com/mfa-challenge?error=totp&state=abc#frag' }), 'https://auth.openai.com/mfa-challenge');\n"
        "assert.equal(frameUrlSafe({ url: () => 'https://chatgpt.com/' }), 'https://chatgpt.com/');\n"
        "assert.equal(frameUrlSafe({ url: () => 'about:blank' }), 'about:blank');\n"
        "assert.equal(frameUrlSafe({ url: () => { throw new Error('detached'); } }), '');\n"
        "assert.equal(frameUrlSafe(null), '');\n"
    )
    _run_node(script)


# ------------------------------------------------------------ browser child env (4)
BROWSER_ENV_SAMPLE = (
    "const assert = require('node:assert/strict');\n"
    "const sample = {\n"
    "  API_KEY: 'gateway-secret', CHATGPT_PASSWORD: 'pw', CHATGPT_TOTP_SECRET: 'totp',\n"
    "  CHATGPT_EMAIL: 'user@example.com', APP_SECRET: 'app', ADMIN_PASSWORD: 'admin',\n"
    "  AGENT_API_KEY: 'agent', DATABASE_URL: 'sqlite:///hub.db', api_key: 'lower',\n"
    "  PATH: '/usr/bin', DISPLAY: ':99', RENDER_WAIT_SEC: '8',\n"
    "};\n"
    "const cleaned = cleanEnv(sample);\n"
    "assert.deepStrictEqual(Object.keys(cleaned).sort(), ['DISPLAY', 'PATH', 'RENDER_WAIT_SEC']);\n"
    "assert.equal(cleaned.PATH, '/usr/bin');\n"
    "assert.equal('API_KEY' in sample, true, 'the source env must not be mutated');\n"
    "assert.deepStrictEqual(cleanEnv(null), {});\n"
    "assert.deepStrictEqual(cleanEnv(undefined), {});\n"
)


def _browser_env_helper(source):
    start = source.index("const NINJA_BROWSER_ENV_DENY")
    fn_at = source.index("function cleanEnv(source)", start)
    end = source.index("\n}\n", fn_at) + 3
    return source[start:end]


def test_browser_clean_env_patch_installs_filtered_launch_env(tmp_path):
    worker = _fresh_worker(tmp_path)
    browser_path = worker / "src" / "browser.js"
    before = browser_path.read_text(encoding="utf-8")
    assert "cleanEnv(" not in before
    assert patches._patch_browser_env(worker) is True
    _node_check(browser_path)

    content = browser_path.read_text(encoding="utf-8")
    assert content.count("function cleanEnv(source)") == 1
    assert content.count("env: cleanEnv(process.env),") == 2
    assert content.count("ninja:browser-clean-env") >= 3
    for call in ("launchPersistentContext(tmpUserDataDir, {", "getChromium().launch({"):
        at = content.index(call)
        assert "env: cleanEnv(process.env)," in content[at : at + 400], call

    assert patches._patch_browser_env(worker) is False
    assert browser_path.read_text(encoding="utf-8") == content

    helper = _browser_env_helper(content)
    _run_node(helper + "\n" + BROWSER_ENV_SAMPLE)


def test_browser_clean_env_patch_upgrades_old_helper_and_fails_open(tmp_path):
    worker = _fresh_worker(tmp_path)
    browser_path = worker / "src" / "browser.js"
    assert patches._patch_browser_env(worker) is True
    upgraded = browser_path.read_text(encoding="utf-8")

    # An older installed copy carries the marker but a helper that does not filter.
    legacy_helper = (
        "// ninja:browser-clean-env\n"
        "function cleanEnv(source) {\n"
        "  return source || {};\n"
        "}\n"
    )
    legacy, count = re.subn(
        r"(?ms)^// ninja:browser-clean-env\n.*?^function cleanEnv\(source\) \{\n.*?^}\n",
        legacy_helper,
        upgraded,
        count=1,
    )
    assert count == 1
    browser_path.write_text(legacy, encoding="utf-8")
    assert patches._patch_browser_env(worker) is True
    assert browser_path.read_text(encoding="utf-8") == upgraded
    assert patches._patch_browser_env(worker) is False
    _node_check(browser_path)

    # Unknown upstream shape: no anchor, file untouched, no exception.
    changed = browser_path.read_text(encoding="utf-8").replace(
        "getChromium().launch({", "getChromium().launchBrowser({", 1
    )
    browser_path.write_text(changed, encoding="utf-8")
    assert patches._patch_browser_env(worker) is False
    assert browser_path.read_text(encoding="utf-8") == changed


# -------------------------------------------------------------- blocker guidance (2)
def test_blocker_guidance_maps_known_blockers_to_persian_hints():
    expected_tokens = {
        "device_verification": ("Continue with password", "e-mail"),
        "mfa_required": ("TOTP", "MFA"),
        "cloudflare_challenge": ("Cloudflare", "/login"),
        "credentials_rejected": ("auto-login", "ایمیل"),
        "session_unverifiable": ("Refresh status",),
    }
    hints = {}
    for blocker, tokens in expected_tokens.items():
        hint = blocker_guidance(blocker)
        assert isinstance(hint, str) and hint
        for token in tokens:
            assert token in hint, (blocker, token, hint)
        assert re.search(r"[\u0600-\u06ff]", hint), f"{blocker} hint must be Persian: {hint!r}"
        hints[blocker] = hint
    assert len(set(hints.values())) == len(hints), "each blocker needs its own hint"
    assert blocker_guidance("MFA_REQUIRED") == hints["mfa_required"]
    assert blocker_guidance("  credentials_rejected  ") == hints["credentials_rejected"]

    generic = blocker_guidance("")
    assert generic and blocker_guidance(None) == generic
    assert blocker_guidance("some_unknown_blocker") == generic
    assert blocker_guidance("   ") == generic
    assert generic not in hints.values()
    assert re.search(r"[\u0600-\u06ff]", generic)
    assert "/login" in generic


def test_account_status_exposes_blocker_hint(loaded, monkeypatch):
    from helpers import auth

    client, ctx = loaded
    h = auth(client)
    acc = client.post(
        "/api/accounts", json={"name": "BlockerHint", "autostart": False}, headers=h
    ).json()
    monkeypatch.setattr(ctx, "process_state", lambda a: "running")
    monkeypatch.setattr(ctx, "upstream_probe", lambda a: True)
    monkeypatch.setattr(
        ctx,
        "session_snapshot",
        lambda a: {"state": "unverified", "blocker": "mfa_required"},
    )

    status = ctx.account_status(ctx.query_account(acc["id"]))
    assert status["runtime"] == "online"
    assert status["session"] == "unverified"
    assert status["session_blocker"] == "mfa_required"
    assert status["session_blocker_hint"] == blocker_guidance("mfa_required")
    assert re.search(r"[\u0600-\u06ff]", status["session_blocker_hint"])

    # safe_account (the /api/accounts payload) carries the same hint to the UI.
    listed = [a for a in client.get("/api/accounts").json() if a["id"] == acc["id"]][0]
    assert listed["session_blocker_hint"] == status["session_blocker_hint"]

    # No blocker => the hint key is absent (not a misleading empty string).
    monkeypatch.setattr(ctx, "session_snapshot", lambda a: {"state": "connected", "blocker": None})
    clean = ctx.account_status(ctx.query_account(acc["id"]))
    assert clean["session"] == "connected"
    assert "session_blocker_hint" not in clean


# ---------------------------------------------------- browser launch failure (3)
def test_browser_launch_failure_message_is_a_certain_pre_send_failure():
    assert "browser_launch_failed" in CERTAIN_GATEWAY_FAILURE_KINDS
    messages = (
        "browserType.launch: Target page, context or browser has been closed",
        "Target page, context or browser has been closed",
        "Browser has been closed",
    )
    for kind in ("server_error", ""):
        for message in messages:
            body = {"error": {"message": message}}
            if kind:
                body["error_kind"] = kind
            parsed = parse_gateway_failure(500, body)
            assert parsed["kind"] == "browser_launch_failed", (kind, message)
            assert parsed["certain_failure"] is True, (kind, message)
            assert parsed["status"] == 500

    # Explicit non-ambiguous kinds are not rewritten by a message fallback.
    parsed = parse_gateway_failure(
        504,
        {
            "error_kind": "timeout",
            "error": {"message": "browserType.launch: Target page, context or browser has been closed"},
        },
    )
    assert parsed["kind"] == "timeout"
    assert parsed["certain_failure"] is False

    # Other server errors remain ambiguous.
    parsed = parse_gateway_failure(
        500, {"error_kind": "server_error", "error": {"message": "socket closed"}}
    )
    assert parsed["kind"] == "server_error"
    assert parsed["certain_failure"] is False


def test_browser_launch_failure_is_failed_end_to_end(loaded, monkeypatch):
    from helpers import auth
    from test_failure_classification import _failed_job

    client, ctx = loaded
    h = auth(client)
    acc = client.post(
        "/api/accounts", json={"name": "LaunchFailed", "autostart": False}, headers=h
    ).json()
    # The gateway reports a Playwright launch failure as HTTP 500 server_error; the Hub
    # must still treat it as a certain pre-send failure (failed, safe to re-submit).
    response = SimpleNamespace(
        status_code=500,
        headers={},
        data={
            "ok": False,
            "error_kind": "server_error",
            "error": {
                "message": "browserType.launch: Target page, context or browser has been closed"
            },
        },
    )
    job = _failed_job(client, ctx, monkeypatch, response, acc)
    assert job["status"] == "failed", job
    assert "browser_launch_failed" in job["error"]
    assert "safe to re-submit" in job["error"]
    assert "Nothing was delivered" in job["error"]
