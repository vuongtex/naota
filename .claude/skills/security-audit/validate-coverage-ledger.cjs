#!/usr/bin/env node
'use strict';

// Is coverage-ledger.json, the work list of a NAOTA security audit, consistent? A unit is one
// surface x one trust boundary x one area x one attack family, together with what became of it.
//   node validate-coverage-ledger.cjs <coverage-ledger.json> [--findings <findings.json>]
// With --findings the units and the findings must also point at each other.
// Exit 0 when valid, 1 when invalid or unreadable, 2 when the command line is wrong.

const common = require('./validate-common.cjs');

const FORMAT = 'naota-security-coverage/1';
const USAGE = 'node validate-coverage-ledger.cjs <coverage-ledger.json> [--findings <findings.json>]';
const MAX_UNITS = 10000;
const MAX_LIST = 1000;
const MAX_NOTE = 4096;

const choice = (...names) => new Set(names);
const PROFILES = choice('quick', 'standard', 'deep');
const CLAIMS = choice('complete', 'partial');
const PRIORS = choice('new', 'same_source', 'changed_source');
const METHODS = choice('read', 'local');

const ID_PARTS = ['surface', 'boundary', 'area', 'attack'];
const SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/;
const TOPIC = /^[A-Z0-9][A-Z0-9-]{0,62}$/;
const FINDING_ID = /^[a-z0-9][a-z0-9._:/-]*$/;

// A unit someone is (or was) working on has an owner and may hold checks and findings; a unit
// nobody took has neither. Some statuses also need a written reason.
const WORKED_ON = choice('assigned', 'covered', 'candidate', 'blocked');
const NEEDS_REASON = choice('blocked', 'deferred', 'not_applicable', 'out_of_scope');
const ALL_STATUSES = ['planned', 'assigned', 'covered', 'candidate', 'blocked', 'deferred',
  'not_applicable', 'out_of_scope'];
// Per status: agent = an owner is required, work = checks and findings are allowed,
// note = a reason is required.
const STATUS_RULES = Object.fromEntries(ALL_STATUSES.map((status) => [status, {
  agent: WORKED_ON.has(status),
  work: WORKED_ON.has(status),
  note: NEEDS_REASON.has(status),
}]));
// How an earlier attempt may have ended, and where a run must leave every unit to claim complete.
const ATTEMPT_ENDINGS = choice('covered', 'candidate', 'blocked');
const FINISHED = choice('covered', 'candidate', 'not_applicable');

// For a unit in this status, what is wrong with holding `count` findings (false = nothing).
const FINDINGS_FOR = {
  covered: (count) => count > 0 && 'a covered unit found nothing; a unit with findings is candidate',
  candidate: (count) => count === 0 && 'a candidate unit must name at least one finding id',
  assigned: (count) => count > 0 && 'record findings when the unit is closed as candidate',
};

const SHAPE = {
  ledger: ['format', 'run', 'units'],
  run: ['profile', 'claim', 'round'],
  unit: ['id', ...ID_PARTS, 'paths', 'topics', 'prior', 'status', 'round', 'agent', 'checks',
    'findings', 'note', 'history'],
  check: ['path', 'method', 'result', 'artifact'],
  attempt: ['round', 'agent', 'status', 'reason'],
};

const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const isRound = (value) => Number.isInteger(value) && value >= 1;
const listOf = (value) => (Array.isArray(value) ? value : []);
const isTopic = (value) => typeof value === 'string' && TOPIC.test(value);
const isFindingId = (value) => typeof value === 'string' && value.length >= 3 && value.length <= 200 &&
  FINDING_ID.test(value);

/** The id a unit must carry: its four parts joined by "/". */
function unitId(unit) {
  return ID_PARTS.map((part) => unit[part]).join('/');
}

/** The value is an object with exactly `fields`. False only when it is not an object at all. */
function hasShape(value, fields, where, errors) {
  if (!isObject(value)) {
    errors.add(where, 'expected an object');
    return false;
  }
  fields.filter((name) => !Object.prototype.hasOwnProperty.call(value, name))
    .forEach((name) => errors.add(where, `missing ${name}`));
  Object.keys(value).filter((name) => !fields.includes(name))
    .forEach((name) => errors.add(where, `field ${common.shown(name)} is not allowed here`));
  return true;
}

/** A capped array of distinct strings that each pass `valid`. Gives back its string entries. */
function distinctStrings(value, where, errors, valid, label, mayBeEmpty = true) {
  if (!Array.isArray(value)) {
    errors.add(where, 'expected an array');
    return [];
  }
  if (!mayBeEmpty && value.length === 0) errors.add(where, 'must not be empty');
  if (value.length > MAX_LIST) {
    errors.add(where, `allows at most ${MAX_LIST} entries`);
    return [];
  }
  const seen = new Set();
  value.forEach((entry, index) => {
    if (!valid(entry)) errors.add(`${where}[${index}]`, `not a valid ${label}: ${common.shown(entry)}`);
    else if (seen.has(entry)) errors.add(`${where}[${index}]`, `repeats ${common.shown(entry)}`);
    seen.add(entry);
  });
  return value.filter((entry) => typeof entry === 'string');
}

function checkRun(run, errors) {
  if (!hasShape(run, SHAPE.run, '$.run', errors)) return null;
  if (!PROFILES.has(run.profile)) errors.add('$.run.profile', 'must be quick, standard or deep');
  if (!CLAIMS.has(run.claim)) errors.add('$.run.claim', 'must be complete or partial');
  if (!isRound(run.round)) errors.add('$.run.round', 'must be a positive integer');
  if (run.profile === 'quick' && run.claim === 'complete') {
    errors.add('$.run.claim', 'a quick run covers only part of the target, so it must say partial');
  }
  return run;
}

/** One check entry. Proof from a local run must sit in the folder of the unit's current owner. */
function checkOneCheck(entry, at, declared, artifactRoot, errors) {
  if (!hasShape(entry, SHAPE.check, at, errors)) return;
  if (!common.isRepoPath(entry.path)) errors.add(`${at}.path`, 'must be a safe repository path');
  else if (!declared.has(entry.path)) errors.add(`${at}.path`, 'is not one of the unit paths');
  if (!METHODS.has(entry.method)) errors.add(`${at}.method`, 'must be read or local');
  if (!common.isVisibleText(entry.result, MAX_NOTE)) errors.add(`${at}.result`, 'needs visible text');
  if (entry.method === 'read' && entry.artifact !== null) {
    errors.add(`${at}.artifact`, 'a read-only check keeps no artifact, use null');
  }
  if (entry.method !== 'local') return;
  const file = entry.artifact;
  const inOwnFolder = typeof file === 'string' && common.isRepoPath(file) &&
    file.startsWith(artifactRoot) && file.length > artifactRoot.length;
  if (!inOwnFolder) errors.add(`${at}.artifact`, `a local check needs a file under ${artifactRoot}`);
}

function checkChecks(unit, where, errors) {
  const at = `${where}.checks`;
  if (!Array.isArray(unit.checks)) {
    errors.add(at, 'expected an array');
    return [];
  }
  if (unit.checks.length > MAX_LIST) {
    errors.add(at, `allows at most ${MAX_LIST} entries`);
    return [];
  }
  const declared = new Set(listOf(unit.paths));
  const artifactRoot = `agents/${unit.agent}/artifacts/`;
  unit.checks.forEach((entry, index) => checkOneCheck(entry, `${at}[${index}]`, declared, artifactRoot, errors));
  return unit.checks.filter(isObject);
}

/**
 * Earlier attempts, oldest first. Each came from a different agent than every other attempt and
 * than the current owner, and each happened in an earlier round than the unit's current one.
 */
function checkHistory(unit, where, errors) {
  if (!Array.isArray(unit.history)) {
    errors.add(`${where}.history`, 'expected an array');
    return;
  }
  const usedAgents = new Set();
  let previousRound = 0;
  unit.history.forEach((attempt, index) => {
    const at = `${where}.history[${index}]`;
    if (!hasShape(attempt, SHAPE.attempt, at, errors)) return;
    if (isRound(attempt.round)) {
      if (attempt.round <= previousRound) errors.add(`${at}.round`, 'earlier attempts must go up in round order');
      if (isRound(unit.round) && attempt.round >= unit.round) {
        errors.add(`${at}.round`, 'must come before the current round of the unit');
      }
      previousRound = attempt.round;
    } else {
      errors.add(`${at}.round`, 'must be a positive integer');
    }
    if (!common.isAgentId(attempt.agent)) errors.add(`${at}.agent`, 'needs a lowercase agent id');
    else if (usedAgents.has(attempt.agent)) errors.add(`${at}.agent`, 'each attempt needs a fresh agent');
    usedAgents.add(attempt.agent);
    if (!ATTEMPT_ENDINGS.has(attempt.status)) errors.add(`${at}.status`, 'must be covered, candidate or blocked');
    if (!common.isVisibleText(attempt.reason, MAX_NOTE)) errors.add(`${at}.reason`, 'say why the unit was given out again');
  });
  if (typeof unit.agent === 'string' && usedAgents.has(unit.agent)) {
    errors.add(`${where}.agent`, 'the current owner must be a different agent from earlier attempts');
  }
}

/** The plain fields of a unit: id parts, lists, prior, round, owner and note. */
function checkFields(unit, where, run, errors) {
  ID_PARTS.filter((part) => typeof unit[part] !== 'string' || !SLUG.test(unit[part]))
    .forEach((part) => errors.add(`${where}.${part}`, 'must be a lowercase slug (a-z, 0-9, -)'));
  const expectedId = unitId(unit);
  if (unit.id !== expectedId) errors.add(`${where}.id`, `must be ${common.shown(expectedId)}`);

  distinctStrings(unit.paths, `${where}.paths`, errors, common.isRepoPath, 'repository path', false);
  distinctStrings(unit.topics, `${where}.topics`, errors, isTopic, 'topic file name');
  const findingIds = distinctStrings(unit.findings, `${where}.findings`, errors, isFindingId, 'finding id');

  if (!PRIORS.has(unit.prior)) errors.add(`${where}.prior`, 'must be new, same_source or changed_source');
  if (!isRound(unit.round)) errors.add(`${where}.round`, 'must be a positive integer');
  else if (run && isRound(run.round) && unit.round > run.round) {
    errors.add(`${where}.round`, 'cannot be later than the run round');
  }
  if (unit.agent !== null && !common.isAgentId(unit.agent)) {
    errors.add(`${where}.agent`, 'must be null or a lowercase agent id');
  }
  if (unit.note !== null && !common.isVisibleText(unit.note, MAX_NOTE)) {
    errors.add(`${where}.note`, 'must be null or visible text');
  }
  return findingIds;
}

/** What the unit's status demands of its owner, work, reason and findings. */
function checkStatus(unit, where, findingIds, errors) {
  const status = unit.status;
  const rules = STATUS_RULES[status];
  if (!rules) {
    errors.add(`${where}.status`, `unknown status ${common.shown(status)}`);
    return;
  }
  const checks = checkChecks(unit, where, errors);
  checkHistory(unit, where, errors);

  const owned = unit.agent !== null;
  if (rules.agent && !owned) errors.add(`${where}.agent`, `a ${status} unit needs its owner`);
  if (!rules.agent && owned) errors.add(`${where}.agent`, `a ${status} unit has no owner, use null`);
  if (!rules.work && checks.length > 0) errors.add(`${where}.checks`, `a ${status} unit keeps no checks`);
  if (!rules.work && findingIds.length > 0) errors.add(`${where}.findings`, `a ${status} unit keeps no findings`);
  if (rules.note && unit.note === null) errors.add(`${where}.note`, `a ${status} unit must say why`);

  if (status === 'covered' || status === 'candidate') {
    const checkedPaths = new Set(checks.map((entry) => entry.path));
    listOf(unit.paths).filter((declared) => !checkedPaths.has(declared))
      .forEach((declared) => errors.add(`${where}.paths`, `${common.shown(declared)} was never checked`));
  }
  const findingsProblem = FINDINGS_FOR[status] && FINDINGS_FOR[status](findingIds.length);
  if (findingsProblem) errors.add(`${where}.findings`, findingsProblem);
}

function checkUnit(unit, index, run, errors) {
  const where = `$.units[${index}]`;
  if (!hasShape(unit, SHAPE.unit, where, errors)) return;
  const findingIds = checkFields(unit, where, run, errors);
  checkStatus(unit, where, findingIds, errors);
}

/** Every id a unit names exists in findings.json, and every finding belongs to some unit. */
function crossCheck(ledger, findingsDocument, errors) {
  if (!isObject(findingsDocument) || !Array.isArray(findingsDocument.findings)) {
    errors.add('--findings', 'expected a findings.json document with a findings array');
    return;
  }
  const reported = new Set(findingsDocument.findings.filter(isObject).map((finding) => finding.id));
  const claimed = new Set();
  ledger.units.forEach((unit, index) => {
    if (!isObject(unit) || !Array.isArray(unit.findings)) return;
    unit.findings.forEach((id, slot) => {
      claimed.add(id);
      if (!reported.has(id)) {
        errors.add(`$.units[${index}].findings[${slot}]`, `${common.shown(id)} is not in findings.json`);
      }
    });
  });
  [...reported].filter((id) => !claimed.has(id))
    .forEach((id) => errors.add('--findings', `finding ${common.shown(id)} belongs to no unit`));
}

/** Ids are unique and sorted across units (only units that carry a string id take part). */
function checkOrder(units, errors) {
  const firstAt = new Map();
  units.forEach((unit, index) => {
    if (!isObject(unit) || typeof unit.id !== 'string') return;
    if (firstAt.has(unit.id)) errors.add(`$.units[${index}].id`, `same id as $.units[${firstAt.get(unit.id)}]`);
    else firstAt.set(unit.id, index);
    const before = units[index - 1];
    if (isObject(before) && typeof before.id === 'string' && before.id > unit.id) {
      errors.add(`$.units[${index}].id`, 'units must be sorted by id');
    }
  });
}

/** A run that claims complete must have units and leave each one finished. */
function checkCompleteClaim(run, units, errors) {
  if (!run || run.claim !== 'complete') return;
  if (units.length === 0) errors.add('$.run.claim', 'an empty ledger cannot claim complete');
  units.forEach((unit, index) => {
    if (isObject(unit) && STATUS_RULES[unit.status] && !FINISHED.has(unit.status)) {
      errors.add(`$.units[${index}].status`, `a complete run cannot leave a unit ${unit.status}`);
    }
  });
}

/** Validate a parsed ledger (and optionally its findings). Returns the error lines; empty = valid. */
function validateLedger(ledger, findingsDocument = null) {
  const errors = new common.ErrorList();
  if (!common.checkSize(ledger, errors) || !hasShape(ledger, SHAPE.ledger, '$', errors)) return errors.items;
  if (ledger.format !== FORMAT) errors.add('$.format', `must be ${common.shown(FORMAT)}`);
  const run = checkRun(ledger.run, errors);
  const units = ledger.units;
  if (!Array.isArray(units)) {
    errors.add('$.units', 'expected an array');
    return errors.items;
  }
  if (units.length > MAX_UNITS) {
    errors.add('$.units', `allows at most ${MAX_UNITS} units`);
    return errors.items;
  }
  units.forEach((unit, index) => checkUnit(unit, index, run, errors));
  checkOrder(units, errors);
  checkCompleteClaim(run, units, errors);
  if (findingsDocument !== null && errors.items.length === 0) crossCheck(ledger, findingsDocument, errors);
  return errors.items;
}

function readFindings(file) {
  try {
    return common.readJsonFile(file);
  } catch (problem) {
    const reason = problem instanceof common.InputError ? problem.message : 'unexpected read error';
    throw new common.InputError(`cannot read findings.json: ${reason}`);
  }
}

function summary(ledger) {
  const tally = new Map();
  ledger.units.forEach((unit) => tally.set(unit.status, (tally.get(unit.status) || 0) + 1));
  const parts = [...tally.keys()].sort().map((status) => `${tally.get(status)} ${status}`);
  const head = `${ledger.units.length} unit(s), ${ledger.run.claim} ${ledger.run.profile} run`;
  return parts.length > 0 ? `${head}: ${parts.join(', ')}` : head;
}

function main(argv) {
  const [ledgerFile, ...extra] = argv;
  const withFindings = extra.length === 2 && extra[0] === '--findings';
  if (extra.length > 0 && !withFindings) {
    console.error(`Usage: ${USAGE}`);
    return 2;
  }
  return common.runCli({
    label: 'coverage-ledger.json',
    usage: USAGE,
    argv: ledgerFile === undefined ? [] : [ledgerFile],
    validate: (ledger) => validateLedger(ledger, withFindings ? readFindings(extra[1]) : null),
    describeOk: summary,
  });
}

module.exports = { FORMAT, STATUS_RULES, main, unitId, validateLedger };

if (require.main === module) process.exitCode = main(process.argv.slice(2));
