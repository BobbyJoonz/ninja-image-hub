// Adapted from yuga-hashimoto/qwen-chat-gateway @ bb47eedfe97cb4590077c9ed02df00d592e782b2.
// src/browser/{challengeDetector,selectors,qwenGateway,downloadManager}.ts. MIT, see LICENSE.txt.
import {attach,assertReference,brief} from '../web_image.mjs';
import {setTimeout as sleep} from 'node:timers/promises';

const normalize=s=>s.replace(/\s+/gu,' ').trim();
const input = 'textarea.message-input-textarea:visible';
const turn = '.qwen-chat-message-assistant';
const mode = '.mode-select-current-mode:visible';
const card = '.qwen-chat-response-control-card';
async function uniqueDownload(scope) {
  const end = Date.now()+12000;
  while (Date.now()<end) {
    const buttons=scope.locator('.qwen-chat-package-comp-new-action-control-container:visible, button:visible, a[download]:visible');
    const indices=await buttons.evaluateAll(nodes=>nodes.flatMap((node,i)=>{
      const labels=[node.textContent,node.getAttribute('aria-label'),node.getAttribute('title')];
      const icon=[...node.querySelectorAll('use')].some(use=>
        /download/i.test(use.getAttribute('href')||use.getAttribute('xlink:href')||''));
      return icon || labels.some(label=>/^(download|ダウンロード|下载)$/i.test((label||'').trim())) ? [i] : [];
    }));
    check(indices.length<=1,'ambiguous_download');
    if(indices.length===1) return buttons.nth(indices[0]).elementHandle({timeout:1500});
    await sleep(250);
  }
  throw new Error('download_missing');
}
function check(condition, code) {
  if (!condition) throw new Error(code);
}
export async function detectChallenge(page) {
  const url = new URL(page.url());
  check(['https://chat.qwen.ai','https://qwen.ai'].includes(url.origin),'origin_changed');
  const login = page.locator('button:visible, a:visible').filter({hasText:/^(ログイン|新規登録|sign in|log in|sign up|登录)$/i});
  check(!/\/(login|signin)/.test(url.pathname) && !(await login.count()), 'login_required');
  const body = await page.innerText('body',{timeout:5000});
  check(!/sign in to qwen|qwenにログイン|qwenにサインイン/i.test(body), 'login_required');
  check(!/captcha|機器の検証|ロボットではない|滑块|verify (your browser|you are human)|unusual activity|verification code|安全チェック|アクセスが拒否されました|access denied/i.test(body)
    && !await page.locator('iframe[src*="captcha" i]:visible, iframe[src*="challenge" i]:visible').count(), 'challenge');
  check(!/rate limit|too many requests|try again later|reached the limit|usage limit|reached the daily|quota exceeded|一時的にアクセス制限|しばらく時間をおいて|リクエストが多すぎます/i.test(body),'rate_limited');
}
export async function ready(page) {
  await page.goto('https://chat.qwen.ai/',{waitUntil:'domcontentloaded',timeout:45000});
  await page.locator(input+', button.user-menu-btn:visible, button:has-text("Sign in"):visible').first()
    .waitFor({timeout:15000}).catch(()=>{});
  await detectChallenge(page);
  await page.locator('button.user-menu-btn:visible').waitFor({timeout:6000}).catch(()=>{});
  await detectChallenge(page);
  check(await page.locator('button.user-menu-btn:visible img.user-img:visible').count()===1,'session_unverified');
  check(await page.locator(input).count()===1,'input_missing');
}
async function switchToCreativeMode(page) {
  if (!(await page.locator(mode).count())) {
    await page.locator('.mode-select-open:visible').click({timeout:5000});
    await page.locator('li[data-menu-id$="-t2i"]:visible').click({timeout:5000});
  }
  await page.locator(mode).filter({hasText:/Create image|Image Generation|画像生成|图像生成/i})
    .waitFor({timeout:5000});
}
async function downloadLatestFile(page, response) {
  const img = response.locator('img.qwen-image:visible');
  check(await img.count()===1,'ambiguous_image');
  await img.hover({timeout:5000});
  const button = await uniqueDownload(response.locator(card));
  await detectChallenge(page);
  check(await page.locator(turn).count()===1 && await img.count()===1,'ambiguous_response');
  const [file] = await Promise.all([
    page.waitForEvent('download',{timeout:60000}),
    button.click({timeout:5000})
  ]);
  const stream = await file.createReadStream();
  const parts=[];
  let size=0;
  for await (const chunk of stream) {
    size+=chunk.length;
    check(size<=20*1024**2,'file_too_large');
    parts.push(chunk);
  }
  check(size && !await file.failure(),'download_failed');
  return Buffer.concat(parts);
}
export async function generateImage(page,prompt,commit,timeout=240000,opts=null) {
  await ready(page);
  const old = page.locator(turn+', .qwen-chat-message-user');
  check(await old.count()===0,'not_fresh');
  await switchToCreativeMode(page);
  const box=page.locator(input);
  check(await box.inputValue()==='','existing_draft');
  await attach(page,'qwen',opts?.file,detectChallenge);
  if(opts)prompt=brief(prompt,opts);
  await box.fill(prompt);
  const send=page.locator('button.send-button:visible:not(.disabled)');
  await send.waitFor({timeout:5000});
  await detectChallenge(page);
  check(!await old.count() && await box.inputValue()===prompt,'not_fresh');
  await assertReference(page,'qwen',opts?.file);
  await commit(); // must survive a browser/host crash BEFORE a possible submission
  await send.click({timeout:5000});
  const end=Date.now()+timeout;
  do {
    await detectChallenge(page);
    const response=page.locator(turn);
    const users=page.locator('.qwen-chat-message-user');
    check(await response.count()<=1 && await users.count()<=1,'ambiguous_response');
    if (await response.locator('img.qwen-image:visible').count()) {
      const match=users.locator('.user-message-content');
      check(await match.count()===1 && normalize(await match.innerText())===normalize(prompt),'wrong_turn');
      return downloadLatestFile(page,response);
    }
    await sleep(1000);
  } while (Date.now()<end);
  throw new Error('timeout');
}
