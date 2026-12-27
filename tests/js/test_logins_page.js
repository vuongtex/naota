/* The Saved logins page on a stand-in browser: node tests/js/test_logins_page.js */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { rules, ROOT, words, old, open, settle, test, run } = require('./gate_fake_page.js');

const login = (more) => ({
  id: 'lg_1', name: 'Kho', domains: ['shop.vn'], count: 3, allow_ai: true, allow_act: false, in_browser: false, test_url: 'https://shop.vn/tk',
  status: 'ok', status_note: 'Orders', checked_at: 1, used_at: 1, uses: 0, expires_at: 0, expired: false, created_at: 1, updated_at: 1, ...more,
});
const by = (list) => [...list].sort((a, b) => (a.name.toLowerCase() < b.name.toLowerCase() ? -1 : 1));

/** A page with a tiny server behind it, which keeps its list by name like the real one. */
async function start(logins, answers, extra) {
  const state = { logins, encryption: true, ...answers };
  const page = open(async (url, options) => {
    const body = options && options.body ? JSON.parse(options.body) : {};
    if (state.down) throw new TypeError('Failed to fetch');
    if (state.gate) await state.gate;
    if (url === '/logins' && !options) return state.broken ? { broken: true } : { ok: true, logins: state.logins, encryption: state.encryption };
    if (state.refuse) return { ok: false, error: state.refuse };
    if (url === '/logins') {
      const added = login({ id: 'lg_new', name: body.name || 'shop.vn', status: 'unknown' });
      state.logins = by([added, ...state.logins]);
      return { ok: true, login: added };
    }
    const one = state.logins.find((some) => some.id === body.id);
    if (body.action === 'delete') return { ok: true, login: { id: body.id, deleted: true }, warning: state.warning };
    const change = { allow: { allow_ai: true }, deny: { allow_ai: false }, allow_act: { allow_act: true }, deny_act: { allow_act: false }, rename: { name: body.name }, check: { status: 'ok' }, test_url: { test_url: body.test_url } }[body.action];
    Object.assign(one, change);
    state.logins = by(state.logins);
    return { ok: true, login: { ...one }, warning: state.warning };
  }, extra);
  const view = global.NaotaLogins.mount(page.host);
  await view.ready;
  const input = (key, inside) => {
    const tag = (inside || page.host).all((el) => el.tagName === 'LABEL' && el.textContent === old.vi[key])[0];
    return page.host.all((el) => el.attrs.id === tag.attrs.for)[0];
  };
  const press = (key, inside) => page.button(old.vi[key], inside);
  const sent = () => page.calls.filter((call) => call.body).map((call) => JSON.parse(call.body));
  const cards = () => page.host.all((el) => el.tagName === 'ARTICLE');
  const names = () => cards().map((card) => card.querySelector('.lgn-name').textContent);
  const part = (cls, n) => cards()[n || 0].querySelector(cls);
  return { page, state, view, input, press, sent, cards, names, part, card: () => cards()[0], more: (n) => cards()[n || 0].querySelector('[data-k="more"]'), sw: (n) => cards()[0].all((el) => el.attrs.role === 'switch')[n] };
}
const file = (name, text, size) => ({ name, size: size || text.length, text: async () => text });
const local = (...at) => new Date(...at).getTime() / 1000;

test('loi-noi C card, 5.10', 'every row says what the customer already knows', async () => {
  const evil = '<img src=x onerror=1>';
  const now = Date.now() / 1000;
  const far = local(new Date().getFullYear() + 3, 1, 1, 12);
  const w = await start([
    login({ name: evil, domains: [...'abcdefgh'].map((c) => c + '.vn'), uses: 4, used_at: local(2026, 11, 23, 9, 26), in_browser: true, status: 'signed_out', status_note: 'Vì sao', expires_at: now + 3.5 * 86400 }),
    login({ id: 'lg_2', expires_at: 5, expired: true, allow_ai: false, allow_act: true, status: 'error', status_note: '' }),
    login({ id: 'lg_3', expires_at: far, status: 'unknown' }), login({ id: 'lg_4', expires_at: now + 7200, test_url: '' })]);
  assert.deepStrictEqual(w.part('.lgn-sites').children.map((el) => el.textContent), ['a.vn', 'b.vn', 'c.vn', 'd.vn', 'e.vn', 'f.vn', '+2']);
  assert.strictEqual(w.part('.lgn-facts').textContent, '3 cái cookie · 3 ngày nữa hết · Đã dùng 4 lần, lần cuối lúc 09:26 23/12 · Đang có trong trình duyệt của Naota');
  assert(w.part('.lgn-soon').textContent === '3 ngày nữa hết' && w.part('.lgn-late', 1).textContent === 'Cookie hết hạn rồi');
  assert(w.part('.lgn-facts', 2).textContent.endsWith('Dùng tới 01/02/' + (new Date().getFullYear() + 3)) && w.part('.lgn-facts', 3).textContent.includes('0 ngày nữa'));
  assert.deepStrictEqual(w.cards().map((card) => card.querySelector('.lgn-badge')).map((el) => [el.textContent, el.attrs.title]), [
    ['Hết hạn rồi', 'Vì sao'], ['Trang không tải được', 'Trang không tải được'], ['Chưa kiểm', 'Orders'], ['Vẫn đăng nhập', 'Orders']]);
  assert.deepStrictEqual([0, 1, 2, 3].map((n) => w.part('.lgn-note', n).textContent), ['Vì sao', '', 'Orders', '']);
  assert(w.names()[0] === evil && !w.page.host.all(() => true).some((el) => el.html.includes('<img')));
  const [ai, act] = w.cards()[1].all((el) => el.attrs.role === 'switch');
  assert(ai.attrs['aria-checked'] === 'false' && act.disabled && act.attrs['aria-checked'] === 'true' && w.cards()[1].className.includes('lgn-off'));
  assert.deepStrictEqual(w.card().children.map((el) => (el.className || 'drawer').split(' ')[0]),
    ['lgn-title', 'lgn-sites', 'lgn-facts', 'lgn-note', 'lgn-switch', 'lgn-switch', 'lgn-row', 'drawer']);
  assert.deepStrictEqual(['cookie', 'plus', 'file-up', 'rotate-cw', 'clipboard-paste', 'globe', 'ellipsis', 'pencil', 'link', 'trash-2', 'triangle-alert'].filter((name) => !w.page.icons().has(name)), []);
  assert(w.part('.lgn-test', 3).textContent === 'Trang để kiểm: -' && !w.page.host.textContent.includes('Phiên đăng nhập'));
  assert.deepStrictEqual(w.page.missing, []);
});

test('loi-noi C name, L3-12', 'a cut name opens and folds; a whole one stays', async () => {
  const w = await start([login()]);
  const name = () => w.part('.lgn-name');
  const cut = (scrollWidth, clientWidth) => Object.assign(name().children[0], { scrollWidth, clientWidth });
  assert.strictEqual(name().attrs.title, 'Kho');
  cut(90, 90); name().click();
  assert(!name().className.includes('lgn-wide'));
  cut(91, 90);
  name().focus(); name().click();
  assert(name().className.includes('lgn-wide') && document.activeElement === name());
  name().click();
  assert(!name().className.includes('lgn-wide'));
});

test('loi-noi C (i), 5.10', 'both explanations, in order', async () => {
  const w = await start([]);
  const html = w.page.host.all((el) => el.className === 'gk-info').map((el) => el.html);
  const order = (text, keys) => keys.reduce((at, key) => {
    const next = text.indexOf(old.vi[key].slice(0, 20), at);
    assert(next >= at, key);
    return next + 1;
  }, 0);
  order(html[0].split('<div hidden>')[1], ['lv.intro_what', 'lv.intro_browser_h', 'lv.intro_browser', 'lv.intro_how', 'lv.intro_s1', 'lv.intro_s2', 'lv.intro_s3', 'lv.intro_formats', 'lv.intro_safe_h', 'lv.intro_safe', 'lv.intro_note_h', 'lv.intro_note']);
  assert(html[0].includes('<b>Làm dễ nhất:</b> Không') && html[0].includes('<ol><li>'));
  order(html[1].split('<div hidden>')[1], ['key', 'act', 'inject', 'seen', 'lock', 'own'].flatMap((name) => [`lv.risk_${name}_h`, `lv.risk_${name}`]));
  const bare = await start([], {}, { NaotaInfo: undefined });
  assert(bare.page.host.textContent.includes('Cookie-Editor') && bare.page.host.textContent.includes('Playwright'));
});

test('loi-noi B, C style; words', 'the sizes, no long dash, no left-over words', () => {
  for (const lang of ['vi', 'en']) assert(old[lang]['lv.risk'].length <= 100);
  for (const dir of ['dashboard', 'server', 'server/routes', 'system/plugins/naota-login']) {
    for (const name of fs.readdirSync(path.join(ROOT, dir)).filter((n) => /^(gate-kit|logins|remote-access)\.(js|css)$|^(gate_kit|login_\w+|remote_tunnel|remote_access|logins|site_names|tunnel_\w+|plugin)\.(py|yaml)$/.test(n))) {
      const body = fs.readFileSync(path.join(ROOT, dir, name), 'utf8');
      assert(!/[\u2013\u2014]/.test(body), name);
      if (name.endsWith('.js')) for (const [, key] of body.matchAll(/'((?:lgn|remacc|lv|ra|info)\.[a-z_0-9]+)'/g)) assert((words.vi[key] || old.vi[key]) && (words.en[key] || old.en[key]), key);
    }
  }
  const css = fs.readFileSync(path.join(ROOT, 'dashboard', 'logins.css'), 'utf8').replace(/\s+/g, ' ');
  for (const rule of ['max-width: 760px', 'margin: 6px 0 10px', 'gap: 12px', 'padding: 14px 16px', 'opacity: .55', 'opacity: .72', 'min-height: 38px',
    'width: 38px; height: 22px', 'translateX(16px)', 'transform .18s', 'border-color .2s, opacity .2s', 'min-height: 110px', 'max-width', 'padding: 36px 16px',
    'rgba(224, 102, 74, .08)', 'rgba(244, 86, 90, .45)', '1px dashed var(--accent2)', '--text3: var(--text2)', 'text-overflow: ellipsis',
    '(pointer: coarse)', 'prefers-reduced-motion', ':not(.lgn-soon, .lgn-late)']) assert(css.includes(rule), rule);
  assert(!/khoa-|font-size: 1[0-5]px/.test(css));
});

test('5.10 add, L3-5, L3-15', 'saving once, then checking by itself, in the place the server gives', async () => {
  const w = await start([login({ name: 'An' }), login({ id: 'lg_z', name: 'Zu' })]);
  w.press('lv.add').click();
  assert(w.press('lv.add').hidden);
  const [name, paste, site, check] = ['lv.name', 'lv.paste', 'lv.site', 'lv.test_url'].map((key) => w.input(key));
  assert(document.activeElement === name && site.parentNode.hidden);
  for (const [box, key] of [[name, 'lv.name_ph'], [paste, 'lv.paste_ph'], [site, 'lv.site_ph'], [check, 'lv.test_url_ph']]) assert.strictEqual(box.attrs.placeholder, old.vi[key]);
  paste.value = '[{"a":"="}]'; paste.fire('input');
  assert(site.parentNode.hidden);
  paste.value = 'sid=1'; paste.fire('input');
  assert(!site.parentNode.hidden);
  site.value = 'shop.vn';
  paste.fire('keydown', { key: 'Enter' });
  name.fire('keydown', { key: 'Enter', isComposing: true });
  assert.strictEqual(w.sent().length, 0);
  name.fire('keydown', { key: 'Enter' }); name.fire('keydown', { key: 'Enter' }); w.press('lv.save').click();
  await settle();
  assert.deepStrictEqual(w.sent(), [{ name: '', text: 'sid=1', site: 'shop.vn', test_url: '' }, { id: 'lg_new', action: 'check' }]);
  assert.deepStrictEqual(w.names(), ['An', 'shop.vn', 'Zu']);
  assert(check.value === '' && paste.value === '' && !w.press('lv.add').hidden && w.page.boxes.length === 0);
});

test('5.10 add, L3-16', 'a failed save keeps everything', async () => {
  const w = await start([]);
  assert(w.page.host.querySelector('.lgn-empty').textContent.trim() === old.vi['lv.empty']);
  w.press('lv.add').click();
  w.input('lv.paste').value = 'x';
  w.state.refuse = 'Câu của máy chủ';
  for (const said of ['Câu của máy chủ', 'Chưa gọi tới được máy chủ']) {
    w.press('lv.save').click(); await settle();
    assert(w.page.host.querySelector('.lgn-say').textContent === said && w.input('lv.paste').value === 'x');
    w.state.down = true;
  }
  w.state.down = false; w.state.refuse = '';
  w.press('lv.save').click(); await settle();
  assert(w.cards().length === 1 && !w.page.host.querySelector('.lgn-empty'));
});

test('5.10 files', 'choosing and dropping files', async () => {
  const w = await start([]);
  const picker = () => w.page.host.all((el) => el.attrs.type === 'file')[0];
  let opened = 0;
  picker().click = () => { opened += 1; };
  w.press('lv.upload').click();
  assert(opened === 1 && w.press('lv.add').hidden && picker().attrs.accept === '.json,.txt,.cookies');
  const paste = w.input('lv.paste');
  const said = () => w.page.host.querySelector('.lgn-say');
  const drop = async (one) => { paste.fire('drop', { dataTransfer: { files: [one] } }); await settle(); };
  assert(paste.fire('dragover').stopped && paste.className.includes('lgn-over'));
  await drop(file('shopee ban hang (2).json', '[1]'));
  assert(paste.value === '[1]' && !paste.className.includes('lgn-over') && w.input('lv.name').value === 'shopee ban hang');
  assert(said().textContent === 'Đã đọc xong file shopee ban hang (2).json.' && said().className.includes('lgn-good'));
  await drop(file('khac.txt', '[2]'));
  assert(w.input('lv.name').value === 'shopee ban hang' && paste.value === '[2]');
  for (const [one, key] of [[file('a.exe', 'x'), 'lv.file_err'], [file('a.json', 'x', 1024 * 1024 + 1), 'lv.file_big'], [{ ...file('a.json', 'x'), text: async () => { throw new Error('NotReadable'); } }, 'lv.file_err']]) {
    await drop(one);
    assert(said().textContent === old.vi[key] && !said().className.includes('lgn-good') && paste.value === '[2]');
  }
  await drop(file('a.json', 'ok', 1024 * 1024));
  assert.strictEqual(paste.value, 'ok');
  for (const common of ['cookies.json', 'cookies (3).txt', 'cookie-export-2026-01-02T03_04.json', 'storageState.json']) {
    w.input('lv.name').value = '';
    picker().files = [file(common, 'z')]; picker().fire('change'); await settle();
    assert.strictEqual(w.input('lv.name').value, '', common);
  }
});

test('5.10 Browse page', 'both ways to the Web browser page leave the right note', async () => {
  const w = await start([login()]);
  w.press('lv.add').click();
  w.input('lv.test_url').value = 'https://a.vn/x';
  w.press('lv.open_browser').click();
  assert.deepStrictEqual(JSON.parse(w.page.store['naota.browser.open']), { url: 'https://a.vn/x', login_id: '', fresh: false });
  w.press('lv.relogin').click();
  assert.deepStrictEqual(JSON.parse(w.page.store['naota.browser.open']), { url: 'https://shop.vn/tk', login_id: 'lg_1', fresh: true });
  assert.deepStrictEqual(w.page.went, ['browser', 'browser']);
});

test('loi-noi C boxes, switches, L3-16, L3-18', 'clicking needs consent, and a failure shows the saved state', async () => {
  const w = await start([login()]);
  const act = w.sw(1);
  act.focus(); w.page.answers.push(false); act.click();
  assert(w.sent().length === 0 && act.attrs['aria-checked'] === 'false');
  assert.deepStrictEqual(w.page.boxes.splice(0), [['confirm', old.vi['lv.act_q'].replace('{ten}', 'Kho')]]);
  w.page.answers.push(true); act.click(); await settle();
  assert(act === w.sw(1) && act.attrs['aria-checked'] === 'true' && document.activeElement === act); // the same element, so it can slide
  w.state.warning = 'Chưa gỡ được';
  act.click(); await settle();
  assert(act.attrs['aria-checked'] === 'false' && w.page.boxes.pop()[1] === 'Chưa gỡ được');
  w.state.down = true;
  w.sw(0).click(); w.sw(0).click(); await settle();
  assert(w.sw(0).attrs['aria-checked'] === 'true' && !w.card().className.includes('lgn-busy'));
  assert.deepStrictEqual(w.page.boxes.splice(1), [['alert', 'Chưa gọi tới được máy chủ']]);
  assert.deepStrictEqual(w.sent().map((one) => one.action), ['allow_act', 'deny_act', 'deny']);
});

test('loi-noi C menu, A2', 'rename, test page and delete ask with the browser boxes', async () => {
  const w = await start([login(), login({ id: 'lg_2', name: 'Mai' })]);
  const menu = () => w.part('.lgn-menu');
  assert(menu().hidden);
  w.more().click();
  assert(!menu().hidden && w.more().attrs['aria-expanded'] === 'true' && w.more().attrs['aria-label'].includes('Kho') && menu().textContent.includes('Trang để kiểm: https://shop.vn/tk'));
  for (const [key, none] of [['lv.rename', [null, '  ', 'Kho']], ['lv.set_test', [null, '']], ['lv.delete', [false]]]) {
    for (const answer of none) { w.page.answers.push(answer); w.press(key, menu()).click(); }
  }
  await settle();
  assert.strictEqual(w.sent().length, 0);
  assert.deepStrictEqual(w.page.boxes.splice(0).filter((_, i) => [0, 3, 5].includes(i)), [['prompt', old.vi['lv.rename_q'], 'Kho'], ['prompt', old.vi['lv.test_q'], 'https://shop.vn/tk'], ['confirm', old.vi['lv.delete_q'].replace('{ten}', 'Kho')]]);
  w.page.answers.push('shop.vn/b'); w.press('lv.set_test', menu()).click(); await settle();
  assert(menu().textContent.includes('shop.vn/b'));
  w.page.answers.push('Zu'); w.press('lv.rename', menu()).click(); await settle();
  assert.deepStrictEqual(w.names(), ['Mai', 'Zu']);
  w.more(1).click();
  assert(w.part('.lgn-menu', 1).hidden && w.more(1).attrs['aria-expanded'] === 'false');
  w.state.warning = 'Phiên còn trong trình duyệt';
  w.page.answers.push(true); w.press('lv.delete', w.cards()[1]).click(); await settle();
  assert(w.cards().length === 1 && w.page.boxes.pop()[1] === 'Phiên còn trong trình duyệt');
  assert.deepStrictEqual(w.sent().map((one) => one.action), ['test_url', 'rename', 'delete']);
});

test('loi-noi C refresh, L3-17', 'one drawer at a time; typing survives', async () => {
  const w = await start([login({ name: 'B' }), login({ id: 'lg_2', name: 'C' })]);
  const card = w.card();
  w.press('lv.add').click();
  w.input('lv.name').value = 'đang gõ';
  w.press('lv.update', card).click();
  const paste = w.input('lv.paste', card);
  const pane = card.all((el) => el.tagName === 'SECTION')[1];
  assert(document.activeElement === paste && !pane.hidden);
  paste.value = 'a=1'; paste.fire('input');
  w.more().click();
  assert(pane.hidden && !w.part('.lgn-menu').hidden);
  w.press('lv.update', card).click();
  assert(!pane.hidden && w.part('.lgn-menu').hidden && paste.value === 'a=1');
  w.press('lv.update', card).click();
  assert(pane.hidden);
  w.press('lv.update', card).click();
  w.press('lv.check', w.cards()[1]).click(); await settle();
  w.state.logins = [login({ id: 'lg_0', name: 'A' }), login({ id: 'lg_2', name: 'AB' }), login({ name: 'B' }), login({ id: 'lg_3', name: 'D' })];
  await w.view.refresh();
  assert.deepStrictEqual(w.names(), ['A', 'AB', 'B', 'D']);
  assert(w.input('lv.name').value === 'đang gõ' && w.cards()[2] === card && paste.value === 'a=1' && document.activeElement === paste);
  w.input('lv.site', card).value = 'shop.vn';
  w.state.refuse = 'Không được';
  w.press('lv.save_update', card).click(); await settle();
  assert(!pane.hidden && paste.value === 'a=1' && w.page.boxes.pop()[1] === 'Không được');
  w.state.refuse = '';
  w.press('lv.save_update', card).click(); await settle();
  assert.deepStrictEqual(w.sent().slice(2), [{ id: 'lg_1', action: 'replace', text: 'a=1', site: 'shop.vn' }, { id: 'lg_1', action: 'check' }]);
  assert(pane.hidden && paste.value === '');
});

test('5.10 banner, L3-19', 'warnings on top; nothing pops up after leaving', async () => {
  const w = await start([login()], { encryption: false });
  const banner = w.page.host.querySelector('.lgn-banner');
  assert.strictEqual(banner.textContent, old.vi['lv.no_crypto']);
  w.state.broken = true;
  await w.view.refresh();
  assert(banner.textContent === old.vi['lv.err_net'] && w.cards().length === 1);
  let free;
  w.state.gate = new Promise((done) => { free = done; });
  w.state.refuse = 'Hỏng';
  const before = w.card().textContent;
  w.press('lv.check').click();
  assert(w.card().className.includes('lgn-busy') && w.card().attrs['aria-busy'] === 'true' && w.card().textContent === before);
  w.view.destroy(); w.page.host.replaceChildren(); free(); await settle();
  assert(w.page.boxes.length === 0 && w.page.went.length === 0 && w.page.host.textContent === '');
});

const css = (selector, media) => rules('logins.css', selector, media);
test('loi-noi 2, 1', 'what is hidden is hidden, whatever its class', () => {
  assert.strictEqual(css('.lgn [hidden]'), 'display: none !important;');
});

test('loi-noi 2, 2 3 4 5', 'paste font, middle of the top row, two lines of the box, cookie icon, risk button', () => {
  assert(/font-family: var\(--mono, ui-monospace, monospace\); font-size: 16px/.test(css('.lgn-paste')));
  assert(css('.lgn .gk-info button') === 'vertical-align: top;' && css('.lgn-top').includes('align-items: center'));
  // Letters of this font stand 1.265 high: a line of 23.2 leaves 1.48 above them; border 1 and padding 12 come first.
  const high = 16 * Number(/line-height: ([\d.]+)/.exec(css('.lgn-via > div'))[1]);
  const first = 13 + (high - 16 * 1.265) / 2;
  assert(css('.lgn-sub').includes('margin-top: 2px') && !css('.lgn-sub').includes('line-height'));
  assert(Math.round(first) === 14 && Math.round(high + 2) === 25);
  assert(css('.lgn-title > .gk-ic svg') === 'width: 17px; height: 17px;' && css('.lgn-title > .gk-ic').includes('margin-right: -2px') && css('.lgn-title').includes('gap: 10px'));
  assert.strictEqual(1 + 16 + 17 + 10 - 2, 42);
  assert.strictEqual(css('.lgn-risk .gk-info button'), 'padding-left: 0;');
});

test('loi-noi 2, 6', 'touch: same looks, an unseen layer of 40px', async () => {
  const w = await start([login()]);
  assert(w.press('lv.add').className.includes('lgn-add') && css('.lgn .lgn-add', 'coarse') === 'min-height: 36px;');
  for (const one of ['.lgn-switch', '.lgn .lgn-btn', '.lgn .lgn-name', '.lgn .gk-info button']) {
    assert.strictEqual(css(one, 'coarse'), 'position: relative;');
    const layer = css(one + '::after', 'coarse');
    for (const rule of ['width: max(100%, 40px)', 'height: max(100%, 40px)', 'translate(-50%, -50%)']) assert(layer.includes(rule), one);
    assert(!/background|border/.test(layer));
  }
  for (const [one, high] of [['.lgn .lgn-btn', 38], ['.lgn .lgn-file', 36], ['.lgn-switch', 32], ['.lgn .lgn-name', 32]]) assert(css(one).includes(`min-height: ${high}px`), one);
  assert((40 - 32) / 2 * 2 <= 8 && css('.lgn-card').includes('gap: 8px')); // two switches: the layers just meet
  assert(!css('.lgn .lgn-name').includes('overflow') && css('.lgn-name > span').includes('text-overflow: ellipsis'));
});

test('loi-noi 2, 7', 'a name from a file drops the tail "cookies"', async () => {
  const w = await start([]);
  w.press('lv.add').click();
  for (const [from, name] of [['banhang.shopee.vn_cookies.txt', 'banhang.shopee.vn'], ['shop-cookies.json', 'shop'], ['shop cookie.txt', 'shop'], ['shop_Cookies (2).txt', 'shop'], ['cookies-shop.json', 'cookies-shop'], ['cookies.txt', '']]) {
    w.input('lv.name').value = '';
    w.input('lv.paste').fire('drop', { dataTransfer: { files: [file(from, '[1]')] } }); await settle();
    assert.strictEqual(w.input('lv.name').value, name, from);
  }
});

run();
