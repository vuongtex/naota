// Lấy host động → mở từ máy khác / đổi cổng vẫn chạy (không hardcode localhost)
const SOCKET_ORIGIN = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`;
const SOCKET_URL = `${SOCKET_ORIGIN}/ws`;
let ws = null;
let isBusyTurn = false; // = phiên ĐANG XEM có lượt chạy không (dẫn xuất từ turns[savedSessionId])
let turnWasCancelled = false; // (giữ để tương thích - không còn dùng)
// ĐA HỘI THOẠI SONG SONG: mỗi phiên giữ trạng thái stream RIÊNG, định tuyến theo session_id. Mở
// "hội thoại mới" KHÔNG giết phiên đang chạy - nó chạy nền + tự lưu, vào Lịch sử bấm lại xem tiếp.
const turns = {}; // sid -> { text, bubble, spoke, running }
if (!window.NaotaRunning) window.NaotaRunning = new Set(); // sid đang generate → sidebar hiện icon đang chạy
function newSid() {
	try {
		return crypto.randomUUID().replace(/-/g, '');
	} catch (err) {
		return Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
	}
}
function markSessionRunning(sessionId, enabled) {
	if (!sessionId) return;
	if (enabled) window.NaotaRunning.add(sessionId);
	else window.NaotaRunning.delete(sessionId);
	try {
		if (window.NaotaChatSide && window.NaotaChatSide.refresh) window.NaotaChatSide.refresh();
	} catch (err) {}
	announceTurn(sessionId);
}
// A chat turn started, made a step, or ended. The Jobs tab of the Partners page (agent-jobs.js) listens to show the
// assistant's running chat turn with its plan: a chat turn is not a queued job, so the tab looked empty while the
// assistant was clearly working.
function announceTurn(sessionId) {
	try {
		window.dispatchEvent(new CustomEvent('naota:chat-turn', { detail: { sid: sessionId } }));
	} catch (err) {}
}
// { sid, running, steps, buoc } of a chat's turn (the open chat when `sid` is empty), or null when none ran here.
window.NaotaChatLive = {
	turn: function (sessionId) {
		const sessId = sessionId || activeSid;
		const turn2 = sessId ? turns[sessId] : null;
		if (!turn2) return null;
		return {
			sid: sessId,
			running: !!turn2.running,
			steps: (turn2.buoc && turn2.buoc.so) || 0,
			buoc: turn2.buoc || null,
		};
	},
};

// Lưu & khôi phục phiên gần nhất (hội thoại + số liệu + session Claude)
const LAST_SESSION_KEY = 'naota.session.v1';
let chatLog = []; // [{role:"user"|"naota", text, atts}]
let activeSid = null; // session_id của Claude để resume sau khi F5
// Typed messages the server has not confirmed yet (chat_ack), kept in localStorage so a page the phone killed in the
// background still sends them after it reloads. See _trackUnacked.
const PENDING_KEY = 'naota.unacked.v1';
let unackedList = [];
try {
	const item = JSON.parse(localStorage.getItem(PENDING_KEY) || '[]');
	if (Array.isArray(item)) unackedList = item;
} catch (err) {}
const stopBtn = document.getElementById('stopBtn');
let stopToken = null; // tag phiên chat server phát qua message hello → Stop chỉ ngắt phiên MÌNH

function refreshStopBtn() {
	const busyNow = isBusyTurn || voice.isSpeaking();
	// while Naota works, typed text can still go out (as an add-on to the running turn).
	// 2026-11-19 (owner: "khi gõ trong lúc 1 lệnh đang chạy thì anh muốn nút ngắt lệnh chuyển thành nút gửi thêm việc
	// đang làm để không tốn thêm diện tích"): Stop and the add-on send share ONE spot. Text or an attachment in the box
	// turns Stop into send; emptying the box brings Stop back.
	const canAddon = canSendAddon();
	stopBtn.style.display = busyNow && !canAddon ? 'flex' : 'none';
	// With Stop gone, the send in its spot must be pressable: text that arrives without a keystroke (dictation, an
	// attachment) only reaches this function, not syncActiveUI, so the lock is refreshed here too.
	if (isBusyTurn) sendBtn.disabled = !canAddon || (sendBtn.dataset || {}).wsLock === '1';
	// two buttons. An empty box shows the voice chat button; text or an attachment turns
	// it into send. In a call the button stays the red hang-up and the dictate mic steps aside.
	const inCall = handsFreeActive();
	const hasContent = composerHasContent();
	sendBtn.style.display = (busyNow ? canAddon : hasContent) ? 'flex' : 'none';
	sendBtn.title = canAddon ? window.t('app.steer_send') : window.t('bar.send');
	voiceBtn.style.display = inCall || (!busyNow && !hasContent) ? '' : 'none';
	const dictateBtn = document.getElementById('dictBtn');
	if (dictateBtn) dictateBtn.style.display = inCall ? 'none' : '';
}
function composerHasContent() {
	try {
		return !!(chatInput.value.trim() || queuedFiles.some((item) => item.path));
	} catch (err) {
		return false;
	}
}
function canSendAddon() {
	try {
		return (
			isBusyTurn &&
			!handsFreeActive() &&
			!!(chatInput.value.trim() || queuedFiles.some((item) => item.path))
		);
	} catch (err) {
		return false;
	}
}

// Đồng bộ nút gửi/dừng + cờ isProcessing theo lượt của phiên ĐANG XEM (savedSessionId).
function syncBusyUi() {
	const turn2 = activeSid ? turns[activeSid] : null;
	isBusyTurn = !!(turn2 && turn2.running);
	// Workspace may lock send while its session is not ready (dataset.wsLock); both reasons count.
	sendBtn.disabled = (isBusyTurn && !canSendAddon()) || sendBtn.dataset.wsLock === '1';
	// Đang trả lời thì khoá nút gửi lại của mọi tin (CSS .transcript.busy) cho khỏi chồng lượt.
	try {
		chatArea.classList.toggle('busy', isBusyTurn);
	} catch (err) {}
	refreshStopBtn();
}

function stopTurn() {
	try {
		endFollow(false);
	} catch (err) {}
	voice.stopSpeaking();
	const sessionId = activeSid;
	try {
		if (window.NaotaLenh) window.NaotaLenh.tamDungVi(sessionId);
	} catch (err) {} // Dừng cũng tạm dừng /goal (không xoá)
	if (sessionId && adaptiveLive.has(sessionId)) adaptiveDropped.add(adaptiveLive.get(sessionId));
	// Dừng ĐÚNG phiên đang xem (phiên nền khác vẫn chạy). Server huỷ lượt + gửi turn_done về.
	if (sessionId && ws && ws.readyState === WebSocket.OPEN) {
		try {
			ws.send(JSON.stringify({ action: 'stop', session_id: sessionId }));
		} catch (err) {}
	}
	// Stopped: a message of this chat still waiting for its ack must not be sent again on the next socket.
	if (sessionId && unackedList.some((entry) => entry.sid === sessionId)) {
		unackedList = unackedList.filter((entry) => entry.sid !== sessionId);
		persistUnacked();
	}
	if (sessionId) {
		// Luôn gửi thêm qua HTTP: socket có thể OPEN trên giấy mà đã chết (máy ngủ, đổi Wi-Fi), lệnh
		// Dừng gửi vào đó là rơi mất. Dừng hai lần vô hại, server huỷ theo phiên. Job không phụ thuộc
		// connection nên HTTP luôn tới được đúng lượt.
		fetch('/stop', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ session_id: sessionId }),
		}).catch(() => {});
	}
	clearActivity();
	// Nhớ lượt vừa dừng: turn_done của nó có thể về SAU khi lượt mới đã chạy (xem _luotDaDung).
	if (sessionId && turns[sessionId] && turns[sessionId].running && turns[sessionId].id) stoppedTurns[sessionId] = turns[sessionId].id;
	if (sessionId && turns[sessionId]) turns[sessionId].running = false;
	markSessionRunning(sessionId, false);
	try {
		applyActions(turn.turnDone());
	} catch (err) {} // bấm Dừng: hết lượt, orb theo đạo diễn
	syncBusyUi();
}
function handsFreeActive() {
	return typeof handsFree !== 'undefined' && handsFree;
}
// (Naota Core spec 9): one line in the chat saying the open chat belongs to another brain, with a button to
// switch the dashboard to it. Naota already answers on that chat's brain (server side); this makes it visible.
function drawBrainLabel(nameKey, uiValue) {
	try {
		const chatBox = document.getElementById('chatArea');
		if (!chatBox || !nameKey) return;
		const existing = chatBox.querySelector('.nt-brain-note');
		if (existing) existing.remove();
		const obj = document.createElement('div');
		obj.className = 'nt-brain-note';
		obj.setAttribute('role', 'status');
		const spanEl = document.createElement('span');
		spanEl.textContent = window.t('app.brain_of_chat', { name: nameKey });
		obj.appendChild(spanEl);
		const sourceSel = document.getElementById('graphSource');
		if (sourceSel && uiValue && [...sourceSel.options].some((opt2) => opt2.value === uiValue)) {
			const node = document.createElement('button');
			node.type = 'button';
			node.className = 'nt-brain-note-btn';
			node.textContent = window.t('app.brain_switch_to', { name: nameKey });
			node.onclick = () => {
				sourceSel.value = uiValue;
				sourceSel.dispatchEvent(new Event('change'));
				obj.remove();
			};
			obj.appendChild(node);
		}
		chatBox.insertBefore(obj, chatBox.firstChild);
	} catch (err) {}
}
function currentBrainPath() {
	const val2 = document.getElementById('graphSource').value;
	return val2.startsWith('path:') ? val2.slice(5) : 'brain';
}

// Elements
const chatArea = document.getElementById('chatArea');
const chatInput = document.getElementById('chatInput');
const sendBtn = document.getElementById('sendBtn');
const voiceBtn = document.getElementById('voiceBtn');
const voiceInterim = document.getElementById('voiceInterim');

// ---- Voice V3: chữ đang nghe hiện NGAY TRONG KHUNG CHAT ----
// Trước đây chữ tạm đè lên khối não (#voiceInterim), xa cột hội thoại. Nay nó là một bong bóng
// NHÁP ở cuối cột chat, cùng vị trí tin thật sẽ xuất hiện khi gửi, như ChatGPT Voice. Rỗng thì
// gỡ bong bóng. Bong bóng nháp không vào convo, không lưu; khi gửi thì appendUserMessage thay nó.
let dictationBubble = null;
function nhapGiong(body2) {
	body2 = String(body2 || '').trim();
	if (voiceInterim) voiceInterim.textContent = '';
	if (!body2) {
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
		elem.className = 'msg msg-user msg-nhap-giong';
		elem.innerHTML = '<div class="bubble"><div class="utext"></div></div>';
		appendToChat(elem);
		dictationBubble = elem;
	}
	dictationBubble.querySelector('.utext').textContent = body2;
	stickToBottom();
}
const orbState = document.getElementById('orbState');

// Thanh trạng thái đã bỏ tên workspace + ngày tháng - element có thể không còn,
// nên mọi truy cập phải guard để trang không chết trắng nếu thiếu.
fetch('/config')
	.then((resp2) => resp2.json())
	.then((config) => {
		const wsNameEl = document.getElementById('workspaceName');
		if (wsNameEl) wsNameEl.textContent = config.workspace_name || 'NAOTA';
	})
	.catch(() => {});

// ============================================
// Orb state
// ============================================
function setOrbState(orbMode, labelText, petMood) {
	orbState.className = 'orb-state ' + orbMode;
	orbState.textContent = labelText;
	const isThinking = orbMode === 'thinking';
	thinkingOn = isThinking;
	if (graphInstance) graphInstance.setThinking(isThinking);
	// Linh vật ở mép màn hình diễn theo ĐÚNG trạng thái này, không có nguồn riêng: nếu chữ
	// trên orb nói "đang nghĩ" mà pet vẫn ngồi chớp mắt thì một trong hai đang nói dối.
	// Lớp rỗng "" của orb là trạng thái nghỉ.
	// `petState` chỉ khác `state` ở chỗ orb không vẽ riêng: "hearing" (mic đã bắt được giọng,
	// orb vẫn hiện lớp listening như lúc chờ nghe).
	try {
		if (window.NaotaPet) window.NaotaPet.setState(petMood || orbMode || 'idle');
	} catch (err) {}
	try {
		if (window.NaotaWorkspace) window.NaotaWorkspace.onChatState(orbMode || 'idle');
	} catch (err) {}
}

// ============================================
// Voice
// ============================================
const attention = new window.NaotaVoiceAttention.Attention();
const voice = new NaotaVoice({
	lang: 'vi-VN',
	// KHÔNG bật preserveTranscript. Bản trước bật nó: chữ Groq Whisper chỉ còn là "gợi
	// ý", tin gửi đi luôn là chữ Chrome, nên người đã CHỌN Groq cũng chỉ nhận được bản Chrome
	// tiếng Việt chép tiếng Anh thành "clash", "cloud Play". Phản hồi: "lần trước có bản
	// nhận đúng Việt Anh, tuyệt vời lắm, giờ không tái hiện được" - chính là bản trước đó.
	// Chữ Chrome vẫn hiện TẠM lúc đang nói; câu chốt gửi đi là chữ Groq (Groq lỗi thì chữ Chrome).
	onPlaybackError: () => flashNote(window.t('app.voice_playback_failed')),
	acceptTranscript: (body2) => !handsFree || attention.accept(body2),
	// Câu bị rào chú ý chặn nhưng mở đầu gần giống tên gọi ("Nau ta ơi"): cho tai nghe lại rồi
	// xét lại trên chữ của tai (voice.js onTranscript).
	wakeCandidate: (body2) => handsFree && attention.wakeCandidate(body2),
	onStart: () => {
		voiceBtn.classList.add('recording');
		if (!adaptive.running()) nhapGiong('');
		adaptive.start();
		applyActions(turn.micOn());
	},
	onInterim: (body2) => {
		if (handsFree && !attention.preview(body2)) {
			nhapGiong('');
			return;
		}
		if (adaptive.input(body2)) return;
		nhapGiong(body2);
		if (body2) petReaction('nghe'); // mỗi lần bắt thêm chữ, linh vật gật nhẹ một cái
		// Đang tạm dừng vì nghi chen ngang mà có chữ -> chen ngang THẬT: đạo diễn trả stop_tts.
		// Đọc phần Naota đã đọc ra tiếng TRƯỚC khi dừng, để tin kế tiếp mang ngắt_lời=.
		if (turn.interrupted && body2) turn.setInterruptedAt(voice.lastSpokenPrefix());
		applyActions(turn.interim(body2));
	},
	onTranscript: (body2) => {
		voiceBtn.classList.remove('recording');
		if (adaptive.manual(body2)) return;
		nhapGiong('');
		body2 = drawVoiceMsg(body2); // luật CHỜ / DỪNG của đạo diễn: trả "" khi không gửi
		if (body2) sendMessage(body2);
	},
	onEnd: () => {
		voiceBtn.classList.remove('recording');
		// Hands-free: giữ trạng thái chờ nghe lại, đừng reset về SẴN SÀNG cho đỡ nháy.
		// Phiên nghe kết thúc mà không có chữ (tiếng ồn rồi im) thì vẫn phải hạ cờ "đang nói":
		// endpoint("") không gửi gì, chỉ trả đạo diễn về listening để tin nền được đọc tiếp.
		if (adaptive.holding() || adaptive.blocked()) return;
		if (!handsFree) applyActions(turn.micOff());
		else applyActions(turn.endpoint(''));
	},
	onTranscribing: () => capNhatOrb(),
	onError: (failure) => {
		adaptive.save('capture_error');
		voiceBtn.classList.remove('recording');
		// Mic hỏng hẳn thì TẮT chế độ rảnh tay. Không tắt thì vòng giữ mic 500ms bên dưới cứ mở
		// lại mãi, mỗi lần một hộp thoại chặn - người dùng bấm OK xong nửa giây sau nó nổ tiếp,
		// không còn đường nào bấm vào trang nữa. Đúng cảnh người dùng từng gặp.
		if (voice.micHong && voice.micHong()) {
			stopHandsFree();
			applyActions(turn.errorMic(failure));
		} else applyActions(turn.micOff());
		warnMicError(failure);
	},
	// ---- Voice V1: móc nối đạo diễn (voice-turn.js) ----
	endpointDelay: (body2) => turn.delayFor(body2),
	onBargeStart: () => applyActions(turn.bargeStart()),
	// Nhá tiếng xong, chắc là người thật: dừng hẳn và mở tai ngay, không qua cửa sổ chờ chữ.
	onBargeConfirm: () => applyActions(turn.bargeConfirmed(voice.lastSpokenPrefix())),
	onSpeakStart: () => applyActions(turn.ttsStart()),
	onSpeakEnd: () => {
		applyActions(turn.ttsEnd());
		setTimeout(sendQueuedFiller, 0);
	}, // loa im thì gửi câu đang chờ
	onSlow: (isSlow) => applyActions(turn.setSlow(isSlow)),
});

// ============================================
// Voice V1 - đạo diễn hội thoại (voice-call-spec phụ lục A1)
// ============================================
// voice-turn.js giữ toàn bộ luật (chờ bao lâu rồi gửi, "khoan" nghĩa là gì, chen ngang thật
// hay giả); app.js chỉ THỰC HIỆN mảng hành động nó trả về và vẽ orb theo trạng thái thật.
const turn = new window.NaotaVoiceTurn.VoiceTurn({
	minDelay: parseInt(localStorage.getItem('naota.endpoint') || '1200', 10) || 1200,
});
let supportsAdaptive = false;
const adaptivePending = new Map(),
	adaptiveLive = new Map(),
	adaptiveDropped = new Set();
let adaptiveCarry = '';
const adaptive = window.NaotaAdaptiveUI({
	browserMode: () => callMode !== 'live',
	capable: () => supportsAdaptive,
	handsFree: () => handsFree,
	connected: () => !!ws && ws.readyState === WebSocket.OPEN,
	speaking: () => voice.isSpeaking(),
	managed: (enabled) => {
		voice.managedEndpoint = enabled && !attention.waiting() && !adaptive.blocked();
	},
	cancelCapture: () => voice.cancelListening(),
	draft: nhapGiong,
	preserve: (body2) => {
		chatInput.value = [chatInput.value, body2].filter(Boolean).join('\n');
	},
	accept: (body2) => !handsFree || attention.accept(body2),
	state: (isHolding) => {
		turn.userSpeaking = isHolding;
		turn.waiting = isHolding;
		applyActions(turn._recompute());
	},
	expireAttention: () => {
		attention.until = 0;
		attention.candidateUntil = 0;
	},
	keepAttention: () => attention.keepActive(),
	openAttention: () => attention.start(),
	listen: () => voice.startListening(true),
	stop: () => stopTurn(),
	interrupt: () => {
		if ((isBusyTurn || voice._awaitingFirstAudio) && activeSid) {
			adaptiveCarry = adaptiveLive.get(activeSid) || '';
			if (adaptiveCarry) adaptiveDropped.add(adaptiveCarry);
			stopTurn();
			voiceChunker.reset();
		}
	},
	send: (body2) => {
		fromVoice = true;
		sendMessage(body2, {
			adaptive: {
				utterance_id: newSid(),
				response_policy: 'ack_only',
				continuation_of: adaptiveCarry,
			},
		});
		adaptiveCarry = '';
	},
	// Chế độ tự nhiên chốt câu: tách bản ghi cho tai nghe lại trước khi huỷ phiên nhận dạng, rồi
	// mới gửi. Không có tai thì commitWithEar trả ngay chữ nháp.
	commit(body2) {
		const obj = this;
		voice.commitWithEar(body2).then((turn2) => obj.send(turn2 || body2));
	},
});
function drawVoiceReceipt(target, msgData) {
	if (target) {
		const node = document.createElement('button');
		node.type = 'button';
		node.className = 'js-btn';
		node.textContent = window.t('app.adaptive_answer');
		node.onclick = () => {
			if (!ws || ws.readyState !== WebSocket.OPEN || isBusyTurn) return;
			adaptiveDropped.delete(msgData.utterance_id);
			adaptiveLive.set(msgData.session_id, msgData.utterance_id);
			turns[msgData.session_id] = { text: '', bubble: null, spoke: false, running: true };
			ws.send(
				JSON.stringify({
					action: 'voice_answer',
					session_id: msgData.session_id,
					message_id: msgData.message_id,
					brain: currentBrainPath(),
				}),
			);
			node.disabled = true;
			syncBusyUi();
			applyActions(turn.turnStart());
		};
		const labelText = document.createElement('span');
		labelText.textContent = window.t('app.adaptive_ack') + ' ';
		target.append(labelText, node);
	}
}
function onAdaptiveReceipt(msgData) {
	const waiting = adaptivePending.get(msgData.utterance_id);
	if (waiting) {
		adaptivePending.delete(msgData.utterance_id);
		if (waiting.retryButton) waiting.retryButton.remove();
	}
	if (msgData.session_id !== activeSid) return;
	if (
		adaptiveDropped.has(msgData.utterance_id) ||
		(adaptiveLive.has(msgData.session_id) &&
			adaptiveLive.get(msgData.session_id) !== msgData.utterance_id)
	)
		return;
	if (msgData.type === 'voice_commit_error') {
		addErrorMessage(msgData.content);
		applyActions(turn.turnDone());
		return;
	}
	if (msgData.response_policy === 'ack_only' && !msgData.answer_requested) {
		const target = waiting && waiting.element;
		drawVoiceReceipt(target, msgData);
		delete turns[msgData.session_id];
		markSessionRunning(msgData.session_id, false);
		clearActivity();
		syncBusyUi();
		applyActions(turn.turnDone());
	} else if (msgData.created === false && !msgData.answer_requested && !msgData.running) {
		// A retry only retrieves a receipt; never regenerate a possibly executed action.
		delete turns[msgData.session_id];
		markSessionRunning(msgData.session_id, false);
		clearActivity();
		syncBusyUi();
		applyActions(turn.turnDone());
		flashNote(window.t('app.adaptive_received'));
	}
}
let _bargeTimer = null; // 2 giây sau khi tạm dừng mà không có chữ -> chen ngang giả
let fillerHoldTimer = null; // "khoan" rồi im lâu -> thôi chờ
let cutSpeechText = ''; // câu Naota bị ngắt lúc đọc, đi vào tin kế tiếp rồi xoá

// ---- Voice V3: cắt cụm cho loa + câu tiến độ (voice-call-spec phụ lục A2) ----
// Chữ stream của MỌI làn đi qua voice-chunker.js rồi mới ra loa: đọc theo cụm tự nhiên (hết
// câu, hoặc phẩy/liên từ khi cụm đầu, hoặc im lâu mà loa đang im) thay vì đọc từng mẩu vài từ.
const voiceChunker = new window.NaotaVoiceChunker.Chunker();
let chunkTimer = null;
function speakChunks(pieces, turn2) {
	if (turn2 && turn2.imLoa) return; // người dùng đã cắt lời lượt này, chữ còn lại chỉ hiện, không đọc
	(pieces || []).forEach((each) => {
		if (!each || !each.trim()) return;
		voice.enqueueSpeak(each);
		if (turn2) turn2.spoke = true;
		turn.noteSpoke();
	});
}
// Đồng hồ 150 ms chạy suốt lượt: đẩy cụm dở khi im lâu mà loa im, và nói câu tiến độ khi xử lý
// quá lâu chưa có chữ nào (chỉ trong phiên nói chuyện bằng giọng, tức đang rảnh tay).
function startChunkClock() {
	if (chunkTimer) return;
	chunkTimer = setInterval(() => {
		const turn2 = activeSid ? turns[activeSid] : null;
		if (!turn2 || !turn2.running) {
			clearInterval(chunkTimer);
			chunkTimer = null;
			return;
		}
		if (!voice.ttsEnabled || adaptive.holding()) return;
		speakChunks(voiceChunker.tick(Date.now(), !voice.isSpeaking()), turn2);
		if (handsFree) applyActions(turn.fillerCheck(Date.now()));
	}, 150);
}
function speakProgress() {
	const options = String(window.t('app.voice_filler') || '')
		.split('|')
		.map((str) => str.trim())
		.filter(Boolean);
	// uncounted: câu tiến độ không thuộc câu trả lời, không tính vào số từ đã đọc (chữ theo lời).
	if (options.length)
		voice.enqueueSpeak(options[Math.floor(Math.random() * options.length)], { uncounted: true });
}

// ---- Voice V3: chữ hiện THEO LỜI ĐỌC (karaoke), như ChatGPT Voice ----
// Đang nói chuyện bằng giọng thì hiện trọn cụm đang đọc để chữ không chạy sau loa
// (voice.visibleWords); ở Live thì theo tỉ lệ ms đã phát trên ms
// đã xếp lịch (NaotaVoiceLive.progress). Bị ngắt lời thì bong bóng dừng đúng chỗ đã nói kèm "…".
// Đọc xong hết mới vẽ markdown đầy đủ (ảnh, link, bảng, chip hỏi lại). Chữ đã về từ model mà
// chưa tới lượt phát thì chưa hiện.
let followState = null; // { el, text, ask, live, shown, chuaXong }
function followActive() {
	return handsFree && voice.ttsEnabled;
}
function startFollow(target, body2, askBlock, isLive) {
	if (!target) return;
	if (followState && followState.el !== target) endFollow(false);
	const existing = followState && followState.el === target ? followState : null;
	followState = {
		el: target,
		text: String(body2 || ''),
		ask: askBlock || (existing && existing.ask) || null,
		live: !!isLive,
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
			prog && prog.total > 0 ? Math.round(totalBytes * Math.min(1, prog.played / prog.total)) : Math.max(0, str.shown);
	} else num = voice.visibleWords();
	num = Math.max(str.shown, Math.min(num, totalBytes));
	if (num === str.shown) return;
	str.shown = num;
	str.el.querySelector('.bubble').innerHTML =
		num > 0 ? escapeHtml(chunker.takeWords(fullText, num)) : '<span class="theo-loi-cho">…</span>';
	stickToBottom();
}
// Kết thúc: vẽ đầy đủ (đọc xong hoặc chuyển lượt) hoặc đóng băng ở chỗ đã nói (bị ngắt lời).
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
		hostEl.innerHTML = markdownToHtml(str.text, undefined, str.el.dataset.anhV);
	}
	if (str.ask) window.NaotaAsk.render(str.el, str.ask, true);
	if (str.live && window.NaotaVoiceLive) window.NaotaVoiceLive.resetProgress();
}
// Gọi ~20 lần/giây từ vòng vẽ orb: cập nhật chữ, và khi lượt xong + loa im thì vẽ đầy đủ.
function followTick() {
	const str = followState;
	if (!str) return;
	drawFollow();
	let isRunning, speakerQuiet;
	if (str.live) {
		isRunning = str.chuaXong;
		speakerQuiet = !(window.NaotaVoiceLive && window.NaotaVoiceLive.isSpeaking());
	} else {
		const turn2 = activeSid ? turns[activeSid] : null;
		isRunning = !!(turn2 && turn2.running);
		speakerQuiet =
			!voice.isSpeaking() && !voice.isPaused() && !(voice.speechQueue && voice.speechQueue.length);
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
function capNhatOrb() {
	let [cssClass, labelKey] = ORB_TEXT[turn.state] || ORB_TEXT.idle;
	let labelText;
	if (handsFree && attention.waiting()) {
		cssClass = 'waiting';
		labelText = window.t('app.voice_focus_waiting');
	} else if (voice.isTranscribing && !voice.isListening && !voice.isSpeaking()) {
		cssClass = 'thinking';
		labelText = window.t('app.orb_transcribing');
	} else if (turn.state === 'listening' || turn.state === 'user_speaking') {
		labelText = handsFree ? window.t('app.orb_listening_always') : window.t('app.orb_listening');
	} else if (turn.state === 'processing' && turn.tool) {
		labelText = window.t('app.orb_tool', { tool: shortToolLabel(turn.tool).label });
	} else {
		labelText = window.t(labelKey);
	}
	if (turn.slow) labelText += ' · ' + window.t('app.orb_slow');
	if (turn.background > 0 && (turn.state === 'idle' || turn.state === 'listening')) {
		labelText += ' · ' + window.t('app.orb_background', { n: turn.background });
	}
	// Linh vật tách "đang chờ nghe" với "ĐÃ BẮT ĐƯỢC giọng" (user_speaking): orb dùng chung một
	// lớp cho cả hai, nên trước đây nói xong một câu mà pet không tỏ ra là đã nghe thấy gì.
	setOrbState(cssClass, labelText, cssClass === 'listening' && turn.state === 'user_speaking' ? 'hearing' : cssClass);
	if (typeof refreshCallBar === 'function') refreshCallBar();
}
// Báo linh vật những việc không phải trạng thái orb (xem NaotaPet.react trong pet.js).
function petReaction(nameKey) {
	try {
		if (window.NaotaPet && window.NaotaPet.react) window.NaotaPet.react(nameKey);
	} catch (err) {}
}

function applyActions(actionList) {
	(actionList || []).forEach((item) => {
		switch (item.type) {
			case 'state':
				capNhatOrb();
				break;
			case 'arm_endpoint':
				break; // voice.js tự đặt đồng hồ qua endpointDelay()
			case 'commit':
				cutSpeechText = item.interruptedAt || cutSpeechText;
				break; // sendMessage đọc rồi xoá
			case 'hold':
				clearTimeout(fillerHoldTimer);
				fillerHoldTimer = setTimeout(() => applyActions(turn.waitTimeout()), turn.opts.waitTimeoutMs);
				break;
			case 'stop_tts': {
				if (item.interrupted) {
					clearTimeout(_bargeTimer);
					_bargeTimer = null;
					endFollow(true);
				} // V3: đóng băng chỗ đã nói
				voice.stopSpeaking();
				// lượt vẫn chạy tiếp tới hết (không dừng), nhưng phần còn lại không đọc nữa, chỉ
				// hiện chữ. Không thì Naota nói đè lên câu người dùng vừa chen vào.
				const openTurn = activeSid ? turns[activeSid] : null;
				if (openTurn && openTurn.running) {
					openTurn.imLoa = true;
					voiceChunker.reset();
				}
				break;
			}
			case 'pause_tts':
				voice.pauseSpeaking();
				clearTimeout(_bargeTimer);
				_bargeTimer = setTimeout(() => {
					_bargeTimer = null;
					applyActions(turn.bargeTimeout());
				}, turn.opts.falseInterruptMs);
				break;
			case 'resume_tts':
				voice.resumeSpeaking();
				break;
			case 'listen':
				voice.startListening(true, true);
				break; // giữ tiếng đang tạm dừng
			case 'abort_listen':
				voice._muteRecognition();
				break; // đóng recognition, mic mở lại sau khi đọc xong
			case 'stop_turn':
				stopTurn();
				break;
			case 'flush_deferred':
				(item.texts || []).forEach((turn2) => {
					if (voice.ttsEnabled) voice.enqueueSpeak(turn2, { uncounted: true });
				});
				break;
			case 'speak_filler':
				speakProgress();
				break; // V3: "để mình xem nhé" khi việc lâu
			default:
				break;
		}
	});
}

// Chữ nghe xong -> đạo diễn quyết: gửi (trả lại chữ), chờ, hay dừng (trả "").
function drawVoiceMsg(body2) {
	const actionList = turn.endpoint(body2 || '');
	applyActions(actionList);
	const each = actionList.find((item) => item.type === 'commit');
	if (each) fromVoice = true; // sendMessage kế tiếp là tin từ mic
	return each ? each.text : '';
}
let fromVoice = false;

// ============================================
// Voice V2 - cài đặt giọng nói (chế độ, nghe bằng Groq) và bậc Live
// ============================================
let callMode = 'standard'; // standard | fast | live (đọc từ /voice/call, xem napCaiDatGiong)
// Rào im lâu chỉ bật ở đường Live (bỏ công tắc Tập trung): im 30 giây thì ngắt nhà cung cấp
// cho đỡ tốn hạn mức, câu nói thật đầu tiên là nối lại. Đường Cơ bản không có gì để ngắt nên nghe
// suốt cuộc gọi. Mọi chỗ đổi voiceMode đi qua hàm này để hai thứ không lệch nhau.
attention.enabled = false;
function setVoiceMode(modeName) {
	callMode = modeName;
	attention.enabled = modeName === 'live';
}

// ============================================
// Gọi điện (voice-call-spec mục 4): bấm mic là GỌI Naota. Thanh gọi
// (call-bar.js) trên khung chat cho biết cuộc gọi đang ở đâu, có nút tắt mic và cúp máy. Trạng
// thái lấy từ đúng nguồn thật của orb (đạo diễn lượt nói, rào chú ý, phiên Live).
// ============================================
// `var`, không `let/const`: capNhatOrb có thể chạy trước dòng này (vùng chết tạm thời ném lỗi).
var callState = {
	engine: 'basic',
	voice_mode: 'standard',
	basic_mode: 'standard',
	live_provider: '',
};
var callMicMuted = false;
// the conversation a call belongs to. Opening another conversation (Partners page, history, the bell) no
// longer hangs up (the mascot already has a hang-up button), so a ChatGPT Live call stays with
// the conversation it started in: reconnects reuse it, and its bubbles are drawn only while that one is on screen
// (the server stores every turn in it either way). Cleared on hang-up.
var callSessionId = null;
function callOnScreen() {
	return !callSessionId || callSessionId === activeSid;
}
// Leaving a conversation during a call: drop what was still heading to it (half-heard words, a queued barge-in, a
// reconnect resend) without ending the call. The same lines tatRanhTay runs before it hangs up.
function dropOldSessionWork() {
	sendGeneration++;
	clearTimeout(fillerTimer);
	fillerTimer = null;
	queuedFiller = null;
	fillerQueue = [];
	fillerOpts = null;
	clearTimeout(offlineQueueTimer);
	offlineQueueTimer = null;
	offlineQueue = [];
	if (callMode !== 'live') voice.cancelListening(); // the hands-free loop opens the mic again
}
var callBar = window.NaotaCallBar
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
	return window.t('call.engine_api', { provider: LIVE_ENGINE_LABELS[callState.live_provider] || 'API' });
}
function refreshCallBar() {
	if (!callBar || !handsFree) return;
	const isLive = window.NaotaVoiceLive;
	let state2 = 'listening',
		detail = '';
	if (earlyLiveSession)
		state2 = 'reconnecting'; // đang nghe nốt câu đánh thức, đường gọi đang nối sẵn
	else if (liveAwaitingWake || attention.waiting()) state2 = 'waiting_wake';
	else if (turn.state === 'reconnecting') state2 = 'reconnecting';
	else if (callMode === 'live' && !(isLive && isLive.isOn())) state2 = 'connecting';
	else if (turn.state === 'speaking' || (callMode === 'live' && isLive && isLive.isSpeaking()))
		state2 = 'speaking';
	else if (turn.state === 'processing' || liveToolCalls > 0) {
		state2 = 'working';
		// ask_naota là "giao bộ não chính", không phải tên công cụ người dùng hiểu: để "Đang làm việc".
		if (turn.tool && turn.tool !== 'ask_naota') detail = shortToolLabel(turn.tool).label;
	}
	callBar.setState(state2, detail);
}
// Tắt mic giữa cuộc gọi: Naota vẫn nói được, chỉ không nghe. Live tắt track; đường Cơ bản dừng
// nghe và vòng giữ mic (bên dưới) không mở lại cho tới khi bật lại.
function setMicMuted(isMuted) {
	callMicMuted = !!isMuted;
	// Cờ nằm trên voice (voice.muted): startListening tự từ chối, nên vòng giữ mic không cần biết.
	voice.muted = callMicMuted && callMode !== 'live';
	if (callMode === 'live') {
		try {
			window.NaotaVoiceLive.setMuted(callMicMuted);
		} catch (err) {}
	} else if (callMicMuted) voice.cancelListening();
	if (callBar) callBar.setMuted(callMicMuted);
}
function hangUp() {
	stopHandsFree();
	try {
		if (window.NaotaTts) window.NaotaTts.set(false);
	} catch (err) {}
}
// Live (ChatGPT Live hay Live API) mở không được trước khi sẵn sàng: cuộc gọi chuyển sang đường
// Cơ bản thay vì cúp, báo một dòng (spec mục 4). Lần gọi sau vẫn thử đường chính trước.
function fallBackToStandard(spokenSoFar = '', noteKey = 'call.fallback') {
	if (!voice.isSupported()) {
		stopHandsFree();
		return false;
	}
	setVoiceMode(callState.basic_mode || 'standard');
	flashNote(window.t(noteKey));
	if (callBar) callBar.setEngine(window.t('call.engine_basic'));
	voice.handsFree = true;
	adaptive.start();
	// The sentence that was heading to Live is not lost: it goes to the main model as a normal turn.
	if (spokenSoFar) sendMessage(spokenSoFar);
	else voice.startListening();
	return true;
}
// ChatGPT Live hết lượt giữa chừng: máy chủ đã cho tài khoản đó nghỉ tới giờ mở lại, nên hỏi
// lại đường gọi và mở NGAY đường kế tiếp: tài khoản ChatGPT thứ hai, Live qua API key, hay đường Cơ bản (trả lời bằng
// model chính). Trước đây cuộc gọi cứ nối lại đúng ChatGPT Live đã cạn và báo lỗi mãi. Giới hạn số lần đổi trong một
// cuộc gọi để hai đường cùng hỏng không đẩy qua đẩy lại vô tận.
const ROUTE_SWITCH_LIMIT = 3;
let routeSwitchCount = 0;
async function switchCallRoute(spokenSoFar) {
	if (!handsFree) return false;
	routeSwitchCount++;
	let callInfo = null;
	try {
		callInfo = await fetch('/voice/call', { cache: 'no-store' }).then((resp2) => resp2.json());
	} catch (err) {
		callInfo = null;
	}
	if (!handsFree) return false;
	if (callInfo && callInfo.voice_mode) callState = callInfo;
	if (routeSwitchCount <= ROUTE_SWITCH_LIMIT && callInfo && callInfo.voice_mode === 'live') {
		liveAwaitingWake = false;
		if (callBar) callBar.setEngine(callRouteName());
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
		// Tai nghe lại: máy chủ chọn tai (voice_ear.select_ear) từ cài đặt, key và bộ
		// não chính, nên trình duyệt không tự đoán từ stt_provider nữa. /voice/ear lỗi thì coi
		// như không có tai: câu gửi đi là chữ của trình duyệt như trước.
		// Đường gọi: máy chủ chọn ChatGPT Live / Live API / Cơ bản (voice_call.py), nên
		// chế độ của nút mic không còn đọc thẳng từ voice.mode nữa. /voice/call lỗi thì giữ khoá cũ.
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
		// the Edge voice saved on the server wins over the one this browser remembered. It used to live
		// only in localStorage, so a voice picked on the laptop never reached the phone, which kept speaking with
		// its old voice however many times the owner saved.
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
// a call or dictation in a partner's chat is heard by the ear of that partner's own model.
voice.sttSession = () => activeSid || '';
loadVoiceSettings();
window.NaotaVoiceMode = { refresh: loadVoiceSettings, get: () => callMode, voice };

// Bậc Live: mic bấm là mở phiên nghe nói thẳng thay cho Web Speech. Bản ghi chữ hai chiều
// vào khung chat như tin thường; orb theo cùng đạo diễn (nói / nghe / gọi tool).
let liveUserMsg = null,
	liveReplyText = '',
	liveReplyBubble = null,
	liveContextTimer = null;
let liveStartCounter = 0;
let liveAwaitingWake = false,
	liveBusyTill = 0;
// Nối lại NHANH. Đo trên server thử: từ lúc người dùng ngừng nói tới
// lúc nghe Naota mất ~5 giây, trong đó ~2,6 giây là mở mic, nối máy chủ, OpenAI dựng phiên và nối
// đường âm thanh. Nên nghe được mấy chữ đầu là bắt tay NGAY (noiSom), song song với lúc người dùng
// còn đang nói; câu chốt xong chỉ còn gắn mic và gửi câu (noiTiepPhienSom). Bắt tay lúc đó CHƯA giữ
// mic (deferMic) vì bộ nghe của trình duyệt còn đang nghe nốt câu và điện thoại chỉ cho một bên giữ mic.
let earlyLiveSession = null;
const EARLY_CONNECT_TIMEOUT_MS = 12000; // nối sớm mà mãi không có câu chốt (tiếng động) thì đóng, đỡ tốn hạn mức
// Cuộc gọi này đã nối Live ít nhất một lần. Từ đó trở đi, nối lại hỏng KHÔNG chuyển sang đường
// Cơ bản: ChatGPT Live lo trọn cuộc gọi, còn đường Cơ bản đọc bằng giọng Edge khác hẳn
// nên nghe như Naota "tự đổi giọng nữ sang giọng nam" giữa chừng.
let callConnected = false;
let liveToolCalls = 0;
// Only one capture is alive: Live is closed before this free browser listener starts.
// Lúc Live đã ngắt vì im lâu, CÂU NÓI THẬT đầu tiên là nối lại (attention.wakes): không
// bắt buộc gọi "Naota" nữa, vì trình duyệt hay chép tên thành "Nau ta" và cuộc gọi không nối lại được.
// Câu đó đi làm lời đầu của phiên mới (batLive) nên không mất chữ.
const wakeVoice = new NaotaVoice({
	lang: 'vi-VN',
	inputOnly: true,
	endpointDelay: (body2) => settleFillerLater(body2),
	onInterim: (body2) => {
		if (!liveAwaitingWake || !handsFree) return;
		nhapGiong(body2);
		if (callMode === 'live' && attention.wakes(body2)) connectEarly();
	},
	onTranscript: (body2) => {
		const passed = liveAwaitingWake && handsFree && callMode === 'live' && attention.wakes(body2);
		try {
			console.debug(
				'[naota] heard while waiting:',
				JSON.stringify(body2),
				passed ? '-> resume' : '-> ignore',
			);
		} catch (err) {}
		nhapGiong('');
		if (passed) continueVoiceFocus(body2);
		else cancelEarlyConnect();
	},
	onError: () => refreshVoiceFocus(),
});

// Lúc chờ, câu trọn ý chốt sau 0,7 giây im thay vì 1,2 giây: đường gọi đã nối sẵn nên phần
// nói thêm sau đó vẫn tới model qua mic. Câu dở dang (kết bằng "và", dấu phẩy...) giữ độ chờ dài của
// đạo diễn, không cắt ngang người đang nói.
const FILLER_SETTLE_MS = 700;
function settleFillerLater(body2) {
	const obj = turn.delayFor(body2);
	return obj > turn.opts.minDelay ? obj : Math.min(obj, FILLER_SETTLE_MS);
}
// Nối lại hỏng GIỮA cuộc gọi: thử lại một lần với đúng câu vừa nói (câu không mất); vẫn hỏng thì báo
// một dòng và quay về chờ, nói lại là thử tiếp. Lý do hỏng đã hiện ở dòng lỗi của onError.
const RECONNECT_RETRY_MS = 800;
function reconnectBroken(body2, tryNo) {
	if (!handsFree) return false;
	if (tryNo < 1) {
		setTimeout(() => {
			if (handsFree && callMode === 'live' && !liveAwaitingWake && !earlyLiveSession)
				startLive(body2, { lanThu: tryNo + 1 });
		}, RECONNECT_RETRY_MS);
		return false;
	}
	flashNote(window.t('call.reconnect_failed'));
	liveAwaitingWake = true; // bộ nghe chờ câu sau (tickVoiceFocus mở lại nó)
	refreshCallBar();
	return false;
}
function connectEarly() {
	if (earlyLiveSession || !liveAwaitingWake || !handsFree || callMode !== 'live' || !window.NaotaVoiceLive)
		return;
	startLive('', { som: true });
}
function cancelEarlyConnect() {
	const liveSession = earlyLiveSession;
	if (!liveSession) return;
	earlyLiveSession = null;
	clearTimeout(liveSession.henHuy);
	if (liveAwaitingWake) stopLive(); // vẫn đang chờ: đóng đường nối sớm, bộ nghe chờ câu sau
	refreshCallBar();
}
// Câu đánh thức chốt xong mà đường gọi đã nối sớm: nhả mic của bộ nghe, gắn mic vào phiên, gửi câu.
async function resumeEarlySession(liveSession, wakePhrase) {
	earlyLiveSession = null;
	clearTimeout(liveSession.henHuy);
	const wasReleased = await wakeVoice.waitForCaptureEnd();
	if (liveSession.ticket !== liveStartCounter || !handsFree) return false;
	if (!wasReleased) {
		stopHandsFree();
		addErrorMessage(window.t('app.voice_focus_mic_busy'));
		return false;
	}
	liveSession.pendingWake = wakePhrase;
	const passed = await liveSession.promise; // bắt tay còn dở thì chờ nốt
	if (liveSession.ticket !== liveStartCounter) return false;
	if (!passed) {
		if (handsFree) return callConnected ? reconnectBroken(wakePhrase, 0) : fallBackToStandard();
		return false;
	}
	if (!(await window.NaotaVoiceLive.attachMic())) return false; // lỗi mic: attachMic tự báo và đóng
	liveSession.guiCauDanhThuc();
	return true;
}

// Dự phòng khi máy không có bộ nhận giọng của trình duyệt (hay nó bị chặn): đo âm lượng mic, có
// người nói là nối lại. Câu đầu mất chữ (không có gì chép lại), nhưng cuộc gọi không kẹt ở "Đang chờ".
let levelWatcher = null,
	levelWatcherFailed = false;
async function startLevelWatch() {
	if (levelWatcher || levelWatcherFailed) return;
	let stopped = false;
	levelWatcher = {
		stop: () => {
			stopped = true;
		},
	}; // giữ chỗ: vòng 500 ms không mở lần hai
	try {
		const micConstraints = { echoCancellation: true, noiseSuppression: true }; // the mic picked in Settings > Voice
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
			micStream.getTracks().forEach((turn2) => turn2.stop());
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
		levelWatcherFailed = true; // không mở được mic: còn nút "Bấm để tiếp tục"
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
	const resumeButton = document.getElementById('voiceFocusResume');
	if (!resumeButton) return;
	resumeButton.hidden = !handsFree || !attention.waiting();
	const canWake =
		callMode !== 'live' || (wakeVoice.isSupported() && !wakeVoice.micHong()) || !levelWatcherFailed;
	resumeButton.textContent = window.t(
		canWake ? 'app.voice_focus_waiting' : 'app.voice_focus_click',
	);
	voiceBtn.classList.toggle('focus-waiting', !resumeButton.hidden);
}

function continueVoiceFocus(body2 = '') {
	if (!handsFree) return;
	// A click must not commit the ambient utterance already buffered while waiting.
	if (adaptive.blocked()) {
		adaptive.resume();
		return;
	}
	if (callMode !== 'live') voice.cancelListening();
	attention.start();
	if (liveAwaitingWake) {
		liveAwaitingWake = false;
		stopLevelWatch();
		wakeVoice.cancelListening();
		startLive(body2);
	} else if (callMode !== 'live') {
		voice.startListening();
	}
	refreshVoiceFocus();
	capNhatOrb();
}

function tickVoiceFocus() {
	if (!handsFree) return;
	// Only foreground replies prolong an already-open conversation. A background notification
	// cannot reopen it; stale processing is bounded for Live providers without turn_done.
	const isBusy =
		callMode === 'live'
			? !liveAwaitingWake &&
				(Date.now() < liveBusyTill ||
					liveToolCalls > 0 ||
					(window.NaotaVoiceLive && window.NaotaVoiceLive.isSpeaking()))
			: isBusyTurn || voice.isSpeaking() || voice.isTranscribing;
	if (isBusy) attention.keepActive();
	if (attention.waiting() && callMode === 'live' && !liveAwaitingWake) {
		liveAwaitingWake = true;
		stopLive(); // close the provider BEFORE listening for a wake word
		wakeVoice.setRecognitionLang(voice.lang);
	}
	if (liveAwaitingWake) {
		const canListen = wakeVoice.isSupported() && !wakeVoice.micHong();
		if (canListen && !wakeVoice.isListening && !wakeVoice.isTranscribing) wakeVoice.startListening(true);
		else if (!canListen) startLevelWatch();
	}
	refreshVoiceFocus();
	capNhatOrb();
}
// Ngữ cảnh giao diện vào phiên Live (GPT-Live gọi là "share UI context"): cùng khối V1 gửi cho
// bộ não chính, đẩy khi ĐỔI (sendContext tự lọc trùng), dò 1,5 s một lần trong lúc mic mở.
function pushLiveContext() {
	try {
		if (!window.NaotaVoiceLive || !window.NaotaVoiceLive.isOn()) return;
		const audioCtx = window.NaotaUiContext
			? window.NaotaUiContext.build({ page: pageContext(), selection: selectionContext() })
			: '';
		window.NaotaVoiceLive.sendContext(audioCtx);
	} catch (err) {}
}
async function startLive(wakePhrase = '', { som: early = false, lanThu: tryNo = 0 } = {}) {
	if (!window.NaotaVoiceLive) {
		alert(window.t('app.live_missing'));
		return false;
	}
	if (!early && earlyLiveSession) return resumeEarlySession(earlyLiveSession, wakePhrase);
	const token = ++liveStartCounter;
	// Web Speech abort is asynchronous. On phones, wait until it actually releases capture.
	// Nối sớm thì KHÔNG chờ: bộ nghe còn đang nghe nốt câu, phiên chưa giữ mic (deferMic).
	if (!early) {
		const wasReleased = await wakeVoice.waitForCaptureEnd();
		if (token !== liveStartCounter || !handsFree) return false;
		if (!wasReleased) {
			stopHandsFree();
			addErrorMessage(window.t('app.voice_focus_mic_busy'));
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
	// Câu đánh thức đi làm lời đầu, chỉ khi phiên đã sẵn sàng; nối sớm thì câu tới sau ready.
	liveSession.guiCauDanhThuc = () => {
		if (!liveSession.pendingWake || !liveSession.readySeen || token !== liveStartCounter) return;
		const body2 = liveSession.pendingWake;
		liveSession.pendingWake = ''; // some providers emit ready twice
		window.NaotaVoiceLive.sendText(body2);
		if (callOnScreen()) {
			appendUserMessage(body2, []);
			logTurn('user', body2, []);
		}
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
	liveBusyTill = Date.now() + 120000; // bounded setup, cleared by the first ready
	liveReplyText = '';
	liveReplyBubble = null;
	const liveStart = window.NaotaVoiceLive.start({
		deferMic: early,
		sessionId: () => callSessionId || activeSid,
		brain: () => currentBrainPath(),
		language: () => (voice.langAuto ? 'auto' : voice.lang),
		onStarted: () => {
			voiceBtn.classList.add('recording');
			applyActions(turn.micOn());
			clearInterval(liveContextTimer);
			liveContextTimer = setInterval(pushLiveContext, 1500);
			pushLiveContext();
		},
		onStopped: () => {
			clearInterval(liveContextTimer);
			liveContextTimer = null;
			nhapGiong('');
			if (liveReplyText.trim() && callOnScreen())
				logTurn('naota', liveReplyText.trim(), null, null);
			if (followState && followState.live) endFollow(true);
			liveReplyText = '';
			liveReplyBubble = null;
			voiceBtn.classList.remove('recording');
			applyActions(turn.micOff());
		},
		onReady: (obj) => {
			if (token !== liveStartCounter || !handsFree) return;
			if (!sawReady) {
				sawReady = liveSession.readySeen = true;
				callConnected = true;
				routeSwitchCount = 0;
				liveBusyTill = 0;
				attention.keepActive();
			}
			if (obj && obj.session_id && !activeSid) {
				activeSid = obj.session_id;
				saveSession();
			}
			if (obj && obj.session_id && !callSessionId) callSessionId = obj.session_id;
			// Nối sớm: mic chưa gắn thì câu đánh thức chờ noiTiepPhienSom gửi sau khi gắn mic.
			if (earlyLiveSession !== liveSession) liveSession.guiCauDanhThuc();
		},
		onSpeakStart: () => applyActions(turn.ttsStart()),
		onSpeakEnd: () => {
			liveBusyTill = 0;
			attention.keepActive();
			applyActions(turn.ttsEnd());
		},
		onInterrupted: () => {
			endFollow(true);
			attention.keepActive();
			liveBusyTill = Date.now() + 120000;
			liveReplyText = '';
			liveReplyBubble = null;
		},
		// Kết quả ĐẦY ĐỦ của bộ não chính (bảng, link, file) thành bong bóng riêng: model nói chuyện
		// chỉ đọc phần tóm tắt, không có bong bóng này thì số liệu chi tiết mất hút.
		onToolResult: (toolName2, body2) => {
			if (!String(body2 || '').trim() || !callOnScreen()) return;
			addAssistantMessage(body2, Date.now(), currentBrainPath());
			logTurn('naota', body2, null, null);
		},
		onTool: (toolName2, toolStatus) => {
			// A running tool is real work, not idle: only done/connection close/user stop may
			// release it. An arbitrary idle timeout must not cancel a legitimate long task.
			if (toolStatus === 'running') liveToolCalls++;
			else {
				liveToolCalls = Math.max(0, liveToolCalls - 1);
				attention.keepActive();
			}
			if (toolStatus === 'running') applyActions(turn.toolCall(toolName2));
			else applyActions(turn.turnDone());
		},
		onTranscript: (speaker, body2, isFinal) => {
			const onScreen = callOnScreen();
			if (speaker === 'user') {
				if (body2.trim()) {
					attention.keepActive();
					liveBusyTill = Date.now() + 120000;
				}
				if (!onScreen) return;
				if (isFinal && body2.trim()) {
					nhapGiong('');
					appendUserMessage(body2.trim(), []);
					logTurn('user', body2.trim(), []);
				} else nhapGiong(body2);
				return;
			}
			liveReplyText += body2;
			if (!onScreen) return;
			if (!liveReplyBubble) liveReplyBubble = makeStreamBubble();
			liveReplyBubble.dataset.md = liveReplyText; // copy ra markdown gốc, kể cả hội thoại bằng giọng
			if (followActive())
				startFollow(liveReplyBubble, liveReplyText, null, true); // V3: chữ theo tiếng
			else {
				liveReplyBubble.querySelector('.bubble').innerHTML = markdownToHtml(
					liveReplyText,
					undefined,
					liveReplyBubble.dataset.anhV,
				);
				stickToBottom();
			}
		},
		onTurnDone: () => {
			liveBusyTill = 0;
			attention.keepActive();
			if (liveReplyText.trim() && callOnScreen())
				logTurn('naota', liveReplyText.trim(), null, null);
			if (followState && followState.live && followState.el === liveReplyBubble) followState.chuaXong = false; // vẽ đủ khi loa im
			liveReplyText = '';
			liveReplyBubble = null;
			applyActions(turn.turnDone());
		},
		onError: (text2, errCode) => {
			liveBusyTill = 0;
			if (errCode === 'quota' || errCode === 'use_basic') {
				// Not a fault to retry: the path is out (ChatGPT plan out of quota). One quiet line, then the next path.
				liveSession.doiDuong = true;
				if (earlyLiveSession !== liveSession) flashNote(String(text2 || ''));
				applyActions(turn.turnDone());
				// Mid-call (the line was up): the provider may keep the dead session open, so close it and move on now.
				// Before the line is up, the failed handshake below takes the same turn.
				if (sawReady && token === liveStartCounter && handsFree) {
					stopLive();
					switchCallRoute('');
				}
				return;
			}
			if (earlyLiveSession === liveSession) return; // nối sớm hỏng: im lặng, câu chốt sẽ mở lại từ đầu
			addErrorMessage(
				String(text2 || '').startsWith('mic:')
					? window.t('app.mic_denied')
					: window.t('app.live_error') + ' ' + text2,
			);
			applyActions(turn.turnDone());
		},
		// Đóng TRƯỚC khi sẵn sàng là mở không được: để nhánh dưới chuyển sang đường Cơ bản.
		onClosed: () => {
			if (earlyLiveSession === liveSession) {
				earlyLiveSession = null;
				clearTimeout(liveSession.henHuy);
				refreshCallBar();
				return;
			}
			if (!sawReady || token !== liveStartCounter) return;
			if (liveSession.doiDuong && handsFree) {
				switchCallRoute('');
				return;
			} // ran out mid-call: next path at once
			// a Live connection that drops in the middle of a call (network, the provider, the browser) used to
			// hang the whole call up. Now the call waits, like after a silence: speaking reopens Live. Only the Hang up
			// button, the mascot or Esc end the call.
			if (!handsFree) return;
			flashNote(window.t('call.dropped'));
			liveAwaitingWake = true; // tickVoiceFocus opens the wake listener
			refreshCallBar();
			refreshVoiceFocus();
		},
	});
	liveSession.promise = liveStart;
	const passed = await liveStart;
	if (token !== liveStartCounter) return false;
	if (early) {
		// Nối sớm hỏng thì bỏ, vẫn chờ: câu chốt sẽ mở phiên mới (batLive thường).
		if (!passed && earlyLiveSession === liveSession) {
			earlyLiveSession = null;
			clearTimeout(liveSession.henHuy);
			refreshCallBar();
		}
		return passed;
	}
	if (!passed && liveSession.doiDuong && handsFree) return switchCallRoute(liveSession.pendingWake || wakePhrase);
	if (!passed) {
		// Mở không được TRƯỚC khi sẵn sàng. Đầu cuộc gọi: chuyển đường Cơ bản như cũ. Giữa cuộc gọi: giữ
		// ChatGPT Live, thử lại rồi chờ (noiLaiHong), không đổi giọng.
		if (handsFree && !sawReady)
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

// Dải việc nền (background-strip.js) báo số việc đang chạy để orb ghi hậu tố thật.
window.NaotaOrb = {
	setBackground: (num) => applyActions(turn.setBackground(num)),
	setVoiceJobs: (num) => setVoiceJobCount(num),
};

// ---- Voice V3: Naota TỰ HỎI THĂM khi việc nền chạy lâu ----
// Giao việc xong mà im lặng hàng phút thì người dùng "không rõ nó có chạy nền thật hay
// không": nên cho nó nói kiểu "để em xem nhé", "chờ em tý", "em vẫn chưa xong". Người thật
// nhận việc lâu thì thỉnh thoảng ngẩng lên nói một câu, chứ không ngồi câm.
//
// Ba luật giữ cho nó không thành phiền:
//   - THƯA DẦN: 25 giây, rồi 60, rồi 120, rồi mỗi 180 giây. Nhắc dày là tra tấn.
//   - Chỉ nói khi RẢNH THẬT (đạo diễn cho phép: không ai đang nói, loa đang im). Chen một câu
//     hỏi thăm vào giữa lời người dùng là đúng cái tội mà ngắt lời sinh ra để chữa.
//   - Chỉ khi đang rảnh tay và loa đang bật. Gõ chữ thì màn hình đã có dải việc nền rồi.
// Số việc đến từ /background (sổ thật của server), không phải đếm mò ở trình duyệt.
let voiceJobCount = 0,
	voiceJobMark = 0,
	checkInCount = 0,
	checkInTimer = null;
const CHECKIN_STEPS = [25000, 60000, 120000]; // sau đó lặp lại 180 giây một lần
function setVoiceJobCount(num) {
	const count2 = Math.max(0, parseInt(num, 10) || 0);
	if (count2 === voiceJobCount) return;
	const prevCount = voiceJobCount;
	voiceJobCount = count2;
	if (count2 > 0 && prevCount === 0) {
		voiceJobMark = Date.now();
		checkInCount = 0;
	}
	if (count2 === 0) {
		voiceJobMark = 0;
		checkInCount = 0;
	}
}
function scheduleCheckIn() {
	return checkInCount < CHECKIN_STEPS.length ? CHECKIN_STEPS[checkInCount] : 180000;
}
function checkBackgroundJobs() {
	if (!voiceJobCount || !voiceJobMark) return;
	if (!handsFree || !voice.ttsEnabled) return;
	if (!turn.canSpeakNow()) return; // đang nghe người dùng nói, hay loa đang bận
	if (Date.now() - voiceJobMark < scheduleCheckIn()) return;
	// Quá hai phút thì đổi giọng điệu: thừa nhận là lâu, đừng "sắp xong rồi" mãi.
	const labelKey = Date.now() - voiceJobMark > 120000 ? 'app.voice_cho_viec_lau' : 'app.voice_cho_viec';
	const options = String(window.t(labelKey) || '')
		.split('|')
		.map((str) => str.trim())
		.filter(Boolean);
	if (!options.length) return;
	checkInCount++;
	voiceJobMark = Date.now();
	// uncounted: câu hỏi thăm không thuộc câu trả lời nào, không tính vào chữ hiện theo lời đọc.
	voice.enqueueSpeak(options[Math.floor(Math.random() * options.length)], { uncounted: true });
}
checkInTimer = setInterval(checkBackgroundJobs, 2000);

// ============================================
// WebSocket
// ============================================
function connect() {
	// Chống nối trùng: connect() giờ được gọi từ HAI đường (chuỗi retry 3s của onclose, và
	// bộ hồi sức sau khi app màn hình chính bị iOS đóng băng nền). Hai đường cùng chạy mà
	// không có chốt này là hai socket song song, mọi tin nhắn về gấp đôi.
	if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
	ws = new WebSocket(SOCKET_URL);
	lastFrameAt = Date.now();
	lastPingAt = 0;
	// a handshake that hangs (server busy, a proxy holding the request) used to leave the page "reconnecting"
	// for minutes, since nothing retried a socket stuck in CONNECTING. Give it WS_MO_MS, then close it: onclose retries.
	const openSocket = ws;
	setTimeout(() => {
		if (openSocket === ws && openSocket.readyState === WebSocket.CONNECTING) {
			logDisconnect('connect_timeout', false, 0);
			try {
				openSocket.close();
			} catch (err) {}
		}
	}, SOCKET_OPEN_MS);
	ws.onopen = () => {
		socketOpenedAt = Date.now();
	};
	// Mất socket là trạng thái THẬT người dùng cần thấy ("ĐANG KẾT NỐI LẠI"), không phải đoán.
	ws.onclose = (ev) => {
		logDisconnect(ev && ev.code, !!(ev && ev.wasClean), socketOpenedAt);
		if (!socketOpenedAt) recheckLoginAfterRefusal();
		socketOpenedAt = 0;
		try {
			applyActions(turn.wsDown());
		} catch (err2) {}
		showOffline(true);
		setTimeout(connect, 3000);
	};
	ws.onmessage = (ev) => {
		lastFrameAt = Date.now();
		lastPingAt = 0;
		const msgData = JSON.parse(ev.data);
		if (msgData.type !== 'pong') onServerMessage(msgData);
	};
}

// ---- Socket chết mà không đóng ----
// Máy ngủ, đổi Wi-Fi, router rớt kết nối: trình duyệt vẫn giữ socket ở trạng thái OPEN và không
// bao giờ gọi onclose. Lượt chat vẫn chạy xong trên server, nhưng câu trả lời không tới được, nên
// chữ "Naota đang suy nghĩ..." đếm mãi, người dùng phải gửi lại câu lệnh.
// Im quá WS_IM_MS thì hỏi server một tiếng; không ai đáp trong WS_PONG_MS là socket chết thật:
// bỏ nó, nối socket mới. Lời chào "hello" của socket mới đồng bộ lại lượt đang chạy và câu trả lời
// đã xong trong lúc đứt.
// pong wait 10s -> 20s. A server busy for a few seconds answers late, and dropping a live socket then only
// adds a reconnect on top of the wait.
const SOCKET_QUIET_MS = 30000,
	SOCKET_PONG_MS = 20000,
	SOCKET_OPEN_MS = 10000;
let lastFrameAt = 0,
	lastPingAt = 0;

// ---- Dấu vết đứt kết nối ----
// Từng gặp: Safari mất kết nối tới 10 phút trong khi Chrome mở cùng lúc vẫn chạy. Không có số liệu thì mỗi lần
// chỉ đoán được. Mỗi lần đứt ghi mã đóng (1006 = đứt không lời chào, "ping" = socket im không đáp, "connect_timeout"
// = bắt tay treo), socket đã sống bao lâu, mốc bắt đầu đứt; nối lại được thì gửi một lần về máy chủ (POST
// /diag/ws-drops, xem ở /health/loop). Chỉ giữ 10 lần gần nhất, gửi hỏng thì bỏ.
let socketOpenedAt = 0,
	socketDrops = [],
	socketDropsSince = 0;
function logDisconnect(errCode, cleanClose, openedAt) {
	const nowTs = Date.now();
	if (!socketDropsSince) socketDropsSince = nowTs;
	socketDrops.push({
		code: String(errCode == null ? '' : errCode),
		clean: !!cleanClose,
		open_s: openedAt ? (nowTs - openedAt) / 1000 : 0,
		at: nowTs / 1000,
	});
	if (socketDrops.length > 10) socketDrops.shift();
}
// ---- A socket refused at the handshake: maybe the login, not the network (users) ----
// The server refuses /ws when the session cookie is no longer valid (it expired after 30 days, a password change or a
// reset signed every browser out). The browser only sees a socket that never opened, so the page said "Mất kết nối
// tới máy chủ" and retried every 3 seconds forever, every list read 0, and restarting the server changed nothing.
// Ask /auth/status (public, cheap) at most every 15 s; signed out means the sign-in screen, not "reconnecting".
let loginCheckedAt = 0;
// True once this page has seen a valid session. A browser that was never signed in (first visit, someone else's device)
// also gets its socket refused, and must see a plain sign-in screen, not "your sign-in has expired" (2026-11-14).
let signedInHere = false;
async function recheckLoginAfterRefusal() {
	if (Date.now() - loginCheckedAt < 15000) return;
	loginCheckedAt = Date.now();
	const str = await fetchAuthState(1, 0);
	if (!(str && str.auth_required && !str.authed)) return;
	showOffline(false);
	await setupAuthGate();
	const failure = document.getElementById('authErr');
	if (signedInHere && failure && authOverlay && authOverlay.classList.contains('open'))
		failure.textContent = window.t('app.ws_login_lost');
}
// The same check when an HTTP call gets 401 while the socket is still open (fetch-gop.js raises the event): the
// session expired mid-use, so chat still answered but images and lists failed silently (2026-11-10).
window.addEventListener('naota:unauthorized', () => {
	recheckLoginAfterRefusal();
});
function reportDropToServer() {
	if (!socketDrops.length) return;
	const payloadBody = {
		ua: navigator.userAgent,
		down_s: socketDropsSince ? (Date.now() - socketDropsSince) / 1000 : 0,
		drops: socketDrops,
	};
	socketDrops = [];
	socketDropsSince = 0;
	try {
		fetch('/diag/ws-drops', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(payloadBody),
		}).catch(() => {});
	} catch (err) {}
}
function discardDeadSocket(cause) {
	logDisconnect(cause || 'ping', false, socketOpenedAt);
	socketOpenedAt = 0;
	const existing = ws;
	ws = null;
	if (existing) {
		existing.onclose = null;
		existing.onmessage = null;
		try {
			existing.close();
		} catch (err) {}
	}
	try {
		applyActions(turn.wsDown());
	} catch (err) {}
	showOffline(true);
	connect();
}
function probeSocket() {
	if (!ws || ws.readyState !== WebSocket.OPEN || document.hidden) return;
	const nowTs = Date.now();
	if (lastPingAt) {
		if (nowTs - lastPingAt > SOCKET_PONG_MS) discardDeadSocket();
		return;
	}
	if (nowTs - lastFrameAt < SOCKET_QUIET_MS) return;
	pingServer();
}
// Ask the server "still there?" now; _checkSocket drops the socket when no pong comes within WS_PONG_MS.
function pingServer() {
	if (!ws || ws.readyState !== WebSocket.OPEN || lastPingAt) return;
	lastPingAt = Date.now();
	try {
		ws.send(JSON.stringify({ action: 'ping' }));
	} catch (err) {
		discardDeadSocket();
	}
}
setInterval(probeSocket, 5000);

// ---- Hồi sức sau giấc ngủ nền (app "Thêm vào màn hình chính" trên iPhone) ----
// iOS đóng băng toàn bộ JS khi app xuống nền: socket chết, tin nhắn đến trong lúc ngủ
// không bao giờ tới luồng live. Tab Safari thường thì user vuốt F5 là xong; app standalone
// KHÔNG có nút reload nào cả - nên phải tự hồi sức: nối lại socket ngay (không đợi chuỗi
// retry 3s bắt kịp) và kéo lại hội thoại đang xem từ server để bù tin đã lỡ.
let pageHiddenAt = 0;
let greetedOnce = false; // đã nhận "hello" lần nào chưa: lần sau là socket nối lại
document.addEventListener('visibilitychange', () => {
	if (document.hidden) {
		pageHiddenAt = Date.now();
		adaptive.save('hidden');
		return;
	}
	resumeAfterSleep(false);
});
// bfcache trả trang về từ bộ nhớ (persisted): trạng thái là ảnh chụp cũ, luôn hồi sức.
window.addEventListener('pageshow', (ev) => {
	if (ev.persisted) resumeAfterSleep(true);
});
function resumeAfterSleep(forced) {
	// A message sent before the app went to the background is still unconfirmed: the socket died under it. Reconnect
	// now whatever the sleep length, `hello` sends it again.
	if (ws && ws.readyState === WebSocket.OPEN && unackedLate()) {
		pageHiddenAt = 0;
		discardDeadSocket();
		return;
	}
	// Ngủ dưới 20 giây (chuyển app qua lại) thì socket thường còn sống, đừng kéo lại hội
	// thoại một cách ồn ào - trừ khi bfcache (force) vì khi đó không biết đã ngủ bao lâu.
	if (!forced && (!pageHiddenAt || Date.now() - pageHiddenAt < 20000)) return;
	pageHiddenAt = 0;
	const socketAlive = !!(ws && ws.readyState === WebSocket.OPEN);
	try {
		connect();
	} catch (err) {} // đã có chốt chống trùng, gọi thừa vô hại
	// Socket còn sống thì tin đã đến khung hiện tại: giữ nguyên DOM, vị trí đọc và ô đang gõ.
	// Chỉ đồng bộ từ server khi socket đứt hoặc trang trở về từ bfcache.
	if (activeSid && (forced || !socketAlive)) {
		try {
			loadSession(activeSid);
		} catch (err) {}
	} else if (activeSid && turns[activeSid] && turns[activeSid].running) {
		// Customer report, 17/11/2026: asked on the phone, locked the screen, came back and the answer never showed, with
		// no reload button in the home-screen app. This page still believed the turn was running, so the last-message
		// check below stood aside, and a frozen socket only got dropped after the pong wait (up to 20 s more). The turn
		// may well have ended while the phone slept and its `turn_done` was lost with the socket: reconnect now, and
		// `hello` brings the turns really running plus the answers finished meanwhile.
		discardDeadSocket('resume');
	} else if (activeSid) {
		// Socket "còn sống" trên giấy: iOS hay trả về một socket readyState OPEN mà thực ra đã
		// chết trong lúc app ngủ, tin tới lúc đó rơi mất. Từng gặp: hỏi một câu mà
		// khung chat không có câu trả lời nào, phải hỏi lại. Hỏi server tin CUỐI một cái (rẻ),
		// lệch với khung đang hiện thì mới tải lại, không thì để yên.
		syncIfDrifted();
		// such a socket was only noticed after WS_IM_MS of silence plus the pong wait, up to 50 s of a chat
		// that looked stopped while its turn ran on the server. Ask the server right away instead.
		pingServer();
	}
}

// So tin cuối trên server với tin cuối đang hiện; lệch thì tải lại hội thoại từ server.
// Bỏ khối ẩn <!-- ... --> và khoảng trắng trước khi so, vì bản live và bản lưu có thể khác ở
// đúng mấy chỗ đó.
function normalizeNumberText(str) {
	return String(str || '')
		.replace(/<!--[\s\S]*?-->/g, '')
		.replace(/\s+/g, ' ')
		.trim()
		.slice(0, 80);
}
async function syncIfDrifted(retrying) {
	const sessionId = activeSid;
	if (!sessionId || (turns[sessionId] && turns[sessionId].running)) return;
	// A chat being opened meanwhile (the Partners page reopening its chat after a reload) wins: never redraw over it.
	const openSeq = openCounter;
	try {
		const str = await (await fetch(`/sessions/${encodeURIComponent(sessionId)}?limit=1`)).json();
		if (
			sessionId !== activeSid ||
			openSeq !== openCounter ||
			!str ||
			str.error ||
			(turns[sessionId] && turns[sessionId].running)
		)
			return;
		const msg = (str.messages || []).slice(-1)[0];
		if (!msg) return;
		const each = chatLog.length ? chatLog[chatLog.length - 1] : null;
		const sameRole = !!each && (msg.role === 'assistant') === (each.role === 'naota');
		const serverText = msg.role === 'user' ? chuNguoiGo(msg.content || '') : msg.content || '';
		if (!sameRole || normalizeNumberText(serverText) !== normalizeNumberText(each.text)) loadSession(sessionId);
		else clearOpenNotice(); // what is on screen is current after all
	} catch (err) {
		// A phone just back from sleep often has no network for a second or two: ask once more instead of giving up.
		if (!retrying) setTimeout(() => syncIfDrifted(true), 2000);
		// Customer report, 2026-11-20: giving up used to be silent, so the copy this browser kept looked current.
		else if (sessionId === activeSid && openSeq === openCounter && chatLog.length)
			showOpenNoticeLine(sessionId, 'stale');
	}
}

function onServerMessage(msgData) {
	// Server chào khi kết nối: đồng bộ các job vẫn đang chạy. Job thuộc server,
	// không thuộc WebSocket nên đóng/F5 tab rồi mở lại vẫn xem và Stop được.
	if (msgData.type === 'hello') {
		// Socket NỐI LẠI (không phải lần chào đầu): tin tới trong lúc đứt có thể đã rơi mất, ví dụ
		// câu trả lời của một lượt chạy xong khi điện thoại đang tắt màn hình. Đồng bộ nhẹ.
		// Customer report, 17/11/2026: the FIRST hello checks too. A home-screen app that iOS closed in the background starts
		// again from this browser's own copy of the chat (restoreSession), so an answer finished while it was closed never
		// showed: only a reconnect used to ask the server. One cheap read of the last message, a reload only when it differs.
		setTimeout(syncIfDrifted, 300);
		reportDropToServer();
		// Nhóm chat: gói team_message/team_replies lỡ trong lúc mất kết nối không được gửi lại, nên trang Nhóm
		// tự tải lại tin và kết cục lượt trả lời của nhóm đang mở khi socket nối lại.
		if (greetedOnce) {
			try {
				window.dispatchEvent(
					new CustomEvent('naota:team-event', { detail: { type: 'team_resync' } }),
				);
			} catch (err) {}
		}
		// T2: gói chat_reaction (trạng thái host đổi) lỡ trong lúc mất kết nối: hỏi lại reaction của phiên đang mở.
		if (greetedOnce) {
			try {
				if (window.NaotaChatReactions && activeSid)
					window.NaotaChatReactions.refresh(activeSid);
			} catch (err) {}
		}
		// Live inbox: a customer chat that changed while the socket was down sent its event to nobody. The open inbox reloads.
		if (greetedOnce) {
			try {
				window.dispatchEvent(
					new CustomEvent('naota:conversations-changed', { detail: { ids: [], all: true } }),
				);
			} catch (err) {}
		}
		greetedOnce = true;
		supportsAdaptive = (msgData.capabilities || []).includes('adaptive_voice_v1');
		stopToken = msgData.stop_tag || null;
		if (window.NaotaRunning) window.NaotaRunning.clear();
		Object.keys(turns).forEach((sessionId) => {
			if (turns[sessionId]) turns[sessionId].running = false;
		});
		stoppedTurns = {}; // socket mới: turn_done của lượt đã dừng trên socket cũ không còn tới

		(msgData.running || []).forEach((jobInfo) => {
			const sessionId = jobInfo.session_id;
			if (!sessionId) return;
			const prevTurn = turns[sessionId] || {};
			turns[sessionId] = {
				text: jobInfo.text || prevTurn.text || '',
				bubble: prevTurn.bubble || null,
				spoke: !!prevTurn.spoke,
				running: true,
			};
			markSessionRunning(sessionId, true);
		});
		// Typed messages the old socket may have swallowed go out again now (the server drops a copy it already has).
		resendPending();
		// Lượt của phiên đang xem đã xong trong lúc đứt (lỗi hoặc không có chữ thì không có gì để tải
		// lại): bỏ chip "đang suy nghĩ" còn sót, không thì nó đếm mãi trong khi nút Gửi đã mở lại.
		if (activeSid && !(turns[activeSid] && turns[activeSid].running)) clearActivity();
		syncBusyUi();
		announceSessions();
		// Lượt đang chờ gói thuê bao mở lại hạn mức: dựng lại thẻ "tự chạy lại" cho phiên đang xem.
		try {
			if (window.NaotaResume) window.NaotaResume.fromHello(msgData.resumes || [], activeSid);
		} catch (err) {}
		applyActions(turn.wsUp()); // socket đã nối: orb thôi "ĐANG KẾT NỐI LẠI"
		showOffline(false);
		repaintRunningTurn(); // after baoDutMang: it removes the shared chip, the running turn's included
		if (supportsAdaptive) adaptivePending.forEach((prog) => ws.send(JSON.stringify(prog.payload)));
		flushOffline(); // và những câu nói lúc mất mạng được gửi đi, không bốc hơi
		return;
	}
	if (['voice_receipt', 'voice_commit_error'].includes(msgData.type)) {
		onAdaptiveReceipt(msgData);
		return;
	}
	if (msgData.type === 'voice_busy' && msgData.utterance_id) {
		const waiting = adaptivePending.get(msgData.utterance_id);
		if (waiting) {
			// Never retry an obsolete utterance into a new session or over a newer request.
			const tryAgain = () => {
				if (
					adaptivePending.get(msgData.utterance_id) === waiting &&
					!adaptiveDropped.has(msgData.utterance_id) &&
					ws &&
					ws.readyState === WebSocket.OPEN
				)
					ws.send(JSON.stringify(waiting.payload));
			};
			if (performance.now() - waiting.since < 30000) setTimeout(tryAgain, 1000);
			else if (!waiting.retryButton && waiting.element) {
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
				if (msgData.session_id === activeSid) {
					delete turns[msgData.session_id];
					clearActivity();
					syncBusyUi();
					applyActions(turn.turnDone());
					flashNote(window.t('app.adaptive_not_sent'));
				}
			}
		}
		return;
	}
	if (['voice_busy', 'voice_answer_unavailable'].includes(msgData.type)) {
		if (msgData.session_id === activeSid) {
			flashNote(window.t('app.adaptive_received'));
			delete turns[msgData.session_id];
			syncBusyUi();
			applyActions(turn.turnDone());
		}
		return;
	}
	if (
		msgData.utterance_id &&
		(adaptiveDropped.has(msgData.utterance_id) ||
			(adaptiveLive.has(msgData.session_id) &&
				adaptiveLive.get(msgData.session_id) !== msgData.utterance_id))
	) {
		if (msgData.type === 'turn_done' && msgData.session_id === activeSid && queuedFiller) flushFiller();
		return;
	}
	if (msgData.type === 'chat_ack') {
		handleChatAck(msgData);
		return;
	}
	if (msgData.type === 'ui_action') {
		// Tool naota_ui (server) bảo dashboard mở trang / file / việc. ui-actions.js kiểm rồi làm
		// và tự trả ui_result về server để tool trả lời model ngay trong lượt.
		try {
			if (window.NaotaUiActions) window.NaotaUiActions.handle(msgData);
		} catch (err) {}
		return;
	}

	// Định tuyến theo session_id: sự kiện của phiên ĐANG XEM thì render trực tiếp; phiên nền thì
	// chỉ tích luỹ vào buffer + đánh dấu "đang chạy" ở Lịch sử (server đã tự lưu vào DB).
	const sessionId = msgData.session_id || null;
	const isViewed = !!sessionId && sessionId === activeSid;
	// CHỈ khung của một LƯỢT mới được dựng bộ đệm và đánh dấu phiên "đang chạy". Khung NGOÀI
	// lượt (push của việc nền, inbox...) tuyệt đối không được: `turn_done` đã xoá turns[sid] khi
	// lượt kết thúc, nên dựng lại ở đây là HỒI SINH một lượt đã chết với cờ running=true mà
	// không còn turn_done nào tới để hạ nó xuống. Hậu quả dây chuyền: syncActiveUI khoá nút gửi,
	// sendMessage nuốt lặng mọi tin sau đó, và vòng giữ mic không mở lại vì tưởng đang xử lý -
	// khung chat chết cứng ở "đang suy nghĩ" ngay sau khi một việc nền báo xong. Đã gặp
	// "sau khi có đoạn chạy nền thì không nói nữa luôn, không nhắn tiếp vào khung chat".
	const TURN_FRAMES = [
		'status',
		'tool_call',
		'tool_result',
		'stream',
		'response',
		'error',
		'turn_done',
	];
	const turn2 = !sessionId
		? null
		: turns[sessionId] ||
			(TURN_FRAMES.includes(msgData.type)
				? (turns[sessionId] = { text: '', bubble: null, spoke: false, running: true })
				: null);
	// Khung của lượt MỚI đã về: server chỉ nhận tin mới khi job cũ đã dứt, và turn_done của job
	// cũ đi trước trên cùng socket, nên nó không thể còn tới nữa - thôi chờ (xem _luotDaDung).
	if (
		sessionId &&
		stoppedTurns[sessionId] != null &&
		msgData.type !== 'turn_done' &&
		TURN_FRAMES.includes(msgData.type) &&
		turn2 &&
		turn2.id &&
		turn2.id !== stoppedTurns[sessionId]
	)
		delete stoppedTurns[sessionId];

	if (msgData.type === 'turn_saved' || msgData.type === 'chat_unread') {
		// 19/11/2026: an answer was saved somewhere: the red dots on the rail (rail-unread.js) read their counts again.
		try {
			window.dispatchEvent(new CustomEvent('naota:chat-activity', { detail: msgData }));
		} catch (err) {}
		if (msgData.type === 'chat_unread') return;
	}
	if (msgData.type === 'chat_agent_reaction') {
		// The chat's assistant put an emoji on the owner's message: chips under that bubble, kept in convo for F5.
		try {
			if (window.NaotaChatReactions && window.NaotaChatReactions.onAgentFrame) {
				window.NaotaChatReactions.onAgentFrame(msgData, {
					isOpen: isViewed,
					entryFor: isViewed ? userEntryOf : null,
				});
			}
			// A chat kept in the cache but not on screen: read it again, so going back draws the chip.
			if (sessionId && sessionId !== activeSid && sessionCache.has(sessionId)) fetchSession(sessionId).catch(() => {});
		} catch (err) {}
		return;
	}
	if (msgData.type === 'turn_saved' || msgData.type === 'chat_reaction') {
		// T2: turn_saved mang mã tin của câu trả lời vừa lưu (bong bóng vừa chốt nhận data-mid, hiện nút thả cảm xúc);
		// chat_reaction vẽ lại reaction của tin đó ở mọi bong bóng đang mở, kể cả khi đổi ở tab khác. Không đụng lượt đang chạy
		// (cả hai gói nằm ngoài KHUNG_LUOT nên không dựng lại turns[sid]).
		try {
			if (window.NaotaChatReactions)
				window.NaotaChatReactions.onFrame(msgData, { bubble: turn2 && turn2.bubble });
		} catch (err) {}
		// a chat answered while another one is on screen (the owner switched away mid-turn): refresh its kept
		// copy now, so going back draws the answer at once.
		try {
			if (msgData.type === 'turn_saved' && sessionId && sessionId !== activeSid && sessionCache.has(sessionId))
				fetchSession(sessionId).catch(() => {});
		} catch (err) {}
		return;
	}
	if (msgData.type === 'route') {
		// each turn says which model really answers. The model chip follows it (amber dot on a fallback
		// card) and the chat gets one quiet line when the turn moves to a fallback card or back. Outside KHUNG_LUOT: it
		// comes before "status" and must not start a turn of its own.
		let pendingLine = '';
		try {
			if (window.NaotaModelBar && window.NaotaModelBar.noteRoute)
				pendingLine = window.NaotaModelBar.noteRoute(sessionId, msgData);
		} catch (err) {}
		if (isViewed && pendingLine) noteRouteSwitch(pendingLine);
		return;
	}
	if (msgData.type === 'external_message') {
		// an outside AI posted into this chat through Naota Gate (server/chat_bridge.py). The server stored the
		// message already; the tab looking at the chat draws the bubble now, then the answer streams in like any turn.
		if (isViewed) {
			appendUserMessage(msgData.content || '', [], Date.now());
			logTurn('user', chuNguoiGo(msgData.content || ''), null, null);
			stickToBottom(true);
		}
		announceSessions();
		return;
	}
	if (msgData.type === 'push') {
		// Tin do việc chạy NỀN đẩy vào (việc Kanban / loop / nhắc hẹn xong), không thuộc lượt
		// hỏi-đáp nào. KHÔNG đụng turns[sid]: lượt đang chạy (nếu có) vẫn stream bình thường,
		// tin này chỉ chèn thêm một bong bóng. Server đã lưu vào kho phiên nên F5 vẫn còn.
		// a "call me" reminder rings whichever chat is open. Its message usually lands in the brain's Naota Core
		// chat (a reminder made without a chat id), so ringing only when that chat was the open one meant no call at all.
		const wasCalled = incomingFromReminder(msgData.content || '');
		if (isViewed) {
			const target = addAssistantMessage(msgData.content || '');
			logTurn('naota', msgData.content || '', null, null);
			// a reminder made with "call me" rings as an incoming call; otherwise a reminder that reads
			// aloud plays its voice note at once.
			if (!wasCalled) playReminder(target, msgData.content || '');
			// The memory receipt line is not a message: no reactions, never read aloud.
			if (target && target.classList.contains('msg-nho')) {
				stickToBottom();
				announceSessions();
				return;
			}
			// Tin đẩy về có mã tin: gắn hàng sáu cảm xúc ngay, kể cả tin báo goal (không còn hàng A3 riêng).
			if (
				target &&
				msgData.message_id != null &&
				window.NaotaChatReactions &&
				window.NaotaChatReactions.attach
			) {
				window.NaotaChatReactions.attach(target, {
					sid: msgData.session_id,
					mid: msgData.message_id,
					sha: msgData.content_sha || '',
					reaction: null,
					entry: null,
				});
			}
			stickToBottom();
			// Đọc tin nền chỉ khi người dùng KHÔNG đang nói hay đang nghe Naota nói dở (Voice V1):
			// chen một bản tin vào giữa câu người dùng là cắt ngang họ. Hoãn tới lúc rảnh.
			// Khối thẻ mục tiêu (Resonance M4, chat-resonance.js) đã vẽ ở bong bóng trên: bóc khỏi bản dùng để ĐỌC.
			if (window.NaotaResonance)
				msgData.content = window.NaotaResonance.tach(msgData.content || '').clean;
			if (voice.ttsEnabled) {
				// Đọc phần chữ, không đọc khối ẩn NAOTA_VIEC.
				const taskCard = window.NaotaViec
					? window.NaotaViec.tach(msgData.content || '').clean
					: msgData.content || '';
				if (turn.canSpeakNow()) voice.enqueueSpeak(taskCard, { uncounted: true });
				else turn.defer(taskCard);
			}
			try {
				if (target) target.scrollIntoView({ block: 'nearest' });
			} catch (err) {}
		}
		// Đang xem phiên KHÁC thì tin vẫn nằm trong kho phiên (server ghi trước khi bắn), chỉ là
		// không hiện ở khung đang mở. Làm tươi Lịch sử để phiên đó nổi lên - không thì kết quả
		// nằm im trong DB và người dùng không có cách nào biết là đã có.
		announceSessions();
		// Một việc nền vừa báo xong = hàng đợi vừa đổi. Hỏi lại ngay thay vì đợi hết nhịp 6 giây,
		// để dải trạng thái không còn khoe một việc vừa kết thúc.
		try {
			if (window.NaotaBackground) window.NaotaBackground.refresh();
		} catch (err) {}
		return;
	}
	if (
		msgData.type === 'steer_ack' ||
		msgData.type === 'steer_read' ||
		msgData.type === 'steer_turn' ||
		msgData.type === 'steer_dropped'
	) {
		// a message sent while Naota works was received, read by the running turn, or is now its own turn.
		// steer_dropped: Stop ended the turn it waited for, so it will not run by itself (server _start_steer_turn).
		try {
			addonStatus(msgData);
		} catch (err) {}
		// The running turn took the message in, so its answer now covers it: move that answer below it.
		if (msgData.type === 'steer_read' && isViewed && turn2) {
			try {
				placeTurnLast(turn2);
			} catch (err) {}
		}
		return;
	}
	if (msgData.type === 'session_read') {
		// a chat was read (this tab or another): its red unread dot goes away in every history list.
		try {
			window.dispatchEvent(new CustomEvent('naota:session-read', { detail: msgData }));
		} catch (err) {}
		return;
	}
	if (msgData.type === 'agent_read') {
		// a partner chat was read or muted (this tab or another): the Partners list reads its counts again.
		try {
			window.dispatchEvent(new CustomEvent('naota:agent-read', { detail: msgData }));
		} catch (err) {}
		return;
	}
	if (msgData.type === 'conversations_changed') {
		// Live inbox (server/inbox_live.py): these customer chats changed. The Conversations page reloads its list and the
		// open chat on this instead of every 5 seconds; other pages ignore it.
		try {
			window.dispatchEvent(new CustomEvent('naota:conversations-changed', { detail: msgData }));
		} catch (err) {}
		return;
	}
	if (
		msgData.type === 'team_message' ||
		msgData.type === 'team_state' ||
		msgData.type === 'team_replies' ||
		msgData.type === 'team_typing' ||
		msgData.type === 'team_read'
	) {
		// Nhóm chat team (T1): tin mới của thành viên, hàng đợi đổi. Trang Nhóm (teams.js) nghe sự kiện này để vẽ lại;
		// trang khác bỏ qua. Không đụng khung chat chính.
		try {
			window.dispatchEvent(new CustomEvent('naota:team-event', { detail: msgData }));
		} catch (err) {}
		return;
	}
	if (msgData.type === 'resonance_agents') {
		// T0 nhóm chat team: trợ lý vừa được bật, tắt Cộng hưởng (tab này hay tab khác). Trang Cộng sự, bảng bên phải và trang Cài đặt tự tải lại trạng thái thật.
		try {
			window.dispatchEvent(new CustomEvent('naota:resonance-agents-changed'));
		} catch (err) {}
		return;
	}
	if (msgData.type === 'brain_follow') {
		// the turn ran on the brain this chat belongs to, not the one picked on screen. Say so in the chat.
		if (isViewed) drawBrainLabel(msgData.brain_name || '', msgData.brain_ui || '');
		return;
	}
	if (msgData.type === 'inbox') {
		// Việc nền vừa để lại một mẩu thư → chấm đỏ trên chuông nhảy NGAY, không đợi tải lại
		// trang. Nếu thư thuộc đúng hội thoại đang mở thì coi như đã đọc luôn: người dùng đang
		// nhìn thẳng vào nội dung, bắt họ bấm thêm một lần nữa trong hòm là đếm hai lần.
		try {
			if (window.NaotaInbox) {
				if (sessionId && sessionId === activeSid) window.NaotaInbox.docPhien(sessionId);
				else window.NaotaInbox.refresh();
			}
		} catch (err) {}
		// `cleared`: a notice turned read (approval answered), not new work.
		if (!msgData.cleared) {
			try {
				if (window.NaotaStar) window.NaotaStar.moment('work');
			} catch (err) {}
		}
		return;
	}
	if (msgData.type === 'status') {
		if (turn2) turn2.running = true;
		markSessionRunning(sessionId, true);
		if (isViewed) {
			applyActions(turn.turnStart());
			showActivity(escapeHtml(msgData.content || ''));
			syncBusyUi();
		}
	} else if (msgData.type === 'tool_call') {
		if (turn2 && window.NaotaSteps) turn2.buoc = window.NaotaSteps.nhan(turn2.buoc, msgData);
		announceTurn(sessionId);
		if (isViewed) {
			applyActions(turn.toolCall(msgData.tool || ''));
			drawSteps(turn2, true);
			// chip = dong dang chay + dong ho, luon nam duoi khoi. Ghi cung nhan RO VIEC nhu khoi
			// ("Chay lenh: git status") thay cho "Dang goi: Bash".
			const stepLabel = window.NaotaSteps ? window.NaotaSteps.nhanDong(msgData) : msgData.content || '';
			// The engine just updated its plan: the chip says where it is in it ("Plan 2/5: Write the tests").
			const planText =
				msgData.plan && window.NaotaSteps && window.NaotaSteps.planLine
					? window.NaotaSteps.planLine(turn2 && turn2.buoc)
					: '';
			showActivity(escapeHtml(planText || stepLabel));
		}
	} else if (msgData.type === 'thinking') {
		// A summary of the model's thinking (Antigravity over agy acp, server/agy_acp.py): one more step of the block, and
		// the chip says what the model is weighing until the answer starts streaming.
		if (turn2 && window.NaotaSteps) turn2.buoc = window.NaotaSteps.nhan(turn2.buoc, msgData);
		announceTurn(sessionId);
		if (isViewed) {
			drawSteps(turn2, true);
			if (turn2 && !turn2.bubble && window.NaotaSteps)
				showActivity(Icons.msg('brain', window.NaotaSteps.nhanDong(msgData)));
		}
	} else if (msgData.type === 'tool_result') {
		if (turn2 && window.NaotaSteps) turn2.buoc = window.NaotaSteps.nhan(turn2.buoc, msgData);
		announceTurn(sessionId);
		if (isViewed) {
			drawSteps(turn2, true);
			showActivity(Icons.msg('check', window.t('app.act_analyzing'), { cls: 'ic-ok' }));
		}
	} else if (msgData.type === 'stream') {
		if (!turn2) return;
		turn2.text += msgData.content || '';
		if (isViewed) {
			petReaction('viet'); // chữ trả lời đang chảy về: linh vật chuyển từ nghĩ sang cắm cúi viết
			if (!turn2.bubble) {
				turn2.bubble = makeStreamBubble();
				showActivity(Icons.msg('pen-line', window.t('app.act_writing')));
			}
			turn2.bubble.dataset.md = turn2.text; // copy giữa chừng vẫn ra markdown gốc, kể cả khi đang đọc theo giọng
			// V3: đang nói chuyện bằng giọng thì chữ hiện THEO LỜI ĐỌC, không hiện trước loa.
			if (followActive() && msgData.tts !== false && !turn2.imLoa)
				startFollow(turn2.bubble, turn2.text, null, false);
			else scheduleStreamPaint(turn2); // Gom mẩu, không dựng lại cả bài mỗi vài ký tự
			// Đọc NGAY đoạn trung gian (chỉ đọc phiên đang xem). OpenRouter gửi tts:false → đọc 1 lần ở cuối.
			// Voice V3: gom chữ stream thành CỤM đọc được (voice-chunker.js) thay vì đọc từng mẩu.
			// Trước đây mỗi khung stream của bộ não chính (vài từ) là một yêu cầu TTS riêng nên nghe
			// cà nhắc; làn nhanh gửi nguyên câu thì qua đây vẫn phát ngay. OpenRouter gửi tts:false
			// -> đọc 1 lần ở cuối.
			if (voice.ttsEnabled && msgData.tts !== false) {
				speakChunks(voiceChunker.push(msgData.content || '', Date.now()), turn2);
				startChunkClock();
			}
		}
	} else if (msgData.type === 'response') {
		// Lượt vấp hạn mức gói thuê bao: câu báo đã hiện ở bong bóng lỗi (kèm thẻ tự chạy lại) và
		// server không có câu trả lời nào, nên không vẽ thêm bong bóng "(không có nội dung)".
		// Cùng luật cho MỌI lỗi engine (sai key, model 404, CLI thoát 1): bong bóng đỏ đã nói rõ,
		// vẽ thêm một bong bóng xám "(không có nội dung)" ngay dưới chỉ làm người dùng tưởng lỗi kép.
		if (turn2 && (turn2.limit || (turn2.errored && !(turn2.text || '').trim())) && !(msgData.content || '').trim()) {
			if (isViewed) {
				clearActivity();
				drawSteps(turn2, false);
				applyActions(turn.turnDone());
			}
			updateUsage();
			return;
		}
		// /goal: dòng ẩn NAOTA_GOAL bóc ra TRƯỚC khối hỏi ngược, và đọc cả trong chữ đã stream khi khung
		// response không mang lại nội dung. Chỉ ghi nhận ở đây; việc QUYẾT ĐỊNH chạy tiếp để turn_done làm.
		const commandInfo = window.NaotaLenh
			? window.NaotaLenh.tachMucTieu(msgData.content || '')
			: { clean: msgData.content || '', goal: null };
		const { clean: askStripped, ask: askBlock } = window.NaotaAsk.extract(commandInfo.clean);
		try {
			if (window.NaotaLenh) {
				const goalText = commandInfo.goal || window.NaotaLenh.tachMucTieu((turn2 && turn2.text) || '').goal;
				window.NaotaLenh.ghiNhan(sessionId, goalText, !!askBlock);
			}
		} catch (err) {}
		cancelStreamPaint(turn2); // lượt chốt vẽ bản cuối ngay dưới, nhịp vẽ đang hẹn không được đè lên nó
		// `replace` = the server's corrected answer of this turn (an assistant's marker lines stripped). Empty
		// means nothing is left to show (an emoji with no words): the bubble and its kept copy go, never the raw text.
		if (msgData.replace && turn2 && !(msgData.content || '').trim()) {
			if (turn2.rec) {
				const convoIndex = chatLog.indexOf(turn2.rec);
				if (convoIndex >= 0) {
					chatLog.splice(convoIndex, 1);
					saveSession();
				}
				turn2.rec = null;
			}
			turn2.text = '';
			if (isViewed) {
				clearActivity();
				drawSteps(turn2, false);
				if (turn2.bubble && turn2.bubble.parentNode) turn2.bubble.parentNode.removeChild(turn2.bubble);
			}
			turn2.bubble = null;
			updateUsage();
			return;
		}
		const answerText = askStripped || (turn2 && turn2.text) || '';
		const displayText = answerText || window.t('app.no_content');
		if (turn2) turn2.text = displayText;
		if (isViewed) {
			clearActivity();
			drawSteps(turn2, false); // het luot: khoi tien trinh gap thanh mot dong "Da chay N buoc"
			let msgNode = turn2 && turn2.bubble;
			if (!msgNode) msgNode = addAssistantMessage(displayText);
			if (turn2 && turn2.bubble) msgNode.dataset.md = displayText; // copy ra markdown gốc dù đọc theo giọng hay không
			if (followActive() && turn2 && answerText && !turn2.imLoa) {
				startFollow(msgNode, displayText, askBlock, false); // V3: chữ theo lời tới khi đọc xong, rồi vẽ đủ + chip
			} else {
				if (turn2 && turn2.bubble)
					msgNode.querySelector('.bubble').innerHTML = markdownToHtml(
						displayText,
						undefined,
						msgNode.dataset.anhV,
					);
				if (askBlock) window.NaotaAsk.render(msgNode, askBlock, true); // chip chỉ mọc khi lượt xong
			}
			drawContextLine(msgNode, msgData); // lượt này đi đường nào, tốn bao nhiêu
			// V3: bộ não giọng vừa giao một việc chạy NỀN (tách nói khỏi làm). Ghi rõ dưới câu xác
			// nhận để người dùng biết việc đã nhận; kết quả về sau bằng khung push (tự đọc khi loa rảnh).
			// vẽ bằng chat-viec.js (dòng gọn có icon) và GHI kèm khối NAOTA_VIEC vào bản lưu
			// cục bộ, để F5 vẫn còn dòng này. Server cũng lưu khối đó trong kho phiên.
			let persistText = answerText;
			if (msgData.background) {
				const voiceJob = { kind: 'voice', status: 'giao', title: String(msgData.background).slice(0, 160) };
				if (window.NaotaViec) window.NaotaViec.ve(msgNode, voiceJob);
				persistText = answerText + '\n\n<!-- NAOTA_VIEC: ' + JSON.stringify(voiceJob) + ' -->';
			}
			if (answerText.trim()) {
				// The corrected answer (`replace`) updates this turn's kept copy instead of keeping the answer twice.
				if (turn2 && turn2.rec && msgData.replace) {
					turn2.rec.text = persistText;
					turn2.rec.ask = askBlock || null;
					saveSession();
				} else {
					logTurn('naota', persistText, null, askBlock, turn2 && turn2.buoc);
					if (turn2) turn2.rec = chatLog[chatLog.length - 1];
				}
			}
			// T2: bong bóng vừa chốt chờ gói turn_saved mang mã tin; có mã mới hiện nút thả cảm xúc.
			try {
				if (window.NaotaChatReactions)
					window.NaotaChatReactions.expect(
						sessionId,
						msgNode,
						answerText.trim() ? (turn2 && turn2.rec) || chatLog[chatLog.length - 1] : null,
					);
			} catch (err) {}
			// Có câu trả lời thật thì linh vật vui một nhịp. Đang đọc thành tiếng thì nó tự đợi đọc
			// xong mới nhảy (pet.js giữ cờ choXong), nên gọi ngay ở đây là đủ.
			if (answerText.trim()) petReaction('xong');
			// Naota vừa làm một việc nhiều bước cho người dùng: một khoảnh khắc vui để mời tặng sao GitHub
			// (star-nudge.js tự đợi người dùng rảnh tay, server quyết định có mời không).
			try {
				if (answerText.trim() && turn2 && ((turn2.buoc && turn2.buoc.so) || 0) >= 3 && window.NaotaStar)
					window.NaotaStar.moment('work');
			} catch (err) {}
			// Mỗi lượt xong, Claude Code / Codex vừa báo hạn mức gói mới: vòng tròn cạnh chip Effort đọc lại (plan-limit.js).
			try {
				if (window.NaotaPlanLimit) window.NaotaPlanLimit.refresh();
			} catch (err) {}
			// data.tts === false: khung "response" này KHÔNG được đọc (vd bản sửa lại sau khi bóc
			// NAOTA_LESSON của phiên trợ lý) - giống hệt cách nhánh "stream" đã tôn trọng data.tts.
			if (voice.ttsEnabled && turn2 && msgData.tts !== false) {
				speakChunks(voiceChunker.flush(), turn2); // đẩy nốt phần đuôi chưa khép câu
				// Đánh dấu ĐÃ ĐỌC ngay sau khi gọi, không chỉ đọc điều kiện: thiếu dòng này thì một
				// khung "response" thứ hai của CÙNG lượt (vd bản sửa lại) sẽ gọi speak() lần nữa,
				// cắt ngang rồi phát lại từ đầu.
				if (!turn2.spoke && answerText) {
					voice.speak(answerText);
					turn2.spoke = true;
				} // engine gửi tts:false: đọc 1 lần ở cuối
			} else voiceChunker.reset();
			autoLearnIfDue();
		}
		updateUsage(); // cập nhật panel Mức dùng sau mỗi lượt
	} else if (msgData.type === 'error') {
		if (turn2 && msgData.limit) turn2.limit = msgData.limit;
		if (turn2) turn2.errored = true; // khung response rỗng theo sau không vẽ thêm "(không có nội dung)"
		try {
			if (window.NaotaLenh) window.NaotaLenh.baoLoi(sessionId);
		} catch (err) {} // /goal không chạy tiếp qua một vòng lỗi
		if (isViewed) {
			clearActivity();
			drawSteps(turn2, false);
			const errorEl = addErrorMessage(msgData.content);
			applyActions(turn.turnDone()); // lỗi cũng là hết lượt; turn_done theo sau chỉ lặp lại
			if (msgData.limit) {
				// Hết lượt gói thuê bao: câu báo là tin cuối của lượt (server không trả gì thêm), ghi
				// vào convo để F5 còn thấy, rồi gắn thẻ "tự chạy lại" dưới nó (limit-resume.js).
				logTurn('naota', msgData.content || '', null, null);
				try {
					if (window.NaotaResume) window.NaotaResume.attach(errorEl, sessionId, msgData.limit);
				} catch (err) {}
			}
		}
	} else if (msgData.type === 'resume') {
		// Trạng thái lịch tự chạy lại (hẹn / tắt / đang chạy / huỷ) - thẻ tự vẽ lại.
		// "partial" = hết lượt giữa câu trả lời; thẻ "Chạy lại ngay" gắn dưới chính câu trả lời dở đó.
		try {
			if (window.NaotaResume && msgData.reason === 'partial' && isViewed) {
				const naotaBubbles = chatArea.querySelectorAll('.msg-naota');
				const lastBubble = (turn2 && turn2.bubble) || naotaBubbles[naotaBubbles.length - 1];
				if (lastBubble) window.NaotaResume.attach(lastBubble, sessionId, { engine: msgData.engine || '' });
			}
		} catch (err) {}
		try {
			if (window.NaotaResume) window.NaotaResume.onFrame(msgData);
		} catch (err) {}
	} else if (msgData.type === 'reroute') {
		// đường đang chạy hết lượt TRƯỚC khi viết chữ hay gọi công cụ nào, server chạy lại đúng lượt
		// này bằng đường kế tiếp. Bỏ những gì lần chạy đầu đã vẽ (câu "hết lượt" lỡ stream ra), để lại một dòng
		// nói vì sao đổi đường, rồi chờ câu trả lời của đường mới như một lượt thường.
		if (turn2) {
			turn2.text = '';
			turn2.limit = null;
			turn2.errored = false;
			turn2.spoke = false;
		}
		if (isViewed) {
			cancelStreamPaint(turn2);
			if (turn2 && turn2.bubble) {
				try {
					turn2.bubble.remove();
				} catch (err) {}
				turn2.bubble = null;
			}
			voiceChunker.reset();
			noteRouteSwitch(msgData.content || '');
			showActivity(escapeHtml(msgData.content || ''));
		}
	} else if (msgData.type === 'wf_event') {
		// Tiến độ từng bước của một lần chạy quy trình (trang Cộng sự vẽ ở cột phải). Khung chat
		// không vẽ gì: chip trạng thái đã đi bằng khung status riêng.
		try {
			if (window.NaotaWorkspace) window.NaotaWorkspace.onWfEvent(msgData);
		} catch (err) {}
	} else if (msgData.type === 'user_text') {
		if (msgData.voice_turn_id && (!turn2 || String(turn2.id) !== String(msgData.voice_turn_id))) return;
		// Lượt nói: server đã DIỄN GIẢI câu máy nghe (lớp sửa theo ngữ cảnh, hoặc bộ não giọng
		// viết lại dòng NAOTA_NGHE). Bong bóng người dùng đang hiện chữ thô của máy nghe, nên thay
		// bằng câu đã diễn giải và ghi chữ thô nhỏ bên dưới để đối chiếu. Ví dụ: nói
		// "Naota" mà bong bóng vẫn "Nauta" thì không biết Naota đã hiểu đúng chưa.
		// CỬA TẠP ÂM: bộ não giọng xét ra cả lượt chỉ là tiếng TV hay người khác trong phòng,
		// không có câu nào nói với Naota. Gỡ HẲN bong bóng (ẩn luôn để mắt
		// chỉ còn nội dung đang bàn), server đã xoá tin khỏi kho phiên nên F5 cũng không thấy lại.
		// Chỉ để lại một dòng ghi chú tự tắt: im hoàn toàn thì lúc cửa xét NHẦM, người dùng nói mà
		// không có gì xảy ra, trông y hệt mic hỏng và không có đầu mối nào để đi tắt bớt lọc.
		if (msgData.bo_qua) {
			if (isViewed && dropLastUserMsg(msgData.raw || ''))
				flashNote(window.t('app.tap_am_bo_qua'));
		} else if (isViewed) updateUserMsg(msgData.text || '', msgData.raw || '');
	} else if (msgData.type === 'system') {
		if (isViewed) addAssistantMessage(msgData.content);
	} else if (msgData.type === 'turn_done') {
		// Lượt của phiên này kết thúc (xong / lỗi / bị dừng): bỏ cờ chạy, dọn buffer, refresh Lịch sử.
		// turn_done của lượt ĐÃ DỪNG mà về sau khi lượt mới đã gửi (câu nói chen ngang, lưới thời
		// gian nổ trước) thì chỉ là tiếng vọng: bỏ qua, không xoá trạng thái lượt mới đang chạy.
		const stoppedTurnId = stoppedTurns[sessionId];
		if (stoppedTurnId != null) {
			delete stoppedTurns[sessionId];
			if (turn2 && turn2.id && turn2.id !== stoppedTurnId) return;
		}
		try {
			if (window.NaotaResume) window.NaotaResume.turnDone(sessionId);
		} catch (err) {}
		// Trang Cộng sự phải biết lượt đã đóng: tiến độ quy trình còn kẹt ở "đang chạy" thì icon
		// quay mãi ở cột trái, kể cả khi lượt chết theo đường không kịp phát sự kiện nào.
		try {
			if (window.NaotaWorkspace) window.NaotaWorkspace.onTurnDone(sessionId);
		} catch (err) {}
		if (turn2) turn2.running = false;
		markSessionRunning(sessionId, false);
		// Chip "Đang soạn câu trả lời..." phải TẮT ở đây chứ không chỉ ở nhánh `response`: lượt
		// của phiên quy trình (trang Cộng sự) kết thúc bằng `stream` + `turn_done`, không có
		// `response` nào, nên trước đây chip đứng lại đếm giờ mãi dù kết quả đã in xong. Gọi thêm
		// một lần ở đây vô hại với lượt thường - hideActivity() là thao tác không cộng dồn.
		if (isViewed) {
			clearActivity();
			drawSteps(turn2, false);
			syncBusyUi();
			applyActions(turn.turnDone());
			voiceChunker.reset();
		}
		// T2: bong bóng hay mã tin còn chờ ghép của lượt này chỉ sống thêm một quãng ngắn (xem chat-reactions.js).
		try {
			if (window.NaotaChatReactions) window.NaotaChatReactions.turnDone(sessionId);
		} catch (err) {}
		// Lượt vừa xong có thể đã tạo hay cài skill, agent, workflow: menu "/" lần tới nạp lại, không dùng bản cũ.
		try {
			if (window.NaotaSlash && window.NaotaSlash.boCache) window.NaotaSlash.boCache();
		} catch (err) {}
		if (sessionId) delete turns[sessionId];
		if (isViewed && queuedFiller) flushFiller(); // câu người dùng chen ngang: lượt cũ dừng hẳn rồi thì gửi
		if (isViewed) sendQueuedFiller(); // câu nói lúc đang trả lời (cuộc gọi): gửi nếu loa đã im
		// a finished turn may have changed what the console pages show (a skill, a connection, a setting):
		// forget the copies they would otherwise draw first (fetch-gop.js).
		try {
			if (window.NaotaFetchGop && window.NaotaFetchGop.forget) window.NaotaFetchGop.forget();
		} catch (err) {}
		announceSessions();
		// Lượt vừa xong có thể đã giao việc nền. Đây là ĐÚNG khoảnh khắc người dùng đọc câu trả
		// lời "em đã giao 3 việc" và tự hỏi nó có chạy thật không - dải phải trả lời được ngay.
		try {
			if (window.NaotaBackground) window.NaotaBackground.refresh();
		} catch (err) {}
		// /goal: lượt vừa đóng, đây là lúc duy nhất quyết định có tự gửi vòng tiếp không. Gọi cho cả chat
		// chạy nền: mục tiêu của chat đó ghi nhận vòng đã xong, mở lại chat là nó đi tiếp.
		try {
			if (window.NaotaLenh) window.NaotaLenh.hetLuot(sessionId);
		} catch (err) {}
		// The likely next message in the empty box (chat-suggest.js). Not during a voice call: nobody types there.
		try {
			if (
				isViewed &&
				suggestCtl &&
				!handsFreeActive() &&
				chatLog.length &&
				chatLog[chatLog.length - 1].role === 'naota'
			) {
				const wantedSid = sessionId;
				suggestCtl
					.request(
						chatLog
							.slice(-6)
							.map((msg) => ({ role: msg.role === 'user' ? 'user' : 'assistant', text: msg.text })),
					)
					.then(() => {
						if (activeSid !== wantedSid) hideSuggest();
					});
			}
		} catch (err) {}
	}
}

// ============================================
// Messages
// ============================================
// Lượt Enter đang ĐỢI file tải lên xong. Chỉ giữ một lượt: bấm Enter hai lần trong lúc chờ
// không được thành hai tin.
let uploadWait = null;
// A working-folder pin held on the empty chat: the first turn is sent once its /pin request settles.
let pinPending = null;
let sendGeneration = 0; // callbacks queued in an old voice/chat context may not send in a new one

// ---- Tin đang đợi lượt cũ dừng HẲN rồi mới gửi ----
// Server từ chối tin mới khi phiên còn job đang chạy ("Phiên này đang trả lời - đợi lượt hiện
// tại xong đã"), mà lệnh Dừng chỉ HUỶ job chứ không kết thúc nó tức thì: engine CLI có thể mất
// cả giây mới thật sự dừng. Gửi ngay sau stopCurrent() là rơi đúng vào lời từ chối đó, và câu
// người dùng vừa nói biến mất không dấu vết. Nên đợi `turn_done` rồi gửi, kèm lưới thời gian
// phòng khi lượt cũ chết mà không kịp báo.
//
// Lưới ấy từng là 1,5 giây và đó là một trong hai "trục trặc nhỏ lúc chèn câu" đã
// gặp: engine CLI bị giết có khi mất hơn thế mới thật sự dừng, lưới nổ trước
// `turn_done` là tin gửi đi đúng lúc server còn job và bị trả về lời từ chối; hoặc gửi được
// rồi `turn_done` của lượt CŨ mới về và xoá sạch trạng thái lượt MỚI (chữ stream không hiện,
// loa câm). Nay lưới rộng 5 giây, `turn_done` vẫn là tín hiệu chính, và lượt cũ được đánh dấu
// (xem _luotDaDung) để turn_done muộn của nó không đụng vào lượt mới.
let queuedFiller = null,
	fillerTimer = null;
let queuedFillerOpts = null;
function queueFiller(body2, options) {
	queuedFillerOpts = options;
	queuedFiller = String(body2 || '');
	clearTimeout(fillerTimer);
	fillerTimer = setTimeout(flushFiller, 5000);
	// Trong lúc chờ, câu vừa nói vẫn phải Ở LẠI trên màn hình (bong bóng nháp), không thì
	// người dùng thấy chữ biến mất vài giây rồi mới hiện lại và tưởng đã mất.
	try {
		nhapGiong(queuedFiller);
	} catch (err) {}
}
function flushFiller() {
	clearTimeout(fillerTimer);
	fillerTimer = null;
	const turn2 = queuedFiller;
	queuedFiller = null;
	// Lưới nổ mà turn_done chưa về: coi như lượt cũ không còn báo gì nữa, thôi chờ nó.
	try {
		if (activeSid) delete stoppedTurns[activeSid];
	} catch (err) {}
	const options = queuedFillerOpts;
	queuedFillerOpts = null;
	if (turn2) sendMessage(turn2, options); // stopCurrent() đã hạ cờ running nên lần này không quay lại đây
}
// ---- Câu nói lúc Naota đang trả lời, trong cuộc gọi ----
// Không dừng lượt đang chạy: câu xếp hàng (nói nhiều câu thì ghép lại), hiện thành bong bóng nháp,
// và chỉ gửi khi lượt cũ đã xong VÀ loa đã đọc xong, vì hàm gửi tin cắt tiếng đang đọc.
// Gọi từ turn_done và từ lúc loa đọc xong; điều kiện nào chưa đủ thì lần gọi sau gửi.
let fillerQueue = [],
	fillerOpts = null;
function queueTurnFiller(body2, options) {
	const turn2 = String(body2 || '').trim();
	if (turn2) fillerQueue.push(turn2);
	if (options) fillerOpts = options;
	try {
		nhapGiong(fillerQueue.join(' '));
	} catch (err) {}
}
function sendQueuedFiller() {
	if (!fillerQueue.length || !handsFree) return;
	const sessionId = activeSid;
	if (sessionId && turns[sessionId] && turns[sessionId].running) return;
	if (voice.isSpeaking() || voice.isPaused() || (voice.speechQueue && voice.speechQueue.length))
		return;
	const turn2 = fillerQueue.join(' '),
		options = fillerOpts;
	fillerQueue = [];
	fillerOpts = null;
	sendMessage(turn2, options || undefined);
}
// Lượt bị bấm Dừng (hay bị câu nói chen ngang dừng) mà chưa nhận turn_done: sid -> id lượt.
// turn_done về sau khi lượt MỚI đã chạy thì thuộc về lượt cũ, không được xoá trạng thái lượt mới.
let stoppedTurns = {},
	turnCounter = 0;

// Báo mất mạng NGAY TRONG KHUNG CHAT. Orb đã có chữ "ĐANG KẾT NỐI LẠI", nhưng orb nằm
// trong .hud-body và khối đó bị ẩn hẳn khi đang ở trang Trò chuyện, nên ở đúng chỗ người
// dùng đang gõ thì không có dấu hiệu nào. Khung chat thì trang nào cũng thấy.
//
// Chờ 2,5 giây mới báo: iOS đóng socket mỗi lần trang bị ẩn rồi nối lại sau một nhịp, báo
// ngay là nhấp nháy suốt ngày vì một chuyện tự khỏi.
let offlineTimer = null,
	reportingDrop = false;
function showOffline(isOffline) {
	if (isOffline) {
		if (offlineTimer || reportingDrop) return;
		offlineTimer = setTimeout(() => {
			offlineTimer = null;
			if (!ws || ws.readyState !== WebSocket.OPEN) {
				reportingDrop = true;
				showActivity(Icons.warn(window.t('app.ws_mat_ket_noi')));
			}
		}, 2500);
		return;
	}
	clearTimeout(offlineTimer);
	offlineTimer = null;
	// Chỉ dọn dòng CỦA MÌNH: lượt đang chạy cũng dùng activity, xoá bừa là mất dấu "đang nghĩ".
	if (reportingDrop) {
		reportingDrop = false;
		clearActivity();
	}
}

// ---- Tin gửi lúc WebSocket đang đứt ----
// Chỗ này TRƯỚC ĐÂY là một `return` trần, và đó là một lỗi mất chữ im lặng: đứt socket thì
// câu vừa nói biến mất không dấu vết. Trên iPhone nó xảy ra thường xuyên, vì Safari đóng
// WebSocket mỗi lần trang bị ẩn hay bị đóng băng nền (xem chú thích ở connect()), và người
// dùng chỉ đổi khung chat là dính. Tệ hơn nữa: trạng thái "ĐANG KẾT NỐI LẠI" nằm trên orb,
// mà orb bị ẩn hẳn khi đang ở trang Trò chuyện (body.on-chat .hud-body{visibility:hidden}) -
// nên không có một dấu hiệu nào cho biết vì sao câu nói bốc hơi. Đúng lỗi đã gặp.
//
// Nay: giữ câu lại, báo NGAY trong khung chat (chỗ này thì trang nào cũng thấy), gửi khi nối
// lại được. Quá lâu thì TRẢ CHỮ VỀ ô nhập - thà bắt người dùng bấm gửi lại còn hơn để họ
// tưởng đã gửi rồi ngồi đợi một câu trả lời không bao giờ tới.
const RECONNECT_WAIT_MS = 25000;
let offlineQueue = [],
	offlineQueueTimer = null;
function holdWhileOffline(text2) {
	const turn2 = String(text2 || '').trim();
	if (!turn2) return;
	if (offlineQueue.length >= 5) offlineQueue.shift(); // trần: đứt mạng lâu thì giữ 5 câu gần nhất
	offlineQueue.push(turn2);
	chatInput.value = '';
	chatInput.style.height = 'auto';
	clearTimeout(offlineTimer);
	offlineTimer = null;
	reportingDrop = true;
	showActivity(Icons.warn(window.t('app.ws_giu_tin')));
	clearTimeout(offlineQueueTimer);
	offlineQueueTimer = setTimeout(returnOffline, RECONNECT_WAIT_MS);
}
// Nối lại được: gửi lần lượt. Gọi từ nhánh `hello` chứ không từ onopen - hello mới là lúc
// server đã dựng xong phiên và sẵn sàng nhận tin.
function flushOffline() {
	clearTimeout(offlineQueueTimer);
	offlineQueueTimer = null;
	const list = offlineQueue;
	offlineQueue = [];
	if (!list.length) return;
	clearActivity();
	const generation = sendGeneration;
	list.forEach((turn2, idx) =>
		setTimeout(() => {
			if (generation === sendGeneration) sendMessage(turn2);
		}, idx * 150),
	);
}
// Chờ mãi không nối lại: trả chữ về ô nhập, nói thẳng là chưa gửi được.
function returnOffline() {
	clearTimeout(offlineQueueTimer);
	offlineQueueTimer = null;
	const list = offlineQueue;
	offlineQueue = [];
	if (!list.length) return;
	const remaining = chatInput.value.trim();
	chatInput.value = list.concat(remaining ? [remaining] : []).join('\n');
	chatInput.style.height = 'auto';
	chatInput.style.height = Math.min(chatInput.scrollHeight, 200) + 'px';
	showActivity(Icons.warn(window.t('app.ws_tra_tin')));
}

// ---- Messages sent but not yet confirmed by the server ----
// "On the phone I type, press Enter, it spins, I swipe to another app and when I come back the whole exchange is
// gone, not even in History. Sometimes, not always." A phone often lets the socket die in the background while the
// page still sees it as OPEN, so ws.send() threw nothing and the message went nowhere. The spinner was local, the
// server never got the message, and the resync on return redrew the chat from the server without it.
// Now every typed message carries `client_msg_id` and stays here until the server answers `chat_ack`. No ack within
// ACK_WAIT_MS means the socket is dead: drop it, and the next `hello` sends what is left again. The server stores
// the id with the message, so a resend of a message it did get is answered with an ack and never runs twice.
const ACK_TIMEOUT_MS = 15000,
	PENDING_TTL_MS = 30 * 60 * 1000;
// Sockets a message may go out on without an ack before it goes back to the input box. Without a cap, a message the
// server fails on every time (a bug, a broken disk) was resent on every reconnect, forever (users).
const RESEND_LIMIT = 3;
function persistUnacked() {
	try {
		if (unackedList.length) localStorage.setItem(PENDING_KEY, JSON.stringify(unackedList.slice(-10)));
		else localStorage.removeItem(PENDING_KEY);
	} catch (err) {}
}
function rememberUnacked(sessionId, text2, files, packet) {
	unackedList.push({ id: packet.client_msg_id, sid: sessionId, msg: text2, atts: files, payload: packet, at: Date.now(), sentAt: 0 });
	if (unackedList.length > 10) unackedList.shift();
	persistUnacked();
}
function forgetUnacked(sessId) {
	const num = unackedList.length;
	unackedList = unackedList.filter((entry) => entry.id !== sessId);
	if (unackedList.length !== num) persistUnacked();
}
function transmitUnacked(entry) {
	entry.sentAt = Date.now();
	entry.tries = (entry.tries || 0) + 1;
	persistUnacked();
	const socket = ws;
	try {
		socket.send(JSON.stringify(entry.payload));
	} catch (err) {}
	setTimeout(() => {
		if (!unackedList.some((other) => other.id === entry.id)) return;
		// Hidden page: timers are throttled and the phone may be asleep, _resumeSauNgu checks again on return.
		if (socket === ws && ws.readyState === WebSocket.OPEN && !document.hidden) discardDeadSocket();
	}, ACK_TIMEOUT_MS);
}
// A message waiting longer than ACK_WAIT_MS on the open socket: that socket is dead whatever readyState says.
function unackedLate() {
	const nowTs = Date.now();
	return unackedList.some((entry) => entry.sentAt && nowTs - entry.sentAt > ACK_TIMEOUT_MS);
}
// From `hello`: the new socket sends again whatever the old one may have lost. Too old (the owner may have moved on)
// goes back to the input box instead of running on its own.
function resendPending() {
	if (!unackedList.length || !(ws && ws.readyState === WebSocket.OPEN)) return; // held: the next hello sends them
	const nowTs = Date.now();
	const expired = unackedList.filter((entry) => nowTs - entry.at > PENDING_TTL_MS);
	if (expired.length) {
		unackedList = unackedList.filter((entry) => nowTs - entry.at <= PENDING_TTL_MS);
		persistUnacked();
		const ownMsgs = expired.filter((entry) => entry.sid === activeSid).map((entry) => entry.msg);
		if (ownMsgs.length && !chatInput.value.trim()) {
			chatInput.value = ownMsgs.join('\n');
			flashNote(window.t('app.ws_tra_tin'));
		}
	}
	const givenUp = unackedList.filter((entry) => entry.tries >= RESEND_LIMIT);
	if (givenUp.length) {
		unackedList = unackedList.filter((entry) => !(entry.tries >= RESEND_LIMIT));
		persistUnacked();
		const ownMsgs = givenUp.filter((entry) => entry.sid === activeSid).map((entry) => entry.msg);
		if (ownMsgs.length && !chatInput.value.trim()) chatInput.value = ownMsgs.join('\n');
		if (ownMsgs.length) flashNote(window.t('app.ws_tin_loi'));
	}
	unackedList.forEach((entry) => {
		if (!(turns[entry.sid] && turns[entry.sid].running)) {
			turns[entry.sid] = {
				text: '',
				bubble: null,
				spoke: false,
				running: true,
				id: Number(entry.payload.voice_turn_id) || ++turnCounter,
			};
		}
		markSessionRunning(entry.sid, true);
		transmitUnacked(entry);
	});
}
function handleChatAck(obj) {
	forgetUnacked(obj.client_msg_id);
	if (!obj.dup || obj.running) return;
	// The server already had this message and its turn ended while the socket was down: close the turn here and load
	// the stored answer.
	const sessionId = obj.session_id;
	if (!sessionId || !(turns[sessionId] && turns[sessionId].running)) return;
	onServerMessage({ type: 'turn_done', session_id: sessionId });
	if (sessionId === activeSid) loadSession(sessionId);
}
// Messages still waiting for this chat, drawn under what the server returned, so a resync while one is in flight
// does not wipe it off the screen. `ds`: the stored messages just drawn.
function paintUnacked(sessId, list) {
	const latest = (list || [])
		.slice(-6)
		.filter((msg) => msg.role === 'user')
		.map((msg) => normalizeNumberText(chuNguoiGo(msg.content || '')));
	unackedList.forEach((entry) => {
		if (entry.sid !== sessId || latest.includes(normalizeNumberText(entry.msg))) return;
		appendUserMessage(entry.msg, entry.atts || [], entry.at);
		chatLog.push({ role: 'user', text: entry.msg, atts: entry.atts || [], ts: entry.at });
	});
}

// Phiên cộng sự (agent:/workflow:) -> phiên Trò chuyện đã GỌI nó bằng lệnh "/". Sống trong
// bộ nhớ trang: tải lại trang là quên, và như vậy là đúng - lúc đó người dùng không còn đang
// theo dõi cuộc gọi ấy nữa.
const agentOriginals = {};
// Đang nạp lại danh sách lệnh "/" trước khi gửi một tin (xem sendMessage).
let commandLoadWait = null;
// The partners page's code (workspace.js, a lazy file) is on its way for a "/agent" or "/workflow" command.
let partnerScriptLoad = null;

// `opts.wfRun`: tin này đến từ nút CHẠY của trang Cộng sự. Server dùng cờ đó để không
// đoán lại ý người dùng (xem workflow_chat.quyet_dinh_luot): bấm đúng nút Chạy thì chạy,
// dù câu trong ô nhập có nghe như đang nói về chính quy trình.
function sendMessage(body2, options) {
	if (window.NaotaWorkspace && !window.NaotaWorkspace.canSend()) return;
	try {
		hideSuggest();
	} catch (err) {} // a suggestion belongs to the reply it followed
	let text2 = (body2 || chatInput.value).trim();
	// Lệnh / : session-command chạy tại chỗ; skill-command bung thành lời gọi skill.
	// `opts.prefix` = tin do lệnh /plan, /goal (hoặc vòng tự động của /goal) gửi: khối chỉ dẫn đã
	// dựng sẵn, và nội dung `msg` là câu người dùng nên KHÔNG được route lại (câu có thể tình cờ
	// bắt đầu bằng "/").
	const slashInfo =
		options && options.prefix
			? { type: 'prefix', prefix: options.prefix, message: text2 }
			: window.NaotaSlash && text2
				? window.NaotaSlash.route(text2)
				: { type: 'passthrough' };
	// Tin có "/ten" giữa câu mà danh sách skill/agent/workflow trang đang nhớ chưa có (vừa cài giữa cuộc trò
	// chuyện): nạp lại danh sách MỘT lần rồi định tuyến lại, thay vì lặng lẽ gửi như chat thường. Chủ repo báo
	// 19/11/2026: cài giữa chừng thì không gọi được, chỉ gõ ở đầu tin mới ăn.
	if (
		slashInfo.type === 'passthrough' &&
		!(options && (options.prefix || options._lenhMoi)) &&
		window.NaotaSlash &&
		window.NaotaSlash.lamMoi &&
		window.NaotaSlash.coLenhLa(text2)
	) {
		if (commandLoadWait) return; // Enter lần nữa trong lúc đang nạp: tin đầu sẽ đi, không gửi đôi
		const opt2 = Object.assign({}, options || {}, { _lenhMoi: true });
		const proceed = () => {
			commandLoadWait = null;
			sendMessage(text2, opt2);
		};
		commandLoadWait = Promise.resolve(window.NaotaSlash.lamMoi()).then(proceed, proceed);
		return;
	}
	if (slashInfo.type === 'system') {
		// Lệnh hệ thống (chat-lenh.js): tự xử lý tại chỗ, không gửi gì cho model. /plan và /goal thì
		// tự gọi lại sendMessage với `opts.prefix` sau khi xin khối chỉ dẫn từ máy chủ.
		chatInput.value = '';
		chatInput.style.height = 'auto';
		if (window.NaotaLenh) window.NaotaLenh.chay(slashInfo.cmd, slashInfo.arg);
		return;
	}
	if (slashInfo.type === 'agent' || slashInfo.type === 'workflow') {
		// Workspace.js is a lazy file. Not there yet: load its group first, then open the partner below.
		// A second Enter while it loads opens nothing twice.
		if (!window.NaotaWorkspace && (!window.NaotaNapCham || partnerScriptLoad)) return;
		// Khung chat NGƯỜI DÙNG đang đứng lúc gõ lệnh. Gõ "/quy-trinh" là trang nhảy hẳn sang
		// Cộng sự, việc chạy ở đó, và khung Trò chuyện vừa rời đi không bao giờ biết kết quả ra
		// sao - đúng chỗ người dùng thấy vô lý. Nhớ lại nguồn rồi gửi kèm mỗi tin, để server đẩy
		// kết quả NGƯỢC về đây kèm link mở lại cuộc hội thoại đã làm việc đó.
		const startSid = activeSid;
		const goPartner = () =>
			window.NaotaWorkspace ? window.NaotaWorkspace.openCommand(slashInfo.type, slashInfo.slug) : false;
		const onLoaded = () => {
			partnerScriptLoad = null;
			return goPartner();
		};
		const openPromise = window.NaotaWorkspace
			? goPartner()
			: (partnerScriptLoad = window.NaotaNapCham.cho('congviec').then(onLoaded, onLoaded));
		Promise.resolve(openPromise).then(function (didOpen) {
			if (!didOpen) return;
			if (startSid && activeSid && activeSid !== startSid) agentOriginals[activeSid] = startSid;
			chatInput.value = slashInfo.message || '';
			if (slashInfo.message) sendMessage(slashInfo.message);
			else chatInput.focus();
		});
		return;
	}
	if (slashInfo.type === 'session') {
		chatInput.value = '';
		chatInput.style.height = 'auto';
		if (slashInfo.cmd === 'stop') {
			try {
				stopTurn();
			} catch (err) {}
		} else {
			try {
				startNewChat();
			} catch (err) {}
		} // new | reset -> hội thoại mới trên web
		return;
	}
	if (!ws || ws.readyState !== WebSocket.OPEN) {
		if (options && options.adaptive) {
			chatInput.value = text2;
			flashNote(window.t('app.ws_mat_ket_noi'));
			return;
		}
		holdWhileOffline(text2);
		return;
	}
	// File còn ĐANG TẢI LÊN thì đợi nó xong rồi gửi, KHÔNG gửi thiếu. Trước đây dòng lọc
	// `a.path` bên dưới lặng lẽ bỏ file chưa tải xong: dán ảnh hay một đoạn văn dài rồi gõ câu
	// hỏi và Enter ngay là tin bay đi tay không, bong bóng không có ảnh, Naota cũng không nhận
	// được file - đúng lỗi đã gặp. Chip trên thanh đính kèm vẫn hiện "đang
	// tải..." nên người dùng thấy vì sao tin chưa đi.
	const stillUploading = queuedFiles.filter((item) => item.uploading);
	if (stillUploading.length) {
		if (!uploadWait) {
			showActivity(escapeHtml(window.t('app.att_wait_send')));
			const generation = sendGeneration;
			uploadWait = Promise.all(stillUploading.map((item) => item.xong || Promise.resolve())).then(() => {
				if (generation !== sendGeneration) return;
				uploadWait = null;
				const viewedTurn = activeSid && turns[activeSid];
				if (!(viewedTurn && viewedTurn.running)) clearActivity();
				sendMessage(body2, options);
			});
		}
		return;
	}
	// File tải lên HỎNG cũng không được lặng lẽ bỏ qua: chip đã ghi lý do, thêm một dòng nói
	// thẳng để người dùng gỡ file lỗi hoặc thử lại, rồi mới gửi.
	if (queuedFiles.some((item) => !item.uploading && !item.path)) {
		attachmentNote = window.t('app.att_failed_send');
		drawChips();
		return;
	}
	const files = queuedFiles.filter((item) => item.path);
	if (!text2 && files.length === 0) return;
	// Trích dẫn: đoạn trích đứng ở đầu tin dạng "> ...", là một phần chữ của tin. Chỉ gắn vào
	// tin thường, không gắn vào lệnh "/" và lượt tự động, rồi xoá chip để tin sau không mang theo nữa.
	if (quoteDraft && window.NaotaQuote && slashInfo.type === 'passthrough' && !(options && options.adaptive)) {
		text2 = window.NaotaQuote.ghep(quoteDraft.text, text2);
		quoteDraft = null;
		drawChips();
	}
	if (!activeSid) {
		activeSid = newSid(); // hội thoại mới → mint id để định tuyến
		// Đang mở một project ở cột Lịch sử thì hội thoại mới rơi thẳng vào project đó, khỏi phải
		// gắn tay. Gắn NGAY tại đây vì đây là chỗ duy nhất biết "id này vừa được sinh ra".
		let projectClaim = null;
		try {
			if (window.NaotaProjects) projectClaim = window.NaotaProjects.claim(activeSid) || null;
		} catch (err) {}
		// 2026-11-15: the first turn waits for that claim (below, with the pin and the repos), so the project's
		// instructions and its GitHub repos reach this very first message instead of the next one.
		// Model đã chọn khi khung chat còn trống -> ghim luôn cho phiên vừa sinh (model-picker.js).
		try {
			if (window.NaotaModelBar) window.NaotaModelBar.claimPending(activeSid);
		} catch (err) {}
		// A working folder pinned on the empty chat follows the session that was just minted.
		try {
			if (window.NaotaPinnedFolder)
				pinPending = window.NaotaPinnedFolder.claimPending(activeSid);
		} catch (err) {}
		// GitHub repos picked on the empty chat: attached AFTER the pin, never at the same time (both rewrite
		// the session's folder list), and before the turn runs so it starts inside the repos.
		try {
			if (window.NaotaGithubRepos) {
				const freshSid = activeSid;
				pinPending = (pinPending || Promise.resolve()).then(
					() => window.NaotaGithubRepos.claimPending(freshSid),
					() => window.NaotaGithubRepos.claimPending(freshSid),
				);
			}
		} catch (err) {}
		if (projectClaim && projectClaim.then) {
			const prevPinWait = pinPending || Promise.resolve();
			pinPending = Promise.all([prevPinWait.catch(() => {}), projectClaim.catch(() => {})]);
		}
	}
	const sessionId = activeSid;
	// Phiên đang trả lời thì không gửi chồng lượt. NHƯNG tin từ MIC (hay gõ trong lúc rảnh tay)
	// là người dùng CHEN NGANG: họ vừa cắt lời Naota rồi nói câu mới, nên câu mới phải thắng -
	// dừng lượt cũ rồi gửi. Nuốt lặng như trước là kẹt cứng: đạo diễn đã bật `processing` trong
	// endpoint() TRƯỚC khi gọi vào đây, mà lượt bị nuốt thì không bao giờ có turn_done để hạ nó,
	// nên orb đứng mãi ở "đang suy nghĩ" và người dùng không thấy tin mình vừa nói ở đâu cả.
	if ((turns[sessionId] && turns[sessionId].running) || (options && options.adaptive && stoppedTurns[sessionId] != null)) {
		// ("like Claude Code, type and send more while it works"): typed text goes to the
		// running turn. It reads it at its next step, or it runs right after the turn (server steer_inbox.py).
		// A /goal round is no longer stopped either. The message is a goal steer: the round reads it
		// at its next step, and the goal keeps it for every later round (chat-lenh.js gopBoSung), so the goal goes on and
		// adjusts to it instead of pausing.
		if (!(fromVoice || handsFree)) {
			const hasGoal = !!(window.NaotaLenh && window.NaotaLenh.dangCoMucTieu());
			if (sendAddon(text2, files, hasGoal) && hasGoal) {
				try {
					window.NaotaLenh.gopBoSung(sessionId, text2);
				} catch (err) {}
			}
			return;
		}
		// Đang gọi: KHÔNG dừng lượt đang chạy. Câu mới xếp hàng, gửi khi lượt cũ xong và
		// loa đọc xong. Đã gặp: nói chen một câu là "Đã dừng lượt này", mô hình bị
		// cắt liên tục nên không liền mạch; cuộc gọi chỉ được dừng khi bấm lại nút mic.
		if (handsFree) {
			queueTurnFiller(text2, options);
			return;
		}
		stopTurn();
		queueFiller(text2, options); // gửi khi lượt cũ dừng HẲN, không gửi ngay (xem chú thích ở datTinCho)
		return;
	}
	// Đang BUNG NÃO toàn màn (mobile) mà gửi tin thì thu lại: ở trạng thái đó khung chat bị
	// ẩn hẳn, không thu thì người dùng gõ xong không thấy câu trả lời hiện ở đâu cả. Bấm hộ
	// đúng cái nút để đi chung một đường (đổi aria + canh lại khung đồ thị).
	if (document.body.classList.contains('brain-max')) {
		try {
			document.getElementById('brainMaxBtn').click();
		} catch (err) {}
	}
	voice.stopSpeaking();
	voiceChunker.reset();
	endFollow(false); // bong bóng trước vẽ đủ
	voice.resetSpokenWords(); // lượt mới đếm từ đã đọc lại từ 0
	nhapGiong(''); // bong bóng nháp (chữ đang nghe) nhường chỗ cho tin thật
	// Voice V3: đang ở phiên Live mà GÕ chữ thì đẩy thẳng vào phiên Live (cùng một cuộc nói
	// chuyện, Naota đáp bằng giọng), không mở lượt chat riêng. Có file đính kèm thì đi đường thường.
	if (
		callMode === 'live' &&
		!files.length &&
		window.NaotaVoiceLive &&
		window.NaotaVoiceLive.isOn()
	) {
		chatInput.value = '';
		chatInput.style.height = 'auto';
		appendUserMessage(text2, []);
		logTurn('user', text2, []);
		window.NaotaVoiceLive.sendText(text2);
		return;
	}
	// có file thì cũng KHÔNG mở lượt chat thường. Trước đây lượt chat đọc ảnh và đọc ra
	// loa bằng giọng Edge, trong khi model Live nghe "xem ảnh này" lại giao chính ảnh đó cho
	// ask_naota: hai lượt bộ não, hai giọng chồng nhau. Nay gửi khung "ask" để server chạy MỘT lượt
	// và model Live đọc kết quả; socket chưa mở thì mới rơi về đường thường.
	if (
		callMode === 'live' &&
		files.length &&
		slashInfo.type === 'passthrough' &&
		window.NaotaVoiceLive &&
		window.NaotaVoiceLive.isOn() &&
		window.NaotaVoiceLive.ask
	) {
		const liveText = wrapContext(withFileNote(files, text2), true);
		if (
			window.NaotaVoiceLive.ask(
				liveText,
				text2,
				files.map((item) => item.name),
			)
		) {
			chatInput.value = '';
			chatInput.style.height = 'auto';
			appendUserMessage(text2, files);
			logTurn(
				'user',
				text2,
				files.map((item) => ({ name: item.name, kind: item.kind, url: item.url || '' })),
			);
			clearAttachments();
			return;
		}
	}
	window.NaotaAsk.freezeAll(); // trả lời rồi thì chip của lượt trước hết bấm được
	// an automatic /goal round (block carries NAOTA_GOAL_ROUND) is drawn as the collapsible round line.
	const goalRoundInfo =
		slashInfo.type === 'prefix' && window.NaotaLenh && window.NaotaLenh.docVong
			? window.NaotaLenh.docVong(slashInfo.prefix)
			: null;
	const userMsgEl = goalRoundInfo ? addGoalRound(goalRoundInfo, true) : appendUserMessage(text2, files);
	// /goal đang chạy: tin do vòng tự động gửi thì gắn nó vào phiên này; tin người dùng tự gõ thì gộp vào
	// mục tiêu (2026-11-16: không tạm dừng nữa), vòng sau đi ngay sau lượt của tin này.
	try {
		if (window.NaotaLenh) {
			if (slashInfo.type === 'prefix') window.NaotaLenh.daGui(sessionId, options);
			else window.NaotaLenh.chenNgang(sessionId, text2);
		}
	} catch (err) {}
	// Lưu cả `url` (đường /upload/raw của file stage): thiếu nó thì F5 xong ảnh trong tin cũ
	// không còn gì để trỏ tới, và bong bóng chỉ còn trơ cái tên file.
	logTurn(
		'user',
		text2,
		files.map((item) => ({ name: item.name, kind: item.kind, url: item.url || '' })),
	);
	if (goalRoundInfo) {
		chatLog[chatLog.length - 1].goalRound = goalRoundInfo;
		saveSession();
	}

	// Soạn message gửi Naota (kèm đường dẫn file trong Sources)
	const slashIsSkill = slashInfo.type === 'skill';
	// Tin của /plan, /goal: khối chỉ dẫn đứng ngay TRƯỚC câu người dùng, và ở SAU mọi khối ngữ cảnh
	// khác (file đính kèm, file ghim, ngữ cảnh giao diện). chuNguoiGo gỡ được từng khối theo thứ
	// tự nên bong bóng vẫn chỉ hiện đúng câu họ gõ.
	const slashIsPrefix = slashInfo.type === 'prefix';
	const bodyText = slashIsPrefix ? slashInfo.prefix + slashInfo.message : text2;
	let outgoing = slashIsSkill ? slashInfo.message : bodyText;
	if (files.length) {
		const pathLines = files.map((item) => `- ${item.path}`).join('\n');
		const source2 = (files.find((item) => item.sources) || {}).sources || '',
			attachDir = (files.find((item) => item.attachments) || {}).attachments || '';
		if (slashIsSkill) {
			// Với lệnh skill (vd /notes): đưa path như dữ liệu, để chính skill quyết định lưu.
			outgoing = `[File đính kèm (đường dẫn), Sources="${source2}", Attachments="${attachDir}":\n${pathLines}]\n\n${slashInfo.message}`;
		} else {
			outgoing = withFileNote(files, bodyText);
		}
	}
	// File đang ghim đi TRƯỚC mọi thứ: nó là ngữ cảnh nền của cả lượt, không phải dữ liệu
	// đính kèm một lần. Gửi lại mỗi lượt vì engine API dựng lại payload từ SQLite mỗi lần,
	// không giữ trạng thái "đang mở file nào" giữa các lượt.
	// Ngữ cảnh giao diện (Voice V1, spec mục 5): trang đang mở, đoạn đang bôi đen, câu Naota bị
	// ngắt lời. Đứng SAU khối file ghim và TRƯỚC câu hỏi; rỗng thì không chèn gì.
	// `voice`: đang nói chuyện bằng giọng (tin từ mic, HAY gõ chữ khi mic rảnh tay đang bật):
	// câu trả lời sẽ đọc ra loa nên model phải trả lời ngắn như người đang nói (V3).
	outgoing = wrapContext(outgoing, fromVoice || handsFree);

	chatInput.value = '';
	chatInput.style.height = 'auto';
	clearAttachments();
	turns[sessionId] = { text: '', bubble: null, spoke: false, running: true, id: ++turnCounter };
	markSessionRunning(sessionId, true);
	applyActions(turn.turnStart());
	showActivity(window.t('app.act_thinking')); // hiện NGAY trong khung chat, không đợi server báo
	syncBusyUi();
	// Server đóng dấu model đang chạy cho phiên ngay từ tin đầu -> bar hiện "ghim" tại chỗ.
	try {
		if (window.NaotaModelBar) window.NaotaModelBar.noteStamped(sessionId);
	} catch (err) {}
	// Voice V2: tin đến từ MIC mang cờ `voice` để server đưa qua làn nhanh (bộ não giọng nói)
	// khi cài đặt bật. V3: đang rảnh tay mà GÕ chữ thì cũng đi làn nhanh, vì đó vẫn là cuộc nói
	// chuyện bằng giọng (vừa nói vừa gõ bổ sung, một luồng). Mic tắt thì đi bộ não chính như cũ.
	// `origin_chat` chỉ đi kèm ĐÚNG MỘT tin: tin sinh ra từ cú gõ "/" ở khung Trò chuyện. Sau
	// đó người dùng đã đứng ở trang Cộng sự và biết kết quả nằm đâu, nên chép mọi lượt tiếp
	// theo về khung cũ là làm ngập nó bằng một cuộc trò chuyện của người khác.
	const originalAgentText = agentOriginals[sessionId] || '';
	delete agentOriginals[sessionId];
	const adaptiveOpts = supportsAdaptive && options && options.adaptive;
	const packet = {
		message: outgoing,
		voice_text: adaptiveOpts ? text2 : undefined,
		brain: currentBrainPath(),
		session_id: sessionId,
		voice: fromVoice || handsFree,
		origin_chat: originalAgentText,
		voice_input: fromVoice,
		voice_turn_id: String(turns[sessionId].id),
		wf_run: !!(options && options.wfRun),
		...(adaptiveOpts || {}),
	};
	if (adaptiveOpts) {
		adaptiveLive.set(sessionId, adaptiveOpts.utterance_id);
		adaptivePending.set(adaptiveOpts.utterance_id, {
			payload: packet,
			element: userMsgEl,
			since: performance.now(),
		});
	}
	// Held until the server confirms it (chat_ack), resent on the next socket otherwise (see _trackUnacked).
	// Adaptive voice already has its own receipt (adaptiveOutbox).
	let heldText = null;
	if (!adaptiveOpts) {
		packet.client_msg_id = newSid();
		rememberUnacked(
			sessionId,
			text2,
			files.map((item) => ({ name: item.name, kind: item.kind, url: item.url || '' })),
			packet,
		);
		heldText = unackedList[unackedList.length - 1];
	}
	const doSend = () => {
		if (!ws || ws.readyState !== WebSocket.OPEN) {
			// The socket dropped while the first turn waited for the folder pin: nothing was sent,
			// so end the turn here and give the text back instead of losing it silently.
			if (heldText) forgetUnacked(heldText.id);
			if (turns[sessionId]) turns[sessionId].running = false;
			markSessionRunning(sessionId, false);
			clearActivity();
			syncBusyUi();
			chatInput.value = text2;
			flashNote(window.t('app.ws_mat_ket_noi'));
			return;
		}
		if (heldText) {
			transmitUnacked(heldText);
			return;
		}
		try {
			ws.send(JSON.stringify(packet));
		} catch (err) {}
	};
	const waitingPin = pinPending;
	pinPending = null;
	if (waitingPin) waitingPin.then(doSend, doSend);
	else doSend();
	fromVoice = false;
}
// Khối "[File đính kèm để ĐỌC ...]" đứng trước câu người dùng gõ. Dùng chung cho lượt chat thường
// và tin có file gửi lúc đang gọi Live, để F5 dựng lại bong bóng ảnh y như nhau.
function withFileNote(files, msgBody) {
	const pathLines = files.map((item) => `- ${item.path}`).join('\n');
	const source2 = (files.find((item) => item.sources) || {}).sources || '',
		attachDir = (files.find((item) => item.attachments) || {}).attachments || '';
	const audioCtx =
		`[File đính kèm để ĐỌC (đường dẫn):\n${pathLines}\n` +
		`Mặc định: chỉ đọc file rồi trả lời, KHÔNG tự lưu đi đâu.\n` +
		`CHỈ khi user yêu cầu rõ (vd "lưu vào source", "ingest", "ghi vào second brain") thì mới: ` +
		`chuyển thành .md (ảnh thì đọc hiểu + mô tả) lưu vào Sources="${source2}" (ảnh gốc chuyển vào Attachments="${attachDir}"), kèm frontmatter source.]`;
	return msgBody
		? `${audioCtx}\n\n${msgBody}`
		: `${audioCtx}\n\nHãy đọc (các) file trên và phản hồi / tóm tắt nội dung chính.`;
}
// Ngữ cảnh giao diện (trang, đoạn bôi đen, câu bị ngắt lời) rồi file đang ghim, bọc NGOÀI tin.
// Thứ tự này chuNguoiGo gỡ ngược lại được, nên bong bóng vẫn chỉ hiện đúng câu người dùng gõ.
function wrapContext(outgoing, voice) {
	try {
		const uiContext = window.NaotaUiContext
			? window.NaotaUiContext.build({
					page: pageContext(),
					selection: selectionContext(),
					interruptedAt: cutSpeechText,
					voice: voice,
				})
			: '';
		if (uiContext) outgoing = `${uiContext}\n\n${outgoing}`;
	} catch (err) {}
	cutSpeechText = '';
	if (pinnedNote) {
		outgoing =
			`[FILE ĐANG MỞ trong trình sửa của Naota: ${pinnedNote.abs}\n` +
			`Đây là file người dùng ĐANG LÀM VIỆC TRÊN ĐÓ - coi như đầu vào của cuộc trò chuyện này. ` +
			`Đọc nó trước khi trả lời. Khi được yêu cầu sửa/viết thêm/dọn lại mà không nói rõ file nào ` +
			`thì ghi thẳng vào chính file này.]\n\n${outgoing}`;
	}
	return outgoing;
}
// Trang đang mở và đoạn đang bôi đen, cho khối NGỮ CẢNH GIAO DIỆN. Chọn trong ô nhập chat thì
// không tính (đó là câu đang gõ, không phải thứ đang nhìn).
function pageContext() {
	try {
		return (window.Alpine && Alpine.store('nav') && Alpine.store('nav').active) || '';
	} catch (err) {
		return '';
	}
}
function selectionContext() {
	try {
		const selection = window.getSelection ? window.getSelection() : null;
		if (!selection || selection.isCollapsed) return '';
		const graphNode =
			selection.anchorNode &&
			(selection.anchorNode.nodeType === 1 ? selection.anchorNode : selection.anchorNode.parentElement);
		if (graphNode && graphNode.closest && graphNode.closest('#chatInput, .chat-input, .msg-user')) return '';
		return String(selection.toString() || '').trim();
	} catch (err) {
		return '';
	}
}
// Chip lựa chọn (chat-ask.js) gửi đáp án qua đây: bấm chip = y như người dùng gõ tay nhãn đó.
window.NaotaSend = sendMessage;
// Cầu nối cho chat-lenh.js (lệnh "/" hệ thống). Chỉ lộ đúng những gì lệnh cần, không lộ trạng
// thái nội bộ: ghi chú lên khung chat, đọc phiên/brain đang mở, gửi một tin, đọc câu người dùng
// gõ gần nhất, và làm sạch khối ngữ cảnh khỏi tin người dùng khi xuất hội thoại.
window.NaotaChatApi = {
	note: addCommandReply,
	sid: () => activeSid,
	brain: () => currentBrainPath(),
	send: sendMessage,
	lastUserText: lastUserText,
	dangChay: (sessionId) => !!(sessionId && turns[sessionId] && turns[sessionId].running),
	sach: chuNguoiGo,
};
// Module ngoài (limit-resume.js) gửi một khung điều khiển thô lên server. true = đã gửi.
// Whether the dashboard socket is up: pages that wait for pushed events (the inbox) fall back to polling when it is not.
window.NaotaWsOpen = function () {
	return !!ws && ws.readyState === WebSocket.OPEN;
};
window.NaotaWsSend = function (frame) {
	if (!ws || ws.readyState !== WebSocket.OPEN) return false;
	try {
		ws.send(JSON.stringify(frame));
		return true;
	} catch (err) {
		return false;
	}
};

// ============================================
// Lưu / khôi phục phiên
// ============================================
function saveSession() {
	try {
		localStorage.setItem(
			LAST_SESSION_KEY,
			JSON.stringify({
				convo: chatLog.slice(-200),
				sessionId: activeSid,
				// Brain của phiên đang mở. Ảnh trong tin nhắn là đường dẫn TƯƠNG ĐỐI nên phải biết
				// gốc là brain nào; thiếu nó thì F5 xong đổi brain là ảnh cũ tro sai chỗ rồi 404.
				brain: typeof currentBrainPath === 'function' ? currentBrainPath() : '',
				// Con trỏ tin cũ, để F5 xong vẫn cuộn lên đọc tiếp được. CHỈ lưu khi convo chưa bị
				// slice(-200) ở trên cắt bớt: bị cắt thì con trỏ trỏ vào tin đã rụng khỏi khung, lượt
				// tải sau sẽ chừa ra một lỗ hổng giữa cuộc mà không ai thấy.
				tinCu: oldestMsgEl && chatLog.length <= 200 ? oldestMsgEl : null,
				savedAt: Date.now(),
			}),
		);
	} catch (err) {}
}
// Thay chữ của tin NGƯỜI DÙNG cuối cùng bằng câu đã diễn giải (sự kiện user_text), cả trên
// bong bóng lẫn trong convo để F5 còn đúng. `raw` là chữ thô của máy nghe: CHỈ dùng để nhận
// đúng bong bóng, KHÔNG hiện ra. Quyết định: dòng "Máy nghe: ..." nhỏ bên dưới không
// cần, bong bóng chỉ hiện câu đã nhận diện (bản cũ có hiện).
function updateUserMsg(body2, rawText) {
	if (!body2 || !body2.trim()) return;
	const lastUserMsg = [...chatLog].reverse().find((msg) => msg.role === 'user');
	if (rawText && (!lastUserMsg || lastUserMsg.text.trim() !== rawText.trim())) return;
	const userNodes = chatArea.querySelectorAll('.msg-user:not(.msg-nhap-giong)');
	const elem = userNodes[userNodes.length - 1];
	if (elem) {
		elem.dataset.text = body2;
		const entry = elem.querySelector('.utext');
		if (entry) entry.textContent = body2;
	}
	for (let idx = chatLog.length - 1; idx >= 0; idx--) {
		if (chatLog[idx].role === 'user') {
			chatLog[idx].text = body2;
			break;
		}
	}
	saveSession();
}
// Gỡ bong bóng NGƯỜI DÙNG cuối cùng khỏi khung chat và khỏi convo (cửa tạp âm). Server đã xoá
// tin khỏi kho phiên, đây là bản sao phía trình duyệt: không gỡ thì phải F5 mới sạch, còn màn
// hình đang mở vẫn trơ đoạn tạp âm ra đó.
function dropLastUserMsg(rawText) {
	const lastUserMsg = [...chatLog].reverse().find((msg) => msg.role === 'user');
	if (rawText && (!lastUserMsg || lastUserMsg.text.trim() !== rawText.trim())) return false;
	const userNodes = chatArea.querySelectorAll('.msg-user:not(.msg-nhap-giong)');
	const elem = userNodes[userNodes.length - 1];
	if (elem && elem.parentNode) elem.parentNode.removeChild(elem);
	for (let idx = chatLog.length - 1; idx >= 0; idx--) {
		if (chatLog[idx].role === 'user') {
			chatLog.splice(idx, 1);
			break;
		}
	}
	saveSession();
	return true;
}
// Dòng ghi chú THOÁNG QUA giữa khung chat: hiện rồi tự tắt, không vào convo, không lưu
// localStorage, không đọc ra loa, không đi vào ngữ cảnh lượt sau. Dùng cho chuyện Naota vừa
// quyết mà không đáng để lại một lượt trong hội thoại.
const NOTE_SHOW_MS = 6000;
function flashNote(body2) {
	if (!body2) return;
	const target = document.createElement('div');
	target.className = 'msg msg-ghichu';
	target.textContent = body2;
	appendToChat(target);
	stickToBottom();
	setTimeout(() => {
		if (target.parentNode) target.parentNode.removeChild(target);
	}, NOTE_SHOW_MS);
}
// one quiet line where a turn moved to the next route ("Đang dùng ChatGPT vì Claude hết lượt").
// Unlike ghiChuThoang it stays, so the owner can see later which route answered and why.
function noteRouteSwitch(body2) {
	if (!body2) return;
	const target = document.createElement('div');
	target.className = 'msg msg-ghichu msg-doiduong';
	target.textContent = body2;
	appendToChat(target);
	stickToBottom();
}
// The kept copy of the owner's message an assistant reacted to: by its id, else the owner message right
// before the answer `answerId`, else (an emoji with no answer) the owner message that ends the chat.
function userEntryOf(msgId, replyId) {
	for (let idx = chatLog.length - 1; idx >= 0; idx--)
		if (chatLog[idx].role === 'user' && String(chatLog[idx].mid) === String(msgId)) return chatLog[idx];
	let startIdx = -1;
	if (replyId) {
		for (let idx = chatLog.length - 1; idx >= 0; idx--)
			if (chatLog[idx].role !== 'user' && String(chatLog[idx].mid) === String(replyId)) {
				startIdx = idx;
				break;
			}
		if (startIdx < 0) return null;
	} else startIdx = chatLog.length;
	for (let idx = startIdx - 1; idx >= 0; idx--) {
		if (chatLog[idx].role === 'user') return chatLog[idx].mid == null ? chatLog[idx] : null;
		if (replyId) return null;
	}
	return null;
}
function logTurn(speaker, body2, files, askBlock, steps) {
	chatLog.push({
		role: speaker,
		text: body2 || '',
		atts: files || [],
		ask: askBlock || null,
		ts: Date.now(),
		// Mach buoc chi ghi khi luot that su co goi cong cu - luot tra loi thang
		// khong co truong nay, nen tin cu luu truoc ban nay cung khong sao.
		buoc: steps && window.NaotaSteps && window.NaotaSteps.tomTat(steps).hien ? steps : undefined,
	});
	if (chatLog.length > 200) chatLog = chatLog.slice(-200);
	saveSession();
}
function reloadSession() {
	let str = null;
	try {
		str = JSON.parse(localStorage.getItem(LAST_SESSION_KEY) || 'null');
	} catch (err) {}
	if (!str) return;
	chatLog = Array.isArray(str.convo) ? str.convo : [];
	activeSid = str.sessionId || null;
	// brains-ui nạp các brain từ server SAU bước khôi phục này. Nếu option brain của cuộc
	// đang xem chưa có trong dropdown, graphSource tạm là "brain"; sự kiện change khi option
	// về là hoàn tất khởi động, không phải người dùng đổi brain. Nhớ brain thật của cuộc đã
	// khôi phục để handler không xoá trắng khung chat và ghi đè localStorage bằng phiên rỗng.
	if (activeSid && str.brain) prevBrainPath = str.brain;
	// Dựng lại bong bóng hội thoại
	const rebuiltReplies = []; // T2: các câu trả lời vừa dựng lại, để refresh() sửa reaction và gắn mã còn thiếu
	buildingBatch = true; // one scroll at the end, not one per bubble (see chatScroll)
	// 2026-11-20: each kept message on its own (_safeDraw), so one that fails no longer ends the restore there.
	try {
		chatLog.forEach((turn2, idx) =>
			drawSafely(
				() => {
					// t.ts vắng mặt ở tin lưu từ trước bản này -> truyền 0 để ẩn giờ thay vì hiện giờ F5.
					if (turn2.role === 'user') {
						if (turn2.goalRound && window.NaotaLenh && window.NaotaLenh.vongHtml) {
							addGoalRound(turn2.goalRound, false);
							return;
						}
						const userEl = appendUserMessage(turn2.text, turn2.atts || [], turn2.ts || 0);
						if (
							turn2.agentReactions &&
							turn2.agentReactions.length &&
							window.NaotaChatReactions &&
							window.NaotaChatReactions.markUser
						) {
							window.NaotaChatReactions.markUser(userEl, {
								sid: activeSid,
								mid: turn2.mid,
								list: turn2.agentReactions,
							});
						}
						return;
					}
					// t.brain vắng ở tin lưu từ trước bản này -> rơi về brain của cả phiên, rồi mới tới
					// brain đang chọn. Không có thì hành vi y như cũ, không hỏng thêm gì.
					if (turn2.buoc && window.NaotaSteps && window.NaotaSteps.tomTat(turn2.buoc).hien)
						appendToChat(window.NaotaSteps.ve(null, turn2.buoc, false));
					const target = addAssistantMessage(turn2.text, turn2.ts || 0, turn2.brain || str.brain);
					rebuiltReplies.push({ el: target, entry: turn2 });
					// T2: tin đã có mã (lịch sử hay gói turn_saved) mang lại hàng reaction; tin lưu trước bản này không có mã thì không có nút.
					try {
						if (turn2.mid != null && window.NaotaChatReactions && !target.classList.contains('msg-nho'))
							window.NaotaChatReactions.attach(target, {
								sid: activeSid,
								mid: turn2.mid,
								sha: turn2.sha || '',
								brain: turn2.brain || str.brain,
								reaction: turn2.reaction || null,
								entry: turn2,
							});
					} catch (err) {}
					if (turn2.pinned && turn2.mid != null) setPinned(target, true);
					// Chip chỉ sống lại ở tin CUỐI: có tin sau nó nghĩa là câu hỏi đã được trả lời rồi.
					if (turn2.ask) window.NaotaAsk.render(target, turn2.ask, idx === chatLog.length - 1);
				},
				{
					role: turn2.role === 'user' ? 'user' : 'assistant',
					content: turn2.text,
					ts: (turn2.ts || 0) / 1000,
					id: turn2.mid,
					content_sha: turn2.sha,
				},
				turn2.brain || str.brain,
			),
		);
	} finally {
		buildingBatch = false;
	}
	// Bản lưu cục bộ có thể giữ reaction cũ (đổi ở máy khác) hay thiếu mã tin: hỏi lại đủ số tin vừa dựng (tối đa 200).
	try {
		if (window.NaotaChatReactions && activeSid)
			window.NaotaChatReactions.refresh(activeSid, rebuiltReplies);
	} catch (err) {}
	if (chatLog.length) {
		stickToBottom(true);
		pinBottom(openCounter);
	}
	// Con trỏ tin cũ sống sót qua F5 → vẫn cuộn lên đọc tiếp được, không phải bấm lại vào
	// hội thoại trong danh sách mới có.
	oldestMsgEl = str.tinCu && activeSid ? { ...str.tinCu, sid: activeSid, dangTai: false } : null;
	showOlderPrompt();
	// hello thường tới SAU bước này; nếu tới trước (kết nối nhanh) thì thẻ "tự chạy lại" gắn ở đây.
	try {
		if (window.NaotaResume && activeSid) window.NaotaResume.renderFor(activeSid);
	} catch (err) {}
	announceSessions(); // panel Lịch sử tô đúng phiên đang xem thay vì không tô cái nào
	syncBusyUi();
}

// ---- Tải dần tin cũ ----------------------------------------------------------------
// Hội thoại vài trăm lượt mà dựng hết bong bóng một lượt thì mở cuộc nào cũng khựng vài
// giây, và màn hay đứng lưng chừng thay vì rơi xuống câu trả lời gần nhất (ảnh tải xong mới
// đẩy chiều cao ra). Nên mở cuộc chỉ kéo TIN_MOI_LUOT tin cuối; cuộn lên chạm mồi thì kéo
// tiếp khúc cũ hơn.
const MSGS_PER_PAGE = 30;
// {sid, brain, ts, id, con, dangTai} - ts/id là con trỏ tới tin GIÀ NHẤT đang hiện.
let oldestMsgEl = null;
let olderPrompt = null,
	newMsgObserver = null;

// ---- One bad message must not cut a chat short (customer report, 2026-11-20) ----------------------------------
// A customer saw an old last message on the computer for a week while the phone showed the new ones, and one chat of
// 193 messages would not open at all. Drawing a chat ran every message inside one try/catch that swallowed errors: a
// message the renderer choked on stopped the drawing there, so the screen ended on an older message, and nothing was
// logged. Now each message is drawn on its own; one that fails is shown as plain text and reported to the Health page.
function reportClientError(place, failure) {
	try {
		if (window.NaotaLoiMayKhach && window.NaotaLoiMayKhach.report)
			window.NaotaLoiMayKhach.report(place, failure);
	} catch (err) {}
	try {
		console.error('[naota] ' + place, failure);
	} catch (err) {}
}
// A stored message as plain text: no markdown, no cards, hidden blocks removed. Returns its entry for convo.
function drawPlainMsg(msg, brainPath) {
	if (!msg || (msg.role !== 'user' && msg.role !== 'assistant')) return null;
	const timeMs = msg.ts ? Math.round(msg.ts * 1000) : 0;
	const rawText = String(msg.content || '');
	let body2 = rawText;
	try {
		body2 = (msg.role === 'user' ? chuNguoiGo(rawText) : rawText).replace(/<!--[\s\S]*?-->/g, '').trim();
	} catch (err) {}
	const elem = document.createElement('div');
	elem.className = 'msg ' + (msg.role === 'user' ? 'msg-user' : 'msg-naota') + ' msg-plain';
	if (msg.role === 'user') elem.dataset.text = body2;
	const bubbleEl = document.createElement('div');
	bubbleEl.className = 'bubble';
	bubbleEl.textContent = body2;
	elem.appendChild(bubbleEl);
	appendToChat(elem);
	return msg.role === 'user'
		? { role: 'user', text: body2, atts: [], ts: timeMs }
		: { role: 'naota', text: body2, atts: [], ts: timeMs, brain: brainPath, mid: msg.id, sha: msg.content_sha || '' };
}
// Draws one stored message through `draw`; if it throws, reports it and falls back to plain text (unless the bubble
// already made it on screen and only an extra after it failed).
function drawSafely(drawFn, msg, brainPath) {
	const countBefore = chatArea.querySelectorAll('.msg').length;
	try {
		return drawFn();
	} catch (err) {
		reportClientError('chat.message', err);
		if (chatArea.querySelectorAll('.msg').length > countBefore) return null;
		try {
			return drawPlainMsg(msg, brainPath);
		} catch (err2) {
			return null;
		}
	}
}

// Draws ONE stored message, returns its convo entry (null when skipped). Shared by opening a chat and loading older
// pages. convo is saved for the next F5, so it gets the CLEAN text, never the one with hidden blocks.
function drawStoredMsg(msg, ownerBrain, ownerSid) {
	const timeMs = msg.ts ? Math.round(msg.ts * 1000) : 0; // the server stores epoch seconds (sessions.py)
	if (msg.role === 'user') {
		// Server chỉ lưu CHỮ đã gửi (kèm khối ngữ cảnh), không lưu riêng danh sách đính kèm.
		// Đọc lại từ chính khối đó, không thì mở lại hội thoại là ảnh và file biến mất khỏi
		// bong bóng, người dùng không xem lại được mình đã gửi gì (lỗi đã gặp).
		const cleanText = chuNguoiGo(msg.content || '');
		const previousRounds =
			window.NaotaLenh && window.NaotaLenh.docVong
				? window.NaotaLenh.docVong(msg.content || '')
				: null;
		if (previousRounds) {
			addGoalRound(previousRounds, false);
			return { role: 'user', text: cleanText, atts: [], ts: timeMs, goalRound: previousRounds };
		}
		const parsedAtts = readAttachments(msg.content || '');
		// the Naota Gate sender ("from ChatGPT") is read from the stored text, which still has its block.
		const target = appendUserMessage(cleanText, parsedAtts, timeMs, gateSource(msg.content || ''));
		addTimestamp(target, msg);
		if (
			msg.voice_metadata &&
			msg.voice_metadata.response_policy === 'ack_only' &&
			!msg.voice_metadata.answer_requested
		)
			drawVoiceReceipt(target, { ...msg.voice_metadata, session_id: activeSid });
		// The emoji the chat's assistant put on this message (read-only chips under the bubble).
		const agentReacts = (msg.agent_reactions || []).length ? msg.agent_reactions : null;
		try {
			if (agentReacts && window.NaotaChatReactions && window.NaotaChatReactions.markUser) {
				window.NaotaChatReactions.markUser(target, { sid: ownerSid, mid: msg.id, list: agentReacts });
			}
		} catch (err) {}
		return {
			role: 'user',
			text: cleanText,
			atts: parsedAtts,
			ts: timeMs,
			voice_metadata: msg.voice_metadata,
			mid: msg.id,
			agentReactions: agentReacts || undefined,
		};
	}
	// brainCua: the chat's own brain, so pictures in a chat of another brain still resolve; kept in convo too.
	if (msg.role === 'assistant') {
		const target = addAssistantMessage(msg.content || '', timeMs, ownerBrain);
		addTimestamp(target, msg);
		// T2: mã tin, content_sha và reaction đi theo bong bóng lẫn convo, để thả cảm xúc được và F5 vẫn còn.
		const record = {
			role: 'naota',
			text: msg.content || '',
			atts: [],
			ts: timeMs,
			brain: ownerBrain,
			mid: msg.id,
			sha: msg.content_sha || '',
			reaction: msg.reaction || null,
		};
		record.pinned = !!msg.pinned; // pinned into the chat's contents (marks rail)
		try {
			if (window.NaotaChatReactions && !target.classList.contains('msg-nho'))
				window.NaotaChatReactions.attach(target, {
					sid: ownerSid,
					mid: msg.id,
					sha: msg.content_sha || '',
					brain: ownerBrain,
					reaction: msg.reaction || null,
					entry: record,
				});
		} catch (err) {}
		if (msg.pinned) setPinned(target, true);
		return record;
	}
	return null;
}

// The stored time (epoch seconds) on a drawn message: a history search hit opens the chat at it (chat-search-jump.js).
function addTimestamp(target, msg) {
	if (target && msg.ts) target.dataset.ts = String(msg.ts);
}

// Pins the view to the BOTTOM for a moment after a chat opens: the list keeps growing for a few frames (the marks rail,
// old pictures loading), and one scrollTop left a 120-message chat 174px short of its last answer. Lets go the moment
// the owner scrolls, or when a search hit took this open to its message (_pinStop).
let pinStopAt = -1;
function pinBottom(token, holdMs) {
	const deadline = Date.now() + (holdMs || 700);
	let quit = false;
	const releaseHold = () => {
		quit = true;
	};
	chatArea.addEventListener('wheel', releaseHold, { passive: true });
	chatArea.addEventListener('touchmove', releaseHold, { passive: true });
	const run = () => {
		chatArea.removeEventListener('wheel', releaseHold);
		chatArea.removeEventListener('touchmove', releaseHold);
	};
	const beat = () => {
		if (token === pinStopAt) {
			run();
			return;
		}
		if (quit || token !== openCounter) {
			run();
			return;
		}
		stickToBottom(true);
		if (Date.now() < deadline) requestAnimationFrame(beat);
		else run();
	};
	requestAnimationFrame(beat);
}

// Bong bóng ĐẦU TIÊN trong khung. Chèn ngược phải neo vào nó chứ không vào firstChild: đầu
// khung còn có đồ nội thất dán sẵn (#chatMarks) tính là mình vẫn đứng đầu, chen lên trước là
// đẩy nó ra khỏi chỗ. Chưa có tin nào thì trả null, chatAppend rơi về chèn trước #newMsgBtn.
function chatTop() {
	return chatArea.querySelector('.msg');
}

function removeOlderPrompt() {
	if (newMsgObserver) {
		try {
			newMsgObserver.disconnect();
		} catch (err) {}
		newMsgObserver = null;
	}
	if (olderPrompt && olderPrompt.parentNode) olderPrompt.parentNode.removeChild(olderPrompt);
	olderPrompt = null;
}

// Mồi đặt ở ĐẦU khung: vừa là điểm quan sát để tự tải, vừa là nút bấm tay. Chỉ chèn khi
// CHẮC CHẮN còn tin cũ - `.transcript:empty::after` là câu mời "Nói hoặc gõ để bắt đầu", một
// node con thường trực là câu đó biến mất im lặng (cùng cái bẫy đã ghi cho #newMsgBtn).
function showOlderPrompt() {
	removeOlderPrompt();
	if (!oldestMsgEl || !oldestMsgEl.con) return;
	const obj = document.createElement('div');
	obj.className = 'older-seed';
	obj.innerHTML = `<button type="button" class="older-btn">${escapeHtml(window.t('app.older_load'))}</button>`;
	obj.querySelector('.older-btn').onclick = () => loadEarlierMsgs();
	chatArea.insertBefore(obj, chatTop());
	olderPrompt = obj;
	if (typeof IntersectionObserver !== 'function') return; // không có thì còn nút bấm tay
	newMsgObserver = new IntersectionObserver(
		(levels) => {
			if (levels.some((msg) => msg.isIntersecting)) loadEarlierMsgs();
		},
		{ root: chatArea, rootMargin: '240px 0px 0px 0px' },
	);
	newMsgObserver.observe(obj);
}

async function loadEarlierMsgs() {
	const state2 = oldestMsgEl;
	if (!state2 || !state2.con || state2.dangTai) return;
	state2.dangTai = true;
	const olderBtn = olderPrompt && olderPrompt.querySelector('.older-btn');
	if (olderBtn) {
		olderBtn.disabled = true;
		olderBtn.textContent = window.t('app.older_loading');
	}
	try {
		const entry =
			`/sessions/${encodeURIComponent(state2.sid)}/messages?limit=${MSGS_PER_PAGE}&tools=0` +
			`&before_ts=${encodeURIComponent(state2.ts)}&before_id=${encodeURIComponent(state2.id)}`;
		const obj = await (await fetch(entry)).json();
		// Đổi phiên giữa chừng thì khúc vừa về là của cuộc khác - vứt đi, đừng chèn nhầm.
		if (!oldestMsgEl || oldestMsgEl !== state2 || state2.sid !== activeSid || !obj || obj.error) return;
		const list = obj.messages || [];
		if (!list.length) {
			state2.con = false;
			removeOlderPrompt();
			return;
		}
		// Giữ chỗ cuộn: đo khoảng cách từ ĐÁY khung trước khi chèn rồi đặt lại sau, vì phần chèn
		// nằm phía trên nên scrollHeight tăng đúng bằng phần đó. Đo theo scrollTop thì sai.
		const distFromBottom = chatArea.scrollHeight - chatArea.scrollTop;
		insertingOlder = true;
		olderAnchor = olderPrompt ? olderPrompt.nextSibling : chatTop();
		const added = [];
		outsideAlpine(() =>
			list.forEach((msg) => {
				const turn2 = drawSafely(() => drawStoredMsg(msg, state2.brain, state2.sid), msg, state2.brain);
				if (turn2) added.push(turn2);
			}),
		);
		olderAnchor = null;
		insertingOlder = false;
		chatLog = added.concat(chatLog);
		state2.ts = list[0].ts;
		state2.id = list[0].id;
		state2.con = !!obj.has_more;
		// Dựng LẠI cái mồi (hoặc gỡ hẳn khi hết tin) TRƯỚC khi đặt lại chỗ cuộn, để chiều cao
		// chốt xong rồi mới đo - gỡ mồi sau là màn nhích lên đúng bằng chiều cao cái mồi.
		// Dựng lại chứ không dùng tiếp cái cũ: IntersectionObserver KHÔNG bắn lần nữa khi node
		// vẫn nằm trong tầm nhìn liên tục, nên khúc vừa chèn mà ngắn hơn khung chat là kẹt luôn,
		// cuộn thêm cũng không tải tiếp. observe() mới thì luôn có một nhịp đầu.
		showOlderPrompt();
		chatArea.scrollTop = chatArea.scrollHeight - distFromBottom;
		saveSession();
	} catch (err) {
		if (olderBtn) {
			olderBtn.disabled = false;
			olderBtn.textContent = window.t('app.older_load');
		}
	} finally {
		state2.dangTai = false;
		insertingOlder = false;
		olderAnchor = null;
	}
}

// ============================================
// Phiên hội thoại lưu DB (panel Lịch sử - sessions-ui.js gọi qua window.NaotaSessions)
// ============================================
let openCounter = 0;

// ---- Bộ nhớ đệm phiên đã mở ----------------------------------------------------
// Đổi qua lại giữa các cuộc chat trước đây luôn chờ một chuyến mạng (qua Cloudflare 150-400ms, lúc máy chủ bận
// tới 1-2 giây) rồi mới vẽ. Giờ khúc tin cuối của vài cuộc gần nhất được giữ trong bộ nhớ: mở lại là vẽ NGAY từ đó,
// đồng thời hỏi máy chủ bản mới; bản mới khác thì vẽ lại, giống thì thôi (không nháy). Rê chuột hay chạm vào một
// mục trong danh sách cũng hỏi trước (prefetchSession), nên lần mở ĐẦU cũng thường đã có sẵn.
// 50 chats instead of 16, kept
// in this browser across reloads (chat-cache.js), and no 5-minute limit. The copy is only ever a first paint: the
// server is asked every time and the chat redrawn when its answer differs, so an old copy cannot stay on screen.
const SESSION_CACHE_LIMIT = 50;
const SESSION_CACHE_AGE = 7 * 24 * 3600 * 1000;
const PREFETCH_FRESH_MS = 15 * 1000; // bản tải trước còn mới trong khoảng này thì khỏi hỏi lại
const WARM_LIMIT = 8; // chats the history list warms by itself once the page is idle
const WARM_FRESH_FOR = 10 * 60 * 1000; // ...unless a copy this fresh is already kept
const sessionCache = new Map(); // id -> { sess, at }
const sessionLoads = new Map(); // id -> Promise<sess> (gộp các lượt hỏi trùng)
let openedSnapshot = null; // { id, len } - độ dài convo lúc mở, để biết cuộc đã đổi khi rời đi
const OPEN_SLOW_MS = 8000; // a chat's answer slower than this gets a line saying so
let openNoticeEl = null; // that line, while it is on screen (_showOpenNotice)
// The copies kept by earlier visits, read once at start (oldest first, so the newest stay last in the LRU order).
// openStoredSession waits for this read only while it races the server's answer.
let keptChatsPromise = null;
try {
	if (window.NaotaChatCache)
		keptChatsPromise = window.NaotaChatCache.all()
			.then((list) => {
				for (let idx = Math.min(list.length, SESSION_CACHE_LIMIT) - 1; idx >= 0; idx--) {
					if (!sessionCache.has(list[idx].id))
						sessionCache.set(list[idx].id, { sess: list[idx].sess, at: list[idx].at });
				}
			})
			.catch(() => {})
			.finally(() => {
				keptChatsPromise = null;
			});
} catch (err) {}

// tools=0: the chat view never shows stored tool calls, and they can be most of the payload (see sessions_get).
function sessionUrl(sessId) {
	return `/sessions/${encodeURIComponent(sessId)}?limit=${MSGS_PER_PAGE}&tools=0`;
}
function writeSessionCache(sessId, session) {
	if (!sessId || !session || session.error) return;
	const stamp = Date.now();
	sessionCache.delete(sessId);
	sessionCache.set(sessId, { sess: session, at: stamp });
	while (sessionCache.size > SESSION_CACHE_LIMIT) sessionCache.delete(sessionCache.keys().next().value);
	try {
		if (window.NaotaChatCache) window.NaotaChatCache.put(sessId, session, stamp);
	} catch (err) {}
}
function readSessionCache(sessId) {
	const ev = sessionCache.get(sessId);
	if (!ev) return null;
	if (Date.now() - ev.at > SESSION_CACHE_AGE) {
		sessionCache.delete(sessId);
		return null;
	}
	return ev;
}
// Vân tay của một khúc tin: giống nhau thì bản mới không đổi gì trên màn, khỏi vẽ lại.
function sessionFingerprint(session) {
	const list = (session && session.messages) || [];
	return [session && session.brain, session && session.has_more ? 1 : 0, list.length]
		.concat(
			list.map(
				(msg) =>
					`${msg.id}:${msg.content_sha || (msg.content || '').length}:${msg.reaction ? JSON.stringify(msg.reaction) : ''}:${msg.pinned ? 1 : 0}` +
					`:${msg.agent_reactions ? JSON.stringify(msg.agent_reactions) : ''}`,
			),
		)
		.join('|');
}
function fetchSession(sessId) {
	// a load still in flight after STALE_MS is not handed out again. Retry on the Partners page used to join the
	// very read that was hanging, so it hung too; now it asks the server afresh (the old read, if it ever answers, still
	// fills the cache).
	const STALE_AFTER = 10 * 1000;
	const current = sessionLoads.get(sessId);
	if (current && Date.now() - (current.at || 0) < STALE_AFTER) return current;
	const prog = fetch(sessionUrl(sessId))
		.then((resp2) => resp2.json())
		.then((session) => {
			if (session && !session.error) writeSessionCache(sessId, session);
			return session;
		})
		.finally(() => {
			if (sessionLoads.get(sessId) === prog) sessionLoads.delete(sessId);
		});
	prog.at = Date.now();
	sessionLoads.set(sessId, prog);
	return prog;
}
// Hỏi trước một cuộc (rê chuột/chạm vào mục trong danh sách). Không vẽ gì, chỉ làm nóng bộ nhớ đệm.
function warmSession(sessId) {
	if (!sessId || sessId === activeSid) return;
	const ev = sessionCache.get(sessId);
	if (ev && Date.now() - ev.at < PREFETCH_FRESH_MS) return;
	fetchSession(sessId).catch(() => {});
}
// Phones have no hover: once the history list is drawn and the page idle, warm its first chats one at a time
//. Skipped on a data-saving connection; a chat with a fresh enough copy is not asked again.
let warmingUp = false;
function prefetchMany(idList) {
	if (warmingUp || !Array.isArray(idList)) return;
	try {
		if (navigator.connection && navigator.connection.saveData) return;
	} catch (err) {}
	const nowTs = Date.now();
	const toFetch = idList
		.filter((sessId) => {
			const ev = sessId && sessionCache.get(sessId);
			return (
				sessId && sessId !== activeSid && !sessionLoads.has(sessId) && !(ev && nowTs - ev.at < WARM_FRESH_FOR)
			);
		})
		.slice(0, WARM_LIMIT);
	if (!toFetch.length) return;
	warmingUp = true;
	const onIdle = (callback) =>
		typeof requestIdleCallback === 'function'
			? requestIdleCallback(callback, { timeout: 2000 })
			: setTimeout(callback, 400);
	const step = () => {
		const sessId = toFetch.shift();
		if (!sessId) {
			warmingUp = false;
			return;
		}
		onIdle(() => {
			fetchSession(sessId)
				.catch(() => {})
				.finally(step);
		});
	};
	step();
}
// Rời một cuộc mà nó đã có thêm tin (mình gửi, Naota trả lời): bản trong bộ nhớ đã cũ.
// ask for the new copy right away instead of dropping the old one. Dropping it is why going back to the
// chat being taught always waited for the server; now the copy is usually fresh again before the owner returns.
function forgetSessionIfChanged() {
	if (openedSnapshot && openedSnapshot.id === activeSid && chatLog.length !== openedSnapshot.len) {
		fetchSession(openedSnapshot.id).catch(() => {});
	}
}

async function loadSession(sessId, isCurrent, options) {
	// switching conversation keeps a call (see _callSid). Only the Hang up button, the mascot, Esc or a
	// brain switch end it. Outside a call this still cancels capture, as before.
	if (handsFree) dropOldSessionWork();
	else stopHandsFree();
	const token = ++openCounter;
	clearOpenNotice();
	forgetSessionIfChanged();
	const stillValid = () => token === openCounter && (!isCurrent || isCurrent());
	// Performance: a chat the caller has JUST created (Partners page, New conversation) has no messages,
	// so asking the server for them was a second round trip in a row for nothing. Draw it empty right away.
	if (options && options.empty) {
		const emptySess = { messages: [], has_more: false, brain: currentBrainPath() };
		writeSessionCache(sessId, emptySess);
		repaintSession(sessId, emptySess, token, false);
		return;
	}
	// Stage 2: the reads a chat switch makes (messages, model bar, jobs strip, coding and GitHub chips)
	// leave together in one batch from the second switch on (fetch-gop.js visit).
	try {
		if (window.NaotaFetchGop && window.NaotaFetchGop.visit)
			window.NaotaFetchGop.visit('chat', { sid: sessId });
	} catch (err) {}
	// Có bản trong bộ nhớ: vẽ ngay, rồi so với bản mới.
	let cachedSess = readSessionCache(sessId);
	const freshLoad = fetchSession(sessId); // the server is asked at once, whatever is kept
	if (!cachedSess && keptChatsPromise) {
		// Just after a reload the kept copies may still be on their way from IndexedDB: take whichever comes first.
		await Promise.race([keptChatsPromise, freshLoad.catch(() => {})]);
		if (!stillValid()) return;
		cachedSess = readSessionCache(sessId);
	}
	let paintedText = '';
	if (cachedSess) {
		repaintSession(sessId, cachedSess.sess, token, false);
		paintedText = sessionFingerprint(cachedSess.sess);
	}
	// Customer report, 2026-11-20: the server's answer could take forever (or fail) and nothing said so. The kept copy
	// stayed on screen as if current, and a chat with no copy just did not open. Now a slow or failed answer shows one
	// line under the chat, with a Retry button. A late answer still lands and removes the line.
	const slowTimer = setTimeout(() => {
		if (stillValid()) showOpenNoticeLine(sessId, cachedSess ? 'stale' : 'slow');
	}, OPEN_SLOW_MS);
	try {
		const session = await freshLoad;
		if (!stillValid()) return;
		if (!session || session.error) {
			if (session && session.error === 'not found') {
				sessionCache.delete(sessId);
				try {
					if (window.NaotaChatCache) window.NaotaChatCache.del(sessId);
				} catch (err) {}
			}
			showOpenNoticeLine(sessId, cachedSess ? 'stale' : 'failed');
			return;
		}
		clearOpenNotice();
		// Bản mới y hệt bản đã vẽ: giữ nguyên màn (không nháy, không mất chỗ cuộn).
		if (paintedText && paintedText === sessionFingerprint(session)) return;
		// Người dùng đã gửi tin trong lúc chờ (convo dài thêm): đừng xoá trắng lượt họ đang thấy.
		if (paintedText && openedSnapshot && openedSnapshot.id === sessId && chatLog.length !== openedSnapshot.len) return;
		repaintSession(sessId, session, token, !!paintedText);
	} catch (err) {
		// Network gone after fetch-gop.js's retries, or an HTML error page instead of JSON.
		if (stillValid()) showOpenNoticeLine(sessId, cachedSess ? 'stale' : 'failed');
	} finally {
		clearTimeout(slowTimer);
	}
}

// The line that says a chat could not be brought up to date (see openStoredSession). `kind`:
//   "slow"   nothing drawn yet for the chat just picked, the server is taking long;
//   "stale"  a copy kept in this browser is on screen, the newest messages are not loaded;
//   "failed" the chat could not be loaded at all.
function clearOpenNotice() {
	if (openNoticeEl && openNoticeEl.parentNode)
		openNoticeEl.parentNode.removeChild(openNoticeEl);
	openNoticeEl = null;
}
function showOpenNoticeLine(sessId, noticeKind) {
	clearOpenNotice();
	const target = document.createElement('div');
	target.className = 'msg msg-ghichu msg-open-notice';
	target.setAttribute('role', 'status');
	const body2 = document.createElement('span');
	const noticeKeys = { slow: 'app.open_slow', stale: 'app.open_stale', failed: 'app.open_failed' };
	body2.textContent = window.t(noticeKeys[noticeKind] || noticeKeys.failed);
	const button = document.createElement('button');
	button.type = 'button';
	button.className = 'older-btn';
	button.textContent = window.t('app.open_retry');
	button.onclick = () => {
		clearOpenNotice();
		sessionLoads.delete(sessId); // the read that hung is not joined again: ask the server afresh
		loadSession(sessId);
	};
	target.appendChild(body2);
	target.appendChild(button);
	appendToChat(target);
	stickToBottom();
	openNoticeEl = target;
}

// `capNhat`: lượt vẽ LẠI cùng một cuộc vì bản mới khác bản trong bộ nhớ. Các phần ăn theo việc ĐỔI cuộc (báo danh
// sách, dọn dải việc nền) đã chạy ở lượt vẽ đầu, khỏi chạy lần hai.
function repaintSession(sessId, session, token, isUpdate) {
	try {
		try {
			if (!isUpdate) hideSuggest();
		} catch (err) {} // tests lift this function out alone
		chatLog = [];
		clearActivity();
		removeOlderPrompt();
		chatArea.innerHTML = '';
		const list = session.messages || [];
		buildingBatch = true;
		try {
			outsideAlpine(() =>
				list.forEach((msg) => {
					const turn2 = drawSafely(() => drawStoredMsg(msg, session.brain, sessId), msg, session.brain);
					if (turn2) chatLog.push(turn2);
				}),
			);
		} finally {
			buildingBatch = false;
		}
		paintUnacked(sessId, list);
		oldestMsgEl = list.length
			? {
					sid: sessId,
					brain: session.brain,
					ts: list[0].ts,
					id: list[0].id,
					con: !!session.has_more,
					dangTai: false,
				}
			: null;
		showOlderPrompt();
		// a chat of another brain (opened from the bell, history, a link) says whose it is.
		if (session.brain_ui && session.brain_ui !== graphSource.value)
			drawBrainLabel(session.brain_name || '', session.brain_ui);
		activeSid = sessId; // lượt gửi tiếp theo → server resume đúng phiên này
		try {
			if (window.NaotaInbox) window.NaotaInbox.docPhien(sessId);
		} catch (err) {}
		// Phiên này đang generate NỀN → gắn bong bóng SỐNG (kèm phần đã stream) để xem tiếp trực tiếp.
		const turn2 = turns[sessId];
		if (turn2 && turn2.running) {
			// back on a chat whose turn has not written a word yet (thinking, running tools), an empty
			// answer bubble used to sit above the activity chip. Draw the steps so far, a bubble only when there is text
			// (the "stream" frame makes one as the first words arrive), then the chip. Same rule as redrawRunningTurn.
			if (turn2.buocEl) appendToChat(turn2.buocEl);
			turn2.bubble = null;
			if (turn2.text) {
				turn2.bubble = makeStreamBubble();
				turn2.bubble.dataset.md = turn2.text;
				turn2.bubble.querySelector('.bubble').innerHTML = markdownToHtml(
					turn2.text,
					undefined,
					turn2.bubble.dataset.anhV,
				);
			}
			showActivity(
				turn2.text ? Icons.msg('pen-line', window.t('app.act_writing')) : window.t('app.act_thinking'),
			);
			applyActions(turn.turnStart());
		} else {
			applyActions(turn.turnDone()); // đổi sang phiên không chạy gì: đừng kẹt ở "ĐANG SUY NGHĨ"
		}
		// Phiên này đang chờ gói thuê bao mở lại hạn mức → gắn thẻ "tự chạy lại" dưới tin cuối.
		try {
			if (window.NaotaResume) window.NaotaResume.renderFor(sessId);
		} catch (err) {}
		saveSession();
		openedSnapshot = { id: sessId, len: chatLog.length };
		stickToBottom(true);
		pinBottom(token);
		syncBusyUi();
		if (isUpdate) return;
		announceSessions('open');
		// Dải việc nền đánh dấu "việc CỦA hội thoại này" theo chat_id, nên đổi phiên là nó sai
		// ngay. Xoá rồi hỏi lại thay vì để chip của phiên trước nằm lại vài giây.
		try {
			if (window.NaotaBackground) window.NaotaBackground.reset();
		} catch (err) {}
	} catch (err) {
		// Still swallowed (one broken extra must not take the chat page down), but no longer silent.
		try {
			reportClientError('chat.open', err);
		} catch (err2) {}
	}
}
// Xoá trắng khung chat về trạng thái "hội thoại mới" - dùng chung cho nút + Hội thoại mới
// và lúc ĐỔI BRAIN (không focus input để đổi brain không bật bàn phím trên mobile).
function clearChatView() {
	// an empty chat view keeps a call too (it stays in its own conversation, see _callSid): leaving the
	// Partners page opens one, and that used to hang the call up. A brain switch still ends it, at its own call site.
	if (handsFree) dropOldSessionWork();
	else stopHandsFree();
	forgetSessionIfChanged();
	try {
		hideSuggest();
	} catch (err) {} // tests lift this function out alone
	chatLog = [];
	clearActivity(); // dọn chip + timer trước khi xoá trắng khung
	oldestMsgEl = null;
	removeOlderPrompt();
	chatArea.innerHTML = '';
	activeSid = null;
	saveSession();
	announceSessions();
	syncBusyUi();
	try {
		if (window.NaotaBackground) window.NaotaBackground.reset();
	} catch (err) {}
}
// Performance: clear the chat view the instant New conversation is clicked on the Partners page, while
// the server makes the chat. Before, the old chat stayed on screen until the new one came back, which read as lag.
// Quiet on purpose: nothing is persisted and no one is told, the open that follows does both.
function clearChat() {
	openCounter++;
	if (handsFree) dropOldSessionWork();
	else stopHandsFree();
	forgetSessionIfChanged();
	try {
		hideSuggest();
	} catch (err) {} // tests lift this function out alone
	chatLog = [];
	clearActivity();
	oldestMsgEl = null;
	removeOlderPrompt();
	chatArea.innerHTML = '';
	activeSid = null;
	syncBusyUi();
}
function startNewChat() {
	openCounter++;
	// KHÔNG reset server, KHÔNG đụng lượt đang chạy của phiên khác - chúng chạy nền + tự lưu; vào
	// Lịch sử bấm lại để xem tiếp. Ở đây chỉ mở một khung trống cho hội thoại mới (mint id khi gửi).
	clearChatView();
	try {
		chatInput.focus();
	} catch (err) {}
}
// older, hold: for chat-search-jump.js. hold() stops the open's pin to the bottom and the follow of the end.
window.NaotaSessions = {
	open: loadSession,
	new: startNewChat,
	blank: clearChat,
	brain: () => currentBrainPath(),
	current: () => activeSid,
	prefetch: warmSession,
	prefetchMany: prefetchMany,
	older: fetchOlderPage,
	hold: () => {
		pinStopAt = openCounter;
		scrollCtl.setStuck(false);
	},
};
// Báo các UI khác (sidebar Lịch sử trong chat workspace) biết phiên/danh sách vừa đổi
// Performance: `reason` "open" = only WHICH chat is on screen changed (a switch), no message was added.
// Listeners that count or list messages (history list, unread and job counts) skip their network round on it.
function announceSessions(why2) {
	try {
		const evt =
			typeof CustomEvent === 'function'
				? new CustomEvent('naota:sessions-changed', { detail: { reason: why2 || '' } })
				: new Event('naota:sessions-changed');
		window.dispatchEvent(evt);
	} catch (err) {}
}

// Hàng nút dưới bong bóng (giờ + tua lại / trích dẫn / copy). Tách sang chat-acts.js để
// test được bằng node; ở đây chỉ là lối thoát khi file đó chưa kịp nạp.
function actsHtml(speaker, timeMs, resendable) {
	return window.NaotaActs ? window.NaotaActs.actsHtml(speaker, timeMs, resendable) : '';
}
// Tin chỉ có ảnh (không kèm lời nhắn) thì chẳng có chữ nào để gửi lại. Ở tin của Naota
// thì cái quyết định là CÂU HỎI ngay trên nó, nên soi tin người dùng cuối cùng đã nằm
// trong khung (chatAppend chèn theo đúng thứ tự nên lúc này nó đã có mặt).
function lastUserText() {
	const userEls = chatArea.querySelectorAll('.msg-user');
	const target = userEls.length ? userEls[userEls.length - 1] : null;
	return target ? target.dataset.text || '' : '';
}
// ts === undefined nghĩa là tin VỪA xảy ra; còn khôi phục tin cũ thì truyền ts thật
// (hoặc 0 nếu tin lưu từ trước bản này chưa có mốc giờ, khi đó phần giờ được ẩn).
// Khối ngữ cảnh do CHÍNH dashboard chèn vào ĐẦU tin trước khi gửi: file đang ghim trong trình
// sửa, đường dẫn file đính kèm. Chúng là chỉ dẫn cho model, không phải câu người dùng gõ.
// "[SKILL: " là khối do chat-slash.js dựng khi người dùng gõ lệnh "/". Gỡ nó ra thì bong bóng
// hiện ĐÚNG câu họ đã gõ, thay vì câu máy dựng quanh câu đó - đã gặp đúng chuyện này.
// Giữ MỘT DÒNG: test_dinh_kem_khong_roi.js bóc đúng dòng này ra để chạy docDinhKem bằng node.
// "[CUSTOMER CHAT:": the customer chat a "Talk to the agent" turn from the inbox carries (inbox_agent_chat.py).
// The Naota Gate block stays LAST: _KHOI_GATE below reads it from the end of the list.
const CONTEXT_BLOCKS = [
	'[FILE ĐANG MỞ trong trình sửa của Naota:',
	'[File đính kèm',
	'[NGỮ CẢNH GIAO DIỆN:',
	'[SKILL: ',
	'[CHẾ ĐỘ KẾ HOẠCH:',
	'[MỤC TIÊU:',
	'[CUSTOMER CHAT:',
	'[GỬI QUA NAOTA GATE:',
];
// a message an outside AI (ChatGPT, Claude...) posted through Naota Gate starts with
// "[GỬI QUA NAOTA GATE: <name>. ...]" (server/chat_bridge.py). The block is stripped like the others;
// this reads the name back so the bubble can say who sent it.
const GATE_BLOCK = CONTEXT_BLOCKS[CONTEXT_BLOCKS.length - 1]; // the Naota Gate block, last in the list
function gateSource(body2) {
	const turn2 = String(body2 == null ? '' : body2).replace(/^\s+/, '');
	if (!turn2.startsWith(GATE_BLOCK + ' ')) return '';
	const msg = /^([^.\]\n]{1,40})/.exec(turn2.slice(GATE_BLOCK.length + 1));
	return msg ? msg[1].trim() : '';
}

// Gỡ mấy khối đó ra để lấy lại ĐÚNG câu người dùng đã gõ.
//
// Vì sao cần: lúc gõ, `appendUserMessage` nhận chữ sạch nên bong bóng đúng. Nhưng mở lại hội
// thoại cũ (F5, bấm vào một cuộc trong danh sách) thì `loadSession` dựng bong bóng từ chữ
// SERVER LƯU - tức là bản đã kèm khối. Và khối "file đang ghim" được gửi lại MỖI LƯỢT, nên
// hội thoại càng dài thì càng nhiều bong bóng chỉ toàn chữ máy, còn thanh mốc hội thoại thành
// một dãy dòng giống hệt nhau "[FILE ĐANG MỞ trong trình sửa..." - không nhìn ra câu nào với
// câu nào. Đó đúng là cảnh đã gặp.
//
// Cắt ở ĐÂY chứ không ở từng nơi gọi: hàm này là cửa duy nhất dựng bong bóng người dùng, nên
// mọi đường (gõ mới, F5, mở hội thoại cũ) đi qua cùng một chỗ. Và vì `dataset.text` cũng sạch
// theo, ba thứ đọc ké nó được sửa luôn: thanh mốc hội thoại, nút gửi lại, nút sửa câu hỏi -
// trước đây "gửi lại" một câu cũ là gửi kèm nguyên khối rồi bị chèn thêm khối mới lần nữa.
function chuNguoiGo(body2) {
	let str = String(body2 == null ? '' : body2);
	for (let pass2 = 0; pass2 < 4; pass2++) {
		// ghim + đính kèm có thể lồng nhau
		const turn2 = str.replace(/^\s+/, '');
		if (!CONTEXT_BLOCKS.some((keyName) => turn2.startsWith(keyName))) break;
		const idx = turn2.indexOf(']\n\n');
		if (idx < 0) break; // không thấy chỗ kết thúc → thà giữ nguyên còn hơn cắt mất câu hỏi
		str = turn2.slice(idx + 3);
	}
	return str;
}
// Chiều ngược của chuNguoiGo: đọc lại DANH SÁCH FILE ĐÍNH KÈM từ khối "[File đính kèm ...]"
// mà sendMessage đã chèn vào đầu tin. Server chỉ lưu chữ đã gửi, không lưu riêng đính kèm,
// nên đây là nguồn duy nhất để mở lại hội thoại mà bong bóng vẫn còn ảnh và thẻ file.
//
// Mỗi dòng "- <đường dẫn stage>" là một file. Tên file = đoạn cuối đường dẫn (nhận cả "/" lẫn
// "\" vì máy chủ có thể là Windows). Ảnh trỏ về /upload/raw?name=<tên> - đúng URL mà /upload
// đã trả lúc tải lên, nên xem lại được y như tin vừa gửi; stage bị dọn thì rơi vào khung
// "không còn xem lại được" như mọi ảnh cũ khác.
const IMAGE_EXT_RE = /\.(png|jpe?g|gif|webp|bmp)$/i;
function readAttachments(body2) {
	const result2 = [];
	let str = String(body2 == null ? '' : body2);
	for (let pass2 = 0; pass2 < 4; pass2++) {
		const turn2 = str.replace(/^\s+/, '');
		if (!CONTEXT_BLOCKS.some((keyName) => turn2.startsWith(keyName))) break;
		const idx = turn2.indexOf(']\n\n');
		if (idx < 0) break;
		const block = turn2.slice(0, idx);
		if (block.startsWith('[File đính kèm')) {
			block.split('\n').forEach((lineText) => {
				const msg = /^- (.+)$/.exec(lineText.trim());
				if (!msg) return;
				const nameKey = msg[1].trim().split(/[\\/]/).pop();
				if (!nameKey) return;
				result2.push({
					name: nameKey,
					kind: IMAGE_EXT_RE.test(nameKey) ? 'image' : 'file',
					url: '/upload/raw?name=' + encodeURIComponent(nameKey),
				});
			});
		}
		str = turn2.slice(idx + 3);
	}
	return result2;
}
window.NaotaChuNguoiGo = chuNguoiGo; // console.js dùng lại khi dựng bản xem trước hội thoại

// Ảnh/file đính kèm hiện NGAY TRONG bong bóng tin của người dùng.
//
// Trước đây ô này trỏ vào `URL.createObjectURL(file)` - một URL chỉ sống trong tab đang mở,
// và `clearAttachments()` thu hồi nó ngay sau khi gửi. Nên ảnh vừa gửi đã hỏng, F5 một cái
// là mất hẳn (lịch sử chỉ lưu tên + loại), và cũng không bấm phóng to được. Nay ảnh trỏ vào
// `/upload/raw` - chính file trong thư mục stage tạm trên máy chủ - nên xem lại được sau khi
// tải lại trang, và bọc trong `a.nt-img-link` để dùng chung lightbox với mọi ảnh khác.
//
// Staging là chỗ trung chuyển, bị dọn sau vài ngày. Ảnh 404 KHÔNG được để trơ thành ô vỡ:
// `vaAnhHong` đổi nó thành một khung nói thẳng là không xem lại được nữa.
function attachmentsMarkup(attList) {
	if (!attList || !attList.length) return '';
	return (
		`<div class="msg-attach">` +
		attList
			.map((item) => {
				const link = item.url || item.preview || '';
				if (item.kind === 'image' && link) {
					const escapedUrl = escapeHtml(link),
						viewedTurn = escapeHtml(item.name || '');
					return (
						`<a class="nt-img-link att-img" href="${escapedUrl}" data-img-ten="${viewedTurn}"` +
						` target="_blank" rel="noopener" data-i18n-title="chat.att_zoom"` +
						` title="${escapeHtml(t('chat.att_zoom'))}">` +
						`<img src="${escapedUrl}" alt="${viewedTurn}" loading="lazy"></a>`
					);
				}
				// Ảnh KHÔNG còn URL nào (tin cũ lưu từ bản trước, chỉ có tên + loại): nói thẳng là hết
				// xem lại được, chứ đừng giả vờ nó là một file đính kèm bình thường.
				if (item.kind === 'image') return isImageExpired(item.name);
				return `<span class="file-tag">${ic('file-text')} ${escapeHtml(item.name || '')}</span>`;
			})
			.join('') +
		`</div>`
	);
}
// `data-i18n*` đi KÈM chữ đã dịch sẵn, không thay nó: từ điển nạp bằng fetch nên tin dựng lại
// lúc F5 có thể vẽ TRƯỚC khi từ điển về, và khi đó `t()` trả về chính cái khoá. Có thuộc tính
// này thì lượt quét `applyDom()` lúc từ điển về sẽ chữa lại.
function isImageExpired(nameKey) {
	return (
		`<span class="att-mat" data-i18n-title="chat.att_gone_hint"` +
		` title="${escapeHtml(t('chat.att_gone_hint'))}">` +
		`${ic('image')}<span class="att-mat-ten">${escapeHtml(nameKey || '')}</span>` +
		`<span class="att-mat-note" data-i18n="chat.att_gone">` +
		`${escapeHtml(t('chat.att_gone'))}</span></span>`
	);
}
// File tạm đã bị dọn -> ảnh 404. Thay thẻ <img> bằng khung "không còn xem lại được" thay vì
// để trình duyệt vẽ ô ảnh vỡ (người dùng đọc ô vỡ thành "app hỏng", không thành "hết hạn").
function patchBrokenImages(rootEl) {
	if (!rootEl) return;
	rootEl.querySelectorAll('.msg-attach img').forEach((imgEl) => {
		imgEl.addEventListener(
			'error',
			() => {
				const linkEl = imgEl.closest('a.att-img') || imgEl;
				const nameKey = imgEl.getAttribute('alt') || '';
				const tempEl = document.createElement('span');
				tempEl.innerHTML = isImageExpired(nameKey);
				if (linkEl.parentNode) linkEl.replaceWith(tempEl.firstElementChild || tempEl);
			},
			{ once: true },
		);
	});
}

function appendUserMessage(body2, attList, timeMs, sourceVia) {
	const source = sourceVia || gateSource(body2);
	body2 = chuNguoiGo(body2);
	const elem = document.createElement('div');
	elem.className = 'msg msg-user';
	elem.dataset.text = body2 || ''; // giữ nguyên văn để tua lại đúng chữ gốc
	const attMarkup = attachmentsMarkup(attList);
	// Tin dài (>10 dòng hoặc >900 ký tự) thu gọn lại, bấm "Xem thêm" để mở (chat-acts.js, dùng chung với trang Nhóm)
	const longText = window.NaotaActs.isLongText(body2);
	const textMarkup = body2
		? `<div class="utext${longText ? ' clamped' : ''}">${window.NaotaQuote ? window.NaotaQuote.utextHtml(body2, escapeHtml) : escapeHtml(body2)}</div>` +
			(longText ? window.NaotaActs.clampButtonHtml(false) : '')
		: '';
	const sourceLabel = source
		? `<div class="msg-via">${escapeHtml(window.t('chat.via_gate', { src: source }))}</div>`
		: '';
	elem.innerHTML =
		`${sourceLabel}<div class="bubble">${textMarkup}${attMarkup}</div>` +
		actsHtml('user', timeMs === undefined ? Date.now() : timeMs, !!(body2 || '').trim());
	if (source) elem.classList.add('msg-gate');
	patchBrokenImages(elem);
	appendToChat(elem);
	stickToBottom(true);
	return elem; // Callers draw on it (the assistant's emoji chips, the voice receipt)
}
// send more while Naota is working. The message is stored and shown at once; its small status line follows
// what the server reports: read by the running turn, or waiting to run right after it.
let addonCounter = 0;
const addonStatusEls = {}; // client_id or "s<steer_id>" -> the status line of that message
// `goal`: a /goal runs in this chat, so the message joins the goal (server never runs it as its own turn).
function sendAddon(text2, files, goalInfo) {
	const sessionId = activeSid;
	const fileAtts = (files || []).filter((item) => item.path);
	let message = String(text2 || '');
	if (fileAtts.length) message += (message ? '\n\n' : '') + fileAtts.map((item) => '\uD83D\uDCCE ' + item.path).join('\n');
	if (!message.trim() || !sessionId || !ws || ws.readyState !== WebSocket.OPEN) return false;
	const clientId = 'bs' + ++addonCounter + '-' + Date.now().toString(36);
	chatInput.value = '';
	chatInput.style.height = 'auto';
	if (fileAtts.length) clearAttachments();
	appendUserMessage(text2, fileAtts);
	const userBubbles = chatArea.querySelectorAll('.msg-user'),
		elem = userBubbles[userBubbles.length - 1];
	logTurn('user', message, fileAtts);
	if (elem) {
		elem.classList.add('msg-steer');
		const noteEl = document.createElement('div');
		noteEl.className = 'steer-note';
		noteEl.textContent = window.t('app.steer_sent');
		elem.appendChild(noteEl);
		addonStatusEls[clientId] = noteEl;
	}
	ws.send(
		JSON.stringify({
			action: 'steer',
			session_id: sessionId,
			message: message,
			client_id: clientId,
			goal: !!goalInfo,
		}),
	);
	syncBusyUi();
	return true;
}
function addonStatus(msgData) {
	const saveLabel = (target, labelKey) => {
		if (target) target.textContent = window.t(labelKey);
	};
	if (msgData.type === 'steer_ack') {
		const target = addonStatusEls[msgData.client_id];
		if (target && msgData.steer_id) addonStatusEls['s' + msgData.steer_id] = target;
		saveLabel(
			target,
			msgData.mode === 'live'
				? 'app.steer_live'
				: msgData.mode === 'goal'
					? 'app.steer_goal'
					: 'app.steer_after',
		);
	} else {
		// The running /goal round read the owner's message: its verdict now covers it (chat-lenh.js boSungDaDoc).
		if (msgData.type === 'steer_read') {
			try {
				if (window.NaotaLenh) window.NaotaLenh.boSungDaDoc(msgData.session_id);
			} catch (err) {}
		}
		const labelKey =
			msgData.type === 'steer_read'
				? 'app.steer_read'
				: msgData.type === 'steer_dropped'
					? 'app.steer_dropped'
					: 'app.steer_turn';
		(msgData.ids || []).forEach((sessId) => saveLabel(addonStatusEls['s' + sessId], labelKey));
		// A message that waited without a steer id (too many queued) is named by the client_id it was sent with.
		(msgData.client_ids || []).forEach((each) => saveLabel(addonStatusEls[each], labelKey));
	}
}
// A message sent while Naota works was read by the running turn (steer_read). The step block and answer
// bubble of that turn were drawn before the message, so the answer to it showed ABOVE it and the owner thought it had
// not been done. The server stores that answer after the message, so move both below it, the same order
// a reload shows. The activity chip stays last. chatAppend on a node already in the chat moves it, nothing is redrawn.
function placeTurnLast(turn2) {
	[turn2.buocEl, turn2.bubble].forEach((target) => {
		if (target && target.isConnected) appendToChat(target);
	});
	if (activityNode && activityNode.isConnected) appendToChat(activityNode);
	stickToBottom();
}
// one automatic /goal round as a collapsible line with a Stop goal button (chat-lenh.js draws the
// HTML). `live`: drawn while the goal runs, so the button works; restored rounds show it disabled.
function addGoalRound(roundInfo, isLive) {
	const elem = document.createElement('div');
	elem.className = 'msg msg-goal-round';
	const busyNow = !!(isLive && window.NaotaLenh && window.NaotaLenh.dangCoMucTieu());
	elem.innerHTML = window.NaotaLenh.vongHtml(roundInfo, busyNow);
	const button = elem.querySelector('.goal-round-stop');
	if (button)
		button.addEventListener('click', () => {
			if (window.NaotaLenh) window.NaotaLenh.dungMucTieu();
		});
	appendToChat(elem);
	stickToBottom(true);
	return elem;
}
// brain (tuỳ chọn): brain của HỘI THOẠI chứa tin này. Bỏ trống = brain đang chọn (tin mới).
// Truyền vào khi dựng lại tin CŨ, để ảnh trong tin phân giải theo đúng brain của nó thay vì
// brain đang chọn - nếu không thì mở hội thoại cũ ở brain khác là ảnh 404 rồi biến thành ô xám.
// plays the voice note of a reminder pushed into the open chat. A browser that blocks autoplay
// leaves the player in place to press.
function playReminder(target, rawText) {
	if (!target || !/NAOTA_VIEC:[^>]*"kind":\s*"reminder"/.test(rawText)) return;
	const item = target.querySelector('audio.nt-audio');
	if (!item) return;
	try {
		const prog = item.play();
		if (prog && prog.catch) prog.catch(function () {});
	} catch (err) {
		/* autoplay blocked */
	}
}
// (incoming-call.js): "Naota calls you at a set time". Answer = press the mic, and the call's first line asks
// Naota to read the reminder aloud. Already in a call: nothing rings, the message is in the chat.
let incomingOpener = '';
function takeIncomingOpener() {
	const str = incomingOpener;
	incomingOpener = '';
	return str;
}
function incomingFromReminder(rawText) {
	const incomingCall = window.NaotaIncomingCall;
	const each = incomingCall ? incomingCall.parse(rawText) : null;
	if (!each || handsFree) return false;
	incomingCall.show({
		title: each.title,
		t: window.t,
		onAnswer: () => {
			if (handsFree) return;
			const opener = incomingCall.script(each, window.t);
			if (callMode === 'live') {
				incomingOpener = opener;
				voiceBtn.click();
			} else {
				voiceBtn.click();
				if (handsFree) sendMessage(opener);
			}
		},
	});
	return true;
}
function addAssistantMessage(body2, timeMs, brainPath) {
	// Tin do việc nền đẩy về mang khối ẩn NAOTA_VIEC (chat-viec.js): bóc ra để vẽ thành THẺ việc
	// (icon trạng thái, tên việc, nút mở trang Việc) thay cho bong bóng chữ trơn.
	const taskInfo = window.NaotaViec ? window.NaotaViec.tach(body2) : { clean: body2, viec: null };
	// Thẻ mục tiêu (Resonance M4, chat-resonance.js): bóc khối NAOTA_RESONANCE rồi vẽ thẻ sống dưới bong bóng.
	const resonance = window.NaotaResonance
		? window.NaotaResonance.tach(taskInfo.clean)
		: { clean: taskInfo.clean, cards: [] };
	taskInfo.clean = resonance.clean;
	// the "Đã nhớ · Hoàn tác" line (chat-nho.js): a pushed message with a NAOTA_NHO block is drawn as that line.
	const noteInfo = window.NaotaNho ? window.NaotaNho.tach(taskInfo.clean) : { clean: taskInfo.clean, nho: null };
	taskInfo.clean = noteInfo.clean;
	// the "Đã tạo · Hoàn tác" line for schedules, loops, partners, workflows and skills (chat-doi.js).
	const reminderInfo = window.NaotaDoi ? window.NaotaDoi.tach(taskInfo.clean) : { clean: taskInfo.clean, doi: null };
	taskInfo.clean = reminderInfo.clean;
	const elem = document.createElement('div');
	elem.className = 'msg msg-naota';
	// Phiên bản ẢNH của tin này (xem markdownToHtml): tin cũ dựng lại dùng đúng mốc giờ của
	// nó nên tải lại trang vẫn trúng cache; tin mới mang mốc giờ mới nên ảnh vừa sửa luôn tải lại.
	elem.dataset.anhV = String(timeMs === undefined ? Date.now() : timeMs || '');
	elem.innerHTML =
		`<div class="bubble">${markdownToHtml(taskInfo.clean, brainPath, elem.dataset.anhV)}</div>` +
		actsHtml('naota', timeMs === undefined ? Date.now() : timeMs, !!lastUserText().trim());
	if (taskInfo.viec) window.NaotaViec.ve(elem, taskInfo.viec);
	for (const each of resonance.cards) window.NaotaResonance.ve(elem, each);
	if (noteInfo.nho) window.NaotaNho.ve(elem, noteInfo.nho);
	if (reminderInfo.doi) window.NaotaDoi.ve(elem, reminderInfo.doi);
	elem.dataset.md = taskInfo.clean || ''; // copy nội dung markdown, không chép marker việc nền
	appendToChat(elem);
	stickToBottom();
	return elem;
}
// Bong bóng LỖI. KHÔNG nhét icon vào appendNaotaMessage: hàm đó chạy nội dung qua
// markdownToHtml, mà bộ render escape HTML - thẻ <svg> sẽ hiện thành chữ, và chữ nào
// escape sẵn trước khi truyền vào thì bị escape lần hai (user đọc ra "&quot;" giữa
// câu log). Nên phần chữ đi đúng đường markdown như mọi tin khác, icon gắn riêng vào
// bong bóng bằng HTML thật.
function addErrorMessage(body2) {
	const elem = addAssistantMessage(body2);
	const bubbleEl = elem.querySelector('.bubble');
	if (bubbleEl)
		bubbleEl.insertAdjacentHTML('afterbegin', ic('triangle-alert', { cls: 'ic-warn' }) + ' ');
	return elem;
}
// Bong bóng trả lời của lệnh "/" hệ thống (chat-lenh.js). CỤC BỘ: không gửi cho model, không lưu
// vào hội thoại - đóng tab là hết, như dòng kết quả của một lệnh trong terminal. Không có hàng
// nút dưới bong bóng (gửi lại / sửa / copy) vì đó không phải một lượt trò chuyện.
function addCommandReply(markdownText) {
	const elem = document.createElement('div');
	elem.className = 'msg msg-naota msg-lenh';
	elem.innerHTML = `<div class="bubble">${markdownToHtml(String(markdownText || ''))}</div>`;
	elem.dataset.md = String(markdownText || '');
	appendToChat(elem);
	stickToBottom(true);
	return elem;
}
function makeStreamBubble() {
	const elem = document.createElement('div');
	elem.className = 'msg msg-naota';
	elem.dataset.anhV = String(Date.now()); // giữ nguyên suốt lượt stream: ảnh không nạp lại mỗi khung
	elem.innerHTML =
		`<div class="bubble"></div>` + actsHtml('naota', Date.now(), !!lastUserText().trim());
	appendToChat(elem);
	stickToBottom();
	return elem;
}
// anhV: "phiên bản" ảnh của bong bóng, gắn vào đường /files/raw của ảnh. Đã gặp:
// AI sửa ảnh rồi GHI ĐÈ đúng đường dẫn cũ thì khung chat vẫn hiện ảnh cũ tới khi tải lại
// trang, vì cùng một URL thì trình duyệt dùng lại ảnh đã nạp. Mỗi bong bóng một phiên bản là đủ:
// tin mới luôn tải ảnh mới, còn tin cũ giữ URL cũ nên không tải lại vô cớ.
function markdownToHtml(body2, brainPath, imageVersion) {
	// Render đầy đủ (markdown + tô màu code + artifact) nằm ở chat-render.js.
	if (typeof window.mdToHtml === 'function')
		return window.mdToHtml(body2, brainPath, imageVersion ? { anhV: String(imageVersion) } : undefined);
	// Fallback nếu chat-render.js chưa nạp: bộ render gọn cũ (không có artifact).
	const escapeText = (str) =>
		str
			.replace(/&/g, '&amp;')
			.replace(/</g, '&lt;')
			.replace(/>/g, '&gt;')
			.replace(/"/g, '&quot;')
			.replace(/'/g, '&#39;');
	const cleanHref = (other) => (/^(https?:\/\/|mailto:|\/)/i.test((other || '').trim()) ? other : '');
	// 1) Tách & giữ code block ```...``` ra placeholder để không bị xử lý nhầm
	const parts = [];
	body2 = body2.replace(/```(?:\w+)?\n?([\s\S]*?)```/g, (whole, errCode) => {
		parts.push(
			`<div class="code-wrap"><button class="code-copy" type="button">⧉ Copy</button><pre class="code-block">${escapeText(errCode.replace(/\n$/, ''))}</pre></div>`,
		);
		return ` B${parts.length - 1} `;
	});

	// 2) Bảng markdown |a|b| với dòng phân cách |---|
	body2 = body2.replace(/(^\|.+\|[ \t]*\n\|[ \t:|-]+\|[ \t]*\n(?:\|.*\|[ \t]*\n?)*)/gm, (table) => {
		const tableRows = table
			.trim()
			.split('\n')
			.filter((resp2) => resp2.trim());
		const splitCells = (resp2) =>
			resp2
				.replace(/^\||\|$/g, '')
				.split('|')
				.map((each) => each.trim());
		const headCells = splitCells(tableRows[0]);
		const payloadBody = tableRows.slice(2).map(splitCells);
		const headMarkup = headCells.map((each) => `<th>${escapeText(each)}</th>`).join('');
		const rowsMarkup = payloadBody.map((resp2) => `<tr>${resp2.map((each) => `<td>${escapeText(each)}</td>`).join('')}</tr>`).join('');
		return ` T${parts.push(`<table class="md-table"><thead><tr>${headMarkup}</tr></thead><tbody>${rowsMarkup}</tbody></table>`) - 1} `;
	});

	// 2b) Ảnh + link: giữ qua placeholder (NUL) để URL không bị escape. Đường dẫn vault -> /files/raw.
	const rawFileUrl = (prog) =>
		`/files/raw?brain=${encodeURIComponent(brainPath || currentBrainPath())}&path=${encodeURIComponent((prog || '').replace(/^\.?\//, ''))}`;
	const resolveImageSrc = (str) => {
		str = (str || '').trim();
		return /^(https?:|data:|blob:|\/)/i.test(str) ? str : rawFileUrl(str);
	};
	const imageTag = (entry, altText) => {
		const safeLink = cleanHref(entry);
		const imgMarkup = `<img class="chat-img" style="max-width:min(100%,440px);border-radius:8px;display:block;margin:6px 0;cursor:zoom-in" src="${escapeText(entry)}" alt="${escapeText(altText || '')}" loading="lazy">`;
		return safeLink ? `<a href="${escapeText(safeLink)}" target="_blank" rel="noopener">${imgMarkup}</a>` : imgMarkup;
	};
	body2 = body2.replace(
		/!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]/g,
		(whole, toolName2) => ` B${parts.push(imageTag(resolveImageSrc(toolName2.trim()), toolName2.trim())) - 1} `,
	);
	body2 = body2.replace(
		/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g,
		(whole, altText, source2) => ` B${parts.push(imageTag(resolveImageSrc(source2), altText)) - 1} `,
	);
	body2 = body2.replace(/\[([^\]]+)\]\(([^)\s]+)[^)]*\)/g, (whole, turn2, linkHref) => {
		linkHref = linkHref.trim();
		const entry = /^(https?:|mailto:)/i.test(linkHref) ? linkHref : resolveImageSrc(linkHref);
		return ` B${parts.push(`<a href="${escapeText(entry)}" target="_blank" rel="noopener">${escapeText(turn2)}</a>`) - 1} `;
	});

	// 3) Phần còn lại: escape rồi áp inline + list + heading
	let markup = escapeText(body2)
		.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
		.replace(/`(.+?)`/g, '<code>$1</code>')
		.replace(/^#{2,6} (.+)$/gm, '<h3>$1</h3>')
		.replace(/^\s*[-*] (.+)$/gm, '<li>$1</li>')
		.replace(/^\s*\d+[.)] (.+)$/gm, '<li>$1</li>')
		.replace(/(<li>[\s\S]*?<\/li>\n?)+/g, (msg) => `<ul>${msg}</ul>`)
		.replace(/\n{2,}/g, '<br><br>')
		.replace(/\n/g, '<br>');

	// 4) Trả lại các block/table đã giữ
	markup = markup.replace(/ [BT](\d+) (?:<br>)?/g, (whole, idx) => parts[+idx]);
	return markup;
}
function escapeHtml(turn2) {
	return turn2
		.replace(/&/g, '&amp;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;')
		.replace(/"/g, '&quot;')
		.replace(/'/g, '&#39;');
}
// ---- Chip hoạt động trong transcript (thay #toolBar cũ nằm ngoài #chatArea nên
//      biến mất khi phóng to chat). Chip là 1 "bong bóng" 3 chấm nhún + dòng trạng thái
//      + đồng hồ đếm giây, luôn nằm CUỐI khung chat, đi theo cả chế độ zoom. ----
let activityNode = null,
	activityStart = 0,
	activityTick = null;
// Thời lượng đọc được cho task dài: "45s" → "1m 56s" → "1h 30m 40s". Đã gặp:
// việc nền chạy hàng chục phút mà đồng hồ đếm "1856s" thì không ai nhẩm ra là bao lâu.
function formatElapsed(str) {
	if (str < 60) return str + 's';
	const hours = Math.floor(str / 3600),
		msg = Math.floor((str % 3600) / 60),
		secs = str % 60;
	return (hours ? hours + 'h ' + msg + 'm ' : msg + 'm ') + secs + 's';
}
// Chip hoạt động cuối khung chat. THAM SỐ LÀ HTML, không phải chữ thuần: nhiều chỗ
// gọi kèm icon (Icons.msg) nên textContent sẽ in nguyên thẻ <svg ...> ra màn hình.
// Chữ từ server BẮT BUỘC đi qua escapeHtml trước khi truyền vào đây.
function showActivity(markup) {
	if (!activityNode) {
		activityNode = document.createElement('div');
		activityNode.className = 'msg msg-activity';
		activityNode.innerHTML =
			'<div class="act-bubble"><span class="act-dots"><i></i><i></i><i></i></span>' +
			'<span class="act-text"></span><span class="act-time"></span></div>';
		activityStart = Date.now();
		activityTick = setInterval(() => {
			if (!activityNode) return;
			const str = Math.floor((Date.now() - activityStart) / 1000);
			// 3s đầu khỏi hiện số cho đỡ rối; câu chậm (CLI/MCP) thì thấy rõ đã đợi bao lâu
			activityNode.querySelector('.act-time').textContent = str >= 3 ? formatElapsed(str) : '';
		}, 1000);
	}
	activityNode.querySelector('.act-text').innerHTML = markup || window.t('app.act_processing');
	appendToChat(activityNode); // re-append → luôn dưới cùng (kể cả dưới bubble đang stream)
	stickToBottom();
}
// Khoi tien trinh cua MOT luot: danh sach cong cu da goi, nam ngay tren bong bong tra loi.
// Khac chip o tren: chip chi co mot dong (buoc moi ghi de buoc cu, het luot la xoa), con khoi
// nay GIU lai du buoc va song qua F5. Luot khong goi cong cu nao thi khong dung khoi nao.
function drawSteps(turn2, isRunning) {
	if (!turn2 || !window.NaotaSteps || !window.NaotaSteps.tomTat(turn2.buoc).hien) return null;
	const isNew = !turn2.buocEl;
	turn2.buocEl = window.NaotaSteps.ve(turn2.buocEl, turn2.buoc, isRunning);
	if (isNew) {
		appendToChat(turn2.buocEl);
		stickToBottom();
	}
	return turn2.buocEl;
}
function clearActivity() {
	if (activityTick) {
		clearInterval(activityTick);
		activityTick = null;
	}
	if (activityNode && activityNode.parentNode) activityNode.parentNode.removeChild(activityNode);
	activityNode = null;
}
// the socket came back (the phone had switched apps) and the open chat's turn is still running on the server.
// The "connection lost" note had taken the activity chip and went away with it, and frames sent meanwhile never
// arrived, so the chat showed no sign of life until the answer landed and looked stopped. Draw the turn again: its
// chip, and the text the server has so far (from `hello`) in its bubble.
function repaintRunningTurn() {
	const sessionId = activeSid,
		turn2 = sessionId ? turns[sessionId] : null;
	if (!turn2 || !turn2.running) return;
	if (turn2.text) {
		if (!(turn2.bubble && turn2.bubble.isConnected)) turn2.bubble = makeStreamBubble();
		turn2.bubble.dataset.md = turn2.text;
		if (!followActive())
			turn2.bubble.querySelector('.bubble').innerHTML = markdownToHtml(
				turn2.text,
				undefined,
				turn2.bubble.dataset.anhV,
			);
	}
	if (!activityNode)
		showActivity(
			turn2.text ? Icons.msg('pen-line', window.t('app.act_writing')) : window.t('app.act_thinking'),
		);
	else appendToChat(activityNode); // keep the chip under the bubble
	stickToBottom();
}
function markBusy(str) {
	isBusyTurn = str;
	sendBtn.disabled = str || sendBtn.dataset.wsLock === '1';
}
// workspace.js calls this after changing its lock, so send ends up disabled for the right reason.
window.NaotaSyncActiveUI = syncBusyUi;
// composer-dictate.js reports a mic problem with the same passing note.
window.NaotaNoteFlash = flashNote;
// the box is emptied or filled from many places (send, restore after a dropped connection, slash menu,
// "ask again"...). Watching the value itself keeps the voice chat / send button right without touching each one.
(function () {
	if (typeof HTMLTextAreaElement === 'undefined' || !(chatInput instanceof HTMLTextAreaElement))
		return;
	const obj = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value');
	if (!obj || !obj.get || !obj.set) return;
	Object.defineProperty(chatInput, 'value', {
		configurable: true,
		get() {
			return obj.get.call(this);
		},
		set(val2) {
			obj.set.call(this, val2);
			try {
				refreshStopBtn();
			} catch (err) {}
		},
	});
})();
try {
	refreshStopBtn();
} catch (err) {} // first paint: an empty box shows voice chat, not send

// ============================================
// Cuộn thông minh: chỉ tự cuộn khi user đang ở đáy; đang đọc lại phía trên thì
// KHÔNG giật xuống - hiện nút "↓ Tin mới" (sticky trong khung chat) để nhảy xuống.
// Nút được chèn lazy khi có tin đầu tiên → .transcript:empty::after vẫn hoạt động.
// The logic (follow only at the end, the jump button and its "New messages" look, holding the follow while the mouse
// is on a message) lives in chat-scroll.js, shared with the Team chat.
// ============================================
const newMsgBtn = document.createElement('button');
newMsgBtn.id = 'newMsgBtn';
newMsgBtn.type = 'button';

// _neoChenCu: lúc CHÈN NGƯỢC tin cũ (cuộn lên tải tiếp), mọi bong bóng dựng ra phải nằm
// TRƯỚC tin cũ nhất đang hiện chứ không phải cuối khung. Đặt cái neo ở đây thay vì thêm
// tham số cho appendUserMessage/appendNaotaMessage: hai hàm đó được gọi từ cả chục chỗ, thêm
// tham số là mười chỗ phải nhớ truyền đúng.
let olderAnchor = null,
	insertingOlder = false,
	buildingBatch = false;
function appendToChat(target) {
	// Performance: a bubble put in while a whole chat is built (opening it from History, F5) or while older
	// messages load above does not play the fade-in. 30-60 bubbles animating at once each became their own compositor
	// layer: traced at ~660 ms of layer work per chat switch on a 4x slowed CPU, more than layout and paint together.
	// A message that arrives live still fades in.
	if ((buildingBatch || insertingOlder) && target && target.classList) target.classList.add('msg-tinh');
	if (newMsgBtn.parentNode !== chatArea) chatArea.appendChild(newMsgBtn);
	chatArea.insertBefore(target, olderAnchor || newMsgBtn);
}
// Ngưỡng 90px: coi như "đang ở đáy" nên vẫn tự cuộn theo tin mới, và không hiện nút. Đang chèn ngược tin cũ
// (_dangChenCu): appendUserMessage/appendNaotaMessage vẫn gọi scrollBottom theo thói quen, mà cuộn xuống đáy lúc này
// là quăng người đọc khỏi chỗ họ đang đứng, nên chat-scroll.js không cuộn khi suspended() đúng.
// _dangDungLoat: a whole chat is being built at once (opening it, F5). Each bubble used to scroll to the
// bottom as it went in, and each of those scrolls made the browser lay out the whole chat again: 30 messages, 30
// layouts. Profiled on a 30-message chat that was 90% of the time to open it. The builder scrolls once at the end.
// Performance: Alpine watches the whole page and walks every node added anywhere, looking for x- directives.
// Chat bubbles never carry one (they are built by hand here), yet opening a 30-message chat paid ~80 ms of that walk on a
// 4x slowed CPU. Alpine skips mutations whose target carries this flag (its own documented escape hatch), so bubbles
// going in or out of the chat area are no longer walked.
chatArea._x_ignoreMutationObserver = true;
// The flag above covers bubbles added to the chat area itself; what is written INTO a bubble after it went in is still
// walked. Building a whole chat (or a page of older messages) runs inside Alpine.mutateDom, which pauses the watcher for
// that synchronous call. No x- directive is ever built here, so nothing is missed.
function outsideAlpine(callback) {
	const alpineLib = window.Alpine;
	return alpineLib && typeof alpineLib.mutateDom === 'function' ? alpineLib.mutateDom(callback) : callback();
}
const scrollCtl = window.NaotaChatScroll.attach(chatArea, {
	button: newMsgBtn,
	msg: '.msg',
	hold: '.msg-acts:hover, .jr-chat:hover',
	near: 90,
	suspended: () => insertingOlder || buildingBatch,
});
function stickToBottom(forced) {
	scrollCtl.toBottom(forced);
}

// Chữ stream về từng mẩu vài ký tự. Trước đây
// MỖI mẩu dựng lại markdown của CẢ câu trả lời, thay innerHTML rồi cuộn: bài 8.000 ký tự là khoảng 2.700 lần, đo riêng
// phần dựng chuỗi đã 1,6 giây CPU, cộng trình duyệt vẽ lại thì máy yếu đứng hình.
// Giờ vẽ ngay mẩu đầu, sau đó gom: tối đa một lần mỗi 60-300 ms tuỳ độ dài bài. Chữ vẫn chảy đều, máy nhẹ hơn hàng trăm lần.
const streamPaintDelay = (num) => (num < 2000 ? 60 : num < 8000 ? 150 : 300);
// 2026-11-10: and only the part still being written. Blocks that are finished (NaotaStreamCut in chat-render.js) are
// rendered ONCE and stay in the bubble; each flush replaces just the nodes after a marker comment. Before, every flush
// parsed the whole answer and rebuilt the whole bubble, so the browser laid out 20,000 characters again each time
// (throttled phone: 43 long tasks for one long answer, none with this). The final `response` render still replaces
// the bubble with one full render, so what stays on screen is exactly what it was before.
function fragmentFromHtml(markup) {
	const resp2 = document.createRange();
	resp2.selectNodeContents(document.body);
	return resp2.createContextualFragment(markup);
}
function paintStreamNow(turn2) {
	turn2._veLuc = Date.now();
	if (!turn2.bubble) return;
	const node = turn2.bubble.querySelector('.bubble');
	if (!node) return;
	const body2 = turn2.text || '',
		imageVersion = turn2.bubble.dataset.anhV;
	const findCut = typeof window !== 'undefined' ? window.NaotaStreamCut : null;
	if (typeof findCut !== 'function') {
		// chat-render.js not loaded: the old whole-bubble render
		node.innerHTML = markdownToHtml(body2, undefined, imageVersion);
		if (turn2.bubble.isConnected) stickToBottom();
		return;
	}
	let state2 = node._ntStream;
	// Start over when the bubble was redrawn by someone else (the marker is gone) or the text is not the settled text
	// plus more (a new turn reusing the bubble, a rewrite).
	if (!state2 || state2.mark.parentNode !== node || body2.length < state2.len || body2.slice(0, state2.len) !== state2.src) {
		node.textContent = '';
		state2 = node._ntStream = { len: 0, src: '', mark: document.createComment('nt-stream-tail') };
		node.appendChild(state2.mark);
	}
	const cutPoint = findCut(body2, state2.len);
	if (cutPoint > state2.len) {
		node.insertBefore(
			fragmentFromHtml(markdownToHtml(body2.slice(state2.len, cutPoint), undefined, imageVersion)),
			state2.mark,
		);
		state2.len = cutPoint;
		state2.src = body2.slice(0, cutPoint);
	}
	while (state2.mark.nextSibling) node.removeChild(state2.mark.nextSibling);
	const rest = body2.slice(state2.len);
	if (rest.trim()) node.appendChild(fragmentFromHtml(markdownToHtml(rest, undefined, imageVersion)));
	if (turn2.bubble.isConnected) stickToBottom();
}
function scheduleStreamPaint(turn2) {
	if (!turn2 || turn2._veHen) return;
	const waitMs = streamPaintDelay((turn2.text || '').length) - (Date.now() - (turn2._veLuc || 0));
	if (waitMs <= 0) {
		paintStreamNow(turn2);
		return;
	}
	turn2._veHen = setTimeout(() => {
		turn2._veHen = 0;
		paintStreamNow(turn2);
	}, waitMs);
}
function cancelStreamPaint(turn2) {
	if (turn2 && turn2._veHen) {
		clearTimeout(turn2._veHen);
		turn2._veHen = 0;
	}
}

// ============================================
// Copy code block / copy tin nhắn / xem thêm tin dài - event delegation
// (bubble re-render liên tục khi stream nên KHÔNG gắn handler từng nút)
// ============================================
// Shared with the Team chat and the code block Copy button (chat-acts.js): clipboard API, textarea fallback on plain HTTP.
function copyText(str) {
	return window.NaotaActs.copy(str);
}
function showCopied(button, labelText) {
	const prevTurn = button.textContent;
	button.innerHTML = ic('check', { cls: 'ic-ok' }) + ' ' + window.t('app.copied');
	setTimeout(() => {
		button.textContent = labelText || prevTurn;
	}, 1200);
}
// Bấm một nút trong hàng .msg-acts. Tua lại lấy chữ GỐC của tin người dùng (dataset.text)
// chứ không đọc lại DOM, vì tin dài đang thu gọn và tin Naota đã thành HTML.
function handleMsgAction(button) {
	const msgNode = button.closest('.msg');
	if (!msgNode) return;
	const action = button.dataset.act;
	if (action === 'quote') {
		// Bôi đen một đoạn TRONG tin này thì trích đúng đoạn đó; không thì trích cả tin. Tin Naota lấy
		// markdown gốc (dataset.md), không lấy chữ đã vẽ, để đoạn trích còn nguyên đậm, danh sách, link.
		const selected = window.NaotaActs.selectedIn(msgNode);
		const node = msgNode.querySelector('.bubble');
		const roleLabel = msgNode.classList.contains('msg-naota')
			? window.NaotaVisibleMarkdown(msgNode.dataset.md || (node ? node.innerText : ''))
			: window.NaotaQuote
				? window.NaotaQuote.tach(msgNode.dataset.text || (node ? node.innerText : '')).rest
				: msgNode.dataset.text || '';
		const body2 = (selected || roleLabel || '').trim();
		if (!body2) return;
		quoteDraft = { text: body2 };
		drawChips();
		try {
			chatInput.focus();
		} catch (err) {}
		return;
	}
	if (action === 'copy') {
		const node = msgNode.querySelector('.bubble');
		// Tin Naota giữ markdown gốc trong dataset.md: copy bản đó để bài viết dán sang
		// CMS/website còn nguyên heading, đậm, link, bảng. Metadata ẩn chỉ có ở tin Naota;
		// chữ người dùng phải giữ nguyên, kể cả khi họ thật sự gõ cú pháp HTML comment.
		if (node) {
			const copyValue = msgNode.classList.contains('msg-naota')
				? window.NaotaVisibleMarkdown(msgNode.dataset.md || node.innerText)
				: msgNode.dataset.text || node.innerText;
			copyText(copyValue).then(() => showCopied(button, '⧉'));
		}
		return;
	}
	if (action === 'pin') {
		doiGhim(msgNode, button);
		return;
	}
	if (action === 'speak') {
		readAloud(msgNode, button);
		return;
	}
	// Chi tin NGUOI DUNG mang nut tua lai, nen chu goc luon nam ngay tren chinh no.
	// Truoc day con mot nhanh nguoc len tim tin nguoi dung gan nhat - do la duong cua nut "tra
	// loi lai cau hoi phia tren" o tin Naota, da bo.
	const body2 = msgNode.dataset.text || '';
	if (!body2) return;
	if (action === 'rewind') rewindFrom(msgNode, body2);
}
// pin an answer into the chat's table of contents (the marks rail lists pinned answers among the questions).
// The bubble carries data-pinned="1"; the convo entry keeps `pinned` so a reload from local storage still shows it.
// A pin changes an attribute, not the chat's children, so the rail is told with a "nt-pins" event on #chatArea.
function setPinned(msgNode, enabled) {
	if (!msgNode) return;
	if (enabled) msgNode.dataset.pinned = '1';
	else delete msgNode.dataset.pinned;
	const node = msgNode.querySelector('.msg-act[data-act="pin"]');
	if (node) {
		node.classList.toggle('on', !!enabled);
		node.title = window.t(enabled ? 'cact.unpin' : 'cact.pin');
	}
	try {
		chatArea.dispatchEvent(new CustomEvent('nt-pins'));
	} catch (err) {}
}
async function doiGhim(msgNode, button) {
	const msgId = msgNode.dataset.mid,
		sessionId = msgNode.dataset.sid || activeSid;
	if (!msgId || !sessionId || button.disabled) return;
	const enabled = msgNode.dataset.pinned !== '1';
	setPinned(msgNode, enabled); // show it at once; put it back if the server says no
	button.disabled = true;
	let passed = false,
		errorText = '';
	try {
		const resp2 = await fetch(
			`/sessions/${encodeURIComponent(sessionId)}/messages/${encodeURIComponent(msgId)}/pin`,
			{
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ pinned: enabled }),
			},
		);
		const obj = await resp2.json().catch(() => ({}));
		passed = resp2.ok && obj.ok;
		errorText = obj.error || '';
	} catch (err) {
		errorText = String(err);
	}
	button.disabled = false;
	if (!passed) {
		setPinned(msgNode, !enabled);
		alert(errorText || window.t('cact.pin_failed'));
		return;
	}
	const record =
		(msgNode._jr && msgNode._jr.entry) ||
		chatLog.find((other) => other && other.role === 'naota' && String(other.mid) === String(msgId));
	if (record) {
		record.pinned = enabled;
		saveSession();
	}
	// The pin bar above the chat (chat-pins.js) reads the list again once the server has it.
	try {
		chatArea.dispatchEvent(new CustomEvent('nt-pins-saved'));
	} catch (err) {}
}
// What the pin bar above the chat (chat-pins.js) needs from here:
// the open chat, its older messages (a tap on a pin not loaded yet pages back to it) and the pin mark on a bubble when
// the bar unpins or moves a pin.
window.NaotaChatPinHost = {
	sid: () => activeSid,
	hasOlder: () => !!(oldestMsgEl && oldestMsgEl.con && oldestMsgEl.sid === activeSid),
	busy: () => !!(oldestMsgEl && oldestMsgEl.dangTai),
	loadOlder: () => loadEarlierMsgs(),
	mark(msgId, enabled) {
		const target = [...chatArea.querySelectorAll('.msg-naota[data-mid]')].find(
			(other) => String(other.dataset.mid) === String(msgId),
		);
		if (target) setPinned(target, enabled);
		const record =
			(target && target._jr && target._jr.entry) ||
			chatLog.find((other) => other && other.role === 'naota' && String(other.mid) === String(msgId));
		if (record) {
			record.pinned = enabled;
			saveSession();
		}
	},
};
// read one answer aloud, whatever the "read answers aloud" setting says (force). Pressing again while it is
// still reading stops it. The button shows a stop square while that answer is being read.
let readingMsg = null;
function readAloud(msgNode, button) {
	// Same answer pressed again = stop, even before the first audio has arrived (isSpeaking() is still false then).
	const readingThis = !!(readingMsg && readingMsg.el === msgNode);
	voice.stopSpeaking();
	if (readingMsg) {
		clearInterval(readingMsg.hen);
		drawReadBtn(readingMsg.btn, false);
		readingMsg = null;
	}
	if (readingThis) return;
	const node = msgNode.querySelector('.bubble');
	const body2 = window.NaotaVisibleMarkdown(msgNode.dataset.md || (node ? node.innerText : '')).trim();
	if (!body2) return;
	voice.speak(body2, { force: true });
	drawReadBtn(button, true);
	const owner = { el: msgNode, btn: button };
	// Watch for the end: the voice queue has no per-request callback, so poll it. A grace period covers the moment
	// before the first audio starts, when isSpeaking() is still false.
	const startedAt = Date.now();
	owner.hen = setInterval(() => {
		if (Date.now() - startedAt < 4000 || voice.isSpeaking()) return;
		clearInterval(owner.hen);
		drawReadBtn(button, false);
		if (readingMsg === owner) readingMsg = null;
	}, 500);
	readingMsg = owner;
}
function drawReadBtn(button, enabled) {
	if (!button) return;
	button.classList.toggle('on', !!enabled);
	button.title = window.t(enabled ? 'cact.stop_speak' : 'cact.speak');
	button.innerHTML = ic(enabled ? 'square' : 'volume-2');
}
// Put a question back in the composer, NOT sent, so it can be edited first.
function putInComposer(body2) {
	chatInput.value = body2;
	chatInput.style.height = 'auto';
	chatInput.style.height = Math.min(chatInput.scrollHeight, 200) + 'px';
	try {
		chatInput.focus();
		chatInput.setSelectionRange(body2.length, body2.length);
	} catch (err) {}
}
// Rewind. Delete this question and everything after it on the server (the engines'
// threads too), redraw the chat from what is left, and put the question back in the composer: the conversation goes
// on from there. It replaces "Send again" and "Edit": sending the restored question unchanged is the old resend.
// Deleting cannot be undone, so it asks first, and it waits while Naota is answering (Stop first).
async function rewindFrom(msgNode, body2) {
	if (isBusyTurn) {
		alert(window.t('cact.rewind_busy'));
		return;
	}
	const sessionId = activeSid;
	if (!sessionId) {
		putInComposer(body2);
		return;
	}
	if (!confirm(window.t('cact.rewind_confirm'))) return;
	// The bubble knows only the text, so the server finds the question by it, counted from the end: nth = how many
	// later questions carry the same text.
	const after = [...chatArea.querySelectorAll('.msg-user')];
	const nthIdx = after
		.slice(after.indexOf(msgNode) + 1)
		.filter((target) => (target.dataset.text || '') === body2).length;
	const form = new FormData();
	form.append('text', body2);
	form.append('nth', String(nthIdx));
	let obj = null;
	try {
		const resp2 = await fetch(`/sessions/${encodeURIComponent(sessionId)}/rewind`, {
			method: 'POST',
			body: form,
		});
		obj = await resp2.json();
	} catch (err) {
		obj = { error: String((err && err.message) || err) };
	}
	if (!obj || !obj.ok) {
		alert(
			obj && obj.ly_do === 'dang_chay'
				? window.t('cact.rewind_busy')
				: window.t('cact.rewind_fail') + ((obj && obj.error) || ''),
		);
		return;
	}
	if (activeSid === sessionId) await loadSession(sessionId);
	putInComposer(body2);
}
chatArea.addEventListener('click', (ev) => {
	const turn2 = ev.target;
	const actionBtn = turn2.closest && turn2.closest('.msg-act');
	if (actionBtn) {
		handleMsgAction(actionBtn);
		return;
	}
	const quotedEl = turn2.closest && turn2.closest('.msg-user .uquote');
	if (quotedEl) {
		scrollToQuoted(quotedEl);
		return;
	}
	// The code block Copy button (chat-render.js) and "Show more" on a long message (chat-acts.js) are handled on the
	// document, so they work in every chat container.
});
// Owner, 2026-11-14: a tap on the quote at the top of a sent message scrolls back to the exact words it quotes in the
// answer above and marks them for a moment (quote-jump.js). Not on screen any more: older pages load until it is.
function scrollToQuoted(quoteEl) {
	const quoteJump = window.NaotaQuoteJump;
	const msgNode = quoteEl.closest('.msg');
	if (!quoteJump || !msgNode || quoteJump.selecting(quoteEl)) return;
	const quoteText = window.NaotaQuote ? window.NaotaQuote.tach(msgNode.dataset.text || '').quote : '';
	quoteJump.go({
		quote: quoteText || quoteEl.textContent,
		candidates: () => quoteJump.before(chatArea.querySelectorAll('.msg'), msgNode),
		skip: '.uquote',
		scroller: chatArea,
		beforeScroll: () => scrollCtl.setStuck(false),
		loadOlder: fetchOlderPage,
		flashClass: 'quote-flash',
	});
}
// One more page of older messages: true when some were added. A page already on its way (the list reached the top by
// itself): give it a moment, then look again.
async function fetchOlderPage() {
	const state2 = oldestMsgEl;
	if (!state2 || !state2.con || state2.sid !== activeSid) return false;
	if (state2.dangTai) {
		await new Promise((resp2) => setTimeout(resp2, 500));
		return true;
	}
	const num = chatArea.querySelectorAll('.msg').length;
	await loadEarlierMsgs();
	return chatArea.querySelectorAll('.msg').length > num;
}
// The quote is a span with role="button": Enter and Space work on it like on a real button.
chatArea.addEventListener('keydown', (ev) => {
	if (ev.key !== 'Enter' && ev.key !== ' ') return;
	const quotedEl = ev.target.closest && ev.target.closest('.msg-user .uquote');
	if (!quotedEl) return;
	ev.preventDefault();
	scrollToQuoted(quotedEl);
});
// Điện thoại không có hover: chạm vào tin để bật/tắt hàng nút của đúng tin đó.
chatArea.addEventListener('click', (ev) => {
	try {
		if (!window.matchMedia('(hover: none)').matches) return;
	} catch (failure) {
		return;
	}
	if (!ev.target.closest) return;
	if (ev.target.closest('.msg-acts')) return; // bấm chính nút thì đừng đóng hàng nút
	if (ev.target.closest('.uquote')) return; // a tap on the quote scrolls back to its source, it is not this toggle
	if (ev.target.closest('.jr-chat')) return; // hàng reaction (T2) tự lo nút của nó
	const msgNode = ev.target.closest('.msg');
	chatArea.querySelectorAll('.msg.acts-on').forEach((msg) => {
		if (msg !== msgNode) msg.classList.remove('acts-on');
	});
	if (msgNode) msgNode.classList.toggle('acts-on');
});
// Sáu reaction trên câu trả lời (T2, chat-reactions.js): bấm, đổi, bỏ, nhấn giữ trên điện thoại. Đổi reaction thì
// lưu lại convo để F5 còn đúng.
try {
	if (window.NaotaChatReactions)
		window.NaotaChatReactions.init({
			root: chatArea,
			brain: currentBrainPath,
			onChange: saveSession,
		});
} catch (err) {}
function shortToolLabel(tool) {
	const rawText = String(tool || '').trim();
	let labelText = rawText || 'Tool',
		category = 'Tool';
	// CLI đôi khi gửi NGUYÊN câu lệnh đang chạy thay vì tên tool. Không đưa command/path dài
	// lên status bar: vừa rối, vừa làm min-content nới cả layout.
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

// ============================================
// Knowledge graph (2D canvas)
// ============================================
const graphStats = document.getElementById('graphStats');
// Node / link counts, shown in the graph's top-left corner. The last numbers
// are kept so the text can be redrawn when the i18n dictionary arrives: on a freshly updated machine the graph often
// loads BEFORE the dictionary, t() then returns the bare key (`app.graph_stats`) and it would stay stuck there.
// An error (models.err) is an already joined string, so it is not kept.
let lastGraphStats = null;
function drawGraphStats(num, linkCount) {
	lastGraphStats = { n: num, l: linkCount };
	graphStats.textContent = window.t('app.graph_stats', { n: num, l: linkCount });
}
window.addEventListener('naota:i18n', () => {
	if (lastGraphStats) graphStats.textContent = window.t('app.graph_stats', lastGraphStats);
});
const graphSource = document.getElementById('graphSource');
let graphInstance = null;

let lib2dLoading = null;
function load2dLibrary() {
	// force-graph + d3-force, self-hosted và không dùng WebGL
	if (window.ForceGraph) return Promise.resolve();
	if (lib2dLoading) return lib2dLoading;
	lib2dLoading = new Promise((done) => {
		const str = document.createElement('script');
		// self-host: unpkg đo được ~0.7s trên đường boot. `?v=` (2026-11-10): the release is in the file name, so the
		// browser may keep it for good; without the key every start asked the server again before drawing the graph.
		str.src = '/static/vendor/force-graph-1.51.4.min.js?v=1.51.4';
		str.onload = done;
		str.onerror = done;
		document.head.appendChild(str);
	});
	return lib2dLoading;
}

async function startGraph() {
	const canvas2d = document.getElementById('graph2d');
	if (canvas2d) canvas2d.style.display = 'block'; // "" sẽ rơi về CSS #graph2d{display:none} → bị ẩn
	await load2dLibrary();
	if (!window.ForceGraph) {
		graphStats.innerHTML =
			ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.graph_lib_err');
		return;
	}
	graphInstance = new NaotaGraph(canvas2d); // resize() gọi bên trong load()
	await rebuildGraph();
	// mở app thẳng vào một trang quản lý (trang nhớ từ lần trước) thì console.js đã hỏi "có nên chạy đồ thị không"
	// TRƯỚC khi đồ thị kịp dựng, nên đồ thị cứ vẽ 60 khung/giây sau lưng trang đó. Hỏi lại khi nó đã có.
	try {
		if (window.NaotaRecomputeGraph) window.NaotaRecomputeGraph();
	} catch (err) {}
}

// The brain graph is built when the home screen is FIRST IN VIEW, not at every start (2026-11-12). Opening the app on
// Chat or Partners (the page remembered from the last visit) used to download the whole graph, load the graph library
// and run its warm-up physics on the main thread for a screen nobody was looking at. Measured with 2,600 notes: a
// 770 KB answer and one 255 ms block on a desktop, about a second on a phone, on every start. console.js tells which
// page the app opened on (NaotaCockpit.firstPage) and calls veManChinh() on every later visit to the home screen.
let graphBuildPromise = null;
function graphReady() {
	if (!graphBuildPromise)
		graphBuildPromise = startGraph().then(watchGraph).catch(watchGraph);
	return graphBuildPromise;
}
// Safety net: console.js never reported the first page (a script error there) and the home screen is in view.
function graphIfHome() {
	if (!graphBuildPromise && mainPaneOpen()) graphReady();
}

// Click node trong graph → Naota mở & thao tác note đó trong vault
window.onGraphNodeClick = (graphNode) => {
	if (!graphNode || !graphNode.path) return;
	const relInBrain = (graphNode.path || '').split('/').slice(1).join('/') || graphNode.path; // bỏ đoạn gốc → path tương đối brain
	if (typeof window.NaotaOpenNote === 'function')
		window.NaotaOpenNote(relInBrain); // mở editor cây (WYSIWYG + công cụ)
	else showNodePopup(graphNode); // dự phòng nếu editor cây chưa sẵn
};

// ============================================
// Popup đọc / sửa 1 node của graph. Node.path = "<tên thư mục gốc>/<đường dẫn>"; bỏ đoạn gốc
// để hợp path tương đối của /files. Đọc qua /files/read, lưu qua /files/write (như trang Tệp tin).
// ============================================
let nodeModalEl = null;
function nodeModalOnce() {
	if (nodeModalEl) return nodeModalEl;
	const styleText = `
    .node-modal{position:fixed;inset:0;z-index:600;display:none;align-items:center;justify-content:center;background:var(--scrim);backdrop-filter:blur(3px);padding:24px}
    .node-modal.open{display:flex}
    .node-card{width:min(820px,94vw);max-height:88vh;display:flex;flex-direction:column;background:var(--panel-solid);border:1px solid var(--border);border-radius:14px;box-shadow:0 24px 70px rgba(0,0,0,.6);overflow:hidden}
    .node-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 14px;border-bottom:1px solid var(--border)}
    .node-title{font-family:var(--font);font-weight:700;font-size:16px;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .node-actions{display:flex;align-items:center;gap:6px;flex:none}
    .nm-btn{background:var(--surface-2);border:1px solid var(--border);color:var(--text2);border-radius:8px;padding:5px 11px;cursor:pointer;font-size:13px;text-decoration:none;display:inline-block;white-space:nowrap}
    .nm-btn:hover{color:var(--accent-ink);border-color:var(--accent)}
    .node-path{padding:6px 14px;font-size:12px;color:var(--text3);border-bottom:1px solid var(--border);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .node-body{flex:1 1 auto;min-height:0;display:flex}
    .node-body textarea{width:100%;min-height:56vh;flex:1;background:var(--field-bg);color:var(--text);border:none;outline:none;padding:14px;font:14px/1.6 ui-monospace,Consolas,monospace;resize:none}
    .node-msg{padding:22px;color:var(--text2);font-size:15px;line-height:1.6}`;
	const state2 = document.createElement('style');
	state2.textContent = styleText;
	document.head.appendChild(state2);
	const msg = document.createElement('div');
	msg.className = 'node-modal';
	msg.id = 'nodeModal';
	msg.innerHTML =
		'<div class="node-card">' +
		'<div class="node-head">' +
		'<span class="node-title" id="nodeTitle"></span>' +
		'<span class="node-actions">' +
		'<a class="nm-btn" id="nodeOpenTab" target="_blank" rel="noopener">↗ ' +
		window.t('app.new_tab') +
		'</a>' +
		'<button class="nm-btn" id="nodeSave" type="button">' +
		ic('save') +
		' ' +
		window.t('common.save') +
		'</button>' +
		'<button class="nm-btn" id="nodeCloseBtn" type="button">' +
		ic('x') +
		'</button>' +
		'</span>' +
		'</div>' +
		'<div class="node-path" id="nodePath"></div>' +
		'<div class="node-body" id="nodeBody"></div>' +
		'</div>';
	document.body.appendChild(msg);
	msg.addEventListener('click', (ev) => {
		if (ev.target === msg) hideNodePopup();
	});
	msg.querySelector('#nodeCloseBtn').addEventListener('click', hideNodePopup);
	nodeModalEl = msg;
	return msg;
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
	const payloadBody = msg.querySelector('#nodeBody');
	const saveButton = msg.querySelector('#nodeSave');
	saveButton.style.display = 'none';
	payloadBody.innerHTML = `<div class="node-msg">${window.t('models.opening')}</div>`;
	msg.classList.add('open');
	let obj = {};
	try {
		obj = await (
			await fetch(`/files/read?brain=${encodeURIComponent(brainPath)}&path=${encodeURIComponent(relPath)}`)
		).json();
	} catch (err) {
		payloadBody.innerHTML = `<div class="node-msg">${window.t('app.file_open_err')} ${escapeHtml(String((err && err.message) || err))}</div>`;
		return;
	}
	if (!obj || obj.error || obj.editable === false) {
		payloadBody.innerHTML = `<div class="node-msg">${escapeHtml((obj && obj.error) || window.t('app.file_not_editable'))} · <a href="${fileUrl}" target="_blank" style="color:var(--accent-ink)">${window.t('app.open_in_new_tab')}</a></div>`;
		return;
	}
	payloadBody.innerHTML = '<textarea id="nodeText" spellcheck="false"></textarea>';
	payloadBody.querySelector('#nodeText').value = obj.content || '';
	saveButton.style.display = '';
	saveButton.innerHTML = ic('save') + ' ' + window.t('common.save');
	saveButton.onclick = async () => {
		saveButton.textContent = window.t('settings.saving');
		const form = new FormData();
		form.append('brain', brainPath);
		form.append('path', relPath);
		form.append('content', payloadBody.querySelector('#nodeText').value);
		let resp2 = {};
		try {
			resp2 = await (await fetch('/files/write', { method: 'POST', body: form })).json();
		} catch (err) {
			resp2 = { error: (err && err.message) || window.t('app.err_low') };
		}
		saveButton.innerHTML =
			resp2 && resp2.ok
				? ic('check', { cls: 'ic-ok' }) + ' ' + window.t('proj.instr_saved')
				: ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.err_cap');
		setTimeout(() => {
			saveButton.innerHTML = ic('save') + ' ' + window.t('common.save');
		}, 1600);
	};
	setTimeout(() => {
		try {
			payloadBody.querySelector('#nodeText').focus();
		} catch (err) {}
	}, 30);
}
async function rebuildGraph() {
	if (!graphInstance) return;
	graphStats.textContent = window.t('common.loading');
	const selectVal = graphSource.value;
	const searchQuery = selectVal.startsWith('path:')
		? `path=${encodeURIComponent(selectVal.slice(5))}`
		: `source=${selectVal}`;
	try {
		const msgData = await graphInstance.load(searchQuery);
		const statNums = msgData.stats || {};
		drawGraphStats(statNums.total_notes, statNums.total_links);
		drawConceptLabels(msgData.categories || [], statNums.total_notes || 0);
	} catch (err) {
		lastGraphStats = null;
		graphStats.textContent = window.t('models.err') + ' ' + err.message;
	}
}
// ---- Việc CHỈ THẤY ĐƯỢC ở màn chính: hoãn khi đang đứng ở trang quản lý ----
// Đổi brain là đổi cả cockpit: đồ thị, số ký ức, số cộng sự, cờ cấu trúc vault. Nhưng bốn thứ
// đó chỉ NHÌN THẤY ĐƯỢC ở màn chính. Chạy chúng trong lúc người dùng đang ở trang Cộng sự là
// thiệt đôi đường: một lượt /graph nặng cộng /agents /skills /workflows lặp lại tranh chỗ với
// chính trang đang mở (trình duyệt chỉ mở được 6 kết nối một lúc), rồi thư viện đồ thị quay
// warmupTicks ĐỒNG BỘ trên toàn bộ node - màn hình đứng hình vài giây, trắng trơn. Đã gặp:
// đổi bộ não ở trang Cộng sự thì "bị đen màn hình luôn, nó bị trắng tinh".
// Hoãn lại; quay về màn chính mới chạy, và chỉ chạy một lần cho lần đổi gần nhất.
let cockpitPending = false;
function mainPaneOpen() {
	// Không biết đang ở trang nào (console.js chưa dựng xong) thì cứ chạy như cũ: thà làm thừa
	// một lượt còn hơn treo vĩnh viễn số liệu của màn chính.
	try {
		return !(window.NaotaNav && window.NaotaNav.active) || window.NaotaNav.active() === 'home';
	} catch (err) {
		return true;
	}
}
function refreshMainPane() {
	if (!mainPaneOpen()) {
		cockpitPending = true;
		// The counter now sits inside the graph, hidden on this page, but the old brain's numbers must never show for
		// the new one when the user comes back: reset to a dash until the real count arrives.
		graphStats.textContent = '-';
		return;
	}
	cockpitPending = false;
	rebuildGraph();
	watchGraph(); // theo dõi realtime trên nguồn mới
	fetchMemoryStats(); // bộ nhớ theo vault → đổi vault thì đổi số ký ức
	loadBrainStats(); // agent/skill/workflow theo vault
	probeVault(); // kiểm tra cấu trúc vault mới chọn
}
// console.js gọi mỗi lần đổi trang: về tới màn chính thì trả nợ lần đổi brain đang hoãn.
window.NaotaCockpit = {
	veManChinh() {
		graphReady();
		if (cockpitPending) refreshMainPane();
	},
	dangCho: () => cockpitPending,
	// The page the app opened on (console.js boot). Only the home screen shows the graph.
	firstPage(sessId) {
		if (sessId === 'home') graphReady();
	},
};

// Trang đang mở có MƯỢN khung chat và tự mở phiên của nó không (Cộng sự: phiên agent:<slug>
// hay workflow:<slug>; Coding: phiên của repo). Phiên đó KHÔNG phải cuộc chính của brain.
function pageKeepsChat() {
	try {
		return !!(window.NaotaNav && window.NaotaNav.giuKhungChat && window.NaotaNav.giuKhungChat());
	} catch (err) {
		return false;
	}
}
// Đổi brain → khung chat phải đổi theo brain (transcript giữ nguyên phiên
// brain cũ, tưởng mất hội thoại, phải reload mới thấy). Nhớ phiên đang xem của TỪNG brain
// TRONG TRANG (cố ý không persist - giữ luật boot "mỗi lần tải trang là hội thoại mới"):
// sang brain lạ thì khung trắng, quay lại brain cũ thì mở lại đúng phiên đang xem từ server.
let prevBrainPath = currentBrainPath();
const lastViewedByBrain = {}; // brain -> session id đang xem gần nhất trong phiên trang này
graphSource.addEventListener('change', () => {
	localStorage.setItem('naota.graphSource', graphSource.value);
	const newBrain = currentBrainPath();
	if (newBrain !== prevBrainPath) {
		// Trang Cộng sự (và Coding) tự dựng lại theo brain mới rồi tự mở phiên của nó. Nhớ phiên
		// của nó vào _viewByBrain là lần sau quay lại brain này, trang Trò chuyện mở thẳng vào
		// hội thoại của một trợ lý; còn khôi phục cuộc chính vào đây là ĐÈ lên đúng phiên trang
		// kia vừa mở - đã gặp: "màn ở giữa khung chat hiển thị dữ liệu của hội thoại cũ".
		// Ở đó chỉ xoá trắng, phần mở phiên để trang kia lo.
		const wantsChat = pageKeepsChat();
		if (activeSid && !wantsChat) lastViewedByBrain[prevBrainPath] = activeSid;
		prevBrainPath = newBrain;
		stopHandsFree(); // a call belongs to the old brain: end it
		clearChatView(); // xoá ngay khung của brain cũ
		if (!wantsChat && lastViewedByBrain[newBrain]) loadSession(lastViewedByBrain[newBrain]); // brain quen → mở lại phiên đang dở
	}
	refreshMainPane();
});

// ============================================
// Realtime graph watch - node mọc lên khi brain sinh note mới
// ============================================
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
		const resp2 = graphInstance.addOrUpdate(msg.node, msg.linkTargets, msg.isNew);
		if (resp2 && resp2.created) {
			const str = graphInstance.nodeStats();
			drawGraphStats(str.nodes, str.links);
			// Nháy nhẹ nhãn để báo có note mới sinh ra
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

// ============================================
// Kiểm tra cấu trúc vault (Phase 1)
// ============================================
const vaultBanner = document.getElementById('vaultBanner');
const vbText = document.getElementById('vbText');
const vbInit = document.getElementById('vbInit');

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

vbInit.addEventListener('click', async () => {
	vbInit.disabled = true;
	const prevTurn = vbInit.textContent;
	vbInit.textContent = window.t('app.creating');
	try {
		const form = new FormData();
		form.append('brain', currentBrainPath());
		const obj = await (await fetch('/vault/init', { method: 'POST', body: form })).json();
		if (obj.ok) {
			vbText.innerHTML = `${ic('check', { cls: 'ic-ok' })} ${window.t('app.created')} ${escapeHtml((obj.created || []).join(', ') || window.t('app.already_full'))}`;
			vbInit.style.display = 'none';
			setTimeout(() => {
				vaultBanner.classList.remove('show');
				vbInit.style.display = '';
				probeVault();
			}, 2500);
		}
	} catch (err) {}
	vbInit.textContent = prevTurn;
	vbInit.disabled = false;
});

document
	.getElementById('vbClose')
	.addEventListener('click', () => vaultBanner.classList.remove('show'));

// Đổi tông: bảng màu danh mục đổi theo, mà chữ "% Vault" đã gắn màu inline lúc dựng
// nên phải tô lại, không thì nhãn giữ màu rực của tông tối và nhợt hẳn trên giấy.
// graph.js bắn "naota-catcolors-change" SAU khi đã hoán bảng.
window.addEventListener('naota-catcolors-change', function recolorConceptLabels() {
	const colorMap = window.__naotaCatMap || {};
	document.querySelectorAll('#conceptLabels .concept-label').forEach((elem) => {
		const fireEl = elem.querySelector('.cl-fire');
		const color = colorMap[elem.dataset.cat || ''];
		if (fireEl && color) fireEl.style.color = color;
	});
});

// Nhãn concept (HUD brain-region) quanh orb - số liệu THẬT
//
// Nhớ lại danh mục lần vẽ gần nhất để xoay ngang/dọc điện thoại còn rải lại được: số nhãn và
// bán kính phụ thuộc BỀ NGANG khoang não, mà hàm này vốn chỉ chạy lúc nạp đồ thị.
let categoriesCache = null;

function drawConceptLabels(cats, totalCount) {
	const labelsBox = document.getElementById('conceptLabels');
	labelsBox.innerHTML = '';
	if (cats) categoriesCache = { categories: cats, total: totalCount };
	if (!cats || !cats.length) return;
	const denominator = totalCount || cats.reduce((str, each) => str + each.count, 0);

	// Khoang não hẹp (điện thoại) chỉ cao khoảng 228px và rộng 390px. Rải đủ 8 nhãn cỡ desktop
	// vào đó thì nhãn phủ kín khung, tên dài ("BRAIN DEFAULT") tràn hẳn ra ngoài mép phải, và
	// đồ thị - thứ duy nhất đáng nhìn ở đây - bị dồn vào một cục giữa màn. Đã gặp
	// đúng cảnh đó. Hẹp thì rải 4 nhãn ở bốn góc và kéo bán kính vào trong mép.
	const hostEl = labelsBox.parentElement;
	const hostW = (hostEl && hostEl.clientWidth) || window.innerWidth || 900;
	const hostH = (hostEl && hostEl.clientHeight) || 600;
	const narrow = hostW < 620 || hostH < 320;
	const num = Math.min(cats.length, narrow ? 4 : 8);
	const radX = narrow ? 33 : 40;
	const radY = narrow ? 34 : 32;
	const centerY = narrow ? 44 : 45;
	// Rải nhãn theo cung HỞ ĐÁY: chừa khe dưới-giữa cho "SẴN SÀNG" + dải số liệu
	// → không bao giờ có nhãn nằm chính giữa-đáy đè lên chữ trạng thái.
	const gapAngle = ((narrow ? 104 : 76) * Math.PI) / 180; // khe trống ở đáy (hẹp thì chừa rộng hơn)
	const arcSpan = Math.PI * 2 - gapAngle; // cung còn lại để rải nhãn
	const startAngle = Math.PI / 2 + gapAngle / 2; // bắt đầu ở đáy-trái, đi qua đỉnh tới đáy-phải
	for (let idx = 0; idx < num; idx++) {
		const each = cats[idx];
		const fraction = num === 1 ? 0.5 : idx / (num - 1);
		const theta = startAngle + fraction * arcSpan;
		const other = 50 + Math.cos(theta) * radX;
		const posY = centerY + Math.sin(theta) * radY;
		const sharePct = denominator ? Math.round((each.count / denominator) * 100) : 0;
		const elem = document.createElement('div');
		elem.className = 'concept-label';
		elem.style.left = other + '%';
		elem.style.top = posY + '%';
		// Tô chữ "% Vault" đúng màu node của thư mục đó (lấy từ bảng màu danh mục của đồ thị) → dễ nhận màu nào của folder nào.
		// Nhớ luôn catKey trên node để đổi tông còn tô lại được (xem repaintConceptLabels).
		const categoryKey = each.name
			.replace(/^\d+\s*[-_.]\s*/, '')
			.trim()
			.toLowerCase();
		const categoryColor = (window.__naotaCatMap || {})[categoryKey];
		elem.dataset.cat = categoryKey;
		elem.innerHTML =
			`<div class="cl-name">${escapeHtml(each.name.toUpperCase())}</div>` +
			`<div class="cl-meta">${escapeHtml(window.t('app.cl_notes', { n: each.count }))} · <span class="cl-fire"${categoryColor ? ` style="color:${categoryColor}"` : ''}>${escapeHtml(window.t('app.cl_share', { p: sharePct }))}</span></div>`;
		// Bấm nhãn danh mục → rọi sáng đúng cụm đó trong đồ thị.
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
			labelsBox.querySelectorAll('.concept-label').forEach((obj) => obj.classList.remove('cl-active'));
			if (!enabled) elem.classList.add('cl-active');
		};
		labelsBox.appendChild(elem);
		setTimeout(() => elem.classList.add('show'), 120 + idx * 110);
	}
}

// Xoay ngang/dọc điện thoại, hoặc bung/thu khoang não: số nhãn và bán kính đổi theo bề ngang
// nên phải rải lại. Chống dội bằng debounce - resize bắn hàng chục lần mỗi giây.
let categoriesTimer = null;
window.addEventListener('resize', () => {
	if (categoriesTimer) clearTimeout(categoriesTimer);
	categoriesTimer = setTimeout(() => {
		if (categoriesCache) drawConceptLabels(categoriesCache.categories, categoriesCache.total);
	}, 220);
});

// Brain folder tùy chọn - lưu localStorage, hiện trong dropdown.
//
// Thẻ <option> chỉ nhận CHỮ, không nhận SVG, nên đây là chỗ duy nhất trong
// dashboard không dùng được icon. Phân biệt "thư mục ngoài" với brain thật bằng
// <optgroup> - cách gốc của HTML, hiển thị đúng trên mọi máy và vẫn giữ trọn
// thông tin mà trước đây icon thư mục đang mang.
function readCustomBrains() {
	const brainList = JSON.parse(localStorage.getItem('naota.brains') || '[]');
	// Xóa nhóm + option cũ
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
	const toolName2 =
		folderPath
			.replace(/[\\/]+$/, '')
			.split(/[\\/]/)
			.pop() || folderPath;
	brainList.push({ name: toolName2, path: folderPath });
	localStorage.setItem('naota.brains', JSON.stringify(brainList));
	readCustomBrains();
}
readCustomBrains();
// Khôi phục folder đã chọn lần trước (mặc định: brain)
(function loadGraphSource() {
	const storedVal = localStorage.getItem('naota.graphSource');
	if (storedVal && [...graphSource.options].some((opt2) => opt2.value === storedVal)) {
		graphSource.value = storedVal;
	} else if (storedVal && storedVal.startsWith('path:') && storedVal.length > 5) {
		// A brain inside BRAINS_DIR: its option only arrives with GET /brains (brains-ui.js), after every page has already
		// started. Falling back to Brain Default here sent the first requests of the open page to the wrong brain, and when
		// /brains failed (the page opened while the server restarted after an update) the whole visit stayed there: the
		// Teams page listed the other brain's teams and created new ones in it (user report). Select the saved
		// brain under a provisional option instead; brains-ui.js swaps it for the real one, or falls back to Brain Default
		// out loud when the brain no longer exists.
		const folder = storedVal.slice(5);
		const toolName2 =
			folder
				.replace(/[\\/]+$/, '')
				.split(/[\\/]/)
				.pop() || folder;
		const optionEl = document.createElement('option');
		optionEl.value = storedVal;
		optionEl.textContent = toolName2;
		optionEl.dataset.brain = '1';
		optionEl.dataset.pending = '1';
		optionEl.dataset.brainName = toolName2;
		optionEl.dataset.brainLabel = toolName2;
		const group = graphSource.querySelector('optgroup');
		if (group) graphSource.insertBefore(optionEl, group);
		else graphSource.appendChild(optionEl);
		graphSource.value = storedVal;
	} else {
		graphSource.value = 'brain';
	}
	// The chat compares every later `change` with this: it must start from the brain really in use, not from the
	// select's value before this restore (a later switch to Brain Default would otherwise keep the old brain's chat).
	prevBrainPath = currentBrainPath();
})();

// ============================================
// Folder picker modal
// ============================================
const folderModal = document.getElementById('folderModal');
const fmList = document.getElementById('fmList');
const fmPath = document.getElementById('fmPath');
const fmHint = document.getElementById('fmHint');
let browsePath = '';

async function browseFolder(folderPath) {
	fmHint.textContent = window.t('common.loading');
	try {
		const response = await fetch(`/browse?path=${encodeURIComponent(folderPath || '')}`);
		const msgData = await response.json();
		browsePath = msgData.path || '';
		fmPath.textContent = browsePath || window.t('app.drives');
		fmList.innerHTML = '';
		if (msgData.parent !== null && msgData.parent !== undefined) {
			const upper = document.createElement('div');
			upper.className = 'fm-row up';
			upper.innerHTML = `<span class="fm-name">${ic('arrow-up')} ${window.t('app.up_one_level')}</span>`;
			upper.onclick = () => browseFolder(msgData.parent);
			fmList.appendChild(upper);
		}
		(msgData.dirs || []).forEach((obj) => {
			const rowEl = document.createElement('div');
			rowEl.className = 'fm-row';
			const mdTag = obj.md ? `<span class="fm-md">${obj.md} .md</span>` : '';
			rowEl.innerHTML = `<span class="fm-name">${ic('folder')} ${escapeHtml(obj.name)}</span>${mdTag}`;
			rowEl.onclick = () => browseFolder(obj.path);
			fmList.appendChild(rowEl);
		});
		fmHint.textContent = msgData.here_md
			? window.t('app.md_here', { count: Number(msgData.here_md) })
			: msgData.error || window.t('app.pick_notes_folder');
	} catch (err) {
		fmHint.textContent = window.t('models.err') + ' ' + err.message;
	}
}

document.getElementById('pickFolderBtn').addEventListener('click', () => {
	folderModal.classList.add('open');
	browseFolder('');
});
document
	.getElementById('fmClose')
	.addEventListener('click', () => folderModal.classList.remove('open'));
folderModal.addEventListener('click', (ev) => {
	if (ev.target === folderModal) folderModal.classList.remove('open');
});
document.getElementById('fmUse').addEventListener('click', () => {
	if (!browsePath) return;
	addCustomBrain(browsePath);
	graphSource.value = 'path:' + browsePath;
	localStorage.setItem('naota.graphSource', graphSource.value);
	folderModal.classList.remove('open');
	// BÁO ĐỔI BRAIN như mọi đường khác, thay vì chỉ vẽ lại đồ thị. Gán thẳng `.value` không sinh
	// sự kiện `change`, nên bản cũ đổi não mà khung chat vẫn giữ hội thoại của não trước, trang
	// Cộng sự vẫn liệt kê trợ lý của não trước và cây thư mục vẫn là cây cũ - mọi thứ ăn theo
	// brain đều nghe ô này.
	graphSource.dispatchEvent(new Event('change'));
});
window.addEventListener('resize', () => {
	if (graphInstance) graphInstance.resize();
});

let stopBtnStamp = 0;
// How often the pump runs while nothing moves (2026-11-12). It used to ask for a frame on every frame, for good: 60
// callbacks a second with nothing to do, and each of those frames also made the browser tick every CSS animation on
// the page. With silence on both sides and no caption following a voice, six runs a second do the same job (the
// stop button below was already updated six times a second); a level or a caption brings the per-frame rhythm back.
const LEVEL_IDLE_MS = 160;
function pumpLevel() {
	let isLive = false;
	// Only while there is a level to show or the last one is still fading out: with silence on both sides the graph
	// has nothing to redraw.
	const micLevel = voice.getLevel();
	if (micLevel > 0) isLive = true;
	if (graphInstance && (micLevel > 0 || (graphInstance.level || 0) > 0.001)) {
		graphInstance.setLevel(micLevel);
		isLive = true;
	}
	if (followState) isLive = true;
	if (followState && stopBtnStamp % 3 === 0) followTick(); // V3: chữ theo lời ~20 lần/giây
	// Cập nhật hiển thị nút stop ~6 lần/giây (theo dõi cả lúc Naota đang đọc)
	if (!isLive || stopBtnStamp % 10 === 0) {
		refreshStopBtn();
		// (Voice V1) orb do đạo diễn vẽ từ sự kiện thật: voice.js báo onSpeakEnd khi hết hàng đợi.
		// Chốt an toàn: nếu giọng đã im mà đạo diễn còn tưởng đang nói (vd trình duyệt nuốt sự
		// kiện ended), ép về đúng sự thật.
		if (turn.speaking && !voice.isSpeaking() && !voice.isPaused()) applyActions(turn.ttsEnd());
		if (fillerQueue.length) sendQueuedFiller(); // lưới cho câu chờ lượt khi sự kiện loa bị nuốt
	}
	stopBtnStamp++;
	if (isLive) requestAnimationFrame(pumpLevel);
	else setTimeout(pumpLevel, LEVEL_IDLE_MS);
}
stopBtn.addEventListener('click', stopTurn);

// ============================================
// Starfield nebula - nền vũ trụ, sáng theo nhịp giọng nói
// ============================================
let thinkingOn = false;

// Hai bảng màu nền não. Tông TỐI là vũ trụ: sao trắng cộng sáng trên nền đen.
// Tông SÁNG là giấy: cùng bố cục (quầng giữa, lưới sàn, hạt rải) nhưng vẽ bằng
// MỰC SẪM chồng thường lên giấy ngà. Không đảo màu được - "lighter" trên nền
// trắng cho ra trắng bệt, còn sao trắng thì biến mất hẳn.
const DARK_SKY = {
	stars: ['#ffffff', '#c9b3ff', '#b8a3ff', '#d6c9ff'],
	starOp: 'lighter', // cộng sáng: sao chồng nhau càng rực
	starMax: 0.85,
	haloIn: [140, 90, 230], // quầng giữa - thở theo giọng nói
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
	// Hạt bụi giấy: xám tím và xám nâu, đủ sẫm để thấy mà không thành vết bẩn.
	stars: ['#8e86a6', '#a79ab8', '#b9a99a', '#7e7694'],
	starOp: 'source-over', // trên giấy phải chồng thường, không cộng sáng
	starMax: 0.42,
	haloIn: [124, 58, 237],
	haloMid: [232, 93, 31], // vành đào ấm ôm ngoài quầng lavender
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
	const canvas = document.getElementById('starfield');
	if (!canvas) return;
	const audioCtx = canvas.getContext('2d');
	let starList = [];
	let palette = DARK_SKY;
	let widthPx = 0,
		heightPx = 0,
		pixelRatio = 1,
		lastFrame = 0;
	const STARS_IDLE_MS = 250;
	const STARS_PARKED_MS = 400; // look-again rhythm while parked, only where nothing can wake the loop (see wake)
	let sizeWatch = false; // a ResizeObserver tells us when the panel changes size
	let needsMeasure = true; // the panel's size may have changed: measure once at the next draw
	const toRgba = (each, item) => `rgba(${each[0]},${each[1]},${each[2]},${item})`;

	function drawStars() {
		// Giữ nguyên vị trí/nhịp nháy, chỉ thay màu → đổi tông không làm nền "nhảy".
		starList.forEach((str) => {
			str.c = palette.stars[str.ci % palette.stars.length];
		});
	}

	function fitCanvas() {
		const box2 = canvas.parentElement.getBoundingClientRect();
		widthPx = Math.round(box2.width);
		heightPx = Math.round(box2.height);
		// Canvas cỡ CSS bị trình duyệt kéo giãn trên màn HiDPI → lưới, sao và quầng đều mờ.
		// Giới hạn 1.5 để lấy lại độ nét mà không nhân 4-9 lần chi phí vẽ như DPR 2-3 nguyên bản.
		pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
		canvas.width = Math.max(1, Math.round(widthPx * pixelRatio));
		canvas.height = Math.max(1, Math.round(heightPx * pixelRatio));
		canvas.style.width = widthPx + 'px';
		canvas.style.height = heightPx + 'px';
		audioCtx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
		// Ít sao + rải đều, mờ - không tạo cụm lạc
		const starCount = Math.max(40, Math.floor((widthPx * heightPx) / 16000));
		starList = Array.from({ length: starCount }, () => ({
			x: Math.random() * widthPx,
			y: Math.random() * heightPx,
			r: Math.random() * 1.0 + 0.2,
			tw: Math.random() * Math.PI * 2,
			sp: Math.random() * 0.04 + 0.006,
			ci: Math.floor(Math.random() * 4),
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
			/* measured each draw */
		}
	}
	// Nghe thẳng sự kiện thay vì naotaTheme.on(): hàm này có thể chạy trước khi theme.js
	// kịp dựng window.naotaTheme, khi đó đăng ký sẽ hụt im lặng và nền kẹt ở bảng tối.
	function applySky(isLight) {
		palette = isLight ? LIGHT_SKY : DARK_SKY;
		drawStars();
	}
	window.addEventListener('naota-theme-change', (ev) =>
		applySky(!!(ev && ev.detail && ev.detail.light)),
	);
	applySky(document.documentElement.getAttribute('data-theme') === 'light');

	// Nobody can see the canvas: a hidden tab, or a management page in front of the home screen.
	const parkedNow = () => document.hidden || document.body.classList.contains('in-console');
	// While parked nothing is scheduled at all. The loop used to look again every STAR_PARKED_MS for as long
	// as a management page stayed in front: a timer every 400 ms, for hours, to find the same answer. The only two things
	// that can bring the canvas back into view now wake it: the tab becoming visible, and `in-console` leaving <body>.
	// Without a MutationObserver the old look-again timer stays, so the canvas can never stay frozen.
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
			/* look again on a timer */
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
		// một trang quản lý (Cộng sự, Cài đặt...) đang che màn chính thì nền sao không ai nhìn thấy; vẽ tiếp chỉ đốt
		// CPU, và đo kích thước ở dưới còn ép trình duyệt tính lại bố cục mỗi lần. Khung cuối vẫn nằm trên canvas khi quay về.
		const isAway = parkedNow();
		// Nền 2D từng tự dựng gradient + grid ở 60 FPS dù não đứng yên. 15 FPS lúc nghỉ vẫn
		// đủ cho sao nhấp nháy chậm; khi có giọng/đang nghĩ nâng lên 30 FPS.
		const level = isAway ? 0 : voice.getLevel();
		const busyNow = !isAway && (level > 0.01 || thinkingOn);
		// 2026-11-10: at rest the only thing that moves is the twinkle, and one twinkle takes 9 to 69 seconds. Drawing it 15
		// times a second cost about half of the home screen's idle main-thread time on a throttled phone (measured: 228 ms
		// busy per second, 77 with this canvas off). Four frames a second look the same; the twinkle below advances by
		// elapsed time, so its tempo does not change with the frame rate. Voice or thinking still gets 30 frames.
		const frameGap = busyNow ? 33 : STARS_IDLE_MS;
		const delayLeft = nowTs ? frameGap - (nowTs - lastFrame) : 0;
		// 2026-11-12: the next wake-up is a timer unless a voice or thinking needs every frame. This loop used to ask for
		// a frame on every frame only to return at once (hidden tab, a management page in front, a draw not due yet): 60
		// callbacks a second for at most four draws, and every one of those frames made the browser tick all the CSS
		// animations on the page too. A timer may fire a little late; the twinkle advances by elapsed time, so it shows no
		// difference. Coming back to the home screen draws on the next frame; the last frame stays on the canvas.
		if (busyNow) requestAnimationFrame(drawFn);
		else if (isAway) wakeFn();
		else setTimeout(wakeFn, Math.max(16, delayLeft > 0 ? delayLeft : frameGap));
		if (isAway || delayLeft > 0) return;
		const deltaMs = nowTs && lastFrame ? Math.min(nowTs - lastFrame, 1000) : busyNow ? 33 : 66;
		lastFrame = nowTs || 0;
		// Tự đo lại kích thước (sửa lỗi nền dồn 1 góc khi layout chưa xong lúc boot). The size comes from a
		// ResizeObserver where there is one; measuring here forced a layout on every draw.
		if (needsMeasure) {
			needsMeasure = !sizeWatch;
			const box2 = canvas.parentElement.getBoundingClientRect();
			const hostW = Math.round(box2.width),
				hostH = Math.round(box2.height);
			if (hostW > 0 && (widthPx !== hostW || heightPx !== hostH)) fitCanvas();
		}
		if (!widthPx) return;
		// The twinkle used to advance one step per draw: one step per 66 ms at rest, per 33 ms with voice or thinking.
		const twinkleStep = deltaMs / (busyNow ? 33 : 66);
		audioCtx.clearRect(0, 0, widthPx, heightPx);

		// Quầng ở TRUNG TÂM - phồng nhẹ theo giọng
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

		// Grid floor phối cảnh (HUD command center) - đáy màn hình.
		// Khoang não thấp (điện thoại: ~228px) thì 28% cuối là 64px sàn lưới đè lên đúng chỗ đồ
		// thị cần. Panel càng thấp thì đẩy chân trời càng xuống - vẫn còn cảm giác chiều sâu,
		// nhưng không cướp chỗ của thứ người dùng thật sự muốn nhìn.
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
			const turn2 = row / tableRows;
			const posY = horizon + (heightPx - horizon) * (turn2 * turn2);
			audioCtx.beginPath();
			audioCtx.moveTo(0, posY);
			audioCtx.lineTo(widthPx, posY);
			audioCtx.stroke();
		}

		// Sóng nơron khi đang suy nghĩ - vòng lan toả CHẬM, dịu (bỏ tia nhấp nháy cho đỡ rối)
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

		// Sao mờ rải đều (tông sáng: hạt bụi giấy)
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

// ============================================
// Bộ nhớ dài hạn / Tự học
// ============================================
const learnBtn = document.getElementById('learnBtn');
const memResult = document.getElementById('memResult');
const memCount = document.getElementById('memCount');
const autoLearnToggle = document.getElementById('autoLearnToggle');

let isReflecting = false;
let turnsSinceLearn = 0;
const LEARN_EVERY_TURNS = 6; // tự học sau mỗi 6 lượt hội thoại

// Khôi phục cài đặt tự học
let autoLearn = localStorage.getItem('naota.autoLearn') !== 'off';
if (autoLearnToggle) {
	autoLearnToggle.checked = autoLearn;
	autoLearnToggle.addEventListener('change', () => {
		autoLearn = autoLearnToggle.checked;
		localStorage.setItem('naota.autoLearn', autoLearn ? 'on' : 'off');
	});
}

async function fetchMemoryStats() {
	if (!memCount) return; // panel học cũ đã gỡ khỏi index.html (thay bằng trang Tự học)
	try {
		const obj = await (
			await fetch(`/memory/stats?brain=${encodeURIComponent(currentBrainPath())}`)
		).json();
		memCount.textContent = obj.facts ?? 0;
	} catch (err) {}
}

// ============================================
// Lớp Agentic - số agent / skill / workflow ở đáy graph
// ============================================
function setStatValue(sessId, num) {
	const target = document.getElementById(sessId);
	if (!target) return;
	const before2 = parseInt(target.textContent, 10);
	target.textContent = num;
	if (!isNaN(before2) && num > before2) {
		// có cái mới → nảy số
		target.classList.remove('bump');
		void target.offsetWidth;
		target.classList.add('bump');
	}
}
async function loadBrainStats() {
	const node = encodeURIComponent(currentBrainPath());
	try {
		const [item, str, watcher] = await Promise.all([
			// prompt=0: only the length is used here, and the full list carries every assistant's system prompt (measured
			// 75 KB gzipped against 4 KB). Same address as the "/" menu and the + menu, so fetch-gop.js can share it.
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
window.loadBrainStats = loadBrainStats; // Studio gọi lại sau khi tạo/xoá

// window.openStudio = go to a page that Studio used to hold. Here since studio.js became a lazy
// file: the Studio button in the header and the count strip below must work from the first second. The pages
// "agents" and "workflows" are gone, both merged into the partners page, and old buttons still pass the old names.
const STUDIO_LEGACY = { agents: 'workspace', workflows: 'workspace' };
window.openStudio = (tabName) => {
	const sessId = STUDIO_LEGACY[tabName] || tabName || 'workspace';
	if (window.NaotaNav && window.NaotaNav.go) window.NaotaNav.go(sessId);
	else if (window.Alpine) Alpine.store('nav').go(sessId);
};
const studioLaunchBtn = document.getElementById('studioOpenBtn');
if (studioLaunchBtn) studioLaunchBtn.addEventListener('click', () => window.openStudio('workspace'));
document.querySelectorAll('.bstat').forEach((button) =>
	button.addEventListener('click', () => {
		if (window.openStudio) window.openStudio(button.dataset.tab);
	}),
);

async function runReflection(isAuto) {
	if (isReflecting) return;
	isReflecting = true;
	turnsSinceLearn = 0;
	if (!isAuto && learnBtn) {
		learnBtn.disabled = true;
		learnBtn.innerHTML = ic('brain') + ' ' + window.t('app.learning');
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
		if (!isAuto && learnBtn) {
			learnBtn.innerHTML = ic('brain') + ' ' + window.t('app.learn_from_convo');
			learnBtn.disabled = false;
		}
	}
}

// Panel học cũ đã gỡ khỏi index.html → learnBtn có thể null (trang Tự học + engine learn.py thay thế)
if (learnBtn) learnBtn.addEventListener('click', () => runReflection(false));

// Tự học định kỳ trong phiên dài - gọi sau mỗi N lượt.
// Chỉ chạy khi panel cũ còn tồn tại; không có panel = đã chuyển sang engine tự học
// server-side (learn.py enqueue theo lượt) → không spawn /reflect ngầm nữa.
function autoLearnIfDue() {
	if (!learnBtn) return;
	turnsSinceLearn++;
	if (autoLearn && !isReflecting && turnsSinceLearn >= LEARN_EVERY_TURNS) {
		runReflection(true);
	}
}

// ============================================
// File đính kèm → lưu vào Sources
// ============================================
let queuedFiles = [];
// Đoạn đang trích dẫn (chat-quote.js): {text}. Gửi tin kế tiếp thì nó đi kèm ở đầu tin rồi tự xoá.
let quoteDraft = null;
const attachBar = document.getElementById('attachBar');
const fileInput = document.getElementById('fileInput');
const dropOverlay = document.getElementById('dropOverlay');

// ---- File đang mở trong trình sửa, GHIM vào khung chat ----
// Khác đính kèm ở hai điểm: (1) không mất sau khi gửi - nó là "file đầu vào" của cả cuộc
// trò chuyện, mở file nào thì làm việc trên file đó; (2) không upload gì cả, chỉ trỏ tới
// file có sẵn trong brain. Mở file khác thì thay chỗ, bấm nút đóng trên chip thì bỏ ghim.
let pinnedNote = null; // {name, rel, abs, brain}
const PINNED_NOTE_KEY = 'naota.pinnedNote';

function storePinState() {
	try {
		if (pinnedNote) localStorage.setItem(PINNED_NOTE_KEY, JSON.stringify(pinnedNote));
		else localStorage.removeItem(PINNED_NOTE_KEY);
	} catch (err) {}
}
function restorePinState() {
	try {
		const rawText = localStorage.getItem(PINNED_NOTE_KEY);
		const prog = rawText ? JSON.parse(rawText) : null;
		// Ghim của brain khác là ghim lạc - file không nằm trong brain đang mở nữa.
		if (prog && prog.abs && prog.brain === currentBrainPath()) pinnedNote = prog;
	} catch (err) {}
}

// Dòng nhắc ngay dưới các chip (vd "có file chưa tải lên được"). Tự xoá ở lần gỡ file hay
// tải file mới kế tiếp.
let attachmentNote = '';
function drawChips() {
	try {
		refreshStopBtn();
	} catch (err) {} // an attachment turns voice chat into send
	attachBar.classList.toggle(
		'has-items',
		queuedFiles.length > 0 || !!pinnedNote || !!attachmentNote || !!quoteDraft,
	);
	attachBar.innerHTML = '';
	if (quoteDraft && window.NaotaQuote) {
		const chipEl = document.createElement('div');
		chipEl.className = 'attach-chip quote-chip';
		chipEl.title = quoteDraft.text.slice(0, 600);
		chipEl.innerHTML =
			`<div class="chip-ico">${ic('quote')}</div>` +
			`<div class="chip-info"><span class="chip-name">${escapeHtml(window.NaotaQuote.xemTruoc(quoteDraft.text))}</span>` +
			`<span class="chip-meta">${escapeHtml(window.t('app.quote_meta'))}</span></div>` +
			`<button class="chip-x" data-unquote="1" title="${escapeHtml(window.t('app.quote_remove'))}"` +
			` aria-label="${escapeHtml(window.t('app.quote_remove'))}">${ic('x')}</button>`;
		attachBar.appendChild(chipEl);
	}
	if (pinnedNote) {
		const chipEl = document.createElement('div');
		chipEl.className = 'attach-chip pinned';
		chipEl.setAttribute('role', 'button');
		chipEl.tabIndex = 0;
		chipEl.title = `${pinnedNote.abs}\n${window.t('app.pin_title')}`;
		chipEl.innerHTML =
			`<div class="chip-ico">${ic('file-text')}</div>` +
			`<div class="chip-info"><span class="chip-name">${escapeHtml(pinnedNote.name)}</span>` +
			`<span class="chip-meta">${window.t('app.pin_meta')}</span></div>` +
			`<span class="chip-edit" aria-hidden="true">${ic('pen-line')}</span>` +
			`<button class="chip-x" data-unpin="1" title="${window.t('app.unpin_file')}">${ic('x')}</button>`;
		// Bấm vào chip = quay lại đúng chỗ đang sửa. Nút X nằm trong chip nên phải loại nó ra,
		// không thì bỏ ghim xong lại mở file vừa bỏ ra.
		chipEl.addEventListener('click', (ev) => {
			if (ev.target.closest && ev.target.closest('.chip-x')) return;
			reopenPinnedNote();
		});
		chipEl.addEventListener('keydown', (ev) => {
			if (ev.key !== 'Enter' && ev.key !== ' ') return;
			ev.preventDefault();
			reopenPinnedNote();
		});
		attachBar.appendChild(chipEl);
	}
	queuedFiles.forEach((item, idx) => {
		const chipEl = document.createElement('div');
		chipEl.className = 'attach-chip' + (item.uploading ? ' uploading' : '') + (item.loi ? ' loi' : '');
		// Ảnh vừa dán/chọn cũng phải BẤM PHÓNG TO được ngay ở thanh đính kèm - trước đây ô này
		// là ảnh chết, muốn xem cho rõ phải gửi đi rồi mở lại. Ưu tiên URL trên máy chủ (tải xong),
		// lúc còn đang tải thì tạm dùng blob để không phải chờ mới thấy hình.
		const thumbUrl = item.kind === 'image' ? item.url || item.preview || '' : '';
		const thumbMarkup = thumbUrl
			? `<a class="nt-img-link chip-thumb" href="${escapeHtml(thumbUrl)}"` +
				` data-img-ten="${escapeHtml(item.name || '')}" target="_blank"` +
				` rel="noopener" data-i18n-title="chat.att_zoom"` +
				` title="${escapeHtml(t('chat.att_zoom'))}">` +
				`<img src="${escapeHtml(thumbUrl)}" alt=""></a>`
			: `<div class="chip-ico">${item.uploading ? ic('loader', { cls: 'ic-spin' }) : ic('file-text')}</div>`;
		const metaText = item.uploading
			? item.statusText || window.t('app.att_processing')
			: item.statusText
				? item.statusText
				: fmtSize(item.size) + (item.folder ? ` → ${escapeHtml(item.folder)}` : '');
		const reloadBtnMarkup =
			item.loi && item.file && !item.uploading
				? `<button class="chip-retry" data-i="${idx}" title="${escapeHtml(window.t('app.att_retry'))}" aria-label="${escapeHtml(window.t('app.att_retry'))}">${ic('rotate-cw')}</button>`
				: '';
		chipEl.innerHTML = `${thumbMarkup}<div class="chip-info"><span class="chip-name">${escapeHtml(item.name)}</span><span class="chip-meta">${metaText}</span></div>${reloadBtnMarkup}<button class="chip-x" data-i="${idx}">${ic('x')}</button>`;
		attachBar.appendChild(chipEl);
	});
	if (attachmentNote) {
		const noteEl = document.createElement('div');
		noteEl.className = 'attach-note';
		noteEl.textContent = attachmentNote;
		attachBar.appendChild(noteEl);
	}
	attachBar
		.querySelectorAll('.chip-retry')
		.forEach((node) => node.addEventListener('click', () => retryAttachment(+node.dataset.i)));
	attachBar.querySelectorAll('.chip-x').forEach((node) =>
		node.addEventListener('click', () => {
			if (node.dataset.unquote) {
				quoteDraft = null;
				drawChips();
			} else if (node.dataset.unpin) NaotaPin.clear();
			else dropAttachment(+node.dataset.i);
		}),
	);
}

// Bấm chip ghim = quay lại chỉnh sửa chính file đó. Ba đường, thử theo thứ tự:
//   1. Trình sửa ĐÍNH của console.js (NaotaOpenNoteAt) - cùng cái mở ra lúc đầu, có cây vault
//      bên cạnh; nó tự biết file đang mở sẵn thì chỉ đưa mắt về chứ không nạp lại (giữ chữ
//      đang gõ dở). Trả false khi màn hẹp hoặc chưa nạp xong console.js.
//   2. Khung sửa bung giữa màn (file-editor.js) - đường lui cho điện thoại.
//   3. Trang Tệp tin - cùng đường mà link file trong chat vẫn đi.
// pinnedNote.rel là path theo TRẦN DUYỆT (openNote ghim lại đúng cái nó nhận); cả (2) và (3)
// đều nhận path trần lẫn path gốc brain nên không phải gọt gì thêm.
function reopenPinnedNote() {
	if (!pinnedNote || !pinnedNote.rel) return;
	const relPath = pinnedNote.rel;
	try {
		if (
			typeof window.NaotaOpenNoteAt === 'function' &&
			window.NaotaOpenNoteAt(relPath, pinnedNote.name)
		)
			return;
	} catch (err) {}
	if (typeof window.NaotaEditFile === 'function') {
		window.NaotaEditFile(relPath);
		return;
	}
	if (typeof window.NaotaOpenFiles === 'function') window.NaotaOpenFiles(relPath);
}

// API cho console.js (trình sửa note) gọi khi mở/đóng file.
const NaotaPin = {
	get() {
		return pinnedNote;
	},
	set(noteEl) {
		if (!noteEl || !noteEl.abs) return;
		pinnedNote = {
			name: noteEl.name || noteEl.rel || '',
			rel: noteEl.rel || '',
			abs: noteEl.abs,
			brain: currentBrainPath(),
		};
		storePinState();
		drawChips();
	},
	clear() {
		pinnedNote = null;
		storePinState();
		drawChips();
	},
};
window.NaotaPin = NaotaPin;
function fmtSize(node) {
	if (node < 1024) return node + ' B';
	if (node < 1048576) return (node / 1024).toFixed(0) + ' KB';
	return (node / 1048576).toFixed(1) + ' MB';
}
function dropAttachment(idx) {
	const item = queuedFiles[idx];
	if (item && item.preview) URL.revokeObjectURL(item.preview);
	queuedFiles.splice(idx, 1);
	attachmentNote = '';
	drawChips();
}
function clearAttachments() {
	queuedFiles.forEach((item) => {
		if (item.preview) URL.revokeObjectURL(item.preview);
	});
	queuedFiles = [];
	attachmentNote = '';
	drawChips();
}

// Tải file lên khung chat. Đã gặp: "thi thoảng gửi ảnh hoặc file lên nó cứ
// bị quay mãi", không biết do máy chủ hay do mạng nhà mình. Bản cũ dùng một `fetch` trơn: chip
// chỉ ghi "đang tải..." không có số nào, kết nối chết giữa đường (Wi-Fi chuyển sóng, proxy giữ
// kết nối cũ đã đứt) thì cứ quay đủ 3 phút mới chịu báo lỗi, và báo xong thì phải gỡ ra đính lại.
// Nay:
//   1. Chip hiện PHẦN TRĂM đã gửi, và tách hẳn hai khúc: "đang gửi 45%" (việc của mạng) với
//      "máy chủ đang lưu" (việc của máy chủ). Nhìn là biết kẹt ở đâu.
//   2. Canh KẸT thay cho trần cứng 3 phút: file to trên mạng chậm vẫn đi hết miễn còn nhích;
//      còn đứng im NaotaUpload.STALL_MS không nhích byte nào thì cắt và TỰ THỬ LẠI (tối đa TAI_THU_LAI lần).
//   3. Hỏng hẳn thì chip có nút tải lại, bấm là gửi lại đúng file đó, không phải chọn lại.
// The XHR with progress and the stall watch live in chat-upload.js (NaotaUpload.send, shared with the Team chat); errors
// carry `kind`: "stall" (network stopped mid way), "server" (sent but no answer), "net" (dropped), "client" (browser).
const UPLOAD_RETRIES = window.NaotaUpload.RETRIES; // automatic retries after a stall or a dropped connection
function guiUpload(form, onProgress, optionEl) {
	return window.NaotaUpload.send(form, onProgress, optionEl);
}

async function sendFile(upFile, attEntry) {
	const isImage = upFile.type.startsWith('image/');
	let doneCb = null;
	const isNew = !attEntry;
	if (isNew) {
		attEntry = {
			name: upFile.name || 'paste.png',
			kind: isImage ? 'image' : 'file',
			preview: isImage ? URL.createObjectURL(upFile) : null,
			path: null,
			size: upFile.size,
			sources: null,
			attachments: null,
		};
	}
	// Giữ lại chính File để nút "tải lại" trên chip gửi lại được mà không phải chọn lại.
	attEntry.file = upFile;
	// File rỗng (0 byte): tải lên chỉ ra một lỗi khó hiểu ở máy chủ. Báo ngay trên chip, nói cách
	// khác để đưa ảnh vào (ảnh kéo thả trên iPhone có lúc tới tay trình duyệt là rỗng).
	if (!upFile.size) {
		attEntry.uploading = false;
		attEntry.loi = true;
		attEntry.statusText = window.t('app.att_empty');
		attEntry.xong = Promise.resolve();
		if (isNew) queuedFiles.push(attEntry);
		drawChips();
		return;
	}
	attEntry.uploading = true;
	attEntry.loi = false;
	attEntry.statusText = window.t('app.att_uploading');
	// Lời hứa "tải xong" (thành hay hỏng đều xong) để sendMessage đợi được thay vì gửi thiếu.
	attEntry.xong = new Promise((resp2) => {
		doneCb = resp2;
	});
	if (isNew) queuedFiles.push(attEntry);
	attachmentNote = '';
	drawChips();
	try {
		await sendUploadRequest(upFile, attEntry);
	} finally {
		attEntry.uploading = false;
		drawChips();
		if (doneCb) doneCb();
	}
}
function toMegabytes(node) {
	return (node / 1048576).toFixed(1).replace(/\.0$/, '');
}
async function sendUploadRequest(upFile, attEntry) {
	// Chỉ STAGE để Naota đọc - KHÔNG tự convert/lưu. Lưu Sources chỉ khi user yêu cầu.
	let painted = 0;
	const onProgress = (sentBytes, totalBytes) => {
		if (sentBytes < 0) attEntry.statusText = window.t('app.att_saving');
		else {
			const percent = totalBytes ? Math.min(99, Math.floor((sentBytes * 100) / totalBytes)) : 0;
			attEntry.statusText =
				totalBytes >= 1048576
					? window.t('app.att_progress_mb', { pct: percent, done: toMegabytes(sentBytes), total: toMegabytes(totalBytes) })
					: window.t('app.att_progress', { pct: percent });
		}
		// progress nổ dày đặc; vẽ lại chip tối đa 4 lần/giây là đủ mắt thấy nhích.
		const nowMs = Date.now();
		if (sentBytes < 0 || nowMs - painted > 250) {
			painted = nowMs;
			drawChips();
		}
	};
	for (let attempt = 0; ; attempt++) {
		const form = new FormData();
		form.append('file', upFile, attEntry.name);
		form.append('brain', currentBrainPath());
		let reply;
		try {
			reply = await guiUpload(form, onProgress);
		} catch (err) {
			const noticeKind = (err && err.kind) || (err && err.name === 'TypeError' ? 'client' : 'net');
			if (noticeKind === 'client') {
				try {
					console.error('[upload] browser-side error:', err);
				} catch (ignoredErr) {}
				attEntry.loi = true;
				attEntry.statusText = window.t('app.att_client_err', {
					msg: String((err && (err.detail || err.message)) || err).slice(0, 80),
				});
				return;
			}
			// Mạng đứng/đứt thì tự thử lại (máy chủ có lưu dở cũng vô hại: mỗi lần là một tên
			// file tạm riêng). Máy chủ im sau khi đã nhận đủ thì KHÔNG thử lại vòng vòng.
			if (noticeKind !== 'server' && attempt < UPLOAD_RETRIES) {
				attEntry.statusText = window.t('app.att_retrying', { n: attempt + 2 });
				drawChips();
				await new Promise((resp2) => setTimeout(resp2, 1500 * (attempt + 1)));
				continue;
			}
			attEntry.loi = true;
			attEntry.statusText =
				noticeKind === 'server'
					? window.t('app.att_server_slow')
					: noticeKind === 'stall'
						? window.t('app.att_stalled')
						: window.t('app.err_net_low');
			return;
		}
		if (reply.status < 200 || reply.status >= 300) {
			attEntry.loi = true;
			attEntry.statusText = window.t('app.att_server_err', { code: reply.status });
			return;
		}
		let upper = null;
		try {
			upper = JSON.parse(reply.text);
		} catch (err) {}
		if (!upper || !upper.ok) {
			attEntry.loi = true;
			attEntry.statusText =
				upper && upper.error ? window.t('app.err_low') + ': ' + upper.error : window.t('app.att_upload_err');
			return;
		}
		attEntry.path = upper.staged;
		attEntry.name = upper.name;
		attEntry.size = upper.size;
		attEntry.kind = upper.kind;
		attEntry.url = upper.url || ''; // đường xem lại trên máy chủ (bong bóng chat dùng, không phải blob)
		attEntry.sources = upper.sources;
		attEntry.attachments = upper.attachments;
		attEntry.statusText = '';
		return;
	}
}
function retryAttachment(idx) {
	const item = queuedFiles[idx];
	if (!item || item.uploading || !item.file) return;
	sendFile(item.file, item);
}

const attachBtn = document.getElementById('attachBtn');
if (attachBtn) attachBtn.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', () => {
	[...fileInput.files].forEach((fileObj) => sendFile(fileObj));
	fileInput.value = '';
});

// The composer "+" menu (composer-plus.js) shares the upload path and the attachment list.
window.NaotaAttach = {
	pick: () => fileInput.click(),
	upload: (fileObj) => sendFile(fileObj),
	addBrainFile: (entryItem) => {
		if (!entryItem || !entryItem.path || queuedFiles.some((item) => item.path === entryItem.path)) return;
		queuedFiles.push({
			name: entryItem.name,
			kind: entryItem.kind || 'file',
			preview: null,
			url: entryItem.url || null,
			path: entryItem.path,
			size: entryItem.size || 0,
			sources: null,
			attachments: null,
			uploading: false,
			loi: false,
			xong: Promise.resolve(),
		});
		drawChips();
	},
	note: (str) => {
		attachmentNote = String(str || '');
		drawChips();
	},
};

// A pasted picture becomes an attachment. Words paste as usual; past 12,000 characters or 150 lines chat-paste.js
// asks: paste, attach as .txt, or cancel.
function pasteAsTextFile(body2) {
	sendFile(window.NaotaPaste.textFile(body2));
}
// Files go to the main chat only while it shows (Naota screen, or a page with body.on-chat).
function chatIsVisible() {
	const pageCtx = pageContext();
	return !pageCtx || pageCtx === 'home' || document.body.classList.contains('on-chat');
}
document.addEventListener('paste', (ev) => {
	if (ev.defaultPrevented || !chatIsVisible()) return;
	const clipItems = ev.clipboardData?.items;
	if (!clipItems) return;
	for (const entryItem of clipItems) {
		if (entryItem.kind === 'file') {
			const fileObj = entryItem.getAsFile();
			if (fileObj) {
				snapshotFile(fileObj).then(sendFile);
				ev.preventDefault();
			} // chép ngay, như lúc thả
		}
	}
	// Chỉ ô chat. Các ô khác (form Kết nối, đặt tên brain...) giữ Ctrl+V bình thường.
	if (ev.defaultPrevented || ev.target !== chatInput) return;
	const pasteApi = window.NaotaPaste;
	const pastedText = ev.clipboardData.getData('text/plain') || '';
	if (!pasteApi || !pasteApi.isLong(pastedText)) return; // chữ vừa phải: để trình duyệt tự dán, Ctrl+Z vẫn chạy
	ev.preventDefault();
	const selRange = { start: chatInput.selectionStart, end: chatInput.selectionEnd };
	pasteApi.offer(pastedText, (copyValue) => pasteApi.insertAt(chatInput, selRange, copyValue), pasteAsTextFile);
});

// Drag and drop. A box with its own drop zone (project drawer, Teams, a customer reply) is marked [data-localdrop]:
// its file stays there.
const isLocalDrop = (ev) => !!(ev.target && ev.target.closest && ev.target.closest('[data-localdrop]'));
let dragDepth = 0;
window.addEventListener('dragenter', (ev) => {
	if (ev.dataTransfer && [...ev.dataTransfer.types].includes('Files')) {
		dragDepth++;
		if (!isLocalDrop(ev) && chatIsVisible()) dropOverlay.classList.add('show');
	}
});
// dragover fires all the time, so it toggles the overlay.
window.addEventListener('dragover', (ev) => {
	ev.preventDefault();
	if (isLocalDrop(ev) || !chatIsVisible()) dropOverlay.classList.remove('show');
	else if (dragDepth > 0) dropOverlay.classList.add('show');
});
window.addEventListener('dragleave', () => {
	if (--dragDepth <= 0) {
		dragDepth = 0;
		dropOverlay.classList.remove('show');
	}
});
// Capture: a drop a local zone stops never bubbles here, and the overlay would stick.
window.addEventListener(
	'drop',
	() => {
		dragDepth = 0;
		dropOverlay.classList.remove('show');
	},
	true,
);
window.addEventListener('drop', (ev) => {
	if (isLocalDrop(ev)) return; // that zone took it
	ev.preventDefault(); // or the browser opens the file in place of Naota
	if (!chatIsVisible()) return;
	// chupFile runs inside the event, before any await (see the function).
	if (ev.dataTransfer?.files)
		[...ev.dataTransfer.files].map(snapshotFile).forEach((prog) => prog.then((fileObj) => sendFile(fileObj)));
});
// Chép dữ liệu file NGAY lúc thả hay dán. iPhone chỉ cho đọc file kéo thả (ảnh vừa chụp
// kéo từ góc màn hình) trong lúc sự kiện đang chạy; tải lên thì đọc SAU đó, lúc quyền đã hết, nên
// người dùng thấy ảnh hiện trên chip mà gửi thì hỏng. Lệnh đọc phải BẮT ĐẦU đồng bộ trong sự kiện;
// đọc được thì gói lại thành File mới mang bản sao, không đọc được thì trả file gốc như cũ.
function snapshotFile(fileObj) {
	let docText;
	try {
		docText = fileObj.arrayBuffer();
	} catch (failure) {
		return Promise.resolve(fileObj);
	}
	return Promise.resolve(docText)
		.then((samples) =>
			samples && samples.byteLength
				? new File([samples], fileObj.name || 'anh-keo-tha.png', {
						type: fileObj.type || 'application/octet-stream',
						lastModified: fileObj.lastModified || Date.now(),
					})
				: fileObj,
		)
		.catch(() => fileObj);
}

// ============================================
// Events
// ============================================
// How tall the chat box may grow, measured when asked so a resized window still gets the right limit.
function capChatInput() {
	return document.body.classList.contains('on-chat') ? Math.round(window.innerHeight * 0.4) : 200;
}
chatInput.addEventListener('input', () => {
	// the send button shows up next to Stop once there is text; and in place of voice chat.
	if (isBusyTurn) syncBusyUi();
	else refreshStopBtn();
	chatInput.style.height = 'auto';
	// Ô nhập NỞ THEO CHỮ như claude.ai : xuống dòng là thấy toàn bộ văn
	// bản, không phải cuộn trong một ô 3 dòng. Trần ở trang Trò chuyện là 40% màn hình
	// (đo lúc gõ nên đổi cỡ cửa sổ vẫn đúng); màn chính ô nhập nằm trong cột phải hẹp hơn
	// nên trần 200px, quá nữa mới cuộn trong ô. CSS chỉ giữ lưới đỡ 45vh, không chặn nữa.
	chatInput.style.height = Math.min(chatInput.scrollHeight, capChatInput()) + 'px';
	notifyTyping();
	try {
		if (suggestCtl) suggestCtl.onInput();
	} catch (err) {}
});
// tell the server the owner started typing, at most once every 20 s per conversation, so it can reopen this
// conversation's engine process before the message lands (warm_pool.prewarm). Nothing is sent while a turn runs.
let typingHintSentAt = 0,
	typingHintFor = '';
function notifyTyping() {
	// A hint, not a message: with no open socket there is simply nothing to warm.
	const sessionId = activeSid,
		nowTs = Date.now();
	const isOpen = !!ws && ws.readyState === WebSocket.OPEN;
	const isDue = sessionId !== typingHintFor || nowTs - typingHintSentAt >= 20000;
	if (sessionId && isOpen && isDue && !isBusyTurn && chatInput.value.trim()) {
		typingHintSentAt = nowTs;
		typingHintFor = sessionId;
		try {
			ws.send(JSON.stringify({ action: 'typing', session_id: sessionId }));
		} catch (err) {}
	}
}
// Enter sends on a computer; an IME composition and a touch screen (Enter = new line) never send. The rules live in
// chat-acts.js (NaotaActs.enterSends) so the Team chat follows the same ones.
const imeState = window.NaotaActs.trackComposition(chatInput);
// the likely next message shows grey in the empty box once Naota answers; Tab (or the ">" after it)
// fills it in. It stays while the owner types along it, Right Arrow takes one word, and a draft
// that goes another way is finished after a short pause. Shared with the Team chat (chat-suggest.js).
const suggestCtl = window.NaotaSuggest
	? window.NaotaSuggest.attach({
			input: () => chatInput,
			composing: () => imeState(),
			maxHeight: () => capChatInput(),
			// Dictation and a voice call write into the box themselves: no guessing over them.
			quiet: () => handsFreeActive() || !!document.querySelector('#hudVoice.dictating'),
		})
	: null;
function hideSuggest() {
	try {
		if (suggestCtl) suggestCtl.clear();
	} catch (err) {}
}
chatInput.addEventListener('keydown', (ev) => {
	if (suggestCtl && suggestCtl.onKeydown(ev)) return;
	if (window.NaotaActs.enterSends(ev, imeState())) {
		ev.preventDefault();
		sendMessage();
	}
});
sendBtn.addEventListener('click', () => sendMessage());

// Chế độ luôn nghe (hands-free): bấm 1 lần → nghe liên tục đến khi bấm lại
let handsFree = false;

// Tắt rảnh tay từ chỗ KHÔNG phải cú bấm của người dùng (mic hỏng). Gom về một hàm vì trạng
// thái này nằm ở ba nơi - biến, lớp CSS của nút, và công tắc loa - và bỏ sót một nơi thì giao
// diện nói dối: nút vẫn sáng "đang nghe" trong khi không có gì đang nghe cả.
function stopHandsFree() {
	adaptive.cancel();
	adaptiveCarry = '';
	adaptivePending.clear();
	attention.stop();
	liveAwaitingWake = false;
	liveBusyTill = 0;
	liveToolCalls = 0;
	wakeVoice.cancelListening();
	sendGeneration++;
	clearTimeout(fillerTimer);
	fillerTimer = null;
	queuedFiller = null;
	fillerQueue = [];
	fillerOpts = null; // cúp máy thì bỏ câu đang chờ lượt
	clearTimeout(offlineQueueTimer);
	offlineQueueTimer = null;
	offlineQueue = [];
	uploadWait = null;
	fromVoice = false;
	handsFree = false;
	voice.handsFree = false; // thôi rình ngắt lời ngay, đừng đợi vòng 500 ms
	voiceBtn.classList.remove('handsfree');
	// Gọi điện: cúp máy thì ẩn thanh gọi, nút mic về lại "gọi", và lần gọi sau thử lại
	// đường chính (chuyenSangCoBan chỉ đổi chế độ cho MỘT cuộc gọi).
	// Bọc try: vài test bóc riêng hàm này ra chạy, ở đó không có thanh gọi.
	try {
		callMicMuted = false;
		voice.muted = false;
		callSessionId = null;
		if (callBar) callBar.hide();
		voiceBtn.classList.remove('in-call');
		voiceBtn.title = window.t('bar.mic');
		voiceBtn.setAttribute('aria-label', window.t('bar.mic'));
		if (callState && callState.voice_mode) setVoiceMode(callState.voice_mode);
		// Cúp máy: thôi đo âm lượng lúc chờ và trả màn hình về tự tắt như thường.
		stopLevelWatch();
		if (window.NaotaScreenAwake) window.NaotaScreenAwake.release();
		if (earlyLiveSession) {
			clearTimeout(earlyLiveSession.henHuy);
			earlyLiveSession = null;
		} // phiên nối sớm (tatLive đóng nó)
		callConnected = false; // cuộc gọi sau lại được chuyển đường Cơ bản nếu Live không mở
	} catch (err) {}
	voice.cancelListening();
	voice.stopSpeaking();
	stopLive();
	// Hang-up: tatLive only suspends the Live audio so the call can reopen after the wait; let it go now.
	try {
		if (window.NaotaVoiceLive && window.NaotaVoiceLive.release) window.NaotaVoiceLive.release();
	} catch (err) {}
	applyActions(turn.micOff());
	refreshVoiceFocus();
	try {
		if (window.NaotaTts) window.NaotaTts.set(false);
	} catch (err) {}
	try {
		refreshStopBtn();
	} catch (err) {} // tests lift this function out alone
}

// Câu báo lỗi mic. Nói ĐÚNG nguyên nhân, vì ba nguyên nhân cần ba hành động khác hẳn nhau và
// câu chung "hãy cấp quyền" là lời khuyên KHÔNG LÀM ĐƯỢC với hai trong ba trường hợp.
function warnMicError(failure) {
	if (failure === 'not-allowed') {
		// Trang không chạy ở ngữ cảnh bảo mật thì trình duyệt chặn thẳng, và KHÔNG hề hỏi quyền.
		// Bảo họ "cấp quyền" lúc này là chỉ họ đi tìm một cái nút không tồn tại. Hay gặp khi mở
		// Naota qua địa chỉ LAN hoặc tên miền chưa có HTTPS.
		if (!window.isSecureContext) {
			alert(window.t('app.mic_insecure') + '\n' + '\n' + window.t('app.mic_insecure_fix'));
		} else {
			alert(window.t('app.mic_denied') + '\n' + '\n' + window.t('app.mic_denied_fix'));
		}
	} else if (failure === 'audio-capture') {
		// Trước đây lỗi này im lặng hoàn toàn: mic không bao giờ chạy mà không ai nói vì sao.
		alert(window.t('app.mic_none') + '\n' + '\n' + window.t('app.mic_none_fix'));
	} else if (failure === 'service-not-allowed') {
		alert(
			window.t('app.mic_service_blocked') + '\n' + '\n' + window.t('app.mic_service_blocked_fix'),
		);
	} else if (failure === 'not-supported') {
		alert(window.t('app.mic_unsupported'));
	}
	// Lỗi khác (mạng, start-failed…) KHÔNG hiện hộp thoại: chúng thoáng qua và tự thử lại được,
	// còn hộp thoại thì chặn cứng cả trang.
}
voiceBtn.addEventListener('click', () => {
	if (callMode !== 'live' && !voice.isSupported()) {
		alert(window.t('app.voice_unsupported'));
		return;
	}
	handsFree = !handsFree;
	if (handsFree) attention.start();
	voiceBtn.classList.toggle('handsfree', handsFree);
	refreshStopBtn();
	if (handsFree) {
		// Bấm mic là GỌI: hiện thanh gọi, nút mic thành Cúp máy.
		callMicMuted = false;
		callSessionId = activeSid || null;
		voiceBtn.classList.add('in-call');
		voiceBtn.title = window.t('call.hangup');
		voiceBtn.setAttribute('aria-label', window.t('call.hangup'));
		if (callBar) {
			callBar.show(callRouteName());
			refreshCallBar();
		}
		// Giữ màn hình sáng suốt cuộc gọi: điện thoại khoá màn hình là trình duyệt cắt mic.
		try {
			if (window.NaotaScreenAwake) window.NaotaScreenAwake.hold();
		} catch (err) {}
	}
	voice.handsFree = handsFree && callMode !== 'live'; // bật ngay, không đợi vòng 500 ms
	// Loa đi theo mic : bật nghe là muốn NÓI CHUYỆN bằng giọng, nên
	// Naota phải đáp bằng giọng; tắt nghe là quay về gõ chữ, Naota im. Điện thoại từng không
	// có chỗ nào bật loa cả, nên gộp vào mic là một nút lo cả hai chiều.
	try {
		if (window.NaotaTts) window.NaotaTts.set(handsFree);
	} catch (err) {}
	// Voice V2 bậc Live: nút mic mở phiên nghe nói thẳng thay cho Web Speech + TTS.
	if (callMode === 'live') {
		// unlock the call's audio inside this press, so a session reopened later without one (after the wait)
		// still hears and sounds on an iPhone (voice-live.js unlock).
		if (handsFree) {
			try {
				if (window.NaotaVoiceLive && window.NaotaVoiceLive.unlock) window.NaotaVoiceLive.unlock();
			} catch (err) {}
		}
		// a call answered from the incoming-call card opens with its reminder line (goiDenTheoLich).
		if (handsFree) startLive(takeIncomingOpener());
		else stopHandsFree();
		return;
	}
	if (handsFree) {
		adaptive.start();
		voice.startListening();
	} else {
		stopHandsFree();
	}
});

// ---- Micro: máy tự lo, không còn ô cài đặt (voice-call-spec mục 5) ----
// Im lặng bao lâu thì gửi: mặc định 1,2 giây; máy nào đã chọn mức khác ở bản cũ thì giữ mức đó
// (giá trị cũ vẫn dùng tiếp). Ngắt lời Naota bằng giọng: LUÔN bật, vì gọi điện mà không chen
// ngang được là cuộc gọi một chiều; khoá cũ naota.bargeIn = "0" không còn ô nào để bật lại nên
// không đọc nữa.
(function () {
	const endpointMs = parseInt(localStorage.getItem('naota.endpoint') || '1200', 10);
	turn.opts.minDelay = [500, 800, 1200].includes(endpointMs) ? endpointMs : 1200;
	voice.bargeEnabled = true;
})();

// Tự nghe lại khi rảnh (không đang xử lý, không đang nói) - giữ mic sống ở hands-free
setInterval(() => {
	// Cờ rảnh tay cho voice.js: NGẮT LỜI chỉ được rình khi người dùng đang thật sự nói chuyện
	// bằng giọng. Đồng bộ ở đây chứ không rải theo từng chỗ bật/tắt rảnh tay (nút mic, Esc,
	// mic hỏng, phiên Live đóng - năm nơi), vì sót một nơi là ngắt lời hoặc chết câm hoặc rình
	// cả lúc người ta đã quay về gõ chữ. Vòng này chạy hai lần mỗi giây nên lệch không đáng kể.
	tickVoiceFocus();
	voice.handsFree = handsFree && callMode !== 'live' && !attention.waiting();
	// `micHong()` là chốt thứ hai (chốt thứ nhất là tatRanhTay() trong onError). Giữ cả hai vì
	// vòng này chạy hai lần mỗi giây: sót một nhịp là một hộp thoại nữa đập vào mặt người dùng.
	//
	// KHÔNG còn đòi `!isProcessing`: trong lúc Naota đang nghĩ, người ta vẫn phải nói chen vào
	// hay nói thêm ngữ cảnh được, y như nói chuyện với người thật. Chốt cũ đóng mic suốt thời
	// gian xử lý (có khi vài chục giây) nên nói vào chỗ trống, không ai nghe (đã gặp
	// thực tế). Tin nói lúc ấy đi qua sendMessage: nó dừng lượt cũ rồi gửi lại câu mới, và tin
	// đầu đã nằm trong kho phiên nên model vẫn thấy đủ ngữ cảnh.
	if (
		handsFree &&
		callMode !== 'live' &&
		!voice.isListening &&
		(!voice.isSpeaking() || voice._awaitingFirstAudio) &&
		!voice.isTranscribing &&
		adaptive.canListen() &&
		!(voice.micHong && voice.micHong())
	) {
		voice.startListening(true, !!voice._awaitingFirstAudio); // giữ audio đang tải cho tới khi có chữ mới
	}
}, 500);

document.getElementById('voiceFocusResume').addEventListener('click', () => {
	// A press: unlock the Live audio again before the session reopens (voice-live.js unlock).
	try {
		if (callMode === 'live' && window.NaotaVoiceLive && window.NaotaVoiceLive.unlock)
			window.NaotaVoiceLive.unlock();
	} catch (err) {}
	continueVoiceFocus();
});

// Phím Space KHÔNG còn mở mic : bấm mic là gọi, Esc là cúp. Bỏ để
// không ai lỡ chạm Space mà mở mic, và không còn kiểu bộ đàm song song với kiểu gọi điện.
document.addEventListener('keydown', (ev) => {
	if (ev.code === 'Escape') {
		// Esc chỉ thoát chế độ rảnh tay + tắt mic + đóng popup node nếu đang mở. KHÔNG còn dừng câu
		// trả lời hay ngắt Naota đang nói (đã bỏ theo yêu cầu - đã có nút bật/tắt tiếng và nút Dừng).
		stopHandsFree();
		try {
			if (window.NaotaTts) window.NaotaTts.set(false);
		} catch (err2) {} // Esc = thoát nói chuyện bằng giọng
		if (typeof hideNodePopup === 'function') hideNodePopup();
	}
});

// Reset
document.getElementById('resetBtn').addEventListener('click', () => {
	stopHandsFree();
	if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ action: 'reset' }));
	chatArea.innerHTML = '';
	chatLog = [];
	activeSid = null; // xoá phiên đã lưu (số liệu giữ nguyên)
	saveSession();
});

// ---- Chọn giọng / tốc độ / ngôn ngữ nghe ----
// bảy thẻ radio giọng + thanh trượt tốc độ + hai thẻ ngôn ngữ nghe đổi hết thành ô
// chọn, và popover nổi (di sản từ hồi bộ chọn nằm trên thanh tiêu đề) đã gỡ - mọi thứ nay
// nằm thẳng trong trang Cài đặt. KHOÁ localStorage giữ nguyên nên không ai bị reset.
const voiceSel = document.getElementById('voiceSel');
const rateSel = document.getElementById('rateSel');
const storedVoice = localStorage.getItem('naota.voice') || 'en-US-EmmaMultilingualNeural';
const storedRate = parseFloat(localStorage.getItem('naota.rate') || '1.10');
// Ngôn ngữ NGHE theo ngôn ngữ giao diện (bỏ ô "Ngôn ngữ nghe"): en thì en-US, còn lại
// vi-VN. Câu Việt xen tiếng Anh đã có tai nghe lại (voice_ear) lo, không cần chọn tay nữa.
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
// Gán value cho <select> mà giá trị đó không có trong danh sách thì select về RỖNG (ô trắng,
// không lỗi, không ai biết). Nên mọi chỗ gán đều phải có đường lùi.
function pickOrFirst(selection, selectVal) {
	if (!selection) return selectVal;
	selection.value = selectVal;
	if (!selection.value) selection.selectedIndex = 0;
	return selection.value;
}
const currentVoice = pickOrFirst(voiceSel, storedVoice);
const speechLang = speechLangForUi();
// Tốc độ: thanh trượt cũ đẻ ra giá trị bất kỳ (1,37×) còn ô chọn chỉ có 5 mức, nên phải NÉO
// về mức gần nhất thay vì bỏ trống ô.
let currentRate = storedRate;
if (rateSel) {
	let nearest = null;
	Array.from(rateSel.options).forEach((opt2) => {
		const other = parseFloat(opt2.value);
		if (nearest === null || Math.abs(other - storedRate) < Math.abs(nearest - storedRate)) nearest = other;
	});
	if (nearest !== null) {
		currentRate = nearest;
		rateSel.value = nearest.toFixed(2);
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
if (rateSel)
	rateSel.addEventListener('change', () => {
		const resp2 = parseFloat(rateSel.value);
		voice.setRate(rateAsPercent(resp2));
		localStorage.setItem('naota.rate', resp2.toString());
	});
window.addEventListener('naota:i18n', () => {
	const langCode = speechLangForUi();
	if (langCode === voice.lang && !voice.langAuto) return;
	stopHandsFree();
	voice.setRecognitionLang(langCode);
});
// Nút "Nghe thử" của thẻ Giọng nói (console.js renderVoiceCard) khi đường gọi là Cơ bản: đọc một
// câu bằng giọng đang chọn. force: nghe thử là hành động chủ động, phải kêu kể cả khi loa đang tắt.
window.NaotaVoiceSample = () => voice.speak(window.t('app.voice_sample'), { force: true });
// Loa đi theo cuộc gọi: bấm mic là gọi (bật loa), cúp máy là tắt (quick-settings.js giữ trạng thái).
// Công tắc "Đọc trả lời bằng giọng" ở Cài đặt đã bỏ vì trùng với nút mic.

// Resume AudioContext khi user tương tác lần đầu (để analyser pulse hoạt động)
function wakeAudio() {
	try {
		voice._ensureCtx();
	} catch (err) {}
}
document.addEventListener('click', wakeAudio, { once: true });
document.addEventListener('keydown', wakeAudio, { once: true });

// Nhãn hiển thị cho TỪNG provider. Trước đây chỉ có hai nhánh openrouter-hoặc-CLI, nên chọn
// Groq/Gemini/OpenAI đều bị dán nhãn "CLI" - vừa sai, vừa phạm đúng luật trong CLAUDE.md là
// phải trả lời ĐÚNG engine đang chạy.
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
	// Hai engine CLI gói thuê bao. Nhãn phải TÁCH khỏi nhà cung cấp API cùng tên: khác đường
	// và khác hoá đơn (gói đã trả, so với API key trả theo lượt gọi).
	'grok-cli': 'Grok Build',
	'antigravity-cli': 'Antigravity',
	// A gateway the owner points Naota at: the label says which wire format, not who serves it.
	'openai-compat': 'OpenAI Compatible',
	'anthropic-compat': 'Anthropic Compatible',
};
// Một dòng nhỏ dưới câu trả lời: lượt này chạy BẰNG GÌ, ở chế độ nào, và tốn bao nhiêu
// token vào. Trước đây chuyện này hoàn toàn vô hình - chỉ lộ ra khi nhà cung cấp báo vượt hạn
// mức, tức là đã muộn. Thấy được thì người dùng tự biết mức vừa bật có ăn thật hay không.
// Tên NÓI ĐÚNG NÓ LÀM GÌ, không phải nó cũ hay mới. "Đường cũ" là góc nhìn của người viết
// code; với người dùng đó là chế độ gửi đủ mọi thứ, an toàn nhất, và đúng là thứ họ chọn khi
// bấm "Tắt" - gọi nó là "cũ" vừa nghe như đang xin lỗi, vừa làm người ta tưởng máy đang hỏng.
// Tên ở đây khớp tên nút bên trang Mức dùng để nhìn một dòng là biết mình đang ở đâu.
//
// Engine+model đứng ĐẦU dòng này. Trước đây nó là một badge riêng ở đầu khung hội
// thoại, và badge ấy có hai vấn đề: nó chiếm chỗ để lặp lại thứ thanh model ngay dưới ô chat
// đã nói, và nó chỉ nói về LƯỢT CUỐI - cuộn ngược lên một hội thoại từng đổi model, hay từng
// bị đẩy sang model dự phòng lúc model chính quá tải, thì badge nói sai về mọi tin phía trên.
// Gắn vào TỪNG TIN thì mỗi tin tự khai đúng bộ não đã sinh ra nó, và đầu khung được trả lại.
const CONTEXT_PATH_LABELS = {
	legacy: 'app.ctx_legacy',
	sources: 'app.ctx_sources',
	fast: 'app.ctx_fast',
	readonly: 'app.ctx_readonly',
	orchestrator: 'app.ctx_orchestrator',
	write: 'app.ctx_write',
	workflow: 'app.ctx_workflow',
	// Bot chuyên trách vốn nhẹ hơn cả mức Siêu tiết kiệm (không CLAUDE.md, không MEMORY.md,
	// không đặc tả tool) nên nó có tên riêng - gộp vào "Đầy đủ" là nói ngược hẳn sự thật.
	bot: 'app.ctx_bot',
};
function drawContextLine(msgNode, msgData) {
	// Có engine mà chưa có ctx_path thì VẪN vẽ: hai thứ đến từ hai chỗ khác nhau trong payload,
	// và bỏ cả dòng chỉ vì thiếu một nửa là mất luôn nửa đang có.
	if (!msgNode || !msgData || !(msgData.ctx_path || msgData.engine)) return;
	const existing = msgData.ctx_path === 'legacy';
	const prevTurn = msgNode.querySelector('.msg-ctx');
	if (prevTurn) prevTurn.remove();
	const target = document.createElement('div');
	// Lớp "saved" (tô khác) chỉ có nghĩa khi BIẾT lượt này đi đường tiết kiệm. Không có ctx_path
	// thì đừng đoán - gắn bừa là nói dối bằng màu sắc.
	target.className = 'msg-ctx' + (msgData.ctx_path && !existing ? ' saved' : '');
	// Bấm vào là sang trang Mức dùng, nơi có khối chọn mức ngay đầu trang - thấy chế độ đang
	// chạy mà không biết chỉnh ở đâu thì thông tin đó cũng chỉ để bực mình.
	target.dataset.usageGoto = 'usage';
	const segments = [];
	if (msgData.engine) {
		// Tên model cắt ngắn cho vừa dòng; tên đầy đủ nằm ở tooltip bên dưới.
		segments.push(
			(ENGINE_LABEL[msgData.engine] || msgData.engine) +
				(msgData.model ? ' · ' + shortModelName(msgData.model) : ''),
		);
	}
	if (msgData.ctx_path)
		segments.push(
			CONTEXT_PATH_LABELS[msgData.ctx_path] ? window.t(CONTEXT_PATH_LABELS[msgData.ctx_path]) : msgData.ctx_path,
		);
	// no token count on the line any more ; the Usage page has the numbers.
	target.textContent = segments.join(' · ');
	const notes = [];
	if (msgData.engine) {
		notes.push(window.t('app.ctx_engine', { model: msgData.model ? ': ' + msgData.model : '' }));
	}
	if (msgData.ctx_path) {
		notes.push(existing ? window.t('app.ctx_hint_full') : window.t('app.ctx_hint_saving'));
	}
	target.title = notes.join('\n');
	msgNode.appendChild(target);
}

async function updateTelegramStatus() {
	const target = document.getElementById('setTgStatus');
	if (!target) return;
	try {
		const str = await (await fetch('/telegram/status')).json();
		if (!str.enabled)
			target.innerHTML = ic('circle', { cls: 'ic-fill ic-dim' }) + ' ' + window.t('settings.tag_off');
		else if (!str.token_set)
			target.innerHTML = ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.tg_no_token');
		else
			target.innerHTML = str.running
				? ic('circle', { cls: 'ic-fill ic-ok' }) +
					' ' +
					window.t('kanban.st_running') +
					(str.chat_id
						? ' ' + window.t('app.tg_only_chat') + ' ' + str.chat_id
						: ' ' + window.t('app.tg_everyone'))
				: ic('loader') + ' ' + window.t('app.tg_not_running');
		// Menu lệnh "/" đặt hụt: bot vẫn chạy nên mọi thứ ở trên vẫn xanh, chỉ là gõ "/" trong
		// Telegram không sổ ra danh sách lệnh. Không nói ra thì không ai đoán được vì sao.
		if (str.loi_menu_lenh)
			target.innerHTML +=
				'<div class="set-note">' +
				ic('triangle-alert', { cls: 'ic-warn' }) +
				' ' +
				escapeHtml(str.loi_menu_lenh) +
				'</div>';
	} catch (err) {
		target.textContent = '';
	}
}

// ============================================
// Mức dùng (token Naota tự đo, đa nhà cung cấp) - panel sidebar
// ============================================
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
	const target = document.getElementById('usagePanel');
	if (!target) return;
	let obj;
	try {
		obj = await (await fetch('/usage')).json();
	} catch (err) {
		return;
	}
	// Hôm nay chưa có lượt nào → hiện TỔNG tích luỹ để không trống trơn.
	let source2 = obj.today,
		scopeLabel = window.t('app.usage_today');
	if ((!source2 || !(source2.items || []).length) && obj.all_time && (obj.all_time.items || []).length) {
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
	target.innerHTML = markup;
}

// Một dòng "đang tiết kiệm bao nhiêu" ngay dưới bảng Mức dùng.
//
// Vì sao đặt ở đây: panel này trả lời "tiêu bao nhiêu", nhưng con số đó vô nghĩa nếu không
// biết mình đang ở mức nào. Người dùng nhìn thấy 40k token mà không biết đáng lẽ là 400k, hay
// đáng lẽ chỉ 4k. Ghép hai thứ lại thì một liếc mắt là đủ hiểu.
//
// Cache 60 giây: refreshUsage chạy sau MỖI lượt chat, mà /runtime/muc phải dựng lại prompt
// thật để ước lượng - gọi mỗi lượt là tự bắt mình trả giá cho cái panel đo giá.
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
	// Ưu tiên số ĐO ĐƯỢC; chưa đủ dữ liệu thì mới dùng ước lượng, và nói rõ là ước lượng.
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

// Bấm vào dòng đó thì sang thẳng trang Mức dùng - đỡ phải đi tìm trong rail.
document.addEventListener('click', (ev) => {
	const gotoEl = ev.target && ev.target.closest && ev.target.closest('[data-usage-goto]');
	if (!gotoEl) return;
	try {
		window.Alpine.store('nav').go(gotoEl.dataset.usageGoto);
	} catch (failure) {}
});

// Nút thu nhỏ / mở to hộp MỨC DÙNG (nhớ trạng thái qua localStorage).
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

// ============================================
// Auth (đăng nhập) + Settings
// ============================================
const authOverlay = document.getElementById('authOverlay');
const settingsOverlay = document.getElementById('settingsOverlay');
let settingsSnapshot = null;

async function setupAuthPanel() {
	try {
		const str = await (await fetch('/auth/status')).json();
		if (str.auth_required && !str.authed) {
			authOverlay.classList.add('open'); // chặn cho tới khi đăng nhập
		}
	} catch (err) {}
}

// Gọi /auth/status với vài lần thử lại - app "Thêm vào màn hình chính" trên iPhone khởi
// động NGUỘI mỗi lần mở lại (tiến trình mạng mới tinh, không như tab Safari giữ ấm), nên
// lần gọi đầu hay timeout/lỗi trong lúc mạng chưa kịp lên. Trả về null (KHÔNG PHẢI {})
// khi hỏi mãi vẫn không được, để bên gọi phân biệt "chưa rõ" với "chắc chắn chưa đăng nhập".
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

// Cổng đăng nhập THỐNG NHẤT (thay initSetup+initAuth ở boot):
// - đã đăng nhập (hoặc local không bắt buộc) → onboarding tùy chọn.
// - public/đã đặt mật khẩu mà CHƯA có tài khoản → ÉP wizard tạo tài khoản (mật khẩu bắt buộc).
// - đã có tài khoản mà chưa đăng nhập → màn đăng nhập.
let wizardRequired = false;
async function setupAuthGate() {
	const str = await fetchAuthState();
	// null = hỏi server thất bại hẳn (mất mạng thật) - ĐỪNG ép màn đăng nhập lên trong lúc
	// cookie phiên rất có thể vẫn còn hợp lệ, chỉ là chưa hỏi được. Cứ để nguyên UI, mọi lệnh
	// gọi API thật sự (chat, file...) tự lộ ra nếu phiên đã hết hạn thật.
	if (!str) return;
	if (str.authed) {
		signedInHere = true;
		runSetupWizard();
		return;
	}
	if (str.needs_setup && str.setup_locked) {
		// The owner's password went missing (owner incident 2026-11-22): the server refuses a new account from here, so
		// show the sign-in page with the way back instead of a form anyone could have filled in. One short line stays out;
		// the steps to get back in fold into the (i) button (docs/quy-uoc-dev.md, "Chữ giải thích gập vào nút (i)").
		authOverlay.classList.add('open');
		const failure = document.getElementById('authErr');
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
						window.NaotaInfo.pair(escapeText(window.t('app.setup_locked_how')), window.t('info.more'))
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
			// A public server REQUIRES the admin account. Say so where the fields are, in normal ink,
			// instead of "(recommended) ... leave blank" at the top and a red line below the button
			// that reads like an error and is only seen after scrolling. Swapping the i18n key, not
			// just the text, keeps the right wording when the language changes.
			const swapText = (target, attrName, labelKey) => {
				if (!target) return;
				target.setAttribute(attrName, labelKey);
				if (attrName === 'data-i18n-ph') target.placeholder = window.t(labelKey);
				else target.textContent = window.t(labelKey);
			};
			swapText(wizardEl.querySelector('[data-i18n="wz.s2_rec"]'), 'data-i18n', 'wz.s2_req');
			swapText(wizardEl.querySelector('[data-i18n="wz.pass_note"]'), 'data-i18n', 'app.wz_mandatory');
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
document.getElementById('authSubmit').addEventListener('click', async () => {
	const codeBox = document.getElementById('authCodeWrap');
	const codeInput = document.getElementById('authCode');
	const form = new FormData();
	form.append('username', document.getElementById('authUser').value.trim());
	form.append('password', document.getElementById('authPass').value);
	if (codeInput && codeInput.value.trim()) form.append('code', codeInput.value.trim());
	const rememberBox = document.getElementById('authRemember');
	form.append('remember', rememberBox && !rememberBox.checked ? '0' : '1');
	const failure = document.getElementById('authErr');
	failure.textContent = '';
	try {
		const resp2 = await fetch('/auth/login', { method: 'POST', body: form });
		const obj = await resp2.json();
		if (obj.ok) {
			// The server accepted the password. If the browser did not keep the session cookie, a
			// reload shows this same empty form again with no error, which reads as "the right
			// password does not work" . Check before reloading.
			const str = await fetchAuthState(2, 300);
			if (str && str.authed === false) {
				failure.textContent = window.t('app.login_cookie_lost');
				return;
			}
			location.reload();
			return;
		}
		// needs_2fa = mật khẩu ĐÚNG rồi, chỉ còn thiếu mã. Hiện ô mã và đưa con trỏ vào đó luôn,
		// đừng bắt người ta tự nhận ra là có thêm một ô mới xuất hiện bên dưới.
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
// "Keep me signed in" box: this device remembers the last choice, so a borrowed device someone unticked once stays
// unticked next time. Only the tick is stored, never a name or password.
(() => {
	const panel = document.getElementById('authRemember');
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
// Eye button: lets the user check what they typed (a Hostinger customer could not tell a typo
// from a wrong env password). Focus stays in the field so Enter still signs in.
(() => {
	const eyeBtn = document.getElementById('authPassEye'),
		passInput = document.getElementById('authPass');
	if (!eyeBtn || !passInput) return;
	eyeBtn.addEventListener('mousedown', (ev) => ev.preventDefault());
	eyeBtn.addEventListener('click', () => {
		const reveal = passInput.type === 'password';
		passInput.type = reveal ? 'text' : 'password';
		eyeBtn.setAttribute('aria-pressed', reveal ? 'true' : 'false');
	});
})();
// Welcome wizard: one eye state for the two password boxes, so both can be read side by side to compare.
(() => {
	const pwInputs = ['wzPass', 'wzPass2'].map((sessId) => document.getElementById(sessId)).filter(Boolean);
	const eyeBtns = Array.from(document.querySelectorAll('#setupWizard .wz-pw-eye'));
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
	// Typing again clears the "do not match" line, so it never sits there after the fix.
	pwInputs.forEach((node) =>
		node.addEventListener('input', () => {
			const failure = document.getElementById('wzErr');
			if (failure && failure.textContent === window.t('app.pw_mismatch')) failure.textContent = '';
		}),
	);
})();
['authPass', 'authCode'].forEach((sessId) => {
	const target = document.getElementById(sessId);
	if (target)
		target.addEventListener('keydown', (ev) => {
			if (ev.key === 'Enter') document.getElementById('authSubmit').click();
		});
});

// ---- Settings ----
// Ô "Model Claude (khi dùng CLI)" nạp danh sách từ server thay vì ba lựa chọn ghi cứng trong
// index.html. Ghi cứng là một cái bẫy im lặng: dòng model mới (Fable) không có trong ô, mà
// gán `select.value` một giá trị không có option thì trình duyệt lặng lẽ nhả về "" - tức mở
// Cài đặt rồi bấm Lưu là model đang chạy bị đổi về Mặc định mà không ai nói gì.
async function loadClaudeModels(current) {
	const selection = document.getElementById('setClaudeModel');
	if (!selection) return;
	let idList = [];
	try {
		const obj = await (await fetch('/provider/models?provider=anthropic-cli')).json();
		idList = obj.models || [];
	} catch (err) {}
	if (current && idList.indexOf(current) < 0) idList.unshift(current); // model đang chạy luôn phải có mặt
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
		document.getElementById('setWsName').value = str.workspace_name || '';
		document.getElementById('setEngine').value = (str.model && str.model.engine) || 'cli';
		await loadClaudeModels((str.model && str.model.claude_model) || '');
		fetchOrModels((str.model && str.model.openrouter_model) || '');
		document.getElementById('setKeyHint').textContent =
			str.model && str.model.openrouter_key_set
				? window.t('app.saved_paren', { v: str.model.openrouter_key })
				: window.t('app.none_paren');
		document.getElementById('setTgEnabled').checked = !!(str.telegram && str.telegram.enabled);
		document.getElementById('setTgChat').value = (str.telegram && str.telegram.chat_id) || '';
		document.getElementById('setTgHint').textContent =
			str.telegram && str.telegram.token_set
				? window.t('app.saved_paren', { v: str.telegram.token })
				: window.t('app.none_paren');
		updateTelegramStatus();
		await refreshAuthRow();
	} catch (err) {}
}
// Đổ trạng thái tài khoản vào khối #quickSet. Đọc /auth/status chứ không dựa vào _settingsCache:
// khối này còn được NHÚNG sang trang Cài đặt của console (console.js renderSettings) mà đường đó
// KHÔNG đi qua openSettings(), nên cache rỗng - và cache rỗng thì nút Lưu tưởng là "chưa có tài
// khoản" rồi đi nhầm sang /auth/setup, nhận 400 "Đã có tài khoản". Đó đúng là lỗi bấm-Lưu-không-ăn.
async function refreshAuthRow() {
	const state2 = document.getElementById('setAuthState');
	if (!state2) return false;
	let item = {};
	try {
		item = await (await fetch('/auth/status')).json();
	} catch (err) {
		return false;
	}
	const ready = !item.needs_setup;
	state2.innerHTML = ready
		? ic('check', { cls: 'ic-ok' }) + ' ' + window.t('app.pw_set')
		: ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.pw_unset');
	const entry = document.getElementById('setAuthUser');
	if (entry && item.username) entry.value = item.username;
	const current = document.getElementById('setAuthCur');
	const currentLabel = document.getElementById('setAuthCurLbl');
	if (current) {
		current.hidden = !ready;
		if (!ready) current.value = '';
	}
	if (currentLabel) currentLabel.hidden = !ready;
	const prog = document.getElementById('setAuthPass');
	if (prog) prog.placeholder = ready ? window.t('app.pw_ph_change') : window.t('app.pw_ph_set');
	// The server refuses to turn off login on a public server, so do not offer it there.
	const disableBtn = document.getElementById('disableAuthBtn');
	if (disableBtn) disableBtn.hidden = !ready || !!item.require_login;
	return ready;
}
window.__naotaRefreshAuthRow = refreshAuthRow;

// Turn off login (security report C2): the server wants the current password and, with
// 2FA on, a code. Shared by both account surfaces (this settings block and console.js renderAccount).
// Returns {ok, error}; ok=false with no error means the user cancelled.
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
				? ic('check', { cls: 'ic-ok' }) + ' ' + window.t('proj.instr_saved')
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
		.getElementById('settingsClose')
		.addEventListener('click', () => settingsOverlay.classList.remove('open'));
	settingsOverlay.addEventListener('click', (ev) => {
		if (ev.target === settingsOverlay) settingsOverlay.classList.remove('open');
	});

	document.getElementById('saveGeneral').addEventListener('click', (ev) => {
		postSetting(
			'general',
			{ workspace_name: document.getElementById('setWsName').value.trim() },
			ev.target,
		).then(() => {
			const wsNameEl = document.getElementById('workspaceName');
			if (wsNameEl) wsNameEl.textContent = document.getElementById('setWsName').value.trim() || 'NAOTA';
		});
	});
	document.getElementById('saveModel').addEventListener('click', (ev) => {
		const selection = document.getElementById('setOrModelSel');
		const orModelId =
			selection.value === '__custom__' ? document.getElementById('setOrModel').value.trim() : selection.value;
		const obj = {
			engine: document.getElementById('setEngine').value,
			claude_model: document.getElementById('setClaudeModel').value,
			openrouter_model: orModelId,
		};
		const keyName = document.getElementById('setOrKey').value.trim();
		if (keyName) obj.openrouter_key = keyName;
		postSetting('model', obj, ev.target).then(() => {
			document.getElementById('setOrKey').value = '';
			showSettings();
		});
	});
	// Dropdown model OpenRouter: chọn custom → hiện ô nhập tay
	document.getElementById('setOrModelSel').addEventListener('change', (ev) => {
		document.getElementById('setOrModel').style.display =
			ev.target.value === '__custom__' ? 'block' : 'none';
	});
	document.getElementById('loadModelsBtn').addEventListener('click', (ev) => {
		ev.preventDefault();
		const current = document.getElementById('setOrModelSel').value;
		fetchOrModels(
			current === '__custom__' ? document.getElementById('setOrModel').value.trim() : current,
			true,
		);
	});
	document.getElementById('saveTelegram').addEventListener('click', (ev) => {
		document.getElementById('setTgEnabled').checked = true; // "Lưu & bật" = luôn bật
		const obj = { enabled: true, chat_id: document.getElementById('setTgChat').value.trim() };
		const turn2 = document.getElementById('setTgToken').value.trim();
		if (turn2) obj.token = turn2;
		postSetting('telegram', obj, ev.target).then(() => {
			document.getElementById('setTgToken').value = '';
			setTimeout(() => {
				showSettings();
				updateTelegramStatus();
			}, 600);
		});
	});
	// Toggle bật/tắt tức thì (off → dừng bot, on → chạy lại)
	document.getElementById('setTgEnabled').addEventListener('change', async (evt) => {
		const form = new FormData();
		form.append('section', 'telegram');
		form.append('data', JSON.stringify({ enabled: evt.target.checked }));
		try {
			await fetch('/settings', { method: 'POST', body: form });
		} catch (err) {}
		setTimeout(updateTelegramStatus, 600);
	});
	document.getElementById('testTelegram').addEventListener('click', async (ev) => {
		const button = ev.target;
		button.disabled = true;
		const prevTurn = button.textContent;
		button.textContent = window.t('app.sending');
		try {
			const resp2 = await (await fetch('/telegram/test', { method: 'POST' })).json();
			button.innerHTML = resp2.ok
				? resp2.total > 1
					? `${ic('check', { cls: 'ic-ok' })} ${window.t('app.tg_sent_n', { sent: Number(resp2.sent) || 0, total: Number(resp2.total) || 0 })}` +
						(resp2.error ? ' ' + window.t('app.tg_has_err') : '')
					: ic('check', { cls: 'ic-ok' }) + ' ' + window.t('app.tg_sent')
				: ic('triangle-alert', { cls: 'ic-warn' }) +
					' ' +
					escapeHtml(resp2.error || window.t('app.err_low'));
		} catch (err) {
			button.innerHTML = ic('triangle-alert', { cls: 'ic-warn' }) + ' ' + window.t('app.err_net_low');
		}
		setTimeout(() => {
			button.textContent = prevTurn;
			button.disabled = false;
		}, 2500);
	});
	document.getElementById('savePassword').addEventListener('click', async (ev) => {
		const userName = document.getElementById('setAuthUser').value.trim();
		const passEl = document.getElementById('setAuthPass').value;
		// the new password is typed twice, so one typo cannot lock the owner out.
		const confirmEl = document.getElementById('setAuthPass2');
		const passAgainEl = confirmEl ? confirmEl.value : passEl;
		const currentEl = document.getElementById('setAuthCur');
		const button = ev.target;
		const prevTurn = button.textContent;
		const report = (passed, text2) => {
			button.innerHTML =
				(passed ? ic('check', { cls: 'ic-ok' }) : ic('triangle-alert', { cls: 'ic-warn' })) +
				' ' +
				escapeHtml(text2);
			button.disabled = false;
			setTimeout(() => {
				button.textContent = prevTurn;
			}, 3000);
		};
		// Hỏi trạng thái TƯƠI ngay lúc bấm. Trang Cài đặt của console nhúng khối này mà không gọi
		// openSettings(), nên tin vào _settingsCache là đi nhầm nhánh và bấm Lưu không ăn.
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
			// Lần đầu đặt mật khẩu → /auth/setup (cấp cookie luôn)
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
					document.getElementById('setAuthPass').value = '';
					if (confirmEl) confirmEl.value = '';
					showSettings();
				}
			} catch (failure) {
				report(false, window.t('app.err_net_low'));
			}
			return;
		}
		// Đã có tài khoản → ĐỔI qua /auth/password (đòi mật khẩu hiện tại). /auth/setup là đường
		// lần-đầu, gọi nó ở đây chỉ nhận về "Đã có tài khoản - hãy đăng nhập".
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
				document.getElementById('setAuthPass').value = '';
				if (confirmEl) confirmEl.value = '';
				if (currentEl) currentEl.value = '';
				refreshAuthRow();
			}
		} catch (failure) {
			report(false, window.t('app.err_net_low'));
		}
	});
	document.getElementById('logoutBtn').addEventListener('click', async () => {
		await fetch('/auth/logout', { method: 'POST' });
		location.reload();
	});
	document.getElementById('disableAuthBtn').addEventListener('click', async (ev) => {
		const currentEl = document.getElementById('setAuthCur');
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
// Lối thoát khi quên mật khẩu (trên màn đăng nhập)
if (document.getElementById('authForgot')) {
	document.getElementById('authForgot').addEventListener('click', () => {
		const resp2 = document.getElementById('authResetInfo');
		resp2.style.display = resp2.style.display === 'none' ? 'block' : 'none';
	});
}

// ---- OpenRouter: tải danh sách model động ----
let orModelsReady = false;
async function fetchOrModels(storedVal, forced) {
	const selection = document.getElementById('setOrModelSel');
	const modelInput = document.getElementById('setOrModel');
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
	// Chọn model đã lưu nếu có trong list, ngược lại dùng custom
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

// ---- Bộ cài đặt lần đầu ----
function formFromObject(frame) {
	const fileObj = new FormData();
	Object.entries(frame).forEach(([keyName, val2]) => fileObj.append(keyName, val2));
	return fileObj;
}
async function runSetupWizard() {
	try {
		const str = await (await fetch('/settings')).json();
		// Đã setup, đã có tài khoản, hoặc bị chặn auth (đang ở màn đăng nhập) → không hiện wizard
		if (str.setup_done || (str.auth && str.auth.has_password) || str.auth_required) return false;
		document.getElementById('wzWsName').value = str.workspace_name || '';
		document.getElementById('setupWizard').classList.add('open');
		return true;
	} catch (err) {
		return false;
	}
}
if (document.getElementById('wzFinish')) {
	document.getElementById('wzFinish').addEventListener('click', async () => {
		const failure = document.getElementById('wzErr');
		failure.textContent = '';
		const ws = document.getElementById('wzWsName').value.trim();
		const userName = document.getElementById('wzUser').value.trim();
		const passEl = document.getElementById('wzPass').value;
		const provider =
			(document.querySelector('input[name="wzprov"]:checked') || {}).value || 'anthropic-cli';
		const button = document.getElementById('wzFinish');
		button.disabled = true;
		button.textContent = window.t('settings.saving');
		// Ô mã thiết lập nằm ở mục 2, còn nút bấm và dòng báo lỗi nằm tít dưới đáy. Bỏ trống rồi
		// bấm thì người dùng chỉ thấy một dòng đỏ ở đáy, không thấy ô nào đang trống - có người
		// còn không biết là CÓ một ô như vậy. Nên khi lỗi phải KÉO MÀN HÌNH tới đúng ô đó.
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
		// 2026-11-11 (owner): the password is typed twice. Checked before anything is sent, so a typo never becomes the
		// password of a fresh install. A password left empty on purpose (personal machine) needs both boxes empty.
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
				// Mã thiết lập đã bỏ: lần đầu chỉ cần tên + mật khẩu. Lỗi còn lại là mật
				// khẩu (quá ngắn...) nên kéo về đúng ô mật khẩu.
				if (!obj.ok) {
					return probeEmptyAnswer(
						document.getElementById('wzPass'),
						obj.error || window.t('app.wz_pw_err'),
					);
				}
			}
			// Timezone: what "today" means for every report and reminder from the first chat on. Saved after the account so the
			// call is authorised. Not a stop: the account already exists by now, and a refusal (a name the server's tz database
			// lacks, which the browser list makes very unlikely) leaves the default, still changeable in Settings.
			const tzSelect = document.getElementById('wzTz');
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
					data: JSON.stringify({ workspace_name: ws, setup_done: true }),
				}),
			});
			const PROVIDER_DEFAULT_MODEL = {
				'anthropic-cli': 'sonnet',
				'openai-oauth': 'gpt-5.5',
				'openrouter': 'openai/gpt-4o-mini',
			};
			const modelPrefs = { main: { provider: provider, model: PROVIDER_DEFAULT_MODEL[provider] || 'sonnet' } };
			const orKeyValue = (document.getElementById('wzOrKeyInput') || {}).value;
			if (provider === 'openrouter' && orKeyValue && orKeyValue.trim()) modelPrefs.openrouter_key = orKeyValue.trim();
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

// Wizard - timezone. Starts on the browser's own timezone, which is right for almost everyone installing on
// their own computer; on a VPS the server clock is usually UTC, which is exactly why this asks the browser and not the server.
(function () {
	const selection = document.getElementById('wzTz');
	if (!selection || !window.NaotaTz) return;
	const nowTs = document.getElementById('wzTzNow');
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
	// 2026-11-12: the list is built when the wizard opens, not on every start of the app. Building it asks the browser
	// for the clock of some 420 timezones (measured: about 100 ms on a desktop, several times that on a phone), and it
	// ran at each start and again when the dictionary arrived, for a wizard an installed Naota never shows again.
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

// Wizard - chọn nhà cung cấp (card radio) + hiện ô key OpenRouter + gợi ý cách kết nối
(function () {
	const providerCards = document.querySelectorAll('#wzProv .wz-card');
	if (!providerCards.length) return;
	const orKeyBox = document.getElementById('wzOrKey');
	const hintEl = document.getElementById('wzProvHint');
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

// ============================================
// Boot
// ============================================
setupAuthGate();
updateUsage();
connect();
startStarfield();
setTimeout(graphIfHome, 4000); // the graph itself starts from NaotaCockpit.firstPage / veManChinh
pumpLevel();
fetchMemoryStats();
loadBrainStats();
probeVault();
// Mặc định: tải lại trang (hoặc mở thêm tab) thì VÀO LẠI ĐÚNG HỘI THOẠI ĐANG DỞ.
// từng đổi thành luôn mở khung trống; dùng thật thì mỗi lần F5 lại mất mạch chuyện
// đang nói, phải vào Lịch sử bấm lại. Muốn khung trống thì bấm nút + (hội thoại mới).
// Khôi phục lấy từ localStorage nên hiện tức thì, giữ nguyên cả ảnh đính kèm lẫn chip chọn
// đáp án - thứ mà tải lại từ server (/sessions) không có. savedSessionId sống lại theo, nên
// lượt đang chạy nền của phiên này vẫn stream tiếp vào đúng khung sau khi tải lại.
reloadSession();
// File ghim sống qua F5 luôn - tải lại trang mà mất file đang làm việc thì đúng cái phiền
// mà khôi phục hội thoại ở trên sinh ra để tránh.
restorePinState();
drawChips();

// ============================================
// "Mở như app" (cài PWA) - desktop lẫn Android, không chỉ mobile.
// Chrome/Edge bắn beforeinstallprompt khi manifest đủ điều kiện cài (icon PNG vuông có
// sizes - xem manifest.json). Giữ event lại rồi hiện nút trên thanh trạng thái; bấm nút
// mới bung hộp cài của trình duyệt. Safari/Firefox không có event → nút không hiện,
// iOS vẫn đi đường Share → Thêm vào màn hình chính như cũ.
// ============================================
(() => {
	const button = document.getElementById('installAppBtn');
	if (!button) return;
	let installPrompt = null;
	const isInstalled = () => {
		try {
			return (
				window.matchMedia('(display-mode: standalone)').matches ||
				window.navigator.standalone === true
			); // iOS standalone cũ
		} catch (err) {
			return false;
		}
	};
	window.addEventListener('beforeinstallprompt', (ev) => {
		ev.preventDefault(); // chặn mini-infobar tự bung trên Android, để nút của mình chủ động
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
		button.hidden = true; // từ chối thì trình duyệt sẽ bắn lại event ở phiên sau, nút tự hiện lại
	});
	window.addEventListener('appinstalled', () => {
		installPrompt = null;
		button.hidden = true;
	});
	// Mở cho install-nudge.js dùng chung ĐÚNG một event beforeinstallprompt này. Trình duyệt
	// chỉ bắn nó MỘT lần mỗi phiên và chỉ dùng lại được một lần, nên hai nơi cùng bắt là một
	// nơi mất - phải đi qua cùng một chỗ giữ.
	window.NaotaInstall = {
		daLaApp: isInstalled,
		coHopCai: () => !!installPrompt,
		moHopCai: async () => {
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
