/* Folder picker (NaotaFolderPicker), exercised for real: call open(), click.
 *
 *     node tests/js/test_hop_chon_thu_muc.js
 *
 * A user once asked that "add folder" should OPEN a picker instead of asking them to type a path.
 * The walk itself (start points, into a folder, up, git marks, note counts, a pasted path, a refused
 * choice, a path that does not exist) is held by test_chat_composer.js ("5 the dialog...") and
 * test_composer_menu_details.js ("N31"). This file holds what those leave out: the start screen of a
 * VPS, an older server, the way back to the start screen, and handing over the folder walked to. */
'use strict';
const { openTab } = require('./chat_frame_kit.js');

const failed = [];
function check(label, passed, detail) {
  const extra = !passed && detail ? '  [' + detail + ']' : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + extra);
  if (!passed) failed.push(label);
}

const START_POINTS = [
  { ten: 'My Second Brain', duong_dan: '/home/me/brains/My Second Brain', ghi_chu: 'brain', git: false },
  { ten: 'brains', duong_dan: '/home/me/brains', ghi_chu: 'brains', git: false },
  { ten: '~', duong_dan: '/home/me', ghi_chu: 'home', git: false },
];
const HOME = {
  path: '/home/me',
  parent: '/home',
  dirs: [
    { name: 'du-an', path: '/home/me/du-an', md: null, git: true },
    { name: 'tai-lieu', path: '/home/me/tai-lieu', md: null, git: false },
  ],
};
// The server treats an empty path as the home folder, so '' and '/home/me' list the same thing.
const FOLDER_TREE = {
  '': HOME,
  '/home/me': HOME,
  '/home/me/du-an': { path: '/home/me/du-an', parent: '/home/me', dirs: [] },
};

// Opens the picker; `starts` is what the server answers for the start points.
async function openPicker(options, starts = START_POINTS) {
  const tab = await openTab();
  tab.server.routes['/browse/starts'] = () => ({ body: { diem: starts } });
  tab.server.routes['/browse?'] = (f) => ({ body: FOLDER_TREE[decodeURIComponent(f.url.split('path=')[1])] });
  tab.win.NaotaFolderPicker.open({ demMd: false, chon: async () => '', ...options });
  await tab.tick(0);
  const modal = tab.$('fpModal');
  return {
    tab,
    modal,
    use: modal.querySelector('.fm-use'),
    rows: () => modal.querySelectorAll('.fm-row'),
    browsed: () => tab.server.asked('/browse?').map((f) => f.url),
    async press(el) {
      el.click();
      await tab.tick(0);
    },
  };
}

// Opening shows the START POINTS first rather than diving into home: on a VPS the home folder
// often holds only hidden files, the box looked empty and people went back to typing paths.
async function startPointsThenChoice() {
  let delivered = null;
  const p = await openPicker({
    brain: 'D:/nao',
    chon: async (picked) => {
      delivered = picked;
      return '';
    },
  });
  check(
    'opening asks for the start points of this brain and browses nothing yet',
    p.tab.server.asked('/browse/starts')[0].url.endsWith('brain=' + encodeURIComponent('D:/nao')) &&
      p.browsed().length === 0,
  );
  check(
    'each start point shows its full path as tooltip',
    p.rows().map((row) => row.getAttribute('title')).join() === START_POINTS.map((s) => s.duong_dan).join(),
  );
  check('Use stays disabled while no folder is open', p.use.disabled === true);
  await p.press(p.rows()[2]);
  await p.press(p.rows()[1]); // row 0 goes up
  check(
    'clicking walks: home, then the folder in it',
    p.browsed().map((url) => decodeURIComponent(url.split('path=')[1])).join() === '/home/me,/home/me/du-an',
    p.browsed().join(' '),
  );
  await p.press(p.use);
  check('Use hands back the folder walked to', delivered === '/home/me/du-an', String(delivered));
  check('and the picker closes', p.tab.$('fpModal') === null);
}

async function olderServerFallsBackToHome() {
  const p = await openPicker({}, []);
  check(
    'with no start points it still browses home, never an empty screen',
    p.browsed().length === 1 && p.browsed()[0].endsWith('path='),
    p.browsed().join(' '),
  );
  check('and the list gets built: up plus two folders', p.rows().length === 3);
}

async function homeButtonReturnsToStartPoints() {
  const p = await openPicker({ batDau: '/home/me/du-an' });
  check(
    'opening at a given folder skips the start-point request',
    p.browsed().length === 1 && p.tab.server.asked('/browse/starts').length === 0,
  );
  check('and Use is ready at once', p.use.disabled === false);
  await p.press(p.modal.querySelectorAll('.fp-nut .fm-close')[0]);
  check('the home button brings back the start points', p.rows().length === START_POINTS.length);
  check('and Use is locked again since no folder is open', p.use.disabled === true);
}

(async function main() {
  await startPointsThenChoice();
  await olderServerFallsBackToHome();
  await homeButtonReturnsToStartPoints();
  console.log();
  if (failed.length) {
    console.log('FAIL ' + failed.length + ' test: ' + failed.join(', '));
    process.exit(1);
  }
  console.log('TẤT CẢ PASS');
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
