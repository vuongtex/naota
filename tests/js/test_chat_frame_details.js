/* loi-noi.md, round one, chat side: every request has its case, named by its code. */
'use strict';
const { assert, test, openTab, Event, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const base = load('chat-base.js');
const blocks = load('chat-blocks.js');
const ASK = '<!-- NAOTA_ASK: {"question":"Kỳ nào?"} -->';

async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(1000);
  return { tab, sid, server: tab.server, f: (type, more) => tab.server.all({ type, session_id: sid, ...more }) };
}
const act = (tab) => tab.all('.act-text')[0];
const last = (tab, sel) => tab.all(sel).pop();
const icons = (el) => el.querySelectorAll('svg').map((x) => `${x.getAttribute('data-ic')} ${x.getAttribute('class')}`.trim());
const classes = (el) => el.children.map((x) => x.className);
const picture = (name, type = 'image/png') => ({ name, type, size: 5 });
const pending = () => { const jobs = []; return { jobs, upload: { send: (o) => new Promise((done) => { jobs.push({ ...o, done }); }) } }; };
const stored = (name) => ({ ok: true, staged: `/tam/${name}`, name, kind: 'image', size: 2 * 1048576, url: '/x' });

// ---- A ---------------------------------------------------------------------------------
test('N1 an old skill block closes right behind its last path', () => {
  const p = blocks.parse('[File đính kèm (đường dẫn), Sources="S", Attachments="A":\n- D:/tam/anh.png\n- D:/tam/gia.xlsx]\n\nlàm giúp');
  eq([p.files.map((x) => x.name), p.files[1].staged, p.files[1].sources, p.words], [['anh.png', 'gia.xlsx'], 'D:/tam/gia.xlsx', 'S', 'làm giúp']);
});

test('N3 steer_turn without ids: the held extra message became a turn and stays above every later answer', async () => {
  for (const ahead of [false, true]) {
    const { tab, sid, server, f } = await talked();
    server.steerMode = 'after';
    await tab.send('hỏi'); await tab.send('thêm nữa');
    eq(tab.steers(), ['app.steer_after']);
    server.answer(sid, 'đáp');
    if (ahead) f('steer_turn', { ids: [], client_ids: [] });
    server.start(sid);
    if (!ahead) f('steer_turn', { ids: [] });
    server.say(sid, 'đáp thêm');
    await tab.tick(10);
    // The server stored the extra message before the first answer, and its order wins.
    eq([tab.steers(), tab.lines().slice(-4)], [['app.steer_turn'], ['hỏi', 'thêm nữa', 'đáp', 'đáp thêm']]);
    server.answer(sid, 'đáp thêm');
    await tab.send('mới');
    server.answer(sid, 'đáp mới');
    await tab.tick(10);
    eq(tab.lines().slice(-6), ['hỏi', 'thêm nữa', 'đáp', 'đáp thêm', 'mới', 'đáp mới']);
  }
});

test('N3 a long message this page still holds is not part of that turn; lost news do not keep a message waiting', async () => {
  const { tab, server, f } = await talked();
  server.steerMode = 'after';
  await tab.send('hỏi');
  await tab.send('dài '.repeat(3000));
  f('steer_turn', { ids: [] });
  eq(tab.steers(), ['app.steer_after']);
  const two = await talked();
  two.server.steerMode = 'after';
  for (const words of ['hỏi', 'thêm']) { await two.tab.send(words); await two.tab.tick(5); }
  two.server.answer(two.sid, 'đáp');
  two.server.start(two.sid);
  two.server.answer(two.sid, 'đáp thêm');
  await two.tab.tick(10);
  eq([two.tab.steers(), two.tab.lines().slice(-2)], [['app.steer_turn'], ['đáp', 'đáp thêm']]);
});

test('N4 two ways to write one brain: no label, the same chat again, also after a reload', async () => {
  eq(['path:D:\\Shop\\', 'd:/shop', 'brain'].map(base.brainKey), ['d:/shop', 'd:/shop', 'brain']);
  let now = 'D:/shop';
  const asked = [];
  const tab = await openTab({ hosts: { brain: { current: () => now, has: (v) => { asked.push(v); return true; }, nameOf: (v) => { asked.push(v); return ''; }, select: (v) => asked.push(v) } } });
  tab.server.seed('a', 2);
  tab.server.chats.get('a').brain = 'path:D:\\shop';
  await tab.win.NaotaSessions.open('a');
  assert.equal(tab.all('.nt-brain-note').length, 0);
  const swap = async (t, dir, value) => { now = dir; t.app.brainChanged(value); await t.tick(10); return t.sid(); };
  eq([await swap(tab, 'brain', 'brain'), await swap(tab, 'D:/shop', 'path:D:/shop')], [null, 'a']);
  now = 'brain'; // the list of brains is not there yet
  const again = await tab.reload();
  await again.tick(10);
  assert.equal(again.all('.nt-brain-note').length, 1);
  again.all('.nt-brain-note-btn')[0].click();
  assert.ok(asked.length && asked.every((v) => /^(brain$|path:)/.test(v)));
  eq([await swap(again, 'brain', 'brain'), await swap(again, 'D:/shop', 'path:D:/shop')], [null, 'a']);
  // A chat that began here has no chooser value yet.
  await again.win.NaotaSessions.new();
  await again.send('chat mới');
  const sid = again.sid();
  await swap(again, 'brain', 'brain');
  assert.equal(await swap(again, 'D:/shop', 'path:D:/shop'), sid);
});

test('N5 N7 brain() is the chosen brain; blank() tells the voice part', async () => {
  const told = [];
  const tab = await openTab({ hosts: { brain: { current: () => 'D:/chon' }, voice: { chatChanged: (sid) => told.push(sid) } } });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  assert.equal(tab.win.NaotaSessions.brain(), 'D:/chon');
  tab.win.NaotaSessions.blank();
  eq(told, ['a', null]);
});

test('N6 every connection announces changed chats once', async () => {
  const { tab, server } = await talked();
  const count = () => tab.events.filter((e) => e[0] === 'sessions-changed' && e[1].reason === '').length;
  const fresh = await openTab();
  eq(fresh.events.filter((e) => e[0] === 'sessions-changed').map((e) => e[1]), [{ reason: '' }]);
  await tab.send('hỏi');
  const n = count();
  server.restart(); // a turn is lost as well: still one
  await tab.tick(1500);
  assert.equal(count(), n + 1);
});

test('N8 N26 any 2xx means received; sizes from 1 MB keep one decimal; pictures without a name', async () => {
  const u = pending();
  const tab = await openTab({ hosts: { upload: u.upload } });
  const bar = tab.$('attachBar');
  const under = () => bar.querySelectorAll('.the-phu').map((x) => x.textContent);
  ['a', 'b', 'c'].forEach((n) => tab.win.NaotaAttach.upload(picture(`${n}.png`)));
  await tab.tick(0);
  u.jobs[0].done({ answered: true, status: 299, body: stored('a.png') });
  u.jobs[1].done({ answered: true, status: 201, body: { ok: false, error: 'đầy' } });
  u.jobs[2].done({ answered: true, status: 300, body: stored('c.png') });
  await tab.tick(0);
  eq(under(), ['2.0 MB', 'app.err_low: đầy', 'app.att_server_err 300']);
  eq([1048576, 1.26 * 1048576].map(tab.cx.env.sizeText), ['1.0 MB', '1.3 MB']);
  const data = { files: [picture('', 'image/jpeg')], types: ['Files'], getData: () => '' };
  tab.$('chatInput').dispatchEvent(new Event('paste', { bubbles: true, clipboardData: data }));
  tab.area.dispatchEvent(new Event('drop', { bubbles: true, dataTransfer: data }));
  await tab.tick(0);
  eq(u.jobs.slice(3).map((j) => j.name), ['paste.png', 'anh-keo-tha.png']);
});

// ---- B ---------------------------------------------------------------------------------
test('N9 N15 the ask row lives in the bubble: once, still there when the words are drawn again or opened', async () => {
  const calls = [];
  const finals = [];
  let spoken = false;
  const draw = (ask, { live, el }) => {
    calls.push(live);
    const row = el.ownerDocument.createElement('div');
    row.className = 'hang-nut';
    el.querySelector('.bubble').appendChild(row);
    return null;
  };
  const { tab, sid, server, f } = await talked({ hosts: { asks: { draw }, voice: { final: (o) => { finals.push([o.el && o.el.isConnected, o.el && o.el.querySelectorAll('.bubble').length]); return spoken; } } } });
  await tab.send('hỏi');
  f('response', { content: `Kỳ nào? ${ASK}` }); // no word was streamed
  const el = last(tab, '.msg-naota');
  const row = el.querySelector('.hang-nut');
  assert.equal(el.querySelector('.bubble').lastElementChild, row);
  spoken = true;
  f('response', { content: `Kỳ nào ạ? ${ASK}`, replace: true });
  eq([el.querySelectorAll('.hang-nut').length, el.querySelector('.hang-nut') === row], [1, true]);
  spoken = false;
  f('response', { content: `Kỳ nào? ${ASK}`, replace: true });
  eq([el.querySelectorAll('.hang-nut').length, el.querySelector('.bubble').textContent, calls], [1, 'Kỳ nào?', [true]]);
  eq(finals.slice(-3), [[true, 1], [true, 1], [true, 1]]);
  f('response', { content: ASK, replace: true });
  assert.equal(el.querySelector('.bubble').hidden, false, 'buttons alone still show');
  server.end(sid);
  server.add('b', 'user', 'x');
  server.add('b', 'assistant', `Chọn đi ${ASK}`);
  await tab.win.NaotaSessions.open('b');
  eq([last(tab, '.msg-naota').querySelectorAll('.bubble .hang-nut').length, calls.pop()], [1, true]);
});

test('N10 goal.sent: the caller\'s own options, once, and never for an extra message', async () => {
  const sent = [];
  const { tab, sid, server } = await talked({ hosts: { goal: { sent: (...a) => sent.push(a) } } });
  eq(sent.pop(), [sid, 'chào', {}]);
  const opts = { goal: true, prefix: '[MỤC TIÊU: x]\n\n' };
  tab.win.NaotaSend('bán 10 áo', opts);
  eq(sent, [[sid, 'bán 10 áo', opts]]);
  await tab.send('thêm');
  assert.equal(sent.length, 1);
  tab.win.NaotaSend('chạy đi', { wfRun: true }); // waits for a turn of its own
  assert.equal(sent.length, 1);
  server.answer(sid, 'xong');
  await tab.tick(5000);
  eq(sent.slice(1), [[sid, 'chạy đi', { wfRun: true }]]);
  server.answer(sid, 'xong');
  server.deaf = true;
  await tab.send('mất xác nhận');
  server.deaf = false;
  await tab.tick(20000); // sent again on a new line
  eq([sent.length, server.contents(sid).pop()], [3, 'mất xác nhận']);
});

test('N11 goal.roundEnded: once for every real answer, with or without a closing line', async () => {
  const ends = [];
  const { tab, sid, server, f } = await talked({ hosts: { goal: { splitEnd: (s) => ({ text: s.replace(/ XONG$/, ''), end: / XONG$/.test(s) ? 'xong' : null }), roundEnded: (...a) => ends.push(a) } } });
  eq(ends, [[sid, null, false]]);
  const turn = async (...answers) => { ends.length = 0; await tab.send('hỏi'); answers.forEach((a) => f('response', a)); server.end(sid); return ends.map((e) => e.slice(1)); };
  eq(await turn({ content: `Kỳ nào? ${ASK}` }, { content: 'sửa XONG', replace: true }), [[null, true]]);
  eq(await turn({ content: 'bán đủ XONG' }), [['xong', false]]);
  eq(await turn({ content: '' }), []); // "no content" is not an answer
  ends.length = 0;
  await tab.send('dừng nhé');
  server.say(sid, 'dở');
  server.lateGoodbye = true;
  tab.cx.stop();
  eq(ends, []);
});

test('N12 reactions.attach: every message of both sides, also without an id; nothing else', async () => {
  const seen = [];
  const { tab, sid, server, f } = await talked({ hosts: { reactions: { attach: (el, rec) => seen.push([rec.role, rec.text, el.className.includes('msg'), rec.mid]) } } });
  eq(seen, [['user', 'chào', true, undefined], ['naota', 'dạ', true, undefined]]);
  seen.length = 0;
  tab.win.NaotaChatApi.note('trả lời lệnh'); tab.win.NaotaNoteFlash('báo');
  tab.app.voice.addError('lỗi');
  tab.app.voice.addUser('nháp', { draft: true, keep: true });
  f('error', { content: 'hỏng' });
  server.end(sid);
  eq(seen, []);
});

test('N13 suggest.redraw: when words change without a key, after the box has its height', async () => {
  const heights = [];
  let pick = false;
  let tab = null;
  tab = await openTab({ hosts: { suggest: { redraw: () => heights.push(tab && tab.$('chatInput').style.height), key: () => { if (pick) tab.$('chatInput').value = 'gợi ý'; return pick; } } } });
  const box = tab.$('chatInput');
  box._value = 'gõ phím';
  box.dispatchEvent(new Event('input', { bubbles: true }));
  await tab.tick(0);
  eq(heights, []);
  box.scrollHeight = 64;
  box.value = 'đọc cho máy gõ';
  await tab.tick(0);
  eq(heights, ['64px']);
  for (const way of ['insert', 'prepend']) { tab.cx.box[way]('chữ'); await tab.tick(0); }
  assert.equal(heights.length, 3);
  pick = true;
  box.dispatchEvent(new Event('keydown', { key: 'Tab', bubbles: true }));
  await tab.tick(0);
  eq([tab.box(), heights.length], ['gợi ý', 3]);
});

test('N14 misc.tell: the reason of the server, or the plain sentence, never both; alert without it', async () => {
  const told = [];
  const { tab, sid, server, f } = await talked({ hosts: { misc: { tell: (s) => told.push(s) } } });
  f('turn_saved', { message_id: 2, content_sha: 's2' });
  const url = `/sessions/${sid}/messages/2/pin`;
  server.routes[url] = () => ({ status: 400, body: { ok: false, error: 'đầy' } });
  await tab.act('.msg-naota', 'pin');
  server.routes[url] = () => ({ status: 500, html: true, body: {} });
  await tab.act('.msg-naota', 'pin');
  server.routes[`/sessions/${sid}/rewind`] = () => ({ status: 404, body: { error: 'mất rồi' } });
  await tab.act('.tin-nguoi2', 'rewind');
  server.start(sid);
  await tab.act('.tin-nguoi2', 'rewind');
  eq([told, tab.win.alerts, tab.notes()], [['đầy', 'cact.pin_failed', 'cact.rewind_fail mất rồi', 'cact.rewind_busy'], [], []]);
  delete tab.hosts.misc.tell;
  await tab.act('.tin-nguoi2', 'rewind');
  eq(tab.win.alerts, ['cact.rewind_busy']);
});

test('N16 N22 bubbles still being written look like finished ones, buttons included', async () => {
  const { tab, sid, server } = await talked();
  const s = tab.app.voice.addStream();
  eq([s.el.className, s.el.getAttribute('data-md'), s.el.querySelector('.bubble').hidden, classes(s.el)], ['msg msg-naota', '', false, ['bubble', 'nut']]);
  s.done('xong **rồi**');
  eq([s.el.isConnected, s.el.getAttribute('data-md'), tab.app.lastAnswer() === s.el], [true, 'xong **rồi**', true]);
  assert.ok(tab.storage.getItem('naota.session.v1').includes('xong **rồi**'));
  await tab.send('hỏi');
  server.say(sid, 'Á');
  const el = last(tab, '.msg-naota');
  const row = el.querySelector('.nut').textContent;
  eq(classes(el), ['bubble', 'nut']);
  el.querySelector('[data-act="copy"]').click();
  await tab.tick(0);
  eq(tab.called('copy').pop()[1], 'Á');
  server.answer(sid, 'Áo');
  eq([last(tab, '.msg-naota') === el, classes(el), el.querySelector('.nut').textContent], [true, ['bubble', 'nut'], row]);
});

test('N17 an extra message does not cut in; sending in a call does', async () => {
  const before = [];
  const aloud = [];
  let call = false;
  const { tab, sid, server } = await talked({ hosts: { voice: { beforeSend: () => before.push(1), stream: (o) => { aloud.push(o.speak); }, inCall: () => call, liveCall: () => call, typed: () => true } } });
  await tab.send('hỏi');
  const n = [before.length, tab.called('lockAll').length];
  await tab.send('thêm');
  tab.win.NaotaSend('nút Chạy', { wfRun: true });
  server.say(sid, 'vẫn đọc');
  eq([[before.length, tab.called('lockAll').length], aloud], [n, [true]]);
  call = true;
  await tab.send('nói');
  eq([before.length, tab.called('lockAll').length], n.map((x) => x + 1));
});

test('N18 msg.showReading takes the label; the frame only turns the picture and `on`', async () => {
  const shown = [];
  let end = null;
  const { tab, sid, server } = await talked({ hosts: { voice: { speakOne: (s, done) => { end = done; }, stopOne() {} }, msg: { showReading: (b, on) => shown.push([b.getAttribute('data-act'), on]) } } });
  const b = tab.all('[data-act="speak"]')[0];
  b.click();
  eq([b.classList.contains('on'), icons(b), b.getAttribute('title')], [true, ['square'], null]);
  end();
  eq([b.classList.contains('on'), icons(b), shown], [false, ['volume-2'], [['speak', true], ['speak', false]]]);
  // Reading an answer that ends meanwhile: its new button knows.
  await tab.send('hỏi');
  server.say(sid, 'dài');
  last(tab, '[data-act="speak"]').click();
  server.answer(sid, 'dài hơn');
  assert.ok(last(tab, '[data-act="speak"]').classList.contains('on'));
});

// ---- C, the chat ------------------------------------------------------------------------
test('N19 N20 the page\'s own news are activity lines: picture, words, clock from second 3', async () => {
  const { tab, server } = await talked();
  server.down();
  await tab.tick(2500);
  const line = last(tab, '.tin-activity');
  eq([classes(line.children[0]), icons(act(tab)), act(tab).textContent], [['hd-chams', 'act-text', 'hd-gio'], ['triangle-alert ic-warn'], ' app.ws_mat_ket_noi']);
  assert.equal(line.querySelector('.hd-gio').textContent, '');
  await tab.tick(3000);
  assert.equal(line.querySelector('.hd-gio').textContent, '3s');
  await tab.send('giữ giúp');
  eq(tab.notes(), ['app.ws_giu_tin']);
  await tab.tick(31000);
  eq([tab.notes(), tab.box(), tab.all('.tin-ghichu').length], [['app.ws_tra_tin'], 'giữ giúp', 0]);
  server.back(); await tab.tick(4000);
  eq(tab.notes(), ['app.ws_tra_tin']); // stays when the line is back
  server.down(); await tab.tick(3000);
  eq(tab.notes(), ['app.ws_mat_ket_noi']); // a newer line ends it for good
  server.back(); await tab.tick(4000);
  eq(tab.notes(), []);
});

test('N19 "it is back in the box" ends with sending or another chat; waiting for a file has no picture', async () => {
  const u = pending();
  const { tab, server } = await talked({ hosts: { upload: u.upload } });
  const giveBack = async () => { server.down(); await tab.send('trả lại'); await tab.tick(31000); server.back(); await tab.tick(4000); return tab.notes(); };
  eq(await giveBack(), ['app.ws_tra_tin']);
  tab.enter();
  await tab.tick(0);
  eq([tab.notes(), tab.busy()], [[], true]);
  server.answer(tab.sid(), 'dạ');
  eq(await giveBack(), ['app.ws_tra_tin']);
  await tab.win.NaotaSessions.new();
  eq(tab.notes(), []);
  tab.win.NaotaAttach.upload(picture('a.png'));
  tab.enter();
  await tab.tick(0);
  eq([tab.notes(), icons(act(tab)), tab.$('attachBar').querySelectorAll('.dinh-ghi').length], [['app.att_wait_send'], [], 0]);
  u.jobs[0].done({ answered: true, status: 200, body: stored('a.png') });
  await tab.tick(0);
  eq([tab.notes(), tab.busy()], [[], true]);
});

test('N20 N21 pictures stand inside the words; thinking says what it thinks; reroute says where to', async () => {
  let now = 'nghĩ về giá';
  const { tab, f } = await talked({ hosts: { steps: { current: () => now } } });
  await tab.send('hỏi');
  f('thinking', {});
  eq([icons(act(tab)), act(tab).textContent, act(tab).children[0].tagName], [['brain'], ' nghĩ về giá', 'SVG']);
  now = '';
  f('thinking', {});
  eq([icons(act(tab)), act(tab).textContent], [['brain'], ' app.act_thinking']);
  f('tool_result', {});
  eq(icons(act(tab)), ['check hinh-on']);
  f('reroute', { content: 'đổi sang đường khác' });
  eq([act(tab).textContent, tab.notes()], ['đổi sang đường khác', ['đổi sang đường khác']]);
});

test('N23 a system frame is an ordinary bubble that a reload forgets', async () => {
  const { tab, f } = await talked();
  f('system', { content: 'máy vừa **khởi động**' });
  const el = last(tab, '.msg-naota');
  eq([el.className, classes(el)], ['msg msg-naota', ['bubble', 'nut']]);
  eq((await tab.reload()).answers(), ['dạ']);
});

test('N24 N27 touch uses acts-on; copied shows a tick, a space, the word', async () => {
  const tab = await openTab({ media: (q) => q.includes('hover') });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  const [a, b] = tab.all('.msg');
  a.querySelector('.bubble').click();
  b.querySelector('.bubble').click();
  eq([a.classList.contains('acts-on'), b.classList.contains('acts-on')], [false, true]);
  const button = b.querySelector('[data-act="copy"]');
  button.click();
  await tab.tick(0);
  eq([icons(button), button.textContent, button.childNodes.length], [['check hinh-on'], ' app.copied', 3]);
});

test('N25 the card of the open note: picture, words, pen, remove; first the full path', async () => {
  const tab = await openTab();
  tab.win.NaotaPin.set({ abs: 'D:/nao/kho/a.md', rel: 'kho/a.md', name: 'a.md' });
  const card = tab.$('attachBar').children[0];
  eq([classes(card), card.getAttribute('title').split('\n')[0]], [['the-hinh', 'the-tin2', 'the-sua', 'the-x'], 'D:/nao/kho/a.md']);
});

// ---- D ---------------------------------------------------------------------------------
test('N34 the chosen numbers still follow from their sums', () => {
  const { N } = base;
  const { pace } = load('chat-turns.js');
  const RTT = 300;
  const OPEN = 5 * RTT; // name, TCP, TLS, /ws, hello
  const LOST = 3000; // two lost packets in a row: 1 + 2 seconds
  const up = (ms) => Math.ceil(ms / 1000) * 1000;
  eq([N.NOTICE, N.RETRY, N.ANSWER], [N.RETRY_FIRST + OPEN, 2 * OPEN, up(10000 + LOST + OPEN)]);
  assert.ok(N.AWAY > LOST + RTT);
  eq([N.IDLE, N.AWAY], [Math.floor((60000 - 2 * N.ANSWER - LOST - OPEN) / 1000) * 1000, 5000]);
  eq([N.MIC, N.AFTER, N.BIND, N.AUTH_GAP], [up(LOST + RTT), up(LOST + RTT), N.ANSWER, 10 * N.RETRY]);
  eq([N.OPEN_SLOW, N.FRESH], [up(5000 + RTT + 1600), N.OPEN_SLOW + 1000]);
  eq([N.TAIL, N.OLDER], [Math.ceil((3 * 900) / 70 / 2) * 2, Math.ceil((4 * 900) / 70 / 2) * 2]);
  eq([N.DRAW, Math.round(pace(N, 20000)), pace(N, 1e6)], [Math.ceil((4 * 1000) / 60), 400, N.DRAW_MAX]);
});
