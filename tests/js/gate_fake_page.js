/* A small stand-in for the browser, shared by the page tests, and a tiny case runner. */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..', '..');
const read = (name) => JSON.parse(fs.readFileSync(path.join(ROOT, name), 'utf8'));
const words = { vi: read('dashboard/i18n/vi.json'), en: read('dashboard/i18n/en.json') };
const old = words;

class Node_ {
  constructor(tag) {
    Object.assign(this, { tagName: tag.toUpperCase(), childNodes: [], parentNode: null, attrs: {}, on: {}, value: '', html: '' });
  }

  setAttribute(name, value) { this.attrs[name] = String(value); if (name === 'hidden' || name === 'disabled') this[name] = true; }
  removeAttribute(name) { delete this.attrs[name]; }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  get children() { return this.childNodes.filter((kid) => kid instanceof Node_); }
  get firstChild() { return this.childNodes[0] || null; }
  get nextSibling() { const all = this.parentNode.childNodes; return all[all.indexOf(this) + 1] || null; }
  get isConnected() { return this === document.body || Boolean(this.parentNode && this.parentNode.isConnected); }
  get classList() {
    const self = this;
    return { toggle(name, on) { self.className = (self.className || '').split(' ').filter((c) => c && c !== name).concat(on ? name : []).join(' '); } };
  }

  insertBefore(kid, spot) {
    if (kid instanceof Node_) { kid.remove(); kid.parentNode = this; }
    const at = spot ? this.childNodes.indexOf(spot) : this.childNodes.length;
    this.childNodes.splice(at, 0, kid instanceof Node_ ? kid : String(kid));
  }

  append(...kids) { kids.forEach((kid) => this.insertBefore(kid, null)); }
  remove() {
    if (!this.parentNode) return;
    if (this.contains(document.activeElement)) document.activeElement = document.body;
    this.parentNode.childNodes = this.parentNode.childNodes.filter((kid) => kid !== this);
    this.parentNode = null;
  }

  replaceChildren(...kids) { this.children.forEach((kid) => kid.remove()); this.childNodes = []; this.html = ''; this.append(...kids); }
  contains(other) { for (let el = other; el; el = el.parentNode) if (el === this) return true; return false; }
  set innerHTML(html) { this.replaceChildren(); this.html = html; }
  get innerHTML() { return this.html; }
  set textContent(text) { this.replaceChildren(...(text ? [text] : [])); }
  get textContent() { return this.html.replace(/<[^>]*>/g, ' ') + this.childNodes.map((kid) => (kid instanceof Node_ ? kid.textContent : kid)).join(''); }
  all(test) { return this.children.flatMap((kid) => [...(test(kid) ? [kid] : []), ...kid.all(test)]); }
  querySelector(css) {
    const key = /^\[data-k="(.*)"\]$/.exec(css);
    return this.all((el) => (key ? el.attrs['data-k'] === key[1] : ` ${el.className} `.includes(` ${css.slice(1)} `)))[0] || null;
  }

  setRangeText(text, from, to) { this.value = this.value.slice(0, from) + text + this.value.slice(to); }
  focus() { document.activeElement = this; }
  addEventListener(name, job) { (this.on[name] = this.on[name] || []).push(job); }
  fire(name, more) {
    const event = { type: name, target: this, preventDefault() { this.stopped = true; }, ...more };
    for (let el = this; el; el = el.parentNode) { event.currentTarget = el; (el.on[name] || []).forEach((job) => job(event)); }
    return event;
  }

  click() { if (!this.disabled) this.fire('click'); }
}

const later = () => new Promise((done) => setImmediate(done));
/** Let every pending promise finish. */
async function settle() { for (let i = 0; i < 30; i += 1) await later(); }

/** A fresh page. `server(url, options)` returns the JSON body, or throws. */
function open(server, extra) {
  const listeners = {};
  const listen = (name, job) => { (listeners[name] = listeners[name] || []).push(job); };
  global.document = { createElement: (tag) => new Node_(tag), documentElement: { lang: 'vi' }, addEventListener: listen, hidden: false };
  document.body = new Node_('body');
  document.activeElement = document.body;
  const page = {
    language: 'vi', calls: [], timers: [], store: {}, went: [], missing: [], used: new Set(), boxes: [], answers: [],
    host: new Node_('div'),
    tell(name) { (listeners[name] || []).forEach((job) => job({})); },
    async tick() { const due = page.timers.splice(0); due.forEach((job) => job.run()); await settle(); },
  };
  document.body.append(page.host);
  const fakes = {
    addEventListener: listen,
    t(key, vars) {
      const text = old[page.language][key] || words[page.language][key];
      page.used.add(key);
      if (!text) page.missing.push(key);
      return String(text).replace(/\{(\w+)\}/g, (_, name) => (vars && name in vars ? vars[name] : '{' + name + '}'));
    },
    ic: (name) => `<svg data-ic="${name}"></svg>`,
    NaotaInfo: {
      pair: (html, label) => `<button>${label}</button><div hidden>${html}</div>`,
      btn: (label) => `<button class="round" aria-label="${label}"></button>`,
      body: (html) => `<div hidden>${html}</div>`,
    },
    confirm: (text) => { page.boxes.push(['confirm', text]); return page.answers.shift(); },
    prompt: (text, now) => { page.boxes.push(['prompt', text, now]); return page.answers.shift(); },
    alert: (text) => { page.boxes.push(['alert', text]); },
    NaotaNav: { go: (where) => page.went.push(where) },
    sessionStorage: { setItem: (key, value) => { page.store[key] = value; } },
    setTimeout: (run, ms) => { const job = { run, ms }; page.timers.push(job); return job; },
    clearTimeout: (job) => { page.timers = page.timers.filter((other) => other !== job); },
    async fetch(url, options) {
      page.calls.push({ url, ...(options || {}) });
      const body = await server(url, options);
      return { ok: body.ok !== false, json: async () => { if (body.broken) throw new SyntaxError('Unexpected token <'); return body; } };
    },
    ...extra,
  };
  for (const [name, value] of Object.entries(fakes)) Object.defineProperty(global, name, { value, configurable: true, writable: true });
  for (const file of ['gate-kit.js', 'logins.js', 'remote-access.js']) {
    const full = path.join(ROOT, 'dashboard', file);
    delete require.cache[full];
    require(full);
  }
  page.button = (text, inside) => (inside || page.host).all((el) => el.tagName === 'BUTTON' && el.textContent.trim() === text)[0];
  page.icons = () => new Set([...page.host.all(() => true).map((el) => el.html).join('').matchAll(/data-ic="([^"]+)"/g)].map((m) => m[1]));
  return page;
}

const cases = [];
const test = (codes, name, job) => cases.push([codes, name, job]);
async function run() {
  let bad = 0;
  for (const [codes, name, job] of cases) {
    try { await job(); console.log(`ok    [${codes}] ${name}`); } catch (why) { bad += 1; console.log(`FAIL  [${codes}] ${name}\n${why.stack}`); }
  }
  console.log(`${cases.length} cases, ${bad} failed`);
  process.exit(bad ? 1 : 0);
}

/** The declarations of every rule that names exactly this selector, as one string; `media` picks a block. */
function rules(file, selector, media) {
  let css = fs.readFileSync(path.join(ROOT, 'dashboard', file), 'utf8').replace(/\/\*[^]*?\*\//g, '').replace(/\s+/g, ' ');
  const blocks = [...css.matchAll(/@media ([^{]+)\{((?:[^{}]*\{[^{}]*\})*) ?\}/g)];
  css = media ? blocks.filter((one) => one[1].includes(media)).map((one) => one[2]).join(' ') : blocks.reduce((all, one) => all.replace(one[0], ' '), css);
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((one) => one[1].split(',').some((name) => name.trim() === selector)).map((one) => one[2].trim()).join(' ');
}

module.exports = { rules, ROOT, words, old, open, settle, test, run };
