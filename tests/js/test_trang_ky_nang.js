/* Trang Kỹ năng sau khi thiết kế lại.

       node tests/js/test_trang_ky_nang.js

   Mẫu mới đã được duyệt. File này giữ cho bốn lỗi cũ không quay lại:
   1. Hai ô tick giống hệt nhau ở hai đầu thẻ: ô bật/tắt trông như ô chọn, bấm "chọn" thành tắt
      skill.
   2. Bật/tắt một skill ở trang 3 thì bị đưa về trang 1 (vẽ lại cả trang, thanh phân trang quên
      số trang).
   3. Nhóm trùng tên ("ai" cạnh "AI", "vận-hành" cạnh "Vận hành") do ô nhóm cho gõ tự do.
   4. Mô tả dài quá 150 ký tự: router cắt mà không báo, server từ chối lưu nhưng form giấu lỗi.
*/
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const studioSrc = fs.readFileSync(path.join(dashboardDir, 'studio.js'), 'utf8');
const loadLocale = (lang) =>
  JSON.parse(fs.readFileSync(path.join(dashboardDir, 'i18n', lang + '.json'), 'utf8'));
const viStrings = loadLocale('vi');
const enStrings = loadLocale('en');

const failures = [];
const check = (label, passed, detail) => {
  const note = !passed && detail !== undefined ? '  [' + detail + ']' : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failures.push(label);
};

// Cắt studio.js từ `startMarker` tới ngay trước `endMarker` gặp sau đó. Mốc mất thì dừng hẳn,
// để test không âm thầm chạy trên một đoạn rỗng.
function sliceStudio(startMarker, endMarker) {
  const start = studioSrc.indexOf(startMarker);
  const end = studioSrc.indexOf(endMarker, start + 1);
  if (start < 0 || end < 0) {
    throw new Error('không tìm thấy đoạn: ' + startMarker + ' .. ' + endMarker);
  }
  return studioSrc.slice(start, end);
}

// ===== A. Gộp nhóm trùng tên: chạy thật =====
// Hai đoạn của studio.js, nối bằng định nghĩa NHOM_MD và nhomCua mà đoạn sau cần.
const groupHelpers = [
  sliceStudio('  function _spNoAccent(s) {', '  function demNhom(items)'),
  ' const NHOM_MD = "Chung";',
  ' const nhomCua = (x) => (x && String(x.group || "").trim()) || NHOM_MD;',
  sliceStudio('  const _khoaNhom = ', '  const _nhomDangCo = '),
].join('\n');
const groupKit = new Function(groupHelpers + '\n return { gopNhomSkill, _khoaNhom };')();

const skills = [
  { slug: 'a1', group: 'AI' },
  { slug: 'a2', group: 'AI' },
  { slug: 'a3', group: 'ai' },
  { slug: 'v1', group: 'Vận hành' },
  { slug: 'v2', group: 'vận-hành' },
  { slug: 'v3', group: 'Vận hành' },
  { slug: 'b1', group: 'Bán hàng' },
  { slug: 'c1' },
  { slug: 'c2', group: '  ' },
];
const mergeReport = groupKit.gopNhomSkill(skills);
const skillBySlug = (slug) => skills.find((skill) => skill.slug === slug);
const groupOf = (slug) => skillBySlug(slug).group;
check("'ai' nhập vào 'AI' (tên có nhiều skill hơn)", groupOf('a3') === 'AI', groupOf('a3'));
check("'vận-hành' nhập vào 'Vận hành'", groupOf('v2') === 'Vận hành', groupOf('v2'));
check('nhóm không trùng ai thì giữ nguyên', groupOf('b1') === 'Bán hàng');
check('không có nhóm thì vẫn vào Chung', groupOf('c1') === 'Chung' && groupOf('c2') === 'Chung');
check('tên nhóm gốc trong file được giữ cho form', skillBySlug('a3').groupRaw === 'ai');
check(
  'trả về danh sách những gì đã gộp',
  mergeReport.length === 2 &&
    mergeReport.includes('ai → AI') &&
    mergeReport.includes('vận-hành → Vận hành'),
  mergeReport.join(' | '),
);

// Hai tên cùng số skill: luật phá thế hoà.
const tieBreak = (first, second) => {
  const pair = [
    { slug: 'x', group: first },
    { slug: 'y', group: second },
  ];
  groupKit.gopNhomSkill(pair);
  return pair;
};
const capsPair = tieBreak('marketing', 'Marketing');
check(
  'hoà số skill thì chọn tên viết hoa',
  capsPair.every((skill) => skill.group === 'Marketing'),
  capsPair.map((skill) => skill.group).join(),
);
const accentPair = tieBreak('Van hanh', 'Vận hành');
check(
  'hoà số skill thì chọn tên có dấu',
  accentPair.every((skill) => skill.group === 'Vận hành'),
  accentPair.map((skill) => skill.group).join(),
);

// ===== B. Đọc mục "Dùng khi nào" trong SKILL.md: chạy thật =====
const whenToUse = new Function(
  sliceStudio('  function phanDungKhiNao(body) {', '  function veChiTiet()') +
    '\n return phanDungKhiNao;',
)();
const sampleBody = [
  '# Viết email',
  '',
  '## When to use',
  '- Khi cần **email** bán hàng',
  '* Khi chăm khách `cũ`',
  '1. Khi ra mắt sản phẩm',
  '',
  '## Cách làm',
  '- Bước một',
  '',
].join('\n');
const bullets = whenToUse(sampleBody);
check('lấy đủ ba gạch đầu dòng dưới When to use', bullets.length === 3, JSON.stringify(bullets));
check(
  'gạch đầu dòng được bỏ ký hiệu markdown',
  bullets[0] === 'Khi cần email bán hàng' && bullets[1] === 'Khi chăm khách cũ',
  JSON.stringify(bullets),
);
check('dừng lại ở tiêu đề tiếp theo', !bullets.includes('Bước một'));
check('tiêu đề tiếng Việt cũng nhận', whenToUse('### Dùng khi nào\n- A\n').join() === 'A');
check('không có mục đó thì trả rỗng', whenToUse('Chỉ có thân bài.\n- gạch\n').length === 0);
check(
  "CANARY: mục 'Dùng khi nào' ẩn được dù khối là flex (display không đè hidden)",
  /\.sk3-d-sec\[hidden\]\{display:none\}/.test(studioSrc),
);

// ===== C. Thẻ skill: một ô CHỌN để xuất và một CÔNG TẮC bật/tắt, hết cảnh hai ô tick =====
const cardFn = sliceStudio('  function theSkill(s) {', '  function capNhatChonTatCa(');
check('CANARY: ô tick bật/tắt kiểu cũ (sk2-tog) đã bỏ', studioSrc.indexOf('sk2-tog') === -1);
check(
  'bật/tắt là công tắc role=switch có aria-checked',
  /class="sk3-sw" role="switch" aria-checked="\$\{on\}"/.test(cardFn),
);
check(
  'ô chọn để xuất lúc nào cũng có trên thẻ, không cần bật chế độ chọn',
  cardFn.indexOf('class="sk2-sel"') !== -1,
);
check(
  'skill hệ thống: ô chọn bị khoá và có lời giải thích',
  /s\.system \? " disabled" : ""/.test(cardFn) && cardFn.indexOf('studio.sk_pick_sys') !== -1,
);
check(
  'bấm vào thân thẻ thì mở khung chi tiết',
  /\.sk3-main"\)\.onclick = \(\) => moChiTiet\(s\.slug\)/.test(cardFn),
);
check(
  'đổi ô tick thì thanh xuất cập nhật theo',
  /selBox\.addEventListener\("change", veThanhChon\)/.test(cardFn),
);
check(
  'mô tả quá trần thì cảnh báo ngay trên thẻ',
  /_doDai\(s\.description\) > SKILL_DESC_MAX/.test(cardFn),
);
check("chưa có số liệu thì thẻ không ghi 'chưa thấy dùng'", cardFn.indexOf('studio.unused') === -1);

// ===== D. Bật/tắt không vẽ lại cả trang, nên vẫn ở trang đang xem =====
const toggleFn = sliceStudio(
  '  async function toggleSkill(s, enabled) {',
  '  function capNhatMotThe(s)',
);
check(
  'CANARY: bật/tắt không gọi renderSkillUI (vẽ lại cả trang là về trang 1)',
  toggleFn.indexOf('renderSkillUI(') === -1,
);
check('bật/tắt chỉ vẽ lại đúng một thẻ', toggleFn.indexOf('capNhatMotThe(s)') !== -1);
check(
  'bật/tắt lỗi thì màn hình giữ trạng thái cũ',
  /if \(!r \|\| !r\.ok\) \{[\s\S]*?\} else \{\s*s\.enabled = enabled;/.test(toggleFn),
);
check(
  'đổi nhóm, ô tìm hay bộ lọc thì về trang 1',
  /veLai: \(\) => \{ _skState\.page = 0; renderSkillUI\(\); \}/.test(studioSrc) &&
    /veDanhSach: \(\) => \{ _skState\.page = 0; renderSkillList\(\); \}/.test(studioSrc),
);

// ===== E. Lọc, sắp xếp, chọn nhiều để xuất =====
check(
  'lọc theo trạng thái: Tất cả, Đang bật, Đang tắt, Hệ thống',
  /\["all", "studio\.sk_st_all"\], \["on", "studio\.sk_st_on"\],\s*\["off", "studio\.sk_st_off"\], \["system", "studio\.sk_st_sys"\]/.test(
    studioSrc,
  ),
);
check(
  'sắp xếp theo hay dùng, theo tên, theo đang tắt',
  /\["used", "studio\.sk_sort_used"\], \["name", "studio\.sk_sort_name"\], \["off", "studio\.sk_sort_off"\]/.test(
    studioSrc,
  ),
);
check(
  'Chọn tất cả lấy cả danh sách đang lọc, bỏ skill hệ thống',
  /const ds = _skFiltered\(\)\.filter\(s => !s\.system\)\.map\(s => s\.slug\);/.test(studioSrc),
);
check(
  'CANARY: Chọn tất cả chỉ thêm hay bớt phần đang hiện, lựa chọn ở nhóm khác còn nguyên',
  /ds\.forEach\(sl => \{ if \(du\) _sel\.skill\.delete\(sl\); else _sel\.skill\.add\(sl\); \}\);/.test(
    studioSrc,
  ) && !/chonTatCa\("skill"/.test(studioSrc),
);
check(
  'ô Chọn tất cả có trạng thái chọn một phần',
  /el\.indeterminate = n > 0 && n < ds\.length;/.test(studioSrc),
);
check(
  'thanh xuất dùng chung đường tải gói',
  /skBulkExport"\)\.onclick = \(\) => taiDaChon\("skill"\)/.test(studioSrc),
);
check(
  'bật/tắt hàng loạt chạy lần lượt rồi tải lại mà giữ vị trí',
  /for \(const s of ds\) \{/.test(studioSrc) && /await taiLaiGiuViTri\(\);/.test(studioSrc),
);

// ===== F. Form: đếm tới 1.024 ký tự (chuẩn Agent Skills) và hiện lỗi server, không giấu =====
check('trần mô tả khai ở đúng một chỗ', /const SKILL_DESC_MAX = 1024;/.test(studioSrc));
const formFn = sliceStudio(
  '  async function openSkillForm(slug) {',
  '  async function deleteSkill(',
);
check('ô mô tả đếm ký tự trong lúc gõ', /desc\.oninput = demMoTa;/.test(formFn));
check(
  'vượt trần thì form chặn lưu luôn',
  /if \(demMoTa\(\)\) \{ desc\.focus\(\); return; \}/.test(formFn),
);
check(
  'CANARY: lỗi từ server hiện trong form, form không đóng như đã lưu xong',
  /if \(!r \|\| r\.error \|\| r\.ok === false\) \{\s*baoLoi\(/.test(formFn),
);
check(
  'nhóm là ô chọn trong các nhóm sẵn có, kèm Nhóm mới',
  /<select id="skGroupSel"/.test(formFn) && formFn.indexOf('value="__new__"') !== -1,
);
check(
  'nhóm trùng tên trong file được chọn về tên chuẩn',
  /nhoms\.find\(g => _khoaNhom\(g\) === khoa\)/.test(formFn),
);
check(
  'có hai tab Soạn và Xem trước',
  formFn.indexOf('data-tab="preview"') !== -1 && /window\.mdToHtml/.test(formFn),
);

// ===== G. Chữ hiện trên trang có đủ hai thứ tiếng =====
const usedKeys = [
  ...new Set([...studioSrc.matchAll(/t\("(studio\.sk_[a-z0-9_]+)"/g)].map((found) => found[1])),
];
const missingKeys = usedKeys.filter((key) => !viStrings[key] || !enStrings[key]);
check(
  'khoá studio.sk_* nào dùng trong studio.js cũng có ở vi.json và en.json',
  missingKeys.length === 0,
  missingKeys.join(', '),
);
check('số khoá mới đủ nhiều, test không chạy trên rỗng', usedKeys.length >= 30, usedKeys.length);

if (failures.length) {
  console.log('\nFAIL - test_trang_ky_nang: ' + failures.length + ' lỗi: ' + failures.join(', '));
  process.exit(1);
}
console.log('\nOK - test_trang_ky_nang: tất cả pass');
