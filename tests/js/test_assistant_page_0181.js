// the assistant page. A tag-menu filter for agents whose Auto is on, answers no longer run up to the outline bar
// (and the chat has no sideways scroll), and the Settings column uses the same smaller text scale as the team panel.
//
//     node tests/js/test_assistant_page_0181.js
'use strict';
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const D = path.join(root, 'dashboard');

global.window = {
  t: (k) => k,
  ic: () => '',
  addEventListener() {},
  removeEventListener() {},
  matchMedia: () => ({ matches: false }),
};
global.document = {
  getElementById: () => null,
  createElement: () => ({ classList: { add() {}, remove() {} }, appendChild() {} }),
  body: { classList: { add() {}, remove() {} } },
};
global.localStorage = { getItem: () => null, setItem() {} };
require(path.join(D, 'workspace.js'));
const W = window.NaotaWorkspace;
const src = fs.readFileSync(path.join(D, 'workspace.js'), 'utf8');
const css = fs.readFileSync(path.join(D, 'style.css'), 'utf8');
const ccss = fs.readFileSync(path.join(D, 'console.css'), 'utf8');
const vi = JSON.parse(fs.readFileSync(path.join(D, 'i18n', 'vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(D, 'i18n', 'en.json'), 'utf8'));
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (cond || !extra ? '' : '  ' + extra));
  if (!cond) fails++;
}

const ds = [
  { slug: 'a', name: 'Alpha', tags: ['Sales'] },
  { slug: 'b', name: 'Beta', tags: [] },
  { slug: 'c', name: 'Gamma', tags: ['Sales'] },
  { slug: 'd', name: 'Delta', tags: [] },
];
const rs = {
  a: { enabled: true, status: 'active' },
  b: { enabled: true, status: 'active' },
  c: { enabled: false, status: 'active' },
  d: { enabled: true, status: 'retired' },
};
check(
  'filter value for Auto on starts with a space, so it never clashes with a real tag',
  W.TAG_AUTO === ' auto' && W.TAG_AUTO !== W.TAG_NONE,
);
check(
  'Auto on: only agents whose Auto is enabled AND active',
  W.loc(ds, '', W.TAG_AUTO, true, rs)
    .map((x) => x.slug)
    .join() === 'a,b',
);
check(
  'Auto on combines with the search box',
  W.loc(ds, 'beta', W.TAG_AUTO, true, rs)
    .map((x) => x.slug)
    .join() === 'b',
);
check(
  'no Auto data yet: the Auto filter shows nobody instead of everybody',
  W.loc(ds, '', W.TAG_AUTO, true, undefined).length === 0,
);
check(
  'the other filters are unchanged',
  W.loc(ds, '', W.TAG_NONE, true, rs)
    .map((x) => x.slug)
    .join() === 'b,d' && W.loc(ds, '', '', true, rs).length === 4,
);
check(
  'the list passes the Auto map to the filter',
  /filterItems\(currentList\(\), view\.q, view\.nhom, byTag, view\.rs\)/.test(src),
);
check(
  'the pseudo filters are never turned into a tag key or reset as a missing tag',
  /view\.nhom && !isPseudoFilter\(view\.nhom\)\)\s*view\.nhom = resolveTagKey/.test(src) &&
    /if \(view\.nhom && !isPseudoFilter\(view\.nhom\)\) \{\s*var filterKey/.test(src),
);
check(
  'tag menu row: Auto on with its count and a bolt icon, only when the Auto module is loaded',
  /if \(window\.NaotaResonanceAgent\) \{\s*var autoCount = currentList\(\)\.filter\(function \(member\) \{\s*return autoIsOn\(view\.rs, member\.slug\);\s*\}\)\.length;/.test(
    src,
  ) &&
    /label: t\('ws\.tag_auto'\),\s*icon: 'zap',\s*right: String\(autoCount\)/.test(src) &&
    /view\.nhom === AUTO_ON\) barIcon = 'zap'/.test(src),
);
check(
  'label in vi and en',
  // Both languages name the Auto mode by its product name and are real translations, not the key.
  [vi, en].every((table) => /\bAuto\b/.test(table['ws.tag_auto'] || '')) &&
    vi['ws.tag_auto'] !== en['ws.tag_auto'],
);

check(
  'answers on the assistant page use the shared answer measure (no page-only 120ch widening)',
  !/max-width: min\(120ch/.test(ccss),
);
check(
  'the outline keeps a gutter of its own on the right, so it never lies on an answer',
  /setProperty\('padding-right', GUTTER_PX \+ 'px'\)/.test(
    fs.readFileSync(path.join(D, 'chat-outline.js'), 'utf8'),
  ),
);
check(
  'assistant Settings column: Auto block, goal card and pulse use 13.5px text and 14.5px headings, like the team panel',
  /\.kgian-phai \.cong-khung, \.kgian-phai \.cong-trthai,[\s\S]*?\.kgian-phai \.rs-card, \.doi-ben \.rs-card[^{]*\{ font-size: 13\.5px; \}/.test(
    ccss,
  ) &&
    /\.kgian-phai \.cong-tde, \.kgian-phai \.nhip-tde[\s\S]*?\{ font-size: 14\.5px; \}/.test(ccss),
);
check(
  'touch screens keep 16px selects in the side panels (iOS zooms in on smaller ones)',
  /@media \(pointer: coarse\) \{\s*\.kgian-phai select, \.doi-ben select \{ font-size: 16px; \}/.test(
    ccss,
  ),
);
const dash = String.fromCharCode(0x2014),
  en2 = String.fromCharCode(0x2013);
check('no em or en dash in workspace.js', !src.includes(dash) && !src.includes(en2));
process.exit(fails ? 1 : 0);
