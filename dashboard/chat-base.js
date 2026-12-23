/* Shared ground of the chat frame: safe calls to handed-in parts, words, DOM
   building, network and storage that never throw. Loads in Node. */
(function (root, make) {
  const api = make();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatBase = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const SEC = 1000;
  // Every number is explained in quyet-dinh.md, table "Con so".
  const N = {
    EXPIRE: 30 * 60 * SEC, TRIES: 3, HOLD: 30 * SEC, STEER_MAX: 8000, DROPS: 10,
    NOTICE: 2500, RETRY_FIRST: SEC, RETRY: 3 * SEC, ANSWER: 15 * SEC, IDLE: 25 * SEC,
    AUTH_GAP: 30 * SEC, AWAY: 5 * SEC, OPEN_SLOW: 7 * SEC, FRESH: 8 * SEC,
    TAIL: 40, OLDER: 52, KEEP: 200, DRAW: 67, DRAW_MAX: 400, BIND: 15 * SEC,
    MIC: 4 * SEC, QUIET: 10 * SEC, AFTER: 4 * SEC, DOUBLE: 500, FLASH: 6 * SEC, CLOCK: 3 * SEC,
    COPIED: 1400, TYPING: 10 * SEC, PREFETCH: 5, CHATS: 50, TITLE: 80,
  };

  const NARROW = '(max-width: 859px)';
  const TOUCH = '(hover: none), (pointer: coarse)';

  function newId() {
    // 32 letters and digits: fits the 40 character limit of client_id too.
    const c = globalThis.crypto;
    const bytes = new Uint8Array(16);
    if (c && c.getRandomValues) c.getRandomValues(bytes);
    else for (let i = 0; i < 16; i += 1) bytes[i] = Math.floor(Math.random() * 256);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  }

  function cut(text, max) {
    const chars = Array.from(text);
    return chars.length > max ? chars.slice(0, max).join('') + '…' : text;
  }

  /* One brain comes in two forms: a folder path or the word "brain", and the value of
     the chooser, "brain" or "path:<folder>". Compare by key, hand out the chooser's. */
  function brainKey(value) {
    const path = String(value || '').replace(/^path:/, '').replace(/\\/g, '/').replace(/\/+$/, '');
    return /^[a-z]:/i.test(path) ? path.toLowerCase() : path;
  }
  const brainUi = (value) => (/^(brain$|path:)/.test(value) ? value : `path:${value}`);
  const isAbsolute = (path) => /^([a-z]:)?[\\/]/i.test(String(path || ''));

  function createEnv(win, hosts) {
    const doc = win.document;
    const env = { win, doc, hosts: hosts || {}, N };
    env.now = () => (win.Date || Date).now();
    env.later = (fn, ms) => win.setTimeout(() => {
      try { fn(); } catch (e) { env.report('timer', e); }
    }, ms);
    env.cancel = (id) => { if (id != null) win.clearTimeout(id); };

    let reporting = false;
    env.report = (where, error) => {
      const c = win.console || console;
      c.error('[chat]', where, error);
      const misc = env.hosts.misc;
      if (reporting || !misc || typeof misc.reportError !== 'function') return;
      reporting = true;
      try { misc.reportError(where, error); } catch (e) { c.error('[chat]', e); }
      reporting = false;
    };

    // For words the owner must see wherever they have scrolled to.
    env.tell = (words) => { if (env.has('misc.tell')) env.host('misc.tell', words); else win.alert(words); };

    // "group.job": a missing or failing part must never break a turn.
    env.host = (path, ...args) => {
      const [group, job] = path.split('.');
      const owner = env.hosts[group];
      if (!owner || typeof owner[job] !== 'function') return undefined;
      try {
        const out = owner[job](...args);
        if (out && typeof out.then === 'function') {
          return out.then((v) => v, (e) => { env.report(path, e); return undefined; });
        }
        return out;
      } catch (e) {
        env.report(path, e);
        return undefined;
      }
    };
    env.has = (path) => {
      const [group, job] = path.split('.');
      return Boolean(env.hosts[group] && typeof env.hosts[group][job] === 'function');
    };

    env.t = (key, vars) => {
      try { return typeof win.t === 'function' ? win.t(key, vars) : key; } catch (e) { return key; }
    };
    env.ic = (name, opts) => {
      try { return typeof win.ic === 'function' ? win.ic(name, opts) || '' : ''; } catch (e) { return ''; }
    };
    env.emit = (name, detail) => {
      try { win.dispatchEvent(new win.CustomEvent(name, { detail })); } catch (e) { env.report(name, e); }
    };
    env.on = (target, name, fn, opts) => {
      if (!target) return;
      target.addEventListener(name, (e) => {
        try { fn(e); } catch (err) { env.report(name, err); }
      }, opts);
    };
    env.media = (query) => {
      try { return Boolean(win.matchMedia && win.matchMedia(query).matches); } catch (e) { return false; }
    };

    // h('div.a.b', {title: 'x', onclick: fn}, 'text', node): strings are always text.
    env.h = (what, attrs, ...kids) => {
      const [tag, ...classes] = what.split('.');
      const el = doc.createElement(tag);
      if (classes.length) el.className = classes.join(' ');
      Object.entries(attrs || {}).forEach(([k, v]) => {
        if (v == null || v === false) return;
        if (k.startsWith('on')) env.on(el, k.slice(2), v);
        else if (k === 'say') env.say(el, v);
        else if (k === 'sayTitle') { env.say(el, v, null, 'title'); env.say(el, v, null, 'aria-label'); }
        else el.setAttribute(k, v === true ? '' : String(v));
      });
      kids.forEach((kid) => env.put(el, kid instanceof Object ? kid : kid == null ? null : doc.createTextNode(String(kid))));
      return el;
    };
    env.icon = (name, cls) => {
      const el = doc.createElement('span');
      el.className = 'cf-ic';
      el.setAttribute('aria-hidden', 'true');
      el.innerHTML = env.ic(name, cls ? { cls } : undefined);
      return el;
    };
    // The bare picture, to stand in a line of text. null when the page has none.
    env.svg = (name, cls) => env.put(doc.createElement('span'), env.ic(name, cls ? { cls } : undefined));
    // Handed-in parts may answer with an element or with an HTML string.
    env.put = (parent, what) => {
      if (what == null || what === false || what === '') return null;
      if (typeof what === 'string') { parent.insertAdjacentHTML('beforeend', what); return parent.lastElementChild; }
      parent.appendChild(what);
      return what;
    };

    const MARK = { text: 'data-i18n', title: 'data-i18n-title', 'aria-label': 'data-i18n-aria' };
    function speak(el, s) {
      const words = env.t(s.key, s.vars || undefined);
      if (s.where === 'text') el.textContent = words;
      else el.setAttribute(s.where, words);
    }
    // Words that follow a language change, also when drawn before the dictionary.
    env.say = (el, key, vars, where) => {
      const s = { key, vars, where: where || 'text' };
      el._say = (el._say || []).filter((x) => x.where !== s.where).concat(s);
      el.setAttribute('data-say', '');
      if (vars) el.removeAttribute(MARK[s.where]);
      else el.setAttribute(MARK[s.where], key);
      speak(el, s);
      return el;
    };
    env.resay = (scope) => {
      const all = Array.from((scope || doc).querySelectorAll('[data-say]'));
      if (scope && scope._say) all.push(scope);
      all.forEach((el) => (el._say || []).forEach((s) => speak(el, s)));
    };

    // Never throws; body is null when the answer is not JSON (an HTML error page).
    env.http = async (url, opts) => {
      const o = opts || {};
      const init = { method: o.method || (o.json || o.form ? 'POST' : 'GET') };
      if (o.json) { init.headers = { 'Content-Type': 'application/json' }; init.body = JSON.stringify(o.json); }
      if (o.form) {
        init.body = new win.FormData();
        Object.entries(o.form).forEach(([k, v]) => init.body.append(k, v));
      }
      if (o.keepalive) init.keepalive = true;
      let res;
      try { res = await win.fetch(url, init); } catch (e) { return { ok: false, status: 0, body: null }; }
      let body = null;
      try { body = await res.json(); } catch (e) { body = null; }
      const ok = res.status >= 200 && res.status < 300 && body !== null && typeof body === 'object';
      return { ok, status: res.status, body };
    };

    const store = () => win.localStorage;
    env.load = (key) => {
      try { return JSON.parse(store().getItem(key)); } catch (e) { return null; }
    };
    env.save = (key, value) => {
      try { store().setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; }
    };
    env.forget = (key) => { try { store().removeItem(key); } catch (e) { /* storage refused */ } };

    // Alpine watches the whole page; drawing many nodes under its eye is slow.
    env.batch = (fn) => {
      const A = win.Alpine;
      let ran = false;
      const once = () => { if (!ran) { ran = true; fn(); } };
      if (A && typeof A.mutateDom === 'function') { try { A.mutateDom(once); } catch (e) { if (!ran) once(); else throw e; } }
      once();
    };
    env.sizeText = (bytes) => {
      const n = Number(bytes);
      if (!(n >= 0)) return '';
      if (n < 1024) return `${n} B`;
      if (n < 1048576) return `${Math.round(n / 1024)} KB`;
      return `${(n / 1048576).toFixed(1)} MB`;
    };
    return env;
  }

  return { N, NARROW, TOUCH, newId, cut, brainKey, brainUi, isAbsolute, createEnv };
});
