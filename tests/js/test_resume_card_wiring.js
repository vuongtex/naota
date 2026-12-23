// How the "asks again when the plan opens" card (dashboard/resume-card.js) is joined to the chat page.
// Run: node tests/js/test_resume_card_wiring.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const assert = require('assert');

const ROOT = path.join(__dirname, '..', '..');
const dash = (name) => fs.readFileSync(path.join(ROOT, 'dashboard', name), 'utf8');
const HTML = dash('index.html');
const VI = JSON.parse(dash('i18n/vi.json'));
const EN = JSON.parse(dash('i18n/en.json'));

// The list a page got in `hello` from release 1.175.0, for six chats: booked, switched off by the
// owner, cut half-way, too far away, tried three times, no time given. NOW is when it was made.
const NOW = 1766440000;
const OLD_HELLO = [
  { session_id: 'chat-a', resume_at: 1766441800.0, wait_seconds: 1800, engine: 'claude-code', scope: '5h', auto: true, reason: '', attempt: 0, max_attempts: 3, notice: 'Het luot Claude Code, 13:01 dung lai duoc.' },
  { session_id: 'chat-b', resume_at: 1766441800.0, wait_seconds: 1800, engine: 'codex', scope: 'week', auto: false, reason: 'off', attempt: 1, max_attempts: 3, notice: 'n' },
  { session_id: 'chat-c', resume_at: 0.0, wait_seconds: 0, engine: 'grok-cli', scope: '', auto: false, reason: 'partial', attempt: 0, max_attempts: 3, notice: '' },
  { session_id: 'chat-d', resume_at: 1766785600.0, wait_seconds: 345600, engine: 'antigravity-cli', scope: '', auto: false, reason: 'too_far', attempt: 0, max_attempts: 3, notice: 'n' },
  { session_id: 'chat-e', resume_at: 1766440600.0, wait_seconds: 600, engine: 'claude-code', scope: '', auto: false, reason: 'max_attempts', attempt: 3, max_attempts: 3, notice: 'n' },
  { session_id: 'chat-f', resume_at: 0.0, wait_seconds: 0, engine: 'claude-code', scope: '', auto: false, reason: 'no_reset', attempt: 0, max_attempts: 3, notice: 'n' },
];

// A page small enough to read: elements keep their children, text and listeners.
class Node {
  constructor(tag) {
    Object.assign(this, { tag, className: '', textContent: '', hidden: false, children: [], parent: null, handlers: {}, attributes: {} });
    this.classList = { toggle: () => {} };
  }
  appendChild(child) { child.remove(); child.parent = this; this.children.push(child); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = null; }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return name in this.attributes ? this.attributes[name] : null; }
  querySelector(tag) { return this.all().find((n) => n.tag === tag) || null; }
  set innerHTML(html) {
    this.children.slice().forEach((child) => child.remove());
    let at = this;
    for (const [all, close, tag, attrs] of html.matchAll(/<(\/?)(\w+)([^>]*)>|[^<]+/g)) {
      if (close) at = at.parent;
      else if (!tag) at.textContent += all;
      else {
        const node = new Node(tag);
        at.appendChild(node);
        at = node;
        for (const [, name, value] of attrs.matchAll(/([\w-]+)="([^"]*)"/g)) {
          if (name === 'class') node.className = value;
          else node.attributes[name] = value;
        }
        node.hidden = / hidden/.test(attrs);
      }
    }
  }
  addEventListener(name, fn) { this.handlers[name] = fn; }
  get isConnected() { return !!this.onPage || !!(this.parent && this.parent.isConnected); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  one(className) { return this.all().find((n) => n.className === className) || null; }
  shown(className) { const n = this.one(className); return n && !n.hidden ? n.textContent : ''; }
}

function page(lang) {
  const words = lang === 'en' ? EN : VI;
  const win = { addEventListener() {} };
  win.t = (key, vars = {}) => {
    const text = words[key + (vars.count === 1 ? '.one' : '.other')] || words[key] || key;
    return text.replace(/\{(\w+)\}/g, (whole, name) => (name in vars ? vars[name] : whole));
  };
  // The page's own "i" button file, so the card is tried against the real one.
  vm.runInNewContext(dash('info-tip.js'), { window: win });
  vm.runInNewContext(dash('resume-card.js'), { window: win });
  const bubble = new Node('div');
  bubble.onPage = true;
  const state = { chat: '', sent: [], online: true };
  const card = win.NaotaResumeCard.create({
    send: (frame) => (state.online ? (state.sent.push(frame), true) : false),
    lastBubble: () => bubble,
    currentChat: () => state.chat,
    now: () => NOW * 1000,
    document: { createElement: (tag) => new Node(tag), addEventListener() {}, hidden: false },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  return { card, bubble, state, open(chat) { state.chat = chat; card.opened(chat); } };
}

const tests = {
  'index.html loads the card before app.js, with its stylesheet, and no longer the file it replaces'() {
    const script = HTML.indexOf('/static/resume-card.js?v=');
    assert(script > 0 && script < HTML.indexOf('/static/app.js?v='));
    assert(HTML.includes('<link rel="stylesheet" href="/static/resume-card.css?v='));
    assert(!HTML.includes('limit-resume'));
    assert(!fs.existsSync(path.join(ROOT, 'dashboard', 'limit-resume.js')));
    assert(fs.existsSync(path.join(ROOT, 'dashboard', 'resume-card.css')));
    assert(!dash('style.css').includes('.nt-resume'));
    // Paragraph spacing of a chat answer must not push the card's own lines apart.
    assert(dash('style.css').includes('.msg-naota .bubble .rsm-card p { margin: 0; }'));
  },

  'both dictionaries carry the card words; the words it replaced are gone, the borrowed ones stay'() {
    const mine = (words) => Object.keys(words).filter((key) => key.startsWith('rsm.')).sort();
    assert(mine(VI).length > 20);
    assert.deepStrictEqual(mine(VI), mine(EN));
    for (const words of [VI, EN]) {
      assert(!Object.keys(words).some((key) => key.startsWith('lres.')));
      assert(words['cs.si_left_min'] && words['cs.si_left_hm']);
    }
  },

  'what release 1.175.0 put in hello is shown as before by the new card'() {
    const p = page('vi');
    p.card.handle({ type: 'hello', resumes: OLD_HELLO });
    const seen = {};
    for (const item of OLD_HELLO) {
      p.open(item.session_id);
      const box = p.bubble.one('rsm-box');
      const label = p.bubble.one('rsm-auto');
      const button = p.bubble.one('rsm-now');
      seen[item.session_id] = {
        status: p.bubble.shown('rsm-status'),
        box: label.hidden ? null : box.checked,
        canAsk: !button.disabled && !p.bubble.one('rsm-row').hidden,
        engine: p.bubble.shown('rsm-engine'),
      };
    }
    const when = (epoch) => {
      const at = new Date(epoch * 1000);
      return String(at.getHours()).padStart(2, '0') + ':' + String(at.getMinutes()).padStart(2, '0');
    };
    assert(seen['chat-a'].status.includes(when(1766441800)) && seen['chat-a'].box === true);
    assert.strictEqual(p.bubble.one('rsm-card') !== null, true);
    assert(seen['chat-b'].box === false && seen['chat-b'].status === VI['rsm.why.off']);
    assert(seen['chat-c'].box === null && seen['chat-c'].status === VI['rsm.why.partial']);
    assert(seen['chat-d'].box === null && seen['chat-d'].status === VI['rsm.why.too_far']);
    assert(seen['chat-e'].box === null && seen['chat-e'].status.includes('3'));
    assert(seen['chat-f'].box === null && seen['chat-f'].status === VI['rsm.why.no_reset']);
    assert(Object.values(seen).every((card) => card.canAsk), 'every kept question can be asked again');
    assert.deepStrictEqual(
      Object.values(seen).map((card) => card.engine.replace(VI['rsm.engine'].replace('{name}', ''), '')),
      ['Claude Code', 'ChatGPT', 'Grok Build', 'Antigravity CLI', 'Claude Code', 'Claude Code'],
    );
    // The booked one counts down from the seconds the server gave, whatever this device's clock says.
    p.open('chat-a');
    assert.strictEqual(p.bubble.shown('rsm-left'), VI['rsm.left.in'].replace('{span}', '30 phút'));
    // The booking lives in the server's memory, so the card says that computer must stay on.
    assert.strictEqual(p.bubble.shown('rsm-detail'), VI['rsm.keep_on']);
  },

  'past the time and still waiting: one line says so, with no passed time left on the card'() {
    for (const [lang, words] of [['vi', VI], ['en', EN]]) {
      const p = page(lang);
      p.card.handle({ type: 'hello', resumes: [{ ...OLD_HELLO[0], resume_at: NOW - 60, wait_seconds: 0 }] });
      p.open('chat-a');
      assert.deepStrictEqual(['rsm-status', 'rsm-left', 'rsm-detail'].map((name) => p.bubble.shown(name)), [words['rsm.due'], '', '']);
      assert(p.bubble.one('rsm-box').checked && !p.bubble.one('rsm-now').disabled);
    }
  },

  'the guide quotes the sentences the card really shows, in both languages'() {
    for (const [file, words] of [['docs/10-models-va-engine.md', VI], ['docs/en/10-models-and-engines.md', EN]]) {
      const guide = fs.readFileSync(path.join(ROOT, file), 'utf8');
      for (const text of [words['rsm.scheduled'].replace('{time}', 'HH:MM').replace(/\.$/, ''), words['rsm.due'], words['rsm.auto'], words['rsm.now']]) {
        assert(guide.includes('"' + text + '"'), file + ': ' + text);
      }
    }
  },

  'only the answer that was cut half-way carries the shared "i" button, with the reminder behind it'() {
    for (const [lang, words] of [['vi', VI], ['en', EN]]) {
      const p = page(lang);
      p.card.handle({ type: 'hello', resumes: OLD_HELLO });
      for (const item of OLD_HELLO) {
        p.open(item.session_id);
        const info = p.bubble.one('chuthich-i');
        const hidden = p.bubble.one('chuthich-than');
        assert.strictEqual(!!info, item.reason === 'partial', item.session_id);
        assert.strictEqual(!!hidden, item.reason === 'partial', item.session_id);
        if (!info) continue;
        assert.strictEqual(info.getAttribute('aria-label'), words['rsm.tip.name']);
        assert(hidden.hidden && hidden.textContent === words['rsm.tip.partial']);
        // info-tip.js takes the first block after the button, so both sit side by side in this order.
        assert(info.parent === hidden.parent);
        assert(info.parent.children.indexOf(info) < info.parent.children.indexOf(hidden));
      }
    }
    // info-tip.js is on the page before the card, and it listens on the document.
    assert(HTML.indexOf('/static/info-tip.js?v=') < HTML.indexOf('/static/resume-card.js?v='));
    assert(dash('info-tip.js').includes("document.addEventListener('click', onDocClick)"));
  },

  'the two controls send the same two actions the server already knows'() {
    const p = page('en');
    p.card.handle({ type: 'hello', resumes: OLD_HELLO.slice(0, 1) });
    p.open('chat-a');
    const box = p.bubble.one('rsm-box');
    box.checked = false;
    box.handlers.change();
    p.bubble.one('rsm-now').handlers.click();
    // Compared as text: the card runs in its own context, so its objects are another realm's.
    assert.deepStrictEqual(JSON.parse(JSON.stringify(p.state.sent)), [
      { action: 'resume_auto', session_id: 'chat-a', enabled: false },
      { action: 'resume_now', session_id: 'chat-a' },
    ]);
    assert.strictEqual(p.bubble.shown('rsm-status'), EN['rsm.running']);
  },
};

// The chat pane with the real chat-wiring.js, and a card that writes down what it is told.
async function wiredCard() {
  const made = [];
  const calls = [];
  const card = {
    handle: (packet, at) => calls.push(['handle', packet.type, at && at.chat, at && at.bubble && at.bubble.textContent]),
    opened: (chat, how) => calls.push(['opened', chat, how.busy]),
    turnEnded: (chat) => calls.push(['ended', chat]),
  };
  const tab = await wiredTab({ use: ['resume'], parts: { NaotaResumeCard: { create: (options) => { made.push(options); return card; } } } });
  await tab.tick(10);
  return { tab, made, calls, server: tab.server };
}
test('one card: it sends through the chat socket and finds the last NAOTA bubble', async () => {
  const { tab, made, server } = await wiredCard();
  assert.strictEqual(made.length, 1);
  const [options] = made;
  assert.deepStrictEqual([options.lastBubble(), options.currentChat()], [null, '']);
  await tab.send('hỏi');
  server.answer(tab.sid(), 'đáp một');
  server.cut();
  await tab.tick(3000);
  assert.strictEqual(made.length, 1, 'a new line does not make a second card');
  assert.strictEqual(options.lastBubble(), tab.all('.msg-naota')[0].querySelector('.bubble'));
  assert.strictEqual(options.currentChat(), tab.sid());
  options.send({ action: 'resume_now', session_id: tab.sid() });
  assert.deepStrictEqual(server.got.pop(), { action: 'resume_now', session_id: tab.sid() });
});
test('the card gets hello, resume and error with the bubble that told of the limit, the end of a turn and every opening', async () => {
  const { tab, calls, server } = await wiredCard();
  assert.deepStrictEqual(calls[0], ['handle', 'hello', undefined, undefined]);
  await tab.send('hỏi');
  const sid = tab.sid();
  calls.length = 0;
  server.all({ type: 'error', session_id: sid, content: 'hết lượt', limit: { resume_at: 1 } });
  server.all({ type: 'resume', session_id: sid });
  server.end(sid);
  assert.deepStrictEqual(calls, [['handle', 'error', sid, 'hết lượt'], ['handle', 'resume', sid, null], ['ended', sid]]);
  assert.deepStrictEqual(tab.answers(), ['hết lượt'], 'no empty answer under it');
  server.seed('b', 2);
  server.start('b');
  calls.length = 0;
  await tab.win.NaotaSessions.open('b');
  assert.deepStrictEqual(calls.pop(), ['opened', 'b', true]);
  await tab.win.NaotaSessions.open(sid);
  assert.deepStrictEqual((await tab.reload()).answers(), ['hết lượt'], 'it is still there after a reload');
});

let bad = 0;
for (const [name, run] of Object.entries(tests)) {
  try {
    run();
    console.log('ok  ', name);
  } catch (error) {
    bad += 1;
    console.log('FAIL', name, String(error.stack).split('\n').slice(0, 8).join('\n'));
  }
}
console.log(`${Object.keys(tests).length - bad}/${Object.keys(tests).length}`);
if (bad) process.exitCode = 1;
