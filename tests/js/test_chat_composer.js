/* o-soan-tin: tray, ways in, plus menu, pinned folder, folder dialog, widths and touch. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { assert, test, openTab, Event, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const { progressLine } = load('attach-tray.js');
const flat = (el) => el.textContent.replace(/\s+/g, ' ').trim();

function uploads() {
  const jobs = [];
  return { jobs, host: { upload: { send: (o) => new Promise((done) => { jobs.push({ ...o, done }); }) } } };
}
const good = (name, more) => ({ answered: true, status: 200, body: { ok: true, staged: `/tam/${name}`, name, kind: 'file', size: 2200000, url: '', sources: 'S', attachments: 'A', ...more } });
const file = (name, size = 10, type = '') => ({ name, size, type });
const line = (tab, i = 0) => tab.$('attachBar').querySelectorAll('.dinh-the .the-phu')[i].textContent;
const cards = (tab) => tab.$('attachBar').querySelectorAll('.dinh-the');
const rows = (tab, sel) => tab.$('plusMenu').querySelectorAll(sel || '.hopc-mi').map((r) => r.querySelector('.hopc-mi-nhan2').textContent);
const pressKey = (el, key, more) => { const e = new Event('keydown', { key, bubbles: true, ...more }); el.dispatchEvent(e); return e; };

// ---- section 2: the tray -------------------------------------------------------------
test('2 the line under a file tells where it is', () => {
  const p = (phase, sent, total, attempt) => progressLine({ phase, sent, total, attempt });
  const MB = 1048576;
  eq(p('sending', 0, 100), ['app.att_uploading']);
  eq(p('sending', 50, 100), ['app.att_progress', { pct: 50 }]);
  eq(p('sending', 100, 100), ['app.att_progress', { pct: 99 }]);
  eq(p('sending', MB - 2, MB - 1)[0], 'app.att_progress');
  eq(p('sending', 1.5 * MB, 3 * MB), ['app.att_progress_mb', { pct: 50, done: '1.5', total: '3' }]);
  eq([p('saving'), p('retrying', 0, 0, 2)], [['app.att_saving'], ['app.att_retrying', { n: 2 }]]);
});

test('2 ex.2 every way to fail says why; retry uses the same file; empty files never leave', async () => {
  const u = uploads();
  const tab = await openTab({ hosts: u.host });
  const f = file('gia.xlsx');
  tab.win.NaotaAttach.upload(f);
  const cases = [
    [{ answered: false, failure: 'stalled' }, 'app.att_stalled'], [{ answered: false, failure: 'offline' }, 'app.err_net_low'],
    [{ answered: false, failure: 'silent' }, 'app.att_server_slow'], [{ answered: true, status: 502, body: null }, 'app.att_server_err 502'],
    [{ answered: true, status: 200, body: { ok: false, error: 'to quá' } }, 'app.err_low: to quá'], [{ answered: true, status: 200, body: { ok: false } }, 'app.att_upload_err'],
    [{ answered: true, status: 200, body: null }, 'app.att_upload_err'], [{ answered: false, failure: 'browser', reason: 'z'.repeat(300) }, `app.att_client_err ${'z'.repeat(80)}…`],
  ];
  for (const [answer, words] of cases) {
    await tab.tick(0);
    eq([line(tab), cards(tab)[0].className], ['app.att_uploading', 'dinh-the uploading']);
    assert.ok(cards(tab)[0].innerHTML.includes('ic-spin'));
    u.jobs[u.jobs.length - 1].done(answer);
    await tab.tick(0);
    eq([line(tab), cards(tab)[0].className], [words, 'dinh-the loi']);
    tab.$('attachBar').querySelector('.the-lai').click();
  }
  await tab.tick(0);
  assert.ok(u.jobs.every((j) => j.file === f));
  u.jobs[u.jobs.length - 1].done(good('gia.xlsx'));
  await tab.tick(0);
  eq([line(tab), tab.shown()], ['2.1 MB', 'send dict']);
  tab.win.NaotaAttach.upload(file('trong.txt', 0));
  await tab.tick(0);
  eq([line(tab, 1), cards(tab)[1].querySelector('.the-lai'), u.jobs.length], ['app.att_empty', null, 9]);
  eq([tab.cx.env.sizeText(512), tab.cx.env.sizeText(34 * 1024)], ['512 B', '34 KB']);
});

test('2 progress redraws at most four times a second, other news at once', async () => {
  const u = uploads();
  const tab = await openTab({ hosts: u.host });
  tab.win.NaotaAttach.upload(file('a.bin'));
  await tab.tick(300);
  let draws = 0;
  const bar = tab.$('attachBar');
  const real = bar.replaceChildren;
  bar.replaceChildren = (...a) => { draws += 1; real.apply(bar, a); };
  for (let i = 1; i <= 100; i += 1) { u.jobs[0].onUpdate({ phase: 'sending', sent: i, total: 100 }); await tab.tick(10); }
  assert.ok(draws <= 5, String(draws));
  u.jobs[0].onUpdate({ phase: 'saving' });
  assert.equal(line(tab), 'app.att_saving');
});

test('L3-1 L3-2 L3-4 2 files are independent: same names, removing one, no leaked previews', async () => {
  const u = uploads();
  const tab = await openTab({ hosts: u.host });
  for (let i = 0; i < 5; i += 1) tab.win.NaotaAttach.upload(file('image.png', 5, 'image/png'));
  await tab.tick(0);
  eq([cards(tab).length, tab.win.URL.live.size, cards(tab)[0].querySelectorAll('a.the-anhnho').length], [5, 5, 1]);
  cards(tab)[1].querySelector('.the-x').click();
  u.jobs[1].done(good('bo.png'));
  u.jobs[2].done({ answered: true, status: 200, body: null });
  u.jobs[0].done(good('image.png', { kind: 'image', url: '/upload/raw?name=image.png' }));
  u.jobs[3].done(good('image-2.png', { kind: 'image', url: '/upload/raw?name=image-2.png' }));
  await tab.tick(0);
  eq([cards(tab).length, tab.win.URL.live.size], [4, 4]);
  cards(tab)[1].querySelector('.the-lai').click();
  await tab.tick(0);
  u.jobs[5].done(good('image-3.png'));
  u.jobs[4].done(good('image-4.png'));
  await tab.tick(0);
  eq(tab.cx.tray.files().map((f) => f.name), ['image.png', 'image-3.png', 'image-2.png', 'image-4.png']);
  await tab.send('xem');
  eq([cards(tab).length, tab.win.URL.live.size, tab.$('attachBar').classList.contains('co-cacmuc')], [0, 0, false]);
});

test('2 the note being edited: stays after sending and reloading, opens again, removing does not open', async () => {
  const opened = [];
  const before = (win) => { win.NaotaOpenNoteAt = (rel) => { opened.push(['at', rel]); return false; }; win.NaotaEditFile = (rel) => opened.push(['edit', rel]); };
  const tab = await openTab({ before });
  tab.win.NaotaPin.set({ rel: 'x.md' });
  assert.equal(tab.win.NaotaPin.get(), null);
  tab.win.NaotaPin.set({ abs: 'D:/n/a.md', rel: 'a.md', name: 'a.md' });
  tab.win.NaotaPin.set({ abs: 'D:/n/b.md', rel: 'b.md', name: 'b.md' });
  tab.cx.tray.setQuote({ text: 'trích' });
  tab.win.NaotaAttach.note('nhắc');
  eq(cards(tab).map((c) => c.className), ['dinh-the quote-chip', 'dinh-the pinned']);
  assert.equal(tab.$('attachBar').lastElementChild.className, 'dinh-ghi');
  await tab.send('sửa');
  eq([cards(tab).length, tab.win.NaotaPin.get()], [1, { name: 'b.md', rel: 'b.md', abs: 'D:/n/b.md', brain: 'brain' }]);
  const again = await tab.reload();
  const card = cards(again)[0];
  assert.ok(card.getAttribute('title').includes('b.md') && card.getAttribute('title').includes('app.pin_title'));
  pressKey(card, 'Enter');
  eq(opened, [['at', 'b.md'], ['edit', 'b.md']]);
  card.querySelector('.the-x').click();
  eq([opened.length, again.win.NaotaPin.get(), again.storage.getItem('naota.pinnedNote')], [2, null, null]);
  // L3-8 a note of another brain is not taken back at load, and stays when the brain changes.
  again.storage.setItem('naota.pinnedNote', JSON.stringify({ name: 'k', rel: 'k', abs: 'D:/k', brain: 'khac' }));
  eq((await again.reload()).win.NaotaPin.get(), null);
  again.storage.setItem('naota.pinnedNote', '{rách');
  const third = await again.reload();
  third.win.NaotaPin.set({ abs: 'D:/n/c.md' });
  third.app.brainChanged('khac');
  assert.equal(third.win.NaotaPin.get().abs, 'D:/n/c.md');
});

test('L3-5 L3-6 names with HTML are words; a new language redraws the tray', async () => {
  const bad = '<b>"x\'</b>.pdf';
  const tab = await openTab();
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/k', name: bad });
  tab.cx.tray.setQuote({ text: bad });
  eq([tab.$('attachBar').querySelectorAll('b').length, cards(tab)[1].querySelector('.the-ten').textContent], [0, bad]);
  tab.win.t = (k) => `EN ${k}`;
  tab.win.dispatchEvent(new tab.win.CustomEvent('naota:i18n'));
  assert.equal(line(tab, 0), 'EN app.quote_meta');
});

// ---- section 3: ways in -----------------------------------------------------------------
const bytes = (name, type, body = 'abc') => { const f = file(name, body.length, type); f.reads = 0; f.lastModified = 7; f.arrayBuffer = () => { f.reads += 1; return Promise.resolve({ byteLength: body.length }); }; return f; };
function fire(tab, type, at, dt, more) {
  const e = new Event(type, { bubbles: true, dataTransfer: dt, clipboardData: dt, ...more });
  at.dispatchEvent(e);
  return e;
}
const dt = (...files) => ({ types: files.length ? ['Files'] : ['text/plain'], files, getData: () => '' });

test('3 dropping: the bytes are asked for during the event; the overlay always goes; only files count', async () => {
  const u = uploads();
  const tab = await openTab({ hosts: u.host });
  const overlay = () => tab.$('dropOverlay').classList.contains('show');
  const f = bytes('', 'image/jpeg');
  fire(tab, 'dragenter', tab.area, dt());
  assert.equal(overlay(), false);
  fire(tab, 'dragenter', tab.area, dt(f));
  eq([overlay(), fire(tab, 'dragover', tab.area, dt(f)).defaultPrevented], [true, true]);
  const e = fire(tab, 'drop', tab.area, dt(f));
  eq([f.reads, overlay(), e.defaultPrevented], [1, false, true]);
  await tab.tick(0);
  eq([u.jobs[0].name, u.jobs[0].file.name, u.jobs[0].file.type, u.jobs[0].file.lastModified], ['anh-keo-tha.png', 'anh-keo-tha.png', 'image/jpeg', 7]);
  // Nothing readable: the original file goes.
  const broken = bytes('b.png', 'image/png');
  broken.arrayBuffer = () => Promise.reject(new Error('x'));
  fire(tab, 'drop', tab.area, dt(broken));
  await tab.tick(0);
  assert.equal(u.jobs[1].file, broken);
  // Somebody else swallowed the drop: the overlay still goes.
  fire(tab, 'dragenter', tab.area, dt(f));
  tab.area.addEventListener('drop', (x) => x.stopPropagation());
  fire(tab, 'drop', tab.area, dt(f));
  assert.equal(overlay(), false);
  fire(tab, 'dragenter', tab.$('attachBar'), dt(f));
  fire(tab, 'dragleave', tab.$('attachBar'), dt(f), { relatedTarget: null });
  assert.equal(overlay(), false);
});

test('ex.5 3 other drop places and other pages keep their files out of the chat', async () => {
  let page = 'chat';
  const u = uploads();
  const tab = await openTab({ hosts: { ...u.host, page: { current: () => page } } });
  const other = tab.win.document.createElement('div');
  other.setAttribute('data-localdrop', '');
  tab.win.document.body.appendChild(other);
  fire(tab, 'drop', other, dt(bytes('a.png', 'image/png')));
  page = 'settings';
  fire(tab, 'drop', tab.area, dt(bytes('a.png', 'image/png')));
  fire(tab, 'paste', tab.area, dt(bytes('a.png', 'image/png')));
  await tab.tick(0);
  assert.equal(u.jobs.length, 0);
  tab.win.document.body.classList.add('on-chat');
  fire(tab, 'drop', tab.area, dt(bytes('a.png', 'image/png')));
  await tab.tick(0);
  assert.equal(u.jobs.length, 1);
});

test('3 pasting: pictures attach, words stay words, long ones are asked about, handled ones are left alone', async () => {
  const u = uploads();
  const asked = [];
  const tab = await openTab({ hosts: { ...u.host, paste: { ask: (o) => { asked.push(o); return o.text.length > 100; } } } });
  const input = tab.$('chatInput');
  const clip = (text, ...files) => ({ files, types: [], getData: () => text });
  eq(fire(tab, 'paste', input, clip('', bytes('image.png', 'image/png'))).defaultPrevented, true);
  eq(fire(tab, 'paste', input, clip('ngắn')).defaultPrevented, false);
  eq(fire(tab, 'paste', input, clip('d'.repeat(200))).defaultPrevented, true);
  eq(fire(tab, 'paste', input, clip('gia.pdf', bytes('gia.pdf', ''))).defaultPrevented, true);
  eq(fire(tab, 'paste', input, clip('a\tb', bytes('image.png', 'image/png'))).defaultPrevented, false);
  fire(tab, 'paste', input, clip('', bytes('x.png', 'image/png')), { defaultPrevented: true });
  fire(tab, 'paste', tab.$('fileInput'), clip('', bytes('x.png', 'image/png')));
  await tab.tick(0);
  eq([u.jobs.length, asked.length, asked[0].box === input, asked[1].isCurrent()], [2, 3, true, true]);
  await tab.win.NaotaSessions.open('khac', null, { empty: true });
  assert.equal(asked[1].isCurrent(), false);
});

test('3 choosing files: several, the same one again, Ctrl+U where it makes sense', async () => {
  const u = uploads();
  const tab = await openTab({ hosts: u.host });
  let picks = 0;
  const input = tab.$('fileInput');
  input.addEventListener('click', () => { picks += 1; });
  input.files = [file('a'), file('b')];
  input.value = 'C:\\fakepath\\a';
  input.dispatchEvent(new Event('change'));
  assert.equal(input.value, '');
  await tab.tick(0);
  assert.equal(u.jobs.length, 2);
  const doc = tab.win.document;
  eq(pressKey(doc.body, 'u', { ctrlKey: true }).defaultPrevented, true);
  pressKey(doc.body, 'U', { metaKey: true });
  assert.equal(picks, 2);
  tab.$('plusBtn').disabled = true;
  eq(pressKey(doc.body, 'u', { ctrlKey: true }).defaultPrevented, false);
  tab.$('plusBtn').disabled = false;
  input.focus();
  pressKey(input, 'u', { ctrlKey: true });
  assert.equal(picks, 2);
});

test('L3-7 changing the chat keeps the files and sends nothing', async () => {
  const tab = await openTab();
  tab.win.NaotaAttach.addBrainFile({ path: '/k/a.md', name: 'a.md' });
  await tab.win.NaotaSessions.open('khac', null, { empty: true });
  eq([cards(tab).length, tab.messages().length], [1, 0]);
});

// ---- section 4: the plus menu -----------------------------------------------------------------
async function menuTab(o) {
  const tab = await openTab(o);
  const r = tab.server.routes;
  r['/files/search'] = (f) => ({ body: { items: f.url.includes('only_dirs') ? [{ name: 'tet', path: 'du-an/tet', type: 'dir' }, { name: '.git', path: '.git' }] : [{ name: 'bang-gia.md', path: 'kho/bang-gia.md', type: 'file' }, { name: 'ao.png', path: 'kho/ao.png', type: 'file' }] } });
  r['/files/resolve'] = (f) => ({ body: { ok: true, path: `D:/nao/${decodeURIComponent(f.url.split('path=')[1])}`, name: f.url.split('%2F').pop(), size: 9, kind: 'x' } });
  r['/connect/health'] = () => ({ body: { health: { 1: { ok: true }, 2: { ok: false, message: 'hết hạn' }, 3: { ok: false, kind: 'starting' } } } });
  r['/connect/catalog'] = () => ({ body: { catalog: [{ id: 'gm', name: 'Gmail' }], connections: [{ id: 1, connector_id: 'gm' }, { id: 2, label: 'Kho' }, { id: 3, name: 'Lịch' }] } });
  r['/agents'] = () => ({ body: { agents: [{ slug: 'viet-bai', name: 'Viết bài', role: 'viết' }] } });
  r['/workflows'] = () => ({ body: [{ slug: 'dang', name: 'Đăng', status: 'active' }, { slug: 'cu', name: 'Cũ', status: 'draft' }] });
  return { tab, open: async () => { tab.$('plusBtn').click(); await tab.tick(0); }, pick: async (name) => { tab.$('plusMenu').querySelectorAll('.hopc-mi').find((x) => x.textContent.includes(name)).click(); await tab.tick(0); } };
}

test('4 entries in order, others may register, a broken one harms nobody (L3-9)', async () => {
  let ran = 0;
  const { tab, open, pick } = await menuTab();
  const menu = tab.win.NaotaComposerMenu;
  menu.register({ id: 'plan', order: 45, label: 'kế hoạch', hint: () => { throw new Error('x'); }, run: () => { throw new Error('y'); } });
  menu.register({ id: 'dem', order: 70, label: 'cũ', run() {} });
  menu.register({ id: 'dem', order: 70, label: 'đếm', run: () => { ran += tab.$('plusMenu').hidden ? 1 : 100; } });
  await open();
  eq(rows(tab), ['cp.attach', 'cp.pin_folder', 'cp.brain_file', 'cp.commands', 'kế hoạch', 'cp.connections', 'cp.partners', 'đếm']);
  eq(tab.$('plusMenu').querySelectorAll('.hopc-mi-nhac').map((x) => x.textContent), ['Ctrl+U', '/', 'cp.conn_bad 1']);
  eq([tab.$('plusBtn').getAttribute('aria-expanded'), menu.isOpen(), menu.list.length], ['true', true, 8]);
  await pick('kế hoạch');
  await open();
  await pick('đếm');
  eq([ran, tab.$('plusBtn').getAttribute('aria-expanded')], [1, 'false']);
  assert.ok(menu.icon.clip.startsWith('<svg'));
  const mac = await openTab({ before(win) { win.navigator.platform = 'MacIntel'; } });
  mac.$('plusBtn').click();
  assert.equal(mac.$('plusMenu').querySelector('.hopc-mi-nhac').textContent, 'Cmd+U');
});

test('4 keyboard: around, back, escape; press outside or again closes', async () => {
  const { tab, open, pick } = await menuTab();
  const doc = tab.win.document;
  await open();
  const all = tab.$('plusMenu').querySelectorAll('button');
  assert.equal(doc.activeElement, all[0]);
  pressKey(all[0], 'ArrowUp');
  assert.equal(doc.activeElement, all[5]);
  pressKey(all[5], 'ArrowDown');
  assert.equal(doc.activeElement, all[0]);
  await pick('cp.connections');
  assert.equal(tab.$('plusMenu').children[0].className, 'hopc-mi hopc-lui');
  pressKey(doc.activeElement, 'ArrowLeft');
  eq([rows(tab).length, doc.activeElement.textContent.includes('cp.connections')], [6, true]);
  await pick('cp.brain_file');
  const field = doc.activeElement;
  assert.equal(field.className, 'hopc-tim');
  pressKey(field, 'ArrowLeft');
  assert.equal(tab.$('plusMenu').querySelector('.hopc-tim'), field);
  pressKey(field, 'Escape');
  eq([tab.win.NaotaComposerMenu.isOpen(), doc.activeElement.id], [false, 'plusBtn']);
  await open();
  tab.area.click();
  assert.equal(tab.win.NaotaComposerMenu.isOpen(), false);
  await open();
  await open();
  assert.equal(tab.win.NaotaComposerMenu.isOpen(), false);
});

test('4 opening closes the model and effort panels', async () => {
  const { tab, open } = await menuTab();
  tab.win.document.body.insertAdjacentHTML('beforeend', '<div id="mbPop"></div><div id="effPop"></div><button id="effBtn" aria-expanded="true"></button>');
  tab.$('effBtn').addEventListener('click', () => tab.$('effBtn').setAttribute('aria-expanded', 'false'));
  await open();
  eq([tab.$('mbPop').hidden, tab.$('effBtn').getAttribute('aria-expanded')], [true, 'false']);
});

test('ex.3 4 a file of the brain: search, attach without uploading, once; late answers lose', async () => {
  const { tab, open, pick } = await menuTab();
  await open();
  await pick('cp.brain_file');
  const field = tab.win.document.activeElement;
  const type = async (q) => { field.value = q; field.dispatchEvent(new Event('input')); await tab.tick(300); };
  const real = tab.server.routes['/files/search'];
  tab.server.routes['/files/search'] = () => new Promise((ok) => { tab.clock.set(() => ok({ body: { items: [{ name: 'muộn', path: 'muộn' }] } }), 2000); });
  await type('cũ');
  tab.server.routes['/files/search'] = real;
  await type('bang-gia');
  await tab.tick(3000);
  eq(rows(tab, '.cp-results .hopc-mi'), ['bang-gia.md', 'ao.png']);
  await pick('ao.png');
  eq([tab.win.NaotaComposerMenu.isOpen(), line(tab), cards(tab)[0].querySelector('img').getAttribute('src')], [false, '9 B', '/files/raw?brain=brain&path=kho%2Fao.png']);
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/kho/ao.png', name: 'ao.png' });
  assert.equal(cards(tab).length, 1);
  tab.server.routes['/files/resolve'] = () => ({ status: 500, body: {} });
  await open();
  await pick('cp.brain_file');
  tab.win.document.activeElement.value = 'x';
  tab.win.document.activeElement.dispatchEvent(new Event('input'));
  await tab.tick(300);
  await pick('bang-gia');
  assert.ok(flat(tab.$('attachBar')).includes('cp.brain_failed'));
});

test('ex.7 4 connections with their dots, partners at the caret, commands', async () => {
  const { tab, open, pick } = await menuTab();
  await open();
  await pick('cp.connections');
  eq(rows(tab), ['cp.connections', 'Gmail', 'Kho', 'Lịch', 'cp.conn_open']);
  eq(tab.$('plusMenu').querySelectorAll('.hopc-cham').map((x) => x.className.split('chamhop-')[1]), ['ok', 'bad', 'unknown']);
  eq(tab.$('plusMenu').querySelectorAll('.hopc-mi-nhac').map((x) => x.textContent), ['hết hạn']);
  await pick('cp.conn_open');
  eq(tab.called('go'), [['go', 'connections']]);
  tab.type('nhờ ');
  await open();
  await pick('cp.partners');
  eq(rows(tab), ['cp.partners', 'Viết bài', 'Đăng']);
  await pick('Viết bài');
  eq([tab.box(), tab.$('chatInput').selectionStart], ['nhờ /agent-viet-bai ', 'nhờ /agent-viet-bai '.length]);
  let inputs = 0;
  tab.$('chatInput').addEventListener('input', () => { inputs += 1; });
  tab.type('nhờ');
  await open();
  await pick('cp.commands');
  eq([tab.box(), inputs], ['nhờ /', 2]);
  tab.server.web = false;
  await open();
  await pick('cp.connections');
  eq(rows(tab), ['cp.connections', 'cp.conn_open']);
});

// ---- section 5: the folder ------------------------------------------------------------------------
function folderServer(tab) {
  const s = { pin: null, posts: [] };
  tab.server.routes['/files/list'] = (f) => {
    const at = decodeURIComponent(f.url.split('path=')[1] || '');
    const items = { '': [{ name: 'du-an', type: 'dir', dirs: true }, { name: 'node_modules', type: 'dir' }, { name: '.an', type: 'dir' }, { name: 'a.md', type: 'file' }], 'du-an': [{ name: 'tet', type: 'dir', path: 'du-an/tet', dirs: false }] }[at] || [];
    return { body: { items, path: at, home: 'D:/nao' } };
  };
  tab.server.routes['/coding/session/'] = (f) => {
    if (f.method === 'POST') {
      s.posts.push(f.body.path);
      if (s.refuse) return { status: 400, body: { ok: false, error: s.refuse } };
      s.pin = f.body.path;
    }
    return { body: { ok: true, folder: s.pin ? { name: s.pin.split('/').pop(), path: `D:/nao/${s.pin}`, exists: !s.gone } : null, in_brain: !s.outside, extra_folders: s.extra || [] } };
  };
  return s;
}

test('5 the panel: browse, enter, back, pin here, unpin, refused, nothing hidden offered', async () => {
  const { tab, open, pick } = await menuTab();
  const s = folderServer(tab);
  await tab.win.NaotaSessions.open('chat-a', null, { empty: true });
  await tab.tick(0);
  await open();
  await pick('cp.pin_folder');
  const results = () => rows(tab, '.cp-results .hopc-mi');
  eq(results(), ['du-an']);
  tab.$('plusMenu').querySelector('.hopc-vao').click();
  await tab.tick(0);
  eq(results(), ['‹ cp.pin_top', 'cp.pin_here du-an', 'tet']);
  eq(tab.$('plusMenu').querySelectorAll('.hopc-vao').length, 0);
  await pick('tet');
  eq([s.posts, tab.win.NaotaComposerMenu.isOpen(), tab.win.document.activeElement.id], [['du-an/tet'], false, 'chatInput']);
  eq([flat(tab.$('pinChip')), tab.$('hopcCanh2').firstChild.id, tab.$('hopcCanh2').hidden], ['tet', 'pinChip', false]);
  eq(tab.events.filter((e) => e[0] === 'pinned-folder-changed').pop()[1].folder.name, 'tet');
  await open();
  assert.equal(tab.$('plusMenu').querySelectorAll('.hopc-mi')[1].querySelector('.hopc-mi-nhac').textContent, 'tet');
  await pick('cp.pin_folder');
  eq([tab.$('plusMenu').querySelector('.hopc-ghim-current').disabled, rows(tab).includes('cp.pin_unpin')], [true, true]);
  s.refuse = 'không được <b>đâu</b>';
  await pick('du-an');
  eq([tab.$('plusMenu').querySelector('.hopc-ghim-loi').textContent, tab.win.NaotaComposerMenu.isOpen()], [s.refuse, true]);
  s.refuse = '';
  const field = tab.$('plusMenu').querySelector('.hopc-tim');
  field.value = 'tet';
  field.dispatchEvent(new Event('input'));
  await tab.tick(300);
  eq([results(), tab.$('plusMenu').querySelector('.cp-results .hopc-mi-nhac').textContent], [['tet'], 'du-an/tet']);
  await pick('cp.pin_unpin');
  eq([s.posts.pop(), tab.$('pinChip'), tab.$('hopcCanh2').hidden], ['', null, true]);
});

test('5 the chip: gone, outside, extra folders, cut names, together with the repository chip', async () => {
  for (const [narrow, n] of [[true, 28], [false, 44]]) {
    const { tab } = await menuTab({ media: () => narrow });
    const s = folderServer(tab);
    Object.assign(s, { pin: 't'.repeat(80), gone: true, extra: ['x', 'y'] });
    tab.$('hopcCanh2').insertAdjacentHTML('beforeend', '<span id="ghChip"></span>');
    await tab.win.NaotaSessions.open('chat-a', null, { empty: true });
    await tab.tick(0);
    const chip = tab.$('pinChip');
    eq([chip.querySelector('.hopc-ghim-mo').children[1].textContent, chip.classList.contains('hopc-ghim-gone'), chip.querySelector('.hopc-ghim-them').textContent], [`${'t'.repeat(n)}…`, true, '+2']);
    const title = chip.querySelector('.hopc-ghim-mo').getAttribute('title');
    assert.ok(title.includes('t'.repeat(80)) && title.includes('cp.pin_gone') && title.includes('cp.pin_extra x, y'));
    eq([tab.$('hopcCanh2').classList.contains('is-two'), tab.$('hopcCanh2').children[0].id], [true, 'pinChip']);
    Object.assign(s, { gone: false, outside: true });
    await tab.win.NaotaPinnedFolder.refresh();
    assert.ok(tab.$('pinChip').querySelector('.hopc-ghim-mo').getAttribute('title').includes('cp.pin_outside'));
    chip.querySelector('.hopc-ghim-mo').click();
    tab.win.t = (k) => `EN ${k}`;
    tab.win.dispatchEvent(new tab.win.CustomEvent('naota:i18n'));
    assert.equal(tab.$('pinChip').querySelector('.hopc-ghim-x').getAttribute('title'), 'EN cp.pin_unpin');
  }
});

test('5 a choice made in an empty chat: shown at once; dropped by another brain or an old chat; refused says why', async () => {
  const { tab } = await menuTab();
  const s = folderServer(tab);
  const P = tab.win.NaotaPinnedFolder;
  assert.equal(P.claimPending('x'), null);
  await P.pin('du-an/tet');
  eq([flat(tab.$('pinChip')), s.posts], ['tet', []]);
  tab.app.brainChanged('khac');
  assert.equal(tab.$('pinChip'), null);
  await P.pin('du-an/tet');
  await tab.win.NaotaSessions.open('cu', null, { empty: true });
  await tab.tick(0);
  eq([tab.$('pinChip'), P.claimPending('cu')], [null, null]);
  await tab.win.NaotaSessions.new();
  await P.pin('du-an/tet');
  s.refuse = 'thư mục mất rồi';
  await tab.send('liệt kê');
  eq([tab.messages().length, tab.$('pinChip'), flat(tab.$('attachBar'))], [1, null, 'thư mục mất rồi']);
});

test('5 a late answer of another chat does not change the chip; a group uses the same panel', async () => {
  const { tab } = await menuTab();
  folderServer(tab).pin = 'mot';
  const slow = tab.server.routes['/coding/session/'];
  tab.server.routes['/coding/session/cham'] = (f) => new Promise((ok) => { tab.clock.set(() => ok(slow(f)), 3000); });
  const routes = tab.server.routes;
  tab.server.routes = { '/coding/session/cham': routes['/coding/session/cham'], '/coding/session/nhanh': () => ({ body: { folder: null } }), ...routes };
  tab.win.NaotaSessions.open('cham', null, { empty: true });
  tab.win.NaotaSessions.open('nhanh', null, { empty: true });
  await tab.tick(5000);
  assert.equal(tab.$('pinChip'), null);
  const picked = [];
  let closed = 0;
  const frame = tab.win.document.createElement('div');
  tab.win.document.body.appendChild(frame);
  tab.win.NaotaPinnedFolder.panelFor({ brain: () => 'nhóm', current: () => ({ name: 'n', path: 'D:/n' }), pin: async (p) => { picked.push(p); return ''; }, focus: () => { closed += 10; } })(frame, { close: () => { closed += 1; } });
  await tab.tick(0);
  assert.ok(tab.server.asked('/files/list').pop().url.includes(`brain=${encodeURIComponent('nhóm')}`));
  frame.querySelector('.cp-results .hopc-mi').click();
  await tab.tick(0);
  eq([picked, closed], [['du-an'], 11]);
});

// ---- the folder dialog ------------------------------------------------------------------------------
async function dialog(o) {
  const { tab } = await menuTab();
  tab.server.routes['/browse/starts'] = () => ({ body: { diem: [{ ten: 'Não', duong_dan: 'D:/nao', ghi_chu: 'brain', git: true }, { ten: 'D:', duong_dan: 'D:/', ghi_chu: 'drive' }] } });
  tab.server.routes['/browse?'] = (f) => {
    const at = decodeURIComponent(f.url.split('path=')[1]);
    if (at === 'D:/hỏng') return { body: { error: 'không vào được' } };
    return { body: { path: at || 'C:/nha', parent: at === 'D:/nao' ? '' : at === 'D:/' ? null : 'D:/nao', dirs: at === 'D:/web' ? [] : [{ name: 'shop', path: 'D:/nao/shop', md: 12, git: true }] } };
  };
  const chosen = [];
  tab.win.NaotaFolderPicker.open({ tieuDe: 'Chọn', chon: (p) => { chosen.push(p); return tab.no || ''; }, ...o });
  await tab.tick(0);
  const M = () => tab.$('fpModal');
  return { tab, chosen, M, list: () => M().querySelectorAll('.fm-row').map((r) => r.querySelector('.fm-name').textContent.trim()), row: async (i) => { M().querySelectorAll('.fm-row')[i].click(); await tab.tick(0); } };
}

test('5 the dialog: starts, in, up, marks, notes counted only when asked', async () => {
  const d = await dialog({ demMd: true });
  eq([d.M().className, d.M().children[0].getAttribute('role'), d.M().children[0].getAttribute('aria-modal')], ['hop-phu2 open', 'dialog', 'true']);
  eq([d.list(), d.M().querySelectorAll('.fm-md').map((x) => x.textContent), d.M().querySelector('.fm-use').disabled], [['Não', 'D:'], ['fp.start_brain', 'fp.start_drive'], true]);
  await d.row(0);
  eq([d.list(), d.M().querySelector('.fp-go').value, d.M().querySelectorAll('.fm-md').map((x) => x.textContent)], [['fp.up', 'shop'], 'D:/nao', ['fp.git']]);
  assert.ok(d.M().innerHTML.includes('folder-git') && d.tab.server.asked('/browse?')[0].url.includes('md=1'));
  await d.row(1);
  assert.ok(d.M().querySelectorAll('.fm-row')[0].classList.contains('up'));
  await d.row(0);
  await d.row(0);
  eq(d.list(), ['Não', 'D:']);
  const plain = await dialog({ batDau: 'D:/nao' });
  assert.ok(plain.tab.server.asked('/browse?')[0].url.includes('md=0'));
  eq(plain.M().querySelector('.fp-go').value, 'D:/nao');
});

test('ex.6 5 the dialog: paste and use without Enter, refused stays, typing is not overwritten, one at a time', async () => {
  const d = await dialog();
  const field = d.M().querySelector('.fp-go');
  const type = (v) => { field.value = v; field.dispatchEvent(new Event('input')); };
  d.tab.server.delay = 0;
  type('D:/web/shop');
  d.tab.no = 'không được';
  const use = () => d.M().querySelector('.fm-use');
  use().click();
  use().click();
  await d.tab.tick(0);
  eq([d.chosen, d.M().querySelector('.fm-hint').textContent, d.M().querySelector('.fm-hint').classList.contains('fm-hint-loi')], [['D:/web/shop'], 'không được', true]);
  const starts = d.tab.server.routes['/browse?'];
  d.tab.server.routes['/browse?'] = (f) => new Promise((ok) => { d.tab.clock.set(() => ok(starts(f)), 500); });
  pressKey(field, 'Enter', { isComposing: true });
  pressKey(field, 'Enter', { repeat: true });
  assert.equal(d.tab.server.asked('/browse?').length, 0);
  type('D:/web');
  pressKey(field, 'Enter');
  type('D:/web/dang-go');
  await d.tab.tick(600);
  eq([field.value, d.M().querySelector('.fm-hint').textContent], ['D:/web/dang-go', 'fp.empty']);
  type('D:/hỏng');
  pressKey(field, 'Enter');
  await d.tab.tick(600);
  assert.equal(d.M().querySelector('.fm-hint').textContent, 'không vào được');
  d.tab.server.web = false;
  pressKey(field, 'Enter');
  await d.tab.tick(600);
  assert.equal(d.M().querySelector('.fm-hint').textContent, 'app.err_net');
  d.tab.server.web = true;
  d.tab.win.NaotaFolderPicker.open({ tieuDe: 'Hai', chon: () => '' });
  assert.equal(d.tab.win.document.querySelectorAll('#fpModal').length, 1);
  pressKey(d.M().querySelector('.fp-go'), 'Escape');
  assert.equal(d.M(), null);
  await d.tab.tick(1000); // late answers find nothing to change
  d.tab.win.NaotaFolderPicker.open({ chon: () => '' });
  d.M().click();
  assert.equal(d.M(), null);
});

test('5 choosing outside the brain opens the dialog at the pinned folder and pins the answer', async () => {
  const { tab, open, pick } = await menuTab();
  const s = folderServer(tab);
  s.pin = 'du-an';
  tab.server.routes['/browse?'] = () => ({ body: { path: 'D:/nao/du-an', parent: null, dirs: [] } });
  await tab.win.NaotaSessions.open('a', null, { empty: true });
  await tab.tick(0);
  await open();
  await pick('cp.pin_folder');
  await pick('cp.pin_browse');
  assert.ok(tab.server.asked('/browse?')[0].url.endsWith(encodeURIComponent('D:/nao/du-an')));
  const field = tab.$('fpModal').querySelector('.fp-go');
  field.value = 'E:/ngoai';
  field.dispatchEvent(new Event('input'));
  tab.$('fpModal').querySelector('.fm-use').click();
  await tab.tick(0);
  eq([s.posts, tab.$('fpModal'), tab.called('brainSelect').length, tab.win.document.activeElement.id], [['E:/ngoai'], null, 0, 'chatInput']);
});

// ---- section 8: what can be read off the style sheet --------------------------------------------------
test('L3-3 8 the style sheet carries the measured rules', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'chat-frame.css'), 'utf8');
  for (const part of ['min-width: 44px; min-height: 44px', 'min-height: 40px', 'min-height: 36px', 'min-width: 32px; min-height: 32px', 'max(16px, 1em)', 'prefers-reduced-motion', 'overscroll-behavior: contain', 'overflow-wrap: anywhere']) assert.ok(css.includes(part), part);
  assert.equal(/#[0-9a-f]{3,8}\s*[;,)]/i.test(css), false, 'colours come from the page');
});

test('12 the files: Node can load them, nothing runs at load, one object each, no banned characters', () => {
  const dir = path.join(__dirname, '..', '..', 'dashboard');
  for (const lang of ['vi', 'en']) {
    const words = JSON.parse(fs.readFileSync(path.join(dir, 'i18n', `${lang}.json`), 'utf8'));
    for (const key of ['chat.files_lost_on_reload', 'chat.att_remove', 'fp.close']) assert.ok(words[key], `${lang} ${key}`);
  }
  const ours = ['attach-tray', 'chat-actions', 'chat-base', 'chat-blocks', 'chat-composer', 'chat-frame', 'chat-history', 'chat-intake', 'chat-link',
    'chat-outbox', 'chat-records', 'chat-room', 'chat-sender', 'chat-turns', 'chat-view', 'composer-menu', 'folder-picker', 'pinned-folder'];
  for (const name of ours.map((n) => `${n}.js`)) {
    const text = fs.readFileSync(path.join(dir, name), 'utf8');
    eq([text.includes('\u2014'), /\beval\(/.test(text), /lang(uage)?\s*===/.test(text), text.split('\n').length < 900], [false, false, false, true], name);
    eq((text.match(/^ {2}else root\.Naota\w+ =/gm) || []).length, 1, name);
    assert.doesNotThrow(() => load(name));
  }
});

test('12 in a browser: plain scripts in the order of cach-noi.md, one name each, one start', async () => {
  const vm = require('node:vm');
  const { createWindow, createClock, createStore, Server } = require('./chat_frame_kit.js');
  const order = ['chat-base', 'chat-blocks', 'chat-link', 'chat-outbox', 'chat-records', 'chat-view', 'chat-room', 'chat-turns', 'chat-sender', 'chat-intake', 'chat-history', 'chat-actions', 'chat-composer', 'attach-tray', 'composer-menu', 'pinned-folder', 'folder-picker', 'chat-frame'];
  const clock = createClock(1.8e12);
  const server = new Server(clock);
  const win = createWindow({ clock, storage: createStore(), session: createStore() });
  win.window = win;
  win.WebSocket = server.sock(win);
  win.fetch = (u, i) => server.fetch(u, i);
  const { document } = win;
  delete win.document; // loading may not touch the page
  const ctx = vm.createContext(win);
  for (const name of order) {
    const had = new Set(Object.keys(win).filter((k) => k.startsWith('Naota')));
    vm.runInContext(fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', `${name}.js`), 'utf8'), ctx);
    eq(Object.keys(win).filter((k) => k.startsWith('Naota') && !had.has(k)).length, 1, name);
  }
  win.document = document;
  win.NaotaComposerMenu.register({ id: 'som', order: 1, label: 'sớm', run() {} });
  const first = win.NaotaChatFrame.start({});
  assert.equal(win.NaotaChatFrame.start({}), first);
  eq([typeof win.NaotaChatFrame.voice.send, win.NaotaChatFrame.lastAnswer()], ['function', null]);
  await clock.tick(10);
  eq([server.socks.length, win.NaotaWsOpen(), win.NaotaComposerMenu.list.length], [1, true, 7]);
  // With nothing handed in at all, a message still goes and its answer still shows.
  document.getElementById('chatInput').value = 'chào';
  win.NaotaSend('');
  await clock.tick(10);
  server.answer(win.NaotaSessions.current(), 'dạ');
  await clock.tick(10);
  eq(document.querySelectorAll('#chatArea .bubble').map((b) => b.textContent), ['chào', 'dạ']);
});
