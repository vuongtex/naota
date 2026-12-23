/* A turn of answering, for every chat at once: takes the server's frames, writes
   the answer, closes the turn. The chat on screen is drawn, the others only kept. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-blocks.js') : root.NaotaChatBlocks, node ? require('./chat-records.js') : root.NaotaChatRecords);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatTurns = api;
})(typeof window !== 'undefined' ? window : globalThis, function (blocks, records) {
  'use strict';

  // Only these mean that a turn is alive. Anything else may reach a finished chat.
  const TURN = new Set(['status', 'tool_call', 'tool_result', 'stream', 'response', 'error']);
  const THINKING = { key: 'app.act_thinking', icon: 'brain' };
  const pace = (N, tail) => Math.min(N.DRAW_MAX, N.DRAW + tail / 60);

  function createTurns(cx) {
    const { env, view } = cx;
    const { N, host, win } = env;
    const live = new Map();
    // Chats stopped by the owner whose "turn is over" has not come yet: {conn, at}.
    const owed = new Map();
    const refused = new Set(); // chats whose next `error` is the reason of a refusal
    const running = win.NaotaRunning instanceof Set ? win.NaotaRunning : new Set();
    win.NaotaRunning = running;

    const isOpen = (turn) => cx.room.isOpen(turn.sid);
    const mascot = (turn, mood) => { if (isOpen(turn)) host('misc.mascot', mood); };
    function tell(sid) {
      const side = win.NaotaChatSide;
      if (side && typeof side.refresh === 'function') { try { side.refresh(); } catch (e) { env.report('side', e); } }
      env.emit('naota:chat-turn', { sid });
    }

    // ---- open and close -------------------------------------------------------
    function begin(sid, o) {
      let turn = live.get(sid);
      if (turn) return turn;
      turn = {
        sid, at: env.now(), ver: env.now(), text: '', steps: undefined, stepCount: 0, label: { key: THINKING.key }, rec: null,
        errors: [], heard: false, answered: false, failed: false, muted: false, spoke: false, own: false, sync: false, frozen: 0, fixed: 0,
        ...o,
      };
      live.set(sid, turn);
      running.add(sid);
      if (isOpen(turn)) {
        cx.room.setReturned(null);
        host('voice.turnStarted', sid);
        cx.room.paint({ fresh: true, own: turn.own });
        cx.box.sync();
      }
      mascot(turn, 'nghe');
      tell(sid);
      return turn;
    }

    /* why: done, stopped, lost (the server no longer has it), cancel (never happened) */
    function finish(sid, why, calm) {
      const turn = live.get(sid);
      if (!turn) return;
      env.cancel(turn.drawTimer);
      if (turn.act) turn.act.stop();
      env.cancel(turn.quietTimer);
      const keepText = why === 'done' || why === 'stopped';
      if (keepText && turn.text.trim() && !turn.rec) commit(turn, turn.text, { loose: true, speak: why === 'done', cut: why === 'stopped' });
      else if (keepText && !turn.rec && turn.errors.length && turn.stepCount) turn.errors[0].buoc = turn.steps;
      live.delete(sid);
      running.delete(sid);
      if (why === 'done' && !turn.adopted) cx.sender.overtaken(sid, turn);
      if (isOpen(turn)) { cx.room.paint(); cx.room.save(); cx.box.sync(); }
      if (why === 'cancel') { tell(sid); return; }
      host('goal.turnDone', sid, why);
      host('team.turnDone', sid);
      host('resume.turnDone', sid);
      host('reactions.turnDone', sid);
      if (isOpen(turn)) host('voice.turnDone', sid, why);
      afterTurn(sid, calm);
      tell(sid);
      if (why !== 'done') return;
      if (turn.sync || !isOpen(turn)) cx.history.catchUp(sid);
      if (isOpen(turn)) cx.box.suggest();
    }
    function afterTurn(sid, calm) {
      if (!calm) env.emit('naota:sessions-changed', { reason: '' });
      ['refreshBell', 'refreshJobs', 'refreshUsage', 'refreshLimits', 'forgetPages'].forEach((job) => host(`misc.${job}`, sid));
      host('commands.forget');
    }

    function stopped(sid) {
      if (!live.has(sid)) return;
      owed.set(sid, { conn: cx.link.conn(), at: env.now() });
      finish(sid, 'stopped');
    }

    // ---- drawing the live parts -----------------------------------------------
    function newBubble(turn) {
      const el = view.draw({ role: 'naota', text: '', atts: [], ts: env.now(), brain: brainOf(turn.sid), flow: true });
      turn.frozen = 0;
      turn.fixed = 0;
      return el;
    }
    const brainOf = (sid) => { const c = cx.room.get(sid); return (c && c.brain) || host('brain.current') || ''; };

    // Called by paint(): make sure the live parts exist for what the turn holds.
    function dress(turn) {
      if (!turn.act) {
        turn.act = view.activityLine();
        turn.act.label(turn.label);
        turn.act.run(turn.at);
      }
      if (!turn.rec && turn.stepCount && !turn.stepsEl) turn.stepsEl = view.drawSteps(turn.steps, true);
      if (!turn.rec && turn.text && !turn.bubble) {
        turn.bubble = newBubble(turn);
        // Built again: what has come so far shows at once, whoever draws the next words.
        if (!turn.asking) { turn.voiceDraws = false; write(turn); }
      }
    }
    function undress(turn) {
      env.cancel(turn.drawTimer);
      if (turn.act) turn.act.stop();
      turn.drawTimer = null;
      turn.act = null;
      turn.stepsEl = null;
      turn.bubble = null;
    }
    function label(turn, l) {
      turn.label = l;
      if (isOpen(turn)) cx.room.setReturned(null);
      if (turn.act) turn.act.label(l);
    }

    // Draw what is new. What is finished stays the same nodes.
    function write(turn) {
      turn.drawTimer = null;
      if (!turn.bubble || turn.rec) return;
      turn.drawnAt = env.now();
      turn.bubble.setAttribute('data-md', turn.text);
      if (turn.voiceDraws) { turn.frozen = 0; turn.fixed = 0; return; } // these nodes are not ours
      const el = turn.bubble.querySelector('.bubble');
      const text = blocks.visible(turn.text);
      const rec = { brain: brainOf(turn.sid), ver: turn.ver };
      const cutAt = Number(host('md.safeCut', text, turn.frozen)) || 0;
      if (cutAt > turn.frozen && cutAt <= text.length) {
        const done = view.html(text.slice(turn.frozen, cutAt), rec);
        if (typeof done === 'string') {
          view.patch(el, done, turn.fixed);
          turn.fixed = el.childNodes.length;
          turn.frozen = cutAt;
        }
      }
      const tail = view.html(text.slice(turn.frozen), rec);
      if (typeof tail === 'string') view.patch(el, tail, turn.fixed); else el.textContent = text;
    }
    function writeSoon(turn) {
      if (turn.drawTimer || !turn.bubble) return;
      const wait = pace(N, turn.text.length - turn.frozen) - (env.now() - (turn.drawnAt || 0));
      turn.drawTimer = env.later(() => {
        if (!turn.bubble || !isOpen(turn)) { turn.drawTimer = null; return; }
        view.steady(() => write(turn));
        host('scroll.arrived');
      }, Math.max(0, wait));
    }

    // ---- the answer -------------------------------------------------------------
    /* Turn text into the record of this turn: a new one, or the same one again when
       the server sends a corrected version. */
    function commit(turn, raw, o) {
      const { sid } = turn;
      env.cancel(turn.drawTimer);
      turn.drawTimer = null;
      const a = records.splitAnswer(env, raw);
      if (!turn.ended && !o.keep && !o.cut) { turn.ended = true; host('goal.roundEnded', sid, a.end, Boolean(a.ask)); }
      const chat = cx.room.get(sid);
      const rec = turn.rec || { role: 'naota', atts: [], ts: env.now(), brain: brainOf(sid), ver: turn.ver, born: env.now() };
      rec.text = a.text;
      rec.ask = a.ask || undefined;
      if (o.loose) rec.loose = true; else delete rec.loose;
      if (o.keep) rec.keep = true;
      if (o.cost) rec.cost = o.cost;
      if (turn.stepCount) rec.buoc = turn.steps;
      const first = !turn.rec;
      turn.rec = rec;
      if (first && chat) {
        const twin = chat.convo.find((r) => r.role === 'naota' && r.mid != null && r.born >= turn.at && r.text.trim() === rec.text.trim());
        if (twin) { twin.buoc = rec.buoc; twin.cost = rec.cost; twin.ver = rec.ver; twin.stale = true; turn.rec = twin; turn.bubble = null; }
      }
      if (!isOpen(turn)) {
        if (chat && chat.loaded && first && turn.rec === rec) cx.room.add(chat, rec);
        return turn.rec;
      }
      let el = turn.bubble || rec.el;
      if (!el) { // nothing was written before: the voice part still needs a bubble on the page
        if (first && turn.rec === rec) turn.bubble = newBubble(turn);
        cx.room.paint({ fresh: true });
        el = turn.bubble || turn.rec.el;
      }
      const speak = Boolean(o.speak) && !turn.spoke && !turn.muted && !o.keep;
      if (speak) turn.spoke = true;
      const voiceDraws = host('voice.final', { sid, text: blocks.visible(a.text), speak, replace: !first, hasAsk: Boolean(a.ask), el, asked: turn.voice }) === true;
      if (turn.rec === rec) {
        rec.el = el;
        if (rec.ts) el.setAttribute('data-ts', String(rec.ts / 1000));
        view.steady(() => view.fillNaota(el, rec, { live: true, voiceDraws }));
        view.attach(el, rec);
        cx.actions.redrawn(el);
      }
      if (turn.stepCount) { turn.rec.stepsEl = view.drawSteps(turn.steps, false, turn.stepsEl); turn.stepsEl = null; }
      turn.bubble = null;
      if (first && turn.rec === rec) cx.room.add(chat, rec); else { cx.room.paint({ fresh: true }); cx.room.save(); }
      if (first) host('reactions.bubbleDone', turn.rec.el, turn.rec);
      return turn.rec;
    }

    // The part of the answer above an extra message is finished once that message was read.
    function split(turn) {
      if (turn.rec) {
        turn.rec = null;
        turn.text = '';
        turn.steps = undefined;
        turn.stepCount = 0;
        turn.ended = false;
        turn.answered = false;
      }
    }

    // ---- frames of a turn -------------------------------------------------------
    const on = {
      status(turn, f) { if (f.content) label(turn, { text: String(f.content), icon: null }); },
      tool_call(turn, f) {
        takeStep(turn, f);
        const plan = f.plan ? host('steps.plan', turn.steps) : null;
        label(turn, { text: plan || host('steps.current', turn.steps) || String(f.content || f.tool || ''), icon: null });
        if (isOpen(turn)) host('voice.tool', turn.sid, f.tool);
      },
      tool_result(turn, f) { takeStep(turn, f); label(turn, { key: 'app.act_analyzing', icon: 'check' }); },
      thinking(turn, f) {
        takeStep(turn, f);
        const now = turn.text ? null : host('steps.current', turn.steps);
        if (!turn.text) label(turn, now ? { text: String(now), icon: 'brain' } : THINKING);
      },
      stream(turn, f) {
        if (typeof f.content !== 'string' || !f.content) return;
        if (turn.rec) split(turn);
        const first = !turn.text;
        turn.text += f.content;
        turn.failed = false;
        if (first) { label(turn, { key: 'app.act_writing', icon: 'pen-line' }); mascot(turn, 'viet'); }
        if (!isOpen(turn)) return;
        const made = first || !turn.bubble;
        turn.asking = true; // the voice part decides first who shows the words
        if (made) cx.room.paint({ fresh: true });
        turn.asking = false;
        const aloud = f.tts !== false && !turn.muted && !turn.spoke;
        turn.voiceDraws = host('voice.stream', { sid: turn.sid, text: turn.text, delta: f.content, speak: aloud, el: turn.bubble, asked: turn.voice }) === true;
        turn.bubble.setAttribute('data-md', turn.text);
        if (made) view.steady(() => write(turn)); else writeSoon(turn);
      },
      response(turn, f) { answer(turn, f); },
      error(turn, f) {
        const text = String(f.content || '');
        turn.failed = true;
        const chat = cx.room.get(turn.sid) || shell(turn.sid);
        const rec = { role: 'naota', text, atts: [], ts: env.now(), brain: brainOf(turn.sid), error: true, limit: f.limit ? true : undefined };
        turn.errors.push(rec);
        cx.room.add(chat, rec);
        host('goal.failed', turn.sid, f);
        host('resume.frame', f, { sid: turn.sid, el: rec.el || null });
        if (isOpen(turn)) host('voice.turnFailed', turn.sid, text);
      },
    };

    function takeStep(turn, f) {
      const next = host('steps.take', turn.steps, f);
      if (next !== undefined) turn.steps = next;
      turn.stepCount = turn.steps && host('steps.worth', turn.steps) !== false ? Number(host('steps.count', turn.steps)) || 0 : 0;
      if (turn.rec) turn.rec.buoc = turn.steps;
      if (turn.stepCount && isOpen(turn)) {
        const holder = turn.rec || turn;
        const was = holder.stepsEl;
        view.steady(() => { holder.stepsEl = view.drawSteps(turn.steps, true, was); });
        if (holder.stepsEl !== was) cx.room.paint();
        host('scroll.arrived');
      }
      tell(turn.sid);
    }

    function answer(turn, f) {
      const content = typeof f.content === 'string' ? f.content : '';
      const chat = cx.room.get(turn.sid);
      if (!content.trim() && f.replace) {
        if (turn.rec && chat) cx.room.remove(chat, turn.rec);
        turn.rec = null;
        turn.bubble = null;
        turn.text = '';
        turn.answered = true;
        turn.emptied = true;
        if (isOpen(turn)) cx.room.paint();
        return;
      }
      let raw = content;
      let keep = false;
      if (!raw.trim()) {
        turn.answered = true;
        if (turn.rec || turn.emptied) return;
        raw = turn.text;
        if (!raw.trim()) {
          if (turn.failed) return;
          raw = env.t('app.no_content');
          keep = true;
        }
      }
      if (f.background) raw += blocks.jobBlock(f.background);
      const first = !turn.rec && !keep;
      const cost = f.engine || f.model ? f : null;
      commit(turn, raw, { speak: f.tts !== false, cost, keep });
      turn.answered = true;
      turn.failed = false;
      if (!first) return;
      mascot(turn, 'xong');
      host('misc.learn', turn.sid);
      host('misc.limitRing', f);
      if (turn.stepCount >= 3) host('misc.inviteStar');
    }

    // A corrected answer may come after its turn was closed: it must not open a new one.
    function lateReplace(sid, f) {
      const chat = cx.room.get(sid);
      const rec = chat && chat.convo.filter((r) => r.role === 'naota' && !r.error && !r.keep).pop();
      if (!rec) return;
      if (!String(f.content || '').trim()) { cx.room.remove(chat, rec); return; }
      const a = records.splitAnswer(env, f.content);
      rec.text = a.text;
      rec.ask = a.ask || undefined;
      rec.stale = true;
      if (chat === cx.room.cur) { cx.room.paint(); cx.room.save(); }
    }

    const shell = (sid) => { const c = cx.room.newChat(sid); cx.room.put(c); return c; };

    /* A frame of a turn. Returns true when it was one. */
    function take(f) {
      const { type, session_id: sid } = f;
      if (!TURN.has(type) && type !== 'thinking') return false;
      if (typeof sid !== 'string' || !sid) return true;
      if (type === 'error' && refused.delete(sid)) {
        const chat = cx.room.get(sid);
        if (chat) cx.room.add(chat, { role: 'naota', text: String(f.content || ''), atts: [], ts: env.now(), error: true, keep: true });
        host('resume.frame', f, { sid, el: null });
        return true;
      }
      let turn = live.get(sid);
      const debt = owed.get(sid);
      // Words of a stopped turn still on the wire: not the answer to the new question.
      if (debt && debt.conn === cx.link.conn() && env.now() - debt.at < N.QUIET && !(turn && turn.acked)) return true;
      if (!turn) {
        if (type === 'thinking') return true;
        if (type === 'response' && f.replace) { lateReplace(sid, f); return true; }
        // Somebody else started this one (other tab, a job): its question is on the server.
        turn = begin(sid, { sync: true });
        cx.history.catchUp(sid);
      }
      turn.heard = true;
      env.cancel(turn.quietTimer);
      on[type](turn, f);
      return true;
    }

    function done(sid) {
      const turn = live.get(sid);
      const debt = owed.get(sid);
      owed.delete(sid);
      if (turn && debt && debt.conn === cx.link.conn() && !turn.answered) {
        // Most likely the stopped turn's goodbye. If this one then stays silent, ask the
        // server by opening a new line: hello says what is really running.
        turn.quietTimer = env.later(() => { if (live.get(sid) === turn) cx.link.suspect(); }, N.QUIET);
        return;
      }
      if (turn) finish(sid, 'done'); else afterTurn(sid);
    }

    function reroute(f) {
      const turn = live.get(f.session_id) || begin(f.session_id, { sync: true });
      const chat = cx.room.get(turn.sid);
      if (chat) {
        turn.errors.forEach((r) => cx.room.remove(chat, r));
        if (turn.rec) cx.room.remove(chat, turn.rec);
      }
      env.cancel(turn.drawTimer);
      Object.assign(turn, { errors: [], failed: false, rec: null, text: '', steps: undefined, stepCount: 0, stepsEl: null, bubble: null, drawTimer: null, spoke: false, label: f.content ? { text: String(f.content) } : { key: THINKING.key } });
      if (turn.act) turn.act.label(turn.label);
      if (chat) cx.room.note({ text: String(f.content || ''), stay: true }, turn.sid);
    }

    // The server's word on a running turn replaces what the page had written.
    function adopt(sid, text) {
      const turn = begin(sid, { sync: !live.has(sid), adopted: true });
      turn.acked = true;
      if (turn.rec) return turn;
      turn.text = String(text || '');
      turn.bubble = null;
      if (turn.text) label(turn, { key: 'app.act_writing', icon: 'pen-line' });
      if (isOpen(turn)) cx.room.paint({ fresh: true });
      return turn;
    }

    return {
      live, owed, running, take, done, begin, finish, stopped, reroute, adopt, dress, undress, split,
      refuse(sid, busy) {
        refused.add(sid);
        if (busy) owed.set(sid, { conn: cx.link.conn(), at: -Infinity }); // its goodbye may follow
      },
      isRunning: (sid) => live.has(sid),
      newLine() { owed.clear(); refused.clear(); live.forEach((turn) => { turn.heard = false; }); },
      snapshot(sid) {
        const turn = live.get(sid);
        return turn ? { sid, running: true, steps: turn.stepCount, buoc: turn.steps } : null;
      },
    };
  }

  return { createTurns, pace };
});
