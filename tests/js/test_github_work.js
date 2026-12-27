/* Icon, panel and repository settings (xem-va-duyet-github.md; D8, D11, D12 of loi-noi.md). */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const { page, rest, test, run } = require('./github_dom.js');

const S = '/github/session/s1';
const job = (more) => ({ full_name: 'an/web', branch: 'naota/x', head_sha: 'h', pr_number: 3, pr_url: 'https://github.com/an/web/pull/3',
  exec: 'done', ci: 'green', integ: 'ready', post_merge: '', stuck_reason: '', fix_rounds: 0, merge_block: [], checks_summary: [], gate: {},
  merging: false, reviewing: false, review_open: [], review_on: false, ...more });
const answer = (...work) => ({ ok: true, icon: {}, work, queue: [] });
const FOUND = [{ file: 'gia.js', line: 4, problem: 'giá <âm>', scenario: 'giảm 100%' }];
const has = (el, word) => assert.ok(el.textContent.includes(word), `${word} not in ${el.textContent}`);
const lacks = (el, word) => assert.ok(!el.textContent.includes(word), `${word} in ${el.textContent}`);

async function panel(replies) {
  const win = page({ 'GET /github/reviewers': { ok: true, items: [{ provider: 'groq', label: 'Groq (llama)' }] }, ...replies });
  await win.NaotaGH.work.openPanel('s1');
  await rest();
  return win;
}

test('D2 D12 H1 H2 XD5: four shapes, classes, words with a dot between, number; nothing without a job', () => {
  const win = page(), { iconHtml, iconText } = win.NaotaGH.work;
  const show = (icon, picture) => { const el = win.spot(); el.innerHTML = iconHtml(icon, picture); return el.children[0]; };
  const shapes = ['working', 'ready', 'merged', 'broken'].map((state) => show({ state }).querySelector('svg').children.map((c) => c.attrs.d || c.attrs.cx).join());
  assert.equal(new Set(shapes).size, 4);
  assert.equal(show({ state: 'broken', sub: 'stuck' }).className, 'gh-st gh-broken gh-sub-stuck');
  assert.equal(show({ state: 'merged', merged_warning: true }).className, 'gh-st gh-merged gh-warn');
  assert.equal(iconText({ state: 'broken', sub: 'stuck' }), 'Cần sửa lại · đang kẹt');
  assert.equal(iconText({ state: 'merged', merged_warning: true }), 'Đã gộp · phần kiểm sau khi merge bị đỏ');
  assert.equal(show({ state: 'working', running: 2 }).querySelector('b').textContent, '2');
  assert.ok(!show({ state: 'working', running: 1 }).querySelector('b') && !show({ state: 'ready' }, true).attrs.role);
  for (const none of [null, {}, { state: '' }, { state: '<b>' }]) assert.equal(iconHtml(none), '');
});

test('D12 H2 H3 L3-12: straight in the line, one question for the list, no double icons, a late answer loses, a press opens the panel only', async () => {
  let slow;
  const win = page({ 'GET /github/icons': [() => new Promise((r) => { slow = r; }), { ok: true, icons: { a: { state: 'ready' } } }, { ok: true, icons: { b: { state: 'broken' } } }],
    'GET /github/session/a': answer(), 'GET /github/reviewers': { ok: true, items: [] } });
  const list = win.spot();
  list.innerHTML = '<div data-sid="a"></div><div data-sid="b"></div><div data-sid="a"></div>';
  let opened = 0;
  list.addEventListener('click', () => { opened += 1; });
  win.NaotaGH.work.decorate(list);
  await rest();
  win.NaotaGH.work.decorate(list);
  await rest();
  assert.equal(win.asked[0].params.sids, 'a,b');
  slow({ ok: true, icons: {} });
  await rest();
  win.NaotaGH.work.decorate(list);
  assert.deepEqual(list.children.map((l) => l.children.map((c) => c.className).join()), ['gh-st gh-ready', '', 'gh-st gh-ready']);
  assert.ok(list.children[0].classList.contains('has-gh') && !list.children[1].classList.contains('has-gh'));
  assert.ok(list.querySelector('.gh-st').fire('keydown', { key: 'Enter' }).stopped);
  await rest();
  has(win.box().querySelector('.mdon-trong'), 'GitHub chưa nhận gì từ cuộc trò chuyện này.');
  win.closeModal();
  assert.equal(opened, 0);
  await win.tick(30000);
  assert.equal(list.querySelectorAll('.gh-st').length, 1);
  assert.ok(list.children[1].classList.contains('has-gh') && !list.children[0].classList.contains('has-gh'));
});

test('D11 H5: which buttons fit, in the order of the page', () => {
  const { buttonsOf } = page().NaotaGH.work;
  const is = (more, want) => assert.deepEqual(buttonsOf(job(more)), want.split(' ').filter(Boolean), JSON.stringify(more));
  is({}, 'see merge review');
  is({ integ: 'merge_failed' }, 'see merge review');
  is({ integ: 'pr_open', ci: 'no_ci' }, 'see merge review');
  is({ integ: 'pr_open', ci: 'pending' }, 'see review');
  is({ integ: 'merge_failed', ci: 'red' }, 'see review');
  is({ merging: true }, 'see');
  is({ reviewing: true, review_open: FOUND }, 'see');
  is({ review_open: FOUND, gate: { ship_failed: {} } }, 'see fix skip review push');
  is({ gate: { ship_failed: {} }, integ: 'no_pr', pr_number: 0 }, 'push');
  is({ integ: 'merged', review_open: FOUND }, 'see');
  is({ integ: 'no_pr', pr_number: 0, ci: 'none' }, '');
});

test('D11 H4 H6 L3-9: a job as on the page, line by line; outside text escaped, only web links; the next jobs below', async () => {
  const checks = [{ name: 'test <x>', conclusion: 'success', url: 'https://github.com/r/1' }, { name: 'lint', conclusion: 'failure', url: 'javascript:alert(1)' }, { name: 'build', conclusion: 'pending' }];
  const work = [job({ stuck_reason: 'hết <quyền>', fix_rounds: 2, checks_summary: checks, review_open: FOUND, gate: { ship_failed: {} },
    merge_block: [{ path: 'ci.yml', line: 0, kind: 'sửa file CI' }, { path: 'a.py', line: 3, kind: 'bỏ qua' }] }), job({ full_name: 'an/hai', integ: 'merged', ci: 'pending', post_merge: 'red' })];
  const win = await panel({ [`GET ${S}`]: { ...answer(...work), queue: [{ id: 4, text: 'đổi màu' }] }, [`POST ${S}/next`]: { ok: false, error: 'đã bắt đầu' } });
  const box = win.box(), [one, two] = box.querySelectorAll('.gh-detail-body .gh-row');
  assert.deepEqual([win.top().title, win.top().width], ['GitHub của cuộc trò chuyện này', 640]);
  assert.deepEqual(one.children.map((c) => c.className || c.tagName), ['gh-row-head', 'gh-row-state', 'khoa-ghi', 'khoa-ghi', 'gh-checks', 'gh-findings', 'khoa-phieu-lam1']);
  assert.ok(one.querySelector('.gh-row-head b').textContent === 'an/web' && one.querySelector('.gh-row-head code').textContent === 'naota/x');
  assert.equal(one.querySelector('.gh-row-state').textContent, 'CI đạt · gộp được rồi · Sửa 2 vòng');
  assert.equal(one.children[3].textContent, 'Cần một người xem trước khi merge: ci.yml (sửa file CI), a.py:3 (bỏ qua)');
  assert.deepEqual(one.querySelectorAll('.gh-chk').map((c) => `${c.className} ${c.textContent}`), ['gh-chk gh-chk-success test <x> · success', 'gh-chk gh-chk-failure lint · failure', 'gh-chk gh-chk-pending build · pending']);
  has(one.querySelector('.gh-findings b'), 'Review chéo thấy 1 chỗ:');
  has(one.querySelector('.gh-findings li'), 'gia.js:4 giá <âm> (giảm 100%)');
  assert.deepEqual(one.querySelectorAll('.khoa-phieu-lam1 .s-btn').map((b) => b.textContent), ['Sửa giúp các lỗi này', 'Đẩy lần nữa']);
  has(one.querySelector('a.s-btn-ghost'), 'Xem PR #3');
  assert.equal(one.querySelector('.gh-rv-now option').textContent, 'Model của cuộc chat');
  assert.equal(two.querySelector('.gh-row-state').textContent, 'đã gộp · phần kiểm sau khi merge bị đỏ');
  assert.ok(box.querySelectorAll('a').every((a) => /^https:/.test(a.href) && a.attrs.rel.includes('noopener')));
  has(box.querySelector('.gh-queue .gh-local-head'), 'Việc tiếp theo, làm khi PR đã được merge');
  has(box.querySelector('.gh-queue .gh-local-row .gh-local-meta'), 'đổi màu');
  await win.press(box, 'drop', 4);
  has(box, 'đã bắt đầu');
});

test('L2-B4: a review that did not see everything says so in the panel, for that commit only', async () => {
  const gate = { review_head: 'h', review_partial: { unread: 2, skipped: 1 } };
  const win = await panel({ [`GET ${S}`]: answer(job({ gate }), job({ full_name: 'an/hai', gate: { ...gate, review_head: 'cu' } }), job({ full_name: 'an/ba' })) });
  const [one, two, three] = win.box().querySelectorAll('.gh-row');
  assert.equal(one.querySelector('.khoa-phu').textContent, 'Duyệt chéo chưa đọc hết: 2 file dài bị cắt bớt, 1 file bỏ qua.');
  assert.ok(!two.querySelector('.khoa-phu') && !three.querySelector('.khoa-phu'));
});

test('error case: no network in the panel is said in words and can be retried', async () => {
  const win = await panel({ [`GET ${S}`]: [new Error('Failed to fetch'), answer(job())] });
  has(win.box().querySelector('.khoa-ghi'), 'Không gọi được máy chủ Naota.');
  await win.press(win.box(), 'retry');
  has(win.box(), 'an/web');
});

test('D11 H7 H8 L3-1: under way is said at the end of the buttons, the result too; 3 seconds while busy, 30 otherwise; leaving stops the clock', async () => {
  let free;
  const win = await panel({ [`GET ${S}`]: [answer(job()), answer(job({ integ: 'merge_failed' })), answer(job({ reviewing: true })), answer(job({ integ: 'merged' }))],
    [`POST ${S}/merge`]: () => new Promise((r) => { free = r; }), [`POST ${S}/review`]: { ok: true, started: true, reviewer: 'Groq (llama)' } });
  const said = () => win.box().querySelector('.khoa-phieu-lam1 .khoa-tin').textContent;
  assert.deepEqual(win.timers.map((x) => x.ms), [30000]);
  win.box().querySelector('[data-act="merge"]').fire('click');
  await rest();
  assert.ok(said().startsWith('Merge đang chạy...') && win.box().querySelector('[data-act="merge"]').disabled);
  assert.deepEqual(win.timers.map((x) => x.ms), [3000]);
  free({ ok: false, error: 'kho đòi duyệt' });
  await rest();
  assert.equal(said(), 'kho đòi duyệt');
  assert.ok(!win.box().querySelector('[data-act="merge"]').disabled && win.events.some((e) => e.type === 'naota:github-panel-changed'));
  const pick = win.box().querySelector('select');
  pick.value = 'groq';
  pick.fire('change');
  await win.press(win.box(), 'review');
  assert.deepEqual(win.asked.find((a) => a.key.endsWith('/review')).params, { full_name: 'an/web', provider: 'groq' });
  assert.ok(said().startsWith('Đang review chéo...'));
  await win.tick(3000);
  has(win.box(), 'đã gộp');
  assert.equal(said(), 'Groq (llama) vào review rồi. Lát nữa kết quả hiện trong chat.');
  win.closeModal();
  assert.ok(!win.timers.length);
});

test('H17 L3-8 example 5: the switch goes back and says why when the server did not take it', async () => {
  const win = page({ 'POST /github/local/automerge': [new Error('x'), { ok: true, auto_merge: false }] });
  const state = win.spot(), box = win.spot(), row = { full_name: 'an/web', auto_merge: true, review: { on: false } };
  win.NaotaGH.work.cells(state, box, row, 'brain');
  has(state, 'Tự merge ngay khi CI xanh');
  await win.press(box, 'auto');
  assert.equal(box.querySelector('.gh-sw').attrs['aria-checked'], 'true');
  has(state.querySelector('.khoa-ghi'), 'Không gọi được máy chủ Naota.');
  assert.equal(row.auto_merge, true);
  await win.press(box, 'auto');
  assert.equal(row.auto_merge, false);
  assert.equal(state.textContent.trim(), 'Tự gộp đang tắt');
  assert.deepEqual(win.asked.at(-1).params, { brain: 'brain', full_name: 'an/web', on: '0' });
});

test('D8 H18: check commands: a backslash at the end of each line of one command, kept when saving fails, back to the table once saved', async () => {
  const checks = [{ name: 'a', run: 'cd x\nnpm test' }, { name: 'b', run: 'pytest \\\n -q' }];
  const auto = { ok: true, custom: false, checks, suggested: checks };
  const win = page({ 'GET /github/local/checks': auto, 'POST /github/local/checks': [{ ok: false, error: 'quá dài' }, auto, { ...auto, custom: true }] });
  let back = 0;
  const open = () => win.NaotaGH.work.openChecks({ full_name: 'an/web' }, 'brain', () => { back += 1; }).ready;
  await open();
  const box = win.box(), area = () => box.querySelector('textarea.gh-checks-box');
  assert.deepEqual([win.top().title, win.top().width], ['Các lệnh kiểm của an/web', 640]);
  assert.equal(area().value, 'cd x \\\nnpm test\npytest \\\n -q');
  has(box.querySelector('.khoa-phu'), 'rút từ CI của repository');
  assert.ok(box.querySelector('.dong-truong label .info'));
  assert.deepEqual(box.querySelector('.khoa-phieu-lam1').children.map((b) => `${b.className}:${b.textContent}`), ['s-btn:Lưu lại', 's-btn-ghost:Dùng lại danh sách tự đọc ra', 's-btn-ghost:Thôi']);
  area().value = 'z';
  await win.press(box, 'save');
  has(box.querySelector('.khoa-tin'), 'quá dài');
  assert.equal(area().value, 'z');
  await win.press(box, 'reset');
  assert.equal(win.asked.at(-1).params.reset, '1');
  assert.ok(area().value.startsWith('cd x') && !back);
  await win.press(box, 'save');
  assert.deepEqual([back, win.modals.length], [1, 0]);
  await open();
  await win.press(win.box(), 'back');
  assert.equal(back, 2);
});

test('D8 H19: switch and model count only once saved; a pinned model that is gone still shows; a refusal changes nothing', async () => {
  const win = page({ 'GET /github/reviewers': { ok: true, items: [{ provider: 'groq', label: 'Groq (llama)' }] },
    'POST /github/local/review': [{ ok: false, error: 'hỏng' }, { ok: true, review: { on: true, provider: 'groq' } }] });
  const row = { full_name: 'an/web', review: { on: false, provider: 'cu' } };
  let back = 0;
  await win.NaotaGH.work.openReview(row, 'brain', () => { back += 1; }).ready;
  const box = win.box(), sw = () => box.querySelector('.gh-rv-line .gh-sw').attrs['aria-checked'];
  assert.deepEqual([win.top().title, win.top().width], ['Review chéo cho an/web', 560]);
  has(box, 'cu (hiện không dùng được)');
  assert.equal(box.querySelector('select').value, 'cu');
  assert.equal(box.querySelectorAll('option')[0].textContent, 'Model của cuộc chat');
  await win.press(box, 'on');
  const pick = box.querySelector('select');
  pick.value = 'groq';
  pick.fire('change');
  assert.ok(sw() === 'true' && !win.asked.some((a) => a.key.startsWith('POST')) && row.review.on === false);
  await win.press(box, 'save');
  has(box.querySelector('.khoa-tin'), 'hỏng');
  assert.ok(sw() === 'true' && row.review.on === false && back === 0);
  await win.press(box, 'save');
  assert.deepEqual([row.review, back], [{ on: true, provider: 'groq' }, 1]);
  await win.NaotaGH.work.openReview(row, 'brain', () => { back += 1; }).ready;
  await win.press(win.box(), 'on');
  await win.press(win.box(), 'back');
  assert.ok(row.review.on && back === 2, 'Thôi drops what was not saved');
});

test('D8 H20: the numbers, or that there are none yet', async () => {
  const win = page({ 'GET /github/local/metrics': { ok: true, rows: [{ engine: 'codex', model: 'gpt-5', jobs: 12, first_push_green_pct: 75,
    avg_fix_rounds: 0.5, review_findings: 3, avg_minutes: 12.5 }] } });
  let back = 0;
  await win.NaotaGH.work.openNumbers({ full_name: 'an/web' }, () => { back += 1; }).ready;
  assert.deepEqual([win.top().title, win.top().width], ['Số đo của từng model: an/web', 680]);
  assert.ok(win.top().info);
  assert.deepEqual(win.box().querySelectorAll('.gh-table-wrap .gh-table td').map((c) => c.textContent), ['codex · gpt-5', '12', '75%', '0.5', '3', '12.5']);
  assert.equal(win.box().querySelectorAll('th')[1].textContent, 'Số việc');
  await win.press(win.box(), 'back');
  assert.equal(back, 1);
  assert.ok(win.NaotaGH.work.numbersHtml([]).includes('chưa có việc nào được merge'));
  lacks(win.spot(), 'x');
});

run();
