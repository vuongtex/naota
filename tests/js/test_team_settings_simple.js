// 2026-11-12: the Team tab keeps in view only what an owner decides for a team (dashboard/teams.js teamTabHtml).
//
//     node tests/js/test_team_settings_simple.js
//
// First step: a customer found the team settings crowded with numbers and wanted them centred on the goal.
// Acceptance, usage, limits, fine-grained rights and the reply log moved into an Advanced section that starts
// closed; none of it was dropped.
//
// Second step, 17/11/2026: the owner judged even that too much, since nobody touches those values, and found the
// Save buttons badly placed. The tab no longer has Advanced at all (the server applies its own defaults), each
// field saves on its own without a Save button, and Archive and Delete sit apart at the bottom.
'use strict';
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..', '..');
const vi = JSON.parse(fs.readFileSync(path.join(root, 'dashboard', 'i18n', 'vi.json'), 'utf8'));
const en = JSON.parse(fs.readFileSync(path.join(root, 'dashboard', 'i18n', 'en.json'), 'utf8'));
const TM = require(path.join(root, 'dashboard', 'teams.js'));

let fails = 0;
function check(name, cond, extra) {
  console.log(
    (cond ? 'ok   ' : 'FAIL ') +
      name +
      (cond || extra === undefined ? '' : '  ' + String(extra).slice(0, 500)),
  );
  if (!cond) fails++;
}
function T(k) {
  return String(vi[k])
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const team = {
  id: 'tm_x',
  team_id: 'tm_x',
  name: 'Shop',
  description: 'Sells online',
  status: 'active',
  leader_key: 'a',
  members: [
    { agent_key: 'a', slug: 'a', name: 'A', status: 'active' },
    { agent_key: 'b', slug: 'b', name: 'B', status: 'active' },
  ],
  caps: {
    task_turns: null,
    task_steps: null,
    help_depth: 2,
    daily_turns: 100,
    mentions: 3,
    busy_wait_s: 1800,
    judge_daily: 40,
    volunteer_k: 1,
    judge_off_batch: 1,
    reply_parallel: 1,
    auto_jobs: 5,
    running_jobs: 3,
    no_progress: 2,
  },
  usage: { today: 7, cap: 100 },
  authority: { authority: null, caps: {}, effective_caps: {}, limits: [] },
  mandate: null,
  work_mode: 'gated',
  quality_policy: { enabled: false, limit_migration: 'retain' },
  quality_usage: { attempts: 0, money: {}, coverage: {} },
};

const html = TM.teamTabHtml(team, [], {});
const head = (k) => html.indexOf('class="doi-qhead">' + T(k));
const count = (h, re) => (h.match(re) || []).length;

check(
  'no Advanced section any more',
  !html.includes('doi-nangcao') && !html.includes(T('teams.advanced')),
);
check(
  'in view: members, the goal, how far the deputy decides, outside actions, the team',
  html.includes(T('teams.tab_members')) &&
    html.includes(T('teams.md.title')) &&
    html.includes(T('teams.level_title')) &&
    html.includes(T('teams.tab_team')) &&
    /class="tm-pin-toggle"/.test(html),
  html.slice(0, 300),
);
check(
  'the goal comes right after the members, before the other choices',
  // Find each section by its heading (class doi-qhead), not by the bare words: a short title such as
  // the team one can also turn up inside a member's role or an option label higher up.
  head('teams.tab_members') !== -1 &&
    head('teams.tab_members') < head('teams.md.title') &&
    head('teams.md.title') < head('teams.level_title') &&
    head('teams.level_title') < head('teams.tab_team'),
  [head('teams.tab_members'), head('teams.md.title'), head('teams.level_title'), head('teams.tab_team')].join(','),
);
check(
  'no usage line, no limit numbers, no acceptance form, no detailed rights, no reply log',
  !html.includes('class="doi-usage"') &&
    !html.includes('tm-cap-') &&
    !html.includes('doi-quality-phieu') &&
    !html.includes(T('teams.auth.title')) &&
    !html.includes(T('teams.caps')),
);
// The two switches on each member row grow with the team, so they are counted apart from the team's own choices.
const perMember = count(html, /class="tm-(rs|managed)-toggle"/g);
const own = count(html, /<(input|select|textarea)\b/g) - perMember;
check(
  "9 inputs of the team's own (3 levels, 2 outside-action choices, pin, name, description, pause)",
  own === 9,
  own + ' + ' + perMember + ' per member',
);
check(
  'no Save button: name and description save themselves',
  !html.includes('doi-luu') &&
    /name="tm-set-name" data-team-field="name"/.test(html) &&
    /name="tm-set-desc" data-team-field="description"/.test(html),
);
check(
  "pause is one switch that reads the team's state",
  /class="tm-pause-toggle"/.test(html) &&
    /class="tm-pause-toggle" checked/.test(
      TM.teamTabHtml(Object.assign({}, team, { status: 'paused' }), [], {}),
    ) &&
    !html.includes('name="tm-status"'),
);
const zone = html.indexOf('doi-nguy-zone');
check(
  'Archive and Delete stand apart at the very end, in the danger zone',
  zone > html.indexOf(T('teams.tab_team')) &&
    html.slice(zone).includes('data-team-archive') &&
    html.slice(zone).includes('data-delete-team') &&
    html.indexOf('data-delete-team') > zone,
);
const arch = TM.teamTabHtml(Object.assign({}, team, { status: 'archived' }), [], {});
check(
  'an archived team offers Restore instead of Archive, and its fields are read only',
  arch.includes('data-team-unarchive') &&
    !arch.includes('data-team-archive') &&
    /name="tm-set-name"[^>]*disabled/.test(arch) &&
    /class="tm-pause-toggle"[^>]*disabled/.test(arch),
);
check(
  'the new words exist in both languages',
  ['teams.pause_team', 'teams.danger_zone', 'teams.archive_team', 'teams.unarchive_team'].every(
    (k) => vi[k] && en[k],
  ),
);
const capped = TM.replyStatusHtml(
  { replies: [{ agent_key: 'b', status: 'error', reason: 'cap' }] },
  { members: team.members },
);
check(
  'a blocked reply no longer offers to open limit numbers that are gone, Try again stays',
  capped.includes('doi-replies') && !/data-reply-act="limits"/.test(capped),
  capped.slice(0, 400),
);

process.exit(fails ? 1 : 0);
