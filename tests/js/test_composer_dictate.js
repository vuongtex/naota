/*
 * The dictate button in the main chat composer: it records, the words go into the box, and
 * nothing is ever sent on its own.
 *
 *     node tests/js/test_composer_dictate.js
 */
const fs = require('fs');
const path = require('path');
const { khoiTheoId } = require('./_khoi_html');
const ROOT = path.join(__dirname, '../..');
const readDashboard = (rel) => fs.readFileSync(path.join(ROOT, 'dashboard', rel), 'utf8');
const html = readDashboard('index.html');
const css = readDashboard('style.css');
const vi = JSON.parse(readDashboard('i18n/vi.json'));
const en = JSON.parse(readDashboard('i18n/en.json'));

const failedNames = [];
function check(name, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${name}`);
  if (!passed) failedNames.push(name);
}

const last = (list) => list[list.length - 1];

// ---------- markup, CSS and i18n ----------

const DICTATION_BAR_IDS = ['docThanh', 'dictCancel', 'docSong2', 'docGio', 'dictStop', 'docBan'];
const DICTATE_KEYS = [
  'bar.mic',
  'dict.btn',
  'dict.stop',
  'dict.cancel',
  'dict.busy',
  'dict.in_call',
  'dict.unsupported',
  'dict.denied',
  'dict.failed',
];

function checkMarkup() {
  const voiceCard = khoiTheoId(html, 'hudVoice');
  const row = voiceCard.slice(voiceCard.indexOf('id="hopcHang"'));
  const at = (id) => row.indexOf(`id="${id}"`);
  check(
    'the row has the dictate mic right before the voice chat button, both before send',
    at('dictBtn') !== -1 && at('dictBtn') < at('voiceBtn') && at('voiceBtn') < at('sendBtn'),
  );
  check(
    'the dictation bar has cancel, meter, timer and stop, and sits before send',
    DICTATION_BAR_IDS.every((id) => at(id) !== -1) && at('docThanh') < at('sendBtn'),
  );
  const voiceButton = (row.match(/<button[^>]*id="voiceBtn"[\s\S]*?<\/button>/) || [''])[0];
  check(
    'the voice chat button now draws a sound wave, not a mic',
    /M2 10v3M6 6v11M10 3v18/.test(voiceButton) && !/a3 3 0 0 0-3 3v8/.test(voiceButton),
  );
  const engineAt = html.indexOf('/static/dictate.js');
  check(
    'composer-dictate.js loads after dictate.js',
    engineAt !== -1 && engineAt < html.indexOf('/static/composer-dictate.js'),
  );
  check(
    'CSS: while dictating the bar shows and +, the row under the card and both voice buttons hide',
    /\.man-giong\.dictating \.doc-thanh \{ display: flex; \}/.test(css) &&
      /\.man-giong\.dictating \.hopc-cong2, \.man-giong\.dictating \.hopc-under,\s*\.man-giong\.dictating \.doc-nut, \.man-giong\.dictating #voiceBtn \{ display: none; \}/.test(
        css,
      ),
  );
  // The card is one row; while recording, the text fills the first line and the bar the second.
  check(
    'CSS: while dictating the text and the dictation bar each take a whole line',
    css.includes('.man-giong.dictating > .giong2-o { grid-column: 1 / -1; }') &&
      css.includes('.man-giong.dictating .hopc-phai { grid-column: 1 / -1; grid-row: 3; }'),
  );
  for (const key of DICTATE_KEYS) check(`key ${key} in vi and en`, !!(vi[key] && en[key]));
  check(
    'the voice chat tooltip says it is a live conversation',
    /Đàm thoại/.test(vi['bar.mic']) && /Voice chat/.test(en['bar.mic']),
  );
}

// Which buttons show when (voice chat becomes send, Stop becomes send) is held by
// test_chat_sending.js, "6 which buttons" and "6 the buttons follow the box". Dictation adds its CSS.
function checkButtons() {
  check(
    'dictating while Naota works: Stop steps aside for send',
    /\.man-giong\.dictating #stopBtn \{ display: none !important; \}/.test(css),
  );
  check(
    'CSS: send stays while dictating, voice chat wears the filled circle',
    /\.man-giong\.dictating #sendBtn \{ display: flex !important; \}/.test(css) &&
      /#voiceBtn:not\(\.trong-goi\):not\(\.na-handsfree\) \{ background: var\(--accent-solid\)/.test(
        css,
      ),
  );
}

// ---------- pure helpers of composer-dictate.js ----------

function checkPureHelpers() {
  const Composer = require(path.join(ROOT, 'dashboard/composer-dictate.js'));
  const timerCases = [
    [0, '0:00'],
    [9.7, '0:09'],
    [75, '1:15'],
    [-3, '0:00'],
  ];
  check(
    'timer reads m:ss',
    timerCases.every(([seconds, shown]) => Composer.fmtTime(seconds) === shown),
  );
  const silence = new Uint8Array(512).fill(128);
  const loud = new Uint8Array(512).map((_, i) => (i % 2 ? 228 : 28));
  const loudLevel = Composer.levelOf(loud);
  check(
    'meter: silence is flat, loud speech fills the bar',
    Composer.levelOf(silence) === 0 && loudLevel > 0.8 && loudLevel <= 1,
  );
  check('recording stops by itself after 5 minutes', Composer.MAX_SECONDS === 300);
}

// ---------- the dictate.js engine against a fake Web Speech ----------

const runs = [];
const finishSoon = (run) => Promise.resolve().then(() => run.onend && run.onend());
const speechEvent = (text, isFinal) => ({
  resultIndex: 0,
  results: [Object.assign([{ transcript: text }], { isFinal })],
});

class FakeSpeechRecognition {
  constructor() {
    runs.push(this);
    this.stopped = false;
  }
  start() {}
  stop() {
    this.stopped = true;
    finishSoon(this);
  }
  abort() {
    this.aborted = true;
    finishSoon(this);
  }
  say(text, isFinal) {
    this.onresult(speechEvent(text, !!isFinal));
  }
}
global.window = { SpeechRecognition: FakeSpeechRecognition };
global.fetch = () => Promise.resolve({ json: () => Promise.resolve({ kind: '' }) });
const Dictate = require(path.join(ROOT, 'dashboard/dictate.js'));
const nextTick = () => new Promise((resolve) => setTimeout(resolve, 0));

// A run the browser ends by itself restarts and keeps the words; stop then finishes.
async function checkBrowserEndedRun() {
  const texts = [];
  const states = [];
  const dictation = Dictate.create({
    onText: (text) => texts.push(text),
    onState: (state) => states.push(state),
  });
  dictation.start();
  await nextTick();
  check('start listens', last(states) === 'listening' && runs.length === 1);
  runs[0].say('xin chào', true);
  // Chrome ends the run after a silence; the owner has not pressed stop.
  runs[0].onend();
  check(
    'a run ended by the browser restarts while still recording',
    runs.length === 2 && dictation.active(),
  );
  runs[1].say('Naota', false);
  check('the new run keeps the words heard before', last(texts) === 'xin chào Naota');
  dictation.stop();
  await nextTick();
  check(
    'stop ends with idle and no further run',
    last(states) === 'idle' && runs.length === 2 && !dictation.active(),
  );
}

// Cancel throws the recording away: idle at once and no text afterwards.
async function checkCancel() {
  const texts = [];
  const states = [];
  const dictation = Dictate.create({
    onText: (text) => texts.push(text),
    onState: (state) => states.push(state),
  });
  dictation.start();
  await nextTick();
  const run = last(runs);
  run.say('bỏ đi', false);
  dictation.cancel();
  await nextTick();
  if (run.onresult) run.onresult(speechEvent('muộn', true));
  check('cancel reports idle and aborts the run', last(states) === 'idle' && run.aborted === true);
  check('no text arrives after cancel', texts.join('|') === 'bỏ đi');
  check('cancel does not start another run', last(runs) === run);
}

// Cancel straight after stop, while the last result is still pending, still drops it.
async function checkCancelAfterStop() {
  const states = [];
  const dictation = Dictate.create({ onState: (state) => states.push(state) });
  dictation.start();
  await nextTick();
  const run = last(runs);
  // The browser has not delivered onend yet.
  run.stop = function () {
    this.stopped = true;
  };
  dictation.stop();
  dictation.cancel();
  await nextTick();
  check(
    'cancel after stop, before the browser ends the run, still settles idle',
    last(states) === 'idle' && run.aborted === true,
  );
  // The teams composer relies on this API staying the same.
  check(
    'create still returns start, stop, active (teams composer)',
    ['start', 'stop', 'active', 'cancel', 'busy'].every(
      (key) => typeof dictation[key] === 'function',
    ),
  );
}

checkMarkup();
checkButtons();
checkPureHelpers();

(async () => {
  await checkBrowserEndedRun();
  await checkCancel();
  await checkCancelAfterStop();

  if (failedNames.length) {
    console.log('\nFAIL - test_composer_dictate: ' + failedNames.length);
    process.exit(1);
  }
  console.log('\nOK - test_composer_dictate: all pass');
})();
