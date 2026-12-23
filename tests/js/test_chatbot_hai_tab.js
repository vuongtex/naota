/* Trang Chatbot chỉ còn HAI tab: Hòm thư và Bot.

   Chạy:  node tests/js/test_chatbot_hai_tab.js

   Vì sao gộp: trước đây thêm kênh ("Kênh của bot") và tạo bot ("Tạo chatbot") ở hai tab riêng, người dùng phải tự nhớ
   thứ tự rồi quay lại tick đúng kênh vừa thêm, thấy "khó hiểu". Giờ tab Bot có danh sách bot ở trên và mục
   "Kênh chưa có bot" ngay bên dưới.

   Các chỗ dễ hỏng (mất tính năng, hoặc sai mà không ai thấy) được giữ ở đây:
   1. Tab id cũ "kenh" và "chatbot" (console.js, link, bookmark cũ) vẫn mở đúng chỗ mới.
   2. Vẫn quản lý được kênh: kênh đã gắn bot không còn thẻ riêng, nên chip kênh trên thẻ bot phải bấm được để sửa,
      xoá. Riêng kênh kiểu tài khoản (Zalo cá nhân) là kết nối của trang Kết nối, chip chỉ để xem.
   3. Khi xem "mọi brain", kênh của bot thuộc brain khác vẫn được liệt kê, dù bot đó không hiện ở trang này.
   4. Dòng bị khoá trong form không được đếm là đã tick: chỉ `.cb-tk-o` là kênh đã chọn. Dòng khoá mà mang lớp đó thì
      bot bị gắn vào kênh của bot khác, server từ chối và form báo một lỗi khó hiểu.
   5. Icon robot bị chê xấu: trang Chatbot và Hòm thư không dùng lại icon `bot`.
*/
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
const CV = require('fs')
  .readdirSync(path.join(root, 'dashboard'))
  .filter((name) => /^(inbox[-_]|channel_).*\.js$/.test(name))
  .map((name) => read('dashboard/' + name))
  .join('\n');
const CB = read('dashboard/chatbots.js');
const CON = read('dashboard/console.js');
const CSS = read('dashboard/console.css') + read('dashboard/style.css');
const VI = JSON.parse(read('dashboard/i18n/vi.json'));
const EN = JSON.parse(read('dashboard/i18n/en.json'));

let fails = [];
function check(name, cond, extra) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') + name + (cond || extra === undefined ? '' : '  [' + extra + ']'),
  );
  if (!cond) fails.push(name);
}

// ---- 1. hai tab, id cũ vẫn chạy ----
// Chatbot v5: four tabs again, Hội thoại · Bot · Kênh · Thống kê; the channel accounts moved to "kenh".
check(
  "console.js chọn tab Bot khi vào bằng id trang cũ 'chatbots'",
  /chonTab\(['"]bot['"], true\)/.test(CON),
);
check(
  'nhãn tab: Hội thoại, Bot, Kênh, Thống kê (vi, en); khoá tab cũ đã bỏ',
  // Each tab reads its label from its own key, and that key has real text in both languages.
  /"ib\.tab_inbox"/.test(CV) && /"ht\.tab_bot"/.test(CV) && /"ib\.tab_kenh"/.test(CV) && /"ib\.tab_stats"/.test(CV) &&
    ['ib.tab_inbox', 'ht.tab_bot', 'ib.tab_kenh', 'ib.tab_stats'].every(
      (k) => String(VI[k] || '').trim() !== '' && String(EN[k] || '').trim() !== '',
    ) &&
    new Set(['ib.tab_inbox', 'ht.tab_bot', 'ib.tab_kenh', 'ib.tab_stats'].map((k) => VI[k])).size === 4 &&
    !('ht.tab_kenh' in VI) &&
    !('ht.tab_chatbot' in VI) &&
    !('ht.tab_kenh' in EN) &&
    !('ht.tab_chatbot' in EN),
);

// ---- 2. tab Kênh (channel-desk.js qua channel-desk-host.js) ----
// Nút nối kênh, ô xem mọi bộ não, câu "chưa có nick hay Page nào": test_channel_desk.js và test_channel_desk_wiring.js.
const HOST = read('dashboard/channel-desk-host.js');
check(
  'CANARY: xem mọi brain thì liệt kê MỌI tài khoản, kể cả kênh đang do bot của brain KHÁC trực (không lọc theo bot_id)',
  /const listed = \(page\) => \(page\.accounts\(\) \|\| \[\]\)\.filter\(\(a\) => a && a\.account_key\);/.test(HOST) &&
    !/bot_id|bot_brain/.test(HOST) &&
    /setAllBrains\(on\)/.test(CV) && /tat_ca: 1/.test(CV),
);

// ---- 3. chip kênh trên thẻ bot: quản lý kênh không mất ----
check(
  'chip kênh kiểu bot là NÚT bấm được, gọi NaotaConversations.suaKenh',
  /if \(channel\.kind === 'bot'\) \{[\s\S]{0,200}?return `<button type="button" class="bot-kenh-the cb-kenh-sua" data-tk="/.test(
    CB,
  ) &&
    /const editChannel = conversations\(\) && conversations\(\)\.suaKenh/.test(CB) &&
    /const conversations = \(\) => window\.NaotaConversations/.test(CB),
);
check(
  'chip kênh kiểu tài khoản (Zalo cá nhân) chỉ để đọc',
  /return `<span class="bot-kenh-the" title="/.test(CB),
);
check(
  "chip 'Thêm kênh' trên thẻ mở form Sửa thẳng ở bước chọn kênh",
  /class="bot-kenh-the bot-kenh-them"/.test(CB) &&
    /openBotForm\(bot, \{ buoc: 1 \}\)/.test(CB) &&
    /step: \(preset && preset\.buoc\) \|\| \(editing \? 2 : 1\),/.test(CB),
);

// ---- 4. form Bot mới: kênh khoá ----
check(
  'form nạp danh sách kênh đang có bot từ server (tai_khoan_ban)',
  /page\.takenAccounts = data\.tai_khoan_ban \|\| \[\];/.test(CB),
);
check(
  'dòng khoá ghi tên bot đang giữ, kèm brain khi khác brain đang mở',
  /cb\.tk_khoa/.test(CB) &&
    /cb\.tk_khoa_brain/.test(CB) &&
    /account\.bot_brain !== activeBrain\(\)/.test(CB) &&
    VI['cb.tk_khoa'] &&
    EN['cb.tk_khoa'],
);
const khoa = (CB.match(/function lockedAccountRow\([\s\S]*?'<\/span><\/div>'\n/) || [''])[0];
check(
  'CANARY: dòng khoá KHÔNG có ô tick và KHÔNG mang lớp cb-tk-o (không thì bị đếm là kênh đã chọn)',
  khoa.length > 50 && khoa.indexOf('<input') < 0 && khoa.indexOf('cb-tk-o') < 0,
  khoa.length,
);
check(
  'kênh của chính bot đang sửa không hiện thành khoá',
  /page\.takenAccounts\s*\.filter\(\(account\) => !ownIds\.has\(account\.id\)\)/.test(CB),
);

// ---- 5. icon ----
const dungBot = (s) => /ic\(["']bot["']/.test(s);
check(
  'CANARY: chatbots.js và hộp thư không dùng icon robot',
  !dungBot(CB) && !dungBot(CV),
);
check(
  'icon mới: tai nghe cho tab, người cho Agent',
  /\["bot", "headset", "ht\.tab_bot"\]/.test(CV) &&
    /ic\('user-round'\)\} \$\{escHtml\(agentName\)\}/.test(CB) &&
    /const agentName = bot\.agent_name \|\|/.test(CB),
);

// ---- 6. giao diện ----
check(
  'có kiểu cho mục kênh, chip bấm được và dòng khoá',
  /\.hthoai-kenh-sec \{/.test(CSS) &&
    /\.cb-kenh-sua|button\.bot-kenh-the/.test(CSS) &&
    /\.bot-kenh-them \{/.test(CSS) &&
    /\.bot-tk-khoa \{/.test(CSS),
);
const moi = ['ht.xoa_kenh', 'cb.sua_kenh_title', 'cb.tk_khoa', 'cb.tk_khoa_brain'];
check(
  'khoá mới có ở cả vi và en',
  moi.every((k) => VI[k] && EN[k]),
  moi.filter((k) => !VI[k] || !EN[k]).join(','),
);
check(
  'mọi khoá mới đều được mã dùng',
  // Both files now write JS strings in single quotes; accept either quote in each.
  moi.every((k) => [CV, CB].some((s) => s.indexOf('"' + k + '"') > 0 || s.indexOf("'" + k + "'") > 0)),
  moi
    .filter((k) => [CV, CB].every((s) => s.indexOf('"' + k + '"') < 0 && s.indexOf("'" + k + "'") < 0))
    .join(','),
);
const cu = ['tab Kênh của bot', 'tab Chatbot', 'Bot channels tab', 'Chatbot tab'];
check(
  'từ điển không còn chỉ người dùng sang tab đã bỏ',
  !cu.some((c) => JSON.stringify(VI).indexOf(c) >= 0 || JSON.stringify(EN).indexOf(c) >= 0),
  cu
    .filter((c) => JSON.stringify(VI).indexOf(c) >= 0 || JSON.stringify(EN).indexOf(c) >= 0)
    .join(','),
);
check(
  'không dùng em dash trong test này và mã mới',
  fs.readFileSync(__filename, 'utf8').indexOf(String.fromCharCode(0x2014)) < 0 &&
    CV.indexOf(String.fromCharCode(0x2014)) < 0 &&
    CB.indexOf(String.fromCharCode(0x2014)) < 0,
);

if (fails.length) {
  console.log('\nĐỎ: ' + fails.length + ': ' + fails.join(' | '));
  process.exit(1);
}
console.log('\nOK: trang Chatbot hai tab');
