// NAOTA voice: the ear (Web Speech + optional server transcription) and the mouth (Edge TTS
// through /tts, browser speech as a fallback) of the dashboard.

class NaotaVoice {
	// Mic errors that a retry can never fix. Retrying only reproduces them, and when the caller
	// reports through alert() that turns into a loop that locks the whole page:
	//   not-allowed          permission refused, or the page is not a secure context
	//   service-not-allowed  the browser blocks its speech service
	//   audio-capture        no microphone at all (common on remote-desktop sessions)
	static FATAL_MIC_ERRORS = ['not-allowed', 'service-not-allowed', 'audio-capture'];
	// Reported as errors yet ordinary: the session simply restarts.
	static HARMLESS_MIC_ERRORS = ['no-speech', 'aborted'];

	// Ceiling for ONE utterance: after this many ms of talk with no pause, commit anyway instead
	// of waiting for silence (see onresult). People giving an order pause well before it, so it
	// only cuts what deserves cutting: an unbroken stream of TV or of someone else in the room.
	static TRAN_LUOT_MS = 30000;
	// How long start()/stop() may go without onstart, onend or onerror before the recognizer is
	// treated as wedged. Chrome sometimes stops answering after many open/close cycles, which is
	// exactly what the wait-for-name loop of a long live call does (after ~5 minutes it hears
	// nothing, and calling again does not help). The flags then stayed set for good: no more
	// listening, and every new call said "mic not closed yet" until a reload. See
	// _rebuildWedgedRecognizer.
	static WEDGE_MS = 5000;

	// ---- Voice barge-in: the volume DIP trick ----
	// A mic level meter cannot tell a human voice from the LOUDSPEAKER echoing back, so a fixed
	// threshold was always wrong one way or the other: low and Naota heard itself and fell
	// silent, high and nothing the user said would stop it. Instead of guessing, TEST: when
	// someone might be talking, drop the speaker volume for a moment and measure again. Echo
	// follows the volume down by an order of magnitude; a person does not. Comparing the level
	// during the dip with the level before it settles it, with no manual calibration and no
	// wait for recognized words (Web Speech needs 0.5 to 1.5 s for its first word, longer than a
	// short "stop", which is why the old version could never be interrupted).
	static BARGE_SAN = 0.045; // absolute floor of the suspicion threshold (0..1)
	static NHA_GAIN = 0.12; // the dip: 12% volume
	static NHA_TICKS = 4; // probe for 4 ticks of 100 ms
	static NHA_MIN_HIT = 2; // 2 loud ticks during the dip = a real person
	static DIP_KEEP_RATIO = 0.45; // keeping over 45% of the pre-dip level is not echo
	static DIP_QUIET_FLOOR = 0.02; // below this the room is quiet, nothing to catch

	// How many seconds a chunk may stand still before it counts as STALLED (see _canhTreo).
	static TREO_CHUA_PHAT = 12; // no sound yet: be generous with slow networks
	static TREO_DANG_PHAT = 6; // was playing and froze: the stream broke, cut sooner

	// Callbacks taken from the constructor options; each defaults to a function doing nothing.
	static CALLBACKS = [
		'onTranscript',
		'onInterim',
		'onStart',
		'onEnd',
		'onError',
		'onTranscribing',
		'onTranscriptSuggestion',
		'onPlaybackError',
	];

	// Were the samples taken during a dip a HUMAN voice? Pure, no DOM, so node can test it:
	// speaker echo shrinks with the volume, a voice keeps its level.
	static laNguoiThat(preLevel, samples) {
		const bar = Math.max((preLevel || 0) * NaotaVoice.DIP_KEEP_RATIO, NaotaVoice.DIP_QUIET_FLOOR);
		const loud = (samples || []).filter((level) => level > bar).length;
		return loud >= NaotaVoice.NHA_MIN_HIT;
	}

	constructor(opts = {}) {
		Object.assign(this, {
			lang: opts.lang || 'vi-VN',
			inputOnly: Boolean(opts.inputOnly),
			// Listening in "auto" pins no language, yet this.lang still holds the last concrete
			// code: the mouth needs one (see setRecognitionLang).
			langAuto: false,
			preserveTranscript: Boolean(opts.preserveTranscript),
		});
		// Callbacks the page may pass; a missing one does nothing.
		for (const hook of NaotaVoice.CALLBACKS) this[hook] = opts[hook] || (() => {});
		Object.assign(this, {
			_transcriptEpoch: 0, // bumped by cancelListening: older transcripts are dropped
			_pendingTranscripts: 0,
			_pendingEarCommits: 0, // commitWithEar calls still waiting for the ear
			_uploadAborts: new Set(),
			_sttDelivery: Promise.resolve(), // keeps transcripts in the order they were spoken
			_micGeneration: 0,
			_speechGeneration: 0,
			_frozenText: '',
			_captureEndWaiters: new Set(),
			recognition: null,
			synth: window.speechSynthesis,
			isListening: false,
		});
		// Every page load starts with reading aloud OFF and does not remember the last choice: a
		// page that starts talking on its own is a surprise nobody wants. Only switching the MIC
		// on turns reading on, and only for this page session (quick-settings.js calls
		// window.NaotaTts.set along with the mic).
		Object.assign(this, {
			ttsEnabled: false,
			vietnameseVoice: null,
			// Edge TTS on the server; null means use the browser voice.
			ttsBackend: opts.ttsBackend || '/tts',
			// UI labels: Hoai My (female) | Nam Minh (male) | 5 multilingual voices (Ava, Emma,
			// Andrew, Brian, William).
			ttsVoice: opts.ttsVoice || 'en-US-EmmaMultilingualNeural',
			ttsRate: opts.ttsRate || '+5%',
			currentAudio: null,
			ttsQueue: [],
			speechQueue: [], // texts read back to back (progress lines, then the answer)
			isPlaying: false,
			_resumeAfterTTS: false, // the mic was open when speech began: reopen it afterwards
			_reopenTimer: null,
		});

		// ---- Voice V1 (voice-call-spec appendix A1): hooks for the voice-turn.js director ----
		// This file only owns the EAR and the MOUTH. The rules ("how long to wait before sending,
		// may the user interrupt") live in the director, which app.js wires in here. Unwired, the
		// old behaviour stays: fixed silenceMs, and a barge-in stops speech at once.
		this.endpointDelay = opts.endpointDelay || null; // (text) -> ms of silence before sending
		// Set by the adaptive controller, which then owns the commit: the end of a capture only
		// rolls over into a new session.
		this.managedEndpoint = false;
		this.onBargeStart = opts.onBargeStart || null; // SUSPECTED interruption (old path: pause, wait for words)
		this.onBargeConfirm = opts.onBargeConfirm || null; // CONFIRMED a real person (after the dip): stop
		this.onSpeakStart = opts.onSpeakStart || null; // sound starts
		this.onSpeakEnd = opts.onSpeakEnd || null; // queue drained or stopped
		this.onSlow = opts.onSlow || null; // (bool) a TTS chunk takes too long to arrive
		this.bargeEnabled = true; // the "interrupt by voice" switch
		this.handsFree = false; // app.js sets it during a voice conversation
		// Two 100 ms ticks are enough to SUSPECT, because suspicion only leads to a 400 ms dip and
		// no longer to a full stop. A cough or a cup set down dies during the dip and cannot cut
		// a sentence, while a short "stop" still lands inside the probe window. The old version
		// needed 5 ticks because crossing the line meant going silent right away.
		this.bargeMinTicks = 2;
		// The room's echo level, LEARNED sentence by sentence and remembered across page loads.
		// Capped at 0.3 so a junk value in localStorage cannot kill barge-in for good.
		this._echoFloor = Math.min(0.3, parseFloat(localStorage.getItem('naota.nenVong')) || 0);
		Object.assign(this, {
			_dangNha: false, // a probing dip is running
			_dipTimer: null,
			_paused: false, // PAUSED because an interruption is suspected
			_finishedChunks: [], // chunks fully played in this reading
		});
		// ---- Voice V3: count the WORDS already spoken so the bubble reveals text with the voice ----
		// Unlike _finishedChunks (reset per reading) this only resets when app.js opens a new chat
		// turn, so a model slower than the speaker (queue empties, then refills) keeps counting.
		// Progress lines and background notices read with opts.uncounted do not count, since they
		// are not part of the answer.
		Object.assign(this, { _wordsDone: 0, _countThis: true, _uncounted: [] });

		// ---- Voice V2: transcription on the server (voice-call-spec appendix A4) ----
		// Web Speech still gives the live words and the end of the sentence; meanwhile a
		// MediaRecorder captures the audio, and at the end of the sentence the file goes to /stt
		// and the server's text REPLACES Chrome's. If the server fails, Chrome's text stays.
		// onTranscript is wrapped here so the recognizer's onend needs to know nothing about it.
		Object.assign(this, {
			sttUpload: false, // app.js sets it when stt_provider = groq
			sttUrl: '/stt',
			sttSession: null, // app.js: () => id of the open chat, so that chat's ear is used
			_rec: null,
			_recordingParts: [],
		});
		const toPage = this.onTranscript;
		this.onTranscript = (said) => this._gateTranscript(said, opts, toPage);

		// Level analysis for the glow that follows the sound.
		Object.assign(this, {
			audioCtx: null,
			outAnalyser: null, // what Naota says (TTS)
			inAnalyser: null, // the mic (while listening)
			micStream: null,
			_spectrum: new Uint8Array(64),
		});

		this._buildRecognizer();
		if (!opts.inputOnly) this._pickBrowserVoice();
	}

	// Every finished utterance passes here before it reaches the page. The page's gate
	// (opts.acceptTranscript, read at call time) judges the raw words first, before any upload,
	// send or save.
	_gateTranscript(said, opts, toPage) {
		const accept = opts.acceptTranscript;
		if (!accept || accept(said)) return void this._quaStt(said, toPage);
		// Web Speech often mishears the wake name, so the gate may refuse by mistake. With an ear
		// on and an opening that at least LOOKS like the name, the ear's words get a second
		// judgement; anything else (a TV in the room) is dropped before any upload.
		const maybeName = this.sttUpload && opts.wakeCandidate && opts.wakeCandidate(said);
		if (!maybeName) return void this._dropRecording();
		const judgeAgain = (heard) => opts.acceptTranscript(heard) && toPage(heard);
		this._quaStt(said, judgeAgain);
	}

	// Throw the running recording away; nobody waits for it.
	_dropRecording() {
		this._stopRecorder().catch(() => {});
	}

	_ensureCtx() {
		let graph = this.audioCtx;
		if (!graph) {
			const AudioCtor = window.AudioContext || window.webkitAudioContext;
			graph = this.audioCtx = new AudioCtor();
			// Once it runs, speech is routed through this context, so it takes the chosen speaker.
			NaotaVoice.toSpeaker(graph);
		}
		if (graph.state === 'suspended') graph.resume();
		return graph;
	}

	async _startMicMeter() {
		// Wake-only recognition needs neither a second capture nor a TTS graph.
		if (this.inputOnly) return;
		const askedIn = this._micGeneration;
		try {
			const graph = this._ensureCtx();
			let stream = this.micStream;
			if (!stream) {
				stream = await NaotaVoice._openMic();
				// The permission prompt can keep that await waiting for a click. If the mic was
				// given back meanwhile, or a PHONE is listening again (only one capture may hold
				// its mic, see _nhaMicStream), this stream is returned at once; the next reading
				// asks again.
				const outdated = askedIn !== this._micGeneration;
				if (outdated || (this._laDiDong() && (this.isListening || this._starting))) {
					NaotaVoice._stopTracks(stream);
					return;
				}
				this.micStream = stream;
			}
			if (!this.inAnalyser) {
				const input = graph.createMediaStreamSource(stream);
				const analyser = graph.createAnalyser();
				analyser.fftSize = 128;
				input.connect(analyser);
				this._micNode = input;
				this.inAnalyser = analyser;
			}
		} catch (e) {
			// no meter: the glow and barge-in simply stay off
		}
		this._startRecorder(); // Voice V2: with a mic stream, record for the server ear (if on)
	}

	// The mic picked in Settings > Voice (audio-devices.js), or the default one. Echo cancelling
	// and noise suppression keep it from hearing the TTS voice (no self-trigger, no doubled
	// speech).
	static _openMic() {
		const constraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
		const picker = window.NaotaAudioDevices;
		if (picker) return picker.getMic(constraints);
		return navigator.mediaDevices.getUserMedia({ audio: constraints });
	}

	static _stopTracks(stream) {
		let tracks = [];
		try {
			if (stream.getTracks) tracks = stream.getTracks();
		} catch (e) {}
		for (const track of tracks) {
			try {
				track.stop();
			} catch (e) {}
		}
	}

	// ---- Voice V2: record next to Web Speech, send to the server at the end of a sentence ----
	_startRecorder() {
		const capturing = this.isListening || this._starting;
		if (!this.sttUpload || !this.micStream || !capturing) return;
		if (this._rec && this._rec.state === 'recording') return;
		if (typeof MediaRecorder === 'undefined') return;
		// A recorder that cannot be built or started leaves no recorder at all.
		let made = null;
		try {
			const opus = 'audio/webm;codecs=opus';
			const canOpus = MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(opus);
			const recorder = new MediaRecorder(this.micStream, canOpus ? { mimeType: opus } : {});
			const parts = [];
			this._recordingParts = parts;
			// stop() hands over the LAST part before onstop; it still belongs to this recorder even
			// when a new turn has started.
			recorder.ondataavailable = (e) => {
				if (e.data && e.data.size) parts.push(e.data);
			};
			this._recComplete = !this._recognizerOpened;
			recorder.start(250);
			made = recorder;
		} catch (e) {}
		this._rec = made;
	}

	// Stop recording and resolve with a Blob (null when nothing was captured).
	_stopRecorder() {
		const active = this._rec;
		this._rec = null;
		if (!active || active.state === 'inactive') return Promise.resolve(null);
		const pieces = this._recordingParts;
		this._recordingParts = [];
		const asBlob = () =>
			pieces.length ? new Blob(pieces, { type: active.mimeType || 'audio/webm' }) : null;
		return new Promise((done) => {
			// stop() still hands over the last piece before onstop fires.
			active.onstop = () => done(asBlob());
			try {
				active.stop();
			} catch (e) {
				done(null);
			}
		});
	}

	// The settings that decide whether and where a sentence goes to the ear, read at commit
	// time so a later turn cannot change them behind an await.
	_earSettings() {
		return {
			upload: this.sttUpload,
			whole: this._recComplete,
			lang: this.langAuto ? 'auto' : this.lang,
			url: this.sttUrl,
		};
	}

	_quaStt(text, cb) {
		const turn = this._transcriptEpoch;
		const ear = this._earSettings();
		const current = () => turn === this._transcriptEpoch;
		this._earWork('_pendingTranscripts', 1);
		// A recording that started before the first word covers the whole sentence; only that
		// one may replace the draft.
		const heard = this._stopRecorder().then((blob) =>
			current() && ear.upload && ear.whole ? this._askEar(blob, text, ear.lang, ear.url) : text,
		);
		const handOver = async () => {
			const committed = await heard;
			if (!current()) return;
			// The dashboard already shows what the user said. Another recognizer may suggest a
			// different reading, but it never swaps the user's words silently.
			if (this.preserveTranscript && committed !== text) this.onTranscriptSuggestion(committed);
			cb(this.preserveTranscript ? text : committed);
		};
		// Chained after the previous sentence, so transcripts reach the page in spoken order.
		this._sttDelivery = this._sttDelivery
			.catch(() => {})
			.then(handOver)
			.finally(() => {
				if (current()) this._earWork('_pendingTranscripts', -1);
			});
		return this._sttDelivery;
	}

	// Send one sentence's recording to the ear (POST /stt) and resolve with the committed text.
	// Errors, more than 8 seconds or a too-short recording fall back to the draft. Shared by the
	// normal commit (_quaStt) and commitWithEar.
	async _askEar(blob, text, lang, url) {
		const tooShort = !blob || blob.size < 2000; // under ~2 KB there is nothing to hear
		if (tooShort) return text;
		const canceller = new AbortController();
		this._uploadAborts.add(canceller);
		const deadline = setTimeout(() => canceller.abort(), 8000);
		try {
			const kind = blob.type;
			let extension = 'webm';
			if (kind.includes('mp4')) extension = 'm4a';
			else if (kind.includes('ogg')) extension = 'ogg';
			const body = new FormData();
			body.append('file', blob, `voice.${extension}`);
			body.append('lang', lang);
			// The Web Speech draft travels along. When the ear INVENTS a closing line (audio that
			// lost words) the server answers ok=false and the draft wins (stt.khop_ban_nhap).
			body.append('draft', text);
			const chat = this._sttChatId();
			if (chat) body.append('session', chat);
			const response = await fetch(url || this.sttUrl, {
				method: 'POST',
				body,
				signal: canceller.signal,
			});
			const result = await response.json();
			const spoken = result ? String(result.text || '').trim() : '';
			const usable = response.ok && result && result.ok && spoken;
			return usable ? String(result.text).trim() : text;
		} catch (e) {
			return text; // offline, timed out or garbled: keep the draft
		} finally {
			clearTimeout(deadline);
			this._uploadAborts.delete(canceller);
		}
	}

	// Id of the open chat for the ear ('' when unknown), so that chat's model does the hearing.
	_sttChatId() {
		try {
			return typeof this.sttSession === 'function' ? String(this.sttSession() || '') : '';
		} catch (e) {
			return '';
		}
	}

	// Natural mode (voice-adaptive-ui.js) decides the end of a sentence itself and then CANCELS
	// recognition. That used to cancel the recording too, so the sentence never reached the ear.
	// Here the recording is taken out BEFORE cancelling and handed to the ear; the result is a
	// Promise of the committed text, or of the draft when there is no ear.
	commitWithEar(text) {
		const ear = this._earSettings();
		const recording = this._stopRecorder();
		this.cancelListening();
		const keepDraft = () => text;
		if (!ear.upload || !ear.whole) return recording.then(keepDraft, keepDraft);
		this._earWork('_pendingEarCommits', 1);
		return recording
			.then((blob) => this._askEar(blob, text, ear.lang, ear.url), keepDraft)
			.finally(() => this._earWork('_pendingEarCommits', -1));
	}

	get isTranscribing() {
		return this._pendingTranscripts + this._pendingEarCommits > 0;
	}

	// One sentence more (+1) or less (-1) in the given ear counter, then tell the page whether
	// any is still being transcribed.
	_earWork(counter, step) {
		this[counter] += step;
		this.onTranscribing(this.isTranscribing);
	}

	_meanLevel(analyser, scale) {
		const bins = this._spectrum;
		analyser.getByteFrequencyData(bins);
		let sum = 0;
		for (const bin of bins) sum += bin;
		return Math.min(1, sum / bins.length / scale);
	}

	// Mic loudness 0..1, only while the session listens.
	getInputLevel() {
		const mic = this.inAnalyser;
		if (!mic || !this.isListening) return 0;
		return this._meanLevel(mic, 200);
	}

	// Loudness 0..1 of what Naota is saying.
	getOutputLevel() {
		const speech = this.outAnalyser;
		return speech ? this._meanLevel(speech, 180) : 0;
	}

	// The louder side drives the glow.
	getLevel() {
		const heard = this.getInputLevel();
		return Math.max(heard, this.getOutputLevel());
	}

	_buildRecognizer() {
		const SpeechCtor = NaotaVoice._speechCtor();
		if (!SpeechCtor) {
			console.warn('This browser does not support SpeechRecognition. Use Chrome or Edge.');
			return;
		}
		const rec = (this.recognition = new SpeechCtor());
		// Web Speech takes one language per session. When the server ear detects the language,
		// Vietnamese is the browser's fallback; an empty lang could silently pick another locale.
		rec.lang = this.lang;
		rec.continuous = true; // keep listening, do not stop mid-sentence
		// iPhone/iPad: WebKit cannot listen continuously. With continuous=true it enters a
		// "recording" session that never ends a sentence, and onend restarting it only stretches
		// it, so switching the mic on turned into a voice recorder. On iOS each utterance is one
		// session: speak -> send -> the hands-free loop in app.js reopens after Naota reads.
		if (this._laIOS()) rec.continuous = false;
		rec.interimResults = true;
		rec.maxAlternatives = 1;

		Object.assign(this, {
			accumulatedTranscript: '',
			_committed: '', // words heard in earlier sessions of the SAME utterance
			_duoiTam: '', // the interim (not final) tail of the last onresult
			_batDauLuot: 0, // when this utterance's first word came (TRAN_LUOT_MS ceiling)
			userStopped: false, // stopped on purpose by the user
			silenceMs: 1500, // silence that sends on its own
			_silenceTimer: null,
			_starting: false, // start() called, onstart not seen yet
			_stopPending: false, // a stop came in while the session was still opening
			_deadMicError: '', // a mic error no retry can fix (FATAL_MIC_ERRORS)
		});

		rec.onstart = () => this._onRecognizerStart();
		rec.onresult = (event) => this._onRecognizerResult(event);
		rec.onerror = (event) => this._onRecognizerError(event);
		rec.onend = () => this._onRecognizerEnd();
	}

	_onRecognizerStart() {
		this._starting = false;
		Object.assign(this, {
			isListening: true,
			userStopped: false,
			accumulatedTranscript: '',
			_duoiTam: '',
		});
		// A stop that arrived BEFORE the session opened (Space pressed and released very fast,
		// mic button hit twice): isListening was still false, so stopListening() could stop
		// nothing, the mic stayed OPEN for good and onend kept restarting it. The user thought it
		// was off while Naota still listened, and room music or TV was transcribed and SENT as
		// their message. The debt is paid here: close the session the moment it opens, keep no
		// words, send nothing.
		if (this._stopPending) {
			// userStopped also keeps onend from restarting it.
			Object.assign(this, { _stopPending: false });
			this.userStopped = true;
			try {
				this.recognition.abort();
			} catch (e) {}
			return;
		}
		this.onStart();
	}

	_onRecognizerResult(event) {
		// While TTS plays, DROP every result: it is the mic hearing Naota's own voice
		// (SpeechRecognition captures on its own, WITHOUT the echo cancelling of the level meter
		// stream), not the user. Unblocked, Naota's voice was typed into the chat and sent.
		const hearingSelf = this.isSpeaking() && !this._awaitingFirstAudio;
		if (hearingSelf || this._discardRecognition || (this._stopping && this._frozenText)) return;
		// REBUILD from ALL of event.results each time, never accumulate across events. The old
		// `accumulated += final` from resultIndex on was fine on desktop Chrome, which delivers one
		// piece at a time, but on Android resultIndex often stays at 0 and every "final" holds the
		// WHOLE sentence so far, so accumulating copied it again on every event ("Ok" + "Ok co" +
		// "Ok co ve" ...): a page-long message. results is a full snapshot of the session, so
		// reading it from 0 is always right; what earlier sessions heard (Chrome closed, we
		// reopened) is kept in _committed.
		// Pieces are joined with ghepManh, not `+=`: Android delivers several pieces in one event
		// and a later piece is usually a LONGER version of the previous one (same sentence, more
		// words), not the next part. Plain concatenation repeated the sentence for every piece.
		// ghepManh REPLACES when the new piece covers what is there and appends only real new text.
		let finalPart = '';
		let livePart = '';
		for (const result of Array.from(event.results)) {
			const words = (result[0] || {}).transcript || '';
			if (result.isFinal) finalPart = NaotaVoice.ghepManh(finalPart, words);
			else livePart = NaotaVoice.ghepManh(livePart, words);
		}
		this.accumulatedTranscript = this._ghepChuyenBien(finalPart.trim());
		// Remember the INTERIM tail of the last event. WebKit on iOS often delivers only interim
		// words and ends the session without ever marking a final (especially after many
		// open/close cycles), so an onend that looked only at accumulatedTranscript lost a
		// sentence that was already on screen: pale orange words that vanished instead of reaching
		// the chat. Desktop Chrome marks final before onend, so this tail is empty there.
		this._duoiTam = livePart.trim();
		// Show the user everything so far plus what is being heard right now.
		const display = NaotaVoice.ghepDuoiTam(this.accumulatedTranscript, livePart);
		if (!display) return;
		this.onInterim(display);
		clearTimeout(this._silenceTimer);
		this._batDauLuot = this._batDauLuot || Date.now(); // the turn's first word starts its clock
		if (this.managedEndpoint) return void this._rollOverIfLong();
		// CEILING FOR ONE UTTERANCE. The silence timer is re-armed on EVERY interim piece, so TV
		// or two people chatting in the room keep it from ever firing: words pile into one giant
		// turn and Naota looks deaf the whole time (a page-long turn mixed with TV, the real
		// question only at the end). Past the ceiling, commit NOW instead of re-arming: each
		// 30-second piece then goes through the noise gate of the voice brain and is dropped
		// unless it speaks to Naota, and a real question is answered within half a minute.
		if (Date.now() - this._batDauLuot >= NaotaVoice.TRAN_LUOT_MS) return this.stopListening();
		// Re-arm the silence timer: more talk postpones, enough silence sends. With a director
		// the delay depends on the sentence (ending on a conjunction waits longer).
		this._silenceTimer = setTimeout(() => this.stopListening(), this._silenceFor(display));
	}

	// How long a pause must last before this text is sent; a director may lengthen it.
	_silenceFor(display) {
		const fallback = this.silenceMs;
		try {
			return (this.endpointDelay && this.endpointDelay(display)) || fallback;
		} catch (e) {
			return fallback;
		}
	}

	// Managed calls own the commit, so a long turn is only rolled over into a fresh session.
	_rollOverIfLong() {
		const now = Date.now();
		if (now - this._batDauLuot < NaotaVoice.TRAN_LUOT_MS || this.userStopped) return;
		this._batDauLuot = now;
		try {
			this.recognition.stop();
		} catch (e) {
			this.onError('rollover-failed');
		}
	}

	_onRecognizerError(event) {
		this._starting = false;
		const code = event.error;
		// 'no-speech' and 'aborted' are not real errors: the session restarts on its own.
		if (NaotaVoice.HARMLESS_MIC_ERRORS.includes(code)) return;
		// These three NEVER fix themselves on retry: permission refused, speech service blocked,
		// or no mic. Without settling it here the loop could not be escaped, and it happened for
		// real: onend saw userStopped still false and reopened; the new session failed with
		// 'not-allowed'; app.js alerted again. alert() BLOCKS, so after OK the next round fired
		// at once and the page could not be clicked any more. Setting userStopped closes the
		// restart branch in onend instead of merely remembering the error.
		const fatal = NaotaVoice.FATAL_MIC_ERRORS.includes(code);
		const settled = fatal ? { _deadMicError: code, userStopped: true } : {};
		Object.assign(this, { isListening: false, ...settled });
		this.onError(code);
	}

	_onRecognizerEnd() {
		this._starting = false;
		this._stopping = false;
		// Not stopped by the user: restart to keep the session alive while they pause to think.
		// Not on iOS, where the end of a session is the end of one sentence: send it (see
		// continuous above).
		const keepAlive = !this.userStopped && !this._deadMicError;
		if (keepAlive && (!this._laIOS() || this.managedEndpoint)) {
			if (this._continueUtterance()) return;
		}
		Object.assign(this, { isListening: false, _recognizerOpened: false });
		this._releaseCaptureWaiters();
		clearTimeout(this._silenceTimer);
		// Send everything gathered now that the user stopped. An interim tail never marked final
		// is added (iOS never marks it; Chrome rarely misses one) with the same de-duplicating
		// join as _committed, so a final that already covers the tail is not added twice.
		const finalText = NaotaVoice.ghepDuoiTam(
			this.accumulatedTranscript || this._committed,
			this._duoiTam,
		);
		this._frozenText = '';
		this._committed = '';
		this._duoiTam = '';
		this._batDauLuot = 0; // this utterance is closed: the ceiling restarts with the next one
		if (finalText) this.onTranscript(finalText);
		else this._dropRecording();
		this.onEnd();
	}

	// The session closed by itself mid-utterance: open a new one for the same utterance. True
	// when onend has nothing left to do (reopened, or a managed call reported the failure).
	_continueUtterance() {
		try {
			// A new session starts event.results from empty. Fold what was heard into _committed
			// first (the uncommitted tail too), or onstart wipes it and the first half of the
			// sentence disappears.
			const heard = this.accumulatedTranscript || this._committed;
			Object.assign(this, {
				_committed: NaotaVoice.ghepDuoiTam(heard, this._duoiTam),
				_duoiTam: '',
			});
			this._noteSwitch();
			this._starting = true;
			this.recognition.start();
			return true;
		} catch (e) {
			this._starting = false;
		}
		if (!this.managedEndpoint) return false;
		this.isListening = false;
		this.onError('restart-failed');
		this.onEnd();
		return true;
	}

	// Note when the recognizer was last told to open or close (see _recognizerWedged).
	_noteSwitch() {
		this._chuyenLuc = Date.now();
	}

	_releaseCaptureWaiters() {
		for (const finish of this._captureEndWaiters) finish(true);
	}

	// Join what earlier sessions committed with this session's final text. Android sometimes
	// delivers a final that is a LONGER version of the previous final (same sentence, more
	// words), so a new sentence that starts with the old one replaces it instead of being
	// appended: that is how "Ok co ve" does not become "Ok Ok co ve".
	_ghepChuyenBien(finalNay) {
		const before = (this._committed || '').trim();
		const now = (finalNay || '').trim();
		if (!now || before.endsWith(now)) return before;
		if (!before || now.startsWith(before)) return now;
		// the new session may deliver a CORRECTED version of what was committed
		const corrected = NaotaVoice.ghepSua(before, now);
		return corrected !== null ? corrected : `${before} ${now}`.trim();
	}

	// Compare without case and without trailing punctuation.
	static _plain(text) {
		const lower = text.toLowerCase();
		return lower.replace(/[.,!?;:…]+$/, '').trim();
	}

	// Add ONE piece of event.results to the text being built within ONE onresult event. Pure so
	// node can test it. Three moves, ignoring case and trailing punctuation:
	//   - the piece starts with all of the current text: it is a longer version, REPLACE (an
	//     exact match included);
	//   - a multi-word piece already sits at the end of the text: already copied, SKIP;
	//   - anything else is genuinely new: append.
	// A one-word piece that repeats the end is still appended, since people do repeat words.
	static ghepManh(daCo, manh) {
		const have = String(daCo || '').trim();
		const piece = String(manh || '').trim();
		if (!piece) return have;
		if (!have) return piece;
		const haveKey = NaotaVoice._plain(have);
		const pieceKey = NaotaVoice._plain(piece);
		if (pieceKey.startsWith(haveKey)) return piece;
		if (haveKey.endsWith(pieceKey) && /\s/.test(pieceKey)) return have;
		const corrected = NaotaVoice.ghepSua(have, piece);
		return corrected !== null ? corrected : have + ' ' + piece;
	}

	// Share of words two lists have in common (longest common subsequence), 0..1.
	static _overlap(left, right) {
		let previous = new Array(right.length + 1).fill(0);
		for (let row = 1; row <= left.length; row++) {
			const current = [0];
			for (let col = 1; col <= right.length; col++) {
				current[col] =
					left[row - 1] === right[col - 1]
						? previous[col - 1] + 1
						: Math.max(previous[col], current[col - 1]);
			}
			previous = current;
		}
		return (2 * previous[right.length]) / (left.length + right.length);
	}

	// Is the piece a CORRECTED version of the end of the current text? If so return the text
	// with that end replaced by the piece, otherwise null. Pure so node can test it.
	// Why: Android Chrome does not only EXTEND a sentence between pieces, it REVISES it:
	// "tim hieu cho anh Ford plat for" -> "tim hieu cho anh ford plat" (shorter, other case)
	// -> "... ford plat form". The prefix rule of ghepManh misses that, so the user got five
	// copies of one sentence in a row (Android tablet).
	// It is a revision when the piece (3+ words) starts with the SAME word that opens some
	// tail of the text, and the two differ only in their LAST word, or share at least 80% of
	// their words. Two genuinely different sentences ("xem bao cao doanh thu" then "xem bao cao
	// chi phi": two words differ, 71% alike) are still appended.
	static ghepSua(daCo, manh) {
		const text = String(daCo || '').trim();
		const piece = String(manh || '').trim();
		const textWords = text.match(/\S+/g) || [];
		const pieceWords = piece.match(/\S+/g) || [];
		if (pieceWords.length < 3 || !textWords.length) return null;
		const bare = (word) => word.toLowerCase().replace(/^[("'“‘]+|[.,!?;:…)"'”’]+$/g, '');
		const a = textWords.map(bare);
		const b = pieceWords.map(bare);
		const firstTry = Math.max(0, a.length - b.length - 3);
		for (let start = firstTry; start < a.length; start++) {
			if (a[start] !== b[0]) continue;
			const tail = a.slice(start);
			let same = 0;
			while (same < tail.length && same < b.length && tail[same] === b[same]) same++;
			const lastWordOnly = same >= 3 && same >= tail.length - 1;
			if (!lastWordOnly && NaotaVoice._overlap(tail, b) < 0.8) continue;
			// character offset where word number `start` begins in the original text
			const wordRe = /\S+/g;
			let offset = 0;
			for (let k = 0; k <= start; k++) offset = wordRe.exec(text).index;
			const head = text.slice(0, offset).trim();
			return head ? head + ' ' + piece : piece;
		}
		return null;
	}

	// Add the INTERIM (not final) tail to the committed text when a session ends. Pure so node
	// can test it. Case and trailing punctuation are ignored, because Chrome often turns
	// "xem doanh thu" into "Xem doanh thu." when it marks the final: same sentence, must not be
	// joined twice.
	static ghepDuoiTam(daChot, duoi) {
		const done = String(daChot || '').trim();
		const tail = String(duoi || '').trim();
		if (!tail) return done;
		if (!done) return tail;
		const doneKey = NaotaVoice._plain(done);
		const tailKey = NaotaVoice._plain(tail);
		const grows = tailKey.startsWith(doneKey);
		if (grows || doneKey.endsWith(tailKey)) {
			return grows && tailKey.length > doneKey.length ? tail : done;
		}
		const corrected = NaotaVoice.ghepSua(done, tail);
		return corrected !== null ? corrected : `${done} ${tail}`.trim();
	}

	// Is the mic broken for good? Callers use it to turn hands-free OFF instead of retrying.
	micHong() {
		return this._deadMicError;
	}

	// iPhone, iPad or iPod; an iPad asking for the desktop site says MacIntel with touch points.
	// Worked out once per page.
	_laIOS() {
		return this._iosCache ?? (this._iosCache = NaotaVoice._appleTouch(navigator));
	}

	static _appleTouch(nav) {
		const iPadAsMac = nav.platform === 'MacIntel' && (nav.maxTouchPoints || 0) > 1;
		return /iP(hone|ad|od)/.test(nav.userAgent || '') || iPadAsMac;
	}

	// A PHONE (Android or iOS). It matters because a phone lets only ONE thing capture the mic
	// at a time, see _nhaMicStream.
	_laDiDong() {
		if (this._mobileCache === undefined) {
			const android = /Android/i.test(navigator.userAgent || '');
			this._mobileCache = this._laIOS() || android;
		}
		return this._mobileCache;
	}

	// GIVE the mic back: stop the tracks, drop the meter and the recorder.
	// Why it exists: the page captures the mic twice over. One capture is the getUserMedia
	// stream (glow meter, barge-in, server recording); the other is SpeechRecognition, which
	// holds a stream of its OWN without echo cancelling (hence recognition pauses while TTS
	// reads). A desktop happily runs both. A PHONE does not: the first to grab the mic wins and
	// the other hears nothing.
	// Before, the getUserMedia stream was opened just ahead of recognition.start() and then KEPT
	// for the life of the page, tracks never stopped. On a phone that meant:
	//   - first visit, permission not granted yet: getUserMedia waits for the click, recognition
	//     gets the mic first, and exactly ONE turn is heard;
	//   - after it the stream still holds the mic, so the next turn's recognition is deaf;
	//   - after a reload permission is granted, getUserMedia answers at once and wins the race:
	//     deaf from the first turn ("after a refresh it hears nothing");
	//   - resetting permission brings the prompt and its delay back, so one more turn is heard
	//     ("I have to reset permission to make it listen again").
	// Three symptoms of one race between two capture paths.
	// The fix: while LISTENING on a phone, only SpeechRecognition holds the mic. The
	// getUserMedia stream lives only while Naota READS, when recognition is aborted anyway (see
	// _muteRecognition), so barge-in keeps working. The phone gives up the glow that follows the
	// user's voice and the server recording, decoration and an option, in exchange for a mic
	// that works.
	_nhaMicStream() {
		this._micGeneration++; // a getUserMedia still pending hands its stream straight back
		this._dropRecording();
		const node = this._micNode;
		try {
			if (node) node.disconnect();
		} catch (e) {}
		const held = this.micStream;
		Object.assign(this, { _micNode: null, micStream: null, inAnalyser: null });
		if (held) NaotaVoice._stopTracks(held);
	}

	// iOS only plays sound started by a user GESTURE, and every `new Audio()` is a fresh element
	// that is not "unlocked" yet. The old code made a new Audio per chunk plus one for preload,
	// so on iPhone the first chunk played and the rest were blocked or late: halting speech
	// cut mid-sentence. Fix: ONE reused Audio element, unlocked inside the mic-button gesture
	// with a silent WAV, and afterwards only its src changes.
	_moKhoaAudioIOS() {
		if (!this._laIOS() || this._iosUnlocked || this._iosUnlockBusy) return;
		const element = this._iosAudio || new Audio();
		element.setAttribute('playsinline', '');
		// 10 ms of real silence (a PCM WAV with 80 zero samples), not a WAV whose data is empty.
		element.src =
			'data:audio/wav;base64,UklGRsQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0Ya' +
			'A'.repeat(218);
		this._iosAudio = element;
		this._iosUnlockBusy = true;
		const unlockedIs = (value) => () => {
			this._iosUnlocked = value;
		};
		element
			.play()
			.then(unlockedIs(true), unlockedIs(false))
			.finally(() => {
				this._iosUnlockBusy = false;
			});
	}

	// Best Vietnamese browser voice for the fallback path: Google's vi-VN, any vi-VN, any vi.
	static BROWSER_VOICE_ORDER = [
		(voice) => voice.lang === 'vi-VN' && voice.name.includes('Google'),
		(voice) => voice.lang === 'vi-VN',
		(voice) => voice.lang.startsWith('vi'),
	];

	_pickBrowserVoice() {
		const pick = () => {
			const installed = this.synth.getVoices();
			let best = null;
			for (const fits of NaotaVoice.BROWSER_VOICE_ORDER) {
				best = installed.find(fits) || null;
				if (best) break;
			}
			this.vietnameseVoice = best;
		};
		pick();
		if (this.synth.onvoiceschanged !== undefined) this.synth.onvoiceschanged = pick;
	}

	// `tuDong` = true: the machine calls (the hands-free keep-mic loop, reopening after TTS).
	// That path must NOT retry once the mic is dead for good: that is exactly where the loop
	// came from. A user pressing the mic button ALWAYS retries: they may just have granted
	// permission in the browser settings, and a button that does nothing is undiagnosable.
	// `giuTieng` = true: listen while audio is PAUSED on a suspected interruption (Voice V1).
	// Speech must not be killed here, since a false alarm has to resume playing.
	startListening(tuDong, giuTieng) {
		// Mic muted during a call (call bar): never listen until it is unmuted.
		if (this.muted) return;
		if (!this.recognition) return void this.onError('not-supported');
		if (this._recognizerWedged()) this._rebuildWedgedRecognizer();
		const busy = this.isListening || this._starting || this._stopping;
		if (busy || (tuDong && this.isTranscribing)) return;
		// A dead mic only blocks the machine; a press clears it and tries again.
		if (tuDong && this._deadMicError) return;
		this._deadMicError = '';
		// Listening on purpose cancels any pending reopen.
		if (!giuTieng) this._resumeAfterTTS = false;
		clearTimeout(this._reopenTimer);
		this._frozenText = '';
		// A NEW utterance: nothing carries over from the last one, and the ceiling restarts from
		// its first word.
		this._committed = '';
		this._batDauLuot = 0;
		// the user wants to talk: stop the voice that is reading
		if (!giuTieng) {
			this.synth.cancel();
			this.stopSpeaking();
		}
		if (!tuDong) this._moKhoaAudioIOS(); // iOS: unlock only inside the mic gesture
		// The previous session's stop debt is cleared here, not in _openRecognizer: a stop that
		// arrives while the first turn waits for the mic stream must survive for onstart to pay.
		Object.assign(this, {
			_starting: true,
			_recognizerOpened: false,
			_discardRecognition: false,
			_stopPending: false,
		});
		if (this._laDiDong()) {
			// Phone: GIVE the mic back before opening recognition, or the two capture paths fight
			// and recognition goes deaf (see _nhaMicStream). A desktop runs both, glow included.
			this._nhaMicStream();
			return void this._openRecognizer();
		}
		// FIRST turn after load with an uploading ear: wait for the mic stream before opening
		// recognition. Otherwise the recorder starts AFTER Web Speech, _recComplete is false and
		// the first sentence never reaches the ear. Only once: later turns find the stream ready.
		// A stop or cancel during the wait is paid by onstart (_stopPending) as usual.
		const awaitStream = this.sttUpload && !this.micStream && !this.inputOnly;
		// The meter drives the glow, plus the server recording when that is on.
		const meter = this._startMicMeter();
		if (awaitStream) return void meter.then(() => this._openRecognizer());
		this._openRecognizer();
	}

	_openRecognizer() {
		try {
			this._startRecorder(); // with a stream ready, record BEFORE SpeechRecognition starts
			this._recognizerOpened = true;
			this._noteSwitch();
			this.recognition.start();
		} catch (e) {
			// "InvalidStateError": the previous session is open or opening (the hands-free keep-mic
			// loop called again before the first onstart). That session is about to open, so
			// _starting must NOT drop: without it a later stop has nowhere to be recorded and the
			// mic sticks open again.
			if (!e || e.name !== 'InvalidStateError') this._starting = false;
			this.onError('start-failed: ' + e.message);
		}
	}

	stopListening() {
		// The user closed the mic: no reopening after TTS either.
		for (const timer of [this._silenceTimer, this._reopenTimer]) clearTimeout(timer);
		this._resumeAfterTTS = false;
		if (this._stopping) return;
		// Only text already on screen is frozen. Before any result, stop() may deliver the very
		// first final, and that one must still reach the conversation.
		const onScreen = this.accumulatedTranscript || this._committed;
		this._frozenText = NaotaVoice.ghepDuoiTam(onScreen, this._duoiTam);
		if (!this.recognition || !this.isListening) {
			// Still opening (start() called, no onstart yet): nothing to stop. Record the debt and
			// onstart closes the session right away. Without this branch the mic sticks open, see
			// _onRecognizerStart.
			if (this._starting) this._stopPending = true;
			return;
		}
		// Stopped on purpose, so onend does not restart it.
		Object.assign(this, { userStopped: true, _stopping: true });
		this._noteSwitch();
		try {
			this.recognition.stop();
		} catch (e) {
			this._stopping = false;
		}
	}

	// Leaving the session / switching mode / Escape: a pending result must not land in the new
	// conversation.
	waitForCaptureEnd() {
		const capturing = this.isListening || this._starting || this._stopping;
		if (!capturing) return Promise.resolve(true);
		let settle = null;
		const ended = new Promise((done) => (settle = done));
		// Two silent seconds used to resolve false, and the caller then hung up with "mic not
		// closed yet". A recognizer that will not close when told is wedged: rebuild it, which
		// releases the capture.
		const timer = setTimeout(() => this._rebuildWedgedRecognizer(), 2000);
		const finish = (ok) => {
			clearTimeout(timer);
			this._captureEndWaiters.delete(finish);
			settle(ok);
		};
		this._captureEndWaiters.add(finish);
		return ended;
	}

	// stopListening still COMMITS the sentence (Space released); cancelListening DROPS it and
	// releases the resources.
	cancelListening() {
		this._transcriptEpoch++; // transcripts still on their way are now stale
		for (const upload of this._uploadAborts) upload.abort();
		this._uploadAborts.clear();
		Object.assign(this, { _sttDelivery: Promise.resolve(), _pendingTranscripts: 0 });
		this._muteRecognition();
		Object.assign(this, {
			userStopped: true,
			_discardRecognition: true,
			_frozenText: '',
			accumulatedTranscript: '',
			_committed: '',
			_duoiTam: '',
			_resumeAfterTTS: false,
		});
		for (const timer of [this._reopenTimer, this._silenceTimer]) clearTimeout(timer);
		this._nhaMicStream();
		this.onInterim('');
		this.onTranscribing(false);
	}

	toggleListening() {
		return this.isListening ? this.stopListening() : this.startListening();
	}

	// Read NOW: cut what is being read, clear the queue, read this.
	// opts.force = read even when reading aloud is off (the "try this voice" button).
	speak(text, opts = {}) {
		this.stopSpeaking();
		this.enqueueSpeak(text, opts);
	}

	// Read NEXT: append to the queue WITHOUT cutting what is being read. Used for streamed
	// progress updates.
	enqueueSpeak(text, opts = {}) {
		// Reading aloud is off unless forced (the "try this voice" button).
		const allowed = this.ttsEnabled || opts.force;
		if (!allowed) return;
		const clean = this._cleanForTTS(text);
		// The same text twice in a row (a reconnecting socket replays an event, or the final
		// turn repeats the chunk just streamed) is read once.
		if (!clean || (clean === this._lastQueued && !opts.force)) return;
		this._lastQueued = clean;
		this.speechQueue.push(clean);
		if (opts.uncounted) this._uncounted.push(clean); // V3: not counted as spoken words
		// while the last chunk of the previous text plays, fetch this one already
		if (this.isPlaying) this._preloadNextQueued();
		else this._pumpQueue();
	}

	// Strip what should never be read aloud: markup, links, lists, tables, hidden blocks.
	_cleanForTTS(text) {
		// Naota's hidden blocks (<!-- NAOTA_... -->, even half-streamed) and an assistant's marker
		// lines (NAOTA_REACT, NAOTA_LESSON) are never read; the server strips them only after the
		// stream.
		return text
			.replace(/<!--[\s\S]*?(?:-->|$)/g, ' ')
			.replace(/^[ \t]*`?NAOTA_[A-Z_]+:.*$/gm, '')
			.replace(/```[\s\S]*?```/g, ' ') // code blocks
			.replace(/\*\*(.+?)\*\*/g, '$1')
			.replace(/\*(.+?)\*/g, '$1')
			.replace(/`(.+?)`/g, '$1')
			.replace(/!\[.*?\]\(.*?\)/g, '') // images
			.replace(/\[(.+?)\]\(.+?\)/g, '$1') // links keep their words
			.replace(/^#{1,6}\s+/gm, '') // headings
			.replace(/^\s*\d+[.)]\s+/gm, '') // numbered lists
			.replace(/^\s*[-*•]\s+/gm, '') // bullet lists
			.replace(/\s*[\u2014\u2013]\s*/g, ', ') // em/en dashes become commas (no stumbling)
			.replace(/\s*\|\s*/g, ', ') // markdown table cells
			.replace(/\n{2,}/g, '. ') // a new paragraph is a full stop
			.replace(/\n/g, ', ') // a line break is a comma: smooth, still a breath
			.replace(/\s*([,.])\s*([,.])/g, '$1') // collapse doubled marks (., ,. -> .)
			.replace(/\s{2,}/g, ' ')
			.trim();
	}

	// Fetch the audio of the NEXT queued text while the current one plays its last chunk, so it
	// starts right away. Preloading used to happen only inside one text, and between two texts
	// (two sentences streamed in a row) there was a full Edge TTS wait: it sounded chopped.
	_preloadNextQueued() {
		const blocked = this._laIOS() || this._preloaded || !this.ttsBackend;
		const chunks = this.ttsChunks;
		if (blocked || !chunks || this._chunkIndex !== chunks.length - 1) return;
		const [next] = this.speechQueue || [];
		const first = next && this._chunksFastFirst(next)[0];
		if (first) this._warmUp(this._chunkUrl(first, this._englishFlag(next)));
	}

	_warmUp(url) {
		const fetched = new Audio(url);
		fetched.preload = 'auto';
		try {
			fetched.load();
		} catch (e) {}
		this._preloaded = { url, audio: fetched };
	}

	// Take the next queued text and read it; an empty queue ends the reading.
	_pumpQueue() {
		if (!this.speechQueue || !this.speechQueue.length) {
			this._finishReading();
			return;
		}
		const starting = !this.isPlaying;
		if (starting) this._beginReading();
		this.isPlaying = true;
		if (!this._awaitingFirstAudio) this._enterSpeakingState();
		const next = this.speechQueue.shift();
		// V3: a text queued as `uncounted` (progress line, notice) adds no spoken words.
		const skipAt = this._uncounted.indexOf(next);
		this._countThis = skipAt < 0;
		if (!this._countThis) this._uncounted.splice(skipAt, 1);
		// Edge TTS on the server (a real Vietnamese voice), else the browser's own speech.
		if (this.ttsBackend) this._speakWithServer(next);
		else this._speakBrowser(next);
	}

	// Call a page hook, ignoring whatever it throws: a broken listener must not stop speech.
	static _callQuietly(hook) {
		if (!hook) return;
		try {
			hook();
		} catch (e) {}
	}

	_finishReading() {
		const wasReading = this.isPlaying;
		Object.assign(this, { isPlaying: false, _awaitingFirstAudio: false, _paused: false });
		this._stopBargeMonitor();
		this._reopenEarAfterSpeech(); // everything read: reopen the mic if it was open before
		if (wasReading) NaotaVoice._callQuietly(this.onSpeakEnd && (() => this.onSpeakEnd()));
	}

	_beginReading() {
		this._finishedChunks = []; // a new reading: "already read" starts from zero
		// The echo floor learned last time is kept but LOWERED: after plugging in headphones or
		// turning the speaker down, a floor stuck at the old level would make barge-in deaf
		// again. 30% less per reading settles into the new room within a few sentences without
		// relearning from zero every time.
		this._echoFloor *= 0.7;
		// In a managed voice call the "speaking" state waits for the first real sound.
		const waitForSound = Boolean(this.managedEndpoint && this.handsFree);
		this._awaitingFirstAudio = waitForSound;
		if (!waitForSound) NaotaVoice._callQuietly(this.onSpeakStart && (() => this.onSpeakStart()));
	}

	_enterSpeakingState() {
		this._muteRecognition();
		this._giuTaiKhiDoc();
		this._startBargeMonitor();
	}

	// Naota starts reading while the mic listens: PAUSE recognition (abort, drop the partial
	// result), since SpeechRecognition would type Naota's own voice in as the user's message.
	// Voice barge-in keeps working: it measures the level on the echo-cancelled mic stream and
	// needs no recognition.
	_muteRecognition() {
		const open = this.isListening || this._starting;
		if (!this.recognition || !open) return;
		Object.assign(this, {
			_resumeAfterTTS: true, // reopen once the reading is over
			_discardRecognition: true,
			_stopPending: this._starting, // still opening: onstart closes it
			userStopped: true, // no auto-restart in onend
		});
		clearTimeout(this._silenceTimer);
		// What was overheard is dropped unsent, with its interim tail and turn clock.
		Object.assign(this, {
			accumulatedTranscript: '',
			_committed: '',
			_batDauLuot: 0,
			_duoiTam: '',
		});
		this.onInterim(''); // and the half-shown words on screen
		this._stopRecorder().catch(() => {}); // Voice V2: the partial recording goes too
		this._noteSwitch();
		try {
			this.recognition.abort();
		} catch (e) {}
	}

	// The recognizer has been opening or closing for longer than WEDGE_MS without one event.
	_recognizerWedged() {
		if (!(this._starting || this._stopping) || !this._chuyenLuc) return false;
		return Date.now() - this._chuyenLuc > NaotaVoice.WEDGE_MS;
	}

	// Drop a wedged recognizer, build a fresh one (same language and settings), then release
	// whoever waits for the capture to end. Before this only a reload recovered (see WEDGE_MS).
	_rebuildWedgedRecognizer() {
		const stuck = this.recognition;
		if (stuck) {
			// Detached first, so a late event from the old session cannot reach this object.
			try {
				for (const event of ['onstart', 'onresult', 'onerror', 'onend']) stuck[event] = null;
			} catch (e) {}
			try {
				stuck.abort();
			} catch (e) {}
		}
		const silence = this.silenceMs; // a director may have tuned it; the rebuild must not reset it
		Object.assign(this, {
			isListening: false,
			_stopping: false,
			_recognizerOpened: false,
			_chuyenLuc: 0,
		});
		this._buildRecognizer(); // also resets _starting, _stopPending, userStopped and handlers
		this.silenceMs = silence;
		try {
			console.warn('[voice] the browser recognizer stopped answering; rebuilt it');
		} catch (e) {}
		this._releaseCaptureWaiters();
	}

	// The first real sound of a reading (or a stale callback from an older one: false).
	_soundBegan(generation) {
		const current = generation === this._speechGeneration;
		if (current && this._awaitingFirstAudio) {
			this._awaitingFirstAudio = false;
			this._enterSpeakingState();
			if (this.onSpeakStart) this.onSpeakStart();
		}
		return current;
	}

	// Done reading (or stopped): reopen the mic if TTS paused it. Wait a beat for the sound to
	// die out; the NEW recognition session does not pick up the old TTS voice.
	_reopenEarAfterSpeech() {
		const wasOpen = this._resumeAfterTTS;
		this._resumeAfterTTS = false;
		if (!wasOpen) return;
		clearTimeout(this._reopenTimer);
		const reopen = () => {
			const idle = !this.isPlaying && !this.isListening;
			if (idle) this.startListening(true);
		};
		this._reopenTimer = setTimeout(reopen, 400);
	}

	// In a voice conversation the mic stream must STAY alive while Naota reads, even with
	// recognition closed. Barge-in measures levels, not words: no stream, nothing to measure,
	// and barge-in goes silently deaf. The stream normally keeps its tracks, so reconnecting
	// the meter is enough; the first time it is opened (permission was granted when hands-free
	// was switched on, no new prompt).
	_giuTaiKhiDoc() {
		if (!this.handsFree || !this.bargeEnabled) return;
		// A suspended AudioContext (tab hidden for long, machine woke up) makes the analyser
		// return pure silence and barge-in goes deaf with no error. Wake it before measuring.
		try {
			this._ensureCtx();
		} catch (e) {}
		if (!this.micStream || !this.inAnalyser) this._meterThenWatch();
	}

	// _startMicMeter is async and the watcher can only start once the meter is wired, so it is
	// started again from here; the synchronous call right after would find no inAnalyser yet
	// and quit at once.
	_meterThenWatch() {
		try {
			this._startMicMeter()
				.then(() => this._startBargeMonitor())
				.catch(() => {});
		} catch (e) {}
	}

	// ---- Barge-in: the user talks loud/long enough while Naota reads -> stop and listen ----
	// Watched only when the user REALLY talks to Naota by voice (mic granted), on the WAVE
	// AMPLITUDE (time-domain RMS) of the echo-cancelled mic stream. That is the true loudness;
	// the spectrum mean is diluted by silent high bands and speech never reached the line.
	// When to watch: in a voice conversation (hands-free), or right after TTS paused the mic.
	// Watching on `_resumeAfterTTS` alone kept barge-in from EVER firing in a hands-free
	// conversation. The silence timer called stopListening() after the user spoke, so the mic
	// was CLOSED before the answer was read; _muteRecognition() then saw isListening false and
	// never set the flag; the keep-mic loop in app.js skipped because Naota was reading. Three
	// guards, each right alone, made it fully deaf together (tried for real: talk over it and
	// Naota read on).
	// The old worry stands, the guard just moved: the mic stream must not live for the whole
	// page with every reading watched, or a loud noise (music, TV, someone else) opens the mic
	// and gets typed into a message. So the test is "is the user IN a voice conversation"
	// (handsFree), not "did the mic happen to stay open". Hands-free off: Naota reads and hears
	// nothing.
	_startBargeMonitor() {
		if (!this._resumeAfterTTS && !this.handsFree) return;
		if (!this.bargeEnabled) return; // "interrupt by voice" switched off in quick settings
		if (this._dangNha) return; // a probing dip runs; no second watcher
		if (this._bargeTimer || !this.micStream || !this.inAnalyser) return;
		// A SELF-LEARNING threshold rather than one early measurement. The floor used to come
		// from the FIRST 600 ms, but the watcher starts BEFORE any sound comes out (the TTS file
		// is still loading): it measured a quiet room, the threshold fell to the 0.045 floor, a
		// loud external speaker crossed it at once and Naota interrupted itself. The floor is now
		// a running mean of the ticks that raised NO suspicion, so it climbs to the room's real
		// echo, and each dip that concludes "echo" lifts it just above the measured level (see
		// _finishDip): false alarms stop after one or two dips.
		let streak = 0;
		let recent = [];
		this._bargeTimer = setInterval(() => {
			if (!this.isPlaying || this._paused) return void this._stopBargeMonitor();
			const level = this._micLoudness();
			if (level == null) return;
			// The first sample must NOT seed the floor: that sets the threshold at 1.8x a level
			// the level itself then never crosses, the watcher freezes, no dip ever runs and
			// barge-in is dead (seen on the live page). Only the calm-tick mean and "echo" dips
			// raise the floor.
			const threshold = Math.max(NaotaVoice.BARGE_SAN, this._echoFloor * 1.8 + 0.01);
			if (level <= threshold) {
				streak = 0;
				recent = [];
				this._echoFloor = this._echoFloor * 0.9 + level * 0.1; // learn only when calm
				return;
			}
			recent = [...recent, level].slice(-3);
			if (++streak < this.bargeMinTicks) return;
			this._stopBargeMonitor();
			const before = recent.reduce((sum, value) => sum + value, 0) / recent.length;
			this._nhaTiengThuXem(before);
		}, 100);
	}

	// Wave amplitude (time-domain RMS) of the echo-cancelled mic stream: the true loudness.
	// null while there is no mic stream.
	_micLoudness() {
		const meter = this.inAnalyser;
		if (!meter) return null;
		const size = meter.fftSize || 128;
		if (!this._waveform || this._waveform.length !== size) this._waveform = new Uint8Array(size);
		meter.getByteTimeDomainData(this._waveform);
		let energy = 0;
		for (const sample of this._waveform) energy += (sample - 128) * (sample - 128);
		return Math.sqrt(energy / size) / 128; // 0..1 (silence ~0.005, normal speech ~0.05-0.2)
	}

	// The speaker picked in Settings > Voice (audio-devices.js); the default when none is or it
	// is gone.
	static toSpeaker(target) {
		try {
			if (window.NaotaAudioDevices) window.NaotaAudioDevices.applySpeaker(target);
		} catch (e) {}
	}

	// Speaker volume for the current state: low during a dip, full otherwise. Called at EVERY
	// place a new audio element is attached, because each TTS chunk is a different Audio:
	// forget one and the next chunk jumps back to full volume mid-probe, ruining the comparison.
	_apAmLuong(audio) {
		try {
			if (audio) audio.volume = this._dangNha ? NaotaVoice.NHA_GAIN : 1;
		} catch (e) {}
	}

	// ---- The probing dip: lower the volume for a moment and measure again ----
	// Speaker echo follows the volume down, a voice does not. Comparing the level during the
	// dip with the level before tells them apart without waiting for recognized words.
	_nhaTiengThuXem(levelBefore) {
		if (this._dangNha) return;
		this._dangNha = true;
		this._apAmLuong(this.currentAudio);
		// Web Speech cannot lower the volume mid-utterance, so that path pauses outright during
		// the probe (the comparison still holds: echo disappears, a voice remains).
		const pausedSynth = !this.currentAudio && this.synth && this.synth.speaking;
		if (pausedSynth) {
			try {
				this.synth.pause();
			} catch (e) {}
		}
		const samples = [];
		this._dipTimer = setInterval(() => {
			if (!this.isPlaying) return void this._finishDip(false, levelBefore, pausedSynth);
			const level = this._micLoudness();
			if (level != null) samples.push(level);
			if (samples.length < NaotaVoice.NHA_TICKS) return;
			this._finishDip(NaotaVoice.laNguoiThat(levelBefore, samples), levelBefore, pausedSynth);
		}, 100);
	}

	_clearDipTimer() {
		if (!this._dipTimer) return;
		clearInterval(this._dipTimer);
		this._dipTimer = null;
	}

	_finishDip(isPerson, preLevel, pausedSynth) {
		this._clearDipTimer();
		if (!this._dangNha) return;
		this._dangNha = false;
		this._apAmLuong(this.currentAudio);
		if (pausedSynth) {
			try {
				this.synth.resume();
			} catch (e) {}
		}
		if (isPerson) {
			this._bargeIn();
			// Safety net: the receiver (director) may swallow the interruption because of a state
			// mismatch. Still reading a beat later means nobody stopped anything, so watch again,
			// or barge-in stays dead until the end of the answer and the user cannot tell why.
			setTimeout(() => {
				if (this.isPlaying && !this._paused) this._startBargeMonitor();
			}, 300);
			return;
		}
		// Our own echo: lift the floor toward that level so it raises no suspicion again, and
		// read on; the listener hears only a short dip, no jolt and no silence. The floor climbs
		// in STEPS instead of jumping to the measured level, since one loud cough (0.2) would
		// park it there, push the threshold near 0.4 and leave Naota deaf for several turns.
		// Real echo repeats and gets there within one or two dips; a single cough moves it one
		// small step.
		const ceiling = (preLevel || 0) * 1.05;
		const step = this._echoFloor * 1.6 + 0.02;
		this._echoFloor = Math.max(this._echoFloor, Math.min(ceiling, step));
		this._nhoNenVong();
		this._startBargeMonitor();
	}

	_stopBargeMonitor() {
		if (!this._bargeTimer) return;
		clearInterval(this._bargeTimer);
		this._bargeTimer = null;
	}

	// Remember the echo floor across page loads: one person's room hardly changes, so the
	// FIRST answer after a load already has the right threshold instead of relearning from
	// zero over a few dips. Broken localStorage (private mode) just means relearning.
	_nhoNenVong() {
		try {
			localStorage.setItem('naota.nenVong', String(this._echoFloor.toFixed(4)));
		} catch (e) {}
	}

	// Cancel a probe in progress (speech stopped, turn changed): full volume again, so the next
	// Audio element does not inherit the dip.
	_huyNha() {
		this._clearDipTimer();
		if (!this._dangNha) return;
		this._dangNha = false;
		this._apAmLuong(this.currentAudio);
		try {
			if (this.synth && this.synth.paused) this.synth.resume();
		} catch (e) {}
	}

	// The dip says a real person: STOP for good, no waiting for recognized words.
	// The old path (onBargeStart) paused and demanded words within 2 seconds before treating
	// it as real. Strict on paper, broken in use: recognition only opened AFTER the pause, and
	// Chrome needs 0.5 to 1.5 s for the first word, so a "stop" was over before the ear was
	// open. No words came, the director called it a false alarm and read on: talk however you
	// like, it would not stop. The dip is better evidence than words and takes 400 ms, so the
	// waiting window is gone.
	_bargeIn() {
		if (this.onBargeConfirm) {
			try {
				this.onBargeConfirm();
				return;
			} catch (e) {}
		}
		if (this.onBargeStart) {
			try {
				this.onBargeStart();
				return;
			} catch (e) {}
		}
		this.stopSpeaking(); // stop reading right away (no overlapping voices)
		this.startListening(true); // reopened by the machine (a level was measured), not a press
	}

	// ---- Voice V1: pause / resume / what was already read ----
	// Pause the audio where it is (queue kept). app.js opens recognition right after
	// (startListening(true, true)) to see whether the user really speaks.
	pauseSpeaking() {
		if (this._paused || !this.isPlaying) return false;
		this._paused = true;
		this._stopBargeMonitor();
		this._huyNha();
		try {
			if (this.currentAudio) this.currentAudio.pause();
		} catch (e) {}
		try {
			if (this.synth && this.synth.speaking) this.synth.pause();
		} catch (e) {}
		return true;
	}

	// False alarm (2 seconds without words): play on from where it stopped.
	resumeSpeaking() {
		if (!this._paused) return false;
		this._paused = false;
		try {
			if (this.currentAudio) this.currentAudio.play().catch(() => {});
		} catch (e) {}
		try {
			if (this.synth && this.synth.paused) this.synth.resume();
		} catch (e) {}
		this._startBargeMonitor();
		return true;
	}

	// Number of words in a string.
	static demTu(s) {
		return (String(s || '').match(/\S+/g) || []).length;
	}

	// Share 0..1 of the current chunk already played, or null when it cannot be told.
	_playedShare() {
		const audio = this.currentAudio;
		const index = this._chunkIndex;
		const chunks = this.ttsChunks;
		if (!audio || !chunks || index == null || index >= chunks.length || !(audio.duration > 0)) {
			return null;
		}
		return Math.max(0, Math.min(1, audio.currentTime / audio.duration));
	}

	// V3: words that REALLY came out of the speaker since the last reset (app.js resets when a
	// new chat turn opens): finished chunks plus the played share of the current one. The chat
	// bubble shows exactly that many words.
	resetSpokenWords() {
		this._wordsDone = 0;
	}

	spokenWords() {
		let words = this._wordsDone;
		try {
			const share = this._countThis && this.isPlaying ? this._playedShare() : null;
			if (share !== null) {
				words += Math.floor(NaotaVoice.demTu(this.ttsChunks[this._chunkIndex]) * share);
			}
		} catch (e) {}
		return words;
	}

	// Show the whole chunk being played so the words are always there to read, even with the
	// duration=Infinity of a streamed audio. spokenWords stays separate for the barge-in context.
	visibleWords() {
		const audio = this.currentAudio;
		const index = this._chunkIndex;
		const chunks = this.ttsChunks;
		const playing = this._countThis && this.isPlaying && audio && audio.currentTime > 0;
		const known = playing && chunks && index != null && index < chunks.length;
		return known ? this._wordsDone + NaotaVoice.demTu(chunks[index]) : this.spokenWords();
	}

	// What Naota HAS SAID ALOUD in this reading: finished chunks plus the played share of the
	// current one, cut at a word boundary. Used on a real interruption so the next message
	// carries "ngat_loi=" and the model does not start over (same idea as LiveKit agents'
	// synchronized transcript).
	lastSpokenPrefix() {
		const said = (this._finishedChunks || []).slice();
		try {
			const share = this._playedShare();
			if (share !== null) {
				const chunk = this.ttsChunks[this._chunkIndex];
				let cut = Math.floor(chunk.length * share);
				const space = chunk.lastIndexOf(' ', cut);
				if (space > 0) cut = space;
				if (cut > 0) said.push(chunk.slice(0, cut));
			}
		} catch (e) {}
		return said.join(' ').replace(/\s+/g, ' ').trim();
	}

	// `en` = whether the WHOLE message this chunk belongs to is English: the server reads an
	// English answer in English even with Hoai My picked, and keeps the Vietnamese way of saying
	// English words in a Vietnamese answer. Decided per message, so one chunk of an English
	// answer that names "Hoi thoai" stays English.
	_chunkUrl(text, en = this._msgEnglish) {
		const params = [
			`text=${encodeURIComponent(text)}`,
			`voice=${encodeURIComponent(this._voiceFor(text))}`,
			`rate=${encodeURIComponent(this.ttsRate)}`,
		].join('&');
		const flag = en ? `&en=${encodeURIComponent(en)}` : '';
		return `${this.ttsBackend}?${params}${flag}`;
	}

	_englishFlag(text) {
		const langs = typeof window !== 'undefined' && window.NaotaVoiceLang;
		return langs && langs.englishFlag ? langs.englishFlag(text) : '';
	}

	// "auto": the Edge voice follows the language of the text being read (voice-lang.js).
	_voiceFor(text) {
		if (this.ttsVoice !== 'auto') return this.ttsVoice;
		const langs = typeof window !== 'undefined' && window.NaotaVoiceLang;
		if (!langs) return 'en-US-EmmaMultilingualNeural';
		if (!this._voiceTracker) {
			this._voiceTracker = new langs.Tracker(String(this.lang || 'vi').split('-')[0]);
		}
		return this._voiceTracker.pick(text);
	}

	async _speakWithServer(text) {
		// NO stopSpeaking here: the queue (_pumpQueue) decides the reading order. The FIRST chunk
		// is small (one sentence) so the first audio is synthesized and fetched FAST (less
		// stalling); later chunks are big (smooth).
		this._msgEnglish = this._englishFlag(text);
		Object.assign(this, {
			ttsChunks: this._chunksFastFirst(text),
			_preloaded: null,
			isPlaying: true,
		});
		this._playChunk(0);
	}

	// The FIRST sentence alone and short (plays fast), the rest packed into big chunks (smooth).
	_chunksFastFirst(text) {
		const sentences = this._sentenceList(text);
		let lead = (sentences.shift() || '').trim();
		// A long first sentence is cut at its first comma so the first audio comes out quickly.
		if (lead.length > 160) {
			const comma = lead.indexOf(',');
			if (comma > 20 && comma < 160) {
				sentences.unshift(lead.slice(comma + 1));
				lead = lead.slice(0, comma + 1).trim();
			}
		}
		const rest = sentences.join('').trim();
		const chunks = lead ? [lead] : [];
		if (rest) chunks.push(...this._packSentences(rest, 600));
		return chunks.filter((chunk) => chunk.length > 0);
	}

	_playChunk(i, retry) {
		const generation = this._speechGeneration;
		const chunks = this.ttsChunks;
		// This text has no more chunks: move to the next queued text (no stopping on its own).
		if (!chunks || i >= chunks.length) return void this._pumpQueue();
		const url = this._chunkUrl(chunks[i]);
		const retryTag = retry ? '&retry=1' : '';
		if (this._laIOS()) {
			// iOS: one reused Audio element, NO preload, NOT routed through the AudioContext
			// (createMediaElementSource on WebKit tends to mute sound while the context is not
			// running).
			const player = this._iosAudio || (this._iosAudio = new Audio());
			player.onended = null;
			player.onerror = null;
			player.src = url + retryTag;
			this.currentAudio = player;
			this._apAmLuong(player); // a dip in progress applies to the new chunk too
			this._chunkIndex = i;
			let over = false;
			const live = () => !over && generation === this._speechGeneration;
			const failed = () => {
				if (!live()) return;
				over = true;
				player.onerror = null;
				this._chunkFailed(i, retry);
			};
			player.onended = () => {
				if (!live()) return;
				over = true;
				this._huyCanhTreo();
				if (this._countThis) this._wordsDone += NaotaVoice.demTu(this.ttsChunks[i]);
				this._playChunk(i + 1);
			};
			player.onerror = failed;
			player.onplaying = () => this._soundBegan(generation);
			player.play().catch(failed);
			this._canhTreo(player, failed); // a silent stall must move on too, see _canhTreo
			return;
		}
		// Reuse the preloaded audio when the URL matches (same text or the next queued one),
		// otherwise make a new one (a retry is always new, so a cached failure is not reused).
		const warm = this._preloaded;
		const reuse = !retry && warm && warm.url === url;
		const audio = reuse ? warm.audio : new Audio(url + retryTag);
		this._preloaded = null;
		this.currentAudio = audio;
		this._apAmLuong(audio); // a dip in progress applies to the new chunk too
		// The speaker picked in Settings > Voice (no picker on iPhone); a change mid-call applies
		// from here on.
		NaotaVoice.toSpeaker(audio);
		if (this.audioCtx) NaotaVoice.toSpeaker(this.audioCtx);
		this._chunkIndex = i;
		// Network timing: from play() to actual sound. Over 2.5 s reports "slow network"; a real
		// measurement, not a decorative state (Voice V1 spec section 4).
		const requestedAt = Date.now();
		audio.onplaying = () => {
			if (!this._soundBegan(generation)) return;
			const slow = Date.now() - requestedAt > 2500;
			if (!this.onSlow || slow === !!this._slowNetwork) return;
			this._slowNetwork = slow;
			try {
				this.onSlow(slow);
			} catch (e) {}
		};
		this._routeForGlow(audio);
		// PRELOAD the next chunk as soon as this one starts, so it plays without a gap; on the
		// last chunk preload the NEXT queued text instead.
		if (i + 1 < chunks.length) this._warmUp(this._chunkUrl(chunks[i + 1]));
		else this._preloadNextQueued();
		const failed = this._wireChunk(audio, i, retry, generation);
		audio.play().catch(failed);
		this._canhTreo(audio, failed);
	}

	// Hook up how one chunk's audio ends: played through (next chunk) or broken (_chunkFailed:
	// retry the same voice, and if that fails too, report to the UI). Chrome fires BOTH 'error'
	// AND a rejected play() for a broken audio, so only the first signal counts; two retries
	// would overlap and leave an orphan audio that stopSpeaking cannot reach. Returns the failure
	// handler for play() and the stall watch.
	_wireChunk(element, i, retry, generation) {
		let settled = false;
		const claim = () => {
			if (settled || generation !== this._speechGeneration) return false;
			settled = true;
			return true;
		};
		const failed = () => {
			if (!claim()) return;
			element.onerror = null;
			this._chunkFailed(i, retry);
		};
		element.onended = () => {
			if (!claim()) return;
			this._huyCanhTreo();
			this._finishedChunks.push(this.ttsChunks[i]); // this chunk was fully spoken
			if (this._countThis) this._wordsDone += NaotaVoice.demTu(this.ttsChunks[i]);
			this._playChunk(i + 1);
		};
		element.onerror = failed;
		return failed;
	}

	// Route the audio through an analyser (for the glow), only with a running context and once.
	_routeForGlow(audio) {
		try {
			const graph = this._ensureCtx();
			if (!graph || graph.state !== 'running' || audio.__routed) return;
			audio.crossOrigin = 'anonymous';
			const source = graph.createMediaElementSource(audio);
			const meter = graph.createAnalyser();
			meter.fftSize = 128;
			source.connect(meter);
			meter.connect(graph.destination);
			this.outAnalyser = meter;
			audio.__routed = true;
		} catch (e) {
			// playing directly is fine
		}
	}

	// ---- Watch for a chunk that STALLS silently (slow network, stream broken mid-way) ----
	// An <audio> element can jam WITHOUT firing 'error' or 'ended': an Edge TTS stream that
	// breaks half-way just sits there forever. The whole reading stops at that point, nothing
	// queued behind it is ever played, and `isPlaying` sticks at true so enqueueSpeak only
	// queues and never starts reading again. The user saw "the answer is complete but no voice
	// at all" with no error anywhere. A stall is treated as a broken chunk: take the
	// _chunkFailed path (retry once, then skip) so the sentence does not die with it.
	_canhTreo(audio, onFail) {
		this._huyCanhTreo();
		let lastTime = -1;
		let stillTicks = 0;
		this._stallTimer = setInterval(() => {
			if (this.currentAudio !== audio || audio.ended) {
				this._huyCanhTreo();
				return;
			}
			if (this._paused) {
				stillTicks = 0; // a deliberate pause is not a stall
				return;
			}
			const position = audio.currentTime || 0;
			if (position > lastTime + 0.05) {
				lastTime = position;
				stillTicks = 0;
				return;
			}
			// No sound yet: be generous (slow network, Edge synthesizing); stuck after playing:
			// the stream broke, cut sooner.
			const limit = position > 0 ? NaotaVoice.TREO_DANG_PHAT : NaotaVoice.TREO_CHUA_PHAT;
			if (++stillTicks < limit) return;
			// Stop watching BEFORE the failure path, which starts a watch of its own.
			this._huyCanhTreo();
			onFail();
		}, 1000);
	}

	_huyCanhTreo() {
		if (!this._stallTimer) return;
		clearInterval(this._stallTimer);
		this._stallTimer = null;
	}

	// A broken chunk gets one more try in the same voice; changing voices is the user's call.
	_chunkFailed(i, retry) {
		const gone = !this.ttsChunks || i >= this.ttsChunks.length;
		if (gone) return void this._pumpQueue();
		if (!retry) return void this._playChunk(i, true);
		this.stopSpeaking();
		this.onPlaybackError('tts-unavailable');
	}

	// onDone: called when the text is read (default: take the next queued text).
	_speakBrowser(text, onDone) {
		const reading = this._speechGeneration;
		const stale = () => reading !== this._speechGeneration;
		const afterAll = onDone || (() => this._pumpQueue());
		const english = this._englishFlag(text) === '1'; // English text skips the Vietnamese voice
		const queue = this._packSentences(text, 200);
		const sayOne = () => {
			if (stale()) return;
			const piece = queue.shift();
			if (piece === undefined) return void afterAll();
			const line = new SpeechSynthesisUtterance(piece);
			line.lang = english ? 'en-US' : this.lang;
			if (!english && this.vietnameseVoice) line.voice = this.vietnameseVoice;
			line.rate = 1.05;
			line.onstart = () => this._soundBegan(reading);
			line.onend = () => {
				if (stale()) return;
				if (this._countThis) this._wordsDone += NaotaVoice.demTu(piece);
				sayOne();
			};
			line.onerror = sayOne;
			this.synth.speak(line);
		};
		sayOne();
	}

	stopSpeaking() {
		this._speechGeneration++; // callbacks of the reading being stopped turn stale
		const wasReading = this.isPlaying;
		this._awaitingFirstAudio = this._paused = false;
		this._stopBargeMonitor();
		this._huyCanhTreo();
		this._huyNha(); // a probe in progress ends and full volume comes back
		this.synth.cancel();
		const playing = this.currentAudio;
		if (playing) {
			playing.pause();
			this.currentAudio = null;
		}
		if (wasReading) NaotaVoice._callQuietly(this.onSpeakEnd && (() => this.onSpeakEnd()));
		const warmed = this._preloaded && this._preloaded.audio;
		try {
			if (warmed) warmed.pause();
		} catch (e) {}
		Object.assign(this, {
			_preloaded: null,
			ttsChunks: null,
			ttsQueue: [],
			speechQueue: [],
			isPlaying: false,
		});
		this._lastQueued = ''; // the next turn may read the same last line again
		this._reopenEarAfterSpeech(); // speech had muted the mic: listen again
	}

	setVoice(name) {
		this.ttsVoice = name;
	}

	setRate(value) {
		this.ttsRate = value;
	}

	setRecognitionLang(lang) {
		// With "auto" the server ear works out the language (see /stt). Web Speech can only hear
		// one, so it keeps the last concrete code, and this.lang holds that code for SPEAKING
		// (utter.lang, the Vietnamese voice).
		const auto = lang === 'auto';
		this.langAuto = auto;
		if (!auto) this.lang = lang;
		const rec = this.recognition;
		if (rec) rec.lang = this.lang;
	}

	// Sentences to speak, cut by the chunker's rule when it is loaded: "2.10.3" or "1.5" end
	// nothing, while Japanese and Chinese stops end a sentence with no space after them.
	_sentenceList(text) {
		const splitter = typeof window !== 'undefined' && window.NaotaVoiceChunker;
		const sentences = splitter && splitter.splitSentences ? splitter.splitSentences(text) : null;
		if (sentences) return sentences.length ? sentences : [text];
		// No chunker loaded: a plain cut at . ! and ?
		const rough = text.match(/[^.!?]+[.!?]+|\s*[^.!?]+$/g);
		return rough || [text];
	}

	// Sentences glued into pieces of at most maxLen characters (a longer sentence stays whole).
	_packSentences(text, maxLen) {
		const pieces = [];
		let current = '';
		for (const sentence of this._sentenceList(text)) {
			const overflow = current && (current + sentence).length > maxLen;
			if (overflow) pieces.push(current.trim());
			current = overflow ? sentence : current + sentence;
		}
		if (current.trim()) pieces.push(current.trim());
		return pieces.filter((piece) => piece.length > 0);
	}

	// PAUSED (an interruption is suspected) does NOT count as speaking: onresult has to take
	// the words now, since they are what tells a real interruption from a cough.
	isSpeaking() {
		if (this._paused) return false;
		const browserTalking = this.synth && this.synth.speaking;
		return this.isPlaying || browserTalking;
	}

	isPaused() {
		return !!this._paused;
	}

	isSupported() {
		return Boolean(NaotaVoice._speechCtor());
	}

	// The browser's speech recognizer class (prefixed in Chrome and Safari), or undefined.
	static _speechCtor() {
		return window.SpeechRecognition || window.webkitSpeechRecognition;
	}
}

window.NaotaVoice = NaotaVoice;
