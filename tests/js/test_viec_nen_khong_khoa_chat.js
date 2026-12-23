/* A background job reporting back must NOT lock up the chat box.

       node tests/js/test_viec_nen_khong_khoa_chat.js

   The bug as seen: once a background-run notice appeared, voice stopped answering, new chat
   messages went nowhere and the screen stayed stuck on "thinking".

   Three symptoms, one root, sitting in the line that routes WebSocket frames:

       const t = sid ? (turns[sid] || (turns[sid] = { ... running: true })) : null;

   The `push` frame (a background job dropping its result into the chat) went through that
   line as well. turn_done had already DELETED turns[sid] when the turn ended, so the line
   brought a dead turn back to life with running=true, and no later turn_done would ever clear
   it. The knock-on effects:
     - syncActiveUI read that flag, set isProcessing = true and disabled the send button;
     - sendMessage saw a session "still answering" and silently dropped every later message;
     - the mic hold loop in app.js needs !isProcessing, so the mic never reopened.

   The cases run the real chat pane, with the real voice part of app.js (voice_app_kit.js). */
const fs = require('fs');
const path = require('path');

const repoRoot = path.join(__dirname, '..', '..');
const appJs = fs.readFileSync(path.join(repoRoot, 'dashboard/app.js'), 'utf8');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');
const VoiceTurnModule = require('../../dashboard/voice-turn.js');

const failed = [];
function check(label, passed, detail) {
  const suffix = passed || detail === undefined ? '' : '  [' + detail + ']';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failed.push(label);
}
const includesAction = (actions, type) => actions.some((action) => action.type === type);

// --- 1. a background job reports back ---------------------------------------------------------
// While a turn runs, the same: test_chat_turns.js, 'a job reports: before the activity line, the
// turn unharmed; a finished chat stays finished'.
test('REAL CASE: a job reports after the turn is over, the call hears and sends as before', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  await tab.speak('làm giúp');
  const sid = tab.sid();
  tab.server.answer(sid, 'Ừ, để xem ngay.');
  await tab.tick(4000);
  tab.server.all({ type: 'push', session_id: sid, content: 'Xong việc nền rồi', message_id: 70 });
  tab.server.all({ type: 'inbox', session_id: sid });
  await tab.tick(4000);
  assert.deepEqual([tab.app.voice.running(), tab.busy(), tab.app2.turnTaker.state, tab.ear.isListening], [false, false, 'listening', true]);
  assert.equal(tab.mouth.said.pop(), 'Xong việc nền rồi', 'and it is read aloud');
  await tab.speak('cảm ơn');
  assert.equal(tab.messages().length, 2);
});
test('a job reports while the owner is talking: it is read only afterwards', async () => {
  const tab = await openVoiceTab();
  await tab.send('mở chat');
  tab.server.answer(tab.sid(), 'dạ');
  await tab.tick(100);
  await tab.call();
  tab.ear.hear('đang nói');
  tab.server.all({ type: 'push', session_id: tab.sid(), content: 'Tin nền', message_id: 71 });
  await tab.tick(500);
  assert.deepEqual(tab.mouth.said, []);
  tab.ear.heard('');
  await tab.tick(500);
  assert.deepEqual(tab.mouth.said, ['Tin nền']);
});

// --- 3. barging in only silences Naota; the running turn finishes writing --------------------
const turnState = new VoiceTurnModule.VoiceTurn();
turnState.micOn();
turnState.turnStart();
turnState.ttsStart();
check(
  'before the barge-in: processing and speaking',
  turnState.processing === true && turnState.speaking === true,
);
const bargeActions = turnState.bargeConfirmed('doanh thu tuần này');
check(
  'barge-in gives stop_tts and listen, NOT stop_turn',
  includesAction(bargeActions, 'stop_tts') &&
    includesAction(bargeActions, 'listen') &&
    !includesAction(bargeActions, 'stop_turn'),
);
check(
  'after barge-in the turn keeps running (processing unchanged) and Naota stops talking',
  turnState.processing === true && turnState.speaking === false,
);
// The rest of a turn that was cut in on: test_voice_v3_mot_luong.js, 'bị cắt lời giữa chừng'.
check(
  'app.js: a muted turn sends no more text to the speaker',
  /function speakChunks\(pieces, run\) \{\s*\n\s*if \(run && run\.imLoa\) return;/.test(appJs),
);

// --- 4. sentences spoken during an answer in a call -------------------------------------------
test('two sentences wait as one draft, not sent while the turn or the loudspeaker is busy, then go as ONE', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  await tab.speak('hỏi');
  const sid = tab.sid();
  tab.server.say(sid, 'Một hai ba bốn năm sáu bảy tám chín mười. ');
  await tab.tick(200);
  await tab.speak('Nói chung là cũng ổn');
  await tab.speak('còn cái này nữa');
  assert.equal(tab.all('.tin-nhap-giong').length, 1);
  assert.ok(tab.draftWords()[0].includes('cũng ổn') && tab.draftWords()[0].includes('cái này nữa'));
  tab.server.answer(sid, 'Một hai ba bốn năm sáu bảy tám chín mười. ');
  await tab.tick(500);
  assert.deepEqual([tab.messages().length, tab.mouth.isSpeaking()], [1, true], 'the answer is not cut off');
  await tab.tick(9000);
  const sent = tab.messages().map((m) => m.message);
  assert.deepEqual([sent.length, tab.mouth.stops, tab.draftWords()], [2, 0, []]);
  assert.ok(/Nói chung là cũng ổn\s+còn cái này nữa$/.test(sent[1]));
});

// With no turn running (say, a background message being read out) no stop_turn is invented.
const idleTurn = new VoiceTurnModule.VoiceTurn();
idleTurn.micOn();
idleTurn.ttsStart();
const idleActions = idleTurn.bargeConfirmed('');
check(
  'no running turn means NO stop_turn',
  !includesAction(idleActions, 'stop_turn') && includesAction(idleActions, 'stop_tts'),
);

console.log(failed.length ? '\n' + failed.length + ' FAIL' : '\nTat ca OK');
if (failed.length) process.exitCode = 1;
