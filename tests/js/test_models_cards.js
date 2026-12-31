// The compact cards of the Models page (dashboard/models-cards.js): which account a ring belongs to,
// which account needs the owner, what the ring shows, and that console.js still opens everything when
// this file is missing.
// Run: node tests/js/test_models_cards.js
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '..', '..');
const D = (name) => fs.readFileSync(path.join(ROOT, 'dashboard', name), 'utf8').replace(/\r\n/g, '\n');
const MC = require(path.join(ROOT, 'dashboard', 'models-cards.js'));

let failed = 0;
const check = (name, good) => {
  console.log((good ? 'ok   - ' : 'FAIL - ') + name);
  if (!good) failed++;
};

const NOW = 1000;
const acct = (id, extra) => ({
  id,
  enabled: true,
  signed_in: true,
  resting_until: 0,
  locked: false,
  ...extra,
});
const running = (...list) => (MC.runningAccount(list, NOW) || {}).id;
const trouble = (...list) => {
  const found = MC.accountTrouble(list);
  return found && `${found.kind}:${found.acct.id}`;
};

// ---- the account that runs now ----
check('the first ready account runs', running(acct('a'), acct('b')) === 'a');
check(
  'off, signed out and resting accounts are passed over',
  running(
    acct('a', { enabled: false }),
    acct('b', { signed_in: false }),
    acct('c', { resting_until: NOW + 5 }),
    acct('d'),
  ) === 'd',
);
check('a rest that is over counts as ready', running(acct('a', { resting_until: NOW - 5 }), acct('b')) === 'a');
check('all resting: the first signed in', running(acct('a', { resting_until: NOW + 5 })) === 'a');
check('nobody signed in: no account, so no ring on a row', running(acct('a', { signed_in: false })) === undefined);

// ---- the account that needs the owner ----
const token = (days, expired) => ({
  token_expires_at: NOW,
  token_days_left: days,
  token_expired: Boolean(expired),
});
check('all well: nothing to say', trouble(acct('a', token(200)), acct('b')) === null);
check(
  'locked comes before signed out, signed out before a token',
  trouble(acct('a', token(3)), acct('b', { signed_in: false }), acct('c', { locked: true })) === 'locked:c' &&
    trouble(acct('a', token(3)), acct('b', { signed_in: false })) === 'out:b',
);
check('a token says so from 14 days', trouble(acct('a', token(14))) === 'token:a' && trouble(acct('a', token(15))) === null);
check('an ended token says so', trouble(acct('a', token(0, true))) === 'token:a');
check(
  'an account the owner turned off stays quiet',
  trouble(acct('a', { enabled: false, signed_in: false })) === null,
);

// ---- the ring ----
const both = { five_hour: { pct: 62 }, seven_day: { pct: 31 }, meter_muc: 'warn' };
check('the ring shows the fuller of the two meters', MC.ringOf(both).pct === 62 && MC.ringOf(both).tone === 'warn');
check('one meter is enough', MC.ringOf({ seven_day: { pct: 0 } }).pct === 0);
check('no number, no ring', MC.ringOf(null) === null && MC.ringOf({ status: 'allowed' }) === null);

// ---- wiring ----
const CONSOLE = D('console.js');
const CARDS = D('models-cards.js');
const HTML = D('index.html');
check(
  'the page waits for the group, and draws open cards when the file is missing',
  /models: \['models'\],/.test(CONSOLE) &&
    /if \(window\.NaotaModelCards\) NaotaModelCards\.dress\(el\);/.test(CONSOLE),
);
check(
  'loaded with the Models group only, not at start-up',
  /"models": \[[^\]]*models-cards\.js\?v=\d+"\]/.test(HTML) && !/<script[^>]+models-cards\.js/.test(HTML),
);
check('no logo is drawn or changed here', !/nguon-logo|LOGO/.test(CARDS));
const keys = [...CARDS.matchAll(/'((?:models|lim|gh|page)\.[\w.]+)'/g)].map((hit) => hit[1]);
for (const lang of ['vi', 'en']) {
  const dict = JSON.parse(D(`i18n/${lang}.json`));
  check(`every string used is there (${lang})`, keys.length > 10 && keys.every((key) => dict[key]));
}

if (failed) {
  console.error(`${failed} FAILED`);
  process.exit(1);
}
console.log('ALL PASS');
