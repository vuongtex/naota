/* The header status line.

       node tests/js/test_status_line.js

   the empty middle of the header becomes a status line like a phone's. Background work fills it,
   a fresh notice slides across it as plain text, and an appointment that is close counts down there. Checked:
     1. which inbox items get to slide in: unread and not filtered out (rule 1), not about the chat already on screen
        (rule 2), and every item is decided only once;
     2. rule 3: when three or more arrive together they fold into a single line;
     3. the countdown takes the nearest appointment that has not begun and rounds the minutes upward;
     4. wiring: the line lives in the header and the old pill above the composer is gone; status-line.js is loaded
        lazily and catches up on inbox items it was not there for; a reminder under "Mine" opens its task on Tasks;
     5. every phrase exists in both languages and none uses a long dash. */
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '../..');
const read = (p) => fs.readFileSync(path.join(ROOT, p), 'utf8');
const fails = [];
function check(name, cond, detail) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') +
      name +
      (cond || detail === undefined ? '' : '  -> ' + JSON.stringify(detail)),
  );
  if (!cond) fails.push(name);
}

const SL = require(path.join(ROOT, 'dashboard/status-line.js'));

// ---- which notices slide down ----
const seen = new Set();
const items = [
  { id: 'a', read: false, session_id: 's1', title: 'Reel RV-46 posted' },
  { id: 'b', read: true, title: 'Already read' },
  { id: 'c', read: false, filtered: true, title: 'Kept quiet by Naota Core' },
  { id: 'd', read: false, session_id: 'open', title: 'Result of the chat on screen' },
  { id: 'e', read: false, hidden: true, title: "An answer shown by the chat's own dot" },
  {
    id: 'f',
    read: false,
    source: 'mytask',
    dedup: 'appt:m_1:2026-11-29',
    title: '15 minutes: K9 call',
  },
];
const got = SL.pickNew(items, seen, 'open').map((x) => x.id);
check(
  'with a chat on screen, no chat\'s news slides down, its own or another\'s',
  JSON.stringify(got) === '["f"]',
  got,
);
check(
  'every item is judged once',
  SL.pickNew(items, seen, '').length === 0 && seen.size === items.length,
);
check(
  'a notice that belongs to no chat still slides down, and so does an appointment of another chat',
  SL.pickNew(
    [
      { id: 'h', title: 'Zalo signed out' },
      { id: 'i', session_id: 's1', source: 'mytask' },
    ],
    new Set(),
    'open',
  ).length === 2,
);
check(
  "no chat on screen: a chat's result slides down too",
  SL.pickNew([{ id: 'g', read: false, session_id: 'open' }], new Set(), '').length === 1,
);

// ---- rule 3: gather ----
let q = [{ id: 1 }, { id: 2 }];
let p = SL.plan(q);
check(
  'one or two waiting: shown one at a time',
  p.kind === 'one' && p.items[0].id === 1 && q.length === 1,
);
q = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }, { id: 5 }];
p = SL.plan(q);
check(
  'three or more waiting: one line for all of them',
  p.kind === 'group' && p.items.length === 5 && q.length === 0,
);
check('nothing waiting: nothing to show', SL.plan([]) === null);
check('the group starts at three', SL.GROUP_AT === 3);

// ---- countdown ----
const NOW = 1_800_000_000_000;
check(
  'minutes left round up',
  SL.minutesLeft(NOW / 1000 + 61, NOW) === 2 && SL.minutesLeft(NOW / 1000 + 720, NOW) === 12,
);
check('never below zero', SL.minutesLeft(NOW / 1000 - 30, NOW) === 0);
const appts = [
  { id: 'x', start_ts: NOW / 1000 - 10 },
  { id: 'late', start_ts: NOW / 1000 + 900 },
  { id: 'soon', start_ts: NOW / 1000 + 300 },
];
check('the soonest appointment not started yet', SL.nextAppt(appts, NOW).id === 'soon');
check('none left: nothing to count', SL.nextAppt([{ start_ts: NOW / 1000 - 1 }], NOW) === null);

// ---- wiring ----
const html = read('dashboard/index.html');
const head = html.slice(html.indexOf('<header class="man-tren">'), html.indexOf('</header>'));
check(
  'the status line sits in the header, with the pill, the countdown and the notice',
  /id="statusLine"/.test(head) &&
    /id="nenStrip"/.test(head) &&
    /id="tthaiAppt"/.test(head) &&
    /id="statusNotice"[^>]*aria-live="polite"/.test(head),
);
check('the pill is no longer above the composer', (html.match(/id="nenStrip"/g) || []).length === 1);
const lazy = JSON.parse(
  (html.match(/<script id="naota-lazy" type="application\/json">([\s\S]*?)<\/script>/) || [])[1] ||
    '{}',
);
check(
  'status-line.js loads lazily, not at start-up',
  (lazy.statusline || []).some((u) => /\/static\/status-line\.js/.test(u)) &&
    !/<script src="\/static\/status-line\.js/.test(html),
);
const sl = read('dashboard/status-line.js');
check(
  'it learns the inbox it missed while it was not loaded',
  /window\.NaotaInbox\.items\(\)/.test(sl) && /if \(!primed\)/.test(sl),
);
check(
  'a notice stays 8 seconds, 6 on a phone',
  /HOLD_MS = 8000/.test(sl) && /HOLD_PHONE_MS = 6000/.test(sl),
);
check(
  'the pointer on a notice holds it',
  /\['mouseenter', pause\]/.test(sl) &&
    /\['mouseleave', resume\]/.test(sl) &&
    /box\.addEventListener\(name, handler\)/.test(sl),
);
check(
  'the X hides it early, a press opens it',
  /target\.closest\('\[data-stl-x\]'\)/.test(sl) &&
    /\(onClose \? hide : openCurrent\)\(\)/.test(sl) &&
    /inbox\?\.openItem\?\.\(shown\.items\[0\]\.id\)/.test(sl),
);
check(
  'a group opens the bell',
  /if \(inbox && shown\.kind === 'group'\) inbox\.open\?\.\(\);/.test(sl),
);
check(
  "the bell's count nods when a notice slides back",
  /function bumpBell\(\)/.test(sl) && /classList\.add\('bump'\)/.test(sl),
);
check(
  'nothing slides down while the bell is open',
  /api\.isOpen && api\.isOpen\(\)/.test(sl) && /bellOpen\(\)\) return;/.test(sl),
);
check(
  'the countdown asks the server once a minute',
  /fetch\('\/my-tasks\/next'/.test(sl) && /APPT_POLL_MS = 60000/.test(sl),
);

const noti = read('dashboard/notifications.js');
check(
  'the inbox tells the status line what it loaded',
  /new CustomEvent\('naota:inbox', \{ detail: \{ items: state\.thu \} \}\)/.test(noti),
);
const ref = (noti.match(/var match = (\/\^\(\?:appt\|task\|habit\):[^;]+\/)\.exec/) || [])[1];
const re = ref ? new Function('return ' + ref)() : null;
check(
  'a reminder from Mine names its task (#task=m:<id>)',
  !!re &&
    re.exec('appt:m_12ab:2026-11-29')[1] === 'm_12ab' &&
    re.exec('habit:m_x:2026-11-29')[1] === 'm_x' &&
    re.exec('agenda:2026-11-29') === null,
  ref,
);
check(
  'a reminder from Mine opens the Tasks page, not Naota Core',
  /var task = taskRefOf\(item\);\s*if \(task\) \{/.test(noti) &&
    noti.indexOf('var task = taskRefOf(item);') < noti.indexOf("askCore('inbox', item.id)"),
);
check(
  'it opens the task once the lazy Tasks page has its data',
  /tasks\.ready\(\);\s*if \(!ready \|\| typeof tasks\.openItem !== 'function'\) return false;/.test(
    noti,
  ),
);

const strip = read('dashboard/background-strip.js');
check(
  'a stalled job shows a warning triangle instead of the dot',
  /const mark = stalled \? WARN_SVG : DOT;/.test(strip),
);
check(
  'the pop-up has a one-press switch for self-driving',
  /fetch\('\/kanban\/orchestration'/.test(strip) && /form\.append\('mode', 'auto'\)/.test(strip),
);
check("the pill keeps a short form for the countdown's chip", /class="bg-pill-short"/.test(strip));

const css = read('dashboard/style.css');
check(
  'the pop-up drops down, no wider than 760px',
  /\.tthai-dong \.bg-pop \{[^}]*top: calc\(100% \+ 4px\);[^}]*max-width: 760px/.test(css),
);
check(
  'on a phone the notice covers the whole header row',
  /@media \(max-width: 860px\) \{[\s\S]*?\.tthai-notice \{\s*position: fixed;/.test(css),
);
const ccss = read('dashboard/console.css');
check(
  'on a phone the header shows the status line between the menu and the bell',
  /\.man-center-tde \{ flex: 1 1 auto; min-width: 0; justify-content: flex-start; \}/.test(
    ccss,
  ) && !/\.man-center-tde \{ display: none; \}/.test(ccss),
);

check(
  'the bell is an icon at every width, still named for screen readers',
  /@media \(min-width: 861px\) \{\s*\.thongbao-kich-nhan2 \{ display: none; \}/.test(css) &&
    /id="thongbaoKich"[^>]*aria-label="[^"]+" data-i18n-aria="top\.notifications"/.test(
      html,
    ),
);

// ---- words ----
const vi = JSON.parse(read('dashboard/i18n/vi.json'));
const en = JSON.parse(read('dashboard/i18n/en.json'));
const keys = [
  'sl.more',
  'sl.hide',
  'sl.left_min',
  'sl.left_now',
  'sl.appt_hint',
  'bgs.age_short_now',
  'bgs.age_short_min',
  'bgs.age_short_hour',
  'bgs.chip_mine_short',
  'bgs.short_run',
  'bgs.short_stall',
  'bgs.meta_stall',
  'bgs.open_short',
  'bgs.warn_short',
  'bgs.turn_on',
];
check(
  'every word in both languages',
  keys.every((k) => vi[k] && en[k]),
  keys.filter((k) => !vi[k] || !en[k]),
);
check(
  'counted words have a Vietnamese .one, so a single item never falls back to English',
  ['sl.more', 'bgs.short_run', 'bgs.short_stall'].every((k) => vi[k + '.one'] && en[k + '.one']),
);
check(
  'no long dash in the new words',
  keys.every((k) => !/[–—]/.test(vi[k] + en[k])),
);

console.log('');
if (fails.length) {
  console.log('FAIL - test_status_line: ' + fails.length);
  process.exit(1);
}
console.log('OK - test_status_line: all pass');
