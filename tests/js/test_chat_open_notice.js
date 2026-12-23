/* When a chat cannot be brought up to date, the screen has to say so (customer report,
   2026-11-20).

   For a week a customer's computer showed an old last message while the phone had the new ones,
   and one chat of 193 messages refused to open. dashboard/app.js had two quiet ways to get there:
   - the server's answer for a chat hung or failed. The copy kept in this browser stayed on screen
     as though it were current, and a chat without a copy simply did not open; neither case said a
     word;
   - one stored message that broke the renderer ended the drawing at that point (a single
     try/catch wrapped the whole chat), so the screen stopped on an older message and the error
     vanished without a trace.

   Which line shows when, Retry and plain text for a broken message are held by test_chat_reopen.js
   ("the three lines...", "ex.2", "ex.4"). What this file holds in place, with the real chat-wiring.js:
   - coming back to the tab after a sleep also says so when the chat could not be read again;
   - an error caught while drawing one message reaches the Health page, and the message is readable;
   - loi-may-khach.js offers report() for errors caught on purpose, and the strings exist in vi
     and en.

    node tests/js/test_chat_open_notice.js
*/
const fs = require('fs');
const path = require('path');
const { Event } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const ROOT = path.join(__dirname, '..', '..');
const readRepoFile = (relative) => fs.readFileSync(path.join(ROOT, relative), 'utf8');

const failures = [];
function check(label, passed, detail) {
  const suffix = !passed && detail !== undefined ? '  ' + JSON.stringify(detail) : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failures.push(label);
}
const noticeKeys = (tab) => tab.all('.tin-mo-notice span').map((el) => el.getAttribute('data-i18n'));

// ---- back to the tab after the device slept ----

async function checkWakeUp() {
  const tab = await wiredTab();
  tab.server.seed('a', 4);
  await tab.win.NaotaSessions.open('a');
  const doc = tab.win.document;
  const sleep = async (ms) => {
    doc.visibilityState = 'hidden';
    doc.dispatchEvent(new Event('visibilitychange'));
    tab.clock.jump(ms);
    doc.visibilityState = 'visible';
    doc.dispatchEvent(new Event('visibilitychange'));
    await tab.tick(30000);
  };
  await sleep(600000);
  check('awake again and the chat is current: no line', noticeKeys(tab).length === 0);

  // The live line is up, but the chat itself cannot be read (a proxy answers 502).
  tab.server.routes['/sessions/a'] = () => ({ status: 502, html: true });
  tab.server.add('a', 'assistant', 'tin mới khi máy ngủ');
  await sleep(600000);
  check(
    'awake again and the chat cannot be read: it is called stale',
    noticeKeys(tab).join() === 'app.open_stale',
    noticeKeys(tab),
  );
  delete tab.server.routes['/sessions/a'];
  await sleep(600000);
  check(
    'the next time it can be read, the new message is there and the line is gone',
    tab.lines().pop() === 'tin mới khi máy ngủ' && noticeKeys(tab).length === 0,
    tab.lines(),
  );
}

// ---- one broken message must not cut the chat short, and is reported ----

async function checkSafeDraw() {
  const reported = [];
  const broken = { nodeType: 0 }; // what a part of the page gives back when it is broken
  const tab = await wiredTab({
    use: ['misc'],
    parts: {
      NaotaLoiMayKhach: { report: (where, error) => reported.push([where, error instanceof Error]) },
      NaotaFetchGop: { visit() {}, forget() {} },
    },
    hosts: { msg: { isLong: (text) => text.startsWith('Sua'), foldButton: () => broken } },
  });
  tab.server.add('a', 'user', '[FILE ĐANG MỞ trong trình sửa của Naota: a.md]\n\nSua giup anh');
  tab.server.add('a', 'assistant', 'xong rồi');
  await tab.win.NaotaSessions.open('a');
  const plain = tab.all('.tin-nguoi2.tin-plain')[0];
  check(
    'a user message falls back without the context block the app added',
    !!plain && plain.querySelector('.bubble').textContent === 'Sua giup anh' && tab.lines().length === 2,
    tab.lines(),
  );
  check(
    'the error reaches the Health page',
    reported.some(([where, real]) => where === 'chat.draw' && real),
    reported,
  );
}

// ---- loi-may-khach.js, the strings and the style ----

function checkWiring() {
  const errorBox = readRepoFile('dashboard/loi-may-khach.js');
  check(
    'the error box takes errors caught on purpose',
    /api\.report = (?:function )?\(where, err\)/.test(errorBox) && /\(['"]caught['"]/.test(errorBox),
  );

  const vi = JSON.parse(readRepoFile('dashboard/i18n/vi.json'));
  const en = JSON.parse(readRepoFile('dashboard/i18n/en.json'));
  const noticeKeys = ['app.open_slow', 'app.open_stale', 'app.open_failed', 'app.open_retry'];
  check(
    "the line's strings exist in Vietnamese and English",
    noticeKeys.every((key) => vi[key] && en[key]),
  );
  check(
    'the line is readable on a phone',
    /\.tin-ghichu\.tin-mo-notice \{ font-size: 16px;/.test(readRepoFile('dashboard/style.css')),
  );

  const emDash = String.fromCharCode(0x2014);
  const enDash = String.fromCharCode(0x2013);
  const changedText = noticeKeys.map((key) => vi[key] + en[key]).join('');
  check(
    'no em or en dash in the strings of the line',
    !changedText.includes(emDash) && !changedText.includes(enDash),
  );
}

(async () => {
  try {
    await checkWakeUp();
    await checkSafeDraw();
    checkWiring();
  } catch (error) {
    check('crashed: ' + ((error && error.stack) || error), false);
  }
  if (failures.length) {
    console.log('\nFAIL - test_chat_open_notice: ' + failures.length);
    process.exit(1);
  }
  console.log('\nOK - test_chat_open_notice: all pass');
})();
