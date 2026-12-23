// GitHub repos and /skill commands in a team chat (teams.js, github-page.js).
//
//     node tests/js/test_team_github_skill.js
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '..', '..');
const TM = require(path.join(ROOT, 'dashboard', 'teams.js'));
const SL = require(path.join(ROOT, 'dashboard', 'chat-slash.js'));
const vi = JSON.parse(fs.readFileSync(path.join(ROOT, 'dashboard', 'i18n', 'vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(ROOT, 'dashboard', 'i18n', 'en.json'), 'utf8'));
const teamsJs = fs.readFileSync(path.join(ROOT, 'dashboard', 'teams.js'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'dashboard', 'console.css'), 'utf8');

let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (cond || !extra ? '' : '  ' + extra));
  if (!cond) fails++;
}

// ───────────── /skill: which skill a typed message calls ─────────────
const known = ['viet-email', 'seo-audit'];
let c = TM.skillCall('/viet-email gửi khách sỉ', known);
check(
  '/skill at the start: the skill, and the words without the address',
  c && c.cmd === 'viet-email' && c.rest === 'gửi khách sỉ' && !c.mid,
  JSON.stringify(c),
);
c = TM.skillCall('Dùng /viet-email cho khách sỉ', known);
check(
  '/skill inside a sentence keeps the name in the words',
  c && c.cmd === 'viet-email' && c.rest === 'Dùng viet-email cho khách sỉ' && c.mid,
  JSON.stringify(c),
);
check('an unknown /word is plain text', TM.skillCall('/khong-co làm gì đó', known) === null);
check(
  'a path or a link is never a skill',
  TM.skillCall('xem https://a.vn/viet-email và /home/user/x', known) === null,
);
check(
  'the last skill named in a sentence wins',
  (TM.skillCall('Dùng /seo-audit rồi /viet-email nhé', known) || {}).cmd === 'viet-email',
);
check(
  'like the main chat, a skill at the start wins',
  (TM.skillCall('/seo-audit rồi /viet-email nhé', known) || {}).cmd === 'seo-audit',
);
check('no skills known: nothing is a skill', TM.skillCall('/viet-email', []) === null);

// The message carries the main chat's block, and the chat shows the owner's own words.
const sent = SL.buildSkillInvocation('viet-email', 'gửi khách sỉ', false);
const sp = TM.skillSplit(sent);
check(
  'the block of the main chat splits back into the skill and the words',
  sp.slug === 'viet-email' && sp.rest === 'gửi khách sỉ',
  JSON.stringify(sp),
);
check(
  'a message without a block is untouched',
  TM.skillSplit('chào cả nhóm').slug === '' &&
    TM.skillSplit('chào cả nhóm').rest === 'chào cả nhóm',
);
const html = TM.bodyHtml({ content: sent, meta: {}, ts: 1 }, true);
check(
  "the owner's bubble shows a /skill chip and the words, not the block",
  html.indexOf('doi-kynang-the') >= 0 &&
    html.indexOf('/viet-email') >= 0 &&
    html.indexOf('[SKILL') < 0 &&
    html.indexOf('gửi khách sỉ') >= 0,
  html,
);
check('a preview never shows the block', TM.plainPreview(sent, 80).indexOf('SKILL') < 0);
check(
  'copying the message copies the words',
  TM.copyTextOf({ author_kind: 'owner', content: sent }) === 'gửi khách sỉ',
);
check(
  'the server reads the same block (team_context.SKILL_MARK)',
  /\[SKILL:\\s\*\(\[\\w-\]\+\)/.test(
    fs.readFileSync(path.join(ROOT, 'server', 'team_context.py'), 'utf8'),
  ),
);

// ───────────── composer wiring ─────────────
check('the + menu has GitHub repo', teamsJs.indexOf('data-plus-github="1"') >= 0);
check(
  'the composer lists skills when typing /',
  teamsJs.indexOf('suggestSkills(inputEl, boxEl, token)') >= 0 && teamsJs.indexOf('data-skill="') >= 0,
);
check(
  'a /skill message is sent as the skill block',
  teamsJs.indexOf('SLASH.buildSkillInvocation(skillUse.cmd, textVal, skillUse.mid)') >= 0,
);
['teams.gh_attach', 'teams.gh_how', 'teams.skill_used'].forEach(function (k) {
  check('key ' + k + ' in vi and en', !!vi[k] && !!en[k]);
});
check(
  'the chip and the picker have styles',
  css.indexOf('.tm-chip-gh') >= 0 &&
    css.indexOf('.doi-kynang-the') >= 0 &&
    css.indexOf('.doi-gh-noi') >= 0,
);

// The picker itself: tests/js/test_github_page.js.
check(
  'the team repo chip has an X like the folder chip',
  /class="tm-chip-x" data-gh-remove="1"/.test(teamsJs) &&
    /if \(data\.ghRemove\) return unlinkTeamRepos\(\);/.test(teamsJs),
);
check(
  'a repo with unsaved work opens the picker on the question instead of failing silently',
  /stopFn\.d\.code === 'work_at_risk'\)\s*showGithubPanel\(\{ name: stopFn\.name, risk: stopFn\.d\.risk, count: stopFn\.d\.count \}\)/.test(
    teamsJs,
  ),
);

console.log(fails ? '\nĐỎ: ' + fails : '\nXANH');
process.exit(fails ? 1 : 0);
