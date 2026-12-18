/* The "Hệ thống" strip in the rail must never be left behind once it is empty.

       node tests/js/test_dai_he_thong_mo_coi.js

   Symptom reported: now and then a large "Hệ thống" heading appeared between the
   language picker and the version row, with nothing at all underneath it.

   Cause: on narrow screens `mobile-chat.js` builds a `.rail-sys` box (heading plus a
   container) and borrows a few controls from the HUD into it (brain picker, theme
   switch, the recent-calls strip). Going back to desktop returned those controls to
   their old places but left the box itself. `ensureSysHost` kept its reference and
   returned early when one existed, so the heading stayed forever above a blank gap.

   This only shows up when the viewport WIDTH changes, which is why a read-through
   misses it: the mobile branch is correct, the way back was missing one line. */
const fs = require('fs');
const path = require('path');

const mobileChatJs = fs.readFileSync(
  path.join(__dirname, '..', '..', 'dashboard', 'mobile-chat.js'),
  'utf8',
);

const failedChecks = [];
function check(label, passed, detail) {
  const suffix = !passed && detail ? '  [' + detail + ']' : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + suffix);
  if (!passed) failedChecks.push(label);
}

// Both functions are nested four spaces deep, so their body ends at "\n    }".
const firstMatch = (pattern) => (mobileChatJs.match(pattern) || [''])[0];
const placeSystemBody = firstMatch(/function placeSystem\(\)[\s\S]*?\n    \}/);
const removeHostBody = firstMatch(/function boSysHost\(\)[\s\S]*?\n    \}/);

check('placeSystem was found', placeSystemBody.length > 100);

// A teardown helper exists and drops the references as well as the node.
check('a helper removes the box from the rail', removeHostBody.length > 20, removeHostBody);
check(
  'it detaches the box from the DOM',
  /removeChild\(sysHost\)/.test(removeHostBody),
  removeHostBody,
);
// Calling removeChild while keeping the variable means the next ensureSysHost returns
// early and never rebuilds, so the System group vanishes on the next narrow screen.
check(
  'it also clears the references so the box can be rebuilt',
  /sysHost = null/.test(removeHostBody) && /sysBtns = null/.test(removeHostBody),
  removeHostBody,
);

// Each case below inspects placeSystem and prints it when the pattern is missing.
const placeSystemRules = [
  // Returning to desktop tears the box down.
  ['returning the controls to desktop also removes the box', /moved = \[\];\s*\n\s*boSysHost\(\)/],
  // The desktop branch with an empty `moved` (box half-built, or controls redrawn away)
  // used to do nothing, which is exactly how the orphan heading appeared.
  [
    'desktop with an empty moved list still removes the box (the orphan case)',
    /\} else \{\s*\n\s*boSysHost\(\)/,
  ],
  // Narrow screen: the heading must not stand alone either.
  [
    'narrow screen with no borrowed control left also removes the box',
    /sysHost && !sysHost\.querySelector\(/,
  ],
  // The recent-calls strip (#sysBar) is gone, so only two borrowed controls remain.
  [
    'looks for exactly the two borrowed controls',
    /querySelector\("\.navbar-brain, #themeToggle"\)/,
  ],
  [
    'resets moved after cleanup so the next borrow can happen',
    /!sysHost\.querySelector\([\s\S]{0,80}moved = \[\];/,
  ],
];
for (const [label, pattern] of placeSystemRules) {
  check(label, pattern.test(placeSystemBody), placeSystemBody);
}

// The mobile branch was right all along and has to stay that way.
check(
  'narrow screen still borrows both controls',
  /moveEl\(document\.querySelector\("\.navbar-brain"\)/.test(placeSystemBody) &&
    /moveEl\(document\.getElementById\("themeToggle"\)/.test(placeSystemBody),
  placeSystemBody,
);
check('the removed recent-calls strip is no longer borrowed', !/sysBar/.test(mobileChatJs));
// On phones the light/dark switch sits in the drawer foot, left of the collapse button.
check(
  'theme switch moves to the drawer foot beside the collapse button',
  /moveEl\(document\.getElementById\("themeToggle"\), true, true\)/.test(placeSystemBody) &&
    /foot\.insertBefore\(el, foot\.querySelector\("\.rail-collapse-btn"\)\)/.test(mobileChatJs),
);
check(
  'borrows only when nothing is borrowed yet (no double borrowing)',
  /if \(!moved\.length\)/.test(placeSystemBody),
  placeSystemBody,
);

console.log();
if (failedChecks.length) {
  console.log('FAIL ' + failedChecks.length + ': ' + failedChecks.join('; '));
  process.exit(1);
}
console.log('All green.');
