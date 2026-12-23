// How the channel desk (dashboard/channel-desk.js) is joined to the Chatbot page: the host file
// that feeds it the page's helpers, the files the page loads, and what the server sends today.
// Run: node tests/js/test_channel_desk_wiring.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const ROOT = path.join(__dirname, '..', '..');
const dash = (name) => fs.readFileSync(path.join(ROOT, 'dashboard', name), 'utf8');
const VI = JSON.parse(dash('i18n/vi.json'));
const EN = JSON.parse(dash('i18n/en.json'));
const HTML = dash('index.html');
const PAGE = dash('conversations.js');
const DESK = dash('channel-desk.js');
const HOST = dash('channel-desk-host.js');

/* ---------- A page small enough to read ---------- */
class Node {
  constructor(tag, doc) {
    Object.assign(this, { tagName: tag.toUpperCase(), doc, kids: [], parent: null, attrs: {}, dataset: {}, hears: [], text: '',
      markup: '', value: '', checked: false, hidden: false, scrollTop: 0, offsetWidth: 300 });
    this.style = { setProperty() {} };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'disabled') this.disabled = true; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = String(v); }
  set innerHTML(v) { this.replaceChildren(); this.markup = String(v); }
  get innerHTML() { return this.markup; }
  get type() { return this.attrs.type || ''; }
  get textContent() { return this.text + this.kids.map((k) => k.textContent).join(''); }
  set textContent(v) { this.replaceChildren(); this.text = String(v); }
  append(...kids) { for (const k of kids) { k.remove(); k.parent = this; this.kids.push(k); } }
  replaceChildren(...kids) { for (const k of this.kids) k.parent = null; this.kids = []; this.text = ''; this.markup = ''; this.append(...kids); this.doc.settle(); }
  remove() { if (this.parent) { this.parent.kids = this.parent.kids.filter((k) => k !== this); this.parent = null; this.doc.settle(); } }
  contains(n) { for (; n; n = n.parent) if (n === this) return true; return false; }
  get isConnected() { return this.doc.body.contains(this); }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  is(sel) {
    return sel.split(',').some((s) => {
      const [, tag, attr, val] = /^([a-z]*)(?:\[([\w-]+)(?:="(.*)")?\])?$/.exec(s.trim());
      const have = attr === 'data-key' ? this.dataset.key : attr && this.getAttribute(attr);
      return (!tag || this.tagName === tag.toUpperCase()) && (!attr || (have != null && (val === undefined || have === val)));
    });
  }
  querySelectorAll(sel) { return this.all().filter((n) => n.is(sel)); }
  closest(sel) { for (let n = this; n; n = n.parent) if (n.is(sel)) return n; return null; }
  addEventListener(type, fn, capture) { this.hears.push({ type, fn, capture: !!capture }); }
  removeEventListener(type, fn) { this.hears = this.hears.filter((h) => h.type !== type || h.fn !== fn); }
  focus() { if (this.isConnected && !this.disabled) this.doc.activeElement = this; }
  setSelectionRange() {}
  getClientRects() { return [1]; }
  getBoundingClientRect() { return { top: 0 }; }
}
function fire(target, type) {
  const e = { type, target, preventDefault() {}, stopPropagation() {} };
  const chain = [];
  for (let n = target; n; n = n.parent) chain.push(n);
  chain.push(target.doc);
  for (const [list, capture] of [[[...chain].reverse(), true], [chain, false]]) {
    for (const n of list) for (const h of [...n.hears]) if (h.type === type && h.capture === capture) h.fn(e);
  }
}
const settle = async () => { for (let i = 0; i < 80; i += 1) await null; };

/* ---------- What the server sends today (shapes read off release 1.175.0) ---------- */
// GET /channels/accounts: one personal Zalo nick with a bot, one Page without, one Page with an error.
const SERVER_ACCOUNTS = [
  { id: 'a81f', account_key: 'zalo_personal:a81f', kind: 'account', channel: 'zalo_personal', channel_label: 'Zalo cá nhân',
    logo: 'zalo', mau: '#0068ff', label: 'Zalo Thư', external_id: '', tien_to_ten: '', token_set: true, meta: {},
    bot_id: 'bot_lan', bot_name: 'Lan', bot_icon: '', bot_enabled: true, bot_brain: 'brain', brain: '', state: 'running',
    loi: '', lan_cuoi: 1766400000, watch: true, ghi: true, so_hoi_thoai: 47, chua_doc: 2, nang_luc: { nhom: true },
    xoa_duoc: false, sua_duoc: false, no_bot: false },
  { id: 'p204', account_key: 'messenger:p204', kind: 'bot', channel: 'messenger', channel_label: 'Messenger', logo: 'messenger',
    mau: '#0084ff', label: 'Shop Áo Mưa', external_id: '1099', tien_to_ten: '', token_set: true, meta: {}, bot_id: '',
    bot_name: '', bot_icon: '', bot_enabled: false, bot_brain: '', brain: 'brain', bot_mot_tk: false, state: 'chua_gan', loi: '',
    lan_cuoi: 0, watch: null, ghi: false, so_hoi_thoai: 3, chua_doc: 0, nang_luc: {}, xoa_duoc: true, sua_duoc: true, no_bot: false },
  { id: 'p377', account_key: 'messenger:p377', kind: 'bot', channel: 'messenger', channel_label: 'Messenger', logo: 'messenger',
    mau: '#0084ff', label: 'Shop Dù', external_id: '2040', tien_to_ten: '', token_set: true, meta: {}, bot_id: '',
    bot_name: '', bot_icon: '', bot_enabled: false, bot_brain: '', brain: 'brain', bot_mot_tk: false, state: 'chua_gan',
    loi: 'token hết hạn', lan_cuoi: 0, watch: null, ghi: false, so_hoi_thoai: 0, chua_doc: 0, nang_luc: {}, xoa_duoc: true,
    sua_duoc: true, no_bot: true },
];
// GET /chatbots?brain= and one row of GET /conversations, with the fields the tab reads among many others.
const SERVER_BOTS = { ok: true, bots: [{ id: 'bot_lan', name: 'Lan', enabled: true, icon: '', brain: 'brain', accounts: ['a81f'] },
  { id: 'bot_minh', name: 'Minh', enabled: false, icon: '', brain: 'brain', accounts: [] }] };
const chatRow = (id, key, title, extra) => ({ id, channel: key.split(':')[0], channel_account_id: key, title, customer_name: '',
  external_chat_id: 'x' + id, chat_type: 'private', unread_count: 0, ai_allowed: 1, ai_pending: 0, who: 'ai', who_code: 'ai',
  bot_name: 'Lan', tags: [], draft: '', ...extra });

function world(over = {}) {
  const doc = { hears: [] };
  doc.settle = () => { if (doc.activeElement && !doc.body.contains(doc.activeElement)) doc.activeElement = doc.body; };
  doc.createElement = (tag) => new Node(tag, doc);
  doc.addEventListener = Node.prototype.addEventListener;
  doc.removeEventListener = Node.prototype.removeEventListener;
  doc.body = new Node('body', doc);
  doc.activeElement = doc.body;
  let timers = [];
  const box = { document: doc, console, encodeURIComponent, URLSearchParams, hears: [],
    setTimeout: (fn) => { timers.push(fn); return fn; },
    clearTimeout: (x) => { timers = timers.filter((y) => y !== x); },
    addEventListener(type, fn) { this.hears.push({ type, fn }); },
    removeEventListener(type, fn) { this.hears = this.hears.filter((h) => h.fn !== fn); } };
  box.window = box;
  const w = { doc, box, words: VI, calls: [], toasts: [], did: [], fail: {}, slow: '', hold: [], everyBrain: false,
    accounts: structuredClone(SERVER_ACCOUNTS), listOnPage: [], // listOnPage: what the page holds, empty before its first load
    chats: [chatRow(7, 'zalo_personal:a81f', 'Chị Hoa'), chatRow(8, 'zalo_personal:a81f', 'Nhóm sỉ', { chat_type: 'group', who: 'you', who_code: 'you' }),
      chatRow(9, 'messenger:p204', 'Anh Tư', { ai_allowed: 0, who: 'log', who_code: 'no_bot' })],
    waiting: { 'zalo_personal:a81f': 2 }, ...over };
  box.t = (key, vars) => {
    const one = vars && typeof vars.count === 'number' && w.words[key + (vars.count === 1 ? '.one' : '.other')];
    return (one || w.words[key] || key).replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? vars[k] : m));
  };
  box.NaotaInboxV5 = { whoSentence: (chat) => 'who:' + chat.who_code };
  vm.runInNewContext(DESK, box);
  vm.runInNewContext(HOST, box);
  w.host = box.NaotaChannelDeskHost;

  function serve(url, init) {
    const u = new URL(url, 'http://x');
    const form = init ? init.body.fields : null;
    const parts = u.pathname.split('/');
    if (u.pathname === '/chatbots') return structuredClone(SERVER_BOTS);
    if (u.pathname === '/channels/no-bot') return { ok: true, account_key: form.account_key, no_bot: form.on === '1' };
    if (parts[1] === 'channels') {
      const a = w.accounts.find((x) => x.id === decodeURIComponent(parts[3]));
      const bot = SERVER_BOTS.bots.find((b) => b.id === form.bot_id);
      Object.assign(a, { bot_id: bot ? bot.id : '', bot_name: bot ? bot.name : '', bot_enabled: !!bot });
      return { ok: true, bot_tat: '' };
    }
    if (init) { w.chats.find((c) => c.id === Number(parts[2])).ai_allowed = form.on === '1' ? 1 : 0; return { ok: true }; }
    // The server files chats under the account key and knows nothing of bare ids.
    const hit = w.chats.filter((c) => c.channel_account_id === u.searchParams.get('account_ids') && c.title.includes(u.searchParams.get('q') || ''));
    return { ok: true, items: structuredClone(hit), total: hit.length, who_counts: {}, facets: {} };
  }
  // The helper set of the Chatbot page, as conversations.js hands it to its tabs.
  w.page = {
    api: async (url, init) => {
      w.calls.push({ url, init });
      if (w.slow && url.includes(w.slow)) await new Promise((go) => w.hold.push(go));
      const bad = Object.keys(w.fail).find((k) => url.includes(k));
      if (bad) throw new Error(w.fail[bad]);
      return serve(url, init);
    },
    fd: (fields) => ({ fields: { ...fields } }),
    esc: (s) => String(s),
    ic: (name) => '<svg data-icon="' + name + '"></svg>',
    brain: () => 'brain',
    brainName: () => 'Shop Áo',
    toast: (text, undo) => w.toasts.push({ text, undo }),
    logo: (code, px) => '<img data-logo="' + code + '" width="' + px + '">',
    channel: (code) => ({ id: code, nhan: code === 'messenger' ? 'Messenger' : 'Zalo cá nhân', kind: code === 'messenger' ? 'bot' : 'account' }),
    channelName: (code) => (code === 'messenger' ? 'Messenger' : 'Zalo cá nhân'),
    avatar: (chat, name) => '<span class="hthoai-muc-anhdd2">' + name.charAt(0) + '</span>',
    accounts: () => w.listOnPage,
    youByAcc: () => w.waiting,
    allBrains: () => w.everyBrain,
    setAllBrains: async (on) => { w.everyBrain = !!on; },
    reloadAccounts: async () => {
      if (w.fail.accountList) throw new Error(w.fail.accountList);
      w.listOnPage = structuredClone(w.accounts);
      w.host.sync(); // the page tells the open tab after every load
    },
    accountCard: (account) => (w.card ? w.card(account) : doc.createElement('div')),
    addAccount: () => w.did.push('connect'),
    openBot: (id) => w.did.push('bot ' + id),
    openChat: (id) => w.did.push('chat ' + id),
  };
  w.pane = doc.createElement('div');
  doc.body.append(w.pane);
  w.open = async () => { w.host.open(w.pane, w.page); await settle(); };
  w.key = (key) => doc.body.all().find((n) => n.dataset.key === key);
  w.press = async (key) => {
    const n = w.key(key);
    assert(n, 'no control ' + key);
    n.focus();
    fire(n, 'pointerdown');
    fire(n, 'click');
    await settle();
  };
  w.set = async (key, value) => { const n = w.key(key); n.value = value; fire(n, n.type === 'search' ? 'input' : 'change'); await settle(); };
  w.timers = async () => { const due = timers; timers = []; due.forEach((fn) => fn()); await settle(); };
  w.release = async () => { w.hold.splice(0).forEach((go) => go()); await settle(); };
  w.rows = () => doc.body.all().filter((n) => n.attrs.class === 'chd-chat').map((n) => n.textContent);
  w.screen = () => doc.body.textContent;
  w.posts = (part) => w.calls.filter((c) => c.init && c.url.includes(part));
  w.gets = (part) => w.calls.filter((c) => !c.init && c.url.includes(part)).map((c) => c.url);
  return w;
}

const cases = [];
const it = (name, run) => cases.push({ name, run });

/* ---------- The files of the page ---------- */
it('the Chatbot page loads the desk, its host and both stylesheets before itself, and no longer the file they replace', () => {
  const group = /"hoithoai": \[([^\]]*)\]/.exec(HTML)[1];
  const at = (name) => group.indexOf('/static/' + name + '?v=');
  for (const name of ['channel-desk.css', 'channel-desk-host.css', 'channel-desk.js', 'channel-desk-host.js']) assert(at(name) >= 0, name);
  assert(at('channel-desk.js') < at('channel-desk-host.js') && at('channel-desk-host.js') < at('conversations.js'));
  assert(at('inbox-v5.css') < at('channel-desk.css') && at('channel-desk.css') < at('channel-desk-host.css'));
  assert(!HTML.includes('inbox-channels') && !PAGE.includes('NaotaInboxChannels'));
  assert(!fs.existsSync(path.join(ROOT, 'dashboard', 'inbox-channels.js')));
});
it('the page opens the desk on the Channels tab, tells it about each account load, closes it on leaving, and asks it for the tab number', () => {
  assert.match(PAGE, /if \(_tab === 'kenh'\) return openChannelDesk\(pane\);/);
  assert.match(PAGE, /window\.NaotaChannelDeskHost\.open\(pane, subPageContext\(\)\)/);
  assert.match(PAGE, /if \(_tab === 'kenh' && window\.NaotaChannelDeskHost\) window\.NaotaChannelDeskHost\.sync\(\);/);
  assert.match(PAGE, /window\.NaotaChannelDeskHost\.count\(_accounts\)/);
  // Leaving the tab and leaving the whole page both let go of the desk.
  assert.equal(PAGE.split('window.NaotaChannelDeskHost.close()').length - 1, 2);
  const tabDrawn = PAGE.slice(PAGE.indexOf('function drawTab()'), PAGE.indexOf('function heartbeat()'));
  assert(tabDrawn.indexOf('NaotaChannelDeskHost.close()') < tabDrawn.indexOf("pane.innerHTML = ''"));
  for (const helper of ['api', 'fd', 'ic', 'brain', 'toast', 'brainName', 'logo', 'channel', 'channelName', 'avatar', 'accounts',
    'youByAcc', 'allBrains', 'setAllBrains', 'reloadAccounts', 'accountCard', 'addAccount', 'openBot', 'openChat']) {
    const given = PAGE.slice(PAGE.indexOf('function subPageContext()'), PAGE.indexOf('async function loadWhoCounts()'));
    assert(new RegExp('\\b' + helper + ':').test(given), 'the page no longer gives ' + helper);
    assert(HOST.includes('page.' + helper + '('), 'the host no longer uses ' + helper);
  }
});
it('every word the desk and its host show is in both dictionaries; neither file keeps anything in the browser', () => {
  const used = new Set([...(DESK + HOST).matchAll(/'(chd\.[A-Za-z]+)'/g)].map((m) => m[1]));
  assert(used.size > 60);
  for (const key of used) for (const words of [VI, EN]) assert(key in words || key + '.other' in words, key);
  assert.deepEqual(Object.keys(VI).filter((k) => k.startsWith('chd.')), Object.keys(EN).filter((k) => k.startsWith('chd.')));
  assert(VI['ib.kn_jobs'] && EN['ib.kn_jobs'] && PAGE.includes("'ib.kn_jobs'"));
  // The file this replaces kept nothing in the browser either: there is no stored data to carry over.
  assert(!/localStorage|sessionStorage|indexedDB|document\.cookie/.test(DESK + HOST));
  assert(!/[\u2013\u2014]/.test(HOST + dash('channel-desk-host.css')));
});

/* ---------- What the server sends today ---------- */
it("today's account rows draw as they are: nick or Page, the A.I. on duty, waiting chats, the error, the tab number", async () => {
  const w = world();
  await w.open();
  const seen = w.screen();
  for (const text of ['Zalo Thư', 'Shop Áo Mưa', 'Shop Dù', '1 nick', '2 tài khoản', 'Lan đang trực', 'Chưa có A.I.', 'Không dùng A.I.',
    '2 chờ bạn', 'Lỗi: token hết hạn', 'Kênh của bộ não Shop Áo']) assert(seen.includes(text), text);
  // Shop Áo Mưa has no bot and no "not needed" mark; Shop Dù has an error.
  assert.equal(w.host.count(w.accounts), 2);
  assert.equal(w.host.count(null), 0);
  // Bots are asked for the open brain only (once at opening, once more when the first nick opens by itself).
  assert.deepEqual([...new Set(w.gets('/chatbots'))], ['/chatbots?brain=brain']);
  assert(w.gets('/chatbots').length <= 2);
  // A row the server sent without a key (never seen, but the page has always skipped it) is left out.
  w.accounts.push({ id: 'ghost', label: 'Không khoá', channel: 'messenger' });
  await w.page.reloadAccounts();
  assert(!w.screen().includes('Không khoá'));
});
it("the chats of a nick are asked for by its account key, and today's chat rows draw with who is handling them", async () => {
  const w = world();
  await w.open();
  await w.press('account:a81f');
  const asked = new URL(w.gets('/conversations?')[0], 'http://x').searchParams;
  assert.equal(asked.get('account_ids'), 'zalo_personal:a81f');
  assert.deepEqual([asked.get('limit'), asked.get('offset')], ['20', '0']);
  assert.equal(w.rows().length, 2);
  assert.match(w.rows()[0], /Chị Hoa.*Tin riêng.*who:ai/);
  assert.match(w.rows()[1], /Nhóm sỉ.*Nhóm.*who:you/);
  assert.equal(w.key('ai:7').attrs['aria-checked'], 'true');
  // The avatar and logo come from the page's own helpers, a new element each time.
  const avatars = w.doc.body.all().filter((n) => n.attrs.class === 'chdh-ava hthu-v5');
  assert.deepEqual(avatars.map((n) => n.innerHTML), ['<span class="hthoai-muc-anhdd2">C</span>', '<span class="hthoai-muc-anhdd2">N</span>']);
  assert(w.doc.body.all().some((n) => n.innerHTML === '<img data-logo="zalo_personal" width="24px">'));
  assert(w.doc.body.all().some((n) => n.innerHTML === '<svg data-icon="messages-square"></svg>'));
});
it('saving the A.I. on duty, the "not needed" mark and a chat switch reach the server as the forms it reads today', async () => {
  const w = world();
  await w.open();
  await w.press('account:p204');
  await w.set('bot', 'bot:bot_lan');
  await w.press('save');
  assert.deepEqual(w.posts('/channels/accounts/').map((c) => [c.url, c.init.method, c.init.body.fields]),
    [['/channels/accounts/p204/bot', 'POST', { bot_id: 'bot_lan' }]]);
  assert.match(w.toasts.at(-1).text, /A\.I\. trực đã được lưu/);
  await w.set('bot', 'off');
  await w.press('save');
  assert.deepEqual(w.posts('/channels/').slice(1).map((c) => [c.url, c.init.body.fields]),
    [['/channels/accounts/p204/bot', { bot_id: '' }], ['/channels/no-bot', { account_key: 'messenger:p204', on: '1' }]]);
  await w.press('account:a81f');
  await w.press('ai:7');
  assert.deepEqual(w.posts('/conversations/').map((c) => [c.url, c.init.body.fields]), [['/conversations/7/ai', { on: '0' }]]);
  assert.equal(typeof w.toasts.at(-1).undo, 'function');
  await w.press('chat:8');
  await w.press('connect');
  assert.deepEqual(w.did, ['chat 8', 'connect']);
});

/* ---------- Bug fixes that must hold ---------- */
it('a press acts exactly once however often the tab was opened and left', async () => {
  const w = world();
  for (let i = 0; i < 6; i += 1) { // the page draws every tab into the same pane
    await w.open();
    w.host.close();
    w.pane.replaceChildren();
  }
  await w.open();
  await w.open(); // drawn again without leaving first
  assert.equal(w.pane.kids.length, 1);
  assert.equal(w.box.hears.length, 1, 'one live desk listens for a language change');
  assert.equal(w.pane.hears.length + w.doc.hears.length + w.doc.body.hears.length, 0, 'nothing listens on a shared element');
  await w.press('connect');
  assert.deepEqual(w.did, ['connect']);
  await w.press('account:a81f');
  w.calls.length = 0;
  await w.press('ai:7');
  assert.equal(w.posts('/conversations/7/ai').length, 1);
  assert.equal(w.toasts.filter((x) => /cuộc chat này/.test(x.text)).length, 1); // the sentence of 1.177.0 names no chat
  await w.set('bot', 'bot:bot_minh');
  await w.press('save');
  assert.equal(w.posts('/channels/accounts/a81f/bot').length, 1);
  // Leaving lets go of everything, an open popup included.
  await w.press('bulk:messenger');
  assert.equal(w.doc.body.kids.length, 2);
  w.host.close();
  assert.equal(w.box.hears.length + w.doc.hears.length, 0);
  assert.deepEqual(w.doc.body.kids, [w.pane]);
  w.host.sync(); // a late load after leaving draws nothing
  assert.equal(w.pane.kids[0].kids.length, 0);
});
it('an account list that fails to load is not shown as "no channels yet"', async () => {
  const w = world({ fail: { accountList: 'mất mạng' } });
  await w.open();
  assert(!w.screen().includes(VI['chd.noAccounts']));
  assert(w.screen().includes(VI['chd.loading']));
  assert.match(w.toasts.at(-1).text, /Chưa tải được danh sách kênh: mất mạng/);
  w.fail = {};
  await w.page.reloadAccounts(); // the page's own timer tries again
  await settle(); // the first nick opens by itself and fetches its chats
  assert(w.screen().includes('Zalo Thư') && !w.screen().includes(VI['chd.loading']));
  // An account list that really is empty says so.
  const none = world({ accounts: [] });
  await none.open();
  assert(none.screen().includes(VI['chd.noAccounts']));
});
it('a chat list or bot list that fails is explained with a way to retry, never shown as empty', async () => {
  const w = world({ fail: { '/conversations?': 'máy chủ bận', '/chatbots': 'máy chủ bận' } });
  await w.open();
  await w.press('account:a81f');
  assert(w.screen().includes('Chưa tải được các cuộc chat: máy chủ bận'));
  assert(w.screen().includes('Chưa tải được danh sách bot: máy chủ bận'));
  assert(!w.screen().includes(VI['chd.noChats']) && !w.screen().includes(VI['chd.noBots']));
  w.fail = {};
  await w.press('chats-retry');
  assert.equal(w.rows().length, 2);
  await w.press('bots-retry');
  assert(!w.screen().includes('Chưa tải được danh sách bot'));
  // A background refresh that fails keeps the rows already on screen.
  w.fail = { '/conversations?': 'rớt mạng' };
  w.accounts[0].bot_enabled = false;
  await w.page.reloadAccounts();
  assert.equal(w.rows().length, 2);
  assert(!w.screen().includes('rớt mạng'));
});
it('an answer that arrives after a newer request is dropped', async () => {
  const w = world({ slow: 'zalo_personal' });
  await w.open();
  await w.press('account:a81f'); // this answer is held back
  await w.press('account:p204');
  assert.deepEqual(w.rows().map((r) => /Anh Tư/.test(r)), [true]);
  await w.release();
  assert.deepEqual(w.rows().map((r) => /Anh Tư/.test(r)), [true]);
  // Same for words typed while an older search is still on its way.
  const s = world({ slow: 'q=Hoa' });
  await s.open();
  await s.press('account:a81f');
  await s.set('chat-search', 'Hoa');
  await s.timers();
  await s.set('chat-search', 'sỉ');
  await s.timers();
  assert.deepEqual(s.rows().map((r) => /Nhóm sỉ/.test(r)), [true]);
  await s.release();
  assert.deepEqual(s.rows().map((r) => /Nhóm sỉ/.test(r)), [true]);
});

it('a page of chats that fails after a newer list has arrived neither wipes that list nor reports an error', async () => {
  const many = Array.from({ length: 45 }, (x, i) => chatRow(100 + i, 'zalo_personal:a81f', i === 44 ? 'Nhóm sỉ' : 'Khách ' + i));
  const w = world({ chats: many });
  await w.open();
  await w.press('account:a81f');
  w.slow = 'offset=20'; // the second page is on its way
  await w.press('next');
  assert.equal(w.hold.length, 1, 'the second page is still waiting');
  await w.set('chat-search', 'sỉ'); // the owner searches instead: asked later, answered first
  await w.timers();
  assert.deepEqual(w.rows().map((r) => /Nhóm sỉ/.test(r)), [true]);
  w.fail = { 'offset=20': 'rớt mạng' };
  await w.release(); // the older request now fails
  assert.deepEqual(w.rows().map((r) => /Nhóm sỉ/.test(r)), [true]);
  assert(!w.screen().includes('rớt mạng') && !w.screen().includes(VI['chd.noChats']));
  assert.equal(w.toasts.filter((x) => /rớt mạng/.test(x.text)).length, 0);
});

/* ---------- The account card and the other tabs ---------- */
it('a button on the account card does its job once and then the popup goes; the record tick leaves it open', async () => {
  const done = [];
  const w = world({ card: (account) => {
    const card = w.doc.createElement('div');
    for (const name of ['edit', 'delete']) {
      const button = w.doc.createElement('button');
      button.dataset.key = 'card-' + name;
      button.addEventListener('click', () => done.push(name + ' ' + account.id + (w.key('dialog-close') ? ' popup still open' : '')));
      card.append(button);
    }
    const tick = w.doc.createElement('input');
    tick.setAttribute('type', 'checkbox');
    tick.dataset.key = 'card-record';
    card.append(tick);
    return card;
  } });
  await w.open();
  await w.press('account:a81f');
  await w.press('details');
  assert(w.key('card-edit').closest('div[class="chdh-card hthu-v5"]'));
  await w.press('card-record');
  assert(w.key('dialog-close'), 'a tick is not a way out');
  await w.press('card-edit');
  await w.timers();
  assert(!w.key('dialog-close'));
  await w.press('details');
  await w.press('card-delete');
  await w.timers();
  assert.deepEqual(done, ['edit a81f popup still open', 'delete a81f popup still open']);
  await w.press('details');
  await w.press('bot-settings');
  assert.deepEqual(w.did, ['bot bot_lan']);
});
it('"every brain" goes through the page and the scope line follows; a language change redraws the one live desk', async () => {
  const w = world();
  await w.open();
  w.key('all').checked = true;
  fire(w.key('all'), 'change');
  await settle();
  assert.equal(w.everyBrain, true);
  assert(w.screen().includes(VI['chd.scopeAll']));
  w.words = EN;
  w.box.hears.forEach((h) => h.fn());
  assert(w.screen().includes(EN['chd.scopeAll']) && !w.screen().includes(VI['chd.connect']));
});

/* ---------- Given back to the customer after the review of batch 1 ---------- */
const shape = (n) => n.kids.map((k) => {
  const pic = k.all().find((x) => /data-icon="/.test(x.innerHTML));
  return pic ? /data-icon="([^"]+)"/.exec(pic.innerHTML)[1] : '.';
}).join(' ');
it('the first nick is open as soon as the list arrives, asked for by its account key, and the list side stays in front', async () => {
  const w = world();
  await w.open(); // the page held no accounts yet: the desk waits, then opens the first row itself
  assert.equal(w.key('account:a81f').attrs['aria-current'], 'true');
  assert.equal(w.key('account:p204').attrs['aria-current'], undefined);
  assert.deepEqual(w.gets('/conversations?').map((u) => new URL(u, 'http://x').searchParams.get('account_ids')), ['zalo_personal:a81f']);
  assert.equal(w.rows().length, 2);
  assert.equal(w.key('bot').value, 'bot:bot_lan');
  assert.equal(w.pane.all().find((n) => n.dataset.side).dataset.side, 'list'); // a phone still shows the list first
  // Coming back to the tab when the page already holds the list: open at once, nothing asked twice.
  w.calls.length = 0;
  await w.open();
  assert.equal(w.key('account:a81f').attrs['aria-current'], 'true');
  assert.equal(w.rows().length, 2);
  assert.deepEqual(w.gets('/chatbots'), ['/chatbots?brain=brain']);
  assert.equal(w.gets('/conversations?').length, 1);
});
it('a nick that was just removed hands over to the first row instead of showing "no chats yet"', async () => {
  const w = world();
  await w.open();
  await w.press('account:p204');
  assert.deepEqual(w.rows().map((r) => /Anh Tư/.test(r)), [true]);
  w.accounts = w.accounts.filter((a) => a.id !== 'p204');
  await w.page.reloadAccounts();
  await settle();
  assert.equal(w.key('account:p204'), undefined);
  assert.equal(w.key('account:a81f').attrs['aria-current'], 'true');
  assert.equal(w.rows().length, 2);
  assert(!w.screen().includes(VI['chd.noChats']) && !w.screen().includes(VI['chd.pick']));
  // An unsaved A.I. choice of another nick survives the hand-over.
  await w.press('account:p377');
  await w.set('bot', 'bot:bot_lan');
  await w.press('account:a81f');
  w.accounts = w.accounts.filter((a) => a.id !== 'a81f');
  await w.page.reloadAccounts();
  await settle();
  assert.equal(w.key('account:p377').attrs['aria-current'], 'true');
  assert.equal(w.key('bot').value, 'bot:bot_lan');
  assert(w.key('save'), 'the unsaved choice is still waiting to be saved');
});
it('the chat button carries the words "Vào chat"; the bulk dialog has the first bot chosen; each picture sits where it sat', async () => {
  const many = Array.from({ length: 45 }, (x, i) => chatRow(100 + i, 'zalo_personal:a81f', 'Khách ' + i));
  const w = world({ chats: many });
  w.accounts[0].loi = 'hết phiên';
  await w.open();
  assert.equal(w.key('chat:100').textContent, VI['chd.enterChat']);
  assert.equal(VI['chd.enterChat'], 'Vào chat');
  assert.equal(w.key('chat:100').attrs['aria-label'], 'Vào chat với Khách 0');
  assert.equal(shape(w.key('chat:100')), 'messages-square .');
  assert.equal(shape(w.key('bulk:messenger')), 'sparkles .');
  assert.equal(shape(w.key('details')), 'info . .'); // the red mark of an error is still the third piece
  assert.equal(shape(w.key('prev')), 'chevron-left .');
  assert.equal(shape(w.key('next')), '. chevron-right');
  const lines = () => w.doc.body.all().filter((n) => / chd-line$/.test(n.attrs.class || '')).map(shape);
  assert.deepEqual(lines(), ['brain .']);
  await w.set('bot', 'bot:bot_minh');
  assert.equal(shape(w.key('save')), 'check .');
  await w.press('details');
  assert.equal(shape(w.key('bot-settings')), 'settings .');
  await w.press('dialog-close');
  await w.press('bulk:messenger');
  assert.equal(w.key('bulk-bot').value, 'bot:bot_lan');
  assert.equal(w.key('bulk-bot').kids.length, SERVER_BOTS.bots.length); // no blank line to pick from
  assert.equal(shape(w.key('bulk-save')), 'check .');
  await w.press('bulk-save');
  assert.deepEqual(w.posts('/channels/accounts/').map((c) => [c.url, c.init.body.fields]),
    [['/channels/accounts/p204/bot', { bot_id: 'bot_lan' }]]);
  const none = world({ accounts: [] });
  await none.open();
  assert.deepEqual(none.doc.body.all().filter((n) => / chd-line$/.test(n.attrs.class || '')).map(shape), ['brain .', 'plug .', 'plug .']);
  for (const lang of [VI, EN]) assert(!('chd.bulkPick' in lang) && lang['chd.enterChat']);
});
it("every picture the desk asks for is a real drawing of the page's icon set, in the colour of the words around it", () => {
  const box = { console: { warn() {}, error() {}, log() {} } };
  box.window = box;
  box.document = { readyState: 'complete', addEventListener() {}, querySelectorAll: () => [] };
  vm.runInNewContext(dash('vendor/lucide-icons.js'), box);
  vm.runInNewContext(dash('icons.js'), box);
  const w = world();
  w.page.ic = (name) => box.ic(name);
  let ports = null;
  w.box.NaotaChannelDesk = { mount: (host, given) => { ports = given; return { refresh() {}, destroy() {} }; }, countAttention: () => 0 };
  w.host.open(w.pane, w.page);
  const blank = box.ic('no-such-picture-at-all').replace(/^<svg[^>]*>/, '');
  const asked = [...DESK.matchAll(/\bicon\('([a-z-]+)'\)/g)].map((m) => m[1]);
  const names = ['plus', 'back', 'chat', 'brain', 'sparkles', 'plug', 'check', 'info', 'chevron-left', 'chevron-right', 'settings'];
  assert.deepEqual([...new Set(asked)].sort(), [...names].sort());
  const seen = new Set();
  for (const name of names) {
    const first = ports.icon(name);
    assert.notEqual(first, ports.icon(name), name + ': a new element each time');
    const drawing = first.innerHTML.replace(/^<svg[^>]*>/, '');
    assert(/<(path|circle|line|rect|polyline|polygon|ellipse)\b/.test(drawing) && drawing !== blank, name + ' draws nothing');
    assert(/currentColor/.test(first.innerHTML), name);
    assert(!/(stroke|fill)="(?!none|currentColor)/.test(first.innerHTML), name + ' has a fixed colour');
    seen.add(drawing);
  }
  assert.equal(seen.size, names.length, 'eleven different pictures');
  w.host.close();
  // The glue stylesheet lets the drawing fill the box the desk sizes, and the page loads fresh copies of what changed.
  assert.match(dash('channel-desk-host.css'), /\.chd-scope \.chd-icon > \.chdh-icon > svg \{ width: 100%; height: 100%; \}/);
  assert.match(dash('channel-desk.css'), /\.chd-scope \.chd-icon > \* \{ width: 1\.45em; height: 1\.45em; \}/);
});

it('chat picture: the box around it is as large as the picture the page draws', () => {
  // The page's picture is 36px whatever the desk's own box is; a smaller box would let it lean on the name.
  const host = dash('channel-desk-host.css');
  const box = /\.chdh-box \.chd-avatar \{ width: (\d+)px; height: (\d+)px;/.exec(host);
  const picture = /\.chdh-box \.chdh-ava \.hthoai-muc-anhdd2 \{ width: (\d+)px; height: (\d+)px;/.exec(host);
  assert(box && picture, 'both rules are there');
  assert.deepEqual([box[1], box[2]], [picture[1], picture[2]]);
});

it('account card in the details box: names and sentences wrap, and the shared look stays untouched', () => {
  const host = dash('channel-desk-host.css');
  const start = host.indexOf('/* The account card inside the details box.');
  const part = host.slice(start, host.indexOf('/* The desk sizes the box around each picture', start)).replace(/\/\*[\s\S]*?\*\//g, '');
  assert(start > 0 && part.length > 0);
  // Every rule stays under the details box: the same card is drawn elsewhere on the page.
  for (const m of part.matchAll(/(^|[{}])\s*([^{}@]+?)\s*\{/g)) assert(m[2].startsWith('.chdh-card'), m[2]);
  assert.match(part, /\.hthoai-tk-tde strong \{[^}]*white-space: normal/);
  assert.match(part, /\.hthoai-tk-phu span \{ display: inline;/);
  assert.match(part, /pointer: coarse[\s\S]*min-height: 44px/);
  // The classes named above are the ones the page really draws.
  const card = PAGE.slice(PAGE.indexOf('function accountCard(account)'));
  for (const cls of new Set([...part.matchAll(/\.(hthoai-[a-z0-9-]+|bot-trthai|s-btn-ghost)/g)].map((m) => m[1]))) assert(card.includes(cls), cls);
});

(async () => {
  let red = 0;
  for (const c of cases) {
    try {
      await c.run();
      console.log('ok   ' + c.name);
    } catch (e) {
      red += 1;
      console.log('FAIL ' + c.name + '\n     ' + String(e.stack).split('\n').slice(0, 10).join('\n     '));
    }
  }
  console.log(`${cases.length - red}/${cases.length} green`);
  process.exitCode = red ? 1 : 0;
})();
