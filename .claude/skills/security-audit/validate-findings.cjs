#!/usr/bin/env node
'use strict';

// Checks findings.json of a NAOTA security audit against report-schema.json, then the rules a
// schema cannot express. Usage: node validate-findings.cjs <findings.json>
// Exit code 0 = valid, 1 = invalid or unreadable, 2 = wrong usage.

const fs = require('node:fs');
const nodePath = require('node:path');
const common = require('./validate-common.cjs');

const SCHEMA_FILE = nodePath.join(__dirname, 'report-schema.json');
const LEVEL_ORDER = ['info', 'low', 'medium', 'high', 'critical'];

// Every keyword the interpreter below understands. An unknown keyword in the schema is an
// error, so nobody can add a rule to the schema and believe it is enforced when it is not.
const KNOWN_KEYWORDS = new Set([
  '$schema', '$id', '$comment', '$defs', '$ref', 'title', 'description',
  'type', 'const', 'enum', 'properties', 'required', 'additionalProperties',
  'items', 'minItems', 'maxItems', 'uniqueItems',
  'minLength', 'maxLength', 'pattern', 'minimum', 'oneOf',
  'x-visible', 'x-repo-path',
]);
const KNOWN_TYPES = new Set(['object', 'array', 'string', 'integer', 'number', 'boolean', 'null']);

function kindOf(value) {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  if (typeof value === 'number' && Number.isInteger(value)) return 'integer';
  return typeof value;
}

function matchesType(value, wanted) {
  const actual = kindOf(value);
  return actual === wanted || (wanted === 'number' && actual === 'integer');
}

/** JSON text with sorted keys, so two equal values always give the same string. */
function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  if (value && typeof value === 'object') {
    const keys = Object.keys(value).sort();
    return `{${keys.map((key) => `${JSON.stringify(key)}:${stableJson(value[key])}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

function charCount(text) {
  let count = 0;
  for (const _ of text) count += 1;
  return count;
}

class SchemaReader {
  constructor(root) {
    this.root = root;
  }

  resolve(node) {
    let current = node;
    for (let hops = 0; current && current.$ref; hops += 1) {
      if (hops > 20) throw new common.InputError('schema $ref chain is too long');
      const match = /^#\/\$defs\/([A-Za-z0-9_]+)$/.exec(current.$ref);
      const target = match && this.root.$defs && this.root.$defs[match[1]];
      if (!target) throw new common.InputError(`schema $ref not found: ${current.$ref}`);
      current = target;
    }
    return current;
  }

  /** List what is wrong with the schema itself (unknown keywords, broken refs, bad patterns). */
  audit() {
    const problems = [];
    const visit = (node, where) => {
      if (!node || typeof node !== 'object' || Array.isArray(node)) {
        problems.push(`${where}: a schema must be an object`);
        return;
      }
      for (const key of Object.keys(node)) {
        if (!KNOWN_KEYWORDS.has(key)) problems.push(`${where}: unsupported keyword ${key}`);
      }
      if (node.type !== undefined && !KNOWN_TYPES.has(node.type)) {
        problems.push(`${where}: unsupported type ${String(node.type)}`);
      }
      if (node.pattern !== undefined) {
        try {
          new RegExp(node.pattern, 'u');
        } catch {
          problems.push(`${where}: pattern does not compile`);
        }
      }
      if (node.$ref !== undefined) {
        try {
          this.resolve(node);
        } catch (problem) {
          problems.push(`${where}: ${problem.message}`);
        }
      }
      if (node.additionalProperties !== undefined && node.additionalProperties !== false) {
        problems.push(`${where}: additionalProperties may only be false`);
      }
      for (const [name, child] of Object.entries(node.properties || {})) {
        visit(child, `${where}.properties.${name}`);
      }
      for (const [name, child] of Object.entries(node.$defs || {})) {
        visit(child, `${where}.$defs.${name}`);
      }
      if (node.items !== undefined) visit(node.items, `${where}.items`);
      (node.oneOf || []).forEach((child, index) => visit(child, `${where}.oneOf[${index}]`));
    };
    visit(this.root, 'schema');
    return problems;
  }

  check(value, node, where, errors) {
    if (errors.full) return;
    const rule = this.resolve(node);

    if (rule.oneOf) {
      this.checkOneOf(value, rule.oneOf, where, errors);
      return;
    }
    if (rule.const !== undefined && stableJson(value) !== stableJson(rule.const)) {
      errors.add(where, `must be ${common.shown(rule.const)}`);
      return;
    }
    if (rule.enum && !rule.enum.some((allowed) => stableJson(allowed) === stableJson(value))) {
      errors.add(where, `must be one of ${rule.enum.join(', ')}, got ${common.shown(value)}`);
      return;
    }
    if (rule.type && !matchesType(value, rule.type)) {
      errors.add(where, `expected ${rule.type}, got ${kindOf(value)}`);
      return;
    }

    switch (kindOf(value)) {
      case 'object':
        this.checkObject(value, rule, where, errors);
        break;
      case 'array':
        this.checkArray(value, rule, where, errors);
        break;
      case 'string':
        this.checkString(value, rule, where, errors);
        break;
      case 'integer':
      case 'number':
        if (rule.minimum !== undefined && value < rule.minimum) {
          errors.add(where, `must be at least ${rule.minimum}`);
        }
        break;
      default:
        break;
    }
  }

  checkOneOf(value, branches, where, errors) {
    const resolved = branches.map((branch) => this.resolve(branch));
    const tagged = resolved.filter((branch) => branch.properties && branch.properties.status &&
      branch.properties.status.const !== undefined);
    if (tagged.length === resolved.length) {
      // Each branch names its own status, so the record's status picks the one rule set.
      const names = tagged.map((branch) => branch.properties.status.const);
      const status = value && typeof value === 'object' ? value.status : undefined;
      const chosen = tagged.find((branch) => branch.properties.status.const === status);
      if (!chosen) {
        errors.add(`${where}.status`, `must be one of ${names.join(', ')}, got ${common.shown(status)}`);
        return;
      }
      this.check(value, chosen, where, errors);
      return;
    }
    let passing = 0;
    for (const branch of resolved) {
      const trial = new common.ErrorList();
      this.check(value, branch, where, trial);
      if (trial.items.length === 0) passing += 1;
    }
    if (passing !== 1) errors.add(where, `must match exactly one allowed shape (matched ${passing})`);
  }

  checkObject(value, rule, where, errors) {
    const properties = rule.properties || {};
    for (const name of rule.required || []) {
      if (!Object.prototype.hasOwnProperty.call(value, name)) errors.add(where, `missing ${name}`);
    }
    for (const name of Object.keys(value)) {
      const place = `${where}.${common.cleanLine(name)}`;
      if (Object.prototype.hasOwnProperty.call(properties, name)) {
        this.check(value[name], properties[name], place, errors);
      } else if (rule.additionalProperties === false) {
        errors.add(where, `field ${common.shown(name)} is not allowed here`);
      }
    }
  }

  checkArray(value, rule, where, errors) {
    if (rule.minItems !== undefined && value.length < rule.minItems) {
      errors.add(where, `needs at least ${rule.minItems} item(s)`);
    }
    if (rule.maxItems !== undefined && value.length > rule.maxItems) {
      errors.add(where, `allows at most ${rule.maxItems} item(s)`);
      return;
    }
    if (rule.uniqueItems) {
      const seen = new Map();
      value.forEach((item, index) => {
        const key = stableJson(item);
        if (seen.has(key)) errors.add(`${where}[${index}]`, `repeats item ${seen.get(key)}`);
        else seen.set(key, index);
      });
    }
    if (rule.items) value.forEach((item, index) => this.check(item, rule.items, `${where}[${index}]`, errors));
  }

  checkString(value, rule, where, errors) {
    const length = charCount(value);
    if (rule.minLength !== undefined && length < rule.minLength) {
      errors.add(where, `needs at least ${rule.minLength} character(s)`);
    }
    if (rule.maxLength !== undefined && length > rule.maxLength) {
      errors.add(where, `allows at most ${rule.maxLength} characters`);
    }
    if (rule.pattern !== undefined && !new RegExp(rule.pattern, 'u').test(value)) {
      errors.add(where, `does not match ${rule.pattern}`);
    }
    if (rule['x-visible'] && !common.isVisibleText(value, Infinity)) {
      errors.add(where, 'must contain visible text');
    }
    if (rule['x-repo-path'] && !common.isRepoPath(value)) {
      errors.add(where, `must be a safe path relative to the repository, got ${common.shown(value)}`);
    }
  }
}

function levelRank(level) {
  return LEVEL_ORDER.indexOf(level);
}

/** Rules across fields and across records, run after the schema passed. */
function checkMeaning(document, errors) {
  const findings = document.findings;
  const firstIndex = new Map();
  findings.forEach((finding, index) => {
    const where = `$.findings[${index}]`;
    const id = finding.id;
    if (firstIndex.has(id)) {
      errors.add(`${where}.id`, `same id as $.findings[${firstIndex.get(id)}]`);
    } else {
      firstIndex.set(id, index);
    }
    if (index > 0 && findings[index - 1].id > id) {
      errors.add(`${where}.id`, 'findings must be sorted by id');
    }

    if (finding.status === 'confirmed') {
      const { level, impact } = finding.severity;
      if (levelRank(level) > levelRank(impact.level)) {
        errors.add(`${where}.severity.level`, `cannot be higher than the shown impact ${impact.level}`);
      }
    }
    if (finding.status === 'unproven' && !finding.plan.local && !finding.plan.owner) {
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
  if (problems.length > 0) {
    throw new common.InputError(`report-schema.json is not usable: ${problems.join('; ')}`);
  }
  return reader;
}

/** Validate an already parsed document. Returns a list of error lines (empty = valid). */
function validateFindings(document, reader = loadSchema()) {
  const errors = new common.ErrorList();
  if (!common.checkSize(document, errors)) return errors.items;
  reader.check(document, reader.root, '$', errors);
  if (errors.items.length === 0) checkMeaning(document, errors);
  return errors.items;
}

function main(argv) {
  return common.runCli({
    label: 'findings.json',
    usage: 'node validate-findings.cjs <findings.json>',
    argv,
    validate: (document) => validateFindings(document, loadSchema()),
    describeOk: (document) => {
      const counts = { confirmed: 0, unproven: 0, refuted: 0 };
      for (const finding of document.findings) counts[finding.status] += 1;
      return `${document.findings.length} finding(s): ${counts.confirmed} confirmed, ` +
        `${counts.unproven} unproven, ${counts.refuted} refuted`;
    },
  });
}

module.exports = { LEVEL_ORDER, SchemaReader, loadSchema, main, validateFindings };

if (require.main === module) process.exitCode = main(process.argv.slice(2));
