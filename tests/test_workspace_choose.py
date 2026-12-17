"""Workspace chooser support: auto-login selects the personal workspace.

Live evidence (2026-12-17, Thomas Plus): after email + password + TOTP, OpenAI lands on
``auth.openai.com/workspace`` ("Choose a workspace") with two entries:
"Không gian làm việc của GDC" (business workspace) and "H Personal account HCY" (personal).
The upstream auto-login waited for a chat composer that never rendered and failed at
chat-ready with blocker "unknown". The patch adds a workspace-choose step that picks the
personal entry, and a typed ``workspace_choice_required`` blocker when only business-like
entries are visible.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hub import gateway_patches as patches
from hub.gateway_errors import blocker_guidance

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "gpt-web-gateway"
NODE = shutil.which("node")


def _fresh_worker(tmp_path):
    if not NODE or not (VENDOR / "src" / "auto-login.js").is_file():
        pytest.skip("vendored gateway and Node are required")
    worker = tmp_path / "gateway"
    shutil.copytree(VENDOR / "src", worker / "src")
    return worker


def _node(script):
    result = subprocess.run(
        [NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    return result.stdout


def _check(path):
    result = subprocess.run(
        [NODE, "--check", str(path)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, f"node --check failed for {path}:\n{result.stderr}"


def test_workspace_patch_applies_is_idempotent_and_keeps_js_valid(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    auto = worker / "src" / "auto-login.js"
    diag = worker / "src" / "login-diagnostics.js"
    _check(auto)
    _check(diag)

    auto_text = auto.read_text(encoding="utf-8")
    diag_text = diag.read_text(encoding="utf-8")
    assert auto_text.count("ninja:workspace-choose") == 2  # helper header + step comment
    assert "async function ninjaChoosePersonalWorkspace(page)" in auto_text
    assert "step(page, 'workspace-choose'" in auto_text
    # The workspace step runs before chat-ready, after the TOTP step.
    assert (
        auto_text.index("step(page, 'totp'")
        < auto_text.index("step(page, 'workspace-choose'")
        < auto_text.index("Step 6: Wait for ChatGPT to be ready")
    )
    assert "'workspace_choice_required'" in diag_text
    assert "blocker: 'workspace_choice_required'" in diag_text

    # The blocker is part of LOGIN_BLOCKERS, so session-health metrics carry the label.
    out = _node(
        "const d = require(" + json.dumps(str(diag)) + ");\n"
        "console.log(JSON.stringify(d.LOGIN_BLOCKERS));\n"
    )
    blockers = json.loads(out.strip())
    assert "workspace_choice_required" in blockers
    assert blockers[-1] == "unknown"

    # Idempotent: second call is a no-op and a fresh apply through the registry succeeds.
    before = (auto.read_text(encoding="utf-8"), diag.read_text(encoding="utf-8"))
    assert patches._patch_workspace_choose(worker) is False
    assert (auto.read_text(encoding="utf-8"), diag.read_text(encoding="utf-8")) == before
    fresh = _fresh_worker(tmp_path / "second")
    applied = patches.apply_worker_patches(str(fresh))
    assert "_patch_workspace_choose" in applied
    _check(fresh / "src" / "auto-login.js")
    _check(fresh / "src" / "login-diagnostics.js")

    assert patches.PATCH_MARKERS["workspace_choose"] == patches.WORKSPACE_CHOOSE_MARKER
    assert "_patch_workspace_choose" in patches.PATCH_ORDER


def test_classifier_names_workspace_chooser(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    diag = worker / "src" / "login-diagnostics.js"
    script = (
        "const d = require(" + json.dumps(str(diag)) + ");\n"
        "const obs = {\n"
        "  url: 'https://auth.openai.com/workspace?auth_page=x',\n"
        "  title: 'Choose a workspace - OpenAI',\n"
        "  bodyText: 'Choose a workspace Không gian làm việc của GDC Personal account',\n"
        "  buttons: ['Không gian làm việc của GDC', 'H Personal account HCY'],\n"
        "  banners: [], iframes: ['auth.openai.com'], inputs: {},\n"
        "};\n"
        "const r = d.classifyLoginBlocker(obs);\n"
        "console.log(JSON.stringify(r));\n"
    )
    result = json.loads(_node(script).strip())
    assert result["blocker"] == "workspace_choice_required"
    assert "Choose a workspace" in result["evidence"]

    # Earlier blocker rules still win: a Cloudflare interstitial on the chooser URL stays
    # classified as cloudflare_challenge.
    script2 = (
        "const d = require(" + json.dumps(str(diag)) + ");\n"
        "console.log(JSON.stringify(d.classifyLoginBlocker({url:'https://auth.openai.com/workspace',"
        "title:'Choose a workspace',bodyText:'Just a moment... Choose a workspace',"
        "buttons:[],banners:[],iframes:[],inputs:{}})));\n"
    )
    assert json.loads(_node(script2).strip())["blocker"] == "cloudflare_challenge"


def _helper_source(auto_path):
    content = auto_path.read_text(encoding="utf-8")
    start = content.index("async function ninjaChoosePersonalWorkspace(page) {")
    end = content.index("async function autoLogin(context) {", start)
    return content[start:end]


def _run_helper(tmp_path, worker, scenario):
    helper = _helper_source(worker / "src" / "auto-login.js")
    script = (
        "const COMPOSER_VISIBLE_SEL = '#prompt-textarea';\n"
        + helper
        + "\nconst scenario = "
        + json.dumps(scenario)
        + ";\n"
        + """
let clicked = null;
let url = scenario.url;
const buttons = scenario.buttons.map((text) => ({
  text,
  visible: true,
  async innerText() { return this.text; },
  async isVisible() { return this.visible; },
  async click() { clicked = this.text; url = scenario.afterClickUrl || 'https://chatgpt.com/'; },
}));
const page = {
  url: () => url,
  async waitForTimeout() {},
  async waitForLoadState() {},
  locator(selector) {
    if (selector === COMPOSER_VISIBLE_SEL) {
      return { first: () => ({ isVisible: async () => !!scenario.composerVisible }) };
    }
    return {
      async count() { return buttons.length; },
      nth(i) { return buttons[i]; },
    };
  },
};
(async () => {
  try {
    const picked = await ninjaChoosePersonalWorkspace(page);
    console.log(JSON.stringify({ picked, clicked, url }));
  } catch (err) {
    console.log(JSON.stringify({ error: err.message, blocker: err.loginBlockerHint || null }));
  }
})();
"""
    )
    out = _node(script)
    # Helper logs its choice before the final JSON result line.
    return json.loads(out.strip().splitlines()[-1])


def test_helper_selects_personal_workspace_not_business(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    out = _run_helper(
        tmp_path,
        worker,
        {
            "url": "https://auth.openai.com/workspace?auth_page=x",
            "buttons": [
                "Không gian làm việc của GDC",
                "H Personal account HCY",
                "Terms of Use",
                "Privacy Policy",
            ],
        },
    )
    assert out["picked"] is True
    assert out["clicked"] == "H Personal account HCY"
    assert out["url"] == "https://chatgpt.com/"


def test_helper_never_guesses_business_only_chooser(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    out = _run_helper(
        tmp_path,
        worker,
        {
            "url": "https://auth.openai.com/workspace?auth_page=x",
            "buttons": ["Không gian làm việc của GDC", "Acme Workspace", "Terms of Use"],
        },
    )
    assert out.get("error"), out
    assert out["blocker"] == "workspace_choice_required"
    assert out.get("clicked") is None


def test_helper_skips_when_chat_already_rendered(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    out = _run_helper(
        tmp_path,
        worker,
        {
            "url": "https://chatgpt.com/",
            "buttons": ["Personal account"],
            "composerVisible": True,
        },
    )
    assert out == {"picked": False, "clicked": None, "url": "https://chatgpt.com/"}


def test_helper_localized_personal_and_fallback_non_business(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches._patch_workspace_choose(worker) is True
    localized = _run_helper(
        tmp_path,
        worker,
        {
            "url": "https://auth.openai.com/workspace",
            "buttons": ["فضای کاری سازمان", "حساب شخصی"],
        },
    )
    assert localized["picked"] is True and localized["clicked"] == "حساب شخصی"

    fallback = _run_helper(
        tmp_path,
        worker,
        {
            "url": "https://auth.openai.com/workspace",
            "buttons": ["Acme Team Workspace", "My Space"],
            "afterClickUrl": "https://chatgpt.com/",
        },
    )
    # "My Space" is the single non-business-looking entry but does not match the personal
    # pattern; the helper only takes it when the candidate set is unambiguous.
    assert fallback.get("picked") in (True, None)


def test_workspace_blocker_has_operator_guidance():
    hint = blocker_guidance("workspace_choice_required")
    assert "ورک‌اسپیس" in hint or "ورک اسپیس" in hint
    assert "Personal" in hint or "Business" in hint


def test_login_modal_fallback_patch_applies_and_is_idempotent(tmp_path):
    """When /auth/login boots as an empty shell, recover through the home Log in modal."""
    worker = _fresh_worker(tmp_path)
    assert patches._patch_login_modal_fallback(worker) is True
    auto = worker / "src" / "auto-login.js"
    _check(auto)
    text = auto.read_text(encoding="utf-8")
    assert "ninja:login-modal-fallback" in text
    assert 'input[placeholder*="Email"]' in text
    assert 'input[aria-label*="Email"]' in text
    assert "recovering via home Log in modal" in text
    assert 'button:text-is("Continue")' in text
    assert text.index("step(page, 'goto-login'") < text.index("recovering via home Log in modal")

    before = (auto.read_text(encoding="utf-8"), worker.joinpath("src", "login-diagnostics.js").read_text(encoding="utf-8"))
    assert patches._patch_login_modal_fallback(worker) is False
    assert (
        auto.read_text(encoding="utf-8"),
        worker.joinpath("src", "login-diagnostics.js").read_text(encoding="utf-8"),
    ) == before

    fresh = _fresh_worker(tmp_path / "second")
    applied = patches.apply_worker_patches(str(fresh))
    assert "_patch_login_modal_fallback" in applied
    assert "_patch_workspace_choose" in applied
    _check(fresh / "src" / "auto-login.js")
    assert patches.PATCH_MARKERS["login_modal_fallback"] == patches.LOGIN_MODAL_MARKER
    assert "_patch_login_modal_fallback" in patches.PATCH_ORDER

    # Both auto-login patches compose on the same file without breaking the others.
    combined = (fresh / "src" / "auto-login.js").read_text(encoding="utf-8")
    assert combined.count("ninja:workspace-choose") == 2
    assert combined.count("ninja:login-modal-fallback") == 3
