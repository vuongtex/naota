// What the owner typed in the main chat (dashboard/app.js) while the server is away is either sent or back in the
// box. It used to be thrown away when they opened another chat or pressed the mic during the gap, when a sixth
// message was typed, and when a message that never got through came back to a box that already held other words.
//
//     node tests/js/test_typed_text_never_lost.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const APP = fs.readFileSync(path.join(__dirname, '../../dashboard/app.js'), 'utf8');
const take = (name) => {
  const at = APP.indexOf('\nfunction ' + name + '(') + 1;
  return at ? APP.slice(at, APP.indexOf('\n}', at) + 2) : '';
};

function page() {
  const nothing = () => {};
  const box = {
    chatInput: { value: '', style: {}, scrollHeight: 20 },
    chatArea: { innerHTML: '' },
    offlineQueue: [],
    offlineQueueTimer: null,
    offlineTimer: null,
    reportingDrop: false,
    fillerQueue: [],
    fillerOpts: null,
    fillerTimer: null,
    queuedFiller: null,
    queuedFiles: [],
    unackedList: [],
    adaptivePending: new Map(),
    adaptUi: { cancel: nothing },
    listenGate: { stop: nothing },
    wakeVoice: { cancelListening: nothing },
    voiceBtn: { classList: { remove: nothing } },
    turnTaker: { micOff: () => [] },
    voice: { cancelListening: nothing, stopSpeaking: nothing },
    Icons: { warn: (x) => x },
    window: { t: (k) => k },
    notes: [],
    flashNote: (x) => box.notes.push(x),
    talkMode: false,
    callMode: 'basic',
    sendGeneration: 0,
    activeSid: 'A',
    turns: {},
    chatLog: [],
    turnCounter: 0,
    stopTimer: null,
    chatSocket: { readyState: 1 },
    WebSocket: { OPEN: 1 },
    setTimeout: () => 1,
    clearTimeout: nothing,
    RECONNECT_WAIT_MS: 25000,
    PENDING_TTL_MS: 30 * 60 * 1000,
    RESEND_LIMIT: 3,
    ACK_TIMEOUT_MS: 15000,
    Date,
    Math,
    String,
    Number,
    painted: [],
    sentAgain: [],
  };
  for (const name of [
    'showActivity',
    'clearActivity',
    'refreshVoiceFocus',
    'stopLive',
    'applyActions',
    'removeOlderPrompt',
    'saveSession',
    'announceSessions',
    'syncBusyUi',
    'forgetSessionIfChanged',
    'hideSuggest',
    'redrawSuggest',
    'persistUnacked',
    'markSessionRunning',
  ])
    box[name] = nothing;
  box.appendUserMessage = (text) => box.painted.push(text);
  box.transmitUnacked = (entry) => box.sentAgain.push(entry.msg);
  box.normalizeNumberText = box.chuNguoiGo = (x) => x;
  vm.createContext(box);
  for (const name of [
    'putBackInBox',
    'giveBackHeld',
    'holdWhileOffline',
    'returnOffline',
    'dropOldSessionWork',
    'stopHandsFree',
    'clearChatView',
    'resendPending',
    'paintUnacked',
    'unackedLate',
  ])
    vm.runInContext(take(name), box);
  return box;
}

let p = page();
p.chatInput.value = 'Đơn của chị Lan giao thứ mấy?';
p.holdWhileOffline(p.chatInput.value);
check('a message typed while offline is held', p.offlineQueue.length === 1 && p.chatInput.value === '');
p.clearChatView();
check(
  'opening another chat during the gap gives the words back',
  p.chatInput.value === 'Đơn của chị Lan giao thứ mấy?',
);
check('and nothing is left to be sent into the wrong chat', p.offlineQueue.length === 0);

p = page();
p.holdWhileOffline('câu một');
p.chatInput.value = 'đang gõ dở';
p.stopHandsFree();
check('pressing the mic keeps them too, before what is being typed', p.chatInput.value === 'câu một\nđang gõ dở');

p = page();
p.talkMode = true;
p.holdWhileOffline('câu trong cuộc gọi');
p.dropOldSessionWork();
check('switching chats during a call keeps them', p.chatInput.value === 'câu trong cuộc gọi');

p = page();
for (let i = 1; i <= 7; i++) p.holdWhileOffline('tin ' + i);
p.returnOffline();
check(
  'seven messages typed in one outage all come back, in order',
  p.chatInput.value === [1, 2, 3, 4, 5, 6, 7].map((i) => 'tin ' + i).join('\n'),
);

const pending = (over) => Object.assign({ id: 'x', sid: 'A', msg: 'tin cũ', payload: {}, at: Date.now(), tries: 0 }, over);
p = page();
p.chatInput.value = 'chữ mới';
p.unackedList = [pending({ tries: 3 })];
p.resendPending();
check(
  'a message the server never took comes back even when the box is not empty',
  p.chatInput.value === 'tin cũ\nchữ mới' && p.notes.join() === 'app.ws_tin_loi',
);
p = page();
p.chatInput.value = 'chữ mới';
p.unackedList = [pending({ at: Date.now() - 31 * 60 * 1000 })];
p.resendPending();
check('so does one that waited too long', p.chatInput.value === 'tin cũ\nchữ mới');

p = page();
p.unackedList = [pending({ sid: 'B', tries: 3 })];
p.resendPending();
check('for another chat it is neither sent again nor dropped', !p.sentAgain.length && p.unackedList.length === 1);
check('and the box of this chat stays as it is', p.chatInput.value === '');
p.unackedList[0].sentAt = Date.now() - 60 * 1000;
check('waiting there it does not make a good connection look dead', !p.unackedLate());
p.activeSid = 'B';
p.paintUnacked('B', []);
check(
  'it is back in the box when that chat is opened',
  p.chatInput.value === 'tin cũ' && !p.painted.length && !p.unackedList.length,
);

p = page();
p.unackedList = [pending({})];
p.resendPending();
check('a fresh one is simply sent again', p.sentAgain.join() === 'tin cũ' && p.chatInput.value === '');

console.log(fails ? fails + ' FAIL' : 'ALL OK');
process.exit(fails ? 1 : 0);
