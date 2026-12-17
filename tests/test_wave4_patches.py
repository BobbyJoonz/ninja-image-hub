"""Wave-4 gateway patch tests: hub gallery scrolling/first-image matching and the
conservative ready-image fast-path probe.

All JS checks run against a temp copy of the vendored gateway; the real vendor/
directory is never modified. New behavior is verified with Node fixtures that supply a
fake page and DOM (the gateway runs in Node + Playwright, so the JS must not need a
real browser for these invariants).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

from hub import gateway_patches as patches

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "gpt-web-gateway"
NODE = shutil.which("node")


def _fresh_worker(tmp_path):
    if not NODE or not (VENDOR / "src" / "chatgpt.js").is_file():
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


def _replace_block(source, marker, next_function, block):
    begin = source.index(marker)
    end = source.index(next_function, begin)
    return source[:begin] + block.rstrip() + "\n\n" + source[end:]


# The v1 (wave-1) single-image-turn asset: exact-src lookup and raw-coordinate clicks.
LEGACY_SINGLE_IMAGE_TURN_JS = r"""// ninja:single-image-turn
function startHubImageProgress(page, jobId, previousLoading) {
  if (!/^[a-f0-9-]{36}$/.test(jobId || '')) return () => {};
  const localPath = require('node:path');
  const directory = localPath.resolve(__dirname, '..', 'runtime-progress');
  const filename = localPath.join(directory, jobId + '.json');
  let pending = false;
  let last = -1;
  let stopped = false;
  const timer = setInterval(async () => {
    if (pending) return;
    pending = true;
    try {
      const value = await page.evaluate((previous) => {
        const boards = [...document.querySelectorAll('[data-testid="image-gen-loading-game-board"]')];
        const board = boards.length > previous ? boards.at(-1) : null;
        for (let node = board, depth = 0; node && depth < 6; node = node.parentElement, depth++) {
          const text = node.innerText || '';
          if (text.length > 350) break;
          const progress = node.querySelector('[role="progressbar"][aria-valuenow]');
          const aria = progress && progress.getAttribute('aria-valuenow');
          const match = text.match(/(?:^|\s)(\d{1,3})\s*%(?=$|\s)/);
          const raw = aria || (match && match[1]);
          if (raw && Number.isInteger(Number(raw)) && +raw >= 0 && +raw <= 100) return +raw;
        }
        return null;
      }, previousLoading);
      if (stopped || value === null || value <= last) return;
      fs.mkdirSync(directory, {recursive:true, mode:0o700});
      fs.writeFileSync(filename + '.tmp', JSON.stringify({percent:value}), {mode:0o600});
      fs.renameSync(filename + '.tmp', filename);
      last = value;
    } catch {} finally { pending = false; }
  }, 2200);
  timer.unref?.();
  return () => { stopped = true; clearInterval(timer); };
}

async function collectHubGallery(page, expected, baseline, first) {
  if (expected < 2) return [first];
  const slots = await page.evaluate(({src,wanted}) => {
    const img=[...document.querySelectorAll('img')].find(candidate => candidate.src===src && candidate.clientWidth>200);
    if (!img) return [];
    const bounds=img.getBoundingClientRect();
    let closest=null;
    for (let group=img.parentElement,depth=0; group && depth<8 && !['MAIN','BODY','HTML'].includes(group.tagName);
      group=group.parentElement,depth++) {
      const thumbnails=[];
      const targets=new Set();
      const controls=group.querySelectorAll('img, button, [role="button"], [role="tab"], [data-testid*="thumbnail"]');
      for (const element of controls) {
        if (element===img || element.contains(img)) continue;
        const target=element.closest('button,[role="button"],[role="tab"]') || element;
        if (!group.contains(target) || targets.has(target)) continue;
        const box=target.getBoundingClientRect();
        if (box.width<32 || box.height<32 || box.width>160 || box.height>160) continue;
        const adjacent=(box.left>=bounds.right-2 && box.left<=bounds.right+160 && box.top<bounds.bottom &&
                        box.bottom>=bounds.top) ||
                       (box.top>=bounds.bottom-2 && box.top<=bounds.bottom+90 && box.left<bounds.right);
        if (!adjacent) continue;
        const visual=target.matches('img,[data-testid*="thumbnail"]') || target.querySelector('img,picture,canvas') ||
          getComputedStyle(target).backgroundImage.startsWith('url(');
        if (!visual) continue;
        const point={x:box.left+box.width/2,y:box.top+box.height/2};
        if (thumbnails.some(old => Math.hypot(old.x-point.x,old.y-point.y)<18)) continue;
        targets.add(target);
        thumbnails.push(point);
      }
      if (thumbnails.length<2) continue;
      if (!closest || thumbnails.length>closest.thumbnails.length) closest={group,thumbnails};
      if (thumbnails.length>=wanted) break;
    }
    if (!closest) return [];
    closest.group.setAttribute('data-ninja-current-gallery','true');
    return closest.thumbnails.sort((a,b)=>a.y-b.y || a.x-b.x).slice(0,wanted);
  },{src:first.url,wanted:expected}).catch(() => []);
  if (!slots.length) return [first];
  const results = [];
  const seen = new Set();
  const digest = value => require('node:crypto').createHash('sha256').update(value).digest('hex');
  const capture = async (known) => page.evaluate(previous => {
    const selector = '[data-ninja-current-gallery="true"]';
    const gallery = [...document.querySelectorAll(selector)].reverse().find(group =>
      [...group.querySelectorAll('img')].some(img => img.naturalWidth >= 512 && !previous.includes(img.src)));
    if (!gallery) return null;
    const img = [...gallery.querySelectorAll('img')]
      .filter(item => item.clientWidth>200 && item.naturalWidth>=512 && item.naturalHeight>=512 &&
                      item.complete && !previous.includes(item.src))
      .sort((a,b) => b.clientWidth - a.clientWidth)[0];
    if (!img) return null;
    try {
      const canvas = document.createElement('canvas');
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      if (canvas.width * canvas.height > 16_000_000) return null;
      canvas.getContext('2d').drawImage(img,0,0);
      return {b64_json:canvas.toDataURL('image/png').split(',')[1],contentType:'image/png'};
    } catch { return null; }
  }, known);
  const add = item => {
    if (!item?.b64_json || item.b64_json.length > 28_000_000) return;
    const hash = digest(item.b64_json);
    if (seen.has(hash)) return;
    seen.add(hash);
    results.push(item);
  };
  add(await capture(baseline) || first);
  for (const {x,y} of slots) {
    if (results.length>=expected) break;
    try { await page.mouse.click(x,y); } catch { continue; }
    for (let attempt=0; attempt<8; attempt++) {
      const previous = results.length;
      add(await capture(baseline));
      if (results.length>previous) break;
      await page.waitForTimeout(450).catch(() => {});
    }
  }
  if (!results.length) add(first);
  console.log(`[hub-gallery] requested=${expected} thumbnail_slots=${slots.length} distinct_images=${results.length}`);
  return results;
}
"""

# The v1 ready-image asset: naturalWidth >= 512 and no A/B chooser check.
LEGACY_READY_IMAGE_JS = r"""// ninja:ready-image
function probeReadyGeneratedImage(previous) {
  const visible = element => !!(element.getClientRects().length && getComputedStyle(element).visibility === 'visible');
  const unfinished = [
    '[data-testid="image-gen-loading-game-board"]', '[data-testid="stop-button"]',
    'button[aria-label="Stop generating"]', 'button[aria-label="Остановить"]',
  ].join(',');
  if ([...document.querySelectorAll(unfinished)].some(visible)) return null;
  if ([...document.querySelectorAll('[role="alert"]')].some(el =>
    visible(el) && /generation failed|content polic|guardrails/i.test(el.innerText || '')
  )) return null;
  const cards = '[data-testid="generated-image-preview"] img, [data-testid="generated-image-gallery"] img';
  const images = [...document.querySelectorAll(cards)];
  const image = images.reverse().find(el => visible(el) && el.clientWidth>200 &&
    el.complete && el.naturalWidth>=512 && el.naturalHeight>=512 &&
    el.naturalWidth*el.naturalHeight<=16_000_000 && el.src && !previous.includes(el.src));
  if (!image) return null;
  return {src:image.src,width:image.naturalWidth,height:image.naturalHeight};
}

async function waitForReadyGeneratedImage(page, {previous, prompt, deadline}) {
  let last = null;
  let since = 0;
  while (performance.now()<deadline) {
    const sample = await page.evaluate(probeReadyGeneratedImage,previous);
    if (sample && last && sample.src===last.src && sample.width===last.width && sample.height===last.height) {
      if (performance.now()-since>=850) {
        const result = await page.evaluate(canvasExtractInPage,{
          targetId:null,prevSrcs:previous,requireAssistant:true,hubPrompt:prompt,
        });
        if (!result?.error && result?.b64 && result.src===sample.src) {
          return {url:result.src,b64_json:result.b64,contentType:result.contentType};
        }
        return null;
      }
    } else {
      last = sample;
      since = performance.now();
    }
    const remaining = deadline-performance.now();
    if (remaining>0) await page.waitForTimeout(Math.min(350,remaining));
  }
  return null;
}
"""


def test_wave4_patches_install_cleanly_and_pass_node_check(tmp_path):
    worker = _fresh_worker(tmp_path)
    assert patches.PATCH_MARKERS["single_image_turn"] == "ninja:single-image-turn"
    assert patches.PATCH_MARKERS["ready_image"] == "ninja:ready-image"
    applied = patches.apply_worker_patches(worker)
    assert "_patch_single_image_turn" in applied
    assert "_patch_ready_image" in applied

    chatgpt_path = worker / "src" / "chatgpt.js"
    chatgpt = chatgpt_path.read_text(encoding="utf-8")
    # Gallery collection must scroll first and tolerate a download-url first result.
    assert "scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'})" in chatgpt
    assert "firstSrc" in chatgpt
    assert "const firstAdded = add(first);" in chatgpt
    assert "find(candidate => candidate.src===src" not in chatgpt
    assert "page.mouse.click(x,y)" not in chatgpt
    # Ready-image probe must be conservative.
    assert "el.naturalWidth >= 768 && el.naturalHeight >= 768" in chatgpt
    assert "el.naturalWidth>=512 && el.naturalHeight>=512" not in chatgpt
    assert r"image\s+\d+\s+is\s+better" in chatgpt
    assert 'button[aria-label="Stop"]' in chatgpt
    assert "chooserControls" in chatgpt
    assert "const confirmed = await page.evaluate(probeReadyGeneratedImage,previous)" in chatgpt

    for js in sorted((worker / "src").rglob("*.js")):
        _node_check(js)

    # A second apply is a no-op for both patches (idempotent).
    assert patches._patch_single_image_turn(worker) is False
    assert patches._patch_ready_image(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == chatgpt


def test_wave4_patches_upgrade_legacy_assets_and_stay_idempotent(tmp_path):
    baseline = _fresh_worker(tmp_path / "baseline")
    patches.apply_worker_patches(baseline)
    expected = (baseline / "src" / "chatgpt.js").read_text(encoding="utf-8")

    worker = _fresh_worker(tmp_path / "upgrade")
    patches.apply_worker_patches(worker)
    chatgpt_path = worker / "src" / "chatgpt.js"

    legacy = _replace_block(
        expected, "// ninja:single-image-turn", "async function generateImage(",
        LEGACY_SINGLE_IMAGE_TURN_JS,
    )
    legacy = _replace_block(
        legacy, "// ninja:ready-image", "async function waitAndExtractImage(",
        LEGACY_READY_IMAGE_JS,
    )
    assert "find(candidate => candidate.src===src" in legacy
    assert "el.naturalWidth>=512" in legacy
    chatgpt_path.write_text(legacy, encoding="utf-8")

    applied = patches.apply_worker_patches(worker)
    assert "_patch_single_image_turn" in applied
    assert "_patch_ready_image" in applied
    upgraded = chatgpt_path.read_text(encoding="utf-8")
    assert upgraded == expected
    assert "scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'})" in upgraded
    assert "el.naturalWidth >= 768" in upgraded
    assert "find(candidate => candidate.src===src" not in upgraded
    assert "el.naturalWidth>=512" not in upgraded
    _node_check(chatgpt_path)
    assert patches._patch_single_image_turn(worker) is False
    assert patches._patch_ready_image(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == upgraded


def test_ready_image_patch_fails_open_on_unknown_upstream(tmp_path):
    worker = _fresh_worker(tmp_path)
    chatgpt_path = worker / "src" / "chatgpt.js"
    pristine = chatgpt_path.read_text(encoding="utf-8")
    # No single-image-turn marker yet: the ready-image patch must not touch the file.
    assert patches._patch_ready_image(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == pristine

    patches.apply_worker_patches(worker)
    patched = chatgpt_path.read_text(encoding="utf-8")
    changed = patched.replace(
        "async function waitAndExtractImage(", "async function waitAndExtractImageV2(", 1
    )
    assert changed != patched
    chatgpt_path.write_text(changed, encoding="utf-8")
    assert patches._patch_ready_image(worker) is False
    assert chatgpt_path.read_text(encoding="utf-8") == changed


READY_PROBE_FIXTURE = r"""
const assert = require('node:assert/strict');
const make = (overrides = {}) => ({
  getClientRects: () => [1],
  innerText: '',
  textContent: '',
  getAttribute: () => null,
  clientWidth: 420,
  complete: true,
  naturalWidth: 1024,
  naturalHeight: 1024,
  src: 'blob:full',
  ...overrides,
});
const state = { unfinished: [], alerts: [], chooser: [], cards: [] };
global.getComputedStyle = () => ({ visibility: 'visible' });
global.document = {
  querySelectorAll(selector) {
    if (selector.includes('stop-button') || selector.includes('game-board') ||
        selector.includes('progressbar') || selector.includes('Остановить')) return state.unfinished;
    if (selector === '[role="alert"]') return state.alerts;
    if (selector.includes('role="radio"') || selector.includes('label')) return state.chooser;
    if (selector.includes('generated-image-preview')) return state.cards;
    return [];
  },
};
const full = make({ src: 'blob:full' });
const expectedFull = { src: 'blob:full', width: 1024, height: 1024 };
state.cards = [full];
assert.deepEqual(probeReadyGeneratedImage([]), expectedFull);
assert.equal(probeReadyGeneratedImage(['blob:full']), null);

// Visible unfinished indicators block the fast path; a hidden inactive-workspace one does not.
state.unfinished = [make()];
assert.equal(probeReadyGeneratedImage([]), null, 'visible stop/loading indicator must block');
state.unfinished = [make({ getClientRects: () => [] })];
assert.deepEqual(probeReadyGeneratedImage([]), expectedFull, 'hidden stop indicator must not block');
state.unfinished = [];

// Preview candidates (512px edge, short edge, tiny rendered box) are rejected.
state.cards = [make({ naturalWidth: 512, naturalHeight: 512 })];
assert.equal(probeReadyGeneratedImage([]), null, '512px preview must be rejected');
state.cards = [make({ naturalWidth: 1024, naturalHeight: 512 })];
assert.equal(probeReadyGeneratedImage([]), null, '512px short edge must be rejected');
state.cards = [make({ clientWidth: 180 })];
assert.equal(probeReadyGeneratedImage([]), null, 'tiny rendered candidate must be rejected');
state.cards = [full];

// Any visible A/B variant chooser blocks the fast path (English, Russian, aria-label).
state.chooser = [make({ innerText: 'Image 1 is better' })];
assert.equal(probeReadyGeneratedImage([]), null, 'English A/B chooser must block');
state.chooser = [make({ innerText: '2 изображение лучше' })];
assert.equal(probeReadyGeneratedImage([]), null, 'Russian A/B chooser must block');
state.chooser = [make({ getAttribute: name => (name === 'aria-label' ? 'Image 2 is better' : null) })];
assert.equal(probeReadyGeneratedImage([]), null, 'aria-label A/B chooser must block');
state.chooser = [make({ innerText: 'Something else' })];
assert.deepEqual(probeReadyGeneratedImage([]), expectedFull, 'unrelated button text must not block');
state.chooser = [make({ innerText: 'Image 1 is better', getClientRects: () => [] })];
assert.deepEqual(probeReadyGeneratedImage([]), expectedFull, 'hidden A/B chooser must not block');
state.chooser = [];

// Alert text still blocks, as before.
state.alerts = [make({ innerText: 'Image generation failed' })];
assert.equal(probeReadyGeneratedImage([]), null);
state.alerts = [];

let now = 0;
Object.defineProperty(global, 'performance', { value: { now: () => now } });
let canvasCalls = 0;
let exportedSrc = 'blob:full';
let lastArgs = null;
function canvasExtractInPage(args) {
  canvasCalls += 1;
  lastArgs = args;
  return { src: exportedSrc, b64: 'b64-ready', contentType: 'image/png' };
}
const page = {
  evaluate: async (fn, arg) => fn(arg),
  waitForTimeout: async ms => { now += ms; },
};

(async () => {
  // Stable full-size candidate becomes the ready result.
  state.cards = [full];
  state.unfinished = [];
  state.alerts = [];
  state.chooser = [];
  now = 0;
  canvasCalls = 0;
  exportedSrc = 'blob:full';
  const ready = await waitForReadyGeneratedImage(page, {
    previous: [], prompt: 'current request', deadline: 2400,
  });
  assert.deepEqual(ready, { url: 'blob:full', b64_json: 'b64-ready', contentType: 'image/png' });
  assert.equal(canvasCalls, 1);
  assert.equal(lastArgs.requireAssistant, true);
  assert.equal(lastArgs.hubPrompt, 'current request');

  // A/B chooser appearing while the candidate is settling must fall back (no early result).
  state.cards = [full];
  state.unfinished = [];
  state.chooser = [];
  now = 0;
  canvasCalls = 0;
  let armed = false;
  page.waitForTimeout = async ms => {
    now += ms;
    if (!armed && now >= 700) {
      armed = true;
      state.chooser = [make({ innerText: 'Image 1 is better' })];
    }
  };
  assert.equal(await waitForReadyGeneratedImage(page, {
    previous: [], prompt: 'current request', deadline: 2000,
  }), null);
  assert.equal(canvasCalls, 0, 'must not extract while the A/B chooser is visible');

  // A/B chooser appearing between the stable sample and the re-probe is caught too.
  state.cards = [full];
  state.chooser = [];
  now = 0;
  canvasCalls = 0;
  let probes = 0;
  const racingPage = {
    evaluate: async (fn, arg) => {
      const value = fn(arg);
      if (fn.name === 'probeReadyGeneratedImage') {
        probes += 1;
        if (probes === 4) state.chooser = [make({ innerText: 'Image 1 is better' })];
      }
      return value;
    },
    waitForTimeout: async ms => { now += ms; },
  };
  assert.equal(await waitForReadyGeneratedImage(racingPage, {
    previous: [], prompt: 'current request', deadline: 2000,
  }), null);
  assert.equal(canvasCalls, 0, 'the re-probe must stop extraction when the chooser appears');

  // A visible stop button throughout the wait keeps the fast path off.
  state.cards = [full];
  state.unfinished = [make()];
  state.chooser = [];
  now = 0;
  canvasCalls = 0;
  page.waitForTimeout = async ms => { now += ms; };
  assert.equal(await waitForReadyGeneratedImage(page, {
    previous: [], prompt: 'current request', deadline: 900,
  }), null);
  assert.equal(canvasCalls, 0);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def test_ready_image_probe_is_conservative_against_unfinished_tiny_and_ab(tmp_path):
    worker = _fresh_worker(tmp_path)
    patches.apply_worker_patches(worker)
    chatgpt_path = worker / "src" / "chatgpt.js"
    source = chatgpt_path.read_text(encoding="utf-8")
    probe_start = source.index("function probeReadyGeneratedImage(")
    wait_start = source.index("async function waitForReadyGeneratedImage(", probe_start)
    wait_end = source.index("async function waitAndExtractImage(", wait_start)
    script = source[probe_start:wait_start] + "\n" + source[wait_start:wait_end] + READY_PROBE_FIXTURE
    _run_node(script)


HUB_GALLERY_FIXTURE = r"""
const assert = require('node:assert/strict');
const VIEWPORT = 800;
let state = { scrollY: 0, clicks: [], hits: [], scrolls: [], misses: [] };

function parseAttrs(selector) {
  const attrs = selector.match(/\[[^\]]+\]/g) || [];
  if (attrs.join('') !== selector) return null;
  return attrs.map(raw => {
    const m = raw.match(/^\[([^\]=*$^]+)(?:(\*|\$|\^|=)(?:"([^"]*)"|'([^']*)'|([^\]]*)))?\]$/);
    if (!m) return null;
    return { name: m[1], op: m[2] || '', wanted: m[3] ?? m[4] ?? m[5] };
  });
}
function attrMatch(element, selector) {
  const wanted = parseAttrs(selector);
  if (!wanted) return false;
  for (const attr of wanted) {
    const actual = element.getAttribute(attr.name);
    if (!attr.op) { if (actual === null) return false; continue; }
    if (actual === null) return false;
    if (attr.op === '=' && actual !== attr.wanted) return false;
    if (attr.op === '*' && !actual.includes(attr.wanted)) return false;
    if (attr.op === '$' && !actual.endsWith(attr.wanted)) return false;
    if (attr.op === '^' && !actual.startsWith(attr.wanted)) return false;
  }
  return true;
}
function simpleMatches(element, selector) {
  let rest = selector.trim();
  if (!rest) return false;
  if (rest === '*') return true;
  const tagMatch = rest.match(/^[a-zA-Z][a-zA-Z0-9-]*/);
  if (tagMatch) {
    if (element.tag !== tagMatch[0].toLowerCase()) return false;
    rest = rest.slice(tagMatch[0].length);
  }
  return rest ? attrMatch(element, rest) : true;
}
function matches(element, selector) {
  return selector.split(',').some(part => {
    const bits = part.trim().split(/\s+/);
    if (bits.length === 1) return simpleMatches(element, bits[0]);
    if (!simpleMatches(element, bits[bits.length - 1])) return false;
    let ancestor = element.parentElement;
    for (let i = bits.length - 2; i >= 0; i--) {
      while (ancestor && !simpleMatches(ancestor, bits[i])) ancestor = ancestor.parentElement;
      if (!ancestor) return false;
      ancestor = ancestor.parentElement;
    }
    return true;
  });
}
function descendants(element) {
  const found = [];
  for (const child of element.children) {
    found.push(child);
    found.push(...descendants(child));
  }
  return found;
}
function makeElement(tag, props = {}) {
  const el = {
    tag: tag.toLowerCase(),
    tagName: tag.toUpperCase(),
    parentElement: null,
    children: [],
    attrs: {},
    clientWidth: 0,
    complete: true,
    naturalWidth: 0,
    naturalHeight: 0,
    src: '',
    currentSrc: '',
    innerText: '',
    ...props,
  };
  el.setAttribute = (name, value) => { el.attrs[name] = String(value); };
  el.getAttribute = name => (Object.prototype.hasOwnProperty.call(el.attrs, name) ? el.attrs[name] : null);
  el.removeAttribute = name => { delete el.attrs[name]; };
  el.appendChild = child => { child.parentElement = el; el.children.push(child); return child; };
  el.contains = node => { for (let cur = node; cur; cur = cur.parentElement) if (cur === el) return true; return false; };
  el.matches = selector => matches(el, selector);
  el.closest = selector => { for (let cur = el; cur; cur = cur.parentElement) if (matches(cur, selector)) return cur; return null; };
  el.querySelectorAll = selector => descendants(el).filter(node => matches(node, selector));
  el.querySelector = selector => descendants(el).find(node => matches(node, selector)) || null;
  el.getBoundingClientRect = () => {
    const layout = el.layout || { left: 0, top: 0, width: 0, height: 0 };
    const top = layout.top - state.scrollY;
    return { left: layout.left, top, right: layout.left + layout.width, bottom: top + layout.height, width: layout.width, height: layout.height };
  };
  el.scrollIntoView = options => {
    state.scrolls.push({ element: el, options });
    const layout = el.layout || { top: 0, height: 0 };
    state.scrollY = Math.max(0, layout.top + layout.height / 2 - VIEWPORT / 2);
  };
  return el;
}
function buildScenario() {
  state = { scrollY: 0, clicks: [], hits: [], scrolls: [], misses: [] };
  const root = makeElement('body');
  const wrapper = makeElement('div');
  const mainWrap = makeElement('div');
  const mainImg = makeElement('img', {
    src: 'https://cdn.example/first.png',
    currentSrc: 'https://cdn.example/first.png',
    clientWidth: 600,
    complete: true,
    naturalWidth: 1024,
    naturalHeight: 1024,
    layout: { left: 100, top: 150, width: 600, height: 650 },
  });
  mainWrap.appendChild(mainImg);
  const strip = makeElement('div');
  const fullSrcs = [
    'https://cdn.example/first.png',
    'https://cdn.example/img-1.png',
    'https://cdn.example/img-2.png',
    'https://cdn.example/img-3.png',
  ];
  const buttons = [];
  for (let i = 0; i < fullSrcs.length; i++) {
    const button = makeElement('button', {
      layout: { left: 100 + i * 120, top: 820, width: 90, height: 90 },
      fullSrc: fullSrcs[i],
    });
    const thumb = makeElement('img', {
      src: fullSrcs[i] + '?thumb=1',
      currentSrc: fullSrcs[i] + '?thumb=1',
      clientWidth: 90,
      complete: true,
      naturalWidth: 256,
      naturalHeight: 256,
      layout: { left: 100 + i * 120, top: 820, width: 90, height: 90 },
    });
    button.appendChild(thumb);
    strip.appendChild(button);
    buttons.push(button);
  }
  wrapper.appendChild(mainWrap);
  wrapper.appendChild(strip);
  root.appendChild(wrapper);
  globalThis.document = {
    querySelectorAll: selector => descendants(root).filter(node => matches(node, selector)),
    querySelector: selector => descendants(root).find(node => matches(node, selector)) || null,
    createElement: tag => {
      if (tag.toLowerCase() !== 'canvas') return makeElement(tag);
      const canvas = {
        width: 0,
        height: 0,
        getContext: () => ({ drawImage: img => { canvas._img = img; } }),
        toDataURL: () => 'data:image/png;base64,' + Buffer.from(String(canvas._img.src)).toString('base64'),
      };
      return canvas;
    },
  };
  globalThis.window = { innerHeight: VIEWPORT, innerWidth: 1280 };
  globalThis.getComputedStyle = () => ({ backgroundImage: 'none' });
  const page = {
    evaluate: async (fn, arg) => fn(arg),
    waitForTimeout: async () => {},
    mouse: {
      click: async (x, y) => {
        state.clicks.push({ x, y });
        if (x < 0 || x > 1280 || y < 0 || y > VIEWPORT) {
          state.misses.push({ x, y, reason: 'outside viewport' });
          return;
        }
        const hit = buttons.find(button => {
          const rect = button.getBoundingClientRect();
          return rect.left <= x && x <= rect.right && rect.top >= 0 && rect.bottom <= VIEWPORT &&
            rect.top <= y && y <= rect.bottom;
        });
        if (!hit) {
          state.misses.push({ x, y, reason: 'no thumbnail hit' });
          return;
        }
        state.hits.push(hit);
        mainImg.src = hit.fullSrc;
        mainImg.currentSrc = hit.fullSrc;
      },
    },
  };
  return { page, mainImg, buttons, fullSrcs };
}
const b64 = value => Buffer.from(String(value)).toString('base64');
const expectedB64 = fullSrcs => [
  ...fullSrcs.slice(1).map(src => b64(src)),
];

(async () => {
  // 1) Legacy download-button path: first.url is a download URL (matches no img src) and
  //    the thumbnail strip sits below the 800px viewport. All four images must be returned.
  {
    const { page, buttons } = buildScenario();
    const first = {
      url: 'https://chatgpt.com/backend-api/estuary/content?id=abc&download=1',
      b64_json: 'DOWNLOADED_FIRST',
      contentType: 'image/webp',
    };
    const results = await collectHubGallery(page, 4, [], first);
    assert.equal(results.length, 4, 'download-url first result must still collect all four');
    assert.equal(results[0].b64_json, 'DOWNLOADED_FIRST');
    assert.equal(results[0].contentType, 'image/webp');
    assert.deepEqual(
      results.slice(1).map(item => item.b64_json),
      expectedB64(['https://cdn.example/first.png', 'https://cdn.example/img-1.png',
        'https://cdn.example/img-2.png', 'https://cdn.example/img-3.png']),
      'distinct gallery images must be captured in slot order'
    );
    assert.equal(new Set(results.map(item => item.b64_json)).size, 4);
    assert.equal(state.scrolls.length, 4);
    assert.ok(state.scrolls.every(item => item.options.block === 'center' &&
      item.options.inline === 'center'));
    assert.equal(state.scrolls[0].element, buttons[0]);
    assert.equal(state.clicks.length, 4);
    assert.ok(state.clicks.every(point => point.y >= 0 && point.y <= VIEWPORT),
      'clicks must use post-scroll viewport coordinates');
    assert.equal(state.misses.length, 0, 'every click must land on a scrolled thumbnail');
    assert.deepEqual(state.hits, buttons);
  }

  // 2) Canvas-extraction path: first.url is the main img src; keep first.b64_json and
  //    capture the remaining distinct gallery images.
  {
    const { page, buttons } = buildScenario();
    const first = {
      url: 'https://cdn.example/first.png',
      b64_json: 'CANVAS_FIRST',
      contentType: 'image/png',
    };
    const results = await collectHubGallery(page, 4, [], first);
    assert.equal(results.length, 4);
    assert.equal(results[0].b64_json, 'CANVAS_FIRST');
    assert.deepEqual(
      results.slice(1).map(item => item.b64_json),
      expectedB64(['https://cdn.example/first.png', 'https://cdn.example/img-1.png',
        'https://cdn.example/img-2.png', 'https://cdn.example/img-3.png'])
    );
    assert.equal(state.misses.length, 0);
    assert.deepEqual(state.hits, buttons);
    assert.ok(state.clicks.every(point => point.y >= 0 && point.y <= VIEWPORT));
  }

  // 3) Fail-open: a closed page must never throw or drop the first image.
  {
    const first = { url: 'https://cdn.example/first.png', b64_json: 'ONLY', contentType: 'image/png' };
    const brokenPage = {
      evaluate: async () => { throw new Error('Target page, context or browser has been closed'); },
      mouse: { click: async () => { throw new Error('closed'); } },
      waitForTimeout: async () => {},
    };
    const results = await collectHubGallery(brokenPage, 4, [], first);
    assert.deepEqual(results, [first]);
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def test_collect_hub_gallery_scrolls_below_fold_and_handles_download_first_url(tmp_path):
    worker = _fresh_worker(tmp_path)
    patches.apply_worker_patches(worker)
    source = (worker / "src" / "chatgpt.js").read_text(encoding="utf-8")
    start = source.index("async function collectHubGallery(")
    end = source.index("async function generateImage(", start)
    script = source[start:end] + HUB_GALLERY_FIXTURE
    _run_node(script)
