/* Voice V2 - dây nối giữa dashboard và server (làn nhanh, nghe bằng Groq, bậc Live).

       node tests/js/test_voice_v2_day_noi.js

   Đợt này có hai cách hỏng mà không ai thấy: khung WS thiếu cờ `voice` thì làn nhanh không bao
   giờ chạy và cũng chẳng báo lỗi; không bọc onTranscript thì Groq không bao giờ được gọi. Các điểm giữ:
     1. tin nói ra mang voice và voice_input, tin gõ trong cuộc gọi chỉ mang voice (chạy thật app.js cùng khung chat,
        voice_app_kit.js); cài đặt giọng nạp từ /settings.
     2. voice.js thu âm song song khi có sttUpload, gửi lên /stt, vứt đoạn chưa xong khi mic tắt vì TTS đang đọc.
     3. voice-live.js đẩy PCM16 16 kHz lên, phát ra 24 kHz, xả hàng đợi khi bị interrupted, có hàm sendText.
     4. app.js ở chế độ live: nút mic mở phiên Live, còn keep-alive thì không bật Web Speech.
     5. console.js có thẻ Giọng nói lấy /voice/options và tự lưu section voice; i18n không thiếu khoá; index.html nạp voice-live.js. */
const fs = require('fs');
const { mainFamilySource } = require('./_main_source');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');
const app = read('dashboard/app.js'),
  voice = read('dashboard/voice.js'),
  live = read('dashboard/voice-live.js');
const consoleJs = read('dashboard/console.js'),
  html = read('dashboard/index.html');
const vi = JSON.parse(read('dashboard/i18n/vi.json')),
  en = JSON.parse(read('dashboard/i18n/en.json'));
const main = mainFamilySource();

let fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

// 1
test('tin nói mang voice và voice_input; gõ trong cuộc gọi chỉ mang voice; cúp máy rồi gõ thì không mang gì', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  const flags = () => { const m = tab.messages().pop(); return [m.message.split('\n\n').pop(), m.voice, m.voice_input]; };
  await tab.speak('nói này');
  assert.deepEqual(flags(), ['nói này', true, true]);
  tab.server.answer(tab.sid(), 'dạ');
  await tab.tick(3000);
  await tab.send('gõ này');
  assert.deepEqual(flags(), ['gõ này', true, false]);
  tab.server.answer(tab.sid(), 'dạ');
  await tab.tick(3000);
  await tab.hang();
  await tab.send('gõ sau');
  assert.deepEqual(flags(), ['gõ sau', false, false]);
});
check('app.js: commit từ đạo diễn bật cờ _tuGiong', /if \(each\) fromVoice = true;/.test(app));
check(
  'app.js: chế độ theo đường gọi /voice/call, tai từ /voice/ear',
  /fetch\('\/voice\/call'\)/.test(app) &&
    /callMode = modeName;/.test(app) &&
    /fetch\('\/voice\/ear'\)/.test(app) &&
    /voice\.sttUpload = isUpload;/.test(app),
);
check(
  'app.js: xuất NaotaVoiceMode.refresh cho trang Cài đặt',
  /window\.NaotaVoiceMode = \{ refresh: loadVoiceSettings/.test(app),
);
check(
  'server: nhánh voice chỉ khi payload.voice + mode fast',
  /payload\.get\("voice"\)/.test(main) && /voice_conf\.get\("mode"\) == "fast"/.test(main),
);

// 2
// Callback behavior is covered by test_voice_focus_app and test_voice_capture_lifecycle.
check(
  'voice.js: MediaRecorder start(250) khi sttUpload',
  /if \(!this\.sttUpload \|\| !this\.micStream/.test(voice) && /recorder\.start\(250\)/.test(voice),
);
// POST language, partial capture and fallback execute in test_voice_capture_lifecycle.js.
check(
  'voice.js: mic tắt vì TTS thì bỏ đoạn ghi',
  /_muteRecognition\(\) \{[\s\S]{0,700}this\._stopRecorder\(\)\.catch/.test(voice),
);
check('voice.js: file quá nhỏ (dưới 2 KB) không gửi', /blob\.size < 2000/.test(voice));

// 3
check('live: 16 kHz lên, 24 kHz xuống', /IN_RATE = 16000,\s*OUT_RATE = 24000/.test(live));
check(
  'live: interrupted -> dropPlayback',
  /d\.type === 'interrupted'\) \{[\s\S]{0,120}dropPlayback\(\)/.test(live),
);
check('live: gửi Int16 buffer nhị phân', /sendCapture\(toPcm16\(f32\)\.buffer, canSend, socket\)/.test(live));
check(
  'voice.js: tải trước đoạn KẾ trong hàng đợi khi ở khúc cuối',
  /_preloadNextQueued\(\) \{/.test(voice) &&
    /this\._chunkIndex !== chunks\.length - 1\) return;/.test(voice) &&
    /else this\._preloadNextQueued\(\);/.test(voice),
);
check(
  'voice.js: enqueue lúc đang đọc thì tải trước ngay',
  /if \(this\.isPlaying\) this\._preloadNextQueued\(\);/.test(voice),
);
check(
  'voice.js: preload khớp theo URL, không theo index',
  /warm && warm\.url === url/.test(voice) && !/_preloaded\.i === i/.test(voice),
);
check(
  'server: làn nhanh chỉ đẩy câu đã khép qua split_speakable',
  /voice_brain\.split_speakable\(reply, spoken_upto, final\)/.test(main),
);
check(
  'live: có sendText và stop',
  /sendText: sendTypedText,\s*sendContext: sendPageContext/.test(live) && /type: 'stop'/.test(live),
);
check('live: phát nối tiếp theo nextAt', /queueEnd = startAt \+ chunkBuffer\.duration/.test(live));
check(
  'live: bị ngắt thì đo ms đã phát TRƯỚC khi xả rồi gửi khung played',
  /var heardMs = heardSoFarMs\(\);[\s\S]{0,80}dropPlayback\(\);[\s\S]{0,80}sendJson\(\{ type: 'played', ms: heardMs \}\)/.test(
    live,
  ),
);
check(
  'live: sendContext chỉ gửi khi đổi',
  /if \(latest === lastCtx/.test(live) &&
    /type: 'context'/.test(live) &&
    /sendContext: sendPageContext/.test(live),
);
check('live: nhận reconnected', /reconnected: \(\) => notify\('onReconnected'\)/.test(live));
test('phiên Live nhận trang đang mở và đoạn đang bôi đen, cập nhật mỗi 1,5 giây, thôi khi cúp máy', async () => {
  let page = 'kanban';
  const tab = await openVoiceTab({ mode: 'live', hosts: { page: { current: () => page } } });
  const told = () => tab.voiceLog.filter((x) => x[0] === 'liveContext').map((x) => x[1]);
  await tab.call();
  assert.ok(told()[0].startsWith('[NGỮ CẢNH GIAO DIỆN: ') && told()[0].includes('kanban'));
  page = 'tasks';
  await tab.tick(1600);
  assert.ok(told().pop().includes('tasks'));
  await tab.hang();
  const n = told().length;
  await tab.tick(5000);
  assert.equal(told().length, n);
});
check(
  'server: ask_naota chạy nền bằng create_task, không await trong vòng đọc',
  /call\.track\(on_tool_call\(event\)\)/.test(main) && /task = asyncio\.create_task\(coro\)/.test(main),
);
check(
  'server: nhận khung context và played',
  /kind == "context"/.test(main) && /kind == "played"/.test(main),
);
check(
  'server: goaway -> reconnect',
  /if event\.get\("type"\) == "goaway":/.test(main) && /await prov\.reconnect\(\)/.test(main),
);

// 4
check(
  'app.js: chế độ live -> batLive/tatRanhTay ở nút mic',
  /if \(callMode === 'live'\) \{/.test(app) &&
    /startLive\((?:takeIncomingOpener\(\))?\)/.test(app) &&
    /else stopHandsFree\(\);/.test(app),
);
check(
  'app.js: keep-alive không mở Web Speech khi live',
  /talkMode &&\s*callMode !== 'live' &&\s*!voice\.isListening/.test(app),
);
test('cuộc gọi Live: câu của hai bên thành tin thường trong khung chat, tải lại trang vẫn còn', async () => {
  const tab = await openVoiceTab({ mode: 'live' });
  await tab.call();
  const { hooks } = tab.live;
  hooks.onReady({ session_id: 'L' });
  hooks.onTranscript('user', 'còn áo', false);
  assert.deepEqual(tab.draftWords(), ['còn áo']);
  hooks.onTranscript('user', 'còn áo không', true);
  hooks.onTranscript('assistant', 'Dạ **còn** ', false);
  hooks.onTranscript('assistant', '12 cái.', false);
  hooks.onTurnDone();
  await tab.tick(300);
  hooks.onToolResult('ask_naota', 'Bảng tồn kho');
  assert.deepEqual([tab.sid(), tab.users(), tab.answers(), tab.draftWords()], ['L', ['còn áo không'], ['Dạ còn 12 cái.', 'Bảng tồn kho'], []]);
  const again = await tab.reload();
  assert.deepEqual([again.users(), again.answers()], [['còn áo không'], ['Dạ còn 12 cái.', 'Bảng tồn kho']]);
});
check(
  'app.js: Esc hủy toàn bộ phiên giọng',
  /ev\.code === 'Escape'[\s\S]{0,500}stopHandsFree\(\)/.test(app),
);

// 5
// thẻ V2 (chế độ, bộ não, tai, nhà cung cấp Live, nút Lưu) thay bằng thẻ Giọng nói gọn tự lưu,
// canh chi tiết ở test_voice_settings_simple.js. Ở đây chỉ giữ dây nối tới máy chủ.
check(
  'console.js: thẻ Giọng nói đọc /voice/options và tự lưu section voice',
  /fetch\(['"]\/voice\/options\?brains=0['"]/.test(consoleJs) &&
    /renderVoiceCard\(\)/.test(consoleJs) &&
    /saveSetting\(['"]voice['"], \w+\)/.test(consoleJs),
);
check('index.html: nạp voice-live.js', /voice-live\.js\?v=/.test(html));
['settings.vc_title', 'settings.vc_engine', 'settings.vc_voice', 'app.live_error'].forEach((k) =>
  check('i18n vi+en có ' + k, typeof vi[k] === 'string' && typeof en[k] === 'string'),
);

if (fails.length) {
  console.log('\nFAIL:', fails.length, fails);
  process.exitCode = 1;
} else console.log('\nOK - voice v2 dây nối');
