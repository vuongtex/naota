// Office page (dashboard/office.js), the mounted page: the day on screen is always the day the owner picked, a job's
// details stay open for that job only, and the 3D office follows the light or dark tone of the app.
//
//     node tests/js/test_office_day_and_details.js
const path = require('path');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const nextTurn = () => new Promise((resolve) => setImmediate(resolve));
const settle = async () => {
  for (let i = 0; i < 8; i++) await nextTurn();
};

// ---- just enough browser: a box whose innerHTML is parsed into its <details> rows and its 3D slot ----
function makeBox() {
  const handlers = {};
  let html = '';
  let rows = [];
  let slot = null;
  return {
    isConnected: true,
    handlers,
    get innerHTML() {
      return html;
    },
    set innerHTML(value) {
      html = value;
      slot = /class="of-3d-slot"/.test(value) ? { appendChild() {} } : null;
      rows = [...value.matchAll(/<details class="of-job"([^>]*)>[\s\S]*?<span class="of-jn">(.*?)<\/span>/g)].map(
        (m) => {
          const id = (/data-job="([^"]*)"/.exec(m[1]) || [])[1];
          const row = { open: false, dataset: id === undefined ? {} : { job: id }, name: { textContent: m[2] } };
          row.querySelector = () => row.name;
          return row;
        },
      );
    },
    rows: () => rows,
    addEventListener(type, fn) {
      (handlers[type] = handlers[type] || []).push(fn);
    },
    querySelector: (sel) => (sel === '.of-3d-slot' ? slot : null),
    querySelectorAll(sel) {
      const hit = /\[open\]/.test(sel) ? rows.filter((r) => r.open) : rows;
      return / \.of-jn$/.test(sel) ? hit.map((r) => r.name) : hit;
    },
  };
}
const windowHandlers = {};
let light = true;
let toasts = [];
global.window = {
  t: (k) => k,
  addEventListener: (type, fn) => (windowHandlers[type] = windowHandlers[type] || []).push(fn),
  removeEventListener: (type, fn) => {
    windowHandlers[type] = (windowHandlers[type] || []).filter((f) => f !== fn);
  },
  NaotaToast: (text) => toasts.push(text),
};
let stored = 'cards';
global.localStorage = { getItem: () => stored, setItem: (k, v) => (stored = v) };
global.document = { hidden: false, createElement: () => ({ innerHTML: '' }) };
global.setInterval = () => 0;
global.clearInterval = () => {};

const scenes = [];
window.NaotaOffice3D = {
  supported: () => true,
  isDark: () => !light,
  create: () => {
    const scene = { light, dead: false, update() {}, running() {}, people() {}, destroy: () => (scene.dead = true) };
    scenes.push(scene);
    return scene;
  },
};

const asked = [];
global.fetch = (url) =>
  new Promise((resolve, reject) => {
    if (url.startsWith('/office/live')) return;
    asked.push({ url, answer: (body) => resolve({ json: async () => body }), fail: () => reject(new Error('net')) });
  });

const job = (id, name) => ({ id, name, kind: 'loop', state: 'ok', day: { runs: 1, ok: 1, fail: 0 } });
const office = (day, jobs) => ({
  day,
  today: '2026-12-23',
  days: ['2026-12-23', '2026-12-22', '2026-12-21'],
  totals: {},
  jobs: jobs || [],
  depts: [{ id: 'marketing', light: 'green', status: 'ok', staff: [], jobs: (jobs || []).map((j) => j.id), waiting: [] }],
});
const shownDay = (box) => (/<option value="([^"]*)" selected>/.exec(box.innerHTML) || [])[1];
const pick = (box, value) =>
  box.handlers.change.forEach((fn) => fn({ target: { value, classList: { contains: (c) => c === 'ofDay' } } }));

const O = require(path.join(__dirname, '../../dashboard/office.js'));

(async () => {
  let box = makeBox();
  O.mount(box, { current: () => 'brain' });
  asked[0].answer(office('2026-12-23'));
  await settle();
  check('today is on screen first', shownDay(box) === '2026-12-23');

  // Two days picked quickly, and the first answer is the slow one.
  pick(box, '2026-12-22');
  pick(box, '2026-12-21');
  asked[2].answer(office('2026-12-21'));
  await settle();
  asked[1].answer(office('2026-12-22'));
  await settle();
  check('a slow answer for another day does not replace the picked day', shownDay(box) === '2026-12-21');

  // The day could not be read: the page must not show one day's numbers under another day's name.
  const before = box.innerHTML;
  box.innerHTML = before.replace(' selected', '').replace('value="2026-12-22"', 'value="2026-12-22" selected');
  pick(box, '2026-12-22');
  asked[3].fail();
  await settle();
  check('a day that cannot be read puts the picker back on the day shown', shownDay(box) === '2026-12-21');
  check('and says so', toasts.join() === 'office.load_fail');

  // Two jobs with the same name: opening one must not open the other on the next refresh.
  box = makeBox();
  asked.length = 0;
  O.mount(box, { current: () => 'brain' });
  const twins = [job('a1', 'Post'), job('b2', 'Post')];
  asked[0].answer(office('2026-12-23', twins));
  await settle();
  box.rows()[1].open = true;
  pick(box, '2026-12-23'); // any reload redraws the cards
  asked[1].answer(office('2026-12-23', twins));
  await settle();
  check(
    'only the opened job stays open, not the other job of the same name',
    box.rows().map((r) => r.open).join() === 'false,true',
  );

  // 3D: the scene is drawn in the app's tone and drawn again when that tone changes.
  stored = '3d';
  box = makeBox();
  asked.length = 0;
  O.mount(box, { current: () => 'brain' });
  asked[0].answer(office('2026-12-23', twins));
  await settle();
  light = false;
  (windowHandlers['naota-theme-change'] || []).forEach((fn) => fn({ detail: { light: false } }));
  check(
    'switching light to dark draws the 3D office again in the new tone',
    scenes.length === 2 && scenes[0].dead && !scenes[1].dead && scenes[1].light === false,
  );
  (windowHandlers['naota-theme-change'] || []).forEach((fn) => fn({ detail: { light: false } }));
  check('the same tone announced again leaves the scene alone', scenes.length === 2);
  O.unmount();
  check('leaving the page stops listening', !(windowHandlers['naota-theme-change'] || []).length);

  const O3 = require(path.join(__dirname, '../../dashboard/office3d.js'));
  window.matchMedia = global.matchMedia = () => ({ matches: false });
  document.documentElement = { matches: () => false };
  check('the app in dark mode gives a dark 3D office on a computer set to light', O3.isDark && O3.isDark() === true);
  light = true;
  document.documentElement = { matches: (s) => /light/.test(s) };
  window.matchMedia = global.matchMedia = () => ({ matches: true });
  check('the app in light mode gives a light one on a computer set to dark', O3.isDark && O3.isDark() === false);

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
