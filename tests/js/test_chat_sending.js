/* khung-chat-gui-tin: the line, sending, extra messages, stop, buttons, blocks, names. */
'use strict';
const { assert, test, openTab, Server, createClock, createStore, Event, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const blocks = load('chat-blocks.js');
const { decide } = load('chat-composer.js');
const { arrived } = load('chat-outbox.js');
const CLIP = '\u{1F4CE}';

async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(1000);
  return { tab, sid, server: tab.server };
}
const pressed = (tab, name) => tab.win.dispatchEvent(Object.assign(new Event(name), { persisted: name === 'pageshow' }));
function away(tab, ms) {
  tab.win.document.visibilityState = 'hidden';
  tab.win.document.dispatchEvent(new Event('visibilitychange'));
  tab.clock.jump(ms);
  tab.win.document.visibilityState = 'visible';
  tab.win.document.dispatchEvent(new Event('visibilitychange'));
}

// ---- section 2: the line ------------------------------------------------------------
test('2 one line at /ws; wss on https; never two, even with two reasons to reconnect', async () => {
  const tab = await openTab();
  eq(tab.server.socks[0].url, 'ws://may:7790/ws');
  tab.server.cut();
  pressed(tab, 'online');
  pressed(tab, 'pageshow');
  await tab.tick(5000);
  assert.equal(tab.server.open().length, 1);
  const s = await openTab({ before(win) { win.location.protocol = 'https:'; } });
  assert.ok(s.server.socks[0].url.startsWith('wss://'));
});

test('2 a short cut shows nothing, a longer one shows the line at 2.5 seconds, and it goes away', async () => {
  const { tab, server } = await talked();
  server.cut();
  await tab.tick(3000);
  eq(tab.notes(), []);
  server.down();
  await tab.tick(2400);
  eq(tab.notes(), []);
  await tab.tick(200);
  eq(tab.notes(), ['app.ws_mat_ket_noi']);
  assert.ok(tab.all('.tin-activity .act-text .ic-warn').length);
  server.back();
  await tab.tick(4000);
  eq(tab.notes(), []);
});

test('2 the activity line comes back after the "no connection" line', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('hỏi');
  server.up = false;
  server.cut();
  await tab.tick(3000);
  eq([tab.busy(), tab.notes().length], [false, 1]);
  server.up = true;
  await tab.tick(4000);
  eq([tab.busy(), tab.notes().length], [true, 0]);
  assert.ok(tab.cx.turns.isRunning(sid));
});

test('2 a line that died silently is replaced within a minute; ten silent seconds are fine', async () => {
  const { tab, server } = await talked();
  const n = server.socks.length;
  await tab.tick(120000);
  assert.equal(server.socks.length, n);
  assert.ok(server.got.filter((f) => f.action === 'ping').length >= 3);
  server.die();
  await tab.tick(60000);
  eq([server.socks.length > n, tab.cx.link.ready()], [true, true]);
  const { socks } = server;
  await tab.send('hỏi');
  const before = socks.length;
  await tab.tick(10000); // the server is busy and says nothing
  assert.equal(socks.length, before);
  // The dropped line is reported once, with its reason.
  const report = server.asked('/diag/ws-drops').pop().body;
  eq([report.drops[0].code, typeof report.down_s, typeof report.drops[0].at, report.ua], ['ping', 'number', 'number', 'test']);
});

test('2 a half-open line is given up; only the last ten drops are reported, codes are text', async () => {
  const tab = await openTab();
  tab.server.hang = true;
  tab.server.cut();
  await tab.tick(20000);
  assert.ok(tab.server.socks.length >= 3);
  tab.server.hang = false;
  tab.server.up = false;
  await tab.tick(80000);
  tab.server.up = true;
  await tab.tick(5000);
  const { drops } = tab.server.asked('/diag/ws-drops').pop().body;
  assert.equal(drops.length, 10);
  assert.ok(drops.every((d) => ['1006', 'connect_timeout', 'resume', 'ping'].includes(d.code)));
});

test('2 back to the app: seconds do nothing, longer checks, a running turn means a new line', async () => {
  const { tab, sid, server } = await talked();
  const socks = () => server.socks.length;
  const n = socks();
  const asked = server.asked('/sessions/').length;
  away(tab, 3000);
  await tab.tick(10);
  eq([socks(), server.asked('/sessions/').length], [n, asked]);
  server.add(sid, 'assistant', 'tin mới lúc ngủ');
  const pings = server.got.filter((f) => f.action === 'ping').length;
  away(tab, 9000);
  await tab.tick(10);
  eq([socks(), tab.answers().pop(), server.got.filter((f) => f.action === 'ping').length], [n, 'tin mới lúc ngủ', pings + 1]);
  await tab.send('hỏi');
  away(tab, 9000);
  await tab.tick(10);
  assert.equal(socks(), n + 1);
  assert.equal(tab.busy(), true);
  // The same answer again changes nothing on screen.
  server.answer(sid, 'đáp');
  await tab.tick(10);
  pressed(tab, 'pageshow');
  await tab.tick(10);
  const moves = tab.win.document.moves;
  pressed(tab, 'pageshow');
  await tab.tick(10);
  assert.equal(tab.win.document.moves, moves);
});

test('2 a second hello tells the other pages; the first hello compares the last message', async () => {
  const { tab, sid, server } = await talked();
  eq(tab.events.filter((e) => e[0] === 'team-event'), []);
  server.cut();
  await tab.tick(2000);
  eq(tab.events.filter((e) => e[0] === 'team-event')[0][1], { type: 'team_resync' });
  eq(tab.events.filter((e) => e[0] === 'conversations-changed')[0][1], { ids: [], all: true });
  eq(tab.called('resume.hello').length, 2);
  server.add(sid, 'assistant', 'vừa xong khi app tắt');
  const again = await tab.reload();
  await again.tick(10);
  eq(again.answers().pop(), 'vừa xong khi app tắt');
});

test('8 broken frames are ignored and the line lives', async () => {
  const { tab, sid, server } = await talked();
  server.socks.slice(-1)[0].onmessage({ data: 'không phải json' });
  server.all({ type: 'stream' });
  server.all({ session_id: sid });
  server.all({ type: 'la_hoac', session_id: sid });
  eq([tab.busy(), tab.cx.link.ready()], [false, true]);
});

// ---- section 3: sending ----------------------------------------------------------------
test('8 the frame of a message has exactly the agreed fields', async () => {
  const { tab, sid } = await talked();
  await tab.send('giá?');
  const f = tab.messages().pop();
  eq(Object.keys(f).sort(), ['brain', 'client_msg_id', 'message', 'origin_chat', 'session_id', 'voice', 'voice_input', 'wf_run']);
  eq([f.message, f.brain, f.session_id, f.voice, f.voice_input, f.wf_run, f.origin_chat], ['giá?', 'brain', sid, false, false, false, '']);
  assert.ok(f.client_msg_id.length <= 64);
  assert.match(sid, /^[a-z0-9]{32}$/);
});

test('3 thirty minutes: one second before it still goes by itself, after it returns to the box', async () => {
  for (const [ms, goes] of [[30 * 60000 - 3000, true], [30 * 60000 + 1000, false]]) {
    const { tab, sid, server } = await talked();
    server.deaf = true;
    await tab.send('để lâu');
    server.deaf = false;
    tab.clock.jump(ms);
    const again = await tab.reload();
    await again.tick(500);
    eq([server.contents(sid).includes('để lâu'), again.box()], [goes, goes ? '' : 'để lâu']);
    assert.equal(again.users().includes('để lâu'), goes);
    if (!goes) assert.ok(again.notes().includes('app.ws_tra_tin'));
  }
});

test('3 an old message that did arrive is not handed back as well', async () => {
  const { tab, sid, server } = await talked();
  server.noAck = true;
  await tab.send('tới rồi');
  server.noAck = false;
  server.answer(sid, 'đáp');
  tab.clock.jump(31 * 60000);
  const again = await tab.reload();
  await again.tick(500);
  eq([again.box(), again.lines().slice(-2)], ['', ['tới rồi', 'đáp']]);
});

test('3 three lines without a confirmation: back to the box, saying so', async () => {
  const { tab, server } = await talked();
  server.deaf = true;
  await tab.send('không ai nghe');
  await tab.tick(80000);
  const tries = server.got.filter((f) => f.message === 'không ai nghe').length;
  eq([tries, tab.box(), tab.users()], [3, 'không ai nghe', ['chào']]);
  assert.ok(tab.notes().includes('app.ws_tin_loi'));
});

test('3 a message to give back to a chat that is not open waits there, quietly', async () => {
  const { tab, sid, server } = await talked();
  server.seed('b', 2);
  server.deaf = true;
  await tab.send('của chat A');
  await tab.win.NaotaSessions.open('b');
  await tab.tick(90000);
  const socks = server.socks.length;
  await tab.tick(120000);
  eq([tab.box(), server.socks.length], ['', socks]);
  assert.equal(JSON.parse(tab.storage.getItem('naota.unacked.v1'))[0].parked, true);
  await tab.win.NaotaSessions.open(sid);
  eq([tab.box(), tab.users()], ['của chat A', ['chào']]);
  assert.ok(tab.notes().includes('app.ws_tra_tin'));
  assert.equal(tab.storage.getItem('naota.unacked.v1'), null);
});

test('8 unconfirmed messages written by earlier versions are read, broken ones are nothing', async () => {
  const clock = createClock(1.8e12);
  const server = new Server(clock);
  server.seed('cu', 2);
  const storage = createStore();
  const payload = (message, id) => ({ message, brain: 'brain', session_id: 'cu', voice: false, client_msg_id: id });
  const block = `${blocks.filesBlock([{ staged: '/tam/ao.png' }])}xem giúp`;
  storage.setItem('naota.unacked.v1', JSON.stringify([
    { id: 'a1', sid: 'cu', msg: 'cũ một', atts: [], payload: payload('cũ một', 'a1'), at: clock.now() - 5000, sentAt: clock.now() - 5000 },
    { id: 'a2', sid: 'cu', msg: 'xem giúp', atts: [{ name: 'ao.png', kind: 'image', url: '/upload/raw?name=ao.png' }], payload: payload(block, 'a2'), at: clock.now() - 40 * 60000, sentAt: 1, tries: 2, parked: true },
    { id: 7 }, 'rác',
  ]));
  const tab = await openTab({ server, clock, storage });
  await tab.tick(100);
  assert.ok(server.contents('cu').includes('cũ một'));
  server.answer('cu', 'ừ');
  await tab.win.NaotaSessions.open('cu');
  eq(tab.box(), 'xem giúp');
  eq(tab.cx.tray.files().map((f) => [f.name, f.staged]), [['ao.png', '/tam/ao.png']]);
  storage.setItem('naota.unacked.v1', '{hỏng');
  const again = await tab.reload();
  assert.equal(again.cx.sender.has('cu'), false);
});

test('3 a new chat: choices are attached first, folder before repository; a failure does not stop it', async () => {
  const order = [];
  let folderDone;
  const step = (name, out) => (sid) => { order.push([name, sid.length]); return out; };
  const tab = await openTab({ hosts: { bind: { project: step('project', Promise.reject(new Error('x'))), model: step('model'), repo: step('repo', null), sent: () => order.push('sent') } } });
  tab.server.routes['/coding/session/'] = (f) => (f.method === 'POST' ? new Promise((ok) => { folderDone = () => ok({ body: { ok: true, folder: { name: 'tet', path: 'D:/nao/tet', exists: true }, in_brain: true, extra_folders: [] } }); }) : { body: { folder: null } });
  await tab.win.NaotaPinnedFolder.pin('du-an/tet');
  await tab.send('liệt kê file');
  eq([order.map((x) => x[0]), tab.messages().length, tab.busy()], [['project', 'model'], 0, true]);
  folderDone();
  await tab.tick(0);
  eq([order.map((x) => x[0] === 's' ? x : x[0]), tab.messages().length], [['project', 'model', 'repo', 'sent'], 1]);
  eq(tab.server.http.find((f) => f.method === 'POST').body, { path: 'du-an/tet', brain: 'brain' });
});

test('3 the line drops while the folder is being attached: back to the box, bubble gone, choice kept', async () => {
  const tab = await openTab();
  tab.server.routes['/coding/session/'] = () => new Promise(() => {});
  await tab.win.NaotaPinnedFolder.pin('du-an/tet');
  await tab.send('liệt kê');
  tab.server.down();
  await tab.tick(10);
  eq([tab.box(), tab.users(), tab.busy(), tab.sid()], ['liệt kê', [], false, null]);
  assert.ok(tab.notes().includes('app.ws_mat_ket_noi'));
  assert.equal(tab.win.NaotaPinnedFolder.current().name, 'tet');
});

test('3 a failed file is not sent silently; an empty message does nothing', async () => {
  const { tab } = await talked({ hosts: { upload: { send: async () => ({ answered: false, failure: 'offline' }) } } });
  tab.enter();
  tab.win.NaotaAttach.upload({ name: 'gia.xlsx', type: '', size: 9 });
  await tab.send('đọc');
  eq([tab.messages().length, tab.box()], [1, 'đọc']);
  assert.ok(tab.$('attachBar').textContent.includes('app.att_failed_send'));
});

test('3 a quote is joined to a plain message and leaves the tray; not to a command or a goal round', async () => {
  const { tab, server, sid } = await talked();
  tab.cx.tray.setQuote({ text: 'áo 120k' });
  tab.win.NaotaSend('vòng 2', { goal: true });
  await tab.tick(0);
  assert.equal(tab.messages().pop().message, 'vòng 2');
  server.answer(sid, 'x');
  await tab.send('/viet bài mới');
  assert.equal(tab.messages().pop().message, '[SKILL: viet]\n\nbài mới');
  server.answer(sid, 'y');
  assert.ok(tab.cx.tray.quote());
  await tab.send('đắt vậy');
  eq([tab.messages().pop().message, tab.cx.tray.quote()], ['> áo 120k\n\nđắt vậy', null]);
  assert.ok(tab.called('lockAll').length >= 3);
});

test('3 words, files and quote come back together', async () => {
  const { tab, server } = await talked();
  tab.cx.tray.setQuote({ text: 'áo 120k' });
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md' });
  server.refuse = true;
  await tab.send('đắt vậy');
  eq([tab.box(), tab.cx.tray.quote().text, tab.cx.tray.files()[0].staged], ['đắt vậy', 'áo 120k', 'D:/nao/a.md']);
});

test('3 slash commands: each kind does its own thing', async () => {
  const { tab } = await talked();
  await tab.send('/viet một bài');
  eq([tab.messages().pop().message, tab.users().pop()], ['[SKILL: viet]\n\nmột bài', '/viet một bài']);
  await tab.send('/stop');
  eq([tab.busy(), tab.box()], [false, '']);
  await tab.send('/help me');
  eq([tab.called('cmd')[0], tab.box(), tab.messages().length], [['cmd', 'help', 'me'], '', 2]);
  await tab.send('/new');
  eq([tab.sid(), tab.lines()], [null, []]);
});

test('3 a partner: opens the page once, sends with the first chat as origin, only the first message', async () => {
  let ready;
  let ok = true;
  const opened = [];
  const { tab, sid } = await talked({ hosts: { team: { ready: () => ok, open: (o) => { opened.push(o); return new Promise((done) => { ready = done; }); } } } });
  tab.type('/agent-an viết bài');
  tab.enter();
  tab.enter();
  eq([opened, tab.box()], [[{ kind: 'partner', slug: 'an' }], '/agent-an viết bài']);
  tab.win.NaotaSessions.blank();
  ready(true);
  await tab.tick(10);
  const f = tab.messages().pop();
  eq([f.message, f.origin_chat, f.session_id !== sid, tab.box()], ['viết bài', sid, true, '']);
  tab.server.answer(f.session_id, 'xong');
  await tab.send('nữa');
  assert.equal(tab.messages().pop().origin_chat, '');
  ok = false;
  tab.server.answer(f.session_id, 'xong');
  await tab.send('chưa sẵn sàng');
  assert.equal(tab.box(), 'chưa sẵn sàng');
});

test('3 an unknown command reloads the list once; one message; words typed meanwhile stay', async () => {
  let done;
  let loads = 0;
  const { tab, server, sid } = await talked({ hosts: { commands: { looksUnknown: (s) => s.startsWith('/la'), reload: () => { loads += 1; return new Promise((ok) => { done = ok; }); } } } });
  tab.type('/la gì đó');
  tab.enter();
  tab.enter();
  tab.type('/la gì đó và thêm');
  done();
  await tab.tick(0);
  eq([loads, tab.messages().pop().message, tab.box()], [1, '/la gì đó', 'và thêm']);
  server.answer(sid, 'x');
  tab.win.NaotaSessions.open('khac', null, { empty: true });
  tab.type('/la hai');
  tab.enter();
  tab.win.NaotaSessions.open(sid);
  await tab.tick(0);
  done();
  await tab.tick(0);
  eq([tab.messages().length, tab.box()], [2, '/la hai']);
});

test('14.4 words from a button go alone; the box keeps its draft; files go with the next message', async () => {
  const { tab } = await talked();
  tab.type('à mà');
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md' });
  tab.win.NaotaSend('Tuần này');
  await tab.tick(0);
  assert.ok(tab.messages().pop().message.endsWith('Tuần này') && tab.messages().pop().message.includes('- D:/nao/a.md'));
  eq([tab.box(), tab.cx.tray.count()], ['à mà', 0]);
});

test('3 sending folds the big brain map on a phone', async () => {
  let clicks = 0;
  const { tab } = await talked({ media: () => true });
  tab.$('brainMaxBtn').addEventListener('click', () => { clicks += 1; });
  tab.win.document.body.classList.add('brain-max');
  tab.win.NaotaSend('xem');
  assert.equal(clicks, 1);
});

// ---- section 4: extra messages ------------------------------------------------------------
test('4 a goal is running: the extra message carries goal and both sides are told', async () => {
  const told = [];
  const { tab, sid } = await talked({ hosts: { goal: { active: () => true, merged: () => told.push('merged'), steerRead: () => told.push('read') } } });
  await tab.send('chạy');
  await tab.send('nhớ giá sỉ');
  const f = tab.server.got.filter((x) => x.action === 'steer')[0];
  eq(Object.keys(f).sort(), ['action', 'client_id', 'goal', 'message', 'session_id']);
  eq([f.goal, f.client_id.length <= 40, tab.steers()], [true, true, ['app.steer_goal']]);
  tab.server.news('steer_read', sid);
  eq(told, ['merged', 'read']);
});

test('4 extra messages wait for the first one to be confirmed; files go as clip lines', async () => {
  const tab = await openTab();
  tab.server.noAck = true;
  await tab.send('mở chat');
  await tab.send('thêm một');
  assert.equal(tab.server.got.filter((f) => f.action === 'steer').length, 0);
  tab.server.noAck = false;
  tab.server.all({ type: 'chat_ack', session_id: tab.sid(), client_msg_id: tab.messages()[0].client_msg_id, dup: false, running: true, rejected: false });
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md' });
  await tab.send('xem ảnh này');
  eq(tab.server.got.filter((f) => f.action === 'steer').map((f) => f.message), ['thêm một', `xem ảnh này\n\n${CLIP} D:/nao/a.md`]);
});

test('4 8000 characters go as an extra message, 8001 wait and go whole after the turn', async () => {
  for (const n of [8000, 8001]) {
    const { tab, sid, server } = await talked();
    await tab.send('mở');
    await tab.send('x'.repeat(n));
    const extra = server.got.filter((f) => f.action === 'steer').length;
    eq([extra, tab.steers()], n === 8000 ? [1, ['app.steer_live']] : [0, ['app.steer_after']]);
    server.answer(sid, 'xong');
    await tab.tick(5000);
    if (n > 8000) eq([server.contents(sid).pop().length, tab.busy(), tab.steers()], [n, true, []]);
  }
});

test('4 status frames never make a finished chat look busy', async () => {
  const { tab, sid, server } = await talked();
  for (const type of ['steer_ack', 'steer_read', 'steer_dropped']) server.all({ type, session_id: sid, ids: [1], client_ids: ['z'], client_id: 'z', mode: 'live' });
  await tab.tick(10);
  eq([tab.busy(), tab.win.NaotaRunning.has(sid)], [false, false]);
});

test('4 in a call: said and typed words wait for the turn and the loudspeaker, then go as one', async () => {
  const v = { call: true, speaker: false };
  const { tab, sid, server } = await talked({ hosts: { voice: { inCall: () => v.call, speakerBusy: () => v.speaker } } });
  await tab.send('mở');
  assert.equal(tab.messages().pop().voice, true);
  tab.app.voice.send('thêm hai áo', { mic: true });
  await tab.send('màu đen');
  assert.equal(tab.all('.tin-nhap-giong').length, 1);
  assert.equal(tab.win.NaotaChatApi.lastUserText(), 'mở');
  v.speaker = true;
  server.answer(sid, 'dạ');
  await tab.tick(100);
  assert.equal(tab.messages().length, 2);
  v.speaker = false;
  tab.app.voice.quiet();
  await tab.tick(0);
  const f = tab.messages().pop();
  assert.ok(f.message.endsWith('thêm hai áo\nmàu đen') && f.message.includes('kênh=giọng'));
  eq([f.voice, f.voice_input, f.voice_turn_id, tab.all('.tin-nhap-giong').length], [true, true, '3', 0]);
  // Hanging up: typed words return, heard words are dropped.
  tab.app.voice.send('nghe thôi', { mic: true });
  await tab.send('gõ dở');
  v.call = false;
  tab.app.voice.dropQueue();
  eq([tab.box(), tab.all('.tin-nhap-giong').length], ['gõ dở', 0]);
});

test('4 microphone outside a call: stops the old turn, waits for its end, sends once', async () => {
  for (const goodbye of [true, false]) {
    const { tab, sid, server } = await talked();
    await tab.send('cũ');
    server.lateGoodbye = true;
    tab.app.voice.send('câu nói', { mic: true });
    await tab.tick(100);
    eq([tab.busy(), tab.messages().length], [false, 2]);
    if (goodbye) server.all({ type: 'turn_done', session_id: sid });
    await tab.tick(goodbye ? 10 : 4000);
    eq([tab.messages().length, tab.messages().pop().voice_input], [3, true]);
    await tab.tick(9000);
    assert.equal(tab.messages().length, 3);
  }
});

test('11 a live call takes typed words; refused ones go the usual way; its own frames carry no id', async () => {
  let take = false;
  const typed = [];
  const { tab } = await talked({ hosts: { voice: { inCall: () => true, liveCall: () => true, typed: (...a) => { typed.push(a); return take; } } } });
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md' });
  take = true;
  await tab.send('gõ trong cuộc gọi');
  eq([typed[1][1], typed[1][2], tab.messages().length, tab.users().pop()], ['gõ trong cuộc gọi', ['a.md'], 1, 'gõ trong cuộc gọi a.md']);
  take = false;
  await tab.send('tự gửi');
  assert.equal(tab.messages().length, 2);
  tab.server.answer(tab.sid(), 'x');
  tab.app.voice.send('từ mic', { mic: true, utterance_id: 'u1' });
  const f = tab.messages().pop();
  eq([f.utterance_id, f.client_msg_id, f.voice_input], ['u1', undefined, true]);
});

// ---- section 5: stop ----------------------------------------------------------------------------
test('5 stop: other chats go on; a message never sent comes back; an unconfirmed one is looked up', async () => {
  const { tab, sid, server } = await talked();
  server.seed('b', 2);
  server.start('b');
  server.deaf = true;
  await tab.send('chưa tới');
  await tab.tick(600);
  tab.$('stopBtn').click();
  eq([tab.busy(), tab.win.NaotaRunning.has('b')], [false, true]);
  server.deaf = false;
  await tab.tick(20000);
  eq([server.contents(sid).includes('chưa tới'), tab.box(), tab.users()], [false, 'chưa tới', ['chào']]);
  server.down();
  await tab.send('đang giữ');
  tab.cx.stop();
  assert.equal(tab.box(), 'đang giữ');
});

// ---- section 6: the buttons ------------------------------------------------------------------------
test('6 which buttons, for every row of the table', () => {
  const s = (running, speaking, call, content) => { const d = decide({ running, speaking, call, content }); return [['send', 'stop', 'voice', 'dict'].filter((k) => d[k]).join(' '), d.title]; };
  eq(s(false, false, false, false), ['voice dict', 'bar.send']);
  eq(s(false, false, false, true), ['send dict', 'bar.send']);
  eq(s(true, false, false, false)[0], 'stop dict');
  eq(s(false, true, false, false)[0], 'stop dict');
  eq(s(true, false, false, true), ['send dict', 'app.steer_send']);
  eq(s(false, true, false, true), ['send dict', 'bar.send']);
  eq(s(false, false, true, false)[0], 'voice');
  eq(s(true, false, true, true)[0], 'stop voice');
});

test('6 the buttons follow the box however its words got there; lock; busy; typing', async () => {
  const { tab, sid, server } = await talked();
  assert.equal(tab.shown(), 'voice dict');
  tab.$('chatInput').value = 'đặt thẳng';
  await tab.tick(0);
  eq([tab.shown(), tab.$('sendBtn').getAttribute('title')], ['send dict', 'bar.send']);
  tab.$('sendBtn').setAttribute('data-ws-lock', '1');
  tab.win.NaotaSyncActiveUI();
  assert.equal(tab.$('sendBtn').disabled, true);
  tab.enter();
  assert.equal(tab.messages().length, 1);
  tab.$('sendBtn').removeAttribute('data-ws-lock');
  tab.type('đặt');
  tab.type('đặt t');
  assert.equal(server.got.filter((f) => f.action === 'typing').length, 1);
  tab.enter();
  await tab.tick(0);
  eq([tab.shown(), tab.area.classList.contains('busy')], ['stop dict', true]);
  tab.type('thêm');
  eq([tab.shown(), tab.$('sendBtn').getAttribute('title')], ['send dict', 'app.steer_send']);
  await tab.tick(20000);
  tab.type('thêm n');
  assert.equal(server.got.filter((f) => f.action === 'typing').length, 1);
  server.answer(sid, 'x');
  await tab.tick(0);
  assert.equal(tab.area.classList.contains('busy'), false);
});

test('6 the box grows to 40% of the window, or 200px beside the map; Enter rules', async () => {
  const tab = await openTab();
  const box = tab.$('chatInput');
  box.scrollHeight = 900;
  tab.type('dài');
  eq([box.style.height, box.style.overflowY], ['200px', 'auto']);
  tab.win.document.body.classList.add('on-chat');
  tab.win.innerHeight = 700;
  tab.win.dispatchEvent(new Event('resize'));
  assert.equal(box.style.height, '280px');
  box.scrollHeight = 60;
  tab.type('ngắn');
  eq([box.style.height, box.style.overflowY], ['60px', 'hidden']);
  tab.enter({ shiftKey: true });
  tab.enter({ isComposing: true });
  assert.equal(tab.messages().length, 0);
  assert.equal(tab.enter().defaultPrevented, true);
  await tab.tick(0);
  eq([tab.messages().length, box.style.height], [1, '']);
  const phone = await openTab({ media: (q) => q.includes('pointer') });
  phone.type('xuống dòng');
  phone.enter();
  assert.equal(phone.messages().length, 0);
});

// ---- section 7: what goes with the words -----------------------------------------------------------------
test('7 14.1 blocks in order: open file, screen, files, words', async () => {
  const tab = await openTab({ hosts: { page: { current: () => 'tasks' } } });
  tab.win.NaotaPin.set({ abs: 'D:/nao/kho/a.md', rel: 'kho/a.md', name: 'a.md' });
  tab.cx.tray.restore([{ name: 'gia.xlsx', kind: 'file', staged: 'D:/tam/gia.xlsx', sources: '', attachments: '' }, { name: 'b', kind: 'file', staged: 'D:/tam/b', sources: 'S', attachments: 'A' }]);
  tab.win.NaotaSend('đọc giúp');
  await tab.tick(0);
  const parts = tab.messages()[0].message.split(']\n\n');
  assert.ok(parts[0].startsWith('[FILE ĐANG MỞ trong trình sửa của Naota: D:/nao/kho/a.md\n'));
  assert.equal(parts[1], '[NGỮ CẢNH GIAO DIỆN: trang=tasks');
  assert.ok(parts[2].startsWith('[File đính kèm để ĐỌC (đường dẫn):\n- D:/tam/gia.xlsx\n- D:/tam/b\n'));
  assert.ok(parts[2].includes('Sources="S"') && parts[2].includes('Attachments="A"'));
  eq([parts[3], parts.length], ['đọc giúp', 4]);
  assert.ok(parts.slice(0, 3).every((p) => !p.includes(']')));
  eq([tab.users(), tab.all('.tep2-nhan').map((x) => x.textContent)], [['đọc giúp gia.xlsx b'], [' gia.xlsx', ' b']]);
});

test('7 the screen block: only what there is, cleaned, cut at 600 and 240', () => {
  const b = blocks.screenBlock;
  eq([b({}), b({ page: 'home' }), b({ page: 'chat', voice: false })], ['', '', '']);
  eq(b({ page: 'tasks', selection: 'a [b]\n c', interruptedAt: 'dạ', voice: true }), '[NGỮ CẢNH GIAO DIỆN: trang=tasks; chọn="a b c"; ngắt_lời="dạ"; kênh=giọng]\n\n');
  eq(b({ selection: 'x'.repeat(600) }).includes('…'), false);
  assert.ok(b({ selection: 'x'.repeat(601) }).includes(`${'x'.repeat(600)}…`));
  assert.ok(b({ interruptedAt: 'y'.repeat(241) }).includes(`${'y'.repeat(240)}…`));
});

test('7 marked text goes along, not the text of the box or of the owner', async () => {
  const tab = await openTab();
  const mark = (words, cls) => {
    const at = tab.win.document.createElement('p');
    at.className = cls || '';
    tab.win.getSelection = () => ({ isCollapsed: !words, anchorNode: at, toString: () => words });
    tab.win.document.dispatchEvent(new Event('selectionchange'));
  };
  mark('áo 120k');
  tab.$('chatInput').focus();
  mark('');
  eq(tab.app.voice.context(), '[NGỮ CẢNH GIAO DIỆN: chọn="áo 120k"]\n\n');
  await tab.send('sao đắt');
  assert.ok(tab.messages()[0].message.includes('chọn="áo 120k"'));
  tab.win.document.activeElement = tab.win.document.body;
  mark('lời của tôi', 'tin-nguoi2');
  eq(tab.app.voice.context(), '');
});

test('7 14.2 taking blocks off: six in a row, unknown brackets stay, an open block keeps everything', () => {
  const six = ['[FILE ĐANG MỞ trong trình sửa của Naota: a\nx]', '[NGỮ CẢNH GIAO DIỆN: trang=a]', '[File đính kèm để ĐỌC (đường dẫn):\n- /a/b.txt\nx]', '[SKILL: s\nnhiều dòng]', '[CHẾ ĐỘ KẾ HOẠCH: k]', '[MỤC TIÊU: m]'].join('\n\n');
  eq(blocks.strip(`${six}\n\nTóm tắt giúp`), 'Tóm tắt giúp');
  eq(blocks.strip('[CUSTOMER CHAT: a]\n\n[GỬI QUA NAOTA GATE: Claude. x]\n\nchào'), 'chào');
  eq(blocks.strip('[gấp] sửa giá'), '[gấp] sửa giá');
  const open = '[SKILL: không đóng\n\nlời chủ';
  eq(blocks.strip(open), open);
  eq([blocks.strip(null), blocks.strip('[SKILL: x [y] z]\n\nlời')], ['', 'lời']);
});

test('7 a skill gets the bare file block; only files gets a sentence nobody sees', async () => {
  const tab = await openTab();
  const file = { name: 'a.md', kind: 'file', staged: '/k/a.md', sources: 'S', attachments: 'A' };
  tab.cx.tray.restore([file]);
  await tab.send('/viet bài');
  eq(tab.messages()[0].message, '[File đính kèm (đường dẫn), Sources="S", Attachments="A":\n- /k/a.md\n]\n\n[SKILL: viet]\n\nbài');
  const stored = blocks.compose({ files: [file], core: blocks.AI.fileOnly });
  eq([blocks.parse(stored).words, blocks.parse(stored).said, blocks.parse(stored).files.length], ['', blocks.AI.fileOnly, 1]);
  const old = stored.replace(blocks.AI.fileOnly, 'Câu của đời trước');
  eq(blocks.parse(old).words, 'Câu của đời trước');
  blocks.knowFileOnly('Câu của đời trước');
  eq([blocks.parse(old).words, blocks.parse('Câu của đời trước').words], ['', 'Câu của đời trước']);
});

test('4 looking a message up counts equal sentences', () => {
  const on = (...said) => said.map((s, i) => ({ mid: i + 1, role: 'user', said: s }));
  eq(arrived({ seen: 1, before: 0 }, on('ok'), 'ok'), false);
  eq(arrived({ seen: 1, before: 0 }, on('ok', 'ok'), 'ok'), true);
  eq(arrived({ seen: 1, before: 1 }, on('ok', 'ok'), 'ok'), false);
  eq(arrived({ seen: 99, before: 0 }, on('ok'), 'ok'), true);
});

// ---- the names other files call ------------------------------------------------------------------------------
test('8 the names other files call', async () => {
  const { tab, sid } = await talked();
  const w = tab.win;
  eq([w.NaotaWsOpen(), w.NaotaWsSend({ action: 'resume_now', session_id: sid }), tab.server.got.pop().action], [true, true, 'resume_now']);
  eq([w.NaotaChatApi.brain(), w.NaotaChatApi.lastUserText(), w.NaotaChatApi.dangChay(sid)], ['brain', 'chào', false]);
  eq([w.NaotaChuNguoiGo('[SKILL: a]\n\nb'), w.NaotaChatApi.sach('[SKILL: a]\n\nb')], ['b', 'b']);
  eq([w.NaotaUiContext.build({}), w.NaotaUiContext.PREFIX], ['', '[NGỮ CẢNH GIAO DIỆN:']);
  w.NaotaChatApi.note('**trợ giúp**');
  const local = tab.all('.tin-lenh')[0];
  eq([local.textContent, local.querySelector('[data-act]')], ['trợ giúp', null]);
  w.NaotaNoteFlash('thoáng qua');
  eq(tab.notes(), ['thoáng qua']);
  await tab.tick(6100);
  eq(tab.notes(), []);
  const again = await tab.reload();
  eq(again.all('.tin-lenh'), []);
  assert.ok(w.NaotaRunning instanceof Set);
});
