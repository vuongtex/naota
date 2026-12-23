// What the customer's screen looks like, as measured: the shape of the markup
// and the values of the style rules. B1 to B4 are the parts of the agreement.
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
const { open, run, DASH } = require('./fake_dom.js');

const css = fs.readFileSync(path.join(DASH, 'account-and-settings.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const phoneAt = css.indexOf('@media (max-width: 700px)');
const wide = css.slice(0, phoneAt);
const phone = css.slice(css.indexOf('{', phoneAt) + 1, css.indexOf('@media', phoneAt + 1));
function rule(sheet, selector) {
  const found = [...sheet.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([, names]) => names.split(',').some(n => n.trim() === selector));
  assert(found.length, 'no rule for ' + selector);
  return Object.fromEntries(found.flatMap(([, , body]) => body.split(';').filter(x => x.trim()).map(x => {
    const i = x.indexOf(':');
    return [x.slice(0, i).trim(), x.slice(i + 1).trim()];
  })));
}
function looks(sheet, table) {
  for (const [selector, wanted] of Object.entries(table)) {
    const real = rule(sheet, selector);
    for (const [k, v] of Object.entries(wanted)) assert.strictEqual(real[k], v, `${selector} ${k}`);
  }
}
const INFO = { btn: () => '<button data-i></button>', body: text => `<div data-body>${text}</div>`, pair: text => `<div data-body>${text}</div>` };

async function settings(graph = true) {
  const page = open(['page-kit.js', 'two-factor.js', 'settings-general.js', 'settings-page.js'], () => ({ body: {} }), { NaotaInfo: INFO });
  const side = page.doc.body.appendChild(page.doc.createElement('div'));
  side.innerHTML = '<div id="quickSetHolder"><div id="quickSet"><div id="dapNguChua"></div></div></div>';
  Object.assign(page.win, { NaotaTz: { options: () => '', nowIn: () => '21:34' }, NaotaNapCham: { goi: (n, fn) => fn() },
    NaotaTextSizeBox: { render: el => { page.sizeBox = el.className; } } });
  await page.win.NaotaSettingsPage.render(page.host, { readSettings: async () => ({ dashboard: { graph_enabled: graph } }) });
  return page;
}
const DATA = { ok: true, has_password: true, totp_enabled: false, public: false, tokens: 2, fails_7d: 3, last_login: null, events: [],
  outside_change: { ts: 1 }, sessions: [{ id: 'a', current: true, remember: false, ua: 'curl/8', last: 1, created: 1, ip: '1.1.1.1' }, { id: 'b', ua: 'curl/8', last: 1, created: 1 }] };

run({
  async 'B1: tabs over the full width, the column at the left'() {
    const page = await settings(), frame = page.host.children[0];
    assert(frame.className === 'cds-page' && frame.children[0].className === 'cds-tabs-at' && frame.children[1].classList.contains('caidat-trang'));
    assert(page.sizeBox === 'caidat-nhom soviec-hop');
    looks(wide, { '.cds-tabs': { padding: 'var(--pad-sm-0)' }, '.cds-tabs-at': { 'margin-bottom': '14px' }, '.cds-page > .cds-panel': { 'max-width': '960px', margin: '0' },
      '.cds-head-sub': { 'margin-top': '3px' }, '.cds-head-in': { 'font-family': 'var(--font)' },
      '.cds-arrow': { 'font-size': 'var(--fs-xl)', color: 'var(--text3)', transition: 'transform var(--dur-swift)' } });
    looks(phone, { '.cds-tabs-at': { 'margin-bottom': '12px' } });
  },
  async 'B1: state tiles, short cuts, cards'() {
    const page = await settings();
    const links = page.host.querySelectorAll('.cds-link');
    assert(links.length === 2 && links[0].getAttribute('title') === '[settings.link_models_sub]');
    looks(wide, { '.cds-tiles': { margin: '0 -18px 16px', border: undefined }, '.caidat-nhom-than.cds-flush': { 'padding-top': '0' }, '.cds-tile-name': { 'letter-spacing': '.7px' },
      '.cds-tile-value': { 'margin-top': '5px' }, '.cds-links': { gap: 'var(--gap-md)' }, '.cds-link': { 'grid-template-columns': '24px minmax(0, 1fr)', 'column-gap': '7px', 'font-size': 'var(--fs-sm)' },
      '.cds-link > span:last-child': { 'white-space': 'nowrap', 'text-overflow': 'ellipsis', 'font-size': 'var(--fs-2xs)', color: 'var(--text3)' },
      '.caidat-nhom-than.cds-cards': { 'padding-top': '16px' }, '.cds-grid > div > div': { display: 'grid' } });
    looks(phone, { '.cds-tiles': { margin: '0 -14px 14px' }, '.caidat-nhom-than.cds-cards': { 'padding-top': '14px' } });
    const [map, clean, mark] = page.host.querySelectorAll('.caidat-the3');
    for (const card of [map, clean, mark]) assert(card.children[0].classList.contains('caidat-the3-dau') && card.children[0].children[0].tagName === 'B');
    assert(map.children[1].tagName === 'P' && map.children[1].textContent === '[settings.graph_desc]' && !map.querySelector('[data-i]'));
    assert(map.children[0].children[1].className === 'theg-nhan' && map.querySelector('.nhap-lam').children[0].className.includes('ghost'));
    assert(!(await settings(false)).$('[data-do="flip"]').className.includes('ghost'));
    assert(clean.querySelector('b [data-i]') && clean.querySelector('[data-do="migrate"]').parentNode === clean && !clean.querySelector('.nhap-lam'));
    assert(mark.querySelector('b [data-i]') && mark.children[0].children[1].textContent === '[settings.c2pa_keeping]');
  },
  async 'B1 A2: language card, the time inside its sentence'() {
    const page = await settings(), card = page.$('.nhanh-khoi');
    assert(card.children[0].classList.contains('noi2-nhan2') && !card.querySelector('.caidat-the3-dau'));
    const labels = card.querySelectorAll('label');
    assert(labels.length === 2 && labels.every(l => l.querySelector('[data-i]')));
    assert(card.textContent.includes('[tz.now_there 21:34]') && card.querySelectorAll('b').every(b => !b.textContent.includes('21:34')));
  },
  async 'B2: overview, devices, pills'() {
    const page = open(['page-kit.js', 'security-log.js', 'two-factor.js', 'security-tab.js'], () => ({ body: DATA }));
    await page.win.NaotaSecurityTab.render(page.host, { time: ts => `@${ts}` });
    const icons = page.host.querySelectorAll('.acs-ov').map(r => r.querySelectorAll('svg').map(s => `${s.getAttribute('data-ic')} ${s.className}`.trim()).join());
    assert.deepStrictEqual(icons, ['triangle-alert ic-warn', 'triangle-alert', 'circle-check hinh-on', 'circle-check hinh-on', 'triangle-alert', 'circle-check hinh-on']);
    assert.deepStrictEqual(page.host.querySelectorAll('.acs-ov-value b').map(b => b.textContent), ['2', '3', '2']);
    assert(page.$('.acs-plain').parentNode.children[1].className === 'theg-phu');
    const lines = page.$('.acs-device .acs-lines').children;
    assert(lines[0].tagName === 'B' && lines[1].querySelectorAll('.acs-tag').length === 2 && lines[2].className === 'acs-sub');
    assert(page.host.querySelectorAll('.acs-device')[1].querySelector('.acs-lines').children.length === 2);
    looks(wide, { '.acs-ov': { padding: '9px 0', gap: 'var(--gap-md)', 'line-height': '1.45', 'font-size': 'var(--fs-ui)', 'border-bottom': '1px solid var(--glass-brd)' },
      '.acs-ov-name': { flex: '1 1 180px' }, '.acs-ov-bad': { 'font-weight': '600' }, '.acs-row': { padding: 'var(--pad-lg-0)' }, '.acs-lines': { gap: '3px' },
      '.acs-row + .acs-row': { 'border-top': '1px solid var(--glass-brd)' }, '.acs-device': { gap: 'var(--gap-lg)' }, '.acs-sub': { 'line-height': '1.45' },
      '.acs-tag': { padding: '1px 8px', 'font-weight': '600', 'border-radius': 'var(--radius-pill)' }, '.gcard-btn.acs-small': { padding: 'var(--pad-sm-xl)', 'margin-top': '0' },
      '.acs-device .acs-small': { 'font-size': 'var(--fs-md)' }, '.acs-pills': { gap: 'var(--gap-sm)', 'margin-bottom': '6px' }, '.acs-pill': { padding: 'var(--pad-sm-xl)', 'min-height': '36px' } });
    looks(phone, { '.acs-device': { 'align-items': 'flex-start' }, '.acs-ov-value': { 'text-align': 'left', 'margin-left': '0' } });
  },
  async 'B2: the second factor'() {
    const page = open(['page-kit.js', 'two-factor.js'], url => ({ body: url === '/auth/status' ? { totp_broken: true }
      : url.endsWith('start') ? { ok: true, secret: 'ABC', qr_svg: '' } : { ok: true, recovery: ['AAAA-BBBB'] } }));
    await page.win.NaotaTwoFactor.render(page.host);
    assert(page.text().includes('[cs.tfa_broken_d]. [cs.tfa_broken_e]') && page.$('.acs-card').children[0].className === 'theg-phu');
    assert(page.$('h3 .acs-head-sub') && page.$('[data-note="main"]').classList.contains('theg-phu'));
    await page.click('[data-do="start"]');
    const steps = page.host.querySelectorAll('.acs-step');
    assert.deepStrictEqual(steps.map(s => s.children[0].textContent), ['1.', '2.', '3.']);
    assert(steps[1].textContent === '2. [cs.tfa_s2] ABC' && steps[1].children[1].className === 'acs-secret');
    await page.click('[data-do="confirm"]');
    assert(page.$('.acs-care') && !page.$('.acs-care svg'));
    looks(wide, { '.acs-head-sub': { opacity: '.5' }, '.acs-low': { 'font-weight': '600' }, '.acs-steps': { gap: 'var(--gap-lg)', 'margin-top': '10px' },
      '.acs-step': { 'font-size': 'var(--fs-sm)', color: 'var(--text2)', 'line-height': '1.55' }, '.acs-step > b': { color: 'var(--text)' },
      '.acs-secret': { padding: '3px 8px', 'margin-left': '4px', 'font-size': 'var(--fs-sm)', background: 'var(--surface-2)', 'border-radius': 'var(--radius-xs)' },
      '.acs-care': { padding: '9px 11px', margin: '0 0 10px', 'font-size': 'var(--fs-sm)', 'line-height': '1.55', 'border-radius': 'var(--radius-sm)' },
      '.acs-codes': { gap: '7px', 'margin-bottom': '12px' },
      '.acs-codes code': { padding: '6px 4px', 'font-size': 'var(--fs-sm)', 'letter-spacing': '1px', border: '1px solid var(--glass-brd)', 'border-radius': 'var(--radius-xs)' } });
  },
  async 'B3: API tokens'() {
    const page = open(['page-kit.js', 'api-keys.js'], (url, method) => ({ body: { ok: true, tokens: [{ id: 'a', prefix: 'nts_1', scope: 'chat' }], ...(method === 'POST' ? { token: 'nts_X' } : {}) } }));
    await page.win.NaotaApiKeys.render(page.host);
    await page.click('[data-do="create"]');
    assert(page.$('.acs-intro').classList.contains('theg-phu') && page.$('.acs-key .acs-lines').children.length === 2);
    const said = page.host.querySelectorAll('.acs-new p')[0];
    assert(said.textContent === '[cs.ac_tk_paste] naota login http://nha.test:7790 --token <token>' && said.querySelector('code').className === 'kp-code');
    looks(wide, { '.acs-intro': { 'margin-bottom': '10px' }, '.acs-new': { 'margin-top': '14px' }, '.acs-new-head': { 'font-size': 'var(--fs-md)', 'font-weight': '700', 'margin-bottom': '8px' },
      '.kp-cmd.acs-token': { background: 'var(--surface)', border: '1px solid var(--glass-brd)', 'border-radius': 'var(--radius-sm)', padding: 'var(--pad-lg)', 'font-size': 'var(--fs-sm)' },
      '.acs-list': { 'margin-top': '14px', gap: 'var(--gap-md)' }, '.acs-key': { padding: 'var(--pad-lg-xl)', gap: 'var(--gap-lg)', 'align-items': 'center' }, '.acs-key .acs-sub': { 'font-size': 'var(--fs-xs)' },
      '.acs-key .acs-small': { 'font-size': 'var(--fs-sm)' }, '.acs-foot': { gap: 'var(--gap-xl)', 'margin-top': '14px', 'padding-top': '10px', 'border-top': '1px solid var(--surface-3)', 'font-size': 'var(--fs-xs-h)' },
      '.acs-card a': { color: 'var(--link-ink)', 'text-decoration': 'none' }, '.acs-card a:hover': { 'text-decoration': 'underline' } });
  },
  async 'B4: the version card'() {
    const version = { current: '1.0.0', latest: '1.1.0', update_available: true, can_self_update: false, self_update_off: 'watchtower_off', mode: 'docker' };
    const page = open(['page-kit.js', 'release-list.js', 'update-page.js'], url => (url === '/version' ? { body: version } : { body: { total: 0, releases: [] } }));
    const going = page.win.NaotaUpdatePage.render(page.host);
    assert(page.$('.upd-card [role="status"]').innerHTML === '[cs.upd_checking]');
    await going;
    for (const [off, start] of [['watchtower_off', '[cs.upd_wt_a]'], ['no_token', '[cs.upd_nt_a]'], ['odd', '↻ [cs.upd_fb_a]']]) {
      version.self_update_off = off;
      await page.win.NaotaUpdatePage.render(page.host);
      assert(page.$('.upd-why').textContent.startsWith(start) && !page.$('.upd-why svg') && page.$('.upd-why').classList.contains('theg-phu'), off);
    }
    looks(wide, { '.upd-card': { border: '1px solid rgba(255,107,43,.28)', background: 'linear-gradient(135deg, rgba(255,107,43,.08), rgba(124,58,237,.05))' },
      '.upd-page .upd-why': { 'font-size': '13.5px', 'line-height': '1.6', 'margin-top': '8px' }, '.upd-page .upd-why code': { background: 'none' }, '.kp-cmd': { display: 'block' } });
  },
  async 'B4: the list'() {
    const releases = [{ version: '1.1.0', date: 'd', sections: [{ title: 'Added', items: ['x'] }] }];
    const page = open(['page-kit.js', 'release-list.js'], () => ({ body: { current: '1.0.0', latest: '1.1.0', update_available: true, total: 45, releases } }));
    await page.win.NaotaReleaseList.render(page.host).ready;
    assert(page.$('.upd-hint').textContent === '[cs.cl_upnote_a] Redeploy [cs.cl_upnote_b] docker compose up -d --pull always.' && page.$('.upd-hint code').className === 'kp-code');
    assert(page.$('.upd-head .upd-pill-new') && page.host.querySelectorAll('.upd-turn').length === 2 && !page.$('.upd-pager .gcard-btn'));
    const blue = a => `rgba(120,180,255,${a})`;
    looks(wide, { '.upd-head': { 'font-size': '15px', gap: '12px', 'margin-bottom': '6px' }, '.upd-pill': { padding: '3px 11px', 'border-radius': '20px', 'font-size': '13px', 'font-weight': '600' },
      '.upd-pill-ok': { 'border-color': 'var(--green)', background: 'rgba(44,122,75,.15)' }, '.upd-pill-new': { 'border-color': blue('.5'), background: blue('.14') },
      '.upd-hint': { 'font-size': '14px', color: 'var(--text3)', margin: '2px 0 18px' }, '.upd-page .upd-hint code': { padding: '1px 6px' },
      '.upd-release': { 'margin-left': '6px', padding: '0 0 6px calc(2px + 22px)' }, '.upd-release::before': { width: '2px', background: blue('.22') },
      '.upd-release::after': { width: '12px', top: '5px', left: 'calc((2px - 12px) / 2)', border: `2px solid ${blue('.5')}`, background: 'var(--panel-solid)' },
      '.upd-now::after': { 'box-shadow': '0 0 0 4px rgba(63,220,134,.14)' }, '.upd-release .upd-version': { gap: '10px', margin: '0 0 8px', 'font-family': 'var(--font)' },
      '.upd-tag': { padding: '2px 9px', 'border-radius': '12px', 'font-size': '12px', 'font-weight': '600', border: undefined }, '.upd-tag-ok': { color: 'var(--green)', background: 'rgba(63,220,134,.16)' }, '.upd-tag-new': { color: 'var(--link-ink)', background: blue('.16') },
      '.upd-group': { 'margin-bottom': '12px' }, '.upd-group h4': { margin: '8px 0 5px', 'font-weight': '600' }, '.upd-items': { 'line-height': '1.5' }, '.upd-items li + li': { 'margin-top': '5px' },
      '.upd-bullet': { flex: '0 0 24px', color: undefined }, '.upd-bullet svg': { width: '1em' }, '.upd-page code': { padding: '1px 5px' }, '.upd-items code': { 'font-size': '.9em' },
      '.upd-pager': { margin: '24px 0 6px', 'padding-top': '16px', gap: '14px', 'flex-wrap': 'wrap' }, '.upd-pager > span': { 'min-width': '130px', 'font-size': '13px', color: 'var(--text3)', 'text-align': 'center' },
      '.upd-turn': { padding: '7px 15px', 'border-radius': '9px', background: 'var(--surface-2)', border: '1px solid var(--hairline)', 'font-size': '13.5px', 'font-weight': '600' },
      '.upd-turn:hover:not(:disabled)': { 'border-color': blue('.45'), background: blue('.14') }, '.upd-turn:disabled': { opacity: '.32' } });
  },
});
