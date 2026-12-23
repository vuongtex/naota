// Making pages and chats show up without waiting.
//
// Run: node tests/js/test_instant_ui.js
//
// The owner complained that switching pages or jumping between chats in the history paused for
// a few seconds ("load các trang, load lịch sử chuyển từ hội thoại này sang hội thoại khác bị
// delay mấy giây"). Over a tunnel with 250 ms of latency, a chat not held in memory needed about
// 330 ms to appear and a page between 0.3 and 1.4 s, on every single visit.
//
// The fix has four parts, and each section below guards one of them:
//   1. chat-cache.js, the IndexedDB store of chats: at most 50, nothing older than a week, and it
//      quietly keeps nothing when IndexedDB is missing.
//   2. the chat pane (chat-history.js): loads that store on start, paints a stored chat
//      immediately (even straight after a reload), and pre-loads the top of the history list one
//      chat at a time. Refreshing chats that answered off screen, sharing one request and the data
//      saver are held by test_chat_reopen.js.
//   3. fetch-gop.js: during the first paint of a console page it answers reads (including ones
//      carrying their own timeout signal) from the copy kept from the last visit while it asks
//      the server, tells console.js when the fresh answer differs, sends later reads of that
//      visit to the server, and throws all copies away on any write (bookkeeping posts aside)
//      and when a chat turn finishes.
//   4. console.js: repaints such a page unless the owner has already clicked or typed on it,
//      and clears the stored chats on sign out.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { wiredTab } = require('./chat_wiring_kit.js');

const repoRoot = path.join(__dirname, '..', '..');
const readRepoFile = (relPath) => fs.readFileSync(path.join(repoRoot, relPath), 'utf8');

const failedLabels = [];

function check(label, passed, detail) {
  let line = (passed ? 'ok   ' : 'FAIL ') + label;
  if (!passed && detail !== undefined) line += '  ' + JSON.stringify(detail);
  console.log(line);
  if (!passed) failedLabels.push(label);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const ONE_DAY_MS = 864e5;

// Section 1: the chat store on its own (under node there is no IndexedDB).
async function testChatStore() {
  const chatCache = require(path.join(repoRoot, 'dashboard', 'chat-cache.js'));
  const now = 1e12;

  // Sixty chats opened one second apart, newest first, plus one that is eight days old.
  const records = Array.from({ length: 60 }, (_, index) => ({
    id: 'c' + index,
    at: now - index * 1000,
  }));
  records.push({ id: 'old', at: now - 8 * ONE_DAY_MS });

  const dropped = chatCache.toDrop(records, now, chatCache.MAX, chatCache.MAX_AGE);
  check('the store holds 50 chats at most', chatCache.MAX === 50 && dropped.length === 11);
  check(
    'the least recently opened chats are dropped first',
    dropped.includes('c59') && dropped.includes('c50') && !dropped.includes('c49'),
  );
  check(
    'a chat stored for more than a week is dropped',
    dropped.includes('old') && chatCache.MAX_AGE === 7 * ONE_DAY_MS,
  );

  const allStored = await chatCache.all();
  const putResult = await chatCache.put('x', { messages: [] });
  const clearResult = await chatCache.clear();
  check(
    'with no IndexedDB the store keeps nothing and never throws',
    allStored.length === 0 && putResult === null && clearResult === null,
  );
}

// Section 2: the chat pane, joined by the real chat-wiring.js to a stand-in store.
const noCopies = { visit() {}, forget() {} };
const chatOf = (sid, count) => ({
  id: sid,
  title: 'x',
  brain: 'brain',
  has_more: false,
  messages: Array.from({ length: count }, (_, i) => ({
    id: i + 1,
    role: i % 2 ? 'assistant' : 'user',
    content: (i % 2 ? 'đáp ' : 'hỏi ') + (i + 1),
    ts: 1000 + i,
  })),
});

async function testStoredChats() {
  const HOUR = 3600e3;
  const log = [];
  let finishLoadingStore;
  const store = {
    all: () => {
      log.push('all');
      return new Promise((resolve) => { finishLoadingStore = resolve; });
    },
    put: async (id, sess, at) => { log.push(['put', id, sess.messages.length, at]); },
    del: async () => {},
    clear: async () => { log.push('clear'); },
  };
  const tab = await wiredTab({ use: ['store', 'misc'], parts: { NaotaChatCache: store, NaotaFetchGop: noCopies } });
  const { server } = tab;
  server.seed('a', 4);
  server.delay = 330; // a tunnel
  tab.win.NaotaSessions.open('a');
  await tab.tick(0);
  check(
    'the server request goes out first, without waiting for the store',
    server.asked('/sessions/a').length === 1 && tab.lines().length === 0,
  );
  // An hour old and one answer behind: it used to count as expired after five minutes.
  finishLoadingStore([{ id: 'a', sess: chatOf('a', 3), at: tab.clock.now() - HOUR }]);
  await tab.tick(10);
  check('an hour-old copy is painted once loaded, ahead of the server reply', tab.lines().length === 3);
  await tab.tick(400);
  check('...then corrected by the newer reply', tab.lines().join() === 'hỏi 1,đáp 2,hỏi 3,đáp 4', tab.lines());
  const saved = log.filter((entry) => entry[0] === 'put').pop();
  check('each fresh copy is saved into the store', !!saved && saved[1] === 'a' && saved[2] === 4 && saved[3] > 0, saved);
  check('the store is loaded a single time on start', log.filter((entry) => entry === 'all').length === 1);
  await tab.app.forget();
  check('signing out empties the store', log[log.length - 1] === 'clear');
}

async function testPreloading() {
  const tab = await wiredTab();
  const ids = ['a', 'b', 'c', 'd'];
  ids.forEach((id) => tab.server.seed(id, 2));
  await tab.win.NaotaSessions.open('a');
  const asked = () => ids.slice(1).map((id) => tab.server.asked('/sessions/' + id).length).join();
  tab.server.delay = 300;
  tab.win.NaotaSessions.prefetchMany(ids);
  await tab.tick(100);
  check('preloading asks for one chat at a time', asked() === '1,0,0', asked());
  await tab.tick(2000);
  check('...until the list is done, passing over the open chat', asked() === '1,1,1', asked());
  check('and nothing on screen moves', tab.sid() === 'a');

  const sessionsUi = readRepoFile('dashboard/sessions-ui.js');
  check(
    'the history list hands over its top chats',
    /const api = sessionsApi\(\);\s*if \(api && api\.prefetchMany\)\s*attempt\(\(\) => api\.prefetchMany\(rows\.slice\(0, 8\)/.test(
      sessionsUi,
    ) && /const sessionsApi = \(\) => window\.NaotaSessions;/.test(sessionsUi),
  );
}

async function testTurnEnd() {
  let forgotten = 0;
  const tab = await wiredTab({
    use: ['misc'],
    parts: { NaotaFetchGop: { visit() {}, forget: () => { forgotten += 1; } } },
  });
  await tab.send('chào');
  check('nothing is thrown away while a turn runs', forgotten === 0);
  tab.server.answer(tab.sid(), 'dạ');
  await tab.tick(10);
  check('the page copies are thrown away when a chat turn ends', forgotten > 0);
}

// Section 3: fetch-gop.js, answering page reads from the previous visit.
const TEST_ORIGIN = 'https://j.example';

// A fake browser window whose fetch logs "METHOD url" and replies with the current value of
// `server.body` after 5 ms. fetch-gop.js wraps this fetch when it is loaded.
function buildFakeWindow(server) {
  const win = new EventTarget();
  const jsonReply = () =>
    new Response(JSON.stringify(server.body), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  win.location = { origin: TEST_ORIGIN };
  win.fetch = (url, init) => {
    const method = (init && init.method) || 'GET';
    server.calls.push(method + ' ' + url);
    return new Promise((resolve) => setTimeout(() => resolve(jsonReply()), 5));
  };
  return win;
}

async function testPageCopies() {
  const fetchGop = require(path.join(repoRoot, 'dashboard', 'fetch-gop.js'));
  check(
    'reads made by console pages may be served from a copy',
    fetchGop.swrKey('/skills?brain=brain', undefined, TEST_ORIGIN) === '/skills?brain=brain' &&
      fetchGop.swrKey('/connect/catalog', undefined, TEST_ORIGIN) !== '' &&
      fetchGop.swrKey('/telegram/status', undefined, TEST_ORIGIN) !== '',
  );
  check(
    'chats, live boards and forced refreshes are never served from a copy',
    fetchGop.swrKey('/sessions/abc?limit=30', undefined, TEST_ORIGIN) === '' &&
      fetchGop.swrKey('/kanban?brain=b', undefined, TEST_ORIGIN) === '' &&
      fetchGop.swrKey('/settings', { cache: 'no-store' }, TEST_ORIGIN) === '' &&
      fetchGop.swrKey('/usage/insights?refresh=1', undefined, TEST_ORIGIN) === '',
  );
  check(
    'marking a chat read leaves copies alone, saving a setting does not',
    fetchGop.keepsCopies('/sessions/x/read', { method: 'POST' }, TEST_ORIGIN) &&
      !fetchGop.keepsCopies('/settings', { method: 'POST', body: '{}' }, TEST_ORIGIN),
  );

  // Now load the real script into a sandbox with the fake window and drive it.
  const server = { calls: [], body: { v: 1 } };
  const win = buildFakeWindow(server);
  const pageDataEvents = [];
  win.addEventListener('naota:page-data', (event) => pageDataEvents.push(event.detail));
  const sandbox = vm.createContext({
    window: win,
    location: win.location,
    Response,
    CustomEvent,
    URL,
    Promise,
    Date,
    setTimeout,
    document: {},
  });
  vm.runInContext(readRepoFile('dashboard/fetch-gop.js'), sandbox);
  const gop = win.NaotaFetchGop;
  const getJson = async (url) => (await win.fetch(url)).json();
  const SKILLS_URL = '/skills?brain=b';

  // First visit: nothing kept yet.
  gop.pageStart('skills');
  check(
    'on the first visit the read reaches the server',
    (await getJson(SKILLS_URL)).v === 1 && server.calls.length === 1,
  );
  check(
    'reads during the first paint reuse that one reply',
    (await getJson(SKILLS_URL)).v === 1 && server.calls.length === 1,
  );

  // Second visit, after the 1.5 s sharing window has closed; the server now says v=2.
  await sleep(1600);
  server.body = { v: 2 };
  gop.pageStart('skills');
  const startedAt = Date.now();
  const copyReply = await getJson(SKILLS_URL);
  check(
    'on the next visit the page gets the kept copy instantly',
    copyReply.v === 1 && Date.now() - startedAt < 5,
  );
  await sleep(20);
  check('...and the server is asked again behind it', server.calls.length === 2);
  check(
    '...and the page is told the reply changed',
    pageDataEvents.length === 1 && pageDataEvents[0].page === 'skills',
  );
  check(
    'the repaint that follows reads the new reply with no extra request',
    (await getJson(SKILLS_URL)).v === 2 && server.calls.length === 2,
  );

  // Once the first paint of this visit is over, reads go back to the server so the page is
  // never a step behind.
  await sleep(2600);
  check(
    'a later read in the same visit goes to the server',
    (await getJson(SKILLS_URL)).v === 2 && server.calls.length === 3,
  );

  // Settings, Channels and Models pass their own abort signal for a timeout; those reads must
  // still be served from the copy.
  await sleep(1600);
  gop.pageStart('channels');
  const timeout = new AbortController();
  const signalStartedAt = Date.now();
  const signalReply = await (await win.fetch(SKILLS_URL, { signal: timeout.signal })).json();
  check(
    'a read with its own timeout signal also gets the copy instantly',
    signalReply.v === 2 && Date.now() - signalStartedAt < 5,
  );
  await sleep(20);

  // A bookkeeping post (mark as read) must not throw the copies away.
  await sleep(1600);
  await win.fetch('/sessions/abc/read', { method: 'POST' });
  server.body = { v: 3 };
  gop.pageStart('skills');
  check('marking a chat read keeps the copy', (await getJson(SKILLS_URL)).v === 2);
  await sleep(20);
  await sleep(20);

  // Any real write does, so the next read has to wait for the server.
  await win.fetch('/skills', { method: 'POST', body: 'x' });
  gop.pageStart('skills');
  const callsBeforeRead = server.calls.length;
  await getJson(SKILLS_URL);
  check(
    'any other write discards the copies, so the next read waits for the server',
    server.calls.length === callsBeforeRead + 1,
  );

  gop.forget();
  check('forget() exists', typeof gop.forget === 'function');
}

// Section 4: how console.js and index.html hook all this up.
const PAGES_REPAINTED = [
  'skills',
  'mcp',
  'channels',
  'settings',
  'models',
  'learn',
  'usage',
  'webhooks',
];
const PAGES_NOT_REPAINTED = ['chat', 'workspace', 'teams', 'conversations', 'files', 'tasks'];

// Also scan this file itself: it is listed so nobody slips a long dash into the test.
const FILES_WITHOUT_LONG_DASH = [
  'dashboard/chat-cache.js',
  'dashboard/fetch-gop.js',
  'tests/js/test_instant_ui.js',
];

function testWiring() {
  const consoleSource = readRepoFile('dashboard/console.js');
  check(
    'each page paint tells fetch-gop which page is showing',
    /async function renderPage\((\w+)\) \{[\s\S]{0,400}window\.NaotaFetchGop\.pageStart\(\1\);/.test(
      consoleSource,
    ),
  );

  const redrawMatch = /const REDRAW_PAGES = new Set\(\[([^\]]+)\]\)/.exec(consoleSource);
  const redrawList = redrawMatch ? redrawMatch[1] : '';
  const isListed = (page) =>
    redrawList.includes('"' + page + '"') || redrawList.includes("'" + page + "'");
  check('list and card pages repaint when their data changed', PAGES_REPAINTED.every(isListed));
  check(
    'chat pages, the editor and the live Tasks board do not',
    PAGES_NOT_REPAINTED.every((page) => !isListed(page)),
  );

  check(
    'a page the owner has already clicked or typed on is not repainted',
    /if \(Alpine\.store\(['"]nav['"]\)\.active !== (\w+) \|\| _pageTouched\) return;/.test(consoleSource) &&
      /\[['"]click['"], ['"]keydown['"], ['"]input['"], ['"]change['"]\]/.test(consoleSource),
  );
  check(
    'signing out forgets every chat this browser kept',
    /await fetch\(['"]\/auth\/logout['"][\s\S]{0,400}await window\.NaotaChatFrame\.forget\(\)/.test(
      consoleSource,
    ),
  );

  const indexHtml = readRepoFile('dashboard/index.html');
  const chatCacheTagAt = indexHtml.indexOf('/static/chat-cache.js?v=');
  check(
    'index.html loads chat-cache.js ahead of app.js',
    chatCacheTagAt > 0 && chatCacheTagAt < indexHtml.indexOf('/static/app.js?v='),
  );

  const emDash = String.fromCharCode(0x2014);
  const enDash = String.fromCharCode(0x2013);
  for (const relPath of FILES_WITHOUT_LONG_DASH) {
    const text = readRepoFile(relPath);
    check(relPath + ' has no long dash', !text.includes(emDash) && !text.includes(enDash));
  }
}

async function main() {
  await testChatStore();
  await testStoredChats();
  await testPreloading();
  await testTurnEnd();
  await testPageCopies();
  testWiring();
}

main().then(
  () => {
    if (failedLabels.length) {
      console.log('\nFAIL - test_instant_ui: ' + failedLabels.length);
      process.exit(1);
    }
    console.log('\nOK - test_instant_ui: all pass');
  },
  (error) => {
    console.log('FAIL crashed: ' + ((error && error.stack) || error));
    process.exit(1);
  },
);
