/* Tools shared by the chat parts: elements, labels that follow the language, one Escape order,
   floating panels, paging back through old messages, scrolling to a place. */
(function (root) {
  'use strict';

  const TOAST_MS = 4000;
  const TALL_SHARE = 0.6;
  const EDGE = 8;
  const BUSY_STEP_MS = 100;
  const BUSY_STEPS = 200;

  // ---- what the page hands in ---------------------------------------------------
  const host = {
    chatId: () => null,
    hasOlder: () => false,
    loadingOlder: () => false,
    loadOlder: null,
    setPinMark: () => {},
    assistantName: () => '',
    stripHidden: null,
    brain: () => '',
    saveRecords: () => {},
    say: null,
    stopFollowing: () => {},
  };
  const onConnect = new Set();
  /** Hand in any of the above, at any time. */
  function connect(parts) {
    for (const k of Object.keys(parts || {})) if (parts[k] !== undefined) host[k] = parts[k];
    onConnect.forEach((fn) => fn());
  }

  function safely(fn, fallback) {
    try { return fn(); } catch (e) {
      if (root.console) root.console.error(e);
      return fallback;
    }
  }

  const word = (key, vars) => (typeof root.t === 'function' ? root.t(key, vars) : key);
  const later = (fn, ms) => root.setTimeout(fn, ms);
  const wait = (ms) => new Promise((done) => { later(done, ms); });
  const media = (query) => {
    try { return !!root.matchMedia(query).matches; } catch (e) { return false; }
  };
  const calm = () => media('(prefers-reduced-motion: reduce)');

  /** Listeners and leftovers of one attachment, all undone by dispose(). */
  function bag() {
    const undo = [];
    return {
      on(target, types, fn, opts) {
        if (!target || !target.addEventListener) return;
        types.split(' ').forEach((type) => {
          target.addEventListener(type, fn, opts);
          undo.push(() => target.removeEventListener(type, fn, opts));
        });
      },
      add(fn) { undo.push(fn); },
      dispose() { while (undo.length) safely(undo.pop()); },
    };
  }

  // ---- elements, or the same thing on paper --------------------------------------------
  const ENTITY = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const escape = (text) => String(text).replace(/[&<>"']/g, (c) => ENTITY[c]);
  let onPaper = false;
  /** Stands in for an element while a string is being made; only what the drawing code uses. */
  class Paper {
    constructor(tag) {
      this.tag = tag;
      this.attrs = new Map();
      this.kids = [];
      this.classList = {
        contains: (c) => this.className.split(' ').includes(c),
        add: (c) => { if (!this.classList.contains(c)) this.className = (this.className + ' ' + c).trim(); },
      };
    }
    get className() { return this.attrs.get('class') || ''; }
    set className(v) { this.attrs.set('class', v); }
    set textContent(v) { this.kids = [v]; }
    set innerHTML(v) { this.kids = [{ toString: () => v }]; } // icons only, never a person's words
    setAttribute(k, v) { this.attrs.set(k, v); }
    append(...kids) { this.kids.push(...kids); }
    replaceChildren(...kids) { this.kids = kids; }
    toString() {
      const inside = this.kids.map((k) => (typeof k === 'object' ? String(k) : escape(k))).join('');
      if (!this.tag) return inside;
      return '<' + this.tag + Array.from(this.attrs, ([k, v]) => ' ' + k + '="' + escape(v) + '"').join('') + '>' + inside + '</' + this.tag + '>';
    }
  }
  /** Run drawing code without a page and get safe HTML: one drawing for both ways of building a chat. */
  function html(draw) {
    const was = onPaper;
    onPaper = true;
    try {
      const made = draw();
      return made == null ? '' : String(made);
    } finally { onPaper = was; }
  }
  /** Several elements without a parent. */
  const group = () => (onPaper ? new Paper('') : root.document.createDocumentFragment());

  /** Strings always become text nodes, so nothing a person typed can turn into markup. */
  function make(tag, cls, attrs, ...children) {
    const el = onPaper ? new Paper(tag) : root.document.createElement(tag);
    if (cls) el.className = cls;
    if (tag === 'button') el.setAttribute('type', 'button');
    for (const k of Object.keys(attrs || {})) {
      if (attrs[k] != null && attrs[k] !== false) el.setAttribute(k, attrs[k] === true ? '' : String(attrs[k]));
    }
    children.forEach((c) => { if (c != null && c !== '') el.append(c); });
    return el;
  }

  function icon(name, cls) {
    const el = make('span', cls || '', { 'aria-hidden': 'true' });
    const drawn = typeof root.ic === 'function' ? safely(() => root.ic(name)) : '';
    if (drawn && typeof drawn === 'object') { if (onPaper) el.innerHTML = drawn.outerHTML; else el.append(drawn); }
    else if (drawn) el.innerHTML = drawn;
    return el;
  }

  /**
   * A label as plain data, so it can travel inside an attribute: finished words, [key, vars] whose
   * vars may be labels too, {join, of: [labels]}, or {on, off} chosen by the element's class `on`.
   */
  function wordsOf(spec, el) {
    if (Array.isArray(spec)) {
      const vars = {};
      for (const k of Object.keys(spec[1] || {})) vars[k] = wordsOf(spec[1][k], el);
      return word(spec[0], vars);
    }
    if (spec && spec.of) return spec.of.map((s) => wordsOf(s, el)).filter(Boolean).join(spec.join);
    if (spec && typeof spec === 'object') return wordsOf(el.classList.contains('on') ? spec.on : spec.off, el);
    return spec == null ? '' : String(spec);
  }
  /** `map` is {text or an attribute's name: label}. The element keeps it, and relabel() reads it back. */
  function labels(el, map) {
    el.setAttribute('data-nmsg-word', JSON.stringify(map));
    for (const where of Object.keys(map)) {
      const said = wordsOf(map[where], el);
      if (where === 'text') el.textContent = said;
      else el.setAttribute(where, said);
    }
    return el;
  }
  /** One label for several places; title and aria-label when none is named. */
  function label(el, spec, ...where) {
    const map = {};
    (where.length ? where : ['title', 'aria-label']).forEach((w) => { map[w] = spec; });
    return labels(el, map);
  }
  function relabel(scope) {
    if (!scope) return;
    scope.querySelectorAll('[data-nmsg-word]').forEach((el) => safely(() => labels(el, JSON.parse(el.getAttribute('data-nmsg-word')))));
  }

  let toastEl = null;
  /** `short` keeps the plain look; other lines may wrap. */
  function say(text, ms, short) {
    if (!text) return;
    const stay = ms || TOAST_MS;
    if (host.say) { safely(() => host.say(text, stay)); return; }
    if (toastEl) toastEl.remove();
    const el = make('div', short ? 'mdon-bao2' : 'mdon-bao2 nmsg-note', { role: 'status' }, text);
    toastEl = el;
    root.document.body.append(el);
    later(() => { el.remove(); if (toastEl === el) toastEl = null; }, stay);
  }

  // ---- Escape: whatever opened last closes first, and the page never hears it -------
  const layers = [];
  function onEscape(e) {
    if (e.key !== 'Escape' || e.isComposing) return;
    // A layer whose element the page has redrawn away answers false: the key goes to the next one.
    while (layers.length) {
      if (layers[layers.length - 1]() === false) continue;
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
  }
  function pushEscape(close) {
    if (!layers.length) root.addEventListener('keydown', onEscape, true);
    layers.push(close);
    return () => {
      const i = layers.lastIndexOf(close);
      if (i < 0) return;
      layers.splice(i, 1);
      if (!layers.length) root.removeEventListener('keydown', onEscape, true);
    };
  }

  // ---- floating panels: hover, keyboard, tap ------------------------------------------
  /** Keep `panel` inside `bounds` (a scroll box); it flips below when the top is short. */
  function fit(panel, anchor, bounds) {
    panel.classList.remove('is-below');
    panel.style.setProperty('--nmsg-shift', '0px');
    const box = bounds.getBoundingClientRect();
    let r = panel.getBoundingClientRect();
    if (r.top < box.top && box.bottom - anchor.getBoundingClientRect().bottom > r.bottom - r.top) panel.classList.add('is-below');
    r = panel.getBoundingClientRect();
    let dx = Math.min(0, box.right - EDGE - r.right);
    if (r.left + dx < box.left + EDGE) dx = box.left + EDGE - r.left;
    panel.style.setProperty('--nmsg-shift', Math.round(dx) + 'px');
  }

  let openPop = null;
  /**
   * One listener set for many [host > trigger + panel] groups inside `scope`.
   * o: host, trigger, panel (selectors); click(host) returns 'toggle' or 'close';
   *    blocked(host), onOpen(host, panel), key(host): the same name for a host the page has redrawn;
   *    openMs, closeMs, fadeMs: how long the mouse waits, and how long leaving takes to fade.
   */
  function pops(scope, o) {
    const b = bag();
    let timer = 0;
    let timerHost = null;
    let muted = null; // a host just clicked or escaped stays shut until the pointer or focus leaves
    let fading = null;
    const nameOf = (h) => (o.key && o.key(h)) || h;
    const hostOf = (node) => (node && node.closest ? node.closest(o.host) : null);
    const clear = () => { root.clearTimeout(timer); timer = 0; timerHost = null; };
    const isOpen = (h) => !!openPop && openPop.host === h;
    const inside = (h, e) => !!e.relatedTarget && h.contains(e.relatedTarget);

    function endFade(keep) {
      if (!fading) return;
      const { panel, timer: t } = fading;
      fading = null;
      root.clearTimeout(t);
      panel.classList.remove('nmsg-fading');
      if (panel !== keep) panel.hidden = true;
    }
    function close(h, softly) {
      if (timerHost === h) clear();
      if (!isOpen(h)) return;
      const was = openPop;
      openPop = null;
      was.undo();
      if (!softly || !o.fadeMs || calm()) { was.panel.hidden = true; return; }
      endFade();
      was.panel.classList.add('nmsg-fading');
      fading = { panel: was.panel, timer: later(endFade, o.fadeMs) };
    }
    function open(h, why) {
      clear();
      const panel = h.querySelector(o.panel);
      const trigger = h.querySelector(o.trigger);
      if (!panel || !trigger || isOpen(h) || (o.blocked && o.blocked(h))) return;
      if (openPop) openPop.close();
      endFade(panel);
      const outside = (e) => { if (!h.contains(e.target)) close(h); };
      const dropEscape = pushEscape(() => {
        const held = h.contains(root.document.activeElement);
        muted = nameOf(h);
        close(h);
        if (!h.isConnected) return false;
        if (held) trigger.focus({ preventScroll: true }); // opened by the mouse: leave the typing box alone
        return true;
      });
      openPop = {
        host: h,
        panel,
        scope,
        why,
        close: () => close(h),
        undo() {
          root.document.removeEventListener('pointerdown', outside, true);
          dropEscape();
          h.classList.remove('is-open');
          trigger.setAttribute('aria-expanded', 'false');
        },
      };
      root.document.addEventListener('pointerdown', outside, true);
      panel.hidden = false;
      h.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
      if (o.onOpen) o.onOpen(h, panel);
    }
    const closeAll = () => { clear(); if (openPop && openPop.scope === scope) openPop.close(); };

    // Moves count as well: after the page redraws under a resting mouse there may be no "over".
    b.on(scope, 'pointerover pointermove', (e) => {
      const h = hostOf(e.target);
      if (muted && e.type === 'pointerover' && (!h || muted !== nameOf(h))) muted = null;
      if (!h || e.pointerType === 'touch') return;
      if (isOpen(h)) { clear(); return; }
      if (timerHost === h || e.buttons || (muted && muted === nameOf(h))) return;
      clear();
      if (!o.openMs) { open(h, 'hover'); return; }
      timerHost = h;
      timer = later(() => open(h, 'hover'), o.openMs);
    });
    b.on(scope, 'pointerout', (e) => {
      const h = hostOf(e.target);
      if (!h || e.pointerType === 'touch' || inside(h, e)) return;
      if (muted === nameOf(h)) muted = null;
      if (timerHost === h) clear();
      if (!isOpen(h) || openPop.why !== 'hover') return;
      timerHost = h;
      timer = later(() => close(h, true), o.closeMs);
    });
    b.on(scope, 'focusin', (e) => {
      const h = hostOf(e.target);
      if (!h || muted === nameOf(h) || !e.target.matches(o.trigger) || !e.target.matches(':focus-visible')) return;
      open(h, 'focus');
    });
    b.on(scope, 'focusout', (e) => {
      const h = hostOf(e.target);
      if (!h || inside(h, e)) return;
      if (muted === nameOf(h)) muted = null;
      if (isOpen(h) && openPop.why === 'focus') close(h);
    });
    b.on(scope, 'click', (e) => {
      const h = hostOf(e.target);
      if (!h || !e.target.closest(o.trigger)) return;
      const act = o.click ? o.click(h, e) : 'toggle';
      if (act === 'toggle' && !isOpen(h)) { open(h, 'click'); return; }
      if (act === 'toggle' && openPop.why !== 'click') { openPop.why = 'click'; return; }
      muted = nameOf(h);
      close(h);
    });
    b.add(() => { closeAll(); endFade(); });
    return {
      open,
      close,
      closeAll,
      isOpen,
      /** Close after a choice made inside, keeping the keyboard on the trigger. */
      done(h) {
        const trigger = h.querySelector(o.trigger);
        const held = h.contains(root.document.activeElement);
        muted = nameOf(h);
        close(h);
        if (held && trigger) trigger.focus({ preventScroll: true });
      },
      dispose: b.dispose,
    };
  }

  // ---- places in the scroll box --------------------------------------------------------
  function scrollTo(box, top, smooth) {
    // The main chat follows new messages by itself; it must let go before we take it elsewhere.
    if (box.getAttribute('id') === 'chatArea') safely(host.stopFollowing);
    const y = Math.max(0, Math.min(top, box.scrollHeight - box.clientHeight));
    if (box.scrollTo) box.scrollTo({ top: y, behavior: smooth && !calm() ? 'smooth' : 'auto' });
    else box.scrollTop = y;
  }
  /** Bring a rectangle to the middle; a tall one shows from its start, `room` below the top edge. */
  function reveal(box, rect, room) {
    const top = rect.top - box.getBoundingClientRect().top + box.scrollTop;
    const height = rect.bottom - rect.top;
    scrollTo(box, height > box.clientHeight * TALL_SHARE ? top - room : top - (box.clientHeight - height) / 2, true);
  }
  const flashing = new WeakMap();
  function flash(el, cls, ms) {
    root.clearTimeout(flashing.get(el));
    el.classList.remove(cls);
    void el.offsetWidth; // restarts the animation when the same message is hit again
    el.classList.add(cls);
    flashing.set(el, later(() => { el.classList.remove(cls); flashing.delete(el); }, ms));
  }

  // ---- old messages ----------------------------------------------------------------------
  const loading = new Map();
  function loadOnce(load) {
    if (!loading.has(load)) {
      loading.set(load, Promise.resolve().then(load).finally(() => loading.delete(load)));
    }
    return loading.get(load);
  }
  /**
   * Look with find(); while it finds nothing, load one more page of old messages.
   * o: {find, limit, alive} and, for a page with its own loader, {load, more}.
   * Resolves {hit} or {why: 'end' | 'failed' | 'limit' | 'stopped'}.
   */
  async function pageBack(o) {
    const own = 'load' in o;
    const load = own ? o.load : host.loadOlder;
    const more = own ? o.more || (() => true) : host.hasOlder;
    const busy = own ? () => false : host.loadingOlder;
    const alive = o.alive || (() => true);
    const stop = (why) => ({ why: alive() ? why : 'stopped' });
    for (let page = 0; ; page++) {
      if (loading.has(load)) await loading.get(load).catch(() => {});
      for (let i = 0; i < BUSY_STEPS && alive() && safely(busy, false); i++) await wait(BUSY_STEP_MS);
      if (!alive()) return { why: 'stopped' };
      const hit = o.find();
      if (hit) return { hit };
      if (!load || !safely(more, false)) return { why: 'end' };
      if (page >= o.limit) return { why: 'limit' };
      try {
        if (await loadOnce(load) === false) {
          const last = alive() && o.find();
          return last ? { hit: last } : stop('end');
        }
      } catch (e) { return stop('failed'); }
    }
  }

  /** One JSON call. Never throws: {status, ok, data}, status 0 when the network failed. */
  async function call(url, body) {
    try {
      const opts = body === undefined ? {} : {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      };
      const res = await root.fetch(url, opts);
      let data = null;
      try { data = await res.json(); } catch (e) { /* a proxy page, not our answer */ }
      return { status: res.status, ok: res.status >= 200 && res.status < 300, data };
    } catch (e) { return { status: 0, ok: false, data: null }; }
  }

  /** Why a call failed: the server's own words, or its code. */
  function reasonOf(res) {
    const said = res.data && typeof res.data.error === 'string' && res.data.error.trim();
    return said || String(res.status);
  }

  const api = {
    reasonOf, EDGE, host, connect, onConnect, safely, word, later, media, calm, bag, make, group, html, icon, wordsOf, label, labels, relabel, say,
    pushEscape, pops, fit, scrollTo, reveal, flash, pageBack, call,
  };
  root.NaotaChatKit = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
