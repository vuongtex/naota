// Side talk with the assistant: HT30..HT56. Run: node tests/js/test_inbox_agent_more.js
'use strict';
const assert = require('assert');
const { createDocument, MiniEvent, press, type, key, settle, test, run, defer, failure } = require('./mini_dom.js');
const { setup, AGENT, MODE, body, clock } = require('./agent_room.js');

const eq = assert.strictEqual;
const same = assert.deepStrictEqual;
const STEER = '/conversations/7/agent-chat/steer';
const said = (text) => ({ role: 'assistant', ts: 20, parts: [{ type: 'text', text }] });
const order = (s) => s.all('.trolyc-m').map((m) => (m.classList.contains('ag-work') ? 'work' : (m.querySelector('.trolyc-bub, .ag-text') || {}).textContent));
const notes = (s) => s.all('.trolyc-steer-ghi').map((x) => x.textContent);
const input = (s) => s.$('.hthu-cin textarea');

test('HT30 HT33 added messages: states never go back, the answer lands between read and unread', async () => {
  const s = await setup();
  s.type('mot'); s.send(); await settle();
  const late = defer();
  s.replies[STEER] = () => late;
  s.type('hai'); s.send();
  eq(s.$('.is-steer .trolyc-steer-ghi').textContent, 'ib.ag_steer_sent');
  s.stream(0).on({ type: 'steer_read', ids: ['i2'] });
  await late.done({ id: 'i2', mode: 'live' });
  same(notes(s), ['ib.ag_steer_read']);
  s.replies[STEER] = { id: 'i3', mode: 'after' };
  s.type('ba'); s.send(); await settle();
  same(notes(s), ['ib.ag_steer_read', 'ib.ag_steer_after']);
  s.stream(0).on({ type: 'answer', body: { message: said('tra loi 1') } });
  same(order(s), ['mot', 'hai', 'tra loi 1', 'ba', 'work']);
  await clock.go(5000);
  s.stream(0).on({ type: 'stage', stage: 'write' });
  s.stream(0).on({ type: 'steer_turn', ids: ['i3'] });
  same(notes(s), ['ib.ag_steer_read', 'ib.ag_steer_turn']);
  eq(s.$('.ag-stage').textContent, 'ib.aiw_read');
  eq(s.$('.ag-work small').textContent, 'ib.aiw_secs{n=0}');
  await s.stream(0).end({ ok: true, message: said('tra loi 2') });
  same(order(s), ['mot', 'hai', 'tra loi 1', 'ba', 'tra loi 2']);
  same(notes(s), ['ib.ag_steer_read', 'ib.ag_steer_read']);
});

test('HT30 HT32 idle: becomes the next question, several are joined, none is doubled or lost', async () => {
  const s = await setup();
  s.type('mot'); s.send(); await settle();
  s.replies[STEER] = failure('het luot', { status: 409, code: 'idle' });
  s.type('hai'); s.send(); s.type('ba'); s.send(); await settle();
  await s.stream(0).end({ ok: true, message: said('A') });
  eq(s.stream(1).form.text, 'hai\n\nba');
  same(order(s), ['mot', 'A', 'hai\n\nba'.replace(/\n/g, ''), 'work']);
  s.replies[STEER] = failure('day', { status: 409, code: 'full' });
  s.type('bon'); s.send(); await settle();
  same(notes(s), ['ib.ag_steer_failed{err=day}']);
});

test('HT32 HT34 HT35 stop: button, locked while stopping, dropped messages, no error', async () => {
  const s = await setup();
  s.type('mot'); s.send(); await settle();
  const b = () => s.$('.trolyc-gui');
  assert(b().classList.contains('is-stop') && b().querySelector('.square'));
  eq(b().getAttribute('aria-label'), 'ib.ag_stop');
  s.type('hai');
  eq(b().getAttribute('title'), 'ib.ag_steer_send');
  s.replies[STEER] = { id: 'i2', mode: 'after' };
  s.send(); await settle();
  const late = defer();
  s.replies[STEER] = () => late;
  s.type('ba'); s.send();
  s.replies['/conversations/7/agent-chat/stop'] = failure('hong');
  press(b()); await settle();
  eq(s.last(), 'ib.ag_err{err=hong}');
  assert(!b().disabled);
  s.replies['/conversations/7/agent-chat/stop'] = { stopped: true };
  press(b());
  assert(b().disabled);
  eq(b().getAttribute('title'), 'ib.ag_stopping');
  s.type('bon'); key(input(s), 'Enter');
  await s.stream(0).end({ ok: false, code: 'stopped', dropped: ['i2'] });
  await late.done(failure('', { status: 409, code: 'idle' }));
  same(notes(s), ['ib.ag_steer_dropped', 'ib.ag_steer_dropped']);
  eq(s.$('.trolyc-stopped').textContent.trim(), 'ib.ag_stopped');
  assert(!s.$('.trolyc-loi'));
  eq(s.streams.length, 1);
  eq(input(s).value, 'bon');
  eq(b().getAttribute('title'), 'ht.gui');
});

test('HT36 HT37 HT38 box: order of parts, draft per customer, height at most 200, one measure a frame', async () => {
  const s = await setup();
  same(s.$('.hthu-cin').children.map((x) => x.className), ['', 's-btn-ghost hthu-mic ag-mic', 's-btn-ghost hthu-cong2 ag-plus', 'ag-plus-in', 's-btn hthoai-gui hthu-hinh-nut trolyc-gui']);
  s.type('do dang');
  s.attach(8); await settle();
  eq(input(s).value, '');
  s.attach(7);
  eq(input(s).value, 'do dang');
  await clock.go(100);
  let measured = 0;
  Object.defineProperty(input(s), 'scrollHeight', { get() { measured++; return 900; } });
  for (let i = 0; i < 9; i++) s.type('x'.repeat(i + 1));
  await clock.go(16);
  eq(input(s).style.height, '200px');
  eq(measured, 1);
  eq(key(input(s), 'Enter', { shiftKey: true }).defaultPrevented, false);
  eq(key(input(s), 'Enter', { isComposing: true }).defaultPrevented, false);
  key(input(s), 'Enter'); key(input(s), 'Enter', { repeat: true });
  eq(s.streams.length, 1);
});

const file = (name, size, kind) => ({ name, size: size || 1, type: kind || '' });
const choose = (s, files) => { const x = s.$('.ag-plus-in'); x.files = files; x.dispatchEvent(new MiniEvent('change')); };

test('HT39 HT40 HT41 HT30 files: ten at most, 25 MB, waiting, broken, removed, sent, added to a running turn', async () => {
  const made = [];
  URL.createObjectURL = (f) => { made.push(f.name); return 'blob:' + f.name; };
  URL.revokeObjectURL = (u) => made.splice(made.indexOf(u.slice(5)), 1);
  const s = await setup();
  const wait = defer();
  s.replies['/upload'] = (c) => (c.multipart.file.name === 'hong' ? { ok: false, error: 'khong nhan' } : wait);
  choose(s, [file('to.zip', 25 * 1048576 + 1), file('vua.zip', 25 * 1048576), file('a.png', 5, 'image/png'), file('hong')]);
  eq(s.last(), 'ht.file_big{ten=to.zip,mb=25}');
  await settle();
  eq(s.all('.hthu-tep').length, 3);
  assert(s.$('.hthu-tep img') && s.$('.trolyc-tep-ban .ic-spin'));
  eq(s.$('.hthu-tep.is-err').getAttribute('title'), 'khong nhan');
  s.type('xem'); s.send();
  eq(s.last(), 'ib.ag_att_failed');
  press(s.all('.ib-file-x')[2]);
  s.send();
  eq(s.last(), 'ib.ag_att_wait');
  eq(s.streams.length, 0);
  await wait.done({ ok: true, staged: 'up/1', url: '/f/1' });
  choose(s, Array.from({ length: 9 }, (_, i) => file('f' + i)));
  await settle();
  eq(s.all('.hthu-tep').length, 10);
  eq(s.last(), 'ib.ag_att_max{n=10}');
  s.send();
  eq(JSON.parse(s.stream(0).form.files).length, 10);
  eq(made.length, 0);
  assert(s.$('.trolyc-files').hidden);
  eq(s.$('.trolyc-mimg').getAttribute('href'), '/f/1');
  s.replies[STEER] = { id: 1, mode: 'live' };
  choose(s, [file('z')]); await settle();
  s.type('nua'); s.send(); await settle();
  eq(s.sent(STEER)[0].form.text, 'nua\n\n\u{1F4CE} up/1');
  const paste = (types, files) => { const e = new MiniEvent('paste', { clipboardData: { types, files } }); input(s).dispatchEvent(e); return e.defaultPrevented; };
  eq(paste(['text/plain', 'Files'], [file('w.png', 1, 'image/png')]), false);
  eq(paste(['Files'], [file('w.png', 1, 'image/png')]), true);
  eq(s.all('.hthu-tep').length, 1);
});

test('HT42 phone: typing mark goes late, card buttons come into view after the keyboard', async () => {
  const s = await setup({ messages: [{ role: 'assistant', ts: 1, parts: [{ type: 'reply', key: 'k', text: 'a' }] }] });
  const typing = () => s.el().classList.contains('is-typing');
  input(s).focus();
  assert(typing());
  input(s).blur();
  await clock.go(200);
  assert(typing());
  await clock.go(100);
  assert(!typing());
  globalThis.visualViewport = createDocument();
  s.$('.trolyc-sua').focus();
  globalThis.visualViewport.dispatchEvent(new MiniEvent('resize'));
  await clock.go(120);
  assert(s.$('.trolyc-the3 .trolyc-lam').scrolledTo);
  s.$('.trolyc-sua').blur();
  eq(globalThis.visualViewport.heard.length, 0);
  delete globalThis.visualViewport;
});

// ---- model and level ----
const LEVELS = { low: 'Nhe', high: 'Ky', max: 'Het' };
function modePorts(kept) {
  return {
    shortModel: (m) => m.replace('sieu-', 'S'),
    modelList: (o) => { kept.list = o; return { html: `<input id="${o.searchId}" value="${o.query}"><button class="mauchon-prov" data-prov="p2">P2</button><button class="mauchon-muc" data-prov="p2" data-model="m2">m2</button><button data-goto="models">x</button>`, pending: kept.pending ? [kept.pending] : [] }; },
    effort: {
      name: (l) => LEVELS[l] || '', builtin: (m) => (m === 'co-san-max' ? 'max' : ''),
      mount: (el, o) => { kept.slider = o; kept.mounts = (kept.mounts || 0) + 1; return { destroy: () => { kept.gone = (kept.gone || 0) + 1; }, focus() {} }; },
    },
  };
}
const MODE_PATH = '/conversations/7/agent-chat/mode';

test('HT43 mode buttons: names, titles, own marks, built-in and unknown levels', async () => {
  const s = await setup({}, modePorts({}));
  eq(s.$('.ag-mmodel .trolyc-chedo-chu').textContent, 'S5');
  eq(s.$('.ag-mmodel').getAttribute('title'), 'ib.ag_mode_model_agent{name=Nha A · sieu-5}');
  eq(s.$('.ag-mmodel').getAttribute('aria-label'), 'ib.ag_mode_model: S5');
  eq(s.$('.ag-meff .trolyc-chedo-chu').textContent, 'Nhe');
  const own = await setup({ mode: { provider: 'p1', model: '', reasoning: 'la', own_model: true, own_effort: true } }, modePorts({}));
  eq(own.$('.ag-mmodel.is-own .trolyc-chedo-chu').textContent, 'Nha A');
  eq(own.$('.ag-meff.is-own .trolyc-chedo-chu').textContent, 'Ky');
  eq(own.$('.ag-meff').getAttribute('title'), 'ib.ag_mode_eff_own');
  eq((await setup({ mode: { ...MODE, model: 'co-san-max' } }, modePorts({}))).$('.ag-meff .trolyc-chedo-chu').textContent, 'Het');
  const none = await setup({ mode: { provider: '' } }, modePorts({}));
  assert(!none.$('.ag-mmodel') && !none.$('.ag-meff'));
});

test('HT44 HT46 HT47 model box: search kept while lists load, choose, failure returns, follow, closing', async () => {
  const kept = { pending: defer() };
  const s = await setup({ mode: { ...MODE, own_model: true } }, modePorts(kept));
  press(s.$('.ag-mmodel'));
  same(kept.list.open, ['p1']);
  eq(kept.list.connectedOnly, true);
  const q = s.$('#agModelQ');
  eq(s.doc.activeElement, q);
  type(q, 'op'); q.setSelectionRange(1, 1);
  const { pending } = kept;
  kept.pending = null;
  await pending.done();
  same([s.$('#agModelQ') === q, q.value, q.selectionStart, kept.list.query], [true, 'op', 1, 'op']);
  press(s.$('.mauchon-prov'));
  same(kept.list.open, ['p1', 'p2']);
  const slow = defer();
  s.replies[MODE_PATH] = () => slow;
  press(s.$('.mauchon-muc'));
  eq(s.$('.ag-mmodel .trolyc-chedo-chu').textContent, 'm2');
  assert(s.$('.ag-mpop').hidden);
  await slow.done(failure('khong duoc'));
  eq(s.last(), 'ib.ag_mode_failed{err=khong duoc}');
  eq(s.$('.ag-mmodel .trolyc-chedo-chu').textContent, 'S5');
  s.replies[MODE_PATH] = { mode: MODE };
  press(s.$('.ag-mmodel'));
  press(s.$('.mauchon-follow')); await settle();
  same(s.sent(MODE_PATH)[1].form, { follow: 'model' });
  assert(!s.$('.ag-mmodel.is-own'));
  press(s.$('.ag-mmodel'));
  press(s.$('.ag-meff'));
  assert(s.$('.ag-mpop').hidden && !s.$('.ag-epop').hidden);
  key(s.$('.ag-meff'), 'Escape');
  assert(s.$('.ag-epop').hidden);
  eq(kept.gone, 1);
  eq(s.doc.activeElement, s.$('.ag-meff'));
  press(s.$('.ag-mmodel'));
  s.doc.body.dispatchEvent(new MiniEvent('pointerdown'));
  assert(s.$('.ag-mpop').hidden);
  press(s.$('.ag-mmodel')); press(s.$('[data-goto]'));
  same(s.did, [['models']]);
});

test('fix 5 escape(): picker, model box, level box, one at a time, focus to the button', async () => {
  const kept = {};
  const s = await setup({}, modePorts(kept));
  s.replies['/agents'] = { agents: [] };
  s.replies[MODE_PATH] = { mode: { ...MODE, reasoning: 'max', own_effort: true } };
  const still = s.el().innerHTML;
  eq(s.chat.escape(), false);
  eq(s.el().innerHTML, still);
  press(s.$('.trolyc-swap')); await settle();
  press(s.$('.ag-mmodel'));
  eq(s.chat.escape(), true);
  assert(s.$('.ag-mpop').hidden && !s.$('.trolyc-chon').hidden);
  eq(s.doc.activeElement, s.$('.ag-mmodel'));
  eq(s.chat.escape(), true);
  assert(s.$('.trolyc-chon').hidden);
  eq(s.doc.activeElement, s.$('.trolyc-swap'));
  press(s.$('.ag-meff'));
  kept.slider.onChange('max');
  eq(s.chat.escape(), true);
  await settle();
  assert(s.$('.ag-epop').hidden);
  eq(s.doc.activeElement, s.$('.ag-meff'));
  same([kept.gone, s.sent(MODE_PATH).map((c) => c.form)], [1, [{ reasoning: 'max' }]]);
  eq(s.chat.escape(), false);
  s.chat.detach();
  eq(s.chat.escape(), false);
});

test('HT45 HT46 level: only the resting notch is saved, closing saves at once, the last change wins', async () => {
  const kept = {};
  const s = await setup({}, modePorts(kept));
  s.replies[MODE_PATH] = (c) => ({ mode: { ...MODE, reasoning: c.form.reasoning || 'low', own_effort: !!c.form.reasoning } });
  press(s.$('.ag-meff'));
  for (const l of ['low', 'high', 'max']) { kept.slider.onChange(l); await clock.go(200); }
  eq(s.$('.ag-meff .trolyc-chedo-chu').textContent, 'Het');
  eq(s.sent(MODE_PATH).length, 0);
  await clock.go(400);
  same(s.sent(MODE_PATH).map((c) => c.form), [{ reasoning: 'max' }]);
  eq(kept.mounts, 1);
  assert(s.$('.trolyc-eff-lui'));
  const slow = defer();
  const quick = s.replies[MODE_PATH];
  s.replies[MODE_PATH] = (c) => (c.form.reasoning === 'high' ? slow : quick(c));
  kept.slider.onChange('high');
  press(s.$('.ag-meff')); await settle();
  eq(s.sent(MODE_PATH).length, 2);
  press(s.$('.ag-meff'));
  kept.slider.onChange('max'); press(s.$('.ag-meff')); await settle();
  eq(s.sent(MODE_PATH).length, 2);
  await slow.done({ mode: { ...MODE, reasoning: 'high' } });
  eq(s.sent(MODE_PATH)[2].form.reasoning, 'max');
  eq(s.$('.ag-meff .trolyc-chedo-chu').textContent, 'Het');
});

run();
