// The owner's side talks with the assistant, one per conversation: what was said, the running turn,
// messages added while it runs, stopping, and failures. No page access here, so a talk keeps going
// when its panel is closed.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { convPath, same } = kit;

  const POLL_MS = 2000;
  const FILES_MAX = 10;
  const FILE_MB = 25;
  // A late answer never moves an added message back.
  const RANK = { sent: 0, live: 1, after: 1, read: 2, turn: 2, dropped: 3, failed: 3 };
  const WAITING = ['sent', 'live', 'after'];
  const CLIP = '\u{1F4CE} ';

  // hooks: {changed(talk), heard(talk, {parts} | {err}), showing(talk), current(talk)}
  function createTalks(k, ports, hooks) {
    const { t } = k;
    const talks = new Map();
    let serial = 0;
    const uid = () => ++serial;
    const now = () => Date.now() / 1000;
    const url = (talk, rest) => convPath(talk.id, rest);

    function get(id) {
      const key = String(id);
      if (!talks.has(key)) {
        talks.set(key, {
          id, loaded: false, loadErr: '', agent: null, reason: '', session: '', mode: null, messages: [], err: '',
          run: null, queue: [], stopped: false, picking: false, early: new Map(), seq: 0, timer: 0,
          draft: '', files: [], edits: new Map(), scopes: new Map(), sending: '', rules: new Set(),
        });
      }
      return talks.get(key);
    }

    // ---- messages ----
    const partsOf = (m) => (Array.isArray(m.parts) && m.parts.length ? m.parts : (m.text ? [{ type: 'text', text: m.text }] : []));
    const shape = (m) => ({
      role: m.role === 'user' ? 'user' : 'assistant',
      text: String(m.text || ''),
      ts: m.ts || now(),
      files: m.files || [],
      parts: m.role === 'user' ? [] : partsOf(m).map((p) => ({ ...p })),
    });
    const words = (s) => String(s || '').split('\n').filter((l) => !l.startsWith(CLIP.trim())).join(' ').replace(/\s+/g, ' ').trim();
    const sign = (m) => (m.role === 'user' ? 'u|' + words(m.text) : 'a|' + m.parts.map((p) => p.type + words(p.text)).join('|'));

    // Take the server's list, but keep our own objects for the messages we already show: their ids
    // hold what the owner is editing. Clocks differ, so messages are matched by what they say.
    function adopt(talk, list) {
      const spare = new Map();
      for (const m of talk.messages) {
        if (!spare.has(sign(m))) spare.set(sign(m), []);
        spare.get(sign(m)).push(m);
      }
      const used = new Set();
      const next = list.map(shape).reverse().map((m) => {
        const old = (spare.get(sign(m)) || []).pop();
        if (!old) return { uid: uid(), ...m };
        used.add(old);
        if (old.steer) old.steer = 'read';
        return Object.assign(old, m, { unsent: false, unsure: false });
      }).reverse();
      const kept = talk.messages.filter((m) => !used.has(m) && (m.unsent || m.unsure || (m.steer && RANK[m.steer] !== RANK.read)));
      talk.messages = next.concat(kept);
    }

    // The same card may stand in several answers: all of them follow the server.
    function applyCard(talk, key, state) {
      if (!key) return;
      for (const m of talk.messages) for (const p of m.parts || []) if (same(p.key, key)) Object.assign(p, state);
    }

    function applyCards(talk, list) {
      for (const m of list) {
        for (const p of m.parts || []) {
          const state = {};
          for (const f of ['state', 'sent_text', 'sent_at', 'where']) if (p[f] !== undefined) state[f] = p[f];
          applyCard(talk, p.key, state);
        }
      }
    }

    function addAnswer(talk, message) {
      const m = { uid: uid(), ...shape({ role: 'assistant', ...message }) };
      const waits = (x) => WAITING.includes(x.steer);
      for (const x of talk.messages) if (x.steer === 'turn') x.steer = 'read';
      talk.messages = [...talk.messages.filter((x) => !waits(x)), m, ...talk.messages.filter(waits)];
      hooks.heard(talk, { parts: m.parts });
    }

    // ---- reading the server ----
    async function load(talk) {
      const seq = ++talk.seq;
      let body;
      try { body = await ports.api(url(talk, '/agent-chat')); } catch (e) {
        if (seq !== talk.seq) return false;
        talk.loadErr = k.why(e);
        watch(talk);
        hooks.changed(talk);
        return false;
      }
      if (seq !== talk.seq) return false;
      take(talk, body);
      return true;
    }

    function take(talk, body) {
      const list = body.messages || [];
      talk.loaded = true;
      talk.loadErr = '';
      talk.agent = body.agent || null;
      talk.reason = body.reason || '';
      talk.session = body.session_id || '';
      if (!talk.modeBusy) talk.mode = body.mode || null;
      applyCards(talk, list);
      if (!(talk.run && talk.run.mine)) {
        adopt(talk, list);
        if (body.busy) {
          if (!talk.run) talk.run = { mine: false, stage: 'read', since: Date.now() };
          watch(talk);
        } else {
          const { run } = talk;
          talk.run = null;
          if (run && run.stopped) talk.stopped = true;
          settle(talk, !!(run && run.halted));
        }
      }
      hooks.changed(talk);
    }

    // A turn we do not stream (another tab, or a broken line): ask again while someone is looking.
    function watch(talk) {
      clearTimeout(talk.timer);
      if (!talk.run || talk.run.mine) return;
      talk.timer = setTimeout(() => {
        if (!talk.run || talk.run.mine) return;
        if (hooks.showing(talk)) load(talk);
        else if (hooks.current(talk)) watch(talk); // hidden for a moment, still mounted
      }, POLL_MS);
    }

    // The turn is over: added messages it never read are dropped, or become the next question.
    function settle(talk, halted) {
      for (const m of talk.messages) {
        if (m.steer !== 'live' && m.steer !== 'after') continue;
        if (halted) m.steer = 'dropped';
        else if (!talk.queue.includes(m)) talk.queue.push(m);
      }
      flush(talk);
    }

    function flush(talk) {
      if (talk.run || !talk.queue.length) return;
      const list = talk.queue.splice(0);
      for (const m of list) if (m.run && m.run.halted) m.steer = 'dropped';
      const go = list.filter((m) => m.steer !== 'dropped');
      if (!go.length) { hooks.changed(talk); return; }
      const [first, ...more] = go;
      talk.messages = talk.messages.filter((m) => !go.includes(m)).concat(first);
      first.text = go.map((m) => m.text).filter(Boolean).join('\n\n');
      for (const m of more) { first.items = first.items.concat(m.items); first.files = first.files.concat(m.files); }
      first.steer = '';
      first.steerId = null;
      start(talk, first);
    }

    // ---- one turn ----
    function onEvent(talk, run, ev) {
      if (talk.run !== run) return;
      run.heard = true;
      if (ev.type === 'stage') run.stage = ev.stage;
      else if (ev.type === 'steer_read') for (const id of ev.ids || []) mark(talk, id, 'read');
      else if (ev.type === 'steer_turn') {
        for (const id of ev.ids || []) mark(talk, id, 'turn');
        run.stage = 'read';
        run.since = Date.now();
      } else if (ev.type === 'answer' && ev.body && ev.body.message) addAnswer(talk, ev.body.message);
      hooks.changed(talk);
    }

    async function start(talk, msg) {
      const run = { mine: true, stage: 'read', since: Date.now(), heard: false, halted: false, stopping: false };
      talk.run = run;
      talk.seq++; // an older read still on its way knows nothing of this message
      talk.err = '';
      talk.stopped = false;
      msg.unsent = false;
      hooks.changed(talk);
      const form = { text: msg.text, stream: '1' };
      if (msg.items.length) form.files = JSON.stringify(msg.items.map((f) => f.staged));
      let answer = null;
      let end = null;
      let error = null;
      try {
        answer = await ports.openStream(url(talk, '/agent-chat'), { method: 'POST', form });
        end = await ports.readStream(answer, (ev) => onEvent(talk, run, ev));
      } catch (e) { error = e; }
      const body = (end && end.body) || {};
      const status = (end && end.status) || 0;
      talk.run = null;
      if (body.session_id) talk.session = body.session_id;
      for (const id of body.dropped || []) mark(talk, id, 'dropped');
      if (body.message) addAnswer(talk, body.message);
      for (const m of talk.messages) if (m.steer === 'turn') m.steer = 'read';
      if (answer && (!end || end.lost)) {
        fail(talk, t('ib.aiw_lost'));
        msg.unsure = true;
        const known = await load(talk);
        if (known && msg.unsure && !talk.run) { giveBack(talk, msg); hooks.changed(talk); }
        return;
      }
      if (body.code === 'stopped') {
        run.halted = true;
        talk.stopped = true;
      } else if (error || status >= 400 || !body.ok) {
        fail(talk, body.error || (error ? k.why(error) : t('cb.loi_ma', { ma: status || body.code || '?' })));
        if (error || (status >= 400 && !run.heard)) giveBack(talk, msg);
        if (status === 409) { hooks.changed(talk); await load(talk); return; }
      }
      const left = talk.messages.some((m) => m.steer === 'live' || m.steer === 'after');
      if (left && !run.halted) { hooks.changed(talk); if (await load(talk)) return; }
      settle(talk, run.halted);
      hooks.changed(talk);
    }

    function fail(talk, err) {
      talk.err = err;
      hooks.heard(talk, { err });
    }

    // The message never reached the assistant: put it back in the box, unless something new is there.
    function giveBack(talk, msg) {
      msg.unsure = false;
      if (msg.voice || talk.draft.trim() || talk.files.length) { msg.unsent = true; return; }
      talk.messages = talk.messages.filter((m) => m !== msg);
      talk.draft = msg.text;
      talk.files = msg.items;
    }

    // ---- messages added while a turn runs ----
    function advance(m, state) {
      if (RANK[state] >= RANK[m.steer]) m.steer = state;
    }

    function mark(talk, id, state) {
      const m = talk.messages.find((x) => x.steerId !== undefined && x.steerId !== null && same(x.steerId, id));
      if (m) advance(m, state);
      else talk.early.set(String(id), state); // the news can beat the answer that tells us the id
    }

    async function steer(talk, msg, run) {
      msg.steer = 'sent';
      msg.run = run;
      hooks.changed(talk);
      const lines = msg.items.map((f) => CLIP + f.staged).join('\n');
      try {
        const r = await k.post(url(talk, '/agent-chat/steer'), { text: [msg.text, lines].filter(Boolean).join('\n\n') });
        msg.steerId = r.id;
        advance(msg, r.mode === 'after' ? 'after' : 'live');
        const early = talk.early.get(String(r.id));
        if (early) { talk.early.delete(String(r.id)); advance(msg, early); }
        if (!talk.run && WAITING.includes(msg.steer)) {
          if (run.halted) msg.steer = 'dropped';
          else await load(talk);
        }
      } catch (e) {
        if ((e.code || (e.body && e.body.code)) === 'idle') {
          if (run.halted) msg.steer = 'dropped';
          else talk.queue.push(msg);
          if (talk.run === run && !run.mine) await load(talk);
          flush(talk);
        } else {
          msg.steer = 'failed';
          msg.err = k.why(e);
          hooks.heard(talk, { err: msg.err });
        }
      }
      hooks.changed(talk);
    }

    const locked = (talk) => !talk.loaded || !talk.agent || talk.picking || !!(talk.run && talk.run.stopping);

    function submit(talk, text, items, voice) {
      if (locked(talk) || !(text || items.length)) return false;
      const msg = {
        uid: uid(), role: 'user', text, ts: now(), items, parts: [], voice: !!voice, steer: '',
        files: items.map((f) => ({ name: f.name, kind: f.kind, url: f.url })),
      };
      talk.messages.push(msg);
      if (talk.run) steer(talk, msg, talk.run);
      else start(talk, msg);
      return true;
    }

    async function stop(talk) {
      const { run } = talk;
      if (!run || run.stopping) return;
      run.stopping = true;
      run.halted = true;
      hooks.changed(talk);
      try {
        const r = await k.post(url(talk, '/agent-chat/stop'));
        run.stopped = !!r.stopped;
        if (talk.run === run && !run.mine) await load(talk);
      } catch (e) {
        run.stopping = false;
        run.halted = false;
        k.toast(t('ib.ag_err', { err: k.why(e) }));
        hooks.changed(talk);
      }
    }

    // ---- another assistant for this conversation only ----
    async function pick(talk, slug) {
      if (talk.run) { k.toast(t('ib.ag_pick_busy')); return false; }
      if (talk.picking) return false;
      talk.picking = true;
      hooks.changed(talk);
      try {
        const body = await k.post(url(talk, '/partner'), { slug });
        talk.seq++;
        Object.assign(talk, { messages: [], queue: [], err: '', stopped: false, picking: false });
        take(talk, body);
        return true;
      } catch (e) {
        talk.picking = false;
        k.toast(t('ib.ag_pick_fail') + ' ' + k.why(e));
        hooks.changed(talk);
        return false;
      }
    }

    // ---- files waiting in the box ----
    const webUrl = root.URL || globalThis.URL;

    function release(f) {
      if (f.preview) webUrl.revokeObjectURL(f.preview);
      f.preview = '';
    }

    async function upload(talk, f, file) {
      try {
        const r = await ports.api('/upload', { method: 'POST', multipart: { file } });
        if (r.ok === false || !r.staged) throw Object.assign(new Error(r.error || ''), { code: 'upload' });
        Object.assign(f, { state: 'ok', staged: r.staged, url: r.url || '' });
      } catch (e) { Object.assign(f, { state: 'err', err: k.why(e) }); }
      hooks.changed(talk);
    }

    function addFiles(talk, list) {
      if (locked(talk)) return;
      for (const file of list) {
        if (file.size > FILE_MB * 1024 * 1024) { k.toast(t('ht.file_big', { ten: file.name, mb: FILE_MB })); continue; }
        if (talk.files.length >= FILES_MAX) { k.toast(t('ib.ag_att_max', { n: FILES_MAX })); break; }
        const image = /^image\//.test(file.type || '');
        const f = {
          uid: uid(), name: file.name, kind: image ? 'image' : 'file', state: 'up', staged: '', url: '', err: '',
          preview: image && webUrl.createObjectURL ? webUrl.createObjectURL(file) : '',
        };
        talk.files.push(f);
        upload(talk, f, file);
      }
      hooks.changed(talk);
    }

    function dropFile(talk, i) {
      const [f] = talk.files.splice(i, 1);
      if (f) release(f);
      hooks.changed(talk);
    }

    // What the box holds, sent as one message. False: nothing went out, the box is untouched.
    function sendBox(talk) {
      const text = talk.draft.trim();
      if (locked(talk) || !(text || talk.files.length)) return false;
      if (talk.files.some((f) => f.state === 'err')) { k.toast(t('ib.ag_att_failed')); return false; }
      if (talk.files.some((f) => f.state === 'up')) { k.toast(t('ib.ag_att_wait')); return false; }
      const items = talk.files;
      talk.draft = '';
      talk.files = [];
      items.forEach(release);
      return submit(talk, text, items);
    }

    return { get, load, submit, sendBox, stop, pick, locked, applyCard, addFiles, dropFile, watch };
  }

  const api = { createTalks };
  root.InboxAgentTalk = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
