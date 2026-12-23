/* The Browse page inside the dashboard: how the app opens and leaves it, what it loads, its words.
   The page itself is in test_browser_page.js. Run: node tests/js/test_browser_wiring.js */
const fs = require('fs');
const path = require('path');
const R = (name) => fs.readFileSync(path.join(__dirname, '..', '..', name), 'utf8');
const VI = JSON.parse(R('dashboard/i18n/vi.json'));
const EN = JSON.parse(R('dashboard/i18n/en.json'));
let red = 0;
const check = (name, fine) => {
  if (!fine) red += 1;
  console.log((fine ? 'ok   ' : 'FAIL ') + name);
};

const lazy = JSON.parse(/<script id="naota-lazy" type="application\/json">([\s\S]*?)<\/script>/.exec(R('dashboard/index.html'))[1]);
const files = lazy.browser.map((url) => url.replace('/static/', '').replace(/\?v=\d+$/, ''));
check('every file of the page exists and carries a version', lazy.browser.every((url) => /\?v=\d+$/.test(url)) && files.every((f) => fs.existsSync(path.join(__dirname, '..', '..', 'dashboard', f))));
const order = ['browser-kit.js', 'browser-downloads.js', 'browser-wire.js', 'browser-picture.js', 'browser-hands.js', 'browser-boxes.js', 'browser-page.js'];
check('scripts load in the order they need each other', JSON.stringify(files.filter((f) => f.endsWith('.js'))) === JSON.stringify(order));

const app = R('dashboard/console.js');
check('the app opens the page and closes its line on leaving', /NaotaBrowser\.render\(node\)/.test(app) && /NaotaBrowser\.leave\(\)/.test(app));
check('no page header: the height goes to the web page', /classList\.toggle\('cview-brw', key === 'browser'\)/.test(app) && /\.cview\.cview-brw \.cview-head \{ display: none; \}/.test(R('dashboard/console.css')));
check('it sits in the menu after Coding', /['"]terminal['"],\s*['"]coding['"],\s*['"]browser['"]/.test(app));
check('every list of pages knows it', /'coding',\s*'browser'/.test(R('dashboard/ui-actions.js')) && /"coding", "browser"/.test(R('server/ui_targets.py')));

global.window = { t: (key) => VI[key] || key, ic: () => '' };
const vault = require('../../dashboard/login-vault.js');
check('Logins page: signing in again opens the test page, else the first site',
  vault.reloginUrl({ test_url: 'https://a.vn/x', domains: ['b.vn'] }) === 'https://a.vn/x' && vault.reloginUrl({ domains: ['.shopee.vn'] }) === 'https://shopee.vn/' && vault.reloginUrl({}) === '');
const form = vault.pasteFormHtml(true);
check('Logins page: the add form offers the Browse page first', form.indexOf('data-f="browser"') > 0 && form.indexOf('data-f="browser"') < form.indexOf('data-f="text"') && !vault.pasteFormHtml(false).includes('data-f="browser"'));
const [left, taken] = [R('dashboard/login-vault.js'), R('dashboard/browser-page.js')].map((text) => text.includes("'naota.browser.open'"));
check('Logins page: both sides use the same slot to hand a sign-in over', left && taken);

const code = files.filter((f) => f.endsWith('.js')).map((f) => R('dashboard/' + f)).join('\n');
const used = [...new Set(code.match(/'(?:brw|nb|common|lv|info)\.\w+'/g).map((key) => key.slice(1, -1)))];
check('every word the page asks for exists in both languages', used.length > 80 && used.every((key) => VI[key] && EN[key]));
const mine = Object.keys(VI).filter((key) => /^(brw|nb)\./.test(key));
check('no word of the page is left over', mine.every((key) => used.includes(key)) || !console.log('     ', mine.filter((key) => !used.includes(key))));
check('no long dashes, and the owner is "bạn"', mine.every((key) => !/[\u2013\u2014]/.test(VI[key] + EN[key]) && !/\banh\b/i.test(VI[key])));

console.log(red ? `\nFAIL - ${red}` : '\nOK - test_browser_wiring');
process.exit(red ? 1 : 0);
