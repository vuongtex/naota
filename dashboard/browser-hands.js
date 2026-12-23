/* Mouse, fingers and keyboard on the picture, turned into messages for the page. */
(function () {
  'use strict';

  const SLOP = 10; // screen points a finger may drift and still be a tap
  const TAP = 500; // ms; a longer press is not a tap
  const LINE = 100 / 3; // page points per wheel "line": Chrome scrolls 100 for a notch, which is three lines
  const ERASE_MOST = 200, PASTE_MOST = 20000; // imposed
  const PAD = '\u200b\u200b'; // something for a phone keyboard to delete when the field is empty
  const LONG = 2000; // characters kept as context for the keyboard before starting afresh
  const BUTTONS = ['left', 'middle', 'right'];
  const CONTROLS = new Set(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End', 'PageUp', 'PageDown', 'Tab', 'Enter', 'Escape', 'Delete', 'Insert', 'F5']);

  const mods = (e) => (e.altKey ? 1 : 0) + (e.ctrlKey ? 2 : 0) + (e.metaKey ? 4 : 0) + (e.shiftKey ? 8 : 0);

  const slicer = typeof Intl !== 'undefined' && Intl.Segmenter ? new Intl.Segmenter(undefined, { granularity: 'grapheme' }) : null;
  const EMOJI = /\p{Extended_Pictographic}|\p{Regional_Indicator}|\u20e3/u;
  const CLUSTER = /\p{Regional_Indicator}{2}|[\d#*]\ufe0f?\u20e3|\p{Extended_Pictographic}(?:\ufe0f|\p{Emoji_Modifier}|\u200d\p{Extended_Pictographic})*|[\s\S]/gu;

  /** Pieces that one press of Backspace removes: a whole emoji, else one character. */
  function pieces(text) {
    const parts = slicer ? Array.from(slicer.segment(text), (part) => part.segment) : text.match(CLUSTER) || [];
    return parts.flatMap((part) => (EMOJI.test(part) ? [part] : [...part]));
  }

  /** field is the hidden text box; on: { send, picture, touchPage(), ready(), copy(cut), leave(), tooLong() } */
  function create(surface, field, on) {
    const { picture, send } = on;
    const offs = [];
    const listen = (target, type, run, options) => {
      target.addEventListener(type, run, options);
      offs.push(() => target.removeEventListener(type, run, options));
    };

    // --- once per drawn frame: moves and scrolls ---
    let frame = 0, move = null, roll = null, glide = null;
    function flush() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      if (move) send({ type: 'pointer', act: 'move', ...move });
      if (glide) send({ type: 'touch', act: 'move', points: [glide], mods: 0 });
      if (roll && (roll.dx || roll.dy)) send({ type: 'scroll', ...roll });
      move = roll = glide = null;
    }
    const soon = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; flush(); }); };
    const now = (message) => { flush(); send(message); };
    function scroll(point, dx, dy, held) {
      const scale = picture.scale();
      roll = { x: point.x, y: point.y, dx: (roll ? roll.dx : 0) + dx / scale, dy: (roll ? roll.dy : 0) + dy / scale, mods: held };
      soon();
    }

    // --- mouse ---
    let held = null; // {button, clicks, x, y}
    listen(surface, 'mousedown', (e) => {
      const button = BUTTONS[e.button], point = picture.at(e.clientX, e.clientY);
      if (!on.ready() || !point.inside || !button) return;
      e.preventDefault(); // keeps the cursor in our field, and stops the middle button's scroll mode
      afresh();
      field.focus({ preventScroll: true });
      if (held) release(held.x, held.y);
      held = { button, clicks: ((Math.max(1, e.detail || 1) - 1) % 3) + 1, x: e.clientX, y: e.clientY };
      now({ type: 'pointer', act: 'down', x: point.x, y: point.y, button, held: false, clicks: held.clicks, mods: mods(e) });
    });
    listen(window, 'mousemove', (e) => {
      if (!on.ready() || (!held && !surface.contains(e.target))) return;
      const point = picture.at(e.clientX, e.clientY);
      if (!held && !point.inside) return;
      if (held) { held.x = e.clientX; held.y = e.clientY; }
      move = { x: point.x, y: point.y, button: held ? held.button : 'left', held: !!held, clicks: 1, mods: mods(e) };
      soon();
    });
    function release(clientX, clientY, holding) {
      const point = picture.at(clientX, clientY), { button, clicks } = held;
      held = null;
      now({ type: 'pointer', act: 'up', x: point.x, y: point.y, button, held: false, clicks, mods: holding || 0 });
    }
    listen(window, 'mouseup', (e) => { if (held && BUTTONS[e.button] === held.button) release(e.clientX, e.clientY, mods(e)); });
    listen(window, 'blur', () => { if (held) release(held.x, held.y); liftKeys(); });
    listen(surface, 'contextmenu', (e) => e.preventDefault());
    listen(surface, 'wheel', (e) => {
      e.preventDefault();
      const point = picture.at(e.clientX, e.clientY);
      if (!on.ready() || !point.inside) return;
      const unit = [1, LINE, picture.size().h][e.deltaMode] || 1;
      const scale = e.deltaMode ? picture.scale() : 1; // lines and pages are already the page's own measure
      scroll(point, e.deltaX * unit * scale, e.deltaY * unit * scale, mods(e));
    }, { passive: false });

    // --- fingers ---
    let hand = null; // {kind: 'touch' | 'finger' | 'pinch' | 'done', ...}
    const spread = ([a, b]) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1;
    const middle = ([a, b]) => [(a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2];
    const touch = (act, points) => now({ type: 'touch', act, points, mods: 0 });

    listen(surface, 'touchstart', (e) => {
      if (e.cancelable !== false) e.preventDefault(); // no imitation mouse, no page zoom
      if (!on.ready()) return;
      const fingers = e.touches;
      if (fingers.length === 1) {
        const { clientX, clientY } = fingers[0], point = picture.at(clientX, clientY);
        if (!point.inside) hand = { kind: 'done' };
        else if (on.touchPage() && picture.zoom() === 1) {
          hand = { kind: 'touch', at: point };
          touch('start', [{ x: point.x, y: point.y }]);
        } else hand = { kind: 'finger', x: clientX, y: clientY, fromX: clientX, fromY: clientY, since: performance.now(), moved: false };
      } else if (fingers.length === 2) {
        dropTouch();
        hand = { kind: 'pinch', spread: spread(fingers), grip: picture.grip(...middle(fingers)) };
      }
    }, { passive: false });

    /** The finger was not meant for the page: slide off first, so it is no tap. */
    function dropTouch() {
      if (!hand || hand.kind !== 'touch') return;
      const { h } = picture.size(), y = hand.at.y + 3 * SLOP;
      touch('move', [{ x: hand.at.x, y: y <= h ? y : Math.max(0, hand.at.y - 3 * SLOP) }]);
      touch('end', []);
    }

    listen(surface, 'touchmove', (e) => {
      if (e.cancelable !== false) e.preventDefault();
      if (!hand || !on.ready()) return;
      const finger = e.touches[0], point = picture.at(finger.clientX, finger.clientY);
      if (hand.kind === 'touch') {
        hand.at = point;
        glide = { x: point.x, y: point.y };
        soon();
      } else if (hand.kind === 'pinch' && e.touches.length > 1) {
        picture.pinch(hand.grip, ...middle(e.touches), spread(e.touches) / hand.spread);
      } else if (hand.kind === 'finger') {
        hand.moved = hand.moved || Math.hypot(finger.clientX - hand.fromX, finger.clientY - hand.fromY) > SLOP;
        if (!hand.moved) return;
        const [dx, dy] = picture.pan(finger.clientX - hand.x, finger.clientY - hand.y);
        hand.x = finger.clientX;
        hand.y = finger.clientY;
        if (dx || dy) scroll(point, -dx, -dy, 0);
      }
    }, { passive: false });

    function lift(e, cancelled) {
      if (e.cancelable !== false) e.preventDefault();
      if (!hand) return;
      if (hand.kind === 'touch' && !e.touches.length) { if (cancelled) dropTouch(); else touch('end', []); }
      else if (hand.kind === 'finger' && !cancelled && !hand.moved && performance.now() - hand.since < TAP) tap(picture.at(hand.fromX, hand.fromY));
      hand = e.touches.length ? { kind: 'done' } : null;
      flush();
    }
    function tap({ x, y }) {
      if (on.touchPage()) { touch('start', [{ x, y }]); touch('end', []); return; }
      const click = { type: 'pointer', x, y, button: 'left', held: false, clicks: 1, mods: 0 };
      now({ ...click, act: 'move' });
      send({ ...click, act: 'down' });
      send({ ...click, act: 'up' });
    }
    listen(surface, 'touchend', (e) => lift(e, false), { passive: false });
    listen(surface, 'touchcancel', (e) => lift(e, true), { passive: false });

    // --- keyboard ---
    // Whatever the input method does to the field, the page gets the difference:
    // so many characters back, then these. That is all Telex, VNI and phones need.
    let known = [], composing = false;
    const down = new Map();

    function afresh() {
      field.value = PAD;
      field.setSelectionRange(PAD.length, PAD.length);
      known = pieces(PAD);
      composing = false;
    }

    function write(erase, text) {
      flush();
      for (; erase > ERASE_MOST; erase -= ERASE_MOST) send({ type: 'write', erase: ERASE_MOST, text: '' });
      if (erase || text) send({ type: 'write', erase, text });
    }

    function changed() {
      const next = pieces(field.value.normalize('NFC'));
      let same = 0;
      while (same < next.length && same < known.length && next[same] === known[same]) same += 1;
      const erase = known.length - same;
      const [first, ...lines] = next.slice(same).join('').replaceAll('\u200b', '').replace(/\r\n?/g, '\n').split('\n');
      known = next;
      write(erase, first);
      for (const line of lines) { press('Enter', 'Enter', 13, 0); write(0, line); } // a phone's Enter arrives as a new line
      if (!composing && (next.length < PAD.length || next.length > LONG || lines.length)) afresh();
    }

    function press(key, code, vk, holding) {
      for (const act of ['down', 'up']) send({ type: 'key', act, key, code, vk, mods: holding, edit: null });
    }

    function liftKeys() {
      for (const message of down.values()) send({ ...message, act: 'up', edit: null });
      down.clear();
    }

    function key(e, edit, holding) {
      e.preventDefault();
      afresh();
      const message = { type: 'key', act: 'down', key: e.key, code: e.code || '', vk: e.keyCode || 0, mods: holding === undefined ? mods(e) : holding, edit: edit || null };
      down.set(e.code || e.key, message);
      now(message);
    }

    listen(field, 'compositionstart', () => { composing = true; });
    listen(field, 'compositionend', () => { composing = false; changed(); });
    listen(field, 'input', changed);
    listen(field, 'blur', () => { liftKeys(); afresh(); });
    listen(field, 'keydown', (e) => {
      if (e.isComposing || composing || e.keyCode === 229) return;
      if (e.key === 'F6') { e.preventDefault(); on.leave(); return; }
      if (CONTROLS.has(e.key)) { key(e); return; }
      if (e.key === 'Backspace' && (e.ctrlKey || e.altKey || e.metaKey)) { key(e, null, 2); return; } // a word back; Ctrl on every system the browser runs on
      const typed = e.key.length === 1 && ((e.getModifierState && e.getModifierState('AltGraph')) || (e.ctrlKey && e.altKey));
      if (typed || !(e.ctrlKey || e.metaKey) || e.altKey) return;
      const letter = e.key.toLowerCase();
      if (letter === 'a') key(e, 'select_all');
      else if (letter === 'z') key(e, e.shiftKey ? 'redo' : 'undo');
      else if (letter === 'y') key(e, 'redo');
      else if (letter === 'c' || letter === 'x') { e.preventDefault(); on.copy(letter === 'x'); }
    });
    listen(field, 'keyup', (e) => {
      const message = down.get(e.code || e.key);
      if (!message) return;
      down.delete(e.code || e.key);
      send({ ...message, act: 'up', edit: null });
    });
    listen(field, 'paste', (e) => {
      e.preventDefault();
      const text = ((e.clipboardData && e.clipboardData.getData('text/plain')) || '').replace(/\r\n?/g, '\n');
      if ([...text].length > PASTE_MOST) { on.tooLong(); return; }
      afresh();
      write(0, text);
    });

    afresh();
    return {
      typing: () => document.activeElement === field,
      type() { afresh(); field.focus({ preventScroll: true }); },
      rest() { field.blur(); },
      flush,
      close() { if (frame) cancelAnimationFrame(frame); offs.forEach((off) => off()); },
    };
  }

  window.NaotaBrowserHands = { create, pieces };
})();
