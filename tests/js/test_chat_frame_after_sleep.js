/* loi-noi.md, round three: every request has its case, named by its code. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { assert, test, openTab, Event, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const { N } = load('chat-base.js');

async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(1000);
  return { tab, sid, server: tab.server };
}
function look(tab, state) {
  tab.win.document.visibilityState = state;
  tab.win.document.dispatchEvent(new Event('visibilitychange'));
}
function away(tab, ms) { look(tab, 'hidden'); tab.clock.jump(ms); look(tab, 'visible'); }
const pings = (server) => server.got.filter((f) => f.action === 'ping').length;
const order = (tab) => tab.area.children.map((x) => x.className.replace(/^msg /, '')).filter((c) => c !== '');
const notice = (tab) => tab.all('.tin-mo-notice span').map((x) => x.textContent);
const bad = () => ({ status: 502, html: true, body: '' });

test('Q1 back after sleep, line alive, the chat cannot be read: tries again, then says so; any answer ends it', async () => {
  const { tab, sid, server } = await talked();
  const key = `/sessions/${sid}`;
  const n = server.socks.length;
  server.routes[key] = bad;
  const before = server.asked(key).length;
  away(tab, 60000);
  await tab.tick(5900);
  eq([server.asked(key).length - before, notice(tab)], [2, []]);
  await tab.tick(200);
  eq([server.asked(key).length - before, notice(tab), server.socks.length], [3, ['app.open_stale'], n]);
  tab.all('.tin-mo-notice .cu-nut')[0].click();
  await tab.tick(10);
  eq([server.asked(key).length - before, notice(tab)], [4, ['app.open_stale']]);
  delete server.routes[key];
  server.add(sid, 'assistant', 'tin lúc ngủ');
  await tab.cx.history.catchUp(sid);
  eq([notice(tab), tab.answers().pop()], [[], 'tin lúc ngủ']);
});

test('Q1 the network wakes during the tries, a question that hangs, a new line, another chat', async () => {
  const { tab, sid, server } = await talked();
  const key = `/sessions/${sid}`;
  server.routes[key] = bad;
  away(tab, 60000);
  await tab.tick(4000);
  delete server.routes[key];
  await tab.tick(10000);
  eq(notice(tab), []);
  server.routes[key] = () => new Promise(() => {});
  away(tab, 60000);
  await tab.tick(N.OPEN_SLOW - 100);
  eq(notice(tab), []);
  await tab.tick(200);
  eq(notice(tab), ['app.open_stale']);
  delete server.routes[key];
  await tab.cx.history.catchUp(sid);
  eq(notice(tab), []);
  server.routes[key] = bad;
  server.cut();
  await tab.tick(9000);
  eq(notice(tab), ['app.open_stale']);
  server.seed('b', 2);
  away(tab, 60000);
  await tab.win.NaotaSessions.open('b');
  await tab.tick(20000);
  eq([tab.sid(), notice(tab)], ['b', []]);
});

test('Q2 an answer button while a file goes up that is there in half a second: one message, with the file', async () => {
  for (const ms of [100, 499, 5000]) {
    let ready;
    const { tab, server } = await talked({ hosts: { upload: { send: () => new Promise((ok) => { ready = ok; }) } } });
    tab.win.NaotaAttach.upload({ name: 'gia.xlsx', size: 5, type: '' });
    await tab.tick(0);
    tab.win.NaotaSend('Tuần này');
    await tab.tick(ms);
    ready({ answered: true, status: 200, body: { ok: true, staged: 'D:/tam/gia.xlsx', name: 'gia.xlsx', kind: 'file' } });
    await tab.tick(0);
    if (ms < N.DOUBLE) tab.win.NaotaSend('Tuần này'); // the second half of a double click
    await tab.tick(3000);
    const sent = tab.messages().slice(1);
    eq([sent.length, sent[0].message.includes('- D:/tam/gia.xlsx'), sent[0].message.endsWith('Tuần này'), tab.box()], [1, true, true, ''], `${ms}`);
    eq(server.got.filter((f) => f.action === 'steer'), []);
  }
});

test('Q2 the same for a button with a command nobody knows yet: the quick reload of the list is no second press', async () => {
  const { tab } = await talked({ hosts: { commands: { looksUnknown: (s) => s.startsWith('/'), reload: () => Promise.resolve() } } });
  tab.win.NaotaSend('/la gì đó');
  await tab.tick(10);
  eq(tab.messages().slice(1).map((f) => f.message), ['/la gì đó']);
});

test('Q3 blank() drops the suggestion on screen', async () => {
  let dropped = 0;
  const { tab } = await talked({ hosts: { suggest: { drop: () => { dropped += 1; } } } });
  dropped = 0;
  tab.win.NaotaSessions.blank();
  eq(dropped, 1);
});

test('Q4 words waiting in a call do not follow the owner into another chat; the call goes on', async () => {
  for (const slow of [false, true]) {
    const calls = [];
    const { tab, sid, server } = await talked({ hosts: { voice: { inCall: () => true, hangUp: () => calls.push('hangUp'), chatChanged: (s) => calls.push(s) } } });
    server.seed('b', 2);
    await tab.send('hỏi');
    server.say(sid, 'đang');
    tab.app.voice.send('câu nói', { mic: true });
    await tab.send('câu gõ');
    if (slow) server.delay = 1000;
    tab.win.NaotaSessions.open('b');
    if (slow) { // B is still on its way, so this is said and typed into A
      tab.app.voice.send('nói nữa', { mic: true });
      tab.app.voice.send('gõ nữa');
    }
    await tab.tick(1500);
    server.delay = 0;
    eq([tab.sid(), tab.box(), tab.all('.tin-nhap-giong').length], ['b', slow ? 'gõ nữa\ncâu gõ' : 'câu gõ', 0]);
    server.answer(sid, 'xong');
    tab.app.voice.quiet();
    await tab.tick(5000);
    eq([tab.messages().length, server.got.filter((f) => f.action === 'steer').length, calls], [2, 0, ['b']]);
    await tab.win.NaotaSessions.open(sid);
    eq(tab.all('.tin-nhap-giong').length, 0);
  }
});

test('Q5 the voice part draws the words; a bubble built again has them at once', async () => {
  const seen = [];
  const { tab, sid, server } = await talked({ hosts: { voice: { stream: (o) => { seen.push(o.el); return true; } } } });
  server.seed('b', 2);
  await tab.send('hỏi');
  server.say(sid, 'Áo **còn**');
  await tab.tick(500);
  eq(tab.answers().pop(), ''); // the voice part shows them as it reads
  server.cut();
  await tab.tick(2000);
  eq(tab.answers().slice(1), ['Áo còn']);
  server.say(sid, ' 12 cái');
  await tab.tick(500);
  assert.ok(seen[1] !== seen[0] && seen[1].isConnected);
  eq([tab.answers().pop(), seen[1].getAttribute('data-md')], ['Áo còn', 'Áo **còn** 12 cái']);
  await tab.win.NaotaSessions.open('b');
  server.say(sid, ' nữa');
  await tab.win.NaotaSessions.open(sid);
  eq(tab.answers().slice(1), ['Áo còn 12 cái nữa']);
  // The voice part lets go: the frame draws all of it, once.
  tab.hosts.voice.stream = () => false;
  server.say(sid, ' nhé');
  await tab.tick(500);
  eq(tab.answers().slice(1), ['Áo còn 12 cái nữa nhé']);
});

test('Q6 addStream: leave before its last words, come back: no empty bubble; the words still arrive once', async () => {
  const { tab, sid, server } = await talked();
  server.seed('b', 2);
  const s = tab.app.voice.addStream();
  await tab.win.NaotaSessions.open('b');
  await tab.win.NaotaSessions.open(sid);
  eq(tab.answers(), ['dạ']);
  s.done('nói xong');
  eq([tab.answers(), s.el.isConnected], [['dạ', 'nói xong'], true]);
  // Done while the owner is elsewhere: there when they return, not in the other chat.
  const two = tab.app.voice.addStream();
  await tab.win.NaotaSessions.open('b');
  two.done('câu hai');
  eq(tab.answers(), ['đáp 2']);
  await tab.win.NaotaSessions.open(sid);
  eq(tab.answers().filter((x) => x === 'câu hai').length, 1);
  // The server told of it first.
  const three = tab.app.voice.addStream();
  await tab.win.NaotaSessions.open('b');
  server.add(sid, 'assistant', 'câu ba');
  await tab.win.NaotaSessions.open(sid);
  three.done('câu ba');
  eq(tab.answers().filter((x) => x === 'câu ba').length, 1);
  const n = tab.answers().length;
  tab.app.voice.addStream().done('');
  eq(tab.answers().length, n);
});

test('Q7 done(text, frozen): the words on screen stay, the record keeps all of them', async () => {
  const { tab } = await talked();
  const s = tab.app.voice.addStream();
  const bubble = s.el.querySelector('.bubble');
  bubble.innerHTML = '<p>Áo còn</p>';
  const node = bubble.firstChild;
  s.done('Áo còn **12** cái', true);
  eq([bubble.textContent, bubble.firstChild === node, s.el.children.map((x) => x.className)], ['Áo còn', true, ['bubble', 'nut']]);
  eq(s.el.getAttribute('data-md'), 'Áo còn **12** cái');
  assert.ok(tab.storage.getItem('naota.session.v1').includes('Áo còn **12** cái'));
  const t = tab.app.voice.addStream();
  t.el.querySelector('.bubble').innerHTML = '<p>Một</p>';
  t.done('Một hai', false);
  eq(tab.answers().slice(1), ['Áo còn', 'Một hai']);
});

test('Q8 the voice draft stands below the answer being written, above the activity line', async () => {
  const { tab, sid, server } = await talked({ hosts: { voice: { inCall: () => true } } });
  await tab.send('hỏi');
  tab.app.voice.send('thêm', { mic: true });
  server.say(sid, 'Áo');
  await tab.tick(200);
  eq(order(tab).slice(-4), ['tin-nguoi2', 'msg-naota', 'tin-nguoi2 tin-nhap-giong', 'tin-activity']);
  const s = tab.app.voice.addStream();
  eq(order(tab).slice(-2), ['tin-nguoi2 tin-nhap-giong', 'tin-activity']);
  s.done('');
  tab.hosts.voice.speakerBusy = () => true;
  server.answer(sid, 'Áo còn');
  await tab.tick(10);
  eq(order(tab).slice(-2), ['msg-naota', 'tin-nguoi2 tin-nhap-giong']);
});

test('Q9 a push in any chat refreshes the strip of background jobs', async () => {
  const jobs = [];
  const { tab, sid, server } = await talked({ hosts: { misc: { refreshJobs: (s) => jobs.push(s) } } });
  jobs.length = 0;
  server.all({ type: 'push', session_id: sid, content: 'xong việc', message_id: 90 });
  server.all({ type: 'push', session_id: 'chưa mở', content: 'xong việc', message_id: 91 });
  await tab.tick(0);
  eq(jobs, [sid, 'chưa mở']);
});

test('Q10 in a call, turn over, still reading aloud: new words go at once and the reading stops', async () => {
  for (const mic of [false, true]) {
    const v = { speaker: false, cut: 0 };
    const { tab, sid, server } = await talked({ hosts: { voice: { inCall: () => true, speakerBusy: () => v.speaker, beforeSend: () => { v.cut += 1; v.speaker = false; } } } });
    await tab.send('hỏi');
    v.speaker = true;
    server.answer(sid, 'dài');
    await tab.tick(10);
    const cuts = v.cut;
    if (mic) tab.app.voice.send('thôi', { mic: true }); else await tab.send('thôi');
    eq([tab.messages().length, v.cut, tab.all('.tin-nhap-giong').length], [3, cuts + 1, 0]);
  }
});

test('Q10 words that waited for the turn wait for the loudspeaker too; newer ones take them along, in order', async () => {
  const v = { speaker: false, quiet: () => {} };
  const { tab, sid, server } = await talked({ hosts: { voice: { inCall: () => true, speakerBusy: () => v.speaker, beforeSend: () => { v.speaker = false; v.quiet(); } } } });
  v.quiet = () => tab.app.voice.quiet();
  await tab.send('hỏi');
  tab.app.voice.send('một', { mic: true });
  v.speaker = true;
  server.answer(sid, 'dài');
  await tab.tick(20000);
  eq([tab.messages().length, tab.all('.tin-nhap-giong').length], [2, 1]);
  await tab.send('hai');
  await tab.tick(10);
  const f = tab.messages().pop();
  eq([tab.messages().length, f.message.endsWith('một\nhai'), f.voice_input, tab.box(), tab.all('.tin-nhap-giong').length], [3, true, true, '', 0]);
});

test('Q11 away under five seconds with an unconfirmed message overdue: a new line at once', async () => {
  const { tab, server } = await talked();
  server.die();
  await tab.send('có nhận không');
  await tab.tick(3000);
  const n = server.socks.length;
  away(tab, 1000); // four seconds since it left: may still be on its way
  await tab.tick(0);
  eq(server.socks.length, n);
  away(tab, 1500);
  await tab.tick(10);
  eq([server.socks.length, server.contents(tab.sid()).filter((x) => x === 'có nhận không').length], [n + 1, 1]);
});

test('Q12 a hidden page sends no ping and keeps a silent line; shown again it checks at once', async () => {
  const { tab, server } = await talked();
  const n = server.socks.length;
  look(tab, 'hidden');
  const asked = pings(server);
  await tab.tick(300000);
  eq([pings(server), server.socks.length], [asked, n]);
  look(tab, 'visible');
  await tab.tick(0);
  eq([pings(server), server.socks.length], [asked + 1, n]);
  // Hidden while a ping is out: not dropped, asked again when seen, then replaced if dead.
  server.die();
  await tab.tick(N.IDLE + 1000);
  look(tab, 'hidden');
  await tab.tick(120000);
  eq(server.socks.length, n);
  look(tab, 'visible');
  await tab.tick(N.ANSWER + 100);
  eq([server.socks.length, tab.cx.link.ready()], [n + 1, true]);
  // Short looks away do not push the deadline of a ping that is out.
  server.die();
  await tab.tick(N.IDLE + 100);
  for (let i = 0; i < 8; i += 1) { away(tab, 500); await tab.tick(1500); }
  eq(server.socks.length, n + 2);
});

test('Q12 a turn that went quiet after a stop is asked about when the page is seen, not behind it', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('cũ');
  server.lateGoodbye = true;
  tab.cx.stop();
  await tab.send('mới');
  server.all({ type: 'turn_done', session_id: sid });
  const n = server.socks.length;
  await tab.tick(7000);
  look(tab, 'hidden');
  await tab.tick(4000);
  eq(server.socks.length, n);
  look(tab, 'visible');
  await tab.tick(10);
  eq(server.socks.length, n + 1);
});

test('Q13 the mascot moves for the open chat only', async () => {
  const moods = [];
  const { tab, sid, server } = await talked({ hosts: { misc: { mascot: (m) => moods.push(m) } } });
  eq(moods, ['nghe', 'xong']);
  server.seed('b', 2);
  server.start('b');
  server.say('b', 'chữ');
  server.answer('b', 'chữ xong');
  await tab.tick(10);
  eq(moods.length, 2);
  await tab.send('hỏi');
  server.say(sid, 'a');
  server.answer(sid, 'a b');
  eq(moods.slice(2), ['nghe', 'viet', 'xong']);
});

test('Q14 a dropped or pasted file without a type: the copy is application/octet-stream', async () => {
  const got = [];
  const tab = await openTab({ hosts: { upload: { send: ({ file }) => { got.push(file); return new Promise(() => {}); } } } });
  const file = (name, type) => ({ name, type, size: 3, lastModified: 1, arrayBuffer: () => Promise.resolve(new Uint8Array(3).buffer) });
  const dt = (f) => ({ types: ['Files'], files: [f], getData: () => '' });
  const fire = (on, name, f) => on.dispatchEvent(new Event(name, { bubbles: true, dataTransfer: dt(f), clipboardData: dt(f) }));
  fire(tab.area, 'drop', file('kho.dat', ''));
  fire(tab.$('chatInput'), 'paste', file('ghi.xyz', ''));
  fire(tab.area, 'drop', file('a.pdf', 'application/pdf'));
  await tab.tick(0);
  eq(got.map((f) => [f.name, f.type]), [['kho.dat', 'application/octet-stream'], ['ghi.xyz', 'application/octet-stream'], ['a.pdf', 'application/pdf']]);
});

test('Q15 the numbers of the style file follow from their sums', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'chat-frame.css'), 'utf8');
  const row = 360 - 2 * 8 - 2 * 8;
  eq(Number(/\.hopc-mi-nhac\) \{ max-width: (\d+)%/.exec(css)[1]), Math.floor((100 * (row / 2 - 2 * 8)) / row));
  assert.ok(css.includes('calc(100vw - 16px)') && css.includes('(max-width: 859px)'));
  const light = Number(/opacity: (\.\d+)/.exec(css)[1]);
  const lum = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  assert.ok(1.05 / (lum(1 - light) + 0.05) >= 3 && (lum(light) + 0.05) / 0.05 >= 3);
  assert.ok(1.05 / (lum(1 - light + 0.01) + 0.05) < 3, 'the lowest that still shows');
  eq(/cf-breathe (\d)s/.exec(css)[1], '2');
});
