// Run: node tests/js/test_chat_follow.js
'use strict';
const assert = require('node:assert');
const source = require('node:fs').readFileSync(require('node:path').join(__dirname, '../../dashboard', 'chat-follow.js'), 'utf8');

// ---- a small browser: block layout, scroll, frames, observers, pointer ----
function browser(missing = []) {
  let now = 0; let ids = 0; let layoutReads = 0;
  let rafs = new Map(); const timers = new Map();
  const observers = new Set(); const listeners = [];
  const words = { 'app.scroll_bottom': 'Bottom', 'app.new_msg': 'New', 'app.new_msg_title': 'See new' };
  const listen = (target) => (type, fn, opts) => {
    const item = { target, type, fn }; listeners.push(item);
    opts.signal.addEventListener('abort', () => listeners.splice(listeners.indexOf(item), 1));
  };
  const fire = (target, type, event = {}) => listeners
    .filter((l) => l.target === target && l.type === type).forEach((l) => l.fn({ type, ...event }));

  class El {
    constructor(cls = '', height = 0, attrs = {}) {
      Object.assign(this, { cls: new Set(cls.split(' ').filter(Boolean)), own: height, attrs: { ...attrs },
        kids: [], parentNode: null, style: {}, nodeType: 1, gone: false, writes: 0, text: '' });
      this.addEventListener = listen(this);
      this.classList = { toggle: (c, on) => { this.writes++; this.cls[on ? 'add' : 'delete'](c); },
        contains: (c) => this.cls.has(c) };
    }
    set className(v) { this.cls = new Set(v.split(' ').filter(Boolean)); }
    set innerHTML(v) { this.writes++; this.text = v; }
    get children() { return this.kids; }
    get height() { return this.gone ? 0 : this.own + this.kids.reduce((s, k) => s + k.height, 0); }
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
    setAttribute(k, v) { this.writes++; this.attrs[k] = v; }
    add(...els) { return this.insert(this.kids.length, ...els); }
    insert(at, ...els) {
      els.forEach((e, i) => { e.remove(); this.kids.splice(at + i, 0, e); e.parentNode = this; });
      if (els.length) this.changed(els, []);
      return this;
    }
    append(v) { this.text += v; }
    remove() {
      const p = this.parentNode; if (!p) return;
      p.kids.splice(p.kids.indexOf(this), 1); this.parentNode = null; p.changed([], [this]);
    }
    changed(addedNodes, removedNodes) {
      observers.forEach((o) => { if (o.pane === this) o.records.push({ addedNodes, removedNodes }); });
    }
    contains(el) { for (let e = el; e; e = e.parentNode) if (e === this) return true; return false; }
    matches(sel) { return sel.split(',').some((s) => this.cls.has(s.trim().slice(1))); }
    closest(sel) { for (let e = this; e; e = e.parentNode) if (e.matches && e.matches(sel)) return e; return null; }
    querySelectorAll(sel) { return this.kids.flatMap((k) => [...(k.matches(sel) ? [k] : []), ...k.querySelectorAll(sel)]); }
    getBoundingClientRect() {
      if (this.frame !== undefined) return { top: 100, bottom: 100 + this.frame, height: this.frame, width: 300 };
      let top = 0;
      for (let e = this; e.parentNode; e = e.parentNode) {
        const p = e.parentNode;
        top += p.own * (p.frame === undefined) + p.kids.slice(0, p.kids.indexOf(e)).reduce((s, k) => s + k.height, 0);
        if (p.frame !== undefined) { top += 100 - p.scrollTop; break; }
      }
      const height = this.height;
      return { top, bottom: top + height, height, width: height ? 300 : 0 };
    }
  }
  class Pane extends El {
    constructor(frame) { super('pane'); this.frame = frame; this.pos = 0; this.seen = 0; this.sets = 0; }
    get clientHeight() { return this.gone ? 0 : this.frame; }
    get scrollHeight() { layoutReads++; return this.gone ? 0 : Math.max(this.frame, this.kids.reduce((s, k) => s + k.height, 0)); }
    get scrollTop() {
      if (this.gone) this.pos = 0;
      this.pos = Math.min(Math.max(0, this.pos), Math.max(0, this.scrollHeight - this.clientHeight)); return this.pos;
    }
    set scrollTop(v) { this.sets++; this.pos = v; this.pos = this.scrollTop; }
    get gap() { return this.scrollHeight - this.clientHeight - this.scrollTop; }
  }
  const sizeOf = (e) => (e.frame !== undefined ? e.clientHeight : e.height);
  const w = {
    AbortController, performance: { now: () => now }, addEventListener: null,
    t: (k) => words[k], ic: (n) => `<svg ${n}>`,
    requestAnimationFrame: (fn) => { rafs.set(++ids, fn); return ids; },
    cancelAnimationFrame: (id) => rafs.delete(id),
    setTimeout: (fn, ms) => { timers.set(++ids, { fn, at: now + ms }); return ids; },
    clearTimeout: (id) => timers.delete(id),
    ResizeObserver: class {
      constructor(fn) { this.fn = fn; this.map = new Map(); observers.add(this); }
      observe(e) { if (!this.map.has(e)) this.map.set(e, 0); }
      unobserve(e) { this.map.delete(e); }
      disconnect() { observers.delete(this); }
    },
    MutationObserver: class {
      constructor(fn) { this.fn = fn; this.records = []; observers.add(this); }
      observe(pane) { this.pane = pane; }
      disconnect() { observers.delete(this); }
    },
  };
  w.addEventListener = listen(w);
  const env = { w, words, fire, panes: [], mouse: null, El, reads: () => layoutReads,
    alive: () => listeners.length + rafs.size + timers.size + observers.size };
  w.document = { createElement: () => new El(), elementFromPoint: (x, y) => env.at(y) };
  missing.forEach((name) => { if (name === 'elementFromPoint') delete w.document[name]; else delete w[name]; });
  env.at = (y) => {
    const dig = (e) => { for (const k of e.kids) { const r = k.getBoundingClientRect(); if (y >= r.top && y < r.bottom) return dig(k); } return e; };
    return dig(env.panes[0]);
  };
  const mutations = () => observers.forEach((o) => { if (o.records && o.records.length) o.fn(o.records.splice(0)); });
  // One rendering step, in the browser's order.
  env.frame = (ms = 16) => {
    mutations(); now += ms;
    for (const [id, t] of [...timers]) if (t.at <= now) { timers.delete(id); t.fn(); }
    env.panes.forEach((p) => { if (p.scrollTop !== p.seen) { p.seen = p.pos; fire(p, 'scroll'); } });
    const due = rafs; rafs = new Map(); due.forEach((fn) => fn());
    mutations();
    observers.forEach((o) => {
      if (!o.map) return; let hit = false;
      o.map.forEach((old, e) => { if (sizeOf(e) !== old) { o.map.set(e, sizeOf(e)); hit = true; } });
      if (hit) o.fn([]);
    });
  };
  env.wait = (ms) => { for (let t = 0; t < ms; t += 16) env.frame(); };
  env.move = (y, type = 'mouse') => { // two moves: a hand never teleports
    for (const d of [1, 0]) fire(env.panes[0], 'pointermove', { pointerType: type, clientX: 50, clientY: y + d, target: env.at(y + d) });
  };
  env.pane = (frame) => { const p = new Pane(frame); new El('home').add(p); env.panes.push(p); return p; };
  new Function('window', source)(w);
  return env;
}

const TEAM = { message: '.doi-tin', tools: '.doi-hacts, .tm-rx', key: 'data-mid', className: 'nt-new-msg tm-new-msg' };
const MAIN = { message: '.msg', tools: '.tin-lam, .camxuc-tro', id: 'moiTinNut' };

// A chat of `count` messages, 100 px each (80 of text, 20 of tools), 500 px frame, at the end.
function chat({ team = false, count = 30, missing, frame = 500 } = {}) {
  const env = browser(missing); const pane = env.pane(frame); const opts = team ? TEAM : MAIN;
  const make = (id, text = 80) => new env.El(team ? 'doi-tin' : 'msg', 0, team && id !== undefined ? { 'data-mid': String(id) } : {})
    .add(new env.El('body', text), new env.El(team ? 'doi-hacts' : 'tin-lam', 20));
  for (let i = 0; i < count; i++) pane.add(make(i));
  const f = env.w.followChat(pane, opts);
  pane.add(f.button);
  const say = (text, id) => { const m = make(id, text); pane.insert(pane.kids.indexOf(f.button), m); f.grew(); return m; };
  const pull = (to) => { pane.scrollTop = to; env.frame(); };
  const shown = () => (f.button.cls.has('show') ? (f.button.cls.has('has-new') ? 'news' : 'plain') : 'hidden');
  env.wait(400); f.toBottom(); env.frame();
  return { env, pane, f, make, say, pull, shown, msgs: () => pane.kids.filter((k) => k !== f.button),
    seenAt: (el) => el.getBoundingClientRect().top - 100 };
}

let passed = 0; let failed = 0;
function test(name, fn) {
  try { fn(); passed++; } catch (e) { failed++; console.log(`FAIL ${name}\n  ${e.stack.split('\n').slice(0, 9).join('\n  ')}`); }
}
const same = assert.strictEqual;
const both = (name, fn) => [false, true].forEach((team) => test(`${name} [${team ? 'team' : 'main'}]`, () => fn(chat({ team }), team)));

both('H1 H7 imposed 90 px: 89 is the end, 90 is not', (c) => {
  c.pull(2500 - 89); same(c.shown(), 'hidden'); same(c.f.isFollowing(), true);
  c.pull(2500 - 90); same(c.shown(), 'plain'); same(c.f.isFollowing(), false);
});
test('H1 content shorter than the frame is the end', () => {
  const c = chat({ count: 2 }); c.env.wait(400); same(c.shown(), 'hidden'); same(c.f.isFollowing(), true);
});
both('H2 example 1: message, streaming and late image all keep the end in view', (c) => {
  const m = c.say(180); c.env.frame(); same(c.pane.gap, 0); same(c.pane.pos, 2700);
  m.kids[0].own += 60; c.f.grew(); c.env.frame(); same(c.pane.gap, 0);
  m.kids[0].own += 300; c.env.frame(); same(c.pane.gap, 0); same(c.shown(), 'hidden');
});
test('H2 a light pull of 60 px still follows, and is not undone while nothing changes', () => {
  const c = chat(); c.pull(2440); c.env.wait(600); same(c.pane.pos, 2440);
  c.say(180); c.env.wait(400); same(c.pane.gap, 0);
});
test('H2 content getting shorter is not a pull', () => {
  const c = chat(); c.msgs().slice(25).forEach((m) => m.remove()); c.env.frame(); same(c.shown(), 'hidden');
  c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
both('H3 a shorter frame keeps the newest message in view', (c) => {
  c.pane.frame = 250; c.env.frame(); same(c.pane.gap, 0);
  c.pull(1000); c.pane.frame = 200; c.env.frame(); same(c.pane.pos, 1000);
});
both('H4 a message landing right as the owner pulls up, before any scroll event', (c) => {
  c.pane.scrollTop = 2409; c.say(180); c.env.frame(); same(c.pane.pos, 2409); same(c.shown(), 'news');
  c.msgs()[29].kids[0].own += 300; c.pane.frame = 400; c.env.wait(600); same(c.pane.pos, 2409);
});
test('H4 streaming never drags back a slow animated pull that starts inside the zone', () => {
  const c = chat(); const m = c.say(80); c.env.frame(); let at = c.pane.pos;
  for (let i = 0; i < 40; i++) { c.pane.scrollTop = at -= 5; m.kids[0].own += 20; c.f.grew(); c.env.frame(); same(c.pane.pos, at); }
  same(c.shown(), 'news');
});
test('H4 a wheel turn holds the pane before its first pixel', () => {
  const c = chat(); c.env.fire(c.pane, 'wheel', { deltaY: -100 }); c.say(180); c.env.frame(); same(c.pane.pos, 2500);
  c.env.wait(400); same(c.pane.gap, 0);
});
test('H4 example 2: back to 50 px from the end follows again, also as a message lands', () => {
  const c = chat(); c.pull(2409); same(c.shown(), 'plain'); c.say(180); c.env.frame(); same(c.shown(), 'news');
  c.pull(2650); same(c.shown(), 'hidden'); c.say(80); c.env.wait(400); same(c.pane.gap, 0);
  c.pull(1000); c.pane.scrollTop = 2780; c.say(180); c.env.frame(); same(c.pane.gap, 0);
});
both('H5 toBottom and the button go to the end from anywhere and follow again', (c) => {
  c.pull(300); c.f.toBottom(); same(c.pane.gap, 0); same(c.shown(), 'hidden');
  c.say(180); c.env.frame(); same(c.pane.gap, 0);
  c.pull(300); c.env.fire(c.f.button, 'click'); same(c.pane.gap, 0); same(c.f.isFollowing(), true);
});
both('H6 example 5: a smooth trip from the end survives a message after 40 px', (c) => {
  c.f.release(); same(c.shown(), 'hidden'); c.env.frame(); c.pull(2490); c.pull(2460);
  c.say(180); c.env.frame(); same(c.pane.pos, 2460); same(c.shown(), 'news');
  for (let p = 2300; p >= 300; p -= 200) c.pull(p);
  c.env.wait(600); same(c.pane.pos, 300); same(c.shown(), 'news');
});
test('H6 a stall right after the click does not end the trip', () => {
  const c = chat(); c.f.release(); c.env.frame(1000); c.env.wait(80); c.say(80); c.env.frame(); same(c.pane.pos, 2500);
});
test('H6 stopping inside the end zone is the end again; stopping above is not', () => {
  const c = chat(); c.f.release(); c.pull(2450); same(c.f.isFollowing(), false); c.env.wait(400);
  same(c.f.isFollowing(), true); same(c.shown(), 'hidden'); c.say(80); c.env.frame(); same(c.pane.gap, 0);
  c.f.release(); c.f.toBottom(); same(c.f.isFollowing(), true);
});
both('H8 only new content turns the button; reaching the end turns it back', (c, team) => {
  c.pull(1000); c.msgs()[29].kids[0].own += 300; c.env.wait(100); same(c.shown(), 'plain'); same(c.pane.pos, 1000);
  c.f.edit(() => c.pane.insert(0, c.make('old'))); c.env.wait(100); same(c.shown(), 'plain');
  c.say(20, team ? 'n' : undefined); c.env.frame(); same(c.shown(), 'news');
  c.pull(99999); same(c.shown(), 'hidden'); c.pull(1000); same(c.shown(), 'plain');
});
test('H8 content already seen at the end is not new later', () => {
  const c = chat(); c.f.grew(); c.env.frame(); c.pull(1000); same(c.shown(), 'plain');
});
test('H7 H9 contract: icon, words, both labels, language change', () => {
  const c = chat(); const b = c.f.button; same(b.id, 'moiTinNut'); c.pull(1000);
  same(b.text, '<svg chevron-down>'); same(b.title, 'Bottom'); same(b.attrs['aria-label'], 'Bottom');
  same(b.attrs['aria-hidden'], 'false'); c.say(80); c.env.frame();
  same(b.text, '<svg chevron-down>New'); same(b.title, 'See new'); same(b.attrs['aria-label'], 'See new');
  Object.assign(c.env.words, { 'app.new_msg': 'Moi', 'app.new_msg_title': 'Xem', 'app.scroll_bottom': 'Cuoi' });
  c.env.fire(c.env.w, 'naota:i18n'); same(b.text, '<svg chevron-down>Moi'); same(b.attrs['aria-label'], 'Xem');
  c.f.toBottom(); same(b.title, 'Cuoi'); same(b.attrs['aria-hidden'], 'true');
  assert(chat({ team: true }).f.button.cls.has('tm-new-msg'));
});
both('H10 H11 example 4: still while on a tool, caught up as soon as the pointer leaves', (c) => {
  c.env.move(100 + 490); const m = c.say(80);
  for (let i = 0; i < 60; i++) { m.kids[0].own += 20; c.f.grew(); c.env.frame(); same(c.pane.pos, 2500); }
  same(c.shown(), 'hidden'); same(c.f.isFollowing(), true);
  c.env.fire(c.pane, 'pointerleave', { pointerType: 'mouse' }); same(c.pane.gap, 0);
});
test('H10 the tool of the growing message itself stays under the hand', () => {
  const c = chat(); c.env.move(590); const m = c.msgs()[29];
  for (let i = 0; i < 50; i++) { m.kids[0].own += 10; c.f.grew(); c.env.frame(); same(c.seenAt(m.kids[1]), 480); }
  c.pull(c.pane.pos - 95); same(c.shown(), 'news');
});
test('H10 H11 crossing a message holds 500 ms, then a resting pointer does not', () => {
  const c = chat(); c.env.move(540); c.say(80); c.env.wait(480); same(c.pane.pos, 2500);
  c.env.wait(48); same(c.pane.gap, 0); c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
test('H10 a tool sliding under a resting pointer is not aimed at', () => {
  const c = chat(); c.env.move(540); c.env.wait(600); c.say(10); c.env.frame();
  c.env.fire(c.pane, 'pointermove', { pointerType: 'mouse', clientX: 50, clientY: 540, target: c.msgs()[29].kids[1] });
  c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
test('H10 H11 the aimed tool being redrawn away ends the hold', () => {
  const c = chat(); c.env.move(590); c.env.wait(600); c.msgs()[29].kids[1].remove(); c.msgs()[29].kids[0].own += 20;
  c.say(400); c.env.frame(); same(c.pane.gap, 0);
});
test('H4 H10 a pull while held is measured from the end the owner saw', () => {
  const c = chat(); c.env.move(590); c.say(400); c.env.frame(); c.pull(2450); same(c.shown(), 'hidden');
  c.pull(2410); same(c.shown(), 'news'); c.env.wait(700); same(c.pane.pos, 2410);
});
test('H5 H11 toBottom does not wait for the pointer', () => {
  const c = chat(); c.env.move(590); c.say(80); c.f.toBottom(); same(c.pane.gap, 0); c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
test('H12 touch never holds', () => {
  const c = chat(); c.env.move(590, 'touch'); c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
both('H13 example 3: 40 older messages, the read one stays cut by 50 px', (c, team) => {
  c.pull(350); const read = c.msgs()[3]; same(c.seenAt(read), -50);
  const top = new c.env.El('older', 40); c.pane.insert(0, top); c.pull(390);
  c.f.edit(() => {
    top.remove(); const old = Array.from({ length: 40 }, (_, i) => c.make(`o${i}`)); c.pane.insert(0, ...old);
    if (team) {
      const fresh = c.msgs().map((m) => c.make(m.attrs['data-mid'], m.attrs['data-mid'] === '6' ? 380 : 80));
      c.msgs().forEach((m) => m.remove()); c.pane.scrollTop; c.pane.insert(0, ...fresh);
    }
  });
  const find = () => (team ? c.msgs().find((m) => m.attrs['data-mid'] === '3') : read);
  same(c.seenAt(find()), -50); c.msgs()[65].kids[0].own += 300; c.env.wait(100); same(c.seenAt(find()), -50);
  c.msgs()[5].kids[0].own += 300; c.env.wait(100); same(c.seenAt(find()), -50); same(c.shown(), 'plain');
});
test('H13 an image above the line being read, inside the same message', () => {
  const c = chat(); const m = c.msgs()[3]; m.insert(0, new c.env.El('img', 50)); c.pull(400); const text = m.kids[1];
  same(c.seenAt(text), -50); m.kids[0].own += 200; c.env.frame(); same(c.seenAt(text), -50);
});
test('H13 the read message is gone after a redraw: near the old place', () => {
  const c = chat({ team: true }); c.pull(1250); const at = c.seenAt(c.msgs()[13]); const hidden = c.msgs()[7]; hidden.gone = true; c.env.frame();
  const keep = c.msgs().filter((_, i) => i !== 12).map((m) => c.make(m.attrs['data-mid']));
  c.f.edit(() => { c.msgs().forEach((m) => m.remove()); c.pane.insert(0, ...keep); });
  const next = c.msgs().find((m) => m.attrs['data-mid'] === '13'); assert(Math.abs(c.seenAt(next) - at) <= 1);
});
test('H13 nothing survives a redraw: neither the top nor the end', () => {
  for (const count of [30, 14]) {
    const c = chat({ team: true }); c.pull(800);
    c.f.edit(() => { c.msgs().forEach((m) => m.remove()); for (let i = 0; i < count; i++) c.pane.insert(0, c.make(`x${i}`)); });
    c.env.wait(100); assert(c.pane.pos > 100 && c.pane.gap > 90, `${count}: ${c.pane.pos}`);
  }
});
test('H13 older messages do not move an owner resting 60 px from the end', () => {
  const c = chat(); c.pull(2440); c.env.wait(400); const m = c.msgs()[25]; const at = c.seenAt(m);
  c.f.edit(() => c.pane.insert(0, c.make(), c.make())); c.env.wait(400); same(c.seenAt(m), at);
});
both('H14 nobody scrolls inside edit, not even toBottom; the button keeps its form', (c) => {
  c.pull(1000); const sets = c.pane.sets;
  c.f.edit(() => { c.say(80); c.f.toBottom(); c.env.frame(); same(c.pane.sets, sets); same(c.shown(), 'plain'); });
  c.env.wait(100); same(c.pane.pos, 1000); same(c.shown(), 'plain'); same(c.f.edit(() => 7), 7);
  c.f.edit(() => { c.msgs().forEach((m) => m.remove()); c.pane.insert(0, ...Array.from({ length: 50 }, (_, i) => c.make(`z${i}`))); });
  c.f.toBottom(); c.env.frame(); same(c.pane.gap, 0); same(c.f.isFollowing(), true);
});
test('H14 a failed insert is reported and the chat still follows', () => {
  const c = chat(); assert.throws(() => c.f.edit(() => { c.pane.insert(0, c.make()); throw new Error('x'); }), /x/);
  c.env.frame(); c.say(80); c.env.frame(); same(c.pane.gap, 0);
});
test('H2 H14 a redraw that adds a message at the end is followed', () => {
  const c = chat({ team: true }); const next = [...c.msgs().map((m) => c.make(m.attrs['data-mid'])), c.make('new')];
  c.f.edit(() => { c.msgs().forEach((m) => m.remove()); c.pane.insert(0, ...next); }); c.env.frame(); same(c.pane.gap, 0);
});
test('H15 streaming never touches the button, writes and measures a few times per change', () => {
  const c = chat(); const m = c.say(80); c.env.frame(); const w = c.f.button.writes; const s = c.pane.sets; const r = c.env.reads();
  for (let i = 0; i < 1000; i++) { m.kids[0].own += 5; for (let j = 0; j < 5; j++) c.f.grew(); c.env.frame(); }
  same(c.f.button.writes, w); same(c.pane.sets - s, 1000); same(c.pane.gap, 0);
  const idle = c.env.reads(); c.env.wait(1600); assert((c.env.reads() - idle) < (idle - r)); same(c.pane.sets - s, 1000);
});
test('H16 a destroyed pane leaves nothing behind and never reacts', () => {
  const c = chat(); c.env.move(590); c.f.release(); c.say(80); c.f.destroy(); c.f.destroy();
  same(c.env.alive(), 0); const p = c.pane.pos; c.f.toBottom(); c.f.release(); c.f.grew(); c.f.edit(() => c.f.isFollowing());
  c.env.wait(400); same(c.pane.pos, p); same(c.env.alive(), 0); same(c.f.button.parentNode, null);
});
test('H16 two live panes do not mix', () => {
  const c = chat(); const other = c.env.pane(500); for (let i = 0; i < 30; i++) other.add(new c.env.El('doi-tin', 100));
  const g = c.env.w.followChat(other, TEAM); c.env.frame(); c.pull(1000); same(other.gap, 0); same(g.isFollowing(), true);
  g.destroy(); c.say(80); c.env.frame(); same(c.shown(), 'news'); c.f.toBottom(); same(c.pane.gap, 0);
});
test('H16 hidden and shown, position restored before or after the unit notices', () => {
  for (const late of [false, true]) for (const start of [2500, 1000]) {
    const c = chat(); c.pull(start); c.pane.gone = true; c.env.wait(100); c.say(180); c.env.wait(100);
    c.pane.gone = false; if (late) c.env.frame(); c.pane.scrollTop = start; c.env.wait(400);
    same(c.pane.pos, start === 2500 ? 2700 : 1000); same(c.shown(), start === 2500 ? 'hidden' : 'news');
  }
});
test('H16 moved to another screen of the page', () => {
  for (const start of [2500, 1000]) for (const frame of [500, 300]) {
    const c = chat(); c.pull(start); new c.env.El('screen').add(c.pane); c.pane.pos = 0; c.pane.frame = frame; c.f.isFollowing();
    c.pane.scrollTop = start; c.env.wait(400); c.say(80); c.env.wait(400);
    if (start === 2500) same(c.pane.gap, 0); else same(c.pane.pos, 1000);
  }
});
test('H17 each missing ability costs only its own part', () => {
  for (const name of ['ResizeObserver', 'MutationObserver', 'elementFromPoint', 'ic', 't']) {
    const c = chat({ missing: [name] }); c.say(180); c.env.frame(); same(c.pane.gap, 0, name);
    c.pull(1000); c.say(80); c.env.frame(); same(c.pane.pos, 1000); same(c.shown(), 'news');
    if (name === 'ic') assert(c.f.button.text.startsWith('\u2193')); c.f.toBottom(); same(c.pane.gap, 0); c.f.destroy(); same(c.env.alive(), 0);
  }
});
console.log(`${passed} passed, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
