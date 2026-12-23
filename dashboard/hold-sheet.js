/* What opens when a message is held: dark page, the message still bright in its place, six reactions
   near the finger, the things to do at the bottom. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const C = root.NaotaReactionCore || require('./reaction-core.js');

  // The strip: six cells of 46, 2 apart, 8 of padding at the ends, a border of 1. The CSS draws the same.
  const STRIP = { width: 304, height: 60, first: 9, step: 48 };
  const FINGER_PX = 28;
  const OVER_SHEET = 16;
  const OVER_EDGE = 12;
  const SHEET_GAP = 12;
  const RAISED_PX = 20; // how far the enlarged cell stands out above the strip
  const DONE_MS = 1400;

  const between = (v, lo, hi) => Math.max(lo, Math.min(v, Math.max(lo, hi)));

  /**
   * Pure placing. view {top, width, bottom} is the free screen without the safe areas and without the
   * bottom sheet, `sheet` tells whether there is one; bubble is a rectangle; finger a point.
   */
  function place(view, bubble, finger) {
    const E = K.EDGE;
    const strip = { width: STRIP.width, height: STRIP.height };
    strip.left = between(finger.x - strip.width / 2, E, view.width - E - strip.width);
    const lowest = view.bottom - (view.sheet ? OVER_SHEET : OVER_EDGE) - strip.height;
    const over = finger.y - FINGER_PX - strip.height;
    strip.top = over >= view.top + E ? Math.min(over, lowest) : between(finger.y + FINGER_PX, view.top + E, lowest);

    const room = Math.max(0, view.bottom - view.top - 2 * E);
    const height = bubble.bottom - bubble.top;
    const bright = { left: bubble.left, width: bubble.right - bubble.left, height: Math.min(height, room) };
    // A message that fits stays put, moving only as far as the sheet forces it to.
    bright.top = height <= room ? between(bubble.top, view.top + E, view.bottom - E - height) : view.top + E;
    bright.scroll = height <= room ? 0 : between(bright.top - bubble.top, 0, height - room);
    return { strip, bright };
  }

  /** Which of the six is under the finger, or -1. */
  function under(strip, x, y) {
    if (y < strip.top - RAISED_PX || y > strip.top + strip.height || x < strip.left || x > strip.left + strip.width) return -1;
    return between(Math.floor((x - strip.left - STRIP.first) / STRIP.step), 0, 5);
  }

  // What decides the height of a part. Taken for every part, not only the bubble: a line height read back is
  // in pixels and would pass to smaller text, and rules tied to the frame around the bubble do not reach the copy.
  // Longhands, because a browser may answer nothing for `font` or `border`.
  const HEIGHT_LOOKS = ['font-family', 'font-size', 'font-style', 'font-weight', 'font-stretch', 'font-variant', 'line-height', 'letter-spacing', 'word-spacing',
    'text-align', 'text-indent', 'text-transform', 'white-space', 'overflow-wrap', 'word-break', 'tab-size', 'vertical-align',
    'display', 'box-sizing', 'margin', 'padding', 'border-width', 'border-style', 'border-spacing', 'border-collapse', 'gap', 'min-height', 'max-height', 'max-width'];
  const SIZED = 'img, svg, video, audio, iframe, canvas, textarea'; // their size is their own, not that of the text
  const BUBBLE_LOOKS = ['background', 'color', 'border-color', 'border-radius', 'box-shadow'];
  const LINK_LOOKS = ['color', 'text-decoration'];
  function wear(el, was, names) {
    names.forEach((p) => { const v = was.getPropertyValue(p); if (v) el.style.setProperty(p, v); });
  }
  /** A copy for looking and selecting: same looks, no ids, links that go nowhere, controls seen but dead. */
  function copyOf(msg, bubble) {
    const copy = bubble.cloneNode(true);
    const parts = [copy].concat(Array.from(copy.querySelectorAll('*')));
    [bubble].concat(Array.from(bubble.querySelectorAll('*'))).forEach((el, i) => {
      const was = root.getComputedStyle(el);
      wear(parts[i], was, HEIGHT_LOOKS);
      if (!i) wear(copy, was, BUBBLE_LOOKS);
      else if (el.matches(SIZED)) wear(parts[i], was, ['width', 'height']);
    });
    copy.style.setProperty('margin', '0');
    copy.style.setProperty('max-width', 'none');
    copy.style.setProperty('box-sizing', 'border-box'); // it fills a box as wide as the bubble's outer edge
    copy.style.removeProperty('transform');
    copy.querySelectorAll('button, input, textarea, select, audio, video, iframe').forEach((el) => {
      el.setAttribute('inert', '');
      el.setAttribute('aria-hidden', 'true');
      el.removeAttribute('autoplay');
      if (el.tagName === 'IFRAME') ['src', 'srcdoc'].forEach((a) => el.removeAttribute(a)); // keeps its room, runs nothing
    });
    const links = bubble.querySelectorAll('a'); // without an address a link loses the browser's own link look
    copy.querySelectorAll('a').forEach((el, i) => {
      wear(el, root.getComputedStyle(links[i]), LINK_LOOKS);
    });
    parts.forEach((el) => {
      ['id', 'href', 'data-mid', 'tabindex', 'role'].forEach((a) => el.removeAttribute(a));
      if (el.hasAttribute('inert')) el.setAttribute('tabindex', '-1'); // for browsers that do not know inert
    });
    const shell = msg.cloneNode(false);
    Array.from(shell.attributes).forEach((a) => { if (a.name !== 'class') shell.removeAttribute(a.name); });
    shell.classList.add('nmsg-hold-shell');
    shell.append(copy);
    return shell;
  }

  let current = null;
  const close = () => { if (current) current.cancel(); };

  /**
   * o: {message, bubble, point, reactions: {value, pick(value, message, id)} or null,
   *     actions: [{icon, label, danger, done, run(message, id)}], find(id) -> message or null}.
   * Returns {track, release, cancel} for the finger still on the screen, or false when there is nothing to offer.
   */
  function open(o) {
    const actions = o.actions || [];
    if (!o.reactions && !actions.length) return false;
    close();
    const doc = root.document;
    const html = doc.documentElement;
    const b = K.bag();
    const mid = o.message.getAttribute('data-mid');
    const chosen = o.reactions ? C.valueOf(o.reactions.value) : '';

    const bright = K.make('div', 'nmsg-hold-bright', null, copyOf(o.message, o.bubble));
    const sheet = K.make('div', 'nmsg-hold-sheet');
    const picks = !o.reactions ? [] : C.list().map((r) => K.make('div', 'nmsg-hold-cell', null,
      K.label(K.make('button', 'nmsg-hold-pick', { 'aria-pressed': r.value === chosen ? 'true' : 'false', 'data-nmsg-value': r.value }, r.emoji), [r.key], 'aria-label'),
      K.label(K.make('span', 'nmsg-hold-name', { 'aria-hidden': 'true' }), [r.key], 'text')));
    const strip = o.reactions && K.make('div', 'nmsg-hold-strip', null, ...picks);
    const box = K.make('div', 'nmsg-hold', { role: 'dialog', 'aria-modal': 'true' }, K.make('div', 'nmsg-hold-dark'), bright, strip, actions.length ? sheet : null);
    K.label(box, ['nmsg.hold_title'], 'aria-label');

    function shut() {
      if (current !== session) return;
      current = null;
      b.dispose();
      box.remove();
      html.classList.remove('nmsg-locked');
      try { root.getSelection().removeAllRanges(); } catch (e) { /* nothing was selected */ }
    }
    /** The page may have redrawn the message meanwhile: go by its id, or leave quietly. */
    function act(run, done) {
      shut();
      let msg = o.message;
      if (!msg.isConnected) msg = mid && o.find ? K.safely(() => o.find(mid), null) : null;
      if (!msg) return;
      let res;
      try { res = run(msg, mid); } catch (e) { if (root.console) root.console.error(e); return; }
      Promise.resolve(res).then((ok) => { if (ok !== false && done) K.say(done, DONE_MS, true); }, (e) => { if (root.console) root.console.error(e); });
    }

    actions.forEach((a) => {
      const btn = K.make('button', 'nmsg-hold-act' + (a.danger ? ' is-danger' : ''), null, K.icon(a.icon), K.make('span', '', null, a.label));
      btn.addEventListener('click', () => act(a.run, a.done));
      sheet.append(btn);
    });
    const choose = (i) => act((m, id) => o.reactions.pick(C.list()[i].value, m, id));
    picks.forEach((cell, i) => cell.firstChild.addEventListener('click', () => choose(i)));

    // Measured before the page is locked, placed after the sheet has its real height.
    const at = o.bubble.getBoundingClientRect();
    doc.body.append(box);
    html.classList.add('nmsg-locked');
    const vv = root.visualViewport; // with the on-screen keyboard up, the free screen is smaller
    const top0 = vv ? vv.offsetTop : 0;
    const height = vv ? vv.height : root.innerHeight;
    box.style.setProperty('top', top0 + 'px');
    box.style.setProperty('height', height + 'px');
    const safe = root.getComputedStyle(box);
    const inset = (side) => parseFloat(safe.getPropertyValue('padding-' + side)) || 0;
    const view = {
      top: inset('top'),
      width: root.innerWidth,
      sheet: actions.length > 0,
      bottom: height - inset('bottom') - (actions.length ? sheet.offsetHeight + SHEET_GAP : 0),
    };
    const spots = place(view, { left: at.left, right: at.right, top: at.top - top0, bottom: at.bottom - top0 }, { x: o.point.x, y: o.point.y - top0 });
    const put = (el, r) => ['left', 'top', 'width'].forEach((k) => el.style.setProperty(k, r[k] + 'px'));
    put(bright, spots.bright);
    bright.style.setProperty('max-height', spots.bright.height + 'px');
    bright.style.setProperty('border-radius', root.getComputedStyle(o.bubble).getPropertyValue('border-radius'));
    bright.scrollTop = spots.bright.scroll;
    if (strip) put(strip, spots.strip);

    let over = -1;
    function mark(i) {
      if (i === over) return;
      over = i;
      strip.classList.toggle('is-picking', i >= 0);
      picks.forEach((cell, n) => cell.classList.toggle('is-over', n === i));
    }
    const session = {
      track(x, y) { if (strip) mark(under(spots.strip, x, y - top0)); },
      release(x, y) {
        const i = strip && x >= 0 ? under(spots.strip, x, y - top0) : -1;
        if (strip) mark(-1);
        if (i >= 0) { choose(i); return; }
        bright.classList.add('is-free'); // from now on the text in the bright copy can be selected
      },
      cancel: shut,
    };
    current = session;

    b.on(box.firstChild, 'click', shut);
    b.on(bright, 'click', (e) => {
      e.preventDefault();
      if (e.target.closest('[inert]')) e.stopImmediatePropagation();
    }, true);
    b.on(box, 'touchmove', (e) => {
      // Let the bright copy scroll when it can; everything else would move the chat underneath.
      if (!(bright.contains(e.target) && bright.scrollHeight > bright.clientHeight) && !sheet.contains(e.target)) e.preventDefault();
    }, { passive: false });
    b.on(doc, 'contextmenu', (e) => { if (!(bright.contains(e.target) && bright.classList.contains('is-free'))) e.preventDefault(); }, true);
    b.on(doc, 'visibilitychange', () => { if (doc.hidden) shut(); });
    b.on(root, 'pagehide orientationchange', shut);
    const width = root.innerWidth;
    b.on(root, 'resize', () => { if (root.innerWidth !== width) shut(); });
    b.add(K.pushEscape(() => { shut(); }));
    return session;
  }

  /** Settings for NaotaMessageGestures.attach: describe(element) gives what open() needs, or null. */
  const holder = (target, describe) => ({
    target,
    close,
    open(el, point) {
      const d = describe(el);
      return d ? open(Object.assign({ point }, d)) : false;
    },
  });

  const api = { open, close, holder, place, under };
  root.NaotaHoldSheet = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
