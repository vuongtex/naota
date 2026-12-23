/*
 * File editors autosave, keep a local copy, and accept dictation.
 *
 * Background: while rewriting an email draft in the note editor, an accidental touchpad swipe sent
 * the browser Back and threw away everything typed since the last press of Save, more than once.
 * The request was Google Docs style autosave, a mic like the one in the chat box, and wrapped lines
 * instead of text running off to the right (scrolling back sideways is the swipe that went Back).
 *
 * Run: node tests/js/test_editor_autosave.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '..', '..');
const readRepo = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const { napTruoc } = require('./_thu_tu_nap.js');

const failed = [];
function check(name, passed, detail) {
  const extra = passed || detail === undefined ? '' : `  [${JSON.stringify(detail)}]`;
  console.log(`${passed ? 'ok   ' : 'FAIL '}${name}${extra}`);
  if (!passed) failed.push(name);
}

// ---------- a minimal browser: localStorage, hand-driven timers, input boxes ----------

const storage = {};
global.localStorage = {
  getItem: (key) => (key in storage ? storage[key] : null),
  setItem: (key, value) => {
    storage[key] = String(value);
  },
  removeItem: (key) => {
    delete storage[key];
  },
};

let fakeNow = 0;
const pendingTimers = [];
global.setTimeout = (fn, ms) => {
  const timer = { fn, at: fakeNow + (ms || 0), id: pendingTimers.length + 1 };
  pendingTimers.push(timer);
  return timer.id;
};
global.clearTimeout = (id) => {
  const timer = pendingTimers.find((entry) => entry.id === id);
  if (timer) timer.fn = null;
};

const nextTurn = () => new Promise((resolve) => setImmediate(resolve));

// Move the fake clock forward and fire due timers in time order, letting promises settle in between.
async function advance(ms) {
  fakeNow += ms;
  for (;;) {
    const due = pendingTimers
      .filter((timer) => timer.fn && timer.at <= fakeNow)
      .sort((left, right) => left.at - right.at);
    if (due.length === 0) break;
    const fn = due[0].fn;
    due[0].fn = null;
    fn();
    await nextTurn();
  }
  for (let round = 0; round < 5; round++) await nextTurn();
}

// A text box that only knows about 'input' listeners; type() replaces the value and fires them.
function makeTextBox(initial) {
  const inputListeners = [];
  return {
    value: initial,
    listeners: inputListeners,
    addEventListener(event, fn) {
      if (event === 'input') inputListeners.push(fn);
    },
    removeEventListener(_event, fn) {
      const index = inputListeners.indexOf(fn);
      if (index >= 0) inputListeners.splice(index, 1);
    },
    type(text) {
      this.value = text;
      [...inputListeners].forEach((fn) => fn());
    },
  };
}

const Autosave = require(path.join(ROOT, 'dashboard/editor-autosave.js'));
const draftKey = (fileKey) => Autosave.DRAFT_PREFIX + fileKey;

// Attach autosave to a box, wiring get/apply to it; extra options override the defaults.
function attachTo(textBox, fileKey, extra) {
  return Autosave.attach({
    key: fileKey,
    original: textBox.value,
    get: () => textBox.value,
    sources: [textBox],
    apply: (text) => {
      textBox.value = text;
    },
    ...extra,
  });
}

function checkPureHelpers() {
  const { hash, pickDraft } = Autosave;
  const now = 1e12;
  const oldDraft = (text, age) => ({ base: hash('old'), text, ts: now - age });
  check('hash: same text, same fingerprint', hash('Dear Team HR') === hash('Dear Team HR'));
  check('hash: one letter apart differs', hash('Dear Team HR') !== hash('Dear Team HQ'));
  check(
    'pickDraft: draft made from the file on disk comes back',
    pickDraft(oldDraft('old + new words', 1000), 'old', now) === 'old + new words',
  );
  check(
    'pickDraft: file changed since (Naota edited it) wins',
    pickDraft(oldDraft('old + new words', 1000), 'edited by Naota', now) === null,
  );
  check(
    'pickDraft: a week-old draft is dropped',
    pickDraft(oldDraft('x', 8 * 24 * 3600 * 1000), 'old', now) === null,
  );
  check(
    'pickDraft: same as the file is nothing to restore',
    pickDraft(oldDraft('old', 0), 'old', now) === null,
  );
  check(
    'pickDraft: junk in storage is ignored',
    pickDraft('nope', 'old', now) === null && pickDraft(null, 'old', now) === null,
  );
}

// Sections 2 to 5 share one editor on mail.md.
async function checkMainEditor() {
  const MAIL = 'b::mail.md';
  const saved = [];
  const statuses = [];
  let serverAccepts = true;
  const lastSave = () => saved[saved.length - 1];
  const mail = makeTextBox('Dear Team HR,');
  const editor = attachTo(mail, MAIL, {
    save: (content, opts) => {
      saved.push({ c: content, keepalive: !!(opts && opts.keepalive) });
      return Promise.resolve(serverAccepts);
    },
    onStatus: (status) => statuses.push(status),
  });

  // A pause in typing writes the file.
  check(
    'opening a file writes nothing',
    saved.length === 0 && statuses[statuses.length - 1] === 'idle',
  );
  mail.type('Dear Team HR, the board approved');
  check('typing marks it unsaved', editor.status() === 'dirty');
  await advance(600);
  check('a local copy is kept while typing', !!storage[draftKey(MAIL)]);
  check('no write while still inside the pause', saved.length === 0);
  await advance(Autosave.DELAY_MS);
  check(
    'the pause writes the file',
    saved.length === 1 && saved[0].c === 'Dear Team HR, the board approved',
    saved,
  );
  check(
    'then it shows Saved and drops the local copy',
    editor.status() === 'saved' && !storage[draftKey(MAIL)],
  );
  await advance(10000);
  check('nothing new, nothing written again', saved.length === 1);

  // A failed write keeps the words and tries again.
  serverAccepts = false;
  mail.type('Dear Team HR, the board approved the plan');
  await advance(Autosave.DELAY_MS + 10);
  check('failed write shows the error', editor.status() === 'error');
  check('failed write keeps the local copy', !!storage[draftKey(MAIL)]);
  serverAccepts = true;
  await advance(6000);
  check(
    'it tries again by itself',
    editor.status() === 'saved' && lastSave().c.endsWith('the plan'),
  );

  // Hiding the page sends the latest words with keepalive.
  mail.type('Dear Team HR, the board approved the plan. Thanks');
  editor.leaving();
  await advance(1);
  check(
    'page hidden: written at once with keepalive',
    lastSave().keepalive === true && lastSave().c.endsWith('Thanks'),
  );

  // Closing flushes whatever is pending.
  mail.type('final words');
  const countBeforeClose = saved.length;
  await editor.close();
  check(
    'closing writes the last words',
    saved.length === countBeforeClose + 1 && lastSave().c === 'final words',
  );
  check('closed editor stops listening', mail.listeners.length === 0);
}

async function checkCloseAfterDelete() {
  const doc = makeTextBox('doc');
  const saved = [];
  const editor = attachTo(doc, 'b::gone.md', {
    save: (content) => {
      saved.push(content);
      return Promise.resolve(true);
    },
  });
  doc.type('doc edited');
  await advance(100);
  await editor.close(true);
  await advance(5000);
  check('a deleted file is not written back', saved.length === 0);
}

// A tab that died before writing: the words return when the file is opened again.
async function checkRestoreAfterCrash() {
  storage[draftKey('b::lost.md')] = JSON.stringify({
    base: Autosave.hash('Dear Team HR,'),
    text: 'Dear Team HR, long rewrite',
    ts: Date.now(),
  });
  const lost = makeTextBox('Dear Team HR,');
  const saved = [];
  let restoredCalled = false;
  attachTo(lost, 'b::lost.md', {
    save: (content) => {
      saved.push(content);
      return Promise.resolve(true);
    },
    onRestored: () => {
      restoredCalled = true;
    },
  });
  check(
    'the lost words are put back',
    lost.value === 'Dear Team HR, long rewrite' && restoredCalled,
  );
  await advance(Autosave.DELAY_MS + 10);
  check('and written to the file', saved[0] === 'Dear Team HR, long rewrite');

  storage[draftKey('b::changed.md')] = JSON.stringify({
    base: Autosave.hash('v1'),
    text: 'v1 + mine',
    ts: Date.now(),
  });
  const changed = makeTextBox('v2 by Naota');
  attachTo(changed, 'b::changed.md', { save: () => Promise.resolve(true) });
  check(
    'a file changed since keeps its new content',
    changed.value === 'v2 by Naota' && !storage[draftKey('b::changed.md')],
  );
}

// One file on a pretend server that, like /files/write, refuses a save made from another version.
function fakeFile(text) {
  const file = { text, rev: 'r1', writes: [], aside: [], asked: null, loseAnswers: false };
  file.edit = (words) => {
    file.text = words;
    file.rev += 'x';
  };
  file.opts = {
    rev: file.rev,
    save: (content, { rev }) => {
      file.writes.push(content);
      if (rev && rev !== file.rev && content !== file.text) {
        return Promise.resolve({ ok: false, code: 'changed', rev: file.rev, content: file.text });
      }
      file.edit(content);
      if (file.loseAnswers) return Promise.reject(new Error('offline'));
      return Promise.resolve({ ok: true, rev: file.rev });
    },
    ask: (message, choices) => {
      file.asked = message ? { message, choices } : null;
    },
    aside: async (mine, into) => {
      if (into) file.aside[file.aside.length - 1] = mine;
      else file.aside.push(mine);
      return into || 'note (mine).txt';
    },
  };
  return file;
}
const press = async (file, label) => {
  const choice = file.asked.choices.find((entry) => entry.label === label);
  const answer = await choice.run();
  await advance(1);
  return answer;
};

async function checkChangedElsewhere() {
  const open = (name, file) => {
    const box = makeTextBox(file.text);
    return [box, attachTo(box, name, file.opts)];
  };
  let file = fakeFile('one');
  let [box, editor] = open('b::1.md', file);
  box.type('one two');
  await advance(2000);
  box.type('one two three');
  await advance(2000);
  check('saving again and again from here asks nothing', file.text === 'one two three' && !file.asked);
  file.edit('by Naota');
  box.type('one two three four');
  await advance(20000);
  check('a file changed elsewhere is not overwritten', file.text === 'by Naota');
  check('the person is asked and keeps the words', !!file.asked && box.value === 'one two three four');
  check('and they are in the local copy', (storage[draftKey('b::1.md')] || '').includes('four'));
  if (!file.asked) return;
  box.type('one two three four five');
  await advance(5000);
  check('typing on does not overwrite it either', file.text === 'by Naota');
  await press(file, 'ed.chg_keep');
  check('Keep mine writes the words', file.text === 'one two three four five' && editor.status() === 'saved');
  box.type('and on');
  await advance(2000);
  check('then autosave goes on', file.text === 'and on');

  file = fakeFile('one');
  [box, editor] = open('b::2.md', file);
  file.edit('by Naota');
  box.type('mine');
  await advance(2000);
  const answer = await press(file, 'ed.chg_take');
  check('Use the new version shows it', box.value === 'by Naota' && file.text === 'by Naota');
  check('and keeps mine as its own file', answer.name === 'note (mine).txt' && file.aside[0] === 'mine');
  box.type('by Naota and me');
  await advance(2000);
  check('editing goes on from the new version', file.text === 'by Naota and me');

  file = fakeFile('one');
  [box] = open('b::3.md', file);
  file.loseAnswers = true;
  box.type('one two');
  await advance(1500);
  file.loseAnswers = false;
  box.type('one two three');
  await advance(9000);
  check('a lost answer is not taken for a change by others', file.text === 'one two three' && !file.asked);

  file = fakeFile('one');
  [box, editor] = open('b::4.md', file);
  file.edit('by Naota');
  box.type('last words');
  await editor.close();
  check('closing does not overwrite the change', file.text === 'by Naota');
  open('b::4.md', file);
  check('opening again offers the words', !!file.asked && file.asked.message === 'ed.chg_left');
  await press(file, 'ed.chg_aside');
  check('they become a file of their own', file.aside[0] === 'last words');
  file.asked = null;
  open('b::4.md', file);
  check('and are offered once', !file.asked);

  check('line ends do not make a change', Autosave.hash('a\r\nb') === Autosave.hash('a\nb'));
}

// ---------- sequences: lost connections, second thoughts, words typed meanwhile ----------

// Like advance(), but every timer runs at its own moment, so an answer 20 ms later comes 20 ms later.
async function pass(ms) {
  const end = fakeNow + ms;
  for (;;) {
    const next = pendingTimers.filter((timer) => timer.fn && timer.at <= end).sort((a, b) => a.at - b.at)[0];
    if (!next) break;
    fakeNow = Math.max(fakeNow, next.at);
    const fn = next.fn;
    next.fn = null;
    fn();
    await nextTurn();
  }
  fakeNow = end;
  await nextTurn();
}

/* One person at one editor, somebody else (Naota, another device) at the same file, and a line that
   comes and goes. Two promises are watched the whole time:
   - no write lands on a text of somebody else that the person has not seen or chosen to replace;
   - every word the person typed is on disk (or was), in a kept copy, in the editor, or was dropped
     by their own click. */
function makeWorld(name) {
  const w = { disk: 'start', rev: 'r0', by: 'me', n: 0, online: true, lose: false, asides: [], question: null };
  w.seen = new Set(['start']);
  w.landed = new Set();
  w.dropped = new Set();
  w.broken = [];
  w.box = makeTextBox('start');
  const words = (text) => String(text).split(' ').filter((one) => /^u\d+$/.test(one));
  const land = (text) => {
    if (w.by === 'other' && text !== w.disk && !w.seen.has(w.disk)) w.broken.push(`"${text}" over "${w.disk}"`);
    w.disk = text;
    w.rev = 'r' + ++w.n;
    w.by = 'me';
    words(text).forEach((one) => w.landed.add(one));
  };
  w.open = () => {
    w.box.value = w.disk;
    w.seen.add(w.disk);
    w.editor = attachTo(w.box, 'w::' + name, {
      rev: w.rev,
      save: async (text, { rev }) => {
        await new Promise((resolve) => setTimeout(resolve, 20));
        if (!w.online) throw new Error('offline');
        let answer;
        if (rev !== w.rev && text !== w.disk) {
          answer = { ok: false, code: 'changed', rev: w.rev, content: w.disk };
        } else {
          land(text);
          answer = { ok: true, rev: w.rev };
        }
        if (w.lose) throw new Error('answer lost');
        return answer;
      },
      apply: (text) => {
        w.box.value = text;
      },
      ask: (message, choices) => {
        w.question = message ? { message, choices, about: w.disk } : null;
      },
      aside: async (text, into) => {
        await new Promise((resolve) => setTimeout(resolve, 30));
        if (!w.online) return '';
        if (into) w.asides[Number(into) - 1] = text;
        else w.asides.push(text);
        return into || String(w.asides.length);
      },
    });
  };
  w.type = () => w.box.type(w.box.value + ' u' + ++w.n);
  w.other = () => {
    w.disk = 'other' + ++w.n;
    w.rev = 'r' + w.n;
    w.by = 'other';
  };
  // Presses a button; gives what it answered, 'none' when there is no such button now.
  w.press = async (label) => {
    const choice = w.question && w.question.choices.find((one) => one.label === label);
    if (!choice) return 'none';
    if (label === 'ed.chg_keep') w.seen.add(w.question.about);
    if (label === 'ed.chg_drop') {
      const left = JSON.parse(storage[draftKey('w::' + name) + '#old'] || '{"list":[]}').list;
      left.forEach((copy) => words(copy.text).forEach((one) => w.dropped.add(one)));
    }
    let answer = null;
    const run = Promise.resolve().then(choice.run).then(
      (value) => (answer = value),
      (error) => (answer = { ok: false, error: String(error) }),
    );
    for (let round = 0; round < 8 && !answer; round++) await pass(40);
    if (answer && answer.error) w.broken.push(label + ' failed: ' + answer.error);
    if (answer && answer.ok && label !== 'ed.chg_keep') w.seen.add(w.box.value);
    if (answer && answer.ok) w.question = w.question && w.question.choices.includes(choice) ? null : w.question;
    return answer;
  };
  w.shut = async () => {
    let closed = false;
    w.editor.close().then(() => (closed = true));
    for (let round = 0; round < 20 && !closed; round++) await pass(50);
    if (!closed) w.broken.push('close never ends');
  };
  w.missing = () => {
    const places = [w.disk, w.box.value, ...w.asides].join(' ').split(' ');
    const stored = Object.keys(storage)
      .filter((key) => key.startsWith(draftKey('w::' + name)))
      .map((key) => storage[key])
      .join(' ');
    const typed = Array.from(w.typed || []);
    return typed.filter(
      (one) => !places.includes(one) && !w.landed.has(one) && !w.dropped.has(one) && !new RegExp(one + '\\b').test(stored),
    );
  };
  w.typed = new Set();
  const type = w.type;
  w.type = () => {
    type();
    w.typed.add('u' + w.n);
  };
  w.open();
  return w;
}

async function checkSequences() {
  let w = makeWorld('offline');
  w.other();
  w.type();
  await pass(2000);
  w.online = false;
  let first = await w.press('ed.chg_keep');
  check('no connection: Keep mine says it did not work', first && first.ok === false, first);
  first = await w.press('ed.chg_keep');
  check('pressing it again works the same way, no crash', first && first.ok === false && !w.broken.length, w.broken);
  w.online = true;
  first = await w.press('ed.chg_keep');
  check('back online it saves', first && first.ok === true && w.disk === 'start u2', [first, w.disk]);
  await w.shut();

  w = makeWorld('second-thoughts');
  w.other();
  const theirs = w.disk;
  w.type();
  await pass(2000);
  w.online = false;
  await w.press('ed.chg_keep');
  w.online = true;
  const taken = await w.press('ed.chg_take');
  await pass(30000);
  check('changed my mind: the new version stays on disk', taken && taken.ok && w.disk === theirs, w.disk);
  check('and mine is in the kept copy', w.asides.length === 1 && w.asides[0] === 'start u2', w.asides);
  await w.shut();

  w = makeWorld('landed-after-all');
  w.other();
  const newest = w.disk;
  w.type();
  await pass(2000);
  w.lose = true;
  await w.press('ed.chg_keep');
  w.lose = false;
  await w.press('ed.chg_take');
  await pass(30000);
  check('Keep mine landed unnoticed, then Use the new one: the new one is on disk', w.disk === newest, w.disk);
  await w.shut();

  w = makeWorld('typing-on');
  w.other();
  w.type();
  await pass(2000);
  const waiting = w.question.choices.find((one) => one.label === 'ed.chg_take').run();
  w.type();
  await pass(35);
  w.type();
  for (let round = 0; round < 6; round++) await pass(40);
  await waiting;
  check('words typed while the copy is made are in the copy', w.missing().length === 0, [w.missing(), w.asides]);
  check('in one copy, not several', w.asides.length === 1, w.asides);
  await w.shut();

  w = makeWorld('twice-left');
  for (let round = 0; round < 2; round++) {
    w.other();
    w.type();
    await pass(2000);
    await w.shut();
    w.open();
  }
  check('words left behind twice are both still there', w.missing().length === 0, w.missing());
  const all = await w.press('ed.chg_aside');
  check('and both get a copy', all && all.ok && w.asides.length === 2, w.asides);
  await w.shut();

  w = makeWorld('brought-back');
  w.type();
  await pass(2000);
  const early = w.disk;
  w.type();
  await pass(2000);
  w.other();
  w.disk = early;
  w.type();
  await pass(2000);
  check('a file set back to an earlier version of mine is not overwritten', w.disk === early && !!w.question, w.disk);
  await w.shut();
}

async function checkRandomSequences() {
  let state = 7;
  const random = (limit) => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return Math.floor((state / 2147483648) * limit);
  };
  let bad = null;
  for (let round = 0; round < 400 && !bad; round++) {
    const w = makeWorld('random' + round);
    const steps = [];
    for (let step = 0; step < 30; step++) {
      const what = ['type', 'type', 'type', 'wait', 'wait', 'other', 'offline', 'online', 'lose', 'keep', 'take', 'aside', 'drop', 'reopen'][random(14)];
      steps.push(what);
      if (what === 'type') w.type();
      else if (what === 'wait') await pass([100, 600, 1500, 7000][random(4)]);
      else if (what === 'other') w.other();
      else if (what === 'offline') w.online = false;
      else if (what === 'online') w.online = !(w.lose = false);
      else if (what === 'lose') w.lose = true;
      else if (what === 'reopen') {
        await w.shut();
        w.open();
        await pass(10);
      } else await w.press('ed.chg_' + what);
      if (w.broken.length || w.missing().length) break;
    }
    if (!w.broken.length && !w.missing().length) {
      w.online = true;
      w.lose = false;
      for (let round2 = 0; round2 < 4; round2++) {
        await pass(8000);
        await w.press('ed.chg_take');
        await w.press('ed.chg_aside');
      }
    }
    await w.shut();
    if (w.broken.length || w.missing().length) bad = { round, steps, broken: w.broken, missing: w.missing(), disk: w.disk };
  }
  check('400 random sequences: nobody overwritten unasked, no word lost', !bad, bad);
}

// The mic drops words at the cursor with sensible spacing.
function checkDictateInsert() {
  const Dictate = require(path.join(ROOT, 'dashboard/editor-dictate.js'));
  const appended = Dictate.insertPlain('Dear Team HR,', 'the board approved', '');
  check(
    'mic: words after the text get one space',
    appended.value === 'Dear Team HR, the board approved' &&
      appended.caret === appended.value.length,
    appended,
  );
  const middle = Dictate.insertPlain('Dear ', 'Team', 'HR');
  check(
    'mic: words in the middle are spaced on both sides',
    middle.value === 'Dear Team HR',
    middle,
  );
  check(
    'mic: a comma after the words needs no space',
    Dictate.insertPlain('A', 'b', ', c').value === 'A b, c',
  );
  check(
    'mic: nothing heard changes nothing',
    Dictate.insertPlain('ab', '  ', 'cd').value === 'abcd',
  );
  check(
    'mic: context is the last lines before the cursor',
    JSON.stringify(Dictate.contextLines('a\n\nb\nc\nd\ne')) ===
      JSON.stringify(['b', 'c', 'd', 'e']),
  );
}

// Both editors use the modules and the page loads them early enough.
function checkWiring() {
  const consoleJs = readRepo('dashboard/console.js');
  const popupJs = readRepo('dashboard/file-editor.js');
  const indexHtml = readRepo('dashboard/index.html');
  const css = readRepo('dashboard/style.css');
  const editors = ['file-editor.js', 'console.js'];
  check('note editor attaches autosave', /NaotaAutosave\.attach\(/.test(consoleJs));
  check('note editor attaches the mic', /NaotaEditorDictate\.attach\(/.test(consoleJs));
  check(
    'note editor writes pending words when it closes',
    /function closeNote\(\)[\s\S]{0,700}_neDropAssist\(\)/.test(consoleJs),
  );
  check('note editor deletes without writing back', /_neDropAssist\(true\)/.test(consoleJs));
  check('popup editor attaches autosave', /AS\.attach\(/.test(popupJs));
  check('popup editor attaches the mic', /ED\.attach\(/.test(popupJs));
  check(
    'popup editor writes pending words when it closes (also a Back swipe)',
    /function close\(\)[\s\S]{0,300}resetFrame\(/.test(popupJs) &&
      /function resetFrame\(\w*\) \{\s*dropAssist\(\);/.test(popupJs),
  );
  check(
    'index.html loads both before the editors',
    napTruoc('editor-autosave.js', editors, indexHtml) &&
      napTruoc('editor-dictate.js', editors, indexHtml),
  );
  check('dictate.js is on the page for the mic', /static\/dictate\.js\?/.test(indexHtml));
  check(
    'no sideways overscroll while editing (no swipe Back)',
    /html\.nt-editing[^{]*\{[^}]*overscroll-behavior-x:\s*none/.test(css),
  );
  check(
    'code blocks in the editor wrap',
    /\.sua-wys \.ma-khoi\s*\{[^}]*white-space:\s*pre-wrap/.test(css),
  );
}

const NEW_KEYS = ['cs.ne_saving', 'cs.ne_save_err', 'cs.ne_save_err_title', 'cs.ne_draft_restored']
  .concat(['ask', 'keep', 'take', 'left', 'aside', 'drop', 'kept', 'failed'].map((id) => 'ed.chg_' + id));
const DASH_FREE_FILES = [
  'dashboard/editor-autosave.js',
  'dashboard/editor-dictate.js',
  'tests/js/test_editor_autosave.js',
];

function checkTexts() {
  const vi = JSON.parse(readRepo('dashboard/i18n/vi.json'));
  const en = JSON.parse(readRepo('dashboard/i18n/en.json'));
  for (const key of NEW_KEYS) check('i18n ' + key, !!vi[key] && !!en[key]);
  for (const rel of DASH_FREE_FILES) {
    check('no em dash in ' + rel, !/[\u2013\u2014]/.test(readRepo(rel)));
  }
}

(async () => {
  checkPureHelpers();
  await checkMainEditor();
  await checkCloseAfterDelete();
  await checkRestoreAfterCrash();
  await checkChangedElsewhere();
  await checkSequences();
  await checkRandomSequences();
  checkDictateInsert();
  checkWiring();
  checkTexts();

  if (failed.length) {
    console.log(`\n${failed.length} FAIL`);
    process.exit(1);
  }
  console.log('\nall ok');
})();
