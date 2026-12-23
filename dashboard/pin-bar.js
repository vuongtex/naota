/* The look of the pinned-messages bar. Used by the chat with Naota (chat-pins.js) and by the
   customer inbox, which keeps its own list and handles the clicks itself. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const T = root.NaotaMessageText || require('./message-text.js');

  const KINDS = { image: 'image', file: 'paperclip', voice: 'mic' };
  const HOVER_TEXT = 600; // all the server sends

  const idOf = (pin) => String(pin.message_id);

  // The bar is asked to redraw every few seconds with the same pins; reading them once is enough.
  const reads = new WeakMap();
  function readPin(pin, state) {
    const known = reads.get(pin);
    if (known && known.text === pin.text && known.read === state.read) return known;
    const got = (state.read && K.safely(() => state.read(pin))) || {};
    const kind = KINDS[got.kind] ? got.kind : /voice|audio/i.test(pin.message_type || '') ? 'voice' : 'text';
    let words = got.text != null ? T.oneLine(got.text) : '';
    if (kind === 'text' && got.text == null) words = T.firstLine(pin.text, K.host.stripHidden);
    const made = { text: pin.text, read: state.read, kind, words };
    reads.set(pin, made);
    return made;
  }

  /** What a pin says after the speaker's name, as a label. */
  function wordsOf(r) {
    if (r.kind === 'image') return r.words ? ['nnav.image_with', { text: r.words }] : ['nnav.image'];
    if (r.kind === 'file') return r.words || ['nnav.file'];
    if (r.kind === 'voice') return r.words ? ['nnav.voice_with', { text: r.words }] : ['nnav.voice'];
    return r.words || ['nnav.no_words'];
  }
  const nameOf = (pin, state) => T.oneLine((state.nameOf && K.safely(() => state.nameOf(pin), '')) || '');

  function row(pin, state, i, inList) {
    const r = readPin(pin, state);
    const name = nameOf(pin, state);
    const said = wordsOf(r);
    const go = K.make('button', 'nnav-pin-go', { 'data-pin-go': idOf(pin) },
      K.icon('message-circle', 'nnav-pin-ic'),
      K.make('span', 'nnav-pin-body', null,
        K.label(K.make('span', 'nnav-pin-tag'), ['nnav.pin_tag'], 'text'),
        K.make('span', 'nnav-pin-line', null,
          name && name + ': ',
          KINDS[r.kind] && K.icon(KINDS[r.kind], 'nnav-pin-kind'),
          K.label(K.make('span'), said, 'text'))));
    const full = ['nnav.pin_go', { text: { join: ': ', of: [name, typeof said === 'string' ? T.clip(said, HOVER_TEXT) : said] } }];
    K.labels(go, { title: pin.gone ? ['pin.gone'] : full, 'aria-label': pin.gone ? { join: '. ', of: [full, ['pin.gone']] } : full });
    const open = state.menu != null && String(state.menu) === idOf(pin);
    const el = K.make('div', 'nnav-pin' + (pin.gone ? ' is-gone' : ''), null, go);
    if (i === 0 && !inList && state.pins.length > 1) {
      const more = K.make('button', 'ghim-them nnav-pin-more', { 'aria-expanded': state.open ? 'true' : 'false' },
        K.label(K.make('span'), ['nnav.pins_more', { n: state.pins.length - 1 }], 'text'), K.icon('chevron-down'));
      el.append(more);
    }
    el.append(K.label(K.make('button', 'nnav-pin-dots', {
      'data-pin-menu': idOf(pin), 'aria-haspopup': 'menu', 'aria-expanded': open ? 'true' : 'false',
    }, K.icon('ellipsis')), ['nnav.pin_menu'], 'aria-label'));
    return el;
  }

  function menu(pin, first) {
    const item = (act, key, danger) => K.label(K.make('button', 'ghim-mi nnav-pin-item' + (danger ? ' is-danger' : ''), {
      role: 'menuitem', 'data-pin-act': act, 'data-mid': idOf(pin),
    }), [key], 'text');
    return K.label(K.make('div', 'ghim-bang nnav-pin-menu', { role: 'menu' },
      first ? null : item('top', 'nnav.pin_top'), item('unpin', 'pin.unpin', true)), ['nnav.pin_menu'], 'aria-label');
  }

  /** Equal strings mean the screen would look the same. */
  function signature(state) {
    if (!state.pins.length) return '';
    return JSON.stringify([!!state.open, state.menu == null ? null : String(state.menu), K.word('nnav.pin_tag'), K.word('nnav.no_words'),
      state.pins.map((p) => { const r = readPin(p, state); return [idOf(p), r.kind, r.words, nameOf(p, state), !!p.gone]; })]);
  }

  /** The bar as an element, or null when there are no pins. state: {pins, open, menu, nameOf(pin), read(pin)}. */
  function render(state) {
    if (!state.pins.length) return null;
    const bar = K.label(K.make('div', 'nnav-pins', { role: 'region' }, row(state.pins[0], state, 0, false)), ['nnav.pins_title'], 'aria-label');
    if (state.open && state.pins.length > 1) {
      bar.append(K.make('div', 'nnav-pin-all', null,
        K.make('div', 'nnav-pin-head', null, K.label(K.make('span'), ['nnav.pins_count', { n: state.pins.length }], 'text'),
          K.make('button', 'ghim-less nnav-pin-less', { 'aria-expanded': 'true' }, K.label(K.make('span'), ['nnav.pins_less'], 'text'), K.icon('chevron-up'))),
        K.make('div', 'nnav-pin-list', null, ...state.pins.map((p, i) => row(p, state, i, true)))));
    }
    const at = state.pins.findIndex((p) => state.menu != null && idOf(p) === String(state.menu));
    if (at >= 0) bar.append(menu(state.pins[at], at === 0));
    return bar;
  }

  /** The bar as an HTML string, to be drawn together with the chat around it; update() then takes it over. */
  const html = (state) => K.html(() => {
    const bar = render(state);
    if (bar) bar.setAttribute('data-nnav-sig', signature(state));
    return bar;
  });

  const OVERLAP = 2; // the menu covers this much of its row
  /** The menu hangs outside the scrolling list, so the last row cannot cut it. */
  function placeMenu(bar, limit) {
    const box = bar.querySelector('.ghim-bang');
    if (!box) return;
    const dots = Array.from(bar.querySelectorAll('[data-pin-menu][aria-expanded="true"]')).pop();
    const b = bar.getBoundingClientRect();
    const r = dots.closest('.nnav-pin').getBoundingClientRect();
    const zero = b.top + (bar.clientTop || 0);
    const h = box.getBoundingClientRect().height;
    const floor = Math.min(limit ? limit.getBoundingClientRect().bottom : Infinity, root.innerHeight || Infinity);
    const under = r.bottom - OVERLAP;
    box.style.setProperty('top', (under + h > floor ? Math.max(0, r.top + OVERLAP - h - zero) : under - zero) + 'px');
  }

  /** The visible copy of a button: with the list open the same pin is there twice. */
  function lastOf(bar, attr, value) {
    return Array.from(bar.querySelectorAll('[' + attr + ']')).filter((el) => el.getAttribute(attr) === value).pop() || null;
  }

  let byKeys = true; // how the last button of a bar was pressed
  /** A click made by Enter or Space counts no presses; one made by a mouse or a finger does. */
  const listen = (bar) => bar.addEventListener('click', (e) => { byKeys = !(e.detail > 0); }, true);

  const drawn = new WeakMap();
  /**
   * Draw `state` into `holder`. Does nothing and returns false when nothing changed. The keyboard
   * follows: into the menu when it was opened by keys, back to the button it came from when something closes.
   * Pass `limit` when a box other than the window cuts the menu.
   */
  function update(holder, state, limit) {
    let was = drawn.get(holder) || { sig: '', bar: null, open: false, menu: null };
    const sig = signature(state);
    const now = { sig, bar: null, open: !!state.open, menu: state.menu == null ? null : String(state.menu) };
    const given = holder.querySelector('.nnav-pins[data-nnav-sig]');
    if (given && given !== was.bar) { // drawn by the page from html()
      if (was.bar) was.bar.remove();
      listen(given);
      was = Object.assign({}, was, { bar: given, sig: given.getAttribute('data-nnav-sig') });
      if (sig === was.sig) {
        now.bar = given;
        drawn.set(holder, now);
        placeMenu(given, limit);
        return false;
      }
    }
    const here = was.bar ? was.bar.parentNode === holder : true;
    if (sig === was.sig && here) return false;
    const active = root.document.activeElement;
    const held = was.bar && active && was.bar.contains(active) ? active : null;
    const list = was.bar && was.bar.querySelector('.nnav-pin-list');
    const scrolled = list ? list.scrollTop : 0;
    const bar = render(state);
    if (was.bar) was.bar.remove();
    if (bar) { listen(bar); holder.prepend(bar); }
    now.bar = bar;
    drawn.set(holder, now);
    if (!bar) return true;
    const newList = bar.querySelector('.nnav-pin-list');
    if (newList) newList.scrollTop = scrolled;
    placeMenu(bar, limit);
    if (held) {
      let to = null;
      if (now.menu && now.menu !== was.menu) to = byKeys ? bar.querySelector('.ghim-mi') : lastOf(bar, 'data-pin-menu', now.menu);
      else if (was.menu && !now.menu && held.closest('.ghim-bang, [data-pin-menu]')) to = lastOf(bar, 'data-pin-menu', was.menu);
      else if (now.open && !was.open) to = bar.querySelector('.ghim-less');
      else {
        for (const a of ['data-pin-act', 'data-pin-menu', 'data-pin-go']) {
          if (!to && held.hasAttribute(a)) to = lastOf(bar, a, held.getAttribute(a));
        }
        if (!to && held.classList.contains('ghim-less')) to = bar.querySelector('.ghim-less');
      }
      to = to || bar.querySelector('.ghim-them') || bar.querySelector('[data-pin-go]');
      to.focus({ preventScroll: true });
    }
    return true;
  }

  /** Arrow keys inside an open menu. */
  function menuKeys(e) {
    const box = e.target.closest && e.target.closest('.nnav-pin-menu');
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!box || !step) return;
    e.preventDefault();
    const items = Array.from(box.querySelectorAll('.ghim-mi'));
    items[(items.indexOf(e.target) + step + items.length) % items.length].focus();
  }

  const api = { signature, render, html, update, menuKeys };
  root.NaotaPinBar = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
