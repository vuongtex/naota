/* A small page made by hand: elements, events, clock, network. Only what the chat parts use. */
'use strict';
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const camel = (s) => s.replace(/-(\w)/g, (m, c) => c.toUpperCase());

function parseOne(text) {
  const part = { tag: '', tests: [] };
  const re = /^([\w-]+|\*)|\.([\w-]+)|#([\w-]+)|\[([\w-]+)(?:="([^"]*)")?\]|:([\w-]+)/g;
  let used = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    used += m[0].length;
    if (m[1]) part.tag = m[1] === '*' ? '' : m[1].toUpperCase();
    else if (m[2]) part.tests.push((e) => e.classList.contains(m[2]));
    else if (m[3]) part.tests.push((e) => e.getAttribute('id') === m[3]);
    else if (m[4]) part.tests.push((e) => e.hasAttribute(m[4]) && (m[5] === undefined || e.getAttribute(m[4]) === m[5]));
    else if (m[6] === 'focus-visible') part.tests.push((e) => e.page.document.activeElement === e && e.page.keyboard);
    else throw new Error('selector ' + text);
  }
  if (used !== text.length) throw new Error('selector ' + text);
  return part;
}
const parsed = new Map();
function selector(text) {
  if (!parsed.has(text)) parsed.set(text, text.split(',').map((s) => s.trim().split(/\s+/).map(parseOne)));
  return parsed.get(text);
}
const fits = (e, p) => (!p.tag || e.tagName === p.tag) && p.tests.every((t) => t(e));
function matches(el, text) {
  return selector(text).some((chain) => {
    if (!fits(el, chain[chain.length - 1])) return false;
    let up = el.parentNode;
    for (let i = chain.length - 2; i >= 0; i--) {
      while (up && !(up.nodeType === 1 && fits(up, chain[i]))) up = up.parentNode;
      if (!up) return false;
      up = up.parentNode;
    }
    return true;
  });
}

class Target {
  constructor(page) { this.page = page; this.heard = []; }
  addEventListener(type, fn, opts) {
    const capture = opts === true || !!(opts && opts.capture);
    if (this.heard.some((h) => h.type === type && h.fn === fn && h.capture === capture)) return;
    this.heard.push({ type, fn, capture, once: !!(opts && opts.once) });
  }
  removeEventListener(type, fn, opts) {
    const capture = opts === true || !!(opts && opts.capture);
    this.heard = this.heard.filter((h) => !(h.type === type && h.fn === fn && h.capture === capture));
  }
  dispatchEvent(e) {
    e.target = e.target || this;
    e.timeStamp = e.timeStamp || this.page.time;
    const way = [];
    for (let n = this; n; n = n.parentNode) way.push(n);
    const top = way[way.length - 1];
    if (top.nodeType === 9) way.push(this.page.window);
    const run = (node, capture) => {
      for (const h of node.heard.slice()) {
        if (e.halted) return;
        if (h.type !== e.type || h.capture !== capture || !node.heard.includes(h)) continue;
        if (h.once) node.heard = node.heard.filter((x) => x !== h);
        h.fn.call(node, e);
      }
    };
    way.slice().reverse().forEach((n) => { if (!e.stopped) run(n, true); });
    way.forEach((n, i) => { if (!e.stopped && (i === 0 || e.bubbles !== false)) run(n, false); });
    return !e.defaultPrevented;
  }
}

class Node extends Target {
  constructor(page, type) { super(page); this.nodeType = type; this.childNodes = []; this.parentNode = null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n.nodeType === 9; }
  get firstChild() { return this.childNodes[0] || null; }
  get textContent() { return this.nodeType === 3 ? this.nodeValue : this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(v) { this.replaceChildren(...(v === '' ? [] : [String(v)])); }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  _put(nodes, before) {
    for (let n of nodes) {
      if (typeof n !== 'object') { const t = new Node(this.page, 3); t.nodeValue = String(n); n = t; }
      if (n.nodeType === 11) { this._put(n.childNodes.slice(), before); continue; }
      if (n === before) continue;
      if (n.parentNode) n.remove();
      const at = before ? this.childNodes.indexOf(before) : this.childNodes.length;
      this.childNodes.splice(at, 0, n);
      n.parentNode = this;
      this.page.changed(this, 'childList', { addedNodes: [n], removedNodes: [] });
    }
  }
  append(...n) { this._put(n, null); }
  prepend(...n) { this._put(n, this.childNodes[0] || null); }
  insertBefore(n, ref) { this._put([n], ref); }
  replaceChildren(...n) { this.childNodes.slice().forEach((c) => c.remove()); this._put(n, null); }
  after(...n) { this.parentNode._put(n, this.nextSibling); }
  get nextSibling() { const s = this.parentNode.childNodes; return s[s.indexOf(this) + 1] || null; }
  remove() {
    const p = this.parentNode;
    if (!p) return;
    const doc = this.page.document;
    if (doc.activeElement !== doc.body && this.contains(doc.activeElement)) doc.activeElement = doc.body;
    p.childNodes.splice(p.childNodes.indexOf(this), 1);
    this.parentNode = null;
    this.page.changed(p, 'childList', { addedNodes: [], removedNodes: [this] });
  }
  _walk(fn) { this.childNodes.forEach((c) => { if (c.nodeType === 1) { fn(c); c._walk(fn); } }); }
  querySelectorAll(s) { const out = []; this._walk((e) => { if (matches(e, s)) out.push(e); }); return out; }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
}

class Element extends Node {
  constructor(page, tag) {
    super(page, 1);
    this.tagName = tag.toUpperCase();
    this.attrs = new Map();
    this.css = {};
    this.styles = new Map();
    this.scrollTop = 0;
    this.style = {
      setProperty: (k, v) => this.styles.set(k, String(v)),
      removeProperty: (k) => this.styles.delete(k),
      getPropertyValue: (k) => this.styles.get(k) || '',
    };
    this.classList = {
      contains: (c) => this.className.split(/\s+/).includes(c),
      add: (...cs) => cs.forEach((c) => { if (!this.classList.contains(c)) this.className = (this.className + ' ' + c).trim(); }),
      remove: (...cs) => { this.className = this.className.split(/\s+/).filter((c) => !cs.includes(c)).join(' '); },
      toggle: (c, on) => { const want = on === undefined ? !this.classList.contains(c) : on; this.classList[want ? 'add' : 'remove'](c); return want; },
    };
  }
  get className() { return this.attrs.get('class') || ''; }
  set className(v) { if (v !== this.className) this.setAttribute('class', v); }
  get attributes() { return Array.from(this.attrs, ([name, value]) => ({ name, value })); }
  getAttribute(k) { return this.attrs.has(k) ? this.attrs.get(k) : null; }
  hasAttribute(k) { return this.attrs.has(k); }
  setAttribute(k, v) { this.attrs.set(k, String(v)); this.page.changed(this, 'attributes', { attributeName: k, addedNodes: [], removedNodes: [] }); }
  removeAttribute(k) { if (this.attrs.delete(k)) this.page.changed(this, 'attributes', { attributeName: k, addedNodes: [], removedNodes: [] }); }
  get hidden() { return this.attrs.has('hidden'); }
  set hidden(v) { if (v) this.setAttribute('hidden', ''); else this.removeAttribute('hidden'); }
  /** Reads well-formed HTML only: a tag or a quote that was not escaped makes the test fail. */
  set innerHTML(v) {
    this.page.html.push(v);
    this.childNodes.slice().forEach((c) => c.remove());
    const plain = (s) => s.replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    const open = [this];
    const rest = v.replace(/<\/([\w-]+)>|<([\w-]+)((?: [\w-]+="[^"<>]*")*)>|([^<>]+)/g, (m, end, tag, attrs, text) => {
      const at = open[open.length - 1];
      if (text) at.append(plain(text));
      else if (end) assert.equal(open.pop().tagName, end.toUpperCase());
      else {
        const el = new Element(this.page, tag);
        attrs.replace(/ ([\w-]+)="([^"]*)"/g, (x, k, val) => el.setAttribute(k, plain(val)));
        at.append(el);
        open.push(el);
      }
      return '';
    });
    assert.deepEqual([rest, open.length], ['', 1], 'broken HTML');
  }
  get nextElementSibling() { let n = this.nextSibling; while (n && n.nodeType !== 1) n = n.nextSibling; return n; }
  matches(s) { return matches(this, s); }
  closest(s) { for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (matches(n, s)) return n; return null; }
  cloneNode(deep) {
    const c = new Element(this.page, this.tagName);
    this.attrs.forEach((v, k) => c.attrs.set(k, v));
    this.styles.forEach((v, k) => c.styles.set(k, v));
    if (deep) this.childNodes.forEach((n) => c.append(n.nodeType === 3 ? n.nodeValue : n.cloneNode(true)));
    return c;
  }
  // Give an element `place`: {top, height, left, width}; inside a scroll box the top is in content space.
  getBoundingClientRect() {
    const p = (typeof this.place === 'function' ? this.place() : this.place) || { top: 0, height: 0 };
    let top = p.top || 0;
    if (!p.fixed) for (let n = this.parentNode; n; n = n.parentNode) if (n.scrolls) top += n.getBoundingClientRect().top - n.scrollTop;
    const left = p.left || 0;
    return { top, left, width: p.width || 0, height: p.height || 0, bottom: top + (p.height || 0), right: left + (p.width || 0) };
  }
  get offsetHeight() { return this.getBoundingClientRect().height; }
  get offsetWidth() { return this.getBoundingClientRect().width; }
  scrollTo(o) { this.scrollTop = o.top; this.lastScroll = o; this.dispatchEvent(event('scroll', { bubbles: false })); }
  focus() {
    const doc = this.page.document;
    const old = doc.activeElement;
    if (old === this) return;
    if (old && old !== doc.body) old.dispatchEvent(event('focusout', { relatedTarget: this }));
    doc.activeElement = this;
    this.dispatchEvent(event('focusin', { relatedTarget: old }));
  }
  click() { this.dispatchEvent(event('click', {})); }
  select() {}
  setSelectionRange() {}
}

function event(type, more) {
  const e = Object.assign({ type, bubbles: true, defaultPrevented: false, stopped: false, halted: false }, more);
  e.preventDefault = () => { e.defaultPrevented = true; };
  e.stopPropagation = () => { e.stopped = true; };
  e.stopImmediatePropagation = () => { e.stopped = true; e.halted = true; };
  return e;
}

const WORDS = JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/message_tools_words.json'), 'utf8'));

function createPage(files) {
  const page = { time: 1000, html: [], watchers: [], keyboard: false, calls: [], errors: [], media: {}, words: WORDS.vi, changed() {} };
  const doc = new Node(page, 9);
  page.document = doc;
  doc.hidden = false;
  doc.documentElement = new Element(page, 'html');
  doc.body = new Element(page, 'body');
  doc._put([doc.documentElement], null);
  doc.documentElement.append(doc.body);
  doc.activeElement = doc.body;
  doc.createElement = (t) => new Element(page, t);
  doc.createDocumentFragment = () => new Node(page, 11);
  doc.getElementById = (id) => doc.querySelector('#' + id);
  doc.createRange = () => ({
    setStart(n, o) { this.startContainer = n; this.startOffset = o; },
    setEnd(n, o) { this.endContainer = n; this.endOffset = o; },
    getBoundingClientRect() { return this.startContainer.parentNode.getBoundingClientRect(); },
  });
  const win = new Target(page);
  page.window = win;
  Object.assign(win, {
    document: doc, innerWidth: 1200, innerHeight: 800, navigator: {}, CustomEvent: function CustomEvent(type, o) { return event(type, o); },
    console: { error: (e) => page.errors.push(e) },
    getComputedStyle: (el) => ({ getPropertyValue: (k) => el.styles.get(k) || el.css[k] || '', overflowX: el.css['overflow-x'] || 'visible', overflowY: el.css['overflow-y'] || 'visible' }),
    matchMedia: (q) => ({ matches: !!page.media[q] }),
    ic: (name) => '<svg data-ic="' + name + '"></svg>',
    t: (key, vars) => String(page.words[key] || key).replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? vars[k] : m)),
    getSelection: () => page.selection || { isCollapsed: true, rangeCount: 0, removeAllRanges() {}, toString: () => '' },
    fetch: (url, o) => {
      const call = { url, body: o && o.body ? JSON.parse(o.body) : null, method: (o && o.method) || 'GET' };
      page.calls.push(call);
      return new Promise((ok, no) => {
        call.answer = (status, data) => ok({ status, json: () => (data === undefined ? Promise.reject(new Error('html')) : Promise.resolve(data)) });
        call.fail = () => no(new TypeError('Failed to fetch'));
        if (page.serve) page.serve(call);
      });
    },
    MutationObserver: class {
      constructor(fn) { this.fn = fn; this.on = []; this.list = []; page.watchers.push(this); }
      observe(el, o) { this.on.push({ el, o }); }
      disconnect() { page.watchers = page.watchers.filter((w) => w !== this); }
    },
  });
  page.changed = (el, type, record) => {
    for (const w of page.watchers) {
      if (!w.on.some(({ el: root, o }) => (root === el || (o.subtree && root.contains(el))) && o[type]
        && (type !== 'attributes' || !o.attributeFilter || o.attributeFilter.includes(record.attributeName)))) continue;
      w.list.push(Object.assign({ type, target: el }, record));
      if (w.list.length === 1) Promise.resolve().then(() => { const l = w.list; w.list = []; if (page.watchers.includes(w)) w.fn(l); });
    }
  };
  // ---- clock
  let timers = [];
  let nextId = 1;
  win.setTimeout = (fn, ms) => { timers.push({ id: nextId, at: page.time + (ms || 0), fn }); return nextId++; };
  win.clearTimeout = (id) => { timers = timers.filter((x) => x.id !== id); };
  win.requestAnimationFrame = (fn) => win.setTimeout(fn, 16);
  win.cancelAnimationFrame = win.clearTimeout;
  page.timers = () => timers.length;
  page.settle = async () => { for (let i = 0; i < 60; i++) await null; };
  page.wait = async (ms) => {
    const end = page.time + ms;
    await page.settle();
    for (;;) {
      const due = timers.filter((x) => x.at <= end).sort((a, b) => a.at - b.at || a.id - b.id)[0];
      if (!due) break;
      timers = timers.filter((x) => x !== due);
      page.time = Math.max(page.time, due.at);
      due.fn();
      await page.settle();
    }
    page.time = end;
  };
  const FakeDate = class extends Date { static now() { return page.time; } };
  for (const f of files) {
    const src = fs.readFileSync(path.join(__dirname, '../../dashboard', f), 'utf8');
    new Function('window', 'document', 'Date', src)(win, doc, FakeDate);
  }
  // ---- helpers for tests
  page.make = (tag, cls, attrs, ...kids) => {
    const el = new Element(page, tag);
    if (cls) el.className = cls;
    Object.keys(attrs || {}).forEach((k) => el.setAttribute(k, attrs[k]));
    el.append(...kids);
    return el;
  };
  page.fire = (el, type, more) => { const e = event(type, more); el.dispatchEvent(e); return e; };
  page.key = (key, el, more) => page.fire(el || doc.activeElement || doc.body, 'keydown', Object.assign({ key }, more));
  page.chat = (o) => {
    const box = page.make('div', '', { id: 'chatArea' });
    box.scrolls = true;
    box.place = { top: 0, height: (o && o.height) || 600, width: 800, fixed: true };
    Object.defineProperty(box, 'clientHeight', { get: () => box.getBoundingClientRect().height });
    Object.defineProperty(box, 'scrollHeight', {
      configurable: true,
      get: () => box.childNodes.reduce((h, c) => Math.max(h, c.place && !c.place.fixed ? c.place.top + c.place.height : 0), box.clientHeight),
    });
    doc.body.append(box);
    return box;
  };
  let bottom = 0;
  page.message = (box, mine, text, o) => {
    const opt = o || {};
    const bubble = page.make('div', 'bubble', {}, mine ? page.make('div', 'utext', {}, text) : text);
    const msg = page.make('div', 'msg ' + (mine ? 'tin-nguoi2' : 'msg-naota'), { [mine ? 'data-text' : 'data-md']: text }, bubble);
    if (opt.mid != null) msg.setAttribute('data-mid', opt.mid);
    if (opt.pinned) msg.setAttribute('data-pinned', '');
    msg.place = { top: opt.top != null ? opt.top : bottom, height: opt.height || 100 };
    if (opt.top == null) bottom += msg.place.height;
    box.append(msg);
    return msg;
  };
  page.toasts = () => doc.querySelectorAll('.mdon-bao2').map((e) => e.textContent);
  page.listeners = () => {
    let n = win.heard.length + doc.heard.length;
    doc._walk((e) => { n += e.heard.length; });
    return n;
  };
  return page;
}

// ---- runner
const cases = [];
const test = (name, fn) => cases.push({ name, fn });
async function run() {
  let bad = 0;
  for (const c of cases) {
    try { await c.fn(); console.log('ok   ' + c.name); } catch (e) { bad++; console.log('FAIL ' + c.name + '\n' + String(e.stack).split('\n').slice(0, 9).join('\n').replace(/\(.*phong./g, '(')); }
  }
  console.log((cases.length - bad) + '/' + cases.length + ' passed');
  process.exitCode = bad ? 1 : 0;
}

module.exports = { createPage, event, test, run, assert, WORDS };
