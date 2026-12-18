import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {S} from '../frontend/modules/state.js';
import {filterJobs, chartHasData, renderLatest, renderJobs, accountCards, identityBlocked, dispatchEnabled} from '../frontend/modules/views.js';
import {uniqueId, relativeTime} from '../frontend/modules/dom.js';
import {api, formatApiDetail, extractFieldErrors} from '../frontend/modules/api.js';
import {
  formatCompact, formatDate, formatDateTime, formatNumber, getLocale,
  normalizeLocale, relativeLabel, setLocale, layoutDir,
} from '../frontend/modules/locale.js';
import {
  setupSteps, setupProgress, nextSetupStep, isRequiredStep,
} from '../frontend/modules/onboarding_model.js';
import {
  TOUR_STEPS, tourCount, clampStep, getStep, isLastStep, nextIndex, prevIndex, stepLabel,
} from '../frontend/modules/tour_model.js';
import {normalizePreferences} from '../frontend/modules/preferences.js';
import {lintPrompt, extractOverlayLiterals} from '../frontend/modules/prompt_lint.js';
import {
  accountBlockCode, queueGroups, queueSummary, deriveAlerts, paletteEntries,
  filterPaletteEntries, formatAge, VIEWS, REASONS,
} from '../frontend/modules/command_model.js';
import {renderOwnerNotices} from '../frontend/modules/notices_ui.js';

const elements=new Map(['latestStatus','latestPreview','jobsTable','jobCount'].map(id=>[id,{textContent:'',innerHTML:''}]));
globalThis.document={getElementById:id=>elements.get(id)};

test('empty studio clears stale generated output without crashing',()=>{
  S.jobs=[];elements.get('latestPreview').innerHTML='stale image';
  renderLatest();
  assert.equal(elements.get('latestStatus').textContent,'No active generation');
  assert.ok(!elements.get('latestPreview').innerHTML.includes('stale image'));
});

test('unchanged image outputs do not replace the preview DOM on each poll',()=>{
  S.jobs=[{id:'job-123456789',status:'completed',n:1,image_count:1,images:[{position:0,url:'/api/images/job/0',preview_url:'/api/previews/job/0',image_width:10,image_height:10,image_format:'PNG'}]}];
  renderLatest();
  assert.ok(elements.get('latestPreview').innerHTML.includes('/api/previews/job/0'));
  elements.get('latestPreview').innerHTML='same DOM sentinel';
  renderLatest();
  assert.equal(elements.get('latestPreview').innerHTML,'same DOM sentinel');
});

test('job filters narrow by status and free-text query',()=>{
  const jobs=[
    {id:'a1111111',prompt:'green triangle',account_id:'acc1',status:'completed'},
    {id:'b2222222',prompt:'blue circle',account_id:'acc2',status:'failed'},
    {id:'c3333333',prompt:'night city',account_id:'acc1',status:'queued'},
  ];
  const names={acc1:'Main',acc2:'Secondary'};
  assert.equal(filterJobs(jobs,'all','',names).length,3);
  assert.deepEqual(filterJobs(jobs,'active','',names).map(j=>j.id),['c3333333']);
  assert.deepEqual(filterJobs(jobs,'problems','',names).map(j=>j.id),['b2222222']);
  assert.deepEqual(filterJobs(jobs,'all','circle',names).map(j=>j.id),['b2222222']);
  assert.deepEqual(filterJobs(jobs,'all','secondary',names).map(j=>j.id),['b2222222']);
  assert.deepEqual(filterJobs(jobs,'completed','main',names).map(j=>j.id),['a1111111']);
  assert.equal(filterJobs(jobs,'all','no-such-job',names).length,0);
});

test('chart reports data only when a bucket has images',()=>{
  assert.equal(chartHasData([]),false);
  assert.equal(chartHasData([{images:0},{images:0}]),false);
  assert.equal(chartHasData([{images:0},{images:2}]),true);
  assert.equal(chartHasData(undefined),false);
});

test('reconciled unknown jobs leave the problems filter',()=>{
  const jobs=[
    {id:'a',prompt:'uncertain one',account_id:'x',status:'unknown',resolution:null},
    {id:'b',prompt:'uncertain two',account_id:'x',status:'unknown',resolution:'delivered_manually'},
    {id:'c',prompt:'hard failure',account_id:'x',status:'failed'},
  ];
  assert.deepEqual(filterJobs(jobs,'problems','',{}).map(j=>j.id),['a','c']);
  assert.deepEqual(filterJobs(jobs,'all','',{}).map(j=>j.id),['a','b','c']);
});

test('submission IDs remain valid UUIDs in the HTTP preview fallback',()=>{
  const descriptor=Object.getOwnPropertyDescriptor(crypto,'randomUUID');
  Object.defineProperty(crypto,'randomUUID',{value:undefined,configurable:true});
  try{
    const ids=Array.from({length:50},uniqueId);
    assert.equal(new Set(ids).size,50);
    assert.ok(ids.every(id=>/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(id)));
  }finally{if(descriptor)Object.defineProperty(crypto,'randomUUID',descriptor);else delete crypto.randomUUID;}
});

test('queued jobs render the server queue reason next to the status pill',()=>{
  S.accounts=[{id:'acc1',name:'Main'}];
  S.jobsFilter='all';S.jobQuery='';
  S.jobs=[{id:'queued-1',account_id:'acc1',status:'queued',prompt:'wait for worker',n:1,created_at:'2026-01-01T00:00:00+00:00',queue_reason:'worker_stopped',queue_reason_text:'Worker is not running; start it to dispatch queued jobs.'}];
  renderJobs();
  let html=elements.get('jobsTable').innerHTML;
  assert.ok(html.includes('class="fine-print"'));
  assert.ok(html.includes('Worker is not running; start it to dispatch queued jobs.'));
  assert.ok(html.includes('title="Worker is not running; start it to dispatch queued jobs."'));
  S.jobs=[{id:'done-1',account_id:'acc1',status:'completed',prompt:'done',n:1,image_count:1,image_url:'/api/images/done-1/0',created_at:'2026-01-01T00:00:00+00:00',queue_reason:null,queue_reason_text:null}];
  renderJobs();
  html=elements.get('jobsTable').innerHTML;
  assert.ok(!html.includes('class="fine-print"'));
  S.jobs=[];
});

test('identity-blocked account cards show identity blocked and blocked by identity',()=>{
  const blocked=accountCards([{id:'a1',name:'Wrong account',runtime:'online',session:'connected',dispatch_enabled:1,parallel_limit:2,identity_state:'mismatch',identity_email:'wrong@example.test',email_label:'right@example.test'}]);
  assert.ok(blocked.includes('identity blocked'));
  assert.ok(blocked.includes('blocked by identity'));
  assert.ok(!blocked.includes('dispatching'));
  const paused=accountCards([{id:'a2',name:'Paused',runtime:'stopped',session:'unknown',dispatch_enabled:0,identity_state:'unknown',parallel_limit:1}]);
  assert.ok(paused.includes('paused'));
  assert.ok(!paused.includes('blocked by identity'));
  assert.equal(identityBlocked({identity_state:'workspace_changed'}),true);
  assert.equal(identityBlocked({identity_state:'verified'}),false);
  assert.equal(dispatchEnabled({dispatch_enabled:0}),false);
  assert.equal(dispatchEnabled({dispatch_enabled:1}),true);
});

test('api turns a FastAPI 422 array detail into readable text and field errors',async()=>{
  const original=globalThis.fetch;
  globalThis.fetch=async()=>new Response(JSON.stringify({detail:[{loc:['body','email'],msg:'String should have at least 3 characters'},{loc:['body','name'],msg:'Field required'}]}),{status:422,headers:{'Content-Type':'application/json'}});
  try{
    await assert.rejects(api('/api/accounts',{method:'POST',body:'{}'}),err=>{
      assert.equal(err.message,'email: String should have at least 3 characters; name: Field required');
      assert.equal(err.status,422);
      assert.deepEqual(err.fieldErrors,[{field:'email',message:'String should have at least 3 characters'},{field:'name',message:'Field required'}]);
      return true;
    });
  }finally{globalThis.fetch=original;}
});

// ---------------------------------------------------------------- Phase 1: Mission Control model

test('overlay literals mirror the server rules (quotes, labels, dedupe, cap)',()=>{
  const prompt='A banner with «کد پیگیری ۷۳۹۲-الف» and "INV-2026/0042".\nHeadline: «آزمون کیفیت ۱۵»\nFooter: «تلفن: ۰۹۱۲۳۴۵۶۷۸۹»\nLabel: value one\nLabel: value one';
  const lits=extractOverlayLiterals(prompt);
  assert.equal(lits.length,5);
  assert.equal(new Set(lits).size,5);
  assert.ok(lits.includes('کد پیگیری ۷۳۹۲-الف'));
  assert.ok(lits.includes('INV-2026/0042'));
  assert.ok(lits.includes('تلفن: ۰۹۱۲۳۴۵۶۷۸۹'));
  assert.ok(!lits.some(x=>x.includes('«')));
  assert.equal(extractOverlayLiterals('no literals here').length,0);
});

test('prompt coach flags invalid option combinations before queueing',()=>{
  const base={prompt:'A calm editorial photo of a mountain lake at dawn, soft light, wide framing.'};
  assert.equal(lintPrompt(base).length,0);
  const over4=lintPrompt({...base,independentImages:true,n:5});
  assert.ok(over4.some(h=>h.tone==='error'&&/at most 4/.test(h.text)));
  const combo=lintPrompt({...base,independentImages:true,n:2,qualityRounds:1});
  assert.ok(combo.some(h=>h.tone==='error'&&/Quality Loop cannot/.test(h.text)));
  const overlayNoLiteral=lintPrompt({...base,textOverlay:true});
  assert.ok(overlayNoLiteral.some(h=>h.tone==='warn'&&/literal/.test(h.text)));
  const overlayOk=lintPrompt({...base,prompt:'News banner with «EXACT 15» centered.',textOverlay:true});
  assert.ok(overlayOk.some(h=>h.tone==='ok'&&/EXACT 15/.test(h.text)));
  const textIntent=lintPrompt({...base,prompt:'A poster with the headline "FINAL SALE" and price 99'});
  assert.ok(textIntent.some(h=>h.tone==='info'&&/Guaranteed text/.test(h.text)));
  const short=lintPrompt({prompt:'a cat'});
  assert.ok(short.some(h=>h.tone==='warn'));
  const tooMany=lintPrompt({...base,n:9,maxBatch:4});
  assert.ok(tooMany.some(h=>h.tone==='error'&&/at most 4 images/.test(h.text)));
});

test('account block precedence matches the dispatcher order',()=>{
  const now=Date.parse('2026-12-01T12:00:00Z');
  assert.equal(accountBlockCode({archived_at:'2026-01-01'},now),'archived');
  assert.equal(accountBlockCode({dispatch_enabled:0,identity_state:'mismatch'},now),'account_paused');
  assert.equal(accountBlockCode({dispatch_enabled:1,identity_state:'mismatch'},now),'identity_blocked');
  assert.equal(accountBlockCode({dispatch_enabled:1,identity_state:'workspace_changed'},now),'identity_blocked');
  assert.equal(accountBlockCode({dispatch_enabled:1,identity_state:'unknown',cooldown_until:'2026-12-01T12:30:00Z'},now),'cooldown');
  assert.equal(accountBlockCode({dispatch_enabled:1,identity_state:'verified',cooldown_until:'2026-12-01T11:00:00Z'},now),null);
  assert.equal(accountBlockCode({dispatch_enabled:1,identity_state:'unknown'},now),null);
});

test('queue groups use server reasons and fall back to account state',()=>{
  const now=Date.now();
  const accounts=[
    {id:'a',name:'Alpha',dispatch_enabled:0,runtime:'online'},
    {id:'b',name:'Beta',dispatch_enabled:1,runtime:'stopped'},
    {id:'c',name:'Gamma',dispatch_enabled:1,runtime:'online',identity_state:'mismatch'},
  ];
  const jobs=[
    {id:'j1',account_id:'a',status:'queued',queue_reason:'account_paused',queue_message:'Dispatch is paused for this account — resume it in Accounts.',prompt:'one'},
    {id:'j2',account_id:'a',status:'queued',queue_reason:'account_paused',queue_message:'Dispatch is paused for this account — resume it in Accounts.',prompt:'two'},
    {id:'j3',account_id:'b',status:'queued',prompt:'three'},
    {id:'j4',account_id:'c',status:'queued',prompt:'four'},
    {id:'j5',account_id:'c',status:'completed',prompt:'done'},
    {id:'j6',account_id:'b',status:'running',prompt:'busy'},
  ];
  const groups=queueGroups(jobs,accounts,now);
  assert.deepEqual(groups.map(g=>[g.code,g.jobs.length]),[['account_paused',2],['identity_blocked',1],['worker_stopped',1]]);
  assert.equal(groups[0].tone,'bad');
  const summary=queueSummary(jobs,accounts,now);
  assert.equal(summary.total,4);
  assert.equal(summary.blocked,4);
});

test('deriveAlerts surfaces actionable operator issues and stays quiet when healthy',()=>{
  const healthy=deriveAlerts({health:{unresolved_unknown:0,queued_stuck:0,accounts_identity_blocked:0},accounts:[{id:'a',name:'A',archived_at:null,identity_state:'verified'}],jobs:[]});
  assert.equal(healthy.length,0);
  const accounts=[{id:'a',name:'A',archived_at:null,identity_state:'mismatch',dispatch_enabled:1,session:'connected'}];
  const alerts=deriveAlerts({health:{dispatch_paused:true,disk_low:true,disk_free_mb:12,queued_stuck:1,unresolved_unknown:2,accounts_identity_blocked:1},accounts,jobs:[{id:'j',account_id:'a',status:'queued',queue_reason:'identity_blocked',queue_message:'Account identity needs verification before dispatch.',prompt:'p'}]});
  const ids=alerts.map(a=>a.id);
  assert.ok(ids.indexOf('disk_low')<ids.indexOf('dispatch_paused'));
  assert.ok(ids.includes('identity_blocked'));
  assert.ok(ids.includes('queued_stuck'));
  assert.ok(ids.includes('unresolved_unknown'));
  const idAlert=alerts.find(a=>a.id==='identity_blocked');
  assert.ok(idAlert.actions.some(a=>a.kind==='ux'&&a.value==='verify-identity'&&a.id==='a'));
  const unknown=alerts.find(a=>a.id==='unresolved_unknown');
  assert.ok(unknown.actions.some(a=>a.ux==='open-problems'||a.value==='open-problems'));
  const blockerAlert=deriveAlerts({health:{},accounts:[{id:'b',name:'B',archived_at:null,identity_state:'unknown',session:'unverified',session_blocker:'device_verification'}]});
  assert.ok(blockerAlert.some(a=>a.id==='blocker:b'));
});

test('palette entries cover views, actions, presets, accounts and jobs; filter is case-insensitive',()=>{
  const entries=paletteEntries({
    accounts:[{id:'a1',name:'Main',runtime:'online',session:'connected'},{id:'a2',name:'Old',archived_at:'x'}],
    jobs:[{id:'job-1234',prompt:'Neon samurai in rain',status:'completed'}],
    presets:[{id:'p1',name:'News banner',prompt:'…'}],
    dispatchPaused:true,view:'jobs',
  });
  assert.equal(entries.filter(e=>e.group==='Navigate').length,VIEWS.length);
  assert.ok(entries.some(e=>e.id==='view:gallery'));
  assert.ok(entries.some(e=>e.group==='Presets'&&e.id==='preset:p1'));
  assert.ok(entries.some(e=>e.group==='Accounts'&&e.id==='account:a1'));
  assert.ok(!entries.some(e=>e.id==='account:a2'),'archived account is not a palette target');
  assert.ok(entries.some(e=>e.group==='Recent jobs'&&e.id==='job:job-1234'));
  const toggle=entries.find(e=>e.id==='ux:toggle-dispatch');
  assert.equal(toggle.label,'Resume dispatch');
  const byView=filterPaletteEntries(entries,'GALLERY');
  assert.ok(byView.length>=1&&byView[0].id==='view:gallery');
  const byAccount=filterPaletteEntries(entries,'main');
  assert.ok(byAccount.some(e=>e.id==='account:a1'));
  assert.equal(filterPaletteEntries(entries,'zzz-no-match').length,0);
});

test('relative time and age formatting are stable',()=>{
  const now=Date.parse('2026-12-01T12:00:00Z');
  assert.equal(relativeTime('2026-12-01T11:59:30Z',now),'just now');
  assert.equal(relativeTime('2026-12-01T11:55:00Z',now),'5m ago');
  assert.equal(relativeTime('2026-12-01T09:00:00Z',now),'3h ago');
  assert.equal(relativeTime('2026-11-29T12:00:00Z',now),'2d ago');
  assert.equal(relativeTime(null,now),'—');
  assert.equal(formatAge(45),'45s');
  assert.equal(formatAge(125),'2m');
  assert.equal(formatAge(7300),'2h 1m');
});

test('API error details become readable messages and field errors',()=>{
  const detail=[{type:'string_too_short',loc:['body','name'],msg:'String should have at least 1 character'}];
  assert.equal(formatApiDetail(detail),'name: String should have at least 1 character');
  assert.deepEqual(extractFieldErrors(detail),[{field:'name',message:'String should have at least 1 character'}]);
  assert.equal(formatApiDetail('Duplicate account name'),'Duplicate account name');
  assert.equal(formatApiDetail({message:'boom'}),'boom');
  assert.equal(formatApiDetail(undefined),'Request failed');
});

test('renderLatest shows queue reasons, errors and result actions',()=>{
  S.jobs=[{id:'job-queue0001',status:'queued',n:1,prompt:'Queue me',queue_reason:'account_paused',queue_message:'Dispatch is paused for this account — resume it in Accounts.'}];
  renderLatest();
  assert.ok(elements.get('latestStatus').textContent.includes('Dispatch is paused'));
  assert.ok(elements.get('latestPreview').innerHTML.includes('result-queued'));
  assert.ok(elements.get('latestPreview').innerHTML.includes('account_paused')===false);
  S.jobs=[{id:'job-failed001',status:'failed',n:1,prompt:'Fail me',error:'Gateway page_load_failed: ChatGPT page did not load'}];
  renderLatest();
  assert.ok(elements.get('latestStatus').textContent.includes('page_load_failed'));
  assert.ok(elements.get('latestPreview').innerHTML.includes('result-error'));
  assert.ok(elements.get('latestPreview').innerHTML.includes('regenerate'));
  S.jobs=[{id:'job-done00001',status:'completed',n:1,image_count:1,prompt:'Done',images:[{position:0,url:'/api/images/job-done00001/0',preview_url:'/api/previews/job-done00001/0',image_width:10,image_height:10,image_format:'PNG'}]}];
  renderLatest();
  assert.ok(elements.get('latestPreview').innerHTML.includes('data-ux-action="use-reference"'));
  assert.ok(elements.get('latestPreview').innerHTML.includes('/api/previews/job-done00001/0'));
});

test('modules import every helper they call (renderOperations regression)',()=>{
  const root=new URL('../frontend/modules/',import.meta.url);
  const ops=fs.readFileSync(new URL('operations_view.js',root),'utf8');
  const analytics=fs.readFileSync(new URL('analytics_view.js',root),'utf8');
  const domImports=(src)=>{
    const m=src.match(/import\s*\{([^}]+)\}\s*from\s*"\.\/dom\.js"/);
    return m?m[1].split(',').map(s=>s.trim()):[];
  };
  for(const name of ['compact','esc','uiIcon','toast','$']){
    assert.ok(domImports(ops).includes(name),`operations_view must import ${name}`);
  }
  for(const name of ['fmtSec','relativeMinutes','compact','esc','uiIcon','$']){
    assert.ok(domImports(analytics).includes(name),`analytics_view must import ${name}`);
  }
});

// ---------------------------------------------------------------- Phase 3: craft

test('locale formats numbers and dates for English and Persian',()=>{
  assert.equal(normalizeLocale('fa'),'fa');
  assert.equal(normalizeLocale('de'),'en');
  assert.equal(formatNumber(1234567,{locale:'en'}),'1,234,567');
  assert.equal(formatNumber(1234,{locale:'fa'}),'۱٬۲۳۴');
  assert.ok(/^[\u06F0-\u06F9\u066C]+$/.test(formatNumber(1234,{locale:'fa'})));
  assert.equal(formatCompact(1234,'en'),'1,234');
  assert.ok(/[\u06F0-\u06F9]/.test(formatCompact(1234,'fa')));
  assert.ok(formatDate('2026-12-17T12:00:00Z','en').includes('2026'));
  const faDate=formatDate('2026-12-17T12:00:00Z','fa');
  assert.ok(/[\u06F0-\u06F9]{4}/.test(faDate));
  assert.ok(!faDate.includes('2026'),'Persian must use the Jalali year, not Gregorian 2026');
  assert.ok(formatDateTime('2026-12-17T12:00:00Z','en').includes('2026'));
  const now=Date.parse('2026-12-01T12:00:00Z');
  assert.equal(relativeLabel('2026-12-01T11:59:30Z',now,'en'),'just now');
  assert.equal(relativeLabel('2026-12-01T11:55:00Z',now,'en'),'5m ago');
  assert.equal(relativeLabel('2026-12-01T09:00:00Z',now,'en'),'3h ago');
  assert.equal(relativeLabel('2026-11-29T12:00:00Z',now,'en'),'2d ago');
  assert.equal(relativeLabel('2026-12-01T11:59:30Z',now,'fa'),'همین حالا');
  const faMin=relativeLabel('2026-12-01T11:55:00Z',now,'fa');
  assert.ok(faMin.includes('دقیقه پیش')&&/[\u06F0-\u06F9]/.test(faMin));
  assert.equal(relativeLabel('not-a-date',now,'en'),'—');
  // Persian is a real RTL layout, not only Persian digits.
  assert.equal(layoutDir('fa'),'rtl');
  assert.equal(layoutDir('en'),'ltr');
  assert.equal(layoutDir('de'),'ltr');
  // Default locale in Node is English; switching is in-memory without storage and restores cleanly.
  assert.equal(getLocale(),'en');
  assert.equal(setLocale('fa',{persist:false,notify:false}),'fa');
  assert.equal(getLocale(),'fa');
  assert.equal(setLocale('xx',{persist:false,notify:false}),'en');
});

test('mobile More sheet, floating Studio CTA and RTL hooks are wired',()=>{
  const read=rel=>fs.readFileSync(new URL(`../${rel}`,import.meta.url),'utf8');
  const html=read('frontend/index.html');
  const css=read('frontend/styles/darkroom.css');
  const locale=read('frontend/modules/locale.js');
  const mobile=read('frontend/modules/mobile_nav.js');
  const prefs=read('frontend/modules/preferences.js');
  const app=read('frontend/app.js');
  // Markup: More button, sheet, CTA and desktop nav untouched.
  for(const id of ['navMore','moreSheet','moreClose','mobileStudioCta']){
    assert.ok(html.includes(`id="${id}"`),`index.html missing #${id}`);
  }
  assert.ok(html.includes('aria-controls="moreSheet"') && html.includes('aria-haspopup="dialog"'));
  assert.ok((html.match(/class="more-item"/g)||[]).length >= 6);
  assert.ok(html.includes('data-view="operations"') && html.includes('data-view="settings"'));
  assert.ok(html.includes('data-ux-action="open-help"') && html.includes('data-ux-action="open-tour"'));
  assert.ok(html.includes('class="mobile-cta"') && html.includes('data-go="studio"'));
  // RTL: locale sets dir, preferences applies it, CSS mirrors the shell/drawer/table.
  assert.ok(locale.includes('export function layoutDir') && locale.includes('document.documentElement.dir = layoutDir(next)'));
  assert.ok(prefs.includes('root.dir = normalized.locale === "fa" ? "rtl" : "ltr"'));
  for(const needle of ['html[dir="rtl"] .sidebar','html[dir="rtl"] .nav-link.active','html[dir="rtl"] dialog.job-drawer','html[dir="rtl"] .jobs-table th','unicode-bidi: plaintext']){
    assert.ok(css.includes(needle),`darkroom.css missing RTL rule ${needle}`);
  }
  // Mobile shell: six items + More, hidden Settings/Operations/Analytics links, CTA + sheet styles.
  assert.ok(css.includes('.sidebar .nav-link[data-view="analytics"]') && css.includes('.sidebar .navigation:last-of-type'));
  assert.ok(css.includes('dialog.more-sheet') && css.includes('.mobile-cta') && css.includes('.more-item'));
  assert.ok(mobile.includes('SHEET_VIEWS = ["analytics", "operations", "settings"]'));
  assert.ok(mobile.includes('cta.hidden = view === "studio"') && mobile.includes('sheet.close()'));
  assert.ok(app.includes('initMobileNav()'));
});

test('first-run checklist derives steps and progress from live state',()=>{
  const empty=setupSteps({settings:{gateway_installed:false},accounts:[],jobs:[],presets:[]});
  assert.equal(empty.length,6);
  assert.equal(isRequiredStep(empty[0]),true);
  assert.equal(isRequiredStep(empty[4]),false);
  let progress=setupProgress(empty);
  assert.equal(progress.complete,false);
  assert.equal(progress.requiredDone,0);
  assert.equal(progress.requiredTotal,4);
  assert.equal(progress.percent,0);
  assert.equal(nextSetupStep(empty).id,'gateway');
  assert.equal(empty[0].action.value,'settings');

  const afterGateway=setupSteps({settings:{gateway_installed:true},accounts:[],jobs:[]});
  assert.equal(nextSetupStep(afterGateway).id,'account');
  assert.equal(afterGateway[1].action.value,'add-account');

  const account={id:'a1',name:'Main',runtime:'online',session:'unverified',archived_at:null};
  const withAccount=setupSteps({settings:{gateway_installed:true},accounts:[account],jobs:[]});
  assert.equal(nextSetupStep(withAccount).id,'session');
  assert.equal(withAccount[2].action.value,'open-login');
  assert.equal(withAccount[2].action.id,'a1');

  // A session flag alone is not enough when the account is archived.
  const archivedOnly=setupSteps({settings:{gateway_installed:true},accounts:[{id:'x',archived_at:'2026-01-01',session:'connected'}],jobs:[]});
  assert.equal(archivedOnly[1].done,false);
  assert.equal(archivedOnly[2].done,false);

  // A completed job counts only when it delivered at least one image.
  const noImage=setupSteps({settings:{gateway_installed:true},accounts:[account],jobs:[{status:'completed',image_count:0,images:[]}]});
  assert.equal(noImage[3].done,false);
  const connected={...account,session:'connected'};
  const ready=setupSteps({
    settings:{gateway_installed:true},
    accounts:[connected],
    jobs:[{status:'completed',image_count:1,images:[{position:0}]}],
    presets:[{id:'p1'}],
  });
  assert.equal(ready[3].done,true);
  progress=setupProgress(ready);
  assert.equal(progress.complete,true);
  assert.equal(progress.percent,100);
  assert.equal(progress.requiredDone,4);
  // Optional preset is done; auto-login is the remaining optional step.
  assert.equal(nextSetupStep(ready).id,'auto_login');
  const auto={...connected,auto_login_configured:true};
  const fully=setupSteps({settings:{gateway_installed:true},accounts:[auto],jobs:[{status:'completed',image_count:2}],presets:[{id:'p1'}]});
  assert.equal(nextSetupStep(fully),null);
  assert.equal(setupProgress(fully).done,6);
});

test('tour steps are complete, navigable and point at real targets in index.html',()=>{
  const html=fs.readFileSync(new URL('../frontend/index.html',import.meta.url),'utf8');
  assert.equal(tourCount(),TOUR_STEPS.length);
  assert.ok(TOUR_STEPS.length>=6);
  const ids=new Set(TOUR_STEPS.map(s=>s.id));
  assert.equal(ids.size,TOUR_STEPS.length,'tour step ids must be unique');
  for(const step of TOUR_STEPS){
    assert.ok(step.title.length>4&&step.body.length>20,`step ${step.id} needs real copy`);
    assert.ok(html.includes(`data-page="${step.view}"`),`step ${step.id} references missing view ${step.view}`);
    const m=step.target.match(/^#([\w-]+)$/);
    if(m) assert.ok(html.includes(`id="${m[1]}"`),`step ${step.id} target #${m[1]} missing from index.html`);
    else if(step.target.startsWith('[data-view="')){
      const v=step.target.match(/data-view="([^"]+)"/)[1];
      assert.ok(html.includes(`data-view="${v}"`),`step ${step.id} nav target missing`);
    }
  }
  assert.equal(clampStep(-4),0);
  assert.equal(clampStep(99),TOUR_STEPS.length-1);
  assert.equal(clampStep('x'),0);
  assert.equal(getStep(0).id,TOUR_STEPS[0].id);
  assert.equal(isLastStep(TOUR_STEPS.length-1),true);
  assert.equal(isLastStep(0),false);
  assert.equal(nextIndex(0),1);
  assert.equal(prevIndex(0),0);
  assert.equal(nextIndex(TOUR_STEPS.length-1),TOUR_STEPS.length-1);
  assert.equal(stepLabel(2),'Step 3 of 8');
});

test('command palette exposes tour, help and checklist actions',()=>{
  const entries=paletteEntries({accounts:[],jobs:[],presets:[]});
  for(const id of ['ux:open-tour','ux:open-help','ux:show-checklist']){
    assert.ok(entries.some(e=>e.id===id),`missing palette action ${id}`);
  }
  assert.equal(filterPaletteEntries(entries,'tour')[0].id,'ux:open-tour');
  assert.equal(filterPaletteEntries(entries,'shortcuts')[0].id,'ux:open-help');
  assert.equal(filterPaletteEntries(entries,'setup')[0].id,'ux:show-checklist');
});

test('preferences normalize unknown values and keep valid choices',()=>{
  assert.deepEqual(normalizePreferences({}),{contrast:'standard',density:'comfortable',motion:'system',locale:'en'});
  assert.deepEqual(normalizePreferences({contrast:'high',density:'compact',motion:'reduce',locale:'fa'}),{contrast:'high',density:'compact',motion:'reduce',locale:'fa'});
  assert.deepEqual(normalizePreferences({contrast:'neon',density:'tiny',motion:'warp',locale:'de'}),{contrast:'standard',density:'comfortable',motion:'system',locale:'en'});
});

test('design tokens meet WCAG AA contrast and craft CSS covers motion/contrast/density',()=>{
  const readCss=name=>fs.readFileSync(new URL(`../frontend/styles/${name}`,import.meta.url),'utf8');
  const darkCss=readCss('darkroom.css');
  const craftCss=readCss('craft.css');
  const token=(css,name)=>{const m=css.match(new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`));assert.ok(m,`token --${name} missing`);return m[1];};
  const lum=hex=>{
    const h=hex.replace('#','');
    const parts=[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255);
    const lin=c=>c<=0.04045?c/12.92:((c+0.055)/1.055)**2.4;
    const [r,g,b]=parts.map(lin);
    return 0.2126*r+0.7152*g+0.0722*b;
  };
  const ratio=(a,b)=>{const [hi,lo]=[lum(a),lum(b)].sort((x,y)=>y-x);return (hi+0.05)/(lo+0.05);};
  const panel=token(darkCss,'panel'), ground=token(darkCss,'ground');
  const pairs=[
    ['txt on panel',token(darkCss,'txt'),panel,7],
    ['txt on ground',token(darkCss,'txt'),ground,7],
    ['sub on panel',token(darkCss,'sub'),panel,4.5],
    ['muted on panel',token(darkCss,'muted'),panel,4.5],
    ['accent on panel',token(darkCss,'accent'),panel,4.5],
    ['accent ink on accent',token(darkCss,'accent-ink'),token(darkCss,'accent'),4.5],
    ['warning on panel',token(darkCss,'warning'),panel,4.5],
    ['coral on panel',token(darkCss,'coral'),panel,4.5],
    ['good on panel',token(darkCss,'good'),panel,4.5],
  ];
  for(const [label,a,b,min] of pairs){
    const actual=ratio(a,b);
    assert.ok(actual>=min,`${label}: ${actual.toFixed(2)} < ${min}`);
  }
  const hc=darkCss.slice(darkCss.indexOf('html[data-contrast="high"] {'));
  for(const [label,fg,bg,min] of [
    ['high-contrast txt on panel',token(hc,'txt'),token(hc,'panel'),7],
    ['high-contrast sub on panel',token(hc,'sub'),token(hc,'panel'),7],
    ['high-contrast muted on panel',token(hc,'muted'),token(hc,'panel'),7],
    ['high-contrast accent on panel',token(hc,'accent'),token(hc,'panel'),4.5],
    ['high-contrast accent ink on accent',token(hc,'accent-ink'),token(hc,'accent'),4.5],
  ]){
    const actual=ratio(fg,bg);
    assert.ok(actual>=min,`${label}: ${actual.toFixed(2)} < ${min}`);
  }
  // Darkroom layer: the new type, flat ground and signature pieces must be present.
  for(const needle of [
    'Big Shoulders Display','Public Sans','IBM Plex Mono','--ground: #0d0c0b','.contact-sheet',
    '.frame.is-new','@keyframes frame-develop','@keyframes mark-stamp','.bench-line',
    'prefers-reduced-motion','data-motion="reduce"','html[data-contrast="high"]',
  ]){
    assert.ok(darkCss.includes(needle),`darkroom.css must cover ${needle}`);
  }
  // No silky gradients/glow leftovers on the rendered darkroom surface.
  assert.ok(!/radial-gradient|linear-gradient/.test(darkCss),'darkroom.css must not add gradients');
  for(const needle of [
    'prefers-reduced-motion','data-motion="reduce"','html[data-contrast="high"]',
    'prefers-contrast: more','html[data-density="compact"]','::view-transition-old(root)',
    '::view-transition-new(root)','.tour-target','.onboarding-step','.shortcut-row','pref-grid',
  ]){
    assert.ok(craftCss.includes(needle),`craft.css must cover ${needle}`);
  }
  const html=fs.readFileSync(new URL('../frontend/index.html',import.meta.url),'utf8');
  for(const id of ['onboardingCard','tourDialog','helpDialog','a11yAnnouncer','prefContrast','prefDensity','prefMotion','localeSelect','contactFrames','benchWaiting','benchNeeds']){
    assert.ok(html.includes(`id="${id}"`),`index.html missing #${id}`);
  }
  assert.ok(html.includes('/static/styles/craft.css'));
  assert.ok(html.includes('/static/styles/darkroom.css'));
  assert.ok(html.includes('BigShoulders-latin.woff2'));
  // Headings use .title-dot (a period in safelight); the 7px status .dot bullet must
  // never match inside an h1 (the old bug stretched the period into a beige bar).
  assert.ok(!/<h1[^>]*>[\s\S]*?class="dot"/.test(html), 'h1 must not contain the status .dot bullet');
  assert.ok(html.includes('class="title-dot"'));
  assert.ok(darkCss.includes('body h1 .title-dot'));
  assert.ok(darkCss.includes('background: transparent') && darkCss.includes('.title-dot'));
});

test('owner notices banner renders unread notices and the no-paid-account fallback', () => {
  const originalDocument = globalThis.document;
  const box = {hidden: true, innerHTML: ''};
  const ackBtn = {disabled: false, textContent: '', handler: null, addEventListener(ev, fn) { this.handler = fn; }};
  const prevNotices = S.notices;
  const prevHealth = S.health;
  try {
    globalThis.document = {
      getElementById(id) {
        if (id === 'ownerNotice') return box;
        if (id === 'ownerNoticeAck') return box.innerHTML ? ackBtn : undefined;
        return undefined;
      },
    };
    // No durable notice but health says no usable paid account: banner still tells the owner.
    S.notices = {items: [], unread: 0};
    S.health = {no_paid_accounts: true};
    renderOwnerNotices();
    assert.equal(box.hidden, false);
    assert.ok(box.innerHTML.includes('اعلان مالک'));
    assert.ok(box.innerHTML.includes('هیچ اکانت'));
    assert.ok(box.innerHTML.includes('ownerNoticeAck'));

    // Unread durable notices are rendered with their text; ack button wires its handler.
    S.health = {no_paid_accounts: false};
    S.notices = {items: [
      {id: 'n1', kind: 'free_accounts_removed', message: 'اکانت‌های فری حذف شدند: X', acknowledged_at: null},
    ], unread: 1};
    renderOwnerNotices();
    assert.equal(box.hidden, false);
    assert.ok(box.innerHTML.includes('اکانت‌های فری حذف شدند'));
    assert.equal(typeof ackBtn.handler, 'function');
    assert.equal(ackBtn.disabled, false);

    // Acknowledged notices + a paid account hide the banner.
    S.notices = {items: [{id: 'n1', kind: 'free_accounts_removed', message: 'm', acknowledged_at: '2026-12-17T00:00:00Z'}], unread: 0};
    S.health = {no_paid_accounts: false};
    renderOwnerNotices();
    assert.equal(box.hidden, true);
    assert.equal(box.innerHTML, '');
  } finally {
    S.notices = prevNotices;
    S.health = prevHealth;
    globalThis.document = originalDocument;
  }
});
