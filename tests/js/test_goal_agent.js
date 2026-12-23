// the-muc-tieu section 9: the Auto block of an assistant.
'use strict';

const assert = require('assert');
const path = require('path');
const { page, test, run } = require('./_goal_dom.js');
const dashboard = path.join(__dirname, '..', '..', 'dashboard');
const createCards = require(path.join(dashboard, 'chat-resonance.js'));
const createAgent = require(path.join(dashboard, 'resonance-agent.js'));

const ANN = { slug: 'ann', name: 'Ann', agent_key: 'k-ann', enabled: true, status: 'active', goals_open: 2,
  support: { goal: true, chat_output: true, submit_tool: true }, pack: '', pack_name: '' };
const OPEN = { goal_id: 'g_1', revision: 4, status: 'active', run_state: 'waiting', block_reason: '', fit: 'unknown', understanding: 'a report' };
const row = (more) => ({ ...ANN, ...more });
const has = (html, ...parts) => parts.forEach((part) => assert.ok(html.includes(part), part + '\nnot in ' + html));
const not = (html, ...parts) => parts.forEach((part) => assert.ok(!html.includes(part), part + '\nin ' + html));

function setup(change) {
  const data = { agents: [row()], orphans: [], unassigned: 0, legacy_brain_switch: false, session: 'ready', goals: [], post: { ok: true }, ...change };
  const win = page(async (call) => {
    if (data.server) return data.server(call);
    if (call.method === 'POST') return data.post;
    return call.url.startsWith('/resonance/goals') ? { ok: true, goals: data.goals } : data;
  });
  const cards = createCards(win);
  const agent = createAgent(win, cards);
  const box = win.add('');
  return { win, cards, agent, data, box, html: () => box.innerHTML };
}
const { agent } = setup();

test('the s9 the switch on a row', () => {
  const html = agent.rowToggleHtml(row());
  has(html, '<label class="kgian-rs kgian-auto is-on"', 'title="', '<span class="kgian-rs-chu">resonance.auto_label</span>',
    '<span class="toggle bat-nho5">', 'class="ws-rs-toggle" data-rs="ann" role="switch" aria-checked="true"',
    'aria-label="resonance.t0_state_on · resonance.t0_toggle_aria{name=Ann}" checked>');
  has(agent.rowToggleHtml(row({ enabled: false })), 'aria-checked="false"', 't0_state_off');
  has(agent.rowToggleHtml(row({ status: 'unregistered' })), 't0_state_off', 'aria-checked="false"');
  has(agent.rowToggleHtml(row(), { saving: true }), 'is-saving', 'resonance.t0_saving', ' disabled>');
  has(agent.rowToggleHtml(row(), { locked: true }), ' disabled>');
  for (const status of ['missing', 'retired']) {
    const gone = agent.rowToggleHtml(row({ status }));
    has(gone, '<button type="button" class="kgian-rs kgian-rs-chot" data-rs-open="ann"><span class="kgian-rs-chu">resonance.t0_state_' + status);
    not(gone, 'checkbox');
  }
  assert.strictEqual(agent.rowToggleHtml(null), '');
  not(agent.rowToggleHtml(row({ slug: '"><x>', name: '<img>' })), '<x>', '<img>');
});

test('the s9 questions before switching', () => {
  assert.strictEqual(agent.onConfirmText(row({ enabled: false })), 'resonance.t0_on_confirm{name=Ann}');
  assert.strictEqual(agent.onConfirmText(row()), '');
  assert.strictEqual(agent.offConfirmText(row()), 'resonance.t0_off_confirm{name=Ann,n=2}');
  assert.strictEqual(agent.offConfirmText(row({ goals_open: 0 })), '');
});

test('the s9 a whole pack is confirmed with one button', async () => {
  const lost = (slug, pack) => row({ slug, status: 'missing', pack, pack_name: 'Sales <1>' });
  const groups = agent.missingByPack([lost('a', 'p1'), lost('b', 'p1'), lost('c', 'p2'), row({ pack: 'p1' })]);
  assert.deepStrictEqual(groups.map((g) => [g.pack, g.rows.length]), [['p1', 2]]);
  const html = agent.packConfirmHtml(groups, {});
  has(html, '<div class="kgian-nhan-ghi kgian-pack-chot" role="status">', 'pack_confirm_text{n=2,pack=Sales &lt;1&gt;}',
    'pack_confirm_info', 'class="kgian-nut primary kgian-pack-chot-nut" data-pack-confirm="p1">resonance.pack_confirm_btn');
  has(agent.packConfirmHtml(groups, { p1: true }), 'data-pack-confirm="p1" disabled');
  const { win, agent: mine, data } = setup();
  data.post = { ok: true, confirmed: 2 };
  assert.deepStrictEqual(await mine.confirmPack('p1'), { ok: true, error: '', confirmed: 2 });
  const sent = win.sent.find((c) => c.method === 'POST');
  assert.deepStrictEqual([sent.url, sent.body], ['/resonance/agents/confirm?brain=b1', { pack: 'p1', same: true }]);
});

test('the L3-27 switching sends exactly the assistant and the value', async () => {
  const { win, agent: mine, data } = setup();
  assert.deepStrictEqual(await mine.toggleAgent('ann', true), { ok: true, error: '' });
  assert.deepStrictEqual(win.sent[0].body, { slug: 'ann', enabled: true });
  data.post = [403, { ok: false, error: 'No room' }];
  assert.deepStrictEqual(await mine.toggleAgent('ann', false), { ok: false, error: 'No room' });
  data.post = new Error('Failed to fetch');
  assert.deepStrictEqual(await mine.toggleAgent('ann', false), { ok: false, error: 'resonance.failed' });
  assert.deepStrictEqual(win.events, Array(3).fill('naota:resonance-agents-changed'));
});

test('the s9 the side panel in each situation', async () => {
  const show = async (change) => {
    const it = setup(change);
    await it.agent.mount(it.box, { slug: 'ann', sessionId: 's 1' });
    return it;
  };
  let it = await show({ goals: [OPEN] });
  assert.strictEqual(it.win.sent[0].url, '/resonance/agents?slug=ann&session_id=s%201&brain=b1');
  has(it.html(), '<div class="cong-dau"><span class="cong-tde">resonance.a1_title', '<span class="cong-trthai">resonance.t0_state_on</span>',
    '<div class="chuthich-than">', 'cong-duoi rsa-desc">resonance.auto_desc', 't0_where', 'cong-duoi rsa-note">resonance.auto_full',
    'rsa-note">resonance.a1_on_note', 'rsa-verify rsa-note">resonance.verify_note', 'cong-goals-tde">resonance.a1_goals_title',
    'class="rs-card rsa-card" data-goal="g_1"');
  not(it.html(), 'a1_open_new', 'rsa-confirm', 'a1_engine_no_goal', 'a1_engine_no_chat_output');
  it = await show({ session: 'needs_new_session' });
  has(it.html(), 'a1_needs_new_session', 'cong-moi-phien">resonance.a1_open_new');
  not(it.html(), 'a1_goals_title');
  it = await show({ agents: [row({ enabled: false })], session: 'needs_new_session' });
  has(it.html(), 'a1_off_note');
  not(it.html(), 'verify_note', 'a1_open_new');
  it = await show({ agents: [row({ status: 'retired' })] });
  has(it.html(), 'a1_retired', 't0_state_retired');
  it = await show({ agents: [row({ support: { goal: false, chat_output: false, submit_tool: false } })] });
  has(it.html(), 'rsa-warn">resonance.a1_engine_no_goal');
  it = await show({ agents: [] });
  assert.strictEqual(it.html(), '');
});

test('the s9 explanations use the (i) button when the page has one', async () => {
  const it = setup();
  it.win.NaotaInfo = { btn: (label) => `<button class="i">${label}</button>`, body: (html) => `<div class="fold">${html}</div>` };
  await it.agent.mount(it.box, { slug: 'ann' });
  has(it.html(), '<button class="i">info.more</button>', '<div class="fold">');
  not(it.html(), 'chuthich-than');
});

test('the s9 a missing assistant: the same one or a new one', async () => {
  const it = setup({ agents: [row({ status: 'missing' })] });
  let opened = 0;
  await it.agent.mount(it.box, { slug: 'ann', onNewSession: () => { opened += 1; } });
  has(it.html(), 'cong-lam', 'a1_missing');
  await it.win.click(it.box.querySelector('[data-same="1"]'));
  assert.deepStrictEqual(it.win.sent.find((c) => c.method === 'POST').body, { agent_key: 'k-ann', same: true });
  assert.strictEqual(it.win.asked.length, 0);
  it.win.answerConfirm = false;
  it.win.sent.length = 0;
  await it.win.click(it.box.querySelector('[data-same="0"]'));
  assert.deepStrictEqual([it.win.asked, it.win.sent], [['resonance.a1_confirm_new_q'], []]);
  it.win.answerConfirm = true;
  it.data.post = [409, { ok: false, error: 'Already taken' }];
  await it.win.click(it.box.querySelector('[data-same="0"]'));
  has(it.html(), 'Already taken');
  it.data.agents = [row()];
  it.data.session = 'needs_new_session';
  await it.agent.refresh();
  await it.win.click(it.box.querySelector('.cong-moi-phien'));
  assert.strictEqual(opened, 1);
});

test('the L3-25 the panel asks the server again when something changed', async () => {
  const it = setup();
  let open = 's1';
  it.cards.configure({ session: () => open });
  await it.agent.mount(it.box, { slug: 'ann', sessionId: 's1' });
  it.data.agents = [row({ enabled: false })];
  open = 's2';
  for (const name of ['naota:sessions-changed', 'naota:resonance-agents-changed']) {
    const before = it.win.sent.length;
    it.win.dispatchEvent(new it.win.CustomEvent(name));
    await it.win.rest();
    assert.ok(it.win.sent.length > before);
    has(it.html(), 't0_state_off');
  }
  it.box.parentNode = null;                        // the panel left the page
  it.win.sent.length = 0;
  open = 's3';
  it.win.dispatchEvent(new it.win.CustomEvent('naota:sessions-changed'));
  await it.win.rest();
  assert.strictEqual(it.win.sent.length, 0);
});

test('the L3-26 a late answer for the previous assistant is dropped', async () => {
  const slow = {};
  const it = setup({ server: (call) => new Promise((done) => { slow[(call.url.match(/slug=(\w+)/) || [])[1] || 'goals'] = done; }) });
  const first = it.agent.mount(it.box, { slug: 'ann' });
  const second = it.agent.mount(it.box, { slug: 'bob' });
  slow.bob({ agents: [row({ slug: 'bob', agent_key: '', status: 'unregistered' })] });
  await second;
  const kept = it.html();
  slow.ann({ agents: [row()] });
  await first;
  assert.strictEqual(it.html(), kept);
  has(kept, 't0_state_off');
});

test('the L3-29 a state that cannot be read', async () => {
  const it = setup({ server: async () => new Error('offline') });
  await it.agent.mount(it.box, { slug: 'ann' });
  has(it.html(), 'resonance.unavailable');
});

function settingsPage(change) {
  const it = setup(change);
  it.khoi = it.win.add('<div id="resonanceKhoi"><button class="x">x</button><div id="resonanceTroly2"></div></div>').children[0];
  it.block = it.win.document.getElementById('resonanceTroly2');
  return it;
}

test('the s9 the block on the Settings page', async () => {
  const it = settingsPage({
    agents: [row(), row({ slug: 'bob', name: 'Bob', agent_key: 'k-bob', status: 'missing', goals_open: 3 }), row({ slug: 'eve', name: 'Eve', agent_key: '' })],
    orphans: [{ slug: 'old', goals_open: 1 }], unassigned: 1, legacy_brain_switch: true, goals: [OPEN] });
  await it.agent.refreshSettings();
  const html = it.block.innerHTML;
  has(html, 'tuychon-duoi rsa-summary">resonance.t0_settings_summary{n=2}', 'a1_settings_desc', 'kgian-nut rsa-goto-ws">resonance.t0_settings_manage',
    'rsa-warn">Bob resonance.a1_missing_short · resonance.a1_goals_open{n=3}', 'a1_orphan{slug=old,n=1}', 'noi2-nhan2 cong-cho-tde">resonance.a1_unassigned_title',
    'a1_unassigned_desc', '<span class="cong-cho-chu">a report</span>', '<option value="k-ann">Ann</option>', 'kgian-nut rsa-assign"', 'a1_legacy_note');
  not(html, 'value="k-bob"', '>Eve</option>');
  await it.win.click(it.block.querySelector('.rsa-goto-ws'));
  assert.ok(it.win.events.includes('naota:open-agents'));
  const empty = settingsPage({ agents: [] });
  await empty.agent.refreshSettings();
  has(empty.block.innerHTML, 'a1_settings_empty');
  not(empty.block.innerHTML, 'cong-cho', 'a1_legacy_note');
});

test('the L3-28 handing over a goal', async () => {
  const it = settingsPage({ unassigned: [OPEN], goals: [OPEN] });
  await it.agent.refreshSettings();
  it.win.sent.length = 0;
  await it.win.click(it.block.querySelector('.rsa-assign'));
  assert.strictEqual(it.win.sent.length, 0);
  const pick = it.block.querySelector('.rsa-assign-pick');
  pick.value = 'k-ann';
  it.win.fire('change', pick);
  it.data.post = [409, { ok: false, error: 'The goal has changed' }];
  await it.win.click(it.block.querySelector('.rsa-assign'));
  assert.deepStrictEqual([it.win.sent[0].url, it.win.sent[0].body],
    ['/goals/g_1/assign?brain=b1', { agent_key: 'k-ann', expected_revision: 4 }]);
  assert.ok(it.win.sent.length > 1);                 // the list was loaded again
  assert.strictEqual(it.block.querySelector('.rs-note').textContent, 'The goal has changed');
  assert.strictEqual(it.block.querySelector('.rsa-assign-pick').value, 'k-ann');
  assert.ok(it.block.contains(it.win.active));
});

test('the s9 entering the block reads the state, moving inside it does not', async () => {
  const it = settingsPage();
  const inside = it.khoi.querySelector('.x');
  const entered = async (type, relatedTarget) => {
    it.win.sent.length = 0;
    it.win.fire(type, inside, { relatedTarget });
    await it.win.rest();
    return it.win.sent.length > 0;
  };
  assert.ok(await entered('mouseover', it.win.body));
  assert.ok(await entered('focusin', null));
  assert.ok(!(await entered('focusin', it.block)));
});

test('N8 pack line: explanation, saving text, number of assistants', () => {
  const groups = agent.missingByPack(['a', 'b'].map((slug) => row({ slug, status: 'missing', pack: 'p1' })));
  assert.strictEqual(groups[0].n, 2);
  has(agent.packConfirmHtml(groups), '<div class="cong-duoi">resonance.pack_confirm_info</div>', '>resonance.pack_confirm_btn<');
  const busy = agent.packConfirmHtml(groups, { p1: true });
  has(busy, 'disabled>resonance.t0_saving</button>');
  not(busy, 'pack_confirm_btn');
});

test('N8 goals in the side panel fold like those in the chat', async () => {
  const calm = { ...OPEN, fit: 'confirmed' };
  const it = setup({ goals: [calm, { ...OPEN, goal_id: 'g_2' }] });
  await it.agent.mount(it.box, { slug: 'ann' });
  const [one, two] = it.box.querySelectorAll('.rs-card');
  const lists = (el) => el.querySelectorAll('.rs-list').length;
  assert.deepStrictEqual([lists(one), one.querySelectorAll('.rs-tog').length], [0, 1]);
  assert.deepStrictEqual([lists(two) > 0, two.querySelectorAll('.rs-tog').length], [true, 0]);
  await it.win.click(one.querySelector('.rs-tog'));
  await it.agent.refresh();                          // opened by hand stays open
  assert.ok(lists(it.box.querySelectorAll('.rs-card')[0]) > 0);
});

test('N8 the open session is asked from the page, and only a new one asks the server', async () => {
  const it = setup();
  let open = '';
  it.agent.configure({ session: () => open });
  await it.agent.mount(it.box, { slug: 'ann', sessionId: 's1' });
  has(it.win.sent[0].url, 'session_id=s1&');
  const changed = async () => {
    it.win.sent.length = 0;
    it.win.dispatchEvent(new it.win.CustomEvent('naota:sessions-changed'));
    await it.win.rest();
    return it.win.sent.map((c) => c.url)[0] || '';
  };
  assert.strictEqual(await changed(), '');
  open = 's2';
  has(await changed(), 'session_id=s2&');
  assert.strictEqual(await changed(), '');
});

test('N8 after a new session the server is asked again', async () => {
  for (const fails of [false, true]) {
    const it = setup({ session: 'needs_new_session' });
    await it.agent.mount(it.box, { slug: 'ann', onNewSession: async () => {
      await it.win.rest();
      it.data.session = 'ready';
      if (fails) throw new Error('no');
    } });
    await it.win.click(it.box.querySelector('.cong-moi-phien'));
    await it.win.rest();
    not(it.html(), 'a1_open_new');
    assert.strictEqual(it.html().includes('resonance.failed'), fails);
  }
});

test('N8 the settings block', async () => {
  const draw = async (change) => {
    const it = settingsPage(change);
    await it.agent.refreshSettings();
    return it.block.innerHTML;
  };
  assert.strictEqual(await draw({ agents: [] }), '<div class="tuychon-duoi rsa-summary">resonance.a1_settings_empty</div>');
  has(await draw({ agents: [row({ enabled: false })] }), 't0_settings_summary{n=0}', 'rsa-goto-ws',
    '<div class="tuychon-duoi">resonance.a1_settings_desc</div>');
  const html = await draw({ agents: [row({ status: 'missing', goals_open: 0 })], orphans: [{ slug: 'old', goals_open: 1 }],
    unassigned: 1, goals: [{ ...OPEN, understanding: '' }], legacy_brain_switch: true });
  has(html, '<div class="tuychon-duoi rsa-warn">Ann resonance.a1_missing_short</div>', '<div class="tuychon-duoi rsa-warn">resonance.a1_orphan',
    '<div class="tuychon-duoi">resonance.a1_unassigned_desc</div>', '<span class="cong-cho-chu">g_1</span>',
    '<div class="tuychon-duoi cong-duoi">resonance.a1_legacy_note</div>');
});

test('N1 round 3: the line about handing in, chosen in order', async () => {
  const submit = 'a4_engine_submit';
  const noChat = 'a1_engine_no_chat_output';
  const cases = [[false, false, false, ''], [false, false, true, ''], [false, true, true, ''], [false, true, false, ''],
    [true, false, true, noChat], [true, false, false, noChat], [true, true, true, submit], [true, true, false, '']];
  for (const [goal, chat_output, submit_tool, wanted] of cases) {
    const it = setup({ agents: [row({ support: { goal, chat_output, submit_tool } })] });
    await it.agent.mount(it.box, { slug: 'ann' });
    const lines = it.box.querySelector('.chuthich-than').querySelectorAll('.cong-duoi').map((el) => el.textContent);
    assert.ok(lines.includes('resonance.auto_desc'));
    assert.deepStrictEqual(lines.filter((line) => line.includes('a1_engine') || line.includes('a4_engine')),
      wanted ? ['resonance.' + wanted] : []);
    assert.strictEqual(it.html().split('a4_engine_submit').length - 1, wanted === submit ? 1 : 0);
    assert.strictEqual(it.html().includes('rsa-warn">resonance.a1_engine_no_goal'), !goal);
  }
});

run();
