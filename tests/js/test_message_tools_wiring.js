// The message tools (chat-kit.js and the files after it) as the app uses them: load order, words, the
// calls from app.js, teams.js and conversations.js, and records saved by earlier versions.
//
//     node tests/js/test_message_tools_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const D = path.join(__dirname, '../../dashboard');
const read = (name) => fs.readFileSync(path.join(D, name), 'utf8');
const app = read('app.js');
const teams = read('teams.js');
const inbox = read('conversations.js');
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

check('main chat: every way a message appears is registered with its record', () => {
  for (const [name, end] of [['async function loadEarlierMsgs() {', '\n}\n'], ['function rebuildChatView(', '\n}\n']])
    assert.match(between(app, name, end), /drawStoredMsg\(msg, /, name);
  const stored = between(app, 'function drawStoredMsg(', '\n}\n');
  assert.equal((stored.match(/chatReactions\.register\(elm, record, \{/g) || []).length, 2);
  assert.ok(stored.includes("saved: !elm.classList.contains('tin-nho')"));
  const reload = between(app, 'function reloadSession() {', '\n}\n');
  assert.match(reload, /chatReactions\.register\(userEl, run\)/);
  assert.match(reload, /chatReactions\.register\(elm, run, \{ saved: /);
  assert.match(between(app, 'function logTurn(', '\n}\n'), /if \(speaker === 'user'\) bindOwnerRecord\(/);
  assert.match(between(app, 'function paintUnacked(', '\n}\n'), /chatReactions\.register\(elm, record, \{ fresh: true \}\)/);
});

check('main chat: the open chat is known before its messages are drawn', () => {
  const body = between(app, 'function rebuildChatView(', '\n}\n');
  assert.ok(body.indexOf('activeSid = sessId') < body.indexOf('drawStoredMsg('));
});

check('main chat: live packets reach the reactions, and a turn that answers twice keeps its id', () => {
  assert.match(app, /pkt\.type === 'turn_saved'\) chatReactions\.onTurnSaved\(pkt\);\s*else chatReactions\.onReaction\(pkt\);/);
  assert.match(app, /chatReactions\.onAgentReaction\(pkt\);/);
  assert.match(app, /chatReactions\.turnDone\(chatId\);/);
  const calls = [];
  const wait = new Function('saveSession', 'chatReactions', `${between(app, 'function awaitMessageId(', '\n}\n')} return awaitMessageId;`)(
    () => calls.push('save'), { bubbleDone: (...given) => calls.push(given[0]) });
  const record = {};
  wait('s1', { dataset: { mid: '44' }, _jr: { entry: { sha: 'abc' } } }, record);
  assert.deepEqual([record.mid, record.sha, calls.join()], [44, 'abc', 'save,s1']);
  wait('s1', null, record);
  assert.equal(calls.length, 2);
});

check('main chat: loading older messages says "no more" and "did not load" apart', async () => {
  const make = (snap, load) => new Function('env', `let oldestMsgEl = env.snap; const loadEarlierMsgs = env.load; return ({ ${between(app, 'async loadOlder() {', '\n\t},')} }).loadOlder;`)({ snap, load });
  const last = { id: 5, con: true };
  assert.equal(await make(last, async () => { last.con = false; })(), false);
  const more = { id: 5, con: true };
  assert.equal(await make(more, async () => { more.id = 2; })(), true);
  await assert.rejects(make({ id: 5, con: true }, async () => {})());
  assert.equal(await make(null, async () => {})(), false);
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

check('Chatbot page: what a pin says, by the kind of message', () => {
  const media = {
    phanTich: (pin) => ({ anh: pin.photo || '', file: pin.file ? { ten: pin.file } : null, chu: pin.text || '' }),
    tomTat: (text) => text,
  };
  const words = new Function('window', `${between(inbox, 'function pinWords(pin) {', '\n\t}\n')} return pinWords;`)({ NaotaHtMedia: media, t: (k) => k });
  assert.deepEqual(words({ photo: 'x.jpg', text: 'mẫu này' }), { kind: 'image', text: 'mẫu này' });
  assert.deepEqual(words({ file: 'gia.pdf' }), { kind: 'file', text: 'gia.pdf' });
  assert.deepEqual(words({ text: '', message_type: 'audio' }), { kind: 'voice', text: '' });
  assert.deepEqual(words({ text: '', message_type: 'sticker' }), { kind: 'file', text: '' });
  assert.deepEqual(words({ text: 'còn hàng', message_type: 'text' }), { kind: 'text', text: 'còn hàng' });
});

check('Chatbot page: the bar comes with the thread, the poll redraws it only on a change', () => {
  assert.match(between(inbox, 'function pinBarSlot() {', '\n\t}\n'), /pinBar\.html\(pinState\(\)\)/);
  const draw = between(inbox, 'function drawPins() {', '\n\t}\n');
  assert.match(draw, /if \(!window\.NaotaPinBar\.update\(barEl, pinState\(\)\) \|\| !msgsEl\) return;/);
  const wire = between(inbox, 'function wirePins(threadEl) {', '\n\t}\n');
  assert.ok(wire.indexOf('drawPins();') < wire.indexOf('_pinsBound'));
  for (const hook of ['data-pin-go', 'ghim-them', 'ghim-less', 'data-pin-menu', 'data-pin-act']) {
    assert.ok(wire.includes(hook), hook);
    assert.ok(read('pin-bar.js').includes(hook), hook);
  }
  assert.match(read('inbox-v5.css'), /animation: pb-flash 2s ease-out/);
  assert.match(read('chat-nav.css'), /@keyframes pb-flash \{/);
});

check('Chatbot page: reactions and system lines cannot be held', () => {
  const held = new Function(`${between(inbox, 'function heldMessage(node) {', '\n\t}\n')} return heldMessage;`)();
  const line = (...names) => ({ classList: { contains: (name) => names.includes(name) } });
  const on = (message) => held({ closest: () => message });
  const plain = line('hthoai-tin');
  assert.equal(on(plain), plain);
  assert.equal(on(line('hthoai-tin', 'hthoai-camxuc')), null);
  assert.equal(on(line('hthoai-tin', 'hethong')), null);
  assert.equal(on(null), null);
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
