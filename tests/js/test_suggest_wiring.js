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
const app = read('app.js'), teams = read('teams.js'), page = read('index.html');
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

const cases = {
  'the page loads the file and its styles before both screens use it'() {
    after(page, '/static/suggest.js', '/static/app.js?v=');
    assert.ok(page.includes('href="/static/suggest.css'));
    assert.ok(!page.includes('chat-suggest'));
  },
  'no rule or class of the replaced drawing is left'() {
    for (const text of [read('style.css'), read('console.css'), app, teams]) {
      assert.ok(!/goiy-(mo2|di)|sug-ghosted|has-suggest/.test(text));
    }
  },
  'both screens only call what the controller offers'() {
    const known = ['suggest', 'discard', 'handleKey', 'fieldChanged', 'redraw', 'current', 'pending', 'detach'];
    for (const [text, name] of [[app, 'suggestCtl'], [teams, 'suggestTeams'], [teams, 'suggestion']]) {
      const used = [...text.matchAll(new RegExp('\\b' + name + '\\s*\\.(\\w+)\\(', 'g'))].map((m) => m[1]);
      assert.ok(used.length > 0, name);
      assert.deepStrictEqual(used.filter((call) => !known.includes(call)), [], name);
    }
    for (const text of [app, teams]) {
      const options = text.slice(text.indexOf('NaotaSuggest.attach({')).slice(0, 900);
      for (const key of ['field', 'composing', 'maxHeight', 'quiet']) assert.ok(options.includes(key + ':'), key);
    }
  },
  'main chat: attached after the listener that sizes the box'() {
    after(app, "chatInput.addEventListener('input'", 'window.NaotaSuggest.attach(');
  },
  'main chat: a suggestion sees a key before Enter sends'() {
    after(app.slice(app.indexOf("chatInput.addEventListener('keydown'")), 'suggestCtl.handleKey(ev)', 'shouldSend');
  },
  'main chat: asked when a turn ends, never during a voice call'() {
    const from = app.indexOf('suggestCtl &&');
    assert.ok(/!handsFreeActive\(\)[\s\S]*suggestCtl\s*\.suggest\(/.test(app.slice(from, from + 500)));
  },
  'main chat: sending, opening another chat and a blank chat drop it'() {
    for (const head of ['function sendMessage(', 'function repaintSession(', 'function clearChatView(', 'function clearChat(']) {
      assert.ok(body(app, head).includes('hideSuggest()'), head);
    }
  },
  'main chat: words put in the box without an input event redraw it, once the box has its height'() {
    for (const head of ['function putBackInBox(', 'function putInComposer(']) {
      after(body(app, head), 'chatInput.style.height = Math.min', 'redrawSuggest()');
    }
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

let red = 0;
for (const [name, run] of Object.entries(cases)) {
  try {
    run();
    console.log('ok   ' + name);
  } catch (err) {
    red++;
    console.log('FAIL ' + name + '\n     ' + err.message);
  }
}
console.log(red ? `${red} FAILED` : 'PASS');
process.exit(red ? 1 : 0);
