// Webhook page, part 2 of 5: the form that creates and edits a webhook, with its tool try-out.
(function (root) {
  'use strict';
  const { core } = root.NaotaWebhooks.parts;
  const { t, T, h, refresh, icon, info, act, btn, seg, field, input, area, options, isEnter, matches, isMap, readJson, list, pretty, show, block, levelOf, branchWord, whyNot, say } = core;

  const TARGETS = [['workflow', 'wh.target_wf'], ['task', 'wh.target_task'], ['tool', 'wh.target_tool']];
  const LEVELS = ['suggest', 'auto', 'full'];

  /** An empty frame of the parameters a tool asks for. */
  function frame(tool) {
    const all = list(tool.params);
    const must = all.filter((p) => p.required);
    const blank = (type) => (type === 'array' ? [] : type === 'object' ? {} : '');
    const pairs = (must.length ? must : all).map((p) => [p.name, blank(p.type)]);
    return pairs.length ? JSON.stringify(Object.fromEntries(pairs), null, 2) : '';
  }

  /** A select with a search box above it. src: {all, err, q, value, saved}; `none` when the brain has nothing. */
  function picker(o) {
    const select = h('select', { class: 'whk-in', 'data-k': o.k, onchange: () => { o.src.value = select.value; o.changed(); paint(); } });
    const search = input({
      type: 'search', placeholder: T(o.searchWord), 'aria-label': T(o.searchWord),
      oninput: () => { o.src.q = search.value; paint(); },
      onkeydown: (e) => { if (isEnter(e)) { e.preventDefault(); select.focus(); } },
    });
    const note = h('div', { class: 'whk-hint whk-dim', role: 'status' }, () => o.note(o.src));
    /** What the brain has, plus the saved one when it is gone: editing another box must not lose it. */
    const known = () => {
      const { all, saved } = o.src;
      const rows = list(all);
      return saved && !rows.some((x) => x.id === saved) ? [{ id: saved, name: saved }, ...rows] : rows;
    };
    function paint() {
      const { src } = o;
      const rows = known();
      const hits = src.q.trim() ? rows.filter((x) => matches(src.q, `${x.name} ${x.id} ${x.description || ''}`)) : rows;
      src.total = rows.length;
      src.hits = hits.length;
      const chosen = rows.filter((x) => x.id === src.value && !hits.includes(x));
      // Nothing to choose from is said by the only choice there is.
      const empty = o.none && src.all && !rows.length;
      options(select, [{ v: '', label: empty ? o.none : o.blank }, ...[...chosen, ...hits].map((x) => ({ v: x.id, label: x.name }))], src.value);
      search.hidden = rows.length < 2;
      refresh(note);
    }
    paint();
    return { select, search, note, paint, known };
  }

  /** hook = null creates. The caller places the element and focuses `first`. */
  root.NaotaWebhooks.parts.form = (cx, sh, hook) => {
    const brains = list(cx.brains());
    const here = cx.current();
    const start = brains.find((b) => b.path === here) || brains[0] || {};
    const f = {
      target: hook ? hook.target : 'workflow', level: hook ? levelOf(hook) : 'full', brain: hook ? hook.brain : start.path ?? '',
      err: null, out: null, ready: false, edits: 0,
    };
    const source = (saved) => ({ all: null, err: null, q: '', value: saved || '', saved: saved || '', from: null });
    const wf = source(hook && hook.workflow);
    const tool = source(hook && hook.tool);

    async function fetchInto(src, path, field_, map, view) {
      if (src.from === path) return;
      src.from = path;
      src.all = null;
      src.err = null;
      view.paint();
      const r = await cx.call(path);
      if (src.from !== path) return; // the brain or the level changed meanwhile
      if (r.ok) {
        src.all = list(r.data[field_]).map(map);
        if (!view.known().some((x) => x.id === src.value)) src.value = '';
      } else { src.err = whyNot(r); src.from = null; }
      view.paint();
      refresh(el);
    }
    const q = encodeURIComponent;
    function loadLists() {
      fetchInto(wf, `/workflows?brain=${q(f.brain)}`, 'workflows', (w) => ({ id: w.slug, name: w.name || w.slug }), wfView);
      if (f.target === 'tool') {
        fetchInto(tool, `/webhooks/tools?brain=${q(f.brain)}&level=${f.level}`, 'tools', (x) => ({ ...x, id: x.name }), toolView);
      }
    }

    // ---- the boxes ----
    const name = input({ placeholder: T('wh.name_ph'), onkeydown: (e) => { if (isEnter(e)) { e.preventDefault(); act(save._st, submit); } } }, hook && hook.name);
    const text = area({ placeholder: T('wh.text_ph'), maxlength: 5000, spellcheck: null }, hook && hook.text);
    const args = area({ placeholder: T('wh.tool_args_ph'), class: 'whk-code', oninput: () => untry() },
      hook && isMap(hook.tool_args) && Object.keys(hook.tool_args).length ? pretty(hook.tool_args) : '');
    const sample = area({ placeholder: T('wh.tool_sample_ph'), class: 'whk-code', oninput: () => untry() });

    const wfView = picker({
      k: 'wf', src: wf, searchWord: 'wh.wf_search_ph', blank: '-', none: T('wh.no_workflow'), changed() {},
      note: (s) => (s.err ? s.err() : !s.all || !s.q.trim() ? ''
        : s.hits ? t('wh.wf_count', { n: s.hits, total: s.total }) : t('wh.wf_no_match')),
    });
    const toolView = picker({
      k: 'tool', src: tool, searchWord: 'wh.tool_search_ph', blank: T('wh.tool_pick'),
      changed() {
        const got = picked();
        if (got && !args.value.trim()) args.value = frame(got);
        untry();
      },
      note: (s) => (s.err ? s.err() : !s.all ? '' : !s.total ? t('wh.tool_none') : s.q.trim() && !s.hits ? t('wh.tool_no_match')
        : show((picked() || {}).description ?? undefined)),
    });
    const picked = () => toolView.known().find((x) => x.id === tool.value);
    const readArgs = () => readJson(args.value, isMap, {});
    const toolProblem = () => (!tool.value ? 'wh.need_tool' : readArgs() === undefined ? 'wh.tool_bad_json' : '');

    // ---- trying the tool ----
    function untry() {
      f.edits += 1;
      f.ready = false;
      f.out = null;
      refresh(tryBox);
    }
    const attempt = (run) => async () => {
      const bad = toolProblem();
      if (bad) { f.out = () => say(T(bad), true); refresh(tryBox); return; }
      const { edits } = f;
      const r = await cx.call('/webhooks/tool_try', {
        id: hook ? hook.id : '', brain: f.brain, level: f.level, tool: tool.value, tool_args: readArgs(), payload: sample.value, ...(run ? { run: true } : {}),
      });
      if (edits !== f.edits && !run) return; // the preview is of something already changed
      if (!r.ok) {
        const why = r.data.error === 'no_sample' ? T('wh.tool_no_sample') : whyNot(r);
        f.out = () => say(why, true);
      } else if (run) {
        const { status, result, detail } = r.data;
        f.out = () => h('div', {}, h('p', { class: status === 'completed' ? '' : 'whk-warn' },
          icon(status === 'completed' ? 'check' : 'triangle-alert'), ' ', h('b', {}, T(branchWord(status)))), block(pretty(result || detail || '')));
      } else {
        f.ready = true;
        f.out = () => h('div', {}, say(T(r.data.source === 'last' ? 'wh.tool_filled_last' : 'wh.tool_filled')), block(pretty(r.data.args ?? {})));
      }
      refresh(tryBox);
    };
    const tryBox = h('div', {},
      h('div', { class: 'whk-row' },
        btn(T('wh.tool_try'), { icon: 'eye', cls: 'whk-tall', run: attempt(false) }),
        btn(T('wh.tool_run'), { icon: 'play', cls: 'whk-main whk-tall', hide: () => !f.ready, run: attempt(true) })),
      h('div', { class: 'whk-up10 whk-gone', role: 'status', draw: () => f.out && f.out() }));

    // ---- saving ----
    function problem() {
      if (!name.value.trim()) return 'wh.need_name';
      if (f.target === 'workflow') return !wf.value && !(wf.all && !wf.all.length) ? 'wh.need_workflow' : '';
      return f.target === 'tool' ? toolProblem() : '';
    }
    function tell(word) { f.err = word; refresh(errLine); }

    async function submit() {
      const bad = problem();
      tell(bad ? T(bad) : null);
      if (bad) return null;
      const page = sh.page;
      const all = { name: name.value.trim(), target: f.target, level: f.level };
      if (f.target === 'workflow') all.workflow = wf.value;
      if (f.target !== 'tool') all.text = text.value;
      else Object.assign(all, { tool: tool.value, tool_args: readArgs() });
      let r;
      if (hook) {
        const changed = Object.entries(all).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(hook[k] ?? (k === 'tool_args' ? {} : '')));
        r = await cx.call('/webhooks/update', { id: hook.id, revision: hook.revision, ...Object.fromEntries(changed) });
      } else r = await cx.call('/webhooks', { brain: f.brain, workflow: '', text: '', ...all });
      if (!r.ok) { tell(whyNot(r, { conflict: 'wh.conflict' })); return null; }
      if (hook) {
        cx.patch(r.data.hook);
        sh.pop(page);
        cx.load();
      } else cx.secret(sh, r.data.hook, r.data.token);
      return { hold: true };
    }

    const segRow = (word, items, get, set, k) => h('div', { class: 'whk-field' }, h('span', { class: 'whk-label' }, T(word)),
      seg(items, get, set, { k, aria: T(word), cls: `whk-seg-full ${k === 'target' ? 'whk-seg-tall' : ''}` }));
    const save = btn(T('common.save'), { cls: 'whk-main', run: submit });
    const errLine = h('div', { class: 'whk-warn', role: 'status' }, () => (f.err ? f.err() : ''));
    const argsInfo = info('wh.tool_args_info');
    args.id = 'whk-args';

    const brain = !hook && h('select', { class: 'whk-in', onchange: () => { f.brain = brain.value; loadLists(); untry(); } });
    if (brain) options(brain, brains.map((b) => ({ v: b.path, label: b.label || b.name })), f.brain);

    const el = h('div', { class: 'whk-form' },
      field(T('wh.name'), name),
      brain && field(T('wh.brain'), brain),
      segRow('wh.target', TARGETS.map(([v, word]) => ({ v, label: T(word) })), () => f.target, (v) => { f.target = v; loadLists(); refresh(el); }, 'target'),
      h('div', { hidden: () => f.target !== 'workflow' }, field(T('wh.workflow'), wfView.select, wfView.note)),
      h('div', { class: 'whk-tool', hidden: () => f.target !== 'tool' },
        field(T('wh.tool'), toolView.select, toolView.note),
        h('div', { class: 'whk-field' },
          h('div', { class: 'whk-row whk-args' }, h('label', { class: 'whk-label', for: args.id }, T('wh.tool_args')), argsInfo.btn), argsInfo.body, args),
        h('div', { class: 'whk-near' }, field(T('wh.tool_sample'), sample)),
        tryBox),
      h('div', { hidden: () => f.target === 'tool' }, field(() => t(f.target === 'workflow' ? 'wh.text_wf' : 'wh.text_task'), text)),
      segRow('wh.level', LEVELS.map((v) => ({ v, label: T(`wh.level_${v}`) })), () => f.level, (v) => { f.level = v; loadLists(); untry(); }, 'level'),
      h('div', { class: 'whk-row whk-up10 whk-end' }, save, btn(T('common.cancel'), { cls: 'whk-ghost', click: () => sh.back() }), errLine));
    // The search box belongs between a select and its label.
    for (const view of [wfView, toolView]) view.select.parentNode.insertBefore(view.search, view.select);
    loadLists();
    return { el, first: name };
  };
})(typeof window !== 'undefined' ? window : globalThis);
