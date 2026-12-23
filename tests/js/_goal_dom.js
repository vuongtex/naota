// A very small page for Node: enough HTML, selectors, focus and events for the goal cards.
'use strict';

const VOID = new Set(['input', 'br']);
const unescapeHtml = (text) => text.replace(/&(lt|gt|quot|#39|amp);/g,
  (_, name) => ({ lt: '<', gt: '>', quot: '"', '#39': "'", amp: '&' }[name]));

class Node {
  constructor(page, tag) {
    Object.assign(this, { page, tag, attrs: {}, children: [], parentNode: null, value: '', open: false });
  }

  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }

  hasAttribute(name) { return name in this.attrs; }

  setAttribute(name, value) { this.attrs[name] = String(value); }

  get className() { return this.attrs.class || ''; }

  set className(value) { this.attrs.class = value; }

  get id() { return this.attrs.id || ''; }

  get disabled() { return 'disabled' in this.attrs; }

  set disabled(on) {
    if (on) this.attrs.disabled = ''; else delete this.attrs.disabled;
    if (on && this.page.active === this) this.page.active = null;     // the strictest browser behaviour
  }

  get classList() { return { contains: (name) => this.className.split(/\s+/).includes(name) }; }

  get isConnected() { return this.page.body.contains(this); }

  contains(other) {
    for (let at = other; at; at = at.parentNode) if (at === this) return true;
    return false;
  }

  appendChild(child) { child.parentNode = this; this.children.push(child); return child; }

  get textContent() { return this.children.map((c) => (typeof c === 'string' ? c : c.textContent)).join(''); }

  set textContent(text) { this.children = [String(text)]; }

  set innerHTML(html) {
    if (this.page.active && this !== this.page.active && this.contains(this.page.active)) this.page.active = null;
    this.children.forEach((c) => { if (typeof c !== 'string') c.parentNode = null; });
    this.children = [];
    this.writes = (this.writes || 0) + 1;
    this.html = html;
    let at = this;
    for (const [, close, tag, attrs, text] of html.matchAll(/<(\/?)([a-z][a-z0-9]*)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*>|([^<]+)/g)) {
      if (text !== undefined) { at.children.push(unescapeHtml(text)); continue; }
      if (close) {
        if (at.tag !== tag) throw new Error(`bad nesting: </${tag}> inside <${at.tag}> in ${html}`);
        at = at.parentNode;
        continue;
      }
      const child = new Node(this.page, tag);
      for (const [, name, value] of attrs.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) {
        child.attrs[name] = unescapeHtml(value || '');
      }
      at.appendChild(child);
      if (!VOID.has(tag)) at = child;
    }
    if (at !== this) throw new Error('unclosed <' + at.tag + '> in ' + html);
  }

  get innerHTML() { return this.html || ''; }

  matches(selector) {
    return selector.split(',').some((one) => {
      const parts = one.trim().match(/^[a-z][\w-]*|[.#][\w-]+|\[[^\]]+\]/g) || [];
      return parts.every((part) => {
        if (part[0] === '.') return this.classList.contains(part.slice(1));
        if (part[0] === '#') return this.id === part.slice(1);
        if (part[0] === '[') {
          const [, name, value] = part.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);
          return value === undefined ? name in this.attrs : this.attrs[name] === value;
        }
        return this.tag === part;
      });
    });
  }

  querySelectorAll(selector) {
    const found = [];
    const walk = (node) => node.children.forEach((child) => {
      if (typeof child === 'string') return;
      if (child.matches(selector)) found.push(child);
      walk(child);
    });
    walk(this);
    return found;
  }

  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }

  closest(selector) {
    for (let at = this; at; at = at.parentNode) if (at.matches(selector)) return at;
    return null;
  }

  focus() { if (!this.disabled) this.page.active = this; }
}

// A window with a page, a scripted server and a word table that shows keys and variables.
function page(server) {
  const listeners = { win: {}, doc: {} };
  const on = (where) => (type, fn) => { (listeners[where][type] = listeners[where][type] || []).push(fn); };
  const win = { active: null, sent: [], asked: [], answerConfirm: true, brainName: 'b1' };
  const doc = {
    readyState: 'complete', documentElement: { lang: 'en' }, addEventListener: on('doc'),
    createElement: (tag) => new Node(win, tag),
    querySelectorAll: (selector) => win.body.querySelectorAll(selector),
    getElementById: (id) => win.body.querySelector('#' + id),
    get activeElement() { return win.active || win.body; },
  };
  win.body = new Node(win, 'body');
  Object.assign(win, {
    document: doc, addEventListener: on('win'), setTimeout,
    CustomEvent: class { constructor(type) { this.type = type; } },
    dispatchEvent: (event) => {
      win.events = (win.events || []).concat(event.type);
      (listeners.win[event.type] || []).forEach((fn) => fn(event));
    },
    t: (key, vars) => key + (vars ? '{' + Object.entries(vars).map(([k, v]) => k + '=' + v).join(',') + '}' : ''),
    confirm: (text) => { win.asked.push(text); return win.answerConfirm; },
    fetch: async (url, options) => {
      const call = { url, method: (options || {}).method || 'GET', body: options && JSON.parse(options.body) };
      win.sent.push(call);
      const answer = await server(call);
      if (answer instanceof Error) throw answer;
      const [status, body] = Array.isArray(answer) ? answer : [200, answer];
      return { status, json: async () => { if (body === undefined) throw new Error('no JSON'); return body; } };
    },
    brain: () => win.brainName,
    time: (at) => 'T' + at,
    fire: (type, target, more) => (listeners.doc[type] || []).map((fn) => fn({ type, target, ...more })),
    add: (html, parent) => { const el = new Node(win, 'div'); el.innerHTML = html; (parent || win.body).appendChild(el); return el; },
  });
  win.click = async (el) => { if (!el) throw new Error('nothing to click'); el.focus(); await Promise.all(win.fire('click', el)); await win.rest(); };
  win.rest = () => new Promise((done) => { setTimeout(done, 5); });
  return win;
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);
async function run() {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); } catch (error) { failed += 1; console.error('FAIL ' + name + '\n' + error.stack); }
  }
  console.log(`${tests.length - failed} of ${tests.length} passed`);
  process.exitCode = failed ? 1 : 0;
}

module.exports = { page, test, run };
