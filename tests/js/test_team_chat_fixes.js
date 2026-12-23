// Four fixes carried over from the main chat into the Team chat:
//  (a) revealing the next answer does not drag a reader who scrolled up in the history back down;
//  (b) uploads show progress and explain a failure (test_upload_wiring.js);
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
  const start = teamsJs.indexOf('\tfunction ' + name + '(');
  return teamsJs.slice(start, teamsJs.indexOf('\n\t}\n', start) + 4);
}

// ---------- (a) reveal without yanking the reader ----------
const revealSource = teamsFunction('nextRevealStep');
check(
  '(a) nextReveal checks whether the reader is at the end (chat-scroll.js) before revealing',
  /var isAtEnd = !state\.scroll \|\| state\.scroll\.stuck\(\);/.test(revealSource) &&
    revealSource.indexOf('var isAtEnd') < revealSource.indexOf('runReveal(msgList)'),
);
check(
  '(a) and scrolls only in that case',
  /if \(isAtEnd\) scrollToLatest\(false\);/.test(revealSource) &&
    !/msgList\.scrollTop = msgList\.scrollHeight;/.test(revealSource),
);

// ---------- (b) uploads: see test_upload_wiring.js ----------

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
  /state\.uncard = CARD_UI\.onSend\(node, function \(textVal, button\) \{\s*sendReplyFromCard\(button, textVal\);\s*\}\);/.test(
    teamsJs,
  ) &&
    /if \(state\.uncard\) \{\s*state\.uncard\(\);\s*state\.uncard = null;\s*\}/.test(teamsJs) &&
    /text: quotes \? quotes\.ghep\(targetEl\.quote, textVal\) : textVal,\s*mentions: targetEl\.key \? \[targetEl\.key\] : \[\]/.test(
      teamsJs,
    ),
);
check(
  '(c) the Team click handler leaves card buttons to chat-card.js (their data-reply is words, not an id)',
  /if \(tm\.classList && tm\.classList\.contains\('nt-card-btn'\)\) return;/.test(teamsJs),
);
check(
  '(c) hidden blocks never appear in a preview or a quote',
  teams.plainPreview('Chọn một:\n\n<!-- NAOTA_CARD: {"type":"buttons"} -->', 160) === 'Chọn một:',
);

// ---------- (d) phone keyboard ----------
check(
  '(d) keyboard up: the Team composer drops the safe-area padding',
  /body\.kb-open \.doi-composer \{ padding-bottom: 8px; \}/.test(consoleCss),
);

if (failures) {
  console.log('\nFAIL - test_team_chat_fixes: ' + failures);
  process.exit(1);
}
console.log('\nOK - test_team_chat_fixes');
