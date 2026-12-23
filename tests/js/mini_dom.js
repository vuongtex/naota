// A very small DOM, enough to run the panels in node: parsing, selectors, events, focus, form values.
'use strict';

const VOID = new Set(['INPUT', 'IMG', 'BR', 'HR']);
const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', nbsp: '\u00a0' };
const decode = (s) => s.replace(/&(#\d+|\w+);/g, (m, n) => (n[0] === '#' ? String.fromCharCode(n.slice(1)) : NAMED[n] || m));
const encode = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

class Target {
  constructor() { this.heard = []; }
  addEventListener(type, fn, o) { this.heard.push({ type, fn, capture: o === true || !!(o && o.capture) }); }
  removeEventListener(type, fn) { this.heard = this.heard.filter((h) => h.type !== type || h.fn !== fn); }
  dispatchEvent(e) {
    e.target = this;
    const path = [];
    for (let n = this; n; n = n.parentNode || (n.isDocument ? n.defaultView : null)) path.push(n);
    const fire = (n, capture) => { for (const h of [...n.heard]) if (h.type === e.type && (n === this || h.capture === capture)) h.fn.call(n, e); };
    for (const n of [...path].reverse()) { if (e.stopped) break; if (n !== this) fire(n, true); }
    for (const n of e.bubbles ? path : [this]) { if (e.stopped) break; fire(n, false); }
    return !e.defaultPrevented;
  }
}

class MiniEvent {
  constructor(type, o = {}) { Object.assign(this, { bubbles: true, defaultPrevented: false, stopped: false }, o, { type }); }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this.stopped = true; }
}

class Node extends Target {
  constructor(doc, type) { super(); this.ownerDocument = doc; this.nodeType = type; this.childNodes = []; this.parentNode = null; }
  get firstChild() { return this.childNodes[0] || null; }
  get nextSibling() { const k = this.parentNode && this.parentNode.childNodes; return (k && k[k.indexOf(this) + 1]) || null; }
  get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
  get firstElementChild() { return this.children[0] || null; }
  get nextElementSibling() { let n = this.nextSibling; while (n && n.nodeType !== 1) n = n.nextSibling; return n; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return !!n.isDocument; }
  contains(x) { for (let n = x; n; n = n.parentNode) if (n === this) return true; return false; }
  get textContent() { return this.nodeType === 3 ? this.data : this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(s) {
    if (this.nodeType === 3) { this.data = s; return; }
    for (const n of [...this.childNodes]) this.removeChild(n);
    if (s !== '') this.appendChild(this.ownerDocument.createTextNode(String(s)));
  }
  removeChild(n) {
    const doc = this.ownerDocument;
    const act = doc.activeElement;
    if (act && act !== doc.body && n.contains(act)) act.blur(); // as Chrome does
    if (n.parentNode === this) { this.childNodes.splice(this.childNodes.indexOf(n), 1); n.parentNode = null; }
    return n;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  insertBefore(n, at) {
    if (n.parentNode) n.parentNode.removeChild(n);
    this.childNodes.splice(at ? this.childNodes.indexOf(at) : this.childNodes.length, 0, n);
    n.parentNode = this;
    return n;
  }
  appendChild(n) { return this.insertBefore(n, null); }
  isEqualNode(o) {
    if (!o || o.nodeType !== this.nodeType || o.nodeName !== this.nodeName) return false;
    if (this.nodeType === 3) return this.data === o.data;
    if (this.nodeType === 1) {
      const a = Object.entries(this.attrs);
      if (a.length !== Object.keys(o.attrs).length || a.some(([k, v]) => o.attrs[k] !== v)) return false;
    }
    return this.childNodes.length === o.childNodes.length && this.childNodes.every((n, i) => n.isEqualNode(o.childNodes[i]));
  }
  cloneNode(doc) {
    const n = this.nodeType === 3 ? doc.createTextNode(this.data) : doc.createElement(this.nodeName);
    if (this.nodeType === 1) Object.assign(n.attrs, this.attrs);
    for (const c of this.childNodes) n.appendChild(c.cloneNode(doc));
    return n;
  }
  walk(out = []) { for (const n of this.childNodes) if (n.nodeType === 1) { out.push(n); n.walk(out); } return out; }
  querySelectorAll(sel) { const list = compile(sel); return this.walk().filter((n) => list.some((f) => f(n))); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  set innerHTML(html) { this.textContent = ''; parse(this.ownerDocument, html, this); }
  get innerHTML() { return this.childNodes.map(serialize).join(''); }
}

function serialize(n) {
  if (n.nodeType === 3) return encode(n.data);
  const tag = n.nodeName.toLowerCase();
  const open = `<${tag}${Object.entries(n.attrs).map(([k, v]) => ` ${k}="${encode(v)}"`).join('')}>`;
  return VOID.has(n.nodeName) ? open : `${open}${tag === 'textarea' ? '\n' : ''}${n.innerHTML}</${tag}>`;
}

function parse(doc, html, into) {
  const re = /<(\/?)([a-zA-Z][\w-]*)((?:\s+[^\s=>/"']+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*\/?>/g;
  const stack = [into];
  const text = (s) => { if (s) stack[stack.length - 1].appendChild(doc.createTextNode(decode(s))); };
  let last = 0;
  for (let m = re.exec(html); m; m = re.exec(html)) {
    text(html.slice(last, m.index));
    last = re.lastIndex;
    const name = m[2].toUpperCase();
    if (m[1]) { const i = stack.map((n) => n.nodeName).lastIndexOf(name); if (i > 0) stack.length = i; continue; }
    const el = doc.createElement(name);
    for (const a of m[3].matchAll(/([^\s=>/"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) el.attrs[a[1].toLowerCase()] = decode(a[2] || a[3] || a[4] || '');
    stack[stack.length - 1].appendChild(el);
    if (name === 'TEXTAREA') {
      const end = html.indexOf('</textarea>', last);
      const raw = decode(html.slice(last, end).replace(/^\n/, ''));
      if (raw) el.appendChild(doc.createTextNode(raw));
      last = re.lastIndex = end + 11;
    } else if (!VOID.has(name)) stack.push(el);
  }
  text(html.slice(last));
}

const cache = new Map();
function compile(sel) {
  if (!cache.has(sel)) cache.set(sel, sel.split(/,(?![^[(]*[\])])/).map((s) => chain(s.trim())));
  return cache.get(sel);
}
function simple(s) {
  const tests = [];
  for (const [, not, attr, op, val, mark, name] of s.matchAll(/:not\(([^)]*)\)|\[([\w-]+)(?:([\^]?=)"([^"]*)")?\]|([.#]?)([\w-]+)/g)) {
    if (not !== undefined) { const f = simple(not); tests.push((n) => !f(n)); } else if (attr) {
      tests.push((n) => n.hasAttribute(attr) && (!op || (op === '=' ? n.attrs[attr] === val : n.attrs[attr].startsWith(val))));
    } else if (mark === '.') tests.push((n) => n.classList.contains(name));
    else if (mark === '#') tests.push((n) => n.id === name);
    else tests.push((n) => n.nodeName === name.toUpperCase());
  }
  return (n) => tests.every((f) => f(n));
}
function chain(s) {
  const bits = s.match(/(?:\[[^\]]*\]|\([^)]*\)|[^\s>])+|>/g);
  const step = (i) => {
    const f = simple(bits[i]);
    if (i === 0) return f;
    const direct = bits[i - 1] === '>';
    const up = step(direct ? i - 2 : i - 1);
    return (n) => {
      if (!f(n)) return false;
      for (let p = n.parentNode; p && p.nodeType === 1; p = p.parentNode) { if (up(p)) return true; if (direct) return false; }
      return false;
    };
  };
  return step(bits.length - 1);
}

class Element extends Node {
  constructor(doc, name) {
    super(doc, 1);
    this.nodeName = name.toUpperCase();
    this.attrs = {};
    this.style = {};
    this.live = {};
    this.scrollTop = 0;
    const list = () => (this.attrs.class || '').split(/\s+/).filter(Boolean);
    this.classList = {
      contains: (c) => list().includes(c),
      add: (c) => { if (!list().includes(c)) this.attrs.class = [...list(), c].join(' '); },
      remove: (c) => { this.attrs.class = list().filter((x) => x !== c).join(' '); },
      toggle: (c, on) => (on ? this.classList.add(c) : this.classList.remove(c)),
    };
    if (this.nodeName === 'TEMPLATE') this.content = new Node(doc, 11);
  }
  set innerHTML(html) { if (this.content) parse(this.ownerDocument, html, this.content); else super.innerHTML = html; }
  get innerHTML() { return this.content ? this.content.innerHTML : super.innerHTML; }
  get attributes() { return Object.entries(this.attrs).map(([name, value]) => ({ name, value })); }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  hasAttribute(n) { return n in this.attrs; }
  removeAttribute(n) { delete this.attrs[n]; }
  get id() { return this.attrs.id || ''; }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = v; }
  get type() { return this.attrs.type || (this.nodeName === 'INPUT' ? 'text' : ''); }
  get placeholder() { return this.attrs.placeholder || ''; }
  set placeholder(v) { this.attrs.placeholder = v; }
  get hidden() { return 'hidden' in this.attrs; }
  set hidden(v) { if (v) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  get disabled() { return 'disabled' in this.attrs; }
  set disabled(v) {
    const doc = this.ownerDocument;
    if (!v) delete this.attrs.disabled;
    else { this.attrs.disabled = ''; if (doc.activeElement === this) doc.activeElement = doc.body; }
  }
  get checked() { return this.live.checked === undefined ? 'checked' in this.attrs : this.live.checked; }
  set checked(v) {
    if (v && this.type === 'radio') {
      let r = this; while (r.parentNode) r = r.parentNode;
      for (const x of r.querySelectorAll('input[type="radio"]')) if (x.attrs.name === this.attrs.name) x.live.checked = false;
    }
    this.live.checked = v;
  }
  get options() { return this.querySelectorAll('option'); }
  get value() {
    if (this.nodeName === 'SELECT') {
      if (this.live.value !== undefined) return this.options.some((o) => o.value === this.live.value) ? this.live.value : '';
      const on = this.options.find((o) => o.hasAttribute('selected')) || this.options[0];
      return on ? on.value : '';
    }
    if (this.nodeName === 'OPTION') return 'value' in this.attrs ? this.attrs.value : this.textContent;
    if (this.live.value !== undefined) return this.live.value;
    return this.nodeName === 'TEXTAREA' ? this.textContent : this.attrs.value || '';
  }
  set value(v) {
    this.live.value = String(v);
    this.selectionStart = this.selectionEnd = this.live.value.length;
  }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  select() { this.setSelectionRange(0, this.value.length); }
  closest(sel) { const list = compile(sel); for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (list.some((f) => f(n))) return n; return null; }
  insertAdjacentHTML(where, html) {
    const t = new Node(this.ownerDocument, 11);
    parse(this.ownerDocument, html, t);
    const at = { beforebegin: [this.parentNode, this], afterbegin: [this, this.firstChild], beforeend: [this, null], afterend: [this.parentNode, this.nextSibling] }[where];
    for (const n of [...t.childNodes]) at[0].insertBefore(n, at[1]);
  }
  focus(o) {
    this.focusOptions = o || {};
    const doc = this.ownerDocument;
    if (doc.activeElement === this || this.disabled || !this.isConnected) return;
    if (doc.activeElement !== doc.body) doc.activeElement.blur();
    doc.activeElement = this;
    this.dispatchEvent(new MiniEvent('focusin'));
  }
  blur() {
    const doc = this.ownerDocument;
    if (doc.activeElement !== this) return;
    doc.activeElement = doc.body;
    this.dispatchEvent(new MiniEvent('focusout'));
  }
  click() { if (!this.disabled) this.dispatchEvent(new MiniEvent('click')); }
  scrollIntoView() { this.scrolledTo = true; }
}

function createDocument() {
  const doc = new Node(null, 9);
  doc.isDocument = true;
  doc.ownerDocument = doc;
  doc.createElement = (n) => new Element(doc, n);
  doc.createTextNode = (s) => { const n = new Node(doc, 3); n.nodeName = '#text'; n.data = s; return n; };
  doc.importNode = (n) => n.cloneNode(doc);
  doc.defaultView = new Target();
  doc.defaultView.CustomEvent = MiniEvent;
  doc.body = doc.createElement('body');
  doc.appendChild(doc.body);
  doc.activeElement = doc.body;
  return doc;
}

// ---- what a person does ----
const press = (el) => {
  if (!el) throw new Error('nothing to press');
  el.dispatchEvent(new MiniEvent('pointerdown'));
  const down = new MiniEvent('mousedown');
  el.dispatchEvent(down);
  const doc = el.ownerDocument;
  if (!down.defaultPrevented) {
    if (/^(BUTTON|INPUT|TEXTAREA|SELECT)$/.test(el.nodeName) && !el.disabled) el.focus();
    else if (doc.activeElement !== doc.body) doc.activeElement.blur();
  }
  el.click();
};
const type = (el, text) => { el.focus(); el.value = text; el.dispatchEvent(new MiniEvent('input')); };
const key = (el, name, o) => { const e = new MiniEvent('keydown', { key: name, ...o }); el.dispatchEvent(e); return e; };
const pick = (el, v) => {
  if (el.type === 'checkbox' || el.type === 'radio') el.checked = v !== false; else el.value = v;
  el.dispatchEvent(new MiniEvent('change'));
};
const settle = async (n = 40) => { for (let i = 0; i < n; i++) await Promise.resolve(); };

// ---- named cases, one after the other ----
const cases = [];
const test = (name, fn) => cases.push([name, fn]);
async function run() {
  let bad = 0;
  for (const [name, fn] of cases) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { bad++; console.log('FAIL ' + name + '\n' + (e.stack || e)); }
  }
  console.log(`${cases.length - bad}/${cases.length} passed`);
  process.exit(bad ? 1 : 0);
}

// ---- ports every unit is given ----
function basePorts(extra) {
  const log = { toasts: [], calls: [], asks: [], alerts: [] };
  const replies = {}; // 'METHOD path' or path -> value, Error, or function(call)
  let n = 0;
  const ports = {
    t: (k, p) => k + (p && Object.keys(p).length ? '{' + Object.entries(p).map(([a, b]) => `${a}=${b}`).join(',') + '}' : ''),
    icon: (name, cls) => `<svg class="ic ${name}${cls ? ' ' + cls : ''}"></svg>`,
    toast: (text, o) => log.toasts.push({ text, ...o }),
    copy: async (s) => { log.copied = s; return log.copyFails !== true; },
    info: (text) => { n++; return { button: `<button type="button" class="info-b" id="ib${n}">i</button>`, panel: `<div class="info-p" id="ip${n}" hidden>${encode(text)}</div>` }; },
    timeShort: (s) => `T${s}`,
    confirm: (s) => { log.asks.push(s); return log.answer !== false; },
    alert: (s) => { log.alerts.push(s); },
    api: (path, o = {}) => {
      const call = { ...o, path, method: o.method || 'GET' };
      log.calls.push(call);
      const exact = replies[`${call.method} ${path}`];
      const r = exact !== undefined ? exact : replies[path.split('?')[0]];
      return Promise.resolve(typeof r === 'function' ? r(call) : r).then((x) => { if (x instanceof Error) throw x; return x === undefined ? {} : x; });
    },
    ...extra,
  };
  return { ports, log, replies, sent: (path) => log.calls.filter((c) => c.path === path && c.method !== 'GET') };
}

// Time that moves only when told to.
function fakeClock() {
  let now = 1e12;
  let serial = 0;
  let jobs = [];
  const plan = (fn, ms, every) => { jobs.push({ id: ++serial, at: now + (ms || 0), fn, every }); return serial; };
  const cancel = (id) => { jobs = jobs.filter((j) => j.id !== id); };
  Date.now = () => now;
  Object.assign(globalThis, { setTimeout: (fn, ms) => plan(fn, ms), setInterval: (fn, ms) => plan(fn, ms, ms), clearTimeout: cancel, clearInterval: cancel });
  return {
    count: () => jobs.length,
    async go(ms) {
      const end = now + ms;
      for (;;) {
        const [j] = jobs.filter((x) => x.at <= end).sort((a, b) => a.at - b.at || a.id - b.id);
        if (!j) break;
        now = j.at;
        if (j.every) j.at += j.every; else cancel(j.id);
        j.fn();
        await settle();
      }
      now = end;
    },
  };
}

function defer() { let ok; const p = new Promise((r) => { ok = r; }); p.done = (v) => { ok(v); return settle(); }; return p; }
const failure = (message, more) => Object.assign(new Error(message), more);

module.exports = { createDocument, MiniEvent, press, type, key, pick, settle, test, run, basePorts, defer, failure, fakeClock };
