/* Thẻ việc nền trong khung chat (chat-viec.js).

       node tests/js/test_the_viec_nen.js

   Lỗi đã gặp: màn hình việc ngầm trong lúc chat "trông rất chán và thô kệch".
   Kết quả việc nền về khung chat là bong bóng chữ trơn, đầu dòng emoji, cuối dòng câu "Xem
   chi tiết ở trang Việc" không bấm được; dòng giao việc của giọng nói là chữ nghiêng mờ 12.5px
   và F5 là mất. Nay server gắn khối ẩn NAOTA_VIEC, dashboard vẽ thành thẻ. */
const fs = require('fs');
const path = require('path');
const { assert, test, openVoiceTab, runInPage } = require('./voice_app_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const ROOT = path.join(__dirname, '..', '..');
const D = (f) => fs.readFileSync(path.join(ROOT, 'dashboard', f), 'utf8');
const CSS = D('style.css');
const HTML = D('index.html');
const VI = JSON.parse(D(path.join('i18n', 'vi.json')));
const EN = JSON.parse(D(path.join('i18n', 'en.json')));

const fails = [];
const check = (name, cond, them) => {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (!cond && them ? '  [' + them + ']' : ''));
  if (!cond) fails.push(name);
};

// ---- Một DOM giả, chỉ đủ cho các phép thử bên dưới ----
function theMoi() {
  const el = {
    _html: '',
    _cls: new Set(),
    _nghe: {},
    get innerHTML() {
      return this._html;
    },
    set innerHTML(v) {
      this._html = String(v);
    },
    classList: {
      add: (c) => el._cls.add(c),
      contains: (c) => el._cls.has(c),
      remove: (c) => el._cls.delete(c),
    },
    insertAdjacentHTML(vi, h) {
      this._html = vi === 'afterbegin' ? h + this._html : this._html + h;
    },
    querySelector(sel) {
      if (sel === '.bubble') return el._bubble;
      if (sel === '.viec-mo') return /class="viec-mo"/.test(el._bubble._html) ? el._nut : null;
      if (sel === '.viec-giao') return null;
      return null;
    },
    addEventListener(loai, fn) {
      this._nghe[loai] = fn;
    },
  };
  return el;
}
function msgGia(chu) {
  const m = theMoi();
  m._bubble = theMoi();
  m._bubble._html = chu;
  m._nut = theMoi();
  return m;
}

const V = require('../../dashboard/chat-viec.js');

// ---- 1. tach: bóc khối, đọc đúng trường ----
let r = V.tach(
  '<!-- NAOTA_VIEC: {"kind":"task","status":"done","title":"Lấy bảng giá","id":"t1"} -->\nKết quả đây.',
);
check(
  'bóc được khối ở đầu',
  r.viec && r.viec.title === 'Lấy bảng giá' && r.viec.id === 't1',
  JSON.stringify(r),
);
check('clean không còn khối', r.clean === 'Kết quả đây.', JSON.stringify(r.clean));
r = V.tach(
  'Ừ, để xem ngay.\n\n<!-- NAOTA_VIEC: {"kind":"voice","status":"giao","title":"doanh thu"} -->',
);
check(
  'bóc được khối ở CUỐI (dòng giao việc của giọng nói)',
  r.viec && r.viec.status === 'giao' && r.clean === 'Ừ, để xem ngay.',
);
r = V.tach('<!-- NAOTA_VIEC: {hỏng -->\nChữ');
check(
  'JSON hỏng: không vẽ thẻ nhưng VẪN bóc khối khỏi chữ',
  r.viec === null && r.clean === 'Chữ',
  JSON.stringify(r),
);
check('không có khối: giữ nguyên', V.tach('chào').clean === 'chào' && V.tach('chào').viec === null);
check('null không nổ', V.tach(null).clean === '');
check(
  'trạng thái lạ rơi về done',
  V.tach('<!-- NAOTA_VIEC: {"status":"xyz"} -->x').viec.status === 'done',
);

// ---- 2. ve: thẻ kết quả ----
let m = msgGia('<p>Kết quả</p>');
V.ve(m, { kind: 'task', status: 'done', title: '<b>tên</b>', id: '1' });
check(
  'thẻ gắn lớp msg-viec + viec-done',
  m.classList.contains('msg-viec') && m.classList.contains('viec-done'),
);
check(
  'dòng đầu nằm TRƯỚC kết quả',
  m._bubble._html.indexOf('viec-head') < m._bubble._html.indexOf('Kết quả'),
);
check('có nhãn trạng thái', m._bubble._html.indexOf(VI['viec.st_done']) !== -1);
check(
  'tên việc được escape',
  m._bubble._html.indexOf('<b>tên</b>') === -1 &&
    m._bubble._html.indexOf('&lt;b&gt;tên&lt;/b&gt;') !== -1,
);
check(
  'có nút mở trang Việc bấm được',
  /class="viec-mo"/.test(m._bubble._html) && typeof m._nut._nghe.click === 'function',
);
m = msgGia('x');
V.ve(m, { status: 'blocked', title: 'a' });
// A paused job is Naota's to handle, so the card says "paused, Naota is on it", not "blocked".
check(
  'việc tạm dừng: lớp viec-blocked + nhãn tạm dừng, Naota đang lo',
  m.classList.contains('viec-blocked') && m._bubble._html.indexOf('tạm dừng, Naota đang lo') !== -1,
);

// ---- 3. ve: dòng đã giao (giọng nói) nằm DƯỚI bong bóng, không biến bong bóng thành thẻ ----
m = msgGia('Ừ, để xem ngay.');
V.ve(m, { kind: 'voice', status: 'giao', title: 'doanh thu hôm nay' });
check('dòng giao: không gắn lớp thẻ', !m.classList.contains('msg-viec'));
check(
  'dòng giao: nằm sau câu xác nhận',
  m._bubble._html.indexOf('viec-giao') > m._bubble._html.indexOf('Ừ, để xem'),
);
check('dòng giao: có tên việc', m._bubble._html.indexOf('doanh thu hôm nay') !== -1);

// ---- 4. Nối vào khung chat: chat-viec.js, chat-wiring.js và khung chat thật ----
const DONE = '<!-- NAOTA_VIEC: {"kind":"task","status":"done","title":"Đăng bài","id":"t1"} -->\n\nĐã đăng **3** bài';
const withCards = { use: ['cards'], before: (win) => runInPage(win, 'chat-viec.js') };
test('tin việc nền: khối được bóc trước khi vẽ chữ, đầu thẻ nằm trong bong bóng, mở lại vẫn là thẻ', async () => {
  const tab = await wiredTab(withCards);
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  tab.server.all({ type: 'push', session_id: 'a', content: DONE, message_id: 81 });
  await tab.tick(10);
  const looks = (el) => [el.classList.contains('viec-done'), el.querySelectorAll('.viec-head').length, el.textContent.includes('NAOTA_VIEC'), el.innerHTML.includes('<b>3</b>')];
  assert.deepEqual(looks(tab.all('.msg-viec')[0]), [true, 1, false, true]);
  tab.server.add('a', 'assistant', DONE);
  const again = await tab.reload();
  await again.tick(100);
  assert.deepEqual(looks(again.all('.msg-viec').pop()), [true, 1, false, true]);
});
test('giao việc bằng giọng: dòng giao dưới câu xác nhận, tải lại trang vẫn còn', async () => {
  const tab = await wiredTab(withCards);
  await tab.send('đăng bài giúp');
  tab.server.all({ type: 'response', session_id: tab.sid(), content: 'Ừ, để xem', background: 'Đăng bài' });
  tab.server.add(tab.sid(), 'assistant', 'Ừ, để xem\n\n<!-- NAOTA_VIEC: {"kind":"voice","status":"giao","title":"Đăng bài"} -->'); // as the server keeps it
  tab.server.end(tab.sid());
  const line = (t) => t.all('.viec-giao').map((el) => [el.textContent.includes('Đăng bài'), el.closest('.msg-naota').textContent.startsWith('Ừ, để xem')]);
  assert.deepEqual(line(tab), [[true, true]]);
  assert.deepEqual(line(await tab.reload()), [[true, true]]);
});
test('tin nền đọc thành tiếng phần chữ, không đọc khối ẩn', async () => {
  const tab = await openVoiceTab();
  tab.server.seed('a', 2);
  await tab.win.NaotaSessions.open('a');
  await tab.call();
  tab.server.all({ type: 'push', session_id: 'a', content: DONE, message_id: 81 });
  await tab.tick(3000);
  assert.deepEqual(tab.mouth.said, ['Đã đăng **3** bài']);
});
check('index.html nạp chat-viec.js', HTML.indexOf('/static/chat-viec.js') !== -1);

// ---- 5. CSS và chữ ----
const khoi = (sel) => {
  const i = CSS.indexOf(sel + ' {');
  return i < 0 ? '' : CSS.slice(i, CSS.indexOf('}', i));
};
check('dòng đầu thẻ chữ 16px', /font-size: 16px/.test(khoi('.viec-head')));
check('nút mở trang Việc chữ 16px', /font-size: 16px/.test(khoi('.viec-head .viec-mo')));
check('dòng giao chữ 16px', /font-size: 16px/.test(khoi('.msg-naota .viec-giao')));
check(
  'dải việc nền không còn chữ 11-13px',
  !/font-size: 1[123]px/.test(khoi('.bg-strip') + khoi('.bg-chip') + khoi('.bg-open')),
);
for (const k of Object.keys(VI).filter((k) => k.startsWith('viec.')))
  check('i18n en có ' + k, !!EN[k]);
check(
  'có đủ nhãn trạng thái',
  [
    'viec.st_done',
    'viec.st_blocked',
    'viec.st_failed',
    'viec.st_timeout',
    'viec.st_cancelled',
    'viec.mo_trang',
  ].every((k) => VI[k]),
);
check('chat-viec.js không có gạch dài', !/[\u2013\u2014]/.test(D('chat-viec.js')));

// ---- 6. Loop và nhắc hẹn: nhãn theo loại, nút mở trang Việc định kỳ ----
m = msgGia('x');
V.ve(m, { kind: 'loop', status: 'done', title: 'Quét đơn' });
// A finished loop or reminder folds to a strip with an icon; its kind is the strip's spoken name.
check(
  'a finished loop names its kind on the strip',
  m._bubble._html.indexOf('aria-label="' + VI['viec.loop_short'] + ': Quét đơn"') !== -1,
  m._bubble._html,
);
check(
  'loop: nút mở trang Việc định kỳ',
  /data-trang="selfimprove"/.test(m._bubble._html) &&
    m._bubble._html.indexOf(VI['viec.mo_dinh_ky']) !== -1,
);
m = msgGia('x');
V.ve(m, { kind: 'reminder', status: 'done', title: 'Uống nước' });
check(
  'a finished reminder names its kind on the strip',
  m._bubble._html.indexOf('aria-label="' + VI['viec.reminder_done'] + ': Uống nước"') !== -1,
  m._bubble._html,
);
m = msgGia('x');
V.ve(m, { kind: 'task', status: 'done', title: 'a' });
check('việc Kanban: nút vẫn mở trang Việc', /data-trang="kanban"/.test(m._bubble._html));
m = msgGia('x');
V.ve(m, { kind: 'loop', status: 'timeout', title: 'a' });
check(
  'loại không có nhãn riêng thì rơi về nhãn chung',
  m._bubble._html.indexOf(VI['viec.st_timeout']) !== -1,
);

// ---- 7. Unverified acceptance state on done and review task cards ----
r = V.tach(
  '<!-- NAOTA_VIEC: {"kind":"task","status":"review","title":"Draft","id":"t9","acceptance_check":"unverified"} -->\nBody',
);
check(
  'tach preserves acceptance_check when present',
  r.viec && r.viec.status === 'review' && r.viec.acceptance_check === 'unverified',
);
global.ic = (name) => '<ic:' + name + '>';
try {
  m = msgGia('<p>Body</p>');
  V.ve(m, {
    kind: 'task',
    status: 'done',
    title: 'Draft',
    id: 't9',
    acceptance_check: 'unverified',
  });
  check(
    'unverified done card sets viec-unverified, warning icon, and unverified label',
    m.classList.contains('viec-done') &&
      m.classList.contains('viec-unverified') &&
      m._bubble._html.includes('<ic:triangle-alert>') &&
      m._bubble._html.includes(VI['viec.st_unverified']),
  );
  m = msgGia('<p>Body</p>');
  V.ve(m, {
    kind: 'task',
    status: 'review',
    title: 'Draft',
    id: 't10',
    acceptance_check: 'unverified',
  });
  check(
    'unverified review card sets viec-review, viec-unverified, and warning label',
    m.classList.contains('viec-review') &&
      m.classList.contains('viec-unverified') &&
      m._bubble._html.includes('<ic:triangle-alert>') &&
      m._bubble._html.includes(VI['viec.st_unverified']),
  );
  m = msgGia('<p>Body</p>');
  V.ve(m, { kind: 'task', status: 'done', title: 'Ok', id: 't11', acceptance_check: 'ai' });
  check(
    'verified done card does not get viec-unverified',
    !m.classList.contains('viec-unverified') && m._bubble._html.includes(VI['viec.st_done']),
  );
} finally {
  delete global.ic;
}

if (fails.length) {
  console.log('\n' + fails.length + ' FAIL');
  process.exitCode = 1;
} else console.log('\nTất cả ok');
