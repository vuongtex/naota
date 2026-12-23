// Lines about what a turn changed, as customers' stored chats hold them (written by 1.176.0), still
// come out of the text and still draw their rows and Undo buttons.
const assert = require('assert');
const path = require('path');
const { tach, lineHtml } = require(path.join(__dirname, '../../dashboard/chat-doi.js'));
const stored = require('../fixtures/turn_change_blocks.json');

const drawn = stored.map(({ text, block }) => {
  const { clean, doi } = tach(text + '\n' + block);
  assert.strictEqual(clean, text);
  return doi;
});
assert.deepStrictEqual(
  drawn[0].items.map(({ kind, id, act }) => [kind, id, act]),
  [
    ['reminder', 'r_7h', 'new'],
    ['reminder', 'r_bo', 'removed'],
    ['loop', 'quet-don', 'new'],
    ['agent', 'lan', 'updated'],
    ['workflow', 'chot-don', 'removed'],
    ['skill', 'viet-email', 'new'],
  ],
);
assert.strictEqual(drawn[0].brain, 'brains/shop');
const html = lineHtml(drawn[0]);
assert.strictEqual((html.match(/doi-undo/g) || []).length, 3);
assert.ok(html.includes('&lt;b&gt;gấp&lt;/b&gt;') && !html.includes('<b>'), html);
assert.strictEqual(drawn[1].items[0].title, 'Vy · claude-sonnet-5-5');
console.log('PASS');
