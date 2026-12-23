/* Nút phóng to khung chat giờ chuyển sang trang "Trò chuyện"; lớp phủ nổi cũ đã bị gỡ.

       node tests/js/test_chat_zoom_sang_trang.js

   Anh Vương muốn bỏ khung zoom của màn Naota: phóng to thì sang hẳn trang Trò chuyện, và trang
   đó có nút thu nhỏ để quay lại màn Naota.

   Lý do: lớp phủ .chat-stage và trang Trò chuyện cùng giành bốn node của HUD (#chatArea,
   #attachBar, #modelBar, #hudVoice). Hai nơi tranh một bộ node nên navigateTo, openFilesAt,
   renderChat đều phải nhớ "thu lớp phủ lại", quên một chỗ là node bị nuốt mất (đã từng xảy ra).
   Gỡ lớp phủ là hết luôn loại lỗi đó.

   Phía phóng to (nút, NaotaChatStage) nay nằm trong chat-frame.js, test_chat_reopen.js giữ ("7 the stage").
   Test này giữ phần còn lại của trang.

   Test giữ cả hai phía: lớp phủ phải không còn, và lối đi mới phải có thật ở hai đầu (phóng to
   thì sang trang, trên trang có nút về). Thiếu một đầu là người dùng bị kẹt. */
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(dashboardDir, name), 'utf8');

const consoleJs = read('console.js');
const styleCss = read('style.css');
const sessionsJs = read('sessions-ui.js');
const indexHtml = read('index.html');

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

// Phần chú thích của các file này còn nhắc tên lớp phủ cũ để giải thích vì sao gỡ; phải bỏ chú
// thích ra trước khi dò, không thì bắt nhầm chính lời giải thích.
const blockComments = /\/\*[\s\S]*?\*\//g;
const withoutComments = (source) =>
  source.replace(blockComments, '').replace(/(^|[^:])\/\/.*$/gm, '$1');
const consoleCode = withoutComments(consoleJs);
const cssCode = styleCss.replace(blockComments, '');

const absentFrom = (source, ...needles) => needles.every((needle) => source.indexOf(needle) === -1);
const presentIn = (source, needle) => source.indexOf(needle) !== -1;

// Số phiên bản ?v= của một file tĩnh trong index.html, -1 nếu không thấy.
function cacheVersion(fileName) {
  const found = indexHtml.match(new RegExp(fileName.replace('.', '\\.') + '\\?v=(\\d+)'));
  return found ? Number(found[1]) : -1;
}

function overlayGoneFromCss() {
  // Luật CSS chết làm người đọc sau tưởng lớp phủ vẫn còn dùng.
  check('CANARY: CSS hết luật .chat-stage', !/\.chat-stage[\s{.,:]/.test(cssCode));
  check('CSS hết luật body.chat-zoomed', absentFrom(cssCode, 'chat-zoomed'));
  check('CSS hết luật .chat-side (cột trái lớp phủ)', !/\.chat-side[\s{.,:]/.test(cssCode));
  // Còn CSS của danh sách hội thoại thì giữ, trang Trò chuyện đang dùng.
  const kept = [
    ['danh sách hội thoại (.benphien-muc)', /\.benphien-muc \{/],
    ['ô tìm kiếm (.benphien-tim)', /\.benphien-tim \{/],
    ['nút Lịch sử (#nt-sess-btn)', /#nt-sess-btn \{/],
  ];
  for (const [what, rule] of kept) check('vẫn giữ CSS ' + what, rule.test(cssCode));
}

function chatPageHasWayBack() {
  // Vào được mà không có nút ra ở đúng chỗ vừa bấm là kẹt.
  check('CANARY: trang Trò chuyện có nút thu nhỏ', presentIn(consoleJs, 'id="cpMinBtn"'));
  check(
    'nút thu nhỏ đưa về màn Naota',
    /#cpMinBtn["']\)\.onclick = \(\) => navigateTo\(["']home["']\)/.test(consoleCode),
  );
  check('nút thu nhỏ có chữ nói rõ việc nó làm', /Thu nhỏ/.test(consoleJs));
}

function nothingWaitsForOverlay() {
  check('sessions-ui.js vẫn dựng nút Lịch sử', presentIn(sessionsJs, 'nt-sess-btn'));
  check('CANARY: navigateTo không còn thu lớp phủ', absentFrom(consoleCode, 'NaotaChatStage'));
  check(
    'sessions-ui đóng drawer theo #chatPage, không theo .chat-stage',
    presentIn(sessionsJs, "getElementById('chatPage')") &&
      absentFrom(withoutComments(sessionsJs), '.chat-stage'),
  );
  // Mốc màn hẹp phải trùng @media của trang Trò chuyện; lệch thì có khoảng cỡ màn mà drawer
  // chọn xong không tự đóng.
  check(
    'mốc màn hẹp trùng trang Trò chuyện (860px)',
    /const NARROW_SCREEN_PX = 860;/.test(sessionsJs) &&
      /window\.innerWidth < NARROW_SCREEN_PX/.test(sessionsJs) &&
      presentIn(consoleJs, '@media (max-width:860px)'),
  );
}

function staticFilesBumped() {
  const minimums = [
    ['sessions-ui.js', 7],
    ['style.css', 53],
  ];
  for (const [fileName, least] of minimums) {
    check(fileName + ' đã tăng số phiên bản', cacheVersion(fileName) >= least);
  }
  check(
    'chú thích nút phóng to nói đúng việc nó làm',
    /id="troPhongNut"[^>]*title="[^"]*Trò chuyện/.test(indexHtml),
  );
}

overlayGoneFromCss();
chatPageHasWayBack();
nothingWaitsForOverlay();
staticFilesBumped();

if (failed.length) {
  console.log(
    '\nFAIL - test_chat_zoom_sang_trang: ' + failed.length + ' lỗi: ' + failed.join(', '),
  );
  process.exit(1);
}
console.log('\nOK - test_chat_zoom_sang_trang: tất cả pass');
