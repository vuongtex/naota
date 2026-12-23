/* From "the owner pressed send" to one message: waits for files, reads slash
   commands, joins the quote, and during a call lines up what is said. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatIntake = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks) {
  'use strict';

  function createIntake(cx) {
    const { env, room, turns } = cx;
    const { N, host } = env;
    let locked = false; // a command is being looked up, or the partner page is opening
    let waiting = []; // messages that wait for a file: {boxed, words, opts, sid}
    let spoken = []; // in a call: said or typed while the last turn still runs {words, typed}
    let draft = null; // the bubble that shows `spoken`
    let mic = null; // speech outside a call that first stops the old turn
    let lastButton = { at: -Infinity };

    const inCall = () => Boolean(host('voice.inCall'));
    const running = () => turns.isRunning(room.cur.sid);

    /* text empty: take the box.
       options: wfRun, prefix, goal; voiceInput, extra (from the voice part) */
    function send(text, options) {
      const opts = { given: options || {}, ...options }; // `given`: as the caller wrote it
      const given = String(text || '').trim();
      const boxed = !given || Boolean(opts.fromBox);
      if (locked || host('team.ready') === false) return false;
      const words = given || cx.box.value().trim();
      if (!words && !cx.tray.count()) return false;
      if (!boxed && !opts.plain && !opts.passed) {
        // A double click on an answer button is one answer.
        const last = lastButton;
        lastButton = { words, sid: room.cur.sid, at: env.now() };
        if (last.words === words && last.sid === room.cur.sid && env.now() - last.at < N.DOUBLE) return false;
      }
      if (cx.tray.failed()) { cx.tray.note(env.t('app.att_failed_send')); return false; }
      if (cx.tray.uploading()) { waitForFiles({ boxed, words, opts }); return true; }
      if (!opts.prefix && !opts.voiceInput && !opts.extra && !opts.plain) {
        if (!opts.known && host('commands.looksUnknown', words)) { learn(boxed, words, opts); return true; }
        const c = host('commands.parse', words);
        if (c && c.type && c.type !== 'text') return command(c, boxed, words, opts);
      }
      return deliver({ words, core: (opts.prefix || '') + words, opts }, boxed);
    }

    function deliver(spec, boxed) {
      const { opts } = spec;
      const call = inCall();
      const live = Boolean(host('voice.liveCall'));
      if (!opts.extra && opts.voiceInput && !call && running()) return afterStop(spec);
      if (!opts.extra && call && !live && running()) {
        if (boxed) cx.box.take(spec.words);
        spoken.push({ words: spec.words, typed: !opts.voiceInput });
        showSpoken();
        return true;
      }
      cx.room.setReturned(null);
      host('suggest.drop');
      if (boxed) cx.box.take(spec.words);
      joinSpoken(spec);
      // An extra message does not cut in: reading goes on, the buttons stay alive.
      if (call || opts.extra || !running()) cutIn();
      if (env.doc.body.classList.contains('brain-max') && env.media(base.NARROW)) {
        const b = env.doc.getElementById('brainMaxBtn');
        if (b) b.click();
      }
      const quote = cx.tray.quote();
      if (quote && !spec.skill && !opts.goal && !opts.plain) {
        const whole = host('msg.joinQuote', quote, spec.words);
        if (typeof whole === 'string') {
          Object.assign(spec, { words: whole, core: (opts.prefix || '') + whole });
          cx.tray.setQuote(null);
        }
      }
      return (live && !opts.extra && toLiveCall(spec)) || cx.sender.post(spec);
    }

    function cutIn() {
      host('asks.lockAll');
      host('voice.beforeSend');
      const turn = turns.live.get(room.cur.sid);
      if (turn) turn.muted = true; // the owner cut in: the rest is only shown
    }
    // A live call takes typed words itself; then the chat only shows them.
    function toLiveCall(spec) {
      const files = cx.tray.files();
      const taken = files.length
        ? host('voice.typed', blocks.filesBlock(files) + (spec.core || blocks.AI.fileOnly), spec.words, files.map((f) => f.name))
        : host('voice.typed', spec.words);
      if (!taken) return false;
      cx.tray.take();
      const atts = files.map(({ name, kind, url }) => ({ name, kind, url }));
      room.add(room.cur, { role: 'user', text: spec.words, atts, ts: env.now() }, { own: true });
      return true;
    }

    // ---- commands ---------------------------------------------------------------
    async function learn(boxed, words, opts) {
      const { sid } = room.cur;
      locked = true;
      await host('commands.reload');
      locked = false;
      if (room.cur.sid !== sid) return;
      // The box may have grown meanwhile; what is sent is what was there at Enter.
      if (boxed && !cx.box.value().trimStart().startsWith(words)) return;
      send(words, { ...opts, known: true, passed: true, fromBox: boxed });
    }
    function command(c, boxed, words, opts) {
      if (c.type === 'skill') return deliver({ words, core: c.message, skill: true, opts }, boxed);
      if (c.type === 'partner' || c.type === 'workflow') { partner(c, boxed, words, opts); return true; }
      if (boxed) cx.box.take(words);
      if (c.type === 'command') host('commands.run', c.cmd, c.arg);
      else if (c.name === 'stop') cx.stop();
      else cx.history.fresh();
      return true;
    }
    async function partner(c, boxed, words, opts) {
      const origin = room.cur.sid || '';
      locked = true;
      const ok = await host('team.open', { kind: c.type, slug: c.slug });
      locked = false;
      if (!ok) return; // the words are still in the box
      if (boxed) cx.box.take(words);
      if (c.message) send(c.message, { ...opts, fromBox: false, plain: true, origin }); else cx.box.focus();
    }

    // ---- waiting for files ----------------------------------------------------------
    function waitForFiles(w) {
      const twin = (x) => (w.boxed ? x.boxed : !x.boxed && x.words === w.words);
      if (!waiting.some(twin)) waiting.push({ ...w, sid: room.cur.sid });
      room.setWait(true);
      cx.box.keep(true);
    }
    function filesChanged() {
      cx.box.sync();
      if (!waiting.length || cx.tray.uploading()) return;
      const list = waiting;
      waiting = [];
      room.setWait(false);
      cx.box.keep(false);
      if (cx.tray.failed()) {
        cx.tray.note(env.t('app.att_failed_send'));
        list.filter((w) => !w.boxed).forEach((w) => cx.box.prepend(w.words));
        return;
      }
      list.forEach((w) => send(w.boxed ? '' : w.words, { ...w.opts, passed: true })); // no second press
    }
    function dropWaiting() {
      if (!waiting.length) return;
      waiting.filter((w) => !w.boxed).forEach((w) => cx.box.prepend(w.words));
      waiting = [];
      cx.box.keep(false);
      room.setWait(false);
    }

    // ---- voice ------------------------------------------------------------------------
    function showSpoken() {
      if (draft) room.remove(draft.chat, draft.rec);
      draft = null;
      if (!spoken.length) return;
      const rec = { role: 'user', text: spoken.map((s) => s.words).join('\n'), atts: [], ts: 0, keep: true, draft: true };
      draft = { rec, chat: room.cur };
      room.add(room.cur, rec, { own: true });
    }
    // Both the turn and the loudspeaker are quiet: everything lined up goes as one.
    function flushSpoken() {
      if (!spoken.length || running() || host('voice.speakerBusy')) return;
      const words = spoken.map((s) => s.words).filter(Boolean).join('\n');
      const voiceInput = spoken.some((s) => !s.typed);
      spoken = [];
      showSpoken();
      deliver({ words, core: words, opts: { voiceInput } }, false);
    }
    // Sending cuts the reading short, so what waited for silence goes too, and first.
    function joinSpoken(spec) {
      const { opts } = spec;
      if (!spoken.length || running() || spec.skill || opts.prefix || opts.goal || opts.wfRun || opts.extra) return;
      const words = spoken.map((s) => s.words).concat(spec.words).filter(Boolean).join('\n');
      const voiceInput = Boolean(opts.voiceInput) || spoken.some((s) => !s.typed);
      spoken = [];
      showSpoken();
      Object.assign(spec, { words, core: words, opts: { ...opts, voiceInput } });
    }
    // The call ended, or goes on in another chat: typed words go to the box, words only heard are dropped.
    function dropSpoken() {
      const typed = spoken.filter((s) => s.typed).map((s) => s.words).join('\n');
      spoken = [];
      showSpoken();
      if (typed) cx.box.prepend(typed);
    }
    function afterStop(spec) {
      if (mic) { // said on while the old turn is still ending
        ['words', 'core'].forEach((k) => { mic.spec[k] += `\n${spec[k]}`; });
        return true;
      }
      const { sid } = room.cur;
      const go = () => {
        if (!mic || mic.sid !== sid) return;
        const m = mic;
        mic = null;
        env.cancel(m.timer);
        if (room.cur.sid === sid) deliver(m.spec, false); else cx.box.prepend(m.spec.words);
      };
      mic = { spec, sid, go, timer: env.later(go, N.MIC) };
      cx.stop();
      return true;
    }

    return {
      send, filesChanged, dropWaiting, flushSpoken, dropSpoken,
      waits: () => waiting.length > 0,
      turnOver(sid) {
        if (mic && mic.sid === sid) mic.go();
        if (room.isOpen(sid)) flushSpoken();
      },
      leaving() { dropWaiting(); dropSpoken(); },
      forget() { waiting = []; room.setWait(false); spoken = []; mic = null; },
    };
  }

  return { createIntake };
});
