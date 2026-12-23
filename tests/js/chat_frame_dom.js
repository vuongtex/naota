/* A small page for Node: enough DOM for the chat frame, plus a clock we turn. */
'use strict';

const VOID = new Set(['br', 'img', 'input', 'hr', 'path', 'circle', 'rect']);
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const unesc = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');

class Target {
  constructor() { this._on = []; }
  addEventListener(type, fn, opts) { this._on.push({ type, fn, capture: opts === true || Boolean(opts && opts.capture) }); }
  _fire(e, capture) {
    e.currentTarget = this;
    this._on.filter((x) => x.type === e.type && x.capture === capture).forEach((x) => x.fn.call(this, e));
  }
  dispatchEvent(e) {
    e.target = e.target || this;
    const path = [];
    for (let n = this; n; n = n.parentNode || n._up) path.push(n);
    for (let i = path.length - 1; i >= 0 && !e._stop; i -= 1) path[i]._fire(e, true);
    for (let i = 0; i < path.length && !e._stop && (i === 0 || e.bubbles); i += 1) path[i]._fire(e, false);
    return !e.defaultPrevented;
  }
}
class Event {
  constructor(type, o) { Object.assign(this, { type, bubbles: false, defaultPrevented: false }, o); }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this._stop = true; }
}
class CustomEvent extends Event {}

class Node extends Target {
  constructor(doc) { super(); this.ownerDocument = doc; this.parentNode = null; this.childNodes = []; }
  get parentElement() { return this.parentNode instanceof Element ? this.parentNode : null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === this.ownerDocument; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get children() { return this.childNodes.filter((n) => n instanceof Element); }
  get lastElementChild() { return this.children[this.children.length - 1] || null; }
  _sib(step) {
    if (!this.parentNode) return null;
    const list = this.parentNode.childNodes;
    let i = list.indexOf(this) + step;
    while (list[i] && !(list[i] instanceof Element)) i += step;
    return list[i] || null;
  }
  get nextElementSibling() { return this._sib(1); }
  get previousElementSibling() { return this._sib(-1); }
  remove() {
    if (!this.parentNode) return;
    this.ownerDocument.moves += 1;
    const list = this.parentNode.childNodes;
    list.splice(list.indexOf(this), 1);
    this.parentNode = null;
  }
  insertBefore(node, ref) {
    if (ref && ref.parentNode !== this) throw new Error('insertBefore: not a child');
    node.remove();
    this.ownerDocument.moves += 1;
    this.childNodes.splice(ref ? this.childNodes.indexOf(ref) : this.childNodes.length, 0, node);
    node.parentNode = this;
    return node;
  }
  appendChild(node) { return this.insertBefore(node, null); }
  append(...nodes) { nodes.forEach((n) => this.appendChild(typeof n === 'string' ? this.ownerDocument.createTextNode(n) : n)); }
  replaceChildren(...nodes) { this.childNodes.slice().forEach((n) => n.remove()); this.append(...nodes); }
  replaceWith(node) { this.parentNode.insertBefore(node, this); this.remove(); }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  get textContent() { return this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(v) { this.replaceChildren(...(v === '' || v == null ? [] : [this.ownerDocument.createTextNode(v)])); }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => n.children.forEach((c) => { if (c.matches(sel)) out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}
class Text extends Node {
  constructor(doc, data) { super(doc); this.data = String(data); }
  get textContent() { return this.data; }
  isEqualNode(o) { return o instanceof Text && o.data === this.data; }
  get outer() { return esc(this.data); }
}

// Tag, #id, .class, [attr], [attr="v"], :not(...), commas and descendants.
function simple(el, sel) {
  const re = /^([a-z][\w-]*|\*)|#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:="([^"]*)")?\]|:not\(([^)]*)\)/iy;
  let at = 0;
  while (at < sel.length) {
    re.lastIndex = at;
    const m = re.exec(sel);
    if (!m) throw new Error(`selector ${sel}`);
    at = re.lastIndex;
    if (m[1] && m[1] !== '*' && el.tagName.toLowerCase() !== m[1].toLowerCase()) return false;
    if (m[2] && el.id !== m[2]) return false;
    if (m[3] && !el.classList.contains(m[3])) return false;
    if (m[4] && (m[5] === undefined ? !el.hasAttribute(m[4]) : el.getAttribute(m[4]) !== m[5])) return false;
    if (m[6] && el.matches(m[6])) return false;
  }
  return true;
}
function chain(el, steps) {
  if (!simple(el, steps[steps.length - 1])) return false;
  if (steps.length === 1) return true;
  for (let p = el.parentElement; p; p = p.parentElement) if (chain(p, steps.slice(0, -1))) return true;
  return false;
}

class Element extends Node {
  constructor(doc, tag) {
    super(doc);
    this.tagName = tag.toUpperCase();
    this.attrs = new Map();
    this.style = {};
    Object.assign(this, { scrollTop: 0, scrollHeight: 0, clientHeight: 0 });
    const el = this;
    this.classList = {
      list: () => (el.getAttribute('class') || '').split(/\s+/).filter(Boolean),
      contains(c) { return this.list().includes(c); },
      add(...cs) { const l = this.list(); cs.forEach((c) => { if (c && !l.includes(c)) l.push(c); }); el.setAttribute('class', l.join(' ')); },
      remove(...cs) { const l = this.list().filter((c) => !cs.includes(c)); if (l.length) el.setAttribute('class', l.join(' ')); else el.attrs.delete('class'); },
      toggle(c, on) { const want = on === undefined ? !this.contains(c) : on; if (want) this.add(c); else this.remove(c); return want; },
    };
  }
  getAttribute(k) { return this.attrs.has(k) ? this.attrs.get(k) : null; }
  hasAttribute(k) { return this.attrs.has(k); }
  setAttribute(k, v) { this.attrs.set(k, String(v)); }
  removeAttribute(k) { this.attrs.delete(k); }
  get id() { return this.getAttribute('id') || ''; }
  get className() { return this.getAttribute('class') || ''; }
  set className(v) { this.setAttribute('class', v); }
  matches(sel) { return sel.split(',').some((s) => chain(this, s.trim().split(/\s+/))); }
  closest(sel) { for (let e = this; e; e = e.parentElement) if (e.matches(sel)) return e; return null; }
  focus() { this.ownerDocument.activeElement = this; }
  click() { if (!this.disabled) this.dispatchEvent(new Event('click', { bubbles: true })); }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  face() { return JSON.stringify([this.tagName, Array.from(this.attrs).sort()]); }
  isEqualNode(o) {
    return o instanceof Element && o.face() === this.face() && o.childNodes.length === this.childNodes.length
      && this.childNodes.every((n, i) => n.isEqualNode(o.childNodes[i]));
  }
  get innerHTML() { return this.childNodes.map((n) => n.outer).join(''); }
  set innerHTML(html) { this.replaceChildren(...parse(this.ownerDocument, String(html))); }
  insertAdjacentHTML(where, html) { parse(this.ownerDocument, html).forEach((n) => this.appendChild(n)); }
  get outer() {
    const t = this.tagName.toLowerCase();
    const a = Array.from(this.attrs).map(([k, v]) => ` ${k}="${esc(v).replace(/"/g, '&quot;')}"`).join('');
    return `<${t}${a}>${VOID.has(t) ? '' : `${this.innerHTML}</${t}>`}`;
  }
}
['hidden', 'disabled'].forEach((k) => Object.defineProperty(Element.prototype, k, {
  get() { return this.attrs.has(k); }, set(v) { if (v) this.attrs.set(k, ''); else this.attrs.delete(k); },
}));
Object.defineProperty(Element.prototype, 'value', {
  configurable: true,
  get() { return this._value === undefined ? '' : this._value; },
  set(v) { this._value = String(v); this.setSelectionRange(this._value.length, this._value.length); },
});

function parse(doc, html) {
  const top = { kids: [] };
  const stack = [top];
  const re = /<!--[\s\S]*?-->|<\/([\w-]+)>|<([\w-]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|[^<]+|</g;
  let m;
  while ((m = re.exec(html))) {
    const cur = stack[stack.length - 1];
    const put = (n) => { if (cur === top) top.kids.push(n); else cur.appendChild(n); };
    if (m[1]) { if (stack.length > 1) stack.pop(); } else if (m[2]) {
      const el = new Element(doc, m[2]);
      for (const a of (m[3] || '').matchAll(/([\w-]+)(?:="([^"]*)")?/g)) el.setAttribute(a[1], unesc(a[2] || ''));
      put(el);
      if (!VOID.has(m[2].toLowerCase()) && !m[0].endsWith('/>')) stack.push(el);
    } else if (!m[0].startsWith('<!--')) put(new Text(doc, unesc(m[0])));
  }
  return top.kids;
}

function createClock(start) {
  let now = start;
  let n = 0;
  let list = [];
  const flush = async () => { for (let i = 0; i < 60; i += 1) await Promise.resolve(); };
  return {
    now: () => now,
    set: (fn, ms) => { n += 1; list.push({ id: n, at: now + Math.max(0, Number(ms) || 0), fn }); return n; },
    clear: (id) => { list = list.filter((t) => t.id !== id); },
    jump: (ms) => { now += ms; }, // a frozen page: time passes, nothing runs
    async tick(ms) {
      const end = now + ms;
      await flush();
      for (;;) {
        const next = list.filter((t) => t.at <= end).sort((a, b) => a.at - b.at || a.id - b.id)[0];
        if (!next) break;
        list = list.filter((t) => t !== next);
        now = Math.max(now, next.at);
        next.fn();
        await flush();
      }
      now = end;
      await flush();
    },
  };
}

function createStore(limit) {
  const map = new Map();
  return {
    map, limit: limit || Infinity, broken: false,
    getItem(k) { if (this.broken) throw new Error('storage refused'); return map.has(k) ? map.get(k) : null; },
    setItem(k, v) {
      const rest = Array.from(map).reduce((s, [kk, x]) => s + (kk === k ? 0 : x.length), 0);
      if (this.broken || rest + v.length > this.limit) throw new Error('quota');
      map.set(k, String(v));
    },
    removeItem(k) { map.delete(k); },
  };
}

const PAGE = `<div id="chatPage"></div><div id="chatArea"></div><div id="hopcCanh2"></div><div id="attachBar"></div>
<textarea id="chatInput"></textarea><input id="fileInput"><button id="plusBtn"></button><div id="plusMenu"></div>
<button id="sendBtn"></button><button id="stopBtn"></button><button id="voiceBtn"></button><button id="dictBtn"></button>
<button id="resetBtn"></button><button id="troPhongNut"></button><button id="brainMaxBtn"></button><div id="dropOverlay"></div>`;

/* A window. o: {clock, storage, session, media(query)} */
function createWindow({ clock, storage, session, media }) {
  const doc = new Node(null);
  Object.assign(doc, {
    ownerDocument: doc, moves: 0, visibilityState: 'visible',
    createElement: (t) => new Element(doc, t), createTextNode: (s) => new Text(doc, s),
    getElementById: (id) => doc.querySelector(`#${id}`),
  });
  doc.body = new Element(doc, 'body');
  doc.appendChild(doc.body);
  doc.body.innerHTML = PAGE;
  doc.activeElement = doc.body;
  const URL = { made: 0, live: new Set() };
  URL.createObjectURL = () => { URL.made += 1; URL.live.add(`blob:${URL.made}`); return `blob:${URL.made}`; };
  URL.revokeObjectURL = (u) => URL.live.delete(u);
  const win = Object.assign(new Target(), {
    document: doc, Event, CustomEvent, URL, errors: [],
    localStorage: storage, sessionStorage: session, location: { protocol: 'http:', host: 'may:7790' },
    setTimeout: clock.set, clearTimeout: clock.clear, Date: { now: clock.now }, innerHeight: 800,
    navigator: { userAgent: 'test', platform: 'Win32' }, matchMedia: (q) => ({ matches: Boolean(media && media(q)) }),
    getSelection: () => ({ isCollapsed: true, toString: () => '' }),
    FormData: class { constructor() { this.fields = {}; } append(k, v) { this.fields[k] = v; } },
    File: class { constructor(bits, name, opts) { Object.assign(this, { name, size: bits[0].byteLength, type: '' }, opts); } },
    // The key and its values, so a test sees which sentence was used.
    t: (key, vars) => (vars ? `${key} ${Object.values(vars).join(' ')}` : key),
    ic: (name, p) => `<svg data-ic="${name}" class="${(p && p.cls) || ''}"></svg>`,
  });
  win.alerts = [];
  win.alert = (s) => win.alerts.push(s);
  win.console = { error: (...a) => win.errors.push(a) };
  doc._up = win;
  return win;
}

module.exports = { createWindow, createClock, createStore, Event, CustomEvent };
