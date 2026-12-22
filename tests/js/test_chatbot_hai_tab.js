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
const CV = read('dashboard/conversations.js');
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
  'bốn tab: inbox, bot, kenh, thongke',
  /var TABS = \['inbox', 'bot', 'kenh', 'thongke'\];/.test(CV),
);
check(
  "id tab cũ 'chatbot' được đổi về 'bot' ('kenh' là tab Kênh thật)",
  /var LEGACY_TABS = \{ chatbot: 'bot' \};/.test(CV) &&
    /function normalizeTab\(raw\) \{\s*return LEGACY_TABS\[raw\] \|\| raw;\s*\}/.test(CV),
);
check(
  'chonTab, render và moTu đều chuẩn hoá id tab',
  /tabId = normalizeTab\(tabId\);\s*\n\s*if \(TABS\.indexOf\(tabId\) < 0\) return;/.test(CV) &&
    /TABS\.indexOf\(normalizeTab\(_pendingOpen\.tab\)\) >= 0\)\s*_tab = normalizeTab\(_pendingOpen\.tab\)/.test(
      CV,
    ) &&
    /var tabId = normalizeTab\(_pendingOpen\.tab \|\| ''\);/.test(CV),
);
check(
  "console.js chọn tab Bot khi vào bằng id trang cũ 'chatbots'",
  /chonTab\(['"]bot['"], true\)/.test(CON),
);
check(
  'nhãn tab: Hội thoại, Bot, Kênh, Thống kê (vi, en); khoá tab cũ đã bỏ',
  // Each tab reads its label from its own key, and that key has real text in both languages.
  /inbox: \['ib\.tab_inbox',/.test(CV) &&
    /bot: \['ht\.tab_bot',/.test(CV) &&
    /kenh: \['ib\.tab_kenh',/.test(CV) &&
    /thongke: \['ib\.tab_stats',/.test(CV) &&
    ['ib.tab_inbox', 'ht.tab_bot', 'ib.tab_kenh', 'ib.tab_stats'].every(
      (k) => String(VI[k] || '').trim() !== '' && String(EN[k] || '').trim() !== '',
    ) &&
    new Set(['ib.tab_inbox', 'ht.tab_bot', 'ib.tab_kenh', 'ib.tab_stats'].map((k) => VI[k])).size === 4 &&
    !('ht.tab_kenh' in VI) &&
    !('ht.tab_chatbot' in VI) &&
    !('ht.tab_kenh' in EN) &&
    !('ht.tab_chatbot' in EN),
);
check(
  'tab Bot dựng danh sách bot (chatbots.js); tài khoản kênh nằm ở tab Kênh',
  /function renderBot\(pane\)/.test(CV) &&
    /class="ht-tab-bot"><div class="ht-bot-ds"><\/div><\/div>/.test(CV) &&
    /window\.NaotaChatbots && window\.NaotaChatbots\.render/.test(CV) &&
    /renderSub\(pane, window\.NaotaInboxChannels/.test(CV),
);
check(
  "KHÔNG dùng lại lớp 'ht-bot' (tên cũ của ô chọn bot ở Hòm thư, test_hoi_thoai_bo_loc canh nó)",
  !/class="ht-bot"/.test(CV),
);
check(
  'nhịp làm mới danh sách kênh chạy ở tab Kênh',
  /else if \(_tab === 'kenh'\) \{\s*\n\s*loadAccounts\(true\);/.test(CV) &&
    /if \(_tab === 'kenh' && window\.NaotaInboxChannels\) window\.NaotaInboxChannels\.paint\(\);/.test(
      CV,
    ),
);

// ---- 2. tab Kênh (Chatbot v5, inbox-channels.js) ----
const KN = fs.readFileSync(path.join(root, 'dashboard', 'inbox-channels.js'), 'utf8');
check(
  "tab Kênh có nút Kết nối kênh mới và công tắc 'Xem mọi brain'",
  /kn-add/.test(KN) &&
    /kn-allbr-cb/.test(KN) &&
    /ht\.tk_xem_moi_brain/.test(KN) &&
    /setAllBrains: function \(enabled\)/.test(CV),
);
check(
  'CANARY: xem mọi brain thì liệt kê MỌI tài khoản, kể cả kênh đang do bot của brain KHÁC trực (không lọc theo bot_id)',
  /function accounts\(\) \{\s*return ctx\.accounts\(\)\.filter\(\(entry\) => entry && entry\.account_key\);\s*\}/.test(
    KN,
  ) && /\(_allBrains \? '&tat_ca=1' : ''\)/.test(CV),
);
check(
  'chưa có tài khoản nào thì nói rõ (không để trống trơn)',
  /ht\.tk_rong/.test(KN) && VI['ht.tk_rong'] && EN['ht.tk_rong'],
);
check(
  "nút tạo bot cho kênh (ht.tk_tao_bot) mở form ngay tại tab Bot, không dựng lại tab",
  /if \(_tab !== 'bot'\) selectTab\('bot'\);/.test(CV) &&
    /naota:chatbot-new/.test(CV) &&
    !!VI['ht.tk_tao_bot'] && !!EN['ht.tk_tao_bot'],
);
check(
  'hộp thư trống chỉ sang tab Kênh (nơi thêm tài khoản)',
  /openChannelBtn\.onclick = function \(\) \{\s*selectTab\('kenh'\);\s*\};/.test(CV),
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
check(
  'sửa kênh: bảng sửa có nút Xoá kênh (kênh kiểu bot) và dùng chung một hàm xoá với thẻ kênh',
  /class="s-btn-ghost ht-xoa-tk"/.test(CV) &&
    /deleteBtn\.onclick = function \(\) \{\s*close\(\);\s*deleteAccount\(account\);\s*\}/.test(
      CV,
    ) &&
    /deleteBtn\.onclick = function \(\) \{\s*deleteAccount\(account\);\s*\}/.test(CV) &&
    (CV.match(/\/channels\/accounts\/' \+ encodeURIComponent\(account\.id\) \+ '\/delete'/g) || [])
      .length === 1,
);
check(
  'xoá xong thì dựng lại tab để chip của kênh vừa xoá biến mất',
  /if \(_tab === 'bot' \|\| _tab === 'kenh'\) drawTab\(\);/.test(CV),
);
check(
  'suaKenh và tenBrain được xuất cho chatbots.js',
  /suaKenh: editChannel,\s*tenBrain: brainLabel/.test(CV),
);
check(
  'chỉ kênh sửa được (sua_duoc) mới mở bảng sửa',
  /if \(account && account\.sua_duoc\) openEditAccount\(account\);/.test(CV),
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
  'CANARY: chatbots.js và conversations.js không dùng icon robot',
  !dungBot(CB) && !dungBot(CV),
);
check(
  'icon mới: tai nghe cho tab, người cho Agent',
  /bot: \['ht\.tab_bot', 'headset'\]/.test(CV) &&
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
