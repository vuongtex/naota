'use strict';
const { createPage, event, test, run, assert, WORDS } = require('./fake_page.js');
const FILES = ['chat-kit.js', 'message-text.js', 'chat-outline.js'];
const PHONE = '(max-width: 860px)';

/** `sizes`: height of each question's section (question 40, the rest is the answer). */
function chat(sizes, o) {
  const opt = o || {};
  const p = createPage(FILES);
  if (opt.phone) p.media[PHONE] = true;
  const box = p.chat({ height: opt.height || 600 });
  const s = { p, box, qs: [], as: [] };
  s.page = (cls, slot) => {
    const inner = slot.split(' ').reduceRight((kid, c) => p.make('div', c, {}, ...(kid ? [kid] : [])), null);
    const page = p.make('div', cls, {}, inner);
    p.document.body.append(page);
    page.append(box);
    return page;
  };
  if (opt.phone) s.page('trangtro-chinh', 'trangtro-thanh');
  let top = 0;
  s.turn = (h, i) => {
    s.qs.push(p.message(box, true, 'câu hỏi ' + i, { mid: 'q' + i, top, height: 40 }));
    s.as.push(p.message(box, false, '# Trả lời ' + i, { mid: 'a' + i, top: top + 40, height: h - 40 }));
    top += h;
  };
  sizes.forEach(s.turn);
  p.window.dispatchEvent({ type: 'DOMContentLoaded' });
  s.O = p.window.NaotaChatOutline;
  s.rail = () => box.querySelector('.nnav-rail');
  s.side = () => box.querySelector('.nnav-side');
  s.list = () => box.querySelector('.nnav-list');
  s.items = () => s.list().querySelectorAll('.nnav-item');
  s.chip = () => p.document.querySelector('.nnav-chip');
  s.cover = () => p.document.querySelector('.nnav-cover');
  s.now = () => { const t = s.rail().querySelector('.is-now'); return t ? Number(t.getAttribute('data-mark')) : null; };
  s.scroll = async (y) => { box.scrollTop = y; p.fire(box, 'scroll', { bubbles: false }); await p.wait(20); };
  s.over = () => p.fire(s.rail(), 'pointerover', { pointerType: 'mouse' });
  s.open = async () => { s.over(); await p.wait(260); };
  return s;
}

test('G9 example 3: one question shows nothing, the second brings it, within half a second', async () => {
  const s = chat([300]);
  assert.equal(s.box.childNodes.length, 2);
  s.turn(300, 1);
  await s.p.wait(500);
  assert.equal(s.rail().querySelectorAll('.nnav-tick').length, 2);
  assert.ok(!s.box.querySelector('.nnav-anchor').classList.contains('msg'));
  s.qs[1].remove(); await s.p.wait(500);
  assert.equal(s.rail(), null);
});
test('G3 marks: order, titles, pinned answers with an icon, attachments', async () => {
  const s = chat([200, 200, 200]);
  s.qs[0].setAttribute('data-text', '> đoạn trích\n\n' + 'chữ '.repeat(40));
  s.qs[1].setAttribute('data-text', '');
  s.as[1].setAttribute('data-md', 'mở\n## Bảng <b>giá</b>'); s.as[1].setAttribute('data-pinned', '');
  s.as[2].setAttribute('data-md', '```\nx\n```'); s.as[2].setAttribute('data-pinned', '');
  await s.p.wait(500);
  await s.open();
  const t = s.items().map((i) => i.querySelector('.nnav-title').textContent);
  assert.ok(t[0].startsWith('> đoạn trích chữ chữ') && t[0].endsWith('…') && t[0].length <= 70 && t[0].length > 60, 'C2: the whole message, quote and sign too');
  assert.deepEqual(t.slice(1), ['Chỉ có đính kèm', 'Bảng <b>giá</b>', 'câu hỏi 2', 'Câu trả lời đã ghim']);
  assert.deepEqual(s.items().map((i) => !!i.querySelector('.nnav-no')), [false, false, true, false, true], 'no numbers here');
  assert.deepEqual(s.rail().querySelectorAll('.nnav-tick').map((k) => k.getAttribute('aria-label')).slice(1, 4), ['Câu hỏi 2', 'Đã ghim: Bảng <b>giá</b>', 'Câu hỏi 4']);
  assert.equal(s.rail().querySelectorAll('.is-pin').length, 2);
});
test('G3 hover: passing by does not open; a moment does; slipping out and back keeps it', async () => {
  const s = chat([300, 300, 300]);
  const out = () => s.p.fire(s.rail(), 'pointerout', { pointerType: 'mouse', relatedTarget: s.box });
  s.over(); await s.p.wait(259); out(); await s.p.wait(500);
  assert.ok(s.list().hidden);
  await s.open(); assert.ok(!s.list().hidden);
  out(); await s.p.wait(219);
  s.p.fire(s.list(), 'pointerover', { pointerType: 'mouse' }); await s.p.wait(600);
  assert.ok(!s.list().hidden);
  out(); await s.p.wait(220); assert.ok(s.list().hidden);
});
test('G9 example 5: selecting text never opens it, even let go outside; pressing the rail is not selecting', async () => {
  const s = chat([300, 300, 300]);
  const { p } = s;
  s.rail().place = { top: 0, left: 780, width: 20, height: 600, fixed: true };
  p.fire(s.qs[0], 'pointerdown', { pointerType: 'mouse' });
  assert.ok(s.side().classList.contains('is-off'));
  s.over(); await p.wait(600);
  p.selection = { isCollapsed: false, rangeCount: 1 };
  p.window.heard.filter((h) => h.type === 'pointerup').forEach((h) => h.fn(event('pointerup', { target: p.window, timeStamp: p.time })));
  s.over(); await p.wait(600);
  assert.ok(s.list().hidden);
  p.fire(s.box, 'pointermove', { clientX: 790, clientY: 100 });
  assert.ok(s.side().classList.contains('is-off'), 'still over the rail');
  p.fire(s.box, 'pointermove', { clientX: 300, clientY: 100 });
  assert.ok(!s.side().classList.contains('is-off'));
  await s.open(); assert.ok(!s.list().hidden);
  p.key('Escape');
  p.fire(s.rail(), 'pointerdown', { pointerType: 'mouse' });
  assert.ok(!s.side().classList.contains('is-off'));
});
test('G3 a tick or a list entry goes there: list closes, 12 below the edge, lit 1.2 s, F1 the main chat lets go first', async () => {
  const s = chat([1500, 200, 150, 200, 1800, 300, 100]);
  let freed = 0;
  s.p.window.NaotaChatKit.connect({ stopFollowing: () => { freed++; } });
  for (let i = 0; i < 7; i++) {
    s.rail().querySelectorAll('.nnav-tick')[i].click();
    await s.p.wait(50);
    assert.ok(s.qs[i].classList.contains('nnav-lit'));
    const top = s.qs[i].getBoundingClientRect().top;
    assert.ok(i > 0 && i < 5 ? top === 12 : top >= 0 && top < 600, i + ' at ' + top);
  }
  assert.equal(freed, 7);
  await s.p.wait(1149); assert.ok(s.qs[6].classList.contains('nnav-lit'));
  await s.p.wait(1); assert.ok(!s.qs[6].classList.contains('nnav-lit'));
  const bar = s.p.make('div', 'nnav-pins'); bar.place = { height: 54, fixed: true }; s.box.prepend(bar);
  s.O.jump(1); assert.equal(s.qs[1].getBoundingClientRect().top, 54 + 12);
  s.p.fire(s.rail(), 'pointerout', { pointerType: 'mouse', relatedTarget: s.box });
  await s.open();
  s.items()[4].click();
  assert.ok(s.list().hidden);
  assert.equal(s.O.jumpToMessage('q2'), true);
  assert.equal(s.O.jump(99), false);
});
test('G3 being read: the last question that starts within 180 of the top edge, 40% in a low frame, else the first', async () => {
  const t = chat([700, 3000, 3000]);
  await t.scroll(519); assert.equal(t.now(), 0);
  await t.scroll(520); assert.equal(t.now(), 1);
  const low = chat([700, 3000, 3000], { height: 300 });
  await low.scroll(579); assert.equal(low.now(), 0);
  await low.scroll(580); assert.equal(low.now(), 1);
  assert.equal(low.O.markAt([500, 900], 100), 0);
});
test('G3 opening shows the current entry inside the list without moving the chat', async () => {
  const s = chat(Array(40).fill(400));
  await s.scroll(9000);
  s.list().clientHeight = 200;
  s.list().place = { top: 0, height: 200, fixed: true };
  await s.open();
  const on = s.items().filter((i) => i.getAttribute('aria-current') === 'true');
  assert.deepEqual([on.length, Number(on[0].getAttribute('data-mark'))], [1, s.now()]);
  assert.ok(s.list().scrollTop !== 0);
  assert.equal(s.box.scrollTop, 9000);
});
test('G3 keyboard: the rail is one stop, opens on focus, entries follow, Escape stays on the rail', () => {
  const s = chat([300, 300, 300]);
  s.p.keyboard = true;
  assert.equal(s.rail().getAttribute('tabindex'), '0');
  assert.equal(s.rail().querySelectorAll('button').length, 0);
  s.rail().focus();
  assert.ok(!s.list().hidden);
  s.items()[1].focus(); assert.ok(!s.list().hidden);
  s.p.key('Escape');
  assert.ok(s.list().hidden);
  assert.equal(s.p.document.activeElement, s.rail());
});
test('G L3-9 wide tablet without a mouse: touching the rail opens the list', () => {
  const s = chat([300, 300, 300]);
  const tick = s.rail().querySelector('.nnav-tick');
  s.p.fire(tick, 'pointerdown', { pointerType: 'touch' });
  tick.click();
  assert.ok(!s.list().hidden);
  assert.equal(s.box.lastScroll, undefined);
});
test('G9 example 4, phone: 4/9 in the header, sheet with numbers, every way out returns to the button', async () => {
  const s = chat(Array(9).fill(1000), { phone: true });
  assert.equal(s.box.querySelector('.nnav-anchor'), null);
  assert.equal(s.chip().parentNode.className, 'trangtro-thanh');
  await s.scroll(3300);
  assert.equal(s.chip().textContent, '4/9');
  assert.equal(s.chip().getAttribute('aria-label'), 'Mục lục, đang ở mốc 4 trên 9');
  for (const out of [() => s.p.key('Escape'), () => s.cover().click(), () => s.cover().querySelector('.nnav-sheet-x').click()]) {
    s.chip().click();
    const rows = s.cover().querySelectorAll('.nnav-row');
    assert.equal(rows.length, 9);
    assert.equal(rows[8].querySelector('.nnav-no').textContent, '9');
    assert.equal(s.p.document.activeElement, rows[3]);
    out();
    assert.equal(s.cover(), null);
    assert.equal(s.p.document.activeElement, s.chip());
  }
  s.chip().click();
  s.cover().querySelectorAll('.nnav-row')[7].click();
  assert.equal(s.cover(), null);
  await s.p.wait(50);
  assert.equal(s.chip().textContent, '8/9');
});
test('G4 where the phone button sits in each page, and with no header', () => {
  for (const [cls, slot, at] of [['man-phai', 'panel-label panel-acts', 0], ['trangtro-chinh', 'trangtro-thanh', 1], ['kgian-chinh', 'kgian-marks-chua', 1], ['khac', 'x', null]]) {
    const s = chat([300, 300]);
    const el = s.page(cls, slot).querySelector('.' + slot.split(' ').pop());
    el.append(s.p.make('button', 'san-co'));
    s.p.media[PHONE] = true;
    s.O.stop(); s.O.start();
    if (at === null) assert.ok(s.chip().classList.contains('is-floating') && s.box.contains(s.chip()));
    else assert.equal(el.childNodes.indexOf(s.chip()), at);
  }
});
test('G L3-7 turning the phone with the sheet open leaves no dark page', async () => {
  const s = chat([300, 300], { phone: true });
  s.chip().click();
  s.p.media[PHONE] = false;
  s.p.fire(s.p.window, 'resize'); await s.p.wait(100);
  assert.deepEqual([s.cover(), s.chip()], [null, null]);
  assert.ok(s.rail());
});
test('G L3-8 chat moved to another page with the list open: closed, button follows, none left behind', async () => {
  const s = chat([300, 300], { phone: true });
  s.chip().click();
  const next = s.page('kgian-chinh', 'kgian-marks-chua');
  s.p.document.body.classList.add('trang-cong-su'); await s.p.settle();
  assert.equal(s.cover(), null);
  assert.equal(s.p.document.querySelectorAll('.nnav-chip').length, 1);
  assert.ok(next.contains(s.chip()));
});
test('G L3-2 page redraws the frame: the rail comes back, once', async () => {
  const s = chat([300, 300]);
  s.box.replaceChildren(s.qs[0], s.as[0], s.qs[1], s.as[1]); await s.p.wait(500);
  assert.equal(s.box.querySelectorAll('.nnav-anchor').length, 1);
  assert.equal(s.box.firstChild.className, 'nnav-anchor');
});
test('G7 ten seconds of typing: not drawn once; 300 marks rebuilt in 50 ms, a scroll step in 4 ms', async () => {
  const s = chat(Array(300).fill(90));
  const live = s.p.message(s.box, false, '', { top: 27000, height: 50 }); await s.p.wait(500);
  const n = s.O.start().drawn();
  for (let i = 0; i < 100; i++) {
    live.setAttribute('data-md', 'chữ '.repeat(i)); live.querySelector('.bubble').textContent = 'chữ '.repeat(i);
    live.place.height += 5; await s.p.wait(100);
  }
  assert.equal(s.O.start().drawn(), n);
  let k = 0;
  const time = (fn) => { fn(); fn(); const t = process.hrtime.bigint(); fn(); return Number(process.hrtime.bigint() - t) / 1e6; };
  const whole = time(() => { s.qs[0].setAttribute('data-text', 'đổi ' + (++k)); s.O.rebuild(); });
  assert.ok(whole < 50, whole + ' ms');
  const tops = Array.from({ length: 300 }, (x, i) => i * 90);
  assert.ok(time(() => s.O.markAt(tops, 5000 + s.O.readingLine(600))) < 4);
});
test('G3 ticks closer as the chat grows, never touching, then a selection of them', () => {
  const { ticks } = chat([]).O;
  assert.deepEqual([ticks(5, 528).step, ticks(60, 528).step, ticks(300, 528).step], [11, 8, 4]);
  assert.equal(ticks(60, 528).marks.length, 60);
  const many = ticks(300, 528).marks;
  assert.deepEqual([many.length, many[0], many[119], new Set(many).size], [120, 0, 299, 120]);
});
test('G L3-11 the rail takes its own edge and no height: 34 of room while it is there, given back', () => {
  const s = chat([]);
  s.O.stop();
  Object.assign(s.box.css, { 'padding-right': '6px', 'padding-top': '14px', 'row-gap': '10px' });
  s.turn(300, 0); s.turn(300, 1);
  s.O.start();
  const a = s.box.querySelector('.nnav-anchor');
  assert.equal(s.box.style.getPropertyValue('padding-right'), '34px');
  assert.deepEqual(['margin-top', 'margin-bottom', '--nnav-pad'].map((k) => a.style.getPropertyValue(k)), ['-14px', '4px', '34px']);
  s.O.stop();
  assert.equal(s.box.style.getPropertyValue('padding-right'), '');
});
test('G L3-10 language change; G L3-3 hints are plain text; start and stop 50 times leaves nothing', async () => {
  const s = chat([300, 300], { phone: true });
  s.qs[0].setAttribute('data-text', '<b a="1">x</b>'); await s.p.wait(500);
  s.chip().click();
  assert.equal(s.cover().querySelector('.nnav-title').textContent, '<b a="1">x</b>');
  assert.equal(s.cover().querySelector('b'), null);
  s.p.words = WORDS.en; s.p.fire(s.p.window, 'naota:i18n');
  assert.equal(s.cover().querySelector('.nnav-sheet-head').textContent, 'Chat outline✕');
  assert.ok(s.chip().getAttribute('aria-label').startsWith('Outline, mark'));
  s.O.stop(); await s.p.wait(1000);
  const before = s.p.listeners();
  for (let i = 0; i < 50; i++) { s.O.start(); s.chip().click(); s.O.stop(); }
  await s.p.wait(1000);
  assert.deepEqual([s.p.listeners(), s.p.watchers.length, s.cover(), s.chip()], [before, 0, null, null]);
});
run();
