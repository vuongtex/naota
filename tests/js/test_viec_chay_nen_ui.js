// Giao diện của việc chạy nền và đồng bộ khung chat.
// Chạy: node tests/js/test_viec_chay_nen_ui.js
const fs = require('fs');
const path = require('path');
const { assert, test, openTab } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const D = path.join(__dirname, '..', '..', 'dashboard');
const V = require(path.join(D, 'chat-viec.js'));
const VI = JSON.parse(fs.readFileSync(path.join(D, 'i18n', 'vi.json'), 'utf8'));

let hong = 0;
function check(ten, dk) {
  console.log((dk ? 'PASS ' : 'FAIL ') + ten);
  if (!dk) hong++;
}

const the = V.dauThe({ kind: 'job', status: 'done', title: 'ffmpeg -i a.mp4 b.mp4', id: 'j1' });
check('thẻ việc chạy nền có nhãn riêng', the.includes(VI['viec.job_done']));
check(
  'thẻ việc chạy nền không có nút mở trang (không trang nào liệt kê nó)',
  !the.includes('viec-mo'),
);
const theTask = V.dauThe({ kind: 'task', status: 'done', title: 'x', id: 't1' });
check('thẻ việc Kanban vẫn có nút mở trang Việc', theTask.includes('viec-mo'));
check(
  'khối NAOTA_VIEC kind job bóc ra đúng',
  V.tach('<!-- NAOTA_VIEC: {"kind":"job","status":"cancelled","title":"t","id":"j"} -->\nx').viec
    .kind === 'job',
);

const STEPS = fs.readFileSync(path.join(D, 'chat-steps.js'), 'utf8');
check(
  'khối bước vẽ lại khi từ điển về (hết chữ thô app.steps_done)',
  STEPS.includes("addEventListener('naota:i18n'") && STEPS.includes('node._st = state'),
);

// Đồng bộ với server khi mở lại app và ở mỗi lời chào: test_chat_sending.js ('back to the app', 'a second hello'),
// test_chat_races.js (M5) và test_chat_reopen.js. Mạng chưa kịp dậy thì fetch-gop.js hỏi lại, nên lần đọc của khung
// chat phải là loại nó được phép hỏi lại.
test('lần đọc đồng bộ khi trở lại app được tự hỏi lại lúc mạng chưa dậy', async () => {
  const gop = require(path.join(D, 'fetch-gop.js'));
  const tab = await openTab();
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  const reads = [];
  const { fetch } = tab.win;
  tab.win.fetch = (url, init) => { if (url.startsWith('/sessions/')) reads.push([url, init]); return fetch(url, init); };
  tab.server.cut();
  await tab.tick(3000);
  assert.ok(reads.length >= 1);
  reads.forEach(([url, init]) => assert.equal(gop.thuLaiDuoc(url, init, 'http://may:7790'), true, url));
  assert.ok(gop.CHO_THU_LAI.length >= 1);
});

test('một việc nền báo xong thì dải trạng thái hỏi lại ngay, không đợi hết nhịp 6 giây', async () => {
  let asked = 0;
  const parts = { NaotaBackground: { refresh: () => { asked += 1; }, reset() {} }, NaotaFetchGop: { visit() {}, forget() {} } };
  const tab = await wiredTab({ use: ['misc'], parts });
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  asked = 0;
  tab.server.all({ type: 'push', session_id: 'a', content: 'Xong việc', message_id: 30 });
  await tab.tick(100);
  assert.ok(asked >= 1);
});

const BGS = fs.readFileSync(path.join(D, 'background-strip.js'), 'utf8');
check('dải trạng thái có nhãn cho việc chạy nền', BGS.includes("job: 'bgs.kind.job'"));
for (const l of ['vi', 'en']) {
  const j = JSON.parse(fs.readFileSync(path.join(D, 'i18n', l + '.json'), 'utf8'));
  check(
    `từ điển ${l} đủ khoá việc chạy nền`,
    ['bgs.kind.job', 'viec.job_done', 'viec.job_cancelled', 'viec.job_timeout'].every((k) => j[k]),
  );
}

if (hong) {
  console.log('\nTHAT BAI ' + hong);
  process.exitCode = 1;
} else console.log('\nOK - test_viec_chay_nen_ui: tat ca pass');
