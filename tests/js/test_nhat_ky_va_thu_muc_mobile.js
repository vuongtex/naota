/* The "Thư mục" tab of the Chat page on a PHONE.

       node tests/js/test_nhat_ky_va_thu_muc_mobile.js

   It once showed a blank area: no error, no message. The tab does not build its own tree; it
   BORROWS the main screen's .man-trai node, and console.css hides .man-trai entirely on phones.
   The hiding rule travelled with the node: every CSS rule attached to a borrowed node comes along.
   (Markdown in the change log is covered by test_update_page.js.) */
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (name) => fs.readFileSync(path.join(dashboardDir, name), 'utf8');
const styleCss = readDashboard('style.css');
const consoleCss = readDashboard('console.css');

const failedNames = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failedNames.push(label);
}

// ---- 1. The folder tab must show up on a phone ----

// The bug only exists because console.css hides .man-trai on narrow screens. If that rule is
// ever removed the checks below stop meaning anything, so guard the premise as well.
check(
  'điều kiện gốc: console.css vẫn ẩn .man-trai ở màn hẹp',
  /\.man-trai \{ display: none;/.test(consoleCss),
);

const borrowedPaneRule = /\.benphien-o2 > \.man-trai \{([^}]*)\}/.exec(styleCss);
check('tìm ra luật cho panel Vault khi node bị mượn', !!borrowedPaneRule);
check(
  'CANARY: node mượn được bật hiện lại, không thì cả tab trắng trơn',
  !!borrowedPaneRule && /display:\s*flex/.test(borrowedPaneRule[1]),
);
// Two classes beat the single-class rule inside the media query, with no !important needed.
// Drop it to one class and the hiding rule wins again: a blank tab, and the code looks fine.
check(
  'CANARY: bộ chọn dùng hai lớp để thắng luật một lớp trong media query',
  /\.benphien-o2 > \.man-trai/.test(styleCss),
);
// An inactive pane must still be display:none, or the folder tree drops under the chat list.
check('pane không được chọn vẫn bị ẩn', /\.benphien-o2 \{ display: none;/.test(styleCss));

console.log('');
if (failedNames.length) {
  console.log('THẤT BẠI ' + failedNames.length + ': ' + failedNames.join(', '));
  process.exit(1);
}
console.log('OK - test_nhat_ky_va_thu_muc_mobile: mọi mục đều qua');
