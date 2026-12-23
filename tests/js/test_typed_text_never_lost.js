// What the owner typed in the main chat while the server is away is either sent or back in the box. It used to be
// thrown away when they opened another chat or pressed the mic during the gap, when a sixth message was typed, and
// when a message that never got through came back to a box that already held other words.
//
// The chat pane keeps its own half in test_chat_races.js (M1, M12) and test_chat_sending.js ("3 thirty minutes",
// "3 three lines", "3 a message to give back"). This file runs the other half, the mic button of app.js, over a
// real chat pane.
//
//     node tests/js/test_typed_text_never_lost.js
const fs = require('fs');
const path = require('path');
const { openTab } = require('./chat_frame_kit.js');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const APP = fs.readFileSync(path.join(__dirname, '../../dashboard/app.js'), 'utf8');
const between = (start, end) => {
  const at = APP.indexOf(start);
  if (at < 0) throw new Error('missing in app.js: ' + start);
  return APP.slice(at, APP.indexOf(end, at) + end.length);
};

// Everything else app.js calls on the way (call bar, speaker, orb): takes any call, answers with itself.
const anything = new Proxy(function () {}, {
  get: (target, key) => (key === Symbol.toPrimitive ? () => '' : anything),
  set: () => true,
  apply: () => anything,
});

// The mic button of app.js on a chat pane; returns {tab, press, hangUpByError, calling}.
async function page() {
  let tab = null;
  let onPress = null;
  const app = {
    talkMode: false,
    callMode: 'basic',
    voiceBtn: {
      addEventListener: (type, run) => { onPress = run; },
      classList: anything,
      setAttribute() {},
    },
    chat: () => tab.app.voice,
  };
  const scope = new Proxy(app, {
    has: (target, key) => typeof key === 'string' && key !== 'source',
    get: (target, key) => (typeof key === 'symbol' || key in target ? target[key] : anything),
  });
  tab = await openTab({ hosts: { voice: { inCall: () => app.talkMode } } });
  const source =
    between('function stopHandsFree() {', '\n}\n') + between("voiceBtn.addEventListener('click', () => {", '\n});\n');
  app.stopHandsFree = new Function('scope', 'with (scope) {' + source + '; return stopHandsFree; }')(scope);
  await tab.send('chào');
  tab.server.answer(tab.sid(), 'dạ');
  await tab.tick(1000);
  return { tab, press: () => onPress(), hangUpByError: () => app.stopHandsFree(), calling: () => app.talkMode };
}

async function main() {
  let p = await page();
  p.tab.server.down();
  await p.tab.send('câu một');
  p.tab.type('đang gõ dở');
  p.press();
  await p.tab.tick(0);
  check('pressing the mic keeps the held words, before what is being typed', p.calling() && p.tab.box() === 'câu một\nđang gõ dở');
  p.tab.server.back();
  await p.tab.tick(20000);
  check('and nothing is left to be sent behind the call', p.tab.messages().length === 1);

  p = await page();
  p.press();
  p.tab.server.down();
  await p.tab.send('câu trong cuộc gọi');
  p.hangUpByError();
  await p.tab.tick(0);
  check('a call that ends by a broken mic gives back what was typed in it', !p.calling() && p.tab.box() === 'câu trong cuộc gọi');

  // Typed while the last answer still runs: it waits for the turn, and the owner hangs up first.
  p = await page();
  p.press();
  await p.tab.send('hỏi dài');
  await p.tab.send('thêm ý này');
  check('typed in a call, it waits for the answer', p.tab.box() === '' && p.tab.messages().length === 2);
  p.press();
  await p.tab.tick(0);
  check('hanging up puts it back in the box', !p.calling() && p.tab.box() === 'thêm ý này');

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
