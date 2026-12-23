// The splitter behind streaming answers (streamCut in chat-render.js): which part of a growing
// answer is finished for good, so that it is drawn a single time and only the block still being
// typed is drawn again (change of 2026-11-10; redrawing everything gave 43 long tasks for 20,000
// characters on a throttled phone).
//   node tests/js/test_stream_incremental.js
//
// The drawing itself runs in test_chat_turns.js, 'long answer: few redraws, few characters, never
// late, end result as if drawn once'; here it is tried with the real renderer and splitter.
'use strict';
const { assert, test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const { streamCut, mdToHtml } = require('../../dashboard/chat-render.js');

// A long answer: 60 sections of heading, paragraph and list, with a code block every fourth one.
function sectionText(n) {
  const prose =
    `### Section ${n}\n\nRevenue this week reached ${120 + n} million, up ${(n % 9) + 1}% on last week.\n\n` +
    `- item one ${n}\n- item two\n\nClosing line ${n}.\n\n`;
  const code =
    n % 4 === 0 ? '```python\ndef f' + n + '(x):\n\n    return x + ' + n + '\n```\n\n' : '';
  return prose + code;
}
const FULL = Array.from({ length: 60 }, (_, i) => sectionText(i + 1)).join('');

const squash = (html) => html.replace(/\s+/g, ' ').replace(/> </g, '><').trim();

// ---------- the chat pane with the real renderer behind chat-wiring.js ----------

async function writing(splitter) {
  const asked = [];
  const render = (text, ...rest) => { asked.push(text); return mdToHtml(text, ...rest); };
  const tab = await wiredTab({ use: ['md'], parts: { mdToHtml: render, NaotaStreamCut: splitter } });
  await tab.send('viết');
  const say = async (text) => { asked.length = 0; tab.server.say(tab.sid(), text); await tab.tick(2000); return asked.slice(); };
  return { tab, say, words: () => tab.answers().pop().replace(/\s+/g, '') };
}

test('one redraw takes only the growing block; finished nodes stay the same objects', async () => {
  const { tab, say, words } = await writing(streamCut);
  await say('Alpha.\n\nBeta.\n\nGam');
  const first = tab.all('.msg-naota').pop().querySelector('.bubble').firstChild;
  // "Beta." is whole yet still in the tail: the line being typed might turn out to continue it.
  assert.deepEqual(await say('ma'), ['Beta.\n\nGamma']);
  await say('.\n\nDelta.\n\nEp');
  assert.equal(tab.all('.msg-naota').pop().querySelector('.bubble').firstChild, first);
  assert.equal(words(), 'Alpha.Beta.Gamma.Delta.Ep');
});

test('without the splitter the whole bubble is rendered as before', async () => {
  const { say, words } = await writing(undefined);
  await say('x\n\ny\n\nz');
  assert.deepEqual(await say('!'), ['x\n\ny\n\nz!']);
  assert.equal(words(), 'xyz!');
});

// ---------- the splitter on its own ----------

test('streamCut: only complete plain blocks, never inside a fence, a list, a table, a comment or frontmatter', () => {
  const head = (text) => text.slice(0, streamCut(text, 0));
  assert.equal(head('a\n\nb\n\nc'), 'a\n\n', 'the last line is still being typed');
  assert.equal(head('a\n\nb\n\nc\n'), 'a\n\nb\n\n');
  assert.equal(head('1. a\n\n2. b\n\n3. c\n'), '', 'a loose numbered list counts as one block');
  assert.equal(head('- a\n\n- b\n\ntext\n\nmore\n'), '- a\n\n- b\n\ntext\n\n');
  assert.equal(head('```js\na\n\nb\n```\n\nx\n\ny\n'), '```js\na\n\nb\n```\n\nx\n\n');
  assert.equal(
    head('a\n\n```\nopen\n\nstill open\n\nplain looking\n'),
    '',
    'nothing settles after an open fence',
  );
  assert.equal(head('a\n\n| x |\n|---|\n| 1 |\n\nb\n\nc\n'), 'a\n\n| x |\n|---|\n| 1 |\n\nb\n\n');
  assert.equal(
    head('a\n\n<!-- NAOTA_ASK: {\n\n"q": 1} -->\n\nb\n\nc\n'),
    'a\n\n<!-- NAOTA_ASK: {\n\n"q": 1} -->\n\nb\n\n',
  );
  assert.equal(
    head('a\n\n<!-- open\n\nb\n\nc\n'),
    '',
    'an unclosed hidden block holds back everything after it',
  );
  assert.equal(head('---\nt: 1\n'), '', 'unclosed frontmatter');
  assert.equal(head('---\nt: 1\n---\n\na\n\nb\n\nc\n'), '---\nt: 1\n---\n\na\n\nb\n\n');
  assert.equal(
    head('a\n\n---\n\nb\n'),
    '',
    'never next to a rule line, since it could be read as frontmatter',
  );
  assert.equal(streamCut('a\n\nb\n\nc\n\nd\n', 3), 9, 'resumes from an earlier cut');
  assert.equal(streamCut('', 0), 0);
  assert.equal(streamCut(null, 0), 0);
});

// Feed FULL in growing prefixes, render each settled piece, then render the leftover tail.
function renderInPieces(step) {
  let consumed = 0;
  let html = '';
  for (let upTo = step; ; upTo += step) {
    const visible = FULL.slice(0, Math.min(upTo, FULL.length));
    const cut = streamCut(visible, consumed);
    if (cut > consumed) {
      html += mdToHtml(visible.slice(consumed, cut));
      consumed = cut;
    }
    if (upTo >= FULL.length) return html + mdToHtml(visible.slice(consumed));
  }
}

test('rendering the pieces gives the same HTML as rendering the whole answer', () => {
  const whole = squash(mdToHtml(FULL));
  for (const step of [1, 7, 20, 64]) {
    assert.equal(squash(renderInPieces(step)), whole, 'step ' + step);
  }
});
