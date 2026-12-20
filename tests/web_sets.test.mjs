// Isolated Chrome fixture: no login, no live websites, controlled upload and download.
import {test} from 'node:test';
import {createHash,randomUUID} from 'node:crypto';
import {createRequire} from 'node:module';
import {tmpdir} from 'node:os';
import {mkdtemp} from 'node:fs/promises';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {execute,adapter} from '../scripts/qwen/worker.mjs';
import {brief,optionsFor} from '../scripts/web_image.mjs';

const hash=b=>createHash('sha256').update(b).digest('hex');
const task={prompt:'نهنگ آبی',language:'fa',id:randomUUID(),reference:null,aspect_ratio:'4:5',position:1};
const temp=()=>mkdtemp(join(tmpdir(),'set-test-'));
test('one output per job, ratios and variation',()=>{
  for(const ratio of ['1:1','4:5','5:4','4:3','3:4','16:9','9:16','3:2','2:3']){
    const s=brief(task.prompt,optionsFor({...task,aspect_ratio:ratio}));
    assert.ok(s.includes(ratio)&&s.includes('one image')&&s.includes('Variation A')&&s.includes('Persian'));
  }
  for(const bad of [{reference:'ref'},{aspect_ratio:'1:0'},{position:11}]){
    assert.throws(()=>optionsFor({...task,...bad}),/unsupported_task/);
  }
  assert.throws(()=>optionsFor({...task,reference:'x',attachment:{mime:'image/png',payload:'AQ=='}}),/reference_failed/);
});
test('replays are bound to reference, position and ratio',async()=>{
  const home=await temp();
  const raw=Buffer.from('fixture');
  const first={...task,reference:hash(raw),attachment:{mime:'image/png',payload:raw.toString('base64')}};
  const go=async(_,claim)=>{await claim();return Buffer.from('new');};
  await execute(home,first,go);
  for(const changed of [{position:2},{aspect_ratio:'5:4'},{reference:null,attachment:null}])
    await assert.rejects(execute(home,{...first,...changed},go),/conflict/);
  await assert.rejects(execute(await temp(),first,async(_,claim)=>{await claim();return raw;}),/unknown/);
});

function fixture(provider,reference,output,mode){
  const google=provider==='gemini';
  const page=google?'<button aria-label="Google Account: fixture">fixture</button><div contenteditable="true"></div><button id="submit" aria-label="Send message">Send</button><button id="attach" aria-label="Upload files">Upload files</button>':
    '<button class="user-menu-btn"><img width="40" height="40" class="user-img" src="'+reference+'"></button>'+
    '<textarea class="message-input-textarea"></textarea><div class="mode-select-current-mode">Create image</div>'+
    '<input type="file"><button id="submit" class="send-button">Send</button>';
  return '<meta charset="utf-8">'+page+'<script>('+function(google,png,mode){
    window.sent=0;
    const file=google?document.createElement('input'):document.querySelector('input');
    file.type='file';
    if(google) document.querySelector('#attach').onclick=()=>file.click();
    file.onchange=async()=>{
      const f=file.files[0];
      window.received=[f.name,f.type,Array.from(new Uint8Array(await f.arrayBuffer()))];
      const preview=document.createElement('div');
      preview.className=mode==='broken'?'upload-error':'file-preview';
      preview.textContent=f.name;
      document.body.append(preview);
    };
    document.querySelector('#submit').onclick=async()=>{
      window.sent++;
      const prompt=google?document.querySelector('[contenteditable]').innerText:document.querySelector('textarea').value;
      window.sentText=prompt;
      if(google){
        const q=document.createElement('user-query');
        q.textContent=prompt;
        const r=document.createElement('model-response');
        document.body.append(q,r);
        const pic=new Image();pic.alt='Generated image';
        pic.src=URL.createObjectURL(await (await fetch(png)).blob());
        r.attachShadow({mode:'open'}).append(pic);
      }else{
        document.body.insertAdjacentHTML('beforeend','<div class="qwen-chat-message-user"><p class="user-message-content"></p></div>'+
          '<div class="qwen-chat-message-assistant"><div class="qwen-chat-response-control-card"><img class="qwen-image" width="72" height="72" src="'+png+'">'+
          '<a download="image.png" href="'+png+'">Download</a></div></div>');
        document.querySelector('.user-message-content').textContent=prompt;
      }
    };
  }.toString()+')('+JSON.stringify(google)+','+JSON.stringify(output)+','+JSON.stringify(mode)+')</script>';
}

test('isolated sets',{skip:!process.env.NIH_SETS_FIXTURE},async t=>{
  const {chromium}=createRequire(import.meta.url)('../vendor/gpt-web-gateway/node_modules/playwright-core');
  const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:false,chromiumSandbox:true});
  t.after(()=>browser.close());
  const {reference,images}=JSON.parse(process.env.NIH_SETS_FIXTURE);
  const bytes=Buffer.from(reference.split(',')[1],'base64');
  for(const provider of ['gemini','qwen']){
    const home=await temp();
    const {generateImage}=await adapter(provider);
    const page=await browser.newPage({serviceWorkers:'block'});
    let html='';
    await page.route('**/*',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:html}));
    let claims=0;
    const make=async(prompt,claim,opts)=>generateImage(page,prompt,async()=>{await claim();claims++;},12000,opts);
    const ref={reference:hash(bytes),attachment:{mime:'image/png',payload:bytes.toString('base64')}};
    for (const [i,image] of images.entries()) {
      await t.test(provider+' '+image.ratio+' #'+(i+1),async()=>{
        html=fixture(provider,reference,image.png,'ok');
        const request={...task,...ref,id:randomUUID(),aspect_ratio:image.ratio,position:i+1};
        const actual=await execute(home,request,make);
        assert.equal(hash(actual),hash(Buffer.from(image.png.split(',')[1],'base64')));
        assert.equal(await page.evaluate(()=>window.sent),1);
        assert.equal(await page.evaluate(()=>window.sentText),brief(task.prompt,optionsFor(request)));
        assert.deepEqual(await page.evaluate(()=>window.received),['reference.png','image/png',[...bytes]]);
        assert.equal(hash(await execute(home,request,null)),hash(actual));
        console.log('RECEIPT '+provider+' '+image.ratio+' '+actual.toString('base64'));
      });
    }
    await t.test(provider+' invalid upload never submits',async()=>{
      html=fixture(provider,reference,images[0].png,'broken');
      await assert.rejects(execute(home,{...task,...ref,id:randomUUID()},make),/reference_failed/);
      assert.equal(await page.evaluate(()=>window.sent),0);
      assert.equal(claims,images.length);
    });
    await page.close();
  }
});
