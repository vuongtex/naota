/* Runs the real chat-wiring.js on the page of chat_frame_kit.js.

   wire(win, o) starts it with stand-ins for the parts it joins and returns what it handed to
   the chat pane (`hosts`), to chat-kit.js (`tools`) and to suggest.js (`suggest`), plus `log`:
   every order given to chat-follow.js.
     o.parts: the page's own names (mdToHtml, NaotaSteps, NaotaGithubRepos...), real or not
     o.app:   what app.js passes to start(); o.globals: fetch, performance, requestAnimationFrame

   wiredTab(o) opens a whole chat whose groups named in o.use come from the real wiring. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { openTab } = require('./chat_frame_kit.js');

const SOURCE = fs.readFileSync(path.join(__dirname, '../../dashboard/chat-wiring.js'), 'utf8');
const nothing = () => {};

function wire(win, { parts = {}, app = {}, globals = {} } = {}) {
  const log = [];
  const out = { log, hosts: null, tools: null, suggest: null, followed: null, aiWords: null };
  const button = win.document.createElement('button');
  button.setAttribute('id', 'moiTinNut');
  const note = (name) => () => { log.push(name); };
  const follow = {
    button, toBottom: note('toBottom'), grew: note('grew'), release: note('release'), isFollowing: note('look'),
    edit(change) { log.push('edit('); change(); log.push(')'); },
  };
  Object.assign(win, {
    followChat(area, options) { out.followed = { area, options }; return follow; },
    NaotaChatKit: { connect(host) { out.tools = host; }, relabel: nothing },
    NaotaMessageActions: { attach: nothing },
    NaotaChatReactions: { create: () => ({}) },
    NaotaMessageGestures: { attach: nothing, hasQuote: nothing, pressQuote: nothing },
    NaotaHoldSheet: { holder: nothing },
    NaotaSuggest: { attach(options) { out.suggest = options; return {}; } },
    NaotaChatFrame: { setAiWords(words) { out.aiWords = words; }, start(hosts) { out.hosts = hosts; } },
  }, parts);
  const voice = { inCall: () => false, speakerBusy: () => false, ...app.voice };
  const picker = app.picker || { options: [] };
  const given = {
    window: win, document: win.document, location: win.location, alert: (words) => win.alert(words),
    fetch: (...a) => win.fetch(...a), performance: { now: () => win.Date.now() }, requestAnimationFrame: (fn) => win.setTimeout(fn, 16), ...globals,
  };
  new Function(...Object.keys(given), SOURCE)(...Object.values(given));
  win.NaotaChatWiring.start({ brain: () => 'brain', borrowed: () => false, keepAsk: () => false, ...app, voice, picker });
  return out;
}

async function wiredTab({ use = [], parts, app, ...o } = {}) {
  const before = (win, hosts) => {
    if (o.before) o.before(win, hosts);
    win.wiring = wire(win, { parts, app });
    use.forEach((group) => { hosts[group] = { ...hosts[group], ...win.wiring.hosts[group] }; });
  };
  const dress = (tab) => {
    const { reload } = tab;
    tab.win.NaotaChatFrame = tab.app;
    return Object.assign(tab, { wiring: tab.win.wiring, reload: async (more) => dress(await reload(more)) });
  };
  return dress(await openTab({ ...o, before }));
}

module.exports = { wire, wiredTab };
