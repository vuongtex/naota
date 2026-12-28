// Webhook page, part 1 of 5: DOM building, buttons, server calls, words, and the views two pages share.
(function (root) {
  'use strict';
  const face = root.NaotaWebhooks = root.NaotaWebhooks || {};
  const parts = face.parts = face.parts || {};

  // Long enough to read a ten word answer; the server also needs a moment to finish the work.
  const READ_MS = 2500;

  const t = (key, vars) => (typeof root.t === 'function' ? root.t(key, vars) : key);
  /** A word as a function, so that a language change only has to call it again. */
  const T = (key, vars) => () => t(key, vars);

  // ---- DOM ----------------------------------------------------------------
  // Text reaches the page only through text nodes and attributes, never as HTML.
  // A function given as text or attribute is read again by refresh(); `draw` redraws a whole region.

  const PROPS = ['disabled', 'hidden', 'selected'];

  function setAttr(el, name, value) {
    if (PROPS.includes(name)) el[name] = !!value;
    else if (name.startsWith('aria-') && value != null) el.setAttribute(name, String(value));
    else if (value == null || value === false) el.removeAttribute(name);
    else el.setAttribute(name, value === true ? '' : String(value));
  }

  function add(el, kids) {
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false || kid === '') continue;
      if (typeof kid === 'function') {
        const node = document.createTextNode('');
        node._live = [() => { node.data = String(kid() ?? ''); }];
        node._live[0]();
        el.appendChild(node);
      } else el.appendChild(typeof kid === 'object' ? kid : document.createTextNode(String(kid)));
    }
  }

  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    el._live = [];
    for (const [name, value] of Object.entries(attrs || {})) {
      if (value == null) continue;
      if (name === 'draw') el._draw = value;
      else if (name.startsWith('on')) el.addEventListener(name.slice(2), value);
      else if (typeof value === 'function') el._live.push(() => setAttr(el, name, value()));
      else setAttr(el, name, value);
    }
    el._live.forEach((f) => f());
    add(el, kids);
    if (el._draw) add(el, [el._draw()]);
    return el;
  }

  const keyed = (el) => Array.from(el.querySelectorAll('[data-k]'));
  const keyOf = (el) => el.getAttribute('data-k');

  /** Redraw a region; focus, inner scroll, opened folds and busy buttons carry over by data-k. */
  function fill(el) {
    const active = document.activeElement;
    const old = new Map(keyed(el).map((n) => [keyOf(n), { n, top: n.scrollTop, open: n.open }]));
    el.replaceChildren();
    add(el, [el._draw()]);
    for (const n of keyed(el)) {
      const was = old.get(keyOf(n));
      if (!was) continue;
      if (was.n._st && n._st) adopt(n, was.n._st);
      if (was.open) n.open = true;
      if (was.top) n.scrollTop = was.top;
      if (was.n === active) n.focus({ preventScroll: true });
    }
  }

  function refresh(node, lang) {
    if (lang && node._lang) { node.replaceWith(node._lang()); return; }
    if (node._live) node._live.forEach((f) => f());
    if (node._draw) { fill(node); return; }
    for (const kid of Array.from(node.childNodes || [])) refresh(kid, lang);
  }

  function icon(name, cls) {
    const el = h('span', { class: `whk-ic ${cls || ''}`, 'aria-hidden': 'true' });
    const drawn = root.ic ? root.ic(name) : '';
    if (typeof drawn === 'string') el.innerHTML = drawn;
    else if (drawn) el.appendChild(drawn);
    return el;
  }

  /** The app's own (i) button and its explanation: made once, remade only for a new language. */
  function info(key) {
    const make = (build, cls) => {
      const html = root.NaotaInfo ? build() : '';
      let el = html;
      if (typeof html === 'string') {
        const box = document.createElement('template');
        box.innerHTML = html;
        el = box.content.firstElementChild || h('span');
      }
      if (cls) el.setAttribute('class', `${el.getAttribute('class') || ''} ${cls}`.trim());
      el._lang = () => make(build, cls);
      return el;
    };
    return {
      btn: make(() => root.NaotaInfo.btn(t('info.more')), 'whk-info'),
      body: make(() => root.NaotaInfo.body(t(key))),
    };
  }

  // ---- buttons ------------------------------------------------------------

  const newLock = () => ({ busy: false, all: new Set() });

  function paint(st) {
    st.el.disabled = st.lock.busy || st.off;
    refresh(st.el);
    if (st.el._note) refresh(st.el._note);
  }

  function adopt(el, st) {
    const fresh = el._st;
    fresh.lock.all.delete(fresh);
    st.off = fresh.off;
    st.el = el;
    el._st = st;
    paint(st);
  }

  /**
   * Run one job for a button. Every button sharing the lock waits with it, so a fast second tap sends
   * nothing. The job may return {say, hold}: words to show on the button, and "stay locked".
   */
  async function act(st, job) {
    if (st.lock.busy || st.off) return;
    const { lock } = st;
    const each = (f) => lock.all.forEach(f);
    const focused = document.activeElement === st.el;
    each((s) => { s.msg = null; });
    lock.busy = true;
    each(paint);
    let out = null;
    try { out = await job(st); } finally {
      st.msg = (out && out.say) || null;
      lock.busy = !!(out && out.hold);
      each(paint);
      // A disabled button drops the focus; give it back unless the owner moved on.
      if (focused && !st.el.disabled && st.el.isConnected && [null, document.body].includes(document.activeElement)) st.el.focus();
    }
  }

  function release(st) {
    st.msg = null;
    st.lock.busy = false;
    st.lock.all.forEach(paint);
  }

  /** o: icon, cls, k, run (guarded job), click (plain), lock, off, hide, aria (label of an icon-only button), attrs. */
  function btn(label, o = {}) {
    const st = { el: null, lock: o.lock || newLock(), msg: null, off: !!o.off };
    let el = null; // the words below are first read while the button is being built
    el = h('button', {
      type: 'button', class: `whk-btn ${o.cls || ''}`, 'data-k': o.k, hidden: o.hide,
      'aria-label': o.aria && (() => (el && el._st.msg ? el._st.msg() : o.aria())),
      title: o.aria, onclick: () => (o.run ? act(el._st, o.run) : o.click()), ...o.attrs,
    }, o.icon && icon(o.icon, o.spin), label && h('span', { class: 'whk-btn-t' }, () => (el && el._st.msg ? el._st.msg() : label())), o.end);
    el._st = st;
    st.el = el;
    st.lock.all.add(st);
    el.disabled = st.lock.busy || st.off;
    return el;
  }

  // A small title that is not one of the app's headings, because those carry another font.
  const title = (word, cls) => h('div', { class: cls || 'whk-small-title', role: 'heading', 'aria-level': '3' }, word);

  /** Joined buttons, one of which is on. items: [{v, label, end}] */
  function seg(items, get, set, o = {}) {
    const el = h('div', { class: `whk-seg ${o.cls || ''}`, role: 'group', 'aria-label': o.aria }, items.map((it) => h('button', {
      type: 'button', 'data-k': `${o.k}:${it.v}`, 'aria-pressed': () => get() === it.v,
      onclick: () => { set(it.v); refresh(el); },
    }, it.label, it.end)));
    return el;
  }

  async function copy(text, near) {
    try {
      if (root.navigator && root.navigator.clipboard && root.isSecureContext !== false) {
        await root.navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) { /* refused: the old way below */ }
    const box = h('textarea', { class: 'whk-offscreen', readonly: true, 'aria-hidden': 'true', tabindex: '-1' });
    box.value = text;
    near.parentNode.appendChild(box); // beside the button, so that the dialog keeps the focus
    box.select();
    let done = false;
    try { done = document.execCommand('copy'); } catch (e) { /* the text stays selectable on screen */ }
    box.remove();
    return done;
  }

  const copyBtn = (cx, key, text, k) => btn(T(key), {
    icon: 'copy', cls: 'whk-small', k,
    run: async (st) => {
      if (!await copy(text(), st.el)) return null;
      cx.later(READ_MS, () => { st.msg = null; paint(st); });
      return { say: T('wh.copied') };
    },
  });

  // ---- form pieces --------------------------------------------------------

  let uid = 0;
  /** A labelled control; the label is tied to it by id. */
  function field(label, control, ...more) {
    control.id = control.id || `whk-f${++uid}`;
    return h('div', { class: 'whk-field' }, h('label', { class: 'whk-label', for: control.id }, label), control, more);
  }
  function input(o, value) {
    const el = h('input', { type: 'text', class: 'whk-in', autocomplete: 'off', ...o });
    el.value = value ?? '';
    return el;
  }
  function area(o, value) {
    const el = h('textarea', { spellcheck: 'false', ...o, class: `whk-in ${o.class || ''}` });
    el.value = value ?? '';
    return el;
  }
  function options(select, list, value) {
    select.replaceChildren(...list.map((it) => h('option', { value: it.v, disabled: it.off }, it.label)));
    select.value = value;
  }
  // Safari reports the Enter that ends a Vietnamese composition as key code 229.
  const isEnter = (e) => e.key === 'Enter' && !e.isComposing && e.keyCode !== 229;

  const fold = (s) => String(s ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\u0111/g, 'd');
  /** Every typed word must appear, whatever its case and accents. */
  const matches = (query, text) => fold(query).split(/\s+/).every((w) => fold(text).includes(w));

  const isMap = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
  /** Typed JSON; undefined when it is not JSON of the wanted shape. */
  function readJson(text, wanted, blank) {
    if (!text.trim()) return blank;
    try {
      const v = JSON.parse(text);
      return wanted(v) ? v : undefined;
    } catch (e) { return undefined; }
  }

  // ---- values -------------------------------------------------------------

  const list = (v) => (Array.isArray(v) ? v : []);
  const num = (v) => Number(v) || 0;
  const pretty = (v) => {
    if (typeof v === 'string') {
      try { v = JSON.parse(v); } catch (e) { return v; }
    }
    return JSON.stringify(v, null, 2) ?? '';
  };
  const show = (v) => (v === null ? '∅' : v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v));
  const block = (text, k, cls) => h('pre', { class: `whk-pre ${cls ?? 'whk-boxed'}`, tabindex: '0', 'data-k': k }, text);
  const two = (n) => String(n).padStart(2, '0');
  const date = (sec) => new Date(num(sec) * 1000);
  const clock = (sec) => `${two(date(sec).getHours())}:${two(date(sec).getMinutes())}`;
  const day = (sec) => `${two(date(sec).getDate())}/${two(date(sec).getMonth() + 1)}`;
  const nowSec = () => Date.now() / 1000;
  const sameDay = (a, b) => date(a).toDateString() === date(b).toDateString();
  const when = (sec) => (sec ? `${clock(sec)} ${day(sec)}` : '');
  /** "Today" or "Yesterday", else nothing. */
  function dayWord(sec) {
    if (sameDay(sec, nowSec())) return t('wh.today');
    const before = date(nowSec());
    before.setDate(before.getDate() - 1);
    return sameDay(sec, before.getTime() / 1000) ? t('wh.yesterday') : '';
  }

  // ---- run states ---------------------------------------------------------

  const TONES = {
    good: ['check', 'done silent'], bad: ['x', 'failed dead invalid'], need: ['circle-help', 'waiting unknown blocked'],
    run: ['loader-circle', 'queued running received'], skip: ['minus', 'filtered duplicate cancelled'],
  };
  const TONE_OF = {};
  for (const [tone, [, names]] of Object.entries(TONES)) for (const name of names.split(' ')) TONE_OF[name] = tone;
  const STATES = { ignored: 'skip', quarantined: 'bad', processing: 'run', waiting: 'need', done: 'good', partial_failed: 'bad', failed: 'bad', cancelled: 'skip' };
  const SAME = ['done', 'failed', 'waiting', 'cancelled'];

  const toneOf = (ev) => TONE_OF[ev.status] || STATES[ev.state] || 'skip';
  const toneIcon = (tone) => icon(TONES[tone][0], tone === 'run' ? 'whk-spin' : '');
  const statusWord = (status) => (TONE_OF[status] ? t(`wh.st_${status}`) : show(status ?? undefined));
  function stateWord(ev) {
    if (!STATES[ev.state]) return statusWord(ev.status);
    const main = t(`wh.ss_${ev.state}`);
    return !ev.status || (ev.state === ev.status && SAME.includes(ev.state)) ? main : `${main} (${statusWord(ev.status)})`;
  }
  const BRANCHES = 'completed accepted failed unknown pending retry running silent waiting cancelled approval'.split(' ');
  const branchWord = (status) => `wh.br_${BRANCHES.includes(status) ? status : 'pending'}`;
  /** What a run has to say: its result, or else its error. "[SILENT]" is a marker, not words. */
  function outcome(ev) {
    const said = show(ev.result ?? undefined).trim();
    return said === '[SILENT]' ? '' : said || show(ev.error ?? undefined).trim();
  }

  // ---- one webhook --------------------------------------------------------

  const runsOf = (hook) => list(hook.history);
  const needsOwner = (hook) => num(hook.unknown) + num(hook.blocked) > 0
    || runsOf(hook).some((r) => r.status === 'unknown' || r.status === 'blocked');
  const levelOf = (hook) => (['suggest', 'auto', 'full'].includes(hook.level) ? hook.level : 'full');
  const lampOf = (hook) => (!hook.enabled ? 'off' : hook.paused ? 'paused' : 'on');
  const lamp = (hook) => h('span', { class: `whk-lamp whk-lamp-${lampOf(hook)}`, 'aria-hidden': 'true' });

  function chip(hook) {
    const [cls, word, ic] = needsOwner(hook) ? ['need', T('wh.chip_need'), 'triangle-alert']
      : num(hook.failed) > 0 ? ['bad', T('wh.chip_failed', { n: hook.failed })]
        : { off: ['skip', T('wh.chip_off')], paused: ['need', T('wh.chip_paused')], on: ['good', T('wh.chip_on')] }[lampOf(hook)];
    return h('span', { class: `whk-chip whk-t-${cls}` }, ic && icon(ic), h('span', { class: 'whk-cut' }, word));
  }

  function jobLine(hook) {
    if (hook.target === 'tool' && hook.tool) return t('wh.target_tool_line', { name: hook.tool });
    if (hook.target === 'workflow') return t('wh.target_wf_line', { name: hook.workflow });
    const text = String(hook.text ?? '').trim();
    const out = list(hook.actions).filter((a) => a && a.kind !== 'ai');
    if (!text && out.length) return t('wh.target_actions_line', { names: out.map((a) => `${a.id} (${a.kind})`).join(', ') });
    return t('wh.target_task_line', { text: text.slice(0, 80) });
  }

  // ---- server -------------------------------------------------------------

  /** Never throws: {ok, status, data}. Anything that is not a JSON object counts as a failure. */
  async function request(path, body) {
    let res = null;
    let data = null;
    try {
      res = await root.fetch(path, body === undefined ? {} : {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      });
      data = await res.json();
    } catch (e) { /* offline, or a proxy's HTML page */ }
    const status = res ? res.status : 0;
    const good = isMap(data);
    return { ok: good && status >= 200 && status < 300 && data.ok !== false, status, data: good ? data : {} };
  }

  const CODES = ['not_found', 'not_retryable', 'not_unknown', 'key_taken', 'not_waiting', 'body_pruned'];

  /** The words for a refused call. o.conflict: word for a silent 409; o.strict: server sentences only on 409. */
  function whyNot(r, o = {}) {
    const said = typeof r.data.error === 'string' ? r.data.error.trim() : '';
    const code = said.toLowerCase().replace(/ /g, '_');
    if (CODES.includes(code)) return T(`wh.err_${code}`);
    // One bare word is a machine code, not something to read.
    if (/\s/.test(said) && (!o.strict || r.status === 409)) return () => said;
    return T(r.status === 409 && o.conflict ? o.conflict : 'wh.save_err');
  }

  // ---- why the rules decided so, and what would run -------------------------

  const DECISIONS = { run: 'wh.sim_run', ran: 'wh.sim_ran', filtered: 'wh.sim_filtered', invalid: 'wh.sim_invalid', duplicate: 'wh.sim_duplicate' };
  const say = (word, warn) => h('p', { class: warn ? 'whk-warn' : '' }, word);
  const check = (pass, ...kids) => h('div', { class: pass ? 'whk-soft' : 'whk-warn' }, icon(pass ? 'check' : 'x'), ' ', kids);
  // "= null" is a real rule, but "exists" never has a value to compare with.
  const wanted = (f) => (f.value === undefined || (f.value === null && f.op === 'exists') ? '' : ` ${show(f.value)}`);

  function verdict(sim) {
    const trace = isMap(sim.trace) ? sim.trace : {};
    const fields = isMap(sim.fields) && Object.keys(sim.fields).length ? sim.fields : trace.mapping;
    const pairs = isMap(fields) ? Object.entries(fields) : list(fields).map((f) => ['', f]);
    const key = sim.business_key;
    const word = DECISIONS[sim.decision];
    const dup = sim.duplicate_of ?? trace.duplicate_of;
    return h('div', {},
      h('p', {}, h('b', {}, word ? T(word) : show(sim.decision)), sim.reason ? ` · ${show(sim.reason)}` : '', dup ? ` · ${show(dup)}` : ''),
      list(trace.schema).map((s) => check(s.pass, T('wh.sim_schema'), ` ${show(s.path)}${s.why == null ? '' : `: ${show(s.why)}`}`)),
      list(trace.filter).map((f) => check(f.pass, T('wh.sim_filter'),
        ` ${show(f.path)} ${show(f.op)}${wanted(f)}${f.actual === undefined ? '' : ` (${show(f.actual)})`}`)),
      pairs.length > 0 && h('div', { class: 'whk-up4' }, h('b', {}, T('wh.sim_fields')),
        pairs.map(([name, v]) => h('div', { class: name && 'whk-pair' }, name && [h('code', { class: 'whk-mono' }, name), ': '], show(v)))),
      key && h('p', { class: 'whk-up4' }, h('b', {}, T('wh.sim_key')), ` ${show(key.scope)}/${show(key.key)}`),
      sim.prompt && h('details', { class: 'whk-up4', 'data-k': 'prompt' }, h('summary', {}, T('wh.sim_prompt')), block(show(sim.prompt))));
  }

  function plan(deliveries) {
    const rows = list(deliveries);
    if (!rows.length) return h('p', { class: 'whk-dim' }, T('wh.plan_none'));
    return h('div', {}, rows.map((d) => {
      const after = list(d.depends_on).map((x) => show(isMap(x) ? x.id : x));
      const args = d.args == null || (typeof d.args === 'object' && !Object.keys(d.args).length) ? '' : d.args;
      const target = show(d.target ?? undefined);
      const notes = [d.needs_approval && T('wh.plan_approval'), after.length > 0 && T('wh.plan_after', { names: after.join(', ') }),
        d.already_succeeded && T('wh.plan_done_before'), d.why_not && show(d.why_not)].filter(Boolean);
      // One line for each action, so that ten of them still read as a list.
      return [check(d.runs, h('b', {}, show(d.action)), ` (${show(d.kind)})`, target && [' → ', h('code', { class: 'whk-mono' }, target)],
        notes.map((note) => [' · ', note])), args !== '' && block(pretty(args))];
    }));
  }

  parts.core = {
    root, READ_MS, t, T, h, add, keyed, keyOf, refresh, icon, info, newLock, paint, act, release, btn, title, seg, copyBtn,
    field, input, area, options, isEnter, matches, isMap, readJson, list, num, pretty, show, block, clock, day, dayWord, nowSec, sameDay, when,
    TONE_OF, toneOf, toneIcon, statusWord, stateWord, branchWord, outcome, runsOf, needsOwner, levelOf, lamp, lampOf, chip, jobLine,
    request, whyNot, say, verdict, plan,
  };
})(typeof window !== 'undefined' ? window : globalThis);
