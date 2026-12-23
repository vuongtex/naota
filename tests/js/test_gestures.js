'use strict';
const { createPage, test, run, assert } = require('./fake_page.js');
const FILES = ['chat-kit.js', 'message-text.js', 'reaction-core.js', 'reaction-view.js', 'chat-reactions.js', 'message-gestures.js', 'hold-sheet.js'];

/** A page of group messages on a phone, with hold and swipe attached. */
function phone(o) {
  const p = createPage(FILES);
  p.window.innerWidth = 360; p.window.innerHeight = 640;
  const buzzes = [];
  p.window.navigator.vibrate = (n) => buzzes.push(n);
  const box = p.chat({ height: 640 });
  const s = { p, box, buzzes, picked: [], ran: [], quoted: [] };
  const G = p.window.NaotaMessageGestures; const H = p.window.NaotaHoldSheet;
  s.H = H;
  s.offer = () => ({
    reactions: { value: 'love', pick: (v, msg, mid) => s.picked.push([v, mid]) },
    actions: [{ icon: 'pin', label: 'Ghim', done: 'Đã ghim', run: (msg, mid) => { s.ran.push(mid); if (s.bad) throw new Error('hỏng'); } }],
  });
  const msgOf = (n) => n.closest('.msg');
  s.attach = () => G.attach(box, {
    hold: H.holder(msgOf, (m) => { const d = s.offer(m); return d && Object.assign({ message: m, bubble: m.querySelector('.bubble'), find: (id) => box.querySelectorAll('.msg').find((x) => x.getAttribute('data-mid') === id) }, d); }),
    swipe: { message: (n) => (n.closest('.no-swipe') ? null : msgOf(n)), fire: (m) => { s.quoted.push(m.getAttribute('data-mid')); if (s.bad) throw new Error('hỏng'); } },
  });
  s.off = s.attach();
  s.msg = p.message(box, false, 'xin chào', { mid: 5, top: 300, height: 60 });
  s.bubble = s.msg.querySelector('.bubble');
  s.bubble.place = { top: 300, height: 60, left: 10, width: 200 };
  const touch = (type, x, y, more) => p.fire((more && more.node) || s.node || s.bubble, type, Object.assign({ touches: type === 'touchend' ? [] : [{ clientX: x, clientY: y }], changedTouches: [{ clientX: x, clientY: y }] }, more));
  s.down = (x, y, more) => touch('touchstart', x, y, more);
  s.move = (x, y, more) => touch('touchmove', x, y, more);
  s.up = (x, y, more) => touch('touchend', x, y, more);
  s.sheet = () => p.document.querySelector('.nmsg-hold');
  s.locked = () => p.document.documentElement.className;
  return s;
}
/** Centre of the n-th reaction on the open strip. */
function overPick(s, n) {
  const strip = s.sheet().querySelector('.nmsg-hold-strip');
  const px = (k) => parseFloat(strip.style.getPropertyValue(k));
  return [px('left') + 9 + 48 * n + 23, px('top') + 30];
}

test('A hold: 0.35 s exactly, 10 px on either axis, 8 ms buzz and none when the cell changes', async () => {
  const s = phone();
  s.down(100, 330); s.move(110, 340); await s.p.wait(349); assert.equal(s.sheet(), null);
  await s.p.wait(1); assert.ok(s.sheet());
  const strip = s.sheet().querySelector('.nmsg-hold-strip');
  s.move(...overPick(s, 1)); s.move(...overPick(s, 2)); assert.ok(strip.classList.contains('is-picking'));
  s.move(1, 1); assert.ok(!strip.classList.contains('is-picking'));
  assert.deepEqual(s.buzzes, [8]);
  s.up(1, 1); s.H.close();
  s.down(100, 330); s.move(111, 330); await s.p.wait(400); assert.equal(s.sheet(), null);
});
test('A swipe: one to one past 12, half clear at 30, fires at 60 not 59, buzzes again when crossed again', async () => {
  const s = phone();
  const x = () => s.bubble.style.getPropertyValue('transform');
  s.down(300, 330); s.move(288, 330); assert.equal(x(), '');
  s.move(287, 330); assert.equal(x(), 'translateX(-13px)');
  s.move(270, 330);
  const mark = s.msg.querySelector('.nmsg-swipe-mark');
  assert.equal(mark.style.getPropertyValue('opacity'), '0.5');
  s.move(240, 330); assert.ok(mark.classList.contains('is-armed'));
  s.move(241, 330); assert.ok(!mark.classList.contains('is-armed'));
  s.move(240, 330); assert.deepEqual(s.buzzes, [8, 8]);
  s.move(241, 330); s.up(241, 330); assert.deepEqual(s.quoted, []);
  assert.ok(s.bubble.classList.contains('nmsg-swipe-back')); await s.p.wait(150); assert.ok(!s.bubble.classList.contains('nmsg-swipe-back'));
});
test('M6 table: open within 0.45 s; lift at 0.25 s opens nothing and lets the tap through', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(250);
  const e = s.up(100, 330);
  assert.ok(!e.defaultPrevented);
  await s.p.wait(500); assert.equal(s.sheet(), null);
  s.down(100, 330); await s.p.wait(449);
  assert.ok(s.sheet());
  assert.ok(s.locked().includes('nmsg-locked'));
  assert.equal(s.buzzes.length, 1);
});
test('M6 table: 6 px shake still holds; past 16 px it is a scroll; two fingers are nothing', async () => {
  const s = phone();
  s.down(100, 330); s.move(104, 334); await s.p.wait(450); assert.ok(s.sheet());
  s.up(100, 330); s.H.close();
  s.down(100, 330); const m = s.move(100, 347); assert.ok(!m.defaultPrevented); await s.p.wait(450); assert.equal(s.sheet(), null);
  s.up(100, 347);
  s.down(100, 330); s.down(100, 330, { touches: [{ clientX: 1, clientY: 1 }, { clientX: 2, clientY: 2 }] });
  await s.p.wait(450); assert.equal(s.sheet(), null);
  assert.equal(s.locked(), '');
});
test('M6 table: lifting right after opening leaves the sheet, even with the late click', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(420);
  assert.ok(s.up(100, 330).defaultPrevented);
  s.sheet().querySelector('.nmsg-hold-dark').click(); // what an iPhone sends
  assert.ok(s.sheet());
  s.p.fire(s.sheet(), 'touchstart', { touches: [{}] });
  s.sheet().querySelector('.nmsg-hold-dark').click();
  assert.equal(s.sheet(), null);
  assert.equal(s.locked(), '');
});
test('M5 example 5: slide without lifting to the heart and lift', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(420);
  const [x, y] = overPick(s, 1);
  assert.ok(s.move(x, y).defaultPrevented);
  const cells = s.sheet().querySelectorAll('.nmsg-hold-cell');
  assert.deepEqual(cells.map((c) => c.classList.contains('is-over')), [false, true, false, false, false, false]);
  assert.equal(cells[1].querySelector('.nmsg-hold-name').textContent, 'Thương');
  assert.equal(cells[1].firstChild.getAttribute('aria-pressed'), 'true');
  s.up(x, y);
  assert.deepEqual(s.picked, [['love', '5']]);
  assert.equal(s.sheet(), null);
});
test('M5 tapping an action after lifting: sheet closes, work runs, confirmation shows', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(420); s.up(100, 330);
  const act = s.sheet().querySelector('.nmsg-hold-act');
  assert.equal(act.textContent, 'Ghim');
  s.p.fire(act, 'touchstart', { touches: [{}] });
  act.click();
  await s.p.settle();
  assert.deepEqual([s.ran, s.sheet(), s.p.toasts()], [['5'], null, ['Đã ghim']]);
  await s.p.wait(1399); assert.equal(s.p.toasts().length, 1);
  await s.p.wait(1); assert.equal(s.p.toasts().length, 0);
});
test('M5 page offers neither: nothing opens; Escape closes; native menu blocked, free text on the bright copy', async () => {
  const s = phone();
  const offer = s.offer;
  s.offer = () => ({ reactions: null, actions: [] });
  s.down(100, 330); await s.p.wait(500);
  assert.equal(s.sheet(), null);
  assert.ok(!s.up(100, 330).defaultPrevented);
  s.offer = offer;
  s.bubble.append(s.p.make('a', '', { href: 'http://x', id: 'k' }, 'link'));
  s.down(100, 330); await s.p.wait(420);
  const bright = s.sheet().querySelector('.nmsg-hold-bright');
  assert.ok(s.p.fire(bright, 'contextmenu').defaultPrevented);
  assert.ok(!bright.classList.contains('is-free'));
  s.up(100, 330);
  assert.ok(bright.classList.contains('is-free'));
  assert.ok(!s.p.fire(bright, 'contextmenu').defaultPrevented);
  assert.ok(s.p.fire(s.box, 'contextmenu').defaultPrevented);
  assert.ok(s.p.fire(s.sheet(), 'touchmove').defaultPrevented);
  const link = bright.querySelector('a');
  assert.ok(!link.hasAttribute('href') && !link.hasAttribute('id'));
  let cleared = 0;
  s.p.selection = { removeAllRanges() { cleared++; } };
  s.p.key('Escape');
  assert.deepEqual([s.sheet(), cleared], [null, 1]);
});
test('M6 table: never on buttons, links, inputs; the reaction button is the exception; main chat text stays native', async () => {
  const s = phone();
  for (const t of ['button', 'a', 'textarea']) {
    s.node = s.p.make(t); s.bubble.append(s.node);
    s.down(100, 330); await s.p.wait(500); assert.equal(s.sheet(), null, t); s.up(100, 330);
  }
  s.off();
  const R = s.p.window.NaotaChatReactions.create({ scroller: s.box });
  s.p.window.NaotaChatKit.connect({ chatId: () => 'A' });
  R.register(s.msg, { mid: 5 });
  const btn = s.msg.querySelector('.nmsg-rx-btn');
  s.p.window.NaotaMessageGestures.attach(s.box, {
    hold: s.H.holder((n) => n.closest('.nmsg-rx-btn'), (b) => { const m = b.closest('.msg'); return { message: m, bubble: m.querySelector('.bubble'), reactions: { value: R.valueOf(m), pick: (v, x) => R.choose(x, v) } }; }),
  });
  s.node = s.bubble;
  s.down(100, 330); await s.p.wait(500); assert.equal(s.sheet(), null);
  s.up(100, 330);
  s.node = btn;
  s.down(200, 355); await s.p.wait(420); assert.ok(s.sheet());
  s.up(200, 355);
  btn.click(); // the late click must not count as a like
  await s.p.settle();
  assert.equal(s.p.calls.filter((c) => c.method === 'POST').length, 0);
});
test('M6 table: a call or another app mid-hold leaves nothing stuck', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(420);
  s.p.document.hidden = true; s.p.fire(s.p.document, 'visibilitychange');
  assert.deepEqual([s.sheet(), s.locked()], [null, '']);
  s.p.document.hidden = false;
  s.down(300, 330); s.move(240, 330);
  assert.ok(s.bubble.style.getPropertyValue('transform'));
  s.p.fire(s.bubble, 'touchcancel', { touches: [] });
  assert.equal(s.bubble.style.getPropertyValue('transform'), '');
  assert.equal(s.msg.querySelector('.nmsg-swipe-mark'), null);
  assert.deepEqual(s.quoted, []);
});
test('M6 swipe: 80 px quotes once, 30 px goes back, right and vertical do nothing', async () => {
  const s = phone();
  s.down(300, 330); s.move(280, 330); s.move(220, 331);
  assert.ok(s.msg.querySelector('.nmsg-swipe-mark').classList.contains('is-armed'));
  assert.equal(s.bubble.style.getPropertyValue('transform'), 'translateX(-80px)');
  s.move(100, 331);
  assert.equal(s.bubble.style.getPropertyValue('transform'), 'translateX(-90px)');
  s.up(100, 331);
  assert.deepEqual([s.quoted, s.buzzes.length], [['5'], 1]);
  s.down(300, 330); s.move(270, 330); s.up(270, 330);
  assert.equal(s.bubble.style.getPropertyValue('transform'), '');
  s.down(300, 330); s.move(380, 330); s.up(380, 330);
  s.down(300, 330); const v = s.move(270, 365); assert.ok(!v.defaultPrevented); s.move(180, 370); s.up(180, 370);
  s.down(300, 330); s.move(220, 330); s.down(300, 330, { touches: [{ clientX: 1, clientY: 1 }, { clientX: 2, clientY: 2 }] }); s.up(220, 330);
  assert.deepEqual(s.quoted, ['5']);
});
test('M6 swipe: a block that scrolls sideways keeps it; not while the sheet is open; page can refuse', async () => {
  const s = phone();
  const pre = s.p.make('pre'); pre.scrollWidth = 900; pre.clientWidth = 200; pre.css['overflow-x'] = 'auto';
  s.bubble.append(pre);
  s.node = pre; s.down(300, 330); s.move(200, 330); s.up(200, 330);
  s.node = s.bubble; s.down(100, 330); await s.p.wait(420); s.up(100, 330);
  s.down(300, 330); s.move(200, 330); s.up(200, 330);
  s.H.close();
  s.msg.classList.add('no-swipe'); s.down(300, 330); s.move(200, 330); s.up(200, 330);
  assert.deepEqual(s.quoted, []);
});
test('M6 main chat swipe presses the message own quote button', () => {
  const s = phone();
  const G = s.p.window.NaotaMessageGestures;
  let pressed = 0;
  assert.equal(G.hasQuote('.msg')(s.bubble), null);
  const b = s.p.make('button', 'tin-lam1', { 'data-act': 'quote' });
  s.msg.append(s.p.make('div', 'tin-lam', {}, b));
  b.addEventListener('click', () => { pressed++; });
  assert.equal(G.hasQuote('.msg')(s.bubble), s.msg);
  G.pressQuote(s.msg);
  assert.equal(pressed, 1);
});
test('M L3-7 a failing handler does not break the next hold or swipe', async () => {
  const s = phone();
  s.bad = true;
  s.down(300, 330); s.move(200, 330); s.up(200, 330);
  assert.equal(s.bubble.style.getPropertyValue('transform'), '');
  s.down(100, 330); await s.p.wait(420); s.up(100, 330);
  s.p.fire(s.sheet(), 'touchstart', { touches: [{}] });
  s.sheet().querySelector('.nmsg-hold-act').click();
  await s.p.settle();
  assert.deepEqual(s.p.toasts(), []);
  s.bad = false;
  s.down(300, 330); s.move(200, 330); s.up(200, 330);
  assert.equal(s.quoted.length, 2);
  assert.equal(s.p.errors.length, 2);
});
test('M L3-9 message redrawn while the sheet is open: work reaches the new one, or the sheet just closes', async () => {
  const s = phone();
  s.down(100, 330); await s.p.wait(420);
  s.msg.remove();
  const fresh = s.p.message(s.box, false, 'xin chào', { mid: 5, top: 300 });
  const [x, y] = overPick(s, 0);
  s.move(x, y); s.up(x, y);
  assert.deepEqual(s.picked, [['like', '5']]);
  s.bubble = fresh.querySelector('.bubble');
  s.down(100, 330); await s.p.wait(420); fresh.remove();
  const [x2, y2] = overPick(s, 2);
  s.move(x2, y2); s.up(x2, y2);
  assert.deepEqual([s.picked.length, s.sheet()], [1, null]);
});
test('M6 placing: strip on screen, clear of finger and sheet, below when the top is short', () => {
  const { place, under } = phone().H;
  for (const width of [320, 360, 430, 1024]) {
    for (let x = 0; x <= width; x += 20) {
      for (let y = 0; y <= 640; y += 20) {
        const { strip } = place({ top: 47, width, bottom: 520, sheet: true }, { left: 10, right: 200, top: y - 20, bottom: y + 20 }, { x, y });
        assert.ok(strip.left >= 8 && strip.left + strip.width <= width - 8, width + ' ' + x);
        assert.ok(strip.top >= 47 + 8 && strip.top + strip.height <= 520 - 16, 'y' + y);
        assert.ok(strip.top + strip.height <= y - 28 || strip.top >= y + 28, 'finger ' + y);
      }
    }
  }
  const at = (y) => place({ top: 0, width: 360, bottom: 640 }, { left: 0, right: 9, top: 0, bottom: 9 }, { x: 180, y }).strip;
  assert.deepEqual(at(300), { left: 28, top: 300 - 28 - 60, width: 304, height: 60 });
  assert.deepEqual([at(96).top, at(95).top, at(900).top], [8, 123, 640 - 12 - 60]);
  const st = { left: 10, top: 100, height: 60, width: 304 };
  assert.deepEqual([under(st, 20, 120), under(st, 310, 120), under(st, 5, 120), under(st, 20, 161), under(st, 20, 81), under(st, 20, 79)], [0, 5, -1, -1, 0, -1]);
});
test('M5 placing: the bright copy stays put when it fits; a tall one opens at the part being read', () => {
  const { place } = phone().H;
  const view = { top: 0, width: 360, bottom: 500 };
  assert.deepEqual(place(view, { left: 10, right: 210, top: 200, bottom: 260 }, { x: 50, y: 220 }).bright, { left: 10, width: 200, height: 60, top: 200, scroll: 0 });
  assert.equal(place(view, { left: 10, right: 210, top: 480, bottom: 560 }, { x: 50, y: 490 }).bright.top, 412);
  const tall = place(view, { left: 10, right: 210, top: -900, bottom: 1100 }, { x: 50, y: 200 }).bright;
  assert.deepEqual([tall.top, tall.height, tall.scroll], [8, 484, 908]);
});
test('M10 attach and undo 50 times, some with the sheet open: no listener, no dark page left', async () => {
  const s = phone();
  s.off();
  const before = s.p.listeners();
  for (let i = 0; i < 50; i++) {
    const off = s.attach();
    s.down(100, 330); await s.p.wait(420);
    if (i % 2) s.up(100, 330);
    off();
  }
  await s.p.wait(1000);
  assert.equal(s.p.listeners(), before);
  assert.deepEqual([s.sheet(), s.locked()], [null, '']);
});
test('Turn 2.3 the bright copy keeps the buttons of the message: seen, dead, silent', async () => {
  const s = phone();
  const pre = s.p.make('pre', 'code', {}, s.p.make('button', 'code-copy', { tabindex: '0', id: 'c' }, 'Chép'), 'mã');
  const link = s.p.make('a', '', { href: 'http://x' }, 'link'); link.css.color = 'blue';
  s.bubble.append(pre, link, s.p.make('iframe', '', { src: '/app' }), s.p.make('video', '', { autoplay: '' }));
  let heard = 0;
  s.p.document.addEventListener('click', () => { heard++; });
  s.down(100, 330); await s.p.wait(420); s.up(100, 330); await s.p.wait(400);
  const bright = s.sheet().querySelector('.nmsg-hold-bright');
  const btn = bright.querySelector('.code-copy');
  assert.equal(bright.textContent, s.bubble.textContent);
  assert.deepEqual([btn.hasAttribute('inert'), btn.getAttribute('aria-hidden'), btn.getAttribute('tabindex'), btn.hasAttribute('id')], [true, 'true', '-1', false]);
  btn.click(); assert.equal(heard, 0);
  assert.ok(!bright.querySelector('iframe').hasAttribute('src') && !bright.querySelector('video').hasAttribute('autoplay'));
  assert.equal(bright.querySelector('a').style.getPropertyValue('color'), 'blue');
  assert.ok(!pre.childNodes[0].hasAttribute('inert') && pre.childNodes[0].getAttribute('tabindex') === '0', 'the real one is untouched');
  const css = require('fs').readFileSync(require('path').join(__dirname, '../../dashboard/message-tools.css'), 'utf8');
  assert.ok(!/\.nmsg-hold button/.test(css), 'our own button rules must not reach the copied ones');
  assert.ok(/\.nmsg-hold-bright \[inert\] \{ pointer-events: none/.test(css));
});
test('Turn 2.4 a touch that scrolls, lifts or swipes never changes the root element; only the open sheet does', async () => {
  const s = phone();
  const html = s.p.document.documentElement;
  let changes = 0;
  for (const k of ['setAttribute', 'removeAttribute']) { const real = html[k].bind(html); html[k] = (...a) => { changes++; real(...a); }; }
  const style = html.style.setProperty; html.style.setProperty = (...a) => { changes++; style(...a); };
  s.down(100, 330); await s.p.wait(349); s.move(100, 360); s.up(100, 360);
  s.down(100, 330); await s.p.wait(200); s.up(100, 330);
  s.down(300, 330); s.move(200, 330); s.up(200, 330);
  assert.equal(changes, 0);
  s.down(100, 330); await s.p.wait(349); assert.equal(changes, 0);
  await s.p.wait(1); assert.equal(s.locked(), 'nmsg-locked');
  s.up(100, 330); s.H.close(); assert.equal(s.locked(), '');
});
test('Turn 3.1 every part of the bright copy keeps its own line height, size and font, also outside the frame', async () => {
  const s = phone();
  const { p, bubble } = s;
  const text = (size, line, family) => ({ 'font-size': size, 'line-height': line, 'font-family': family });
  // What a browser reports for a bubble whose line height is the factor 1.75, all of it given by the frame around.
  const small = p.make('span', '', {}, 'chữ 14');
  const code = p.make('code', '', {}, 'chữ 11');
  const pre = p.make('pre', '', {}, code);
  const img = p.make('img');
  const same = p.make('p', '', {}, 'chữ 16');
  Object.assign(bubble.css, text('16px', '28px', 'Page'), { margin: '4px', 'max-width': '80%', 'box-sizing': 'content-box' });
  Object.assign(same.css, text('16px', '28px', 'Page'), { margin: '0px 0px 8px' });
  Object.assign(small.css, text('14px', '24.5px', 'Page'));
  Object.assign(pre.css, text('11px', '19.25px', 'Mono'), { padding: '9px 12px', width: '150px' });
  Object.assign(code.css, text('11px', '19.25px', 'Mono'));
  Object.assign(img.css, text('16px', '28px', 'Page'), { width: '120px', height: '90px' });
  small.style.setProperty('text-indent', '3px');
  bubble.append(same, small, pre, img);
  s.down(100, 330); await p.wait(400);
  const copy = s.sheet().querySelector('.bubble');
  // The copy has no rules of its own here: a value is on the part itself or comes down from above.
  const seen = (el, k) => { for (let n = el; n && n.styles; n = n.parentNode) if (n.styles.has(k)) return n.styles.get(k); return ''; };
  const from = [bubble].concat(bubble.querySelectorAll('*'));
  const to = [copy].concat(copy.querySelectorAll('*'));
  assert.equal(to.length, 6);
  from.forEach((el, i) => ['font-size', 'line-height', 'font-family'].forEach((k) => assert.equal(seen(to[i], k), el.css[k], el.tagName + ' ' + k)));
  const own = (tag, k) => copy.querySelector(tag).style.getPropertyValue(k);
  assert.deepEqual([own('p', 'margin'), own('pre', 'padding'), own('img', 'width'), own('img', 'height')], ['0px 0px 8px', '9px 12px', '120px', '90px']);
  assert.equal(own('pre', 'width'), ''); // text parts still follow the width of the bubble
  assert.equal(own('span', 'text-indent'), '3px');
  assert.deepEqual([copy.style.getPropertyValue('margin'), copy.style.getPropertyValue('max-width'), copy.style.getPropertyValue('box-sizing')], ['0', 'none', 'border-box']);
  assert.equal(code.style.getPropertyValue('line-height'), ''); // the real message is left alone
});
run();
