// The Browse page in a pretend window with a pretend line, used like a person would.
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const { WORDS, makeWindow, settle, test, runAll } = require('./browser_fake_dom.js');

const FILES = ['browser-kit.js', 'browser-wire.js', 'browser-picture.js', 'browser-hands.js', 'browser-boxes.js', 'browser-page.js'];
const tab = (id, more) => ({ id, asleep: false, back: false, forward: false, broken: false, loading: false, login: null, ours: true, ref: '', site: '', title: '', url: '', ...more });
const shop = (id, more) => tab(id, { url: 'https://gom.vn/', site: 'gom.vn', title: 'Gốm', ...more });

function storage(start) {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = v; }, removeItem: (k) => { delete data[k]; } };
}

/** Opens the page; `b` has everything a test needs to act and to look. */
async function browse(options = {}) {
  const b = { wires: [], asks: [], calls: [], clip: [], replies: options.replies || {} };
  class WebSocket {
    constructor(url) { this.url = url; this.readyState = 0; this.sent = []; b.wires.push(this); }
    send(text) { this.sent.push(JSON.parse(text)); }
    close() { this.closedByPage = true; this.drop(1005); }
    drop(code) { this.readyState = 3; if (this.onclose) this.onclose({ code }); }
  }
  const local = storage(options.local), session = storage(options.session);
  const window = b.window = makeWindow(options.files || FILES, {
    WebSocket, innerWidth: options.narrow ? 390 : 1200, localStorage: local, sessionStorage: session,
    createImageBitmap: async (blob) => { const bytes = blob.parts[0]; if (bytes[0] === 0) throw new Error('bad'); if (b.slow) await b.slow; return { width: 100, height: 100, mark: bytes[0], close() { } }; },
    fetch: async (path, o) => {
      b.asks.push([path, o.body && JSON.parse(o.body)]);
      const reply = b.replies[path.split('?')[0]];
      if (reply === 'offline') throw new TypeError('Failed to fetch');
      const data = typeof reply === 'function' ? await reply() : reply || { ok: true };
      return { ok: data.ok !== false, json: async () => data };
    },
    NaotaNav: { go: (page) => b.calls.push(['nav', page]) }, NaotaOpenFiles: (path) => b.calls.push(['file', path]), currentBrainPath: () => 'shop',
    ...options.window,
  });
  Object.assign(b, { local, session });
  b.holder = window.document.createElement('div');
  window.document.body.append(b.holder);
  const create = window.document.createElement;
  window.document.createElement = (name) => { // every box gets a size, as if laid out
    const node = create(name);
    node.box = { left: 0, top: 0, width: options.narrow ? 390 : 1000, height: options.narrow ? 600 : 700 };
    return node;
  };
  window.NaotaBrowser.render(b.holder);
  Object.defineProperties(b, {
    wire: { get: () => b.wires.at(-1) }, root: { get: () => b.holder.children[0] }, seen: { get: () => b.root.seen },
    bar: { get: () => b.root.get('.nb-bar') }, big: { get: () => b.root.get('.nb-start').get('input') }, field: { get: () => b.root.get('.nb-field') },
    surface: { get: () => b.root.get('.nb-surface') }, cover: { get: () => { const c = b.root.get('.nb-cover'); return c.hidden ? '' : c.seen; } },
    active: { get: () => window.document.activeElement },
  });
  b.sent = (type) => b.wire.sent.filter((m) => m.type === type);
  b.clear = () => { b.wire.sent.length = 0; };
  b.accept = () => { b.wire.readyState = 1; b.wire.onopen(); };
  b.tell = async (message) => { b.wire.onmessage({ data: typeof message === 'string' ? message : JSON.stringify(message) }); await window.advance(20); };
  b.state = (tabs, more) => b.tell({ type: 'state', power: 'on', active: tabs.length ? tabs[0].id : 0, max_tabs: 6, idle_min: 10, dialog: null, tabs, ...more });
  b.show = async (id, number = 1, w = 500, h = 400, mark = 7) => {
    const data = new ArrayBuffer(13), view = new DataView(data);
    view.setUint32(0, number); view.setUint32(4, id); view.setUint16(8, w); view.setUint16(10, h); view.setUint8(12, mark);
    b.wire.onmessage({ data });
    await window.advance(20);
  };
  b.add = () => b.root.get('.nb-add').click();
  b.icons = (box) => (typeof box === 'string' ? b.root.get(box) : box).querySelectorAll('.nb-ic').filter((n) => !n.closest('[hidden]')).map((n) => n.dataset.icon);
  b.type = (input, text) => { input.value = text; input.fire('input'); };
  b.mouse = (type, x, y, more) => { const target = more && more.on ? more.on : b.surface; return target.fire(type, { clientX: x, clientY: y, button: 0, detail: 1, ...more }); };
  b.touch = (type, ...points) => b.surface.fire(type, { touches: points.map(([clientX, clientY]) => ({ clientX, clientY })) });
  if (!options.closed) {
    b.accept();
    if (options.tabs !== null) await b.state(options.tabs || [shop(1)]);
    if (options.picture !== false && options.tabs !== null) await b.show((options.tabs || [shop(1)])[0].id);
    b.window.document.body.focus();
    b.clear();
  }
  return b;
}
const CSS = ['page', 'downloads'].map((name) => require('fs').readFileSync(`${__dirname}/../../dashboard/browser-${name}.css`, 'utf8')).join('\n');
const height = (name) => Number((new RegExp(`^\\.${name} \\{[^}]*z-index: (\\d+)`, 'm').exec(CSS) || [0, 0])[1]); // the z-index its own rule gives it
const plain = (message, ...names) => names.map((n) => message[n]);

// --- how things stand --------------------------------------------------------

test('H1 opens one line, says starting, then loading until the first picture', async () => {
  const b = await browse({ closed: true });
  assert.strictEqual(b.wire.url, 'wss://naota.test/ws/browser?brain=shop&wake=1');
  assert.match(b.cover, /Đang bật trình duyệt/);
  b.accept();
  assert.deepStrictEqual(b.wire.sent[0], { type: 'view', w: 1000, h: 700, dpr: 1, narrow: false, mode: 'desktop', theme: 'light' });
  await b.state([], { power: 'starting' });
  assert.match(b.cover, /Đang bật/);
  await b.state([shop(1)]);
  assert.match(b.cover, /^Chờ chút\.\.\.$/);
  await b.show(1);
  assert.strictEqual(b.cover, '');
});

/** What the card in the middle shows: icon, words, and its button if it has one. */
const card = (b) => { const box = b.root.get('.nb-cover'), button = box.get('button'); return [b.icons(box)[0], box.seen, button.hidden ? '' : b.icons(button).join()]; };

test('H2 H3 L3-4 the card table: icon, title, sentence, button; one request for many presses', async () => {
  const b = await browse({ closed: true });
  assert.deepStrictEqual(card(b), ['loader-circle', 'Đang bật trình duyệt lên...', '']);
  b.accept();
  await b.state([], { power: 'starting' });
  assert.deepStrictEqual(card(b), ['loader-circle', 'Đang bật trình duyệt lên...', '']);
  for (const [why, words] of [['owner', 'Trình duyệt đã tắt. Bật lên là các tab cũ trở lại đủ cả.'], ['idle', '10 phút liền không ai xem, Naota tắt trình duyệt cho máy đỡ nặng. Tab của bạn vẫn còn.'],
    ['crashed', 'Trình duyệt vừa bị tắt ngoài ý muốn. Tab của bạn vẫn còn.']]) {
    b.clear();
    await b.state([shop(1, { asleep: true })], { power: 'off', why });
    assert.deepStrictEqual(card(b), ['power', `Trình duyệt chưa bật ${words} Bật trình duyệt lên`, 'power']);
    const on = b.root.press('Bật trình duyệt lên');
    on.click(); on.click();
    assert.deepStrictEqual(b.sent('power'), [{ type: 'power', on: true }]);
    await b.state([], { power: 'starting' });
  }
  const none = 'Máy này chưa có trình duyệt nào', failed = 'Trình duyệt chưa bật lên được';
  for (const [code, icon, title, label, mark] of [['missing', 'globe', none, 'Tải trình duyệt về', 'download'], ['no_libs', 'globe', none, '', ''], ['disabled', 'triangle-alert', failed, '', ''],
    ['low_memory', 'triangle-alert', failed, 'Thử lần nữa', 'rotate-cw'], ['start_failed', 'triangle-alert', failed, 'Thử lần nữa', 'rotate-cw']]) {
    b.clear();
    await b.state([], { power: 'failed', code, text: `why <${code}>` });
    assert.deepStrictEqual(card(b), [icon, `${title} why <${code}>${label && ` ${label}`}`, mark]);
    if (label) b.root.press(label);
    assert.strictEqual(b.sent('power').length, mark === 'rotate-cw' ? 1 : 0);
    await b.state([], { power: 'starting' });
  }
  assert.deepStrictEqual(b.calls, [['nav', 'plugins']]);
  await b.state([shop(1)]);
  assert.deepStrictEqual(card(b), ['loader-circle', 'Chờ chút...', '']);
  await b.show(1);
  await b.state([shop(1), shop(2)], { active: 2 }); // later tabs wait for their picture on an empty frame
  assert.deepStrictEqual([b.cover, b.surface.classList.contains('nb-empty')], ['', true]);
  await b.state([shop(1), shop(2, { broken: true })], { active: 2 });
  assert.deepStrictEqual(card(b), ['triangle-alert', 'Trang này bị lỗi nên đã dừng Tải lại trang', 'rotate-cw']);
  b.wire.drop(1006);
  await b.window.advance(20);
  assert.deepStrictEqual(card(b), ['loader-circle', 'Mất kết nối, đang nối lại lần nữa...', '']);
  await b.window.advance(1000);
  b.wire.drop(1008);
  await b.window.advance(20);
  assert.deepStrictEqual(card(b), ['triangle-alert', 'Trình duyệt chưa bật lên được Chưa đăng nhập dashboard thì chưa mở trình duyệt được.', '']);
});

test('loi-noi B while it does not run: no strip, no key, nothing to go with; off empties the bar and counts 0', async () => {
  const b = await browse({ narrow: true, tabs: [shop(1, { back: true, forward: true }), shop(2)] });
  const look = () => [b.root.get('.nb-tabs').hidden, b.root.get('.nb-key').hidden, b.root.buttons('Quay lại')[0].disabled, b.root.buttons('Hiện bàn phím')[0].disabled, b.bar.disabled, b.bar.value, b.root.get('.nb-count').seen];
  assert.deepStrictEqual(look(), [true, false, false, false, false, 'gom.vn', '2']);
  await b.state([shop(1), shop(2)], { power: 'off', why: 'owner' });
  assert.deepStrictEqual(look(), [true, true, true, true, true, '', '0']);
  const wide = await browse({ tabs: [shop(1, { back: true, forward: true })] });
  assert.ok(!wide.root.get('.nb-tabs').hidden);
  wide.bar.focus();
  wide.type(wide.bar, 'lúa');
  wide.wire.drop(1006);
  await wide.window.advance(20);
  assert.deepStrictEqual([wide.root.get('.nb-tabs').hidden, wide.root.get('.nb-key').hidden, wide.bar.disabled, wide.bar.value, ...['Quay lại', 'Đi tới', 'Tải lại trang'].map((n) => wide.root.buttons(n)[0].disabled)],
    [true, true, true, 'lúa', true, true, true]);
});

test('H4 taken by another device: dimmed, no reconnecting, a button to take it back', async () => {
  const b = await browse();
  await b.tell({ type: 'taken' });
  b.wire.drop(1000);
  await b.window.advance(60000);
  assert.strictEqual(b.wires.length, 1);
  assert.match(b.cover, /^Trình duyệt đang mở ở một thiết bị khác Cùng một lúc chỉ một thiết bị dùng được\. Dùng tại đây$/);
  assert.deepStrictEqual(b.icons('.nb-cover'), ['monitor-smartphone']);
  assert.ok(b.root.get('.nb-cover').classList.contains('nb-taken') && !b.surface.classList.contains('nb-empty'));
  assert.strictEqual(b.bar.value, 'gom.vn');
  b.root.press('Dùng tại đây');
  assert.strictEqual(b.wires.length, 2);
});

test('H5 lost line: reconnects ever slower but within 8 seconds; 1008 is final; wake=0 only after the owner turned it off', async () => {
  const b = await browse();
  const gaps = [];
  for (let i = 0; i < 8; i += 1) {
    const before = b.window.performance.now(), count = b.wires.length;
    b.wire.drop(1006);
    while (b.wires.length === count) await b.window.advance(100);
    gaps.push(b.window.performance.now() - before);
  }
  assert.ok(gaps[0] <= 1000 && gaps.every((g, i) => g <= 8100 && (!i || g >= gaps[i - 1] - 100)), String(gaps));
  assert.match(b.cover, /đang nối lại/);
  assert.match(b.wire.url, /wake=1/);
  b.accept();
  await b.state([shop(1)], { power: 'off', why: 'owner', dialog: null });
  b.wire.drop(1012);
  await b.window.advance(8000);
  assert.match(b.wire.url, /wake=0/);
  b.accept();
  await b.state([shop(1)], { power: 'off', why: 'idle' });
  b.wire.drop(1006);
  b.window.dispatchEvent({ type: 'online' });
  assert.match(b.wire.url, /wake=1/);
  const count = b.wires.length;
  b.wire.drop(1008);
  await b.window.advance(60000);
  assert.strictEqual(b.wires.length, count);
  assert.match(b.cover, /Chưa đăng nhập dashboard/);
});

test('H6 a crashed tab has a reload button', async () => {
  const b = await browse();
  await b.state([shop(1, { broken: true })]);
  assert.match(b.cover, /bị lỗi/);
  b.root.get('.nb-cover').press('Tải lại trang');
  assert.deepStrictEqual(b.sent('history'), [{ type: 'history', tab: 1, act: 'reload' }]);
});

// --- pictures ----------------------------------------------------------------

test('H7 busy drawing keeps only the last; other tabs and broken pictures are skipped; every one is answered', async () => {
  const b = await browse({ tabs: [shop(1), shop(2)] });
  let release;
  b.slow = new Promise((go) => { release = go; });
  b.show(1, 2, 500, 400, 2); b.show(1, 3, 500, 400, 3); await b.show(1, 4, 500, 400, 4);
  assert.deepStrictEqual(b.sent('seen').map((m) => m.number), [3]);
  release();
  b.slow = null;
  await settle();
  const canvas = b.root.get('.nb-canvas');
  assert.strictEqual(canvas.drawn.mark, 4);
  await b.show(2, 5, 500, 400, 5);
  await b.show(1, 6, 500, 400, 0);
  assert.strictEqual(canvas.drawn.mark, 4);
  await b.show(1, 7, 500, 400, 9);
  assert.strictEqual(canvas.drawn.mark, 9);
  assert.deepStrictEqual(b.sent('seen').map((m) => m.number), [3, 2, 4, 5, 6, 7]);
  b.wire.onmessage({ data: new ArrayBuffer(5) });
  await b.tell('not json'); await b.tell('null'); await b.tell({ type: 'mystery' }); await b.tell({ type: 'state' }); await b.tell({ type: 'constructor' });
  assert.match(b.seen, /Gốm/);
});

test('H7 without createImageBitmap a picture is still drawn, and a bad one still answered', async () => {
  const images = [];
  const b = await browse({ picture: false, window: { createImageBitmap: undefined, Image: class { constructor() { images.push(this); this.width = 10; this.height = 10; } }, URL: { createObjectURL: () => 'blob:1', revokeObjectURL() { } } } });
  await b.show(1, 1);
  images[0].onload();
  await settle();
  assert.strictEqual(b.root.get('.nb-canvas').drawn, images[0]);
  await b.show(1, 2);
  images[1].onerror();
  await settle();
  assert.deepStrictEqual(b.sent('seen').map((m) => m.number), [1, 2]);
});

test('H8 never larger than life, fitted, centred across, at the top', async () => {
  const b = await browse();
  const style = b.root.get('.nb-canvas').style;
  assert.deepStrictEqual([style.width, style.height, style.transform], ['500px', '400px', 'translate(250px, 0px) scale(1)']);
  await b.show(1, 2, 2000, 700);
  assert.deepStrictEqual([style.width, style.height, style.transform], ['1000px', '350px', 'translate(0px, 0px) scale(1)']);
});

test('H9 L3-8 the kind of page: default by width, switched, remembered, back to 100%; blocked storage is no obstacle', async () => {
  assert.strictEqual((await browse({ closed: true, narrow: true, local: { 'naota.browser.mode': 'odd' } }).then((b) => { b.accept(); return b.wire.sent[0]; })).mode, 'mobile');
  const b = await browse();
  b.root.press('Thêm nữa');
  b.root.press('Bản điện thoại');
  assert.strictEqual(b.root.querySelectorAll('.nb-panel').length, 0); // choosing closes the menu
  assert.deepStrictEqual(plain(b.sent('view')[0], 'mode', 'narrow'), ['mobile', false]);
  assert.strictEqual(b.local.data['naota.browser.mode'], 'mobile');
  const thrower = new Proxy({}, { get() { throw new Error('denied'); } });
  const c = await browse({ window: { localStorage: thrower, sessionStorage: thrower } });
  c.root.press('Thêm nữa');
  c.root.press('Bản điện thoại');
  assert.strictEqual(c.sent('view')[0].mode, 'mobile');
});

test('H10 6.5 hiding is told; leaving closes the line and leaves nothing behind; opening twice is one line', async () => {
  const b = await browse();
  b.window.document.visibilityState = 'hidden';
  b.window.document.dispatchEvent({ type: 'visibilitychange' });
  assert.deepStrictEqual(b.sent('watching'), [{ type: 'watching', on: false }]);
  b.window.NaotaBrowser.render(b.holder);
  assert.strictEqual(b.wires.length, 1);
  b.window.document.visibilityState = 'visible';
  await b.tell({ type: 'notice', code: 'page_failed', text: 'x' });
  b.window.NaotaBrowser.leave();
  assert.ok(b.wire.closedByPage);
  assert.deepStrictEqual([b.window.jobs.size, b.window.count(), b.window.document.count(), b.holder.childNodes.length], [0, 0, 0, 0]);
  await b.window.advance(60000);
  assert.strictEqual(b.wires.length, 1);
  b.window.NaotaBrowser.render(b.holder);
  b.window.NaotaBrowser.render(b.holder);
  assert.strictEqual(b.wires.length, 2);
});

// --- address bar and start page ----------------------------------------------

test('H11 the bar: short when idle, whole and selected when entered, Escape gives up, the icon tells', async () => {
  const b = await browse();
  const mark = () => b.root.get('.nb-address').children[0].dataset.icon;
  for (const [url, shown, name] of [['https://gom.vn/', 'gom.vn', 'lock'], ['https://gom.vn/a/', 'gom.vn/a/', 'lock'], ['http://127.0.0.1:7850/', 'http://127.0.0.1:7850/', 'globe'], ['https://gom.vn/?a=/', 'gom.vn/?a=/', 'lock']]) {
    await b.state([shop(1, { url })]);
    assert.deepStrictEqual([b.bar.value, mark()], [shown, name]);
    b.bar.focus();
    assert.deepStrictEqual([b.bar.value, b.bar.selectionStart, b.bar.selectionEnd], [url, 0, url.length]);
    b.bar.setSelectionRange(3, 3);
    b.bar.fire('mouseup');
    assert.strictEqual(b.bar.selectionEnd, url.length);
    b.type(b.bar, 'lúa');
    await b.state([shop(1, { url, title: 'changed' })]);
    assert.strictEqual(b.bar.value, 'lúa');
    b.bar.fire('keydown', { key: 'Escape' });
    await b.window.advance(20);
    assert.strictEqual(b.bar.value, shown);
  }
  await b.state([tab(1)]);
  assert.strictEqual(mark(), 'search');
});

test('H15 L3-7 going from the bar; composing Enter does nothing; a refusal keeps the words', async () => {
  const b = await browse();
  b.bar.focus();
  b.type(b.bar, 'javascript:x');
  b.bar.fire('keydown', { key: 'Enter', isComposing: true });
  b.bar.fire('keydown', { key: 'Enter', keyCode: 229 });
  assert.strictEqual(b.sent('go').length, 0);
  b.bar.fire('keydown', { key: 'Enter' });
  const [go] = b.sent('go');
  assert.deepStrictEqual(plain(go, 'tab', 'text'), [1, 'javascript:x']);
  await b.tell({ type: 'refused', n: go.n, code: 'bad_address', text: 'Không mở được' });
  assert.strictEqual(b.bar.value, 'javascript:x');
  assert.match(b.seen, /Không mở được/);
  await b.state([shop(1, { url: 'https://lua.vn/' })]);
  assert.strictEqual(b.bar.value, 'lua.vn');
});

test('H12 H13 H16 the start page: only on our own empty tab, takes the keyboard on a computer, not on a phone', async () => {
  const b = await browse({ tabs: [tab(1)], picture: false });
  assert.strictEqual(b.root.get('.nb-start').seen, ''); // no title, no explaining: an icon, one field, one button
  assert.deepStrictEqual([b.icons('.nb-start'), b.big.getAttribute('placeholder')], [['globe', 'search', 'arrow-right'], 'Gõ địa chỉ hay từ muốn tìm']);
  assert.strictEqual(b.active, b.window.document.body);
  await b.state([shop(1)]);
  await b.state([tab(1)]);
  assert.strictEqual(b.active, b.big);
  b.type(b.big, 'gốm bát');
  b.big.setSelectionRange(2, 2);
  await b.state([tab(1), shop(2, { title: 'other' })]);
  assert.deepStrictEqual([b.big.value, b.big.selectionStart], ['gốm bát', 2]);
  b.big.fire('keydown', { key: 'Enter' });
  assert.deepStrictEqual(plain(b.sent('go')[0], 'tab', 'text'), [1, 'gốm bát']);
  await b.state([tab(1, { loading: true })]);
  assert.ok(b.root.get('.nb-start').hidden);
  await b.state([tab(1)]); // it was only a download
  assert.deepStrictEqual([b.root.get('.nb-start').hidden, b.big.value], [false, 'gốm bát']);
  await b.state([tab(1, { ours: false })]);
  assert.ok(b.root.get('.nb-start').hidden);
  await b.state([shop(1)]);
  b.bar.focus();
  b.type(b.bar, 'typing');
  await b.state([tab(1)]);
  assert.strictEqual(b.active, b.bar);
  const phone = await browse({ tabs: [tab(1)], narrow: true, picture: false });
  assert.notStrictEqual(phone.active, phone.big);
  phone.root.press('Các tab');
  phone.root.press('Thêm tab');
  assert.strictEqual(phone.active, phone.big);
});

test('H14 each tab keeps its words; a new tab takes them, and the order to go, even before it exists', async () => {
  const b = await browse({ tabs: [tab(1)], picture: false });
  b.type(b.big, 'gốm');
  b.add();
  await settle();
  b.add();
  assert.strictEqual(b.big.value, '');
  b.type(b.big, 'lua.vn');
  b.big.fire('keydown', { key: 'Enter' });
  assert.strictEqual(b.sent('go').length, 0);
  const [first, second] = b.sent('open_tab');
  assert.notStrictEqual(first.ref, second.ref);
  await b.state([tab(1), tab(2, { ref: first.ref })], { active: 2 });
  assert.strictEqual(b.big.value, 'lua.vn');
  assert.strictEqual(b.sent('go').length, 0);
  await b.state([tab(1), tab(2, { ref: first.ref }), tab(3, { ref: second.ref })], { active: 3 });
  assert.deepStrictEqual(b.sent('go').map((m) => plain(m, 'tab', 'text')), [[3, 'lua.vn']]);
  await b.state([tab(1), tab(2, { ref: first.ref }), shop(3, { ref: second.ref })], { active: 1 });
  assert.strictEqual(b.big.value, 'gốm');
  b.add();
  b.type(b.big, 'x');
  await b.tell({ type: 'refused', n: b.sent('open_tab').at(-1).n, code: 'tab_limit', text: 'Đã đủ tab' });
  assert.strictEqual(b.big.value, 'gốm');
  assert.match(b.seen, /Đã đủ tab/);
});

test('4 the line breaks while a new tab is on its way: found again by ref, else the words stay', async () => {
  const b = await browse({ tabs: [shop(1)] });
  b.add();
  b.type(b.big, 'lua.vn');
  b.big.fire('keydown', { key: 'Enter' });
  const { ref } = b.sent('open_tab')[0];
  b.wire.drop(1006);
  await b.window.advance(1000);
  b.accept();
  await b.state([shop(1)]);
  assert.strictEqual(b.big.value, 'lua.vn');
  assert.strictEqual(b.sent('go').length, 0);
  b.big.fire('keydown', { key: 'Enter' });
  assert.strictEqual(b.sent('open_tab')[0].ref, ref);
  b.wire.drop(1006);
  await b.window.advance(1000);
  b.accept();
  await b.state([shop(1), tab(2, { ref })], { active: 2 });
  assert.deepStrictEqual(b.sent('go').map((m) => plain(m, 'tab', 'text')), [[2, 'lua.vn']]);
});

// --- tabs --------------------------------------------------------------------

test('H17 H34 the strip: names, icons, middle button, sleeping, full; a press survives an update', async () => {
  const b = await browse({ tabs: [shop(1), tab(2), shop(3, { title: '', url: 'https://a.vn/x', asleep: true, loading: true }), tab(4, { ours: false, broken: true })] });
  const all = () => b.root.querySelectorAll('.nb-tab');
  assert.deepStrictEqual(all().map((n) => n.get('.nb-name').seen), ['Gốm', 'Thêm tab', 'a.vn', 'Thêm tab']);
  assert.deepStrictEqual(all().map((n) => n.get('.nb-ic').dataset.icon), ['globe', 'globe', 'loader-circle', 'triangle-alert']);
  assert.ok(all()[2].classList.contains('nb-asleep') && all()[0].classList.contains('nb-now'));
  const third = all()[2], shut = third.get('.nb-tab-shut');
  await b.state([shop(3, { title: 'Mới' }), shop(1)], { max_tabs: 2 });
  assert.strictEqual(all()[0], third);
  assert.strictEqual(all().length, 2);
  shut.click();
  third.fire('auxclick', { button: 1 });
  third.get('.nb-tab-open').click();
  assert.deepStrictEqual(b.wire.sent.filter((m) => m.tab).map((m) => m.type), ['close_tab', 'close_tab', 'show_tab']);
  assert.ok(b.root.buttons('Thêm tab')[0].disabled);
});

test('H18 H30 narrow: its own tools, tab sheet with count, name, address, close', async () => {
  const b = await browse({ narrow: true, tabs: [shop(1), shop(2, { title: 'Hai', url: 'https://hai.vn/x' })] });
  const names = (root) => root.querySelectorAll('button').filter((n) => !n.hidden && !n.closest('[hidden]')).map((n) => n.getAttribute('aria-label'));
  assert.deepStrictEqual(names(b.root.get('.nb-tools')), ['Quay lại', 'Giữ đăng nhập', 'Các tab 2/6', 'Hiện bàn phím', 'Thêm nữa']);
  assert.ok(b.root.get('.nb-address').contains(b.root.get('.nb-key')));
  assert.strictEqual(b.bar.getAttribute('placeholder'), 'Nhập địa chỉ');
  b.root.press('Các tab');
  assert.match(b.root.get('.nb-panel').seen, /^Các tab 2\/6 Thêm tab Gốm gom\.vn Hai hai\.vn\/x$/);
  assert.ok(b.root.get('.nb-panel').classList.contains('nb-sheet'));
  b.root.get('.nb-panel').querySelectorAll('.nb-row')[1].get('.nb-pick').click();
  assert.deepStrictEqual(b.sent('show_tab'), [{ type: 'show_tab', tab: 2 }]);
  b.root.press('Thêm nữa');
  assert.match(b.root.get('.nb-panel').seen, /^Đi tới Tải lại trang File đã tải Cách hiện trang Bản máy tính Bản điện thoại Chép phần chữ đang chọn Mở trang Phiên đăng nhập/);
  const wide = await browse({ tabs: [shop(1, { back: true, loading: true })] });
  assert.deepStrictEqual(names(wide.root.get('.nb-tools')), ['Quay lại', 'Đi tới', 'Ngừng tải', 'Giữ đăng nhập', 'File đã tải', 'Thêm nữa']);
  assert.deepStrictEqual(wide.icons('.nb-tools'), ['arrow-left', 'arrow-right', 'x', 'lock', 'key-round', 'download', 'ellipsis']);
  assert.ok(!wide.root.get('.nb-address').contains(wide.root.get('.nb-key')));
  assert.deepStrictEqual([wide.root.buttons('Quay lại')[0].disabled, wide.root.buttons('Đi tới')[0].disabled, wide.root.get('.nb-progress').hidden], [false, true, false]);
  wide.root.press('Ngừng tải');
  assert.deepStrictEqual(wide.sent('history'), [{ type: 'history', tab: 1, act: 'stop' }]);
});

test('loi-noi 5 a sleeping tab is pale in the strip only, not in the narrow list', async () => {
  const b = await browse({ narrow: true, tabs: [shop(1), shop(2, { asleep: true })] });
  b.root.press('Các tab');
  assert.deepStrictEqual(b.root.querySelectorAll('.nb-row').map((n) => n.classList.contains('nb-asleep')), [false, false]);
});

test('L3-1 L3-2 language, theme and turning the phone change the page without a new line or lost words', async () => {
  const b = await browse({ tabs: [tab(1)], picture: false });
  b.type(b.big, 'gốm');
  b.window.language.now = 'en';
  b.window.dispatchEvent({ type: 'naota:i18n' });
  await b.window.advance(20);
  assert.strictEqual(b.big.getAttribute('placeholder'), 'Type an address or words to look up');
  b.window.background = 'rgb(10, 12, 16)';
  b.window.dispatchEvent({ type: 'naota-theme-change' });
  await b.window.advance(20);
  assert.strictEqual(b.sent('view')[0].theme, 'dark');
  b.bar.focus();
  b.type(b.bar, 'lúa');
  b.window.innerWidth = 860;
  b.window.dispatchEvent({ type: 'resize' });
  await b.window.advance(300);
  assert.deepStrictEqual([b.root.classList.contains('nb-narrow'), b.big.value, b.bar.value, b.wires.length], [true, 'gốm', 'lúa', 1]);
  assert.deepStrictEqual(plain(b.sent('view').at(-1), 'narrow', 'mode'), [true, 'mobile']);
  b.window.innerWidth = 861;
  b.window.dispatchEvent({ type: 'resize' });
  await b.window.advance(20);
  assert.ok(!b.root.classList.contains('nb-narrow'));
});

test('L3-3 a frame being dragged is told once it is still; a frame without a size is not told', async () => {
  const b = await browse();
  const stage = b.root.get('.nb-stage');
  for (let i = 1; i <= 20; i += 1) {
    stage.box = { ...stage.box, width: 500 + i };
    b.window.dispatchEvent({ type: 'resize' });
    await b.window.advance(30);
  }
  assert.strictEqual(b.sent('view').length, 0);
  await b.window.advance(69); // 99 ms since the last change
  assert.strictEqual(b.sent('view').length, 0);
  await b.window.advance(1);
  assert.deepStrictEqual(b.sent('view').map((m) => m.w), [520]);
  stage.box = { ...stage.box, width: 0 };
  b.window.dispatchEvent({ type: 'resize' });
  await b.window.advance(300);
  assert.strictEqual(b.sent('view').length, 1);
});

// --- hands -------------------------------------------------------------------

test('H19 mouse: buttons, counts, one move per frame, release outside, wheel by lines, nothing beside the picture', async () => {
  const b = await browse(); // the picture is 500 wide and starts at x = 250
  b.mouse('mousedown', 100, 50);
  assert.strictEqual(b.wire.sent.length, 0);
  b.mouse('mousedown', 350, 50, { detail: 5, shiftKey: true });
  for (let i = 0; i < 5; i += 1) b.mouse('mousemove', 360 + i, 60, { on: b.window });
  await b.window.advance(20);
  b.mouse('mouseup', 5000, -20, { on: b.window });
  assert.deepStrictEqual(b.sent('pointer').map((m) => plain(m, 'act', 'x', 'y', 'held', 'clicks')), [['down', 100, 50, false, 2], ['move', 114, 60, true, 1], ['up', 500, 0, false, 2]]);
  assert.strictEqual(b.sent('pointer')[0].mods, 8);
  b.mouse('mousedown', 350, 50, { button: 2 });
  b.mouse('mouseup', 350, 50, { button: 2, on: b.window });
  assert.strictEqual(b.sent('pointer').at(-1).button, 'right');
  assert.ok(b.surface.fire('contextmenu').defaultPrevented);
  b.mouse('wheel', 350, 50, { deltaX: 0, deltaY: 3, deltaMode: 1 });
  b.mouse('wheel', 350, 50, { deltaX: 0, deltaY: 50, deltaMode: 0 });
  await b.window.advance(20);
  assert.deepStrictEqual(b.sent('scroll').map((m) => plain(m, 'x', 'dy')), [[100, 150]]);
});

test('H20 phone page: a finger is a real touch; two fingers enlarge instead, up to four times, around the fingers', async () => {
  const b = await browse({ narrow: true, picture: false });
  await b.show(1, 1, 390, 600);
  b.clear();
  b.touch('touchstart', [100, 100]);
  b.touch('touchmove', [100, 140]); b.touch('touchmove', [100, 150]);
  await b.window.advance(20);
  b.touch('touchend');
  assert.deepStrictEqual(b.sent('touch').map((m) => [m.act, m.points]), [['start', [{ x: 100, y: 100 }]], ['move', [{ x: 100, y: 150 }]], ['end', []]]);
  b.clear();
  b.touch('touchstart', [100, 100]);
  b.touch('touchstart', [100, 100], [200, 100]);
  assert.deepStrictEqual(b.sent('touch').map((m) => m.act), ['start', 'move', 'end']); // slid away, so no tap
  const at = () => /translate\((.+)px, (.+)px\) scale\((.+)\)/.exec(b.root.get('.nb-canvas').style.transform).slice(1).map(Number);
  b.touch('touchmove', [50, 100], [250, 100]);
  let [x, y, zoom] = at();
  assert.deepStrictEqual([zoom, (150 - x) / zoom, (100 - y) / zoom], [2, 150, 100]);
  await b.window.advance(20);
  assert.strictEqual(b.root.get('.nb-percent').seen, '200% · trả về 100%');
  b.touch('touchmove', [0, 100], [5000, 100]);
  [x, y, zoom] = at();
  assert.strictEqual(zoom, 4);
  assert.ok(x <= 0 && x >= 390 - 390 * 4 && y <= 0 && y >= 600 - 600 * 4);
  b.touch('touchend', [0, 100]);
  b.clear();
  b.touch('touchmove', [30, 160]);
  b.touch('touchend');
  assert.strictEqual(b.wire.sent.length, 0);
  b.touch('touchstart', [200, 200]);
  b.touch('touchend');
  assert.deepStrictEqual(b.sent('touch').map((m) => m.act), ['start', 'end']); // a tap still works when enlarged
  b.root.get('.nb-percent').click();
  assert.strictEqual(at()[2], 1);
});

test('H20 computer page on a touch screen: tap is a click, swipe scrolls, enlarged pans first; the hint goes away', async () => {
  const b = await browse({ narrow: true, local: { 'naota.browser.mode': 'desktop' }, picture: false });
  await b.show(1, 1, 1280, 1969);
  assert.ok(!b.root.get('.nb-hint').hidden);
  assert.strictEqual(b.root.get('.nb-hint').seen, 'Dùng hai ngón tay để phóng to');
  await b.window.advance(4900);
  assert.ok(!b.root.get('.nb-hint').hidden);
  await b.window.advance(100);
  assert.ok(b.root.get('.nb-hint').hidden);
  for (const mode of ['Bản điện thoại', 'Bản máy tính']) { b.root.press('Thêm nữa'); b.root.press(mode); await b.window.advance(20); }
  assert.ok(b.root.get('.nb-hint').hidden); // once for every opening of the page
  b.clear();
  const scale = 600 / 1969;
  b.touch('touchstart', [195, 300]); b.touch('touchend');
  assert.deepStrictEqual(b.sent('pointer').map((m) => m.act), ['move', 'down', 'up']);
  b.clear();
  b.touch('touchstart', [195, 300]);
  b.touch('touchmove', [195, 270]);
  await b.window.advance(20);
  b.touch('touchend');
  assert.strictEqual(b.sent('pointer').length, 0);
  assert.ok(Math.abs(b.sent('scroll')[0].dy - 30 / scale) < 0.1);
  b.touch('touchstart', [100, 300], [200, 300]); b.touch('touchmove', [50, 300], [250, 300]); b.touch('touchend');
  b.clear();
  b.touch('touchstart', [195, 300]);
  b.touch('touchmove', [195, 280]);
  await b.window.advance(20);
  assert.strictEqual(b.sent('scroll').length, 0);
  b.touch('touchmove', [195, -2000]);
  await b.window.advance(20);
  assert.ok(b.sent('scroll')[0].dy > 0);
});

/** Plays what an input method does: the field changes, the page is told. */
function writer(b) {
  let page = '';
  const { pieces } = b.window.NaotaBrowserHands;
  return {
    set(text) { b.field.value = `${b.field.value.match(/^\u200b*/)[0]}${text}`; b.field.fire('input'); },
    get page() {
      page = '';
      for (const m of b.wire.sent) {
        if (m.type === 'write') page = pieces(page).slice(0, m.erase ? -m.erase : undefined).join('') + m.text;
        else if (m.type === 'key' && m.key === 'Enter' && m.act === 'down') page += '\n';
      }
      return page;
    },
  };
}

test('H21 Telex, VNI and phone corrections end up right; emoji go whole; phone Enter is Enter', async () => {
  const b = await browse();
  b.mouse('mousedown', 350, 50); b.mouse('mouseup', 350, 50, { on: b.window });
  assert.strictEqual(b.active, b.field);
  const w = writer(b);
  for (const step of ['t', 'ti', 'tie', 'tiê', 'tiên', 'tiêng', 'tiếng', 'tiếng ', 'tiếng v', 'tiếng vi', 'tiếng việ', 'tiếng việt']) w.set(step);
  assert.strictEqual(w.page, 'tiếng việt');
  b.field.fire('compositionstart');
  w.set('tiếng việt nươc'); w.set('tiếng việt nước'.normalize('NFD'));
  b.field.fire('compositionend');
  assert.strictEqual(w.page, 'tiếng việt nước');
  w.set('tiếng việt nước 👨‍👩‍👧🇻🇳👍🏽');
  b.clear();
  w.set('tiếng việt nước 👨‍👩‍👧🇻🇳');
  w.set('tiếng việt nước 👨‍👩‍👧');
  w.set('tiếng việt nước ');
  assert.deepStrictEqual(b.sent('write').map((m) => [m.erase, m.text]), [[1, ''], [1, ''], [1, '']]);
  b.clear();
  w.set('tiếng việt nước a\nb');
  assert.strictEqual(w.page, 'a\nb');
  assert.deepStrictEqual(b.sent('key').map((m) => plain(m, 'act', 'key', 'vk')), [['down', 'Enter', 13], ['up', 'Enter', 13]]);
  b.clear();
  for (let i = 0; i < 5; i += 1) { b.field.value = b.field.value.slice(0, -1); b.field.fire('input'); }
  assert.strictEqual(b.sent('write').reduce((sum, m) => sum + m.erase, 0), 5);
});

test('H21 H22 keys: controls, shortcuts with Ctrl and Cmd, AltGr is a character, composing keys are left alone', async () => {
  const b = await browse();
  b.field.focus();
  const key = (name, more) => b.field.fire('keydown', { key: name, code: name, keyCode: 1, getModifierState: () => false, ...more });
  assert.ok(key('Enter', { keyCode: 13, shiftKey: true }).defaultPrevented);
  b.field.fire('keyup', { key: 'Enter', code: 'Enter' });
  assert.deepStrictEqual(b.sent('key').map((m) => plain(m, 'act', 'key', 'vk', 'mods')), [['down', 'Enter', 13, 8], ['up', 'Enter', 13, 8]]);
  b.clear();
  for (const name of ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End', 'PageUp', 'PageDown', 'Tab', 'Escape', 'Delete', 'Insert', 'F5']) assert.ok(key(name).defaultPrevented, name);
  assert.strictEqual(b.sent('key').length, 13);
  b.clear();
  key('a', { ctrlKey: true }); key('Z', { metaKey: true, shiftKey: true }); key('z', { ctrlKey: true }); key('y', { ctrlKey: true }); key('x', { metaKey: true }); key('c', { ctrlKey: true });
  assert.deepStrictEqual(b.sent('key').map((m) => m.edit), ['select_all', 'redo', 'undo', 'redo']);
  assert.deepStrictEqual(b.sent('copy').map((m) => m.cut), [true, false]);
  b.clear();
  for (const more of [{ ctrlKey: true, altKey: true }, { ctrlKey: true, altKey: true, getModifierState: () => true }]) assert.ok(!key('@', more).defaultPrevented);
  assert.ok(!key('Enter', { isComposing: true }).defaultPrevented);
  assert.ok(!key('Backspace').defaultPrevented);
  assert.ok(!key('v', { ctrlKey: true }).defaultPrevented);
  assert.strictEqual(b.wire.sent.length, 0);
  key('F6');
  assert.strictEqual(b.active, b.bar);
});

test('H22 pasting: 20,000 characters go, one more is refused aloud, none is cut', async () => {
  const b = await browse();
  b.field.focus();
  const paste = (text) => b.field.fire('paste', { clipboardData: { getData: () => text } });
  paste('é'.repeat(19999) + '\r\n');
  assert.strictEqual(b.sent('write')[0].text.length, 20000);
  paste('é'.repeat(20001));
  assert.strictEqual(b.sent('write').length, 1);
  assert.match(b.seen, /dài quá 20\.000/);
});

test('H23 a phone keyboard comes only by the button, goes by the button or when the page leaves the field', async () => {
  const b = await browse({ narrow: true });
  b.touch('touchstart', [100, 100]); b.touch('touchend');
  assert.notStrictEqual(b.active, b.field);
  const button = b.root.buttons('bàn phím')[0];
  await b.tell({ type: 'field', editable: true });
  assert.ok(button.classList.contains('nb-dot'));
  assert.notStrictEqual(b.active, b.field);
  const press = async () => { button.click(); await settle(); };
  await press();
  assert.ok(b.active === b.field);
  await b.window.advance(20);
  assert.ok(!button.classList.contains('nb-dot')); // already typing
  await press();
  assert.ok(b.active !== b.field);
  await press();
  await b.tell({ type: 'field', editable: false });
  assert.notStrictEqual(b.active, b.field);
  assert.ok(!button.classList.contains('nb-dot'));
  await b.state([tab(1)]);
  await press();
  assert.ok(b.active === b.big);
});

test('H24 copying: into the clipboard, by hand when refused, told when nothing is selected', async () => {
  const written = [];
  class ClipboardItem { constructor(items) { this.items = items; } }
  const clipboard = { write: async ([item]) => { written.push((await item.items['text/plain']).parts[0]); }, writeText: async () => { throw new Error('no'); } };
  const b = await browse({ window: { ClipboardItem, navigator: { clipboard } } });
  const copy = async (text) => { b.root.press('Thêm nữa'); b.root.press('Chép phần chữ'); await b.tell({ type: 'copied', text }); await settle(); };
  await copy('Mã đơn 12');
  assert.deepStrictEqual(written, ['Mã đơn 12']);
  assert.match(b.seen, /Đã chép vào bộ nhớ tạm rồi/);
  await copy('');
  assert.match(b.seen, /Trên trang chưa chọn chữ nào/);
  clipboard.write = async () => { throw new Error('denied'); };
  await copy('<b>x</b>');
  assert.strictEqual(b.root.get('.nb-copy').value, '<b>x</b>');
  const box = b.root.get('.nb-panel');
  assert.ok(box.classList.contains('nb-centre'));
  assert.match(box.seen, /^Chép chữ Trình duyệt chặn việc tự chép\. .* Đóng lại$/);
  box.press('Đóng lại');
  assert.strictEqual(b.root.querySelectorAll('.nb-panel').length, 0);
});

// --- dialogs, login, menu, files ---------------------------------------------

const asking = (id, kind, more) => ({ dialog: { id, tab: 1, host: 'gom.vn', kind, text: 'Xoá\nthật?', preset: '', ...more } });

test('H25 H34 L3-4 dialogs: words, buttons, Enter and Escape; typed words survive updates; one answer only', async () => {
  const b = await browse();
  await b.state([shop(1)], asking(1, 'confirm'));
  const box = () => b.root.get('.nb-dialog');
  assert.match(box().seen, /^gom\.vn muốn hỏi Xoá thật\? Huỷ bỏ Đồng ý$/);
  const yes = b.root.press('Đồng ý');
  yes.click();
  b.active.fire('keydown', { key: 'Escape' });
  assert.deepStrictEqual(b.sent('answer'), [{ type: 'answer', id: 1, ok: true, text: '' }]);
  await b.state([shop(1)], asking(2, 'prompt', { preset: 'TET' }));
  const input = box().get('input');
  assert.deepStrictEqual([b.active === input, input.value, input.selectionStart, input.selectionEnd], [true, 'TET', 0, 3]);
  b.type(input, 'HE');
  await b.state([shop(1, { title: 'khác' })], asking(2, 'prompt', { preset: 'TET' }));
  assert.strictEqual(box().get('input').value, 'HE');
  input.fire('keydown', { key: 'Enter', isComposing: true });
  assert.strictEqual(b.sent('answer').length, 1);
  input.fire('keydown', { key: 'Enter' });
  assert.deepStrictEqual(b.sent('answer')[1], { type: 'answer', id: 2, ok: true, text: 'HE' });
  await b.state([shop(1)], asking(3, 'alert'));
  assert.strictEqual(box().querySelectorAll('button').length, 1);
  await b.state([shop(1)], asking(4, 'leave', { text: 'their words' }));
  assert.match(box().seen, /^gom\.vn muốn hỏi Trang web muốn hỏi lại cho chắc.*Ở lại trang Rời đi$/);
  assert.doesNotMatch(box().seen, /their words/);
  b.active.fire('keydown', { key: 'Escape' });
  assert.strictEqual(b.sent('answer').at(-1).ok, false);
  await b.state([shop(1)], asking(5, 'prompt'));
  b.type(box().get('input'), 'mã 12');
  b.wire.drop(1006);
  await b.window.advance(20);
  b.root.press('Đồng ý'); // nobody hears it yet
  await b.window.advance(1000);
  b.accept();
  await b.state([shop(1)], asking(5, 'prompt'));
  b.root.press('Đồng ý');
  assert.deepStrictEqual(b.sent('answer'), [{ type: 'answer', id: 5, ok: true, text: 'mã 12' }]);
});

const preview = { ok: true, site: 'gom.vn', url: 'https://gom.vn/a', title: 'Gốm', encryption: true, selected: 'q2',
  sites: [{ site: 'gom.vn', count: 3, checked: true }, { site: 'lodat.net', count: 2, checked: false }],
  matches: [{ id: 'q1', name: 'Quầy 1', sites: ['gom.vn'] }, { id: 'q2', name: '<b>Quầy 2</b>', sites: ['gom.vn', 'lua.vn'] }] };

test('H26 H27 H28 keeping a login: the key, the choices, sending, failing keeps everything, done offers the vault', async () => {
  const b = await browse({ replies: { '/browser/save-login/preview': preview, '/browser/save-login': 'offline' } });
  const key = b.root.get('.nb-key');
  await b.state([shop(1, { login: { id: 'q2', name: 'Quầy 2' } })]);
  assert.match(key.seen, /Quầy 2/);
  assert.ok(key.classList.contains('nb-held'));
  key.click();
  await settle();
  assert.strictEqual(b.asks[0][0], '/browser/save-login/preview?tab=1');
  const box = b.root.get('.nb-panel');
  assert.strictEqual(box.seen, 'Giữ đăng nhập Naota cất cookie trang này vào Phiên đăng nhập, có mã hoá như các lần đăng nhập khác. AI sẽ dùng phiên đó để đọc trang và thao tác giúp bạn. Lưu ý: trình duyệt chỉ giữ phiên trong RAM. Chưa lưu mà trình duyệt tắt là phiên đó mất. '
    + 'gom.vn gom.vn/a Cập nhật cho “Quầy 1” gom.vn Cập nhật cho “<b>Quầy 2</b>” gom.vn, lua.vn Lưu ra một đăng nhập mới Chẳng hạn bạn có thêm một tài khoản nữa trên trang này '
    + 'Lưu luôn các trang khác 1 Bạn để Naota thay mặt bạn trong tài khoản này và làm việc thật sự. Mọi rủi ro bạn tự gánh. Lưu lại');
  const radios = box.querySelectorAll('.nb-choice');
  assert.deepStrictEqual(radios.map((n) => n.getAttribute('aria-checked')), ['false', 'true', 'false']);
  radios[2].click();
  const name = box.get('.nb-input');
  assert.deepStrictEqual([name.value, name.maxLength, b.active === name, name.selectionEnd], ['gom.vn', 80, true, 6]);
  b.type(name, 'Tiệm gốm');
  box.press('Lưu luôn các trang khác');
  assert.match(box.seen, /lodat\.net Có 2 cookie/);
  const other = box.press('Thêm vào');
  assert.deepStrictEqual([other.getAttribute('title'), b.icons(other)], ['Gỡ', ['x']]);
  const save = box.buttons('Lưu lại')[0];
  save.click(); save.click();
  assert.deepStrictEqual([save.disabled, save.seen], [true, 'Đang lưu lại...']);
  await settle();
  const posts = () => b.asks.filter(([path]) => path === '/browser/save-login').map(([, body]) => body);
  assert.deepStrictEqual(posts(), [{ tab: 1, sites: ['gom.vn', 'lodat.net'], login_id: '', name: 'Tiệm gốm' }]);
  assert.match(b.root.get('.nb-toasts').seen, /Mất kết nối tới Naota/);
  assert.deepStrictEqual([save.disabled, save.seen], [false, 'Lưu lại']);
  assert.strictEqual(name.value, 'Tiệm gốm');
  await b.state([shop(1, { title: 'x' })]);
  assert.strictEqual(box.get('.nb-input').value, 'Tiệm gốm');
  b.replies['/browser/save-login'] = { ok: true, login: { id: 'n', name: 'Tiệm gốm' } };
  save.click();
  await settle();
  assert.strictEqual(b.root.querySelectorAll('.nb-panel').length, 0);
  b.root.get('.nb-toasts').press('Mở xem');
  assert.deepStrictEqual(b.calls, [['nav', 'logins']]);
  await b.state([tab(1)]);
  assert.ok(key.hidden);
});

test('H27 a computer that cannot lock the vault: says so and the save button is off', async () => {
  const b = await browse({ replies: { '/browser/save-login/preview': { ...preview, encryption: false, matches: [], selected: '' } } });
  b.root.get('.nb-key').click();
  await settle();
  const box = b.root.get('.nb-panel');
  assert.match(box.seen, /Cookie chưa lưu được, vì máy chủ chưa có cách mã hoá dữ liệu/);
  assert.ok(box.buttons('Lưu lại')[0].disabled);
  assert.strictEqual(box.get('.nb-input').value, 'gom.vn');
  const lost = await browse({ replies: { '/browser/save-login/preview': 'offline' } });
  lost.root.get('.nb-key').click();
  assert.match(lost.root.get('.nb-panel').seen, /Chờ chút\.\.\.$/);
  await settle();
  assert.match(lost.root.get('.nb-panel').get('.nb-risk').seen, /Mất kết nối tới Naota/); // in the frame, not in a toast
});

test('H29 the order left by the Logins page is sent once, when the browser runs; a broken one is dropped', async () => {
  const b = await browse({ closed: true, session: { 'naota.browser.open': '{"url":"https://a.vn","login_id":"q","fresh":true}' } });
  assert.deepStrictEqual(b.session.data, {});
  b.accept();
  await b.state([], { power: 'starting' });
  assert.strictEqual(b.sent('sign_in').length, 0);
  await b.state([tab(1)]);
  await b.state([tab(1), tab(2)]);
  assert.deepStrictEqual(b.sent('sign_in'), [{ type: 'sign_in', url: 'https://a.vn', login_id: 'q', fresh: true }]);
  for (const text of ['{oops', '5', '{}', 'null']) {
    const c = await browse({ session: { 'naota.browser.open': text } });
    assert.deepStrictEqual([c.sent('sign_in').length, Object.keys(c.session.data).length], [0, 0]);
  }
});

test('H31 H32 the menu: memory, tabs, turning off; opens and closes by button, outside and Escape', async () => {
  const b = await browse({ replies: { '/browser/status': { ok: true, mem_mb: 512 } } });
  b.root.press('Thêm nữa');
  assert.match(b.root.get('.nb-panel').seen, /^Cách hiện trang Bản máy tính Bản điện thoại Chép phần chữ đang chọn Mở trang Phiên đăng nhập 1\/6 tab mở Mở trang này thì trình duyệt chạy\. Nếu 10 phút.*Giới hạn là 6 tab\. Tắt trình duyệt đi$/);
  await settle();
  assert.match(b.root.get('.nb-panel').seen, /RAM bị chiếm khoảng 512 MB · tab: 1\/6/);
  const open = () => b.root.querySelectorAll('.nb-panel').length;
  b.root.press('Thêm nữa'); await settle();
  assert.strictEqual(open(), 0);
  b.root.press('Thêm nữa'); await settle();
  b.root.get('.nb-scrim').fire('pointerdown');
  assert.strictEqual(open(), 1); // the press ends on the scrim, so it cannot fall through to the page
  b.root.get('.nb-scrim').click();
  assert.strictEqual(open(), 0);
  b.root.press('Thêm nữa'); await settle();
  b.active.fire('keydown', { key: 'Escape' });
  assert.deepStrictEqual([open(), b.sent('key').length], [0, 0]);
  b.root.press('Thêm nữa'); await settle();
  b.root.press('Tắt trình duyệt đi');
  assert.deepStrictEqual(b.sent('power'), [{ type: 'power', on: false }]);
});

test('H33 6.3 files: told with a button, a dot until the panel opens, the panel hears of new ones, missing panel is told', async () => {
  const b = await browse({ narrow: true });
  await b.tell({ type: 'file', state: 'saved', name: '<i>a.csv', path: 'attachments/browser/a.csv', size: 3 });
  assert.match(b.seen, /<i>a\.csv đã tải về xong/);
  b.root.get('.nb-toasts').press('Mở ra');
  assert.deepStrictEqual(b.calls, [['file', 'attachments/browser/a.csv']]);
  const menu = b.root.buttons('Thêm nữa')[0];
  assert.ok(menu.classList.contains('nb-dot'));
  menu.click();
  await settle();
  const item = b.root.get('.nb-panel').buttons('File đã tải')[0];
  assert.ok(item.classList.contains('nb-dot'));
  item.click();
  await settle();
  assert.match(b.seen, /chưa sẵn sàng/);
  const log = [];
  let host;
  b.window.NaotaBrowserDownloads = { open: (box, given) => { host = given; log.push('open'); return { refresh: () => log.push('refresh'), close: () => log.push('close') }; } };
  b.root.get('.nb-panel').press('File đã tải');
  assert.deepStrictEqual([host.brain, host.narrow(), b.root.get('.nb-panel').classList.contains('nb-sheet')], ['shop', true, true]);
  await b.tell({ type: 'file', state: 'saved', name: 'b', path: 'b' });
  host.view('clean');
  assert.ok(b.root.get('.nb-panel').classList.contains('nb-centre'));
  host.view('list');
  host.close();
  assert.deepStrictEqual(log, ['open', 'refresh', 'close']);
  assert.ok(!menu.classList.contains('nb-dot'));
  for (const [message, words] of [[{ state: 'too_big', name: 'big', limit_mb: 200 }, /nặng hơn 200 MB/], [{ state: 'cancelled', name: 'c' }, /Đã huỷ việc tải c/], [{ state: 'failed', name: 'd', text: 'Không lưu được file tải về: ổ đĩa đầy' }, /tải về: ổ đĩa đầy/]]) {
    await b.tell({ type: 'file', ...message });
    assert.match(b.root.get('.nb-toast').seen, words);
    assert.deepStrictEqual(b.icons('.nb-toasts'), ['triangle-alert']);
  }
});

test('loi-noi 4 with a panel open, a press on another tool, a tab or the same button only closes it', async () => {
  const b = await browse(), scrim = () => b.root.children.find((n) => n.matches('.nb-scrim'));
  for (const under of ['nb-tools', 'nb-tabs', 'nb-tab', 'nb-icon', 'nb-key']) assert.ok(height('nb-scrim') > height(under), under);
  b.root.press('Thêm nữa'); await settle();
  scrim().click(); // it covers the whole page, so it gets the press
  assert.deepStrictEqual([b.root.querySelectorAll('.nb-panel, .nb-scrim').length, b.active.getAttribute('aria-label')], [0, 'Thêm nữa']);
});

test('loi-noi 3 the toast lies under panels and their shade, over the dialogs of the web page', async () => {
  const b = await browse({ narrow: true });
  b.root.press('Thêm nữa');
  await b.tell({ type: 'notice', code: 'page_failed', text: 'one' });
  assert.ok(b.root.get('.nb-toast') && b.root.get('.nb-panel') && !height('nb-shade')); // both are up; the shade is as high as the scrim
  assert.ok(['nb-dialog-shade', 'nb-toast', 'nb-scrim', 'nb-panel'].map(height).every((n, i, all) => !i || n > all[i - 1]));
});

test('loi-noi 1 2 6 7 8 sizes and selecting, as the style sheet says', () => {
  for (const rule of ['.nb-info {* margin-left: 6px;', '.nbd-meta {* gap: 8px;', '.nb .nb-dialog .nb-input {* margin-top: 16px;', '.nb-taken {* padding: 20px;', '.nb-card .nb-disc {* margin-bottom: 4px;',
    '.nb-taken .nb-card {* gap: 8px;', '.nb-stage, .nb-toasts {* user-select: none;']) assert.ok(CSS.split('\n').some((line) => rule.split('*').every((part) => line.includes(part))), rule);
  assert.ok(!/\.nb-taken \.nb-disc \{[^}]*margin/.test(CSS)); // 8 of the card and 4 of the circle make 12
});

test('loi-noi C one toast at a time, no close button, 4 seconds, 7 with something to press', async () => {
  const b = await browse();
  const shown = () => b.root.querySelectorAll('.nb-toast').map((n) => n.seen);
  await b.tell({ type: 'notice', code: 'page_failed', text: 'one' });
  await b.window.advance(3000);
  await b.tell({ type: 'refused', n: 1, code: 'tab_limit', text: 'two' });
  assert.deepStrictEqual([shown(), b.root.get('.nb-toasts').querySelectorAll('button').length], [['two'], 0]);
  await b.window.advance(3900);
  assert.deepStrictEqual(shown(), ['two']);
  await b.window.advance(100);
  assert.deepStrictEqual(shown(), []);
  await b.tell({ type: 'file', state: 'saved', name: 'a.csv', path: 'a.csv' });
  assert.deepStrictEqual([shown(), b.icons('.nb-toasts')], [['a.csv đã tải về xong Mở ra'], ['circle-check']]);
  await b.window.advance(6900);
  assert.strictEqual(shown().length, 1);
  await b.window.advance(100);
  assert.strictEqual(shown().length, 0);
});

test('loi-noi A a ring around what has the keyboard only for people who came by Tab', async () => {
  const b = await browse();
  const ring = () => b.root.classList.contains('nb-keys');
  b.root.press('Thêm nữa');
  assert.ok(b.root.get('.nb-panel').contains(b.active) && !ring());
  b.active.fire('keydown', { key: 'Tab' });
  assert.ok(ring());
  b.surface.fire('pointerdown');
  assert.ok(!ring());
  b.field.focus();
  b.field.fire('keydown', { key: 'Tab', code: 'Tab', keyCode: 9 }); // this one is for the web page
  assert.ok(!ring());
});

test('L3-5 L3-6 5 strange text stays text; what lies over the picture does not reach the page; nothing typed is stored', async () => {
  const evil = '<b onclick=x>Gốm</b>';
  const b = await browse({ tabs: [shop(1, { title: evil, site: evil, login: { id: 'x', name: evil } })] });
  assert.strictEqual(b.root.get('.nb-tab').get('.nb-name').seen, evil);
  await b.state([shop(1, { title: evil })], asking(1, 'alert', { text: evil, host: evil }));
  await b.tell({ type: 'notice', code: 'page_failed', text: evil });
  const markup = (n) => n.innerHTML + n.childNodes.map(markup).join('');
  assert.ok(!markup(b.root).includes('onclick'));
  b.clear();
  for (const spot of ['.nb-dialog', '.nb-toast', '.nb-start', '.nb-cover']) {
    const node = b.root.get(spot);
    for (const type of ['mousedown', 'wheel', 'touchstart', 'touchend']) node.fire(type, { clientX: 350, clientY: 50, button: 0, touches: [{ clientX: 350, clientY: 50 }] });
  }
  b.surface.box = { left: 0, top: 0, width: 1000, height: 700 };
  assert.deepStrictEqual(b.wire.sent.filter((m) => !['answer'].includes(m.type)), []);
  b.type(b.big, 'secret words');
  assert.deepStrictEqual([b.local.data, b.session.data], [{}, {}]);
});

test('fast: 30 states a second lose no key and rebuild nothing', async () => {
  const many = (n) => Array.from({ length: 30 }, (_, i) => shop(i + 1, { title: `T${i} ${n}` }));
  const b = await browse({ tabs: many(0) });
  b.field.focus();
  const w = writer(b), first = b.root.get('.nb-tab');
  let text = '';
  const began = Date.now();
  for (let i = 0; i < 60; i += 1) {
    b.wire.onmessage({ data: JSON.stringify({ type: 'state', power: 'on', active: 1, max_tabs: 30, idle_min: 10, dialog: null, tabs: many(i) }) });
    text += 'ă';
    w.set(text);
    await b.window.advance(33);
  }
  assert.strictEqual(w.page, text);
  assert.strictEqual(b.root.get('.nb-tab'), first);
  assert.ok(Date.now() - began < 5000);
});

test('words: both languages have the same keys and the same blanks', async () => {
  assert.deepStrictEqual(Object.keys(WORDS.vi), Object.keys(WORDS.en));
  const blanks = (text) => (text.match(/\{\w+\}/g) || []).sort().join();
  for (const key of Object.keys(WORDS.vi)) assert.strictEqual(blanks(WORDS.vi[key]), blanks(WORDS.en[key]), key);
});

runAll();
