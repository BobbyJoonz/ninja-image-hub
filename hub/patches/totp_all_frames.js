// ninja:totp-all-frames
// ninja:totp-all-frames-v2 — six-segment inputs + owning-frame submit.
// The MFA code field and its submit button can be rendered inside an iframe
// (auth.openai.com). The upstream findCodeField/submitCode search only the main
// frame, so auto-login reports "code field was not found" even when otp:true.
// These helpers search every frame, return locators bound to the owning frame and
// submit through that same frame; the upstream main-frame path stays as a fallback.
function frameUrlSafe(frame) {
  try {
    const raw = String(frame && typeof frame.url === 'function' ? frame.url() : '') || '';
    if (!raw) return '';
    // Non-http(s) values such as about:blank never carry auth query strings.
    if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(raw)) return raw.split(/[?#]/)[0];
    const parsed = new URL(raw);
    const origin = parsed.origin && parsed.origin !== 'null' ? parsed.origin : '';
    return origin + parsed.pathname;
  } catch (err) {
    return '';
  }
}

async function ninjaFindCodeField(page) {
  if (!page || typeof page.frames !== 'function') return null;
  let frames;
  try {
    frames = page.frames() || [];
  } catch (err) {
    return null;
  }
  const singleSelectors = [
    'input[name="code"]', 'input[autocomplete="one-time-code"]',
    'input[inputmode="numeric"]', 'input[type="tel"]', 'input[maxlength="6"]',
  ];
  for (const frame of frames) {
    if (!frame || typeof frame.locator !== 'function') continue;
    // Single-field code input (the historical shape), in any frame.
    for (const selector of singleSelectors) {
      try {
        const loc = frame.locator(selector);
        const n = await loc.count();
        for (let i = 0; i < n; i += 1) {
          const item = loc.nth(i);
          if (!(await item.isVisible().catch(() => false))) continue;
          if ((await item.getAttribute('maxlength').catch(() => null)) === '1') continue;
          if (selector === 'input[maxlength="6"]') {
            const type = ((await item.getAttribute('type').catch(() => '')) || '').toLowerCase();
            if (type !== '' && type !== 'text' && type !== 'tel' && type !== 'number') continue;
          }
          console.log('[auto-login] TOTP code field found in frame:', frameUrlSafe(frame));
          return { mode: 'single', fields: [item], frame };
        }
      } catch (err) { /* frame may be detached */ }
    }
    // Six visible one-character boxes in a row. A hidden input does not split the
    // run; any other visible input does.
    try {
      const all = frame.locator('input');
      const n = await all.count();
      const run = [];
      for (let i = 0; i < n; i += 1) {
        const item = all.nth(i);
        if (!(await item.isVisible().catch(() => false))) continue;
        if ((await item.getAttribute('maxlength').catch(() => null)) !== '1') {
          run.length = 0;
          continue;
        }
        run.push(item);
        if (run.length === 6) {
          console.log('[auto-login] TOTP code field found in frame:', frameUrlSafe(frame));
          return { mode: 'segments', fields: run, frame };
        }
      }
    } catch (err) { /* frame may be detached */ }
  }
  return null;
}

async function ninjaSubmitCode(page, lastField, frame) {
  if (!frame) return false;
  // Prefer the submit button of the frame that owns the code field: a main-frame
  // button would submit the wrong form (or nothing) when the MFA form is an iframe.
  try {
    const buttons = frame.locator('button[type="submit"]');
    const count = await buttons.count();
    for (let i = 0; i < count; i += 1) {
      const button = buttons.nth(i);
      if (!(await button.isVisible().catch(() => false))) continue;
      await button.click();
      return true;
    }
  } catch (err) { /* frame detached or no button: fall through to Enter */ }
  try {
    if (lastField && typeof lastField.press === 'function') {
      await lastField.press('Enter');
      // Some auth forms only submit through their own button after Enter.
      await lastField
        .evaluate((el) => el.closest('form')?.querySelector('button[type="submit"]')?.click())
        .catch(() => {});
      return true;
    }
  } catch (err) { /* fall back to the upstream main-frame submit path */ }
  return false;
}
