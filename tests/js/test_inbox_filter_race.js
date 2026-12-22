// The Inbox list (dashboard/conversations.js) shows the customers of the filter on screen. Answers come back in any
// order: one for the filter chosen before, or a further page of it, must not end up under the new filter.
//
//     node tests/js/test_inbox_filter_race.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const src = fs.readFileSync(path.join(__dirname, '../../dashboard/conversations.js'), 'utf8');
const take = (name) => {
  const m = new RegExp('\\n\\t(async )?function ' + name + '\\(').exec(src);
  return src.slice(m.index + 1, src.indexOf('\n\t}\n', m.index) + 4);
};
const settle = async () => {
  for (let i = 0; i < 8; i++) await new Promise((resolve) => setImmediate(resolve));
};

const asked = [];
const listEl = { scrollTop: 0, innerHTML: '' };
const page = {
  filter: 'all',
  LIST_PAGE: 2,
  MAX_TICK_ROWS: 200,
  _listPages: 1,
  _listLoading: false,
  _listHasMore: false,
  _listSig: '',
  _items: [],
  _gone: {},
  _channels: [1],
  _q: '',
  _stats: {},
  _facets: null,
  _botList: [],
  _whoCounts: null,
  _tags: [],
  _host: { querySelector: (sel) => (sel === '.ht-list' ? listEl : null) },
  window: { t: (k) => k, NaotaConvFilters: { query: () => '&who=' + page.filter } },
  filterState: () => ({}),
  brainParam: () => '',
  api: (url) => new Promise((done, fail) => asked.push({ url, done, fail })),
  drawPhoneHint() {},
  looksLikePhone: () => false,
  paintHead() {},
  drawList() {},
  drawTabs() {},
  esc: (x) => x,
  encodeURIComponent,
  JSON,
  Math,
};
vm.createContext(page);
for (const name of ['listUrl', 'load', 'loadMore']) vm.runInContext(take(name), page);
const shown = () => page._items.map((c) => c.id).join();
const rows = (...ids) => ({ items: ids.map((id) => ({ id })) });

(async () => {
  page.load(false);
  page.filter = 'you';
  page.load(false);
  asked[1].done(rows(21));
  await settle();
  asked[0].done(rows(11, 12));
  await settle();
  check('a slow answer for the earlier filter does not replace the list', shown() === '21');

  page.load(false);
  page.filter = 'ai';
  page.load(false);
  asked[3].done(rows(31, 32));
  await settle();
  asked[2].fail(new Error('net'));
  await settle();
  check('nor does its failure', shown() === '31,32' && !/loi_tai/.test(listEl.innerHTML));

  page.loadMore();
  page.filter = 'all';
  page.load(false);
  asked[5].done(rows(11, 12));
  await settle();
  asked[4].done(rows(33, 34));
  await settle();
  check('a further page of the earlier filter is not added under the new one', shown() === '11,12');
  page.loadMore();
  asked[6].done(rows(13));
  await settle();
  check('and the new list still loads its own next page', shown() === '11,12,13');

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
