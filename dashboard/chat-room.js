/* The chats this page knows and the one on screen. Everybody changes records and
   calls paint(); paint() makes the area show exactly that. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-records.js') : root.NaotaChatRecords);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatRoom = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, records) {
  'use strict';

  const WAITING = new Set(['sent', 'live', 'goal', 'after']);

  function createRoom(cx) {
    const { env, view } = cx;
    const { N } = env;
    const chats = new Map();
    const room = { cur: null, chats };
    const newChat = (sid) => ({ sid: sid || null, convo: [], brain: '', older: null, loaded: false, applied: -1, usedAt: env.now() });
    room.cur = newChat(null);

    // Lines under the last message, one of each at most.
    // The activity lines of the page itself. One line shows: words are back in the box,
    // then the connection, then waiting for a file, then the turn that runs.
    const acts = { returned: null, net: null, wait: null };
    let notice = null; // could not read the newest version of this chat
    let olderBox = null;
    let brainNote = null;

    room.newChat = newChat;
    room.get = (sid) => (room.cur.sid === sid ? room.cur : chats.get(sid));
    room.isOpen = (sid) => Boolean(sid) && room.cur.sid === sid;
    room.put = (chat) => {
      chat.usedAt = env.now();
      if (!chat.sid) return;
      chats.delete(chat.sid);
      chats.set(chat.sid, chat);
      if (chats.size > N.CHATS) {
        const old = Array.from(chats.keys()).find((id) => id !== room.cur.sid && !cx.turns.live.has(id));
        if (old) chats.delete(old);
      }
    };
    room.save = () => records.saveSession(env, room.cur);

    // Extra messages not read yet stay under the answer being written.
    const unread = (rec) => Boolean(rec.steer && WAITING.has(rec.steer.state));

    // So do words lined up in a call.
    const waits = (rec) => unread(rec) || Boolean(rec.draft);

    function lastSpoken(convo) {
      for (let i = convo.length - 1; i >= 0; i -= 1) if (convo[i].role !== 'note' && !convo[i].draft) return convo[i];
      return null;
    }

    /* o: {own: the owner's own message, always go to the end; fresh: something new came;
           batch: many at once, no slide-in} */
    room.paint = (o) => {
      const opts = o || {};
      const chat = room.cur;
      const turn = cx.turns.live.get(chat.sid);
      const last = lastSpoken(chat.convo);
      const list = [];
      const work = () => {
        if (brainNote) list.push(brainNote);
        if (chat.older && chat.older.con && chat.convo.length) {
          if (!olderBox) olderBox = view.olderBox(() => cx.history.older());
          list.push(olderBox.el);
        }
        const below = [];
        chat.convo.forEach((rec) => {
          if (rec.stale) { rec.el = null; rec.stale = false; }
          if (!rec.el) rec.el = view.draw(rec, { batch: opts.batch, live: rec === last && !turn });
          if (rec.buoc && !rec.stepsEl) rec.stepsEl = view.drawSteps(rec.buoc, false);
          if (turn && waits(rec)) { below.push(rec.el); return; }
          if (rec.stepsEl) list.push(rec.stepsEl);
          list.push(rec.el);
        });
        if (turn) {
          cx.turns.dress(turn);
          if (turn.stepsEl) list.push(turn.stepsEl);
          if (turn.bubble) list.push(turn.bubble);
        }
        list.push(...below);
        const act = acts.returned || acts.net || acts.wait || (turn && turn.act);
        if (act) list.push(act.el);
        if (notice) list.push(notice);
        view.arrange(list);
      };
      view.steady(() => env.batch(work));
      if (opts.own) env.host('scroll.toEnd');
      else if (opts.fresh) env.host('scroll.arrived');
    };

    // Forget the drawn nodes, for a chat that leaves the screen.
    room.undress = (chat) => {
      chat.convo.forEach((r) => { r.el = null; r.stepsEl = null; });
      const turn = cx.turns.live.get(chat.sid);
      if (turn) cx.turns.undress(turn);
    };

    room.add = (chat, rec, o) => {
      if (rec.born == null) rec.born = env.now();
      let at = chat.convo.length;
      // An answer goes above extra messages it did not read.
      if (rec.role === 'naota' && (!rec.keep || rec.flow)) while (at > 0 && waits(chat.convo[at - 1])) at -= 1;
      chat.convo.splice(at, 0, rec);
      if (chat === room.cur) { room.paint({ fresh: true, ...o }); if (!rec.keep) room.save(); }
      return rec;
    };
    room.remove = (chat, rec) => {
      const at = chat.convo.indexOf(rec);
      if (at < 0) return;
      chat.convo.splice(at, 1);
      if (chat === room.cur) { room.paint(); room.save(); }
    };
    // A small line in the chat: {text} or {key, vars}, icon, stay.
    room.note = (what, sid) => {
      const chat = sid ? room.get(sid) : room.cur;
      if (!chat) return null;
      const rec = room.add(chat, { role: 'note', text: '', keep: true, ...what });
      if (!what.stay) env.later(() => room.remove(chat, rec), N.FLASH);
      return rec;
    };
    room.flash = (text) => room.note({ text: String(text || '') });

    function setAct(slot, key, icon) {
      const old = acts[slot];
      if ((old ? old.key : null) === (key || null)) return;
      if (old) old.stop();
      acts[slot] = null;
      if (key) {
        const act = view.activityLine();
        act.label({ key, icon });
        act.run(env.now());
        acts[slot] = Object.assign(act, { key });
        // Any newer line ends "your words are back in the box".
        if (slot !== 'returned') setAct('returned', null);
      }
      room.paint({ fresh: Boolean(key) });
    }
    room.setLine = (key) => setAct('net', key, 'triangle-alert');
    room.setWait = (on) => setAct('wait', on ? 'app.att_wait_send' : null);
    room.setReturned = (key) => setAct('returned', key, 'triangle-alert');
    room.setNotice = (key, retry) => {
      if (!key && !notice) return;
      notice = key ? view.openNotice(key, retry) : null;
      room.paint({ fresh: Boolean(key) });
    };
    room.setBrainNote = (name, onswitch) => {
      if (!name && !brainNote) return;
      brainNote = name ? view.brainNote(name, onswitch) : null;
      room.paint();
    };
    room.olderBusy = (on) => { if (olderBox) olderBox.busy(on); };

    // Put another chat on screen. Nothing of the old one stays behind.
    room.swap = (chat) => {
      room.undress(room.cur);
      // A bubble the voice part was still filling lost its words; done() brings it back.
      room.cur.convo = room.cur.convo.filter((r) => !r.flow);
      if (room.cur.sid) room.put(room.cur);
      room.cur = chat;
      if (chat.sid) room.put(chat);
      if (acts.returned) acts.returned.stop();
      acts.returned = null;
      notice = null;
      brainNote = null;
      olderBox = null;
      const drawAll = () => { view.clear(); if (chat.convo.length || acts.net || cx.turns.live.has(chat.sid)) room.paint({ batch: true }); };
      env.batch(drawAll);
    };

    room.lastUser = () => {
      const c = room.cur.convo;
      for (let i = c.length - 1; i >= 0; i -= 1) if (c[i].role === 'user' && !c[i].goalRound && !c[i].draft) return c[i];
      return null;
    };
    room.unread = unread;
    room.byEl = (el) => room.cur.convo.find((r) => r.el === el) || null;
    room.lastSpoken = () => lastSpoken(room.cur.convo);
    return room;
  }

  return { createRoom };
});
