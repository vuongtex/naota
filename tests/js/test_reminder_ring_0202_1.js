// a reminder pushed into the open chat with a voice note plays it at once (a "call"); other pushes do not.
// Runs the real chat pane. A reminder marked "call" rings instead (test_incoming_call_0203.js).
//
//     node tests/js/test_reminder_ring_0202_1.js
'use strict';
const { assert, test, openTab, mdHtml } = require('./chat_frame_kit.js');

// The player that chat-render.js makes of a voice note.
const render = (text) => mdHtml(text).replace(/\[🔊\]\([^)]*\)/u, '<audio class="nt-audio"></audio>');
async function pushed(content, play) {
  const tab = await openTab({
    hosts: { md: { render } },
    before(win, hosts) {
      hosts.cards.kinds = []; // the cards of the bench bring a player of their own
      Object.getPrototypeOf(win.document.body).play = play;
    },
  });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  tab.server.all({ type: 'push', session_id: 'a', message_id: 40, content });
  await tab.tick(10);
  return tab;
}
const NOTE = '[🔊](attachments/voice/a.mp3)';

test('a reminder with a voice note plays, a task result does not, a reminder without one is only shown', async () => {
  let played = 0;
  const play = () => { played += 1; return { catch() {} }; };
  await pushed(`<!-- NAOTA_VIEC: {"kind": "reminder", "status": "done"} -->\n\nUống thuốc\n\n${NOTE}`, play);
  assert.equal(played, 1);
  await pushed(`<!-- NAOTA_VIEC: {"kind": "task", "status": "done"} -->\n\nxong\n\n${NOTE}`, play);
  assert.equal(played, 1);
  const tab = await pushed('<!-- NAOTA_VIEC: {"kind": "reminder"} -->\n\nUống thuốc', play);
  assert.deepEqual([played, tab.answers().length, tab.win.errors], [1, 2, []]);
});

test('a browser that blocks playing by itself: the message and its player are there, no error', async () => {
  const refused = [() => { throw new Error('NotAllowedError'); }, () => Promise.reject(new Error('NotAllowedError'))];
  for (const play of refused) {
    const tab = await pushed(`<!-- NAOTA_VIEC: {"kind": "reminder"} -->\n\nUống thuốc\n\n${NOTE}`, play);
    assert.deepEqual([tab.answers().pop(), tab.all('audio.nt-audio').length, tab.called('report'), tab.win.errors], ['Uống thuốc', 1, [], []]);
  }
});
