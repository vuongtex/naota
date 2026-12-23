// The message tools (chat-kit.js and the files after it) as the app uses them: load order, words, the
// calls from chat-wiring.js and teams.js (the Chatbot page: test_inbox_wiring.js), and records saved by earlier versions.
//
//     node tests/js/test_message_tools_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createWindow, createClock, createStore } = require('./chat_frame_kit.js');
const { wire, wiredTab } = require('./chat_wiring_kit.js');

const D = path.join(__dirname, '../../dashboard');
const read = (name) => fs.readFileSync(path.join(D, name), 'utf8');
const teams = read('teams.js');
const index = read('index.html');
const VI = JSON.parse(read('i18n/vi.json'));
const EN = JSON.parse(read('i18n/en.json'));
const UNIT = [
  'chat-kit', 'message-text', 'enter-key', 'message-actions', 'quote-jump', 'reaction-core', 'reaction-view',
  'chat-reactions', 'message-gestures', 'hold-sheet', 'pin-bar', 'chat-pins', 'chat-outline',
];
const cases = [];
const check = (label, body) => cases.push([label, body]);
const between = (text, start, end) => {
  const at = text.indexOf(start);
  assert.ok(at >= 0, `not found: ${start}`);
  return text.slice(at, text.indexOf(end, at) + end.length);
};

check('all thirteen files load in order, before the pages that use them; the CSS after console.css', () => {
  const at = (name) => index.indexOf(`/static/${name}?v=`);
  let last = 0;
  for (const name of UNIT) {
    assert.ok(at(name + '.js') > last, name);
    last = at(name + '.js');
  }
  assert.ok(at('i18n/index.js') < at('chat-kit.js') && last < at('app.js'));
  assert.ok(at('console.css') < at('message-tools.css') && at('console.css') < at('chat-nav.css'));
  for (const old of ['chat-acts.js', 'chat-quote.js', 'reactions.js', 'msg-press.js', 'msg-swipe.js', 'chat-marks.js'])
    assert.ok(at(old) < 0 && !fs.existsSync(path.join(D, old)), old);
});

check('every word the files ask for is in vi and en, with the same blanks', () => {
  const used = new Set();
  for (const name of UNIT)
    for (const found of read(name + '.js').matchAll(/'((?:nmsg|nnav|cact|pin)\.[\w.]+)'/g)) used.add(found[1]);
  const blanks = (text) => (text.match(/\{\w+\}/g) || []).sort().join();
  assert.ok(used.size > 60, String(used.size));
  for (const key of used) {
    assert.ok(VI[key] && EN[key], key);
    assert.equal(blanks(VI[key]), blanks(EN[key]), key);
  }
  assert.equal(VI['nnav.pins_more'].replace('{n}', 2), '+2 ghim');
  assert.match(VI['nmsg.react_undo'], /\{name\}/);
  assert.match(VI['nmsg.react_refused'], /\{reason\}/);
  assert.match(VI['nnav.tick_pinned'], /\{text\}/);
});

check('six reactions: the values stored since the first version', () => {
  const C = require(path.join(D, 'reaction-core.js'));
  assert.deepEqual(C.list().map((r) => r.value), ['like', 'love', 'haha', 'wow', 'sad', 'angry']);
  // A record 1.177.0 kept in localStorage: the whole server row, not just the value.
  const kept = { value: 'like', reasons: [], axis: '', comment: '', stale: false, status: 'received', status_reason: '', source_kind: 'owner', revision: 1, updated_at: 1798039776.7753026 };
  assert.equal(C.valueOf(kept), 'like');
  assert.equal(C.cornerNext(kept), 'none');
  assert.equal(C.valueOf(null), '');
});

check('a message stored by 1.177.0 with a quoted passage opens as a quote and the words', () => {
  const T = require(path.join(D, 'message-text.js'));
  const stored = '> **Lụa** 120k\n>\n> Vải mềm\n\ncòn mấy mét?';
  assert.deepEqual(T.splitQuote(stored), { quote: '**Lụa** 120k\n\nVải mềm', rest: 'còn mấy mét?' });
  assert.equal(T.composeQuote('**Lụa** 120k\r\n\r\n\r\nVải mềm', 'còn mấy mét?'), stored);
  assert.ok(T.composeQuote('từ '.repeat(500), '').endsWith(' …'));
});

// A chat pane whose reactions are a list of what chat-reactions.js was told.
async function reactingTab(o) {
  const told = [];
  const note = (name) => (...given) => told.push([name, ...given]);
  const names = ['bubbleDone', 'turnDone', 'onTurnSaved', 'onReaction', 'onAgentReaction', 'refresh'];
  const api = Object.fromEntries(names.map((name) => [name, note(name)]));
  let tab = null;
  api.register = (el, rec, options) => told.push(['register', rec.role, rec.text, options, tab && tab.win.NaotaSessions.current()]);
  tab = await wiredTab({ use: ['reactions'], parts: { NaotaChatReactions: { create: () => api } }, ...o });
  return { tab, told, calls: (name) => told.filter((one) => one[0] === name).map((one) => one.slice(1)) };
}

check('main chat: every way a message appears is registered with its record, in the chat it belongs to', async () => {
  const { tab, told, calls } = await reactingTab();
  const kept = { fresh: true, saved: true };
  const texts = () => calls('register').map((one) => one[1]);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(10);
  assert.deepEqual(calls('register').map((one) => one.slice(0, 3)), [['user', 'chào', kept], ['naota', 'dạ', kept]]);

  tab.server.seed('dai', 60);
  told.length = 0;
  await tab.win.NaotaSessions.open('dai');
  assert.equal(texts().length, 40);
  assert.ok(calls('register').every((one) => one[3] === 'dai'), 'the open chat is known before its messages are drawn');
  await tab.win.NaotaSessions.older();
  assert.equal(texts().length, 60);

  tab.server.down();
  const again = await tab.reload();
  assert.equal(again.lines().length, 60);
  assert.equal(texts().length, 120, 'drawn again from this browser');
});
check('main chat: a line about a memory is registered as not saved', () => {
  const win = createWindow({ clock: createClock(1e12), storage: createStore(), session: createStore() });
  let options = null;
  const { hosts } = wire(win, { parts: { NaotaChatReactions: { create: () => ({ register: (el, rec, o) => { options = o; } }) } } });
  const el = win.document.createElement('div');
  el.className = 'msg msg-naota tin-nho';
  hosts.reactions.attach(el, {});
  assert.deepEqual(options, { fresh: true, saved: false });
});

check('main chat: live packets reach the reactions, and a turn that answers twice keeps its id', async () => {
  const { tab, calls } = await reactingTab();
  await tab.send('chào');
  const sid = tab.sid();
  const all = (type, more) => tab.server.all({ type, session_id: sid, ...more });
  all('response', { content: 'dạ' });
  const [chat, el, rec] = calls('bubbleDone')[0];
  assert.deepEqual([chat, el, rec.text], [sid, tab.all('.msg-naota')[0], 'dạ']);
  all('turn_saved', { message_id: 44, content_sha: 'abc' });
  all('response', { content: 'dạ anh', replace: true });
  tab.server.end(sid);
  all('chat_reaction', { message_id: 44, reaction: null });
  all('chat_agent_reaction', { message_id: 43 });
  await tab.tick(0);
  assert.equal(calls('onTurnSaved')[0][0].message_id, 44);
  assert.equal(calls('onReaction')[0][0].type, 'chat_reaction');
  assert.equal(calls('onAgentReaction')[0][0].message_id, 43);
  assert.deepEqual(calls('turnDone'), [[sid]]);
  assert.deepEqual([rec.text, rec.mid, rec.sha], ['dạ anh', 44, 'abc']);
  assert.equal(JSON.parse(tab.storage.getItem('naota.session.v1')).convo.pop().mid, 44);
});

check('main chat: loading older messages says "no more" and "did not load" apart', async () => {
  const tab = await wiredTab();
  const { loadOlder, hasOlder } = tab.wiring.tools;
  tab.server.seed('dai', 60);
  await tab.win.NaotaSessions.open('dai');
  tab.server.web = false;
  await assert.rejects(loadOlder());
  tab.server.web = true;
  assert.equal(await loadOlder(), true);
  while (hasOlder()) await loadOlder();
  assert.equal(await loadOlder(), false);
});

check('Team: the owner’s long words fold, a remembered open one stays open, the quote does not count', () => {
  const TM = require(path.join(D, 'teams.js'));
  const long = Array.from({ length: 11 }, (x, i) => 'dòng ' + i).join('\n');
  const html = (content, context) => TM.messageHtml({ id: 8, author_kind: 'owner', content, meta: {} }, Object.assign({ members: [] }, context));
  assert.match(html(long), /class="tm-text utext clamped"/);
  assert.match(html(long), /gon2-them/);
  assert.ok(!html(long, { unclamped: { 8: true } }).includes('clamped'));
  assert.ok(!html('ngắn').includes('gon2-them'));
  assert.ok(!html('> ' + long.replace(/\n/g, '\n> ') + '\n\nngắn').includes('gon2-them'));
  assert.match(read('console.css'), /\.tm-msg-owner \.tm-text\.utext\.clamped \{ display: -webkit-box; -webkit-line-clamp: 10;/);
});

check('Team: copying gives the answer without hidden blocks, the owner’s words without the quote', () => {
  const TM = require(path.join(D, 'teams.js'));
  assert.equal(TM.copyTextOf({ author_kind: 'owner', content: '> Lan: cũ\n\nmới' }), 'mới');
  assert.match(between(teams, 'function copyMessage(', '\n\t}\n'), /acts\.copy\(textVal\)/);
});

check('Team: gestures, hover and Enter are taken away on leaving', () => {
  const leave = between(teams, '\tfunction leave() {', '\n\t}\n');
  for (const part of ['state.ungesture();', 'state.unreact();', 'state.enterWatch.dispose();']) assert.ok(leave.includes(part), part);
  assert.match(teams, /msgEl\.classList\.contains\('is-sheet'\) \|\|\s*msgEl\.classList\.contains\('tm-msg-pending'\)/);
});

check('touch screens: held messages are not selected by the phone, fields still are', () => {
  const css = read('style.css');
  assert.match(css, /@media \(hover: none\), \(pointer: coarse\) \{\s*\.doi-tin, \.hthoai-tin \{ -webkit-user-select: none;/);
  assert.match(css, /\.doi-tin :is\(input, textarea, \[contenteditable\]\) \{ -webkit-user-select: text;/);
  assert.match(css, /html \{[^}]*text-size-adjust: 100%/);
});

check('the edit-mode fold button stays above the outline', () => {
  const z = (text, rule) => Number(/z-index: ?(\d+)/.exec(between(text, rule, '}'))[1]);
  assert.ok(z(read('chat-nav.css'), '.nnav-anchor {') < z(read('console.js'), '.cedit-thu-btn{ display:flex;'));
});

(async () => {
  let failed = 0;
  for (const [label, body] of cases) {
    try {
      await body();
      console.log('ok   ' + label);
    } catch (error) {
      failed += 1;
      console.log('FAIL ' + label + ': ' + String(error.stack || error).slice(0, 600));
    }
  }
  console.log(failed ? `\n${failed} FAIL` : '\nOK - test_message_tools_wiring');
  process.exit(failed ? 1 : 0);
})();
