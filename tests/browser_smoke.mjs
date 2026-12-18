// Headless browser smoke for the real panel. Fails on any uncaught exception, a view that
// does not paint, or a broken Studio reference picker. Runs against a fresh panel in CI.
//
//   PANEL_URL=http://127.0.0.1:8095 PANEL_PASSWORD=... REF_FILE=tests/fixtures/reference.png \
//   CHROME_PATH=/path/to/chrome node tests/browser_smoke.mjs
import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const PANEL_URL = (process.env.PANEL_URL || "http://127.0.0.1:8081").replace(/\/$/, "");
const PASSWORD = process.env.PANEL_PASSWORD;
const CHROME = process.env.CHROME_PATH || "chrome";
const REF_FILE = process.env.REF_FILE;
const OUT_DIR = process.env.OUT_DIR || path.join(os.tmpdir(), "ninja-browser-smoke");
const CDP_PORT = Number(process.env.CDP_PORT || 9300 + Math.floor(Math.random() * 300));
const VIEWS = [
  "overview",
  "accounts",
  "studio",
  "jobs",
  "gallery",
  "analytics",
  "operations",
  "settings",
];
const failures = [];
const exceptions = [];
let ws;
let chrome;
let messageId = 0;

function fail(message) {
  failures.push(message);
  console.error("FAIL:", message);
}

async function cdp(method, params = {}) {
  const id = ++messageId;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`CDP timeout: ${method}`)), 20000);
    const handler = (event) => {
      const message = JSON.parse(event.data);
      if (message.id !== id) return;
      clearTimeout(timer);
      ws.removeEventListener("message", handler);
      message.error ? reject(new Error(JSON.stringify(message.error))) : resolve(message.result);
    };
    ws.addEventListener("message", handler);
  });
}

async function evaluate(expression) {
  const result = await cdp("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  return result.result.value;
}

async function waitFor(predicate, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await predicate()) return true;
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  return false;
}

async function main() {
  if (!PASSWORD) throw new Error("PANEL_PASSWORD is required");
  if (!REF_FILE || !fs.existsSync(REF_FILE))
    throw new Error(`REF_FILE is missing: ${REF_FILE || "(unset)"}`);
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "ninja-browser-profile-"));
  chrome = spawn(
    CHROME,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--no-first-run",
      "--remote-debugging-port=" + CDP_PORT,
      "--remote-allow-origins=*",
      "--user-data-dir=" + profile,
      "about:blank",
    ],
    { stdio: "ignore" },
  );

  let version;
  for (let i = 0; i < 80; i += 1) {
    try {
      const response = await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`);
      version = await response.json();
      break;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  }
  if (!version) throw new Error("Chrome did not expose the CDP endpoint");
  console.log("chrome:", version.Browser);

  const target = await (
    await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, { method: "PUT" })
  ).json();
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  ws.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.method === "Runtime.exceptionThrown") {
      const details = message.params.exceptionDetails;
      exceptions.push(details.exception?.description || details.text || "exception");
    }
  });
  await cdp("Runtime.enable");
  await cdp("Page.enable");

  await cdp("Page.navigate", { url: PANEL_URL });
  const appReady = await waitFor(
    () => evaluate("document.documentElement.dataset.appReady === '1'"),
    30000,
  );
  if (!appReady) fail("app modules never initialised");
  if (!(await evaluate("Boolean(document.getElementById('loginForm'))")))
    fail("login form did not load");
  await evaluate(
    `document.getElementById('password').value=${JSON.stringify(PASSWORD)};` +
      "document.getElementById('loginForm').requestSubmit(); true",
  );
  await new Promise((resolve) => setTimeout(resolve, 1200));
  const loggedIn = await waitFor(
    () => evaluate("document.getElementById('app') && !document.getElementById('app').hidden"),
    30000,
  );
  if (!loggedIn) {
    fail("login did not reach the app");
  }

  for (const view of VIEWS) {
    const clicked = await evaluate(
      `document.querySelector('[data-view="${view}"]')?.click(); true`,
    );
    if (!clicked) fail(`missing nav for ${view}`);
    await new Promise((resolve) => setTimeout(resolve, 200));
    const visible = await evaluate(
      `!document.querySelector('[data-page="${view}"]')?.hidden`,
    );
    const text = await evaluate(
      `(document.querySelector('[data-page="${view}"]')?.innerText || '').trim().length`,
    );
    if (!visible) fail(`${view} page is hidden`);
    if (text < 5) fail(`${view} page painted no content`);
    console.log(`${view}: visible=${visible} text=${text}`);
  }

  const seeded = process.env.EXPECT_SEEDED === "1";
  if (seeded) {
    // Alerts + live SSE are checked BEFORE the seeded unknown job is reconciled below.
    await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
    await waitFor(() => evaluate(`(document.getElementById('overviewAccounts')?.children.length || 0) > 0`), 5000);
    const seededAlerts = await waitFor(() => evaluate(`document.querySelectorAll('#missionAlerts .alert').length >= 1`), 5000);
    if (!seededAlerts) fail('mission alerts did not render for the seeded unknown job');
    const liveEarly = await waitFor(() => evaluate(`document.getElementById('liveBadge')?.dataset.live === 'live'`), 9000);
    if (!liveEarly) fail('live SSE badge did not reach live');
    await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
    await new Promise((resolve) => setTimeout(resolve, 250));
    const rows = await evaluate(`document.querySelectorAll('#jobsTable tr').length`);
    if (rows < 2) fail(`seeded jobs table has ${rows} rows`);
    let resolvedAny = false;
    for (let attempt = 0; attempt < 5; attempt += 1) {
      const hasResolve = await evaluate(
        `Boolean(document.querySelector('[data-action="resolve-job"]'))`,
      );
      if (!hasResolve) break;
      const jobId = await evaluate(
        `document.querySelector('[data-action="resolve-job"]')?.dataset.id || ""`,
      );
      await evaluate(`document.querySelector('[data-action="resolve-job"]').click(); true`);
      const opened = await waitFor(
        () => evaluate(`document.getElementById('resolveDialog').open === true`),
        5000,
      );
      if (!opened) {
        fail("resolve dialog did not open");
        break;
      }
      await evaluate(`(() => {
        const radio = document.querySelector('input[name="resolution"]');
        if (!radio) return false;
        radio.checked = true;
        document.getElementById('resolveForm').requestSubmit();
        return true;
      })()`);
      const closed = await waitFor(
        () => evaluate(`document.getElementById('resolveDialog').open === false`),
        15000,
      );
      if (!closed) {
        fail("resolve dialog did not close after submitting");
        break;
      }
      const gone = await waitFor(
        () =>
          evaluate(
            `!document.querySelector('[data-action="resolve-job"][data-id="${jobId}"]')`,
          ),
        15000,
      );
      if (!gone) fail(`resolved job ${jobId.slice(0, 8)} still shows Resolve`);
      resolvedAny = true;
    }
    if (!resolvedAny) fail("seeded unknown job has no Resolve action");
    const stillUnresolved = await evaluate(
      `Boolean(document.querySelector('[data-action="resolve-job"]'))`,
    );
    if (stillUnresolved) fail("resolve action still present after reconciling");
    await evaluate(`document.querySelector('[data-view="gallery"]').click(); true`);
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const images = await evaluate(`document.querySelectorAll('#galleryGrid .gallery-item').length`);
    if (images < 1) fail(`seeded gallery has ${images} images`);
    await evaluate(`document.querySelector('[data-view="accounts"]').click(); true`);
    await new Promise((resolve) => setTimeout(resolve, 300));
    const cards = await evaluate(`document.querySelectorAll('#accountList .account-card').length`);
    const connected = await evaluate(
      `(document.getElementById('accountList')?.innerText || '').toLowerCase().includes('connected')`,
    );
    if (cards < 1) fail(`seeded account list has ${cards} cards`);
    if (!connected) fail("seeded account is not shown as connected");
    console.log(`seeded: rows=${rows} gallery=${images} accounts=${cards}`);

    // ---- Mission Control: alerts, live SSE, palette, reference reuse, presets, drawer
    await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
    await waitFor(() => evaluate(`(document.getElementById('overviewAccounts')?.children.length || 0) > 0`), 5000);
    const railText = await evaluate(`(document.getElementById('queueRail')?.innerText || '').trim().length`);
    if (railText < 5) fail('queue rail did not render');
    const contactReady = await waitFor(
      () => evaluate(`Boolean(document.querySelector('#contactFrames .frame')) && [...document.querySelectorAll('#contactFrames .frame img')].some((i) => i.complete && i.naturalWidth > 0)`),
      6000,
    );
    if (!contactReady) fail('contact sheet did not render the completed frame with its image');

    // Signature: a newly completed job develops onto the sheet and its mark stamps on.
    const signature = await evaluate(`(async () => {
      const { S } = await import('/static/modules/state.js');
      const { renderCommand } = await import('/static/modules/command.js');
      const accountId = (S.accounts[0] || {}).id;
      S.jobs.unshift({
        id: 'sig-check-0001', account_id: accountId, prompt: 'Signature check frame',
        aspect_ratio: '1:1', status: 'completed', n: 1, image_count: 1,
        quality_score: 8.4, quality_verdict: 'pass', created_at: new Date().toISOString(),
        images: [{ position: 0, url: '/static/icons/favicon.svg', preview_url: '/static/icons/favicon.svg',
          image_width: 32, image_height: 32, image_format: 'SVG', image_bytes: 100 }],
      });
      renderCommand();
      const frame = document.querySelector('#contactFrames .frame.is-new');
      const anim = frame ? getComputedStyle(frame).animationName : '';
      const mark = frame ? getComputedStyle(frame.querySelector('.frame-mark')).animationName : '';
      const ok = Boolean(frame) && anim.includes('frame-develop') && mark.includes('mark-stamp');
      S.jobs.shift();
      renderCommand();
      return ok;
    })()`);
    if (!signature) fail('new-frame develop signature did not apply');

    await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'k', ctrlKey:true, bubbles:true})); true`);
    const palOpen = await waitFor(() => evaluate(`document.getElementById('commandPalette')?.open === true`), 4000);
    if (!palOpen) fail('command palette did not open with Ctrl+K');
    await evaluate(`(() => { const i = document.getElementById('paletteInput'); i.value='gallery'; i.dispatchEvent(new Event('input', {bubbles:true})); return true; })()`);
    const palItems = await evaluate(`document.querySelectorAll('#paletteList .palette-item').length`);
    if (palItems !== 1) fail(`palette filter expected 1 item, got ${palItems}`);
    await evaluate(`document.getElementById('paletteInput').dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true})); true`);
    const onGallery = await waitFor(() => evaluate(`document.querySelector('[data-page="gallery"]')?.hidden === false`), 4000);
    if (!onGallery) fail('command palette did not navigate to gallery');

    const refClicked = await evaluate(`(() => { const b = document.querySelector('#galleryGrid [data-ux-action="use-reference"]'); if (!b) return false; b.click(); return true; })()`);
    if (!refClicked) fail('gallery has no use-as-reference button');
    const refAdded = await waitFor(() => evaluate(`document.querySelectorAll('.file-chip').length >= 1 && document.querySelector('[data-page="studio"]')?.hidden === false`), 12000);
    if (!refAdded) fail('use-as-reference did not add a reference chip and open Studio');

    await evaluate(`(() => { const p = document.getElementById('genPrompt'); p.value='Neon test preset with «EXACT 42»'; p.dispatchEvent(new Event('input',{bubbles:true})); document.getElementById('presetSave').click(); return true; })()`);
    const presetOpen = await waitFor(() => evaluate(`document.getElementById('presetDialog')?.open === true`), 3000);
    if (!presetOpen) fail('preset dialog did not open');
    await evaluate(`(() => { document.getElementById('presetName').value='Smoke preset ' + Date.now(); document.getElementById('presetForm').requestSubmit(); return true; })()`);
    const presetSaved = await waitFor(() => evaluate(`document.getElementById('presetDialog')?.open === false && [...document.querySelectorAll('.preset-chip .apply')].some(b => b.innerText.includes('Smoke preset'))`), 6000);
    if (!presetSaved) fail('preset was not saved/rendered');
    await evaluate(`(() => { const p = document.getElementById('genPrompt'); p.value=''; p.dispatchEvent(new Event('input',{bubbles:true})); return true; })()`);
    await evaluate(`(() => { const b=[...document.querySelectorAll('.preset-chip .apply')].find(x=>x.innerText.includes('Smoke preset')); b && b.click(); return true; })()`);
    const presetApplied = await waitFor(() => evaluate(`document.getElementById('genPrompt').value.includes('Neon test preset')`), 3000);
    if (!presetApplied) fail('applying a preset did not restore the prompt');

    await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
    await waitFor(() => evaluate(`document.querySelectorAll('#jobsTable tr.job-row').length >= 2`), 5000);
    await evaluate(`document.querySelector('#jobsTable tr.job-row[data-job-id]').click(); true`);
    const drawerOpen = await waitFor(() => evaluate(`document.getElementById('jobDrawer')?.open === true && (document.getElementById('jobDrawerBody')?.innerText || '').length > 80`), 6000);
    if (!drawerOpen) fail('job drawer did not open from a Jobs row');
    const drawerText = (await evaluate(`document.getElementById('jobDrawerBody').innerText`)).toLowerCase();
    if (!drawerText.includes('prompt') || !drawerText.includes('details')) fail('job drawer is missing prompt/details sections');
    await evaluate(`document.getElementById('jobDrawerClose').click(); true`);
    const drawerClosed = await waitFor(() => evaluate(`document.getElementById('jobDrawer')?.open === false`), 3000);
    if (!drawerClosed) fail('job drawer did not close');
  }

  await evaluate(`document.querySelector('[data-view="studio"]').click(); true`);
  const base64 = fs.readFileSync(REF_FILE).toString("base64");
  await evaluate(`(async () => {
    const blob = await (await fetch('data:image/png;base64,${base64}')).blob();
    const file = new File([blob], 'browser-smoke.png', {type: 'image/png'});
    const transfer = new DataTransfer();
    transfer.items.add(file);
    const input = document.getElementById('genFiles');
    Object.defineProperty(input, 'files', {value: transfer.files, configurable: true});
    input.dispatchEvent(new Event('change', {bubbles: true}));
    return true;
  })()`);
  const chip = await waitFor(
    () => evaluate("document.querySelectorAll('.file-chip').length > 0"),
    10000,
  );
  if (!chip) fail("reference picker did not produce a chip");
  const optimizeDefault = await evaluate("document.getElementById('optimizeRefs').checked");
  if (optimizeDefault !== false) fail("reference downscale must stay opt-in (off by default)");

  const shot = path.join(OUT_DIR, "browser-smoke.png");
  const screenshot = await cdp("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(shot, Buffer.from(screenshot.data, "base64"));
  console.log("screenshot:", shot);

  // ---- Phase 3: onboarding checklist, guided tour, help dialog, preferences.
  if (seeded) {
    await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
    const onboarding = await waitFor(() =>
      evaluate(`(() => { const c = document.getElementById('onboardingCard'); return Boolean(c && !c.hidden && c.querySelectorAll('.onboarding-step').length >= 6); })()`),
      5000,
    );
    if (!onboarding) fail('onboarding checklist did not render with all setup steps');
    const onboardingText = await evaluate(`document.getElementById('onboardingCard').innerText`);
    if (!/setup complete|finish setup/i.test(onboardingText)) fail('onboarding card has no progress heading');

    // Hide checklist, then bring it back through the command palette.
    const hid = await evaluate(`(() => { const b = document.querySelector('#onboardingCard [data-onboarding-action="dismiss"]'); if (!b) return false; b.click(); return document.getElementById('onboardingCard').hidden; })()`);
    if (!hid) fail('Hide checklist did not hide the onboarding card');
    await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'k', ctrlKey:true, bubbles:true})); true`);
    await waitFor(() => evaluate(`document.getElementById('commandPalette')?.open === true`), 4000);
    await evaluate(`(() => { const i = document.getElementById('paletteInput'); i.value='setup checklist'; i.dispatchEvent(new Event('input', {bubbles:true})); return true; })()`);
    const setupItems = await evaluate(`document.querySelectorAll('#paletteList .palette-item').length`);
    if (setupItems < 1) fail('command palette did not find the setup checklist action');
    await evaluate(`document.getElementById('paletteInput').dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true})); true`);
    const restored = await waitFor(() => evaluate(`(() => { const c = document.getElementById('onboardingCard'); return Boolean(c && !c.hidden); })()`), 4000);
    if (!restored) fail('Show setup checklist did not reopen the onboarding card');

    // Help dialog (topbar button at desktop width).
    await evaluate(`document.getElementById('helpOpen').click(); true`);
    const helpOpen = await waitFor(() => evaluate(`document.getElementById('helpDialog')?.open === true && document.querySelectorAll('#helpBody .help-section').length === 4`), 4000);
    if (!helpOpen) fail('help dialog did not open with its four sections');
    const helpText = (await evaluate(`document.getElementById('helpBody').innerText`)).toLowerCase();
    if (!helpText.includes('keyboard shortcuts') || !helpText.includes('unknown never auto-retries')) fail('help content is incomplete');
    await evaluate(`document.getElementById('helpClose').click(); true`);
    const helpClosed = await waitFor(() => evaluate(`document.getElementById('helpDialog')?.open === false`), 3000);
    if (!helpClosed) fail('help dialog did not close');

    // Guided tour: start via help, advance, escape; then verify the spotlight target class.
    await evaluate(`document.getElementById('helpOpen').click(); true`);
    await waitFor(() => evaluate(`document.getElementById('helpDialog')?.open === true`), 3000);
    await evaluate(`document.getElementById('helpTour').click(); true`);
    const tourOpen = await waitFor(() => evaluate(`document.getElementById('tourDialog')?.open === true && document.getElementById('tourStepLabel').textContent.includes('Step 1 of 8')`), 5000);
    if (!tourOpen) fail('guided tour did not open at step 1');
    const spot = await waitFor(() => evaluate(`Boolean(document.querySelector('.tour-target'))`), 3000);
    if (!spot) fail('guided tour did not spotlight a target');
    await evaluate(`document.getElementById('tourNext').click(); true`);
    const step2 = await waitFor(() => evaluate(`document.getElementById('tourStepLabel').textContent.includes('Step 2 of 8') && document.getElementById('tourTitle').textContent.length > 3`), 5000);
    if (!step2) fail('guided tour did not advance to step 2');
    await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true})); true`);
    const tourClosed = await waitFor(() => evaluate(`document.getElementById('tourDialog')?.open === false && !document.querySelector('.tour-target')`), 3000);
    if (!tourClosed) fail('Escape did not close the tour and clear the spotlight');

    // Preferences: locale (Persian digits + RTL layout), contrast, density, motion; then reset.
    await evaluate(`document.querySelector('[data-view="settings"]').click(); true`);
    await waitFor(() => evaluate(`Boolean(document.getElementById('localeSelect'))`), 4000);
    const localeOptions = await evaluate(`document.querySelectorAll('#localeSelect option').length`);
    if (localeOptions !== 2) fail('locale selector should offer English and Persian');
    await evaluate(`(() => { const s = document.getElementById('localeSelect'); s.value='fa'; s.dispatchEvent(new Event('change', {bubbles:true})); return true; })()`);
    const fa = await waitFor(() => evaluate(`document.documentElement.lang === 'fa' && document.documentElement.dir === 'rtl' && localStorage.getItem('ninja.locale') === 'fa'`), 3000);
    if (!fa) fail('Persian locale was not applied/persisted with dir=rtl');
    // The headless default viewport is phone-width, so the sidebar is the bottom bar; prove
    // the RTL rules applied by checking the mirrored borders (sidebar edge + bench separators)
    // and a right-aligned text column rather than a fixed desktop geometry.
    const rtlLayout = await waitFor(() => evaluate(`(() => {
      const side = getComputedStyle(document.querySelector('.sidebar'));
      const bench = document.querySelector('.bench-line > span');
      const bs = bench ? getComputedStyle(bench) : null;
      const th = document.querySelector('.jobs-table th');
      return document.documentElement.dir === 'rtl' && side.borderLeftWidth === '1px' && side.borderRightWidth === '0px' && (!bs || (bs.borderLeftWidth === '1px' && bs.borderRightWidth === '0px')) && (!th || getComputedStyle(th).textAlign === 'right');
    })()`), 4000);
    if (!rtlLayout) fail('Persian locale did not mirror the layout to RTL');
    await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
    await waitFor(() => evaluate(`document.querySelectorAll('#jobsTable tr.job-row').length >= 2`), 6000);
    const faDigits = await waitFor(() => evaluate(`/[\u06F0-\u06F9]/.test(document.querySelector('#jobsTable tr.job-row .job-time')?.innerText || '')`), 5000);
    if (!faDigits) fail('Persian locale did not format job timestamps with Persian digits');
    await evaluate(`document.querySelector('[data-view="settings"]').click(); true`);
    await waitFor(() => evaluate(`Boolean(document.getElementById('prefContrast'))`), 4000);
    await evaluate(`(() => { const set=(id,v)=>{const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));}; set('prefContrast','high'); set('prefDensity','compact'); set('prefMotion','reduce'); return true; })()`);
    const prefState = await waitFor(() => evaluate(`(() => { const d=document.documentElement.dataset; return d.contrast==='high' && d.density==='compact' && d.motion==='reduce' && localStorage.getItem('ninja.contrast')==='high' && localStorage.getItem('ninja.density')==='compact' && localStorage.getItem('ninja.motion')==='reduce'; })()`), 3000);
    if (!prefState) fail('contrast/density/motion preferences were not applied and persisted');
    await evaluate(`(() => { const set=(id,v)=>{const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));}; set('localeSelect','en'); set('prefContrast','standard'); set('prefDensity','comfortable'); set('prefMotion','system'); return true; })()`);
    const prefReset = await waitFor(() => evaluate(`(() => { const d=document.documentElement.dataset; return d.contrast==='standard' && d.density==='comfortable' && d.motion==='system' && document.documentElement.lang === 'en' && document.documentElement.dir === 'ltr'; })()`), 3000);
    if (!prefReset) fail('preferences did not reset to defaults');
    await evaluate(`document.querySelector('[data-view="studio"]').click(); true`);
  }

  // ---- Interactive components: compare slider (keyboard + drag value) and lightbox zoom.
  const pngPixel =
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
  const compare = await evaluate(`(async () => {
    const mod = await import('/static/modules/compare.js');
    const box = document.createElement('div');
    box.id = 'smokeCompare';
    document.body.appendChild(box);
    mod.mountCompare(box, {beforeUrl: ${JSON.stringify(pngPixel)}, afterUrl: ${JSON.stringify(pngPixel)}});
    const range = box.querySelector('.compare-range');
    const root = box.querySelector('.compare');
    range.value = '25';
    range.dispatchEvent(new Event('input', {bubbles: true}));
    const pos1 = (root.style.getPropertyValue('--pos') || '').trim();
    range.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
    const pos2 = (root.style.getPropertyValue('--pos') || '').trim();
    range.dispatchEvent(new KeyboardEvent('keydown', {key: 'Home', bubbles: true}));
    const pos3 = (root.style.getPropertyValue('--pos') || '').trim();
    const result = {pos1, pos2, pos3, hasImgs: box.querySelectorAll('.compare img').length};
    box.remove();
    return result;
  })()`);
  if (compare.pos1 !== "25%" || compare.pos2 !== "30%" || compare.pos3 !== "0%")
    fail(`compare slider keyboard/input mismatch: ${JSON.stringify(compare)}`);
  if (compare.hasImgs !== 2) fail("compare slider did not render both images");

  const lightbox = await evaluate(`(async () => {
    const {openLightbox} = await import('/static/modules/lightbox.js');
    openLightbox({url: ${JSON.stringify(pngPixel)}, title: 'Smoke image', caption: '1 x 1 test'});
    const dialog = document.getElementById('lightbox');
    const opened = dialog.open === true;
    document.getElementById('lightboxZoomIn').click();
    const zoom = document.getElementById('lightboxZoomLevel').textContent;
    document.getElementById('lightboxReset').click();
    const zoomReset = document.getElementById('lightboxZoomLevel').textContent;
    document.getElementById('lightboxClose').click();
    return {opened, zoom, zoomReset, closed: dialog.open === false};
  })()`);
  if (!lightbox.opened || lightbox.zoom !== "125%" || lightbox.zoomReset !== "100%" || !lightbox.closed)
    fail(`lightbox zoom flow failed: ${JSON.stringify(lightbox)}`);

  // ---- Layout: no horizontal overflow at desktop and phone widths, mobile bottom nav.
  const viewNames = ["overview", "accounts", "studio", "jobs", "gallery", "analytics", "operations", "settings"];
  const measure = async () =>
    evaluate(`(() => {
      const de = document.documentElement;
      const sidebar = document.querySelector('.sidebar');
      const rect = sidebar ? sidebar.getBoundingClientRect() : null;
      return {
        overflow: de.scrollWidth - window.innerWidth,
        innerWidth: window.innerWidth,
        sidebar: rect ? { position: getComputedStyle(sidebar).position, top: Math.round(rect.top), bottom: Math.round(rect.bottom), height: Math.round(rect.height) } : null,
      };
    })()`);
  for (const [w, h, mobile] of [[1440, 900, false], [390, 844, true]]) {
    await cdp("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile });
    await new Promise((r) => setTimeout(r, 250));
    for (const view of viewNames) {
      await evaluate(`document.querySelector('[data-view="${view}"]').click(); true`);
      await new Promise((r) => setTimeout(r, 220));
      const m = await measure();
      if (m.overflow > 2) fail(`${view} overflows horizontally at ${w}px by ${m.overflow}px`);
      if (mobile && view === "overview") {
        if (!m.sidebar || m.sidebar.position !== "fixed" || Math.abs(m.sidebar.bottom - h) > 2)
          fail(`mobile bottom nav not docked at 390px (${JSON.stringify(m.sidebar)})`);
      }
    }
    console.log(`layout ${w}x${h}: ok`);
  }
  // Mobile More sheet + floating Studio CTA.
  await cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await new Promise((r) => setTimeout(r, 250));
  await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
  await new Promise((r) => setTimeout(r, 500));
  const mobileNav = await evaluate(`(() => {
    const links = [...document.querySelectorAll('.sidebar .nav-link')].filter((b) => b.offsetWidth > 0).map((b) => b.innerText.trim().split(/\\s+/).join(' '));
    const cta = document.getElementById('mobileStudioCta');
    const more = document.getElementById('navMore');
    return { links, moreVisible: Boolean(more && more.offsetWidth > 0), ctaShown: Boolean(cta && !cta.hidden && getComputedStyle(cta).display !== 'none'), overflow: document.documentElement.scrollWidth - innerWidth };
  })()`);
  if (mobileNav.overflow > 2) fail(`mobile nav overflows by ${mobileNav.overflow}px`);
  if (mobileNav.links.length !== 6 || !mobileNav.moreVisible) fail(`mobile nav should show 6 items incl. More: ${JSON.stringify(mobileNav.links)}`);
  if (!mobileNav.ctaShown) fail('floating Open Studio CTA is not shown on mobile overview');
  await evaluate(`document.getElementById('navMore').click(); true`);
  const sheetOpen = await waitFor(() => evaluate(`document.getElementById('moreSheet')?.open === true`), 3000);
  if (!sheetOpen) fail('More sheet did not open from the bottom nav');
  const sheetItems = await evaluate(`[...document.querySelectorAll('#moreSheet .more-item')].map((b) => b.dataset.view || b.dataset.moreAction || b.dataset.uxAction)`);
  if (!sheetItems.includes('operations') || !sheetItems.includes('settings')) fail(`More sheet is missing views: ${JSON.stringify(sheetItems)}`);
  await evaluate(`document.querySelector('#moreSheet [data-view="settings"]').click(); true`);
  const settingsViaSheet = await waitFor(() => evaluate(`document.querySelector('[data-page="settings"]').hidden === false && document.getElementById('moreSheet').open === false && document.getElementById('navMore').getAttribute('aria-current') === 'page'`), 4000);
  if (!settingsViaSheet) fail('More sheet did not navigate to Settings and mark More current');
  await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
  await new Promise((r) => setTimeout(r, 450));
  await evaluate(`document.getElementById('mobileStudioCta').click(); true`);
  const studioViaCta = await waitFor(() => evaluate(`document.querySelector('[data-page="studio"]').hidden === false && document.getElementById('mobileStudioCta').hidden === true`), 4000);
  if (!studioViaCta) fail('floating CTA did not open Studio and hide itself');
  await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
  await new Promise((r) => setTimeout(r, 300));
  await cdp("Emulation.clearDeviceMetricsOverride");

  // ---- Accessibility sanity: no duplicate ids, no unnamed visible buttons.
  const a11y = await evaluate(`(() => {
    const buttons = [...document.querySelectorAll('button')]
      .filter((b) => b.offsetParent !== null && !(b.innerText || '').trim() && !b.getAttribute('aria-label') && !b.getAttribute('title'))
      .map((b) => b.outerHTML.slice(0, 90));
    const ids = [...document.querySelectorAll('[id]')].map((e) => e.id);
    const dup = [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))];
    return { buttons, dup };
  })()`);
  if (a11y.dup.length) fail(`duplicate ids: ${a11y.dup.join(", ")}`);
  if (a11y.buttons.length) fail(`buttons without an accessible name: ${a11y.buttons.join(" | ")}`);

  // ---- axe-core audit (vendored under tests/vendor, MPL-2.0; never shipped in frontend).
  // Serious/critical WCAG 2 A/AA violations fail the smoke. Moderates are reported only.
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await new Promise((r) => setTimeout(r, 300));
  // Audit the settled UI: disable animations/transitions while axe runs so a mid-flight
  // opacity/transform cannot be mistaken for a real colour-contrast problem.
  await evaluate(`document.documentElement.dataset.motion = 'reduce'; true`);
  await new Promise((r) => setTimeout(r, 250));
  const here = path.dirname(fileURLToPath(import.meta.url));
  const axeSource = fs.readFileSync(path.join(here, "vendor", "axe.min.js"), "utf8");
  await evaluate(axeSource + "; true");
  const axeRun = async (label) => {
    const raw = await evaluate(`axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa'] } }).then(r => JSON.stringify(r.violations.map(v => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }))))`);
    const violations = JSON.parse(raw);
    for (const v of violations) {
      if (v.impact === "serious" || v.impact === "critical")
        fail(`axe [${v.impact}] ${v.id} in ${label} (${v.nodes} node(s))`);
    }
    return violations;
  };
  let axeTotal = 0;
  for (const view of viewNames) {
    await evaluate(`document.querySelector('[data-view="${view}"]').click(); true`);
    await new Promise((r) => setTimeout(r, 420));
    axeTotal += (await axeRun(view)).length;
  }
  console.log(`axe: ${axeTotal} violation type(s) across ${viewNames.length} views`);

  // Overlay states: help dialog, command palette, job drawer.
  await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
  await new Promise((r) => setTimeout(r, 450));
  await evaluate(`document.getElementById('helpOpen').click(); true`);
  await new Promise((r) => setTimeout(r, 350));
  axeTotal += (await axeRun("help dialog")).length;
  await evaluate(`document.getElementById('helpClose').click(); true`);
  await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'k', ctrlKey:true, bubbles:true})); true`);
  await new Promise((r) => setTimeout(r, 350));
  axeTotal += (await axeRun("command palette")).length;
  await evaluate(`document.getElementById('commandPalette').close(); true`);
  await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
  await new Promise((r) => setTimeout(r, 500));
  await evaluate(`document.querySelector('#jobsTable tr.job-row[data-job-id]')?.click(); true`);
  await new Promise((r) => setTimeout(r, 900));
  axeTotal += (await axeRun("job drawer")).length;
  await evaluate(`document.getElementById('jobDrawerClose')?.click(); true`);
  await evaluate(`document.documentElement.dataset.motion = 'system'; true`);
  console.log(`axe: ${axeTotal} violation type(s) including overlays`);

  // ---- Layout hygiene: no overlapping chips/pills/buttons, and STATUS stacks keep real
  // vertical gaps (regression guard for the cramped Jobs status column).
  await evaluate(`document.documentElement.dataset.motion = 'reduce'; true`);
  const OVERLAP_CHECK = `(() => {
    const sels = '.pill, .chip, .effort-badge, .small-action, .btn, .queue-reason, .palette-item, .live-badge, .palette-trigger, .top-badge';
    const openDialog = document.querySelector('dialog[open]');
    const scope = openDialog || document;
    const els = [...scope.querySelectorAll(sels)].filter((el) => {
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return false;
      if (getComputedStyle(el).visibility === 'hidden' || getComputedStyle(el).display === 'none') return false;
      if (el.closest('details:not([open])')) return false;
      if (el.closest('dialog:not([open])')) return false;
      if (el.closest('.tour-card')) return false;
      const style = getComputedStyle(el);
      if (style.pointerEvents === 'none' && style.position === 'absolute') return false;
      return true;
    });
    const bad = [];
    for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
      const a = els[i], b = els[j];
      if (a.contains(b) || b.contains(a)) continue;
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
      const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
      if (ox > 1.5 && oy > 1.5) {
        bad.push({
          a: (a.className || a.tagName) + ' [' + (a.innerText || '').trim().slice(0, 22) + ']',
          b: (b.className || b.tagName) + ' [' + (b.innerText || '').trim().slice(0, 22) + ']',
          ox: Math.round(ox), oy: Math.round(oy),
        });
      }
    }
    const tight = [];
    for (const st of document.querySelectorAll('.status-stack')) {
      const kids = [...st.children].map((k) => ({ r: k.getBoundingClientRect(), t: (k.innerText || '').trim().slice(0, 26) })).filter((x) => x.r.width > 0 && x.r.height > 0);
      for (let i = 1; i < kids.length; i++) {
        const gap = kids[i].r.top - kids[i - 1].r.bottom;
        if (gap < 3) tight.push({ gap: +gap.toFixed(1), row: st.innerText.replace(/\\s+/g, ' ').slice(0, 46) });
      }
    }
    return { checked: els.length, bad: bad.slice(0, 6), tight: tight.slice(0, 4) };
  })()`;
  const auditOverlap = async (label) => {
    const res = await evaluate(OVERLAP_CHECK);
    if (res.bad.length)
      fail(`overlapping chips/buttons in ${label}: ${JSON.stringify(res.bad)}`);
    if (res.tight.length)
      fail(`cramped status stack in ${label}: ${JSON.stringify(res.tight)}`);
    return res.checked;
  };
  let overlapChecked = 0;
  for (const view of viewNames) {
    await evaluate(`document.querySelector('[data-view="${view}"]').click(); true`);
    await new Promise((r) => setTimeout(r, 350));
    overlapChecked += await auditOverlap(`desktop ${view}`);
  }
  await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
  await new Promise((r) => setTimeout(r, 450));
  await evaluate(`document.querySelector('#jobsTable tr.job-row[data-job-id]')?.click(); true`);
  await new Promise((r) => setTimeout(r, 900));
  await auditOverlap('desktop job drawer');
  await evaluate(`(() => { const b = document.getElementById('jobDrawerBody'); if (b) b.scrollTop = 520; return true; })()`);
  await new Promise((r) => setTimeout(r, 350));
  await auditOverlap('desktop job drawer scrolled');
  await evaluate(`document.getElementById('jobDrawerClose')?.click(); true`);
  await new Promise((r) => setTimeout(r, 250));
  await evaluate(`document.querySelector('[data-view="overview"]').click(); true`);
  await new Promise((r) => setTimeout(r, 350));
  await evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', {key:'k', ctrlKey:true, bubbles:true})); true`);
  await new Promise((r) => setTimeout(r, 400));
  await auditOverlap('command palette');
  await evaluate(`document.getElementById('commandPalette').close(); true`);
  await new Promise((r) => setTimeout(r, 200));
  await evaluate(`document.getElementById('helpOpen').click(); true`);
  await new Promise((r) => setTimeout(r, 400));
  await auditOverlap('help dialog');
  await evaluate(`document.getElementById('helpClose').click(); true`);
  await new Promise((r) => setTimeout(r, 200));
  // Mobile pass
  await cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await new Promise((r) => setTimeout(r, 400));
  for (const view of ["overview", "jobs", "studio", "accounts", "gallery"]) {
    await evaluate(`document.querySelector('[data-view="${view}"]').click(); true`);
    await new Promise((r) => setTimeout(r, view === "gallery" ? 1000 : 420));
    overlapChecked += await auditOverlap(`mobile ${view}`);
  }
  await evaluate(`document.querySelector('[data-view="jobs"]').click(); true`);
  await new Promise((r) => setTimeout(r, 450));
  await evaluate(`document.querySelector('#jobsTable tr.job-row[data-job-id]')?.click(); true`);
  await new Promise((r) => setTimeout(r, 900));
  await auditOverlap('mobile job drawer');
  await evaluate(`document.getElementById('jobDrawerClose')?.click(); true`);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await evaluate(`document.documentElement.dataset.motion = 'system'; true`);
  console.log(`overlap audit: ${overlapChecked} badges/buttons checked, 0 overlaps`);

  if (exceptions.length) fail(`uncaught exceptions: ${exceptions.join(" | ")}`);
  if (failures.length) {
    console.error(`${failures.length} browser smoke failure(s)`);
    process.exitCode = 1;
  } else {
    console.log("browser smoke OK: all views painted, reference chip works, zero exceptions");
  }
}

try {
  await main();
} catch (error) {
  console.error("browser smoke crashed:", error.message);
  process.exitCode = 1;
} finally {
  try {
    ws?.close();
  } catch {}
  chrome?.kill("SIGKILL");
  await new Promise((resolve) => setTimeout(resolve, 150));
}
