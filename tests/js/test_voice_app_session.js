// Voice capture versus chat sessions: switching or leaving a conversation must not let half-heard
// speech, words lined up during an answer or words kept while offline land in the wrong chat; and
// what belongs to one running answer (how far it was read, whether the owner cut in) stays with it.
// The real voice part of dashboard/app.js runs on the real chat pane (voice_app_kit.js).
//
//     node tests/js/test_voice_app_session.js
'use strict';
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');

const eq = assert.deepEqual;
const micClosed = (tab) => tab.voiceLog.filter((x) => x[0] === 'cancelListening').length;
const sentTo = (tab, sid) => tab.messages().filter((m) => m.session_id === sid).map((m) => m.message.split('\n\n').pop());
async function inChatA(o) {
  const tab = await openVoiceTab(o);
  ['A', 'B'].forEach((sid) => tab.server.seed(sid, 2));
  for (const sid of ['B', 'A']) await tab.win.NaotaSessions.open(sid);
  await tab.tick(10);
  return tab;
}

test('closing a chat stops the microphone even when no call is running', async () => {
  const tab = await inChatA();
  for (const leave of [() => tab.win.NaotaSessions.blank(), () => tab.win.NaotaSessions.new(), () => tab.win.NaotaSessions.open('B')]) {
    const before = micClosed(tab);
    leave();
    await tab.tick(10);
    assert.ok(micClosed(tab) > before);
    await tab.win.NaotaSessions.open('A');
  }
});

// Mid-call navigation (Partners page, history list) must keep the call alive.
test('a call survives leaving the chat; the words half heard are thrown away', async () => {
  const tab = await inChatA();
  await tab.call();
  tab.ear.hear('đang nói dở');
  eq(tab.draftWords(), ['đang nói dở']);
  const before = micClosed(tab);
  await tab.win.NaotaSessions.open('B');
  await tab.tick(10);
  eq([tab.app2.calling, micClosed(tab) - before, tab.draftWords(), tab.messages().length], [true, 1, [], 0]);
  await tab.tick(600);
  assert.equal(tab.ear.isListening, true, 'listening starts again in the new chat');
  await tab.speak('hỏi ở B');
  eq([sentTo(tab, 'A'), sentTo(tab, 'B')], [[], ['hỏi ở B']]);
});

test('choosing another brain ends the call', async () => {
  const tab = await inChatA();
  await tab.call();
  tab.app.brainChanged('D:/khac');
  eq([tab.app2.calling, tab.mouth.ttsEnabled, tab.app2.callChat], [false, false, null]);
});

test('words said to chat A while it answers never go to chat B', async () => {
  const tab = await inChatA();
  await tab.call();
  await tab.speak('hỏi A');
  tab.server.say('A', 'Đang trả lời A. ');
  await tab.tick(200);
  await tab.speak('nói thêm cho A');
  assert.equal(tab.messages().length, 1, 'it waits for the answer');
  await tab.win.NaotaSessions.open('B');
  await tab.tick(20000);
  eq([tab.app2.calling, sentTo(tab, 'B')], [true, []]);
});

test('words said while offline do not go out after moving to chat B', async () => {
  const tab = await inChatA();
  await tab.call();
  tab.server.down();
  await tab.speak('câu ở A');
  tab.win.NaotaSessions.open('B');
  await tab.tick(100);
  tab.server.back();
  await tab.tick(20000);
  eq([tab.sid(), tab.messages(), tab.box()], ['B', [], 'câu ở A']);
});

test('hanging up drops the heard words that wait and gives the typed ones back, the answer goes on', async () => {
  for (const hangUp of ['hang', 'esc']) {
    const tab = await inChatA();
    await tab.call();
    await tab.speak('hỏi');
    await tab.speak('nghe thêm');
    await tab.send('gõ thêm');
    await tab[hangUp]();
    eq([tab.app2.calling, tab.box(), tab.draftWords()], [false, 'gõ thêm', []], hangUp);
    assert.equal(tab.server.got.some((f) => f.action === 'stop'), false);
    tab.server.answer('A', 'xong rồi');
    await tab.tick(9000);
    eq([tab.messages().length, tab.answers().pop(), tab.mouth.said], [1, 'xong rồi', []], hangUp);
  }
});

test('cutting in on the answer of chat A does not silence the answer of chat B', async () => {
  const tab = await inChatA();
  await tab.call();
  await tab.speak('hỏi A');
  tab.server.start('B');
  tab.server.say('A', 'Một hai ba bốn năm sáu bảy tám chín mười. ');
  await tab.tick(400);
  tab.ear.hooks.onBargeConfirm();
  await tab.win.NaotaSessions.open('B');
  const before = tab.mouth.said.length;
  tab.server.say('B', 'Đây là câu trả lời của B. ');
  tab.server.answer('B', 'Đây là câu trả lời của B. ');
  await tab.tick(4000);
  eq(tab.mouth.said.slice(before), ['Đây là câu trả lời của B.']);
});

test('coming back to an answer that is being read shows its words, not an empty bubble', async () => {
  const tab = await inChatA();
  await tab.call();
  await tab.speak('hỏi A');
  tab.server.say('A', 'Một hai ba bốn năm. ');
  await tab.tick(400);
  eq(tab.bubbles().pop(), 'Một hai ba bốn năm.');
  await tab.win.NaotaSessions.open('B');
  await tab.win.NaotaSessions.open('A');
  await tab.tick(100);
  eq(tab.bubbles().pop().trim(), 'Một hai ba bốn năm.');
});
