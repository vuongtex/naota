/* The four tabs of the Chatbot page (chatbot-v5-spec sections 2, 7, 9).
   The Stats tab has its own files: test_shop_stats.js and test_shop_stats_wiring.js.
   So has the Channels tab: test_channel_desk.js and test_channel_desk_wiring.js.

       node tests/js/test_inbox_tabs.js

   The wiring in conversations.js and the CSS are guarded by their structure.
*/
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..', '..');
const src = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');
const CV = src('dashboard/conversations.js');
const CSS = src('dashboard/inbox-v5.css');
const HTML = src('dashboard/index.html');
const VI = JSON.parse(src('dashboard/i18n/vi.json'));
const EN = JSON.parse(src('dashboard/i18n/en.json'));

const fails = [];
const check = (name, cond, extra) => {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (!cond && extra ? '  [' + extra + ']' : ''));
  if (!cond) fails.push(name);
};

// ---- 3. wiring ----
check(
  "four tabs in the owner's order: Conversations, Bot, Channels, Stats",
  /var TABS = \['inbox', 'bot', 'kenh', 'thongke'\];/.test(CV) &&
    /var LEGACY_TABS = \{ chatbot: 'bot' \};/.test(CV),
);
check(
  'each tab has an icon and a word',
  /kenh: \['ib\.tab_kenh', 'plug'\]/.test(CV) &&
    /thongke: \['ib\.tab_stats', 'chart-column'\]/.test(CV),
);
check(
  'the Channels and Stats tabs draw from one context (no second copy of the channel logic)',
  /if \(_tab === 'kenh'\) return openChannelDesk\(pane\);/.test(CV) &&
    /window\.NaotaChannelDeskHost\.open\(pane, subPageContext\(\)\)/.test(CV) &&
    /if \(_tab === 'thongke'\) return renderSub\(pane, window\.NaotaShopStatsTab/.test(CV) &&
    ['accounts:', 'reloadAccounts:', 'openChat:', 'openBot:', 'goWho:', 'addAccount:'].every(
      (k) => CV.indexOf(k) > 0,
    ),
);
check(
  "the Bot tab no longer carries the 'channels without a bot' block (it is the Channels tab now)",
  !/hthoai-kenh-sec|function renderKenhSec|function dsKenhRanh/.test(CV),
);
check(
  "'Open chat' puts filters aside and opens that chat on the Conversations tab",
  /openChat: function \(convId\) \{\s*_pendingOpen = \{\};\s*_chon = convId;/.test(CV) &&
    /if \(_chon\) pane\.querySelector\('\.hthoai-bao'\)\.classList\.add\('thread-on'\)/.test(CV),
);
check(
  'index.html loads both tabs before conversations.js',
  ['channel-desk.js', 'channel-desk-host.js', 'shop-stats.js', 'shop-stats-tab.js'].every(
    (f) =>
      HTML.indexOf('/static/' + f) > 0 &&
      HTML.indexOf('/static/' + f) < HTML.indexOf('/static/conversations.js'),
  ),
);
check(
  'phones: the four tabs share the width, icon above the word',
  /\.hthoai-trang \.ht-tabs \{ display: grid; grid-template-columns: repeat\(4, 1fr\)/.test(CSS) &&
    /\.hthoai-trang \.hthoai-the2 \{ display: flex; flex-direction: column;/.test(CSS),
);
const sizes = [...CSS.matchAll(/font-size:\s*(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]);
check(
  'CSS: no text under 16px',
  sizes.every((n) => n >= 16),
  sizes.filter((n) => n < 16).join(','),
);

// ---- 4. words ----
const used = new Set();
[...CV.matchAll(/["'](ib\.(?:kn|tab)_[a-z0-9_]+)["']/g)].forEach((m) => used.add(m[1]));
const miss = [...used].filter((k) => !VI[k] || !EN[k]);
check(
  `every ib.kn_*, ib.tab_* key used (${used.size}) is in vi and en`,
  used.size >= 4 && !miss.length,
  miss.join(','),
);
check(
  'Vietnamese writes A.I. with dots, English plain AI',
  [...used].every(
    (k) => !/(^|[^.A-Za-z])AI([^.A-Za-z]|$)/.test(VI[k]) && EN[k].indexOf('A.I.') < 0,
  ),
);
check(
  'every new sentence under 100 characters (longer ones go behind (i))',
  [...used].every((k) => VI[k].length <= 100 && EN[k].length <= 100),
  [...used].filter((k) => VI[k].length > 100 || EN[k].length > 100).join(','),
);
const dashes = [String.fromCharCode(0x2014), String.fromCharCode(0x2013)];
check(
  'no em or en dash in the new files or strings',
  ![fs.readFileSync(__filename, 'utf8'), ...[...used].map((k) => VI[k] + EN[k])].some((t) =>
    dashes.some((d) => t.indexOf(d) >= 0),
  ),
);

if (fails.length) {
  console.log('\nĐỎ: ' + fails.length + ': ' + fails.join(' | '));
  process.exit(1);
}
console.log('\nOK - test_inbox_tabs: tất cả pass');
