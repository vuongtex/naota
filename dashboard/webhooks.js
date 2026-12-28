// Webhook page, part 5 of 5 (loaded last): the overview, the dialog, the health pane, mount and unmount.
(function (root) {
  'use strict';
  const face = root.NaotaWebhooks;
  const { parts } = face;
  const { core } = parts;
  const { READ_MS, t, T, h, keyed, keyOf, refresh, icon, info, btn, title, seg, copyBtn, list, num, show, nowSec, when,
    TONE_OF, toneOf, stateWord, statusWord, runsOf, needsOwner, lamp, lampOf, chip, jobLine, request, whyNot, say } = core;

  // ---- health pane ------------------------------------------------------------------

  const MB = 1024 * 1024;
  const dash = (v) => (v == null ? '-' : String(v));
  const pair = (a, b, f) => (a == null && b == null ? '-' : `${f(a)} / ${f(b)}`);
  const span = (sec) => (sec == null ? '-' : sec < 120 ? `${Math.round(sec * 10) / 10} s` : `${Math.round(sec / 60)} min`);
  const mb = (bytes) => (bytes == null ? '-' : (bytes / MB).toFixed(1));
  const ms = (v) => (v == null ? '-' : Math.round(v));

  function health(cx, sh) {
    let data = null;
    let err = null;
    let seq = 0;
    async function pull() {
      seq += 1;
      const mine = seq;
      const r = await cx.call(`/webhooks/health?hook=${encodeURIComponent(sh.hook.id)}`);
      if (mine !== seq) return;
      if (r.ok) data = r.data.health || {};
      err = r.ok ? null : whyNot(r);
      refresh(el);
    }
    function groups(d) {
      const plain = (name) => [dash(d[name])];
      const alert = (name) => [dash(d[name]), num(d[name]) !== 0];
      const errors = list(d.errors_by_target);
      const speed = pair(d.ack_p50_ms, d.ack_p95_ms, ms);
      return [
        ['wh.hg_flow', { 'wh.h_received': plain('received'), 'wh.h_matched': plain('matched'), 'wh.h_ignored': plain('ignored'), 'wh.h_quarantined': alert('quarantined'),
          'wh.h_duplicates': [pair(d.duplicate_deliveries, d.duplicate_business, dash)] }],
        ['wh.hg_wait', { 'wh.h_backlog': plain('backlog'), 'wh.h_oldest': [span(d.oldest_open_age_s), d.oldest_open_age_s > 3600], 'wh.h_retry': plain('retry_wait'),
          'wh.h_dead': alert('dead'), 'wh.h_unknown': alert('unknown'), 'wh.h_blocked': alert('blocked') }],
        ['wh.hg_speed', { 'wh.h_ack': [speed === '-' ? speed : `${speed} ms`], 'wh.h_processing': [pair(d.processing_p50_s, d.processing_p95_s, span)],
          'wh.h_ai': plain('ai_calls'), ...(errors.length ? { 'wh.h_errors': [errors.map((e) => `${show(e.action_id)} (${show(e.kind)}) ${show(e.n)}`).join(', '), true] } : {}) }],
        ['wh.hg_store', { 'wh.h_sql_busy': alert('sql_busy'),
          'wh.h_db': [d.db_bytes == null ? '-' : `${mb(d.db_bytes)} MB + WAL ${mb(d.wal_bytes)} MB / ${mb(d.cap)} MB`, d.level != null && d.level !== 'ok'] }],
      ];
    }
    const el = h('div', { draw: () => [
      h('p', { class: 'whk-dim whk-up6' }, T('wh.h_note')),
      err && say(err, true),
      !data && !err && h('p', { class: 'whk-up10' }, icon('loader-circle', 'whk-spin')),
      data && groups(data).map(([name, cells]) => [title(T(name), 'whk-small-title whk-up14'), h('div', { class: 'whk-cells whk-up8' }, Object.entries(cells).map(([word, [value, warn]]) => h('div', {
        class: `whk-cell ${warn ? 'whk-cell-warn' : ''}` }, h('span', { class: 'whk-dim' }, T(word)), h('b', {}, value))))]),
    ] });
    return { el, shown: pull, update: () => (el.hidden ? null : pull()) };
  }

  const lastAt = (w) => w.last_at || (runsOf(w)[0] || {}).at;

  // ---- the dialog ---------------------------------------------------------------------

  const TABS = [['events', 'wh.tab_events'], ['cfg', 'wh.tab_cfg'], ['health', 'wh.tab_health']];
  const MAKE = { events: parts.events, cfg: parts.config, health };
  const FOCUSABLE = 'button, a[href], input, select, textarea, summary, pre[tabindex]';

  /** hook = null opens the create form. */
  function openSheet(cx, hook, opener, tab) {
    const sh = { hook, alive: true, page: null, tab: null, panes: {} };
    const box = h('div', { class: 'whk-sheet', role: 'dialog', 'aria-modal': true, 'aria-labelledby': 'whk-title', tabindex: '-1' });
    const back = h('div', { class: 'whk-page whk-back' }, box);
    const main = h('div', {});
    const body = h('div', { class: 'whk-body' }, main);
    const overflow = document.body.style.overflow;

    function headline() {
      const { hook: w } = sh;
      if (!w) return h('h2', { id: 'whk-title' }, icon('webhook'), ' ', T('wh.add'));
      const last = runsOf(w)[0];
      return h('div', { class: 'whk-headline' }, lamp(w), h('div', { class: 'whk-grow' },
        h('h2', { id: 'whk-title' }, icon('webhook'), ' ', show(w.name)),
        h('div', { class: 'whk-row whk-sub' }, chip(w), h('span', { class: 'whk-last whk-dim' }, icon('clock'), h('span', {}, lastRun(w, last))),
          num(w.count) > 0 && h('span', { class: 'whk-dim' }, T('wh.count', { n: w.count })))));
    }
    const lastRun = (w, last) => (lastAt(w) ? () => t('wh.last_run', { time: when(lastAt(w)), status: statusWord(w.last_status || (last && last.status)) }) : T('wh.never_run'));
    function breakers() {
      const open = list(sh.hook && sh.hook.breakers).filter((b) => num(b.open_until) > nowSec());
      const names = [...new Set(open.map((b) => show(b.action)))].join(', ');
      return names && h('div', { class: 'whk-note whk-up10' }, icon('triangle-alert'), h('span', {}, T('wh.breaker_open', { names })));
    }
    const closeBtn = btn(null, { icon: 'x', cls: 'whk-close', aria: T('wh.close'), click: () => sh.close() });
    const tabs = h('div', { class: 'whk-up10', hidden: () => !sh.hook },
      seg(TABS.map(([v, word]) => ({ v, label: T(word) })), () => sh.tab, (v) => sh.show(v), { k: 'tab', cls: 'whk-seg-full' }));
    const head = h('div', { class: 'whk-head' }, h('div', { class: 'whk-grab', 'aria-hidden': 'true' }),
      h('div', { class: 'whk-headline' }, h('div', { class: 'whk-grow', draw: headline }), closeBtn), h('div', { draw: breakers }), tabs);
    core.add(box, [head, body]);

    /** Take the page away without touching scroll or focus. */
    function drop() {
      if (sh.page) sh.page.frame.remove();
      sh.page = null;
      main.hidden = false;
    }
    sh.show = (name) => {
      drop();
      sh.tab = name;
      if (!sh.panes[name]) {
        sh.panes[name] = MAKE[name](cx, sh);
        main.appendChild(sh.panes[name].el);
      }
      for (const [k, pane] of Object.entries(sh.panes)) pane.el.hidden = k !== name;
      if (sh.panes[name].shown) sh.panes[name].shown();
      refresh(tabs);
      body.scrollTop = 0;
    };
    /** Put a page over the three panes; `from` is the data-k of the button that opened it. */
    sh.push = (page, word, from) => {
      const frame = h('div', {}, btn(T(word), { icon: 'chevron-left', cls: 'whk-return', k: 'back', click: () => sh.back() }), h('div', { class: 'whk-up8' }, page.el));
      Object.assign(page, { frame, from, top: body.scrollTop });
      sh.page = page;
      main.hidden = true;
      body.appendChild(frame);
      body.scrollTop = 0;
      // The button just pressed is hidden now; the close button is where the dialog itself starts.
      (page.first || closeBtn).focus();
      return page;
    };
    /** Leave this page, unless the owner already did. */
    sh.pop = (page) => {
      if (!sh.alive || !page || sh.page !== page) return;
      drop();
      body.scrollTop = page.top;
      (keyed(main).find((n) => keyOf(n) === page.from) || box).focus({ preventScroll: true });
    };
    sh.back = () => (sh.page ? sh.pop(sh.page) : sh.close());
    /** New data for the open webhook: every word is read again, no box is rebuilt. */
    sh.refresh = (lang) => {
      if (sh.hook) sh.hook = cx.find(sh.hook.id) || sh.hook;
      const inside = back.contains(document.activeElement);
      refresh(back, lang);
      if (inside && !back.contains(document.activeElement)) box.focus({ preventScroll: true });
    };
    sh.update = async () => {
      if (sh.hook && !cx.find(sh.hook.id)) { sh.close(); return; }
      sh.refresh();
      await Promise.all(Object.values(sh.panes).map((p) => p.update && p.update()));
      if (sh.page && sh.page.update) await sh.page.update();
    };

    function onKey(e) {
      if (e.key === 'Escape' && !e.isComposing) {
        e.preventDefault();
        e.stopPropagation();
        sh.back();
      } else if (e.key === 'Tab') {
        const stops = Array.from(box.querySelectorAll(FOCUSABLE)).filter((n) => !n.disabled && !hiddenIn(n));
        const at = stops.indexOf(document.activeElement);
        const edge = e.shiftKey ? 0 : stops.length - 1;
        if (at !== -1 && at !== edge) return;
        e.preventDefault();
        if (stops.length) stops[e.shiftKey ? stops.length - 1 : 0].focus();
      }
    }
    function hiddenIn(n) {
      for (let x = n; x && x !== box; x = x.parentNode) {
        if (x.hidden) return true;
        if (x.tagName === 'DETAILS' && !x.open && n.tagName !== 'SUMMARY') return true;
      }
      return false;
    }
    // Selecting text and letting go outside must not count as a tap outside.
    let pressedInside = false;
    back.addEventListener('pointerdown', (e) => { pressedInside = e.target !== back; });
    back.addEventListener('click', (e) => { if (e.target === back && !pressedInside) sh.close(); });

    sh.close = (quiet) => {
      if (!sh.alive) return;
      sh.alive = false;
      cx.sheet = null;
      document.removeEventListener('keydown', onKey, true);
      document.body.style.overflow = overflow;
      back.remove();
      if (!quiet) cx.focusBack(opener);
    };

    cx.sheet = sh;
    document.body.appendChild(back);
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onKey, true);
    if (hook) {
      closeBtn.focus();
      sh.show(tab || (num(hook.count) > 0 || runsOf(hook).length || needsOwner(hook) ? 'events' : 'cfg'));
    } else {
      const form = parts.form(cx, sh, null);
      main.appendChild(form.el);
      form.first.focus();
    }
    return sh;
  }

  // ---- the overview --------------------------------------------------------------------

  const attention = (hook) => needsOwner(hook) || num(hook.failed) > 0;
  const VIEWS = [['all', 'wh.v_all', () => true], ['need', 'wh.v_need', attention], ['paused', 'wh.v_paused', (w) => lampOf(w) !== 'on']];

  function curlFor({ hook, token }) {
    // Inside single quotes a shell reads nothing but the quote itself, so only that one needs care.
    const q = (s) => `'${String(s ?? '').replace(/'/g, "'\\''")}'`;
    return `curl -X POST ${q(hook.url)} -H ${q(`Authorization: Bearer ${token}`)} -H 'Content-Type: application/json' -d '{"name":"Lan","phone":"0901"}'`;
  }

  function overview(cx) {
    const { S } = cx;
    const hooks = () => list(S.hooks);
    const part = (v) => hooks().filter(VIEWS.find((x) => x[0] === v)[2]);

    function strip() {
      const d = S.health || {};
      const sum = (f) => hooks().reduce((n, w) => n + f(w), 0);
      const need = sum((w) => num(w.unknown) + num(w.blocked));
      const errs = d.dead == null && !d.errors_by_target ? null : num(d.dead) + list(d.errors_by_target).reduce((n, e) => n + num(e.n), 0);
      const known = (v) => (S.hooks ? v : '-');
      const cell = (value, word, cls) => h('div', { class: `whk-stat ${cls || ''}` }, h('b', {}, value), h('span', {}, T(word)));
      return [cell(known(`${sum((w) => (lampOf(w) === 'on' ? 1 : 0))}/${hooks().length}`), 'wh.s_on'), cell(dash(d.received), 'wh.s_24h'),
        cell(known(need), 'wh.s_need', need && 'whk-stat-warn'), cell(dash(errs), 'wh.s_err', errs && 'whk-stat-bad')];
    }
    function alarm() {
      const need = hooks().filter(needsOwner);
      if (!need.length) return null;
      const n = need.reduce((sum, w) => sum + Math.max(1, num(w.unknown) + num(w.blocked)), 0);
      const see = btn(T('wh.see'), { k: 'see', cls: 'whk-small', click: () => openSheet(cx, need[0], see, 'events') });
      return h('div', { class: 'whk-note whk-alarm' }, icon('triangle-alert'), h('div', { class: 'whk-grow' },
        h('b', { class: 'whk-line' }, T('wh.alert_need', { n })), h('span', { class: 'whk-line whk-cut whk-soft' }, need.map((w) => show(w.name)).join(', '))), see);
    }
    function secret() {
      if (!S.secret) return null;
      const line = curlFor(S.secret);
      const code = (s) => h('div', { class: 'whk-up6' }, h('code', { class: 'whk-mono whk-any' }, s));
      return h('div', { class: 'whk-secret' }, h('b', { class: 'whk-line' }, T('wh.secret_head')), h('p', {}, T('wh.secret_body')), code(S.secret.token),
        h('p', { class: 'whk-dim whk-up6' }, T('wh.secret_curl')), code(line), h('div', { class: 'whk-up8' }, copyBtn(cx, 'wh.copy_curl', () => line, 'copy-curl')));
    }

    function bars(w) {
      const runs = runsOf(w).slice(0, 20).reverse();
      if (!runs.length) return null;
      const tones = runs.map(toneOf);
      const worst = ['bad', 'need'].find((x) => tones.includes(x)) || 'ok';
      const what = () => (worst === 'ok' ? t('wh.strip_ok') : t(`wh.strip_${worst}`, { n: tones.filter((x) => x === worst).length }));
      const words = () => t('wh.strip', { n: runs.length, what: what() });
      return h('span', { class: 'whk-strip' }, h('span', { class: 'whk-bars', role: 'img', 'aria-label': words },
        runs.map((r, i) => h('i', { class: `whk-bar whk-bar-${tones[i]}`, title: () => `${when(r.at)} ${stateWord(r)}` }))),
      h('span', { class: 'whk-dim whk-strip-t', 'aria-hidden': 'true' }, words));
    }
    function row(w) {
      const el = h('button', { type: 'button', class: `whk-hook ${needsOwner(w) ? 'whk-hook-need' : ''}`, 'data-k': `hook:${w.id}`, 'aria-haspopup': 'dialog',
        onclick: () => openSheet(cx, cx.find(w.id) || w, el) },
      h('span', { class: 'whk-hook-top' }, lamp(w),
        h('span', { class: 'whk-grow' }, h('span', { class: 'whk-hook-name' }, h('span', { class: 'whk-name whk-cut' }, show(w.name)), chip(w)),
          h('span', { class: 'whk-hook-sub' },
            h('span', { class: 'whk-cut' }, icon('zap'), () => jobLine(w)),
            h('span', {}, icon('clock'), lastAt(w) ? T('wh.last_short', { time: when(lastAt(w)) }) : T('wh.never_run')),
            h('span', { class: 'whk-phone' }, T('wh.count', { n: num(w.count) })))),
        h('span', { class: 'whk-runs-n' }, h('b', {}, num(w.count)), h('span', { class: 'whk-dim' }, T('wh.runs_word'))), icon('chevron-right')),
      bars(w));
      return el;
    }
    function rows() {
      const shown = part(S.view);
      return [S.err && say(S.err, true),
        !S.hooks ? !S.err && h('p', {}, icon('loader-circle', 'whk-spin'))
          : shown.length ? shown.map(row) : h('p', { class: 'whk-none' }, T(hooks().length ? 'wh.v_empty' : 'wh.empty'))];
    }

    const intro = info('wh.intro');
    const listing = h('div', { class: 'whk-list', draw: rows });
    const addBtn = btn(T('wh.add'), { icon: 'plus', cls: 'whk-main whk-add', k: 'add', attrs: { 'aria-label': T('wh.add') }, click: () => openSheet(cx, null, addBtn) });
    cx.addBtn = addBtn;
    cx.secretBox = h('div', { class: 'whk-seen', role: 'status', draw: secret });
    return h('div', { class: 'whk-page whk-blocks' },
      h('div', { class: 'whk-stats', draw: strip }),
      h('div', { draw: alarm }),
      h('div', { class: 'whk-row whk-tools' }, seg(VIEWS.map(([v, word]) => ({
        v, label: T(word), end: h('span', { class: () => `whk-n ${v === 'need' && part(v).length ? 'whk-n-warn' : ''}` }, () => part(v).length),
      })), () => S.view, (v) => { S.view = v; refresh(listing); }, { k: 'view', cls: 'whk-seg-wrap' }), h('span', { class: 'whk-grow' }), intro.btn, addBtn),
      intro.body, cx.secretBox, listing);
  }

  // ---- mount -----------------------------------------------------------------------------

  let unmountNow = null;

  function mount(host, opts = {}) {
    unmount();
    const S = { hooks: null, health: null, err: null, view: 'all', secret: null, seq: 0 };
    const timers = new Set();
    let dead = false;
    let page = null;

    const cx = {
      S, sheet: null,
      brains: () => list(opts.brains && opts.brains()),
      current: () => (opts.current ? opts.current() : ''),
      brainName(path) {
        const b = cx.brains().find((x) => x.path === path);
        return b ? b.label || b.name : show(path ?? undefined).split(/[\\/]+/).filter(Boolean).pop() || '-';
      },
      ask: (key, vars) => root.confirm(t(key, vars)),
      find: (id) => list(S.hooks).find((w) => w.id === id),
      /** After the page was left the answer never arrives, so no caller has to check. */
      call: (path, body) => new Promise((done) => { request(path, body).then((r) => { if (!dead) done(r); }); }),
      later(wait, job) {
        const id = setTimeout(() => { timers.delete(id); job(); }, wait);
        timers.add(id);
      },
      soon: (then) => cx.later(READ_MS, async () => { await cx.load(); if (then) then(); }),
      async load() {
        S.seq += 1;
        const mine = S.seq;
        const [a, b] = await Promise.all([cx.call('/webhooks'), cx.call('/webhooks/health')]);
        if (mine !== S.seq) return;
        if (a.ok && Array.isArray(a.data.hooks)) Object.assign(S, { hooks: a.data.hooks, err: null });
        else S.err = whyNot(a);
        if (b.ok) S.health = b.data.health || null;
        refresh(page);
        if (cx.sheet) await cx.sheet.update();
      },
      /** Show a webhook as the server just returned it, ahead of the next full load. */
      patch(hook) {
        if (!hook || !S.hooks) return;
        S.seq += 1; // an answer already on its way is older than this
        S.hooks = cx.find(hook.id) ? S.hooks.map((w) => (w.id === hook.id ? { ...w, ...hook } : w)) : [hook, ...S.hooks];
        refresh(page);
        if (cx.sheet) cx.sheet.refresh();
      },
      secret(sh, hook, token) {
        S.secret = { hook: hook || {}, token };
        sh.close();
        cx.patch(hook);
        refresh(page);
        if (cx.secretBox.scrollIntoView) cx.secretBox.scrollIntoView({ block: 'nearest' });
        cx.load();
      },
      gone(sh, hook) {
        S.seq += 1;
        S.hooks = list(S.hooks).filter((w) => w.id !== hook.id);
        if (S.secret && S.secret.hook.id === hook.id) S.secret = null;
        refresh(page);
        sh.close();
        cx.load();
      },
      focusBack(opener) {
        const again = opener.isConnected ? opener : keyed(page).find((n) => keyOf(n) === keyOf(opener));
        // The row may be far from what the owner now looks at, such as a new secret.
        (again || cx.addBtn).focus({ preventScroll: true });
      },
    };

    const onLang = () => {
      refresh(page, true);
      if (cx.sheet) cx.sheet.refresh(true);
    };
    page = overview(cx);
    host.replaceChildren(page);
    root.addEventListener('naota:i18n', onLang);
    unmountNow = () => {
      dead = true;
      timers.forEach(clearTimeout);
      root.removeEventListener('naota:i18n', onLang);
      if (cx.sheet) cx.sheet.close(true);
      S.secret = null;
      page.remove();
    };
    cx.load();
  }

  function unmount() {
    if (unmountNow) unmountNow();
    unmountNow = null;
  }

  if (face.unmount) face.unmount(); // the files were loaded a second time
  delete face.parts;
  Object.assign(face, { mount, unmount });
})(typeof window !== 'undefined' ? window : globalThis);
