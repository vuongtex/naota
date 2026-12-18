/*
 * The Team chat no longer freezes on a phone (dashboard/teams.js). On an iPhone it used to hang
 * until the app was closed completely and opened again.
 *
 *   node tests/js/test_teams_resume.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const teamsSource = fs.readFileSync(
  path.join(__dirname, '..', '..', 'dashboard', 'teams.js'),
  'utf8',
);

let failureCount = 0;
function check(label, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${label}`);
  if (!passed) failureCount++;
}

// True when teams.js matches every one of the patterns.
const hasAll = (...patterns) => patterns.every((pattern) => pattern.test(teamsSource));

check(
  'each request gives up after a while (a hung fetch used to keep Send disabled for good)',
  hasAll(
    /var CALL_MS = 30000;/,
    /opt\.signal = ctl\.signal; timer = setTimeout\(function \(\) \{ ctl\.abort\(\); \}, CALL_MS\);/,
    /function \(x\) \{ clearTimeout\(timer\); return x; \}, function \(e\) \{ clearTimeout\(timer\); throw e; \}/,
  ),
);
// With the pending bubble (postEntry) the composer frees up at once; a send that gave up marks the
// bubble "Not sent" with Try again, which re-posts the SAME body and client id
// (see test_team_pending_send.js).
check(
  'a send that gave up leaves the composer usable and keeps its client id for the retry',
  hasAll(
    /\}\)\.catch\(function \(\) \{ failed\(tw\("teams\.err_network"\)\); \}\);/,
    /call\("POST", teamUrl\("\/messages"\), entry\.body\)/,
    /if \(oe && oe\.state === "failed"\) \{ postEntry\(oe\);/,
  ),
);
check(
  'after 20 s or more away the open team is read again (dead iPhone socket); a quick switch reloads nothing',
  hasAll(
    /var AWAY_MS = 20000, hiddenAt = 0;/,
    /if \(document\.visibilityState === "hidden"\) \{ hiddenAt = Date\.now\(\); return; \}/,
    /if \(away\) \{\s*if \(S\.jumped === null \|\| S\.jumped === undefined\) loadMsgs\(false\);\s*loadQueue\(\); loadTeam\(\);/,
  ),
);
check(
  'the resume handler is still bound to visibilitychange',
  hasAll(/document\.addEventListener\("visibilitychange", onVisible\)/),
);
const EM_DASH = String.fromCharCode(0x2014);
const EN_DASH = String.fromCharCode(0x2013);
check('no em or en dash', !teamsSource.includes(EM_DASH) && !teamsSource.includes(EN_DASH));

process.exit(failureCount ? 1 : 0);
