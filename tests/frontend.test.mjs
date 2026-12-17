import {test} from 'node:test';
import assert from 'node:assert/strict';
import {S} from '../frontend/modules/state.js';
import {filterJobs, chartHasData, renderLatest, renderJobs, accountCards, identityBlocked, dispatchEnabled} from '../frontend/modules/views.js';
import {uniqueId} from '../frontend/modules/dom.js';
import {api} from '../frontend/modules/api.js';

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
