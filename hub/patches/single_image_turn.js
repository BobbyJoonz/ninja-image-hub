// ninja:single-image-turn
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
