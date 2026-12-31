// Store: the Details window of a pack.
//
//     node tests/js/test_kho_chi_tiet.js
//
// Opens the window through the real card button and reads what it draws.
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..', '..');
const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

// Elements are found in the drawn HTML by id or attribute, so a missing button is really missing.
const overlay = { style: {}, classList: { add() {}, remove() {} }, innerHTML: '' };
let live = {};
overlay.querySelectorAll = () => [];
const byId = (id) => {
  if (id === 'packModal') return overlay;
  if (!overlay.innerHTML.includes(`id="${id}"`)) return null;
  return (live[id] = live[id] || { value: '', focus() {}, textContent: '' });
};
const fakeDocument = {
  activeElement: null,
  body: { appendChild() {} },
  getElementById: byId,
  querySelector: (sel) =>
    sel.includes('data-kho-act="back"') && overlay.innerHTML.includes('data-kho-act="back"')
      ? (live.back = live.back || { dataset: { khoAct: 'back' } })
      : null,
  querySelectorAll: () => [],
  createElement: () => overlay,
};
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.confirm = () => true;

const posts = [];
const replies = {};
const fetchFake = (url, init) => {
  if (init && init.method === 'POST') posts.push([url, JSON.parse(init.body)]);
  const key = Object.keys(replies).find((k) => url.startsWith(k));
  return Promise.resolve({ json: () => Promise.resolve(key ? replies[key] : { ok: true }) });
};
const win = { ic: () => '', Alpine: { store: () => ({ go() {} }) } };
new Function('window', 'document', 'fetch', fs.readFileSync(path.join(root, 'dashboard/packs.js'), 'utf8'))(
  win, fakeDocument, fetchFake,
);

const base = {
  kind: 'tool', tier: 'code', verified: true, nguon: 'kho', nhom: 'x',
  name: { vi: 'Gói thử' }, description: { vi: 'Giúp <b>làm</b> việc' }, author: { name: 'Tác giả' },
  download: { url: 'https://kho.rieng.vn/a.zip', sha256: 'a' },
};
const packs = [
  { ...base, id: 'da.cai', installed: true, installed_version: '1.1', version: '1.1', previous_version: '1.0' },
  { ...base, id: 'chua.cai', installed: false, version: '2.0', provides: { agents: ['ke-toan'], connectors: [] } },
  { ...base, id: 'cua-app', nguon: 'app', kind: 'connector', installed: true, download: { url: '' } },
];

const settle = () => new Promise((r) => setTimeout(r, 5));
(async () => {
  let cards = [];
  const host = {
    innerHTML: '',
    querySelector: () => null,
    querySelectorAll(sel) {
      if (sel !== '[data-kho-act]') return [];
      cards = [...this.innerHTML.matchAll(/data-kho-act="(\w+)" data-kho-id="([^"]+)"/g)].map((m) => ({
        dataset: { khoAct: m[1], khoId: m[2] },
      }));
      return cards;
    },
  };
  replies['/packs/store'] = { ok: true, packs, fetched_at: Date.now() / 1000 };
  await win.NaotaPacks.veKho({}, host, false, 'all');
  const open = async (id) => {
    live = {};
    cards.find((c) => c.dataset.khoId === id && c.dataset.khoAct === 'chitiet').onclick();
    await settle();
    return overlay.innerHTML;
  };
  check(
    'every card has a Details button',
    packs.every((p) => cards.some((c) => c.dataset.khoId === p.id && c.dataset.khoAct === 'chitiet')),
  );

  replies['/packs/token'] = { hosts: ['kho.rieng.vn'] };
  replies['/packs/detail'] = {
    ok: true, installed: true,
    adds: { agents: ['tro-ly'], plugins: ['cong-cu'] },
    groups: [{ name: 'cong-cu', tools: [{ name: 'xem', level: 'readonly' }, { name: 'gui', level: 'full' }] }],
  };
  let html = await open('da.cai');
  check('says what the pack does, escaped', html.includes('Giúp &lt;b&gt;làm&lt;/b&gt; việc'));
  check('says what it adds', html.includes('<code>tro-ly</code>') && html.includes('<code>cong-cu</code>'));
  check(
    'each tool carries its level',
    html.includes('<code>xem</code> · Chỉ đọc') && html.includes('<code>gui</code> · Toàn quyền'),
  );
  check('back to the previous version is here', html.includes('Quay lại bản 1.0'));
  check('the token can be changed and removed', !!byId('pkMaDoi') && !!byId('pkMaXoa'));

  byId('pkMaDoi').onclick();
  await settle();
  check('an empty box never clears the token', !posts.some((p) => p[0] === '/packs/token'));
  byId('pkMaMoi').value = ' ma-moi ';
  await byId('pkMaDoi').onclick();
  check(
    'changing the token saves it for the pack host',
    JSON.stringify(posts.at(-1)) === JSON.stringify(['/packs/token', { host: 'kho.rieng.vn', token: 'ma-moi' }]),
  );
  byId('pkMaXoa').onclick();
  await settle();
  check('removing asks first', posts.at(-1)[1].token === 'ma-moi' && !!byId('pkHoiCo'));
  byId('pkHoiCo').onclick();
  await settle();
  check('then clears it', posts.at(-1)[0] === '/packs/token' && posts.at(-1)[1].token === '');

  await open('da.cai');
  live.back.onclick();
  await settle();
  check('back really goes back', posts.at(-1)[0] === '/packs/restore-previous' && posts.at(-1)[1].id === 'da.cai');

  replies['/packs/token'] = { hosts: [] };
  replies['/packs/detail'] = { ok: true, installed: false, adds: {}, groups: [] };
  html = await open('chua.cai');
  check('not installed: shows what the Store published', html.includes('ke-toan') && html.includes('phần Kho công bố'));
  check('no token saved: no token row', !html.includes('pkMaMoi'));

  replies['/packs/detail'] = { ok: true, installed: true, adds: { connectors: ['Shop'] }, groups: [{ name: 'Shop', tools: [] }] };
  html = await open('cua-app');
  check(
    'a connector without a tool list says when it shows',
    html.includes('Nối xong mới xem được hết công cụ.') && !html.includes('phần Kho công bố'),
  );

  console.log(failed.length ? `\nFAIL - test_kho_chi_tiet: ${failed.join('; ')}` : '\nOK - test_kho_chi_tiet');
  process.exit(failed.length ? 1 : 0);
})();
