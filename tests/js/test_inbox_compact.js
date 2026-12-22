/* Trang Chatbot bố cục gọn.
   Máy tính: chữ nhỏ hơn, một ô thả "ai lo" thay cho bốn chip bị xuống dòng, ba chế độ nằm ở đầu khung chat,
   panel Thông tin đóng tới khi được mở. Điện thoại: tab chỉ có icon, khung chat toàn màn hình, chế độ là một chip
   mở bảng từ dưới lên, ô soạn chỉ một hàng.

   Chạy:  node tests/js/test_inbox_compact.js

   inbox-v5.js chạy thật dưới node; conversations.js và inbox-compact.css được canh theo cấu trúc.
*/
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..', '..');
const src = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');
const V5SRC = src('dashboard/inbox-v5.js');
const CV = src('dashboard/conversations.js');
const CSS = src('dashboard/inbox-compact.css');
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
const ctx = { window: win, console, String, Object, Array, Number, JSON };
vm.createContext(ctx);
vm.runInContext(V5SRC, ctx);
const V = win.NaotaInboxV5;
const I = (n) => '[' + n + ']';
const fn = (head) => {
  const i = CV.indexOf(head);
  return i < 0 ? '' : CV.slice(i, CV.indexOf('\n\t}\n', i) + 4);
};

// ---- 1. the mode chip and its sheet (phones) ----
const chip = V.modeChipHtml({ mode: 'human' }, I);
check(
  "chip: the current mode's icon, short name and a chevron, saying what it does when tapped",
  /class="hthu-mchip m-human" aria-haspopup="dialog" aria-label="ib\.mchip_aria#ib\.m_human_s">\[hand\]<span>ib\.m_human_s<\/span>\[chevron-down\]/.test(
    chip,
  ),
);
check(
  'chip: an unknown mode counts as A.I. replies',
  /m-ai/.test(V.modeChipHtml({ mode: '?' }, I)),
);
const sheet = V.modeSheetHtml({ mode: 'draft' }, I);
check(
  'sheet: a modal dialog with its title, over a backdrop that closes it',
  /class="hthu-msheet-nen" data-close="1"/.test(sheet) &&
    /role="dialog" aria-modal="true" aria-labelledby="ibMsheetH"/.test(sheet) &&
    /<h3 id="ibMsheetH">ib\.msheet_h<\/h3>/.test(sheet),
);
check(
  'sheet: the three modes in order, each with a line on what it does, the current one checked',
  /data-m="ai"[\s\S]*data-m="draft"[\s\S]*data-m="human"/.test(sheet) &&
    ['ai', 'draft', 'human'].every((m) => sheet.indexOf('ib.m_' + m + '_d') > 0) &&
    /class="hthu-mso m-draft on" role="menuitemradio" aria-checked="true" data-m="draft"/.test(
      sheet,
    ) &&
    (sheet.match(/aria-checked="false"/g) || []).length === 2,
);
check(
  'sheet: ends with Customer info (a phone has no other Info button)',
  /class="hthu-mso-tin2">\[info\]<span>ib\.info_t<\/span>/.test(sheet),
);

// ---- 2. conversations.js: the list head ----
check(
  'the who button opens its menu; a choice closes it, saves, reloads and gives the focus back',
  /\.hthu-whobtn'\)\.onclick = function \(\) \{\s*setPop\(_wm \? '' : 'who'\);\s*\};/.test(CV) &&
    /_who = option\.dataset\.who \|\| '';\s*setPop\(''\);\s*onFilterChange\(\);\s*focusOpener\('\.hthu-whobtn'\);/.test(
      CV,
    ),
);
check(
  'one popover at a time; a click outside or Escape closes the who menu too',
  /_pick = name === 'pick';\s*_fm = name === 'fm';\s*_wm = name === 'who';/.test(CV) &&
    /target\.closest\('\.hthu-whobtn'\)/.test(CV) &&
    /var openerSel = _pick \? '\.hthu-picker' : _wm \? '\.hthu-whobtn' : '\.hthu-fbtn';/.test(CV),
);
check(
  "the menu is drawn on the owner's action only, never by the 5-second refresh",
  /whoMenu\.innerHTML = _wm \? view\.whoMenuHtml\(_who, _whoCounts, ic\) : '';/.test(
    fn('function paintPops() {'),
  ) && !/whoMenuHtml/.test(fn('async function load(')),
);
check(
  'the button follows the counts on every refresh, redrawn only when it changed',
  /var whoHtml = view\.whoButtonHtml\(_who, _whoCounts, ic\);\s*if \(whoBtn\.dataset\.sig !== whoHtml\)/.test(
    CV,
  ),
);
check(
  'the channel picker is one line; the names behind it are its tooltip',
  /pickBtn\.title = subtitle \? summary\.title \+ ': ' \+ subtitle : summary\.title;/.test(CV) &&
    !/'<small>' \+\s*esc\(subtitle\)/.test(CV),
);
check(
  'Filter sits inside the search box, with a spoken label',
  /<input class="hthoai-tim"[\s\S]{0,200}'<button type="button" class="hthu-fbtn"[^']*aria-label="' \+\s*esc\(window\.t\('ib\.f_aria'\)\)/.test(
    CV,
  ),
);

// ---- 3. rows ----
check(
  'rows keep the message count and the unread number',
  /'<span class="hthoai-dem" title="'/.test(CV) && /'<span class="hthoai-huy" title="'/.test(CV),
);
check(
  'rows: tags on a third line only when there are some; the nick in the tooltip, no line of its own',
  /\(tagChips \? '<span class="hthoai-muc-utags">' \+ tagChips \+ '<\/span>' : ''\)/.test(CV) &&
    /esc\(accountName \? accountName \+ ' · ' \+ sentence : sentence\)/.test(CV) &&
    !/hthu-tk/.test(CV),
);

// ---- 4. the chat head, the bar, the sheet ----
const vt = CV.slice(CV.indexOf('\tfunction drawThread() {'), CV.indexOf('\tfunction setSheet('));
check(
  'head: the name with its tags (three, then +N) and a Tag button that opens Info with the tag picker',
  /filters\.tagChips\(conv\.tags, 3\)/.test(vt) &&
    /class="hthu-htag-them2"/.test(vt) &&
    /var tagAddBtn = threadEl\.querySelector\('\.hthu-htag-them2'\);\s*if \(tagAddBtn\)\s*tagAddBtn\.onclick = function \(\) \{\s*_tagPop = true;\s*_tagEdit = 0;\s*_tagErr = '';\s*_infoTab = 'info';\s*setInfo\(true\);\s*\};/.test(
      vt,
    ),
);
check(
  "head: channel, nick, group and the chat's message count under the name",
  /window\.t\('sess\.msgs', \{ count: msgCount \}\)/.test(vt) &&
    /conv\.message_count \|\| listed\.message_count/.test(vt),
);
check(
  'head: the modes and the chip only when the A.I. may answer here; Info is an icon button with a spoken label',
  /\(hasThreeModes\s*\? '<span class="hthu-hmode"/.test(vt) &&
    /class="s-btn-ghost hthu-tin2-nut" aria-expanded="' \+\s*\(infoOpen\(\) && _infoTab !== 'agent'\) \+\s*'" aria-label="'/.test(
      vt,
    ),
);
check(
  "the head's tags follow every tag change made in Info",
  /function drawTagRow\(\) \{\s*paintHeadTags\(\);/.test(CV) &&
    /filters\.tagChips\(_conv\.tags, 3\)/.test(fn('function paintHeadTags() {')),
);
check(
  'sheet: the chip opens it; a mode goes through setWho, Customer info opens Info; Escape closes it',
  /modeChip\.onclick = function \(\) \{\s*setSheet\(true\);\s*\};/.test(vt) &&
    /if \(hit\.classList\.contains\('hthu-mso'\)\) setWho\(conv, hit\.dataset\.m\);/.test(vt) &&
    /else if \(hit\.classList\.contains\('hthu-mso-tin2'\)\) \{\s*_infoTab = 'info';\s*setInfo\(true\);\s*\}/.test(
      vt,
    ) &&
    /if \(_msheet\) \{\s*setSheet\(false\);\s*return;\s*\}/.test(CV),
);
check(
  'sheet: survives the 5-second redraw, drawn again from _msheet',
  /'<div class="hthu-msheet"' \+\s*\(_msheet && hasThreeModes \? '' : ' hidden'\)/.test(vt),
);
check(
  'closing the chat on a phone also closes Info and the sheet',
  /_infoN = false;\s*_msheet = false;/.test(fn('function closeThread() {')),
);

// ---- 5. messages and composer ----
const tin = fn('function renderMessage(msg) {');
check(
  "who and when go under the bubble; a private chat's customer is not named again",
  tin.indexOf('class="hthoai-bubble"') < tin.indexOf('class="ht-msg-h"') &&
    /if \(align === 'khach' && _conv && _conv\.chat_type !== 'group' && !commentThread\)\s*senderLabel = '';/.test(
      tin,
    ),
);
const comp = fn('function composeHtml(conv) {');
check(
  "composer: one card; the draft (or the 'A.I. is writing' box in its place) sits on top of the box inside it",
  /'<div class="hthu-cbox">' \+\s*\(aiWriting && view\s*\? view\.workingHtml\(aiWorkView\(\), ic\)\s*: draftObj && view\s*\? view\.draftHtml/.test(
    comp,
  ) && /has-draft/.test(comp),
);
check(
  'composer buttons keep a spoken label when a phone shows only their icons',
  /class="s-btn hthoai-gui hthu-hinh-nut" title="' \+\s*esc\(t\('ht\.gui'\)\) \+\s*'" aria-label="'/.test(
    comp,
  ) &&
    /'" aria-label="' \+\s*esc\(t\(_aiBusy === 'ask' \? 'ib\.ai_busy' : 'ib\.ai_reply'\)\)/.test(
      comp,
    ),
);
// Naota draft and Send show their icon only, on every screen size, the name on hover.
check(
  'composer: Naota draft and Send are icons only, named by their tooltip',
  !/<span>' \+\s*esc\(t\(["']ht\.gui["']\)\)/.test(comp) &&
    !/["']ib\.ai_busy["'] : ["']ib\.ai_reply["']\)\) \+\s*'<\/span>/.test(comp) &&
    /class="s-btn-ghost hthu-hoi hthu-hinh-nut"/.test(comp) &&
    /\.hthu-v5 \.hthu-cin \.hthu-hinh-nut \{ width: 38px; padding: 0;/.test(
      fs.readFileSync(path.join(ROOT, 'dashboard/inbox-compact.css'), 'utf8'),
    ),
);
check(
  'the box grows with what is typed',
  /input\.style\.height = 'auto';\s*input\.style\.height = input\.scrollHeight \+ 'px';/.test(CV),
);

// ---- 6. tabs ----
check(
  'tabs: the name is the tooltip and stays readable to screen readers when a phone shows the icon only',
  /' title="' \+\s*esc\(caption\) \+\s*'">' \+\s*ic\(LABELS\[tab\]\[1\]\) \+\s*' <span class="ht-tab-t">'/.test(
    CV,
  ) && /aria-current="page"/.test(CV),
);

// ---- 7. CSS ----
check(
  'index.html loads the compact sheet right after inbox-v5.css',
  HTML.indexOf('/static/inbox-compact.css') > HTML.indexOf('/static/inbox-v5.css') &&
    HTML.indexOf('/static/inbox-compact.css') - HTML.indexOf('/static/inbox-v5.css') < 80,
);
check(
  'computer: 14px lists, 15px messages',
  /\.hthu-v5 \{ font-size: 14px; \}/.test(CSS) && /\.hthu-v5 \.hthoai-bubble \{ font-size: 15px;/.test(CSS),
);
check(
  'messages and composer in a centred column',
  (CSS.match(/max\(16px, calc\(\(100% - 760px\) \/ 2\)\)/g) || []).length === 2,
);
check(
  "a narrow chat column swaps the modes for the chip, hides the Info button behind it and the head's tags",
  /@container \(max-width: 540px\) \{\s*\.hthu-hmode \{ display: none; \}\s*\.hthu-mchip \{ display: inline-flex; \}\s*\.hthoai-dau:has\(\.hthu-mchip\) \.hthu-tin2-nut \{ display: none; \}\s*\.hthu-htags \{ display: none; \}/.test(
    CSS,
  ),
);
check(
  'phones: no page title, icon-only tabs with the name kept for screen readers',
  /\.hthoai-trang \.hthoai-tde \{ display: none; \}/.test(CSS) &&
    /\.hthoai-trang \.ht-tab-t \{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect\(0 0 0 0\);/.test(
      CSS,
    ),
);
check(
  'phones: an open chat takes the whole page',
  /\.hthoai-trang:has\(\.hthoai-bao\.thread-on\) \.hthoai-tren \{ display: none; \}/.test(CSS) &&
    /\.cview\.cview-hoi-thoai:has\(\.hthoai-bao\.thread-on\) \.khungtrang-than \{ padding: 0; \}/.test(CSS),
);
// two rows on a phone, as in the main chat: the box alone on top, the round icons on the right below.
check(
  'phones: two-row composer (box on top, round icon buttons on the right below), 16px text in the box and the bubbles',
  /\.hthu-v5 \.hthu-cin \{ flex-wrap: wrap; align-items: center; \}/.test(CSS) &&
    /\.hthu-v5 \.hthu-cin textarea \{ flex-basis: 100%; font-size: 16px; \}/.test(CSS) &&
    /\.hthu-v5 \.hthu-cin \.hthu-mic \{ margin-left: auto; \}/.test(CSS) &&
    /\.hthu-v5 \.hthu-cin \.s-btn span, \.hthu-v5 \.hthu-cin \.s-btn-ghost span \{ display: none; \}/.test(
      CSS,
    ) &&
    /\.hthu-v5 \.hthoai-bubble \{ font-size: 16px; \}/.test(CSS),
);
const sizes = [...CSS.matchAll(/font-size:\s*(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]);
check(
  'no text under 11px',
  sizes.length > 20 && sizes.every((n) => n >= 11),
  sizes.filter((n) => n < 11).join(','),
);

// ---- 8. words ----
const keys = [
  'ib.wq_you',
  'ib.wq_ai',
  'ib.wq_owner',
  'ib.wq_all',
  'ib.wq_you_d',
  'ib.wq_ai_d',
  'ib.wq_owner_d',
  'ib.wq_all_d',
  'ib.f_aria',
  'ib.mchip_aria',
  'ib.msheet_h',
  'ib.m_ai_d',
  'ib.m_draft_d',
  'ib.m_human_d',
  'ib.cin_ph_as',
  'ib.cin_ph_as_ai',
];
check(
  'every new key is in vi and en, under 100 characters',
  keys.every((k) => VI[k] && EN[k] && VI[k].length <= 100 && EN[k].length <= 100),
  keys.filter((k) => !VI[k] || !EN[k]).join(','),
);
check(
  'Vietnamese writes A.I. with dots, English plain AI',
  keys.every((k) => !/(^|[^.A-Za-z])AI([^.A-Za-z]|$)/.test(VI[k]) && EN[k].indexOf('A.I.') < 0),
);
check(
  'the composer button says what it does: Naota drafts, it does not send (owner 2026-11-19)',
  VI['ib.ai_reply'] === 'Naota soạn' && EN['ib.ai_reply'] === 'Naota draft',
);
check(
  'keys nothing uses any more are gone',
  ['ib.who_all', 'ht.gui_ten_ban', 'ib.f_btn'].every((k) => !(k in VI) && !(k in EN)),
);
const dashes = [String.fromCharCode(0x2014), String.fromCharCode(0x2013)];
check(
  'no em or en dash in the new sheet, this test or the new strings',
  ![CSS, fs.readFileSync(__filename, 'utf8'), ...keys.map((k) => VI[k] + EN[k])].some((t) =>
    dashes.some((d) => t.indexOf(d) >= 0),
  ),
);

if (fails.length) {
  console.log('FAIL - test_inbox_compact: ' + fails.length + ' loi: ' + fails.join('; '));
  process.exit(1);
}
console.log('OK - test_inbox_compact: tat ca pass');
