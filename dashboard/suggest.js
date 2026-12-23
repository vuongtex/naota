/* Next-message suggestions: faint text inside a chat field, taken with one key.
 * The top half is pure (runs in Node); the bottom half needs a browser window. */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.NaotaSuggest = api;
})(typeof window !== 'undefined' ? window : null, function (W) {
  'use strict';

  const MAX_MESSAGES = 6;      // the server reads no more
  const MAX_DRAFT = 200;       // the server reads no more of a draft
  const MIN_DRAFT = 2;         // see quyet-dinh.md
  const TAIL = { user: 500, assistant: 1800 }; // the server reads no more of a message
  const DEFAULT_WAIT_MS = 450; // the faster pace the server reports today
  const DEFAULT_MAX = 5;       // the lower count the server reports today

  // ---------- pure part ----------

  // One letter with its loose marks (or loose Hangul parts).
  const LETTER = /.[\p{M}\u1160-\u11FF]*/gsu;

  function letters(text) {
    return String(text == null ? '' : text).match(LETTER) || [];
  }

  // Lower case, no diacritics on Latin letters. NFD splits an accented letter
  // into base + marks; only "d with stroke" has no decomposition. In other
  // scripts a mark makes a different letter, so it stays.
  function fold(text) {
    return String(text == null ? '' : text).toLowerCase().normalize('NFD')
      .replace(/(\p{Script=Latin})\p{M}+/gu, '$1').replace(/\u0111/g, 'd');
  }

  // Where in `sentence` the part matching `typed` ends, or -1 when `typed`
  // is not its beginning. Compares letter by letter so the cut always
  // falls after a whole letter together with its marks.
  function prefixEnd(typed, sentence) {
    const want = letters(typed);
    const have = letters(sentence);
    if (want.length > have.length) return -1;
    let end = 0;
    for (let i = 0; i < want.length; i++) {
      if (want[i] !== have[i] && fold(want[i]) !== fold(have[i])) return -1;
      end += have[i].length;
    }
    return end;
  }

  // The faint part: what is left of `sentence` after `typed`.
  function restAfter(typed, sentence) {
    const at = prefixEnd(typed, sentence);
    return at < 0 ? '' : String(sentence).slice(at);
  }

  // One word for the right arrow: leading blanks plus the next word.
  function nextWord(rest) {
    const m = /^\s*\S+/.exec(String(rest || ''));
    return m ? m[0] : String(rest || '');
  }

  // 'all', 'word' or '' for a key press. Any modifier keeps the key's own meaning.
  function keyAction(k) {
    if (!k || !k.rest || k.composing) return '';
    if (k.ctrlKey || k.shiftKey || k.altKey || k.metaKey) return '';
    if (k.key === 'Tab') return 'all';
    if (k.key === 'ArrowRight' && k.atEnd) return 'word';
    return '';
  }

  // What a reader sees: hidden blocks go before the cut, or they would use up
  // the room of the real words.
  function visible(text) {
    return text.replace(/<!--[\s\S]*?-->/g, ' ').replace(/\s+/g, ' ').trim();
  }

  // The end of a long message is what the owner answers to. Counted in whole
  // characters; one takes at most two units, hence the cheap first slice.
  function tailOf(text, max) {
    return text.length <= max ? text : Array.from(text.slice(-2 * max)).slice(-max).join('');
  }

  function buildContext(messages) {
    const out = [];
    for (const m of Array.isArray(messages) ? messages : []) {
      const text = m && typeof m.text === 'string' ? visible(m.text) : '';
      if (!text) continue;
      const role = m.role === 'user' || m.role === 'owner' ? 'user' : 'assistant';
      out.push({ role: role, text: tailOf(text, TAIL[role]) });
    }
    return out.slice(-MAX_MESSAGES);
  }

  // The whole sentence a draft answer stands for. `full` wins when it starts
  // with the draft, so taking it gives the accented spelling.
  function completionFrom(draft, res) {
    const text = res && typeof res.text === 'string' ? res.text : '';
    if (!text) return '';
    const full = typeof res.full === 'string' ? res.full : '';
    return full && prefixEnd(draft, full) >= 0 ? full : draft + text;
  }

  function normalizeLive(live) {
    if (!live || typeof live !== 'object') return null;
    const wait = Number(live.wait_ms);
    const max = Number(live.max);
    return {
      wait: wait > 0 ? wait : DEFAULT_WAIT_MS,
      max: live.max != null && max >= 0 ? Math.floor(max) : DEFAULT_MAX,
    };
  }

  // May the server be asked to complete this draft now?
  function shouldAsk(s) {
    if (!s.enabled || !s.live || !s.hasContext) return false;
    if (s.composing || s.quiet || s.disabled) return false;
    const v = s.value;
    if (s.selStart !== v.length || s.selEnd !== v.length) return false;
    if (v.indexOf('\n') >= 0 || v.length > MAX_DRAFT) return false;
    if (v.trim().length < MIN_DRAFT) return false;
    return !s.offered && !s.asked && s.count < s.live.max;
  }

  const pure = {
    fold, prefixEnd, restAfter, nextWord, keyAction, buildContext,
    completionFrom, normalizeLive, shouldAsk,
    limits: { MAX_MESSAGES, MAX_DRAFT, MIN_DRAFT, TAIL, DEFAULT_WAIT_MS, DEFAULT_MAX },
  };
  if (!W || !W.document) return pure;

  // ---------- browser part ----------

  // The two drawings, exactly as customers know them.
  const drawing = (size, stroke, d) => '<svg viewBox="0 0 24 24" width="' + size +
    '" height="' + size + '" fill="none" stroke="currentColor" stroke-width="' + stroke +
    '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
    '<path d="' + d + '"/></svg>';
  const CHEVRON = drawing(14, 3.2, 'M9 5l7 7-7 7');
  const MENU_ICON = drawing(16, 2, 'M4 12h12M12 6l6 6-6 6M20 5v14');
  // What makes the faint text wrap exactly like the field's own text.
  const MIRRORED = ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'fontVariant',
    'lineHeight', 'letterSpacing', 'wordSpacing', 'textTransform', 'textAlign',
    'textIndent', 'tabSize', 'direction',
    'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft'];

  // One state for the whole page: every field shares the switch and the pace.
  const page = { enabled: true, live: null, loaded: null, fields: [] };

  function tr(key) {
    try {
      const text = W.t(key);
      return typeof text === 'string' ? text : '';
    } catch (e) {
      return '';
    }
  }

  function call(body, signal) {
    const init = body ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    } : {};
    if (signal) init.signal = signal;
    return Promise.resolve().then(() => W.fetch('/chat/suggest', init)).then((r) => {
      if (!r.ok) throw new Error('suggest ' + r.status);
      return r.json();
    });
  }

  function apply(on) {
    page.enabled = on;
    if (!on) page.fields.slice().forEach((f) => f.drop());
  }

  // Every answer may carry the switch and the pace; no `live` key keeps the pace.
  function learn(res) {
    if (!res || typeof res !== 'object') return;
    if ('live' in res) page.live = normalizeLive(res.live);
    if (res.off || res.enabled === false) apply(false);
  }

  function load() {
    if (!page.loaded) page.loaded = call(null).then(learn, () => {});
    return page.loaded;
  }

  function isEnabled() {
    return page.enabled;
  }

  // Resolves true once the server has stored the switch; the state only
  // changes then.
  function setEnabled(on) {
    on = !!on;
    const body = 'section=chat&data=' +
      encodeURIComponent(JSON.stringify({ suggest_next: on }));
    return Promise.resolve().then(() => W.fetch('/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: body,
    })).then((r) => {
      if (!r.ok) return false;
      apply(on);
      return true;
    }, () => false);
  }

  function attach(opts) {
    opts = opts || {};
    const st = {
      field: null, layer: null, typed: null, head: null, last: null, take: null,
      ro: null, mo: null,
      ctx: null, reply: '', done: '', asked: new Set(), count: 0,
      gen: 0, flying: null, late: false, timer: 0,
      grown: null, phOn: false, phSet: '', phOrig: '',
    };

    // An option is a value or a function giving the value now.
    function ask(name) {
      try {
        return typeof opts[name] === 'function' ? opts[name]() : opts[name];
      } catch (e) {
        return undefined;
      }
    }

    // ----- which sentence is on offer -----

    function sentences() {
      return [st.done, st.reply].filter(Boolean); // the newest completion first
    }

    function offer() {
      const f = st.field;
      if (!page.enabled || !f || f.disabled) return null;
      // An empty field only ever offers the reply suggestion: a completion
      // belongs to a draft, and that draft has just been deleted.
      for (const s of f.value === '' ? [st.reply] : sentences()) {
        const at = prefixEnd(f.value, s);
        if (at >= 0 && at < s.length) return { s: s, at: at };
      }
      return null;
    }

    // ----- drawing -----

    function label() {
      const text = tr('sug.use');
      st.take.title = text;
      st.take.setAttribute('aria-label', text);
    }

    function build() {
      const f = st.field;
      const parent = f.parentNode;
      const make = (tag, cls, silent) => {
        const el = W.document.createElement(tag);
        el.className = cls;
        if (silent) el.setAttribute('aria-hidden', 'true');
        return el;
      };
      const layer = make('div', 'nsg-layer');
      const tail = make('span', 'nsg-tail');
      st.typed = make('span', 'nsg-typed', true);
      st.head = make('span', 'nsg-rest', true);
      st.last = make('span', 'nsg-rest', true);
      st.take = make('button', 'nsg-take');
      st.take.type = 'button';
      st.take.tabIndex = -1; // Tab takes the suggestion, it must not land here
      st.take.innerHTML = CHEVRON;
      label();
      // Keeping the press from moving focus keeps the phone keyboard open.
      const hold = (e) => e.preventDefault();
      st.take.addEventListener('pointerdown', hold);
      st.take.addEventListener('mousedown', hold);
      st.take.addEventListener('click', (e) => {
        e.preventDefault();
        accept('all');
      });
      tail.appendChild(st.last);
      tail.appendChild(st.take);
      layer.appendChild(st.typed);
      layer.appendChild(st.head);
      layer.appendChild(tail);
      if (W.getComputedStyle(parent).position === 'static') {
        parent.style.position = 'relative';
      }
      parent.insertBefore(layer, f.nextSibling);
      st.layer = layer;
      restyle();
    }

    function restyle() {
      const cs = W.getComputedStyle(st.field);
      for (const name of MIRRORED) st.layer.style[name] = cs[name];
    }

    // Lend the field's placeholder to the suggestion (that is what a screen
    // reader announces), or give it back with an empty text.
    function placeholder(text) {
      const f = st.field;
      if (st.phOn && f.placeholder !== st.phSet) st.phOrig = f.placeholder; // page changed it
      if (!text) {
        if (!st.phOn) return;
        f.placeholder = st.phOrig;
        f.classList.remove('nsg-on');
        st.phOn = false;
        return;
      }
      if (!st.phOn) {
        st.phOrig = f.placeholder;
        st.phOn = true;
        f.classList.add('nsg-on');
      }
      f.placeholder = st.phSet = text;
    }

    // Make the field taller by what is missing, up to the page's limit.
    function raise(missing) {
      const f = st.field;
      if (!(missing > 0)) return false;
      const cs = W.getComputedStyle(f);
      const now = parseFloat(cs.height) || f.offsetHeight;
      let cap = Number(ask('maxHeight'));
      if (!(cap > 0)) cap = parseFloat(cs.maxHeight);
      const want = cap > 0 ? Math.min(now + missing, cap) : now + missing;
      if (want <= now) return false;
      f.style.height = want + 'px';
      return true;
    }

    // Give back the height only while it is still the one set here and the
    // text is the one it was set for. With other text, the page may have
    // chosen this very height for it, so it is never lowered.
    function ungrow() {
      const f = st.field;
      const g = st.grown;
      st.grown = null;
      if (!g || f.style.height !== g.set) return;
      const same = f.value === g.value;
      const wrapsAlike = f.clientWidth === g.width;
      if (same) f.style.height = g.prev;
      if (f.value && !(same && wrapsAlike)) raise(f.scrollHeight - f.clientHeight);
    }

    function fit() {
      const f = st.field;
      const box = st.layer.style;
      box.left = (f.offsetLeft + f.clientLeft) + 'px';
      box.top = (f.offsetTop + f.clientTop) + 'px';
      box.width = f.clientWidth + 'px';
      box.height = f.clientHeight + 'px';
    }

    function place() {
      const f = st.field;
      fit();
      // The arrow's hit area reaches past its line; only the text may count.
      st.layer.classList.add('nsg-measure');
      const missing = st.layer.scrollHeight - f.clientHeight;
      st.layer.classList.remove('nsg-measure');
      const prev = f.style.height;
      if (raise(missing)) {
        st.grown = { prev: prev, set: f.style.height, value: f.value, width: f.clientWidth };
        fit();
      }
      st.layer.scrollTop = f.scrollTop;
    }

    function clear() {
      if (!st.field) return;
      placeholder('');
      ungrow();
      if (st.layer) st.layer.hidden = true;
    }

    function draw() {
      const f = st.field;
      if (!f) return;
      const o = offer();
      if (!o || !f.parentNode) {
        clear();
        return;
      }
      if (!st.layer) build();
      const rest = o.s.slice(o.at);
      // The last word travels with the arrow so the arrow never wraps alone.
      const cut = rest.search(/\S+\s*$/);
      st.typed.textContent = f.value;
      st.head.textContent = cut > 0 ? rest.slice(0, cut) : '';
      st.last.textContent = cut > 0 ? rest.slice(cut) : rest;
      st.layer.hidden = false;
      ungrow(); // before the placeholder is lent, so only real text is measured
      placeholder(f.value === '' ? o.s : '');
      place();
    }

    // ----- binding to the field the page has right now -----

    function onInput() {
      changed();
    }

    function onComposed() {
      bind();
      draw();
      plan(true); // the page's own "composing" flag may not have dropped yet
    }

    function onScroll() {
      if (st.layer && !st.layer.hidden) st.layer.scrollTop = st.field.scrollTop;
    }

    function unbind() {
      const f = st.field;
      if (!f) return;
      clear();
      f.removeEventListener('input', onInput);
      f.removeEventListener('compositionend', onComposed);
      f.removeEventListener('scroll', onScroll);
      if (st.ro) st.ro.disconnect();
      if (st.mo) st.mo.disconnect();
      if (st.layer && st.layer.parentNode) st.layer.parentNode.removeChild(st.layer);
      st.ro = st.mo = st.layer = st.take = st.field = null;
    }

    function bind() {
      const f = ask('field') || null;
      if (f === st.field) return f;
      unbind();
      st.field = f;
      if (!f) return null;
      f.addEventListener('input', onInput);
      f.addEventListener('compositionend', onComposed);
      f.addEventListener('scroll', onScroll);
      const parent = f.parentNode;
      // The faint text follows the field when anything else moves or resizes it.
      if (W.ResizeObserver) {
        st.ro = new W.ResizeObserver(refresh);
        st.ro.observe(f);
        if (parent) st.ro.observe(parent);
      }
      if (W.MutationObserver) {
        st.mo = new W.MutationObserver(refresh);
        st.mo.observe(f, { attributes: true, attributeFilter: ['disabled'] });
        if (parent) st.mo.observe(parent, { childList: true });
      }
      return f;
    }

    function refresh() {
      bind();
      if (st.layer) restyle();
      draw();
    }

    function language() {
      bind();
      const f = st.field;
      if (st.take) label();
      if (f && st.phOn) {
        const key = f.getAttribute('data-i18n-ph');
        const text = key ? tr(key) : '';
        if (text && text !== key) st.phOrig = text;
      }
      draw();
    }

    // ----- asking the server -----

    // One request at a time for this field. A discarded request still
    // teaches the page (switch, pace) but its answer is dropped.
    function post(body) {
      const gen = st.gen;
      const ctl = W.AbortController ? new W.AbortController() : null;
      st.flying = ctl || true;
      return call(body, ctl && ctl.signal).then((res) => res, () => null).then((res) => {
        learn(res);
        if (gen !== st.gen) return null;
        st.flying = null;
        return res;
      });
    }

    function canAsk(skipComposing) {
      const f = st.field;
      if (!f) return false;
      const v = f.value;
      return shouldAsk({
        enabled: page.enabled, live: page.live, hasContext: !!st.ctx,
        composing: !skipComposing && !!ask('composing'),
        quiet: !!ask('quiet'), disabled: !!f.disabled,
        value: v, selStart: f.selectionStart, selEnd: f.selectionEnd,
        offered: !!offer(),
        asked: st.asked.has(v), count: st.count,
      });
    }

    // The suggestion the owner is not following; none when the draft is a
    // whole suggestion, because then it was followed to its end.
    function hintFor(draft) {
      const said = draft.trimEnd();
      const followed = sentences().some((s) => prefixEnd(said, s) === s.length);
      return followed ? '' : st.done || st.reply;
    }

    function send(draft) {
      st.count += 1;
      st.asked.add(draft);
      post({ context: st.ctx, draft: draft, hint: hintFor(draft) }).then((res) => {
        if (res && res.busy) { // the server did not take it: not counted
          st.count -= 1;
          st.asked.delete(draft);
        } else if (res) {
          const sentence = completionFrom(draft, res);
          if (sentence) {
            st.done = sentence;
            draw();
          }
        }
        settle();
      });
    }

    // A pause that ended while a request was in flight is served afterwards.
    function settle() {
      if (!st.late || st.flying) return;
      st.late = false;
      if (canAsk(false)) send(st.field.value);
    }

    function fire() {
      st.timer = 0;
      if (!canAsk(false)) return;
      if (st.flying) {
        st.late = true;
        return;
      }
      send(st.field.value);
    }

    // The only timer: one shot, armed by a change that is worth a question.
    function plan(skipComposing) {
      W.clearTimeout(st.timer);
      st.timer = 0;
      st.late = false;
      if (canAsk(skipComposing)) st.timer = W.setTimeout(fire, page.live.wait);
    }

    // ----- what the page calls -----

    function changed() {
      bind();
      draw();
      plan(false);
    }

    function drop() {
      st.gen += 1;
      if (st.flying && st.flying.abort) {
        try { st.flying.abort(); } catch (e) { /* the generation guard is enough */ }
      }
      st.flying = null;
      st.late = false;
      W.clearTimeout(st.timer);
      st.timer = 0;
      st.ctx = null;
      st.reply = '';
      st.done = '';
      st.asked.clear();
      st.count = 0;
      bind();
      draw();
    }

    function suggest(messages) {
      drop();
      load();
      const ctx = buildContext(messages);
      const last = ctx[ctx.length - 1];
      if (!page.enabled || !last || last.role !== 'assistant') return Promise.resolve('');
      st.ctx = ctx;
      return post({ context: ctx }).then((res) => {
        const text = res && !res.busy && typeof res.text === 'string' ? res.text.trim() : '';
        if (text) {
          st.reply = text;
          draw();
        }
        settle();
        return text;
      });
    }

    function accept(mode) {
      const f = bind();
      const o = offer();
      if (!o) return false;
      const rest = o.s.slice(o.at);
      const text = mode === 'word' ? o.s.slice(0, o.at) + nextWord(rest) : o.s;
      f.value = text;
      try {
        f.focus();
        f.setSelectionRange(text.length, text.length);
      } catch (e) { /* a field that cannot take a caret still gets the text */ }
      // Same signal as typing, so the page resizes the field and others hear it.
      try {
        f.dispatchEvent(new W.Event('input', { bubbles: true }));
      } catch (e) {
        changed();
      }
      return true;
    }

    // True when the key was used here; the page must then skip its own handling.
    function handleKey(e) {
      const f = bind();
      const o = offer();
      if (!e || !o) return false;
      const end = f.value.length;
      const mode = keyAction({
        key: e.key, ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey,
        metaKey: e.metaKey, rest: o.s.slice(o.at),
        composing: !!e.isComposing || e.keyCode === 229 || !!ask('composing'),
        atEnd: f.selectionStart === end && f.selectionEnd === end,
      });
      if (!mode) return false;
      if (e.preventDefault) e.preventDefault();
      accept(mode);
      return true;
    }

    function pending() {
      bind();
      const o = offer();
      return o ? o.s.slice(o.at) : '';
    }

    const inner = { drop: drop, refresh: refresh, language: language };

    function detach() {
      drop();
      unbind();
      const at = page.fields.indexOf(inner);
      if (at >= 0) page.fields.splice(at, 1);
    }

    page.fields.push(inner);
    load();
    bind();
    return {
      suggest: suggest,
      discard: drop,
      handleKey: handleKey,
      fieldChanged: changed,
      redraw: refresh,
      current: () => st.reply,
      pending: pending,
      detach: detach,
    };
  }

  // ----- page-wide wiring -----

  let inMenu = false;

  function registerMenu() {
    const menu = W.NaotaComposerMenu;
    if (inMenu || !menu || typeof menu.register !== 'function') return;
    try {
      menu.register({
        id: 'suggest-next',
        order: 90,
        label: 'sug.menu',
        icon: MENU_ICON,
        hint: () => tr(page.enabled ? 'sug.on' : 'sug.off'),
        run: () => setEnabled(!page.enabled),
      });
      inMenu = true;
    } catch (e) { /* no menu line; suggestions still work */ }
  }

  const each = (name) => () => page.fields.slice().forEach((f) => f[name]());
  W.addEventListener('resize', each('refresh'));
  W.addEventListener('naota:i18n', each('language'));
  registerMenu();
  // The composer menu may load after this file.
  W.addEventListener('DOMContentLoaded', registerMenu);
  W.addEventListener('load', registerMenu);

  return Object.assign({ attach: attach, isEnabled: isEnabled, setEnabled: setEnabled }, pure);
});
