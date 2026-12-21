'use strict';

// Shared pieces of the two security-audit validators (findings and coverage ledger):
// reading an untrusted JSON file without surprises, checking repository paths and text,
// and printing error messages that cannot smuggle control characters into a terminal.

const fs = require('node:fs');
const { TextDecoder } = require('node:util');

const MAX_FILE_BYTES = 5 * 1024 * 1024;
const MAX_DEPTH = 64;
const MAX_VALUES = 500000;
const MAX_ERRORS = 100;
const MAX_SHOWN_CHARS = 200;

// Something a reader can actually see: not only spaces, control or invisible format characters.
const HAS_VISIBLE_CHAR = /[^\p{White_Space}\p{Cc}\p{Cf}\p{Default_Ignorable_Code_Point}]/u;
// Characters that have no business in a file path or in a diagnostic line.
const HIDDEN_CHARS = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/gu;
const HIDDEN_CHAR_TEST = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/u;
// Names Windows refuses as a file or folder, with or without an extension.
const WINDOWS_DEVICE_NAME = /^(con|prn|aux|nul|clock\$|conin\$|conout\$|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3])(\..*)?$/iu;
// Agent folders: lowercase so two ids never collide on a case-insensitive disk.
const AGENT_ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;

class InputError extends Error {}

/** True when the string has no unpaired UTF-16 surrogate (so it encodes to valid UTF-8). */
function isWellFormed(text) {
  if (typeof text.isWellFormed === 'function') return text.isWellFormed();
  return !/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(text);
}

function isVisibleText(value, maxLength = 20000) {
  return typeof value === 'string' && value.length <= maxLength && isWellFormed(value) &&
    HAS_VISIBLE_CHAR.test(value);
}

/**
 * A path written relative to the repository root, the same on Linux and Windows:
 * forward slashes only, no drive, no "~", no "." or ".." step, no hidden characters,
 * no step ending in a space or dot, no Windows device name.
 */
function isRepoPath(value) {
  if (typeof value !== 'string' || value === '' || value.length > 4096) return false;
  if (!isWellFormed(value) || HIDDEN_CHAR_TEST.test(value)) return false;
  if (value !== value.trim() || value.includes('\\') || value.includes(':')) return false;
  if (value.startsWith('/') || value.startsWith('~')) return false;
  return value.split('/').every((step) =>
    step !== '' && step !== '.' && step !== '..' && !/[ .]$/.test(step) &&
    !WINDOWS_DEVICE_NAME.test(step));
}

function isAgentId(value) {
  return typeof value === 'string' && AGENT_ID.test(value) && !WINDOWS_DEVICE_NAME.test(value);
}

/** Make a value safe to print: hidden characters become \u{..}, long strings are cut. */
function shown(value) {
  let text;
  if (typeof value === 'string') {
    text = value.length > MAX_SHOWN_CHARS ? `${value.slice(0, MAX_SHOWN_CHARS)}...` : value;
    text = JSON.stringify(text);
  } else {
    try {
      text = JSON.stringify(value);
    } catch {
      text = undefined;
    }
    if (text === undefined) text = String(value);
    if (text.length > MAX_SHOWN_CHARS) text = `${text.slice(0, MAX_SHOWN_CHARS)}...`;
  }
  return cleanLine(text);
}

function cleanLine(text) {
  return String(text).replace(HIDDEN_CHARS, (ch) => `\\u{${ch.codePointAt(0).toString(16)}}`);
}

/** An error list that stops growing at MAX_ERRORS so a hostile file cannot flood the output. */
class ErrorList {
  constructor() {
    this.items = [];
  }

  get full() {
    return this.items.length >= MAX_ERRORS;
  }

  add(where, message) {
    if (!this.full) this.items.push(cleanLine(`${where}: ${message}`));
  }
}

/**
 * Read a JSON file the audited repository may have influenced. Refuses links and
 * non-regular files, files over MAX_FILE_BYTES, and bytes that are not UTF-8.
 * The size is checked on the open handle too, so a file that grows mid-read is refused.
 */
function readJsonFile(file) {
  let info;
  try {
    info = fs.lstatSync(file);
  } catch {
    throw new InputError('file not found or not readable');
  }
  if (info.isSymbolicLink()) throw new InputError('refusing a symbolic link');
  if (!info.isFile()) throw new InputError('not a regular file');
  if (info.size > MAX_FILE_BYTES) throw new InputError(`larger than ${MAX_FILE_BYTES} bytes`);

  const noFollow = fs.constants.O_NOFOLLOW || 0;
  let handle;
  try {
    handle = fs.openSync(file, fs.constants.O_RDONLY | noFollow);
  } catch {
    throw new InputError('could not open the file');
  }
  let bytes;
  try {
    const opened = fs.fstatSync(handle);
    if (!opened.isFile() || opened.ino !== info.ino || opened.dev !== info.dev) {
      throw new InputError('the file changed while it was being opened');
    }
    const buffer = Buffer.alloc(MAX_FILE_BYTES + 1);
    let filled = 0;
    for (;;) {
      const got = fs.readSync(handle, buffer, filled, buffer.length - filled, null);
      if (got === 0) break;
      filled += got;
      if (filled > MAX_FILE_BYTES) throw new InputError(`larger than ${MAX_FILE_BYTES} bytes`);
    }
    bytes = buffer.subarray(0, filled);
  } finally {
    fs.closeSync(handle);
  }

  let text;
  try {
    text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: false }).decode(bytes);
  } catch {
    throw new InputError('not valid UTF-8');
  }
  try {
    return JSON.parse(text);
  } catch {
    throw new InputError('not valid JSON');
  }
}

/** Walk the parsed value once; refuse documents that nest too deep or hold too many values. */
function checkSize(root, errors) {
  const stack = [[root, 1]];
  let count = 0;
  while (stack.length > 0) {
    const [value, depth] = stack.pop();
    count += 1;
    if (count > MAX_VALUES) {
      errors.add('$', `more than ${MAX_VALUES} values`);
      return false;
    }
    if (depth > MAX_DEPTH) {
      errors.add('$', `nested deeper than ${MAX_DEPTH} levels`);
      return false;
    }
    if (typeof value === 'string' && !isWellFormed(value)) {
      errors.add('$', 'a string holds an unpaired surrogate');
      return false;
    }
    if (value && typeof value === 'object') {
      for (const child of Object.values(value)) stack.push([child, depth + 1]);
    }
  }
  return true;
}

/** Shared command-line frame: read, check, print, exit code 0 on success. */
function runCli({ label, usage, argv, validate, describeOk }) {
  const file = argv[0];
  if (!file) {
    console.error(`Usage: ${usage}`);
    return 2;
  }
  let data;
  try {
    data = readJsonFile(file);
  } catch (problem) {
    const reason = problem instanceof InputError ? problem.message : 'unexpected read error';
    console.error(`FAIL: cannot read ${label}: ${reason}`);
    return 1;
  }
  let errors;
  try {
    errors = validate(data, argv.slice(1));
  } catch (problem) {
    const reason = problem instanceof InputError ? problem.message : 'unexpected validation error';
    console.error(`FAIL: ${cleanLine(reason)}`);
    return 1;
  }
  for (const line of errors) console.error(`ERROR ${line}`);
  if (errors.length > 0) {
    const capped = errors.length >= MAX_ERRORS ? ` (stopped after ${MAX_ERRORS})` : '';
    console.error(`FAIL: ${errors.length} problem(s) in ${label}${capped}`);
    return 1;
  }
  console.log(`OK: ${describeOk(data)}`);
  return 0;
}

module.exports = {
  MAX_DEPTH,
  MAX_ERRORS,
  MAX_FILE_BYTES,
  MAX_VALUES,
  ErrorList,
  InputError,
  checkSize,
  cleanLine,
  isAgentId,
  isRepoPath,
  isVisibleText,
  isWellFormed,
  readJsonFile,
  runCli,
  shown,
};
