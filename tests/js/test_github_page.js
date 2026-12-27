/* github-page.js: the two doors the other scripts use, and the dialog frame it hands to the GitHub scripts.
 *     node tests/js/test_github_page.js */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { page, rest, test, run } = require('./github_dom.js');

const code = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'github-page.js'), 'utf8');
const ON = { ok: true, connected: true, login: 'a', source: 'own', installs: -1, has_git: true };
const ITEMS = [{ full_name: 'an/web', cloned: true }, { full_name: 'an/hai' }];
const S = '/github/session/t1';

function load(replies) {
  const win = page({ 'GET /github/status': ON, 'GET /github/repos': { ok: true, items: ITEMS }, ...replies });
  const { document: doc } = win;
  doc.readyState = 'complete';
  doc.getElementById = (id) => doc.body.querySelector(`#${id}`);
  Object.assign(win, {
    entries: [],
    NaotaComposerMenu: { register: (e) => win.entries.push(e), openItem: (id) => { win.opened = id; } },
    NaotaSessions: { current: () => 's1', brain: () => 'b1' },
    NaotaAttach: { note: (text) => { win.noted = text; } },
    NaotaInfo: { btn: () => '<button type="button" class="chuthich-i"></button>', body: (html) => `<div class="chuthich-than" hidden>${html}</div>` },
    ic: (name) => `<svg data-i="${name}"></svg>`,
    matchMedia: () => ({ matches: false }),
    confirm: () => true,
  });
  // the DOM of the tests has no way to read a node's own HTML writer for style, which is enough here
  new Function('window', 'document', 'location', code)(win, doc, (win.where = {}));
  win.NaotaGH.setup({ fetch: win.fetch });
  return win;
}
const posts = (win) => win.asked.filter((a) => a.key.startsWith('POST'));

test('the GitHub entry stands in the plus menu, third in line, with logo and hint', async () => {
  const [entry] = load().entries;
  assert.equal(entry.id, 'github');
  assert.equal(entry.order, 25);
  assert.equal(entry.label, 'gh.menu');
  assert.ok(entry.icon.includes('hopc-hinh') && entry.hint() === '');
});

test('a team chat adds one repository and detaches one, and hears what it has afterwards', async () => {
  const have = [{ full_name: 'an/web' }];
  const win = load({
    [`GET ${S}`]: () => ({ ok: true, repos: have, icon: { state: 'ready' } }),
    [`POST ${S}/repos`]: ({ add }) => { have.push({ full_name: add }); return { ok: true, repos: have }; },
    [`POST ${S}/detach`]: ({ force }) => (force ? { ok: true } : { ok: false, code: 'work_at_risk', risk: 'dirty', count: 1 }),
  });
  const heard = [], box = win.spot();
  win.NaotaTeamGithub.panel(box, { sid: () => 't1', brain: () => 'b1', current: () => have.map((r) => r.full_name), changed: (v) => heard.push(v) });
  await rest();
  await win.press(box, 'add', 'an/hai');
  assert.deepEqual(posts(win)[0], { key: `POST ${S}/repos`, params: { brain: 'b1', add: 'an/hai' } });
  assert.equal(heard[0].repos.length, 2);
  assert.equal(heard[0].icon.state, 'ready');
  await win.press(box, 'remove', 'an/web');
  assert.ok(box.querySelector('.gh-ask'), 'unsaved work is asked about on its row');
  await win.press(box, 'force', 'an/web');
  assert.equal(posts(win).pop().params.force, '1');
});

test('a project or an assistant saves the whole list of names, and a refusal shows', async () => {
  let names = ['an/web'];
  const win = load(), saved = [], heard = [], box = win.spot();
  win.NaotaTeamGithub.panel(box, {
    brain: () => 'b1', current: () => names, changed: (v) => heard.push(v),
    save: async (next) => { saved.push(next); if (next.length > 1) return { ok: false, error: 'kho hỏng' }; names = next; return { ok: true, repos: [] }; },
  });
  await rest();
  await win.press(box, 'add', 'an/hai');
  assert.deepEqual(saved[0], ['an/web', 'an/hai']);
  assert.ok(box.textContent.includes('kho hỏng'));
  await win.press(box, 'remove', 'an/web');
  assert.deepEqual(saved[1], []);
  assert.deepEqual(heard, [{ repos: [], icon: null }]);
  assert.equal(posts(win).length, 0);
});

test('a question handed in opens on its row', async () => {
  const win = load(), box = win.spot();
  win.NaotaTeamGithub.panel(box, { sid: () => 't1', brain: () => 'b1', current: () => ['an/web'], ask: { name: 'an/web', risk: 'unpushed', count: 2 } });
  await rest();
  assert.ok(box.querySelector('.gh-ask').textContent.includes('2'));
});

test('small doors: chip text, why a check failed, waiting repositories, logo', async () => {
  const win = load({ 'POST /github/session/s1/repos': { ok: false, error: 'hỏng' } });
  assert.equal(win.NaotaTeamGithub.chipText(['a/web', 'a/api'], 18), 'web +1');
  assert.equal(win.NaotaTeamGithub.chipText(['a/a-very-long-repository-name'], 10).length, 10);
  assert.equal(win.NaotaTeamGithub.chipText([], 18), '');
  assert.equal(win.NaotaGithubRepos.whyText({ ok: false, error: 'vì sao' }), 'vì sao');
  assert.equal(win.NaotaGithubRepos.whyText(null), 'Không gọi được máy chủ Naota.');
  assert.ok(win.NaotaGithubRepos.logo.includes('viewBox="0 0 24 24"'));
  assert.deepEqual(await win.NaotaGithubRepos.claimPending('s1'), []);
});

test('reading a failed status never says "not connected"', async () => {
  const win = load({ 'GET /github/status': { ok: true, auth_required: true } }), box = win.spot();
  win.NaotaTeamGithub.panel(box, { sid: () => 't1', brain: () => 'b1', current: () => [] });
  await rest();
  assert.ok(box.textContent.includes('Chưa kiểm được') && !box.textContent.includes('chưa được kết nối'));
});

run();
