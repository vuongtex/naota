// Webhook page, part 4 of 5: the list of runs and the page of one run.
(function (root) {
  'use strict';
  const { parts } = root.NaotaWebhooks;
  const { core } = parts;
  const { t, T, h, refresh, icon, btn, title, newLock, release, input, isEnter, isMap, list, num, pretty, show, block, clock, day, dayWord, sameDay, when,
    toneOf, toneIcon, stateWord, branchWord, outcome, runsOf, needsOwner, whyNot, say, verdict, plan } = core;

  const FILTERS = [['', 'wh.f_all'], ['needs_you', 'wh.f_needs_you'], ['failed,dead', 'wh.f_failed'], ['ran', 'wh.f_ran'], ['filtered,invalid,duplicate', 'wh.f_filtered']];
  const LIMIT = 20; // imposed
  const STEPS = 'received verified parsed filter duplicate duplicate_delivery ignored quarantined dispatch attempt receipt result notice'.split(' ');
  const URL = '/webhooks/events';

  /** Midnight at the start of a yyyy-mm-dd day on the owner's machine, moved by whole days. */
  function midnight(text, days) {
    const [y, m, d] = text.split('-').map(Number);
    return new Date(y, m - 1, d + days).getTime();
  }

  // ---- list of runs -----------------------------------------------------------

  parts.events = (cx, sh) => {
    // The webhook already carries its latest runs: the server is asked only when the owner wants others.
    const carried = () => runsOf(sh.hook).map((r) => ({ ...r, id: r.run_id, received_at: r.at }));
    const ev = {
      items: carried(), loaded: false, next: '', status: '', q: '', since: '', until: '', seq: 0, err: null, waiting: false, dates: false,
    };

    function fetchPage(before) {
      const p = new URLSearchParams({ hook: sh.hook.id, limit: LIMIT });
      if (ev.status) p.set('status', ev.status);
      if (ev.q) p.set('q', ev.q);
      if (ev.since) p.set('since', midnight(ev.since, 0) / 1000);
      if (ev.until) p.set('until', midnight(ev.until, 1) / 1000);
      if (before) p.set('before', before);
      return cx.call(`${URL}?${p}`);
    }
    /** Add only runs not there yet; tells whether anything was new. */
    function append(items, more) {
      const seen = new Set(items.map((x) => String(x.id)));
      const fresh = list(more).filter((x) => !seen.has(String(x.id)) && seen.add(String(x.id)));
      items.push(...fresh);
      return fresh.length > 0;
    }
    /** Read again as many runs as are on screen, then swap them in at once. */
    async function reload(want) {
      ev.seq += 1;
      const mine = ev.seq;
      ev.waiting = true;
      refresh(el);
      const items = [];
      let next = '';
      let r;
      let grew;
      do {
        r = await fetchPage(next);
        if (mine !== ev.seq) return;
        grew = r.ok && append(items, r.data.items);
        next = (r.ok && r.data.next) || '';
      } while (next && grew && items.length < want);
      ev.waiting = false;
      ev.err = r.ok ? null : whyNot(r, { strict: true });
      if (r.ok) Object.assign(ev, { items, next, loaded: true });
      refresh(el);
    }
    const filter = (change) => { Object.assign(ev, change); return reload(1); };

    async function more() {
      if (ev.waiting) return null;
      const mine = ev.seq;
      const r = await fetchPage(ev.next);
      if (mine !== ev.seq) return null;
      if (!r.ok) return { say: whyNot(r, { strict: true }) };
      if (!ev.loaded) ev.items = []; // the first page takes the place of the carried runs
      Object.assign(ev, { loaded: true, err: null });
      ev.next = append(ev.items, r.data.items) ? r.data.next || '' : '';
      refresh(el);
      return null;
    }

    function row(x) {
      const said = outcome(x);
      return h('button', { type: 'button', class: 'whk-run', 'data-k': `ev:${x.id}`, onclick: () => openRun(cx, sh, ev, x) },
        h('span', { class: `whk-disc whk-t-${toneOf(x)}` }, toneIcon(toneOf(x))),
        h('span', {}, clock(x.received_at)),
        h('span', {}, h('span', { class: `whk-status whk-cap whk-ink-${toneOf(x)}` }, stateWord(x)),
          said && h('span', { class: 'whk-two' }, Array.from(said.slice(0, 480)).slice(0, 240).join(''))),
        icon('chevron-right'));
    }
    function rows() {
      const out = [ev.err && say(ev.err, true)];
      if (!ev.items.length) out.push(ev.waiting ? h('p', {}, icon('loader-circle', 'whk-spin')) : !ev.err && h('p', { class: 'whk-none' }, T('wh.no_events')));
      let last = null;
      for (const x of ev.items) {
        if (last === null || !sameDay(last, x.received_at)) {
          last = x.received_at;
          const word = dayWord(last);
          out.push(title(word ? [word, ' ', h('span', {}, day(last))] : day(last), 'whk-day whk-up14'));
        }
        out.push(row(x));
      }
      return out;
    }

    const bulk = (path, field, word, ask) => async (st) => {
      if (ask && !cx.ask(ask)) return null;
      const r = await cx.call(`${URL}/${path}`, { hook: sh.hook.id });
      if (!r.ok) return { say: whyNot(r, { strict: true }) };
      cx.soon(() => release(st));
      return { say: T(word, { n: num(r.data[field]) }), hold: true };
    };

    const search = input({ type: 'search', class: null, placeholder: T('wh.f_q'), 'aria-label': T('wh.f_q'),
      onkeydown: (e) => { if (isEnter(e)) { e.preventDefault(); find(); } }, onblur: () => find() });
    const find = () => { if (search.value.trim() !== ev.q) filter({ q: search.value.trim() }); };
    const dateBox = (field, word) => {
      const box = input({ type: 'date', class: null, onchange: () => filter({ [field]: box.value }) });
      return h('label', {}, T(word), ' ', box);
    };

    const el = h('div', { 'aria-busy': () => ev.waiting },
      h('div', { class: 'whk-note', hidden: () => !needsOwner(sh.hook) }, icon('triangle-alert'), h('span', {}, T('wh.unknown_hint'))),
      h('div', { class: () => `whk-row whk-filters ${needsOwner(sh.hook) ? 'whk-up10' : ''}` }, FILTERS.map(([v, word]) => h('button', {
        type: 'button', class: 'whk-pick', 'aria-pressed': () => ev.status === v, onclick: () => { if (ev.status !== v) filter({ status: v }); },
      }, T(word)))),
      h('div', { class: 'whk-row whk-find whk-up8' },
        h('div', { class: 'whk-search whk-grow' }, icon('search'), search),
        btn(null, { icon: 'calendar', cls: 'whk-square', aria: T('wh.f_dates'), attrs: { 'aria-expanded': () => ev.dates },
          click: () => { ev.dates = !ev.dates; refresh(el); } }),
        h('a', { class: 'whk-btn whk-square', href: () => `${URL}/export?hook=${encodeURIComponent(sh.hook.id)}&format=csv`, download: true,
          'aria-label': T('wh.export'), title: T('wh.export') }, icon('download'))),
      h('div', { class: 'whk-row whk-dates whk-up8', hidden: () => !ev.dates }, dateBox('since', 'wh.f_since'), dateBox('until', 'wh.f_until')),
      h('div', { draw: rows }),
      // Its gap stays when the button goes, so the last run never touches the end of the box.
      h('div', { class: 'whk-more' }, btn(T('wh.more'), { k: 'more', cls: 'whk-ghost whk-wide', hide: () => ev.loaded && !ev.next, run: more })),
      h('div', { class: 'whk-row whk-up8', hidden: () => !num(sh.hook.failed) && !num(sh.hook.blocked) },
        btn(T('wh.close_failed'), { hide: () => !num(sh.hook.failed), run: bulk('close_failed', 'closed', 'wh.closed_n', 'wh.close_failed_confirm') }),
        btn(T('wh.retry_blocked'), { hide: () => !num(sh.hook.blocked), run: bulk('retry_blocked', 'queued', 'wh.retried_n') })));
    return {
      el,
      update() {
        if (ev.loaded || ev.waiting || ev.err) return reload(Math.max(1, ev.items.length));
        ev.items = carried();
        refresh(el);
        return null;
      },
    };
  };

  // ---- one run --------------------------------------------------------------------

  function openRun(cx, sh, ev, item) {
    const id = String(item.id);
    // Everything about this run lives here, so a late answer can never land on another one.
    const run = { item, d: null, err: null, raw: null, preview: null, tries: 0, seq: 0, lock: newLock(), approvals: new Map() };
    const now = () => {
      const x = { ...run.item, ...(run.d || {}) };
      // The detail has no state of its own: an older one must not contradict the newer status.
      if (run.d && !run.d.state && run.d.status && run.d.status !== run.item.status) x.state = null;
      return x;
    };
    async function pull() {
      run.seq += 1;
      const mine = run.seq;
      run.item = ev.items.find((x) => String(x.id) === id) || run.item;
      const r = await cx.call(`${URL}/${encodeURIComponent(id)}`);
      if (mine !== run.seq) return;
      if (r.ok) { run.d = isMap(r.data.event) ? r.data.event : {}; run.err = null; } else run.err = whyNot(r, { strict: true });
      refresh(el);
    }

    /** One decision about this run: ask, send, say so, then go back to a fresh list. */
    const decide = (path, body, o = {}) => async () => {
      if (o.ask && !cx.ask(o.ask)) return null;
      const r = await cx.call(`${URL}/${path}`, { id: item.id, ...body });
      if (!r.ok) return { say: whyNot(r, { strict: true }) };
      cx.soon(o.stay ? null : () => sh.pop(page));
      return { say: o.done && T(o.done), hold: true };
    };

    function buttons(status) {
      const { lock } = run;
      const has = (...names) => names.includes(status);
      return [
        has('failed', 'unknown', 'dead', 'blocked') && btn(T('wh.retry'), { k: 'retry', lock, run: decide('retry', {}, { ask: 'wh.retry_confirm', done: 'wh.retry_sent' }) }),
        has('unknown', 'waiting') && btn(T('wh.mark_done'), { k: 'done', icon: 'check', lock, run: decide('resolve', { outcome: 'done' }) }),
        has('failed', 'dead') && btn(T('wh.ev_settle'), { k: 'settle', lock, run: decide('resolve', { outcome: 'done', note: t('wh.ev_settle') }, { ask: 'wh.ev_settle_confirm' }) }),
        has('failed', 'dead') && btn(T('wh.ev_delete'), { k: 'drop', cls: 'whk-red', lock, run: decide('delete', {}, { ask: 'wh.ev_delete_confirm' }) }),
      ].filter(Boolean);
    }

    function step(s) {
      const detail = show(s.detail ?? undefined);
      const odd = s.step === 'quarantined' || /fail|error|unknown|timeout/i.test(detail);
      return h('li', { class: odd ? 'whk-odd' : '' }, h('span', { class: 'whk-dim' }, when(s.at)), ' ',
        h('b', {}, STEPS.includes(s.step) ? T(`wh.tl_${s.step}`) : show(s.step)), detail && ` · ${detail}`);
    }

    function branch(b) {
      const bad = b.status === 'failed' || b.status === 'unknown';
      const ref = isMap(b.receipt) && b.receipt.ref;
      if (!run.approvals.has(b.action_id)) run.approvals.set(b.action_id, newLock());
      const lock = run.approvals.get(b.action_id);
      const answer = (word, decision, done, cls) => btn(T(word), { k: `${decision}:${b.action_id}`, cls, lock,
        run: decide('approve', { action: b.action_id, decision }, { done, stay: true }) });
      return h('div', { class: `whk-branch ${bad ? 'whk-warn' : ''}` },
        h('div', {}, h('b', {}, show(b.action_id)), ` (${show(b.kind)}) · `, T(branchWord(b.status)), b.detail && ` · ${show(b.detail)}`, ref && ` · ${show(ref)}`),
        b.delivery_id && h('div', { class: 'whk-dim' }, T('wh.delivery'), ' ', h('code', { class: 'whk-mono' }, show(b.delivery_id))),
        b.status === 'approval' && h('div', { class: 'whk-row whk-up8' },
          answer('wh.approve', 'approve', 'wh.approved', 'whk-main'), answer('wh.reject', 'reject', 'wh.rejected', 'whk-ghost')));
    }

    function reasons(x) {
      const { trace } = x;
      const told = (v) => v != null && (typeof v !== 'object' || Object.keys(v).length > 0);
      if (!isMap(trace) || ![trace.filter, trace.schema, trace.mapping, trace.duplicate_of].some(told)) return null;
      const kind = { filtered: 'filtered', invalid: 'invalid', duplicate: 'duplicate' }[x.status]
        || { quarantined: 'invalid' }[x.state] || 'ran';
      return verdict({ decision: kind, reason: kind === 'ran' ? '' : x.error, trace, fields: x.fields });
    }

    async function viewRaw() {
      if (!cx.ask('wh.raw_confirm')) return null;
      const r = await cx.call(`${URL}/${encodeURIComponent(id)}?raw=1`);
      if (!r.ok) return { say: whyNot(r, { strict: true }) };
      run.raw = { payload: isMap(r.data.event) ? r.data.event.payload : null };
      refresh(el);
      return null;
    }
    function body(x) {
      if (x.payload == null && !run.raw) return null;
      const open = !!run.raw || x.masked === false;
      return h('details', { class: 'whk-up4', 'data-k': 'body' }, h('summary', {}, T(open ? 'wh.payload_raw' : 'wh.payload_masked')),
        block(pretty(run.raw ? run.raw.payload : x.payload), 'body-text', ''),
        !open && btn(T('wh.view_raw'), { k: 'raw', cls: 'whk-ghost', run: viewRaw }));
    }

    async function preview() {
      const r = await cx.call(`${URL}/replay`, { id: item.id });
      if (!r.ok) { run.preview = null; refresh(el); return { say: whyNot(r, { strict: true }) }; }
      run.preview = r.data;
      run.tries += 1; // a new preview gets a new, unlocked button
      refresh(el);
      return null;
    }
    function replay() {
      const p = run.preview;
      if (!p) return null;
      const names = list(p.may_repeat).map((x) => show(x)).join(', ');
      const runs = p.decision === 'run';
      const dup = p.duplicate_of;
      return h('div', { role: 'status' },
        !runs && h('p', { class: 'whk-warn whk-up10' }, T('wh.replay_no_run', { why: show(p.reason || p.decision) })),
        dup && h('p', { class: 'whk-warn whk-up10' }, T('wh.replay_dup', { id: show(dup) })),
        runs && !dup && [plan(p.deliveries),
          names && h('div', { class: 'whk-note' }, h('span', {}, T('wh.replay_repeat', { names }))),
          h('div', { class: 'whk-up10' }, btn(T('wh.replay_go'), { k: `go:${run.tries}`, cls: 'whk-main',
            run: decide('replay', { confirm: true, revision: p.revision }, { done: 'wh.replay_sent', stay: true }) }))]);
    }

    function view() {
      const x = now();
      const tone = toneOf(x);
      const said = outcome(x);
      const acts = buttons(x.status);
      const told = run.d && [
        list(x.timeline).length > 0 && h('div', { class: 'whk-up14' }, title(T('wh.timeline')), h('ol', { class: 'whk-steps whk-up8' }, list(x.timeline).map(step))),
        list(x.branches).map(branch), reasons(x), body(x)].flat().filter(Boolean);
      return [
        h('div', { class: 'whk-row whk-run-head' }, h('span', { class: `whk-disc whk-disc-big whk-t-${tone}` }, toneIcon(tone)),
          h('div', { class: 'whk-grow' }, h('div', { class: `whk-status whk-cap whk-ink-${tone}` }, stateWord(x)),
            h('div', { class: 'whk-dim' }, `${clock(x.received_at)} · ${[dayWord(x.received_at), day(x.received_at)].filter(Boolean).join(' ')}`))),
        said && h('div', { class: 'whk-said whk-up10', tabindex: '0', 'data-k': 'said' }, said),
        acts.length > 0 && h('div', { class: 'whk-row whk-up10' }, acts),
        run.err && h('p', { class: 'whk-warn whk-up10' }, run.err),
        !run.d && !run.err && h('p', { class: 'whk-up10' }, icon('loader-circle', 'whk-spin')),
        told && (told.length ? told : h('p', { class: 'whk-dim whk-up10' }, T('wh.no_detail'))),
        h('div', { class: 'whk-up6' }, btn(T('wh.replay'), { k: 'replay', cls: 'whk-ghost', run: preview })),
        replay()];
    }
    const el = h('div', { draw: view });
    const page = sh.push({ el, update: pull }, 'wh.back_events', `ev:${id}`);
    pull();
  }
})(typeof window !== 'undefined' ? window : globalThis);
