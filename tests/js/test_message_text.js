'use strict';
const { test, run, assert, WORDS } = require('./fake_page.js');
const T = require('../../dashboard/message-text.js');
const C = require('../../dashboard/reaction-core.js');
const find = (q, text) => { const h = T.findQuote(T.prepareQuote(q), text); return h && { rank: h.rank, words: text.slice(h.start, h.end) }; };

test('M2 time: seconds, ms, ISO; broken or missing gives nothing', () => {
  const d = new Date(2026, 11, 3, 9, 5);
  for (const ts of [d.getTime(), d.getTime() / 1000, String(d.getTime()), '2026-12-03T09:05:00', '2026-12-03 09:05:00']) assert.equal(T.clock(ts).time, '09:05');
  assert.deepEqual([T.clock(d.getTime()).day, T.clock(d.getTime()).weekday], ['03', 4]);
  for (const ts of [null, undefined, '', 0, -5, 'hôm qua', NaN, true, {}]) assert.equal(T.clock(ts), null);
});
test('M2 long message: over 10 lines or over 900 characters', () => {
  assert.equal(T.isLong(Array(10).fill('a').join('\n')), false);
  assert.equal(T.isLong(Array(11).fill('a').join('\n')), true);
  assert.equal(T.isLong('a'.repeat(900)), false);
  assert.equal(T.isLong('a'.repeat(901)), true);
});
test('M3 compose: example 1, and either half alone', () => {
  assert.equal(T.composeQuote('áo mưa trẻ em', 'còn mấy cái?'), '> áo mưa trẻ em\n\ncòn mấy cái?');
  assert.equal(T.composeQuote('', '  giữ nguyên \n'), '  giữ nguyên \n');
  assert.equal(T.composeQuote('chỉ trích', '  '), '> chỉ trích');
  assert.equal(T.composeQuote('a\n\n\n\nb', 'c'), '> a\n>\n> b\n\nc');
});
test('M3 compose: 1200 kept whole, longer cut between words with an ellipsis', () => {
  const words = 'từng chữ '.repeat(200);
  const exact = words.slice(0, 1199) + 'x';
  assert.equal(T.splitQuote(T.composeQuote(exact, 'q')).quote, exact);
  const cut = T.splitQuote(T.composeQuote(words, 'q')).quote;
  assert.ok(cut.length <= 1200 && /(từng|chữ) …$/.test(cut), cut.slice(-10));
  assert.ok(T.composeQuote('😀'.repeat(1300), '').endsWith('😀 …'));
});
test('M3 split: contract form, old form without the space, no quote stays as is', () => {
  assert.deepEqual(T.splitQuote('> a\n>\n> b\n\nhỏi\n> x'), { quote: 'a\n\nb', rest: 'hỏi\n> x' });
  assert.deepEqual(T.splitQuote('>a\r\n\r\nhỏi'), { quote: 'a', rest: 'hỏi' });
  assert.deepEqual(T.splitQuote(' không > có\n'), { quote: '', rest: ' không > có\n' });
  assert.deepEqual(T.splitQuote('> a'), { quote: 'a', rest: '' });
});
test('M3 preview: one plain line, long ones cut', () => {
  assert.equal(T.previewQuote('## Giá **sỉ**\n- [Lụa](http://a.b/c) `120k`'), 'Giá sỉ Lụa 120k');
  const p = T.previewQuote('chữ '.repeat(80));
  assert.ok(p.endsWith('…') && p.length <= 90 && p.length > 80);
});
test('G2 first line with words: signs, tables, code, hidden blocks dropped', () => {
  assert.equal(T.firstLine('## Giá **sỉ** tháng 7'), 'Giá sỉ tháng 7');
  assert.equal(T.firstLine('```js\nlet a\n```\n---\n|---|---|\n> - *Kế hoạch* [tuần](http://x)'), 'Kế hoạch tuần');
  assert.equal(T.firstLine('| Món | Giá |\n|---|---|'), 'Món · Giá');
  assert.equal(T.firstLine('cột ma_don_hang và `a*b*c` __đậm__'), 'cột ma_don_hang và a*b*c đậm');
  assert.equal(T.firstLine('2 * 3 * 4 = 24 <b>x</b>'), '2 * 3 * 4 = 24 <b>x</b>');
});
test('G L3-4 text cut inside a code or hidden block never becomes a label', () => {
  assert.equal(T.firstLine('<!-- ẨN bí mật'), '');
  assert.equal(T.firstLine('```\nmã nguồn dở'), '');
  assert.equal(T.firstLine('<!-- a -->\nThật\n<!-'), 'Thật');
  assert.equal(T.firstLine('Giá **sỉ bị cắt'), 'Giá sỉ bị cắt');
  assert.equal(T.firstLine('```\n<!-- trong mã\n```\nThật'), 'Thật');
});
test('G3 title: first heading, else first line; readers count accents and emoji as one', () => {
  assert.equal(T.titleOf('Mở đầu\n\n# Bảng giá'), 'Bảng giá');
  assert.equal(T.titleOf('Mở đầu\nhai'), 'Mở đầu');
  assert.equal(T.titleOf('```\nx\n```'), '');
  const family = '👨‍👩‍👧';
  assert.equal(T.clip(family.repeat(5), 5), family.repeat(5));
  assert.equal(T.clip(family.repeat(6), 5), family.repeat(4) + '…');
});
test('M3 find: formatting, case, spaces, punctuation, accent encoding', () => {
  assert.deepEqual(find('Lụa 120k', 'Giá: 1. Lụa   120k, hết'), { rank: 3, words: 'Lụa   120k' });
  assert.deepEqual(find('1. **Lụa** 120k', 'Lụa\n120K'), { rank: 3, words: 'Lụa\n120K' });
  assert.equal(find('tiếng Việt'.normalize('NFD'), 'nói TIẾNG VIỆT nhé').words, 'TIẾNG VIỆT');
  assert.equal(find('tiếng Việt', 'nói tiếng Việt'.normalize('NFD')).words, 'tiếng Việt'.normalize('NFD'));
  assert.equal(find('đa dạng', 'da dang'), null);
  assert.equal(find('đo', 'do'), null);
  assert.equal(find('???', 'thật à ???').words, '???');
});
test('M3 find: cut tail found, short partial refused, long partial accepted', () => {
  const long = 'Kế hoạch tuần này gồm ba việc chính là chụp ảnh sản phẩm mới, viết bài giới thiệu và trả lời khách cũ. ';
  assert.equal(find(T.clip(long.repeat(20), 1200), long.repeat(20)).rank, 3);
  assert.equal(find('áo mưa trẻ em màu xanh', 'có áo mưa trẻ em màu đỏ'), null);
  const hit = find(long + 'Đoạn này không còn ở đâu nữa.', 'x ' + long);
  assert.equal(hit.rank, 1);
  assert.ok(hit.words.startsWith('Kế hoạch') && hit.words.endsWith('khách cũ'));
});
test('M3 find: a short passage prefers whole words', () => {
  assert.equal(find('ba', 'bao nhiêu, ba cái').words, 'ba');
  assert.equal(find('bao', 'baobab').rank, 2);
});
test('M4 table: six, in order, and what each press does', () => {
  assert.equal(C.list().map((r) => r.emoji).join(' '), '👍 ❤️ 😂 😮 😢 😡');
  assert.deepEqual(C.list().map((r) => r.value), ['like', 'love', 'haha', 'wow', 'sad', 'angry']);
  assert.deepEqual([C.emojiOf('sad'), C.emojiOf('x'), C.emojiOf('constructor')], ['😢', '', '']);
  assert.deepEqual([C.cornerNext(null), C.cornerNext({ value: 'sad' }), C.cornerNext({ value: 'none' })], ['like', 'none', 'like']);
  assert.deepEqual([C.pickNext('sad', 'sad'), C.pickNext('sad', 'love')], ['none', 'love']);
});
test('M8 request body: unknown values, reasons and axis dropped, comment cut at 500', () => {
  assert.deepEqual(C.requestBody({ value: 'zzz', reasons: ['missing', 'x', 'missing', 'toString'], axis: 'q', comment: 'é'.repeat(501), nonce: 'n'.repeat(120) }),
    { value: 'none', reasons: ['missing'], axis: '', comment: 'é'.repeat(500), nonce: 'n'.repeat(100) });
  const b = C.requestBody({ value: 'like', axis: 'should_speak', seenSha: 'abc', nonce: 'n' });
  assert.deepEqual(b, { value: 'like', reasons: [], axis: 'should_speak', comment: '', nonce: 'n', seen_sha: 'abc' });
});
test('M8 anti-duplicate code: kept after 0 and 5xx, new after 2xx, 4xx or other content, per message', () => {
  let n = 0;
  const k = C.nonceKeeper(() => 'n' + (++n));
  assert.equal(k.take('a', { value: 'like' }), 'n1');
  k.answered('a', 0); assert.equal(k.take('a', { value: 'like' }), 'n1');
  k.answered('a', 503); assert.equal(k.take('a', { value: 'like' }), 'n1');
  assert.equal(k.take('b', { value: 'like' }), 'n2');
  assert.equal(k.take('a', { value: 'sad' }), 'n3');
  k.answered('a', 200); assert.equal(k.take('a', { value: 'sad' }), 'n4');
  k.answered('a', 409); assert.equal(k.take('a', { value: 'sad' }), 'n5');
  const real = C.nonceKeeper();
  assert.notEqual(real.take('a', { value: 'like' }), real.take('b', { value: 'like' }));
});
test('M4 example 6: two loves and one haha; blank rows dropped; old reasons have words', () => {
  const s = C.summary([{ name: 'A', value: 'haha' }, { name: 'B', value: 'love' }, { name: 'C', value: 'love' }, { name: 'D', value: 'none', reasons: [], comment: ' ' }]);
  assert.deepEqual([s.top, s.total, s.rows.length], [['love', 'haha'], 3, 3]);
  assert.equal(C.summary(['like', 'sad', 'wow', 'angry'].map((value) => ({ name: value, value }))).top.length, 3);
  assert.equal(C.summary(null).total, 0);
  for (const r of ['on_point', 'wrong_facts', 'missing', 'too_long', 'unclear', 'off_topic', 'should_speak', 'should_silent']) assert.ok(WORDS.vi[C.reasonKey(r)], r);
});
test('words: both languages hold the same keys, every key in the code exists, no long dash', () => {
  const fs = require('fs');
  assert.deepEqual(Object.keys(WORDS.vi), Object.keys(WORDS.en));
  const used = new Set();
  for (const f of ['chat-kit', 'message-text', 'enter-key', 'message-actions', 'quote-jump', 'reaction-core', 'reaction-view', 'chat-reactions', 'message-gestures', 'hold-sheet', 'pin-bar', 'chat-pins', 'chat-outline'].map((n) => n + '.js')) {
    const src = fs.readFileSync(__dirname + '/../../dashboard/' + f, 'utf8');
    assert.ok(!src.includes('\u2014'), f);
    for (const m of src.matchAll(/'((?:nmsg|nnav)\.[\w.]+)'/g)) used.add(m[1]);
  }
  for (const k of used) assert.ok(WORDS.vi[k], k);
  for (const k of Object.keys(WORDS.vi)) assert.ok(used.has(k), 'unused ' + k);
});
test('files load in Node without a page', () => {
  for (const f of ['chat-kit', 'enter-key', 'message-actions', 'quote-jump', 'reaction-view', 'chat-reactions', 'message-gestures', 'hold-sheet', 'pin-bar', 'chat-pins', 'chat-outline']) {
    assert.equal(typeof require('../../dashboard/' + f + '.js'), 'object');
  }
});
run();
