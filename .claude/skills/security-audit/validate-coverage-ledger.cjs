#!/usr/bin/env node
'use strict';

// Checks coverage-ledger.json of a NAOTA security audit: the list of work units (one surface,
// one trust boundary, one area, one attack family) and what happened to each.
// Usage: node validate-coverage-ledger.cjs <coverage-ledger.json> [--findings <findings.json>]
// With --findings it also checks that units and findings point at each other.
// Exit code 0 = valid, 1 = invalid or unreadable, 2 = wrong usage.

const common = require('./validate-common.cjs');

const FORMAT = 'naota-security-coverage/1';
const PROFILES = new Set(['quick', 'standard', 'deep']);
const CLAIMS = new Set(['complete', 'partial']);
const PRIORS = new Set(['new', 'same_source', 'changed_source']);
const METHODS = new Set(['read', 'local']);
const MAX_UNITS = 10000;
const MAX_LIST = 1000;
const SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/;
const TOPIC = /^[A-Z0-9][A-Z0-9-]{0,62}$/;
const FINDING_ID = /^[a-z0-9][a-z0-9._:/-]*$/;
const ID_PARTS = ['surface', 'boundary', 'area', 'attack'];

// What each status allows. `agent`: must the unit have a current owner? `work`: may it hold
// checks and findings? `note`: is a written reason required?
const STATUS_RULES = {
  planned: { agent: false, work: false, note: false },
  assigned: { agent: true, work: true, note: false },
  covered: { agent: true, work: true, note: false },
  candidate: { agent: true, work: true, note: false },
  blocked: { agent: true, work: true, note: true },
  deferred: { agent: false, work: false, note: true },
  not_applicable: { agent: false, work: false, note: true },
  out_of_scope: { agent: false, work: false, note: true },
};
const HISTORY_STATUSES = new Set(['covered', 'candidate', 'blocked']);
// A run may say "complete" only when every unit ended in one of these.
const DONE_FOR_COMPLETE = new Set(['covered', 'candidate', 'not_applicable']);

const UNIT_FIELDS = ['id', ...ID_PARTS, 'paths', 'topics', 'prior', 'status', 'round', 'agent',
  'checks', 'findings', 'note', 'history'];
const CHECK_FIELDS = ['path', 'method', 'result', 'artifact'];
const HISTORY_FIELDS = ['round', 'agent', 'status', 'reason'];

function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isPositiveInt(value) {
  return Number.isInteger(value) && value >= 1;
}

/** The id a unit must carry: its four parts joined by "/". */
function unitId(unit) {
  return ID_PARTS.map((part) => unit[part]).join('/');
}

function exactFields(value, fields, where, errors) {
  if (!isPlainObject(value)) {
    errors.add(where, 'expected an object');
    return false;
  }
  for (const name of fields) {
    if (!Object.prototype.hasOwnProperty.call(value, name)) errors.add(where, `missing ${name}`);
  }
  for (const name of Object.keys(value)) {
    if (!fields.includes(name)) errors.add(where, `field ${common.shown(name)} is not allowed here`);
  }
  return true;
}

/** An array of unique strings that each pass `test`. */
function stringList(value, where, errors, test, what, { allowEmpty = true } = {}) {
  if (!Array.isArray(value)) {
    errors.add(where, 'expected an array');
    return [];
  }
  if (!allowEmpty && value.length === 0) errors.add(where, 'must not be empty');
  if (value.length > MAX_LIST) {
    errors.add(where, `allows at most ${MAX_LIST} entries`);
    return [];
  }
  const seen = new Set();
  value.forEach((entry, index) => {
    if (!test(entry)) errors.add(`${where}[${index}]`, `not a valid ${what}: ${common.shown(entry)}`);
    else if (seen.has(entry)) errors.add(`${where}[${index}]`, `repeats ${common.shown(entry)}`);
    seen.add(entry);
  });
  return value.filter((entry) => typeof entry === 'string');
}

function isFindingId(value) {
  return typeof value === 'string' && value.length >= 3 && value.length <= 200 && FINDING_ID.test(value);
}

function checkRun(run, errors) {
  if (!exactFields(run, ['profile', 'claim', 'round'], '$.run', errors)) return null;
  if (!PROFILES.has(run.profile)) errors.add('$.run.profile', 'must be quick, standard or deep');
  if (!CLAIMS.has(run.claim)) errors.add('$.run.claim', 'must be complete or partial');
  if (!isPositiveInt(run.round)) errors.add('$.run.round', 'must be a positive integer');
  if (run.profile === 'quick' && run.claim === 'complete') {
    errors.add('$.run.claim', 'a quick run covers only part of the target, so it must say partial');
  }
  return run;
}

function checkChecks(unit, where, errors) {
  if (!Array.isArray(unit.checks)) {
    errors.add(`${where}.checks`, 'expected an array');
    return [];
  }
  if (unit.checks.length > MAX_LIST) {
    errors.add(`${where}.checks`, `allows at most ${MAX_LIST} entries`);
    return [];
  }
  const declared = new Set(Array.isArray(unit.paths) ? unit.paths : []);
  const artifactRoot = `agents/${unit.agent}/artifacts/`;
  unit.checks.forEach((check, index) => {
    const at = `${where}.checks[${index}]`;
    if (!exactFields(check, CHECK_FIELDS, at, errors)) return;
    if (!common.isRepoPath(check.path)) errors.add(`${at}.path`, 'must be a safe repository path');
    else if (!declared.has(check.path)) errors.add(`${at}.path`, 'is not one of the unit paths');
    if (!METHODS.has(check.method)) errors.add(`${at}.method`, 'must be read or local');
    if (!common.isVisibleText(check.result, 4096)) errors.add(`${at}.result`, 'needs visible text');
    if (check.method === 'read' && check.artifact !== null) {
      errors.add(`${at}.artifact`, 'a read-only check keeps no artifact, use null');
    }
    if (check.method === 'local') {
      // Proof from a local run lives in the folder of the agent that owns the unit now.
      const owned = typeof check.artifact === 'string' && common.isRepoPath(check.artifact) &&
        check.artifact.startsWith(artifactRoot) && check.artifact.length > artifactRoot.length;
      if (!owned) errors.add(`${at}.artifact`, `a local check needs a file under ${artifactRoot}`);
    }
  });
  return unit.checks.filter(isPlainObject);
}

function checkHistory(unit, where, errors) {
  if (!Array.isArray(unit.history)) {
    errors.add(`${where}.history`, 'expected an array');
    return;
  }
  const agents = new Set();
  let lastRound = 0;
  unit.history.forEach((attempt, index) => {
    const at = `${where}.history[${index}]`;
    if (!exactFields(attempt, HISTORY_FIELDS, at, errors)) return;
    if (!isPositiveInt(attempt.round)) {
      errors.add(`${at}.round`, 'must be a positive integer');
    } else {
      if (attempt.round <= lastRound) errors.add(`${at}.round`, 'earlier attempts must go up in round order');
      if (isPositiveInt(unit.round) && attempt.round >= unit.round) {
        errors.add(`${at}.round`, 'must come before the current round of the unit');
      }
      lastRound = attempt.round;
    }
    if (!common.isAgentId(attempt.agent)) errors.add(`${at}.agent`, 'needs a lowercase agent id');
    else if (agents.has(attempt.agent)) errors.add(`${at}.agent`, 'each attempt needs a fresh agent');
    agents.add(attempt.agent);
    if (!HISTORY_STATUSES.has(attempt.status)) errors.add(`${at}.status`, 'must be covered, candidate or blocked');
    if (!common.isVisibleText(attempt.reason, 4096)) errors.add(`${at}.reason`, 'say why the unit was given out again');
  });
  if (typeof unit.agent === 'string' && agents.has(unit.agent)) {
    errors.add(`${where}.agent`, 'the current owner must be a different agent from earlier attempts');
  }
}

function checkUnit(unit, index, run, errors) {
  const where = `$.units[${index}]`;
  if (!exactFields(unit, UNIT_FIELDS, where, errors)) return;

  for (const part of ID_PARTS) {
    if (typeof unit[part] !== 'string' || !SLUG.test(unit[part])) {
      errors.add(`${where}.${part}`, 'must be a lowercase slug (a-z, 0-9, -)');
    }
  }
  if (unit.id !== unitId(unit)) errors.add(`${where}.id`, `must be ${common.shown(unitId(unit))}`);

  stringList(unit.paths, `${where}.paths`, errors, common.isRepoPath, 'repository path', { allowEmpty: false });
  stringList(unit.topics, `${where}.topics`, errors, (t) => typeof t === 'string' && TOPIC.test(t), 'topic file name');
  const findingIds = stringList(unit.findings, `${where}.findings`, errors, isFindingId, 'finding id');

  if (!PRIORS.has(unit.prior)) errors.add(`${where}.prior`, 'must be new, same_source or changed_source');
  if (!isPositiveInt(unit.round)) errors.add(`${where}.round`, 'must be a positive integer');
  else if (run && isPositiveInt(run.round) && unit.round > run.round) {
    errors.add(`${where}.round`, 'cannot be later than the run round');
  }
  if (unit.agent !== null && !common.isAgentId(unit.agent)) {
    errors.add(`${where}.agent`, 'must be null or a lowercase agent id');
  }
  if (unit.note !== null && !common.isVisibleText(unit.note, 4096)) {
    errors.add(`${where}.note`, 'must be null or visible text');
  }

  const rules = STATUS_RULES[unit.status];
  if (!rules) {
    errors.add(`${where}.status`, `unknown status ${common.shown(unit.status)}`);
    return;
  }
  const checks = checkChecks(unit, where, errors);
  checkHistory(unit, where, errors);

  if (rules.agent && unit.agent === null) errors.add(`${where}.agent`, `a ${unit.status} unit needs its owner`);
  if (!rules.agent && unit.agent !== null) errors.add(`${where}.agent`, `a ${unit.status} unit has no owner, use null`);
  if (!rules.work && checks.length > 0) errors.add(`${where}.checks`, `a ${unit.status} unit keeps no checks`);
  if (!rules.work && findingIds.length > 0) errors.add(`${where}.findings`, `a ${unit.status} unit keeps no findings`);
  if (rules.note && unit.note === null) errors.add(`${where}.note`, `a ${unit.status} unit must say why`);

  if (unit.status === 'covered' || unit.status === 'candidate') {
    const checked = new Set(checks.map((check) => check.path));
    for (const declared of Array.isArray(unit.paths) ? unit.paths : []) {
      if (!checked.has(declared)) errors.add(`${where}.paths`, `${common.shown(declared)} was never checked`);
    }
  }
  if (unit.status === 'covered' && findingIds.length > 0) {
    errors.add(`${where}.findings`, 'a covered unit found nothing; a unit with findings is candidate');
  }
  if (unit.status === 'candidate' && findingIds.length === 0) {
    errors.add(`${where}.findings`, 'a candidate unit must name at least one finding id');
  }
  if (unit.status === 'assigned' && findingIds.length > 0) {
    errors.add(`${where}.findings`, 'record findings when the unit is closed as candidate');
  }
}

/** Units and findings.json must agree: no dangling id on either side. */
function crossCheck(ledger, findingsDocument, errors) {
  const known = new Set();
  const list = isPlainObject(findingsDocument) && Array.isArray(findingsDocument.findings)
    ? findingsDocument.findings : null;
  if (!list) {
    errors.add('--findings', 'expected a findings.json document with a findings array');
    return;
  }
  for (const finding of list) if (isPlainObject(finding)) known.add(finding.id);
  const used = new Set();
  ledger.units.forEach((unit, index) => {
    if (!isPlainObject(unit) || !Array.isArray(unit.findings)) return;
    unit.findings.forEach((id, slot) => {
      used.add(id);
      if (!known.has(id)) errors.add(`$.units[${index}].findings[${slot}]`, `${common.shown(id)} is not in findings.json`);
    });
  });
  for (const id of known) {
    if (!used.has(id)) errors.add('--findings', `finding ${common.shown(id)} belongs to no unit`);
  }
}

/** Validate a parsed ledger (and optionally its findings). Returns error lines; empty = valid. */
function validateLedger(ledger, findingsDocument = null) {
  const errors = new common.ErrorList();
  if (!common.checkSize(ledger, errors)) return errors.items;
  if (!exactFields(ledger, ['format', 'run', 'units'], '$', errors)) return errors.items;
  if (ledger.format !== FORMAT) errors.add('$.format', `must be ${common.shown(FORMAT)}`);
  const run = checkRun(ledger.run, errors);
  if (!Array.isArray(ledger.units)) {
    errors.add('$.units', 'expected an array');
    return errors.items;
  }
  if (ledger.units.length > MAX_UNITS) {
    errors.add('$.units', `allows at most ${MAX_UNITS} units`);
    return errors.items;
  }

  const seen = new Map();
  ledger.units.forEach((unit, index) => {
    checkUnit(unit, index, run, errors);
    if (!isPlainObject(unit) || typeof unit.id !== 'string') return;
    if (seen.has(unit.id)) errors.add(`$.units[${index}].id`, `same id as $.units[${seen.get(unit.id)}]`);
    else seen.set(unit.id, index);
    const before = ledger.units[index - 1];
    if (index > 0 && isPlainObject(before) && typeof before.id === 'string' && before.id > unit.id) {
      errors.add(`$.units[${index}].id`, 'units must be sorted by id');
    }
  });

  if (run && run.claim === 'complete') {
    if (ledger.units.length === 0) errors.add('$.run.claim', 'an empty ledger cannot claim complete');
    ledger.units.forEach((unit, index) => {
      if (isPlainObject(unit) && STATUS_RULES[unit.status] && !DONE_FOR_COMPLETE.has(unit.status)) {
        errors.add(`$.units[${index}].status`, `a complete run cannot leave a unit ${unit.status}`);
      }
    });
  }
  if (findingsDocument !== null && errors.items.length === 0) crossCheck(ledger, findingsDocument, errors);
  return errors.items;
}

function main(argv) {
  const extra = argv.slice(1);
  let findingsFile = null;
  if (extra.length > 0) {
    if (extra.length !== 2 || extra[0] !== '--findings') {
      console.error('Usage: node validate-coverage-ledger.cjs <coverage-ledger.json> [--findings <findings.json>]');
      return 2;
    }
    findingsFile = extra[1];
  }
  return common.runCli({
    label: 'coverage-ledger.json',
    usage: 'node validate-coverage-ledger.cjs <coverage-ledger.json> [--findings <findings.json>]',
    argv: argv.slice(0, 1),
    validate: (ledger) => {
      let findingsDocument = null;
      if (findingsFile) {
        try {
          findingsDocument = common.readJsonFile(findingsFile);
        } catch (problem) {
          const reason = problem instanceof common.InputError ? problem.message : 'unexpected read error';
          throw new common.InputError(`cannot read findings.json: ${reason}`);
        }
      }
      return validateLedger(ledger, findingsDocument);
    },
    describeOk: (ledger) => {
      const tally = {};
      for (const unit of ledger.units) tally[unit.status] = (tally[unit.status] || 0) + 1;
      const parts = Object.keys(tally).sort().map((status) => `${tally[status]} ${status}`);
      return `${ledger.units.length} unit(s), ${ledger.run.claim} ${ledger.run.profile} run` +
        (parts.length ? `: ${parts.join(', ')}` : '');
    },
  });
}

module.exports = { FORMAT, STATUS_RULES, main, unitId, validateLedger };

if (require.main === module) process.exitCode = main(process.argv.slice(2));
