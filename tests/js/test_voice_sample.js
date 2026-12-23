/* voice-sample.js: the ChatGPT Live voice preview, with a fake browser and a fake server.
   Run: node tests/js/test_voice_sample.js */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const source = fs.readFileSync(path.join(__dirname, '../../dashboard/voice-sample.js'), 'utf8');

let failed = 0;
const check = (name, ok) => {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) failed++;
};

// `server(socket, frame)` answers what the page sends. `clips` outlives one page, like IndexedDB.
function browser({ server, clips = new Map(), inCall = false, badClip = false, suspended = false }) {
  const log = { sockets: [], peers: [], sent: [], played: 0, mic: 0, closedCtx: 0, level: 0 };
  const track = () => ({ connect() {}, disconnect() {} });
  class Ctx {
    constructor() {
      this.destination = {};
    }
    resume() {
      return Promise.resolve();
    }
    close() {
      log.closedCtx++;
      return Promise.resolve();
    }
    createMediaStreamSource() {
      return track();
    }
    createDelay() {
      return { ...track(), delayTime: { value: 0 } };
    }
    createMediaStreamDestination() {
      return { stream: { getAudioTracks: () => [{ silent: true }] } };
    }
    createAnalyser() {
      return { fftSize: 512, getFloatTimeDomainData: (frame) => frame.fill(log.level) };
    }
    decodeAudioData() {
      return badClip ? Promise.reject(new Error('bad')) : Promise.resolve({ duration: 0.01 });
    }
    createBufferSource() {
      const node = { connect() {}, start: () => (log.played++, suspended || setTimeout(() => node.onended(), 1)) };
      return node;
    }
  }
  class Peer {
    constructor() {
      this.iceGatheringState = 'complete';
      this.connectionState = 'new';
      log.peers.push(this);
    }
    addTransceiver() {
      return { sender: { replaceTrack: async (t) => (log.uplink = t) } };
    }
    createDataChannel(name) {
      log.channel = name;
    }
    async createOffer() {
      return { type: 'offer', sdp: 'v=0 offer' };
    }
    async setLocalDescription(d) {
      this.localDescription = d;
    }
    async setRemoteDescription(d) {
      this.remote = d.sdp;
      this.connectionState = 'connected';
      this.onconnectionstatechange();
      this.ontrack({ streams: [{}] });
    }
    close() {
      this.closed = true;
    }
  }
  class Socket {
    constructor(url) {
      this.url = url;
      log.sockets.push(this);
      setTimeout(() => this.onopen(), 0);
    }
    send(raw) {
      const frame = JSON.parse(raw);
      log.sent.push(frame);
      setTimeout(() => server(this, frame, log), 0);
    }
    say(frame) {
      this.onmessage({ data: JSON.stringify(frame) });
    }
    close() {
      this.closed = true;
    }
  }
  class Recorder {
    constructor() {
      this.state = 'inactive';
      this.mimeType = 'audio/webm';
    }
    start() {
      this.state = 'recording';
    }
    stop() {
      this.state = 'inactive';
      this.ondataavailable({ data: { size: 4 } });
      setTimeout(() => this.onstop(), 0);
    }
  }
  const later = (value) => {
    const request = { result: value };
    setTimeout(() => request.onsuccess(), 0);
    return request;
  };
  const store = {
    get: (key) => later(clips.get(key)),
    put: (clip, key) => later(clips.set(key, clip) && key),
    delete: (key) => later(clips.delete(key)),
  };
  const db = { transaction: () => ({ objectStore: () => store }), close() {} };
  const window = {
    AudioContext: Ctx,
    RTCPeerConnection: Peer,
    indexedDB: { open: () => later(db) },
    NaotaVoiceLive: { isOn: () => inCall },
  };
  vm.runInNewContext(source, {
    window,
    document: { documentElement: { lang: 'vi' } },
    location: { protocol: 'https:', host: 'shop.example' },
    navigator: { mediaDevices: { getUserMedia: () => log.mic++ } },
    RTCPeerConnection: Peer,
    WebSocket: Socket,
    MediaRecorder: Recorder,
    MediaStream: class {},
    Audio: class {
      play() {
        return Promise.resolve();
      }
      pause() {}
    },
    Blob: class {
      arrayBuffer() {
        return Promise.resolve(new ArrayBuffer(8));
      }
    },
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  });
  return { log, clips, play: window.NaotaLiveSample.play };
}

const goodServer = (socket, frame, log) => {
  if (frame.type === 'offer') socket.say({ type: 'answer', sdp: 'v=0 answer' });
  if (frame.type === 'listening') {
    log.level = 0.2;
    setTimeout(() => socket.say({ type: 'spoken' }), 80);
    setTimeout(() => (log.level = 0), 160);
  }
};
const codeOf = (promise) =>
  promise.then(
    () => 'played',
    (err) => err.code,
  );

(async () => {
  const first = browser({ server: goodServer });
  let fetched = 0;
  await first.play('maple', { onFetch: () => fetched++ });
  const { log } = first;
  check('first time: goes to /ws/voice-sample', log.sockets[0].url === 'wss://shop.example/ws/voice-sample');
  check(
    'first time: sends the offer with the voice, then says it is listening, then stops',
    log.sent.map((f) => f.type).join() === 'offer,listening,stop' && log.sent[0].voice === 'maple',
  );
  check('the page says it is asking ChatGPT', fetched === 1);
  check('silence goes up, the mic is never opened', log.uplink.silent && log.mic === 0);
  check('the offer carries the oai-events channel', log.channel === 'oai-events');
  check('everything is closed', log.peers[0].closed && log.sockets[0].closed && log.closedCtx === 1);
  check('the sound is kept for this voice', first.clips.size === 1);

  const again = browser({ server: goodServer, clips: first.clips });
  await again.play('maple', { onFetch: () => fetched++ });
  check('second time: plays the kept sound, opens no session', again.log.played === 1 && !again.log.sockets.length && fetched === 1);
  await again.play('cove');
  check('another voice: asks for its own sound', again.log.sockets.length === 1 && again.clips.size === 2);

  // Sounds kept by browsers of released versions stay good: nothing is asked of the plan again.
  const before = browser({ server: goodServer, clips: new Map([['1|vi|maple', new ArrayBuffer(8)]]) });
  await before.play('maple');
  check('a sound kept by a released version plays, no session', before.log.played === 1 && !before.log.sockets.length);

  const damaged = browser({ server: goodServer, clips: new Map(first.clips), badClip: true });
  await damaged.play('maple');
  check('a damaged kept sound is asked for again', damaged.log.sockets.length === 1);

  // A phone call comes in while the kept sentence plays: the browser suspends it and never says it ended.
  const frozen = browser({ server: goodServer, clips: new Map(first.clips), suspended: true });
  await frozen.play('maple');
  check('a suspended sound does not hold the button forever', (await codeOf(frozen.play('maple'))) !== 'busy');

  const refused = browser({ server: (socket) => socket.say({ type: 'error', code: 'no_login', message: '' }) });
  check('no ChatGPT sign-in: the reason comes through', (await codeOf(refused.play('maple'))) === 'no_login');
  check('after an error nothing is kept or left open', !refused.clips.size && refused.log.peers[0].closed);

  const dropped = browser({ server: (socket) => socket.onclose() });
  check('server gone: fails instead of waiting', (await codeOf(dropped.play('maple'))) === 'failed');

  const calling = browser({ server: goodServer, inCall: true });
  check('during a call: refused', (await codeOf(calling.play('maple'))) === 'in_call' && !calling.log.sockets.length);

  const twice = browser({ server: goodServer });
  const running = twice.play('maple');
  check('pressed twice: the second is refused', (await codeOf(twice.play('maple'))) === 'busy');
  await running;

  console.log(failed ? `\nFAIL ${failed}` : '\nOK - voice sample');
  process.exit(failed ? 1 : 0);
})();
