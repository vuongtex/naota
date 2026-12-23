/* Dragging a file from the computer onto the main chat.

   The bug: the drop did nothing at all, no overlay and no attachment. The Teams page
   tags #khungtrangThan with data-localdrop to claim its own drop zone, and renderPage
   replaces #khungtrangThan with cloneNode(false), which copies every attribute. The Chat page
   then borrows that very node, so after a single visit to Teams the main chat's drop
   handler took the whole chat for another page's drop zone and ignored the file.

   The chat's own half (drop, overlay, staying out of data-localdrop zones) is held by
   test_chat_composer.js, "3 dropping" and "ex.5 3". Guarded here: a page swap strips the
   data-localdrop tag, and the Teams page still puts it on.

   Run: node tests/js/test_main_chat_drop.js */
'use strict';
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (fileName) => fs.readFileSync(path.join(dashboardDir, fileName), 'utf8');
const consoleJs = readDashboard('console.js');
const indexHtml = readDashboard('index.html');

const failedChecks = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failedChecks.push(label);
}
const firstMatch = (source, pattern) => (source.match(pattern) || [''])[0];

check('index.html keeps the drop overlay element', /id="dropOverlay"/.test(indexHtml));
// Part 1: swapping pages must not carry the Teams drop tag along.
const renderPageSource = firstMatch(
  consoleJs,
  /async function renderPage\(key\) \{[\s\S]*?\n\t\}\n/,
);
check('renderPage was found', renderPageSource.length > 0);
const cloneOffset = renderPageSource.indexOf('node.cloneNode(false)');
const stripOffset = renderPageSource.indexOf("node.removeAttribute('data-localdrop')");
check('renderPage strips data-localdrop from the new #khungtrangThan', stripOffset > 0);
check(
  '... straight after cloning, before any page draws',
  cloneOffset > 0 &&
    stripOffset > cloneOffset &&
    renderPageSource.indexOf("if (key === 'chat')") > stripOffset,
);

// Part 2: replay the swap on a tiny fake DOM node and confirm the tag is gone.
function makeFakeNode(attributeEntries) {
  return {
    attrs: new Map(attributeEntries),
    cloneNode() {
      return makeFakeNode(this.attrs);
    },
    removeAttribute(name) {
      this.attrs.delete(name);
    },
    hasAttribute(name) {
      return this.attrs.has(name);
    },
    parentNode: { replaceChild() {} },
  };
}
if (cloneOffset > 0 && stripOffset > cloneOffset) {
  const teamsTaggedBody = makeFakeNode([
    ['id', 'khungtrangThan'],
    ['class', 'khungtrang-than'],
    ['data-localdrop', ''],
  ]);
  // Run renderPage's own lines from the clone up to and including the strip.
  const swapCode =
    renderPageSource.slice(renderPageSource.indexOf('const latest'), stripOffset) +
    "node.removeAttribute('data-localdrop');";
  const runSwap = new Function('node', swapCode.replace(/\/\/[^\n]*/g, '') + '\nreturn node;');
  const swappedBody = runSwap(teamsTaggedBody);
  check('swapped node still carries its id', swappedBody.hasAttribute('id'));
  check(
    'swapped node no longer carries data-localdrop',
    !swappedBody.hasAttribute('data-localdrop'),
  );
}

// Part 3: Teams still tags itself, so drops on that page keep working.
check(
  'teams.js still tags its page data-localdrop while rendering',
  /node\.setAttribute\('data-localdrop', ''\)/.test(readDashboard('teams.js')),
);

if (failedChecks.length) {
  console.log('\n' + failedChecks.length + ' FAIL');
  process.exit(1);
}
console.log('\nEverything passed.');
