/* Picker, branches, menu, chip and the table of downloaded repositories (kho-github.md; D4, D5, D8, D9, D10 of loi-noi.md). */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { page, rest, test, run } = require('./github_dom.js');

const ON = { ok: true, connected: true, login: 'a', source: 'app', installs: 1, has_git: true,
  install_url: 'https://github.com/apps/naota/installations/new' };
const ITEMS = [{ full_name: 'an/web', private: true, default_branch: 'main', cloned: true }, { full_name: 'an/hai', private: true, default_branch: 'main' },
  { full_name: 'khac/ba', default_branch: 'dev' }];
const repo = (name, more) => ({ full_name: name, default_branch: 'main', base_branch: 'main', ...more });
const S = '/github/session/s1';
const base = (more) => ({ 'GET /github/status': ON, 'GET /github/repos': { ok: true, items: ITEMS }, ...more });
const has = (el, word) => assert.ok(el.textContent.includes(word), `${word} not in ${el.textContent}`);
const names = (el) => el.querySelectorAll('.gh-two').map((r) => `${r.children[0].textContent.split(' ')[0]}/${r.children[1].textContent}`);
const lines = (el) => el.querySelectorAll('.hopc-mi').map((l) => l.children.filter((c) => c.tagName === 'SPAN').map((c) => c.textContent).join('|'));
const posts = (win) => win.asked.filter((a) => a.key.startsWith('POST'));

/* A chat with a tray for the chip. win.menu() opens our entry of the plus menu, below the menu's own way back. */
async function chat(replies, state) {
  const win = page(base(replies));
  Object.assign(win.state, state);
  win.tray = win.spot();
  win.tray.attrs.id = 'hopcCanh2';
  win.NaotaGH.repos.mountChip();
  await rest();
  win.menu = async () => {
    const whole = win.spot();
    whole.innerHTML = '<button data-back class="hopc-lui"></button><div class="hopc-ngan"></div><div id="o"></div>';
    win.closed = 0;
    const el = whole.querySelector('#o'), m = win.NaotaGH.repos.panel(el, { close: () => { win.closed += 1; }, back: () => { win.back = true; } });
    await rest();
    return { el, m, hidden: () => whole.children.slice(0, 2).map((c) => c.hidden).join() };
  };
  return win;
}

test('D9: with a repository three lines, each with what is chosen now; the way back is ours inside and the menu\'s on top', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/mot-ten-kho-that-la-dai', { base_branch: 'dev' })], icon: { state: 'working', sub: 'waiting_ci' } },
    [`GET /github/branches`]: { ok: true, default: 'main', items: ['main'] } });
  const { hint } = win.NaotaGH.repos, { el, m, hidden } = await win.menu();
  assert.equal(hint(), 'mot-ten-kho-that-…');
  assert.equal(hint().length, 18);
  assert.deepEqual(lines(el), [`Chọn repository khác|${hint()}`, 'Chọn nhánh khác|dev', '|Xem tình hình']);
  assert.ok(el.querySelectorAll('.hopc-mi').every((l) => l.querySelector('svg.hopc-mui')));
  assert.ok(el.querySelector('[data-act="see"] .gh-st.gh-working svg') && hidden() === 'false,false');
  await win.press(el, 'repos');
  assert.equal(hidden(), 'true,true');
  assert.ok(el.querySelector('.hopc-lui.gh-back') && el.querySelector('.hopc-ngan'));
  has(el.querySelector('.gh-back'), 'Repo GitHub');
  assert.equal(win.document.activeElement.className, 'hopc-tim');
  await win.press(el, 'up');
  assert.equal(hidden(), 'false,false');
  await win.press(el, 'branches');
  m.destroy();
  assert.equal(hidden(), 'false,false');
  const more = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web'), repo('an/hai')], icon: { state: '' } } });
  assert.deepEqual(lines((await more.menu()).el), ['Chọn repository khác|web', 'Chọn nhánh khác|2 repo']);
  const one = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web')] } });
  assert.deepEqual(lines((await one.menu()).el), ['Chọn repository khác|web', 'Chọn nhánh khác|nhánh chính']);
});

test('D9 H2 H3 L3-4 L3-5: two groups, two-story lines; add and remove at once, in the order pressed, each on its own', async () => {
  let free;
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/cu')] },
    [`POST ${S}/repos`]: [() => new Promise((r) => { free = r; }), { ok: false, error: 'kho hỏng' }],
    [`POST ${S}/detach`]: { ok: true, detached: true } });
  const { el } = await win.menu();
  await win.press(el, 'repos');
  assert.deepEqual(el.querySelectorAll('.gh-sec').map((x) => x.textContent), ['Đang chọn', 'Repo']);
  assert.deepEqual(names(el), ['an/cu', 'an/web', 'an/hai', 'khac/ba']);
  assert.deepEqual(el.querySelectorAll('.gh-owner').map((x) => x.textContent), ['an · GitHub không còn cho thấy', 'an · đã có trên máy', 'an · không công khai', 'khac']);
  assert.ok(!el.querySelector('.gh-sel [data-act="add"]'), 'the body of a chosen line does nothing');
  await win.press(el, 'add', 'an/web');
  await win.press(el, 'add', 'an/web');
  await win.press(el, 'add', 'an/hai');
  await win.press(el, 'remove', 'an/cu');
  assert.equal(posts(win).length, 1);
  assert.deepEqual(el.querySelectorAll('.gh-busy').map((x) => x.textContent), ['Đang gỡ...', 'Đang gắn...', 'Đang gắn...']);
  assert.ok(el.querySelector('.gh-sel.is-busy'));
  has(el.querySelector('.hopc-ghim-loi'), 'đang được tải xuống máy');
  free({ ok: true, repos: [repo('an/cu'), repo('an/web')] });
  await rest();
  await rest();
  assert.deepEqual(posts(win).map((a) => a.params.add || a.params.full_name), ['an/web', 'an/hai', 'an/cu']);
  assert.deepEqual(names(el), ['an/web', 'an/hai', 'khac/ba']);
  has(el.querySelector('.hopc-ghim-loi'), 'an/hai: kho hỏng');
  assert.equal(el.querySelectorAll('.gh-busy').length, 0, 'no line stays busy');
  assert.ok(win.events.some((e) => e.type === 'naota:github-repos-changed' && e.detail.sid === 's1'));
});

test('H2 L3-5: search shows only what fits, 1,000 repositories stay quick and reachable', async () => {
  const items = Array.from({ length: 1000 }, (_x, i) => repo(`an/kho-${i}`));
  const win = await chat({ 'GET /github/repos': { ok: true, items }, [`GET ${S}`]: { ok: true, repos: [repo('an/chon')] } });
  const { el } = await win.menu();
  await win.press(el, 'repos');
  assert.equal(names(el).length, 101);
  await win.press(el, 'more');
  assert.equal(names(el).length, 201);
  const find = el.querySelector('input');
  find.value = 'KHO-999';
  const begun = process.hrtime.bigint();
  find.fire('input');
  const ms = Number(process.hrtime.bigint() - begun) / 1e6;
  assert.deepEqual(names(el), ['an/kho-999']);
  assert.ok(ms < 50, `${ms} ms`);
  find.value = 'zzz';
  find.fire('input');
  has(el.querySelector('.hopc-trong'), 'Không tìm thấy repository nào.');
});

test('D9 H1 H4: not connected leads to the connections page, unknown can be retried, more repositories on GitHub or there', async () => {
  let win = await chat({ 'GET /github/status': { ok: true, connected: false }, [`GET ${S}`]: { ok: true, repos: [] } });
  let { el, hidden, m } = await win.menu();
  has(el, 'GitHub chưa được kết nối.');
  assert.ok(el.querySelector('input').hidden && hidden() === 'false,false', 'straight to the list, the menu keeps its way back');
  await win.press(el, 'connections');
  assert.ok(win.went && win.closed === 1);
  win = await chat({ 'GET /github/status': [new Error('Failed'), ON], [`GET ${S}`]: { ok: true, repos: [] } });
  ({ el, m } = await win.menu());
  has(el, 'Chưa kiểm được kết nối GitHub.');
  has(el, 'Không gọi được máy chủ Naota.');
  await win.press(el, 'retry');
  assert.equal(el.querySelector('.gh-foot a').href, ON.install_url);
  has(el.querySelector('.gh-foot'), 'Thêm repository ở GitHub');
  const before = win.asked.length;
  win.listeners.focus.forEach((f) => f());
  await rest();
  assert.ok(win.asked.slice(before).some((a) => a.key === 'GET /github/repos' && a.params.refresh === '1'), 'back from GitHub: asked anew');
  m.destroy();
  assert.ok(!win.listeners.focus.length, 'nothing stays behind');
  win = await chat({ 'GET /github/status': { ...ON, source: 'own' }, [`GET ${S}`]: { ok: true, repos: [] } });
  ({ el } = await win.menu());
  has(el.querySelector('.gh-foot .gh-more-conn'), 'Nối thêm');
  await win.press(el, 'connections');
  assert.ok(win.went);
});

test('D9 H17 L3-6: unfinished work asks right under the line, in words, without a path; keep or detach', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web')] }, [`POST ${S}/detach`]: [
    { ok: false, error: 'ở D:/x/y', code: 'work_at_risk', risk: 'dirty', count: 2, full_name: 'an/web' },
    { ok: false, error: 'z', code: 'work_at_risk', risk: 'unpushed', count: -1 }, { ok: true }] });
  const { el } = await win.menu();
  await win.press(el, 'repos');
  await win.press(el, 'remove', 'an/web');
  has(el.querySelector('.gh-sel.is-asking .gh-ask-t'), 'chỗ sửa chưa lưu');
  assert.deepEqual(el.querySelector('.gh-ask-act').children.map((b) => `${b.className}:${b.textContent}`), ['gh-ask-keep:Để lại', 'gh-ask-go:Bỏ đi và xoá các thay đổi']);
  assert.ok(!el.textContent.includes('D:/'));
  await win.press(el, 'leave');
  assert.ok(!el.querySelector('.gh-ask') && names(el)[0] === 'an/web');
  await win.press(el, 'remove', 'an/web');
  has(el, 'GitHub chưa nhận ? commit.');
  has(el.querySelector('.gh-ask-go'), 'Cứ bỏ đi');
  await win.press(el, 'force', 'an/web');
  assert.equal(win.asked.at(-1).params.force, '1');
  assert.ok(!el.querySelector('.gh-sel'));
});

test('D4 H5: before the first message the choice, with its branch, is held and handed over, trouble said; another brain drops it', async () => {
  const win = await chat({ 'GET /github/branches': { ok: true, default: 'dev', items: ['dev', 'a/b'] },
    'POST /github/session/moi/repos': [{ ok: true, repos: [repo('khac/ba')] }, { ok: false, error: 'mất quyền' }],
    'POST /github/session/moi/base': { ok: true, repos: [repo('khac/ba', { base_branch: 'a/b' })] } }, { sid: '' });
  const { el } = await win.menu();
  await win.press(el, 'add', 'khac/ba');
  const branch = await win.menu();
  await win.press(branch.el, 'branches');
  await win.press(branch.el, 'branch', 'a/b');
  assert.equal(win.closed, 1);
  assert.equal(win.tray.querySelector('.gh-chip-br').textContent, 'a/b');
  const again = await win.menu();
  await win.press(again.el, 'repos');
  await win.press(again.el, 'add', 'an/web');
  assert.ok(!posts(win).length);
  has(win.tray, 'ba +1');
  win.state.sid = 'moi';
  const errors = await win.NaotaGH.repos.claim('moi', 'brain');
  assert.deepEqual([errors, win.said], [['an/web: mất quyền'], ['an/web: mất quyền']]);
  assert.deepEqual(posts(win).map((a) => a.key.split('/').pop()), ['repos', 'base', 'repos']);
  assert.deepEqual(win.NaotaGH.repos.attached().map((r) => r.base_branch), ['a/b']);
  win.state.sid = '';
  await win.press((await win.menu()).el, 'add', 'an/hai');
  win.state.brain = 'khac';
  assert.deepEqual(win.NaotaGH.repos.attached(), []);
  assert.deepEqual(await win.NaotaGH.repos.claim('moi', 'khac'), []);
});

test('D9 H15 H16: which repository first, the default one marked, the current one ticked, a refusal stays readable', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web'), repo('an/hai', { base_branch: 'x' })] },
    'GET /github/branches': { ok: true, default: 'main', items: ['main', 'x', 'y'] },
    [`POST ${S}/base`]: { ok: false, error: 'còn 2 commit riêng' } });
  const { el } = await win.menu();
  await win.press(el, 'branches');
  has(el.querySelector('.gh-sec'), 'Chọn repository muốn đổi nhánh');
  await win.press(el, 'repo', 'an/hai');
  has(el.querySelector('.gh-sec'), 'Các nhánh của an/hai');
  assert.ok(el.querySelector('.gh-sec .info') && win.document.activeElement.className === 'hopc-tim');
  assert.deepEqual(el.querySelectorAll('.gh-branch').map((b) => b.textContent), ['mainnhánh chính', 'x', 'y']);
  assert.deepEqual(el.querySelectorAll('.gh-branch').map((b) => !!b.querySelector('.gh-tick')), [false, true, false]);
  const find = el.querySelector('input');
  find.value = 'Y';
  find.fire('input');
  assert.equal(el.querySelectorAll('[data-act="branch"]').length, 1);
  await win.press(el, 'branch', 'y');
  has(el.querySelector('.hopc-ghim-loi'), 'còn 2 commit riêng');
  assert.equal(win.closed, 0);
  await win.press(el, 'up');
  assert.equal(el.querySelectorAll('[data-act="repo"]').length, 2, 'one step back');
  await win.press(el, 'up');
  assert.ok(el.querySelector('[data-act="branches"]'));
});

test('D10 H7 KH9: straight in the tray, cut at 44 and 28, the branch only for one repository, words for screen readers', async () => {
  const long = 'x'.repeat(60);
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo(`an/${long}`, { base_branch: 'dev' })], icon: { state: 'broken', sub: 'stuck' } } });
  const chip = win.tray.children[0], text = () => chip.querySelector('.hopc-ghim-mo').children[1].textContent;
  assert.ok(chip.id === 'ghChip' && chip.classList.contains('hopc-ghim') && chip.classList.contains('gh-chip'));
  assert.ok(text().length === 44 && text().endsWith('…'));
  win.small = true;
  win.listeners.resize.forEach((f) => f());
  assert.equal(text().length, 28);
  assert.equal(chip.querySelector('.gh-chip-br').textContent, 'dev');
  assert.equal(chip.querySelector('.hopc-ghim-mo').attrs['aria-label'], `Các repository GitHub: an/${long}. Nhánh dev`);
  assert.equal(chip.querySelector('.hopc-ghim-x').attrs['aria-label'], `Bỏ an/${long} ra khỏi cuộc chat này`);
  assert.ok(chip.querySelector('.gh-st.gh-broken') && !win.tray.classList.contains('is-two') && !win.tray.hidden);
  await win.press(win.tray, 'menu');
  assert.equal(win.menus, 1, 'the page opens its own menu');
  const two = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web', { base_branch: 'dev' }), repo('an/hai')] } });
  assert.ok(!two.tray.querySelector('.gh-chip-br'));
  has(two.tray, 'web +1');
  assert.equal(two.tray.querySelector('.hopc-ghim-x').attrs['aria-label'], 'Bỏ 2 repository ra khỏi cuộc chat này');
  const { chipText } = win.NaotaGH.repos;
  assert.deepEqual([chipText([repo('a/abcdefgh')], 5), chipText([])], ['abcd…', '']);
});

test('D4 L3-3: the x drops one by one, stops at unfinished work with the question open once in the menu, no search box in focus', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web'), repo('an/hai'), repo('khac/ba')] },
    [`POST ${S}/detach`]: [{ ok: true }, { ok: false, error: 'x', code: 'work_at_risk', risk: 'dirty', count: 1 }, { ok: false, error: 'mất mạng' }] });
  await win.press(win.tray, 'clear');
  assert.equal(win.menus, 1);
  let { el } = await win.menu();
  has(el.querySelector('.gh-ask'), 'chưa lưu');
  assert.equal(win.document.activeElement.className, 'gh-ask-keep');
  assert.deepEqual(win.NaotaGH.repos.attached().map((r) => r.full_name), ['an/hai', 'khac/ba']);
  ({ el } = await win.menu());
  assert.ok(!el.querySelector('.gh-ask') && el.querySelector('[data-act="repos"]'));
  await win.press(win.tray, 'clear');
  assert.deepEqual([win.said, win.menus], [['mất mạng'], 1]);
  assert.ok(!win.tray.children[0].classList.contains('is-busy'));
});

test('D5: late answers for another chat are dropped; an empty chat has no chip; the page\'s events come on window', async () => {
  let free;
  const win = await chat({ [`GET ${S}`]: () => new Promise((r) => { free = r; }), 'GET /github/session/s2': { ok: true, repos: [] } });
  win.state.sid = 's2';
  win.dispatchEvent({ type: 'naota:sessions-changed' });
  await rest();
  free({ ok: true, repos: [repo('an/web')] });
  await rest();
  assert.ok(win.tray.hidden && !win.tray.children.length);
  assert.ok(!Object.keys(win.document.on).length);
});

test('H6: the same list for a project: names in, whole list saved, a refusal keeps the old one', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [] } });
  const saved = [], el = win.spot();
  const it = win.NaotaGH.repos.picker(el, { brain: 'brain', names: ['an/web'], saveAll: async (n) => {
    saved.push(n);
    return n.length > 2 ? { ok: false, error: 'khac/ba: không có quyền' } : { ok: true };
  } });
  await it.ready;
  await win.press(el, 'add', 'an/hai');
  await win.press(el, 'add', 'khac/ba');
  assert.deepEqual(saved, [['an/web', 'an/hai'], ['an/web', 'an/hai', 'khac/ba']]);
  assert.equal(el.querySelector('.hopc-ghim-loi').textContent, 'khac/ba: không có quyền');
  await win.press(el, 'remove', 'an/web');
  assert.deepEqual(saved.at(-1), ['an/hai']);
});

async function table(more) {
  const row = (name, on, extra) => ({ full_name: name, chats: on ? 3 : 0, auto_merge: on, review: { on, provider: '' }, ...extra });
  const items = [row('shop/web', true), row('shop/app', false)];
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [] }, 'GET /github/local': [{ ok: true, items }, { ok: true, items }, { ok: true, items: items.slice(1) }], ...more });
  const slot = win.spot();
  await win.NaotaGH.repos.cardRow(slot);
  await win.press(slot, 'table');
  return win;
}

test('D8 H27 KH10: the table: title with the number and (i), lines, switch, dimmed when merging is off', async () => {
  const win = await table(), box = win.box();
  assert.deepEqual([win.top().title, win.top().width], ['Repo đã tải về bộ não này (2)', 720]);
  assert.ok(win.top().info.includes('chỉ xoá bản sao trên máy'));
  const [one, two] = box.querySelectorAll('.gh-rlist .gh-rrow');
  assert.equal(one.querySelector('.gh-rti').textContent, 'shop/web');
  assert.equal(one.querySelector('.gh-rown').textContent, 'shop/');
  for (const word of ['Có 3 cuộc trò chuyện', 'Tự merge ngay khi CI xanh', 'Đang bật review chéo']) has(one.querySelector('.gh-rmeta'), word);
  assert.equal(one.querySelectorAll('.gh-on').length, 2);
  has(two, 'Tự gộp đang tắt');
  assert.ok(two.classList.contains('off') && !one.classList.contains('off') && !two.querySelector('.gh-on'));
  assert.equal(one.querySelector('.gh-sw').attrs['aria-checked'], 'true');
  assert.ok(one.querySelector('.gh-rav svg') && one.querySelector('.gh-dots'));
});

test('D8: the sheet lies over the table, starts at the first entry, and Escape, shade and x close it alone', async () => {
  const win = await table(), sheet = () => win.document.body.querySelector('.gh-sheet-scrim');
  const key = (name) => { const e = { key: name, preventDefault() {}, stopImmediatePropagation() { e.stopped = true; } }; [...win.listeners.keydown || []].forEach((f) => f(e)); return e; };
  await win.press(win.box(), 'sheet', 0);
  assert.equal(win.modals.length, 1);
  assert.equal(sheet().querySelector('.gh-sheet-h b').textContent, 'shop/web');
  assert.deepEqual(sheet().querySelectorAll('.gh-mi').map((b) => b.textContent), ['Lệnh kiểm', 'Duyệt chéo', 'Con số', 'Gỡ khỏi bộ não']);
  assert.equal(sheet().querySelector('.gh-mi.danger svg').attrs['data-i'], 'trash-2');
  assert.equal(win.document.activeElement.textContent, 'Lệnh kiểm');
  key('Tab');
  assert.equal(win.document.activeElement.textContent, 'Duyệt chéo');
  assert.ok(key('Escape').stopped && !sheet() && win.modals.length === 1 && !win.listeners.keydown.length);
  await win.press(win.box(), 'sheet', 0);
  sheet().fire('click');
  assert.ok(!sheet());
  await win.press(win.box(), 'sheet', 0);
  await win.press(sheet(), 'close');
  assert.ok(!sheet() && win.box().querySelector('.gh-rlist'));
});

test('D4 D8 H18: taking a repository out is asked through the page, a refusal stays in the table, then the line and the number go', async () => {
  const win = await table({ 'POST /github/local/remove': [{ ok: false, error: 'còn việc dở ở naota/x' }, { ok: true, removed: 'shop/web', github_untouched: true }] });
  const remove = async () => { await win.press(win.box(), 'sheet', 0); await win.press(win.document.body.querySelector('.gh-sheet'), 'item', 3); };
  win.yes = false;
  await remove();
  assert.ok(win.asks[0].startsWith('Xoá shop/web khỏi máy này?') && !posts(win).length);
  win.yes = true;
  await remove();
  has(win.box().querySelector('.khoa-ghi'), 'naota/x');
  await remove();
  assert.equal(win.top().title, 'Repo đã tải về bộ não này (1)');
  assert.deepEqual([win.box().querySelectorAll('.gh-rrow').length, win.modals.length], [1, 1]);
});

test('L2-C1: every picture of the page carries hopc-hinh, in the chip, the menu, the lists, the table and the icon', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web', { base_branch: 'dev' })], icon: { state: 'ready' } },
    'GET /github/branches': { ok: true, default: 'main', items: ['main', 'dev'] } });
  const all = (el, least) => {
    const pictures = el.querySelectorAll('svg').filter((s) => s.attrs.viewBox);      // the others are icon() of the page
    assert.ok(pictures.length >= least && pictures.every((s) => s.classList.contains('hopc-hinh')), pictures.map((s) => s.className).join());
  };
  all(win.tray, 4);
  assert.ok(win.tray.querySelector('.hopc-ghim-x svg.hopc-hinh') && win.tray.querySelector('.gh-chip-br svg.hopc-hinh'));
  const { el } = await win.menu();
  all(el, 6);
  assert.ok(el.querySelector('svg.hopc-mui'), 'its own class stays');
  await win.press(el, 'branches');
  all(el, 4);
  assert.ok(el.querySelector('svg.gh-tick'));
  await win.press(el, 'up');
  await win.press(el, 'repos');
  all(el, 3);
  const shown = await table();
  all(shown.box(), 4);
});

test('L2-C2: number of chats, merging and review stand side by side in the line, also after the switch', async () => {
  const win = await table(), at = () => win.box().querySelectorAll('.gh-rmeta')[0].children.map((c) => `${c.tagName} ${c.className} ${c.textContent.trim()}`);
  const want = ['SPAN  Có 3 cuộc trò chuyện', 'SPAN gh-on Tự merge ngay khi CI xanh', 'SPAN gh-on Đang bật review chéo'];
  assert.deepEqual(at(), want);
  const [first] = win.box().querySelectorAll('.gh-rrow');
  await win.press(first, 'auto');
  assert.deepEqual(at().slice(0, 1), want.slice(0, 1));
  assert.ok(first.querySelector('.gh-rmeta').children.length >= 3);
});

test('L2-C3: opening the GitHub menu of a chat with a repository puts the keyboard on its first line, coming back too', async () => {
  const win = await chat({ [`GET ${S}`]: { ok: true, repos: [repo('an/web')] } }), { el } = await win.menu();
  const first = () => win.document.activeElement === el.querySelectorAll('.hopc-mi')[0] && el.querySelectorAll('.hopc-mi')[0].dataset.act === 'repos';
  assert.ok(first());
  await win.press(el, 'repos');
  assert.ok(!first());
  await win.press(el, 'up');
  assert.ok(first());
});

test('L2-C5: nothing between a name and its (i), anywhere', () => {
  for (const name of fs.readdirSync(path.join(__dirname, '..', '..', 'dashboard')).filter((f) => f.endsWith('.js'))) {
    const code = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', name), 'utf8');
    assert.ok(!/\s\$\{(?:info \? )?app\.info\(/.test(code) && !/ \$\{info \?/.test(code), name);
  }
});

test('D3: the style file adds only what the page lacks and takes its colors from the page', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'github.css'), 'utf8').replace(/\/\*[^]*?\*\//g, '');
  for (const m of css.matchAll(/var\(--([\w-]+)\)/g)) assert.ok(['accent-ink'].includes(m[1]), m[1]);
  assert.ok(!/#[0-9a-f]{3,6}\b(?![^{]*\{)/i.test(css));
  for (const rule of css.matchAll(/([^{};]+)\{/g)) {
    for (const part of rule[1].split(',')) assert.ok(/ngh-|\[hidden\]|:focus-visible|^\s*\.gh-card \.khoa-ghi\s*$/.test(part), `${part} is the page's own class`);
  }
});

run();
