/* The six reactions and every rule about them that needs no page. This is the only table of them. */
(function (root) {
  'use strict';

  const SIX = [
    { value: 'like', emoji: '👍', key: 'nmsg.react.like' },
    { value: 'love', emoji: '❤️', key: 'nmsg.react.love' },
    { value: 'haha', emoji: '😂', key: 'nmsg.react.haha' },
    { value: 'wow', emoji: '😮', key: 'nmsg.react.wow' },
    { value: 'sad', emoji: '😢', key: 'nmsg.react.sad' },
    { value: 'angry', emoji: '😡', key: 'nmsg.react.angry' },
  ];
  // Old records still carry these, so they must still read as words.
  const REASONS = {
    on_point: 'nmsg.reason.on_point',
    wrong_facts: 'nmsg.reason.wrong_facts',
    missing: 'nmsg.reason.missing',
    too_long: 'nmsg.reason.too_long',
    unclear: 'nmsg.reason.unclear',
    off_topic: 'nmsg.reason.off_topic',
  };
  const AXES = { should_speak: 'nmsg.reason.should_speak', should_silent: 'nmsg.reason.should_silent' };
  const COMMENT_MAX = 500;
  const NONCE_MAX = 100;

  const own = (table, key) => (Object.prototype.hasOwnProperty.call(table, key) ? table[key] : '');
  const find = (value) => SIX.find((r) => r.value === value) || null;
  const emojiOf = (value) => (find(value) || { emoji: '' }).emoji;
  const keyOf = (value) => (find(value) || { key: '' }).key;
  const reasonKey = (value) => own(REASONS, value) || own(AXES, value);
  const list = () => SIX.map((r) => Object.assign({}, r));

  /** '' when there is no reaction; takes a stored reaction or a bare value. */
  function valueOf(reaction) {
    const v = reaction && typeof reaction === 'object' ? reaction.value : reaction;
    return find(v) ? v : '';
  }

  /** Pressing the corner: like, or take away whatever is there. */
  const cornerNext = (current) => (valueOf(current) ? 'none' : 'like');
  /** Choosing from the six: the one already there is taken away. */
  const pickNext = (current, value) => (valueOf(current) === value ? 'none' : value);

  /** Request body with anything unknown removed. */
  function requestBody(o) {
    const reasons = [];
    for (const r of Array.isArray(o.reasons) ? o.reasons : []) {
      if (own(REASONS, r) && !reasons.includes(r)) reasons.push(r);
    }
    const body = {
      value: valueOf(o.value) || 'none',
      reasons,
      axis: own(AXES, o.axis) ? o.axis : '',
      comment: Array.from(o.comment == null ? '' : String(o.comment)).slice(0, COMMENT_MAX).join(''),
      nonce: String(o.nonce == null ? '' : o.nonce).slice(0, NONCE_MAX),
    };
    if (o.seenSha) body.seen_sha = String(o.seenSha);
    return body;
  }

  function randomNonce() {
    const c = root.crypto;
    if (c && c.randomUUID) return c.randomUUID(); // only there on https
    if (c && c.getRandomValues) return Array.from(c.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
    return Date.now().toString(36) + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  }

  /**
   * Anti-duplicate codes, one line per message. The same request keeps its code until the server
   * has answered it (2xx or 4xx); a lost connection or a 5xx may have been carried out already.
   */
  function nonceKeeper(make) {
    const kept = new Map();
    return {
      take(message, request) {
        const same = JSON.stringify([request.value, request.reasons || [], request.axis || '', request.comment || '']);
        const old = kept.get(message);
        if (old && old.same === same) return old.nonce;
        const nonce = String((make || randomNonce)()).slice(0, NONCE_MAX);
        kept.set(message, { same, nonce });
        return nonce;
      },
      answered(message, status) { if (status >= 200 && status < 500) kept.delete(message); },
      forget(message) { kept.delete(message); },
    };
  }

  /** Who reacted to the owner's message: {rows, top (at most 3 values, most common first), total}. */
  function summary(reactions) {
    const rows = [];
    for (const r of Array.isArray(reactions) ? reactions : []) {
      if (!r) continue;
      const row = {
        name: String(r.name || r.agent_key || ''),
        value: valueOf(r.value),
        reasons: (Array.isArray(r.reasons) ? r.reasons : []).filter((x) => reasonKey(x)),
        comment: String(r.comment || '').trim(),
      };
      if (row.value || row.reasons.length || row.comment) rows.push(row);
    }
    const count = (v) => rows.filter((r) => r.value === v).length;
    const top = SIX.map((r) => r.value).filter(count).sort((a, b) => count(b) - count(a)).slice(0, 3);
    return { rows, top, total: rows.length };
  }

  /** Remembers which messages changed after a moment, so a late old answer cannot win. */
  function ledger() {
    let tick = 0;
    const changed = new Map();
    return {
      now: () => tick,
      touch(message) { changed.set(message, ++tick); },
      changedSince: (message, moment) => (changed.get(message) || 0) > moment,
    };
  }

  const api = {
    list, emojiOf, keyOf, reasonKey, valueOf, cornerNext, pickNext, requestBody, nonceKeeper, summary, ledger,
  };
  root.NaotaReactionCore = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
