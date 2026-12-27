/* Opening a list of AI models on a phone must not raise the on-screen keyboard. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (name) => fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', name), 'utf8');

let coarse = false;
global.window = { matchMedia: () => ({ matches: coarse }) };
global.document = { addEventListener() {} };
new Function('window', 'document', read('model-list.js'))(window, document);
const { mayFocusSearch } = window.NaotaModelList;
assert.equal(mayFocusSearch(), true, 'a computer: ready to type');
coarse = true;
assert.equal(mayFocusSearch(), false, 'a phone: the keyboard stays down');
window.matchMedia = undefined;
assert.equal(mayFocusSearch(), true, 'an old browser behaves as before');

// Every page that opens the list asks first.
assert.match(read('studio.js'), /if \(typing \|\| !mayFocus \|\| mayFocus\(\)\) \{\s*search\.focus\(\)/);
assert.match(read('inbox_agent_modes.js'), /if \(box && !\(ports\.touch && ports\.touch\(\)\)\) box\.focus\(\)/);
assert.match(read('inbox-side-wiring.js'), /touch: \(\) => Boolean\(.*!root\.NaotaModelList\.mayFocusSearch\(\)\)/);
assert.match(read('model-picker.js'), /if \(typing \|\| !isTouchScreen\(\)\) \{\s*search\.focus\(\)/);
console.log('ok');
