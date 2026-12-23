// Shared ground of the inbox side panels and the channel account dialogs:
// escaping, small HTML builders, a DOM patcher that leaves unchanged nodes alone, teardown helpers.
(function (root) {
  'use strict';

  const ENT = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (s) => String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, (c) => ENT[c]);

  // Only web addresses and paths of this app. Browsers drop control characters inside a scheme, so do we.
  function safeUrl(u) {
    // eslint-disable-next-line no-control-regex
    const s = String(u || '').replace(/[\u0000-\u0020]+/g, '');
    if (!s || /^[/\\]{2}/.test(s)) return '';
    if (/^https?:\/\//i.test(s)) return String(u).trim();
    return /^[a-z][a-z0-9+.-]*:/i.test(s) ? '' : String(u).trim();
  }

  const isComposing = (e) => !!(e.isComposing || e.keyCode === 229);
  const isEnter = (e) => e.key === 'Enter' && !isComposing(e);
  const same = (a, b) => String(a) === String(b);

  // ---- patching ----
  // Every node we build remembers the source it came from. A node whose source did not change is
  // left as it is, so what other code did to it (a blinking face, an opened hint) survives.
  // Form controls always follow the source: whoever builds the HTML owns their values.
  const sourceOf = new WeakMap();
  const builds = new WeakMap();
  const STATE_CLASS = /^(on|off|ok|err|wait|sent|is-.*)$/;

  function identity(n) {
    if (n.nodeType !== 1) return '#' + n.nodeType;
    const key = n.getAttribute('data-key') || n.id;
    const cls = key || (n.getAttribute('class') || '').split(/\s+/).filter((c) => c && !STATE_CLASS.test(c)).join('.');
    return n.nodeName + (key ? '#' : '.') + cls;
  }

  function remember(live, src) {
    sourceOf.set(live, src);
    let a = live.firstChild;
    let b = src.firstChild;
    while (a && b) { remember(a, b); a = a.nextSibling; b = b.nextSibling; }
  }

  function setValue(el, value) {
    if (el.value === value) return;
    let at = null;
    if (el.ownerDocument.activeElement === el) {
      try { at = [el.selectionStart, el.selectionEnd]; } catch (_) { at = null; }
    }
    el.value = value;
    if (at && at[0] !== null && at[0] !== undefined && el.setSelectionRange) {
      try { el.setSelectionRange(Math.min(at[0], value.length), Math.min(at[1], value.length)); } catch (_) { /* email, number */ }
    }
  }

  function syncControl(live, src) {
    const tag = live.nodeName;
    if (tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT' && tag !== 'BUTTON') return;
    const off = src.hasAttribute('disabled');
    if (live.disabled !== off) live.disabled = off;
    if (tag === 'BUTTON') return;
    if (tag === 'INPUT') {
      const type = src.getAttribute('type');
      if (type === 'file') return;
      if (type === 'checkbox' || type === 'radio') {
        const on = src.hasAttribute('checked');
        if (live.checked !== on) live.checked = on;
        return;
      }
      setValue(live, src.getAttribute('value') || '');
    } else if (tag === 'TEXTAREA') setValue(live, src.value);
    else if (live.value !== src.value) live.value = src.value;
  }

  function syncDeep(live, src) {
    if (live.nodeType !== 1 || src.hasAttribute('data-own')) return;
    syncControl(live, src);
    const a = live.querySelectorAll('input,textarea,select,button');
    const b = src.querySelectorAll('input,textarea,select,button');
    if (a.length === b.length) for (let i = 0; i < a.length; i++) syncControl(a[i], b[i]);
  }

  function patchNode(live, src) {
    const old = sourceOf.get(live);
    sourceOf.set(live, src);
    if (live.nodeType !== 1) {
      if (live.data !== src.data) live.data = src.data;
      return;
    }
    if (old.isEqualNode(src)) { syncDeep(live, src); return; }
    for (const a of [...src.attributes]) {
      if (old.getAttribute(a.name) !== a.value) live.setAttribute(a.name, a.value);
    }
    for (const a of [...old.attributes]) if (!src.hasAttribute(a.name)) live.removeAttribute(a.name);
    if (!src.hasAttribute('data-own')) patchKids(live, src, null);
    syncControl(live, src);
  }

  function patchKids(parent, src, head) {
    const kids = [...parent.childNodes];
    const pool = kids.slice(head ? kids.indexOf(head) + 1 : 0);
    const want = [...src.childNodes];
    const got = want.map((w) => {
      const id = identity(w);
      const i = pool.findIndex((n) => sourceOf.has(n) && identity(sourceOf.get(n)) === id);
      return i < 0 ? null : pool.splice(i, 1)[0];
    });
    // Drop first, place after: a kept node is then never moved, and moving would lose the caret.
    for (const n of pool) if (n.parentNode === parent) parent.removeChild(n);
    let at = head ? head.nextSibling : parent.firstChild;
    want.forEach((w, i) => {
      let n = got[i];
      if (n && n.parentNode === parent) patchNode(n, w);
      else { n = parent.ownerDocument.importNode(w, true); remember(n, w); }
      if (n === at) at = at.nextSibling;
      else parent.insertBefore(n, at);
    });
  }

  // Make the content of `el` (or what follows `head` in it) look like `html`.
  // `data-own` on an element says: its inside belongs to someone else.
  function patch(el, html, head) {
    let b = builds.get(el);
    if (!b || b.html !== html) {
      const tpl = el.ownerDocument.createElement('template');
      tpl.innerHTML = html;
      b = { html, content: tpl.content };
      builds.set(el, b);
    }
    patchKids(el, b.content, head || null);
  }

  // A redraw may blur a field, whose handler asks for a redraw: run them one after the other.
  // A control that was focused and got locked while working takes the focus back once unlocked.
  function painter(getRoot, draw) {
    let busy = false;
    let again = false;
    let lost = null;
    return function paint() {
      const el = getRoot();
      if (!el) return;
      if (busy) { again = true; return; }
      const doc = el.ownerDocument;
      const act = doc.activeElement;
      if (act && act !== doc.body && el.contains(act)) lost = act;
      busy = true;
      try {
        do { again = false; draw(el); } while (again);
      } finally { busy = false; }
      if (!lost) return;
      const now = doc.activeElement;
      const free = !now || now === doc.body;
      if (!lost.isConnected || (!free && now !== lost)) lost = null;
      else if (!lost.disabled) { if (free) lost.focus(); lost = null; }
    };
  }

  function focusEnd(el) {
    if (!el) return;
    el.focus();
    try { el.setSelectionRange(el.value.length, el.value.length); } catch (_) { const v = el.value; el.value = ''; el.value = v; }
  }

  // ---- lifetime ----
  function scope() {
    const undo = new Set();
    const add = (f) => { undo.add(f); return () => { if (undo.delete(f)) f(); }; };
    return {
      on(target, type, fn, opts) {
        if (!target) return () => {};
        target.addEventListener(type, fn, opts);
        return add(() => target.removeEventListener(type, fn, opts));
      },
      every(ms, fn) { const h = setInterval(fn, ms); return add(() => clearInterval(h)); },
      after(ms, fn) {
        let off = null;
        const h = setTimeout(() => { undo.delete(clear); fn(); }, ms);
        const clear = () => clearTimeout(h);
        off = add(clear);
        return off;
      },
      add,
      dispose() { for (const f of [...undo]) f(); undo.clear(); },
    };
  }

  // One run at a time per name; a second press while it runs does nothing.
  function gate() {
    const names = new Set();
    return {
      has: (name) => names.has(name),
      async run(name, fn) {
        if (names.has(name)) return undefined;
        names.add(name);
        try { return await fn(); } finally { names.delete(name); }
      },
    };
  }

  // ---- helpers bound to the ports handed in ----
  function create(ports) {
    const t = ports.t;
    const T = (key, params) => esc(t(key, params));
    // The robot picture is banned from the inbox.
    const ic = (name, cls) => ports.icon(name === 'bot' ? 'headset' : name, cls) || '';
    const cache = new Map();
    const cached = (key, make) => {
      if (!cache.has(key)) cache.set(key, make());
      return cache.get(key);
    };
    const k = {
      t, T, ic, esc, cached,
      spin: () => ic('loader', 'ic-spin'),
      // Kept per place: a fresh id on every redraw would close the hint the owner is reading.
      info(place, text) { return cached('i|' + place + '|' + text, () => ports.info(text)); },
      // Icon only when `text` is missing: the label then goes to both title and aria-label.
      btn(cls, o) {
        const words = o.text === undefined ? '' : (o.span ? `<span>${esc(o.text)}</span>` : esc(o.text));
        const pic = o.busy ? k.spin() : (o.icon ? ic(o.icon) : '');
        const name = o.label ? ` title="${esc(o.title || o.label)}" aria-label="${esc(o.label)}"` : (o.title ? ` title="${esc(o.title)}"` : '');
        return `<button type="button" class="${cls}"${name}${o.attrs ? ' ' + o.attrs : ''}${o.off ? ' disabled' : ''}>`
          + pic + (pic && words ? ' ' : '') + words + '</button>';
      },
      // An api failure carries a readable sentence. The browser's own wording never gets out.
      why(e) {
        const own = e && e.message && !(e instanceof TypeError) && e.name !== 'AbortError' && e.name !== 'NetworkError';
        return own ? String(e.message) : t('cb.loi_ma', { ma: (e && (e.status || e.code)) || '?' });
      },
      time: (seconds) => ports.timeShort(seconds),
      toast: (text, o) => ports.toast(text, o),
      ask: async (text) => !!(await ports.confirm(text)),
      copy: async (text) => { try { return !!(await ports.copy(text)); } catch (_) { return false; } },
      post: (path, form) => ports.api(path, { method: 'POST', form: form || {} }),
      emit(doc, type, detail) {
        const E = (doc.defaultView && doc.defaultView.CustomEvent) || root.CustomEvent;
        doc.dispatchEvent(new E(type, { detail }));
      },
      isPublic: (conv) => !!(conv && ports.isPublic && ports.isPublic(conv)),
    };
    return k;
  }

  const convPath = (id, rest) => '/conversations/' + encodeURIComponent(id) + rest;

  const api = {
    esc, safeUrl, isComposing, isEnter, same, patch, painter, focusEnd, scope, gate, create, convPath,
  };
  root.InboxKit = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
