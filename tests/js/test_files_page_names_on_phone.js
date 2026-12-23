/* On a phone the Files page shows file and folder names; the buttons go on a line under them.

   node tests/js/test_files_page_names_on_phone.js */
'use strict';
const fs = require('fs');
const path = require('path');
const source = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'console.js'), 'utf8');
let failed = 0;
function check(name, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + name);
  if (!passed) failed++;
}
const start = source.search(/@media\(max-width:640px\)\{\s*\.fm-row/);
const phone = start < 0 ? '' : source.slice(start, source.indexOf('\n    }', start));
check('rows wrap on a narrow screen', /\.fm-row[^{]*\{flex-wrap:wrap/.test(phone));
check('the name keeps nearly the whole line and may break', /\.fm-name\{flex:1 1 calc\(100% - \d+px\);white-space:normal/.test(phone));
check('the buttons take their own line', /\.fm-row-act\{flex:1 1 100%/.test(phone));
process.exit(failed ? 1 : 0);
