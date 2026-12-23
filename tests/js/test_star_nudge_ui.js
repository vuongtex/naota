/* Thẻ mời tặng sao GitHub: được gọi ở đúng khoảnh khắc, vẽ đúng thứ người dùng cần.

       node tests/js/test_star_nudge_ui.js

   Ghi nhận: mời ở khoảnh khắc vui (lần đầu thả tim là dễ nhất), viết cho người không
   biết GitHub, hình minh hoạ trực quan, linh vật là ngôi sao của logo Naota, số sao không viết
   cứng. Test này canh các dây nối dễ đứt im lặng: sửa chat-reactions.js hay app.js mà quên sự
   kiện thì thẻ không bao giờ hiện, và không ai thấy lỗi. */
const fs = require('fs');
const path = require('path');
const { assert, test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const ROOT = path.join(__dirname, '..', '..');
const rd = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');
const SN = rd('dashboard/star-nudge.js');
const CSS = rd('dashboard/star-nudge.css');
const CR = rd('dashboard/chat-reactions.js');
const CON = rd('dashboard/console.js');
const UPD = rd('dashboard/update-page.js');
const IDX = rd('dashboard/index.html');
const LOGO = rd('dashboard/logo.svg');
const VI = JSON.parse(rd('dashboard/i18n/vi.json'));
const EN = JSON.parse(rd('dashboard/i18n/en.json'));

const fails = [];
const check = (ten, ok, them) => {
  console.log(
    (ok ? 'ok   ' : 'FAIL ') + ten + (ok || them === undefined ? '' : '  [' + them + ']'),
  );
  if (!ok) fails.push(ten);
};

// 1. Dây nối các khoảnh khắc vui
check(
  'thả tim/like thành công phát naota:react-positive',
  /kept === 'like' \|\| kept === 'love'[\s\S]{0,160}naota:react-positive/.test(CR),
);
check(
  'star-nudge nghe sự kiện thả tim',
  /addEventListener\('naota:react-positive', \(\) => moment\('heart'\)\)/.test(SN),
);
// Khung chat thật với chat-wiring.js, ở đây chỉ ghi lại các khoảnh khắc nó báo.
async function starTab() {
  const moments = [];
  const steps = { nhan: (state, frame) => ({ list: ((state && state.list) || []).concat(frame.tool) }), tomTat: (state) => ({ so: state.list.length, hien: true }), nhanDong: () => 'bước', planLine: () => '', ve: () => null };
  const tab = await wiredTab({
    use: ['misc', 'steps'], app: { learn() {}, usage() {}, costLine() {} },
    parts: { NaotaStar: { moment: (why) => moments.push(why) }, NaotaSteps: steps, NaotaFetchGop: { visit() {}, forget() {} } },
  });
  return { tab, moments };
}
test('việc nền trả kết quả là một khoảnh khắc, đọc xong một thông báo thì không', async () => {
  const { tab, moments } = await starTab();
  tab.server.all({ type: 'inbox', cleared: true });
  assert.deepEqual(moments, []);
  tab.server.all({ type: 'inbox' });
  assert.deepEqual(moments, ['work']);
});
test('lượt làm từ 3 bước trở lên là một khoảnh khắc, 2 bước thì không', async () => {
  const { tab, moments } = await starTab();
  for (const [count, total] of [[2, 0], [3, 1]]) {
    await tab.send(`việc ${count} bước`);
    for (let i = 0; i < count; i += 1) tab.server.all({ type: 'tool_call', session_id: tab.sid(), tool: 'x' });
    tab.server.answer(tab.sid(), 'xong');
    await tab.tick(100);
    assert.equal(moments.length, total);
  }
});
check('mở app thì hỏi server có cột mốc / bản mới không', /moment\('load'\)/.test(SN));
check(
  'trang Cập nhật có thẻ Ủng hộ Naota',
  /star\.theUngHo\(\)/.test(UPD) && /\.sao-ho \.sao-di/.test(UPD),
);
check('nút Tặng sao ở góc trái', /querySelector\('\.cot-chan'\)/.test(SN) && /nutsao-sao/.test(CSS));
// Ghi nhận: nhét nút vào cột phiên bản thì "Give a star" gãy làm hai dòng. Nút là hàng riêng,
// trải hết bề ngang, chữ một dòng; thanh thu gọn chỉ còn ngôi sao.
check(
  'nút Tặng sao là hàng riêng, không nằm trong cột phiên bản',
  !/nutsao-phu[\s\S]{0,80}appendChild\(b\)/.test(SN) &&
    /\.cot-chan \{ flex-wrap: wrap; \}/.test(CSS) &&
    /\.cot-chan \.nutsao-sao \{[^}]*flex: 1 0 100%/.test(CSS),
);
check('chữ nút một dòng', /\.cot-chan \.nutsao-sao \{[^}]*white-space: nowrap/.test(CSS));
check(
  'thanh thu gọn: chỉ còn ngôi sao',
  /\.rail\.collapsed \.cot-chan \.nutsao-sao-chu2 \{ display: none; \}/.test(CSS),
);
check(
  'menu tài khoản có thêm Cộng đồng NAOTA',
  /data-i18n="rail\.community"/.test(IDX) && VI['rail.community'] && EN['rail.community'],
);
check(
  'index nạp css và js',
  /\/static\/star-nudge\.css\?v=\d+/.test(IDX) && /\/static\/star-nudge\.js\?v=\d+/.test(IDX),
);

// 2. Không làm phiền
check(
  'không bung khi đang gõ dở hay tab đang ẩn',
  /const isBusy = \(\) =>/.test(SN) && /document\.hidden/.test(SN),
);
check('server bảo chưa thì nghỉ hỏi một lúc', /ASK_PAUSE_MS = 30 \* 60 \* 1000/.test(SN));
check(
  'bốn lựa chọn đều ghi về server',
  ['later', 'never', 'done', 'dismiss'].every((a) => SN.includes("'" + a + "'")),
);

// 3. Viết cho người không biết GitHub
check(
  'có hình minh hoạ nút Star, bản máy tính và bản điện thoại',
  /const githubSketch = \(/.test(SN) && /sao-gh-dt/.test(SN),
);
check(
  'bước đăng nhập nhắc Continue with Google',
  /Continue with Google/.test(VI['star.step3']) && /Continue with Google/.test(EN['star.step3']),
);
check('bước 2 nói đúng vị trí theo thiết bị', /phone \? 'star\.step2_dt' : 'star\.step2'/.test(SN));
check(
  'số sao đọc từ server, không viết cứng',
  /countBlock\(offer\.count\)/.test(SN) && !/\b286\b/.test(SN),
);

// 4. Linh vật là linh vật Naota: ô vuông bo góc của pet.js (từ 1.60.0, cùng dáng logo NAOTA; trước đó là ngôi sao)
const PET = rd('dashboard/pet.js');
const saoPet = (PET.match(/square: outline\(\s*'pet\.shape\.square',\s*'([^']+)'/) || [])[1];
const saoThe = (SN.match(/const MASCOT_PATH =\s*([\s\S]*?);\n/) || [])[1];
const noiChuoi = saoThe
  ? saoThe
      .replace(/'\s*\+\s*'/g, '')
      .replace(/^'|'$/g, '')
      .trim()
  : '';
check(
  'dáng linh vật trùng ô vuông của linh vật pet.js',
  !!saoPet && noiChuoi === saoPet,
  noiChuoi.slice(0, 40),
);
check(
  'màu thân và viền theo bảng Nắng (vàng thương hiệu)',
  /fill: #FCCB1D/.test(CSS) && /stroke: #F6E27E/.test(CSS),
);

// 5. Chữ đủ to cho điện thoại, có chừa cho người tắt chuyển động
const nho = [...CSS.matchAll(/\.sao-[a-z-]+[^{]*\{[^}]*font(?:-size)?:[^;}]*?(\d+(?:\.\d+)?)px/g)]
  .filter((m) => !/sao-gh/.test(m[0]) && Number(m[1]) < 16)
  .map((m) => m[0].split('{')[0].trim());
check('chữ trong thẻ từ 16px (trừ hình minh hoạ GitHub)', nho.length === 0, nho.join(', '));
check('tôn trọng prefers-reduced-motion', /prefers-reduced-motion: reduce/.test(CSS));

// 6. Từ điển
const ks = Object.keys(VI).filter((k) => k.startsWith('star.'));
check(
  'vi và en cùng bộ khoá star.*',
  ks.length > 20 &&
    ks.every((k) => k in EN) &&
    Object.keys(EN)
      .filter((k) => k.startsWith('star.'))
      .every((k) => k in VI),
);
const dung = [...SN.matchAll(/'(star\.[a-z0-9_]+)'/g)].map((m) => m[1]);
const thieu = dung.filter((k) => !(k in VI));
check('mọi khoá dùng trong JS đều có trong từ điển', thieu.length === 0, thieu.join(', '));
['d30', 'd100', 'd365', 'd730', 'd1095'].forEach((k) =>
  check('có nhãn kỷ niệm star.' + k, 'star.' + k in VI),
);
['heart', 'work', 'update', 'manual'].forEach((k) =>
  check('có lời chào star.hi_' + k, 'star.hi_' + k in VI),
);

if (fails.length) {
  console.log('\n' + fails.length + ' FAIL');
  process.exitCode = 1;
} else console.log('\nOK');
