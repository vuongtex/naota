/* The pages that use the period picker: inbox filters, Chatbot stats, Tasks stats.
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
      ['hoithoai', ['inbox-v5.js', 'inbox-stats.js', 'conversations.js']],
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

  // Draws the Chatbot stats tab on a stand-in page.
  async function chatbotStats(saved) {
    const page = browser(
      ['period-picker.js', 'inbox-stats.js'],
      saved === undefined ? {} : { 'naota.stats.range': saved },
    );
    const parts = {};
    const part = (name) => (parts[name] = parts[name] || { innerHTML: '', textContent: '' });
    const asked = [];
    const api = async (url) => {
      asked.push(url);
      throw new Error('offline');
    };
    page.win.NaotaPeriod = { ...page.win.NaotaPeriod, open: (options) => (page.opened = options) };
    page.win.NaotaInboxStats.render(
      { querySelector: part, addEventListener() {} },
      { api, ic: () => '', toast() {}, fd: (x) => x, logo: () => '' },
    );
    await new Promise((done) => setImmediate(done));
    const last = () => asked.filter((url) => url.includes('/insights')).pop();
    return Object.assign(page, { button: part('.st-range'), dates: part('.st-dates'), last });
  }

  await test('Chatbot stats: opens on the remembered period; the button, dates and request agree', async () => {
    const page = await chatbotStats({ preset: 'last_month' });
    const { from, to } = page.win.NaotaPeriod.dates({ preset: 'last_month' });
    assert.ok(page.button.innerHTML.includes(VI['nperiod.preset.last_month']));
    assert.strictEqual(
      page.dates.textContent,
      page.win.NaotaPeriod.datesLabel({ preset: 'last_month' }),
    );
    assert.ok(page.last().includes(`from=${from}&to=${to}`));
  });

  await test('Chatbot stats: a new period is remembered, shown and asked for', async () => {
    const page = await chatbotStats();
    page.button.onclick();
    assert.deepStrictEqual(page.opened.value, { preset: 'd7' });
    assert.ok(!page.opened.allowAll);
    page.opened.onApply({ from: '2026-10-01', to: '2026-10-09' });
    await new Promise((done) => setImmediate(done));
    assert.strictEqual(page.store['naota.stats.range'], '{"from":"2026-10-01","to":"2026-10-09"}');
    assert.ok(page.last().includes('from=2026-10-01&to=2026-10-09'));
    assert.ok(page.button.innerHTML.includes('01/10/2026 - 09/10/2026'));
    assert.strictEqual(page.dates.textContent, '');
  });

  await test('Chatbot stats: an unreadable saved period is the last 7 days in words and numbers', async () => {
    for (const saved of BROKEN) {
      const page = await chatbotStats(saved);
      const { from, to } = page.win.NaotaPeriod.dates({ preset: 'd7' });
      assert.ok(page.button.innerHTML.includes(VI['nperiod.preset.d7']), JSON.stringify(saved));
      assert.ok(page.last().includes(`from=${from}&to=${to}`), JSON.stringify(saved));
    }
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

  console.log(count - red + '/' + count + ' passed');
  process.exit(red ? 1 : 0);
})();
