// The chat outline (dashboard/chat-marks.js) on a computer, without a mouse: Tab reaches the strip, the list of
// questions opens, Enter on one jumps to it, Escape closes the list.
//
//     node tests/js/test_chat_outline_keyboard.js
const fs = require('fs');
const path = require('path');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}

function node(extra) {
  const listeners = {};
  const classes = new Set();
  return Object.assign(
    {
      style: { setProperty() {} },
      hidden: false,
      parentNode: null,
      classList: {
        add: (c) => classes.add(c),
        remove: (c) => classes.delete(c),
        contains: (c) => classes.has(c),
        toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
      },
      addEventListener: (type, fn) => (listeners[type] = listeners[type] || []).push(fn),
      fire(type, event) {
        const e = Object.assign({ type, preventDefault() {}, stopPropagation() {} }, event);
        (listeners[type] || []).forEach((fn) => fn(e));
      },
      querySelector: () => null,
      querySelectorAll: () => [],
      getBoundingClientRect: () => ({ top: 0 }),
      contains: () => false,
    },
    extra,
  );
}
const question = (text, top) =>
  node({ dataset: { text }, textContent: text, getBoundingClientRect: () => ({ top }) });

const questions = [question('First question', -300), question('Second question', 200)];
const panel = node({ hidden: true });
let focused = null;
const rail = node({
  querySelector: (sel) => (sel === '.dau-hop3' ? panel : null),
  focus() {
    focused = rail;
    host.fire('focusin', { target: rail });
  },
});
const host = node({
  querySelector: (sel) => (sel === '.dau-ray' ? rail : null),
});
let scrolledTo = null;
const area = node({
  scrollTop: 300,
  clientHeight: 500,
  querySelectorAll: () => questions,
  insertBefore: (el) => (el.parentNode = area),
  scrollTo: (o) => (scrolledTo = o.top),
});
const document = node({
  readyState: 'complete',
  body: node(),
  getElementById: (id) => (id === 'chatArea' ? area : null),
  createElement: () => host,
});
const window = node({ innerWidth: 1400, t: (k) => k, getSelection: () => null });

new Function(
  'window',
  'document',
  'MutationObserver',
  'setTimeout',
  'clearTimeout',
  'requestAnimationFrame',
  fs.readFileSync(path.join(__dirname, '../../dashboard/chat-marks.js'), 'utf8'),
)(
  window,
  document,
  class {
    observe() {}
  },
  () => 0,
  () => {},
  (fn) => fn(),
);

check('Tab can stop on the strip', /class="dau-ray"[^>]*tabindex="0"/.test(host.innerHTML));
check('one stop, not one per question', (rail.innerHTML.match(/tabindex="-1"/g) || []).length === 2);
host.fire('focusin', { target: rail });
check('arriving on the strip opens the list', panel.hidden === false);
host.fire('keydown', { key: 'Escape', target: rail });
check('Escape closes the list', panel.hidden === true);
check('and the keyboard stays on the strip', focused === rail);

// Enter on a focused button is a click.
host.fire('click', { target: { closest: () => ({ getAttribute: () => '1' }) } });
check('choosing a question scrolls to it', scrolledTo === 300 + 200 - 12);
check(
  'the focused strip is visible',
  /\.dau-ray:focus-visible/.test(fs.readFileSync(path.join(__dirname, '../../dashboard/style.css'), 'utf8')),
);

console.log(fails ? fails + ' FAIL' : 'ALL OK');
process.exit(fails ? 1 : 0);
