// Frames that belong to one spoken sentence (utterance_id): an answer to a sentence the owner has
// spoken over, or that is not the latest one, never reaches the chat or the loudspeaker. The
// receipt of a sentence ends its turn and offers a button to have it answered.
//
//     node tests/js/test_voice_adaptive_frames.js
'use strict';
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');

const eq = assert.deepEqual;
async function inCall() {
  const tab = await openVoiceTab();
  tab.server.seed('A', 2);
  await tab.win.NaotaSessions.open('A');
  await tab.call();
  const frame = (type, more) => { tab.server.all({ type, session_id: 'A', ...more }); return tab.tick(200); };
  const [, deps] = tab.voiceLog.find((x) => x[0] === 'adaptive');
  return { tab, frame, deps, adaptive: tab.app2.adaptive };
}

test('a page that joined later accepts the answer of a sentence it did not send', async () => {
  const { tab, frame } = await inCall();
  await frame('stream', { utterance_id: 'u1', content: 'Vâng anh. ' });
  eq([tab.bubbles().pop().trim(), tab.mouth.said], ['Vâng anh.', ['Vâng anh.']]);
});

test('an old or cancelled answer enters neither the chat nor the loudspeaker', async () => {
  const { tab, frame, adaptive } = await inCall();
  adaptive.live.set('A', 'u2');
  await frame('stream', { utterance_id: 'u1', content: 'Câu cũ. ' });
  adaptive.live.set('A', 'u1');
  adaptive.dropped.add('u1');
  await frame('stream', { utterance_id: 'u1', content: 'Câu đã huỷ. ' });
  eq([tab.bubbles().length, tab.mouth.said, tab.app.voice.running()], [1, [], false]);
});

test('a sentence that only needed a receipt: its turn ends, the button asks for an answer once', async () => {
  const { tab, frame, deps, adaptive } = await inCall();
  deps.send('ghi lại giúp');
  await tab.tick(5);
  const sent = tab.messages().pop();
  eq([sent.voice_text, sent.response_policy, sent.voice_input, sent.client_msg_id], ['ghi lại giúp', 'ack_only', true, undefined]);
  eq([tab.app.voice.running(), adaptive.pending.size], [true, 1]);
  await frame('voice_receipt', { utterance_id: sent.utterance_id, response_policy: 'ack_only', message_id: 9 });
  eq([tab.app.voice.running(), adaptive.pending.size, tab.app2.turnTaker.processing], [false, 0, false]);
  const button = tab.all('.js-btn')[0];
  button.onclick();
  eq(tab.server.got.pop(), { action: 'voice_answer', session_id: 'A', message_id: 9, brain: 'brain' });
  assert.equal(button.disabled, true);
});

test('Stop in the middle of such an answer drops what still comes of it', async () => {
  const { tab, frame, deps } = await inCall();
  deps.send('kể đi');
  await tab.tick(5);
  const { utterance_id: id } = tab.messages().pop();
  await frame('stream', { utterance_id: id, content: 'Ngày xưa. ' });
  tab.app.voice.stop();
  await frame('stream', { utterance_id: id, content: 'Có một ông. ' });
  eq([tab.bubbles().pop().trim(), tab.mouth.said, tab.mouth.isSpeaking()], ['Ngày xưa.', ['Ngày xưa.'], false]);
});
