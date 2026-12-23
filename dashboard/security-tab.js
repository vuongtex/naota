// The Security tab of the Account page: overview, second factor, devices, log.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const LEVELS = ['st-err', 'st-run', 'st-start'];
  const read = () => kit.call('/auth/security?limit=100');

  function paintDot(dot, d) {
    if (!dot) return;
    const bad = d.outside_change || d.totp_broken || (d.public && !d.totp_enabled);
    dot.classList.remove(...LEVELS);
    dot.classList.add('kenhtk-cham', bad ? 'st-err' : d.totp_enabled ? 'st-run' : 'st-start');
  }
  // For the Account page: the dot must be right while another tab is open.
  async function refreshDot(dot) {
    const reply = await read();
    if (reply.ok) paintDot(dot, reply.data);
  }

  // The icon tells the level, not the subject.
  const MARKS = { '': kit.mark.ok, warn: () => kit.ic('triangle-alert'), bad: kit.mark.warn };
  function overview(d, time) {
    const last = d.last_login, warn = 'warn', bad = 'bad', number = n => html`<b>${n || 0}</b>`;
    const rows = [
      d.outside_change && [t('sec.ov_outside'), time(d.outside_change.ts), bad],
      !d.has_password && [t('sec.ov_password'), t('sec.ov_password_none'), bad],
      [t('sec.ov_2fa'), ...(d.totp_broken ? [t('sec.ov_2fa_broken'), bad] : d.totp_enabled ? [t('sec.ov_on'), '']
        : [t('sec.ov_off'), d.public ? bad : warn])],
      [t('sec.ov_devices'), number((d.sessions || []).length), ''],
      [t('sec.ov_last'), last ? [time(last.ts), last.ip, window.NaotaSecurityLog.deviceName(last.ua)]
        .filter(Boolean).join(' · ') : t('sec.none'), ''],
      [t('sec.ov_fails'), number(d.fails_7d), d.fails_7d > 0 ? warn : ''],
      [t('sec.ov_tokens'), number(d.tokens), ''],
      d.env_password_set && [t('sec.ov_env_pw'), t('sec.ov_env_pw_v'), warn],
      d.reset_2fa_env_set && [t('sec.ov_env_reset'), t('sec.ov_env_reset_v'), warn],
    ].filter(Boolean);
    return html`<ul class="acs-plain">${rows.map(([name, value, level]) => html`<li class="acs-ov ${level && `acs-ov-${level}`}">
      <span>${MARKS[level]()}</span><span class="acs-ov-name">${name}</span> <span class="acs-ov-value">${value}</span></li>`)}</ul>
      <div class="theg-phu">${kit.info.pair(t('sec.ov_info'))}</div>`;
  }

  const device = (s, time) => html`<li class="acs-row acs-device">
    <div class="acs-grow acs-lines"><b>${window.NaotaSecurityLog.deviceName(s.ua) || t('sec.dev_unknown')}</b>
      ${(s.current || s.remember === false) && html`<div class="acs-tags">${s.current && html`<span class="acs-tag">${t('sec.this_device')}</span>`}
        ${s.remember === false && html`<span class="acs-tag">${t('sec.not_remembered')}</span>`}</div>`}
      <div class="acs-sub">${[s.last_ip || s.ip, `${t('sec.last_active')} ${time(s.last)}`, `${t('sec.signed_in')} ${time(s.created)}`]
        .filter(Boolean).join(' · ')}</div></div>
    ${!s.current && html`<button type="button" class="gcard-btn ghost acs-small" data-do="end" data-id="${s.id}">${t('sec.end_one')}</button>`}
  </li>`;

  // deps: hasPassword, dot (element), time(unix) -> text, confirm(text), isCurrent(), reload()
  function render(host, deps = {}) {
    const root = document.createElement('div');
    const slots = [0, 0, 0, 0].map(() => root.appendChild(document.createElement('div')));
    host.replaceChildren(root);
    const time = ts => (ts && deps.time ? deps.time(ts) : '');
    let data = null, message = '';
    const waiting = () => (message ? html`<p class="theg-phu">${message}</p>` : kit.loading());

    const top = kit.view(slots[0], 'khungtrang-phan', () => html`<div class="theg acs-card">${
      data ? overview(data, time) : waiting()}</div>`, {}, deps.isCurrent);
    if (deps.hasPassword) window.NaotaTwoFactor.render(slots[1], { ...deps, onChange: () => load() });
    const devices = kit.view(slots[2], 'khungtrang-phan', v => {
      const list = (data && data.sessions) || [];
      return html`<h3>${t('sec.devices_head')} ${kit.info.btn()}</h3>${kit.info.body(t('sec.devices_info'))}
        <div class="theg acs-card">${!data ? waiting() : list.length
          ? html`<ul class="acs-plain">${list.map(s => device(s, time))}</ul>` : html`<p class="theg-phu">${t('sec.no_devices')}</p>`}
          <div class="nhap-lam"><button type="button" class="gcard-btn ghost" data-do="others" ${
            list.some(s => !s.current) ? '' : kit.raw('disabled')}>${t('sec.revoke_others')}</button></div>
          ${v.note('ended')}</div>`;
    }, {
      end: (el, v) => end(v, { id: el.dataset.id }),
      async others(el, v) {
        if (await kit.ask(deps, t('sec.revoke_others_confirm'))) await end(v, { others: '1' });
      },
    }, deps.isCurrent);
    const showLog = window.NaotaSecurityLog.render(slots[3], deps);

    async function end(v, fields) {
      const reply = await kit.call('/auth/sessions/revoke', fields);
      // ok:false with nothing ended and no reason: that device had already left.
      const gone = !reply.ok && reply.status === 200 && !reply.data.error;
      if (!v.alive()) return;
      if (reply.ok) v.say('ended', t('sec.revoked_n', { n: reply.data.ended }));
      else v.say('ended', gone ? '' : kit.why(reply, t('cs.ac_err_dot')), 'bad');
      if (reply.ok || gone) await load();
    }
    async function load() {
      const reply = await read();
      if (reply.ok) paintDot(deps.dot, reply.data); // even when the owner moved to the next tab
      if (!top.alive()) return;
      if (reply.ok) data = reply.data;
      else { data = null; message = kit.why(reply, t('sec.read_err')); }
      top.draw();
      devices.draw();
      showLog(data && (data.events || []), message);
    }
    return load();
  }

  window.NaotaSecurityTab = { render, refreshDot };
})();
