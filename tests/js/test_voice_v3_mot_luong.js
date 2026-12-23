/* Voice V3 - nói chuyện mượt, chữ và giọng một luồng (dây nối giữa các module).

       node tests/js/test_voice_v3_mot_luong.js

   Hai cách đợt này có thể hỏng mà không ai hay: chunker không được nối vào khung stream thì bộ não
   chính vẫn đọc từng mẩu rời như trước, chẳng có lỗi nào; gõ chữ lúc rảnh tay mà thiếu cờ voice thì
   "một luồng" chỉ tồn tại trên giấy. Những điểm được giữ:
     1. index.html nạp voice-chunker.js trước app.js; mọi khung stream của app.js đều đi qua chunker,
        flush khi có response, reset khi turn_done và lúc gửi tin mới; stream không gọi thẳng enqueueSpeak nữa.
     2. Đồng hồ gom cụm: tick kèm cờ "loa đang im", câu báo tiến độ chỉ khi rảnh tay; runActions có
        speak_filler; i18n có app.voice_filler cho cả hai thứ tiếng, các câu ngăn bằng |.
     3. Gõ chữ khi rảnh tay: khung WS mang voice: _tuGiong || handsFree; khối ngữ cảnh có voice; khi đang
        Live thì gửi vào phiên Live qua sendText chứ không mở lượt chat mới.
     4. channel_context.py chỉ cho bộ não chính biết khoá kênh=giọng.
     5. Chữ chạy theo tiếng đọc: voice.js đếm số từ đã đọc ra, voice-live.js đo phát được tới đâu, app.js
        chỉ vẽ phần đã đọc, bị ngắt thì dừng lại kèm …, đọc hết mới vẽ đủ markdown. */
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');
const app = read('dashboard/app.js'),
  html = read('dashboard/index.html');
const vi = JSON.parse(read('dashboard/i18n/vi.json')),
  en = JSON.parse(read('dashboard/i18n/en.json'));
const ctxPy = read('server/channel_context.py');

let fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

// 1
const iChunk = html.indexOf('/static/voice-chunker.js'),
  iApp = html.indexOf('/static/app.js');
check('index.html nạp voice-chunker.js trước app.js', iChunk > 0 && iApp > iChunk);
check(
  'app.js dựng chunker từ NaotaVoiceChunker',
  /const voiceChunker = new window\.NaotaVoiceChunker\.Chunker\(\);/.test(app),
);
// From here on the real app.js runs on the real chat pane (voice_app_kit.js): one word lasts 200 ms.
const eq = assert.deepEqual;
async function asked(words, o) {
  const tab = await openVoiceTab(o);
  await tab.call();
  await tab.speak(words);
  return { tab, sid: tab.sid(), server: tab.server };
}
const last = (list) => list[list.length - 1];

test('chữ đổ về được đọc từng cụm trọn ý ngay khi còn đang viết, phần đuôi đọc nốt khi xong, mỗi chữ đúng một lần', async () => {
  const { tab, sid, server } = await asked('kể đi');
  const text = 'Tuần này shop bán được mười hai áo thun. Áo đen bán chạy nhất. Còn lại ba cái cỡ L';
  for (const word of text.match(/\S+\s*/g)) { server.say(sid, word); await tab.tick(20); }
  assert.ok(tab.mouth.said.length >= 1, 'it reads before the answer is complete');
  assert.ok(tab.mouth.said[0].split(' ').length >= 3, 'not one fragment at a time');
  server.answer(sid, text);
  await tab.tick(20000);
  eq(tab.mouth.said.map((s) => s.trim()).join(' '), text);
});
test('đang viết mà ngừng lâu, loa im: cụm dở được đọc luôn, không chờ hết lượt', async () => {
  const { tab, sid, server } = await asked('kể đi');
  server.say(sid, 'Để em xem lại sổ hôm nay');
  await tab.tick(5000);
  eq([tab.mouth.said.length, tab.app.voice.running()], [1, true]);
});
check(
  'stream: KHÔNG còn enqueueSpeak thẳng từ khung stream',
  !/const safeChunk = \(data\.content \|\| ""\)\.replace/.test(app) &&
    !/\(pkt\.content \|\| ''\)\.replace/.test(app),
);
check('turn_done: reset chunker', /applyActions\(turnTaker\.turnDone\(\)\);\s*voiceChunker\.reset\(\);/.test(app));
check('gửi tin mới: reset chunker', /voice\.stopSpeaking\(\);\s*\n\s*voiceChunker\.reset\(\);/.test(app));
check(
  'docCum đánh dấu t.spoke và turn.noteSpoke',
  /if \(run\) run\.spoke = true;\s*\n\s*turnTaker\.noteSpoke\(\);/.test(app),
);

// 2
check(
  "đồng hồ: tick kèm 'loa đang im' = !voice.isSpeaking()",
  /voiceChunker\.tick\(Date\.now\(\), !voice\.isSpeaking\(\)\)/.test(app),
);
check(
  'câu tiến độ chỉ khi rảnh tay (handsFree)',
  /if \(talkMode\) applyActions\(turnTaker\.fillerCheck\(Date\.now\(\)\)\);/.test(app),
);
check(
  'runActions có speak_filler -> noiTienDo',
  /case 'speak_filler':\s*speakProgress\(\);\s*break;/.test(app),
);
check(
  'noiTienDo đọc app.voice_filler, tách bằng |',
  /window\.t\('app\.voice_filler'\)[\s\S]{0,60}split\('\|'\)/.test(app),
);
check(
  'i18n vi/en có app.voice_filler với từ 2 câu trở lên',
  String(vi['app.voice_filler'] || '').split('|').length >= 2 &&
    String(en['app.voice_filler'] || '').split('|').length >= 2,
);
check(
  'i18n: câu tiến độ không có em dash',
  !/—/.test(vi['app.voice_filler'] + en['app.voice_filler']),
);

// 3
test('gõ chữ trong cuộc gọi: tin vẫn mang kênh=giọng và cờ voice, để câu trả lời ngắn như nói', async () => {
  const { tab, sid, server } = await asked('mở đầu');
  server.answer(sid, 'dạ');
  await tab.tick(3000);
  await tab.send('gõ thêm');
  const sent = tab.messages().pop();
  eq([sent.message, sent.voice, sent.voice_input], ['[NGỮ CẢNH GIAO DIỆN: kênh=giọng]\n\ngõ thêm', true, false]);
});
test('cuộc gọi Live: chữ gõ đi vào phiên Live, kèm file thì nhờ Live hỏi, không mở lượt chat riêng', async () => {
  const tab = await openVoiceTab({ mode: 'live' });
  await tab.call();
  tab.live.hooks.onReady({ session_id: 'L' });
  await tab.send('còn hàng không');
  tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/a.md', name: 'a.md' });
  await tab.send('xem file này');
  const [text, words, names] = tab.live.asked[0];
  eq([tab.live.typed, words, names, tab.messages().length, tab.users().length], [['còn hàng không'], 'xem file này', ['a.md'], 0, 2]);
  assert.ok(text.includes('D:/nao/a.md') && text.endsWith('xem file này'));
});

// 5. Chữ hiện THEO LỜI ĐỌC (karaoke)
const voiceJs = read('dashboard/voice.js'),
  liveJs = read('dashboard/voice-live.js'),
  css = read('dashboard/style.css');
check(
  'voice.js: đếm từ đã ra tiếng (spokenWords / resetSpokenWords / demTu)',
  /resetSpokenWords\(\) \{\s*this\._wordsDone = 0;\s*\}/.test(voiceJs) &&
    /spokenWords\(\) \{/.test(voiceJs) &&
    /static demTu\(s\)/.test(voiceJs),
);
check(
  'voice.js: khúc đọc xong cộng từ, cả đường máy tính lẫn iOS lẫn giọng trình duyệt',
  (voiceJs.match(/this\._wordsDone \+= NaotaVoice\.demTu\(/g) || []).length >= 3,
);
check(
  'voice.js: enqueueSpeak(opts.uncounted) không tính vào số từ',
  /if \(opts\.uncounted\) this\._uncounted\.push\(clean\);/.test(voiceJs) &&
    /this\._countThis = skipAt < 0;/.test(voiceJs),
);
// (giữa hai dòng này còn một dòng áp âm lượng cho phép nhá tiếng, xem test_ngat_loi_nha_tieng.js)
check(
  'voice.js: iOS cũng ghi _chunkIndex (spokenWords cần)',
  /this\.currentAudio = player;[\s\S]{0,120}this\._chunkIndex = i;/.test(voiceJs),
);
check(
  'voice-live.js: progress() + resetProgress(), schedMs cộng theo từng khối, xả thì về 0',
  /progress: playbackProgress,\s*resetProgress: restartProgress/.test(liveJs) &&
    /scheduledMs \+= chunkBuffer\.duration \* 1000;/.test(liveJs) &&
    /utteranceStart = 0;\s*\n\s*scheduledMs = 0;/.test(liveJs),
);
test('trong cuộc gọi chữ hiện theo tiếng đọc, đọc hết mới vẽ đủ chữ đậm và nút chọn', async () => {
  const { tab, sid, server } = await asked('hỏi');
  const ask = '<!-- NAOTA_ASK: {"question":"Kỳ nào?"} -->';
  const text = `Tuần này bán **mười** áo. Tháng này bán bốn mươi áo. ${ask}`;
  server.say(sid, 'Tuần này bán **mười** áo. ');
  await tab.tick(300);
  eq(tab.bubbles(), ['Tuần này bán **mười** áo.']);
  server.say(sid, `Tháng này bán bốn mươi áo. ${ask}`);
  server.answer(sid, text);
  await tab.tick(100);
  eq(tab.bubbles(), ['Tuần này bán **mười** áo.'], 'words not read yet stay hidden');
  eq(tab.voiceLog.filter((x) => x[0] === 'ask'), []);
  await tab.tick(1000);
  assert.ok(last(tab.bubbles()).includes('Tháng này'));
  await tab.tick(5000);
  assert.ok(tab.all('.msg-naota')[0].querySelector('.bubble').innerHTML.includes('bán <b>mười</b> áo.'));
  eq(tab.voiceLog.filter((x) => x[0] === 'ask'), [['ask', 'Kỳ nào?', true]]);
});
test('ngoài cuộc gọi chữ hiện ngay, không đọc', async () => {
  const tab = await openVoiceTab();
  await tab.send('hỏi');
  tab.server.say(tab.sid(), 'Tuần này bán **mười** áo. ');
  await tab.tick(300);
  eq([last(tab.bubbles()).trim(), tab.mouth.said], ['Tuần này bán mười áo.', []]);
});
test('bị cắt lời giữa chừng: phần còn lại của lượt vẫn hiện, chỉ không đọc; tin sau mang chỗ bị cắt và được đọc lại', async () => {
  const { tab, sid, server } = await asked('hỏi');
  server.say(sid, 'Một hai ba bốn năm. ');
  await tab.tick(300);
  tab.ear.hooks.onBargeStart();
  assert.equal(tab.mouth.isPaused(), true, 'it only pauses until words are heard');
  await tab.speak('còn áo đen thì sao');
  eq([tab.mouth.stops, tab.messages().length], [1, 1]);
  server.say(sid, 'Sáu bảy tám chín mười. ');
  await tab.tick(2000);
  eq([last(tab.bubbles()).trim(), tab.mouth.said.length], ['Một hai ba bốn năm. Sáu bảy tám chín mười.', 1]);
  server.answer(sid, 'Một hai ba bốn năm. Sáu bảy tám chín mười. ');
  await tab.tick(100);
  assert.ok(tab.messages().pop().message.includes('ngắt_lời="Một hai ba bốn năm.'));
  server.say(sid, 'Áo đen còn ba cái. ');
  await tab.tick(300);
  eq(last(tab.mouth.said), 'Áo đen còn ba cái.');
});
test('tưởng bị cắt lời mà không ai nói gì: hai giây sau đọc tiếp', async () => {
  const { tab, sid, server } = await asked('hỏi');
  server.say(sid, 'Một hai ba bốn năm. ');
  await tab.tick(300);
  tab.ear.hooks.onBargeStart();
  await tab.tick(1900);
  assert.equal(tab.mouth.isPaused(), true);
  await tab.tick(200);
  eq([tab.mouth.isSpeaking(), tab.mouth.stops], [true, 0]);
});
test('mất mạng một nhịp lúc đang đọc: nối lại vẫn thấy chữ đã đọc, không thành bong bóng rỗng', async () => {
  const { tab, sid, server } = await asked('hỏi');
  server.say(sid, 'Một hai ba bốn năm. ');
  await tab.tick(300);
  server.cut();
  await tab.tick(3000);
  eq([tab.app.voice.running(), last(tab.bubbles()).trim()], [true, 'Một hai ba bốn năm.']);
});
check(
  'app.js: ngắt lời thật -> đóng băng chỗ đã nói kèm …',
  /item\.interrupted\) \{\s*clearTimeout\(bargeTimer\);\s*bargeTimer = null;\s*endFollow\(true\);/.test(app) &&
    /takeWords\(fullText, str\.shown\)\) \+ ' …';/.test(app),
);
async function liveAnswer() {
  const tab = await openVoiceTab({ mode: 'live' });
  await tab.call();
  const { live } = tab;
  live.hooks.onReady({ session_id: 'L' });
  live.hooks.onTranscript('assistant', 'Dạ em **nghe** đây ạ thưa anh', false);
  live.talking = true;
  live.played = { played: 500, total: 1000 };
  await tab.tick(200);
  return { tab, live };
}
test('cuộc gọi Live: chữ theo phần đã phát, xong lượt mà loa còn nói thì chưa vẽ hết', async () => {
  const { tab, live } = await liveAnswer();
  eq(tab.bubbles(), ['Dạ em **nghe** đây']);
  live.hooks.onTurnDone();
  await tab.tick(200);
  eq(tab.bubbles(), ['Dạ em **nghe** đây']);
  live.talking = false;
  await tab.tick(200);
  eq(tab.bubbles(), ['Dạ em nghe đây ạ thưa anh']);
  eq([tab.answers().length, tab.act('.msg-naota', 'copy') && tab.called('copy').pop()[1]], [1, 'Dạ em **nghe** đây ạ thưa anh']);
});
test('cuộc gọi Live bị cắt lời: bong bóng dừng ở chỗ đã nói, kèm …', async () => {
  const { tab, live } = await liveAnswer();
  live.hooks.onInterrupted();
  await tab.tick(200);
  eq(tab.bubbles(), ['Dạ em **nghe** đây …']);
});
test('cắt lời hoặc cúp máy khi Live đã soạn xong nhưng loa còn nói: cũng dừng ở chỗ đã nói, tin lưu đủ chữ', async () => {
  for (const end of ['cut', 'hang']) {
    const { tab, live } = await liveAnswer();
    if (end === 'cut') { live.hooks.onTurnDone(); live.hooks.onInterrupted(); } else await tab.hang();
    live.talking = false;
    await tab.tick(200);
    eq(JSON.parse(tab.storage.getItem('naota.session.v1')).convo.map((r) => r.text), ['Dạ em **nghe** đây ạ thưa anh']);
    eq(tab.bubbles(), ['Dạ em **nghe** đây …'], end);
  }
});
test('rời khung chat giữa câu Live rồi quay lại: không còn bong bóng rỗng', async () => {
  const { tab, live } = await liveAnswer();
  tab.server.seed('B', 2);
  tab.server.add('L', 'assistant', 'Dạ em **nghe** đây ạ thưa anh');
  await tab.win.NaotaSessions.open('B');
  live.hooks.onTurnDone();
  live.talking = false;
  await tab.tick(200);
  await tab.win.NaotaSessions.open('L');
  await tab.tick(200);
  eq([tab.app2.calling, tab.bubbles()], [true, ['Dạ em nghe đây ạ thưa anh']]);
});
test('câu tiến độ và tin nền được đọc nhưng không tính vào số chữ của câu trả lời', async () => {
  const { tab, sid, server } = await asked('hỏi');
  server.all({ type: 'tool_call', session_id: sid, tool: 'x' });
  server.say(sid, 'Áo ');
  await tab.tick(1500);
  const read = tab.mouth.said.length;
  tab.mouth.enqueueSpeak('chờ em chút nhé anh', { uncounted: true });
  await tab.tick(300);
  assert.ok(tab.mouth.said.length > read);
  assert.ok(tab.mouth.visibleWords() <= 1);
  server.answer(sid, 'Áo ');
  await tab.tick(3000);
  tab.mouth.resetSpokenWords();
  server.all({ type: 'push', session_id: sid, content: 'Đã đăng bài xong', message_id: 90 });
  await tab.tick(100);
  eq([last(tab.mouth.said), tab.mouth.visibleWords()], ['Đã đăng bài xong', 0]);
});
test('làm lâu mà loa im: nói một câu tiến độ, đúng một lần mỗi lượt', async () => {
  const { tab, sid, server } = await asked('hỏi');
  tab.win.t = (key) => (key === 'app.voice_filler' ? 'để em xem' : key);
  server.say(sid, ' ');
  await tab.tick(9000);
  eq(tab.mouth.said, ['để em xem']);
});
check(
  'app.js: lượt mới reset số từ và vẽ đủ bong bóng cũ',
  /endFollow\(false\);[^\n]*\n\s*voice\.resetSpokenWords\(\);/.test(app),
);
check(
  'app.js: vòng vẽ orb gọi nhipTheoLoi',
  /if \(followState && stopBtnStamp % 3 === 0\) followTick\(\);/.test(app),
);
check('style.css: có .theo-loi3-cho', /\.theo-loi3-cho \{/.test(css));

// 6. Chữ đang nghe hiện trong khung chat (bong bóng nháp), không đè lên khối não
check(
  'app.js: có nhapGiong dựng bong bóng nháp tin-nguoi2 trong cột chat',
  /function nhapGiong\(txt\)/.test(app) && /className = 'msg tin-nguoi2 tin-nhap-giong'/.test(app),
);
check(
  'app.js: không còn ghi chữ tạm lên #voiceInterim ngoài nhapGiong',
  (app.match(/voiceInterim\.textContent = /g) || []).length === 1,
);
// Callback behavior is covered by test_voice_focus_app and test_voice_capture_lifecycle.
check(
  'app.js: gửi tin thì gỡ bong bóng nháp trước',
  /voice\.resetSpokenWords\(\);[^\n]*\n\s*nhapGiong\(''\);/.test(app),
);
check('style.css: có .tin-nhap-giong', /\.tin-nhap-giong \.bubble \{/.test(css));

// 7. Dòng "đang làm nền" dưới câu xác nhận: test_chat_turns.js, 'a job handed over'.
check('i18n vi/en có nhãn dòng đang làm nền', !!vi['viec.da_giao'] && !!en['viec.da_giao']);
check('style.css: có .viec-giao', /\.msg-naota \.viec-giao \{/.test(css));

// 4
check(
  'channel_context.py giải thích kênh=giọng: trả lời như người đang nói, không dàn trang',
  /kênh=giọng/.test(ctxPy) && /no headings, no tables, no bullets/.test(ctxPy),
);

if (fails.length) {
  console.log('\nFAIL:', fails.length, fails);
  process.exitCode = 1;
} else console.log('\nOK - voice-v3-mot-luong');
