/*
 * With a file open, the fold button of the chat column must sit above the chat outline strip.
 *
 *   node tests/js/test_edit_chat_fold_above_outline.js
 *
 * The bug: opening a file on the Chat page moves the chat column to the right and gives it a fold
 * button in its top-right corner (.cedit-thu-btn, console.js). The outline strip (#troMarks,
 * chat-marks.js) runs down that same right edge. The button had z-index 3 and the strip 4, so
 * the strip covered it: hovering opened the outline list and clicks never reached the button.
 * Reproduced in Chromium with elementFromPoint.
 *
 * Both live in one stacking context (the transcript sets no z-index), so the button's z-index has
 * to stay above the strip's.
 */
const fs = require('fs');
const path = require('path');

const dashboardFile = (name) =>
  fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', name), 'utf8');
const consoleSource = dashboardFile('console.js');
const stylesheet = dashboardFile('style.css');

const failures = [];
function check(label, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${label}`);
  if (!passed) failures.push(label);
}

const stripLayer = stylesheet.match(/#troMarks\s*\{[^}]*z-index:\s*(\d+)/);
check('#troMarks sets a z-index', Boolean(stripLayer));
const buttonLayer = consoleSource.match(
  /\.trangtro-chinh\.edit-on > \.chatpage-slot > \.cedit-thu-btn\{[^}]*z-index:\s*(\d+)/,
);
check('.cedit-thu-btn sets a z-index', Boolean(buttonLayer));

if (stripLayer && buttonLayer) {
  const [buttonZ, stripZ] = [buttonLayer[1], stripLayer[1]];
  check(
    `the fold button (${buttonZ}) is above the outline strip (${stripZ})`,
    Number.parseInt(buttonZ, 10) > Number.parseInt(stripZ, 10),
  );
}

// The outline list (.dau-hop3) sits inside #troMarks, whose sticky position plus z-index forms a
// stacking context, so the list's own z-index cannot raise it over the button. Should that
// z-index ever leave #troMarks, this test needs another look.
check(
  '#troMarks is sticky (its own stacking context)',
  /#troMarks\s*\{[^}]*position:\s*sticky/.test(stylesheet),
);

if (failures.length) {
  console.error(`\n${failures.length} FAIL`);
  process.exit(1);
}
console.log('\nOK - the edit-mode chat fold button is clickable over the outline strip');
