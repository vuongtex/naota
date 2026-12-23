/* The chat box: its words, its height, the buttons at its end, the keyboard. */
(function (root, make) {
  const base = typeof require === 'function' ? require('./chat-base.js') : root.NaotaChatBase;
  const api = make(base);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatComposer = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base) {
  'use strict';

  const DRAFT = 'naota.draft.v1';

  /* Which buttons, from what is going on. s: running, speaking, call, content, locked */
  function decide(s) {
    const busy = s.running || s.speaking;
    if (s.call) return { send: s.content && !busy, stop: busy, voice: true, dict: false, title: 'bar.send', dim: s.locked };
    return {
      send: s.content, stop: busy && !s.content, voice: !busy && !s.content, dict: true,
      title: s.running ? 'app.steer_send' : 'bar.send', dim: s.locked,
    };
  }

  function createBox(cx) {
    const { env } = cx;
    const { N, doc, win, host } = env;
    const byId = (id) => doc.getElementById(id);
    const input = () => byId('chatInput');
    let sentAt = -Infinity;
    let typedAt = -Infinity;
    let guarded = false; // these words exist nowhere else: keep them across a reload
    let waits = false;
    let inKey = false; // the suggestion part is handling a key and draws itself
    let moved = false; // the words changed without a key: suggestions must be drawn again

    const value = () => (input() ? input().value : '');
    function set(text) {
      const el = input();
      if (!el) return;
      el.value = text;
      if (doc.activeElement === el && el.setSelectionRange) el.setSelectionRange(text.length, text.length);
      sync();
    }
    // Remove what was sent; words typed after it stay.
    function take(words) {
      const now = value().trimStart();
      if (now.startsWith(words)) set(now.slice(words.length).trimStart());
      if (!value()) { guarded = false; saveDraft(); }
    }
    function prepend(text) {
      if (text) set(text + (value() ? `\n${value()}` : ''));
      guarded = true;
      saveDraft();
    }
    // Put text at the caret with a space before it, as if it had been typed.
    function insert(text) {
      const el = input();
      if (!el) return;
      const v = el.value;
      const at = typeof el.selectionStart === 'number' ? el.selectionStart : v.length;
      const end = typeof el.selectionEnd === 'number' ? el.selectionEnd : at;
      const head = v.slice(0, at);
      const add = (head && !/\s$/.test(head) ? ' ' : '') + text;
      el.value = head + add + v.slice(end);
      focus();
      const caret = head.length + add.length;
      if (el.setSelectionRange) el.setSelectionRange(caret, caret);
      el.dispatchEvent(new win.Event('input', { bubbles: true }));
    }
    function focus() { const el = input(); if (el) el.focus(); }

    // ---- words that must survive a reload -------------------------------------
    function saveDraft() {
      const files = guarded ? cx.tray.files() : [];
      if (guarded && (value() || files.length)) env.save(DRAFT, { text: value(), files, waiting: waits });
      else { guarded = false; env.forget(DRAFT); }
    }
    function keep(on) { waits = on; guarded = on || guarded; saveDraft(); }
    function boot() {
      const d = env.load(DRAFT);
      if (!d || typeof d !== 'object') return;
      if (Array.isArray(d.files)) cx.tray.restore(d.files.filter((f) => f && f.staged));
      prepend(typeof d.text === 'string' ? d.text : '');
      if (d.waiting) cx.tray.note(env.t('chat.files_lost_on_reload'));
    }

    // ---- look ----------------------------------------------------------------------
    function show(el, on) {
      if (!el) return;
      el.hidden = !on;
      el.classList.toggle('cf-off', !on);
    }
    function sync() {
      const sid = cx.room.cur.sid;
      const running = Boolean(sid) && cx.turns.isRunning(sid);
      const sendBtn = byId('sendBtn');
      const s = decide({
        running, speaking: Boolean(host('voice.speakerBusy')), call: Boolean(host('voice.inCall')),
        content: Boolean(value().trim()) || cx.tray.files().length > 0,
        locked: Boolean(sendBtn && sendBtn.getAttribute('data-ws-lock') === '1'),
      });
      show(sendBtn, s.send);
      show(byId('stopBtn'), s.stop);
      show(byId('voiceBtn'), s.voice);
      show(byId('dictBtn'), s.dict);
      if (sendBtn) {
        sendBtn.disabled = s.dim;
        env.say(sendBtn, s.title, null, 'title');
        env.say(sendBtn, s.title, null, 'aria-label');
      }
      const area = cx.view.area();
      if (area) area.classList.toggle('busy', running);
      grow();
      if (guarded) saveDraft();
    }
    function grow() {
      const el = input();
      if (!el) return;
      const max = doc.body.classList.contains('on-chat') ? win.innerHeight * 0.4 : 200;
      el.style.height = 'auto';
      const want = el.scrollHeight;
      el.style.height = value() ? `${Math.min(want, max)}px` : '';
      el.style.overflowY = want > max ? 'auto' : 'hidden';
    }

    // ---- keyboard and clicks -----------------------------------------------------------
    function enterSends(e) {
      if (env.has('msg.enterSends')) return Boolean(host('msg.enterSends', e));
      return !e.shiftKey && !e.isComposing && e.keyCode !== 229 && !env.media(base.TOUCH);
    }
    function key(e) {
      inKey = true;
      const taken = host('suggest.key', e);
      inKey = false;
      if (taken) return;
      if (e.key !== 'Enter' || !enterSends(e)) return;
      e.preventDefault();
      if (!e.repeat) sendNow();
    }
    function sendNow() {
      const btn = byId('sendBtn');
      if (btn && btn.getAttribute('data-ws-lock') === '1') return;
      if (cx.intake.send('')) sentAt = env.now();
    }
    function typing() {
      const { sid } = cx.room.cur;
      if (!sid || !value() || !cx.link.ready() || cx.turns.isRunning(sid) || env.now() - typedAt < N.TYPING) return;
      typedAt = env.now();
      cx.link.send({ action: 'typing', session_id: sid });
    }

    function suggest() {
      const last = cx.room.lastSpoken();
      if (host('voice.inCall') || !last || last.role !== 'naota' || last.error) return;
      const rows = cx.room.cur.convo.filter((r) => r.role !== 'note' && !r.keep).slice(-6);
      host('suggest.ask', { sid: cx.room.cur.sid, messages: rows.map((r) => ({ role: r.role, text: r.text })) });
    }

    // Other files set `.value` directly and tell nobody, so the box tells us itself.
    function watchValue(el) {
      let proto = Object.getPrototypeOf(el);
      let d;
      while (proto && !(d = Object.getOwnPropertyDescriptor(proto, 'value'))) proto = Object.getPrototypeOf(proto);
      if (!d || !d.set) return;
      Object.defineProperty(el, 'value', {
        configurable: true,
        enumerable: true,
        get() { return d.get.call(this); },
        set(v) {
          const was = d.get.call(this);
          d.set.call(this, v);
          if (!inKey && d.get.call(this) !== was) moved = true;
          later();
        },
      });
    }
    let queued = false;
    function later() {
      if (queued) return;
      queued = true;
      Promise.resolve().then(() => { 
        queued = false;
        try { sync(); } catch (e) { env.report('box', e); }
        if (moved) { moved = false; host('suggest.redraw'); } // after sync: the box has its new height
      });
    }

    function start() {
      const el = input();
      if (el) {
        watchValue(el);
        env.on(el, 'input', () => { sync(); typing(); });
        env.on(el, 'keydown', key);
        host('msg.watchTyping', el);
      }
      env.on(byId('sendBtn'), 'click', (e) => { e.preventDefault(); sendNow(); });
      // The stop button appears right where send was: a double click must not stop.
      env.on(byId('stopBtn'), 'click', (e) => { e.preventDefault(); if (env.now() - sentAt >= N.DOUBLE) cx.stop(); });
      env.on(win, 'resize', grow);
      boot();
      sync();
    }

    return { start, value, set, take, prepend, insert, focus, keep, sync, grow, suggest, forget() { guarded = false; set(''); env.forget(DRAFT); } };
  }

  return { createBox, decide, DRAFT };
});
