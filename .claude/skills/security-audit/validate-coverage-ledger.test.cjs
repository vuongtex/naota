'use strict';

// Tests for validate-coverage-ledger.cjs. Run: node --test validate-coverage-ledger.test.cjs

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { spawnSync } = require('node:child_process');

const { STATUS_RULES, unitId, validateLedger } = require('./validate-coverage-ledger.cjs');
const common = require('./validate-common.cjs');

const SCRIPT = path.join(__dirname, 'validate-coverage-ledger.cjs');

function unit(overrides = {}) {
  const base = {
    surface: 'http-api',
    boundary: 'shop-to-shop',
    area: 'orders',
    attack: 'object-access',
    paths: ['api/orders.py'],
    topics: ['DATA-ISOLATION-AND-LIFECYCLE'],
    prior: 'new',
    status: 'covered',
    round: 1,
    agent: 'hunter-01',
    checks: [{ path: 'api/orders.py', method: 'read', result: 'Every query filters by shop_id', artifact: null }],
    findings: [],
    note: null,
    history: [],
  };
  const merged = { ...base, ...overrides };
  return { id: unitId(merged), ...merged };
}

function plannedUnit(overrides = {}) {
  return unit({ status: 'planned', agent: null, checks: [], ...overrides });
}

function ledgerWith(units, run = {}) {
  return {
    format: 'naota-security-coverage/1',
    run: { profile: 'standard', claim: 'partial', round: 2, ...run },
    units,
  };
}

function errorsOf(ledger, findings = null) {
  return validateLedger(ledger, findings);
}

function expectError(ledger, fragment, findings = null) {
  const errors = errorsOf(ledger, findings);
  assert.ok(errors.some((line) => line.includes(fragment)),
    `expected an error containing ${JSON.stringify(fragment)}, got ${JSON.stringify(errors)}`);
}

function tempFile(name, content) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'naota-ledger-'));
  const file = path.join(dir, name);
  fs.writeFileSync(file, typeof content === 'string' ? content : JSON.stringify(content));
  return file;
}

function runCli(args) {
  return spawnSync(process.execPath, [SCRIPT, ...args], { encoding: 'utf8' });
}

test('a well-formed ledger passes, including an empty partial one', () => {
  assert.deepEqual(errorsOf(ledgerWith([unit()])), []);
  assert.deepEqual(errorsOf(ledgerWith([])), []);
});

test('every status has a valid example', () => {
  const examples = {
    planned: plannedUnit(),
    assigned: unit({ status: 'assigned', checks: [] }),
    covered: unit(),
    candidate: unit({ status: 'candidate', findings: ['api/orders.py:get_order:idor'] }),
    blocked: unit({ status: 'blocked', checks: [], note: 'No sandbox for the build step' }),
    deferred: plannedUnit({ status: 'deferred', note: 'Budget ran out before round 2' }),
    not_applicable: plannedUnit({ status: 'not_applicable', note: 'No uploads in this app' }),
    out_of_scope: plannedUnit({ status: 'out_of_scope', note: 'Owner asked for the API only' }),
  };
  assert.deepEqual(Object.keys(examples).sort(), Object.keys(STATUS_RULES).sort());
  for (const [status, example] of Object.entries(examples)) {
    assert.deepEqual(errorsOf(ledgerWith([example])), [], status);
  }
});

test('the top level is strict', () => {
  const ledger = ledgerWith([]);
  ledger.extra = 1;
  expectError(ledger, 'field "extra" is not allowed');
  expectError({ ...ledgerWith([]), format: 'x' }, '$.format: must be');
  expectError(ledgerWith([], { profile: 'huge' }), 'must be quick, standard or deep');
  expectError(ledgerWith([], { round: 0 }), '$.run.round');
  expectError([], '$: expected an object');
});

test('the id is the four parts joined by a slash', () => {
  const wrong = unit();
  wrong.id = 'something-else';
  expectError(ledgerWith([wrong]), 'must be "http-api/shop-to-shop/orders/object-access"');
  expectError(ledgerWith([unit({ area: 'Orders' })]), 'area: must be a lowercase slug');
});

test('units must be unique and sorted by id', () => {
  const first = unit({ area: 'billing' });
  const second = unit({ area: 'orders' });
  assert.deepEqual(errorsOf(ledgerWith([first, second])), []);
  expectError(ledgerWith([second, first]), 'units must be sorted by id');
  expectError(ledgerWith([first, { ...first }]), 'same id as $.units[0]');
});

test('owner rules follow the status', () => {
  expectError(ledgerWith([unit({ agent: null })]), 'a covered unit needs its owner');
  expectError(ledgerWith([plannedUnit({ agent: 'hunter-01' })]), 'a planned unit has no owner');
  expectError(ledgerWith([unit({ agent: 'Hunter' })]), 'must be null or a lowercase agent id');
  expectError(ledgerWith([unit({ agent: 'con' })]), 'must be null or a lowercase agent id');
});

test('units without an owner keep no work, and closed-without-work units say why', () => {
  const planned = plannedUnit({ checks: unit().checks });
  expectError(ledgerWith([planned]), 'a planned unit keeps no checks');
  expectError(ledgerWith([plannedUnit({ status: 'deferred' })]), 'a deferred unit must say why');
  expectError(ledgerWith([unit({ status: 'blocked' })]), 'a blocked unit must say why');
});

test('covered and candidate units must have checked every path', () => {
  const twoPaths = unit({ paths: ['api/orders.py', 'api/shops.py'] });
  expectError(ledgerWith([twoPaths]), '"api/shops.py" was never checked');
  const stray = unit({ checks: [{ path: 'api/other.py', method: 'read', result: 'ok', artifact: null }] });
  expectError(ledgerWith([stray]), 'is not one of the unit paths');
});

test('findings belong to candidate units only', () => {
  expectError(ledgerWith([unit({ findings: ['a.b:c'] })]), 'a covered unit found nothing');
  expectError(ledgerWith([unit({ status: 'candidate' })]), 'must name at least one finding id');
  expectError(ledgerWith([unit({ status: 'candidate', findings: ['Bad Id'] })]), 'not a valid finding id');
});

test('local checks keep their proof in the folder of the current owner', () => {
  const good = { path: 'api/orders.py', method: 'local', result: 'Test returns 404', artifact: 'agents/hunter-01/artifacts/run.txt' };
  assert.deepEqual(errorsOf(ledgerWith([unit({ checks: [good] })])), []);
  for (const artifact of [null, 'agents/other/artifacts/run.txt', 'agents/hunter-01/artifacts/', '/abs/run.txt',
    'agents/hunter-01/artifacts/../x']) {
    expectError(ledgerWith([unit({ checks: [{ ...good, artifact }] })]), 'a local check needs a file under');
  }
  const readWithArtifact = { ...good, method: 'read' };
  expectError(ledgerWith([unit({ checks: [readWithArtifact] })]), 'a read-only check keeps no artifact');
});

test('history: rounds go up, stay before the current round, and every attempt has a fresh agent', () => {
  const attempt = (round, agent) => ({ round, agent, status: 'blocked', reason: 'Needed a sandbox' });
  const good = unit({ round: 2, agent: 'hunter-02', history: [attempt(1, 'hunter-01')] });
  assert.deepEqual(errorsOf(ledgerWith([good])), []);
  expectError(ledgerWith([unit({ round: 2, agent: 'hunter-01', history: [attempt(1, 'hunter-01')] })]),
    'the current owner must be a different agent');
  expectError(ledgerWith([unit({ round: 2, agent: 'hunter-03', history: [attempt(1, 'a1'), attempt(1, 'a2')] })]),
    'earlier attempts must go up in round order');
  expectError(ledgerWith([unit({ round: 1, agent: 'hunter-03', history: [attempt(1, 'a1')] })]),
    'must come before the current round');
  expectError(ledgerWith([unit({ round: 3, history: [attempt(1, 'a1'), attempt(2, 'a1')] })], { round: 3 }),
    'each attempt needs a fresh agent');
  expectError(ledgerWith([unit({ round: 5 })]), 'cannot be later than the run round');
});

test('a complete claim needs every unit finished and a non-quick profile', () => {
  const done = ledgerWith([unit()], { claim: 'complete' });
  assert.deepEqual(errorsOf(done), []);
  expectError(ledgerWith([], { claim: 'complete' }), 'an empty ledger cannot claim complete');
  expectError(ledgerWith([unit()], { claim: 'complete', profile: 'quick' }), 'it must say partial');
  for (const status of ['planned', 'deferred', 'out_of_scope']) {
    const left = plannedUnit({ status, note: status === 'planned' ? null : 'reason' });
    expectError(ledgerWith([left], { claim: 'complete' }), `cannot leave a unit ${status}`);
  }
});

test('cross-check with findings.json catches ids missing on either side', () => {
  const candidate = unit({ status: 'candidate', findings: ['api/orders.py:get_order:idor'] });
  const ledger = ledgerWith([candidate]);
  const matching = { findings: [{ id: 'api/orders.py:get_order:idor' }] };
  assert.deepEqual(errorsOf(ledger, matching), []);
  expectError(ledger, 'is not in findings.json', { findings: [] });
  expectError(ledger, 'finding "web/x" belongs to no unit',
    { findings: [{ id: 'api/orders.py:get_order:idor' }, { id: 'web/x' }] });
  expectError(ledger, 'expected a findings.json document', []);
});

test('hostile text: hidden characters are escaped and output is capped', () => {
  const sneaky = unit();
  sneaky['x\u001b[2J'] = true;
  const lines = errorsOf(ledgerWith([sneaky]));
  assert.ok(lines.length > 0 && lines.every((line) => !line.includes('\u001b')));
  const many = [];
  for (let index = 0; index < 400; index += 1) many.push({});
  assert.equal(errorsOf(ledgerWith(many)).length, common.MAX_ERRORS);
});

test('CLI: pass, fail, usage and the --findings option', () => {
  const candidate = unit({ status: 'candidate', findings: ['api/orders.py:get_order:idor'] });
  const ledgerFile = tempFile('coverage-ledger.json', ledgerWith([candidate]));
  const ok = runCli([ledgerFile]);
  assert.equal(ok.status, 0, ok.stderr);
  assert.match(ok.stdout, /OK: 1 unit\(s\), partial standard run: 1 candidate/);

  const findingsFile = tempFile('findings.json', { findings: [{ id: 'web/other' }] });
  const crossed = runCli([ledgerFile, '--findings', findingsFile]);
  assert.equal(crossed.status, 1);
  assert.match(crossed.stderr, /is not in findings\.json/);

  const missing = runCli([ledgerFile, '--findings', path.join(os.tmpdir(), 'no-such-file.json')]);
  assert.equal(missing.status, 1);
  assert.match(missing.stderr, /cannot read findings\.json/);

  assert.equal(runCli([ledgerFile, '--oops']).status, 2);
  assert.equal(runCli([]).status, 2);

  const broken = runCli([tempFile('broken.json', '{')]);
  assert.equal(broken.status, 1);
  assert.match(broken.stderr, /not valid JSON/);
  assert.doesNotMatch(broken.stderr, /\n\s+at /);
});
