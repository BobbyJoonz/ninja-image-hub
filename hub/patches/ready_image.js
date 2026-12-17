// ninja:ready-image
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
