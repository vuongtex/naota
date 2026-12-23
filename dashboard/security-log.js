// The security log on the Security tab, and the name of a device.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const ROWS = 100;

  // The same table as device_name in server/security_log.py, held together by
  // tests/ua_cases.json. First match wins.
  const BROWSERS = [['Zalo', /[Zz]alo/], ['Edge', /Edg(e|A|iOS)?\//], ['Opera', /OPR\/|OPiOS\/|OPT\/|Opera[ /]/],
    ['Firefox', /Firefox\/|FxiOS\//], ['Chrome', /Chrome\/|CriOS\//], ['Safari', /Safari\//],
    ['curl', /curl\//], ['Python', /[Pp]ython/]];
  const SYSTEMS = [['iPad', /iPad/], ['iPhone', /iPhone/], ['Android', /Android/],
    ['Windows', /Windows/], ['macOS', /Mac OS|Macintosh/], ['Linux', /Linux/]];
  function deviceName(ua) {
    const text = String(ua || '');
    const found = [BROWSERS, SYSTEMS].map(table => (table.find(([, mark]) => mark.test(text)) || [''])[0]);
    return found.filter(Boolean).join(' · ') || text.trim().slice(0, 40);
  }

  const NAMES = {
    login_new_network: 'sec.ev.login_new_network', login_recovery_code: 'sec.ev.login_recovery_code',
    setup: 'sec.ev.setup', username_changed: 'sec.ev.username_changed', password_changed: 'sec.ev.password_changed',
    '2fa_enabled': 'sec.ev.2fa_enabled', '2fa_disabled': 'sec.ev.2fa_disabled',
    '2fa_recovery_regenerated': 'sec.ev.2fa_recovery_regenerated', token_created: 'sec.ev.token_created',
    login_disabled: 'sec.ev.login_disabled', env_account_created: 'sec.ev.env_account_created',
    env_account_reset: 'sec.ev.env_account_reset', env_2fa_reset: 'sec.ev.env_2fa_reset',
    auth_changed_outside: 'sec.ev.auth_changed_outside', setup_blocked: 'sec.ev.setup_blocked',
    account_clear_blocked: 'sec.ev.account_clear_blocked', github_connected: 'sec.ev.github_connected',
    github_changed: 'sec.ev.github_changed', github_disconnected: 'sec.ev.github_disconnected',
    login_fail: 'sec.ev.login_fail', login_2fa_fail: 'sec.ev.login_2fa_fail', login_locked: 'sec.ev.login_locked',
    agent_secret_blocked: 'sec.ev.agent_secret_blocked', login_ok: 'sec.ev.login_ok', logout: 'sec.ev.logout',
    token_revoked: 'sec.ev.token_revoked', sessions_revoked: 'sec.ev.sessions_revoked',
  };
  const DETAILS = {
    'unknown username': 'sec.d_unknown_user', 'wrong password': 'sec.d_wrong_pw', password: 'sec.d_pw',
    'password+2fa': 'sec.d_pw_2fa', setup: 'sec.d_setup',
  };
  const word = (table, code) => {
    const key = Object.hasOwn(table, code) ? table[code] : '';
    return key && t(key) !== key ? t(key) : code;
  };
  const isLogin = e => (/^login_/.test(e.event) && e.event !== 'login_disabled')
    || e.event === 'logout' || e.event === 'sessions_revoked';
  const isLoud = e => e.level === 'alert' || e.level === 'warn';
  const FILTERS = [
    ['all', () => t('sec.filter_all'), () => true], ['login', () => t('sec.filter_login'), isLogin],
    ['change', () => t('sec.filter_change'), e => !isLogin(e)], ['warn', () => t('sec.filter_warn'), isLoud],
  ];
  let chosen = 'all'; // kept until the page is loaded again

  const line = (e, time) => html`<li class="acs-row acs-lines">
    <div class="acs-event ${isLoud(e) ? `acs-${e.level}` : ''}">${isLoud(e) && kit.mark.warn()} <b>${word(NAMES, String(e.event))}</b></div>
    <div class="acs-sub">${[time(e.ts), e.ip, deviceName(e.ua), e.user, e.detail && word(DETAILS, String(e.detail))]
      .filter(Boolean).join(' · ')}</div></li>`;

  // Returns show(events, message): null events with no message means "loading".
  function render(slot, deps = {}) {
    let events = null, message = '';
    const time = ts => (ts && deps.time ? deps.time(ts) : '');
    const body = () => {
      if (!events) return message ? html`<p class="theg-phu">${message}</p>` : kit.loading();
      const keep = FILTERS.find(([id]) => id === chosen)[2];
      const rows = events.slice(0, ROWS).filter(keep);
      return rows.length ? html`<ul class="acs-plain">${rows.map(e => line(e, time))}</ul>`
        : html`<p class="theg-phu">${t('sec.log_empty')}</p>`;
    };
    const page = kit.view(slot, 'khungtrang-phan', () => html`
      <h3>${t('sec.log_head')} ${kit.info.btn()}</h3>${kit.info.body(t('sec.log_info'))}
      <div class="theg acs-card">
        <div class="acs-pills">${FILTERS.map(([id, label]) => html`<button type="button" class="acs-pill" data-fast
          data-do="filter" data-id="${id}" aria-pressed="${String(id === chosen)}">${label()}</button>`)}</div>
        ${body()}
      </div>`, { filter(el, v) { chosen = el.dataset.id; v.draw(); } }, deps.isCurrent);
    return (list, text) => { events = list; message = text || ''; page.draw(); };
  }

  window.NaotaSecurityLog = { render, deviceName };
})();
