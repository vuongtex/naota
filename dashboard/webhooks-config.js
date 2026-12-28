// Webhook page, part 3 of 5: the settings pane, the test page and the advanced page.
(function (root) {
  'use strict';
  const { parts } = root.NaotaWebhooks;
  const { core } = parts;
  const { t, T, h, refresh, icon, btn, copyBtn, newLock, title, input, area, options, isMap, readJson, list, pretty, show, TONE_OF, statusWord, levelOf, jobLine, whyNot, say, verdict, plan } = core;

  const SAMPLE = '{"test": true}';
  // Imposed: a test event is worth looking at after about four seconds.
  const TEST_MS = 4000;

  const blank = (v) => v == null || v === '' || (typeof v === 'object' && Object.values(v).every(blank));

  // ---- settings pane --------------------------------------------------------

  parts.config = (cx, sh) => {
    /** Send one change of this webhook; `after` runs on success. */
    const change = (path, body, after, ask) => async () => {
      const { hook } = sh;
      if (ask && !cx.ask(ask, { name: hook.name })) return null;
      const r = await cx.call(`/webhooks/${path}`, { id: hook.id, ...body });
      if (!r.ok) return { say: whyNot(r, { conflict: 'wh.conflict' }) };
      after(r.data, hook);
      return null;
    };

    function toggle(k, name, state, on, label, run) {
      let sw = null;
      const note = h('span', { class: 'whk-dim', role: 'status' }, () => (sw && sw._st.msg ? sw._st.msg() : t(state)));
      sw = btn(null, { k, cls: 'whk-switch', aria: T(label), run, attrs: { role: 'switch', 'aria-checked': on } });
      sw._note = note;
      return h('div', { class: `whk-frame whk-switch-box ${k === 'recv' ? 'whk-up14' : 'whk-up8'}` },
        h('div', { class: 'whk-grow' }, h('b', { class: 'whk-line' }, T(name)), note), sw);
    }

    function view() {
      const { hook } = sh;
      const on = !!hook.enabled;
      const paused = !!hook.paused;
      const provider = isMap(hook.verify) && hook.verify.provider;
      const saved = (d) => { cx.patch(d.hook || { ...sh.hook }); cx.soon(); };
      const header = hook.token_header || 'X-Naota-Token';
      const where = provider && provider !== 'none' ? T('wh.key_where_signed', { provider })
        : hook.query_token ? T('wh.key_where_legacy', { header }) : T('wh.key_where', { header });
      const chip = (name, word) => h('span', { class: 'whk-chip whk-t-skip' }, icon(name), h('span', { class: 'whk-cut' }, word));
      const open = (page, k) => () => sh.push(page(cx, sh), 'wh.back_cfg', k);
      const lock = newLock();
      return [
        title(T('wh.lbl_target'), 'whk-label'),
        h('div', { class: 'whk-row whk-chips whk-up6' }, chip('zap', () => jobLine(hook)), chip('shield', T(`wh.level_${levelOf(hook)}`)), chip('brain', cx.brainName(hook.brain))),
        title(T('wh.lbl_url'), 'whk-label whk-up14'),
        h('div', { class: 'whk-url whk-up6' }, h('code', { class: 'whk-grow whk-mono' }, show(hook.url ?? '')), copyBtn(cx, 'wh.copy_url', () => String(hook.url ?? ''), 'copy')),
        h('p', { class: 'whk-dim whk-up6' }, icon('key'), ' ', where),
        hook.ai_triage && h('p', { class: 'whk-dim whk-up6' }, T('wh.ai_triage_on')),
        // Only this direction loses orders, so only this one asks.
        toggle('recv', 'wh.sw_recv', on ? 'wh.receiving_on' : 'wh.receiving_off', on, on ? 'wh.turn_off' : 'wh.turn_on',
          change('update', { enabled: !on }, saved, on && 'wh.turn_off_confirm')),
        toggle('proc', 'wh.sw_proc', paused ? 'wh.paused_on' : 'wh.paused_off', !paused, paused ? 'wh.resume' : 'wh.pause',
          change('pause', { paused: !paused }, saved)),
        h('div', { class: 'whk-row whk-up14 whk-end' },
          btn(T('wh.edit'), { icon: 'pencil', k: 'edit', click: open((c, s) => parts.editPage(c, s), 'edit') }),
          btn(T('wh.test'), { icon: 'play', k: 'test', click: open(testPage, 'test') }),
          btn(T('wh.rules'), { icon: 'sliders-horizontal', k: 'rules', click: open(rulesPage, 'rules'), end: !blank(hook.rules) && icon('check') }),
          btn(T('wh.rotate'), { icon: 'key-round', k: 'rotate', cls: 'whk-ghost', lock,
            run: change('rotate', {}, (d, was) => cx.secret(sh, d.hook || was, d.token), 'wh.rotate_confirm') }),
          h('span', { class: 'whk-grow' }),
          btn(T('common.delete'), { icon: 'trash-2', k: 'delete', cls: 'whk-ghost whk-red', lock,
            run: change('delete', {}, (d, was) => cx.gone(sh, was), 'wh.del_confirm') })),
      ];
    }
    return { el: h('div', { draw: view }) };
  };

  parts.editPage = (cx, sh) => {
    const form = parts.form(cx, sh, sh.hook);
    form.el.setAttribute('class', 'whk-form whk-up8');
    return { el: h('div', {}, h('h3', {}, T('wh.edit_title')), form.el), first: form.first };
  };

  // ---- sending a test ---------------------------------------------------------

  function testPage(cx, sh) {
    const { id } = sh.hook;
    let out = null;
    let edits = 0;
    const put = (view) => { out = view; refresh(result); };
    const allow = (yes) => { go._st.off = !yes; core.paint(go._st); };
    const box = area({ id: 'whk-test', class: 'whk-code whk-h110 whk-up8', oninput: () => { edits += 1; allow(false); put(null); } }, SAMPLE);

    async function preview() {
      const at = edits;
      const r = await cx.call('/webhooks/test', { id, payload: box.value });
      if (at !== edits) return;
      allow(r.ok);
      put(r.ok ? () => [verdict(r.data), plan(r.data.deliveries)] : () => say(whyNot(r), true));
    }
    async function send() {
      if (!cx.ask('wh.test_confirm', { name: sh.hook.name })) return;
      const r = await cx.call('/webhooks/test', { id, payload: box.value, confirm: true });
      const d = r.data;
      const reason = d.reason ? ` ${show(d.reason)}` : '';
      if (d.error === 'invalid') put(() => say(() => t('wh.st_invalid') + reason, true));
      else if (!r.ok) { put(() => say(whyNot(r), true)); return; }
      else if (d.accepted && d.state === 'received') put(() => say(T('wh.test_received')));
      else if (d.ignored) put(() => say(() => (TONE_OF[d.ignored] ? statusWord(d.ignored) : t('wh.st_filtered'))));
      else put(() => say(T(d.duplicate ? 'wh.st_duplicate' : 'wh.test_sent')));
      cx.later(TEST_MS, () => cx.load());
    }
    const lock = newLock();
    const go = btn(T('wh.test_go'), { cls: 'whk-main', off: true, lock, run: send });
    const result = h('div', { class: 'whk-up10', role: 'status', draw: () => out && out() });
    return {
      el: h('div', {}, h('h3', {}, T('wh.test')), h('label', { class: 'whk-plain whk-dim whk-up8', for: box.id }, T('wh.test_hint')), box,
        h('div', { class: 'whk-row whk-up16' }, btn(T('wh.test_preview'), { lock, run: preview }), go), result),
    };
  }

  // ---- advanced -----------------------------------------------------------------

  const NOTIFY = ['all', 'errors_only', 'daily_digest', 'none'];
  // Imposed: [field, word, least, most, inside `limits`]. In `limits` a least of 0 means "no limit".
  const NUMBERS = [
    ['per_minute', 'wh.lim_minute', 1, 6000, true], ['per_hour', 'wh.lim_hour', 0, 100000, true],
    ['per_day', 'wh.lim_day', 0, 1000000, true], ['backlog', 'wh.lim_backlog', 1, 100000, true],
    ['ai_per_hour', 'wh.ai_hour', 0, 1000], ['ai_per_day', 'wh.ai_day', 0, 5000], ['retention_days', 'wh.keep_days', 1, 365],
  ];

  function rulesPage(cx, sh) {
    let base = sh.hook;
    let out = null;
    const put = (view) => {
      out = view;
      refresh(result);
      if (result.scrollIntoView) result.scrollIntoView({ block: 'nearest' });
    };
    const limits = () => (isMap(base.limits) ? base.limits : {});
    const stored = ([name, , , , inLimits]) => (inLimits ? limits() : base)[name] ?? null;

    const boxes = NUMBERS.map((spec) => {
      const [, word, min, max] = spec;
      const el = input({ type: 'number', class: 'whk-num', min, max, step: 1, inputmode: 'numeric',
        onchange: () => { el.value = read() ?? ''; } }, stored(spec));
      function read() {
        const typed = String(el.value).trim();
        const was = stored(spec);
        // A larger number set elsewhere goes back unchanged as long as the owner leaves it alone.
        if (typed === String(was ?? '')) return was;
        const n = typed === '' ? NaN : Math.round(Number(typed));
        return Number.isNaN(n) ? null : Math.min(max, Math.max(min, n));
      }
      return { spec, read, el: h('label', {}, T(word), ' ', el) };
    });
    function numbers() {
      const own = {};
      const lim = { ...limits() };
      for (const { spec: [name, , min, , inLimits], read } of boxes) {
        const v = read();
        if (!inLimits) own[name] = v;
        else if (v === null && min > 0) delete lim[name];
        else lim[name] = v ?? 0;
      }
      return { limits: lim, ...own };
    }

    const notify = h('select', { class: 'vong-chon2 whk-choose' });
    options(notify, NOTIFY.map((v) => ({ v, label: T(`wh.notify_${v}`) })), NOTIFY.includes(base.notify) ? base.notify : 'all');
    const triage = h('input', { type: 'checkbox' });
    triage.checked = !!base.ai_triage;
    const json = (cls, value) => area({ id: `whk-json-${cls}`, class: `whk-code whk-raw whk-up8 whk-${cls}` }, value);
    const rules = json('h140', blank(base.rules) ? '' : pretty(base.rules));
    const sample = json('h90');
    const actions = json('h110', list(base.actions).length ? pretty(base.actions) : '');
    const signed = isMap(base.verify) && base.verify.provider && base.verify.provider !== 'none';
    const verify = json('h60', signed ? pretty(base.verify) : '');
    const badJson = () => put(() => say(T('wh.rules_bad_json'), true));

    async function simulate() {
      const typed = readJson(rules.value, isMap, {});
      if (typed === undefined) { badJson(); return; }
      const r = await cx.call('/webhooks/simulate', { id: base.id, rules: typed, payload: sample.value });
      put(r.ok ? () => verdict(r.data) : () => say(whyNot(r), true));
    }
    async function save() {
      const typed = { rules: readJson(rules.value, isMap, {}), actions: readJson(actions.value, Array.isArray, []), verify: readJson(verify.value, isMap, {}) };
      if (Object.values(typed).includes(undefined)) { badJson(); return; }
      const r = await cx.call('/webhooks/update', { id: base.id, revision: base.revision, ...typed, notify: notify.value, ...numbers(), ai_triage: triage.checked });
      if (!r.ok) { put(() => say(whyNot(r, { conflict: 'wh.conflict' }), true)); return; }
      base = r.data.hook || base;
      cx.patch(base);
      put(() => say(T('wh.rules_saved')));
      cx.soon();
    }
    const lock = newLock();
    const result = h('div', { class: 'whk-up12', role: 'status', draw: () => out && out() });
    const labelled = (word, gap, control, ...hints) => [h('label', { class: `whk-plain ${gap}`, for: control.id }, T(word)), hints, control];
    const hint = (key) => h('p', { class: 'whk-dim' }, T(key));
    return {
      el: h('div', {}, h('h3', {}, T('wh.rules')),
        h('label', { class: 'whk-plain whk-up8' }, T('wh.notify_label'), ' ', notify),
        h('div', { class: 'whk-numbers whk-up4' }, boxes.map((b) => b.el)),
        h('label', { class: 'whk-plain whk-tick whk-up6' }, triage, ' ', T('wh.ai_triage')),
        hint('wh.rules_hint'), labelled('wh.rules_label', 'whk-up6', rules), labelled('wh.sample_label', 'whk-up12', sample),
        h('div', { class: 'whk-row whk-up12' }, btn(T('wh.simulate'), { cls: 'whk-ghost', lock, run: simulate }), btn(T('wh.rules_save'), { cls: 'whk-main', lock, run: save })),
        labelled('wh.actions_label', 'whk-up6', actions, hint('wh.actions_hint')),
        labelled('wh.verify_label', 'whk-up12', verify, hint('wh.verify_hint'), h('p', { class: 'whk-warn', hidden: () => sh.hook.adapter_status !== 'unverified' }, T('wh.adapter_unverified'))),
        result),
    };
  }
})(typeof window !== 'undefined' ? window : globalThis);
