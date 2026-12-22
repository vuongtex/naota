// The line about a chat and its project: Undo for a filed chat, "add it" for a guess, and a project
// name that arrives JSON-escaped is shown as typed, never as markup.
const assert = require('assert');
const path = require('path');
const dashboard = path.join(__dirname, '../../dashboard');
const { tach, lineHtml } = require(path.join(dashboard, 'chat-doi.js'));

const receipt = (act) =>
  'Một câu.\n<!-- NAOTA_DOI: {"brain": "b", "items": [{"kind": "chat_project", "id": "c1", "pid": "p1", ' +
  `"title": "H\\u00e8 --\\u003e \\u003cb\\u003e", "act": "${act}"}]} -->`;

for (const [act, target] of [['moved', ''], ['suggest', 'p1']]) {
  const { clean, doi } = tach(receipt(act));
  assert.strictEqual(clean, 'Một câu.');
  assert.strictEqual(doi.items[0].title, 'Hè --> <b>');
  const html = lineHtml(doi);
  assert.ok(html.includes('doi-proj') && html.includes('data-id="c1"'), html);
  assert.ok(html.includes(`data-pid="${target}"`), html);
  assert.ok(html.includes('Hè --&gt; &lt;b&gt;') && !html.includes('<b>'), html);
}

const KEYS = ['sess.auto_project', 'sess.auto_project_on', 'sess.auto_project_off', 'sess.auto_project_fail',
  'doi.moved', 'doi.suggest', 'doi.k_project', 'doi.apply', 'doi.applied'];
for (const lang of ['vi', 'en']) {
  const words = require(path.join(dashboard, `i18n/${lang}.json`));
  assert.deepStrictEqual(KEYS.filter((key) => !words[key]), [], lang);
}
console.log('PASS');
