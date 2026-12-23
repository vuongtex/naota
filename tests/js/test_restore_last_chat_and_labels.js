/* Startup keeps the right chat on screen even when the brain list and the
   translation dictionary both arrive late. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (fileName) => fs.readFileSync(path.join(dashboardDir, fileName), 'utf8');
const appSource = readDashboard('app.js');
const sessionsSource = readDashboard('sessions-ui.js');
const consoleSource = readDashboard('console.js');

// Cut a top-level `function name(...) { ... }` out of a source file, up to the
// first closing brace that sits at column 0.
function extractFunction(source, fnName) {
  const from = source.indexOf('function ' + fnName + '(');
  assert.ok(from >= 0, 'missing ' + fnName);
  const closing = source.indexOf('\n}', from);
  assert.ok(closing > from, 'unterminated ' + fnName);
  return source.slice(from, closing + 2);
}

// The code between the brain-change watcher and the realtime graph section.
function brainWatcherBlock(source) {
  const anchor = 'let prevBrainPath = currentBrainPath();';
  const from = source.indexOf(anchor);
  const until = source.indexOf('\n// == Realtime graph watch', from);
  return source.slice(from, until);
}

// Scenario: the chat pane restores a chat that belongs to a secondary brain first. Only
// later does brains-ui.js load the brain list and fire "change". That late event must not
// count as a switch, or it would wipe the chat that was just put back. (That the pane itself
// keeps the chat then: test_chat_reopen.js, 'a chat of another brain'.)
{
  const told = [];
  let activeBrain = 'brain';
  let changeHandler;
  const sandbox = vm.createContext({
    localStorage: { setItem() {} },
    window: {
      NaotaChatWiring: { start() {} },
      NaotaChatFrame: {
        cx: { room: { cur: { sid: 'last-viewed', brain: 'vault/other' } } },
        brainChanged: (brain) => told.push(['changed', brain]),
        brainsLoaded: () => told.push(['loaded']),
      },
    },
    currentBrainPath: () => activeBrain,
    graphSource: {
      value: 'brain',
      addEventListener: (eventName, handler) => {
        if (eventName === 'change') changeHandler = handler;
      },
    },
    chatVoice: {},
    pageKeepsChat: () => false,
    drawContextLine() {},
    updateUsage() {},
    autoLearnIfDue() {},
    refreshMainPane() {},
  });
  const script = brainWatcherBlock(appSource) + '\n' + extractFunction(appSource, 'startChat');
  vm.runInContext(script, sandbox);
  sandbox.startChat();

  // The brain list lands and selects the brain the restored chat came from.
  activeBrain = 'vault/other';
  sandbox.graphSource.value = 'path:vault/other';
  changeHandler();
  assert.deepEqual(told, [['loaded']], 'late brain restoration must not look like a switch');

  // A genuine switch by the user still has to reach the chat pane.
  activeBrain = 'brain';
  sandbox.graphSource.value = 'brain';
  changeHandler();
  assert.deepEqual(told[1], ['changed', 'brain'], 'a real brain switch must still be told');
}

// Labels built in JS before vi.json has loaded need a data-i18n hook so that
// applyDom() can translate them once the dictionary arrives.
// The two side tabs come from one builder: its button carries the hook, and each call
// passes its own key.
assert.ok(
  sessionsSource.includes("tab('chat', 'message-circle', 'sess.tab_chat')") &&
    sessionsSource.includes("tab('files', 'folder-tree', 'sess.tab_files')"),
  'both side tabs are built with their label key',
);
// The search box takes its placeholder key from phKey, set just before it.
assert.ok(
  /const phKey = compact \? 'sess\.search_ph_kenh' : 'sess\.search_ph';/.test(sessionsSource),
  'the search placeholder key is chosen per column',
);
const lateLabels = [
  {
    source: sessionsSource,
    marker: 'class="benphien-the2" data-tab="${key}"',
    key: 'data-i18n="${labelKey}"',
  },
  { source: sessionsSource, marker: 'class="benphien-moi"', key: 'sess.new_chat' },
  { source: sessionsSource, marker: 'class="benphien-tim"', key: 'data-i18n-ph="${phKey}"' },
  { source: consoleSource, marker: 'class="cp-ico-btn cp-min"', key: 'cs.cp_min' },
];
for (const { source, marker, key } of lateLabels) {
  const at = source.indexOf(marker);
  assert.ok(at >= 0, 'missing dynamic control ' + marker);
  const nearby = source.slice(at, at + 350);
  assert.ok(
    nearby.includes('data-i18n') && nearby.includes(key),
    key + ' cannot be translated after load',
  );
}

console.log('OK - last chat restored and late labels translatable');
