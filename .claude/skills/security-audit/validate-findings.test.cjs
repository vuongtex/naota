'use strict';

// Tests for validate-findings.cjs. Run: node --test validate-findings.test.cjs

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { spawnSync } = require('node:child_process');

const { SchemaReader, loadSchema, validateFindings } = require('./validate-findings.cjs');
const common = require('./validate-common.cjs');

const SCRIPT = path.join(__dirname, 'validate-findings.cjs');
const reader = loadSchema();

function location(file, line, note) {
  return { file, line, note };
}

function confirmedFinding(id = 'api/orders.py:get_order:idor') {
  return {
    status: 'confirmed',
    id,
    title: 'Any signed-in user can read another shop order',
    summary: 'GET /orders/<id> loads the order by id and never compares its shop with the caller shop.',
    boundary: {
      attacker: 'A signed-in user of shop A',
      victim: 'Orders of shop B',
      control: 'Each shop may only see its own orders',
    },
    cause: 'The handler trusts the id in the URL and skips the shop check.',
    path: [
      location('api/orders.py', 12, 'Route reads order_id from the URL'),
      location('api/orders.py', 18, 'Order is loaded with no shop filter'),
      location('api/orders.py', 21, 'Full order is returned to the caller'),
    ],
    evidence: [location('tests/test_orders.py', 40, 'Existing test only covers the same shop')],
    conditions: [{ kind: 'login', note: 'Any account on the platform is enough' }],
    proof: {
      setup: 'Local copy with two dummy shops seeded by the test fixtures',
      input: 'GET /orders/2 with the session of shop 1',
      steps: ['Sign in as the dummy owner of shop 1', 'Request order 2, which belongs to shop 2'],
      observed: 'HTTP 200 with the dummy order of shop 2',
    },
    severity: {
      level: 'high',
      impact: { level: 'high', reason: 'Order data of every other shop is readable' },
      likelihood: { level: 'high', reason: 'Order ids are sequential' },
    },
    confidence: { level: 'high', reason: 'Reproduced locally and re-read by a second agent' },
    fix: {
      invariant: 'An order is returned only to members of the shop that owns it',
      change: 'Filter the lookup by the caller shop id and answer 404 when nothing matches',
      test: 'Add a test that requests another shop order and expects 404',
      patches: [{ file: 'api/orders.py', code: 'order = Order.get(id=order_id, shop_id=user.shop_id)' }],
    },
  };
}

function unprovenFinding(id = 'deploy/nginx.conf:admin-exposed') {
  return {
    status: 'unproven',
    id,
    title: 'Admin panel may be reachable from the internet',
    summary: 'The app trusts the proxy to block /admin, but the proxy rules are not in the repository.',
    boundary: {
      attacker: 'Anyone on the internet',
      victim: 'The admin panel',
      control: 'Only the office network may open /admin',
    },
    suspected_cause: 'Access control is delegated to a proxy we cannot see.',
    path: [location('app/admin.py', 5, 'Admin routes have no login check of their own')],
    evidence: [],
    missing: ['The production proxy configuration'],
    plan: { owner: 'Open /admin from outside the office network and note the response code' },
  };
}

function refutedFinding(id = 'web/search.js:dom-xss') {
  return {
    status: 'refuted',
    id,
    title: 'Search term written into the page',
    summary: 'The search term looked like it reached innerHTML.',
    suspected_cause: 'Unescaped search term in the result header.',
    path: [location('web/search.js', 30, 'Header text is set from the query')],
    evidence: [],
    reason: 'The value goes through textContent, not innerHTML, so markup is never parsed.',
  };
}

function documentWith(findings) {
  return {
    format: 'naota-security-findings/1',
    target: { repo: 'shop-api', commit: 'a1b2c3d', dirty: false },
    findings,
  };
}

function goodDocument() {
  // ids sorted: api/... < deploy/... < web/...
  return documentWith([confirmedFinding(), unprovenFinding(), refutedFinding()]);
}

function errorsOf(document) {
  return validateFindings(document, reader);
}

function expectError(document, fragment) {
  const errors = errorsOf(document);
  assert.ok(errors.some((line) => line.includes(fragment)),
    `expected an error containing ${JSON.stringify(fragment)}, got ${JSON.stringify(errors)}`);
}

function tempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'naota-findings-'));
}

function runCli(args) {
  return spawnSync(process.execPath, [SCRIPT, ...args], { encoding: 'utf8' });
}

test('the shipped schema loads and uses only keywords the validator enforces', () => {
  assert.equal(reader.audit().length, 0);
});

test('a schema with an unknown keyword is refused instead of silently ignored', () => {
  const broken = JSON.parse(fs.readFileSync(path.join(__dirname, 'report-schema.json'), 'utf8'));
  broken.$defs.text.format = 'email';
  const problems = new SchemaReader(broken).audit();
  assert.ok(problems.some((line) => line.includes('unsupported keyword format')));
});

test('a good document with all three statuses passes', () => {
  assert.deepEqual(errorsOf(goodDocument()), []);
  assert.deepEqual(errorsOf(documentWith([])), []);
});

test('top level needs the format tag and the target', () => {
  const document = goodDocument();
  document.format = 'other/1';
  expectError(document, '$.format: must be');
  const noTarget = goodDocument();
  delete noTarget.target;
  expectError(noTarget, 'missing target');
  const badCommit = goodDocument();
  badCommit.target.commit = 'main';
  expectError(badCommit, '$.target.commit: does not match');
});

test('an unknown status is named in the error', () => {
  const finding = confirmedFinding();
  finding.status = 'maybe';
  expectError(documentWith([finding]), 'must be one of confirmed, unproven, refuted');
});

test('each status refuses fields that belong to another status', () => {
  const unproven = unprovenFinding();
  unproven.severity = confirmedFinding().severity;
  expectError(documentWith([unproven]), 'field "severity" is not allowed');
  const refuted = refutedFinding();
  refuted.fix = confirmedFinding().fix;
  expectError(documentWith([refuted]), 'field "fix" is not allowed');
  const confirmed = confirmedFinding();
  confirmed.reason = 'not here';
  expectError(documentWith([confirmed]), 'field "reason" is not allowed');
});

test('a confirmed finding needs proof, a fix and a severity', () => {
  for (const field of ['proof', 'fix', 'severity', 'boundary', 'conditions']) {
    const finding = confirmedFinding();
    delete finding[field];
    expectError(documentWith([finding]), `missing ${field}`);
  }
});

test('severity cannot rise above the shown impact', () => {
  const finding = confirmedFinding();
  finding.severity.level = 'critical';
  expectError(documentWith([finding]), 'cannot be higher than the shown impact high');
  finding.severity.level = 'medium';
  assert.deepEqual(errorsOf(documentWith([finding])), []);
});

test('an unproven finding needs at least one plan and one missing fact', () => {
  const noPlan = unprovenFinding();
  noPlan.plan = {};
  expectError(documentWith([noPlan]), 'needs a local plan, an owner plan, or both');
  const noMissing = unprovenFinding();
  noMissing.missing = [];
  expectError(documentWith([noMissing]), 'missing: needs at least 1');
});

test('ids must be unique and sorted', () => {
  expectError(documentWith([refutedFinding(), confirmedFinding()]), 'findings must be sorted by id');
  expectError(documentWith([refutedFinding('web/a'), refutedFinding('web/a')]), 'same id as $.findings[0]');
  expectError(documentWith([refutedFinding('Web/A')]), '.id: does not match');
});

test('text that is only spaces or invisible characters is refused', () => {
  for (const blank of ['   ', '\u200b', '\u00ad\u2060']) {
    const finding = refutedFinding();
    finding.reason = blank;
    expectError(documentWith([finding]), 'reason: must contain visible text');
  }
});

test('file paths must stay inside the repository and be portable', () => {
  const unsafe = ['/etc/passwd', '../secret', 'a/./b', 'C:/x.py', 'a\\b.py', '~/x', 'dir/con.txt',
    'name. ', 'a//b', 'bad\u202epath.py', ' lead.py'];
  for (const file of unsafe) {
    const finding = refutedFinding();
    finding.path[0].file = file;
    expectError(documentWith([finding]), 'must be a safe path relative to the repository');
  }
  const patched = confirmedFinding();
  patched.fix.patches[0].file = '../outside.py';
  expectError(documentWith([patched]), 'patches[0].file');
});

test('line numbers are positive integers', () => {
  const finding = refutedFinding();
  finding.path[0].line = 0;
  expectError(documentWith([finding]), 'line: must be at least 1');
  finding.path[0].line = 2.5;
  expectError(documentWith([finding]), 'line: expected integer');
});

test('repeated path steps are refused', () => {
  const finding = refutedFinding();
  finding.path.push({ ...finding.path[0] });
  expectError(documentWith([finding]), 'repeats item 0');
});

test('error output is capped and hidden characters are escaped', () => {
  const many = [];
  for (let index = 0; index < 300; index += 1) many.push({ status: 'nope' });
  const errors = errorsOf(documentWith(many));
  assert.equal(errors.length, common.MAX_ERRORS);
  const finding = refutedFinding();
  finding['evil\u001b[31m'] = 1;
  const lines = errorsOf(documentWith([finding]));
  assert.ok(lines.every((line) => !line.includes('\u001b')));
  assert.ok(lines.some((line) => line.includes('evil')));
  assert.equal(common.cleanLine('a\u001bb\u202e'), 'a\\u{1b}b\\u{202e}');
});

test('deep nesting is refused before the schema walk', () => {
  let nested = 'x';
  for (let level = 0; level < common.MAX_DEPTH + 5; level += 1) nested = [nested];
  const document = goodDocument();
  document.findings[0].proof.input = nested;
  expectError(document, 'nested deeper than');
});

test('CLI: a good file passes and prints the counts', () => {
  const dir = tempDir();
  const file = path.join(dir, 'findings.json');
  fs.writeFileSync(file, JSON.stringify(goodDocument()));
  const result = runCli([file]);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /OK: 3 finding\(s\): 1 confirmed, 1 unproven, 1 refuted/);
});

test('CLI: a UTF-8 byte order mark is accepted', () => {
  const dir = tempDir();
  const file = path.join(dir, 'findings.json');
  fs.writeFileSync(file, `\ufeff${JSON.stringify(goodDocument())}`);
  assert.equal(runCli([file]).status, 0);
});

test('CLI: problems give exit code 1 and a FAIL line, no stack trace', () => {
  const dir = tempDir();
  const cases = {
    'invalid.json': Buffer.from('{"format":'),
    'latin1.json': Buffer.from([0x7b, 0x22, 0xe9, 0x22, 0x7d]),
    'bad.json': Buffer.from(JSON.stringify(documentWith([{ status: 'nope' }]))),
  };
  for (const [name, bytes] of Object.entries(cases)) {
    const file = path.join(dir, name);
    fs.writeFileSync(file, bytes);
    const result = runCli([file]);
    assert.equal(result.status, 1, name);
    assert.match(result.stderr, /FAIL:/, name);
    assert.doesNotMatch(result.stderr, /\n\s+at /, name);
  }
  assert.match(runCli([path.join(dir, 'latin1.json')]).stderr, /not valid UTF-8/);
});

test('CLI: a file over the size limit is refused before parsing', () => {
  const dir = tempDir();
  const file = path.join(dir, 'big.json');
  fs.writeFileSync(file, Buffer.alloc(common.MAX_FILE_BYTES + 10, 0x20));
  const result = runCli([file]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /larger than/);
});

test('CLI: a symbolic link is refused', (context) => {
  const dir = tempDir();
  const real = path.join(dir, 'real.json');
  const link = path.join(dir, 'link.json');
  fs.writeFileSync(real, JSON.stringify(goodDocument()));
  try {
    fs.symlinkSync(real, link);
  } catch {
    context.skip('this system does not let us create symbolic links');
    return;
  }
  const result = runCli([link]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /symbolic link/);
});

test('CLI: a folder is refused and a missing argument prints usage', () => {
  const result = runCli([tempDir()]);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /not a regular file/);
  const usage = runCli([]);
  assert.equal(usage.status, 2);
  assert.match(usage.stderr, /Usage:/);
});
