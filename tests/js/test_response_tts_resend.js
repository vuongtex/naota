/*
 * A second "response" frame must NOT make the speaker read the answer a second time.
 *
 *   node tests/js/test_response_tts_resend.js
 *
 * The second frame is the corrected copy sent after the NAOTA_LESSON line of an assistant session
 * on the Cộng sự page is stripped. The server first sends a "response" frame with the RAW text
 * (lesson line included), then another one with the clean text and "tts": false so the bubble is
 * redrawn with the right words. The speech used to be cut off and restarted from the top.
 *
 * Here the real voice part of app.js runs on the real chat pane (voice_app_kit.js).
 */
'use strict';
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');

const eq = assert.deepEqual;
const RAW = 'Một hai ba bốn năm. Sáu bảy tám chín mười. NAOTA_LESSON: bán áo';
const CLEAN = 'Một hai ba bốn năm. Sáu bảy tám chín mười.';
async function asked() {
  const tab = await openVoiceTab();
  await tab.call();
  await tab.speak('hỏi');
  const sid = tab.sid();
  return { tab, sid, server: tab.server, frame: (type, more) => tab.server.all({ type, session_id: sid, ...more }) };
}
const once = (tab) => assert.equal(tab.mouth.said.join(' ').split('Một hai').length, 2, 'read once');

// Engines that cannot be read while they write (API keys, assistant sessions) send tts: false.
test('an answer that could not be read while it was written is read once at the end', async () => {
  const { tab, server, sid, frame } = await asked();
  frame('stream', { content: RAW, tts: false });
  await tab.tick(300);
  eq(tab.mouth.said, []);
  frame('response', { content: RAW });
  await tab.tick(300);
  frame('response', { content: CLEAN, replace: true, tts: false });
  await tab.tick(300);
  assert.equal(tab.mouth.stops, 0, 'the speech is not cut off');
  frame('response', { content: CLEAN, replace: true });
  server.end(sid);
  await tab.tick(9000);
  once(tab);
  assert.equal(tab.mouth.stops, 0);
});

test('a corrected copy of an answer read piece by piece is silent too', async () => {
  const { tab, server, sid, frame } = await asked();
  server.say(sid, RAW);
  frame('response', { content: RAW });
  await tab.tick(300);
  frame('response', { content: CLEAN, replace: true, tts: false });
  server.end(sid);
  await tab.tick(9000);
  once(tab);
  assert.equal(tab.mouth.stops, 0);
});

test('a frame marked tts: false alone is never read', async () => {
  const { tab, server, sid, frame } = await asked();
  frame('response', { content: CLEAN, tts: false });
  server.end(sid);
  await tab.tick(5000);
  eq([tab.mouth.said, tab.bubbles()], [[], [CLEAN]]);
});

test('the corrected words are what stays on screen after the reading', async () => {
  const { tab, server, sid, frame } = await asked();
  server.say(sid, RAW);
  frame('response', { content: RAW });
  await tab.tick(300);
  frame('response', { content: CLEAN, replace: true, tts: false });
  server.end(sid);
  await tab.tick(9000);
  eq([tab.app.cx.room.cur.convo.pop().text, tab.bubbles()], [CLEAN, [CLEAN]]);
});
