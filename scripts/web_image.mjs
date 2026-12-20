// File bytes originate from the Hub's verified, content-addressed store.
import {createHash} from 'node:crypto';
import {setTimeout as delay} from 'node:timers/promises';

const formats = new Map([['image/jpeg','jpg'],['image/webp','webp'],['image/png','png']]);
const ratios = new Set(['1:1','4:5','5:4','4:3','3:4','16:9','9:16','3:2','2:3']);
export function optionsFor(task) {
  const ratio=task.aspect_ratio;
  if (!ratios.has(ratio) || (task.position!=null &&
      (!Number.isInteger(task.position) || task.position<1 || task.position>10))) throw Error('unsupported_task');
  const opts={ratio,position:task.position,language:task.language};
  if(task.reference===null && task.attachment==null) return opts;
  const {mime,payload}=task.attachment??{};
  if(!formats.has(mime)||typeof payload!=='string'||payload.length>28*1024**2) throw Error('unsupported_task');
  const buffer=Buffer.from(payload,'base64');
  if(!buffer.length || buffer.length>20*1024**2 ||
      createHash('sha256').update(buffer).digest('hex')!==task.reference) throw Error('reference_failed');
  return {...opts,file:{buffer,mimeType:mime,name:'reference.'+formats.get(mime)}};
}
export function brief(prompt,opts) {
  const variation=opts.position? ' Variation '+String.fromCharCode(64+opts.position)+'.':'';
  const language=opts.language?' Any lettering must be in '+(opts.language==='fa'?'Persian':'English')+'.':'';
  const ref=opts.file?' Use the attached reference image.':'';
  return 'Generate exactly one image, aspect ratio '+opts.ratio+'. No grid or collage.'+
    variation+language+ref+'\n'+prompt;
}
const busy='[role="progressbar"]:visible,.uploading:visible,.ant-upload-list-item-uploading:visible,mat-progress-bar:visible,mat-spinner:visible,.upload-error:visible,.ant-upload-list-item-error:visible';
const previewSelector={
  gemini:'uploader-file-preview, file-preview, .file-preview, .attachment-preview, .upload-preview, .file-chip, .attached-file, [data-test-id="uploaded-file"]',
  qwen:'.file-card, .file-preview, .uploaded-file, .attachment-preview, .message-input-file-item, .chat-input-file-item, .ant-upload-list-item'
};
function previews(page,provider) {
  return page.locator(previewSelector[provider]).filter({visible:true});
}
export async function assertReference(page,provider,file) {
  const n=await previews(page,provider).count();
  if(n!==(file?1:0) || (file && await page.locator(busy).count())) throw Error('reference_failed');
}
async function setFile(page,provider,file,guard) {
  const inputs=page.locator('input[type="file"]:not([disabled])');
  if(await inputs.count()===1) {
    await guard(page);
    await inputs.setInputFiles(file,{timeout:5000});
    return;
  }
  const action=page.locator('button:visible,[role="button"]:visible,[role="menuitem"]:visible')
    .filter({hasText:/^\s*(upload files?|upload image|from computer|add files?)\s*$/i});
  const open=page.locator('button[aria-label*="Upload" i]:visible,button[aria-label*="Add file" i]:visible,button[aria-label*="Attach" i]:visible');
  const chooser=page.waitForEvent('filechooser',{timeout:9000}).catch(()=>null);
  if(await action.count()===0) {
    await open.click({timeout:3500});
    await action.first().waitFor({timeout:1200}).catch(()=>{});
  }
  if(await action.count()===1) await action.click({timeout:3500});
  const picker=await chooser;
  if(!picker) throw Error('reference_failed');
  await guard(page);
  await picker.setFiles(file,{timeout:5000});
}
export async function attach(page,provider,file,guard) {
  await guard(page);
  await assertReference(page,provider,null);
  if(!file) return;
  try {
    await setFile(page,provider,file,guard);
    const end=Date.now()+30000;
    let stable=0;
    while(Date.now()<end) {
      await guard(page);
      const list=previews(page,provider);
      const count=await list.count();
      if(count>1 || await page.locator('.upload-error:visible,.ant-upload-list-item-error:visible').count())
        throw Error('reference_failed');
      if(count===1 && !await page.locator(busy).count()){
        const match=await list.evaluateAll(([el],name)=>{
          if(!el || el.getAttribute('aria-busy')==='true')return false;
          const pic=el.matches('img')?el:el.querySelector('img');
          if(pic) return pic.complete && pic.naturalWidth>0;
          return [el.textContent,el.title,el.getAttribute('aria-label')].some(s=>s?.includes(name));
        },file.name);
        stable=match?stable+1:0;
        if(stable>=2) return;
      } else stable=0;
      await delay(350);
    }
  } catch(e) {
    if(['challenge','login_required','rate_limited','origin_changed'].includes(e.message))throw e;
  }
  throw Error('reference_failed');
}
