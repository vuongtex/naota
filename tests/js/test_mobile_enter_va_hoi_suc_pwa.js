/*
 * Two phone bugs a real user hit in the same chat session.
 *
 *   node tests/js/test_mobile_enter_va_hoi_suc_pwa.js
 *
 * 1. A touch keyboard has no Shift+Enter, so desktop-style "Enter sends" left no way at all to
 *    write a multi-line message. On touch, Enter adds a line and the Send button sends.
 * 2. iOS freezes a home-screen app in the background: the socket dies, messages that arrive
 *    meanwhile never reach the live stream, and a standalone app has no reload button. On wake
 *    the app has to heal itself: reconnect the socket and fetch the conversation again.
 */
const fs = require('fs');
const path = require('path');
const { assert, test, runInPage } = require('./voice_app_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const ROOT = path.join(__dirname, '..', '..');
const fromDashboard = (name) => path.join(ROOT, 'dashboard', name);
const indexHtml = fs.readFileSync(fromDashboard('index.html'), 'utf8');

const failures = [];
function check(label, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${label}`);
  if (!passed) failures.push(label);
}

// Part 1: Enter on a touch screen. The rules live in enter-key.js (NaotaEnterKey) so the
// Team chat uses the same ones, and they are exercised directly here.
const { isSend } = require(fromDashboard('enter-key.js'));
const enterSends = (event, composing, page) => {
  globalThis.matchMedia = page.matchMedia;
  return isSend(event, { busy: () => composing });
};
const touchScreen = { matchMedia: (query) => ({ matches: query === '(pointer: coarse)' }) };
const mouseScreen = { matchMedia: () => ({ matches: false }) };
// The message tools the chat pane asks for on the way; not what is tried here.
const messageParts = {
  NaotaMessageActions: { attach() {}, html: { actionRow: () => '', userBody: (text) => `<div class="utext">${text}</div>`, foldButton: () => '' } },
  NaotaMessageText: { isLong: () => false, splitQuote: (text) => ({ quote: '', rest: text }) },
};
const plainEnter = { key: 'Enter', shiftKey: false, keyCode: 13 };
const withKeys = (extra) => ({ ...plainEnter, ...extra });

check(
  'on a coarse pointer, Enter does not send',
  enterSends(plainEnter, false, touchScreen) === false,
);
// Decided by the pointer, not the width: a touch laptop used with a mouse still sends on Enter.
check('enterSends ignores the screen width', !/innerWidth/.test(fs.readFileSync(fromDashboard('enter-key.js'), 'utf8')));
check(
  'with a mouse, Enter sends and Shift+Enter breaks the line',
  enterSends(plainEnter, false, mouseScreen) === true &&
    enterSends(withKeys({ shiftKey: true }), false, mouseScreen) === false,
);
check(
  'an IME composition never sends, whatever the device',
  enterSends(withKeys({ keyCode: 229 }), false, mouseScreen) === false &&
    enterSends(plainEnter, true, mouseScreen) === false,
);
test('the main chat follows the shared rules', async () => {
  for (const [page, sent] of [[touchScreen, 0], [mouseScreen, 1]]) {
    const before = (win) => runInPage(win, 'enter-key.js');
    const tab = await wiredTab({ use: ['msg'], media: (query) => page.matchMedia(query).matches, before, parts: messageParts });
    await tab.send('một dòng');
    assert.equal(tab.messages().length, sent);
  }
});

// Part 2, healing after a background freeze, runs for real in test_chat_sending.js: 'one line at
// /ws; never two', 'back to the app: seconds do nothing, longer checks, a running turn means a new
// line' and 'the first hello compares the last message'.

// Cache busting: phones must fetch the new app.js.
const appVersionMatch = indexHtml.match(/app\.js\?v=(\d+)/);
const appVersion = Number((appVersionMatch && appVersionMatch[1]) || 0);
check('app.js carries a bumped ?v= (90 or more)', appVersion >= 90);

if (failures.length) {
  console.log(
    `\nFAIL - test_mobile_enter_va_hoi_suc_pwa: ${failures.length} lỗi: ${failures.join(', ')}`,
  );
  process.exitCode = 1;
} else console.log('\nOK - test_mobile_enter_va_hoi_suc_pwa: tất cả pass');
