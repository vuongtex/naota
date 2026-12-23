'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
const { open, run, later, DASH } = require('./fake_dom.js');
const FILES = ['page-kit.js', 'api-keys.js', 'security-log.js', 'two-factor.js', 'security-tab.js'];
const time = ts => `@${ts}`;
const EVIL = '<img src=x onerror=alert(1)>';

function keysPage(extra) {
  const box = { tokens: [], fail: null };
  const page = open(FILES, (url, method, f) => {
    if (box.fail) return box.fail(url, method, f);
    if (url === '/auth/tokens' && method === 'POST') {
      const made = { id: `tok_${box.tokens.length}`, name: f.name, scope: f.scope, prefix: 'nts_abcdefgh', last_used_at: 0 };
      box.tokens.push(made);
      return { body: { ok: true, ...made, token: 'nts_SECRET' } };
    }
    if (url === '/auth/tokens/revoke') box.tokens = box.tokens.filter(k => k.id !== f.id);
    return { body: { ok: true, tokens: box.tokens } };
  }, extra);
  return { page, box, show: () => page.win.NaotaApiKeys.render(page.host, { time }) };
}

const SAFE = { ok: true, has_password: true, totp_enabled: true, totp_broken: false, public: true, tokens: 2, sessions: [],
  last_login: null, fails_7d: 0, outside_change: null, events: [], env_password_set: false, reset_2fa_env_set: false };
function tabPage(data, status = {}, more = {}) {
  const box = { data: { ...SAFE, ...data }, status: { totp_enabled: false, totp_recovery_left: 0, ...status }, posts: {} };
  const page = open(FILES, (url, method, f) => {
    if (box.down) return null;
    if (method === 'POST') return (box.posts[url] || (() => ({ body: { ok: true, ended: 1 } })))(f);
    return { body: url === '/auth/status' ? box.status : box.data };
  });
  page.dot = page.doc.createElement('i');
  return { page, box, show: () => page.win.NaotaSecurityTab.render(page.host, { time, dot: page.dot, hasPassword: false, ...more }) };
}
const tfaPage = (status, more) => {
  const it = tabPage({}, status);
  return { ...it, show: () => it.page.win.NaotaTwoFactor.render(it.page.host, more || {}) };
};

run({
  async 'khoa-api H1: a new token is shown once, with commands'() {
    const { page, show, box } = keysPage();
    await show();
    assert(page.text().includes('[cs.tk_empty]') && page.$('select').value === 'chat');
    page.$('[data-keep="name"]').value = ' máy kho ';
    await page.pick('select', 'full');
    await page.click('[data-do="create"]');
    assert.deepStrictEqual(page.posts()[0].fields, { name: 'máy kho', scope: 'full' });
    assert(page.text().includes('nts_SECRET') && page.text().includes('naota login http://nha.test:7790 --token <token>'));
    assert(page.text().includes('pip install naota-cli') && page.$('[data-keep="name"]').value === '');
    await page.click('[data-do="copy"]');
    assert(page.copied === 'nts_SECRET' && page.text().includes('[cs.ac_copied]'));
    await page.click('[data-do="hide"]');
    assert(!page.text().includes('nts_SECRET') && box.tokens.length === 1 && page.sent.every(s => s.cache === 'no-store'));
    const links = page.host.querySelectorAll('a');
    assert(links.length === 2 && links.every(a => a.getAttribute('rel') === 'noopener' && a.getAttribute('target') === '_blank'));
  },
  async 'khoa-api M5: double click, second Enter and composing make one token'() {
    const { page, show, box } = keysPage();
    await show();
    const button = page.$('[data-do="create"]'), name = page.$('[data-keep="name"]');
    await page.key(name, 'Enter', { isComposing: true });
    await page.key(name, 'Enter', { keyCode: 229 });
    assert(box.tokens.length === 0);
    page.key(name, 'Enter');
    page.key(name, 'Enter');
    button.dispatchEvent({ type: 'click', detail: 1 });
    await page.settle();
    await page.click('[data-do="create"]', 2);
    assert.strictEqual(box.tokens.length, 1);
  },
  async 'khoa-api M6: no network keeps the name and frees the button'() {
    const { page, show, box } = keysPage();
    await show();
    page.$('[data-keep="name"]').value = 'máy kho';
    box.fail = () => null;
    await page.click('[data-do="create"]');
    assert(page.text().includes('[cs.ch_net_err]') && !page.text().includes('Failed to fetch'));
    assert(page.$('[data-keep="name"]').value === 'máy kho' && !page.$('[data-do="create"]').disabled);
    box.fail = () => ({ status: 400, body: { ok: false, error: EVIL } });
    await page.click('[data-do="create"]');
    assert(page.text().includes(EVIL) && !page.$('img'));
    box.fail = () => ({ status: 500, page: true });
    await page.click('[data-do="create"]');
    assert(page.text().includes('[cs.ac_tk_fail]'));
    await show();
    assert(page.text().includes('[cs.tk_read_err]'));
  },
  async 'khoa-api H3: list, names, revoke with a question'() {
    const { page, show, box } = keysPage();
    box.tokens = [{ id: 'a', name: EVIL, prefix: 'nts_1', scope: 'sync', last_used_at: 5 }, { id: 'b', name: '', prefix: 'nts_2', scope: 'odd' }];
    await show();
    assert(page.text().includes(EVIL) && page.text().includes('[cs.tk_scope_sync] · [cs.tk_last_used] @5'));
    assert(page.text().includes('[cs.tk_noname]') && page.text().includes('odd · [cs.tk_never_used]'));
    page.win.confirm = () => false;
    await page.click('[data-id="a"]');
    assert(page.posts().length === 0);
    page.win.confirm = () => true;
    await page.click('[data-id="a"]');
    assert(page.posts()[0].fields.id === 'a' && !page.$('[data-id="a"]') && page.$('[data-id="b"]'));
    box.fail = url => (url.endsWith('revoke') ? null : { body: { tokens: box.tokens } });
    await page.click('[data-id="b"]');
    assert(page.text().includes('[cs.ch_net_err]') && page.$('[data-id="b"]'));
  },
  async 'A5: results start with a mark, work in progress has none'() {
    const slow = later(), { page, show, box } = keysPage();
    box.tokens = [{ id: 'a', prefix: 'nts_1', scope: 'chat' }];
    await show();
    const mark = name => { const svg = page.$(`[data-note="${name}"] svg`); return svg && svg.getAttribute('data-ic'); };
    box.fail = () => slow.promise;
    await page.click('[data-do="create"]');
    assert(page.text('[data-note="create"]') === '[cs.ac_creating]' && !mark('create'));
    slow.done(null);
    await page.settle();
    assert(mark('create') === 'triangle-alert');
    await page.click('[data-id="a"]');
    assert(mark('list') === 'triangle-alert');
    const tab = tabPage({ sessions: [{ id: 'x', last: 1, created: 1 }] });
    await tab.show();
    const ended = () => tab.page.$('[data-note="ended"] svg').getAttribute('data-ic');
    await tab.page.click('[data-id="x"]');
    assert(ended() === 'circle-check');
    tab.box.posts['/auth/sessions/revoke'] = () => null;
    await tab.page.click('[data-id="x"]');
    assert(ended() === 'triangle-alert');
    const tfa = tfaPage({ totp_enabled: true, totp_recovery_left: 9 });
    await tfa.show();
    await tfa.page.click('[data-do="regen"]');
    assert(tfa.page.$('[data-note="main"] svg').getAttribute('data-ic') === 'triangle-alert');
  },
  async 'A6: the copy button itself says how it went, until another key is made'() {
    const { page, show } = keysPage();
    await show();
    await page.click('[data-do="create"]');
    assert(page.text('[data-do="copy"]') === 'Copy' && page.$('[data-heard]').getAttribute('role') === 'status');
    const button = page.$('[data-do="copy"]');
    await page.click(button);
    assert(button.isConnected && page.text('[data-do="copy"]') === '[cs.ac_copied]' && page.text('[data-heard]') === '[cs.ac_copied]');
    await page.speak('nl');
    assert(page.text('[data-do="copy"]') === 'nl[cs.ac_copied]');
    await page.click('[data-do="create"]');
    assert(page.text('[data-do="copy"]') === 'Copy' && page.text('[data-heard]') === '');
    page.win.navigator = {};
    await page.click('[data-do="copy"]');
    assert(page.text('[data-do="copy"]') === 'nl[cs.ac_copy_manual]' && page.picked.textContent === 'nts_SECRET');
  },
  async 'A8: the state line stays on top while setting up and with the codes'() {
    for (const [status, words] of [[{}, '[cs.tfa_off_note]'], [{ totp_broken: true }, '[cs.tfa_broken_a]'], [{ totp_enabled: true, totp_recovery_left: 1 }, '[cs.tfa_on_a]']]) {
      const { page, show, box } = tfaPage(status);
      const onTop = () => assert(page.$('.acs-card').children[0].textContent.includes(words), words);
      box.posts['/auth/2fa/start'] = () => ({ body: { ok: true, secret: 'S', qr_svg: '' } });
      box.posts['/auth/2fa/enable'] = box.posts['/auth/2fa/recovery'] = () => ({ body: { ok: true, recovery: ['AAAA-BBBB'] } });
      await show();
      onTop();
      if (status.totp_enabled) { page.$('[data-keep="password"]').value = 'pw'; await page.click('[data-do="regen"]'); } else {
        await page.click('[data-do="start"]');
        onTop();
        await page.click('[data-do="confirm"]');
      }
      assert(page.text().includes('AAAA-BBBB') && page.$('[data-note="main"] svg').getAttribute('data-ic') === 'circle-check');
      onTop();
    }
  },
  async 'M10: copying refused selects the text and says so'() {
    const { page, show } = keysPage({ navigator: {} });
    await show();
    await page.click('[data-do="create"]');
    await page.click('[data-do="copy"]');
    assert(page.text().includes('[cs.ac_copy_manual]') && !page.text().includes('[cs.ac_copied]') && page.picked.textContent === 'nts_SECRET');
  },
  async 'S10: a new language redraws without asking the server, typing stays'() {
    const { page, show } = keysPage();
    await show();
    const asked = page.sent.length, name = page.$('[data-keep="name"]');
    name.value = 'đang gõ';
    name.focus();
    await page.speak('nl');
    assert(page.text().includes('nl[cs.ac_tk_create]') && page.sent.length === asked);
    assert(page.$('[data-keep="name"]').value === 'đang gõ' && page.doc.activeElement === page.$('[data-keep="name"]'));
  },
  async 'S10: with NaotaInfo the explanation is folded, escaped'() {
    const NaotaInfo = { pair: (text, label) => `<i data-pair="${label}">${text}</i>`, btn: () => '', body: () => '' };
    const { page, show } = keysPage({ NaotaInfo });
    await show();
    assert(page.$('[data-pair="[info.more]"]').querySelector('b').textContent === 'Naota CLI');
  },

  async 'nhat-ky L3-4: one name for one device, same as the server'() {
    const { page } = tabPage();
    for (const [ua, name] of JSON.parse(fs.readFileSync(path.join(DASH, '..', 'tests', 'ua_cases.json'), 'utf8'))) {
      assert.strictEqual(page.win.NaotaSecurityLog.deviceName(ua), name);
    }
  },
  async 'nhat-ky H14 H15 H17: rows, filters, words'() {
    const events = [{ ts: 9, event: 'login_new_network', level: 'alert', ip: '1.2.3.4', ua: 'curl/8', user: EVIL, detail: 'password+2fa' },
      { ts: 8, event: 'login_fail', level: 'warn', detail: 'unknown username' }, { ts: 0, event: 'odd_one', level: 'info', detail: 'as is' },
      { ts: 6, event: 'login_disabled', level: 'alert' }, { ts: 5, event: 'logout', level: 'info', detail: 'constructor' }];
    const { page, show, box } = tabPage({ events });
    await show();
    const text = page.text();
    assert(text.includes(`@9 · 1.2.3.4 · curl · ${EVIL} · [sec.d_pw_2fa]`) && text.includes('@8 · [sec.d_unknown_user]'));
    assert(text.includes('[sec.ev.login_new_network]') && text.includes('constructor') && !text.includes('@0'));
    const count = () => page.host.querySelectorAll('.acs-event').length;
    for (const [id, n] of Object.entries({ all: 5, login: 3, change: 2, warn: 3 })) {
      await page.click(`[data-do="filter"][data-id="${id}"]`);
      assert.strictEqual(count(), n, id);
      assert(page.$(`[data-id="${id}"]`).getAttribute('aria-pressed') === 'true');
    }
    assert(page.host.querySelectorAll('.acs-alert').length === 2 && page.host.querySelectorAll('.acs-event.acs-warn').length === 1);
    await show();
    assert(count() === 3); // the choice stays
    box.data = { ...SAFE, events: Array.from({ length: 150 }, (_, i) => ({ ts: i + 1, event: 'login_fail', level: 'warn' })) };
    await show();
    assert(count() === 100);
    box.data = SAFE;
    await show();
    assert(page.text().includes('[sec.log_empty]'));
    page.win.t = key => key;
    box.data = { ...SAFE, events: [{ ts: 1, event: 'setup', level: 'alert' }] };
    await show();
    assert(page.$('.acs-event').textContent.trim() === 'setup'); // no name for it: its code
  },
  async 'nhat-ky H14: every listed event has its own word'() {
    const names = ('login_new_network login_recovery_code setup username_changed password_changed 2fa_enabled 2fa_disabled '
      + '2fa_recovery_regenerated token_created login_disabled env_account_created env_account_reset env_2fa_reset '
      + 'auth_changed_outside setup_blocked account_clear_blocked github_connected github_changed github_disconnected '
      + 'login_fail login_2fa_fail login_locked agent_secret_blocked login_ok logout token_revoked sessions_revoked').split(' ');
    const { page, show } = tabPage({ events: names.map(event => ({ ts: 1, event, level: 'info' })) });
    await show();
    for (const name of names) assert(page.text().includes(`[sec.ev.${name}]`), name);
  },

  async 'phien H9 H10: device rows and ending them'() {
    const sessions = [{ id: 'me', current: true, remember: false, ua: '', last: 9, created: 2, ip: '1.1.1.1', last_ip: '2.2.2.2' },
      { id: 'other', current: false, remember: true, ua: EVIL, last: 8, created: 1, ip: '3.3.3.3' }];
    const { page, show, box } = tabPage({ sessions });
    await show();
    const rows = page.host.querySelectorAll('.acs-device').map(r => r.textContent.replace(/\s+/g, ' '));
    assert(rows[0].includes('[sec.dev_unknown] [sec.this_device] [sec.not_remembered] 2.2.2.2 · [sec.last_active] @9 · [sec.signed_in] @2'), rows[0]);
    assert(!rows[0].includes('[sec.end_one]') && rows[1].includes(EVIL) && rows[1].includes('3.3.3.3') && !page.$('img'));
    box.posts['/auth/sessions/revoke'] = f => { box.data.sessions = [sessions[0]]; return { body: { ok: true, ended: f.others ? 7 : 1 } }; };
    await page.click('[data-do="others"]');
    assert.deepStrictEqual(page.posts()[0].fields, { others: '1' });
    assert(page.text().includes('[sec.revoked_n 7]') && page.$('[data-do="others"]').disabled);
    box.data.sessions = sessions;
    await show();
    box.posts['/auth/sessions/revoke'] = () => ({ status: 403, body: { ok: false, error: 'không được' } });
    await page.click('[data-id="other"]');
    assert(page.text().includes('không được') && !page.$('[data-id="other"]').disabled);
    box.posts['/auth/sessions/revoke'] = () => { box.data.sessions = []; return { body: { ok: false, ended: 0 } }; };
    await page.click('[data-id="other"]');
    assert(page.text().includes('[sec.no_devices]') && !page.text().includes('không được'));
  },
  async 'phien H11: overview rows and levels'() {
    const { page, show } = tabPage({ totp_enabled: false, has_password: false, fails_7d: 3, env_password_set: true, reset_2fa_env_set: true,
      outside_change: { ts: 4 }, last_login: { ts: 7, ip: '1.1.1.1', ua: 'curl/8' } });
    await show();
    const rows = page.host.querySelectorAll('.acs-ov').map(r => `${/acs-ov-(warn|bad)/.exec(r.className)?.[1] || ''}|${r.textContent.replace(/\s+/g, '')}`);
    assert.deepStrictEqual(rows, ['bad|[sec.ov_outside]@4', 'bad|[sec.ov_password][sec.ov_password_none]', 'bad|[sec.ov_2fa][sec.ov_off]',
      '|[sec.ov_devices]0', '|[sec.ov_last]@7·1.1.1.1·curl', 'warn|[sec.ov_fails]3', '|[sec.ov_tokens]2',
      'warn|[sec.ov_env_pw][sec.ov_env_pw_v]', 'warn|[sec.ov_env_reset][sec.ov_env_reset_v]']);
    const plain = tabPage();
    await plain.show();
    assert(plain.page.host.querySelectorAll('.acs-ov').length === 5 && plain.page.text().includes('[sec.none]'));
  },
  async 'phien H12: the dot, also from the tab next door'() {
    for (const [data, wanted] of [[{ outside_change: { ts: 1 } }, 'st-err'], [{ totp_enabled: false, totp_broken: true, public: false }, 'st-err'],
      [{ totp_enabled: false }, 'st-err'], [{}, 'st-run'], [{ totp_enabled: false, public: false }, 'st-start']]) {
      const { page } = tabPage(data);
      page.dot.className = 'kenhtk-cham st-start';
      await page.win.NaotaSecurityTab.refreshDot(page.dot);
      assert.strictEqual(page.dot.className, `kenhtk-cham ${wanted}`);
    }
    const { page, show } = tabPage();
    const going = show();
    page.host.replaceChildren();
    await going;
    assert(page.dot.className.includes('st-run') && page.text() === '');
  },
  async 'phien: loading, no network, refused'() {
    const { page, show, box } = tabPage();
    const going = show();
    assert(page.text().includes('[common.loading]'));
    await going;
    box.down = true;
    await show();
    assert(page.text().includes('[cs.ch_net_err]') && !page.$('.acs-ov'));
  },
  async 'phien: the second factor has a place only with a password, and refreshes the overview'() {
    const { page, show, box } = tabPage({}, {}, { hasPassword: true });
    await show();
    await page.settle();
    assert(page.text().includes('[cs.ac_2fa_head]'));
    box.posts['/auth/2fa/start'] = () => ({ body: { ok: true, secret: 'S', qr_svg: '' } });
    box.posts['/auth/2fa/enable'] = () => ({ body: { ok: true, recovery: ['AAAA-BBBB'] } });
    await page.click('[data-do="start"]');
    const reads = () => page.sent.filter(s => s.url.startsWith('/auth/security')).length, before = reads();
    await page.click('[data-do="confirm"]');
    assert(page.text().includes('AAAA-BBBB') && reads() === before + 1);
    const without = tabPage();
    await without.show();
    assert(!without.page.text().includes('[cs.ac_2fa_head]'));
  },

  async 'hai-lop H1 H2 H3: turning on'() {
    let changed = 0, reloaded = 0;
    const { page, show, box } = tfaPage({}, { onChange: () => { changed += 1; }, reload: () => { reloaded += 1; } });
    await show();
    assert(page.text().includes('[cs.tfa_off_note]'));
    box.posts['/auth/2fa/start'] = () => ({ body: { ok: true, secret: 'ABCDEF', uri: 'x', qr_svg: '<svg onload="x()"></svg>' } });
    await page.click('[data-do="start"]');
    assert(page.$('img').getAttribute('src').startsWith('data:image/svg+xml,%3Csvg') && page.text().includes('ABCDEF'));
    const code = page.$('[data-keep="code"]');
    assert(page.doc.activeElement === code && code.getAttribute('inputmode') === 'numeric');
    code.value = '000000';
    box.posts['/auth/2fa/enable'] = () => ({ status: 400, body: { ok: false } });
    await page.key(code, 'Enter');
    assert(page.text().includes('[cs.tfa_bad_code]') && page.$('[data-keep="code"]').selected && page.text().includes('ABCDEF'));
    box.posts['/auth/2fa/enable'] = () => ({ body: { ok: true, recovery: ['AAAA-BBBB', 'CCCC-DDDD'] } });
    await page.key('[data-keep="code"]', 'Enter');
    assert(page.text().includes('[cs.tfa_saved_note]') && page.text().includes('[cs.tfa_enabled_ok]') && changed === 1);
    await page.click('[data-do="copy"]');
    assert(page.copied === 'AAAA-BBBB\nCCCC-DDDD' && page.posts('/auth/2fa/enable').length === 2);
    await page.click('[data-do="done"]');
    assert(reloaded === 1);
  },
  async 'hai-lop H1 H16: no picture, start refused, cancel, reminder'() {
    const { page, show, box } = tfaPage({ totp_suggested: true });
    await show();
    assert(page.text().includes('[cs.tfa_sug_a]'));
    box.posts['/auth/2fa/start'] = () => ({ status: 500, page: true });
    await page.click('[data-do="start"]');
    assert(page.text().includes('[cs.tfa_start_err]'));
    box.posts['/auth/2fa/start'] = () => ({ body: { ok: true, secret: 'S', qr_svg: '' } });
    await page.click('[data-do="start"]');
    assert(page.text().includes('[cs.tfa_no_qr]'));
    await page.click('[data-do="cancel"]');
    assert(page.text().includes('[cs.tfa_sug_a]') && page.posts('/auth/2fa/enable').length === 0);
  },
  async 'hai-lop H10 H11 H12: on, new codes, off'() {
    const { page, show, box } = tfaPage({ totp_enabled: true, totp_recovery_left: 2 });
    await show();
    assert(page.text().includes('[cs.tfa_rec_low]'));
    await page.click('[data-do="regen"]');
    assert(page.text().includes('[cs.tfa_need_pw]') && page.posts().length === 0);
    page.$('[data-keep="password"]').value = 'pw';
    page.$('[data-keep="code"]').value = '123 456';
    box.posts['/auth/2fa/disable'] = () => ({ status: 401, body: { ok: false, error: 'Sai' } });
    await page.click('[data-do="off"]');
    assert(page.text().includes('Sai') && page.$('[data-keep="password"]').value === 'pw');
    assert.deepStrictEqual(page.posts()[0].fields, { password: 'pw', code: '123 456' });
    page.win.confirm = () => false;
    await page.click('[data-do="off"]');
    assert(page.posts().length === 1);
    box.posts['/auth/2fa/recovery'] = () => ({ body: { ok: true, recovery: ['EEEE-FFFF'] } });
    await page.click('[data-do="regen"]');
    assert(page.text().includes('[cs.tfa_regen_note]') && page.text().includes('EEEE-FFFF') && page.text().includes('[cs.tfa_regen_ok]'));
    const many = tfaPage({ totp_enabled: true, totp_recovery_left: 3 });
    await many.show();
    assert(!many.page.text().includes('[cs.tfa_rec_low]'));
  },
  async 'hai-lop H9: lost key, unreadable state'() {
    const { page, show, box } = tfaPage({ totp_broken: true, totp_enabled: true });
    await show();
    assert(page.text().includes('[cs.tfa_broken_a]') && page.text().includes('.secret_key') && page.text().includes('[cs.tfa_reenable]'));
    box.down = true;
    await show();
    assert(page.text().includes('[cs.tfa_read_err]'));
  },
  async 'hai-lop H17: the row in the old box'() {
    for (const [status, words, button] of [[{ needs_setup: true }, 'cs.tfa_row_needpw_a', ''], [{ totp_broken: true }, 'cs.tfa_row_broken_b', 'cs.tfa_row_fix'],
      [{ totp_enabled: true, totp_recovery_left: 2 }, 'cs.tfa_row_low', 'cs.tfa_row_manage'],
      [{ totp_enabled: true, totp_recovery_left: 3 }, 'cs.tfa_row_left 3', 'cs.tfa_row_manage'], [{}, 'cs.tfa_off_note2', 'cs.tfa_row_enable']]) {
      const { page, box } = tabPage({}, status);
      const row = page.host.appendChild(page.doc.createElement('div'));
      row.id = 'datTfaHang';
      row.hidden = true;
      let opened = 0;
      const deps = { open: () => { opened += 1; } };
      box.down = true;
      await page.win.NaotaTwoFactor.fillOldRow(deps);
      assert(row.hidden);
      box.down = false;
      await page.win.NaotaTwoFactor.fillOldRow(deps);
      assert(!row.hidden && page.text().includes(words) && page.text().includes('[cs.tfa_row_low]') === (words === 'cs.tfa_row_low'));
      if (!button) { assert(!page.$('button')); continue; }
      await page.click('.s-btn');
      assert(opened === 1 && page.text('.s-btn').includes(button));
    }
  },
  async 'late answers do not draw over another page'() {
    const slow = later();
    const page = open(FILES, () => slow.promise);
    const going = page.win.NaotaApiKeys.render(page.host, { time });
    page.host.replaceChildren();
    slow.done({ body: { tokens: [] } });
    await going;
    assert(page.text() === '');
  },
});
