/* Khung chat tải tin dần, và phân trang ở trang Kỹ năng.

       node tests/js/test_chat_tai_dan.js

   Hai chuyện ở chung một file vì là một bài: danh sách dài thì đừng đổ ra hết một lần.

   Khung chat (mở có limit, tải trang cũ, giữ chỗ đang đọc, qua được F5) nay do test_chat_reopen.js
   và test_chat_follow_wiring.js giữ. Ở đây còn một bẫy: đầu khung có những thứ trang dán sẵn (thanh
   mốc hội thoại, thanh ghim). Hàng tải tin cũ và tin cũ phải nằm dưới chúng, không chen lên trước.

   Phần trang Kỹ năng canh chuyện chép khối: repo có sẵn pager() dùng chung cho nhật ký loop,
   trang Tự học và trang Tiết kiệm. Viết thêm bản thứ hai cho Kỹ năng thì lần sửa đầu đã lệch. */
const fs = require('fs');
const path = require('path');
const { openTab } = require('./chat_frame_kit.js');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (file) => fs.readFileSync(path.join(dashboardDir, file), 'utf8');
const consoleSrc = readDashboard('console.js');
const studioSrc = readDashboard('studio.js');
const styleSrc = readDashboard('style.css');
const viStrings = JSON.parse(readDashboard('i18n/vi.json'));
const enStrings = JSON.parse(readDashboard('i18n/en.json'));

const failures = [];
const check = (label, passed) => {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failures.push(label);
};

// ===== A. Đầu khung chat: thứ trang dán sẵn vẫn đứng đầu =====
async function checkTopOfChat() {
  const tab = await openTab();
  tab.server.seed('dai', 200);
  await tab.win.NaotaSessions.open('dai');
  const rail = tab.win.document.createElement('div');
  rail.className = 'thanh-moc';
  tab.area.insertBefore(rail, tab.area.firstChild);
  const top = () => tab.area.children.slice(0, 3).map((el) => el.className.split(' ')[0]).join();
  await tab.win.NaotaSessions.older();
  check('tải tin cũ: thanh mốc vẫn trên cùng, rồi hàng tải, rồi tin', top() === 'thanh-moc,cu-seed,msg');
  while (tab.win.NaotaChatPinHost.hasOlder()) await tab.win.NaotaSessions.older();
  check('hết tin cũ: hàng tải biến mất, thanh mốc còn', top() === 'thanh-moc,msg,msg');
  await tab.win.NaotaSessions.new();
  check('hội thoại mới: khung trống hẳn để câu mời (:empty) hiện ra', tab.area.childNodes.length === 0);
}

// ===== D. Chữ hiển thị và CSS =====
for (const key of ['app.older_load', 'app.older_loading']) {
  check('chuỗi ' + key + ' có ở cả vi và en', !!viStrings[key] && !!enStrings[key]);
}
check('chuỗi tiếng Việt có dấu', /[ăâêôơưđáàảãạ]/i.test(viStrings['app.older_load']));
check(
  'có CSS cho mồi tải tin cũ',
  styleSrc.indexOf('.cu-seed') !== -1 && styleSrc.indexOf('.cu-nut') !== -1,
);

// ===== E. Trang Kỹ năng phân trang bằng chính pager() sẵn có =====
check(
  'console.js đưa pager ra cho module khác dùng',
  /window\.NaotaPager = pager;/.test(consoleSrc),
);
check('pager nhận cả Node lẫn chuỗi HTML', /if \((\w+) && \1\.nodeType\)/.test(consoleSrc));
check(
  'trang Kỹ năng gọi pager chung, không tự viết bản khác',
  /window\.NaotaPager\(holder, shown, SKILLS_PER_PAGE, cardsFor[,)]/.test(studioSrc),
);
// Bật/tắt skill ở trang 3 từng nhảy về trang 1 vì pager giữ số trang trong biến cục bộ. Giờ
// trang Kỹ năng truyền trang đang xem vào và nhận lại mỗi khi lật.
check(
  'trang Kỹ năng nhớ trang đang xem thông qua pager',
  /page: skillView\.page,\s*onPage: \(page\) => \{\s*skillView\.page = page;\s*\}/.test(studioSrc),
);
check('số skill mỗi trang là một hằng số', /const SKILLS_PER_PAGE = \d+;/.test(studioSrc));
check(
  'thẻ skill là hàm riêng để trang nào cũng dựng lại được',
  /function skillCard\(skill\) \{/.test(studioSrc) &&
    /for \(const skill of slice\) fragment\.appendChild\(skillCard\(skill\)\)/.test(studioSrc),
);
// Chọn tất cả phải lấy cả danh sách đang lọc chứ không chỉ trang đang hiện. Bài học đã ghi ở
// test_chon_skill_va_phan_trang.js: lọc xong mà đọc trạng thái từ DOM là mất tick.
check(
  'Chọn tất cả vẫn lấy cả danh sách đang lọc, không chỉ trang đang hiện',
  /const slugs = exportableSlugs\(visibleSkills\(\)\);/.test(studioSrc) &&
    /skills\.filter\(\(skill\) => !skill\.system\)\.map\(\(skill\) => skill\.slug\)/.test(studioSrc),
);
check(
  'lật trang thì tick được lấy lại từ Set',
  /box\.checked = picked\[kind\]\.has\(slug\);/.test(studioSrc),
);
check(
  'hàng phân trang trong danh sách skill căn giữa',
  /\.sk2-list \.nt-pager\{justify-content:center\}/.test(studioSrc),
);

checkTopOfChat()
  .catch((err) => check('khung chat chạy được: ' + ((err && err.stack) || err), false))
  .then(() => {
    console.log('');
    if (failures.length) {
      console.log('ĐỎ ' + failures.length + ' mục');
      process.exit(1);
    }
    console.log('Tất cả xanh.');
  });
