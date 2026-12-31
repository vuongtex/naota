/* Add a channel: what to fill in opens under the chosen channel; on a phone the personal Zalo card keeps its width.

       node tests/js/test_add_channel_form_place.js
*/
const fs = require('fs');
const path = require('path');
const read = (rel) => fs.readFileSync(path.join(__dirname, '../../dashboard', rel), 'utf8');
let bad = 0;
const check = (name, ok) => {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) bad++;
};
check(
  'the form and the card hint move under the chosen channel',
  /if \(on\) option\.after\(hintEl, dialog\.querySelector\('#hthoaiTokenPart'\)\);/.test(read('conversations.js')),
);
const css = read('console.css');
check(
  'phone: the words take the row, the button goes below',
  /max-width: 640px\) \{\s*\.hthoai-kenh-khac \.hthoai-nguon \{ flex-wrap: wrap; \}\s*\.hthoai-kenh-khac \.hthoai-nguon-chu \{ flex-basis/.test(css),
);
process.exit(bad ? 1 : 0);
