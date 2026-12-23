// How the page uses the API map block: loaded with the Connections page only, drawn first in the
// account menu, wired after the menu's own buttons.   node tests/js/test_api_map_menu_wiring.js
const fs = require('fs');
const path = require('path');

const dashboard = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(dashboard, name), 'utf8');
let failed = 0;
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed += 1;
}

const page = read('index.html');
const groups = JSON.parse(page.match(/<script id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/)[1]);
check('loaded with the Connections page', groups.packs.some((url) => /^\/static\/api-map-menu\.js\?v=\d+$/.test(url)));
check('not at start-up', !/<script[^>]+src="\/static\/api-map-menu/.test(page));
const desk = read('console.js');
check('the page waits for that group', /mcp: \[['"]packs['"]\]/.test(desk));
const menu = desk.slice(desk.indexOf('function openAccountMenu('));
const drawn = menu.indexOf('NaotaApiMap.html(');
const buttons = menu.indexOf("querySelectorAll('[data-m]')");
const wired = menu.indexOf('NaotaApiMap.wire(');
check('drawn, then the menu buttons, then wired', drawn > 0 && drawn < buttons && buttons < wired);
check('the menu has the note line the block writes to', menu.slice(0, wired).includes('id="cmNote"'));
for (const lang of ['vi', 'en']) {
  const words = JSON.parse(read('i18n/' + lang + '.json'));
  const used = [...read('api-map-menu.js').matchAll(/'((?:cs\.api_map|info|app)[\w.]+)'/g)].map((m) => m[1]);
  check(lang + ': every word the block asks for exists', used.length > 10 && used.every((key) => words[key]));
}
process.exit(failed ? 1 : 0);
