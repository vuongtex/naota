/* Deep link to a single Tasks item: `#task=<id>`.

       node tests/js/test_deep_link_task.js

   A link used to be able to name only a page (`#p=tasks`) or a file (`#open=`). Someone sent
   from outside the dashboard therefore landed on the Tasks page and had to hunt for the item.
   The three prefixes `k:` (Kanban job), `r:` (reminder) and `m:` (the owner's own task) now
   open the page, switch to the tab holding the item and show its details.

   The pieces under test are cut out of console.js (deepLinkTask, openTaskLink, runDeepLink) and
   tasks.js (openItem, show) and evaluated inside vm sandboxes with stubbed neighbours. */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const REPO = path.join(__dirname, '..', '..');
const readDashboard = (name) => fs.readFileSync(path.join(REPO, 'dashboard', name), 'utf8');
const consoleSource = readDashboard('console.js');
const tasksSource = readDashboard('tasks.js');

const failed = [];
function check(label, passed, detail) {
  let line = (passed ? 'ok   ' : 'FAIL ') + label;
  if (!passed && detail !== undefined) line += '  ' + JSON.stringify(detail);
  console.log(line);
  if (!passed) failed.push(label);
}

// Cuts one two-space-indented function out of a dashboard file, up to its closing brace.
function sliceFunction(source, header) {
  const begin = source.indexOf(header);
  if (begin < 0) return '';
  return source.slice(begin, source.indexOf('\n  }\n', begin) + 4);
}

// Evaluates `code` in a fresh context built from `globals`, then exposes the named functions.
function evaluate(globals, code, names) {
  vm.createContext(globals);
  const exports = names.map((name) => `this.${name} = ${name};`).join(' ');
  vm.runInContext(code + '\n' + exports, globals);
  return globals;
}

const sameLog = (log, expected) => JSON.stringify(log) === JSON.stringify(expected);

function checkHashParsing() {
  const body = sliceFunction(consoleSource, '  function deepLinkTask(hash) {');
  check('console.js has deepLinkTask', !!body);
  const parse = evaluate({}, body, ['deepLinkTask']).deepLinkTask;
  check(
    'CANARY: an own task, a reminder and a Kanban job are task links',
    parse('#task=m:t_12ab') === 'm:t_12ab' &&
      parse('#task=r:r_593cbc299d') === 'r:r_593cbc299d' &&
      parse('#task=k:j7c889795') === 'k:j7c889795',
  );
  check(
    'an id without a known prefix is ignored',
    ['#task=abc', '#task=x:1', '#task='].every((hash) => parse(hash) === ''),
  );
  check(
    'CANARY: markup or a path in the id is ignored',
    ['#task=m:<img>', '#task=m:a/b', '#task=m:a b', '#task=m:a&x=1'].every(
      (hash) => parse(hash) === '',
    ),
  );
  check(
    'other hashes are not task links',
    ['#p=tasks', '#open=a.md', '', null].every((hash) => parse(hash) === ''),
  );
  return parse;
}

function checkRouting(parseTask) {
  const afterBoot = consoleSource.slice(consoleSource.indexOf('function boot()'));
  const from = afterBoot.indexOf('    let deepHashDone = null;');
  const body = afterBoot.slice(from, afterBoot.indexOf('\n    };\n', from) + 7);
  const actions = [];
  const sandbox = evaluate(
    {
      location: { hash: '' },
      deepLinkTask: parseTask,
      deepLinkPage: (hash) => (hash === '#p=tasks' ? 'tasks' : ''),
      openTaskLink: (id) => actions.push('task:' + id),
      openVaultPath: (file) => actions.push('open:' + file),
      moCongSu: (name) => actions.push('cs:' + name),
      Alpine: { store: () => ({ go: (page) => actions.push('go:' + page) }) },
    },
    body,
    ['runDeepLink'],
  );
  const follow = (hash) => {
    actions.length = 0;
    sandbox.location.hash = hash;
    sandbox.runDeepLink();
    return JSON.stringify(actions);
  };
  check(
    "CANARY: #task=m:t1 -> openTaskLink('m:t1')",
    follow('#task=m:t1') === '["task:m:t1"]',
    actions,
  );
  check('#p=tasks still only opens the page', follow('#p=tasks') === '["go:tasks"]', actions);
  check(
    '#open= still only opens the file',
    follow('#open=wiki%2Fa.md') === '["open:wiki/a.md"]',
    actions,
  );
  check('a bad task id opens nothing', follow('#task=zzz') === '[]', actions);
}

async function checkOpenTaskLink() {
  const body = sliceFunction(consoleSource, '  async function openTaskLink(id) {');
  check('console.js has openTaskLink', !!body);
  const withPage = (tasksPage) => {
    const log = [];
    return evaluate(
      {
        log,
        window: { NaotaTasks: tasksPage },
        Alpine: { store: () => ({ go: (page) => log.push('go:' + page) }) },
        toast: (message, isError) => log.push('toast:' + message + ':' + isError),
        t: (key) => key,
        setTimeout: (callback) => setTimeout(callback, 0),
        Promise,
      },
      body,
      ['openTaskLink'],
    );
  };

  let readyPolls = 0;
  const slowPage = withPage({
    ready: () => ++readyPolls > 3,
    openItem: async (id) => {
      slowPage.log.push('item:' + id);
      return true;
    },
  });
  let opened = await slowPage.openTaskLink('m:t1');
  check(
    'CANARY: waits for the page, then opens the item',
    opened === true && sameLog(slowPage.log, ['go:tasks', 'item:m:t1']),
    slowPage.log,
  );

  const missingItem = withPage({ ready: () => true, openItem: async () => false });
  opened = await missingItem.openTaskLink('m:gone');
  check(
    'an item this brain lacks: says so, stays on Tasks',
    opened === false && sameLog(missingItem.log, ['go:tasks', 'toast:nv.link_missing:true']),
    missingItem.log,
  );

  const noPage = withPage(undefined);
  opened = await noPage.openTaskLink('m:t1');
  check(
    'the page never loads: gives up quietly',
    opened === false && sameLog(noPage.log, ['go:tasks']),
    noPage.log,
  );
}

async function checkOpenItem() {
  const openItemBody = sliceFunction(tasksSource, '  async function openItem(id) {');
  const showBody = (/ {2}function show\(ref\) \{[^\n]*\}\n/.exec(tasksSource) || [''])[0];
  check(
    'tasks.js has openItem, and show() goes through it',
    !!openItemBody && /openItem\("k:"/.test(showBody),
  );
  check(
    'tasks.js exports openItem',
    /window\.NaotaTasks = \{[^\n]*openItem: openItem/.test(tasksSource),
  );

  // knownIds is what find() can see now; idsAfterReload appear once load() has run.
  const tasksPage = (state, knownIds, idsAfterReload = []) => {
    const log = [];
    const page = {
      S: state,
      log,
      setTab: (tab) => {
        log.push('tab:' + tab);
        page.S.tab = tab;
        if (tab === 'me') page.S.sheet = { kind: 'morning' };
      },
      find: (id) => (knownIds.includes(id) ? { id } : null),
      load: async () => {
        log.push('load');
        knownIds.push(...idsAfterReload);
      },
      openDetail: (id) => log.push('detail:' + id),
    };
    return evaluate(page, showBody + openItemBody, ['openItem', 'show']);
  };

  let page = tasksPage({ ai: {}, tab: 'ai' }, ['m:t1']);
  let opened = await page.openItem('m:t1');
  check(
    'CANARY: an own task switches to the Mine tab and opens',
    opened === true && sameLog(page.log, ['tab:me', 'detail:m:t1']),
    page.log,
  );
  check('the morning sheet does not cover the opened task', page.S.sheet === null);

  page = tasksPage({ ai: {}, tab: 'me' }, ['r:r1']);
  opened = await page.openItem('r:r1');
  check(
    'a reminder switches to the Naota tab and opens',
    opened === true && sameLog(page.log, ['tab:ai', 'detail:r:r1']),
    page.log,
  );

  page = tasksPage({ ai: {}, tab: 'ai' }, [], ['k:j1']);
  opened = await page.show('j1');
  check(
    'show() still opens a Kanban job, reloading once when it is new',
    opened === true && sameLog(page.log, ['load', 'detail:k:j1']),
    page.log,
  );

  page = tasksPage({ ai: {}, tab: 'ai' }, []);
  opened = await page.openItem('k:none');
  check(
    'an unknown id: false, nothing opened',
    opened === false && sameLog(page.log, ['load']),
    page.log,
  );

  page = tasksPage(null, ['m:t1']);
  check('page not mounted: false', (await page.openItem('m:t1')) === false);
}

function checkMissingItemText() {
  const vi = JSON.parse(readDashboard('i18n/vi.json'));
  const en = JSON.parse(readDashboard('i18n/en.json'));
  check(
    'nv.link_missing is in vi.json and en.json',
    !!vi['nv.link_missing'] && !!en['nv.link_missing'],
  );
}

async function main() {
  const parseTask = checkHashParsing();
  checkRouting(parseTask);
  await checkOpenTaskLink();
  await checkOpenItem();
  checkMissingItemText();
  console.log(failed.length ? '\n' + failed.length + ' FAILED' : '\nall ok');
  process.exit(failed.length ? 1 : 0);
}

main();
