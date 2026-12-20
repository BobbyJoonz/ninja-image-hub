// Private one-shot worker. No REST/MCP listener, browser debugging port or session export.
import {optionsFor} from '../web_image.mjs';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {open, mkdir, rename, readFile, stat} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
// Preserve the existing Qwen entry point and receipt layout for installed clients.
export async function adapter(provider) {
  if(provider==='qwen') return import('./browser.mjs');
  if(provider==='gemini') return import('../gemini/browser.mjs');
  throw new Error('unsupported_provider');
}

const hash = data => createHash('sha256').update(data).digest('hex');
async function durable(name, bytes) {
  const fd=await open(name,'wx',0o600);
  try {await fd.writeFile(bytes); await fd.sync();} finally {await fd.close();}
}
async function syncDir(dir) {
  // Directory flush is POSIX only. Production is Linux, Win32 runs fixture tests.
  if(process.platform==='win32') return;
  const fd=await open(dir,'r');
  try {await fd.sync();} finally {await fd.close();}
}
export async function execute(home,task,make) {
  if (!/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(task.id)
      || typeof task.prompt!=='string' || !task.prompt.trim() || task.prompt.length>8000) throw new Error('unsupported_task');
  const opts=optionsFor(task);
  const dir=join(home,'gateway');
  await mkdir(dir,{recursive:true,mode:0o700});
  const base=join(dir,task.id);
  const values=[task.id,task.prompt,task.aspect_ratio];
  // Retain legacy fingerprints for existing unreferenced one-image tasks.
  if(task.reference || task.position) values.push(task.reference,task.position,task.language);
  const fingerprint=hash(JSON.stringify(values));
  const marker=await readFile(base+'.claim','utf8').catch(e=>{
    if(e.code!=='ENOENT') throw e;
    return null;
  });
  if(marker!==null) {
    if(marker!==fingerprint) throw new Error('conflict');
    const original=await readFile(base+'.original').catch(()=>null);
    if (!original || hash(original)!==await readFile(base+'.sha','utf8').catch(()=>null))
      throw new Error('unknown');
    return original;
  }
  let claimed=false;
  try {
    const original=await make(task.prompt,async()=>{
      await durable(base+'.claim',fingerprint);
      await syncDir(dir);
      claimed=true;
    },opts);
    if(!claimed || !original.length || original.length>20*1024**2) throw new Error('invalid_output');
    if(hash(original)===task.reference) throw Error('reference_echo');
    await durable(base+'.part',original);
    await durable(base+'.sha',hash(original));
    await rename(base+'.part',base+'.original');
    await syncDir(dir);
    return original;
  } catch(e) {
    if(claimed) throw new Error('unknown');
    throw e;
  }
}
async function main() {
  const home=process.env.STATE_DIRECTORY;
  const provider=process.argv[2]??'qwen';
  const {generateImage,ready}=await adapter(provider);
  if (!process.getuid() || home!=='/var/lib/nih-desk-'+provider) throw new Error('bad_user');
  process.umask(0o077);
  const input=[];
  // The check socket has one fixed operation. Never interpret client bytes as tasks.
  const profileOnly=provider==='qwen' && process.argv[3]==='--profile';
  if(!profileOnly) for await (const chunk of process.stdin) input.push(chunk);
  const task=profileOnly ? null : JSON.parse(Buffer.concat(input).toString());
  async function browser(fn) {
    const {chromium}=createRequire(import.meta.url)('../../vendor/gpt-web-gateway/node_modules/playwright-core');
    const profile=join(home,'browser');
    if(!(await stat(profile)).isDirectory()) throw new Error('login_required');
    const context=await chromium.launchPersistentContext(profile,{
      executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true,
      acceptDownloads:true,viewport:{width:1200,height:780},locale:'en-US',
      env:{HOME:home,PATH:'/usr/bin:/bin',LANG:'C.UTF-8',DISPLAY:process.env.DISPLAY,
        XAUTHORITY:process.env.XAUTHORITY,XDG_RUNTIME_DIR:process.env.RUNTIME_DIRECTORY}
    });
    try {
      const page=await context.newPage();
      page.setDefaultTimeout(10000);
      return await fn(page);
    } finally {await context.close();}
  }
  if(profileOnly) {
    const plan=await browser(async page=>{
      await ready(page);
      // Restrict plan detection to the signed-in account control, never chat text.
      const menu=page.locator('button.user-menu-btn:visible').first();
      const planNames=['free','plus','pro','premium','business','max','team','enterprise'];
      // The badge can arrive a few seconds after the avatar and chat input.
      const end=Date.now()+7000;
      while(Date.now()<end){
        const plan=await menu.evaluate((button,names)=>{
          const labels=Array.from(button.querySelectorAll('span,div,small'))
            .filter(node=>!node.childElementCount && node.getClientRects().length)
            .map(node=>node.innerText.trim().toLowerCase());
          const matches=names.filter(name=>labels.includes(name));
          return matches.length===1 && labels.length>1 ? matches[0] : null;
        },planNames,{timeout:1000}).catch(()=>null);
        if(plan) return plan;
        await page.waitForTimeout(300);
      }
      return 'unknown';
    });
    console.log('session_ready '+plan);
  } else if(task.probe===true) {
    await browser(ready);
    console.log('session_ready');
  } else {
    const bytes=await execute(home,task,(prompt,commit,opts)=>browser(page=>generateImage(page,prompt,commit,240000,opts)));
    console.log('image '+hash(bytes)+' '+bytes.toString('base64'));
  }
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  main().catch(e=>{
    const codes=['login_required','session_unverified','challenge','rate_limited','origin_changed',
      'input_missing','not_fresh','existing_draft','unknown','unsupported_task','conflict','reference_failed'];
    console.log(codes.includes(e.message)?e.message:'worker_error');
    process.exitCode=1;
  });
