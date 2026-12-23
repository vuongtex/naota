/* What a page of 1.177.0 left in the browser (chat_storage_1_177.json, taken from that version while
   a message was still unconfirmed) opens in the chat pane of today. Run: node test_chat_storage_1_177.js */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { assert, test, openTab, createStore, createClock, Server } = require('./chat_frame_kit.js');

const kept = JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/chat_storage_1_177.json'), 'utf8'));
const before = JSON.parse(kept['naota.session.v1']);
const [waiting] = JSON.parse(kept['naota.unacked.v1']);
const filled = () => {
  const storage = createStore();
  Object.entries(kept).forEach(([key, value]) => storage.setItem(key, value));
  return storage;
};
// Opens the page `ms` after that message was typed; the server has what was confirmed.
function open(ms) {
  const clock = createClock(waiting.at + ms);
  const server = new Server(clock);
  before.convo.filter((one) => one.mid != null || one.text !== waiting.msg).forEach((one) => {
    const files = (one.atts || []).map((a) => `- D:/tam/${a.name}\n`).join('');
    const block = files && `[File đính kèm để ĐỌC (đường dẫn):\n${files}Chỉ đọc.]\n\n`;
    server.add(before.sessionId, one.role === 'user' ? 'user' : 'assistant', block + one.text,
      { ts: one.ts / 1000, pinned: Boolean(one.pinned), ...(one.mid != null && { id: one.mid }) });
  });
  return openTab({ storage: filled(), clock, server });
}

test('the chat, its file card, the open note and the waiting message are all there; it is sent once, as it was', async () => {
  const tab = await open(60000);
  assert.equal(tab.sid(), before.sessionId);
  assert.equal(tab.users().length, 3);
  assert.equal(tab.users()[2], waiting.msg);
  assert.equal(tab.all('.tin-dinh img').length, 1);
  assert.ok(tab.$('attachBar').textContent.includes('a.md'));
  await tab.tick(2000);
  assert.deepEqual(tab.messages(), [waiting.payload]);
  tab.server.answer(before.sessionId, 'dạ');
  await tab.tick(100);
  assert.equal(tab.users().filter((text) => text === waiting.msg).length, 1);
  assert.equal(tab.storage.getItem('naota.unacked.v1'), null);
});

test('after half an hour the message does not run by itself: its words are in the box', async () => {
  const tab = await open(31 * 60000);
  await tab.tick(5000);
  assert.deepEqual(tab.messages(), []);
  assert.equal(tab.box(), waiting.msg);
});
