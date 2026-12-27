// How the thinking level bar (dashboard/think-bar.js) is joined to the pages that show it.
// Run: node tests/js/test_think_bar_wiring.js
'use strict';
require('./_sample_words.js');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const ROOT = path.join(__dirname, '..', '..');
const dash = (name) => fs.readFileSync(path.join(ROOT, 'dashboard', name), 'utf8');
const VI = JSON.parse(dash('i18n/vi.json'));
const EN = JSON.parse(dash('i18n/en.json'));
const HTML = dash('index.html');
const PICKER = dash('model-picker.js');
const CONSOLE = dash('console.js');
const AGENT_CHAT = dash('inbox_agent_modes.js') + dash('inbox-side-wiring.js');
const STUDIO = dash('studio.js');

// What customers' machines hold today, written out by the bar this one replaces (release 1.175.0):
// the six stored codes in order, and the level it read from model names.
const STORED = {
  levels: ['off', 'low', 'medium', 'high', 'xhigh', 'ultra'],
  builtIn: [
    { model: 'gemini-9-flash-high', level: 'high' },
    { model: 'gemini-9-pro', level: null },
    { model: 'Gemini-9-Pro-MAX', level: 'ultra' },
    { model: 'x-minimal', level: 'low' },
    { model: 'x-low', level: 'low' },
    { model: 'x-medium', level: 'medium' },
    { model: 'x-xhigh', level: 'xhigh' },
    { model: 'claude-opus-5-5', level: null },
    { model: '', level: null },
  ],
};

// The bar loaded the way a page without a document would load it, with a chosen dictionary.
function load(dictionary) {
  const window = { t: (key) => dictionary[key] ?? key, addEventListener() {}, removeEventListener() {} };
  vm.runInNewContext(dash('think-bar.js'), { window });
  return window.NaotaThinkBar;
}

const cases = [];
const test = (name, fn) => cases.push([name, fn]);
const scriptAt = (name) => HTML.indexOf(`<script src="/static/${name}?v=`);

test('the page loads the bar and its styles, ahead of every page that shows it', () => {
  assert(scriptAt('think-bar.js') > 0);
  assert(/<link rel="stylesheet" href="\/static\/think-bar\.css\?v=\d+">/.test(HTML));
  for (const user of ['model-picker.js', 'console.js', 'inbox_agent_modes.js', 'studio.js']) {
    const at = scriptAt(user);
    if (at > 0) assert(scriptAt('think-bar.js') < at, user);
  }
});

test('nothing loads or asks for the bar that was replaced', () => {
  assert(!fs.existsSync(path.join(ROOT, 'dashboard', 'effort-slider.js')));
  for (const text of [HTML, PICKER, CONSOLE, AGENT_CHAT, STUDIO]) {
    assert(!/effort-slider|NaotaEffortSlider/.test(text));
  }
});

test('old data: the six codes stored on customers machines are the six levels, in order', () => {
  const bar = load(VI);
  assert.deepStrictEqual([...bar.LEVELS], STORED.levels);
  assert.deepStrictEqual(Array.from(bar.levels(), (level) => level.id), STORED.levels);
});

test('old data: every stored code shows its own name in both languages', () => {
  for (const dictionary of [VI, EN]) {
    const bar = load(dictionary);
    const names = STORED.levels.map((code) => bar.nameOf(code));
    assert.strictEqual(new Set(names).size, 6);
    names.forEach((name) => assert(name && !name.startsWith('thinkbar.'), name));
  }
});

test('old data: a stored code nobody knows reads as the first level', () => {
  const bar = load(VI);
  for (const broken of ['bay-ba', '', undefined, null, 'HIGH']) {
    assert.strictEqual(bar.nameOf(broken), bar.nameOf('off'));
  }
});

test('old data: models that carry their level are read as before, only for Antigravity', () => {
  const bar = load(VI);
  for (const { model, level } of STORED.builtIn) {
    assert.strictEqual(bar.builtInLevel('antigravity-cli', model), level, model);
    assert.strictEqual(bar.builtInLevel('openrouter', model), null, model);
  }
});

test('the bar has exactly the levels the server accepts, in the same order', () => {
  const source = fs.readFileSync(path.join(ROOT, 'server', 'engine.py'), 'utf8');
  const tuple = /^REASONING_LEVELS = \(([^)]*)\)/m.exec(source);
  assert(tuple);
  assert.deepStrictEqual(tuple[1].match(/[a-z]+/g), [...load(VI).LEVELS]);
});

test('the server and the bar agree on which model names carry a level', () => {
  const source = fs.readFileSync(path.join(ROOT, 'server', 'antigravity_cli.py'), 'utf8');
  const tuple = /_EFFORT_SUFFIXES = \(([^)]*)\)/.exec(source);
  assert(tuple);
  const suffixes = tuple[1].match(/[a-z]+/g);
  const bar = load(VI);
  assert(suffixes.length >= 6);
  suffixes.forEach((suffix) => assert(bar.builtInLevel('antigravity-cli', `some-model-${suffix}`), suffix));
  assert.strictEqual(bar.builtInLevel('antigravity-cli', 'some-model-fast'), null);
});

test('both dictionaries carry the bar words and still carry the chip and sheet titles', () => {
  const mine = (dictionary) => Object.keys(dictionary).filter((key) => key.startsWith('thinkbar.'));
  assert.deepStrictEqual(mine(VI), mine(EN));
  assert.strictEqual(mine(VI).length, 13);
  for (const key of ['eff.title', 'eff.head', 'models.eff_title']) assert(VI[key] && EN[key], key);
});

test('the names customers read in Vietnamese did not change', () => {
  const bar = load(VI);
  assert.deepStrictEqual(
    STORED.levels.map((code) => bar.nameOf(code)),
    ['Không nghĩ', 'Nhẹ', 'Vừa', 'Kỹ', 'Rất kỹ', 'Kỹ nhất'],
  );
});

test('chips and the assistant editor name the levels with the same words as the bar', () => {
  for (const text of [PICKER, STUDIO]) {
    STORED.levels.forEach((code) => assert(text.includes(`'thinkbar.level.${code}'`), code));
  }
  assert(/NaotaThinkBar\.nameOf\(/.test(CONSOLE));
  assert(/\.nameOf\(/.test(AGENT_CHAT));
});

test('chat box: the bar gets the model, the level, Fast mode with its note, and both saves', () => {
  const mount = PICKER.slice(PICKER.indexOf('function mountSlider() {'), PICKER.indexOf('function openEffort() {'));
  assert(/level: displayedEffort\(\),/.test(mount));
  assert(/provider: target\.provider,\s*model: target\.model,/.test(mount));
  assert(/onChange: applyEffort,/.test(mount));
  assert(/fast: \{\s*supported: fast\.supported,\s*on: settings\.fast,\s*note:/.test(mount));
  assert(/onFast: async \(on\) => \{[\s\S]*?postModelSettings\(\{ fast: settings\.fast \}\)/.test(mount));
});

test('chat box: Fast mode switched elsewhere, or a newer state, reaches the open bar', () => {
  const mark = PICKER.slice(PICKER.indexOf('function drawFastMark() {'), PICKER.indexOf('// FAST_STATE_BEGIN'));
  assert(/effortSlider\.update\(\{ fast: \{[^}]*on: settings\.fast[^}]*\} \}\)/.test(mark));
  assert(/window\.addEventListener\('naota:fast-changed'/.test(PICKER));
  const mount = PICKER.slice(PICKER.indexOf('function mountSlider() {'), PICKER.indexOf('function openEffort() {'));
  assert(/reloadFastReports\(\)/.test(mount));
});

test('Models page: each card and the background model open the bar with Fast mode', () => {
  const at = CONSOLE.indexOf("if (button.dataset.ordpop === 'eff') {");
  const sheet = CONSOLE.slice(at, CONSOLE.indexOf('opened(button, sheet, sliderUi);', at));
  assert(at > 0 && /NaotaThinkBar/.test(sheet));
  assert(/level: cur\.reasoning,/.test(sheet));
  assert(/provider: currentProvider,\s*model: cur\.model,/.test(sheet));
  assert(/fast: \{\s*supported: saveFn\.supported,\s*on: c\.fast,\s*note:/.test(sheet));
  assert(/onFast: async \(enabled\) => \{[\s\S]*?saveSetting\('model', \{ fast: enabled \}\)[\s\S]*?naota:fast-changed/.test(sheet));
  assert(/auxiliary: \{ reasoning: level \}/.test(sheet) && /profile: \{ provider: pid, reasoning: level \}/.test(sheet));
});

test('Models page: the label "Mức suy nghĩ" is drawn once, by the sheet, not a second time by the bar', () => {
  const at = CONSOLE.indexOf("if (button.dataset.ordpop === 'eff') {");
  const sheet = CONSOLE.slice(at, CONSOLE.indexOf('opened(button, sheet, sliderUi);', at));
  // The sheet draws its title once and the bar goes into that same sheet.
  assert.strictEqual(sheet.split("t('models.eff_title')").length - 1, 1);
  assert(/shell\(wrapper, 'suc-noi', t\('models\.eff_title'\), caption\)/.test(sheet));
  assert(/bar\.mount\(sheet\.body, \{/.test(sheet));
  assert(/popover\.className = 'ord-pop xep-tam ' \+ cssClass;/.test(CONSOLE));
  // Both say the same words to the owner, so only one of them may show.
  assert.strictEqual(VI['models.eff_title'], 'Mức suy nghĩ');
  assert.strictEqual(VI['thinkbar.title'], VI['models.eff_title']);
  const rules = dash('console.css').split('}').filter((rule) => /\.nthink-title\b/.test(rule));
  assert.strictEqual(rules.length, 1);
  assert(/\.ord-pop\.suc-noi \.nthink-title \{ display: none;/.test(rules[0] + '}'));
  // Only that sheet: under the chat box and in the Inbox the bar's title is the only one.
  assert(!/nthink-title/.test(dash('style.css')));
  assert.notStrictEqual(VI['eff.title'], VI['thinkbar.title']);
});

test('pull-up sheets: the bar keeps the text sizes those sheets showed in release 1.176.0', () => {
  // Read off the released style sheets: [sheet, part of the bar, size variable].
  const RELEASED = [
    ['.hopc-tam.is-open', ':is(.nthink-head, .nthink-current)', '--fs-ui'],
    ['.hopc-tam.is-open', '.nthink-ends', '--fs-sm'],
    ['.hopc-tam.is-open', '.nthink-lock', '--fs-md'],
    ['.xep-tam', ':is(.nthink-head, .nthink-current)', '--fs-body'],
    ['.xep-tam', '.nthink-ends', '--fs-sm'],
  ];
  for (const [sheet, part, size] of RELEASED) {
    const css = dash(sheet === '.xep-tam' ? 'console.css' : 'style.css');
    assert(css.includes(`${sheet} ${part} { font-size: var(${size}); }`), `${sheet} ${part}`);
  }
  // The rules name parts the bar really draws, and the bar's own sheet is left as delivered.
  const bar = dash('think-bar.css');
  ['.nthink-head {', '.nthink-current {', '.nthink-ends {', '.nthink-lock {'].forEach((rule) => assert(bar.includes(rule), rule));
  assert(!/hopc-tam|xep-tam/.test(bar));
});

test('Inbox agent chat: the bar opens on the discussion level, without a Fast mode switch', () => {
  const open = AGENT_CHAT.slice(AGENT_CHAT.indexOf('function mounted('), AGENT_CHAT.indexOf('function show('));
  assert(/effort\.mount\(box, \{ level: levelOf\(m\), provider: m\.provider, model: m\.model/.test(open));
  assert(/builtin: \(model, provider\) => bar\.builtInLevel\(provider, model\)/.test(AGENT_CHAT));
  assert(!/fast:/.test(open));
});

test('closing a panel takes the bar down, so nothing keeps listening', () => {
  assert(/function unmountSlider\(\) \{\s*if \(effortSlider\) \{\s*effortSlider\.destroy\(\);/.test(PICKER));
  assert(/if \(pop\.slider\) pop\.slider\.destroy\(\);/.test(CONSOLE));
  assert(/slider\.made\.destroy\(\);/.test(AGENT_CHAT));
});

test('the styles of the replaced bar are gone, the panel shell stays', () => {
  const css = dash('style.css') + dash('console.css');
  assert(!/\.suc-(dau|dau4|track|cv|ticks|anhnho|ghiam|khoa2|nhan2|gtri2|nhanh2)\b|\.eff-(faster|smarter)\b/.test(css));
  assert(/\.suc-noi \{ width:/.test(css));
});

let failed = 0;
for (const [name, fn] of cases) {
  try {
    fn();
    console.log(`ok   ${name}`);
  } catch (error) {
    failed++;
    console.log(`FAIL ${name}\n     ${error.stack}`);
  }
}
console.log(`${cases.length - failed}/${cases.length} passed`);
process.exit(failed ? 1 : 0);
