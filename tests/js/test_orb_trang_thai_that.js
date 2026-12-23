/* Orb chỉ báo trạng thái THẬT, và voice.js chen ngang theo kiểu tạm dừng (Voice V1 spec mục 3.5 và 4).

   Chạy:  node tests/js/test_orb_trang_thai_that.js

   Giữ chỗ nối giữa ba file, vì hỏng ở đây không ai thấy: thiếu một móc là orb báo sai (cứ "ĐANG NÓI" dù đã im,
   hoặc không bao giờ hiện "ĐANG KẾT NỐI LẠI") mà console không có lỗi gì.
     1. app.js: mọi lần đổi orb đi qua bộ đạo diễn, không còn gọi setOrbState("thinking"/"speaking") lẻ tẻ.
     2. chạy thật app.js cùng khung chat (voice_app_kit.js): mất mạng, nối lại, gọi công cụ, xong lượt, bấm Dừng.
     3. voice.js: phải đủ 2 nhịp (200 ms) mới nghi là bị chen, rồi phát tiếng ngắn xác nhận; có thật
        pause/resume/lastSpokenPrefix; đang tạm dừng thì isSpeaking() trả false.
     4. index.html nạp voice-turn.js trước voice.js, chat-blocks/ui-actions trước app.js; có hai hàng cài đặt mới;
        từ điển vi và en đủ nhãn orb; CSS có lớp cho các trạng thái mới. */
const fs = require('fs');
const path = require('path');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');
const root = path.join(__dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
const app = read('dashboard/app.js');
const voice = read('dashboard/voice.js');
const html = read('dashboard/index.html');
const css = read('dashboard/style.css');
const vi = JSON.parse(read('dashboard/i18n/vi.json'));
const en = JSON.parse(read('dashboard/i18n/en.json'));

let fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

// 1. app.js đi qua đạo diễn
check('app.js dựng đạo diễn từ voice-turn.js', /new window\.NaotaVoiceTurn\.VoiceTurn\(/.test(app));
check("app.js không còn setOrbState('thinking') rải rác", !/setOrbState\(['"]thinking['"]/.test(app));
check("app.js không còn setOrbState('speaking') rải rác", !/setOrbState\(['"]speaking['"]/.test(app));
check(
  "app.js không còn setOrbState('', ready) rải rác",
  !/setOrbState\((""|''), window\.t\(['"]orb\.ready['"]\)\)/.test(app),
);
check(
  'capNhatOrb là nơi duy nhất gọi setOrbState',
  (app.match(/setOrbState\(/g) || []).length === 2,
); // định nghĩa + capNhatOrb

// 2. sự kiện thật
const orbOf = (tab) => [tab.app2.turnTaker.state, tab.$('orbState').textContent];
test('mất mạng: orb báo đang kết nối lại, có mạng thì trở về', async () => {
  const tab = await openVoiceTab();
  assert.deepEqual(orbOf(tab), ['idle', 'orb.ready']);
  tab.server.down();
  await tab.tick(3000);
  assert.deepEqual(orbOf(tab), ['reconnecting', 'app.orb_reconnecting']);
  tab.server.back();
  await tab.tick(9000);
  assert.deepEqual(orbOf(tab), ['idle', 'orb.ready']);
});
test('một lượt: đang nghĩ, tên công cụ, rồi sẵn sàng; lượt của chat khác không đụng tới orb', async () => {
  const tab = await openVoiceTab();
  await tab.send('hỏi');
  const sid = tab.sid();
  assert.deepEqual(orbOf(tab), ['processing', 'app.orb_thinking']);
  tab.server.all({ type: 'tool_call', session_id: sid, tool: 'pos' });
  assert.deepEqual(orbOf(tab), ['processing', 'app.orb_tool pos']);
  tab.server.answer(sid, 'đáp');
  assert.deepEqual(orbOf(tab), ['idle', 'orb.ready']);
  tab.server.seed('b', 2);
  tab.server.start('b');
  assert.deepEqual(orbOf(tab), ['idle', 'orb.ready']);
  await tab.win.NaotaSessions.open('b');
  assert.equal(orbOf(tab)[0], 'processing');
  await tab.win.NaotaSessions.open(sid);
  assert.equal(orbOf(tab)[0], 'idle');
});
test('đang đọc thì báo đang nói, đọc xong về nghe; bấm Dừng thì im và về nghe luôn', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  await tab.speak('hỏi');
  tab.server.say(tab.sid(), 'Một hai ba bốn năm. ');
  await tab.tick(300);
  assert.equal(orbOf(tab)[0], 'speaking');
  tab.app.voice.stop();
  await tab.tick(100);
  assert.deepEqual([orbOf(tab)[0], tab.mouth.isSpeaking(), tab.app.voice.running()], ['listening', false, false]);
  await tab.speak('hỏi nữa');
  tab.server.say(tab.sid(), 'Một hai ba. ');
  tab.server.answer(tab.sid(), 'Một hai ba. ');
  await tab.tick(200);
  assert.equal(orbOf(tab)[0], 'speaking');
  await tab.tick(3000);
  assert.equal(orbOf(tab)[0], 'listening');
});
check('nghe xong đi qua veTinTuGiong (luật CHỜ/DỪNG)', /txt = drawVoiceMsg\(txt\);/.test(app));
check('stop_turn bấm hộ nút Dừng', /case 'stop_turn':\s*chat\(\)\.stop\(\)/.test(app));
check(
  'pause_tts đặt đồng hồ chen ngang giả theo falseInterruptMs',
  /case 'pause_tts':[\s\S]{0,300}turnTaker\.opts\.falseInterruptMs/.test(app),
);
check('orb nhãn tool dùng app.orb_tool', /app\.orb_tool/.test(app));
check(
  'dải việc nền báo số cho orb',
  /window\.NaotaOrb\.setBackground/.test(read('dashboard/background-strip.js')),
);

// 3. voice.js
// 2 nhịp = 200 ms là đủ để NGHI NGỜ, vì nghi ngờ chỉ dẫn tới một cú nhá tiếng 400 ms
// chứ không dừng hẳn nữa (test_ngat_loi_nha_tieng.js). Bản cũ phải để 5 nhịp vì chạm ngưỡng
// là câm luôn, và chính vì thế một tiếng "thôi" ngắn không bao giờ ngắt được lời Naota.
check(
  'voice.js: 2 nhịp = 200 ms để nghi ngờ',
  /this\.bargeMinTicks = 2;/.test(voice) && /streak < this\.bargeMinTicks/.test(voice),
);
check(
  'voice.js: _bargeIn ưu tiên onBargeConfirm (đã chắc), rồi mới tới onBargeStart cũ',
  /_bargeIn\(\) \{\s*\n\s*if \(this\.onBargeConfirm\)/.test(voice) &&
    /if \(this\.onBargeStart\)/.test(voice),
);
check(
  'voice.js: có pauseSpeaking/resumeSpeaking',
  /pauseSpeaking\(\) \{/.test(voice) && /resumeSpeaking\(\) \{/.test(voice),
);
check(
  'voice.js: isSpeaking() = false khi tạm dừng',
  /isSpeaking\(\) \{\s*\n\s*if \(this\._paused\) return false;/.test(voice),
);
check(
  'voice.js: lastSpokenPrefix có thật',
  /lastSpokenPrefix\(\) \{/.test(voice) &&
    /_finishedChunks\.push\(this\.ttsChunks\[i\]\)/.test(voice),
);
check('voice.js: độ trễ im lặng hỏi endpointDelay', /this\.endpointDelay\(display\)/.test(voice));
check(
  'voice.js: startListening(tuDong, giuTieng) không giết tiếng khi giữ',
  /if \(!giuTieng\) \{\s*this\.synth\.cancel\(\);\s*this\.stopSpeaking\(\);\s*\}/.test(voice),
);
check(
  'voice.js: đo mạng chậm qua onplaying',
  /audio\.onplaying = /.test(voice) && /this\.onSlow/.test(voice),
);
check('voice.js: công tắc bargeEnabled', /if \(!this\.bargeEnabled\) return;/.test(voice));
check(
  'voice.js: onSpeakStart/onSpeakEnd',
  /this\.onSpeakStart\(\)/.test(voice) && /this\.onSpeakEnd\(\)/.test(voice),
);

// 4. index.html, i18n, css
const iTurn = html.indexOf('voice-turn.js'),
  iVoice = html.indexOf('/static/voice.js');
const iBlocks = html.indexOf('/static/chat-blocks.js'), // NaotaUiContext lives there now
  iAct = html.indexOf('ui-actions.js'),
  iApp = html.indexOf('/static/app.js');
check('index.html: voice-turn.js trước voice.js', iTurn > 0 && iTurn < iVoice);
check(
  'index.html: chat-blocks.js (khối ngữ cảnh giao diện) và ui-actions.js trước app.js',
  iBlocks > 0 && iAct > 0 && iBlocks < iApp && iAct < iApp,
);
const vVoice = +((html.match(/\/static\/voice\.js\?v=(\d+)/) || [])[1] || 0),
  vApp = +((html.match(/\/static\/app\.js\?v=(\d+)/) || [])[1] || 0);
check(
  'index.html: ?v= voice.js >= 19 và app.js >= 104 (bản Voice V1)',
  vVoice >= 19 && vApp >= 104,
);
// ô "im lặng rồi gửi" và công tắc ngắt lời đã gỡ khỏi Cài đặt (máy tự lo: 1,2 giây,
// ngắt lời luôn bật), xem test_voice_settings_simple.js.
check(
  'index.html: không còn ô im lặng rồi gửi và công tắc ngắt lời',
  !/name="endpoint"/.test(html) && !/id="qsBarge"/.test(html),
);
[
  'app.orb_waiting',
  'app.orb_tool',
  'app.orb_paused',
  'app.orb_reconnecting',
  'app.orb_mic_error',
  'app.orb_slow',
  'app.orb_background',
].forEach((k) => {
  check('i18n vi+en có ' + k, typeof vi[k] === 'string' && typeof en[k] === 'string');
});
check(
  'css: lớp orb waiting/paused/reconnecting/error',
  /\.cau-trthai\.waiting/.test(css) &&
    /\.cau-trthai\.paused/.test(css) &&
    /\.cau-trthai\.reconnecting/.test(css) &&
    /\.cau-trthai\.error/.test(css),
);

if (fails.length) {
  console.log('\nFAIL:', fails.length, fails);
  process.exitCode = 1;
} else console.log('\nOK - orb trạng thái thật');
