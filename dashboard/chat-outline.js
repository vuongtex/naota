/* The outline of a chat: one mark for each question and each pinned answer. A rail of ticks with a
   list beside it on wide screens, a small button with a sheet from the bottom on phones. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const T = root.NaotaMessageText || require('./message-text.js');

  const PHONE = '(max-width: 860px)';
  const TITLE_MAX = 70;
  const GATHER_MS = 100;
  const GUTTER_PX = 34;
  const TICK_STEP = { min: 4, max: 11 };
  const TICK_ROOM = 48; // free height the ticks leave, both ends together
  const OPEN_MS = 260;
  const CLOSE_MS = 220;
  const FLASH_MS = 1200;
  const HEAD_ROOM = 12;
  const READ_LINE = { px: 180, share: 0.4 };
  const HEADERS = [
    { frame: '.man-phai', slot: '.panel-label .panel-acts', first: true },
    { frame: '.trangtro-chinh', slot: '.trangtro-thanh' },
    { frame: '.kgian-chinh', slot: '.kgian-marks-chua' },
  ];

  // ---- pure rules -------------------------------------------------------------------
  /** Distance from the top edge at which a message becomes the one being read. */
  const readingLine = (view) => Math.min(READ_LINE.px, view * READ_LINE.share);
  /** Last mark starting at or above `y`. `tops` rises. */
  function markAt(tops, y) {
    let lo = 0;
    let hi = tops.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (tops[mid] <= y) lo = mid; else hi = mid - 1;
    }
    return lo;
  }
  /** Which marks get a tick and how far apart: closer as the chat grows, never touching. */
  function ticks(count, height) {
    const room = height - TICK_ROOM;
    const step = Math.max(TICK_STEP.min, Math.min(TICK_STEP.max, room / count));
    const fit = Math.max(2, Math.floor(room / step));
    if (count <= fit) return { step, marks: Array.from({ length: count }, (x, i) => i) };
    return { step, marks: Array.from({ length: fit }, (x, i) => Math.round((i * (count - 1)) / (fit - 1))) };
  }

  // ---- one chat frame -------------------------------------------------------------------
  function create(box) {
    const b = K.bag();
    let marks = []; // {msg, pinned, title}
    let tops = [];
    let measured = -1;
    let now = -1;
    let sig = '';
    let phone = K.media(PHONE);
    let drawn = 0;
    let timer = 0;
    let frame = 0;
    let sheet = null;
    let gutter = false;
    const titles = new WeakMap();

    const lines = () => K.make('span', 'nnav-lines', { 'aria-hidden': 'true' });
    const rail = K.make('div', 'nnav-rail', { role: 'group', tabindex: '0' });
    const list = K.make('div', 'nnav-list', { hidden: true });
    const side = K.make('div', 'nnav-side', null, rail, list);
    const anchor = K.make('div', 'nnav-anchor', null, side);
    const chip = K.make('button', 'nnav-chip', { 'aria-haspopup': 'dialog' });
    K.label(rail, ['nnav.outline'], 'aria-label');

    // ---- reading the chat --------------------------------------------------------------
    function titleOf(msg, mine) {
      const raw = msg.getAttribute(mine ? 'data-text' : 'data-md') || '';
      const known = titles.get(msg);
      if (known && known.raw === raw) return known.title;
      const title = T.clipLine(mine ? raw : T.titleOf(raw, K.host.stripHidden), TITLE_MAX);
      titles.set(msg, { raw, title });
      return title;
    }
    function gather() {
      const out = [];
      box.querySelectorAll('.msg').forEach((msg) => {
        const mine = msg.classList.contains('tin-nguoi2');
        if (mine ? msg.classList.contains('tin-nhap-giong') : !msg.hasAttribute('data-pinned')) return;
        const title = titleOf(msg, mine);
        out.push({ msg, pinned: !mine, title: title || K.word(mine ? 'nnav.only_files' : 'nnav.pinned_answer') });
      });
      return out;
    }

    // ---- drawing --------------------------------------------------------------------------
    const entry = (m, i, cls, numbered) => K.make('button', cls + (i === now ? ' is-now' : ''), {
      'data-mark': i, 'aria-current': i === now ? 'true' : null,
    }, m.pinned ? K.icon('pin', 'nnav-no') : numbered ? K.make('span', 'nnav-no', null, String(i + 1)) : null, K.make('span', 'nnav-title', null, m.title));

    const pinned = () => { const bar = box.querySelector('.nnav-pins'); return bar ? bar.offsetHeight : 0; };
    let skip = 0;
    function drawTicks() {
      const height = box.clientHeight;
      side.style.setProperty('--nnav-h', height + 'px');
      const plan = ticks(marks.length, height);
      rail.style.setProperty('--nnav-step', plan.step + 'px');
      rail.replaceChildren(...plan.marks.map((i) => K.make('span', 'nnav-tick' + (marks[i].pinned ? ' is-pin' : ''), {
        role: 'button',
        'data-mark': i,
        'aria-label': marks[i].pinned ? K.word('nnav.tick_pinned', { text: marks[i].title }) : K.word('nnav.tick_question', { n: i + 1 }),
      })));
    }

    const px = (name) => parseFloat(root.getComputedStyle(box).getPropertyValue(name)) || 0;
    /** Room at the right edge, so the rail never lies on a message. */
    function setGutter(on) {
      if (on) box.style.setProperty('padding-right', GUTTER_PX + 'px');
      else if (gutter) box.style.removeProperty('padding-right');
      gutter = on;
    }
    /** The anchor takes no height: it swallows the top padding and the gap it would add. */
    function seatAnchor() {
      if (box.firstChild !== anchor) box.prepend(anchor); // above the pinned bar, or the two would push each other
      anchor.style.setProperty('margin-top', -px('padding-top') + 'px');
      anchor.style.setProperty('margin-bottom', px('padding-top') - px('row-gap') + 'px');
      anchor.style.setProperty('--nnav-pad', px('padding-right') + 'px');
    }

    /** The header row of the page showing the chat now; without one, a corner of the frame. */
    function chipHome() {
      const page = box.closest(HEADERS.map((h) => h.frame).join(', '));
      const rule = page && HEADERS.find((h) => page.matches(h.frame));
      return { el: (rule && page.querySelector(rule.slot)) || side, first: !!rule && !!rule.first };
    }

    function place() {
      const on = marks.length > 1;
      const wide = on && !phone;
      if (!wide) pop.closeAll();
      if (on && phone) {
        const home = chipHome();
        chip.classList.toggle('is-floating', home.el === side);
        if (chip.parentNode !== home.el) { if (home.first) home.el.prepend(chip); else home.el.append(chip); }
      } else {
        closeSheet();
        chip.remove();
      }
      rail.hidden = !wide;
      setGutter(wide);
      skip = chip.parentNode === side ? pinned() : 0; // a floating button hangs below the pinned bar
      side.style.setProperty('--nnav-top', skip + 'px');
      if (wide || chip.parentNode === side) seatAnchor(); else anchor.remove();
      if (wide) drawTicks();
    }

    function rebuild(force) {
      timer = 0;
      const next = gather();
      const nextSig = next.map((m) => (m.pinned ? '*' : '') + m.title).join('\n');
      const same = !force && nextSig === sig && next.length === marks.length;
      const moved = !same || next.some((m, i) => m.msg !== marks[i].msg);
      marks = next;
      if (moved) measured = -1;
      const lost = marks.length > 1 && (phone ? !chip.isConnected || (chip.parentNode === side && pinned() !== skip) : box.firstChild !== anchor);
      if (same && !lost) { if (moved) follow(); return; }
      sig = nextSig;
      drawn++;
      now = -1;
      place();
      if (pop.isOpen(side)) fillList();
      if (sheet) sheet.fill();
      follow();
    }
    const soon = () => { if (!timer) timer = K.later(() => rebuild(false), GATHER_MS); };

    // ---- where the reader is ----------------------------------------------------------------
    function measure() {
      if (measured === box.scrollHeight) return;
      measured = box.scrollHeight;
      const zero = box.getBoundingClientRect().top - box.scrollTop;
      tops = marks.map((m) => m.msg.getBoundingClientRect().top - zero);
    }
    function follow() {
      frame = 0;
      if (marks.length < 2) return;
      measure();
      const i = markAt(tops, box.scrollTop + readingLine(box.clientHeight));
      if (i === now) return;
      now = i;
      lightTick();
      [list, sheet && sheet.body].forEach((el) => { if (el) lightEntry(el); });
      if (phone) {
        chip.replaceChildren(lines(), K.make('span', '', null, (now + 1) + '/' + marks.length));
        K.label(chip, ['nnav.at_mark', { i: now + 1, n: marks.length }], 'aria-label');
      }
    }
    function lightTick() {
      let best = null;
      rail.childNodes.forEach((t) => {
        t.classList.remove('is-now');
        if (!best || Math.abs(t.getAttribute('data-mark') - now) < Math.abs(best.getAttribute('data-mark') - now)) best = t;
      });
      if (best) best.classList.add('is-now');
    }
    function lightEntry(holder) {
      holder.querySelectorAll('[data-mark]').forEach((el) => {
        const on = Number(el.getAttribute('data-mark')) === now;
        el.classList.toggle('is-now', on);
        if (on) el.setAttribute('aria-current', 'true'); else el.removeAttribute('aria-current');
      });
    }
    /** Scrolls the list itself; scrollIntoView would move the chat as well. */
    function showNow(holder) {
      const el = holder.querySelector('.is-now');
      if (!el) return;
      const a = holder.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      holder.scrollTop += r.top - a.top - (holder.clientHeight - (r.bottom - r.top)) / 2;
    }
    b.on(box, 'scroll', () => { if (!frame) frame = root.requestAnimationFrame(follow); }, { passive: true });

    function jump(i) {
      const m = marks[i];
      if (!m) return false;
      pop.closeAll();
      closeSheet();
      if (!m.msg.isConnected) { rebuild(false); return false; }
      measured = -1;
      measure();
      K.scrollTo(box, tops[i] - pinned() - HEAD_ROOM, true);
      K.flash(m.msg, 'nnav-lit', FLASH_MS);
      return true;
    }

    // ---- wide screens: the list beside the rail ---------------------------------------------------
    // While text is being selected the rail must not catch the mouse, even when the button is let go outside.
    let selecting = false;
    let freedAt = 0;
    let pointer = 'mouse';
    const overRail = (e) => {
      const r = rail.getBoundingClientRect();
      return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    };
    const setSelecting = (on) => { selecting = on; side.classList.toggle('is-off', on); };
    b.on(root.document, 'pointerdown', (e) => {
      pointer = e.pointerType || 'mouse';
      if (pointer === 'touch' || (e.target.closest && e.target.closest('.nnav-side')) || rail.hidden) return;
      freedAt = 0;
      setSelecting(true);
    }, true);
    const letGo = (e) => {
      if (!selecting || freedAt) return;
      const sel = root.getSelection && root.getSelection();
      if (sel && !sel.isCollapsed) freedAt = e.timeStamp || 1; else setSelecting(false);
    };
    b.on(root, 'pointerup pointercancel', letGo, true);
    b.on(root, 'pointermove', (e) => {
      if (!selecting) return;
      if (!freedAt && !e.buttons) letGo(e); // let go outside the window
      if (freedAt && e.timeStamp - freedAt >= OPEN_MS && !overRail(e)) setSelecting(false);
    }, { passive: true, capture: true });

    function fillList() {
      list.replaceChildren(...marks.map((m, i) => entry(m, i, 'nnav-item')));
      showNow(list);
    }
    const pop = K.pops(anchor, {
      host: '.nnav-side',
      trigger: '.nnav-rail',
      panel: '.nnav-list',
      openMs: OPEN_MS,
      closeMs: CLOSE_MS,
      blocked: () => selecting || marks.length < 2 || phone,
      onOpen: fillList,
      click(h, e) {
        const tick = e.target.closest('[data-mark]');
        // Ticks are too small for a finger: a touch opens the list instead.
        if (pointer === 'touch' || !tick) return 'toggle';
        jump(Number(tick.getAttribute('data-mark')));
        return 'close';
      },
    });
    b.add(pop.dispose);
    b.on(rail, 'keydown', (e) => {
      if (e.target !== rail || (e.key !== 'Enter' && e.key !== ' ')) return;
      e.preventDefault();
      pop.open(side, 'click');
    });
    b.on(list, 'click', (e) => {
      const el = e.target.closest('[data-mark]');
      if (el) { pop.done(side); jump(Number(el.getAttribute('data-mark'))); }
    });

    // ---- phones: the sheet --------------------------------------------------------------------------
    function openSheet() {
      if (sheet) return;
      const s = K.bag();
      const body = K.make('div', 'nnav-sheet-list');
      const shut = K.label(K.make('button', 'nnav-sheet-x', null, '✕'), ['nnav.close'], 'aria-label');
      const panel = K.make('div', 'nnav-sheet', { role: 'dialog', 'aria-modal': 'true' },
        K.make('div', 'nnav-sheet-head', null, K.label(K.make('span'), ['nnav.sheet_title'], 'text'), shut), body);
      K.label(panel, ['nnav.sheet_title'], 'aria-label');
      const cover = K.make('div', 'nnav-cover', null, panel);
      sheet = {
        body,
        fill() {
          body.replaceChildren(...marks.map((m, i) => entry(m, i, 'nnav-row', true)));
          showNow(body);
          K.relabel(panel);
        },
        close() { sheet = null; s.dispose(); cover.remove(); },
      };
      s.on(cover, 'click', (e) => {
        const el = e.target.closest('[data-mark]');
        if (el) { leaveSheet(); jump(Number(el.getAttribute('data-mark'))); } else if (e.target === cover || shut.contains(e.target)) leaveSheet();
      });
      s.on(panel, 'keydown', (e) => {
        if (e.key !== 'Tab') return;
        const stops = Array.from(panel.querySelectorAll('button'));
        const edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
        if (root.document.activeElement !== edge) return;
        e.preventDefault();
        (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus();
      });
      s.add(K.pushEscape(leaveSheet));
      root.document.body.append(cover);
      sheet.fill();
      (body.querySelector('.is-now') || shut).focus({ preventScroll: true });
    }
    function closeSheet() { if (sheet) sheet.close(); }
    function leaveSheet() {
      closeSheet();
      if (chip.isConnected) chip.focus({ preventScroll: true });
    }
    b.on(chip, 'click', openSheet);

    // ---- keeping up -----------------------------------------------------------------------------------
    let page = box.parentNode;
    /** The app moved the frame to another page, or the screen turned or changed size. */
    function relocate() {
      const was = phone;
      phone = K.media(PHONE);
      if (was !== phone || page !== box.parentNode) { closeSheet(); pop.closeAll(); }
      page = box.parentNode;
      measured = -1;
      now = -1;
      place();
      follow();
    }
    let sizeFrame = 0;
    const resized = () => {
      if (!sizeFrame) sizeFrame = root.requestAnimationFrame(() => { sizeFrame = 0; relocate(); });
    };
    if (root.MutationObserver) {
      const eye = new root.MutationObserver((changes) => {
        // Our own anchor coming and going is no news.
        if (changes.some((r) => Array.from(r.addedNodes).concat(Array.from(r.removedNodes)).some((n) => n !== anchor))) soon();
      });
      eye.observe(box, { childList: true });
      const flags = new root.MutationObserver(soon);
      flags.observe(box, { subtree: true, attributes: true, attributeFilter: ['data-pinned', 'data-text'] });
      // The class changes just before or just after the move itself: look now and in the next frame.
      const moves = new root.MutationObserver(() => { if (page !== box.parentNode) relocate(); resized(); });
      moves.observe(root.document.body, { attributes: true, attributeFilter: ['class'] });
      b.add(() => [eye, flags, moves].forEach((m) => m.disconnect()));
    }
    if (root.ResizeObserver) {
      const size = new root.ResizeObserver(resized);
      size.observe(box);
      b.add(() => size.disconnect());
    }
    b.on(root, 'resize orientationchange', resized);
    b.on(box, 'nt-pins', soon);
    b.on(root, 'naota:i18n', () => { rebuild(true); K.relabel(anchor); if (sheet) K.relabel(sheet.body.parentNode); });
    K.onConnect.add(soon);
    b.add(() => K.onConnect.delete(soon));
    b.add(() => {
      root.clearTimeout(timer);
      if (frame) root.cancelAnimationFrame(frame);
      if (sizeFrame) root.cancelAnimationFrame(sizeFrame);
      closeSheet();
      setGutter(false);
      anchor.remove();
      chip.remove();
    });
    rebuild(true);
    return {
      rebuild: () => rebuild(false),
      jump,
      jumpToMessage: (mid) => jump(marks.findIndex((m) => m.msg.getAttribute('data-mid') === String(mid))),
      /** How many times the marks were drawn; stays still while an answer is being typed. */
      drawn: () => drawn,
      dispose: b.dispose,
    };
  }

  let live = null;
  /** Starts by itself when the page is ready; does nothing on a page with no chat. */
  function start() {
    const box = root.document && root.document.getElementById('chatArea');
    if (box && !live) live = create(box);
    return live;
  }
  function stop() { if (live) live.dispose(); live = null; }

  const api = {
    start, stop, create, readingLine, markAt, ticks,
    rebuild: () => live && live.rebuild(),
    jump: (i) => !!live && live.jump(i),
    jumpToMessage: (mid) => !!live && live.jumpToMessage(mid),
  };
  root.NaotaChatOutline = api;
  if (root.addEventListener) root.addEventListener('DOMContentLoaded', start, { once: true });
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
