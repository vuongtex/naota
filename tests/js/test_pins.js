'use strict';
const { createPage, test, run, assert, WORDS } = require('./fake_page.js');
const FILES = ['chat-kit.js', 'message-text.js', 'pin-bar.js', 'chat-pins.js'];
const pin = (id, text, more) => Object.assign({ message_id: id, role: 'assistant', text, ts: 1, pinned_at: 1 }, more);

async function chat(pins, o) {
  const opt = o || {};
  const p = createPage(FILES);
  const box = p.chat();
  const s = { p, box, sid: 'A', pins, marks: [], older: [], loads: 0, name: '' };
  s.reply = (c) => { if (c.url.endsWith('/pins')) c.answer(200, { pins: s.pins }); };
  p.serve = (c) => s.reply(c);
  p.window.NaotaChatKit.connect(Object.assign({
    chatId: () => s.sid,
    assistantName: () => s.name,
    hasOlder: () => s.older.length > 0,
    loadOlder: async () => { s.loads++; const m = s.older.shift(); if (m) box.insertBefore(m, box.querySelector('.msg')); },
    setPinMark: (mid, on) => s.marks.push([mid, on]),
  }, opt.host));
  for (let i = 1; i <= (opt.messages === undefined ? 3 : opt.messages); i++) p.message(box, i % 2 === 1, 'tin ' + i, { mid: i });
  p.window.dispatchEvent({ type: 'DOMContentLoaded' });
  s.P = p.window.NaotaChatPins;
  await p.settle();
  s.bar = () => box.querySelector('.nnav-pins');
  s.line = () => s.bar() && s.bar().querySelector('.nnav-pin-line').textContent;
  s.press = async (sel, n) => { const e = box.querySelectorAll(sel)[n || 0]; e.focus(); e.click(); await p.settle(); };
  s.menuOf = (mid) => box.querySelectorAll('[data-pin-menu]').filter((b) => b.getAttribute('data-pin-menu') === String(mid)).pop();
  s.posts = () => p.calls.filter((c) => c.method === 'POST');
  return s;
}

test('G2 no pins: nothing in the chat; empty chat stays empty even with pins', async () => {
  const s = await chat([]);
  assert.equal(s.bar(), null);
  assert.equal(s.p.calls[0].url, '/sessions/A/pins');
  const e = await chat([pin(2, 'x')], { messages: 0 });
  assert.equal(e.box.childNodes.length, 0);
  e.p.message(e.box, false, 'về', { mid: 2 });
  await e.p.settle();
  assert.ok(e.bar());
});
test('G9 examples 1 and 2: first line of words, speaker, +2, order kept', async () => {
  const s = await chat([pin(2, '## Giá **sỉ** tháng 7\nabc')]);
  assert.equal(s.line(), 'NAOTA: Giá sỉ tháng 7');
  assert.equal(s.bar().querySelector('.ghim-them'), null);
  assert.ok(s.p.html.some((h) => h.includes('message-circle')));
  s.name = 'Lan'; s.pins = [pin(9, 'chín'), pin(2, 'hai'), pin(1, 'một', { role: 'user' })];
  await s.P.refresh();
  assert.equal(s.line(), 'Lan: chín');
  assert.equal(s.bar().querySelector('.ghim-them').textContent, '+2 ghim');
  await s.press('.ghim-them');
  const list = s.bar().querySelector('.nnav-pin-list');
  assert.deepEqual(list.querySelectorAll('[data-pin-go]').map((b) => b.getAttribute('data-pin-go')), ['9', '2', '1']);
  assert.equal(list.querySelectorAll('.nnav-pin-line')[2].textContent, 'Bạn: một');
  assert.ok(s.bar().querySelector('.nnav-pin-head').textContent.startsWith('3 tin đã ghim'));
  assert.equal(s.box.childNodes[0], s.bar());
  assert.ok(!s.bar().classList.contains('msg'));
});
test('G2 menu: one at a time, no "to top" for the first, top and unpin', async () => {
  const s = await chat([pin(3, 'ba'), pin(2, 'hai')]);
  await s.press('[data-pin-menu]');
  let menu = s.bar().querySelector('.ghim-bang');
  assert.deepEqual(menu.querySelectorAll('.ghim-mi').map((b) => [b.getAttribute('data-pin-act'), b.getAttribute('data-mid')]), [['unpin', '3']]);
  await s.press('.ghim-them');
  s.menuOf(2).focus(); s.menuOf(2).click(); await s.p.settle();
  assert.equal(s.bar().querySelectorAll('.ghim-bang').length, 1);
  menu = s.bar().querySelector('.ghim-bang');
  assert.equal(menu.parentNode, s.bar(), 'outside the scrolling list');
  assert.equal(s.p.document.activeElement, menu.querySelector('.ghim-mi'));
  s.p.key('ArrowDown');
  assert.equal(s.p.document.activeElement.getAttribute('data-pin-act'), 'unpin');
  assert.ok(s.p.document.activeElement.classList.contains('is-danger'));
  await s.press('[data-pin-act]');
  assert.equal(s.posts()[0].url, '/sessions/A/messages/2/pin');
  assert.deepEqual(s.posts()[0].body, { pinned: true, top: true });
  s.pins = [pin(2, 'hai'), pin(3, 'ba')];
  s.posts()[0].answer(200, { ok: true }); await s.p.settle();
  assert.equal(s.line(), 'NAOTA: hai');
  await s.press('[data-pin-menu]');
  s.pins = [pin(3, 'ba')];
  await s.press('[data-pin-act="unpin"]');
  s.posts()[1].answer(200, { ok: true }); await s.p.settle();
  assert.deepEqual([s.line(), s.marks, s.p.toasts()], ['NAOTA: ba', [['2', false]], []], 'G1: the bar itself is the answer');
});
test('G L3-6 pressing an action twice sends once', async () => {
  const s = await chat([pin(3, 'ba')]);
  await s.press('[data-pin-menu]');
  const b = s.bar().querySelector('[data-pin-act]');
  b.click();
  await s.press('[data-pin-menu]');
  await s.press('[data-pin-act]');
  assert.equal(s.posts().length, 1);
});
test('G2 change refused or offline: a sentence, bar as before', async () => {
  const s = await chat([pin(3, 'ba')]);
  s.p.words = Object.assign({}, WORDS.vi, { 'pin.err': 'Chưa đổi được ghim: {err}' });
  await s.press('[data-pin-menu]'); await s.press('[data-pin-act]');
  s.posts()[0].answer(400, { ok: false, error: 'Tin này đang bận' }); await s.p.settle();
  assert.deepEqual([s.line(), s.p.toasts()], ['NAOTA: ba', ['Chưa đổi được ghim: Tin này đang bận']]);
  await s.press('[data-pin-menu]'); await s.press('[data-pin-act]');
  s.posts()[1].fail(); await s.p.settle();
  assert.deepEqual([s.line(), s.p.toasts(), s.marks], ['NAOTA: ba', ['Chưa đổi được ghim: mất mạng, bạn thử lại sau nhé'], []]);
  await s.press('[data-pin-menu]'); await s.press('[data-pin-act]');
  s.posts()[2].answer(502); await s.p.settle();
  assert.deepEqual(s.p.toasts(), ['Chưa đổi được ghim: 502'], 'G2');
});
test('G9 example 6: reading the pins fails with 500: bar stays', async () => {
  const s = await chat([pin(3, 'ba')]);
  s.reply = (c) => c.answer(500);
  await s.P.refresh();
  s.reply = (c) => c.fail();
  await s.P.refresh();
  assert.equal(s.line(), 'NAOTA: ba');
});
test('G2 Escape: menu first, then list, page hears nothing; focus returns; outside press closes all', async () => {
  const s = await chat([pin(3, 'ba'), pin(2, 'hai')]);
  let heard = 0;
  s.p.document.addEventListener('keydown', () => { heard++; });
  await s.press('.ghim-them');
  assert.equal(s.p.document.activeElement, s.bar().querySelector('.ghim-less'));
  s.menuOf(2).focus(); s.menuOf(2).click();
  s.p.key('Escape');
  assert.ok(!s.bar().querySelector('.ghim-bang') && s.bar().querySelector('.nnav-pin-all'));
  assert.equal(s.p.document.activeElement, s.menuOf(2));
  s.p.key('Escape');
  assert.equal(s.bar().querySelector('.nnav-pin-all'), null);
  assert.equal(s.p.document.activeElement, s.bar().querySelector('.ghim-them'));
  assert.equal(heard, 0);
  s.p.key('Escape'); assert.equal(heard, 1);
  await s.press('.ghim-them'); await s.press('.ghim-less');
  assert.equal(s.p.document.activeElement, s.bar().querySelector('.ghim-them'));
  await s.press('.ghim-them');
  s.p.fire(s.p.document.body, 'pointerdown');
  assert.equal(s.bar().querySelector('.nnav-pin-all'), null);
});
test('G2 going to a pin: list closes, message in the middle, two seconds lit, again when pressed again', async () => {
  const s = await chat([pin(2, 'hai'), pin(1, 'một')]);
  const m = s.box.querySelectorAll('.msg')[1];
  m.place = { top: 3000, height: 100 };
  s.p.message(s.box, false, 'x', { top: 3100, height: 3000 });
  await s.press('.ghim-them');
  await s.press('.nnav-pin-list [data-pin-go]');
  assert.equal(s.bar().querySelector('.nnav-pin-all'), null);
  assert.deepEqual(s.box.lastScroll, { top: 3000 - 250, behavior: 'smooth' });
  assert.ok(m.classList.contains('pin-flash'));
  await s.p.wait(1500);
  await s.press('[data-pin-go]');
  await s.p.wait(1500); assert.ok(m.classList.contains('pin-flash'));
  await s.p.wait(600); assert.ok(!m.classList.contains('pin-flash'));
});
test('G2 old pin: loads up to 60 pages; at the end says it is gone and dims it', async () => {
  const s = await chat([pin(777, 'cũ')]);
  const old = (n, last) => Array.from({ length: n }, (x, i) => { const m = s.p.message(s.box, false, 'c' + i, { mid: 1000 + i }); if (i === n - 1 && last) m.setAttribute('data-mid', last); m.remove(); return m; });
  s.older = old(60, 777);
  assert.equal(await s.P.goTo(777), true);
  assert.deepEqual([s.loads, s.p.toasts()], [60, []], 'G1: quiet while loading');
  s.pins = [pin(778, 'mất')]; await s.P.refresh();
  s.older = old(2);
  assert.equal(await s.P.goTo(778), false);
  assert.deepEqual(s.p.toasts(), ['pin.gone']);
  assert.ok(s.bar().querySelector('.is-gone'));
  assert.ok(s.bar().querySelector('[data-pin-go]').getAttribute('title') === 'pin.gone');
  s.pins = [pin(778, 'mất')]; await s.P.refresh();
  assert.ok(s.bar().querySelector('.is-gone'), 'still known as gone after reading the list again');
  s.older = old(61);
  await s.P.goTo(779);
  assert.deepEqual(s.p.toasts(), [WORDS.vi['nnav.too_far']]);
});
test('G L3-5 two pins pressed while loading: only the last is reached, loads do not overlap', async () => {
  let free; let running = 0; let most = 0;
  const s = await chat([pin(50, 'a'), pin(51, 'b')], { host: { hasOlder: () => true, loadOlder: () => { running++; most = Math.max(most, running); return new Promise((r) => { free = () => { running--; r(); }; }); } } });
  const one = s.P.goTo(50); await s.p.settle();
  const two = s.P.goTo(51); await s.p.settle();
  const a = s.p.message(s.box, false, 'a', { mid: 50 }); const b = s.p.message(s.box, false, 'b', { mid: 51 });
  free();
  assert.deepEqual([await one, await two, most], [false, true, 1]);
  assert.ok(b.classList.contains('pin-flash') && !a.classList.contains('pin-flash'));
  const three = s.P.goTo(99); await s.p.settle();
  s.sid = 'B'; free();
  assert.equal(await three, false);
});
test('G L3-1 chat changes: late pins of the old chat dropped, open list closed', async () => {
  const s = await chat([pin(3, 'ba'), pin(2, 'hai')]);
  await s.press('.ghim-them');
  s.reply = () => {};
  const late = s.P.refresh(); await s.p.settle();
  const call = s.p.calls[s.p.calls.length - 1];
  s.sid = 'B';
  s.p.message(s.box, false, 'chat B', { mid: 90 }); await s.p.settle();
  assert.equal(s.bar(), null);
  call.answer(200, { pins: [pin(3, 'ba')] }); await late; await s.p.settle();
  assert.equal(s.bar(), null);
  const mine = s.p.calls[s.p.calls.length - 1];
  assert.equal(mine.url, '/sessions/B/pins');
  mine.answer(200, { pins: [pin(90, 'B')] }); await s.p.settle();
  assert.equal(s.line(), 'NAOTA: B');
});
test('G L3-2 page redraws the frame: the bar comes back, once', async () => {
  const s = await chat([pin(3, 'ba')]);
  s.box.replaceChildren(s.p.message(s.box, false, 'mới', { mid: 3 })); await s.p.settle();
  s.box.append(s.p.make('div', '', { id: 'moiTinNut' })); await s.p.settle();
  assert.equal(s.box.querySelectorAll('.nnav-pins').length, 1);
  assert.equal(s.box.childNodes[s.box.childNodes.length - 1].getAttribute('id'), 'moiTinNut');
});
test('G2 mark switched under a message: shown at once; read again after saving', async () => {
  const s = await chat([pin(3, 'ba')]);
  const third = s.box.querySelectorAll('.msg')[2];
  third.setAttribute('data-pinned', '');
  const m = s.box.querySelectorAll('.msg')[1];
  m.setAttribute('data-pinned', ''); s.p.fire(s.box, 'nt-pins');
  assert.equal(s.line(), 'NAOTA: tin 2');
  m.removeAttribute('data-pinned'); s.p.fire(s.box, 'nt-pins');
  assert.equal(s.line(), 'NAOTA: ba');
  third.removeAttribute('data-pinned'); s.p.fire(s.box, 'nt-pins');
  assert.equal(s.bar(), null);
  s.pins = [pin(2, 'lưu')]; s.p.fire(s.box, 'nt-pins-saved'); await s.p.settle();
  assert.equal(s.line(), 'NAOTA: lưu');
});
test('Turn 2.1 opening a chat: nt-pins again and again while the list is on its way, all three pins in the server order', async () => {
  for (const slow of [false, true]) {
    const s = await chat([]);
    s.reply = () => {};
    s.sid = 'B';
    s.box.replaceChildren();
    const draw = (mid) => { s.p.message(s.box, false, 'tin ' + mid, { mid, pinned: true }); s.p.fire(s.box, 'nt-pins'); };
    draw(20);
    if (slow) { await s.p.wait(3000); }
    draw(30);
    assert.equal(s.bar().querySelector('.ghim-them').textContent, '+1 ghim', 'what is drawn shows meanwhile');
    await s.p.settle();
    s.p.fire(s.box, 'nt-pins');
    const asks = s.p.calls.filter((c) => c.url === '/sessions/B/pins');
    asks.forEach((c) => c.answer(200, { pins: [pin(20, 'hai mươi'), pin(5, 'chưa tải'), pin(30, 'ba mươi')] }));
    await s.p.settle();
    s.p.fire(s.box, 'nt-pins');
    await s.press('.ghim-them');
    assert.deepEqual(s.bar().querySelectorAll('.nnav-pin-list [data-pin-go]').map((e) => e.getAttribute('data-pin-go')), ['20', '5', '30']);
  }
});
test('Turn 2.1 the owner pins and unpins while an older answer is on its way: marks win, then the full list after saving', async () => {
  for (const known of [false, true]) {
    const s = await chat(known ? [pin(2, 'hai'), pin(700, 'cũ')] : [], { messages: 0 });
    const ids = () => (s.bar() ? [s.bar().querySelector('[data-pin-go]')].concat(s.bar().querySelectorAll('.nnav-pin-list [data-pin-go]').slice(1)).map((e) => e.getAttribute('data-pin-go')) : []);
    const late = []; s.reply = (c) => late.push(c);
    if (!known) s.sid = 'B';
    const m1 = s.p.message(s.box, false, 'một', { mid: 1 }); const m2 = s.p.message(s.box, false, 'hai', { mid: 2, pinned: true });
    s.p.fire(s.box, 'nt-pins'); await s.p.settle();
    if (known) { s.P.refresh(); await s.p.settle(); }
    assert.equal(late.length, 1);
    m1.setAttribute('data-pinned', ''); s.p.fire(s.box, 'nt-pins');
    m2.removeAttribute('data-pinned'); s.p.fire(s.box, 'nt-pins');
    assert.equal(ids()[0], '1');
    late[0].answer(200, { pins: [pin(2, 'hai'), pin(700, 'cũ')] }); await s.p.settle();
    await s.press('.ghim-them');
    assert.deepEqual(ids(), ['1', '700']);
    s.p.fire(s.box, 'nt-pins-saved'); await s.p.settle();
    late[1].answer(200, { pins: [pin(1, 'một'), pin(701, 'máy khác'), pin(700, 'cũ')] }); await s.p.settle();
    assert.deepEqual(ids(), ['1', '701', '700']);
  }
});
test('Turn 2.1 a mark switched back before the answer; the newest request failing does not lose the one before', async () => {
  const s = await chat([]);
  const late = []; s.reply = (c) => late.push(c);
  const m = s.box.querySelectorAll('.msg')[1];
  const flip = (on) => { if (on) m.setAttribute('data-pinned', ''); else m.removeAttribute('data-pinned'); s.p.fire(s.box, 'nt-pins'); };
  flip(true); s.p.fire(s.box, 'nt-pins-saved'); await s.p.settle();
  flip(false);
  late[0].answer(200, { pins: [pin(2, 'hai')] }); await s.p.settle();
  assert.equal(s.bar(), null, 'the older answer still says pinned');
  s.P.refresh(); s.P.refresh(); await s.p.settle();
  late[2].answer(500); late[1].answer(200, { pins: [pin(3, 'ba')] }); await s.p.settle();
  assert.equal(s.line(), 'NAOTA: ba');
});
test('Turn 2.2 menu opened by mouse or finger: no item lit, focus stays on the dots; by keys: the first item', async () => {
  const s = await chat([pin(3, 'ba'), pin(2, 'hai')]);
  const press = (detail) => { const d = s.menuOf(3); d.focus(); s.p.fire(d, 'click', { detail }); };
  press(1);
  assert.ok(s.bar().querySelector('.ghim-bang'));
  assert.equal(s.p.document.activeElement, s.menuOf(3));
  s.p.key('Escape'); press(0);
  assert.equal(s.p.document.activeElement, s.bar().querySelector('.ghim-mi'));
  const holder = s.p.make('div'); s.p.document.body.append(holder); // the inbox passes no hint of its own
  const B = s.p.window.NaotaPinBar; const state = { pins: [pin('m', 'a')], menu: null, open: false };
  holder.innerHTML = B.html(state); B.update(holder, state);
  const dots = holder.querySelector('[data-pin-menu]'); dots.focus(); s.p.fire(dots, 'click', { detail: 1 });
  B.update(holder, Object.assign({}, state, { menu: 'm' }));
  assert.equal(s.p.document.activeElement, holder.querySelector('[data-pin-menu]'));
});
test('Turn 2.5 reading 79 from the end still goes to the end; at 80 the place is kept', async () => {
  for (const [away, end] of [[79, true], [80, false]]) {
    const s = await chat([]);
    const bar = () => (s.bar() ? 48 : 0);
    s.box.querySelectorAll('.msg').forEach((m, i) => { m.place = () => ({ top: bar() + i * 1000, height: 1000 }); });
    Object.defineProperty(s.box, 'scrollHeight', { get: () => 3000 + bar() });
    s.box.scrollTop = 2400 - away;
    s.pins = [pin(3, 'ba')]; await s.P.refresh();
    assert.equal(s.box.scrollTop, end ? 3048 : 2400 - away + 48);
  }
});
test('G2 reading place: stays at the end; in the middle nothing jumps', async () => {
  const s = await chat([]);
  const msgs = s.box.querySelectorAll('.msg');
  const barHeight = () => (s.bar() ? 48 : 0);
  msgs.forEach((m, i) => { m.place = () => ({ top: barHeight() + i * 1000, height: 1000 }); });
  Object.defineProperty(s.box, 'scrollHeight', { get: () => 3000 + barHeight() });
  s.box.scrollTop = 2400;
  s.pins = [pin(3, 'ba')]; await s.P.refresh();
  assert.equal(s.box.scrollTop, 3048);
  s.box.scrollTop = 1200; const at = msgs[1].getBoundingClientRect().top;
  s.pins = []; await s.P.refresh();
  assert.equal(msgs[1].getBoundingClientRect().top, at);
});
test('G L3-10 language change redraws the labels', async () => {
  const s = await chat([pin(3, '')]);
  assert.equal(s.line(), 'NAOTA: Tin đã ghim');
  s.p.words = WORDS.en; s.p.fire(s.p.window, 'naota:i18n');
  assert.equal(s.line(), 'NAOTA: Pinned message');
});
test('G2 G9 example 7, inbox: photo, file, voice, no name; hooks for the page', () => {
  const p = createPage(FILES);
  const B = p.window.NaotaPinBar;
  const holder = p.make('div', 'hthoai-pinbar');
  p.document.body.append(holder);
  const pins = [pin('m1', '', { k: { kind: 'image', text: 'mẫu này còn không' } }), pin('m2', '', { k: { kind: 'file', text: 'bao gia.pdf' } }), pin('m3', '', { message_type: 'voice' }), pin('m4', '', { k: { kind: 'text', text: 'chào' }, gone: true })];
  const state = { pins, open: true, menu: 'm2', nameOf: (x) => (x.message_id === 'm1' ? 'Lan' : ''), read: (x) => x.k };
  assert.equal(B.update(holder, state), true);
  const lines = holder.querySelectorAll('.nnav-pin-list .nnav-pin-line');
  assert.deepEqual(lines.map((l) => l.textContent), ['Lan: Hình: mẫu này còn không', 'bao gia.pdf', 'Tin thoại', 'chào']);
  assert.ok(['image', 'paperclip', 'mic', 'ellipsis', 'chevron-up', 'chevron-down'].every((n) => p.html.some((h) => h.includes('"' + n + '"'))));
  assert.ok(holder.querySelectorAll('.nnav-pin-list .nnav-pin')[3].classList.contains('is-gone'));
  assert.ok(holder.querySelector('.ghim-bang .ghim-mi[data-pin-act="top"][data-mid="m2"]') && holder.querySelector('.ghim-less'));
  assert.equal(p.calls.length, 0);
});
test('G5 inbox hands the same list every 5 s: no redraw; order, name, gone each count as a change', () => {
  const p = createPage(FILES);
  const B = p.window.NaotaPinBar;
  const holder = p.make('div');
  p.document.body.append(holder);
  const state = (more) => Object.assign({ pins: [pin(1, 'a'), pin(2, 'b')], menu: 2, open: true, nameOf: () => 'Lan' }, more);
  B.update(holder, state());
  const menu = holder.querySelector('.ghim-bang');
  assert.equal(B.update(holder, state()), false);
  assert.equal(holder.querySelector('.ghim-bang'), menu);
  assert.equal(B.update(holder, state({ pins: [pin(2, 'b'), pin(1, 'a')] })), true);
  assert.equal(B.update(holder, state({ pins: [pin(2, 'b'), pin(1, 'a')], nameOf: () => 'Hoa' })), true);
  assert.equal(B.update(holder, state({ pins: [pin(2, 'b'), pin(1, 'a', { gone: true })], nameOf: () => 'Hoa' })), true);
  assert.equal(B.update(holder, state({ pins: [] })), true);
  assert.equal(holder.childNodes.length, 0);
});
test('G3 the bar as a string: taken over untouched, redrawn only on a real change, also after the page redraws all', () => {
  const p = createPage(FILES);
  const B = p.window.NaotaPinBar;
  const holder = p.make('div', 'hthoai-pinbar');
  p.document.body.append(holder);
  const state = (more) => Object.assign({ pins: [pin('"1', '<b>a</b>'), pin(2, 'b')], menu: 2, open: true, nameOf: () => 'Lan' }, more);
  const looks = (el) => [el.tagName, el.attributes.filter((a) => a.name !== 'data-nnav-sig'), el.childNodes.map((c) => (c.nodeType === 3 ? c.nodeValue : looks(c)))];
  for (let i = 0; i < 2; i++) {
    holder.innerHTML = B.html(state());
    const bar = holder.childNodes[0];
    assert.equal(B.update(holder, state()), false);
    assert.equal(B.update(holder, state()), false);
    assert.equal(holder.childNodes[0], bar);
    assert.deepEqual(looks(bar), looks(B.render(state())));
    assert.equal(B.update(holder, state({ menu: null })), true);
    assert.deepEqual([holder.childNodes.length, holder.childNodes[0] === bar], [1, false]);
  }
  assert.equal(B.html(state({ pins: [] })), '');
});
test('B2 G3 a bar drawn as a string before the words arrive: labels turn right by themselves', () => {
  const p = createPage(FILES.concat('message-actions.js'));
  const holder = p.make('div'); p.document.body.append(holder);
  p.window.NaotaMessageActions.attach();
  const state = { pins: [pin(1, ''), pin(2, 'b')], nameOf: () => 'Lan' };
  p.words = {}; holder.innerHTML = p.window.NaotaPinBar.html(state);
  p.words = WORDS.vi; p.fire(p.window, 'naota:i18n');
  assert.equal(holder.querySelector('.ghim-them').textContent, '+1 ghim');
  assert.equal(holder.querySelector('[data-pin-go]').getAttribute('title'), 'Tới tin đã ghim: Lan: Tin đã ghim');
});
test('A the menu hangs 2 over the lower edge of its row', () => {
  const p = createPage(FILES);
  const holder = p.make('div'); p.document.body.append(holder);
  const make = p.document.createElement;
  p.document.createElement = (t) => { const e = make(t); e.place = () => (e.className === 'nnav-pin' ? { top: 3, height: 48 } : { top: 0, height: 0 }); return e; };
  p.window.NaotaPinBar.update(holder, { pins: [pin(1, 'a')], menu: 1, open: false });
  assert.equal(holder.querySelector('.ghim-bang').style.getPropertyValue('top'), '49px');
});
test('G L3-3 names and pins with tags or quotes stay text, also in hints', () => {
  const p = createPage(FILES);
  const el = p.window.NaotaPinBar.render({ pins: [pin('"><b>', '<img src=x onerror="a">')], nameOf: () => '<i>"x"</i>' });
  assert.equal(el.querySelector('.nnav-pin-line').textContent, '<i>"x"</i>: <img src=x onerror="a">');
  assert.equal(el.querySelector('[data-pin-go]').getAttribute('title'), 'Tới tin đã ghim: <i>"x"</i>: <img src=x onerror="a">');
  assert.equal(el.querySelector('img'), null);
  assert.ok(p.html.every((h) => h.startsWith('<svg data-ic=')));
});
test('G10 no chat on the page, or nothing handed in: quiet; start and stop 50 times leaves nothing', async () => {
  const p = createPage(FILES);
  p.window.dispatchEvent({ type: 'DOMContentLoaded' });
  assert.equal(p.window.NaotaChatPins.start(), null);
  p.chat();
  const before = p.listeners();
  for (let i = 0; i < 50; i++) { p.window.NaotaChatPins.start(); p.window.NaotaChatPins.stop(); }
  await p.settle();
  assert.deepEqual([p.listeners(), p.watchers.length, p.calls.length], [before, 0, 0]);
});
run();
