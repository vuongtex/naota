// Store: the updates row is always there, covers every kind, and "latest" is never claimed unchecked.
//
//     node tests/js/test_kho_cap_nhat.js
//
// Drives the real `veKho` over a small fake page and clicks its real handlers.
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..', '..');
const read = (...parts) => fs.readFileSync(path.join(root, 'dashboard', ...parts), 'utf8');

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

const fakeDocument = {
  activeElement: null,
  body: { appendChild() {} },
  getElementById: () => null,
  querySelectorAll: () => [],
  createElement: () => ({
    style: {},
    classList: { add() {}, remove() {} },
    querySelectorAll: () => [],
    appendChild() {},
  }),
};
globalThis.localStorage = { getItem: () => null, setItem() {} };

// Buttons are found in the drawn HTML by their data attribute, as the page itself finds them.
function newHost() {
  const nodes = {};
  return {
    innerHTML: '',
    querySelector: (sel) => (nodes[sel] = nodes[sel] || { value: '' }),
    querySelectorAll(sel) {
      const attr = (sel.match(/^\[(data-[\w-]+)\]$/) || [])[1];
      if (!attr) return [];
      const name = attr.slice(5).replace(/-(\w)/g, (m, c) => c.toUpperCase());
      const found = [...this.innerHTML.matchAll(new RegExp(`${attr}="([^"]*)"`, 'g'))].map((m) => ({
        dataset: { [name]: m[1] },
      }));
      nodes[sel] = found;
      return found;
    },
    click(sel, value) {
      const key = Object.keys(nodes[sel][0].dataset)[0];
      return nodes[sel].find((n) => n.dataset[key] === value).onclick();
    },
  };
}

const pack = (id, kind, installed, version) => ({
  id,
  kind,
  tier: 'data',
  verified: true,
  nguon: 'kho',
  nhom: 'Nhóm ' + kind,
  name: { vi: 'Gói ' + id },
  description: { vi: 'mô tả' },
  author: { name: 'x' },
  installed: !!installed,
  installed_version: installed || '',
  version,
  download: { url: 'https://x/' + id + '.zip', sha256: 'a' },
});

let reply;
const asked = [];
const win = { ic: () => '', Alpine: { store: () => ({ go() {} }) } };
const fetchFake = (url) => {
  asked.push(url);
  return typeof reply === 'function'
    ? reply(url)
    : Promise.resolve({ json: () => Promise.resolve(JSON.parse(JSON.stringify(reply))) });
};
new Function('window', 'document', 'fetch', read('packs.js'))(win, fakeDocument, fetchFake);
const { veKho } = win.NaotaPacks;
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));

const now = () => Date.now() / 1000;
const catalog = (packs, extra) => ({ ok: true, packs, stale: false, fetched_at: now(), ...extra });
const mixed = [
  pack('a', 'skill', '1.0', '1.1'),
  pack('b', 'agent', '1.0', '2.0'),
  pack('c', 'agent', '3.0', '3.0'),
  pack('d', 'tool', '', '1.0'),
];
const rowCount = (host) =>
  (host.innerHTML.match(/data-kho-nhom="Có bản mới">.*?kho-navdem">(\d+)</) || [])[1];
const shown = (host) =>
  [...host.innerHTML.matchAll(/kho-ten2">Gói (\w+)/g)].map((m) => m[1]).sort().join('');

(async () => {
  let host = newHost();
  reply = catalog([pack('c', 'agent', '3.0', '3.0')]);
  await veKho({}, host, false, 'all');
  check('no update: the row is still there and says 0', rowCount(host) === '0');

  host = newHost();
  reply = catalog(mixed);
  await veKho({}, host, false, 'tool');
  check('on a tab without updates the row counts every kind', rowCount(host) === '2');
  host.click('[data-kho-nhom]', 'Có bản mới');
  check('one click lists the updates of every kind', shown(host) === 'ab');

  host.click('[data-kho-lammoi]', '1');
  await settle();
  check('Refresh stays on the updates list', shown(host) === 'ab' && asked.at(-1).includes('refresh=1'));

  reply = catalog(mixed.map((p) => ({ ...p, installed_version: p.installed ? p.version : '' })));
  host.click('[data-kho-lammoi]', '1');
  await settle();
  check(
    'all updated: still on that list, which says everything is latest',
    shown(host) === '' && host.innerHTML.includes('đều đang ở bản mới nhất'),
  );

  reply = catalog(mixed, { stale: true });
  host = newHost();
  await veKho({}, host, false, 'all');
  check('offline: no card claims to be the latest', !host.innerHTML.includes('mới nhất'));
  check('offline: the card says it was not checked', host.innerHTML.includes('chưa kiểm được bản mới'));
  reply = catalog([pack('c', 'agent', '3.0', '3.0')], { stale: true });
  await veKho({}, host, false, 'all', '', true);
  check(
    'offline: the empty updates list says so too',
    host.innerHTML.includes('Chưa kiểm được bản mới.') && !host.innerHTML.includes('mới nhất'),
  );

  // An old copy is shown first, then the background check fails.
  let calls = 0;
  const old = catalog(mixed, { fetched_at: now() - 7200 });
  reply = () =>
    ++calls === 1
      ? Promise.resolve({ json: () => Promise.resolve(old) })
      : Promise.reject(new Error('offline'));
  host = newHost();
  await veKho({}, host, false, 'all');
  await settle();
  check('a failed background check also drops the claim', calls === 2 && !host.innerHTML.includes('mới nhất'));

  const src = read('packs.js');
  check(
    'after an install or uninstall the page comes back to the same list',
    (src.match(/redrawInPlace\(el\);/g) || []).length === 2,
  );

  console.log(failed.length ? `\nFAIL - test_kho_cap_nhat: ${failed.join('; ')}` : '\nOK - test_kho_cap_nhat');
  process.exit(failed.length ? 1 : 0);
})();
