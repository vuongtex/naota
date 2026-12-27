/* A card button speaks as the owner. It works in an answer NAOTA wrote, and is dead in a file,
   a customer's message or a note that holds the same block. */
'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');

let click = null;
const sent = [];
global.document = { addEventListener: (kind, fn) => { if (kind === 'click') click = fn; } };
global.window = { NaotaSend: (text) => sent.push(text) };
require(path.join(__dirname, '..', '..', 'dashboard', 'chat-card.js'));

function button(within) {
  const it = { disabled: false, classList: { add() {} }, getAttribute: () => 'Duyệt bản A' };
  it.closest = (wanted) => (wanted === '.nt-card-btn' ? it : wanted === within ? {} : null);
  it.parentNode = { querySelectorAll: () => [it] };
  return it;
}
const press = (it) => click({ target: it, preventDefault() {} });

press(button('.msg-naota'));
assert.deepEqual(sent, ['Duyệt bản A']);

for (const place of ['.fe-preview', '.tin-nguoi2', '.ib-msg']) {
  const it = button(place);
  press(it);
  assert.equal(it.disabled, true);
}
assert.equal(sent.length, 1, 'only the answer spoke');

const inTeam = button('.doi-tin');
const heard = [];
window.NaotaCard.onSend({ contains: (it) => it === inTeam }, (text) => heard.push(text));
press(inTeam);
assert.deepEqual([heard, sent.length], [['Duyệt bản A'], 1]);
console.log('ok');
