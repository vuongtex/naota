// A very small page: enough of the DOM to run the dashboard's plain scripts in Node.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const words = (lang) => Object.fromEntries(Object.entries(JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'i18n', `${lang}.json`), 'utf8')))
  .filter(([key]) => /^(brw|nb|common|lv|info)\./.test(key)));
const WORDS = { vi: words('vi'), en: words('en') };

class Style {
  setProperty(k, v) { this[k] = v; }
  getPropertyValue(k) { return this[k] || ''; }
}

class Emitter {
  constructor() { this.handlers = {}; }
  addEventListener(type, run, options) {
    (this.handlers[type] = this.handlers[type] || []).push({ run, capture: options === true || !!(options && options.capture) });
  }
  removeEventListener(type, run) { this.handlers[type] = (this.handlers[type] || []).filter((h) => h.run !== run); }
  fire(type, more) { const event = { type, ...more }; this.dispatchEvent(event); return event; }
  count() { return Object.values(this.handlers).reduce((sum, list) => sum + list.length, 0); }
  dispatchEvent(event) {
    const line = [];
    for (let node = this; node; node = node.parentNode || (node.isRoot ? node.view : null)) line.push(node);
    event.target = event.target || this;
    event.preventDefault = () => { event.defaultPrevented = true; };
    event.stopPropagation = () => { event.stopped = true; };
    const call = (node, capture) => {
      event.currentTarget = node;
      for (const h of [...(node.handlers[event.type] || [])]) if (h.capture === capture) h.run.call(node, event);
    };
    for (const node of [...line].reverse()) { if (event.stopped) return !event.defaultPrevented; call(node, true); }
    for (const node of line) { if (event.stopped) break; call(node, false); if (event.bubbles === false) break; }
    return !event.defaultPrevented;
  }
}

class Node extends Emitter {
  constructor(document, tag) {
    super();
    Object.assign(this, { document, tagName: tag.toUpperCase(), childNodes: [], parentNode: null, attributes: {}, dataset: {}, style: new Style(),
      className: '', hidden: false, disabled: false, tabIndex: 0, title: '', name: '', type: '', checked: false, maxLength: -1, scrollTop: 0, box: { left: 0, top: 0, width: 0, height: 0 }, own: '', innerHTML: '' });
    this.text = '';
    this.selectionStart = this.selectionEnd = 0;
    if (tag === 'canvas') this.getContext = () => ({ drawImage: (image) => { this.drawn = image; }, clearRect() { } });
  }
  get value() { return this.own; }
  set value(v) { this.own = String(v); this.selectionStart = this.selectionEnd = this.own.length; }
  get classList() {
    const list = () => this.className.split(' ').filter(Boolean);
    return {
      contains: (c) => list().includes(c), add: (c) => { if (!list().includes(c)) this.className = [...list(), c].join(' '); },
      remove: (c) => { this.className = list().filter((x) => x !== c).join(' '); },
      toggle: (c, on) => { const want = on === undefined ? !list().includes(c) : on; this.classList[want ? 'add' : 'remove'](c); },
    };
  }
  get children() { return this.childNodes.filter((n) => n.tagName !== '#TEXT'); }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get firstChild() { return this.childNodes[0] || null; }
  get nextSibling() { const all = this.parentNode ? this.parentNode.childNodes : []; return all[all.indexOf(this) + 1] || null; }
  get textContent() { return this.tagName === '#TEXT' ? this.text : this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(v) { if (this.tagName === '#TEXT') this.text = String(v); else this.replaceChildren(...(v === '' ? [] : [String(v)])); }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return !!n.isRoot; }
  make(x) { if (typeof x === 'object') return x; const n = new Node(this.document, '#text'); n.text = String(x); return n; }
  insertBefore(child, before) {
    if (child.parentNode) child.parentNode.childNodes = child.parentNode.childNodes.filter((n) => n !== child);
    const at = before ? this.childNodes.indexOf(before) : this.childNodes.length;
    this.childNodes.splice(at, 0, child);
    child.parentNode = this;
    return child;
  }
  append(...all) { for (const x of all) this.insertBefore(this.make(x), null); }
  replaceChildren(...all) { for (const n of [...this.childNodes]) n.remove(); this.append(...all); }
  remove() {
    if (this.contains(this.document.activeElement)) this.document.activeElement = this.document.body;
    if (this.parentNode) this.parentNode.childNodes = this.parentNode.childNodes.filter((n) => n !== this);
    this.parentNode = null;
  }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  removeAttribute(k) { delete this.attributes[k]; }
  hasAttribute(k) { return k in this.attributes; }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  matches(selector) {
    return selector.split(',').some((part) => {
      const m = /^([a-z]+)?((?:\.[\w-]+)*)(?:\[([\w-]+)(?:="([^"]*)")?\])?$/i.exec(part.trim());
      if (!m) throw new Error(`selector ${part}`);
      const at = m[3] === 'hidden' ? (this.hidden ? '' : null) : m[3] ? this.getAttribute(m[3]) : null;
      return (!m[1] || this.tagName === m[1].toUpperCase()) && m[2].split('.').filter(Boolean).every((c) => this.classList.contains(c))
        && (!m[3] || (at !== null && (m[4] === undefined || at === m[4])));
    });
  }
  closest(selector) { for (let n = this; n && n.matches; n = n.parentNode) if (n.matches(selector)) return n; return null; }
  querySelectorAll(selector) { const out = []; for (const n of this.children) { if (n.matches(selector)) out.push(n); out.push(...n.querySelectorAll(selector)); } return out; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  focus() {
    const old = this.document.activeElement;
    if (old === this || this.disabled) return;
    this.document.activeElement = this.document.body;
    if (old) old.dispatchEvent({ type: 'blur', bubbles: false });
    this.document.activeElement = this;
    this.dispatchEvent({ type: 'focus', bubbles: false });
  }
  blur() { if (this.document.activeElement === this) { this.document.activeElement = this.document.body; this.dispatchEvent({ type: 'blur', bubbles: false }); } }
  select() { this.selectionStart = 0; this.selectionEnd = this.own.length; }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  getBoundingClientRect() { const b = this.box; return { ...b, right: b.left + b.width, bottom: b.top + b.height }; }
  get clientWidth() { return this.box.width; }
  get clientHeight() { return this.box.height; }
  click() { if (!this.disabled) this.dispatchEvent({ type: 'click' }); }
  /** What a person can read: hidden parts left out. */
  get seen() { return this.hidden ? '' : this.tagName === '#TEXT' ? this.text : this.childNodes.map((n) => n.seen).join(' ').replace(/\s+/g, ' ').trim(); }
  get(selector) { const found = this.querySelector(selector); if (!found) throw new Error(`nothing matches ${selector}`); return found; }
  buttons(words) { return this.querySelectorAll('button').filter((b) => !b.hidden && !b.closest('[hidden]') && `${b.textContent} ${b.getAttribute('aria-label') || ''}`.includes(words)); }
  press(words) { const [found] = this.buttons(words); if (!found) throw new Error(`no button "${words}" in: ${this.seen}`); found.click(); return found; }
}

/** A window with a clock moved by hand. */
function makeWindow(files, more) {
  const window = new Emitter();
  const document = new Node(null, 'document');
  document.document = document;
  Object.assign(document, { isRoot: true, view: window, visibilityState: 'visible', createElement: (tag) => new Node(document, tag) });
  document.body = document.createElement('body');
  document.documentElement = document.createElement('html');
  document.append(document.body);
  document.activeElement = document.body;
  let now = 0, last = 0;
  const jobs = new Map();
  const later = (run, ms, every) => { jobs.set(++last, { run, at: now + Math.max(0, ms || 0), every }); return last; };
  const language = { now: 'vi' };
  Object.assign(window, {
    window, document, console, innerWidth: 1200, innerHeight: 800, devicePixelRatio: 1, Intl, URL, Blob: class { constructor(parts) { this.parts = parts; } },
    setTimeout: (run, ms) => later(run, ms), clearTimeout: (id) => jobs.delete(id), setInterval: (run, ms) => later(run, ms, ms), clearInterval: (id) => jobs.delete(id),
    requestAnimationFrame: (run) => later(run, 16), cancelAnimationFrame: (id) => jobs.delete(id),
    getComputedStyle: () => ({ backgroundColor: window.background || 'rgb(255, 255, 255)' }), location: { protocol: 'https:', host: 'naota.test' }, navigator: {}, jobs,
    t: (key, vars) => { const text = WORDS[language.now][key]; if (text === undefined) throw new Error(`no words for ${key}`); return text.replace(/\{(\w+)\}/g, (_, k) => (vars || {})[k]); },
    ic: (name) => `<svg data-i="${name}"></svg>`, NaotaI18n: { locale: () => (language.now === 'vi' ? 'vi-VN' : 'en-GB') }, language, Date, encodeURIComponent,
    performance: { now: () => now },
  }, more);
  window.advance = async (ms) => {
    const end = now + ms;
    for (;;) {
      await settle();
      const next = [...jobs].filter(([, j]) => j.at <= end).sort((a, b) => a[1].at - b[1].at || a[0] - b[0])[0];
      if (!next) break;
      now = Math.max(now, next[1].at);
      if (next[1].every) next[1].at = now + next[1].every; else jobs.delete(next[0]);
      next[1].run(now);
    }
    now = end;
    await settle();
  };
  const context = vm.createContext(window);
  for (const file of files) vm.runInContext(fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', file), 'utf8'), context, { filename: file });
  return window;
}

const settle = async () => { for (let i = 0; i < 12; i += 1) await new Promise((done) => setImmediate(done)); };

const cases = [];
const test = (name, run) => cases.push([name, run]);
async function runAll() {
  let red = 0;
  for (const [name, run] of cases) {
    if (process.argv[2] && !name.includes(process.argv[2])) continue;
    try { await run(); console.log(`ok    ${name}`); } catch (error) { red += 1; console.log(`RED   ${name}\n${error.stack}`); }
  }
  console.log(`${red} red`);
  process.exit(red ? 1 : 0);
}

module.exports = { WORDS, makeWindow, settle, test, runAll };
