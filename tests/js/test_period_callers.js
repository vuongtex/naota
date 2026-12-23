/* The pages that use the period picker: inbox filters and Tasks stats (Chatbot stats: test_shop_stats_wiring.js).
   The picker itself is covered by test_period_picker.js.

       node tests/js/test_period_callers.js

   Every module runs for real here; only the page around it is a stand-in. */
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { coNap, viTri } = require('./_thu_tu_nap.js');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
const VI = JSON.parse(read('i18n/vi.json'));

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

// A browser window with the given modules loaded and `saved` in its storage.
function browser(modules, saved = {}) {
  const store = Object.fromEntries(
    Object.entries(saved).map(([key, value]) => [
      key,
      typeof value === 'string' ? value : JSON.stringify(value),
    ]),
  );
  const win = {
    t: (key, vars) =>
      (VI[key] || key).replace(/\{(\w+)\}/g, (_, slot) => String((vars || {})[slot])),
    localStorage: {
      getItem: (key) => (key in store ? store[key] : null),
      setItem: (key, value) => (store[key] = String(value)),
      removeItem: (key) => delete store[key],
    },
  };
  modules.forEach((name) => new Function('window', 'module', read(name))(win, undefined));
  return { win, store };
}
const FILTERS = ['conversations-filters.js', 'period-picker.js', 'inbox-v5.js'];
const BROKEN = [
  { preset: 'd999' },
  { from: '2026-10-01' },
  { from: '2026-02-30', to: '2026-03-02' },
  'not json',
  [],
];

(async () => {
  await test('[contract] both pages load the picker, its CSS, before the files that use it', () => {
    const groups = JSON.parse(/id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/.exec(read('index.html'))[1]);
    for (const [group, users] of [
      ['hoithoai', ['inbox-v5.js', 'shop-stats.js', 'conversations.js']],
      ['nhiemvu', ['tasks-stats.js', 'tasks.js']],
    ]) {
      const names = groups[group].map((url) => url.replace('/static/', '').split('?')[0]);
      assert.ok(names.includes('period-picker.css'), group + ' has no picker CSS');
      const at = names.indexOf('period-picker.js');
      assert.ok(at >= 0 && users.every((user) => names.indexOf(user) > at), group);
    }
    // One address in both groups, so the browser fetches and runs the file once.
    const urls = Object.values(groups).flat().filter((url) => url.includes('period-picker.js'));
    assert.strictEqual(new Set(urls).size, 1);
    assert.ok(coNap('period-picker.js') && viTri('period-picker.js') < viTri('conversations.js'));
  });

  await test('[contract] a saved inbox filter keeps every quick period the picker offers', () => {
    const { win } = browser(FILTERS);
    for (const { code, value } of win.NaotaPeriod.presets()) {
      const kept = browser(['conversations-filters.js'], { 'naota.inbox.filters': { when: value } });
      assert.deepStrictEqual(kept.win.NaotaConvFilters.load().when, value, code);
    }
  });

  await test('inbox filter: the days asked for match the period, none for "any time"', () => {
    const { win } = browser(FILTERS);
    const { from, to } = win.NaotaPeriod.dates({ preset: 'd30' });
    const query = win.NaotaConvFilters.query;
    assert.ok(query({ when: { preset: 'd30' } }).includes(`&from=${from}&to=${to}`));
    assert.ok(!query({ when: null }).includes('from='));
    assert.ok(
      query({ when: { from: '2026-10-09', to: '2026-10-01' } }).includes(
        '&from=2026-10-01&to=2026-10-09',
      ),
    );
  });

  await test('inbox filter: an unreadable saved period means any time, with no chip', () => {
    for (const when of BROKEN) {
      const { win } = browser(FILTERS);
      win.localStorage.setItem('naota.inbox.filters', JSON.stringify({ when }));
      const state = win.NaotaConvFilters.load();
      assert.strictEqual(state.when, null, JSON.stringify(when));
      assert.deepStrictEqual(win.NaotaInboxV5.activeChips(state), []);
    }
  });

  await test('Filter menu: any time first, then the eight periods, the one in use ticked', () => {
    const { win } = browser(FILTERS);
    const html = win.NaotaInboxV5.filterMenuHtml({ when: { preset: 'week' } }, 'time', [], {}, []);
    const rows = html.match(/<input[^>]*name="ib-time"[^>]*>/g);
    const codes = rows.map((row) => /data-v="([^"]*)"/.exec(row)[1]);
    assert.deepStrictEqual(codes, [''].concat(win.NaotaPeriod.presets().map((entry) => entry.code)));
    assert.deepStrictEqual(
      rows.filter((row) => / checked/.test(row)).map((row) => /data-v="([^"]*)"/.exec(row)[1]),
      ['week'],
    );
    assert.ok(html.includes(VI['nperiod.all']) && html.includes(VI['nperiod.preset.last_month']));
  });

  await test('Filter menu: days picked by hand are written on the calendar button and the chip', () => {
    const { win } = browser(FILTERS);
    const state = { when: { from: '2026-10-01', to: '2026-10-09' } };
    const html = win.NaotaInboxV5.filterMenuHtml(state, 'time', [], {}, []);
    assert.ok(html.includes('01/10/2026 - 09/10/2026'));
    assert.ok(win.NaotaInboxV5.activeChips(state)[0].text.includes('01/10/2026 - 09/10/2026'));
  });

  await test('Tasks stats: an unreadable saved period is the last 7 days, and still loads', () => {
    for (const saved of BROKEN) {
      const { win } = browser(['period-picker.js', 'tasks-stats.js'], { 'naota.nv.range': saved });
      const asked = [];
      const fetchBefore = globalThis.fetch;
      win.fetch = globalThis.fetch = (url) => (asked.push(String(url)), new Promise(() => {}));
      const html = win.NaotaTaskStats.html({ tab: 'ai', brain: 'b', redraw() {}, avatar: () => '' });
      globalThis.fetch = fetchBefore;
      const { from, to } = win.NaotaPeriod.dates({ preset: 'd7' });
      assert.ok(html.includes(VI['nperiod.preset.d7']), JSON.stringify(saved));
      assert.strictEqual(asked.length, 1, JSON.stringify(saved));
      assert.ok(asked[0].includes(from) && asked[0].includes(to), asked[0]);
    }
  });

  await test('Tasks stats: a new period is saved and the page is drawn again', () => {
    const { win, store } = browser(['period-picker.js', 'tasks-stats.js']);
    let opened;
    let drawn = 0;
    win.NaotaPeriod = { ...win.NaotaPeriod, open: (options) => (opened = options) };
    const button = { isConnected: true };
    win.NaotaTaskStats.openRange(button, { redraw: () => drawn++ });
    assert.strictEqual(opened.anchor(), button);
    assert.deepStrictEqual(opened.value, { preset: 'd7' });
    opened.onApply({ preset: 'month' });
    assert.strictEqual(store['naota.nv.range'], '{"preset":"month"}');
    assert.strictEqual(drawn, 1);
  });

  await test('Tasks stats: the keyboard stays on the period button when the numbers arrive', async () => {
    const { win } = browser(['period-picker.js', 'tasks-stats.js']);
    const makeButton = () => ({
      isConnected: true,
      matches: (rule) => rule === '[data-act="st-range"]',
      focus() { win.document.activeElement = this; },
    });
    const body = { isConnected: true, matches: () => false };
    const elsewhere = { isConnected: true, matches: () => false };
    const fetchBefore = globalThis.fetch;
    globalThis.fetch = () => Promise.resolve({ json: () => ({ ok: false }) });
    try {
      for (const start of ['button', 'elsewhere']) {
        let shown = makeButton();
        win.document = {
          activeElement: start === 'button' ? shown : elsewhere,
          querySelector: () => shown,
        };
        await new Promise((done) => {
          const redraw = () => {
            // What the page does: the old button leaves, taking the focus with it.
            shown.isConnected = false;
            if (win.document.activeElement === shown) win.document.activeElement = body;
            shown = makeButton();
            setTimeout(done, 0);
          };
          win.NaotaTaskStats.html({ tab: 'ai', brain: start, redraw, avatar: () => '' });
        });
        assert.strictEqual(win.document.activeElement, start === 'button' ? shown : elsewhere, start);
      }
    } finally {
      globalThis.fetch = fetchBefore;
    }
  });

  await test('[given back] the faint days of the month before and after reach both pages: one fresh copy, a colour both themes define', () => {
    const groups = JSON.parse(/id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/.exec(read('index.html'))[1]);
    for (const file of ['period-picker.js', 'period-picker.css']) {
      const urls = Object.values(groups).flat().filter((url) => url.includes('/static/' + file + '?v='));
      assert.strictEqual(urls.length, 2, file);
      assert.strictEqual(new Set(urls).size, 1, file + ' has two addresses');
      assert.ok(Number(urls[0].split('?v=')[1]) >= 3, file + ' still has the address of an older copy');
    }
    const css = read('period-picker.css');
    const faint = /\.npk-day\[data-dim\]\[data-mark=""\] \{ color: var\((--[\w-]+)\); \}/.exec(css);
    assert.ok(faint, 'no rule for the faint days');
    const page = read('style.css');
    const dark = page.slice(page.indexOf('--text: #f4f3ef'), page.indexOf(':root[data-theme="light"] {'));
    const light = page.slice(page.indexOf(':root[data-theme="light"] {'));
    for (const theme of [dark, light]) assert.ok(new RegExp(faint[1] + ':\\s*#').test(theme), faint[1] + ' is missing in a theme');
    // Faint days keep the size and press area of a day: the rule changes nothing but the colour.
    assert.ok(!/\.npk-day\[data-dim\][^{]*\{[^}]*(width|height|padding|display|pointer-events)/.test(css));
    assert.ok(read('period-picker.js').includes('"data-dim"'));
  });

  console.log(count - red + '/' + count + ' passed');
  process.exit(red ? 1 : 0);
})();
