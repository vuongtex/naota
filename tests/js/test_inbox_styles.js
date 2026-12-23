// What the inbox relies on in the style sheets: things that broke before and that no script test can see.
//
//     node tests/js/test_inbox_styles.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const V5 = read('inbox-v5.css'), COMPACT = read('inbox-compact.css'), CONSOLE = read('console.css');
const ALL = V5 + COMPACT + CONSOLE;
const GROUP = JSON.parse(/id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/.exec(read('index.html'))[1]).hoithoai.join(' ');
let red = 0;
const check = (label, body) => { try { body(); console.log('ok   ' + label); } catch (err) { red++; console.log('FAIL ' + label + '\n     ' + err.message.split('\n')[0]); } };

check('the compact sheet comes right after inbox-v5.css, both before the scripts', () => {
  assert.ok(GROUP.indexOf('inbox-v5.css') < GROUP.indexOf('inbox-compact.css') && GROUP.indexOf('inbox-compact.css') < GROUP.indexOf('inbox-core.js'));
});
check('a closed panel really hides', () => assert.match(V5, /\.hthu-noi\[hidden\] \{ display: none; \}/));
check('the Filter button sits inside the search box, which holds it in place', () => {
  assert.match(COMPACT, /\.hthu-v5 \.hthu-fbtn \{ position: absolute;/);
  assert.match(read('inbox-list.js'), /<span class="hthu-swrap">.*<button type="button" class="hthu-fbtn"[^>]*><\/button><\/span>/);
});
check('only the picture directly in an empty state is large, never the small ones beside its words', () => {
  assert.match(CONSOLE, /\.hthoai-trong > svg/);
  assert.ok(!/\.hthoai-trong svg/.test(CONSOLE));
});
check('an open chat hides the list on a phone', () => assert.match(ALL, /\.thread-on[^{]*\.hthoai-listcol[^{]*\{[^}]*display: none/));
check('while a draft card is edited with the phone keyboard up, the rest steps aside', () => {
  assert.ok(V5.includes('body.kb-open .hthoai-tin2.ag-on:has(.trolyc-sua:focus) .trolyc-compose'));
});
check('the token row of a channel form really hides', () => assert.ok(CONSOLE.includes('#hthoaiTokenHang[hidden]')));
check('a busy A.I. box stays still for people who asked for less motion', () => {
  assert.match(ALL, /@media \(prefers-reduced-motion: reduce\)[\s\S]{0,600}hthu-aiw/);
});
process.exitCode = red ? 1 : 0;
