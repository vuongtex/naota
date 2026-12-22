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
check(
  'stream: đổ qua cum.push rồi docCum, bật đồng hồ',
  /speakChunks\(voiceChunker\.push\(pkt\.content \|\| '', Date\.now\(\)\), run\);\s*\n\s*startChunkClock\(\);/.test(
    app,
  ),
);
check(
  'stream: KHÔNG còn enqueueSpeak thẳng từ khung stream',
  !/const safeChunk = \(data\.content \|\| ""\)\.replace/.test(app) &&
    !/\(pkt\.content \|\| ''\)\.replace/.test(app),
);
check(
  'response: flush phần đuôi rồi mới xét đọc cả câu (tts:false)',
  /if \(voice\.ttsEnabled && run && pkt\.tts !== false\) \{\s*speakChunks\(voiceChunker\.flush\(\), run\);[\s\S]*?if \(!run\.spoke && answerText\) \{\s*voice\.speak\(answerText\);\s*run\.spoke = true;\s*\}/.test(
    app,
  ),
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
check(
  'khung WS: voice: _tuGiong || handsFree',
  /const packet = \{\s*message: outgoing,[\s\S]{0,300}voice: fromVoice \|\| talkMode/.test(app),
);
// the context block is built by boiNguCanh (shared with a file pasted during Live); the chat turn
// passes it the same voice flag.
check(
  'khối ngữ cảnh mang voice: _tuGiong || handsFree',
  /outgoing = wrapContext\(outgoing, fromVoice \|\| talkMode\);/.test(app) &&
    /interruptedAt: cutSpeechText,\s*voice: spoken,/.test(app),
);
check(
  'Live: gõ chữ thì sendText vào phiên Live và return, không đi ws chat',
  /callMode === 'live' &&\s*!files\.length &&\s*window\.NaotaVoiceLive &&\s*window\.NaotaVoiceLive\.isOn\(\)\s*\) \{[\s\S]{0,400}window\.NaotaVoiceLive\.sendText\(note\);\s*\n\s*return;/.test(
    app,
  ),
);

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
check(
  'app.js: stream ở phiên giọng -> batTheoLoi thay vì vẽ cả câu (trừ lượt đã bị cắt lời)',
  /if \(followActive\(\) && pkt\.tts !== false && !run\.imLoa\)\s*startFollow\(run\.bubble, run\.text, null, false\);/.test(
    app,
  ),
);
check(
  'app.js: response ở phiên giọng -> batTheoLoi mang ask, vẽ đủ + chip khi đọc xong',
  /if \(followActive\(\) && run && answerText && !run\.imLoa\) \{\s*\n\s*startFollow\(msgNode, displayText, askBlock, false\);/.test(
    app,
  ) && /if \(str\.ask\) window\.NaotaAsk\.render\(str\.el, str\.ask, true\);/.test(app),
);
check(
  'app.js: ngắt lời thật -> đóng băng chỗ đã nói kèm …',
  /item\.interrupted\) \{\s*clearTimeout\(bargeTimer\);\s*bargeTimer = null;\s*endFollow\(true\);/.test(app) &&
    /takeWords\(fullText, str\.shown\)\) \+ ' …';/.test(app),
);
check(
  'app.js: Live -> batTheoLoi live, ngắt -> ketThucTheoLoi(true), turn_done -> chuaXong=false',
  /startFollow\(liveReplyBubble, liveReplyText, null, true\)/.test(app) &&
    /onInterrupted: \(\) => \{\s*endFollow\(true\);/.test(app) &&
    /followState\.chuaXong = false;/.test(app),
);
check(
  'app.js: câu tiến độ và tin nền đọc với uncounted',
  /options\.length\)\]\, \{ uncounted: true \}\)/.test(app) &&
    /voice\.enqueueSpeak\(run, \{ uncounted: true \}\)/.test(app) &&
    /voice\.enqueueSpeak\(taskCard, \{ uncounted: true \}\)/.test(app),
);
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

// 7. Tách nói khỏi làm: câu xác nhận kèm dòng "đang làm nền"
// dòng "đang làm nền" vẽ bằng chat-viec.js (có icon, chữ 16px, lưu kèm khối
// NAOTA_VIEC nên F5 vẫn còn) thay cho div chữ nghiêng .voice-nen. Chi tiết: test_the_viec_nen.js.
check(
  'app.js: response mang background -> dòng đang làm nền dưới bong bóng',
  /if \(pkt\.background\) \{/.test(app) &&
    /status: 'giao',\s*title: String\(pkt\.background\)/.test(app) &&
    /window\.NaotaViec\.ve\(msgNode, voiceJob\)/.test(app),
);
check('i18n vi/en có nhãn dòng đang làm nền', !!vi['viec.da_giao'] && !!en['viec.da_giao']);
check('style.css: có .viec-giao', /\.msg-naota \.viec-giao \{/.test(css));

// 4
check(
  'channel_context.py giải thích kênh=giọng: trả lời như người đang nói, không dàn trang',
  /kênh=giọng/.test(ctxPy) && /no headings, no tables, no bullets/.test(ctxPy),
);

if (fails.length) {
  console.log('\nFAIL:', fails.length, fails);
  process.exit(1);
}
console.log('\nOK - voice-v3-mot-luong');
