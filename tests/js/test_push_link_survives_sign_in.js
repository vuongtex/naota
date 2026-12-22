// A tap on a push opens /?mo_phien=<chat> or /?mo_thu=<notice>. When the sign-in has expired the page first asks for
// the password and then reloads: the link has to be still there after that, or the owner lands on the home page with
// no idea what the phone wanted to show. Also: an error answer from the server never empties the bell.
//
//     node tests/js/test_push_link_survives_sign_in.js
const fs = require('fs');
const path = require('path');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const src = fs.readFileSync(path.join(__dirname, '../../dashboard/notifications.js'), 'utf8');
const settle = async () => {
  for (let i = 0; i < 12; i++) await new Promise((resolve) => setImmediate(resolve));
};

// One page load. `server.inbox` is the [status, body] that GET /inbox answers.
function openPage(search, server) {
  const page = { url: '/' + search, opened: [], timers: [] };
  const elements = {};
  const element = (id) =>
    (elements[id] = elements[id] || {
      hidden: id === 'thongbaoKhung',
      dataset: {},
      classList: { toggle() {} },
      addEventListener() {},
      setAttribute() {},
      textContent: '',
    });
  const window = {
    t: (k) => k,
    addEventListener() {},
    dispatchEvent() {},
    NaotaSessions: { open: (sid) => page.opened.push(sid), brain: () => 'brain' },
  };
  const document = { readyState: 'complete', hidden: false, getElementById: element, addEventListener() {} };
  const answer = ([status, body]) => ({ ok: status < 400, status, json: async () => body });
  const fetch = async (url) => answer(url.startsWith('/inbox?') ? server.inbox : [200, { items: [], read: [], unread: 0 }]);
  const history = { replaceState: (a, b, to) => (page.url = to) };
  const store = {};
  const localStorage = { getItem: (k) => store[k] || null, setItem: (k, v) => (store[k] = v) };
  new Function(
    'window',
    'document',
    'location',
    'history',
    'localStorage',
    'fetch',
    'setTimeout',
    'CustomEvent',
    'Alpine',
    src,
  )(
    window,
    document,
    { search, pathname: '/', origin: 'http://x' },
    history,
    localStorage,
    fetch,
    (fn) => page.timers.push(fn),
    class {},
    undefined,
  );
  page.badge = element('thongbaoHuy');
  page.inbox = window.NaotaInbox;
  page.wait = async () => {
    await settle();
    page.timers.splice(0).forEach((fn) => fn());
    await settle();
  };
  return page;
}
const notice = { id: 5, title: 'Job done', session_id: 'chat-9', ts: 1, read: false };

(async () => {
  for (const search of ['?mo_phien=chat-9', '?mo_thu=5']) {
    const signedOut = openPage(search, { inbox: [401, { error: 'login' }] });
    await signedOut.wait();
    check(search + ' while signed out: the link stays in the address', signedOut.url === '/' + search);
    check('and nothing is opened behind the sign-in screen', signedOut.opened.length === 0);

    const signedIn = openPage(search, { inbox: [200, { items: [notice], unread: 1 }] });
    await signedIn.wait();
    check('after signing in the chat opens', signedIn.opened.join() === 'chat-9');
    check('and a later reload does not open it again', signedIn.url === '/');
  }

  const server = { inbox: [200, { items: [notice], unread: 1 }] };
  const page = openPage('', server);
  await page.wait();
  check('one unread notice on the bell', page.badge.textContent === '1' && page.inbox.items().length === 1);
  server.inbox = [500, { detail: 'Internal Server Error' }];
  page.inbox.refresh();
  await settle();
  check(
    'an error from the server keeps the notices and the count on screen',
    page.badge.textContent === '1' && page.inbox.items().length === 1,
  );

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
