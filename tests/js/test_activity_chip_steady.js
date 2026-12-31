// The "what Naota is doing" chip keeps one size while tools come and go: one line, fixed width, long names cut with
// "...", the seconds at the right edge. A notice that must be read in full still wraps.
const fs = require('fs');
const path = require('path');
const R = path.join(__dirname, '../..');
const css = fs.readFileSync(path.join(R, 'dashboard/style.css'), 'utf8');
const app = fs.readFileSync(path.join(R, 'dashboard/app.js'), 'utf8');
let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
check('fixed width, never wider than the chat', /\.tin-activity \.hd-bubble \{ box-sizing: border-box; width: \d+px; max-width: 100%; \}/.test(css));
check('one line, cut with an ellipsis', /\.tin-activity \.act-text \{ flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; \}/.test(css));
check('the seconds keep their place', /\.tin-activity \.hd-gio \{ min-width: 5ch; text-align: right; \}/.test(css));
check('a notice wraps', /\.act-long \.act-text \{ white-space: normal; \}/.test(css) && /classList\.toggle\('act-long', !!wrap\)/.test(app));
check(
  'connection notices ask for it',
  ['ws_mat_ket_noi', 'ws_giu_tin', 'ws_tra_tin'].every((k) => app.includes(`showActivity(Icons.warn(window.t('app.${k}')), true)`)),
);
process.exit(fails ? 1 : 0);
