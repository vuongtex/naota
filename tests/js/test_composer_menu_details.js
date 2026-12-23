/* loi-noi.md, round one: plus menu, folder panel, folder chip, folder dialog, style sheet. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { assert, test, openTab, Event } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const icons = (el) => el.querySelectorAll('svg').map((x) => `${x.getAttribute('data-ic')} ${x.getAttribute('class')}`.trim());
const kinds = (el) => el.children.map((x) => (x.className || x.tagName).split(' ').pop());

// A dictionary with holes to fill, to catch a key called without its values.
const HOLES = { 'cp.pin_here': 'Ghim {name}', 'cp.pin_open': 'Mở {name}', 'cp.pin_extra': 'Kèm {names}', 'app.brain_switch_to': 'Sang {name}', 'cp.conn_bad': '{n} hỏng' };
const fill = (k, v) => (HOLES[k] || k).replace(/\{(\w+)\}/g, (m, n) => (v && n in v ? v[n] : m));

async function menuTab(o) {
  const tab = await openTab({ ...o, before(win) { win.t = fill; } });
  const r = tab.server.routes;
  r['/files/search'] = (f) => ({ body: { items: f.url.includes('only_dirs') ? [{ name: 'tet', path: 'D:/nao/du-an/tet' }, { name: 'du-an', path: 'D:/nao/du-an' }] : [{ name: 'gia.md', path: 'kho/gia.md', type: 'file' }] } });
  r['/files/resolve'] = () => ({ body: { ok: true, path: 'D:/nao/kho/gia.md', name: 'gia.md', size: 9 } });
  r['/files/list'] = (f) => {
    const at = f.url.includes('&path=') ? decodeURIComponent(f.url.split('&path=')[1]) : 'D:/nao';
    const items = { 'D:/nao': [{ name: 'du-an', type: 'dir', path: 'D:/nao/du-an', dirs: true }], 'D:/nao/du-an': [{ name: 'tet', type: 'dir', path: 'D:/nao/du-an/tet', dirs: true }] }[at] || [];
    return { body: { items, path: at, home: 'D:/nao' } };
  };
  r['/connect/health'] = () => ({ body: { health: { 1: { ok: false, message: 'hết hạn' } } } });
  r['/connect/catalog'] = () => ({ body: { catalog: [], connections: tab.none ? [] : [{ id: 1, label: 'Kho' }] } });
  r['/agents'] = () => ({ body: tab.none ? [] : [{ slug: 'an', name: 'An', role: 'viết' }] });
  r['/workflows'] = () => ({ body: tab.none ? [] : [{ slug: 'dang', name: 'Đăng', status: 'active' }] });
  const menu = tab.$('plusMenu');
  const click = async (el) => { el.click(); await tab.tick(0); };
  const pick = async (id) => { tab.win.NaotaComposerMenu.close(); await click(tab.$('plusBtn')); if (id) await click(menu.querySelector(`[data-id="${id}"]`)); };
  const type = async (q) => { const x = menu.querySelector('.hopc-tim'); x.value = q; x.dispatchEvent(new Event('input')); await tab.tick(300); };
  const press = (words) => click(menu.querySelectorAll('button').filter((x) => x.textContent.includes(words)).pop());
  return { tab, menu, pick, type, press, click };
}

test('N28 the plus menu: the page\'s pictures, a line under the way back, plain hints, quiet empty places', async () => {
  const { tab, menu, pick } = await menuTab();
  const M = tab.win.NaotaComposerMenu;
  eq(Object.keys(M.icon).sort(), ['back', 'chevron', 'clip', 'file', 'folder', 'plug', 'slash', 'users']);
  M.register({ id: 'trong', order: 99, label: 'trống', emptyKey: 'k.trong', submenu: () => [] });
  M.register({ id: 'khac', order: 98, label: 'bảng khác', icon: 'sparkles', panel() {} });
  await tab.win.NaotaPinnedFolder.pin('kho/ten-thu-muc-rat-la-dai-dong');
  await pick();
  const main = menu.querySelectorAll('.hopc-mi');
  assert.ok(main.every((x) => x.getAttribute('role') === 'menuitem'));
  eq(main.slice(0, 6).map((x) => icons(x)[0]), ['paperclip hopc-hinh', 'folder hopc-hinh', 'file-text hopc-hinh', 'null hopc-hinh', 'null hopc-hinh', 'users hopc-hinh']);
  eq([icons(main[1])[1], icons(main[6])[0]], ['chevron-right hopc-mui', 'sparkles hopc-hinh']);
  eq([main[1], main[4]].map((x) => x.querySelector('.hopc-mi-nhac').textContent), ['ten-thu-muc-rat-la…', '1 hỏng']);
  await pick('khac');
  eq(kinds(menu), ['hopc-lui', 'hopc-ngan', 'cp-panel']);
  assert.equal(icons(menu.children[0])[0], 'chevron-left hopc-hinh');
  await pick('connections');
  eq([kinds(menu), menu.querySelectorAll('.hopc-canh').length, icons(menu.lastElementChild)], [['hopc-lui', 'hopc-ngan', 'hopc-mi', 'hopc-ngan', 'hopc-mi'], 0, []]);
  menu.children[2].click();
  eq(tab.called('go'), [['go', 'connections']]);
  await pick('partners');
  eq([kinds(menu), menu.children.slice(2).map((x) => icons(x).length)], [['hopc-lui', 'hopc-ngan', 'hopc-mi', 'hopc-mi'], [0, 0]]);
  tab.none = true;
  await pick('connections');
  eq(menu.children.slice(2).map((x) => x.textContent), ['cp.conn_open']);
  await pick('trong');
  eq([menu.children[2].className, menu.children[2].disabled, menu.children[2].textContent, menu.querySelectorAll('.hopc-trong').length], ['hopc-mi', true, 'k.trong', 0]);
});

test('N28 looking for a file: nothing until something is typed, old results until new ones, then the box', async () => {
  const { tab, menu, pick, type, click } = await menuTab();
  await pick('brain-file');
  const results = menu.querySelector('.cp-results');
  eq([kinds(menu), results.childNodes.length], [['hopc-lui', 'cp-panel'], 0]);
  await type('gia');
  tab.server.delay = 1000;
  await type('gia m');
  eq(results.children.length, 1);
  await type('');
  eq(results.childNodes.length, 0);
  tab.server.delay = 0;
  await type('gia');
  await click(results.children[0]);
  assert.equal(tab.win.document.activeElement.id, 'chatInput');
});

test('N2 N29 the folder panel: its order, words with their values, never out of the brain, no empty path', async () => {
  const { tab, menu, pick, type, press, click } = await menuTab({ hosts: { brain: { current: () => 'D:/nao' } } });
  const panel = () => menu.querySelector('.cp-panel');
  const text = () => menu.querySelectorAll('.cp-results button').map((x) => x.textContent);
  await pick('folder');
  eq(kinds(panel()), ['hopc-tim', 'cp-results', 'hopc-ngan', 'hopc-mi', 'hopc-ghim-loi']);
  assert.equal(tab.server.asked('/files/list')[0].url.includes('path='), false);
  eq(text(), ['du-an', '›']);
  assert.equal(menu.querySelector('.hopc-vao').getAttribute('title'), 'Mở du-an');
  await press('›');
  eq(text(), ['‹ cp.pin_top', 'Ghim du-an', 'tet', '›']);
  await press('›');
  eq(text(), ['‹ du-an', 'Ghim tet']);
  const back = menu.querySelector('.cp-results .hopc-lui');
  eq([back.hasAttribute('data-back'), icons(back), menu.querySelectorAll('.cp-results .hopc-ngan').length], [true, [], 0]);
  // The left arrow goes one folder up, not out of the panel.
  menu.querySelector('.hopc-ghim-here').dispatchEvent(new Event('keydown', { key: 'ArrowLeft', bubbles: true }));
  await tab.tick(0);
  eq(text()[0], '‹ cp.pin_top');
  await press('‹');
  assert.equal(tab.server.asked('/files/list').pop().url.includes('path='), false);
  await type('t');
  eq(menu.querySelectorAll('.cp-results .hopc-mi').map((x) => (x.querySelector('.hopc-mi-nhac') || { textContent: '' }).textContent), ['du-an/tet', '']);
  await click(menu.querySelector('.cp-results .hopc-mi'));
  const chip = () => tab.$('pinChip').querySelector('.hopc-ghim-mo').getAttribute('title');
  assert.equal(chip().includes('cp.pin_outside'), false);
  await pick('folder');
  eq(kinds(panel()), ['hopc-ghim-current', 'hopc-mi', 'hopc-ngan', 'hopc-tim', 'cp-results', 'hopc-ngan', 'hopc-mi', 'hopc-ghim-loi']);
  const [now, unpin] = panel().children;
  eq([now.querySelector('.hopc-mi-nhan2').textContent, now.querySelector('.hopc-mi-nhac').textContent, icons(unpin)], ['tet', 'cp.pin_current', []]);
  tab.server.routes['/browse/starts'] = () => ({ body: { diem: [] } });
  tab.server.routes['/browse?'] = () => ({ body: { path: 'D:/nao/du-an/tet', parent: null, dirs: [] } });
  await press('cp.pin_browse');
  eq([tab.$('fpModal').querySelector('.fm-head').children[0].textContent, tab.$('fpModal').querySelector('.fm-use').textContent], [' cp.pin_folder', 'cp.pin_folder']);
  assert.ok(tab.server.asked('/browse?')[0].url.endsWith(encodeURIComponent('D:/nao/du-an/tet')));
  const F = tab.win.NaotaPinnedFolder;
  for (const [p, out] of [['D:/naokhac', true], ['E:/x', true], ['kho', false], ['d:\\NAO\\kho', false]]) { await F.pin(p); assert.equal(chip().includes('cp.pin_outside'), out, p); }
  await F.pin('kho');
  await pick('folder');
  await press('cp.pin_browse');
  assert.ok(tab.server.asked('/browse/starts').length, 'a relative path is no place to start');
  await tab.win.NaotaSessions.open('co', null, { empty: true });
  tab.server.routes['/coding/session/'] = () => ({ status: 400, body: { ok: false } });
  assert.equal(await F.pin('kho'), 'cp.pin_failed');
});

test('N29 N30 the folder chip: always a folder, the class says it is gone; no hole left in its words', async () => {
  const { tab } = await menuTab();
  tab.server.routes['/coding/session/'] = () => ({ body: { folder: { name: 'tet', path: 'D:/tet', exists: false }, in_brain: true, extra_folders: ['a', 'b'] } });
  await tab.win.NaotaSessions.open('x', null, { empty: true });
  await tab.tick(0);
  const chip = tab.$('pinChip');
  eq([chip.className, icons(chip), chip.children[0].children[1].className], ['hopc-ghim hopc-ghim-gone', ['folder hopc-hinh', 'x hopc-hinh'], '']);
  assert.ok(chip.children[0].getAttribute('title').endsWith('Kèm a, b'));
  tab.server.seed('y', 2);
  tab.server.chats.get('y').brain = 'D:/shop';
  await tab.win.NaotaSessions.open('y');
  assert.equal(tab.all('.nt-brain-note-btn')[0].textContent, 'Sang D:/shop');
});

test('N31 the folder dialog: pictures in the names, one note a line, the foot speaks, no keys on a phone', async () => {
  const { tab, click } = await menuTab();
  const doc = tab.win.document;
  tab.server.routes['/browse/starts'] = () => ({ body: { diem: [{ ten: 'Não', duong_dan: 'D:/nao', ghi_chu: 'brain' }] } });
  tab.server.routes['/browse?'] = (f) => ({ body: f.url.includes('trong') ? { path: 'D:/trong', parent: null, dirs: [] }
    : { path: 'D:/nao', parent: '', dirs: [{ name: 'shop', path: 'D:/nao/shop', md: 12, git: true }, { name: 'trong', path: 'D:/trong', md: 3 }] } });
  tab.win.NaotaFolderPicker.open({ demMd: true, chon: () => '' });
  const M = tab.$('fpModal');
  assert.ok(M.contains(doc.activeElement) && doc.activeElement.tagName !== 'INPUT');
  await tab.tick(0);
  const rows = () => M.querySelectorAll('.fm-row');
  const foot = () => M.querySelector('.fm-hint').textContent;
  eq([icons(M.querySelector('.fm-head'))[0], M.querySelectorAll('.fp-nut .fm-close').length, doc.activeElement === rows()[0]], ['folder-open', 2, true]);
  tab.server.delay = 500;
  rows()[0].click();
  await tab.tick(100);
  eq([rows().length, foot()], [1, 'common.loading']);
  await tab.tick(500);
  tab.server.delay = 0;
  eq([M.querySelectorAll('.fm-md').map((x) => x.textContent), foot()], [['fp.git', '3 .md'], 'fp.pick']);
  eq([icons(rows()[1].querySelector('.fm-name')), rows()[1].querySelector('.fm-name').textContent], [['folder-git'], ' shop']);
  await click(rows()[2]);
  eq([foot(), M.querySelector('.fm-list').children.length, M.querySelectorAll('.hopc-trong').length], ['fp.empty', 0, 0]);
  tab.win.NaotaFolderPicker.open({ batDau: 'D:/nao', ghiChu: 'chọn chỗ', chon: () => '' });
  await tab.tick(0);
  eq([tab.$('fpModal').querySelector('.fm-hint').textContent, doc.activeElement.className], ['chọn chỗ', 'fm-use']);
});

test('N25 N32 N33 the style sheet adds only what the page has not', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'chat-frame.css'), 'utf8');
  eq(css.match(/^.*:focus-visible.*$/gm), ['.fm-row:focus-visible, .fp-go:focus-visible, #attachBar button:focus-visible {']);
  for (const gone of ['.the-ten', '.the-tin2', 'cf-tap', '#sendBtn', '#stopBtn', '#plusBtn']) assert.equal(css.includes(gone), false, gone);
  assert.ok(css.includes('.cf-off { display: none !important; }') && /button\.fm-row \{[^}]*width: 100%[^}]*border: 0; background: none/.test(css));
});
