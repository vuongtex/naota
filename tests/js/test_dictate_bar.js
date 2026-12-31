/* The recording bar of the team, customer reply and agent composers (dictate-bar.js): X, meter,
   timer, stop, and Enter or Esc, like the main chat.

       node tests/js/test_dictate_bar.js
*/
'use strict';
const fs = require('fs');
const path = require('path');
const DASH = path.join(__dirname, '../../dashboard');
const read = (file) => fs.readFileSync(path.join(DASH, file), 'utf8');

// Before the fake page exists, composer-dictate.js only hands out its pure helpers.
const helpers = require(path.join(DASH, 'composer-dictate.js'));

let failed = 0;
const check = (name, good) => {
  console.log((good ? 'ok   ' : 'FAIL ') + name);
  if (!good) failed += 1;
};

class Node {
  constructor(tag) {
    Object.assign(this, { tagName: tag.toUpperCase(), children: [], handlers: {}, attrs: {} });
    this.names = new Set();
    this.classList = {
      add: (...names) => names.forEach((name) => this.names.add(name)),
      remove: (...names) => names.forEach((name) => this.names.delete(name)),
      contains: (name) => this.names.has(name),
      toggle: (name, on) => (on ? this.names.add(name) : this.names.delete(name)),
    };
  }
  set className(text) {
    this.names = new Set(text.split(' '));
  }
  setAttribute(name, value) {
    this.attrs[name] = value;
  }
  addEventListener(type, handler) {
    this.handlers[type] = handler;
  }
  appendChild(node) {
    this.insertBefore(node, null);
  }
  insertBefore(node, next) {
    if (node.parentNode) node.parentNode.removeChild(node);
    const at = next ? this.children.indexOf(next) : this.children.length;
    this.children.splice(at, 0, node);
    node.parentNode = this;
  }
  removeChild(node) {
    this.children.splice(this.children.indexOf(node), 1);
    node.parentNode = null;
  }
  get lastElementChild() {
    return this.children[this.children.length - 1];
  }
  contains(node) {
    return node === this || this.children.some((child) => child.contains(node));
  }
  querySelector(tag) {
    return this.children.find((child) => child.tagName === tag.toUpperCase()) || null;
  }
}

const body = new Node('body');
const keys = new Set();
global.document = {
  createElement: (tag) => new Node(tag),
  contains: (node) => body.contains(node),
  activeElement: null,
};
global.window = {
  t: (key) => key,
  addEventListener: (type, handler) => keys.add(handler),
  removeEventListener: (type, handler) => keys.delete(handler),
};
global.requestAnimationFrame = () => 1;
global.cancelAnimationFrame = () => {};
const ticks = new Map();
global.setInterval = (handler) => ticks.set(ticks.size + 1, handler).size;
global.clearInterval = (id) => ticks.delete(id);
let clockNow = 1000000;
Date.now = () => clockNow;
window.NaotaComposerDictate = helpers;
require(path.join(DASH, 'dictate-bar.js'));

function composer() {
  const row = new Node('div');
  ['textarea', 'button', 'button'].forEach((tag) => row.appendChild(new Node(tag)));
  body.appendChild(row);
  return row;
}
const press = (key, target) => {
  const event = { key, target, preventDefault() {}, stopPropagation() {} };
  [...keys].forEach((handler) => handler(event));
};

const calls = [];
const bar = window.NaotaDictateBar.open({
  stop: () => calls.push('stop'),
  cancel: () => calls.push('cancel'),
  send: () => calls.push('send'),
});
let row = composer();
bar.attach(row);
const strip = row.children[2];
const [cross, wave, busy, clock, stop] = strip.children;
check('the bar sits right before Send', strip.names.has('doc-thanh') && row.children.length === 4);
check('X, meter, busy words, timer, stop', wave.tagName === 'CANVAS' && strip.children.length === 5);
check('the box is read only', row.children[0].readOnly && row.names.has('dict-on'));
cross.handlers.click();
stop.handlers.click();
check('X cancels, the square stops', calls.splice(0).join() === 'cancel,stop');

clockNow += 65000;
ticks.get(1)();
check('the timer counts', clock.textContent === '1:05');
press('Enter', body);
press('Enter', row.children[0]);
press('Escape', body);
check('Enter sends, Esc cancels', calls.splice(0).join() === 'send,send,cancel');
press('Enter', row.children[3]);
press('Enter', new Node('textarea'));
check('Enter on a button or in another field is left alone', !calls.length);

const redrawn = composer();
bar.attach(redrawn);
check('a redrawn composer gets the bar', redrawn.contains(strip) && !row.contains(strip));
check('and the old one is free again', !row.children[0].readOnly && !row.names.has('dict-on'));
row = redrawn;

bar.phase('transcribing');
check('rewriting: busy words, stop is off', !busy.hidden && stop.disabled);
clockNow += 600000;
ticks.get(1)();
check('no second stop while rewriting', !calls.length);
bar.phase('idle');
check('done: the composer is back', row.children.length === 3 && !row.names.size);
check('and nothing is left running', !row.children[0].readOnly && !keys.size && !ticks.size);

window.NaotaDictateBar.open({ stop: () => calls.push('stop') });
clockNow += 301000;
[...ticks.values()][0]();
check('five minutes end the recording', calls.join() === 'stop');

const html = read('index.html');
for (const [file, group] of [
  ['teams.js', 'teams'],
  ['conversations.js', 'hoithoai'],
  ['inbox-agent-chat.js', 'hoithoai'],
]) {
  const source = read(file);
  check(
    `${file} opens the bar, feeds the meter and lets go of the words on X`,
    /window\.NaotaDictateBar\.open\(/.test(source) &&
      /onStream: [\w.]+\.stream,\s*onHeard: [\w.]+\.heard,/.test(source) &&
      /\.cancel\(\);/.test(source),
  );
  const line = html.slice(html.indexOf(`"${group}": [`));
  check(`${group} loads dictate-bar.js`, line.slice(0, line.indexOf(']')).includes('dictate-bar.js'));
}
console.log(failed ? `FAIL - test_dictate_bar: ${failed}` : 'PASS - test_dictate_bar');
process.exit(failed ? 1 : 0);
