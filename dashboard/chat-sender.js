/* Sending. Every message is one item in one list, always in exactly one place:
   in the chat on the server, on its way (and marked so), or back in the box. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks, node ? require('./chat-outbox.js') : root.NaotaChatOutbox);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatSender = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks, outboxes) {
  'use strict';

  /* phase: queued (waits for the line, a confirmation or a turn), binding (a new chat is
     being set up), sent, verify (sent, fate unknown: the chat is being read), parked
     (belongs to a chat that is not open; goes back to the box when it is), done. */

  function createSender(cx) {
    const { env, room, turns } = cx;
    const { N, host } = env;
    const box = outboxes.createOutbox(env, cx.tab);
    const bootAt = env.now();
    const bound = new Map(); // new chat -> promise, or true once its choices are attached
    const expected = new Map(); // chat -> until when the server may start a turn of its own
    let holdTimer = null;

    const running = (sid) => turns.isRunning(sid);
    const isWait = (p) => Boolean(p && typeof p.then === 'function');
    const serverQueue = (sid) => expected.get(sid) || 0;

    // ---- one place each ---------------------------------------------------------
    function recOf(item) {
      const chat = room.get(item.sid);
      return chat ? chat.convo.find((r) => r.cid === item.id) : null;
    }
    function setSteer(rec, state) {
      if (!rec) return;
      if (rec.steer) rec.steer.state = state; else { rec.steer = { state }; rec.stale = true; }
      cx.view.steerState(rec);
      if (!room.cur.convo.includes(rec)) return;
      if (rec.stale) room.paint();
      room.save();
    }
    function confirm(item) {
      item.phase = 'done';
      env.cancel(item.timer);
      box.remove(item);
      const rec = recOf(item);
      if (rec) delete rec.cid;
      room.save();
      holdLine();
    }

    /* Back to the box: words, files and quote together, and the bubble goes. A message
       that was tried in a chat nobody looks at waits there until that chat is opened. */
    function giveBack(list, key) {
      const mine = [];
      list.forEach((item) => {
        const ours = box.present(item);
        env.cancel(item.timer);
        const turn = turns.live.get(item.sid);
        if (turn && turn.item === item.id && !turn.heard) turns.finish(item.sid, 'cancel');
        if (!room.isOpen(item.sid) && item.tries) {
          item.phase = 'parked';
          item.parked = true;
          box.save(item);
          return;
        }
        item.phase = 'done';
        box.remove(item);
        const chat = room.get(item.sid);
        const rec = recOf(item);
        if (rec) room.remove(chat, rec);
        if (ours) mine.push(item);
        if (chat && chat.local && !chat.convo.some((r) => !r.keep)) unmake(chat);
      });
      if (mine.length) {
        restore(mine);
        cx.lineNote(); // first the line of the connection: the news is that words came back
        if (key) room.setReturned(key);
      }
      holdLine();
      cx.box.sync();
    }
    // A chat whose only message never left is an empty chat again.
    function unmake(chat) {
      bound.delete(chat.sid);
      room.chats.delete(chat.sid);
      const { sid } = chat;
      chat.sid = null;
      cx.unclaimFolder(sid);
      if (chat === room.cur) room.save();
    }
    function restore(list) {
      const texts = list.map((item) => {
        if (list.length > 1 || cx.tray.quote()) return item.msg;
        const got = host('msg.splitQuote', item.msg);
        if (!got || !got.quote) return item.msg;
        cx.tray.setQuote(got.quote);
        return got.text;
      });
      list.forEach((item) => cx.tray.restore(filesOf(item)));
      cx.box.prepend(texts.filter(Boolean).join('\n'));
    }
    function filesOf(item) {
      if (item.files) return item.files;
      const p = blocks.parse(item.payload.message); // written by an earlier version
      return p.files.map((f, i) => ({ ...f, ...(item.atts[i] || {}), staged: f.staged }));
    }

    // ---- the pump: what may go now, in order -------------------------------------
    function pump(sid) {
      if (sid === undefined) { new Set(box.items.map((x) => x.sid)).forEach((s) => pump(s)); return; }
      for (const item of box.of(sid)) {
        if (item.phase === 'parked' || item.phase === 'done') continue;
        if (item.phase === 'binding' || item.phase === 'verify') break;
        if (item.phase === 'sent') { if (item.kind === 'steer') continue; break; }
        if (!cx.link.ready()) break;
        if (item.notBefore > env.now()) { env.later(() => pump(sid), item.notBefore - env.now() + 1); break; }
        if (!box.present(item)) { // the tab that wrote it has dealt with it
          const rec = recOf(item);
          confirm(item);
          if (rec) room.remove(room.get(sid), rec);
          cx.history.catchUp(sid);
          continue;
        }
        if (running(sid)) {
          if (!steerable(item)) { setSteer(recOf(item), 'after'); break; }
          if (!sendSteer(item)) break;
        } else {
          const wait = serverQueue(sid) - env.now();
          if (wait > 0) env.later(() => pump(sid), wait + 1); else openTurn(item);
          break;
        }
      }
      holdLine();
    }

    const steerText = (item) => blocks.steerMessage(item.core, filesOf(item));
    // Plans, goals, workflow runs and very long texts wait for a turn of their own.
    function steerable(item) {
      return typeof item.core === 'string' && !(item.opts && item.opts.apart) && steerText(item).length <= N.STEER_MAX;
    }

    function openTurn(item) {
      item.kind = 'chat';
      const rec = recOf(item);
      if (rec && rec.steer) { // it waited below the last answer, whose buttons are still live
        delete rec.steer;
        rec.stale = true;
        host('asks.lockAll');
      }
      const opts = item.opts || {};
      if (!opts.told) {
        item.opts = { ...opts, told: true };
        host('goal.sent', item.sid, item.msg, opts.given || {});
      }
      const p = item.payload;
      turns.begin(item.sid, { own: true, voice: Boolean(p.voice), voiceTurn: p.voice_turn_id }).item = item.id;
      const ready = item.fresh ? bindChat(item.sid) : true;
      if (ready === true) { transmit(item, p); return; }
      item.phase = 'binding';
      ready.then(() => {
        if (item.phase !== 'binding') return;
        item.phase = 'queued';
        if (cx.link.ready()) transmit(item, p); else giveBack([item], 'app.ws_mat_ket_noi');
      });
    }
    // Attach what was chosen while the chat was empty; `true` when there was nothing.
    function bindChat(sid) {
      if (bound.has(sid)) return bound.get(sid);
      const project = host('bind.project', sid);
      host('bind.model', sid);
      const folder = cx.claimFolder(sid);
      const repo = () => host('bind.repo', sid);
      // Folder first, repository after it: both write the folder list of the chat.
      const all = [project, isWait(folder) ? folder.then(repo, repo) : repo()].filter(isWait);
      if (!all.length) { bound.set(sid, true); return true; }
      const limit = new Promise((resolve) => { env.later(resolve, N.BIND); });
      const ready = Promise.race([Promise.all(all), limit]).then(() => { bound.set(sid, true); });
      bound.set(sid, ready);
      return ready;
    }

    function transmit(item, frame) {
      const { phase, sentAt } = item;
      const first = !item.tries;
      // Kept before it leaves: the confirmation may be faster than the next line.
      Object.assign(item, { phase: 'sent', sentAt: env.now(), tries: item.tries + 1 });
      box.save(item);
      // Not confirmed in time: the line is dead even if the browser believes in it.
      const conn = cx.link.conn();
      env.cancel(item.timer);
      item.timer = env.later(() => {
        if (item.phase === 'sent' && cx.link.conn() === conn) cx.link.renew('ping');
      }, N.ANSWER);
      if (cx.link.send(frame)) {
        if (first) host('bind.sent', item.sid);
        return true;
      }
      env.cancel(item.timer);
      Object.assign(item, { phase, sentAt, tries: item.tries - 1 });
      box.save(item);
      return false;
    }
    function sendSteer(item) {
      if (!box.claim(item)) { // another tab is sending it: see what became of it
        item.phase = 'verify';
        env.later(() => lookUp(item.sid), N.RETRY);
        return false;
      }
      const goal = Boolean(host('goal.active', item.sid));
      item.kind = 'steer';
      const rec = recOf(item);
      setSteer(rec, 'sent');
      if (rec) { rec.steer.at = env.now(); room.save(); } // when it leaves, see overtaken()
      if (!transmit(item, { action: 'steer', session_id: item.sid, message: steerText(item), client_id: item.id, goal })) return false;
      if (goal) host('goal.steered', item.sid, item.msg);
      return true;
    }

    // ---- line down, line up ----------------------------------------------------------
    const held = () => box.items.filter((x) => x.phase === 'queued' || x.phase === 'binding');
    function holdLine() {
      cx.lineNote();
      if (cx.link.ready() || holdTimer) return;
      const list = held();
      if (!list.length) return;
      const since = (x) => Math.max(x.at, bootAt, cx.link.downSince());
      holdTimer = env.later(() => {
        holdTimer = null;
        if (cx.link.ready()) return;
        const late = held().filter((x) => env.now() - since(x) >= N.HOLD);
        if (late.length) giveBack(late, 'app.ws_tra_tin'); else holdLine();
      }, Math.max(1, Math.min(...list.map(since)) + N.HOLD - env.now()));
    }
    function down() {
      const list = box.items.filter((x) => x.phase === 'binding');
      if (list.length) giveBack(list, 'app.ws_mat_ket_noi'); else holdLine();
    }
    // After hello: every message of the old line is sent again or looked up.
    function up() {
      env.cancel(holdTimer);
      holdTimer = null;
      const look = new Set();
      box.items.slice().forEach((item) => {
        if (item.phase === 'parked' || item.phase === 'done') return;
        const old = env.now() - item.at >= N.EXPIRE;
        if (item.phase === 'queued') { if (old) giveBack([item], 'app.ws_tra_tin'); return; }
        if (item.phase === 'sent' && item.kind === 'chat' && !item.stopped && !old && item.tries < N.TRIES) {
          turns.begin(item.sid, { voice: Boolean(item.payload.voice) }).item = item.id;
          transmit(item, item.payload);
          return;
        }
        item.phase = 'verify';
        look.add(item.sid);
      });
      look.forEach((sid) => lookUp(sid));
      pump();
    }
    async function lookUp(sid) {
      if (await cx.history.catchUp(sid)) return;
      const lost = box.of(sid).filter((x) => x.phase === 'verify' && x.tries >= N.TRIES);
      if (lost.length) giveBack(lost, 'app.ws_tin_loi');
      if (box.of(sid).some((x) => x.phase === 'verify')) env.later(() => { if (cx.link.ready()) lookUp(sid); }, N.RETRY);
    }
    // The end of a chat was just read: decide about everything whose fate was unknown.
    function settle(sid, messages) {
      box.of(sid).filter((x) => x.phase === 'verify').forEach((item) => {
        const words = blocks.parse(item.kind === 'steer' ? steerText(item) : item.payload.message);
        if (outboxes.arrived(item, messages, (words.said || words.words).trim())) confirm(item);
        else if (item.stopped || env.now() - item.at >= N.EXPIRE) giveBack([item], 'app.ws_tra_tin');
        else if (item.tries >= N.TRIES) giveBack([item], 'app.ws_tin_loi');
        else item.phase = 'queued';
      });
      if (cx.link.ready()) { dropDead(sid); pump(sid); }
    }
    // Extra messages the server stored, but whose waiting list is gone (it restarted).
    function dropDead(sid) {
      const chat = room.get(sid);
      if (!chat || running(sid) || serverQueue(sid) > env.now()) return;
      for (let i = chat.convo.length - 1; i >= 0; i -= 1) {
        const r = chat.convo[i];
        if (r.role === 'naota' && !r.error && !r.keep) return;
        if (r.steer && !r.cid && room.unread(r)) setSteer(r, 'dropped');
      }
    }

    // ---- frames about sending ------------------------------------------------------------
    function ack(f) {
      const item = box.find(f.client_msg_id);
      if (!item) return;
      const { sid } = item;
      const turn = turns.live.get(sid);
      const mine = Boolean(turn && turn.item === item.id);
      if (f.rejected) {
        // Not run and not stored. A turn of somebody else in this chat goes on.
        turns.refuse(sid, Boolean(f.running));
        if (mine) Object.assign(turn, { item: null, sync: true, acked: turn.acked || Boolean(f.running) });
        if (mine && !f.running && !turn.heard) turns.finish(sid, 'cancel');
        giveBack([item], null);
        return;
      }
      confirm(item);
      const chat = room.get(sid);
      if (chat) chat.local = false;
      if (mine) turn.acked = true;
      if (f.dup) {
        // Answered while the line was down: close the turn and fetch the answer.
        if (!f.running && turn && !turn.heard) turns.finish(sid, 'lost');
        cx.history.catchUp(sid);
      }
      pump(sid);
    }
    function steerAck(f) {
      const item = box.find(f.client_id);
      if (!item) return;
      const rec = recOf(item);
      const known = rec && rec.steer && rec.steer.state; // its turn may have been told of first
      const state = ['read', 'turn', 'dropped'].includes(known) ? known : f.mode === 'live' || f.mode === 'goal' ? f.mode : 'after';
      if (rec) rec.steer = { ...rec.steer, id: f.steer_id || 0, client: item.id };
      confirm(item);
      if (state === 'goal') host('goal.merged', item.sid, item.msg);
      if (state === 'after' && !running(item.sid)) expected.set(item.sid, env.now() + N.AFTER);
      setSteer(rec, state);
    }
    function steerNews(f) {
      const sid = f.session_id;
      const chat = room.get(sid);
      const turn = turns.live.get(sid);
      const ids = (Array.isArray(f.ids) ? f.ids : []).filter(Boolean);
      const clients = Array.isArray(f.client_ids) ? f.client_ids : [];
      const isTurn = f.type === 'steer_turn';
      // Without any id the server made one turn of everything it held; ours (cid) it never had.
      const all = isTurn && !ids.length && !clients.length;
      const recs = (chat ? chat.convo : []).filter((r) => r.steer && (all ? r.steer.state === 'after' && !r.cid
        : (r.steer.id && ids.includes(r.steer.id)) || clients.includes(r.steer.client || r.cid)));
      recs.forEach((r) => { r.steer.client = r.steer.client || r.cid; });
      clients.forEach((id) => { const item = box.find(id); if (item) confirm(item); });
      if (turn && f.type === 'steer_read') turns.split(turn);
      recs.forEach((r) => setSteer(r, { steer_read: 'read', steer_turn: 'turn', steer_dropped: 'dropped' }[f.type]));
      if (chat === room.cur && recs.length) room.paint({ fresh: true });
      if (f.type === 'steer_read' && recs.length) host('goal.steerRead', sid);
      if (!recs.length && turn) turn.sync = true; // written in another tab
      else if (!recs.length && chat) cx.history.catchUp(sid);
      if (isTurn) turns.owed.delete(sid);
      if (isTurn && !turn) expected.set(sid, env.now() + N.AFTER); // a moment ahead of its turn
      else if (f.type !== 'steer_read') expected.delete(sid);
      if (f.type === 'steer_dropped') pump(sid);
    }

    // ---- making a message ------------------------------------------------------------------
    /* spec: {words: what the owner reads, core: the same with a ready-made block before it,
       skill, opts}. Takes the files of the tray with it. */
    function post(spec) {
      const { opts } = spec;
      const files = cx.tray.take();
      const chat = room.cur;
      const brain = host('brain.current') || '';
      if (!chat.sid) {
        Object.assign(chat, { sid: base.newId(), local: true, loaded: true, brain });
        room.put(chat);
        cx.history.remember(chat);
      }
      const { sid } = chat;
      const { words } = spec;
      const said = !words && files.length ? blocks.AI.fileOnly : '';
      const core = spec.core + said;
      const voice = Boolean(opts.voiceInput || host('voice.inCall'));
      const now = env.now();
      const id = base.newId();
      const payload = {
        message: blocks.compose({ openFile: cx.openFile(), files, skill: spec.skill, core, screen: cx.screen({ voice }) }),
        brain, session_id: sid, voice, voice_input: Boolean(opts.voiceInput),
        wf_run: Boolean(opts.wfRun), origin_chat: opts.origin || '', ...(opts.extra || {}),
      };
      if (voice) payload.voice_turn_id = cx.nextVoiceTurn();
      const atts = files.map(({ name, kind, url }) => ({ name, kind, url }));
      const rec = { role: 'user', text: words, atts, ts: now, born: now, brain };
      if (said) rec.said = said;
      const round = core.includes('NAOTA_GOAL_ROUND') && host('goal.readRound', core);
      if (round) rec.goalRound = round;
      // How to find this message on the server later: the last known id, and how many
      // equal sentences already follow it.
      const known = chat.convo.reduce((n, r, i) => (r.mid != null ? i : n), -1);
      const same = (r) => r.role === 'user' && (r.said || r.text).trim() === (said || words).trim();
      const before = chat.convo.slice(known + 1).filter(same).length;
      if (opts.extra) return postRaw(rec, payload, chat, opts.given);
      rec.cid = id;
      payload.client_msg_id = id;
      const item = {
        id, sid, msg: words, atts, files, payload, core, at: now, tries: 0, kind: 'chat', phase: 'queued',
        seen: known < 0 ? null : chat.convo[known].mid, before, fresh: Boolean(chat.local),
        opts: { apart: Boolean(opts.wfRun || opts.prefix || opts.goal), given: opts.given },
      };
      const queue = box.of(sid).some((x) => x.phase !== 'parked');
      if (cx.link.ready() && (running(sid) || queue)) rec.steer = { state: steerable(item) ? 'sent' : 'after' };
      box.add(item);
      room.add(chat, rec, { own: true });
      pump(sid);
      cx.box.sync();
      return true;
    }
    // The voice part keeps its own receipts: its frame goes as it is, or not at all.
    function postRaw(rec, payload, chat, given) {
      if (!cx.link.ready()) return false;
      host('goal.sent', payload.session_id, rec.text, given || {});
      const go = () => {
        if (!cx.link.send(payload)) return false;
        turns.begin(payload.session_id, { own: true, voice: true, voiceTurn: payload.voice_turn_id }).acked = true;
        host('bind.sent', payload.session_id);
        return true;
      };
      room.add(chat, rec, { own: true });
      const ready = chat.local ? bindChat(payload.session_id) : true;
      chat.local = false;
      if (ready === true) return go();
      ready.then(go);
      return true;
    }

    // ---- stop, leave ------------------------------------------------------------------------
    function stop() {
      const { sid } = room.cur;
      host('voice.stopped');
      if (!sid) return;
      host('goal.pause', sid);
      box.of(sid).filter((x) => x.phase === 'sent' || x.phase === 'verify').forEach((x) => { x.stopped = true; box.save(x); });
      const unsent = box.of(sid).filter((x) => x.phase === 'queued' || x.phase === 'binding');
      if (unsent.length) giveBack(unsent, 'app.ws_tra_tin');
      if (!running(sid)) return;
      cx.link.send({ action: 'stop', session_id: sid });
      env.http('/stop', { json: { session_id: sid } });
      turns.stopped(sid);
    }
    /* The owner goes to another chat, a new one, another brain, or starts a call:
       a message held without a line must not run somewhere they no longer look. */
    function leaving(next) {
      if (next && next === room.cur.sid) return;
      room.setReturned(null);
      if (cx.link.ready()) return;
      const list = held().filter((x) => x.sid === room.cur.sid);
      if (list.length) giveBack(list, null);
    }
    // A chat is on screen now: show its unconfirmed messages, hand back the parked ones.
    function opened(sid) {
      const chat = room.cur;
      const back = [];
      box.of(sid).forEach((item) => {
        if (item.phase === 'parked') { back.push(item); return; }
        if (chat.convo.some((r) => r.cid === item.id)) return;
        // Kept by a version that did not mark the record.
        const twin = chat.convo.find((r) => r.role === 'user' && r.mid == null && !r.cid && r.text === item.msg);
        if (twin) { twin.cid = item.id; return; }
        const rec = { role: 'user', text: item.msg, atts: item.atts, ts: item.at, cid: item.id, brain: item.payload.brain };
        if (item.kind === 'steer') rec.steer = { state: 'sent', at: item.sentAt };
        room.add(chat, rec);
      });
      if (back.length) giveBack(back, 'app.ws_tra_tin');
    }
    function turnOver(sid) {
      // Extra messages the server still holds become a turn of their own first.
      const chat = room.get(sid);
      if (chat && chat.convo.some((r) => r.steer && r.steer.state === 'after' && !r.cid)) expected.set(sid, env.now() + N.AFTER);
      else expected.delete(sid);
      pump(sid);
    }
    /* A turn that began after an extra message left, and is over now: that message waits
       for nothing any more, even when its own news got lost. When it was typed says
       nothing: words kept while offline are older than the turn they were sent into. */
    function overtaken(sid, turn) {
      const chat = room.get(sid);
      (chat ? chat.convo.slice() : []).forEach((r) => {
        if (r.steer && r.steer.state === 'after' && !r.cid && (r.steer.at || r.born || r.ts) < turn.at) setSteer(r, turn.own ? 'dropped' : 'turn');
      });
    }

    return {
      post, stop, pump, up, down, settle, ack, steerAck, steerNews, leaving, opened, turnOver, overtaken, holdLine,
      owns: (id) => Boolean(box.find(id)),
      has: (sid) => box.of(sid).length > 0,
      resending: (sid) => box.of(sid).some((x) => x.kind === 'chat' && x.phase === 'sent' && !x.stopped
        && x.tries < N.TRIES && env.now() - x.at < N.EXPIRE),
      holds: () => held().some((x) => x.sid === room.cur.sid),
      unsure: () => box.items.some((x) => x.phase === 'sent' && env.now() - x.sentAt > N.AWAY),
      boot() { box.loadAll(); },
      forget() { box.items.forEach((x) => { x.phase = 'done'; env.cancel(x.timer); }); box.forgetAll(); },
    };
  }

  return { createSender };
});
