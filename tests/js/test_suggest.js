// Tests for suggest.js. Run: node test_suggest.js
// Each test name starts with the code of mo-ta.md it covers: B1..B20 (section 9), S1..S7 (sections 1 to 7),
// E1..E5 (examples), LOOK (the "visible today" table), CONTRACT, PACE, LAW (general rules), OLD (old data).
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const MOD = path.join(__dirname, '../../dashboard/suggest.js');
const CSS = fs.readFileSync(path.join(__dirname, '../../dashboard/suggest.css'), 'utf8');
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const flush = () => new Promise((done) => setImmediate(done));
const eq = assert.strictEqual;

// ---------- a small stand-in for the browser ----------

class Ev {
  constructor(type, init) { Object.assign(this, { type, bubbles: false, defaultPrevented: false }, init); }
  preventDefault() { this.defaultPrevented = true; }
}

class El {
  constructor(tag, doc) {
    Object.assign(this, {
      tagName: tag.toUpperCase(), doc, children: [], parentNode: null, style: {}, css: {}, attrs: {},
      listeners: {}, classes: new Set(), text: '', className: '', value: '', placeholder: '',
      disabled: false, hidden: false, selectionStart: 0, selectionEnd: 0, scrollTop: 0,
      box: { left: 10, top: 20, w: 300, h: 40 },
    });
  }
  get classList() {
    const set = this.classes;
    return { add: (c) => set.add(c), remove: (c) => set.delete(c), contains: (c) => set.has(c) };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  removeEventListener(type, fn) { this.listeners[type] = (this.listeners[type] || []).filter((f) => f !== fn); }
  dispatchEvent(ev) {
    if (!ev.target) ev.target = this;
    (this.listeners[ev.type] || []).slice().forEach((fn) => fn(ev));
    if (ev.bubbles && this.parentNode) this.parentNode.dispatchEvent(ev);
    return !ev.defaultPrevented;
  }
  appendChild(c) { return this.insertBefore(c, null); }
  insertBefore(c, ref) {
    if (c.parentNode) c.parentNode.removeChild(c);
    const at = ref ? this.children.indexOf(ref) : this.children.length;
    this.children.splice(at, 0, c);
    c.parentNode = this;
    return c;
  }
  removeChild(c) { this.children.splice(this.children.indexOf(c), 1); c.parentNode = null; return c; }
  get nextSibling() { return this.parentNode.children[this.parentNode.children.indexOf(this) + 1] || null; }
  get textContent() {
    return this.children.length ? this.children.map((c) => c.textContent).join('') : this.text;
  }
  set textContent(v) { this.children = []; this.text = String(v); }
  focus() { this.doc.activeElement = this; }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  // Geometry: 1px border, 20px lines, 5px padding above and below.
  get offsetLeft() { return this.box.left; }
  get offsetTop() { return this.box.top; }
  get clientLeft() { return 1; }
  get clientTop() { return this.clientLeft; }
  get offsetHeight() { return parseFloat(this.style.height) || this.box.h; }
  get clientHeight() { return this.offsetHeight - 2; }
  get clientWidth() { return this.box.w - 2; }
  // A finger-sized hit area hangs 4px below the text unless the unit switches it off to measure.
  get scrollHeight() {
    const off = this.classes.has('nsg-measure') && /\.nsg-measure \.nsg-take::after \{ display: none; \}/.test(CSS);
    const text = this.tagName === 'TEXTAREA' ? this.value || (this.classes.has('nsg-on') ? '' : this.placeholder) : this.textContent;
    return Math.max(this.clientHeight, text.split('\n').length * 20 + 10 + (off || !this.doc.touch ? 0 : 14));
  }
}

function makeWorld(o) {
  const clock = { now: 0, timers: [], id: 0 };
  clock.tick = (ms) => {
    clock.now += ms;
    const due = clock.timers.filter((t) => t.at <= clock.now);
    clock.timers = clock.timers.filter((t) => t.at > clock.now);
    due.forEach((t) => t.fn());
  };
  const server = {
    calls: [], status: 200,
    settings: 'settings' in o ? o.settings : { enabled: true, live: { wait_ms: 450, max: 5 } },
    reply: () => ({ text: '' }),
  };
  server.posts = () => server.calls.filter((c) => c.url === '/chat/suggest' && c.method === 'POST');
  const doc = { activeElement: null };
  doc.createElement = (tag) => new El(tag, doc);
  const W = { document: doc, listeners: {}, Event: Ev, lang: 'vi', observers: [] };
  const words = {
    vi: { 'sug.use': 'Dùng gợi ý', 'sug.on': 'Đang bật', 'sug.off': 'Đang tắt', 'chat.ph': 'Nhắn cho NAOTA' },
    en: { 'sug.use': 'Use suggestion', 'sug.on': 'On', 'sug.off': 'Off', 'chat.ph': 'Message NAOTA' },
  };
  if (!o.noT) W.t = (key) => words[W.lang][key] || key;
  W.addEventListener = (type, fn) => { (W.listeners[type] = W.listeners[type] || []).push(fn); };
  W.emit = (type) => (W.listeners[type] || []).forEach((fn) => fn(new Ev(type)));
  W.setTimeout = (fn, ms) => { clock.timers.push({ id: ++clock.id, at: clock.now + ms, fn }); return clock.id; };
  W.clearTimeout = (id) => { clock.timers = clock.timers.filter((t) => t.id !== id); };
  W.getComputedStyle = (el) => Object.assign({
    position: 'static', maxHeight: 'none', height: el.offsetHeight + 'px',
    fontFamily: 'Body', fontSize: '15px', lineHeight: '20px', paddingTop: '5px', paddingLeft: '9px',
  }, el.css);
  class Watcher {
    constructor(cb) { this.cb = cb; this.targets = []; W.observers.push(this); }
    observe(t) { this.targets.push(t); }
    disconnect() { this.targets = []; }
  }
  if (!o.basic) {
    W.ResizeObserver = Watcher;
    W.MutationObserver = Watcher;
    W.AbortController = AbortController;
  }
  // The unit must never store anything in the browser.
  Object.defineProperty(W, 'localStorage', { get() { throw new Error('localStorage touched'); } });
  W.fetch = (url, init) => {
    init = init || {};
    const method = init.method || 'GET';
    const call = { url, method, raw: init.body, headers: init.headers || {}, signal: init.signal };
    if (method === 'POST' && url === '/chat/suggest') call.body = JSON.parse(init.body);
    server.calls.push(call);
    if (server.down) return Promise.reject(new Error('offline'));
    const data = url === '/settings' ? { ok: true }
      : method === 'GET' ? server.settings : server.reply(call.body);
    return Promise.resolve(data).then((d) => ({ ok: server.status < 400, status: server.status, json: async () => d }));
  };
  if (o.menu) W.NaotaComposerMenu = laterMenu();
  return { W, clock, server, doc };
}

function boot(o) {
  const world = makeWorld(o || {});
  global.window = world.W;
  delete require.cache[MOD];
  world.S = require(MOD);
  return world;
}

// A composer block: attachment bar, the field, the send button.
function composer(world) {
  const parent = new El('div', world.doc);
  const bar = parent.appendChild(new El('div', world.doc));
  const field = parent.appendChild(new El('textarea', world.doc));
  const send = parent.appendChild(new El('button', world.doc));
  field.placeholder = 'Nhắn cho NAOTA';
  return { parent, bar, field, send };
}

const layerOf = (parent) => parent.children.find((c) => c.className === 'nsg-layer');
const faint = (parent) => {
  const layer = layerOf(parent);
  return !layer || layer.hidden ? '' : layer.children[1].textContent + layer.children[2].textContent;
};
const takeOf = (parent) => layerOf(parent).children[2].children[1];
const key = (name, more) => new Ev('keydown', Object.assign({ key: name }, more));
const same = assert.deepStrictEqual;
const posts = (w) => w.server.posts().length;
const laterMenu = () => ({ items: [], register(item) { this.items.push(item); } });
const svgOf = (px, stroke, d) => `<svg viewBox="0 0 24 24" width="${px}" height="${px}" fill="none" stroke="currentColor" `
  + `stroke-width="${stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="${d}"/></svg>`;
const REPLY = [{ role: 'user', text: 'Làm báo giá đi' }, { role: 'assistant', text: 'Em làm xong rồi anh' }];

function type(field, text) {
  field.value = text;
  field.setSelectionRange(text.length, text.length);
  field.dispatchEvent(new Ev('input', { bubbles: true }));
}

// A page with one attached field, settings already answered.
async function ready(o, opts) {
  const w = boot(o);
  Object.assign(w, composer(w));
  w.flags = { composing: false, quiet: false };
  w.ctl = w.S.attach(Object.assign({
    field: () => w.field, composing: () => w.flags.composing, quiet: () => w.flags.quiet,
  }, opts));
  await flush();
  return w;
}

async function offer(w, sentence, ctl) {
  w.server.reply = () => ({ text: sentence, full: sentence });
  return (ctl || w.ctl).suggest(REPLY);
}

// Type a draft and wait out the pause; returns the number of POSTs so far.
async function pause(w, text, ms) {
  type(w.field, text);
  w.clock.tick(ms || 450);
  await flush();
  return posts(w);
}

// ---------- pure part ----------

test('LAW the pure part runs in Node with no browser', () => {
  delete global.window;
  delete require.cache[MOD];
  const S = require(MOD);
  eq(S.attach, undefined);
  eq(S.restAfter('lam', 'Làm luôn đi em'), ' luôn đi em');
});

test('S2 B7 no accents, no case, d-stroke is d, loose marks match, the cut is exact', () => {
  const S = boot().S;
  eq(S.restAfter('bao gia', 'Báo giá cho khách'), ' cho khách');
  eq(S.restAfter('BÁO GIÁ', 'Báo giá cho khách'), ' cho khách');
  eq(S.prefixEnd('bao gio', 'Báo giá cho khách'), -1);
  eq(S.restAfter('di', 'Đi thôi'), ' thôi');
  eq(S.restAfter('đi', 'Di chuyển'), ' chuyển');
  const loose = 'Báo giá'.normalize('NFD');
  eq(S.restAfter(loose, 'Báo giá cho khách'), ' cho khách');
  eq(S.prefixEnd('ba', loose), 3); // after "a" and its mark, never between them
  eq(S.restAfter('ba', loose), loose.slice(3));
  eq(S.prefixEnd('bá', 'Báo'), 2);
  eq(S.restAfter('ok 👍', 'OK 👍 nhé'), ' nhé');
  eq(S.prefixEnd('', 'Làm đi'), 0);
});

test('B7 typed text as long as the sentence, or longer, leaves nothing faint', () => {
  const S = boot().S;
  same([S.prefixEnd('lam d', 'Làm đi'), S.restAfter('lam d', 'Làm đi')], [5, 'i']);
  same([S.prefixEnd('lam di', 'Làm đi'), S.restAfter('lam di', 'Làm đi')], [6, '']);
  same([S.prefixEnd('lam di em', 'Làm đi'), S.restAfter('lam di em', 'Làm đi')], [-1, '']);
});

test('LAW folding works for any accented Latin text, not only Vietnamese', () => {
  const S = boot().S;
  eq(S.restAfter('creme brulee', 'Crème brûlée, merci'), ', merci');
  eq(S.restAfter('uber', 'Über uns'), ' uns');
  eq(S.restAfter('smorgas', 'Smörgåsbord'), 'bord');
  eq(S.restAfter('istan', 'İstanbul'), 'bul');
  eq(S.fold('ĐƯỜNG Đi'), 'duong di');
});

test('B8 one word is the blanks in front plus the next word', () => {
  const S = boot().S;
  same([' khách bản giá', 'ửi khách', '  ', ''].map(S.nextWord), [' khách', 'ửi', '  ', '']);
});

test('B8 Tab takes all, right arrow one word, modifiers and composing keep the old meaning', () => {
  const S = boot().S;
  const k = (more) => S.keyAction(Object.assign({ key: 'Tab', rest: ' đi', atEnd: true }, more));
  same([k(), k({ atEnd: false }), k({ key: 'ArrowRight' })], ['all', 'all', 'word']);
  eq(k({ key: 'ArrowRight', atEnd: false }), '');
  for (const mod of ['ctrlKey', 'shiftKey', 'altKey', 'metaKey', 'composing']) {
    same([k({ [mod]: true }), k({ key: 'ArrowRight', [mod]: true })], ['', ''], mod);
  }
  for (const other of [{ rest: '' }, { key: 'Enter' }, { key: 'ArrowLeft' }]) eq(k(other), '');
});

test('B2 context: owner roles, empty messages dropped, last six, long text keeps its end', () => {
  const S = boot().S;
  const roles = S.buildContext(['user', 'owner', 'assistant', 'naota', 'system', undefined]
    .map((role) => ({ role, text: 'x' }))).map((m) => m.role);
  same(roles, ['user', 'user', 'assistant', 'assistant', 'assistant', 'assistant']);
  const mixed = [];
  for (let i = 1; i <= 8; i++) mixed.push({ role: 'user', text: 'tin ' + i }, { role: 'assistant', text: '  ' });
  mixed.push({ role: 'assistant', text: '' }, { role: 'assistant' }, null);
  same(S.buildContext(mixed).map((m) => m.text), [3, 4, 5, 6, 7, 8].map((i) => 'tin ' + i));
  same(S.buildContext('nothing'), []);
  for (const [role, tail] of [['assistant', 1800], ['owner', 500]]) { // imposed
    const kept = (text) => S.buildContext([{ role, text }])[0].text;
    for (const more of ['', 'z']) eq(kept(more + 'a' + 'b'.repeat(tail - 1)), 'a' + 'b'.repeat(tail - 1));
    eq(kept('x👍' + 'b'.repeat(tail - 1)), '👍' + 'b'.repeat(tail - 1)); // whole characters, never half an emoji
    eq(kept('x' + '👍'.repeat(tail)), '👍'.repeat(tail));
  }
});

test('B2 hidden blocks and runs of blanks never use up the room of the real words', () => {
  const S = boot().S;
  const block = '<!-- CARD: ' + 'x'.repeat(2000) + '\n -->';
  const kept = (text) => S.buildContext([{ role: 'assistant', text }]).map((m) => m.text);
  same(kept('Anh muốn bản nào?\n\n' + block), ['Anh muốn bản nào?']);
  const words = 'chữ '.repeat(500).trim(); // 1999 characters
  same(kept(words.replace(/ /g, ' \n ') + block + ' hết ' + block), [(words + ' hết').slice(-1800)]);
  same([kept('một' + block + 'hai'), kept('còn <!-- dở')], [['một hai'], ['còn <!-- dở']]);
  same(kept(block), []); // nothing a reader sees: an empty message
});

test('LAW other scripts match letter for letter, composed or with loose marks', () => {
  const S = boot().S;
  for (const [typed, s] of [['か', 'がんばって'], ['が', 'かんぱい'], ['ハ', 'パン'], ['и', 'йод'], ['하', '한국']]) {
    same([S.prefixEnd(typed, s), S.prefixEnd(typed, s.normalize('NFD'))], [-1, -1], typed + ' / ' + s);
  }
  for (const form of ['NFC', 'NFD']) eq(S.restAfter('が'.normalize(form), 'がんばって'), 'んばって');
  same([S.restAfter('が', 'がん'.normalize('NFD')), S.restAfter('한'.normalize('NFD'), '한국')], ['ん', '국']);
  eq(S.restAfter('ПРИ', 'Привет'), 'вет'); // letter case is still ignored
});

test('B5 a draft answer: full when it starts with the draft, else draft plus text', () => {
  const S = boot().S;
  eq(S.completionFrom('chi danh dau', { text: ' thoi', full: 'Chỉ đánh dấu thôi' }), 'Chỉ đánh dấu thôi');
  eq(S.completionFrom('chi danh dau', { text: ' thôi', full: 'Đánh dấu thôi' }), 'chi danh dau thôi');
  eq(S.completionFrom('chi danh dau', { text: ' thôi' }), 'chi danh dau thôi');
  eq(S.completionFrom('chi', { text: '', full: 'Chỉ đánh dấu thôi' }), '');
  eq(S.completionFrom('chi', null), '');
});

test('B1 pace as the server reports it, defaults when a value is missing', () => {
  const S = boot().S;
  same([S.normalizeLive(null), S.normalizeLive(undefined)], [null, null]);
  same([{ wait_ms: 1200, max: 12 }, { wait_ms: 450, max: 5 }].map(S.normalizeLive), [{ wait: 1200, max: 12 }, { wait: 450, max: 5 }]);
  same(S.normalizeLive({}), { wait: 450, max: 5 });
  same(S.normalizeLive({ wait_ms: 0, max: 0 }), { wait: 450, max: 0 });
});

test('S6 ask while typing only at the end of a one-line draft of 2 to 200 characters', () => {
  const S = boot().S;
  same([S.limits.MAX_DRAFT, S.limits.MAX_MESSAGES], [200, 6]);
  const ok = (more) => {
    const s = Object.assign({ enabled: true, live: { wait: 450, max: 5 }, hasContext: true, value: 'gui', count: 0 }, more);
    if (!('selStart' in s)) s.selStart = s.selEnd = s.value.length;
    return S.shouldAsk(s);
  };
  for (const yes of [{}, { value: 'x'.repeat(200) }, { value: 'ok' }, { count: 4 }]) eq(ok(yes), true, JSON.stringify(yes));
  for (const no of [{ value: 'x'.repeat(201) }, { value: 'o' }, { value: ' o ' }, { value: 'gui\nkhach' },
    { selStart: 2, selEnd: 2 }, { selStart: 0, selEnd: 3 }, { composing: true }, { quiet: true }, { disabled: true },
    { offered: true }, { asked: true }, { enabled: false }, { live: null }, { hasContext: false }, { count: 5 }]) {
    eq(ok(no), false, JSON.stringify(no));
  }
});

// ---------- examples of section 8 ----------

test('E1 empty field, Tab: the field holds the sentence and nothing is sent', async () => {
  const w = await ready();
  eq(await offer(w, 'Làm luôn đi em'), 'Làm luôn đi em');
  same([faint(w.parent), w.field.value], ['Làm luôn đi em', '']);
  same([w.ctl.handleKey(key('Tab')), faint(w.parent), w.field.value, posts(w)], [true, '', 'Làm luôn đi em', 1]);
});

test('S2 a whole suggestion then a pause: one ask, empty hint, the continuation is faint', async () => {
  const takes = {
    tab: (w) => w.ctl.handleKey(key('Tab')),
    arrow: (w) => { for (let i = 0; i < 4; i++) w.ctl.handleKey(key('ArrowRight')); },
    click: (w) => takeOf(w.parent).dispatchEvent(new Ev('click')),
    typed: (w) => type(w.field, 'Làm luôn đi em'),
  };
  for (const [how, take] of Object.entries(takes)) {
    const w = await ready();
    await offer(w, 'Làm luôn đi em');
    w.server.reply = () => ({ text: ' và báo anh', full: 'Làm luôn đi em và báo anh' });
    take(w);
    same(w.clock.timers.map((t) => t.at - w.clock.now), [450], how); // one shot, at the server's pace
    w.clock.tick(450);
    await flush();
    const body = w.server.posts()[1].body;
    same([posts(w), body.draft, body.hint, faint(w.parent)], [2, 'Làm luôn đi em', '', ' và báo anh'], how);
  }
});

test('S2 S3 nothing to continue: not asked again, deleting still brings the faint text back', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  w.server.reply = () => ({ text: '' });
  eq(await pause(w, 'Làm luôn đi em'), 2);
  same([await pause(w, 'Làm luôn', 5000), faint(w.parent)], [2, ' đi em']);
  eq(await pause(w, 'Làm luôn đi em', 5000), 2);
  same([await pause(w, 'Làm luôn đi em '), w.server.posts()[2].body.hint], [3, '']); // a blank changes no direction
  same([await pause(w, 'khac'), w.server.posts()[3].body.hint], [4, 'Làm luôn đi em']);
});

test('B4 S2 continuing a whole suggestion obeys the count and the silence', async () => {
  const w = await ready({ settings: { enabled: true, live: { wait_ms: 450, max: 1 } } });
  await offer(w, 'Làm đi');
  w.flags.quiet = true;
  eq(await pause(w, 'Làm đi', 5000), 1);
  w.flags.quiet = false;
  w.server.reply = () => ({ text: ' nhé' });
  eq(await pause(w, 'Làm đi'), 2);
  w.ctl.handleKey(key('Tab')); // the completion is whole now, but the turn's only ask is used
  same([w.field.value, w.clock.timers.length], ['Làm đi nhé', 0]);
});

test('B6 B12 an emptied field offers the reply suggestion, never the deleted draft', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  w.server.reply = () => ({ text: ' cho chị Hoa trước nhé', full: 'Gửi cho chị Hoa trước nhé' });
  eq(await pause(w, 'gui'), 2);
  type(w.field, '');
  same([faint(w.parent), w.ctl.pending(), w.field.placeholder], Array(3).fill('Làm luôn đi em'));
  same([await pause(w, 'gui', 5000), faint(w.parent)], [2, ' cho chị Hoa trước nhé']);
  w.server.reply = () => ({ text: '' });
  await w.ctl.suggest(REPLY); // a turn without a suggestion
  w.server.reply = () => ({ text: ' cho chị Hoa', full: 'Gửi cho chị Hoa' });
  same([await pause(w, 'gui'), faint(w.parent)], [4, ' cho chị Hoa']);
  type(w.field, '');
  same([faint(w.parent), w.field.placeholder, w.ctl.handleKey(key('Tab'))], ['', 'Nhắn cho NAOTA', false]);
});

test('E2 typing "lam" shows the rest, Tab gives the accented sentence, no server call', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  eq(await pause(w, 'lam', 5000), 1);
  same([layerOf(w.parent).children[0].textContent, faint(w.parent)], ['lam', ' luôn đi em']);
  same([w.ctl.handleKey(key('Tab')), w.field.value], [true, 'Làm luôn đi em']);
});

test('E3 S1 faint text is never real text: Enter is not used and the field stays empty', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  const enter = key('Enter');
  same([w.ctl.handleKey(enter), enter.defaultPrevented, w.field.value], [false, false, '']);
});

test('E4 right arrow twice takes two words, the rest stays faint', async () => {
  const w = await ready();
  await offer(w, 'Gửi khách bản giá mới');
  same([w.ctl.handleKey(key('ArrowRight')), w.field.value], [true, 'Gửi']);
  eq(w.ctl.handleKey(key('ArrowRight')), true);
  same([w.field.value, faint(w.parent)], ['Gửi khách', ' bản giá mới']);
  type(w.field, 'gui kh');
  w.ctl.handleKey(key('ArrowRight'));
  eq(w.field.value, 'Gửi khách'); // the suggestion's spelling replaces what was typed
});

test('E5 S4 the faint text follows the field when it moves, resizes or scrolls', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  const box = layerOf(w.parent).style;
  const watcher = (el) => w.W.observers.find((x) => x.targets.includes(el));
  same([box.left, box.top, box.width, box.height], ['11px', '21px', '298px', '38px']);
  w.field.box.top = 80; // an image bar appeared above the field
  w.parent.insertBefore(new El('div', w.doc), w.field);
  watcher(w.parent).cb();
  same([box.top, box.height], ['81px', '38px']); // still clipped to the field: it cannot cover the image
  w.field.box.w = 200;
  watcher(w.field).cb();
  eq(box.width, '198px');
  w.field.box.left = 30;
  w.W.emit('resize');
  eq(box.left, '31px');
  w.field.scrollTop = 12;
  w.field.dispatchEvent(new Ev('scroll'));
  eq(layerOf(w.parent).scrollTop, 12);
});

// ---------- section 9 and the sections it completes ----------

test('B1 on by default, one settings request for the whole page, still on when it fails', async () => {
  const w = boot();
  eq(w.S.isEnabled(), true);
  const first = composer(w).field;
  const second = composer(w).field;
  for (const field of [first, () => second]) w.S.attach({ field });
  await flush();
  same(w.server.calls.map((c) => c.method + ' ' + c.url), ['GET /chat/suggest']);
  const down = boot();
  down.server.down = true;
  down.S.attach({ field: composer(down).field });
  await flush();
  eq(down.S.isEnabled(), true);
});

test('B1 a live key in any answer changes the pace at once, no key keeps it, null stops it', async () => {
  const w = await ready({ settings: { enabled: true, live: null } });
  w.server.reply = (body) => (body.draft ? { text: '' } : { text: 'Làm đi', live: { wait_ms: 1200, max: 12 } });
  await w.ctl.suggest(REPLY);
  eq(await pause(w, 'gui', 1199), 1);
  w.clock.tick(1);
  await flush();
  eq(posts(w), 2); // asked exactly at 1200 ms
  eq(await pause(w, 'gui k', 1200), 3); // the answer had no live key: same pace
  w.server.reply = () => ({ text: '', live: null });
  eq(await pause(w, 'gui kh', 1200), 4);
  eq(await pause(w, 'gui kha', 5000), 4); // live typing is over
});

test('OLD settings answers of earlier servers: missing keys mean on, no live typing', async () => {
  const bare = await ready({ settings: {} });
  eq(bare.S.isEnabled(), true);
  await offer(bare, 'Làm đi');
  eq(await pause(bare, 'gui', 5000), 1);
  const off = await ready({ settings: { enabled: false, live: null } });
  same([off.S.isEnabled(), await off.ctl.suggest(REPLY), posts(off)], [false, '', 0]);
  const plain = await ready({ settings: { enabled: true, live: {} } }); // no wait_ms: the unit's own pause
  await offer(plain, 'Làm đi');
  eq(await pause(plain, 'gui', 449), 1);
  plain.clock.tick(1);
  await flush();
  eq(posts(plain), 2);
});

test('S6 B2 the request after a reply carries only the context, roles normalised', async () => {
  const w = await ready();
  w.server.reply = () => ({ text: 'Làm đi' });
  await w.ctl.suggest([{ role: 'owner', text: ' Báo giá ' }, { role: 'x', text: '' }, { role: 'naota', text: 'Xong' }]);
  const post = w.server.posts()[0];
  eq(post.headers['Content-Type'], 'application/json');
  same(post.body, { context: [{ role: 'user', text: 'Báo giá' }, { role: 'assistant', text: 'Xong' }] });
});

test('B3 suggest gives a promise of the sentence or of an empty string, dropping the old one first', async () => {
  const w = await ready();
  const promise = offer(w, '  Làm đi  ');
  assert.ok(promise instanceof Promise);
  eq(await promise, 'Làm đi');
  const next = offer(w, 'Gửi khách');
  same([faint(w.parent), w.ctl.current()], ['', '']);
  same([await next, faint(w.parent)], ['Gửi khách', 'Gửi khách']);
  w.server.reply = () => ({ text: '' });
  for (const trouble of [{}, { status: 500 }, { down: true }]) {
    eq(await Object.assign(w, { server: Object.assign(w.server, trouble) }).ctl.suggest(REPLY), '');
  }
});

test('S2 no suggestion when the last message is not from NAOTA', async () => {
  const w = await ready();
  w.server.reply = () => ({ text: 'Làm đi' });
  eq(await w.ctl.suggest([{ role: 'assistant', text: 'Xong' }, { role: 'user', text: 'Ừ' }]), '');
  eq(await w.ctl.suggest([{ role: 'assistant', text: 'Xong' }, { role: 'owner', text: 'Ừ' }, { role: 'assistant', text: ' ' }]), '');
  same([await w.ctl.suggest([]), posts(w)], ['', 0]);
});

test('B4 S2 S6 live typing needs a reply, waits the pause, sends context, draft and hint', async () => {
  const w = await ready();
  eq(await pause(w, 'gui khach', 5000), 0);
  await offer(w, 'Làm đi');
  eq(await pause(w, 'gui', 449), 1);
  w.clock.tick(1);
  await flush();
  const body = w.server.posts()[1].body;
  same(Object.keys(body).sort(), ['context', 'draft', 'hint']);
  same([body.draft, body.hint, body.context.length], ['gui', 'Làm đi', 2]);
  type(w.field, 'gui k');
  eq(w.clock.timers.length, 1);
  w.ctl.discard(); // sent, or another chat: nothing more until the next reply
  eq(w.clock.timers.length, 0);
  eq(await pause(w, 'gui khach', 5000), 2);
});

test('B4 at most max asks per turn, the count starts again with the next reply', async () => {
  const w = await ready({ settings: { enabled: true, live: { wait_ms: 100, max: 2 } } });
  await offer(w, 'Làm đi');
  same([await pause(w, 'xin a', 100), await pause(w, 'xin an', 100)], [2, 3]);
  eq(await pause(w, 'xin anh', 100), 3); // the third ask of the turn is refused
  await offer(w, 'Làm đi');
  eq(await pause(w, 'xin anh', 100), 5);
});

test('B4 each draft is asked once in a turn', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  same([await pause(w, 'zz'), await pause(w, 'zzy'), await pause(w, 'zz')], [2, 3, 3]);
  eq(w.clock.timers.length, 0);
});

test('S2 requests never overlap: a pause during a flight is served when it lands', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  let land;
  w.server.reply = () => new Promise((done) => { land = done; });
  same([await pause(w, 'xy'), await pause(w, 'xyz')], [2, 2]); // still in flight: nothing stacked
  w.server.reply = () => ({ text: '' });
  land({ text: '' });
  await flush();
  same([posts(w), w.server.posts()[2].body.draft], [3, 'xyz']);
});

test('S6 a busy answer is not counted and shows nothing', async () => {
  const w = await ready({ settings: { enabled: true, live: { wait_ms: 100, max: 1 } } });
  await offer(w, 'Làm đi');
  w.server.reply = () => ({ busy: true, text: ' bận', full: 'ab bận' });
  same([await pause(w, 'ab', 100), faint(w.parent)], [2, '']);
  w.server.reply = () => ({ text: ' c' });
  eq(await pause(w, 'ab', 100), 3); // same draft, same turn: the busy try was free
  eq(await pause(w, 'abx', 100), 3);
});

test('S2 no asking while composing, while quiet, or with the caret inside the text', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  w.flags.quiet = true;
  eq(await pause(w, 'gui', 5000), 1);
  w.flags = { quiet: false, composing: true };
  eq(await pause(w, 'gui k', 5000), 1);
  w.field.dispatchEvent(new Ev('compositionend')); // the page's flag drops a moment later
  w.flags.composing = false;
  w.clock.tick(450);
  await flush();
  eq(posts(w), 2);
  w.field.value = 'gui khach';
  w.field.setSelectionRange(3, 3);
  w.field.dispatchEvent(new Ev('input', { bubbles: true }));
  w.clock.tick(5000);
  await flush();
  eq(posts(w), 2);
});

test('B5 "chi danh dau" shows " thôi" and Tab gives the accented sentence', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  w.server.reply = () => ({ text: ' thoi', full: 'Chỉ đánh dấu thôi' });
  await pause(w, 'chi danh dau');
  same([faint(w.parent), w.ctl.pending()], [' thôi', ' thôi']);
  w.ctl.handleKey(key('Tab'));
  eq(w.field.value, 'Chỉ đánh dấu thôi');
  w.server.reply = () => ({ text: ' nhé', full: 'Một câu khác hẳn' });
  await pause(w, 'xong roi');
  w.ctl.handleKey(key('Tab'));
  eq(w.field.value, 'xong roi nhé');
});

test('B6 the newest completion wins and is kept for typing along without asking', async () => {
  const w = await ready();
  await offer(w, 'Chỉ làm bản nháp');
  w.server.reply = () => ({ text: 'ánh dấu thôi', full: 'Chỉ đánh dấu thôi' });
  eq(await pause(w, 'chi d'), 2);
  type(w.field, 'chi');
  eq(faint(w.parent), ' đánh dấu thôi'); // both sentences match "chi"
  same([await pause(w, 'chi danh d', 5000), faint(w.parent)], [2, 'ấu thôi']);
  type(w.field, 'chi l');
  same([faint(w.parent), w.ctl.current()], ['àm bản nháp', 'Chỉ làm bản nháp']); // the reply is still there
});

test('S3 deleting brings the faint text back, typing something else hides it', async () => {
  const w = await ready({ settings: { enabled: true, live: null } });
  await offer(w, 'Làm luôn đi em');
  w.ctl.handleKey(key('Tab'));
  type(w.field, 'Làm luôn');
  eq(faint(w.parent), ' đi em');
  type(w.field, 'Làm x');
  same([faint(w.parent), layerOf(w.parent).hidden], ['', true]);
});

test('B8 B9 a used key is cancelled and reported; other keys are left alone', async () => {
  const w = await ready();
  const press = (name, more) => {
    const e = key(name, more);
    return [w.ctl.handleKey(e), e.defaultPrevented];
  };
  same(press('Tab'), [false, false]); // nothing offered: plain Tab
  await offer(w, 'Làm luôn đi em');
  for (const more of [{ ctrlKey: true }, { shiftKey: true }, { altKey: true }, { metaKey: true },
    { isComposing: true }, { keyCode: 229 }]) {
    same([press('Tab', more), press('ArrowRight', more)], [[false, false], [false, false]]);
  }
  w.flags.composing = true;
  same(press('Tab'), [false, false]);
  w.flags.composing = false;
  type(w.field, 'lam luon');
  w.field.setSelectionRange(3, 3);
  same(press('ArrowRight'), [false, false]); // caret not at the very end
  w.field.setSelectionRange(0, 8);
  same(press('ArrowRight'), [false, false]); // text selected
  w.field.setSelectionRange(8, 8);
  same([press('ArrowRight'), w.field.value], [[true, true], 'Làm luôn đi']);
  same([press('Tab'), w.field.value], [[true, true], 'Làm luôn đi em']);
  same(press('Tab'), [false, false]); // the field holds the whole sentence
  type(w.field, 'khac');
  same([press('Tab'), w.field.value], [[false, false], 'khac']); // no match
});

test('B10 after taking: focus stays, caret at the end, a bubbling input event', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  const heard = [];
  w.parent.addEventListener('input', (e) => heard.push(e));
  w.ctl.handleKey(key('Tab'));
  same([w.doc.activeElement === w.field, w.field.selectionStart, w.field.selectionEnd], [true, 14, 14]);
  same([heard.length, heard[0].bubbles, heard[0].target === w.field], [1, true, true]);
});

test('B11 the arrow takes the whole sentence and keeps focus in the field', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  type(w.field, 'lam');
  const take = takeOf(w.parent);
  same([take.tagName, take.type], ['BUTTON', 'button']);
  for (const press of ['pointerdown', 'mousedown']) {
    const e = new Ev(press);
    take.dispatchEvent(e);
    eq(e.defaultPrevented, true); // focus never leaves: the phone keyboard stays
  }
  eq(w.field.value, 'lam');
  const heard = [];
  w.parent.addEventListener('input', (e) => heard.push(e));
  take.dispatchEvent(new Ev('click'));
  same([w.field.value, w.doc.activeElement === w.field, w.field.selectionStart, heard.length],
    ['Làm luôn đi em', true, 14, 1]);
  assert.match(CSS, /\.nsg-layer \{[^}]*pointer-events: none/); // faint text lets clicks through
  same(layerOf(w.parent).listeners, {});
});

test('LOOK the arrow: glued to the last word, never a Tab stop, labelled, theme colours', async () => {
  const w = await ready();
  await offer(w, 'Gửi khách bản giá mới');
  const layer = layerOf(w.parent);
  const tail = layer.children[2];
  const take = tail.children[1];
  same([layer.children[1].textContent, tail.className, tail.children[0].textContent],
    ['Gửi khách bản giá ', 'nsg-tail', 'mới']);
  same([take.tabIndex, take.title, take.getAttribute('aria-label')], [-1, 'Dùng gợi ý', 'Dùng gợi ý']);
  eq(take.innerHTML, svgOf(14, '3.2', 'M9 5l7 7-7 7')); // imposed (B21)
  assert.match(CSS, /\.nsg-take svg \{[^}]*top: calc\(50% - 7px\); left: calc\(50% - 7px\); width: 14px; height: 14px;/);
  assert.match(CSS, /\.nsg-tail \{ white-space: nowrap; \}/);
  assert.match(CSS, /\.nsg-layer \{[^}]*color: var\(--text3\)/);
  const rule = /\.nsg-take \{([^}]*)\}/.exec(CSS)[1];
  for (const part of ['color: var(--text2)', 'width: 1em', 'height: 1em', 'vertical-align: calc(7px - .62em)', 'margin: 0 0 0 .3em', 'border: 0',
    'background: none', 'cursor: pointer', '-webkit-tap-highlight-color: transparent']) {
    assert.ok(rule.includes(part), part);
  }
  assert.match(CSS, /\.nsg-take:hover, \.nsg-take:active \{ color: var\(--accent\); \}/);
  assert.match(CSS, /\.nsg-take::after \{[^}]*24px/);
  assert.match(CSS, /@media \(pointer: coarse\) \{\s*\.nsg-take::after \{[^}]*44px/);
});

test('LOOK the faint text copies the font, line height and padding of the field', async () => {
  const w = await ready();
  w.field.css = { fontFamily: 'Be Vietnam Pro', fontSize: '16px', lineHeight: '24px', paddingLeft: '14px' };
  await offer(w, 'Làm đi');
  const style = layerOf(w.parent).style;
  same([style.fontFamily, style.fontSize, style.lineHeight, style.paddingLeft, style.paddingTop],
    ['Be Vietnam Pro', '16px', '24px', '14px', '5px']);
  w.field.css.fontSize = '18px'; // a breakpoint changed the field
  w.W.emit('resize');
  eq(style.fontSize, '18px');
  assert.match(CSS, /white-space: pre-wrap/);
});

test('CONTRACT the style sheet: own prefix, theme variables only, within 55 lines', () => {
  const classes = CSS.replace(/\/\*[\s\S]*?\*\//g, '').match(/\.[a-z][\w-]*/g);
  assert.ok(classes.length > 0);
  for (const name of classes) assert.ok(name.startsWith('.nsg-'), name);
  assert.ok(!/#[0-9a-f]{3,8}\b|rgb|hsl/i.test(CSS));
  assert.ok(CSS.split('\n').filter((line) => line.trim()).length <= 55);
});

test('B12 a disabled field shows nothing; the faint text comes back when it is enabled', async () => {
  const w = await ready();
  w.field.disabled = true;
  await offer(w, 'Làm đi');
  same([faint(w.parent), w.ctl.pending(), w.ctl.handleKey(key('Tab')), w.field.placeholder],
    ['', '', false, 'Nhắn cho NAOTA']);
  w.field.disabled = false;
  w.W.observers.find((x) => x.targets.includes(w.field)).cb(); // the disabled attribute changed
  eq(faint(w.parent), 'Làm đi');
});

test('B12 S4 the placeholder carries the suggestion for screen readers, then returns', async () => {
  const w = await ready();
  const hint = () => [w.field.placeholder, w.field.classList.contains('nsg-on')];
  await offer(w, 'Làm luôn đi em');
  same(hint(), ['Làm luôn đi em', true]); // read once, as the field's own hint
  assert.match(CSS, /\.nsg-on::placeholder \{ color: transparent !important; \}/);
  const layer = layerOf(w.parent);
  for (const piece of [layer.children[0], layer.children[1], layer.children[2].children[0]]) {
    eq(piece.getAttribute('aria-hidden'), 'true');
  }
  eq(takeOf(w.parent).getAttribute('aria-hidden'), null);
  type(w.field, 'lam');
  same(hint(), ['Nhắn cho NAOTA', false]);
  type(w.field, '');
  same(hint(), ['Làm luôn đi em', true]);
  w.ctl.discard();
  same(hint(), ['Nhắn cho NAOTA', false]);
});

test('B13 the field grows only as far as needed, up to the page limit or its own max-height', async () => {
  const one = await ready();
  await offer(one, 'Làm đi');
  eq(one.field.style.height, undefined); // one line fits: untouched
  await offer(one, 'dòng một\ndòng hai\ndòng ba');
  same([one.field.style.height, layerOf(one.parent).style.height], ['72px', '70px']); // 70px of text + 2px border
  const capped = await ready({}, { maxHeight: () => 60 });
  await offer(capped, 'dòng một\ndòng hai\ndòng ba');
  eq(capped.field.style.height, '60px');
  const styled = await ready();
  styled.field.css.maxHeight = '50px';
  await offer(styled, 'dòng một\ndòng hai\ndòng ba');
  eq(styled.field.style.height, '50px');
});

test('B13 the finger-sized hit area of the arrow never makes the field taller', async () => {
  const w = await ready();
  w.doc.touch = true;
  await offer(w, 'Làm đi');
  eq(w.field.style.height, undefined);
  eq(layerOf(w.parent).classes.has('nsg-measure'), false); // the hit area is back for the finger
  await offer(w, 'dòng một\ndòng hai\ndòng ba');
  eq(w.field.style.height, '72px'); // same as with a mouse
});

test('B13 the height goes back only while it is still the one the suggestion set', async () => {
  const w = await ready();
  w.field.style.height = '44px';
  await offer(w, 'dòng một\ndòng hai\ndòng ba');
  eq(w.field.style.height, '72px');
  w.ctl.discard();
  eq(w.field.style.height, '44px');
  await offer(w, 'dòng một\ndòng hai\ndòng ba');
  w.field.style.height = '90px'; // the page resized the field itself
  w.ctl.discard();
  eq(w.field.style.height, '90px');
});

test('B13 the field stays tall enough for its real text, however the suggestion ends', async () => {
  const LONG = 'dòng một\ndòng hai\ndòng ba';
  const page = async (late) => { // a page that sizes the field to its text, heard before or after the unit
    const w = boot();
    Object.assign(w, composer(w));
    w.size = () => { w.field.style.height = ''; w.field.style.height = w.field.scrollHeight + 2 + 'px'; };
    w.size();
    const steps = [() => w.field.addEventListener('input', w.size), () => { w.ctl = w.S.attach({ field: w.field }); }];
    (late ? steps.reverse() : steps).forEach((step) => step());
    await flush();
    await offer(w, LONG);
    eq(w.field.style.height, '72px');
    return w;
  };
  for (const late of [false, true]) {
    for (const take of [(w) => w.ctl.handleKey(key('Tab')), (w) => takeOf(w.parent).dispatchEvent(new Ev('click')),
      (w) => { while (w.ctl.handleKey(key('ArrowRight'))); }]) {
      const w = await page(late);
      take(w);
      same([w.field.value, w.field.style.height], [LONG, '72px']);
    }
    const part = await page(late);
    type(part.field, 'dòng một\ndòng hai\ndòng'); // three real lines, " ba" still faint
    same([faint(part.parent), await part.S.setEnabled(false), part.field.style.height], [' ba', true, '72px']);
    const left = await page(late);
    left.ctl.discard(); // another chat
    eq(left.field.style.height, '40px');
  }
  const bare = await ready(); // a page that never sizes: longer real text is still shown whole
  await offer(bare, LONG);
  type(bare.field, 'a\nb\nc\nd');
  eq(bare.field.style.height, '92px');
});

test('B14 the page reports a silent assignment and the faint text follows', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  type(w.field, 'lam');
  w.field.value = '';
  eq(layerOf(w.parent).children[0].textContent, 'lam'); // nobody told the unit yet
  w.ctl.fieldChanged();
  same([layerOf(w.parent).children[0].textContent, faint(w.parent)], ['', 'Làm luôn đi em']);
  w.field.value = 'việc khác';
  w.ctl.fieldChanged();
  same([faint(w.parent), w.field.placeholder], ['', 'Nhắn cho NAOTA']);
});

test('B15 S4 a rebuilt field gets the suggestion on redraw; the old one is left clean', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  const old = { parent: w.parent, field: w.field };
  Object.assign(w, composer(w));
  w.ctl.redraw();
  same([layerOf(old.parent), old.field.placeholder, Object.values(old.field.listeners).flat()],
    [undefined, 'Nhắn cho NAOTA', []]);
  eq(faint(w.parent), 'Làm luôn đi em');
  eq(w.parent.children.indexOf(layerOf(w.parent)), w.parent.children.indexOf(w.field) + 1);
  type(w.field, 'lam');
  same([faint(w.parent), w.ctl.handleKey(key('Tab')), w.field.value, old.field.value],
    [' luôn đi em', true, 'Làm luôn đi em', '']);
});

test('B16 exactly one element is added, right after the field; nothing else is touched', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  type(w.field, 'lam');
  await offer(w, 'Gửi khách');
  assert.ok(w.parent.children.every((c, i) => c === [w.bar, w.field, layerOf(w.parent), w.send][i]));
  eq(w.parent.children.length, 4);
  eq(w.parent.style.position, 'relative'); // the parent becomes the positioning reference
  for (const other of [w.bar, w.send]) same([other.style, other.attrs, other.children, other.className], [{}, {}, [], '']);
  const placed = await ready();
  placed.parent.css.position = 'absolute';
  await offer(placed, 'Làm đi');
  eq(placed.parent.style.position, undefined);
});

test('B17 no Tab label on screen and nothing added outside the layer', async () => {
  const w = await ready();
  const row = w.parent.appendChild(new El('div', w.doc)); // the button row under the field
  await offer(w, 'Làm luôn đi em');
  const take = takeOf(w.parent);
  const shown = [layerOf(w.parent).textContent, take.title, take.getAttribute('aria-label'), take.innerHTML].join(' ');
  assert.ok(!/tab/i.test(shown.replace(/tabindex/gi, '')));
  same([layerOf(w.parent).textContent, row.children.length], ['Làm luôn đi em', 0]);
});

test('B18 the menu line: id, order 90, word keys, 16px icon, hint by state, click flips it', async () => {
  const w = await ready({ menu: true });
  const items = w.W.NaotaComposerMenu.items;
  const item = items[0];
  const run = async (status) => {
    w.server.status = status;
    item.run();
    await flush();
    return [item.hint(), w.S.isEnabled()];
  };
  same([items.length, item.id, item.order, item.label], [1, 'suggest-next', 90, 'sug.menu']);
  eq(item.icon, svgOf(16, '2', 'M4 12h12M12 6l6 6-6 6M20 5v14')); // imposed (B21)
  eq(item.hint(), 'Đang bật');
  same(await run(200), ['Đang tắt', false]);
  same(await run(500), ['Đang tắt', false]); // saving fails: the state stays, no error
  same(await run(200), ['Đang bật', true]);
  w.W.emit('load');
  eq(items.length, 1);
});

test('B18 a menu that loads later is registered when the page has loaded, once', async () => {
  const w = await ready();
  w.W.NaotaComposerMenu = laterMenu();
  w.W.emit('DOMContentLoaded');
  w.W.emit('load');
  eq(w.W.NaotaComposerMenu.items.length, 1);
  const late = await ready();
  late.W.emit('DOMContentLoaded'); // still no menu: nothing breaks
  late.W.NaotaComposerMenu = laterMenu();
  late.W.emit('load');
  eq(late.W.NaotaComposerMenu.items[0].id, 'suggest-next');
});

test('B19 S6 the switch is saved with POST /settings and answers saved or not', async () => {
  const w = await ready();
  const last = () => w.server.calls[w.server.calls.length - 1];
  const saving = w.S.setEnabled(false);
  eq(w.S.isEnabled(), true); // answers at once; the state changes once saved
  same([await saving, w.S.isEnabled()], [true, false]);
  same([last().url, last().method, last().headers['Content-Type']], ['/settings', 'POST', 'application/x-www-form-urlencoded']);
  eq(last().raw, 'section=chat&data=' + encodeURIComponent('{"suggest_next":false}'));
  eq(await w.S.setEnabled(true), true);
  eq(last().raw, 'section=chat&data=' + encodeURIComponent('{"suggest_next":true}'));
  w.server.down = true;
  same([await w.S.setEnabled(false), w.S.isEnabled()], [false, true]);
});

test('S5 switching off clears every field at once and stops all asking', async () => {
  const w = await ready();
  const second = composer(w);
  const other = w.S.attach({ field: second.field });
  await offer(w, 'Làm đi');
  await offer(w, 'Gửi khách', other);
  eq(faint(second.parent), 'Gửi khách');
  await w.S.setEnabled(false);
  same([faint(w.parent), faint(second.parent), w.field.placeholder], ['', '', 'Nhắn cho NAOTA']);
  const before = posts(w);
  same([await offer(w, 'Làm đi'), await pause(w, 'gui khach', 5000)], ['', before]);
});

test('S5 S6 the server saying off stops the suggestions', async () => {
  const w = await ready();
  w.server.reply = () => ({ text: 'Làm đi', off: true });
  same([await w.ctl.suggest(REPLY), w.S.isEnabled(), faint(w.parent)], ['', false, '']);
  eq(await pause(w, 'gui khach', 5000), 1);
});

test('B20 the page can read the reply suggestion and what Tab would add', async () => {
  const w = await ready();
  const read = () => [w.ctl.current(), w.ctl.pending()];
  same(read(), ['', '']);
  await offer(w, 'Làm luôn đi em');
  same(read(), ['Làm luôn đi em', 'Làm luôn đi em']);
  type(w.field, 'lam luon');
  same(read(), ['Làm luôn đi em', ' đi em']);
  type(w.field, 'khac');
  same(read(), ['Làm luôn đi em', '']);
});

test('S3 a late answer for a chat that was left is never shown', async () => {
  for (const basic of [false, true]) {
    const w = await ready({ basic });
    let land;
    w.server.reply = () => new Promise((done) => { land = done; });
    const waiting = w.ctl.suggest(REPLY);
    await flush();
    w.ctl.discard(); // the owner switched chat, or sent
    if (!basic) eq(w.server.posts()[0].signal.aborted, true);
    land({ text: 'Làm đi' });
    same([await waiting, faint(w.parent), w.ctl.current()], ['', '', '']);
  }
});

test('S4 after a language change the original placeholder returns in the new language', async () => {
  const w = await ready();
  w.field.setAttribute('data-i18n-ph', 'chat.ph');
  await offer(w, 'Làm luôn đi em');
  w.W.lang = 'en';
  w.W.emit('naota:i18n');
  eq(w.field.placeholder, 'Làm luôn đi em'); // the suggestion is still on offer
  eq(takeOf(w.parent).getAttribute('aria-label'), 'Use suggestion');
  type(w.field, 'x');
  eq(w.field.placeholder, 'Message NAOTA');
  const page = await ready(); // here the page itself rewrites the placeholder first
  await offer(page, 'Làm luôn đi em');
  page.field.placeholder = 'Message NAOTA';
  page.W.emit('naota:i18n');
  eq(page.field.placeholder, 'Làm luôn đi em');
  page.ctl.discard();
  eq(page.field.placeholder, 'Message NAOTA');
});

test('LAW a missing or broken word function never breaks suggestions', async () => {
  const none = await ready({ noT: true, menu: true });
  await offer(none, 'Làm đi');
  same([faint(none.parent), takeOf(none.parent).title, none.W.NaotaComposerMenu.items[0].hint()], ['Làm đi', '', '']);
  const broken = await ready({ menu: true });
  broken.W.t = () => { throw new Error('i18n down'); };
  await offer(broken, 'Làm đi');
  same([broken.ctl.handleKey(key('Tab')), broken.field.value], [true, 'Làm đi']);
  eq(broken.W.NaotaComposerMenu.items[0].hint(), '');
  broken.W.emit('naota:i18n');
});

test('S7 two fields at once keep their own suggestions', async () => {
  const w = await ready();
  const team = composer(w);
  const other = w.S.attach({ field: () => team.field });
  await offer(w, 'Làm luôn đi em');
  await offer(w, 'Gửi cả nhóm', other);
  type(team.field, 'gui');
  same([faint(team.parent), faint(w.parent)], [' cả nhóm', 'Làm luôn đi em']);
  same([other.handleKey(key('Tab')), team.field.value, w.field.value], [true, 'Gửi cả nhóm', '']);
  other.discard();
  eq(w.ctl.current(), 'Làm luôn đi em');
  eq(w.server.calls.filter((c) => c.method === 'GET').length, 1);
});

test('LAW without resize watching or request cancelling the basics still work', async () => {
  const w = await ready({ basic: true });
  eq(w.W.observers.length, 0);
  await offer(w, 'Làm luôn đi em');
  eq(await pause(w, 'gui'), 2);
  type(w.field, 'lam');
  same([faint(w.parent), w.ctl.handleKey(key('Tab')), w.field.value], [' luôn đi em', true, 'Làm luôn đi em']);
  delete w.W.Event; // no event constructor: the unit still redraws itself
  type(w.field, 'lam');
  w.ctl.handleKey(key('ArrowRight'));
  same([w.field.value, faint(w.parent)], ['Làm luôn', ' đi em']);
});

test('PACE no timer while a suggestion sits; keys and field changes make no network call', async () => {
  const w = await ready();
  await offer(w, 'Làm luôn đi em');
  const calls = w.server.calls.length;
  eq(w.clock.timers.length, 0);
  type(w.field, 'lam');
  w.ctl.fieldChanged();
  for (const name of ['ArrowRight', 'ArrowLeft']) w.ctl.handleKey(key(name));
  same([w.clock.timers.length, w.server.calls.length], [0, calls]);
  type(w.field, 'gui');
  type(w.field, 'gui k');
  eq(w.clock.timers.length, 1); // one shot, only for a draft worth a question
});

test('S5 a failure anywhere only means no suggestion; typing and keys go on', async () => {
  const w = await ready();
  await offer(w, 'Làm đi');
  w.server.down = true;
  same([await pause(w, 'gui'), faint(w.parent), w.ctl.handleKey(key('Tab'))], [2, '', false]);
  w.server.down = false;
  w.server.reply = () => 'not an object';
  same([await pause(w, 'gui k'), await w.ctl.suggest(REPLY)], [3, '']);
  const gone = await ready({}, { field: () => null }); // the page has no field right now
  same([await offer(gone, 'Làm đi'), gone.ctl.handleKey(key('Tab'))], ['Làm đi', false]);
  gone.ctl.fieldChanged();
  gone.ctl.redraw();
  eq(gone.ctl.pending(), '');
});

test('CONTRACT nothing is stored in the browser', async () => {
  const w = await ready({ menu: true });
  await offer(w, 'Làm đi');
  await pause(w, 'gui');
  await w.S.setEnabled(false);
  assert.throws(() => w.W.localStorage, /localStorage touched/); // the trap was armed all along
  assert.ok(!/localStorage|sessionStorage|indexedDB|cookie/.test(fs.readFileSync(MOD, 'utf8')));
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try {
      await fn();
      console.log('ok   ' + name);
    } catch (e) {
      failed += 1;
      console.log('FAIL ' + name + '\n     ' + String(e && e.stack).split('\n').slice(0, 6).join('\n     '));
    }
  }
  console.log((tests.length - failed) + '/' + tests.length + ' passed');
  process.exit(failed ? 1 : 0);
})();
