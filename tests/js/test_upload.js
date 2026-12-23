'use strict';
// Loads upload.js like a script tag, with browser stand-ins that are as strict as a real browser.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(`${__dirname}/../../dashboard/upload.js`, 'utf8');
const plain = (value) => JSON.parse(JSON.stringify(value));

function browser({ realClock = false, onSend = () => {} } = {}) {
  const page = { requests: [], timers: new Map(), now: 0, logged: 0 };
  let lastId = 0;
  const context = vm.createContext({});
  const global = vm.runInContext('this', context);
  const native = (fn) => function (...args) {
    if (this !== undefined && this !== global) throw new TypeError('Illegal invocation');
    return fn(...args);
  };
  class FormData { fields = []; append(...field) { this.fields.push(field); } }
  class XMLHttpRequest {
    upload = {}; readyState = 0; status = 0; responseText = ''; aborted = false;
    constructor() { page.requests.push(this); }
    open(method, url) { Object.assign(this, { method, url, readyState: 1 }); }
    send(form) { this.form = form; onSend(page.requests.length); }
    abort() { if (this.readyState !== 4) { this.aborted = true; this.fail('onabort'); } }
    // Below: what the network does to the request.
    progress(loaded, total = 100, lengthComputable = true) {
      this.upload.onprogress?.({ loaded, total: lengthComputable ? total : 0, lengthComputable });
    }
    sent() { this.upload.onload?.({}); }
    state(readyState, status, responseText) {
      Object.assign(this, { readyState, status, responseText });
      this.onreadystatechange?.({});
    }
    answer(status, body) {
      for (const step of [2, 3, 4]) this.state(step, status, step === 2 ? '' : body);
      this.onload?.({});
    }
    fail(event = 'onerror') { this.state(4, 0, ''); this[event]?.({}); }
  }
  Object.assign(context, {
    FormData, XMLHttpRequest, window: global, console: { error: () => { page.logged++; } },
    setTimeout: native(realClock ? setTimeout : (fn, ms) => page.timers.set(++lastId, { fn, at: page.now + ms }) && lastId),
    clearTimeout: native(realClock ? clearTimeout : (id) => page.timers.delete(id)),
  });
  vm.runInContext(source, context);
  page.pass = (seconds) => {
    const end = page.now + seconds * 1000;
    const next = () => [...page.timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
    for (let due = next(); due; due = next()) {
      page.timers.delete(due[0]); page.now = due[1].at;
      due[1].fn();
    }
    page.now = end;
  };
  page.start = (extra = {}) => {
    const job = { updates: [], outcomes: [] };
    const input = { file: { name: 'orig.jpg' }, name: 'a.jpg', brain: 'b1', onUpdate: (u) => job.updates.push(plain(u)) };
    job.promise = context.naotaUpload.send({ ...input, ...extra });
    job.promise.then((o) => job.outcomes.push(plain(o)));
    return job;
  };
  return page;
}
async function ended(page, job, expected) {
  await new Promise(setImmediate);
  assert.equal(job.outcomes.length, 1);
  for (const [key, value] of Object.entries(expected)) assert.deepEqual(job.outcomes[0][key], value);
  assert.equal(page.timers.size, 0, 'nothing keeps running');
}
const SENDING = (sent, attempt = 1) => ({ phase: 'sending', sent, total: 100, attempt });
const tests = {
  async 'H1 H2 H3 example 1: progress, saving, then 200 with the raw text'() {
    const page = browser(), job = page.start(), [r] = page.requests;
    r.progress(30); r.progress(80); r.progress(100); r.sent();
    assert.deepEqual(job.updates, [SENDING(30), SENDING(80), SENDING(100), { phase: 'saving', attempt: 1 }]);
    r.answer(200, '<html>not json');
    await ended(page, job, { answered: true, status: 200, body: '<html>not json' });
  },
  async 'contract: POST /upload with file, name (or the file own name) and brain'() {
    const page = browser(), file = { name: 'orig.jpg' };
    page.start({ file }); page.start({ file, name: undefined });
    const [{ method, url, form }, unnamed] = page.requests;
    assert.deepEqual([method, url, ...form.fields], ['POST', '/upload', ['file', file, 'a.jpg'], ['brain', 'b1']]);
    assert.equal(unnamed.form.fields[0][2], 'orig.jpg');
  },
  async 'H3 example 5: 413 early, 500 late, or a body that drops or hangs: answered, never resent'() {
    const early = (r) => { r.progress(40); r.state(2, 413, ''); r.state(3, 413, 'why'); };
    const cases = [
      [413, (page, r) => { r.progress(40); r.answer(413, 'why'); }], [500, (page, r) => { r.sent(); r.answer(500, 'why'); }],
      [413, (page, r) => { early(r); r.fail(); }], [413, (page, r) => { early(r); page.pass(95); }],
    ];
    for (const [status, play] of cases) {
      const page = browser(), job = page.start();
      play(page, page.requests[0]);
      await ended(page, job, { answered: true, status, body: 'why' });
      page.pass(300);
      assert.equal(page.requests.length, 1);
    }
  },
  async 'H4 stalled: not before 30 s, soon after, with or without a first byte'() {
    for (const first of [0, 45]) {
      const page = browser(), job = page.start(), [r] = page.requests;
      page.pass(20); r.progress(first);
      page.pass(9.9); r.progress(first); // the same count again is not movement
      page.pass(first ? 20 : 0);
      assert.equal(r.aborted, false);
      page.pass(3.1);
      assert.deepEqual(job.updates.at(-1), { phase: 'retrying', attempt: 2, failure: 'stalled' });
    }
  },
  async 'H4 waking: an event queued behind the overdue timer still saves the upload'() {
    const page = browser(), job = page.start(), [r] = page.requests;
    page.pass(30); r.progress(50); page.pass(29);
    assert.equal(r.aborted, false);
    r.sent(); page.pass(90); r.answer(200, 'ok');
    await ended(page, job, { status: 200 });
  },
  async 'H4 example 4: an answer at 60 s or 89.9 s is fine, silent at 90 s and not resent'() {
    for (const wait of [60, 89.9, 93]) {
      const page = browser(), job = page.start(), [r] = page.requests;
      r.progress(100); // no upload load event: the byte count alone says "all sent"
      page.pass(wait);
      if (wait < 90) r.answer(200, 'ok');
      await ended(page, job, wait < 90 ? { answered: true, status: 200 } : { answered: false, failure: 'silent' });
      page.pass(300);
      assert.equal(page.requests.length, 1);
    }
  },
  async 'H4 H5 H7 example 2: offline before or after all sent, resent from zero, late events ignored'() {
    for (const bytes of [60, 100]) {
      const page = browser(), job = page.start(), [r] = page.requests;
      r.progress(bytes); r.fail();
      assert.deepEqual(job.updates.at(-1), { phase: 'retrying', attempt: 2, failure: 'offline' });
      assert.equal(page.requests.length, 1, 'told before the pause ends');
      page.pass(5);
      const again = page.requests[1];
      assert.ok(again.form.fields.flat().every((value, i) => value === r.form.fields.flat()[i]), 'same file, name, brain');
      again.progress(10);
      const count = job.updates.length;
      r.progress(70); r.sent(); r.answer(200, 'late');
      again.answer(201, 'ok'); again.progress(90); again.fail();
      await ended(page, job, { answered: true, status: 201 });
      assert.deepEqual([job.updates.length, job.updates.at(-1)], [count, SENDING(10, 2)]);
    }
  },
  async 'H4 H5 example 7: browser cannot send, first or second time: its words, no resend after'() {
    for (const bad of [1, 2]) {
      const page = browser({ onSend: (nth) => { if (nth === bad) throw new Error('file is gone'); } }), job = page.start();
      page.pass(60);
      await ended(page, job, { answered: false, failure: 'browser', reason: 'file is gone' });
      assert.equal(page.requests.length, bad);
    }
  },
  async 'H5 example 6: three stalls, then the outcome; the second pause is longer'() {
    const page = browser(), job = page.start(), told = [], sent = [];
    while (page.requests.length < 3) {
      page.pass(0.1);
      if (job.updates.length > told.length) told.push(page.now);
      if (page.requests.length > sent.length + 1) sent.push(page.now);
    }
    const [first, second] = sent.map((at, i) => at - told[i]);
    assert.ok(first > 0 && second > first && second < 10000, `${first} ${second}`);
    page.pass(33);
    await ended(page, job, { answered: false, failure: 'stalled' });
    assert.equal(page.requests.length, 3);
    assert.deepEqual(job.updates.map((u) => u.attempt), [2, 3]);
  },
  async 'H1 H6 example 3: 80 minutes of slow movement is never cut; unknown total gives no numbers'() {
    for (const known of [true, false]) {
      const page = browser(), job = page.start(), [r] = page.requests;
      for (let i = 1; i <= 240; i++) { page.pass(i % 2 ? 10 : 29.9); r.progress(known ? i : 0, 300, known); }
      assert.equal(r.aborted, false);
      assert.equal(job.updates.length, known ? 240 : 0);
      r.answer(200, 'ok');
      await ended(page, job, { status: 200 });
    }
  },
  async 'H7 a page that throws while drawing still gets its outcome'() {
    const page = browser(), job = page.start({ onUpdate: () => { throw new Error('draw'); } });
    page.requests[0].progress(50); page.requests[0].fail(); page.pass(5);
    page.requests[1].sent(); page.requests[1].answer(200, 'ok');
    await ended(page, job, { status: 200 });
    assert.equal(page.logged, 3);
  },
  async 'H8 files sent together stay apart'() {
    const page = browser(), a = page.start({ name: 'a' }), b = page.start({ name: 'b' });
    const [ra, rb] = page.requests;
    ra.progress(10); rb.progress(20); ra.fail(); rb.answer(200, 'B'); page.pass(5);
    assert.equal(page.requests[2].form.fields[0][2], 'a');
    page.requests[2].answer(500, 'A');
    await ended(page, a, { status: 500, body: 'A' });
    await ended(page, b, { status: 200, body: 'B' });
    assert.deepEqual(b.updates, [SENDING(20)]);
  },
  async 'real clock: a dropped send comes back by itself'() {
    const page = browser({ realClock: true }), job = page.start(), began = Date.now();
    page.requests[0].progress(50); page.requests[0].fail();
    while (page.requests.length < 2 && Date.now() - began < 8000) await new Promise((r) => setTimeout(r, 50));
    assert.ok(Date.now() - began >= 1000);
    page.requests[1].sent(); page.requests[1].answer(200, 'ok');
    assert.equal((await job.promise).status, 200);
  },
};
let failed = 0;
(async () => {
  for (const [name, test] of Object.entries(tests)) {
    await test().then(() => console.log('ok   ' + name), (error) => { failed++; console.log('FAIL ' + name, error); });
  }
  console.log(`${Object.keys(tests).length - failed} passed, ${failed} failed`);
  process.exitCode = failed ? 1 : 0;
})();
