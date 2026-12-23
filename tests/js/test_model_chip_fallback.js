// The composer's model chip shows the model REALLY answering. Antigravity ran out of quota, the
// chat moved to ChatGPT then Claude Code, and the chip still said "Gemini 3.8 Flash" with a green dot.
//
//     node tests/js/test_model_chip_fallback.js
//
// Checks the route helpers of model-picker.js by running them, and the wiring in chat-wiring.js, style.css and the i18n files.
'use strict';
const fs = require('fs');
const path = require('path');
const { assert, test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const D = path.join(__dirname, '..', '..', 'dashboard');
const mp = fs.readFileSync(path.join(D, 'model-picker.js'), 'utf8');
const css = fs.readFileSync(path.join(D, 'style.css'), 'utf8');
const vi = JSON.parse(fs.readFileSync(path.join(D, 'i18n', 'vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(D, 'i18n', 'en.json'), 'utf8'));
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (cond || !extra ? '' : '  ' + extra));
  if (!cond) fails++;
}

// ---- run the helpers between FALLBACK_BEGIN and FALLBACK_END with a small fake page ----
const block = /\/\/ FALLBACK_BEGIN\n([\s\S]*?)\/\/ FALLBACK_END/.exec(mp);
check('the route helpers are marked out', !!block);
const timers = [];
const window = { t: (k, v) => k + (v ? JSON.stringify(v) : '') };
const sandbox = new Function(
  'window',
  'setTimeout',
  'clearTimeout',
  'defaultModelText',
  'reloadRoute',
  'drawChips',
  'let liveRoute = null; let routeRecheck = null; const routeSeen = {};\n' +
    (block ? block[1] : '') +
    '\nreturn { setRoute: applyRoute, routeLine: routeNotice, routeTags: providerRouteTags, fallbackTitle: fallbackTooltip, why: fallbackWhy, hhmm: resetClock, get route() { return liveRoute; }, get timer() { return routeRecheck; } };',
);
const H = sandbox(
  window,
  (f, ms) => {
    timers.push(ms);
    return timers.length;
  },
  () => {},
  (pid) => 'default of ' + pid,
  async () => {},
  () => {},
);

const fb = {
  provider: 'anthropic-cli',
  model: '',
  name: 'Claude Code',
  fallback: true,
  reason: 'quota',
  until: Date.now() / 1000 + 3600,
  selected_provider: 'antigravity-cli',
  selected_model: 'gemini-3.8-flash',
  selected_name: 'Antigravity',
  limited: { 'antigravity-cli': Date.now() / 1000 + 3600, 'openai-oauth': Date.now() / 1000 + 600 },
  content: 'Antigravity hết lượt → đang dùng Claude Code.',
};
const ok = {
  provider: 'antigravity-cli',
  model: 'gemini-3.8-flash',
  name: 'Antigravity',
  fallback: false,
  selected_provider: 'antigravity-cli',
  selected_model: 'gemini-3.8-flash',
  limited: {},
};

check(
  'first turn on a fallback card: one line saying who ran out and who answers',
  H.routeLine('s1', fb) === fb.content,
);
check('next turn on the same fallback card: no line again', H.routeLine('s1', fb) === '');
check(
  'a turn on ANOTHER fallback card: a new line',
  H.routeLine('s1', Object.assign({}, fb, { provider: 'groq', content: 'x → Groq' })) ===
    'x → Groq',
);
check(
  'back on the chosen card: one line saying so',
  /^mpick\.route_back/.test(H.routeLine('s1', ok)),
);
check('still on the chosen card: no line', H.routeLine('s1', ok) === '');
check(
  'a turn already rerouted mid-way: no second line (run_turn wrote it)',
  H.routeLine('s2', Object.assign({}, fb, { rerouted: true })) === '',
);
check('a chat that never left its card: no line', H.routeLine('s3', ok) === '');

H.setRoute(fb);
check(
  'a resting card: the route is read again about when its quota is due back',
  timers.length === 1 && timers[0] > 3600 * 1000 && timers[0] < 3600 * 1000 + 10000,
  String(timers),
);
H.setRoute(ok);
check('on the chosen card: no timer', timers.length === 1 && H.timer === null);
H.setRoute(fb);
const tags =
  H.routeTags('antigravity-cli') +
  '|' +
  H.routeTags('anthropic-cli') +
  '|' +
  H.routeTags('openai-oauth') +
  '|' +
  H.routeTags('groq');
const parts = tags.split('|');
check(
  'picker: the chosen card that ran out wears an Out of quota tag',
  /is-limited/.test(parts[0]) && !/is-running/.test(parts[0]),
);
check(
  'picker: the fallback card answering wears a Running tag',
  /is-running/.test(parts[1]) && !/is-limited/.test(parts[1]),
);
check('picker: another resting card is tagged too', /is-limited/.test(parts[2]));
check('picker: a card with nothing to say has no tag', parts[3] === '');
const title = H.fallbackTitle(fb, { label: 'Antigravity CLI' }, { label: 'Claude Code' });
check(
  'tooltip: the chosen model and why, then the model running',
  title.indexOf('mpick.route_chosen') === 0 &&
    /Antigravity CLI · gemini-3.8-flash/.test(title) &&
    /mpick\.route_quota_until/.test(title) &&
    /\nmpick\.route_running/.test(title) &&
    /Claude Code · default of anthropic-cli/.test(title),
  title,
);
check(
  'tooltip: a card that cannot run for another reason says so',
  /mpick\.route_unavailable/.test(
    H.fallbackTitle(Object.assign({}, fb, { reason: 'unavailable', until: 0 }), null, null),
  ),
);
const reasons = { quota: 'route_quota', signin: 'route_signin', locked: 'route_locked' };
check(
  'the reason told, to the eye and to a screen reader, is the real one',
  Object.keys(reasons).every((reason) => {
    const route = Object.assign({}, fb, { reason: reason, until: 0 });
    return (
      H.why(route) === 'mpick.' + reasons[reason] &&
      H.fallbackTitle(route, null, null).indexOf('mpick.' + reasons[reason]) > 0
    );
  }) && /\{ nha: chosen, why: fallbackWhy\(fallbackRoute\) \}/.test(mp),
);
check(
  'the spoken text leaves the reason to that word',
  [vi, en].every((texts) => texts['mpick.fallback_aria'].includes('{why}')),
);
check('hh:mm of a reset today', /^\d\d:\d\d$/.test(H.hhmm(Date.now() / 1000)));

// ---- wiring ----
check(
  "chip: the running model's name and an amber state while a fallback card answers",
  /const fallbackRoute = liveRoute && liveRoute\.fallback \? liveRoute : null;/.test(mp) &&
    /chip\.classList\.toggle\('is-fallback', !!fallbackRoute\);/.test(mp) &&
    /window\.t\('mpick\.fallback_aria'/.test(mp),
);
check(
  "chip: the route comes from the chat's meta, or /chat/route for an empty chat",
  /applyRoute\(\(meta && meta\.route\) \|\| null\);/.test(mp) && /'\/chat\/route'/.test(mp),
);
check(
  'picking a model or following the main one reads the route again',
  /async function chooseModel\([\s\S]*?await reloadRoute\(\);[^\n]*\n\s*drawChips\(\);/.test(mp) &&
    /async function followDefault\(\) \{[\s\S]*?await fetchChatPin\(\);\s*drawChips\(\);/.test(
      mp,
    ) &&
    /async function fetchChatPin\(\) \{[\s\S]*?applyRoute\(/.test(mp),
);
// "the chat that got switched must switch its model too": everything the composer shows follows the
// model really answering, while the owner's choice stays for when the quota returns.
check(
  'composer follows the running model: shown() is the fallback card, else the choice',
  /const displayedModel = \(\) =>\s*liveRoute && liveRoute\.fallback\s*\? \{ provider: liveRoute\.provider, model: liveRoute\.model \|\| '' \}\s*: chosenModel\(\);/.test(
    mp,
  ),
);
check(
  'picker tick, effort lock, Fast bolt, plan ring and /model use the running model',
  /selected: displayedModel\(\),/.test(mp) &&
    /function drawEffortChip\(\) \{[\s\S]{0,120}?const target = displayedModel\(\);/.test(mp) &&
    /function drawFastMark\(\) \{\s*const target = displayedModel\(\);/.test(mp) &&
    /function fastTooltip\(on\) \{\s*const target = displayedModel\(\);/.test(mp) &&
    /hienTai: function \(\) \{\s*const current = displayedModel\(\);/.test(mp) &&
    /function mountSlider\(\) \{[\s\S]{0,300}?const target = displayedModel\(\);/.test(mp),
);
// "Effort cũng theo model dự phòng luôn".
// a fallback card always shows and runs its own setting, an assistant's chat included; otherwise the
// window's own effort, then the assistant's level or the card's.
check(
  "Effort chip and slider show the fallback card's own level, else the window's own, else its default",
  /function displayedEffort\(\) \{\s*if \(fallbackHasEffort\(\)\) return liveRoute\.reasoning;\s*return chatEffort \|\| draftEffort \|\| \(agentChat \? agentChat\.level : settings\.reasoning\);/.test(
    mp,
  ) &&
    /const wanted = displayedEffort\(\);/.test(mp) &&
    /level: displayedEffort\(\),/.test(mp),
);
check(
  "moving the slider on a fallback saves that card's own effort, not the chosen card's",
  /async function applyEffort\(level\) \{[\s\S]*?if \(fallbackHasEffort\(\)\) \{[\s\S]*?postModelSettings\(\{ profile: \{ provider: pid, reasoning: level \} \}\);[\s\S]*?return;\s*\}[\s\S]*?postChatEffort\(chatId, level\)/.test(
    mp,
  ) && /onChange: applyEffort,/.test(mp),
);
check(
  'the Effort chip says whose level it shows',
  /window\.t\('mpick\.eff_fallback'/.test(mp) &&
    vi['mpick.eff_fallback'] &&
    en['mpick.eff_fallback'],
);
check(
  'the choice itself is not rewritten by a fallback (only picking a model pins one)',
  (mp.match(/chatPin = \{ provider:/g) || []).length === 2 &&
    !/chatPin = liveRoute/.test(mp) &&
    !/postModelSettings\(\{ main: \{ provider: liveRoute/.test(mp),
);
check('picker rows carry the route tags', /\+ providerRouteTags\(p\.id\),/.test(mp));
test('each route frame reaches the chip and its line is written, only in its own chat; it never starts a turn', async () => {
  const told = [];
  const bar = { noteRoute: (sid, frame) => { told.push([sid, frame.model]); return `sang ${frame.model}`; }, claimPending() {}, noteStamped() {} };
  const tab = await wiredTab({ use: ['bind'], parts: { NaotaModelBar: bar } });
  ['a', 'b'].forEach((sid) => tab.server.seed(sid, 2));
  await tab.win.NaotaSessions.open('a');
  tab.server.all({ type: 'route', session_id: 'b', model: 'm1' });
  assert.deepEqual([told, tab.notes()], [[['b', 'm1']], []]);
  tab.server.all({ type: 'route', session_id: 'a', model: 'm2' });
  assert.deepEqual([told[1], tab.notes(), tab.busy(), tab.app.voice.running()], [['a', 'm2'], ['sang m2'], false, false]);
});
check(
  'css: amber dot for a fallback, tags for out of quota and running',
  css.includes('.mauchon-the.is-fallback .mauchon-cham { background: var(--warn-ink); }') &&
    css.includes('.mauchon-nhan.is-limited { color: var(--warn-ink);') &&
    css.includes('.mauchon-nhan.is-running { color: var(--green);'),
);
const keys = [
  'mpick.route_chosen',
  'mpick.route_running',
  'mpick.route_quota',
  'mpick.route_quota_until',
  'mpick.route_unavailable',
  'mpick.route_locked',
  'mpick.route_back',
  'mpick.fallback_aria',
  'mpick.tag_limited',
  'mpick.tag_running',
];
check(
  'every new text is in vi.json and en.json',
  keys.every((k) => vi[k] && en[k]),
  keys.filter((k) => !vi[k] || !en[k]).join(','),
);
const dash = String.fromCharCode(0x2014),
  en2 = String.fromCharCode(0x2013);
check(
  'no em or en dash in the new texts or code',
  !keys.some((k) => (vi[k] + en[k]).includes(dash) || (vi[k] + en[k]).includes(en2)) &&
    !(block && (block[1].includes(dash) || block[1].includes(en2))),
);
if (fails) process.exitCode = 1;
