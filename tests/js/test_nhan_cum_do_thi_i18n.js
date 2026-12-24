/* The folder labels on the brain map must be drawn again once the dictionary arrives.

   Seen on 1.176.0: the graph answered before the dictionary did, so the labels showed "app.cl_notes"
   and "app.cl_share" until the page was reloaded. The leftover sweep in i18n/index.js cannot fix them,
   because their texts need values ({n}, {p}). */
'use strict';
const fs = require('fs');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'app.js'), 'utf8');
let failed = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) failed += 1;
}

const start = source.indexOf('let categoriesTimer');
const end = source.indexOf('function readCustomBrains');
check('found the redraw block in app.js', start > 0 && end > start);

const listeners = {};
const drawn = [];
const run = new Function(
  'window',
  'drawConceptLabels',
  'cache',
  'let categoriesCache = cache;\n' + source.slice(start, end) + '\nreturn (next) => { categoriesCache = next; };',
);
const setCache = run(
  { addEventListener: (name, handler) => (listeners[name] = handler) },
  (categories, total) => drawn.push([categories, total]),
  null,
);

check('listens for the dictionary', typeof listeners['naota:i18n'] === 'function');
listeners['naota:i18n']();
check('nothing drawn yet: nothing to redraw', drawn.length === 0);
const folders = [{ name: 'Wiki', count: 3 }];
setCache({ categories: folders, total: 25 });
listeners['naota:i18n']();
check('dictionary arrives: same folders, same total, drawn once', drawn.length === 1 && drawn[0][0] === folders && drawn[0][1] === 25);

console.log(failed ? `\nFAIL ${failed}` : '\nok');
process.exit(failed ? 1 : 0);
