/* Attachments must never vanish, neither on an early Enter nor when a chat is reopened.

       node tests/js/test_dinh_kem_khong_roi.js

   The report that started this: "gửi ảnh hoặc văn bản thì sau khi ấn enter không hiện ở đoạn
   chat, cũng không xem lại là đã gửi ảnh nào hay file nào".

   There were two separate causes:

   1. Enter pressed too early. Someone pastes an image (or a long text that becomes a .txt file),
      types a question and hits Enter while /upload is still running. sendMessage keeps only
      attachments that already have a path, so the unfinished file was dropped without a word:
      the message went out empty-handed and Naota never saw the file. Now the send waits for
      the upload, and a broken upload is reported instead of swallowed.

   2. Reopening a chat from the server (History, or recovery after the tab slept). The server
      stores only the text, with the "[File đính kèm ...]" block the dashboard puts in front.
      openStoredSession cut that block off and rebuilt the bubble with no attachments. Now the
      file list is read back from the block itself (readAttachments, formerly docDinhKem).

   Reading the block back and waiting for the upload are held by test_chat_reopen.js ("ex.7 8 files of
   a stored message") and test_chat_races.js ("M16"). This file runs the two details those leave out:
   what the postponed send carries along, and when the hint under the files goes away. */
const fs = require('fs');
const path = require('path');
const { openTab } = require('./chat_frame_kit.js');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (name) => fs.readFileSync(path.join(dashboardDir, name), 'utf8');
const trayJs = readDashboard('attach-tray.js');
const styleCss = readDashboard('style.css');
const indexHtml = readDashboard('index.html');
const viStrings = JSON.parse(readDashboard(path.join('i18n', 'vi.json')));
const enStrings = JSON.parse(readDashboard(path.join('i18n', 'en.json')));

const failed = [];
function check(label, passed, detail) {
  const suffix = !passed && detail ? '  [' + detail + ']' : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failed.push(label);
}

// ---------------------------------------------------------------------------------------------
// 1. The Run button of a workflow while a file is still going up, and the hint line
// ---------------------------------------------------------------------------------------------
async function checkTray() {
  const uploads = [];
  const tab = await openTab({
    hosts: { upload: { send: () => new Promise((done) => uploads.push(done)) } },
  });
  const saved = (name) => ({
    answered: true,
    status: 200,
    body: { ok: true, staged: '/tam/' + name, name, kind: 'file', size: 3 },
  });
  const file = (name) => ({ name, type: '', size: 3 });
  const hint = () => tab.$('attachBar').querySelectorAll('.dinh-ghi').map((el) => el.textContent).join();

  tab.win.NaotaAttach.upload(file('gia.xlsx'));
  tab.win.NaotaSend('/workflow chay', { wfRun: true });
  tab.win.NaotaSend('/workflow chay', { wfRun: true });
  await tab.tick(0);
  check('nothing leaves while the file is still going up', tab.messages().length === 0);
  await tab.tick(600);
  uploads[0](saved('gia.xlsx'));
  await tab.tick(10);
  const [first] = tab.messages();
  check('two presses are one message once it is up', tab.messages().length === 1, String(tab.messages().length));
  check(
    'the postponed send keeps what the button asked for (wfRun)',
    !!first && first.wf_run === true && first.message.includes('- /tam/gia.xlsx'),
  );
  tab.server.answer(tab.sid(), 'xong');
  await tab.tick(10);

  tab.win.NaotaAttach.upload(file('nhanh.txt'));
  tab.win.NaotaSend('Tuần này'); // an answer button, pressed just before the file is up
  await tab.tick(100);
  uploads[1](saved('nhanh.txt'));
  await tab.tick(10);
  check(
    'a button pressed right before the upload ends is not taken for a double click and lost',
    tab.messages().length === 2 && tab.messages()[1].message.endsWith('Tuần này'),
    tab.messages().length + ' sent, box: ' + JSON.stringify(tab.box()),
  );
  tab.server.answer(tab.sid(), 'xong');
  await tab.tick(10);
  tab.cx.tray.take(); // whatever became of it, the next step starts with an empty tray

  tab.win.NaotaAttach.upload(file('hong.pdf'));
  await tab.tick(0);
  uploads[2]({ answered: false, failure: 'offline' });
  await tab.send('đọc giúp');
  check('a failed upload blocks the send and says so', hint() === 'app.att_failed_send' && tab.box() === 'đọc giúp', hint());
  tab.win.NaotaAttach.upload(file('khac.pdf'));
  await tab.tick(0);
  check('uploading a new file clears the old hint', hint() === '', hint());
  uploads[3](saved('khac.pdf'));
  await tab.send('đọc giúp');
  tab.$('attachBar').querySelectorAll('.dinh-the.loi .the-x')[0].click();
  check('removing the broken file clears it too', hint() === '', hint());
  await tab.send('đọc giúp');
  check('and then the message goes, with the file that worked', tab.messages().pop().message.includes('- /tam/khac.pdf'));
}

// ---------------------------------------------------------------------------------------------
// 2. Interface strings, CSS, cache busting
// ---------------------------------------------------------------------------------------------
const hasText = (table, key) => typeof table[key] === 'string' && table[key].length > 0;
for (const key of ['app.att_wait_send', 'app.att_failed_send']) {
  check('vi.json has ' + key, hasText(viStrings, key));
  check('en.json has ' + key, hasText(enStrings, key));
}
check(
  'the attachment bar can draw a hint line (.dinh-ghi)',
  /div\.dinh-ghi/.test(trayJs) && /\.dinh-ghi\b/.test(styleCss),
);
check(
  'index.html bumps app.js so browsers drop the old copy',
  /app\.js\?v=(10[3-9]|1[1-9]\d|[2-9]\d\d|\d{4,})/.test(indexHtml),
  (indexHtml.match(/app\.js\?v=\d+/) || [])[0],
);

checkTray()
  .catch((err) => check('the chat pane ran', false, String((err && err.stack) || err)))
  .then(() => {
    console.log();
    if (failed.length) {
      console.log('FAIL ' + failed.length + ': ' + failed.join('; '));
      process.exit(1);
    }
    console.log('OK - test_dinh_kem_khong_roi: tất cả pass');
  });
