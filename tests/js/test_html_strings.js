'use strict';
const { createPage, test, run, assert, WORDS } = require('./fake_page.js');
const A = require('../../dashboard/message-actions.js');
const V = require('../../dashboard/reaction-view.js');
const FILES = ['chat-kit.js', 'message-text.js', 'message-actions.js', 'reaction-core.js', 'reaction-view.js'];
const TS = new Date(2026, 11, 23, 8, 7).getTime();
const NASTY = '"><img src=x onerror=\'a\'>&amp;';
const AGENTS = [{ name: NASTY, value: 'love', reasons: ['on_point'], comment: NASTY }, { name: 'B', value: 'haha' }];

/** Everything a customer could see or hear of an element. */
const looks = (el) => [el.tagName, el.attributes.map((a) => [a.name, a.value]).sort(), el.childNodes.map((c) => (c.nodeType === 3 ? c.nodeValue : looks(c)))];
const PIECES = {
  row: (a) => a.actionRow({ mine: true, text: 'x', ts: TS }),
  answerRow: (a) => a.actionRow({ text: 'x', ts: TS, pinned: true }),
  time: (a) => a.timeTag(TS),
  quote: (a) => a.quoteBlock(NASTY),
  fold: (a) => a.foldButton(true),
  body: (a) => a.userBody('> ' + NASTY + '\n\n' + 'dòng\n'.repeat(12)),
  corner: (a, v) => v.corner({ skin: 'team', mid: NASTY, value: 'sad', last: true }),
  panel: (a, v) => v.panel({ mid: NASTY, value: 'wow' }),
  pill: (a, v) => v.agentPill(AGENTS, true),
};

test('B1 every piece as a string in Node, no document, icons left empty', () => {
  assert.equal(typeof document, 'undefined');
  for (const name of Object.keys(PIECES)) {
    const s = PIECES[name](A.html, V.html);
    assert.ok(typeof s === 'string' && s.startsWith('<') && !s.includes('<img') && !s.includes('<svg'), name + ' ' + s);
  }
  assert.ok(A.html.actionRow({ text: 'x', ts: TS }).includes('>08:07</span>'));
  assert.equal(A.html.timeTag('hỏng') + V.html.agentPill([]), '');
  assert.equal(A.timeWords(TS).time, '08:07');
});
test('B1 M L3-1 the string and the elements are the same drawing, tags in words stay words', () => {
  const p = createPage(FILES);
  const w = p.window;
  for (const name of Object.keys(PIECES)) {
    const a = p.make('div'); const b = p.make('div');
    a.innerHTML = PIECES[name](w.NaotaMessageActions.html, w.NaotaReactionView.html);
    b.append(PIECES[name](w.NaotaMessageActions, w.NaotaReactionView));
    assert.deepEqual(looks(a), looks(b), name);
    assert.equal(a.querySelector('img'), null);
  }
});
test('B1 hover, keyboard, choosing and folding work on what came from a string', () => {
  const p = createPage(FILES);
  const w = p.window;
  const list = p.make('div'); p.document.body.append(list);
  const picked = [];
  w.NaotaMessageActions.attach();
  w.NaotaReactionView.attach(list, { onPick: (h, v) => picked.push(v) });
  list.innerHTML = '<div class="doi-tin"><div class="doi-bubble">' + w.NaotaMessageActions.html.userBody('x\n'.repeat(12) + 'x') + '</div><div class="nmsg-zone">'
    + w.NaotaReactionView.html.corner({ mid: 1 }) + '</div></div>';
  const strip = list.querySelector('.nmsg-rx-strip');
  p.fire(list.querySelector('.tm-rx-btn'), 'pointerover', { pointerType: 'mouse' }); assert.ok(!strip.hidden);
  strip.querySelectorAll('button')[1].click(); assert.deepEqual([picked, strip.hidden], [['love'], true]);
  p.fire(list.querySelector('.tm-rx'), 'pointerout', { pointerType: 'mouse', relatedTarget: list });
  p.keyboard = true; list.querySelector('.tm-rx-btn').focus(); assert.ok(!strip.hidden);
  p.key('Escape'); assert.ok(strip.hidden);
  list.querySelector('.gon2-them').click(); assert.ok(!list.querySelector('.clamped'));
});
test('B2 drawn before the words arrive, from strings or elements: every label turns right, variables too', () => {
  const p = createPage(FILES);
  const w = p.window;
  const have = p.words;
  const build = (el) => {
    for (const name of Object.keys(PIECES)) {
      const box = p.make('div');
      box.innerHTML = PIECES[name](w.NaotaMessageActions.html, w.NaotaReactionView.html);
      el.append(box, PIECES[name](w.NaotaMessageActions, w.NaotaReactionView));
    }
  };
  const root = p.make('div'); p.document.body.append(root);
  w.NaotaMessageActions.attach();
  p.words = {}; build(root);
  assert.equal(root.querySelector('.tin-gio').getAttribute('title'), 'nmsg.time_full');
  for (const words of [have, WORDS.en]) {
    p.words = words; p.fire(w, 'naota:i18n');
    const want = p.make('div'); build(want);
    assert.deepEqual(looks(root), looks(want));
  }
  assert.equal(root.querySelector('.tin-gio').getAttribute('title'), 'Wednesday, 23/12/2026 08:07');
  assert.equal(root.querySelector('.tm-rx-btn').getAttribute('aria-label'), 'Remove reaction Sad');
  assert.ok(root.querySelector('.nmsg-ag-btn').getAttribute('aria-label').startsWith('Assistant reactions: 2. ' + NASTY + ': Love, On point, ' + NASTY + '; B: Haha'));
});
run();
