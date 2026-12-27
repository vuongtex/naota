/* node test_shop_stats.js : drives window.NaotaShopStats through a tiny fake page. */
'use strict';
require('./_sample_words.js');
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
      add: (c) => { if (!names().includes(c)) self.classList.toggle(c); }, remove: (c) => { if (names().includes(c)) self.classList.toggle(c); },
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
    return this.picked ?? (options.find((o) => 'selected' in o.attrs) || options[0] || this).attrs.value ?? '';
  }
  set value(v) { this.picked = v; }
  set innerHTML(html) {
    const active = this.doc.activeElement;
    // Browsers still report "change" and "focusout" for a focused control that is taken off the page.
    if (active && active !== this && this.contains(active)) active.blur(true);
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
  scrollIntoView() { this.doc.scrolledTo = this; }
  before(el) { el.moveTo(this, 0); } after(el) { el.moveTo(this, 1); }
  /** Like browsers: whatever holds the caret loses it when its box is moved, and reports that the owner left. */
  moveTo(mate, offset) {
    if (this.doc.activeElement && this.contains(this.doc.activeElement)) this.doc.activeElement.blur(true);
    this.parent.kids = this.parent.kids.filter((kid) => kid !== this);
    this.parent = mate.parent;
    this.parent.kids.splice(this.parent.kids.indexOf(mate) + offset, 0, this);
  }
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
  focus() {
    if (this.doc.activeElement === this) return;
    this.doc.activeElement?.blur();
    this.doc.activeElement = this;
    this.fire('focusin');
  }
  blur(removed = false) {
    if (this.doc.activeElement !== this) return;
    this.doc.activeElement = null;
    if (removed) this.fire('change');
    this.fire('focusout');
  }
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
async function page({ routes = {}, stored = {}, picker = fakePicker(), info = null, lang = 'vi', icons = true, width = 1280 } = {}) {
  const doc = { activeElement: null };
  const body = new Element(doc, 'body');
  const box = new Element(doc, 'div');
  box.parent = body;
  body.kids.push(box);
  doc.getElementById = (id) => body.querySelector(`#${id}`);
  const heard = {};
  const clock = { now: 0, jobs: new Map() };
  const queries = [];
  const fits = (query) => [...query.matchAll(/\((min|max)-width: (\d+)px\)/g)].every(([, end, px]) => (end === 'min' ? width >= px : width <= px));
  const win = {
    setTimeout: (fn, ms) => { const id = clock.jobs.size + 1; clock.jobs.set(id, { fn, at: clock.now + ms }); return id; },
    clearTimeout: (id) => { if (clock.jobs.has(id)) clock.jobs.get(id).fn = null; },
    matchMedia(query) {
      const list = { matches: fits(query), heard: new Set(), addEventListener: (_, fn) => list.heard.add(fn), removeEventListener: (_, fn) => list.heard.delete(fn) };
      queries.push([query, list]);
      return list;
    },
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
      if (calls.length > 60) await new Promise(() => {}); // a save loop must fail the test, not hang it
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
  p.wait = (ms) => {
    clock.now += ms;
    for (const job of clock.jobs.values()) if (job.fn && job.at <= clock.now) { const { fn } = job; job.fn = null; fn(); }
    return settle();
  };
  // The time box as browsers drive it: a "change" after every typed part and every step of the picker.
  const at = () => p.$('#sst-at');
  p.key = (key) => at().fire('keydown', { key });
  const report = (value) => { at().value = value; at().fire('change'); };
  p.type = (...parts) => { at().focus(); for (const part of parts) { p.key('1'); report(part); } };
  p.spin = (...steps) => { at().focus(); at().fire('pointerdown'); steps.forEach(report); };
  p.enter = () => { p.key('Enter'); at().fire('change'); return settle(); };
  p.leave = () => { p.doc.activeElement?.blur(); return settle(); };
  p.set = (...parts) => { p.type(...parts); return p.enter(); };
  p.shows = () => at().value;
  p.times = () => p.asked(`POST ${REPORT}`).filter((form) => 'at' in form).map((form) => form.at);
  p.resize = (...widths) => {
    for (width of widths) {
      for (const [query, list] of queries) if (list.matches !== fits(query)) { list.matches = !list.matches; for (const fn of list.heard) fn({ matches: list.matches }); }
      for (const fn of heard.resize || []) fn();
    }
  };
  /** Which of these come first when the page is read, or walked with Tab, from the top. */
  p.order = (...selectors) => { const all = box.all(() => true); return selectors.map((sel) => [sel, all.indexOf(p.$(sel))]).filter(([, i]) => i >= 0).sort((a, b) => a[1] - b[1]).map(([sel]) => sel).join(' '); };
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
  has(p.text('#sst-period'), '<d7>'); has(p.text('#sst-period'), '17/12 - 23/12');
});

test('2, 6.2: picking a range reloads, is remembered in the contract shape, button node survives', async () => {
  const p = await page();
  const button = p.$('#sst-period');
  button.fire('click');
  assert.ok(p.picker.opened.anchor === button && p.picker.opened.value.preset === 'd7');
  p.picker.choose({ from: '2026-11-01', to: '2026-11-05' }); await settle();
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
  for (const part of ['48 tin khách đã được A.I. trả lời giúp bạn', '80%', '48 phút', 'Ước lượng', 'mỗi tin A.I. trả lời tính là 1 phút', '9tin A.I.']) has(hero, part);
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
  has((await showing({ ai: 9 }, {})).text('.sst-hero'), 'kỳ trước chưa có số');
  has((await showing({ ai: 9 }, { ai: 9 })).text('.sst-hero'), 'bằng kỳ trước');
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
  for (const part of ['1.200', 'Thêm 5 khách', '12 giây', 'Nhanh hơn kỳ trước 50%', 'Bạn-', 'Tăng 20% so với kỳ trước']) has(tiles, part);
  assert.strictEqual(p.text('.sst-good'), 'Nhanh hơn kỳ trước 50%');
  assert.strictEqual((await showing({ wait_ai: 30 }, { wait_ai: 20 })).text('.sst-bad'), 'Chậm hơn kỳ trước 50%');
});

test('3 tile 4: waiting now is a real button that opens the inbox', async () => {
  const p = await page();
  assert.strictEqual(p.$('#sst-waiting').tag, 'button');
  has(p.text('#sst-waiting'), '3');
  p.click('#sst-waiting'); assert.strictEqual(p.waitingOpened, 1);
  has((await showing({}, {}, { needs_you: 0 })).text('#sst-waiting'), 'Không có ai đang chờ');
});

test('3 hours, 7.5: 24 columns, busiest in words, rest hours marked, legend, or no chart at all', async () => {
  const hours = Array.from({ length: 24 }, (_, h) => (h === 20 ? 40 : h));
  const p = await showing({ hours }, {});
  has(p.text(), 'Đông khách nhất từ 20h tới 21h');
  const columns = p.$$('.sst-col');
  assert.strictEqual(columns.length, 24);
  const rest = columns.filter((c) => c.classList.contains('sst-rest')).map((c) => Number(c.dataset.hour));
  assert.deepStrictEqual(rest, [0, 1, 2, 3, 4, 5, 6, 21, 22, 23]);
  has(p.text(), 'Giờ bạn nghỉ mà A.I. vẫn trực'); 
  assert.strictEqual(columns[0].querySelector('i').attrs.style, 'height:0');
  has(columns[20].querySelector('i').attrs.style, '100.0%');
  const quiet = await page();
  has(quiet.text(), 'Kỳ này chưa có tin nào.'); assert.ok(!quiet.$('.sst-chart'));
});

test('3 hours, 9: hover, tap and arrow keys read a column, one Tab stop', async () => {
  const p = await showing({ hours: Array.from({ length: 24 }, (_, h) => h) }, {});
  p.$('#sst-hour-9').querySelector('i').fire('mouseover'); assert.strictEqual(p.text('.sst-readout'), 'Từ 9h tới 10h: 9 tin');
  p.click('#sst-hour-4'); assert.strictEqual(p.text('.sst-readout'), 'Từ 4h tới 5h: 4 tin');
  p.$('#sst-hour-23').focus();
  assert.ok(p.doc.activeElement.fire('keydown', { key: 'ArrowLeft' }).prevented);
  assert.strictEqual(p.text('.sst-readout'), 'Từ 22h tới 23h: 22 tin');
  p.doc.activeElement.fire('keydown', { key: 'Home' }); assert.strictEqual(p.doc.activeElement.id, 'sst-hour-0');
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
  assert.ok(rows[0].querySelector('.logo-zalo'));
  rows[0].fire('click');
  assert.ok(rows[0].classList.contains('sst-open'));
});

test('3 bots: sorted, named, previous count', async () => {
  const p = await showing({ by_bot: { b2: 4, b1: 40, b9: 1 } }, { by_bot: { b1: 30 } });
  const rows = p.$$('.sst-row').map((r) => r.textContent.replace(/\s+/g, ' '));
  has(rows[0], 'Bot "Lan"'); has(rows[0], 'Kỳ trước: 30 tin'); has(rows[1], 'kỳ trước chưa có số'); has(rows[2], 'b9');
});

test('3: old numbers stay dimmed while loading, late answers are ignored', async () => {
  const gates = { '': later(), 'zalo:1': later(), 'telegram:2': later() };
  gates[''].open(insights({ ai: 5 }));
  const p = await page({ routes: { [INSIGHTS]: (q) => gates[q.account].promise } });
  p.pick('#sst-pick', 'zalo:1'); p.pick('#sst-pick', 'telegram:2');
  has(p.text('.sst-hero'), '5 tin');
  assert.strictEqual(p.$('.sst-body').attrs['aria-busy'], 'true');
  gates['telegram:2'].open(insights({ ai: 22 }, {}, { account: 'telegram:2' })); await settle();
  gates['zalo:1'].open(insights({ ai: 11 }, {}, { account: 'zalo:1' })); await settle();
  has(p.text('.sst-hero'), '22 tin');
  assert.strictEqual(p.$('.sst-body').attrs['aria-busy'], 'false');
});

test('3: failed load says why, old numbers go, retry works', async () => {
  let down = false;
  const p = await page({ routes: { [INSIGHTS]: () => (down ? new Error('mất <mạng>') : insights({ ai: 5 })) } });
  down = true; await p.tab.refresh(); has(p.text('.sst-body'), 'mất <mạng>');
  assert.strictEqual(p.$('.sst-hero'), null);
  down = false; await p.click('#sst-retry');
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
  assert.ok(!p.$('#sst-on').checked && p.$('.sst-more').hidden);
  p.$('#sst-on').focus(); p.tick('#sst-on');
  assert.strictEqual(p.$('#sst-on').checked, false, 'shows what the server holds until it answers');
  await settle();
  assert.deepStrictEqual(p.asked(`POST ${REPORT}`), [{ action: 'save', on: '1' }]);
  assert.deepStrictEqual([p.$('#sst-on').checked, p.doc.activeElement.id], [true, 'sst-on']);
  assert.deepStrictEqual(p.toasts, [['Đã bật: mỗi sáng 07:00 Naota gửi báo cáo', 'ok']]);
  p.type('05:30'); p.leave(); await p.tick('#sst-pos');
  assert.deepStrictEqual(p.asked(`POST ${REPORT}`).slice(1), [{ action: 'save', at: '05:30' }, { action: 'save', pos: '1' }]);
  assert.strictEqual(p.$('#sst-at').value, '05:30');
  assert.deepStrictEqual(p.toasts.slice(1).map((x) => x[0]), ['Đã đổi giờ gửi báo cáo thành 05:30', 'Báo cáo sáng sẽ kèm đơn và doanh thu hôm qua từ POS']);
});

test('4: failed or refused save returns to the server value with a reason', async () => {
  for (const [save, why] of [[new Error('hết phiên'), 'hết phiên'], [{ ...MORNING }, 'không nhận']]) {
    const p = await page({ routes: morningServer({}, { save }) });
    await p.tick('#sst-on');
    assert.deepStrictEqual([p.$('#sst-on').checked, p.toasts[0][1]], [false, 'error']);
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
    p.click('#sst-send'); await p.click('#sst-send');
    assert.deepStrictEqual(p.asked(`POST ${REPORT}`), [{ action: 'send' }]);
    return p.toasts[0];
  };
  assert.deepStrictEqual(await sendTo({}), [DICT.vi['sst.sent.app'], 'ok']);
  assert.deepStrictEqual(await sendTo({ zalo: { sent: true } }), [DICT.vi['sst.sent.both'], 'ok']);
  has((await sendTo({ zalo: { sent: false, error: 'bị chặn' } }))[0], 'Zalo chưa nhận: bị chặn');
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
  has(p.text('.sst-ask'), 'quá 90 ngày'); has(p.text('.sst-ask'), 'không lấy lại được');
  assert.strictEqual(p.doc.activeElement.id, 'sst-keep-no');
  await p.click('#sst-keep-yes');
  assert.deepStrictEqual(p.asked(`POST ${PRIVACY}`), [{ retention_days: '90' }]); assert.strictEqual(p.$('#sst-keep').value, '90'); has(p.toasts[0][0], '90 ngày');
  await p.pick('#sst-keep', 0);
  assert.strictEqual(p.$('.sst-ask'), null); assert.strictEqual(p.$('#sst-keep').value, '0');
});

test('5: saying no (button or Escape) or a failed save returns the choice', async () => {
  const p = await page({ routes: { [`POST ${PRIVACY}`]: new Error('đĩa đầy') } });
  p.pick('#sst-keep', 30); p.click('#sst-keep-no');
  assert.strictEqual(p.$('#sst-keep').value, '0');
  p.pick('#sst-keep', 30);
  assert.ok(p.doc.activeElement.fire('keydown', { key: 'Escape' }).stopped);
  assert.strictEqual(p.$('#sst-keep').value, '0');
  assert.strictEqual(p.asked(`POST ${PRIVACY}`).length, 0);
  p.pick('#sst-keep', 30); await p.click('#sst-keep-yes');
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
  has(plain.text('.sst-morning'), 'POS đã nối vào bộ não chính'); has(plain.text('.sst-privacy'), 'Luật 91/2025');
});

test('N2, N3: late dictionary and language switch repaint words and numbers', async () => {
  const p = await page({ lang: 'none', routes: { [INSIGHTS]: insights({ ai: 1500 }) } });
  has(p.text(), 'sst.hero.lead'); 
  p.say('en');
  has(p.text('.sst-hero'), 'The AI answered 1,500 messages in your place');
  p.say('vi');
  has(p.text('.sst-hero'), '1.500 tin khách đã được A.I. trả lời giúp bạn');
  assert.ok(!p.text().includes('sst.'));
  assert.strictEqual(p.asked(INSIGHTS).length, 1);
});

test('K1: report time to the minute; 04:00 and 11:59 are saved, 03:59 and 12:00 show the server value again', async () => {
  const p = await page({ routes: morningServer({ on: true, at: '06:45' }) });
  const { value, type, attrs } = p.$('#sst-at');
  assert.deepStrictEqual([value, type, attrs.min, attrs.max], ['06:45', 'time', '04:00', '11:59']);
  assert.deepStrictEqual(['04:00', '11:50', '11:59', '03:59', '12:00', '', '07:60'].map(p.win.NaotaShopStats.calc.validAt), [true, true, true, false, false, false, false]);
  const leaveWith = async (time) => { p.type(time); await p.leave(); return p.shows(); };
  for (const good of ['04:00', '11:59']) assert.strictEqual(await leaveWith(good), good);
  for (const bad of ['03:59', '12:00', '']) assert.strictEqual(await leaveWith(bad), '11:59');
  assert.deepStrictEqual(p.times(), ['04:00', '11:59']);
});

const shown = (el, icon) => assert.ok(el.classList.contains('sst-ico') && el.attrs['aria-hidden'] === 'true' && el.querySelector(`.icon-${icon}`), icon);

test('K2: the period button ends with a down arrow in every state', async () => {
  const p = await page();
  shown(p.$('#sst-period').kids.at(-1), 'chevron-down');
  p.click('#sst-period'); p.picker.choose({ from: '2026-11-01', to: '2026-11-05' }); await settle();
  shown(p.$('#sst-period').kids.at(-1), 'chevron-down');
  shown((await page({ picker: null })).$('#sst-period').kids.at(-1), 'chevron-down');
});

test('K3, K4: A.I. square left of the headline, a named picture before each tile name, nothing spoken', async () => {
  for (const p of [await showing({ ai: 48 }, {}), await page()]) {
    const [square, headline] = p.$('.sst-headline').kids;
    shown(square, 'sparkles');
    assert.ok(square.classList.contains('sst-spark') && headline.attrs.role === 'heading');
    const names = p.$('.sst-tiles').kids.filter((kid) => kid.tag).map((tile) => tile.querySelector('.sst-h4'));
    ['users', 'zap', 'hand', 'inbox'].forEach((icon, i) => shown(names[i].kids[0], icon));
  }
  const bare = await page({ icons: false, routes: { [INSIGHTS]: insights({ ai: 5, hours: Array(24).fill(1) }) } });
  assert.deepStrictEqual([bare.$('.sst-ico'), bare.$('.sst-headline').kids[0].tag, bare.$('#sst-period').kids.at(-1).tag], [null, 'div', 'span'], 'no picture leaves no empty box');
});

test('K5, K6: only the hour the sentence names has the ring; five axis labels ending at 23h', async () => {
  const hours = Array.from({ length: 24 }, (_, h) => ([9, 20].includes(h) ? 40 : 1)); // a tie: one ring all the same
  const p = await showing({ hours }, {});
  has(p.text('.sst-lead'), 'Đông khách nhất từ 9h tới 10h');
  assert.deepStrictEqual(p.$$('.sst-peak').map((column) => column.id), ['sst-hour-9']);
  assert.deepStrictEqual(p.$('.sst-axis').kids.map((label) => label.textContent), ['0h', '6h', '12h', '18h', '23h']);
  assert.strictEqual((await page()).$('.sst-peak'), null);
});

/** A server that answers only when told to. most: the largest number of saves ever waiting together. */
async function slowPage() {
  const routes = morningServer({ on: true });
  const [waiting, save] = [[], routes[`POST ${REPORT}`]];
  let most = 0;
  routes[`POST ${REPORT}`] = (form) => new Promise((done) => {
    waiting.push((why) => done(why ? new Error(why) : save(form)));
    most = Math.max(most, waiting.length);
  });
  return Object.assign(await page({ routes }), {
    held: routes[`GET ${REPORT}`], most: () => most, answer: (why) => { waiting.shift()(why); return settle(); },
  });
}

test('K7.1: typed time and Enter, then leaving: one save, one message, nothing more ever', async () => {
  const p = await page({ routes: morningServer({ on: true }) });
  p.type('06:00', '06:04', '06:45'); await p.wait(9000);
  assert.deepStrictEqual(p.times(), [], 'half a time is never sent');
  await p.enter();
  for (let i = 0; i < 5; i += 1) await p.wait(9000);
  assert.strictEqual(p.doc.activeElement?.id, 'sst-at', 'typing can go on');
  await p.leave(); await p.wait(9000);
  assert.deepStrictEqual([p.times(), p.toasts], [['06:45'], [['Đã đổi giờ gửi báo cáo thành 06:45', 'ok']]]);
});

test('K7.2: leaving saves once; a picker that reports many changes saves once, by itself or on leaving', async () => {
  const p = await page({ routes: morningServer({ on: true }) });
  p.type('06:45'); await p.leave(); p.spin('07:45', '08:45'); await p.wait(1000);
  p.spin('08:10', '08:20'); await p.wait(1000);
  assert.deepStrictEqual(p.times(), ['06:45']);
  await p.wait(9000); await p.leave(); p.spin('09:20', '09:30'); await p.leave();
  await p.wait(9000);
  assert.deepStrictEqual(p.times(), ['06:45', '08:20', '09:30']);
  p.type('10:30'); // keys first, then the picker opened from the keyboard
  p.key(' ');
  p.$('#sst-at').value = '10:40'; p.$('#sst-at').fire('change'); await p.wait(9000);
  p.spin('11:40'); // the picker first, then keys: the wait must not send half a time
  p.type('01:40'); await p.wait(9000); p.type('11:15'); p.tab.destroy(); await settle();
  assert.deepStrictEqual(p.times().slice(3), ['10:40', '11:15']);
});

test('K7.3, K7.8: unchanged, out of range or empty: no save; a failed save says why once and is not retried', async () => {
  const p = await slowPage();
  p.$('#sst-at').focus(); await p.enter();
  for (const parts of [['06:00', '07:00'], ['03:59'], ['12:00'], ['']]) {
    await p.set(...parts);
    assert.strictEqual(p.shows(), '07:00');
  }
  assert.deepStrictEqual(p.times(), []);
  await p.set('06:45'); p.key('Shift'); await p.answer('đĩa đầy');
  assert.strictEqual(p.shows(), '07:00');
  await p.leave(); await p.wait(9000);
  assert.deepStrictEqual([p.times(), p.toasts], [['06:45'], [['Chưa lưu được: đĩa đầy', 'error']]]);
});

test('K7.4, K7.5: the last time set wins on a slow server, saves never wait side by side', async () => {
  const p = await slowPage();
  await p.set('06:45'); await p.set('12:30');
  assert.strictEqual(p.shows(), '06:45', 'back to the last good time, not to the server one');
  await p.set('08:00');
  await p.set('07:00'); // where it started, still a real change
  assert.deepStrictEqual(p.times(), ['06:45']);
  for (let i = 0; i < 3; i += 1) assert.strictEqual((await p.answer(), p.shows()), '07:00');
  assert.deepStrictEqual([p.times(), p.held().at, p.most()], [['06:45', '08:00', '07:00'], '07:00', 1]);
  assert.deepStrictEqual(p.toasts.map(([text]) => text.slice(-5)), ['06:45', '08:00', '07:00']);
});

test('K7.6: first save fails and the second works, then the other way round', async () => {
  for (const [first, second, end] of [['lỗi', '', '08:00'], ['', 'lỗi', '06:45']]) {
    const p = await slowPage();
    await p.set('06:45'); await p.set('08:00'); await p.answer(first);
    assert.strictEqual(p.shows(), '08:00');
    await p.answer(second);
    assert.deepStrictEqual([p.shows(), p.held().at, p.toasts.length], [end, end, 2]);
  }
});

test('K7.7: an old answer, a new language, fresh numbers or another tick leave half a time and the caret alone', async () => {
  const p = await slowPage();
  await p.set('06:45');
  await p.tick('#sst-on'); // turning the report off must wait for the box to be left
  const box = p.$('#sst-at');
  p.type(''); await p.answer(); p.say('en'); await p.tab.refresh(); await p.answer();
  await p.wait(9000);
  assert.ok(p.$('#sst-at') === box && p.doc.activeElement === box);
  assert.deepStrictEqual([p.shows(), p.held().on, p.$('.sst-more').hidden], ['', false, false]);
  await p.leave();
  assert.deepStrictEqual([p.shows(), p.times(), p.$('.sst-more').hidden], ['06:45', ['06:45'], true]);
});

test('K7: leaving the box by pressing a tick keeps that tick; a queued time is sent even after the tab is gone', async () => {
  const p = await slowPage();
  p.type('06:45');
  const tick = p.$('#sst-pos');
  await p.leave(); await p.answer();
  assert.strictEqual(p.$('#sst-pos'), tick, 'not redrawn between press and release');
  p.tick('#sst-pos'); p.type('08:00'); p.tab.destroy(); await settle(); await p.answer();
  await p.answer();
  assert.deepStrictEqual([p.held().at, p.held().pos, p.toasts.length], ['08:00', true, 1]);
});

test('K9: names only; the channel name tells twins apart; codes are never shown', async () => {
  const accounts = [['zalo_personal:11', 'Lan'], ['zalo_oa:22', 'Lan'], ['zalo_oa:33', 'zalo_oa:33'], ['tele:44', 'tele:44'], ['zalo_oa:55', 'Kho']]
    .map(([id, name]) => ({ id, name, channel: id.split(':')[0] }));
  const by_account = Object.fromEntries(accounts.map((a, i) => [a.id, { ai: 9 - i, human: 0, customer: 0 }]));
  const channels = [{ id: 'zalo_personal', nhan: 'Zalo <cá nhân>', extra: 1 }, { id: 'zalo_oa', nhan: 'Zalo OA' }];
  const names = async (extra) => {
    const p = await showing({ by_account }, {}, { accounts, ...extra });
    const options = p.$('#sst-pick').all((e) => e.tag === 'option').slice(1).map((o) => o.textContent);
    assert.deepStrictEqual(p.$$('.sst-row').map((r) => r.querySelector('.sst-name').textContent.trim()), options);
    return options;
  };
  assert.deepStrictEqual(await names({ channels }), ['Lan (Zalo <cá nhân>)', 'Lan (Zalo OA)', 'Zalo OA 33', '44', 'Kho']);
  assert.deepStrictEqual(await names(), ['Lan', 'Lan', '33', '44', 'Kho']);
});

test('K8, K10 to K14: what a test without a real browser can see of the layout', async () => {
  const css = read('shop-stats.css').replace(/\/\*.*?\*\//gs, '');
  const rule = (selector) => { const at = css.indexOf(`\n${selector} {`); assert.ok(at >= 0, selector); return css.slice(at, css.indexOf('}', at)); };
  const p = await showing({ hours: Array(24).fill(1), ai: 1 }, {});
  assert.deepStrictEqual(p.$('#sst-period').kids.map((kid) => kid.attrs.class), ['sst-ico', 'sst-when', 'sst-ico']); // K10: only the words may wrap
  assert.ok(!rule('.sst-period').includes('wrap'));
  for (const grid of ['.sst', '.sst-body']) has(rule(grid), 'grid-template-columns: minmax(0, 1fr)'); // K8
  assert.ok(!/overflow(-x)?: *(hidden|clip)/.test(rule('.sst') + rule('.sst-body') + rule('.sst-card')));
  assert.ok(!/tiles[^}]*auto-f|auto-f[^}]*tiles/.test(css) && !/repeat\(3[^}]*sst-tiles|sst-tiles \{[^}]*repeat\(3/.test(css)); // K11
  has(rule('.sst-peak'), 'padding: 0 var(--sst-ring)'); // K12: the ring stays inside its own column
  has(rule('.sst-peak i'), '0 0 0 var(--sst-ring)');
  assert.ok(!/animation|@keyframes/.test(css));
  assert.strictEqual(p.box.all((e) => /^h\d$/.test(e.tag)).length, 0); // K13: no tag the page around can restyle
  assert.strictEqual(p.box.all((e) => e.attrs.role === 'heading' && e.attrs['aria-level'] === '3').length, 4);
  has(rule('.sst-title'), 'text-transform: none');
  assert.ok(!/opacity: *0?\.|text[23]/.test(rule('.sst-tick:has(input:disabled)'))); // K14
});

/** What an account's bar paints on a track of 300px: [whole, A.I. part, owner part]. */
function painted(row) {
  const width = (el) => (el ? el.attrs.style.match(/([\d.]+)%/)[1] / 100 : 0);
  const used = row.querySelector('.sst-bar').kids[0];
  const whole = Math.max(Number((used.attrs.style.match(/max\(([\d.]+)px/) || [])[1] || 0), width(used) * 300);
  return [whole, ...['.sst-ai', '.sst-you'].map((side) => Math.round(whole * width(used.querySelector(side))))];
}
const bars = async (...replies) => {
  const by_account = Object.fromEntries(replies.map(([ai, human, customer = 0], i) => [`zalo:${i}`, { ai, human, customer }]));
  const rows = (await showing({ by_account }, {})).$$('.sst-row');
  return rows.map((row) => ({ paint: painted(row), text: row.textContent, share: row.querySelector('.sst-share').textContent }));
};

test('K15.1: 50 replies fill the bar, 10 fill a fifth; each is split by its own A.I. and owner replies', async () => {
  const [a, b] = await bars([40, 10], [5, 5]);
  assert.deepStrictEqual([a.paint, b.paint], [[300, 240, 60], [60, 30, 30]]);
  assert.deepStrictEqual([a.share, b.share], ['A.I. lo 80%', 'A.I. lo 50%']);
});

test('K15.2: one reply next to 5,000 still shows, and the order of lengths is the order of counts', async () => {
  const [top, middle, last] = (await bars([4000, 1000], [1, 0], [900, 100])).map((bar) => bar.paint[0]);
  assert.ok(top === 300 && top > middle && middle > last && last >= 2, [top, middle, last].join());
});

test('K15.3, K15.4: a silent side has no colour, equals are both full, a lone one is full, customer messages do not count', async () => {
  const [ai, human] = await bars([9, 0], [0, 9]);
  assert.deepStrictEqual([ai.paint, human.paint, ai.share, human.share], [[300, 300, 0], [300, 0, 300], 'A.I. lo 100%', 'A.I. lo 0%']);
  assert.deepStrictEqual((await bars([1, 2])).map((bar) => bar.paint), [[300, 100, 200]]);
  const [busy, chatty] = await bars([20, 0, 1], [1, 1, 9000]);
  assert.deepStrictEqual([busy.paint[0], chatty.paint[0]], [300, 30]);
  has(chatty.text, 'Khách nhắn 9.000 tin');
});

const due = (p) => p.$('#sst-waiting').classList.contains('sst-due');
test('K16.5: the waiting tile stands out from one waiting chat on, and only then', async () => {
  for (const [needs_you, want] of [[0, false], [undefined, false], [null, false], [1, true], [12, true]]) {
    assert.strictEqual(due(await showing({}, {}, { needs_you })), want, String(needs_you));
  }
});

test('K16.6: fresh numbers put the mark on and take it off, the tile opens the list either way', async () => {
  let needs_you = 0;
  const p = await page({ routes: { [INSIGHTS]: () => insights({}, {}, { needs_you }) } });
  const seen = [];
  for (needs_you of [0, 2, 0]) { await p.tab.refresh(); seen.push(due(p)); p.click('#sst-waiting'); }
  assert.deepStrictEqual([seen, p.waitingOpened], [[false, true, false], 3]);
});

test('8d, K16: nothing is smaller than what customers have today, the mark takes no room', () => {
  const css = read('shop-stats.css').replace(/\/\*.*?\*\//gs, '');
  const declared = (selector, prop) => {
    const at = css.indexOf(`\n${selector} {`);
    assert.ok(at >= 0, selector);
    const hit = css.slice(at, css.indexOf('}', at)).match(new RegExp(`[ {;]${prop}: ([^;]+);`));
    return hit ? hit[1].replace(/var\((--sst-[\w-]+)\)/g, (_, name) => declared('.sst', name)) : '';
  };
  const least = (selector, prop, floor) => assert.ok(parseFloat(declared(selector, prop).replace('max(', '')) >= floor, `${selector} ${prop}: ${declared(selector, prop)}`);
  least('.sst-btn, .sst select, .sst-at', 'min-height', 34);
  least('.sst-settings', '--sst-tap', 40);
  for (const [selector, floor] of [['.sst', 14], ['.sst-headline .sst-title', 19], ['.sst-title', 15], ['.sst-pair b', 15], ['.sst-share', 15],
    ['.sst-fact b, .sst-big', 24], ['.sst-h4', 13], ['.sst small', 13], ['.sst-why, .sst-note', 13], ['.sst-delta', 12.5],
    ['.sst-nums', 12.5], ['.sst-legend', 12.5], ['.sst-foot', 12.5], ['.sst-axis', 11.5]]) least(selector, 'font-size', floor);
  least('.sst-chart', 'height', 120);
  assert.strictEqual(declared('.sst-chart', 'box-sizing'), 'content-box', 'room for the ring is on top of the 120px');
  // Thresholds may only change the two sizes that are checked here.
  const later = [...css.slice(css.indexOf('@container')).matchAll(/font-size: ([\d.]+)px/g)].map((m) => Number(m[1]));
  assert.ok(Math.min(...later) >= 15);
  assert.ok(/inset/.test(declared('.sst-due', 'box-shadow')) && !/border-width|padding|animation/.test(css.match(/\n\.sst-due \{[^}]*/)[0]));
});

const CSS = read('shop-stats.css').replace(/\/\*.*?\*\//gs, '');
test('K11, K17: blocks sit side by side no later than customers are used to, tiles are two or four in a row', () => {
  const from = Object.fromEntries([...CSS.matchAll(/@container \(width >= (\d+)px\) \{\s*(\S+) \{ grid-template-columns: repeat\((\d)/g)].map((m) => [m[2], [Number(m[1]), m[3]]]));
  for (const [name, most, columns] of [['.sst-tiles', 614, '4'], ['.sst-facts', 586, '3'], ['.sst-lists', 652, '2']]) {
    assert.ok(from[name][0] <= most && from[name][1] === columns, `${name}: ${from[name]}`);
  }
  assert.deepStrictEqual([...CSS.matchAll(/\.sst-tiles \{ grid-template-columns: ([^;]+)/g)].map((m) => m[1][7]), ['2', '4']);
});

test('K18: every control and reason is in sight in each state, the reason right under the box it locks', async () => {
  const always = ['#sst-on', '#sst-send', '#sst-keep'];
  const info = { btn: (n) => `<button class="i">${n}</button>`, body: (h) => `<div hidden>${h}</div>` };
  for (const [state, open] of [[{ on: true, zalo_ready: false }, true], [{ on: true }, true], [{}, false], [{ allowed: false }, false]]) {
    const p = await page({ info, routes: morningServer(state) });
    for (const id of [...always, ...(open ? ['#sst-at', '#sst-pos', '#sst-zalo'] : [])]) {
      for (let at = p.$(id); at; at = at.parent) assert.ok(!at.hidden, `${id} in ${JSON.stringify(state)}`);
    }
    assert.deepStrictEqual([p.$$('.i').length, p.$('.sst-more').hidden], [2, !open]);
    const why = p.$('.sst-why');
    assert.strictEqual(Boolean(why), state.zalo_ready === false || state.allowed === false);
    if (open && why) assert.ok(why.parent === p.$('#sst-zalo').parent.parent);
  }
  assert.ok(/\.sst-settings:not\(:has\(> :not\(\[hidden\]\)\)\) \{ display: none/.test(CSS), 'two unread blocks leave no empty frame');
  assert.ok(/min-width: 761px\)[^{]*\{\s*\.sst-settings \{ --sst-tap: 32px/.test(CSS));
});

test('K19, K23: the extra figure ends the line of figures, takes no height, hangs under it when there is no room, never on the bar', async () => {
  const p = await showing({ by_account: { 'zalo:1': { ai: 4, human: 1, customer: 7 } }, by_bot: { b1: 4 } }, {});
  assert.strictEqual(p.$$('.sst-nums').length, 2);
  for (const line of p.$$('.sst-nums')) assert.ok(line.kids.at(-1).classList.contains('sst-extra'));
  const [line, extra] = ['.sst-nums', '.sst-extra'].map((name) => CSS.match(new RegExp(`\\n\\${name} \\{([^}]*)`))[1]);
  for (const part of ['flex-wrap: wrap', 'gap: 0 ']) has(line, part);
  for (const part of ['height: 0;', 'visibility: hidden', 'pointer-events: none', 'z-index: 1']) has(extra, part);
  assert.ok(!/position: absolute/.test(extra) && !/overflow/.test(line + extra));
});

test('K23: only the row pointed at last shows its extra figure, by mouse, finger or keyboard', async () => {
  const p = await showing({ by_account: { 'zalo:1': { ai: 9, human: 1, customer: 7 }, 'telegram:2': { ai: 4, human: 1, customer: 7 } }, by_bot: { b1: 4 } }, {});
  const [a, b, bot] = p.$$('.sst-row');
  const open = () => p.$$('.sst-row').flatMap((row, i) => (row.classList.contains('sst-open') ? [i] : []));
  const tap = (row) => { row.fire('pointerdown', { pointerType: 'touch' }); row.fire('mouseover'); row.focus(); row.fire('click'); return open(); };
  assert.deepStrictEqual([tap(a), tap(b), tap(bot), tap(bot)], [[0], [1], [2], []], 'a second tap puts it away');
  p.$('.sst-foot').fire('mouseover'); await p.leave(); a.fire('mouseover');
  assert.deepStrictEqual(open(), [0]);
  p.box.fire('mouseleave'); assert.deepStrictEqual(open(), []);
  a.focus(); b.querySelector('.sst-bar').fire('mouseover'); assert.deepStrictEqual(open(), [1]);
  p.$('.sst-foot').fire('mouseover');
  assert.deepStrictEqual(open(), [0], 'the row with the caret shows again');
  p.$('#sst-waiting').focus(); assert.deepStrictEqual(open(), []);
  assert.ok(/\.sst-open \.sst-extra \{ visibility: visible/.test(CSS) && !/(hover|focus) \.sst-extra/.test(CSS));
});

const BLOCKS = ['.sst-top', '.sst-hero', '.sst-tiles', '.sst-morning', '.sst-privacy', '.sst-chart', '.sst-foot'];
const WIDE_ORDER = [0, 3, 4, 1, 2, 5, 6].map((i) => BLOCKS[i]).join(' ');
const PHONE_ORDER = WIDE_ORDER; // 1.177.0 keeps the settings on top on phones too
const FULL = insights({ ai: 5, hours: Array(24).fill(1), by_account: { 'zalo:1': { ai: 4, human: 1, customer: 7 } } });
const fullPage = (width, routes) => page({ width, routes: { ...morningServer({ on: true }), [INSIGHTS]: FULL, ...routes } });

test('K22.1: the settings are read before the figures at every width, every control on both sides', async () => {
  for (const width of [320, 360, 760, 761, 820, 1280]) {
    const p = await fullPage(width);
    for (const now of [width, width > 760 ? 760 : 761, width]) {
      p.resize(now);
      assert.strictEqual(p.order(...BLOCKS), now > 760 ? WIDE_ORDER : PHONE_ORDER, `${width} to ${now}`);
      for (const id of ['#sst-period', '#sst-pick', '#sst-waiting', '#sst-on', '#sst-send', '#sst-at', '#sst-pos', '#sst-zalo', '#sst-keep', '#sst-hour-0', '.sst-row']) assert.strictEqual(p.$$(id).length, 1, id);
    }
  }
});

test('K22: the height of the window decides nothing, a keyboard sliding in moves nothing', () => assert.ok(!/@media[^{]*(min|max)-height/.test(CSS)));

test('K22.2: half a time, its caret and no save survive every crossing; then Enter saves once', async () => {
  for (const width of [360, 1280]) {
    const p = await fullPage(width);
    const box = p.$('#sst-at');
    let left = 0; box.addEventListener('focusout', () => { left += 1; });
    p.type(''); // the hour is in, the minutes are not: browsers give no value yet 
    p.resize(800, 360, 1280, 500, 900, 360); await p.wait(9000);
    assert.ok(p.$('#sst-at') === box && p.doc.activeElement === box && p.doc.scrolledTo === box);
    assert.deepStrictEqual([left, p.shows(), p.times()], [0, '', []]);
    p.type('06:45'); p.resize(1280, 360); await p.wait(9000);
    assert.deepStrictEqual([p.shows(), p.times()], ['06:45', []], 'typed in full is still not finished');
    await p.enter(); await p.leave();
    assert.deepStrictEqual([p.times(), p.toasts.length], [['06:45'], 1]);
  }
});

test('K22.3: the caret stays on any control; the question, an open row and the hour being read stay too', async () => {
  const p = await fullPage(360);
  for (const id of ['sst-period', 'sst-waiting', 'sst-hour-3', 'sst-keep', 'sst-pos']) {
    p.$(`#${id}`).focus();
    p.resize(1280); assert.strictEqual(p.doc.activeElement?.id, id);
    p.resize(360); assert.strictEqual(p.doc.activeElement?.id, id);
  }
  p.$('#sst-hour-3').focus(); const read = p.text('.sst-readout');
  p.pick('#sst-keep', 90); p.click('.sst-row'); p.$('#sst-keep-no').focus();
  p.$('.sst-row').fire('mouseover'); p.resize(1280, 360, 1280);
  assert.strictEqual(p.doc.activeElement.id, 'sst-keep-no');
  assert.ok(p.$('.sst-ask') && p.$('.sst-row').classList.contains('sst-open'));
  assert.deepStrictEqual([p.text('.sst-readout'), p.asked('POST /privacy/settings').length], [read, 0]);
});

test('K22.4: without figures the settings still come first; reloads leave the typing alone; a closed tab hears nothing', async () => {
  const gate = later();
  let answer = gate.promise; const p = await fullPage(360, { [INSIGHTS]: () => answer });
  const frame = ['.sst-top', '.sst-first', '.sst-error', '.sst-morning', '.sst-privacy'];
  assert.strictEqual(p.order(...frame), '.sst-top .sst-morning .sst-privacy .sst-first');
  await p.tick('#sst-pos');
  assert.ok(p.$('#sst-pos').checked, 'usable while loading');
  p.type(''); const box = p.$('#sst-at');
  gate.open(new Error('mất mạng')); await settle();
  assert.strictEqual(p.order(...frame), '.sst-top .sst-morning .sst-privacy .sst-error');
  assert.ok(p.$$('.sst-body')[1].hidden, 'no empty box, so no gap after the settings');
  answer = FULL; p.tab.refresh();
  assert.ok(!p.$('.sst-settings').attrs['aria-busy'] && p.$$('.sst-body').every((part) => part.attrs['aria-busy'] === 'true'));
  await settle();
  assert.strictEqual(p.order(...BLOCKS), PHONE_ORDER);
  assert.deepStrictEqual([p.$('#sst-at') === box, p.doc.activeElement === box, p.shows(), p.times()], [true, true, '', []]);
  p.tab.destroy(); p.resize(1280, 360); assert.strictEqual(p.box.kids.length, 0);
  const half = await fullPage(360, { [`GET ${REPORT}`]: new Error('x') });
  assert.ok(half.$('.sst-morning').hidden && !half.$('.sst-privacy').hidden);
  assert.strictEqual(half.order('.sst-tiles', '.sst-privacy', '.sst-chart'), '.sst-privacy .sst-tiles .sst-chart');
});

/** A report whose reason is in the language of the moment it was asked; answers wait in `gates` once `slow` is on. */
async function wordyPage(start = {}) {
  const routes = morningServer({ on: true, zalo_ready: false, ...start });
  const s = { slow: false, down: false, gates: [] };
  const wordy = (inner) => (form) => {
    const why = `lý do ${s.page ? s.page.win.lang : 'vi'}`;
    const answer = () => (s.down ? new Error('x') : { ...inner(form), zalo_why: why });
    return s.slow ? new Promise((done) => { s.gates.push(() => { done(answer()); return settle(); }); }) : answer();
  };
  for (const name of Object.keys(routes)) routes[name] = wordy(routes[name]);
  s.page = await page({ routes });
  return s;
}
const why = (p) => p.text('.sst-why');

test('K24: a new language brings the reason in that language, the time being typed and the caret stay', async () => {
  const { page: p } = await wordyPage();
  assert.strictEqual(why(p), 'lý do vi');
  p.type(''); const box = p.$('#sst-at');
  p.say('en'); await settle();
  assert.strictEqual(why(p), 'lý do en');
  assert.deepStrictEqual([p.$('#sst-at') === box, p.doc.activeElement === box, p.shows(), p.times(), p.toasts], [true, true, '', [], []]);
});

test('K24: two switches answered the wrong way round end with the last; a dead server leaves the old reason, silently', async () => {
  const s = await wordyPage();
  s.slow = true; s.page.say('en'); s.page.say('fr');
  await s.gates[1](); assert.strictEqual(why(s.page), 'lý do fr'); await s.gates[0](); assert.strictEqual(why(s.page), 'lý do fr');
  s.slow = false; s.down = true; s.page.say('vi'); await settle();
  assert.deepStrictEqual([why(s.page), s.page.toasts, s.page.$('.sst-morning').hidden], ['lý do fr', [], false]);
});

test('K24: with saves on their way, no older answer undoes a time or a tick, nor brings the old language back', async () => {
  const s = await wordyPage();
  const p = s.page; s.slow = true;
  await p.set('06:45'); await p.tick('#sst-pos'); // the tick waits behind the time
  p.say('en'); await settle(); // gates: the time, then the reading
  await s.gates[1]();
  assert.deepStrictEqual([p.shows(), why(p)], ['06:45', 'lý do en']);
  await s.gates[0]();
  assert.deepStrictEqual([p.shows(), why(p)], ['06:45', 'lý do en'], 'the save was asked in the old language');
  p.say('fr'); await s.gates[2](); // the tick is on now, the reading asked before that says so too late
  assert.ok(p.$('#sst-pos').checked);
  await s.gates[3]();
  assert.deepStrictEqual([p.shows(), p.$('#sst-pos').checked, why(p), p.times()], ['06:45', true, 'lý do fr', ['06:45']]);
});

test('K25: the picture of a tile is one line tall and starts with the first line of the name', () => {
  assert.ok(/\.sst-h4 \{[^}]*align-items: flex-start/.test(CSS) && !/\.sst-h4[^{}]*\{[^}]*align-items: center/.test(CSS));
  assert.ok(/\.sst-h4 \.sst-ico \{ height: calc\(var\(--sst-line\) \* 1em\)/.test(CSS));
});

test('K20: the "i" of the deletion block shares a box with its picker, the one of the report a row that never wraps', async () => {
  const p = await page({ info: { btn: () => '<button class="i">i</button>', body: () => '<div hidden></div>' } });
  assert.deepStrictEqual(p.$$('.i').map((mark) => mark.parent.attrs.class), ['sst-line', 'sst-choice']);
  assert.strictEqual(p.$('.sst-choice').kids.find((kid) => kid.tag).id, 'sst-keep');
  assert.ok(!/wrap/.test(CSS.match(/\n\.sst-line, \.sst-choice \{[^}]*/)[0]));
});

test('K21: a number and its unit cannot be parted, with the A.I. and the owner, in the tile and on top', async () => {
  const p = await page({ lang: 'en', routes: { [INSIGHTS]: insights({ ai: 78, wait_ai: 252, wait_human: 0.1 }) } });
  assert.deepStrictEqual(p.$('.sst-pair').all((e) => e.tag === 'b').map((b) => b.textContent), ['4.2\u00a0minutes', 'under 1\u00a0second']);
  assert.strictEqual(p.$$('.sst-fact')[1].querySelector('b').textContent, '1.3\u00a0hours');
});

test('N4: a settings block that could not be read is read again on Retry and on refresh, a shown one is not', async () => {
  let down = true;
  const flaky = (data) => () => (down ? new Error('x') : data);
  const p = await page({ routes: { [INSIGHTS]: flaky(insights({ ai: 5 })), [`GET ${REPORT}`]: flaky({ ...MORNING }), [`GET ${PRIVACY}`]: new Error('x') } });
  down = false; await p.click('#sst-retry');
  assert.ok(!p.$('.sst-morning').hidden && p.$('.sst-privacy').hidden);
  has(p.text('.sst-hero'), '5 tin');
  await p.tab.refresh();
  assert.deepStrictEqual([p.asked(`GET ${REPORT}`).length, p.asked(`GET ${PRIVACY}`).length], [2, 3]);
});

test('6.4: destroy empties the box, stops listening, ignores late answers', async () => {
  const gate = later();
  const p = await page({ routes: { [INSIGHTS]: () => gate.promise } });
  p.click('#sst-period'); p.tab.destroy();
  assert.strictEqual(p.picker.opened, null);
  gate.open(insights({ ai: 5 })); await settle(); p.say('en');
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
