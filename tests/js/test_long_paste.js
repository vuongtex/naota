// Run: node tests/js/test_long_paste.js   (a small fake page; looks and stacking need a real browser)
'use strict';
const [fs, vm, assert] = ['fs', 'vm', 'assert'].map((name) => require(name));
const eq = assert.deepEqual;
const read = (name) => fs.readFileSync(`${__dirname}/../../dashboard/${name}`, 'utf8');

class FakeNode {
  constructor(page, tag) { Object.assign(this, { page, tag, children: [], parent: null, attrs: {}, on: {}, value: '', log: [] }); }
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
function page({ words = VI, lang = 'vi', browser = 'vi', value = 'chao anh nhe', clock = [9, 5, 2] } = {}) {
  const p = { files: [], keys: [] };
  const body = p.body = new FakeNode(p, 'body');
  const box = p.box = new FakeNode(p, 'textarea');
  p.document = { body, documentElement: { lang }, createElement: (t) => new FakeNode(p, t) };
  body.append(Object.assign(box, { value }));
  box.setSelectionRange(5, 8, 'backward');
  const window = {
    t: (k, v = {}) => (words[k] || k).replace(/\{(\w+)\}/g, (_, n) => v[n]),
    addEventListener: (type, fn, capture) => { assert(type === 'keydown' && capture); p.keys.push(fn); },
    removeEventListener: (type, fn) => { p.keys = p.keys.filter((k) => k !== fn); },
  };
  class FixedDate extends Date { constructor() { super(2026, 0, 2, ...clock); } }
  const scope = vm.createContext({ window, document: p.document, File, Event, Date: FixedDate, browser });
  vm.runInContext(`{ const real = Number.prototype.toLocaleString; // the browser's own language
    Number.prototype.toLocaleString = function (l = browser, o) { return real.call(this, l, o); }; }
${read('long-paste.js')}`, scope);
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
  return Object.assign(p, { before: p.state(), done: p.ask(text, extra) });
}

const lines = (n, sep = '\n') => Array(n).fill('a').join(sep);
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

const note = (p) => p.part('p')[0].textContent;
test('H1 12,000 characters or 150 lines do not ask, one more does', () => {
  for (const ok of ['x'.repeat(12000), lines(150), '😀'.repeat(6000), '']) assert.equal(page().ask(ok), null);
  // A final newline is one more line; an emoji is two UTF-16 units.
  for (const [long, chars, rows] of [[LONG, '12.001', 1], [lines(151), 301, 151], [lines(150) + '\n', 300, 151],
    ['😀'.repeat(6001), '12.002', 1]]) assert.equal(note(opened({}, long)), `${chars} ký tự, ${rows} dòng, đủ chữ`);
});
test('H1 CRLF and a lone CR are one newline and one character', () => {
  for (const sep of ['\r\n', '\r']) eq(
    [lines(150, sep), 'x'.repeat(11999) + sep, lines(151, sep), 'x'.repeat(12000) + sep].map((s) => !!page().ask(s)),
    [false, false, true, true]);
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
test('H3 H9 a named modal dialog: title, named read-only preview, three buttons in order', () => {
  const p = opened();
  const [[title], [words], [preview]] = ['h2', 'p', 'textarea'].map(p.part);
  eq([title.textContent, preview.readOnly, preview.attrs['aria-label']], ['Đoạn dán dài', true, 'Đoạn vừa dán']);
  eq([p.dialog().modal, p.dialog().attrs],
    [true, { 'aria-modal': 'true', 'aria-labelledby': title.id, 'aria-describedby': words.id }]);
  eq(p.part('button').map((b) => [b.textContent, b.className]),
    [['Thôi', 'gcard-btn ghost'], ['Gửi file', 'gcard-btn ghost'], ['Dán thẳng', 'gcard-btn']]);
});
test('H3 numbers follow the browser, not the language of the page', () => { // Spanish leaves 1426 ungrouped unless told
  for (const [lang, browser, n, want] of [['vi', 'en-US', 14426, '14,426'], ['en', 'vi', 14426, '14.426'],
    ['vi', 'es', 1426, '1.426']]) assert(note(opened({ lang, browser }, '\n'.repeat(n))).startsWith(want + ' ký tự'));
});
test('H4 inline replaces the selection, caret after it, input event, focus', async () => {
  const p = opened();
  p.box.setSelectionRange(0, 0); // a browser that forgets the selection
  p.click(2);
  eq(p.state(), ['chao ' + LONG + ' nhe', 12006, 12006, 'none']);
  eq([p.box.log, await p.done, p.files, p.dialog()], [['input'], 'inline', [], undefined]);
  assert(p.document.activeElement === p.box);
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
test('H6 H8 button, Escape, the back gesture and the dimmed area all cancel', async () => {
  for (const way of [(p) => p.click(0), (p) => p.press('Escape'), (p) => p.dialog().fire('cancel'),
    (p) => mouse(p, p.dialog(), p.dialog())]) {
    const p = opened();
    way(p);
    eq([p.state(), p.box.log, p.files, p.dialog(), p.keys], [p.before, [], [], undefined, []]);
    assert(await p.done === 'cancel' && p.document.activeElement === p.box);
  }
  const p = opened(); // Escape goes no further than this box; later ones are left alone
  eq([1, 2].map(() => p.press('Escape')).map((e) => [e.prevented, e.stopped]), [[true, true], [undefined, undefined]]);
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
  const [t, a, b, c] = [...p.part('textarea'), ...p.part('button')];
  assert(p.document.activeElement === c && !p.press('Enter').prevented);
  for (const [shift, stops] of [[false, [t, a, b, c, t]], [true, [c, b, a, t, c]]]) {
    for (const want of stops) { assert(p.press('Tab', shift).prevented); assert.equal(p.document.activeElement, want); }
  }
  p.document.activeElement = null; // after a click on plain text
  assert(p.press('Tab', true).prevented && p.document.activeElement === c);
});
test('H10 redrawn chat box or another group: every button is a silent cancel', async () => {
  for (const redraw of [true, false]) for (const button of [0, 1, 2]) {
    const p = opened({}, LONG, { isCurrent: () => redraw }); // asked only when a button is pressed
    if (redraw) p.box.remove();
    p.box.setSelectionRange(1, 1); // the caret of the new conversation
    p.click(button);
    eq([p.state(), p.box.log, p.files, await p.done, p.dialog()], [[p.before[0], 1, 1, 'none'], [], [], 'cancel', undefined]);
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
test('H11 without words: the agreed English, numbers still in the browser style', () => {
  const p = opened({ words: {} });
  eq(p.dialog().all().map((n) => n.textContent || n.attrs['aria-label']).filter(Boolean), ['Preview pasted text',
    '12.001 characters · 1 lines. Paste it into the chat or attach it as a file. Nothing is cut.', 'Full pasted text',
    'Cancel', 'Send as .txt file', 'Paste right in']);
});
test('Section 3 imposed values are in the stylesheet', () => {
  const css = read('long-paste.css');
  const [wide, narrow] = css.split('@media (max-width: 520px)');
  for (const [selector, values] of Object.entries({
    '': 'width: min(720px, 100% - 32px); margin: auto; color: var(--text)', '::backdrop': 'rgba(0, 0, 0, .48)',
    '-frame': `gap: 10px; max-height: min(90dvh, 800px, 100dvh - 32px); padding: 20px; overflow: auto; radius: 16px;
      background: var(--panel-solid); 1px solid var(--border); 0 14px 50px rgba(0, 0, 0, .25)`,
    '-title': 'var(--font-head); size: 19px; weight: 650; height: 1.5; spacing: .2px; margin: 0',
    '-note': 'margin: 0; size: 15px; height: 1.5; color: var(--text2)', '-actions': 'flex-direction: column; gap: 8px',
    '-preview': `width: 100%; padding: 12px 14px; height: min(48dvh, 380px); min-height: 160px; resize: vertical; size: 15px;
      line-height: 1.6; pre-wrap; color: var(--text); background: var(--surface-2); 1px solid var(--border); radius: 10px`,
    ' .paste-ask-actions button': 'width: 100%; height: 42px; margin: 14px 0 0; size: 15px',
  })) {
    const rule = wide.split('.paste-ask' + selector + ' {')[1].split('}')[0];
    for (const v of values.split(/;\s+/)) assert(rule.includes(v + ';') || rule.includes(v + ' }'), selector + ' ' + v);
  }
  assert(/frame { padding: 14px; }\s+.paste-ask-preview { font-size: 16px; }/.test(narrow));
  assert(!/gcard-btn|outline|transition|animation/.test(css) && !(css + read('long-paste.js')).includes('\u2014'));
});

(async () => {
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); } catch (e) { process.exitCode = 1; console.log('FAIL ' + name + '\n' + e.stack); }
  }
  console.log(tests.length + ' tests, ' + (process.exitCode ? 'some FAILED' : 'all passed'));
})();
