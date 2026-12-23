// The Settings, Security, API token and Updates pages are really plugged into the dashboard.
//
//     node tests/js/test_account_pages_wiring.js
//
// The pages themselves are run in test_settings_page.js, test_account_pages.js and
// test_update_page.js. This file covers what lies between them and the app: who draws them, in
// which order their files load, and that the guides people are sent to exist and say the right place.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..', '..');
const read = (...parts) => fs.readFileSync(path.join(ROOT, ...parts), 'utf8');
const consoleJs = read('dashboard', 'console.js');
const html = read('dashboard', 'index.html');

function functionSource(name) {
  const start = consoleJs.search(new RegExp(`\\t(?:async )?function ${name}\\(`));
  assert.ok(start >= 0, `console.js has no function ${name}`);
  return consoleJs.slice(start, consoleJs.indexOf('\n\t}', start) + 3);
}
const cases = {
  'files load before console.js, the shared kit first'() {
    const order = ['page-kit', 'security-log', 'two-factor', 'security-tab', 'api-keys', 'settings-general',
      'settings-page', 'release-list', 'update-page', 'console'].map((name) => html.indexOf(`/static/${name}.js?v=`));
    assert.ok(order.every((at) => at > 0));
    assert.deepEqual(order, [...order].sort((a, b) => a - b));
    assert.ok(html.indexOf('/static/console.css?v=') < html.indexOf('/static/account-and-settings.css?v='));
  },
  'each page is drawn by its own module'() {
    const page = functionSource('renderPage');
    assert.match(page, /window\.NaotaUpdatePage\.render\(node, \{\s*isCurrent: stillShown\(\)/);
    assert.match(functionSource('renderSettingsPage'), /window\.NaotaSettingsPage\.render\(node, \{/);
    assert.match(functionSource('renderWebhooks'), /window\.NaotaApiKeys\.render\(node\.querySelector\('#whPanelTokens'\)/);
    const account = functionSource('renderAccount');
    assert.match(account, /window\.NaotaSecurityTab\.render\(document\.getElementById\('acPanelSecurity'\)/);
    assert.match(account, /else window\.NaotaSecurityTab\.refreshDot\(document\.getElementById\('secTabDot'\)\)/);
    assert.ok(!/NaotaApiKeys/.test(account), 'API tokens are on the Integrations page only');
  },
  'an update is sent from one place in the whole dashboard'() {
    const senders = fs.readdirSync(path.join(ROOT, 'dashboard')).filter((f) => f.endsWith('.js'))
      .filter((f) => /(fetch|call)\('\/update'/.test(read('dashboard', f)));
    assert.deepEqual(senders, ['update-page.js']);
    assert.equal(read('dashboard', 'update-page.js').match(/'\/update'/g).length, 1);
  },
  'the clock of the Security tab reads the way people write it'() {
    const at = (locale, stamp, now) => new Function('LOC', 'Date',
      `${functionSource('clockOfDay')}; return clockOfDay(${stamp});`)(() => locale, class extends Date {
      constructor(...args) { super(...(args.length ? args : [now])); }
    });
    const stamp = new Date(2026, 2, 7, 21, 5).getTime() / 1000;
    assert.equal(at('vi-VN', stamp, new Date(2026, 5, 1).getTime()), '21:05 07/03');
    assert.equal(at('vi-VN', stamp, new Date(2027, 5, 1).getTime()), '21:05 07/03/2026');
    assert.equal(at('vi-VN', new Date(2026, 2, 7, 0, 5).getTime() / 1000, new Date(2026, 5, 1).getTime()), '00:05 07/03');
    const english = at('en-GB', stamp, new Date(2027, 5, 1).getTime());
    for (const part of ['Mar', '2026', '21:05']) assert.ok(english.includes(part), english);
  },
  'every kind of event has a name in both languages'() {
    const log = read('dashboard', 'security-log.js');
    const keys = [...new Set(log.match(/sec\.(?:ev\.)?\w+/g))];
    for (const lang of ['vi', 'en']) {
      const words = JSON.parse(read('dashboard', 'i18n', `${lang}.json`));
      assert.deepEqual(keys.filter((key) => !(key in words)), []);
    }
  },
  'guides are there and send people to Integrations > API tokens'() {
    const words = JSON.parse(read('dashboard', 'i18n', 'vi.json'));
    assert.equal(words['page.webhooks.label'], 'Tích hợp');
    const page = read('dashboard', 'api-keys.js');
    for (const doc of ['24-cli-terminal.md', '14-bao-mat-tai-khoan.md']) {
      assert.ok(page.includes(doc) && fs.existsSync(path.join(ROOT, 'docs', doc)), doc);
    }
    for (const file of ['cli/naota_cli/client.py', 'cli/naota_cli/commands.py', 'docs/24-cli-terminal.md',
      'docs/14-bao-mat-tai-khoan.md', 'docs/17-khac-phuc-su-co.md']) {
      assert.ok(!/(Cài đặt|Tài khoản)\*?\*?\s*(>|&gt;)\s*Token API/.test(read(file)), file);
    }
    assert.match(read('docs', '24-cli-terminal.md'), /Tích hợp\*?\*?\s*(>|&gt;)\s*Token API/);
  },
  'the account block of the old settings box has a place for the second factor'() {
    const block = html.slice(html.indexOf('id="quickSet"'));
    const account = block.slice(block.indexOf('data-i18n="setm.auth"'));
    assert.ok(account.indexOf('id="datTfaHang"') > 0);
  },
};
let failed = 0;
for (const [name, run] of Object.entries(cases)) {
  try {
    run();
    console.log('ok  ', name);
  } catch (error) {
    failed++;
    console.log('FAIL', name, '\n', error.message);
  }
}
if (failed) process.exit(1);
console.log('ALL PASS');
