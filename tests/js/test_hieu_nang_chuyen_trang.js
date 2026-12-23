/* Speed of moving around the dashboard: chats, the Tasks page and the Teams page should paint
   right away from data already on hand.

   First round of guarantees:
   - nap-cham.js starts every file of a page group in one go (async=false keeps them in order),
     instead of chaining them;
   - recently opened chats are remembered: reopening paints from memory, an identical server reply
     causes no repaint, and a hover prefetch is reused by the click that follows it (held by
     test_chat_reopen.js, "2 known chats show at once" and "5 prefetch");
   - workspace.js opens a partner's last known chat while it is still asking which chat is newest;
   - the Tasks page paints its previous state when you come back, the Teams page keeps teams it
     has opened and skips a refetch of the open team on a "read" event.

   Second round, same day (owner complaint: New conversation and history switching on Partners
   feel slow):
   - a chat New conversation just created opens blank and never asks for its empty message list,
     and the previous chat disappears on the click itself;
   - the right column (settings form, history list) is left alone when the partner is the same;
   - an ordinary switch (event reason "open") only moves the highlight in history, with no list,
     unread, job or inbox request;
   - the model bar and the project chip reuse one /sessions/<id>/meta call.

   Third round (owner: an old chat takes seconds to open, on Chat, Workflow and Teams as well),
   measured with the CPU slowed 4x: history bubbles skip the fade-in (every bubble had become its
   own compositor layer, roughly 660 ms per switch), Alpine stops observing chat nodes, the chat
   view no longer downloads stored tool calls it never renders, and Teams sends its requests
   before painting rather than after. */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { openTab } = require('./chat_frame_kit.js');

const ROOT = path.join(__dirname, '..', '..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const failures = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failures.push(label);
}
const nextTurn = () => new Promise((resolve) => setTimeout(resolve, 0));

/* Text between two markers, used to lift one inner function out of an IIFE module. */
const between = (source, from, to) => source.slice(source.indexOf(from), source.indexOf(to));

// nap-cham.js: all files of one group go out together.
async function groupLoader() {
  const inserted = [];
  const fakeTag = (tag) => ({ tag });
  const collect = (node) => inserted.push(node);
  const fakeDocument = {
    readyState: 'loading',
    getElementById: () => ({
      textContent: JSON.stringify({
        a: ['/static/x.css?v=1', '/static/x.js?v=1', '/static/y.js?v=1'],
      }),
    }),
    createElement: fakeTag,
    head: { appendChild: collect },
    body: { appendChild: collect },
  };
  const fakeWindow = { addEventListener() {}, requestIdleCallback: null };
  const sandbox = vm.createContext({
    window: fakeWindow,
    document: fakeDocument,
    setTimeout,
    Promise,
    JSON,
    Array,
  });
  vm.runInContext(read('dashboard/nap-cham.js'), sandbox);
  const loader = fakeWindow.NaotaNapCham;
  const groupReady = loader.cho('a');
  await nextTurn();
  check(
    'every file of the group is requested before the first one has loaded',
    inserted.length === 3,
  );
  const urls = inserted.map((node) => node.href || node.src);
  check(
    'CSS first, then the scripts in the declared order',
    urls.join(',') === '/static/x.css?v=1,/static/x.js?v=1,/static/y.js?v=1',
  );
  const scripts = inserted.filter((node) => node.src);
  check(
    'scripts keep their run order (async = false)',
    scripts.every((node) => node.async === false),
  );

  let resolved = false;
  groupReady.then(() => {
    resolved = true;
  });
  inserted[0].onload();
  inserted[1].onload();
  await nextTurn();
  check('the group is not done while one file is still loading', !resolved && !loader.daXong('a'));
  inserted[2].onload();
  await groupReady;
  check('the group is done once every file has loaded', loader.daXong('a'));

  // A file that did not arrive (server restarting, network gone) must not leave the page broken until a reload.
  inserted.length = 0;
  loader.nhom().b = ['/static/p.js?v=1', '/static/q.js?v=1'];
  const firstTry = loader.cho('b');
  await nextTurn();
  inserted[0].onload();
  inserted[1].onerror();
  await firstTry;
  check('a group with a missing file is not called done', !loader.daXong('b'));
  let ran = 0;
  const secondTry = loader.goi('b', () => ran++);
  await nextTurn();
  check(
    'opening the page again asks for the missing file again, and only for that one',
    inserted.length === 3 && inserted[2].src === '/static/q.js?v=1' && ran === 0,
  );
  if (inserted[2]) inserted[2].onload();
  await secondTry;
  check('and the page works once it arrives', ran === 1 && loader.daXong('b'));

  check(
    'the Tasks page is among the first groups of the background load',
    /UU_TIEN = \['congviec', 'teams', 'nhiemvu'/.test(read('dashboard/nap-cham.js')),
  );
  check(
    "pointing at a rail item starts loading that page's code",
    /closest\(['"]\.cot-muc\[data-page\]['"]\)/.test(read('dashboard/console.js')) &&
      /:data-page="it\.id"/.test(read('dashboard/index.html')),
  );
}

// workspace.js: the remembered chat is opened alongside the "which is newest" request.
async function partnerChat() {
  const src = read('dashboard/workspace.js');
  const section = src.slice(
    src.indexOf('\tasync function openChat('),
    src.indexOf('\tfunction showError('),
  );
  // Ghi lại thứ tự gọi và các yêu cầu đã gửi; `current` là phiên đang mở.
  const reqs = [];
  const order = [];
  let current = null;
  const ctx = {
    openTicket: 0,
    chatUsable: false,
    pageShown: true,
    setTimeout,
    clearTimeout,
    view: { loai: 'agent', sessionCuaPhien: {} },
    lastChatBy: { 'b|agent:a': 's-old' },
    lastChatKey: (x) => 'b|agent:' + x.slug,
    setChatUsable(v) {
      ctx.chatUsable = v;
    },
    drawHeader() {},
    drawRight() {
      order.push('vePhai');
    },
    rightDrawnFor: () => ctx.drawnFor === 'a',
    drawSteps() {},
    saveSpot() {},
    daDoc() {},
    coTinChuaDoc: () => false,
    mountAuto() {},
    brainKey: () => 'b',
    channelOf: (x) => 'agent:' + x.slug,
    formOf: (x) => x,
    t: (k) => k,
    stillViewing: () => true,
    selectedItem: () => ({ slug: 'a' }),
    progressFor: () => ({}),
    showError() {},
    getJson: (url) => {
      order.push('api');
      return new Promise((r) => reqs.push(r));
    },
    window: {
      NaotaSessions: {
        current: () => current,
        new: () => {
          current = null;
        },
        blank: () => {
          order.push('blank');
        },
        open: async (id, still, opts) => {
          order.push('open:' + id + (opts && opts.empty ? ':empty' : ''));
          current = id;
        },
      },
    },
  };
  vm.createContext(ctx);
  vm.runInContext(section, ctx);
  const p = ctx.openChat({ slug: 'a' }, false);
  const net = order.filter((x) => x !== 'vePhai');
  check(
    "the remembered chat opens before the 'which chat is newest' answer",
    net[0] === 'open:s-old' && net[1] === 'api',
  );
  reqs[0]({ sessions: [{ id: 's-old' }] });
  check(
    'still the newest: it is not opened a second time',
    (await p) === true && order.filter((x) => x.indexOf('open:') === 0).length === 1,
  );
  order.length = 0;
  const p2 = ctx.openChat({ slug: 'a' }, false);
  reqs[1]({ sessions: [{ id: 's-new' }] });
  await p2;
  check(
    'a newer chat on the server wins',
    current === 's-new' && ctx.lastChatBy['b|agent:a'] === 's-new',
  );
  // New conversation for the partner whose column is already drawn.
  ctx.drawnFor = 'a';
  order.length = 0;
  const p3 = ctx.openChat({ slug: 'a' }, true);
  check(
    'New conversation clears the chat at the click and does not rebuild the right column',
    order[0] === 'blank' && order.indexOf('vePhai') < 0,
  );
  reqs[2]({ id: 's-made' });
  await p3;
  check(
    'the chat it made opens empty, with no request for its messages',
    order.indexOf('open:s-made:empty') >= 0 && current === 's-made',
  );
  ctx.drawnFor = '';
  order.length = 0;
  const p4 = ctx.openChat({ slug: 'a' }, false);
  check('another partner still gets its right column drawn', order[0] === 'vePhai');
  reqs[3]({ sessions: [{ id: 's-new' }] });
  await p4;
}

// An ordinary switch must not trigger extra requests.
function plainSwitch() {
  const historySide = read('dashboard/sessions-ui.js');
  check(
    'the history list only re-lights its row on a switch',
    /const justOpened = !!\(evt && evt\.detail && evt\.detail\.reason === 'open'\);\s*if \(!justOpened \|\| !highlightOpenRow\(\)\) scheduleRefresh\(\);/.test(
      historySide,
    ) && /function highlightOpenRow\(\)/.test(historySide),
  );
  const workspaceSrc = read('dashboard/workspace.js');
  check(
    'job and unread counts are not reread on a switch',
    /if \(!isPlainSwitch\(evt\)\) scheduleJobCounts\(\);/.test(workspaceSrc) &&
      /if \(!isPlainSwitch\(evt\)\) scheduleUnread\(\);/.test(workspaceSrc),
  );
  check(
    'the Jobs tab does not reload on a switch',
    /var justOpened = event && event\.detail && event\.detail\.reason === 'open';\s*if \(!justOpened\) schedule\(\);/.test(
      read('dashboard/agent-jobs.js'),
    ),
  );

  // Inbox: skip the read POST and the reload when this chat has nothing unread.
  const notifications = read('dashboard/notifications.js');
  const inboxCheck = between(
    notifications,
    '\tfunction mayHaveUnreadFor(',
    '\tasync function sendInboxRead(',
  );
  const sandbox = vm.createContext({ state: { thuTai: false, thuChuaDoc: 0, thu: [] } });
  vm.runInContext(inboxCheck, sandbox);
  const needsRead = (sid) =>
    vm.runInContext('mayHaveUnreadFor(' + JSON.stringify(sid) + ')', sandbox);
  check('inbox not loaded yet: mark read to be safe', needsRead('x') === true);
  sandbox.state.thuTai = true;
  check('nothing unread: no inbox round trip', needsRead('x') === false);
  sandbox.state.thuChuaDoc = 1;
  sandbox.state.thu = [{ session_id: 'y', read: false }];
  check('unread for another chat only: no round trip', needsRead('x') === false);
  check('unread for this chat: marked read', needsRead('y') === true);
  sandbox.state.thuChuaDoc = 5;
  check('more unread than the list holds: marked read to be safe', needsRead('x') === true);
  check(
    'docPhien goes through that check',
    /docPhien\(sid\) \{\s*if \(!sid\) return;\s*if \(!mayHaveUnreadFor\(sid\)\) return;/.test(notifications),
  );

  const merger = require(path.join(ROOT, 'dashboard', 'fetch-gop.js'));
  check(
    'the model bar and the project chip share one meta request',
    merger.gopDuoc('/sessions/abc123/meta', undefined, 'http://x') &&
      !merger.gopDuoc('/sessions/abc123?limit=30', undefined, 'http://x'),
  );
}

// Tasks and Teams pages.
function tasksAndTeams() {
  const tasks = read('dashboard/tasks.js');
  check(
    'the Tasks page keeps what it showed when it closes',
    /function unmountPage\(\) \{\s*if \(!state\) return;\s*rememberView\(\);/.test(tasks),
  );
  check(
    'the Tasks page draws that at once on return, then refreshes',
    /if \(restoreView\(\)\) \{\s*try \{\s*fixView\(\);\s*draw\(\);/.test(tasks) &&
      /await refreshData\(\);/.test(tasks),
  );
  check(
    'a load that lands after the page closed writes nothing',
    /if \(!state \|\| state !== asked\) return;/.test(tasks),
  );
  const teams = read('dashboard/teams.js');
  check(
    'a team opened before draws from the cache',
    /applyTeam\(ident\);[\s\S]{0,600}?renderAll\(true\);/.test(teams),
  );
  check(
    "a 'read' event does not refetch the open team",
    /data\.type !== 'team_read' && data\.team_id === state\.activeId/.test(teams),
  );
}

// Third round: painting a chat from history stays cheap.
async function lightHistoryPaint() {
  const css = read('dashboard/style.css');
  check('bubbles marked msg-tinh do not fade in', /\.msg\.msg-tinh \{ animation: none; \}/.test(css));
  check(
    'a message arriving live still fades in',
    /\.msg \{ animation: fadeIn 0\.2s ease; \}/.test(css),
  );

  // A whole chat pane on a page with Alpine: `depth` is above zero while Alpine looks away.
  let depth = 0;
  let seen = 0; // nodes put into the chat while Alpine was looking
  const tab = await openTab({
    before(win) {
      const area = win.document.getElementById('chatArea');
      const put = area.insertBefore;
      area.insertBefore = (...a) => { if (!depth) seen += 1; return put.apply(area, a); };
      win.Alpine = {
        mutateDom(work) { depth += 1; work(); depth -= 1; },
        store: () => ({ active: 'chat', go() {} }),
      };
    },
  });
  const still = () => tab.all('.msg').filter((el) => el.classList.contains('msg-tinh')).length;
  check('Alpine does not walk the chat area', tab.area._x_ignoreMutationObserver === true);
  tab.server.seed('dai', 90);
  await tab.win.NaotaSessions.open('dai');
  await tab.win.NaotaSessions.older();
  check(
    "a chat and a page of older messages are built outside Alpine's watcher",
    tab.lines().length > 60 && seen === 0,
  );
  check('bubbles drawn from history skip the fade-in', still() === tab.all('.msg').length);
  const before = still();
  await tab.send('chào');
  tab.server.answer('dai', 'dạ');
  await tab.tick(10);
  check('new ones do not skip it', still() === before && tab.lines().slice(-2).join() === 'chào,dạ');

  const teams = read('dashboard/teams.js');
  const requestsFirst =
    /var loadCount = Promise\.all\(\[fetchTeam\(\), fetchQueue\(\), fetchMessages\(false\)\]\);\s*\n\s*renderAll\(true\);\s*\n\s*loadCount\.then\(/;
  check('Teams: the three requests leave before the page is drawn', requestsFirst.test(teams));
  check(
    "Teams: the message list is kept out of Alpine's watcher",
    /boxEl\._x_ignoreMutationObserver = true;/.test(teams) && /alpine\.mutateDom\(syncFn\)/.test(teams),
  );
}

async function main() {
  await groupLoader();
  await partnerChat();
  plainSwitch();
  await lightHistoryPaint();
  tasksAndTeams();
  if (failures.length) {
    console.log('\nFAIL - test_hieu_nang_chuyen_trang: ' + failures.length);
    process.exit(1);
  }
  console.log('\nOK - test_hieu_nang_chuyen_trang: all pass');
}

main().catch((err) => {
  console.log('FAIL crashed: ' + ((err && err.stack) || err));
  process.exit(1);
});
