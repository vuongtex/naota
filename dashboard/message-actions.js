/* The row of buttons under a message, copying, folding long messages, drawing a quoted passage. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const T = root.NaotaMessageText || require('./message-text.js');

  const DAYS = ['nmsg.day.sun', 'nmsg.day.mon', 'nmsg.day.tue', 'nmsg.day.wed', 'nmsg.day.thu', 'nmsg.day.fri', 'nmsg.day.sat'];
  const ACTIONS = {
    rewind: { glyph: '↺', label: ['nmsg.rewind'] },
    quote: { icon: 'quote', label: ['nmsg.quote'] },
    copy: { glyph: '⧉', label: ['nmsg.copy'] },
    // The page flips the class `on` when it pins or speaks.
    pin: { icon: 'pin', label: { on: ['cact.unpin'], off: ['cact.pin'] } },
    speak: { icon: 'volume-2', label: { on: ['cact.stop_speak'], off: ['cact.speak'] } },
  };

  /** {time: "09:05", full: "Wednesday, ..."} for the viewer, or null when there is no usable time. */
  function timeWords(ts) {
    const c = T.clock(ts);
    return c && { time: c.time, full: K.wordsOf(fullTime(c)) };
  }
  const fullTime = (c) => ['nmsg.time_full', Object.assign({}, c, { weekday: [DAYS[c.weekday]] })];
  /** The time as it stands in the row, or null. */
  function timeTag(ts) {
    const c = T.clock(ts);
    return c && K.label(K.make('span', 'tin-gio', null, c.time), fullTime(c), 'title');
  }

  /** o: {mine, text, ts, pinned}. The page listens for clicks on [data-act]. */
  function actionRow(o) {
    const row = K.make('div', 'tin-lam');
    const when = timeTag(o.ts);
    if (when) row.append(when);
    let names = ['quote', 'copy', 'pin', 'speak'];
    if (o.mine) names = String(o.text || '').trim() ? ['rewind', 'quote', 'copy'] : ['copy'];
    for (const name of names) {
      const a = ACTIONS[name];
      const b = K.make('button', 'tin-lam1', { 'data-act': name }, a.icon ? K.icon(a.icon) : a.glyph);
      if (name === 'pin' && o.pinned) b.classList.add('on');
      row.append(K.label(b, a.label));
    }
    return row;
  }

  // ---- copy -------------------------------------------------------------------------
  function copyOldWay(text) {
    const doc = root.document;
    const had = doc.activeElement;
    const sel = root.getSelection && root.getSelection();
    const ranges = [];
    for (let i = 0; sel && i < sel.rangeCount; i++) ranges.push(sel.getRangeAt(i));
    const box = K.make('textarea', 'nmsg-copybox', { readonly: true, 'aria-hidden': 'true', tabindex: '-1' });
    box.value = text;
    // Everything outside an open dialog refuses focus.
    ((had && had.closest && had.closest('dialog, [aria-modal="true"]')) || doc.body).append(box);
    let ok = false;
    try {
      box.focus({ preventScroll: true });
      box.select();
      box.setSelectionRange(0, text.length);
      ok = !!doc.execCommand('copy');
    } catch (e) { ok = false; }
    box.remove();
    try {
      if (had && had !== doc.body && had.focus) had.focus({ preventScroll: true });
      if (ranges.length) { sel.removeAllRanges(); ranges.forEach((r) => sel.addRange(r)); }
    } catch (e) { /* the text is copied; only the old selection is gone */ }
    return ok;
  }

  /** Copies text; resolves true or false, never throws. Works on plain http too. */
  async function copy(text) {
    const value = text == null ? '' : String(text);
    if (!value) return false;
    try {
      await root.navigator.clipboard.writeText(value);
      return true;
    } catch (e) { /* no permission, or the page is not on https */ }
    try { return copyOldWay(value); } catch (e) { return false; }
  }

  // ---- selection ----------------------------------------------------------------------
  /** Text selected inside `el` only; '' when the selection leaves it. */
  function selectedText(el) {
    try {
      const sel = root.getSelection();
      if (!el || !sel || sel.isCollapsed || !sel.rangeCount) return '';
      for (let i = 0; i < sel.rangeCount; i++) {
        const r = sel.getRangeAt(i);
        if (!el.contains(r.startContainer)) return '';
        if (el.contains(r.endContainer)) continue;
        // A triple click ends the range at the very start of the next block, taking no text from it.
        const own = r.cloneRange();
        own.setEnd(el, el.childNodes.length);
        if (own.toString().trim() !== r.toString().trim()) return '';
      }
      return sel.toString().trim();
    } catch (e) { return ''; }
  }

  // ---- the owner's own words ---------------------------------------------------------------
  function quoteBlock(quote) {
    const el = K.make('div', 'na-uquote', { role: 'button', tabindex: '0', 'data-i18n-title': 'nmsg.go_source' }, quote);
    return K.label(el, ['nmsg.go_source'], 'title');
  }

  function foldButton(folded) {
    const b = K.make('button', 'gon2-them', { 'aria-expanded': folded ? 'false' : 'true' });
    return K.label(b, [folded ? 'nmsg.more' : 'nmsg.less'], 'text');
  }

  function setFolded(bubble, folded) {
    const text = bubble && bubble.querySelector('.utext');
    if (!text) return;
    text.classList.toggle('clamped', folded);
    const b = bubble.querySelector('.gon2-them');
    if (!b) return;
    b.setAttribute('aria-expanded', folded ? 'false' : 'true');
    K.label(b, [folded ? 'nmsg.more' : 'nmsg.less'], 'text');
  }

  /** What goes inside the owner's bubble: quote and words fold as one. `folded: false` keeps a long text open. */
  function userBody(text, o) {
    const { quote, rest } = T.splitQuote(text);
    const parts = K.group();
    const long = T.isLong(text);
    const folded = long && !(o && o.folded === false);
    parts.append(K.make('div', folded ? 'utext clamped' : 'utext', null, quote && quoteBlock(quote), rest));
    if (long) parts.append(foldButton(folded));
    return parts;
  }

  /** Folding a tall message can carry it out of sight; anything still partly visible stays where it is. */
  function keepInSight(bubble) {
    let box = bubble.parentNode;
    while (box && box.nodeType === 1 && !/auto|scroll/.test(root.getComputedStyle(box).overflowY)) box = box.parentNode;
    if (!box || box.nodeType !== 1 || !bubble.scrollIntoView) return;
    const view = box.getBoundingClientRect();
    const r = bubble.getBoundingClientRect();
    if (r.bottom <= view.top || r.top >= view.bottom) bubble.scrollIntoView({ block: 'nearest' });
  }

  /** Runs the fold buttons and follows the language inside `area` (default: whole page). Returns the undo. */
  function attach(area) {
    const scope = area || root.document;
    const b = K.bag();
    b.on(scope, 'click', (e) => {
      const btn = e.target.closest && e.target.closest('.gon2-them');
      const bubble = btn && btn.closest('.bubble, .doi-bubble');
      const text = bubble && bubble.querySelector('.utext');
      if (!text) return;
      const folded = !text.classList.contains('clamped');
      setFolded(bubble, folded);
      if (folded) keepInSight(bubble);
    });
    b.on(root, 'naota:i18n', () => K.relabel(scope));
    return b.dispose;
  }

  /** The same pieces as HTML strings, with or without a page. */
  const html = {};
  Object.entries({ timeTag, actionRow, quoteBlock, foldButton, userBody }).forEach(([name, draw]) => {
    html[name] = (...given) => K.html(() => draw(...given));
  });

  const api = { timeWords, timeTag, actionRow, copy, selectedText, quoteBlock, foldButton, setFolded, userBody, html, attach };
  root.NaotaMessageActions = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
