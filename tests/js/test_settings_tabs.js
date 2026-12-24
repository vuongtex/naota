/* Legacy page ids still have to land on the right Settings tab, also when Settings is already
   open. Switching tabs inside Settings must keep the static controls and their handlers alive. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const consoleSource = fs.readFileSync(path.join(__dirname, '../../dashboard/console.js'), 'utf8');

// Cut out the body of one top-level function of console.js (tab indent, ends at "\n\t}").
function extractFunction(name) {
  const start = consoleSource.search(new RegExp('\t(?:async )?function ' + name + '\\('));
  assert.ok(start >= 0, 'console.js has no function ' + name);
  return consoleSource.slice(start, consoleSource.indexOf('\n\t}', start) + 3);
}
const idsOf = (items) => Array.from(items, (item) => item.id);

// Part 1: the sidebar layout.
const railSandbox = { ICON: {}, GICON: {}, t: (key) => key };
vm.createContext(railSandbox);
const railBlock = consoleSource.slice(
  consoleSource.indexOf('\tconst RAIL_ITEMS ='),
  consoleSource.indexOf('\tconst VIEW_META ='),
);
vm.runInContext(
  railBlock + '\nglobalThis.groups = railGroups(); globalThis.menu = railMenu();',
  railSandbox,
);

// Since 1.3.0 the sidebar is one flat column ending in Models, Settings, Account (as in 1.2.1).
// Update is just the button next to the version in the footer (each item lives in one place), so
// no list carries it; the footer menu holds the advanced pages.
assert.deepEqual(idsOf(railSandbox.groups.at(-1).items), ['models', 'settings', 'account']);
assert.deepEqual(idsOf(railSandbox.menu.main), []);
assert.deepEqual(idsOf(railSandbox.menu.adv), ['logins', 'share']);
assert.deepEqual(idsOf(railSandbox.groups[0].items), ['home', 'chat', 'conversations', 'tasks']);

const railIds = railSandbox.groups.flatMap((group) => group.items).map((item) => item.id);
assert.ok(
  !railIds.some((id) => ['pet', 'usage', 'chatbots'].includes(id)),
  'retired page ids must not come back through the fallback for ungrouped items',
);
assert.ok(
  !railIds.some((id) => ['logs', 'logins', 'share'].includes(id)),
  'pages in the footer menu must not also appear on the sidebar',
);

// Part 1b: the owner's own layout (Arrange menu).
const plan = (saved) => {
  railSandbox.saved = saved;
  // Through JSON, so the lists belong to this realm and deepEqual can compare them.
  return Object.fromEntries(
    JSON.parse(vm.runInContext('JSON.stringify([...railPlan(saved)])', railSandbox)),
  );
};
const allPages = (layout) => Object.values(layout).flat().sort();
const defaults = plan([]);
assert.deepEqual(defaults.cong_cu, ['browser', 'terminal']);
const mine = plan(['chat', 'home', 'terminal', '@ket_noi', 'mcp', '@gone', 'nope', 'chat', '@nang_cao', 'office']);
assert.deepEqual(mine.top.slice(0, 3), ['chat', 'home', 'terminal']);
assert.equal(mine.ket_noi[0], 'mcp');
assert.deepEqual(mine.nang_cao, ['office', 'logins', 'share'], 'hidden pages live in Advanced');
assert.ok(mine.top.includes('tasks'), 'a page the saved list lacks shows in its usual section');
assert.deepEqual(allPages(mine), allPages(defaults), 'no page is ever lost or doubled');
railSandbox.saved = [];
const tokens = JSON.parse(vm.runInContext('JSON.stringify(railTokens(saved))', railSandbox));
assert.deepEqual(plan(tokens), defaults, 'the saved form reads back to the same layout');

// The box itself: hide with the eye, bring back, and reset.
let box = null;
railSandbox.window = {
  NaotaReorder: {
    open: (o) => (box = o),
    saveTags: (scope, ids) => [scope, [...ids]],
    sameOrder: (a, b) => a.join() === b.join(),
  },
};
vm.runInContext('railArrange()', railSandbox);
const at = (items, id) => items.findIndex((item) => item.id === id);
const hidden = box.toggle.apply(box.items, at(box.items, 'terminal'));
assert.ok(box.toggle.isOff(hidden, at(hidden, 'terminal')));
const back = box.toggle.apply(hidden, at(hidden, 'terminal'));
assert.deepEqual(idsOf(back), idsOf(box.items), 'hide then show puts the page back');
const shown = box.toggle.apply(box.items, at(box.items, 'share'));
assert.ok(!box.toggle.isOff(shown, at(shown, 'share')));
assert.equal(at(shown, 'share'), 4, 'a page that starts in Advanced comes out at the end of the top part');
const homeHidden = box.toggle.apply(box.items, 0);
assert.equal(at(box.toggle.apply(homeHidden, at(homeHidden, 'home')), 'home'), 3);
assert.deepEqual(box.save(idsOf(box.items)), ['rail', []], 'the default layout is stored as empty');
assert.equal(box.save(idsOf(hidden))[1].at(-1), 'terminal');
assert.deepEqual(idsOf(box.reset.items()), idsOf(box.items));

// Part 2: navigateTo with old ids and with Settings tabs.
const navState = { active: 'home', settingsTab: 'general' };
const renderLog = [];
const navSandbox = {
  Alpine: { store: () => navState },
  TRANG_GOP: { runtime: 'usage' },
  TRANG_CUOI_KEY: 'naota_last_page',
  localStorage: { setItem() {} },
  window: {},
  document: { body: { classList: { toggle() {} } } },
  _pageLeave: null,
  renderPage: (id) => renderLog.push([id, navState.settingsTab]),
  refreshModelUi() {},
  parkQuickSet() {},
  recomputeGraph() {},
  _tabHoiThoaiCho: '',
};
vm.createContext(navSandbox);
vm.runInContext(extractFunction('navigateTo'), navSandbox);
const navigate = (...args) => navSandbox.navigateTo(...args);

// [old page id, Settings tab it should open]
const legacyTargets = [
  ['usage', 'usage'],
  ['pet', 'pet'],
  ['runtime', 'usage'],
];
for (const [target, expectedTab] of legacyTargets) {
  navigate(target);
  assert.equal(navState.active, 'settings', target + ' should highlight Settings in the sidebar');
  assert.equal(navState.settingsTab, expectedTab);
  assert.deepEqual(renderLog.at(-1), ['settings', expectedTab]);
}

navigate('settings', true, 'voice');
assert.equal(navState.settingsTab, 'voice');
const rendersBefore = renderLog.length;
navigate('settings', true, 'voice');
assert.equal(
  renderLog.length,
  rendersBefore,
  'clicking the tab already open must not reset its form',
);

navigate('settings');
assert.equal(navState.settingsTab, 'general', 'Settings from the sidebar opens General');
navigate('settings', true, 'invalid');
assert.equal(navState.settingsTab, 'general', 'an unknown tab falls back to General');
navigate('settings', true, 'updates');
assert.equal(navState.active, 'logs', 'the former Settings > Update tab now opens the Update page');

for (const target of ['share', 'account', 'logs']) {
  navigate(target);
  assert.equal(navState.active, target, target + ' remains a page of its own');
}

// Part 3: renderPage swaps khungtrangThan for a clone. Before that it must hand borrowed controls back
// to their holder, or a tab switch on the same page detaches #quickSet and later visits lose it.
const quickSetHolder = {
  appendChild(node) {
    node.parentNode = this;
  },
};
const quickSet = { parentNode: null, value: 'unchanged', onchange: () => 'still wired' };
let currentBody;
const bodyParent = {
  replaceChild(fresh) {
    assert.equal(quickSet.parentNode, quickSetHolder, 'controls were detached before being parked');
    currentBody = fresh;
  },
};
currentBody = {
  cloneNode: () => ({ parentNode: bodyParent, removeAttribute() {} }),
  parentNode: bodyParent,
};
quickSet.parentNode = currentBody;

const elementsById = { quickSet, quickSetHolder };
const renderSandbox = {
  body: () => currentBody,
  _renderGen: 0,
  STUDIO_PAGES: [],
  NHOM_TRANG: {},
  // renderPage first looks up the lazily loaded code group of the page (nap-cham.js).
  window: {},
  document: { getElementById: (id) => (Object.hasOwn(elementsById, id) ? elementsById[id] : null) },
  renderSettingsPage() {},
  renderSettings() {},
};
vm.createContext(renderSandbox);
vm.runInContext(
  extractFunction('parkQuickSet') + '\n' + extractFunction('renderPage'),
  renderSandbox,
);

(async () => {
  await renderSandbox.renderPage('settings');
  assert.equal(quickSet.value, 'unchanged');
  assert.equal(quickSet.onchange(), 'still wired');
  // The voice card dropped its own OpenAI key field (the key now lives on the Models page) and its
  // Save button; every field saves on change (see test_voice_settings_simple.js).
  assert.ok(
    !consoleSource.includes('getElementById("vpOaKey")') &&
      !consoleSource.includes('getElementById("vpSave")'),
    'the voice card must not bring back a second OpenAI key field',
  );
  console.log('OK - settings aliases, same-page tab navigation, and preserved controls');
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
