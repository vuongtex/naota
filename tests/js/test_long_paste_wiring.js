// How the two chats use long-paste.js: the main chat (chat-wiring.js, attach-tray.js) and the Team chat (teams.js).
//
//     node tests/js/test_long_paste_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { napTruoc } = require('./_thu_tu_nap');
const { Event } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const app = read('app.js');
const teams = read('teams.js');
const cases = [];
const check = (label, body) => cases.push([label, body]);
const between = (text, start, end) => {
  const at = text.indexOf(start);
  assert.ok(at >= 0, `not found: ${start}`);
  return text.slice(at, text.indexOf(end, at) + end.length);
};
const settle = () => new Promise((done) => setImmediate(done));

// Pastes into a chat pane. `answer` is what long-paste.js replies.
async function mainChat(answer) {
  const seen = { files: [], asked: null };
  const tab = await wiredTab({
    use: ['paste'],
    parts: { askLongPaste: (request) => ((seen.asked = request), answer) },
    hosts: { upload: { send: async (job) => { seen.files.push(job.file); return { answered: false, failure: 'offline' }; } } },
  });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  const chatInput = tab.$('chatInput');
  const paste = async (target, text, files = []) => {
    const ev = new Event('paste', { bubbles: true, clipboardData: { files, getData: () => text } });
    target.dispatchEvent(ev);
    await tab.tick(0);
    return ev.defaultPrevented;
  };
  return { seen, tab, chatInput, paste };
}

check('main chat: a moderate paste is left to the browser, so Ctrl+Z works', async () => {
  const page = await mainChat(null);
  assert.equal(await page.paste(page.chatInput, 'hello'), false);
  assert.equal(page.seen.asked.text, 'hello');
  assert.equal(page.seen.asked.box, page.chatInput);
});
check('main chat: a long paste is held back, and the .txt goes through the normal upload', async () => {
  const page = await mainChat(Promise.resolve('file'));
  assert.equal(await page.paste(page.chatInput, 'long'), true);
  const txt = { name: 'van-ban-dan.txt', type: 'text/plain', size: 4 };
  page.seen.asked.attach(txt);
  await page.tab.tick(0);
  assert.deepEqual(page.seen.files, [txt]);
});
check('main chat: another conversation opened meanwhile gets nothing', async () => {
  const page = await mainChat(Promise.resolve('cancel'));
  await page.paste(page.chatInput, 'long');
  assert.equal(page.seen.asked.isCurrent(), true);
  await page.tab.win.NaotaSessions.open('b', null, { empty: true });
  assert.equal(page.seen.asked.isCurrent(), false);
});
check('main chat: other boxes and pasted files never reach the question', async () => {
  const page = await mainChat(Promise.resolve('inline'));
  const photo = { name: 'photo.png', type: 'image/png', size: 5 };
  await page.paste(page.tab.$('fileInput'), 'long');
  await page.paste(page.chatInput, '', [photo]);
  assert.equal(page.seen.asked, null);
  assert.deepEqual(page.seen.files, [photo]);
});

check('Team chat: a composer redraw asked for while the question is open waits for the answer', async () => {
  const seen = { redraws: 0, asked: null };
  let answer;
  const box = () => ({ value: 'abc', selectionStart: 2, selectionEnd: 3, focus() { doc.activeElement = this; },
    setSelectionRange(a, b) { this.range = [a, b]; }, classList: { contains: (c) => c === 'doi-o' } });
  let field = box();
  const doc = { activeElement: field };
  const composer = { hidden: false };
  const env = {
    document: doc,
    window: { askLongPaste: (request) => ((seen.asked = request), new Promise((done) => (answer = done))) },
    state: {
      activeId: 't1', team: { status: 'open' },
      el: { querySelector: (sel) => (sel === '.doi-o' ? field : composer) },
    },
    addAttachments: (list) => (seen.files = list),
    drawn: () => { seen.redraws += 1; field = box(); },
  };
  const guard = between(teams, 'function renderComposer() {', 'boxEl.hidden = !state.team;');
  const page = new Function('env', `let { document, window, state, addAttachments, drawn } = env;
    ${guard} drawn(); }
    ${between(teams, 'function attachAllowed() {', '\n\t}\n')}
    ${between(teams, 'function handlePaste(ev) {', '\n\t}\n')}
    ${between(teams, 'function redrawComposerInPlace() {', '\n\t}\n')}
    return { handlePaste, renderComposer };`)(env);
  const ev = { target: field, prevented: 0, stopped: 0, preventDefault() { this.prevented += 1; },
    stopPropagation() { this.stopped += 1; }, clipboardData: { items: [], getData: () => 'long' } };
  page.handlePaste(ev);
  assert.deepEqual([ev.prevented, ev.stopped], [1, 1]);
  const before = field;
  page.renderComposer(); // an upload finished
  assert.equal(seen.redraws, 0);
  assert.equal(seen.asked.box, before);
  assert.equal(seen.asked.isCurrent(), true);
  seen.asked.attach('txt');
  assert.deepEqual(seen.files, ['txt']);
  answer('inline');
  await settle();
  assert.equal(seen.redraws, 1);
  assert.equal(doc.activeElement, field);
  assert.deepEqual(field.range, [2, 3]);
  page.renderComposer();
  assert.equal(seen.redraws, 2, 'and redraws work as usual afterwards');

  page.handlePaste({ ...ev, target: field });
  env.state.activeId = 't2';
  assert.equal(seen.asked.isCurrent(), false);
  page.renderComposer();
  assert.equal(seen.redraws, 3, 'another team is drawn at once');
  answer('cancel');
  await settle();
  assert.equal(seen.redraws, 3);
});

check('the page loads it before both chats, and nothing is left of the former dialog', () => {
  assert.ok(napTruoc('long-paste.js', ['chat-wiring.js', 'app.js', 'teams.js']));
  assert.match(read('index.html'), /<link rel="stylesheet" href="\/static\/long-paste\.css\?v=/);
  assert.ok(!/nt-paste-|NaotaPaste/.test(app + teams + read('style.css') + read('index.html')));
});
check('its words exist in both languages, with the two numbers in the note', () => {
  for (const file of ['i18n/vi.json', 'i18n/en.json']) {
    const words = JSON.parse(read(file));
    for (const part of ['title', 'note', 'preview', 'cancel', 'attach', 'inline'])
      assert.ok(words[`paste.${part}`], `${file} paste.${part}`);
    assert.match(words['paste.note'], /\{chars\}[\s\S]*\{lines\}/);
  }
});

(async () => {
  let failed = 0;
  for (const [label, body] of cases) {
    try {
      await body();
      console.log(`ok   ${label}`);
    } catch (err) {
      failed += 1;
      console.log(`FAIL ${label}: ${err.stack}`);
    }
  }
  process.exit(failed ? 1 : 0);
})();
