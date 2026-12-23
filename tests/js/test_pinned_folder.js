/* Pinned working folder in the composer.

       node tests/js/test_pinned_folder.js

   The panel, the held pin, the claim on the first send and the words of the chip are held by
   test_chat_composer.js ("5 ..."), test_chat_sending.js ("3 a new chat", "3 the line drops while the
   folder") and test_composer_menu_details.js ("N2 N29", "N29 N30"). */
'use strict';
const fs = require('fs');
const path = require('path');
const { openTab } = require('./chat_frame_kit.js');

const ROOT = path.join(__dirname, '../..');
const html = fs.readFileSync(path.join(ROOT, 'dashboard/index.html'), 'utf8');
const vi = require('../../dashboard/i18n/vi.json'),
  en = require('../../dashboard/i18n/en.json');
let fails = [];
function check(name, cond, extra) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (!cond && extra ? '  ' + extra : ''));
  if (!cond) fails.push(name);
}

// The tray on top of the card holds the folder chip and, from github-connect.js, the repo chip.
async function checkTray() {
  const tab = await openTab();
  const posts = [];
  tab.server.routes['/coding/session/'] = (f) => {
    if (f.method === 'POST') posts.push(f.body.path);
    const kept = posts[posts.length - 1];
    return { body: { ok: true, folder: kept ? { name: 'shop', path: 'D:/brains/A/shop', exists: true } : null, in_brain: true, extra_folders: [] } };
  };
  const tray = tab.$('hopcCanh2');
  tray.insertAdjacentHTML('beforeend', '<span id="ghChip"></span>');
  await tab.win.NaotaSessions.open('s1', null, { empty: true });
  await tab.win.NaotaPinnedFolder.pin('shop');
  check('folder and repos together mark the row .is-two', tray.classList.contains('is-two') && tray.firstChild.id === 'pinChip');
  tab.$('pinChip').querySelector('.hopc-ghim-x').click();
  await tab.tick(0);
  check("the chip's X unpins the folder on the server", posts.join() === 'shop,' && !tab.$('pinChip'), JSON.stringify(posts));
  check(
    'with the folder gone the repo chip stands alone: no .is-two, the row still shows',
    !tray.classList.contains('is-two') && tray.hidden === false && tray.children.length === 1,
  );

  // Refused: the folder stays on the chip and the owner reads why.
  await tab.win.NaotaPinnedFolder.pin('shop');
  tab.server.routes['/coding/session/'] = () => ({ status: 400, body: { ok: false, error: 'đang chạy' } });
  tab.$('pinChip').querySelector('.hopc-ghim-x').click();
  await tab.tick(0);
  check(
    "a refused unpin keeps the chip and shows the server's reason",
    !!tab.$('pinChip') && tab.$('attachBar').querySelector('.dinh-ghi').textContent === 'đang chạy',
  );
}

check('folder upload input is gone', html.indexOf('id="folderInput"') === -1);
[
  'cp.pin_folder',
  'cp.pin_search_ph',
  'cp.pin_browse',
  'cp.pin_unpin',
  'cp.pin_outside',
  'cp.pin_gone',
  'cp.pin_failed',
  'cp.pin_empty',
].forEach((k) => check('i18n key ' + k + ' in vi and en', !!vi[k] && !!en[k]));
check(
  'old folder upload strings removed',
  ['cp.folder', 'cp.folder_skipped', 'cp.folder_over', 'cp.folder_empty', 'cp.folder_flat'].every(
    (k) => !vi[k] && !en[k],
  ),
);

checkTray()
  .catch((err) => check('the chat pane ran', false, String((err && err.stack) || err)))
  .then(() => {
    if (fails.length) {
      console.log('\nFAIL - test_pinned_folder: ' + fails.length);
      process.exit(1);
    }
    console.log('\nOK - test_pinned_folder: all pass');
  });
