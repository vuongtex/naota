// Numbered lists go on by themselves in every chat box (numbered_lines.js). The script finds the
// boxes by selector and nothing calls it, so this pins that the boxes are really on their pages.
//
//     node tests/js/test_numbered_lines_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { napTruoc } = require('./_thu_tu_nap');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const unit = read('numbered_lines.js');
const listed = /const BOXES = "([^"]+)"/.exec(unit)[1].split(',').map((one) => one.trim());
const BOXES = [
  ['main chat', '#chatInput', 'index.html', /<textarea id="chatInput"/],
  ['Team chat', '.doi-o', 'teams.js', /<textarea class="doi-o"/],
  ['customer reply', '.hthu-cin textarea', 'conversations.js', /<div class="hthu-cin">' \+\s*'<textarea /],
  ['draft written by the AI', '.hthu-nhap-chu', 'inbox-v5.js', /<textarea class="hthu-nhap-chu"/],
  ['asking the assistant in the inbox', '.hthu-cin textarea', 'inbox-agent-chat.js', /<div class="hthu-cin">[\s\S]{0,400}<textarea/],
  ['answer to a background job', '.cviec-tua-o5', 'chat-viec.js', /<textarea class="cviec-tua-o5"/],
  ['chatbot trial', '#cbTryText', 'chatbots-try.js', /<textarea id="cbTryText"/],
];
let failed = 0;
function check(label, body) {
  try {
    body();
    console.log(`ok   ${label}`);
  } catch (err) {
    failed += 1;
    console.log(`FAIL ${label}: ${err.message}`);
  }
}
for (const [name, selector, file, markup] of BOXES)
  check(`${name}: its box is a textarea the script knows`, () => {
    assert.ok(listed.includes(selector));
    assert.match(read(file), markup);
  });
check('no box in the list without a page behind it', () => {
  assert.deepEqual(new Set(listed), new Set(BOXES.map(([, selector]) => selector)));
});
check('loaded once, before app.js, and the former module is gone', () => {
  const page = read('index.html');
  assert.ok(napTruoc('numbered_lines.js', ['app.js']));
  assert.equal(page.split('/static/numbered_lines.js').length, 2);
  assert.ok(!/chat-list\.js/.test(page + read('inbox-agent-chat.js')));
});
process.exit(failed ? 1 : 0);
