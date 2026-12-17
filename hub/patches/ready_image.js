// ninja:ready-image
function probeReadyGeneratedImage(previous) {
  const known = Array.isArray(previous) ? previous : [];
  const visible = element => !!(element && element.getClientRects &&
    element.getClientRects().length && getComputedStyle(element).visibility === 'visible');
  const textOf = element => String(
    (element && (element.innerText || element.textContent)) ||
    (element && element.getAttribute ? element.getAttribute('aria-label') : '') || ''
  ).replace(/\s+/g, ' ').trim();
  // Any visible generation signal means the card is not final yet. `button[aria-label="Stop"]`
  // is the current Chat UI label; the older labels are kept for compatibility. A visible
  // progressbar and the loading game-board also mean the turn is still streaming.
  const unfinished = [
    '[data-testid="image-gen-loading-game-board"]',
    '[data-testid="stop-button"]',
    '[role="progressbar"]',
    'button[aria-label="Stop generating"]',
    'button[aria-label="Stop"]',
    'button[aria-label="Остановить"]',
  ].join(', ');
  if ([...document.querySelectorAll(unfinished)].some(visible)) return null;
  if ([...document.querySelectorAll('[role="alert"]')].some(el =>
    visible(el) && /generation failed|content polic|guardrails/i.test(el.innerText || '')
  )) return null;
  // ChatGPT's A/B variant chooser shows small previews plus "Image N is better" buttons
  // before rendering the chosen variant at full size. A preview must never satisfy the
  // fast path: return null so the legacy wait handles the chooser first.
  const chooserControls = [...document.querySelectorAll('button, label, [role="button"], [role="radio"]')];
  if (chooserControls.some(el => visible(el) &&
    /image\s+\d+\s+is\s+better|\d+\s+изображение\s+лучше|изображение\s+\d+\s+лучше|which\s+image\s+is\s+better/i.test(textOf(el))
  )) return null;
  const cards = '[data-testid="generated-image-preview"] img, [data-testid="generated-image-gallery"] img';
  const images = [...document.querySelectorAll(cards)];
  // A small preview (<= 512px, e.g. an A/B thumbnail) is not deliverable; only a
  // full-size completed candidate qualifies. Anything uncertain returns null.
  const image = images.reverse().find(el => visible(el) && el.clientWidth > 200 &&
    el.complete && el.naturalWidth >= 768 && el.naturalHeight >= 768 &&
    el.naturalWidth * el.naturalHeight <= 16_000_000 && el.src && !known.includes(el.src));
  if (!image) return null;
  return {src: image.src, width: image.naturalWidth, height: image.naturalHeight};
}

async function waitForReadyGeneratedImage(page, {previous, prompt, deadline}) {
  let last = null;
  let since = 0;
  while (performance.now()<deadline) {
    const sample = await page.evaluate(probeReadyGeneratedImage,previous);
    if (sample && last && sample.src===last.src && sample.width===last.width && sample.height===last.height) {
      if (performance.now()-since>=850) {
        // Re-probe immediately before extraction: an A/B chooser or a new stop/loading
        // signal can appear during the stability window and must fall back to the legacy
        // path instead of extracting a preview.
        const confirmed = await page.evaluate(probeReadyGeneratedImage,previous).catch(() => null);
        if (!confirmed || confirmed.src!==sample.src || confirmed.width!==sample.width ||
            confirmed.height!==sample.height) {
          last = confirmed;
          since = performance.now();
        } else {
          const result = await page.evaluate(canvasExtractInPage,{
            targetId:null,prevSrcs:previous,requireAssistant:true,hubPrompt:prompt,
          });
          if (!result?.error && result?.b64 && result.src===sample.src) {
            return {url:result.src,b64_json:result.b64,contentType:result.contentType};
          }
          return null;
        }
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
