/* The title of the open conversation is shown beside the collapse ("Shrink") button.

       node tests/js/test_chat_title_0251.js

   The real renderTitle body is lifted out of sessions-ui.js and run against a stub DOM, so
   this tests what the function does rather than only that some text is present. */
const fs = require('fs');
const path = require('path');

const readDashboard = (name) =>
  fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', name), 'utf8');
const sessionsSource = readDashboard('sessions-ui.js');
const consoleSource = readDashboard('console.js');
const codingSource = readDashboard('coding.js');
const viStrings = JSON.parse(readDashboard('i18n/vi.json'));
const enStrings = JSON.parse(readDashboard('i18n/en.json'));

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

const titleMatch = sessionsSource.match(/function renderTitle\(\) \{\n([\s\S]*?)\n  \}\n/);
check('sessions-ui.js defines renderTitle', !!titleMatch);
if (!titleMatch) {
  console.log('\nFAIL - test_chat_title_0251');
  process.exit(1);
}
const renderTitle = new Function(
  'document',
  'currentId',
  'phienProj',
  'pdT',
  'esc',
  'ic',
  'renSession',
  titleMatch[1],
);

// The slot element. querySelector('.cp-conv') hands back one button object per distinct
// innerHTML, so a rebuild of the markup shows up as a new object.
function createSlot() {
  const slot = { innerHTML: '', _btn: null };
  slot.querySelector = (selector) => {
    if (selector !== '.cp-conv' || !/class="cp-conv/.test(slot.innerHTML)) return null;
    const stale = !slot._btn || slot._btn._html !== slot.innerHTML;
    if (stale) slot._btn = { dataset: {}, onclick: null, _html: slot.innerHTML };
    return slot._btn;
  };
  return slot;
}

function translate(key, vars) {
  if (key === 'top.new_chat') return 'New conversation';
  return key + (vars ? ':' + vars.ten : '');
}

// Runs renderTitle once. `sessionId` is what currentId() returns, `cached` is the project
// cache entry (phienProj). Returns the slot and every session handed to renSession.
function drawTitle({ slot = createSlot(), sessionId, cached }) {
  const renameCalls = [];
  renderTitle(
    { querySelectorAll: () => [slot] },
    () => sessionId,
    cached,
    translate,
    (text) => String(text).replace(/</g, '&lt;'),
    () => '<svg/>',
    (session) => renameCalls.push(session),
  );
  return { slot, renameCalls };
}

const cacheFor = (sid, title) => ({ sid, pid: '', title });

// A saved conversation: title shown, pencil shown, not dimmed, click renames that session.
let drawn = drawTitle({ sessionId: 's1', cached: cacheFor('s1', 'Doanh thu tháng 9') });
check('saved conversation: title visible', drawn.slot.innerHTML.includes('Doanh thu tháng 9'));
check('saved conversation: pencil icon visible', drawn.slot.innerHTML.includes('<svg/>'));
check('saved conversation: not dimmed', !drawn.slot.innerHTML.includes('is-new'));
drawn.slot._btn.onclick();
check(
  'clicking the title renames this session',
  drawn.renameCalls.length === 1 && drawn.renameCalls[0].id === 's1',
);

// Titles come from users, so markup in them must be escaped.
drawn = drawTitle({ sessionId: 's2', cached: cacheFor('s2', '<b>x') });
check('title markup is escaped', !drawn.slot.innerHTML.includes('<b>x'));

// No session, or the cache belongs to a different session: show the dimmed placeholder only.
drawn = drawTitle({ sessionId: null, cached: cacheFor('', '') });
check(
  'empty chat: dimmed "New conversation"',
  drawn.slot.innerHTML.includes('New conversation') && drawn.slot.innerHTML.includes('is-new'),
);
check('empty chat: no pencil icon', !drawn.slot.innerHTML.includes('<svg/>'));
drawn = drawTitle({ sessionId: 's3', cached: cacheFor('s1', 'Old') });
check('cache of another session: its title is never shown', !drawn.slot.innerHTML.includes('Old'));

// Drawing an unchanged title must reuse the button, or the fade-in animation flickers.
const sharedSlot = createSlot();
drawTitle({ slot: sharedSlot, sessionId: 's1', cached: cacheFor('s1', 'A') });
sharedSlot.innerHTML = sharedSlot.innerHTML + '';
const buttonBefore = sharedSlot._btn;
drawTitle({ slot: sharedSlot, sessionId: 's1', cached: cacheFor('s1', 'A') });
check('unchanged title keeps the same button', sharedSlot._btn === buttonBefore);

// Markup, wiring, styling and translations around the slot.
check(
  'Chat page: title slot follows the collapse button',
  /id="cpMinBtn"[\s\S]{0,700}cp-conv-host/.test(consoleSource),
);
check('Code page: title slot present', codingSource.includes('class="cp-conv-host"'));
check(
  'renderProjChip also calls renderTitle',
  /async function renderProjChip\(\) \{[\s\S]{0,300}renderTitle\(\)/.test(sessionsSource),
);
check(
  'renSession drops the cached title',
  /async function renSession[\s\S]{0,500}quenPhienProj\(\);/.test(sessionsSource),
);
check('title font is 16px or larger', /\.cp-conv\{[^}]*font:500 16px/.test(consoleSource));
check(
  'overlong titles get an ellipsis',
  /\.cp-conv-t\{[^}]*text-overflow:ellipsis/.test(consoleSource),
);
check(
  'rename tooltip exists in vi and en',
  !!viStrings['cs.cp_title_rename'] && !!enStrings['cs.cp_title_rename'],
);

if (failed.length) {
  console.log('\nFAIL - test_chat_title_0251: ' + failed.length);
  process.exit(1);
}
console.log('\nOK - test_chat_title_0251');
