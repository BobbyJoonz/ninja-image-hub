// Real Chrome, fully intercepted page. Zero Qwen requests.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {mkdtemp, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {generateImage} from '../scripts/qwen/browser.mjs';
import {execute} from '../scripts/qwen/worker.mjs';

const task = {id:'de1091b2-ff55-43c7-b113-4bb7bbb06111',prompt:'Blue whale',aspect_ratio:'1:1',reference:null};
const fresh=()=>mkdtemp(join(tmpdir(),'nih-q-test-'));
test('crash after claim never replays', async()=>{
  const home=await fresh();
  let attempts=0;
  async function crash(prompt,commit){await commit(); attempts++;throw Error('interrupted');}
  await assert.rejects(execute(home,task,crash),/unknown/);
  await assert.rejects(execute(home,task,crash),/unknown/);
  assert.equal(attempts,1);
});
test('replay same bytes only; refuse changed input and tampering',async()=>{
  const home=await fresh();
  const first=await execute(home,task,async(p,commit)=>{await commit();return Buffer.from('ok');});
  assert.deepEqual(await execute(home,task,null),first);
  await assert.rejects(execute(home,{...task,prompt:'different'},null),/conflict/);
  await writeFile(join(home,'gateway',task.id+'.original'),'other');
  await assert.rejects(execute(home,task,null),/unknown/);
});
test('concurrency: only one click can cross the durable boundary',async()=>{
  const home=await fresh();
  let attempts=0;
  const make=async(p,commit)=>{await commit();attempts++;return Buffer.from('fixture');};
  await Promise.allSettled(Array.from({length:10},()=>execute(home,task,make)));
  assert.equal(attempts,1);
});
test('reference or wrong ratio never downgraded',async()=>{
  for (const change of [{reference:'ref'},{aspect_ratio:'4:5'},{id:'../file'}])
    await assert.rejects(execute(await fresh(),{...task,...change},null),/unsupported_task/);
});
test('VPS Chrome isolated image UI', {skip:!process.env.NIH_QWEN_FIXTURE}, async t=>{
  const {chromium}=createRequire(import.meta.url)('../vendor/gpt-web-gateway/node_modules/playwright-core');
  const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true});
  t.after(()=>browser.close());
  const png=process.env.NIH_QWEN_PNG||'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIW2P4//8/AwAI/AL+KDvT4QAAAABJRU5ErkJggg==';
  for(const [name,reason] of [['success',null],['login','login_required'],['limit','rate_limited'],
    ['challenge','challenge'],['old','not_fresh'],['wrong','wrong_turn'],['double','ambiguous_download'],['multi','ambiguous_image'],['timeout','timeout']]){
    await t.test(name,async()=>{
      const page=await browser.newPage({serviceWorkers:'block'});
      try {
        const image='<img class="qwen-image" width="72" height="72" src="'+png+'">';
        const text={login:'<button>Sign in</button>',limit:'Too many requests',challenge:'CAPTCHA',
          old:'<div class="qwen-chat-message-assistant">old</div>'}[name]||'';
        const icon='<a role="button" class="qwen-chat-package-comp-new-action-control-container" download="test.png" href="'+png+'">'+
          '<svg width="20" height="20"><use xlink:href="#download"></use></svg></a>';
        const response='<div class="qwen-chat-message-user"><p class="user-message-content">'+
          (name==='wrong'?'other':task.prompt)+'</p></div><div class="qwen-chat-message-assistant">'+
          '<div class="qwen-chat-response-control-card">'+image+(name==='multi'?image:'')+
          icon+(name==='double'?icon:'')+'</div></div>';
        const html=text+'<button class="user-menu-btn"><img width="40" height="40" class="user-img" src="'+png+'"></button>'+
          '<textarea class="message-input-textarea"></textarea><div class="mode-select-current-mode">Create image</div>'+
          '<button class="send-button">Send</button><script>document.querySelector(".send-button").onclick=()=>document.body.insertAdjacentHTML("beforeend",'+
          JSON.stringify(name==='timeout'?'':response)+');</script>';
        await page.route('**/*',route=>route.fulfill({contentType:'text/html',body:html}));
        let sent=0;
        const result=generateImage(page,task.prompt,async()=>{sent++;},1500);
        if(reason) await assert.rejects(result,new RegExp(reason));
        else {
          const actual=await result;
          assert.deepEqual(actual,Buffer.from(png.split(',')[1],'base64'));
          if(process.env.NIH_QWEN_PNG) console.log('TEST_RECEIPT '+actual.toString('base64'));
        }
        assert.equal(sent,['success','wrong','multi','double','timeout'].includes(name)?1:0);
      }finally{await page.close();}
    });
  }
});
