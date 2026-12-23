// the "Đã nhớ · Hoàn tác" line under an answer (dashboard/chat-nho.js).
//
//     node tests/js/test_chat_nho.js
'use strict';
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const { assert, test, openVoiceTab, runInPage } = require('./voice_app_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const N = require(path.join(root, 'dashboard', 'chat-nho.js'));
const read = (f) => fs.readFileSync(path.join(root, 'dashboard', f), 'utf8');
const vi = JSON.parse(read('i18n/vi.json'));
const en = JSON.parse(read('i18n/en.json'));

let fails = 0;
function check(name, cond, extra) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') + name + (cond || !extra ? '' : '  ' + String(extra).slice(0, 400)),
  );
  if (!cond) fails++;
}

const block =
  '<!-- NAOTA_NHO: {"brain":"/b","items":[{"slug":"kenh-ban","title":"Kênh <bán>","act":"new"},' +
  '{"slug":"xung-ho","title":"Xưng hô","act":"updated"},{"slug":"cu","title":"Cũ","act":"forgot"}]} -->';
const t = N.tach('Đã nhớ: Kênh bán\n' + block);
check(
  'takes the block out, keeps the plain line',
  t.clean === 'Đã nhớ: Kênh bán' && t.nho && t.nho.brain === '/b' && t.nho.items.length === 3,
  JSON.stringify(t),
);
check(
  'a broken block never shows on screen',
  N.tach('x\n<!-- NAOTA_NHO: {oops -->').clean === 'x' &&
    N.tach('x\n<!-- NAOTA_NHO: {oops -->').nho === null,
);
check(
  'no block: text untouched',
  N.tach('bình thường').clean === 'bình thường' && N.tach('bình thường').nho === null,
);
const h = N.lineHtml(t.nho);
check(
  'new memory: Remembered + title + Undo',
  h.includes(vi['nho.saved'] + ': <strong>Kênh &lt;bán&gt;</strong>') &&
    (h.match(/class="ghinho-hoan"/g) || []).length === 1 &&
    h.includes('data-slug="kenh-ban"'),
  h,
);
check(
  'changed and forgotten ones say so, with no Undo',
  h.includes(vi['nho.updated'] + ': <strong>Xưng hô') &&
    h.includes(vi['nho.forgot'] + ': <strong>Cũ'),
);
check(
  'an unknown act is shown as updated, never as new with an Undo',
  !N.lineHtml(
    N.tach('<!-- NAOTA_NHO: {"brain":"b","items":[{"slug":"x","act":"hack"}]} -->').nho,
  ).includes('ghinho-hoan'),
);
const src = read('chat-nho.js');
check(
  'Undo forgets it on the server (not learnt again), success only after the reply',
  src.includes("fetch('/memory/forget'") &&
    /(\w+)\.status !== 200 && \1\.status !== 404\) throw/.test(src),
);
// The real chat-nho.js behind the real chat-wiring.js, on the chat pane.
const pushed = { type: 'push', session_id: 'a', content: 'Đã nhớ: Kênh bán\n' + block, message_id: 50, content_sha: 'z' };
test('a pushed memory line and the same one in a reopened chat are drawn as the quiet line, without reactions', async () => {
  const taken = [];
  const tab = await wiredTab({
    use: ['cards', 'reactions'],
    parts: { NaotaChatReactions: { create: () => ({ register: (el, rec, o) => taken.push([rec.text.slice(0, 7), o.saved]) }) } },
    before: (win) => runInPage(win, 'chat-nho.js'),
  });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  tab.server.all(pushed);
  await tab.tick(10);
  const line = () => tab.all('.tin-nho')[0];
  const looks = () => [tab.all('.tin-nho').length, line().querySelectorAll('.ghinho-hang').length, line().textContent.includes('NAOTA_NHO'), line().querySelectorAll('.ghinho-hoan').length];
  assert.deepEqual(looks(), [1, 3, false, 1]);
  assert.deepEqual(taken.pop(), ['Đã nhớ:', false]);
  tab.server.add('a', 'assistant', pushed.content);
  tab.server.seed('b', 2);
  const again = await tab.reload();
  await again.win.NaotaSessions.open('b');
  taken.length = 0;
  await again.win.NaotaSessions.open('a');
  await again.tick(10);
  const last = again.all('.tin-nho').pop();
  assert.equal(last.querySelectorAll('.ghinho-hang').length, 3);
  assert.deepEqual(taken.filter((x) => x[0] === 'Đã nhớ:').map((x) => x[1]).includes(true), false);
});
test('the memory line is never read aloud, an ordinary pushed message is', async () => {
  const tab = await openVoiceTab({
    beforeStart(win, hosts) {
      runInPage(win, 'chat-nho.js');
      const part = win.NaotaNho;
      hosts.cards.kinds = [{ split: (text) => { const got = part.tach(text); return { text: got.clean, data: got.nho }; }, draw: (data, el) => part.ve(el, data) }];
    },
  });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  await tab.call();
  tab.server.all(pushed);
  await tab.tick(3000);
  assert.deepEqual([tab.all('.tin-nho').length, tab.mouth.said], [1, []]);
  tab.server.all({ ...pushed, content: 'Đã đăng bài', message_id: 51 });
  await tab.tick(3000);
  assert.deepEqual(tab.mouth.said, ['Đã đăng bài']);
});
const html = read('index.html');
check(
  'loaded before app.js',
  html.indexOf('/static/chat-nho.js') > 0 &&
    html.indexOf('/static/chat-nho.js') < html.indexOf('/static/app.js'),
);
const keys = ['nho.saved', 'nho.updated', 'nho.forgot', 'nho.undo', 'nho.undone', 'nho.undo_err'];
check(
  'i18n vi/en',
  keys.every((k) => vi[k] && en[k]),
);
check(
  'CSS: a quiet line, touch-size Undo on phones',
  read('console.css').includes('.ghinho-hoan {') &&
    /\(pointer: coarse\) \{ \.ghinho-hang \{ font-size: 15px; \}/.test(read('console.css')),
);
check('no em dash', !/[–—]/.test(src + keys.map((k) => vi[k] + en[k]).join('')));

if (fails) {
  console.log('\nFAIL ' + fails);
  process.exitCode = 1;
} else console.log('\nOK test_chat_nho');
