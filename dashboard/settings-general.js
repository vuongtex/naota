// The small blocks of the General tab: machine state, screen language, time
// zone, brain map, brain clean-up, AI image mark.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const HOME_ZONE = 'Asia/Ho_Chi_Minh';
  const SERVER_DEFAULT = 'en'; // sent when the server does not speak the chosen language
  const PROVIDERS = {
    openrouter: 'OpenRouter', openai: 'OpenAI API', 'openai-oauth': 'ChatGPT OAuth', 'anthropic-cli': 'Claude CLI',
  };
  const at = (box, path) => path.split('.').reduce((v, k) => (v == null ? undefined : v[k]), box);

  // ---- languages, also used by the side bar and at start-up

  let serverSpeaks = [];
  const codes = list => (Array.isArray(list) ? list.filter(l => l && l.ma) : []);
  function languages(settings) {
    serverSpeaks = codes(at(settings, 'lang_list')).map(l => l.ma);
    const own = codes(at(settings, 'ui_lang_list'));
    return own.length ? own : codes(at(settings, 'lang_list'));
  }
  const languageToSave = code => (!serverSpeaks.length || serverSpeaks.includes(code) ? code : SERVER_DEFAULT);
  // Saves go one after the other, so the last choice is the one that stays.
  let queue = Promise.resolve();
  const inTurn = job => { queue = queue.then(job).catch(() => null); return queue; };

  // ---- blocks; ctx: settings, deps

  function group(host, title, sub, bodyClass = '') {
    const box = document.createElement('details');
    box.className = 'caidat-nhom';
    box.open = true;
    const head = document.createElement('summary');
    head.className = 'cds-head';
    const body = document.createElement('div');
    body.className = `caidat-nhom-than ${bodyClass}`;
    box.append(head, body);
    host.append(box);
    kit.view(head, 'cds-head-in', () => html`<span class="acs-grow"><b>${title()}</b><span class="cds-head-sub">${sub()}</span></span>
      <span class="cds-arrow">${kit.ic('chevron-down')}</span>`);
    return { box, body };
  }

  function machine(host, { settings, deps }) {
    const provider = at(settings, 'model.main.provider')
      || (at(settings, 'model.engine') === 'openrouter' ? 'openrouter' : 'anthropic-cli');
    const listed = (at(settings, 'model.providers') || []).find(p => p && p.id === provider);
    const model = at(settings, 'model.main.model')
      || (provider === 'openrouter' ? at(settings, 'model.openrouter_model') : at(settings, 'model.claude_model'));
    const tile = (name, value) => html`<div class="cds-tile" tabindex="0" title="${value}">
      <span class="cds-tile-name">${name}</span><span class="cds-tile-value">${value}</span></div>`;
    const link = (page, icon, label, sub) => html`<button type="button" class="cds-link" data-do="go" data-id="${page}" title="${sub}">
      <span class="cds-link-icon">${icon}</span><b>${label}</b><span>${sub}</span></button>`;
    kit.view(host, '', () => html`<div class="cds-tiles">
        ${tile('Engine', (listed && listed.label) || PROVIDERS[provider] || provider)}
        ${tile('Model', model || t('common.default'))}
        ${tile('Workspace', settings.workspace_name || 'NAOTA')}
        ${tile('Telegram', at(settings, 'telegram.enabled') ? t('settings.on') : t('settings.off'))}</div>
      <div class="cds-links">${link('models', '◈', t('page.models.label'), t('settings.link_models_sub'))}
        ${link('channels', kit.ic('send'), t('page.channels.label'), t('settings.link_channels_sub'))}</div>`,
    { go: el => deps.go(el.dataset.id) });
  }

  // A small card: bold name (with (i) right after it), a tag at the far end.
  const card = (name, tag, content, explain) => html`<div class="caidat-the3"><div class="caidat-the3-dau cds-card-head">
    <b>${name}${explain && html` ${kit.info.btn()}`}</b>${tag && html` <span class="theg-nhan">${tag}</span>`}</div>${
    explain && kit.info.body(explain)}${content}</div>`;

  function brainMap(host, { settings, deps }) {
    kit.view(host, '', v => {
      const on = at(settings, 'dashboard.graph_enabled') !== false;
      return card(t('settings.graph'), on ? t('settings.tag_on') : t('settings.tag_off'), html`<p>${t('settings.graph_desc')}</p>
        <div class="nhap-lam"><button type="button" class="gcard-btn ${on ? 'ghost' : ''}" data-do="flip">${on ? t('settings.graph_off') : t('settings.graph_on')}</button></div>${v.note('map')}`);
    }, {
      async flip(el, v) {
        const on = at(settings, 'dashboard.graph_enabled') === false;
        const reply = await deps.save('dashboard', { graph_enabled: on });
        if (!reply || !reply.ok) return v.say('map', (reply && reply.error) || t('settings.save_failed'), 'bad');
        settings.dashboard = { ...settings.dashboard, graph_enabled: on };
        if (deps.showGraph) deps.showGraph(on);
        v.say('map', '');
        v.draw();
      },
    });
  }

  function cleanUp(host, { deps }) {
    let running = false, result = null;
    const outcome = () => {
      if (!result) return '';
      if (!result.ok) return html`<span class="kp-bad">${kit.mark.warn()} ${kit.why(result, t('cs.st_mig_err'))}</span>`;
      const moved = result.data.moved || [], skipped = result.data.skipped || [];
      return html`<div>${kit.mark.ok()} ${moved.length ? `${t('cs.ov_mig_moved')} ${moved.join(', ')}` : t('cs.st_mig_ok')}</div>
        ${skipped.length > 0 && html`<div class="cds-dim">${t('cs.ov_mig_skipped')} ${skipped.join('; ')}</div>`}`;
    };
    kit.view(host, '', () => card(t('settings.migrate'), '', html`
      <button type="button" class="gcard-btn ghost" data-do="migrate">${running ? t('cs.ov_mig_running') : t('settings.migrate_btn')}</button>
      <div class="kp-note" role="status">${outcome()}</div>`, t('settings.migrate_desc')), {
      async migrate(el, v) {
        if (!await kit.ask(deps, t('cs.st_mig_confirm'))) return;
        running = true; result = null;
        v.draw();
        result = await kit.call('/brain/migrate', { brain: (deps.brain && deps.brain()) || '' });
        running = false;
        v.draw();
      },
    });
  }

  function imageMark(host) { // read only on purpose: the law forbids removing the mark
    kit.view(host, '', () => card(t('settings.c2pa'), t('settings.c2pa_keeping'),
      html`<div class="theg-phu">${t('settings.c2pa_meta_keep')}</div>`, t('settings.c2pa_desc')));
  }

  function languageAndZone(host, { settings, deps }) {
    let saved = at(settings, 'locale.tz') || at(settings, 'locale_fmt.tz') || HOME_ZONE, zone = saved, turn = 0;
    const list = languages(settings);
    const now = () => (window.NaotaI18n ? window.NaotaI18n.lang() : '');
    const toast = (text, bad) => deps.toast && deps.toast(text, bad);
    const zones = () => (window.NaotaTz ? kit.raw(window.NaotaTz.options(zone)) : html`<option value="${zone}" selected>${zone}</option>`);
    const field = (id, name, explain, control) => html`<div class="nhanh-truong"><label class="nhanh-nhan2" for="${id}">${name} ${kit.info.btn()}</label>
      ${control}</div>${kit.info.body(explain)}`;
    kit.view(host, 'nhanh-khoi', v => html`<div class="noi2-nhan2">${t('settings.grp_lang')}</div>
      ${field('cdsLang', t('settings.ui_lang.title'), html`${t('settings.ui_lang.hint')} <b>${t('settings.ui_lang.beta')}</b>`,
        html`<select class="nhap-o" id="cdsLang" data-change="lang">${list.map(l => html`<option value="${l.ma}" ${
          l.ma === now() ? kit.raw('selected') : ''}>${l.ten || l.ma}</option>`)}</select>`)}
      ${field('cdsZone', t('settings.tz.title'), t('settings.tz.hint'),
        html`<select class="nhap-o" id="cdsZone" data-change="zone">${zones()}</select>`)}
      <div class="theg-phu">${window.NaotaTz && t('tz.now_there', { time: window.NaotaTz.nowIn(zone) })}</div>
      ${v.note('zone')}`, {
      async lang(el, v) {
        const code = el.value;
        try { await window.NaotaI18n.setLang(code); } catch { /* words not loaded: the choice still counts */ }
        const reply = await inTurn(() => deps.save('locale', { ui_lang: languageToSave(code) }));
        if (!reply || !reply.ok) toast((reply && reply.error) || t('settings.save_failed'), true);
        if (v.alive()) v.draw();
      },
      async zone(el, v) {
        const wanted = zone = el.value, mine = ++turn;
        v.draw();
        const reply = await inTurn(() => deps.save('locale', { tz: wanted }));
        const good = Boolean(reply && reply.ok);
        if (good) { saved = wanted; settings.locale = { ...settings.locale, tz: wanted }; }
        if (mine !== turn) return; // a newer choice is on its way
        if (good) { v.say('zone', ''); return toast(t('settings.tz.saved'), false); }
        zone = saved;
        v.draw();
        v.say('zone', (reply && reply.error) || t('settings.save_failed'), 'bad');
      },
    });
  }

  window.NaotaSettingsGeneral = {
    group, machine, brainMap, cleanUp, imageMark, languageAndZone, languages, languageToSave,
  };
})();
