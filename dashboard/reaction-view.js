/* Draws reactions: the corner button with its strip of six, the assistants' pill, the failure line.
   The team page gets the same drawing with its own class names and handles the clicks itself. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const C = root.NaotaReactionCore || require('./reaction-core.js');

  const CORNER = '.nmsg-rx';
  const STRIP = '.nmsg-rx-strip';
  const BUTTON = '.nmsg-rx-btn';
  const PICK = '.nmsg-rx-pick';
  const PILL = '.nmsg-ag';

  function pick(r, o) {
    const el = K.make('button', 'nmsg-rx-pick', { 'data-nmsg-value': r.value, 'aria-pressed': r.value === o.value ? 'true' : 'false' }, r.emoji);
    if (o.skin === 'team') {
      el.classList.add('tm-rx-pick');
      el.setAttribute('data-react', r.value);
      el.setAttribute('data-mid', o.mid);
    }
    return K.label(el, [r.key]);
  }
  const picks = (o) => C.list().map((r) => pick(r, o));
  /** The six in one always-open row across a panel that has its own frame. */
  const panel = (o) => K.label(K.make('div', 'nmsg-rx-panel', { role: 'group' }, ...picks({ skin: 'team', mid: o.mid, value: C.valueOf(o.value) })),
    ['nmsg.react_group'], 'aria-label');

  function drawFace(btn, value) {
    btn.setAttribute('data-nmsg-now', value);
    btn.setAttribute('aria-pressed', value ? 'true' : 'false');
    btn.replaceChildren(value ? K.make('span', '', { 'aria-hidden': 'true' }, C.emojiOf(value)) : K.icon('thumbs-up'));
    const name = [value ? C.keyOf(value) : 'nmsg.react.like'];
    return K.labels(btn, { title: name, 'aria-label': value ? ['nmsg.react_undo', { name }] : name });
  }

  /** o: {skin: 'chat' | 'team', mid, value, last}. */
  function corner(o) {
    const value = C.valueOf(o.value);
    const btn = drawFace(K.make('button', 'nmsg-rx-btn', { 'aria-expanded': 'false' }), value);
    const strip = K.make('div', 'nmsg-rx-strip', { role: 'group', hidden: true });
    const el = K.make('div', 'nmsg-rx', null, btn, K.label(strip, ['nmsg.react_group'], 'aria-label'));
    if (o.skin === 'team') {
      el.classList.add('tm-rx');
      btn.classList.add('tm-rx-btn');
      btn.setAttribute('data-rx-toggle', o.mid);
      strip.append(...picks({ skin: o.skin, mid: o.mid, value }));
    }
    if (value) el.classList.add('has-value');
    if (o.last) el.classList.add('is-last');
    return el;
  }

  /** Update a corner in place, so an open strip and the keyboard stay where they are. */
  function paint(el, o) {
    const btn = el.querySelector(BUTTON);
    if (o.value !== undefined) {
      const value = C.valueOf(o.value);
      if (btn.getAttribute('data-nmsg-now') !== value) drawFace(btn, value);
      el.classList.toggle('has-value', !!value);
      el.querySelectorAll(PICK).forEach((p) => {
        p.setAttribute('aria-pressed', p.getAttribute('data-nmsg-value') === value ? 'true' : 'false');
      });
    }
    if (o.last !== undefined) el.classList.toggle('is-last', o.last);
    if (o.busy !== undefined) {
      el.classList.toggle('is-busy', o.busy);
      btn.setAttribute('aria-disabled', o.busy ? 'true' : 'false');
    }
  }

  // ---- the assistants' pill --------------------------------------------------------------
  const whyOf = (row) => row.reasons.map((r) => [C.reasonKey(r)]).concat(row.comment);
  function spoken(row) {
    const what = { join: ', ', of: [row.value && [C.keyOf(row.value)]].concat(whyOf(row)) };
    return row.name ? ['nmsg.agent_row', { name: row.name, what }] : what;
  }
  /** The pill with its card, or null when nobody reacted. `onAnswer` leaves room for the corner. */
  function agentPill(reactions, onAnswer) {
    const sum = C.summary(reactions);
    if (!sum.total) return null;
    const btn = K.make('button', 'nmsg-ag-btn', { 'aria-expanded': 'false' },
      ...(sum.top.length ? sum.top.map((v) => K.make('span', '', { 'aria-hidden': 'true' }, C.emojiOf(v))) : [K.icon('message-circle')]),
      K.make('span', 'nmsg-ag-total', { 'aria-hidden': 'true' }, String(sum.total)));
    // The button says it all once; the card repeats it for the eyes only.
    K.label(btn, ['nmsg.agents', { total: sum.total, list: { join: '; ', of: sum.rows.map(spoken) } }], 'aria-label');
    const card = K.make('div', 'nmsg-ag-card', { hidden: true, 'aria-hidden': 'true' });
    for (const row of sum.rows) {
      const why = (row.reasons.length || row.comment) && K.label(K.make('div', 'nmsg-ag-why'), { join: ', ', of: whyOf(row) }, 'text');
      card.append(K.make('div', 'nmsg-ag-row', null,
        K.make('span', 'nmsg-ag-emoji', null, C.emojiOf(row.value)),
        K.make('div', 'nmsg-ag-who', null, K.make('div', '', null, row.name), why || null)));
    }
    return K.make('div', 'nmsg-ag' + (onAnswer ? ' is-answer' : ''), null, btn, card);
  }

  /** Put, replace or take away the pill on one of the owner's messages. */
  function paintAgents(msg, bubble, reactions) {
    msg.querySelectorAll('.nmsg-ag-zone').forEach((el) => el.remove());
    const pill = bubble && agentPill(reactions);
    if (pill) bubble.after(K.make('div', 'nmsg-ag-zone', null, pill));
  }

  // ---- failure line --------------------------------------------------------------------------
  /** `holder` is the zone under the bubble, `text` a label. No `retry` means trying again cannot help. */
  function paintError(holder, text, retry) {
    holder.querySelectorAll('.nmsg-err').forEach((el) => el.remove());
    if (!text) return;
    const line = K.make('div', 'nmsg-err', { role: 'status' }, K.label(K.make('span'), text, 'text'));
    if (retry) {
      const b = K.label(K.make('button', 'nmsg-err-retry'), ['nmsg.retry'], 'text');
      b.addEventListener('click', retry);
      line.append(b);
    }
    holder.append(line);
  }

  /**
   * Opening and closing for every corner and pill inside `scope`.
   * o: {bounds, onCorner(cornerEl), onPick(cornerEl, value)}; leave the two out when the page handles clicks.
   */
  function attach(scope, o) {
    const opts = o || {};
    const bounds = () => opts.bounds || (scope.nodeType === 9 ? scope.documentElement : scope);
    const busy = (h) => h.classList.contains('is-busy');
    const corners = K.pops(scope, {
      host: CORNER,
      trigger: BUTTON,
      panel: STRIP,
      closeMs: 500,
      fadeMs: 160,
      // Pressed, then redrawn by the page under the same mouse: still the same corner.
      key(h) {
        const team = h.querySelector(BUTTON).getAttribute('data-rx-toggle');
        const msg = team ? null : h.closest('[data-mid]');
        return team || (msg && msg.getAttribute('data-mid'));
      },
      blocked: busy,
      click(h) {
        if (opts.onCorner && !busy(h)) opts.onCorner(h);
        return 'close';
      },
      onOpen(h, strip) {
        if (!strip.childNodes.length) {
          strip.append(...picks({ value: h.querySelector(BUTTON).getAttribute('data-nmsg-now') }));
        }
        K.fit(strip, h, bounds());
      },
    });
    const pills = K.pops(scope, {
      host: PILL, trigger: '.nmsg-ag-btn', panel: '.nmsg-ag-card', closeMs: 150, fadeMs: 120, onOpen: (h, card) => K.fit(card, h, bounds()),
    });
    const b = K.bag();
    b.on(scope, 'click', (e) => {
      const p = e.target.closest && e.target.closest(PICK);
      const h = p && p.closest(CORNER);
      if (!h) return;
      corners.done(h);
      if (opts.onPick && !busy(h)) opts.onPick(h, p.getAttribute('data-nmsg-value'));
    });
    return {
      openStrip: (h) => corners.open(h, 'hold'),
      closeAll() { corners.closeAll(); pills.closeAll(); },
      dispose() { b.dispose(); corners.dispose(); pills.dispose(); },
    };
  }

  /** The same pieces as HTML strings, with or without a page. */
  const html = {
    corner: (o) => K.html(() => corner(Object.assign({ skin: 'team' }, o))),
    panel: (o) => K.html(() => panel(o)),
    agentPill: (reactions, onAnswer) => K.html(() => agentPill(reactions, onAnswer)),
  };

  const api = { corner, paint, panel, agentPill, paintAgents, paintError, html, attach };
  root.NaotaReactionView = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
