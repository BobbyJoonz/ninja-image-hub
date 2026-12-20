// From the repository root on Linux, run xvfb-run -a node tests/qwen_local.cjs.
// All browser requests are intercepted. No provider or Hub account required.
const {chromium}=require(process.cwd()+'/vendor/gpt-web-gateway/node_modules/playwright-core');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const html=fs.readFileSync('frontend/index.html','utf8');
const card=html.slice(html.indexOf('<section class="qwen-access"'),html.indexOf('</section>',html.indexOf('<section class="qwen-access"'))+10);
const form=html.slice(html.lastIndexOf('<details',html.indexOf('id="webStudio"')+1),html.indexOf('</details>',html.indexOf('id="webStudio"'))+10);
(async()=>{
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true});
try {
 for(const width of [1440,390]){
 const context=await browser.newContext({viewport:{width,height:900}});
 const page=await context.newPage();
 page.setDefaultTimeout(5000);
 let posts=0,reads=0,badTicket=true;
 const desktop=fs.readFileSync('hub/provider_view.py','utf8').split('PAGE = """')[1].split('"""')[0];
 const id='a91f9999-23ee-4ba5-bf68-08b18f285818';
 const other='aaaaaaaa-aaaa-4aaa-baaa-aaaaaaaaaaaa';
 const task={provider:'qwen',language:'fa',n:1,aspect_ratio:'4:5',status:'waiting',prompt:'test',reference:true};
 const origin='https://hub.example.ts.net:9443/';
 const ret=origin+'#qwen-return='+id;
 const shell='<div id="app" hidden><button data-view="studio" onclick="document.querySelector(\'[data-page]\').hidden=false;document.dispatchEvent(new CustomEvent(\'ninja:view\',{detail:{view:\'studio\'}}))">Studio</button>'+card+'<section data-page="studio" hidden>'+form+'</section></div>';
 const login=()=>page.evaluate(()=>{document.querySelector('#app').hidden=false;document.dispatchEvent(new Event('ninja:session-ready'));});
 await context.route('**/*',route=>{
  const req=route.request(),path=new URL(req.url()).pathname;
  if(req.url()==='https://chat.qwen.ai/')return route.fulfill({contentType:'text/html',body:'offline fixture'});
  if(path==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><style>'+fs.readFileSync('frontend/styles/darkroom.css','utf8')+'</style>'+shell+'<script type="module" src="/static/modules/providers.js"></script>'});
  if(/^\/static\/modules\/(providers|state|api)\.js$/.test(path))return route.fulfill({contentType:'text/javascript',body:fs.readFileSync('frontend'+path.slice(7),'utf8')});
  if(path==='/api/providers/qwen/login' && req.method()==='POST'){
   posts++;if(badTicket)return route.fulfill({json:{ticket:"bad"}});return route.fulfill({json:{ticket:'a'.repeat(48)}});
  }
  if(path==='/provider-desktop')return route.fulfill({contentType:'text/html',body:desktop});
  if(path==='/desk-assets/core/rfb.js')return route.fulfill({contentType:'text/javascript',body:`
    export default class RFB extends EventTarget {
      constructor(target,url,opts) {
        super();
        if (location.hash || opts.wsProtocols[1]!=='panel.'+'a'.repeat(48)) throw Error();
        setTimeout(()=>this.dispatchEvent(new Event('connect')),20);
      }
      focus(){}
      disconnect(){this.dispatchEvent(new Event('disconnect'))}
    }`});
  if(path==='/api/queue-performance')return route.fulfill({json:{completed:{samples:0},sampled_rss_mb:0}});
  if(path==='/api/provider-tasks'){
   assert.equal(req.method(),'GET');
   reads++;
   return route.fulfill({json:{sites:{},tasks:[{...task,id:other},{...task,id}]}});
  }
  return route.abort();
 });
 await page.goto(origin+'#qwen-return='+id+'?code=invalid');
 await login();
 assert.equal(reads,0);
 assert.equal(page.url(),origin);
 const local=page.locator('[data-qwen-local]');
 await page.click('.qwen-methods summary');
 const popup=context.waitForEvent('page',{timeout:5000});
 await local.first().click();
 const provider=await popup;
 await provider.waitForURL('https://chat.qwen.ai/',{timeout:5000});
 assert.equal(await provider.evaluate(()=>window.opener),null);
 assert.equal(await provider.evaluate(()=>document.referrer),'');
 await provider.close();
 assert.equal(posts,0);
 await page.click('[data-qwen-studio]');
 await page.waitForSelector('.qwen-return',{state:'attached'});
 assert.equal(await page.inputValue('#webProvider'),'qwen');
 await page.locator('#webTasks summary').nth(1).click();
 const copy=page.getByRole('button',{name:'Copy return link'});
 await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>window.copied=t}}));
 await copy.click();
 assert.equal(await page.evaluate(()=>window.copied),ret);
 await page.evaluate(()=>navigator.clipboard.writeText=async()=>{throw Error()});
 await copy.click();
 assert.equal(await page.locator('.qwen-return').nth(1).textContent(),ret);
 await page.goto('about:blank');
 await page.goto(ret);
 assert.equal(reads,1);
 await login();
 await page.waitForSelector('#webTasks details[open] input');
 assert.equal(await page.locator('#webTasks details[open] .qwen-return').getAttribute('href'),ret);
 assert.equal(await page.locator('#webTasks details[open]').count(),1);
 assert.equal(await page.locator('#webTasks details[open] a').first().getAttribute('href'),'/api/provider-tasks/'+id+'/reference');
 assert.equal(page.url(),origin);
 assert.equal(posts,0);
 await page.evaluate(()=>location.hash='#qwen-return=eeeeeeee-aaaa-4aaa-8aaa-aaaaaaaaaaaa');
 await page.waitForFunction(()=>document.querySelector('#webNotice').textContent.includes('unavailable'));
 assert.equal(await page.locator('#webTasks details[open]').count(),0);
 const buttons=page.locator('[data-qwen-login]');
 assert.equal(await buttons.count(),2);
 assert.ok(await page.locator('.qwen-access').evaluate(e=>e.scrollWidth<=e.clientWidth));
 await page.evaluate(()=>window.open=()=>{throw Error('Popup disabled')});
 await buttons.first().click();
 await page.waitForFunction(()=>document.querySelector('[data-qwen-status]').textContent.includes('Invalid desktop'));
 assert.equal(posts,1);
 assert.equal(await buttons.first().isEnabled(),true);
 badTicket=false;
 for(let k=0;k<2;k++){
  if(k===1) {
   await page.click('[data-qwen-studio]');
   await page.waitForSelector('#webTasks summary');
   await page.waitForFunction(()=>!document.querySelector('#webNotice').textContent);
  }
  await page.evaluate(i=>{
    window.open=()=>{throw Error('Popup disabled')};
    const btn=document.querySelectorAll('[data-qwen-login]')[i];
    btn.click();
    btn.click();
  },k);
  await page.waitForSelector('#close:visible');
  assert.equal(page.url(),origin+'provider-desktop');
  assert.equal(context.pages().length,1);
  await page.click('#size');
  assert.equal(await page.textContent('#size'),'Fit');
  await page.click('#close');
  await page.waitForSelector('#app',{state:'attached'});
  await login();
  assert.equal(await buttons.first().evaluate(e=>document.activeElement===e),true);
  assert.equal(posts,2+k);
 }
 await page.goto(origin+'provider-desktop#panel.invalid');
 await page.waitForSelector('#back:visible');
 assert.equal(page.url(),origin+'provider-desktop');
 assert.equal(posts,3);
 console.log('fixture UI',width,'local link, task return, popup blocked, server login in same tab, invalid ticket, duplicate clicks, sizing and return OK');
 await context.close();
 }
}finally{await browser.close();}
})().catch(err=>{console.error(err.stack.slice(0,440));process.exitCode=1;});
