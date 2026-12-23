/* Reactions in the main chat: gives every saved message its id, sends the owner's choice,
   and keeps what is on screen equal to what the server holds. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const T = root.NaotaMessageText || require('./message-text.js');
  const C = root.NaotaReactionCore || require('./reaction-core.js');
  const V = root.NaotaReactionView || require('./reaction-view.js');

  const RECHECK_MOST = 200;
  const NEWER = 2;
  const PAIR_MS = 130000;
  const LATE_MS = 5000;

  /** o: {scroller, liveBubble(), makeNonce}. The rest comes from NaotaChatKit.connect(). */
  function create(o) {
    const box = o.scroller;
    const b = K.bag();
    const state = new Map(); // chat + message -> value, '' for none
    const sending = new Set();
    const failed = new Map(); // chat + message -> {value, text, retry}
    const log = C.ledger();
    const nonces = C.nonceKeeper(o.makeNonce);
    const sidNow = () => { const s = K.safely(K.host.chatId); return s == null || s === '' ? '' : String(s); };
    const keyOf = (sid, mid) => sid + '\n' + mid;
    const all = (cls) => Array.from(box.querySelectorAll('.msg' + (cls || '')));
    const isMine = (msg) => msg.classList.contains('tin-nguoi2');
    const isDraft = (msg) => msg.classList.contains('tin-nhap-giong');
    const midOf = (msg) => msg.getAttribute('data-mid');
    const withId = (sid, mid) => all('[data-mid]').filter((m) => midOf(m) === String(mid) && m.getAttribute('data-sid') === sid);
    const bubbleOf = (msg) => msg.querySelector('.bubble');
    const save = () => K.safely(K.host.saveRecords);
    const asId = (mid) => (Number.isFinite(Number(mid)) && mid !== '' ? Number(mid) : mid);

    // The corner sits at the bubble's edge, so its zone copies the bubble's width; the failure line may use the whole message's.
    function measure(bubble) {
      const zone = bubble.nextElementSibling;
      if (!zone || !zone.classList.contains('camxuc-tro')) return;
      zone.style.setProperty('--nmsg-w', bubble.offsetWidth + 'px');
      zone.style.setProperty('--nmsg-room', bubble.parentNode.clientWidth + 'px');
    }
    const sizes = root.ResizeObserver && new root.ResizeObserver((list) => list.forEach((x) => measure(x.target)));
    if (sizes) b.add(() => sizes.disconnect());

    // ---- drawing ------------------------------------------------------------------------
    function draw(msg) {
      const info = msg._jr;
      const mid = midOf(msg);
      if (!info || !mid || !bubbleOf(msg)) return;
      if (isMine(msg)) { V.paintAgents(msg, bubbleOf(msg), info.entry.agentReactions); return; }
      const key = keyOf(msg.getAttribute('data-sid'), mid);
      let zone = msg.querySelector('.camxuc-tro');
      if (!zone) {
        zone = K.make('div', 'camxuc-tro', null, V.corner({ skin: 'chat', mid }));
        bubbleOf(msg).after(zone);
        if (sizes) sizes.observe(bubbleOf(msg));
      }
      V.paint(zone.querySelector('.nmsg-rx'), { value: state.get(key) || '', busy: sending.has(key) });
      const f = failed.get(key);
      if (f) measure(bubbleOf(msg));
      V.paintError(zone, f && f.text, f && f.retry && (() => send(msg.getAttribute('data-sid'), mid, f.value)));
    }
    /** Draw one answer everywhere it is shown and note its reaction in the page's records. */
    function settle(sid, mid, entries) {
      const value = state.get(keyOf(sid, mid)) || '';
      const shown = withId(sid, mid);
      const records = new Set((entries || []).concat(shown.map((m) => m._jr && m._jr.entry)));
      records.forEach((r) => { if (r) r.reaction = value ? { value } : null; });
      shown.forEach(draw);
    }

    function setId(msg, sid, mid, sha) {
      const entry = msg._jr.entry;
      msg.setAttribute('data-mid', String(mid));
      msg.setAttribute('data-sid', sid);
      entry.mid = asId(mid);
      if (!isMine(msg)) {
        if (sha) entry.sha = sha;
        const key = keyOf(sid, mid);
        if (!state.has(key)) state.set(key, C.valueOf(entry.reaction));
        else entry.reaction = state.get(key) ? { value: state.get(key) } : null;
      }
      draw(msg);
      soon();
    }

    let queued = false;
    let lastSid = '';
    let stale = false;
    /** Nothing half-paired in one chat may reach the next one. */
    function followChat() {
      const sid = sidNow();
      if (sid !== lastSid) {
        lastSid = sid;
        waiting = [];
        pending = null;
        paired = null;
        stale = true;
        soon();
      }
      return sid;
    }
    function soon() {
      if (queued) return;
      queued = true;
      Promise.resolve().then(() => {
        queued = false;
        const answers = all('.msg-naota');
        answers.forEach((m, i) => {
          const c = m.querySelector('.nmsg-rx');
          if (c) V.paint(c, { last: i === answers.length - 1 });
        });
        followChat();
        if (!stale || !all('').some((m) => m._jr)) return; // nothing drawn yet: decide when it is
        stale = false;
        // A chat being born has nothing on the server worth asking for.
        if (all('').some((m) => eligible(m) && (midOf(m) || !isMine(m)))) refresh();
      });
    }

    /**
     * Every message the page draws goes through here with the record it keeps for it.
     * `saved: false` marks bubbles that never reach the server (errors, receipts); `fresh: true`
     * says the chat was drawn from the server's own answer, so there is nothing to ask again.
     */
    function register(msg, entry, opts) {
      const sid = followChat();
      if (opts && opts.fresh) stale = false;
      msg._jr = { entry: entry || {}, saved: !(opts && opts.saved === false) };
      if (msg._jr.saved && !isDraft(msg) && msg._jr.entry.mid != null && msg._jr.entry.mid !== '') {
        setId(msg, sid, msg._jr.entry.mid);
      } else soon();
    }

    /** Ids for a bubble pushed with its own id, when the page keeps no record of it. */
    function giveId(msg, mid, sha) {
      const sid = followChat();
      if (!msg._jr) msg._jr = { entry: {}, saved: true };
      setId(msg, sid, mid, sha);
    }

    // ---- which id belongs to which bubble ------------------------------------------------
    // Pair directly only when nothing can be confused; otherwise ask the server and compare the text.
    let waiting = []; // finished answers with no id yet: {msg, user, text, at, over}
    let pending = null; // an id whose answer is not drawn yet: {mid, sha, user, at, doubt}
    let paired = null; // the turn paired last: the page may draw its answer a second time

    const bare = (text) => {
      const s = text == null ? '' : String(text);
      const cut = K.host.stripHidden ? K.safely(() => K.host.stripHidden(s), s) : s;
      return T.oneLine(String(cut).replace(/<!--[\s\S]*?(?:-->|$)/g, ' '));
    };
    const textOf = (msg) => bare(msg.getAttribute(isMine(msg) ? 'data-text' : 'data-md') || (msg._jr && msg._jr.entry.text));
    const owners = () => all('.tin-nguoi2').filter((m) => !isDraft(m));
    const lastOwner = () => owners().pop() || null;
    function ownerBefore(msg) {
      const list = all('');
      for (let i = list.indexOf(msg) - 1; i >= 0; i--) if (isMine(list[i]) && !isDraft(list[i])) return list[i];
      return null;
    }
    const fresh = (x) => Date.now() - x.at <= PAIR_MS;
    const eligible = (msg) => !!(msg._jr && msg._jr.saved) && !isDraft(msg);

    function pair(msgs, mid, sha, sid) {
      msgs.forEach((m) => setId(m, sid, mid, sha));
      paired = { user: ownerBefore(msgs[0]), text: textOf(msgs[0]), mid, sha, at: Date.now() };
      waiting = waiting.filter((w) => !msgs.includes(w.msg));
      pending = null;
      save();
    }

    function onTurnSaved(ev) {
      const sid = String(ev.session_id);
      if (sid !== followChat() || ev.message_id == null) return; // another chat matches itself up when it opens
      if (withId(sid, ev.message_id).length) return;
      waiting = waiting.filter((w) => w.msg.isConnected && !midOf(w.msg) && fresh(w));
      const now = lastOwner();
      const live = o.liveBubble && K.safely(o.liveBubble);
      const running = !!live && !waiting.some((w) => w.msg === live) && !midOf(live);
      const clear = waiting.length && !running && waiting.every((w) => w.text === waiting[0].text && w.user === now);
      if (clear) { pair(waiting.map((w) => w.msg), ev.message_id, ev.content_sha, sid); return; }
      pending = {
        mid: ev.message_id, sha: ev.content_sha, user: now, at: Date.now(), doubt: waiting.length > 0 || !!(pending && fresh(pending)),
      };
      const stray = all('.msg-naota').some((m) => eligible(m) && !midOf(m) && ownerBefore(m) === now);
      if (pending.doubt || stray) refresh();
    }

    /** An answer is complete on screen. May come before or after its id, and twice for one turn. */
    function bubbleDone(sid, msg, entry, opts) {
      if (!msg._jr || (entry && msg._jr.entry !== entry)) register(msg, entry, opts);
      if (String(sid) !== followChat() || midOf(msg) || !eligible(msg)) return;
      const user = ownerBefore(msg);
      const text = textOf(msg);
      if (paired && fresh(paired) && paired.user === user && paired.text === text) {
        setId(msg, String(sid), paired.mid, paired.sha);
        save();
        return;
      }
      if (pending && !fresh(pending)) pending = null;
      if (pending && !pending.doubt && pending.user === user && !waiting.length) {
        pair([msg], pending.mid, pending.sha, String(sid));
        return;
      }
      if (!waiting.some((w) => w.msg === msg)) waiting.push({ msg, user, text, at: Date.now(), over: false });
      if (pending) refresh();
    }

    let lateTimer = 0;
    /** The turn has ended. If its id is still missing a little later, the notice was lost: ask. */
    function turnDone(sid) {
      if (String(sid) !== followChat()) return;
      waiting.forEach((w) => { w.over = true; });
      root.clearTimeout(lateTimer);
      lateTimer = K.later(() => { if (waiting.length) refresh(); }, LATE_MS);
    }
    b.add(() => root.clearTimeout(lateTimer));

    /** Give ids to messages drawn without one, only where text and order leave a single answer. */
    function matchIds(list, sid, mine) {
      const role = mine ? 'user' : 'assistant';
      const server = list.filter((m) => m.role === role).map((m) => ({ id: String(m.id), sha: m.content_sha, text: bare(m.content) }));
      const at = new Map(server.map((s, i) => [s.id, i]));
      const shown = all(mine ? '.tin-nguoi2' : '.msg-naota').filter((m) => midOf(m) || eligible(m));
      const used = new Set(shown.map(midOf).filter(Boolean));
      const after = [];
      let edge = server.length;
      for (let i = shown.length - 1; i >= 0; i--) {
        after[i] = edge;
        if (at.has(midOf(shown[i]))) edge = at.get(midOf(shown[i]));
      }
      const groups = new Map();
      edge = -1;
      shown.forEach((m, i) => {
        if (midOf(m)) { if (at.has(midOf(m))) edge = at.get(midOf(m)); return; }
        const text = textOf(m);
        const name = edge + ' ' + after[i] + ' ' + text;
        if (!text) return;
        if (!groups.has(name)) groups.set(name, { text, from: edge, to: after[i], msgs: [] });
        groups.get(name).msgs.push(m);
      });
      let changed = false;
      groups.forEach((g) => {
        const fits = server.filter((s, i) => i > g.from && i < g.to && s.text === g.text && !used.has(s.id));
        if (fits.length !== g.msgs.length) return;
        g.msgs.forEach((m, i) => setId(m, sid, fits[i].id, fits[i].sha));
        changed = true;
      });
      return changed;
    }

    // ---- asking the server ------------------------------------------------------------------
    let asked = 0;
    let applied = 0;
    /** Twice the messages shown, as those of one side may be shown alone, and one newer turn from elsewhere. */
    const enough = () => Math.min(RECHECK_MOST, 2 * all('').filter(eligible).length + NEWER);
    /** Call after the live connection comes back; opening a saved copy and the network returning ask by themselves. */
    async function refresh() {
      const sid = sidNow();
      if (!sid) return;
      const moment = log.now();
      const turn = ++asked;
      const over = waiting.filter((w) => w.over);
      const res = await K.call('/sessions/' + encodeURIComponent(sid) + '/messages?limit=' + enough());
      const list = res.ok && res.data && res.data.messages;
      if (!Array.isArray(list) || sid !== sidNow() || turn < applied) return;
      applied = turn;
      let changed = matchIds(list, sid, false);
      changed = matchIds(list, sid, true) || changed;
      waiting = waiting.filter((w) => !midOf(w.msg) && !over.includes(w));
      if (pending) {
        if (withId(sid, pending.mid).length) pending = null;
        else pending.doubt = waiting.length > 0;
      }
      const shown = new Map();
      all('[data-mid]').forEach((m) => {
        if (m.getAttribute('data-sid') !== sid || !m._jr) return;
        shown.set(midOf(m), (shown.get(midOf(m)) || []).concat(m));
      });
      for (const m of list) {
        const msgs = shown.get(String(m.id));
        if (!msgs) continue;
        const key = keyOf(sid, m.id);
        if (m.role !== 'assistant') {
          if (!Array.isArray(m.agent_reactions) || log.changedSince(key, moment)) continue;
          for (const el of msgs) changed = setAgents(el, m.agent_reactions) || changed;
          continue;
        }
        for (const el of msgs) {
          if (m.content_sha && el._jr.entry.sha !== m.content_sha) { el._jr.entry.sha = m.content_sha; changed = true; }
        }
        if (sending.has(key) || log.changedSince(key, moment)) continue;
        const value = C.valueOf(m.reaction);
        const f = failed.get(key);
        const reached = f && (C.valueOf(f.value) === value);
        if (reached) { failed.delete(key); nonces.forget(key); }
        if (!reached && (state.get(key) || '') === value) continue;
        state.set(key, value);
        settle(sid, m.id);
        changed = true;
      }
      if (changed) save();
    }
    b.on(root, 'online', () => refresh());

    // ---- the owner's reaction ------------------------------------------------------------------
    async function send(sid, mid, value) {
      const key = keyOf(sid, mid);
      if (!sid || !mid || sending.has(key)) return;
      const shown = withId(sid, mid);
      const entries = shown.map((m) => m._jr && m._jr.entry).filter(Boolean);
      const moment = log.now();
      sending.add(key);
      failed.delete(key);
      shown.forEach(draw); // dimmed, still with its old face until the server has it
      const res = await K.call(
        '/sessions/' + encodeURIComponent(sid) + '/messages/' + encodeURIComponent(mid) + '/reaction?brain='
          + encodeURIComponent((entries.find((e) => e.brain) || {}).brain || K.safely(K.host.brain) || ''),
        C.requestBody({ value, seenSha: (entries.find((e) => e.sha) || {}).sha, nonce: nonces.take(key, { value }) }),
      );
      sending.delete(key);
      nonces.answered(key, res.status);
      const told = log.changedSince(key, moment); // the server spoke through another way meanwhile
      if (res.ok && res.data && res.data.ok !== false) {
        const kept = 'reaction' in res.data ? C.valueOf(res.data.reaction) : C.valueOf(value);
        if (!told) { state.set(key, kept); log.touch(key); }
        if (kept === 'like' || kept === 'love') {
          root.dispatchEvent(new root.CustomEvent('naota:react-positive', { detail: { value: kept } }));
        }
      } else if ((state.get(key) || '') !== C.valueOf(value)) {
        const refused = (res.status >= 400 && res.status < 500) || (res.ok && !!res.data);
        const reason = K.reasonOf(res);
        failed.set(key, {
          value,
          retry: !refused,
          text: !res.status ? ['nmsg.react_offline'] : refused ? ['nmsg.react_refused', { reason }] : ['nmsg.react_failed', { reason }],
        });
      }
      settle(sid, mid, entries);
      save();
    }

    /** Same rule for the corner strip and the hold sheet: the reaction already there is removed. */
    const choose = (msg, value) => {
      const sid = msg.getAttribute('data-sid');
      const mid = midOf(msg);
      return send(sid, mid, C.pickNext(state.get(keyOf(sid, mid)), value));
    };

    function onReaction(ev) {
      const sid = String(ev.session_id);
      const key = keyOf(sid, ev.message_id);
      log.touch(key);
      state.set(key, C.valueOf(ev.reaction));
      failed.delete(key);
      if (!sending.has(key)) nonces.forget(key);
      settle(sid, ev.message_id);
      if (sid === sidNow()) save();
    }

    // ---- assistants' reactions to the owner --------------------------------------------------------
    function setAgents(msg, reactions) {
      if (!msg._jr) msg._jr = { entry: {}, saved: true };
      const entry = msg._jr.entry;
      if (JSON.stringify(entry.agentReactions || []) === JSON.stringify(reactions) && !!msg.querySelector('.nmsg-ag') === !!C.summary(reactions).total) return false;
      entry.agentReactions = reactions;
      draw(msg);
      return true;
    }

    function onAgentReaction(ev) {
      const sid = String(ev.session_id);
      if (sid !== sidNow() || ev.message_id == null) return;
      const list = Array.isArray(ev.agent_reactions) ? ev.agent_reactions : [];
      let targets = withId(sid, ev.message_id).filter(isMine);
      if (!targets.length) {
        const answer = ev.answer_id != null && ev.answer_id !== '' && withId(sid, ev.answer_id)[0];
        const msg = answer ? ownerBefore(answer) : lastOwner();
        if (!msg || midOf(msg)) return;
        // An id older than something already above this message cannot be this message.
        const shown = all('');
        if (shown.slice(0, shown.indexOf(msg)).some((m) => Number(midOf(m)) > Number(ev.message_id))) return;
        if (!msg._jr) msg._jr = { entry: {}, saved: true };
        setId(msg, sid, ev.message_id);
        targets = [msg];
      }
      log.touch(keyOf(sid, ev.message_id));
      targets.forEach((m) => setAgents(m, list));
      save();
    }

    // ---- wiring ---------------------------------------------------------------------------------------
    const view = V.attach(box, {
      onCorner(h) {
        const msg = h.closest('.msg');
        send(msg.getAttribute('data-sid'), midOf(msg), C.cornerNext(state.get(keyOf(msg.getAttribute('data-sid'), midOf(msg)))));
      },
      onPick: (h, value) => { choose(h.closest('.msg'), value); },
    });
    b.add(view.dispose);
    b.on(root, 'naota:i18n', () => K.relabel(box));

    return {
      register,
      giveId,
      bubbleDone,
      turnDone,
      onTurnSaved,
      onReaction,
      onAgentReaction,
      refresh,
      choose,
      valueOf: (msg) => state.get(keyOf(msg.getAttribute('data-sid'), midOf(msg))) || '',
      openStrip: view.openStrip,
      dispose: b.dispose,
    };
  }

  const api = { create };
  root.NaotaChatReactions = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
