/* M1 to M27: the cases where things happen at the wrong moment. */
'use strict';
const { assert, test, openTab, Server, createClock, createStore } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
// Opens a tab with one finished exchange, so the chat exists on the server.
async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ chào anh');
  await tab.tick(10);
  return { tab, sid, server: tab.server };
}

test('M1 a message written without network goes once, twelve keep their order', async () => {
  const tab = await openTab();
  tab.server.down();
  await tab.send('Báo giá 50 áo');
  eq([tab.users(), tab.box(), tab.notes()], [['Báo giá 50 áo'], '', ['app.ws_giu_tin']]);
  tab.server.back();
  await tab.tick(10000);
  eq([tab.messages().length, tab.users(), tab.server.contents(tab.sid())], [1, ['Báo giá 50 áo'], [tab.messages()[0].message]]);
  assert.ok(tab.messages()[0].message.endsWith('Báo giá 50 áo'));
  eq(tab.notes(), []);

  const two = await openTab();
  two.server.down();
  const list = Array.from({ length: 12 }, (_, i) => `tin ${i + 1}`);
  for (const s of list) await two.send(s);
  two.server.back();
  await two.tick(5000);
  eq(two.server.contents(two.sid()), list);
  eq(two.users(), list);
});

test('M1 after half a minute the words are back in the box, before what is there now', async () => {
  const tab = await openTab();
  tab.server.down();
  await tab.send('một');
  await tab.send('hai');
  tab.type('mai giao nhé');
  await tab.tick(29000);
  eq(tab.users(), ['một', 'hai']);
  await tab.tick(2000);
  eq([tab.box(), tab.users()], ['một\nhai\nmai giao nhé', []]);
  assert.ok(tab.notes().includes('app.ws_tra_tin'));
  tab.server.back();
  await tab.tick(10000);
  eq(tab.messages().length, 0);
});

test('M2 lost before the server had it: same id again, one question, one answer', async () => {
  const { tab, sid, server } = await talked();
  server.deaf = true;
  await tab.send('còn áo không');
  server.cut();
  server.deaf = false;
  await tab.tick(3000);
  const sent = tab.messages().filter((f) => f.message === 'còn áo không');
  eq([sent.length, sent[0].client_msg_id], [2, sent[1].client_msg_id]);
  eq(sent[0], sent[1]);
  server.answer(sid, 'còn');
  await tab.tick(10);
  eq(tab.lines(), ['chào', 'dạ chào anh', 'còn áo không', 'còn']);
  assert.equal(tab.busy(), false);
});

test('M3 the server had it, the confirmation was lost: watch on, or fetch the answer', async () => {
  for (const finished of [false, true]) {
    const { tab, sid, server } = await talked();
    server.noAck = true;
    await tab.send('giá sỉ?');
    server.down();
    server.noAck = false;
    if (finished) { server.add(sid, 'assistant', '90k'); server.running.delete(sid); }
    server.back();
    await tab.tick(3000);
    if (!finished) { assert.equal(tab.busy(), true); server.answer(sid, '90k'); await tab.tick(10); }
    eq(tab.lines(), ['chào', 'dạ chào anh', 'giá sỉ?', '90k']);
    eq([tab.busy(), tab.storage.getItem('naota.unacked.v1')], [false, null]);
  }
});

test('M4 cut in the middle, still running: the text of hello replaces ours', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('còn mấy cái');
  server.say(sid, 'Áo còn');
  await tab.tick(10);
  server.cut();
  server.running.set(sid, 'Áo còn 12 cái');
  await tab.tick(1500);
  eq(tab.answers(), ['dạ chào anh', 'Áo còn 12 cái']);
  server.say(sid, ', màu đen');
  await tab.tick(500);
  eq(tab.answers()[1], 'Áo còn 12 cái, màu đen');
  assert.equal(tab.busy(), true);
});

test('M5 cut in the middle, finished meanwhile: the whole answer, one bubble', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('còn mấy cái');
  server.say(sid, 'Áo còn');
  await tab.tick(10);
  server.cut();
  server.running.delete(sid);
  server.add(sid, 'assistant', 'Áo còn 12 cái');
  await tab.tick(1500);
  eq(tab.lines(), ['chào', 'dạ chào anh', 'còn mấy cái', 'Áo còn 12 cái']);
  assert.equal(tab.busy(), false);
  await tab.send('lấy 2');
  eq(tab.messages().pop().message, 'lấy 2');
});

test('M6 the server restarted: the half answer goes, it may answer again', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('viết bài');
  server.say(sid, 'Bài dở');
  await tab.tick(10);
  server.restart();
  await tab.tick(1500);
  eq([tab.lines(), tab.busy()], [['chào', 'dạ chào anh', 'viết bài'], false]);
  server.all({ type: 'system', session_id: sid, content: 'làm lại' });
  server.start(sid);
  server.say(sid, 'Bài');
  server.answer(sid, 'Bài đủ');
  await tab.tick(10);
  eq(tab.lines(), ['chào', 'dạ chào anh', 'viết bài', 'làm lại', 'Bài đủ']);
  const again = await tab.reload();
  await again.tick(10);
  eq(again.lines(), ['chào', 'dạ chào anh', 'viết bài', 'Bài đủ']);
});

test('M7 the server restarted while an extra message waited: it says it did not run', async () => {
  const { tab, sid, server } = await talked();
  server.steerMode = 'after';
  await tab.send('viết bài');
  await tab.send('thêm giá sỉ');
  eq(tab.steers(), ['app.steer_after']);
  server.restart();
  await tab.tick(20000);
  eq(tab.steers(), ['app.steer_dropped']);
  eq(server.contents(sid).filter((c) => c === 'thêm giá sỉ').length, 1);
  assert.equal(server.got.filter((f) => f.action === 'steer').length, 1);
});

test('M8 an extra message: its states, and what is being written moves below it', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('viết bài');
  server.say(sid, 'Đang viết');
  await tab.tick(10);
  await tab.send('thêm giá sỉ');
  eq(tab.steers(), ['app.steer_live']);
  eq(tab.lines().slice(-2), ['Đang viết', 'thêm giá sỉ']);
  server.news('steer_read', sid);
  await tab.tick(10);
  eq(tab.steers(), ['app.steer_read']);
  eq(tab.lines().slice(-2), ['thêm giá sỉ', 'Đang viết']);
  assert.ok(tab.area.lastElementChild.classList.contains('tin-activity'));
  server.answer(sid, 'Xong cả hai');
  await tab.tick(10);
  eq(tab.lines().slice(-3), ['viết bài', 'thêm giá sỉ', 'Xong cả hai']);
});

test('M9 sent just as the turn ended: becomes a turn of its own, answer below it', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('viết bài');
  server.running.delete(sid);
  server.add(sid, 'assistant', 'Bài đây');
  await tab.send('thêm giá sỉ');
  eq(tab.steers(), ['app.steer_after']);
  server.all({ type: 'response', session_id: sid, content: 'Bài đây' });
  server.end(sid);
  server.news('steer_turn', sid);
  server.start(sid);
  server.answer(sid, 'Giá sỉ 90k');
  await tab.tick(5000);
  eq(tab.steers(), ['app.steer_turn']);
  const got = tab.lines();
  eq([got.filter((x) => x === 'thêm giá sỉ').length, got[got.length - 1]], [1, 'Giá sỉ 90k']);
});

test('M10 an extra message into a dead line: looked up, sent again when missing, never twice', async () => {
  for (const stored of [false, true]) {
    const { tab, sid, server } = await talked();
    await tab.send('viết bài');
    if (stored) server.noAck = true; else server.die();
    await tab.send('ok');
    await tab.send('ok');
    server.noAck = false;
    await tab.tick(20000);
    eq(server.contents(sid).filter((c) => c === 'ok').length, 2, `stored ${stored}`);
    eq(tab.users().filter((c) => c === 'ok').length, 2);
    assert.equal(tab.storage.getItem('naota.outbox.v1'), null);
  }
});

test('M11 another chat meanwhile: the old message goes again into the old chat', async () => {
  const { tab, sid, server } = await talked();
  server.seed('b', 4);
  server.deaf = true;
  await tab.send('gửi vào A');
  await tab.win.NaotaSessions.open('b');
  server.deaf = false;
  server.cut();
  await tab.tick(2000);
  assert.equal(server.contents(sid).pop(), 'gửi vào A');
  eq([tab.sid(), server.contents('b').length, tab.users().includes('gửi vào A')], ['b', 4, false]);
  server.answer(sid, 'đã nhận');
  await tab.tick(10);
  await tab.win.NaotaSessions.open(sid);
  eq(tab.lines().slice(-2), ['gửi vào A', 'đã nhận']);
});

test('M12 leaving while a message is held: straight back to the box', async () => {
  const leave = {
    open: (t) => t.win.NaotaSessions.open('b'), new: (t) => t.win.NaotaSessions.new(),
    brain: (t) => t.app.brainChanged('khac'), call: (t) => t.app.voice.callStarts(),
  };
  for (const [name, go] of Object.entries(leave)) {
    const { tab, sid, server } = await talked();
    server.seed('b', 2);
    server.down();
    await tab.send('đang giữ');
    go(tab);
    await tab.tick(0);
    assert.equal(tab.box(), 'đang giữ', name);
    server.back();
    await tab.tick(20000);
    eq([tab.messages().length, server.contents(sid).length], [1, 2], name);
  }
});

test('M13 reload before the confirmation: shown once, sent again with the same id', async () => {
  const { tab, sid, server } = await talked();
  server.deaf = true;
  await tab.send('chưa tới');
  server.deaf = false;
  const again = await tab.reload();
  await again.tick(1000);
  const sent = server.got.filter((f) => f.message === 'chưa tới');
  eq([sent.length, sent[0].client_msg_id], [2, sent[1].client_msg_id]);
  eq([again.sid(), again.users()], [sid, ['chào', 'chưa tới']]);
  assert.equal(server.contents(sid).filter((c) => c === 'chưa tới').length, 1);
});

test('M14 reload while holding: still held and goes by itself, or back to the box', async () => {
  const tab = await openTab();
  tab.server.down();
  await tab.send('giữ giúp');
  const again = await tab.reload();
  await again.tick(3000);
  eq([again.users(), again.box()], [['giữ giúp'], '']);
  tab.server.back();
  await again.tick(4000);
  eq(tab.server.contents(again.sid()), ['giữ giúp']);

  const late = await openTab();
  late.server.down();
  await late.send('quá lâu');
  const after = await late.reload();
  await after.tick(31000);
  eq([after.box(), after.users()], ['quá lâu', []]);
  const third = await after.reload(); // the box itself survives as well
  eq(third.box(), 'quá lâu');
});

test('M15 reload in the middle of a turn', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('viết bài');
  server.say(sid, 'Phần đầu');
  await tab.tick(10);
  const again = await tab.reload();
  await again.tick(100);
  eq(again.lines().slice(-2), ['viết bài', 'Phần đầu']);
  server.say(sid, ' và sau');
  server.answer(sid, 'Phần đầu và sau');
  await again.tick(500);
  eq(again.lines(), ['chào', 'dạ chào anh', 'viết bài', 'Phần đầu và sau']);
});

function slowUpload() {
  const jobs = [];
  const upload = { send: (o) => new Promise((done) => jobs.push({ ...o, done: (more) => done({ answered: true, status: 200, body: { ok: true, staged: `/tam/${o.name}`, name: o.name, kind: 'image', size: 5, url: `/upload/raw?name=${o.name}`, sources: 'S', attachments: 'A', ...more } }) })) };
  return { jobs, upload };
}
const picture = (name) => ({ name, type: 'image/png', size: 5 });

test('M16 send while a picture is still going up', async () => {
  const s = slowUpload();
  const { tab, server } = await talked({ hosts: { upload: s.upload } });
  tab.win.NaotaAttach.upload(picture('ao.png'));
  await tab.send('đọc giúp');
  tab.enter();
  tab.type('đọc giúp nhé');
  eq([tab.messages().length, tab.box()], [1, 'đọc giúp nhé']);
  eq(tab.notes(), ['app.att_wait_send']);
  s.jobs[0].done();
  await tab.tick(10);
  const last = tab.messages().pop();
  assert.ok(last.message.includes('- /tam/ao.png\n') && last.message.endsWith('đọc giúp nhé'));
  eq([tab.messages().length, tab.box(), tab.users().pop()], [2, '', 'đọc giúp nhé']);

  // Another chat meanwhile: nothing goes, everything stays.
  server.answer(tab.sid(), 'ok');
  server.seed('b', 2);
  tab.win.NaotaAttach.upload(picture('hai.png'));
  await tab.send('ảnh hai');
  await tab.win.NaotaSessions.open('b');
  s.jobs[1].done();
  await tab.tick(10);
  eq([tab.messages().length, tab.box()], [2, 'ảnh hai']);
  assert.ok(tab.$('attachBar').textContent.includes('hai.png'));
});

test('M16 waiting for a picture when the network drops, and when the page reloads', async () => {
  const s = slowUpload();
  const { tab, sid, server } = await talked({ hosts: { upload: s.upload } });
  tab.win.NaotaAttach.upload(picture('ao.png'));
  await tab.send('đọc giúp');
  server.down();
  await tab.tick(100);
  assert.equal(tab.box(), 'đọc giúp');
  s.jobs[0].done();
  await tab.tick(10);
  server.back();
  await tab.tick(4000);
  assert.ok(server.contents(sid).pop().includes('/tam/ao.png'));
  server.answer(sid, 'đọc rồi');

  tab.win.NaotaAttach.upload(picture('ba.png'));
  await tab.send('còn đây');
  const again = await tab.reload();
  assert.equal(again.box(), 'còn đây');
  assert.ok(again.$('attachBar').textContent.includes('chat.files_lost_on_reload'));
});

test('M17 two tabs, one chat: the other one gets the question too, in its place, once', async () => {
  const { tab, sid, server } = await talked();
  const b = await openTab({ server, clock: tab.clock, storage: tab.storage });
  eq([b.sid(), b.lines()], [sid, ['chào', 'dạ chào anh']]);
  await tab.send('từ tab A');
  server.say(sid, 'Đang');
  await tab.tick(10);
  await tab.send('thêm nữa');
  server.news('steer_read', sid);
  server.answer(sid, 'Đang trả lời A');
  await tab.tick(100);
  eq(b.lines(), ['chào', 'dạ chào anh', 'từ tab A', 'thêm nữa', 'Đang trả lời A']);
  eq(b.lines(), tab.lines());
});

test('M18 two tabs send at once: the later one gets its words back, both see the answer', async () => {
  const { tab, sid, server } = await talked();
  const b = await openTab({ server, clock: tab.clock, storage: tab.storage });
  tab.type('A hỏi');
  b.type('B hỏi');
  tab.enter();
  b.enter();
  await tab.tick(10);
  eq(b.box(), 'B hỏi');
  eq(b.users().includes('B hỏi'), false);
  assert.ok(b.answers().includes('đang bận'));
  server.say(sid, 'Trả lời ');
  await tab.tick(200);
  server.answer(sid, 'Trả lời A');
  await tab.tick(200);
  for (const t of [tab, b]) {
    assert.equal(t.answers().filter((x) => x === 'Trả lời A').length, 1);
    assert.ok(t.users().includes('A hỏi'));
    assert.equal(t.busy(), false);
  }
});

test('M19 two tabs remember unconfirmed messages: neither wipes the other', async () => {
  const { tab, sid, server } = await talked();
  const b = await openTab({ server, clock: tab.clock, storage: tab.storage });
  await b.win.NaotaSessions.new();
  server.deaf = true;
  await tab.send('của A');
  await b.send('của B');
  eq(JSON.parse(tab.storage.getItem('naota.unacked.v1')).map((x) => x.msg), ['của A', 'của B']);
  const c = await openTab({ server, clock: tab.clock, storage: tab.storage });
  server.deaf = false;
  server.cut();
  await tab.tick(3000);
  assert.equal(server.contents(sid).filter((x) => x === 'của A').length, 1);
  assert.equal(tab.storage.getItem('naota.unacked.v1'), null);
  for (const t of [tab, b, c]) assert.equal(t.cx.sender.has(sid), false);
});

test('M19 a second tab opened while the first one sets up a new chat does not send for it', async () => {
  const tab = await openTab();
  let done;
  tab.server.routes['/coding/session/'] = () => new Promise((ok) => { done = () => ok({ body: { ok: true, folder: null } }); });
  await tab.win.NaotaPinnedFolder.pin('tet');
  await tab.send('một lần thôi');
  const b = await openTab({ server: tab.server, clock: tab.clock, storage: tab.storage });
  assert.equal(tab.messages().length, 0);
  done();
  await tab.tick(20000);
  eq([tab.messages().length, b.users(), tab.users()], [1, ['một lần thôi'], ['một lần thôi']]);
});

test('M20 signed out while open: the sign-in screen, and the message still goes afterwards', async () => {
  const { tab, sid, server } = await talked();
  server.up = false;
  server.cut();
  server.auth = { auth_required: true, authed: false };
  await tab.tick(8000);
  eq(tab.called('login'), [['login', true]]);
  eq(tab.notes(), ['app.ws_login_lost']);
  assert.equal(server.asked('/auth/status').length, 1);
  await tab.send('chờ đăng nhập');
  server.up = true;
  server.auth = { auth_required: true, authed: true };
  const again = await tab.reload();
  await again.tick(1000);
  assert.ok(server.contents(sid).includes('chờ đăng nhập'));

  // Never signed in on this page: the plain sign-in screen, nothing about expiry.
  const clock = createClock(1.8e12);
  const fresh = new Server(clock);
  Object.assign(fresh, { up: false, auth: { auth_required: true, authed: false } });
  const first = await openTab({ server: fresh, clock });
  await first.tick(8000);
  eq([first.called('login'), first.notes()], [[['login', false]], []]);
});

test('M20 a 401 elsewhere is checked at once through naota:unauthorized', async () => {
  const { tab, server } = await talked();
  server.auth = { auth_required: true, authed: false };
  tab.win.dispatchEvent(new tab.win.CustomEvent('naota:unauthorized'));
  await tab.tick(0);
  eq(tab.called('login'), [['login', true]]);
});

test('M21 stop, send again, the old goodbye arrives late: the new turn lives', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('câu cũ');
  server.say(sid, 'nửa chừng');
  await tab.tick(10);
  server.lateGoodbye = true;
  tab.$('stopBtn').click();
  assert.equal(tab.busy(), true, 'a click right after send is the second half of a double click');
  await tab.tick(600);
  tab.$('stopBtn').click();
  eq([tab.busy(), tab.answers().pop()], [false, 'nửa chừng']);
  assert.ok(server.got.some((f) => f.action === 'stop') && server.asked('/stop').length === 1);
  await tab.tick(0);
  await tab.send('câu mới');
  await tab.tick(500);
  server.all({ type: 'turn_done', session_id: sid });
  assert.equal(tab.busy(), true);
  server.say(sid, 'trả lời mới');
  server.answer(sid, 'trả lời mới');
  await tab.tick(10);
  eq([tab.busy(), tab.answers().pop()], [false, 'trả lời mới']);
});

test('M21 a goodbye taken for the old one by mistake is corrected by asking again', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('cũ');
  await tab.tick(600);
  server.lateGoodbye = true;
  tab.$('stopBtn').click(); // the old goodbye never comes
  await tab.tick(0);
  await tab.send('mới');
  server.say(sid, 'chỉ có chữ');
  server.add(sid, 'assistant', 'chỉ có chữ');
  server.end(sid);
  assert.equal(tab.busy(), true);
  await tab.tick(11000);
  eq([tab.busy(), tab.answers().pop()], [false, 'chỉ có chữ']);
});

test('M22 stop, cut, back, send: the goodbye of the new turn counts', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('cũ');
  await tab.tick(600);
  server.lateGoodbye = true;
  tab.$('stopBtn').click();
  server.cut();
  await tab.tick(2000);
  await tab.send('mới');
  server.say(sid, 'chữ');
  server.end(sid);
  await tab.tick(10);
  assert.equal(tab.busy(), false);
});

test('M23 a plan, a goal, a run or only a file, held without network, goes whole', async () => {
  const { tab, sid, server } = await talked();
  server.down();
  tab.win.NaotaSend('làm web', { prefix: '[CHẾ ĐỘ KẾ HOẠCH: nghĩ trước]\n\n' });
  tab.win.NaotaSend('chạy đi', { wfRun: true });
  tab.win.NaotaSend('bán 10 áo', { prefix: '[MỤC TIÊU: đạt]\n\n', goal: true });
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md', size: 3, kind: 'file' });
  tab.enter();
  await tab.tick(5);
  server.back();
  await tab.tick(4000);
  for (let i = 0; i < 3; i += 1) { server.answer(sid, `xong ${i}`); await tab.tick(4000); }
  const seen = server.chats.get(sid).messages.filter((m) => m.role === 'user').map((m) => m.content);
  eq(seen.slice(1, 4), ['[CHẾ ĐỘ KẾ HOẠCH: nghĩ trước]\n\nlàm web', 'chạy đi', '[MỤC TIÊU: đạt]\n\nbán 10 áo']);
  assert.ok(seen[4].endsWith('\n\n\u{1F4CE} D:/nao/a.md')); // it met a running turn, so it went along with it
  eq(tab.messages().map((f) => f.wf_run), [false, false, true, false]);
  eq(tab.users(), ['chào', 'làm web', 'chạy đi', 'bán 10 áo', ' a.md']);
});

test('M24 the server refuses: words back, one error, not again', async () => {
  const { tab, server } = await talked();
  server.refuse = true;
  await tab.send('không nhận');
  eq([tab.box(), tab.users(), tab.busy()], ['không nhận', ['chào'], false]);
  eq(tab.answers(), ['dạ chào anh', 'đang bận']);
  assert.ok(tab.all('.ic-warn').length === 1);
  await tab.tick(60000);
  assert.equal(tab.messages().length, 2);
});

test('M25 two presses at once are one message, two equal messages are two', async () => {
  const { tab, sid, server } = await talked();
  tab.type('một lần');
  tab.enter();
  tab.$('sendBtn').click();
  tab.enter({ repeat: true });
  await tab.tick(0);
  assert.equal(server.contents(sid).filter((c) => c === 'một lần').length, 1);
  server.answer(sid, 'ok');
  await tab.tick(0);
  tab.win.NaotaSend('Tuần này');
  tab.win.NaotaSend('Tuần này');
  await tab.tick(0);
  assert.equal(server.contents(sid).filter((c) => c === 'Tuần này').length, 1);
});

test('M26 the browser refuses to store: everything without a reload still works', async () => {
  const storage = createStore();
  storage.broken = true;
  const { tab, sid, server } = await talked({ storage });
  server.down();
  await tab.send('giữ');
  server.back();
  await tab.tick(4000);
  server.answer(sid, 'nhận');
  await tab.tick(10);
  eq(tab.lines(), ['chào', 'dạ chào anh', 'giữ', 'nhận']);
  server.deaf = true;
  await tab.send('mất');
  server.deaf = false;
  await tab.tick(20000);
  assert.equal(server.contents(sid).filter((c) => c === 'mất').length, 1);
});

test('M27 a broken listener does not stop the chat', async () => {
  const boom = () => { throw new Error('hỏng'); };
  const { tab, sid, server } = await talked({
    hosts: { misc: { mascot: boom, refreshBell: boom, bell: boom }, goal: { turnDone: boom, sent: boom, active: boom }, steps: { take: boom } },
    before(win) { win.NaotaChatSide = { refresh: boom }; },
  });
  await tab.send('hỏi');
  server.all({ type: 'inbox', session_id: sid });
  server.all({ type: 'tool_call', session_id: sid, tool: 'x' });
  server.answer(sid, 'đáp');
  await tab.tick(10);
  eq([tab.answers().pop(), tab.busy()], ['đáp', false]);
  assert.ok(tab.win.errors.length > 0);
});
