/* History column: pinning, Projects and icons.

       node tests/js/test_hoi_thoai_nhom_ui.js

   Three things are guarded here, all of the kind that only shows up when someone clicks:

   1. NEW BUTTONS MUST NOT OPEN THE WRONG CHAT. The whole .cside-item row has an onclick that
      opens the conversation, and the buttons sit inside it. That is the bug seen before
      (clicking Delete opened the chat) which test_chat_side_actions.js watches: the new buttons
      have to stop the click from bubbling, or pressing Pin jumps to another conversation.

   2. THE OLD HANDLER KEEPS ITS SIGNATURE. test_chat_side_actions.js cuts the item.onclick block
      out of the source and runs it with exactly five names (e, s, delSession, renSession,
      openSession). Any new function name inside that block makes that test throw a
      ReferenceError, so new buttons get their own handlers and this file checks that.

   3. "A NEW CHAT LANDS IN THE OPEN PROJECT" has to hook in where app.js mints the id. One beat
      later and the first message is already sent while the chat still has no project. */
const fs = require('fs');
const path = require('path');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (name) => fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
const SESS = readDashboard('sessions-ui.js');
const APP = readDashboard('app.js');
const CSS = readDashboard('style.css');
const ICONS = readDashboard('icons.js');
// Interface wording now lives in the i18n dictionary rather than as literals in the .js files,
// so sentences are looked up here.
const VI = JSON.parse(readDashboard(path.join('i18n', 'vi.json')));

const has = (text, needle) => text.indexOf(needle) !== -1;
const viText = (key) => VI[key] || '';

const failures = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failures.push(label);
}
// Each row is one check: [label, predicate].
function runRows(rows) {
  for (const [label, predicate] of rows) check(label, predicate());
}

// ---- 1. Project bar and its buttons --------------------------------------------------
runRows([
  ['cột trái có thanh Project', () => has(SESS, 'class="cside-proj"')],
  ['gọi API danh sách project', () => /fetch\("\/projects\?brain=/.test(SESS)],
  ['tạo project qua POST /projects', () => has(SESS, 'post("/projects"')],
  [
    'xoá project qua endpoint riêng',
    () => has(SESS, '"/delete"') || /projects\/.*\/delete/.test(SESS),
  ],
  ['lọc danh sách theo project', () => has(SESS, '"&project=" + encodeURIComponent(p)')],
  ['CSS có thanh project', () => /\.cside-proj \{/.test(CSS)],
  ['CSS có popover menu', () => /\.cs-menu \{/.test(CSS)],
  ['CSS có bộ chọn icon', () => /\.cs-ico-grid \{/.test(CSS)],
]);

// The icon picker uses the vendored Lucide set, never emoji: Lucide icons follow the light or
// dark theme and render identically everywhere, while emoji differ per operating system and
// carry fixed colours. The rest of the dashboard dropped emoji for that reason (test_icons.py).
// An unknown name (the icon set changed between versions, or the DB was edited by hand) passed
// straight to ic() would draw a question mark and log a console warning on every render.
// The project label is now HTML (the icon is an <svg>), so the TEXT part escapes itself: the
// name is typed by the user, and wrapping the whole thing in esc() would print raw <svg> code.
runRows([
  [
    'CANARY: bộ chọn icon lấy tên từ tầng icon chung, không tự nuôi bảng riêng',
    () => /window\.Icons && window\.Icons\.names && window\.Icons\.names\(\)/.test(SESS),
  ],
  [
    'tầng icon có phơi danh sách tên ra',
    () => /names: function \(\) \{ return Object\.keys\(RAW\)\.sort\(\); \}/.test(ICONS),
  ],
  [
    'vẽ icon đã chọn bằng ic(), không phải đổ chữ ra',
    () => /return ic\(n, \{ title: n \}\);/.test(SESS),
  ],
  [
    'tên icon lạ thì bỏ qua chứ không vẽ dấu hỏi',
    () => /if \(!\(window\.Icons && window\.Icons\.has\(n\)\)\) return "";/.test(SESS),
  ],
  ['lưới icon có ô lọc theo tên', () => has(SESS, 'class="cs-ico-in"')],
  ['có nút gỡ icon', () => has(SESS, 'class="cs-ico-clear"')],
  ['CANARY: không còn bảng emoji trong nguồn', () => !has(SESS, 'var EMOJI')],
  [
    'nhãn project trả HTML và tự escape phần chữ',
    () =>
      /function projLabelHtml\(\)/.test(SESS) &&
      /return projIcon\(p\) \+ " " \+ esc\(p\.name\);/.test(SESS),
  ],
]);

// The open project is a per-device position, so it is kept in localStorage, not on the server.
// Each history column (the Chat page and every assistant's) keeps its own pick; the Chat page
// keeps its original key.
const projectKeyByChannel =
  /function projKeyFor\(channel\) \{ return PROJ_KEY \+ "\." \+ brain\(\) \+ \(channel \? "\|" \+ channel : ""\); \}/;
check(
  'project đang mở nhớ ở localStorage theo brain',
  has(SESS, 'PROJ_KEY') &&
    projectKeyByChannel.test(SESS) &&
    /function projKey\(\) \{ return projKeyFor\(kenhLoc\); \}/.test(SESS),
);

// ---- 2. Deleting a project must SAY the chats survive --------------------------------
// This is a UX promise, not just wording: nobody clicks if they fear losing their chats, and
// worse, someone who clicks may believe they did. Both halves are checked: the UI calls the
// key AND the key carries the reassurance. Checking only the key lets the sentence flip
// meaning; checking only the dictionary lets the line vanish from the UI.
check(
  'CANARY: hộp xác nhận xoá project nói rõ hội thoại KHÔNG bị xoá',
  has(SESS, 'window.t("sess.proj_del_n"') && /KHÔNG bị xoá/.test(viText('sess.proj_del_n')),
);

// ---- 3. Pin and move-to-project live in the row's "..." menu --------------------------
// "Move to project" appears in every column that has projects: the Chat page and an
// assistant's history (one assistant works across projects). Workflow history still lacks it
// (projectsOn).
runRows([
  [
    'menu của hàng có ghim / bỏ ghim',
    () =>
      has(
        SESS,
        'smItem("pin", s.pinned ? "pin-off" : "pin", s.pinned ? "proj.pin_off" : "sess.pin_top")',
      ),
  ],
  [
    'CANARY: Chuyển vào project chỉ vắng ở cột không có project, chứ không bị gỡ hẳn',
    () =>
      has(
        SESS,
        'if (projectsOn()) h2 += smItem("proj", "folder", "sess.move_to", { more: true });',
      ),
  ],
  [
    'chọn project trong menu đi đúng đường moveTo',
    () =>
      has(
        SESS,
        'if (act.indexOf("move:") === 0) { dongMenuDong(false); return moveTo(s, act.slice(5)); }',
      ),
  ],
]);

// ---- 4. No new branches inside item.onclick -------------------------------------------
// test_chat_side_actions.js runs this exact block with five parameters; a stray name breaks it.
const onclickBlock = SESS.match(/item\.onclick = function \(e\) \{\n([\s\S]*?)\n      \};/);
check('vẫn tìm được khối item.onclick (test kia dựa vào nó)', !!onclickBlock);
if (onclickBlock) {
  const body = onclickBlock[1];
  for (const forbidden of ['togglePin', 'moveMenu', 'post(', 'openMenu']) {
    check(
      `item.onclick KHÔNG gọi ${forbidden} (test_chat_side_actions bóc khối này ra chạy riêng)`,
      !has(body, forbidden),
    );
  }
  check('item.onclick chỉ dò nút ...', has(body, 'closest(".ci-more")'));
}

// ---- 5. Pinned items: their own group on top, sorted first by the server ---------------
// Two halves again, since the group label lives in the dictionary.
check(
  'mục đã ghim gom thành nhóm riêng',
  has(SESS, 'window.t("sess.grp_pinned")') && /ghim/i.test(viText('sess.grp_pinned')),
);
// Icons for SORTING belong to Projects, not to single chats: every row in the list is a chat,
// so a per-row icon classifies nothing and only adds a button to an already crowded row. This
// was settled after the first version did the opposite.
runRows([
  ['CANARY: KHÔNG có nút đổi icon trên từng hội thoại', () => !has(SESS, 'class="emo"')],
  ['CANARY: hàng hội thoại không vẽ icon riêng', () => !has(SESS, 'class="ci-icon"')],
  [
    'CANARY: không còn gọi endpoint icon của hội thoại',
    () => !has(SESS, '/icon"') && !has(SESS, '/sessions/" + encodeURIComponent(s.id) + "/icon'),
  ],
]);

// Two tabs that differ only by text have to be READ to know where you are.
runRows([
  ['tab Hội thoại có icon', () => /data-tab="chat"[^>]*>' \+ ic\("message-circle"\)/.test(SESS)],
  ['tab Thư mục có icon', () => /data-tab="files"[^>]*>' \+ ic\("folder-tree"\)/.test(SESS)],
  ['CSS xếp icon cạnh chữ trong tab', () => /\.cside-tab \{[^}]*display: inline-flex/.test(CSS)],
]);

// Projects are where icons really sort things, so every row gets one; without a chosen icon it
// borrows the folder icon, so the eye can scan the icon column and users see it can change.
// The four hover icons moved into a "..." action box, so this is now a row with a TEXT label
// rather than a bare icon `title:`. The ability itself is what is guarded: the label half is
// key plus dictionary text, the "opens the picker" half is still code.
// Pinning changes the ORDER of the list while the cache keeps the old one, so the cache must
// be dropped and reloaded, otherwise pressing Pin looks like nothing happened.
// Same reason, newer trap: both mount points (the Chat page's history and a teammate's
// history) share ONE cache variable, so a key without the channel flashes the whole brain's
// chat list for a beat on the teammate page.
runRows([
  [
    'project chưa đặt icon vẫn có icon mặc định',
    () =>
      /function projIcon\(p\) \{ return iconHtml\(\(p \|\| \{\}\)\.icon\) \|\| ic\("folder"\); \}/.test(
        SESS,
      ),
  ],
  ['hàng project trong menu dùng icon mặc định', () => /icon: p\.icon \|\| "folder"/.test(SESS)],
  [
    'vẫn đổi được icon của project',
    () =>
      /label: window\.t\("sess\.proj_icon"\), icon: "palette"/.test(SESS) &&
      /Đổi icon/.test(viText('sess.proj_icon')) &&
      /pickIcon\(anchor, p\.icon \|\| ""/.test(SESS),
  ],
  [
    'CANARY: ghim xong thì bỏ cache danh sách (nếu không thứ tự cũ còn nguyên trên màn hình)',
    () => /async function togglePin[\s\S]{0,320}cached = null;/.test(SESS),
  ],
  [
    'cache phân biệt theo cả bộ lọc project, không chỉ brain',
    () => /cached\.project === listProject\(\)/.test(SESS) && /p = listProject\(\)/.test(SESS),
  ],
  ['cache phân biệt theo cả KÊNH đang lọc', () => /cached\.kenh === kenhLoc/.test(SESS)],
]);

// ---- 6. A new chat lands in the open project -----------------------------------------
// The claim must fire right where the id is minted: that is the only place that knows "this
// id was just born". Since 2026-11-15 the first message waits for the claim, so the project's
// GitHub repos and instructions reach the very first turn (the server reads the chat's project
// when the turn starts, see main._seed_chat_repos).
const firstSendWaits =
  /_pinWait = Promise\.all\(\[_before\.catch\(\(\) => \{\}\), _projClaim\.catch\(\(\) => \{\}\)\]\)/;
runRows([
  ['sessions-ui phơi cầu nối NaotaProjects', () => has(SESS, 'window.NaotaProjects = {')],
  [
    'claim gửi kèm brain (để server tạo được hàng chưa tồn tại)',
    () => /claim: function \(sid\)[\s\S]{0,320}brain: brain\(\)/.test(SESS),
  ],
  [
    "không claim khi đang xem 'Tất cả' hay 'Chưa xếp nhóm'",
    () => /if \(!sid \|\| !p \|\| p === "none"\) return;/.test(SESS),
  ],
  [
    'CANARY: app.js gọi claim ngay khi mint id hội thoại mới',
    () =>
      /savedSessionId = newSid\(\);[\s\S]{0,400}NaotaProjects\.claim\(savedSessionId\)/.test(APP),
  ],
  [
    'claim bọc try/catch (thiếu module không được làm hỏng đường gửi tin)',
    () =>
      /try \{ if \(window\.NaotaProjects\) (_projClaim = )?window\.NaotaProjects\.claim/.test(APP),
  ],
  [
    'claim trả về lời gọi để tin đầu tiên chờ nó',
    () => /claim: function \(sid\)[\s\S]{0,200}return post\(/.test(SESS),
  ],
  ['tin đầu tiên chờ claim cùng lúc với ghim thư mục và repo', () => firstSendWaits.test(APP)],
]);

// ---- 7. Switching brain brings its projects along -------------------------------------
check(
  'đổi brain thì nạp lại danh sách project',
  /if \(b !== lastBrain\) \{[\s\S]{0,400}loadProjects\(\);/.test(SESS),
);

if (failures.length) {
  console.log(
    '\nFAIL - test_hoi_thoai_nhom_ui: ' + failures.length + ' lỗi: ' + failures.join(', '),
  );
  process.exit(1);
}
console.log('\nOK - test_hoi_thoai_nhom_ui: tất cả pass');
