// Project instructions (dashboard/sessions-ui.js) save by themselves. Whatever the network does, the words typed are
// what the drawer shows next time, and they only ever go to the project they were typed for.
//
//     node tests/js/test_project_instructions_kept.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const src = fs.readFileSync(path.join(__dirname, '../../dashboard/sessions-ui.js'), 'utf8');
const take = (name) => {
  const m = new RegExp('\\n\\t(async )?function ' + name + '\\(').exec(src);
  return m ? src.slice(m.index + 1, src.indexOf('\n\t}\n', m.index) + 4) : '';
};
const settle = async () => {
  for (let i = 0; i < 8; i++) await new Promise((resolve) => setImmediate(resolve));
};

const posts = [];
const onServer = { A: 'cũ của A', B: 'cũ của B' };
const badge = { className: '', textContent: '' };
const area = { value: '' };
const toasts = [];
const page = {
  instructionsTimer: null,
  failedInstructions: {},
  unsavedInstructions: {},
  projectDetail: null,
  drawerEl: {
    classList: { contains: () => page.open, add() {}, remove: () => (page.open = false) },
    querySelector: (sel) => (sel === '.ngan-instr' ? area : sel === '.ngan-luu' ? badge : null),
  },
  open: true,
  showWelcome: false,
  partnerContext: null,
  document: { body: { classList: { add() {}, remove() {} } } },
  window: { NaotaToast: (text) => toasts.push(text) },
  phrase: (k) => k,
  findProject: () => null,
  updateCharCount() {},
  fetchProjects() {},
  postForm: (url, payload) => new Promise((done) => posts.push({ url, payload, done })),
  fetch: async (url) => {
    const id = url.split('/').pop();
    return { json: async () => ({ project: { id, name: id, instructions: onServer[id] } }) };
  },
  encodeURIComponent,
  clearTimeout: () => {},
  setTimeout: () => 1,
};
vm.createContext(page);
for (const name of [
  'saveInstructions',
  'flushInstructions',
  'setSaveState',
  'wireInstructions',
  'loadProjectDetail',
  'closeDrawer',
])
  vm.runInContext(take(name), page);

// What paintDrawer does with the Instructions tab.
const show = () => {
  area.value = page.projectDetail.instructions;
  page.wireInstructions();
};
const type = (text) => {
  area.value = text;
  area.oninput();
};

(async () => {
  await page.loadProjectDetail('A');
  show();
  type('mới của A');
  page.flushInstructions(); // another tab of the drawer is opened
  show(); // and this one again, before the server has answered
  check('back on the tab before the save has landed: the new words', area.value === 'mới của A');

  // The owner opens project B while the save of A is still on its way.
  await page.loadProjectDetail('B');
  show();
  posts.shift().done({ ok: true });
  await settle();
  check("a late save does not put A's words into B", page.projectDetail.instructions === 'cũ của B');

  // The save fails after the drawer has been closed.
  type('mới của B');
  page.closeDrawer();
  const sent = posts.shift();
  check('closing the drawer sends what was just typed, to its own project', /\/projects\/B\//.test(sent.url) && sent.payload.instructions === 'mới của B');
  sent.done({ error: 'net' });
  await settle();
  check('a save that failed after closing is told', toasts.join() === 'proj.instr_err');
  page.open = true;
  await page.loadProjectDetail('B');
  show();
  check('opened again, the drawer has the words, not the old text', area.value === 'mới của B');
  const again = posts.shift();
  check('and saves them again by itself', !!again && again.payload.instructions === 'mới của B');
  if (again) again.done({ ok: true });
  await settle();
  check('until they are saved', badge.className === 'ngan-luu saved' && !posts.length);
  show();
  check('and then no more', !posts.length);

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
