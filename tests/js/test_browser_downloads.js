// The Downloads panel, driven like a person would.
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const { makeWindow, settle, test, runAll } = require('./browser_fake_dom.js');

const NOW = Date.now() / 1000;
const file = (name, more) => ({ path: `attachments/browser/2026-12-23/${name}`, name, size: 2048, mtime: NOW, in_use: false, ...more });

async function panel(files, more) {
  const server = { files, scan_complete: true, auto: 0, calls: [], offline: false, hold: null, ...more };
  const answer = (data, ok = true) => ({ ok, json: async () => data });
  const window = makeWindow(['browser-kit.js', 'browser-downloads.js'], {
    fetch: async (path, options) => {
      const body = options.body && JSON.parse(options.body);
      server.calls.push([path, body]);
      if (server.offline) throw new TypeError('Failed to fetch');
      if (server.fail) return answer({ ok: false, error: '<b>nope</b>', code: 'x' }, false);
      if (server.hold) await server.hold(body);
      if (path.endsWith('delete')) { const gone = body.paths.filter((p) => p !== server.locked); server.files = server.files.filter((f) => !gone.includes(f.path)); return answer({ ok: true, deleted: gone, freed_bytes: 1, refused: body.paths.filter((p) => p === server.locked) }); }
      if (path.endsWith('auto-clean')) { server.auto = body.days; return answer({ ok: true, auto_clean_days: body.days }); }
      if (path.endsWith('cleanup')) {
        const all = server.files.filter((f) => !body.older_than_days || f.mtime < NOW - body.older_than_days * 86400);
        const go = all.filter((f) => !f.in_use && (!body.only || body.only.includes(f.path)));
        const reply = { ok: true, files: go, freed_bytes: go.length * 2048, kept_in_use: all.length - all.filter((f) => !f.in_use).length, scan_complete: true };
        if (body.dry_run === false) { reply.deleted = go.length; server.files = server.files.filter((f) => !go.includes(f)); }
        return answer(reply);
      }
      return answer({ ok: true, files: server.files, total_bytes: server.files.length * 2048, scan_complete: server.scan_complete, auto_clean_days: server.auto, folder: 'attachments/browser' });
    },
    NaotaOpenFiles: (path) => server.calls.push(['open', path]),
  });
  const box = window.document.createElement('div');
  window.document.body.append(box);
  const host = { brain: 'shop', narrow: () => false, toasts: [], views: [], closed: 0, toast: (text, o) => host.toasts.push([text, !!o.error]), close: () => { host.closed += 1; }, view: (name) => host.views.push(name) };
  const handle = window.NaotaBrowserDownloads.open(box, host);
  await settle();
  return { window, box, host, server, handle, posts: (end) => server.calls.filter(([p]) => p.endsWith(end)) };
}

test('H15 L3-1 days, kinds, size, time, in use, open; head and foot are complete', async () => {
  const old = new Date(2026, 10, 1, 20, 48).getTime() / 1000;
  const p = await panel([file('a.xlsx', { in_use: true }), file('b.pdf', { mtime: NOW - 86400 }), file('c.zip', { mtime: old })]);
  assert.match(p.box.seen, /^File đã tải 3 file, 6 KB Dọn file Hôm nay a\.xlsx 2 KB · \d\d:\d\d Đang dùng Hôm qua b\.pdf 2 KB · \d\d:\d\d 01-11 c\.zip 2 KB · 20:48 Tự xoá file đã quá 30 ngày Khi công tắc này bật.* attachments\/browser$/);
  assert.deepStrictEqual(p.box.querySelectorAll('.nbd-row').map((r) => r.get('.nb-ic').dataset.icon), ['file-spreadsheet', 'file-text', 'file']);
  assert.strictEqual(p.box.get('.nbd-auto').children.at(-1).getAttribute('role'), 'switch'); // at the right edge
  p.box.press('Mở ra a.xlsx');
  assert.deepStrictEqual(p.server.calls.at(-1), ['open', file('a.xlsx').path]);
  p.box.press('Đóng lại');
  assert.strictEqual(p.host.closed, 1);
  p.window.language.now = 'en';
  p.handle.again();
  assert.match(p.box.seen, /01\/11/);
});

test('loi-noi D sizes: whole KB, at least one; MB with one decimal at most; never GB', async () => {
  const { size } = (await panel([])).window.NaotaBrowserKit;
  assert.deepStrictEqual([0, 1, 1535, 1536, 48000, 1048576, 1048576 * 5.94, 1048576 * 2048].map(size), ['1 KB', '1 KB', '1 KB', '2 KB', '47 KB', '1 MB', '5,9 MB', '2.048 MB']);
});

test('H16 L3-1 nothing yet; notes not all read; offline keeps the list on screen', async () => {
  const empty = await panel([]);
  assert.match(empty.box.seen, /Ở đây chưa có file\. Tải gì từ trang web về/);
  assert.strictEqual(empty.box.buttons('Dọn file').length, 0);
  const p = await panel([file('a.csv')], { scan_complete: false });
  assert.match(p.box.seen, /Brain nhiều ghi chú quá, Naota đọc không hết/);
  p.server.offline = true;
  await p.handle.refresh();
  assert.match(p.box.seen, /a\.csv/);
  assert.deepStrictEqual(p.host.toasts, [['Mất kết nối tới Naota, thử lại sau.', true]]);
  const lost = await panel([], { offline: true });
  assert.match(lost.box.get('.nb-risk').seen, /Mất kết nối tới Naota/);
  lost.server.offline = false;
  lost.handle.refresh();
  await settle();
  assert.match(lost.box.seen, /Ở đây chưa có file/);
});

test('L3-2 200 rows are drawn and the rest is counted; the total is of all files', async () => {
  const p = await panel(Array.from({ length: 2000 }, (_, i) => file(`f${i}.csv`)));
  assert.strictEqual(p.box.querySelectorAll('.nbd-file').length, 200);
  assert.match(p.box.seen, /2\.000 file.*Còn 1\.800 file nữa, xem ở trang Tài liệu/);
});

test('H8 deleting asks under the row, can keep, warns when in use, refused is told', async () => {
  const p = await panel([file('a.csv'), file('b.csv', { in_use: true }), file('c.csv')], { locked: file('c.csv').path });
  p.box.press('Xoá đi a.csv');
  assert.match(p.box.querySelectorAll('.nbd-file')[0].seen, /Xoá hẳn file này khỏi brain\? Giữ lại Xoá đi$/);
  p.box.press('Giữ lại');
  assert.strictEqual(p.box.querySelectorAll('.nbd-ask').length, 0);
  p.box.press('Xoá đi a.csv');
  p.box.press('Xoá đi b.csv');
  assert.strictEqual(p.box.querySelectorAll('.nbd-ask').length, 1); // one question at a time
  assert.match(p.box.get('.nbd-ask').seen, /đang được một ghi chú hoặc project dùng/);
  const sure = p.box.get('.nbd-ask').press('Xoá đi');
  sure.click();
  sure.click();
  await settle();
  assert.deepStrictEqual(p.posts('delete'), [['/browser/downloads/delete', { brain: 'shop', paths: [file('b.csv').path] }]]);
  assert.doesNotMatch(p.box.seen, /b\.csv/);
  p.box.press('Xoá đi c.csv');
  p.box.get('.nbd-ask').press('Xoá đi');
  await settle();
  assert.deepStrictEqual(p.host.toasts, [['File này xoá không được.', true]]);
});

test('H10 H12 H13 clean-up: 30 first, preview, only what was shown, report, back to the list', async () => {
  const old = (n, days, more) => file(n, { mtime: NOW - days * 86400, ...more });
  const p = await panel([file('new.csv'), old('w.csv', 8), old('m.csv', 31), old('q.csv', 95), old('used.csv', 95, { in_use: true })]);
  p.box.press('Dọn file');
  await settle();
  assert.deepStrictEqual(p.host.views, ['clean']);
  assert.strictEqual(p.box.get('.nbd-age[aria-pressed="true"]').seen, 'Cũ quá 30 ngày');
  assert.match(p.box.seen, /^Dọn bớt file đã tải Cũ quá 7 ngày Cũ quá 30 ngày Cũ quá 90 ngày Mọi file Sẽ xoá 2 file, dọn được 4 KB\. Giữ lại 1 file còn đang được dùng\. Hiện 2 file Huỷ bỏ Xoá hết 2 file$/);
  p.box.press('Hiện 2 file');
  assert.match(p.box.seen, /m\.csv 2 KB q\.csv 2 KB/);
  p.box.press('7 ngày');
  await settle();
  p.server.files.push(old('late.csv', 95));
  p.box.press('Xoá hết 3 file').click();
  await settle();
  const last = p.posts('cleanup').at(-1)[1];
  assert.deepStrictEqual([last.dry_run, last.older_than_days, last.only.length], [false, 7, 3]);
  assert.strictEqual(p.posts('cleanup').filter(([, b]) => b.dry_run === false).length, 1);
  assert.deepStrictEqual(p.host.toasts, [['Đã xoá 3 file, dọn được 6 KB', false]]);
  assert.deepStrictEqual(p.host.views, ['clean', 'list']);
  assert.match(p.box.seen, /new\.csv.*late\.csv/);
});

test('loi-noi F3 a file that became used is kept: the toast tells what was really deleted, nothing else', async () => {
  const p = await panel([file('a.csv'), file('b.csv')]);
  p.box.press('Dọn file');
  p.box.press('Mọi file');
  await settle();
  p.server.files[1].in_use = true;
  p.box.press('Xoá hết 2 file');
  await settle();
  assert.deepStrictEqual(p.host.toasts, [['Đã xoá 1 file, dọn được 2 KB', false]]);
  assert.match(p.box.seen, /1 file, 2 KB.*b\.csv/);
});

test('H10 the answer for an age chosen before is dropped when it comes late', async () => {
  const release = {};
  const p = await panel([file('a.csv', { mtime: NOW - 40 * 86400 })]);
  p.server.hold = (body) => (body.older_than_days === 30 ? new Promise((go) => { release.now = go; }) : null);
  p.box.press('Dọn file');
  await settle();
  p.box.press('90 ngày');
  await settle();
  release.now();
  await settle();
  assert.match(p.box.seen, /Không có file nào cần xoá\. Huỷ bỏ$/);
});

test('H14 L3-7 the switch: one request for many presses; failing leaves it as it was', async () => {
  const p = await panel([file('a.csv')]);
  const toggle = p.box.get('button[role="switch"]');
  assert.strictEqual(toggle.getAttribute('aria-checked'), 'false');
  toggle.click(); toggle.click(); toggle.click();
  await settle();
  assert.deepStrictEqual(p.posts('auto-clean'), [['/browser/downloads/auto-clean', { brain: 'shop', days: 30 }]]);
  assert.strictEqual(toggle.getAttribute('aria-checked'), 'true');
  p.server.fail = true;
  toggle.click();
  await settle();
  assert.strictEqual(toggle.getAttribute('aria-checked'), 'true');
  p.server.fail = false;
  toggle.click();
  await settle();
  assert.strictEqual(toggle.getAttribute('aria-checked'), 'false');
});

test('L3-7 a failed clean-up keeps the choice and works on the next press', async () => {
  const p = await panel([file('a.csv')]);
  p.box.press('Dọn file');
  p.box.press('Mọi file');
  await settle();
  p.server.fail = true;
  p.box.press('Xoá hết 1 file');
  await settle();
  assert.strictEqual(p.box.get('.nbd-age[aria-pressed="true"]').seen, 'Mọi file');
  assert.deepStrictEqual(p.host.toasts, [['<b>nope</b>', true]]);
  p.server.fail = false;
  p.box.press('Xoá hết 1 file');
  await settle();
  assert.match(p.box.seen, /Ở đây chưa có file/);
});

test('L3-3 the preview counts every file, lists 300 names, and deletes all of them', async () => {
  const p = await panel(Array.from({ length: 2600 }, (_, i) => file(`f${i}.csv`, i < 700 ? { mtime: NOW - 100 * 86400 } : {})));
  p.box.press('Dọn file');
  p.box.press('90 ngày');
  await settle();
  p.box.press('Hiện 700 file');
  assert.match(p.box.seen, /Sẽ xoá 700 file.*Còn 400 file nữa/);
  assert.strictEqual(p.box.get('.nbd-names').querySelectorAll('.nbd-line').length, 300);
  p.box.press('Xoá hết 700 file');
  await settle();
  assert.strictEqual(p.posts('cleanup').at(-1)[1].only.length, 700);
});

test('L3-8 names, folder and errors are plain text', async () => {
  const name = '<img src=x onerror=alert(1)>.csv';
  const p = await panel([file(name)]);
  assert.ok(p.box.seen.includes(name));
  assert.strictEqual(p.box.querySelectorAll('img').length, 0);
  const all = (n) => [n.innerHTML, ...n.childNodes.flatMap(all)];
  assert.ok(!all(p.box).join('').includes('onerror'));
});

test('closing: an answer that comes later draws nothing', async () => {
  const release = {};
  const p = await panel([file('a.csv')]);
  p.server.hold = () => new Promise((go) => { release.now = go; });
  p.handle.refresh();
  await settle();
  p.handle.close();
  release.now();
  await settle();
  assert.strictEqual(p.box.childNodes.length, 0);
});

runAll();
