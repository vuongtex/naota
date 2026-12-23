// Keeps a chat pane on its newest message without ever pulling a reader down.
// window.followChat(pane, options) -> { button, grew, toBottom, release, isFollowing, edit, destroy }
// options: message, tools (selectors), key (attribute holding a stable message id),
//          id, className (of the button)
(function (window) {
  'use strict';

  const END_ZONE = 90;     // px from the end that still count as being at the end
  const QUIET_MS = 250;    // no movement for this long means a scroll has stopped...
  const QUIET_FRAMES = 8;  // ...provided the browser also had the frames to show movement
  const AIM_MS = 500;      // a pointer that just crossed a message may still reach a tool

  const clock = () => window.performance.now();
  const word = (key) => (window.t ? window.t(key) : key);

  window.followChat = function followChat(pane, options) {
    let following = true;    // the owner wants the newest message
    let fresh = false;       // new content the owner has not been shown
    let travelling = false;  // the page is taking the owner to another message
    let stirring = false;    // the pane is being moved: pinning now would fight the hand
    let muted = 0;
    let dead = false;
    // What the owner last saw. `end` stays behind while pinning is put off, so a pull is
    // measured from the end the owner saw; -1 means "pin at the next chance".
    let top = pane.scrollTop;
    let end = -1;
    let asleep = false;
    let parent = pane.parentNode;
    let parked = { top: 0, until: -1 };
    let anchor = null;       // { el, at }: what must not move on screen while not pinned
    let tool = null;
    let pointer = null;
    let crossedAt = -Infinity;
    let quietSince = 0;
    let quietFrames = 0;
    let aimTimer, stirFrame, updateFrame;

    const limit = () => Math.max(0, pane.scrollHeight - pane.clientHeight);
    const messages = () => Array.from(pane.querySelectorAll(options.message));

    // Position below the pane's top edge; null when the element is gone or not displayed.
    function place(el) {
      const box = pane.contains(el) && el.getBoundingClientRect();
      if (!box || (!box.height && !box.width)) return null;
      const edge = pane.getBoundingClientRect().top;
      return { top: box.top - edge, bottom: box.bottom - edge };
    }

    function mark(el) {
      const spot = el && place(el);
      return spot ? { el, at: spot.top } : null;
    }

    // Index of the first message reaching below the top edge. Binary search, as it runs on
    // every scroll frame of a reader; undisplayed messages are stepped over.
    function firstVisible(list) {
      let low = 0;
      let high = list.length;
      let found = high;
      while (low < high) {
        const middle = (low + high) >> 1;
        let probe = middle;
        let spot = null;
        while (probe < high && !(spot = place(list[probe]))) probe++;
        if (spot && spot.bottom <= 0) {
          low = probe + 1;
        } else {
          if (spot) found = probe;
          high = middle;
        }
      }
      return found;
    }

    // Goes inside a message cut by the top edge, so an image loading in its hidden part
    // does not push the line being read.
    function pickAnchor() {
      const list = messages();
      let best = mark(list[firstVisible(list)]);
      while (best && best.at < 0) {
        const inner = Array.from(best.el.children).find((el) => (place(el) || {}).bottom > 0);
        if (!inner) break;
        best = mark(inner);
      }
      return best;
    }

    // Undoes whatever pushed the anchor since the last look.
    function steady() {
      const spot = anchor && !stirring && place(anchor.el);
      if (!spot) {
        anchor = pickAnchor();
      } else if (Math.abs(spot.top - anchor.at) >= 1) {
        const before = top;
        pane.scrollTop = before + spot.top - anchor.at;
        top = pane.scrollTop;
        if (end >= 0) end += top - before;
        // The pane may be unable to go that far; do not keep trying.
        if (Math.abs(place(anchor.el).top - anchor.at) >= 1) anchor = mark(anchor.el);
      }
    }

    // Compares the pane with what was last seen. Runs before any pinning, so a pull is
    // noticed even when its scroll event has not arrived yet. False while not displayed.
    function look() {
      asleep = asleep || !pane.clientHeight;
      if (!pane.clientHeight) return false;
      const now = pane.scrollTop;
      const real = limit();
      let away = real - now;
      if (asleep || pane.parentNode !== parent) {
        // Hiding or re-homing a pane loses its scroll position; that is not a pull.
        asleep = false;
        parent = pane.parentNode;
        parked = { top, until: clock() + QUIET_MS };
        anchor = null;
        end = -1;
      } else if (now !== top) {
        anchor = null;
        if (end >= 0) away = Math.min(end, real) - now;
        if (following && clock() < parked.until && Math.abs(now - parked.top) < 1) {
          end = -1;  // the page put the old position back after we had already pinned
        } else if (following && now < top && away >= END_ZONE) {
          following = false;
          calm();
        } else if (stirring || (following && now < top && now < real)) {
          stir();
        }
      }
      top = now;
      if (following) return true;
      if (!travelling && away < END_ZONE) {
        following = true;  // `end` keeps its old value, so content that just came is caught up
        fresh = false;
      } else {
        end = real;
      }
      return true;
    }

    // The pane is moving, or is about to: wait until it has really stopped.
    function stir() {
      quietSince = clock();
      quietFrames = 0;
      if (!stirring) stirFrame = window.requestAnimationFrame(watchMotion);
      stirring = true;
    }

    function watchMotion() {
      stirFrame = window.requestAnimationFrame(watchMotion);
      quietFrames++;
      update();
      if (quietFrames < QUIET_FRAMES || clock() - quietSince < QUIET_MS) return;
      calm();
      update();
    }

    function calm() {
      stirring = travelling = false;
      window.cancelAnimationFrame(stirFrame);
    }

    function pin() {
      const real = limit();
      // Only ever downwards: iOS reports positions past the end while it bounces.
      if (pane.scrollTop < real) pane.scrollTop = real;
      top = pane.scrollTop;
      end = real;
    }

    function update() {
      if (dead || muted) return;
      if (look()) {
        if (!following || stirring || tool || crossing()) steady();
        if (following && !stirring && !aiming()) {
          if (limit() !== end) pin();
          fresh = false;
          anchor = null;
        }
      }
      paint();
    }

    // Once per frame, so streaming never forces an extra layout.
    function schedule() {
      if (updateFrame) return;
      updateFrame = window.requestAnimationFrame(() => {
        updateFrame = 0;
        update();
      });
    }

    const crossing = () => clock() - crossedAt < AIM_MS;

    function aiming() {
      if (crossing() || !tool) return crossing();
      // The tool may have been redrawn or pushed away under a resting pointer.
      const { document } = window;
      const hit = document.elementFromPoint ? document.elementFromPoint(pointer.x, pointer.y) : tool;
      tool = pane.contains(hit) ? hit.closest(options.tools) : null;
      return Boolean(tool);
    }

    function onPointer(event) {
      if (event.pointerType === 'touch') return;
      const { clientX: x, clientY: y, target } = event;
      const inside = event.type !== 'pointerleave';
      // Browsers also report a "move" when the content slides under a resting pointer.
      const rested = pointer ? x === pointer.x && y === pointer.y
        : event.movementX === 0 && event.movementY === 0;
      pointer = { x, y };
      if (inside && rested) return;
      tool = inside ? target.closest(options.tools) : null;
      const held = tool || (inside && target.closest(options.message));
      crossedAt = held ? clock() : -Infinity;
      window.clearTimeout(aimTimer);
      if (!held) return update();
      if (following && !(anchor && anchor.el === held)) anchor = mark(held);
      aimTimer = window.setTimeout(update, AIM_MS);
    }

    const button = window.document.createElement('button');
    let form = '';
    button.type = 'button';
    Object.assign(button, { id: options.id || '', className: options.className || '' });

    function label() {
      const title = word(form === 'news' ? 'app.new_msg_title' : 'app.scroll_bottom');
      button.innerHTML = window.ic ? window.ic('chevron-down') : '\u2193';
      if (form === 'news') button.append(word('app.new_msg'));
      button.title = title;
      button.setAttribute('aria-label', title);
    }

    // Touches the button only when its form changes.
    function paint() {
      const away = !following && !(travelling && end - top < END_ZONE);
      const next = !away ? 'hidden' : fresh ? 'news' : 'plain';
      if (next === form) return;
      form = next;
      button.classList.toggle('show', away);
      button.classList.toggle('has-new', form === 'news');
      // Out of the keyboard's and screen reader's way while it is not on screen.
      button.tabIndex = away ? 0 : -1;
      button.setAttribute('aria-hidden', String(!away));
      label();
    }

    // A new message, or more text in an answer. Not for images, reactions or edits.
    function grew() {
      if (dead || muted) return;
      fresh = true;
      schedule();
    }

    function toBottom() {
      if (dead || muted) return;
      calm();
      following = true;
      fresh = false;
      tool = anchor = null;
      crossedAt = -Infinity;
      end = -1;
      if (pane.clientHeight) {
        pane.scrollTop = limit();  // written even when equal: stops a smooth scroll
        pin();
      }
      paint();
    }

    // Call right before scrolling the owner to some other message.
    function release() {
      if (dead) return;
      if (!muted) look();
      following = false;
      travelling = true;
      end = limit();
      stir();
      if (!muted) paint();
    }

    function isFollowing() {
      if (!dead && !muted) look();
      return following;
    }

    // Runs the page's own bulk change (older messages, a redraw, a whole conversation)
    // with all scrolling off, then puts the message being read back in its place.
    function edit(change) {
      const restore = !dead && !muted && look() && remember();
      muted++;
      try {
        return change();
      } finally {
        muted--;
        if (restore && !dead && pane.clientHeight) restore();
        update();
      }
    }

    function remember() {
      const before = top;
      const below = limit() - before;
      const lag = end < 0 ? -Infinity : end - before;
      const list = messages();
      const first = firstVisible(list);
      const spots = list.map((el) => ({ el, key: el.getAttribute(options.key), at: place(el) }));
      // The message being read, then the ones after it, then the ones before it.
      const order = spots.slice(first).concat(spots.slice(0, first).reverse());
      return function restore() {
        const byKey = new Map(messages().map((el) => [el.getAttribute(options.key), el]));
        const real = limit();
        // If nothing survives: same distance from the end, or same proportion if too short.
        let target = real > below ? real - below : (real * before) / (before + below || 1);
        for (const { el, key, at } of order) {
          const now = at && (place(el) || (key && place(byKey.get(key) || null)));
          if (!now) continue;
          target = pane.scrollTop + now.top - at.top;
          break;
        }
        if (Math.abs(target - pane.scrollTop) >= 0.5) pane.scrollTop = target;
        top = pane.scrollTop;
        anchor = null;
        // Same lag as before: older messages cause no pin, a new one at the end does.
        end = Math.max(-1, top + lag);
      };
    }

    const life = new window.AbortController();
    const on = (target, type, handler) => target.addEventListener(type, handler,
      { passive: true, signal: life.signal });

    const sizes = window.ResizeObserver && new window.ResizeObserver(update);
    function watchSize(el) {
      if (!sizes || el.nodeType !== 1 || el === button) return;
      if (el.parentNode === pane) sizes.observe(el);
      else sizes.unobserve(el);
    }
    const nodes = window.MutationObserver && new window.MutationObserver((records) => {
      records.forEach((one) => [...one.addedNodes, ...one.removedNodes].forEach(watchSize));
      schedule();
    });

    function destroy() {
      dead = true;
      calm();
      window.cancelAnimationFrame(updateFrame);
      window.clearTimeout(aimTimer);
      if (sizes) sizes.disconnect();
      if (nodes) nodes.disconnect();
      life.abort();
      button.remove();
    }

    // Some browsers hold the reading place themselves and some do not; two hands on it
    // would correct twice, so this unit does it everywhere.
    pane.style.overflowAnchor = 'none';
    on(pane, 'scroll', update);
    // A wheel turn is animated: hold still before its first pixel shows.
    on(pane, 'wheel', (event) => { if (event.deltaY < 0 && following) stir(); });
    on(pane, 'pointermove', onPointer);
    on(pane, 'pointerleave', onPointer);
    on(button, 'click', toBottom);
    on(window, 'naota:i18n', label);
    if (sizes) sizes.observe(pane);
    Array.from(pane.children).forEach(watchSize);
    if (nodes) nodes.observe(pane, { childList: true });
    paint();
    schedule();

    return { button, grew, toBottom, release, isFollowing, edit, destroy };
  };
})(window);
