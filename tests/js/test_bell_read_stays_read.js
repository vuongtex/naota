/* The bell keeps what was read as read, takes back the system notification, and shows how often one
   error came back.

       node tests/js/test_bell_read_stays_read.js

   Runs the real notifications.js and bell-panel.js on a tiny fake page, no jsdom. */
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readText = (...parts) => fs.readFileSync(path.join(dashboardDir, ...parts), 'utf8');
const notificationsSrc = readText('notifications.js');
const bellPanelSrc = readText('bell-panel.js');
const viStrings = JSON.parse(readText('i18n', 'vi.json'));

const failures = [];
const check = (label, passed, detail) => {
  const note = passed || detail === undefined ? '' : '  [' + detail + ']';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failures.push(label);
};

// ----- Fake page: one fake element per id, listeners kept so the test can press them -----
const elementsById = {};
function getElement(elementId) {
  if (elementsById[elementId]) return elementsById[elementId];
  const element = {
    id: elementId,
    hidden: false,
    innerHTML: '',
    textContent: '',
    disabled: false,
    dataset: {},
    className: '',
    _h: {},
    classList: { toggle() {}, add() {}, remove() {} },
    addEventListener(eventName, handler) {
      if (!this._h[eventName]) this._h[eventName] = [];
      this._h[eventName].push(handler);
    },
    setAttribute() {},
    querySelector: () => null,
    querySelectorAll: () => [],
  };
  elementsById[elementId] = element;
  return element;
}

const storageData = {};
global.localStorage = {
  getItem: (key) => (key in storageData ? storageData[key] : null),
  setItem: (key, value) => {
    storageData[key] = String(value);
  },
};
global.document = {
  readyState: 'complete',
  hidden: false,
  getElementById: getElement,
  addEventListener() {},
};
global.location = { search: '', pathname: '/', origin: 'http://x' };
global.history = { replaceState() {} };
global.window = global;
window.t = (key, params) => {
  let text = viStrings[key] || key;
  for (const name of Object.keys(params || {})) text = text.replace('{' + name + '}', params[name]);
  return text;
};
window.addEventListener = () => {};
window.ic = (iconName) => '<svg data-ic="' + iconName + '"></svg>';

// ----- Fake server and fake phone -----
const A = 'aaaaaaaaaaaa';
const B = 'bbbbbbbbbbbb';
const items = [
  { id: A, kind: 'report', title: 'Error A', body: 'x', ts: 2, read: false, count: 12 },
  { id: B, kind: 'report', title: 'Error B', body: 'x', ts: 1, read: false },
];
let newsRead = [];
let holdInbox = null;
const unread = () => items.filter((x) => !x.read).length;
const answer = (data) => ({ ok: true, status: 200, json: () => Promise.resolve(data) });
global.fetch = async (url, options) => {
  if (url.startsWith('/inbox?')) {
    const snapshot = JSON.parse(JSON.stringify({ items, unread: unread() }));
    if (holdInbox) await holdInbox; // the list was built before the read landed
    return answer(snapshot);
  }
  if (url === '/inbox/read') {
    const body = JSON.parse(options.body);
    for (const x of items) if (body.all || body.id === x.id || (body.ids || []).includes(x.id)) x.read = true;
    return answer({ ok: true, unread: unread() });
  }
  if (url === '/notifications') return answer({ items: [{ id: 'n1', kind: 'community', title: 'News 1' }] });
  if (url === '/notifications/read') return answer({ read: newsRead });
  return answer({});
};
const closed = [];
const shown = ['naota-' + A, 'naota-' + B, 'naota-chat', 'naota-' + 'c'.repeat(12)].map((tag) => ({
  tag,
  close: () => closed.push(tag),
}));
Object.defineProperty(global, 'navigator', {
  configurable: true,
  value: {
    serviceWorker: { getRegistration: async () => ({ getNotifications: async () => shown }) },
  },
});
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

new Function(bellPanelSrc)();
new Function(notificationsSrc)();
const list = getElement('thongbaoDs');
const bell = window.NaotaInbox;

(async () => {
  await settle();
  check('both errors are listed', /Error A/.test(list.innerHTML) && /Error B/.test(list.innerHTML));
  check('a repeated error shows its count once', (list.innerHTML.match(/×12/g) || []).length === 1);
  check('a single one shows no count', !/×1</.test(list.innerHTML));
  check('nothing read yet: no system notification is closed', closed.length === 0, closed);

  // Read while an older list is still on its way.
  let release;
  holdInbox = new Promise((resolve) => (release = resolve));
  bell.refresh();
  await settle();
  for (const handler of getElement('notificationReadAll')._h.click) handler();
  await settle();
  holdInbox = null;
  release();
  await settle();
  check('a late list does not bring read notices back', !/Error [AB]/.test(list.innerHTML), list.innerHTML);
  check(
    'only the read notices leave the phone screen',
    [...new Set(closed)].sort().join() === ['naota-' + A, 'naota-' + B].join(),
    closed,
  );

  // Another device: something new arrives, then it is read over there.
  items.push({ id: 'dddddddddddd', kind: 'report', title: 'Error D', body: 'x', ts: 3, read: false });
  bell.refresh();
  await settle();
  check('a new error shows', /Error D/.test(list.innerHTML));
  items[2].read = true;
  bell.refresh();
  await settle();
  check('read elsewhere: gone here on the next load', !/Error D/.test(list.innerHTML));

  console.log(failures.length ? 'FAIL ' + failures.length : 'OK');
  process.exit(failures.length ? 1 : 0);
})();
