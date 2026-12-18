/* Trang Chatbot: dựng sẵn cho NHIỀU bot ngay từ bản đầu, và không để lộ token.

       node tests/js/test_trang_chatbot.js

   Yêu cầu gốc: làm một bot, nhưng giao diện phải mở rộng được để thêm, sửa, xoá nhiều bot. Bản đầu
   chỉ chạy một con, còn khung thì phải là khung nhiều con, để bot thứ hai không kéo theo một đợt
   làm lại giao diện.

   Bốn loại hỏng mà không ai báo, file này canh từng loại:

   1. **Lưới thẻ có ô tìm, không phải form một bot.** Viết thành một trang cấu hình phẳng thì tới
      bot thứ hai là phải bỏ đi viết lại.
   2. **Bốn trạng thái, không phải hai.** Bot chết thầm (token bị thu hồi, rớt mạng) thì chủ chỉ
      biết khi khách kêu. Thẻ chỉ có bật/tắt thì trạng thái lỗi không có chỗ nào để hiện.
   3. **Không hiện token.** Trang đổ thẳng JSON của /chatbots ra màn hình, nên token không được nằm
      ở form bot.
   4. **Xoá phải nói rõ mất gì, còn gì.** Bộ não của bot có thể chứa cả tháng tài liệu chủ tự soạn;
      không nói rõ bộ não vẫn còn thì chẳng ai dám bấm xoá. */
const fs = require('fs');
const path = require('path');

const REPO = path.join(__dirname, '..', '..');
const readDashboard = (name) => fs.readFileSync(path.join(REPO, 'dashboard', name), 'utf8');

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

const botsJs = readDashboard('chatbots.js');
const consoleJs = readDashboard('console.js');
const indexHtml = readDashboard('index.html');
const styleCss = readDashboard('style.css');
const iconsJs = readDashboard('icons.js');
// Bí danh lệnh nói phía server: nhãn đổi rồi thì nói tên mới vẫn phải mở đúng trang.
const uiTargetsPy = fs.readFileSync(path.join(REPO, 'server', 'ui_targets.py'), 'utf8');
const vi = JSON.parse(readDashboard('i18n/vi.json'));
const en = JSON.parse(readDashboard('i18n/en.json'));

// Chữ tiếng Việt của trang nằm trong từ điển; chatbots.js chỉ gọi `window.t("khoa")`. Một lời
// trang nói vì thế phải soi ở CẢ HAI phía: mã gọi đúng khoá, và khoá mang đúng câu. Chỉ soi khoá thì
// sửa câu thành nghĩa ngược vẫn xanh; chỉ soi từ điển thì gỡ dòng chữ khỏi giao diện vẫn xanh. Chuỗi
// dùng để so sánh và khoá tra của object vẫn nằm trong .js như cũ.
const viHas = (key, text) => String(vi[key] || '').includes(text);
const says = (key, text) => botsJs.includes(key) && viHas(key, text);
// Mọi regex trong danh sách đều khớp `source`.
const allMatch = (source, patterns) => patterns.every((re) => re.test(source));
const botsAllMatch = (...patterns) => allMatch(botsJs, patterns);
const cssAllMatch = (...patterns) => allMatch(styleCss, patterns);
// Các đoạn đứng đúng thứ tự trong chatbots.js (đoạn nào thiếu cũng làm phép so hỏng như bản gốc).
const at = (needle) => botsJs.indexOf(needle);

// ================================================================ 1. trang đăng ký đúng chỗ
check('index.html nạp module trang Chatbot', /chatbots\.js\?v=/.test(indexHtml));
// So bằng thẻ <script>: tên console.js xuất hiện trong cả chục chú thích phía trên, indexOf trần
// sẽ trỏ vào chú thích đầu tiên.
check(
  'nạp TRƯỚC console.js (console gọi window.NaotaChatbots)',
  indexHtml.indexOf('src="/static/chatbots.js') < indexHtml.indexOf('src="/static/console.js'),
);
check(
  'module chỉ mở đúng một cửa vào',
  /window\.NaotaChatbots\s*=\s*\{\s*render:\s*render\s*\}/.test(botsJs),
);
// RAIL_ITEMS là danh sách id phẳng, nhãn lấy từ từ điển. Id `chatbots` vẫn còn (nguồn icon, nhãn,
// bí danh cho lệnh nói và bookmark cũ) nhưng không hiện thành mục trên thanh bên nữa, vì trang
// Chatbot đã thành một tab của trang Hội thoại.
check('console vẫn biết id chatbots (nguồn icon, nhãn, bí danh)', /"chatbots"/.test(consoleJs));
// `chatbots` có trong RAIL_AN mà không thuộc `ids` của nhóm nào, nên nó rơi vào nhánh "mục chưa
// xếp nhóm" và hiện ở cuối nhóm Hệ thống, cạnh Tài khoản (đã có người báo). Bộ lọc phải áp cả nhánh đó.
check(
  'CANARY: mục chưa xếp nhóm cũng đi qua RAIL_AN',
  /RAIL_ITEMS\.filter\(i => !seen\.has\(i\.id\) && !RAIL_AN\.has\(i\.id\)\)/.test(consoleJs),
);
// Việc ẩn mục (có chatbots) đi qua railGroups được kiểm ở test_settings_tabs.js.
check(
  'console dẫn sang trang Chatbot',
  /if \(id === "chatbots"\) return renderChatbots\(el\)/.test(consoleJs),
);
check('console giao việc vẽ cho module, không tự vẽ', /window\.NaotaChatbots/.test(consoleJs));
check('mục Chatbot có icon riêng', /chatbots:\s*"[a-z-]+"/.test(consoleJs));
check('đã có CSS của trang', cssAllMatch(/\.cb-grid/, /\.cb-card/));

// ================================================================ 2. khung nhiều bot
check('có lưới thẻ', /class="cb-grid"/.test(botsJs));
check('có ô tìm bot theo tên', botsAllMatch(/class="cb-search"/, /_q/));
check('có nút tạo bot mới', /class="s-btn cb-new"/.test(botsJs));
check(
  'mỗi bot một thẻ, dựng trong vòng lặp',
  /ds\.forEach\(function \(b\) \{ box\.appendChild\(the\(b\)\)/.test(botsJs),
);
check('thẻ nào cũng bật/tắt được tại chỗ', /cb-toggle/.test(botsJs));
check('thẻ nào cũng sửa được', /cb-edit/.test(botsJs));
check('thẻ nào cũng xoá được', /cb-del/.test(botsJs));
check(
  'gọi endpoint theo id, không dùng endpoint số ít',
  /\/chatbots\/" \+ encodeURIComponent\(b\.id\)/.test(botsJs),
);
check('trang trống chỉ người dùng bước đầu tiên', says('cb.rong_tieu_de', 'Chưa có bot nào'));

// ================================================================ 3. bốn trạng thái, lỗi phải thấy
for (const state of ['running', 'starting', 'error', 'off']) {
  check(`bảng trạng thái có "${state}"`, new RegExp('\\b' + state + ':\\s*\\{').test(botsJs));
}
check('lỗi gần nhất hiện ra trên thẻ', botsAllMatch(/st\.last_error/, /cb-err/));
check('CSS có màu riêng cho chấm trạng thái lỗi', /\.cb-dot\.err/.test(styleCss));
check('Agent biến mất thì thẻ báo động', /agent_missing/.test(botsJs));

// ================================================================ 4. form bot không đụng tới token
// Form bot từng có ô dán token riêng, giống hệt modal "Thêm tài khoản" của tab Kênh. Hai form song
// song là hướng dẫn lấy token của mỗi kênh bị nhân đôi, thêm kênh mới phải sửa hai nơi. Nay chỉ
// conversations.js biết dán token, form bot gọi lại nó; phần token được kiểm ở test_hoi_thoai_khach.js.
check('CANARY: form bot không còn ô token', at('id="cbToken"') === -1);
check('CANARY: form bot không còn tự gọi verify-token', at('/chatbots/verify-token') === -1);
check('CANARY: form bot không còn gửi token lên server', !/chung\.token = /.test(botsJs));
check(
  'nối kênh mới thì mở lại modal Thêm tài khoản của tab Kênh',
  /NaotaConversations && window\.NaotaConversations\.themTaiKhoan/.test(botsJs) &&
    says('cb.noi_kenh_moi', 'Kết nối kênh mới'),
);
check(
  'nối xong thì nạp lại danh sách tài khoản và TÍCH SẴN tài khoản vừa nối',
  botsAllMatch(
    /function noiKenhMoi\(/,
    /onXong: async function \(tk\)/,
    /if \(aid\) giu\.push\(aid\)/,
  ),
);

// ================================================================ 5. nói thật về hậu quả
check('xoá bot có hỏi lại', /confirm\(/.test(botsJs));
check(
  'hỏi xoá nói rõ bộ não và Agent KHÔNG bị xoá',
  says('cb.xn_xoa_giu', 'KHÔNG bị xoá') && viHas('cb.xn_xoa_giu', 'Bộ não và Agent'),
);
check(
  'form nói rõ bot mới tạo ở trạng thái tắt',
  /<b>' \+\s*\n?\s*esc\(window\.t\("cb\.tao_xong_tat"\)\) \+ '<\/b>/.test(botsJs) &&
    vi['cb.tao_xong_tat'] === 'TẮT' &&
    viHas('cb.tao_xong_1', 'trạng thái'),
);
// Bot đọc những tài liệu ghim ở Agent của nó, không đọc cả bộ não, và form phải nói vậy.
check(
  'form nói rõ bot đọc tài liệu nào',
  says('cb2.s_ai_hint', 'chỉ đọc tài liệu ghim ở mục Tài liệu của Agent'),
);
// Không còn chọn "bot trả lời dựa vào đâu": bot nào cũng dựa vào Agent và tài liệu của bộ não, nên
// form không hiện lựa chọn và luôn gửi "agent".
check(
  'form không còn mục chọn nguồn trả lời',
  !/cbNguon/.test(botsJs) && !/cb2\.s_nguon/.test(botsJs),
);
check('bot luôn gửi nguồn trả lời là Agent và tài liệu', /nguon_tra_loi: "agent"/.test(botsJs));
check(
  'nói rõ giới hạn duy nhất là chỉ đọc được bộ não này',
  botsJs.includes('cb.intro_chi_doc') &&
    /chỉ đọc[\s\S]{0,40}bộ não này/.test(vi['cb.intro_chi_doc'] || ''),
);
check(
  'thẻ bot hiện chế độ đang chạy',
  /b\.nguon_tra_loi === "tai_lieu" \? window\.t\("cb\.nguon_tl_ngan"\)/.test(botsJs) &&
    viHas('cb.nguon_tl_ngan', 'chỉ tài liệu'),
);
check(
  'trang nói rõ bot không ghi gì, không có lệnh quản trị',
  says('cb.intro_5', 'không có lệnh quản trị') && viHas('cb.intro_5', 'không ghi'),
);

// ================================================================ 5b. mức quyền: nới được nhưng phải thấy rõ
// Yêu cầu: vẫn cho bot làm nhiều việc, nhưng phải báo nguy cơ. Ô chọn mức vì thế không thể là một
// dropdown ba dòng trơ trọi; mỗi mức phải kể ra nó trao đi những gì, ngay chỗ chọn.
check(
  'form chọn mức quyền bằng ba nút, không phải ô xổ xuống',
  botsAllMatch(/htmlMuc\(muc0\)/, /htmlSeg\("cbMuc", "cbMuc"/),
);
check('có ô đồng ý rủi ro', /id="cbAck"/.test(botsJs));
check('mức quyền được gửi lên server', /muc_quyen: muc/.test(botsJs));
check('gửi kèm xác nhận đã đọc rủi ro', /xac_nhan_rui_ro: "1"/.test(botsJs));
// Lời cảnh báo do server cấp. Chép cứng ở giao diện thì có hôm server siết thêm mà ô cảnh báo vẫn
// hứa như cũ, và chủ đồng ý dựa trên một câu đã sai.
check(
  'cảnh báo lấy từ server, không chép cứng ở giao diện',
  botsAllMatch(/d\.muc_quyen \|\| \[\]/, /m\.canh_bao/),
);
check(
  'đổi mức là vẽ lại cảnh báo ngay',
  /input\[name="cbMuc"\]'\)\.forEach[\s\S]{0,160}veCanhBao\(giaTri\("cbMuc"\)\)/.test(botsJs),
);
// Chưa tích mà vẫn lưu được thì cả khối cảnh báo chỉ để trang trí.
check(
  'chưa tích đồng ý thì không lưu được',
  /can_xac_nhan && !\(ack && ack\.checked\)/.test(botsJs),
);
check(
  'mức toàn quyền còn hỏi lại thêm một lần',
  /muc === "full" &&\s*\n?\s*!confirm\(/.test(botsJs),
);
check(
  'cảnh báo nói thẳng người điều khiển bot là người nhắn cho nó',
  says('cb.intro_6', 'người điều khiển bot là người nhắn cho nó') ||
    says('cb.mq_full', 'Người điều khiển là người nhắn cho nó'),
);
// CANARY: chữ trên trang tả theo LOẠI thao tác, không kể việc của một ngành. Bản đầu viết "tạo đơn,
// tiêu tiền quảng cáo, đăng bài", và người dùng Naota để quản lý dự án hay dạy học đọc xong tưởng
// cảnh báo không liên quan tới mình.
const INDUSTRY_WORDS = [
  'đơn hàng',
  'tạo đơn',
  'tiêu tiền',
  'quảng cáo',
  'đăng bài',
  'cửa hàng',
  'bán hàng',
  'bảng giá',
];
for (const word of INDUSTRY_WORDS) {
  check(`CANARY: trang KHÔNG kể tên việc của một ngành - "${word}"`, at(word) === -1);
}
// Nhìn lưới thẻ phải biết ngay con nào được thao tác, không thì chủ nhớ nhầm và thả nhầm con vào
// nhóm khách.
check('thẻ bot hiện mức quyền khi được nới', /cb-quyen/.test(botsJs));
// Đã đổi ý, ghi lại để khỏi quay về: bản trước để trống nhãn ở mức chỉ đọc vì "mặc định thì khỏi
// dán". Nhưng ô trống đọc ra được hai nghĩa ngược nhau: bot đang chỉ đọc, hay trang không nói. Nay
// cả ba mức đều có nhãn, mức chỉ đọc màu xám để nhìn xa vẫn phân biệt với hai mức có quyền thao tác.
check(
  'thẻ bot dán nhãn mức quyền ở CẢ BA mức, kể cả chỉ đọc',
  !/mq === "suggest" \? "" :/.test(botsJs) && /cb-quyen ' \+ \(mq === "full"/.test(botsJs),
);
check(
  'mức chỉ đọc có màu riêng, không mượn màu cảnh báo',
  /\.cb-quyen\.doc \{/.test(styleCss) && /"doc"\)/.test(botsJs),
);
check(
  'bật bot có quyền thao tác thì hỏi lại',
  /if \(on && mucCua\(mq\)\.can_xac_nhan/.test(botsJs),
);
check(
  'CSS cho nhãn mức quyền và khối cảnh báo',
  cssAllMatch(/\.cb-quyen\.full/, /\.cb-canhbao\.full/, /\.cb-ack/),
);
// Hai giới hạn còn nguyên ở các mức DƯỚI Toàn quyền; Toàn quyền chạy như kênh admin. Hứa thiếu thì
// chủ ngại nâng mức vô cớ, hứa thừa thì chủ tin vào một giới hạn không có (câu cũ "giữ nguyên ở MỌI
// mức" đã thành lời hứa thừa).
check(
  'trang nói rõ hai giới hạn giữ nguyên ở dưới mức Toàn quyền',
  says('cb.intro_7', 'không thấy bộ não khác và không chạy được lệnh máy'),
);
check('và nói thẳng Toàn quyền chạy như kênh admin', says('cb.intro_7', 'kênh admin'));

// ================================================================ 6. trang thuộc về bộ não đang mở
// Bản cũ bắt chọn bộ não trong form rồi còn phải nhớ Agent nằm ở bộ não nào: hai lớp phải khớp mà
// không có gì ép chúng khớp. Bỏ hẳn ô bộ não thì phạm vi của trang chính là câu trả lời.
check('CANARY: form không còn ô chọn bộ não', at('id="cbBrain"') === -1);
check('CANARY: form không còn nút tạo bộ não', at('cbNewBrain') === -1);
check(
  'trang lọc bot theo bộ não đang mở',
  /\/chatbots\?brain=" \+ encodeURIComponent\(brain\(\)\)/.test(botsJs),
);
check('form nạp Agent của bộ não đang mở', botsAllMatch(/var br = brain\(\)/, /napAgent\(br\)/));
check('lưu bot thì Agent và tài liệu cùng một bộ não', /agent_brain: br, brain: br,/.test(botsJs));
check(
  'trang nói rõ đang xem bot của bộ não nào',
  /window\.t\("cb\.intro_1"\)\) \+ ' <b>' \+ esc\(tenBrain\(\)\)/.test(botsJs) &&
    viHas('cb.intro_1', 'Bot của bộ não'),
);
// tenBrain() đọc tên trên ô chọn bộ não. In brain() là in ĐỊA CHỈ: chữ "brain" với bộ não mặc
// định, đường dẫn máy chủ (/opt/naota/app/brains/...) với bộ não khác, đúng lỗi chủ đã thấy.
check(
  'CANARY: tên bộ não lấy từ ô chọn, không in địa chỉ',
  /dataset\.brainLabel/.test(botsJs) && !/esc\(brain\(\)\)/.test(botsJs),
);
check('trang chỉ cách xem bộ não khác', says('cb.intro_8', 'Đổi bộ não ở đầu trang'));
// Mọi bot ở đây chung một bộ não, nhắc lại trên từng thẻ chỉ thêm rối.
check('thẻ bot không nhắc lại bộ não', !/ic\("brain"\) \+ ' ' \+ esc\(b\.brain\)/.test(botsJs));
// Trang "Agents" đã gộp vào trang Cộng sự, nên nút phải dẫn tới "workspace". Dẫn tới id trang
// không còn thì thanh bên không sáng mục nào và khung giữa trắng.
check(
  'có nút sang trang Cộng sự để tạo trợ lý',
  botsAllMatch(/id="cbNewAgent"/, /NaotaNav\.go\("workspace"\)/),
);
// Agent được chọn từ một danh sách tìm kiếm (mặt, tên đủ, vai trò hai dòng), không còn <option>.
check(
  'the agent is picked from a search list, no <option> that cuts the role short',
  !/function optAgent\(/.test(botsJs) &&
    /function drawAgResults\(/.test(botsJs) &&
    /cb-ag-hit/.test(botsJs) &&
    /\.cb-ag-hit \.cb-nl-who small[^{]*\{[^}]*-webkit-line-clamp: 2/.test(styleCss),
);
// Bot giữ ô tên riêng, và thẻ Agent đang chọn có nút Sửa Agent.
check(
  'the bot keeps its own name box and an Edit Agent button',
  botsAllMatch(
    /id="cbName"/,
    /id="cbEditAgent"/,
    /function editAgent\(slug\)/,
    /St\.editAgent\(\{ slug: slug \}/,
  ),
);
check(
  'no agent is preselected; without one the bot cannot be created and the section says why',
  /<input type="hidden" id="cbAgent" value="/.test(botsJs) &&
    /if \(!ag\) \{[\s\S]{0,200}#cbAgNeed"\)\.hidden = false/.test(botsJs) &&
    says('cb2.ag_need', 'Chọn một Agent'),
);
const SELECT_ELLIPSIS = /\.cb-form select \{[^}]*text-overflow: ellipsis/;
check('CSS giữ select không tràn ra ngoài form', SELECT_ELLIPSIS.test(styleCss));
// Kiểm Ý NGHĨA (có cửa `go` cho module ngoài gọi), không khoá hình dạng: `{ go: navigateTo }` đã
// thành object có thêm openGroup/setCollapsed, và `go` đi qua store Alpine để mở luôn nhóm chứa
// trang. Khoá nguyên văn thì mỗi lần thêm cửa là đỏ oan.
check(
  'console mở cửa chuyển trang cho module ngoài',
  /window\.NaotaNav = \{/.test(consoleJs) && /\bgo\((id)?\)/.test(consoleJs),
);
check('CSS giữ select không tràn ra ngoài form', SELECT_ELLIPSIS.test(styleCss));

// ================================================================ 6b. nhật ký mở ra là thấy việc cần làm
check('thẻ nào cũng mở được nhật ký', botsAllMatch(/cb-log/, /\/log\?limit=/));
check('nhật ký có hai tab', botsAllMatch(/data-t="gaps"/, /data-t="turns"/));
// Tab mặc định là "Bot bí": hội thoại chỉ để soi lại khi nghi ngờ, còn mỗi dòng "Bot bí" là một chỗ
// tài liệu đang thiếu, thứ chủ làm được gì đó.
check('mở ra vào thẳng tab Bot bí', /ve\("gaps"\)/.test(botsJs));
check(
  'tab Bot bí được đánh dấu sẵn',
  /data-t="gaps"[\s\S]{0,40}>Bot bí|cb-tab on" data-t="gaps"/.test(botsJs),
);
check('chỗ thiếu xếp theo số lần được hỏi', /g\.lan/.test(botsJs));
check('nói rõ mỗi dòng là tài liệu đang thiếu', /tài liệu.{0,20}(đang )?thiếu/.test(botsJs));
// Không hiện nguồn thì câu "bot trả lời đúng chưa" không kiểm chứng được.
check('từng lượt hiện NGUỒN bot đã dùng', /t\.nguon/.test(botsJs));
check(
  'lượt không tìm ra tài liệu bị đánh dấu',
  says('cb.khong_tai_lieu', 'không tìm thấy tài liệu'),
);
check('chưa có lượt nào thì gợi ý bước tiếp', says('cb.chua_luot_goi_y', 'Nhắn thử cho bot'));
check('đã có CSS của nhật ký', cssAllMatch(/\.cb-tab/, /\.cb-turn/));

// ================================================================ 6c. thẻ tự cập nhật
// Đã gặp: bot chạy rồi mà thẻ vẫn ghi "đang khởi động". Bấm Bật xong server trả "starting" (poller
// vừa tạo, chưa kịp hỏi Telegram), vài giây sau mới thành "polling", nhưng trang chỉ nạp lại khi có
// người bấm. Nhịp tự làm mới cũng là cách DUY NHẤT để thấy bot vừa chết.
check('trang có nhịp tự làm mới', botsAllMatch(/setInterval\(/, /nhipTuLamMoi/));
check(
  'rời trang thì dừng nhịp (node bị gỡ khỏi DOM)',
  botsAllMatch(/document\.body\.contains\(_host\)/, /clearInterval\(_timer\)/),
);
check('tab bị ẩn thì không gọi mạng thừa', /document\.hidden/.test(botsJs));
check(
  'đang mở form thì không vẽ lại dưới tay người dùng',
  /querySelector\("\.cb-modal"\)/.test(botsJs),
);
// Nạp ngầm khác nạp do người bấm: không xoá lưới đang hiện để thay bằng "Đang tải…", và mạng hỏng
// một nhịp thì giữ màn hình cũ. Nháy mỗi 5 giây còn tệ hơn số liệu cũ vài giây.
check(
  'nạp ngầm không làm màn hình nháy',
  /async function tai\(im\)/.test(botsJs) &&
    /if \(!im\) box\.innerHTML = '<div class="cb-empty pg-loading">' \+ esc\(window\.t\("common\.loading"\)\)/.test(
      botsJs,
    ) &&
    viHas('common.loading', 'Đang tải'),
);

// ================================================================ 6d. nhóm chưa cho phép phải hiện lên thẻ
// Đã gặp: thêm bot vào nhóm, tag tên mà bot không trả lời. Không tự nhận việc trong nhóm lạ là
// đúng, nhưng từ chối mà im hẳn, không log, không một dòng nào ở đây, thì "đúng" và "hỏng" trông
// như nhau.
check('thẻ hiện các nhóm đang chờ chủ cho phép', botsAllMatch(/b\.nhom_cho/, /cb-nhomcho/));
// 13/11/2026: mỗi dòng chờ có ô tích, Cho phép / Bỏ qua là một thanh nút cho mọi dòng đã tích (chín
// nhóm chờ không còn là chín lần mở popup). Chi tiết ở tests/js/test_bot_pending_bulk.js.
check(
  'cho phép nhiều nhóm bằng MỘT cú bấm: mỗi dòng có ô tích, một nút Cho phép chung',
  botsAllMatch(/class="cb-pd-c"/, /cb-pd-ok/, /\/groups"/, /settle\(true\)/),
);
check('và bỏ qua được nhóm không muốn', botsAllMatch(/cb-pd-skip/, /settle\(false\)/));
check('đã có CSS cho khối nhóm chờ', /\.cb-nhomcho \{/.test(styleCss));
// Khai nhóm ngay lúc TẠO. Bản trước chỉ cho khai ở form Sửa, nên đường đi tự nhiên nhất (tạo bot
// rồi thả vào nhóm) chắc chắn cho lần thử đầu tiên gặp một con bot im lặng.
check(
  'CANARY: ô nhóm không còn bị giấu sau form Sửa',
  !/\(sua \? '<label>Nhóm được phép/.test(botsJs) && /id="cbPk"/.test(botsJs),
);
check(
  'form tạo cũng gửi nhóm và người lên server',
  botsAllMatch(/groups: co \? ds\("group"\)\.join/, /audience: aud, people: ds\("private"\)/),
);
check('chọn được lúc nào bot lên tiếng trong nhóm', /htmlSeg\("cbRw", "cbRw"/.test(botsJs));
check(
  'có lựa chọn Tự đánh giá (reply_when=auto) trong nút chọn lúc bot lên tiếng',
  botsAllMatch(/v: "auto"/, /cb2\.rw_auto/),
);
check(
  "thẻ bot gọi đúng chế độ Tự đánh giá, không gộp vào 'khi được gọi tên'",
  /reply_when === "auto"[\s\S]{0,80}cb\.tl_tu_danh_gia/.test(botsJs),
);
check(
  'gợi ý chế độ riêng tư chỉ hiện khi có tài khoản Telegram (Zalo không có @BotFather)',
  botsAllMatch(
    /class="cb-hint cb-chi-tg" id="cbRwTg"/,
    /a\.channel === "telegram"[\s\S]{0,160}cbRwTg/,
  ),
);
check(
  "lựa chọn 'được gọi tên' không được chọn sẵn khi bot đang ở Tự đánh giá",
  /var rw0 = \(b && \(b\.reply_when === "auto" \|\| b\.reply_when === "always"\)\) \? b\.reply_when : "mention"/.test(
    botsJs,
  ),
);
// Chế độ riêng tư của Telegram chặn ngay phía Telegram, trước khi Naota thấy tin nào. Đây là lý do
// hàng đầu của "nhắn riêng thì được, tag trong nhóm thì im", nên cảnh báo phải hiện cho MỌI bot có
// dùng nhóm, không chỉ bot đặt "trả lời mọi tin" như bản trước.
check(
  'cảnh báo chế độ riêng tư cho mọi bot có dùng nhóm',
  botsAllMatch(
    /var duNhom = \(b\.groups \|\| \[\]\)\.length \|\| \(b\.nhom_cho \|\| \[\]\)\.length/,
    /duNhom && st\.da_hoi_telegram && !st\.doc_moi_tin_nhom/,
  ),
);
// `/setprivacy` là lệnh gõ cho BotFather nên cố ý để nguyên, không dịch.
check(
  'cảnh báo chỉ ra CẢ HAI cách sửa, không chỉ BotFather',
  /setprivacy/.test(botsJs) && says('cb.rt_quan_tri', 'quản trị viên'),
);
// Theo tài liệu Telegram: tắt riêng tư chỉ có hiệu lực sau khi thêm bot lại vào nhóm.
check(
  'cảnh báo nhắc xoá bot khỏi nhóm rồi thêm lại sau khi tắt riêng tư',
  says('cb.rt_fix_4', 'THÊM LẠI') && viHas('cb2.rw_tg', 'thêm lại'),
);
// Khung là một hàng flex, nên chữ rời và <b> đứng trực tiếp bên trong mỗi thứ thành một cột (mỗi
// dòng một chữ trên thẻ). Toàn bộ chữ phải nằm trong MỘT span .cb-quyen-t.
check(
  'chữ trong khung cảnh báo nằm trong một span, không vỡ thành cột',
  /triangle-alert"\) \+ '<span class="cb-quyen-t">' \+ esc\(window\.t\("cb\.rt_1"\)\)/.test(
    botsJs,
  ) && /\.cb-quyen-t \{ flex: 1/.test(styleCss),
);
// getMe hỏng: bot trả lời tin riêng ngon lành mà điếc trong mọi nhóm vì không biết @username của
// chính mình. Chấm vẫn xanh, lượt vẫn chạy; không có dòng này thì không ai đoán ra.
check(
  'thẻ báo khi bot không hỏi được danh tính của chính nó',
  botsAllMatch(/st\.loi_danh_tinh/, /loiTen/),
);

// ================================================================ 6b. hai kênh, không lẫn con này con kia
// Bot chạy trên Telegram hoặc Zalo. Hai bot khác nền tảng nằm cạnh nhau mà chỉ khác một chữ nhỏ
// thì người ta bấm nhầm, và bấm nhầm ở đây là sửa nhầm con đang nói chuyện với khách.
check(
  'có dấu kênh vẽ sẵn cho cả hai nền tảng',
  allMatch(iconsJs, [/telegram:\s*\{/, /zalo:\s*\{/, /function kenh\(id, opts\)/]),
);
check(
  'dấu kênh giữ MÀU thương hiệu, không theo màu chữ như icon Lucide',
  allMatch(iconsJs, [/#229ED9/, /#0068FF/]),
);
check(
  'Telegram là máy bay giấy trắng trên nền xanh',
  allMatch(iconsJs, [/rect width="24" height="24" rx="7" fill="#229ED9"/, /fill="#fff"/]),
);
// Bong bóng chữ Z vẽ tay trông như Messenger. Nay dùng logo thật đã cắt nền, không có ô trắng.
check(
  'Zalo là logo thật cắt nền (logos/zalo-mark.png), không ô trắng, không còn chữ Z vẽ tay',
  /zalo:[\s\S]{0,200}mau: "#0068FF",\s*than: '<image href="\/static\/logos\/zalo-mark\.png"/.test(
    iconsJs,
  ) &&
    !/M8\.5 7\.9h7\.05/.test(iconsJs) &&
    !/zalo:[\s\S]{0,400}rx="6" fill="#fff"/.test(iconsJs),
);
check('kênh lạ trả về rỗng, không vẽ dấu hỏi', /if \(!k\) return "";/.test(iconsJs));

// Bot TRỎ tới tài khoản kênh (một bot trực được nhiều tài khoản), kênh không còn là một trường của
// bot. Thẻ hiện một chip cho mỗi tài khoản; huy hiệu ở icon chỉ khi có đúng một tài khoản.
check(
  'kênh hiện trên thẻ bot (huy hiệu ở icon khi một tài khoản + chip cho từng tài khoản)',
  botsAllMatch(
    /class="cb-ico-kenh"/,
    /function chipTK\(/,
    /\.map\(function \(a\) \{ return chipTK\(a, b\); \}\)/,
  ),
);
// 19/11/2026: chip Fanpage hiện Page ID dạng số thay vì tên Trang. Chạy thật tenTK trên từng ca.
{
  const source = botsJs.match(/function tenTK\(a, k, b\) \{[\s\S]*?\n  \}/);
  const tenTK = source && new Function('return ' + source[0])();
  const messenger = { nhan: 'Messenger' };
  const telegram = { nhan: 'Telegram', tien_to_ten: '@' };
  const bot = { name: 'Khánh Ngân - Báo giá Zalo' };
  const PAGE_ID = '1312748711929369';
  const pageMeta = { bot_name: 'Vĩnh Cửu' };
  // [tài khoản, kênh, tên chip mong đợi]
  const cases = [
    [{ external_id: PAGE_ID, label: PAGE_ID, meta: pageMeta }, messenger, 'Vĩnh Cửu'],
    [{ external_id: PAGE_ID, label: bot.name, meta: pageMeta }, messenger, 'Vĩnh Cửu'],
    [{ external_id: PAGE_ID, label: 'VCSG Q7', meta: pageMeta }, messenger, 'VCSG Q7'],
    [{ external_id: PAGE_ID, label: PAGE_ID }, messenger, PAGE_ID],
    [{ external_id: 'mybot', label: 'Shop' }, telegram, '@mybot'],
    [{ label: 'Khánh Ngân Vcsg' }, { nhan: 'Zalo' }, 'Khánh Ngân Vcsg'],
  ];
  check(
    'chip Messenger hiện tên Trang thay vì Page ID',
    !!tenTK && cases.every(([account, channel, want]) => tenTK(account, channel, bot) === want),
  );
}
const accountLabelCall = 'window.t("cb.lb_tai_khoan")';
check(
  'form hỏi KÊNH ngay đầu tiên, trước cả tên bot',
  viHas('cb.lb_tai_khoan', 'kênh') &&
    at(accountLabelCall) > -1 &&
    at(accountLabelCall) < at('"cb2.s_ai"'),
);
check(
  'tích được NHIỀU kênh (cùng một vai trực Telegram, Zalo Bot lẫn Zalo cá nhân)',
  botsAllMatch(/class="cb-tk-o"/, /account_ids: ids\.join\(","\)/) &&
    viHas('cb.hint_tai_khoan', 'nhiều kênh'),
);
// Chọn Zalo cá nhân thì nói thẳng bot trả lời DƯỚI TÊN chủ. Đọc theo `kind` do server khai.
check(
  'kênh kiểu tài khoản (Zalo cá nhân) có dòng lưu ý ngay lúc chọn',
  botsAllMatch(/k\.kind === "account"/, /cb\.tk_ca_nhan_luu_y/) &&
    viHas('cb.tk_ca_nhan_luu_y', 'dưới tên bạn') &&
    !!en['cb.tk_ca_nhan_luu_y'],
);
// CANARY: giao diện không đoán gì theo id kênh. Logo, nhãn, khả năng đều lấy từ danh sách server,
// nên thêm kênh ở server là trang này vẽ được ngay.
check(
  'CANARY: không rẽ nhánh theo id kênh (logo qua kenhCua().logo, không Icons.kenh(kenh) trực tiếp)',
  /function logoKenh\(/.test(botsJs) &&
    !/Icons\.kenh\(kenh/.test(botsJs) &&
    !/Icons\.kenh\(k\.id/.test(botsJs) &&
    !/=== "zalo"/.test(botsJs),
);
check(
  'không tài khoản nào vào được nhóm thì ẨN cả khối nhóm, không hiện ra cho có',
  botsAllMatch(
    /function coNhomForm\(/,
    /#cbRwBox"\)\.style\.display = co \? "" : "none"/,
    /\.cb-rc\[data-v="all"\]'\)\.style\.display = co \? "" : "none"/,
  ),
);
check(
  'và không gửi id nhóm thừa lên server',
  botsAllMatch(/var co = coNhomForm\(\)/, /groups: co \? ds\("group"\)\.join\("\\n"\) : ""/),
);
check('thẻ bot nói thẳng khi chưa có kênh nào', says('cb.chua_token', 'chưa có kênh'));
check(
  'mở form từ tab Tài khoản bot với tài khoản đã tích sẵn',
  botsAllMatch(/naota:chatbot-new/, /chonSan/),
);
check(
  'cảnh báo riêng tư chỉ hiện khi bot có tài khoản Telegram',
  botsAllMatch(/a\.channel === "telegram"/, /coTelegram && duNhom/),
);
check(
  'bộ lọc kênh chỉ hiện khi có từ hai kênh trở lên',
  botsAllMatch(/function veLoc\(/, /if \(ks\.length < 2\)/),
);
check('danh sách kênh lấy từ SERVER, không chép cứng', /_kenhDS = d\.kenh \|\| \[\]/.test(botsJs));
check('đã có CSS của bộ chọn kênh', cssAllMatch(/\.cb-kenh-o/, /\.cb-loc-o/, /\.cb-ico-kenh/));
check('icons.js không có em dash', iconsJs.indexOf('—') === -1);

// ================================================================ 6e. form tạo bot hai bước
// Trên điện thoại form quá nhiều ghi chú và cách chọn kênh khó mở rộng. Một màn duy nhất phải gánh
// chọn tài khoản, dán token, hướng dẫn riêng từng kênh, tên bot, Agent, nguồn trả lời, mức quyền,
// ngôn ngữ, chuyển người thật và nhóm; người dùng cuộn qua cả trang chú thích mới tới ô Tên bot.
check(
  'có hai bước: bước 1 chọn chỗ trả lời, bước 2 mới cài đặt',
  botsAllMatch(/id="cbB1"/, /id="cbB2"/, /function veBuoc\(n\)/),
);
check(
  'bước 1 chỉ hỏi bot trả lời ở đâu, không hỏi tên bot',
  at('id="cbB1"') < at(accountLabelCall) &&
    at(accountLabelCall) < at('id="cbB2"') &&
    at('id="cbB2"') < at('"cb2.s_ai"'),
);
check('nói rõ đang ở bước mấy', says('cb.buoc_may', 'Bước {n}') && /id="cbBuoc"/.test(botsJs));
// Chưa tích tài khoản mà sang được bước 2 thì bot tạo ra không có chỗ nào để trả lời.
check(
  'chưa chọn tài khoản thì không sang được bước 2',
  /function sangBuoc2\(\)[\s\S]{0,160}if \(!tkDangChon\(\)\.length\) return alert/.test(botsJs),
);
// Sang bước 2 mà không tóm lại lựa chọn vừa làm thì người dùng phải lùi lại chỉ để nhìn cho chắc.
check(
  'bước 2 tóm lại bot sẽ trả lời ở đâu, kèm lối quay lại để đổi',
  botsAllMatch(/function veTom\(\)/, /class="s-btn-ghost cb-doi-tk"/) &&
    says('cb.tra_loi_o', 'Trả lời ở') &&
    says('cb.doi', 'Đổi'),
);
check(
  'sửa bot thì vào thẳng bước 2 (tài khoản đã chọn rồi), trừ khi được chỉ mở ở bước chọn kênh (chip Thêm kênh)',
  /var buoc = \(truoc && truoc\.buoc\) \|\| \(sua \? 2 : 1\);/.test(botsJs),
);
// Một cặp nút cố định dễ đọc hơn hai hàng nút lúc hiện lúc mất, và trên điện thoại ngón tay luôn
// tìm thấy chúng ở chỗ cũ.
check(
  'hai nút ở chân form đổi vai theo bước, không mọc thêm hàng nút',
  botsAllMatch(/id="cbLui"/, /id="cbTien"/) &&
    says('cb.quay_lai', 'Quay lại') &&
    says('cb.tiep_tuc', 'Tiếp tục'),
);
// Chỉ ô có mặc định dùng ngay được mới được gấp lại. Mức quyền thì không: đọc sót là mất tiền thật.
// Bot luôn trả lời đúng thứ tiếng khách nhắn, nên ô ghim ngôn ngữ và khối "Nâng cao" chỉ chứa mỗi
// ô đó đã bỏ.
check(
  'form không còn ô ghim ngôn ngữ; nhóm và người nằm ở phần Bot trả lời ai',
  !/id="cbNgonNgu"/.test(botsJs) &&
    !/class="cb-nangcao"/.test(botsJs) &&
    !/ngon_ngu:/.test(botsJs) &&
    at('id="cbPk"') > -1 &&
    !/id="cbNhomBox"/.test(botsJs),
);
// Đã bỏ ô "người trực nhận chuyển tiếp" (Chat ID Telegram, vô nghĩa với bot Zalo).
check(
  'form không còn ô người trực nhận chuyển tiếp và không gửi handoff_to lên server',
  !/id="cbHandoff"/.test(botsJs) &&
    !/handoff_to:\s*ho/.test(botsJs) &&
    !/cb\.lb_handoff/.test(botsJs),
);
check(
  "thẻ bot không còn nhãn cảnh báo 'chưa đặt người nhận' (không còn chỗ để đặt)",
  !/cb\.chua_nguoi_nhan/.test(botsJs),
);
// Form một trang cuộn, các phần đúng thứ tự, phần "bot trả lời ai" nổi bật thứ hai.
{
  const whoAt = at('secH("bot", "cb2.s_ai")');
  check(
    'các phần đúng thứ tự: Bot là ai, Bot trả lời ai, Bot được làm gì',
    whoAt > -1 &&
      whoAt < at('secH("users", "cb2.s_doituong")') &&
      at('secH("users", "cb2.s_doituong")') < at('secH("shield", "cb2.s_quyen")'),
  );
}
check(
  "'Bot trả lời ai' có bốn thẻ chọn: tự động hóa tất cả, mọi cuộc chat, nhóm thì chọn, chỉ người và nhóm chọn",
  botsAllMatch(
    /htmlThe\("auto"/,
    /htmlThe\("all"/,
    /htmlThe\("nhom"/,
    /htmlThe\("chon"/,
    /name="cbAud"/,
  ) &&
    viHas('cb2.aud_all_t', 'Mọi cuộc chat') &&
    viHas('cb2.aud_chon_t', 'Chỉ người và nhóm') &&
    viHas('cb2.aud_auto_t', 'Tự động hóa tất cả'),
);
// Thẻ Tự động hóa tất cả là một lựa chọn gộp hai cài đặt cũ, không phải giá trị lưu mới.
check(
  'thẻ Tự động hóa tất cả lưu thành audience=all + reply_when=auto (server không thêm giá trị mới)',
  botsAllMatch(
    /var aud = the === "auto" \? "all" : the;/,
    /reply_when: co \? \(the === "auto" \? "auto" : \(giaTri\("cbRw"\) \|\| "mention"\)\) : "mention"/,
  ),
);
check(
  'bot đã cài mọi cuộc chat + tự đánh giá từ trước thì mở lại hiện đúng thẻ này',
  botsAllMatch(
    /var card0 = \(aud0 === "all" && rw0 === "auto"\) \? "auto" : aud0;/,
    /htmlThe\("auto", card0/,
    /htmlThe\("nhom", card0/,
  ),
);
check(
  "thẻ này ẨN nút chọn lúc lên tiếng (đã quyết sẵn), và thẻ 'mọi cuộc chat' bỏ nút Tự đánh giá",
  botsAllMatch(
    /id="cbRwSeg"/,
    /#cbRwSeg"\)\.style\.display = tuDong \? "none" : ""/,
    /card === "all" \? "none" : ""/,
  ),
);
check(
  "thẻ này đòi cùng ô tích xác nhận với 'mọi cuộc chat' (và nói thêm chuyện ghi chữ chat để học)",
  botsAllMatch(
    /\(aud === "all" \|\| aud === "auto"\) && !\(sua && b\.audience === "all"\)/,
    /cb2\.aud_auto_ack/,
  ) &&
    viHas('cb2.aud_auto_ack', 'ghi lại chữ chat') &&
    /id="cbAckAudT"/.test(botsJs),
);
check(
  "kênh không có nhóm thì ẩn thẻ Tự động hóa tất cả và lùi về 'nhắn riêng thoải mái'",
  botsAllMatch(
    /\.cb-rc\[data-v="auto"\]'\)\.style\.display = co \? "" : "none"/,
    /!co && \(aud === "all" \|\| aud === "auto"\)/,
    /!co && \(the === "all" \|\| the === "auto"\)/,
  ),
);
check(
  "thẻ bot gọi chế độ này là 'tự động hóa tất cả', không kèm dòng bộ phán xử thừa",
  botsAllMatch(
    /aud === "all" && cn && b\.reply_when === "auto"\) return window\.t\("cb2\.tt_auto"\)/,
    /!\(b\.audience === "all" && b\.reply_when === "auto"\)/,
  ) && viHas('cb2.tt_auto', 'tự động hóa tất cả'),
);
check(
  'chữ tả Tự đánh giá không còn nhắc cửa từ khoá cũ',
  !/từ khoá|tài liệu của nó trả lời được/.test(vi['cb2.rw_auto_h']) &&
    /ngữ cảnh/.test(vi['cb2.rw_auto_h']),
);
check(
  "chọn 'mọi cuộc chat' phải tích xác nhận rủi ro (server cũng chặn thêm lần nữa)",
  botsAllMatch(/id="cbAckAud"/, /cb2\.can_ack_aud/) &&
    viHas('cb2.aud_all_ack', 'bạn bè và người nhà'),
);
check(
  'ô chọn người/nhóm lấy danh sách từ Hộp thư qua /chatbots/chats, không bắt dán id',
  botsAllMatch(/\/chatbots\/chats\?account_ids=/, /id="cbPkQ"/, /id="cbPkAdd"/) &&
    viHas('cb2.pk_cho', 'Chờ bạn cho phép'),
);
check(
  'the chosen-recipient picker defaults to private chats and requests the active chat type',
  botsJs.includes('co ? ["private", "group"] : ["private"]') &&
    botsJs.includes('"&chat_type=" + encodeURIComponent(pkTab)') &&
    vi['cb2.pk_nguoi'] === 'Nhắn riêng' &&
    en['cb2.pk_nguoi'] === 'Private',
);
check(
  "kênh không có nhóm thì ẨN thẻ 'mọi cuộc chat' và đổi chữ hai thẻ còn lại",
  botsAllMatch(/aud_moi_t/, /aud_chon_ko_t/),
);
check(
  "thẻ bot có một dòng 'Trả lời: ...' và menu '...' cho việc phụ",
  botsAllMatch(
    /tomTatDoiTuong\(b\)/,
    /class="cb-mn"/,
    /class="cb-mn-l" hidden/,
    /cb-log/,
    /cb-hoi-thoai/,
    /cb-del/,
  ),
);
check(
  'hàng chờ duyệt có cả người; Cho phép gọi /people cho người và /groups cho nhóm',
  botsAllMatch(/\/people"/, /kind === "private" \? "\/people" : "\/groups"/, /data-loai=/),
);
check(
  "cảnh báo mức quyền gọn: hiện 2 câu đầu, phần còn lại sau 'Xem đủ rủi ro'",
  botsAllMatch(/const HIEN|var HIEN = 2/, /class="cb-xem-du"/) &&
    viHas('cb2.xem_du', 'Xem đủ rủi ro'),
);
{
  const usedKeys = new Set(
    (botsJs.match(/"cb2\.[a-z_]+"/g) || []).map((quoted) => quoted.slice(1, -1)),
  );
  const untranslated = [...usedKeys].filter((key) => !vi[key] || !en[key]);
  if (untranslated.length) console.log('  thiếu:', untranslated.join(', '));
  check(
    'mọi khoá cb2.* giao diện dùng đều có tiếng Việt và tiếng Anh',
    usedKeys.size > 30 && !untranslated.length,
  );
}
check(
  'CANARY: mức quyền không bị gấp vào khối nào',
  at('htmlMuc(muc0)') > -1 && !/class="cb-nangcao"/.test(botsJs),
);
check(
  'đã có CSS của form hai bước',
  cssAllMatch(
    /\.cb-wizard \.cb-form-acts/,
    /\.cb-buoc \{/,
    /\.cb-tom-ds \{/,
    /\.cb-tom-chip \{/,
    /\.cb-rc \{|\.cb-form label\.cb-rc \{/,
    /\.cb-seg \{/,
    /\.cb-pk \{/,
    /\.cb-mn \{/,
  ),
);
// Bắt gõ lại đúng cái tên vừa thấy ở bước trước là thừa.
check(
  'gợi sẵn tên bot theo tài khoản vừa chọn',
  /if \(!ten\.value\.trim\(\)\) ten\.value = \(tkDangChon\(\)\[0\] \|\| \{\}\)\.ten/.test(botsJs),
);

// ================================================================ 6b. thẻ nói bot đang chạy model nào
// Bot dùng model của Agent nó trỏ tới, không còn luôn chạy model chính. Không hiện ra thì chọn model
// cho trợ lý xong cũng không biết bot đã theo chưa.
check(
  'thẻ bot hiện model đang chạy',
  /b\.agent_model \|\| window\.t\("cb\.model_chinh"\)/.test(botsJs),
);
check(
  'Agent để Mặc định thì nói rõ là theo model chính, không để trống',
  at('window.t("cb.model_chinh")') !== -1,
);

// ================================================================ 6c. nhãn trang và các tab
// Thanh bên gọi trang là "Chatbot". Nhãn nằm trong từ điển, nên canary soi từ điển.
check('thanh bên gọi trang này là Chatbot', vi['page.conversations.label'] === 'Chatbot');
check(
  'tab đúng tên mới (Chatbot v5: Hội thoại, Bot, Kênh, Thống kê), tab cũ không còn trong từ điển',
  vi['ib.tab_inbox'] === 'Hội thoại' &&
    vi['ht.tab_bot'] === 'Bot' &&
    vi['ib.tab_kenh'] === 'Kênh' &&
    vi['ht.tab_kenh'] === undefined &&
    vi['ht.tab_chatbot'] === undefined,
);
const SPOKEN_ALIASES = [
  '"hom thu bot": "conversations"',
  '"tai khoan bot": "conversations"',
  '"kenh cua bot": "conversations"',
  '"tao chatbot": "chatbots"',
];
check(
  'nói tên mới cũng mở đúng trang',
  SPOKEN_ALIASES.every((alias) => uiTargetsPy.includes(alias)),
);

// ================================================================ 7. luật chung của dashboard
check(
  'HTML người dùng nhập đều đi qua esc()',
  !/innerHTML\s*=\s*[^;]*\+\s*(b|e)\.(name|message)\b(?![^;]*esc)/.test(botsJs),
);
check('nguồn không có em dash', at('—') === -1);

console.log('');
if (failed.length) {
  console.log('ĐỎ ' + failed.length + ' mục: ' + failed.join(', '));
  process.exit(1);
}
console.log('Tất cả xanh.');
