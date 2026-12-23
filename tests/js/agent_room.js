// The room both assistant tests play in: ports, a stream the test drives, the element.
'use strict';
const { createDocument, MiniEvent, type, press, settle, basePorts, fakeClock } = require('./mini_dom.js');
const kit = require('../../dashboard/inbox_kit.js');
const { createAgentChat } = require('../../dashboard/inbox_agent_chat.js');

const clock = fakeClock();
const AGENT = { slug: 'mai', name: 'Mai', avatar: '', bot_icon: 'star', bot_name: 'Hoa', brain: 'B/1', picked: false, bot_partner: 'goc', bot_partner_name: 'Goc' };
const MODE = { provider: 'p1', model: 'sieu-5', reasoning: 'low', own_model: false, own_effort: false };
const body = (o) => ({ agent: AGENT, reason: '', session_id: '', mode: { ...MODE }, messages: [], busy: false, ...o });

async function setup(first, extra) {
  const doc = createDocument();
  const streams = [];
  const did = [];
  const conv = { id: 7, bot_id: 5, bot_name: 'Hoa', messages: new Array(44) };
  const base = basePorts({
    face: (o) => `<i class="face">${kit.esc(o.slug)}${o.size}</i>`,
    conv: (id) => (String(id) === '7' ? conv : { ...conv, id }),
    // Each turn is a stream the test drives: on(event), end(body, status, lost). `refuse` fails the next one early.
    openStream: async (path, o) => {
      const { refuse } = base.ports;
      base.ports.refuse = null;
      if (refuse) throw refuse;
      const early = [];
      const x = { path, form: o.form, hear: (ev) => early.push(ev), early };
      x.on = (ev) => x.hear(ev);
      x.answer = new Promise((done) => { x.end = (b, status = 200, lost = false) => { done({ status, body: b, lost }); return settle(); }; });
      streams.push(x);
      return x;
    },
    readStream: (x, on) => { x.early.forEach(on); x.hear = on; return x.answer; },
    sentToCustomer: (id) => did.push(['sent', id]), profileChanged: (id) => did.push(['profile', id]),
    openWorkspace: (slug, session) => did.push(['workspace', slug, session]), openModels: () => did.push(['models']),
    ...extra,
  });
  base.replies['GET /conversations/7/agent-chat'] = first instanceof Error ? first : body(first);
  base.replies['GET /conversations/8/agent-chat'] = body();
  base.replies['/providers'] = { providers: [{ id: 'p1', label: 'Nha A (goi thang)', configured: true }] };
  const chat = createAgentChat(base.ports);
  let el;
  const mount = (id) => { if (el) el.remove(); el = doc.createElement('div'); el.className = 'trolyc-o2'; doc.body.appendChild(el); chat.attach(el, id); };
  mount(7);
  await settle();
  const $ = (q) => el.querySelector(q);
  const s = {
    ...base, doc, streams, did, conv, chat, $, el: () => el, all: (q) => el.querySelectorAll(q),
    attach: (id) => chat.attach(el, id), reopen: () => mount(7),
    stream: (i) => streams[i], last: () => (base.log.toasts.slice(-1)[0] || {}).text,
    gets: (p) => base.log.calls.filter((c) => c.path === p && c.method === 'GET').length,
    show: (q) => { if (!$(q)) throw new Error('missing ' + q); },
    type: (words) => type($('.hthu-cin textarea'), words), send: () => press($('.trolyc-gui')),
    // Typing and sending without taking the caret out of another box.
    type2: (words) => { const x = $('.hthu-cin textarea'); x.value = words; x.dispatchEvent(new MiniEvent('input')); $('.trolyc-gui').click(); },
  };
  return s;
}

module.exports = { setup, AGENT, MODE, body, clock };
