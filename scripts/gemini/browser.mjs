// Gemini DOM and blob extraction adapted from StaticB1/browser-llm-api,
// browser_llm/providers/gemini.py @ 7923314bfadd8fac8aea751cf538af33eaa2a548.
// Copyright (c) 2026 Statotech Systems (in partnership with Ebenworks). MIT, see LICENSE.txt.
import {attach,assertReference,brief} from '../web_image.mjs';
import {setTimeout as wait} from 'node:timers/promises';

const origin='https://gemini.google.com';
const editor='div[contenteditable="true"]:visible';
const account='[aria-label*="Google Account" i]:visible';
const generated='img[alt*="generated" i]';
const stop='button[aria-label="Stop generating"]:visible, button[aria-label="Stop response"]:visible';
const normalize=s=>s.replace(/\s+/gu,' ').trim();
const check=(condition,code)=>{ if(!condition) throw new Error(code); };

async function guard(page) {
  const url=new URL(page.url());
  check(url.hostname!=='accounts.google.com','login_required');
  check(url.origin===origin && /^\/app(?:\/|$)/.test(url.pathname),'origin_changed');
  check(!await page.locator('a:visible,button:visible').filter({hasText:/^\s*sign in\s*$/i}).count(),'login_required');
  check(!await page.locator('iframe[src*="recaptcha" i]:visible, input[autocomplete="one-time-code"]:visible').count(),'challenge');
  // Do not mistake words in earlier chats or a user's own prompt for an error.
  const text=(await page.locator('[role="alert"]:visible,[role="dialog"]:visible,model-response:visible,mat-snack-bar-container:visible').allInnerTexts()).join(' ');
  check(!/captcha|unusual traffic|verify (your identity|you are human)|verify it.s you/i.test(text),'challenge');
  check(!/rate limit|quota exceeded|too many requests|reached (your |the )?(daily )?(image )?limit|try again later/i.test(text),'rate_limited');
}
export async function ready(page) {
  await page.goto(origin+'/app',{waitUntil:'domcontentloaded',timeout:45000});
  await page.locator(editor+',a:has-text("Sign in"):visible,button:has-text("Sign in"):visible')
    .first().waitFor({timeout:15000}).catch(()=>{});
  await guard(page);
  await page.locator(account).first().waitFor({timeout:5000}).catch(()=>{});
  await guard(page);
  check(await page.locator(account).count()===1,'session_unverified');
  check(await page.locator(editor).count()===1,'input_missing');
}
async function fresh(page) {
  await guard(page);
  check(/^\/app\/?$/.test(new URL(page.url()).pathname) &&
    await page.locator('user-query,model-response').count()===0,'not_fresh');
  check(await page.locator(account).count()===1,'session_unverified');
}
async function readBlob(image) {
  // Only the rendered, same-origin browser blob. Never request an arbitrary remote URL.
  const encoded=await image.evaluate(async im=>{
    const src=im.currentSrc||im.src;
    if(!src.startsWith('blob:') || new URL(src).origin!==location.origin) return null;
    const r=await fetch(src,{signal:AbortSignal.timeout(15000)});
    if(!r.ok) return null;
    const b=await r.blob();
    if(!/^image\/(png|jpeg|webp)$/i.test(b.type)||!b.size||b.size>20*1024**2) return null;
    const bytes=new Uint8Array(await b.arrayBuffer());
    let s='';
    for(let i=0;i<bytes.length;i+=0x8000) s+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
    return im.isConnected && (im.currentSrc||im.src)===src ? btoa(s) : null;
  });
  check(encoded,'invalid_blob');
  return Buffer.from(encoded,'base64');
}
async function matchTurn(page,prompt) {
  const query=page.locator('user-query');
  const response=page.locator('model-response');
  check(await query.count()===1 && await response.count()===1,'ambiguous_response');
  const exact=query.locator('.query-text');
  const text=await (await exact.count()===1?exact:query).innerText();
  check(normalize(text)===normalize(prompt),'wrong_turn');
  check(await response.locator(generated).count()===1,'ambiguous_image');
}
export async function generateImage(page,prompt,commit,timeout=240000,opts=null) {
  await ready(page);
  await fresh(page);
  const box=page.locator(editor);
  check(!normalize(await box.innerText()),'existing_draft');
  await attach(page,'gemini',opts?.file,fresh);
  const request=opts?brief(prompt,opts):'Generate exactly one square (1:1) image. '+prompt;
  await box.fill(request);
  const send=page.locator('button[aria-label="Send message"]:visible');
  await send.waitFor({timeout:5000});
  await fresh(page);
  check(normalize(await box.innerText())===normalize(request),'input_changed');
  await assertReference(page,'gemini',opts?.file);
  await commit();
  await send.click({timeout:5000});
  const end=Date.now()+timeout;
  const response=page.locator('model-response');
  const image=response.locator(generated);
  let stable='';
  while(Date.now()<end) {
    await guard(page);
    check(await response.count()<=1 && await page.locator('user-query').count()<=1,'ambiguous_response');
    const count=await image.count();
    check(count<=1,'ambiguous_image');
    if(count && !await page.locator(stop).count() && !await response.locator('[aria-busy="true"]').count()){
      await matchTurn(page,request);
      const src=await image.evaluate(im=>im.complete && im.naturalWidth>64 && im.naturalHeight>64 ? im.currentSrc||im.src : '');
      if(src && stable===src) {
        const bytes=await readBlob(image);
        await guard(page);
        await matchTurn(page,request);
        check(!await page.locator(stop).count() && await image.evaluate(im=>im.currentSrc||im.src)===src,'changed_image');
        return bytes;
      }
      stable=src;
    } else stable='';
    await wait(550);
  }
  throw new Error('timeout');
}
