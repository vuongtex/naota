// The private key box above the chat input and the "Private keys" card (dashboard/private-keys.js).
//   node tests/js/test_private_keys.js
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const REPO = path.join(__dirname, '..', '..');
const read = (rel) => fs.readFileSync(path.join(REPO, rel), 'utf8');
const { boxHtml, cardHtml } = require(path.join(REPO, 'dashboard', 'private-keys.js'));
const DICT = JSON.parse(read('dashboard/i18n/vi.json'));
const EN = JSON.parse(read('dashboard/i18n/en.json'));

const tr = (key, vars) => {
  assert.ok(DICT[key] && (EN[key] || !key.startsWith('pk.')), 'missing text ' + key);
  return DICT[key].replace(/\{(\w+)\}/g, (all, name) => (vars && name in vars ? vars[name] : all));
};
const H = { tr, ic: () => '', infoBtn: () => '(i)', infoBody: (html) => html };

const request = { id: 'r', name: 'SHOP_API_KEY', purpose: '<img src=x>', hosts: ['api.shop.test'], fields: [] };
let html = boxHtml(request, H);
assert.ok(html.includes('Dán khoá SHOP_API_KEY vào đây') && html.includes('Chỉ gửi tới: api.shop.test'));
assert.ok(!html.includes('<img'), 'the model writes the purpose, so it is escaped');
assert.ok(html.includes('data-pk-field="value"') && html.includes('autocomplete="off"'));
assert.ok(!html.includes(DICT['pk.programs']));
assert.ok(boxHtml({ ...request, programs: true }, H).includes(DICT['pk.programs']), 'the owner is told');

html = boxHtml({ ...request, have: true }, H);
assert.ok(!html.includes('data-pk-field') && html.includes('Cho phép'), 'widening asks for a yes, not the key');

html = boxHtml({ ...request, connector: 'x', connector_name: 'Cloud',
  fields: [{ key: 'api_token', label: 'Token', secret: true }, { key: 'account', label: 'ID', multiline: true }] }, H);
assert.ok(html.includes('Kết nối Cloud') && html.includes('<textarea') && html.includes('data-pk-field="api_token"'));
assert.strictEqual(boxHtml(null, H), '');

assert.strictEqual(cardHtml([], '', H), '', 'no key, no card');
const keys = [
  { name: 'A_KEY', hosts: ['a.test'], leaked: 'x.env', connection: '', fields: [] },
  { name: 'B_KEY', hosts: [], leaked: '', connection: 'My "Cloud"', fields: [{ key: 'api_token', label: 'T' }] },
];
html = cardHtml(keys, 'B_KEY', H);
assert.ok(html.includes('x.env') && html.includes('My &quot;Cloud&quot;') && html.includes('data-pk-new="B_KEY"'));
assert.strictEqual(html.split('data-pk-delete').length - 1, 2);

const index = read('dashboard/index.html');
assert.ok(/id="keyBox"[^>]*hidden/.test(index) && index.includes('/static/private-keys.js?v='));
assert.ok(read('dashboard/app.js').includes("'naota:private-key'"));
assert.ok(read('dashboard/console.js').includes("getElementById('mcpkKhoa')"));
const source = read('dashboard/private-keys.js');
assert.ok(!/localStorage|sessionStorage|console\./.test(source), 'a value is never kept in the browser');
console.log('ok   private keys box and card');
