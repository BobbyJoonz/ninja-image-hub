"""Multi-workspace login: paid workspaces become separate usable account rows.

Live evidence (2026-12-18): one ChatGPT login had two workspaces on
auth.openai.com/workspace — "Không gian làm việc của GDC" (Business, paid) and
"H Personal account HCY" (Plus, paid). Switching the ``_account`` cookie to each
workspace's chooser value shows that workspace's plan in Settings -> Account, while the
personal entitlement endpoint still reports guest/Free. Rule: only PAID workspaces are
added/used; a Free personal workspace is never used (its row is auto-removed) while a
paid Business workspace gets its own row/session. This module locks the scan parsing,
sibling creation, paid-only filtering, uniqueness and the auto-login JS behavior.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from helpers import auth, build_hub
from hub import accounts, plans, worker_setup, workspaces

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "gpt-web-gateway"
NODE = shutil.which("node")
PERSONAL_ID = "7dc061e0-1121-44c6-80c5-ff75c1d3dd48"
BUSINESS_ID = "ae73f19f-cea6-4860-89b8-5cd3a7469143"
EMAIL = "person@example.test"
PASSWORD = "Example-pass-123456"
TOTP = "JBSWY3DPEHPK3PXP"


def _settings_text(plan_word):
    return (
        "Skip to content Back to app Profile HCY Account\n"
        "Plan\nThe plan for your current workspace\n" + plan_word + "\n"
        "email\n" + EMAIL + "\n"
    )


def _scan(plan_word="Plus", business_word="Business", personal_kind="personal", entries=None):
    plans_list = [
        {
            "id": PERSONAL_ID,
            "name": "H Personal account HCY",
            "kind": personal_kind,
            "workspaceId": PERSONAL_ID,
            "url": "https://chatgpt.com/settings/account",
            "title": "Settings",
            "text": _settings_text(plan_word),
        },
        {
            "id": BUSINESS_ID,
            "name": "Không gian làm việc của GDC",
            "kind": "business",
            "workspaceId": BUSINESS_ID,
            "url": "https://chatgpt.com/settings/account",
            "title": "Settings",
            "text": _settings_text(business_word),
        },
    ]
    return {
        "captured_at": "2026-12-18T09:00:00.000Z",
        "entries": entries
        or [
            {"id": PERSONAL_ID, "name": "H Personal account HCY", "kind": "personal"},
            {"id": BUSINESS_ID, "name": "Không gian làm việc của GDC", "kind": "business"},
        ],
        "selected": PERSONAL_ID,
        "plans": plans_list,
    }


def _hub(monkeypatch, tmp_path):
    module, ctx = build_hub(
        monkeypatch, tmp_path, runtime_installed=False, plan_gate=True
    )
    from starlette.testclient import TestClient

    return TestClient(module.app), ctx


def _add(client, h, name="Thomas Plus", email_label=EMAIL, **extra):
    res = client.post(
        "/api/accounts",
        json={"name": name, "email_label": email_label, "autostart": False, **extra},
        headers=h,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _auto_login(client, h, aid, email=EMAIL):
    res = client.put(
        f"/api/accounts/{aid}/auto-login",
        json={"email": email, "password": PASSWORD, "totp_secret": TOTP},
        headers=h,
    )
    assert res.status_code == 200, res.text


def _write_scan(ctx, aid, payload):
    path = workspaces.scan_path(ctx, aid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _write_snapshot(ctx, aid, target, cookie_value, marker=None):
    """Write a Playwright storage state for one workspace (as the JS scan does)."""
    path = workspaces.workspace_session_path(ctx, aid, target)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "cookies": [
            {"name": "_account", "value": cookie_value, "domain": "chatgpt.com", "path": "/"},
            {"name": "__Secure-next-auth.session-token", "value": "fake-session", "domain": "chatgpt.com", "path": "/"},
        ],
        "origins": [{"origin": "https://chatgpt.com", "localStorage": [{"name": marker or "test", "value": "1"}]}],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _accounts(client, h):
    return client.get("/api/accounts", headers=h).json()


def test_classify_and_paid_only_verdicts():
    scan = _scan(plan_word="Plus", business_word="Business")
    rows = []
    for entry in scan["entries"]:
        plan = next(p for p in scan["plans"] if p["id"] == entry["id"])
        info = workspaces.classify_entry(plan)
        rows.append(info)
    personal, business = rows
    assert personal["kind"] == "personal" and personal["target"] == "personal"
    assert personal["plan"] == "plus" and personal["paid"] is True
    assert business["kind"] == "business" and business["target"] == BUSINESS_ID
    assert business["plan"] == "business" and business["paid"] is True
    # Free personal workspace: parsed from its own Settings page, not paid.
    free = workspaces.classify_entry(
        {
            "id": PERSONAL_ID,
            "name": "H Personal account HCY",
            "kind": "personal",
            "workspaceId": PERSONAL_ID,
            "text": _settings_text("Free"),
        }
    )
    assert free["plan"] == "free" and free["paid"] is False
    unknown = workspaces.classify_entry({"id": BUSINESS_ID, "name": "X", "kind": "business", "text": ""})
    assert unknown["plan"] == "unknown" and unknown["paid"] is False

    # Business workspace plan snapshot merges over the guest/Free personal entitlement.
    base = plans.parse_entitlement(
        {
            "me": {"status": 200, "body": {"email": EMAIL}},
            "check": {
                "status": 200,
                "body": {
                    "accounts": {
                        "default": {
                            "account": {"plan_type": "guest", "plan_display_name": "Free", "structure": "personal"},
                            "entitlement": {"subscription_plan": "chatgptguestplan", "has_active_subscription": False},
                        }
                    }
                },
            },
            "session": {"status": 200, "expires": "2027-03-18T00:00:00Z", "user": {"id": "u1", "email": EMAIL}},
        }
    )
    detected = plans.parse_settings(
        {"page": {"workspaceId": BUSINESS_ID, "text": _settings_text("Business")}}
    )
    merged = plans.merge(base, detected)
    assert merged["plan"] == "business" and merged["is_free"] is False
    assert merged["workspace_id"] == BUSINESS_ID and merged["settings_confirmed"] is True
    assert plans.plan_status(merged) == "paid"


def test_sync_creates_paid_business_sibling_and_skips_free(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _auto_login(client, h, src)
    _write_scan(ctx, src, _scan(plan_word="Free", business_word="Business"))
    biz_snapshot = _write_snapshot(ctx, src, BUSINESS_ID, BUSINESS_ID)
    # A stray personal (Free) snapshot and an old stale snapshot must never be used.
    _write_snapshot(ctx, src, "personal", "personal")
    stale = _write_snapshot(ctx, src, "old-workspace", "old-workspace")

    created = workspaces.sync_workspace_accounts(ctx, src)
    assert len(created) == 1
    rows = {a["id"]: a for a in _accounts(client, h)}
    assert set(rows) == {src, created[0]}
    # Free personal workspace: source row is not duplicated; metadata still recorded.
    assert rows[src]["workspace_id"] == "personal"
    assert rows[src]["workspace_kind"] == "personal"
    sib = rows[created[0]]
    assert sib["workspace_id"] == BUSINESS_ID
    assert sib["workspace_kind"] == "business"
    assert "GDC" in sib["workspace_name"]
    assert sib["email_label"] == EMAIL
    assert sib["auto_login_configured"] is True
    cloned = accounts.read_auto_login(ctx, created[0])
    assert cloned["email"] == EMAIL
    assert cloned["password"] == PASSWORD
    assert cloned["totp_secret"] == TOTP
    # One login saved the paid Business session; the sibling starts from it without a
    # second full login. Free/stale snapshots are gone (only paid workspaces keep sessions).
    session_file = ctx.DATA / "accounts" / created[0] / "gateway" / "auth" / "session.json"
    assert session_file.is_file()
    session = json.loads(session_file.read_text(encoding="utf-8"))
    assert [c["value"] for c in session["cookies"] if c["name"] == "_account"] == [BUSINESS_ID]
    assert biz_snapshot.is_file()
    assert not workspaces.workspace_session_path(ctx, src, "personal").exists()
    assert not stale.exists()
    # Second sync (e.g. sibling login or plan save) is idempotent.
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    assert len(_accounts(client, h)) == 2
    audit = [
        r for r in ctx.engine.connect().execute(
            ctx.control_audit.select().where(ctx.control_audit.c.action == "account.workspace_added")
        ).mappings()
    ]
    assert len(audit) == 1
    assert audit[0]["detail"] and BUSINESS_ID not in audit[0]["detail"]  # no secrets/urls


def test_sync_adds_paid_business_when_personal_is_free_removed(monkeypatch, tmp_path):
    """Free personal row: sync adds the paid Business sibling; removal keeps the sibling."""
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _auto_login(client, h, src)
    _write_scan(ctx, src, _scan(plan_word="Free", business_word="Business"))
    created = workspaces.sync_workspace_accounts(ctx, src)
    assert len(created) == 1

    # Source plan snapshot = confirmed Free -> plan policy removal; sibling survives.
    free_plan = plans.merge(
        plans.parse_entitlement(
            {
                "me": {"status": 200, "body": {"email": EMAIL}},
                "check": {
                    "status": 200,
                    "body": {
                        "accounts": {
                            "default": {
                                "account": {"plan_type": "guest", "plan_display_name": "Free", "structure": "personal"},
                                "entitlement": {"subscription_plan": "chatgptguestplan", "has_active_subscription": False},
                            }
                        }
                    },
                },
                "session": {"status": 200, "expires": "2027-01-01T00:00:00Z", "user": {"id": "u1", "email": EMAIL}},
            }
        ),
        plans.parse_settings({"page": {"workspaceId": PERSONAL_ID, "text": _settings_text("Free")}}),
    )
    accounts.save_detected_plan(ctx, src, free_plan)
    from hub import plan_policy

    ctx.plan_policy_at = 0.0
    removed = plan_policy.enforce_plan_policy(ctx)
    assert removed == 0
    rows = _accounts(client, h)
    assert {r["id"] for r in rows} == {src, *created}
    assert next(r for r in rows if r["id"] in created)["workspace_id"] == BUSINESS_ID


def test_sync_leaves_no_orphan_row_when_credential_store_fails(monkeypatch, tmp_path):
    """A failure while storing cloned credentials must not create an unusable account row.

    A row inserted before its credentials would look usable but could never auto-login, and a
    later scan would skip it as "existing". The sibling must also not abort later workspaces.
    """
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _auto_login(client, h, src)
    _write_scan(ctx, src, _scan(plan_word="Plus", business_word="Business"))
    real_store = accounts.store_auto_login
    calls = {"n": 0}

    def flaky_store(ctx_, aid, creds):
        calls["n"] += 1
        raise OSError("disk full while sealing credentials")

    monkeypatch.setattr(accounts, "store_auto_login", flaky_store)
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    assert calls["n"] == 1
    # Only the source row exists; no orphan account/folder was left behind.
    assert [r["id"] for r in _accounts(client, h)] == [src]
    account_dirs = {p.name for p in (ctx.DATA / "accounts").iterdir() if p.is_dir()}
    assert account_dirs == {src}
    # A retry after the storage recovers still creates the sibling (nothing was blacklisted).
    monkeypatch.setattr(accounts, "store_auto_login", real_store)
    created = workspaces.sync_workspace_accounts(ctx, src)
    assert len(created) == 1
    assert len(_accounts(client, h)) == 2
    assert accounts.read_auto_login(ctx, created[0])["password"] == PASSWORD


def test_sync_skips_all_free_and_unknown_and_needs_credentials(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _write_scan(ctx, src, _scan(plan_word="Free", business_word="Free"))
    # No auto-login stored -> cannot create a usable sibling.
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    _auto_login(client, h, src)
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    assert len(_accounts(client, h)) == 1
    _write_scan(ctx, src, _scan(plan_word="Plus", business_word="Unknown plan text"))
    # Business Settings unparsable -> unknown is never added; personal is the source.
    assert workspaces.sync_workspace_accounts(ctx, src) == []


def test_both_paid_workspaces_added_and_same_email_allowed_per_workspace(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _auto_login(client, h, src)
    _write_scan(ctx, src, _scan(plan_word="Plus", business_word="Business"))
    created = workspaces.sync_workspace_accounts(ctx, src)
    assert len(created) == 1
    # No snapshot was written for this login: the sibling still exists with cloned
    # auto-login credentials and simply falls back to the targeted auto-login later.
    assert not (ctx.DATA / "accounts" / created[0] / "gateway" / "auth" / "session.json").exists()
    assert accounts.read_auto_login(ctx, created[0])["password"] == PASSWORD
    # Same e-mail in a different workspace is allowed; same e-mail in the same workspace 409.
    dup_personal = client.post(
        "/api/accounts",
        json={"name": "Other personal", "email_label": EMAIL, "workspace_id": ""},
        headers=h,
    )
    assert dup_personal.status_code == 409
    dup_business = client.post(
        "/api/accounts",
        json={
            "name": "Other business",
            "email_label": EMAIL,
            "workspace_id": "another-workspace-id",
        },
        headers=h,
    )
    assert dup_business.status_code == 201
    # The sibling row cannot claim the same e-mail in the same workspace as another row.
    bad_login = client.put(
        f"/api/accounts/{created[0]}/auto-login",
        json={"email": EMAIL, "password": PASSWORD},
        headers=h,
    )
    assert bad_login.status_code == 200  # same row / its own workspace scope

    client2, ctx2 = _hub(monkeypatch, tmp_path / "second")
    h2 = auth(client2)
    a = _add(client2, h2, name="A", email_label=EMAIL)
    _auto_login(client2, h2, a)
    b = _add(client2, h2, name="B", email_label="", workspace_id="other-ws")
    # Same email in B's different workspace scope is allowed.
    assert client2.put(
        f"/api/accounts/{b}/auto-login",
        json={"email": EMAIL, "password": PASSWORD},
        headers=h2,
    ).status_code == 200
    # A third row with the same personal scope would conflict.
    c = _add(client2, h2, name="C", email_label="", workspace_id="personal")
    assert client2.put(
        f"/api/accounts/{c}/auto-login",
        json={"email": EMAIL, "password": PASSWORD},
        headers=h2,
    ).status_code == 409



def test_sync_snapshot_for_existing_sibling_and_rejects_wrong_cookie(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    _auto_login(client, h, src)
    _write_scan(ctx, src, _scan(plan_word="Plus", business_word="Business"))

    # Pre-existing business row without a saved session (e.g. its session was removed).
    res = client.post(
        "/api/accounts",
        json={"name": "Existing business", "email_label": EMAIL, "workspace_id": BUSINESS_ID},
        headers=h,
    )
    assert res.status_code == 201, res.text
    sib = res.json()["id"]
    assert client.put(
        f"/api/accounts/{sib}/auto-login",
        json={"email": EMAIL, "password": PASSWORD, "totp_secret": TOTP},
        headers=h,
    ).status_code == 200
    session_file = ctx.DATA / "accounts" / sib / "gateway" / "auth" / "session.json"

    # A snapshot whose _account cookie is the wrong workspace is rejected.
    _write_snapshot(ctx, src, BUSINESS_ID, "personal")
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    assert not session_file.exists()
    assert len(_accounts(client, h)) == 2

    # Correct snapshot is installed only into the stopped existing sibling (no new row).
    _write_snapshot(ctx, src, BUSINESS_ID, BUSINESS_ID, marker="snapshot-refresh")
    processes = getattr(ctx, "processes", None)
    if isinstance(processes, dict):
        class _Running:
            def poll(self):
                return None
        processes[sib] = _Running()
        assert workspaces.sync_workspace_accounts(ctx, src) == []
        assert not session_file.exists()  # never overwrite a running worker's session
        processes.pop(sib, None)
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    assert len(_accounts(client, h)) == 2
    saved = json.loads(session_file.read_text(encoding="utf-8"))
    assert [c["value"] for c in saved["cookies"] if c["name"] == "_account"] == [BUSINESS_ID]
    assert saved["origins"][0]["localStorage"][0]["name"] == "snapshot-refresh"
    # A paid snapshot is never used for a workspace classified Free/unknown.
    free_info = {"paid": False, "target": BUSINESS_ID}
    assert workspaces._read_paid_snapshot(ctx, src, free_info) is None
    # The personal snapshot may carry its chooser UUID (new scan) or the "personal" alias.
    personal_info = {"paid": True, "target": "personal", "id": PERSONAL_ID}
    _write_snapshot(ctx, src, "personal", PERSONAL_ID)
    assert workspaces._read_paid_snapshot(ctx, src, personal_info) is not None
    _write_snapshot(ctx, src, "personal", "personal")
    assert workspaces._read_paid_snapshot(ctx, src, personal_info) is not None
    _write_snapshot(ctx, src, "personal", "someone-else")
    assert workspaces._read_paid_snapshot(ctx, src, personal_info) is None

def test_worker_env_carries_workspace_target(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    aid = _add(client, h, workspace_id=BUSINESS_ID)
    acc = ctx.query_account(aid)
    env = worker_setup.worker_env(ctx, acc)
    assert env["CHATGPT_WORKSPACE"] == BUSINESS_ID
    personal = _add(client, h, name="Personal target", email_label="p@example.test", workspace_id="personal")
    assert worker_setup.worker_env(ctx, ctx.query_account(personal))["CHATGPT_WORKSPACE"] == "personal"


def test_scan_file_is_optional_and_corrupt_is_ignored(monkeypatch, tmp_path):
    client, ctx = _hub(monkeypatch, tmp_path)
    h = auth(client)
    src = _add(client, h)
    assert workspaces.summarize_scan(ctx, src) == []
    assert workspaces.sync_workspace_accounts(ctx, src) == []
    path = workspaces.scan_path(ctx, src)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    assert workspaces.read_scan(ctx, src) is None
    assert workspaces.sync_workspace_accounts(ctx, src) == []


def test_chooser_selects_target_workspace_and_records_scan(tmp_path):
    if not NODE:
        pytest.skip("node is required")
    worker = tmp_path / "gw"
    src = worker / "src"
    if not (VENDOR / "src" / "auto-login.js").is_file():
        pytest.skip("vendor gateway and node are required")
    shutil.copytree(VENDOR / "src", src, dirs_exist_ok=True)
    from hub import gateway_patches as patches

    assert patches._patch_workspace_choose(worker) is True
    patched = (src / "auto-login.js").read_text(encoding="utf-8")
    assert patches.WORKSPACE_SCAN_MARKER in patched
    assert patched.index("step(page, 'workspace-choose'") < patched.index("step(page, 'workspace-scan'") < patched.index("// Step 7: Save session")
    start = patched.index("// ninja:workspace-choose")
    end = patched.index("async function autoLogin(")
    helpers = patched[start:end]
    harness = r"""
const buttons = [
  { name: 'Không gian làm việc của GDC', value: 'ae73f19f-cea6-4860-89b8-5cd3a7469143', title: 'Không gian làm việc của GDC' },
  { name: 'H Personal account HCY', value: '7dc061e0-1121-44c6-80c5-ff75c1d3dd48', title: 'HCY' },
];
let clicked = null;
const page = {
  context: () => ({ cookies: async () => [] }),
  url: () => 'https://auth.openai.com/workspace?x=1',
  waitForTimeout: async () => {},
  waitForLoadState: async () => {},
  locator(sel) {
    return {
      first: () => ({ isVisible: async () => false }),
      count: async () => (sel === '#prompt-textarea' ? 0 : buttons.length),
      nth(i) {
        const b = buttons[i];
        return {
          isVisible: async () => true,
          innerText: async () => b.name,
          getAttribute: async (n) => (n === 'value' ? b.value : ''),
          evaluate: async (fn) => (fn({ querySelector: () => ({ getAttribute: () => b.title }) }) || ''),
          click: async () => { clicked = b.name; },
        };
      },
    };
  },
};
(async () => {
  const ok = await ninjaChoosePersonalWorkspace(page);
  console.log(JSON.stringify({ ok, clicked }));
})();
"""
    run = src / "auto-login.js"
    run.write_text(
        "const fs = require('fs');\nconst path = require('path');\nconst COMPOSER_VISIBLE_SEL = '#prompt-textarea';\n"
        + helpers
        + "\n"
        + harness,
        encoding="utf-8",
    )
    env = dict(__import__("os").environ)
    env["CHATGPT_WORKSPACE"] = "ae73f19f-cea6-4860-89b8-5cd3a7469143"
    result = subprocess.run(
        [NODE, str(run)], cwd=src, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout.strip().splitlines()[-1])
    assert out == {"ok": True, "clicked": "Không gian làm việc của GDC"}
    scan_file = worker / "auth" / "workspaces.json"
    data = json.loads(scan_file.read_text(encoding="utf-8"))
    assert {e["id"] for e in data["entries"]} == {
        "ae73f19f-cea6-4860-89b8-5cd3a7469143",
        "7dc061e0-1121-44c6-80c5-ff75c1d3dd48",
    }
    kinds = {e["id"]: e["kind"] for e in data["entries"]}
    assert kinds["ae73f19f-cea6-4860-89b8-5cd3a7469143"] == "business"
    assert kinds["7dc061e0-1121-44c6-80c5-ff75c1d3dd48"] == "personal"
    assert data["selected"] == "ae73f19f-cea6-4860-89b8-5cd3a7469143"


def test_scan_helper_saves_only_paid_sessions_and_restores_cookie(tmp_path):
    if not NODE:
        pytest.skip("node is required")
    worker = tmp_path / "gw"
    src = worker / "src"
    if not (VENDOR / "src" / "auto-login.js").is_file():
        pytest.skip("vendor gateway and node are required")
    shutil.copytree(VENDOR / "src", src, dirs_exist_ok=True)
    from hub import gateway_patches as patches

    assert patches._patch_workspace_choose(worker) is True
    patched = (src / "auto-login.js").read_text(encoding="utf-8")
    assert patches.WORKSPACE_SESSION_MARKER in patched
    assert patches.WORKSPACE_SESSION_V2_MARKER in patched
    assert patched.count("async function ninjaScanWorkspacePlans(") == 1
    assert patched.count("async function ninjaChoosePersonalWorkspace(") == 1
    start = patched.index("// ninja:workspace-choose")
    end = patched.index("async function autoLogin(")
    helpers = patched[start:end]
    harness = r"""
let current = 'personal';
const added = [];
const snaps = [];
let pages = 0;
const FREE_ID = '11111111-2222-3333-4444-555555555555';
const context = {
  async cookies() { return [{ name: '_account', value: current, domain: 'chatgpt.com', path: '/', httpOnly: false, secure: true, sameSite: 'Lax' }]; },
  async addCookies(list) { for (const c of list) { current = c.value; added.push(c.value); } },
  async clearCookies() { current = null; },
  async storageState({ path: target }) {
    snaps.push([current, path.basename(target)]);
    fs.writeFileSync(target, JSON.stringify({ cookies: [
      { name: '_account', value: current },
      { name: '__Secure-next-auth.session-token', value: 'fake' },
    ], origins: [] }));
  },
  async newPage() {
    pages += 1;
    return {
      async goto(url) {},
      async waitForTimeout() {},
      async evaluate() {
        const id = current;
        const word = id === 'ae73f19f-cea6-4860-89b8-5cd3a7469143' ? 'Business' : id === FREE_ID ? 'Free' : 'Plus';
        return { workspaceId: id, url: 'https://chatgpt.com/settings/account', title: 'Settings', text: 'Plan The plan for your current workspace ' + word };
      },
      isClosed() { return false; },
      async close() {},
    };
  },
};
const page = { context: () => context };
const authDir = path.join(__dirname, '..', 'auth');
fs.mkdirSync(path.join(authDir, 'workspaces'), { recursive: true });
fs.writeFileSync(path.join(authDir, 'workspaces.json'), JSON.stringify({ entries: [
  { id: '7dc061e0-1121-44c6-80c5-ff75c1d3dd48', name: 'H Personal account HCY', kind: 'personal' },
  { id: 'ae73f19f-cea6-4860-89b8-5cd3a7469143', name: 'Không gian làm việc của GDC', kind: 'business' },
  { id: FREE_ID, name: 'Free workspace', kind: 'business' },
] }));
fs.writeFileSync(path.join(authDir, 'workspaces', 'stale.json'), '{}');
fs.writeFileSync(path.join(authDir, 'workspaces', 'personal.json'), '{}');
(async () => {
  const ok = await ninjaScanWorkspacePlans(page);
  const data = JSON.parse(fs.readFileSync(path.join(authDir, 'workspaces.json'), 'utf8'));
  const snapDir = path.join(authDir, 'workspaces');
  const files = {};
  for (const name of fs.readdirSync(snapDir).sort()) {
    files[name] = JSON.parse(fs.readFileSync(path.join(snapDir, name), 'utf8'));
  }
  console.log(JSON.stringify({
    ok, current, added, pages, snaps,
    plans: data.plans.map((p) => ({ id: p.id, kind: p.kind, paid: p.paid, saved: p.session_saved, text: p.text })),
    files,
  }));
})();
"""
    script_path = src / "auto-login.js"
    script_path.write_text(
        "const fs = require('fs');\nconst path = require('path');\n"
        + helpers
        + "\n"
        + harness,
        encoding="utf-8",
    )
    result = subprocess.run(
        [NODE, str(script_path)], cwd=src, capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout.strip().splitlines()[-1])
    assert out["ok"] is True
    assert out["current"] == "personal"  # restored selected workspace cookie
    assert out["pages"] == 1  # one temp page reused (scan optimization)
    assert "ae73f19f-cea6-4860-89b8-5cd3a7469143" in out["added"]
    assert "11111111-2222-3333-4444-555555555555" in out["added"]
    plans = {p["id"]: p for p in out["plans"]}
    assert len(plans) == 3
    assert "Business" in plans["ae73f19f-cea6-4860-89b8-5cd3a7469143"]["text"]
    assert "Plus" in plans["7dc061e0-1121-44c6-80c5-ff75c1d3dd48"]["text"]
    assert "Free" in plans["11111111-2222-3333-4444-555555555555"]["text"]
    assert plans["11111111-2222-3333-4444-555555555555"]["paid"] is False
    # Only paid workspaces get a session snapshot; free/stale files are removed.
    assert sorted(out["files"]) == [
        "ae73f19f-cea6-4860-89b8-5cd3a7469143.json",
        "personal.json",
    ]
    assert [c["value"] for c in out["files"]["personal.json"]["cookies"] if c["name"] == "_account"] == [
        "7dc061e0-1121-44c6-80c5-ff75c1d3dd48"
    ]
    assert [
        c["value"]
        for c in out["files"]["ae73f19f-cea6-4860-89b8-5cd3a7469143.json"]["cookies"]
        if c["name"] == "_account"
    ] == ["ae73f19f-cea6-4860-89b8-5cd3a7469143"]
    assert sorted(name for _who, name in out["snaps"]) == [
        "ae73f19f-cea6-4860-89b8-5cd3a7469143.json",
        "personal.json",
    ]


def test_workspace_patch_upgrades_old_helper_and_removes_duplicate_scan(tmp_path):
    """Older worker copies (no session snapshot, duplicate scan) upgrade cleanly once."""
    if not NODE:
        pytest.skip("node is required")
    worker = tmp_path / "gw"
    src = worker / "src"
    if not (VENDOR / "src" / "auto-login.js").is_file():
        pytest.skip("vendor gateway and node are required")
    shutil.copytree(VENDOR / "src", src, dirs_exist_ok=True)
    from hub import gateway_patches as patches

    auto = src / "auto-login.js"
    assert patches._patch_workspace_choose(worker) is True
    content = auto.read_text(encoding="utf-8")
    # Simulate a pre-snapshot worker: no session marker and a duplicated old scan block.
    content = content.replace(patches.WORKSPACE_SESSION_MARKER, "ninja:old-workspace-scan")
    content = content.replace(patches.WORKSPACE_SESSION_V2_MARKER, "ninja:old-workspace-scan-v2")
    scan_start = content.index("// ninja:workspace-scan")
    scan_end = content.index("async function autoLogin(")
    content = content[:scan_end] + content[scan_start:scan_end] + content[scan_end:]
    auto.write_text(content, encoding="utf-8")
    assert content.count("async function ninjaScanWorkspacePlans(") == 2

    assert patches._patch_workspace_choose(worker) is True
    upgraded = auto.read_text(encoding="utf-8")
    assert upgraded.count("async function ninjaChoosePersonalWorkspace(") == 1
    assert upgraded.count("async function ninjaScanWorkspacePlans(") == 1
    assert upgraded.count("ninja:workspace-session-snapshot") >= 1
    assert "storageState" in upgraded
    assert patches._patch_workspace_choose(worker) is False
    result = subprocess.run(
        [NODE, "--check", str(auto)], capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert result.returncode == 0, result.stderr
