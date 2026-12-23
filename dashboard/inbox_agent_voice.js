// Speaking with the assistant: dictation into the box, and a hands-free call.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');

  const TICK_MS = 1000;
  const AWAY_TICKS = 3; // a redraw of the panel is over well within one tick
  const RETRY_MS = 400;
  const RETRY_MAX_MS = 5000;
  const CONTEXT = 4;

  // hooks: {paint(), showing(talk), say(talk, text), focusBox(talk)}
  function createVoice(k, ports, hooks) {
    const { t, T, ic } = k;
    let dict = null; // {talk, session, base, part}
    let call = null;

    // ---- dictation ----
    const glue = (a, b) => (ports.dictation.join ? ports.dictation.join(a, b) : [a, b].filter(Boolean).join(/\s$/.test(a) ? '' : ' '));

    function endDictation(d) {
      if (dict !== d) return;
      dict = null;
      hooks.paint();
      if (hooks.showing(d.talk)) hooks.focusBox(d.talk);
    }

    function dictate(talk) {
      if (call) { k.toast(t('ib.ag_call_busy_mic')); return; }
      if (dict) { dict.session.stop(); return; }
      if (!ports.dictation) { k.toast(t('dict.unsupported')); return; }
      const phone = !!(ports.dictation.isPhone && ports.dictation.isPhone());
      const d = { talk, base: talk.draft, part: '', session: null };
      const write = (words) => { talk.draft = words; hooks.paint(); };
      dict = d;
      d.session = ports.dictation.create({
        context: () => talk.messages.slice(-CONTEXT).map((m) => m.text || m.parts.map((p) => p.text).join('\n')).filter(Boolean),
        // Words may still arrive after the owner moved on: they belong to the talk they were said in.
        onText(text, final) {
          d.part = final ? '' : text;
          if (final) d.base = glue(d.base, text);
          if (final || !phone) write(final ? d.base : glue(d.base, text));
        },
        onState(state) { if (state === 'idle') endDictation(d); },
        onError(code) {
          k.toast(t(code === 'denied' || code === 'unsupported' ? 'dict.' + code : 'dict.failed'));
          endDictation(d);
        },
      });
      hooks.paint();
      d.session.start();
    }

    function stopDictation(now) {
      if (!dict) return;
      const d = dict;
      dict = null;
      if (now && d.session.cancel) d.session.cancel(); else d.session.stop();
      hooks.paint();
    }

    // Typing while the microphone listens: the typed words become the new base.
    function typed(talk) {
      if (!dict || dict.talk !== talk) return;
      const tail = dict.part && talk.draft.endsWith(dict.part);
      dict.base = tail ? talk.draft.slice(0, -dict.part.length).trimEnd() : talk.draft;
    }

    // ---- call ----
    function listen(c) {
      if (call !== c || c.muted || c.speaking || c.engine.listening()) return;
      c.engine.listen();
    }

    function again(c) {
      if (call !== c || c.muted || c.speaking) return;
      clearTimeout(c.retry);
      c.retry = setTimeout(() => listen(c), c.wait);
      c.wait = Math.min(c.wait * 2, RETRY_MAX_MS);
    }

    function deadMic(c) {
      if (!c.engine.micDead()) return false;
      hangUp();
      k.toast(t('ib.ag_call_mic'));
      return true;
    }

    function next(c) {
      if (call !== c) return;
      const words = c.queue.shift();
      c.speaking = words !== undefined;
      if (c.speaking) {
        c.heard = '';
        c.engine.stopListen(); // or it would hear itself
        c.engine.speak(words, { force: true });
      } else listen(c);
      draw(c);
    }

    function start(talk) {
      if (call) return;
      if (dict) stopDictation(true);
      const s = (ports.voiceSettings && ports.voiceSettings()) || {};
      if (ports.stopMainCall) ports.stopMainCall();
      const c = {
        talk, muted: false, speaking: false, heard: '', queue: [], since: Date.now(), away: 0, wait: RETRY_MS, retry: 0, tick: 0, session: talk.session,
      };
      const live = (fn) => (...a) => { if (call === c) fn(...a); };
      c.engine = ports.voice.create({
        lang: s.lang,
        onInterim: live((text) => { if (!c.muted) { c.heard = text; c.wait = RETRY_MS; draw(c); } }),
        onFinal: live((text) => {
          if (c.muted) return;
          c.heard = '';
          c.wait = RETRY_MS;
          if (String(text || '').trim()) hooks.say(talk, String(text).trim());
          draw(c);
        }),
        onListenEnd: live(() => { if (!deadMic(c)) again(c); }),
        onError: live(() => { if (!deadMic(c)) again(c); }),
        onSpeakStart: live(() => draw(c)),
        onSpeakEnd: live(() => { if (c.speaking) next(c); }),
      });
      if (!c.engine.supported()) { k.toast(t('ib.ag_call_unsupported')); return; }
      call = c;
      if (s.voice) c.engine.setVoice(s.voice);
      if (s.rate) c.engine.setRate(s.rate);
      c.engine.setLang(s.autoLang ? 'auto' : s.lang);
      c.serverListen = !!s.serverListen;
      c.engine.setServerListen(c.serverListen, talk.session);
      c.engine.setMuted(false);
      if (ports.wakeLock) ports.wakeLock.acquire();
      c.engine.listen(); // inside the press itself: phones allow the microphone only here
      c.tick = setInterval(() => tick(c), TICK_MS);
      draw(c);
    }

    function tick(c) {
      c.away = hooks.showing(c.talk) ? 0 : c.away + 1;
      if (c.away >= AWAY_TICKS) { hangUp(); return; }
      if (c.talk.session !== c.session) {
        c.session = c.talk.session;
        c.engine.setServerListen(c.serverListen, c.session);
      }
      draw(c);
    }

    function hangUp() {
      const c = call;
      if (!c) return;
      call = null;
      clearInterval(c.tick);
      clearTimeout(c.retry);
      c.engine.stopListen();
      c.engine.stopSpeak();
      if (ports.wakeLock) ports.wakeLock.release();
      hooks.paint();
    }

    // Something arrived for a talk: read it aloud when that talk is on the phone.
    function heard(talk, what) {
      const c = call;
      if (!c || c.talk !== talk) return;
      const words = what.err ? [t('ib.ag_call_err', { err: what.err })] : what.parts.map((p) => {
        const text = String(p.text || '').trim();
        if (!text) return '';
        return p.type === 'reply' ? t('ib.ag_call_reply') + ' ' + text : p.type === 'rule' ? t('ib.ag_call_rule') + ' ' + text : text;
      });
      c.queue.push(...words.filter(Boolean));
      if (!c.speaking) next(c);
    }

    function press(b) {
      const c = call;
      if (!c) return false;
      if (b.classList.contains('goi-hangup')) hangUp();
      else if (b.classList.contains('call-cut')) {
        c.queue = [];
        c.speaking = false;
        c.engine.stopSpeak();
        listen(c);
        draw(c);
      } else if (b.classList.contains('goi-mute')) {
        c.muted = !c.muted;
        c.engine.setMuted(c.muted);
        if (c.muted) { c.heard = ''; clearTimeout(c.retry); c.engine.stopListen(); } else listen(c);
        draw(c);
      } else return false;
      return true;
    }

    function state(c) {
      if (c.muted) return ['muted', 'call.muted'];
      if (c.speaking) return ['speaking', 'ib.ag_call_speaking'];
      return c.talk.run ? ['working', 'ib.ag_call_thinking'] : ['listening', 'call.listening'];
    }

    const two = (n) => String(n).padStart(2, '0');

    function bar(c) {
      const s = Math.floor((Date.now() - c.since) / 1000);
      const b = (cls, key, attrs) => k.btn('goi-nut ' + cls, { text: t(key), span: true, attrs });
      return `<span class="goi-cham" aria-hidden="true"></span> <span class="goi-trthai">${T(state(c)[1])}</span> <span class="goi-clock" aria-hidden="true">${two(Math.floor(s / 60))}:${two(s % 60)}</span>`
        + (c.speaking ? b('call-cut', 'ib.ag_call_cut') : '')
        + b('goi-mute', c.muted ? 'call.unmute' : 'call.mute', `aria-pressed="${c.muted}"`)
        + b('goi-hangup', 'call.hangup');
    }

    function draw(c) { if (call === c) hooks.paint(); }

    return {
      dictate, typed, stopDictation, start, hangUp, heard, press,
      // The panel shows another conversation, or nothing.
      left(talk) {
        if (dict && dict.talk !== talk) stopDictation(false);
        if (call && talk && call.talk !== talk) hangUp();
      },
      dictating: (talk) => !!(dict && dict.talk === talk),
      inCall: () => !!call,
      // What the bar shows for this talk, or null.
      view(talk) { return call && call.talk === talk ? { state: state(call)[0], html: bar(call), heard: call.heard } : null; },
    };
  }

  const api = { createVoice };
  root.InboxAgentVoice = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
