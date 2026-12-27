/* node tests/js/test_channel_desk.js : drives the public surface through a tiny fake page and server. */
'use strict';
require('./_sample_words.js');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');
// The desk's files live in dashboard/; its words are the chd.* entries of the two dictionaries.
const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const words = (lang) => {
  const all = JSON.parse(fs.readFileSync(path.join(DASHBOARD, 'i18n', lang + '.json'), 'utf8'));
  return JSON.stringify(Object.fromEntries(Object.entries(all).filter(([key]) => key.startsWith('chd.'))));
};
const read = (name) => {
  const lang = /^channel-desk\.(vi|en)\.json$/.exec(name);
  return lang ? words(lang[1]) : fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
};
const SOURCE = read('channel-desk.js');
const WORDS = { vi: JSON.parse(read('channel-desk.vi.json')), en: JSON.parse(read('channel-desk.en.json')) };

/* ---------- Fake page ---------- */
class Node {
  constructor(tag, doc) {
    Object.assign(this, { tagName: tag.toUpperCase(), doc, kids: [], parent: null, attrs: {}, dataset: {}, hears: [], text: '',
      value: '', checked: false, hidden: false, scrollTop: 0, offsetWidth: 300, vars: {}, selectionStart: 0 });
    this.style = { setProperty: (k, v) => { this.vars[k] = v; } };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'disabled') this.disabled = true; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  get type() { return this.attrs.type || ''; }
  get textContent() { return this.text + this.kids.map((k) => k.textContent).join(''); }
  set textContent(v) { this.replaceChildren(); this.text = String(v); }
  append(...kids) { for (const k of kids) { k.remove(); k.parent = this; this.kids.push(k); } }
  replaceChildren(...kids) { for (const k of this.kids) k.parent = null; this.kids = []; this.text = ''; this.append(...kids); this.doc.settle(); }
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
  getBoundingClientRect() { return { top: this.attrs.class === 'chd-chats' ? 200 - this.parent.scrollTop : 0 }; }
}
function fire(target, type, extra) {
  let halted = false;
  const e = { type, target, preventDefault() {}, stopPropagation() { halted = true; }, ...extra };
  const chain = [];
  for (let n = target; n; n = n.parent) chain.push(n);
  chain.push(target.doc);
  for (const [list, capture] of [[[...chain].reverse(), true], [chain, false]]) {
    for (const n of list) {
      for (const h of [...n.hears]) if (h.type === type && h.capture === capture) h.fn(e);
      if (halted) return;
    }
  }
}
function makeDocument() {
  const doc = { hears: [] };
  doc.settle = () => { if (doc.activeElement && !doc.body.contains(doc.activeElement)) doc.activeElement = doc.body; };
  doc.createElement = (tag) => new Node(tag, doc);
  doc.addEventListener = Node.prototype.addEventListener;
  doc.removeEventListener = Node.prototype.removeEventListener;
  doc.body = new Node('body', doc);
  doc.activeElement = doc.body;
  return doc;
}

/* ---------- Fake app: server, clock, ports ---------- */
const settle = async () => { for (let i = 0; i < 60; i += 1) await null; };
const acc = (id, channel, label, bot, extra) => ({ id, account_key: channel + ':' + id, channel, label, bot_id: bot ? bot.id : null,
  bot_name: bot ? bot.name : '', bot_enabled: bot ? bot.enabled : false, no_bot: false, loi: '', ...extra });

function setup(over = {}) {
  const doc = makeDocument();
  let now = 0;
  let timers = [];
  const box = { document: doc, console, encodeURIComponent, hears: [],
    setTimeout: (fn, ms) => { timers.push({ fn, at: now + ms }); return timers[timers.length - 1]; },
    clearTimeout: (x) => { timers = timers.filter((y) => y !== x); },
    addEventListener(type, fn) { this.hears.push(fn); },
    removeEventListener(type, fn) { this.hears = this.hears.filter((h) => h !== fn); } };
  box.window = box;
  const app = { doc, box, words: WORDS.vi, calls: [], toasts: [], did: [], hold: [], fail: {}, wait: {},
    bots: [{ id: 'b1', name: 'Lan', enabled: true }, { id: 'b2', name: 'Minh', enabled: true }],
    brain: { id: 'main', name: 'Shop Áo', all: false }, chats: [], ...over };
  box.t = (key, vars) => {
    const one = vars && typeof vars.count === 'number' && app.words[key + (vars.count === 1 ? '.one' : '.other')];
    return (one || app.words[key] || key).replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? vars[k] : m));
  };
  vm.runInNewContext(SOURCE, box);
  app.desk = box.NaotaChannelDesk;
  app.accounts = app.accounts || [acc('z1', 'zalo', 'Zalo Thư', app.bots[0])];
  app.shown = app.late ? null : structuredClone(app.accounts); // late: the first load has not come back yet

  function serve(method, url, form) {
    const u = new URL(url, 'http://x');
    const bad = Object.keys(app.fail).find((k) => (method + ' ' + url).includes(k));
    if (bad) throw new Error(app.fail[bad]);
    const parts = u.pathname.split('/');
    if (u.pathname === '/chatbots') return { bots: app.bots.filter((b) => !b.far).map((b) => ({ ...b })) };
    if (u.pathname === '/channels/no-bot') { app.accounts.find((a) => a.account_key === form.account_key).no_bot = form.on === '1'; return {}; }
    if (parts[1] === 'channels') {
      const a = app.accounts.find((x) => x.id === decodeURIComponent(parts[3]));
      const old = app.bots.find((b) => b.id === a.bot_id);
      const next = app.bots.find((b) => b.id === form.bot_id);
      if (next && !app.neverWakes) next.enabled = true;
      Object.assign(a, { bot_id: next ? next.id : null, bot_name: next ? next.name : '' });
      const alone = old && old !== next && !app.accounts.some((x) => x.bot_id === old.id);
      if (alone) old.enabled = false;
      return { bot_tat: alone ? old.name : '' };
    }
    if (method === 'POST') { app.chats.find((c) => c.id === Number(parts[2])).ai_allowed = form.on === '1'; return {}; }
    const from = Number(u.searchParams.get('offset'));
    const hit = app.chats.filter((c) => c.account === u.searchParams.get('account_ids') && (c.title || '').includes(u.searchParams.get('q')));
    const page = { items: structuredClone(hit.slice(from, from + Number(u.searchParams.get('limit')))) };
    return from ? page : { ...page, total: hit.length }; // later pages omit the total, as the contract allows
  }
  app.ports = {
    api: async (method, url, form) => {
      app.calls.push({ method, url, form });
      if (app.slow && url.includes(app.slow)) await new Promise((go) => app.hold.push(go));
      return serve(method, url, form);
    },
    toast: (text, undo) => app.toasts.push({ text, undo }),
    accounts: () => app.shown,
    reloadAccounts: async () => {
      if (app.fail.reload) throw new Error(app.fail.reload);
      for (const a of app.accounts) { const b = app.bots.find((x) => x.id === a.bot_id); a.bot_enabled = !!b && b.enabled; }
      app.shown = structuredClone(app.accounts.filter((a) => app.brain.all || !a.far));
    },
    waiting: () => app.wait,
    brain: () => app.brain,
    setAllBrains: async (on) => { app.brain = { ...app.brain, all: on }; },
    channel: (code) => ({ zalo: { name: 'Zalo cá nhân', logo: doc.createElement('img'), personal: true },
      page: { name: 'Facebook Page', logo: doc.createElement('img'), personal: false } })[code],
    avatar: () => doc.createElement('img'),
    handler: (c) => ({ text: c.ai_allowed ? 'A.I. đang lo' : 'Bạn đang lo', color: '#123456' }),
    icon: (name) => { const n = doc.createElement('svg'); n.attrs['data-icon'] = name; return n; },
    accountCard: (a) => (app.card ? app.card(a) : doc.createElement('div')),
    connect: () => app.did.push('connect'),
    openChat: (c) => app.did.push('chat ' + c.id),
    openBot: (id) => app.did.push('bot ' + id),
  };
  app.host = doc.createElement('div');
  doc.body.append(app.host);
  app.tab = app.desk.mount(app.host, app.ports);
  app.key = (key) => doc.body.all().find((n) => n.dataset.key === key);
  app.text = (cls) => doc.body.all().filter((n) => (n.attrs.class || '').split(' ').includes(cls)).map((n) => n.textContent).join(' | ');
  app.press = async (key) => {
    const n = app.key(key);
    assert(n, 'no control ' + key);
    assert(!n.disabled, key + ' is disabled');
    n.focus();
    fire(n, 'pointerdown');
    fire(n, 'click');
    await settle();
  };
  app.set = async (key, value) => { const n = app.key(key); if (typeof value === 'boolean') n.checked = value; else n.value = value; n.focus(); fire(n, n.type === 'search' ? 'input' : 'change'); await settle(); };
  app.tick = async (ms) => { now += ms; const due = timers.filter((x) => x.at <= now); timers = timers.filter((x) => x.at > now); due.forEach((x) => x.fn()); await settle(); };
  app.rows = () => doc.body.all().filter((n) => n.attrs.class === 'chd-chat').length;
  /** ['key'] presses it, ['key', value] fills it, a number lets that many ms pass. */
  app.run = async (...steps) => { for (const x of steps) await (x >= 0 ? app.tick(x) : x.length > 1 ? app.set(...x) : app.press(x[0])); };
  app.save = async (choice) => { await app.set('bot', choice); await app.press('save'); };
  app.pressFailing = async (key, fail) => { app.fail = fail; await app.press(key); app.fail = {}; };
  app.speak = (words) => { app.words = words; box.hears.forEach((fn) => fn()); };
  app.undo = async () => { app.last().undo(); await settle(); };
  app.release = async () => { app.hold.splice(0).forEach((go) => go()); await settle(); };
  app.said = () => app.last().text;
  app.list = (rows) => { app.shown = rows; app.tab.refresh(); }; // the app got a new account list
  app.gets = () => app.calls.filter((c) => c.url.startsWith('/conversations?')).length;
  app.last = () => app.toasts[app.toasts.length - 1];
  app.sent = (part) => app.calls.filter((c) => c.method === 'POST' && c.url.includes(part)).map((c) => c.form);
  return app;
}
async function open(key, over) {
  const s = setup(over);
  await s.press(key);
  return s;
}
/** Pairs of [seen, wanted]; a pattern is matched, anything else must be equal. */
const check = (...pairs) => pairs.forEach(([got, want]) => (want instanceof RegExp ? assert.match(got, want) : assert.equal(got, want)));
const manyChats = (n, account = 'z1') => Array.from({ length: n }, (_, i) => ({ id: i + 1, account, title: 'Khách ' + (i + 1), chat_type: 'user', ai_allowed: true }));
const threePages = () => [acc('p1', 'page', 'Page A', { id: 'b1', name: 'Lan', enabled: true }), acc('p2', 'page', 'Page B', null, { no_bot: true }), acc('p3', 'page', 'Page C', null)];
/** Icon names among a control's children, '.' for anything else: 'check .' means the picture comes before the words. */
const shape = (n) => n.kids.map((k) => {
  const pic = k.all().find((x) => x.attrs['data-icon']);
  return pic ? (check([k.attrs.class, 'chd-icon'], [k.attrs['aria-hidden'], 'true']), pic.attrs['data-icon']) : '.';
}).join(' ');

/* ---------- Cases ---------- */
const cases = [];
const it = (name, run) => cases.push({ name, run });

it('8.1, 2c: only a place with no bot and no "not needed" mark, or an error, needs the owner', async () => {
  const s = setup({ accounts: threePages() });
  check([s.desk.countAttention(s.accounts), 1], [s.desk.countAttention([{ ...s.accounts[1], loi: 'mất kết nối' }]), 1]);
  check([s.desk.countAttention([{ ...s.accounts[0], bot_enabled: false }]), 0], [s.desk.countAttention(null), 0]);
});
it('2a, 2b, 2g: groups with real names and counts, bulk button from two places up; each row tells its state, waiting and error', async () => {
  const s = setup({ accounts: [...threePages(), acc('z1', 'zalo', 'Nick 1', { id: 'b2', name: 'Minh', enabled: false }, { loi: 'hết phiên' })], wait: { 'page:p1': 3 } });
  check([s.text('chd-group-head'), /Facebook Page3 tài khoản.*Zalo cá nhân1 nick/], [s.key('account:p1').textContent, /Lan đang trực.*3 chờ bạn/]);
  check([s.key('account:p2').textContent, /Không dùng A\.I\./], [s.key('account:p3').textContent, /Chưa có A\.I\./]);
  check([s.key('account:z1').textContent, /Minh đang nghỉ.*hết phiên/], [s.key('account:z1').kids[0].attrs.class, /is-bad/]);
  check([s.key('account:p3').kids[0].attrs.class, /is-need/], [s.text('chd-attention'), /^2 nơi/], [!!s.key('bulk:page'), true], [s.key('bulk:zalo'), undefined]);
});
it('8.4, 2d: search ignores accents and covers nick, channel and bot; says when nothing fits', async () => {
  const s = setup({ accounts: [acc('z1', 'zalo', 'Zalo Thư', null), ...threePages()] });
  for (const [typed, seen, gone] of [['zalo thu', 'z1', 'p1'], ['lan', 'p1', 'p2'], ['FACEBOOK', 'p2', 'z1']]) {
    await s.set('search', typed);
    check([!!s.key('account:' + seen), true], [s.key('account:' + gone), undefined]);
  }
  await s.set('search', 'zzz');
  check([s.text('chd-note'), /Không tìm thấy nick hay Page nào như vậy/], [s.desk.filterAccounts([{ label: 'Áo Đẹp' }], 'ao dep', () => '').length, 1]);
});
it('2e, 2f: connect button; scope is always named and can be widened', async () => {
  const s = setup({ accounts: [acc('z1', 'zalo', 'Nick 1', null), acc('z2', 'zalo', 'Nick xa', null, { far: true })] });
  s.shown = s.shown.slice(0, 1);
  s.tab.refresh();
  check([s.host.textContent, /bộ não Shop Áo/]);
  await s.run(['connect'], ['all', true]);
  check([s.did.join(), 'connect'], [!!s.key('account:z2'), true], [s.host.textContent, /Kênh của mọi bộ não/]);
});
it('3a, 3b: unsaved bar appears only on change, survives a visit elsewhere, cancel clears it', async () => {
  const s = await open('account:p1', { accounts: threePages() });
  check([s.key('bot').value, 'bot:b1'], [s.key('save'), undefined]);
  await s.set('bot', 'bot:b2');
  check([!!s.key('save'), true]);
  await s.press('account:p2');
  check([s.key('save'), undefined], [s.key('account:p1').textContent, /Chưa lưu/]);
  await s.press('account:p1');
  check([s.key('bot').value, 'bot:b2']);
  await s.press('cancel');
  check([s.key('save'), undefined], [s.key('bot').value, 'bot:b1'], [s.sent('/bot').length, 0]);
});
it('8.2, 3c: Lan to Minh tells Lan was turned off; undo puts Lan back', async () => {
  const s = await open('account:z1');
  await s.save('bot:b2');
  check([s.said(), /A\.I\. trực đã được lưu\. Lan không còn trực nơi nào/], [s.accounts[0].bot_id, 'b2'], [s.sent('no-bot').length, 0]);
  check([s.doc.activeElement, s.key('bot')]);
  await s.undo();
  check([s.accounts[0].bot_id, 'b1'], [s.bots[0].enabled, true], [s.said(), /A\.I\. trực đã được lưu\. Minh không còn/], [s.key('bot').value, 'bot:b1']);
  s.neverWakes = true; // the owner must hear when the server leaves the old bot paused
  await s.save('bot:b2');
  await s.undo();
  check([s.said(), /Lan đang nghỉ/]);
});
it('6a: "not used" and "none yet" both remove the bot and write the mark; undo lifts the mark', async () => {
  const s = await open('account:a/1', { accounts: [acc('a/1', 'zalo', 'Nick', { id: 'b1', name: 'Lan', enabled: true })] });
  await s.save('off');
  check([s.calls.find((c) => c.method === 'POST').url, '/channels/accounts/a%2F1/bot'], [s.sent('/bot')[0].bot_id, '']);
  check([s.sent('no-bot')[0].account_key, 'zalo:a/1'], [s.sent('no-bot')[0].on, '1']);
  await s.undo();
  check([s.accounts[0].no_bot, false], [s.accounts[0].bot_id, 'b1']);
  await s.save('none');
  check([s.sent('no-bot').pop().on, '0'], [s.accounts[0].bot_id, null]);
});
it('3b: a save that fails half way reports it, shows the truth and can be pressed again', async () => {
  const s = await open('account:z1');
  await s.set('bot', 'off');
  await s.pressFailing('save', { 'no-bot': 'máy chủ bận' });
  check([s.said(), /Chưa lưu xong: máy chủ bận/], [s.last().undo, undefined], [s.key('account:z1').textContent, /Chưa có A\.I\./]);
  await s.press('save');
  check([s.accounts[0].no_bot, true]);
  await s.set('bot', 'bot:b2');
  await s.pressFailing('save', { reload: 'mất mạng' }); // saved, only the list is stale
  check([s.said(), /đã được lưu\..*chưa tải lại được: mất mạng/]);
});
it('3d: a bot from another brain stays in the choice', async () => {
  const far = { id: 'x9', name: 'Hoa', enabled: true, far: true };
  const s = await open('account:z1', { bots: [{ id: 'b1', name: 'Lan', enabled: true }, far], accounts: [acc('z1', 'zalo', 'Nick', far)] });
  assert.deepEqual(s.key('bot').kids.map((o) => o.value), ['none', 'off', 'bot:x9', 'bot:b1']);
  check([s.key('bot').textContent, /Hoa \(bộ não khác\)/], [s.key('bot').value, 'bot:x9'], [s.key('save'), undefined]);
});
it('3e, 7a: card buttons run even when they halt the event, then the dialog closes and focus returns', async () => {
  const s = setup({ accounts: [acc('z1', 'zalo', 'Nick', { id: 'b1', name: 'Lan', enabled: true }, { loi: 'hết phiên' })] });
  s.card = () => {
    const [card, edit] = ['div', 'button'].map(s.doc.createElement);
    edit.dataset.key = 'edit';
    edit.addEventListener('click', (e) => { assert(edit.isConnected); s.did.push('edit'); e.stopPropagation(); });
    card.append(edit);
    return card;
  };
  await s.press('account:z1');
  assert(s.key('details').all().some((n) => n.attrs['aria-label'] === 'Có lỗi'));
  await s.run(['details'], ['edit']);
  assert.deepEqual(s.did, ['edit']);
  await s.tick(0);
  check([s.key('edit'), undefined], [s.doc.activeElement, s.key('details')], [s.tab.openDetails('z1'), true]);
  await s.press('bot-settings');
  check([s.did.join(), 'edit,bot b1'], [s.tab.openDetails('nope'), false]);
});
it('4a: a chat row shows first non-empty name, kind, who handles it and opens the chat', async () => {
  const s = setup({ chats: [{ id: 7, account: 'z1', title: ' ', customer_name: 'Chị Hà', chat_type: 'user', ai_allowed: true },
    { id: 8, account: 'z1', title: 'Nhóm sỉ', chat_type: 'group', ai_allowed: false }] });
  await s.press('account:z1');
  check([s.text('chd-chat'), /Chị HàTin riêngA\.I\. đang lo.*\|.*Nhóm sỉNhómBạn đang lo/], [s.key('ai:7').attrs['aria-checked'], 'true']);
  assert(s.host.all().some((n) => n.vars['--chd-dot'] === '#123456'));
  await s.press('chat:8');
  assert.deepEqual(s.did, ['chat 8']);
});
it('4b, 4c: approve a pending call; switch and undo', async () => {
  const s = await open('account:z1', { chats: [{ id: 8, account: 'z1', title: 'Nhóm sỉ', chat_type: 'group', ai_allowed: false, ai_pending: true }] });
  await s.press('allow:8');
  check([s.sent('/8/ai')[0].on, '1'], [s.key('allow:8'), undefined], [s.key('ai:8').attrs['aria-checked'], 'true']);
  await s.undo();
  check([s.sent('/8/ai')[1].on, '0']);
  await s.pressFailing('ai:8', { '/ai': 'không được' });
  check([s.said(), /Chưa đổi được ở Nhóm sỉ: không được/], [s.key('ai:8').attrs['aria-checked'], 'false']);
});
it('4c: with no A.I. on duty the switch only explains and moves the cursor to the choice', async () => {
  const s = await open('account:z1', { accounts: [acc('z1', 'zalo', 'Nick', null)], chats: manyChats(1) });
  check([s.key('ai:1').attrs['aria-disabled'], 'true']);
  await s.press('ai:1');
  check([s.said(), /Chọn A\.I\. đang trực/], [s.doc.activeElement, s.key('bot')], [s.sent('/ai').length, 0]);
});
it('4d: pages show from, to and total even when later pages omit it; paging returns to the top', async () => {
  const s = await open('account:z1', { chats: manyChats(47) });
  check([s.text('chd-pager'), /1-20 trong 47/], [s.key('prev').disabled, true]);
  const right = s.host.all().find((n) => n.attrs.class === 'chd-right');
  right.scrollTop = 900;
  await s.press('next');
  check([s.text('chd-pager'), /21-40 trong 47/], [right.scrollTop, 200], [s.doc.activeElement.attrs.class, 'chd-chats']);
  await s.press('next');
  check([s.text('chd-pager'), /41-47 trong 47/], [s.rows(), 7], [s.key('next').disabled, true]);
  const { pageSpan } = s.desk; // a full page without any total still offers the next one
  check([pageSpan(0, 20, null).next, true], [pageSpan(1, 3, null).next, false], [pageSpan(0, 20, 20).next, false]);
  s.chats = s.chats.slice(0, 25);
  s.tab.refresh({ chats: true });
  await settle();
  check([s.text('chd-pager'), /21 tới 25/]);
});
it('8.3, 4e: search reaches page 3, asks once per pause, Enter asks at once', async () => {
  const s = setup({ chats: manyChats(47) });
  s.chats[45].title = 'Chị Tư áo mưa';
  await s.press('account:z1');
  const before = s.gets();
  for (const typed of ['á', 'áo', 'áo ', 'áo m', 'áo mư', 'áo mưa']) await s.run(['chat-search', typed], 250);
  check([s.gets(), before]);
  await s.tick(50);
  check([s.gets(), before + 1], [s.rows(), 1], [!!s.key('chat:46'), true]);
  await s.set('chat-search', 'xyz');
  fire(s.key('chat-search'), 'keydown', { key: 'Enter' });
  await settle();
  check([s.text('chd-chats'), /Không có nhóm hay người nào khớp với "xyz"/]);
  await s.tick(1000);
  check([s.gets(), before + 2]);
});
it('4f: late answers for another nick or older words are dropped', async () => {
  const two = [acc('z1', 'zalo', 'Một', null), acc('z2', 'zalo', 'Hai', null)];
  const s = setup({ accounts: two, chats: [...manyChats(3), { id: 99, account: 'z2', title: 'Của Hai' }] });
  s.slow = 'account_ids=z1';
  await s.run(['account:z1'], ['account:z2']);
  await s.release();
  check([s.rows(), 1], [!!s.key('chat:99'), true]);
  s.slow = 'q=x';
  await s.run(['chat-search', 'x'], 300, ['chat-search', 'Hai']);
  await s.release();
  check([s.rows(), 1]);
  await s.tick(300);
  check([!!s.key('chat:99'), true]);
});
it('4g: a failed load is explained and can be retried', async () => {
  const s = await open('account:z1', { chats: manyChats(2), fail: { '/conversations': 'mất mạng' } });
  check([s.text('chd-chats'), /mất mạng/]);
  s.fail = {};
  await s.press('chats-retry');
  check([s.rows(), 2]);
});
it('5a: bulk ticks only places with none yet, sends to the chosen ones, reports count and stopped bots', async () => {
  const s = await open('bulk:page', { accounts: threePages() });
  assert.deepEqual(['p1', 'p2', 'p3'].map((id) => s.key('pick:' + id).checked), [false, false, true]);
  check([s.text('chd-dialog'), /sẽ chuyển sang bot này.*Page ALan đang trực/]);
  await s.run(['bulk-bot', 'bot:b2'], ['pick:p1', true], ['pick:p2', true], ['bulk-save']);
  assert(s.accounts.every((a) => a.bot_id === 'b2' && !a.no_bot));
  check([s.said(), /Minh trực ở 3 nơi\. Lan không còn/], [s.key('bulk-save'), undefined], [s.doc.activeElement, s.key('bulk:page')]);
});
it('5b: bulk with failures tells how many worked and the first error', async () => {
  const s = setup({ accounts: threePages() });
  await s.run(['bulk:page'], ['bulk-bot', 'bot:b1'], ['pick:p2', true]);
  await s.pressFailing('bulk-save', { '/p2/': 'hỏng một', '/p3/': 'hỏng hai' });
  check([s.said(), /Lan cho 0 trên 2 nơi\. Lỗi đầu tiên: hỏng một/]);
});
it('5c: no bot points to the Bot tab; Escape and a press outside cancel, a drag out does not', async () => {
  const s = await open('bulk:page', { accounts: threePages(), bots: [] });
  check([s.text('chd-dialog'), /Vào tab Bot/], [s.key('bulk-save'), undefined]);
  fire(s.doc.activeElement, 'keydown', { key: 'Escape' });
  check([s.text('chd-dialog'), '']);
  await s.press('bulk:page');
  const overlay = s.doc.body.kids[1];
  for (const [down, stays] of [[overlay.kids[0], true], [overlay, false]]) {
    fire(down, 'pointerdown');
    fire(overlay, 'click');
    assert.equal(overlay.isConnected, stays);
  }
  check([s.calls.filter((c) => c.method === 'POST').length, 0]);
});
it('5d: closing half way sends nothing more and still reports', async () => {
  const s = setup({ accounts: threePages(), slow: '/p2/bot' });
  await s.run(['bulk:page'], ['bulk-bot', 'bot:b2'], ['pick:p2', true], ['bulk-save'], ['bulk-cancel']);
  await s.release();
  check([s.sent('/bot').length, 1], [s.said(), /Minh cho 1 trên 2 nơi/]);
});
it('1a: on a phone picking and going back move both the side and the cursor', async () => {
  const s = setup();
  const root = s.host.kids[0].kids[0];
  root.kids[0].offsetWidth = 0;
  await s.press('account:z1');
  check([root.dataset.side, 'place'], [s.doc.activeElement, s.key('place-name')]);
  await s.press('back');
  check([root.dataset.side, 'list'], [s.doc.activeElement, s.key('account:z1')]);
});
it('7b: refresh with nothing new leaves controls alone; a vanished nick clears the pane; destroy lets go', async () => {
  const s = await open('account:z1');
  const [select, row, asked] = [s.key('bot'), s.key('account:z1'), s.gets()];
  s.tab.refresh();
  check([s.key('bot'), select], [s.key('account:z1'), row], [s.gets(), asked]);
  s.shown = [];
  s.tab.refresh();
  check([s.key('bot'), undefined], [s.host.textContent, /Hãy chọn một nick hay Page/]);
  s.tab.destroy();
  check([s.host.kids.length + s.box.hears.length + s.doc.hears.length, 0]);
});
it('N1: a language change keeps the unsaved choice, the cursor and an open dialog', async () => {
  const s = setup({ accounts: threePages(), words: {} });
  check([s.host.textContent, /chd\.connect/]);
  await s.run(['account:p1'], ['bot', 'bot:b2']);
  s.speak(WORDS.en);
  check([s.host.textContent, /Unsaved/], [s.key('bot').value, 'bot:b2'], [s.doc.activeElement, s.key('bot')]);
  await s.run(['bulk:page'], ['pick:p1', true]);
  s.speak(WORDS.vi);
  check([s.key('pick:p1').checked, true], [s.text('is-big'), /Gắn A\.I\./]);
});
it('10a: names never become markup; dictionaries match the code; no long dashes; loads without a page', async () => {
  const s = setup({ accounts: [acc('z1', 'zalo', '<img onerror=x>', null)] });
  check([s.key('account:z1').textContent, /<img onerror=x>/], [/innerHTML|insertAdjacentHTML|eval\(/.test(SOURCE), false]);
  const used = new Set([...SOURCE.matchAll(/'(chd\.[A-Za-z]+)'/g)].map((m) => m[1]));
  const plain = (d) => Object.keys(d).filter((k) => !/\.(one|other)$/.test(k)).sort();
  assert.deepEqual(plain(WORDS.vi), [...used].sort());
  assert.deepEqual(Object.keys(WORDS.vi), Object.keys(WORDS.en));
  for (const k of Object.keys(WORDS.vi)) assert.deepEqual(WORDS.vi[k].match(/\{\w+\}/g), WORDS.en[k].match(/\{\w+\}/g), k);
  const css = read('channel-desk.css');
  check([/[\u2013\u2014]/.test(SOURCE + css + JSON.stringify(WORDS)), false], [css, /\.chd-input \{[^}]*font-size: 16px/]);
  const bare = {};
  vm.runInNewContext(SOURCE, bare);
  check([bare.NaotaChannelDesk.countAttention(threePages()), 1]);
});
it('K1: with accounts loaded the first row is open at once, marked, with its A.I. choice and chats; the list side stays in front', async () => {
  const s = setup({ accounts: threePages(), chats: manyChats(2, 'p1') });
  await settle();
  check([s.key('account:p1').attrs['aria-current'], 'true'], [s.key('account:p2').attrs['aria-current'], undefined], [s.key('bot').value, 'bot:b1'], [s.rows(), 2], [s.gets(), 1], [s.host.kids[0].kids[0].dataset.side, 'list'], [s.doc.activeElement, s.doc.body]); // all a 360px phone shows is this side
});
it('K1: nothing is picked before the first load or from an empty list; a vanished nick hands over to the first row; no unsaved choice is lost', async () => {
  const s = setup({ accounts: threePages(), late: true });
  await settle();
  check([s.key('bot'), undefined], [s.gets(), 0], [s.text('chd-list'), /Đang tải/]);
  s.list([]);
  check([s.key('bot'), undefined], [s.gets(), 0], [s.text('chd-list'), /Bộ não này chưa có kênh nào/], [s.text('chd-place'), /Hãy chọn một nick hay Page/]);
  s.list(structuredClone(s.accounts));
  check([s.key('account:p1').attrs['aria-current'], 'true'], [s.gets(), 1]);
  await s.run(['account:p2'], ['bot', 'bot:b2'], ['account:p3']);
  s.list(s.shown.slice(0, 2));
  check([s.key('account:p1').attrs['aria-current'], 'true'], [s.key('bot').value, 'bot:b1'], [s.key('account:p2').textContent, /Chưa lưu/]);
  await s.press('account:p2');
  check([s.key('bot').value, 'bot:b2'], [!!s.key('save'), true]);
});
it('K2: the chat button shows the words "Vào chat" beside its picture, keeps its spoken label, and a narrow row wraps instead of hiding them', async () => {
  const s = setup({ chats: [{ id: 8, account: 'z1', title: 'Nhóm sỉ', chat_type: 'group' }] });
  await settle();
  check([s.key('chat:8').textContent, 'Vào chat'], [s.key('chat:8').attrs['aria-label'], 'Vào chat với Nhóm sỉ'], [shape(s.key('chat:8')), 'chat .']);
  s.speak(WORDS.en);
  check([s.key('chat:8').textContent, 'Open chat']);
  const css = read('channel-desk.css');
  check([css, /\.chd-chat \{[^}]*flex-wrap: wrap/], [/\.chd-(chat|btn)\b[^{]*\{[^}]*(display: none|font-size: 0|overflow: hidden)/.test(css.replace(/\.chd-btn\.chd-back|\.chd-back/g, '')), false]);
});
it('K3: the bulk dialog opens with the first bot chosen, with one bot or several; pressing save is enough', async () => {
  for (const bots of [[{ id: 'b7', name: 'Một', enabled: true }], [{ id: 'b1', name: 'Lan', enabled: true }, { id: 'b2', name: 'Minh', enabled: true }]]) {
    const s = await open('bulk:page', { accounts: threePages(), bots });
    check([s.key('bulk-bot').value, 'bot:' + bots[0].id], [s.key('bulk-bot').kids.length, bots.length], [s.key('bulk-save').disabled, undefined]);
    await s.press('bulk-save');
    check([s.accounts[2].bot_id, bots[0].id], [s.said(), new RegExp(bots[0].name + ' trực ở 1 nơi')]);
  }
});
it('K4 to K10: each picture has its agreed name and side, stays silent, takes the size of the line and the colour of its words', async () => {
  const s = setup({ accounts: threePages().map((a, i) => (i ? a : { ...a, loi: 'hết phiên' })), chats: manyChats(47, 'p1') });
  await settle();
  const lines = () => s.doc.body.all().filter((n) => / chd-line$/.test(n.attrs.class)).map(shape).join(', ');
  check([lines(), 'brain .'], [shape(s.key('bulk:page')), 'sparkles .'], [shape(s.key('details')), 'info . .']); // K4, K5, K8
  check([s.key('details').kids[2].attrs['aria-label'], 'Có lỗi']); // K8: the red mark is still there
  check([shape(s.key('prev')), 'chevron-left .'], [shape(s.key('next')), '. chevron-right']); // K9
  await s.run(['bot', 'bot:b2'], ['details']);
  check([shape(s.key('save')), 'check .'], [shape(s.key('bot-settings')), 'settings .'], [s.key('bot-settings').textContent, /Cài đặt bot Lan/]); // K7, K10
  await s.press('bulk:page');
  check([shape(s.key('bulk-save')), 'check .']); // K7
  await s.press('bulk-cancel');
  s.list([]);
  check([lines(), 'brain ., plug ., plug .']); // K6: both empty screens
  const css = read('channel-desk.css');
  check([css, /\.chd-scope \.chd-icon > \* \{ width: 1\.45em; height: 1\.45em; \}/], [css, /\.chd-scope \{[^}]*line-height: 1\.45;/], [css, /\.chd-btn:disabled \{ opacity/], [/\.chd-icon[^{]*\{[^}]*(color|fill|stroke)/.test(css), false], [css, /\.chd-(btn|line) \{[^}]*display: (inline-)?flex/]);
  const known = /^--(chd-\w+|panel-solid|bg3?|surface-[123]|border|hairline|text[23]?|accent2?(-solid|-ink|-wash)?|on-accent|shadow-[123]|radius-(xs|sm|md|lg|xl|pill)|fs-(xs|sm|md|ui|body|lg))$/;
  assert.deepEqual([...css.matchAll(/var\((--[\w-]+)/g)].map((m) => m[1]).filter((v) => !known.test(v)), []); // both themes come from the named variables
});

it('K11: 0.3 s after the last key; Enter asks at once and only once, also while an input method is composing; a failed search can be asked again', async () => {
  const s = setup({ chats: manyChats(3) });
  await settle();
  const base = s.gets();
  const field = () => s.key('chat-search');
  const hit = async (type, extra) => { fire(field(), type, extra); await settle(); };
  await s.run(['chat-search', 'Khách 2'], 299);
  check([s.gets(), base], [await s.tick(1), undefined]);
  check([s.gets(), base + 1], [s.rows(), 1]);
  await s.set('chat-search', 'Khách 3');
  s.slow = 'q=';
  await hit('keydown', { key: 'Enter', isComposing: true });
  await hit('compositionend');
  await hit('keydown', { key: 'Enter' }); // still on its way
  await s.tick(900);
  check([s.gets(), base + 2]);
  s.slow = '';
  await s.release();
  check([!!s.key('chat:3'), true], [s.rows(), 1]);
  field().value = 'Khách 1'; // settled without any input event
  await hit('compositionend');
  await s.tick(300);
  check([s.gets(), base + 3], [!!s.key('chat:1'), true]);
  s.fail = { '/conversations': 'mất mạng' };
  await s.run(['chat-search', 'Khách 2'], 300);
  s.fail = {};
  await hit('keydown', { key: 'Enter' });
  check([s.gets(), base + 5], [!!s.key('chat:2'), true]);
});
it('K12, K13, K16, K17, N3: what the stylesheet and structure promise (real widths need a browser)', async () => {
  const s = setup({ accounts: threePages().map((a) => ({ ...a, loi: 'hết phiên' })) });
  const css = read('channel-desk.css');
  await s.press('details');
  check([s.key('dialog-close').parent.parent.attrs.class, 'chd-dialog is-wide'], [s.text('chd-card'), '']);
  await s.press('bulk:page');
  check([s.key('dialog-close').parent.parent.attrs.class, 'chd-dialog']);
  check([css, /\.chd-dialog \{[^}]*width: min\(460px, 100%\)/], [css, /\.chd-dialog\.is-wide \{ width: min\(560px, 100%\)/]);
  check([css, /\.chd-dialog-body, \.chd-card[^{]*\{ grid-template-columns: minmax\(0, 1fr\)/], [css, /\.chd-card > \* \{ min-width: 0; max-width: 100%/]);
  const [hide, show] = ['none', 'inline-flex'].map((v) => css.indexOf('.chd-btn.chd-back { display: ' + v)); // equal weight: the later one wins
  check([hide > 0 && show > css.indexOf('@container') && show > hide, true], [css.match(/\.chd-back/g).length, 2]);
  const [ident, details] = s.key('place-name').parent.parent.parent.kids;
  check([ident.contains(s.key('back')) && ident.contains(s.key('place-name')), true], [details, s.key('details')], [css, /\.chd-place-head \{[^}]*flex-wrap: wrap/]);
  check([css, /\[aria-busy\]\) \.chd-track \{ opacity/], [/\.chd-switch[^{]*\]\) \{ opacity/.test(css), false], [css, /\.chd-btn:disabled \{ opacity: \.65/]);
});
it('K14, K15: titles are headings the host page cannot restyle; counts say account or nick, one or many', async () => {
  const s = await open('bulk:page', { accounts: [...threePages(), acc('z1', 'zalo', 'Nick 1', null)] });
  check([s.doc.body.all().some((n) => /^H\d$/.test(n.tagName)), false]);
  const titles = s.doc.body.all().filter((n) => n.attrs.role === 'heading');
  check([titles.map((n) => n.attrs['aria-level']).join(), '3,3,2,3,2'], [titles[0].textContent, 'Facebook Page'], [titles.every((n) => /chd-title/.test(n.attrs.class)), true]);
  check([read('channel-desk.css'), /\.chd-title,[^{]*\{[^}]*letter-spacing: normal;\s*text-transform: none/]);
  s.speak(WORDS.en);
  check([s.text('chd-group-head'), /Page3 accounts.*1 nick(?!s)/], [s.list(s.shown.slice(0, 1)), undefined]);
  check([s.text('chd-group-head'), /Page1 account$/]);
});
it('N2: opening before the accounts arrive asks for the bots once; a new brain, a retry and a new visit ask again', async () => {
  const s = setup({ accounts: threePages(), late: true });
  const asked = () => s.calls.filter((c) => c.url.startsWith('/chatbots')).length;
  s.tab.refresh();
  s.list(structuredClone(s.accounts));
  await s.tick(0);
  check([asked(), 1], [s.key('bot').kids.length, 4]);
  s.brain = { id: 'two', name: 'Hai', all: false };
  s.fail = { '/chatbots': 'mất mạng' };
  s.tab.refresh();
  await settle();
  check([asked(), 2], [s.fail = {}, s.fail]);
  await s.press('bots-retry');
  s.desk.mount(s.host, s.ports);
  check([asked(), 4]);
});
it('K18: no chat on screen, no pager: nothing here, no match or a failed load, whatever else is repainted; it returns with the right numbers', async () => {
  const back = { none: (s) => { s.chats = manyChats(47); s.tab.refresh({ chats: true }); return settle(); },
    search: (s) => s.run(['chat-search', ''], 300), failed: (s) => { s.fail = {}; return s.press('chats-retry'); } };
  for (const [name, recover] of Object.entries(back)) {
    const s = setup({ slow: '/chatbots', chats: name === 'none' ? [] : manyChats(47), fail: name === 'failed' ? { '/conversations': 'mất mạng' } : {} });
    const pager = () => { const n = s.host.all().find((x) => x.attrs.class === 'chd-pager'); return [n.hidden, n.textContent, n.kids.length]; };
    const gone = (when) => assert.deepEqual(pager(), [true, '', 0], name + ', ' + when);
    gone('just opened');
    await s.run(...(name === 'search' ? [['chat-search', 'zzz'], 300] : [0]));
    gone('empty');
    for (const [when, act] of [['bots arrive late', s.release], ['choice changed', () => s.set('bot', 'bot:b2')], ['saved', () => { s.slow = ''; return s.press('save'); }],
      ['accounts reloaded', () => s.list([{ ...s.shown[0], label: 'Tên mới' }])], ['language', () => s.speak(WORDS.en)]]) {
      gone(when, await act());
    }
    check([s.said(), /đã được lưu/], [s.host.textContent, /Tên mới/], [s.rows(), 0]);
    await recover(s);
    check([pager()[0], false], [pager()[1], /1-20 out of 47/], [s.key('next').disabled, undefined]);
  }
});
it('K19: the details title is a short general line without the account name, in both languages; only the spoken label carries the name', async () => {
  const s = setup({ accounts: [acc('z1', 'zalo', 'Zalo Thư', null), acc('p1', 'page', 'Page A', null)] });
  for (const [id, name, vi, en] of [['z1', 'Zalo Thư', 'Thông tin nick', 'Nick details'], ['p1', 'Page A', 'Thông tin tài khoản', 'Account details']]) {
    s.tab.openDetails(id);
    const box = s.key('dialog-close').parent.parent, title = box.all().find((n) => n.attrs.role === 'heading');
    for (const [words, want] of [[WORDS.vi, vi], [WORDS.en, en], [WORDS.vi, vi]]) {
      s.speak(words);
      check([title.textContent, want], [box.attrs['aria-label'], want + ': ' + name], [box.textContent.includes(name), false]);
    }
  }
});

(async () => {
  let red = 0;
  for (const c of cases) {
    try {
      await c.run();
      console.log('ok   ' + c.name);
    } catch (e) {
      red += 1;
      console.log('FAIL ' + c.name + '\n     ' + String(e.stack).split('\n').slice(0, 12).join('\n     '));
    }
  }
  console.log(`${cases.length - red}/${cases.length} green`);
  process.exitCode = red ? 1 : 0;
})();
