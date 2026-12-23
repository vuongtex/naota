/* The test bench: a server that behaves like the real one, a page around it,
   and a tiny runner. */
'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const { createWindow, createClock, createStore, Event, CustomEvent } = require('./chat_frame_dom.js');

const load = (name) => require(path.join(__dirname, '..', '..', 'dashboard', name));
const frames = load('chat-frame.js');

/* Stores a message before it confirms it; a known id is `dup`; a busy chat refuses;
   an extra message for a chat it does not know is ignored without a word. */
class Server {
  constructor(clock) {
    Object.assign(this, { clock, chats: new Map(), seen: new Map(), running: new Map(), socks: [], got: [], http: [], waiting: new Map() });
    Object.assign(this, { up: true, web: true, deaf: false, nextId: 0, nextSteer: 0, steerMode: 'live', auth: { auth_required: false, authed: true }, routes: {}, delay: 0 });
  }
  add(sid, role, content, more) {
    if (!this.chats.has(sid)) this.chats.set(sid, { title: 'x', brain: 'brain', messages: [] });
    this.nextId += 1;
    const m = { id: this.nextId, role, content, ts: this.clock.now() / 1000, content_sha: `s${this.nextId}`, reaction: null, agent_reactions: [], pinned: false, ...more };
    this.chats.get(sid).messages.push(m);
    return m;
  }
  // Several messages share a second on purpose.
  seed(sid, n) { for (let i = 1; i <= n; i += 1) this.add(sid, i % 2 ? 'user' : 'assistant', `${i % 2 ? 'hỏi' : 'đáp'} ${i}`, { ts: 1000 + Math.floor(i / 3) }); }
  contents(sid) { return this.chats.get(sid).messages.map((m) => m.content); }

  // ---- the live line
  sock(win) {
    const server = this;
    return class {
      constructor(url) {
        Object.assign(this, { url, readyState: 0, win });
        server.socks.push(this);
        Promise.resolve().then(() => server.accept(this));
      }
      send(s) { if (this.readyState !== 1) throw new Error('closed'); if (!this.dead) server.take(this, JSON.parse(s)); }
      close() { this.readyState = 3; }
    };
  }
  accept(s) {
    if (s.readyState === 3 || this.hang) return;
    if (!this.up) { this.cutOne(s); return; }
    s.readyState = 1;
    if (s.onopen) s.onopen();
    this.to(s, { type: 'hello', running: Array.from(this.running, ([session_id, text]) => ({ session_id, text })), resumes: [], capabilities: [], stop_tag: 1 });
  }
  cutOne(s) { s.readyState = 3; if (s.onclose) s.onclose({ code: 1006, wasClean: false }); }
  cut() { this.open().forEach((s) => this.cutOne(s)); }
  down() { this.up = false; this.web = false; this.cut(); }
  back() { this.up = true; this.web = true; }
  die() { this.socks.forEach((s) => { s.dead = true; }); } // open for the browser, gone in truth
  open() { return this.socks.filter((s) => s.readyState < 2); }
  to(s, f) { if (s.readyState === 1 && !s.dead && s.onmessage) s.onmessage({ data: JSON.stringify(f) }); }
  all(f) { this.socks.slice().forEach((s) => this.to(s, f)); }
  take(s, f) {
    this.got.push(f);
    if (f.action === 'ping') { this.to(s, { type: 'pong' }); return; }
    if (this.deaf || f.action === 'typing') return; // deaf: lost on the way
    if (f.action === 'stop') { this.stop(f.session_id); return; }
    if (f.action === 'steer') { this.steer(s, f); return; }
    if (f.action) return;
    const { session_id: sid, client_msg_id: id } = f;
    const reply = (more) => { if (!this.noAck) this.to(s, { type: 'chat_ack', session_id: sid, client_msg_id: id, dup: false, running: this.running.has(sid), rejected: false, ...more }); };
    if (id && this.seen.has(id)) { reply({ dup: true }); return; }
    if (this.running.has(sid) || this.refuse) {
      reply({ rejected: true });
      this.to(s, { type: 'error', session_id: sid, content: 'đang bận' });
      if (this.refuse) this.to(s, { type: 'turn_done', session_id: sid });
      return;
    }
    this.seen.set(id, true);
    this.add(sid, 'user', f.message);
    this.running.set(sid, '');
    reply({ running: true });
  }
  steer(s, f) {
    const sid = f.session_id;
    if (!this.chats.has(sid)) return;
    this.add(sid, 'user', f.message);
    this.nextSteer += 1;
    const mode = !this.running.has(sid) ? 'after' : f.goal ? 'goal' : this.steerMode;
    this.waiting.set(sid, (this.waiting.get(sid) || []).concat({ id: this.nextSteer, client: f.client_id }));
    if (!this.noAck) this.to(s, { type: 'steer_ack', session_id: sid, client_id: f.client_id, steer_id: this.nextSteer, mode });
  }
  news(type, sid) {
    const list = this.waiting.get(sid) || [];
    this.waiting.delete(sid);
    this.all({ type, session_id: sid, ids: list.map((x) => x.id), client_ids: list.map((x) => x.client) });
  }
  stop(sid) { if (this.running.delete(sid) && !this.lateGoodbye) this.all({ type: 'turn_done', session_id: sid }); }

  // ---- playing a turn
  start(sid) { this.running.set(sid, ''); this.all({ type: 'status', session_id: sid, content: 'đang nghĩ' }); }
  say(sid, text) { this.running.set(sid, (this.running.get(sid) || '') + text); this.all({ type: 'stream', session_id: sid, content: text }); }
  answer(sid, text, more) { this.add(sid, 'assistant', text); this.all({ type: 'response', session_id: sid, content: text, ...more }); this.end(sid); }
  end(sid) { this.running.delete(sid); this.all({ type: 'turn_done', session_id: sid }); }
  restart() { this.running.clear(); this.waiting.clear(); this.cut(); }

  // ---- plain addresses
  asked(start) { return this.http.filter((f) => f.url.startsWith(start)); }
  fetch(url, init) {
    const b = init && init.body;
    const f = { url, method: (init && init.method) || 'GET', body: !b ? null : b.fields || JSON.parse(b) };
    this.http.push(f);
    if (!this.web) return Promise.reject(new TypeError('Failed to fetch'));
    const key = Object.keys(this.routes).find((k) => url.startsWith(k));
    const out = key ? this.routes[key](f) : this.route(f, new URL(url, 'http://x'));
    const make = (r) => {
      const text = JSON.stringify(r.body);
      return { status: r.status || 200, json: () => (r.html ? Promise.reject(new SyntaxError('html')) : Promise.resolve(JSON.parse(text))) };
    };
    if (out && typeof out.then === 'function') return out.then(make);
    const ready = make(out);
    if (this.delay) return new Promise((ok) => { this.clock.set(() => ok(ready), this.delay); });
    return Promise.resolve(ready);
  }
  route(f, u) {
    const q = u.searchParams;
    if (u.pathname === '/auth/status') return { body: this.auth };
    if (u.pathname === '/stop') { this.stop(f.body.session_id); return { body: { ok: true, cancelled: true } }; }
    const m = /^\/sessions\/([^/]+)(\/.*)?$/.exec(u.pathname);
    if (!m) return { body: {} };
    const sid = decodeURIComponent(m[1]);
    const chat = this.chats.get(sid);
    if (!chat) return { status: 404, body: { error: 'not found' } };
    const all = chat.messages;
    const n = Number(q.get('limit'));
    if (!m[2]) return { body: { id: sid, title: chat.title, messages: all.slice(-n), has_more: all.length > n, total: all.length, brain: chat.brain, brain_name: chat.brain, brain_ui: chat.brain } };
    if (m[2] === '/messages') {
      const at = all.findIndex((x) => String(x.id) === q.get('before_id') && String(x.ts) === q.get('before_ts'));
      const list = all.slice(0, Math.max(0, at));
      return { body: { messages: list.slice(-n), has_more: list.length > n } };
    }
    if (m[2] === '/rewind') {
      if (this.running.has(sid)) return { status: 409, body: { error: 'bận', ly_do: 'dang_chay' } };
      const clean = (c) => load('chat-blocks.js').strip(c).split('\n\n\u{1F4CE} ')[0].trim();
      const same = all.filter((x) => x.role === 'user' && clean(x.content) === f.body.text.trim());
      const hit = same[same.length - 1 - Number(f.body.nth)];
      if (!hit) return { status: 404, body: { error: 'không thấy', ly_do: 'khong_thay' } };
      return { body: { ok: true, deleted: all.splice(all.indexOf(hit)).length, remaining: all.length } };
    }
    return { body: { ok: true } };
  }
}

const mdHtml = (s) => s.split(/\n\n+/).filter(Boolean)
  .map((p) => `<p>${p.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</p>`).join('');
const ASK = /<!-- NAOTA_ASK: ([\s\S]*?) -->/;
const JOB = /<!-- NAOTA_VIEC: ([\s\S]*?) -->/;

// Handed-in parts, small but honest. `log` keeps the calls worth checking.
function fakeHosts(log, doc, over) {
  const note = (name) => (...a) => { log.push([name, ...a]); };
  const make = (tag, cls, text) => { const el = doc.createElement(tag); el.className = cls; if (text) el.textContent = text; return el; };
  const jobs = {
    split(text) { const m = JOB.exec(text); return m ? { text: text.replace(m[0], ''), data: JSON.parse(m[1]) } : { text }; },
    draw(data, el) {
      el.appendChild(make('div', 'the-viec', data.title || data.kind));
      if (data.kind === 'reminder') el.appendChild(make('audio', 'nt-audio')).play = note('audio.play');
    },
  };
  function parse(s) {
    const m = /^\/([\w-]+)\s*([\s\S]*)$/.exec(s);
    if (!m) return { type: 'text' };
    if (m[1] === 'stop' || m[1] === 'new') return { type: 'session', name: m[1] };
    if (m[1] === 'help') return { type: 'command', cmd: 'help', arg: m[2] };
    if (m[1] === 'viet') return { type: 'skill', message: `[SKILL: viet]\n\n${m[2]}` };
    if (m[1] === 'agent-an') return { type: 'partner', slug: 'an', message: m[2] };
    return { type: 'text' };
  }
  const acts = { user: ['quote', 'copy', 'rewind'], naota: ['quote', 'copy', 'pin', 'speak'] };
  const drawn = { chars: 0, times: 0 };
  const hosts = {
    drawn,
    md: {
      render(s) { drawn.chars += s.length; drawn.times += 1; if (s.includes('BOOM')) throw new Error('boom'); return mdHtml(s); },
      safeCut(s, from) { const at = s.lastIndexOf('\n\n'); return at > from ? at + 2 : from; },
    },
    scroll: { toEnd: note('toEnd'), arrived: note('arrived'), release: note('release'), steady: (fn) => fn() },
    msg: {
      buttons: ({ role }) => `<div class="nut">${acts[role].map((a) => `<button data-act="${a}">${a}</button>`).join('')}</div>`,
      copy(s) { log.push(['copy', s]); return true; },
      joinQuote: (q, s) => `> ${q.text}\n\n${s}`,
      splitQuote(s) { const m = /^> (.*)\n\n([\s\S]*)$/.exec(s); return m ? { quote: { text: m[1] }, text: m[2] } : { quote: null, text: s }; },
      isLong: (s) => s.length > 900, foldButton: () => '<button class="gap">xem thêm</button>',
    },
    steps: {
      take: (st, f) => ({ rows: ((st && st.rows) || []).concat(f.type) }), count: (st) => st.rows.filter((r) => r === 'tool_call').length,
      current: () => 'đang tra', plan: () => 'việc 1/3',
      draw(old, st, on) { const el = old || make('div', ''); el.className = `khoi-buoc${on ? ' chay' : ''}`; el.textContent = `${st.rows.length} khung`; return el; },
    },
    cards: { kinds: [jobs] },
    asks: {
      split(s) { const m = ASK.exec(s); return m ? { text: s.replace(m[0], '').trim(), ask: JSON.parse(m[1]) } : { text: s, ask: null }; },
      draw: (ask, o) => `<div class="hoi${o.live ? ' song' : ''}">${ask.question}</div>`, lockAll: note('lockAll'),
    },
    commands: { parse, run: note('cmd'), forget: note('forget') },
    goal: { active: () => false }, team: {}, bind: {}, resume: { frame: note('resume.frame'), hello: note('resume.hello') },
    reactions: { attach: (el, rec) => { if (rec.mid != null) el.setAttribute('data-mid', rec.mid); }, saved: note('saved') },
    voice: {}, misc: { openLogin: note('login'), reportError: note('report'), confirm: () => true, chatRead: note('chatRead') },
    brain: { current: () => 'brain', has: () => true, select: note('brainSelect') }, page: { current: () => 'chat', borrowed: () => false },
    suggest: { ask: note('suggest') }, nav: { go: note('go') }, upload: {}, paste: {}, store: {},
  };
  Object.entries(over || {}).forEach(([g, v]) => { hosts[g] = { ...hosts[g], ...v }; });
  return hosts;
}

// Activity lines the page shows for itself: the connection, held or returned words, files.
const PAGE_LINES = ['app.ws_mat_ket_noi', 'app.ws_giu_tin', 'app.ws_tra_tin', 'app.ws_tin_loi', 'app.ws_login_lost', 'app.att_wait_send'];
const isPageLine = (el) => PAGE_LINES.some((key) => el.querySelector('.act-text').textContent.includes(key));

const EVENTS = ['sessions-changed', 'chat-turn', 'team-event', 'conversations-changed', 'chat-activity', 'session-read', 'agent-read', 'pinned-folder-changed', 'resonance-agents-changed'];

/* One browser tab. o: {server, clock, storage, session, hosts, media, before(win, hosts)} */
async function openTab(o = {}) {
  const clock = o.clock || createClock(1.8e12);
  const server = o.server || new Server(clock);
  const storage = o.storage || createStore();
  const session = o.session || createStore();
  const win = createWindow({ clock, storage, session, media: o.media });
  win.WebSocket = server.sock(win);
  win.setTimeout = (fn, ms) => clock.set(() => { if (!win.closed) fn(); }, ms);
  win.fetch = (url, init) => (win.closed ? new Promise(() => {}) : server.fetch(url, init));
  const log = [];
  const events = [];
  EVENTS.forEach((n) => win.addEventListener(`naota:${n}`, (e) => events.push([n, e.detail])));
  const hosts = fakeHosts(log, win.document, o.hosts);
  if (o.before) o.before(win, hosts);
  const app = frames.start(hosts, win);
  const $ = (id) => win.document.getElementById(id);
  const area = $('chatArea');
  const all = (sel) => area.querySelectorAll(sel);
  const tab = {
    clock, server, storage, session, win, hosts, app, log, events, area, $, all, cx: app.cx,
    tick: (ms) => clock.tick(ms || 0),
    type(text) { $('chatInput').value = text; $('chatInput').dispatchEvent(new Event('input', { bubbles: true })); },
    enter(more) { const e = new Event('keydown', { key: 'Enter', bubbles: true, ...more }); $('chatInput').dispatchEvent(e); return e; },
    async send(text) { tab.type(text); tab.enter(); await clock.tick(0); },
    sid: () => win.NaotaChatApi.sid(),
    box: () => $('chatInput').value,
    // What a person reads: owner lines and answers, in order.
    lines: (sel) => all(sel || '.msg.tin-nguoi2, .msg.msg-naota').map((el) => el.querySelector('.bubble').textContent),
    users: () => tab.lines('.msg.tin-nguoi2'),
    answers: () => tab.lines('.msg.msg-naota'),
    notes: () => all('.tin-ghichu, .tin-activity').filter((el) => !el.classList.contains('tin-activity') || isPageLine(el))
      .map((el) => (el.querySelector('.act-text') || el).textContent.trim()),
    steers: () => all('.lai-ghi').map((el) => el.textContent),
    busy: () => all('.tin-activity').some((el) => !isPageLine(el)),
    shown: () => ['send', 'stop', 'voice', 'dict'].filter((id) => !$(`${id}Btn`).hidden).join(' '),
    messages: () => server.got.filter((f) => !f.action),
    act(sel, name) { all(sel)[0].querySelector(`[data-act="${name}"]`).click(); return clock.tick(0); },
    called: (name) => log.filter((x) => x[0] === name),
    // The page goes away without a word, as on a phone; the browser's store stays.
    reload(more) {
      win.closed = true;
      server.socks.filter((s) => s.win === win).forEach((s) => { Object.assign(s, { onmessage: null, onclose: null }); s.close(); });
      return openTab({ ...o, server, clock, storage, session, ...more });
    },
  };
  await clock.tick(0);
  return tab;
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);
setTimeout(async () => {
  let bad = 0;
  let at = '';
  // A promise that never ends would stop Node quietly, as if all were well.
  const stuck = () => { console.log(`STUCK ${at}`); process.exitCode = 1; };
  process.on('exit', stuck);
  for (const [name, fn] of tests) {
    at = name;
    try { await fn(); } catch (e) { bad += 1; console.log(`FAIL ${name}\n${(e && e.stack) || e}`); }
  }
  console.log(`${path.basename(process.argv[1])}: ${tests.length - bad}/${tests.length} passed`);
  process.off('exit', stuck);
  if (bad) process.exitCode = 1;
}, 0);

module.exports = { assert, test, openTab, Server, createClock, createStore, createWindow, Event, CustomEvent, load, mdHtml };
