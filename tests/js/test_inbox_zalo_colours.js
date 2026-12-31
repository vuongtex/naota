/* Inbox: `{red:Giảm 50%}` in a message Naota sent on Zalo is red text, as the customer saw it.

       node tests/js/test_inbox_zalo_colours.js
*/
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '../..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const CV = read('dashboard/conversations.js');
let bad = 0;
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) bad++;
}

global.window = {};
const media = require('../../dashboard/ht-media.js');
const colour = (html) => media.colours(html, 'zalo_personal');
const same = (name, from, to) => check(name, colour(from) === to);
same('a colour', 'Giá {red:85.000đ} ạ', 'Giá <span class="ht-zalo-red">85.000đ</span> ạ');
same('bold inside', '{big:<strong>a</strong>}', '<span class="ht-zalo-big"><strong>a</strong></span>');
same('bold outside', '<b>{green:a}</b>', '<b><span class="ht-zalo-green">a</span></b>');
same('an unknown mark stays', '{pink:a} {red:} {name}', '{pink:a} {red:} {name}');
same('never in an attribute', '<a href="x{red:b}">c</a>', '<a href="x{red:b}">c</a>');

// Every name the sending side turns into a style has a look of its own here.
const names = [...read('server/zalo_markup.py').match(/\{\(\?P<cname>([a-z|]+)\)/)[1].split('|')];
const css = read('dashboard/console.css');
names.forEach((n) =>
  check('looks: ' + n, colour(`{${n}:a}`).includes('ht-zalo-' + n) && css.includes(`.ht-zalo-${n} {`)),
);
check('no other channel has them', media.colours('{red:a}', 'telegram') === '{red:a}');
check(
  'the bubble uses it, for messages we sent',
  /sender_type !== 'customer' && _conv && window\.NaotaHtMedia\)\s*bodyHtml = window\.NaotaHtMedia\.colours\(bodyHtml, _conv\.channel\)/.test(CV),
);

const line = (text) => media.tomTat(text, (k) => k);
check('chat list and pins show the words', line('Giá {red:85k} ạ') === 'Giá 85k ạ');
check('also when the preview was cut short', line('Giá {red:85') === 'Giá 85');
check('other braces stay', line('{a: 1}') === '{a: 1}');
process.exit(bad ? 1 : 0);
