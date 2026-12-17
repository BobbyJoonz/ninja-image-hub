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
  const results = [];
  const known = Array.isArray(baseline) ? baseline.slice() : [];
  try {
    // Locate the main result and its thumbnail strip. `first.url` is an img src for
    // canvas extraction, but the legacy download-button path returns download.url(),
    // which matches no <img>; fall back to the newest new large image from this turn.
    const gallery = await page.evaluate(({src, wanted, previous}) => {
      const inUserTurn = element => !!(element.closest && element.closest(
        '[data-message-author-role="user"], [data-content-search-unit-key$=":user"], [data-user-message-bubble], form'
      ));
      const usable = element => !!(element && element.src && element.clientWidth > 200 &&
        element.complete && element.naturalWidth > 200 && element.naturalHeight > 200 &&
        !inUserTurn(element));
      const all = [...document.querySelectorAll('img')];
      let img = all.find(element => usable(element) &&
        (element.src === src || element.currentSrc === src)) || null;
      if (!img) {
        img = all.filter(element => usable(element) &&
          !previous.includes(element.src) && !previous.includes(element.currentSrc || ''))
          .at(-1) || null;
      }
      if (!img) return {slots: 0, firstSrc: null};
      const firstSrc = img.src || img.currentSrc || null;
      const bounds = img.getBoundingClientRect();
      // Drop tags left by an earlier job so capture never reads a stale gallery.
      for (const stale of document.querySelectorAll(
        '[data-ninja-current-gallery="true"], [data-ninja-gallery-thumb]'
      )) {
        stale.removeAttribute('data-ninja-current-gallery');
        stale.removeAttribute('data-ninja-gallery-thumb');
      }
      let closest = null;
      for (let group = img.parentElement, depth = 0; group && depth < 8 &&
        !['MAIN', 'BODY', 'HTML'].includes(group.tagName);
        group = group.parentElement, depth++) {
        const thumbnails = [];
        const targets = new Set();
        const controls = group.querySelectorAll(
          'img, button, [role="button"], [role="tab"], [data-testid*="thumbnail"]'
        );
        for (const element of controls) {
          if (element === img || element.contains(img)) continue;
          const target = element.closest('button,[role="button"],[role="tab"]') || element;
          if (!group.contains(target) || target.contains(img) || targets.has(target)) continue;
          const box = target.getBoundingClientRect();
          if (box.width < 32 || box.height < 32 || box.width > 160 || box.height > 160) continue;
          const adjacent = (box.left >= bounds.right - 2 && box.left <= bounds.right + 160 &&
                            box.top < bounds.bottom && box.bottom >= bounds.top) ||
                           (box.top >= bounds.bottom - 2 && box.top <= bounds.bottom + 90 &&
                            box.left < bounds.right);
          if (!adjacent) continue;
          const visual = target.matches('img,[data-testid*="thumbnail"]') ||
            target.querySelector('img,picture,canvas') ||
            getComputedStyle(target).backgroundImage.startsWith('url(');
          if (!visual) continue;
          const point = {x: box.left + box.width / 2, y: box.top + box.height / 2};
          if (thumbnails.some(old => Math.hypot(old.x - point.x, old.y - point.y) < 18)) continue;
          targets.add(target);
          thumbnails.push({target, x: point.x, y: point.y});
        }
        if (thumbnails.length < 2) continue;
        if (!closest || thumbnails.length > closest.thumbnails.length) closest = {group, thumbnails};
        if (thumbnails.length >= wanted) break;
      }
      if (!closest) return {slots: 0, firstSrc};
      closest.group.setAttribute('data-ninja-current-gallery', 'true');
      const ordered = closest.thumbnails
        .sort((a, b) => a.y - b.y || a.x - b.x)
        .slice(0, wanted);
      ordered.forEach((item, index) =>
        item.target.setAttribute('data-ninja-gallery-thumb', String(index)));
      return {slots: ordered.length, firstSrc};
    }, {src: first?.url || '', wanted: expected, previous: known})
      .catch(() => ({slots: 0, firstSrc: null}));
    if (!gallery || !gallery.slots) return [first];

    const seen = new Set();
    const seenSrcs = known.slice();
    const digest = value => require('node:crypto').createHash('sha256').update(value).digest('hex');
    const add = item => {
      if (!item?.b64_json || item.b64_json.length > 28_000_000) return false;
      const hash = digest(item.b64_json);
      if (seen.has(hash)) return false;
      seen.add(hash);
      results.push({b64_json: item.b64_json, contentType: item.contentType});
      return true;
    };
    // Keep the bytes the extraction path returned for the first image (the download
    // path returns the original file) and only add distinct extra gallery images.
    const firstAdded = add(first);
    if (firstAdded && gallery.firstSrc && !seenSrcs.includes(gallery.firstSrc)) {
      seenSrcs.push(gallery.firstSrc);
    }
    const capture = previous => page.evaluate((knownSrcs) => {
      const selector = '[data-ninja-current-gallery="true"]';
      const groups = [...document.querySelectorAll(selector)];
      const group = groups.reverse().find(candidate =>
        [...candidate.querySelectorAll('img')].some(img => img.naturalWidth >= 512 && img.src &&
          !knownSrcs.includes(img.src)));
      if (!group) return null;
      const img = [...group.querySelectorAll('img')]
        .filter(item => item.clientWidth > 200 && item.naturalWidth >= 512 &&
          item.naturalHeight >= 512 && item.complete && item.src &&
          !knownSrcs.includes(item.src))
        .sort((a, b) => b.clientWidth - a.clientWidth)[0];
      if (!img) return null;
      try {
        const canvas = document.createElement('canvas');
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
        if (canvas.width * canvas.height > 16_000_000) return null;
        canvas.getContext('2d').drawImage(img, 0, 0);
        return {
          b64_json: canvas.toDataURL('image/png').split(',')[1],
          contentType: 'image/png', src: img.src,
        };
      } catch { return null; }
    }, previous).catch(() => null);

    for (let index = 0; index < gallery.slots; index++) {
      if (results.length >= expected) break;
      // Thumbnail strips can sit below the 800px viewport. Scroll the element into
      // view first and read its box again, then click the fresh viewport coordinates.
      const point = await page.evaluate((slotIndex) => {
        const target = document.querySelector(
          `[data-ninja-current-gallery="true"] [data-ninja-gallery-thumb="${slotIndex}"]`
        );
        if (!target) return null;
        target.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
        const rect = target.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return null;
        return {
          x: rect.left + rect.width / 2,
          y: rect.top + rect.height / 2,
          viewportWidth: typeof window === 'undefined' ? 0 : (window.innerWidth || 0),
          viewportHeight: typeof window === 'undefined' ? 0 : (window.innerHeight || 0),
        };
      }, index).catch(() => null);
      if (!point) continue;
      if (point.viewportHeight && (point.y < 0 || point.y > point.viewportHeight)) continue;
      if (point.viewportWidth && (point.x < 0 || point.x > point.viewportWidth)) continue;
      try { await page.mouse.click(point.x, point.y); } catch { continue; }
      for (let attempt = 0; attempt < 8; attempt++) {
        const shot = await capture(seenSrcs);
        if (shot) {
          if (shot.src && !seenSrcs.includes(shot.src)) seenSrcs.push(shot.src);
          add(shot);
          break;
        }
        await page.waitForTimeout(450).catch(() => {});
      }
    }
    if (!results.length) add(first);
    console.log(`[hub-gallery] requested=${expected} thumbnail_slots=${gallery.slots} distinct_images=${results.length}`);
    return results;
  } catch (err) {
    console.log(`[hub-gallery] gallery collection failed (kept ${results.length} images):`, err?.message || err);
    return results.length ? results : [first];
  }
}
