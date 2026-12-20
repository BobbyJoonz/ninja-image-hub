// Real browser test with a temporary profile, intercepted UI and private network namespace.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {mkdtemp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {adapter,execute} from '../scripts/qwen/worker.mjs';

const gemini=await adapter('gemini');
const task={id:'a1000102-aaaa-4ab1-9111-123456789012',aspect_ratio:'1:1',prompt:'Blue whale',reference:null};
test('explicit adapter only',async()=>{
  assert.equal(gemini,await import('../scripts/gemini/browser.mjs'));
  assert.notEqual(gemini,await adapter('qwen'));
  await assert.rejects(adapter('../gemini'),/unsupported_provider/);
});
test('Gemini VPS, no account and no live requests',{skip:!process.env.NIH_GEMINI_FIXTURE},async t=>{
  const {chromium}=createRequire(import.meta.url)('../vendor/gpt-web-gateway/node_modules/playwright-core');
  const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true});
  t.after(()=>browser.close());
  const png=process.env.NIH_GEMINI_PNG;
  assert.ok(png.startsWith('data:image/png;base64,'));
  const cases=[
    ['english',null],['persian',null],['login','login_required'],['challenge','challenge'],
    ['limit','rate_limited'],['old','not_fresh'],['draft','existing_draft'],['redirect','origin_changed'],
    ['wrong','wrong_turn'],['extra','ambiguous_response'],['multi','ambiguous_image'],
    ['external','invalid_blob'],['pending','timeout'],['busy','timeout'],['late_limit','rate_limited'],['timeout','timeout']
  ];
  for (const [mode,reason] of cases) await t.test(mode,async()=>{
    const page=await browser.newPage({serviceWorkers:'block'});
    try {
      const flags={login:'<button>Sign in</button>',challenge:'<div role="dialog">CAPTCHA</div>',
        limit:'<div role="alert">Quota exceeded</div>',old:'<model-response>old</model-response>'};
      const html='<meta charset="utf-8">'+(flags[mode]||'')+
        '<button aria-label="Google Account: fixture">fixture</button>'+
        '<div contenteditable="true">'+(mode==='draft'?'prior':'')+'</div>'+
        '<button id="submit" aria-label="Send message">Send</button>'+
        '<script>const mode='+JSON.stringify(mode)+';const png='+JSON.stringify(png)+';('+
        function(){
          window.clicks=0;
          document.getElementById('submit').onclick=async()=>{
            window.clicks++;
            const user=document.createElement('user-query');
            user.textContent=mode==='wrong'?'other':document.querySelector('[contenteditable]').innerText;
            document.body.append(user);
            if(mode==='timeout')return;
            const response=document.createElement('model-response');
            document.body.append(response);
            if(mode==='late_limit'){response.textContent='Try again later';return;}
            if(mode==='extra') document.body.append(document.createElement('model-response'));
            const root=response.attachShadow({mode:'open'});
            if(mode==='pending') root.innerHTML='<button aria-label="Stop generating">Stop</button>';
            if(mode==='busy') root.innerHTML='<span aria-busy="true">Generating</span>';
            const preview=new Image();
            preview.alt='irrelevant avatar';
            preview.src=png;
            root.append(preview);
            const im=new Image();
            im.alt='AI generated image';
            im.src=mode==='external'?png:URL.createObjectURL(await (await fetch(png)).blob());
            root.append(im);
            if(mode==='multi')root.append(im.cloneNode(true));
          };
        }.toString()+')()</script>';
      await page.route('**/*',route=>{
        return route.fulfill({contentType:'text/html; charset=utf-8',body:html});
      });
      const prompt=mode==='persian'?'نهنگ آبی روی کاغذ':'Blue whale';
      // A fulfilled HTTP 302 leaves Playwright interception. Load its destination
      // directly through the interceptor to exercise the origin check offline.
      if(mode==='redirect'){
        const goto=page.goto.bind(page);
        page.goto=(_,options)=>goto('https://example.invalid/app',options);
      }
      const go=commit=>gemini.generateImage(page,prompt,commit,3000);
      if(!reason){
        const home=await mkdtemp(join(tmpdir(),'gemini-test-'));
        const request={...task,prompt};
        const actual=await execute(home,request,(_,commit)=>go(commit));
        assert.deepEqual(actual,Buffer.from(png.split(',')[1],'base64'));
        assert.deepEqual(await execute(home,request,null),actual);
        if(mode==='english') console.log('TEST_RECEIPT '+actual.toString('base64'));
      } else {
        await assert.rejects(go(async()=>{}),new RegExp(reason));
      }
      assert.equal(await page.evaluate(()=>window.clicks),
        ['login','challenge','limit','old','draft','redirect'].includes(mode)?0:1);
    } finally {await page.close();}
  });
});
