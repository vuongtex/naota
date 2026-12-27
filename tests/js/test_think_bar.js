// Run: node tests/js/test_think_bar.js
'use strict';
require('./_sample_words.js');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

// The bar's files live in dashboard/; its words are the thinkbar.* entries of the two dictionaries.
const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const words = (lang) => {
  const all = JSON.parse(fs.readFileSync(path.join(DASHBOARD, 'i18n', `${lang}.json`), 'utf8'));
  return JSON.stringify(Object.fromEntries(Object.entries(all).filter(([key]) => key.startsWith('thinkbar.'))));
};
const read = (name) => {
  const lang = /^think-bar\.(vi|en)\.json$/.exec(name);
  return lang ? words(lang[1]) : fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
};
const SOURCE = read('think-bar.js');
const VI = JSON.parse(read('think-bar.vi.json'));
const EN = JSON.parse(read('think-bar.en.json'));
const CODES = ['off', 'low', 'medium', 'high', 'xhigh', 'ultra'];

class Target {
  constructor() { this.listeners = []; }
  addEventListener(type, fn) { this.listeners.push({ type, fn }); }
  removeEventListener(type, fn) { this.listeners = this.listeners.filter((l) => l.type !== type || l.fn !== fn); }
  fire(type, init = {}) {
    const event = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...init };
    this.listeners.filter((l) => l.type === type).forEach((l) => l.fn(event));
    return event;
  }
}

class Node extends Target {
  constructor(tag, page) {
    super();
    Object.assign(this, { tag, page, children: [], attrs: {}, style: {}, className: '', hidden: false, text: '', parent: null });
    this.classList = {
      toggle: (name, on) => {
        const names = new Set(this.className.split(' ').filter(Boolean));
        if (on) names.add(name); else names.delete(name);
        this.className = [...names].join(' ');
      },
    };
  }
  set textContent(value) { this.text = String(value); this.children = []; }
  get textContent() { return this.text + this.children.map((c) => c.textContent).join(''); }
  set innerHTML(_) { throw new Error('innerHTML must not be used'); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  append(...nodes) { nodes.forEach((n) => { n.parent = this; this.children.push(n); }); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = null; }
  setPointerCapture(id) { this.captured = id; }
  focus() { this.page.focused = this; this.fire('focus'); }
  getBoundingClientRect() { return { left: 100, width: this.page.width }; }
  all() { return [this, ...this.children.flatMap((c) => c.all())]; }
}

// No canvas, matchMedia, ResizeObserver or animation frames on purpose: see L2.
function page(dictionary = VI) {
  const window = new Target();
  const p = { width: 500, window, dictionary, focused: null };
  window.t = (key) => p.dictionary[key] ?? key;
  p.host = () => new Node('div', p);
  vm.runInNewContext(SOURCE, { window, document: { createElement: (tag) => new Node(tag, p), createElementNS: (ns, tag) => new Node(tag, p) } });
  p.api = window.NaotaThinkBar;
  return p;
}

function setup(options = {}, p = page()) {
  const host = p.host();
  const log = [];
  const fastLog = [];
  const bar = p.api.mount(host, { onChange: (l) => log.push(l), onFast: (on) => fastLog.push(on), ...options });
  const find = (test) => host.all().find(test);
  const slider = find((n) => n.attrs.role === 'slider');
  const toggle = find((n) => n.attrs.role === 'switch');
  const visible = (n) => { for (let x = n; x; x = x.parent) if (x.hidden) return false; return true; };
  const shown = () => host.all().filter((n) => n.text && visible(n)).map((n) => n.text);
  const at = (part, more) => ({ pointerId: 1, button: 0, clientX: 100 + part * 500, clientY: 0, pointerType: 'mouse', buttons: 1, ...more });
  return {
    p, host, log, fastLog, bar, slider, toggle, shown, visible,
    root: () => host.children[0],
    level: () => CODES[slider.attrs['aria-valuenow']],
    down: (part, more) => slider.fire('pointerdown', at(part, more)),
    move: (part, more) => slider.fire('pointermove', at(part, more)),
    up: (part, more) => slider.fire('pointerup', at(part, { buttons: 0, ...more })),
    cancel: (more) => slider.fire('pointercancel', at(0, more)),
    key: (key, more) => slider.fire('keydown', { key, ...more }),
    describedBy: (n) => find((x) => x.id === n.attrs['aria-describedby']).textContent,
  };
}

const cases = [];
const test = (name, fn) => cases.push([name, fn]);
const same = (actual, expected) => assert.strictEqual(JSON.stringify(actual), JSON.stringify(expected));
const has = (s, text) => assert(s.shown().includes(text), `"${text}" not in ${JSON.stringify(s.shown())}`);
const lacks = (s, text) => assert(!s.shown().includes(text), `"${text}" should not be shown`);

test('S1 six evenly spaced levels, name follows the drag', () => {
  const s = setup({ level: 'off' });
  same(s.p.api.LEVELS, CODES);
  const ticks = s.host.all().filter((n) => n.className.includes('nthink-tick')).map((n) => Math.round(parseFloat(n.style.left)));
  same(ticks, [0, 20, 40, 60, 80, 100]);
  s.down(0);
  CODES.forEach((code, i) => { s.move(i / 5); has(s, VI[`thinkbar.level.${code}`]); });
});

test('S1 both dictionaries: same keys, distinct names, no long dashes, all keys used in full', () => {
  same(Object.keys(VI), Object.keys(EN));
  for (const d of [VI, EN]) assert.strictEqual(new Set(CODES.map((c) => d[`thinkbar.level.${c}`])).size, 6);
  Object.keys(VI).forEach((k) => assert(SOURCE.includes(`'${k}'`), k));
  const files = ['think-bar.js', 'think-bar.css', 'think-bar.vi.json', 'think-bar.en.json'];
  files.forEach((f) => assert(!/[\u2013\u2014]/.test(read(f)), f));
});

test('S2 end labels, recommended hint only at medium, note at the top', () => {
  const s = setup({ level: 'low' });
  has(s, 'Nhanh hơn'); has(s, 'Kỹ hơn'); lacks(s, VI['thinkbar.recommended']);
  s.bar.update({ level: 'medium' }); has(s, VI['thinkbar.recommended']);
  s.bar.update({ level: 'ultra' }); has(s, VI['thinkbar.deepest']); lacks(s, VI['thinkbar.recommended']);
});

test('S3 snaps to the nearest level and stops at both ends', () => {
  const s = setup({ level: 'off' });
  s.down(0.29); assert.strictEqual(s.level(), 'low');
  s.move(0.31); assert.strictEqual(s.level(), 'medium');
  s.move(9); assert.strictEqual(s.level(), 'ultra');
  s.move(-9); assert.strictEqual(s.level(), 'off');
  assert.strictEqual(s.slider.captured, 1);
});

test('S4 example 1: press near four fifths jumps to xhigh, one report', () => {
  const s = setup({ level: 'low' });
  s.down(0.81); s.move(0.8); s.up(0.8);
  same(s.log, ['xhigh']);
});

test('S4 example 2: a drag reports each level once', () => {
  const s = setup({ level: 'off' });
  s.down(0);
  for (let i = 0; i <= 100; i++) s.move(i / 100);
  for (let i = 100; i >= 58; i--) s.move(i / 100);
  s.up(0.58);
  same(s.log, ['low', 'medium', 'high', 'xhigh', 'ultra', 'xhigh', 'high']);
});

test('S4 same level and outside changes are not reported', () => {
  const s = setup({ level: 'high' });
  s.down(0.6); s.up(0.6);
  s.bar.update({ level: 'low' });
  assert.strictEqual(s.level(), 'low'); has(s, 'Nhẹ'); same(s.log, []);
});

test('S4 host echoing the level back from its callback does not loop', () => {
  let count = 0;
  const s = setup({ level: 'off', onChange: (level) => { count++; s.bar.update({ level }); } });
  s.key('End');
  assert.strictEqual(count, 1); assert.strictEqual(s.level(), 'ultra');
});

test('S5 arrows, Home, End; page does not scroll; other keys left alone', () => {
  const s = setup({ level: 'medium' });
  for (const key of ['ArrowRight', 'ArrowUp', 'ArrowLeft', 'ArrowDown', 'Home', 'End']) assert(s.key(key).defaultPrevented, key);
  same(s.log, ['high', 'xhigh', 'high', 'medium', 'off', 'ultra']);
  assert(!s.key('Tab').defaultPrevented);
  assert(!s.key('ArrowLeft', { altKey: true }).defaultPrevented);
  assert.strictEqual(s.level(), 'ultra');
});

test('S5 example 6: End then right stays at ultra with one report', () => {
  const s = setup({ level: 'low' });
  s.key('End');
  assert(s.key('ArrowRight').defaultPrevented);
  same(s.log, ['ultra']);
});

test('S6 screen reader gets a labelled slider whose value is the name', () => {
  const s = setup({ level: 'medium' });
  const a = s.slider.attrs;
  same([a['aria-valuemin'], a['aria-valuemax'], a['aria-valuenow'], a['aria-valuetext'], a['aria-label']], ['0', '5', '2', 'Vừa', 'Mức suy nghĩ']);
  assert.strictEqual(s.slider.tabIndex, 0);
  assert.strictEqual(s.describedBy(s.slider), VI['thinkbar.recommended']);
});

test('S7 interrupted finger drag keeps the level until a new touch', () => {
  const s = setup({ level: 'off' });
  const touch = { pointerType: 'touch' };
  s.down(0, touch); s.move(0.4, touch); s.cancel(touch); s.move(1, touch); s.up(1, touch);
  assert.strictEqual(s.level(), 'medium');
  s.down(0.8, { ...touch, pointerId: 2 }); s.up(0.8, { ...touch, pointerId: 2 });
  assert.strictEqual(s.level(), 'xhigh');
});

test('S7 a vertical swipe that starts on the bar changes nothing', () => {
  const s = setup({ level: 'low' });
  s.down(0.9, { pointerType: 'touch' }); s.move(0.9, { pointerType: 'touch', clientY: 30 }); s.cancel({ pointerType: 'touch' });
  same(s.log, []);
});

test('S7 losing capture or missing the mouse release ends the drag; second finger ignored', () => {
  const s = setup({ level: 'off' });
  s.down(0.2);
  s.down(1, { pointerId: 9 }); s.move(1, { pointerId: 9 }); assert.strictEqual(s.level(), 'low');
  s.slider.fire('lostpointercapture', { pointerId: 1, target: {} }); s.move(0.4); assert.strictEqual(s.level(), 'medium');
  s.slider.fire('lostpointercapture', { pointerId: 1 }); s.move(1); assert.strictEqual(s.level(), 'medium');
  s.down(0.4); s.move(1, { buttons: 0 }); s.move(1); assert.strictEqual(s.level(), 'medium');
  s.down(1, { button: 2 }); assert.strictEqual(s.level(), 'medium');
});

test('S8 unknown or missing level is the first one', () => {
  for (const level of [undefined, null, '', 'max', 'HIGH', 3, 'toString', {}]) assert.strictEqual(setup({ level }).level(), 'off');
  const s = setup({ level: 'high' });
  s.bar.update({ level: 'nope' }); assert.strictEqual(s.level(), 'off'); same(s.log, []);
});

test('S9 example 3: built-in level shows name and reason, no bar; fast mode still works', () => {
  const s = setup({ level: 'low', provider: 'antigravity-cli', model: 'gemini-9-flash-high', fast: { on: false, supported: true, note: 'n' } });
  assert(!s.visible(s.slider)); has(s, 'Kỹ'); has(s, VI['thinkbar.locked']); lacks(s, 'Nhẹ');
  s.toggle.fire('click'); same(s.fastLog, [true]);
  s.bar.focus(); assert.strictEqual(s.p.focused, s.toggle);
  s.bar.update({ provider: 'openrouter' });
  assert(s.visible(s.slider)); has(s, 'Nhẹ'); lacks(s, VI['thinkbar.locked']); same(s.log, []);
});

test('S9 example 4: free model has a bar; a drag stops when the model becomes locked', () => {
  const s = setup({ level: 'off', provider: 'antigravity-cli', model: 'gemini-9-pro' });
  assert(s.visible(s.slider));
  s.down(0.2); s.bar.update({ model: 'x-max' }); s.move(1);
  same(s.log, ['low']); has(s, 'Kỹ nhất');
});

test('S10 level questions answered without drawing, even with no page at all', () => {
  const box = vm.createContext({});
  vm.runInContext(SOURCE, box);
  const { builtInLevel: ask, LEVELS } = box.NaotaThinkBar;
  same(LEVELS, CODES);
  const g = (model) => ask('antigravity-cli', model);
  same(['minimal', 'low', 'medium', 'high', 'xhigh', 'max'].map((x) => g(`m-${x}`)), ['low', 'low', 'medium', 'high', 'xhigh', 'ultra']);
  assert.strictEqual(g('Claude-MAX'), 'ultra');
  for (const m of ['gemini-9-pro', 'high', 'm-high-2', 'm-ultra', '', null, undefined]) assert.strictEqual(g(m), null);
  assert.strictEqual(ask('openrouter', 'gemini-9-flash-high'), null);
  const { api } = page(EN);
  same(api.levels().map((l) => l.name), ['Off', 'Light', 'Medium', 'High', 'Very high', 'Max']);
  assert.strictEqual(api.nameOf('xhigh'), 'Very high');
});

test('S11 switch toggles, reports, and follows outside changes silently', () => {
  const s = setup({ fast: { on: false, supported: true, note: ({ on }) => (on ? 'ON' : 'OFF') } });
  has(s, 'OFF');
  s.toggle.fire('click'); assert.strictEqual(s.toggle.attrs['aria-checked'], 'true'); has(s, 'ON');
  s.bar.update({ fast: { on: false } }); assert.strictEqual(s.toggle.attrs['aria-checked'], 'false'); has(s, 'OFF');
  same(s.fastLog, [true]);
  const plain = setup(); assert(!plain.visible(plain.toggle));
});

test('S11 unsupported: dimmed, click ignored, note readable and safe', () => {
  const s = setup({ fast: { on: true, supported: false, note: '<b>x</b>' } });
  s.toggle.fire('click');
  same(s.fastLog, []); assert.strictEqual(s.toggle.attrs['aria-disabled'], 'true');
  has(s, '<b>x</b>'); assert.strictEqual(s.describedBy(s.toggle), '<b>x</b>');
});

test('S11 N3 note is visible without hover and re-read when the customer gets to it', () => {
  let note = 'old';
  const s = setup({ fast: { on: false, supported: true, note: () => note } });
  has(s, 'old');
  note = 'new'; s.toggle.focus(); has(s, 'new');
  note = 'newer'; s.toggle.parent.fire('pointerenter'); has(s, 'newer');
  s.bar.update({ fast: { note: 'pushed' } }); has(s, 'pushed');
});

test('S12 example 5: lively only while fast mode is really on, never with reduced motion', () => {
  const s = setup({ fast: { on: false, supported: true } });
  const live = () => s.root().className.includes('is-live');
  assert(!live()); s.toggle.fire('click'); assert(live());
  s.bar.update({ fast: { supported: false } }); assert(!live());
  s.bar.update({ fast: null }); assert(!live());
  const css = read('think-bar.css');
  const start = css.indexOf('@media (prefers-reduced-motion: no-preference)');
  const guarded = css.slice(start, css.indexOf('@keyframes'));
  assert(!/(animation|transition):/.test(css.replace(guarded, '')));
  assert.match(guarded, /\.is-live [^{]*\{[^}]*animation:/);
  assert.strictEqual(guarded.match(/animation:/g).length, 2);
  assert(!/requestAnimationFrame|setInterval|setTimeout/.test(SOURCE));
});

test('S15 bolt beside the label: unread by screen readers, dims with the switch, moves only while on', () => {
  const s = setup({ fast: { on: false, supported: true, note: 'n' } });
  const bolts = s.host.all().filter((n) => n.attrs.class === 'nthink-bolt');
  assert.strictEqual(bolts.length, 1);
  const [bolt] = bolts;
  same([bolt.tag, bolt.attrs['aria-hidden'], bolt.children[0].tag], ['svg', 'true', 'path']);
  assert(bolt.children[0].attrs.d.length > 0);
  // Same wrapper as the words "Fast mode", and that wrapper is what the unsupported rule dims.
  assert.strictEqual(bolt.parent.parent, s.toggle); assert.strictEqual(bolt.parent.textContent, 'Fast mode');
  const css = read('think-bar.css');
  assert(css.includes('.nthink-switch[aria-disabled="true"] > * { opacity:'));
  assert(!/url\(|@import/.test(css));
  const guarded = css.slice(css.indexOf('@media (prefers-reduced-motion: no-preference)'), css.indexOf('@keyframes'));
  assert.match(guarded, /\.is-live \.nthink-bolt \{[^}]*animation:[^}]*infinite/);
  assert(!/\.nthink-bolt[^{]*\{[^}]*animation/.test(css.replace(guarded, '')));
  const live = () => s.root().className.includes('is-live');
  assert(!live()); s.toggle.fire('click'); assert(live());
  s.bar.update({ fast: { supported: false } }); assert(!live());
});

test('S16 sparks only on the filled part, follow the level, none when fast mode is off', () => {
  const s = setup({ level: 'off', fast: { on: true, supported: true } });
  const fill = s.host.all().find((n) => n.className === 'nthink-fill');
  const sparks = () => s.host.all().filter((n) => n.className === 'nthink-spark');
  const lit = () => sparks().filter(s.visible).length;
  const inFill = (n) => { for (let x = n; x; x = x.parent) if (x === fill) return true; return false; };
  assert(sparks().length > 0 && sparks().every(inFill));
  assert.strictEqual(lit(), 0); assert.strictEqual(fill.style.width, '0%');
  s.bar.update({ level: 'medium' }); const perGap = lit() / 2; assert(perGap >= 2, 'several sparks per gap');
  // Shown groups share the fill evenly, so each is one gap wide and the fill edge is the spark edge.
  assert.strictEqual(fill.children.filter(s.visible).length, 2); assert.strictEqual(fill.style.width, '40%');
  s.down(1); assert.strictEqual(lit(), perGap * 5);
  s.move(0.2); assert.strictEqual(lit(), perGap);
  s.toggle.fire('click'); assert.strictEqual(lit(), 0);
  s.toggle.fire('click'); assert.strictEqual(lit(), perGap);
  s.bar.update({ fast: { supported: false } }); assert.strictEqual(lit(), 0);
  s.bar.update({ fast: null }); assert.strictEqual(lit(), 0);
  assert.strictEqual(setup({ level: 'ultra' }).host.all().filter((n) => n.className === 'nthink-spark' && s.visible(n)).length, 0);
});

test('S16 reduced motion: sparks stay visible and still, nothing runs', () => {
  const css = read('think-bar.css');
  const guarded = css.slice(css.indexOf('@media (prefers-reduced-motion: no-preference)'), css.indexOf('@keyframes'));
  const plain = css.replace(guarded, '').split('@keyframes')[0];
  const base = /\.nthink-spark \{([^}]*)\}/.exec(plain)[1];
  assert.match(base, /background: var\(--on-accent\)/); assert.match(base, /width: 2px; height: 2px/);
  assert(!/opacity|display|visibility|animation|transition/.test(base));
  assert.match(/\.nthink-fill \{([^}]*)\}/.exec(plain)[1], /overflow: hidden/);
  assert.match(guarded, /\.is-live \.nthink-spark \{[^}]*animation:[^}]*infinite/);
  assert(!/requestAnimationFrame|setInterval|setTimeout|getContext/.test(SOURCE));
});

test('S13 bars are independent, focusable, and leave nothing behind', () => {
  const p = page();
  const a = setup({ level: 'low' }, p);
  const b = setup({ level: 'high' }, p);
  a.key('End'); assert.strictEqual(b.level(), 'high'); same(b.log, []);
  assert.notStrictEqual(a.slider.attrs['aria-describedby'], b.slider.attrs['aria-describedby']);
  a.bar.focus(); assert.strictEqual(p.focused, a.slider);
  a.bar.destroy(); a.bar.destroy(); a.bar.update({ level: 'low' }); a.bar.focus();
  assert.strictEqual(a.host.children.length, 0); assert.strictEqual(p.window.listeners.length, 1);
  b.key('Home'); same(b.log, ['off']);
  b.bar.destroy(); assert.strictEqual(p.window.listeners.length, 0);
});

test('S14 L1 hidden at first: presses are ignored, then right at any width', () => {
  const s = setup({ level: 'low' });
  s.p.width = 0; s.down(0.5); s.up(0.5); same(s.log, []);
  s.p.width = 200;
  s.down(0, { clientX: 100 + 200 }); assert.strictEqual(s.level(), 'ultra');
  s.p.width = 1000; s.move(0, { clientX: 100 + 200 }); assert.strictEqual(s.level(), 'low');
  s.host.all().filter((n) => n.style.left).forEach((n) => assert(n.style.left.endsWith('%')));
});

test('L2 needs no drawing feature and survives a refused pointer capture', () => {
  const s = setup({ level: 'off', fast: { on: true, supported: true } });
  s.slider.setPointerCapture = () => { throw new Error('gone'); };
  s.down(0.4); s.move(0.6); same(s.log, ['medium', 'high']);
});

test('L3 destroyed mid-drag, also from inside the callback: no error, no report', () => {
  const s = setup({ level: 'off' });
  s.down(0.2); s.bar.destroy(); s.move(1); s.up(1); s.key('End'); s.toggle.fire('click');
  same(s.log, ['low']);
  let count = 0;
  const r = setup({ level: 'off', onChange: () => { count++; r.bar.destroy(); } });
  r.down(0.2); r.move(1); assert.strictEqual(count, 1);
});

test('N1 N2 text follows the language at once; colours only from theme variables', () => {
  const s = setup({ level: 'high', fast: { on: false, supported: true } }, page({}));
  has(s, 'thinkbar.level.high');
  s.p.dictionary = EN; s.p.window.fire('naota:i18n');
  has(s, 'High'); has(s, 'Thinking level'); assert.strictEqual(s.slider.attrs['aria-valuetext'], 'High');
  assert(!/#[0-9a-f]{3,8}\b|rgba?\(|hsl/i.test(read('think-bar.css')));
});

test('N4 host picks the recommended level; nonsense falls back to medium', () => {
  const s = setup({ level: 'high', recommended: 'high' });
  has(s, VI['thinkbar.recommended']);
  s.bar.update({ recommended: 'nope' }); lacks(s, VI['thinkbar.recommended']);
  s.bar.update({ level: 'medium' }); has(s, VI['thinkbar.recommended']);
});

let failed = 0;
for (const [name, fn] of cases) {
  try { fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n     ${error.stack}`); }
}
console.log(`${cases.length - failed}/${cases.length} passed`);
process.exit(failed ? 1 : 0);
