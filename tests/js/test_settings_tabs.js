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

const railIds = railSandbox.groups.flatMap((group) => group.items).map((item) => item.id);
assert.ok(
  !railIds.some((id) => ['pet', 'usage', 'chatbots'].includes(id)),
  'retired page ids must not come back through the fallback for ungrouped items',
);
assert.ok(
  !railIds.some((id) => ['logs', 'logins', 'share'].includes(id)),
  'pages in the footer menu must not also appear on the sidebar',
);

for (const id of ['terminal', 'plugins', 'webhooks'])
  assert.ok(railIds.includes(id), id + ' sits on the sidebar itself');

// Part 2: navigateTo with old ids and with Settings tabs.
const navState = { active: 'home', settingsTab: 'general' };
const renderLog = [];
let left = 0; // how often the borrowed #quickSet block was handed back
const navSandbox = {
  Alpine: { store: () => navState },
  TRANG_GOP: { runtime: 'usage' },
  TRANG_CUOI_KEY: 'naota_last_page',
  localStorage: { setItem() {} },
  window: { NaotaSettingsPage: { leave: () => left++ } },
  document: { body: { classList: { toggle() {} } } },
  _pageLeave: null,
  renderPage: (id) => renderLog.push([id, navState.settingsTab]),
  refreshModelUi() {},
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

assert.ok(left > 0);
left = 0;
navigate('settings', true, 'voice');
navigate('settings', true, 'general');
assert.equal(left, 0, 'a tab switch inside Settings keeps the borrowed block');
for (const target of ['share', 'account', 'logs']) {
  left = 0;
  navigate(target);
  assert.equal(left, 1, 'leaving Settings hands the borrowed block back');
  assert.equal(navState.active, target, target + ' remains a page of its own');
}

// Part 3 (the borrowed #quickSet block survives page draws) is in test_settings_page.js.
console.log('OK - settings aliases and same-page tab navigation');
