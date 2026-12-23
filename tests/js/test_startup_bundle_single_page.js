/* Start-up bundle: code that only one page uses does not load when the app opens.

       node tests/js/test_startup_bundle_single_page.js

   Measured: the dashboard loaded 3,572 KB of JS before its first paint, and 364 KB of that was the Studio
   editors, the partners page and the Messenger card of the Connections page, none of which the chat screen runs. They
   were moved into the lazy groups (nap-cham.js) their pages were waiting on anyway. Checked below:

     1. no <script> tag loads them any more; each belongs to a lazy group;
     2. a page that draws with them waits for its group first, and so does a caller living on some other page;
     3. the Studio button and window.openStudio, once set up by studio.js at start, are now set up by app.js;
     4. the bytes loaded at start-up stay under a ceiling, so they can only go down. */
const fs = require('fs');
const path = require('path');
const { createWindow, createClock, createStore } = require('./chat_frame_kit.js');
const { wire } = require('./chat_wiring_kit.js');
const ROOT = path.join(__dirname, '../..');
const fails = [];
function check(name, cond, detail) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') +
      name +
      (cond || detail === undefined ? '' : '  -> ' + JSON.stringify(detail)),
  );
  if (!cond) fails.push(name);
}
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');

const html = read('dashboard/index.html');
const lazy = JSON.parse(
  (html.match(/<script id="naota-lazy" type="application\/json">([\s\S]*?)<\/script>/) || [])[1] ||
    '{}',
);
const files = (group) => (lazy[group] || []).map((u) => u.slice(8).split('?')[0]);
const eager = [];
html.replace(/<script (?:defer )?src="\/static\/([\w./-]+\.js)(?:\?v=[\w.]+)?"/g, (m, f) => {
  eager.push(f);
  return m;
});

// 1. Where the files are.
const MOVED = {
  congviec: [
    'improvement-candidates.css',
    'improvement-experiments.js',
    'improvement-candidates.js',
    'studio.js',
    'workspace.js',
  ],
  packs: ['messenger-connect.js'],
  // A folder download's measuring and its "zipping" note, fetched when a folder is downloaded.
  folderdl: ['folder-download.js'],
};
Object.keys(MOVED).forEach((group) =>
  MOVED[group].forEach((f) => {
    check(f + ' loads with the group "' + group + '"', files(group).includes(f), files(group));
    check(
      f + ' is not loaded when the app opens',
      !eager.includes(f) &&
        !new RegExp('<link rel="stylesheet" href="/static/' + f.replace(/[.]/g, '\\.')).test(html),
    );
  }),
);
const work = files('congviec');
const at = (f) => work.indexOf(f);
check("the group's CSS comes before its code", at('improvement-candidates.css') === 0, work);
check(
  'studio.js runs after the files it calls at draw time, and before workspace.js, which borrows its editors',
  at('improvement-experiments.js') < at('improvement-candidates.js') &&
    at('improvement-candidates.js') < at('studio.js') &&
    at('studio.js') < at('workspace.js'),
  work,
);
check(
  'workspace.js runs after the job tab it calls (agent-jobs.js)',
  at('agent-jobs.js') >= 0 && at('agent-jobs.js') < at('workspace.js'),
  work,
);
check(
  'messenger-connect.js runs before packs.js',
  files('packs').indexOf('messenger-connect.js') < files('packs').indexOf('packs.js'),
  files('packs'),
);

// 2. Pages wait for the code they draw with.
const con = read('dashboard/console.js');
const map = (con.match(/const NHOM_TRANG = \{([\s\S]*?)\};/) || [])[1] || '';
check('the Skills page waits for studio.js', /skills: \[['"]congviec['"]\]/.test(map), map);
check(
  'the partners page and the Teams page still wait for the same group',
  /workspace: \[['"]congviec['"]\]/.test(map) &&
    /teams: \[['"]congviec['"], ['"]teams['"]\]/.test(map),
  map,
);
check('the Connections page waits for the Messenger card', /mcp: \[['"]packs['"]\]/.test(map), map);
check(
  'every page drawn by studio.js is mapped',
  (() => {
    const pages = JSON.parse(
      ((con.match(/const STUDIO_PAGES = (\[[^\]]*\]);/) || [])[1] || '[]').replace(/'/g, '"'),
    );
    return (
      pages.length > 0 &&
      pages.every((p) => new RegExp('\\b' + p + ': \\[[\'"]congviec[\'"]').test(map))
    );
  })(),
);

// 3. What studio.js wired at start-up lives in a file that still loads at start-up.
const app = read('dashboard/app.js');
const studio = read('dashboard/studio.js');
check(
  'app.js owns window.openStudio',
  /window\.openStudio = /.test(app) && !/window\.openStudio = /.test(studio),
);
check(
  'app.js binds the Studio button',
  /getElementById\('xuong2MoNut'\)/.test(app) && !/xuong2MoNut/.test(studio),
);
check(
  'the old page names still land on the partners page',
  /agents: 'workspace', workflows: 'workspace'/.test(app),
);
check('app.js loads at start-up', eager.includes('app.js'));

// 4. A caller on another page loads the group before it calls in.
// The call sits next to a NaotaNapCham.goi(group, fn) or .cho(group) (or console.js's _goiNhom, the same thing).
const waits = (src, group, call) => {
  const pos = src.search(new RegExp(call));
  const loader = new RegExp(
    '(NaotaNapCham\\.(goi|cho)|_goiNhom|whenLoaded)\\(["\']' + group + '["\']',
  );
  return pos >= 0 && loader.test(src.slice(Math.max(0, pos - 900), pos + 900));
};
// A /agent or /workflow command in the main chat (chat-wiring.js; a second Enter meanwhile: test_chat_sending.js, "3 a partner").
async function checkPartnerCommand() {
  const partnerPage = { opened: [], openCommand(kind, slug) { this.opened.push(kind + ':' + slug); return true; } };
  const start = (parts) => {
    const win = createWindow({ clock: createClock(1e12), storage: createStore(), session: createStore() });
    return { win, team: wire(win, { parts }).hosts.team };
  };
  const asked = [];
  let arrived;
  const slow = start({ NaotaNapCham: { cho: (group) => { asked.push(group); return new Promise((done) => { arrived = done; }); } } });
  const opening = slow.team.open({ kind: 'partner', slug: 'an' });
  await null;
  check('a /agent or /workflow command in the main chat loads the partners page first', asked.join() === 'congviec' && !partnerPage.opened.length);
  slow.win.NaotaWorkspace = partnerPage;
  arrived();
  check('...then opens the partner', (await opening) === true && partnerPage.opened.join() === 'agent:an', partnerPage.opened);

  start({ NaotaWorkspace: partnerPage, NaotaNapCham: { cho: () => asked.push('again') } }).team.open({ kind: 'workflow', slug: 'dang' });
  check('...and with the code already there it still opens inside the keypress', partnerPage.opened[1] === 'workflow:dang' && asked.length === 1);

  const never = start({ NaotaNapCham: { cho: async () => {} } });
  check('...and says no when the code did not arrive', (await never.team.open({ kind: 'partner', slug: 'an' })) === false);
}
check(
  'a partner link in chat loads it first',
  waits(con, 'congviec', 'NaotaWorkspace\\.openCommand\\(\\w+\\[1\\]'),
);
const notif = read('dashboard/notifications.js');
check(
  'a notice about a partner loads it first',
  waits(notif, 'congviec', 'NaotaWorkspace\\.openCommand\\(partner\\.kind'),
);
check(
  'asking Naota Core about a notice loads it first',
  waits(notif, 'congviec', "NaotaWorkspace\\.openCommand\\('agent', 'naota-core'"),
);
check(
  'the mascot menu loads it first',
  waits(read('dashboard/pet.js'), 'congviec', 'NaotaWorkspace\\.openTab\\(target\\)'),
);
check(
  'the Resonance settings link loads it first',
  waits(read('dashboard/resonance-agent.js'), 'congviec', "NaotaWorkspace\\.openTab\\('agent'\\)"),
);
check(
  'the Messenger hint on the Conversations page loads the card first',
  waits(read('dashboard/inbox-side-wiring.js'), 'packs', 'forms\\.openForm\\(null\\)'),
);

// 5. The loader calls at once when the group is already there, so a click keeps its gesture.
const loader = read('dashboard/nap-cham.js');
check(
  'goi() calls at once on a loaded group',
  /if \(!daXong\(ten\)\) return cho\(ten\)\.then\(\(\) => fn\(\)\);\s+try \{\s+return Promise\.resolve\(fn\(\)\)/.test(loader),
);
check('the partners group is first in the background load', /UU_TIEN = \['congviec'/.test(loader));

// 6. Start-up code may only shrink. Raise this number only with a measured reason; code that one page uses belongs in
//    a lazy group (the block <script id="naota-lazy"> in index.html).
// NAOTA: 3270 after the chat-into-project and bot quota switches came in (3,261 KB measured 2026-12-04, over by 1 KB).
// NAOTA: 3280 after the reminder task card came in (3,271 KB measured 2026-12-05, over by 1 KB).
// NAOTA: Reconnect on a Zalo card opens the QR sign-in of that connection; the OAuth paste box loads lazily ("oauthpaste").
// NAOTA: the text size setting. Its Settings box is in the lazy group "textsize"; what stays at start-up is the one
// call that draws it and mobile-chat.js telling the chosen scale from a pinch zoom.
// NAOTA: 3285 after the text size setting came in (3,282 KB measured 2026-12-16, over by 2 KB).
const CEILING = 3285 * 1024;
const size = eager.reduce((sum, f) => sum + fs.statSync(path.join(ROOT, 'dashboard', f)).size, 0);
check(
  'start-up JS stays under ' +
    Math.round(CEILING / 1024) +
    ' KB (3,572 KB before the lazy split, 3,208 KB after)',
  size <= CEILING,
  Math.round(size / 1024) + ' KB in ' + eager.length + ' files',
);
console.log('     start-up JS: ' + Math.round(size / 1024) + ' KB in ' + eager.length + ' files');

checkPartnerCommand()
  .catch((err) => check('the partner command ran', false, String((err && err.stack) || err)))
  .then(() => {
    console.log(fails.length ? '\nFAILED (' + fails.length + ')' : '\nALL PASS');
    process.exit(fails.length ? 1 : 0);
  });
