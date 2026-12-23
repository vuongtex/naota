/* khung-chat-mo-lai: opening, older pages, reload, memory, new chat, rewind, stage. */
'use strict';
const { assert, test, openTab, Server, createClock, createStore, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const records = load('chat-records.js');
const blocks = load('chat-blocks.js');

async function withChats(o, ...chats) {
  const clock = createClock(1.8e12);
  const server = new Server(clock);
  chats.forEach(([sid, n]) => server.seed(sid, n));
  const tab = await openTab({ server, clock, ...o });
  return { tab, server, open: (sid, ...a) => tab.win.NaotaSessions.open(sid, ...a), S: tab.win.NaotaSessions };
}
const memory = (rows) => { const log = []; return { log, all: async () => rows || [], put: (id) => log.push(['put', id]), del: (id) => log.push(['del', id]), clear: async () => log.push(['clear']) }; };
const session = (tab) => JSON.parse(tab.storage.getItem('naota.session.v1'));
// What the server would send for a chat of n messages.
function answerOf(sid, n) { const s = new Server(createClock(1.8e12)); s.seed(sid, n); return { id: sid, title: 'x', messages: s.chats.get(sid).messages, has_more: false, total: n, brain: 'brain', brain_ui: 'brain' }; }

test('ex.1 L3-1 opening: the last forty, at the end, one jump, nothing slides in', async () => {
  const { tab, server, open } = await withChats({}, ['dai', 400]);
  await open('dai');
  eq([tab.lines().length, tab.lines().pop()], [40, 'đáp 400']);
  assert.ok(server.asked('/sessions/dai')[0].url.includes('limit=40&tools=0'));
  eq([tab.called('toEnd').length, tab.all('.msg:not(.msg-tinh)').length], [1, 0]);
  eq(tab.area.children[0].className, 'cu-seed');
  const ts = tab.all('.msg')[0].getAttribute('data-ts');
  assert.equal(ts, String(server.chats.get('dai').messages[360].ts));
});

test('L3-8 3 older pages down to the first message: no hole, nothing twice, no jump, once at a time', async () => {
  const { tab, server, open, S } = await withChats({}, ['dai', 230]);
  await open('dai');
  const kept = tab.all('.msg')[0];
  const ends = tab.called('toEnd').length;
  const [a, b] = [S.older(), S.older()];
  assert.equal(a, b);
  eq([tab.all('.cu-nut')[0].disabled, tab.all('.cu-nut')[0].textContent, tab.win.NaotaChatPinHost.busy()], [true, 'app.older_loading', true]);
  assert.equal(await a, true);
  eq([server.asked('/sessions/dai/messages').length, kept.isConnected, tab.called('toEnd').length], [1, true, ends]);
  // Reload, then on to the start: also over the 200 that are remembered.
  while (tab.win.NaotaChatPinHost.hasOlder()) await S.older();
  const want = server.contents('dai');
  eq(tab.lines(), want);
  eq([session(tab).convo.length, session(tab).tinCu.con, tab.all('.cu-nut').length], [200, true, 0]);
  const again = await tab.reload();
  await again.tick(10);
  eq(again.lines().length, 200);
  while (again.win.NaotaChatPinHost.hasOlder()) await again.win.NaotaSessions.older();
  eq(again.lines(), want);
  assert.equal(await again.win.NaotaSessions.older(), false);
});

test('3 scrolling near the top fetches; failure leaves the button; another chat drops the page', async () => {
  const { tab, server, open, S } = await withChats({}, ['dai', 92], ['b', 2]);
  await open('dai');
  Object.assign(tab.area, { clientHeight: 500, scrollHeight: 4000, scrollTop: 900 });
  tab.area.dispatchEvent(new tab.win.Event('scroll'));
  await tab.tick(0);
  assert.equal(tab.lines().length, 40);
  server.web = false;
  tab.area.scrollTop = 300;
  tab.area.dispatchEvent(new tab.win.Event('scroll'));
  await tab.tick(0);
  eq([tab.lines().length, tab.all('.cu-nut')[0].disabled], [40, false]);
  server.web = true;
  tab.all('.cu-nut')[0].click();
  await tab.tick(0);
  assert.equal(tab.lines().length, 92);
  const c = await withChats({}, ['dai', 100], ['b', 2]);
  await c.open('dai');
  c.server.delay = 500;
  const late = c.S.older();
  c.server.delay = 0;
  await c.open('b');
  await c.tab.tick(1000);
  eq([await late, c.tab.lines()], [false, ['hỏi 1', 'đáp 2']]);
  assert.ok(S);
});

test('3 a page shorter than the screen goes on by itself', async () => {
  const { tab, open } = await withChats({ before(win) { Object.assign(win.document.getElementById('chatArea'), { clientHeight: 900, scrollHeight: 900 }); } }, ['dai', 90]);
  await open('dai');
  await tab.tick(10);
  assert.equal(tab.lines().length, 90);
});

test('2 known chats show at once; the same answer changes nothing; a new one is added', async () => {
  const { tab, server, open } = await withChats({}, ['a', 6], ['b', 4]);
  await open('a');
  await open('b');
  server.delay = 300;
  const p = open('a');
  eq([tab.sid(), tab.lines().length], ['a', 6]);
  const { moves } = tab.win.document;
  await tab.tick(400);
  await p;
  assert.equal(tab.win.document.moves, moves);
  await open('b', null).constructor;
  server.add('a', 'assistant', 'mới');
  const m = server.chats.get('a').messages[1];
  Object.assign(m, { reaction: 'tim', pinned: true });
  const q = open('a');
  const old = tab.all('.msg')[0];
  await tab.tick(10000);
  await q;
  eq([tab.lines().pop(), old.isConnected, tab.all('[data-pinned="1"]').length], ['mới', true, 1]);
});

test('ex.3 quick presses: only the last one is drawn; the caller may withdraw', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2], ['b', 4]);
  server.routes['/sessions/a'] = () => new Promise((ok) => { server.clock.set(() => ok(server.route({}, new URL('http://x/sessions/a?limit=40'))), 900); });
  open('a');
  open('b');
  await tab.tick(2000);
  eq([tab.sid(), tab.lines().length], ['b', 4]);
  await open('a', () => false);
  assert.equal(tab.sid(), 'b');
  const opens = tab.events.filter((e) => e[0] === 'sessions-changed' && e[1].reason === 'open');
  assert.equal(opens.length, 1);
});

test('2 nothing to draw yet: the old chat stays the open one; an empty new chat asks nobody', async () => {
  const { tab, server, open, S } = await withChats({}, ['a', 2], ['b', 4]);
  await open('a');
  server.delay = 2000;
  open('b');
  await tab.send('gửi lúc chờ');
  assert.equal(tab.messages().pop().session_id, 'a');
  await tab.tick(3000);
  server.delay = 0;
  const asked = server.asked('/sessions/').length;
  await S.open('trong', null, { empty: true });
  eq([tab.lines(), S.current(), server.asked('/sessions/').length], [[], 'trong', asked]);
});

test('2 a message sent while the answer was on its way is not wiped, equal ones stay two', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2]);
  server.add('a', 'user', 'ok');
  await open('a');
  server.delay = 1000;
  const p = open('a'); // read before the next message
  await tab.tick(6000);
  await p;
  tab.cx.history.catchUp('a');
  server.deaf = true;
  await tab.send('ok');
  await tab.tick(1500);
  eq(tab.users().filter((x) => x === 'ok').length, 2);
  server.deaf = false;
  server.delay = 0;
  server.cut();
  await tab.tick(2000);
  eq([tab.users().filter((x) => x === 'ok').length, server.contents('a').filter((x) => x === 'ok').length], [2, 2]);
});

test('2 the three lines about not getting the newest version, and retry', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2], ['b', 4]);
  const notice = () => tab.all('.tin-mo-notice').map((x) => [x.children[0].textContent, x.getAttribute('role'), x.children[1].className]);
  await open('a');
  server.delay = 4900;
  open('b');
  await tab.tick(4800);
  eq(notice(), []);
  await tab.tick(200);
  eq([tab.sid(), notice()], ['b', []]);
  // Known chat, server hangs: a copy that may be stale.
  await tab.tick(9000);
  server.delay = 60000;
  open('a');
  await tab.tick(7000);
  eq([tab.sid(), notice()], ['a', [['app.open_stale', 'status', 'cu-nut']]]);
  const n = server.asked('/sessions/a').length;
  server.delay = 0;
  tab.all('.tin-mo-notice .cu-nut')[0].click();
  await tab.tick(10);
  eq([server.asked('/sessions/a').length, notice()], [n + 1, []]);
  // Unknown chat: slow, then drawn when it comes after all (L3-3).
  server.seed('c', 3);
  server.delay = 20000;
  open('c');
  await tab.tick(8000);
  eq([tab.sid(), notice()[0][0]], ['a', 'app.open_slow']);
  await tab.tick(13000);
  eq([tab.sid(), notice()], ['c', []]);
  // Broken: an HTML page instead of JSON.
  server.delay = 0;
  server.routes['/sessions/d'] = () => ({ status: 200, html: true });
  await open('d');
  eq(notice()[0][0], 'app.open_failed');
  await open('a');
  eq(notice(), []);
});

test('ex.2 without network: yesterday\'s copy from the store of the browser, and a line that says so', async () => {
  const store = memory([{ id: 'xua', sess: answerOf('xua', 6), at: 1 }]);
  const { tab, server, open } = await withChats({ hosts: { store } });
  server.down();
  await open('xua');
  eq([tab.lines().length, tab.all('.tin-mo-notice span')[0].textContent], [6, 'app.open_stale']);
  server.back();
  // The server says it is gone: the copy goes as well.
  await open('xua');
  await tab.tick(10);
  eq([store.log.some((x) => x[0] === 'del' && x[1] === 'xua'), tab.sid(), tab.all('.tin-mo-notice span')[0].textContent], [true, null, 'app.open_failed']);
});

test('L3-6 the stored copy arrives after the server: never drawn over the newer one', async () => {
  let give;
  const store = memory();
  store.all = () => new Promise((ok) => { give = ok; });
  const { tab, open } = await withChats({ hosts: { store } }, ['a', 6]);
  await open('a');
  give([{ id: 'a', sess: answerOf('a', 2), at: 1 }]);
  await tab.tick(10);
  assert.equal(tab.lines().length, 6);
  assert.ok(store.log.some((x) => x[0] === 'put' && x[1] === 'a'));
});

test('ex.4 one bad message is plain text, the rest is fine, its id is kept', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2]);
  server.add('a', 'assistant', 'BOOM lỗi <!-- NAOTA_VIEC: {"kind":"x"} -->');
  server.add('a', 'system', 'vai lạ');
  server.add('a', 'user', 'sau đó');
  await open('a');
  eq(tab.lines(), ['hỏi 1', 'đáp 2', 'BOOM lỗi', 'sau đó']);
  const plain = tab.all('.tin-plain')[0];
  eq([plain.getAttribute('data-mid'), tab.called('report').length > 0], ['3', true]);
  // Broken inside the page's own drawing: still text, still one message.
  const { tab: t2, open: open2 } = await withChats({ hosts: { msg: { isLong: () => true, foldButton: () => ({ nodeType: 0 }) } } }, ['a', 2]);
  await open2('a');
  eq(t2.lines(), ['hỏi 1', 'đáp 2']);
});

test('2 leaving and coming back within a second shows the message just sent (L3-5)', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2], ['b', 2]);
  await open('a');
  await tab.send('vừa gửi');
  await open('b');
  server.delay = 5000;
  open('a');
  await tab.tick(900);
  eq(tab.lines(), ['hỏi 1', 'đáp 2', 'vừa gửi']);
  assert.equal(tab.busy(), true);
});

test('L3-4 reading above when the newest version arrives: the page does not move', async () => {
  const { tab, server, open } = await withChats({}, ['a', 30]);
  await open('a');
  const n = tab.called('toEnd').length;
  server.add('a', 'assistant', 'câu mới');
  await tab.cx.history.catchUp('a');
  eq([tab.called('toEnd').length, tab.answers().pop()], [n, 'câu mới']);
  tab.win.NaotaSessions.hold();
  assert.equal(tab.called('release').length, 1);
});

test('5 a chat of another brain: label, and the list of brains arriving wipes nothing', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2]);
  Object.assign(server.chats.get('a'), { brain: 'D:/shop' });
  await open('a');
  assert.ok(tab.all('.nt-brain-note')[0].textContent.includes('app.brain_of_chat D:/shop'));
  const again = await tab.reload();
  again.app.brainsLoaded();
  eq([again.lines().length, again.all('.nt-brain-note').length, again.win.NaotaSessions.brain()], [2, 1, 'brain']);
});

test('4 after a reload everything is back: times, files, steps, goal rounds, ids; ask only at the end', async () => {
  const storage = createStore();
  // Written by hand as earlier versions left it.
  storage.setItem('naota.session.v1', JSON.stringify({
    sessionId: 'cu', brain: 'brain', savedAt: 5, tinCu: { sid: 'cu', brain: 'brain', ts: 999, id: 40, con: true, dangTai: true },
    convo: [
      { role: 'user', text: 'xem ảnh', atts: [{ name: 'mat.png', kind: 'image' }], ts: 0 },
      { role: 'naota', text: 'Kỳ nào?', ask: { question: 'Kỳ nào?' }, ts: 1.7e12, mid: 41 },
      { role: 'user', text: 'vòng', goalRound: { v: 2, n: 5, left: 3 }, ts: 1.7e12 },
      { role: 'naota', text: 'xong <!-- NAOTA_VIEC: {"kind":"job","title":"Đăng"} -->', buoc: { rows: ['tool_call'] }, ts: 1.7e12 + 500, mid: 43, sha: 'q', reaction: 'tim', pinned: true, ask: { question: 'Nữa không?' } },
      { role: 'la', text: 'x' }, { role: 'user' }, null,
    ],
  }));
  const drawRound = (rec) => { const el = tab0.document.createElement('div'); el.className = 'msg tin-muctieu-vong'; el.textContent = `vòng ${rec.goalRound.n}`; const b = tab0.document.createElement('b'); b.className = 'bubble'; el.appendChild(b); return el; };
  let tab0;
  const clock = createClock(1.8e12);
  const server = new Server(clock);
  server.down();
  const tab = await openTab({ storage, clock, server, hosts: { goal: { drawRound } }, before(win) { tab0 = win; } });
  eq([tab.sid(), tab.area.querySelectorAll('.msg').length], ['cu', 4]);
  eq([tab.all('.kem-mat3').length, tab.all('.msg')[0].getAttribute('data-ts'), tab.all('.msg')[1].getAttribute('data-ts')], [1, null, '1700000000']);
  eq([tab.all('.hoi').length, tab.all('.hoi.song').map((x) => x.textContent)], [2, ['Nữa không?']]);
  eq([tab.all('.khoi-buoc').length, tab.all('.the-viec').length, tab.all('.tin-muctieu-vong').length, tab.all('[data-pinned="1"]').length], [1, 1, 1, 1]);
  eq(tab.win.NaotaChatPinHost.hasOlder(), true);
  assert.equal(tab.win.NaotaChatApi.lastUserText(), 'xem ảnh');
  // Network never comes: tried again a little, then said.
  await tab.tick(9000);
  assert.ok(tab.notes().some((x) => x.includes('app.open_stale')));
  for (const bad of ['{rách', '[]', '{"convo":5}']) {
    storage.setItem('naota.session.v1', bad);
    const t = await openTab({ storage });
    eq([t.sid(), t.lines()], [null, []]);
  }
});

test('4 two answers with the same beginning are told apart; an old question without an id has no reaction (L3-7)', async () => {
  const { tab, server, open } = await withChats({}, ['a', 1]);
  const long = 'giống nhau '.repeat(50);
  await open('a');
  server.add('a', 'assistant', `${long} một`);
  await tab.cx.history.catchUp('a');
  server.chats.get('a').messages[1].content = `${long} hai`;
  const again = await tab.reload();
  await again.tick(10);
  assert.ok(again.answers()[0].endsWith('hai'));
  await again.send('chưa có mã');
  assert.equal(again.all('.tin-nguoi2').pop().getAttribute('data-mid'), null);
});

test('5 the store: 200 records, fewer when full, never another chat\'s old copy', async () => {
  const env = (limit) => { const s = createStore(limit); return { N: { KEEP: 200 }, now: () => 9, save: (k, v) => { try { s.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }, forget: (k) => s.removeItem(k), store: s }; };
  const convo = Array.from({ length: 260 }, (_, i) => ({ role: i % 2 ? 'naota' : 'user', text: `t${i}`, atts: [], ts: 1000 * i, sts: i, mid: i }));
  const chat = { sid: 's', brain: 'b', convo, older: { ts: 0, id: 0, con: false } };
  const read = (e) => JSON.parse(e.store.getItem(records.SESSION));
  let e = env();
  assert.equal(records.saveSession(e, chat), true);
  eq([read(e).convo.length, read(e).tinCu], [200, { sid: 's', brain: 'b', ts: 60, id: 60, con: true }]);
  e = env(3000);
  records.saveSession(e, chat);
  const few = read(e);
  assert.ok(few.convo.length < 100 && few.convo.length > 5);
  assert.equal(few.tinCu.id, few.convo[0].mid);
  e = env(20);
  e.store.map.set(records.SESSION, 'x');
  assert.equal(records.saveSession(e, chat), false);
  assert.equal(e.store.getItem(records.SESSION), null);
  // The oldest kept record has no id: the cursor moves with the next one that has.
  const nameless = convo.map((r, i) => (i < 63 ? { ...r, mid: undefined } : r));
  e = env();
  records.saveSession(e, { ...chat, convo: nameless });
  eq([read(e).convo[0].mid, read(e).tinCu.id], [63, 63]);
});

test('5 prefetch: one question, shared with the click right after; phones take a few, not on saver', async () => {
  const { tab, server, open, S } = await withChats({ hosts: { store: memory() } }, ['a', 2], ['b', 2], ['c', 2], ['d', 2], ['e', 2], ['g', 2], ['h', 2]);
  await S.prefetch('a');
  await S.prefetch('a');
  await open('a');
  assert.equal(server.asked('/sessions/a').length, 1);
  await tab.tick(20000);
  await open('b');
  await open('a');
  assert.equal(server.asked('/sessions/a').length, 2);
  await S.prefetchMany(['a', 'b', 'c', 'd', 'e', 'g', 'h']);
  eq(['c', 'd', 'e', 'g', 'h'].map((x) => server.asked(`/sessions/${x}`).length), [1, 1, 1, 0, 0]);
  tab.win.navigator.connection = { saveData: true };
  await S.prefetchMany(['g']);
  assert.equal(server.asked('/sessions/g').length, 0);
});

test('5 a background answer refreshes the copy at once; a hanging question is not reused', async () => {
  const { tab, server, open } = await withChats({}, ['a', 2], ['b', 2]);
  await open('a');
  await open('b');
  server.start('a');
  server.say('a', 'nền xong');
  server.answer('a', 'nền xong');
  await tab.tick(10);
  server.web = false;
  open('a');
  eq(tab.lines(), ['hỏi 1', 'đáp 2', 'nền xong']);
  server.web = true;
  let hung = 0;
  server.seed('treo', 2);
  server.routes['/sessions/treo'] = () => { hung += 1; return new Promise(() => {}); };
  open('treo');
  await tab.tick(8000);
  open('b');
  delete server.routes['/sessions/treo'];
  await open('treo');
  eq([hung, tab.sid()], [1, 'treo']);
});

test('ex.6 signing out wipes every word, an expired session does not', async () => {
  const store = memory();
  const { tab, server, open } = await withChats({ hosts: { store } }, ['a', 2]);
  await open('a');
  server.down();
  await tab.send('bí mật');
  tab.cx.box.prepend('nháp bí mật');
  await tab.app.forget();
  eq(Array.from(tab.storage.map.keys()).filter((k) => tab.storage.getItem(k).includes('bí mật') || tab.storage.getItem(k).includes('hỏi 1')), []);
  eq([store.log.pop(), tab.lines(), tab.box()], [['clear'], [], '']);
  const { tab: t2, server: s2, open: o2 } = await withChats({}, ['a', 2]);
  await o2('a');
  s2.auth = { auth_required: true, authed: false };
  t2.win.dispatchEvent(new t2.win.CustomEvent('naota:unauthorized'));
  await t2.tick(10);
  assert.ok(t2.storage.getItem('naota.session.v1').includes('hỏi 1'));
});

test('6 new chat: empty at once, draft and files stay, the old turn goes on, id only when sending', async () => {
  const hung = [];
  const { tab, server, open } = await withChats({ hosts: { voice: { inCall: () => hung.length === 0, hangUp: () => hung.push(1) } } }, ['a', 2]);
  await open('a');
  server.start('a');
  tab.type('đang soạn');
  tab.win.NaotaAttach.addBrainFile({ path: '/k/a.md', name: 'a.md' });
  tab.$('resetBtn').click();
  eq([hung.length, tab.lines(), tab.area.children.length, tab.box(), tab.cx.tray.count(), tab.sid()], [1, [], 0, 'đang soạn', 1, null]);
  eq([tab.win.NaotaRunning.has('a'), tab.win.document.activeElement.id, tab.events.pop()], [true, 'chatInput', ['sessions-changed', { reason: '' }]]);
  const n = tab.events.length;
  await open('a');
  tab.win.NaotaSessions.blank();
  eq([tab.area.children.length, tab.sid(), tab.events.length], [0, null, n + 1]);
  assert.equal(session(tab).sessionId, 'a');
});

test('6 another brain: hung up, empty, back to the chat this brain had; borrowed frames only empty', async () => {
  const on = { brain: 'brain', borrowed: false };
  const calls = [];
  const { tab, open } = await withChats({ hosts: { brain: { current: () => on.brain }, page: { borrowed: () => on.borrowed }, voice: { brainChanged: () => calls.push(1) } } }, ['a', 2], ['b', 4]);
  await open('a');
  tab.win.document.activeElement = tab.win.document.body;
  on.brain = 'shop';
  tab.app.brainChanged('shop');
  eq([calls.length, tab.lines(), tab.win.document.activeElement.id], [1, [], '']);
  on.borrowed = true;
  await open('b');
  tab.app.brainChanged('khac');
  assert.equal(tab.sid(), null);
  on.borrowed = false;
  tab.app.brainChanged('shop');
  assert.equal(tab.sid(), null, 'the borrowed session is not this brain\'s chat');
  on.brain = 'brain';
  tab.app.brainChanged('brain');
  await tab.tick(10);
  assert.equal(tab.sid(), 'a');
});

test('ex.5 L3-9 rewind: the right one of equal questions, the draft stays, busy and failure say why', async () => {
  const { tab, server, open } = await withChats({}, ['a', 0]);
  for (let i = 1; i <= 3; i += 1) { server.add('a', 'user', 'Doanh thu hôm nay?'); server.add('a', 'assistant', `đáp ${i}`); }
  await open('a');
  tab.type('gõ dở');
  const press = async (i) => { tab.all('.tin-nguoi2')[i].querySelector('[data-act="rewind"]').click(); await tab.tick(0); };
  await press(1);
  const f = server.asked('/sessions/a/rewind')[0];
  eq([f.method, f.body], ['POST', { text: 'Doanh thu hôm nay?', nth: '1' }]);
  eq([tab.lines(), tab.box()], [['Doanh thu hôm nay?', 'đáp 1'], 'Doanh thu hôm nay?\ngõ dở']);
  server.start('a');
  await press(0);
  eq([tab.win.alerts, server.asked('/sessions/a/rewind').length], [['cact.rewind_busy'], 1]);
  server.end('a');
  server.routes['/sessions/a/rewind'] = () => ({ status: 404, body: { error: 'không thấy', ly_do: 'khong_thay' } });
  await press(0);
  eq([tab.win.alerts.pop(), tab.lines().length], ['cact.rewind_fail không thấy', 2]);

  // Files, a quote, an extra message with a file: the server finds the same words.
  delete server.routes['/sessions/a/rewind'];
  const file = [{ staged: '/tam/a.pdf' }];
  for (const [stored, words] of [[`${blocks.filesBlock(file)}đọc đi`, 'đọc đi'], ['> trích\n\nsao vậy', '> trích\n\nsao vậy'], [blocks.steerMessage('thêm này', file), 'thêm này'], [blocks.filesBlock(file) + blocks.AI.fileOnly, blocks.AI.fileOnly]]) {
    server.add('a', 'user', stored);
    await tab.cx.history.catchUp('a');
    const n = server.chats.get('a').messages.length;
    await press(tab.all('.tin-nguoi2').length - 1);
    eq([server.asked('/sessions/a/rewind').pop().body.text, server.chats.get('a').messages.length], [words, n - 1]);
  }
});

test('ex.7 8 files of a stored message, both forms, both slashes, behind another block', () => {
  const p = blocks.parse('[FILE ĐANG MỞ trong trình sửa của Naota: D:/x/mo.md\nlời]\n\n[File đính kèm để ĐỌC (đường dẫn):\n- /tam/ao.PNG\n- C:\\tam\\gia ban.xlsx\nlời dặn]\n\nxem giúp');
  eq([p.words, p.files.map((f) => [f.name, f.kind, f.url])], ['xem giúp', [['ao.PNG', 'image', '/upload/raw?name=ao.PNG'], ['gia ban.xlsx', 'file', '/upload/raw?name=gia%20ban.xlsx']]]);
  const q = blocks.parse('[File đính kèm (đường dẫn), Sources="S 1", Attachments="A":\n- /tam/a.webp\n]\n\n[SKILL: x]\n\nlàm');
  eq([q.words, q.files[0].kind, q.files[0].sources, q.files[0].attachments], ['làm', 'image', 'S 1', 'A']);
  eq(blocks.parse('[File đính kèm để ĐỌC (đường dẫn):\n- /tam/a.png\nkhông đóng').files, []);
  eq(blocks.parse('- không phải file').files, []);
});

test('7 the stage: one frame, no flicker, the side drawer on narrow windows, no navigation yet', async () => {
  const went = [];
  const nav = { active: 'home', go(c) { went.push(c); nav.active = c; } };
  const { tab } = await withChats({ media: (q) => q.includes('859') });
  const st = tab.win.NaotaChatStage;
  eq([st.expand(), st.goHome(), st.toggle(), st.showSide(), st.isOpen(), st.collapse()], [false, false, false, false, false, undefined]);
  tab.win.Alpine = { store: () => nav };
  tab.type('dở');
  tab.$('troPhongNut').click();
  eq([went, tab.box(), st.expand(), went.length], [['chat'], 'dở', true, 1]);
  st.showSide();
  await tab.tick(10);
  eq([tab.$('chatPage').classList.contains('side-open'), went.length], [true, 1]);
  st.toggle();
  eq(went, ['chat', 'home']);
});

test('8 open can be replaced and put back; opening marks as read and clears the job strip', async () => {
  const jobs = [];
  const { tab, S } = await withChats({ hosts: { misc: { clearJobs: () => jobs.push('clear'), refreshJobs: () => jobs.push('fresh'), readBatch: () => jobs.push('batch') }, voice: { chatChanged: (sid) => jobs.push(sid) } } }, ['a', 2]);
  jobs.length = 0;
  const real = S.open;
  S.open = () => 'bọc';
  assert.equal(tab.win.NaotaSessions.open(), 'bọc');
  S.open = real;
  await S.open('a');
  eq([jobs, tab.called('chatRead').pop()], [['batch', 'a', 'clear', 'fresh'], ['chatRead', 'a']]);
});

test('L3-2 200 messages are rebuilt quickly; the arithmetic alone takes under 50 ms', async () => {
  const list = answerOf('a', 200).messages.map((m) => ({ ...m, content: `${m.content} ${'chữ '.repeat(100)}` }));
  const env = { host: () => undefined, t: (k) => k };
  const read = () => list.map((m) => records.fromServer(env, m, 'b'));
  read();
  const t0 = process.hrtime.bigint();
  records.merge(read(), read(), { hasMore: true, since: 1, now: 2, liveText: null });
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  assert.ok(ms < 50, `${ms} ms`);
});

test('merge: a gap drops the older part instead of leaving a hole', () => {
  const rec = (mid, role) => ({ role: role || 'naota', text: `t${mid}`, atts: [], ts: mid * 1000, sts: mid, mid, agentReactions: [] });
  const local = [1, 2, 3].map((i) => rec(i));
  const far = records.merge(local.slice(), [50, 51].map((i) => rec(i)), { hasMore: true, since: 5, now: 5 });
  eq([far.convo.map((r) => r.mid), far.reset], [[50, 51], true]);
  const near = records.merge(local.slice(), [3, 4].map((i) => rec(i)), { hasMore: true, since: 5, now: 5 });
  eq([near.convo.map((r) => r.mid), near.reset], [[1, 2, 3, 4], false]);
  const cut = records.merge(local.slice(), [rec(1)], { hasMore: false, since: 5, now: 5 });
  eq(cut.convo.map((r) => r.mid), [1]);
});
