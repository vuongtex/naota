// The Channels and Statistics tabs of the Chatbot page (inbox-channels.js, inbox-stats.js) after the owner leaves a
// tab and comes back: one press still does its job once. The page keeps one box for every tab, so whatever a tab
// listens to must go away with the tab. Also here: a slow or failed answer never replaces a newer one.
//
//     node tests/js/test_inbox_tab_reopen.js
const fs = require('fs');
const path = require('path');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const read = (f) => fs.readFileSync(path.join(__dirname, '../../dashboard', f), 'utf8');
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((resolve) => setImmediate(resolve));
};

// An element: writing innerHTML throws the old children away, asking for a selector gives the same child until then.
function element() {
  let html = '';
  let children = {};
  const listeners = {};
  return {
    listeners,
    dataset: {},
    classList: { toggle() {}, contains: () => false },
    style: {},
    get innerHTML() {
      return html;
    },
    set innerHTML(value) {
      html = value;
      children = {};
    },
    addEventListener: (type, fn) => (listeners[type] = listeners[type] || []).push(fn),
    querySelector: (sel) => (children[sel] = children[sel] || element()),
    querySelectorAll: () => [],
    get firstElementChild() {
      return html ? (children.first = children.first || element()) : null;
    },
    contains: () => true,
    children: () => Object.values(children),
    focus() {},
  };
}
// The event reaches whatever is on screen now: the box itself and the children it holds.
function press(box, type, event) {
  const heard = [];
  const collect = (el) => {
    heard.push(...(el.listeners[type] || []));
    el.children().forEach(collect);
  };
  collect(box);
  heard.forEach((fn) => fn(event));
}

const overlays = [];
const document = {
  createElement: () => element(),
  body: { contains: () => true, appendChild: (el) => overlays.push(el) },
};
let store = {};
const window = {
  t: (k, v) => k + (v ? '#' + Object.values(v).join() : ''),
  localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => (store[k] = v), removeItem() {} },
};
for (const file of ['inbox-channels.js', 'inbox-stats.js']) {
  new Function('window', 'document', 'localStorage', 'confirm', read(file))(window, document, window.localStorage, () => true);
}

const calls = [];
let chatsAnswer = null; // a test may take over the answers to GET /conversations?...
const ctx = {
  esc: (s) => String(s == null ? '' : s),
  ic: () => '',
  fd: (o) => o,
  logo: () => '',
  brain: () => 'b',
  brainName: () => 'b',
  channel: () => ({ kind: 'bot' }),
  channelName: (c) => c,
  avatar: () => '',
  accounts: () => [
    { id: 'a', account_key: 'zalo:a', channel: 'zalo', label: 'A', bot_id: 'bot1', bot_name: 'Bot' },
    { id: 'b', account_key: 'zalo:b', channel: 'zalo', label: 'B', bot_id: 'bot1', bot_name: 'Bot' },
  ],
  youByAcc: () => ({}),
  allBrains: () => false,
  reloadAccounts: async () => {},
  toast() {},
  goWho: () => calls.push('goWho'),
  api: async (url, opt) => {
    calls.push((opt && opt.method ? opt.method + ' ' : '') + url);
    if (url.startsWith('/conversations?') && chatsAnswer) return chatsAnswer(url);
    if (url.startsWith('/conversations?')) return { items: [{ id: 7, title: 'Khách', ai_allowed: true }], total: 1 };
    return {};
  },
};
const button = (cls, dataset) => {
  const el = { dataset: dataset || {}, classList: { contains: (c) => c === cls }, closest: (s) => (s === 'button' ? el : null) };
  return { target: el };
};

(async () => {
  const box = element();
  const channels = window.NaotaInboxChannels;
  const stats = window.NaotaInboxStats;

  // Channels, then Statistics, then Channels again.
  channels.render(box, ctx);
  await settle();
  box.innerHTML = '';
  stats.render(box, ctx);
  await settle();
  box.innerHTML = '';
  channels.render(box, ctx);
  await settle();

  calls.length = 0;
  press(box, 'click', button('ib-tg', { id: '7' }));
  await settle();
  check(
    'the A.I. switch of a chat is sent once after coming back to the tab',
    calls.filter((c) => c === 'POST /conversations/7/ai').length === 1,
  );
  press(box, 'click', button('kn-bulk', { ch: 'zalo' }));
  check('"put an A.I. on several" opens one window, not one per visit', overlays.length === 1);

  // Statistics again: the tile that opens "Needs you".
  box.innerHTML = '';
  stats.render(box, ctx);
  await settle();
  calls.length = 0;
  press(box, 'click', { target: { closest: (s) => (s === '[data-go]' ? { dataset: { go: 'you' } } : null) } });
  check('the "waiting for you" tile opens the list once', calls.join() === 'goWho');

  // The chat list: the answer to an earlier page fails after the newer one has arrived.
  box.innerHTML = '';
  channels.render(box, ctx);
  await settle();
  const asked = [];
  chatsAnswer = () => new Promise((resolve, reject) => asked.push({ resolve, reject }));
  press(box, 'click', button('kn-pg', { pg: '1' }));
  press(box, 'click', button('kn-pg', { pg: '2' }));
  asked[1].resolve({ items: [{ id: 9, title: 'Newest' }], total: 60 });
  await settle();
  asked[0].reject(new Error('net'));
  await settle();
  const list = box.querySelector('.kn-list');
  const lists = [list, ...box.children().map((c) => c.querySelector('.kn-list'))].map((l) => l.innerHTML).join('');
  check('a late failure does not wipe the list that arrived', /Newest/.test(lists));

  // The list could not be read at all: say that, never "no chats here".
  asked.length = 0;
  press(box, 'click', button('kn-pg', { pg: '0' }));
  asked[0].reject(new Error('net'));
  await settle();
  const after = [list, ...box.children().map((c) => c.querySelector('.kn-list'))].map((l) => l.innerHTML).join('');
  check('a list that failed to load says so', /sess\.load_err/.test(after) && !/ib\.kn_no_chats/.test(after));
  chatsAnswer = null;
  press(box, 'click', button('kn-again', {}));
  await settle();
  const again = [list, ...box.children().map((c) => c.querySelector('.kn-list'))].map((l) => l.innerHTML).join('');
  check('and the button next to it reads the list again', /Khách/.test(again));

  // Statistics: two periods picked quickly, the first answer is the slow one.
  box.innerHTML = '';
  const waiting = [];
  const slowCtx = Object.assign({}, ctx, {
    api: (url) => (url.startsWith('/conversations/insights') ? new Promise((r) => waiting.push({ url, r })) : ctx.api(url)),
  });
  stats.render(box, slowCtx);
  await settle();
  const accountSel = box.querySelector('.st-accsel');
  accountSel.value = 'zalo:b';
  accountSel.onchange();
  waiting[1].r({ account: 'zalo:b', accounts: [], now: { ai: 222 } });
  await settle();
  waiting[0].r({ account: '', accounts: [], now: { ai: 111 } });
  await settle();
  const shown = box.querySelector('.st-body').innerHTML;
  check('a slow answer for the earlier choice does not replace the numbers on screen', /222/.test(shown) && !/111/.test(shown));
  check('and the account picked stays picked', store['naota.stats.account'] === 'zalo:b');

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
