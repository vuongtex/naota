// the-muc-tieu section 8: the card in the chat.
'use strict';

const assert = require('assert');
const path = require('path');
const { page, test, run } = require('./_goal_dom.js');
const createCards = require(path.join(__dirname, '..', '..', 'dashboard', 'chat-resonance.js'));

const GOAL = {
  goal_id: 'g_1', revision: 2, status: 'active', run_state: 'waiting', block_reason: 'scheduled', paused: false,
  understanding: 'a report', assumptions: ['monthly'], constraints: ['short'], targets: [], open_questions: [],
  directives: [{ field: 'deadline', key: '', text: 'before Friday' }, { field: 'guard', key: 'gd1', text: 'keep it' }],
  criteria: [{ id: 'c1', description: 'has numbers', evaluator: 'artifact_contract', verdict: 'not_met', reason: 'missing: Revenue' },
    { id: 'c2', description: 'I like it', evaluator: 'human_confirmation', verdict: 'unknown', reason: 'waiting' }],
  fit: 'confirmed', artifact_ref: '', deliverable: 'out/report.md', calls_used: 1, budget_calls: 6,
  scope: { status: 'none' }, learning: null, team: null, experiments: [],
  next_wake: { at: 50, code: 'action_recovery' }, observe: { state: 'none' }, wakes_recent: [], source_drift: null, timeline: [],
};
const goal = (more) => ({ ...GOAL, ...more });
const has = (html, ...parts) => parts.forEach((part) => assert.ok(html.includes(part), part + '\nnot in ' + html));
const not = (html, ...parts) => parts.forEach((part) => assert.ok(!html.includes(part), part + '\nin ' + html));

function setup(server) {
  const live = { goal: goal() };
  const win = page(server || (async (call) => (call.method === 'GET' ? { ok: true, goal: live.goal }
    : call.url.includes('/lessons/') ? { ok: true } : { ok: true, status: 'paused', goal: live.goal })));
  const cards = createCards(win);
  const say = (id = 'g_1') => {
    const el = win.add('<div class="bubble">hello</div>');
    cards.ve(el, { goal_id: id, revision: 1 });
    return el;
  };
  return { win, cards, live, say, card: (el) => el.querySelector('.rs-card') };
}
const { cards } = setup();
const full = (more) => cards.viewHtml(goal(more), '', { open: true });
const small = (more) => cards.viewHtml(goal(more), '');

test('the L3-17 marks: broken ones vanish, others stay, plain text is untouched', () => {
  const mark = '<!-- NAOTA_RESONANCE: {"goal_id": "g_1", "revision": 2, "report": "outbox:41"} -->';
  assert.deepStrictEqual(cards.tach('Done.\n' + mark), { clean: 'Done.', cards: [{ goal_id: 'g_1', revision: 2, report: 'outbox:41' }] });
  for (const bad of ['<!-- NAOTA_RESONANCE: {oops} -->', '<!-- NAOTA_RESONANCE: {"revision": 1} -->', '<!-- NAOTA_RESONANCE: null -->']) {
    assert.deepStrictEqual(cards.tach('a ' + bad), { clean: 'a', cards: [] });
  }
  assert.strictEqual(cards.tach('a\n<!-- NAOTA_RESONANCE: {"goal\nb').clean, 'a\n\nb');
  const other = '<!-- NAOTA_VIEC: {"x": 1} -->';
  assert.strictEqual(cards.tach('<!-- NAOTA_RESONANCE: {bad ' + other).clean, other);
  assert.strictEqual(cards.tach('text ' + other + ' \n\n').clean, 'text ' + other + ' \n\n');
  assert.strictEqual(cards.tach(null).clean, '');
});

test('the s8 every state has a word and no bare code gets out', () => {
  const key = (more) => cards.stateKey(goal(more));
  for (const status of ['succeeded', 'cancelled', 'failed']) assert.strictEqual(key({ status, paused: true }), 'resonance.st_' + status);
  assert.strictEqual(key({ paused: true, block_reason: 'budget' }), 'resonance.st_paused');
  for (const code of ('human_confirmation fit_rejected guard guard_unknown budget discovery_done healthy scheduled feature_off '
    + 'engine_blocked unassigned agent_off agent_missing agent_retired agent_changed agent_unknown stalled source_drift handoff '
    + 'scope_pending scope_denied grant_revoked grant_missing path_rejected publish_settling prepare_error review_pending '
    + 'review_changes review_retry review_rounds review_unknown review_input review_engine budget_maker budget_reviewer '
    + 'reviewer_off reviewer_missing reviewer_retired').split(' ')) {
    assert.strictEqual(key({ block_reason: code }), 'resonance.st_' + code);
  }
  assert.strictEqual(key({ block_reason: 'engine_build' }), 'resonance.st_engine_blocked');
  assert.strictEqual(key({ block_reason: '', run_state: 'running' }), 'resonance.st_running');
  assert.strictEqual(key({ block_reason: 'odd_code', run_state: 'blocked' }), 'resonance.st_blocked');
  assert.strictEqual(key({ block_reason: 'timeout' }), 'resonance.st_working');
});

test('the s8 the full card, part by part', () => {
  const html = full({
    source_drift: { path: 'out/report.md', since: 7 }, observe: { state: 'on', next_at: 9 },
    wakes_recent: [{ at: 1, codes: ['created'], model_calls: 1 }, { at: 2, codes: ['mystery', 'review'], model_calls: 0 }],
    timeline: [{ kind: 'work', status: 'failed', at: 3, error_code: 'timeout' }, { kind: 'publish', status: 'uncertain', at: 4 }],
  });
  has(html, '<div class="rs-card" data-goal="g_1"', '<span class="rs-title">resonance.card_title</span>',
    '<span class="rs-state rs-active">resonance.st_scheduled</span>', '<div class="rs-understanding">a report</div>',
    '<li class="rs-crit rs-v-not_met"><span class="rs-v">resonance.v_not_met</span> has numbers <span class="rs-reason">(missing: Revenue)</span>',
    '<code class="rs-path">out/report.md</code>', '<div class="rs-label">resonance.assumptions</div>', 'monthly',
    '<li class="rs-dir">resonance.dir_deadline{text=before Friday}', 'data-field="guard" data-key="gd1"', 'class="rs-act rs-drop" data-act="drop"',
    'resonance.next_wake{at=T50} (resonance.wake.recovery)', '<div class="rs-warn">resonance.drift{path=out/report.md,at=T50}</div>',
    '<div class="rs-line rs-muted">resonance.observe_on{at=T9}</div>', 'resonance.budget{used=1,total=6}',
    '<span class="rs-fit">resonance.fit_confirmed</span>', 'btn_fit_no', 'btn_pause', 'rs-act rs-danger" data-act="cancel"',
    'resonance.details{rev=2}', 'T3 resonance.kind_work: failed (timeout)', 'T4 resonance.kind_publish: uncertain');
  not(html, 'btn_fit_ok', 'btn_resume', 'btn_reopen', 'btn_out_ok', 'mystery', 'rs-scope', 'rs-team', 'rs-learn');
  assert.ok(html.indexOf('T2 · resonance.wake.review · resonance.wake_no_model')
    < html.indexOf('T1 · resonance.wake.created · resonance.wake_model'));
  has(full({ understanding: '', fit: 'unknown', paused: true, observe: { state: 'lost' } }), 'resonance.no_understanding',
    'rs-act rs-primary" data-act="fit_ok"', 'btn_resume', 'resonance.observe_lost');
  not(full({ paused: true }), 'next_wake', 'btn_pause');
  has(full({ block_reason: 'guard', run_state: 'blocked' }), 'btn_reopen');
  has(full({ artifact_ref: 'abc' }), 'data-act="out_ok" data-crit="c2"', 'data-art="abc"');
});

test('the s8 a closed goal offers nothing to press but its history', () => {
  const html = full({ status: 'succeeded', artifact_ref: 'abc', scope: { status: 'granted' }, learning: { status: 'active' }, team: {} });
  has(html, 'class="rs-card rs-done"', 'rs-details', 'btn_collapse');
  not(html, 'rs-act"', 'rs-act ', 'resonance.directives', 'rs-scope', 'next_wake');
});

test('the s8 write permission', () => {
  const scope = (more, rest) => full({ scope: { path: 'out/a.md', budget: 3, ...more }, ...rest });
  has(scope({ status: 'granted' }), 'a4_scope_granted{path=<code class="rs-path">out/a.md</code>,budget=6}', 'btn_revoke_grant', '<div class="rs-scope">');
  const ask = { request_id: 'q1', path: 'out/a.md', submission_id: 's1', sha256: 'ff', bytes: 1536 };
  has(scope({ status: 'pending', request: ask }), 'rs-scope rs-warn', 'a4_scope_ask{path=<code class="rs-path">out/a.md</code>}', `a4_scope_draft{kb=${(1.5).toLocaleString()}}`,
    'data-path="out/a.md" data-request="q1" data-draft="s1" data-sha="ff"', 'btn_deny_scope', 'btn_preview');
  not(scope({ status: 'pending', request: { request_id: 'q1', path: 'x' } }), 'btn_preview', 'a4_scope_draft');
  has(scope({ status: 'revoked' }), 'a4_scope_revoked');
  has(scope({ status: 'denied' }), 'a4_scope_denied');
  has(scope({ status: 'pending' }), 'a4_scope_missing');
  has(scope({ status: 'granted', drafts_waiting: 2, draft_conflict: true }), 'a4_drafts_waiting{n=2}', 'a4_draft_conflict');
  not(scope({ status: 'unknown' }), 'rs-scope');
});

test('the s8 the old reviewer and the way of working', () => {
  const team = (value) => full({ team: value });
  has(team({ legacy: true }), 'a5_legacy');
  has(team({ detached: { by: 'host:review_removed' } }), 'rs-review-removed', 'a5_removed_line');
  has(team({ detached: { by: 'owner:owner' } }), 'a5_detached_line');
  has(team({ maker: { slug: 'Ann' }, reviewer: { slug: 'Bob' } }), 'a5_team{maker=Ann,reviewer=Bob}', 'btn_team_detach');
  const learn = (value) => full({ learning: value });
  has(learn({ status: 'trial_pending', lesson_id: 'l1' }), 'a3_learn_pending', 'data-lesson="l1"', 'btn_lesson_dismiss');
  has(learn({ status: 'trialing', lesson_id: 'l1' }), 'a3_learn_trialing', 'btn_lesson_dismiss');
  has(learn({ status: 'active', to: 'v2' }), 'a3_learn_active{to=v2}', 'btn_revert_method');
  has(learn({ status: 'rejected', to: 'v1' }), 'a3_learn_kept{to=v1}');
  has(learn({ status: 'skipped', reason: 'no_holdout' }), 'a3_learn_skipped', 'a3_skip_no_holdout');
  has(learn({ status: 'skipped', reason: 'strange' }), 'a3_skip_other');
  has(learn({ status: 'dismissed' }), 'a3_learn_dismissed');
  has(learn({ status: 'revoked' }), 'a3_learn_revoked');
  not(learn({ status: 'constructor' }), 'rs-learn');
});

test('the s8 folded unless the owner has something to answer', () => {
  const html = small({ understanding: 'x' });
  has(html, 'rs-fit-ok', 'rs-understanding rs-clamp', 'rs-gon-foot', 'aria-expanded="false"', 'btn_expand', 'budget{');
  not(html, 'rs-state-warn', 'resonance.criteria');
  for (const more of [{ fit: 'unknown' }, { fit: 'rejected' }, { source_drift: { path: 'x', since: 1 } }, { artifact_ref: 'abc' },
    { scope: { status: 'pending', request: { request_id: 'q', path: 'x' } } }]) {
    has(small(more), 'resonance.criteria');
    not(small(more), 'rs-tog');
    not(small({ ...more, status: 'succeeded' }), 'resonance.criteria');
  }
  for (const more of [{ paused: true }, { run_state: 'blocked', block_reason: 'budget' }, { observe: { state: 'lost' } }, { block_reason: 'stalled' }]) {
    has(small(more), 'rs-state-warn');
  }
  for (const code of ['healthy', 'scheduled', 'discovery_done', '']) not(small({ block_reason: code }), 'rs-state-warn');
  has(small({ paused: true }), 'btn_resume');
  has(small({ run_state: 'blocked', block_reason: 'guard' }), 'btn_reopen');
  has(small({ observe: { state: 'lost' } }), '<div class="rs-warn">resonance.observe_lost</div>');
});

test('the L3-16 every text from the server is cleaned', () => {
  const evil = '"><img src=x onerror=alert(1)>\'';
  const html = full({
    goal_id: evil, revision: evil, status: 'active', understanding: evil, assumptions: [evil], deliverable: evil, artifact_ref: evil,
    directives: [{ field: 'target', key: evil, text: evil }, { field: evil, key: evil, text: evil }],
    criteria: [{ id: evil, description: evil, evaluator: 'human_confirmation', verdict: 'unknown', reason: evil }],
    scope: { status: 'pending', path: evil, request: { request_id: evil, path: evil, submission_id: evil, sha256: evil } },
    team: { maker: { slug: evil }, reviewer: { slug: evil } }, learning: { status: 'trialing', to: evil, lesson_id: evil, reason: evil },
    source_drift: { path: evil, since: evil }, next_wake: { at: 1, code: evil }, calls_used: evil,
    timeline: [{ kind: evil, status: evil, at: evil, error_code: evil }], wakes_recent: [{ at: evil, codes: [evil] }],
  });
  not(html, '<img', "onerror=alert(1)>'");
  has(cards.viewHtml(goal(), evil), '&lt;img');
  setup().win.add(html);                        // parses with every tag closed
});

test('the L3-18 fifty reports of one goal: one request, each card drawn once', async () => {
  const { win, say, card } = setup();
  const said = Array.from({ length: 50 }, () => say());
  has(card(said[0]).innerHTML, 'resonance.loading', 'rs-note pg-loading');
  await win.rest();
  assert.strictEqual(win.sent.length, 1);
  assert.strictEqual(win.sent[0].url, '/goals/g_1?brain=b1');
  said.forEach((el) => assert.strictEqual(card(el).writes, 2));        // loading, then the card
  said.slice(0, 49).forEach((el) => {
    assert.ok(card(el).classList.contains('rs-old'));
    has(card(el).innerHTML, 'see_latest');
    not(card(el).innerHTML, '<button');
  });
  assert.ok(!card(said[49]).classList.contains('rs-old'));
  cards.ve(said[0], { goal_id: 'g_1' });
  assert.strictEqual(said[0].querySelectorAll('.rs-card').length, 1);
  say('g_2');
  await win.rest();
  assert.strictEqual(win.sent.length, 2);
});

test('the L3-19 another brain while loading', async () => {
  const waiting = [];
  const { win, say, card } = setup((call) => new Promise((done) => { waiting.push([call, done]); }));
  const el = say();
  win.brainName = 'b2';
  const other = say();
  await win.rest();
  assert.deepStrictEqual(waiting.map(([call]) => call.url), ['/goals/g_1?brain=b1', '/goals/g_1?brain=b2']);
  waiting[0][1]({ goal: goal({ understanding: 'from b1' }) });
  await win.rest();
  has(card(el).innerHTML, 'resonance.loading');
  waiting[1][1]({ goal: goal({ understanding: 'from b2' }) });
  await win.rest();
  has(card(other).innerHTML, 'from b2');
});

test('the L3-19 a click never settles for a request already under way', async () => {
  let slow = null;
  let n = 0;
  const { win, say, card } = setup(async (call) => {
    if (call.method === 'POST') return { ok: true, status: 'done' };
    n += 1;
    if (n === 2) return new Promise((done) => { slow = done; });
    return { goal: goal({ understanding: 'read ' + n }) };
  });
  const el = say();
  await win.rest();
  await win.click(card(el).querySelector('.rs-tog'));
  say();                                         // a new report asks for the goal and is slow
  await win.click(card(el).querySelector('[data-act="cancel"]') || win.body.querySelectorAll('.rs-tog')[0]);
  const last = win.body.querySelectorAll('.rs-card').pop();
  if (!last.querySelector('[data-act="cancel"]') && last.querySelector('.rs-tog')) await win.click(last.querySelector('.rs-tog'));
  slow({ goal: goal({ understanding: 'too late' }) });
  await win.rest();
  not(win.body.querySelectorAll('.rs-card').map((c) => c.innerHTML).join(''), 'too late');
  has(last.innerHTML, 'read 3');
});

test('the s8 clicks send what the card shows', async () => {
  const { win, live, say, card } = setup();
  live.goal = goal({ artifact_ref: 'abc', fit: 'unknown', learning: { status: 'trialing', lesson_id: 'l 1' }, team: { maker: { slug: 'A' } },
    scope: { status: 'pending', request: { request_id: 'q1', path: 'p.md', submission_id: 's1', sha256: 'ff' } } });
  const el = card(say());
  await win.rest();
  live.goal = goal({ ...live.goal, revision: 3 });
  const press = async (act, more = '') => {
    win.sent.length = 0;
    el.setAttribute('data-rev', 2);
    await win.click(el.querySelector(`[data-act="${act}"]${more}`));
    const { url, body } = win.sent[0];
    if (body.idempotency_key) { assert.ok(body.idempotency_key.length > 8); body.idempotency_key = 'k'; }
    return [url, body];
  };
  const k = { expected_revision: 2, idempotency_key: 'k' };
  assert.deepStrictEqual(await press('out_ok'), ['/goals/g_1/feedback?brain=b1',
    { kind: 'outcome_accepted', criterion_id: 'c2', artifact_ref: 'abc', ...k }]);
  assert.deepStrictEqual(await press('fit_ok'), ['/goals/g_1/feedback?brain=b1', { kind: 'goal_fit_confirmed', ...k }]);
  assert.deepStrictEqual(await press('drop', '[data-key="gd1"]'), ['/goals/g_1/commands?brain=b1',
    { command: 'drop_directive', field: 'guard', key: 'gd1', ...k }]);
  assert.deepStrictEqual(await press('approve_scope'), ['/goals/g_1/commands?brain=b1',
    { command: 'approve_scope', request_id: 'q1', path: 'p.md', submission_id: 's1', sha256: 'ff', ...k }]);
  assert.deepStrictEqual(await press('pause'), ['/goals/g_1/commands?brain=b1', { command: 'pause', ...k }]);
  assert.deepStrictEqual(await press('lesson'), ['/resonance/lessons/l%201/decision?brain=b1', { action: 'dismiss' }]);
  assert.strictEqual(win.sent[1].method, 'GET');               // no goal in that answer: read it again
  win.asked.length = 0;
  await press('cancel');
  await press('team_detach');
  assert.deepStrictEqual(win.asked, ['resonance.cancel_confirm', 'resonance.a5_detach_confirm']);
  win.answerConfirm = false;
  win.sent.length = 0;
  await win.click(el.querySelector('[data-act="cancel"]'));
  assert.strictEqual(win.sent.length, 0);
});

test('the s8 the note after each answer', async () => {
  let answer;
  const { win, live, say, card } = setup(async (call) => (call.method === 'GET' ? { goal: live0 } : answer));
  const live0 = goal({ artifact_ref: 'abc', fit: 'unknown', scope: { status: 'pending', request: { request_id: 'q', path: 'p' } } });
  assert.ok(live);
  const el = card(say());
  await win.rest();
  const note = async (act, given) => {
    answer = given;
    await win.click(el.querySelector(`[data-act="${act}"]`));
    const region = el.querySelector('.rs-note');
    if (region) assert.strictEqual(region.getAttribute('role'), 'status');
    return region ? region.textContent : '';
  };
  const good = (more) => [200, { ok: true, goal: live0, ...more }];
  assert.strictEqual(await note('pause', [409, { ok: false, error: 'x', goal: live0 }]), 'resonance.changed');
  assert.strictEqual(await note('pause', [400, { ok: false, error: 'Not possible' }]), 'Not possible');
  assert.strictEqual(await note('pause', [500, undefined]), 'resonance.failed');
  assert.strictEqual(await note('pause', good({ ok: false, reason: 'Out of calls' })), 'Out of calls');
  assert.strictEqual(await note('pause', good()), '');
  assert.strictEqual(await note('fit_no', good()), 'resonance.fit_no_hint');
  assert.strictEqual(await note('out_no', good()), 'resonance.out_no_hint');
  assert.strictEqual(await note('out_ok', good()), 'resonance.out_ok_hint');
  for (const [publish, key] of [[undefined, 'a4_approved'], ['none', 'a4_approved'], ['succeeded', 'a4_approved_draft'],
    ['same', 'a4_approved_draft'], ['conflict', 'a4_approved_draft_conflict'], ['held', 'a4_approved_draft_pending'],
    ['uncertain', 'a4_approved_draft_pending']]) {
    assert.strictEqual(await note('approve_scope', good({ publish })), 'resonance.' + key);
  }
});

test('the L3-20 one key per click, kept when the same click is sent again', async () => {
  let down = true;
  const { win, say, card } = setup(async (call) => {
    if (call.method === 'GET') return { goal: goal({ fit: 'unknown' }) };
    if (down) return new Error('Failed to fetch');
    return { ok: true, goal: goal({ fit: 'unknown' }) };
  });
  const el = card(say());
  await win.rest();
  const pause = () => el.querySelector('[data-act="pause"]');
  const first = win.click(pause());
  assert.ok(el.querySelectorAll('button').every((b) => b.disabled));
  await first;
  assert.strictEqual(el.querySelector('.rs-note').textContent, 'resonance.failed');
  not(el.innerHTML, 'Failed to fetch');
  assert.ok(el.querySelectorAll('button').every((b) => !b.disabled));
  down = false;
  await win.click(pause());
  await win.click(pause());
  const keys = win.sent.filter((c) => c.method === 'POST').map((c) => c.body.idempotency_key);
  assert.strictEqual(keys[0], keys[1]);
  assert.notStrictEqual(keys[1], keys[2]);
});

test('the L3-20 a double click is one click', async () => {
  const { win, say, card } = setup();
  const el = card(say());
  await win.rest();
  await win.click(el.querySelector('.rs-tog'));
  const button = el.querySelector('[data-act="pause"]');
  await Promise.all([win.click(button), win.click(button)]);
  assert.strictEqual(win.sent.filter((c) => c.method === 'POST').length, 1);
});

test('the L3-21 a card opened by hand stays open; opening sends nothing', async () => {
  const { win, say, card } = setup();
  const el = card(say());
  await win.rest();
  await win.click(el.querySelector('.rs-tog'));
  assert.strictEqual(win.sent.length, 1);
  has(el.innerHTML, 'resonance.criteria', 'btn_collapse');
  assert.ok(win.active.classList.contains('rs-tog'));
  await win.click(el.querySelector('[data-act="pause"]'));
  has(el.innerHTML, 'resonance.criteria');
  await win.click(el.querySelector('.rs-tog'));
  not(el.innerHTML, 'resonance.criteria');
});

test('the s10 the keyboard stays on the card after it is drawn again', async () => {
  const { win, live, say, card } = setup();
  live.goal = goal({ fit: 'unknown' });
  const el = card(say());
  await win.rest();
  await win.click(el.querySelector('[data-act="drop"][data-key="gd1"]'));
  assert.strictEqual(win.active.getAttribute('data-key'), 'gd1');
  live.goal = goal({ status: 'cancelled' });
  await win.click(el.querySelector('[data-act="cancel"]'));
  assert.ok(el.contains(win.active));
});

test('the L3-22 the side panel neither takes the newest place nor the note', async () => {
  const { win, cards: mine, say, card } = setup();
  const el = card(say());
  await win.rest();
  const side = win.add(mine.viewHtml(goal(), '', { open: true, panel: true })).querySelector('.rs-card');
  assert.ok(side.classList.contains('rsa-card'));
  has(side.innerHTML || side.parentNode.innerHTML, 'resonance.criteria');
  has(side.parentNode.innerHTML, 'btn_collapse');
  await win.click(el.querySelector('.rs-tog'));
  assert.ok(!el.classList.contains('rs-old'));
  await win.click(el.querySelector('[data-act="fit_no"]'));
  assert.strictEqual(el.querySelector('.rs-note').textContent, 'resonance.fit_no_hint');
  assert.strictEqual(side.querySelector('.rs-note'), null);
  assert.ok(side.classList.contains('rsa-card') && side.writes > 1);     // it changed as well
  await win.click(side.querySelector('[data-act="fit_no"]'));
  assert.strictEqual(side.querySelector('.rs-note').textContent, 'resonance.fit_no_hint');
});

test('the L3-23 a card that cannot be loaded leaves the message alone', async () => {
  for (const answer of [[404, { ok: false, error: 'x' }], new Error('offline'), [200, undefined]]) {
    const { win, say, card } = setup(async () => answer);
    const el = say();
    await win.rest();
    has(card(el).innerHTML, 'resonance.unavailable');
    assert.ok(el.textContent.startsWith('hello'));
  }
});

test('the L3-24 no reaction row of its own', () => not(full() + small(), 'react', 'useful'));

test('the s8 preview of a draft opens and closes', async () => {
  const waiting = goal({ scope: { status: 'pending', request: { request_id: 'q', path: 'p', submission_id: 's/1' } } });
  const { win, say, card } = setup(async (call) => (call.url.includes('/drafts/') ? { ok: true, content: '<b>draft</b>' } : { goal: waiting }));
  const el = card(say());
  await win.rest();
  await win.click(el.querySelector('[data-act="preview"]'));
  assert.strictEqual(win.sent[1].url, '/goals/g_1/drafts/s%2F1?brain=b1');
  assert.strictEqual(el.querySelector('pre.rs-preview').textContent, '<b>draft</b>');
  await win.click(el.querySelector('[data-act="preview"]'));
  assert.strictEqual(el.querySelector('pre.rs-preview'), null);
});

const at = (path) => '<code class="rs-path">' + path + '</code>';
const headOf = (html) => html.slice(html.indexOf('<div class="rs-head">'), html.indexOf('</div>'));

test('N7 the folded card: first line and foot', () => {
  has(headOf(small()), 'resonance.st_scheduled</span> <span class="rs-fit-ok">resonance.fit_confirmed</span>');
  not(small({ status: 'succeeded' }) + full(), 'rs-fit-ok');
  has(small(), '<div class="rs-gon-foot"><span class="rs-muted">resonance.next_wake{at=T50} · resonance.budget{used=1,total=6}</span>'
    + '<button type="button" class="rs-tog"');
  not(small(), 'wake.recovery');
  has(small({ budget_calls: 0 }), '<span class="rs-muted">resonance.next_wake{at=T50}</span>');
  has(small({ paused: true }), 'total=6}</span><button type="button" class="rs-act rs-primary" data-act="resume">');
  has(small({ run_state: 'blocked', block_reason: 'guard' }), 'class="rs-act rs-primary" data-act="reopen"');
  not(small({ run_state: 'blocked', block_reason: 'guard_unknown' }) + full({ block_reason: 'guard_unknown' }), 'btn_reopen');
});

test('N7 times are written whole, the way the viewer reads them', () => {
  const { win } = setup();
  win.time = undefined;
  const html = createCards(win).viewHtml(goal({ next_wake: { at: 1800000000, code: 'review' } }));
  has(html, `next_wake{at=${new Date(1800000000 * 1000).toLocaleString()}}`);
});

test('N7 write permission: the path everywhere, gaps, and drafts on their own lines', () => {
  const scope = (more) => full({ budget_calls: 4, scope: { path: 'a&b.md', ...more } });
  has(scope({ status: 'granted' }), `a4_scope_granted{path=${at('a&amp;b.md')},budget=4} <button`);
  has(scope({ status: 'revoked' }), `a4_scope_revoked{path=${at('a&amp;b.md')}}`);
  has(scope({ status: 'denied' }), `a4_scope_denied{path=${at('a&amp;b.md')}}`);
  has(scope({ status: 'grant_missing', path: '' }), `a4_scope_missing{path=${at('out/report.md')}}`);
  const ask = { request_id: 'q', path: 'x.md', submission_id: 's', sha256: 'f', bytes: 2048 };
  has(scope({ status: 'pending', request: ask }), `a4_scope_ask{path=${at('x.md')}} resonance.a4_scope_draft{kb=2} <span class="rs-btns"><button`);
  has(scope({ status: 'granted', drafts_waiting: 2, draft_conflict: true }),
    '</button></div><div class="rs-line rs-muted">resonance.a4_drafts_waiting{n=2}</div><div class="rs-warn">resonance.a4_draft_conflict</div>');
});

test('N7 a file changed outside: the time is that of the next look', () => {
  const drift = { source_drift: { path: 'p', since: 7 } };
  has(full(drift), 'resonance.drift{path=p,at=T50}');
  has(full({ ...drift, next_wake: null }), 'resonance.drift{path=p,at=}');
});

test('N7 result, approval buttons, way of working', () => {
  has(full(), `<span class="rs-label">resonance.deliverable</span> ${at('out/report.md')}`);
  has(full({ artifact_ref: 'abc' }), '(waiting)</span> <span class="rs-btns"><button type="button" class="rs-act" data-act="out_ok"');
  has(full({ learning: { status: 'active', to: 'work.v2', to_label: 'Table first' } }), 'a3_learn_active{to=Table first} <button');
  has(full({ learning: { status: 'active', to: 'work.v2' } }), 'a3_learn_active{to=work.v2} <button');
});

test('N7 a finished card opened by hand folds from its row of actions', () => {
  has(full({ status: 'succeeded' }), '<div class="rs-actions"><button type="button" class="rs-tog" aria-expanded="true">');
  not(full({ status: 'succeeded' }), 'rs-gon-foot');
});

test('N7 history lines', () => {
  const html = full({ timeline: [{ kind: 'work', status: 'succeeded', at: 3 }],
    wakes_recent: [{ at: 1, codes: ['feedback', 'review'], model_calls: 1 }, { at: 2, codes: [], kind: 'observe' }, { at: 4, codes: [], kind: 'work' }] });
  has(html, '<ul class="rs-timeline rs-list"><li>T3 resonance.kind_work: succeeded</li></ul>',
    '<ul class="rs-wakes rs-list"><li>T4 · resonance.wake.review · resonance.wake_no_model</li>'
    + '<li>T2 · resonance.wake.guard_observe · resonance.wake_no_model</li><li>T1 · resonance.wake.feedback · resonance.wake_model</li></ul>');
});

test('N7 an older card of the same goal and the old reviewer lines', async () => {
  const { win, say, card } = setup();
  const old = card(say());
  say();
  await win.rest();
  has(old.innerHTML, '</div><div class="rs-muted">a report · resonance.see_latest</div>');
  not(old.innerHTML, 'rs-understanding');
  has(full({ team: { legacy: true } }), 'rs-line rs-team rs-muted">resonance.a5_legacy');
  has(full({ team: { detached: { by: 'owner:owner' } } }), 'rs-line rs-team rs-muted">resonance.a5_detached_line');
  has(full({ team: { detached: { by: 'host:review_removed' } } }), 'rs-line rs-team rs-review-removed">resonance.a5_removed_line');
  has(full({ team: { maker: { slug: 'ann' }, reviewer: { slug: 'bob' } } }), 'a5_team{maker=ann,reviewer=bob}');
});

test('24/12-2 N2 a goal that no longer runs says nothing about watching', () => {
  for (const observe of [{ state: 'on', next_at: 9 }, { state: 'lost', lost_reason: 'not_scheduled' }]) {
    for (const status of ['succeeded', 'cancelled', 'failed']) {
      not(full({ status, observe }) + small({ status, observe }), 'observe_on', 'observe_lost');
    }
    has(full({ observe }), 'resonance.observe_' + observe.state);
  }
});

run();
