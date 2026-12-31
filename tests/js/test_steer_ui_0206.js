// send more while Naota is working. Typed text during a running turn goes to the server as action "steer"
// (no more silent return), the send button comes back next to Stop when there is text, and the message's status line
// follows steer_ack / steer_read / steer_turn.
const fs = require('fs');
const path = require('path');
const R = path.join(__dirname, '../..');
const app = fs.readFileSync(path.join(R, 'dashboard/app.js'), 'utf8');
const vi = JSON.parse(fs.readFileSync(path.join(R, 'dashboard/i18n/vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(R, 'dashboard/i18n/en.json'), 'utf8'));

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}

check(
  'typed text during a turn is sent as an add-on, not dropped',
  /if \(!\(fromVoice \|\| talkMode\)\) \{\s*const hasGoal = [^\n]*\n\s*if \(sendAddon\(note, files, hasGoal\)/.test(
    app,
  ) && !/if \(!\(fromVoice \|\| talkMode\)\) return;/.test(app),
);
// 2026-11-16: a running /goal round is no longer stopped by typed text; the text joins the goal.
check(
  'typed text during a /goal round joins the goal, no stop',
  /window\.NaotaLenh\.gopBoSung\(chatId, note\)/.test(app) &&
    !/dangCoMucTieu\(\) && !\(fromVoice \|\| talkMode\)\) \{\s*chatInput\.value = '';\s*chatInput\.style\.height = 'auto';\s*stopTurn\(\)/.test(
      app,
    ),
);
check(
  'steer_read tells the goal its round read the message',
  /window\.NaotaLenh\.boSungDaDoc\(pkt\.session_id\)/.test(app) &&
    /pkt\.mode === 'goal'\s*\? 'app\.steer_goal'/.test(app),
);
const g = app.slice(
  app.indexOf('function sendAddon(note, files, goalInfo) {'),
  app.indexOf('function addonStatus(pkt) {'),
);
check(
  'sendAddon sends action steer with the chat id',
  /action: 'steer',\s*session_id: chatId,\s*message: message,\s*client_id: clientId,\s*goal: !!goalInfo,/.test(g),
);
check(
  'the message shows at once with a status line, input cleared',
  /appendUserMessage\(note, fileAtts\)/.test(g) &&
    /lai-ghi/.test(g) &&
    /chatInput\.value = '';/.test(g),
);
check('files attached go along as their paths', /'\\uD83D\\uDCCE ' \+ item\.path/.test(g));
check(
  'the send button comes back next to Stop when there is text',
  // outside a turn send shows only with text (voice chat sits there otherwise); tested in test_composer_dictate.js.
  /sendBtn\.style\.display = \(busyNow \? canAddon : hasContent\) \? 'flex' : 'none';/.test(app) &&
    /if \(isBusyTurn\) syncBusyUi\(\);/.test(app),
);
check(
  'not in a voice call (that has its own queue)',
  /isBusyTurn &&\s*!handsFreeActive\(\)/.test(app),
);
check(
  'status frames handled and never revive a turn',
  /pkt\.type === 'steer_ack' \|\|\s*pkt\.type === 'steer_read' \|\|\s*pkt\.type === 'steer_turn' \|\|\s*pkt\.type === 'steer_dropped'/.test(
    app,
  ) && !/TURN_FRAMES = \[[^\]]*steer/.test(app),
);
// Stop ended the turn a message waited for (server steer_dropped): its line stops saying it runs next, found by steer id
// or, for a message queued without one, by the client_id it was sent with.
const tb = app.slice(
  app.indexOf('function addonStatus(pkt) {'),
  app.indexOf('function placeTurnLast(run) {'),
);
check(
  'steer_dropped relabels the message by steer id and by client id',
  /pkt\.type === 'steer_dropped'\s*\? 'app\.steer_dropped'/.test(tb) &&
    /addonStatusEls\['s' \+ sessId\], labelKey/.test(tb) &&
    /\(pkt\.client_ids \|\| \[\]\)\.forEach\(\(each\) => saveLabel\(addonStatusEls\[each\], labelKey\)\)/.test(tb),
);
// The X and "Send now" beside a message no turn has read yet: run the real functions on a tiny DOM.
const el = (tag) => ({
  tag, kids: [], className: '', _text: '', disabled: false,
  get textContent() { return this._text; },
  set textContent(v) { this._text = v; this.kids = []; },
  setAttribute() {}, append(...k) { this.kids.push(...k); },
  querySelectorAll() { return this.kids; }, querySelector() { const s = this; const k = s.kids[0]; return k && { remove() { s.kids.shift(); } }; },
  remove() { this.gone = true; },
});
const api = new Function('window', 'document', 'ic', 'chatSocket', 'WebSocket', 'chatLog', 'saveSession', 'turns',
  app.slice(app.indexOf('const addonStatusEls = {}'), app.indexOf('// `goal`: a /goal is running')) +
  app.slice(app.indexOf('// "Gửi ngay" and the X beside'), app.indexOf('// A message sent while Naota is working got read')) +
  '; return { addonStatus, addonStatusEls, addonWaiting };');
const sent = [], log = [], goalCalls = [], turnsOf = { s: { text: 'x' } };
const ui = api(
  { t: (k) => k, NaotaLenh: { dropGoalNote: (s, t) => goalCalls.push(['drop', t]), ngatDeDoc: () => goalCalls.push(['cut']), boSungDaDoc() {} } },
  { createElement: el }, () => '<svg>', { readyState: 1, send: (x) => sent.push(JSON.parse(x)) }, { OPEN: 1 }, log, () => {}, turnsOf);
function waiting(ref, goal, id, mode) {
  const line = el('div'), bubble = el('div');
  ui.addonStatusEls[ref] = line;
  ui.addonWaiting[ref] = { chatId: 's', steerId: 0, message: ref, note: ref, goal, elem: bubble };
  log.push({ role: 'user', text: ref });
  ui.addonStatus({ type: 'steer_ack', client_id: ref, steer_id: id, mode });
  return { line, bubble };
}
const w1 = waiting('m1', false, 7, 'live');
check('an unread message has Send now and X', w1.line.kids.length === 2 && w1.line.kids[0].textContent === 'app.steer_now');
w1.line.kids[1].onclick();
check('X asks the server by id', sent[0].action === 'steer_recall' && sent[0].steer_id === 7 && sent[0].client_id === 'm1');
ui.addonStatus({ type: 'steer_recalled', client_id: 'm1', ok: true });
check('taken back: the bubble and its local copy go', w1.bubble.gone && !log.some((m) => m.text === 'm1'));
const w2 = waiting('m2', false, 8, 'after');
ui.addonStatus({ type: 'steer_recalled', client_id: 'm2', ok: false });
check('too late: says so, message stays', w2.line.textContent === 'app.steer_late' && !w2.bubble.gone && !w2.line.kids.length);
const w3 = waiting('m3', false, 9, 'live');
ui.addonStatus({ type: 'steer_read', session_id: 's', ids: [9] });
check('read: both buttons go', w3.line.textContent === 'app.steer_read' && !w3.line.kids.length);
const w4 = waiting('m4', false, 0, 'after');
ui.addonStatus({ type: 'steer_cut', client_id: 'm4', ok: false, why: 'busy' });
check('a run that cannot be cut says so and keeps the X', w4.line.textContent === 'app.steer_nocut' && w4.line.kids.length === 1);
const w5 = waiting('m5', true, 10, 'live');
ui.addonStatus({ type: 'steer_cut', client_id: 'm5', ok: true });
check('Send now during a goal: the goal goes on with it', goalCalls.some((c) => c[0] === 'cut') && turnsOf.s.cut === true);
waiting('m6', true, 11, 'live');
ui.addonStatus({ type: 'steer_recalled', client_id: 'm6', ok: true });
check('X during a goal: the goal forgets it too', goalCalls.some((c) => c[0] === 'drop' && c[1] === 'm6'));

const keys = [
  'app.steer_send',
  'app.steer_sent',
  'app.steer_live',
  'app.steer_after',
  'app.steer_goal',
  'app.steer_read',
  'app.steer_turn',
  'app.steer_dropped',
  'app.steer_now',
  'app.steer_now_tip',
  'app.steer_recall',
  'app.steer_late',
  'app.steer_cut',
  'app.steer_nocut',
];
check(
  'strings in both languages',
  keys.every((k) => vi[k] && en[k]),
);
check(
  'no long dashes in the new strings',
  keys.every((k) => !/[–—]/.test(vi[k] + en[k])),
);

if (fails) {
  console.log(`\n${fails} FAILED`);
  process.exit(1);
}
console.log('\nPASS');
