/* Inbox: a message its sender took back on Zalo says so, also when the page already showed it.

       node tests/js/test_inbox_recalled.js
*/
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '../..');
const CV = fs.readFileSync(path.join(ROOT, 'dashboard/conversations.js'), 'utf8');
const vi = require('../../dashboard/i18n/vi.json');
let bad = 0;
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) bad++;
}
function source(name) {
  const at = CV.indexOf('function ' + name + '(');
  return CV.slice(at, CV.indexOf('\n\t}\n', at) + 4);
}

const line = new Function(
  'window',
  'esc',
  'ic',
  source('recalledHtml') + '\nreturn recalledHtml;',
)({ t: (key) => vi[key] }, String, () => '');
check('an ordinary message has no such line', line({ metadata: {} }) === '' && line({}) === '');
check('a recalled one says so', line({ metadata: { recalled: 5 } }).includes('Đã thu hồi'));
check('the bubble carries the line', source('renderMessage').includes('recalledHtml(msg)'));

const msgs = [{ id: 1, text: 'a' }, { id: 2, metadata: { recalled: 3 } }, { id: 3, metadata: { x: 1 } }];
const note = new Function('_msgs', source('noteRecalled') + '\nreturn noteRecalled;')(msgs);
check('nothing recalled, nothing redrawn', note({}) === false && note(undefined) === false);
check('one known already is no news', note({ 2: 3 }) === false);
check('a new one is noted once', note({ 3: 9 }) === true && note({ 3: 9 }) === false);
check('its other data stays', msgs[2].metadata.x === 1 && msgs[2].metadata.recalled === 9);
check('the poll asks for it and redraws', /noteRecalled\(data\.recalled\)\) _threadSig = ''/.test(CV));

process.exit(bad ? 1 : 0);
