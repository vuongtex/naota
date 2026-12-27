/* AI sửa ảnh rồi GHI ĐÈ đúng đường dẫn cũ: tin mới phải hiện ẢNH MỚI.

       node tests/js/test_anh_sua_cung_ten.js

   Lỗi đã gặp: nhờ AI sửa một ảnh nó vừa tạo, AI sửa đúng và giữ nguyên đường dẫn, thì
   khung chat vẫn hiện ảnh cũ tới khi tải lại trang. Lý do: cùng một URL /files/raw thì trình
   duyệt dùng lại ảnh đã nạp. Nay mỗi bong bóng của Naota mang một "phiên bản" ảnh (mốc giờ của
   tin), gắn thành &v= vào đường ảnh: tin mới luôn tải ảnh mới, tin cũ dựng lại vẫn đúng URL cũ
   nên tải lại trang không tải lại ảnh vô cớ.

   Ghi chú: KHÔNG dùng ký tự em dash. */
'use strict';
// An outside picture waits for a tap unless its site is trusted on this device.
globalThis.localStorage = { getItem: () => JSON.stringify(['vi.du']), setItem() {} };
const { mdToHtml } = require('../../dashboard/chat-render.js');
const { wiredTab } = require('./chat_wiring_kit.js');

const fails = [];
function check(name, cond, extra) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') + name + (cond || extra === undefined ? '' : '  [' + extra + ']'),
  );
  if (!cond) fails.push(name);
}
global.currentBrainPath = () => 'brains/Brain Default';
const srcs = (h) =>
  [...h.matchAll(/<img[^>]* src="([^"]*)"/g)].map((m) => m[1].replace(/&amp;/g, '&'));
const thu = (h) =>
  ((h.match(/data-nt-thu="([^"]*)"/) || [])[1] || '')
    .replace(/&amp;/g, '&')
    .split('|')
    .filter(Boolean);

const ANH = '![cách làm](attachments/cach-lam.png)';

// ---- 1. Không có phiên bản: y như cũ (trình sửa .md, nơi khác) ----
let h = mdToHtml(ANH);
check(
  'không truyền anhV: đường ảnh giữ nguyên, không có &v=',
  srcs(h).length === 1 && !/[?&]v=/.test(h),
  h,
);

// ---- 2. Có phiên bản: ảnh chính và mọi đường dự phòng đều mang &v= ----
h = mdToHtml(ANH, null, { anhV: '1790000000123' });
check('ảnh chính mang &v= của bong bóng', srcs(h)[0].endsWith('&v=1790000000123'), srcs(h)[0]);
const hThu = mdToHtml('![x](anh/cach-lam.png)', null, { anhV: '1790000000123' });
check(
  'đường dự phòng (thử attachments/ khi 404) cũng mang &v=',
  thu(hThu).length > 0 && thu(hThu).every((u) => u.endsWith('&v=1790000000123')),
  thu(hThu).join(' | '),
);
check(
  'link phóng to (lightbox) mở đúng ảnh mới',
  /class="nt-img-link" href="[^"]*&amp;v=1790000000123"/.test(h),
);
const h2 = mdToHtml(ANH, null, { anhV: '1790000009999' });
check('hai tin khác nhau thì hai URL khác nhau (tin mới nạp ảnh mới)', srcs(h)[0] !== srcs(h2)[0]);
check(
  'cùng một tin dựng lại (stream nhiều khung) thì URL y hệt, không nạp lại mỗi khung',
  srcs(mdToHtml(ANH, null, { anhV: '1790000000123' }))[0] === srcs(h)[0],
);
check(
  'ảnh wikilink ![[...]] cũng mang &v=',
  srcs(mdToHtml('![[attachments/cach-lam.png]]', null, { anhV: '42' }))[0].endsWith('&v=42'),
);
check(
  'ảnh ngoài (https) không bị gắn &v=',
  srcs(mdToHtml('![x](https://vi.du/a.png)', null, { anhV: '42' }))[0] === 'https://vi.du/a.png',
);
check('phiên bản không rò sang lượt render sau', !/[?&]v=/.test(mdToHtml(ANH)));
check(
  'trình sửa .md (không truyền anhV) không bị gắn &v=, lưu lại không đổi đường dẫn',
  !/[?&]v=/.test(mdToHtml(ANH, null, { trinhSua: true })),
);

// ---- 3. The chat pane, with the real renderer behind chat-wiring.js ----
async function checkChatPane() {
  const tab = await wiredTab({ use: ['md'], parts: { mdToHtml, NaotaStreamCut: null } });
  const shown = () => srcs(tab.all('.msg-naota').pop().querySelector('.bubble').innerHTML);
  const version = (src) => (/[?&]v=(\d+)$/.exec(src || '') || [])[1];

  await tab.send('vẽ ảnh');
  const sid = tab.sid();
  tab.server.say(sid, ANH);
  await tab.tick(300);
  const first = shown()[0];
  check('bong bóng đang viết: ảnh có phiên bản', !!version(first), first);
  tab.server.say(sid, '\n\nảnh đây anh');
  await tab.tick(2000);
  check('viết tiếp vẫn đúng URL đó, không nạp lại mỗi khung', shown()[0] === first, shown()[0]);
  const whole = ANH + '\n\nảnh đây anh';
  tab.server.answer(sid, whole);
  await tab.tick(10);
  check('viết xong vẫn đúng URL đó', shown()[0] === first, shown()[0]);

  await tab.tick(60000);
  await tab.send('sửa lại ảnh, giữ nguyên tên');
  tab.server.answer(sid, ANH);
  await tab.tick(10);
  const second = shown()[0];
  check('ảnh sửa cùng tên: tin mới có URL khác tin cũ', !!version(second) && second !== first, second);

  // Opened from the server: the version is the time of the message itself, the same every time.
  tab.server.add('cu', 'user', 'vẽ');
  tab.server.add('cu', 'assistant', ANH, { ts: 1790000000 });
  await tab.win.NaotaSessions.open('cu');
  check('tin dựng lại từ lịch sử dùng mốc giờ của chính nó', version(shown()[0]) === '1790000000000', shown()[0]);
}

checkChatPane()
  .catch((err) => check('khung chat chạy được', false, String((err && err.stack) || err)))
  .then(() => {
    if (fails.length) {
      console.log('\nFAIL:', fails.length, fails);
      process.exit(1);
    }
    console.log('\nOK - ảnh sửa cùng tên hiện ảnh mới');
  });
