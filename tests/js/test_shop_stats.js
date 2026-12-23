/* node test_shop_stats.js : drives window.NaotaShopStats through a tiny fake page. */
'use strict';
const [fs, path, vm, assert] = ['fs', 'path', 'vm', 'assert'].map((name) => require(name));

// The code lives in dashboard/, the words are the sst.* keys of the two dashboard dictionaries.
const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const words = (file) => Object.entries(JSON.parse(fs.readFileSync(path.join(DASHBOARD, 'i18n', file), 'utf8'))).filter(([key]) => key.startsWith('sst.'));
const read = (name) => {
  if (name === 'test_shop_stats.js') return fs.readFileSync(__filename, 'utf8');
  if (name.endsWith('.json')) return JSON.stringify(Object.fromEntries(words(name)));
  return fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
};
const SOURCE = read('shop-stats.js');
const DICT = { vi: JSON.parse(read('vi.json')), en: JSON.parse(read('en.json')) };

/* ---------- fake page: just enough DOM for innerHTML, delegation and focus ---------- */

const decode = (s) => s.replace(/&#(\d+);/g, (_, n) => String.fromCharCode(n));
const VOID = new Set(['input', 'img', 'br']);

class Element {
  constructor(doc, tag) {
    Object.assign(this, { doc, tag, attrs: {}, kids: [], parent: null, handlers: {}, checked: false, picked: null });
    const self = this;
    this.dataset = new Proxy({}, { get: (_, k) => self.attrs[`data-${String(k)}`] });
    const names = () => (self.attrs.class || '').split(' ');
    this.classList = {
      contains: (c) => names().includes(c),
      toggle: (c) => { self.attrs.class = (names().includes(c) ? names().filter((n) => n !== c) : [...names(), c]).join(' '); },
    };
  }
  get id() { return this.attrs.id || ''; } get type() { return this.attrs.type; }
  get disabled() { return 'disabled' in this.attrs; } get hidden() { return 'hidden' in this.attrs; }
  set hidden(on) { if (on) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  getAttribute(k) { return this.attrs[k] ?? null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  get textContent() { return this.kids.map((k) => (typeof k === 'string' ? k : k.textContent)).join(''); }
  set textContent(s) { this.kids = [String(s)]; }
  get value() {
    const options = this.all((e) => e.tag === 'option');
    return this.picked ?? (options.find((o) => 'selected' in o.attrs) || options[0] || this).attrs.value;
  }
  set value(v) { this.picked = v; }
  set innerHTML(html) {
    if (this.doc.activeElement && this.contains(this.doc.activeElement)) this.doc.activeElement = null;
    this.kids = [];
    let at = this;
    for (const [, tag, text] of html.matchAll(/<([^>]+)>|([^<]+)/g)) {
      if (text !== undefined) { at.kids.push(decode(text)); continue; }
      if (tag[0] === '/') {
        assert.strictEqual(tag.slice(1), at.tag, 'unbalanced HTML');
        at = at.parent;
        continue;
      }
      const el = new Element(this.doc, tag.match(/^\w+/)[0]);
      for (const [, k, , v = ''] of tag.slice(el.tag.length).matchAll(/([\w-]+)(="([^"]*)")?/g)) el.attrs[k] = decode(v);
      el.checked = 'checked' in el.attrs;
      el.parent = at;
      at.kids.push(el);
      if (!VOID.has(el.tag)) at = el;
    }
    assert.strictEqual(at, this, 'unclosed HTML');
  }
  all(test) { return this.kids.flatMap((k) => (typeof k === 'string' ? [] : [...(test(k) ? [k] : []), ...k.all(test)])); }
  matches(sel) {
    if (sel[0] === '.') return this.classList.contains(sel.slice(1));
    if (sel[0] === '#') return this.id === sel.slice(1);
    if (sel[0] === '[') return sel.slice(1, -1) in this.attrs;
    return this.tag === sel;
  }
  querySelectorAll(sel) { return this.all((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) { return this.matches(sel) ? this : this.parent?.closest(sel) || null; }
  contains(el) { return el === this || Boolean(el.parent && this.contains(el.parent)); }
  addEventListener(name, fn) { (this.handlers[name] ||= new Set()).add(fn); }
  removeEventListener(name, fn) { this.handlers[name]?.delete(fn); }
  fire(name, extra = {}) {
    if (this.disabled) return null;
    const event = {
      target: this, ...extra, preventDefault() { this.prevented = true; }, stopPropagation() { this.stopped = true; },
    };
    for (let at = this; at && !event.stopped; at = at.parent) for (const fn of at.handlers[name] || []) fn(event);
    return event;
  }
  focus() { this.doc.activeElement = this; this.fire('focusin'); }
}

/** The neighbour's date picker, frozen on 2026-12-23. */
function fakePicker() {
  const picker = {
    opened: null,
    clean: (v, spare) => (v && (['d7', 'month'].includes(v.preset) || (v.from && v.to)) ? v : spare),
    dates: (v) => (v.from ? v : { from: v.preset === 'month' ? '2026-12-01' : '2026-12-17', to: '2026-12-23' }),
    label: (v) => (v.preset ? `<${v.preset}>` : `${v.from}..${v.to}`),
    datesLabel: () => '17/12 - 23/12',
    isOpen: () => Boolean(picker.opened), close: () => { picker.opened = null; }, open: (o) => { picker.opened = o; },
    choose: (v) => { const o = picker.opened; picker.opened = null; o.onApply(v); },
  };
  return picker;
}

const side = (extra) => ({
  ai: 0, human: 0, chats: 0, new_chats: 0, wait_ai: null, wait_human: null, ai_rest: 0,
  hours: Array(24).fill(0), by_account: {}, by_bot: {}, ...extra,
});
const TWO = [{ id: 'zalo:1', name: 'Shop <b>A</b>', channel: 'zalo' }, { id: 'telegram:2', name: 'Kho', channel: 'telegram' }];
const insights = (now, before, extra) => ({
  account: '', accounts: TWO, needs_you: 3, bot_names: { b1: 'Bot "Lan"', b2: 'Bot Mai' }, now: side(now), before: side(before), ...extra,
});
const MORNING = { on: false, at: '07:00', pos: false, zalo: false, zalo_ready: true, zalo_why: '', allowed: true };

/** One page with its own window. routes: 'GET /path' or 'POST /path' to data, an Error, or a function of (query or form). */
async function page({ routes = {}, stored = {}, picker = fakePicker(), info = null, lang = 'vi', icons = true } = {}) {
  const doc = { activeElement: null };
  const body = new Element(doc, 'body');
  const box = new Element(doc, 'div');
  box.parent = body;
  body.kids.push(box);
  doc.getElementById = (id) => body.querySelector(`#${id}`);
  const heard = {};
  const win = {
    document: doc, lang, URLSearchParams, Intl,
    localStorage: { getItem: (k) => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; } },
    addEventListener: (n, fn) => (heard[n] ||= new Set()).add(fn),
    removeEventListener: (n, fn) => heard[n]?.delete(fn),
    t(key, vars = {}) {
      const dict = DICT[win.lang] || {};
      const text = (vars.count === 1 && dict[`${key}.one`]) || dict[key] || key;
      return text.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
    },
  };
  Object.assign(win, { window: win, NaotaPeriod: picker, NaotaInfo: info });
  vm.runInNewContext(SOURCE, win);
  const all = {
    'GET /conversations/insights': (q) => insights({}, {}, { account: TWO.some((a) => a.id === q.account) ? q.account : '' }),
    'GET /conversations/morning-report': { ...MORNING },
    'GET /privacy/settings': { retention_days: 0, choices: [30, 90, 180, 365] },
    ...routes,
  };
  const [calls, toasts] = [[], []];
  const p = { win, doc, box, calls, toasts, stored, picker, heard, waitingOpened: 0 };
  const port = {
    async api(url, form) {
      const [where, query] = url.split('?');
      const name = `${form ? 'POST' : 'GET'} ${where}`;
      const input = { ...(form || Object.fromEntries(new URLSearchParams(query || ''))) };
      calls.push({ name, input });
      const answer = await (typeof all[name] === 'function' ? all[name](input) : all[name]);
      if (answer instanceof Error) throw answer;
      return answer;
    },
    toast: (text, kind) => toasts.push([text, kind]), openWaiting: () => { p.waitingOpened += 1; },
    icon: (name) => (icons ? `<i class="icon-${name}"></i>` : ''), logo: (channel) => `<i class="logo-${channel}"></i>`,
  };
  p.asked = (name) => calls.filter((c) => c.name.endsWith(name)).map((c) => c.input);
  Object.assign(p, { $: (sel) => box.querySelector(sel), $$: (sel) => box.querySelectorAll(sel) });
  p.text = (sel) => (sel ? p.$(sel) : box).textContent.replace(/\s+/g, ' ').trim();
  // These act at once; awaiting them also waits for the answers.
  p.click = (sel) => { p.$(sel).fire('click'); return settle(); };
  p.pick = (sel, value) => { const el = p.$(sel); el.value = String(value); el.fire('change'); return settle(); };
  p.tick = (sel) => { const el = p.$(sel); if (!el.disabled) { el.checked = !el.checked; el.fire('change'); } return settle(); };
  p.say = (language) => { win.lang = language; for (const fn of heard['naota:i18n'] || []) fn(); };
  p.tab = win.NaotaShopStats.mount(box, port);
  await settle();
  return p;
}
const settle = () => new Promise((done) => { setTimeout(done, 0); });
const later = () => { const gate = {}; gate.promise = new Promise((done) => { gate.open = done; }); return gate; };
const has = (text, part) => assert.ok(text.includes(part), `missing "${part}" in: ${text}`);
const INSIGHTS = 'GET /conversations/insights';
const REPORT = '/conversations/morning-report';
const PRIVACY = '/privacy/settings';
const showing = (now, before, extra) => page({ routes: { [INSIGHTS]: insights(now, before, extra) } });

const cases = [];
const test = (name, run) => cases.push([name, run]);

test('9: loads without a page, attaches one Naota name, draws nothing', () => {
  const bare = {};
  vm.runInNewContext(SOURCE, bare);
  assert.deepStrictEqual(Object.keys(bare), ['NaotaShopStats']);
  assert.strictEqual(bare.NaotaShopStats.calc.percent(48, 60), 80);
});

test('9: dictionaries match, every key in code exists, no long dashes, no inline handlers', () => {
  assert.deepStrictEqual(Object.keys(DICT.vi), Object.keys(DICT.en));
  const used = new Set([...SOURCE.matchAll(/'(sst\.[\w.]+)'/g)].map((m) => m[1]));
  for (const key of used) assert.ok(key in DICT.vi, key);
  for (const key of Object.keys(DICT.vi)) assert.ok(used.has(key.replace(/\.one$/, '')), `unused ${key}`);
  for (const [key, text] of Object.entries(DICT.vi)) {
    const slots = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
    assert.strictEqual(slots(text), slots(DICT.en[key]), key);
  }
  const everything = [SOURCE, read('shop-stats.css'), read('vi.json'), read('en.json'), read('test_shop_stats.js')].join('');
  assert.ok(!/[\u2013\u2014]/.test(everything));
  assert.ok(!/\son\w+="|eval\(/.test(SOURCE));
});

test('2: first visit asks for the last 7 days, button shows name and dates', async () => {
  const p = await page();
  assert.deepStrictEqual(p.asked(INSIGHTS), [{ from: '2026-12-17', to: '2026-12-23', account: '' }]);
  has(p.text('#sst-period'), '<d7>');
  has(p.text('#sst-period'), '17/12 - 23/12');
});

test('2, 6.2: picking a range reloads, is remembered in the contract shape, button node survives', async () => {
  const p = await page();
  const button = p.$('#sst-period');
  button.fire('click');
  assert.ok(p.picker.opened.anchor === button && p.picker.opened.value.preset === 'd7');
  p.picker.choose({ from: '2026-11-01', to: '2026-11-05' });
  await settle();
  assert.strictEqual(p.$('#sst-period'), button);
  assert.strictEqual(p.stored['naota.stats.range'], '{"from":"2026-11-01","to":"2026-11-05"}');
  assert.strictEqual(p.asked(INSIGHTS)[1].from, '2026-11-01');
  assert.strictEqual(p.text('#sst-period'), '2026-11-01..2026-11-05');
});

test('6.1, 6.2: remembered range is used; broken memory or no date picker falls back to 7 days', async () => {
  const from = async (raw) => (await page({ stored: { 'naota.stats.range': raw } })).asked(INSIGHTS)[0].from;
  assert.strictEqual(await from('{"preset":"month"}'), '2026-12-01');
  for (const bad of ['{oops', 'null', '5', '{"preset":"zzz"}']) assert.strictEqual(await from(bad), '2026-12-17');
  const p = await page({ picker: null });
  assert.deepStrictEqual(p.asked(INSIGHTS), [{ days: '7', account: '' }]);
  has(p.text('#sst-period'), '7 ngày gần nhất');
  p.click('#sst-period');
  assert.strictEqual(p.calls.length, 3);
});

test('2: account picker only from two accounts, choice is asked and remembered', async () => {
  const p = await page();
  await p.pick('#sst-pick', 'telegram:2');
  assert.deepStrictEqual([p.asked(INSIGHTS)[1].account, p.stored['naota.stats.account']], ['telegram:2', 'telegram:2']);
  const one = await showing({}, {}, { accounts: TWO.slice(0, 1) });
  assert.ok(one.$('.sst-account').hidden && !one.$('#sst-pick'));
});

test('2: remembered account that is gone goes back to all; a hidden filter is lifted', async () => {
  const gone = await page({ stored: { 'naota.stats.account': 'zalo:9' } });
  assert.deepStrictEqual([gone.stored['naota.stats.account'], gone.$('#sst-pick').value], ['', '']);
  const lone = await page({
    stored: { 'naota.stats.account': 'zalo:1' },
    routes: { [INSIGHTS]: (q) => insights({}, {}, { account: q.account, accounts: TWO.slice(0, 1) }) },
  });
  assert.deepStrictEqual(lone.asked(INSIGHTS).map((q) => q.account), ['zalo:1', '']);
});

test('3, 7.1: share, freed time with its rule, replies at rest', async () => {
  const p = await showing({ ai: 48, human: 12, ai_rest: 9 }, {});
  const hero = p.text('.sst-hero');
  for (const part of ['A.I. đã trả lời 48 tin', '80%', '48 phút', 'Ước lượng', 'mỗi tin A.I. trả lời tính là 1 phút', '9tin A.I.']) has(hero, part);
  for (const part of ['hộp thư khách', 'ước lượng']) has(p.text('.sst-foot'), part);
});

test('3, 7.2, N2: durations, honest percent', async () => {
  const p = await page();
  const { duration, freed, percent, compare } = p.win.NaotaShopStats.calc;
  // 199 of 200 is not all of them
  assert.deepStrictEqual([percent(199, 200), percent(1, 999), percent(0, 5), percent(5, 5), percent(0, 0)], [99, 1, 0, 100, null]);
  assert.strictEqual(compare(1, 1000).pct, 99);
  assert.strictEqual(duration(freed(150)), '2,5 tiếng');
  const table = [[null, '-'], [undefined, '-'], [NaN, '-'], [0, 'dưới 1 giây'], [12.4, '12 giây'], [59.7, '1 phút'],
    [90, '1,5 phút'], [597, '10 phút'], [3590, '1 tiếng'], [36000, '10 tiếng'], [4e6, '1.111 tiếng']];
  for (const [s, want] of table) assert.strictEqual(duration(s), want, String(s));
  p.win.lang = 'en';
  assert.deepStrictEqual([duration(9000), duration(60)], ['2.5 hours', '1 minute']);
});

test('3, 7.3, 7.4: change against the previous period has words and tone', async () => {
  assert.strictEqual((await showing({ ai: 50 }, { ai: 40 })).text('.sst-good'), 'Tốt hơn kỳ trước: tăng 25%');
  assert.strictEqual((await showing({ ai: 30 }, { ai: 40 })).text('.sst-bad'), 'Kém hơn kỳ trước: giảm 25%');
  has((await showing({ ai: 9 }, {})).text('.sst-hero'), 'Kỳ trước chưa có số');
  has((await showing({ ai: 9 }, { ai: 9 })).text('.sst-hero'), 'Bằng kỳ trước');
  has((await showing({ ai: 1001 }, { ai: 1000 })).text('.sst-hero'), 'tăng dưới 1%');
});

test('3: A.I. silent this period says so, freed time is a dash', async () => {
  const p = await showing({ human: 5 }, {});
  has(p.text('.sst-hero'), 'A.I. chưa trả lời tin nào');
  assert.deepStrictEqual(p.$$('.sst-fact').map((f) => f.querySelector('b').textContent), ['0%', '-', '0']);
  assert.strictEqual((await page()).$('.sst-fact').querySelector('b').textContent, '-');
});

test('3 tiles, N1: customers, waits side by side, own replies', async () => {
  const now = { chats: 1200, new_chats: 5, human: 12, wait_ai: 12, wait_human: null };
  const p = await showing(now, { human: 10, wait_ai: 24, wait_human: 60 });
  const tiles = p.text('.sst-tiles');
  for (const part of ['1.200', 'Trong đó 5 khách mới', '12 giây', 'Nhanh hơn kỳ trước 50%', 'Bạn-', 'Tăng 20% so với kỳ trước']) has(tiles, part);
  assert.strictEqual(p.text('.sst-good'), 'Nhanh hơn kỳ trước 50%');
  assert.strictEqual((await showing({ wait_ai: 30 }, { wait_ai: 20 })).text('.sst-bad'), 'Chậm hơn kỳ trước 50%');
});

test('3 tile 4: waiting now is a real button that opens the inbox', async () => {
  const p = await page();
  assert.strictEqual(p.$('#sst-waiting').tag, 'button');
  has(p.text('#sst-waiting'), '3');
  p.click('#sst-waiting');
  assert.strictEqual(p.waitingOpened, 1);
  has((await showing({}, {}, { needs_you: 0 })).text('#sst-waiting'), 'Không có ai đang chờ');
});

test('3 hours, 7.5: 24 columns, busiest in words, rest hours marked, legend, or no chart at all', async () => {
  const hours = Array.from({ length: 24 }, (_, h) => (h === 20 ? 40 : h));
  const p = await showing({ hours }, {});
  has(p.text(), 'Đông nhất từ 20h tới 21h');
  const columns = p.$$('.sst-col');
  assert.strictEqual(columns.length, 24);
  const rest = columns.filter((c) => c.classList.contains('sst-rest')).map((c) => Number(c.dataset.hour));
  assert.deepStrictEqual(rest, [0, 1, 2, 3, 4, 5, 6, 21, 22, 23]);
  has(p.text(), 'Giờ bạn nghỉ (21h tới 7h)');
  assert.strictEqual(columns[0].querySelector('i').attrs.style, 'height:0');
  has(columns[20].querySelector('i').attrs.style, '100.0%');
  const quiet = await page();
  has(quiet.text(), 'Chưa có khách nào nhắn');
  assert.ok(!quiet.$('.sst-chart'));
});

test('3 hours, 9: hover, tap and arrow keys read a column, one Tab stop', async () => {
  const p = await showing({ hours: Array.from({ length: 24 }, (_, h) => h) }, {});
  p.$('#sst-hour-9').querySelector('i').fire('mouseover');
  assert.strictEqual(p.text('.sst-readout'), 'Từ 9h tới 10h: 9 tin');
  p.click('#sst-hour-4');
  assert.strictEqual(p.text('.sst-readout'), 'Từ 4h tới 5h: 4 tin');
  p.$('#sst-hour-23').focus();
  assert.ok(p.doc.activeElement.fire('keydown', { key: 'ArrowLeft' }).prevented);
  assert.strictEqual(p.text('.sst-readout'), 'Từ 22h tới 23h: 22 tin');
  p.doc.activeElement.fire('keydown', { key: 'Home' });
  assert.strictEqual(p.doc.activeElement.id, 'sst-hour-0');
  p.doc.activeElement.fire('keydown', { key: 'ArrowLeft' });
  assert.strictEqual(p.doc.activeElement.id, 'sst-hour-0');
  assert.strictEqual(p.$$('.sst-col').filter((c) => c.attrs.tabindex === '0').length, 1);
});

test('3 accounts: sorted, split bar, customer count, silent ones dropped, names escaped', async () => {
  const p = await showing({
    by_account: {
      'telegram:2': { ai: 1, human: 3, customer: 8 }, 'zalo:1': { ai: 48, human: 12, customer: 70 },
      'zalo:7': { ai: 0, human: 0, customer: 5 }, 'zalo:old': { ai: 2, human: 0, customer: 1 },
    },
  }, {});
  const rows = p.$$('.sst-row');
  assert.deepStrictEqual(rows.map((r) => r.querySelector('.sst-name').textContent.trim()), ['Shop <b>A</b>', 'Kho', 'Tài khoản đã gỡ (old)']);
  for (const part of ['A.I. lo 80%', 'A.I. 48', 'Bạn 12', 'Khách nhắn 70 tin']) has(rows[0].textContent, part);
  has(rows[0].attrs['aria-label'], 'Khách nhắn 70 tin');
  assert.deepStrictEqual(rows[0].querySelector('.sst-bar').kids.map((k) => k.attrs.style), ['width:80%', 'width:20%']);
  assert.ok(rows[0].querySelector('.logo-zalo'));
  rows[0].fire('click');
  assert.ok(rows[0].classList.contains('sst-open'));
});

test('3 bots: sorted, named, previous count', async () => {
  const p = await showing({ by_bot: { b2: 4, b1: 40, b9: 1 } }, { by_bot: { b1: 30 } });
  const rows = p.$$('.sst-row').map((r) => r.textContent.replace(/\s+/g, ' '));
  has(rows[0], 'Bot "Lan"');
  has(rows[0], 'Kỳ trước: 30 tin');
  has(rows[1], 'Kỳ trước chưa có số');
  has(rows[2], 'b9');
});

test('3: old numbers stay dimmed while loading, late answers are ignored', async () => {
  const gates = { '': later(), 'zalo:1': later(), 'telegram:2': later() };
  gates[''].open(insights({ ai: 5 }));
  const p = await page({ routes: { [INSIGHTS]: (q) => gates[q.account].promise } });
  p.pick('#sst-pick', 'zalo:1');
  p.pick('#sst-pick', 'telegram:2');
  has(p.text('.sst-hero'), '5 tin');
  assert.strictEqual(p.$('.sst-body').attrs['aria-busy'], 'true');
  gates['telegram:2'].open(insights({ ai: 22 }, {}, { account: 'telegram:2' }));
  await settle();
  gates['zalo:1'].open(insights({ ai: 11 }, {}, { account: 'zalo:1' }));
  await settle();
  has(p.text('.sst-hero'), '22 tin');
  assert.strictEqual(p.$('.sst-body').attrs['aria-busy'], 'false');
});

test('3: failed load says why, old numbers go, retry works', async () => {
  let down = false;
  const p = await page({ routes: { [INSIGHTS]: () => (down ? new Error('mất <mạng>') : insights({ ai: 5 })) } });
  down = true;
  await p.tab.refresh();
  has(p.text('.sst-body'), 'mất <mạng>');
  assert.strictEqual(p.$('.sst-hero'), null);
  down = false;
  await p.click('#sst-retry');
  has(p.text('.sst-hero'), '5 tin');
});

/** A server that keeps the morning settings and answers like the contract says. */
function morningServer(start, answer = {}) {
  const held = { ...MORNING, ...start };
  return {
    [`GET ${REPORT}`]: () => ({ ...held }),
    [`POST ${REPORT}`]: (form) => {
      if (form.action === 'send') return answer.send;
      if (answer.save) return answer.save;
      for (const k of ['on', 'pos', 'zalo']) if (k in form) held[k] = form[k] === '1';
      if (form.at) held.at = form.at;
      return { ...held };
    },
  };
}

test('4: off by default, turning on saves one field, shows the options and says so', async () => {
  const p = await page({ routes: morningServer() });
  assert.strictEqual(p.$('#sst-on').checked, false);
  assert.strictEqual(p.$('#sst-at'), null);
  p.$('#sst-on').focus();
  p.tick('#sst-on');
  assert.strictEqual(p.$('#sst-on').checked, false, 'shows what the server holds until it answers');
  await settle();
  assert.deepStrictEqual(p.asked(`POST ${REPORT}`), [{ action: 'save', on: '1' }]);
  assert.strictEqual(p.$('#sst-on').checked, true);
  assert.strictEqual(p.doc.activeElement.id, 'sst-on');
  assert.deepStrictEqual(p.toasts, [['Đã bật báo cáo sáng, gửi lúc 07:00 mỗi ngày', 'ok']]);
  p.pick('#sst-at', '05:30');
  await p.tick('#sst-pos');
  assert.deepStrictEqual(p.asked(`POST ${REPORT}`).slice(1), [{ action: 'save', at: '05:30' }, { action: 'save', pos: '1' }]);
  assert.strictEqual(p.$('#sst-at').value, '05:30');
  assert.deepStrictEqual(p.toasts.slice(1).map((x) => x[0]), ['Đã đổi giờ gửi báo cáo thành 05:30', 'Báo cáo sẽ kèm số bán hàng']);
});

test('4: failed or refused save returns to the server value with a reason', async () => {
  for (const [save, why] of [[new Error('hết phiên'), 'hết phiên'], [{ ...MORNING }, 'không nhận']]) {
    const p = await page({ routes: morningServer({}, { save }) });
    await p.tick('#sst-on');
    assert.strictEqual(p.$('#sst-on').checked, false);
    assert.strictEqual(p.toasts[0][1], 'error');
    has(p.toasts[0][0], why);
  }
});

test('4: feature off or Zalo not ready is disabled with the reason, Zalo can be unticked', async () => {
  const closed = await page({ routes: morningServer({ allowed: false }) });
  assert.ok(closed.$('#sst-on').disabled);
  has(closed.text('.sst-morning'), 'Máy chủ đang tắt');
  const lost = { on: true, zalo_ready: false, zalo_why: 'chưa <đăng nhập>' };
  const off = await page({ routes: morningServer(lost) });
  assert.ok(off.$('#sst-zalo').disabled);
  has(off.text('.sst-morning'), 'chưa <đăng nhập>');
  const on = await page({ routes: morningServer({ ...lost, zalo: true }) });
  assert.ok(!on.$('#sst-zalo').disabled);
  await on.tick('#sst-zalo');
  assert.ok(on.$('#sst-zalo').disabled && !on.$('#sst-zalo').checked);
});

test('4: test send works while off, tells where it went, no double send', async () => {
  const sendTo = async (send) => {
    const p = await page({ routes: morningServer({}, { send }) });
    p.click('#sst-send');
    await p.click('#sst-send');
    assert.deepStrictEqual(p.asked(`POST ${REPORT}`), [{ action: 'send' }]);
    return p.toasts[0];
  };
  assert.deepStrictEqual(await sendTo({}), [DICT.vi['sst.sent.app'], 'ok']);
  assert.deepStrictEqual(await sendTo({ zalo: { sent: true } }), [DICT.vi['sst.sent.both'], 'ok']);
  has((await sendTo({ zalo: { sent: false, error: 'bị chặn' } }))[0], 'Zalo không nhận: bị chặn');
  has((await sendTo(new Error('lỗi mạng')))[0], 'lỗi mạng');
});

test('4, 5: unreadable settings are hidden, numbers stay', async () => {
  const p = await page({ routes: { [INSIGHTS]: insights({ ai: 5 }), [`GET ${REPORT}`]: new Error('x'), [`GET ${PRIVACY}`]: new Error('x') } });
  assert.ok(p.$('.sst-morning').hidden && p.$('.sst-privacy').hidden);
  has(p.text('.sst-hero'), '5 tin');
  assert.deepStrictEqual(p.toasts, []);
});

test('5: server choices; turning on asks first, saying it cannot be undone', async () => {
  const p = await page({ routes: { [`POST ${PRIVACY}`]: (f) => ({ retention_days: Number(f.retention_days) }) } });
  assert.deepStrictEqual(p.$('#sst-keep').all((e) => e.tag === 'option').map((o) => o.attrs.value), ['0', '30', '90', '180', '365']);
  assert.strictEqual(p.$('#sst-keep').value, '0');
  await p.pick('#sst-keep', 90);
  assert.strictEqual(p.asked(`POST ${PRIVACY}`).length, 0);
  has(p.text('.sst-ask'), 'quá 90 ngày');
  has(p.text('.sst-ask'), 'không lấy lại được');
  assert.strictEqual(p.doc.activeElement.id, 'sst-keep-no');
  await p.click('#sst-keep-yes');
  assert.deepStrictEqual(p.asked(`POST ${PRIVACY}`), [{ retention_days: '90' }]);
  assert.strictEqual(p.$('#sst-keep').value, '90');
  has(p.toasts[0][0], '90 ngày');
  await p.pick('#sst-keep', 0);
  assert.strictEqual(p.$('.sst-ask'), null);
  assert.strictEqual(p.$('#sst-keep').value, '0');
});

test('5: saying no (button or Escape) or a failed save returns the choice', async () => {
  const p = await page({ routes: { [`POST ${PRIVACY}`]: new Error('đĩa đầy') } });
  p.pick('#sst-keep', 30);
  p.click('#sst-keep-no');
  assert.strictEqual(p.$('#sst-keep').value, '0');
  p.pick('#sst-keep', 30);
  assert.ok(p.doc.activeElement.fire('keydown', { key: 'Escape' }).stopped);
  assert.strictEqual(p.$('#sst-keep').value, '0');
  assert.strictEqual(p.asked(`POST ${PRIVACY}`).length, 0);
  p.pick('#sst-keep', 30);
  await p.click('#sst-keep-yes');
  assert.strictEqual(p.$('#sst-keep').value, '0');
  has(p.toasts[0][0], 'đĩa đầy');
});

test('6.3: shared info mark is used when there, plain text when not', async () => {
  const info = { btn: (n) => `<button class="i">${n}</button>`, body: (h) => `<div class="i-body">${h}</div>` };
  const p = await page({ info });
  assert.strictEqual(p.$$('.i').length, 2);
  const around = p.$('.i').parent.kids;
  assert.strictEqual(around.indexOf(p.$('.i-body')), around.indexOf(p.$('.i')) + 1);
  const plain = await page();
  has(plain.text('.sst-morning'), 'phần mềm bán hàng bạn đã nối');
  has(plain.text('.sst-privacy'), 'Luật 91/2025');
});

test('N2, N3: late dictionary and language switch repaint words and numbers', async () => {
  const p = await page({ lang: 'none', routes: { [INSIGHTS]: insights({ ai: 1500 }) } });
  has(p.text(), 'sst.hero.lead');
  p.say('en');
  has(p.text('.sst-hero'), 'The A.I. sent 1,500 replies');
  p.say('vi');
  has(p.text('.sst-hero'), 'A.I. đã trả lời 1.500 tin');
  assert.ok(!p.text().includes('sst.'));
  assert.strictEqual(p.asked(INSIGHTS).length, 1);
});

test('K1: report time to the minute; 04:00 and 11:59 are saved, 03:59 and 12:00 show the server value again', async () => {
  const p = await page({ routes: morningServer({ on: true, at: '06:45' }) });
  const at = () => p.$('#sst-at');
  const sent = () => p.asked(`POST ${REPORT}`).map((form) => form.at);
  assert.deepStrictEqual([at().value, at().type, at().attrs.min, at().attrs.max], ['06:45', 'time', '04:00', '11:59']);
  assert.deepStrictEqual(['04:00', '11:50', '11:59', '03:59', '12:00', '', '07:60'].map(p.win.NaotaShopStats.calc.validAt), [true, true, true, false, false, false, false]);
  for (const good of ['04:00', '11:59']) assert.strictEqual((await p.pick('#sst-at', good), at().value), good);
  for (const bad of ['03:59', '12:00', '']) assert.strictEqual((await p.pick('#sst-at', bad), at().value), '11:59');
  at().fire('keydown', { key: '7' });
  await p.pick('#sst-at', '10:07');
  assert.deepStrictEqual(sent(), ['04:00', '11:59'], 'typed digits wait for leaving the box or Enter');
  at().fire('focusout');
  await settle();
  at().fire('keydown', { key: '5' });
  p.pick('#sst-at', '08:15');
  at().fire('keydown', { key: 'Enter' });
  at().fire('focusout');
  await settle();
  assert.deepStrictEqual([sent().slice(2), at().value, p.toasts.at(-1)[0]], [['10:07', '08:15'], '08:15', 'Đã đổi giờ gửi báo cáo thành 08:15']);
});

const shown = (el, icon) => assert.ok(el.classList.contains('sst-ico') && el.attrs['aria-hidden'] === 'true' && el.querySelector(`.icon-${icon}`), icon);

test('K2: the period button ends with a down arrow in every state', async () => {
  const p = await page();
  shown(p.$('#sst-period').kids.at(-1), 'chevron-down');
  p.click('#sst-period');
  p.picker.choose({ from: '2026-11-01', to: '2026-11-05' });
  await settle();
  shown(p.$('#sst-period').kids.at(-1), 'chevron-down');
  shown((await page({ picker: null })).$('#sst-period').kids.at(-1), 'chevron-down');
});

test('K3, K4: A.I. square left of the headline, a named picture before each tile name, nothing spoken', async () => {
  for (const p of [await showing({ ai: 48 }, {}), await page()]) {
    const [square, headline] = p.$('.sst-headline').kids;
    shown(square, 'sparkles');
    assert.ok(square.classList.contains('sst-spark') && headline.tag === 'h3');
    const names = p.$('.sst-tiles').kids.filter((kid) => kid.tag).map((tile) => tile.querySelector('h4') || tile.querySelector('.sst-h4'));
    ['users', 'zap', 'hand', 'inbox'].forEach((icon, i) => shown(names[i].kids[0], icon));
  }
  const bare = await page({ icons: false, routes: { [INSIGHTS]: insights({ ai: 5, hours: Array(24).fill(1) }) } });
  assert.deepStrictEqual([bare.$('.sst-ico'), bare.$('.sst-headline').kids[0].tag, bare.$('#sst-period').kids.at(-1).tag], [null, 'h3', 'span'], 'no picture leaves no empty box');
});

test('K5, K6: only the hour the sentence names has the ring; five axis labels ending at 23h', async () => {
  const hours = Array.from({ length: 24 }, (_, h) => ([9, 20].includes(h) ? 40 : 1)); // a tie: one ring all the same
  const p = await showing({ hours }, {});
  has(p.text('.sst-lead'), 'Đông nhất từ 9h tới 10h');
  assert.deepStrictEqual(p.$$('.sst-peak').map((column) => column.id), ['sst-hour-9']);
  assert.deepStrictEqual(p.$('.sst-axis').kids.map((label) => label.textContent), ['0h', '6h', '12h', '18h', '23h']);
  assert.strictEqual((await page()).$('.sst-peak'), null);
  const css = read('shop-stats.css');
  has(css, '.sst-peak i { box-shadow: 0 0 0 1px'); // no wider than the 1px side padding of a column
  assert.ok(css.includes('padding: 0 1px;') && !/animation|@keyframes/.test(css));
});

test('N4: a settings block that could not be read is read again on Retry and on refresh, a shown one is not', async () => {
  let down = true;
  const flaky = (data) => () => (down ? new Error('x') : data);
  const p = await page({ routes: { [INSIGHTS]: flaky(insights({ ai: 5 })), [`GET ${REPORT}`]: flaky({ ...MORNING }), [`GET ${PRIVACY}`]: new Error('x') } });
  down = false;
  await p.click('#sst-retry');
  assert.ok(!p.$('.sst-morning').hidden && p.$('.sst-privacy').hidden);
  has(p.text('.sst-hero'), '5 tin');
  await p.tab.refresh();
  assert.deepStrictEqual([p.asked(`GET ${REPORT}`).length, p.asked(`GET ${PRIVACY}`).length], [2, 3]);
});

test('6.4: destroy empties the box, stops listening, ignores late answers', async () => {
  const gate = later();
  const p = await page({ routes: { [INSIGHTS]: () => gate.promise } });
  p.click('#sst-period');
  p.tab.destroy();
  assert.strictEqual(p.picker.opened, null);
  gate.open(insights({ ai: 5 }));
  await settle();
  p.say('en');
  assert.deepStrictEqual([p.box.kids.length, p.heard['naota:i18n'].size], [0, 0]);
});

(async () => {
  let failed = 0;
  for (const [name, run] of cases) {
    const error = await Promise.resolve().then(run).then(() => null, (e) => e);
    if (error) failed += 1;
    console.log(error ? `FAIL ${name}\n${error.stack}` : `ok   ${name}`);
  }
  console.log(`${cases.length - failed}/${cases.length} passed`);
  process.exitCode = failed ? 1 : 0;
})();
