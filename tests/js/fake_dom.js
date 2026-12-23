// A small page to run the dashboard files in Node: enough DOM to click, type
// and read, a scripted server, a clock that moves by hand, a tiny runner.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const DASH = path.join(__dirname, '..', '..', 'dashboard');
const VOID = new Set(['input', 'img', 'br', 'hr']);
const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" };
const decode = s => s.replace(/&(amp|lt|gt|quot|#39);/g, (_, n) => NAMED[n]);
const encode = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

class Text { constructor(text) { this.data = text; } get textContent() { return this.data; } get outerHTML() { return encode(this.data); } }
class Target {
  constructor() { this.handlers = {}; }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  dispatchEvent(ev) {
    ev.target ||= this;
    for (let at = this; at; at = at.parentNode) for (const fn of [...(at.handlers[ev.type] || [])]) fn(ev);
    return ev;
  }
}
class Element extends Target {
  constructor(tag, doc) {
    super();
    Object.assign(this, { tagName: tag.toUpperCase(), doc, attrs: new Map(), childNodes: [], parentNode: null, style: {}, scrolled: 0 });
    const attr = k => 'data-' + k.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
    this.dataset = new Proxy({}, { get: (_, k) => this.attrs.get(attr(k)) });
    const names = () => this.className.split(/\s+/).filter(Boolean);
    this.classList = {
      add: (...n) => { this.className = [...new Set([...names(), ...n])].join(' '); },
      remove: (...n) => { this.className = names().filter(x => !n.includes(x)).join(' '); },
      contains: n => names().includes(n),
    };
  }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  setAttribute(n, v) { this.attrs.set(n, String(v)); }
  removeAttribute(n) { this.attrs.delete(n); }
  hasAttribute(n) { return this.attrs.has(n); }
  get children() { return this.childNodes.filter(c => c instanceof Element); }
  get textContent() { return this.childNodes.map(c => c.textContent).join(''); }
  set textContent(t) { this.empty(); this.childNodes = [new Text(String(t))]; }
  empty() {
    for (const c of this.children) c.parentNode = null;
    this.childNodes = [];
    if (!this.doc.activeElement.isConnected) this.doc.activeElement = this.doc.body;
  }
  get innerHTML() { return this.childNodes.map(c => c.outerHTML).join(''); }
  set innerHTML(html) { this.empty(); parse(html, this); }
  get outerHTML() {
    const tag = this.tagName.toLowerCase(), a = [...this.attrs].map(([k, v]) => ` ${k}="${encode(v)}"`).join('');
    return VOID.has(tag) ? `<${tag}${a}>` : `<${tag}${a}>${this.innerHTML}</${tag}>`;
  }
  append(...nodes) { for (const n of nodes) { n.remove(); n.parentNode = this; this.childNodes.push(n); } }
  appendChild(n) { this.append(n); return n; }
  replaceChildren(...nodes) { this.empty(); this.append(...nodes); }
  remove() {
    if (this.parentNode) this.parentNode.childNodes = this.parentNode.childNodes.filter(c => c !== this);
    this.parentNode = null;
  }
  get isConnected() { let at = this; while (at.parentNode) at = at.parentNode; return at === this.doc.documentElement; }
  contains(el) { for (let at = el; at; at = at.parentNode) if (at === this) return true; return false; }
  matches(sel) {
    return sel.split(',').some(one => {
      const parts = one.trim().split(/\s+/);
      const fits = (el, simple) => [...simple.matchAll(/([#.]?)([\w-]+)|\[([\w-]+)(?:="([^"]*)")?\]/g)].every(
        ([, kind, name, attr, value]) => (attr ? el.attrs.has(attr) && (value === undefined || el.attrs.get(attr) === value)
          : kind === '#' ? el.id === name : kind === '.' ? el.classList.contains(name) : el.tagName === name.toUpperCase()));
      if (!fits(this, parts.pop())) return false;
      for (let at = this.parentNode; parts.length && at; at = at.parentNode) if (fits(at, parts[parts.length - 1])) parts.pop();
      return !parts.length;
    });
  }
  closest(sel) { for (let at = this; at; at = at.parentNode) if (at.matches(sel)) return at; return null; }
  all() { return this.children.flatMap(c => [c, ...c.all()]); }
  querySelectorAll(sel) { return this.all().filter(el => el.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  get value() {
    if (this.tagName !== 'SELECT') return this.typed ?? this.getAttribute('value') ?? '';
    const options = this.querySelectorAll('option'), first = options.find(o => o.hasAttribute('selected')) || options[0];
    return this.typed ?? (first ? first.getAttribute('value') : '');
  }
  set value(v) { this.typed = String(v); }
  focus() { if (!this.disabled && this.isConnected) this.doc.activeElement = this; }
  select() { this.selected = true; }
  setSelectionRange(a, b) { this.range = [a, b]; }
  scrollIntoView() { this.scrolled += 1; }
}
for (const name of ['hidden', 'disabled', 'open']) {
  Object.defineProperty(Element.prototype, name, {
    get() { return this.attrs.has(name); }, set(v) { if (v) this.attrs.set(name, ''); else this.attrs.delete(name); },
  });
}
for (const [name, attr] of [['id', 'id'], ['className', 'class']]) {
  Object.defineProperty(Element.prototype, name, { get() { return this.attrs.get(attr) || ''; }, set(v) { this.attrs.set(attr, v); } });
}
function parse(html, into) {
  let at = into;
  for (const [, close, tag, attrs, text] of html.matchAll(/<(\/?)([a-zA-Z][\w-]*)((?:"[^"]*"|[^>"])*)>|([^<]+)/g)) {
    if (text !== undefined) { at.childNodes.push(new Text(decode(text))); continue; }
    if (close) {
      if (at.tagName !== tag.toUpperCase()) throw Error(`</${tag}> closes <${at.tagName}> in ${html}`);
      at = at.parentNode;
      continue;
    }
    const el = new Element(tag, into.doc);
    for (const [, k, v] of attrs.matchAll(/([\w:-]+)(?:="([^"]*)")?/g)) el.attrs.set(k, decode(v || ''));
    at.append(el);
    if (!VOID.has(tag.toLowerCase())) at = el;
  }
  if (at !== into) throw Error('unclosed tag in ' + html);
}

// A page with the given dashboard files. server(url, method, fields) answers
// {status, body}, nothing for "no network", or a promise of either.
function open(files, server, extra = {}) {
  const doc = new Target();
  doc.documentElement = new Element('html', doc);
  doc.activeElement = doc.body = new Element('body', doc);
  doc.documentElement.append(doc.body);
  Object.assign(doc, {
    createElement: tag => new Element(tag, doc), createRange: () => ({ selectNodeContents(el) { page.picked = el; } }),
    querySelector: sel => doc.documentElement.querySelector(sel), getElementById: id => doc.documentElement.querySelector(`#${id}`),
  });
  const win = new Target(), nav = {}, page = { doc, win, nav, sent: [], now: 1.8e12, timers: [], reloads: 0, lang: '' };
  Object.assign(win, {
    navigator: { clipboard: { writeText: async s => { page.copied = s; } } }, getSelection: () => ({ removeAllRanges() {}, addRange() {} }),
    location: { origin: 'http://nha.test:7790', reload() { page.reloads += 1; } }, AbortController, confirm: () => true,
    t: (key, vars) => `${page.lang}[${key}${vars ? ' ' + Object.values(vars).join(',') : ''}]`,
    ic: (name, o) => `<svg data-ic="${name}" class="${(o && o.cls) || ''}"></svg>`, Alpine: { store: () => nav },
    async fetch(url, o) {
      const fields = o.body ? Object.fromEntries(o.body) : undefined, method = o.method || 'GET';
      page.sent.push({ url, method, fields, cache: o.cache });
      const cut = new Promise((_, no) => o.signal && o.signal.addEventListener('abort', () => no(Error('aborted'))));
      const r = await Promise.race([Promise.resolve(server(url, method, fields, page)), cut]);
      if (!r) throw TypeError('Failed to fetch');
      return { ok: (r.status || 200) < 300, status: r.status || 200, json: async () => { if (r.page) throw SyntaxError(); return r.body; } };
    },
  }, extra);
  class FakeDate extends Date { static now() { return page.now; } }
  const context = vm.createContext({ window: win, document: doc, URLSearchParams, console, Date: FakeDate, AbortController,
    setTimeout: (fn, ms) => { page.timers.push({ at: page.now + ms, fn }); return page.timers.at(-1); },
    clearTimeout: one => { page.timers = page.timers.filter(x => x !== one); } });
  for (const file of files) vm.runInContext(fs.readFileSync(path.join(DASH, file), 'utf8'), context, { filename: file });
  page.host = doc.body.appendChild(doc.createElement('main'));
  const find = what => { const el = typeof what === 'string' ? doc.querySelector(what) : what; if (!el) throw Error('not on the page: ' + what); return el; };
  page.$ = sel => doc.querySelector(sel);
  page.text = sel => find(sel || 'main').textContent.replace(/\s+/g, ' ');
  page.settle = async () => { for (let i = 0; i < 4; i++) await new Promise(r => setImmediate(r)); };
  page.click = async (what, detail = 1) => { const el = find(what); if (!el.disabled) el.dispatchEvent({ type: 'click', detail }); await page.settle(); };
  page.key = async (what, key, more) => {
    let stopped = false;
    find(what).dispatchEvent({ type: 'keydown', key, preventDefault() { stopped = true; }, ...more });
    await page.settle();
    return stopped;
  };
  page.pick = async (what, value) => { const el = find(what); el.value = value; el.dispatchEvent({ type: 'change' }); await page.settle(); };
  page.speak = async lang => { page.lang = lang; win.dispatchEvent({ type: 'naota:i18n' }); await page.settle(); };
  page.wait = async ms => { // move the clock, running timers in order
    const end = page.now + ms;
    for (;;) {
      const next = page.timers.filter(x => x.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!next) break;
      page.timers = page.timers.filter(x => x !== next);
      page.now = Math.max(page.now, next.at);
      next.fn();
      await page.settle();
    }
    page.now = end;
  };
  page.posts = url => page.sent.filter(s => s.method === 'POST' && (!url || s.url === url));
  return page;
}

async function run(tests) {
  let failed = 0;
  for (const [name, test] of Object.entries(tests)) {
    try { await test(); console.log('ok  ', name); } catch (e) { failed += 1; console.log('FAIL', name, '\n', e.stack.slice(0, 900)); }
  }
  console.log(`${failed} failed`);
  process.exit(failed ? 1 : 0);
}
const later = () => { let done; const promise = new Promise(r => { done = r; }); return { promise, done }; };
module.exports = { open, run, later, DASH };
