// What the file chips of the main chat (app.js) and the Team chat (teams.js) show for each thing
// upload.js reports. A chip must never keep spinning, and must say what went wrong.
//
//     node tests/js/test_upload_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { napTruoc } = require('./_thu_tu_nap');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const app = read('app.js');
const teams = read('teams.js');
const vi = JSON.parse(read('i18n/vi.json'));
const en = JSON.parse(read('i18n/en.json'));
const say = (key, vars = {}) => vi[key].replace(/\{(\w+)\}/g, (_, name) => vars[name]);
const between = (text, start, end) => {
  const at = text.indexOf(start);
  assert.ok(at >= 0, `not found: ${start}`);
  return text.slice(at, text.indexOf(end, at) + end.length);
};
const cases = [];
const check = (label, body) => cases.push([label, body]);
const answered = (status, body) => ({ answered: true, status, body });
const failure = (kind, reason = '') => ({ answered: false, failure: kind, reason });
const MB = 1048576;

// Uploads one file through app.js. `updates` are reported one after the other, then `outcome`.
async function mainChat(outcome, updates = []) {
  const chip = { name: 'a.pdf' };
  const seen = { texts: [], request: null, chip };
  let now = 0;
  const env = {
    window: {
      t: say,
      naotaUpload: {
        send: async (request) => {
          seen.request = request;
          for (const update of updates) {
            now += update.after ?? 1000;
            request.onUpdate(update);
          }
          return outcome;
        },
      },
    },
    currentBrainPath: () => 'b1',
    drawChips: () => seen.texts.push(chip.statusText),
    Date: { now: () => now + 5000 },
    console: { error() {} },
  };
  const source =
    between(app, 'function toMegabytes(node) {', '\n}\n') +
    between(app, 'const UPLOAD_FAILURE_WORDS = {', '\nasync function sendUploadRequest') +
    between(app, '(upFile, attEntry) {\n	// Only STAGE', '\n}\n');
  await new Function('env', `const { window, currentBrainPath, drawChips, Date, console } = env;
    ${source}; return sendUploadRequest;`)(env)('FILE', chip);
  return seen;
}

function teamChat(outcome, updates = []) {
  const seen = { texts: [] };
  const item = { name: 'a.pdf', file: 'FILE' };
  const env = {
    window: {
      naotaUpload: {
        send: async (request) => {
          seen.request = request;
          updates.forEach(request.onUpdate);
          return outcome;
        },
      },
    },
    tr: say,
    currentBrain: () => 'b1',
    renderAttachStatus: () => seen.texts.push(item.status),
    renderComposer: () => (seen.redraws = (seen.redraws || 0) + 1),
  };
  const fn = (name) => between(teams, `\tfunction ${name}(`, '\n\t}\n');
  const page = new Function('env', `const { window, tr, currentBrain, renderAttachStatus, renderComposer } = env;
    ${['uploadFn', 'uploadProgress', 'uploadError', 'beginUpload'].map(fn).join('')}
    return { uploadFn, beginUpload };`)(env);
  return { page, seen, item };
}
async function teamChip(outcome, updates) {
  const { page, seen, item } = teamChat(outcome, updates);
  page.beginUpload(item);
  assert.equal(item.busy, true);
  await new Promise((done) => setImmediate(done));
  assert.equal(item.busy, false, 'the chip stops spinning');
  assert.equal(seen.redraws, 1, 'progress must not redraw the composer');
  return { ...seen, item };
}

const STEPS = [
  { phase: 'sending', sent: 0.5 * MB, total: 2 * MB, attempt: 1 },
  { phase: 'retrying', attempt: 2, failure: 'offline' },
  { phase: 'sending', sent: 2 * MB, total: 2 * MB, attempt: 2 },
  { phase: 'saving', attempt: 2 },
];
const SAVED = answered(200, JSON.stringify({ ok: true, staged: '/s/a.pdf', name: 'a_1.pdf', size: 9, kind: 'file', url: '/u' }));

check('main chat: progress, "trying again (2)", saving, then the saved file on the chip', async () => {
  const seen = await mainChat(SAVED, STEPS);
  assert.deepEqual(seen.texts, [
    say('app.att_progress_mb', { pct: 25, done: '0.5', total: '2' }),
    say('app.att_retrying', { n: 2 }),
    say('app.att_progress_mb', { pct: 99, done: '2', total: '2' }), // 100% only once it is saved
    say('app.att_saving'),
  ]);
  const { file, name, brain } = seen.request;
  assert.deepEqual([file, name, brain], ['FILE', 'a.pdf', 'b1']);
  const { path: staged, name: shown, url, statusText, loi } = seen.chip;
  assert.deepEqual([staged, shown, url, statusText, loi], ['/s/a.pdf', 'a_1.pdf', '/u', '', undefined]);
});
check('main chat: dense progress repaints at most four times a second, other news always', async () => {
  const dense = Array.from({ length: 40 }, (_, i) => ({ phase: 'sending', sent: i, total: 100, after: 10 }));
  const seen = await mainChat(SAVED, [...dense, { phase: 'saving', after: 1 }]);
  assert.ok(seen.texts.length <= 4, String(seen.texts.length));
  assert.equal(seen.texts.at(-1), say('app.att_saving'));
  assert.equal(seen.texts[0], say('app.att_progress', { pct: 0 }));
});

const ENDINGS = [
  ['stalled', failure('stalled'), say('app.att_stalled'), say('app.att_stalled')],
  ['connection lost', failure('offline'), say('app.err_net_low'), say('teams.err_network')],
  ['server silent', failure('silent'), say('app.att_server_slow'), say('app.att_server_slow')],
  ['browser refuses', failure('browser', 'x'.repeat(200)), say('app.att_client_err', { msg: 'x'.repeat(80) }), say('app.att_client_err', { msg: 'x'.repeat(80) })],
  ['413 from a proxy, not JSON', answered(413, '<h1>413</h1>'), say('app.att_server_err', { code: 413 }), say('teams.attach_err')],
  ['413 with a reason', answered(413, '{"error":"too much"}'), say('app.att_server_err', { code: 413 }), 'too much'],
  ['413 with a detail', answered(413, '{"detail":"limit 5 MB"}'), say('app.att_server_err', { code: 413 }), 'limit 5 MB'],
  ['500, not JSON', answered(500, 'oops'), say('app.att_server_err', { code: 500 }), say('teams.attach_err')],
  ['500 with a reason', answered(500, '{"error":"broken"}'), say('app.att_server_err', { code: 500 }), 'broken'],
  ['200 without a staged file', answered(200, '{"ok":false}'), say('app.att_upload_err'), say('teams.attach_err')],
  ['disk full', answered(200, '{"ok":false,"error":"full"}'), say('app.err_low') + ': full', 'full'],
  ['not JSON', answered(200, 'hm'), say('app.att_upload_err'), say('teams.attach_err')],
];
for (const [label, outcome, inMain, inTeam] of ENDINGS) {
  check(`both chats, ${label}: the chip ends and says so`, async () => {
    const { chip } = await mainChat(outcome);
    assert.deepEqual([chip.loi, chip.statusText], [true, inMain]);
    const { item } = await teamChip(outcome);
    assert.equal(item.err, inTeam);
    assert.equal(item.file, 'FILE', 'kept for the retry button');
  });
}
check('Team chat: progress on the chip, then the saved path', async () => {
  const seen = await teamChip(SAVED, STEPS);
  assert.deepEqual(seen.texts, [
    say('app.att_progress', { pct: 25 }),
    say('app.att_retrying', { n: 2 }),
    say('app.att_progress', { pct: 99 }),
    say('app.att_saving'),
  ]);
  assert.deepEqual([seen.item.path, seen.item.file, seen.item.err], ['/s/a.pdf', null, '']);
});
check('Team chat: uploads without a chip (team documents) use it too', async () => {
  const { page, seen } = teamChat(SAVED, STEPS);
  const { code, j } = await page.uploadFn('DOC');
  assert.deepEqual([code, j.staged, seen.request.name], [200, '/s/a.pdf', undefined]);
});

check('main chat: an empty file is refused at once; a failed chip can be sent again', () => {
  const send = between(app, 'async function sendFile(upFile, attEntry) {', '\n}\n');
  assert.match(send, /if \(!upFile\.size\) \{[\s\S]*?att_empty/);
  assert.match(send, /attEntry\.file = upFile;/);
  assert.match(send, /if \(isNew\) queuedFiles\.push\(attEntry\)/);
  assert.match(between(app, 'function retryAttachment(', '\n}\n'), /item\.uploading/);
  assert.ok(/class="the-lai"/.test(app) && /retryAttachment\(\+node\.dataset\.i\)/.test(app));
  assert.ok(!/forEach\(sendFile\)/.test(app), 'the index would land in the attEntry argument');
  const css = read('style.css');
  assert.ok(/\.dinh-the\.loi/.test(css) && /\.dinh-the \.the-lai/.test(css));
});
check('Team chat: a failed chip offers Retry, and Send says a file failed', () => {
  assert.match(teams, /data-att-retry="' \+\s*idx \+\s*'"/);
  assert.match(teams, /return item\.err;\s*\}\)\s*\) \{\s*showNote\(tr\('app\.att_failed_send'\)\);\s*return;/);
});
check('loaded before both chats; the former module is gone', () => {
  assert.ok(napTruoc('upload.js', ['app.js', 'teams.js']));
  assert.ok(!/NaotaUpload|chat-upload/.test(app + teams + read('index.html')));
});
check('every word exists in both languages, without long dashes', () => {
  const keys = new Set((app + teams).match(/app\.att_\w+/g));
  assert.ok(keys.size > 8);
  for (const key of keys) for (const words of [vi, en]) assert.ok(words[key] && !/[\u2013\u2014]/.test(words[key]), key);
});

(async () => {
  let failed = 0;
  for (const [label, body] of cases) {
    try {
      await body();
      console.log(`ok   ${label}`);
    } catch (err) {
      failed += 1;
      console.log(`FAIL ${label}: ${err.stack}`);
    }
  }
  process.exit(failed ? 1 : 0);
})();
