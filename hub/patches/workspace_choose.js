// ninja:workspace-choose — accounts that belong to more than one ChatGPT workspace land
// on auth.openai.com/workspace ("Choose a workspace") after TOTP instead of the chat.
// The chooser lists each workspace as a button[name="workspace_id"] with a value UUID
// (live 2026-12-18: "Không gian làm việc của GDC" = ae73f19f-… Business plan, and
// "H Personal account HCY" = 7dc061e0-… Plus plan). Every entry is recorded to
// gateway/auth/workspaces.json together with its own Settings -> Account plan scan
// (the personal entitlement endpoint reports only guest/Free).
//
// CHATGPT_WORKSPACE selects the target: "" / "personal" picks the personal/normal
// workspace (never a business one by guess); a workspace UUID picks that exact chooser
// entry. A target that is not offered fails with workspace_choice_required instead of
// logging into the wrong (possibly Free) workspace. The workspace plan scan switches the
// _account cookie per workspace, reads Settings, and restores the selected workspace so
// the saved session stays bound to the account's target workspace. Idempotent; fail-open.
// ninja:workspace-session-snapshot — one login saves the paid workspace sessions.
// ninja:workspace-session-snapshot-v2 — each workspace probe uses its exact chooser UUID.
async function ninjaChoosePersonalWorkspace(page) {
  const PERSONAL = /(?:^|[\s(])personal(?:\s+account)?\b|tài khoản (?:cá nhân|riêng)|حساب شخصی|حساب شخصي|cuenta personal|compte personnel|persönliches konto|личный|личный аккаунт|compte personnel|hesap|个人账户|个人帐号|個人アカウント|개인 계정|บัญชีส่วนตัว|akun pribadi/i;
  const BUSINESS = /workspace|không gian làm việc|business|team|organization|organisation|enterprise|company|công ty|doanh nghiệp|فضای کاری|سازمان|تیم|شرکت|espace de travail|arbeitsbereich|espacio de trabajo|unternehmen|предприят|рабоч|компан|организац|公司|团队|企業|組織|회사|팀|องค์กร|บริษัท|şirket|kurumsal/i;
  const CHROME = /^(terms of use|privacy policy|sign in|log in|try again|continue|cookie)/i;
  const target = String((typeof process !== "undefined" && process.env.CHATGPT_WORKSPACE) || "").trim();
  const wantPersonal = !target || target === "personal";
  const cleanText = (value) =>
    String(value || "").replace(/\s+/g, " ").trim().slice(0, 160);

  function loadFs() {
    try {
      if (typeof __dirname === "undefined") return null;
      if (typeof __filename === "undefined" || !String(__filename).replace(/\\/g, "/").endsWith("auto-login.js")) return null;
      const fs = require("fs");
      const path = require("path");
      return { fs, file: path.join(__dirname, "..", "auth", "workspaces.json") };
    } catch (e) {
      return null;
    }
  }

  function saveWorkspaces(entries, selectedId) {
    const io = loadFs();
    if (!io) return;
    try {
      let existing = {};
      try {
        existing = JSON.parse(io.fs.readFileSync(io.file, "utf8")) || {};
      } catch (e) {
        existing = {};
      }
      const payload = {
        captured_at: new Date().toISOString(),
        entries: Array.isArray(entries) ? entries : [],
        selected: selectedId || existing.selected || null,
      };
      if (Array.isArray(existing.plans)) payload.plans = existing.plans;
      io.fs.mkdirSync(require("path").dirname(io.file), { recursive: true });
      io.fs.writeFileSync(io.file, JSON.stringify(payload, null, 2));
    } catch (e) {
      console.log("[auto-login] workspaces.json write failed:", String((e && e.message) || e).slice(0, 120));
    }
  }

  let sawChooser = false;
  for (let i = 0; i < 40; i++) {
    const url = page.url() || "";
    const onChooser = /auth\.openai\.com\/workspace/i.test(url);
    if (!onChooser) {
      // A composer means the chat interface is already up (no chooser on this login).
      if (i >= 4) {
        const composerVisible = await page
          .locator(COMPOSER_VISIBLE_SEL)
          .first()
          .isVisible()
          .catch(() => false);
        if (composerVisible) return false;
        if (i >= 24) return false;
      }
      await page.waitForTimeout(500);
      continue;
    }
    sawChooser = true;
    const items = page.locator('button, a, [role="button"], [role="link"]');
    const count = await items.count().catch(() => 0);
    const visible = [];
    for (let j = 0; j < Math.min(count, 40); j++) {
      const el = items.nth(j);
      if (!(await el.isVisible().catch(() => false))) continue;
      const text = cleanText(await el.innerText().catch(() => ""));
      let value = "";
      try {
        value = String((await el.getAttribute("value")) || "").trim();
      } catch (e) {
        value = "";
      }
      let title = "";
      try {
        title = cleanText(
          await el.evaluate((node) => {
            const withTitle = node.querySelector && node.querySelector("[title]");
            return withTitle ? withTitle.getAttribute("title") : "";
          })
        );
      } catch (e) {
        title = "";
      }
      if (!text && !title) continue;
      visible.push({ index: j, text: text || title, title, value });
    }
    const entries = visible
      .filter((b) => b.value)
      .map((b) => ({
        id: b.value,
        name: b.title || b.text,
        kind:
          PERSONAL.test(b.text + " " + b.title) && !BUSINESS.test(b.text + " " + b.title)
            ? "personal"
            : BUSINESS.test(b.text + " " + b.title)
              ? "business"
              : b.text.toLowerCase().includes("personal")
                ? "personal"
                : "business",
      }));
    if (entries.length) saveWorkspaces(entries, null);

    if (!wantPersonal && entries.length) {
      const pick = entries.find((e) => e.id === target);
      if (!pick) {
        const err = new Error(
          `requested workspace ${target.slice(0, 40)} is not offered by the chooser`
        );
        err.loginBlockerHint = "workspace_choice_required";
        throw err;
      }
      console.log(
        "[auto-login] Workspace chooser — selecting target workspace:",
        pick.name.slice(0, 60)
      );
      const match = visible.find((b) => b.value === pick.id);
      await items.nth(match.index).click();
      await page.waitForLoadState("domcontentloaded").catch(() => {});
      await page.waitForTimeout(1200);
      saveWorkspaces(entries, pick.id);
      return true;
    }

    const personal = visible.find((b) => PERSONAL.test(b.text + " " + b.title));
    if (personal) {
      console.log(
        "[auto-login] Workspace chooser — selecting personal workspace:",
        personal.text.slice(0, 60)
      );
      await items.nth(personal.index).click();
      await page.waitForLoadState("domcontentloaded").catch(() => {});
      await page.waitForTimeout(1200);
      const chosen = entries.find((e) => e.id === personal.value) || entries.find((e) => e.kind === "personal");
      saveWorkspaces(entries, chosen ? chosen.id : null);
      return true;
    }
    const normal = visible.filter(
      (b) => !BUSINESS.test(b.text + " " + b.title) && !CHROME.test(b.text)
    );
    if (visible.length >= 2 && normal.length === 1) {
      console.log(
        "[auto-login] Workspace chooser — selecting non-business workspace:",
        normal[0].text.slice(0, 60)
      );
      await items.nth(normal[0].index).click();
      await page.waitForLoadState("domcontentloaded").catch(() => {});
      await page.waitForTimeout(1200);
      const chosen = entries.find((e) => e.id === normal[0].value);
      saveWorkspaces(entries, chosen ? chosen.id : null);
      return true;
    }
    await page.waitForTimeout(500);
  }
  if (sawChooser) {
    const err = new Error(
      wantPersonal
        ? "workspace chooser is showing but no personal workspace entry was found"
        : `workspace chooser is showing but target workspace ${target.slice(0, 40)} was not found`
    );
    err.loginBlockerHint = "workspace_choice_required";
    throw err;
  }
  return false;
}

// ninja:workspace-scan — probe the plan of every recorded workspace through ChatGPT's
// own Settings -> Account page. Switching _account (the same cookie the workspace
// chooser sets) is temporary; the selected workspace's cookie is restored before the
// session is saved. Runs right after chat-ready, before saveSession, when no job can be
// dispatched yet. Raw Settings text is stored for Hub-side parsing (plans.parse_settings).
//
// ninja:workspace-session-snapshot — only a Settings-confirmed PAID workspace gets its
// Playwright storage state saved under auth/workspaces/<key>.json (0600): one login thus
// creates the session for every paid workspace (each via its chooser UUID), so Hub can
// start a sibling worker straight from the saved
// session without a second full login. Free/unknown workspaces never keep a session and
// stale snapshot files for them are removed. Fail-open: a missing/failed snapshot keeps
// the old targeted auto-login fallback.
async function ninjaScanWorkspacePlans(page) {
  let fs;
  let path;
  let file;
  try {
    if (typeof __dirname === "undefined") return false;
    if (typeof __filename === "undefined" || !String(__filename).replace(/\\/g, "/").endsWith("auto-login.js")) return false;
    fs = require("fs");
    path = require("path");
    file = path.join(__dirname, "..", "auth", "workspaces.json");
  } catch (e) {
    return false;
  }
  let data = null;
  try {
    data = JSON.parse(fs.readFileSync(file, "utf8"));
  } catch (e) {
    return false;
  }
  const entries = Array.isArray(data.entries) ? data.entries : [];
  if (!entries.length) return false;
  let context = null;
  try {
    context = page.context ? page.context() : null;
  } catch (e) {
    context = null;
  }
  if (!context) return false;
  const authDir = path.dirname(file);
  const snapDir = path.join(authDir, "workspaces");
  const PAID = new Set(["enterprise", "business", "team", "pro", "plus"]);
  const PLAN_RE = /\bPlan\b[\s\S]{0,160}?\b(Enterprise|Business|Team|Pro|Plus|Free|Guest)\b/i;
  const planWord = (text) => {
    const m = String(text || "").match(PLAN_RE);
    return m ? m[1].toLowerCase() : "";
  };
  const safeKey = (value) =>
    String(value || "").replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 80) || "workspace";
  try {
    fs.mkdirSync(snapDir, { recursive: true, mode: 0o700 });
  } catch (e) {}
  let original = null;
  try {
    const cookies = await context.cookies("https://chatgpt.com");
    original = cookies.find((c) => c.name === "_account") || null;
  } catch (e) {
    original = null;
  }
  const plans = [];
  const paidKeys = new Set();
  let temp = null;
  const startedAt = Date.now();
  try {
    try {
      temp = await context.newPage();
    } catch (e) {
      temp = null;
    }
    for (const entry of entries) {
      if (!entry || !entry.id) continue;
      const personal = entry.kind === "personal";
      const key = personal ? "personal" : safeKey(entry.id);
      const cookieValue = String(entry.id);
      const snapFile = path.join(snapDir, key + ".json");
      try {
        await context.addCookies([{ name: "_account", value: cookieValue, url: "https://chatgpt.com" }]);
        if (!temp || (temp.isClosed && temp.isClosed())) temp = await context.newPage();
        await temp.goto("https://chatgpt.com/settings/account", {
          waitUntil: "domcontentloaded",
          timeout: 45000,
        });
        let payload = {
          workspaceId: null,
          url: "https://chatgpt.com/settings/account",
          title: "",
          text: "",
        };
        const deadline = Date.now() + 15000;
        while (true) {
          try {
            payload = await temp.evaluate(() => {
              const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();
              const match = document.cookie.match(/(?:^|;\s*)_account=([^;]+)/);
              return {
                workspaceId: match ? decodeURIComponent(match[1]) : null,
                url: location.href,
                title: document.title,
                text: document.body ? clean(document.body.innerText).slice(0, 6000) : "",
              };
            });
          } catch (e) {}
          if (planWord(payload.text) || Date.now() >= deadline) break;
          await temp.waitForTimeout(250);
        }
        const word = planWord(payload.text);
        const paid = PAID.has(word);
        if (paid) {
          await context.storageState({ path: snapFile });
          try {
            fs.chmodSync(snapFile, 0o600);
          } catch (e) {}
          paidKeys.add(key);
        } else {
          try {
            fs.rmSync(snapFile, { force: true });
          } catch (e) {}
        }
        plans.push(
          Object.assign(
            {
              id: entry.id,
              name: entry.name,
              kind: entry.kind,
              paid,
              session_saved: paid,
              session_key: key,
            },
            payload
          )
        );
        console.log(
          "[auto-login] Workspace plan probed:",
          entry.kind,
          String(entry.name || "").slice(0, 50),
          "->",
          (payload.text.match(/Plan[\s\S]{0,140}/) || [""])[0].replace(/\s+/g, " ").slice(0, 90),
          paid ? "[paid session saved]" : "[not saved: free/unknown]"
        );
      } catch (e) {
        try {
          fs.rmSync(snapFile, { force: true });
        } catch (err) {}
        plans.push({
          id: entry.id,
          name: entry.name,
          kind: entry.kind,
          error: String((e && e.message) || e).slice(0, 160),
        });
      }
    }
  } finally {
    if (temp && !(temp.isClosed && temp.isClosed())) {
      try {
        await temp.close();
      } catch (e) {}
    }
    try {
      if (original) {
        const restored = {
          name: "_account",
          value: original.value,
          domain: original.domain,
          path: original.path,
          httpOnly: !!original.httpOnly,
          secure: !!original.secure,
          sameSite: original.sameSite || "Lax",
        };
        if (original.expires && original.expires > 0) restored.expires = original.expires;
        await context.addCookies([restored]);
      } else if (typeof context.clearCookies === "function") {
        await context.clearCookies({ name: "_account" });
      }
    } catch (e) {
      console.log(
        "[auto-login] workspace _account cookie restore failed:",
        String((e && e.message) || e).slice(0, 120)
      );
    }
    // Keep only paid workspace session snapshots; free/unknown/stale ones are removed.
    try {
      for (const name of fs.readdirSync(snapDir)) {
        if (!name.endsWith(".json")) continue;
        if (!paidKeys.has(name.slice(0, -5))) {
          try {
            fs.rmSync(path.join(snapDir, name), { force: true });
          } catch (e) {}
        }
      }
    } catch (e) {}
  }
  try {
    data.plans = plans;
    data.scanned_at = new Date().toISOString();
    fs.writeFileSync(file, JSON.stringify(data, null, 2));
  } catch (e) {
    console.log(
      "[auto-login] workspaces.json plan write failed:",
      String((e && e.message) || e).slice(0, 120)
    );
  }
  console.log(
    "[auto-login] Workspace scan complete in",
    Date.now() - startedAt,
    "ms; paid workspace sessions:",
    paidKeys.size
  );
  return true;
}
