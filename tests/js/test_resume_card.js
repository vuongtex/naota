// Run: node tests/js/test_resume_card.js
'use strict';
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const unescape = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (m, n) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" })[n]);
class El {
  constructor(tag) {
    Object.assign(this, { tag, className: '', textContent: '', hidden: false, kids: [], parent: null, on: {}, attrs: {} });
    this.flags = new Set();
    this.classList = { toggle: (n, on) => (on ? this.flags.add(n) : this.flags.delete(n)) };
  }
  appendChild(k) { k.remove(); k.parent = this; this.kids.push(k); }
  remove() { if (this.parent) this.parent.kids = this.parent.kids.filter((k) => k !== this); this.parent = null; }
  setAttribute(k, v) { this.attrs[k] = v; } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  get lastElementChild() { return this.kids[this.kids.length - 1] || null; }
  querySelector(tag) { for (const k of this.kids) { const hit = k.tag === tag ? k : k.querySelector(tag); if (hit) return hit; } return null; }
  set outerHTML(html) { const p = this.parent; this.remove(); p.parse(html); }
  set innerHTML(html) { [...this.kids].forEach((k) => k.remove()); this.parse(html); }
  parse(html) {
    let at = this;
    for (const [all, close, tag, attrs] of html.matchAll(/<(\/?)(\w+)([^>]*)>|[^<]+/g)) {
      if (close) { at = at.parent; continue; }
      if (!tag) { at.textContent += unescape(all); continue; }
      const el = new El(tag); at.appendChild(el); at = el;
      for (const [, k, v] of attrs.matchAll(/([\w-]+)="([^"]*)"/g)) { if (k === 'class') el.className = v; else el.attrs[k] = unescape(v); }
    }
  }
  addEventListener(name, fn) { this.on[name] = fn; }
  get isConnected() { return this.root || !!(this.parent && this.parent.isConnected); }
}
const winEvents = {};
global.window = { addEventListener: (n, fn) => { winEvents[n] = fn; } };
const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
require(path.join(DASHBOARD, 'resume-card.js'));

// The card's words are the rsm.* entries of the two dictionaries.
const words = (l) => Object.fromEntries(Object.entries(JSON.parse(fs.readFileSync(path.join(DASHBOARD, 'i18n', l + '.json'), 'utf8'))).filter(([key]) => key.startsWith('rsm.')));
const dicts = Object.fromEntries(['vi', 'en'].map((l) => [l, words(l)]));
let lang = 'vi';
window.t = (key, vars = {}) => {
  const d = dicts[lang];
  const s = d[key + (vars.count === 1 ? '.one' : '.other')] || d[key] || key;
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
};
const T0 = new Date(2026, 11, 23, 21, 10).getTime();
const MIN = 60;

function world() {
  const w = { now: T0, chat: 'a', sent: [], online: true, timers: new Map(), docOn: {} };
  let id = 0;
  w.chatEl = new El('main');
  w.chatEl.root = true;
  w.bubble = () => { const b = new El('div'); w.chatEl.appendChild(b); return b; };
  w.clearChat = () => [...w.chatEl.kids].forEach((k) => k.remove());
  w.doc = { hidden: false, createElement: (t) => new El(t), addEventListener: (n, fn) => { w.docOn[n] = fn; } };
  w.api = window.NaotaResumeCard.create({
    document: w.doc, now: () => w.now, currentChat: () => w.chat,
    lastBubble: () => w.chatEl.kids[w.chatEl.kids.length - 1] || null,
    send: (m) => { if (w.online) w.sent.push(m); return w.online; },
    setTimeout: (fn, ms) => { w.timers.set(++id, { fn, ms }); return id; }, clearTimeout: (n) => w.timers.delete(n),
  });
  w.find = (name, from = w.chatEl) => {
    if (from.className === name) return from;
    for (const k of from.kids) { const hit = w.find(name, k); if (hit) return hit; }
    return null;
  };
  w.text = (name) => { const e = w.find(name); return e && !e.hidden ? e.textContent : ''; };
  w.lines = () => ['rsm-status', 'rsm-left', 'rsm-detail'].map(w.text).filter(Boolean);
  w.box = () => { const e = w.find('rsm-auto'); return e && !e.hidden ? w.find('rsm-box').checked : null; };
  w.canAsk = () => !w.find('rsm-row').hidden && !w.find('rsm-now').disabled;
  w.tick = (on) => { w.find('rsm-box').checked = on; w.find('rsm-box').on.change(); };
  w.ask = () => w.find('rsm-now').on.click();
  w.item = (more = {}) => ({
    session_id: 'a', resume_at: T0 / 1000 + 150 * MIN, wait_seconds: 150 * MIN, engine: 'claude-code', scope: '5h',
    auto: true, reason: '', attempt: 0, max_attempts: 3, notice: '', ...more,
  });
  w.resume = (state, more) => w.api.handle({ type: 'resume', state, ...w.item(more) });
  w.off = (reason, more) => w.resume('off', { auto: false, reason, ...more });
  w.advance = () => { const [[key, x]] = w.timers; w.timers.delete(key); w.now += x.ms; x.fn(); };
  w.bubble();
  return w;
}
// Stand-in for the page's shared "i" button (contract 4.3).
function withInfo(run) {
  const name = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const info = { closed: 0, close: () => { info.closed += 1; }, body: (html) => `<div class="info-body">${html}</div>`,
    btn: (s) => `<button class="info-btn" aria-label="${name(s)}" title="${name(s)}"></button>` };
  window.NaotaInfo = info;
  try { run(info); } finally { delete window.NaotaInfo; }
}
const K = (key, vars) => window.t(key, vars);
const tests = {
  'T1 example 1: time and countdown, timer stops at zero or when hidden'() {
    const w = world(); w.resume('scheduled');
    assert(w.text('rsm-status').includes('23:40')); assert.equal(w.text('rsm-left'), 'Còn 2 giờ 30 phút nữa.');
    w.advance(); assert.equal(w.text('rsm-left'), 'Còn 2 giờ 29 phút nữa.');
    w.doc.hidden = true; w.docOn.visibilitychange(); assert.equal(w.timers.size, 0);
    w.now = T0 + 149 * 60000; w.doc.hidden = false; w.docOn.visibilitychange();
    assert.equal(w.text('rsm-left'), 'Còn 1 phút nữa.');
    while (w.timers.size) w.advance();
    assert.equal(w.text('rsm-status'), K('rsm.due')); assert.equal(w.sent.length, 0); // T12
  },
  'T2 T3 dates and spans'() {
    const { view } = window.NaotaResumeCard;
    const wait = (s) => view({ phase: 'wait', auto: true, at: 1, deadline: T0 + s * 1000 }, T0, K); const left = (s) => wait(s).left;
    assert.equal(left(59), K('rsm.left.soon')); assert.equal(left(5 * MIN), 'Còn 5 phút nữa.');
    assert.equal(left(120 * MIN), 'Còn 2 giờ nữa.'); assert.equal(left(-9) + left(0), ''); assert.equal(wait(0).status, K('rsm.due'));
    const at = new Date(2026, 11, 25, 9, 5).getTime() / 1000;
    assert.equal(view({ phase: 'limit', at }, T0, K).status, K('rsm.opens', { time: '09:05 ngày 25/12' }));
    lang = 'en';
    assert.equal(left(61 * MIN), '1 hour 1 minute to go.');
    assert(view({ phase: 'limit', at }, T0, K).status.includes('09:05 on 25 Dec'));
    lang = 'vi';
  },
  'T4 T5 T6 M3 reasons, box and button'() {
    const seen = new Set();
    for (const reason of ['partial', 'no_reset', 'too_far', 'max_attempts', 'off']) {
      const w = world(); w.off(reason, { attempt: 3, resume_at: reason === 'no_reset' ? 0 : T0 / 1000 + 9000 });
      assert.equal(w.box(), reason === 'off' ? false : null, reason);
      assert(w.canAsk() && w.text('rsm-engine').includes('Claude Code') && !w.timers.size);
      if (reason === 'max_attempts') assert(w.text('rsm-status').includes('3 lần'));
      seen.add(w.text('rsm-status'));
    }
    assert.equal(seen.size, 5);
    const w = world(); w.resume('scheduled', { engine: 'constructor' });
    assert.equal(w.box(), true); assert.equal(w.text('rsm-engine'), '');
  },
  'T7 running, done, cancelled twice, gone'() {
    const w = world(); w.resume('scheduled'); w.resume('running');
    assert(!w.canAsk() && !w.find('rsm-row').hidden && w.find('rsm-card').flags.has('rsm-busy') && !w.timers.size);
    w.api.turnEnded('a');
    assert.equal(w.text('rsm-status'), 'Đã hỏi lại lúc 21:10.');
    for (const [state, more, key] of [['cancelled', { reason: '' }, 'rsm.cancelled_new'],
      ['cancelled', { reason: 'stopped' }, 'rsm.cancelled_stop'], ['gone', {}, 'rsm.gone']]) {
      w.resume('scheduled'); w.resume(state, more);
      assert.equal(w.text('rsm-status'), K(key));
      assert(w.find('rsm-row').hidden && w.box() === null);
    }
  },
  'T8 error first, either order, one card, in the new bubble'() {
    const w = world();
    const limit = { engine: 'codex', scope: '', reset_epoch: T0 / 1000 + 150 * MIN };
    w.api.handle({ type: 'error', content: 'x', limit: { reset_epoch: 0 } }, { chat: 'a' });
    assert.equal(w.find('rsm-card'), null);
    w.api.handle({ type: 'error', content: 'x', limit }, { chat: 'a', bubble: w.chatEl.kids[0] });
    assert(w.text('rsm-status').includes('23:40') && w.find('rsm-row').hidden);
    w.resume('running');
    const next = w.bubble();
    w.resume('scheduled', { attempt: 1 });
    w.api.handle({ type: 'error', content: 'x', limit }, { chat: 'a', bubble: next });
    assert.equal(w.box(), true);
    assert(w.chatEl.kids[0].kids.length === 0 && next.kids.length === 1);
  },
  'T9 box changes at once; offline choice is passed on later'() {
    const w = world(); w.resume('scheduled'); w.tick(false);
    assert.equal(w.text('rsm-status'), K('rsm.why.off'));
    assert.deepEqual(w.sent.pop(), { action: 'resume_auto', session_id: 'a', enabled: false });
    w.online = false; w.tick(true); assert.equal(w.box(), true);
    w.online = true; w.api.handle({ type: 'hello', resumes: [w.item({ auto: false, reason: 'off' })] });
    assert.deepEqual(w.sent, [{ action: 'resume_auto', session_id: 'a', enabled: true }]);
    assert.equal(w.box(), true);
  },
  'T9 example 7 ask now, offline stays put'() {
    const w = world(); w.resume('scheduled'); w.online = false; w.ask(); assert(w.canAsk());
    w.online = true; w.ask(); w.ask();
    assert.deepEqual(w.sent, [{ action: 'resume_now', session_id: 'a' }]);
    assert.equal(w.text('rsm-status'), K('rsm.running'));
  },
  'N1 busy answer brings the wait back; a confirmed run ignores it'() {
    const w = world();
    const busy = { type: 'error', content: 'busy' };
    w.resume('scheduled'); w.ask(); w.api.handle(busy);
    assert(w.canAsk() && w.box() === true && w.timers.size === 1);
    w.ask(); w.api.turnEnded('a'); w.api.handle(busy, { chat: 'a' }); assert(w.canAsk()); // the other turn ended first
    w.off('partial'); w.ask(); w.api.handle({ ...busy, session_id: 'b' }); assert(!w.canAsk());
    w.api.handle(busy); assert(w.canAsk() && w.box() === null);
    w.ask(); w.resume('running'); w.api.handle(busy);
    assert.equal(w.text('rsm-status'), K('rsm.running'));
    w.api.opened('a', { busy: false }); assert.equal(w.text('rsm-status'), K('rsm.done', { time: '21:10' }));
  },
  'T14 dot: lit while booked, dim otherwise, busy mark while running, flips with the box, never spoken'() {
    const w = world();
    const dot = () => ['rsm-on', 'rsm-busy'].filter((n) => w.find('rsm-card').flags.has(n)).join() || 'dim';
    w.resume('scheduled'); assert.equal(dot(), 'rsm-on'); w.tick(false); assert.equal(dot() + w.text('rsm-status'), 'dim' + K('rsm.why.off'));
    w.tick(true); assert.equal(dot() + w.text('rsm-status'), 'rsm-on' + K('rsm.scheduled', { time: '23:40' })); // words carry no mark
    w.resume('running'); assert.equal(dot(), 'rsm-busy'); w.api.turnEnded('a'); assert.equal(dot(), 'dim');
    for (const s of ['partial', 'no_reset', 'too_far', 'max_attempts', 'cancelled', 'gone']) { w.resume('scheduled'); w.resume(/^[cg]/.test(s) ? s : 'off', { auto: false, reason: s }); assert.equal(dot(), 'dim', s); }
    assert.equal(window.NaotaResumeCard.view({ phase: 'limit', at: T0 / 1000 }, T0, K).mark, 'dim');
    const css = fs.readFileSync(path.join(DASHBOARD, 'resume-card.css'), 'utf8'); // empty content is silent; fixed size; halo; still
    assert(/\.rsm-status::before \{\s*content: "";\s*display: inline-block;\s*width: 8px;/.test(css) && /\n\.rsm-on [^\n]*box-shadow/.test(css) && !/\n\.rsm-on [^\n]*animation|transition/.test(css));
  },
  'T16 only partial has the button; leaving it closes our open box, never another one'() {
    withInfo((info) => {
      const w = world(); const has = () => !!w.find('info-btn');
      const leave = { ask: () => w.ask(), done: () => { w.resume('running'); w.api.turnEnded('a'); }, forget: () => w.api.forget('a'),
        cancelled: () => w.resume('cancelled'), gone: () => w.resume('gone'), other: () => { w.chat = 'b'; w.api.opened('b'); w.chat = 'a'; } };
      for (const r of ['no_reset', 'too_far', 'max_attempts', 'off', '']) { w.resume(r ? 'off' : 'scheduled', { auto: !r, reason: r }); assert(!has(), r); }
      for (const [name, go] of Object.entries(leave)) for (const open of [true, false]) {
        w.off('partial'); w.find('info-btn').setAttribute('aria-expanded', String(open)); info.closed = 0;
        go(); assert(!has() && !w.find('info-body'), name); assert.equal(info.closed, open ? 1 : 0, name);
      }
      w.off('partial'); w.ask(); w.api.handle({ type: 'error', content: 'busy' }); assert(has()); // N1
    });
  },
  'T16 N3 same button through updates and languages, outside the status, sends nothing'() {
    withInfo((info) => {
      const w = world(); w.off('partial');
      const b = w.find('info-btn'); const body = w.find('info-body'); b.setAttribute('aria-expanded', 'true');
      assert(b.parent === body.parent && b.parent.kids.indexOf(b) < b.parent.kids.indexOf(body) && !w.find('info-btn', w.find('rsm-status')));
      for (let e = b; e; e = e.parent) { assert(e.tag !== 'label'); if (e.on.click) e.on.click(); } // the click bubbles up
      assert.equal(w.sent.length, 0); assert(w.canAsk() && w.text('rsm-status') === K('rsm.why.partial'));
      w.off('partial', { wait_seconds: 5 }); assert(w.find('info-btn') === b && w.find('info-body') === body);
      lang = 'en'; winEvents['naota:i18n']();
      assert(w.find('info-btn') === b && b.attrs['aria-label'] === dicts.en['rsm.tip.name'] && b.attrs.title === dicts.en['rsm.tip.name']);
      assert.equal(w.find('info-body').textContent, dicts.en['rsm.tip.partial']); assert.equal(b.parent.kids.length, 2); assert.equal(info.closed, 0);
      lang = 'vi';
    });
  },
  'T16 no NaotaInfo yet: the reminder is plain on the card; hostile words never become HTML'() {
    const w = world(); w.off('partial'); assert.equal(w.text('rsm-note'), K('rsm.tip.partial')); assert(!w.find('info-btn'));
    withInfo(() => { w.off('partial'); assert(w.find('info-btn') && !w.find('rsm-note')); });
    const kept = dicts.vi; const evil = '<img src=x onerror="a()">&\'';
    dicts.vi = { ...kept, 'rsm.tip.partial': evil, 'rsm.tip.name': evil };
    const check = (name) => { const v = world(); v.off('partial'); const e = v.find(name); assert(e.textContent === evil && !e.kids.length && !v.chatEl.querySelector('img')); };
    try { check('rsm-note'); withInfo(() => check('info-body')); } finally { dicts.vi = kept; }
  },
  'T15 every sentence on the card fits in 100 characters, both languages, blanks filled with their longest value'() {
    for (const [l, d] of Object.entries(dicts)) for (const [key, s] of Object.entries(d)) if (key !== 'rsm.tip.partial') assert(s.replace(/\{\w+\}/g, '23 hours 59 minutes').length <= 100, `${l} ${key}`);
  },
  'T17 time runs out on an open page: the main line changes by itself and says it once'() {
    const w = world(); w.resume('scheduled');
    while (w.timers.size) { assert(w.lines().join().includes('23:40')); w.advance(); }
    assert.equal(w.now, T0 + 150 * 60000 + 1); assert.deepEqual(w.lines(), [K('rsm.due')]);
    assert(w.find('rsm-card').flags.has('rsm-on') && w.box() === true && w.canAsk());
    w.tick(false); assert.equal(w.text('rsm-status'), K('rsm.why.off')); w.tick(true); assert.deepEqual(w.lines(), [K('rsm.due')]);
    w.ask(); assert.equal(w.sent.pop().action, 'resume_now');
  },
  'T17 N4 due while the chat is busy, or card built after the time: right at once; a new time brings the timed line back'() {
    const w = world(); w.resume('running'); w.resume('scheduled', { wait_seconds: 0 });
    assert(w.text('rsm-status') === K('rsm.due') && w.canAsk() && w.box() === true && !w.timers.size);
    w.clearChat(); w.now = T0 + 152 * 60000;
    w.api.handle({ type: 'hello', resumes: [w.item({ wait_seconds: 0 })] }); w.bubble(); w.api.opened('a');
    assert.deepEqual(w.lines(), [K('rsm.due')]);
    w.resume('scheduled', { resume_at: T0 / 1000 + 160 * MIN, wait_seconds: 8 * MIN });
    assert.deepEqual(w.lines(), [K('rsm.scheduled', { time: '23:50' }), 'Còn 8 phút nữa.', K('rsm.keep_on')]); assert.equal(w.timers.size, 1);
  },
  'T17 L2 wrong device clock: main line and countdown agree'() {
    for (const hours of [-5, 5]) {
      const w = world(); w.now += hours * 3600000; w.resume('scheduled');
      assert(w.text('rsm-status').includes('23:40') && w.text('rsm-left') === 'Còn 2 giờ 30 phút nữa.', hours);
      w.resume('scheduled', { wait_seconds: 0 }); assert.deepEqual(w.lines(), [K('rsm.due')], hours);
    }
  },
  'T18 booked, time known or not: the computer running NAOTA must stay on; reasons still hold days later'() {
    const must = { vi: /đóng trang.*điện thoại.*máy đang chạy NAOTA phải còn bật/, en: /close this page.*phone.*computer that runs NAOTA must stay on/ };
    for (lang of ['vi', 'en']) for (const at of [T0 / 1000 + 7 * 86400, 0]) {
      const w = world(); w.resume('scheduled', { resume_at: at, wait_seconds: at ? 7 * 86400 : 0 });
      const all = w.lines().join(' '); assert(must[lang].test(all) && w.lines().every((s) => s.length <= 100) && !/tắt máy|turn off (your|the) computer/i.test(all), all);
      w.off('off'); assert(!must[lang].test(w.lines().join(' ')));
    }
    lang = 'vi'; const wrong = { too_far: /ngày nữa|from now/, max_attempts: /tạm|pause/, max_unknown: /tạm|pause/, off: /giữ|keep/ };
    for (const d of Object.values(dicts)) for (const [why, never] of Object.entries(wrong)) {
      // max_attempts and off carry the sentences of 1.177.0, which name no next step; the two written new still do.
      const s = d['rsm.why.' + why]; assert(!never.test(s), s);
      if (why === 'too_far' || why === 'max_unknown') assert(/bạn bấm hỏi lại|ask again yourself/.test(s), s);
    }
  },
  'T10 reload, reconnect, lost bookings'() {
    const w = world(); w.clearChat();
    w.api.handle({ type: 'hello', resumes: [w.item()] }); // before the chat is drawn
    w.bubble(); const last = w.bubble(); w.api.opened('a');
    assert.equal(last.kids.length, 1);
    w.resume('running'); w.api.handle({ type: 'hello', resumes: [] });
    assert.equal(w.text('rsm-status'), K('rsm.running'));
    w.resume('scheduled'); w.api.handle({ type: 'hello', resumes: [] });
    assert.equal(w.text('rsm-status'), K('rsm.gone')); assert.equal(w.timers.size, 0);
    w.clearChat(); w.bubble(); w.api.opened('a'); assert.equal(w.find('rsm-card'), null);
  },
  'T11 chats that are not open'() {
    const w = world(); w.resume('scheduled', { session_id: 'b' });
    assert(!w.find('rsm-card') && !w.timers.size);
    w.resume('cancelled', { session_id: 'b', reason: 'stopped' });
    w.clearChat(); w.bubble(); w.chat = 'b'; w.api.opened('b');
    assert.equal(w.text('rsm-status'), K('rsm.cancelled_stop'));
    w.api.forget('b'); assert.equal(w.find('rsm-card'), null);
  },
  'T13 N2 N3 real controls, quiet countdown, language change'() {
    const w = world(); w.resume('scheduled');
    const button = w.find('rsm-now');
    assert(button.tag === 'button' && button.textContent && w.find('rsm-box').parent.tag === 'label');
    assert.equal(w.find('rsm-status').attrs.role, 'status');
    const before = w.text('rsm-status'); w.advance(); assert.equal(w.text('rsm-status'), before);
    lang = 'en'; winEvents['naota:i18n'](); assert.equal(w.text('rsm-now'), 'Run it again'); assert.equal(w.find('rsm-now'), button);
    lang = 'vi';
  },
  'L1 broken messages; L2 wrong device clock'() {
    const w = world();
    for (const m of [null, 5, {}, { type: 'resume' }, { type: 'resume', session_id: {}, state: 'scheduled' },
      { type: 'resume', session_id: 'a', state: 'weird' }, { type: 'resume', session_id: 'z', state: 'gone' }, { type: 'error' },
      { type: 'hello' }, { type: 'hello', resumes: [null, 3, {}] }, { type: 'error', limit: 'x' }]) w.api.handle(m);
    assert.equal(w.find('rsm-card'), null);
    w.api.handle({ type: 'resume', session_id: 'a', state: 'scheduled', resume_at: 1e300, attempt: 'x', engine: 7 });
    assert(w.canAsk());
    w.now += 86400000; w.resume('scheduled'); assert.equal(w.text('rsm-left'), 'Còn 2 giờ 30 phút nữa.');
  },
  'words: same keys, every key used, no long dashes'() {
    assert.deepEqual(Object.keys(dicts.vi), Object.keys(dicts.en));
    const code = fs.readFileSync(path.join(DASHBOARD, 'resume-card.js'), 'utf8');
    const used = new Set([...code.matchAll(/'(rsm\.[\w.]+)'/g)].map((m) => m[1]));
    assert.deepEqual([...used].sort(), Object.keys(dicts.vi).filter((k) => !/\.(one|other)$/.test(k) || k === 'rsm.why.other').sort());
    assert(code.split('rsm.tip.partial').length === 2 && code.includes("infoBody(t('rsm.tip.partial'))")); // 4.3: long words only inside the call
    const files = [path.join(DASHBOARD, 'resume-card.js'), path.join(DASHBOARD, 'resume-card.css'), __filename];
    for (const f of files) assert(!/[\u2013\u2014]/.test(fs.readFileSync(f, 'utf8')), f);
    for (const l of ['vi', 'en']) assert(!/[\u2013\u2014]/.test(JSON.stringify(dicts[l])), l);
  },
};
let bad = 0;
for (const [name, fn] of Object.entries(tests)) {
  try { fn(); console.log('ok  ', name); } catch (e) { bad += 1; lang = 'vi'; console.log('FAIL', name, e.stack.split('\n').slice(0, 9).join('\n')); }
}
console.log(`${Object.keys(tests).length - bad}/${Object.keys(tests).length}`);
process.exit(bad ? 1 : 0);
