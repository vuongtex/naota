/* The records of a chat: read them from the server's answer, merge a newer answer
   into what the page has, remember the open chat across a reload. No page here. */
(function (root, make) {
  const blocks = typeof require === 'function' ? require('./chat-blocks.js') : root.NaotaChatBlocks;
  const api = make(blocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatRecords = api;
})(typeof window !== 'undefined' ? window : globalThis, function (blocks) {
  'use strict';

  const SESSION = 'naota.session.v1';
  // `error`, `limit`, `cid`, `said`, `sts`, `loose`, `via`, `steer` are ours; the rest is contract.
  const KEPT = ['role', 'text', 'atts', 'ask', 'ts', 'buoc', 'goalRound', 'brain', 'mid', 'sha', 'reaction',
    'pinned', 'agentReactions', 'voice_metadata', 'error', 'limit', 'cid', 'said', 'sts', 'loose', 'via', 'steer'];

  const said = (rec) => (rec.said || rec.text || '').trim();

  // The answer without the parts other units draw: closing line of a goal, ask block.
  function splitAnswer(env, content) {
    const g = env.host('goal.splitEnd', content);
    const text = g && typeof g.text === 'string' ? g.text : content;
    const a = env.host('asks.split', text);
    return { text: a && typeof a.text === 'string' ? a.text : text, ask: (a && a.ask) || null, end: (g && g.end) || null };
  }

  function fromServer(env, m, brain) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant')) return null;
    const content = typeof m.content === 'string' ? m.content : '';
    const ts = Number(m.ts) > 0 ? Number(m.ts) : 0;
    const rec = {
      role: m.role === 'user' ? 'user' : 'naota', text: content, atts: [], ts: ts * 1000, sts: ts || undefined, brain,
      mid: m.id, sha: m.content_sha, reaction: m.reaction || null, pinned: Boolean(m.pinned),
      agentReactions: Array.isArray(m.agent_reactions) ? m.agent_reactions : [],
    };
    if (m.voice_metadata) rec.voice_metadata = m.voice_metadata;
    if (rec.role === 'user') {
      if (content.includes('NAOTA_GOAL_ROUND')) {
        const round = env.host('goal.readRound', content);
        if (round) rec.goalRound = round;
      }
      const p = blocks.parse(content);
      rec.text = p.words;
      if (p.said) rec.said = p.said;
      if (p.via) rec.via = p.via;
      rec.atts = p.files.map(({ name, kind, url }) => ({ name, kind, url }));
    } else {
      const a = splitAnswer(env, content);
      rec.text = a.text;
      if (a.ask) rec.ask = a.ask;
    }
    return rec;
  }

  function sameWords(a, b) {
    if (a.role !== b.role || a.error) return false;
    if (a.role === 'user') return said(a) === said(b) && (a.atts || []).length === b.atts.length;
    const x = blocks.visible(a.text).trim();
    const y = blocks.visible(b.text).trim();
    if (x === y) return true;
    // A stopped answer may have been stored a little longer or shorter than what was shown.
    return Boolean(a.loose && x && y && (y.startsWith(x) || x.startsWith(y)));
  }

  const face = (r) => JSON.stringify([r.text, r.atts && r.atts.length, r.reaction || null, r.agentReactions || [],
    Boolean(r.pinned), r.ask || null, r.goalRound || null]);

  function refresh(local, s) {
    const before = face(local);
    ['mid', 'sha', 'ts', 'sts', 'reaction', 'pinned', 'agentReactions', 'said', 'via'].forEach((k) => {
      if (s[k] !== undefined) local[k] = s[k];
    });
    if (s.voice_metadata) local.voice_metadata = s.voice_metadata;
    if (local.role === 'naota' || !local.goalRound) local.text = s.text;
    if (s.goalRound) local.goalRound = s.goalRound;
    if (s.ask) local.ask = s.ask;
    if ((local.atts || []).length !== s.atts.length) local.atts = s.atts;
    delete local.loose;
    if (face(local) !== before) local.stale = true; // draw again
    return local;
  }

  /* Merge the server's tail into the page's records.
     o: {hasMore, since: when the question was asked, pending(rec): still on its way,
         liveText: words of an answer being written (null when none)}
     Returns {convo, reset}: reset means older pages were let go and must be read again. */
  function merge(local, tail, o) {
    const used = new Map(); // local record -> server record
    const byMid = new Map();
    local.forEach((r, i) => { if (r.mid != null) byMid.set(r.mid, i); });
    let cursor = 0;
    const pairs = tail.map((s) => {
      let i = byMid.has(s.mid) ? byMid.get(s.mid) : -1;
      const twin = (r) => r.mid == null && !used.has(r) && sameWords(r, s);
      if (i < 0) i = local.findIndex((r, j) => j >= cursor && twin(r));
      if (i < 0) i = local.findIndex(twin); // an extra message stands below an answer the server stored after it
      if (i < 0) return { s, i };
      used.set(local[i], s);
      cursor = Math.max(cursor, i + 1);
      return { s, i };
    });

    // The live answer may already be stored; it stays the live one until its turn ends.
    let last = pairs.length - 1;
    const live = (o.liveText || '').trim();
    while (live && last >= 0 && pairs[last].i < 0 && pairs[last].s.role === 'naota') {
      if (pairs[last].s.text.trim().startsWith(live)) { pairs.splice(last, 1); break; }
      last -= 1;
    }

    const out = pairs.map(({ s, i }) => (i >= 0 ? refresh(local[i], s) : { ...s, born: o.now }));
    const first = pairs.length && pairs[0].i >= 0 ? pairs[0].i : -1;
    const older = o.hasMore && first > 0 ? local.slice(0, first) : [];
    const olderSet = new Set(older);
    const lastUsed = local.reduce((n, r, i) => (used.has(r) ? i : n), -1);

    const keep = (r, i) => {
      if (r.error || r.keep || (o.pending && o.pending(r))) return true;
      if (r.born != null && r.born >= o.since) return true;
      if (r.mid != null) return false;
      return i > lastUsed && (r.role === 'user' || Boolean(r.loose));
    };
    const all = older.concat(out);
    local.forEach((r, i) => {
      if (used.has(r) || olderSet.has(r) || !keep(r, i)) return;
      let at = -1;
      for (let j = i - 1; j >= 0 && at < 0; j -= 1) at = all.indexOf(local[j]);
      if (at < 0) { // nothing before it survived: place it by the clock
        at = all.length - 1;
        while (at >= 0 && r.ts && all[at].ts > r.ts) at -= 1;
      }
      all.splice(at + 1, 0, r);
    });
    return { convo: all, reset: Boolean(o.hasMore) && first < 0 };
  }

  // Where the next older page starts: the oldest record the server knows.
  function cursorOf(convo) {
    const r = convo.find((x) => x.mid != null && (x.sts || x.ts));
    return r ? { ts: r.sts || r.ts / 1000, id: r.mid } : null;
  }

  function saveSession(env, chat) {
    const all = chat.convo.filter((r) => !r.keep);
    // Fewer messages when the store is full; never leave another chat's old copy behind.
    for (let n = env.N.KEEP; n >= 1; n = Math.floor(n / 2)) {
      let convo = all.slice(-n);
      let tinCu = null;
      const o = chat.older;
      if (convo.length < all.length) {
        // The cursor must be the oldest record kept, or the next visit has a hole.
        const at = convo.findIndex((r) => r.mid != null && (r.sts || r.ts));
        if (at > 0) convo = convo.slice(at);
        if (at >= 0) tinCu = { ...cursorOf(convo), con: true };
      } else if (o) tinCu = { ts: o.ts, id: o.id, con: Boolean(o.con) };
      if (tinCu) tinCu = { sid: chat.sid, brain: chat.brain || '', ...tinCu };
      const rows = convo.map((r) => {
        const row = {};
        KEPT.forEach((k) => { if (r[k] !== undefined && r[k] !== null) row[k] = r[k]; });
        return row;
      });
      const data = { convo: rows, sessionId: chat.sid, brain: chat.brain || '', tinCu, savedAt: env.now() };
      if (chat.brainUi) data.brainUi = chat.brainUi;
      if (chat.brainName) data.brainName = chat.brainName;
      if (env.save(SESSION, data)) return true;
    }
    env.forget(SESSION);
    return false;
  }

  function loadSession(env) {
    const s = env.load(SESSION);
    if (!s || typeof s !== 'object' || !Array.isArray(s.convo)) return null;
    const convo = s.convo.filter((r) => r && (r.role === 'user' || r.role === 'naota') && typeof r.text === 'string');
    convo.forEach((r) => {
      r.atts = Array.isArray(r.atts) ? r.atts.filter((a) => a && a.name) : [];
      r.ts = Number(r.ts) > 0 ? Number(r.ts) : 0;
      if (!r.brain) r.brain = s.brain || '';
    });
    const c = s.tinCu;
    const sid = typeof s.sessionId === 'string' && s.sessionId ? s.sessionId : null;
    const older = c && typeof c === 'object' && c.sid === sid && c.ts ? { ts: c.ts, id: c.id, con: Boolean(c.con) } : null;
    return { convo, sid, brain: s.brain || '', brainUi: s.brainUi, brainName: s.brainName, older };
  }

  return { fromServer, splitAnswer, merge, cursorOf, saveSession, loadSession, said, SESSION };
});
