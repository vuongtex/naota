// Tests of the account-menu block. Run: node test_api_map_menu.js (no browser needed).
// Each case names the behaviour codes of mo-ta.md it covers.
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');

// Sample words of this test, not the page's own; test_api_map_menu_wiring.js checks that the page has every key.
const WORDS = require('../fixtures/api_map_words.json');
const KEYS = ['none', 'count', 'key_to', 'auth', 'auth_hint', 'auth_owner', 'auth_several', 'auth_pack',
  'auth_unsupported', 'refresh', 'refreshing', 'info'].map((k) => 'cs.api_map_' + k);
const FILE = path.join(__dirname, '..', '..', 'dashboard', 'api-map-menu.js');
const cases = [];
function test(codes, name, fn) { cases.push({ codes, name, fn }); }

function esc(text) {
  return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// A page with the app's helpers, then a fresh copy of the block loaded into it.
function load(lang, withInfo) {
  const dict = Object.assign({ 'info.more': 'MORE', 'app.err_cap': 'ERR_CAP' }, WORDS[lang || 'en']);
  globalThis.window = {
    t: (key, vars) => dict[key].replace(/\{(\w+)\}/g, (all, name) => (vars && name in vars ? vars[name] : all)),
    ic: (name) => '<i data-ic="' + name + '"></i>',
    fetchCalls: [],
  };
  if (withInfo) {
    globalThis.window.NaotaInfo = { btn: (label) => '<b class="i">' + label + '</b>', body: (html) => '<p class="ib">' + html + '</p>' };
  }
  delete require.cache[require.resolve(FILE)];
  require(FILE);
  return globalThis.window.NaotaApiMap;
}

function element() {
  return { innerHTML: '', disabled: false, handlers: {}, addEventListener(type, fn) { this.handlers[type] = fn; } };
}

function menu() {
  const parts = { '#cmMap': element(), '[data-m="apimap"]': element(), '#cmNote': element() };
  return { parts, box: parts['#cmMap'], button: parts['[data-m="apimap"]'], note: parts['#cmNote'], querySelector: (sel) => parts[sel] || null };
}

function settle() { return new Promise((resolve) => setImmediate(resolve)); }

// Wire a menu whose status request answers `status` (or fails when it is an Error).
async function shown(status, lang) {
  const api = load(lang);
  const m = menu();
  const calls = [];
  const deps = {
    esc, ic: globalThis.window.ic, WARN_ICON: '<i class="warn"></i>',
    getJson: (url) => { calls.push(url); return status instanceof Error ? Promise.reject(status) : Promise.resolve(status); },
    postJson: (url, body) => { calls.push([url, body]); return deps.answer(); },
  };
  api.wire(m, { id: 'kho 1' }, deps);
  await settle();
  return { m, deps, calls };
}

const FULL = { ok: true, exists: true, operations: 42, verified: 7, kind: 'openapi3', host: 'thu.kholanh.vn',
  auth_style: 'X-Kho-Key: {key}', auth_applied: true, auth_owner: false, auth_reason: '' };

test('L2-33', 'loads in Node without a page and never touches document at load', () => {
  delete globalThis.window;
  assert.strictEqual(typeof document, 'undefined');
  delete require.cache[require.resolve(FILE)];
  const api = require(FILE);
  assert.deepStrictEqual(Object.keys(api), ['html', 'wire']);
  assert.ok(!/\bdocument\b/.test(fs.readFileSync(FILE, 'utf8').replace(/\/\/.*$/gm, '')));
  delete globalThis.NaotaApiMap;
});

test('L2-27 L2-28 5.6', 'html() gives the block only for custom API connections, with the page hooks', () => {
  const api = load('en', true);
  assert.strictEqual(globalThis.window.NaotaApiMap, api);
  assert.strictEqual(api.html({ id: 'a' }), '');
  assert.strictEqual(api.html({ id: 'a', api_gateway: false }), '');
  assert.strictEqual(api.html(null), '');
  const html = api.html({ id: 'a', api_gateway: true });
  assert.strictEqual(html, '<div class="noi-apimap"><div id="cmMap" class="mdon-ghi"></div><b class="i">MORE</b></div>' +
    '<p class="ib">' + WORDS.en['cs.api_map_info'] + '</p>' +
    '<button type="button" class="noi-bang-nut" data-m="apimap"><i data-ic="refresh-cw"></i> Refresh API map</button>');
});

test('L2-28', 'without NaotaInfo the explanation is printed in a chuthich-than block', () => {
  const html = load('vi', false).html({ api_gateway: true });
  assert.ok(html.startsWith('<div class="noi-apimap"><div id="cmMap" class="mdon-ghi"></div></div>' +
    '<div class="chuthich-than">' + WORDS.vi['cs.api_map_info'] + '</div><button '));
  assert.ok(html.endsWith(' Làm mới sơ đồ API</button>'));       // 5.6: the label says what is refreshed
});

test('L2-27 4.2', 'wire() asks the status route with the connection id', async () => {
  const { calls, m } = await shown(FULL);
  assert.deepStrictEqual(calls, ['/connect/api-map?id=kho%201']);
  assert.strictEqual(m.box.innerHTML,
    '<div>API map: 42 operations from OpenAPI 3, 7 ran for real</div>' +
    '<div>Key goes to thu.kholanh.vn · sent as X-Kho-Key: {key}</div>');
});

test('L2-27', 'without deps.getJson the status comes through fetch', async () => {
  const api = load('en');
  const m = menu();
  globalThis.window.fetch = (url) => { globalThis.window.fetchCalls.push(url); return Promise.resolve({ json: () => FULL }); };
  api.wire(m, { id: 'kho' }, { esc, WARN_ICON: '!', postJson: () => Promise.resolve({}) });
  await settle();
  assert.deepStrictEqual(globalThis.window.fetchCalls, ['/connect/api-map?id=kho']);
  assert.ok(m.box.innerHTML.includes('42 operations'));
});

test('L2-29 10.7', 'kind shows as OpenAPI 3, Swagger 2, Postman; unknown kinds as they are', async () => {
  for (const [kind, label] of [['openapi3', 'OpenAPI 3'], ['swagger2', 'Swagger 2'], ['postman', 'Postman'], ['raml', 'raml']]) {
    const { m } = await shown(Object.assign({}, FULL, { kind }), 'vi');
    assert.ok(m.box.innerHTML.startsWith('<div>Sơ đồ API: 42 lệnh từ ' + label + ', 7 đã chạy thật</div>'), kind);
  }
});

test('L2-30 5.6', 'no map or zero operations shows the no-map line', async () => {
  for (const status of [{ ok: true, exists: false, operations: 0, host: 'a.vn' }, Object.assign({}, FULL, { operations: 0 })]) {
    const { m } = await shown(status);
    assert.ok(m.box.innerHTML.startsWith('<div>' + WORDS.en['cs.api_map_none'] + '</div><div>Key goes to '));
  }
  const { m } = await shown({ ok: true, exists: false, operations: 0, host: '', auth_style: '', auth_reason: '' });
  assert.strictEqual(m.box.innerHTML, '<div>' + WORDS.en['cs.api_map_none'] + '</div><div></div>');
});

test('L2-29 L2-30 5.6', 'second line: applied style, hint, owner choice, or the reason it is unknown', async () => {
  const line = async (extra) => (await shown(Object.assign({}, FULL, extra))).m.box.innerHTML.split('</div><div>')[1].replace('</div>', '');
  const host = 'Key goes to thu.kholanh.vn · ';
  assert.strictEqual(await line({}), host + 'sent as X-Kho-Key: {key}');
  assert.strictEqual(await line({ auth_applied: false }), host + WORDS.en['cs.api_map_auth_hint'].replace('{style}', 'X-Kho-Key: {key}'));
  assert.strictEqual(await line({ auth_owner: true }), host + WORDS.en['cs.api_map_auth_owner']);
  assert.strictEqual(await line({ auth_owner: true, auth_applied: false, auth_reason: 'several' }), host + WORDS.en['cs.api_map_auth_owner']);
  for (const reason of ['several', 'pack', 'unsupported']) {
    assert.strictEqual(await line({ auth_style: '', auth_applied: false, auth_reason: reason }), host + WORDS.en['cs.api_map_auth_' + reason]);
  }
  assert.strictEqual(await line({ auth_style: '', auth_applied: false, auth_reason: '' }), 'Key goes to thu.kholanh.vn');
  assert.strictEqual(await line({ auth_style: '', auth_applied: false, auth_reason: 'toString' }), 'Key goes to thu.kholanh.vn');
});

test('5.6', 'text from the server is cleaned before it reaches the page', async () => {
  const evil = '<img src=x onerror=alert(1)>';
  const { m } = await shown(Object.assign({}, FULL, { kind: evil, host: evil, auth_style: evil }));
  assert.ok(!m.box.innerHTML.includes('<img') && m.box.innerHTML.includes('&lt;img src=x'));
  const failed = await shown({ ok: false, error: evil });
  assert.strictEqual(failed.m.box.innerHTML, '<i class="warn"></i> ' + esc(evil));
});

test('L2-31', 'status that cannot load leaves the box empty; a refusal shows the error with the warning icon', async () => {
  const offline = await shown(new Error('offline'));
  assert.strictEqual(offline.m.box.innerHTML, '');
  assert.strictEqual(offline.m.note.innerHTML, '');
  const refused = await shown({ ok: false, error: 'Not a custom API.' });
  assert.strictEqual(refused.m.box.innerHTML, '<i class="warn"></i> Not a custom API.');
  const silent = await shown({ ok: false });
  assert.strictEqual(silent.m.box.innerHTML, '<i class="warn"></i> ERR_CAP');
});

test('L2-31 5.6 4.2', 'Refresh: dimmed while running, box changes at once, note cleared', async () => {
  const { m, deps, calls } = await shown({ ok: true, exists: false, operations: 0, host: 'thu.kholanh.vn' });
  let finish;
  deps.answer = () => new Promise((resolve) => { finish = resolve; });
  const running = m.button.handlers.click();
  await settle();
  assert.strictEqual(m.button.disabled, true);
  assert.strictEqual(m.note.innerHTML, WORDS.en['cs.api_map_refreshing']);
  assert.deepStrictEqual(calls[1], ['/connect/api-map/refresh', { id: 'kho 1' }]);
  assert.strictEqual(m.button.handlers.click(), undefined);      // a second press while running does nothing
  assert.strictEqual(calls.length, 2);
  finish(FULL);
  await running;
  assert.ok(m.box.innerHTML.startsWith('<div>API map: 42 operations'));
  assert.strictEqual(m.note.innerHTML, '');
  assert.strictEqual(m.button.disabled, false);
});

test('L2-31', 'Refresh that fails shows the error in #cmNote and frees the button', async () => {
  const { m, deps } = await shown(FULL);
  const before = m.box.innerHTML;
  for (const [answer, text] of [
    [() => Promise.resolve({ ok: false, error: 'No <file> found.' }), 'No &lt;file&gt; found.'],
    [() => Promise.resolve({ ok: false, busy: true, error: 'Being read.' }), 'Being read.'],
    [() => Promise.resolve({ ok: false }), 'ERR_CAP'],
    [() => Promise.resolve(null), 'ERR_CAP'],
    [() => Promise.reject(new Error('offline')), 'ERR_CAP'],
    [() => { throw new Error('broken helper'); }, 'ERR_CAP'],
  ]) {
    deps.answer = answer;
    await m.button.handlers.click();
    assert.strictEqual(m.note.innerHTML, '<i class="warn"></i> ' + text);
    assert.strictEqual(m.button.disabled, false);
    assert.strictEqual(m.box.innerHTML, before);
  }
});

test('L2-28', 'a menu without the block or without #cmNote does not break', async () => {
  const api = load('en');
  api.wire({ querySelector: () => null }, { id: 'a' }, { esc });
  const m = menu();
  delete m.parts['#cmNote'];
  const deps = { esc, WARN_ICON: '!', getJson: () => Promise.resolve(FULL), postJson: () => Promise.resolve(FULL) };
  api.wire(m, { id: 'a' }, deps);
  await settle();
  await m.button.handlers.click();
  assert.strictEqual(m.button.disabled, false);
});

test('5.6 L2-29', 'both word files carry every key with the same variables', () => {
  for (const key of KEYS) {
    const vars = (text) => (text.match(/\{\w+\}/g) || []).sort().join();
    assert.ok(WORDS.vi[key] && WORDS.en[key], key);
    assert.strictEqual(vars(WORDS.vi[key]), vars(WORDS.en[key]), key);
    assert.ok(!/\u2014/.test(WORDS.vi[key] + WORDS.en[key]), key);
  }
  assert.deepStrictEqual(Object.keys(WORDS.vi).sort(), KEYS.slice().sort());
  assert.deepStrictEqual(Object.keys(WORDS.en).sort(), KEYS.slice().sort());
  assert.strictEqual((WORDS.en['cs.api_map_count'].match(/\{\w+\}/g) || []).sort().join(), '{kind},{n},{v}');
  assert.ok(WORDS.en['cs.api_map_key_to'].includes('{host}'));
  assert.ok(WORDS.en['cs.api_map_auth'].includes('{style}') && WORDS.en['cs.api_map_auth_hint'].includes('{style}'));
});

test('L2-32', 'the explanation says what the map is, the mark, refresh safety and GraphQL', () => {
  const need = {
    vi: ['file mô tả', 'OpenAPI, Swagger hoặc Postman', 'đã chạy thật', 'không đổi cách gửi key đang chạy tốt', 'GraphQL chưa có sơ đồ',
      'vẫn gọi được', 'đều là POST', 'mức Được làm hết'],
    en: ['description file', 'OpenAPI, Swagger or Postman', 'ran for real', 'does not change a key format that is working',
      'GraphQL APIs have no map yet', 'can still call them', 'is a POST', 'the Can do everything level'],
  };
  for (const lang of ['vi', 'en']) {
    for (const phrase of need[lang]) assert.ok(WORDS[lang]['cs.api_map_info'].includes(phrase), lang + ': ' + phrase);
  }
});

test('L2-39 L2-28', 'the longest status keeps to 70 and 100 characters and to five lines of a 360 px screen', async () => {
  const worst = Object.assign({}, FULL, { operations: 5000, verified: 1234, host: 'api.mot-dich-vu-dai.com.', auth_style: 'Authorization: Bearer {key}' });
  assert.strictEqual(worst.host.length, 24);
  const cases = [{}, { auth_applied: false }, { auth_owner: true }, { exists: false }]
    .concat(['several', 'pack', 'unsupported'].map((auth_reason) => ({ auth_style: '', auth_reason })));
  const wrapped = (text) => text.split(' ').reduce((lines, word) => {
    const last = lines[lines.length - 1];
    if (last !== undefined && (last + ' ' + word).length <= 38) lines[lines.length - 1] = last + ' ' + word;
    else lines.push(word);
    return lines;
  }, []).length;
  for (const lang of ['vi', 'en']) {
    for (const extra of cases) {
      const { m } = await shown(Object.assign({}, worst, extra), lang);
      const [top, bottom] = m.box.innerHTML.slice('<div>'.length, -'</div>'.length).split('</div><div>');
      assert.ok(top.length <= 70, lang + ' ' + top.length + ': ' + top);
      assert.ok(bottom.length <= 100, lang + ' ' + bottom.length + ': ' + bottom);
      assert.ok(wrapped(top) + wrapped(bottom) <= 5, lang + ' ' + wrapped(top) + '+' + wrapped(bottom) + ': ' + bottom);
    }
  }
});

test('L2-40 5.6', 'words use the real names on the page: key, Key format, the button that opens the fields', () => {
  for (const key of KEYS) assert.ok(!/khoá|khóa/i.test(WORDS.vi[key].normalize('NFC')), key);
  const names = { vi: ['Cách gửi key', 'Đăng nhập lại hoặc đổi key', 'Link tài liệu hoặc file OpenAPI/Postman', 'Được làm hết', 'Làm mới sơ đồ API'],
    en: ['Key format', 'Sign in again or change key', 'Link to the docs or an OpenAPI/Postman file', 'Can do everything', 'Refresh API map'] };
  for (const lang of ['vi', 'en']) {
    const [field, button, link, level, refresh] = names[lang], w = (k) => WORDS[lang]['cs.api_map_' + k];
    for (const key of ['auth_several', 'auth_unsupported']) assert.ok(w(key).includes(field) && w(key).includes(button), lang + key);
    assert.ok(w('info').includes(link) && w('info').includes(level) && w('none').includes(refresh) && w('refresh') === refresh);
  }
});

(async () => {
  let failed = 0;
  for (const c of cases) {
    try {
      await c.fn();
      console.log('ok    ' + c.name + '  [' + c.codes + ']');
    } catch (error) {
      failed += 1;
      console.log('FAIL  ' + c.name + '  [' + c.codes + ']\n' + (error && error.stack));
    }
  }
  console.log((cases.length - failed) + '/' + cases.length + ' cases passed');
  process.exit(failed ? 1 : 0);
})();
