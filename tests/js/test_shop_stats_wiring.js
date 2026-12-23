/* The Stats tab of the Chatbot page, as the page really loads it: shop-stats.js behind shop-stats-tab.js, with the
   real period picker and the real dictionaries. Only the page around them is a stand-in.

       node tests/js/test_shop_stats_wiring.js

   The tab itself is covered by test_shop_stats.js, the picker by test_period_picker.js. */
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { viTri } = require('./_thu_tu_nap.js');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
const WORDS = { vi: JSON.parse(read('i18n/vi.json')), en: JSON.parse(read('i18n/en.json')) };

/* ---------- a page small enough to read: markup in, a tree out, events that bubble ---------- */

const plain = (text) => text.replace(/&#(\d+);/g, (_, code) => String.fromCharCode(Number(code)));
const SELF_CLOSING = ['input', 'img', 'br'];

class Tag {
  constructor(page, name) {
    Object.assign(this, { page, name, attrs: {}, children: [], above: null, heard: {}, typed: null });
    this.dataset = new Proxy({}, { get: (_, key) => this.attrs['data-' + String(key)] });
    this.classList = {
      contains: (cls) => this.classes().includes(cls),
      add: (cls) => { if (!this.classes().includes(cls)) this.classList.toggle(cls); },
      remove: (cls) => { if (this.classes().includes(cls)) this.classList.toggle(cls); },
      toggle: (cls) => {
        const now = this.classes();
        this.attrs.class = (now.includes(cls) ? now.filter((c) => c !== cls) : now.concat(cls)).join(' ');
      },
    };
  }
  classes() { return (this.attrs.class || '').split(/\s+/).filter(Boolean); }
  get id() { return this.attrs.id || ''; }
  get type() { return this.attrs.type; }
  get hidden() { return 'hidden' in this.attrs; }
  set hidden(on) { if (on) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  get disabled() { return 'disabled' in this.attrs; }
  get checked() { return 'checked' in this.attrs; }
  set checked(on) { if (on) this.attrs.checked = ''; else delete this.attrs.checked; }
  getAttribute(key) { return key in this.attrs ? this.attrs[key] : null; }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  within() { return this.children.flatMap((kid) => (typeof kid === 'string' ? [] : [kid, ...kid.within()])); }
  get textContent() { return this.children.map((kid) => (typeof kid === 'string' ? kid : kid.textContent)).join(''); }
  set textContent(text) { this.children = [String(text)]; }
  get value() {
    if (this.typed !== null) return this.typed;
    if (this.name === 'input') return this.attrs.value || '';
    const options = this.within().filter((el) => el.name === 'option');
    const chosen = options.find((el) => 'selected' in el.attrs) || options[0];
    return chosen ? chosen.attrs.value : '';
  }
  set value(text) { this.typed = String(text); }
  /* A browser reports both for a control it takes off the page. */
  dropFocus() {
    const held = this.page.activeElement;
    if (!held || !this.contains(held)) return;
    if (held.typed !== null) held.send('change');
    held.send('focusout');
    this.page.activeElement = null;
  }
  before(el) { this.placeBeside(el, 0); }
  after(el) { this.placeBeside(el, 1); }
  placeBeside(el, step) {
    el.dropFocus();
    el.above.children = el.above.children.filter((kid) => kid !== el);
    this.above.children.splice(this.above.children.indexOf(this) + step, 0, el);
    el.above = this.above;
  }
  scrollIntoView() {}
  set innerHTML(markup) {
    if (this.page.activeElement !== this) this.dropFocus();
    this.children = [];
    let open = this;
    for (const piece of markup.match(/<[^>]+>|[^<]+/g) || []) {
      if (piece[0] !== '<') { open.children.push(plain(piece)); continue; }
      if (piece[1] === '/') { open = open.above; continue; }
      const el = new Tag(this.page, /^<([\w-]+)/.exec(piece)[1]);
      for (const [, key, , text] of piece.matchAll(/\s([\w-]+)(="([^"]*)")?/g)) el.attrs[key] = plain(text || '');
      el.above = open;
      open.children.push(el);
      if (!SELF_CLOSING.includes(el.name)) open = el;
    }
    assert.strictEqual(open, this, 'markup left a tag open');
  }
  is(selector) {
    if (selector[0] === '#') return this.id === selector.slice(1);
    if (selector[0] === '.') return this.classList.contains(selector.slice(1));
    if (selector[0] === '[') return selector.slice(1, -1) in this.attrs;
    return this.name === selector;
  }
  querySelectorAll(selector) { return this.within().filter((el) => el.is(selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  closest(selector) { return this.is(selector) ? this : this.above ? this.above.closest(selector) : null; }
  contains(el) { for (let at = el; at; at = at.above) if (at === this) return true; return false; }
  addEventListener(kind, fn) { (this.heard[kind] = this.heard[kind] || new Set()).add(fn); }
  removeEventListener(kind, fn) { if (this.heard[kind]) this.heard[kind].delete(fn); }
  send(kind, more) {
    const event = Object.assign({ target: this, preventDefault() {}, stopPropagation() { event.halted = true; } }, more);
    for (let at = this; at && !event.halted; at = at.above) for (const fn of [...(at.heard[kind] || [])]) fn(event);
  }
  focus() { this.page.activeElement = this; this.send('focusin'); }
}

/* ---------- what the server answers, in the shape the routes return today ---------- */

const ACCOUNTS = [
  { id: 'zalo:8412', name: 'Shop Hoa', channel: 'zalo' },
  { id: 'telegram:77', name: 'Kho hàng', channel: 'telegram' },
];
const hours = (filled) => Array.from({ length: 24 }, (_, hour) => filled[hour] || 0);
const period = (over) => Object.assign(
  { ai: 0, human: 0, chats: 0, new_chats: 0, wait_ai: null, wait_human: null, waits_ai: 0, waits_human: 0,
    ai_rest: 0, hours: hours({}), by_account: {}, by_bot: {} },
  over,
);
const insights = (now, before, more) => Object.assign(
  { ok: true, days: 7, since: 1797440400, until: 1798045200, now: period(now), before: period(before), needs_you: 4,
    bot_names: { 'bot-ban-hang': 'Bot bán hàng' }, channels: [], accounts: ACCOUNTS, account: '' },
  more,
);
const BUSY = insights(
  { ai: 12345, human: 2100, chats: 1890, new_chats: 320, wait_ai: 8.4, wait_human: 1260, ai_rest: 4020,
    hours: hours({ 9: 40, 20: 95, 23: 12 }),
    by_account: { 'zalo:8412': { ai: 12000, human: 100, customer: 15000 }, 'telegram:77': { ai: 345, human: 2000, customer: 2600 } },
    by_bot: { 'bot-ban-hang': 12345 } },
  { ai: 10000, human: 2100, by_bot: { 'bot-ban-hang': 10000 } },
);
const MORNING = { ok: true, on: false, at: '07:00', pos: false, zalo: false, zalo_ready: true, zalo_why: '', allowed: true };
const PRIVACY = { ok: true, retention_days: 0, choices: [0, 30, 90, 180, 365], ads_waiting: 0 };

const tick = () => new Promise((done) => setImmediate(done));
const settle = async () => { for (let i = 0; i < 6; i++) await tick(); };
const held = () => { const gate = {}; gate.promise = new Promise((open, fail) => Object.assign(gate, { open, fail })); return gate; };

/* One Chatbot page showing the Stats tab. `answer(path, init)` plays the server. */
async function chatbotPage({ saved = {}, answer, lang = 'vi', info = false, draw = true, width = 1280 } = {}) {
  const store = Object.assign({}, saved);
  const page = { activeElement: null };
  const body = new Tag(page, 'body');
  const pane = new Tag(page, 'div');
  pane.above = body;
  body.children.push(pane);
  page.getElementById = (id) => body.querySelector('#' + id);
  const heard = {};
  const timers = new Map();
  let timerId = 0;
  const edges = new Set(); // the width questions the tab asked, and who waits for the answer to change
  const win = {
    setTimeout: (run, ms) => { timers.set(++timerId, { run, ms }); return timerId; },
    clearTimeout: (id) => timers.delete(id),
    matchMedia: (query) => {
      const least = Number(/^\(min-width: (\d+)px\)$/.exec(query)[1]);
      const edge = { get matches() { return width >= least; }, waiting: new Set(), addEventListener: (_, fn) => edge.waiting.add(fn), removeEventListener: (_, fn) => edge.waiting.delete(fn) };
      edges.add(edge);
      return edge;
    },
    document: page, URLSearchParams, Intl, lang,
    localStorage: {
      getItem: (key) => (key in store ? store[key] : null),
      setItem: (key, value) => { store[key] = String(value); },
      removeItem: (key) => { delete store[key]; },
    },
    addEventListener: (kind, fn) => (heard[kind] = heard[kind] || new Set()).add(fn),
    removeEventListener: (kind, fn) => heard[kind] && heard[kind].delete(fn),
    // The lookup of dashboard/i18n/index.js: a count picks .one or .other, then the bare key.
    t(key, vars) {
      const words = WORDS[win.lang];
      const counted = vars && typeof vars.count === 'number';
      const text = (counted && (words[key + (vars.count === 1 ? '.one' : '.other')] || words[key + '.other'])) || words[key];
      if (text == null) return key;
      return text.replace(/\{(\w+)\}/g, (slot, name) => (vars && vars[name] != null ? String(vars[name]) : slot));
    },
  };
  for (const file of ['period-picker.js', 'shop-stats.js', 'shop-stats-tab.js']) new Function('window', 'module', read(file))(win, undefined);
  const out = { win, page, store, pane, body, asked: [], toasts: [], went: [], logos: [], pictures: [], opened: null };
  // The picker's own panel needs a real page, so opening it is recorded and the choice is handed back by the test.
  win.NaotaPeriod = Object.assign({}, win.NaotaPeriod, { open: (options) => { out.opened = options; }, isOpen: () => false, close() {} });
  if (info) win.NaotaInfo = { btn: (name) => `<button type="button" class="info-i" aria-label="${name}"></button>`, body: (html) => `<div class="info-body" hidden>${html}</div>` };
  const server = answer || ((where) => {
    if (where.startsWith('/conversations/insights')) return BUSY;
    return where.startsWith('/privacy') ? PRIVACY : MORNING;
  });
  // What conversations.js hands to its sub tabs.
  out.host = {
    api: async (where, init) => { out.asked.push({ where, init }); return server(where, init); },
    fd: (fields) => ({ form: fields }),
    toast: (...said) => out.toasts.push(said),
    ic: (name) => { out.pictures.push(name); return `<svg data-ic="${name}"></svg>`; },
    logo: (channel, size) => { out.logos.push([channel, size]); return `<i class="logo" data-size="${size}"></i>`; },
    goWho: (code) => out.went.push(code),
  };
  out.tab = win.NaotaShopStatsTab;
  out.show = async () => { out.tab.render(pane, out.host); await settle(); };
  out.$ = (selector) => pane.querySelector(selector);
  out.text = (selector) => (selector ? out.$(selector) : pane).textContent.replace(/\s+/g, ' ').trim();
  out.press = async (selector) => { out.$(selector).send('click'); await settle(); };
  out.choose = async (selector, value) => { const el = out.$(selector); el.value = value; el.send('change'); await settle(); };
  // The owner has stopped touching the page: every wait in progress ends. Returns how long the longest one was.
  out.pause = async () => {
    const due = [...timers.values()];
    timers.clear();
    for (const { run } of due) run();
    await settle();
    return Math.max(0, ...due.map((timer) => timer.ms));
  };
  out.speak = (language) => { win.lang = language; for (const fn of [...(heard['naota:i18n'] || [])]) fn(); };
  out.resize = (to) => {
    const before = [...edges].map((edge) => edge.matches);
    width = to;
    [...edges].forEach((edge, i) => { if (edge.matches !== before[i]) for (const fn of [...edge.waiting]) fn({ matches: edge.matches }); });
  };
  out.order = () => pane.within().map((el) => ['sst-hero', 'sst-tiles', 'sst-morning', 'sst-privacy', 'sst-chart'].find((cls) => el.classList.contains(cls))).filter(Boolean).map((cls) => cls.slice(4)).join(' ');
  out.watching = () => [...edges].reduce((sum, edge) => sum + edge.waiting.size, 0);
  out.listening = () => (heard['naota:i18n'] ? heard['naota:i18n'].size : 0);
  out.numbers = () => out.asked.filter((call) => call.where.startsWith('/conversations/insights')).map((call) => call.where);
  if (draw) await out.show();
  return out;
}

const has = (text, part) => assert.ok(text.includes(part), `"${part}" is not in: ${text}`);
const lacks = (text, part) => assert.ok(!text.includes(part), `"${part}" should not be in: ${text}`);

let count = 0;
let red = 0;
async function test(name, run) {
  count++;
  try {
    await run();
    console.log('ok   ' + name);
  } catch (err) {
    red++;
    console.log('FAIL ' + name + '\n     ' + err.message);
  }
}

(async () => {
  await test('[contract] the page loads the tab, its CSS and its host file after the picker and before conversations.js', () => {
    const lazy = JSON.parse(/id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/.exec(read('index.html'))[1]);
    const names = lazy.hoithoai.map((url) => url.replace('/static/', '').split('?')[0]);
    const at = (name) => names.indexOf(name);
    assert.ok(at('shop-stats.css') >= 0);
    assert.ok(at('period-picker.js') >= 0 && at('period-picker.js') < at('shop-stats.js'));
    assert.ok(at('shop-stats.js') < at('shop-stats-tab.js') && at('shop-stats-tab.js') < at('conversations.js'));
    assert.ok(viTri('info-tip.js') < viTri('shop-stats.js'));
    assert.ok(!names.includes('inbox-stats.js') && !fs.existsSync(path.join(DASHBOARD, 'inbox-stats.js')));
  });

  await test('[contract] the Stats tab of the page is this tab, and it is told to leave before the pane is emptied', () => {
    const pageCode = read('conversations.js');
    assert.ok(/if \(_tab === 'thongke'\) return renderSub\(pane, window\.NaotaShopStatsTab,/.test(pageCode));
    assert.ok(/window\.NaotaShopStatsTab\.leave\(\);\s*pane\.innerHTML = '';/.test(pageCode));
    for (const handed of ['api: api', 'fd: fd', 'toast: toast', 'ic: ic', 'logo: channelLogo', 'goWho: function (whoKey)']) {
      assert.ok(pageCode.includes(handed), handed);
    }
  });

  await test('[contract] the words: every sst key in both languages, the old tab keys gone, nothing left open above 100 characters', () => {
    const mine = (lang) => Object.keys(WORDS[lang]).filter((key) => key.startsWith('sst.'));
    assert.ok(mine('vi').length > 90);
    assert.deepStrictEqual(mine('vi'), mine('en'));
    for (const lang of ['vi', 'en']) {
      assert.deepStrictEqual(Object.keys(WORDS[lang]).filter((key) => /^ib\.(st|mr|keep)_/.test(key)), []);
    }
    // Long sentences are only the help texts (behind the "i") and the question asked before deleting.
    const long = mine('vi').filter((key) => WORDS.vi[key].length > 100);
    assert.deepStrictEqual(long.filter((key) => !/^sst\.(mr|keep)\.help\d$/.test(key)), []);
  });

  /* Old data: these strings were written into localStorage by the Stats tab of 1.175.0 (the old file run for real,
     every quick period picked in turn, then days on the calendar). */
  const OLD_RANGES = [
    '{"preset":"today"}', '{"preset":"yesterday"}', '{"preset":"d7"}', '{"preset":"d30"}', '{"preset":"d90"}',
    '{"preset":"last_month"}', '{"preset":"week"}', '{"preset":"month"}', '{"from":"2026-10-01","to":"2026-10-09"}',
  ];

  await test('[old data] a period remembered by the old tab opens as that period: button, dates and request agree', async () => {
    for (const saved of OLD_RANGES) {
      const page = await chatbotPage({ saved: { 'naota.stats.range': saved } });
      const value = JSON.parse(saved);
      const picker = page.win.NaotaPeriod;
      const { from, to } = picker.dates(value);
      has(page.numbers()[0], `from=${from}&to=${to}`);
      has(page.text('#sst-period'), picker.label(value));
      if (value.preset) has(page.text('#sst-period'), picker.datesLabel(value));
      else assert.strictEqual(page.text('#sst-period'), '01/10/2026 - 09/10/2026');
      assert.strictEqual(page.store['naota.stats.range'], saved, 'opening must not rewrite the memory');
    }
  });

  await test('[old data] an account remembered by the old tab is asked for and shown as chosen; a removed key means every account', async () => {
    const page = await chatbotPage({
      saved: { 'naota.stats.account': 'zalo:8412' },
      answer: (where) => (where.startsWith('/conversations/insights')
        ? insights({ ai: 5 }, {}, { account: new URLSearchParams(where.split('?')[1]).get('account') })
        : where.startsWith('/privacy') ? PRIVACY : MORNING),
    });
    has(page.numbers()[0], 'account=zalo%3A8412');
    assert.strictEqual(page.$('#sst-pick').value, 'zalo:8412');
    const fresh = await chatbotPage();
    assert.strictEqual(new URLSearchParams(fresh.numbers()[0].split('?')[1]).get('account'), '');
    assert.strictEqual(fresh.$('#sst-pick').value, '');
  });

  await test('[old data] an account that is gone on the server falls back to every account and is forgotten', async () => {
    const page = await chatbotPage({ saved: { 'naota.stats.account': 'zalo:999' } });
    assert.strictEqual(page.store['naota.stats.account'], '');
    assert.strictEqual(page.$('#sst-pick').value, '');
  });

  await test('period: the button opens the shared picker on the period in use; a new period is remembered, shown and asked for', async () => {
    const page = await chatbotPage();
    await page.press('#sst-period');
    assert.deepStrictEqual(page.opened.value, { preset: 'd7' });
    assert.ok(!page.opened.allowAll);
    assert.strictEqual(page.opened.anchor.id, 'sst-period');
    page.opened.onApply({ from: '2026-10-01', to: '2026-10-09' });
    await settle();
    assert.strictEqual(page.store['naota.stats.range'], '{"from":"2026-10-01","to":"2026-10-09"}');
    has(page.numbers().pop(), 'from=2026-10-01&to=2026-10-09');
    assert.strictEqual(page.text('#sst-period'), '01/10/2026 - 09/10/2026');
    page.opened.onApply({ preset: 'last_month' });
    await settle();
    assert.strictEqual(page.store['naota.stats.range'], '{"preset":"last_month"}');
    has(page.text('#sst-period'), WORDS.vi['nperiod.preset.last_month']);
  });

  await test('period: an unreadable remembered period is the last 7 days in words and in the request', async () => {
    for (const saved of ['{"preset":"d999"}', '{"from":"2026-10-01"}', '{"from":"2026-02-30","to":"2026-03-02"}', 'not json', '[]', '']) {
      const page = await chatbotPage({ saved: { 'naota.stats.range': saved } });
      const { from, to } = page.win.NaotaPeriod.dates({ preset: 'd7' });
      has(page.text('#sst-period'), WORDS.vi['nperiod.preset.d7']);
      has(page.numbers()[0], `from=${from}&to=${to}`);
    }
  });

  await test('host: reads are plain GETs, saves are form POSTs, a toast is only its words, the waiting tile opens "needs you"', async () => {
    const page = await chatbotPage({ answer: (where) => (where.startsWith('/conversations/insights') ? BUSY : where.startsWith('/privacy') ? PRIVACY : Object.assign({}, MORNING, { on: true })) });
    assert.ok(page.asked.every((call) => call.init === undefined));
    await page.press('#sst-send');
    assert.deepStrictEqual(page.asked.pop(), { where: '/conversations/morning-report', init: { method: 'POST', body: { form: { action: 'send' } } } });
    // One argument only: the page's toast would read a second one as an Undo action.
    assert.deepStrictEqual(page.toasts, [[WORDS.vi['sst.sent.app']]]);
    await page.choose('#sst-at', '06:30');
    await page.pause();
    assert.deepStrictEqual(page.asked.pop().init.body, { form: { action: 'save', at: '06:30' } });
    await page.choose('#sst-keep', '0');
    assert.strictEqual(page.asked.filter((call) => call.where === '/privacy/settings' && call.init).length, 0, 'unchanged choice saves nothing');
    await page.press('#sst-waiting');
    assert.deepStrictEqual(page.went, ['you']);
    assert.deepStrictEqual(page.logos, [['zalo', '18px'], ['telegram', '18px']]);
    assert.ok(page.$('#sst-period').querySelector('svg'));
  });

  await test('host: the tab file missing says which file is not ready, and draws nothing', async () => {
    const page = await chatbotPage({ draw: false });
    delete page.win.NaotaShopStats;
    assert.throws(() => page.tab.render(page.pane, page.host), (err) => err.message === WORDS.vi['cs.mod_not_ready'].replace('{ten}', 'shop-stats.js'));
    assert.strictEqual(page.pane.children.length, 0);
  });

  await test('[must] numbers follow the language chosen in the dashboard: 12.345 in Vietnamese, 12,345 in English', async () => {
    const page = await chatbotPage();
    has(page.text('.sst-hero'), '12.345');
    has(page.text('.sst-tiles'), '1.890');
    lacks(page.text(), '12,345');
    page.speak('en');
    has(page.text('.sst-hero'), '12,345');
    has(page.text('.sst-tiles'), '1,890');
    lacks(page.text(), '12.345');
    const english = await chatbotPage({ lang: 'en' });
    has(english.text('.sst-hero'), '12,345');
    has(english.text('.sst-lists'), '12,000');
  });

  await test('[must] a press acts exactly once, however many times the tab was opened and left', async () => {
    const page = await chatbotPage({ draw: false });
    for (let visit = 0; visit < 6; visit++) {
      await page.show();
      page.tab.leave(); // the owner goes to another tab: the page empties the pane
      assert.strictEqual(page.pane.children.length, 0);
      assert.strictEqual(page.listening(), 0);
    }
    await page.show();
    await page.show(); // the page drawn again without leaving first
    assert.strictEqual(page.listening(), 1);
    page.asked.length = 0;
    await page.press('#sst-send');
    assert.strictEqual(page.asked.length, 1);
    assert.strictEqual(page.toasts.length, 1);
    await page.press('#sst-waiting');
    assert.deepStrictEqual(page.went, ['you']);
    page.asked.length = 0;
    await page.choose('#sst-pick', 'telegram:77');
    assert.strictEqual(page.numbers().length, 1);
    await page.press('#sst-period');
    page.opened.onApply({ preset: 'd30' });
    await settle();
    assert.strictEqual(page.numbers().length, 2);
    page.$('#sst-on').checked = true;
    page.$('#sst-on').send('change');
    await settle();
    assert.strictEqual(page.asked.filter((call) => call.init && call.init.body.form.action === 'save').length, 1);
    await page.choose('#sst-keep', '90');
    await page.press('#sst-keep-yes');
    assert.strictEqual(page.asked.filter((call) => call.where === '/privacy/settings' && call.init).length, 1);
  });

  await test('[must] a failed answer says why and is never drawn as an empty result', async () => {
    let down = true;
    const page = await chatbotPage({ answer: (where) => {
      if (down) throw new Error('máy chủ đang khởi động lại');
      return where.startsWith('/conversations/insights') ? BUSY : where.startsWith('/privacy') ? PRIVACY : MORNING;
    } });
    has(page.text('.sst-body'), 'máy chủ đang khởi động lại');
    for (const empty of ['sst.hero.nothing', 'sst.hours.empty', 'sst.list.empty', 'sst.tile.waiting_none']) lacks(page.text(), WORDS.vi[empty]);
    assert.strictEqual(page.$('.sst-hero'), null);
    assert.strictEqual(page.$('#sst-waiting'), null);
    // Settings that could not be read are hidden, not shown as switched off.
    assert.ok(page.$('.sst-morning').hidden && page.$('.sst-privacy').hidden);
    assert.strictEqual(page.$('#sst-on'), null);
    down = false;
    await page.press('#sst-retry');
    has(page.text('.sst-hero'), '12.345');
    // A period that fails after a good one drops the good numbers: they belong to another period.
    down = true;
    await page.press('#sst-period');
    page.opened.onApply({ preset: 'd30' });
    await settle();
    has(page.text('.sst-body'), 'máy chủ đang khởi động lại');
    lacks(page.text('.sst-body'), '12.345');
  });

  await test('[must] a late answer never replaces a newer one, and never draws into a tab the owner left', async () => {
    const slow = held();
    let calls = 0;
    const page = await chatbotPage({ answer: (where) => {
      if (!where.startsWith('/conversations/insights')) return where.startsWith('/privacy') ? PRIVACY : MORNING;
      calls += 1;
      if (calls === 1) return BUSY;
      return calls === 2 ? slow.promise : insights({ ai: 77, human: 3 }, {});
    } });
    await page.press('#sst-period');
    page.opened.onApply({ preset: 'd30' }); // asked second, answered last
    await settle();
    has(page.text('.sst-hero'), '12.345'); // still the old numbers, dimmed, not an empty tab
    assert.strictEqual(page.$('.sst-body').getAttribute('aria-busy'), 'true');
    page.opened.onApply({ preset: 'd90' });
    await settle();
    has(page.text('.sst-hero'), '77');
    slow.open(insights({ ai: 0 }, {}));
    await settle();
    has(page.text('.sst-hero'), '77');
    lacks(page.text(), WORDS.vi['sst.hero.nothing']);

    const late = held();
    const gone = await chatbotPage({ draw: false, answer: () => late.promise });
    gone.tab.render(gone.pane, gone.host);
    gone.tab.leave();
    late.open(BUSY);
    await settle();
    assert.strictEqual(gone.pane.children.length, 0);
    assert.strictEqual(gone.toasts.length, 0);
  });

  await test('[must] a slow answer for the earlier choice leaves the newer numbers and the picked account alone', async () => {
    const slow = held();
    let calls = 0;
    const page = await chatbotPage({ answer: (where) => {
      if (!where.startsWith('/conversations/insights')) return where.startsWith('/privacy') ? PRIVACY : MORNING;
      calls += 1;
      if (calls === 1) return BUSY;
      return calls === 2 ? slow.promise : insights({ ai: 222 }, {}, { account: 'telegram:77' });
    } });
    await page.press('#sst-period');
    page.opened.onApply({ preset: 'd30' }); // every account, asked second, answered last
    await settle();
    await page.choose('#sst-pick', 'telegram:77');
    has(page.text('.sst-hero'), '222');
    slow.open(insights({ ai: 111 }, {}, { account: '' }));
    await settle();
    has(page.text('.sst-hero'), '222');
    lacks(page.text('.sst-hero'), '111');
    assert.strictEqual(page.store['naota.stats.account'], 'telegram:77');
    assert.strictEqual(page.$('#sst-pick').value, 'telegram:77');
  });

  await test('everything the owner had on this tab is drawn from a real-shaped answer', async () => {
    const zaloWhy = 'Bot Zalo của bạn chưa bật (trang Kênh)';
    const page = await chatbotPage({ answer: (where) => {
      if (where.startsWith('/conversations/insights')) return BUSY;
      if (where.startsWith('/privacy')) return Object.assign({}, PRIVACY, { retention_days: 90 });
      return Object.assign({}, MORNING, { on: true, at: '06:45', pos: true, zalo_ready: false, zalo_why: zaloWhy });
    } });
    const words = WORDS.vi;
    // Top bar: period, account picker.
    has(page.text('#sst-period'), words['nperiod.preset.d7']);
    assert.deepStrictEqual(page.$('#sst-pick').querySelectorAll('option').map((o) => o.attrs.value), ['', 'zalo:8412', 'telegram:77']);
    // The band: what the A.I. did, against the period before, and its three figures.
    const hero = page.text('.sst-hero');
    for (const part of ['12.345', 'tăng 23%', '85%', words['sst.hero.share'], '206 tiếng', words['sst.hero.freed'], '4.020', words['sst.hero.rest']]) has(hero, part);
    // Four tiles.
    const tiles = page.text('.sst-tiles');
    for (const part of [words['sst.tile.chats'], '1.890', '320', words['sst.tile.wait'], '8 giây', '21 phút', words['sst.tile.human'], '2.100', words['sst.delta.same'], words['sst.tile.waiting']]) has(tiles, part);
    has(page.text('#sst-waiting'), '4');
    // Hours: 24 columns, the ten rest hours marked, the busiest hour in words, a legend.
    assert.strictEqual(page.pane.querySelectorAll('.sst-col').length, 24);
    assert.strictEqual(page.pane.querySelectorAll('.sst-col').filter((col) => col.classList.contains('sst-rest')).length, 10);
    has(page.text(), 'Đông khách nhất từ 20h tới 21h');
    has(page.text(), words['sst.hours.rest']);
    page.$('#sst-hour-9').send('mouseover');
    has(page.text('.sst-readout'), 'Từ 9h tới 10h: 40 tin');
    // Per account (most answers first) and per bot.
    const rows = page.pane.querySelectorAll('.sst-row').map((row) => row.textContent.replace(/\s+/g, ' '));
    assert.strictEqual(rows.length, 3);
    for (const part of ['Shop Hoa', 'A.I. lo 99%', 'A.I. 12.000', 'Bạn 100', 'Khách nhắn 15.000 tin']) has(rows[0], part);
    for (const part of ['Kho hàng', 'A.I. lo 15%', 'Bạn 2.000']) has(rows[1], part);
    for (const part of ['Bot bán hàng', '12.345 tin', 'Kỳ trước: 10.000 tin']) has(rows[2], part);
    has(page.text('.sst-foot'), 'ước lượng');
    // Morning report: switch, time to the minute inside the window the server sends in, sales, Zalo with its reason, test send.
    const morning = page.$('.sst-morning');
    assert.ok(morning.querySelector('#sst-on').checked && morning.querySelector('#sst-pos').checked);
    assert.strictEqual(page.$('#sst-at').value, '06:45');
    assert.deepStrictEqual([page.$('#sst-at').name, page.$('#sst-at').type, page.$('#sst-at').attrs.min, page.$('#sst-at').attrs.max], ['input', 'time', '04:00', '11:59']);
    assert.ok(page.$('#sst-zalo').disabled);
    has(page.text('.sst-morning'), zaloWhy);
    has(page.text('#sst-send'), words['sst.mr.send']);
    for (const help of ['sst.mr.help1', 'sst.mr.help2', 'sst.mr.help3']) has(page.text('.sst-morning'), words[help]);
    // Delete old conversations: the server's choices, the one in force chosen, its explanation.
    assert.deepStrictEqual(page.$('#sst-keep').querySelectorAll('option').map((o) => o.attrs.value), ['0', '30', '90', '180', '365']);
    assert.strictEqual(page.$('#sst-keep').value, '90');
    has(page.text('.sst-privacy'), 'Luật 91/2025');
    has(page.text('.sst-privacy'), words['sst.keep.help2']);
  });

  await test('explanations fold behind the shared "i" when it is on the page', async () => {
    const page = await chatbotPage({ info: true });
    const folded = page.pane.querySelectorAll('.info-body');
    assert.strictEqual(folded.length, 2);
    assert.ok(folded.every((block) => block.hidden));
    has(folded[0].textContent, WORDS.vi['sst.mr.help1']);
    has(folded[1].textContent, WORDS.vi['sst.keep.help2']);
  });

  await test('what the help says matches what the server does: bell and Telegram, pinned chats kept', () => {
    for (const lang of ['vi', 'en']) for (const key of ['sst.mr.help1', 'sst.sent.app', 'sst.sent.both']) has(WORDS[lang][key], 'Telegram');
    has(WORDS.vi['sst.keep.help2'], 'ghim');
    has(WORDS.en['sst.keep.help2'], 'Pinned');
  });

  /* ---------- given back to the customer after the review of batch 1 ---------- */

  await test('[given back] the report time is any minute from 04:00 to 11:59, saved once as the form the server reads; outside it nothing is sent', async () => {
    const held = Object.assign({}, MORNING, { on: true, at: '06:45' });
    const page = await chatbotPage({ answer: (where, init) => {
      if (where.startsWith('/conversations/insights')) return BUSY;
      if (where.startsWith('/privacy')) return PRIVACY;
      if (init && init.body.form.at) held.at = init.body.form.at;
      return Object.assign({}, held);
    } });
    const saves = () => page.asked.filter((call) => call.init && call.where === '/conversations/morning-report').map((call) => call.init.body.form);
    for (const at of ['11:50', '04:00', '11:59']) {
      await page.choose('#sst-at', '05:00'); // picked on a wheel or a clock: no key pressed, several "change" on the way
      await page.choose('#sst-at', at);
      const wait = await page.pause();
      assert.ok(wait > 0 && wait <= 2000, 'saved by itself soon after the last step');
      assert.deepStrictEqual(saves().pop(), { action: 'save', at });
      assert.strictEqual(page.$('#sst-at').value, at);
    }
    assert.strictEqual(saves().length, 3);
    for (const at of ['03:59', '12:00', '']) {
      await page.choose('#sst-at', at);
      await page.pause();
      assert.strictEqual(page.$('#sst-at').value, '11:59', at + ' shows the time the server holds');
    }
    assert.strictEqual(saves().length, 3, 'a time outside the window is never sent');
    // Typed on a keyboard: each key changes the box, the save waits for Enter or for leaving the box.
    const box = page.$('#sst-at');
    box.send('keydown', { key: '0' });
    box.value = '07:15';
    box.send('change');
    await settle();
    assert.strictEqual(saves().length, 3);
    box.send('focusout');
    await settle();
    assert.deepStrictEqual(saves().pop(), { action: 'save', at: '07:15' });
    assert.strictEqual(page.$('#sst-at').value, '07:15');
    page.$('#sst-at').send('focusout'); // leaving again saves nothing
    await settle();
    assert.strictEqual(saves().length, 4);
  });

  await test('[given back] the six pictures sit where they sat: arrow on the period button, sparkles by the headline, one before each tile name', async () => {
    const page = await chatbotPage();
    const silent = (el) => el.name === 'i' && el.classList.contains('sst-ico') && el.attrs['aria-hidden'] === 'true';
    const drawn = (el) => el.within().filter((kid) => kid.name === 'svg').map((kid) => kid.attrs['data-ic']);
    const button = page.$('#sst-period').children;
    assert.ok(silent(button[button.length - 1]));
    assert.deepStrictEqual(drawn(button[button.length - 1]), ['chevron-down']);
    assert.deepStrictEqual(drawn(page.$('#sst-period')), ['calendar', 'chevron-down']);
    const spark = page.$('.sst-headline').children[0];
    assert.ok(silent(spark) && spark.classList.contains('sst-spark'));
    assert.deepStrictEqual(drawn(spark), ['sparkles']);
    assert.strictEqual(page.$('.sst-headline').children[1].getAttribute('role'), 'heading');
    const titles = page.$('.sst-tiles').querySelectorAll('.sst-h4');
    assert.deepStrictEqual(titles.map((title) => (silent(title.children[0]) ? drawn(title.children[0])[0] : 'none')), ['users', 'zap', 'hand', 'inbox']);
    const words = WORDS.vi;
    assert.deepStrictEqual(titles.map((title) => title.textContent.trim()), [words['sst.tile.chats'], words['sst.tile.wait'], words['sst.tile.human'], words['sst.tile.waiting']]);
    // Every name the tab asks the page for is a real drawing of the page's icon set, in the colour of the words around it.
    const set = { console: { warn() {}, error() {}, log() {} } };
    set.window = set;
    set.document = { readyState: 'complete', addEventListener() {}, querySelectorAll: () => [] };
    for (const file of ['vendor/lucide-icons.js', 'icons.js']) require('vm').runInNewContext(read(file), set);
    const names = [...new Set(page.pictures)].sort();
    assert.deepStrictEqual(names, ['calendar', 'chevron-down', 'chevron-right', 'hand', 'inbox', 'sparkles', 'users', 'zap']);
    const blank = set.ic('no-such-picture-at-all').replace(/^<svg[^>]*>/, '');
    const seen = new Set();
    for (const name of names) {
      const markup = set.ic(name);
      const drawing = markup.replace(/^<svg[^>]*>/, '');
      assert.ok(/<(path|circle|line|rect|polyline|polygon|ellipse)\b/.test(drawing) && drawing !== blank, name + ' draws nothing');
      assert.ok(/currentColor/.test(markup) && !/(stroke|fill)="(?!none|currentColor)/.test(markup), name + ' has a fixed colour');
      seen.add(drawing);
    }
    assert.strictEqual(seen.size, names.length);
  });

  await test('[given back] only the busiest hour carries the ring, and the hour labels end with 23h at the right edge', async () => {
    const page = await chatbotPage();
    assert.deepStrictEqual(page.pane.querySelectorAll('.sst-peak').map((col) => col.id), ['sst-hour-20']);
    has(page.text(), 'Đông khách nhất từ 20h tới 21h');
    assert.deepStrictEqual(page.$('.sst-axis').children.filter((kid) => typeof kid !== 'string').map((kid) => kid.textContent), ['0h', '6h', '12h', '18h', '23h']);
    page.speak('en');
    const english = page.$('.sst-axis').children.filter((kid) => typeof kid !== 'string').map((kid) => kid.textContent);
    assert.strictEqual(english.length, 5);
    const css = read('shop-stats.css');
    assert.ok(/\.sst-peak i \{ box-shadow:/.test(css) && !/\.sst-peak[^{]*\{[^}]*(animation|transition)/.test(css), 'a still ring');
    const quiet = await chatbotPage({ answer: (where) => (where.startsWith('/conversations/insights') ? insights({}, {}) : where.startsWith('/privacy') ? PRIVACY : MORNING) });
    assert.strictEqual(quiet.pane.querySelectorAll('.sst-peak').length, 0, 'no message, no ring');
    assert.ok(quiet.$('.sst-spark'), 'the A.I. square is there on an empty period too');
  });

  /* ---------- after the look in a real browser, 23/12/2026 ---------- */

  await test('[must] one typed time is one save, a slow server gets the times one by one, and the last one typed stays', async () => {
    const gates = [];
    const held = Object.assign({}, MORNING, { on: true });
    const page = await chatbotPage({ answer: async (where, init) => {
      if (where.startsWith('/conversations/insights')) return BUSY;
      if (where.startsWith('/privacy')) return PRIVACY;
      if (!init) return Object.assign({}, held);
      const gate = { form: init.body.form };
      gates.push(gate);
      await new Promise((open) => { gate.open = open; });
      held.at = gate.form.at || held.at;
      return Object.assign({}, held);
    } });
    const box = page.$('#sst-at');
    const type = async (at) => {
      box.focus();
      box.send('keydown', { key: '0' });
      box.value = at;
      box.send('change');
      box.send('keydown', { key: 'Enter' });
      await settle();
    };
    await type('06:45');
    assert.deepStrictEqual(gates.map((gate) => gate.form), [{ action: 'save', at: '06:45' }]);
    await type('08:20'); // the first save is still unanswered
    assert.strictEqual(gates.length, 1, 'never two saves on the way at once');
    gates[0].open();
    await settle();
    assert.strictEqual(page.$('#sst-at').value, '08:20', 'the older answer does not bring the older time back');
    assert.strictEqual(page.page.activeElement, page.$('#sst-at'));
    page.speak('en');
    gates[1].open();
    await settle();
    page.$('#sst-at').send('focusout');
    await page.pause();
    assert.strictEqual(gates.length, 2);
    assert.strictEqual(held.at, '08:20');
    assert.strictEqual(page.$('#sst-at').value, '08:20');
    assert.strictEqual(page.toasts.length, 2);
  });

  await test('accounts are called by name, never by our channel code; two of one name carry the name of the channel the server sends', async () => {
    const accounts = [
      { id: 'zalo_personal:1', name: 'Shop Hoa', channel: 'zalo_personal' },
      { id: 'telegram:2', name: 'Shop Hoa', channel: 'telegram' },
      { id: 'messenger:3', name: 'Page sỉ', channel: 'messenger' },
      { id: 'zalo_personal:84', name: 'zalo_personal:84', channel: 'zalo_personal' },
    ];
    const channels = [{ id: 'zalo_personal', nhan: 'Zalo cá nhân' }, { id: 'telegram', nhan: 'Telegram' }, { id: 'messenger', nhan: 'Messenger' }];
    const shown = async (list) => {
      const page = await chatbotPage({ answer: (where) => (where.startsWith('/conversations/insights')
        ? insights({ ai: 5, by_account: { 'zalo_personal:84': { ai: 5 } } }, {}, { accounts, channels: list }) : where.startsWith('/privacy') ? PRIVACY : MORNING) });
      lacks(page.text(), 'zalo_personal');
      return page.$('#sst-pick').querySelectorAll('option').slice(1).map((o) => o.textContent).concat(page.text('.sst-name'));
    };
    assert.deepStrictEqual(await shown(channels), ['Shop Hoa (Zalo cá nhân)', 'Shop Hoa (Telegram)', 'Page sỉ', 'Zalo cá nhân 84', 'Zalo cá nhân 84']);
    assert.deepStrictEqual(await shown([]), ['Shop Hoa', 'Shop Hoa', 'Page sỉ', '84', '84']);
  });

  await test('[must] the settings come before the numbers at every width; crossing 760px keeps a half typed time and saves nothing', async () => {
    const page = await chatbotPage({ width: 360 });
    const PHONE = 'morning privacy hero tiles chart'; // as in 1.177.0
    const WIDE = 'morning privacy hero tiles chart';
    assert.strictEqual(page.order(), PHONE);
    const box = page.$('#sst-at');
    box.focus();
    box.send('keydown', { key: '0' });
    box.value = ''; // the hour is in, the minutes are not
    for (const [width, order] of [[761, WIDE], [760, PHONE], [1280, WIDE], [320, PHONE]]) {
      page.resize(width);
      assert.strictEqual(page.order(), order, 'at ' + width);
      assert.strictEqual(page.$('#sst-at'), box);
      assert.strictEqual(page.page.activeElement, box);
    }
    await page.pause();
    assert.ok(!page.asked.some((call) => call.init), 'no save');
    page.tab.leave();
    assert.strictEqual(page.watching(), 0, 'a tab that was left waits for nothing');
  });

  await test('[must] a new language brings the reason in that language and leaves a half typed time alone', async () => {
    let why = 'Bot Zalo chưa bật';
    const page = await chatbotPage({ answer: (where) => {
      if (where.startsWith('/conversations/insights')) return BUSY;
      if (where.startsWith('/privacy')) return PRIVACY;
      return Object.assign({}, MORNING, { on: true, zalo_ready: false, zalo_why: why });
    } });
    has(page.text('.sst-morning'), 'Bot Zalo chưa bật');
    const box = page.$('#sst-at');
    box.focus();
    box.value = '';
    why = 'Your Zalo bot is off';
    page.speak('en');
    await settle();
    has(page.text('.sst-morning'), 'Your Zalo bot is off');
    lacks(page.text('.sst-morning'), 'Bot Zalo chưa bật');
    assert.strictEqual(page.$('#sst-at'), box);
    assert.strictEqual(page.page.activeElement, box);
    assert.ok(!page.asked.some((call) => call.init), 'no save');
  });

  console.log(count - red + '/' + count + ' passed');
  process.exit(red ? 1 : 0);
})();
