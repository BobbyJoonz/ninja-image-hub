"""Static contract tests for the wave-3 frontend UX fixes and preview parity.

The frontend is native ES modules with no bundler, so these tests pin the exact
behaviour the audit asked for (queue reason text, blocked identity surface, inline form
errors, 422 detail normalisation, dialog cleanup on 401) and prove preview/dist is a
byte-identical copy of frontend/.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
MODULES = FRONTEND / "modules"


def _read(path):
    return path.read_text(encoding="utf-8")


def _module(name):
    return _read(MODULES / name)


def _block(source, pattern):
    match = re.search(pattern, source, re.S)
    assert match, f"pattern not found: {pattern}"
    return match.group(0)


# --------------------------------------------------------------- preview parity
def test_preview_dist_is_byte_identical_to_frontend():
    dist = ROOT / "preview" / "dist"
    static = dist / "static"
    assert static.is_dir(), "run python preview/build.py first"
    frontend_files = {
        path.relative_to(FRONTEND).as_posix(): path
        for path in FRONTEND.rglob("*")
        if path.is_file()
    }
    dist_files = {
        path.relative_to(static).as_posix(): path
        for path in static.rglob("*")
        if path.is_file()
    }
    assert set(dist_files) == set(frontend_files)
    mismatched = [
        name
        for name, source in frontend_files.items()
        if source.read_bytes() != dist_files[name].read_bytes()
    ]
    assert mismatched == [], f"preview/dist/static out of sync: {mismatched}"

    html = _read(FRONTEND / "index.html")
    expected_index = html.replace(
        "</head>", '<script src="/demo.js"></script></head>'
    )
    assert _read(dist / "index.html") == expected_index
    assert _read(dist / "demo.js") == _read(ROOT / "preview" / "demo.js")
    # The real FastAPI page must never load the demo script.
    assert '/demo.js' not in html


# ------------------------------------------------------------ jobs queue reason
def test_views_renders_server_queue_reason_for_queued_jobs():
    views = _module("views.js")
    assert "j.queue_reason_text || j.queue_reason" in views
    assert 'class="fine-print"' in views
    # The full server reason is the tooltip; the visible text falls back gracefully.
    assert 'title="${esc(j.queue_reason_text || j.queue_reason' in views
    assert "waiting for dispatch" in views
    queued_branch = _block(
        views, r"const queueReason =\s*j\.status === \"queued\".*?: \"\";"
    )
    assert "j.queue_reason_text" in queued_branch
    rendered = _block(views, r"data-label=\"STATUS\">.*?<div class=\"job-id\">")
    assert "${queueReason}" in rendered
    assert "${statusPill(j.status)}" in rendered


# ----------------------------------------------------- blocked identity surface
def test_views_and_accounts_surface_blocked_identity():
    views = _module("views.js")
    accounts = _module("accounts.js")
    assert 'IDENTITY_BLOCKED_STATES = ["mismatch", "workspace_changed"]' in views
    assert "blocked by identity" in views
    assert "identity blocked" in views
    # Card facts must not claim "dispatching" while identity blocks dispatch.
    card = _block(views, r"export function accountCards\(.*?\n\}")
    assert "blocked by identity" in card
    assert "identityBlocked(a)" in card
    assert "identityChip(a)" in card
    assert "dispatchEnabled(a)" in card
    assert 'a.dispatch_enabled ? "dispatching"' not in card
    chip = _block(views, r"function identityChip\(a\) \{.*?\n\}")
    assert "identity blocked" in chip

    # Details: blocked chip, blocked dispatch fact, state chip, expected e-mail hint,
    # cooldown state, and confirm disabled until an identity e-mail was detected.
    assert "identity blocked" in accounts
    assert "blocked by identity" in accounts
    assert "expected: ${esc(a.email_label)}" in accounts
    assert "cooldownDetail(a)" in accounts
    assert "cooldown active until" in accounts
    assert "expired " in accounts
    assert "const confirmAttrs = a.identity_email" in accounts
    assert 'data-detail-action="confirm-identity"${confirmAttrs}' in accounts
    assert (
        'disabled title="Verify the account first: no signed-in e-mail detected yet"'
        in accounts
    )
    assert 'if (!acc || !acc.identity_email)' in accounts


def test_dispatch_enabled_truthiness_integer_not_false():
    views = _module("views.js")
    accounts = _module("accounts.js")
    helper = _block(views, r"export function dispatchEnabled\(a\) \{.*?\n\}")
    assert "Number(a.dispatch_enabled)" in helper
    assert "dispatch_enabled === false" not in accounts
    assert "dispatch_enabled === false" not in views
    assert "dispatchEnabled(acc)" in accounts
    assert "dispatchEnabled(a)" in accounts
    # Add dialog's existing-accounts list gets both the fixed dispatch chip and the
    # identity chip.
    chips = _block(accounts, r"function statusChips\(acc\) \{.*?\n\}")
    assert "identity blocked" in chips
    assert "dispatch paused" in chips
    assert "dispatchEnabled(acc)" in chips
    assert "identityBlocked(acc)" in chips


def test_studio_default_account_prefers_online_then_starting():
    views = _module("views.js")
    assert 'a.runtime === "running"' not in views
    picker = _block(views, r"function pickDefaultAccount\(active\) \{.*?\n\}")
    assert 'a.runtime === "online"' in picker
    assert 'a.runtime === "starting"' in picker
    assert "identityBlocked(a)" in picker
    assert "dispatchEnabled(a)" in picker
    # Selecting a blocked/paused account must show a visible hint, not be silent.
    assert "genAccountHint" in views
    hint = _block(views, r"function renderGenAccountHint\(a\) \{.*?\n\}")
    assert "identityBlocked(a)" in hint
    assert "dispatchEnabled(a)" in hint
    assert "blocked by an identity mismatch" in hint
    html = _read(FRONTEND / "index.html")
    assert 'id="genAccountHint"' in html


# ---------------------------------------------------- form error + client checks
def test_add_form_has_inline_error_hints_and_project_validation():
    html = _read(FRONTEND / "index.html")
    dialog = html[html.index('id="addDialog"') : html.index("</dialog>", html.index('id="addDialog"'))]
    assert 'id="accountFormError"' in dialog
    assert 'role="alert"' in dialog
    assert re.search(r'id="accountFormError"[^>]*hidden', dialog)
    assert 'id="accEmailHint"' in dialog
    assert 'id="accProjectHint"' in dialog
    hint_text = " ".join(
        dialog[dialog.index('id="accEmailHint"') : dialog.index('id="accProject"')].split()
    )
    assert "Expected account e-mail" in hint_text
    assert "auto-login e-mail wins" in hint_text.lower()
    project_hint = dialog[
        dialog.index('id="accProjectHint"') : dialog.index("detected-plan-row")
    ]
    assert "https://chatgpt.com/g/g-p-.../project" in project_hint

    bootstrap = _module("bootstrap.js")
    assert "accountFormError" in bootstrap
    assert "saveAccountBtn" in bootstrap
    assert "saveButton.disabled = true" in bootstrap
    assert "finally {" in bootstrap
    assert "saveButton.disabled = false" in bootstrap
    # The dialog stays open on error and the message is put in the inline element.
    handler = _block(bootstrap, r'\$\("addForm"\)\.addEventListener\("submit".*?\n    \}\);')
    assert "setAccountFormError(" in handler
    assert "return;" in handler
    assert "fieldErrors" in handler

    focus = _block(bootstrap, r"function accountErrorField\(message, fieldErrors = \[\]\) \{.*?\n\}")
    assert 'return "accProject"' in focus
    assert 'return "accEmail"' in focus
    assert 'return "accName"' in focus
    assert 'text.includes("duplicate")' in focus

    # Client-side project URL rule matches the server's PROJECT_PATH_PATTERN.
    match = re.search(r"const PROJECT_URL_PATTERN\s*=\s*\n?\s*/(.+?)/;", bootstrap)
    assert match, "PROJECT_URL_PATTERN not found"
    pattern = match.group(1).replace("\\/", "/")
    assert re.fullmatch(pattern, "https://chatgpt.com/g/g-p-abc123/project")
    assert re.fullmatch(pattern, "https://chatgpt.com/g/g-p-abc123/project/")
    for bad in (
        "https://chatgpt.com/g/g-p-abc123/project?x=1",
        "https://chatgpt.com/g/g-p-abc123/project#frag",
        "http://chatgpt.com/g/g-p-abc123/project",
        "https://chatgpt.com/g/g-p-/project",
        "https://chatgpt.com/g/g-p-abc123/other",
        "https://evil.example/g/g-p-abc123/project",
        "https://user@chatgpt.com/g/g-p-abc123/project",
    ):
        assert not re.fullmatch(pattern, bad), bad
    assert 'url.includes("?")' in bootstrap
    assert 'url.includes("#")' in bootstrap
    assert 'url.includes("\\\\")' in bootstrap or 'url.includes("\\")' in bootstrap
    assert "!PROJECT_URL_PATTERN.test(url)" in bootstrap


# ---------------------------------------------------------- api.js error handling
def test_api_normalizes_fastapi_array_detail_and_attaches_field_errors():
    api = _module("api.js")
    assert "Array.isArray(detail)" in api
    assert "normalizeErrorDetail" in api
    assert "fieldErrors" in api
    assert "/api/auth/login" in api
    assert "field ? `${field}: ${message}`" in api
    assert "error.fieldErrors = fieldErrorsFromDetail(detail)" in api
    assert "error.status = response.status" in api
    assert 'FIELD_LOC_PREFIXES = new Set(["body", "query", "path", "header", "cookie"])' in api


def test_api_error_normalizer_handles_strings_objects_and_arrays():
    api = _module("api.js")
    # Pull the pure helper out of the module source and evaluate it in Node via a tiny
    # wrapper so the behaviour is verified, not just the syntax.
    import shutil
    import subprocess

    node = shutil.which("node")
    assert node, "node executable is required for frontend tests"
    script = f"""
import {{ pathToFileURL }} from "node:url";
const source = {api!r};
const start = source.indexOf("const FIELD_LOC_PREFIXES");
const end = source.indexOf("async function handleResponse");
const helpers = source.slice(start, end).replace(/^export /gm, "");
const mod = await import("data:text/javascript," + encodeURIComponent(
  helpers + "\\nexport {{ normalizeErrorDetail, fieldErrorsFromDetail }};"
));
const arrayDetail = [
  {{ loc: ["body", "email"], msg: "String should have at least 3 characters" }},
  {{ loc: ["body", "name"], msg: "Field required" }},
];
const text = mod.normalizeErrorDetail(arrayDetail);
if (text !== "email: String should have at least 3 characters; name: Field required") {{
  throw new Error("bad joined message: " + text);
}}
if (mod.normalizeErrorDetail("plain") !== "plain") throw new Error("string detail");
if (mod.normalizeErrorDetail({{ message: "obj msg" }}) !== "obj msg") throw new Error("object detail");
if (mod.normalizeErrorDetail(undefined) !== "Request failed") throw new Error("fallback detail");
const fields = mod.fieldErrorsFromDetail(arrayDetail);
if (fields.length !== 2 || fields[0].field !== "email" || !fields[0].message.includes("3 characters")) {{
  throw new Error("bad field errors: " + JSON.stringify(fields));
}}
if (mod.fieldErrorsFromDetail("plain").length !== 0) throw new Error("non-array field errors");
console.log("ok");
"""
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert result.stdout.strip() == "ok"


# ------------------------------------------- 401 cleanup + resilient refresh
def test_show_auth_closes_dialogs_and_clears_state():
    controller = _module("controller.js")
    show_auth = _block(controller, r"export function showAuth\(\) \{.*?\n\}")
    assert 'document.querySelectorAll("dialog[open]").forEach((d) => d.close())' in controller
    assert "closeOpenDialogs()" in show_auth
    assert "S.csrf = \"\";" in show_auth
    assert "S.accounts = [];" in show_auth
    assert "S.jobs = [];" in show_auth
    assert "S.poll" in show_auth


def test_refresh_data_uses_all_settled_and_surfaces_partial_failure():
    controller = _module("controller.js")
    refresh = _block(controller, r"export function refreshData\(showToast = false\) \{.*?\n\}")
    assert "Promise.allSettled" in refresh
    assert "failures" in refresh
    assert "Some data could not be refreshed" in controller
    assert "showToast || summary !== lastRefreshFailure" in refresh
    assert "Object.assign(S, fresh)" in refresh
    # A 401 from any endpoint must abort painting and go through showAuth.
    assert "showAuth();" in refresh
    assert "failure.status === 401" in refresh
    assert "throw" not in refresh


def test_mobile_more_sheet_cta_and_rtl_contract():
    """Phase 5: phone nav sheet, floating Studio CTA and a real Persian RTL layout."""
    html = _read(FRONTEND / "index.html")
    css = _read(FRONTEND / "styles" / "darkroom.css")
    locale = _module("locale.js")
    prefs = _module("preferences.js")
    mobile = _module("mobile_nav.js")
    app = _read(FRONTEND / "app.js")

    for element_id in ("navMore", "moreSheet", "moreClose", "mobileStudioCta"):
        assert f'id="{element_id}"' in html
    assert 'aria-controls="moreSheet"' in html and 'aria-haspopup="dialog"' in html
    assert html.count('class="more-item"') >= 6
    assert 'data-more-action="palette"' in html
    assert 'data-ux-action="open-help"' in html and 'data-ux-action="open-tour"' in html
    assert 'class="mobile-cta"' in html and 'data-go="studio"' in html

    # Real Persian direction: locale + preferences set dir, CSS mirrors shell, tables, drawer.
    assert "export function layoutDir" in locale
    assert 'document.documentElement.dir = layoutDir(next)' in locale
    assert 'root.dir = normalized.locale === "fa" ? "rtl" : "ltr"' in prefs
    for needle in (
        'html[dir="rtl"] .sidebar',
        'html[dir="rtl"] .nav-link.active',
        'html[dir="rtl"] dialog.job-drawer',
        'html[dir="rtl"] .jobs-table th',
        'html[dir="rtl"] .alert',
        'unicode-bidi: plaintext',
        '--font-mono: "IBM Plex Mono", "Vazirmatn"',
    ):
        assert needle in css, f"darkroom.css missing {needle}"

    # Phone shell: Analytics/Operations/Settings leave the bottom bar for More; CTA floats.
    for needle in (
        '.sidebar .nav-link[data-view="analytics"]',
        '.sidebar .nav-link[data-view="operations"]',
        '.sidebar .navigation:last-of-type',
        '.sidebar .nav-more',
        'dialog.more-sheet',
        '.more-item',
        '.mobile-cta:not([hidden])',
    ):
        assert needle in css, f"darkroom.css missing mobile rule {needle}"
    assert 'SHEET_VIEWS = ["analytics", "operations", "settings"]' in mobile
    assert 'cta.hidden = view === "studio"' in mobile
    assert 'document.addEventListener("ninja:view"' in mobile
    assert "initMobileNav()" in app and "mobile_nav.js" in app
