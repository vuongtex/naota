/* khung-chat-luot-tra-loi: a turn on screen, every frame, bubbles, presses. */
'use strict';
const { assert, test, openTab, Event, load, mdHtml } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const { clockText } = load('chat-view.js');
const CLIP = '\u{1F4CE}';

async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(1000);
  return { tab, sid, server: tab.server, f: (type, more) => tab.server.all({ type, session_id: sid, ...more }) };
}
const label = (tab) => tab.all('.act-text')[0].textContent.trim();
const html = (tab) => tab.all('.msg-naota').pop().querySelector('.bubble').innerHTML;

test('3 the course of a turn: thinking, clock, step, plan, writing, done', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('hỏi');
  eq([label(tab), tab.all('.hd-chams i').length, tab.all('.hd-gio')[0].textContent], ['app.act_thinking', 3, '']);
  await tab.tick(3000);
  assert.equal(tab.all('.hd-gio')[0].textContent, '3s');
  f('thinking', { content: 'nghĩ' });
  assert.ok(tab.all('.act-text')[0].innerHTML.includes('brain'));
  f('tool_call', { tool: 'pos' });
  assert.equal(label(tab), 'đang tra');
  f('tool_call', { tool: 'pos', plan: [1] });
  assert.equal(label(tab), 'việc 1/3');
  f('tool_result', {});
  eq([label(tab), tab.all('.act-text')[0].innerHTML.includes('check')], ['app.act_analyzing', true]);
  await tab.tick(2000);
  assert.equal(tab.all('.hd-gio')[0].textContent, '5s');
  server.say(sid, 'Áo **còn**');
  eq([label(tab), tab.all('.act-text')[0].innerHTML.includes('pen-line')], ['app.act_writing', true]);
  f('thinking', {});
  assert.equal(label(tab), 'app.act_writing');
  const kinds = tab.area.children.slice(-3).map((e) => e.className);
  eq(kinds, ['khoi-buoc chay', 'msg msg-naota', 'msg tin-activity']);
  eq(tab.win.NaotaChatLive.turn(), { sid, running: true, steps: 2, buoc: { rows: ['thinking', 'tool_call', 'tool_call', 'tool_result', 'thinking'] } });
  server.answer(sid, 'Áo **còn** 12');
  await tab.tick(10);
  eq([tab.busy(), html(tab), tab.all('.khoi-buoc').map((e) => e.className)], [false, '<p>Áo <b>còn</b> 12</p>', ['khoi-buoc']]);
  assert.equal(tab.win.NaotaChatLive.turn(), null);
  assert.equal(tab.called('suggest').length, 2);
  eq(tab.called('suggest')[1][1].messages.length, 4);
  eq([clockText(45e3), clockText(116e3), clockText(5440e3)], ['45s', '1m 56s', '1h 30m 40s']);
});

test('3 long answer: few redraws, few characters, never late, end result as if drawn once', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('viết dài');
  const para = 'Áo thun **cổ tròn** còn đủ cỡ và màu để giao ngay trong tuần này cho khách. ';
  let text = '';
  while (text.length < 20000) text += (text.length % 700 < 80 && text ? '\n\n' : '') + para;
  text = text.slice(0, 20000);
  const { drawn } = tab.hosts;
  Object.assign(drawn, { chars: 0, times: 0 });
  let got = '';
  let late = 0;
  let whole = 0;
  let first = null;
  let lastTimes = 0;
  let updates = 0;
  const lens = [[tab.clock.now(), 0]];
  for (let i = 0; i < 2700; i += 1) {
    const part = text.slice(Math.floor((i * 20000) / 2700), Math.floor(((i + 1) * 20000) / 2700));
    got += part;
    server.all({ type: 'stream', session_id: sid, content: part });
    if (i === 0) assert.ok(html(tab).length > 0, 'the first piece shows at once');
    await tab.tick(10000 / 2700);
    lens.push([tab.clock.now(), mdHtml(got).replace(/<[^>]+>/g, '').length]);
    if (drawn.times !== lastTimes) { updates += 1; whole += got.length; lastTimes = drawn.times; }
    if (i % 90 === 0 && i) {
      const seen = tab.all('.msg-naota').pop().querySelector('.bubble').textContent.length;
      const old = lens.find(([, n]) => n > seen);
      late = Math.max(late, old ? tab.clock.now() - old[0] : 0);
      if (!first) [first] = tab.all('.msg-naota').pop().querySelector('.bubble').childNodes;
    }
  }
  assert.ok(drawn.chars <= whole / 4, `${drawn.chars} of ${whole}`);
  assert.ok(late <= 500, `late ${late}`);
  assert.ok(updates <= 200, String(updates));
  server.answer(sid, text);
  await tab.tick(2000);
  assert.equal(html(tab), mdHtml(text.trim()));
  assert.equal(tab.all('.msg-naota').pop().querySelector('.bubble').childNodes[0], first, 'finished nodes stay the same');
});

test('4 ex.2 ex.3 ex.4 ex.6 ex.7 answers with and without their final frame', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('a');
  server.say(sid, 'Áo còn');
  server.say(sid, ' 12 cái');
  server.answer(sid, 'Áo còn 12 cái');
  eq(tab.answers(), ['dạ', 'Áo còn 12 cái']);
  await tab.send('b');
  f('error', { content: 'hết **giờ**' });
  f('response', { content: '' });
  server.end(sid);
  eq([tab.answers().slice(2), html(tab).includes('triangle-alert'), html(tab).includes('<b>giờ</b>')], [['hết giờ'], true, true]);
  await tab.send('c');
  server.say(sid, 'dở');
  f('reroute', { content: 'đổi đường' });
  assert.equal(tab.answers().length, 3);
  eq(tab.all('.msg-doiduong').map((e) => e.textContent), ['đổi đường']);
  server.answer(sid, 'từ đầu');
  await tab.send('d');
  server.all({ type: 'stream', session_id: sid, content: 'bản thô' });
  f('response', { content: 'bản thô' });
  f('response', { content: '', replace: true });
  server.end(sid);
  await tab.tick(100);
  assert.equal(tab.answers().includes('bản thô'), false);
  assert.equal(tab.storage.getItem('naota.session.v1').includes('bản thô'), false);
  await tab.send('e');
  f('response', { content: '' });
  server.end(sid);
  assert.equal(tab.answers().pop(), 'app.no_content');
});

test('L3-1 an error, then the turn goes on: the answer is complete', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('a');
  f('error', { content: 'trục trặc' });
  server.say(sid, 'vẫn xong');
  server.answer(sid, 'vẫn xong');
  eq(tab.answers().slice(1), ['trục trặc', 'vẫn xong']);
  assert.equal(tab.called('resume.frame').length, 1);
});

test('L3-2 two final frames: one bubble, one record, read aloud once', async () => {
  const spoken = [];
  const { tab, sid, server, f } = await talked({ hosts: { voice: { final: (o) => { spoken.push([o.speak, o.replace, o.hasAsk]); } } } });
  spoken.length = 0;
  await tab.send('a');
  server.all({ type: 'stream', session_id: sid, content: 'gốc', tts: false });
  f('response', { content: 'gốc' });
  f('response', { content: 'sửa', replace: true, tts: false });
  server.end(sid);
  eq([tab.answers(), spoken], [['dạ', 'sửa'], [[true, false, false], [false, true, false]]]);
  f('response', { content: 'sửa nữa', replace: true }); // after the turn was closed
  await tab.tick(10);
  eq([tab.answers(), tab.busy()], [['dạ', 'sửa nữa'], false]);
  eq(JSON.parse(tab.storage.getItem('naota.session.v1')).convo.map((r) => r.text), ['chào', 'dạ', 'a', 'sửa nữa']);
});

test('L3-3 ex.1 two chats at once never mix, also while going back and forth', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('A hỏi');
  await tab.win.NaotaSessions.new();
  await tab.send('B hỏi');
  const b = tab.sid();
  for (let i = 0; i < 6; i += 1) {
    server.say(sid, `a${i} `);
    server.say(b, `b${i} `);
    tab.win.NaotaSessions.open(i % 2 ? sid : b);
    await tab.tick(100);
  }
  await tab.win.NaotaSessions.open(sid);
  eq([tab.answers().pop().trim(), tab.busy()], ['a0 a1 a2 a3 a4 a5', true]);
  eq(tab.area.lastElementChild.className, 'msg tin-activity');
  server.answer(b, 'xong B');
  server.answer(sid, 'xong A');
  await tab.tick(10);
  eq(tab.lines(), ['chào', 'dạ', 'A hỏi', 'xong A']);
  await tab.win.NaotaSessions.open(b);
  eq(tab.lines(), ['B hỏi', 'xong B']);
  eq(Array.from(tab.win.NaotaRunning), []);
});

test('2 back to a running chat without a word yet: no empty bubble', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('A');
  f('tool_call', { tool: 'x' });
  server.seed('b', 2);
  await tab.win.NaotaSessions.open('b');
  await tab.win.NaotaSessions.open(sid);
  eq([tab.lines(), tab.area.children.slice(-2).map((e) => e.className)], [['chào', 'dạ', 'A'], ['khoi-buoc chay', 'msg tin-activity']]);
});

test('L3-4 only words, then the end: kept, formatted, still there after a reload', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('quy trình');
  server.say(sid, 'kết **quả**');
  server.end(sid);
  eq([html(tab), tab.busy(), tab.shown()], ['<p>kết <b>quả</b></p>', false, 'voice dict']);
  const again = await tab.reload();
  await again.tick(100);
  eq(again.lines(), ['chào', 'dạ', 'quy trình', 'kết quả']);
});

test('L3-5 ex.5 a job reports: before the activity line, the turn unharmed; a finished chat stays finished', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('hỏi');
  server.say(sid, 'Đang ');
  const bubble = tab.all('.msg-naota').pop();
  f('push', { content: 'việc xong <!-- NAOTA_VIEC: {"kind":"job","title":"Đăng bài"} -->', message_id: 77, content_sha: 'z' });
  assert.equal(tab.area.lastElementChild.className, 'msg tin-activity');
  assert.ok(bubble.isConnected);
  eq([tab.all('.the-viec')[0].textContent, tab.all('[data-mid="77"]').length], ['Đăng bài', 1]);
  server.answer(sid, 'Đang viết xong');
  await tab.tick(100);
  assert.equal(tab.answers().pop(), 'Đang viết xong');
  f('push', { content: 'việc hai', message_id: 78 });
  f('push', { content: 'việc hai', message_id: 78 });
  eq([tab.busy(), tab.answers().filter((x) => x === 'việc hai').length, tab.shown()], [false, 1, 'voice dict']);
  // A broken card shows no card and does not leak.
  f('push', { content: 'hỏng <!-- NAOTA_NHO: {rách', message_id: 79 });
  assert.equal(tab.answers().pop(), 'hỏng');
});

test('L3-6 reading above: only the owner\'s own message goes to the end', async () => {
  const { tab, sid, server, f } = await talked();
  const ends = () => tab.called('toEnd').length;
  await tab.send('hỏi');
  const n = ends();
  assert.ok(n >= 2);
  server.say(sid, 'chữ');
  f('tool_call', { tool: 'x' });
  f('push', { content: 'việc' });
  server.answer(sid, 'chữ xong');
  await tab.tick(1000);
  assert.equal(ends(), n);
  assert.ok(tab.called('arrived').length > 3);
  assert.equal(tab.area.scrollTop, 0); // nobody here ever sets it
});

test('L3-7 changing the language: labels change, the owner\'s words do not', async () => {
  const { tab, sid } = await talked();
  await tab.send('hỏi');
  await tab.send('thêm');
  tab.win.t = (k) => `EN ${k}`;
  tab.win.dispatchEvent(new tab.win.CustomEvent('naota:i18n'));
  eq([label(tab), tab.steers(), tab.$('stopBtn').hidden, tab.users().pop()], ['EN app.act_thinking', ['EN app.steer_live'], false, 'thêm']);
  tab.type('x');
  assert.equal(tab.$('sendBtn').getAttribute('aria-label'), 'EN app.steer_send');
  assert.ok(sid);
});

test('L3-8 copying in the middle of the writing gives the original words so far', async () => {
  const { tab, sid, server } = await talked();
  await tab.send('hỏi');
  server.say(sid, 'giá **120k**\n\n| a |');
  server.say(sid, ' b |');
  const bubble = tab.all('.msg-naota').pop();
  assert.equal(bubble.getAttribute('data-md'), 'giá **120k**\n\n| a | b |');
  server.answer(sid, 'giá **120k** <!-- NAOTA_VIEC: {"kind":"job"} -->');
  await tab.act('.msg-naota:not(.x)', 'copy');
  const last = tab.all('.msg-naota').pop();
  const button = last.querySelector('[data-act="copy"]');
  button.click();
  await tab.tick(0);
  assert.equal(tab.called('copy').pop()[1], 'giá **120k**');
  assert.ok(button.textContent.includes('app.copied') && button.innerHTML.includes('check'));
  await tab.tick(1500);
  assert.equal(button.textContent, 'copy');
});

test('L3-9 a long turn: 200 steps, 20000 characters, steps still there after a reload', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('dài');
  for (let i = 0; i < 200; i += 1) f('tool_call', { tool: 'x' });
  server.say(sid, 'chữ '.repeat(5000));
  server.answer(sid, 'chữ '.repeat(5000));
  await tab.tick(100);
  assert.equal(tab.all('.khoi-buoc')[0].textContent, '200 khung');
  const again = await tab.reload();
  await again.tick(100);
  eq([again.all('.khoi-buoc').length, again.answers().pop().length > 19000], [1, true]);
});

test('4 a job handed over: a line under the answer that survives a reload', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('đăng bài giúp');
  f('response', { content: 'em giao rồi', background: `Đăng --> ${'x'.repeat(100)}` });
  server.end(sid);
  eq([tab.answers().pop(), tab.all('.the-viec').length], ['em giao rồi', 1]);
  const title = tab.all('.the-viec')[0].textContent;
  assert.ok(title.startsWith('Đăng --> x') && Array.from(title).length === 81);
  assert.ok(JSON.parse(tab.storage.getItem('naota.session.v1')).convo.pop().text.includes('NAOTA_VIEC'));
});

test('4 the closing line of a goal is found in the words that ran; the ask block shows at the end', async () => {
  const ends = [];
  const { tab, sid, server } = await talked({ hosts: { goal: { splitEnd: (s) => ({ text: s.replace(/ XONG$/, ''), end: / XONG$/.test(s) ? 'done' : null }), roundEnded: (s, e) => ends.push(e) } } });
  ends.length = 0;
  await tab.send('chạy');
  server.say(sid, 'bán 10 áo XONG');
  server.all({ type: 'response', session_id: sid, content: '' });
  server.end(sid);
  eq([ends, tab.answers().pop()], [['done'], 'bán 10 áo']);
  await tab.send('hỏi lại đi');
  server.say(sid, 'Kỳ nào? <!-- NAOTA_ASK: {"question":"Kỳ nào?"');
  await tab.tick(500);
  eq([tab.answers().pop().trim(), tab.all('.hoi').length], ['Kỳ nào?', 0]);
  server.answer(sid, 'Kỳ nào? <!-- NAOTA_ASK: {"question":"Kỳ nào?"} -->');
  assert.equal(tab.all('.hoi.song').length, 1);
  const again = await tab.reload();
  assert.equal(again.all('.hoi.song').length, 1);
});

test('2 an error in a chat that is not open is still there when it is opened', async () => {
  const { tab, sid, server, f } = await talked();
  await tab.send('A hỏi');
  server.seed('b', 2);
  await tab.win.NaotaSessions.open('b');
  f('error', { content: 'hỏng rồi' });
  server.end(sid);
  await tab.tick(10);
  await tab.win.NaotaSessions.open(sid);
  eq(tab.lines(), ['chào', 'dạ', 'A hỏi', 'hỏng rồi']);
  // Also for a chat this page has never opened.
  server.seed('c', 1);
  server.start('c');
  server.all({ type: 'error', session_id: 'c', content: 'c hỏng' });
  server.end('c');
  await tab.win.NaotaSessions.open('c');
  eq(tab.lines(), ['hỏi 1', 'c hỏng']);
});

test('7 a goal round is a line of its own, not the owner\'s words; its stop button works', async () => {
  const { tab, sid } = await talked({ hosts: { goal: {
    readRound: () => ({ v: 1, n: 3, left: 2 }), stop: (x) => tab0.push(x),
    drawRound: () => { const el = doc0.createElement('div'); el.className = 'msg tin-muctieu-vong'; el.innerHTML = '<div class="bubble">vòng 1/3</div><button class="muctieu-vong-dung">dừng</button>'; return el; },
  } }, before(win) { doc0 = win.document; } });
  tab.win.NaotaSend('làm tiếp <!-- NAOTA_GOAL_ROUND: 1 -->', { goal: true });
  await tab.tick(0);
  eq([tab.users(), tab.win.NaotaChatApi.lastUserText()], [['chào'], 'chào']);
  tab.all('.muctieu-vong-dung')[0].click();
  eq(tab0, [sid]);
});
let doc0;
const tab0 = [];

test('4 frames passed to others, and what they say in this chat', async () => {
  const got = [];
  const rec = (name) => (...a) => { got.push([name, ...a]); };
  const { tab, sid, server, f } = await talked({ hosts: { team: { workflowEvent: rec('wf') }, misc: { uiAction: rec('ui'), bell: rec('bell'), inviteStar: rec('star') }, bind: { route: () => 'chạy bằng Claude' }, reactions: { agent: (fr, find) => got.push(['agent', find() && find().text]) }, voice: { frame: rec('voice'), skip: (fr) => fr.utterance_id === 'cũ' } } });
  got.length = 0;
  f('route', { provider: 'p', model: 'm' });
  eq([tab.busy(), tab.notes()], [false, ['chạy bằng Claude']]);
  f('wf_event', { a: 1 });
  f('ui_action', { a: 1 });
  f('voice_receipt', { x: 1 });
  f('chat_agent_reaction', { message_id: 1 });
  f('chat_agent_reaction', { answer_id: 2 });
  f('inbox', { cleared: true });
  eq(got.map((g) => g[0]), ['wf', 'ui', 'voice', 'agent', 'agent', 'bell']);
  f('inbox', {});
  eq([got.pop()[0], tab.called('chatRead').length >= 2], ['star', true]);
  f('stream', { content: 'của lượt cũ', utterance_id: 'cũ' });
  assert.equal(tab.busy(), false);
  for (const [type, name] of [['chat_unread', 'chat-activity'], ['session_read', 'session-read'], ['agent_read', 'agent-read'], ['conversations_changed', 'conversations-changed'], ['team_message', 'team-event'], ['team_typing', 'team-event'], ['resonance_agents', 'resonance-agents-changed'], ['turn_saved', 'chat-activity']]) {
    f(type, { mark: type });
    assert.ok(tab.events.some((e) => e[0] === name && e[1] && e[1].mark === type), type);
  }
  f('brain_follow', { brain_name: 'Shop', brain_ui: 'D:/shop' });
  assert.equal(tab.area.children[0].className, 'nt-brain-note');
  assert.ok(tab.area.children[0].textContent.includes('app.brain_of_chat Shop'));
  tab.all('.nt-brain-note-btn')[0].click();
  eq([tab.called('brainSelect'), tab.all('.nt-brain-note').length, tab.sid()], [[['brainSelect', 'path:D:/shop']], 0, sid]);
  f('external_message', { content: '[GỬI QUA NAOTA GATE: Claude Code. Không phải chủ gõ]\n\nbáo cáo đi' });
  server.start(sid);
  eq([tab.users().pop(), tab.all('.msg-gate .tin-via')[0].textContent, tab.busy()], ['báo cáo đi', 'chat.via_gate Claude Code', true]);
});

test('4 user_text: heard again, only for the last words and the right turn; noise goes away', async () => {
  const { tab, sid, f } = await talked();
  tab.app.voice.send('áo thum', { mic: true });
  await tab.tick(0);
  const turn = tab.messages().pop().voice_turn_id;
  f('user_text', { text: 'áo thun', raw: 'áo thum', voice_turn_id: '99' });
  f('user_text', { text: 'áo thun', raw: 'khác' });
  assert.equal(tab.users().pop(), 'áo thum');
  f('user_text', { text: 'áo thun', raw: 'áo thum', voice_turn_id: turn });
  assert.equal(tab.users().pop(), 'áo thun');
  f('user_text', { raw: 'áo thun', bo_qua: true, voice_turn_id: turn });
  eq([tab.users(), tab.notes()], [['chào'], ['app.tap_am_bo_qua']]);
  assert.ok(sid);
});

test('5 voice: streaming words, chats in the background are silent, a reminder rings or plays', async () => {
  const told = [];
  let ring = true;
  const { tab, sid, server, f } = await talked({ hosts: { voice: { stream: (o) => { told.push(['stream', o.delta, o.speak]); return o.text.startsWith('giọng'); }, final: (o) => told.push(['final', o.speak]), reminder: () => ring, background: (o) => told.push(['bg', o.text]) } } });
  told.length = 0;
  await tab.send('a');
  server.all({ type: 'stream', session_id: sid, content: 'giọng đọc', tts: false });
  eq([told, html(tab), tab.all('.msg-naota').pop().getAttribute('data-md')], [[['stream', 'giọng đọc', false]], '', 'giọng đọc']);
  await tab.send('chen ngang');
  server.say(sid, ' nốt');
  server.answer(sid, 'giọng đọc nốt');
  eq(told.slice(1), [['stream', ' nốt', true], ['final', true]]);
  server.seed('b', 2);
  await tab.win.NaotaSessions.open('b');
  server.start(sid);
  server.say(sid, 'nền');
  server.answer(sid, 'nền');
  assert.equal(told.length, 3);
  const nhac = { content: 'nhắc <!-- NAOTA_VIEC: {"kind":"reminder"} -->' };
  server.all({ type: 'push', session_id: 'b', message_id: 900, ...nhac });
  assert.equal(tab.called('audio.play').length, 0);
  ring = false;
  server.all({ type: 'push', session_id: 'b', message_id: 901, ...nhac });
  assert.equal(tab.called('audio.play').length, 1);
  server.all({ type: 'push', session_id: 'b', message_id: 902, content: 'xong <!-- NAOTA_NHO: x -->' });
  eq(told.pop(), ['bg', 'xong']);
  f('push', { content: 'chat khác' });
});

test('6 9 bubbles of the owner: files, lost pictures, long words, HTML stays text', async () => {
  const { tab, sid } = await talked();
  const user = (more) => tab.app.voice.addUser('x', more);
  const bad = '<img src=x onerror=1>"\'';
  const el = user({ text: `${bad}\n${'dài '.repeat(300)}`, atts: [{ name: 'ao.png', kind: 'image', url: '/upload/raw?name=ao.png' }, { name: `${bad}.pdf`, kind: 'file' }, { name: 'cu.png', kind: 'image' }] });
  eq([el.className, el.getAttribute('data-text').startsWith(bad), el.querySelector('.utext').textContent.startsWith(bad)], ['msg tin-nguoi2', true, true]);
  eq(el.querySelector('.bubble').children.map((c) => c.className), ['utext clamped', 'gap', 'tin-dinh']);
  const a = el.querySelector('a.nt-img-link.kem-anh');
  eq([a.getAttribute('href'), a.getAttribute('data-img-ten'), a.getAttribute('target'), a.getAttribute('rel'), a.getAttribute('title')], ['/upload/raw?name=ao.png', 'ao.png', '_blank', 'noopener', 'chat.att_zoom']);
  eq([a.querySelector('img').getAttribute('alt'), a.querySelector('img').getAttribute('loading')], ['ao.png', 'lazy']);
  eq([el.querySelector('.tep2-nhan').textContent, el.querySelectorAll('img').length], [` ${bad}.pdf`, 1]);
  eq(el.querySelectorAll('.kem-mat3').map((x) => x.querySelector('.kem-mat3-ten2').textContent), ['cu.png']);
  a.querySelector('img').dispatchEvent(new Event('error'));
  eq([el.querySelectorAll('.kem-mat3').length, el.querySelectorAll('img').length], [2, 0]);
  assert.equal(el.getAttribute('data-ts'), String(tab.clock.now() / 1000));
  assert.ok(sid);
});

test('ex.8 an extra message with a file: words and picture, also when read again', async () => {
  const { tab, sid, server } = await talked();
  server.add(sid, 'user', `xem ảnh này\n\n${CLIP} /tam/ao-do.png`);
  await tab.cx.history.catchUp(sid);
  const el = tab.all('.tin-nguoi2').pop();
  eq([el.getAttribute('data-text'), el.querySelector('.utext').textContent, el.querySelector('img').getAttribute('src')], ['xem ảnh này', 'xem ảnh này', '/upload/raw?name=ao-do.png']);
  await tab.act('.tin-nguoi2:not([data-text="chào"])', 'rewind');
  eq([tab.box(), tab.users()], ['xem ảnh này', ['chào']]);
});

test('8 quote and pin', async () => {
  let reply = { ok: true };
  const { tab, sid, server, f } = await talked();
  f('turn_saved', { message_id: 2, content_sha: 's2' });
  await tab.act('.msg-naota', 'quote');
  eq([tab.cx.tray.quote().text, tab.win.document.activeElement.id], ['dạ', 'chatInput']);
  server.routes[`/sessions/${sid}/messages/2/pin`] = () => ({ body: reply });
  const marks = [];
  ['nt-pins', 'nt-pins-saved'].forEach((n) => tab.area.addEventListener(n, () => marks.push(n)));
  await tab.act('.msg-naota', 'pin');
  eq([tab.all('.msg-naota')[0].getAttribute('data-pinned'), marks, server.http.pop().body], ['1', ['nt-pins', 'nt-pins-saved'], { pinned: true }]);
  reply = { ok: false, error: 'đầy' };
  await tab.act('.msg-naota', 'pin');
  eq([tab.all('.msg-naota')[0].getAttribute('data-pinned'), tab.win.alerts], ['1', ['đầy']]);
  const h = tab.win.NaotaChatPinHost;
  h.mark(2, false);
  eq([h.sid(), h.hasOlder(), h.busy(), tab.all('[data-pinned]').length], [sid, false, false, 0]);
});

test('8 reading one message aloud: again stops, another one takes over', async () => {
  const jobs = [];
  let stops = 0;
  const { tab, sid, server } = await talked({ hosts: { voice: { speakOne: (s, end) => { jobs.push([s, end]); }, stopOne: () => { stops += 1; } } } });
  await tab.send('b');
  server.answer(sid, 'hai');
  const button = (i) => tab.all('.msg-naota')[i].querySelector('[data-act="speak"]');
  button(0).click();
  eq([jobs[0][0], button(0).getAttribute('title'), button(0).innerHTML.includes('square')], ['dạ', 'cact.stop_speak', true]);
  button(1).click();
  eq([stops, button(0).getAttribute('title'), button(1).getAttribute('title')], [1, 'cact.speak', 'cact.stop_speak']);
  button(1).click();
  eq([stops, jobs.length, button(1).innerHTML.includes('volume-2')], [2, 2, true]);
  button(1).click();
  jobs[2][1]();
  eq([stops, button(1).getAttribute('title')], [2, 'cact.speak']);
});

test('8 a quoted block leads to its source, loading older pages; touch shows one row of buttons', async () => {
  let found = 0;
  const { tab, server } = await talked({ media: (q) => q.includes('hover'), hosts: { msg: { quoteAt: (el) => (el.className === 'trich' ? 'câu gốc' : null), goToSource: () => { found += 1; return found > 2; } } } });
  server.seed('dai', 120);
  await tab.win.NaotaSessions.open('dai');
  const row = tab.all('.msg').slice(-1)[0];
  row.querySelector('.bubble').innerHTML = '<p class="trich">x</p>';
  row.querySelector('.trich').click();
  await tab.tick(10);
  eq([found, tab.all('.msg.acts-on').length], [3, 0]);
  tab.all('.msg')[3].querySelector('.bubble').click();
  tab.all('.msg')[4].querySelector('.bubble').click();
  eq(tab.all('.msg').map((x, i) => (x.classList.contains('acts-on') ? i : -1)).filter((i) => i >= 0), [4]);
  tab.all('.msg')[4].querySelector('.bubble').click();
  assert.equal(tab.all('.acts-on').length, 0);
});
