// How the main chat (chat-wiring.js and the chat pane) and the Team chat (teams.js) use chat-follow.js: someone reading higher
// up is never dragged down, and whoever is at the end keeps seeing the newest message.
//
//     node tests/js/test_chat_follow_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { napTruoc } = require('./_thu_tu_nap');
const { createWindow, createClock, createStore, Event } = require('./chat_frame_kit.js');
const { wire, wiredTab } = require('./chat_wiring_kit.js');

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

const barePage = () => createWindow({ clock: createClock(1e12), storage: createStore(), session: createStore() });

check('main chat: gives the chat area, its messages, their buttons and their ids', () => {
  const win = barePage();
  const { followed, hosts } = wire(win);
  assert.equal(followed.area, win.document.getElementById('chatArea'));
  assert.deepEqual(followed.options, { message: '.msg', tools: '.tin-lam, .camxuc-tro', key: 'data-mid', id: 'moiTinNut' });
  assert.equal(hosts.scroll.button().id, 'moiTinNut');
});

// A chat over the real orders to chat-follow.js; `log` holds them in the order they came.
async function followed(seed = 4) {
  const tab = await wiredTab({ use: ['scroll'] });
  tab.server.seed('s1', seed);
  const { log } = tab.wiring;
  const during = async (work) => { log.length = 0; await work(); await tab.tick(10); return log.slice(); };
  return { tab, log, during, open: (sid) => tab.win.NaotaSessions.open(sid) };
}
check('main chat: own message or opened chat goes to the end, anything else is only announced', async () => {
  const { tab, during, open } = await followed();
  assert.deepEqual((await during(() => open('s1'))).filter((x) => x === 'toBottom' || x === 'grew'), ['toBottom']);
  assert.ok((await during(() => tab.send('hỏi'))).includes('toBottom'));
  const answer = await during(() => { tab.server.say('s1', 'đáp'); tab.server.answer('s1', 'đáp xong'); });
  assert.ok(answer.includes('grew') && !answer.includes('toBottom'), answer.join());
});
check('main chat: the button stays the last child and only comes with the first message', async () => {
  const { tab, open } = await followed();
  const button = tab.wiring.hosts.scroll.button();
  assert.equal(tab.area.children.length, 0, 'an empty chat shows its invitation (:empty)');
  await tab.send('hỏi');
  assert.equal(tab.area.lastElementChild, button);
  tab.server.answer(tab.sid(), 'đáp');
  await tab.tick(10);
  await open('s1');
  await tab.send('nữa');
  assert.equal(tab.area.lastElementChild, button);
  await tab.win.NaotaSessions.new();
  assert.equal(tab.area.children.length, 0);
});
check('nothing else in the main chat sets its scroll position', () => {
  assert.ok(!/chatArea\.scroll(Top|To|By|IntoView)\b/.test(app));
  const pane = ['base', 'blocks', 'link', 'outbox', 'records', 'view', 'room', 'turns', 'sender', 'intake', 'history', 'actions', 'composer', 'frame', 'wiring'];
  for (const name of pane) assert.ok(!/\.scroll(To|By|IntoView)\(|\.scrollTop\s*[-+]?=[^=]/.test(read(`chat-${name}.js`)), name);
});
check('the fresh copy of an opened chat is one edit and does not pull down who has scrolled up meanwhile', async () => {
  const { tab, during, open } = await followed();
  await open('s1');
  tab.server.add('s1', 'assistant', 'tin mới');
  const orders = await during(() => tab.cx.history.catchUp('s1'));
  assert.equal(tab.answers().pop(), 'tin mới');
  assert.deepEqual(orders, ['edit(', ')', 'grew']);
});
check('F5 rebuilds the kept chat inside one edit, then goes to the end once', async () => {
  const { tab, open } = await followed();
  await open('s1');
  tab.server.down(); // nothing newer comes in
  const again = await tab.reload();
  assert.equal(again.lines().length, 4);
  assert.deepEqual(again.wiring.log.filter((x) => x !== 'grew'), ['edit(', ')', 'toBottom']);
});
check('older messages, and the row that asks for them, go in inside one edit', async () => {
  const { tab, during, open } = await followed(200);
  await open('s1');
  const before = tab.lines().length;
  const orders = await during(() => tab.win.NaotaSessions.older());
  assert.ok(tab.lines().length > before && tab.area.firstChild.className === 'cu-seed');
  assert.deepEqual(orders, ['edit(', ')']);
});

check('every jump to another message stops following first', () => {
  // The message tools (pins, outline, quoted passages) let go through chat-kit.js, in one place.
  const { tools, log, hosts } = wire(barePage());
  tools.stopFollowing();
  hosts.scroll.release(); // what NaotaSessions.hold() calls
  assert.deepEqual(log, ['release', 'release']);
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
  let frames = [];
  const win = barePage();
  const { log } = wire(win, { globals: { performance: { now: () => now }, requestAnimationFrame: (fn) => frames.push(fn) } });
  const start = (more) => win.document.getElementById('chatArea').dispatchEvent(new Event('animationstart', more));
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
  assert.ok(now >= 1200 && log.filter((x) => x === 'look').length >= 12, 'covers the whole 0.2 s');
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
