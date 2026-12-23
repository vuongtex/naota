// The API token tab of the Integrations page.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const DOCS = 'https://github.com/vuongtex/naota/blob/main/docs/';
  const SCOPES = {
    chat: () => t('cs.tk_scope_chat'), full: () => t('cs.tk_scope_full'), sync: () => t('cs.tk_scope_sync'),
  };

  // deps: time(unix) -> text, confirm(text), isCurrent()
  function render(host, deps = {}) {
    let keys = null, failed = '', made = '', scope = 'chat';

    const row = key => html`<div class="acs-key">
      <div class="acs-grow acs-lines"><b>${key.name || t('cs.tk_noname')}</b>
        <div class="acs-sub"><code>${key.prefix}…</code> · ${SCOPES[key.scope] ? SCOPES[key.scope]() : key.scope} · ${
          key.last_used_at ? html`${t('cs.tk_last_used')} ${deps.time ? deps.time(key.last_used_at) : ''}` : t('cs.tk_never_used')}</div></div>
      <button type="button" class="gcard-btn ghost acs-small" data-do="revoke" data-id="${key.id}">${t('cs.tk_revoke')}</button>
    </div>`;
    const list = () => (keys ? (keys.length ? keys.map(row) : html`<p class="theg-phu">${t('cs.tk_empty')}</p>`)
      : failed ? html`<p class="theg-phu">${failed}</p>` : kit.loading());
    const fresh = v => html`<div class="acs-new">
      <div class="acs-new-head">${kit.mark.ok()} ${t('cs.ac_tk_new_hd')}</div>
      <code class="kp-cmd acs-token" data-token>${made}</code>
      <div class="nhap-lam">${v.copyButton('Copy')}
        <button type="button" class="gcard-btn ghost" data-do="hide">${t('cs.ac_tk_hide')}</button></div>
      <p class="theg-phu">${t('cs.ac_tk_paste')} ${kit.code(`naota login ${window.location.origin} --token <token>`)}</p>
      <p class="theg-phu">${t('cs.ac_tk_nocli')} ${kit.code('pip install naota-cli')} · ${doc('24-cli-terminal.md', t('cs.ac_tk_seedoc'))}</p>
    </div>`;
    const doc = (file, label) => html`<a href="${DOCS + file}" target="_blank" rel="noopener">${label} ↗</a>`;
    const option = (value, label) => html`<option value="${value}" ${scope === value ? kit.raw('selected') : ''}>${label}</option>`;

    const draw = v => html`
      <div class="theg-phu acs-intro">${kit.info.pair(html`${t('cs.ac_tk_intro_a')} <b>Naota CLI</b> ${t('cs.ac_tk_intro_b')}`)}</div>
      <div class="theg acs-card">
        <div data-enter="create">
          <label class="nhap-nhan2" for="acsKeyName">${t('cs.ac_tk_name')}</label>
          <input class="nhap-o" id="acsKeyName" data-keep="name" maxlength="60" autocomplete="off" placeholder="${t('cs.ac_tk_name_ph')}">
          <label class="nhap-nhan2" for="acsKeyScope">${t('cs.ac_tk_scope')}</label>
          <select class="nhap-o" id="acsKeyScope" data-change="scope">${option('chat', t('cs.ac_tk_scope_chat'))}${option('full', t('cs.ac_tk_scope_full'))}</select>
          <div class="nhap-lam"><button type="button" class="gcard-btn" data-do="create">${t('cs.ac_tk_create')}</button></div>
        </div>
        ${v.note('create')}
        ${made && fresh(v)}
        ${v.note('list')}
        <div class="acs-list">${list()}</div>
        <div class="acs-foot">${doc('24-cli-terminal.md', t('cs.ac_doc_cli'))} ${doc('14-bao-mat-tai-khoan.md', t('cs.ac_doc_sec'))}</div>
      </div>`;

    async function load(v) {
      const reply = await kit.call('/auth/tokens');
      if (!v.alive()) return;
      if (reply.ok && Array.isArray(reply.data.tokens)) keys = reply.data.tokens;
      else { keys = null; failed = reply.offline ? t('cs.ch_net_err') : t('cs.tk_read_err'); }
      v.draw();
    }

    const page = kit.view(host, 'khungtrang-phan', draw, {
      scope(el) { scope = el.value; },
      async create(el, v) {
        const box = v.root.querySelector('[data-keep="name"]');
        v.say('create', t('cs.ac_creating'), 'busy');
        const reply = await kit.call('/auth/tokens', { name: box.value.trim(), scope });
        if (!v.alive()) return;
        if (!reply.ok || !reply.data.token) return v.say('create', kit.why(reply, t('cs.ac_tk_fail')), 'bad');
        made = reply.data.token;
        v.say('create', '');
        v.newCopy();
        v.root.querySelector('[data-keep="name"]').value = '';
        v.draw();
        await load(v);
      },
      copy: (el, v) => v.copy(made, v.root.querySelector('[data-token]')),
      hide(el, v) { made = ''; v.draw(); },
      async revoke(el, v) {
        const id = el.dataset.id;
        if (!await kit.ask(deps, t('cs.tk_revoke_confirm'))) return;
        const reply = await kit.call('/auth/tokens/revoke', { id });
        if (!v.alive()) return;
        v.say('list', reply.ok ? '' : kit.why(reply, t('cs.ac_err_dot')), 'bad');
        if (!reply.offline) await load(v);
      },
    }, deps.isCurrent);
    return load(page);
  }

  window.NaotaApiKeys = { render };
})();
