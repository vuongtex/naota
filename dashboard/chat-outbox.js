/* Messages on their way: one list, kept in the browser so a reload loses nothing.
   Two tabs share the store, so every write re-reads it and touches only its own. */
(function (root, make) {
  const api = make();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatOutbox = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const SENT = 'naota.unacked.v1'; // contract: chat messages sent and not confirmed
  const WAITING = 'naota.outbox.v1'; // ours: held while offline, extra messages, waiting files
  const FIELDS = ['id', 'sid', 'msg', 'atts', 'payload', 'at', 'sentAt', 'tries', 'parked',
    'kind', 'core', 'files', 'opts', 'stopped', 'seen', 'before', 'fresh', 'tab'];

  function valid(x) {
    return x && typeof x === 'object' && typeof x.id === 'string' && x.id && typeof x.sid === 'string'
      && x.payload && typeof x.payload === 'object' && typeof x.payload.message === 'string';
  }

  function createOutbox(env, tab) {
    const items = [];
    const read = (key) => { const v = env.load(key); return Array.isArray(v) ? v.filter((x) => x && x.id) : []; };
    const write = (key, list) => {
      if (list.length) return env.save(key, list);
      env.forget(key);
      return true;
    };
    const keyOf = (item) => (item.kind === 'chat' && item.sentAt ? SENT : WAITING);
    const plain = (item) => {
      const out = {};
      FIELDS.forEach((f) => { if (item[f] !== undefined) out[f] = item[f]; });
      return out;
    };

    function save(item) {
      const key = keyOf(item);
      const list = read(key);
      const at = list.findIndex((x) => x.id === item.id);
      item.tab = tab;
      if (at < 0) list.push(plain(item)); else list[at] = plain(item);
      item.saved = write(key, list) || (item.saved && at >= 0);
      const other = key === SENT ? WAITING : SENT;
      const rest = read(other);
      if (rest.some((x) => x.id === item.id)) write(other, rest.filter((x) => x.id !== item.id));
    }
    function remove(item) {
      const at = items.indexOf(item);
      if (at >= 0) items.splice(at, 1);
      [SENT, WAITING].forEach((key) => {
        const list = read(key);
        if (list.some((x) => x.id === item.id)) write(key, list.filter((x) => x.id !== item.id));
      });
    }
    // Still kept, or already taken back by another tab?
    const present = (item) => !item.saved || read(SENT).concat(read(WAITING)).some((x) => x.id === item.id);
    // Is this message still ours to send or is another tab just sending it?
    function claim(item) {
      if (!item.saved) return true;
      const entry = read(SENT).concat(read(WAITING)).find((x) => x.id === item.id);
      if (!entry) return false;
      return !(entry.tab && entry.tab !== tab && entry.sentAt && env.now() - entry.sentAt < env.N.ANSWER);
    }

    function loadAll() {
      const seen = new Set();
      const add = (raw, sent) => {
        if (!valid(raw) || seen.has(raw.id)) return;
        seen.add(raw.id);
        const item = { kind: 'chat', atts: [], at: env.now(), tries: 0, ...raw, saved: true };
        if (!Array.isArray(item.atts)) item.atts = [];
        if (sent && !item.sentAt) item.sentAt = item.at;
        // Written by a version without `tries`: it had been sent once.
        if (sent && !item.tries) item.tries = 1;
        item.phase = item.parked ? 'parked' : item.sentAt ? 'sent' : 'queued';
        // Another tab may still be alive and setting it up: give it time to finish.
        if (!sent && raw.tab && raw.tab !== tab) item.notBefore = item.at + env.N.ANSWER;
        items.push(item);
      };
      read(SENT).forEach((x) => add(x, true));
      read(WAITING).forEach((x) => add(x, false));
      items.sort((a, b) => a.at - b.at);
    }

    return {
      items, save, remove, claim, present, loadAll,
      add(item) { items.push(item); save(item); },
      of: (sid) => items.filter((x) => x.sid === sid),
      find: (id) => items.find((x) => x.id === id),
      forgetAll() { items.length = 0; env.forget(SENT); env.forget(WAITING); },
    };
  }

  /* Has this message reached the server? `messages` is the tail of its chat, already
     parsed to {mid, role, said}. Counts equal sentences, so two equal ones stay two. */
  function arrived(item, messages, said) {
    let from = 0;
    if (item.seen != null) from = messages.findIndex((m) => m.mid === item.seen) + 1;
    const same = messages.slice(from).filter((m) => m.role === 'user' && m.said === said);
    return same.length > (item.before || 0);
  }

  return { createOutbox, arrived, SENT, WAITING };
});
