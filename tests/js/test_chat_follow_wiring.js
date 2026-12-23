// How the main chat (app.js) and the Team chat (teams.js) use chat-follow.js: someone reading higher
// up is never dragged down, and whoever is at the end keeps seeing the newest message.
//
//     node tests/js/test_chat_follow_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { napTruoc } = require('./_thu_tu_nap');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const app = read('app.js');
const teams = read('teams.js');
const css = read('style.css');
const cases = [];
const check = (label, body) => cases.push([label, body]);
const between = (text, start, end) => {
  const at = text.indexOf(start);
  assert.ok(at >= 0, `not found: ${start}`);
  return text.slice(at, text.indexOf(end, at) + end.length);
};
const settle = () => new Promise((done) => setImmediate(done));

function fakeFollow(log, following = true) {
  return {
    grew: () => log.push('grew'),
    toBottom: () => log.push('toBottom'),
    release: () => log.push('release'),
    isFollowing: () => following,
    edit: (change) => {
      log.push('edit(');
      change();
      log.push(')');
    },
  };
}

check('main chat: gives the chat area, its messages, their buttons and their ids', () => {
  const made = between(app, 'const chatFollow = window.followChat(chatArea, {', '});');
  for (const part of ["message: '.msg'", "tools: '.tin-lam, .camxuc-tro'", "key: 'data-mid'", "id: 'moiTinNut'"])
    assert.ok(made.includes(part), part);
  assert.match(app, /const newMsgButton = chatFollow\.button;/);
});
check('main chat: own message or opened chat goes to the end, anything else is only announced', () => {
  const log = [];
  const stick = new Function('chatFollow', `${between(app, 'function stickToBottom(forced) {', '\n}\n')} return stickToBottom;`)(fakeFollow(log));
  stick();
  stick(true);
  assert.deepEqual(log, ['grew', 'toBottom']);
});
check('main chat: the button stays the last child and only comes with the first message', () => {
  const add = between(app, 'function appendToChat(elm) {', '\n}\n');
  assert.match(add, /newMsgButton\.parentNode !== chatArea\) chatArea\.appendChild\(newMsgButton\)/);
  assert.match(add, /chatArea\.insertBefore\(elm, olderAnchor \|\| newMsgButton\)/);
});
check('nothing else in the main chat sets its scroll position', () => {
  assert.ok(!/chatArea\.scroll(Top|To|By|IntoView)\b/.test(app));
  assert.ok(!/pinBottom|pinStopAt|scrollCtl/.test(app));
});

function repaint(isUpdate, following) {
  const log = [];
  const noop = () => {};
  const env = {
    chatFollow: fakeFollow(log, following),
    rebuildChatView: () => log.push('draw'),
    stickToBottom: (forced) => log.push(forced ? 'end' : 'grew'),
    hideSuggest: noop, saveSession: noop, syncBusyUi: noop, announceSessions: noop, reportClientError: assert.fail,
    window: {}, chatLog: [], openedSnapshot: null,
  };
  const names = Object.keys(env);
  new Function(...names, `${between(app, 'function repaintSession(', '\n}\n')} return repaintSession;`)(
    ...names.map((name) => env[name]),
  )('s1', { messages: [] }, 1, isUpdate);
  return log;
}
check('opening a chat draws it as one edit and lands at the end', () => {
  assert.deepEqual(repaint(false, false), ['edit(', 'draw', ')', 'end']);
});
check('the fresh copy of an opened chat does not pull down who has scrolled up meanwhile', () => {
  assert.deepEqual(repaint(true, false), ['edit(', 'draw', ')']);
  assert.deepEqual(repaint(true, true), ['edit(', 'draw', ')', 'end']);
});
check('F5 rebuilds the kept chat inside one edit, then goes to the end once', () => {
  const f5 = between(app, 'function reloadSession(', '\n}\n');
  assert.match(f5, /chatFollow\.edit\(\(\) => chatLog\.forEach\(/);
  assert.equal(f5.split('stickToBottom(true)').length, 2);
});

check('older messages, and the row that asks for them, go in inside one edit', async () => {
  const log = [];
  const snap = { sid: 's1', con: true, ts: 5, id: 9, brain: 'b' };
  const env = {
    log, snap, chatFollow: fakeFollow(log), window: { t: (key) => key }, MSGS_PER_PAGE: 30,
    fetch: async () => ({ json: async () => ({ messages: [{ ts: 1, id: 2 }], has_more: true }) }),
    outsideAlpine: (fn) => fn(), drawSafely: (fn) => fn(), drawStoredMsg: () => log.push('draw') && {},
    showOlderPrompt: () => log.push('older row'), saveSession: () => {}, removeOlderPrompt: () => {}, chatTop: () => null,
  };
  await new Function('env', `const { log, snap, chatFollow, window, MSGS_PER_PAGE, fetch, outsideAlpine, drawSafely,
      drawStoredMsg, showOlderPrompt, saveSession, removeOlderPrompt, chatTop } = env;
    let oldestMsgEl = snap, activeSid = 's1', olderPrompt = null, olderAnchor = null, insertingOlder = false, chatLog = [];
    ${between(app, 'async function loadEarlierMsgs() {', '\n}\n')} return loadEarlierMsgs();`)(env);
  assert.deepEqual(log, ['edit(', 'draw', 'older row', ')']);
  assert.deepEqual([snap.ts, snap.id, snap.con, snap.dangTai], [1, 2, true, false]);
});

check('every jump to another message stops following first', () => {
  assert.match(app, /hold: \(\) => chatFollow\.release\(\),/);
  // The message tools (pins, outline, quoted passages) let go through chat-kit.js, in one place.
  assert.match(app, /stopFollowing: \(\) => chatFollow\.release\(\),/);
  const order = (text, start, scroll) => {
    const body = text.slice(text.indexOf(start));
    const held = body.search(/(NaotaSessions|sessions)\.hold\(\)/);
    assert.ok(held > 0 && held < body.indexOf(scroll), start);
  };
  const kitScroll = between(read('chat-kit.js'), 'function scrollTo(box, top, smooth) {', '\n  }\n');
  const letGo = kitScroll.indexOf('host.stopFollowing');
  assert.ok(letGo > 0 && letGo < kitScroll.indexOf('box.scrollTo('), 'chat-kit.js scrollTo');
  for (const name of ['chat-outline.js', 'chat-pins.js', 'quote-jump.js'])
    assert.match(read(name), /K\.(scrollTo|reveal)\(/, name);
  order(read('chat-search-jump.js'), 'if (!marked) {', 'flash(target)');
  const jumps = teams.split("scrollIntoView({ block: 'center'").slice(0, -1);
  assert.equal(jumps.length, 3);
  for (const before of jumps) assert.match(before.slice(-220), /state\.scroll\.release\(\);/);
});

// fetchMessages of teams.js with a fake server; returns what renderMessages was asked for.
function teamLoader() {
  const drawn = [];
  const state = { activeId: 't1', filterTask: '', jumped: null, shownView: 't1|', msgs: [], taskTitles: {} };
  const env = {
    state, drawn,
    request: async () => ({ code: 200, j: { messages: [{ id: 1, ts: 1 }], has_more: false } }),
    teamPath: (rest) => rest, qv: String, showError: assert.fail, renderFilterbar: () => {},
    renderMessages: (toEnd) => drawn.push(toEnd),
  };
  const load = new Function('env', `const { state, request, teamPath, qv, showError, renderFilterbar, renderMessages } = env;
    ${between(teams, '\tfunction fetchMessages(olderList) {', '\n\t}\n')} return fetchMessages;`)(env);
  return { state, drawn, load };
}
check('Team chat: reloading what is on screen keeps the place; another view opens at the end', async () => {
  const { state, drawn, load } = teamLoader();
  await load(false); // back after a while, reconnected, a decision taken
  await load(true); // an older page
  state.filterTask = 'job1';
  await load(false);
  await load(false);
  state.filterTask = '';
  await load(false);
  state.shownView = ''; // scrollToMsg showed an old page
  await load(false);
  assert.deepEqual(drawn, [false, false, true, false, true, true]);
  assert.match(between(teams, 'function scrollToMsg(', '\n\t}\n'), /state\.shownView = '';/);
});
check('Team chat: opening a team goes to the end once, not again when its data arrives', () => {
  const open = between(teams, "state.shownView = ident + '|' + state.filterTask;", 'topUpOlder();');
  assert.match(open, /renderAll\(true\);\s*loadCount\.then\([\s\S]*renderAll\(false\);/);
  assert.equal(open.split('renderAll(true)').length, 2);
});
check('Team chat: selectors, message ids, and a clean stop when the page is drawn again', () => {
  const made = between(teams, 'state.scroll = window.followChat(boxEl, {', '});');
  for (const part of ["message: '.doi-tin'", "tools: '.doi-hacts, .tm-rx'", "key: 'data-mid'", "className: 'nt-new-msg tm-new-msg'"])
    assert.ok(made.includes(part), part);
  assert.match(between(teams, '\tfunction render(node) {', 'shellEl();'), /state\.scroll\.destroy\(\);/);
});
check('Team chat: a redraw is one edit, keeps the button last, and only a new message is announced', () => {
  const draw = between(teams, '\tfunction renderMessages(', '\n\t}\n');
  assert.match(draw, /if \(state\.scroll\) state\.scroll\.edit\(redraw\);\s*else redraw\(\);/);
  assert.match(draw, /boxEl\.lastChild !== state\.scroll\.button\)\s*boxEl\.appendChild\(state\.scroll\.button\)/);
  assert.match(draw, /if \(stickToBottom && state\.scroll\) state\.scroll\.toBottom\(\);/);
  assert.ok(!/scrollTop\s*=/.test(draw + between(teams, '\tfunction nextRevealStep(', '\n\t}\n')));
  assert.match(teams, /if \(idx < 0 && state\.scroll\) state\.scroll\.grew\(\);/);
  assert.equal(teams.split('state.scroll.grew()').length, 2);
});

check('CSS: a round button stuck to the end of the list, a pill when something is new', () => {
  const rule = (selector) => between(css, `${selector} {`, '}');
  const plain = rule('#moiTinNut, .nt-new-msg');
  for (const part of ['position: sticky', 'bottom: 6px', 'display: none', 'flex: none', 'width: 32px', 'height: 32px', 'border-radius: 50%'])
    assert.ok(plain.includes(part), part);
  assert.match(rule('#moiTinNut.has-new, .nt-new-msg.has-new'), /width: auto[\s\S]*var\(--accent\)/);
  assert.match(rule('#moiTinNut.show, .nt-new-msg.show'), /display: inline-flex/);
});
check('main chat: while a new message rises into place, the chat is looked at on every frame', () => {
  assert.match(css, /@keyframes fadeIn \{\s*0% \{ opacity: 0; transform: translateY\(6px\)/);
  assert.ok(!/\n\.transcript \{[^}]*padding-bottom/.test(css), 'no visible room at the end');
  let now = 0;
  let looks = 0;
  let frames = [];
  let start;
  const env = {
    chatArea: { addEventListener: (type, fn) => (start = type === 'animationstart' && fn) },
    chatFollow: { isFollowing: () => (looks += 1) },
    performance: { now: () => now },
    requestAnimationFrame: (fn) => frames.push(fn),
  };
  const names = Object.keys(env);
  new Function(...names, between(app, 'let riseEndsAt = 0;', '\nfunction watchRise() {') .replace('\nfunction watchRise() {', '') +
    between(app, 'function watchRise() {', '\n}\n'))(...names.map((name) => env[name]));
  now = 1000;
  start({ animationName: 'spin' });
  assert.equal(frames.length, 0);
  start({ animationName: 'fadeIn' });
  start({ animationName: 'fadeIn' });
  assert.equal(frames.length, 1, 'one loop, however many messages');
  while (frames.length) {
    now += 16;
    frames.splice(0).forEach((fn) => fn());
  }
  assert.ok(now >= 1200 && looks >= 12, 'covers the whole 0.2 s');
  assert.ok(now < 1400, 'then stops');
});
check('loaded before both chats, words in both languages, the former module is gone', () => {
  assert.ok(napTruoc('chat-follow.js', ['app.js', 'teams.js']));
  assert.ok(!/NaotaChatScroll|chat-scroll/.test(app + teams + css + read('index.html')));
  for (const file of ['i18n/vi.json', 'i18n/en.json']) {
    const words = JSON.parse(read(file));
    for (const key of ['app.new_msg', 'app.new_msg_title', 'app.scroll_bottom']) assert.ok(words[key], key);
  }
});

(async () => {
  let failed = 0;
  for (const [label, body] of cases) {
    try {
      await body();
      await settle();
      console.log(`ok   ${label}`);
    } catch (err) {
      failed += 1;
      console.log(`FAIL ${label}: ${err.stack}`);
    }
  }
  process.exit(failed ? 1 : 0);
})();
