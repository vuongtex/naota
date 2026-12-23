// Run: node tests/js/test_long_paste.js   (a small fake page; looks and stacking need a real browser)
'use strict';
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const eq = assert.deepEqual;
const read = (name) => fs.readFileSync(`${__dirname}/../../dashboard/${name}`, 'utf8');

class FakeNode {
  constructor(page, tag) {
    Object.assign(this, { page, tag, children: [], parent: null, attrs: {}, on: {}, value: '', log: [] });
  }
  append(...kids) { for (const k of kids) { k.parent = this; this.children.push(k); } }
  remove() {
    if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this);
    this.parent = null;
  }
  get isConnected() { return this === this.page.body || !!(this.parent && this.parent.isConnected); }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(type, fn) { (this.on[type] ||= []).push(fn); }
  dispatchEvent(e) { assert(e.bubbles); this.fire(e.type); }
  fire(type) {
    const e = { target: this, preventDefault() {} };
    for (let n = this; n; n = n.parent) { n.log.push(type); for (const fn of n.on[type] || []) fn(e); }
  }
  focus() { this.page.document.activeElement = this; }
  showModal() { assert(this.isConnected); this.modal = true; }
  setSelectionRange(a, b, d = 'none') { this.selectionStart = a; this.selectionEnd = b; this.selectionDirection = d; }
  setRangeText(s, a, b, mode) {
    assert.equal(mode, 'end');
    this.value = this.value.slice(0, a) + s + this.value.slice(b);
    this.setSelectionRange(a + s.length, a + s.length);
  }
  all() { return [this, ...this.children.flatMap((c) => c.all())]; }
}

const VI = {
  'paste.title': 'Đoạn dán dài', 'paste.note': '{chars} ký tự, {lines} dòng, đủ chữ', 'paste.preview': 'Đoạn vừa dán',
  'paste.cancel': 'Thôi', 'paste.attach': 'Gửi file', 'paste.inline': 'Dán thẳng',
};
const LONG = 'x'.repeat(12001);

function page({ words = VI, lang = 'vi', value = 'chao anh nhe', clock = [9, 5, 2] } = {}) {
  const p = { files: [], keys: [] };
  const body = p.body = new FakeNode(p, 'body');
  const box = p.box = new FakeNode(p, 'textarea');
  p.document = { body, documentElement: { lang }, createElement: (t) => new FakeNode(p, t) };
  body.append(box);
  box.value = value;
  box.setSelectionRange(5, 8, 'backward');
  const window = {
    t: (k, v = {}) => (words[k] || k).replace(/\{(\w+)\}/g, (_, n) => v[n]),
    addEventListener: (type, fn, capture) => { assert(type === 'keydown' && capture); p.keys.push(fn); },
    removeEventListener: (type, fn) => { p.keys = p.keys.filter((k) => k !== fn); },
  };
  class FixedDate extends Date { constructor() { super(2026, 0, 2, ...clock); } }
  vm.runInNewContext(read('long-paste.js'), { window, document: p.document, File, Event, Date: FixedDate });
  p.ask = (text, extra) => window.askLongPaste({ text, box, attach: (f) => p.files.push(f), ...extra });
  p.dialog = () => body.children.find((c) => c.tag === 'dialog');
  p.part = (tag) => p.dialog().all().filter((n) => n.tag === tag);
  p.click = (i) => p.part('button')[i].fire('click'); // 0 cancel, 1 file, 2 inline
  p.press = (key, shiftKey) => {
    const e = { key, shiftKey, preventDefault() { e.prevented = true; }, stopImmediatePropagation() { e.stopped = true; } };
    p.keys.slice().forEach((fn) => fn(e));
    return e;
  };
  p.state = () => [box.value, box.selectionStart, box.selectionEnd, box.selectionDirection];
  return p;
}
function opened(options, text = LONG, extra = {}) {
  const p = page(options);
  p.before = p.state();
  p.done = p.ask(text, extra);
  return p;
}

const lines = (n, sep = '\n') => Array(n).fill('a').join(sep);
const tests = {};
const test = (name, fn) => { tests[name] = fn; };

test('H1 12,000 characters or 150 lines do not ask, one more does', () => {
  const emoji = '😀'.repeat(12000); // one emoji is one character
  for (const ok of ['x'.repeat(12000), lines(150), lines(150) + '\n', emoji, '']) assert.equal(page().ask(ok), null);
  for (const long of [LONG, lines(151), emoji + 'x']) assert(page().ask(long));
});
test('H1 CRLF and a lone CR are one newline and one character', () => {
  for (const sep of ['\r\n', '\r']) {
    for (const ok of [lines(150, sep), 'x'.repeat(11999) + sep]) assert.equal(page().ask(ok), null);
    for (const long of [lines(151, sep), 'x'.repeat(12000) + sep]) assert(page().ask(long));
  }
});
test('H1 a million characters: asked, whole, in the preview, the box and the file', async () => {
  const [big, want] = ['\r\n', '\n'].map((sep) => ('dòng chữ' + sep).repeat(110000) + 'hết' + sep[0] + 'rồi');
  const p = opened({ value: '' }, big);
  assert(p.part('textarea')[0].value === want);
  p.click(1);
  assert(await p.files[0].text() === want);
  p.ask(big);
  p.click(2);
  assert(p.box.value === want);
});
test('H2 a short paste touches nothing', () => {
  const p = opened({}, 'ngắn');
  eq([p.done, p.state(), p.box.log, p.dialog(), p.keys], [null, p.before, [], undefined, []]);
});
test('H3 title, grouped numbers, read-only preview, three buttons in order', () => {
  const p = opened();
  assert.equal(p.part('h2')[0].textContent, 'Đoạn dán dài');
  assert.equal(p.part('p')[0].textContent, '12.001 ký tự, 1 dòng, đủ chữ');
  assert.equal(p.part('textarea')[0].readOnly, true);
  eq(p.part('button').map((b) => [b.textContent, b.className]),
    [['Thôi', 'gcard-btn ghost'], ['Gửi file', 'gcard-btn ghost'], ['Dán thẳng', 'gcard-btn']]);
  // Spanish leaves four digits ungrouped unless told; a malformed lang must not throw.
  assert.match(opened({ lang: 'es' }, lines(1500)).part('p')[0].textContent, /1\.500 dòng/);
  assert(opened({ lang: 'not a tag!' }).dialog());
});
test('H4 inline replaces the selection, caret after it, input event, focus', async () => {
  const p = opened();
  p.box.setSelectionRange(0, 0); // a browser that forgets the selection
  p.click(2);
  eq(p.state(), ['chao ' + LONG + ' nhe', 12006, 12006, 'none']);
  eq([p.box.log, await p.done, p.files, p.dialog()], [['input'], 'inline', [], undefined]);
  assert.equal(p.document.activeElement, p.box);
});
test('H5 file name from the local clock, type and content', async () => {
  const p = opened();
  p.click(1);
  eq([p.files[0].name, p.files[0].type, await p.files[0].text()], ['van-ban-dan-090502.txt', 'text/plain', LONG]);
  eq([p.state(), p.box.log, await p.done, p.files.length], [p.before, [], 'file', 1]);
  assert(p.document.activeElement === p.box);
});
const mouse = (p, down, up) => { // browsers aim the click at the common ancestor
  for (const [node, type] of [[down, 'mousedown'], [up, 'mouseup'], [down === up ? up : p.dialog(), 'click']]) node.fire(type);
};
test('H6 button, Escape, the back gesture and the dimmed area all cancel', async () => {
  const ways = [(p) => p.click(0), (p) => p.press('Escape'), (p) => p.dialog().fire('cancel'),
    (p) => mouse(p, p.dialog(), p.dialog())];
  for (const way of ways) {
    const p = opened();
    way(p);
    eq([p.state(), p.box.log, p.files, p.dialog(), p.keys], [p.before, [], [], undefined, []]);
    assert(await p.done === 'cancel' && p.document.activeElement === p.box);
  }
});
test('H6 a drag across the edge, either way, leaves the box open', () => {
  const p = opened();
  const [dim, text] = [p.dialog(), p.part('textarea')[0]];
  for (const [down, up] of [[text, dim], [dim, text], [text, text]]) mouse(p, down, up);
  assert(p.dialog());
});
test('H7 markup is only ever text', () => {
  const html = '<img src=x onerror=alert(1)></textarea><script>x</script>'.repeat(300);
  assert.equal(opened({}, html).part('textarea')[0].value, html);
  assert(!/innerHTML|outerHTML|insertAdjacentHTML/.test(read('long-paste.js')));
});
test('H8 starts on inline, Tab and Shift+Tab circle through four stops', () => {
  const p = opened();
  const [a, b, c] = p.part('button');
  const [t] = p.part('textarea');
  assert(p.document.activeElement === c && !p.press('Enter').prevented);
  for (const [shift, stops] of [[false, [t, a, b, c, t]], [true, [c, b, a, t, c]]]) {
    for (const want of stops) { assert(p.press('Tab', shift).prevented); assert.equal(p.document.activeElement, want); }
  }
  p.document.activeElement = null; // after a click on plain text
  assert(p.press('Tab', true).prevented && p.document.activeElement === c);
});
test('H8 Escape goes no further than this box, and later ones are left alone', () => {
  const p = opened();
  const [first, second] = [p.press('Escape'), p.press('Escape')];
  assert(first.prevented && first.stopped && !second.stopped);
});
test('H9 a named modal dialog with a named preview', () => {
  const p = opened();
  const { modal, attrs } = p.dialog();
  const names = { 'aria-modal': 'true', 'aria-labelledby': p.part('h2')[0].id, 'aria-describedby': p.part('p')[0].id };
  eq([modal, attrs], [true, names]);
  assert.equal(p.part('textarea')[0].attrs['aria-label'], 'Đoạn vừa dán');
});
test('H10 redrawn chat box or another group: no text, no file, no error', async () => {
  for (const redraw of [true, false]) for (const button of [1, 2]) {
    let here = true;
    const p = opened({}, LONG, { isCurrent: () => here });
    if (redraw) p.box.remove(); else here = false;
    p.click(button);
    eq([p.state(), p.files, await p.done, p.dialog()], [p.before, [], 'stale', undefined]);
  }
});
test('H10 text changed meanwhile: use the present caret; never two boxes', () => {
  const p = opened();
  assert.equal(p.ask(LONG), p.done);
  p.box.value = 'chao'; // caret kept at 5 to 8, now past the end
  p.click(2);
  assert.equal(p.box.value, 'chao' + LONG);
  p.ask(LONG);
  p.dialog().remove(); // thrown away by the page: the next paste still asks
  assert(p.ask(LONG) && p.dialog() && p.keys.length === 1);
});
test('H11 without words: short English, never a key', () => {
  const p = opened({ words: {} });
  assert.equal(p.part('p')[0].textContent, 'Characters: 12,001. Lines: 1. Nothing is cut off.');
  const shown = p.dialog().all().map((n) => n.textContent || n.attrs['aria-label']).filter(Boolean);
  assert(shown.length === 6 && !shown.join().includes('paste.'));
});
test('Section 3 imposed sizes and page colours are in the stylesheet', () => {
  const css = read('long-paste.css');
  for (const s of ['720px', '90dvh', '50vh', 'min-height: 160px', 'min-height: 42px', 'resize: vertical', 'pre-wrap',
    '--panel-solid', '--surface-2', '--text)', '--text2', '--border']) assert(css.includes(s), s);
  assert(!css.includes('gcard-btn') && !(css + read('long-paste.js')).includes('\u2014'));
});

(async () => {
  for (const [name, fn] of Object.entries(tests)) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { process.exitCode = 1; console.log('FAIL ' + name + '\n' + e.stack); }
  }
  console.log(Object.keys(tests).length + ' tests, ' + (process.exitCode ? 'some FAILED' : 'all passed'));
})();
