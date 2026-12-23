// Naota calls you at a set time. A reminder push marked "call" rings the open chat as an incoming call;
// answering presses the mic and the call's first line asks Naota to read the reminder aloud.
const fs = require('fs');
const path = require('path');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');
const D = path.join(__dirname, '../../dashboard');
const IC = require(path.join(D, 'incoming-call.js'));
const app = fs.readFileSync(path.join(D, 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(D, 'index.html'), 'utf8');
const cons = fs.readFileSync(path.join(D, 'console.js'), 'utf8');
const vi = JSON.parse(fs.readFileSync(path.join(D, 'i18n/vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(D, 'i18n/en.json'), 'utf8'));

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}

const raw =
  '<!-- NAOTA_VIEC: {"kind": "reminder", "status": "done", "title": "Báo cáo sáng", "id": "r_1", "call": "1"} -->\n' +
  'Doanh thu hôm qua 12 triệu\n\n[🔊 Tin thoại](attachments/voice/a.mp3)';
const c = IC.parse(raw);
check('a call reminder is recognised', !!c && c.title === 'Báo cáo sáng');
check(
  'text to read drops hidden blocks and the voice link',
  c && c.text === 'Doanh thu hôm qua 12 triệu',
);
check('a plain reminder does not ring', IC.parse(raw.replace(', "call": "1"', '')) === null);
check('a failed reminder does not ring', IC.parse(raw.replace('"done"', '"failed"')) === null);
check('a task result does not ring', IC.parse(raw.replace('"reminder"', '"task"')) === null);
check(
  'broken block ignored',
  IC.parse('<!-- NAOTA_VIEC: {"kind": -->') === null && IC.parse('') === null,
);
check('long text capped', IC.parse(raw.replace('12 triệu', 'x'.repeat(5000))).text.length <= 1500);

const t = (k) => vi[k] || k;
const line = IC.script(c, t);
check(
  'first line names the call and carries the text',
  line.includes('Báo cáo sáng') && line.includes('12 triệu'),
);
check(
  'untitled call gets a default title',
  IC.script({ title: '', text: 'a' }, t).includes(vi['call.in_title_none']),
);

const keys = [
  'call.in_label',
  'call.in_title_none',
  'call.in_answer',
  'call.in_decline',
  'call.in_script',
  'cs.si_rem_call',
  'cs.si_rem_call_hint',
  'cs.si_rem_call_tag',
];
check(
  'strings in both languages',
  keys.every((k) => vi[k] && en[k]),
);
check(
  'no long dashes in the new strings',
  keys.every((k) => !/[\u2013\u2014]/.test(vi[k] + en[k])),
);

check(
  'script loaded before app.js',
  html.indexOf('incoming-call.js') > 0 &&
    html.indexOf('incoming-call.js') < html.indexOf('/static/app.js'),
);
// Run for real: app.js on the chat pane, with the ringing card of incoming-call.js played here.
async function phone(o) {
  const cards = [];
  const tab = await openVoiceTab({
    ...o,
    more: (win) => {
      win.NaotaIncomingCall = {
        parse: (text) => (text.includes('"call": true') ? { title: 'Uống thuốc' } : null),
        script: (item) => `Nhắc: ${item.title}`,
        show: (card) => cards.push(card),
      };
    },
  });
  ['a', 'b'].forEach((sid) => tab.server.seed(sid, 2));
  await tab.win.NaotaSessions.open('b');
  const ring = (sid) => {
    tab.server.all({ type: 'push', session_id: sid, message_id: 60 + cards.length, content: '<!-- NAOTA_VIEC: {"kind": "reminder", "call": true} -->' });
    return tab.tick(10);
  };
  return { tab, cards, ring };
}
test('a call-me reminder rings whichever chat is open, not only its own', async () => {
  const { tab, cards, ring } = await phone();
  await ring('a');
  await ring('b');
  assert.deepEqual([cards.length, cards[0].title, tab.called('audio.play').length], [2, 'Uống thuốc', 0]);
});
test('already in a call: nothing rings', async () => {
  const { tab, cards, ring } = await phone();
  await tab.call();
  await ring('b');
  assert.equal(cards.length, 0);
});
test('basic voice: answering starts the call and sends the reminder line as its first message', async () => {
  const { tab, cards, ring } = await phone();
  await ring('b');
  cards[0].onAnswer();
  await tab.tick(10);
  assert.deepEqual([tab.app2.calling, tab.users().pop(), tab.messages().length], [true, 'Nhắc: Uống thuốc', 1]);
  assert.equal(tab.messages()[0].voice, true);
});
test('Live: answering opens the call with the reminder line, once', async () => {
  const { tab, cards, ring } = await phone({ mode: 'live' });
  await ring('b');
  cards[0].onAnswer();
  await tab.tick(10);
  tab.live.hooks.onReady({ session_id: 'b' });
  tab.live.hooks.onReady({ session_id: 'b' });
  assert.deepEqual([tab.live.typed, tab.messages().length], [['Nhắc: Uống thuốc'], 0]);
});
const fn = app.match(/function incomingFromReminder\(rawText\) \{[\s\S]*?\n\}/);
check('incomingFromReminder exists (was goiDenTheoLich)', !!fn);
check(
  'already in a call: nothing rings',
  fn && /if \(!each \|\| talkMode\) return false;/.test(fn[0]),
);
check('answer presses the mic', fn && /voiceBtn\.click\(\)/.test(fn[0]));
check(
  'Live call opens with the reminder line',
  /if \(talkMode\) startLive\(takeIncomingOpener\(\)\);/.test(app) &&
    /function takeIncomingOpener\(\) \{\s*const str = incomingOpener;\s*incomingOpener = '';\s*return str;\s*\}/.test(
      app,
    ),
);
// the Call me box moved to the Tasks page (dashboard/tasks.js): reminder options when adding and editing.
const tasks = fs.readFileSync(path.join(D, 'tasks.js'), 'utf8');
check(
  'Tasks page has the Call me box',
  tasks.includes("box('call', 'nv.f.call')") &&
    tasks.includes('call: !!file.call') &&
    tasks.includes("call: file.call ? 'true' : 'false'") &&
    tasks.includes("call: raw.call ? '1' : ''"),
);

if (fails) {
  console.log(`\n${fails} FAILED`);
  process.exitCode = 1;
} else console.log('\nPASS');
