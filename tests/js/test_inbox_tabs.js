/* Chatbot v5 Channels tab and the four tabs of the page (chatbot-v5-spec sections 2, 7, 9).
   The Stats tab has its own files: test_shop_stats.js and test_shop_stats_wiring.js.

       node tests/js/test_inbox_tabs.js

   inbox-channels.js `jobs` runs for real under node; the wiring in conversations.js, the
   channel actions and the CSS are guarded by their structure.
*/
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..', '..');
const src = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');
const CV = src('dashboard/conversations.js');
const KN = src('dashboard/inbox-channels.js');
const CSS = src('dashboard/inbox-v5.css');
const HTML = src('dashboard/index.html');
const VI = JSON.parse(src('dashboard/i18n/vi.json'));
const EN = JSON.parse(src('dashboard/i18n/en.json'));

const fails = [];
const check = (name, cond, extra) => {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (!cond && extra ? '  [' + extra + ']' : ''));
  if (!cond) fails.push(name);
};

const win = {
  t: (k, v) =>
    k +
    (v
      ? '#' +
        Object.keys(v)
          .map((x) => v[x])
          .join(',')
      : ''),
};
const ctx = {
  window: win,
  document: {},
  console,
  String,
  Object,
  Array,
  Number,
  JSON,
  Math,
  isNaN,
};
vm.createContext(ctx);
vm.runInContext(KN, ctx);
const K = win.NaotaInboxChannels;

// ---- 2. Channels ----
check(
  'Channels badge counts the nicks and Pages that need something',
  K.jobs([
    { loi: 'x', bot_id: 'b' },
    { bot_id: '' },
    { bot_id: '', no_bot: true },
    { bot_id: 'b' },
  ]) === 2 && K.jobs(null) === 0,
);
check(
  "one dropdown for the bot on duty, with 'No A.I. needed'; Cancel and Save only after a change",
  /var NO_AI = '__none';/.test(KN) &&
    /\(changed \? saveControls\(\) : ''\)/.test(KN) &&
    /kenh-unsaved/.test(KN) &&
    /kn-cancel/.test(KN) &&
    /kn-save/.test(KN),
);
check(
  'a bot from another brain stays selectable, so Save never moves it silently',
  /if \(chosen && chosen !== NO_AI && !listed && account\)/.test(KN),
);
const DUTY = KN.slice(KN.indexOf('async function assignBot('), KN.indexOf('function reloadAfterSave()'));
check(
  "Save posts the bot to the account, and the 'No bot needed' mark when there is no bot",
  /'\/channels\/accounts\/' \+ encodeURIComponent\(account\.id\) \+ '\/bot'/.test(DUTY) &&
    /'\/channels\/no-bot'/.test(DUTY) &&
    /var declined = val === NO_AI;/.test(DUTY) &&
    /on: declined \? '1' : '0'/.test(DUTY),
);
check(
  'Save has Undo back to the bot before, and says when the old bot was switched off',
  /ib\.kn_saved_off/.test(KN) && /assignBot\(account, before\)\.then\(reloadAfterSave\)/.test(KN),
);
check(
  'per-chat switch: role=switch with its state, dimmed without a bot, POST /ai, Undo',
  /role="switch" aria-checked="\$\{on\}"/.test(KN) &&
    /\$\{account\.bot_id \? '' : ' aria-disabled="true"'\}/.test(KN) &&
    /'\/conversations\/' \+ id \+ '\/ai'/.test(KN) &&
    /postAi\(id, !on\)/.test(KN),
);
check(
  'Allow appears when someone called the A.I. in a chat not allowed',
  /chat\.ai_pending && !on && account\.bot_id/.test(KN),
);
check(
  "'Put an A.I. on several' ticks the places without a bot, one request each, says how many worked",
  /\$\{account\.bot_id \? '' : ' checked'\}/.test(KN) &&
    /for \(var id of ids\) \{\s*var account = members\.find[\s\S]{0,40}\s*var result = await assignBot\(account, botId\)/.test(KN) &&
    /ib\.kn_bulk_done/.test(KN) &&
    /ib\.kn_bulk_some/.test(KN),
);
check(
  'the account card (record, import, edit, delete) is the same one, from conversations.js',
  /ctx\.accountCard\(account\)/.test(KN) &&
    /accountCard: function \(account\) \{\s*return accountCard\(account\);\s*\}/.test(CV),
);
//: the card took the top of the pane; it now opens from an Info button in a popup.
const PANE = KN.slice(KN.indexOf('function drawPane('), KN.indexOf('function chatRows('));
const INFO = KN.slice(KN.indexOf('function showModal('), KN.indexOf('function openBulk('));
check(
  'the pane no longer draws the account card; an Info button does, with a red dot when the account has an error',
  !/accountCard/.test(PANE) &&
    !/kenh-the3/.test(PANE) &&
    /class="s-btn-ghost kn-info" aria-haspopup="dialog"/.test(PANE) &&
    /account\.loi \? '<span class="kenh-tin2-xau"/.test(PANE) &&
    /ib\.kn_info'/.test(PANE),
);
check(
  'the Info popup: the same card, Bot settings when there is a bot, closes on X, Escape, outside, or a card button',
  /ctx\.accountCard\(account\)/.test(INFO) &&
    /role="dialog" aria-modal="true"/.test(INFO) &&
    /account\.bot_id\s*\? `<div class="hthoai-phieu-lam"><button type="button" class="s-btn-ghost kenh-botset">/.test(
      INFO,
    ) &&
    /e\.key === 'Escape'/.test(INFO) &&
    /e\.target === overlay/.test(INFO) &&
    /\.hthoai-tk-lam button'\);\s*if \(cardAction\) setTimeout\(popup\.dismiss, 0\)/.test(INFO) &&
    /ctx\.openBot\(account\.bot_id\)/.test(INFO),
);
check(
  'no hint lines above the chat list; with no bot the switch is dimmed and says to pick one when pressed',
  !/hthu-nhac/.test(PANE) &&
    !('ib.kn_hint' in VI) &&
    !('ib.kn_hint_nobot' in VI) &&
    !('ib.kn_hint_nobot' in EN) &&
    /\$\{account\.bot_id \? '' : ' aria-disabled="true"'\}/.test(KN) &&
    /if \(account && !account\.bot_id\) \{\s*ctx\.toast\(tr\('ib\.kn_need_bot'/.test(KN) &&
    /\.ib-tg\[aria-disabled="true"\]/.test(CSS) &&
    !!VI['ib.kn_need_bot'] &&
    !!EN['ib.kn_need_bot'],
);
check(
  "a nick's groups and people come 20 a page, Previous / Next with 'from-to of n', search asks the server",
  /var PAGE = 20/.test(KN) &&
    /'&offset=' \+\s*wanted \* PAGE/.test(KN) &&
    /if \(reply\.total != null\) view\.total = reply\.total/.test(KN) &&
    /ib\.kn_range/.test(KN) &&
    /\(query \? '&q=' \+ encodeURIComponent\(query\) : ''\)/.test(KN) &&
    /setTimeout\(\(\) => fetchChats\(view\.picked, 0\), 300\)/.test(KN) &&
    !/limit=200/.test(KN),
);
check(
  'the channel list has its own search: name, channel or bot, without Vietnamese marks, only the sections redraw',
  /class="kenh-tq"/.test(KN) &&
    /\[account\.label, ctx\.channelName\(account\.channel\), account\.bot_name\]/.test(KN) &&
    /normalize\('NFD'\)/.test(KN) &&
    /sections\.innerHTML = channelSectionsHtml\(accounts\(\)\)/.test(KN) &&
    /ib\.kn_tree_none/.test(KN),
);
check(
  'desktop: the channel list stays in view while the right side scrolls, and scrolls on its own when taller',
  /@media \(min-width: 901px\) \{\s*\.kenh-tree \{ position: sticky; top: 0; max-height: calc\(100vh - 150px\); overflow-y: auto;/.test(
    CSS,
  ) && /\.kenh-tree > \* \{ flex-shrink: 0; \}/.test(CSS),
);
check(
  'phones: the list, then the picked nick or Page with a back button',
  /kenh-luoi\.det \.kenh-tree, \.kenh-luoi:not\(\.det\) \.kenh-o2 \{ display: none; \}/.test(CSS) &&
    /view\.detail = true;\s*paint\(\)/.test(KN),
);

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
  /if \(_tab === 'kenh'\) return renderSub\(pane, window\.NaotaInboxChannels/.test(CV) &&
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
  ['inbox-channels.js', 'shop-stats.js', 'shop-stats-tab.js'].every(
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
[KN, CV].forEach((t) =>
  [...t.matchAll(/["'](ib\.(?:kn|tab)_[a-z0-9_]+)["']/g)].forEach((m) => used.add(m[1])),
);
const miss = [...used].filter((k) => !VI[k] || !EN[k]);
check(
  `every ib.kn_*, ib.tab_* key used (${used.size}) is in vi and en`,
  used.size >= 40 && !miss.length,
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
  ![KN, fs.readFileSync(__filename, 'utf8'), ...[...used].map((k) => VI[k] + EN[k])].some((t) =>
    dashes.some((d) => t.indexOf(d) >= 0),
  ),
);

if (fails.length) {
  console.log('\nĐỎ: ' + fails.length + ': ' + fails.join(' | '));
  process.exit(1);
}
console.log('\nOK - test_inbox_tabs: tất cả pass');
