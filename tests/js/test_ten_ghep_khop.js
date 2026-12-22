// When the dashboard's class and id names were renamed, two names built by joining a prefix and a key
// were renamed in one place only, so the two halves stopped meeting:
// - the Channels page tabs got the id "thekenh-<key>" but the panel still pointed aria-labelledby at
//   "ach-tab-<key>", an id that no longer exists (screen readers lost the panel's name);
// - a canary panel is made with data-action "canary-panel-<id>" but the line that removes the old one
//   looked for "thuKhung-<id>", so every refresh added one more panel under the card.
// Each prefix must be the same where the element is made and where it is looked up.
//   node tests/js/test_ten_ghep_khop.js
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const D = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(D, name), 'utf8');

// ---- Channels page: tab id, the panel's aria-labelledby, and the status dot lookup ----
const consoleJs = read('console.js');
const made = consoleJs.match(/role="tab" id="([\w-]+)\$\{channel\.key\}" data-ach-tab=/);
assert.ok(made, 'the channel tabs are built in console.js with id="<prefix>${channel.key}"');
const tabPrefix = made[1];
const labelled = consoleJs.match(/panel\.setAttribute\('aria-labelledby', '([\w-]+)' \+ key\)/);
assert.ok(labelled, "the channel panel sets aria-labelledby to '<prefix>' + key");
assert.strictEqual(labelled[1], tabPrefix, 'aria-labelledby points at the id the tab really has');
const dot = consoleJs.match(/root\.querySelector\(`#([\w-]+)\$\{def\.key\} /);
assert.ok(dot, 'the status dot is found through the tab id');
assert.strictEqual(dot[1], tabPrefix, 'the status dot lookup uses the tab id prefix');

// ---- Improvement page: the canary panel is removed by the same data-action it is made with ----
const canaryJs = read('improvement-candidates.js');
const removed = canaryJs.match(/card\.querySelector\('\[data-action="([\w-]+)' \+ id \+ '"\]'\)\?\.remove\(\)/);
assert.ok(removed, 'showCanary removes the previous panel by its data-action');
const box = canaryJs.match(/const box = el\('div', null, '([\w-]+)' \+ id\);/);
assert.ok(box, 'showCanary makes the panel with el(div, null, <prefix> + id)');
assert.strictEqual(removed[1], box[1], 'the panel is removed by the data-action it was made with');

// The same mistake anywhere else: a prefix joined to a key ("abc-' + x" or `abc-${x}`) that still
// appears in a file next to its renamed form would show up as two prefixes for one key name. Keep a
// small list of the renamed pairs so the old half cannot come back on its own.
const OLD_HALVES = ['ach-tab-', 'canary-panel-'];
for (const name of fs.readdirSync(D).filter((f) => f.endsWith('.js'))) {
  const src = read(name);
  for (const old of OLD_HALVES) {
    const joined = new RegExp(`['"\`]${old}(?:['"\`]\\s*\\+|\\$\\{)`);
    assert.ok(!joined.test(src), `${name} still joins the old prefix "${old}"`);
  }
}

console.log('ok - joined class/id prefixes match where they are made and looked up');
