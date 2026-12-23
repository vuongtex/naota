/* Holding a message and swiping it left, on touch screens. A mouse never gets here:
   dragging with a mouse selects text. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');

  const HOLD_MS = 350;
  const MOVE_PX = 10;
  const SWIPE_PX = 12;
  const FIRE_PX = 60;
  const LIMIT_PX = 90;
  const GHOST_MS = 400;
  const BACK_MS = 150;
  const BUZZ_MS = 8;
  const CONTROLS = 'a, button, input, textarea, select, label, summary, audio, video, [role="button"], [contenteditable]';
  const BUBBLES = '.bubble, .doi-bubble, .hthoai-bubble';

  const buzz = () => { try { root.navigator.vibrate(BUZZ_MS); } catch (e) { /* not on this phone */ } };

  /** Phones send a click after a long press is lifted; that click is not a tap. */
  function dropGhostClick() {
    let timer = 0;
    const eat = (e) => { e.preventDefault(); e.stopImmediatePropagation(); off(); };
    function off() {
      root.clearTimeout(timer);
      root.removeEventListener('click', eat, true);
      root.removeEventListener('touchstart', off, true);
    }
    root.addEventListener('click', eat, true);
    root.addEventListener('touchstart', off, true); // a new touch is a real one
    timer = K.later(off, GHOST_MS);
    return off;
  }

  /** Something between the finger and the message that scrolls sideways keeps the gesture. */
  function scrollsSideways(node, stop) {
    for (let el = node; el && el.nodeType === 1 && el !== stop; el = el.parentNode) {
      if (el.scrollWidth > el.clientWidth && /auto|scroll/.test(root.getComputedStyle(el).overflowX)) return true;
    }
    return false;
  }

  /**
   * o.hold:  {target(node) -> element or null, open(element, point) -> {track, release, cancel}, null when it
   *          needs no finger, false when nothing opened; close()}.
   *          target may answer with a control on purpose (the reaction button); other controls never hold.
   * o.swipe: {message(node) -> message or null, fire(message), bubble(message)}.
   * Returns the undo.
   */
  function attach(scope, o) {
    const b = K.bag();
    let g = null; // the gesture under way
    let ghost = null;

    function finish() {
      if (!g) return;
      root.clearTimeout(g.timer);
      g.node.removeEventListener('touchmove', onMove);
      g.node.removeEventListener('touchend', onEnd);
      g.node.removeEventListener('touchcancel', onCancel);
      if (g.swiping) putBack(g);
      g = null;
    }

    function putBack(s) {
      s.mark.remove();
      s.canSwipe.classList.remove('nmsg-swiping');
      const el = s.bubble;
      el.style.removeProperty('transform');
      if (!K.calm()) {
        el.classList.add('nmsg-swipe-back');
        K.later(() => el.classList.remove('nmsg-swipe-back'), BACK_MS);
      }
    }

    function openHold() {
      const s = g;
      s.timer = 0;
      if (!s.hold.isConnected) { finish(); return; }
      const session = K.safely(() => o.hold.open(s.hold, { x: s.x, y: s.y }), false);
      if (session === false) { finish(); return; }
      s.session = session;
      s.held = true;
      s.canSwipe = null;
      buzz();
    }

    function onStart(e) {
      if (e.touches.length > 1) { cancelAll(); return; }
      if (g) finish();
      if (root.document.documentElement.classList.contains('nmsg-locked')) return;
      const node = e.target;
      const t = e.touches[0];
      const hold = o.hold && K.safely(() => o.hold.target(node), null);
      const control = node.closest(CONTROLS);
      const canHold = !!hold && (!control || control === hold || !hold.contains(control));
      let msg = o.swipe && K.safely(() => o.swipe.message(node), null);
      const bubble = msg && (o.swipe.bubble ? o.swipe.bubble(msg) : msg.querySelector(BUBBLES));
      if (!bubble || node.closest('input, textarea, select, [contenteditable]') || scrollsSideways(node, msg)) msg = null;
      if (!canHold && !msg) return;
      g = { node, x: t.clientX, y: t.clientY, hold: canHold ? hold : null, canSwipe: msg || null, bubble, timer: 0 };
      // Nothing on the page changes while waiting: most touches are the start of a scroll.
      if (canHold) g.timer = K.later(openHold, HOLD_MS);
      // Bound to the touched node: the page may redraw the message away while it is held.
      node.addEventListener('touchmove', onMove, { passive: false });
      node.addEventListener('touchend', onEnd, { passive: false });
      node.addEventListener('touchcancel', onCancel);
    }

    function onMove(e) {
      if (!g) return;
      if (e.touches.length > 1) { cancelAll(); return; }
      const t = e.touches[0];
      if (g.held) {
        e.preventDefault();
        if (g.session) K.safely(() => g.session.track(t.clientX, t.clientY));
        return;
      }
      const dx = t.clientX - g.x;
      const dy = t.clientY - g.y;
      const far = Math.max(Math.abs(dx), Math.abs(dy));
      if (g.timer) {
        if (far <= MOVE_PX) return;
        root.clearTimeout(g.timer);
        g.timer = 0;
      }
      if (!g.swiping) {
        if (far <= SWIPE_PX) return;
        if (!g.canSwipe || dx >= 0 || Math.abs(dx) <= Math.abs(dy)) { finish(); return; }
        g.swiping = true;
        g.bubble.classList.remove('nmsg-swipe-back');
        g.mark = K.icon('quote', 'nmsg-swipe-mark');
        g.canSwipe.classList.add('nmsg-swiping');
        g.canSwipe.append(g.mark);
      }
      e.preventDefault();
      const gone = Math.max(0, Math.min(LIMIT_PX, -dx));
      const armed = -dx >= FIRE_PX;
      g.bubble.style.setProperty('transform', 'translateX(' + -gone + 'px)');
      g.mark.style.setProperty('opacity', String(Math.min(1, gone / FIRE_PX)));
      g.mark.classList.toggle('is-armed', armed);
      if (armed && !g.armed) buzz();
      g.armed = armed;
    }

    function onEnd(e) {
      if (!g) return;
      const s = g;
      const t = e.changedTouches[0];
      finish();
      if (s.held) {
        if (e.cancelable !== false) e.preventDefault();
        if (ghost) ghost();
        ghost = dropGhostClick();
        if (s.session) K.safely(() => s.session.release(t.clientX, t.clientY));
      } else if (s.swiping && s.armed) {
        if (e.cancelable !== false) e.preventDefault();
        K.safely(() => o.swipe.fire(s.canSwipe));
      }
    }
    // The system took the finger (a call, a system gesture): nothing is chosen.
    function onCancel() {
      const s = g;
      finish();
      if (s && s.session) K.safely(() => s.session.release(-1, -1));
    }
    function cancelAll() {
      const s = g;
      finish();
      if (s && s.session) K.safely(() => s.session.cancel());
    }

    b.on(scope, 'touchstart', onStart, { passive: true });
    // Older iPhones only honour preventDefault on moves when a listener was there before the touch.
    b.on(scope, 'touchmove', () => {}, { passive: false });
    b.on(scope, 'contextmenu', (e) => { if (g && (g.timer || g.held)) e.preventDefault(); });
    b.on(root.document, 'visibilitychange', () => { if (root.document.hidden) cancelAll(); });
    b.on(root, 'pagehide', cancelAll);
    b.add(() => { cancelAll(); if (ghost) ghost(); if (o.hold && o.hold.close) o.hold.close(); });
    return b.dispose;
  }

  /** Swipe that does exactly what the message's own quote button does. */
  const pressQuote = (msg) => {
    const btn = msg.querySelector('.tin-lam [data-act="quote"]');
    if (btn) btn.click();
  };
  const hasQuote = (selector) => (node) => {
    const msg = node.closest(selector);
    return msg && msg.querySelector('.tin-lam [data-act="quote"]') ? msg : null;
  };

  const api = { attach, pressQuote, hasQuote };
  root.NaotaMessageGestures = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
