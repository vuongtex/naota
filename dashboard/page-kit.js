// Shared by the Settings, Security, API token and Update pages: templates that
// escape by themselves, redraw that keeps what is being typed, one request
// helper, copying. Load it before the other files of the group.
(function () {
  'use strict';

  class Safe { constructor(text) { this.text = text; } toString() { return this.text; } }
  const CODES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => CODES[c]);
  const piece = value => value instanceof Safe ? value.text
    : Array.isArray(value) ? value.map(piece).join('')
      : value === false || value == null ? '' : esc(value);
  // Every value is escaped unless this template (or raw) made it.
  const html = (strings, ...values) =>
    new Safe(strings.reduce((out, text, i) => out + piece(values[i - 1]) + text));
  const raw = text => new Safe(String(text ?? ''));

  const t = (key, vars) => (window.t ? window.t(key, vars) : key);
  const ic = (name, options) => raw((window.ic && window.ic(name, options)) || '');
  const mark = {
    ok: () => ic('circle-check', { cls: 'hinh-on' }),
    warn: () => ic('triangle-alert', { cls: 'ic-warn' }),
    busy: () => ic('loader', { cls: 'ic-spin' }),
  };
  const cmd = text => html`<code class="kp-cmd">${text}</code>`; // on its own line
  const code = text => html`<code class="kp-code">${text}</code>`; // inside a sentence
  const loading = () => html`<div class="pg-loading pg-page">${t('common.loading')}</div>`;

  // The (i) button and its folded text; without NaotaInfo the text stays open.
  const markup = made => raw(made && made.outerHTML ? made.outerHTML : made);
  const info = {
    btn: () => (window.NaotaInfo ? markup(window.NaotaInfo.btn(t('info.more'))) : ''),
    body: text => (window.NaotaInfo ? markup(window.NaotaInfo.body(piece(text)))
      : html`<div class="theg-phu">${text}</div>`),
    pair: text => (window.NaotaInfo ? markup(window.NaotaInfo.pair(piece(text), t('info.more')))
      : html`<div class="theg-phu">${text}</div>`),
  };

  // ---- views

  const views = new Set();
  let listening = false;
  const nameOf = el => ['data-do', 'data-id', 'data-change', 'data-keep', 'href']
    .map(a => el.getAttribute(a) || '').join('|');

  // Replace the content but keep typed text, the keyboard's place and folds.
  function put(root, content) {
    const active = document.activeElement;
    const held = active && active !== root && root.contains(active) ? nameOf(active) : '';
    const range = held && active.matches('input') ? [active.selectionStart, active.selectionEnd] : null;
    const typed = new Map([...root.querySelectorAll('[data-keep]')].map(el => [el.dataset.keep, el.value]));
    root.innerHTML = content;
    for (const el of root.querySelectorAll('[data-keep]')) {
      if (typed.has(el.dataset.keep)) el.value = typed.get(el.dataset.keep);
    }
    if (held) focusNamed(root, held, range);
  }
  function focusNamed(root, name, range) {
    const el = [...root.querySelectorAll('button,input,select,a')].find(x => nameOf(x) === name);
    if (!el) return;
    el.focus({ preventScroll: true });
    try { if (range) el.setSelectionRange(range[0], range[1]); } catch { /* not a text box */ }
  }

  // A piece of page: draw(view) gives its HTML, actions answer data-do buttons,
  // data-change boxes and Enter inside data-enter. It redraws on a new language.
  function view(host, className, draw, actions = {}, isCurrent) {
    const root = document.createElement('div');
    root.className = className;
    root.setAttribute('data-view', '');
    host.replaceChildren(root);
    const busy = new Set(), notes = {};
    let shown = null, copied = '';
    const mine = el => el && el.closest('[data-view]') === root;
    const showBusy = () => {
      for (const el of root.querySelectorAll('[data-do]')) {
        const on = busy.has(`${el.dataset.do}/${el.dataset.id || ''}`);
        if (on && !el.disabled) { el.disabled = true; el.setAttribute('aria-busy', 'true'); }
        else if (!on && el.getAttribute('aria-busy')) { el.disabled = false; el.removeAttribute('aria-busy'); }
      }
    };
    const noteBody = name => html`${notes[name] || ''}`;
    const api = {
      root,
      alive: () => root.isConnected && (!isCurrent || Boolean(isCurrent())),
      draw() {
        const next = piece(draw(api));
        if (next !== shown) put(root, next); // unchanged: leave it, and screen readers, in peace
        shown = next;
        showBusy();
      },
      // A live region: filled in place, so a screen reader hears the change.
      note: (name, className = '') => html`<div class="kp-note ${className}" role="status" data-note="${name}">${noteBody(name)}</div>`,
      // kind: 'ok' and 'bad' start with their mark, 'busy' (still working) has none.
      say(name, text, kind = 'ok') {
        shown = null;
        notes[name] = text ? html`<span class="${kind === 'bad' ? 'kp-bad' : ''}">${
          kind === 'busy' ? '' : html`${kind === 'bad' ? mark.warn() : mark.ok()} `}${text}</span>` : '';
        const spot = root.querySelector(`[data-note="${name}"]`);
        if (spot) spot.innerHTML = piece(noteBody(name));
      },
      // A button whose own words tell how copying went; readers hear it from
      // the unseen live region. Changed in place: a redraw would lose the selection.
      copyButton: label => html`<button type="button" class="gcard-btn" data-do="copy">${copied ? t(copied) : label}</button>
        <span class="kp-heard" role="status" data-heard>${copied && t(copied)}</span>`,
      async copy(text, el) {
        copied = await copy(text, el) ? 'cs.ac_copied' : 'cs.ac_copy_manual';
        shown = null;
        for (const spot of root.querySelectorAll('[data-do="copy"],[data-heard]')) spot.textContent = t(copied);
      },
      newCopy() { copied = ''; shown = null; }, // something else is offered now
      // One run at a time per button: a second Enter or click does nothing.
      async act(name, el) {
        const lock = `${name}/${(el && el.dataset.id) || ''}`;
        if (busy.has(lock) || !actions[name]) return;
        const held = root.contains(document.activeElement) ? nameOf(document.activeElement) : '';
        busy.add(lock);
        showBusy();
        try { await actions[name](el, api); } finally {
          busy.delete(lock);
          showBusy();
          if (held && document.activeElement === document.body) focusNamed(root, held);
        }
      },
    };
    root.addEventListener('click', ev => {
      const el = ev.target.closest('[data-do]');
      if (!mine(el) || el.disabled) return;
      if (ev.detail > 1 && !el.hasAttribute('data-fast')) return; // the second half of a double click
      api.act(el.dataset.do, el);
    });
    root.addEventListener('change', ev => {
      const el = ev.target.closest('[data-change]');
      // Not locked: a box can change again while the last choice is being saved.
      if (mine(el) && actions[el.dataset.change]) actions[el.dataset.change](el, api);
    });
    root.addEventListener('submit', ev => ev.preventDefault());
    root.addEventListener('keydown', ev => {
      if (ev.key !== 'Enter' || !ev.target.matches('input') || !mine(ev.target)) return;
      ev.preventDefault();
      const box = ev.target.closest('[data-enter]');
      // While an input method is composing, Enter belongs to it (229 on Safari).
      if (box && !ev.isComposing && ev.keyCode !== 229 && !ev.repeat) api.act(box.dataset.enter);
    });
    if (!listening) {
      listening = true;
      window.addEventListener('naota:i18n', () => {
        for (const v of [...views]) if (v.root.isConnected) v.draw(); else views.delete(v);
      });
    }
    for (const v of [...views]) if (!v.root.isConnected) views.delete(v);
    views.add(api);
    api.draw();
    return api;
  }

  // ---- server

  // GET, or POST when fields are given. Never throws: {ok, status, data, offline}.
  async function call(url, fields, wait) {
    const stop = wait && window.AbortController ? new AbortController() : null;
    const timer = stop && setTimeout(() => stop.abort(), wait);
    try {
      const reply = await window.fetch(url, {
        cache: 'no-store', credentials: 'same-origin',
        ...(fields ? { method: 'POST', body: new URLSearchParams(fields) } : {}),
        ...(stop ? { signal: stop.signal } : {}),
      });
      let data = null;
      try { data = await reply.json(); } catch { /* a proxy's own page, not ours */ }
      const known = data !== null && typeof data === 'object';
      return { ok: reply.ok && known && data.ok !== false, status: reply.status, data: known ? data : {}, offline: false };
    } catch {
      return { ok: false, status: 0, data: {}, offline: true };
    } finally {
      if (timer) clearTimeout(timer);
    }
  }
  // Why it failed, in words for people: no network, the server's words, or ours.
  const why = (reply, fallback) => (reply.offline ? t('cs.ch_net_err')
    : typeof reply.data.error === 'string' && reply.data.error ? reply.data.error : fallback);

  const ask = async (deps, text) => Boolean(await (deps && deps.confirm ? deps.confirm(text) : window.confirm(text)));

  // True only when it was copied; otherwise selects the text for the reader.
  async function copy(text, el) {
    try {
      await window.navigator.clipboard.writeText(text);
      return true;
    } catch {
      try {
        const range = document.createRange();
        range.selectNodeContents(el);
        const picked = window.getSelection();
        picked.removeAllRanges();
        picked.addRange(range);
      } catch { /* the reader can still select by hand */ }
      return false;
    }
  }

  window.NaotaPageKit = { html, raw, esc, t, ic, mark, cmd, code, loading, info, view, call, why, ask };
})();
