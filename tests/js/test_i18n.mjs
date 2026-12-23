/* Từ điển giao diện vi/en phải khớp nhau, và mã chạy của dashboard không được nhiễm lại tiếng Việt.
 *
 *     python tests/run.py i18n
 *
 * Phần quan trọng nhất là chốt chặn ở cuối file. Hơn 3.500 chuỗi giao diện được dịch dần qua rất
 * nhiều lượt sửa tính năng. Thiếu chốt chặn thì gần như chắc chắn sẽ có một lượt sửa vội dán một
 * câu tiếng Việt thẳng vào file đã dọn, không ai thấy, rồi vài tháng sau file lại bẩn như trước.
 *
 * Ngày đầu test chỉ soát những file đã khai là dọn xong (`I18N_MIGRATED`). Nay mọi chữ hiện ra
 * của `dashboard/*.js` đều đã nằm trong từ điển, nên chiều soát đảo ngược: file nào cũng phải
 * sạch, trừ file có tên trong `NGOAI_LE_DU_LIEU`. Ở đó tiếng Việt còn lại là DỮ LIỆU (lời người
 * dùng nói, lời dặn gửi AI, khoá lọc), và số dòng của mỗi file ngoại lệ bị ghim cứng.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { mainFamilySource } from './_main_source.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DASHBOARD = path.join(ROOT, 'dashboard');

let failed = 0;
function check(label, passed, detail = '') {
  console.log(`${passed ? 'ok  ' : 'FAIL'} ${label}${passed ? '' : '  ' + detail}`);
  if (!passed) failed++;
}

const readText = (...parts) => fs.readFileSync(path.join(ROOT, ...parts), 'utf8');
const readDictionary = (file) => JSON.parse(readText('dashboard', 'i18n', file));
const vi = readDictionary('vi.json');
const en = readDictionary('en.json');
const DICTIONARIES = [
  ['vi.json', vi],
  ['en.json', en],
];
const keysOf = (entries) => entries.map(([key]) => key);
const dashboardScripts = () =>
  fs
    .readdirSync(DASHBOARD)
    .filter((file) => file.endsWith('.js'))
    .sort();

// Chữ có dấu riêng của tiếng Việt. Tên riêng như "Naota", "Telegram" không có dấu nên không dính.
const DAU_VIET = /[ăđơưảãạằắẳẵặầấẩẫậẻẽẹềếểễệỉĩịỏõọồốổỗộờớởỡợủũụừứửữựỳỷỹỵ]/i;

// ---- 1. Hai từ điển có cùng bộ khoá ----
const viKeys = Object.keys(vi).sort();
const enKeys = Object.keys(en).sort();
const untranslatedKeys = viKeys.filter((key) => !(key in en));
const orphanKeys = enKeys.filter((key) => !(key in vi));
check('vi.json không rỗng', viKeys.length > 20);
// Một khoá thiếu bên en chỉ rơi về chữ tiếng Việt, không làm hỏng gì; dù vậy vẫn đỏ để người dịch
// biết mình còn nợ khoá nào.
check(
  'en.json không thiếu key nào của vi.json',
  untranslatedKeys.length === 0,
  untranslatedKeys.slice(0, 8).join(', '),
);
// Một khoá chỉ có bên en thì đáng lo hơn: khoá đó đã bị bỏ ở bản gốc hoặc bị gõ sai tên, và chữ
// của nó sẽ không bao giờ hiện ra.
check('en.json không có key lạ ngoài vi.json', orphanKeys.length === 0, orphanKeys.slice(0, 8).join(', '));

// ---- 2. Từ điển chỉ chứa chữ, không chứa HTML ----
for (const [file, dictionary] of DICTIONARIES) {
  const tagged = Object.entries(dictionary).filter(([, text]) => /<[a-z/!]/i.test(String(text)));
  check(`${file} không chứa thẻ HTML`, tagged.length === 0, keysOf(tagged).join(', '));
}

// ---- 3. Hai bản có cùng các chỗ điền {ten} ----
const slotsOf = (text) => (String(text).match(/\{(\w+)\}/g) || []).sort().join(',');
const slotMismatch = viKeys.filter((key) => key in en && slotsOf(vi[key]) !== slotsOf(en[key]));
check('chỗ điền {ten} khớp giữa vi và en', slotMismatch.length === 0, slotMismatch.slice(0, 6).join(', '));

// ---- 4. Không có em dash (luật chung của dự án) ----
for (const [file, dictionary] of DICTIONARIES) {
  const dashed = Object.entries(dictionary).filter(([, text]) => String(text).includes('\u2014'));
  check(`${file} không dùng em dash`, dashed.length === 0, keysOf(dashed).join(', '));
}

// ---- 5. Bản tiếng Anh phải được dịch thật ----
// Chép nguyên câu tiếng Việt sang en.json thì mục 1 vẫn xanh, còn người dùng vẫn đọc tiếng Việt.
const stillVietnamese = Object.entries(en).filter(([, text]) => DAU_VIET.test(String(text)));
check(
  'en.json không còn chuỗi tiếng Việt',
  stillVietnamese.length === 0,
  keysOf(stillVietnamese).slice(0, 6).join(', '),
);

// ---- 6. Xưng "bạn" với người dùng, không xưng "anh" ----
// Naota phục vụ nhiều người. Gọi người dùng là "anh" là đoán giới tính và đoán vai vế, và đoán sai
// với phần lớn người đọc; luật này ra đời sau khi chữ "anh" lọt vào chính mấy chuỗi mới thêm.
// Chỉ bắt "anh" đứng một mình làm đại từ: "tiếng Anh", "nước Anh", "giọng Anh" là tên ngôn ngữ
// hay quốc gia, bắt luôn thì người viết phải lách test.
const XUNG_HO_SAI = /(?<![\p{L}])[Aa]nh(?![\p{L}])/u;
const NGOAI_LE = /(tiếng|nước|người|giọng)\s+[Aa]nh|[Aa]nh\s+ngữ|toàn\s+Anh/iu;
for (const [file, dictionary] of DICTIONARIES) {
  const offending = Object.entries(dictionary).filter(([, text]) =>
    XUNG_HO_SAI.test(String(text).replace(NGOAI_LE, '')),
  );
  check(
    `${file} xưng "bạn" chứ không xưng "anh" với người dùng`,
    offending.length === 0,
    keysOf(offending).join(', '),
  );
}

// ---- 6b. Chữ tiếng Việt viết sẵn trong index.html phải có data-i18n ----
// Mọi text node và mọi title / placeholder / aria-label có dấu Việt trong index.html đều đã gắn
// khoá từ điển; mục này giữ cho một dòng HTML thêm sau không đứng ngoài bản dịch. Được miễn: tên
// riêng, và những phần tử JS tự đặt nhãn.
//
// JS_OWNED_IDS: nút có nhãn HAI TRẠNG THÁI thì JS phải đặt nhãn. Gắn thêm data-i18n tĩnh sẽ hỏng,
// vì applyDom() quét lại DOM mỗi lần đổi ngôn ngữ và đè nhãn động bằng nhãn tĩnh, làm nút nói sai
// một nửa thời gian.
//   - themeBat: theme.js đặt title theo tông sáng hay tối.
//   - sslBat:   branding.js đặt "Bật SSL" hay "Kích hoạt lại" theo trạng thái chứng chỉ.
{
  const markup = readText('dashboard', 'index.html').replace(
    /<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<!--[\s\S]*?-->/g,
    '',
  );
  const FREE_TEXT = ['by NAOTA', '1.10×'];
  const JS_OWNED_IDS = ['themeBat', 'sslBat'];
  const ownedByJs = (attrs) => JS_OWNED_IDS.some((id) => attrs.includes(`id="${id}"`));

  const untaggedText = [];
  for (const [, , attrs, text] of markup.matchAll(/<([a-zA-Z0-9]+)((?:[^<>"]|"[^"]*")*)>([^<>]*)/g)) {
    const needsKey = DAU_VIET.test(text) && !attrs.includes('data-i18n');
    if (needsKey && !ownedByJs(attrs) && !FREE_TEXT.some((free) => text.includes(free))) {
      untaggedText.push(text.trim().slice(0, 50));
    }
  }
  check(
    'index.html: text node tiếng Việt nào cũng có data-i18n',
    untaggedText.length === 0,
    untaggedText.slice(0, 5).join(' | '),
  );

  const ATTRIBUTE_KEYS = [
    ['title', 'data-i18n-title'],
    ['placeholder', 'data-i18n-ph'],
    ['aria-label', 'data-i18n-aria'],
  ];
  const untaggedAttributes = [];
  for (const [, attrs] of markup.matchAll(/<[a-zA-Z0-9]+((?:[^<>"]|"[^"]*")*)>/g)) {
    if (ownedByJs(attrs)) continue;
    for (const [attribute, keyAttribute] of ATTRIBUTE_KEYS) {
      const value = attrs.match(new RegExp('(?<![-\\w])' + attribute + '="([^"]*)"'));
      if (value && DAU_VIET.test(value[1]) && !attrs.includes(keyAttribute)) {
        untaggedAttributes.push(`${attribute}=${value[1].slice(0, 40)}`);
      }
    }
  }
  check(
    'index.html: title/placeholder/aria tiếng Việt nào cũng có data-i18n-*',
    untaggedAttributes.length === 0,
    untaggedAttributes.slice(0, 5).join(' | '),
  );

  // Khoá gõ sai tên trong HTML làm applyDom in chính cái khoá sai lên màn hình, và không test nào
  // khác thấy được.
  const unknownKeys = [];
  for (const [, key] of markup.matchAll(/data-i18n(?:-title|-ph|-aria)?="([^"]+)"/g)) {
    if (!(key in vi)) unknownKeys.push(key);
  }
  check(
    'mọi khoá data-i18n trong index.html đều có trong vi.json',
    unknownKeys.length === 0,
    unknownKeys.slice(0, 6).join(', '),
  );
}

// ---- 6c. Từ điển cũ không được sống qua một bản cập nhật ----
// vi.json được tải không kèm ?v=. Không chặn thì trình duyệt tự giữ bản cũ theo heuristic, mã mới
// gọi khoá mới và màn hình in nguyên mã khoá kiểu `models.st_connected`. Có ba lớp chặn, mỗi lớp
// một canary.
{
  const loader = readText('dashboard', 'i18n', 'index.js');
  check(
    'index.js fetch từ điển với cache: no-cache (luôn hỏi lại server, 304 là rẻ)',
    /fetch\('\/static\/i18n\/' \+ code \+ '\.json', \{ cache: 'no-cache' \}\)/.test(loader),
  );
  check(
    'applyDom KHÔNG ghi đè khi thiếu bản dịch (giữ chữ có sẵn thay vì in mã khoá)',
    loader.includes('return text === name ? null : text;'),
  );

  const server = mainFamilySource();
  check(
    'server đóng dấu Cache-Control: no-cache cho /static/i18n/*.json',
    server.includes('startswith("/static/i18n/")') &&
      server.includes('response.headers["Cache-Control"] = "no-cache"'),
  );

  // i18n/index.js được nạp với ?v= và cache bất biến một năm: đổi nội dung mà quên tăng v thì máy
  // khách cũ giữ bản cũ mãi. Bản sửa cache này ra cùng v=2, nên từ đây v không được nhỏ hơn 2.
  const version = readText('dashboard', 'index.html').match(/\/static\/i18n\/index\.js\?v=(\d+)/);
  check(
    'index.html nạp i18n/index.js với v >= 2',
    version && parseInt(version[1], 10) >= 2,
    version ? version[0] : 'không thấy',
  );
}

// ---- 6d. Khoá nào JS gọi qua t("...") cũng phải có trong vi.json ----
// Đối xứng với 6b (phần index.html): một khoá chưa khai làm applyDom/t() trả về chính cái khoá, và
// chỉ người dùng mới thấy.
//
// Phải bắt cả các HÀM BỌC, không chỉ `t(`. Những module được require() trong test node
// (chat-render, dataview, file-editor, chat-ask, background-strip, task-suggest,
// chat-slash, editor-cmds, graph) không gọi thẳng window.t mà đi qua một hàm bọc riêng (`tw()`,
// `dich()`, `graphTw()`) để chạy được ngoài trình duyệt. Regex chỉ bắt `t(` sẽ bỏ sót chúng, vì
// sau chữ t của `tw(` là chữ w chứ không phải dấu ngoặc.
//
// Danh sách file lấy từ chính thư mục dashboard/, nên file mới thêm cũng được soát mà không ai
// phải nhớ ghi tên vào đây.
{
  // Bắt cả nháy kép, nháy đơn (prettier đã đổi phần lớn dashboard sang nháy đơn) và template
  // string không có ${}; chỉ bắt nháy kép thì mọi khoá nháy đơn lọt qua mà test vẫn xanh. Sau dấu
  // đóng phải là `,` hoặc `)`: `t('improve.' + key)` chỉ là tiền tố, khoá thật ghép lúc chạy.
  const TEN_HAM = /(?<![\w.$])(?:window\.)?(?:graphTw|dich|tw|t)\(\s*(["'`])([a-z0-9_.]+)\1(?=\s*[,)])/g;
  const dottedKeys = (source) => [...source.matchAll(TEN_HAM)].filter(([, , key]) => key.includes('.'));
  const missing = [];
  let keyCount = 0;
  let singleQuoted = 0;
  for (const file of dashboardScripts()) {
    // Chuỗi không có dấu chấm ("ok", "vi"...) là tham số thường, không phải khoá.
    for (const [, quote, key] of dottedKeys(readText('dashboard', file))) {
      keyCount++;
      if (quote === "'") singleQuoted++;
      if (!(key in vi)) missing.push(`${file}:${key}`);
    }
  }
  check('mọi khoá t(...)/tw(...) trong JS đều có trong vi.json', missing.length === 0, missing.slice(0, 6).join(', '));
  // Canary cho chính vòng quét: regex hỏng thì nó thấy 0 khoá và xanh mãi.
  check('vòng quét THẬT SỰ thấy khoá trong JS (regex chưa hỏng)', keyCount > 500, `${keyCount} khoá`);
  // Canary riêng cho nhánh hàm bọc: chỉ đếm tổng thì bỏ mất `tw|dich|graphTw` vẫn xanh.
  const wrappersSeen = ['chat-render.js', 'dataview.js', 'graph.js'].every(
    (file) => dottedKeys(readText('dashboard', file)).length > 0,
  );
  check('quét được cả khoá gọi qua hàm rào tw()/dich()/graphTw()', wrappersSeen);
  // Canary cho nhánh nháy đơn: regex nào lùi về chỉ bắt nháy kép thì số này về 0.
  check('quét được cả khoá viết nháy đơn', singleQuoted > 0, `${singleQuoted} khoá nháy đơn`);
}

// teams.js viết nháy đơn và gọi khoá qua hàm bọc `tr('...')`, nên được soát riêng.
{
  const teamKeys = [...readText('dashboard', 'teams.js').matchAll(/(?<![\w.$])tr\(\s*'([a-z0-9_.]+)'/g)]
    .map(([, key]) => key)
    .filter((key) => key.includes('.'));
  const missing = teamKeys.filter((key) => !(key in vi));
  check(
    'teams.js: mọi khoá tr(...) đều có trong vi.json',
    teamKeys.length > 300 && missing.length === 0,
    `${teamKeys.length} khoá, thiếu: ${missing.slice(0, 6).join(', ')}`,
  );
}

// ---- 7. Chốt chặn thoái lui ----
// Mọi file .js nằm ngay trong dashboard/ (cộng i18n/index.js) phải sạch tiếng Việt trong mã chạy.
// vendor/ là mã của bên thứ ba nên không soát.
//
// NGOAI_LE_DU_LIEU liệt kê file mà tiếng Việt còn lại là DỮ LIỆU chứ không phải chữ hiện ra:
// regex và danh sách từ để nhận câu người Việt gõ hay nói, lời dặn gửi AI, tên nhóm làm khoá lọc.
// Dịch chúng là làm hỏng tính năng: giao diện tiếng Anh thì người dùng vẫn nói "naota ơi". Mỗi file
// ghi `tran`, số dòng mã chạy có dấu Việt đo được hôm nay.
//
// Trần này khoá cả HAI CHIỀU:
//   - nhiều hơn trần: ai đó vừa dán chữ hiện ra vào file dữ liệu; chuyển chữ đó vào từ điển.
//   - ít hơn trần: cũng đỏ, để hạ trần đúng bằng số mới. Để dư là chừa sẵn một khe cho chữ giao
//     diện lọt vào sau này mà test vẫn xanh.
//   - còn 0: gỡ file khỏi bảng, từ đó nó theo luật sạch như mọi file khác.
//
// Gập dấu kiểu `.replace(/[đĐ]/g, "d")` không cần vào bảng: viết ký tự bằng mã `đĐ` giữ
// nguyên hành vi mà file vẫn sạch (chat-render.js, studio.js... đã làm vậy).
const NGOAI_LE_DU_LIEU = {
  'channel-desk.js': {
    tran: 1,
    vi_sao: 'chữ đ gập về d, để gõ không dấu vẫn tìm ra tên nick, tên kênh, tên bot',
  },
  'chat-blocks.js': {
    tran: 15,
    vi_sao:
      'nhãn và lời dặn của các khối gửi cho AI (file đính kèm, FILE ĐANG MỞ, NGỮ CẢNH GIAO DIỆN), server đọc đúng các nhãn này',
  },
  'chat-slash.js': { tran: 5, vi_sao: 'lời dặn dùng skill gửi cho AI, và gập dấu tên skill' },
  'chat-wiring.js': { tran: 3, vi_sao: 'lời dặn gửi AI đi kèm file đang mở và file đính kèm' },
  'console.js': {
    tran: 3,
    vi_sao: 'đơn vị thời gian người dùng gõ, tên danh mục làm khoá lọc, gập dấu',
  },
  'inbox-media.js': {
    tran: 2,
    vi_sao: 'dòng máy tự ghi trong tin đã lưu ("đã tải về:", nhãn [Ảnh]), chỉ để nhận ra và bỏ đi',
  },
  'inbox-messages.js': { tran: 1, vi_sao: 'tên người gửi chung chung mà bản cũ đã lưu ("bạn"), để thay bằng tên thật' },
  'inbox_agent_view.js': { tran: 1, vi_sao: 'chữ đ gập về d, để gõ không dấu vẫn tìm ra trợ lý' },
  'packs.js': {
    tran: 4,
    vi_sao: 'tên nhóm của kho gói là khoá lọc data-kho-nhom, nhãn hiện ra đã dịch qua tw()',
  },
  'release-list.js': {
    tran: 2,
    vi_sao: 'tên nhóm viết tay trong CHANGELOG.md, hai tiếng, để chọn hình đầu dòng',
  },
  'voice-adaptive-ui.js': { tran: 1, vi_sao: 'regex bóc lời gọi "naota ơi" người dùng nói' },
  'voice-chunker.js': { tran: 1, vi_sao: 'liên từ tiếng Việt để cắt câu cho giọng đọc' },
  'voice-lang.js': {
    tran: 2,
    vi_sao: 'Vietnamese letters used to recognise the language of the text being read',
  },
  'voice-turn-policy.js': {
    tran: 5,
    vi_sao: 'regex phân loại câu người dùng nói (chờ, gọi, lệnh, chưa nói xong)',
  },
  'voice-turn.js': {
    tran: 10,
    vi_sao: 'danh sách từ người dùng nói: bảo chờ, bảo dừng, tiểu từ, liên từ',
  },
};

// [số dòng, dòng] của mọi dòng MÃ CHẠY có dấu Việt. Chú thích bị gỡ trước khi soi, vì giải thích
// bằng tiếng Việt trong chú thích là điều tốt và là quy ước của repo. Chú thích được thay bằng dòng
// trống chứ không bị xoá, để số dòng báo ra vẫn đúng với file.
function vietnameseCodeLines(source) {
  const withoutBlocks = source.replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, ''));
  return (
    withoutBlocks
      .split('\n')
      .map((line) => (line.trim().startsWith('//') ? '' : line))
      // Chú thích cuối dòng cũng gỡ, trừ khi `//` đứng ngay sau dấu hai chấm: đó là một URL
      // ("https://..."), hai dấu gạch chéo là dữ liệu chứ không mở chú thích.
      .map((line) => line.replace(/(^|[^:])\/\/.*$/, '$1'))
      .map((line, index) => [index + 1, line])
      .filter(([, line]) => DAU_VIET.test(line))
  );
}
{
  const scripts = dashboardScripts();
  const targets = [...scripts.map((file) => ['dashboard/' + file, file]), ['dashboard/i18n/index.js', null]];
  let dataLines = 0;
  for (const [rel, file] of targets) {
    const found = vietnameseCodeLines(readText(rel));
    const sample = found
      .slice(0, 3)
      .map(([number, line]) => `${number}: ${line.trim().slice(0, 60)}`)
      .join(' | ');
    const exemption = file && NGOAI_LE_DU_LIEU[file];
    if (!exemption) {
      check(
        `${rel} không còn chuỗi tiếng Việt trong mã chạy`,
        found.length === 0,
        `${found.length} dòng (chữ hiện ra thì đưa vào vi.json/en.json) ${sample}`,
      );
      continue;
    }
    dataLines += found.length;
    check(
      `${rel}: tiếng Việt còn lại chỉ là dữ liệu, không vượt trần ${exemption.tran} dòng`,
      found.length <= exemption.tran,
      `${found.length} dòng - dòng mới là chữ hiện ra thì đưa vào từ điển. ${sample}`,
    );
    check(
      `${rel}: trần ${exemption.tran} khớp số đo, không chừa khe`,
      found.length >= exemption.tran,
      found.length === 0
        ? 'đã sạch hẳn: bỏ file khỏi NGOAI_LE_DU_LIEU'
        : `chỉ còn ${found.length} dòng: hạ tran xuống ${found.length}`,
    );
  }
  // Tên file đã đổi hay đã xoá không được nằm lại trong bảng: người đọc sẽ tưởng file đó còn được miễn.
  const stale = Object.keys(NGOAI_LE_DU_LIEU).filter((file) => !scripts.includes(file));
  check('NGOAI_LE_DU_LIEU chỉ nhắc file có thật', stale.length === 0, stale.join(', '));
  check(
    'mỗi ngoại lệ đều ghi lý do',
    Object.values(NGOAI_LE_DU_LIEU).every((entry) => String(entry.vi_sao || '').length > 10),
  );
  // Canary cho vòng quét: regex hay bộ gỡ chú thích hỏng thì nó thấy 0 dòng và xanh mãi. Các file
  // giọng nói chắc chắn còn chữ Việt, nên phải đếm ra được.
  check(
    'vòng quét THẬT SỰ thấy tiếng Việt trong file dữ liệu (bộ quét chưa hỏng)',
    scripts.length > 40 && dataLines > 30,
    `${scripts.length} file, ${dataLines} dòng`,
  );
}

console.log('');
if (failed) {
  console.log(`ĐỎ ${failed} mục`);
  process.exit(1);
}
console.log('Tất cả xanh.');
