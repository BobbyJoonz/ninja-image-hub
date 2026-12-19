// ninja:durable-turn-v1
// Private worker directory, never under public/images. A receipt is published last.
function hubReceiptDir(id) {
  if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/.test(id || '')) throw Error('bad job');
  return require('node:path').resolve(__dirname, '..', 'runtime-recovery', id);
}
function hubDigest(value) {
  return require('node:crypto').createHash('sha256').update(value).digest('hex');
}
function hubNormalize(text) {
  return String(text).normalize('NFC').replace(/\s+/g,' ').trim();
}
function hubWrite(dir, name, bytes) {
  const path = require('node:path');
  fs.mkdirSync(dir, {recursive:true, mode:0o700});
  const dest = path.join(dir,name);
  const tmp = dest + '.tmp';
  const fd = fs.openSync(tmp,'w',0o600);
  try { fs.writeFileSync(fd,bytes); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  fs.renameSync(tmp,dest);
}
function hubCapture(page, id, finalPrompt, expected, before) {
  if (!id || !expected || expected > 4) return () => {};
  const dir = hubReceiptDir(id);
  const digest = hubDigest(hubNormalize(finalPrompt));
  let saved = null;
  function observe(result) {
    try {
      const cid = conversationIdFromUrl(page.url());
      if (!cid || cid === before || (saved && saved !== cid)) return;
      const rec = {job:id, conversation:cid, prompt:digest, expected, files:[]};
      if (!saved) {
        hubWrite(dir,'receipt.json',JSON.stringify(rec));
        saved = cid;
      }
      if (!result) return;
      const items = result.batch_images || [result];
      if (items.length !== expected) return;
      for (const [i,item] of items.entries()) {
        if (!item.b64_json || item.b64_json.length > 90000000) return;
        const buf = Buffer.from(item.b64_json,'base64');
        if (!buf.length || buf.length > 67108864) return;
        const hash = hubDigest(buf);
        if (rec.files.includes(hash)) return;
        hubWrite(dir,String(i)+'.bin',buf);
        rec.files.push(hash);
      }
      hubWrite(dir,'receipt.json',JSON.stringify(rec));
    } catch { /* a full spool must not mask a successful upstream response */ }
  }
  const timer = setInterval(() => observe(null), 1200);
  timer.unref?.();
  return result => { clearInterval(timer); observe(result); };
}

async function hubReadTurn(id, job) {
  const dir = hubReceiptDir(id);
  const rec = JSON.parse(fs.readFileSync(require('node:path').join(dir,'receipt.json'),'utf8'));
  if (rec.job !== id || rec.files.length || rec.expected !== 1 ||
      !isValidConversationId(rec.conversation)) return false;
  const slot = adoptJob({job});
  const page = await ensureLoggedIn(slot);
  await openConversation(page, rec.conversation);
  const read = () => page.evaluate(() => {
    const sel = '[data-message-author-role="user"],[data-turn="user"],[data-user-message-bubble]';
    const turns = [...document.querySelectorAll(sel)].filter(t =>
      !t.parentElement?.closest(sel) && !t.closest('form,textarea,[contenteditable],[data-testid="composer"]'));
    if (turns.length !== 1) return [];
    const nodes = [turns[0], ...turns[0].querySelectorAll(sel + ',.whitespace-pre-wrap')];
    return nodes.flatMap(t => [t.innerText, t.textContent]).filter(Boolean);
  });
  const matches = values => conversationIdFromUrl(page.url()) === rec.conversation &&
    values.find(text => hubDigest(hubNormalize(text)) === rec.prompt);
  let prompt, values;
  for (let attempt=0;attempt<24;attempt++) {
    values = await read();
    prompt = matches(values);
    if (prompt) break;
    await page.waitForTimeout(500);
  }
  if (!prompt) return values.length ? 'prompt_mismatch' : 'turn_not_unique';
  const result = await waitForReadyGeneratedImage(page, {previous:[],prompt,deadline:performance.now()+15000});
  if (!result) return 'not_ready';
  if (!matches(await read())) return 'turn_changed';
  hubCapture(page,id,prompt,1,null)(result);
  return true;
}
