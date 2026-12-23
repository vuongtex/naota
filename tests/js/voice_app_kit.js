/* The voice part of dashboard/app.js, run for real on the test page of chat_frame_kit.js: its own
   director, chunker, listening gate, call button, hang-up and `chatVoice`, joined to the real chat
   pane the way chat-wiring.js joins them. Only the microphone, the loudspeaker and the Live
   provider are played by the test. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const kit = require('./chat_frame_kit.js');
const { load, openTab, Event } = kit;

const appSource = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'app.js'), 'utf8').replace(/\r\n/g, '\n');
function cut(from, to) {
  const at = appSource.indexOf(from);
  const end = appSource.indexOf(to, at);
  if (at < 0 || end < 0) throw new Error(`app.js no longer has: ${at < 0 ? from : to}`);
  return appSource.slice(at, end);
}
const PARTS = [
  cut('const ignoreError', '// The status bar no longer shows'),
  cut('// == Orb state ==', 'function shortToolLabel('),
  cut('let talkMode = false;', '// ---- Voice / speed / listening'),
  cut('let readingDone = null;', "document.addEventListener('visibilitychange'"),
  cut('const LEVEL_IDLE_MS', '// == Starfield'),
];
const PEEK = `
let thinkingOn = false; let stopBtnStamp = 0; const graphInstance = null;
const shortToolLabel = (tool) => ({ label: String(tool) });
function hideNodePopup() {}
return {
  chatVoice, voice, wakeVoice, turnTaker, listenGate, adaptUi, voiceChunker, pumpLevel,
  setVoiceMode, hangUp, startLive, stopHandsFree, applyActions, callOnScreen,
  adaptive: { pending: adaptivePending, live: adaptiveLive, dropped: adaptiveDropped },
  keepAsk(elm, ask) { if (!followState || followState.el !== elm) return false; followState.ask = ask; return true; },
  get calling() { return talkMode; },
  get following() { return followState; },
  get callChat() { return callSessionId; },
};`;

// app.js reads and writes el.dataset; the small DOM of the kit only has attributes.
function addDataset(proto) {
  if ('dataset' in proto) return;
  const name = (key) => `data-${String(key).replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;
  Object.defineProperty(proto, 'dataset', {
    get() {
      const el = this;
      return new Proxy({}, {
        get: (_, key) => { const v = el.getAttribute(name(key)); return v === null ? undefined : v; },
        set: (_, key, v) => { el.setAttribute(name(key), v); return true; },
      });
    },
  });
}

// Runs one file of dashboard/ as a browser would, on this page and on its clock.
function runInPage(win, file) {
  const given = {
    window: win, document: win.document, Date: win.Date, performance: { now: win.Date.now }, localStorage: win.localStorage,
    fetch: (...a) => win.fetch(...a), t: win.t, ic: win.ic, module: undefined,
  };
  new Function(...Object.keys(given), fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', file), 'utf8'))(...Object.values(given));
}

const words = (s) => String(s || '').split(/\s+/).filter(Boolean).length;
const WORD_MS = 200;

/* The loudspeaker and the microphone. One word takes 200 ms; the words of the piece being read
   count as visible from its start, as in voice.js. */
function makeVoiceClass(clock, log) {
  return class FakeVoice {
    constructor(hooks) {
      Object.assign(this, {
        hooks, lang: hooks.lang, ttsEnabled: false, speechQueue: [], said: [], stops: 0, isListening: false, isTranscribing: false,
        handsFree: false, muted: false, managedEndpoint: false, _awaitingFirstAudio: false, _paused: false, now: null, done: 0,
      });
    }
    // loudspeaker
    speak(text, opts = {}) { this.stopSpeaking(); this.enqueueSpeak(text, opts); }
    enqueueSpeak(text, opts = {}) {
      if ((!this.ttsEnabled && !opts.force) || !String(text).trim()) return;
      this.speechQueue.push({ text: String(text), counted: !opts.uncounted });
      if (!this.now) this.next();
    }
    next() {
      const piece = this.speechQueue.shift();
      this.now = piece || null;
      if (!piece) { this.hooks.onSpeakEnd(); return; }
      this.said.push(piece.text);
      this.hooks.onSpeakStart();
      this.arm(piece, words(piece.text) * WORD_MS);
    }
    arm(piece, ms) {
      piece.ends = clock.now() + ms;
      piece.timer = clock.set(() => { if (piece.counted) this.done += words(piece.text); this.next(); }, ms);
    }
    stopSpeaking() {
      const was = this.now;
      if (was) clock.clear(was.timer);
      Object.assign(this, { now: null, speechQueue: [], _paused: false });
      if (was) { this.stops += 1; this.hooks.onSpeakEnd(); }
    }
    pauseSpeaking() { if (this.now) { clock.clear(this.now.timer); this.now.left = this.now.ends - clock.now(); this._paused = true; } }
    resumeSpeaking() { if (this._paused) { this._paused = false; this.arm(this.now, this.now.left); } }
    isSpeaking() { return Boolean(this.now) && !this._paused; }
    isPaused() { return this._paused; }
    resetSpokenWords() { this.done = 0; }
    visibleWords() { return this.done + (this.now && this.now.counted ? words(this.now.text) : 0); }
    lastSpokenPrefix() { return this.said.join(' '); }
    _cleanForTTS(s) { return s; }
    getLevel() { return 0; }
    // microphone
    isSupported() { return true; }
    micHong() { return false; }
    startListening() { if (!this.isListening && !this.muted) { this.isListening = true; if (this.hooks.onStart) this.hooks.onStart(); } }
    cancelListening() { this.isListening = false; log.push(['cancelListening']); }
    _muteRecognition() { this.isListening = false; }
    setRecognitionLang(lang) { this.lang = lang; }
    waitForCaptureEnd() { return Promise.resolve(true); }
    commitWithEar(text) { return Promise.resolve(text); }
    hear(text) { this.hooks.onInterim(text); }
    // The silence timer fired: the whole sentence, then the end of recognition.
    heard(text) {
      this.isListening = false;
      if (!this.hooks.acceptTranscript || this.hooks.acceptTranscript(text)) this.hooks.onTranscript(text);
      if (this.hooks.onEnd) this.hooks.onEnd();
    }
  };
}

/* The Live provider: the test plays its events through `tab.live.hooks`. */
function makeLive(log) {
  const live = {
    on: false, hooks: null, typed: [], asked: [], played: null, talking: false, opens: true,
    async start(hooks) { live.hooks = hooks; if (!live.opens) return false; live.on = true; hooks.onStarted(); return true; },
    stop() { if (!live.on) return; live.on = false; live.hooks.onStopped(); },
    isOn: () => live.on, isSpeaking: () => live.talking, progress: () => live.played, resetProgress() { live.played = null; },
    sendText: (s) => { live.typed.push(s); }, ask: (...a) => { live.asked.push(a); return true; },
    sendContext: (s) => { log.push(['liveContext', s]); }, setMuted: (on) => { log.push(['liveMuted', on]); }, release() {}, unlock() {},
    attachMic: async () => true,
  };
  return live;
}

/* Options of openTab, plus mode ('standard' or 'live'), more(win): extra window parts.
   The tab gets `app2` (inside of app.js), `ear` (the microphone), `mouth` (the loudspeaker). */
async function openVoiceTab(o = {}) {
  const log = [];
  let inside = null;
  const clock = o.clock || kit.createClock(1.8e12);
  const before = (win, hosts) => {
    addDataset(Object.getPrototypeOf(win.document.body));
    const live = makeLive(log);
    const every = (fn, ms) => {
      const job = { id: 0 };
      const go = () => { job.id = win.setTimeout(() => { if (job.off) return; go(); fn(); }, ms); };
      go();
      return job;
    };
    const stopEvery = (job) => { if (job) { job.off = true; clock.clear(job.id); } };
    ['graphSource', 'orbState', 'giong2TapTiep', 'callBar'].forEach((id) => {
      const el = win.document.createElement(id === 'graphSource' ? 'select' : 'button');
      el.setAttribute('id', id);
      win.document.body.appendChild(el);
    });
    win.document.getElementById('graphSource').value = 'brain';
    const flat = win.fetch;
    win.fetch = (url, init) => (/^\/(settings|voice\/)/.test(url)
      ? Promise.resolve({ json: async () => (url === '/voice/call' ? { voice_mode: o.mode || 'standard', basic_mode: 'standard', engine: o.mode === 'live' ? 'chatgpt' : 'basic' } : {}) })
      : flat(url, init));
    Object.assign(win, {
      NaotaVoiceLive: live, NaotaVoiceChunker: load('voice-chunker.js'),
      NaotaChatBase: load('chat-base.js'), NaotaChatBlocks: load('chat-blocks.js'),
      NaotaAdaptiveUI: adaptiveOff(log), mdToHtml: kit.mdHtml,
      NaotaAsk: { render: (el, ask, on) => { log.push(['ask', ask.question, on]); const q = win.document.createElement('div'); q.className = 'hoi'; q.textContent = ask.question; el.querySelector('.bubble').appendChild(q); } },
      NaotaChatWiring: { grew() {}, syncButtons: () => { if (win.NaotaChatFrame) win.NaotaChatFrame.voice.sync(); } },
      NaotaTts: { set: (on) => { inside.voice.ttsEnabled = on; } },
      isSecureContext: true,
    });
    // These two look at the time themselves.
    ['voice-turn.js', 'voice-attention.js'].forEach((file) => runInPage(win, file));
    if (o.more) o.more(win, { log });
    const args = {
      window: win, document: win.document, location: win.location, localStorage: win.localStorage, navigator: win.navigator,
      fetch: win.fetch, alert: win.alert, performance: { now: () => clock.now() }, Date: { now: clock.now },
      setTimeout: win.setTimeout, clearTimeout: clock.clear, setInterval: every, clearInterval: stopEvery,
      requestAnimationFrame: (fn) => win.setTimeout(fn, 16), NaotaVoice: makeVoiceClass(clock, log), console: { debug() {} },
    };
    inside = new Function(...Object.keys(args), PARTS.join('\n') + PEEK)(...Object.values(args));
    hosts.voice = inside.chatVoice;
    const drawAsk = hosts.asks.draw;
    hosts.asks.draw = (ask, where) => (inside.keepAsk(where.el, ask) ? null : drawAsk(ask, where));
    if (o.beforeStart) o.beforeStart(win, hosts, inside);
  };
  const tab = await openTab({ ...o, clock, before });
  tab.win.NaotaChatFrame = tab.app;
  inside.pumpLevel();
  await tab.tick(1);
  return Object.assign(tab, {
    app2: inside, ear: inside.voice, mouth: inside.voice, live: tab.win.NaotaVoiceLive, voiceLog: log,
    async call() { tab.$('voiceBtn').click(); await tab.tick(1); },
    async hang() { tab.$('voiceBtn').click(); await tab.tick(1); },
    async esc() { tab.win.document.dispatchEvent(new Event('keydown', { code: 'Escape', key: 'Escape' })); await tab.tick(1); },
    // One spoken sentence: words are heard, then the silence ends it.
    async speak(text) { inside.voice.hear(text); inside.voice.heard(text); await tab.tick(1); },
    draftWords: () => tab.all('.tin-nhap-giong').map((el) => el.textContent),
    bubbles: () => tab.all('.msg-naota').map((el) => el.querySelector('.bubble').textContent),
  });
}

/* voice-adaptive-ui.js is always off in this version: the parts of app.js it would call stay
   reachable through `deps`. */
function adaptiveOff(log) {
  return (deps) => {
    log.push(['adaptive', deps]);
    const no = () => false;
    return { running: no, input: no, manual: no, holding: no, blocked: no, start() {}, cancel() {}, save() {}, resume() {}, canListen: () => true, deps };
  };
}

module.exports = { ...kit, openVoiceTab, runInPage };
