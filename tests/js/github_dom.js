/* A tiny page for the tests: enough HTML, selectors and events for the GitHub scripts. */
'use strict';
const fs = require('fs');
const path = require('path');

const VOID = new Set(['input', 'br', 'path']);
const plain = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');

class Node {
  constructor(tag, doc) {
    Object.assign(this, { tagName: tag.toUpperCase(), attrs: {}, childNodes: [], parent: null, text: '', on: {}, doc, scrollTop: 0, typed: null });
    this.dataset = new Proxy({}, {
      get: (_t, k) => (typeof k === 'string' ? this.attrs[`data-${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`] : undefined),
      set: (_t, k, v) => { this.attrs[`data-${k}`] = String(v); return true; },
      ownKeys: () => Object.keys(this.attrs).filter((k) => k.startsWith('data-')).map((k) => k.slice(5)),
      getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) });
    const names = () => (this.attrs.class || '').split(/\s+/).filter(Boolean);
    this.classList = { contains: (c) => names().includes(c), toggle: (c, on) => {
      const rest = names().filter((n) => n !== c);
      this.attrs.class = (on ? [...rest, c] : rest).join(' '); } };
  }
  get children() { return this.childNodes.filter((n) => n.tagName !== '#TEXT'); }
  get childElementCount() { return this.children.length; }
  get parentElement() { return this.parent; }
  get nextElementSibling() { const all = this.parent ? this.parent.children : []; return all[all.indexOf(this) + 1] || null; }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.attrs.id = v; }
  get isConnected() { return this === this.doc.body || !!(this.parent && this.parent.isConnected); }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = v; }
  get disabled() { return 'disabled' in this.attrs; }
  get hidden() { return 'hidden' in this.attrs; }
  set hidden(v) { if (v) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  get href() { return this.attrs.href; }
  get value() {
    if (this.typed !== null) return this.typed;
    if (this.tagName === 'TEXTAREA') return this.textContent;
    if (this.tagName === 'SELECT') return (this.querySelectorAll('option').find((o) => 'selected' in o.attrs) || { attrs: {} }).attrs.value || '';
    return this.attrs.value || '';
  }
  set value(v) { this.typed = v; }
  get textContent() { return this.text + this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(v) { this.childNodes = []; this.text = v; }
  setAttribute(k, v) { this.attrs[k] = v; }
  get innerHTML() { return this.html || ''; }
  set innerHTML(html) {
    this.html = html;
    this.childNodes.forEach((n) => { n.parent = null; });
    this.childNodes = [];
    let at = this;
    const re = /<\/([\w-]+)>|<([\w-]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*(\/?)>|([^<]+)/g;
    for (let m = re.exec(html); m; m = re.exec(html)) {
      if (m[1]) {
        if (at.tagName !== m[1].toUpperCase()) throw new Error(`</${m[1]}> closes <${at.tagName}> in ${html.slice(0, 300)}`);
        at = at.parent;
      } else if (m[5]) {
        const n = new Node('#text', this.doc);
        n.text = plain(m[5]);
        at.put(n);
      } else {
        const n = new Node(m[2], this.doc);
        for (const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)) n.attrs[a[1]] = plain(a[2] || '');
        at.put(n);
        if (!m[4] && !VOID.has(m[2])) at = n;
      }
    }
    if (at !== this) throw new Error(`<${at.tagName}> is not closed`);
  }
  put(n) { n.parent = this; this.childNodes.push(n); }
  append(n) { this.put(n); }
  remove() { if (this.parent) this.parent.childNodes = this.parent.childNodes.filter((n) => n !== this); this.parent = null; }
  contains(n) { for (let x = n; x; x = x.parent) if (x === this) return true; return false; }
  fits(sel) {
    const m = /^([a-z]*)((?:[.#][\w-]+)*)((?:\[[\w-]+(?:="[^"]*")?\])*)$/.exec(sel);
    if (!m) throw new Error(`selector ${sel}`);
    if (m[1] && this.tagName !== m[1].toUpperCase()) return false;
    if (![...m[2].matchAll(/([.#])([\w-]+)/g)].every(([, k, v]) => (k === '.' ? this.classList.contains(v) : this.attrs.id === v))) return false;
    return [...m[3].matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)].every(([, k, v]) => k in this.attrs && (v === undefined || this.attrs[k] === v));
  }
  closest(sel) { for (let x = this; x; x = x.parent) if (x.tagName !== '#TEXT' && x.fits(sel)) return x; return null; }
  querySelectorAll(sel) {
    const steps = sel.split(' '), last = steps.pop(), out = [];
    const walk = (n) => n.children.forEach((c) => {
      if (c.fits(last)) {
        let up = c.parent, need = [...steps];
        while (need.length && up) { if (up.fits(need[need.length - 1])) need.pop(); up = up.parent; }
        if (!need.length) out.push(c);
      }
      walk(c);
    });
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  addEventListener(name, f) { (this.on[name] = this.on[name] || []).push(f); }
  fire(name, more = {}) {
    const e = { type: name, target: this, stopPropagation() { e.stopped = true; }, preventDefault() { e.prevented = true; }, ...more };
    for (let x = this; x && !e.stopped; x = x.parent) (x.on[name] || []).forEach((f) => f(e));
    return e;
  }
  focus() { this.doc.activeElement = this; }
}

/* page(replies): replies["GET /path"] is an answer, a list of answers, or a function (params) => answer. */
function page(replies = {}) {
  const words = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'i18n', 'vi.json'), 'utf8'));
  const win = { innerWidth: 400, listeners: {}, navigator: { clipboard: { writeText: async (x) => { win.copied = x; } } }, URLSearchParams };
  const doc = { activeElement: null, hidden: false, on: {}, createElement: (tag) => new Node(tag, doc),
    addEventListener: (n, f) => { (doc.on[n] = doc.on[n] || []).push(f); },
    removeEventListener: (n, f) => { doc.on[n] = (doc.on[n] || []).filter((x) => x !== f); },
  };
  doc.body = new Node('body', doc);
  doc.querySelector = (s) => doc.body.querySelector(s);
  Object.assign(win, { document: doc, events: [], asked: [], asks: [], said: [], yes: true, timers: [], addEventListener: (n, f) => { (win.listeners[n] = win.listeners[n] || []).push(f); },
    removeEventListener: (n, f) => { win.listeners[n] = (win.listeners[n] || []).filter((x) => x !== f); },
    dispatchEvent: (e) => { win.events.push(e); (win.listeners[e.type] || []).forEach((f) => f(e)); },
    CustomEvent: class { constructor(type, o) { this.type = type; this.detail = o.detail; } },
    t: (key, vars) => {
      if (!(key in words)) throw new Error(`no word ${key}`);
      return words[key].replace(/\{(\w+)\}/g, (_m, k) => { if (!(k in (vars || {}))) throw new Error(`${key} lacks ${k}`); return vars[k]; });
    } });
  win.fetch = async (url, o = {}) => {
    const [where, query] = url.split('?');
    const params = Object.fromEntries(new URLSearchParams(o.body ?? query ?? ''));
    const key = `${o.method || 'GET'} ${where}`;
    win.asked.push({ key, params });
    let answer = replies[key];
    if (Array.isArray(answer)) answer = answer.length > 1 ? answer.shift() : answer[0];
    if (typeof answer === 'function') answer = await answer(params);
    if (answer === undefined) throw new TypeError('Failed to fetch');
    if (answer instanceof Error) throw answer;
    const status = answer.status_code || (answer.ok === false ? 400 : 200);
    return { status, ok: status < 400, json: async () => { if (answer.html) throw new SyntaxError('<'); return JSON.parse(JSON.stringify(answer)); } };
  };
  const code = (name) => fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', name), 'utf8');
  for (const name of ['github-kit.js', 'github-account.js', 'github-repos.js', 'github-work.js']) {
    new Function('window', 'module', 'URLSearchParams', 'Promise', code(name))(win, undefined, URLSearchParams, Promise);
  }
  const modals = [];
  win.modals = modals;
  win.closeModal = () => { const m = modals.pop(); if (m) { m.el.remove(); m.onClose(); } };
  win.state = { sid: 's1', brain: 'brain' };
  win.NaotaGH.setup({ fetch: win.fetch, icon: (n) => `<svg data-i="${n}"></svg>`, info: (text) => `<button type="button" class="info" title="${text.replace(/"/g, '&quot;')}">i</button>`,
    openModal: ({ title, info, body, width, onClose }) => { const el = doc.createElement('div'); el.innerHTML = body; doc.body.append(el); modals.push({ el, title, info, width, onClose }); return el; },
    openMenu: () => { win.menus = (win.menus || 0) + 1; if (win.onMenu) win.onMenu(); }, confirm: async (text) => { win.asks.push(text); return win.yes; }, say: (text) => { win.said.push(text); }, phone: () => !!win.small,
    closeModal: win.closeModal, chat: () => win.state, pageBrain: () => 'brain', goConnect: () => { win.went = true; },
    setTimeout: (f, ms) => { if (ms === 0) { setImmediate(f); return 0; } win.timers.push({ f, ms }); return f; }, clearTimeout: (f) => { win.timers = win.timers.filter((x) => x.f !== f); } });
  win.box = () => modals[modals.length - 1] && modals[modals.length - 1].el;
  win.top = () => modals[modals.length - 1];
  win.spot = () => { const el = doc.createElement('div'); doc.body.append(el); return el; };
  win.press = async (el, act, arg) => {
    const node = el.querySelectorAll(`[data-act="${act}"]`).find((n) => arg === undefined || n.attrs['data-arg'] === String(arg));
    if (!node) throw new Error(`no button ${act} ${arg ?? ''} in ${el.textContent}`);
    const event = node.fire('click');
    await rest();
    return event;
  };
  win.tick = async (ms) => { const due = win.timers.filter((x) => ms === undefined || x.ms === ms); win.timers = win.timers.filter((x) => !due.includes(x)); due.forEach((x) => x.f()); await rest(); };
  return win;
}
const rest = async () => { for (let i = 0; i < 12; i += 1) await new Promise((r) => { setImmediate(r); }); };

const cases = [];
const test = (name, job) => cases.push([name, job]);
async function run() {
  let bad = 0;
  process.exitCode = 1;                      // stays when a case waits for ever
  for (const [name, job] of cases) {
    try { await job(); console.log('ok  ', name); } catch (e) { bad += 1; console.log('FAIL', name, '\n', e.stack.split('\n').slice(0, 6).join('\n')); }
  }
  console.log(`${cases.length - bad} ok, ${bad} failed`);
  process.exit(bad ? 1 : 0);
}
module.exports = { page, rest, test, run };
