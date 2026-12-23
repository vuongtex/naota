// send more while Naota is working: the words of its status line, and what a running /goal is told.
// The sending itself is in test_chat_races.js (M8 to M10) and test_chat_sending.js (section 4).
const fs = require('fs');
const path = require('path');
const { assert, test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const R = path.join(__dirname, '../..');
const vi = JSON.parse(fs.readFileSync(path.join(R, 'dashboard/i18n/vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(R, 'dashboard/i18n/en.json'), 'utf8'));

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}

// 2026-11-16: a running /goal round is not stopped by typed text; the text joins the goal, and the
// goal is told once the round has read it. Runs the real chat-wiring.js.
test('typed text during a /goal round joins the goal, no stop; steer_read tells the goal', async () => {
  const calls = [];
  const Lenh = { dangCoMucTieu: () => true, tachMucTieu: (text) => ({ clean: text, goal: null }), docVong: () => null };
  ['daGui', 'chenNgang', 'gopBoSung', 'boSungDaDoc', 'tamDungVi', 'dungMucTieu', 'ghiNhan', 'hetLuot'].forEach((name) => { Lenh[name] = (...a) => { calls.push([name, ...a]); }; });
  const tab = await wiredTab({ use: ['goal'], parts: { NaotaLenh: Lenh } });
  await tab.send('chạy');
  const sid = tab.sid();
  calls.length = 0;
  await tab.send('nhớ giá sỉ');
  assert.deepEqual([calls, tab.steers(), tab.server.got.some((f) => f.action === 'stop')], [[['gopBoSung', sid, 'nhớ giá sỉ']], ['app.steer_goal'], false]);
  tab.server.news('steer_read', sid);
  assert.deepEqual([calls.pop(), tab.steers()], [['boSungDaDoc', sid], ['app.steer_read']]);
});
const keys = [
  'app.steer_send',
  'app.steer_sent',
  'app.steer_live',
  'app.steer_after',
  'app.steer_goal',
  'app.steer_read',
  'app.steer_turn',
  'app.steer_dropped',
];
check(
  'strings in both languages',
  keys.every((k) => vi[k] && en[k]),
);
check(
  'no long dashes in the new strings',
  keys.every((k) => !/[–—]/.test(vi[k] + en[k])),
);

if (fails) {
  console.log(`\n${fails} FAILED`);
  process.exitCode = 1;
} else console.log('\nPASS');
