/* What the three GitHub scripts share: words, escaping, requests, painting. Load this one first. */
(function (root) {
  'use strict';
  const NGH = root.NaotaGH = root.NaotaGH || {};
  const doc = () => root.document;
  const BUSY_MS = 3000;                      // imposed: how often something under way is looked at again

  /* Handed in by the page with NaotaGH.setup({...}); see cach-noi.md. */
  const app = {
    icon: () => '', info: () => '', openModal: () => null, closeModal: () => {}, goConnect: () => {},
    pageBrain: () => '', openMenu: () => {}, confirm: async () => false, say: () => {}, phone: () => false, chat: () => ({ sid: '', brain: '' }), fetch: (...a) => root.fetch(...a),
    setTimeout: (f, ms) => root.setTimeout(f, ms), clearTimeout: (id) => root.clearTimeout(id), now: () => Date.now(),
  };
  NGH.setup = (given) => Object.assign(app, given);

  const t = (key, vars) => (root.t ? root.t(key, vars) : key);
  const esc = (text) => String(text ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeUrl = (url) => (/^https?:\/\/[^\s]+$/i.test(String(url || '')) ? String(url) : '');

  /* The shapes of the page. icon() of the page draws the others by their Lucide name. */
  const stroke = 'fill="none" stroke="currentColor" stroke-width=';
  const SHAPES = {
    logo: ['fill="currentColor"', '<path d="M12 .5a11.5 11.5 0 0 0-3.64 22.41c.58.1.79-.25.79-.56v-2c-3.2.7-3.88-1.37-3.88-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.05-.71.08-.7.08-.7 1.16.08 1.77 1.2 1.77 1.2 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.29 1.19-3.1-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.84 1.19 3.1 0 4.42-2.69 5.39-5.26 5.68.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5z"/>'],
    working: [`${stroke}"2"`, '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="8" r="2.5"/><path d="M6 8.5v7M18 10.5c0 4-6 3.5-10 6"/>'],
    ready: [`${stroke}"2"`, '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M6 8.5v7"/><path d="M13 13l3 3 6-6"/>'],
    merged: [`${stroke}"2"`, '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="14" r="2.5"/><path d="M6 8.5v7M6 8.5c0 4 5 5.5 9.5 5.5"/>'],
    broken: [`${stroke}"2"`, '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>'],
    tick: [`${stroke}"2.4"`, '<path d="M5 12l5 5 9-10"/>'],
    branch: [`${stroke}"2"`, '<circle cx="6" cy="5" r="2.2"/><circle cx="6" cy="19" r="2.2"/><circle cx="18" cy="7" r="2.2"/><path d="M6 7.2v9.6M18 9.2c0 5-6 4-11 7.6"/>'],
    right: [`${stroke}"2"`, '<path d="M9 6l6 6-6 6"/>'],
    left: [`${stroke}"2"`, '<path d="M15 6l-6 6 6 6"/>'],
    plus: [`${stroke}"2"`, '<path d="M12 5v14M5 12h14"/>'],
    x: [`${stroke}"2.2" stroke-linecap="round"`, '<path d="M6 6l12 12M18 6L6 18"/>'],
  };
  /* hopc-hinh is the page's own class for a picture: it sizes the picture and lets the button around it have its shape. */
  const svg = (name, cls) => `<svg class="hopc-hinh${cls ? ` ${cls}` : ''}" viewBox="0 0 24 24" width="16" height="16" ${SHAPES[name][0]} aria-hidden="true">${SHAPES[name][1]}</svg>`;

  /* A link that opens a new tab which cannot steer this one; plain text when the address is not a web address. */
  function link(url, inner, cls, more) {
    const good = safeUrl(url);
    return good ? `<a class="${cls || ''}" href="${esc(good)}" target="_blank" rel="noopener noreferrer"${more || ''}>${inner}</a>`
      : `<span>${inner}</span>`;
  }

  /* o: cls, arg, icon (HTML in front), html (HTML behind), label (for a button without words), disabled. */
  function button(act, words, o = {}) {
    const more = [`data-act="${act}"`, `data-key="${esc(act + (o.arg ?? ''))}"`];
    if (o.arg !== undefined) more.push(`data-arg="${esc(o.arg)}"`);
    if (o.label) more.push(`aria-label="${esc(o.label)}" title="${esc(o.label)}"`);
    if (o.disabled) more.push('disabled');
    return `<button type="button" class="${o.cls || 's-btn-ghost'}" ${more.join(' ')}>${o.icon || ''}${esc(words)}${o.html || ''}</button>`;
  }

  const toggle = (act, on, label, disabled) => `<button type="button" class="gh-sw" role="switch" aria-checked="${!!on}" data-act="${act}"
    data-key="${act}" aria-label="${esc(label)}"${disabled ? ' disabled' : ''}><span></span></button>`;

  /* warn stands out, dim explains, tell is the small line at the end of a row of buttons, busy has the turning ring. */
  const warn = (text, tag = 'p') => (text ? `<${tag} class="khoa-ghi" role="alert">${esc(text)}</${tag}>` : '');
  const dim = (text, tag = 'p') => (text ? `<${tag} class="khoa-phu">${esc(text)}</${tag}>` : '');
  const tell = (text) => (text ? `<span class="khoa-tin" role="status">${esc(text)}</span>` : '');
  const busy = (text) => `<div class="pg-loading" role="status">${esc(text)}</div>`;
  const none = (text) => `<p class="mdon-trong">${esc(text)}</p>`;
  const row = (...parts) => `<div class="khoa-phieu-lam1">${parts.join('')}</div>`;
  const cut = (text, max) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);

  const wantsLogin = (data) => !!(data && (data.auth_required || data.login_required || data.need_login));

  /* Always resolves: {ok, ...} of the server, or {ok: false, error, offline} in words a person understands. */
  async function api(method, path, params) {
    const query = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => { if (v !== undefined && v !== null) query.set(k, String(v)); });
    const text = query.toString();
    try {
      const reply = await app.fetch(method === 'GET' && text ? `${path}?${text}` : path, method === 'GET' ? {} : {
        method, body: text, headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
      let data = null;
      try { data = await reply.json(); } catch (_e) { /* a sign-in page or a proxy's error page */ }
      if (reply.status === 401 || wantsLogin(data)) return { ok: false, auth_required: true, error: t('gh.unknown_signed_out') };
      if (!data || typeof data !== 'object') return { ok: false, error: t('ngh.bad_answer') };
      if (!reply.ok && data.ok !== false) data.ok = false;
      if (data.ok === false && !data.error) data.error = t('ngh.bad_answer');
      return data;
    } catch (_e) {
      return { ok: false, offline: true, error: t('gh.err_net') };
    }
  }

  /* Replace the inside of el and put the keyboard back on the same control. */
  function paint(el, html) {
    if (!el) return;
    const active = doc() && doc().activeElement;
    const key = active && el.contains && el.contains(active) && active.dataset ? active.dataset.key : '';
    el.innerHTML = html;
    if (!key || !el.querySelectorAll) return;
    const again = [...el.querySelectorAll('[data-key]')].find((n) => n.dataset.key === key);
    if (again && again.focus) again.focus({ preventScroll: true });
  }

  /* One listener per frame. handlers[act](node, event); a control that is working or disabled does nothing. */
  function bind(el, handlers) {
    if (!el || el.nghBound) { if (el) el.nghBound = handlers; return; }
    el.nghBound = handlers;
    const run = (event) => {
      const node = event.target.closest && event.target.closest('[data-act]');
      const act = node && el.nghBound[node.dataset.act];
      if (!act || node.disabled || node.nghBusy) return;
      if (event.stopPropagation && !node.href) event.stopPropagation();
      const out = act(node, event);
      if (out && out.then) {
        node.nghBusy = true;
        out.finally(() => { node.nghBusy = false; });
      }
    };
    el.addEventListener('click', run);
    el.addEventListener('keydown', (event) => {
      const typed = event.target.dataset || {};
      if ((event.key === 'Enter' || event.key === ' ') && typed.act && event.target.tagName !== 'BUTTON' && !event.target.href) {
        event.preventDefault();
        run(event);
        return;
      }
      if (event.key === 'Enter' && typed.enter && !event.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        run({ target: el.querySelector(`[data-act="${typed.enter}"]`) || event.target });
      }
    });
  }

  /* A dialog of the page. show() opens it, and opens it anew under another title without ending the visit.
     alive() turns false when the person leaves; then onClose runs, once. o: cls, width, info, onClose. */
  function dialog(title, o = {}) {
    const before = doc() && doc().activeElement;
    const box = { open: true };
    let turn = 0;
    const gone = () => {
      if (!box.open) return;
      box.open = false;
      if (o.onClose) o.onClose();
      if (before && before.isConnected && before.focus) before.focus({ preventScroll: true });
    };
    box.show = (words, info) => {
      const mine = ++turn;
      if (box.body) app.closeModal();
      const shell = app.openModal({ title: words, info: info || '', width: o.width, onClose: () => { if (mine === turn) gone(); },
        body: `<div class="ngh-box ${o.cls || 'noi-phieu'}" tabindex="-1"></div>` });
      const old = box.body;
      box.body = shell && (shell.querySelector('.ngh-box') || shell);
      box.title = words;
      if (old && old.nghBound) bind(box.body, old.nghBound);
      if (box.body && box.body.focus) box.body.focus({ preventScroll: true });
    };
    box.alive = () => {
      if (box.open && box.body && box.body.isConnected === false) gone();
      return box.open;
    };
    box.close = () => { if (box.open) { app.closeModal(); gone(); } };
    box.show(title, o.info);
    return box;
  }

  /* Do job every ms while alive() holds; a hidden page waits. Returns stop. */
  function repeat(ms, alive, job) {
    let timer = 0, stopped = false;
    const next = () => { if (!stopped) timer = app.setTimeout(run, ms); };
    const run = async () => {
      if (stopped || !alive()) return;
      if (!doc() || !doc().hidden) await job();
      next();
    };
    next();
    return () => { stopped = true; app.clearTimeout(timer); };
  }

  /* Events of the page travel on window. */
  const emit = (name, detail) => { if (root.dispatchEvent && root.CustomEvent) root.dispatchEvent(new root.CustomEvent(name, { detail })); };
  const on = (name, job) => { if (root.addEventListener) root.addEventListener(name, job); };
  const off = (name, job) => { if (root.removeEventListener) root.removeEventListener(name, job); };

  Object.assign(NGH, { kit: { app, t, esc, safeUrl, svg, link, button, toggle, warn, dim, tell, busy, none, row, cut, api, wantsLogin, paint, bind, dialog,
    repeat, emit, on, off, BUSY_MS } });
  if (typeof module !== 'undefined') module.exports = NGH;
}(typeof window !== 'undefined' ? window : globalThis));
