// The next-message suggestion (suggest.js) as both chat screens use it: which file is loaded, what
// each screen hands over, and the order of things around the box. The unit's own rules are in
// test_suggest.js.
//
//     node tests/js/test_suggest_wiring.js
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const read = (name) => fs.readFileSync(path.join(__dirname, '../../dashboard', name), 'utf8');
const { createWindow, createClock, createStore } = require('./chat_frame_kit.js');
const { wire, wiredTab } = require('./chat_wiring_kit.js');
const wiring = read('chat-wiring.js'), teams = read('teams.js'), page = read('index.html');
const after = (text, first, second) => {
  const a = text.indexOf(first), b = text.indexOf(second, a);
  assert.ok(a >= 0, 'missing: ' + first);
  assert.ok(b > a, second + ' must come after ' + first);
  return b;
};
const body = (text, head) => {
  const from = text.indexOf(head);
  assert.ok(from >= 0, 'missing: ' + head);
  const indent = /[\t ]*$/.exec(text.slice(0, from))[0];
  return text.slice(from, text.indexOf('\n' + indent + '}', from));
};

// A chat pane with a stand-in for the controller of suggest.js; `calls` is what it was told.
async function pane(o = {}) {
  const calls = [];
  const note = (name, answer) => (...given) => { calls.push([name, ...given]); return answer; };
  const controller = { suggest: note('suggest'), discard: note('discard'), redraw: note('redraw'), handleKey: (ev) => o.takes === ev.key };
  let options = null;
  const tab = await wiredTab({
    use: ['suggest'],
    parts: { NaotaSuggest: { attach: (given) => { options = given; return controller; } } },
    hosts: { voice: { inCall: () => !!o.call } },
    app: { voice: { inCall: () => !!o.call } },
  });
  const count = (name) => calls.filter((one) => one[0] === name).length;
  const answered = async (words) => { await tab.send(words); tab.server.answer(tab.sid(), 'dạ'); await tab.tick(10); };
  return { tab, calls, count, options, answered };
}

const cases = {
  'the page loads the file and its styles before both screens use it'() {
    after(page, '/static/suggest.js', '/static/chat-wiring.js?v=');
    assert.ok(page.includes('href="/static/suggest.css'));
    assert.ok(!page.includes('chat-suggest'));
  },
  'no rule or class of the replaced drawing is left'() {
    for (const text of [read('style.css'), read('console.css'), wiring, teams]) {
      assert.ok(!/goiy-(mo2|di)|sug-ghosted|has-suggest/.test(text));
    }
  },
  'both screens only call what the controller offers'() {
    const known = ['suggest', 'discard', 'handleKey', 'fieldChanged', 'redraw', 'current', 'pending', 'detach'];
    for (const [text, name] of [[wiring, 'suggest'], [teams, 'suggestTeams'], [teams, 'suggestion']]) {
      const used = [...text.matchAll(new RegExp('\\b' + name + '\\s*\\.(\\w+)\\(', 'g'))].map((m) => m[1]);
      assert.ok(used.length > 0, name);
      assert.deepStrictEqual(used.filter((call) => !known.includes(call)), [], name);
    }
    for (const text of [wiring, teams]) {
      const options = text.slice(text.indexOf('NaotaSuggest.attach({')).slice(0, 900);
      for (const key of ['field', 'composing', 'maxHeight', 'quiet']) assert.ok(options.includes(key + ':'), key);
    }
  },
  'main chat: attached after the listener that sizes the box'() {
    const order = [];
    wire(createWindow({ clock: createClock(1e12), storage: createStore(), session: createStore() }), {
      parts: {
        NaotaChatFrame: { setAiWords() {}, start: () => order.push('box') },
        NaotaSuggest: { attach: () => order.push('suggest') },
      },
    });
    assert.deepStrictEqual(order, ['box', 'suggest']);
  },
  async 'main chat: a suggestion sees a key before Enter sends'() {
    const { tab } = await pane({ takes: 'Enter' });
    await tab.send('gợi ý đang mở');
    assert.deepStrictEqual([tab.messages().length, tab.box()], [0, 'gợi ý đang mở']);
  },
  async 'main chat: asked when a turn ends, never during a voice call'() {
    const { calls, count, answered } = await pane();
    await answered('chào');
    assert.deepStrictEqual(calls.filter((one) => one[0] === 'suggest'),
      [['suggest', [{ role: 'user', text: 'chào' }, { role: 'assistant', text: 'dạ' }]]]);
    assert.ok(count('suggest') === 1);
    const call = await pane({ call: true });
    await call.answered('chào');
    assert.strictEqual(call.count('suggest'), 0);
  },
  async 'main chat: sending, opening another chat and a blank chat drop it'() {
    const { tab, calls, count, answered } = await pane();
    await answered('chào');
    tab.server.seed('b', 2);
    const steps = {
      sending: () => tab.send('hỏi'),
      opening: () => tab.win.NaotaSessions.open('b'),
      'new chat': () => tab.win.NaotaSessions.new(),
      blank: () => tab.win.NaotaSessions.blank(),
    };
    for (const [name, step] of Object.entries(steps)) {
      calls.length = 0;
      await step();
      assert.ok(count('discard') > 0, name);
    }
  },
  async 'main chat: nothing is proposed in a call, while dictating, or while nobody types there'() {
    const { tab, options } = await pane();
    const doc = tab.win.document;
    const card = doc.createElement('div');
    card.setAttribute('id', 'hudVoice');
    doc.body.appendChild(card);
    assert.strictEqual(options.field(), tab.$('chatInput'));
    assert.strictEqual(options.quiet(), true);
    tab.$('chatInput').focus();
    assert.strictEqual(options.quiet(), false);
    card.classList.add('dictating');
    assert.strictEqual(options.quiet(), true);
    const call = await pane({ call: true });
    call.tab.$('chatInput').focus();
    assert.strictEqual(call.options.quiet(), true);
  },
  'Teams: the @ and skill lists see Tab first'() {
    after(teams, 'handleSuggestKey(ev))', 'suggestTeams.handleKey(ev)');
  },
  'Teams: every place that sizes the box brings the grey text along'() {
    after(body(teams, 'function autoGrow('), 'INPUT_MAX_HEIGHT', 'suggestTeams.redraw()');
    after(teams, 'autoGrow(ev.target);', 'suggestTeams.fieldChanged()');
  },
  'Teams: asked after an assistant message; sending and changing team drop it'() {
    assert.ok(/author_kind === 'agent'\) queueNextSuggestion\(/.test(teams));
    assert.ok(/endMic\(\);\s*clearNextSuggestion\(\);/.test(teams));
    assert.ok(/rememberTeam\(\);\s*clearNextSuggestion\(\);/.test(teams));
  },
  'the composer rows keep their own buttons, with no Tab label'() {
    for (const id of ['plusBtn', 'hopcCacthe2', 'mbOpen', 'hopcPhai', 'hopcUnder']) {
      assert.ok(page.includes(`id="${id}"`), id);
    }
  },
  'the four labels exist in every language'() {
    for (const lang of ['vi', 'en']) {
      const words = JSON.parse(read(`i18n/${lang}.json`));
      for (const key of ['sug.menu', 'sug.on', 'sug.off', 'sug.use']) assert.ok(words[key], lang + ' ' + key);
    }
  },
};

(async () => {
  let red = 0;
  for (const [name, run] of Object.entries(cases)) {
    try {
      await run();
      console.log('ok   ' + name);
    } catch (err) {
      red++;
      console.log('FAIL ' + name + '\n     ' + err.message);
    }
  }
  console.log(red ? `${red} FAILED` : 'PASS');
  process.exit(red ? 1 : 0);
})();
