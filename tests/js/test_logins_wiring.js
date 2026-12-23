/* Where the Saved logins page and the remote access card are plugged into the dashboard.
   What they do is covered by test_logins_page.js and test_remote_card.js. */
const fs = require('fs');
const path = require('path');

const R = (f) => fs.readFileSync(path.join(__dirname, '..', '..', f), 'utf8');
const D = (f) => R('dashboard/' + f);
const VI = JSON.parse(D('i18n/vi.json'));
const EN = JSON.parse(D('i18n/en.json'));
const cons = D('console.js');
const html = D('index.html');
const brand = D('branding.js');
let failed = 0;
function check(name, good) {
  console.log((good ? 'ok   ' : 'FAIL ') + name);
  if (!good) failed += 1;
}
const at = (text) => html.indexOf(text);

check('the shared kit loads before both screens',
  at('/static/gate-kit.js?v=') > 0 && at('/static/gate-kit.js?v=') < at('/static/remote-access.js?v=')
  && at('/static/gate-kit.js?v=') < at('/static/logins.js?v='));
check('both style files are loaded', at('/static/logins.css?v=') > 0 && at('/static/remote-access.css?v=') > 0);
check('the page is mounted, and told when the owner leaves',
  /key === 'logins'[\s\S]{0,400}NaotaLogins\.mount\(node\);\s*_pageLeave = \(\) => logins\.destroy\(\)/.test(cons));
check('the card gets its slot once and asks again whenever Settings opens',
  html.includes('<div id="raHop"></div>') && /NaotaRemoteAccess\.mount\(slot\)/.test(brand)
  && /__naotaRefreshExtras = \(\) => \{\s*if \(window\.NaotaRemoteAccess\) window\.NaotaRemoteAccess\.refresh\(\);/.test(brand));
check('the title and the introduction of the card are drawn by the page',
  /data-i18n="ra\.title"/.test(html) && /data-i18n="ra\.intro_long"/.test(html) && /data-i18n="ra\.sub"/.test(html));
check('sidebar: the Advanced group has logins, with the cookie icon',
  /ids: \[['"]terminal['"], ['"]plugins['"], ['"]webhooks['"], ['"]logins['"], ['"]share['"]\]/.test(cons)
  && /logins: ['"]cookie['"]/.test(cons));
check('the page is called Phiên đăng nhập / Saved logins',
  VI['page.logins.label'] === 'Phiên đăng nhập' && EN['page.logins.label'] === 'Saved logins');
check('every icon of the two screens is vendored',
  ['cookie', 'plus', 'file-up', 'rotate-cw', 'clipboard-paste', 'globe', 'ellipsis', 'pencil', 'link', 'trash-2',
    'triangle-alert', 'check'].every((name) => D('vendor/lucide-icons.js').includes('"' + name + '":')));
check('voice commands know the page',
  /'logins',\s*'pet',\s*'share',\s*\]/.test(D('ui-actions.js')) && /"logins", "pet", "share",/.test(R('server/ui_targets.py')));
const watch = D('web-watch.js');
check('the watch form offers only sign-ins Naota may use',
  watch.includes('id="wwLogin"') && watch.includes('login_id:') && /filter\(function \(x\) \{ return x\.allow_ai; \}\)/.test(watch));
const tasks = D('tasks.js');
check('the Recurring view opens the watch form in a sheet',
  /data-act="watchadd"/.test(tasks) && /currentRowHtml\(\) \+ watchAddHtml\(\)/.test(tasks)
  && /act_ === 'watchadd'[\s\S]{0,80}kind: 'watch'/.test(tasks) && /NaotaWebWatch\.mountForm\(box, activeBrain,/.test(tasks)
  && typeof require('../../dashboard/web-watch.js').mountForm === 'function');
const keys = Object.keys(VI).filter((k) => /^(lv|ra|lgn|remacc)\.|^page\.logins\./.test(k));
const holes = (text) => (text.match(/\{\w+\}/g) || []).sort().join();
check('every word is there in both languages, with the same places to fill, without long dashes',
  keys.length > 150 && keys.every((k) => EN[k] && holes(VI[k]) === holes(EN[k]) && !/[\u2013\u2014]/.test(VI[k] + EN[k])));

if (failed) {
  console.log('\nFAIL - test_logins_wiring: ' + failed);
  process.exit(1);
}
console.log('\nOK - test_logins_wiring');
