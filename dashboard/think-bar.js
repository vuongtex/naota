// Thinking level slider: draws the bar and reports the choice. Saving is the host's job.
(() => {
  'use strict';

  const root = typeof window === 'undefined' ? globalThis : window;

  // Codes are stored on customers' machines: never rename or reorder them.
  // Keys are spelled out in full so the dictionary scanner can find them.
  const NAME_KEYS = {
    off: 'thinkbar.level.off',
    low: 'thinkbar.level.low',
    medium: 'thinkbar.level.medium',
    high: 'thinkbar.level.high',
    xhigh: 'thinkbar.level.xhigh',
    ultra: 'thinkbar.level.ultra',
  };
  const LEVELS = Object.freeze(Object.keys(NAME_KEYS));
  const LAST = LEVELS.length - 1;
  const DEFAULT_RECOMMENDED = 'medium';

  const BUILT_IN_PROVIDER = 'antigravity-cli';
  const BUILT_IN_SUFFIX = /-(minimal|low|medium|high|xhigh|max)$/i;
  const SUFFIX_ALIASES = { minimal: 'low', max: 'ultra' };

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const BOLT_PATH = 'M9 1 3 9h4l-1 6 7-9H8z';
  const SPARKS_PER_GAP = 3;
  const SPARK_PHASE_STEP_S = 0.4;

  const t = (key) => (typeof root.t === 'function' ? root.t(key) : key);
  const known = (level, fallback) => (LEVELS.includes(level) ? level : fallback);
  const nameOf = (level) => t(NAME_KEYS[known(level, LEVELS[0])]);

  /** Level a model carries in its own name, or null when the level is free to choose. */
  function builtInLevel(provider, model) {
    if (provider !== BUILT_IN_PROVIDER) return null;
    const match = BUILT_IN_SUFFIX.exec(String(model ?? '').trim());
    if (!match) return null;
    const suffix = match[1].toLowerCase();
    return SUFFIX_ALIASES[suffix] || suffix;
  }

  function el(tag, className, parent) {
    const node = document.createElement(tag);
    node.className = className;
    if (parent) parent.append(node);
    return node;
  }

  // Drawn here, nothing is fetched. Decorative: the label beside it already names the switch.
  function boltIcon(parent) {
    const svg = document.createElementNS(SVG_NS, 'svg');
    const attrs = { class: 'nthink-bolt', viewBox: '0 0 16 16', 'aria-hidden': 'true', focusable: 'false' };
    Object.entries(attrs).forEach(([name, value]) => svg.setAttribute(name, value));
    const path = document.createElementNS(SVG_NS, 'path');
    path.setAttribute('d', BOLT_PATH);
    svg.append(path);
    parent.append(svg);
  }

  let serial = 0;

  /**
   * options: level, provider, model, recommended, onChange(level),
   *          fast: { on, supported, note: string | (state) => string }, onFast(on)
   */
  function mount(host, options) {
    const state = { ...options };
    state.level = known(state.level, LEVELS[0]);
    state.fast = state.fast ? { ...state.fast } : null;
    const id = `nthink-${++serial}`;
    let drag = null;
    let dead = false;

    const box = el('div', 'nthink');

    const fastRow = el('div', 'nthink-fast', box);
    const fastButton = el('button', 'nthink-switch', fastRow);
    fastButton.type = 'button';
    fastButton.setAttribute('role', 'switch');
    fastButton.setAttribute('aria-describedby', `${id}-note`);
    const fastHead = el('span', 'nthink-switch-label', fastButton);
    boltIcon(fastHead);
    const fastLabel = el('span', '', fastHead);
    el('span', 'nthink-switch-knob', fastButton);
    const fastNote = el('div', 'nthink-note', fastRow);
    fastNote.id = `${id}-note`;

    const head = el('div', 'nthink-head', box);
    const title = el('span', 'nthink-title', head);
    const current = el('span', 'nthink-current', head);

    const free = el('div', 'nthink-free', box);
    const slider = el('div', 'nthink-slider', free);
    slider.tabIndex = 0;
    slider.setAttribute('role', 'slider');
    slider.setAttribute('aria-valuemin', '0');
    slider.setAttribute('aria-valuemax', String(LAST));
    slider.setAttribute('aria-describedby', `${id}-hint`);
    // The rail is inset by half a thumb; every position on it is a percentage,
    // so resizing or starting out hidden needs no recalculation.
    const rail = el('div', 'nthink-rail', slider);
    const fill = el('div', 'nthink-fill', rail);
    // Fast mode sparks sit inside the fill, one group per gap between levels:
    // the fill clips them, so the unfilled part can never show one.
    const sparkGroups = LEVELS.slice(1).map((_, gap) => {
      const group = el('span', 'nthink-sparks', fill);
      for (let i = 0; i < SPARKS_PER_GAP; i++) {
        const spark = el('i', 'nthink-spark', group);
        spark.style.left = `${((i + 0.5) / SPARKS_PER_GAP) * 100}%`;
        // Out of step with its neighbours, so the sparks twinkle instead of blinking together.
        spark.style.animationDelay = `${-(gap * SPARKS_PER_GAP + i) * SPARK_PHASE_STEP_S}s`;
      }
      return group;
    });
    const ticks = LEVELS.map((_, index) => {
      const tick = el('span', 'nthink-tick', rail);
      tick.style.left = `${(index / LAST) * 100}%`;
      return tick;
    });
    const thumb = el('div', 'nthink-thumb', rail);
    const ends = el('div', 'nthink-ends', free);
    const faster = el('span', 'nthink-end', ends);
    const deeper = el('span', 'nthink-end', ends);
    const hint = el('div', 'nthink-hint', free);
    hint.id = `${id}-hint`;

    const lockText = el('div', 'nthink-lock', box);

    const locked = () => builtInLevel(state.provider, state.model);
    const fastActive = () => Boolean(state.fast && state.fast.supported && state.fast.on);

    function drawFast() {
      if (dead) return;
      fastRow.hidden = !state.fast;
      box.classList.toggle('is-live', fastActive());
      const lit = fastActive() ? LEVELS.indexOf(state.level) : 0;
      sparkGroups.forEach((group, gap) => { group.hidden = gap >= lit; });
      if (!state.fast) return;
      const supported = Boolean(state.fast.supported);
      const { note } = state.fast;
      fastLabel.textContent = t('thinkbar.fast');
      fastButton.setAttribute('aria-checked', String(fastActive()));
      fastButton.setAttribute('aria-disabled', String(!supported));
      const text = typeof note === 'function' ? note({ on: fastActive(), supported }) : note;
      fastNote.textContent = text ?? '';
    }

    function draw() {
      const fixed = locked();
      const index = LEVELS.indexOf(state.level);
      const recommended = known(state.recommended, DEFAULT_RECOMMENDED);
      drawFast();

      title.textContent = t('thinkbar.title');
      current.textContent = nameOf(fixed || state.level);
      free.hidden = Boolean(fixed);
      lockText.hidden = !fixed;
      lockText.textContent = fixed ? t('thinkbar.locked') : '';
      if (fixed) {
        drag = null;
        return;
      }

      slider.setAttribute('aria-label', t('thinkbar.title'));
      slider.setAttribute('aria-valuenow', String(index));
      slider.setAttribute('aria-valuetext', nameOf(state.level));
      thumb.style.left = fill.style.width = `${(index / LAST) * 100}%`;
      ticks.forEach((tick, i) => {
        tick.classList.toggle('is-passed', i <= index);
        tick.classList.toggle('is-recommended', LEVELS[i] === recommended);
      });
      faster.textContent = t('thinkbar.faster');
      deeper.textContent = t('thinkbar.deeper');
      const hints = [];
      if (state.level === recommended) hints.push(t('thinkbar.recommended'));
      if (index === LAST) hints.push(t('thinkbar.deepest'));
      hint.textContent = hints.join('. ');
    }

    // Only the customer's own actions come through here, so only they are reported.
    function choose(index) {
      const level = LEVELS[Math.min(LAST, Math.max(0, index))];
      if (dead || level === state.level) return;
      state.level = level;
      draw();
      if (state.onChange) state.onChange(level);
    }

    function chooseAt(event) {
      const { left, width } = rail.getBoundingClientRect();
      const index = Math.round(((event.clientX - left) / width) * LAST);
      if (width > 0 && !Number.isNaN(index)) choose(index);
    }

    function endDrag() {
      drag = null;
    }

    slider.addEventListener('pointerdown', (event) => {
      if (dead || event.button > 0 || (drag && drag.id !== event.pointerId)) return;
      // A finger may only be starting a page scroll: wait until its intent is clear.
      const waiting = event.pointerType === 'touch';
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY, waiting };
      try {
        slider.setPointerCapture(event.pointerId);
      } catch {
        // The pointer is already gone; a plain press still works.
      }
      if (!waiting) chooseAt(event);
    });

    slider.addEventListener('pointermove', (event) => {
      if (!drag || event.pointerId !== drag.id) return;
      // The release can be missed when the panel is hidden mid-drag.
      if (event.pointerType === 'mouse' && event.buttons === 0) {
        endDrag();
        return;
      }
      if (drag.waiting) {
        const across = Math.abs(event.clientX - drag.x);
        if (Math.abs(event.clientY - drag.y) >= across) return;
        drag.waiting = false;
      }
      chooseAt(event);
    });

    slider.addEventListener('pointerup', (event) => {
      if (!drag || event.pointerId !== drag.id) return;
      const tapped = drag.waiting;
      endDrag();
      if (tapped) chooseAt(event);
    });

    slider.addEventListener('pointercancel', (event) => {
      if (drag && event.pointerId === drag.id) endDrag();
    });

    slider.addEventListener('lostpointercapture', (event) => {
      // Touch first captures to a child; losing that one is not the end of the drag.
      if (drag && event.pointerId === drag.id && event.target === slider) endDrag();
    });

    slider.addEventListener('keydown', (event) => {
      // Alt+Left and friends belong to the browser.
      if (dead || event.altKey || event.ctrlKey || event.metaKey) return;
      const index = LEVELS.indexOf(state.level);
      const target = {
        ArrowRight: index + 1,
        ArrowUp: index + 1,
        ArrowLeft: index - 1,
        ArrowDown: index - 1,
        Home: 0,
        End: LAST,
      }[event.key];
      if (target === undefined) return;
      event.preventDefault();
      choose(target);
    });

    fastButton.addEventListener('click', () => {
      if (dead || !state.fast || !state.fast.supported) return;
      const on = !state.fast.on;
      state.fast.on = on;
      drawFast();
      if (state.onFast) state.onFast(on);
    });
    // A note given as a function may have a newer answer by the time it is read.
    fastRow.addEventListener('pointerenter', drawFast);
    fastButton.addEventListener('focus', drawFast);

    draw();
    host.append(box);
    root.addEventListener('naota:i18n', draw);

    return {
      /** Change any option from outside; never reported back. `fast` is merged, null removes it. */
      update(patch) {
        if (dead) return;
        const { fast } = state;
        Object.assign(state, patch);
        state.level = known(state.level, LEVELS[0]);
        state.fast = state.fast ? { ...fast, ...state.fast } : null;
        draw();
      },
      focus() {
        if (dead) return;
        if (!locked()) slider.focus();
        else if (state.fast) fastButton.focus();
      },
      destroy() {
        if (dead) return;
        dead = true;
        endDrag();
        root.removeEventListener('naota:i18n', draw);
        box.remove();
      },
    };
  }

  root.NaotaThinkBar = Object.freeze({
    LEVELS,
    nameOf,
    levels: () => LEVELS.map((id) => ({ id, name: nameOf(id) })),
    builtInLevel,
    mount,
  });
})();
