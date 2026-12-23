/* The navbar inbox and the browser push switch.

       node tests/js/test_hom_thu_ui.js

   What the feature promises: an inbox plus browser push notifications, and tapping a
   notification takes the owner BACK to the conversation it came from.

   The traps this file guards against:

   1. Opening an inbox item must reopen the ORIGINAL conversation (`NaotaSessions.open`). A
      fresh conversation would lose all the context, and the owner would have to explain again.
   2. The read flag of personal items lives on the SERVER (`/inbox/read`), not in localStorage
      like broadcast news, so a phone and a laptop always show the same count.
   3. Never ask for notification permission while the page loads. Browsers treat a request the
      user did not click for as spam and block the whole site for good.
   4. The service worker must be served from the SITE ROOT. Under /static/sw.js its scope would
      be /static/* only, and pushes for the home page would never arrive.
*/
const fs = require('fs');
const { mainFamilySource } = require('./_main_source');
const path = require('path');
const { assert, test } = require('./chat_frame_kit.js');
const { wiredTab } = require('./chat_wiring_kit.js');
const vm = require('node:vm');

const repoRoot = path.join(__dirname, '..', '..');
const source = (rel) => fs.readFileSync(path.join(repoRoot, rel), 'utf8');

const indexHtml = source('dashboard/index.html');
const notiJs = source('dashboard/notifications.js');
const pushJs = source('dashboard/push.js');
const swJs = source('dashboard/sw.js');
const styleCss = source('dashboard/style.css');
const workspaceJs = source('dashboard/workspace.js');
const mainPy = mainFamilySource();
const selfImprovePy = source('server/self_improve.py');
// Vietnamese wording moved into the i18n dictionary, so sentences are looked up there
// instead of in the .js files.
const viStrings = JSON.parse(source('dashboard/i18n/vi.json'));
const viText = (key) => viStrings[key] || '';

const failed = [];
function check(label, passed, detail) {
  const suffix = passed || detail === undefined ? '' : '  [' + detail + ']';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failed.push(label);
}
const has = (text, needle) => text.indexOf(needle) !== -1;
const lacks = (text, needle) => text.indexOf(needle) === -1;
const matches = (text, pattern) => pattern.test(text);
const countOf = (text, pattern) => (text.match(pattern) || []).length;

// ---- 1. One list with a filter button instead of two tabs ----
check(
  'the panel has a filter button and a filter menu',
  has(indexHtml, 'id="baoLocNut"') && has(indexHtml, 'id="baoLocBang"'),
);
check('the panel header shows an unread counter', has(indexHtml, 'id="thongbaoDem"'));
check('personal items come from /inbox', has(notiJs, "fetch('/inbox?limit="));
check('broadcast news still comes from /notifications', has(notiJs, "fetch('/notifications',"));
check(
  'the red dot on the bell adds BOTH layers together',
  matches(notiJs, /var total = unreadNews\(\)\.length \+ state\.thuChuaDoc/),
);

// ---- 2. Opening an item goes back to its conversation ----
check(
  'CANARY: opening an item calls NaotaSessions.open on its own conversation',
  matches(notiJs, /window\.NaotaSessions\.open\(item\.session_id\)/),
);
check(
  'CANARY: reading an item never starts a new conversation',
  lacks(notiJs, 'NaotaSessions.new()'),
);
check(
  'an item without a conversation opens in Naota Core (copied there once, with its source)',
  matches(
    notiJs,
    /hidePanel\(\);\s*if \(!item\.session_id\) \{\s*askCore\('inbox', item\.id\);\s*return;\s*\}/,
  ),
);

// ---- 3. The read flag is kept on the server ----
check('marking as read calls /inbox/read', has(notiJs, "postJson('/inbox/read', body)"));
check(
  'CANARY: "read all" on the personal tab goes through the API, not just a repaint',
  matches(notiJs, /sendInboxRead\(\{ all: true \}\)/),
);
check('marking one conversation goes to the server', matches(notiJs, /sendInboxRead\(\{ session_id: sid \}\)/));
check(
  'the server offers all three ways to mark (one item, one conversation, everything)',
  has(mainPy, 'inbox.doc_het()') &&
    has(mainPy, 'inbox.doc_theo_phien(') &&
    has(mainPy, 'inbox.danh_dau_doc('),
);

// ---- 4. The red dot follows the WebSocket live ----
// The real chat-wiring.js on the chat pane, with an inbox that writes down what it is told.
async function inboxTab() {
  const calls = [];
  const inbox = { docPhien: (sid) => calls.push(['read', sid]), refresh: () => calls.push(['bell']) };
  const tab = await wiredTab({ use: ['misc'], parts: { NaotaInbox: inbox, NaotaFetchGop: { visit() {}, forget() {} } } });
  ['a', 'b'].forEach((sid) => tab.server.seed(sid, 2));
  return { tab, calls };
}
test('opening a conversation marks its items read (so nothing is counted twice)', async () => {
  const { tab, calls } = await inboxTab();
  await tab.win.NaotaSessions.open('a');
  assert.deepEqual(calls, [['read', 'a']]);
});
test('an item for the conversation on screen is read at once, others only refresh the bell', async () => {
  const { tab, calls } = await inboxTab();
  await tab.win.NaotaSessions.open('a');
  calls.length = 0;
  tab.server.all({ type: 'inbox', session_id: 'a' });
  assert.deepEqual(calls, [['read', 'a']]);
  tab.server.all({ type: 'inbox', session_id: 'b' });
  tab.server.all({ type: 'inbox' });
  assert.deepEqual(calls.slice(1), [['bell'], ['bell']]);
});

// ---- 5. Push: permission is never requested unprompted ----
check(
  'CANARY: permission is requested only INSIDE bat() (a user click), never on load',
  countOf(pushJs, /Notification\.requestPermission\(\)/g) === 1,
);
const enableFnAt = pushJs.indexOf('async function bat()');
const requestAt = pushJs.indexOf('Notification.requestPermission()');
check(
  'CANARY: the permission request sits inside bat()',
  requestAt > enableFnAt && enableFnAt !== -1,
);
check(
  'auto-resubscribe happens only when permission was granted earlier',
  matches(
    pushJs,
    /Notification\.permission !== ["']granted["']( \|\| \w+\(\))?\) return;[\s\S]{0,120}setTimeout/,
  ),
);
check(
  'outside a secure context (plain http) the button hides and says why',
  matches(pushJs, /isSecureContext/) && matches(pushJs, /https/),
);
check(
  'a broken button KEEPS its reason on screen instead of the default note',
  matches(notiJs, /drawPushBox\(result\.ok \? '' : result\.error/) &&
    matches(notiJs, /async function drawPushBox\(errorText\)/),
);

// ---- 5b. Push reaches EVERY device and names the one that failed ----
// A real bug: "Send test" on the phone made the laptop ring but not the phone, and the screen
// still said "sent" because SOME device had received it.
check(
  'CANARY: "Send test" reads the result PER DEVICE, not one shared ok flag',
  matches(pushJs, /\.devices \|\| \[\]/) && matches(pushJs, /failed\[0\]|failed\.length/),
);
// Two halves now that the text lives in i18n: the UI must PASS the device count into the key,
// and the key must really print it ({count}) rather than a vague "sent".
const testOkText = viText('noti.push_test_ok');
check(
  'the result says how many devices got it, not a vague "sent"',
  matches(notiJs, /window\.t\('noti\.push_test_ok', \{ count: result\.so/) &&
    matches(testOkText, /\{count\}/) &&
    matches(testOkText, /thiết bị/),
);
// Same idea: the failing service name is passed in, and the key prints it ({dv}).
const serviceErrText = viText('push.err_dv_khong_nhan');
check(
  'the failing push service is NAMED',
  matches(pushJs, /window\.t\(["']push\.err_dv_khong_nhan["'], \{ dv: first\.dich_vu \}\)/) &&
    matches(serviceErrText, /\{dv\}/) &&
    matches(serviceErrText, /không nhận được/),
);
check('the switch row shows how many devices receive', matches(notiJs, /NaotaPush\.thietBi\(\)/));
check(
  "the server returns the device list with each one's last send error",
  has(mainPy, '"loi_lan_cuoi"') && has(mainPy, '"devices": per_device'),
);

// ---- 6. The service worker is served from the site root ----
check(
  'CANARY: the server has its own /sw.js route (not under /static/)',
  matches(mainPy, /@app\.get\("\/sw\.js"\)/),
);
check('it is sent with Service-Worker-Allowed: /', has(mainPy, '"Service-Worker-Allowed": "/"'));
check(
  'the client registers /sw.js with scope /',
  matches(pushJs, /register\(["']\/sw\.js["'], \{ scope: ["']\/["'] \}\)/),
);
check(
  'sw.js handles push and notificationclick',
  matches(swJs, /addEventListener\(["']push["']/) &&
    matches(swJs, /addEventListener\(["']notificationclick["']/),
);
check(
  'CANARY: tapping a notification FOCUSES the open Naota tab instead of a second one',
  has(swJs, 'c.focus()') && has(swJs, 'matchAll'),
);
// One NARROW exception (settled in performance stage 3): only "/" and the i18n dictionaries,
// always asking the server first and using the kept copy only when the server is unreachable.
// The live behaviour is exercised in test_hieu_nang_gd3.js.
const networkFetchAt = swJs.indexOf('fresh = await fetch(request);');
check(
  'sw.js caches nothing beyond the narrow fallback ("/" and i18n), network first, so an update never serves stale files',
  swJs.includes("if (req.mode === 'navigate' && u.pathname === '/') return u.origin + '/';") &&
    swJs.includes('/^\\/static\\/i18n\\/[a-z]{2,3}\\.json$/') &&
    swJs.includes('if (DICTIONARY.test(u.pathname)) return u.origin + u.pathname;') &&
    networkFetchAt > 0 &&
    networkFetchAt < swJs.indexOf('caches.match(key)') &&
    countOf(swJs, /event\.respondWith\(/g) === 1,
);

// ---- 7. The way back from an OS notification ----
check('the push carries mo_thu so it lands on the right item', has(mainPy, 'mo_thu='));
check('the client reads mo_thu and opens that item', has(notiJs, "get('mo_thu')"));
check(
  'the parameter is removed from the URL so F5 does not reopen it',
  matches(notiJs, /history\.replaceState/),
);

// ---- 7b. Items from an ASSISTANT or WORKFLOW open on the Collaborators page ----
// Dropping them into the main brain's chat would do two bad things at once: the owner sees an
// assistant conversation on the Naota screen for no clear reason, and that session becomes the
// active one so the next message goes to the assistant. That is the bug already fixed on the
// page-leave path, and the inbox would reopen it through another door.
check(
  'the server stamps the conversation CHANNEL onto the item',
  matches(
    mainPy,
    /session = get_store\(\)\.get_session\(sid\) or \{\}\s*\n\s*session_channel = str\(session\.get\("channel"\)/,
  ) && matches(mainPy, /channel=session_channel/),
);
check(
  'the client recognises a collaborator item by its channel',
  matches(notiJs, /\^\(agent\|workflow\):\(\.\+\)\$/),
);
check(
  'a collaborator item opens the Collaborators page with the RIGHT conversation id',
  matches(notiJs, /NaotaWorkspace\.openCommand\(partner\.kind, partner\.slug, item\.session_id\)/),
);
check(
  'CANARY: an ordinary item still opens through NaotaSessions.open',
  matches(notiJs, /NaotaSessions\.open\(item\.session_id\)/),
);
check(
  'openCommand takes the conversation id and hands it down to openChat',
  matches(workspaceJs, /openCommand: requestOpen,/) &&
    matches(workspaceJs, /function requestOpen\(kind, slug, sessionId\)/) &&
    matches(workspaceJs, /openChat\(entry, false, request\.sid\)/),
);
check(
  'openChat opens the REQUESTED conversation, not the most recent one',
  matches(workspaceJs, /async function openChat\(entry, forceNew, pickedSession\)/) &&
    matches(workspaceJs, /pickedSession \|\| forceNew\s*\? \{ id: pickedSession \|\| null,/) &&
    matches(workspaceJs, /: await findSession\(entry, isCurrent\)/),
);

// A regex only proves the code exists, not that it takes the right branch, so openInboxItem is run for
// real inside a sandbox with stub windows.
function loadOpenItem() {
  const snippet = notiJs.slice(
    notiJs.indexOf('\tfunction partnerOf(item)'),
    notiJs.indexOf('\tasync function sendReaction(item, axis)'),
  );
  const calls = [];
  const sandbox = {
    sendInboxRead: () => ({ then: () => {} }),
    redraw() {},
    hidePanel() {},
    window: {
      NaotaWorkspace: {
        openCommand: (kind, slug, sid) => calls.push(['ws', kind, slug, sid]),
      },
      NaotaSessions: { open: (sid) => calls.push(['chat', sid]) },
    },
  };
  sandbox.Alpine = { store: () => ({ active: 'kanban', go: (page) => calls.push(['nav', page]) }) };
  sandbox.window.Alpine = sandbox.Alpine;
  vm.createContext(sandbox);
  vm.runInContext(snippet, sandbox);
  const open = (item) => {
    calls.length = 0;
    sandbox.openInboxItem(item);
    return calls;
  };
  return { sandbox, open };
}
const openedInChat = (calls, sid) => calls.some((c) => c[0] === 'chat' && c[1] === sid);

{
  const { sandbox, open } = loadOpenItem();

  let calls = open({ id: '1', session_id: 's-cs', channel: 'workflow:gui-zalo' });
  check(
    'LIVE: a workflow item goes straight to the Collaborators page',
    JSON.stringify(calls) === JSON.stringify([['ws', 'workflow', 'gui-zalo', 's-cs']]),
    calls,
  );

  calls = open({ id: '2', session_id: 's-thuong', channel: 'web' });
  check(
    'LIVE: an ordinary item still returns to the main chat',
    openedInChat(calls, 's-thuong'),
    calls,
  );

  calls = open({ id: '3', session_id: 's-cu' });
  check(
    'CANARY: an OLD item (no channel field) still opens as before instead of going nowhere',
    openedInChat(calls, 's-cu'),
    calls,
  );

  sandbox.window.NaotaWorkspace = null;
  calls = open({ id: '4', session_id: 's-cs2', channel: 'agent:ke-toan' });
  check(
    'CANARY: with the Collaborators module not loaded it falls back to chat, the click is not lost',
    openedInChat(calls, 's-cs2'),
    calls,
  );
}

// ---- 7c. A clean loop run does NOT ring the bell ----
// A 15 minute loop that pushes to the phone every round makes the owner turn push off
// entirely, and then the alerts that matter (a failing or self-paused loop) are lost too.
check(
  'the loop report carries a quiet flag for clean rounds',
  matches(selfImprovePy, /quiet=not \(failed or paused_now\)/),
);

// ---- 8. CSS and cache busting ----
check(
  'the filter button and the push switch row are styled',
  has(styleCss, '.bao-loc-nut') && has(styleCss, '.bao-day'),
);
check(
  'each item category has its own colour',
  ['.c-need', '.c-done', '.c-remind', '.c-news'].every((cls) => has(styleCss, cls + ' { --cat:')),
);
function assetVersion(file) {
  const escaped = file.replace(/[.\-]/g, '\\$&');
  const found = indexHtml.match(new RegExp(escaped + '\\?v=(\\d+)'));
  return Number((found || [])[1] || 0);
}
check('push.js is loaded', has(indexHtml, '/static/push.js?v='));
const minimumVersions = [
  ['notifications.js', 3],
  ['app.js', 95],
  ['style.css', 71],
];
for (const [file, minimum] of minimumVersions) {
  const version = assetVersion(file);
  check(file + ' has a bumped ?v= (>= ' + minimum + ')', version >= minimum, version);
}

console.log();
if (failed.length) {
  console.log('THAT BAI ' + failed.length + ': ' + failed.join(', '));
  process.exitCode = 1;
} else console.log('OK - test_hom_thu_ui: tat ca pass');
