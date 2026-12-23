/* The Chatbot page with the network down: what the owner reads on the Stats, Channels and Conversations tabs.

       node tests/js/test_chatbot_offline.js

   `reachServer`, `api` and `readAiStream` of conversations.js run for real, with the real dictionaries; `fetch` is
   played by the test. */
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
const PAGE = read('conversations.js');
const WORDS = { vi: JSON.parse(read('i18n/vi.json')), en: JSON.parse(read('i18n/en.json')) };

/** The source of one function of the page's outer scope (closed by a brace one tab in). */
function sourceOf(name) {
  const from = PAGE.indexOf(`\tasync function ${name}(`);
  assert.ok(from >= 0, `conversations.js has no ${name}`);
  return PAGE.slice(from, PAGE.indexOf('\n\t}\n', from) + 3);
}

/** The page's own request code, over a pretend network. */
function requests(network, lang = 'vi') {
  const t = (key, vars) => (WORDS[lang][key] || key).replace(/\{(\w+)\}/g, (slot, name) => String((vars || {})[name] ?? slot));
  const code = ['reachServer', 'api', 'readAiStream'].map(sourceOf).join('\n');
  return new Function('fetch', 'window', `${code}\nreturn { reachServer, api, readAiStream };`)(network, { t });
}

const answer = (status, body) => ({
  ok: status < 400, status, json: async () => (body === undefined ? JSON.parse('<html>') : body),
});
const failure = (work) => work.then(() => assert.fail('it should have failed'), (err) => err);
/** What Chrome, Firefox and Safari throw when there is no network. */
const BROWSER_WORDS = ['Failed to fetch', 'NetworkError when attempting to fetch resource.', 'Load failed'];

let red = 0;
async function test(name, run) {
  try {
    await run();
    console.log('ok   ' + name);
  } catch (err) {
    red++;
    console.log('FAIL ' + name + '\n     ' + err.message);
  }
}

(async () => {
  await test('no network: the message is ours, in the language of the page, whatever the browser says', async () => {
    for (const lang of ['vi', 'en']) {
      for (const words of BROWSER_WORDS) {
        const thrown = new TypeError(words);
        const err = await failure(requests(async () => { throw thrown; }, lang).api('/conversations'));
        assert.strictEqual(err.message, WORDS[lang]['cb.net_down']);
        assert.ok(!err.message.includes(words));
        assert.strictEqual(err.cause, thrown); // still there for whoever reads the console
      }
    }
  });

  await test('the sentence is short, plain and tells the owner what to do, in both languages', () => {
    assert.ok(/mạng/.test(WORDS.vi['cb.net_down']) && /thử lại/.test(WORDS.vi['cb.net_down']));
    assert.ok(/try again/.test(WORDS.en['cb.net_down']));
    for (const lang of ['vi', 'en']) assert.ok(WORDS[lang]['cb.net_down'].length <= 100);
  });

  await test('a request the page cancelled stays an AbortError', async () => {
    const stopped = Object.assign(new Error('The user aborted a request.'), { name: 'AbortError' });
    assert.strictEqual(await failure(requests(async () => { throw stopped; }).api('/x')), stopped);
  });

  await test('what the server says is kept word for word; without words the status code shows', async () => {
    const said = await failure(requests(async () => answer(400, { ok: false, error: 'Tên tag đang trống' })).api('/x'));
    assert.strictEqual(said.message, 'Tên tag đang trống');
    const refused = await failure(requests(async () => answer(200, { ok: false, error: 'Hết hạn' })).api('/x'));
    assert.strictEqual(refused.message, 'Hết hạn');
    const silent = await failure(requests(async () => answer(502)).api('/x'));
    assert.strictEqual(silent.message, WORDS.vi['cb.loi_ma'].replace('{ma}', '502'));
  });

  await test('a good answer comes through untouched, and the request goes out as asked', async () => {
    const calls = [];
    const page = requests(async (...call) => { calls.push(call); return answer(200, { ok: true, n: 3 }); });
    const init = { method: 'POST' };
    assert.deepStrictEqual(await page.api('/a', init), { ok: true, n: 3 });
    await page.api('/b');
    assert.deepStrictEqual(calls, [['/a', init], ['/b', {}]]);
    assert.strictEqual(calls[0][1], init);
  });

  await test('the network drops while the A.I. writes a draft: counted as lost, not a browser message', async () => {
    const parts = ['data: {"type":"stage","stage":"read"}\n\n'];
    const streamed = (ending) => ({
      status: 200,
      headers: { get: () => 'text/event-stream' },
      body: { getReader: () => ({ read: async () => (parts.length ? { value: Buffer.from(parts.shift()) } : ending()) }) },
    });
    const seen = [];
    const page = requests(async () => assert.fail('no request here'));
    const outcome = await page.readAiStream(streamed(() => { throw new TypeError('network error'); }), (evt) => seen.push(evt.stage));
    assert.deepStrictEqual(outcome, { status: 0, body: {}, lost: true });
    assert.deepStrictEqual(seen, ['read']);
    const stopped = Object.assign(new Error('stopped'), { name: 'AbortError' });
    assert.strictEqual(await failure(page.readAiStream(streamed(() => { throw stopped; }), () => {})), stopped);
  });

  await test('one door: conversations.js has a single fetch, and the hosts of the other two tabs have none', () => {
    assert.strictEqual((PAGE.match(/\bfetch\(/g) || []).length, 1);
    for (const file of ['shop-stats-tab.js', 'shop-stats.js', 'channel-desk-host.js', 'channel-desk.js']) {
      assert.ok(!/\bfetch\(|XMLHttpRequest/.test(read(file)), file);
    }
    assert.ok(read('shop-stats-tab.js').includes('host.api(path') && read('channel-desk-host.js').includes('page.api('));
  });

  if (red) {
    console.log(`\nFAIL ${red} test(s) in test_chatbot_offline`);
    process.exit(1);
  }
  console.log('\nOK - test_chatbot_offline');
})();
