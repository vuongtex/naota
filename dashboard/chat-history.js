/* Opening chats, older pages, catching up with the server, coming back after a
   reload. Shows what the browser remembers at once and always asks the server. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-records.js') : root.NaotaChatRecords, node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatHistory = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, records, blocks) {
  'use strict';

  function createHistory(cx) {
    const { env, room } = cx;
    const { N, host, win } = env;
    const asked = new Map(); // sid -> newest question to the server {at, promise, done, dirty}
    const kept = new Map(); // sid -> {sess, at}: what the browser store remembered
    const lastByBrain = new Map(); // brain key -> the chat last seen there
    let keptReady = Promise.resolve();
    let openSeq = 0;
    let holding = false;
    let olderBusy = null;
    let noticeOf = null; // the chat the "may be old" line speaks of
    let comparing = null; // the newest compare(), an older one gives way

    // ---- asking the server ------------------------------------------------------
    /* The tail of a chat. Shares a question that is still young (never one that hangs),
       and once the answer of a prefetch from a moment ago. */
    function tail(sid, how) {
      const old = asked.get(sid);
      const pre = how === 'prefetch';
      if (how !== 'fresh' && old && !old.dirty && env.now() - old.at < (old.done ? N.FRESH : N.OPEN_SLOW) && (!old.done || old.pre)) {
        old.pre = pre;
        return old.promise;
      }
      const q = { at: env.now(), done: false, dirty: false, pre };
      q.promise = env.http(`/sessions/${encodeURIComponent(sid)}?limit=${N.TAIL}&tools=0`).then((r) => {
        q.done = true;
        const ok = r.ok && Array.isArray(r.body.messages);
        const gone = r.status === 404 && Boolean(r.body && r.body.error);
        if (ok) {
          kept.set(sid, { sess: r.body, at: q.at });
          host('store.put', sid, r.body, env.now());
        } else {
          q.dirty = true;
          if (gone) { kept.delete(sid); host('store.del', sid); }
        }
        return { ok, gone, sess: r.body, since: q.at };
      });
      asked.set(sid, q);
      return q.promise;
    }
    function dirty(sid) { const q = asked.get(sid); if (q) q.dirty = true; }

    // Put a server answer into a chat. Older answers never overwrite newer ones.
    function apply(chat, sess, since) {
      if (since < chat.applied) return;
      chat.applied = since;
      const turn = cx.turns.live.get(chat.sid);
      const list = sess.messages.map((m) => records.fromServer(env, m, sess.brain || '')).filter(Boolean);
      const got = records.merge(chat.convo, list, {
        hasMore: Boolean(sess.has_more), since, now: env.now(), liveText: turn && !turn.rec ? turn.text : null,
        pending: (r) => Boolean(r.cid && cx.sender.owns(r.cid)),
      });
      const before = chat.convo;
      chat.convo = got.convo;
      chat.brain = sess.brain || chat.brain;
      chat.brainUi = sess.brain_ui;
      chat.brainName = sess.brain_name;
      const cursor = records.cursorOf(got.convo);
      const grew = !got.reset && chat.older && chat.older.id != null && cursor && cursor.id === chat.older.id;
      chat.older = cursor ? { ...cursor, con: grew ? chat.older.con : Boolean(sess.has_more) } : null;
      chat.loaded = true;
      if (chat !== room.cur) return;
      const lastBefore = before[before.length - 1];
      const news = got.convo.length > 0 && got.convo[got.convo.length - 1] !== lastBefore;
      room.paint({ fresh: news });
      brainLabel();
      room.save();
    }

    function notice(sid, key, again) { noticeOf = key ? sid : null; room.setNotice(key, again); }
    // Has a question asked later than this one already been answered?
    const outdone = (sid, since) => { const c = room.get(sid); return Boolean(c) && c.applied >= since; };

    /* Read the end of a chat again and compare. Also settles messages whose fate is
       unknown. Resolves to false when the server could not be asked. */
    async function catchUp(sid) {
      const r = await tail(sid, 'fresh');
      if (!r.ok && !r.gone) return false;
      const chat = room.get(sid);
      if (r.ok && chat) apply(chat, r.sess, r.since);
      if (chat && noticeOf === sid) notice(null);
      const list = r.ok ? r.sess.messages.map((m) => {
        const p = m.role === 'user' ? blocks.parse(m.content) : null;
        return { mid: m.id, role: m.role, said: p ? (p.said || p.words).trim() : '' };
      }) : [];
      cx.sender.settle(sid, list);
      return true;
    }

    // ---- which chat belongs to which brain ------------------------------------------
    const same = (a, b) => base.brainKey(a) === base.brainKey(b);
    // After a reload the chosen brain may still be the first of the list: trust the chat.
    function remember(chat, booting) {
      if (!chat.sid || host('page.borrowed')) return;
      const now = host('brain.current');
      const own = [chat.brainUi, chat.brain].filter(Boolean);
      const keys = own.length && (booting || !now || own.some((x) => same(x, now))) ? own : [now];
      keys.filter(Boolean).forEach((k) => lastByBrain.set(base.brainKey(k), chat.sid));
    }

    // ---- label of a chat from another brain ----------------------------------------
    function brainLabel(follow) {
      const chat = room.cur;
      const ui = follow ? follow.brain_ui : chat.brainUi || chat.brain;
      const now = host('brain.current');
      if (!ui || !now || same(ui, now) || (!follow && same(chat.brain, now))) { room.setBrainNote(null); return; }
      const name = (follow ? follow.brain_name : chat.brainName) || host('brain.nameOf', base.brainUi(ui)) || blocks.baseName(ui);
      room.setBrainNote(name, host('brain.has', base.brainUi(ui)) ? () => {
        cx.keepChat = true; // the chat on screen stays, only the chosen brain changes
        host('brain.select', base.brainUi(ui));
        cx.keepChat = false;
        room.setBrainNote(null);
      } : null);
    }

    // ---- putting a chat on screen ----------------------------------------------------
    function show(chat, reason) {
      cx.intake.leaving(); // said or typed while this chat was still on its way
      remember(chat);
      room.swap(chat);
      if (!holding && chat.convo.length) host('scroll.toEnd');
      host('voice.chatChanged', chat.sid);
      brainLabel();
      host('misc.clearJobs');
      if (chat.sid) {
        host('misc.refreshJobs', chat.sid);
        host('misc.chatRead', chat.sid);
        host('resume.opened', chat.sid, cx.turns.isRunning(chat.sid));
        cx.sender.opened(chat.sid);
      }
      host('suggest.drop');
      cx.box.sync();
      room.save();
      env.emit('naota:sessions-changed', { reason });
      fillScreen();
    }
    function fromKept(sid, sess, since) {
      const chat = room.get(sid) || room.newChat(sid);
      const stamp = chat.applied;
      apply(chat, sess, since);
      chat.applied = Math.max(stamp, -1); // any answer of the server is newer than a memory
      return chat;
    }

    function open(sid, wanted, o) {
      const opts = o || {};
      openSeq += 1;
      const mine = openSeq;
      const current = () => {
        if (mine !== openSeq) return false;
        try { return !wanted || wanted() !== false; } catch (e) { env.report('open', e); return true; }
      };
      if (!current()) return Promise.resolve();
      holding = false;
      notice(null);
      cx.leaving(sid);
      if (opts.empty) {
        const chat = room.newChat(sid);
        chat.loaded = true;
        show(chat, 'open');
        return Promise.resolve();
      }
      let drawn = false;
      const draw = (chat) => {
        drawn = true;
        if (room.cur !== chat) show(chat, 'open');
      };
      const known = room.get(sid);
      if (known && (known.loaded || known === room.cur)) draw(known);
      else if (kept.has(sid)) draw(fromKept(sid, kept.get(sid).sess, -1));
      else {
        keptReady.then(() => {
          if (drawn || !current() || !kept.has(sid)) return;
          draw(fromKept(sid, kept.get(sid).sess, -1));
        });
      }
      host('misc.readBatch', sid);
      return new Promise((resolve) => {
        let settled = false;
        let slow = null;
        const ask = (how) => {
          const since = env.now();
          env.cancel(slow);
          slow = env.later(() => {
            if (current() && !settled && !outdone(sid, since)) notice(sid, drawn ? 'app.open_stale' : 'app.open_slow', again);
            resolve();
          }, N.OPEN_SLOW);
          tail(sid, how).then((r) => {
            if (!current()) { env.cancel(slow); resolve(); return; }
            if (r.ok) {
              settled = true;
              env.cancel(slow);
              const chat = room.get(sid) || room.newChat(sid);
              apply(chat, r.sess, r.since);
              notice(null);
              draw(chat);
              fillScreen();
            } else if (!settled) {
              env.cancel(slow);
              if (r.gone && drawn && !cx.sender.has(sid)) { show(room.newChat(null), ''); drawn = false; }
              if (!(r.gone && cx.sender.has(sid)) && !outdone(sid, r.since)) notice(sid, drawn ? 'app.open_stale' : 'app.open_failed', again);
            }
            resolve();
          });
        };
        const again = () => { notice(null); if (current()) ask('fresh'); };
        ask('open');
      });
    }

    // ---- older pages --------------------------------------------------------------------
    function older() {
      if (olderBusy) return olderBusy;
      const chat = room.cur;
      const from = chat.older;
      if (!from || !from.con || !chat.sid) return Promise.resolve(false);
      room.olderBusy(true);
      const url = `/sessions/${encodeURIComponent(chat.sid)}/messages?limit=${N.OLDER}&tools=0`
        + `&before_ts=${encodeURIComponent(from.ts)}&before_id=${encodeURIComponent(from.id == null ? '' : from.id)}`;
      const job = env.http(url).then((r) => {
        if (olderBusy === job) olderBusy = null;
        if (chat !== room.cur) return false;
        room.olderBusy(false);
        if (!r.ok || !Array.isArray(r.body.messages) || chat.older !== from) return false;
        const have = new Set(chat.convo.map((x) => x.mid).filter((x) => x != null));
        const list = r.body.messages.map((m) => records.fromServer(env, m, chat.brain)).filter((x) => x && !have.has(x.mid));
        chat.convo = list.concat(chat.convo);
        const head = r.body.messages[0];
        chat.older = head ? { ts: head.ts, id: head.id, con: Boolean(r.body.has_more) } : { ...from, con: false };
        room.paint({ batch: true });
        room.save();
        fillScreen();
        return list.length > 0;
      });
      olderBusy = job;
      return job;
    }
    // A page shorter than the screen gives nothing to scroll: go on by itself.
    function fillScreen() {
      const box = cx.view.area();
      if (box && box.clientHeight > 0 && box.scrollHeight <= box.clientHeight && room.cur.older && room.cur.older.con) older();
    }
    function scrolled() {
      const box = cx.view.area();
      if (box && box.scrollTop < box.clientHeight) older();
    }

    // ---- new, blank, another brain ---------------------------------------------------------
    function blank() {
      openSeq += 1;
      cx.leaving(null);
      room.swap(room.newChat(null));
      host('voice.chatChanged', null);
      host('suggest.drop');
      cx.box.sync();
    }
    function fresh(focus) {
      openSeq += 1;
      cx.leaving(null);
      show(room.newChat(null), '');
      if (focus !== false) cx.box.focus();
    }
    // Only when the owner chose it; the list of brains arriving is not a choice.
    function brainChanged(value) {
      if (cx.keepChat) return;
      host('voice.brainChanged');
      if (host('page.borrowed')) { blank(); room.save(); return; }
      const back = lastByBrain.get(base.brainKey(value)) || lastByBrain.get(base.brainKey(host('brain.current')));
      fresh(false);
      if (back) open(back);
    }

    // ---- prefetch ------------------------------------------------------------------------------
    function prefetch(sid) {
      if (sid && !room.isOpen(sid)) return tail(sid, 'prefetch').then(() => undefined);
      return Promise.resolve();
    }
    async function prefetchMany(list) {
      const save = win.navigator && win.navigator.connection && win.navigator.connection.saveData;
      if (save) return;
      await keptReady;
      const some = (list || []).slice(0, N.PREFETCH);
      for (const sid of some) {
        const k = kept.get(sid);
        if (!room.isOpen(sid) && !(k && env.now() - k.at < N.EXPIRE)) await prefetch(sid);
      }
    }

    // ---- after a reload ----------------------------------------------------------------------------
    function boot() {
      const s = records.loadSession(env);
      if (s) {
        const chat = Object.assign(room.newChat(s.sid), { convo: s.convo, brain: s.brain, brainUi: s.brainUi, brainName: s.brainName, older: s.older, loaded: Boolean(s.sid) });
        room.swap(chat);
        if (chat.convo.length) host('scroll.toEnd');
        remember(chat, true);
        brainLabel();
      }
      const all = host('store.all');
      if (all && typeof all.then === 'function') {
        keptReady = all.then((rows) => {
          (Array.isArray(rows) ? rows : []).forEach((r) => {
            if (r && r.id && r.sess && Array.isArray(r.sess.messages) && !kept.has(r.id)) kept.set(r.id, { sess: r.sess, at: r.at || 0 });
          });
        });
      }
      if (room.cur.sid) { host('misc.readBatch', room.cur.sid); compare(room.cur.sid, 0); }
    }
    /* Is the open chat still the newest? The network of a phone that just woke up may
       need a moment; after that the owner must know that messages may be missing. */
    async function compare(sid, tries) {
      const mine = {};
      comparing = mine;
      const since = env.now();
      const wanted = () => comparing === mine && room.isOpen(sid) && !outdone(sid, since);
      const say = () => { if (wanted()) notice(sid, 'app.open_stale', () => { notice(null); compare(sid, 2); }); };
      const slow = env.later(say, N.OPEN_SLOW);
      const ok = await catchUp(sid);
      env.cancel(slow);
      if (ok || !wanted()) return;
      if (tries < 2) env.later(() => { if (wanted()) compare(sid, tries + 1); }, N.RETRY); else say();
    }

    async function forget() {
      kept.clear();
      asked.clear();
      lastByBrain.clear();
      room.chats.clear();
      env.forget(records.SESSION);
      await host('store.clear');
    }

    return {
      open, older, blank, fresh, brainChanged, brainLabel, remember, prefetch, prefetchMany, catchUp, dirty, boot, scrolled, forget, compare,
      hold() { holding = true; host('scroll.release'); },
      olderIsBusy: () => Boolean(olderBusy),
    };
  }

  return { createHistory };
});
