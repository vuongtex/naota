// A small DOM, server, clock and owner for the webhook page tests. No packages, no network.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

class Node {
  constructor() { this.childNodes = []; this.parentNode = null; }
  appendChild(kid) { return this.insertBefore(kid, null); }
  insertBefore(kid, ref) {
    if (kid.parentNode) kid.remove();
    const at = ref ? this.childNodes.indexOf(ref) : this.childNodes.length;
    if (at < 0) throw new Error('insertBefore: not a child');
    this.childNodes.splice(at, 0, kid);
    kid.parentNode = this;
    return kid;
  }
  remove() {
    if (!this.parentNode) return;
    if (this.contains(document.activeElement)) document.activeElement = document.body;
    this.parentNode.childNodes = this.parentNode.childNodes.filter((x) => x !== this);
    this.parentNode = null;
  }
  replaceChildren(...kids) { [...this.childNodes].forEach((x) => x.remove()); kids.forEach((x) => this.appendChild(x)); }
  replaceWith(other) { this.parentNode.insertBefore(other, this); this.remove(); }
  contains(x) { for (; x; x = x.parentNode) if (x === this) return true; return false; }
  get isConnected() { return document.documentElement.contains(this); }
}
class Text extends Node { constructor(s) { super(); this.data = s; } }
class Element extends Node {
  constructor(tag) {
    super();
    Object.assign(this, { tagName: tag.toUpperCase(), attrs: {}, style: { overflow: '' }, on: [], hidden: false, disabled: false, scrollTop: 0, _value: '' });
    if (tag === 'template') this.content = { get firstElementChild() { return this.el; }, el: null };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'id') this._id = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  get id() { return this._id || ''; }
  set id(v) { this.setAttribute('id', v); }
  get value() { return this.tagName === 'SELECT' ? (this.childNodes.some((o) => o.getAttribute('value') === this._value) ? this._value : '') : this._value; }
  set value(v) { this._value = String(v); }
  set innerHTML(html) {
    this.html = html;
    if (this.content) { const el = new Element(/^<(\w+)/.exec(html)[1]); el.appendChild(new Text(html.replace(/<[^>]*>/g, ''))); this.content.el = el; }
  }
  addEventListener(type, f, capture) { this.on.push([type, f, !!capture]); }
  removeEventListener(type, f, capture) { this.on = this.on.filter((x) => !(x[0] === type && x[1] === f && x[2] === !!capture)); }
  focus(how) { if (this.isConnected && !this.disabled) { document.activeElement = this; world.focused = { el: this, still: !!(how && how.preventScroll) }; } }
  scrollIntoView() { world.seen.push(this); }
  select() {}
  querySelectorAll(selector) {
    const tests = selector.split(',').map((s) => /^(\w*)(?:\[([\w-]+)\])?$/.exec(s.trim()));
    const out = [];
    (function walk(n) {
      for (const kid of n.childNodes) {
        if (!(kid instanceof Element)) continue;
        if (tests.some(([, tag, attr]) => (!tag || kid.tagName === tag.toUpperCase()) && (!attr || attr in kid.attrs))) out.push(kid);
        walk(kid);
      }
    })(this);
    return out;
  }
}

function fire(el, type, more = {}) {
  const e = { type, target: el, key: '', isComposing: false, preventDefault() { this.prevented = true; }, stopPropagation() { this.stopped = true; }, ...more };
  const chain = [];
  for (let x = el; x; x = x.parentNode) chain.push(x);
  chain.push(document);
  for (const [steps, capture] of [[[...chain].reverse(), true], [chain, false]]) {
    for (const x of steps) {
      for (const [t, f, c] of [...x.on || []]) if (t === type && c === capture) f(e);
      if (e.stopped) return e;
    }
  }
  return e;
}

const document = {
  on: [], activeElement: null, copied: [],
  createElement: (tag) => new Element(tag),
  createTextNode: (s) => new Text(s),
  addEventListener: Element.prototype.addEventListener,
  removeEventListener: Element.prototype.removeEventListener,
  execCommand() { this.copied.push(true); return true; },
};
document.documentElement = new Element('html');
document.body = document.documentElement.appendChild(new Element('body'));
document.activeElement = document.body;

const world = { lang: 'A', words: null, used: new Set(), calls: [], asked: [], answer: true, routes: {}, timers: [], seen: [], focused: null, logs: 0, stored: 0 };
const window = {
  on: [], isSecureContext: false, navigator: {},
  addEventListener(type, f) { this.on.push([type, f]); },
  removeEventListener(type, f) { this.on = this.on.filter((x) => !(x[0] === type && x[1] === f)); },
  // The key and its values, or with `world.words` the real sentence, filled in the way the app does it.
  t(key, vars) {
    if (!world.words) return `${world.lang}:${key}${vars ? JSON.stringify(vars) : ''}`;
    world.used.add(key);
    return (world.words[key] ?? key).replace(/\{(\w+)\}/g, (all, name) => (vars && name in vars ? vars[name] : all));
  },
  ic: (name) => `<svg data-ic="${name}"></svg>`,
  NaotaInfo: { btn: (label) => `<button>${label}</button>`, body: (html) => `<div>${html}</div>` },
  confirm(words) { world.asked.push(words); return world.answer; },
  async fetch(url, o = {}) {
    const body = o.body === undefined ? undefined : JSON.parse(o.body);
    world.calls.push({ url, body, method: o.method || 'GET', type: (o.headers || {})['Content-Type'] });
    const key = Object.keys(world.routes).filter((k) => url === k || url.startsWith(k)).sort((a, b) => b.length - a.length)[0];
    let r = key ? world.routes[key] : { ok: true };
    if (typeof r === 'function') r = await r(body, url);
    if (r === 'offline') throw new TypeError('offline');
    const { http = 200, ...data } = r === 'html' ? {} : r;
    return { ok: http < 300, status: http, json: async () => { if (r === 'html') throw new SyntaxError('<'); return JSON.parse(JSON.stringify(data)); } };
  },
};
Object.assign(globalThis, { window, document });
globalThis.localStorage = { setItem() { world.stored += 1; } };
globalThis.setTimeout = (f, ms) => { const id = { f, ms }; world.timers.push(id); return id; };
globalThis.clearTimeout = (id) => { world.timers = world.timers.filter((x) => x !== id); };

const settle = async () => { for (let i = 0; i < 8; i += 1) await new Promise((r) => setImmediate(r)); };
const FILES = ['webhooks-core.js', 'webhooks-form.js', 'webhooks-config.js', 'webhooks-events.js', 'webhooks.js'];
const DIR = path.join(__dirname, '..', '..', 'dashboard');
const load = () => FILES.forEach((f) => vm.runInThisContext(fs.readFileSync(path.join(DIR, f), 'utf8'), { filename: f }));

// ---- what the owner sees and does ----
const all = (el, test) => { const out = []; (function walk(n) { for (const k of n.childNodes) { if (k.hidden) continue; if (k instanceof Element && test(k)) out.push(k); walk(k); } })(el); return out; };
const text = (el) => (el instanceof Text ? el.data : el.hidden ? '' : el.childNodes.map(text).join(''));
const html = (el) => (el instanceof Element ? (el.html || '') + el.childNodes.map(html).join('') : '');
const cls = (el, name) => all(el, (x) => (x.getAttribute('class') || '').split(' ').includes(name));
const byKey = (el, k) => all(el, (x) => x.getAttribute('data-k') === k)[0];
/** The visible button whose words or label contain a key. */
const button = (el, word) => all(el, (x) => ['BUTTON', 'A'].includes(x.tagName)
  && new RegExp(`:${word.replace('.', '\\.')}(?![\\w])`).test(`${text(x)} ${x.getAttribute('aria-label') || ''}`))[0];
const boxFor = (el, word) => {
  const label = all(el, (x) => x.tagName === 'LABEL' && text(x).includes(`:${word}`) && !new RegExp(`:${word}\\w`).test(text(x)))[0];
  // A label is tied to its box by id, or holds it.
  return label && all(label.getAttribute('for') ? el : label, (x) => (label.getAttribute('for') ? x.id === label.getAttribute('for') : ['INPUT', 'SELECT'].includes(x.tagName)))[0];
};
async function click(el) {
  if (!el) throw new Error('nothing to click');
  if (!el.disabled) { el.focus(); fire(el, 'click'); }
  await settle();
}
async function type(el, value, event = 'input') { el.value = value; fire(el, event); await settle(); }
/** Let the page's waiting jobs run, as if the time had passed. */
async function wait() { const due = world.timers; world.timers = []; due.forEach((x) => x.f()); await settle(); return due.map((x) => x.ms); }
const sent = (url) => world.calls.filter((c) => c.url === url && c.body);

module.exports = { world, window, document, Element, fire, settle, load, all, text, html, cls, byKey, button, boxFor, click, type, wait, sent };
