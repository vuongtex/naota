/* The brain map's count line and the brain picker always show the same numbers.

       node tests/js/test_brain_map_counts.js

   The faults: just after opening, the picker button said "45" (files) while the map said "38 node"
   (same-named files are one dot), until the list was opened once; and a brain past the server's ceiling
   read "50000+" in the picker but a bare "50000 node" on the map. Here the real brain-picker.js and the
   real count section of app.js run together on a small fake page. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '../..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const picker = require('../../dashboard/brain-picker.js');
const vi = JSON.parse(read('dashboard/i18n/vi.json'));

const failed = [];
async function runCase(label, body) {
  try {
    await body();
    console.log('ok   ' + label);
  } catch (err) {
    console.log('FAIL ' + label + ': ' + err.message);
    failed.push(label);
  }
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));

// A page with the map's count line, the hidden select and the picker. `answers` maps a brain value to what
// GET /graph/counts says; `asked` lists the calls.
function openPage(brains, answers) {
  const listeners = {};
  const asked = [];
  const element = () => ({
    classList: { add() {}, remove() {} },
    dataset: {},
    setAttribute() {},
    addEventListener() {},
    innerHTML: '',
    textContent: '',
  });
  const line = element();
  const button = element();
  const select = {
    ...element(),
    value: brains[0].value,
    options: brains.map((b) => ({
      value: b.value,
      textContent: b.name,
      parentNode: null,
      dataset: { brainLabel: b.name, brainName: b.name, notes: b.notes },
    })),
    parentNode: { insertBefore() {} },
  };
  const window = {
    addEventListener: (type, fn) => (listeners[type] = listeners[type] || []).push(fn),
    dispatchEvent: (event) => (listeners[event.type] || []).forEach((fn) => fn(event)),
    t: (key, vars) => String(vi[key] || key).replace(/\{(\w+)\}/g, (_, name) => vars[name]),
    fetch: (url) => {
      asked.push(url);
      const value = decodeURIComponent(url.split('=')[1]);
      return Promise.resolve({ ok: true, json: () => Promise.resolve(answers[value]) });
    },
  };
  const sandbox = vm.createContext({
    window,
    console,
    CustomEvent: function (type, init) {
      return { type, detail: init.detail };
    },
    document: {
      getElementById: (id) => ({ graphStats: line, graphSource: select })[id] || null,
      createElement: () => button,
    },
  });
  const app = read('dashboard/app.js');
  const section = app.slice(
    app.indexOf("const graphStats = document.getElementById('graphStats');"),
    app.indexOf("const graphSource = document.getElementById('graphSource');"),
  );
  vm.runInContext(section + '\n;window.draw = drawGraphStats;', sandbox);
  const startPicker = () => vm.runInContext(read('dashboard/brain-picker.js'), sandbox);
  const onButton = () => (/chonnao-nut-so">([^<]*)</.exec(button.innerHTML) || [])[1] || '';
  return { window, asked, line, select, startPicker, onButton };
}

(async () => {
  await runCase('the button takes the map numbers at once, with no request', () => {
    const page = openPage([{ value: 'brain', name: 'Main', notes: '45' }], {});
    page.startPicker();
    page.window.draw('brain', 38, 12);
    assert.equal(page.line.textContent, '38 node · 12 liên kết');
    assert.equal(page.onButton(), '38');
    page.window.draw('brain', 39, 13); // a note grew while the page was open
    assert.equal(page.onButton(), '39');
    assert.deepEqual(page.asked, []);
  });

  await runCase('a map drawn before the picker loads is not missed', () => {
    const page = openPage([{ value: 'brain', name: 'Main', notes: '45' }], {});
    page.window.draw('brain', 38, 12);
    page.startPicker();
    assert.equal(page.onButton(), '38');
  });

  await runCase('more notes listed than dots drawn: "+" on both, still no request', () => {
    const page = openPage([{ value: 'brain', name: 'Main', notes: '50019' }], {});
    page.startPicker();
    page.window.draw('brain', 50000, 1999);
    assert.equal(page.line.textContent, '50000+ node · 1999 liên kết');
    assert.equal(page.onButton(), '50000+');
    page.window.draw('brain', 50001, 1999); // a live note keeps the "+"
    assert.equal(page.line.textContent, '50001+ node · 1999 liên kết');
    assert.equal(page.onButton(), '50001+');
    assert.deepEqual(page.asked, []);
  });

  await runCase('an outside folder at the ceiling: the server decides about the "+"', async () => {
    for (const capped of [true, false]) {
      const page = openPage([{ value: 'path:D:/big', name: 'big', notes: '' }], {
        'D:/big': { nodes: 50000, links: 7, capped },
      });
      page.startPicker();
      page.window.draw('path:D:/big', 50000, 7);
      await settle();
      assert.equal(page.asked.length, 1);
      assert.equal(page.line.textContent, capped ? '50000+ node · 7 liên kết' : '50000 node · 7 liên kết');
      assert.equal(page.onButton(), capped ? '50000+' : '50000');
    }
  });

  await runCase('the numbers of one brain never land on another', () => {
    const page = openPage(
      [
        { value: 'brain', name: 'Main', notes: '50019' },
        { value: 'path:D:/b', name: 'B', notes: '5' },
      ],
      {},
    );
    page.startPicker();
    page.window.draw('brain', 50000, 1);
    page.window.draw('path:D:/b', 5, 2);
    assert.equal(page.line.textContent, '5 node · 2 liên kết');
    page.window.dispatchEvent({ type: 'naota:brain-counts', detail: { value: 'brain', capped: true } });
    assert.equal(page.line.textContent, '5 node · 2 liên kết');
  });

  await runCase('the ceiling is the one the server counts to', () => {
    const server = /^DEFAULT_MAX_NOTES = ([\d_]+)/m.exec(read('server/note_scan.py'));
    assert.equal(picker.COUNT_CEILING, Number(server[1].replace(/_/g, '')));
  });

  await runCase('the counts of a row run under its buttons, so a phone shows them whole', () => {
    const css = read('dashboard/style.css');
    assert.ok(/\.bp-acts \{ grid-area: 1 \/ 3; \}/.test(css));
    assert.ok(/\.chonnao-duoi \{ grid-area: 2 \/ 2 \/ 3 \/ 4; \}/.test(css));
  });

  if (failed.length) process.exit(1);
  console.log('OK - test_brain_map_counts: all pass');
})();
