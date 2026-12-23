/* iPhone: kéo ảnh vừa chụp vào ô chat thì thấy ảnh, nhưng bấm gửi thì hỏng.

   Đã gặp: kéo ảnh chụp màn hình (ảnh nhỏ ở góc) vào ô chat, chip hiện ảnh, bấm gửi thì lỗi. Lý do: iPhone chỉ cho
   đọc file kéo thả khi sự kiện thả còn đang chạy. Naota cũ chỉ giữ tham chiếu File, tới lúc tải lên mới đọc thì
   quyền đã hết. Bản sửa: attach-tray.js đọc ngay trong sự kiện
   và gói bản sao lại thành File mới; file 0 byte thì báo luôn trên chip. Đường thả thường do
   test_chat_composer.js giữ ("3 dropping"); ở đây là iPhone thật và những file khó đọc.

   Chạy:  node tests/js/test_keo_tha_anh_iphone.js
   Lưu ý: không dùng dấu gạch dài em dash. */
'use strict';
const fs = require('fs');
const path = require('path');
const { openTab, Event } = require('./chat_frame_kit.js');
const root = path.join(__dirname, '..', '..');
const vi = JSON.parse(fs.readFileSync(path.join(root, 'dashboard', 'i18n', 'vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(root, 'dashboard', 'i18n', 'en.json'), 'utf8'));

const fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

check(
  'có chữ báo file rỗng (vi/en), không em dash',
  typeof vi['app.att_empty'] === 'string' &&
    typeof en['app.att_empty'] === 'string' &&
    !new RegExp(String.fromCharCode(0x2014)).test(vi['app.att_empty'] + en['app.att_empty']),
);

(async () => {
  const jobs = [];
  const tab = await openTab({
    hosts: { upload: { send: async (job) => { jobs.push(job); return { answered: false, failure: 'offline' }; } } },
  });
  const buf = new Uint8Array([137, 80, 78, 71]).buffer;
  // Đưa một file vào khung chat; trả về file thật sự được tải lên (undefined: không tải).
  async function give(type, file, onEventEnd) {
    jobs.length = 0;
    const data = { types: ['Files'], files: [file], getData: () => '' };
    tab.area.dispatchEvent(new Event(type, { bubbles: true, clipboardData: data, dataTransfer: data }));
    if (onEventEnd) onEventEnd();
    await tab.tick(0);
    return jobs[0] && jobs[0].file;
  }

  // iPhone: chỉ đọc được khi gọi arrayBuffer() trước lúc sự kiện kết thúc.
  for (const type of ['drop', 'paste']) {
    let trongSuKien = true;
    const that = {
      name: 'IMG_0001.PNG',
      type: 'image/png',
      lastModified: 5,
      size: 4,
      arrayBuffer: () => (trongSuKien ? Promise.resolve(buf) : Promise.reject(new Error('NotReadableError'))),
    };
    const ban = await give(type, that, () => { trongSuKien = false; });
    check(
      'đọc ngay trong sự kiện, tải lên bản sao giữ tên, kiểu, mốc giờ (' + type + ')',
      !!ban && ban !== that && ban.size === 4 && ban.name === 'IMG_0001.PNG' && ban.type === 'image/png' && ban.lastModified === 5,
    );
  }

  const docRong = { name: 'x.png', type: 'image/png', size: 4, arrayBuffer: () => Promise.resolve(new ArrayBuffer(0)) };
  check('đọc ra 0 byte thì tải file gốc', (await give('drop', docRong)) === docRong);
  const nem = { name: 'x.png', type: 'image/png', size: 4, arrayBuffer() { throw new Error('hỏng'); } };
  check('đọc hỏng ngay lúc gọi thì tải file gốc, không ném lỗi', (await give('drop', nem)) === nem);
  const cu = { name: 'x.png', type: 'image/png', size: 4 };
  check('trình duyệt cũ không có arrayBuffer() thì vẫn tải file gốc', (await give('drop', cu)) === cu);

  const rong = { name: 'rong.png', type: 'image/png', size: 0, arrayBuffer: () => Promise.resolve(new ArrayBuffer(0)) };
  const len = await give('drop', rong);
  const chip = tab.$('attachBar').querySelectorAll('.dinh-the').pop();
  check(
    'file 0 byte báo lỗi ngay trên chip, không gửi lên máy chủ',
    len === undefined && chip.classList.contains('loi') && chip.querySelector('.the-phu').textContent === 'app.att_empty',
  );
  const khongTen = { name: '', type: '', size: 4, lastModified: 5, arrayBuffer: () => Promise.resolve(buf) };
  const k = await give('drop', khongTen);
  check('file không tên, không kiểu vẫn có tên dùng được', !!k && k.name === 'file' && jobs[0].name === 'file');

  if (fails.length) {
    console.log('\nFAIL:', fails.length, fails);
    process.exit(1);
  }
  console.log('\nOK - kéo thả ảnh trên iPhone');
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
