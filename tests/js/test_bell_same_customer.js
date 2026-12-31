/* The bell and one customer with several notices: opening one reads them all; a notice is read without
   a click only while its own chat is on screen in front of the owner.

       node tests/js/test_bell_same_customer.js

   Runs the real notifications.js on a tiny fake page, no jsdom. */
const fs = require('fs');
const path = require('path');
const dashboard = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(dashboard, name), 'utf8');

let bad = 0;
const check = (label, passed, detail) => {
  console.log((passed ? 'ok   ' : 'FAIL ') + label + (passed ? '' : '  [' + JSON.stringify(detail) + ']'));
  if (!passed) bad++;
};

const elements = {};
let chatDrawn = true;
const element = (id) =>
  (elements[id] = elements[id] || {
    dataset: {},
    classList: { toggle() {}, add() {}, remove() {} },
    addEventListener() {},
    setAttribute() {},
    getClientRects: () => (id !== 'chatArea' || chatDrawn ? [1] : []),
  });
global.localStorage = { getItem: () => null, setItem() {} };
global.document = { readyState: 'complete', hidden: false, getElementById: element, addEventListener() {} };
global.location = { search: '', pathname: '/', origin: 'http://x' };
global.window = global;
window.t = (key) => key;
window.addEventListener = () => {};
const tick = () => window.NaotaInbox.readShown(); // push.js calls it: input, focus, every 5 seconds

let here = true;
let chat = '';
let customer = 0;
const opened = [];
window.NaotaPush = { batDuoc: () => false, lyDo: () => '', present: () => here };
window.NaotaSessions = { current: () => chat, open: () => {} };
window.NaotaConversations = { shown: () => customer };
window.NaotaOpenConv = (id) => opened.push(id);

let items = [];
const unread = () => items.filter((x) => !x.read).map((x) => x.id).join();
const answer = (data) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(data)) });
global.fetch = async (url, options) => {
  if (url.startsWith('/inbox?')) return answer({ items, unread: items.filter((x) => !x.read).length });
  if (url === '/inbox/read') {
    const body = JSON.parse(options.body);
    items.forEach((x) => {
      if (x.id === body.id || (body.ids || []).includes(x.id)) x.read = true;
      if (body.session_id && x.session_id === body.session_id) x.read = true;
    });
    return answer({ ok: true, unread: items.filter((x) => !x.read).length });
  }
  return answer({ items: [], read: [] });
};
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
const about = (id, channel, session_id) => ({ id, channel, session_id: session_id || '', title: id, read: false });
const bell = () => window.NaotaInbox;
const fill = async (list) => {
  items = list;
  bell().refresh();
  await settle();
};

new Function(read('notifications.js'))();
(async () => {
  await settle();
  const three = () => [about('a', 'chatbot-chat:7'), about('b', 'chatbot-chat:7'), about('c', 'chatbot-chat:8'), about('d', '')];
  await fill(three());
  bell().openItem('a');
  await settle();
  check('opening one reads the others of that customer only', unread() === 'c,d', unread());
  check('and opens that chat', opened.join() === '7', opened);
  await fill([about('d', ''), about('e', '')]);
  bell().openItem('d');
  await settle();
  check('a notice about no customer takes nothing with it', unread() === 'e', unread());

  customer = 7;
  await fill(three());
  check('the customer chat on screen: its notices are read', unread() === 'c,d', unread());
  customer = 0;

  chat = 's1';
  await fill([about('m', '', 's1'), about('n', '', 's2')]);
  check('the chat on screen: its notice is read, others stay', unread() === 'n', unread());
  for (const [why, away, back] of [
    ['tab hidden', () => (document.hidden = true), () => (document.hidden = false)],
    ['owner left the desk', () => (here = false), () => (here = true)],
    ['another page is open', () => (chatDrawn = false), () => (chatDrawn = true)],
  ]) {
    away();
    await fill([about('m', '', 's1')]);
    bell().docPhien('s1');
    tick();
    await settle();
    check(why + ': the notice stays unread', unread() === 'm', unread());
    back();
    tick();
    await settle();
    check('... until the owner is back', unread() === '', unread());
  }

  const app = read('app.js');
  check(
    'a new notice always reaches the bell, whichever chat is open',
    /docPhien\(chatId\);\s*window\.NaotaInbox\.refresh\(\);/.test(app),
  );
  process.exit(bad ? 1 : 0);
})();
