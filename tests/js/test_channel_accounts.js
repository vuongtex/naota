// Channel accounts: TK1..TK39. Run: node tests/js/test_channel_accounts.js
'use strict';
const assert = require('assert');
const { createDocument, MiniEvent, press, type, key, pick, settle, test, run, basePorts, defer, failure, fakeClock } = require('./mini_dom.js');
const kit = require('../../dashboard/inbox_kit.js');
const { createChannelAccounts } = require('../../dashboard/channel_accounts.js');

const clock = fakeClock();
const eq = assert.strictEqual;
const same = assert.deepStrictEqual;
const TG = { id: 'telegram', nhan: 'Telegram', kind: 'bot', tom_tat: 'nhanh', lay_token: 'Hoi BotFather', tien_to_ten: '@' };
const PHONE = { id: 'zalo_ca_nhan', nhan: 'Zalo ca nhan', kind: 'account', tom_tat: 'cua ban' };
const FORM = {
  id: 'kho', nhan: 'Kho', kind: 'bot', lay_token: 'Lay o kho', webhook: true, networks: ['kho'],
  token_form: {
    webhook_params: { page: 'page' },
    fields: [
      { key: 'store', label: 'Kho', type: 'select', send: true, options: { url: '/kho/list', list: 'items', value: 'id', label: '{name} ({x})', auto_single: true, network: 'net', open_connections: true, fill: { page: 'pg' } } },
      { key: 'token', label: 'Khoa', type: 'password', send: true, required_unless: 'store', hidden_when: 'store', hint: 'xem o day' },
      { key: 'page', label: 'Trang', type: 'select', send: true, required: true, options: { url: '/kho/pages', from: ['token', 'store'], list: 'pages', value: 'id', label: '{name}', empty: 'Chon trang' } },
      { key: 'secret', label: 'Ma', type: 'password', send: true, generate: true },
    ],
  },
};
const ACC = {
  id: 'a/1', channel: 'telegram', kind: 'bot', label: 'Shop', external_id: 'shop_bot', tien_to_ten: '@', state: 'running', brain: 'B1', sua_duoc: true,
  bot_id: 3, bot_name: 'Hoa', bot_icon: 'star', bot_enabled: true, bot_brain: 'B1', so_hoi_thoai: 4, chua_doc: 2, lan_cuoi: 9, mau: '#0af', nang_luc: { nhom: true, gui_file: true, tra_loi_tu_naota: true }, meta: {},
};

function setup(channels, accounts, extra) {
  const doc = createDocument();
  const opener = doc.createElement('button');
  doc.body.appendChild(opener);
  opener.focus();
  const st = { channels: channels || [TG], accounts: accounts || [], went: [], changed: 0, reads: [], added: [], windows: [] };
  const base = basePorts({
    document: doc, channels: () => st.channels, accounts: () => st.accounts,
    reload: async (o) => { st.reads.push(o); if (st.next) Object.assign(st, st.next); if (st.reloadFails) throw failure('tai hong'); },
    changed: () => { st.changed++; }, brain: () => 'B1', allBrains: () => !!st.every, brainName: (b) => 'Nao ' + b, brains: () => [{ key: 'B1', name: 'Nao B1' }],
    channelLogo: (c, size) => `<i class="logo">${size}</i>`, guideUrl: (c) => (c.id === 'telegram' ? 'https://vuong.ai/tg' : ''),
    openBotTab: async () => st.went.push('bot'), openInbox: (id) => st.went.push(['inbox', id]), openConnections: () => st.went.push('conn'), openConnectionForm: (id) => st.went.push(['form', id]),
    randomBytes: (n) => { st.seed = (st.seed || 0) + 1; return new Uint8Array(n).fill(st.seed); },
    openTab: () => { const w = { opener: 'us', closed: false, location: {}, close() { this.closed = true; } }; st.windows.push(st.blocked ? null : w); return st.blocked ? null : w; },
    ...extra,
  });
  const unit = createChannelAccounts(base.ports);
  doc.addEventListener('naota:chatbot-new', (e) => st.went.push(e.detail));
  const top = () => doc.querySelectorAll('.hthoai-hop2').slice(-1)[0];
  const $ = (q) => top() && top().querySelector(q);
  return {
    ...base, doc, st, unit, opener, top, $, all: (q) => top().querySelectorAll(q),
    add: async () => { unit.add((a) => st.added.push(a)); await settle(); },
    save: async () => { press($('.hthoai-luu')); await settle(); },
    card: (o) => { const el = unit.card({ ...ACC, ...o }); doc.body.appendChild(el); return el; },
  };
}
const posts = (s, p) => s.sent(p).map((c) => c.form);
const NEW = '/channels/accounts';

test('TK1 card: parts, states, counts, abilities, error shown as words', () => {
  const s = setup();
  const loi = '<img onerror=x>' + 'e'.repeat(300);
  const c = s.card({ state: 'error', loi });
  same(c.children.map((x) => x.className), ['hthoai-tk-dau', 'hthoai-tk-phu', 'hthoai-tk-phu', 'hthoai-tk-nl', 'hthoai-tk-loi3', 'hthoai-tk-lam']);
  eq(c.getAttribute('data-id'), 'a/1');
  eq(c.querySelector('.hthoai-tk-logo').getAttribute('style'), '--kenh:#0af');
  eq(c.querySelector('.hthoai-tk-tde small').textContent, 'Telegram · @shop_bot');
  eq(c.querySelector('.bot-cham').getAttribute('title'), loi);
  eq(c.querySelector('.hthoai-tk-loi3 span').textContent, loi.slice(0, 200));
  eq(c.children[2].textContent.trim(), 'ht.n_hoi_thoai{count=4} · ht.n_chua_doc{count=2} ht.doc_luc{luc=T9}');
  for (const [state, words, tone] of [['running', 'ht.tk_dang_chay', 'ok'], ['starting', 'ht.tk_khoi_dong', 'wait'], ['off', 'ht.tk_tat', 'off'], ['la', 'ht.tk_tat', 'off'], ['chua_gan', 'ht.tk_chua_gan', 'off']]) {
    const x = s.card({ state, nang_luc: {}, mau: 'red;background:url(x)' });
    eq(x.querySelector('.bot-trthai').textContent, words);
    assert(x.querySelector('.bot-cham').classList.contains(tone) && !x.querySelector('.hthoai-tk-nl'));
    eq(x.querySelector('.hthoai-tk-logo').getAttribute('style'), '--kenh:var(--accent)');
  }
});

test('TK2 TK3 who answers, and the brain only when there is something to say', () => {
  const s = setup();
  const line = (o) => s.card(o).children[1].textContent.replace(/\s+/g, ' ').trim();
  eq(line({}), 'ht.tk_bot_truc Hoa');
  eq(line({ bot_enabled: false }), 'ht.tk_bot_truc Hoa (ht.bot_tat)');
  assert(s.card({ bot_icon: '' }).querySelector('.headset'));
  eq(line({ bot_id: null }), 'ht.tk_chua_bot');
  eq(line({ bot_id: null, kind: 'account', brain: '' }), 'ht.tk_cua_ban');
  eq(line({ brain: '' }), 'ht.tk_bot_truc Hoa ht.tk_chua_brain');
  eq(line({ bot_brain: 'B2' }), 'ht.tk_bot_truc Hoa ht.tk_bot_brain_khac{brain=Nao B2}');
  eq(line({ brain: 'B2', bot_brain: 'B2' }), 'ht.tk_bot_truc Hoa ht.o_brain{brain=Nao B2}');
  s.st.every = true;
  eq(line({}), 'ht.tk_bot_truc Hoa ht.o_brain{brain=Nao B1}');
});

test('TK4 TK5 buttons by kind; watching goes back when refused', async () => {
  const s = setup([TG, PHONE]);
  const names = (c) => c.querySelectorAll('.hthoai-tk-lam button').map((b) => b.className.split('ht-acc-')[1]);
  same(names(s.card()), ['inbox', 'sua', 'xoa']);
  const mine = s.card({ kind: 'account', channel: 'zalo_ca_nhan', bot_id: null, sua_duoc: false, watch: true, nang_luc: { nhap_lich_su: true } });
  same(names(mine), ['nhap-cu', 'inbox', 'tao-bot', 'ket-noi']);
  for (const n of ['inbox', 'ket-noi', 'tao-bot']) press(mine.querySelector('.ht-acc-' + n));
  await settle();
  same(s.st.went, [['inbox', 'a/1'], 'conn', 'bot', { account_id: 'a/1' }]);
  const box = mine.querySelector('.ht-watch');
  eq(box.checked, true);
  s.replies['/channels/accounts/a%2F1/watch'] = failure('hong');
  pick(box, false);
  assert(box.disabled);
  await settle();
  same([box.disabled, box.checked, s.log.alerts, s.st.changed], [false, true, ['ht.loi_doi hong'], 1]);
  same(posts(s, '/channels/accounts/a%2F1/watch'), [{ on: '0', channel: 'zalo_ca_nhan' }]);
});

test('TK6 TK7 TK8 TK9 box: focus in and back, Tab, Escape on the top one only, backdrop, key wiped', async () => {
  const s = setup();
  const below = s.doc.createElement('div');
  below.className = 'hthoai-hop2';
  s.doc.body.appendChild(below);
  let leaked = 0;
  s.doc.addEventListener('keydown', () => { leaked++; });
  await s.add();
  const over = s.top();
  assert(over !== below && over.contains(s.doc.activeElement));
  const field = s.$('#htToken');
  same(['type', 'data-secret', 'autocomplete', 'autocapitalize', 'spellcheck'].map((a) => field.getAttribute(a)), ['text', '', 'off', 'off', 'false']);
  s.$('.hthoai-luu').focus();
  key(s.$('.hthoai-luu'), 'Tab');
  assert(s.doc.activeElement.classList.contains('bot-kenh-o5'));
  key(s.doc.activeElement, 'Tab', { shiftKey: true });
  assert(s.doc.activeElement.classList.contains('hthoai-luu'));
  field.value = 'KHOA';
  field.dispatchEvent(new MiniEvent('mousedown'));
  over.click();
  assert(over.isConnected);
  over.dispatchEvent(new MiniEvent('mousedown'));
  over.click();
  assert(!over.isConnected && field.value === '');
  eq(s.doc.activeElement, s.opener);
  same(s.st.added, [null]);
  await s.add();
  const before = leaked;
  key(s.$('#htToken'), 'Escape', { isComposing: true });
  key(s.$('#htToken'), 'Escape');
  same([s.top() === below, leaked - before], [true, 1]);
  eq(s.doc.defaultView.heard.length, 0);
});

test('fix 6 the add box opens at its top, on the chosen channel; the edit box on the name; no scrolling', async () => {
  const s = setup([TG, { ...TG, id: 'b2', nhan: 'B2' }], [ACC]);
  await s.add();
  const on = s.$('.bot-kenh-o5.on');
  eq(s.doc.activeElement, on);
  same(on.focusOptions, { preventScroll: true });
  press(s.$('.ht-close'));
  s.unit.edit('a/1');
  await settle();
  eq(s.doc.activeElement, s.$('#htLabel'));
  same(s.$('#htLabel').focusOptions, { preventScroll: true });
  press(s.$('.ht-close'));
  const none = setup([PHONE]);
  await none.add();
  eq(none.doc.activeElement, none.top().firstElementChild);
  same(none.doc.activeElement.focusOptions, { preventScroll: true });
  const own = setup([FORM]);
  await own.add();
  eq(own.doc.activeElement, own.$('.bot-kenh-o5.on'));
});

test('TK10 every kind of channel is listed; none with a key; a failed list says why', async () => {
  const s = setup([TG, PHONE, { id: 'x', nhan: 'X', kind: 'sap', tom_tat: '' }, { ...TG, id: 'b2', nhan: 'B2' }]);
  await s.add();
  same(s.all('.bot-kenh-o5').map((b) => [b.getAttribute('data-k'), b.classList.contains('on')]), [['telegram', true], ['b2', false]]);
  same(s.all('.hthoai-nguon small').map((x) => x.textContent.trim()), ['cua ban ht.kenh_noi_o_ket_noi', 'ht.kenh_sap_co']);
  press(s.$('.ht-di-ket-noi'));
  assert(!s.top());
  same(s.st.went, ['conn']);
  const n = setup([PHONE]);
  await n.add();
  eq(n.$('#htTokenLabel').textContent, 'ht.khong_kenh_token');
  await n.save();
  same(n.log.alerts, ['ht.khong_kenh_token']);
  const f = setup([]);
  f.st.reloadFails = true;
  await f.add();
  assert(!f.top());
  same(f.log.alerts, ['tai hong']);
});

test('TK11 TK12 TK14 TK15 check a key; another channel forgets it; only the checked key carries a name', async () => {
  const s = setup([TG, { ...TG, id: 'zalo', nhan: 'Zalo', tien_to_ten: '' }]);
  await s.add();
  eq(s.$('#htTokenLabel').textContent, 'Token Telegram · ht.huong_dan ↗');
  same([s.$('.ht-guide').getAttribute('target'), s.$('.ht-guide').getAttribute('rel')], ['_blank', 'noopener']);
  eq(s.$('#htTokenNote').textContent, 'Hoi BotFather cb.token_rieng');
  press(s.$('#htCheck'));
  eq(s.$('#htTokenNote').textContent, 'cb.dan_token');
  s.replies['/channels/verify-token'] = { username: 'shophoamai_bot', bot_name: 'Shop Hoa Mai' };
  type(s.$('#htToken'), 'K1');
  press(s.$('#htCheck'));
  eq(s.$('#htTokenNote').textContent, 'cb.dang_hoi{kenh=Telegram}');
  await settle();
  eq(s.$('#htTokenNote').textContent.trim(), 'cb.dung_bot @shophoamai_bot (Shop Hoa Mai)');
  eq(s.$('#htLabel').value, 'Shop Hoa Mai');
  type(s.$('#htToken'), 'K2');
  s.replies['POST ' + NEW] = failure('da co');
  await s.save();
  same(posts(s, NEW), [{ channel: 'telegram', token: 'K2', label: 'Shop Hoa Mai', brain: 'B1' }]);
  same(s.log.alerts, ['ht.loi_doi da co']);
  eq(s.$('#htToken').value, 'K2');
  press(s.$('#htCheck')); await settle();
  await s.save();
  eq(posts(s, NEW)[1].bot_username, 'shophoamai_bot');
  const late = defer();
  s.replies['/channels/verify-token'] = () => late;
  press(s.$('#htCheck'));
  press(s.all('.bot-kenh-o5')[1]);
  await late.done({ username: 'cu' });
  assert(!s.$('#htTokenNote').textContent.includes('cu'));
  same([s.$('#htToken').value, s.$('#htLabel').value], ['', 'Shop Hoa Mai']);
  s.replies['/channels/verify-token'] = { username: 'z', vao_duoc_nhom: false };
  type(s.$('#htToken'), 'Z'); press(s.$('#htCheck')); await settle();
  eq(s.$('#htTokenNote .bot-canh').textContent, 'cb.zalo_khong_nhom{goi=cb.goi_co_ban}');
  s.replies['/channels/verify-token'] = failure('<i>sai');
  press(s.$('#htCheck')); await settle();
  eq(s.$('#htTokenNote .bot-canh').textContent, '<i>sai');
});

test('TK13 a channel with its own card elsewhere', async () => {
  const s = setup([{ ...TG, the_ket_noi: true, webhook: true }]);
  await s.add();
  assert(s.$('#hthoaiTokenPart').hidden && s.$('.hthoai-luu').hidden && !s.$('#htCardHint').hidden);
  press(s.$('.hthoai-mo4-the'));
  assert(!s.top());
  same(s.st.went, [['form', 'telegram']]);
  eq(s.log.calls.length, 0);
});

test('TK16 save: one account however often pressed, told even when the list fails', async () => {
  const s = setup();
  await s.add();
  await s.save();
  same(s.log.alerts, ['cb.dan_token_kenh{kenh=Telegram}\n\nHoi BotFather']);
  type(s.$('#htToken'), 'K');
  const wait = defer();
  s.replies['POST ' + NEW] = () => wait;
  s.st.reloadFails = true;
  const b = s.$('.hthoai-luu');
  press(b); press(b); b.dispatchEvent(new MiniEvent('click'));
  await wait.done({ account: { id: 'n1' }, id: 'n1' });
  eq(posts(s, NEW).length, 1);
  same([s.top(), s.st.changed, s.st.added], [undefined, 1, [{ id: 'n1' }]]);
});

test('TK17 a key made by the app shows once and closes only by its own button', async () => {
  const s = setup([{ ...TG, id: 'api', nhan: 'API', khoa_tu_sinh: true }]);
  await s.add();
  assert(s.$('#hthoaiTokenHang').hidden);
  same([s.$('#htTokenLabel').textContent, s.$('#htTokenNote').textContent, s.$('#htLabel').getAttribute('placeholder')], ['ht.khoa_lb', 'Hoi BotFather', 'ht.ph_nhan_api']);
  s.replies['POST ' + NEW] = { account: { id: 'k' }, secret: 'nk_"1' };
  await s.save();
  eq(s.$('#htKhoa').value, 'nk_"1');
  key(s.$('#htKhoa'), 'Escape');
  s.top().dispatchEvent(new MiniEvent('mousedown')); s.top().click();
  assert(s.$('#htKhoa'));
  eq(s.all('.hthoai-phieu-lam button').length, 1);
  press(s.$('#htKhoaCopy')); await settle();
  same([s.log.copied, s.$('#htKhoaCopy').textContent], ['nk_"1', 'ht.khoa_da_chep']);
  s.log.copyFails = true;
  press(s.$('#htKhoaCopy')); await settle();
  same([s.$('#htKhoaCopy').textContent, s.$('#htKhoa').selectionEnd], ['ht.khoa_chep_tay', 5]);
  press(s.$('.ht-close'));
  assert(!s.top());
});

const ROWS = (n) => ({ items: Array.from({ length: n }, (_, i) => ({ id: 'w' + (i + 1), name: 'Kho' + (i + 1), net: i ? 'Other' : 'KHO', pg: i ? '' : 'p7' })) });
const F = (s, k) => s.$('#htF_' + k);
const field = (s, k) => s.$(`[data-k="${k}"].hthoai-ftk`);
const words = (el) => el.options.map((o) => o.textContent);

test('TK18 webhook box: address, extras, warnings; only allowed values go in the address', async () => {
  const s = setup([FORM]);
  s.replies['/channels/webhook-info'] = { webhook_url: 'http://x/<w>', verify_token: 'vt', extra: [{ label: 'L', value: 'V' }], https: false, warning: 'coi chung' };
  s.replies['/kho/list'] = ROWS(0);
  s.replies['/kho/pages'] = { pages: [{ id: 'p1', name: 'Trang 1' }] };
  await s.add();
  same(s.all('#htWebhook code').map((x) => x.textContent), ['http://x/<w>', 'vt', 'V']);
  same(s.all('#htWebhook .bot-canh').map((x) => x.textContent), ['ht.wh_can_https', 'coi chung']);
  type(F(s, 'token'), 'BI MAT');
  press(field(s, 'page').querySelector('[data-load]')); await settle();
  pick(F(s, 'page'), 'p1');
  s.replies['/channels/webhook-info'] = failure('hong');
  await clock.go(1000);
  const asked = s.log.calls.filter((c) => c.path.startsWith('/channels/webhook-info')).map((c) => c.path);
  same(asked, ['/channels/webhook-info?channel=kho&config_only=1', '/channels/webhook-info?channel=kho&config_only=1&page=p1']);
  eq(s.$('#htWebhook .bot-canh').textContent, 'hong');
  assert(!s.log.calls.some((c) => c.path.includes('MAT')));
});

test('TK12 TK19 TK21 TK22 TK24 TK25 form: lists, templates, filling, hiding, reloading, late answers', async () => {
  const s = setup([FORM]);
  const slow = defer();
  s.replies['/kho/list'] = () => slow;
  await s.add();
  assert(s.$('#hthoaiTokenHang').hidden && s.$('#htTokenNote').hidden);
  assert(s.$('#htTokenLabel .info-b') && s.$('#htTokenLabel').nextElementSibling.classList.contains('info-p'));
  assert(field(s, 'token').querySelector('.info-b') && F(s, 'token').hasAttribute('data-secret'));
  eq(field(s, 'store').querySelector('[role="status"]').textContent, 'ht.form_loading');
  eq(field(s, 'page').querySelector('[data-load]').textContent, 'ht.form_load');
  assert(!s.log.calls.some((c) => c.path === '/kho/pages'));
  await slow.done(ROWS(2));
  same(words(F(s, 'store')), ['ht.form_choose', 'Kho1 ()', 'Kho2 ()']);
  eq(words(F(s, 'page'))[0], 'Chon trang');
  type(F(s, 'token'), 'T1');
  assert(!s.log.calls.some((c) => c.path === '/kho/pages'));
  const first = defer();
  s.replies['/kho/pages'] = (c) => (c.form.token === 'T1' ? first : { pages: [{ id: 'p7', name: 'Bay' }, { id: 'p8', name: 'Tam' }] });
  press(field(s, 'page').querySelector('[data-load]')); await settle();
  same(posts(s, '/kho/pages'), [{ token: 'T1' }]);
  pick(F(s, 'store'), 'w1'); await settle();
  assert(field(s, 'token').hidden && F(s, 'token').value === '');
  same(posts(s, '/kho/pages')[1], { store: 'w1' });
  await first.done({ pages: [{ id: 'cu', name: 'Cu' }] });
  same(words(F(s, 'page')), ['Chon trang', 'Bay', 'Tam']);
  pick(F(s, 'store'), ''); await settle();
  same(words(F(s, 'page')), ['Chon trang']);
  s.replies['/kho/pages'] = { pages: [] };
  type(F(s, 'token'), 'T2');
  press(field(s, 'page').querySelector('[data-load]')); await settle();
  eq(field(s, 'page').querySelector('[role="status"]').textContent, 'ht.form_empty');
  s.replies['/kho/pages'] = failure('khong vao duoc');
  press(field(s, 'page').querySelector('[data-load]')); await settle();
  eq(field(s, 'page').querySelector('[role="status"]').textContent, 'khong vao duoc');
  type(F(s, 'token'), '');
  await s.save();
  same(s.log.alerts, ['ht.form_missing{fields=Khoa, Trang}']);
  press(field(s, 'store').querySelector('[data-conn]'));
  same(s.st.went, ['conn']);
});

test('TK20 generated key: 64 hex characters, new each time, shown, copied', async () => {
  const s = setup([{ ...FORM, webhook: false }]);
  await s.add();
  const at = () => field(s, 'secret').querySelector('[role="status"]').textContent;
  press(s.$('[data-copy]')); await settle();
  eq(at(), 'ht.form_nothing_to_copy');
  press(s.$('[data-gen]'));
  const one = F(s, 'secret').value;
  assert(/^[0-9a-f]{64}$/.test(one));
  same([F(s, 'secret').getAttribute('data-secret'), at()], ['shown', 'ht.form_generated']);
  press(s.$('[data-gen]'));
  assert(F(s, 'secret').value !== one);
  press(s.$('[data-copy]')); await settle();
  same([s.log.copied, at()], [F(s, 'secret').value, 'ht.form_copied']);
  s.log.copyFails = true;
  press(s.$('[data-copy]')); await settle();
  same([at(), F(s, 'secret').selectionEnd], ['ht.form_copy_by_hand', 64]);
});

test('TK23 TK26 TK28 single item: not over typed words, not a doubled network; own press picks', async () => {
  const other = { ...FORM, id: 'khac', nhan: 'Khac', webhook: false, networks: [], pack: 'goi' };
  const make = async (typeFirst) => {
    const s = setup([other]);
    const slow = defer();
    s.replies['/kho/list'] = () => slow;
    s.replies['/kho/pages'] = { pages: [{ id: 'p7', name: 'Bay' }] };
    await s.add();
    if (typeFirst) type(F(s, 'token'), 'DAN');
    await slow.done(ROWS(1));
    return s;
  };
  const a = await make(false);
  same([F(a, 'store').value, F(a, 'page').value], ['w1', 'p7']);
  a.replies['POST ' + NEW] = { account: { id: 1 } };
  await a.save();
  same([JSON.parse(posts(a, NEW)[0].token), posts(a, NEW)[0].dup_ack], [{ store: 'w1', page: 'p7' }, undefined]);
  const b = await make(true);
  same([F(b, 'store').value, F(b, 'token').value], ['', 'DAN']);
  const c = setup([other, { ...TG, networks: ['Kho'], nhan: 'Chinh' }]);
  c.replies['/kho/list'] = ROWS(2);
  c.replies['/kho/pages'] = { pages: [{ id: 'p7', name: 'Bay' }] };
  await c.add();
  eq(F(c, 'store').value, '');
  eq(words(F(c, 'store'))[1], 'Kho1 () · ht.dup_option{channel=Chinh}');
  pick(F(c, 'store'), 'w1'); await settle();
  eq(c.$('.hthoai-dup-tde').textContent, 'ht.dup_title{network=Kho,channel=Chinh}');
  await c.save();
  same(c.log.alerts, ['ht.dup_need_ack']);
  pick(c.$('[data-ack]'), true);
  pick(F(c, 'store'), 'w2'); await settle();
  assert(!c.$('.hthoai-dup'));
  pick(F(c, 'store'), 'w1'); await settle();
  eq(c.$('[data-ack]').checked, false);
  pick(c.$('[data-ack]'), true);
  c.replies['POST ' + NEW] = { id: 5 };
  await c.save();
  eq(posts(c, NEW)[0].dup_ack, 'kho');
  const d = setup([other, { ...TG, networks: ['Kho'] }]);
  d.replies['/kho/list'] = ROWS(1);
  await d.add();
  eq(F(d, 'store').value, '');
  const [store, token, page] = FORM.token_form.fields;
  const e = setup([{ ...other, token_form: { fields: [store, token, { ...page, options: { ...page.options, auto_single: true } }] } }]);
  e.replies['/kho/pages'] = { pages: [{ id: 'p7', name: 'Bay' }] };
  await e.add();
  type(F(e, 'token'), 'DAN');
  press(field(e, 'page').querySelector('[data-load]')); await settle();
  eq(F(e, 'page').value, 'p7');
});

const EDIT = {
  id: 'kho2', nhan: 'Kho2', kind: 'bot', token_form: { fields: [
    { key: 'store', label: 'Kho', type: 'select', send: true, required: true, initial: 'external_id', options: { url: '/kho/list', list: 'items', value: 'id', label: '{name}', auto_single: true } },
    { key: 'page', label: 'Trang', type: 'select', send: true, initial: 'meta.page', options: { url: '/kho/pages', from: ['store'], list: 'pages', value: 'id' } },
    { key: 'host', label: 'May', type: 'text', send: true, initial: 'meta.host' },
  ] },
};

test('TK27 TK28 edit with a form: filled in, silent when untouched, whole when one box changed, no guessing', async () => {
  const acc = { ...ACC, channel: 'kho2', external_id: 'w2', meta: { page: 'p8', host: 'h1' } };
  const s = setup([EDIT], [acc]);
  s.replies['/kho/list'] = ROWS(2);
  s.replies['/kho/pages'] = { pages: [{ id: 'p7' }, { id: 'p8' }] };
  const up = '/channels/accounts/a%2F1/update';
  await s.unit.edit('a/1'); await settle();
  same([F(s, 'store').value, F(s, 'page').value, F(s, 'host').value], ['w2', 'p8', 'h1']);
  await s.save();
  eq(posts(s, up)[0].token, undefined);
  await s.unit.edit('a/1'); await settle();
  type(F(s, 'host'), 'h2');
  await s.save();
  same(JSON.parse(posts(s, up)[1].token), { store: 'w2', page: 'p8', host: 'h2' });
  s.replies['/kho/list'] = { items: [{ id: 'la', name: 'La' }] };
  await s.unit.edit('a/1'); await settle();
  eq(F(s, 'store').value, '');
  type(F(s, 'host'), 'h3');
  await s.save();
  same(s.log.alerts, ['ht.form_missing{fields=Kho}']);
});

const OA = { ...TG, id: 'zalo_oa', nhan: 'Zalo OA', webhook: true, tien_to_ten: '' };
const HOOK = { webhook_url: 'https://x', https: false, site_verify: true, site_codes: ['c1'], oauth_redirect: 'https://x/cb' };

test('TK29 proving a domain', async () => {
  const s = setup([OA]);
  s.replies['/channels/webhook-info'] = HOOK;
  await s.add();
  eq(s.$('#htWebhook .bot-canh').textContent, 'ht.zo_can_https');
  eq(s.$('#htZoSiteNote').textContent, 'ht.zo_site_da{file=/zalo_verifierc1.html}');
  press(s.$('#htZoSiteLuu')); await settle();
  eq(s.sent('/zalo-oa/site-verification').length, 0);
  s.replies['/zalo-oa/site-verification'] = failure('sai ma');
  type(s.$('#htZoSite'), ' c2 ');
  press(s.$('#htZoSiteLuu')); await settle();
  eq(s.$('#htZoSiteNote .bot-canh').textContent, 'sai ma');
  s.replies['/zalo-oa/site-verification'] = { file: '/f.html' };
  press(s.$('#htZoSiteLuu')); await settle();
  same(s.sent('/zalo-oa/site-verification')[1].json, { code: 'c2' });
  eq(s.$('#htZoSiteNote').textContent, 'ht.zo_site_da{file=/f.html}');
});

test('TK30 TK31 Zalo access: tab opened in the press, cut off from us, waits through trouble, saves once', async () => {
  const s = setup([OA]);
  s.replies['/channels/webhook-info'] = HOOK;
  await s.add();
  const note = () => s.$('#htZoOauthNote').textContent;
  press(s.$('#htZoOauth'));
  eq(note(), 'ht.zo_oauth_can_khoa');
  type(s.$('#htToken'), 'KEY');
  s.replies['/zalo-oa/oauth/start'] = { url: 'javascript:1', state: 's/1' };
  press(s.$('#htZoOauth'));
  eq(s.st.windows.length, 1);
  same([s.st.windows[0].opener, note(), s.$('#htZoOauth').disabled], [null, 'ht.zo_oauth_dang', true]);
  await settle();
  same([s.st.windows[0].closed, note(), s.$('#htZoOauth').disabled], [true, 'ht.zo_oauth_het', false]);
  s.replies['/zalo-oa/oauth/start'] = { url: 'https://oauth.zalo/x', state: 's/1' };
  s.replies['/zalo-oa/oauth/result'] = failure('chap chon');
  press(s.$('#htZoOauth')); await settle();
  eq(s.st.windows[1].location.href, 'https://oauth.zalo/x');
  same(s.sent('/zalo-oa/oauth/start')[1].json, { credentials: 'KEY', account_id: '', brain: 'B1', label: '' });
  await clock.go(10000);
  eq(note(), 'ht.zo_oauth_cho');
  s.replies['/zalo-oa/oauth/result'] = { status: 'ready', oa_name: 'Shop OA' };
  const wait = defer();
  s.replies['/zalo-oa/oauth/finish'] = () => wait;
  await clock.go(2000);
  eq(note(), 'ht.zo_oauth_luu{oa=Shop OA}');
  await clock.go(10000);
  await wait.done({ account: { id: 'oa1' } });
  eq(s.sent('/zalo-oa/oauth/finish').length, 1);
  same([s.top(), s.st.added], [undefined, [{ id: 'oa1' }]]);
});

test('TK31 blocked window gives a link; refusal, time limit, closing', async () => {
  const s = setup([OA]);
  s.replies['/channels/webhook-info'] = HOOK;
  s.replies['/zalo-oa/oauth/start'] = { url: 'https://oauth.zalo/x', state: 's' };
  s.st.blocked = true;
  await s.add();
  type(s.$('#htToken'), 'KEY');
  press(s.$('#htZoOauth')); await settle();
  same([s.$('#htZoOauthNote a').getAttribute('href'), s.$('#htZoOauthNote a').textContent], ['https://oauth.zalo/x', 'ht.zo_oauth_mo ↗']);
  s.replies['/zalo-oa/oauth/result'] = { status: 'denied', error: 'tu choi' };
  await clock.go(2000);
  eq(s.$('#htZoOauthNote .bot-canh').textContent, 'tu choi');
  s.replies['/zalo-oa/oauth/result'] = { status: 'pending' };
  press(s.$('#htZoOauth')); await settle();
  await clock.go(15 * 60000 - 2000);
  assert(!s.$('#htZoOauthNote .bot-canh'));
  await clock.go(4000);
  eq(s.$('#htZoOauthNote .bot-canh').textContent, 'ht.zo_oauth_het');
  press(s.$('#htZoOauth')); await settle();
  press(s.$('.ht-close'));
  const n = s.log.calls.length;
  await clock.go(20000);
  eq(s.log.calls.length, n);
});

test('TK32 TK33 TK34 TK36 TK37 edit: empty key keeps the old one, brain kept, Zalo again', async () => {
  const s = setup([OA], [{ ...ACC, channel: 'zalo_oa', brain: 'B9' }]);
  const up = '/channels/accounts/a%2F1/update';
  await s.unit.edit('a/1'); await settle();
  eq(s.$('h3').textContent, 'ht.sua_tk - Shop');
  same([s.$('#htToken').value, s.$('#htTokenNote').textContent, s.$('#htLabel').value], ['', 'cb.dang_dung @shop_bot', 'Shop']);
  same(s.$('#htBrain').options.map((o) => o.value), ['', 'B1', 'B9']);
  eq(s.$('#htBrain').value, 'B9');
  same(s.all('.hthoai-phieu-lam button').map((b) => b.className.split(' ').pop()), ['ht-xoa-tk', 'ht-close', 'hthoai-luu']);
  type(s.$('#htLabel'), 'Moi');
  await s.save();
  same(posts(s, up), [{ label: 'Moi', brain: 'B9' }]);
  same([s.top(), s.st.changed], [undefined, 1]);
  await s.unit.edit('a/1');
  s.replies['/channels/verify-token'] = { username: 'u', vao_duoc_nhom: false };
  type(s.$('#htToken'), 'N'); press(s.$('#htCheck')); await settle();
  eq(posts(s, '/channels/verify-token')[0].account_id, 'a/1');
  s.replies[up] = failure('hong');
  await s.save();
  same([posts(s, up)[1].token, posts(s, up)[1].bot_username, s.log.alerts[0], s.$('#htToken').value], ['N', 'u', 'ht.loi_doi hong', 'N']);
  type(s.$('#htToken'), '');
  s.replies['/zalo-oa/oauth/start'] = { url: 'https://z', state: 's' };
  s.replies['/zalo-oa/oauth/result'] = { status: 'ready' };
  s.replies['/zalo-oa/oauth/finish'] = { account: {} };
  press(s.$('.bot-nhac.hthoai-zo-oauth #htZoOauth')); await settle();
  same(s.sent('/zalo-oa/oauth/start')[0].json, { credentials: '', account_id: 'a/1', brain: 'B9', label: 'Shop' });
  await clock.go(2000);
  assert(!s.top());
});

test('TK34 TK35 TK36 own key changed after asking; limits; personal account has no brain', async () => {
  const api = { ...TG, id: 'api', khoa_tu_sinh: true, cai_dat_tk: [{ key: 'rate', nhan: 'Nhip', min: 1, max: 9, default: 5 }, { key: 'cap', nhan: 'Tran', min: 1, max: 99, default: 7 }] };
  const s = setup([api], [{ ...ACC, channel: 'api', meta: { key_prefix: 'nk_ab', cap: 8 } }]);
  await s.unit.edit('a/1');
  eq(s.$('#htKhoaDau').textContent, 'nk_ab…');
  same(s.all('.ht-cai-dat').map((x) => [x.value, x.getAttribute('min'), x.getAttribute('max')]), [['5', '1', '9'], ['8', '1', '99']]);
  s.log.answer = false;
  press(s.$('#htXoayKhoa')); await settle();
  eq(s.log.calls.length, 0);
  s.log.answer = true;
  s.replies['/channels/accounts/a%2F1/rotate-key'] = { account: { meta: { key_prefix: 'nk_cd' } }, secret: 'nk_cdef' };
  press(s.$('#htXoayKhoa')); await settle();
  eq(s.$('#htKhoa').value, 'nk_cdef');
  press(s.$('.ht-close'));
  eq(s.$('#htKhoaDau').textContent, 'nk_cd…');
  type(s.$('.ht-cai-dat'), '3');
  await s.save();
  same(posts(s, '/channels/accounts/a%2F1/update')[0], { label: 'Shop', brain: 'B1', settings: '{"rate":3}' });
  const p = setup([PHONE], [{ ...ACC, kind: 'account', channel: 'zalo_ca_nhan' }]);
  await p.unit.edit('a/1');
  assert(!p.$('#htBrain') && !p.$('.ht-xoa-tk'));
  await p.save();
  assert(!('brain' in posts(p, '/channels/accounts/a%2F1/update')[0]));
});

test('TK33 edit by id: read the list once, give up quietly', async () => {
  const s = setup();
  s.st.next = { accounts: [ACC] };
  await s.unit.edit('a/1');
  assert(s.top());
  press(s.$('.ht-close'));
  await s.unit.edit('khong co');
  eq(s.st.reads.length, 2);
  s.st.accounts = [{ ...ACC, sua_duoc: false }];
  s.st.next = null;
  await s.unit.edit('a/1');
  assert(!s.top());
});

test('TK38 delete: one question fitted to the case, brain by name, redraw after', async () => {
  const s = setup([TG], [ACC]);
  s.log.answer = false;
  const ask = async (o) => { await s.unit.remove({ ...ACC, ...o }); return s.log.asks.pop(); };
  eq(await ask({ bot_id: null }), 'ht.xn_xoa_tk{ten=Shop,bot=Hoa,brain=Nao B1}');
  eq(await ask({}), 'ht.xoa_go_bot{ten=Shop,bot=Hoa,brain=Nao B1}');
  eq(await ask({ bot_mot_tk: true, brain: '', bot_brain: '' }), 'ht.xoa_go_bot_cuoi{ten=Shop,bot=Hoa,brain=?}');
  eq(s.log.calls.length, 0);
  s.log.answer = true;
  s.replies['/channels/accounts/a%2F1/delete'] = { bot_tat: true };
  await s.unit.edit('a/1');
  press(s.$('.ht-xoa-tk'));
  assert(!s.top());
  await settle();
  same(posts(s, '/channels/accounts/a%2F1/delete'), [{ go_khoi_bot: '1' }]);
  same([s.log.alerts, s.st.changed], [['ht.da_tat_bot{bot=Hoa}'], 1]);
  s.replies['/channels/accounts/a%2F1/delete'] = failure('hong');
  await s.unit.remove(ACC);
  eq(s.log.alerts[1], 'ht.loi_doi hong');
});

test('TK39 old messages: asked, locked, results, the button as it was', async () => {
  const s = setup([PHONE]);
  const mine = { ...ACC, kind: 'account', channel: 'zalo_ca_nhan', label: '', nang_luc: { nhap_lich_su: true } };
  const b = s.card(mine).querySelector('.ht-acc-nhap-cu');
  const was = b.innerHTML;
  const path = '/channels/accounts/a%2F1/import-history';
  const wait = defer();
  s.replies[path] = () => wait;
  press(b); press(b); await settle();
  same(s.log.asks, ['ht.xn_nhap_cu{ten=@shop_bot}']);
  same([b.disabled, b.textContent], [true, 'ht.dang_nhap_cu']);
  await wait.done({ so_tin: 5000, so_cuoc_chat: 12, het_tran: true });
  same([b.disabled, b.innerHTML, posts(s, path).length], [false, was, 1]);
  s.replies[path] = { so_tin: 0 };
  await s.unit.importHistory(mine);
  s.replies[path] = failure('hong');
  await s.unit.importHistory(mine, b);
  same(s.log.alerts, ['ht.da_nhap_cu{tin=5000,chat=12}\nht.nhap_cu_het_tran', 'ht.khong_co_tin_cu', 'ht.loi_nhap_cu hong']);
  assert(kit && !b.disabled);
});

run();
