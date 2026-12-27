// Build the socket host from the page location so another device or a changed
// port still works; localhost is never hardcoded.
const SOCKET_ORIGIN = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`;
// Shared no-op for promises whose failure does not matter.
const ignoreError = () => {};
// The chat pane (chat-frame.js) starts in the boot section below. Until then the voice code asks
// a closed door: no chat, no line, nothing running.
const CLOSED_CHAT = {
	sid: () => null,
	running: () => false,
	linkUp: () => false,
	sync() {},
	send() {},
	stop() {},
	quiet() {},
	callStarts() {},
	dropQueue() {},
	append() {},
	flash() {},
	context: () => '',
};
const chat = () => (window.NaotaChatFrame && window.NaotaChatFrame.voice) || CLOSED_CHAT;
function handsFreeActive() {
	return typeof talkMode !== 'undefined' && talkMode;
}
function currentBrainPath() {
	const val2 = document.getElementById('graphSource').value;
	return val2.startsWith('path:') ? val2.slice(5) : 'brain';
}

// == Elements ==
const chatArea = document.getElementById('chatArea');
const chatInput = document.getElementById('chatInput');
const voiceBtn = document.getElementById('voiceBtn');
const voiceInterim = document.getElementById('voiceInterim');

// Voice: words being heard now appear inside the chat column as a draft bubble
// at the bottom, where the real message lands once sent (like ChatGPT Voice),
// instead of over the brain block (#voiceInterim), far from the conversation.
// Empty text removes the bubble. The draft is never added to convo or saved;
// the real message replaces it on send.
let dictationBubble = null;
function nhapGiong(txt) {
	txt = String(txt || '').trim();
	if (voiceInterim) voiceInterim.textContent = '';
	if (!txt) {
		if (dictationBubble) {
			try {
				dictationBubble.remove();
			} catch (err) {}
			dictationBubble = null;
		}
		return;
	}
	if (!dictationBubble || !dictationBubble.isConnected) {
		const elem = document.createElement('div');
		elem.className = 'msg tin-nguoi2 tin-nhap-giong';
		elem.innerHTML = '<div class="bubble"><div class="utext"></div></div>';
		chat().append(elem);
		dictationBubble = elem;
	}
	dictationBubble.querySelector('.utext').textContent = txt;
	window.NaotaChatWiring.grew();
}
const orbState = document.getElementById('orbState');

// The status bar no longer shows the workspace name or date, so its element may
// be missing; guard every access so the page never goes blank when it is absent.
fetch('/config')
	.then((resp2) => resp2.json())
	.then((config) => {
		const wsNameEl = document.getElementById('workspaceName');
		if (wsNameEl) wsNameEl.textContent = config.workspace_name || 'NAOTA';
	})
	.catch(ignoreError);

// == Orb state ==
function setOrbState(orbMode, labelText, petMood) {
	orbState.className = 'cau-trthai ' + orbMode;
	orbState.textContent = labelText;
	const isThinking = orbMode === 'thinking';
	thinkingOn = isThinking;
	if (graphInstance) graphInstance.setThinking(isThinking);
	// The edge-of-screen mascot acts out exactly this state and has no source of its
	// own: an orb saying "thinking" next to a pet idly blinking means one of them is
	// wrong. The orb's empty class "" is the idle state. `petMood` differs from
	// `state` only where the orb has no separate look: "hearing" (the mic picked up
	// a voice while the orb still shows the waiting listening class).
	try {
		if (window.NaotaPet) window.NaotaPet.setState(petMood || orbMode || 'idle');
	} catch (err) {}
	try {
		if (window.NaotaWorkspace) window.NaotaWorkspace.onChatState(orbMode || 'idle');
	} catch (err) {}
}

// == Voice ==
const listenGate = new window.NaotaVoiceAttention.Attention();
const voice = new NaotaVoice({
	lang: 'vi-VN',
	// Leave preserveTranscript off. With it on, the Groq Whisper text was only a
	// hint and the message sent was always Chrome's, so users who had chosen Groq
	// still got Chrome's Vietnamese transcript turning English words into "clash" or
	// "cloud Play". Chrome's text shows temporarily while speaking; the final
	// sentence sent is Groq's, falling back to Chrome's if Groq fails.
	onPlaybackError: () => chat().flash(window.t('app.voice_playback_failed')),
	acceptTranscript: (txt) => !talkMode || listenGate.accept(txt),
	// An utterance blocked by the attention gate but starting close to the name
	// ("Nau ta oi"): let the ear re-listen, then judge it again on the ear's text
	// (voice.js onTranscript).
	wakeCandidate: (txt) => talkMode && listenGate.wakeCandidate(txt),
	onStart() {
		voiceBtn.classList.add('recording');
		if (!adaptUi.running()) nhapGiong('');
		adaptUi.start();
		applyActions(turnTaker.micOn());
	},
	onInterim: (txt) => {
		if (talkMode && !listenGate.preview(txt)) {
			nhapGiong('');
			return;
		}
		if (adaptUi.input(txt)) return;
		nhapGiong(txt);
		if (txt) petReaction('nghe'); // mascot nods a little on each new chunk of words
		// Paused on a suspected barge-in and now words arrive: the barge-in is real, so
		// the director returns stop_tts. Record how much Naota had said aloud before
		// stopping so the next message carries the interruption point.
		if (turnTaker.interrupted && txt) turnTaker.setInterruptedAt(voice.lastSpokenPrefix());
		applyActions(turnTaker.interim(txt));
	},
	onTranscript: (txt) => {
		voiceBtn.classList.remove('recording');
		if (adaptUi.manual(txt)) return;
		nhapGiong('');
		txt = drawVoiceMsg(txt); // director's WAIT/STOP rule: "" means do not send
		if (txt) chat().send(txt, { mic: takeFromVoice() });
	},
	onEnd() {
		voiceBtn.classList.remove('recording');
		// Hands-free: stay in the waiting-to-listen state rather than flicking back to
		// READY. A listening session that ends with no words (noise, then silence) must
		// still drop the "speaking" flag: endpoint("") sends nothing and only returns
		// the director to listening so background messages can be read out.
		if (adaptUi.holding() || adaptUi.blocked()) return;
		if (!talkMode) applyActions(turnTaker.micOff());
		else applyActions(turnTaker.endpoint(''));
	},
	onTranscribing: () => refreshOrb(),
	onError: (failure) => {
		adaptUi.save('capture_error');
		voiceBtn.classList.remove('recording');
		// If the mic is fully broken, switch hands-free off. Otherwise the 500ms
		// mic-keeping loop below keeps reopening it, each time with a blocking dialog
		// that pops back half a second after OK, leaving the page impossible to use. A
		// user hit exactly that.
		if (voice.micHong && voice.micHong()) {
			stopHandsFree();
			applyActions(turnTaker.errorMic(failure));
		} else applyActions(turnTaker.micOff());
		warnMicError(failure);
	},
	// Voice: hooks into the turn director (voice-turn.js)
	endpointDelay: (txt) => turnTaker.delayFor(txt),
	onBargeStart: () => applyActions(turnTaker.bargeStart()),
	// After a short sound it is surely a real person: stop fully and open the ear at
	// once, skipping the wait-for-words window.
	onBargeConfirm: () => applyActions(turnTaker.bargeConfirmed(voice.lastSpokenPrefix())),
	onSpeakStart: () => applyActions(turnTaker.ttsStart()),
	onSpeakEnd: () => {
		applyActions(turnTaker.ttsEnd());
		setTimeout(() => chat().quiet(), 0); // speaker is silent: send the pending sentence
	},
	onSlow: (isSlow) => applyActions(turnTaker.setSlow(isSlow)),
});

// == Voice: conversation director (voice-call-spec appendix A1) == voice-turn.js
// owns every rule (how long to wait before sending, what "khoan" means, real vs
// false barge-in); app.js only carries out the action list it returns and draws
// the orb from the actual state.
const turnTaker = new window.NaotaVoiceTurn.VoiceTurn({
	minDelay: parseInt(localStorage.getItem('naota.endpoint') || '1200', 10) || 1200,
});
let supportsAdaptive = false;
const adaptivePending = new Map(),
	adaptiveLive = new Map(),
	adaptiveDropped = new Set();
let adaptiveCarry = '';
const adaptUi = window.NaotaAdaptiveUI({
	browserMode: () => callMode !== 'live',
	capable: () => supportsAdaptive,
	handsFree: () => talkMode,
	connected: () => chat().linkUp(),
	speaking: () => voice.isSpeaking(),
	managed: (enabled) => {
		voice.managedEndpoint = enabled && !listenGate.waiting() && !adaptUi.blocked();
	},
	cancelCapture: () => voice.cancelListening(),
	draft: nhapGiong,
	preserve: (txt) => {
		chatInput.value = [chatInput.value, txt].filter(Boolean).join('\n');
	},
	accept: (txt) => !talkMode || listenGate.accept(txt),
	state: (isHolding) => {
		turnTaker.userSpeaking = isHolding;
		turnTaker.waiting = isHolding;
		applyActions(turnTaker._recompute());
	},
	expireAttention: () => {
		listenGate.until = 0;
		listenGate.candidateUntil = 0;
	},
	keepAttention: () => listenGate.keepActive(),
	openAttention: () => listenGate.start(),
	listen: () => voice.startListening(true),
	stop: () => chat().stop(),
	interrupt: () => {
		const chatId = chat().sid();
		if ((chat().running() || voice._awaitingFirstAudio) && chatId) {
			adaptiveCarry = adaptiveLive.get(chatId) || '';
			if (adaptiveCarry) adaptiveDropped.add(adaptiveCarry);
			chat().stop();
			voiceChunker.reset();
		}
	},
	send: (txt) => {
		const spoken = {
			utterance_id: window.NaotaChatBase.newId(),
			response_policy: 'ack_only',
			continuation_of: adaptiveCarry,
			voice_text: txt,
		};
		adaptiveCarry = '';
		if (chat().send(txt, { mic: true, ...spoken }) === false) return;
		const mine = chatArea.querySelectorAll('.tin-nguoi2:not(.tin-nhap-giong)');
		adaptiveLive.set(chat().sid(), spoken.utterance_id);
		adaptivePending.set(spoken.utterance_id, {
			payload: { ...spoken, message: txt, session_id: chat().sid(), brain: currentBrainPath(), voice: true, voice_input: true },
			element: mine[mine.length - 1],
			since: performance.now(),
		});
	},
	// Natural mode finalizes a sentence: split the recording off for the ear to
	// re-listen before cancelling recognition, then send. Without an ear,
	// commitWithEar returns the draft text right away.
	commit(txt) {
		const obj = this;
		voice.commitWithEar(txt).then((run) => obj.send(run || txt));
	},
});
function drawVoiceReceipt(elm, pkt) {
	if (elm) {
		const node = document.createElement('button');
		node.type = 'button';
		node.className = 'js-btn';
		node.textContent = window.t('app.adaptive_answer');
		node.onclick = () => {
			if (!chat().linkUp() || chat().running()) return;
			adaptiveDropped.delete(pkt.utterance_id);
			adaptiveLive.set(pkt.session_id, pkt.utterance_id);
			window.NaotaWsSend({
				action: 'voice_answer',
				session_id: pkt.session_id,
				message_id: pkt.message_id,
				brain: currentBrainPath(),
			});
			node.disabled = true;
			applyActions(turnTaker.turnStart());
		};
		const labelText = document.createElement('span');
		labelText.textContent = window.t('app.adaptive_ack') + ' ';
		elm.append(labelText, node);
	}
}
function onAdaptiveReceipt(pkt) {
	const waiting = adaptivePending.get(pkt.utterance_id);
	if (waiting) {
		adaptivePending.delete(pkt.utterance_id);
		if (waiting.retryButton) waiting.retryButton.remove();
	}
	if (pkt.session_id !== chat().sid()) return;
	if (
		adaptiveDropped.has(pkt.utterance_id) ||
		(adaptiveLive.has(pkt.session_id) && adaptiveLive.get(pkt.session_id) !== pkt.utterance_id)
	)
		return;
	if (pkt.type === 'voice_commit_error') {
		chat().addError(pkt.content);
		applyActions(turnTaker.turnDone());
		return;
	}
	if (pkt.response_policy === 'ack_only' && !pkt.answer_requested) {
		const elm = waiting && waiting.element;
		drawVoiceReceipt(elm, pkt);
		endSpokenTurn(pkt.session_id);
	} else if (pkt.created === false && !pkt.answer_requested && !pkt.running) {
		// A retry only retrieves a receipt; an action that may already have run is never
		// generated again.
		endSpokenTurn(pkt.session_id);
		chat().flash(window.t('app.adaptive_received'));
	}
}
// A spoken message that only needed a receipt: its turn ends without an answer.
function endSpokenTurn(chatId) {
	window.NaotaChatFrame.cx.turns.finish(chatId, 'cancel');
	applyActions(turnTaker.turnDone());
}
// voice_receipt, voice_commit_error, voice_busy, voice_answer_unavailable.
function onVoiceFrame(pkt) {
	if (pkt.type === 'voice_receipt' || pkt.type === 'voice_commit_error') {
		onAdaptiveReceipt(pkt);
		return;
	}
	const waiting = pkt.type === 'voice_busy' && adaptivePending.get(pkt.utterance_id);
	if (waiting) {
		// Never retry an outdated utterance into a new session or on top of a newer request.
		const tryAgain = () => {
			const current = adaptivePending.get(pkt.utterance_id) === waiting;
			if (current && !adaptiveDropped.has(pkt.utterance_id)) window.NaotaWsSend(waiting.payload);
		};
		if (performance.now() - waiting.since < 30000) {
			setTimeout(tryAgain, 1000);
			return;
		}
		if (waiting.retryButton || !waiting.element) return;
		const node = document.createElement('button');
		node.className = 'js-btn';
		node.type = 'button';
		node.textContent = window.t('app.adaptive_retry');
		node.onclick = () => {
			waiting.since = performance.now();
			tryAgain();
		};
		waiting.element.appendChild(node);
		waiting.retryButton = node;
		if (pkt.session_id !== chat().sid()) return;
		endSpokenTurn(pkt.session_id);
		chat().flash(window.t('app.adaptive_not_sent'));
		return;
	}
	if (pkt.session_id !== chat().sid()) return;
	chat().flash(window.t('app.adaptive_received'));
	endSpokenTurn(pkt.session_id);
}
let bargeTimer = null; // no words 2s after pausing -> false barge-in
let fillerHoldTimer = null; // "khoan" then a long silence -> stop waiting
let cutSpeechText = ''; // Naota sentence cut while reading; sent next, then cleared

// Voice: speaker chunking plus progress lines (voice-call-spec appendix A2).
// Streamed text from every lane passes through voice-chunker.js before the
// speaker, so it is read in natural chunks (end of sentence, a comma or
// conjunction for the first chunk, or a long pause while the speaker is quiet)
// instead of a few words at a time.
const voiceChunker = new window.NaotaVoiceChunker.Chunker();
let chunkTimer = null;
// The turn being read aloud: {spoke, imLoa}. imLoa: the user cut in, so the rest is only shown.
let readTurn = { spoke: false, imLoa: false };
function speakChunks(pieces, run) {
	if (run && run.imLoa) return; // user cut this turn off: show the rest, do not read it
	(pieces || []).forEach((each) => {
		if (!each || !each.trim()) return;
		voice.enqueueSpeak(each);
		if (run) run.spoke = true;
		turnTaker.noteSpoke();
	});
}
// A 150 ms clock runs for the whole turn: it flushes a partial chunk after a
// long pause while the speaker is quiet, and speaks a progress line when
// processing drags with no text yet (only during a voice conversation, i.e.
// hands-free).
function startChunkClock() {
	if (chunkTimer) return;
	chunkTimer = setInterval(() => {
		if (!chat().running()) {
			clearInterval(chunkTimer);
			chunkTimer = null;
			return;
		}
		if (!voice.ttsEnabled || adaptUi.holding()) return;
		speakChunks(voiceChunker.tick(Date.now(), !voice.isSpeaking()), readTurn);
		if (talkMode) applyActions(turnTaker.fillerCheck(Date.now()));
	}, 150);
}
function speakProgress() {
	const options = String(window.t('app.voice_filler') || '')
		.split('|')
		.map((str) => str.trim())
		.filter(Boolean);
	// uncounted: progress lines are not part of the answer and do not count toward
	// words read (text-follows-speech).
	if (options.length)
		voice.enqueueSpeak(options[Math.floor(Math.random() * options.length)], { uncounted: true });
}

// Voice: text appears in step with speech (karaoke), like ChatGPT Voice. In a
// voice conversation the whole chunk being read is shown so text never lags the
// speaker (voice.visibleWords); in Live it follows played ms over scheduled ms
// (NaotaVoiceLive.progress). On interruption the bubble freezes where speech
// stopped and adds "...". Full markdown (images, links, tables, ask chips) is
// drawn only after everything is read. Text received from the model but not yet
// due to play stays hidden.
let followState = null; // { el, text, ask, live, shown, chuaXong }
function followActive() {
	return talkMode && voice.ttsEnabled;
}
function startFollow(elm, txt, askBlock, isLive) {
	if (!elm) return;
	if (followState && followState.el !== elm) endFollow(false);
	const existing = followState && followState.el === elm ? followState : null;
	followState = {
		el: elm,
		text: String(txt || ''),
		ask: askBlock || (existing && existing.ask) || null,
		live: !!isLive,
		version: existing ? existing.version : Date.now(), // one image version per bubble
		whenShown: existing ? existing.whenShown : null,
		shown: existing ? existing.shown : -1,
		chuaXong: existing ? existing.chuaXong : true,
	};
	drawFollow();
}
function followText(str) {
	return str.live ? str.text : voice._cleanForTTS(str.text);
}
function drawFollow() {
	const str = followState;
	if (!str) return;
	const chunker = window.NaotaVoiceChunker;
	const fullText = followText(str),
		totalBytes = chunker.countWords(fullText);
	let num;
	if (str.live) {
		const prog = window.NaotaVoiceLive ? window.NaotaVoiceLive.progress() : null;
		num =
			prog && prog.total > 0
				? Math.round(totalBytes * Math.min(1, prog.played / prog.total))
				: Math.max(0, str.shown);
	} else num = voice.visibleWords();
	num = Math.max(str.shown, Math.min(num, totalBytes));
	if (num === str.shown) return;
	str.shown = num;
	str.el.querySelector('.bubble').innerHTML =
		num > 0 ? escapeHtml(chunker.takeWords(fullText, num)) : '<span class="theo-loi3-cho">…</span>';
	window.NaotaChatWiring.grew();
}
// Finish: render fully (reading done or turn changed), or freeze at the point
// reached (interrupted).
function endFollow(interrupted) {
	const str = followState;
	if (!str) return;
	followState = null;
	const hostEl = str.el.querySelector('.bubble');
	const fullText = followText(str),
		totalBytes = window.NaotaVoiceChunker.countWords(fullText);
	if (interrupted && str.shown > 0 && str.shown < totalBytes) {
		hostEl.innerHTML = escapeHtml(window.NaotaVoiceChunker.takeWords(fullText, str.shown)) + ' …';
	} else {
		hostEl.innerHTML = window.mdToHtml(str.text, undefined, { anhV: String(str.version) });
	}
	if (str.ask) window.NaotaAsk.render(str.el, str.ask, true);
	if (str.whenShown) str.whenShown(interrupted && str.shown > 0 && str.shown < totalBytes);
	if (str.live && window.NaotaVoiceLive) window.NaotaVoiceLive.resetProgress();
}
// Called about 20 times a second from the orb draw loop: updates the text, and
// renders fully once the turn is done and the speaker silent.
function followTick() {
	const str = followState;
	if (!str) return;
	drawFollow();
	let isRunning, speakerQuiet;
	if (str.live) {
		isRunning = str.chuaXong;
		speakerQuiet = !(window.NaotaVoiceLive && window.NaotaVoiceLive.isSpeaking());
	} else {
		isRunning = chat().running();
		speakerQuiet =
			!voice.isSpeaking() &&
			!voice.isPaused() &&
			!(voice.speechQueue && voice.speechQueue.length);
	}
	if (!isRunning && speakerQuiet) endFollow(false);
}

const ORB_TEXT = {
	idle: ['', 'orb.ready'],
	listening: ['listening', null],
	user_speaking: ['listening', null],
	waiting_for_user: ['waiting', 'app.orb_waiting'],
	processing: ['thinking', 'app.orb_thinking'],
	speaking: ['speaking', 'app.orb_speaking'],
	interrupted: ['paused', 'app.orb_paused'],
	reconnecting: ['reconnecting', 'app.orb_reconnecting'],
	error: ['error', 'app.orb_mic_error'],
};
function refreshOrb() {
	let [cssClass, labelKey] = ORB_TEXT[turnTaker.state] || ORB_TEXT.idle;
	let labelText;
	if (talkMode && listenGate.waiting()) {
		cssClass = 'waiting';
		labelText = window.t('app.voice_focus_waiting');
	} else if (voice.isTranscribing && !voice.isListening && !voice.isSpeaking()) {
		cssClass = 'thinking';
		labelText = window.t('app.orb_transcribing');
	} else if (turnTaker.state === 'listening' || turnTaker.state === 'user_speaking') {
		labelText = talkMode ? window.t('app.orb_listening_always') : window.t('app.orb_listening');
	} else if (turnTaker.state === 'processing' && turnTaker.tool) {
		labelText = window.t('app.orb_tool', { tool: shortToolLabel(turnTaker.tool).label });
	} else {
		labelText = window.t(labelKey);
	}
	if (turnTaker.slow) labelText += ' · ' + window.t('app.orb_slow');
	if (turnTaker.background > 0 && (turnTaker.state === 'idle' || turnTaker.state === 'listening')) {
		labelText += ' · ' + window.t('app.orb_background', { n: turnTaker.background });
	}
	// The mascot tells "waiting to hear" apart from "voice caught" (user_speaking);
	// the orb uses one class for both, so the pet used to show no sign of having
	// heard a finished sentence.
	setOrbState(
		cssClass,
		labelText,
		cssClass === 'listening' && turnTaker.state === 'user_speaking' ? 'hearing' : cssClass,
	);
	if (typeof refreshCallBar === 'function') refreshCallBar();
}
// Tell the mascot about events that are not orb states (see NaotaPet.react in
// pet.js).
function petReaction(nameKey) {
	try {
		if (window.NaotaPet && window.NaotaPet.react) window.NaotaPet.react(nameKey);
	} catch (err) {}
}

function applyActions(actionList) {
	(actionList || []).forEach((item) => {
		switch (item.type) {
			case 'state':
				refreshOrb();
				break;
			case 'arm_endpoint':
				break; // voice.js sets its own timer via endpointDelay()
			case 'commit':
				cutSpeechText = item.interruptedAt || cutSpeechText;
				break; // sendMessage reads then clears it
			case 'hold':
				clearTimeout(fillerHoldTimer);
				fillerHoldTimer = setTimeout(
					() => applyActions(turnTaker.waitTimeout()),
					turnTaker.opts.waitTimeoutMs,
				);
				break;
			case 'stop_tts': {
				if (item.interrupted) {
					clearTimeout(bargeTimer);
					bargeTimer = null;
					endFollow(true);
				} // freeze where speech stopped
				voice.stopSpeaking();
				// The turn keeps running to the end without stopping, but the remainder is only
				// shown, not read aloud; otherwise Naota would talk over what the user just
				// interjected.
				if (chat().running()) {
					readTurn.imLoa = true;
					voiceChunker.reset();
				}
				break;
			}
			case 'pause_tts':
				voice.pauseSpeaking();
				clearTimeout(bargeTimer);
				bargeTimer = setTimeout(() => {
					bargeTimer = null;
					applyActions(turnTaker.bargeTimeout());
				}, turnTaker.opts.falseInterruptMs);
				break;
			case 'resume_tts':
				voice.resumeSpeaking();
				break;
			case 'listen':
				voice.startListening(true, true);
				break; // hold the paused audio
			case 'abort_listen':
				voice._muteRecognition();
				break; // close recognition; mic reopens after reading
			case 'stop_turn':
				chat().stop();
				break;
			case 'flush_deferred':
				(item.texts || []).forEach((run) => {
					if (voice.ttsEnabled) voice.enqueueSpeak(run, { uncounted: true });
				});
				break;
			case 'speak_filler':
				speakProgress();
				break; // "let me check" when the job is slow
			default:
				break;
		}
	});
}

// Finished hearing -> the director decides: send (returns text), wait, or stop
// (returns "").
function drawVoiceMsg(txt) {
	const actionList = turnTaker.endpoint(txt || '');
	applyActions(actionList);
	const each = actionList.find((item) => item.type === 'commit');
	if (each) fromVoice = true; // next sendMessage comes from the mic
	return each ? each.text : '';
}
let fromVoice = false;
function takeFromVoice() {
	const was = fromVoice;
	fromVoice = false;
	return was;
}

// == Voice settings: modes, Groq listening, Live tier ==
let callMode = 'standard'; // standard | fast | live (from /voice/call, napCaiDatGiong)
// The long-silence gate is on only for the Live path (the Focus toggle is gone):
// after 30 seconds of silence the provider is disconnected to save quota, and
// the first real utterance reconnects. The Basic path has nothing to disconnect,
// so it listens for the whole call. Every callMode change goes through this
// function so the two never drift apart.
listenGate.enabled = false;
function setVoiceMode(modeName) {
	callMode = modeName;
	listenGate.enabled = modeName === 'live';
}

// == Calling (voice-call-spec section 4) == Pressing the mic calls Naota. The
// call bar (goi-thanh.js) above the chat shows where the call stands, with mute
// and hang-up buttons, its state taken from the orb's real sources (turn
// director, attention gate, Live session). Declared with `var` rather than
// let/const because refreshOrb can run before this line, and the temporal dead
// zone would throw.
var callState = {
	engine: 'basic',
	voice_mode: 'standard',
	basic_mode: 'standard',
	live_provider: '',
};
var callMicMuted = false;
// Which conversation a call belongs to. Opening a different one (Partners page,
// history, the bell) does not hang up any more, since the mascot has its own
// hang-up button, so a ChatGPT Live call sticks to the chat it began in:
// reconnects reuse it and its bubbles render only while that chat is visible
// (the server stores every turn there regardless). Reset on hang-up.
var callSessionId = null;
function callOnScreen() {
	return !callSessionId || callSessionId === chat().sid();
}
// Switching conversation mid-call: discard half-heard words while keeping the call alive. What was
// lined up to be sent is the chat pane's own business.
function dropOldSessionWork() {
	if (callMode !== 'live') voice.cancelListening(); // hands-free loop reopens the mic
}
var callStrip = window.NaotaCallBar
	? window.NaotaCallBar.create({
			el: document.getElementById('callBar'),
			t: (keyName, prog) => window.t(keyName, prog),
			onMute: (wantMute) => setMicMuted(wantMute),
			onHangup: () => hangUp(),
		})
	: null;
const LIVE_ENGINE_LABELS = { gemini: 'Gemini', openai: 'OpenAI', 'gpt-live': 'GPT-Live' };
function callRouteName() {
	if (callMode !== 'live') return window.t('call.engine_basic');
	if (callState.engine === 'chatgpt') return 'ChatGPT Live';
	return window.t('call.engine_api', {
		provider: LIVE_ENGINE_LABELS[callState.live_provider] || 'API',
	});
}
function refreshCallBar() {
	if (!callStrip || !talkMode) return;
	const isLive = window.NaotaVoiceLive;
	let snap = 'listening',
		detail = '';
	if (earlyLiveSession)
		snap = 'reconnecting'; // hearing the rest of the wake phrase; line pre-connected
	else if (liveAwaitingWake || listenGate.waiting()) snap = 'waiting_wake';
	else if (turnTaker.state === 'reconnecting') snap = 'reconnecting';
	else if (callMode === 'live' && !(isLive && isLive.isOn())) snap = 'connecting';
	else if (turnTaker.state === 'speaking' || (callMode === 'live' && isLive && isLive.isSpeaking()))
		snap = 'speaking';
	else if (turnTaker.state === 'processing' || liveToolCalls > 0) {
		snap = 'working';
		// ask_naota means "hand off to the main brain", not a tool name users know, so
		// keep "Working".
		if (turnTaker.tool && turnTaker.tool !== 'ask_naota')
			detail = shortToolLabel(turnTaker.tool).label;
	}
	callStrip.setState(snap, detail);
}
// Muting mid-call: Naota can still talk, it just stops listening. Live disables
// the track; on the Basic path listening stops and the mic-keeping loop below
// leaves it closed until unmuted.
function setMicMuted(isMuted) {
	callMicMuted = !!isMuted;
	// The flag lives on voice (voice.muted) and startListening refuses on its own,
	// so the mic-keeping loop needs no knowledge of it.
	voice.muted = callMicMuted && callMode !== 'live';
	if (callMode === 'live') {
		try {
			window.NaotaVoiceLive.setMuted(callMicMuted);
		} catch (err) {}
	} else if (callMicMuted) voice.cancelListening();
	if (callStrip) callStrip.setMuted(callMicMuted);
}
function hangUp() {
	stopHandsFree();
	try {
		if (window.NaotaTts) window.NaotaTts.set(false);
	} catch (err) {}
}
// If Live (ChatGPT Live or Live API) fails to open before it is ready, the call
// moves to the Basic path rather than hanging up, with one notice line (spec
// section 4). The next call still tries the main path first.
function fallBackToStandard(spokenSoFar = '', noteKey = 'call.fallback') {
	if (!voice.isSupported()) {
		stopHandsFree();
		return false;
	}
	setVoiceMode(callState.basic_mode || 'standard');
	chat().flash(window.t(noteKey));
	if (callStrip) callStrip.setEngine(window.t('call.engine_basic'));
	voice.handsFree = true;
	adaptUi.start();
	// What was about to go to Live is kept: the main model receives it as an
	// ordinary turn.
	if (spokenSoFar) chat().send(spokenSoFar);
	else voice.startListening();
	return true;
}
// ChatGPT Live running out mid-call: the server has rested that account until it
// reopens, so ask for the call route again and switch at once to the next one (a
// second ChatGPT account, Live via API key, or Basic answering with the main
// model) instead of reconnecting to the exhausted one and erroring forever.
// Switches per call are capped so two broken routes cannot bounce back and forth
// endlessly.
const ROUTE_SWITCH_LIMIT = 3;
let routeSwitchCount = 0;
async function switchCallRoute(spokenSoFar) {
	if (!talkMode) return false;
	routeSwitchCount++;
	let callInfo = null;
	try {
		callInfo = await fetch('/voice/call', { cache: 'no-store' }).then((resp2) => resp2.json());
	} catch (err) {
		callInfo = null;
	}
	if (!talkMode) return false;
	if (callInfo && callInfo.voice_mode) callState = callInfo;
	if (routeSwitchCount <= ROUTE_SWITCH_LIMIT && callInfo && callInfo.voice_mode === 'live') {
		liveAwaitingWake = false;
		if (callStrip) callStrip.setEngine(callRouteName());
		return startLive(spokenSoFar || '');
	}
	stopLive();
	return fallBackToStandard(
		spokenSoFar || '',
		callInfo && callInfo.detail === 'quota' ? 'call.quota_basic' : 'call.fallback',
	);
}
async function loadVoiceSettings() {
	try {
		// Ear: the server picks it (voice_ear.select_ear) from settings, keys and the
		// main brain, so the browser stops guessing from stt_provider. If /voice/ear
		// fails, treat it as no ear and send the browser's own text as before. Route:
		// the server chooses ChatGPT Live / Live API / Basic (call_route.py), so the mic
		// button's mode is no longer read straight from voice.mode. If /voice/call
		// fails, keep the previous key.
		const [str, earInfo, callInfo] = await Promise.all([
			fetch('/settings').then((resp2) => resp2.json()),
			fetch('/voice/ear')
				.then((resp2) => resp2.json())
				.catch(() => ({})),
			fetch('/voice/call')
				.then((resp2) => resp2.json())
				.catch(() => null),
		]);
		const val2 = (str && str.voice) || {};
		// The Edge voice stored on the server overrides the one this browser remembers.
		// It used to be kept only in localStorage, so a voice chosen on the laptop never
		// reached the phone, which kept its old voice no matter how often the owner
		// saved.
		const voiceSelect = document.getElementById('voiceSel');
		if (
			voiceSelect &&
			val2.edge_voice &&
			val2.edge_voice !== voiceSelect.value &&
			Array.from(voiceSelect.options).some((opt2) => opt2.value === val2.edge_voice)
		) {
			voiceSelect.value = val2.edge_voice;
			voiceSelect.dispatchEvent(new Event('change'));
		}
		const isUpload = !!(earInfo && earInfo.kind === 'upload');
		if (callInfo && callInfo.voice_mode) callState = callInfo;
		const modeName = (callInfo && callInfo.voice_mode) || val2.mode || 'standard';
		if (callMode !== modeName || voice.sttUpload !== isUpload) stopHandsFree();
		setVoiceMode(modeName);
		voice.sttUpload = isUpload;
	} catch (err) {}
}
// A call or dictation in a partner's chat is heard by the ear of that partner's
// own model.
voice.sttSession = () => chat().sid() || '';
loadVoiceSettings();
window.NaotaVoiceMode = { refresh: loadVoiceSettings, get: () => callMode, voice: voice };

// Live tier: pressing the mic opens a direct speech session instead of Web
// Speech. Both sides are transcribed into the chat as normal messages, and the
// orb follows the same director (speaking / listening / calling a tool).
let liveUserMsg = null,
	liveReplyText = '',
	liveReplyBubble = null,
	liveContextTimer = null;
let liveStartCounter = 0;
let liveAwaitingWake = false,
	liveBusyTill = 0;
// Fast reconnect. Measured on a test server, about 5 s passed between the user
// stopping and hearing Naota, about 2.6 s of it spent opening the mic, reaching
// the server, OpenAI building the session and linking audio. So the handshake
// starts as soon as the first words are heard (connectEarly), in parallel with the
// user still talking; once the sentence is final only the mic is attached and
// the sentence sent (resumeEarlySession). That early handshake does not take the
// mic yet (deferMic), because the browser listener is still hearing the end of
// the sentence and a phone lets only one side hold the mic.
let earlyLiveSession = null;
const EARLY_CONNECT_TIMEOUT_MS = 12000; // early connect with no final sentence (noise): close it
// Set once this call has reached Live at least once. After that a failed
// reconnect does not fall back to Basic: ChatGPT Live handles the whole call,
// and Basic speaks with a quite different Edge voice, so Naota would seem to
// switch from a female to a male voice mid-call.
let callConnected = false;
let liveToolCalls = 0;
// Only one capture runs at a time: Live is closed before this free browser
// listener starts. After Live dropped for silence, the first real utterance
// reconnects (attention.wakes); saying "Naota" is no longer required because the
// browser often transcribes it as "Nau ta" and the call could not reconnect.
// That utterance becomes the opening words of the new session (startLive), so
// nothing is lost.
const wakeVoice = new NaotaVoice({
	lang: 'vi-VN',
	inputOnly: true,
	endpointDelay: (txt) => settleFillerLater(txt),
	onInterim: (txt) => {
		if (!liveAwaitingWake || !talkMode) return;
		nhapGiong(txt);
		if (callMode === 'live' && listenGate.wakes(txt)) connectEarly();
	},
	onTranscript: (txt) => {
		const passed = liveAwaitingWake && talkMode && callMode === 'live' && listenGate.wakes(txt);
		try {
			console.debug(
				'[naota] heard while waiting:',
				JSON.stringify(txt),
				passed ? '-> resume' : '-> ignore',
			);
		} catch (err) {}
		nhapGiong('');
		if (passed) continueVoiceFocus(txt);
		else cancelEarlyConnect();
	},
	onError: () => refreshVoiceFocus(),
});

// While waiting, a complete sentence is finalized after 0.7 s of silence instead
// of 1.2 s; the line is already up, so anything said afterwards still reaches
// the model through the mic. An unfinished sentence (ending in "and", a
// comma...) keeps the director's longer wait so the speaker is not cut off.
const FILLER_SETTLE_MS = 700;
function settleFillerLater(txt) {
	const obj = turnTaker.delayFor(txt);
	return obj > turnTaker.opts.minDelay ? obj : Math.min(obj, FILLER_SETTLE_MS);
}
// A reconnect failing mid-call: retry once with the very sentence just spoken
// (so it is not lost); if that fails too, show one line and go back to waiting,
// and speaking again tries again. The reason is already shown in onError's error
// line.
const RECONNECT_RETRY_MS = 800;
function reconnectBroken(txt, tryNo) {
	if (!talkMode) return false;
	if (tryNo < 1) {
		setTimeout(() => {
			if (talkMode && callMode === 'live' && !liveAwaitingWake && !earlyLiveSession)
				startLive(txt, { lanThu: tryNo + 1 });
		}, RECONNECT_RETRY_MS);
		return false;
	}
	chat().flash(window.t('call.reconnect_failed'));
	liveAwaitingWake = true; // listener waits for the next sentence (voiceFocusTick)
	refreshCallBar();
	return false;
}
function connectEarly() {
	if (
		earlyLiveSession ||
		!liveAwaitingWake ||
		!talkMode ||
		callMode !== 'live' ||
		!window.NaotaVoiceLive
	)
		return;
	startLive('', { som: true });
}
function cancelEarlyConnect() {
	const liveSession = earlyLiveSession;
	if (!liveSession) return;
	earlyLiveSession = null;
	clearTimeout(liveSession.henHuy);
	if (liveAwaitingWake) stopLive(); // still waiting: close early line, listen for next
	refreshCallBar();
}
// Wake sentence finalized and the line already pre-connected: release the
// listener's mic, attach it to the session, send the sentence.
async function resumeEarlySession(liveSession, wakePhrase) {
	earlyLiveSession = null;
	clearTimeout(liveSession.henHuy);
	const wasReleased = await wakeVoice.waitForCaptureEnd();
	if (liveSession.ticket !== liveStartCounter || !talkMode) return false;
	if (!wasReleased) {
		stopHandsFree();
		chat().addError(window.t('app.voice_focus_mic_busy'));
		return false;
	}
	liveSession.pendingWake = wakePhrase;
	const passed = await liveSession.promise; // handshake still in progress: wait for it
	if (liveSession.ticket !== liveStartCounter) return false;
	if (!passed) {
		if (talkMode) return callConnected ? reconnectBroken(wakePhrase, 0) : fallBackToStandard();
		return false;
	}
	if (!(await window.NaotaVoiceLive.attachMic())) return false; // mic error: attachMic reports and closes itself
	liveSession.guiCauDanhThuc();
	return true;
}

// Fallback when the device lacks a browser speech recognizer (or it is blocked):
// watch mic volume and reconnect once someone talks. The first sentence's words
// are lost since nothing transcribed them, but the call no longer sticks on
// "Waiting".
let levelWatcher = null,
	levelWatcherFailed = false;
async function startLevelWatch() {
	if (levelWatcher || levelWatcherFailed) return;
	let stopped = false;
	levelWatcher = {
		stop: () => {
			stopped = true;
		},
	}; // placeholder so the 500 ms loop won't open twice
	try {
		const micConstraints = { echoCancellation: true, noiseSuppression: true }; // mic chosen in Settings > Voice
		const micStream = await (window.NaotaAudioDevices
			? window.NaotaAudioDevices.getMic(micConstraints)
			: navigator.mediaDevices.getUserMedia({ audio: micConstraints }));
		const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
		const analyser = audioCtx.createAnalyser();
		analyser.fftSize = 1024;
		audioCtx.createMediaStreamSource(micStream).connect(analyser);
		const samples = new Float32Array(analyser.fftSize),
			levelDetector = new window.NaotaVoiceAttention.SpeechLevel();
		const stopListening = () => {
			clearInterval(pollTimer);
			micStream.getTracks().forEach((run) => run.stop());
			try {
				audioCtx.close();
			} catch (err) {}
		};
		const pollTimer = setInterval(() => {
			analyser.getFloatTimeDomainData(samples);
			let total2 = 0;
			for (let idx = 0; idx < samples.length; idx++) total2 += samples[idx] * samples[idx];
			if (levelDetector.feed(Math.sqrt(total2 / samples.length))) {
				try {
					console.debug('[naota] heard while waiting: speech detected (volume meter) -> resume');
				} catch (err) {}
				stopLevelWatch();
				continueVoiceFocus('');
			}
		}, 100);
		if (stopped) {
			stopListening();
			return;
		}
		levelWatcher = { stop: stopListening };
	} catch (err) {
		levelWatcher = null;
		levelWatcherFailed = true; // mic failed: "tap to continue" button remains
		refreshVoiceFocus();
	}
}
function stopLevelWatch() {
	const watcher = levelWatcher;
	levelWatcher = null;
	levelWatcherFailed = false;
	if (watcher) {
		try {
			watcher.stop();
		} catch (err) {}
	}
}

function refreshVoiceFocus() {
	const btnEl = document.getElementById('giong2TapTiep');
	if (!btnEl) return;
	btnEl.hidden = !talkMode || !listenGate.waiting();
	const canWake =
		callMode !== 'live' || (wakeVoice.isSupported() && !wakeVoice.micHong()) || !levelWatcherFailed;
	btnEl.textContent = window.t(canWake ? 'app.voice_focus_waiting' : 'app.voice_focus_click');
	voiceBtn.classList.toggle('focus-waiting', !btnEl.hidden);
}

function continueVoiceFocus(txt = '') {
	if (!talkMode) return;
	// A click must not finalize the ambient speech already buffered during the wait.
	if (adaptUi.blocked()) {
		adaptUi.resume();
		return;
	}
	if (callMode !== 'live') voice.cancelListening();
	listenGate.start();
	if (liveAwaitingWake) {
		liveAwaitingWake = false;
		stopLevelWatch();
		wakeVoice.cancelListening();
		startLive(txt);
	} else if (callMode !== 'live') {
		voice.startListening();
	}
	refreshVoiceFocus();
	refreshOrb();
}

function voiceFocusTick() {
	if (!talkMode) return;
	// Only foreground replies extend a conversation that is already open. Background
	// notifications cannot reopen it, and stale processing is time-limited for Live
	// providers that never send turn_done.
	const isBusy =
		callMode === 'live'
			? !liveAwaitingWake &&
				(Date.now() < liveBusyTill ||
					liveToolCalls > 0 ||
					(window.NaotaVoiceLive && window.NaotaVoiceLive.isSpeaking()))
			: chat().running() || voice.isSpeaking() || voice.isTranscribing;
	if (isBusy) listenGate.keepActive();
	if (listenGate.waiting() && callMode === 'live' && !liveAwaitingWake) {
		liveAwaitingWake = true;
		stopLive(); // shut provider BEFORE listening for a wake word
		wakeVoice.setRecognitionLang(voice.lang);
	}
	if (liveAwaitingWake) {
		const canListen = wakeVoice.isSupported() && !wakeVoice.micHong();
		if (canListen && !wakeVoice.isListening && !wakeVoice.isTranscribing)
			wakeVoice.startListening(true);
		else if (!canListen) startLevelWatch();
	}
	refreshVoiceFocus();
	refreshOrb();
}
// UI context for the Live session (GPT-Live calls it "share UI context"): the
// same V1 block the main brain gets, pushed on change (sendContext drops
// duplicates), polled every 1.5 s while the mic is open.
function pushLiveContext() {
	try {
		if (!window.NaotaVoiceLive || !window.NaotaVoiceLive.isOn()) return;
		window.NaotaVoiceLive.sendContext(chat().context().trim());
	} catch (err) {}
}
// The spoken reply becomes an ordinary message, once its words are all on screen.
function keepLiveReply() {
	const text = liveReplyText.trim();
	const reply = liveReplyBubble;
	if (!text || !callOnScreen()) return;
	if (!reply) {
		chat().addNaota(text);
		return;
	}
	const keep = (cutOff) => reply.done(text, !!cutOff); // cut off: the words already spoken stay as they are
	if (followState && followState.live && followState.el === reply.el) followState.whenShown = keep;
	else keep();
}
async function startLive(wakePhrase = '', { som: early = false, lanThu: tryNo = 0 } = {}) {
	if (!window.NaotaVoiceLive) {
		alert(window.t('app.live_missing'));
		return false;
	}
	if (!early && earlyLiveSession) return resumeEarlySession(earlyLiveSession, wakePhrase);
	const token = ++liveStartCounter;
	// Web Speech abort completes asynchronously, so on phones wait for it to really
	// release capture. With early connect, skip the wait: the listener is still
	// hearing the sentence out and the session has not taken the mic (deferMic).
	if (!early) {
		const wasReleased = await wakeVoice.waitForCaptureEnd();
		if (token !== liveStartCounter || !talkMode) return false;
		if (!wasReleased) {
			stopHandsFree();
			chat().addError(window.t('app.voice_focus_mic_busy'));
			return false;
		}
	}
	const liveSession = {
		ticket: token,
		pendingWake: wakePhrase,
		readySeen: false,
		promise: null,
		henHuy: 0,
		doiDuong: false,
	};
	let sawReady = false;
	// The wake sentence becomes the opening words, but only once the session is
	// ready; with early connect it arrives after ready.
	liveSession.guiCauDanhThuc = () => {
		if (!liveSession.pendingWake || !liveSession.readySeen || token !== liveStartCounter) return;
		const txt = liveSession.pendingWake;
		liveSession.pendingWake = ''; // some providers fire ready twice
		window.NaotaVoiceLive.sendText(txt);
		if (callOnScreen()) chat().addUser(txt);
		liveBusyTill = Date.now() + 120000;
	};
	if (early) {
		earlyLiveSession = liveSession;
		liveSession.henHuy = setTimeout(() => {
			if (earlyLiveSession === liveSession) cancelEarlyConnect();
		}, EARLY_CONNECT_TIMEOUT_MS);
		refreshCallBar();
	}
	liveToolCalls = 0;
	liveBusyTill = Date.now() + 120000; // setup time limit, cleared by the first ready
	liveReplyText = '';
	liveReplyBubble = null;
	const liveStart = window.NaotaVoiceLive.start({
		deferMic: early,
		sessionId: () => callSessionId || chat().sid(),
		brain() {
			return currentBrainPath();
		},
		language: () => (voice.langAuto ? 'auto' : voice.lang),
		onStarted() {
			voiceBtn.classList.add('recording');
			applyActions(turnTaker.micOn());
			clearInterval(liveContextTimer);
			liveContextTimer = setInterval(pushLiveContext, 1500);
			pushLiveContext();
		},
		onStopped() {
			clearInterval(liveContextTimer);
			liveContextTimer = null;
			nhapGiong('');
			keepLiveReply();
			if (followState && followState.live) endFollow(true);
			liveReplyText = '';
			liveReplyBubble = null;
			voiceBtn.classList.remove('recording');
			applyActions(turnTaker.micOff());
		},
		onReady: (obj) => {
			if (token !== liveStartCounter || !talkMode) return;
			if (!sawReady) {
				sawReady = liveSession.readySeen = true;
				callConnected = true;
				routeSwitchCount = 0;
				liveBusyTill = 0;
				listenGate.keepActive();
			}
			if (obj && obj.session_id && !chat().sid()) chat().setChat(obj.session_id);
			if (obj && obj.session_id && !callSessionId) callSessionId = obj.session_id;
			// Early connect: with the mic not yet attached, the wake sentence waits for
			// resumeEarlySession to send it after attaching.
			if (earlyLiveSession !== liveSession) liveSession.guiCauDanhThuc();
		},
		onSpeakStart: () => applyActions(turnTaker.ttsStart()),
		onSpeakEnd: () => {
			liveBusyTill = 0;
			listenGate.keepActive();
			applyActions(turnTaker.ttsEnd());
		},
		onInterrupted: () => {
			endFollow(true);
			listenGate.keepActive();
			liveBusyTill = Date.now() + 120000;
			liveReplyText = '';
			liveReplyBubble = null;
		},
		// The main brain's complete result (tables, links, files) gets its own bubble:
		// the conversation model reads only a summary aloud, so without it the detailed
		// figures would disappear.
		onToolResult: (tname, txt) => {
			if (!String(txt || '').trim() || !callOnScreen()) return;
			chat().addNaota(txt);
		},
		onTool: (tname, toolStatus) => {
			// A running tool means real work, not idleness: only done, connection close or a
			// user stop may release it, and no arbitrary idle timeout may cancel a
			// legitimate long job.
			if (toolStatus === 'running') liveToolCalls++;
			else {
				liveToolCalls = Math.max(0, liveToolCalls - 1);
				listenGate.keepActive();
			}
			if (toolStatus === 'running') applyActions(turnTaker.toolCall(tname));
			else applyActions(turnTaker.turnDone());
		},
		onTranscript: (speaker, txt, isFinal) => {
			const onScreen = callOnScreen();
			if (speaker === 'user') {
				if (txt.trim()) {
					listenGate.keepActive();
					liveBusyTill = Date.now() + 120000;
				}
				if (!onScreen) return;
				if (isFinal && txt.trim()) {
					nhapGiong('');
					chat().addUser(txt.trim());
				} else nhapGiong(txt);
				return;
			}
			liveReplyText += txt;
			if (!onScreen) return;
			if (!liveReplyBubble) liveReplyBubble = chat().addStream();
			const bubble = liveReplyBubble.el;
			bubble.dataset.md = liveReplyText; // copy yields source markdown, voice chats included
			if (followActive())
				startFollow(bubble, liveReplyText, null, true); // text follows speech
			else {
				bubble.querySelector('.bubble').innerHTML = window.mdToHtml(liveReplyText);
				window.NaotaChatWiring.grew();
			}
		},
		onTurnDone() {
			liveBusyTill = 0;
			listenGate.keepActive();
			keepLiveReply();
			if (followState && followState.live) followState.chuaXong = false; // render fully once speaker is silent
			liveReplyText = '';
			liveReplyBubble = null;
			applyActions(turnTaker.turnDone());
		},
		onError: (note, errCode) => {
			liveBusyTill = 0;
			if (errCode === 'quota' || errCode === 'use_basic') {
				// Not an error worth retrying: this route is exhausted (ChatGPT plan out of
				// quota). Show one quiet line and move to the next route.
				liveSession.doiDuong = true;
				if (earlyLiveSession !== liveSession) chat().flash(String(note || ''));
				applyActions(turnTaker.turnDone());
				// Mid-call with the line up, the provider may leave the dead session open, so
				// close it and move on right away. Before the line is up, the failed-handshake
				// branch below does the same.
				if (sawReady && token === liveStartCounter && talkMode) {
					stopLive();
					switchCallRoute('');
				}
				return;
			}
			if (earlyLiveSession === liveSession) return; // early connect failed: stay silent, final reopens
			chat().addError(
				String(note || '').startsWith('mic:')
					? window.t('app.mic_denied')
					: window.t('app.live_error') + ' ' + note,
			);
			applyActions(turnTaker.turnDone());
		},
		// Closing before ready means it could not open: let the branch below switch to
		// the Basic path.
		onClosed() {
			if (earlyLiveSession === liveSession) {
				earlyLiveSession = null;
				clearTimeout(liveSession.henHuy);
				refreshCallBar();
				return;
			}
			if (!sawReady || token !== liveStartCounter) return;
			if (liveSession.doiDuong && talkMode) {
				switchCallRoute('');
				return;
			} // quota ran out mid-call: next route now
			// A Live link dropping mid-call (network, provider, browser) used to hang up the
			// whole call. Now the call waits as it does after a silence, and speaking
			// reopens Live. Only the Hang up button, the mascot or Esc ends the call.
			if (!talkMode) return;
			chat().flash(window.t('call.dropped'));
			liveAwaitingWake = true; // voiceFocusTick opens the wake listener
			refreshCallBar();
			refreshVoiceFocus();
		},
	});
	liveSession.promise = liveStart;
	const passed = await liveStart;
	if (token !== liveStartCounter) return false;
	if (early) {
		// A failed early connect is dropped and waiting continues: the final sentence
		// opens a fresh session (normal startLive).
		if (!passed && earlyLiveSession === liveSession) {
			earlyLiveSession = null;
			clearTimeout(liveSession.henHuy);
			refreshCallBar();
		}
		return passed;
	}
	if (!passed && liveSession.doiDuong && talkMode)
		return switchCallRoute(liveSession.pendingWake || wakePhrase);
	if (!passed) {
		// Failed to open before ready. At the start of a call, switch to Basic as
		// before. Mid-call, stay on ChatGPT Live, retry and then wait (reconnectBroken),
		// without changing voice.
		if (talkMode && !sawReady)
			return callConnected ? reconnectBroken(wakePhrase, tryNo) : fallBackToStandard();
		stopHandsFree();
	}
	return passed;
}
function stopLive() {
	liveStartCounter++;
	try {
		if (window.NaotaVoiceLive) window.NaotaVoiceLive.stop();
	} catch (err) {}
}

// The background strip (background-strip.js) reports how many jobs are running
// so the orb can show an accurate suffix.
window.NaotaOrb = {
	setBackground: (num) => applyActions(turnTaker.setBackground(num)),
	setVoiceJobs: (num) => setVoiceJobCount(num),
};

// Voice check-ins while background work runs long, so a hands-free user is not
// left wondering whether anything is happening. Rules: the gap grows (25 s, 60,
// 120, then every 180 s); Naota speaks only when the director allows it (nobody
// talking, speaker quiet); only in hands-free with the speaker on, since typing
// users see the background strip. Job counts come from /background, the server's
// own ledger.
let voiceJobCount = 0,
	voiceJobMark = 0,
	checkInCount = 0,
	checkInTimer = null;
const CHECKIN_STEPS = [25000, 60000, 120000]; // then repeat every 180 seconds
function setVoiceJobCount(num) {
	const tally = Math.max(0, parseInt(num, 10) || 0);
	if (tally === voiceJobCount) return;
	const prevCount = voiceJobCount;
	voiceJobCount = tally;
	if (tally > 0 && prevCount === 0) {
		voiceJobMark = Date.now();
		checkInCount = 0;
	}
	if (tally === 0) {
		voiceJobMark = 0;
		checkInCount = 0;
	}
}
function scheduleCheckIn() {
	return checkInCount < CHECKIN_STEPS.length ? CHECKIN_STEPS[checkInCount] : 180000;
}
function checkBackgroundJobs() {
	if (!voiceJobCount || !voiceJobMark) return;
	if (!talkMode || !voice.ttsEnabled) return;
	if (!turnTaker.canSpeakNow()) return; // user is speaking or the speaker is busy
	if (Date.now() - voiceJobMark < scheduleCheckIn()) return;
	// After two minutes, change tone: admit it is taking a while instead of
	// repeating "almost done".
	const labelKey =
		Date.now() - voiceJobMark > 120000 ? 'app.voice_cho_viec_lau' : 'app.voice_cho_viec';
	const options = String(window.t(labelKey) || '')
		.split('|')
		.map((str) => str.trim())
		.filter(Boolean);
	if (!options.length) return;
	checkInCount++;
	voiceJobMark = Date.now();
	// uncounted: a check-in belongs to no answer and is excluded from
	// text-follows-speech counting.
	voice.enqueueSpeak(options[Math.floor(Math.random() * options.length)], { uncounted: true });
}
checkInTimer = setInterval(checkBackgroundJobs, 2000);

// (incoming-call.js) handles "Naota calls you at a set time". Answering means
// pressing the mic, and the call's first line asks Naota to read the reminder
// out. If a call is already on, nothing rings and the message just lands in the
// chat.
let incomingOpener = '';
function takeIncomingOpener() {
	const str = incomingOpener;
	incomingOpener = '';
	return str;
}
function incomingFromReminder(rawText) {
	const incomingCall = window.NaotaIncomingCall;
	const each = incomingCall ? incomingCall.parse(rawText) : null;
	if (!each || talkMode) return false;
	incomingCall.show({
		title: each.title,
		t: window.t,
		onAnswer: () => {
			if (talkMode) return;
			const opener = incomingCall.script(each, window.t);
			if (callMode === 'live') {
				incomingOpener = opener;
				voiceBtn.click();
			} else {
				voiceBtn.click();
				if (talkMode) chat().send(opener);
			}
		},
	});
	return true;
}
function escapeHtml(run) {
	return run
		.replace(/&/g, '&amp;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;')
		.replace(/"/g, '&quot;')
		.replace(/'/g, '&#39;');
}
function shortToolLabel(tool) {
	const rawText = String(tool || '').trim();
	let labelText = rawText || 'Tool',
		category = 'Tool';
	// The CLI sometimes sends the WHOLE running command instead of the tool name.
	// Keep long commands and paths off the status bar: they are noisy and
	// min-content stretches the whole layout.
	if (
		/^(?:\/(?:usr\/)?bin\/)?(?:ba|z|k)?sh(?:\s|$)/i.test(rawText) ||
		/^(?:powershell|pwsh|cmd(?:\.exe)?)(?:\s|$)/i.test(rawText) ||
		/(?:^|__)(?:shell|exec)_command$/i.test(rawText)
	) {
		return { label: 'Terminal', cat: 'Local' };
	}
	if (rawText.includes('pos_')) {
		category = 'POS';
		labelText = 'Pancake POS';
	} else if (/facebook|fb_/i.test(rawText)) {
		category = 'Ads';
		labelText = 'Facebook';
	} else if (/instagram|ig_/i.test(rawText)) {
		category = 'Social';
		labelText = 'Instagram';
	} else if (/youtube|yt_/i.test(rawText)) {
		category = 'Social';
		labelText = 'YouTube';
	} else if (/ga4|analytics/i.test(rawText)) {
		category = 'Web';
		labelText = 'Analytics';
	} else if (/Read|Grep|Glob|vault/i.test(rawText)) {
		category = 'Local';
		labelText = 'Files/Vault';
	} else if (rawText.startsWith('mcp__')) {
		const prog = rawText.split('__');
		if (prog.length >= 3) labelText = prog[2].replace(/_/g, ' ');
		category = 'MCP';
	}
	if (labelText.length > 48) labelText = labelText.slice(0, 47) + '…';
	return { label: labelText, cat: category };
}

// == Knowledge graph (2D canvas) ==
const graphStats = document.getElementById('graphStats');
// Node and link counts shown at the graph's top left. The last values are stored
// so the text can be redrawn once the i18n dictionary arrives: on a freshly
// updated machine the graph often loads BEFORE it, t() returns the raw key
// (`app.graph_stats`) and it would stay that way. An error (models.err) is a
// prebuilt string and is not stored.
//
// The brain picker shows the same numbers: every count drawn here is handed to it
// (`naota:map-counts`; the property serves a picker that loads later), and it answers
// `naota:brain-counts` when the server says the brain holds more notes than were
// counted. The map then carries the same "+" as the picker.
let lastGraphStats = null;
function showGraphStats() {
	if (!lastGraphStats) return;
	const { n, l, capped, whole } = lastGraphStats;
	if (whole) {
		const more = whole.plus ? '+' : '';
		graphStats.textContent = window.t('app.graph_stats_partial', {
			n: n,
			l: l,
			total: whole.notes + more,
			links: whole.links + more,
		});
		return;
	}
	graphStats.textContent = window.t('app.graph_stats', { n: capped ? n + '+' : n, l: l });
}
// `whole`: the brain's own {notes, links, plus} when only a part of it is drawn.
function drawGraphStats(brainValue, num, linkCount, whole) {
	const before = lastGraphStats;
	const capped = !!(before && before.brain === brainValue && before.capped);
	lastGraphStats = { brain: brainValue, n: num, l: linkCount, capped: capped, whole: whole || null };
	showGraphStats();
	window.NaotaMapCounts = { value: brainValue, nodes: (whole && whole.notes) || num || 0, links: (whole && whole.links) || linkCount || 0 };
	window.dispatchEvent(new CustomEvent('naota:map-counts', { detail: window.NaotaMapCounts }));
}
window.addEventListener('naota:i18n', showGraphStats);
window.addEventListener('naota:brain-counts', (ev) => {
	const told = ev.detail || {};
	if (!lastGraphStats || lastGraphStats.brain !== told.value) return;
	lastGraphStats.capped = !!told.capped;
	showGraphStats();
});
const graphSource = document.getElementById('graphSource');
let graphInstance = null;

let lib2dLoading = null;
function load2dLibrary() {
	// force-graph + d3-force, self hosted, no WebGL
	if (window.ForceGraph) return Promise.resolve();
	if (lib2dLoading) return lib2dLoading;
	lib2dLoading = new Promise((done) => {
		const str = document.createElement('script');
		// Self hosted: unpkg measured ~0.7s on the boot path. `?v=`: the version is part
		// of the file name so the browser can cache it indefinitely; without the key
		// every start revalidated with the server before drawing the graph.
		str.src = '/static/vendor/force-graph-1.51.4.min.js?v=1.51.4';
		str.onload = done;
		str.onerror = done;
		document.head.appendChild(str);
	});
	return lib2dLoading;
}

async function startGraph() {
	const canvas2d = document.getElementById('na-graph2d');
	if (canvas2d) canvas2d.style.display = 'block'; // "" falls back to CSS #na-graph2d{display:none}, hiding it
	await load2dLibrary();
	if (!window.ForceGraph) {
		graphStats.innerHTML =
			ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.graph_lib_err');
		return;
	}
	graphInstance = new NaotaGraph(canvas2d); // load() calls resize() internally
	await rebuildGraph();
	// when the app opens directly on a management page (remembered from last time),
	// console.js asks "should the graph run?" BEFORE the graph exists, so it kept
	// rendering 60 frames per second behind that page. Ask again now that it is
	// there.
	try {
		if (window.NaotaRecomputeGraph) window.NaotaRecomputeGraph();
	} catch (err) {}
}

// The brain graph is built the FIRST time the home screen is in view, not on
// every start. Opening the app on Chat or Partners (the page remembered from
// last time) used to download the whole graph, load the library and run its
// warm-up physics on the main thread for an unseen screen; with 2,600 notes that
// was a 770 KB response and a 255 ms block on desktop, about a second on a
// phone, every start. console.js reports the opening page
// (NaotaCockpit.firstPage) and calls veManChinh() on each later visit to home.
let graphBuildPromise = null;
function graphReady() {
	if (!graphBuildPromise) graphBuildPromise = startGraph().then(watchGraph).catch(watchGraph);
	return graphBuildPromise;
}
// Fallback: console.js never reported the first page (it hit a script error) and
// the home screen is visible.
function graphIfHome() {
	if (!graphBuildPromise && mainPaneOpen()) graphReady();
}

// Clicking a graph node makes Naota open and work on that note in the vault
window.onGraphNodeClick = (graphNode) => {
	if (!graphNode || !graphNode.path) return;
	const relInBrain = (graphNode.path || '').split('/').slice(1).join('/') || graphNode.path; // drop the root segment -> brain relative path
	if (typeof window.NaotaOpenNote === 'function')
		window.NaotaOpenNote(relInBrain); // open the tree editor (WYSIWYG + tools)
	else showNodePopup(graphNode); // fallback when the tree editor is not ready
};

// == Graph node read/edit popup == Node.path is "<root folder name>/<path>"; the
// root segment is dropped to match /files relative paths. Reads via /files/read,
// saves via /files/write (same as the Files page).
let nodeModalEl = null;
function nodeModalOnce() {
	if (nodeModalEl) return nodeModalEl;
	const rules = [
		'.node-modal { position: fixed; inset: 0; z-index: 600; display: none; align-items: center; justify-content: center; background: var(--scrim); backdrop-filter: blur(3px); padding: 24px }',
		'.node-modal.open { display: flex }',
		'.node-card { width: min(820px, 94vw); max-height: 88vh; display: flex; flex-direction: column; background: var(--panel-solid); border: 1px solid var(--border); border-radius: 14px; box-shadow: 0 24px 70px rgba(0, 0, 0, .6); overflow: hidden }',
		'.node-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--border) }',
		'.node-title { font-family: var(--font); font-weight: 700; font-size: 16px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap }',
		'.node-actions { display: flex; align-items: center; gap: 6px; flex: none }',
		'.nm-btn { background: var(--surface-2); border: 1px solid var(--border); color: var(--text2); border-radius: 8px; padding: 5px 11px; cursor: pointer; font-size: 13px; text-decoration: none; display: inline-block; white-space: nowrap }',
		'.nm-btn:hover { color: var(--accent-ink); border-color: var(--accent) }',
		'.node-path { padding: 6px 14px; font-size: 12px; color: var(--text3); border-bottom: 1px solid var(--border); overflow: hidden; text-overflow: ellipsis; white-space: nowrap }',
		'.node-body { flex: 1 1 auto; min-height: 0; display: flex }',
		'.node-body textarea { width: 100%; min-height: 56vh; flex: 1; background: var(--field-bg); color: var(--text); border: none; outline: none; padding: 14px; font: 14px/1.6 ui-monospace, Consolas, monospace; resize: none }',
		'.node-msg { padding: 22px; color: var(--text2); font-size: 15px; line-height: 1.6 }',
	];
	const sheet = document.createElement('style');
	sheet.textContent = rules.join('\n');
	document.head.appendChild(sheet);
	const button = (id, inner) => `<button class="nm-btn" id="${id}" type="button">${inner}</button>`;
	const modal = document.createElement('div');
	modal.className = 'node-modal';
	modal.id = 'nodeModal';
	modal.innerHTML = [
		'<div class="node-card"><div class="node-head">',
		'<span class="node-title" id="nodeTitle"></span><span class="node-actions">',
		`<a class="nm-btn" id="nodeOpenTab" target="_blank" rel="noopener">↗ ${window.t('app.new_tab')}</a>`,
		button('nodeSave', `${ic('save')} ${window.t('common.save')}`),
		button('nodeCloseBtn', ic('x')),
		'</span></div>',
		'<div class="node-path" id="nodePath"></div><div class="node-body" id="nodeBody"></div>',
		'</div>',
	].join('');
	document.body.appendChild(modal);
	modal.addEventListener('click', (ev) => {
		if (ev.target === modal) hideNodePopup();
	});
	modal.querySelector('#nodeCloseBtn').addEventListener('click', hideNodePopup);
	nodeModalEl = modal;
	return modal;
}
function hideNodePopup() {
	if (nodeModalEl) nodeModalEl.classList.remove('open');
}
async function showNodePopup(graphNode) {
	const msg = nodeModalOnce();
	const brainPath = currentBrainPath();
	const relPath = (graphNode.path || '').split('/').slice(1).join('/') || graphNode.path || '';
	msg.querySelector('#nodeTitle').textContent = graphNode.label || relPath || 'Note';
	msg.querySelector('#nodePath').textContent = relPath;
	const fileUrl = `/files/raw?brain=${encodeURIComponent(brainPath)}&path=${encodeURIComponent(relPath)}`;
	msg.querySelector('#nodeOpenTab').href = fileUrl;
	const payload = msg.querySelector('#nodeBody');
	const saveButton = msg.querySelector('#nodeSave');
	saveButton.style.display = 'none';
	payload.innerHTML = `<div class="node-msg">${window.t('models.opening')}</div>`;
	msg.classList.add('open');
	let obj = {};
	try {
		obj = await (
			await fetch(
				`/files/read?brain=${encodeURIComponent(brainPath)}&path=${encodeURIComponent(relPath)}`,
			)
		).json();
	} catch (err) {
		payload.innerHTML = `<div class="node-msg">${window.t('app.file_open_err')} ${escapeHtml(String((err && err.message) || err))}</div>`;
		return;
	}
	if (!obj || obj.error || obj.editable === false) {
		payload.innerHTML = `<div class="node-msg">${escapeHtml((obj && obj.error) || window.t('app.file_not_editable'))} · <a href="${fileUrl}" target="_blank" style="color:var(--accent-ink)">${window.t('app.open_in_new_tab')}</a></div>`;
		return;
	}
	payload.innerHTML = '<textarea id="nodeText" spellcheck="false"></textarea>';
	payload.querySelector('#nodeText').value = obj.content || '';
	saveButton.style.display = '';
	saveButton.innerHTML = ic('save') + ' ' + window.t('common.save');
	saveButton.onclick = async () => {
		saveButton.textContent = window.t('settings.saving');
		const form = new FormData();
		form.append('brain', brainPath);
		form.append('path', relPath);
		form.append('content', payload.querySelector('#nodeText').value);
		let resp2 = {};
		try {
			resp2 = await (await fetch('/files/write', { method: 'POST', body: form })).json();
		} catch (err) {
			resp2 = { error: (err && err.message) || window.t('app.err_low') };
		}
		saveButton.innerHTML =
			resp2 && resp2.ok
				? ic('check', { cls: 'hinh-on' }) + ' ' + window.t('proj.instr_saved')
				: ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.err_cap');
		setTimeout(() => {
			saveButton.innerHTML = ic('save') + ' ' + window.t('common.save');
		}, 1600);
	};
	setTimeout(() => {
		try {
			payload.querySelector('#nodeText').focus();
		} catch (err) {}
	}, 30);
}
async function rebuildGraph() {
	if (!graphInstance) return;
	const waitWords = window.t('common.loading');
	graphStats.textContent = waitWords === 'common.loading' ? '…' : waitWords; // no dictionary yet
	const selectVal = graphSource.value;
	const searchQuery = selectVal.startsWith('path:')
		? `path=${encodeURIComponent(selectVal.slice(5))}`
		: `source=${selectVal}`;
	try {
		const pkt = await graphInstance.load(searchQuery);
		const statNums = pkt.stats || {};
		const whole = statNums.left_out > 0
			? { notes: statNums.all_notes, links: statNums.all_links, plus: !!statNums.scan_capped }
			: null;
		drawGraphStats(selectVal, statNums.total_notes, statNums.total_links, whole);
		drawConceptLabels(pkt.categories || [], statNums.total_notes || 0);
	} catch (err) {
		lastGraphStats = null;
		graphStats.textContent = window.t('models.err') + ' ' + err.message;
	}
}
// -- Work only VISIBLE on the home screen: deferred while a management page is
// open -- A brain switch changes the whole cockpit: graph, memory count, partner
// count, vault structure flag, all of which are only SEEN on home. Running them
// while the user is on the Partners page hurts twice: a heavy /graph plus
// repeated /agents /skills /workflows compete with the open page (the browser
// allows only 6 connections at once), then the graph library runs warmupTicks
// SYNCHRONOUSLY over every node, freezing the screen for seconds on a blank
// white page. This was reported after switching brains on Partners. So defer;
// run on return to home, once, for the latest switch only.
let cockpitPending = false;
function mainPaneOpen() {
	// If the current page is unknown (console.js not built yet), run as before: one
	// extra pass beats leaving the home screen numbers stuck forever.
	try {
		return !(window.NaotaNav && window.NaotaNav.active) || window.NaotaNav.active() === 'home';
	} catch (err) {
		return true;
	}
}
function refreshMainPane() {
	if (!mainPaneOpen()) {
		cockpitPending = true;
		// The counter lives inside the graph, which is hidden here, but the old brain's
		// figures must never appear for the new brain on return: show a dash until the
		// real count comes in.
		graphStats.textContent = '-';
		return;
	}
	cockpitPending = false;
	rebuildGraph();
	watchGraph(); // watch the new source in realtime
	fetchMemoryStats(); // memory is per vault, so the count changes too
	loadBrainStats(); // agents/skills/workflows are per vault
	probeVault(); // check the newly chosen vault's structure
}
// Called by console.js on each page change: arriving on home pays off the
// deferred brain switch.
window.NaotaCockpit = {
	veManChinh() {
		graphReady();
		if (cockpitPending) refreshMainPane();
	},
	dangCho: () => cockpitPending,
	// The page the app booted on (console.js). Only home shows the graph.
	firstPage(sessId) {
		if (sessId === 'home') graphReady();
	},
};

// Whether the current page BORROWS the chat pane and opens its own session
// (Partners: agent:<slug> or workflow:<slug>; Coding: the repo's session). That
// session is NOT the brain's main conversation.
function pageKeepsChat() {
	try {
		return !!(window.NaotaNav && window.NaotaNav.giuKhungChat && window.NaotaNav.giuKhungChat());
	} catch (err) {
		return false;
	}
}
// The chat follows the brain the owner picks. The change event also fires when the option of the
// brain already in use appears in the list; that is startup, not a switch.
let prevBrainPath = currentBrainPath();
graphSource.addEventListener('change', () => {
	localStorage.setItem('naota.graphSource', graphSource.value);
	const newBrain = currentBrainPath();
	if (newBrain !== prevBrainPath) {
		prevBrainPath = newBrain;
		window.NaotaChatFrame.brainChanged(newBrain);
	} else window.NaotaChatFrame.brainsLoaded();
	refreshMainPane();
});

// == Realtime graph watch: nodes appear as the brain creates notes ==
let graphSocket = null;
let graphRetryTimer = null;
function watchGraph() {
	if (graphSocket) {
		try {
			graphSocket.onclose = null;
			graphSocket.close();
		} catch (err) {}
		graphSocket = null;
	}
	clearTimeout(graphRetryTimer);
	const selectVal = graphSource.value;
	const searchText = selectVal.startsWith('path:')
		? `path=${encodeURIComponent(selectVal.slice(5))}`
		: `source=${encodeURIComponent(selectVal)}`;
	graphSocket = new WebSocket(`${SOCKET_ORIGIN}/ws/graph?${searchText}`);
	graphSocket.onmessage = (ev) => {
		let msg;
		try {
			msg = JSON.parse(ev.data);
		} catch (ignored) {
			return;
		}
		if (msg.type !== 'graph_add' || !graphInstance) return;
		const before = graphInstance.nodeStats();
		const resp2 = graphInstance.addOrUpdate(msg.node, msg.linkTargets, msg.isNew);
		if (resp2 && resp2.created) {
			const str = graphInstance.nodeStats();
			const whole = lastGraphStats && lastGraphStats.whole;
			if (whole) {
				whole.notes += str.nodes - before.nodes;
				whole.links += Math.max(0, str.links - before.links);
			}
			drawGraphStats(selectVal, str.nodes, str.links, whole);
			// Briefly pulse the label to signal a new note
			graphStats.classList.add('pulse');
			setTimeout(() => graphStats.classList.remove('pulse'), 700);
		}
	};
	graphSocket.onclose = () => {
		graphRetryTimer = setTimeout(watchGraph, 3000);
	};
	graphSocket.onerror = () => {
		try {
			graphSocket.close();
		} catch (err) {}
	};
}

// == Vault structure check (Phase 1) ==
const vaultBanner = document.getElementById('vaultBanner');
const vbText = document.getElementById('vbText');
const vaultInitBtn = document.getElementById('baokhoInit');

async function probeVault() {
	try {
		const obj = await (
			await fetch(`/vault/check?brain=${encodeURIComponent(currentBrainPath())}`)
		).json();
		if (obj.ok && obj.missing === 0) {
			vaultBanner.classList.remove('show');
		} else {
			const missing = obj.items
				.filter((idx) => !idx.present)
				.map((idx) => idx.label)
				.join(', ');
			vbText.textContent = obj.ok
				? window.t('app.vault_ok_missing', { miss: missing })
				: window.t('app.vault_bad', { miss: missing });
			vaultBanner.classList.add('show');
		}
	} catch (err) {}
}

vaultInitBtn.addEventListener('click', async () => {
	vaultInitBtn.disabled = true;
	const prevTurn = vaultInitBtn.textContent;
	vaultInitBtn.textContent = window.t('app.creating');
	try {
		const form = new FormData();
		form.append('brain', currentBrainPath());
		const obj = await (await fetch('/vault/init', { method: 'POST', body: form })).json();
		if (obj.ok) {
			vbText.innerHTML = `${ic('check', { cls: 'hinh-on' })} ${window.t('app.created')} ${escapeHtml((obj.created || []).join(', ') || window.t('app.already_full'))}`;
			vaultInitBtn.style.display = 'none';
			setTimeout(() => {
				vaultBanner.classList.remove('show');
				vaultInitBtn.style.display = '';
				probeVault();
			}, 2500);
		}
	} catch (err) {}
	vaultInitBtn.textContent = prevTurn;
	vaultInitBtn.disabled = false;
});

document
	.getElementById('baokhoDong')
	.addEventListener('click', () => vaultBanner.classList.remove('show'));

// Theme change swaps the category palette, but the "% Vault" text got its color
// inline at build time, so repaint it; otherwise labels keep the bright
// dark-theme color and look washed out on the light theme. graph.js fires
// "naota-catcolors-change" AFTER swapping the palette.
window.addEventListener('naota-catcolors-change', function recolorConceptLabels() {
	const colorMap = window.__naotaCatMap || {};
	document.querySelectorAll('#ykienLabels .ykien-nhan2').forEach((elem) => {
		const fireEl = elem.querySelector('.tro2-fire');
		const color = colorMap[elem.dataset.cat || ''];
		if (fireEl && color) fireEl.style.setProperty('--cat', color);
	});
});

// Concept labels (HUD brain regions) around the orb, using REAL numbers. Keep
// the last drawn categories so rotating a phone can lay them out again: label
// count and radius depend on the brain area's WIDTH, and this function otherwise
// runs only when the graph loads.
let categoriesCache = null;

function drawConceptLabels(cats, totalCount) {
	const labelsBox = document.getElementById('ykienLabels');
	labelsBox.innerHTML = '';
	if (cats) categoriesCache = { categories: cats, total: totalCount };
	if (!cats || !cats.length) return;
	const denominator = totalCount || cats.reduce((str, each) => str + each.count, 0);

	// On a phone the brain area is only about 228px tall and 390px wide. Placing all
	// 8 desktop size labels there covered the frame, long names ("BRAIN DEFAULT")
	// ran off the right edge, and the graph, the only thing worth seeing, got
	// squeezed into a central lump; this actually happened. When narrow, place 4
	// labels in the four corners and pull the radius inside the edges.
	const hostEl = labelsBox.parentElement;
	const hostW = (hostEl && hostEl.clientWidth) || window.innerWidth || 900;
	const hostH = (hostEl && hostEl.clientHeight) || 600;
	const narrow = hostW < 620 || hostH < 320;
	const num = Math.min(cats.length, narrow ? 4 : 8);
	const radX = narrow ? 33 : 40;
	const radY = narrow ? 34 : 32;
	const centerY = narrow ? 44 : 45;
	// Lay labels on an arc OPEN AT THE BOTTOM, leaving a bottom center gap for "SẴN
	// SÀNG" and the stats strip, so no label ever sits on top of the status text.
	const gapAngle = ((narrow ? 104 : 76) * Math.PI) / 180; // bottom gap (wider when narrow)
	const arcSpan = Math.PI * 2 - gapAngle; // remaining arc for the labels
	const startAngle = Math.PI / 2 + gapAngle / 2; // from bottom left, over the top, to bottom right
	for (let idx = 0; idx < num; idx++) {
		const each = cats[idx];
		const fraction = num === 1 ? 0.5 : idx / (num - 1);
		const theta = startAngle + fraction * arcSpan;
		const other = 50 + Math.cos(theta) * radX;
		const posY = centerY + Math.sin(theta) * radY;
		const sharePct = denominator ? Math.round((each.count / denominator) * 100) : 0;
		const elem = document.createElement('div');
		elem.className = 'ykien-nhan2';
		elem.style.left = other + '%';
		elem.style.top = posY + '%';
		// Color the "% Vault" text with that folder's node color (from the graph's
		// category palette) so each color maps visibly to a folder. Store categoryKey on the
		// node too so a theme change can recolor it (see recolorConceptLabels).
		const categoryKey = each.name
			.replace(/^\d+\s*[-_.]\s*/, '')
			.trim()
			.toLowerCase();
		const categoryColor = (window.__naotaCatMap || {})[categoryKey];
		elem.dataset.cat = categoryKey;
		elem.innerHTML =
			`<div class="tro2-ten">${escapeHtml(each.name.toUpperCase())}</div>` +
			`<div class="tro2-phu">${escapeHtml(window.t('app.cl_notes', { n: each.count }))} · <span class="tro2-fire"${categoryColor ? ` style="--cat:${categoryColor}"` : ''}>${escapeHtml(window.t('app.cl_share', { p: sharePct }))}</span></div>`;
		// Clicking a category label highlights that cluster in the graph.
		elem.style.cursor = 'pointer';
		elem.title = window.t('app.spotlight_cluster', { ten: each.name });
		elem.onclick = () => {
			const graphApi = window.__naotaGraph;
			if (!graphApi || typeof graphApi.spotlightCategory !== 'function') return;
			const labelKey = each.name
				.replace(/^\d+\s*[-_.]\s*/, '')
				.trim()
				.toLowerCase();
			const enabled = graphApi._catFilter === labelKey;
			graphApi.spotlightCategory(enabled ? null : each.name);
			labelsBox
				.querySelectorAll('.ykien-nhan2')
				.forEach((obj) => obj.classList.remove('cl-active'));
			if (!enabled) elem.classList.add('cl-active');
		};
		labelsBox.appendChild(elem);
		if (narrow) keepLabelClear(elem, hostEl);
		setTimeout(() => elem.classList.add('show'), 120 + idx * 110);
	}
}

// On a phone the counter, the buttons at the right edge and the state line ("ĐANG CHỜ BẠN")
// sit a few pixels from the corner labels, and the brain area can be 160 to 280px tall, so a
// percentage alone lets them print over each other. Move a label the few pixels it needs.
const LABEL_GAP = 4;
function keepLabelClear(elem, hostEl) {
	if (!hostEl || !hostEl.clientWidth) return; // the home screen is hidden: nothing to measure
	const host = hostEl.getBoundingClientRect();
	const boxOf = (node) => (node && node.getClientRects().length ? node.getBoundingClientRect() : null);
	const halfW = elem.offsetWidth / 2;
	const halfH = elem.offsetHeight / 2;
	const counter = boxOf(graphStats);
	const stateLine = boxOf(orbState);
	const top = (counter ? counter.bottom - host.top : 0) + LABEL_GAP + halfH;
	const bottom = (stateLine ? stateLine.top - host.top : host.height) - LABEL_GAP - halfH;
	const posY = Math.max(top, Math.min(bottom, (parseFloat(elem.style.top) / 100) * host.height));
	let right = host.width - LABEL_GAP;
	hostEl.querySelectorAll('.nao-phu2-bat').forEach((button) => {
		const box = boxOf(button);
		if (!box) return;
		const beside = box.top - host.top < posY + halfH && box.bottom - host.top > posY - halfH;
		if (beside) right = Math.min(right, box.left - host.left - LABEL_GAP);
	});
	const posX = Math.min(right - halfW, (parseFloat(elem.style.left) / 100) * host.width);
	elem.style.top = posY + 'px';
	elem.style.left = Math.max(LABEL_GAP + halfW, posX) + 'px';
}

// Rotating the phone or expanding/collapsing the brain area changes the width,
// so label count and radius must be recomputed. Debounced, since resize fires
// dozens of times a second.
let categoriesTimer = null;
window.addEventListener('resize', () => {
	if (categoriesTimer) clearTimeout(categoriesTimer);
	categoriesTimer = setTimeout(() => {
		if (categoriesCache) drawConceptLabels(categoriesCache.categories, categoriesCache.total);
	}, 220);
});

// Custom brain folders, saved in localStorage and listed in the dropdown. An
// <option> accepts TEXT only, not SVG, so this is the one place in the dashboard
// without icons. External folders are separated from real brains with
// <optgroup>, plain HTML that renders correctly everywhere and keeps all the
// meaning the old folder icon carried.
function readCustomBrains() {
	const brainList = JSON.parse(localStorage.getItem('naota.brains') || '[]');
	// Remove the old group and options
	const prevGroup = graphSource.querySelector('optgroup[data-custom-group]');
	if (prevGroup) prevGroup.remove();
	[...graphSource.querySelectorAll('option[data-custom]')].forEach((opt2) => opt2.remove());
	if (!brainList.length) return;
	const group = document.createElement('optgroup');
	group.label = window.t('app.external_folder');
	group.dataset.customGroup = '1';
	brainList.forEach((node) => {
		const optionEl = document.createElement('option');
		optionEl.value = 'path:' + node.path;
		optionEl.textContent = node.name;
		optionEl.dataset.custom = '1';
		group.appendChild(optionEl);
	});
	graphSource.appendChild(group);
}
function addCustomBrain(folderPath) {
	const brainList = JSON.parse(localStorage.getItem('naota.brains') || '[]');
	if (brainList.some((node) => node.path === folderPath)) return;
	const tname =
		folderPath
			.replace(/[\\/]+$/, '')
			.split(/[\\/]/)
			.pop() || folderPath;
	brainList.push({ name: tname, path: folderPath });
	localStorage.setItem('naota.brains', JSON.stringify(brainList));
	readCustomBrains();
}
readCustomBrains();
// Restore the previously chosen folder (default: brain)
(function loadGraphSource() {
	const storedVal = localStorage.getItem('naota.graphSource');
	if (storedVal && [...graphSource.options].some((opt2) => opt2.value === storedVal)) {
		graphSource.value = storedVal;
	} else if (storedVal && storedVal.startsWith('path:') && storedVal.length > 5) {
		// A brain inside BRAINS_DIR: its option only appears after GET /brains
		// (brains-ui.js), once every page has started. Falling back to Brain Default
		// here sent the open page's first requests to the wrong brain, and if /brains
		// failed (page opened during a server restart after an update) the whole visit
		// stayed there: the Teams page listed another brain's teams and created new ones
		// in it, as a user reported. Instead select the saved brain under a provisional
		// option; brains-ui.js replaces it with the real one, or visibly falls back to
		// Brain Default if the brain is gone.
		const folder = storedVal.slice(5);
		const tname =
			folder
				.replace(/[\\/]+$/, '')
				.split(/[\\/]/)
				.pop() || folder;
		const optionEl = document.createElement('option');
		optionEl.value = storedVal;
		optionEl.textContent = tname;
		optionEl.dataset.brain = '1';
		optionEl.dataset.pending = '1';
		optionEl.dataset.brainName = tname;
		optionEl.dataset.brainLabel = tname;
		const group = graphSource.querySelector('optgroup');
		if (group) graphSource.insertBefore(optionEl, group);
		else graphSource.appendChild(optionEl);
		graphSource.value = storedVal;
	} else {
		graphSource.value = 'brain';
	}
	// Every later `change` is compared against this, so it must begin from the brain
	// actually in use, not the select's value before this restore (otherwise a later
	// switch to Brain Default would keep the previous brain's chat).
	prevBrainPath = currentBrainPath();
})();

// == Folder picker modal ==
const folderModal = document.getElementById('folderModal');
const fmList = document.getElementById('fmList');
const fmPath = document.getElementById('fmPath');
const fmHint = document.getElementById('fmHint');
let browsePath = '';

async function browseFolder(folderPath) {
	fmHint.textContent = window.t('common.loading');
	try {
		const response = await fetch(`/browse?path=${encodeURIComponent(folderPath || '')}`);
		const pkt = await response.json();
		browsePath = pkt.path || '';
		fmPath.textContent = browsePath || window.t('app.drives');
		fmList.innerHTML = '';
		if (pkt.parent !== null && pkt.parent !== undefined) {
			const upper = document.createElement('div');
			upper.className = 'fm-row up';
			upper.innerHTML = `<span class="fm-name">${ic('arrow-up')} ${window.t('app.up_one_level')}</span>`;
			upper.onclick = () => browseFolder(pkt.parent);
			fmList.appendChild(upper);
		}
		(pkt.dirs || []).forEach((obj) => {
			const rowEl = document.createElement('div');
			rowEl.className = 'fm-row';
			const mdTag = obj.md ? `<span class="fm-md">${obj.md} .md</span>` : '';
			rowEl.innerHTML = `<span class="fm-name">${ic('folder')} ${escapeHtml(obj.name)}</span>${mdTag}`;
			rowEl.onclick = () => browseFolder(obj.path);
			fmList.appendChild(rowEl);
		});
		fmHint.textContent = pkt.here_md
			? window.t('app.md_here', { count: Number(pkt.here_md) })
			: pkt.error || window.t('app.pick_notes_folder');
	} catch (err) {
		fmHint.textContent = window.t('models.err') + ' ' + err.message;
	}
}

document.getElementById('chonThumucNut').addEventListener('click', () => {
	folderModal.classList.add('open');
	browseFolder('');
});
document
	.getElementById('tepDong')
	.addEventListener('click', () => folderModal.classList.remove('open'));
folderModal.addEventListener('click', (ev) => {
	if (ev.target === folderModal) folderModal.classList.remove('open');
});
document.getElementById('tepUse').addEventListener('click', () => {
	if (!browsePath) return;
	addCustomBrain(browsePath);
	graphSource.value = 'path:' + browsePath;
	localStorage.setItem('naota.graphSource', graphSource.value);
	folderModal.classList.remove('open');
	// ANNOUNCE THE BRAIN SWITCH like every other path, rather than just redrawing
	// the graph. Setting `.value` directly fires no `change` event, so the old code
	// switched brains while the chat kept the previous brain's conversation, the
	// Partners page still listed its assistants and the file tree stayed stale;
	// everything tied to the brain listens to this select.
	graphSource.dispatchEvent(new Event('change'));
});
window.addEventListener('resize', () => {
	if (graphInstance) graphInstance.resize();
});

let stopBtnStamp = 0;
// Pump interval when nothing is changing. Requesting a frame every frame meant
// 60 idle callbacks per second, and each frame also forced the browser to
// advance every CSS animation on the page. When both sides are silent and no
// caption is tracking a voice, six passes a second are enough (the stop button
// below already refreshed at that rate); any audio level or caption restores
// per-frame updates.
const LEVEL_IDLE_MS = 160;
function pumpLevel() {
	let isLive = false;
	// Redraw only when a level is present or the previous one is still decaying;
	// silence on both ends leaves the graph nothing to paint.
	const micLevel = voice.getLevel();
	if (micLevel > 0) isLive = true;
	if (graphInstance && (micLevel > 0 || (graphInstance.level || 0) > 0.001)) {
		graphInstance.setLevel(micLevel);
		isLive = true;
	}
	if (followState) isLive = true;
	if (followState && stopBtnStamp % 3 === 0) followTick(); // caption follows speech about 20x per second
	// Refresh the stop button about 6 times a second, also while Naota is speaking.
	if (!isLive || stopBtnStamp % 10 === 0) {
		window.NaotaChatWiring.syncButtons();
		// The orb state comes from real events: voice.js fires onSpeakEnd once its queue
		// drains. Safety net: if audio has gone quiet but the director still thinks
		// speech is running (say the browser swallowed the ended event), force it back
		// to the true state.
		if (turnTaker.speaking && !voice.isSpeaking() && !voice.isPaused())
			applyActions(turnTaker.ttsEnd());
		if (talkMode) chat().quiet(); // sends what waits for the speaker, should an audio event get lost
	}
	stopBtnStamp++;
	if (isLive) requestAnimationFrame(pumpLevel);
	else setTimeout(pumpLevel, LEVEL_IDLE_MS);
}

// == Starfield nebula background, brightening with the voice ==
let thinkingOn = false;

// Two background palettes. Dark is space: white stars blended additively over
// black. Light is paper: same layout (central halo, floor grid, scattered
// specks) but drawn in dark ink with normal blending over ivory. Simply
// inverting fails, since "lighter" on white turns everything flat white and
// white stars vanish.
const DARK_SKY = {
	stars: ['#ffffff', '#c9b3ff', '#b8a3ff', '#d6c9ff'],
	starOp: 'lighter', // additive: overlapping stars glow brighter
	starMax: 0.85,
	haloIn: [140, 90, 230], // central halo, pulses with the voice
	haloMid: [90, 60, 170],
	haloOut: 'rgba(8,6,20,0)',
	haloBase: 0.1,
	haloGain: 0.12,
	grid: [165, 115, 230],
	gridBase: 0.13,
	gridGain: 0.1,
	ring: [70, 200, 255],
	ringGain: 1,
};
const LIGHT_SKY = {
	// Paper dust specks in muted violet-grey and brown-grey: dark enough to notice,
	// light enough not to look like smudges.
	stars: ['#8e86a6', '#a79ab8', '#b9a99a', '#7e7694'],
	starOp: 'source-over', // paper needs normal blending, not additive
	starMax: 0.42,
	haloIn: [124, 58, 237],
	haloMid: [232, 93, 31], // warm peach ring around the lavender halo
	haloOut: 'rgba(255,255,255,0)',
	haloBase: 0.05,
	haloGain: 0.07,
	grid: [96, 74, 150],
	gridBase: 0.13,
	gridGain: 0.08,
	ring: [20, 110, 160],
	ringGain: 1.5,
};

function startStarfield() {
	const canvas = document.getElementById('na-starfield');
	if (!canvas) return;
	const audioCtx = canvas.getContext('2d');
	let starList = [];
	let palette = DARK_SKY;
	let widthPx = 0,
		heightPx = 0,
		pixelRatio = 1,
		lastFrame = 0;
	const STARS_IDLE_MS = 250;
	const STARS_PARKED_MS = 400; // recheck interval while parked, only without a waker
	let sizeWatch = false; // a ResizeObserver reports panel size changes
	let needsMeasure = true; // size may be stale: remeasure on the next draw
	const toRgba = (each, item) => `rgba(${each[0]},${each[1]},${each[2]},${item})`;

	function drawStars() {
		// Only colours change; position and twinkle phase stay, so switching theme does
		// not make the sky jump.
		starList.forEach((str) => {
			str.c = palette.stars[str.ci % palette.stars.length];
		});
	}

	function fitCanvas() {
		const box2 = canvas.parentElement.getBoundingClientRect();
		widthPx = Math.round(box2.width);
		heightPx = Math.round(box2.height);
		// A CSS-sized canvas gets stretched on HiDPI screens, blurring grid, stars and
		// halo. Capping the ratio at 1.5 restores sharpness without the 4x to 9x draw
		// cost of a raw DPR of 2 or 3.
		pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
		canvas.width = Math.max(1, Math.round(widthPx * pixelRatio));
		canvas.height = Math.max(1, Math.round(heightPx * pixelRatio));
		canvas.style.width = widthPx + 'px';
		canvas.style.height = heightPx + 'px';
		audioCtx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
		// A sparse, evenly spread, faint star field with no stray clusters.
		const starCount = Math.max(40, Math.floor((widthPx * heightPx) / 16000));
		starList = Array.from({ length: starCount }, () => ({
			x: Math.random() * widthPx,
			y: Math.random() * heightPx,
			r: 0.2 + Math.random(),
			tw: 2 * Math.PI * Math.random(),
			sp: 0.006 + 0.04 * Math.random(),
			ci: (Math.random() * 4) | 0,
			c: '#ffffff',
		}));
		drawStars();
	}
	fitCanvas();
	window.addEventListener('resize', fitCanvas);
	if (typeof ResizeObserver === 'function') {
		try {
			new ResizeObserver(() => {
				needsMeasure = true;
			}).observe(canvas.parentElement);
			sizeWatch = true;
		} catch (err) {
			// measured on every draw
		}
	}
	// Listen for the event directly rather than through naotaTheme.on(): this can
	// run before theme.js has created window.naotaTheme, and a registration made
	// then fails silently, leaving the sky stuck on the dark palette.
	function applySky(isLight) {
		palette = isLight ? LIGHT_SKY : DARK_SKY;
		drawStars();
	}
	window.addEventListener('naota-theme-change', (ev) =>
		applySky(!!(ev && ev.detail && ev.detail.light)),
	);
	applySky(document.documentElement.getAttribute('data-theme') === 'light');

	// The canvas is out of sight: either the tab is hidden or a management page
	// covers the home screen.
	const parkedNow = () => document.hidden || document.body.classList.contains('in-console');
	// When parked, nothing is scheduled. Previously the loop polled every
	// STARS_PARKED_MS for as long as a management page was open, a 400 ms timer
	// running for hours that always got the same result. Now only the two events
	// that can reveal the canvas wake it: the tab turning visible and `in-console`
	// being removed from <body>. If MutationObserver is unavailable the polling
	// timer remains, so the canvas can never freeze for good.
	let sleeping = false,
		parkWatch = false;
	const wakeUp = () => {
		if (sleeping && !parkedNow()) {
			sleeping = false;
			requestAnimationFrame(drawFn);
		}
	};
	document.addEventListener('visibilitychange', wakeUp);
	if (typeof MutationObserver === 'function') {
		try {
			new MutationObserver(wakeUp).observe(document.body, {
				attributes: true,
				attributeFilter: ['class'],
			});
			parkWatch = true;
		} catch (err) {
			// poll again via a timer
		}
	}
	const wakeFn = () => {
		if (!parkedNow()) {
			requestAnimationFrame(drawFn);
			return;
		}
		if (parkWatch) sleeping = true;
		else setTimeout(wakeFn, STARS_PARKED_MS);
	};
	function drawFn(nowTs) {
		// When a management page (Partners, Settings...) covers the main screen nobody
		// sees the na-starfield; drawing just burns CPU, and the size measurement below
		// would force a layout each time. The last frame remains on the canvas for when
		// the user comes back.
		const isAway = parkedNow();
		// The 2D background once rebuilt its gradient and grid at 60 FPS even with the
		// brain idle. Slow twinkling looks fine at 15 FPS at rest; voice or thinking
		// raises it to 30 FPS.
		const level = isAway ? 0 : voice.getLevel();
		const busyNow = !isAway && (level > 0.01 || thinkingOn);
		// At rest only the twinkle moves, and one twinkle cycle lasts 9 to 69 seconds.
		// Painting it 15 times a second used roughly half of the home screen's idle
		// main-thread time on a throttled phone (228 ms busy per second, 77 with the
		// canvas disabled). Four frames a second look identical, and the twinkle is
		// driven by elapsed time so its speed ignores frame rate. Voice or thinking
		// still runs at 30 frames.
		const frameGap = busyNow ? 33 : STARS_IDLE_MS;
		const delayLeft = nowTs ? frameGap - (nowTs - lastFrame) : 0;
		// Schedule the next wake with a timer unless voice or thinking needs every
		// frame. The loop used to request a frame each frame only to bail out (hidden
		// tab, management page in front, draw not due): 60 callbacks a second for four
		// draws at most, each also making the browser step every CSS animation. A late
		// timer is harmless because twinkle uses elapsed time. Returning to the home
		// screen paints on the next frame, and the previous frame stays visible
		// meanwhile.
		if (busyNow) requestAnimationFrame(drawFn);
		else if (isAway) wakeFn();
		else setTimeout(wakeFn, Math.max(16, delayLeft > 0 ? delayLeft : frameGap));
		if (isAway || delayLeft > 0) return;
		const deltaMs = nowTs && lastFrame ? Math.min(nowTs - lastFrame, 1000) : busyNow ? 33 : 66;
		lastFrame = nowTs || 0;
		// Remeasure the size here, which fixes the background bunching into one corner
		// when layout is not settled at boot. A ResizeObserver supplies the size where
		// supported, since measuring here forced a layout per draw.
		if (needsMeasure) {
			needsMeasure = !sizeWatch;
			const box2 = canvas.parentElement.getBoundingClientRect();
			const hostW = Math.round(box2.width),
				hostH = Math.round(box2.height);
			if (hostW > 0 && (widthPx !== hostW || heightPx !== hostH)) fitCanvas();
		}
		if (!widthPx) return;
		// Twinkle once moved one step per draw: every 66 ms at rest, every 33 ms during
		// voice or thinking.
		const twinkleStep = deltaMs / (busyNow ? 33 : 66);
		audioCtx.clearRect(0, 0, widthPx, heightPx);

		// Halo at the CENTER, swelling slightly with the voice.
		const centerX = widthPx / 2,
			centerY = heightPx / 2;
		const radius = Math.min(widthPx, heightPx) * (0.6 + level * 0.15);
		const graphApi = audioCtx.createRadialGradient(centerX, centerY, 0, centerX, centerY, radius);
		const item = palette.haloBase + level * palette.haloGain;
		graphApi.addColorStop(0, toRgba(palette.haloIn, item));
		graphApi.addColorStop(0.5, toRgba(palette.haloMid, item * 0.4));
		graphApi.addColorStop(1, palette.haloOut);
		audioCtx.fillStyle = graphApi;
		audioCtx.fillRect(0, 0, widthPx, heightPx);

		// Perspective floor grid (HUD command center look) along the bottom. In a short
		// brain panel (about 228px on phones) the last 28% would be 64px of grid
		// covering exactly where the graph sits. So the shorter the panel, the lower the
		// horizon: some depth survives without stealing room from what the user actually
		// wants to see.
		const horizon = heightPx * (heightPx < 320 ? 0.86 : 0.72);
		const vanishX = widthPx / 2;
		audioCtx.strokeStyle = toRgba(palette.grid, palette.gridBase + level * palette.gridGain);
		audioCtx.lineWidth = 1;
		const columns = 18;
		for (let idx = 0; idx <= columns; idx++) {
			const posX = (idx / columns) * widthPx;
			audioCtx.beginPath();
			audioCtx.moveTo(posX, heightPx);
			audioCtx.lineTo(vanishX, horizon);
			audioCtx.stroke();
		}
		const tableRows = 9;
		for (let row = 1; row <= tableRows; row++) {
			const run = row / tableRows;
			const posY = horizon + (heightPx - horizon) * (run * run);
			audioCtx.beginPath();
			audioCtx.moveTo(0, posY);
			audioCtx.lineTo(widthPx, posY);
			audioCtx.stroke();
		}

		// Neural ripple while thinking: slow, soft expanding rings (the flickering rays
		// were removed as too busy).
		if (thinkingOn) {
			const nowTs = Date.now();
			const RINGS = 2;
			for (let idx = 0; idx < RINGS; idx++) {
				const ringPhase = (nowTs / 1700 + idx / RINGS) % 1;
				const resp2 = ringPhase * Math.min(widthPx, heightPx) * 0.5;
				const opacity = (1 - ringPhase) * 0.15 * palette.ringGain;
				audioCtx.strokeStyle = toRgba(palette.ring, opacity);
				audioCtx.lineWidth = 1.4;
				audioCtx.beginPath();
				audioCtx.arc(centerX, centerY, resp2, 0, Math.PI * 2);
				audioCtx.stroke();
			}
		}

		// Faint evenly spread stars (paper dust specks in the light theme).
		audioCtx.globalCompositeOperation = palette.starOp;
		starList.forEach((str) => {
			str.tw += str.sp * twinkleStep;
			const twinkle = (Math.sin(str.tw) * 0.35 + 0.45) * (1 + level * 0.6);
			audioCtx.globalAlpha = Math.min(palette.starMax, twinkle);
			audioCtx.fillStyle = str.c;
			audioCtx.beginPath();
			audioCtx.arc(str.x, str.y, str.r, 0, Math.PI * 2);
			audioCtx.fill();
		});
		audioCtx.globalAlpha = 1;
		audioCtx.globalCompositeOperation = 'source-over';
	}
	drawFn();
}

// == Long-term memory / self-learning ==
const learnButton = document.getElementById('learnBtn');
const memResult = document.getElementById('memResult');
const memCount = document.getElementById('memCount');
const learnAutoBox = document.getElementById('autoLearnToggle');

let isReflecting = false;
let turnsSinceLearn = 0;
const LEARN_EVERY_TURNS = 6; // self-learn every 6 chat turns

// Restore the saved self-learning setting.
let learnAuto = localStorage.getItem('naota.autoLearn') !== 'off';
if (learnAutoBox) {
	learnAutoBox.checked = learnAuto;
	learnAutoBox.addEventListener('change', () => {
		learnAuto = learnAutoBox.checked;
		localStorage.setItem('naota.autoLearn', learnAuto ? 'on' : 'off');
	});
}

async function fetchMemoryStats() {
	if (!memCount) return; // old learn panel removed from index.html (see Self-learn page)
	try {
		const obj = await (
			await fetch(`/memory/stats?brain=${encodeURIComponent(currentBrainPath())}`)
		).json();
		memCount.textContent = obj.facts ?? 0;
	} catch (err) {}
}

// == Agentic layer: agent / skill / workflow counts under the graph ==
function setStatValue(sessId, num) {
	const elm = document.getElementById(sessId);
	if (!elm) return;
	const before2 = parseInt(elm.textContent, 10);
	elm.textContent = num;
	if (!isNaN(before2) && num > before2) {
		// something new arrived: bump the number
		elm.classList.remove('bump');
		void elm.offsetWidth;
		elm.classList.add('bump');
	}
}
async function loadBrainStats() {
	const node = encodeURIComponent(currentBrainPath());
	try {
		const [item, str, watcher] = await Promise.all([
			// prompt=0: only the count matters here, and the full list includes every
			// assistant's system prompt (75 KB gzipped versus 4 KB). It matches the URL used
			// by the "/" and + menus, so fetch-gop.js can serve one request to all.
			fetch(`/agents?prompt=0&brain=${node}`)
				.then((resp2) => resp2.json())
				.catch(() => ({})),
			fetch(`/skills?brain=${node}`)
				.then((resp2) => resp2.json())
				.catch(() => ({})),
			fetch(`/workflows?brain=${node}`)
				.then((resp2) => resp2.json())
				.catch(() => ({})),
		]);
		setStatValue('statAgents', (item.agents || []).length);
		setStatValue('statSkills', (str.skills || []).length);
		setStatValue('statWorkflows', (watcher.workflows || []).length);
	} catch (err) {}
}
window.loadBrainStats = loadBrainStats; // called by Studio after create or delete

// window.openStudio opens a page Studio used to host. It lives here because
// studio.js loads lazily, yet the header Studio button and the counts strip
// below must work immediately. The "agents" and "workflows" pages no longer
// exist; both were folded into the partners page, and older buttons still send
// those names.
const STUDIO_LEGACY = { agents: 'workspace', workflows: 'workspace' };
window.openStudio = (tabName) => {
	const sessId = STUDIO_LEGACY[tabName] || tabName || 'workspace';
	if (window.NaotaNav && window.NaotaNav.go) window.NaotaNav.go(sessId);
	else if (window.Alpine) Alpine.store('nav').go(sessId);
};
const studioLaunchBtn = document.getElementById('xuong2MoNut');
if (studioLaunchBtn)
	studioLaunchBtn.addEventListener('click', () => window.openStudio('workspace'));
document.querySelectorAll('.demnao').forEach((button) =>
	button.addEventListener('click', () => {
		if (window.openStudio) window.openStudio(button.dataset.tab);
	}),
);

async function runReflection(isAuto) {
	if (isReflecting) return;
	isReflecting = true;
	turnsSinceLearn = 0;
	if (!isAuto && learnButton) {
		learnButton.disabled = true;
		learnButton.innerHTML = ic('brain') + ' ' + window.t('app.learning');
	}
	if (memResult)
		memResult.innerHTML = isAuto
			? ic('brain') + ' ' + window.t('app.learning_bg')
			: window.t('app.learning_msg');
	try {
		const form = new FormData();
		form.append('brain', currentBrainPath());
		const obj = await (await fetch('/reflect', { method: 'POST', body: form })).json();
		if (obj.ok) {
			if (memResult)
				memResult.innerHTML =
					(isAuto ? ic('brain') + ' ' + window.t('app.selflearn_prefix') + ' ' : '') +
					escapeHtml(obj.summary || window.t('app.learned_done'));
			if (obj.facts != null && memCount) memCount.textContent = obj.facts;
		} else {
			if (memResult)
				memResult.innerHTML =
					ic('triangle-alert', { cls: 'ic-warn' }) +
					' ' +
					escapeHtml(obj.error || window.t('app.learn_failed'));
		}
	} catch (err) {
		if (memResult)
			memResult.innerHTML =
				ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.err_net');
	} finally {
		isReflecting = false;
		if (!isAuto && learnButton) {
			learnButton.innerHTML = ic('brain') + ' ' + window.t('app.learn_from_convo');
			learnButton.disabled = false;
		}
	}
}

// learnBtn may be null: the old learn panel left index.html, replaced by the
// Self-learn page and the learn.py engine.
if (learnButton) learnButton.addEventListener('click', () => runReflection(false));

// Periodic self-learning during long sessions, called every N turns. It runs
// only if the old panel still exists; without it, learning happens server-side
// (learn.py queues per turn), so no hidden /reflect is spawned anymore.
function autoLearnIfDue() {
	if (!learnButton) return;
	turnsSinceLearn++;
	if (learnAuto && !isReflecting && turnsSinceLearn >= LEARN_EVERY_TURNS) {
		runReflection(true);
	}
}

// Always-listening (hands-free) mode: one press listens continuously until
// pressed again.
let talkMode = false;

// Leave hands-free from something OTHER than a user press (a broken mic).
// Centralised because the state lives in three places, the variable, the
// button's CSS class, and the speaker switch, and missing one makes the UI lie:
// the button still glows "listening" while nothing is listening.
function stopHandsFree() {
	adaptUi.cancel();
	adaptiveCarry = '';
	adaptivePending.clear();
	listenGate.stop();
	liveAwaitingWake = false;
	liveBusyTill = 0;
	liveToolCalls = 0;
	wakeVoice.cancelListening();
	fromVoice = false;
	const wasCalling = talkMode;
	talkMode = false;
	voice.handsFree = false; // stop barge-in watch now, skip the 500 ms loop
	voiceBtn.classList.remove('na-handsfree');
	// Call: hanging up hides the call bar, resets the mic button to "call", and
	// makes the next call try the main route again (fallBackToStandard switches mode
	// for ONE call only). Wrapped in try because some tests extract this function
	// alone, without a call bar.
	try {
		callMicMuted = false;
		voice.muted = false;
		callSessionId = null;
		if (callStrip) callStrip.hide();
		voiceBtn.classList.remove('trong-goi');
		voiceBtn.title = window.t('bar.mic');
		voiceBtn.setAttribute('aria-label', window.t('bar.mic'));
		if (callState && callState.voice_mode) setVoiceMode(callState.voice_mode);
		// On hang-up, stop the waiting-time level meter and let the screen auto-lock
		// normally again.
		stopLevelWatch();
		if (window.NaotaScreenAwake) window.NaotaScreenAwake.release();
		if (earlyLiveSession) {
			clearTimeout(earlyLiveSession.henHuy);
			earlyLiveSession = null;
		} // early-connected session (stopLive closes it)
		callConnected = false; // next call may fall back to Basic if Live won't open
	} catch (err) {}
	voice.cancelListening();
	voice.stopSpeaking();
	stopLive();
	// Hang-up: stopLive only pauses Live audio so the call can resume after the wait;
	// release it now.
	try {
		if (window.NaotaVoiceLive && window.NaotaVoiceLive.release) window.NaotaVoiceLive.release();
	} catch (err) {}
	applyActions(turnTaker.micOff());
	refreshVoiceFocus();
	try {
		if (window.NaotaTts) window.NaotaTts.set(false);
	} catch (err) {}
	if (wasCalling) chat().callStarts(); // what was typed but not sent goes back to the box
	chat().dropQueue();
}

// Mic error message. Name the ACTUAL cause, since the three causes need very
// different fixes and a blanket "grant permission" is advice that cannot work in
// two of the three cases.
function warnMicError(failure) {
	if (failure === 'not-allowed') {
		// Outside a secure context the browser blocks the mic outright and never asks
		// for permission. Telling users to "grant access" sends them hunting for a
		// button that does not exist. Common when Naota is opened via a LAN address or a
		// domain without HTTPS.
		if (!window.isSecureContext) {
			alert(window.t('app.mic_insecure') + '\n' + '\n' + window.t('app.mic_insecure_fix'));
		} else {
			alert(window.t('app.mic_denied') + '\n' + '\n' + window.t('app.mic_denied_fix'));
		}
	} else if (failure === 'audio-capture') {
		// This error used to be fully silent: the mic never worked and nothing explained
		// why.
		alert(window.t('app.mic_none') + '\n' + '\n' + window.t('app.mic_none_fix'));
	} else if (failure === 'service-not-allowed') {
		alert(
			window.t('app.mic_service_blocked') + '\n' + '\n' + window.t('app.mic_service_blocked_fix'),
		);
	} else if (failure === 'not-supported') {
		alert(window.t('app.mic_unsupported'));
	}
	// Other errors (network, start-failed...) get NO dialog: they are transient and
	// retry on their own, whereas a dialog blocks the whole page.
}
voiceBtn.addEventListener('click', () => {
	if (callMode !== 'live' && !voice.isSupported()) {
		alert(window.t('app.voice_unsupported'));
		return;
	}
	talkMode = !talkMode;
	if (talkMode) listenGate.start();
	voiceBtn.classList.toggle('na-handsfree', talkMode);
	if (talkMode) chat().callStarts();
	chat().sync();
	if (talkMode) {
		// Pressing the mic starts a CALL: the call bar appears and the mic button
		// becomes Hang up.
		callMicMuted = false;
		callSessionId = chat().sid();
		voiceBtn.classList.add('trong-goi');
		voiceBtn.title = window.t('call.hangup');
		voiceBtn.setAttribute('aria-label', window.t('call.hangup'));
		if (callStrip) {
			callStrip.show(callRouteName());
			refreshCallBar();
		}
		// Keep the screen awake during the call: when a phone locks, the browser cuts
		// the mic.
		try {
			if (window.NaotaScreenAwake) window.NaotaScreenAwake.hold();
		} catch (err) {}
	}
	voice.handsFree = talkMode && callMode !== 'live'; // enable now, skip the 500 ms loop
	// Speaker follows the mic: turning listening on means a voice conversation, so
	// Naota answers aloud; turning it off returns to typing and Naota stays silent.
	// Phones had no other speaker toggle, so one mic button covers both directions.
	try {
		if (window.NaotaTts) window.NaotaTts.set(talkMode);
	} catch (err) {}
	// Live tier: the mic button opens a direct speech session in place of Web Speech
	// + TTS.
	if (callMode === 'live') {
		// Unlock call audio during this press, so a session reopened later without a
		// press (after the wait) can still hear and play on iPhone (voice-live.js
		// unlock).
		if (talkMode) {
			try {
				if (window.NaotaVoiceLive && window.NaotaVoiceLive.unlock) window.NaotaVoiceLive.unlock();
			} catch (err) {}
		}
		// a call taken from the incoming-call card starts with its reminder line
		// (incomingFromReminder).
		if (talkMode) startLive(takeIncomingOpener());
		else stopHandsFree();
		return;
	}
	if (talkMode) {
		adaptUi.start();
		voice.startListening();
	} else {
		stopHandsFree();
	}
});

// ---- Microphone: handled automatically, no settings field (voice-call-spec
// section 5) ---- Silence before sending defaults to 1.2 seconds; a device that
// chose another value in an older version keeps it (the old value still
// applies). Voice barge-in on Naota is ALWAYS on, since a call you cannot
// interrupt is one-way; the old key naota.bargeIn = "0" has no field to
// re-enable it, so it is ignored.
(() => {
	const endpointMs = parseInt(localStorage.getItem('naota.endpoint') || '1200', 10);
	turnTaker.opts.minDelay = [500, 800, 1200].includes(endpointMs) ? endpointMs : 1200;
	voice.bargeEnabled = true;
})();

// Resume listening when idle (not processing, not speaking) to keep the mic
// alive in hands-free.
setInterval(() => {
	// Hands-free flag for voice.js: barge-in should only be watched while the user
	// is genuinely talking by voice. It is synced here rather than at each place
	// hands-free toggles (mic button, Esc, mic failure, Live session closing: five
	// spots), because missing one causes false interrupts, dead silence, or
	// listening after the user went back to typing. This loop runs twice a second,
	// so drift is negligible.
	voiceFocusTick();
	voice.handsFree = talkMode && callMode !== 'live' && !listenGate.waiting();
	// `micHong()` is the second guard (the first is stopHandsFree() in onError). Both
	// stay because this loop runs twice a second, and one missed tick means another
	// dialog in the user's face. The `!isBusyTurn` requirement is gone: while
	// Naota is thinking, people must still be able to interject or add context, as
	// with a real person. The old guard shut the mic for the whole processing time
	// (sometimes tens of seconds), so speech went unheard, which happened in
	// practice. A message spoken then goes through sendMessage, which stops the old
	// turn and resends with the new line; the first message is already in the
	// session store, so the model keeps full context.
	if (
		talkMode &&
		callMode !== 'live' &&
		!voice.isListening &&
		(!voice.isSpeaking() || voice._awaitingFirstAudio) &&
		!voice.isTranscribing &&
		adaptUi.canListen() &&
		!(voice.micHong && voice.micHong())
	) {
		voice.startListening(true, !!voice._awaitingFirstAudio); // keep loading audio until new text arrives
	}
}, 500);

document.getElementById('giong2TapTiep').addEventListener('click', () => {
	// On a press, unlock Live audio again before the session reopens (voice-live.js
	// unlock).
	try {
		if (callMode === 'live' && window.NaotaVoiceLive && window.NaotaVoiceLive.unlock)
			window.NaotaVoiceLive.unlock();
	} catch (err) {}
	continueVoiceFocus();
});

// Space no longer opens the mic: the mic button calls and Esc hangs up. Removed
// so a stray Space press cannot start listening, and so a walkie-talkie mode
// does not coexist with the call mode.
document.addEventListener('keydown', (ev) => {
	if (window.NaotaPeriod && window.NaotaPeriod.owns(ev)) return; // Esc only closes the open period picker
	if (ev.code === 'Escape') {
		// Esc only leaves hands-free, turns off the mic, and closes the node popup if
		// open. It no longer stops the reply or interrupts Naota speaking (removed on
		// request, since mute and Stop buttons exist).
		stopHandsFree();
		try {
			if (window.NaotaTts) window.NaotaTts.set(false);
		} catch (err2) {} // Esc = leave voice conversation
		if (typeof hideNodePopup === 'function') hideNodePopup();
	}
});

// ---- Voice / speed / listening language pickers ---- The seven voice radio
// cards, the speed slider and the two listening-language cards became select
// boxes, and the floating popover (a leftover from when the picker lived in the
// title bar) is gone; everything now sits directly in Settings. The localStorage
// keys are unchanged, so nobody gets reset.
const voiceSel = document.getElementById('voiceSel');
const rateSelect = document.getElementById('rateChon2');
const storedVoice = localStorage.getItem('naota.voice') || 'en-US-EmmaMultilingualNeural';
const storedRate = parseFloat(localStorage.getItem('naota.rate') || '1.10');
// Listening language follows the UI language (the "Listening language" field is
// gone): en -> en-US, anything else -> vi-VN. Vietnamese mixed with English is
// already handled by the re-listening ear (voice_ear), so no manual choice is
// needed.
function speechLangForUi() {
	try {
		return window.NaotaI18n && window.NaotaI18n.lang() === 'en' ? 'en-US' : 'vi-VN';
	} catch (err) {
		return 'vi-VN';
	}
}
function rateAsPercent(resp2) {
	const prog = ((resp2 - 1) * 100).toFixed(0);
	return (prog >= 0 ? '+' : '') + prog + '%';
}
// Assigning a <select> a value missing from its options silently blanks it
// (empty box, no error, nobody notices). Every assignment therefore needs a
// fallback.
function pickOrFirst(selection, selectVal) {
	if (!selection) return selectVal;
	selection.value = selectVal;
	if (!selection.value) selection.selectedIndex = 0;
	return selection.value;
}
const currentVoice = pickOrFirst(voiceSel, storedVoice);
const speechLang = speechLangForUi();
// Speed: the old slider produced arbitrary values (1.37x) while the select has
// only 5 steps, so SNAP to the nearest step rather than leaving the box blank.
let currentRate = storedRate;
if (rateSelect) {
	let nearest = null;
	Array.from(rateSelect.options).forEach((opt2) => {
		const other = parseFloat(opt2.value);
		if (nearest === null || Math.abs(other - storedRate) < Math.abs(nearest - storedRate))
			nearest = other;
	});
	if (nearest !== null) {
		currentRate = nearest;
		rateSelect.value = nearest.toFixed(2);
	}
}
voice.setVoice(currentVoice);
voice.setRate(rateAsPercent(currentRate));
voice.setRecognitionLang(speechLang);
if (voiceSel)
	voiceSel.addEventListener('change', () => {
		voice.setVoice(voiceSel.value);
		localStorage.setItem('naota.voice', voiceSel.value);
	});
if (rateSelect)
	rateSelect.addEventListener('change', () => {
		const resp2 = parseFloat(rateSelect.value);
		voice.setRate(rateAsPercent(resp2));
		localStorage.setItem('naota.rate', resp2.toString());
	});
window.addEventListener('naota:i18n', () => {
	const langCode = speechLangForUi();
	if (langCode === voice.lang && !voice.langAuto) return;
	stopHandsFree();
	voice.setRecognitionLang(langCode);
});
// "Try it" button on the Voice card (console.js renderVoiceCard) on the Basic
// call route: reads one sentence in the chosen voice. force: a preview is an
// explicit action, so it plays even with the speaker off.
window.NaotaVoiceSample = () => voice.speak(window.t('app.voice_sample'), { force: true });
// Speaker tracks the call: pressing the mic calls (speaker on), hanging up turns
// it off (quick-settings.js keeps state). The "Read replies aloud" switch in
// Settings was dropped as a duplicate of the mic button. Resume the AudioContext
// on the first user interaction so the analyser pulse works.
function wakeAudio() {
	try {
		voice._ensureCtx();
	} catch (err) {}
}
document.addEventListener('click', wakeAudio, { once: true });
document.addEventListener('keydown', wakeAudio, { once: true });

// Display label for EACH provider. There used to be only two branches,
// openrouter or CLI, so Groq/Gemini/OpenAI all showed "CLI", which is wrong and
// breaks the CLAUDE.md rule of naming the engine actually running.
const ENGINE_LABEL = {
	'anthropic-cli': 'Claude Code',
	'openai-oauth': 'ChatGPT',
	'openrouter': 'OpenRouter',
	'openai': 'OpenAI',
	'anthropic-api': 'Anthropic',
	'gemini': 'Gemini',
	'groq': 'Groq',
	'deepseek': 'DeepSeek',
	'ollama': 'Ollama',
	// The two subscription-plan CLI engines. Their labels must stay distinct from
	// the API provider of the same name: different route and different billing (a
	// paid plan versus a per-call API key).
	'grok-cli': 'Grok Build',
	'antigravity-cli': 'Antigravity',
	// An owner-configured gateway: the label names the wire format, not the vendor
	// behind it.
	'openai-compat': 'OpenAI Compatible',
	'anthropic-compat': 'Anthropic Compatible',
};
// Footer line under each reply: engine, model, mode and input tokens of that
// turn, so users can see whether the mode they picked pays off before any quota
// warning. Labels say what each mode does and match the buttons on the Usage
// page; "send everything" is what "Off" selects and is the safest. Engine and
// model sit on every message rather than in one chat-wide badge, so a chat that
// changed models or fell back to a backup still credits each answer to the brain
// that wrote it.
const CONTEXT_PATH_LABELS = {
	legacy: 'app.ctx_legacy',
	sources: 'app.ctx_sources',
	fast: 'app.ctx_fast',
	readonly: 'app.ctx_readonly',
	orchestrator: 'app.ctx_orchestrator',
	write: 'app.ctx_write',
	workflow: 'app.ctx_workflow',
	// A dedicated bot is lighter even than Ultra-saving mode (no CLAUDE.md, no
	// MEMORY.md, no tool specs), so it has its own name; lumping it under "Full"
	// would state the reverse of the truth.
	bot: 'app.ctx_bot',
};
function drawContextLine(msgNode, pkt) {
	// Draw even when there is an engine but no ctx_path: the two come from different
	// parts of the payload, and dropping the whole line for one missing half throws
	// away the half we have.
	if (!msgNode || !pkt || !(pkt.ctx_path || pkt.engine)) return;
	const existing = pkt.ctx_path === 'legacy';
	const prevTurn = msgNode.querySelector('.tin-canh2');
	if (prevTurn) prevTurn.remove();
	const elm = document.createElement('div');
	// The "saved" class (distinct styling) only means something when the turn is
	// KNOWN to have used the saving path. Without ctx_path, do not guess; tagging it
	// anyway lies through colour.
	elm.className = 'tin-canh2' + (pkt.ctx_path && !existing ? ' saved' : '');
	// Clicking opens the Usage page, whose level selector sits at the top; showing
	// the active mode without saying where to change it would only frustrate.
	elm.dataset.usageGoto = 'usage';
	const segments = [];
	if (pkt.engine) {
		// Model name shortened to fit the line; the full name lives in the tooltip
		// below.
		segments.push(
			(ENGINE_LABEL[pkt.engine] || pkt.engine) +
				(pkt.model ? ' · ' + shortModelName(pkt.model) : ''),
		);
	}
	if (pkt.ctx_path)
		segments.push(
			CONTEXT_PATH_LABELS[pkt.ctx_path]
				? window.t(CONTEXT_PATH_LABELS[pkt.ctx_path])
				: pkt.ctx_path,
		);
	// Token counts no longer appear on the line; the Usage page has the figures.
	elm.textContent = segments.join(' · ');
	const notes = [];
	if (pkt.engine) {
		notes.push(window.t('app.ctx_engine', { model: pkt.model ? ': ' + pkt.model : '' }));
	}
	if (pkt.ctx_path) {
		notes.push(existing ? window.t('app.ctx_hint_full') : window.t('app.ctx_hint_saving'));
	}
	elm.title = notes.join('\n');
	msgNode.appendChild(elm);
}

async function updateTelegramStatus() {
	const elm = document.getElementById('datTgTthai');
	if (!elm) return;
	try {
		const str = await (await fetch('/telegram/status')).json();
		if (!str.enabled)
			elm.innerHTML = ic('circle', { cls: 'hinh-to2 ic-dim' }) + ' ' + window.t('settings.tag_off');
		else if (!str.token_set)
			elm.innerHTML = ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.tg_no_token');
		else
			elm.innerHTML = str.running
				? ic('circle', { cls: 'hinh-to2 hinh-on' }) +
					' ' +
					window.t('kanban.st_running') +
					(str.chat_id
						? ' ' + window.t('app.tg_only_chat') + ' ' + str.chat_id
						: ' ' + window.t('app.tg_everyone'))
				: ic('loader') + ' ' + window.t('app.tg_not_running');
		// The "/" command menu failed to set: the bot still runs so everything above
		// stays green, but typing "/" in Telegram shows no command list. Without saying
		// so, nobody could guess why.
		if (str.loi_menu_lenh)
			elm.innerHTML +=
				'<div class="dat-ghi">' +
				ic('triangle-alert', { cls: 'ic-warn' }) +
				' ' +
				escapeHtml(str.loi_menu_lenh) +
				'</div>';
	} catch (err) {
		elm.textContent = '';
	}
}

// == Usage (tokens Naota measures itself, multi-provider): sidebar panel ==
const PROVIDER_NAMES = {
	cli: 'Claude Code',
	codex: 'ChatGPT',
	openrouter: 'OpenRouter',
	openai: 'OpenAI',
	'anthropic-api': 'Anthropic',
	gemini: 'Gemini',
	groq: 'Groq',
	deepseek: 'DeepSeek',
};
function formatTokens(num) {
	num = +num || 0;
	if (num >= 1e6) return (num / 1e6).toFixed(num >= 1e7 ? 0 : 1) + 'M';
	if (num >= 1e3) return (num / 1e3).toFixed(num >= 1e4 ? 0 : 1) + 'k';
	return '' + num;
}
function shortModelName(msg) {
	return (msg || '')
		.split('/')
		.pop()
		.replace(/^(claude-|gpt-)/, '')
		.slice(0, 22);
}
async function updateUsage() {
	const elm = document.getElementById('usagePanel');
	if (!elm) return;
	let obj;
	try {
		obj = await (await fetch('/usage')).json();
	} catch (err) {
		return;
	}
	// No turns yet today -> show the cumulative TOTAL rather than an empty panel.
	let source2 = obj.today,
		scopeLabel = window.t('app.usage_today');
	if (
		(!source2 || !(source2.items || []).length) &&
		obj.all_time &&
		(obj.all_time.items || []).length
	) {
		source2 = obj.all_time;
		scopeLabel = window.t('app.usage_alltime');
	}
	const clipItems = (source2 && source2.items) || [];
	const totals = (source2 && source2.total) || { in: 0, out: 0, cost: 0 };
	const rowEl = (nameMarkup, tokens, extraInfo) =>
		`<div style="display:flex;justify-content:space-between;gap:6px;font-size:11px;padding:1px 0;${extraInfo || ''}"><span style="color:var(--text2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${nameMarkup}</span><span style="color:#7aa2ff;white-space:nowrap;font-variant-numeric:tabular-nums">${tokens}</span></div>`;
	let markup;
	if (!clipItems.length) {
		markup = `<div class="mcp-item dim">${window.t('app.usage_none_today')}</div>`;
	} else {
		markup = clipItems
			.map((idx) => {
				const providerLabel = PROVIDER_NAMES[idx.provider] || escapeHtml(idx.provider);
				const costText = idx.cost > 0 ? ` · $${idx.cost.toFixed(idx.cost < 0.01 ? 4 : 2)}` : '';
				const modelMarkup = `${escapeHtml(providerLabel)} <span class="dim">${escapeHtml(shortModelName(idx.model))}</span>`;
				return rowEl(modelMarkup, `${formatTokens(idx.in)}↑ ${formatTokens(idx.out)}↓${costText}`);
			})
			.join('');
		markup += rowEl(
			`<b>${window.t('app.usage_total')} ${scopeLabel}</b>`,
			`<b>${formatTokens(totals.in)}↑ ${formatTokens(totals.out)}↓${totals.cost > 0 ? ' · $' + totals.cost.toFixed(2) : ''}</b>`,
			'border-top:1px solid var(--hairline);margin-top:2px;padding-top:3px',
		);
	}
	markup += await buildSavingRow();
	if (obj.openrouter && obj.openrouter.remaining != null) {
		markup += rowEl(
			window.t('app.or_remaining'),
			`$${(+obj.openrouter.remaining).toFixed(2)}`,
			'margin-top:4px;color:var(--green)',
		);
	}
	elm.innerHTML = markup;
}

// One line under the Usage table saying how much is being saved. Why here: the
// panel answers "how much was spent", but that figure means nothing without
// knowing the current level. Seeing 40k tokens tells you little unless you know
// it would otherwise be 400k, or should be only 4k; pairing them makes it clear
// at a glance. Cached for 60 seconds: updateUsage runs after EVERY chat turn,
// and /runtime/muc must rebuild the real prompt to estimate, so calling it each
// turn would make the cost panel itself costly.
let savingRowCache = { at: 0, html: '' };
async function buildSavingRow() {
	const nowTs = Date.now();
	if (nowTs - savingRowCache.at < 60000) return savingRowCache.html;
	let obj;
	try {
		obj = await (await fetch('/runtime/muc')).json();
	} catch (err) {
		return savingRowCache.html;
	}
	const nameKey =
		((obj.danh_sach || []).find((prog) => prog.id === obj.muc) || {}).nhan ||
		(obj.muc === 'custom' ? window.t('app.saving_custom') : '?');
	const achieved = obj.do_duoc || {};
	const estimate = ((obj.uoc_tinh || {}).muc || {})[obj.muc] || {};
	// Prefer MEASURED figures; use an estimate only when data is insufficient, and
	// label it as an estimate.
	let extraNote;
	if (achieved.du_du_lieu) extraNote = window.t('app.saving_measured', { p: achieved.phan_tram });
	else if (obj.muc === 'off') extraNote = window.t('app.saving_off');
	else if (estimate.phan_tram) extraNote = window.t('app.saving_est', { p: estimate.phan_tram });
	else extraNote = window.t('app.saving_unknown');
	const markup =
		`<div style="display:flex;justify-content:space-between;gap:6px;font-size:11px;padding:3px 0 0;margin-top:3px;border-top:1px solid var(--hairline);cursor:pointer" data-usage-goto="usage" title="${window.t('app.open_usage_page')}">` +
		`<span style="color:var(--text2)">${window.t('app.saving_label')} <b>${escapeHtml(nameKey)}</b></span>` +
		`<span style="color:#7aa2ff;white-space:nowrap">${escapeHtml(extraNote)}</span></div>`;
	savingRowCache = { at: nowTs, html: markup };
	return markup;
}

// Clicking that line jumps straight to the Usage page, no hunting in the rail.
document.addEventListener('click', (ev) => {
	const gotoEl = ev.target && ev.target.closest && ev.target.closest('[data-usage-goto]');
	if (!gotoEl) return;
	try {
		window.Alpine.store('nav').go(gotoEl.dataset.usageGoto);
	} catch (failure) {}
});

// Collapse / expand button for the USAGE box (state remembered in localStorage).
(function wireUsageToggle() {
	const panel = document.getElementById('usageFloat'),
		button = document.getElementById('usageToggle');
	if (!panel || !button) return;
	const applyColor = (color) => {
		panel.classList.toggle('collapsed', color);
		button.textContent = color ? '▸' : '▾';
	};
	applyColor(localStorage.getItem('naota.usageCollapsed') === '1');
	button.onclick = () => {
		const color = !panel.classList.contains('collapsed');
		applyColor(color);
		try {
			localStorage.setItem('naota.usageCollapsed', color ? '1' : '0');
		} catch (err) {}
	};
})();

// == Auth (sign-in) + Settings ==
const authOverlay = document.getElementById('authOverlay');
const settingsOverlay = document.getElementById('settingsOverlay');
let settingsSnapshot = null;

async function setupAuthPanel() {
	try {
		const str = await (await fetch('/auth/status')).json();
		if (str.auth_required && !str.authed) {
			authOverlay.classList.add('open'); // block until signed in
		}
	} catch (err) {}
}

// Call /auth/status with a few retries: the iPhone "Add to Home Screen" app
// cold-starts on every reopen (a brand new network process, unlike a warm Safari
// tab), so the first call often times out or fails before the network is ready.
// Returns null (NOT {}) when every attempt fails, so the caller can tell
// "unknown" apart from "definitely signed out".
async function fetchAuthState(attempts = 3, waitMs2 = 500) {
	for (let idx = 0; idx < attempts; idx++) {
		try {
			const resp2 = await fetch('/auth/status');
			if (resp2.ok) return await resp2.json();
		} catch (err) {}
		if (idx < attempts - 1) await new Promise((response) => setTimeout(response, waitMs2));
	}
	return null;
}

// UNIFIED sign-in gate (replaces runSetupWizard+setupAuthPanel at boot): - signed in (or
// local with no requirement) -> optional onboarding. - public or password set
// but NO account yet -> FORCE the account wizard (password required). - account
// exists but not signed in -> sign-in screen.
let wizardRequired = false;
async function setupAuthGate() {
	const str = await fetchAuthState();
	// null = the server query failed outright (real network loss). Do NOT push the
	// sign-in screen while the session cookie is quite likely still valid and simply
	// unconfirmed. Leave the UI as is; any real API call (chat, files...) will
	// expose an actually expired session.
	if (!str) return;
	if (str.authed) {
		runSetupWizard();
		return;
	}
	if (str.needs_setup && str.setup_locked) {
		// The owner's password was lost: the server will not create a new account from
		// here, so show the sign-in page with the recovery path rather than a form
		// anyone could fill. One brief line stays visible; the steps to regain access
		// fold into the (i) button (docs/quy-uoc-dev.md, "Chữ giải thích gập vào nút
		// (i)").
		authOverlay.classList.add('open');
		const failure = document.getElementById('dangnhapLoi');
		if (failure) {
			const escapeText = (str) =>
				String(str).replace(
					/[&<>"']/g,
					(each) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[each],
				);
			failure.innerHTML =
				escapeText(window.t('app.setup_locked')) +
				(window.NaotaInfo
					? ' ' +
						window.NaotaInfo.pair(
							escapeText(window.t('app.setup_locked_how')),
							window.t('info.more'),
						)
					: '');
		}
		return;
	}
	if (str.needs_setup) {
		wizardRequired = !!str.require_login;
		const wizardEl = document.getElementById('setupWizard');
		if (!wizardEl) {
			authOverlay.classList.add('open');
			return;
		}
		if (wizardRequired) {
			// A public server MUST have the admin account. State that beside the fields in
			// normal text, not as "(recommended) ... leave blank" up top plus a red line
			// under the button that looks like an error and only shows after scrolling.
			// Swapping the i18n key rather than just the text keeps the wording right when
			// the language changes.
			const swapText = (elm, attrName, labelKey) => {
				if (!elm) return;
				elm.setAttribute(attrName, labelKey);
				if (attrName === 'data-i18n-ph') elm.placeholder = window.t(labelKey);
				else elm.textContent = window.t(labelKey);
			};
			swapText(wizardEl.querySelector('[data-i18n="wz.s2_rec"]'), 'data-i18n', 'wz.s2_req');
			swapText(
				wizardEl.querySelector('[data-i18n="wz.pass_note"]'),
				'data-i18n',
				'app.wz_mandatory',
			);
			const passEl = document.getElementById('wzPass');
			if (passEl) {
				passEl.required = true;
				swapText(passEl, 'data-i18n-ph', 'wz.pass_ph_req');
			}
			const passAgainEl = document.getElementById('wzPass2');
			if (passAgainEl) passAgainEl.required = true;
		}
		wizardEl.classList.add('open');
	} else {
		authOverlay.classList.add('open');
	}
}
document.getElementById('dangnhapGui2').addEventListener('click', async () => {
	const codeBox = document.getElementById('dangnhapMaBao');
	const codeInput = document.getElementById('authCode');
	const form = new FormData();
	form.append('username', document.getElementById('dangnhapNguoi').value.trim());
	form.append('password', document.getElementById('authPass').value);
	if (codeInput && codeInput.value.trim()) form.append('code', codeInput.value.trim());
	const rememberBox = document.getElementById('dangnhapRemember');
	form.append('remember', rememberBox && !rememberBox.checked ? '0' : '1');
	const failure = document.getElementById('dangnhapLoi');
	failure.textContent = '';
	try {
		const resp2 = await fetch('/auth/login', { method: 'POST', body: form });
		const obj = await resp2.json();
		if (obj.ok) {
			// The server accepted the password. If the browser dropped the session cookie,
			// reloading would show the same blank form with no error, which looks like "the
			// correct password fails". Verify before reloading.
			const str = await fetchAuthState(2, 300);
			if (str && str.authed === false) {
				failure.textContent = window.t('app.login_cookie_lost');
				return;
			}
			location.reload();
			return;
		}
		// needs_2fa = the password is CORRECT and only the code is missing. Reveal the
		// code field and focus it right away, rather than leaving users to notice a new
		// field appeared below.
		if (obj.needs_2fa && codeBox) {
			codeBox.style.display = '';
			if (codeInput) {
				codeInput.value = '';
				codeInput.focus();
			}
		}
		failure.textContent = obj.error || window.t('app.login_failed');
	} catch (err) {
		failure.textContent = window.t('app.err_net');
	}
});
// "Keep me signed in" checkbox: the device remembers the last choice, so on a
// borrowed device unticked once it stays unticked. Only the checkbox state is
// stored, never a name or password.
(() => {
	const panel = document.getElementById('dangnhapRemember');
	if (!panel) return;
	try {
		if (localStorage.getItem('naota.rememberLogin') === '0') panel.checked = false;
	} catch (err) {}
	panel.addEventListener('change', () => {
		try {
			localStorage.setItem('naota.rememberLogin', panel.checked ? '1' : '0');
		} catch (err) {}
	});
})();
// Eye button: shows what was typed (a Hostinger customer could not tell a typo
// from a wrong env password). Focus remains in the field so Enter still submits.
(() => {
	const eyeBtn = document.getElementById('dangnhapPassMat'),
		passInput = document.getElementById('authPass');
	if (!eyeBtn || !passInput) return;
	eyeBtn.addEventListener('mousedown', (ev) => ev.preventDefault());
	eyeBtn.addEventListener('click', () => {
		const reveal = passInput.type === 'password';
		passInput.type = reveal ? 'text' : 'password';
		eyeBtn.setAttribute('aria-pressed', reveal ? 'true' : 'false');
	});
})();
// Welcome wizard: a single eye toggle for both password fields, so they can be
// compared side by side.
(() => {
	const pwInputs = ['wzPass', 'wzPass2']
		.map((sessId) => document.getElementById(sessId))
		.filter(Boolean);
	const eyeBtns = Array.from(document.querySelectorAll('#setupWizard .dau2-pw-mat'));
	if (!pwInputs.length || !eyeBtns.length) return;
	eyeBtns.forEach((eyeBtn) => {
		eyeBtn.addEventListener('mousedown', (ev) => ev.preventDefault());
		eyeBtn.addEventListener('click', () => {
			const reveal = pwInputs[0].type === 'password';
			pwInputs.forEach((node) => {
				node.type = reveal ? 'text' : 'password';
			});
			eyeBtns.forEach((node) => node.setAttribute('aria-pressed', reveal ? 'true' : 'false'));
		});
	});
	// Typing again removes the "do not match" message so it does not linger after
	// the fix.
	pwInputs.forEach((node) =>
		node.addEventListener('input', () => {
			const failure = document.getElementById('dau2Loi');
			if (failure && failure.textContent === window.t('app.pw_mismatch')) failure.textContent = '';
		}),
	);
})();
['authPass', 'authCode'].forEach((sessId) => {
	const elm = document.getElementById(sessId);
	if (elm)
		elm.addEventListener('keydown', (ev) => {
			if (ev.key === 'Enter') document.getElementById('dangnhapGui2').click();
		});
});

// ---- Settings ---- The "Claude model (when using CLI)" field loads its list
// from the server instead of three options hard-coded in index.html. Hard-coding
// was a silent trap: a new model line (Fable) was missing, and setting
// `select.value` to an absent option quietly yields "", so opening Settings and
// clicking Save reset the running model to Default with no warning.
async function loadClaudeModels(current) {
	const selection = document.getElementById('datClaudeMohinh');
	if (!selection) return;
	let idList = [];
	try {
		const obj = await (await fetch('/provider/models?provider=anthropic-cli')).json();
		idList = obj.models || [];
	} catch (err) {}
	if (current && idList.indexOf(current) < 0) idList.unshift(current); // the running model must always be listed
	const titleCase = (sessId) => sessId.charAt(0).toUpperCase() + sessId.slice(1);
	selection.innerHTML =
		'<option value="">' +
		window.t('common.default') +
		'</option>' +
		idList.map((sessId) => `<option value="${sessId}">${titleCase(sessId)}</option>`).join('');
	selection.value = current || '';
}

async function showSettings() {
	settingsOverlay.classList.add('open');
	try {
		const str = await (await fetch('/settings')).json();
		settingsSnapshot = str;
		document.getElementById('datWsTen').value = str.workspace_name || '';
		document.getElementById('setEngine').value = (str.model && str.model.engine) || 'cli';
		await loadClaudeModels((str.model && str.model.claude_model) || '');
		fetchOrModels((str.model && str.model.openrouter_model) || '');
		document.getElementById('datKhoaNhac').textContent =
			str.model && str.model.openrouter_key_set
				? window.t('app.saved_paren', { v: str.model.openrouter_key })
				: window.t('app.none_paren');
		document.getElementById('datTgEnabled').checked = !!(str.telegram && str.telegram.enabled);
		document.getElementById('datTgTro').value = (str.telegram && str.telegram.chat_id) || '';
		document.getElementById('datTgNhac').textContent =
			str.telegram && str.telegram.token_set
				? window.t('app.saved_paren', { v: str.telegram.token })
				: window.t('app.none_paren');
		updateTelegramStatus();
		await reloadAuthRow();
	} catch (err) {}
}
// Fill the #quickSet block with account status. Read /auth/status rather than
// settingsSnapshot: the block is also EMBEDDED in the console Settings page
// (console.js renderSettings), which skips showSettings(), so the cache is empty
// there, and an empty cache makes Save think there is no account, call
// /auth/setup by mistake, and get 400 "account already exists". That was the
// Save-does-nothing bug.
async function reloadAuthRow() {
	const snap = document.getElementById('datDnhapTrthai');
	if (!snap) return false;
	let item = {};
	try {
		item = await (await fetch('/auth/status')).json();
	} catch (err) {
		return false;
	}
	const ready = !item.needs_setup;
	snap.innerHTML = ready
		? ic('check', { cls: 'hinh-on' }) + ' ' + window.t('app.pw_set')
		: ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.pw_unset');
	const entry = document.getElementById('datDnhapNguoi');
	if (entry && item.username) entry.value = item.username;
	const current = document.getElementById('datDnhapCur');
	const currentLabel = document.getElementById('datDnhapCurNhan2');
	if (current) {
		current.hidden = !ready;
		if (!ready) current.value = '';
	}
	if (currentLabel) currentLabel.hidden = !ready;
	const prog = document.getElementById('datDnhapPass');
	if (prog) prog.placeholder = ready ? window.t('app.pw_ph_change') : window.t('app.pw_ph_set');
	// The server will not disable login on a public server, so do not offer the
	// option there.
	const disableBtn = document.getElementById('disableDnhapNut');
	if (disableBtn) disableBtn.hidden = !ready || !!item.require_login;
	return ready;
}
window.__naotaRefreshAuthRow = reloadAuthRow;

// Disable login (security report C2): the server requires the current password,
// plus a code when 2FA is on. Used by both account screens (this settings block
// and console.js renderAccount). Returns {ok, error}; ok=false without an error
// means the user cancelled.
async function turnOffLogin(pwd) {
	if (!pwd) return { ok: false, error: window.t('app.pw_need_cur') };
	if (!confirm(window.t('app.disable_auth_confirm'))) return { ok: false };
	const submitCode = async (errCode) => {
		const form = new FormData();
		form.append('password', pwd);
		if (errCode) form.append('code', errCode);
		return (await fetch('/auth/disable', { method: 'POST', body: form })).json();
	};
	try {
		let resp2 = await submitCode('');
		if (!resp2.ok && resp2.needs_2fa) {
			const errCode = (prompt(window.t('app.disable_auth_code')) || '').trim();
			if (!errCode) return { ok: false };
			resp2 = await submitCode(errCode);
		}
		return resp2.ok ? { ok: true } : { ok: false, error: resp2.error || window.t('app.err_low') };
	} catch (err) {
		return { ok: false, error: window.t('app.err_net_low') };
	}
}
window.__naotaDisableLogin = turnOffLogin;
function postSetting(part, values, button) {
	const form = new FormData();
	form.append('section', part);
	form.append('data', JSON.stringify(values));
	const prevTurn = button.textContent;
	button.disabled = true;
	button.textContent = window.t('settings.saving');
	return fetch('/settings', { method: 'POST', body: form })
		.then((resp2) => resp2.json())
		.then((obj) => {
			button.innerHTML = obj.ok
				? ic('check', { cls: 'hinh-on' }) + ' ' + window.t('proj.instr_saved')
				: ic('triangle-alert', { cls: 'ic-warn' }) +
					' ' +
					escapeHtml(obj.error || window.t('app.err_low'));
			setTimeout(() => {
				button.textContent = prevTurn;
				button.disabled = false;
			}, 1500);
			return obj;
		})
		.catch(() => {
			button.textContent = prevTurn;
			button.disabled = false;
		});
}
if (document.getElementById('settingsBtn')) {
	document.getElementById('settingsBtn').addEventListener('click', showSettings);
	document
		.getElementById('caidatDong')
		.addEventListener('click', () => settingsOverlay.classList.remove('open'));
	settingsOverlay.addEventListener('click', (ev) => {
		if (ev.target === settingsOverlay) settingsOverlay.classList.remove('open');
	});

	document.getElementById('luuGeneral').addEventListener('click', (ev) => {
		postSetting(
			'general',
			{ workspace_name: document.getElementById('datWsTen').value.trim() },
			ev.target,
		).then(() => {
			const wsNameEl = document.getElementById('workspaceName');
			if (wsNameEl)
				wsNameEl.textContent = document.getElementById('datWsTen').value.trim() || 'NAOTA';
		});
	});
	document.getElementById('luuMohinh').addEventListener('click', (ev) => {
		const selection = document.getElementById('datOrMohinhChon2');
		const orModelId =
			selection.value === '__custom__'
				? document.getElementById('datOrMohinh').value.trim()
				: selection.value;
		const obj = {
			engine: document.getElementById('setEngine').value,
			claude_model: document.getElementById('datClaudeMohinh').value,
			openrouter_model: orModelId,
		};
		const keyName = document.getElementById('datOrKhoa').value.trim();
		if (keyName) obj.openrouter_key = keyName;
		postSetting('model', obj, ev.target).then(() => {
			document.getElementById('datOrKhoa').value = '';
			showSettings();
		});
	});
	// OpenRouter model dropdown: picking custom reveals a manual input field.
	document.getElementById('datOrMohinhChon2').addEventListener('change', (ev) => {
		document.getElementById('datOrMohinh').style.display =
			ev.target.value === '__custom__' ? 'block' : 'none';
	});
	document.getElementById('loadModelsNut').addEventListener('click', (ev) => {
		ev.preventDefault();
		const current = document.getElementById('datOrMohinhChon2').value;
		fetchOrModels(
			current === '__custom__' ? document.getElementById('datOrMohinh').value.trim() : current,
			true,
		);
	});
	document.getElementById('luuTelegram').addEventListener('click', (ev) => {
		document.getElementById('datTgEnabled').checked = true; // "Save & enable" always enables
		const obj = { enabled: true, chat_id: document.getElementById('datTgTro').value.trim() };
		const run = document.getElementById('datTgToken').value.trim();
		if (run) obj.token = run;
		postSetting('telegram', obj, ev.target).then(() => {
			document.getElementById('datTgToken').value = '';
			setTimeout(() => {
				showSettings();
				updateTelegramStatus();
			}, 600);
		});
	});
	// Instant on/off toggle (off stops the bot, on starts it again).
	document.getElementById('datTgEnabled').addEventListener('change', async (evt) => {
		const form = new FormData();
		form.append('section', 'telegram');
		form.append('data', JSON.stringify({ enabled: evt.target.checked }));
		try {
			await fetch('/settings', { method: 'POST', body: form });
		} catch (err) {}
		setTimeout(updateTelegramStatus, 600);
	});
	document.getElementById('thuTelegram').addEventListener('click', async (ev) => {
		const button = ev.target;
		button.disabled = true;
		const prevTurn = button.textContent;
		button.textContent = window.t('app.sending');
		try {
			const resp2 = await (await fetch('/telegram/test', { method: 'POST' })).json();
			button.innerHTML = resp2.ok
				? resp2.total > 1
					? `${ic('check', { cls: 'hinh-on' })} ${window.t('app.tg_sent_n', { sent: Number(resp2.sent) || 0, total: Number(resp2.total) || 0 })}` +
						(resp2.error ? ' ' + window.t('app.tg_has_err') : '')
					: ic('check', { cls: 'hinh-on' }) + ' ' + window.t('app.tg_sent')
				: ic('triangle-alert', { cls: 'ic-warn' }) +
					' ' +
					escapeHtml(resp2.error || window.t('app.err_low'));
		} catch (err) {
			button.innerHTML =
				ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.err_net_low');
		}
		setTimeout(() => {
			button.textContent = prevTurn;
			button.disabled = false;
		}, 2500);
	});
	document.getElementById('luuPassword').addEventListener('click', async (ev) => {
		const userName = document.getElementById('datDnhapNguoi').value.trim();
		const passEl = document.getElementById('datDnhapPass').value;
		// The new password is entered twice so a single typo cannot lock the owner out.
		const confirmEl = document.getElementById('datDnhapPass2');
		const passAgainEl = confirmEl ? confirmEl.value : passEl;
		const currentEl = document.getElementById('datDnhapCur');
		const button = ev.target;
		const prevTurn = button.textContent;
		const report = (passed, note) => {
			button.innerHTML =
				(passed ? ic('check', { cls: 'hinh-on' }) : ic('triangle-alert', { cls: 'ic-warn' })) +
				' ' +
				escapeHtml(note);
			button.disabled = false;
			setTimeout(() => {
				button.textContent = prevTurn;
			}, 3000);
		};
		// Fetch FRESH status at click time. The console Settings page embeds this block
		// without calling showSettings(), so trusting settingsSnapshot takes the wrong
		// branch and Save does nothing.
		let hasPassword = false;
		try {
			hasPassword = !(await (await fetch('/auth/status')).json()).needs_setup;
		} catch (failure) {
			report(false, window.t('app.auth_status_err'));
			return;
		}
		button.disabled = true;
		button.textContent = window.t('settings.saving');
		if (!hasPassword) {
			// First-time password -> /auth/setup (which also issues the cookie).
			if (!passEl || passEl.length < 8) {
				report(false, window.t('app.pw_min8'));
				return;
			}
			if (passEl !== passAgainEl) {
				report(false, window.t('app.pw_mismatch'));
				return;
			}
			const form = new FormData();
			form.append('username', userName || 'admin');
			form.append('password', passEl);
			try {
				const obj = await (await fetch('/auth/setup', { method: 'POST', body: form })).json();
				report(!!obj.ok, obj.ok ? window.t('app.pw_set_ok') : obj.error || window.t('app.err_low'));
				if (obj.ok) {
					document.getElementById('datDnhapPass').value = '';
					if (confirmEl) confirmEl.value = '';
					showSettings();
				}
			} catch (failure) {
				report(false, window.t('app.err_net_low'));
			}
			return;
		}
		// Account already exists -> CHANGE it via /auth/password (requires the current
		// password). /auth/setup is the first-time path; calling it here only returns
		// "account already exists, please sign in".
		const current = currentEl ? currentEl.value : '';
		if (!current) {
			report(false, window.t('app.pw_need_cur'));
			return;
		}
		if (passEl && passEl.length < 8) {
			report(false, window.t('app.pw_new_min8'));
			return;
		}
		if (passEl !== passAgainEl) {
			report(false, window.t('app.pw_mismatch'));
			return;
		}
		if (!passEl && !userName) {
			report(false, window.t('app.nothing_changed'));
			return;
		}
		const form = new FormData();
		form.append('current_password', current);
		form.append('username', userName);
		if (passEl) form.append('password', passEl);
		try {
			const obj = await (await fetch('/auth/password', { method: 'POST', body: form })).json();
			report(
				!!obj.ok,
				obj.ok
					? passEl
						? window.t('app.pw_changed')
						: window.t('app.user_changed')
					: obj.error || window.t('app.err_low'),
			);
			if (obj.ok) {
				document.getElementById('datDnhapPass').value = '';
				if (confirmEl) confirmEl.value = '';
				if (currentEl) currentEl.value = '';
				reloadAuthRow();
			}
		} catch (failure) {
			report(false, window.t('app.err_net_low'));
		}
	});
	document.getElementById('logoutBtn').addEventListener('click', async () => {
		await fetch('/auth/logout', { method: 'POST' });
		await window.NaotaChatFrame.forget(); // what this browser kept of the chats leaves too
		location.reload();
	});
	document.getElementById('disableDnhapNut').addEventListener('click', async (ev) => {
		const currentEl = document.getElementById('datDnhapCur');
		const button = ev.target;
		const prevTurn = button.textContent;
		const resp2 = await turnOffLogin(currentEl ? currentEl.value : '');
		if (resp2.ok) {
			location.reload();
			return;
		}
		if (!resp2.error) return;
		button.innerHTML = ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + escapeHtml(resp2.error);
		setTimeout(() => {
			button.textContent = prevTurn;
		}, 4000);
	});
}
// Escape route for a forgotten password (on the sign-in screen).
if (document.getElementById('dangnhapForgot')) {
	document.getElementById('dangnhapForgot').addEventListener('click', () => {
		const resp2 = document.getElementById('dangnhapDatlaiTin2');
		resp2.style.display = resp2.style.display === 'none' ? 'block' : 'none';
	});
}

// ---- OpenRouter: load the model list dynamically ----
let orModelsReady = false;
async function fetchOrModels(storedVal, forced) {
	const selection = document.getElementById('datOrMohinhChon2');
	const modelInput = document.getElementById('datOrMohinh');
	if (!selection) return;
	if (!orModelsReady || forced) {
		selection.innerHTML = `<option value="__custom__">${window.t('app.or_custom_model')}</option><option disabled>${window.t('models.mp_loading_tag')}</option>`;
		try {
			const obj = await (await fetch('/openrouter/models')).json();
			selection.innerHTML = `<option value="__custom__">${window.t('app.or_custom_model')}</option>`;
			(obj.models || []).forEach((msg) => {
				const opt2 = document.createElement('option');
				opt2.value = msg.id;
				opt2.textContent = msg.id;
				selection.appendChild(opt2);
			});
			orModelsReady = (obj.models || []).length > 0;
		} catch (err) {
			selection.innerHTML = `<option value="__custom__">${window.t('app.or_custom_model')}</option>`;
		}
	}
	// Select the saved model if it is in the list, otherwise use custom.
	if (storedVal && [...selection.options].some((opt2) => opt2.value === storedVal)) {
		selection.value = storedVal;
		modelInput.style.display = 'none';
	} else if (storedVal) {
		selection.value = '__custom__';
		modelInput.value = storedVal;
		modelInput.style.display = 'block';
	} else {
		selection.value = '__custom__';
		modelInput.style.display = 'block';
	}
}

// ---- First-run setup ----
function formFromObject(frame) {
	const fileObj = new FormData();
	Object.entries(frame).forEach(([keyName, val2]) => fileObj.append(keyName, val2));
	return fileObj;
}
async function runSetupWizard() {
	try {
		const str = await (await fetch('/settings')).json();
		// Setup already done, an account exists, or auth is blocking (sign-in screen
		// showing) -> skip the wizard.
		if (str.setup_done || (str.auth && str.auth.has_password) || str.auth_required) return false;
		document.getElementById('dau2WsTen').value = str.workspace_name || '';
		document.getElementById('setupWizard').classList.add('open');
		return true;
	} catch (err) {
		return false;
	}
}
if (document.getElementById('dau2Finish')) {
	document.getElementById('dau2Finish').addEventListener('click', async () => {
		const failure = document.getElementById('dau2Loi');
		failure.textContent = '';
		const chatSocket = document.getElementById('dau2WsTen').value.trim();
		const userName = document.getElementById('dau2Nguoi').value.trim();
		const passEl = document.getElementById('wzPass').value;
		const provider =
			(document.querySelector('input[name="wzprov"]:checked') || {}).value || 'anthropic-cli';
		const button = document.getElementById('dau2Finish');
		button.disabled = true;
		button.textContent = window.t('settings.saving');
		// The setup code field is in section 2 while the button and error line are far
		// below. Clicking with it empty showed only a red line at the bottom, not which
		// field was blank, and some users did not even know the field existed. So on
		// error, SCROLL to that exact field.
		const probeEmptyAnswer = (opt2, sentence) => {
			failure.textContent = sentence;
			button.disabled = false;
			button.textContent = window.t('app.wz_start');
			if (opt2) {
				try {
					opt2.scrollIntoView({ block: 'center', behavior: 'smooth' });
					opt2.focus();
				} catch (err) {}
			}
		};
		if (wizardRequired && !passEl) {
			return probeEmptyAnswer(document.getElementById('wzPass'), window.t('app.wz_pw_required'));
		}
		// The password is entered twice and compared before anything is sent, so a typo
		// never becomes the password of a new install. A deliberately blank password
		// (personal machine) requires both fields blank.
		const confirmEl = document.getElementById('wzPass2');
		if (confirmEl && passEl !== confirmEl.value) {
			return probeEmptyAnswer(
				passEl ? confirmEl : document.getElementById('wzPass'),
				window.t('app.pw_mismatch'),
			);
		}
		try {
			if (passEl) {
				const obj = await (
					await fetch('/auth/setup', {
						method: 'POST',
						body: formFromObject({ username: userName || 'admin', password: passEl }),
					})
				).json();
				// The setup code is gone: first run needs only a name and password. Any
				// remaining error concerns the password (too short...), so scroll back to the
				// password field.
				if (!obj.ok) {
					return probeEmptyAnswer(
						document.getElementById('wzPass'),
						obj.error || window.t('app.wz_pw_err'),
					);
				}
			}
			// Timezone: defines "today" for every report and reminder from the first chat
			// onward. Saved after the account so the request is authorised. Not blocking:
			// the account exists by this point, and a rejection (a name missing from the
			// server's tz database, very unlikely given the browser list) keeps the default,
			// which Settings can still change.
			const tzSelect = document.getElementById('dau2Tz');
			if (tzSelect && tzSelect.value) {
				await fetch('/settings', {
					method: 'POST',
					body: formFromObject({ section: 'locale', data: JSON.stringify({ tz: tzSelect.value }) }),
				});
			}
			await fetch('/settings', {
				method: 'POST',
				body: formFromObject({
					section: 'general',
					data: JSON.stringify({ workspace_name: chatSocket, setup_done: true }),
				}),
			});
			const PROVIDER_DEFAULT_MODEL = {
				'anthropic-cli': 'sonnet',
				'openai-oauth': 'gpt-5.5',
				'openrouter': 'openai/gpt-4o-mini',
			};
			const modelPrefs = {
				main: { provider: provider, model: PROVIDER_DEFAULT_MODEL[provider] || 'sonnet' },
			};
			const orKeyValue = (document.getElementById('dau2OrKhoaO') || {}).value;
			if (provider === 'openrouter' && orKeyValue && orKeyValue.trim())
				modelPrefs.openrouter_key = orKeyValue.trim();
			await fetch('/settings', {
				method: 'POST',
				body: formFromObject({ section: 'model', data: JSON.stringify(modelPrefs) }),
			});
			location.reload();
		} catch (err) {
			failure.textContent = window.t('app.err_net');
			button.disabled = false;
			button.textContent = window.t('app.wz_start');
		}
	});
}

// Wizard timezone step. Defaults to the browser's timezone, correct for nearly
// everyone installing on their own computer; on a VPS the server clock is
// usually UTC, which is precisely why the browser is asked instead of the
// server.
(() => {
	const selection = document.getElementById('dau2Tz');
	if (!selection || !window.NaotaTz) return;
	const nowTs = document.getElementById('dau2TzNay');
	function showImmediately() {
		if (nowTs)
			nowTs.textContent = selection.value
				? window.t('tz.now_there').replace('{time}', NaotaTz.nowIn(selection.value))
				: '';
	}
	function fillFields() {
		const rememberBox = selection.value || NaotaTz.detect() || 'Asia/Ho_Chi_Minh';
		selection.innerHTML = NaotaTz.options(rememberBox);
		selection.value = rememberBox;
		showImmediately();
	}
	selection.addEventListener('change', showImmediately);
	// Build the list when the wizard opens, not at every app start. Building it
	// queries the browser for the clock of about 420 timezones (roughly 100 ms on
	// desktop, several times more on a phone), and it used to run at each start and
	// again when the dictionary loaded, for a wizard an installed Naota never shows
	// again.
	const wizardEl = document.getElementById('setupWizard');
	const isShown = () => !!(wizardEl && wizardEl.classList.contains('open'));
	let wasFilled = false;
	function fillWhenShown() {
		if (isShown()) {
			wasFilled = true;
			fillFields();
		}
	}
	fillWhenShown();
	if (wizardEl && typeof MutationObserver === 'function') {
		new MutationObserver(() => {
			if (!wasFilled) fillWhenShown();
		}).observe(wizardEl, { attributes: true, attributeFilter: ['class'] });
	}
	window.addEventListener('naota:i18n', () => {
		if (wasFilled) fillFields();
	});
})();

// Wizard: provider choice (radio cards), showing the OpenRouter key field and
// connection tips.
(() => {
	const providerCards = document.querySelectorAll('#dau2Prov .dau2-the3');
	if (!providerCards.length) return;
	const orKeyBox = document.getElementById('dau2OrKhoa');
	const hintEl = document.getElementById('dau2ProvNhac');
	const PROVIDER_HINTS = {
		'anthropic-cli': () =>
			window.t('app.wz_hint_cli_1') +
			'<b>' +
			window.t('page.models.label') +
			'</b>' +
			window.t('app.wz_hint_cli_2'),
		'openai-oauth': () =>
			window.t('app.wz_hint_gpt_1') +
			'<b>' +
			window.t('page.models.label') +
			'</b>' +
			window.t('app.wz_hint_gpt_2'),
		'openrouter': () =>
			window.t('app.wz_hint_or_1') +
			"<a href='https://openrouter.ai/keys' target='_blank' style='color:var(--link-ink)'>openrouter.ai/keys</a>" +
			window.t('app.wz_hint_or_2'),
	};
	function choose(provider) {
		providerCards.forEach((each) => each.classList.toggle('sel', each.dataset.prov === provider));
		const resp2 = document.querySelector('input[name="wzprov"][value="' + provider + '"]');
		if (resp2) resp2.checked = true;
		if (orKeyBox) orKeyBox.style.display = provider === 'openrouter' ? '' : 'none';
		if (hintEl) hintEl.innerHTML = PROVIDER_HINTS[provider] ? PROVIDER_HINTS[provider]() : '';
	}
	providerCards.forEach((each) => each.addEventListener('click', () => choose(each.dataset.prov)));
	choose('anthropic-cli');
	window.addEventListener('naota:i18n', () => {
		const checkedInput = document.querySelector('input[name="wzprov"]:checked');
		choose((checkedInput && checkedInput.value) || 'anthropic-cli');
	});
})();

// == What the chat pane asks of the voice, and tells it (chat-frame.js, hosts.voice) ==
let readingDone = null; // the answer being read on its own: {timer, done}
function stopReading() {
	if (readingDone) clearInterval(readingDone.timer);
	readingDone = null;
}
const chatVoice = {
	inCall: () => handsFreeActive(),
	liveCall: () => talkMode && callMode === 'live' && !!window.NaotaVoiceLive && window.NaotaVoiceLive.isOn(),
	speakerBusy: () =>
		voice.isSpeaking() || voice.isPaused() || !!(voice.speechQueue && voice.speechQueue.length),
	interrupted() {
		const text = cutSpeechText;
		cutSpeechText = '';
		return text;
	},
	// A frame of an utterance the user spoke over or dropped.
	skip: (pkt) =>
		adaptiveDropped.has(pkt.utterance_id) ||
		(adaptiveLive.has(pkt.session_id) && adaptiveLive.get(pkt.session_id) !== pkt.utterance_id),
	typed(text, words, names) {
		const live = window.NaotaVoiceLive;
		if (!names) {
			live.sendText(text);
			return true;
		}
		const pinned = window.NaotaPin.get();
		const around = window.NaotaChatBlocks.openFileBlock(pinned && pinned.abs) + chat().context();
		return !!live.ask && !!live.ask(around + text, words, names);
	},
	net: (isUp) => applyActions(isUp ? turnTaker.wsUp() : turnTaker.wsDown()),
	turnStarted() {
		readTurn = { spoke: false, imLoa: false };
		applyActions(turnTaker.turnStart());
	},
	tool: (chatId, tool) => applyActions(turnTaker.toolCall(tool || '')),
	turnDone() {
		applyActions(turnTaker.turnDone());
		voiceChunker.reset();
	},
	turnFailed: () => applyActions(turnTaker.turnDone()),
	beforeSend() {
		stopReading();
		voice.stopSpeaking();
		voiceChunker.reset();
		endFollow(false);
		voice.resetSpokenWords();
		nhapGiong('');
	},
	stream({ text, delta, speak, el }) {
		if (!speak || !voice.ttsEnabled) return false;
		speakChunks(voiceChunker.push(delta, Date.now()), readTurn);
		startChunkClock();
		if (!followActive() || readTurn.imLoa) return false;
		startFollow(el, text, null, false);
		return true;
	},
	final({ text, speak, el }) {
		// A corrected answer while the first one is still being read: the words follow the new one.
		if (!speak && followState && followState.el === el) {
			startFollow(el, text, null, false);
			return true;
		}
		if (!speak || !voice.ttsEnabled) {
			voiceChunker.reset();
			return false;
		}
		const follows = followActive() && !readTurn.imLoa && !!el && !!text;
		if (follows) startFollow(el, text, null, false);
		speakChunks(voiceChunker.flush(), readTurn);
		if (!readTurn.spoke && !readTurn.imLoa && text) {
			voice.speak(text); // the engine could not be read while it wrote: read it once now
			readTurn.spoke = true;
		}
		return follows;
	},
	background({ text, el }) {
		if (!voice.ttsEnabled || (el && el.classList.contains('tin-nho'))) return;
		if (turnTaker.canSpeakNow()) voice.enqueueSpeak(text, { uncounted: true });
		else turnTaker.defer(text);
	},
	reminder: (pkt) => incomingFromReminder(pkt.content || ''),
	stopped() {
		const chatId = chat().sid();
		if (adaptiveLive.has(chatId)) adaptiveDropped.add(adaptiveLive.get(chatId));
		endFollow(false);
		voice.stopSpeaking();
	},
	chatChanged() {
		readTurn = { spoke: false, imLoa: false }; // cutting in on one chat does not silence the next
		if (talkMode) dropOldSessionWork();
		else stopHandsFree();
		applyActions(chat().running() ? turnTaker.turnStart() : turnTaker.turnDone());
	},
	brainChanged: () => stopHandsFree(),
	hangUp: () => stopHandsFree(),
	frame: (pkt) => onVoiceFrame(pkt),
	capabilities(list) {
		supportsAdaptive = (list || []).includes('adaptive_voice_v1');
		if (supportsAdaptive) adaptivePending.forEach((prog) => window.NaotaWsSend(prog.payload));
	},
	metadata(info, elm) {
		if (info.response_policy === 'ack_only' && !info.answer_requested)
			drawVoiceReceipt(elm, { ...info, session_id: chat().sid() });
	},
	// Reads one answer aloud, whatever the setting says. The voice queue has no callback per
	// request, so the end is polled, with a grace period before the first audio starts.
	speakOne(text, done) {
		stopReading();
		voice.stopSpeaking();
		if (!text) return false;
		voice.speak(text, { force: true });
		const since = Date.now();
		const timer = setInterval(() => {
			if (Date.now() - since < 4000 || voice.isSpeaking()) return;
			stopReading();
			done();
		}, 500);
		readingDone = { timer };
		return true;
	},
	stopOne() {
		stopReading();
		voice.stopSpeaking();
	},
};
document.addEventListener('visibilitychange', () => {
	if (document.hidden) adaptUi.save('hidden');
});

function startChat() {
	window.NaotaChatWiring.start({
		voice: chatVoice,
		brain: currentBrainPath,
		picker: graphSource,
		borrowed: pageKeepsChat,
		costLine: drawContextLine,
		usage: updateUsage,
		learn: autoLearnIfDue,
		keepAsk(elm, ask) {
			if (!followState || followState.el !== elm) return false;
			followState.ask = ask;
			return true;
		},
		// The sign-in screen; when a sign-in that worked here has run out, it says so.
		async openLogin(expired) {
			await setupAuthGate();
			const failure = document.getElementById('dangnhapLoi');
			if (expired && failure && authOverlay && authOverlay.classList.contains('open'))
				failure.textContent = window.t('app.ws_login_lost');
		},
	});
	// The restored chat may belong to a brain whose option is not in the list yet: its arrival
	// must not look like a switch.
	const kept = window.NaotaChatFrame.cx.room.cur;
	if (kept.sid && kept.brain) prevBrainPath = kept.brain;
}

// == Boot ==
setupAuthGate();
updateUsage();
startChat();
startStarfield();
setTimeout(graphIfHome, 4000); // graph starts from NaotaCockpit.firstPage / veManChinh
pumpLevel();
fetchMemoryStats();
loadBrainStats();
probeVault();

// == "Open as app" (PWA install), on desktop and Android, not only mobile ==
// Chrome/Edge fire beforeinstallprompt once the manifest qualifies (square PNG
// icon with sizes, see manifest.json). Hold the event and show a button in the
// status bar; only a click opens the browser's install dialog. Safari/Firefox
// lack the event so the button stays hidden, and iOS still uses Share -> Add to
// Home Screen.
(() => {
	const button = document.getElementById('caidat2UngdNut');
	if (!button) return;
	let installPrompt = null;
	const isInstalled = () => {
		try {
			return (
				window.matchMedia('(display-mode: standalone)').matches ||
				window.navigator.standalone === true
			); // legacy iOS standalone
		} catch (err) {
			return false;
		}
	};
	window.addEventListener('beforeinstallprompt', (ev) => {
		ev.preventDefault(); // suppress Android mini-infobar, our button decides
		installPrompt = ev;
		if (!isInstalled()) button.hidden = false;
	});
	button.addEventListener('click', async () => {
		if (!installPrompt) return;
		installPrompt.prompt();
		try {
			await installPrompt.userChoice;
		} catch (err) {}
		installPrompt = null;
		button.hidden = true; // if declined, browser re-fires next session, button returns
	});
	window.addEventListener('appinstalled', () => {
		installPrompt = null;
		button.hidden = true;
	});
	// Exposed so install-nudge.js shares this SAME beforeinstallprompt event. The
	// browser fires it only ONCE per session and it can be used only once, so two
	// separate listeners means one loses out; both must go through a single holder.
	window.NaotaInstall = {
		daLaApp: isInstalled,
		coHopCai: () => !!installPrompt,
		async moHopCai() {
			if (!installPrompt) return false;
			installPrompt.prompt();
			let result = null;
			try {
				result = await installPrompt.userChoice;
			} catch (err) {}
			installPrompt = null;
			button.hidden = true;
			return !!(result && result.outcome === 'accepted');
		},
	};
})();
