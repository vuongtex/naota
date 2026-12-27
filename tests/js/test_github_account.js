/* The GitHub card and the connect dialog (noi-github.md; D1, D2, D5, D6, D7 of loi-noi.md). */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { page, rest, test, run } = require('./github_dom.js');

const ON = { ok: true, connected: true, login: 'ancoffee', source: 'app', missing: [], backup_token: false, has_git: true,
  install_url: 'https://github.com/apps/naota/installations/new', app_signin: true, installs: 2 };
const OFF = { ...ON, connected: false, login: '', source: '', installs: -1 };
const has = (el, word) => assert.ok(el.textContent.includes(word), `${word} not in ${el.textContent}`);
const lacks = (el, word) => assert.ok(!el.textContent.includes(word), `${word} in ${el.textContent}`);
const pills = (el) => el.querySelectorAll('.noi-the').map((p) => p.textContent);
const buttons = (el) => el.querySelector('.khoa-phieu-lam1').children.filter((c) => c.tagName !== 'SPAN').map((b) => `${b.className.split(' ')[0]}:${b.textContent}`);

async function card(replies, setup) {
  const win = page({ 'GET /github/local': { ok: true, items: [] }, ...replies });
  if (setup) setup(win);
  const el = win.spot(), heading = win.spot(), empty = win.spot();
  heading.dataset.other = '2';
  win.reload = win.NaotaGH.account.mountCard({ el, heading, empty });
  await rest();
  return { win, el, heading, empty };
}

test('scripts load in Node without a page and still offer the pure parts', () => {
  const NGH = require('../../dashboard/github-kit.js');
  require('../../dashboard/github-account.js');
  require('../../dashboard/github-repos.js');
  require('../../dashboard/github-work.js');
  assert.equal(NGH.repos.chipText([{ full_name: 'a/b' }]), 'b');
  assert.equal(NGH.account.readStatus(ON).state, 'on');
});

test('TK5 D1: only a real answer says on or off; no network and a lost session use the words of the page', () => {
  const { readStatus } = page().NaotaGH.account;
  assert.deepEqual(readStatus(ON), { state: 'on', reason: '' });
  assert.equal(readStatus(OFF).state, 'off');
  assert.equal(readStatus(null).reason, 'Không gọi được máy chủ Naota.');
  assert.ok(readStatus({ ...ON, auth_required: true }).reason.includes('đăng xuất khỏi Naota'));
  for (const odd of [undefined, {}, { ok: true }, { connected: true }, { ok: true, connected: 'yes' }, { ok: false, connected: false, error: 'x' }]) {
    assert.equal(readStatus(odd).state, 'unknown');
  }
});

test('D6 H2 L3-12: connected card as on the page: line, bar, pills, the shared count', async () => {
  const { win, el, heading, empty } = await card({ 'GET /github/status': { ...ON, source: 'own' }, 'GET /github/local': { ok: true, items: [{ chats: 2 }, { chats: 1 }] } });
  assert.ok(el.querySelector('.nguon-the3 .nguon-dau .gh-logo svg.hopc-hinh') && el.querySelector('.nguon-ten .info'));
  assert.equal(el.querySelector('.nguon-tthai').textContent, 'Trong khung chat, Naota đọc code và đẩy code lên các repo bạn chọn');
  assert.deepEqual(el.querySelectorAll('.bot-st-the').map((x) => x.textContent), ['2 repo', 'Có 3 cuộc trò chuyện']);
  has(el.querySelector('.bot-st-them'), 'Mở chi tiết');
  assert.deepEqual(pills(el), ['●@ancoffee', 'Thay token', 'Gỡ kết nối']);
  assert.equal(heading.textContent, '3 tài khoản đã nối');
  assert.ok(empty.hidden);
  win.NaotaGH.account.showCount(heading, empty, 0);
  assert.equal(heading.textContent, '2 tài khoản đã nối');
  const none = await card({ 'GET /github/status': { ...ON, source: 'backup' }, 'GET /github/local': { ok: true, items: [{ chats: 0 }] } });
  assert.equal(none.el.querySelectorAll('.bot-st-the').length, 1, 'no chat is not worth a number');
  has(none.el, ' · dùng chung token sao lưu bộ não');
});

test('D6 H3 example 4: blank at first; no answer or no session is "could not check" and keeps the count', async () => {
  let free;
  const slow = page({ 'GET /github/status': () => new Promise((r) => { free = r; }) }), spot = slow.spot();
  slow.NaotaGH.account.mountCard({ el: spot });
  await rest();
  assert.equal(spot.innerHTML, '');
  free(ON);
  const { win, el, heading } = await card({ 'GET /github/status': [new Error('Failed to fetch'), { status_code: 401, ok: false }, { html: 1 }, ON] });
  has(el, 'Không kiểm tra được lúc này');
  has(el, 'Không gọi được máy chủ Naota.');
  assert.deepEqual(pills(el), ['Làm lại']);
  lacks(el, 'Chưa nối');
  assert.ok(heading.dataset.gh === undefined && !el.querySelector('.info'));
  await win.press(el, 'retry');
  has(el, 'đăng xuất');
  assert.deepEqual(win.asked.at(-1).params, { refresh: '1' });
  await win.press(el, 'retry');
  await win.press(el, 'retry');
  has(el, '@ancoffee');
});

test('D6 H4 H5 H14 L3-15: notes in their order: permissions, nowhere installed, git; what was lost', async () => {
  let { el } = await card({ 'GET /github/status': { ...ON, missing: ['workflow'], installs: 0, has_git: false } });
  assert.deepEqual(el.querySelectorAll('.khoa-ghi').map((n) => n.textContent.slice(0, 12)), ['Token thiếu ', 'Naota chưa đ', 'Chưa tải rep']);
  assert.deepEqual(pills(el), ['●@ancoffee', 'Chọn repo cho Naota', 'Cài đặt git', 'Vào lại tài khoản', 'Gỡ kết nối']);
  has(el, ' · đã đăng nhập bằng GitHub');
  assert.equal(el.querySelector('a').href, ON.install_url);
  assert.equal(el.querySelector('a').attrs.rel, 'noopener noreferrer');
  ({ el } = await card({ 'GET /github/status': { ...ON, installs: -1 } }));
  assert.equal(el.querySelectorAll('.khoa-ghi').length, 0);
  ({ el } = await card({ 'GET /github/status': { ...OFF, source: 'backup' } }));
  has(el, 'đã bị xoá');
  ({ el } = await card({ 'GET /github/status': { ...OFF, source: 'app', has_git: false } }));
  has(el, 'đã hết hạn');
  has(el, 'Nhấn Kết nối, Naota lo cài nó trước');
  assert.deepEqual(pills(el), ['＋ Nối']);
});

test('D4 D5 H2 H18: disconnecting asks through the page; a connection made elsewhere is heard on window', async () => {
  const { win, el } = await card({ 'GET /github/status': ON, 'POST /github/disconnect': OFF });
  win.yes = false;
  await win.press(el, 'disconnect');
  assert.ok(win.asks[0].startsWith('Gỡ liên kết GitHub?') && !win.asked.some((a) => a.key === 'POST /github/disconnect'));
  win.yes = true;
  await win.press(el, 'disconnect');
  has(el, 'Chưa nối');
  win.dispatchEvent({ type: 'naota:github-connected' });
  await rest();
  has(el, '@ancoffee');
});

async function open(replies, opts) {
  const win = page({ 'POST /github/oauth/cancel': { ok: true }, ...replies });
  const done = win.NaotaGH.account.openConnect(opts);
  await rest();
  return { win, done };
}

test('D7: the dialog as on the page: width, order, buttons, a secret box the browser does not offer to keep', async () => {
  const { win } = await open({ 'GET /github/status': { ...OFF, backup_token: true } }), box = win.box();
  assert.deepEqual([win.top().title, win.top().width], ['Nối với GitHub', 560]);
  assert.ok(box.querySelector('.noi-phieu.gh-form'));
  assert.ok(box.querySelector('.gh-signin .s-btn.gh-signin-btn svg') && box.querySelector('.gh-signin .info'));
  has(box.querySelector('.gh-or'), 'hay dán token vào');
  const input = box.querySelector('.dong-truong .nhap-o');
  assert.ok(input.attrs.type === 'text' && 'data-secret' in input.attrs && input.attrs.autocomplete === 'off');
  assert.deepEqual(buttons(box), ['s-btn-ghost:Nối', 's-btn-ghost:Dùng token sao lưu bộ não', 's-btn-ghost:Thôi']);
  await win.press(box, 'cancel');
  assert.equal(win.box(), undefined);
});

const START = { ok: true, user_code: 'AB-12', verification_uri: 'https://github.com/login/device', interval: 7, expires_in: 900 };

test('D7 H6 L3-1 L3-9 L3-10: the short code, copied, a real link, waiting, and the end', async () => {
  const { win } = await open({ 'GET /github/status': OFF, 'POST /github/oauth/start': START,
    'POST /github/oauth/poll': [{ ok: true, status: 'pending' }, new Error('x'), { ...ON, status: 'connected' }] });
  await win.press(win.box(), 'signin');
  assert.equal(win.box().querySelector('.gh-code').textContent, 'AB-12');
  assert.equal(win.copied, 'AB-12');
  has(win.box().querySelector('.khoa-tin'), 'Đã chép mã');
  assert.deepEqual(buttons(win.box()), ['s-btn:Vào GitHub', 's-btn-ghost:Chép mã này', 's-btn-ghost:Thôi']);
  assert.equal(win.box().querySelector('a').href, START.verification_uri);
  win.copied = '';
  await win.press(win.box(), 'open');
  assert.equal(win.copied, 'AB-12', 'copied again on the way out');
  await win.tick(7000);
  await win.tick(7000);
  has(win.box(), 'AB-12');
  await win.tick(7000);
  assert.equal(win.box(), undefined);
  assert.ok(win.events.some((e) => e.type === 'naota:github-connected') && !win.asked.some((a) => a.key.endsWith('/cancel')));
});

test('D7 H8 H10 L3-11: a dead code stays with its reason and a button for a new one; closing cancels; then choosing repositories', async () => {
  const { win } = await open({ 'GET /github/status': OFF, 'POST /github/oauth/start': [START, { ...START, user_code: 'CD-34' }],
    'POST /github/oauth/poll': [{ ok: false, status: 'error', error: 'Mã đã hết hạn' }, { ...ON, status: 'connected', installs: 0 }] });
  await win.press(win.box(), 'signin');
  await win.tick(7000);
  has(win.box().querySelector('.khoa-tin'), 'Mã đã hết hạn');
  assert.deepEqual(buttons(win.box()), ['s-btn:Vào GitHub', 's-btn-ghost:Lấy mã mới', 's-btn-ghost:Thôi']);
  assert.ok(!win.timers.length, 'nobody asks about a dead code');
  await win.press(win.box(), 'signin');
  has(win.box(), 'CD-34');
  await win.tick(7000);
  assert.equal(win.top().title, 'Đăng nhập rồi: @ancoffee');
  assert.equal(win.modals.length, 1);
  has(win.box(), 'Còn một bước');
  await win.press(win.box(), 'done');
  assert.equal(win.box(), undefined);
  const again = (await open({ 'GET /github/status': OFF, 'POST /github/oauth/start': START })).win;
  await again.press(again.box(), 'signin');
  again.closeModal();
  await rest();
  assert.ok(again.asked.some((a) => a.key === 'POST /github/oauth/cancel') && !again.timers.length);
});

test('H11 H13 H16 L3-9: token box is emptied, locked while sending, errors stay at the end of the buttons; Enter once, not while composing', async () => {
  let release;
  const { win } = await open({ 'GET /github/status': { ...OFF, app_signin: false, backup_token: true },
    'POST /github/connect': [() => new Promise((r) => { release = r; }), ON] });
  const box = win.box();
  assert.ok(!box.querySelector('[data-act="signin"]') && !box.querySelector('.gh-or'));
  assert.ok(box.querySelectorAll('.info').some((i) => i.attrs.title.includes('Pull requests')));
  await win.press(box, 'token');
  has(box.querySelector('.khoa-tin'), 'Chưa dán');
  const input = box.querySelector('input');
  input.value = ' ghp_x ';
  input.fire('keydown', { key: 'Enter', isComposing: true });
  input.fire('keydown', { key: 'Enter' });
  input.fire('keydown', { key: 'Enter' });
  await rest();
  assert.equal(input.value, '');
  assert.ok(box.querySelector('input').disabled && box.querySelector('[data-act="backup"]').disabled);
  has(box.querySelector('.khoa-tin'), 'Đang hỏi GitHub');
  assert.deepEqual(win.asked.filter((a) => a.key === 'POST /github/connect').map((s) => s.params), [{ token: 'ghp_x' }]);
  release({ ok: false, error: 'Mã sai <b>' });
  await rest();
  has(box.querySelector('.khoa-tin'), 'Mã sai <b>');
  await win.press(box, 'backup');
  assert.equal(win.box(), undefined);
});

test('D7 H5 L3-8: every answer of the git step; the name in the advice is the name of the button', async () => {
  const { gitHtml } = page().NaotaGH.account;
  const show = (git, only) => { const el = page().spot(); el.innerHTML = gitHtml(git, only); return el; };
  const base = { ok: true, has_git: false, install: 'idle', can_install: true, manual: 'brew install git', manual_url: 'https://git-scm.com' };
  has(show(null), 'Đang xem máy đã có git chưa');
  const wait = show({ ...base, install: 'installing' });
  has(wait.querySelector('.pg-loading'), 'Naota đang cài git');
  has(wait, 'vẫn tiếp tục phía sau');
  has(show({ ...base, install: 'installing', wait_user: true }), 'Apple');
  const failed = show({ ...base, install: 'failed', error: 'hết đĩa' });
  has(failed.querySelector('.khoa-ghi'), 'Cài git chưa được. hết đĩa');
  has(failed, 'rồi bấm Làm lại:');
  assert.deepEqual(buttons(failed), ['s-btn:Làm lại', 's-btn-ghost:Chỗ tải git', 's-btn-ghost:Bỏ qua, cứ kết nối']);
  assert.equal(failed.querySelector('.gh-git-cmd').textContent, 'brew install git');
  const own = show({ ...base, can_install: false });
  has(own, 'quyền quản trị');
  has(own, 'rồi bấm Kiểm lại:');
  assert.deepEqual(buttons(own).slice(0, 1), ['s-btn:Kiểm lại']);
  assert.ok(!show({ ...base, can_install: false }, true).querySelector('[data-act="skip"]'));
  has(show({ ok: false }), 'Không gọi được máy chủ Naota.');
  has(show({ ...base, has_git: true, version: '2.50' }, true), 'git 2.50');
});

test('L2-C4: the sentences of the git box are blocks of their own, before the command and the row of buttons', () => {
  const win = page(), el = win.spot();
  el.innerHTML = win.NaotaGH.account.gitHtml({ ok: true, has_git: false, install: 'idle', can_install: false, manual: 'sudo apt install git', manual_url: 'https://git-scm.com' });
  assert.deepEqual(el.querySelector('.gh-git').children.map((c) => `${c.tagName}.${c.className}`),
    ['DIV.khoa-ghi', 'DIV.khoa-phu', 'PRE.gh-git-cmd', 'DIV.khoa-phieu-lam1']);
  assert.equal(el.querySelector('.khoa-ghi').attrs.role, 'alert');
});

test('D7 H5 L3-7: without git it installs at once, once, then goes on to signing in under the first title', async () => {
  const idle = { ok: true, has_git: false, install: 'idle', can_install: true };
  const { win } = await open({ 'GET /github/status': { ...OFF, has_git: false }, 'POST /github/git/install': { ok: true, install: 'installing' },
    'GET /github/git': [idle, { ...idle, install: 'installing' }, { ...idle, has_git: true, version: '2.50' }] });
  assert.equal(win.top().title, 'Cài git vào máy này');
  has(win.box(), 'Naota đang cài git');
  await win.tick(3000);
  await win.tick(3000);
  assert.equal(win.asked.filter((a) => a.key === 'POST /github/git/install').length, 1);
  assert.equal(win.top().title, 'Nối với GitHub');
  has(win.box().querySelector('.gh-git-ok'), 'Đã có git 2.50. Giờ hãy kết nối GitHub.');
  assert.ok(win.box().querySelector('[data-act="signin"]') && win.modals.length === 1);
  const bad = (await open({ 'GET /github/status': { ...OFF, has_git: false }, 'GET /github/git': idle, 'POST /github/git/install': { ok: false, error: 'hết đĩa' } })).win;
  has(bad.box(), 'hết đĩa');
  await bad.press(bad.box(), 'skip');
  assert.ok(bad.box().querySelector('.dong-truong'));
  let closed = 0;
  const only = (await open({ 'GET /github/status': ON, 'GET /github/git': { ...idle, has_git: true, version: '1' } }, { gitOnly: true, done: () => { closed += 1; } })).win;
  await only.press(only.box(), 'done');
  assert.equal(closed, 1);
});

test('D1 D2: every word exists in both languages with the same holes; events travel on window', () => {
  const top = path.join(__dirname, '..', '..', 'dashboard'), words = (lang) => JSON.parse(fs.readFileSync(path.join(top, 'i18n', `${lang}.json`), 'utf8'));
  const vi = words('vi'), en = words('en');
  const code = ['kit', 'account', 'repos', 'work', 'page'].map((n) => fs.readFileSync(path.join(top, `github-${n}.js`), 'utf8')).join('');
  const used = new Set([...code.matchAll(/'((?:ngh|gh|common|cs|info)\.\w+)'/g)].map((m) => m[1]));
  assert.deepEqual([...used].filter((k) => !(k in vi && k in en)), []);
  assert.deepEqual([...used].filter((k) => k.startsWith('ngh.')).sort(), Object.keys(vi).filter((k) => k.startsWith('ngh.')).sort());
  const holes = (s) => [...s.matchAll(/\{\w+\}/g)].map((m) => m[0]).sort().join();
  for (const key of used) assert.equal(holes(vi[key]), holes(en[key]), key);
  assert.ok(!/document\.(add|remove)EventListener\('naota|doc\(\)\.dispatchEvent/.test(code), 'D5');
});

run();
