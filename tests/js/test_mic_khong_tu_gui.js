/* The mic must never turn room noise into a message from the user on its own.

       node tests/js/test_mic_khong_tu_gui.js

   The incident: a sentence the owner never typed showed up in chat, reading like misheard song
   lyrics, in the right-hand bubble (a USER message). The question that came with it was "can
   Naota type into the chat by itself?".

   What the code says: the server cannot write a "user" message; everything background work
   pushes back is "assistant". User messages come only from the dashboard, and besides the three
   manual paths (Enter, send button, retry) there is ONE automatic path: the voice layer hands
   it to the chat pane (chat().send) as soon as it has heard something, with no confirmation. So a mic that opens
   by accident means a ghost message.

   Two accidental ways to open the mic were closed, and this file keeps them closed:
     - A race in stopListening: press and release Space very fast and onstart has not fired yet,
       isListening is still false, the stop is lost, the mic stays open, onend restarts it, and
       1.5 s of silence after any sound sends a message.
     - A barge-in monitor that lived as long as the page: micStream was never closed, so each time
       Naota spoke aloud the interrupt detector ran and a loud enough noise opened the mic. */
const fs = require('fs');
const { mainFamilySource } = require('./_main_source');
const path = require('path');
const { assert, test, openVoiceTab } = require('./voice_app_kit.js');

const REPO = path.join(__dirname, '..', '..');
const readRepoFile = (relative) => fs.readFileSync(path.join(REPO, relative), 'utf8');
const voiceSource = readRepoFile('dashboard/voice.js');
const appSource = readRepoFile('dashboard/app.js');
const indexHtml = readRepoFile('dashboard/index.html');
const serverSource = mainFamilySource();

const failed = [];
function check(label, passed, detail) {
  const suffix = passed || detail === undefined ? '' : '  [' + detail + ']';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failed.push(label);
}

const countMatches = (text, pattern) => (text.match(pattern) || []).length;

// Section 1: a stop that arrives before the session has finished opening.
// The runtime side (opening state, deferred stop) is exercised in test_voice_capture_lifecycle.js;
// here each source pattern is checked on its own.
const startRacePatterns = [
  [
    'startListening đánh dấu _starting trước khi gọi recognition.start()',
    /this\._starting = true;\s*\n\s*this\.recognition\.start\(\);/,
  ],
  [
    'stopListening ghi nợ khi phiên đang mở dở',
    /if \(this\._starting\) this\._stopPending = true;/,
  ],
  [
    'onstart trả nợ: abort ngay, không báo onStart',
    /if \(this\._stopPending\) \{[\s\S]{0,400}this\.userStopped = true;[\s\S]{0,200}abort\(\)[\s\S]{0,60}return;/,
  ],
  [
    'start() ném InvalidStateError thì GIỮ cờ _starting (phiên cũ vẫn sắp mở)',
    /if \(!e \|\| e\.name !== 'InvalidStateError'\) this\._starting = false;/,
  ],
  ['onstart hạ cờ _starting', /_onRecognizerStart\(\) \{\s*\n\s*this\._starting = false;/],
  ['onend hạ cờ _starting', /_onRecognizerEnd\(\) \{\s*\n\s*this\._starting = false;/],
  ['onerror hạ cờ _starting', /_onRecognizerError\(event\) \{\s*\n\s*this\._starting = false;/],
];
for (const [label, pattern] of startRacePatterns) check(label, pattern.test(voiceSource));

// Section 2: barge-in listens only while the user is actually in a voice conversation.
// An earlier version reasoned that _resumeAfterTTS is set only inside _muteRecognition, which
// requires isListening, so the flag meant "talking by voice". That was wrong and the test froze
// the mistake: in hands-free mode the silence timer closes the mic before the reply is read
// aloud, so isListening is already false, _muteRecognition bails out and the flag never turns on.
// Interrupting therefore never worked once (tried for real). The right gate is `handsFree`,
// kept in sync by app.js. The intent stands: with hands-free off Naota reads silently and must not
// listen in and turn the TV into a message.
check(
  '_startBargeMonitor thoát sớm khi KHÔNG trong cuộc nói chuyện bằng giọng',
  /_startBargeMonitor\(\) \{[\s\S]{0,1800}if \(!this\._resumeAfterTTS && !this\.handsFree\) return;/.test(
    voiceSource,
  ),
);
check(
  'app.js đồng bộ handsFree sang voice.js (và tắt ngay khi mic hỏng)',
  /voice\.handsFree = talkMode && callMode !== 'live';/.test(appSource) &&
    /function stopHandsFree\(\) \{[\s\S]{0,700}voice\.handsFree = false;/.test(appSource),
);
// Aborting speech playback while opening or listening is covered by test_voice_capture_lifecycle.js.

// Section 3 (canary): the mic is still a send-without-asking path, so the guards above matter.
// Hands-free and hold-Space both need instant sending, so this stays; the check documents that
// removing a guard from sections 1-2 brings the ghost messages straight back.
// Run for real: app.js on the chat pane (voice_app_kit.js).
const said = (tab) => tab.messages().map((m) => m.message.split('\n\n').pop());
test('câu nghe xong được gửi thẳng, không qua bước xác nhận, và chỉ một lần', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  tab.ear.hear('còn áo');
  await tab.tick(3000);
  assert.deepEqual(said(tab), [], 'words still being heard are not a message');
  tab.ear.heard('còn áo không');
  await tab.tick(3000);
  assert.deepEqual([said(tab), tab.users(), tab.draftWords()], [['còn áo không'], ['còn áo không'], []]);
});
test('tiếng ồn, câu rỗng, "khoan đã" và "dừng lại" không thành tin', async () => {
  const tab = await openVoiceTab();
  await tab.call();
  for (const words of ['', ' ', '...', 'khoan đã', 'dừng lại']) await tab.speak(words);
  await tab.tick(3000);
  assert.deepEqual([said(tab), tab.users()], [[], []]);
});
test('cuộc gọi Live hết lượt: câu nói dở đi qua đường Cơ bản đúng một lần, cuộc gọi vẫn còn', async () => {
  const tab = await openVoiceTab({ mode: 'live' });
  await tab.call();
  tab.live.hooks.onReady({ session_id: 'L' });
  tab.win.fetch = () => Promise.resolve({ json: async () => ({}) });
  tab.live.start = async (hooks) => { hooks.onError('hết lượt', 'quota'); return false; };
  await tab.app2.startLive('câu nói dở');
  await tab.tick(5000);
  assert.deepEqual([tab.app2.calling, said(tab), tab.users()], [true, ['câu nói dở'], ['câu nói dở']]);
});

// Every place in app.js that sends into the chat, and why none is a new automatic path:
//   - a sentence heard to its end (above);
//   - the adaptive pace of a call, off in this version;
//   - when ChatGPT Live runs out of quota, the half-said sentence goes the Basic way (above);
//   - Listen pressed on a scheduled-call card: a tap of the owner (test_incoming_call_0203.js).
// The chat pane itself only defers what the owner already sent: files still going up
// (test_chat_races.js M16), a list of commands being read again and a turn that is stopping
// (test_chat_sending.js), a line that is down (test_chat_races.js M1).
const sendCallSites = countMatches(appSource, /\bchat\(\)\.send\(/g);
check('phần thoại có đúng 4 chỗ gửi tin', sendCallSites === 4, sendCallSites);

// Section 4: the server never types for the user; background results are Naota's messages.
check(
  'push_to_chat ghi vai assistant, không bao giờ là user',
  /def push_to_chat[\s\S]{0,1900}append_message\(target, "assistant", body, \*\*extra\)/.test(
    serverSource,
  ),
);

// Places in main.py that write a "user" message. Calls through a worker thread,
// `asyncio.to_thread(store.append_message, sid, "user", ...)`, are the same write and count too.
// The list, and why none of them is the mic typing on its own:
//   - the dashboard WebSocket;
//   - an incoming Telegram/Zalo message (its own session per chat_id);
//   - two inside `/ws/voice-live` (Voice V2): text typed into the Live session, and the provider's
//     final transcript of what the user SAID, which is their own voice;
//   - approving a workflow step (wf_resume);
//   - the follow-up turn after background work (_start_followup_turn), tagged
//     "[Việc chạy nền đã xong]" so a reopened chat shows why Naota kept talking;
//   - a message typed while a turn runs (action "steer", steer_inbox.py), written on arrival so
//     history keeps its order;
//   - the same from a chat channel, written when the running turn reads it (steer_inbox sink in
//     _tg_answer);
//   - a message with files typed during a Live call (the "ask" frame in voice_live_ws);
//   - a Naota Gate note (main._gate_luu_luot, chat_bridge.ghi_chep) where ChatGPT or Claude record
//     what the owner said in that outside chat; it carries the Gate block naming its source, no
//     engine runs on it, and only an outside AI the owner connected and allowed can write it.
// If this count goes up, a new source of user messages exists: find where it comes from before
// touching the test.
const USER_WRITE = /append_message(?:\(|, )[^)]*"user"/g;
const userWrites = countMatches(serverSource, USER_WRITE);
check(
  'chỉ 10 chỗ ghi vai user (web + bot + 3 Live + duyệt quy trình + nối tiếp việc nền + gửi thêm lúc đang chạy, web và kênh + ghi chép Naota Gate)',
  userWrites === 10,
  userWrites,
);
check(
  'chỗ thứ sáu nằm TRONG _start_followup_turn',
  /async def _start_followup_turn[\s\S]{0,1600}store\.append_message\(conv_sid, "user", text\)/.test(
    serverSource,
  ),
);
const workflowApproval = serverSource.slice(
  serverSource.indexOf('if action == "wf_resume":'),
  serverSource.indexOf('if action == "resume_now":'),
);
check(
  'đường ghi thứ năm chỉ thuộc thao tác duyệt quy trình',
  countMatches(workflowApproval, USER_WRITE) === 1 &&
    workflowApproval.includes('store.append_message(chat_sid, "user", approval)'),
);
const liveHandler = (serverSource.match(/async def voice_live_ws\([\s\S]*?\n@app\./) || [''])[0];
check(
  'ba chỗ nằm TRONG voice_live_ws (gõ chữ, câu đã nói, tin có file)',
  countMatches(liveHandler, USER_WRITE) === 3,
);

// Section 5: the page must load the new voice.js, not a cached one.
function cacheVersion(fileName) {
  const pattern = new RegExp('/' + fileName.replace(/\./g, '\\.') + '\\?v=(\\d+)');
  return Number((indexHtml.match(pattern) || [])[1] || 0);
}
check('voice.js đã bump ?v= (>= 16)', cacheVersion('voice.js') >= 16, cacheVersion('voice.js'));

console.log();

if (failed.length) {
  console.log('THAT BAI ' + failed.length + ': ' + failed.join(', '));
  process.exitCode = 1;
} else console.log('OK - test_mic_khong_tu_gui: tat ca pass');
