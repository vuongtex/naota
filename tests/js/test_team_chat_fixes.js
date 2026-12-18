// Four fixes carried over from the main chat into the Team chat:
//  (a) revealing the next answer does not drag a reader who scrolled up in the history back down;
//  (b) uploads reuse the main chat's progress and stall watch (chat-upload.js), retry, and explain a
//      failure, so the composer can never stay blocked;
//  (c) NAOTA_CARD buttons in the Team chat reply inside the team (the chat-card.js onSend registry),
//      not in the hidden main chat;
//  (d) with the phone keyboard up, the composer drops its safe-area gap (body.kb-open).
//
//     node tests/js/test_team_chat_fixes.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { napTruoc } = require('./_thu_tu_nap'); // load-order helper that understands lazy groups

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (...parts) => fs.readFileSync(path.join(dashboardDir, ...parts), 'utf8');
const teams = require(path.join(dashboardDir, 'teams.js'));
const teamsJs = readDashboard('teams.js');
const chatCardJs = readDashboard('chat-card.js');
const consoleCss = readDashboard('console.css');
const indexHtml = readDashboard('index.html');
const viDictionary = JSON.parse(readDashboard('i18n', 'vi.json'));

let failures = 0;
function check(label, passed, detail) {
  const note = !passed && detail ? '  ' + detail : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failures++;
}

// Source of one two-space-indented function in teams.js.
function teamsFunction(name) {
  const start = teamsJs.indexOf('  function ' + name + '(');
  return teamsJs.slice(start, teamsJs.indexOf('\n  }\n', start) + 4);
}

// ---------- (a) reveal without yanking the reader ----------
const revealSource = teamsFunction('nextReveal');
check(
  '(a) nextReveal checks whether the reader is at the end (chat-scroll.js) before revealing',
  /var atEnd = !S\.scroll \|\| S\.scroll\.stuck\(\);/.test(revealSource) &&
    revealSource.indexOf('var atEnd') < revealSource.indexOf('applyReveal(msgs)'),
);
check(
  '(a) and scrolls only in that case',
  /if \(atEnd\) toLatest\(false\);/.test(revealSource) &&
    !/msgs\.scrollTop = msgs\.scrollHeight;/.test(revealSource),
);

// ---------- (b) uploads ----------
const uploadSource = teamsFunction('upload');
check(
  '(b) Team uploads go through the shared NaotaUpload.send (progress + stall watch)',
  /U\.send\(fd, function \(loaded, total\)/.test(uploadSource),
);
check(
  "(b) a stall or a dropped connection is retried; the server's silence is not",
  /\(kind === "stall" \|\| kind === "net"\) && tries < U\.RETRIES/.test(uploadSource),
);
check(
  '(b) progress updates the chip in place (no composer redraw stealing input focus)',
  /drawAttStatus\(a\);/.test(uploadSource) && !/drawComposer\(\)/.test(uploadSource),
);
const messageFor = (kind, extra) =>
  teams.uploadError(Object.assign(new Error(kind), { kind }, extra || {}));
check(
  '(b) failure wording: stall, server silence, browser error, network',
  messageFor('stall') === viDictionary['app.att_stalled'] &&
    messageFor('server') === viDictionary['app.att_server_slow'] &&
    messageFor('client', { detail: 'boom' }) ===
      viDictionary['app.att_client_err'].replace('{msg}', 'boom') &&
    messageFor('net') === viDictionary['teams.err_network'],
);
check(
  '(b) a failed chip keeps its File and offers Retry',
  /file: f \};/.test(teamsJs) &&
    /data-att-retry="' \+ i \+ '"/.test(teamsJs) &&
    /if \(ra && ra\.file && !ra\.busy\) \{ startUpload\(ra\); drawComposer\(\); \}/.test(teamsJs),
);
check(
  '(b) Send with a failed file says so instead of silently dropping it',
  /if \(S\.atts\.some\(function \(a\) \{ return a\.err; \}\)\) \{ setNote\(tw\("app\.att_failed_send"\)\); return; \}/.test(
    teamsJs,
  ),
);
check(
  '(b) chat-upload.js loads before app.js and teams.js',
  napTruoc('chat-upload.js', ['app.js', 'teams.js'], indexHtml),
);

// ---------- (c) card buttons, through chat-card.js on a fake document ----------
// A press inside a registered root goes to that root's sender; anything else goes to the main chat.
const clickHandlers = [];
const mainChatSends = [];
const cardSandbox = vm.createContext({
  window: { NaotaSend: (text) => mainChatSends.push(text) },
  document: {
    addEventListener: (type, handler) => {
      if (type === 'click') clickHandlers.push(handler);
    },
  },
});
vm.runInContext(chatCardJs, cardSandbox);
const naotaCard = cardSandbox.window.NaotaCard;

function cardButton(reply, where) {
  const button = {
    _in: where,
    disabled: false,
    parentNode: { querySelectorAll: () => [] },
    classList: { add() {} },
    getAttribute: (name) => (name === 'data-reply' ? reply : null),
    closest: (selector) => (selector === '.nt-card-btn' ? button : null),
  };
  return button;
}
function press(button) {
  for (const handler of clickHandlers) handler({ target: button, preventDefault() {} });
}

const teamRoot = { contains: (node) => node._in === 'team' };
const teamReplies = [];
const unregister = naotaCard.onSend(teamRoot, (text) => teamReplies.push(text));
press(cardButton('Làm tiếp đi', 'team'));
press(cardButton('Main chat answer', 'main'));
check(
  '(c) a card button on the Team page replies in the team',
  teamReplies.join('|') === 'Làm tiếp đi',
  teamReplies.join('|'),
);
check(
  '(c) a card button elsewhere still replies in the main chat',
  mainChatSends.join('|') === 'Main chat answer',
  mainChatSends.join('|'),
);
unregister();
press(cardButton('After leave', 'team'));
check(
  '(c) leaving the page drops the registration',
  mainChatSends.join('|') === 'Main chat answer|After leave',
);
check(
  '(c) Team registers its root, unregisters on leave, and sends the press as a reply quoting that message',
  /S\.uncard = JC\.onSend\(el, function \(text, btn\) \{ sendCardReply\(btn, text\); \}\);/.test(
    teamsJs,
  ) &&
    /if \(S\.uncard\) \{ S\.uncard\(\); S\.uncard = null; \}/.test(teamsJs) &&
    /text: Q \? Q\.ghep\(target\.quote, text\) : text, mentions: target\.key \? \[target\.key\] : \[\]/.test(
      teamsJs,
    ),
);
check(
  '(c) the Team click handler leaves card buttons to chat-card.js (their data-reply is words, not an id)',
  /if \(t\.classList && t\.classList\.contains\("nt-card-btn"\)\) return;/.test(teamsJs),
);
check(
  '(c) hidden blocks never appear in a preview or a quote',
  teams.plainPreview('Chọn một:\n\n<!-- NAOTA_CARD: {"type":"buttons"} -->', 160) === 'Chọn một:',
);

// ---------- (d) phone keyboard ----------
check(
  '(d) keyboard up: the Team composer drops the safe-area padding',
  /body\.kb-open \.tm-composer \{ padding-bottom: 8px; \}/.test(consoleCss),
);

if (failures) {
  console.log('\nFAIL - test_team_chat_fixes: ' + failures);
  process.exit(1);
}
console.log('\nOK - test_team_chat_fixes');
