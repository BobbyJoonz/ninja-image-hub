// ninja:workspace-choose — accounts that belong to more than one ChatGPT workspace land
// on auth.openai.com/workspace ("Choose a workspace") after TOTP instead of the chat.
// Auto-login selects the personal/normal workspace (never a business workspace) before
// the chat-ready step. Idempotent; fail-open when no chooser is shown. A chooser that
// shows only business-looking entries is never guessed: it throws with the dedicated
// workspace_choice_required blocker so the operator can pick the workspace in /login.
async function ninjaChoosePersonalWorkspace(page) {
  const PERSONAL = /(?:^|[\s(])personal(?:\s+account)?\b|tài khoản (?:cá nhân|riêng)|حساب شخصی|حساب شخصي|cuenta personal|compte personnel|persönliches konto|личный (?:аккаунт|кабинет)|個人アカウント|个人(?:账户|帐户)|개인 계정|บัญชีส่วนตัว|kişisel hesap|osobní účet|konto osobiste|persoonlijk account|privátní účet/i;
  const BUSINESS = /workspace|không gian làm việc|business|team|organization|organisation|enterprise|company|công ty|doanh nghiệp|فضای کاری|سازمان|تیم|شرکت|espace de travail|arbeitsbereich|espacio de trabajo|unternehmen|предприят|рабоч|компан|организац|公司|团队|企業|組織|회사|팀|องค์กร|บริษัท|şirket|kurumsal/i;
  const CHROME = /^(terms of use|privacy policy|sign in|log in|try again|continue|cookie)/i;
  let sawChooser = false;
  for (let i = 0; i < 40; i++) {
    const url = page.url() || '';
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
      const text = (await el.innerText().catch(() => '')).replace(/\s+/g, ' ').trim();
      if (text && text.length <= 120 && !CHROME.test(text)) visible.push({ index: j, text });
    }
    const personal = visible.find((b) => PERSONAL.test(b.text));
    if (personal) {
      console.log(
        '[auto-login] Workspace chooser — selecting personal workspace:',
        personal.text.slice(0, 60)
      );
      await items.nth(personal.index).click();
      await page.waitForLoadState('domcontentloaded').catch(() => {});
      await page.waitForTimeout(1200);
      return true;
    }
    const normal = visible.filter((b) => !BUSINESS.test(b.text));
    if (visible.length >= 2 && normal.length === 1) {
      console.log(
        '[auto-login] Workspace chooser — selecting non-business workspace:',
        normal[0].text.slice(0, 60)
      );
      await items.nth(normal[0].index).click();
      await page.waitForLoadState('domcontentloaded').catch(() => {});
      await page.waitForTimeout(1200);
      return true;
    }
    await page.waitForTimeout(500);
  }
  if (sawChooser) {
    const err = new Error(
      'workspace chooser is showing but no personal workspace entry was found'
    );
    err.loginBlockerHint = 'workspace_choice_required';
    throw err;
  }
  return false;
}
