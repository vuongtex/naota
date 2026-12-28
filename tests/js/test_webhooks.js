// Webhook page, seen from outside: mount it, act as the owner, look at words and calls. Run: node <file>
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { world, window, document, Element, fire, settle, load, all, text, html, cls, byKey, button, boxFor, click, type, wait, sent } = require('./webhook_dom.js');

const NOW = Math.floor(new Date(2026, 5, 15, 12, 0, 0).getTime() / 1000);
Date.now = () => NOW * 1000;
const run = (id, status, more) => ({ run_id: id, at: NOW - 60, status, state: '', result: '', ...more });
const hook = (more) => ({
  id: 'h1', name: 'Orders', brain: '/b/one', target: 'workflow', workflow: 'care', text: 'hello', tool: '', tool_args: {}, level: 'full', enabled: true, paused: false,
  revision: 7, count: 3, last_at: NOW - 60, last_status: 'done', url: 'https://x.test/hook/1', token_header: '', query_token: false, history: [run('r1', 'done', { state: 'done', result: 'fine' })],
  unknown: 0, blocked: 0, failed: 0, rules: {}, actions: [], verify: { provider: 'none' }, adapter_status: '', notify: 'all', limits: { per_minute: 60 },
  ai_per_hour: 10, ai_per_day: 9000, ai_triage: false, retention_days: 30, breakers: [], ...more,
});
const HEALTH = { received: 5, dead: 1, errors_by_target: [{ action_id: 'a', kind: 'http', n: 2 }] };
const page = () => document.host;
const sheet = () => cls(document.body, 'whk-back')[0];
const has = (el, word) => assert.ok(text(el).includes(word), `missing "${word}" in: ${text(el).slice(0, 600)}`);
const hasNot = (el, word) => assert.ok(!text(el).includes(word), `unexpected "${word}"`);
const classOf = (el) => el.getAttribute('class');

async function start(hooks, routes = {}) {
  window.NaotaWebhooks.unmount();
  Object.assign(world, { lang: 'A', calls: [], asked: [], answer: true, timers: [] });
  world.hooks = hooks;
  world.routes = {
    '/webhooks': () => ({ ok: true, hooks: world.hooks }), '/webhooks/health': { ok: true, health: HEALTH },
    '/workflows': { ok: true, workflows: [{ slug: 'care', name: 'Chăm sóc khách' }, { slug: 'don-hang', name: 'Đơn hàng' }] },
    '/webhooks/tools': { ok: true, tools: [{ name: 'send', description: 'Gửi tin', params: [{ name: 'to', type: 'string', required: true }, { name: 'note', type: 'string' }] }, { name: 'ping', description: 'Ping', params: [{ name: 'x', type: 'string' }] }] },
    '/webhooks/events?': { ok: true, items: [], next: '' }, ...routes,
  };
  document.body.replaceChildren();
  document.host = document.body.appendChild(new Element('section'));
  window.NaotaWebhooks.mount(document.host, { brains: () => [{ name: 'One', path: '/b/one', is_default: true }, { name: 'Two', path: '/b/two', label: 'Second' }], current: () => '/b/two' });
  await settle();
}
/** Open the first webhook, on one of the three panes. */
async function open(more, routes, tab) {
  await start([hook(more)], routes);
  await click(byKey(page(), 'hook:h1'));
  if (tab) await click(byKey(sheet(), `tab:${tab}`));
}
const cases = [];
const test = (name, f) => cases.push([name, f]);

// ---- overview ----
test('G1 numbers, G2 alarm, G3 views', async () => {
  await start([hook({ id: 'a', name: 'A', unknown: 2, blocked: 1 }), hook({ id: 'b', name: 'B', history: [run('x', 'blocked')] }), hook({ id: 'c', name: 'C', failed: 4 }), hook({ id: 'd', paused: true }), hook({ id: 'e', enabled: false })]);
  assert.deepEqual(cls(page(), 'whk-stat').map((x) => text(x)), ['3/5A:wh.s_on', '5A:wh.s_24h', '3A:wh.s_need', '3A:wh.s_err']);
  assert.ok(classOf(cls(page(), 'whk-stat')[2]).includes('warn') && classOf(cls(page(), 'whk-stat')[3]).includes('bad'));
  has(page(), 'wh.alert_need{"n":4}');
  has(page(), 'A, B');
  has(byKey(page(), 'view:all'), '5'); has(byKey(page(), 'view:need'), '3'); has(byKey(page(), 'view:paused'), '2');
  await click(byKey(page(), 'view:paused'));
  assert.equal(cls(page(), 'whk-hook').length, 2);
  await click(button(page(), 'wh.see'));
  assert.equal(byKey(sheet(), 'tab:events').getAttribute('aria-pressed'), 'true');
  has(sheet(), 'A:wh.unknown_hint');
});
test('G1 unknown numbers are "-", G3 empty words', async () => {
  await start([], { '/webhooks/health': 'offline' });
  has(cls(page(), 'whk-stat')[1], '-'); has(cls(page(), 'whk-stat')[3], '-');
  has(page(), 'wh.empty'); has(page(), 'A:wh.intro');
  await start([hook()]);
  hasNot(page(), 'wh.alert_need');
  await click(byKey(page(), 'view:need'));
  has(page(), 'wh.v_empty');
});
test('G4 row: first true label, lamp, strip oldest first', async () => {
  const label = async (more) => { await start([hook(more)]); return `${text(cls(page(), 'whk-chip')[0])} ${classOf(cls(page(), 'whk-lamp')[0]).split('-').pop()}`; };
  assert.equal(await label({ unknown: 1, failed: 2, paused: true }), 'A:wh.chip_need paused');
  assert.equal(await label({ failed: 2, enabled: false }), 'A:wh.chip_failed{"n":2} off');
  assert.equal(await label({ enabled: false, paused: true }), 'A:wh.chip_off off');
  assert.equal(await label({ paused: true }), 'A:wh.chip_paused paused');
  assert.equal(await label({}), 'A:wh.chip_on on');
  await start([hook({ history: [run('3', 'filtered'), run('2', 'unknown'), run('1', 'failed')] })]);
  assert.deepEqual(cls(page(), 'whk-bar').map((x) => classOf(x).split('-').pop()), ['bad', 'need', 'skip']);
  // T4: the number inside each word; T3: always hour and day
  has(page(), 'wh.strip{"n":3,"what":"A:wh.strip_bad{\\"n\\":1}"}'); has(page(), 'wh.last_short{"time":"11:59 15/06"}');
  await start([hook({ history: [run('1', 'waiting'), run('2', 'blocked'), run('3', 'done')] })]); has(page(), 'A:wh.strip_need{\\"n\\":2}');
  await start([hook()]); has(page(), 'wh.strip{"n":1,"what":"A:wh.strip_ok"}');
  await start([hook({ history: [], last_at: null })]);
  assert.equal(cls(page(), 'whk-strip').length, 0); has(page(), 'wh.never_run');
});
test('G5 job line', async () => {
  const line = async (more) => { await start([hook(more)]); return text(cls(page(), 'whk-hook-sub')[0]); };
  assert.ok((await line({ target: 'tool', tool: 'send' })).includes('wh.target_tool_line{"name":"send"}'));
  assert.ok((await line({})).includes('wh.target_wf_line{"name":"care"}'));
  const long = await line({ target: 'task', text: 'x'.repeat(81) });
  assert.ok(long.includes('x'.repeat(80)) && !long.includes('x'.repeat(81)));
  const actions = [{ id: 'a', kind: 'ai' }, { id: 'b', kind: 'http' }, { id: 'c', kind: 'zalo' }];
  assert.ok((await line({ target: 'task', text: '', actions })).includes('"names":"b (http), c (zalo)"'));
});

// ---- dialog ----
test('G7 header and breaker, G8 first pane', async () => {
  await open({ breakers: [{ action: 'crm', open_until: NOW + 5 }, { action: 'old', open_until: NOW - 5 }] });
  has(sheet(), 'wh.last_run{"time":"11:59 15/06","status":"A:wh.st_done"}'); has(sheet(), 'wh.count{"n":3}'); has(sheet(), 'wh.breaker_open{"names":"crm"}');
  assert.deepEqual(['events', 'cfg', 'health'].map((k) => text(byKey(sheet(), `tab:${k}`))), ['A:wh.tab_events', 'A:wh.tab_cfg', 'A:wh.tab_health']);
  assert.equal(byKey(sheet(), 'tab:events').getAttribute('aria-pressed'), 'true');
  cls(sheet(), 'whk-body')[0].scrollTop = 90;
  await click(byKey(sheet(), 'tab:health'));
  assert.equal(cls(sheet(), 'whk-body')[0].scrollTop, 0);
  await open({ count: 0, history: [], last_at: null });
  assert.equal(byKey(sheet(), 'tab:cfg').getAttribute('aria-pressed'), 'true');
});
test('G9 new data keeps the box, typed words and scroll; a deleted webhook closes it', async () => {
  await open({}, {}, 'cfg');
  const box = sheet();
  await click(byKey(box, 'rules'));
  const rules = boxFor(box, 'wh.rules_label');
  await type(rules, '{"half');
  cls(box, 'whk-body')[0].scrollTop = 55;
  world.hooks = [hook({ name: 'Renamed' })];
  await start2load();
  assert.equal(sheet(), box); has(box, 'Renamed');
  assert.equal(boxFor(box, 'wh.rules_label'), rules);
  assert.equal(rules.value, '{"half'); assert.equal(cls(box, 'whk-body')[0].scrollTop, 55);
  world.hooks = [];
  await start2load();
  assert.equal(sheet(), undefined);
});
/** Any finished job reloads the list: use the test page's own reload through the rules page's save. */
async function start2load() {
  const rules = boxFor(sheet(), 'wh.rules_label');
  const typed = rules.value;
  rules.value = '';
  await click(button(sheet(), 'wh.rules_save'));
  rules.value = typed;
  await wait();
}
test('G9 the ways to close, G11 focus and scroll lock, G41 keyboard', async () => {
  await open();
  const opener = () => byKey(page(), 'hook:h1');
  assert.equal(document.activeElement, button(sheet(), 'wh.close')); assert.equal(document.body.style.overflow, 'hidden');
  const dialog = cls(sheet(), 'whk-sheet')[0];
  assert.deepEqual(['role', 'aria-modal', 'aria-labelledby'].map((k) => dialog.getAttribute(k)), ['dialog', 'true', 'whk-title']);
  fire(document.activeElement, 'keydown', { key: 'Tab', shiftKey: true });
  assert.ok(dialog.contains(document.activeElement) && document.activeElement !== button(sheet(), 'wh.close'));
  fire(document.activeElement, 'keydown', { key: 'Tab' });
  assert.equal(document.activeElement, button(sheet(), 'wh.close'));
  await click(button(sheet(), 'wh.close'));
  assert.equal(sheet(), undefined); assert.equal(document.activeElement, opener()); assert.equal(document.body.style.overflow, '');
  await click(opener());
  fire(cls(sheet(), 'whk-sheet')[0], 'click'); assert.ok(sheet());
  fire(cls(sheet(), 'whk-sheet')[0], 'pointerdown'); fire(sheet(), 'click'); assert.ok(sheet(), 'a text selection ending outside');
  fire(sheet(), 'pointerdown'); fire(sheet(), 'click'); assert.equal(sheet(), undefined);
  await click(opener());
  window.NaotaWebhooks.unmount();
  assert.equal(sheet(), undefined); assert.equal(document.on.length, 0); assert.equal(window.on.length, 0); assert.equal(page().childNodes.length, 0);
  window.NaotaWebhooks.unmount();
});
test('G10 pages inside the box: Esc goes one step back, scroll and focus return', async () => {
  await open({}, {}, 'cfg');
  const body = cls(sheet(), 'whk-body')[0];
  for (const k of ['edit', 'test', 'rules']) {
    body.scrollTop = 40;
    await click(byKey(sheet(), k));
    has(byKey(sheet(), 'back'), 'wh.back_cfg'); assert.equal(body.scrollTop, 0);
    // T5: the tabs stay in the head; T16: the name box or else the close button has the focus
    assert.ok(cls(sheet(), 'whk-head')[0].contains(byKey(sheet(), 'tab:cfg')) && body.contains(byKey(sheet(), 'back')));
    assert.equal(document.activeElement, k === 'edit' ? boxFor(sheet(), 'wh.name') : button(sheet(), 'wh.close'));
    fire(document.activeElement, 'keydown', { key: 'Escape', isComposing: true }); assert.ok(byKey(sheet(), 'back'));
    fire(document.activeElement, 'keydown', { key: 'Escape' });
    assert.equal(body.scrollTop, 40); assert.equal(document.activeElement, byKey(sheet(), k));
  }
  await click(byKey(sheet(), 'rules')); await click(byKey(sheet(), 'tab:health'));
  assert.equal(byKey(sheet(), 'back'), undefined); has(sheet(), 'wh.h_note');
  await click(byKey(sheet(), 'tab:cfg')); await click(byKey(sheet(), 'rules')); await click(byKey(sheet(), 'tab:cfg'));
  assert.equal(byKey(sheet(), 'back'), undefined); assert.ok(byKey(sheet(), 'rules'));
  fire(document.activeElement, 'keydown', { key: 'Escape' });
  assert.equal(sheet(), undefined);
});

// ---- create and edit ----
async function create(routes) { await start([], routes); await click(button(page(), 'wh.add')); }
test('G12 form, G17 missing things, G6 secret, G38 nothing kept', async () => {
  let reply = { http: 400, ok: false, error: 'Tên này đã có rồi' };
  await create({ '/webhooks': (b) => (b ? reply : { ok: true, hooks: world.hooks }) });
  const save = () => click(button(sheet(), 'common.save'));
  has(sheet(), 'A:wh.add');
  const name = boxFor(sheet(), 'wh.name');
  assert.equal(document.activeElement, name); assert.equal(boxFor(sheet(), 'wh.brain').value, '/b/two'); has(boxFor(sheet(), 'wh.brain'), 'Second');
  assert.equal(byKey(sheet(), 'target:workflow').getAttribute('aria-pressed'), 'true'); assert.equal(byKey(sheet(), 'level:full').getAttribute('aria-pressed'), 'true');
  assert.equal(boxFor(sheet(), 'wh.text_wf').getAttribute('maxlength'), '5000');
  await save(); has(sheet(), 'wh.need_name');
  await type(name, 'Shop');
  await save(); has(sheet(), 'wh.need_workflow');
  await type(boxFor(sheet(), 'wh.text_wf'), 'do it');
  await click(byKey(sheet(), 'target:tool'));
  assert.equal(boxFor(sheet(), 'wh.text_wf'), undefined);
  await save(); has(sheet(), 'wh.need_tool');
  await click(byKey(sheet(), 'target:task'));
  assert.equal(boxFor(sheet(), 'wh.text_task').value, 'do it');
  assert.equal(sent('/webhooks').length, 0);
  await save(); has(sheet(), 'Tên này đã có rồi'); assert.equal(name.value, 'Shop');
  reply = 'html'; await save(); has(sheet(), 'wh.save_err');
  const made = hook({ id: 'n1', name: 'Shop', count: 0, history: [] });
  reply = { ok: true, hook: made, token: 'tok_SECRET' };
  world.hooks = [made];
  fire(name, 'keydown', { key: 'Enter', isComposing: true }); await settle(); assert.ok(sheet());
  fire(name, 'keydown', { key: 'Enter' }); await settle();
  assert.deepEqual(sent('/webhooks').pop().body, { brain: '/b/two', name: 'Shop', target: 'task', level: 'full', workflow: '', text: 'do it' });
  assert.equal(sent('/webhooks').pop().type, 'application/json');
  assert.equal(sheet(), undefined); assert.equal(document.activeElement, button(page(), 'wh.add'));
  has(page(), 'wh.secret_head'); has(page(), 'wh.secret_body'); has(page(), 'wh.secret_curl');
  has(page(), `curl -X POST 'https://x.test/hook/1' -H 'Authorization: Bearer tok_SECRET' -H 'Content-Type: application/json' -d '{"name":"Lan","phone":"0901"}'`);
  await click(byKey(page(), 'copy-curl')); has(page(), 'wh.copied'); assert.equal(document.copied.length, 1);
  assert.equal(world.stored, 0); assert.ok(!world.calls.some((c) => c.url.includes('SECRET')));
  window.NaotaWebhooks.unmount(); assert.ok(!text(document.body).includes('SECRET'));
});
test('G13 workflow: search without accents, saved one kept, brain change reloads', async () => {
  await create();
  const pick = () => boxFor(sheet(), 'wh.workflow');
  const search = () => all(sheet(), (x) => (x.getAttribute('placeholder') || '').includes('wh.wf_search_ph'))[0];
  const names = () => pick().childNodes.slice(1).map(text);
  await type(search(), 'KHACH cham'); assert.deepEqual(names(), ['Chăm sóc khách']); has(sheet(), 'wh.wf_count{"n":1,"total":2}');
  await type(search(), 'd'); assert.deepEqual(names(), ['Đơn hàng']);
  await type(search(), 'zzz'); has(sheet(), 'wh.wf_no_match');
  fire(search(), 'keydown', { key: 'Enter' }); assert.equal(document.activeElement, pick()); assert.equal(sent('/webhooks').length, 0);
  world.routes['/workflows'] = { ok: true, workflows: [] };
  await type(boxFor(sheet(), 'wh.brain'), '/b/one', 'change');
  assert.equal(world.calls.pop().url, '/workflows?brain=%2Fb%2Fone'); assert.equal(search(), undefined);
  assert.deepEqual(pick().childNodes.map(text), ['A:wh.no_workflow']); // T8
  await open({ workflow: 'gone' }, {}, 'cfg'); await click(byKey(sheet(), 'edit'));
  assert.equal(pick().value, 'gone');
});
test('G14 tool list, G15 arguments', async () => {
  await create();
  await click(byKey(sheet(), 'target:tool'));
  const pick = () => boxFor(sheet(), 'wh.tool');
  const args = () => boxFor(sheet(), 'wh.tool_args');
  has(pick(), 'wh.tool_pick'); has(sheet(), 'A:wh.tool_args_info');
  await type(pick(), 'send', 'change'); has(sheet(), 'Gửi tin'); assert.deepEqual(JSON.parse(args().value), { to: '' });
  args().value = '';
  await type(pick(), 'ping', 'change'); assert.deepEqual(JSON.parse(args().value), { x: '' });
  args().value = '{"mine":1}';
  await type(pick(), 'send', 'change'); assert.equal(args().value, '{"mine":1}');
  const search = all(sheet(), (x) => (x.getAttribute('placeholder') || '').includes('wh.tool_search_ph'))[0];
  await type(search, 'gui TIN'); assert.equal(pick().childNodes.length, 2);
  await type(search, 'zzz'); has(sheet(), 'wh.tool_no_match');
  await type(boxFor(sheet(), 'wh.name'), 'N');
  await type(args(), '[1]'); await click(button(sheet(), 'common.save')); has(sheet(), 'wh.tool_bad_json'); assert.equal(sent('/webhooks').length, 0);
  world.routes['/webhooks/tools'] = { ok: true, tools: [] };
  await click(byKey(sheet(), 'level:auto')); assert.ok(world.calls.pop().url.endsWith('level=auto')); has(sheet(), 'wh.tool_none');
  await open({ target: 'tool', tool: 'old' }, {}, 'cfg'); await click(byKey(sheet(), 'edit')); assert.equal(pick().value, 'old'); assert.equal(args().value, '');
});
test('G16 trying a tool', async () => {
  let reply = { http: 400, ok: false, error: 'no_sample' };
  await create({ '/webhooks/tool_try': () => reply });
  await click(byKey(sheet(), 'target:tool')); await type(boxFor(sheet(), 'wh.tool'), 'send', 'change');
  const look = () => click(button(sheet(), 'wh.tool_try'));
  const real = () => button(sheet(), 'wh.tool_run');
  assert.equal(real(), undefined);
  await look(); has(sheet(), 'wh.tool_no_sample');
  reply = { ok: true, source: 'last', args: { to: 'Lan' } }; await look(); has(sheet(), 'wh.tool_filled_last'); has(sheet(), 'Lan');
  await type(boxFor(sheet(), 'wh.tool_sample'), '{ "a": 1 }'); assert.equal(real(), undefined);
  reply.source = 'pasted'; await look(); hasNot(sheet(), 'wh.tool_filled_last'); has(sheet(), 'wh.tool_filled');
  let finish; world.routes['/webhooks/tool_try'] = () => new Promise((r) => { finish = r; });
  await click(real()); assert.ok(real().disabled); await click(real());
  finish({ ok: true, status: 'failed', detail: 'no phone' }); await settle();
  assert.deepEqual(sent('/webhooks/tool_try').filter((c) => c.body.run).map((c) => c.body), [{ id: '', brain: '/b/two', level: 'full', tool: 'send', tool_args: { to: '' }, payload: '{ "a": 1 }', run: true }]);
  has(sheet(), 'wh.br_failed'); has(sheet(), 'no phone'); assert.ok(html(sheet()).includes('triangle-alert'));
});
test('G18 edit: prefilled, changed boxes only, conflict, back to settings', async () => {
  let reply = { http: 409, ok: false, error: 'conflict' };
  await open({ level: 'odd' }, { '/webhooks/update': () => reply }, 'cfg');
  await click(byKey(sheet(), 'edit'));
  const save = () => click(button(sheet(), 'common.save'));
  has(sheet(), 'wh.edit_title'); assert.equal(boxFor(sheet(), 'wh.brain'), undefined); assert.equal(byKey(sheet(), 'level:full').getAttribute('aria-pressed'), 'true');
  await type(boxFor(sheet(), 'wh.name'), 'New name'); await save(); has(sheet(), 'wh.conflict');
  reply = { http: 409, ok: false, error: 'Có người vừa sửa' }; await save(); has(sheet(), 'Có người vừa sửa'); assert.equal(boxFor(sheet(), 'wh.name').value, 'New name');
  reply = { ok: true, hook: hook({ name: 'New name', revision: 8 }) }; world.hooks = [reply.hook]; await save();
  assert.deepEqual(sent('/webhooks/update').pop().body, { id: 'h1', revision: 7, name: 'New name', level: 'full' });
  assert.equal(byKey(sheet(), 'tab:cfg').getAttribute('aria-pressed'), 'true'); has(sheet(), 'New name');
});

// ---- settings pane ----
test('G20 settings, copy link, where the key goes', async () => {
  await open({ brain: 'C:\\x\\Shop', ai_triage: true }, {}, 'cfg');
  has(sheet(), 'wh.level_full'); has(sheet(), 'Shop'); has(sheet(), 'https://x.test/hook/1'); has(sheet(), 'wh.key_where{"header":"X-Naota-Token"}'); has(sheet(), 'wh.ai_triage_on');
  let copied = ''; Object.assign(window, { isSecureContext: true, navigator: { clipboard: { writeText: async (s) => { copied = s; } } } });
  await click(byKey(sheet(), 'copy')); assert.equal(copied, 'https://x.test/hook/1'); has(byKey(sheet(), 'copy'), 'wh.copied');
  await wait(); has(byKey(sheet(), 'copy'), 'wh.copy_url');
  Object.assign(window, { isSecureContext: false, navigator: {} });
  await open({ query_token: true }, {}, 'cfg'); has(sheet(), 'wh.key_where_legacy{"header":"X-Naota-Token"}');
  await open({ query_token: true, verify: { provider: 'stripe' } }, {}, 'cfg'); has(sheet(), 'wh.key_where_signed{"provider":"stripe"}');
});
test('G21 switches: only turning receiving off asks', async () => {
  await open({}, { '/webhooks/update': (b) => ({ ok: true, hook: hook({ enabled: b.enabled }) }), '/webhooks/pause': (b) => ({ ok: true, hook: hook({ paused: b.paused }) }) }, 'cfg');
  const sw = (k) => byKey(sheet(), k);
  assert.equal(sw('recv').getAttribute('role'), 'switch'); assert.ok(sw('recv').getAttribute('aria-label').includes('wh.turn_off')); has(sheet(), 'wh.receiving_on'); has(sheet(), 'wh.paused_off');
  world.answer = false; await click(sw('recv')); assert.equal(sent('/webhooks/update').length, 0);
  world.answer = true; await click(sw('recv'));
  assert.deepEqual(sent('/webhooks/update')[0].body, { id: 'h1', enabled: false });
  assert.equal(sw('recv').getAttribute('aria-checked'), 'false'); has(sheet(), 'wh.receiving_off');
  await click(sw('recv')); await click(sw('proc')); assert.equal(sw('proc').getAttribute('aria-checked'), 'false'); has(sheet(), 'wh.paused_on');
  await click(sw('proc')); assert.deepEqual(sent('/webhooks/pause').map((c) => c.body.paused), [true, false]);
  assert.equal(world.asked.filter((x) => x.includes('turn_off_confirm')).length, 2); assert.equal(world.asked.length, 2);
  world.routes['/webhooks/pause'] = 'offline'; await click(sw('proc')); has(sheet(), 'wh.save_err'); assert.equal(sw('proc').getAttribute('aria-checked'), 'true');
});
test('G22 rotate and delete', async () => {
  await open({ rules: { filter: [1] } }, { '/webhooks/rotate': { ok: true, hook: hook(), token: 'tok2' }, '/webhooks/delete': () => { world.hooks = []; return { ok: true }; } }, 'cfg');
  assert.ok(html(byKey(sheet(), 'rules')).includes('check'));
  await click(byKey(sheet(), 'rotate')); assert.ok(world.asked[0].includes('wh.rotate_confirm{"name":"Orders"}'));
  assert.equal(sheet(), undefined); has(page(), 'tok2');
  await click(byKey(page(), 'hook:h1')); await click(byKey(sheet(), 'tab:cfg')); assert.ok(!html(byKey(sheet(), 'edit')).includes('check'));
  await click(byKey(sheet(), 'delete')); assert.ok(world.asked[1].includes('wh.del_confirm{"name":"Orders"}'));
  assert.equal(sheet(), undefined); has(page(), 'wh.empty'); hasNot(page(), 'tok2');
});
test('G23 test: preview first, then send, then reload after four seconds; G25 plan', async () => {
  let reply = { ok: true, decision: 'run', trace: {}, deliveries: [
    { action: 'crm', kind: 'http', runs: true, target: 'https://crm', needs_approval: true, depends_on: ['a', { id: 'b' }], already_succeeded: true, args: { q: 1 } }, { action: 'sms', kind: 'zalo', runs: false, why_not: 'off now' }] };
  await open({}, { '/webhooks/test': () => reply }, 'cfg'); await click(byKey(sheet(), 'test'));
  const go = () => button(sheet(), 'wh.test_go'); const look = () => click(button(sheet(), 'wh.test_preview'));
  has(sheet(), 'wh.test_hint'); assert.ok(go().disabled); await look(); assert.ok(!go().disabled);
  for (const w of ['wh.sim_run', '(http) → https://crm', 'wh.plan_approval', 'wh.plan_after{"names":"a, b"}', 'wh.plan_done_before', '"q": 1', 'off now']) has(sheet(), w);
  const box = boxFor(sheet(), 'wh.test_hint'); assert.equal(box.value, '{"test": true}'); // T11
  await type(box, 'raw words'); assert.ok(go().disabled); await look();
  const say = async (r, word) => { reply = r; await click(go()); has(sheet(), word); };
  await say({ ok: true, accepted: true, state: 'received' }, 'wh.test_received');
  assert.deepEqual(sent('/webhooks/test').pop().body, { id: 'h1', payload: 'raw words', confirm: true }); assert.ok(world.asked[0].includes('wh.test_confirm'));
  assert.ok((await wait()).includes(4000));
  await say({ ok: true, ignored: 'filtered' }, 'wh.st_filtered'); await say({ ok: true, duplicate: true, reason: 'business_key' }, 'wh.st_duplicate');
  await say({ ok: true, accepted: true, state: 'queued' }, 'wh.test_sent'); await say({ http: 400, ok: false, error: 'invalid', reason: 'no phone' }, 'wh.st_invalid no phone');
  reply = { http: 413, ok: false, error: 'Quá lớn rồi' }; await look(); has(sheet(), 'Quá lớn rồi'); assert.ok(go().disabled);
  reply = { ok: true, decision: 'filtered' }; await look(); has(sheet(), 'wh.plan_none');
});
test('G24 advanced: numbers, blanks, one save, conflict', async () => {
  let reply = { ok: true, hook: hook({ revision: 8 }) };
  const actions = [{ id: 'a', kind: 'http', secret: '••••' }];
  await open({ actions, adapter_status: 'unverified', limits: { per_minute: 60, per_day: 0, odd: 'x' } }, { '/webhooks/update': () => reply }, 'cfg'); await click(byKey(sheet(), 'rules'));
  const save = () => click(button(sheet(), 'wh.rules_save'));
  const box = (w) => boxFor(sheet(), w);
  assert.equal(box('wh.notify_label').value, 'all'); assert.equal(box('wh.verify_label').value, ''); assert.equal(box('wh.rules_label').value, ''); has(sheet(), 'wh.adapter_unverified');
  assert.equal(box('wh.actions_label').value, JSON.stringify(actions, null, 2)); assert.equal(box('wh.ai_day').value, '9000');
  const bounds = { 'wh.lim_minute': [1, 6000], 'wh.lim_hour': [0, 100000], 'wh.lim_day': [0, 1000000], 'wh.lim_backlog': [1, 100000], 'wh.ai_hour': [0, 1000], 'wh.ai_day': [0, 5000], 'wh.keep_days': [1, 365] };
  for (const [w, b] of Object.entries(bounds)) assert.deepEqual([box(w).getAttribute('min'), box(w).getAttribute('max')], b.map(String), w);
  await type(box('wh.lim_minute'), '', 'change'); await type(box('wh.lim_backlog'), '0', 'change'); assert.equal(box('wh.lim_backlog').value, '1');
  await type(box('wh.ai_hour'), '', 'change'); await type(box('wh.keep_days'), '366', 'change');
  await save(); has(sheet(), 'wh.rules_saved');
  assert.deepEqual(sent('/webhooks/update')[0].body, { id: 'h1', revision: 7, rules: {}, actions, verify: {}, notify: 'all', limits: { per_day: 0, backlog: 1, per_hour: 0, odd: 'x' }, ai_per_hour: null, ai_per_day: 9000, retention_days: 365, ai_triage: false });
  await type(box('wh.ai_day'), '5001', 'change'); assert.equal(box('wh.ai_day').value, '5000');
  await type(box('wh.actions_label'), '{}'); await save(); has(sheet(), 'wh.rules_bad_json'); assert.equal(sent('/webhooks/update').length, 1);
  await type(box('wh.actions_label'), ''); reply = { http: 409, ok: false, error: '' }; await save(); has(sheet(), 'wh.conflict');
  assert.equal(sent('/webhooks/update')[1].body.revision, 8); assert.deepEqual(sent('/webhooks/update')[1].body.actions, []);
});
test('G25 simulation shows why', async () => {
  const sim = { ok: true, decision: 'filtered', reason: 'too small', trace: { schema: [{ path: 'phone', pass: false, why: 'missing' }], filter: [{ path: 'total', op: '>', pass: true, value: 5, actual: 9 }, { path: 'x', op: 'exists', pass: false, value: null, actual: null }] },
    fields: { name: 'Lan', none: null }, business_key: { scope: 'order', key: '12' }, prompt: 'Do this' };
  await open({}, { '/webhooks/simulate': () => sim }, 'cfg'); await click(byKey(sheet(), 'rules'));
  await type(boxFor(sheet(), 'wh.rules_label'), '{"filter":[]}'); await type(boxFor(sheet(), 'wh.sample_label'), 'abc'); await click(button(sheet(), 'wh.simulate'));
  assert.deepEqual(sent('/webhooks/simulate')[0].body, { id: 'h1', rules: { filter: [] }, payload: 'abc' });
  for (const w of ['wh.sim_filtered · too small', 'wh.sim_schema phone: missing', 'wh.sim_filter total > 5 (9)', 'wh.sim_filter x exists (∅)', 'name: Lan', 'none: ∅', 'wh.sim_key order/12', 'wh.sim_prompt']) has(sheet(), w);
  world.routes['/webhooks/simulate'] = { http: 400, ok: false, error: 'Quy tắc sai' }; await click(button(sheet(), 'wh.simulate')); has(sheet(), 'Quy tắc sai');
});

// ---- runs ----
const item = (id, status, more) => ({ id, received_at: NOW - 60, status, state: '', result: '', error: '', ...more });
const params = () => Object.fromEntries(new URLSearchParams(world.calls.filter((c) => c.url.startsWith('/webhooks/events?')).pop().url.split('?')[1]));
test('T13 the carried runs first, the server only when asked', async () => {
  const asked = () => world.calls.filter((c) => c.url.startsWith('/webhooks/events?')).map((c) => c.url);
  let page1 = { ok: true, items: [item('n1', 'done', { result: 'NEW' })], next: 'c1' };
  await open({}, { '/webhooks/events?': (b, url) => (url.includes('before=') ? { ok: true, items: [item('n0', 'done', { result: 'OLD' })], next: '' } : page1) });
  has(sheet(), 'fine'); assert.equal(asked().length, 0);
  await click(byKey(sheet(), 'more')); has(sheet(), 'NEW'); hasNot(sheet(), 'fine'); assert.deepEqual(params(), { hook: 'h1', limit: '20' });
  await click(byKey(sheet(), 'more')); has(sheet(), 'NEW'); has(sheet(), 'OLD'); assert.equal(params().before, 'c1'); assert.equal(byKey(sheet(), 'more'), undefined);
  page1 = { ok: true, items: [item('n2', 'failed', { error: 'BAD' })], next: '' };
  await click(button(sheet(), 'wh.f_failed')); assert.equal(params().before, undefined); has(sheet(), 'BAD'); hasNot(sheet(), 'NEW');
  await open({}, { '/webhooks/events?': 'offline' }); await click(byKey(sheet(), 'more')); has(byKey(sheet(), 'more'), 'wh.save_err'); has(sheet(), 'fine');
});
test('G26 filters, search, dates, bulk buttons', async () => {
  await open({ failed: 2, blocked: 1 }, { '/webhooks/events?': () => new Promise(() => {}), '/webhooks/events/close_failed': { ok: true, closed: 2 }, '/webhooks/events/retry_blocked': { ok: true, queued: 1 } });
  has(sheet(), 'fine');
  for (const [w, s] of [['wh.f_needs_you', 'needs_you'], ['wh.f_failed', 'failed,dead'], ['wh.f_ran', 'ran'], ['wh.f_filtered', 'filtered,invalid,duplicate'], ['wh.f_all', undefined]]) { await click(button(sheet(), w)); assert.equal(params().status, s); }
  const search = all(sheet(), (x) => (x.getAttribute('placeholder') || '').includes('wh.f_q'))[0];
  await type(search, 'lan'); assert.equal(params().q, undefined);
  fire(search, 'keydown', { key: 'Enter', keyCode: 229 }); assert.equal(params().q, undefined);
  fire(search, 'keydown', { key: 'Enter' }); assert.equal(params().q, 'lan'); const n = world.calls.length; fire(search, 'blur'); assert.equal(world.calls.length, n);
  const dates = button(sheet(), 'wh.f_dates'); assert.equal(dates.getAttribute('aria-expanded'), 'false'); await click(dates); assert.equal(dates.getAttribute('aria-expanded'), 'true');
  await type(boxFor(sheet(), 'wh.f_since'), '2026-06-10', 'change'); await type(boxFor(sheet(), 'wh.f_until'), '2026-06-10', 'change');
  assert.equal(Number(params().since), new Date(2026, 5, 10).getTime() / 1000); assert.equal(Number(params().until), new Date(2026, 5, 11).getTime() / 1000);
  assert.equal(button(sheet(), 'wh.export').getAttribute('href'), '/webhooks/events/export?hook=h1&format=csv');
  await click(button(sheet(), 'wh.close_failed')); assert.equal(world.asked.length, 1); has(sheet(), 'wh.closed_n{"n":2}');
  await click(button(sheet(), 'wh.retry_blocked')); assert.equal(world.asked.length, 1); has(sheet(), 'wh.retried_n{"n":1}');
  assert.deepEqual(sent('/webhooks/events/retry_blocked')[0].body, { hook: 'h1' }); assert.ok((await wait()).every((ms) => ms >= 1000 && ms <= 4000));
});
test('G27 days, older pages, silent result; G28 state words', async () => {
  const D = 86400;
  const first = [item('1', 'done', { state: 'done', result: '[SILENT]', error: 'hid' }), item('2', 'failed', { state: 'partial_failed', error: 'é'.repeat(241) }), item('3', 'dead', { received_at: NOW - D })];
  const older = [item('3', 'dead', { received_at: NOW - D }), item('4', 'filtered', { state: 'ignored', received_at: NOW - D }), item('5', 'waiting', { state: 'waiting', received_at: NOW - 3 * D })];
  await open({}, { '/webhooks/events?': (b, url) => (url.includes('before=c1') ? { ok: true, items: older, next: '' } : { ok: true, items: first, next: 'c1' }) });
  await click(button(sheet(), 'wh.more')); await click(button(sheet(), 'wh.more'));
  assert.equal(button(sheet(), 'wh.more'), undefined);
  assert.deepEqual(cls(sheet(), 'whk-run').map((x) => text(cls(x, 'whk-status')[0])), ['A:wh.ss_done', 'A:wh.ss_partial_failed (A:wh.st_failed)', 'A:wh.st_dead', 'A:wh.ss_ignored (A:wh.st_filtered)', 'A:wh.ss_waiting']);
  assert.deepEqual(cls(sheet(), 'whk-day').map(text), ['A:wh.today 15/06', 'A:wh.yesterday 14/06', '12/06']);
  hasNot(sheet(), 'SILENT'); hasNot(sheet(), 'hid'); has(sheet(), 'é'.repeat(240)); hasNot(sheet(), 'é'.repeat(241));
  assert.ok(classOf(cls(sheet(), 'whk-status')[1]).includes('whk-ink-bad')); // T12: the word carries the colour of its state
  assert.deepEqual(cls(sheet(), 'whk-disc').map((x) => classOf(x).split('-').pop()), ['good', 'bad', 'bad', 'skip', 'need']);
  await open({ history: [] }, {}, 'events'); has(sheet(), 'wh.no_events');
  await open({}, { '/webhooks/events?': 'offline' }); await click(button(sheet(), 'wh.f_ran')); has(sheet(), 'wh.save_err'); has(sheet(), 'fine');
});
const EVENT = { id: 'r1', received_at: NOW, status: 'done', payload: '{"name":"L***"}', masked: true, timeline: [{ at: NOW, step: 'received', detail: '' }, { at: NOW, step: 'receipt', detail: 'HTTP Timeout' }, { at: NOW, step: 'quarantined' }],
  branches: [{ action_id: 'crm', kind: 'http', status: 'failed', detail: 'bad phone', receipt: { ref: 'REF9' }, delivery_id: 'dl1' }, { action_id: 'odd', kind: 'x', status: 'strange' }], fields: { name: 'Lan' }, trace: { filter: [{ path: 'a', op: '=', pass: true, value: 1 }] } };
async function openRun(ev, routes) {
  const full = { ...EVENT, ...ev };
  await open({ history: [run('r1', full.status)] }, { '/webhooks/events?': { ok: true, items: [item('r1', full.status)], next: '' }, '/webhooks/events/r1': { ok: true, event: full }, ...routes });
  await click(byKey(sheet(), 'ev:r1'));
}
test('G30 one run: steps, actions, reasons; a late answer stays out', async () => {
  await openRun({});
  has(sheet(), 'wh.back_events'); has(sheet(), 'wh.timeline'); has(sheet(), 'wh.tl_received');
  assert.deepEqual(all(sheet(), (x) => x.tagName === 'LI').map(classOf), ['', 'whk-odd', 'whk-odd']);
  for (const w of ['wh.br_failed', 'crm (http) · A:wh.br_failed · bad phone · REF9A:wh.delivery dl1', 'wh.br_pending', 'wh.sim_ran', 'wh.sim_filter a = 1', '12:00 · A:wh.today 15/06', '12:00 15/06 A:wh.tl_receipt · HTTP Timeout']) has(sheet(), w);
  await openRun({ status: 'filtered', error: 'too cheap' }); has(sheet(), 'wh.sim_filtered · too cheap');
  await openRun({ received_at: NOW - 3 * 86400, result: 'one\ntwo' }); has(sheet(), '12:00 · 12/06'); assert.equal(text(cls(sheet(), 'whk-said')[0]), 'one\ntwo');
  await openRun({ timeline: [], branches: [], trace: {}, payload: null }); has(sheet(), 'wh.no_detail');
  let late; await open({ history: [run('r1', 'done'), run('r2', 'done')] }, { '/webhooks/events/r1': () => new Promise((r) => { late = r; }), '/webhooks/events/r2': { ok: true, event: { ...EVENT, id: 'r2', error: 'SECOND', result: '' } } });
  await click(byKey(sheet(), 'ev:r1')); assert.ok(html(sheet()).includes('loader-circle')); await click(byKey(sheet(), 'back')); await click(byKey(sheet(), 'ev:r2'));
  late({ ok: true, event: { ...EVENT, error: 'FIRST' } }); await settle(); has(sheet(), 'SECOND'); hasNot(sheet(), 'FIRST');
});
test('G31 buttons by status, one send for many taps, back to a fresh list; G35 errors', async () => {
  const words = ['wh.retry', 'wh.mark_done', 'wh.ev_settle', 'wh.ev_delete'];
  const want = { failed: [0, 2, 3], dead: [0, 2, 3], unknown: [0, 1], blocked: [0], waiting: [1], done: [], queued: [], filtered: [] };
  for (const [status, ids] of Object.entries(want)) { await openRun({ status }); assert.deepEqual(words.filter((w) => button(sheet(), w)), ids.map((i) => words[i]), status); }
  let reply = { http: 409, ok: false, error: 'key_taken' };
  await openRun({ status: 'failed' }, { '/webhooks/events/retry': () => reply, '/webhooks/events/resolve': () => reply, '/webhooks/events/delete': () => reply });
  const press = async (k, r, word) => { reply = r; await click(byKey(sheet(), k)); has(byKey(sheet(), k), word); };
  await press('retry', reply, 'wh.err_key_taken'); await press('retry', { http: 409, ok: false, error: 'Đang chạy dở' }, 'Đang chạy dở');
  await press('retry', { http: 400, ok: false, error: 'some other sentence' }, 'wh.save_err'); await press('drop', { http: 409, ok: false, error: 'not_deletable' }, 'wh.save_err');
  for (const code of ['not_found', 'not found', 'not_retryable', 'body_pruned', 'not_unknown', 'not_waiting']) await press('retry', { http: 404, ok: false, error: code }, `wh.err_${code.replace(' ', '_')}`);
  reply = { ok: true }; const n = sent('/webhooks/events/resolve').length;
  fire(byKey(sheet(), 'settle'), 'click'); fire(byKey(sheet(), 'settle'), 'click'); fire(byKey(sheet(), 'retry'), 'click'); await settle();
  const last = sent('/webhooks/events/resolve'); assert.equal(last.length, n + 1); assert.equal(last[0].body.outcome, 'done'); assert.ok(last[0].body.note);
  assert.ok(byKey(sheet(), 'retry').disabled); world.hooks = [hook({ history: [run('r1', 'done', { result: 'FRESH' })] })];
  await wait(); assert.equal(byKey(sheet(), 'back'), undefined); has(sheet(), 'FRESH');
  assert.ok(world.asked.some((x) => x.includes('ev_settle_confirm')) && world.asked.some((x) => x.includes('ev_delete_confirm')) && world.asked.some((x) => x.includes('retry_confirm')));
});
test('G32 approve, G33 raw body only after a yes', async () => {
  await openRun({ status: 'waiting', branches: [{ action_id: 'pay', kind: 'http', status: 'approval' }] }, { '/webhooks/events/approve': { ok: true }, '/webhooks/events/r1?raw=1': { ok: true, event: { payload: { name: 'Lan RAW' } } } });
  await click(byKey(sheet(), 'reject:pay')); has(byKey(sheet(), 'reject:pay'), 'wh.rejected'); await click(byKey(sheet(), 'approve:pay'));
  assert.deepEqual(sent('/webhooks/events/approve').map((c) => c.body), [{ id: 'r1', action: 'pay', decision: 'reject' }]);
  has(sheet(), 'wh.payload_masked'); world.answer = false; await click(byKey(sheet(), 'raw')); assert.ok(!world.calls.some((c) => c.url.includes('raw')));
  world.answer = true; await click(byKey(sheet(), 'raw')); has(sheet(), 'wh.payload_raw'); has(sheet(), 'Lan RAW'); assert.ok(world.asked[1].includes('wh.raw_confirm'));
  await openRun({ masked: false }); has(sheet(), 'wh.payload_raw'); assert.equal(byKey(sheet(), 'raw'), undefined);
});
test('G34 replay with the revision that was previewed', async () => {
  let reply = { ok: true, decision: 'filtered', reason: 'too old' };
  await openRun({}, { '/webhooks/events/replay': () => reply });
  const again = () => click(byKey(sheet(), 'replay'));
  await again(); has(sheet(), 'wh.replay_no_run{"why":"too old"}'); assert.equal(button(sheet(), 'wh.replay_go'), undefined);
  reply = { ok: true, decision: 'run', duplicate_of: 'r0' }; await again(); has(sheet(), 'wh.replay_dup{"id":"r0"}'); assert.equal(button(sheet(), 'wh.replay_go'), undefined);
  reply = { ok: true, decision: 'run', revision: 12, deliveries: [], may_repeat: ['crm', 'sms'] }; await again(); has(sheet(), 'wh.plan_none'); has(sheet(), 'wh.replay_repeat{"names":"crm, sms"}');
  reply = { http: 409, ok: false, error: 'Cấu hình vừa đổi' }; await click(button(sheet(), 'wh.replay_go')); has(byKey(sheet(), 'go:3'), 'Cấu hình vừa đổi');
  reply = { ok: true }; await click(byKey(sheet(), 'go:3')); assert.deepEqual(sent('/webhooks/events/replay').pop().body, { id: 'r1', confirm: true, revision: 12 }); has(sheet(), 'wh.replay_sent');
  assert.ok(byKey(sheet(), 'go:3').disabled);
});
test('G36 health', async () => {
  const cells = () => Object.fromEntries(cls(sheet(), 'whk-cell').map((c) => [text(c.childNodes[0]).slice(5), text(c.childNodes[1]) + (classOf(c).includes('warn') ? ' !' : '')]));
  const MB = 1048576;
  const health = { ...HEALTH, quarantined: 0, duplicate_deliveries: 1, duplicate_business: 2, oldest_open_age_s: 3601, processing_p50_s: 119, processing_p95_s: 120, ack_p50_ms: 3, ack_p95_ms: 9, unknown: null, db_bytes: 1.5 * MB, wal_bytes: MB / 2, cap: 100 * MB, level: 'warn' };
  await open({}, { '/webhooks/health?hook=h1': () => ({ ok: true, health }) }, 'health');
  const c = cells(); has(sheet(), 'wh.h_note');
  assert.deepEqual([c.h_received, c.h_quarantined, c.h_duplicates, c.h_oldest, c.h_dead, c.h_unknown, c.h_ack, c.h_processing, c.h_errors, c.h_db], ['5', '0', '1 / 2', '60 min !', '1 !', '-', '3 / 9 ms', '119 s / 2 min', 'a (http) 2 !', '1.5 MB + WAL 0.5 MB / 100.0 MB !']);
  assert.deepEqual(all(sheet(), (x) => x.getAttribute('role') === 'heading').map(text), ['flow', 'wait', 'speed', 'store'].map((x) => `A:wh.hg_${x}`));
  Object.assign(health, { oldest_open_age_s: 3600, level: 'ok', errors_by_target: [] }); await click(byKey(sheet(), 'tab:health'));
  assert.equal(cells().h_oldest, '60 min'); assert.equal(cells().h_db, '1.5 MB + WAL 0.5 MB / 100.0 MB'); assert.equal(cells().h_errors, undefined);
});

// ---- the second round: same words, places and sizes as the page owners know ----
const CSS = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'webhooks.css'), 'utf8');
/** The declarations of one rule, outside or inside the phone block. */
const rule = (sel, phone) => { const part = CSS.split('@media (max-width: 760px)')[phone ? 1 : 0]; const at = part.search(new RegExp(`(^|\\n)\\s*${sel.replace(/[.*+?^$()[\]|]/g, '\\$&')} \\{`)); return at < 0 ? '' : part.slice(at, part.indexOf('}', at)); };
const wears = (sel, want, phone) => { for (const s of want) assert.ok(rule(sel, phone).includes(s), `${sel}: ${s}`); };
test('T1 T2 the list: sizes, name with its label, second line, strip under the name', async () => {
  wears('.whk-stat', ['padding: 8px 12px']); wears('.whk-stat', ['padding: 6px 10px'], true); wears('.whk-stat b', ['20px'], true); wears('.whk-stat-bad b', ['var(--red)']);
  wears('.whk-alarm', ['var(--warn-line)']); wears('.whk-alarm b', ['var(--text)']); wears('.whk-n', ['500', 'var(--text3)']); wears('.whk-n-warn', ['700', 'var(--warn-ink)']);
  wears('.whk-seg > button', ['white-space: nowrap']); wears('.whk-hook-name', ['height: 26px']); wears('.whk-strip', ['8px 0 0 23px']); wears('.whk-name', ['700']);
  await start([hook({ unknown: 1 })]);
  const top = cls(page(), 'whk-hook-top')[0];
  assert.equal(text(top), 'OrdersA:wh.chip_needA:wh.target_wf_line{"name":"care"}A:wh.last_short{"time":"11:59 15/06"}A:wh.count{"n":3}3A:wh.runs_word');
  assert.equal(cls(top, 'whk-strip').length, 0); assert.equal(cls(page(), 'whk-strip').length, 1);
});
test('T4 the real words in both languages: no place left empty, every such word seen', async () => {
  const read = (lang) => JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'i18n', `${lang}.json`), 'utf8'));
  const words = { vi: read('vi'), en: read('en') };
  for (const lang of ['vi', 'en']) {
    Object.assign(world, { words: words[lang], used: new Set() });
    try { await walk(words[lang], lang); } finally { world.words = null; }
    const missed = Object.keys(words[lang]).filter((k) => /\{\w+\}/.test(words[lang][k].replace(/\{\{.*?\}\}/g, '')) && k.startsWith('wh.') && !world.used.has(k));
    assert.deepEqual(missed, [], `${lang}: words never shown`);
  }
});
async function walk(words, lang) {
  const examples = [words['wh.tool_args_info'], words['wh.tool_args_ph']]; // these two are about braces
  function look(where) {
    const seen = [...world.asked];
    (function read(n) {
      for (const k of n.childNodes) {
        if (!(k instanceof Element)) { seen.push(k.data); continue; }
        for (const a of ['placeholder', 'title', 'aria-label']) seen.push(k.getAttribute(a) || '');
        if (!['PRE', 'TEXTAREA'].includes(k.tagName) && !(k.getAttribute('class') || '').includes('whk-any')) read(k); // data, not words
      }
    })(document.body);
    const left = seen.filter((s) => !examples.includes(s) && (/[{}]/.test(s) || /\b(wh|common|info)\.\w/.test(s)));
    assert.deepEqual(left, [], `${lang}, ${where}`);
  }
  const press = async (k) => { await click(byKey(sheet() || page(), k)); look(k); };
  const named = async (key) => { await click(all(sheet(), (x) => x.tagName === 'BUTTON' && (text(x) === words[key] || x.getAttribute('aria-label') === words[key]))[0]); look(key); };
  const row = async (more, routes, tab) => { await open(more, routes); if (tab) await press(`tab:${tab}`); look('row'); };
  await start([hook({ id: 'a', unknown: 2, history: [run('1', 'unknown'), run('2', 'unknown')] }), hook({ id: 'b', failed: 4, history: [run('1', 'failed')] }), hook({ id: 'c', target: 'tool', tool: 'send', paused: true }),
    hook({ id: 'd', target: 'task', text: 'Do it' }), hook({ id: 'e', target: 'task', text: '', actions: [{ id: 'crm', kind: 'http' }], enabled: false, history: [], last_at: null })]);
  look('list'); await press('view:need'); await press('view:paused');
  world.hooks = []; await click(byKey(page(), 'add')); look('create'); await press('target:task'); await press('target:tool'); await press('target:workflow');
  const search = all(sheet(), (x) => x.getAttribute('placeholder') === words['wh.wf_search_ph'])[0];
  await type(search, 'don'); look('wf search'); await type(search, 'zzz'); look('wf none');
  await row({}, { '/webhooks/rotate': { ok: true, hook: hook(), token: 'tok' } }, 'cfg'); await press('rotate');
  await row({ query_token: true, ai_triage: true }, { '/webhooks/delete': { ok: true } }, 'cfg'); await press('edit'); await press('tab:cfg'); await press('delete');
  const deliveries = [{ action: 'crm', kind: 'http', runs: true, needs_approval: true, depends_on: ['a'], already_succeeded: true, target: 'x' }];
  await row({ verify: { provider: 'stripe' }, failed: 1, blocked: 1, breakers: [{ action: 'crm', open_until: NOW + 5 }] }, { '/webhooks/test': { ok: true, decision: 'run', trace: {}, deliveries }, '/webhooks/events/close_failed': { ok: true, closed: 2 }, '/webhooks/events/retry_blocked': { ok: true, queued: 1 } }, 'cfg');
  await press('test'); await named('wh.test_preview'); await press('tab:cfg'); await press('rules'); await press('tab:health'); await press('tab:events'); await named('wh.close_failed'); await named('wh.retry_blocked'); await named('wh.f_dates');
  let reply = { ok: true, decision: 'filtered', reason: 'old' };
  await openRun({ status: 'failed', trace: { filter: [{ path: 'a', op: 'exists', pass: false, actual: null }], schema: [{ path: 'a', pass: true, why: 'ok' }] } }, { '/webhooks/events/replay': () => reply }); look('run');
  await press('replay'); reply = { ok: true, decision: 'run', duplicate_of: 'r0' }; await press('replay'); reply = { ok: true, decision: 'run', deliveries, may_repeat: ['crm'] }; await press('replay');
}
test('T3 yesterday too has its hour and day; T5 T6 T7 head, titles and groups of buttons', async () => {
  await open({ last_at: NOW - 86400 }); has(sheet(), '"time":"12:00 14/06"'); has(page(), 'wh.last_short{"time":"12:00 14/06"}');
  assert.deepEqual(all(document.body, (x) => /^H\d$/.test(x.tagName)).map(text), [' Orders']);
  await click(byKey(sheet(), 'tab:cfg')); assert.deepEqual(all(sheet(), (x) => x.getAttribute('role') === 'heading').map(text), ['A:wh.lbl_target', 'A:wh.lbl_url']);
  assert.ok(classOf(byKey(sheet(), 'tab:cfg').parentNode).includes('whk-seg-full'));
  await click(byKey(sheet(), 'edit')); assert.deepEqual(all(sheet(), (x) => x.tagName === 'H3').map(text), ['A:wh.edit_title']);
  for (const k of ['target:task', 'level:full']) assert.ok(classOf(byKey(sheet(), k).parentNode).includes('whk-seg-full'));
  wears('.whk-page h2', ['20px', '600', '27px']); wears('.whk-label', ['var(--text3)', '600']); wears('.whk-return, .whk-return:hover', ['border: 0', 'transparent', 'var(--accent-ink)']);
  wears('.whk-seg-full', ['display: flex']); wears('.whk-seg-tall', ['column'], true); wears('.whk-seg-tall > button', ['text-align: left'], true); wears('.whk-head', ['8px 14px 12px'], true);
});
test('T9 settings, T10 advanced: order, native boxes on the line of their words', async () => {
  await open({}, {}, 'cfg');
  assert.ok(classOf(byKey(sheet(), 'delete')).includes('whk-red')); wears('.whk-red', ['var(--red)']); assert.ok(!rule('.whk-frame').includes('background')); assert.ok(!rule('.whk-url', true));
  await click(byKey(sheet(), 'rules'));
  const labels = all(sheet(), (x) => x.tagName === 'LABEL').map((x) => /wh\.\w+/.exec(text(x))[0].slice(3));
  assert.deepEqual(labels, ['notify_label', 'lim_minute', 'lim_hour', 'lim_day', 'lim_backlog', 'ai_hour', 'ai_day', 'keep_days', 'ai_triage', 'rules_label', 'sample_label', 'actions_label', 'verify_label']);
  for (const w of ['wh.notify_label', 'wh.lim_minute', 'wh.ai_triage']) assert.equal(boxFor(sheet(), w).parentNode.tagName, 'LABEL', w);
  wears('.whk-num', ['96px', '24px']); wears('.whk-page .whk-choose', ['220px', '32px']); for (const n of [140, 110, 90, 60]) wears(`textarea.whk-h${n}`, [`height: ${n}px`]);
});
test('T11 T14 T15 colours: passed, failed and quiet lines, plain result box, yellow number only', async () => {
  await open({}, { '/webhooks/test': { ok: true, decision: 'filtered', reason: 'missing_field', trace: { schema: [{ path: 'order.id', pass: true, why: 'absent' }], filter: [{ path: 'order.id', op: 'exists', pass: false, actual: null }] }, deliveries: [] } }, 'cfg');
  await click(byKey(sheet(), 'test')); await click(button(sheet(), 'wh.test_preview'));
  const out = all(sheet(), (x) => x.getAttribute('role') === 'status').pop();
  assert.equal(text(out), 'A:wh.sim_filtered · missing_field A:wh.sim_schema order.id: absent A:wh.sim_filter order.id exists (∅)A:wh.plan_none');
  assert.deepEqual([cls(out, 'whk-soft').length, cls(out, 'whk-warn').length, cls(out, 'whk-dim').length], [1, 1, 1]);
  wears('.whk-said', ['1px solid var(--hairline)', 'pre-wrap', 'var(--surface-1)']); wears('.whk-cell', ['10px 12px']); wears('.whk-cell-warn b', ['var(--warn-ink)']); assert.equal(rule('.whk-cell-warn .whk-dim'), '');
});
test('T12 runs, T16 focus, T17 first pane', async () => {
  wears('.whk-pick', ['0 12px', 'var(--text2)']); wears('.whk-day', ['0 4px', 'gap: 8px']); assert.ok(!rule('.whk-run').includes('border-bottom')); wears('.whk-run', ['30px 50px minmax(0, 1fr) 18px']); wears('.whk-run', ['30px 48px'], true);
  const first = async (more) => { await open({ count: 0, history: [], last_at: null, ...more }); assert.equal(document.activeElement, button(sheet(), 'wh.close')); return ['events', 'cfg'].find((k) => byKey(sheet(), `tab:${k}`).getAttribute('aria-pressed') === 'true'); };
  assert.deepEqual([await first({}), await first({ count: 1 }), await first({ blocked: 1 }), await first({ history: [run('r', 'done')] })], ['cfg', 'events', 'events', 'events']);
  await click(byKey(sheet(), 'ev:r')); assert.equal(document.activeElement, button(sheet(), 'wh.close'));
});

// ---- the third round ----
test('T18 the plan: one line for each action, notes on the same line; the replay warning', async () => {
  const deliveries = [{ action: 'crm', kind: 'http', runs: true, target: 'https://a.example/ok', already_succeeded: true }, { action: 'dep', kind: 'http', runs: true, target: 'https://a.example/ok2', depends_on: ['s4'], needs_approval: true }, { action: 'sms', kind: 'zalo', runs: false, why_not: 'off now' }];
  await openRun({}, { '/webhooks/events/replay': { ok: true, decision: 'run', revision: 1, deliveries, may_repeat: ['crm'] } }); await click(byKey(sheet(), 'replay'));
  const out = all(sheet(), (x) => x.tagName === 'DIV' && x.getAttribute('role') === 'status').pop();
  const lines = out.childNodes[0].childNodes;
  assert.deepEqual(lines.map((x) => text(x).trim()), ['crm (http) → https://a.example/ok · A:wh.plan_done_before', 'dep (http) → https://a.example/ok2 · A:wh.plan_approval · A:wh.plan_after{"names":"s4"}', 'sms (zalo) · off now']);
  assert.deepEqual(lines.map(classOf), ['whk-soft', 'whk-soft', 'whk-warn']); assert.equal(text(cls(lines[0], 'whk-mono')[0]), 'https://a.example/ok');
  assert.equal(cls(out, 'whk-frame').length, 0); assert.equal(cls(cls(out, 'whk-note')[0], 'whk-ic').length, 0);
});
test('T19 T20 T33 the secret: a line for any shell, plain code, the page never scrolls by itself', async () => {
  const made = hook({ url: "https://x.test/it's" });
  await open({}, { '/webhooks/rotate': { ok: true, hook: made, token: "a'b" } }, 'cfg'); world.seen = [];
  await click(byKey(sheet(), 'rotate'));
  has(page(), `curl -X POST 'https://x.test/it'\\''s' -H 'Authorization: Bearer a'\\''b' -H`);
  const box = cls(page(), 'whk-secret')[0]; assert.equal(cls(box, 'whk-pre').length, 0); assert.equal(cls(box, 'whk-any').length, 2); assert.equal(text(cls(box, 'whk-dim')[0]), 'A:wh.secret_curl');
  wears('.whk-secret', ['12px 14px', '1px solid var(--green)']); assert.ok(!rule('.whk-secret').includes('background')); wears('.whk-any', ['break-all']);
  assert.equal(world.seen.length, 0);
  assert.equal(document.activeElement, byKey(page(), 'hook:h1')); assert.ok(world.focused.still);
  world.routes['/webhooks'] = (b) => (b ? { ok: true, hook: made, token: 'new1' } : { ok: true, hooks: world.hooks });
  await click(button(page(), 'wh.add')); await click(byKey(sheet(), 'target:task')); await type(boxFor(sheet(), 'wh.name'), 'Shop'); await click(button(sheet(), 'common.save')); await wait();
  has(page(), 'new1'); assert.equal(world.seen.length, 0); assert.ok(world.focused.still);
});
test('T21 words of a state: only yellow and red are coloured', async () => {
  const names = { done: 'good', failed: 'bad', unknown: 'need', filtered: 'skip', running: 'run' };
  await open({ history: Object.keys(names).map((s) => run(s, s)) });
  assert.deepEqual(cls(sheet(), 'whk-status').map((x) => classOf(x).split('-').pop()), Object.values(names));
  wears('.whk-ink-good, .whk-ink-run', ['var(--text)']); wears('.whk-ink-need', ['var(--warn-ink)']); wears('.whk-ink-bad', ['var(--red)']); wears('.whk-ink-skip', ['var(--text2)']); wears('.whk-run .whk-ink-skip', ['500']);
  await openRun({}); assert.ok(classOf(cls(sheet(), 'whk-status')[0]).includes('whk-ink-good')); assert.ok(classOf(cls(sheet(), 'whk-disc')[0]).includes('whk-t-good'));
});
test('T22 T24 T25 the app\'s own select, gaps, the phone line', async () => {
  await open({}, { '/webhooks/events?': { ok: true, items: [item('a', 'filtered')], next: '' } }); await click(button(sheet(), 'wh.f_filtered'));
  assert.equal(byKey(sheet(), 'more'), undefined); assert.equal(cls(sheet(), 'whk-more').length, 1); wears('.whk-more', ['padding-top: 10px']);
  await click(byKey(sheet(), 'tab:cfg')); await click(byKey(sheet(), 'rules')); assert.equal(classOf(boxFor(sheet(), 'wh.notify_label')), 'vong-chon2 whk-choose');
  wears('.whk-numbers', ['gap: 4px 0']); wears('.whk-numbers > label', ['margin-right: 12px']);
  // 718 wide, widths as measured: two boxes on each of three lines, then one alone
  const lines = [221.5, 210.5, 388.5, 226.5, 217, 230.5, 243.5].reduce((out, w) => { const last = out[out.length - 1]; if (last && last.reduce((a, b) => a + b + 12, 0) + w + 12 <= 718) last.push(w); else out.push([w]); return out; }, []);
  assert.deepEqual(lines.map((x) => x.length), [2, 2, 2, 1]);
  wears('.whk-hook-sub', ['flex-wrap: wrap', 'gap: 0 14px']); wears('.whk-hook-sub', ['-30px'], true);
});

test('T26 T28 T29 T30 hints in the app\'s font, icon sizes, the (i) near its word, even lines', async () => {
  wears('textarea.whk-code', ['ui-monospace']); wears('.whk-code::placeholder', ['var(--font)']);
  wears('.whk-hook-sub .whk-ic, .whk-chip .whk-ic, .whk-last .whk-ic', ['width: 16px', 'height: 16px', 'margin-right: 2px']); wears('.whk-page .whk-hook-sub .whk-ic', ['margin-right: 6px', 'vertical-align: -1px']); // T31
  wears('.whk-page .whk-info svg', ['width: 18px', 'height: 18px', 'margin: -1px']);
  await create(); await click(byKey(sheet(), 'target:tool')); assert.equal(cls(page(), 'whk-info').length, 1); assert.equal(cls(sheet(), 'whk-info').length, 1); assert.ok(classOf(cls(sheet(), 'whk-info')[0].parentNode).includes('whk-args')); wears('.whk-args', ['gap: 5px']);
  await openRun({ fields: { ten: null, tong: null } }); assert.deepEqual(cls(sheet(), 'whk-pair').map(text), ['ten: ∅', 'tong: ∅']); wears('.whk-pair', ['padding-bottom: 2px']); wears('.whk-pair > .whk-mono', ['line-height: 1']);
});
test('T27 an open brain that is not in the list: the first one, not the default one', async () => {
  await start([]); window.NaotaWebhooks.mount(page(), { brains: () => [{ name: 'Two', path: '/b/two' }, { name: 'One', path: '/b/one', is_default: true }], current: () => '/elsewhere' }); await settle();
  await click(button(page(), 'wh.add')); assert.equal(boxFor(sheet(), 'wh.brain').value, '/b/two');
});

test('T32 long words on a phone: a cut label beside a whole number, filters on two lines', async () => {
  wears('.whk-stat span', ['min-width: 0', 'overflow: hidden', 'text-overflow: ellipsis', 'white-space: nowrap'], true); assert.ok(!rule('.whk-stat span').includes('overflow')); wears('.whk-stat b', ['flex: none']);
  await start([hook()]); assert.ok(classOf(byKey(page(), 'view:all').parentNode).includes('whk-seg-wrap'));
  wears('.whk-seg-wrap', ['flex-wrap: wrap'], true); wears('.whk-seg-wrap > button', ['flex: none'], true); assert.equal(rule('.whk-seg-wrap'), ''); wears('.whk-seg', ['gap: 4px']);
});

// ---- safety, language, contract ----
test('G37 foreign words never become HTML', async () => {
  const evil = '"><img src=x onerror=alert(1)>';
  await openRun({ error: evil, payload: evil, branches: [{ action_id: evil, kind: evil, status: 'failed', detail: evil }] });
  world.hooks = [hook({ name: evil })]; has(sheet(), evil); assert.ok(!html(document.body).includes('onerror'));
  for (const f of ['webhooks-core.js', 'webhooks-form.js', 'webhooks-config.js', 'webhooks-events.js', 'webhooks.js']) {
    const code = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', f), 'utf8');
    assert.equal((code.match(/innerHTML|insertAdjacentHTML|outerHTML/g) || []).length, f === 'webhooks-core.js' ? 2 : 0, f);
    assert.ok(!/console\.|localStorage|sessionStorage|\\u2014/.test(code), f);
  }
});
test('G39 offline: words, not a blank page; the old list stays', async () => {
  await start([], { '/webhooks': 'offline' }); has(page(), 'wh.save_err'); hasNot(page(), 'wh.empty');
  await open({}, { '/webhooks/events/close_failed': { ok: true, closed: 1 } }); world.routes['/webhooks'] = 'html';
  await click(byKey(sheet(), 'tab:cfg')); world.routes['/webhooks/pause'] = { ok: true }; await click(byKey(sheet(), 'proc')); await wait();
  has(page(), 'Orders'); has(page(), 'wh.save_err'); assert.ok(sheet());
});
test('Contract: language change keeps typed words; remount cleans; late answers dropped', async () => {
  await create(); const name = boxFor(sheet(), 'wh.name'); await type(name, 'Đang gõ'); world.lang = 'B';
  window.on.filter((x) => x[0] === 'naota:i18n').forEach((x) => x[1]());
  assert.equal(boxFor(sheet(), 'wh.name'), name); assert.equal(name.value, 'Đang gõ'); assert.ok(name.getAttribute('placeholder').startsWith('B:'));
  assert.ok(!/A:/.test(text(document.body)), text(document.body).match(/A:[\w.]+/)); has(page(), 'B:wh.intro');
  let late; await start([hook()], { '/webhooks': () => new Promise((r) => { late = r; }) }); window.NaotaWebhooks.unmount();
  late({ ok: true, hooks: [hook()] }); await settle(); assert.equal(page().childNodes.length, 0);
  await start([hook()]); window.NaotaWebhooks.mount(page(), {}); await settle(); assert.equal(page().childNodes.length, 1); assert.equal(window.on.length, 1);
  assert.deepEqual(Object.keys(window.NaotaWebhooks).sort(), ['mount', 'unmount']); assert.deepEqual(Object.keys(window).filter((k) => /webhook/i.test(k)), ['NaotaWebhooks']);
});
test('G40 G41 style sheet: imposed sizes, own classes, reduced motion, visible focus', async () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'webhooks.css'), 'utf8').replace(/\/\*[^]*?\*\//g, '');
  for (const [, px] of css.matchAll(/font(?:-size)?:\s*(\d+)px/g)) assert.ok(Number(px) >= 16);
  for (const [, sel] of css.matchAll(/(?:^|[}{])\s*([^{}@]+)\{/g)) for (const one of sel.split(',')) if (!/^\s*(from|to)\s*$/.test(one)) assert.ok(one.includes('.whk-'), one);
  for (const s of ['max-width: 760px', 'prefers-reduced-motion', 'outline: 2px solid var(--accent)', '.whk-tall { min-height: 48px', 'z-index: 70', 'z-index: 20', 'min(88vh, 920px)']) assert.ok(css.includes(s), s);
  assert.ok(!css.includes('wh-tabs-page'));
  await start([hook({ name: 'x'.repeat(80) })]); assert.ok(classOf(cls(page(), 'whk-name')[0]).includes('whk-cut'));
  for (const b of all(page(), (x) => x.tagName === 'BUTTON')) assert.ok(text(b) || b.getAttribute('aria-label'));
  assert.ok(all(page(), (x) => x.getAttribute('role') === 'img')[0].getAttribute('aria-label').includes('wh.strip'));
});

(async () => {
  load();
  assert.equal(world.calls.length + document.on.length + window.on.length, 0, 'loading the files does nothing');
  let bad = 0;
  for (const [name, f] of cases) {
    try { await f(); console.log(`ok   ${name}`); } catch (e) { bad += 1; console.log(`FAIL ${name}\n${e.stack.split('\n').slice(0, 7).join('\n')}`); }
  }
  console.log(`${cases.length - bad}/${cases.length} passed`);
  process.exit(bad ? 1 : 0);
})();
