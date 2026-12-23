/* loi-noi.md, round two: every request has its case, named by its code. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { assert, test, openTab, load } = require('./chat_frame_kit.js');

const eq = assert.deepEqual;
const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'chat-frame.css'), 'utf8');
const pictures = (el) => el.querySelectorAll('svg').map((x) => x.getAttribute('data-ic'));
const press = async (tab, el) => { el.click(); await tab.tick(0); };

async function talked(o) {
  const tab = await openTab(o);
  await tab.send('chào');
  const sid = tab.sid();
  tab.server.answer(sid, 'dạ');
  await tab.tick(1000);
  return { tab, sid, server: tab.server };
}
// The server keeps extra messages without a number and says so.
function numberless(server) {
  server.steer = (s, f) => {
    server.add(f.session_id, 'user', f.message);
    server.to(s, { type: 'steer_ack', session_id: f.session_id, client_id: f.client_id, steer_id: 0, mode: 'after' });
  };
}

test('P1 four messages kept while offline: one opens a turn, three become turns of their own, none is called dropped', async () => {
  for (const gap of [500, 1000]) {
    const { tab, sid, server } = await talked();
    numberless(server);
    server.down();
    for (const words of ['một', 'hai', 'ba', 'bốn']) { await tab.send(words); await tab.tick(700); }
    server.back();
    await tab.tick(5000);
    eq([tab.messages().length, server.got.filter((f) => f.action === 'steer').map((f) => f.message)], [2, ['hai', 'ba', 'bốn']]);
    eq(tab.steers(), ['app.steer_after', 'app.steer_after', 'app.steer_after']);
    await tab.tick(3000);
    server.answer(sid, 'đáp một');
    await tab.tick(10);
    eq(tab.steers(), ['app.steer_after', 'app.steer_after', 'app.steer_after']);
    for (const words of ['hai', 'ba', 'bốn']) {
      await tab.tick(gap);
      server.all({ type: 'steer_turn', session_id: sid, ids: [] });
      server.start(sid);
      await tab.tick(2000);
      server.answer(sid, `đáp ${words}`);
      await tab.tick(10);
      eq(tab.steers(), ['app.steer_turn', 'app.steer_turn', 'app.steer_turn'], words);
    }
    await tab.tick(20000);
    eq([tab.steers().includes('app.steer_dropped'), tab.answers().slice(-4), tab.users().length], [false, ['đáp một', 'đáp hai', 'đáp ba', 'đáp bốn'], 5]);
  }
});

test('P1 the same after a reload in the middle; a message really passed over by a later turn is still told', async () => {
  const { tab, sid, server } = await talked();
  numberless(server);
  server.down();
  for (const words of ['một', 'hai']) { await tab.send(words); await tab.tick(700); }
  server.back();
  await tab.tick(5000);
  const kept = tab.app.cx.room.cur.convo.filter((r) => r.steer);
  assert.ok(kept[0].steer.at > kept[0].born, 'when it left, not when it was typed');
  const again = await tab.reload();
  await again.tick(10);
  server.answer(sid, 'đáp một');
  await again.tick(10);
  eq(again.steers(), ['app.steer_after']);
  await again.tick(5000); // nothing came of it: the owner goes on
  await again.send('mới');
  server.answer(sid, 'đáp mới');
  await again.tick(10);
  eq(again.steers(), ['app.steer_dropped']);
});

test('P2 pictures in the rows are 18 and 15px whatever the page gives them; the chip is left to the page', () => {
  assert.ok(/\.hopc-mi > \.hopc-hinh \{ width: 18px !important; height: 18px !important;/.test(css));
  assert.ok(/\.hopc-mi > \.hopc-mui \{ width: 15px !important; height: 15px !important;/.test(css));
  eq(css.split('\n').filter((l) => /hopc-ghim/.test(l) && /(^|[ {;])(width|height|padding)\s*:/.test(l)), []);
});

test('P3 the plug is our own drawing and stands upright; the other pictures stay the page\'s', async () => {
  const tab = await openTab();
  const { icon } = tab.win.NaotaComposerMenu;
  eq(['clip', 'folder', 'file', 'users', 'chevron', 'back'].filter((n) => !icon[n].includes('data-ic=')), []);
  assert.ok(/^<svg class="hopc-hinh" viewBox="0 0 24 24"/.test(icon.plug) && !icon.plug.includes('data-ic'));
  const starts = Array.from(icon.plug.matchAll(/ d="M([\d.]+) ([\d.]+)([a-z])/g), (m) => [Number(m[1]), Number(m[2]), m[3]]);
  const [left, right, body, cord] = starts;
  eq([left[2], right[2], cord[2], left[1] === right[1], left[0] + right[0], cord[0]], ['v', 'v', 'v', true, 24, 12]);
  assert.ok(left[1] < body[1] && body[1] < cord[1]);
  tab.$('plusBtn').click();
  assert.ok(tab.$('plusMenu').querySelector('[data-id="connections"]').querySelector('path'));
});

test('P4 paths that start with the name of the brain: the way back is the top, notes leave that name out', async () => {
  const tab = await openTab();
  const root = 'Brain Default';
  const tree = { [root]: ['memory'], [`${root}/memory`]: ['facts'], [`${root}/memory/facts`]: [] };
  tab.server.routes['/files/list'] = (f) => {
    const at = f.url.includes('&path=') ? decodeURIComponent(f.url.split('&path=')[1]) : root;
    return { body: { path: at, home: root, items: tree[at].map((name) => ({ name, type: 'dir', path: `${at}/${name}`, dirs: tree[`${at}/${name}`].length })) } };
  };
  tab.server.routes['/files/search'] = () => ({ body: { items: [{ name: 'facts', path: `${root}/memory/facts` }, { name: 'memory', path: `${root}/memory` }, { name: 'x', path: `${root} 2/x` }] } });
  const menu = tab.$('plusMenu');
  const texts = () => menu.querySelectorAll('.cp-results button').map((x) => x.textContent);
  await press(tab, tab.$('plusBtn'));
  await press(tab, menu.querySelector('[data-id="folder"]'));
  eq(texts(), ['memory', '›']);
  await press(tab, menu.querySelector('.hopc-vao'));
  eq(texts(), ['‹ cp.pin_top', 'cp.pin_here memory', 'facts']);
  await press(tab, menu.querySelector('.cp-results .hopc-lui'));
  eq([texts(), tab.server.asked('/files/list').pop().url.includes('path=')], [['memory', '›'], false]);
  const field = menu.querySelector('.hopc-tim');
  field.value = 'm';
  field.dispatchEvent(new tab.win.Event('input'));
  await tab.tick(300);
  eq(menu.querySelectorAll('.cp-results .hopc-mi').map((x) => (x.querySelector('.hopc-mi-nhac') || { textContent: '' }).textContent), ['memory/facts', '', `${root} 2/x`]);
});

test('P5 the folder dialog: picture inside the title, one kind of picture in the first list, size left to the page', async () => {
  const tab = await openTab();
  tab.server.routes['/browse/starts'] = () => ({ body: { diem: ['brain', 'brains', 'home', 'drive'].map((k) => ({ ten: k, duong_dan: `D:/${k}`, ghi_chu: k, git: k === 'brain' })) } });
  for (const [tieuDe, words] of [['', ' fp.title'], ['Chọn', ' Chọn']]) {
    tab.win.NaotaFolderPicker.open({ tieuDe, chon: () => '' });
    await tab.tick(0);
    const modal = tab.$('fpModal');
    const head = modal.querySelector('.fm-head');
    eq([head.children.map((x) => x.tagName), head.children[0].textContent, head.children[0].firstChild.getAttribute('data-ic')], [['SPAN', 'DIV'], words, 'folder-open']);
    eq(modal.querySelectorAll('.fm-row').map((r) => pictures(r).join()), ['folder', 'folder', 'folder', 'folder']);
  }
  assert.ok(/button\.fm-row \{[^}]*font-size: var\(--fs-ui\)/.test(css));
  eq(css.split('}').filter((r) => (/\.fm-row/.test(r) && /min-height|padding/.test(r)) || (/\.thumuc-hop2/.test(r) && /width/.test(r))), []);
});

test('P6 the tray: height left to the page, still scrolls', () => {
  eq([css.includes('max-height'), /#attachBar\.co-cacmuc \{ overflow-y: auto;/.test(css)], [false, true]);
});

test('P7 a file in a message: picture, one space, name', async () => {
  const tab = await openTab();
  tab.server.add('a', 'user', load('chat-blocks.js').compose({ files: [{ name: 'gia.xlsx', staged: 'D:/tam/gia.xlsx', kind: 'file' }], core: 'xem' }));
  await tab.win.NaotaSessions.open('a');
  const card = tab.all('.tep2-nhan')[0];
  eq([card.childNodes.length, card.firstChild.getAttribute('data-ic'), card.textContent], [3, 'file-text', ' gia.xlsx']);
});

test('P8 the line goes in the middle of a goal round and the turn is gone: goal.turnDone(chat, "lost") once', async () => {
  const calls = [];
  const { tab, sid, server } = await talked({ hosts: { goal: { active: () => true, turnDone: (...a) => calls.push(a) } } });
  calls.length = 0;
  await tab.send('làm tiếp');
  server.say(sid, 'đang làm');
  await tab.tick(100);
  server.down();
  await tab.tick(4000);
  eq(calls, []);
  server.running.clear();
  server.back();
  await tab.tick(30000);
  eq(calls, [[sid, 'lost']]);
});
