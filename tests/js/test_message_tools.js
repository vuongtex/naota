'use strict';
const { createPage, test, run, assert, WORDS } = require('./fake_page.js');
const FILES = ['chat-kit.js', 'message-text.js', 'enter-key.js', 'message-actions.js', 'quote-jump.js'];
const names = (row) => row.querySelectorAll('[data-act]').map((b) => b.getAttribute('data-act')).join(' ');
const TS = new Date(2026, 11, 23, 8, 7).getTime() / 1000;

test('M2 row: buttons and order, picture-only message, missing time', () => {
  const p = createPage(FILES);
  const A = p.window.NaotaMessageActions;
  const mine = A.actionRow({ mine: true, text: 'chào', ts: TS });
  assert.equal(mine.className, 'tin-lam');
  assert.equal(names(mine), 'rewind quote copy');
  assert.equal(mine.firstChild.className, 'tin-gio');
  assert.equal(mine.firstChild.textContent, '08:07');
  assert.equal(mine.firstChild.getAttribute('title'), 'Thứ tư, 23/12/2026 08:07');
  assert.equal(names(A.actionRow({ mine: true, text: ' ', ts: TS })), 'copy');
  const his = A.actionRow({ text: 'x', ts: 'hỏng', pinned: true });
  assert.equal(names(his), 'quote copy pin speak');
  assert.equal(his.querySelector('.tin-gio'), null);
  assert.ok(his.querySelector('[data-act="pin"]').classList.contains('on'));
  assert.ok(his.querySelectorAll('button').every((b) => b.getAttribute('type') === 'button' && b.classList.contains('tin-lam1')));
  assert.equal(mine.querySelector('[data-act="copy"]').textContent, '⧉');
  assert.equal(mine.querySelector('[data-act="rewind"]').textContent, '↺');
  assert.deepEqual(p.html.filter((h) => /pin|quote|volume-2/.test(h)).length, 4);
});
test('M L3-6 language change relabels the row, following the pin state', () => {
  const p = createPage(FILES);
  const A = p.window.NaotaMessageActions;
  const row = A.actionRow({ text: 'x', ts: TS });
  p.document.body.append(row);
  const off = A.attach();
  const pin = row.querySelector('[data-act="pin"]');
  assert.equal(pin.getAttribute('title'), 'cact.pin');
  pin.classList.add('on');
  p.words = WORDS.en;
  p.fire(p.window, 'naota:i18n');
  assert.equal(pin.getAttribute('title'), 'cact.unpin');
  assert.equal(row.firstChild.getAttribute('title'), 'Wednesday, 23/12/2026 08:07');
  assert.equal(row.querySelector('[data-act="copy"]').getAttribute('aria-label'), 'Copy');
  off();
});
test('M2 copy: clipboard, refused clipboard, plain http, total failure; nothing left behind', async () => {
  const p = createPage(FILES);
  const A = p.window.NaotaMessageActions;
  const input = p.make('input');
  p.document.body.append(input);
  input.focus();
  let got = null;
  p.window.navigator.clipboard = { writeText: async (t) => { got = t; } };
  assert.equal(await A.copy('một'), true);
  assert.equal(got, 'một');
  let seen = null;
  p.document.execCommand = () => { seen = p.document.activeElement.value; return true; };
  p.window.navigator.clipboard = { writeText: async () => { throw new Error('NotAllowed'); } };
  assert.equal(await A.copy('hai'), true);
  assert.equal(seen, 'hai');
  delete p.window.navigator.clipboard;
  assert.equal(await A.copy('ba'), true);
  assert.equal(p.document.querySelector('textarea'), null);
  assert.equal(p.document.activeElement, input);
  p.document.execCommand = () => { throw new Error('no'); };
  assert.equal(await A.copy('x'), false);
  assert.equal(await A.copy(null), false);
});
test('M2 selected text: only when all of it is inside the message', () => {
  const p = createPage(FILES);
  const sel = p.window.NaotaMessageActions.selectedText;
  const a = p.make('div', '', {}, 'trong tin');
  const b = p.make('div', '', {}, 'tin khác');
  p.document.body.append(a, b);
  const pick = (from, to, text, own) => {
    const range = { startContainer: from, endContainer: to, toString: () => text, cloneRange: () => ({ setEnd() {}, toString: () => own }) };
    p.selection = { isCollapsed: !text, rangeCount: 1, getRangeAt: () => range, toString: () => text };
  };
  pick(a.firstChild, a.firstChild, ' trong ');
  assert.equal(sel(a), 'trong');
  assert.equal(sel(b), '');
  pick(a.firstChild, b.firstChild, 'tin\ntin', 'tin');
  assert.equal(sel(a), '');
  pick(a.firstChild, b, 'trong tin\n', 'trong tin'); // triple click
  assert.equal(sel(a), 'trong tin');
  pick(a.firstChild, a.firstChild, '');
  assert.equal(sel(a), '');
  p.window.getSelection = () => { throw new Error('no'); };
  assert.equal(sel(a), '');
});
test('M2 folding: long text folded, button opens and closes in either kind of bubble', () => {
  const p = createPage(FILES);
  const A = p.window.NaotaMessageActions;
  const off = A.attach();
  for (const cls of ['bubble', 'doi-bubble']) {
    const bubble = p.make('div', cls, {}, A.userBody('dòng\n'.repeat(11) + 'cuối'));
    p.document.body.append(bubble);
    const text = bubble.querySelector('.utext');
    const btn = bubble.querySelector('.gon2-them');
    assert.ok(text.classList.contains('clamped'));
    assert.equal(btn.textContent, 'Xem thêm');
    btn.click();
    assert.ok(!text.classList.contains('clamped'));
    assert.equal(btn.textContent, 'Thu gọn');
    btn.click();
    assert.ok(text.classList.contains('clamped'));
  }
  assert.equal(p.make('div', 'bubble', {}, A.userBody('ngắn')).querySelector('.gon2-them'), null);
  off();
});
test('M3 M L3-1 drawing a quote: separate block, everything stays text', () => {
  const p = createPage(FILES);
  const bubble = p.make('div', 'bubble', {}, p.window.NaotaMessageActions.userBody('> <img src=x onerror="1">\n\n<b>hỏi</b>'));
  const q = bubble.querySelector('.na-uquote');
  assert.equal(q.textContent, '<img src=x onerror="1">');
  assert.equal(q.parentNode, bubble.querySelector('.utext'));
  assert.equal(bubble.querySelector('.utext').textContent, '<img src=x onerror="1"><b>hỏi</b>');
  assert.equal(bubble.querySelector('img'), null);
  assert.deepEqual(['role', 'tabindex', 'title', 'data-i18n-title'].map((k) => q.getAttribute(k)), ['button', '0', 'Xem câu gốc', 'nmsg.go_source']);
  assert.notEqual(q.tagName, 'BUTTON');
  assert.deepEqual(p.html, []);
});

function talk() {
  const p = createPage(FILES);
  const box = p.chat();
  p.lit = new Map();
  p.window.CSS = { highlights: p.lit };
  p.window.Highlight = class { constructor(r) { this.r = r; } get words() { return this.r.startContainer.nodeValue.slice(this.r.startOffset) + '|' + this.r.endContainer.nodeValue.slice(0, this.r.endOffset); } };
  const J = p.window.NaotaQuoteJump;
  const opts = (quote, more) => Object.assign({ quote, scroller: box, messages: () => box.querySelectorAll('.msg'), textOf: (m) => m.querySelector('.bubble') }, more);
  return { p, box, J, opts };
}
test('M3 example 2: only those words light up, for 2.6 seconds, message untouched', async () => {
  const { p, box, J, opts } = talk();
  const m = p.message(box, false, '');
  m.querySelector('.bubble').append(p.make('ol', '', {}, p.make('li', '', {}, p.make('strong', '', {}, 'Lụa'), ' 120k'), p.make('li', '', {}, 'Vải 90k')));
  const before = m.textContent;
  let hook = 0;
  assert.equal(await J.jump(opts('Lụa 120k', { beforeScroll: () => { hook++; } })), true);
  const h = p.lit.get('nmsg-source');
  assert.equal(h.words, 'Lụa| 120k');
  assert.equal(hook, 1);
  assert.equal(m.textContent, before);
  await p.wait(2599); assert.ok(p.lit.size);
  await p.wait(1); assert.equal(p.lit.size, 0);
});
test('M3 which message: whole beats part, nearest among equals, quotes and labels skipped', () => {
  const { p, box, J, opts } = talk();
  const long = 'Kế hoạch tuần này gồm ba việc chính là chụp ảnh sản phẩm mới, viết bài giới thiệu';
  const whole = p.message(box, false, long + ' và trả lời khách cũ');
  const near = p.message(box, false, 'nhắc lại ' + long);
  assert.equal(J.locate(opts(long + ' và trả lời khách cũ')).message, whole);
  assert.equal(J.locate(opts(long)).message, near);
  const last = p.message(box, true, '');
  last.querySelector('.bubble').append(p.make('div', 'na-uquote', {}, long), p.make('span', 'nhan-ma', {}, 'javascript'), p.make('button', '', {}, 'Tải xuống'));
  assert.equal(J.locate(opts(long)).message, near);
  assert.equal(J.locate(opts('Tải xuống')), null);
  assert.equal(J.locate(opts('javascript', { skip: '.nhan-ma' })), null);
  const all = box.querySelectorAll('.msg');
  assert.deepEqual(J.above(all, near), [whole]);
  assert.equal(J.above(all, p.make('div')).length, 3);
});
test('M3 loads older pages at least 8 times, stops at the end or on error, says one line', async () => {
  const { p, box, J, opts } = talk();
  p.message(box, false, 'mới');
  let loads = 0;
  const older = async () => {
    loads++;
    const m = p.message(box, false, loads === 8 ? 'đây là câu gốc cần tìm' : 'tin ' + loads);
    box.insertBefore(m, box.firstChild);
  };
  assert.equal(await J.probe(opts('câu gốc cần tìm', { loadOlder: older })), true);
  assert.equal(loads, 8);
  assert.deepEqual(p.toasts(), []);
  assert.equal(box.lastScroll, undefined);
  assert.equal(await J.jump(opts('không hề có', { loadOlder: async () => false })), false);
  assert.deepEqual(p.toasts(), ['Không tìm thấy câu gốc.']);
  assert.equal(await J.jump(opts('không hề có', { loadOlder: async () => { throw new Error('mạng'); }, notFound: 'Hết' })), false);
  assert.deepEqual(p.toasts(), ['Hết']);
  loads = 100;
  await J.probe(opts('không hề có', { loadOlder: older }));
  assert.equal(loads, 108);
});
test('M3 a second press while searching does nothing; probe and jump agree', async () => {
  const { p, box, J, opts } = talk();
  p.message(box, false, 'câu gốc đây');
  let free; let loads = 0;
  const slow = () => { loads++; return new Promise((r) => { free = r; }); };
  const one = J.jump(opts('không có đâu', { loadOlder: slow }));
  await p.settle();
  assert.equal(await J.jump(opts('không có đâu', { loadOlder: slow })), false);
  assert.equal(loads, 1);
  free(false);
  await one;
  for (const q of ['câu gốc', 'câu gốc đây và nhiều chữ khác nữa ở phía sau']) assert.equal(await J.probe(opts(q)), await J.jump(opts(q)));
});
test('M3 folded source opens first; middle of the screen, or from its start when tall', async () => {
  const { p, box, J, opts } = talk();
  p.message(box, false, 'đầu', { top: 0, height: 2000 });
  const m = p.message(box, true, 'câu gốc bị gập', { top: 2000, height: 100 });
  p.message(box, false, 'cuối', { top: 2100, height: 2000 });
  const text = m.querySelector('.utext');
  text.classList.add('clamped');
  text.place = { top: 2000, height: 100 };
  await J.jump(opts('câu gốc bị gập'));
  assert.ok(!text.classList.contains('clamped'));
  assert.deepEqual(box.lastScroll, { top: 2000 - 250, behavior: 'smooth' });
  text.place.height = 400;
  p.media['(prefers-reduced-motion: reduce)'] = true;
  await J.jump(opts('câu gốc bị gập'));
  assert.deepEqual(box.lastScroll, { top: 2000 - 48, behavior: 'auto' });
});
test('M3 no word highlighting in the browser: the whole message flashes with the class handed in', async () => {
  const { p, box, J, opts } = talk();
  delete p.window.CSS;
  const m = p.message(box, false, 'câu gốc');
  await J.jump(opts('câu gốc', { flashClass: 'tm-msg-flash' }));
  assert.ok(m.classList.contains('tm-msg-flash'));
  await p.wait(2600);
  assert.ok(!m.classList.contains('tm-msg-flash'));
});
test('M10 speed: a passage in 200 long messages within 200 ms', () => {
  const { p, box, J, opts } = talk();
  for (let i = 0; i < 200; i++) p.message(box, false, ('Đoạn số ' + i + ' nói về giá lụa, vải và cách giao hàng cho khách ở xa. ').repeat(70));
  const quote = 'Khách hỏi giá lụa hôm qua, chưa có ai trả lời cho đúng. '.repeat(20);
  J.locate(opts(quote));
  const t = process.hrtime.bigint();
  J.locate(opts(quote));
  const ms = Number(process.hrtime.bigint() - t) / 1e6;
  assert.ok(ms < 200, ms + ' ms');
});

const key = (p, el, more) => Object.assign({ key: 'Enter', target: el, timeStamp: p.time, preventDefault() { this.stopped = true; } }, more);
test('M7 Enter: sends on desktop, new line with Shift or on touch, held key sends once', () => {
  const p = createPage(FILES);
  const E = p.window.NaotaEnterKey;
  const el = p.make('textarea');
  const send = key(p, el);
  assert.equal(E.shouldSend(send), true);
  assert.ok(send.stopped);
  const shift = key(p, el, { shiftKey: true });
  assert.equal(E.shouldSend(shift), false);
  assert.ok(!shift.stopped);
  const held = key(p, el, { repeat: true });
  assert.equal(E.shouldSend(held), false);
  assert.ok(held.stopped);
  p.media['(pointer: coarse)'] = true;
  assert.equal(E.isTouchFirst(), true);
  const touch = key(p, el);
  assert.equal(E.shouldSend(touch), false);
  assert.ok(!touch.stopped);
  p.window.matchMedia = undefined;
  assert.equal(E.isTouchFirst(), false);
});
test('M7 Enter while composing never sends, however the browser reports it', () => {
  const p = createPage(FILES);
  const E = p.window.NaotaEnterKey;
  const area = p.make('div');
  p.document.body.append(area);
  const w = E.watch(area);
  let el = p.make('textarea');
  area.append(el);
  assert.equal(E.shouldSend(key(p, el, { isComposing: true }), w), false);
  assert.equal(E.shouldSend(key(p, el, { keyCode: 229 }), w), false);
  p.fire(el, 'compositionstart');
  assert.equal(E.shouldSend(key(p, el), w), false);
  p.fire(el, 'compositionend');
  assert.equal(E.shouldSend(key(p, el), w), false);
  p.time += 60;
  assert.equal(E.shouldSend(key(p, el), w), true);
  p.fire(el, 'compositionstart');
  el.remove(); // the box is redrawn mid-word
  el = p.make('textarea');
  area.append(el);
  assert.equal(E.shouldSend(key(p, el), w), true);
  w.dispose();
  assert.equal(area.heard.length, 0);
});
test('C1 quote and words fold as one: a passage alone has .utext, length counts the whole message', () => {
  const A = createPage(FILES).window.NaotaMessageActions;
  const only = A.userBody('> chỉ trích');
  assert.deepEqual([only.childNodes.length, only.querySelector('.utext').textContent], [1, 'chỉ trích']);
  const body = (lines) => A.userBody('> a\n'.repeat(8) + '\n' + Array(lines).fill('b').join('\n'));
  assert.equal(body(1).querySelector('.gon2-them'), null, 'ten lines');
  assert.ok(body(2).querySelector('.utext.clamped .na-uquote') && body(2).querySelector('.gon2-them'), 'eleven');
});
test('A folding leaves the chat where it is while the bubble is in sight', () => {
  const p = createPage(FILES);
  const box = p.chat(); box.css['overflow-y'] = 'auto';
  p.window.NaotaMessageActions.attach();
  const b = p.message(box, true, '', { top: 0 }).querySelector('.bubble');
  b.replaceChildren(p.window.NaotaMessageActions.userBody('x\n'.repeat(20) + 'x', { folded: false }));
  let moved = 0; b.scrollIntoView = () => { moved++; };
  const press = () => b.querySelector('.gon2-them').click();
  b.place = { top: -100, height: 150 }; press(); assert.equal(moved, 0);
  b.place = { top: -400, height: 150 }; press(); assert.equal(moved, 0, 'opening never moves'); press(); assert.equal(moved, 1);
});
test('D1 asking whether an Enter sends leaves the event alone', () => {
  const p = createPage(FILES);
  const E = p.window.NaotaEnterKey;
  const el = p.make('textarea');
  const ask = (more) => { const e = key(p, el, Object.assign({ stopPropagation() { this.stopped = true; } }, more)); const r = E.isSend(e); assert.ok(!e.stopped); return r; };
  assert.deepEqual([ask(), ask({ shiftKey: true }), ask({ repeat: true }), ask({ isComposing: true }), ask({ key: 'a' })], [true, false, false, false, false]);
});
test('D2 the watcher says whether a word is being composed, without an event', () => {
  const p = createPage(FILES);
  const el = p.make('textarea'); p.document.body.append(el);
  const w = p.window.NaotaEnterKey.watch(p.document.body);
  assert.equal(w.busy(), false);
  p.fire(el, 'compositionstart'); assert.equal(w.busy(), true);
  p.fire(el, 'compositionend'); assert.equal(w.busy(), false);
  p.fire(el, 'compositionstart'); el.remove(); assert.equal(w.busy(), false);
});
test('F1 the main chat lets go before being scrolled; other boxes and a page that hands nothing in are fine', async () => {
  const { p, box, J, opts } = talk();
  p.message(box, false, 'câu gốc');
  assert.equal(await J.jump(opts('câu gốc')), true);
  const order = [];
  p.window.NaotaChatKit.connect({ stopFollowing: () => order.push(box.lastScroll) });
  delete box.lastScroll;
  await J.jump(opts('câu gốc'));
  assert.deepEqual([order, !!box.lastScroll], [[undefined], true]);
  box.setAttribute('id', 'khac'); await J.jump(opts('câu gốc'));
  assert.equal(order.length, 1);
});
test('F2 a part found among loaded messages is enough; nothing older is loaded', async () => {
  const { p, box, J, opts } = talk();
  const part = 'Kế hoạch tuần này gồm ba việc chính là chụp ảnh sản phẩm mới';
  let loads = 0;
  p.message(box, false, part);
  assert.equal(await J.jump(opts(part + ' và trả lời khách cũ', { loadOlder: async () => { loads++; return false; } })), true);
  assert.equal(loads, 0);
});
test('F3 a ranked list: the first wins among equals, a whole match still beats a part', async () => {
  const { p, box, J, opts } = talk();
  const long = 'Kế hoạch tuần này gồm ba việc chính là chụp ảnh sản phẩm mới';
  const [a, b, c] = [long + ' nhé', long, long + ' và gọi khách'].map((t) => p.message(box, false, t));
  const pick = (list, q) => J.locate(opts(q, { messages: list, ranked: true })).message;
  assert.equal(pick([b, c, a], long), b);
  assert.equal(pick([b, a, c], long + ' và gọi khách'), c);
  let went = null;
  await J.jump(opts(long, { messages: [a, b], ranked: true, beforeScroll: (m) => { went = m; } }));
  assert.equal(went, a);
});
test('F4 the scroll box may be a function, asked again after loading', async () => {
  const { p, box, J, opts } = talk();
  let now = p.make('div');
  const load = async () => { now = box; p.message(box, false, 'câu gốc'); };
  assert.equal(await J.jump(opts('câu gốc', { scroller: () => now, loadOlder: load })), true);
  assert.ok(box.lastScroll);
});
test('A the not-found line stays 2.2 seconds', async () => {
  const { p, J, opts } = talk();
  await J.jump(opts('không có'));
  await p.wait(2199); assert.equal(p.toasts().length, 1);
  await p.wait(1); assert.equal(p.toasts().length, 0);
});
test('M10 attach and undo 50 times leaves no listener', () => {
  const p = createPage(FILES);
  const before = p.listeners();
  for (let i = 0; i < 50; i++) p.window.NaotaMessageActions.attach()();
  assert.equal(p.listeners(), before);
});
run();
