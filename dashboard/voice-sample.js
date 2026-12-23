/* voice-sample.js: "hear this voice" for ChatGPT Live.

   NAOTA ships no recording of these voices. The first press opens a short ChatGPT Live session on the
   owner's own ChatGPT plan (/ws/voice-sample, server/voice_sample.py), lets the voice read one fixed
   sentence and keeps the sound in this browser (IndexedDB). Later presses play the kept sound and use
   nothing from the plan. The mic is never opened: the line up carries silence.

   NaotaLiveSample.play(voice, {onFetch}) resolves when the sentence has been heard. It rejects with an
   Error whose `code` says why: no_login, no_cli, old_cli, quota, locked, busy, in_call, timeout, failed. */
(function () {
	'use strict';

	var DB = 'naota-voice-samples',
		STORE = 'clips',
		REVISION = 1; // raise it when the sentence on the server changes
	var LIMIT_MS = 45000, // the server stops at 40 s; this covers a server that never answers
		TAIL_MS = 8000,
		QUIET_MS = 800,
		LOUD_RMS = 0.01,
		POLL_MS = 50,
		STORE_MS = 2000, // a browser that never answers about kept sounds counts as having none
		CLIP_SLACK_MS = 3000,
		LEAD_S = 0.25; // recording runs this far behind, so the first sound is not clipped
	var running = false;

	function quietly(work) {
		try {
			return work();
		} catch (e) {
			return undefined;
		}
	}

	function problem(code, message) {
		var err = new Error(message || code);
		err.code = code;
		err.detail = message || '';
		return err;
	}

	// ---- kept sounds: a browser without IndexedDB just asks again next time ----

	function withStore(mode, work) {
		return new Promise((resolve) => {
			setTimeout(() => resolve(null), STORE_MS);
			var opening = quietly(() => window.indexedDB.open(DB, 1));
			if (!opening) return resolve(null);
			opening.onupgradeneeded = () => opening.result.createObjectStore(STORE);
			opening.onerror = opening.onblocked = () => resolve(null);
			opening.onsuccess = () => {
				var db = opening.result;
				var finish = (value) => {
					db.close();
					resolve(value);
				};
				var request = quietly(() => work(db.transaction(STORE, mode).objectStore(STORE)));
				if (!request) return finish(null);
				request.onsuccess = () => finish(request.result || null);
				request.onerror = () => finish(null);
			};
		});
	}

	function clipKey(voice) {
		var lang = quietly(() => document.documentElement.lang) || '';
		return [REVISION, lang, voice].join('|');
	}

	var readClip = (key) => withStore('readonly', (store) => store.get(key));
	var keepClip = (key, clip) => withStore('readwrite', (store) => store.put(clip, key));
	var dropClip = (key) => withStore('readwrite', (store) => store.delete(key));

	function playClip(ctx, clip) {
		return ctx.decodeAudioData(clip.slice(0)).then(
			(sound) =>
				new Promise((resolve) => {
					var source = ctx.createBufferSource();
					source.buffer = sound;
					source.connect(ctx.destination);
					source.onended = resolve;
					source.start();
					// A phone call or a locked screen can suspend the sound, and then `onended` never
					// comes: the button must not wait for it forever.
					setTimeout(resolve, (sound.duration || 30) * 1000 + CLIP_SLACK_MS);
				}),
		);
	}

	// ---- a new sound from ChatGPT Live ----

	function gathered(peer) {
		return new Promise((resolve) => {
			if (peer.iceGatheringState === 'complete') return resolve();
			var guard = setTimeout(resolve, 3000);
			peer.onicegatheringstatechange = () => {
				if (peer.iceGatheringState !== 'complete') return;
				clearTimeout(guard);
				resolve();
			};
		});
	}

	function socketUrl() {
		return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/voice-sample';
	}

	// Resolves with the recorded bytes, or null when this browser cannot record.
	function fetchClip(ctx, voice) {
		return new Promise((resolve, reject) => {
			var peer = null,
				socket = null,
				pump = null,
				poll = null,
				recorder = null,
				chunks = [],
				heard = false,
				spokenAt = 0,
				lastLoud = 0,
				over = false;
			var guard = setTimeout(() => finish(problem('timeout')), LIMIT_MS);

			function finish(err) {
				if (over) return;
				over = true;
				clearTimeout(guard);
				clearInterval(poll);
				quietly(() => socket.send(JSON.stringify({ type: 'stop' })));
				quietly(() => socket.close());
				quietly(() => peer.close());
				quietly(() => {
					pump.pause();
					pump.srcObject = null;
				});
				var recording = recorder && recorder.state !== 'inactive';
				if (err) {
					if (recording) quietly(() => recorder.stop());
					return reject(err);
				}
				if (!recording) return resolve(null);
				recorder.onstop = () =>
					new Blob(chunks, { type: recorder.mimeType }).arrayBuffer().then(resolve, () => resolve(null));
				recorder.stop();
			}

			function listen(stream) {
				// Chrome only feeds a remote stream into Web Audio while a media element plays it too.
				pump = new Audio();
				pump.muted = true;
				pump.srcObject = stream;
				quietly(() => pump.play().catch(() => {}));
				var source = ctx.createMediaStreamSource(stream),
					meter = ctx.createAnalyser();
				meter.fftSize = 512;
				source.connect(meter);
				source.connect(ctx.destination);
				quietly(() => {
					var late = ctx.createDelay(1),
						tape = ctx.createMediaStreamDestination();
					late.delayTime.value = LEAD_S;
					source.connect(late);
					late.connect(tape);
					recorder = new MediaRecorder(tape.stream);
					recorder.ondataavailable = (ev) => ev.data && ev.data.size && chunks.push(ev.data);
				});
				var frame = new Float32Array(meter.fftSize);
				poll = setInterval(() => {
					meter.getFloatTimeDomainData(frame);
					var energy = 0;
					for (var i = 0; i < frame.length; i++) energy += frame[i] * frame[i];
					var now = Date.now();
					if (Math.sqrt(energy / frame.length) > LOUD_RMS) {
						if (!heard) quietly(() => recorder && recorder.start());
						heard = true;
						lastLoud = now;
					}
					if (!spokenAt) return;
					if (heard && now - lastLoud > QUIET_MS) finish();
					else if (now - spokenAt > TAIL_MS) finish(heard ? null : problem('failed'));
				}, POLL_MS);
			}

			async function open() {
				peer = new RTCPeerConnection();
				// The same shape of offer a call sends, with silence instead of the mic.
				var silence = ctx.createMediaStreamDestination().stream.getAudioTracks()[0];
				var lane = peer.addTransceiver('audio', { direction: 'sendrecv' });
				await lane.sender.replaceTrack(silence);
				peer.createDataChannel('oai-events');
				var sayListening = () => {
					if (over || !pump || peer.connectionState !== 'connected') return;
					sayListening = () => {};
					socket.send(JSON.stringify({ type: 'listening' }));
				};
				peer.ontrack = (ev) => {
					if (over) return;
					listen((ev.streams && ev.streams[0]) || new MediaStream([ev.track]));
					sayListening();
				};
				peer.onconnectionstatechange = () => {
					if (peer.connectionState === 'failed') finish(problem('failed'));
					else sayListening();
				};
				await peer.setLocalDescription(await peer.createOffer());
				await gathered(peer);
				if (over) return;
				socket = new WebSocket(socketUrl());
				socket.onopen = () =>
					socket.send(JSON.stringify({ type: 'offer', sdp: peer.localDescription.sdp, voice: voice }));
				socket.onmessage = (ev) => {
					var frame = quietly(() => JSON.parse(ev.data)) || {};
					if (frame.type === 'answer')
						peer
							.setRemoteDescription({ type: 'answer', sdp: frame.sdp })
							.catch(() => finish(problem('failed')));
					else if (frame.type === 'spoken') spokenAt = Date.now();
					else if (frame.type === 'error') finish(problem(frame.code || 'failed', frame.message));
				};
				socket.onclose = () => {
					if (!spokenAt) finish(problem('failed'));
				};
			}

			open().catch(() => finish(problem('failed')));
		});
	}

	async function play(voice, hooks) {
		if (running) throw problem('busy');
		if (quietly(() => window.NaotaVoiceLive.isOn())) throw problem('in_call');
		running = true;
		var ctx = null;
		try {
			// Made and resumed inside the press: an iPhone stays silent otherwise.
			ctx = new (window.AudioContext || window.webkitAudioContext)();
			quietly(() => ctx.resume().catch(() => {}));
			quietly(() => window.NaotaAudioDevices.applySpeaker(ctx));
			var key = clipKey(voice);
			var kept = await readClip(key);
			if (kept) {
				try {
					await playClip(ctx, kept);
					return;
				} catch (e) {
					await dropClip(key); // damaged: ask for a new one below
				}
			}
			if (!window.RTCPeerConnection) throw problem('failed');
			if (hooks && hooks.onFetch) hooks.onFetch();
			var clip = await fetchClip(ctx, voice);
			if (clip && clip.byteLength) await keepClip(key, clip);
		} catch (e) {
			throw e && e.code && e instanceof Error && 'detail' in e ? e : problem('failed');
		} finally {
			running = false;
			quietly(() => ctx.close());
		}
	}

	window.NaotaLiveSample = { play: play };
})();
