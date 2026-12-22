#!/usr/bin/env node
'use strict';

// Is findings.json a well-formed NAOTA security report?
//   node validate-findings.cjs <findings.json>
// Exit 0 when it is, 1 when it is not (or cannot be read), 2 when the command line is wrong.
//
// Two passes. First a tiny interpreter walks report-schema.json; it knows only the keywords in
// the tables below and treats any other keyword as a broken schema, so a rule can never sit in
// the schema unenforced. Then crossRecordRules() checks what a schema cannot say.

const fs = require('node:fs');
const nodePath = require('node:path');
const common = require('./validate-common.cjs');

const SCHEMA_FILE = nodePath.join(__dirname, 'report-schema.json');
const LEVEL_ORDER = ['info', 'low', 'medium', 'high', 'critical'];

const typeOf = (value) => (value === null ? 'null'
  : Array.isArray(value) ? 'array'
    : Number.isInteger(value) ? 'integer'
      : typeof value);
const fitsType = (value, wanted) => typeOf(value) === wanted ||
  (wanted === 'number' && typeOf(value) === 'integer');
const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);

/** Run `attempt`; '' when it returns, the thrown message when it throws. */
function failure(attempt) {
  try {
    attempt();
    return '';
  } catch (problem) {
    return String(problem && problem.message ? problem.message : problem);
  }
}

/** One canonical text per JSON value (object keys sorted), so equal values compare equal. */
function canon(value) {
  if (Array.isArray(value)) return `[${value.map(canon).join(',')}]`;
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  const pairs = Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canon(value[key])}`);
  return `{${pairs.join(',')}}`;
}

// A failed gate ends the walk at that node: once the shape is wrong, deeper errors are noise.
// Each test answers true, or the message to report.
const GATES = [
  ['const', (value, rule) => canon(value) === canon(rule.const) || `must be ${common.shown(rule.const)}`],
  ['enum', (value, rule) => rule.enum.some((choice) => canon(choice) === canon(value)) ||
    `must be one of ${rule.enum.join(', ')}, got ${common.shown(value)}`],
  ['type', (value, rule) => fitsType(value, rule.type) || `expected ${rule.type}, got ${typeOf(value)}`],
];

// Checks on a value already of the right kind. Each returns a message when the value fails,
// anything falsy when it passes. The order of the keys is the order errors are reported in.
const STRING_CHECKS = {
  minLength: (text, least) => [...text].length < least && `needs at least ${least} character(s)`,
  maxLength: (text, most) => [...text].length > most && `allows at most ${most} characters`,
  pattern: (text, source) => !new RegExp(source, 'u').test(text) && `does not match ${source}`,
  'x-visible': (text, wanted) => wanted && !common.isVisibleText(text, Infinity) && 'must contain visible text',
  'x-repo-path': (text, wanted) => wanted && !common.isRepoPath(text) &&
    `must be a safe path relative to the repository, got ${common.shown(text)}`,
};
const NUMBER_CHECKS = {
  minimum: (number, least) => number < least && `must be at least ${least}`,
};

// Keywords that only describe or hold structure, plus the ones the walker reads itself.
const STRUCTURE_WORDS = ['$schema', '$id', '$comment', '$defs', '$ref', 'title', 'description',
  'properties', 'required', 'additionalProperties', 'items', 'minItems', 'maxItems', 'uniqueItems',
  'oneOf'];
const KNOWN_KEYWORDS = new Set([...STRUCTURE_WORDS, ...GATES.map(([keyword]) => keyword),
  ...Object.keys(STRING_CHECKS), ...Object.keys(NUMBER_CHECKS)]);
const TYPE_NAMES = new Set(['object', 'array', 'string', 'integer', 'number', 'boolean', 'null']);

function runChecks(table, value, rule, where, errors) {
  for (const [keyword, test] of Object.entries(table)) {
    const message = rule[keyword] === undefined ? false : test(value, rule[keyword]);
    if (message) errors.add(where, message);
  }
}

/** The sub-schemas directly under one schema node, each with the path used in messages. */
function childSchemas(node, where) {
  const named = (group, label) => Object.entries(node[group] || {})
    .map(([name, child]) => [child, `${where}.${label}.${name}`]);
  const list = named('properties', 'properties').concat(named('$defs', '$defs'));
  if (node.items !== undefined) list.push([node.items, `${where}.items`]);
  (node.oneOf || []).forEach((child, index) => list.push([child, `${where}.oneOf[${index}]`]));
  return list;
}

class SchemaReader {
  constructor(root) { this.root = root; }

  /** Follow "#/$defs/<name>" links until a rule without $ref is reached. */
  resolve(node) {
    let rule = node;
    let hops = 0;
    while (rule && rule.$ref) {
      hops += 1;
      if (hops > 21) throw new common.InputError('schema $ref chain is too long');
      const name = /^#\/\$defs\/([A-Za-z0-9_]+)$/.exec(rule.$ref);
      const found = name && this.root.$defs && this.root.$defs[name[1]];
      if (!found) throw new common.InputError(`schema $ref not found: ${rule.$ref}`);
      rule = found;
    }
    return rule;
  }

  /** What is wrong with the schema itself: unknown keywords, broken refs, bad patterns. */
  audit() {
    const problems = [];
    const pending = [[this.root, 'schema']];
    while (pending.length > 0) {
      const [node, where] = pending.shift();
      if (!node || typeof node !== 'object' || Array.isArray(node)) {
        problems.push(`${where}: a schema must be an object`);
        continue;
      }
      Object.keys(node).filter((key) => !KNOWN_KEYWORDS.has(key))
        .forEach((key) => problems.push(`${where}: unsupported keyword ${key}`));
      const flaws = [
        node.type !== undefined && !TYPE_NAMES.has(node.type) && `unsupported type ${String(node.type)}`,
        node.pattern !== undefined && failure(() => new RegExp(node.pattern, 'u')) && 'pattern does not compile',
        node.$ref !== undefined && failure(() => this.resolve(node)),
        node.additionalProperties !== undefined && node.additionalProperties !== false &&
          'additionalProperties may only be false',
      ];
      flaws.filter(Boolean).forEach((flaw) => problems.push(`${where}: ${flaw}`));
      pending.push(...childSchemas(node, where));
    }
    return problems;
  }

  check(value, node, where, errors) {
    if (errors.full) return;
    const rule = this.resolve(node);
    if (rule.oneOf) {
      this.pickBranch(value, rule.oneOf, where, errors);
      return;
    }
    for (const [keyword, gate] of GATES) {
      const verdict = rule[keyword] === undefined || gate(value, rule);
      if (verdict !== true) {
        errors.add(where, verdict);
        return;
      }
    }
    const kind = typeOf(value);
    if (kind === 'object') this.walkObject(value, rule, where, errors);
    else if (kind === 'array') this.walkArray(value, rule, where, errors);
    else if (kind === 'string') runChecks(STRING_CHECKS, value, rule, where, errors);
    else if (kind === 'integer' || kind === 'number') runChecks(NUMBER_CHECKS, value, rule, where, errors);
  }

  /**
   * oneOf. When every branch pins its own `status`, the record's status picks the single branch
   * to apply, which gives one clear message instead of three. Otherwise exactly one must match.
   */
  pickBranch(value, branches, where, errors) {
    const rules = branches.map((branch) => this.resolve(branch));
    const tagOf = (rule) => (rule.properties && rule.properties.status ? rule.properties.status.const : undefined);
    if (rules.every((rule) => tagOf(rule) !== undefined)) {
      const status = value && typeof value === 'object' ? value.status : undefined;
      const chosen = rules.find((rule) => tagOf(rule) === status);
      if (chosen) this.check(value, chosen, where, errors);
      else errors.add(`${where}.status`, `must be one of ${rules.map(tagOf).join(', ')}, got ${common.shown(status)}`);
      return;
    }
    const matching = rules.filter((rule) => {
      const trial = new common.ErrorList();
      this.check(value, rule, where, trial);
      return trial.items.length === 0;
    }).length;
    if (matching !== 1) errors.add(where, `must match exactly one allowed shape (matched ${matching})`);
  }

  walkObject(record, rule, where, errors) {
    const fields = rule.properties || {};
    (rule.required || []).filter((name) => !own(record, name))
      .forEach((name) => errors.add(where, `missing ${name}`));
    for (const [name, child] of Object.entries(record)) {
      if (own(fields, name)) this.check(child, fields[name], `${where}.${common.cleanLine(name)}`, errors);
      else if (rule.additionalProperties === false) errors.add(where, `field ${common.shown(name)} is not allowed here`);
    }
  }

  walkArray(list, rule, where, errors) {
    if (rule.minItems !== undefined && list.length < rule.minItems) {
      errors.add(where, `needs at least ${rule.minItems} item(s)`);
    }
    if (rule.maxItems !== undefined && list.length > rule.maxItems) {
      errors.add(where, `allows at most ${rule.maxItems} item(s)`);
      return;
    }
    if (rule.uniqueItems) {
      const firstAt = new Map();
      list.forEach((item, index) => {
        const text = canon(item);
        if (firstAt.has(text)) errors.add(`${where}[${index}]`, `repeats item ${firstAt.get(text)}`);
        else firstAt.set(text, index);
      });
    }
    if (rule.items) list.forEach((item, index) => this.check(item, rule.items, `${where}[${index}]`, errors));
  }
}

/** Rules between fields and between records. Runs only once the schema pass is clean. */
function crossRecordRules(document, errors) {
  const rank = (level) => LEVEL_ORDER.indexOf(level);
  const seenAt = new Map();
  let previousId = null;
  document.findings.forEach((finding, index) => {
    const where = `$.findings[${index}]`;
    if (seenAt.has(finding.id)) errors.add(`${where}.id`, `same id as $.findings[${seenAt.get(finding.id)}]`);
    else seenAt.set(finding.id, index);
    if (previousId !== null && previousId > finding.id) errors.add(`${where}.id`, 'findings must be sorted by id');
    previousId = finding.id;

    if (finding.status === 'confirmed') {
      const { level, impact } = finding.severity;
      if (rank(level) > rank(impact.level)) {
        errors.add(`${where}.severity.level`, `cannot be higher than the shown impact ${impact.level}`);
      }
    } else if (finding.status === 'unproven' && !finding.plan.local && !finding.plan.owner) {
      errors.add(`${where}.plan`, 'needs a local plan, an owner plan, or both');
    }
  });
}

function loadSchema(file = SCHEMA_FILE) {
  let root;
  try {
    root = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    throw new common.InputError('report-schema.json is missing or not valid JSON');
  }
  const reader = new SchemaReader(root);
  const problems = reader.audit();
  if (problems.length > 0) throw new common.InputError(`report-schema.json is not usable: ${problems.join('; ')}`);
  return reader;
}

/** Validate a parsed document. Returns the error lines; an empty list means valid. */
function validateFindings(document, reader = loadSchema()) {
  const errors = new common.ErrorList();
  if (common.checkSize(document, errors)) {
    reader.check(document, reader.root, '$', errors);
    if (errors.items.length === 0) crossRecordRules(document, errors);
  }
  return errors.items;
}

function summary(document) {
  const tally = { confirmed: 0, unproven: 0, refuted: 0 };
  document.findings.forEach((finding) => { tally[finding.status] += 1; });
  return `${document.findings.length} finding(s): ${tally.confirmed} confirmed, ` +
    `${tally.unproven} unproven, ${tally.refuted} refuted`;
}

function main(argv) {
  return common.runCli({
    label: 'findings.json',
    usage: 'node validate-findings.cjs <findings.json>',
    argv,
    validate: (document) => validateFindings(document, loadSchema()),
    describeOk: summary,
  });
}

module.exports = { LEVEL_ORDER, SchemaReader, loadSchema, main, validateFindings };

if (require.main === module) process.exitCode = main(process.argv.slice(2));
