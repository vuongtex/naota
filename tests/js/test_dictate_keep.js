/*
 * What was said is never lost: early stop, network gone, server failing, long speech, chat left.
 *
 *   node tests/js/test_dictate_keep.js
 *
 * dictate.js runs against a fake mic, recorder and recognizer; dictate-keep.js holds the audio of a
 * sentence the server could not hear and puts the words in the box later. (The IndexedDB side, a
 * reload in the middle of a sentence, needs a real browser; node has none, so memory is used here.)
 */
const path = require('path');
const DASH = path.join(__dirname, '../../dashboard');

const failed = [];
function check(name, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${name}`);
  if (!passed) failed.push(name);
}

// Timers run at once except where a case needs real ones; waits in the code are long.
const realSetTimeout = global.setTimeout;
const FAST = 0;
const timers = [];
global.setTimeout = (fn, ms, ...args) => {
  // Long guards (recorder, upload, polish, retry rounds) are kept aside for runTimers().
  if (ms >= 1400) {
    timers.push({ fn, ms });
    return timers.length;
  }
  return realSetTimeout(fn, FAST, ...args);
};
const flush = async (rounds = 40) => {
  for (let i = 0; i < rounds; i++) await new Promise((resolve) => realSetTimeout(resolve, 0));
};
async function runTimers(ms) {
  timers.splice(0).forEach((timer) => (timer.ms === ms ? timer.fn() : null));
  await flush();
}

const PHONE = { userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)', platform: 'iPhone', maxTouchPoints: 5 };
const COMPUTER = { userAgent: 'Mozilla/5.0 (Windows NT 10.0) Chrome/130', platform: 'Win32', maxTouchPoints: 0 };
let online = true;
function useDevice(device) {
  const track = { readyState: 'live', stop() {} };
  const value = {
    ...device,
    get onLine() {
      return online;
    },
    mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [track] }) },
  };
  Object.defineProperty(globalThis, 'navigator', { value, configurable: true, writable: true });
}

let recorder = null;
class FakeRecorder {
  constructor() {
    this.state = 'inactive';
    this.mimeType = 'audio/webm';
    recorder = this;
  }
  start(slice) {
    this.slice = slice;
    this.state = 'recording';
  }
  second() {
    this.ondataavailable({ data: new Blob([new Uint8Array(4000)]) });
  }
  requestData() {}
  stop() {
    this.state = 'inactive';
    if (this.neverStops) return;
    Promise.resolve().then(() => {
      if (!this.slice) this.second(); // without a time slice everything comes at the end
      if (this.onstop) this.onstop();
    });
  }
}
let recognizer = null;
class FakeRecognition {
  constructor() {
    recognizer = this;
  }
  start() {}
  stop() {
    Promise.resolve().then(() => this.onend && this.onend());
  }
  abort() {}
  say(words) {
    this.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: words }], { isFinal: true })] });
  }
}

global.document = {
  hidden: false,
  documentElement: { getAttribute: () => 'vi' },
  addEventListener() {},
  removeEventListener() {},
};
global.MediaRecorder = FakeRecorder;
global.window = { SpeechRecognition: FakeRecognition };
let sttAnswers = [];
let sttCalls = 0;
global.fetch = (url, init) => {
  const reply = (body) => Promise.resolve({ json: () => Promise.resolve(body) });
  if (String(url).includes('/stt/fix')) {
    return online ? reply({ ok: true, text: JSON.parse(init.body).text }) : Promise.reject(new Error('offline'));
  }
  if (String(url).includes('/voice/ear')) return reply({ kind: 'upload' });
  sttCalls++;
  const answer = sttAnswers.length > 1 ? sttAnswers.shift() : sttAnswers[0];
  if (!online || answer === 'dead') return Promise.reject(new Error('offline'));
  if (answer === '502') {
    return Promise.resolve({ status: 502, json: () => Promise.reject(new Error('not JSON')) });
  }
  return reply(typeof answer === 'string' ? { ok: true, text: answer } : answer);
};

const Keep = require(path.join(DASH, 'dictate-keep.js'));
const Dictate = require(path.join(DASH, 'dictate.js'));

// One text box as a page would hold it.
const box = { value: '', onScreen: true };
Keep.register('chat', (text, shown) => {
  if (!box.onScreen) return false;
  box.value = Keep.mergeInto(box.value, text, shown);
  return true;
});

async function record(device, answers, options = {}) {
  useDevice(device);
  online = true;
  sttAnswers = answers;
  sttCalls = 0;
  box.value = '';
  box.onScreen = true;
  timers.length = 0;
  await Dictate.warm();
  const seen = { errors: [], states: [], text: '' };
  seen.session = Dictate.create({
    keep: 'chat',
    onText: (text) => {
      seen.text = text;
      box.value = text;
    },
    onState: (state) => seen.states.push(state),
    onError: (code, detail) => seen.errors.push(code + (detail && detail.kept ? ':kept' : '')),
    ...options,
  });
  seen.session.start();
  await flush();
  return seen;
}
const idle = (seen) => seen.states[seen.states.length - 1] === 'idle';

(async () => {
  // Server trouble that passes: asked again, the owner never notices.
  let run = await record(PHONE, ['502', 'xin chào']);
  recorder.second();
  run.session.stop();
  await flush();
  check('phone: a failed answer is asked again and the words arrive', run.text === 'xin chào' && !run.errors.length);

  // Network gone while speaking: the audio stays, the words come when it returns.
  run = await record(PHONE, ['ngày mai họp lúc chín giờ']);
  recorder.second();
  online = false;
  run.session.stop();
  await flush();
  check('phone offline: says it failed, not that nothing was heard', run.errors.join() === 'failed:kept' && idle(run));
  check('phone offline: no words are invented', box.value === '');
  await runTimers(5000);
  check('phone still offline: still kept', box.value === '');
  box.value = 'Nhớ:';
  online = true;
  await Keep.retry();
  await flush();
  check('back online: the words join what was typed', box.value === 'Nhớ: ngày mai họp lúc chín giờ');
  const before = sttCalls;
  await Keep.retry();
  check('a sentence handed over is not sent again', sttCalls === before);

  // The server is down for long; the box is on another page when it comes back.
  run = await record(PHONE, ['502']);
  recorder.second();
  run.session.stop();
  await flush();
  box.onScreen = false;
  sttAnswers = ['gọi cho khách'];
  await Keep.retry();
  await flush();
  check('box not on screen: the words wait', box.value === '');
  box.onScreen = true;
  Keep.offer();
  check('box on screen again: the words are there', box.value === 'gọi cho khách');

  // Computer: the browser recognizer dies with the network, half the sentence is on screen.
  run = await record(COMPUTER, ['một hai ba bốn năm']);
  recorder.second();
  recognizer.say('một hai');
  recognizer.onerror({ error: 'network' });
  recognizer.onend();
  online = false;
  recorder.second();
  run.session.stop();
  await flush();
  check('computer: the half heard live stays in the box', box.value === 'một hai' && run.errors.join() === 'failed:kept');
  online = true;
  await Keep.retry();
  await flush();
  check('computer: the whole sentence replaces that half', box.value === 'một hai ba bốn năm');

  // Computer: the browser heard everything, the server fails. The words are used at once.
  run = await record(COMPUTER, ['502']);
  recorder.second();
  recognizer.say('đủ cả câu');
  run.session.stop();
  await flush();
  check('computer: the browser words stand in for a failed server', box.value === 'đủ cả câu' && !run.errors.length);

  // Two pieces, the second fails: half a sentence must not pass for the whole.
  run = await record(PHONE, ['nửa đầu', 'dead']);
  recorder.second();
  const heard = await Dictate.hearAll([new Blob([new Uint8Array(3000)]), new Blob([new Uint8Array(3000)])], {});
  check('a failed piece is reported, not dropped', heard.text === 'nửa đầu' && heard.again === true);
  run.session.cancel();
  await flush();

  // A phone that never says the recorder stopped: every second is already here.
  run = await record(PHONE, ['nói dài']);
  check('the recorder gives its audio every second', recorder.slice === 1000);
  recorder.neverStops = true;
  recorder.second();
  run.session.stop();
  await runTimers(1500);
  check('no stop event: the audio is still heard', run.text === 'nói dài');

  // X means X.
  run = await record(PHONE, ['bỏ đi']);
  recorder.second();
  online = false;
  run.session.cancel();
  online = true;
  await Keep.retry();
  await flush();
  check('X: nothing is kept', box.value === '' && sttCalls === 0);

  // Silence is still silence.
  run = await record(PHONE, [{ ok: false, ly_do: 'khong_nghe_ro' }]);
  recorder.second();
  run.session.stop();
  await flush();
  check('silence: "nothing heard", asked once, not kept', run.errors.join() === 'nothing' && sttCalls === 1);

  // Finished words of a chat that was left.
  box.value = 'tôi muốn';
  Keep.put('chat', 'Tôi muốn đặt hàng.', 'tôi muốn');
  check('words of a left chat replace their live draft', box.value === 'Tôi muốn đặt hàng.');

  console.log(failed.length ? `\n${failed.length} failed` : '\nall ok');
  process.exit(failed.length ? 1 : 0);
})();
