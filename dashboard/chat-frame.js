/* Puts the chat frame together: one start(), the frames that are not about a turn,
   coming back to the app, and every name other files call. */
(function (root, make) {
  const node = typeof require === 'function';
  const need = (file, name) => (node ? require(file) : root[name]);
  const api = make({
    base: need('./chat-base.js', 'NaotaChatBase'), blocks: need('./chat-blocks.js', 'NaotaChatBlocks'), link: need('./chat-link.js', 'NaotaChatLink'),
    view: need('./chat-view.js', 'NaotaChatView'), room: need('./chat-room.js', 'NaotaChatRoom'), turns: need('./chat-turns.js', 'NaotaChatTurns'),
    sender: need('./chat-sender.js', 'NaotaChatSender'), intake: need('./chat-intake.js', 'NaotaChatIntake'), history: need('./chat-history.js', 'NaotaChatHistory'),
    actions: need('./chat-actions.js', 'NaotaChatActions'), composer: need('./chat-composer.js', 'NaotaChatComposer'), tray: need('./attach-tray.js', 'NaotaAttachTray'),
    menu: node ? require('./composer-menu.js').createMenu : () => root.NaotaComposerMenu,
    folder: node ? require('./pinned-folder.js').createFolder : () => root.NaotaPinnedFolder,
    picker: node ? require('./folder-picker.js').createPicker : () => root.NaotaFolderPicker,
  });
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatFrame = api;
})(typeof window !== 'undefined' ? window : globalThis, function (parts) {
  'use strict';

  const { base, blocks } = parts;
  let running = null;

  // The same tab keeps its name over a reload, so it knows its own messages again.
  function tabName(win) {
    try {
      const s = win.sessionStorage;
      const name = s.getItem('naota.tab') || base.newId();
      s.setItem('naota.tab', name);
      return name;
    } catch (e) { return base.newId(); }
  }

  function build(win, hosts) {
    const env = base.createEnv(win, hosts);
    const { N, doc, host } = env;
    const cx = { env, blocks, tab: tabName(win) };
    let late = false;
    let expired = false;
    let greeted = false;
    let hiddenAt = null;
    let voiceTurn = 0;
    let picked = '';

    cx.view = parts.view.createView(env);
    cx.link = parts.link.createLink(env, {
      frame,
      up() { late = false; expired = false; cx.lineNote(); },
      down() { cx.sender.down(); },
      late() { late = true; cx.lineNote(); host('voice.net', false); },
      loggedOut(was) { expired = was; cx.lineNote(); host('misc.openLogin', was); },
    });
    cx.room = parts.room.createRoom(cx);
    cx.turns = parts.turns.createTurns(cx);
    cx.sender = parts.sender.createSender(cx);
    cx.intake = parts.intake.createIntake(cx);
    cx.history = parts.history.createHistory(cx);
    cx.box = parts.composer.createBox(cx);
    cx.tray = parts.tray.createTray(cx);
    cx.actions = parts.actions.createActions(cx);
    cx.menu = parts.menu();
    cx.folder = parts.folder();
    cx.picker = parts.picker();
    const { room, turns, sender, intake, history, box, tray, link } = cx;

    cx.lineNote = () => {
      let key = null;
      if (link.ready()) key = null;
      else if (link.signedOut()) key = expired ? 'app.ws_login_lost' : null;
      else if (sender.holds()) key = 'app.ws_giu_tin';
      else if (late) key = 'app.ws_mat_ket_noi';
      room.setLine(key);
    };
    cx.openFile = () => { const p = tray.pinned.get(); return p ? p.abs : ''; };
    cx.claimFolder = (sid) => cx.folder.claimPending(sid);
    cx.unclaimFolder = (sid) => cx.folder.unclaim(sid);
    cx.nextVoiceTurn = () => { voiceTurn += 1; return String(voiceTurn); };
    cx.screen = ({ voice }) => {
      const out = { page: host('page.current'), selection: picked, interruptedAt: host('voice.interrupted'), voice };
      picked = '';
      return out;
    };
    cx.leaving = (next) => { if (next && next === room.cur.sid) return; intake.leaving(); sender.leaving(next); };
    cx.stop = () => { intake.dropWaiting(); sender.stop(); box.sync(); };

    // ---- hello: match the page with what the server really has ------------------------
    function hello(f) {
      const first = !greeted;
      greeted = true;
      const stopped = Array.from(turns.owed).filter(([, d]) => d.at > 0).map(([sid]) => sid);
      turns.newLine();
      const now = new Map();
      (Array.isArray(f.running) ? f.running : []).forEach((r) => { if (r && r.session_id) now.set(r.session_id, r.text || ''); });
      stopped.forEach((sid) => {
        if (!now.has(sid) || turns.isRunning(sid)) return;
        now.delete(sid); // our stop never reached it
        turns.owed.set(sid, { conn: link.conn(), at: env.now() });
        link.send({ action: 'stop', session_id: sid });
      });
      now.forEach((text, sid) => turns.adopt(sid, text));
      const cur = room.cur.sid;
      const read = new Set(cur ? [cur] : []);
      Array.from(turns.live.keys()).forEach((sid) => {
        if (now.has(sid) || sender.resending(sid)) return;
        turns.finish(sid, 'lost', true); // told once for all below
        read.add(sid);
      });
      sender.up();
      if (!first) {
        host('reactions.resync', cur);
        env.emit('naota:team-event', { type: 'team_resync' });
        env.emit('naota:conversations-changed', { ids: [], all: true });
        host('voice.net', true);
      }
      read.forEach((sid) => { if (sid === cur) history.compare(sid, 0); else history.catchUp(sid); });
      host('resume.hello', f.resumes);
      host('voice.capabilities', f.capabilities);
      env.emit('naota:sessions-changed', { reason: '' });
      box.sync();
    }

    // ---- frames that are not part of a turn ----------------------------------------------
    const sayTo = (sid) => host('misc.refreshBell', sid);
    function push(f) {
      const sid = f.session_id;
      const content = String(f.content || '');
      const rang = host('voice.reminder', f) === true;
      const chat = room.get(sid);
      env.emit('naota:sessions-changed', { reason: '' });
      sayTo(sid);
      host('misc.refreshJobs', sid);
      history.dirty(sid);
      if (!chat || !chat.loaded || !content) return;
      if (f.message_id != null && chat.convo.some((r) => r.mid === f.message_id)) return;
      const rec = { role: 'naota', text: content, atts: [], ts: env.now(), brain: chat.brain };
      if (f.message_id != null) Object.assign(rec, { mid: f.message_id, sha: f.content_sha });
      room.add(chat, rec);
      if (chat !== room.cur || rang) return;
      const audio = /"kind"\s*:\s*"reminder"/.test(content) && rec.el && rec.el.querySelector('audio.nt-audio');
      if (audio) {
        // Blocked by the browser: its play button is still there.
        try { const p = audio.play(); if (p && p.catch) p.catch(() => {}); } catch (e) { /* same */ }
        return;
      }
      const words = blocks.visible(content).trim();
      if (words) host('voice.background', { sid, text: words, el: rec.el });
    }
    function userText(f) {
      const chat = room.get(f.session_id);
      const turn = turns.live.get(f.session_id);
      if (!chat) return;
      const rec = chat.convo.filter((r) => r.role === 'user' && !r.goalRound && !r.draft).pop();
      if (!rec || rec.text !== f.raw) return;
      if (f.voice_turn_id && !(turn && String(turn.voiceTurn) === String(f.voice_turn_id))) return;
      if (f.bo_qua) {
        room.remove(chat, rec);
        if (chat === room.cur) room.note({ key: 'app.tap_am_bo_qua', icon: 'volume-2' });
        return;
      }
      if (typeof f.text !== 'string' || !f.text) return;
      Object.assign(rec, { text: f.text, stale: true });
      if (chat === room.cur) { room.paint(); room.save(); }
    }
    function saved(f) {
      const sid = f.session_id;
      const chat = room.get(sid);
      const turn = turns.live.get(sid);
      const rec = (turn && turn.rec) || (chat && chat.convo.filter((r) => r.role === 'naota' && !r.keep && !r.error).pop());
      if (rec && rec.mid == null && f.message_id != null) Object.assign(rec, { mid: f.message_id, sha: f.content_sha });
      host('reactions.saved', f, turn ? (turn.rec && turn.rec.el) || turn.bubble : (rec && rec.el) || null);
      env.emit('naota:chat-activity', f);
      if (chat === room.cur) room.save(); else if (chat) history.catchUp(sid);
    }
    // The owner's question a trainer's reaction belongs to.
    function askedRecord(f) {
      const chat = room.get(f.session_id);
      if (!chat) return null;
      const users = (list) => list.filter((r) => r.role === 'user' && !r.goalRound && !r.draft);
      const byId = chat.convo.find((r) => r.role === 'user' && r.mid != null && r.mid === f.message_id);
      if (byId) return byId;
      if (f.answer_id != null && f.answer_id !== '') {
        const at = chat.convo.findIndex((r) => r.role === 'naota' && r.mid === f.answer_id);
        return at < 0 ? null : users(chat.convo.slice(0, at)).pop() || null;
      }
      const last = users(chat.convo).pop();
      return last && last.mid == null ? last : null;
    }
    const pass = (name) => (f) => env.emit(name, f);
    const others = {
      hello,
      chat_ack: (f) => sender.ack(f),
      steer_ack: (f) => sender.steerAck(f),
      steer_read: (f) => sender.steerNews(f),
      steer_turn: (f) => sender.steerNews(f),
      steer_dropped: (f) => sender.steerNews(f),
      turn_done(f) {
        turns.done(f.session_id);
        if (turns.isRunning(f.session_id)) return;
        intake.turnOver(f.session_id);
        sender.turnOver(f.session_id);
        box.sync();
      },
      reroute: (f) => { if (f.session_id) turns.reroute(f); },
      route(f) {
        const words = host('bind.route', f);
        if (words && f.session_id) room.note({ text: String(words), stay: true }, f.session_id);
      },
      resume: (f) => host('resume.frame', f, { sid: f.session_id }),
      user_text: userText,
      system(f) {
        const chat = room.get(f.session_id);
        if (chat && f.content) room.add(chat, { role: 'naota', text: String(f.content), atts: [], ts: env.now(), brain: chat.brain, keep: true });
      },
      brain_follow: (f) => { if (room.isOpen(f.session_id)) history.brainLabel(f); },
      external_message(f) {
        const chat = room.get(f.session_id);
        env.emit('naota:sessions-changed', { reason: '' });
        if (!chat || !chat.loaded) return;
        const p = blocks.parse(f.content);
        room.add(chat, { role: 'user', text: p.words, via: p.via || undefined, atts: p.files.map(({ name, kind, url }) => ({ name, kind, url })), ts: env.now() });
      },
      push,
      wf_event: (f) => host('team.workflowEvent', f),
      turn_saved: saved,
      chat_reaction: (f) => {
        const turn = turns.live.get(f.session_id);
        host('reactions.owner', f, turn ? (turn.rec && turn.rec.el) || turn.bubble : null);
        if (!room.isOpen(f.session_id)) history.dirty(f.session_id);
      },
      chat_agent_reaction(f) {
        host('reactions.agent', f, () => askedRecord(f));
        if (!room.isOpen(f.session_id) && room.get(f.session_id)) history.catchUp(f.session_id);
      },
      chat_unread: pass('naota:chat-activity'),
      session_read: pass('naota:session-read'),
      agent_read: pass('naota:agent-read'),
      inbox(f) {
        if (f.session_id && room.isOpen(f.session_id)) host('misc.chatRead', f.session_id);
        host('misc.bell', f);
        if (!f.cleared) host('misc.inviteStar');
      },
      conversations_changed: pass('naota:conversations-changed'),
      resonance_agents: pass('naota:resonance-agents-changed'),
      ui_action: (f) => host('misc.uiAction', f),
    };
    ['team_message', 'team_state', 'team_replies', 'team_typing', 'team_read'].forEach((type) => { others[type] = pass('naota:team-event'); });
    ['voice_receipt', 'voice_commit_error', 'voice_busy', 'voice_answer_unavailable'].forEach((type) => { others[type] = (f) => host('voice.frame', f); });

    function frame(f) {
      if (f.utterance_id && host('voice.skip', f) === true) return;
      if (turns.take(f)) return;
      if (Object.prototype.hasOwnProperty.call(others, f.type)) others[f.type](f);
    }

    // ---- coming back to the app ----------------------------------------------------------------
    function back(away) {
      const far = away >= N.AWAY;
      if (sender.unsure() || link.doubted() || (far && (!link.ready() || turns.live.size))) { link.renew('resume'); return; }
      link.check();
      if (far && room.cur.sid) history.compare(room.cur.sid, 0);
    }

    // ---- the page called Chat ---------------------------------------------------------------------
    const nav = () => { try { return win.Alpine && win.Alpine.store && win.Alpine.store('nav'); } catch (e) { return null; } };
    function goTo(code) {
      const n = nav();
      if (!n || typeof n.go !== 'function') return false;
      if (n.active !== code) n.go(code);
      return true;
    }
    function showSide() {
      if (!goTo('chat')) return false;
      if (!env.media(base.NARROW)) return true;
      const pull = (tries) => {
        const page = doc.getElementById('chatPage');
        if (page) page.classList.add('side-open'); else if (tries) env.later(() => pull(tries - 1), 50);
      };
      env.later(() => pull(20), 0); // the page is built after the switch
      return true;
    }
    const stage = {
      expand: () => goTo('chat'),
      goHome: () => goTo('home'),
      toggle: () => { const n = nav(); return goTo(n && n.active === 'chat' ? 'home' : 'chat'); },
      showSide, isOpen: () => false, collapse() {},
    };

    // ---- forget everything (the owner signs out) ---------------------------------------------------
    async function forget() {
      sender.forget();
      intake.forget();
      room.swap(room.newChat(null));
      tray.forget();
      box.forget();
      await history.forget();
    }

    const send = (text, opts) => intake.send(text, opts);
    const voiceDoor = {
      send: (text, { mic, ...extra } = {}) => intake.send(text, { voiceInput: Boolean(mic), extra: Object.keys(extra).length ? extra : undefined }),
      stop: () => cx.stop(),
      callStarts: () => cx.leaving(null),
      dropQueue: () => { intake.dropSpoken(); box.sync(); },
      quiet: () => { intake.flushSpoken(); box.sync(); },
      addUser: (text, more) => room.add(room.cur, { role: 'user', text, atts: [], ts: env.now(), ...more }, { own: true }).el,
      addNaota: (text, more) => room.add(room.cur, { role: 'naota', text, atts: [], ts: env.now(), brain: room.cur.brain, ...more }).el,
      addError: (text) => room.add(room.cur, { role: 'naota', text, atts: [], ts: env.now(), error: true }).el,
      /* A bubble whose words the voice part fills in; done(text, frozen) turns it into a
         message. frozen: reading was cut short, the words on screen stay as they are. */
      addStream() {
        const chat = room.cur;
        const rec = room.add(chat, { role: 'naota', text: '', atts: [], ts: env.now(), brain: room.cur.brain, keep: true, flow: true });
        return {
          get el() { return rec.el; },
          done(text, frozen) {
            Object.assign(rec, { text, keep: false, flow: false });
            const here = chat.convo.includes(rec);
            if (!String(text || '').trim()) { room.remove(chat, rec); return; } // nothing was said
            if (!here) { // the owner had left this chat; the server may have told of it since
              if (!chat.convo.some((r) => r.role === 'naota' && r.mid != null && r.text.trim() === text.trim() && r.born >= rec.born)) room.add(chat, rec);
              return;
            }
            cx.view.steady(() => cx.view.fillNaota(rec.el, rec, { live: true, voiceDraws: Boolean(frozen) }));
            cx.view.attach(rec.el, rec);
            cx.actions.redrawn(rec.el);
            host('scroll.arrived');
            room.save();
          },
        };
      },
      append(el) { const at = cx.view.area(); if (at) { const end = host('scroll.button'); at.insertBefore(el, end && end.parentNode === at ? end : null); host('scroll.arrived'); } },
      setChat(sid) { if (!room.cur.sid) { Object.assign(room.cur, { sid, loaded: true, brain: host('brain.current') || '' }); room.put(room.cur); room.save(); } },
      flash: (text) => room.flash(text), insertText: (text) => box.insert(text), sync: () => box.sync(),
      running: () => turns.isRunning(room.cur.sid), sid: () => room.cur.sid, linkUp: () => link.ready(),
      context: () => blocks.screenBlock({ page: host('page.current'), selection: picked }),
      files: () => blocks.filesBlock(tray.files()),
    };

    function names() {
      const put = (name, value) => { win[name] = value; };
      put('NaotaSend', send);
      put('NaotaChatApi', {
        note: (md) => { room.add(room.cur, { role: 'naota', text: String(md), atts: [], ts: 0, keep: true, command: true }); },
        sid: () => room.cur.sid, brain: () => host('brain.current') || '', send,
        lastUserText: () => { const r = room.lastUser(); return r ? r.text : ''; },
        dangChay: (sid) => turns.isRunning(sid || room.cur.sid), sach: blocks.strip,
      });
      put('NaotaWsOpen', () => link.isOpen());
      put('NaotaWsSend', (f) => link.send(f));
      put('NaotaChuNguoiGo', blocks.strip);
      put('NaotaSyncActiveUI', () => box.sync());
      put('NaotaNoteFlash', (text) => { room.flash(text); });
      put('NaotaUiContext', { build: (o) => blocks.screenBlock(o || {}), PREFIX: blocks.SCREEN_PREFIX });
      put('NaotaSessions', {
        open: history.open, new: () => history.fresh(), blank: history.blank, brain: () => host('brain.current') || '',
        current: () => room.cur.sid || null, prefetch: history.prefetch, prefetchMany: history.prefetchMany, older: history.older, hold: history.hold,
      });
      put('NaotaChatStage', stage);
      put('NaotaChatLive', { turn: (sid) => turns.snapshot(sid || room.cur.sid) });
      put('NaotaChatPinHost', {
        sid: () => room.cur.sid, hasOlder: () => Boolean(room.cur.older && room.cur.older.con), busy: history.olderIsBusy, loadOlder: history.older,
        mark(mid, on) { const rec = room.cur.convo.find((r) => r.mid === mid); if (rec) { cx.actions.mark(rec, Boolean(on)); room.save(); } },
      });
      put('NaotaAttach', { pick: tray.pick, upload: tray.upload, addBrainFile: tray.addBrainFile, note: tray.note });
      put('NaotaPin', tray.pinned);
      if (!win.NaotaComposerMenu) put('NaotaComposerMenu', cx.menu);
      if (!win.NaotaPinnedFolder) put('NaotaPinnedFolder', cx.folder);
      if (!win.NaotaFolderPicker) put('NaotaFolderPicker', cx.picker);
    }

    function start() {
      const area = cx.view.area();
      if (area) area._x_ignoreMutationObserver = true;
      names();
      sender.boot();
      history.boot();
      cx.picker.start(env);
      cx.menu.start(cx);
      tray.start();
      box.start();
      cx.actions.start();
      cx.folder.start(cx);
      if (room.cur.sid) sender.opened(room.cur.sid);
      sender.holdLine();
      box.sync();

      const click = (id, fn) => env.on(doc.getElementById(id), 'click', fn);
      click('resetBtn', () => { if (host('voice.inCall')) host('voice.hangUp'); history.fresh(); });
      click('troPhongNut', stage.expand);
      env.on(win, 'naota:i18n', () => { env.resay(); tray.draw(); box.sync(); });
      env.on(win, 'naota:unauthorized', () => link.checkAuth(true));
      env.on(doc, 'selectionchange', () => {
        const at = doc.activeElement;
        if (at && at.id === 'chatInput') return; // going to the box does not unselect
        const s = win.getSelection();
        const from = s && s.anchorNode && (s.anchorNode.closest ? s.anchorNode : s.anchorNode.parentElement);
        picked = s && !s.isCollapsed && !(from && from.closest && from.closest('.tin-nguoi2, #chatInput')) ? String(s) : '';
      });
      env.on(doc, 'visibilitychange', () => {
        if (doc.visibilityState === 'hidden') hiddenAt = env.now();
        else { const away = hiddenAt == null ? 0 : env.now() - hiddenAt; hiddenAt = null; back(away); }
      });
      env.on(win, 'pageshow', (e) => { if (e.persisted) { hiddenAt = null; back(Infinity); } });
      env.on(win, 'online', () => { if (!link.ready()) link.renew('resume'); });
      link.start();
    }

    return {
      cx, start, forget, voice: voiceDoor, hosts: env.hosts,
      brainChanged(value) { cx.folder.dropPending(); history.brainChanged(value); },
      brainsLoaded: () => history.brainLabel(),
      save: () => room.save(),
      lastAnswer: () => { const r = room.cur.convo.filter((x) => x.role === 'naota' && !x.command).pop(); return r ? r.el : null; },
    };
  }

  /* hosts: the handed-in parts, see cach-noi.md. A second call changes nothing. */
  function start(hosts, win) {
    if (running && !win) return running;
    const frame = build(win || window, hosts);
    if (!win) running = frame;
    const { start: go, ...face } = frame;
    if (!win) Object.assign(api, face);
    go();
    return frame;
  }

  const api = { start, build, setAiWords: blocks.setWords, knowFileOnly: blocks.knowFileOnly };
  return api;
});
