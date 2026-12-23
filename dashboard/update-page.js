// The Update page: which version runs, what is new, and the update the owner
// starts. POST /update is sent from one place only (startUpdate), once for each
// "yes" to the question. Nothing here installs, downloads or retries by itself.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t, cmd } = kit, list = window.NaotaReleaseList;
  const PULL = list.PULL;
  const ASK_EVERY = 2000;
  const ANSWER_WAIT = 5000;
  const LONG_AFTER = 45 * 1000;
  const GIVE_UP_AFTER = 10 * 60 * 1000;
  const NEWS_RELEASES = 2, NEWS_ITEMS = 3;
  const PHASES = ['preparing', 'pulling', 'installing', 'restarting', 'health_check', 'done'];
  const STEPS = [() => t('cs.upd_step_prepare'), () => t('cs.upd_step_pull'), () => t('cs.upd_step_install'),
    () => t('cs.upd_step_restart'), () => t('cs.upd_step_health'), () => t('cs.upd_step_done')];

  let version = null; // null: asking; false: the server did not answer
  let news = [];
  let run = null; // the update being followed; lives on when the page is left
  let asking = false;
  let card = null;
  const redraw = () => { if (card && card.alive()) card.draw(); };

  // ---- version

  const place = v => (v.mode === 'docker' ? 'Docker / VPS'
    : { windows: 'Windows', mac: 'macOS', linux: 'Linux' }[v.platform] || (v.mode === 'windows' ? 'Windows' : 'Linux'));

  function showNumber(number) {
    const spot = document.getElementById('cotVersion');
    if (spot && number) spot.textContent = `NAOTA v${number}`;
  }
  function spread(v) {
    const store = window.Alpine && window.Alpine.store('nav');
    if (store && v) store.updAvail = Boolean(v.update_available);
    showNumber(v && v.current);
  }
  async function readVersion(wait) {
    const reply = await kit.call('/version', undefined, wait);
    return reply.ok && reply.data.current ? reply.data : null;
  }
  // At app start: the dot in the side bar and the version line.
  async function boot() {
    try { showNumber(JSON.parse(document.getElementById('naota-fresh').textContent).version); } catch { /* no number in the page */ }
    spread(await readVersion());
  }

  // The list first: /version answers from the same news the list brought in.
  async function load(refresh) {
    const mine = card;
    const reply = await list.page(0, refresh);
    news = reply.ok ? (reply.data.releases || []).filter(r => !r.installed).slice(0, NEWS_RELEASES) : [];
    const seen = await readVersion();
    if (card !== mine) return;
    // While an update runs the server is expected to be away for a moment.
    version = seen || (run && run.active ? run.from : false);
    spread(seen);
    redraw();
  }

  // ---- the update

  const elapsed = () => Date.now() - run.since;

  async function startUpdate(deps) {
    if (asking || (run && run.active) || !version) return;
    asking = true;
    let before;
    try {
      if (!await kit.ask(deps, t('cs.upd_confirm'))) return;
      // What the server remembers now is an older update, not this one.
      const old = await kit.call('/update/status', undefined, ANSWER_WAIT);
      if (old.ok && old.data.state) before = old.data.state.started_at || '';
    } finally { asking = false; }
    run = { active: true, since: Date.now(), from: version, before, step: 0, live: false, deps };
    window.__naotaUpdating = true;
    redraw();
    const mine = run;
    follow(mine);
    const reply = await kit.call('/update', {});
    if (!mine.active) return;
    // A gateway error or a cut line says nothing: the server may already be
    // restarting. Only a real answer can be a refusal.
    if (reply.ok || reply.offline || (reply.status >= 502 && !reply.data.error)) { mine.sent = reply.ok; return; }
    finish(mine, { kind: 'refused', text: kit.why(reply, reply.data.message || t('cs.upd_failed')), command: reply.data.manual });
  }

  function finish(it, result) {
    it.active = false;
    it.result = result;
    window.__naotaUpdating = result.kind === 'done';
    redraw();
    if (result.kind === 'done') (it.deps.reloadWhenReady || (() => window.location.reload()))();
  }

  async function follow(it) {
    while (it.active) {
      await new Promise(next => setTimeout(next, ASK_EVERY));
      if (!it.active) return;
      const result = await look(it);
      if (!it.active) return;
      if (result) return finish(it, result);
      if (Date.now() - it.since >= GIVE_UP_AFTER) return finish(it, { kind: 'timeout' });
      redraw();
    }
  }

  // One look at the server: the outcome when it is certain, else nothing.
  async function look(it) {
    const docker = it.from.mode === 'docker';
    if (docker) {
      // The old container cannot report success; the running number can.
      const now = await readVersion(ANSWER_WAIT);
      if (now && now.current !== it.from.current) { spread(now); return { kind: 'done' }; }
    }
    const reply = await kit.call('/update/status', undefined, ANSWER_WAIT);
    if (!it.active) return null;
    if (!reply.ok || !reply.data.state) {
      if (it.live || it.sent) it.step = Math.max(it.step, PHASES.indexOf('restarting'));
      return null;
    }
    const state = reply.data.state, busy = !['idle', 'done', 'error'].includes(state.phase);
    const started = state.started_at || '';
    if (it.before === undefined && !busy && !it.live) it.before = started; // first sight is an old result
    if (!busy && (started ? started === it.before : !it.live)) return null;
    it.live = true;
    it.stashed = Boolean(state.stashed);
    it.back = state.phase === 'rolling_back';
    it.step = Math.max(it.step, PHASES.indexOf(it.back ? 'health_check' : state.phase));
    if (!state.result && state.phase !== 'error') return null;
    // The version may already read as new while the new code still struggles, so
    // outside Docker only the recorded result counts.
    if (state.result === 'success') return docker ? null : { kind: 'done' };
    return state.result === 'rolled_back' ? { kind: 'rolled_back', cause: state.cause }
      : { kind: 'error', text: state.error || t('cs.upd_err') };
  }

  // ---- drawing

  function status() {
    const v = version;
    if (v === null) return t('cs.upd_checking');
    if (!v) return html`${kit.mark.warn()} ${t('cs.upd_check_err')}`;
    if (v.update_available) {
      return html`🆕 ${t('cs.upd_have_new')} <b>v${v.latest}</b> ${t('cs.upd_running', { ver: v.current })} · ${place(v)}`;
    }
    return !v.latest || v.error ? html`v${v.current} · ${place(v)} · ${t('cs.upd_nocompare')}`
      : html`${kit.mark.ok()} ${t('cs.upd_latest', { ver: v.current })} · ${place(v)}`;
  }

  function noButton(v) {
    if (v.self_update_off === 'watchtower_off') {
      return html`<div>${t('cs.upd_wt_a')} <b>${t('cs.upd_wt_b')}</b> ${kit.info.btn()}</div>${kit.info.body(html`
        ${t('cs.upd_wt_c')} ${cmd('curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml')}
        ${cmd(PULL)} ${t('cs.upd_wt_d')} ${cmd('docker compose --profile update up -d')} ${t('cs.upd_wt_e')} ${cmd(PULL)}
        <div class="upd-aside">${t('cs.upd_wt_f')} <code>no configuration file provided: not found</code> ${t('cs.upd_wt_g')}
        ${cmd('docker ps --format \'{{.Names}}\\t{{.Label "com.docker.compose.project.working_dir"}}\'')}</div>`)}`;
    }
    if (v.self_update_off === 'no_token') {
      return html`<div>${t('cs.upd_nt_a')} <b>${t('cs.upd_nt_b')}</b> ${kit.info.btn()}</div>${kit.info.body(html`
        ${t('cs.upd_nt_c')} <b>Redeploy</b> ${t('cs.upd_nt_d')} ${cmd(PULL)}`)}`;
    }
    return html`<div>↻ ${t('cs.upd_fb_a')} <b>Redeploy</b> ${t('cs.upd_fb_b')} ${kit.code(PULL)}</div>`;
  }

  const whatsNew = () => html`<div class="upd-news"><b>${t('cs.upd_whatsnew')}</b>${news.map(r => html`
    <div class="upd-news-one"><b>v${r.version}</b> <span class="upd-date">${r.date}</span><ul>${(r.sections || []).flatMap(s => s.items)
      .slice(0, NEWS_ITEMS).map(item => html`<li>${list.inline(item)}</li>`)}</ul></div>`)}</div>`;

  function steps() {
    const done = run.result && run.result.kind === 'done';
    return html`<ol class="upd-steps">${STEPS.map((label, i) => {
      const past = done || i < run.step, here = !past && i === run.step;
      return html`<li class="${past ? 'upd-past' : here ? 'upd-here' : 'upd-next'}" ${here ? kit.raw('aria-current="step"') : ''}>${
        past ? kit.mark.ok() : here && run.active ? kit.mark.busy() : kit.ic('circle')} ${label()}</li>`;
    })}</ol>${run.back && html`<p class="kp-bad">↩ ${t('cs.upd_rolling')}</p>`}
    ${run.stashed && html`<p class="theg-phu">${kit.ic('package')} ${t('cs.upd_stashed')}</p>`}`;
  }

  function outcome() {
    if (run.active) {
      return elapsed() >= LONG_AFTER ? html`${kit.mark.busy()} ${t('cs.upd_pulling_long')}`
        : run.live || run.sent ? html`${kit.mark.busy()} ${t('cs.upd_running_now')}` : t('cs.upd_preparing');
    }
    const end = run.result;
    if (end.kind === 'done') return html`${kit.mark.ok()} ${t('cs.upd_done_reload')}`;
    if (end.kind === 'timeout') return html`${kit.mark.warn()} ${t('cs.upd_timeout')}`;
    if (end.kind === 'refused') return html`${kit.mark.warn()} ${end.text} ${end.command && html`${t('cs.upd_run')} ${cmd(end.command)}`}`;
    if (end.kind === 'rolled_back') {
      return html`↩ ${t('cs.upd_rb_a')} <b>${t('cs.upd_rb_b')}</b>.${
        end.cause && html` ${t('cs.upd_rb_cause')} ${kit.code(end.cause)}.`}`;
    }
    return html`${kit.mark.warn()} ${end.text} ${t('cs.upd_see')} <code>update.log</code>.`;
  }
  function wayBack() {
    const before = run.from.previous_version;
    return html`<div class="upd-back">${t('cs.upd_rb_docker')} ${cmd('docker compose pull && docker compose up -d')}
      ${before && html`${t('cs.upd_pin_a')} ${cmd(`ghcr.io/vuongtex/naota:${before}`)} ${t('cs.upd_pin_b')}`}</div>`;
  }

  function draw() {
    const v = version, busy = Boolean(run && run.active), star = window.NaotaStar;
    const refused = run && run.result && run.result.kind === 'refused';
    const off = busy ? kit.raw('disabled') : '';
    return html`<section class="upd-card" aria-label="${t('cs.upd_aria')}">
      <div class="upd-top"><b>NAOTA</b><span class="theg-nhan">${v ? `v${v.current}` : '…'}</span></div>
      <div class="theg-phu" role="status">${status()}</div>
      ${v && v.update_available && !v.can_self_update && html`<div class="theg-phu upd-why">${noButton(v)}</div>`}
      ${v && v.update_available && news.length > 0 && whatsNew()}
      <div class="nhap-lam"><button type="button" class="gcard-btn ghost" data-do="recheck" ${off}>${t('qs.recheck')}</button>
        ${v && v.update_available && v.can_self_update && html`<button type="button" class="gcard-btn" data-do="update" ${off}>${
          kit.ic('upload-cloud')} ${t('cs.upd_now')}</button>`}</div>
      ${run && !refused && steps()}
      <div class="kp-note" role="status">${run && outcome()}</div>
      ${run && run.result && run.result.kind === 'timeout' && run.from.mode === 'docker' && wayBack()}
      ${star && html`<div class="upd-star">${kit.raw(star.theUngHo())}</div>`}
    </section>`;
  }

  // deps: isCurrent(), confirm(text), reloadWhenReady()
  function render(host, deps = {}) {
    const root = document.createElement('div');
    root.className = 'upd-page';
    const slots = [0, 0].map(() => root.appendChild(document.createElement('div')));
    host.replaceChildren(root);
    list.forget();
    news = [];
    if (!run || !run.active) { run = null; version = null; }
    const below = list.render(slots[1], deps);
    card = kit.view(slots[0], '', draw, {
      async recheck() {
        version = null;
        news = [];
        redraw();
        await load(true);
        await below.show(0);
      },
      update() { startUpdate(deps); }, // not awaited: its lock is run.active
    }, deps.isCurrent);
    card.root.addEventListener('click', ev => {
      if (ev.target.closest('.sao-ho .sao-di') && window.NaotaStar) window.NaotaStar.open();
    });
    return Promise.all([load(false), below.ready]);
  }

  window.NaotaUpdatePage = { render, boot };
})();
