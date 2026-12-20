// Linux, from repo root: xvfb-run -a node tests/qwen_profile_ui.cjs
// Only test data is used. All requests are intercepted.
const fs=require('node:fs'), assert=require('node:assert/strict');
const {chromium}=require('./vendor/gpt-web-gateway/node_modules/playwright-core');
(async()=>{
const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true});
try{
const p=await b.newPage();
p.setDefaultTimeout(5000);
const errors=[];
p.on('pageerror',err=>errors.push(err.message.slice(0,75)));
const origin='https://hub.example.ts.net:9443';
let starts=0, checks=0, status='session_ready';
await p.route('**/*',r=>{
 const url=new URL(r.request().url()), path=url.pathname;
 if(url.origin!==origin) return r.abort();
 if(path==='/')return r.fulfill({contentType:'text/html',path:'frontend/index.html'});
 if(path.startsWith('/static/')&&!path.includes('..')&&fs.existsSync('frontend'+path.slice(7))) return r.fulfill({path:'frontend'+path.slice(7)});
 if(path==='/api/auth/me')return r.fulfill({json:{authenticated:true,admin:true,csrf:'test'}});
 if(path==='/api/providers/qwen/login'){starts++;return r.abort()}
 if(path==='/api/overview')return r.fulfill({json:{accounts:1,qwen:{registered:true,checking:false,status,plan:'free',checked_at:1797795477}}});
 if(path==='/api/accounts')return r.fulfill({json:[{id:'demo',name:'ChatGPT test',runtime:'stopped',session:'unknown',parallel_limit:1,archived_at:null}]});
 if(path==='/api/providers/qwen/check') {checks++;status='login_required';return r.fulfill({json:{checking:true}})}
 if(['/api/accounts','/api/jobs','/api/notices'].includes(path))return r.fulfill({json:[]});return r.fulfill({status:503,json:{detail:'offline'}});
});
for (const width of [1440,390]){
 status='session_ready';
 await p.goto('about:blank');await p.setViewportSize({width,height:820});
 await p.goto(origin+'/#qwen');
 const card=p.locator('#accountList [data-web-account="qwen"]');
 await card.waitFor({state:'visible'});
 assert.equal(await p.textContent('#accountCount'),'2');
 assert.equal(await p.textContent('#navAccountCount'),'2');
 assert.equal(await p.locator('#accountList article').count(),2);
 assert.equal(await p.locator('#genAccount option[value="qwen"]').count(),0);
 assert.ok((await card.textContent()).includes('FREE'));
 assert.equal(await card.evaluate(e=>e.scrollWidth<=e.clientWidth+1),true);
 await card.locator('[data-qwen-action="check"]').click();
 await p.waitForFunction(()=>document.querySelector('#accountList [data-web-account]').innerText.toLowerCase().includes('sign in required'));
 assert.equal(await p.textContent('#accountCount'),'2');
 assert.equal((await card.textContent()).includes('FREE'),false);
 console.log(width,'two accounts, distinct dispatch, plan, expired state OK');
}
assert.equal(checks,2);assert.equal(starts,0);assert.deepEqual(errors,[]);
}finally{await b.close()}
})().catch(e=>{console.error(e.stack.slice(0,400));process.exitCode=1;});
