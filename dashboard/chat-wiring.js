// Joins the chat pane (chat-frame.js) to the rest of the page: gives it the drawing, scrolling,
// commands, partners and other parts it asks for by name. The voice part comes from app.js,
// which calls NaotaChatWiring.start() once, in its boot section.
(() => {
	'use strict';

	const byId = (id) => document.getElementById(id);
	const has = (thing, job) => !!thing && typeof thing[job] === 'function';
	const frame = () => window.NaotaChatFrame;
	const roleOf = (rec) => (rec.role === 'user' ? 'user' : 'assistant');

	let follow = null; // chat-follow.js on #chatArea
	let reactions = null; // chat-reactions.js on #chatArea
	let suggest = null; // suggest.js on the chat box
	let enterWatch = null;
	let card = null; // resume-card.js

	// ---- words, scrolling, message tools ----------------------------------------------------
	const md = {
		render: (text, { brain, version }) =>
			window.mdToHtml(text, brain || undefined, version ? { anhV: String(version) } : undefined),
		safeCut: (text, from) => (window.NaotaStreamCut ? window.NaotaStreamCut(text, from) : 0),
		copyText: (text) => window.NaotaVisibleMarkdown(text),
	};
	const scroll = {
		toEnd: () => follow.toBottom(),
		arrived: () => follow.grew(),
		release: () => follow.release(),
		steady: (work) => follow.edit(work),
		button: () => follow.button,
	};

	const tools = () => window.NaotaMessageActions;
	const words = () => window.NaotaMessageText;
	const msg = {
		buttons: ({ role, text, ts, pinned }) =>
			tools().html.actionRow({ mine: role === 'user', text, ts, pinned }),
		userBody: (text) => innerWords(tools().html.userBody(text)),
		isLong: (text) => words().isLong(text),
		foldButton: () => tools().html.foldButton(true),
		joinQuote: (quote, text) => words().composeQuote(quote.text, text),
		splitQuote(text) {
			const parts = words().splitQuote(text);
			return { quote: parts.quote ? { text: parts.quote } : null, text: parts.rest };
		},
		quotePreview: (quote) => words().previewQuote(quote.text),
		selectionIn: (el) => tools().selectedText(el),
		quoteAt(node) {
			const block = node.closest('.tin-nguoi2 .na-uquote');
			return block ? { block, message: block.closest('.msg') } : null;
		},
		// true once it was found, or is being looked for further up by quote-jump.js itself.
		goToSource({ block, message }) {
			const area = byId('chatArea');
			const chatId = window.NaotaSessions.current();
			window.NaotaQuoteJump.jump({
				quote: words().splitQuote(message.dataset.text || '').quote || block.textContent,
				messages: () => window.NaotaQuoteJump.above(area.querySelectorAll('.msg'), message),
				textOf: (el) => el.querySelector('.bubble'),
				skip: '.ma-dau, script, style, svg, textarea, select, [aria-hidden="true"]',
				scroller: area,
				loadOlder: () => window.NaotaSessions.older(),
				hasOlder: () => window.NaotaChatPinHost.hasOlder(),
				alive: () => window.NaotaSessions.current() === chatId,
				flashClass: 'quote-flash',
			});
			return true;
		},
		copy: (text) => tools().copy(text),
		showPinned(el, on) {
			const button = el.querySelector('.tin-lam1[data-act="pin"]');
			if (!button) return;
			button.classList.toggle('on', on);
			window.NaotaChatKit.relabel(button.parentNode); // the words follow the class
		},
		showReading: (button) => window.NaotaChatKit.relabel(button.parentNode),
		enterSends: (event) => window.NaotaEnterKey.isSend(event, enterWatch),
		watchTyping(box) {
			enterWatch = window.NaotaEnterKey.watch(box);
		},
	};
	// The tools draw the whole body; the chat pane brings its own .utext around it.
	const innerWords = (html) => {
		const holder = document.createElement('div');
		holder.innerHTML = html;
		const body = holder.querySelector('.utext');
		return body ? body.innerHTML : '';
	};

	const isNote = (el) => el.classList.contains('tin-nho');
	const reacting = {
		attach: (el, rec) => reactions.register(el, rec, { fresh: true, saved: !isNote(el) }),
		bubbleDone(el, rec) {
			if (el) reactions.bubbleDone(window.NaotaSessions.current(), el, rec);
		},
		turnDone: (chatId) => reactions.turnDone(chatId),
		saved: (packet) => reactions.onTurnSaved(packet),
		owner: (packet) => reactions.onReaction(packet),
		agent: (packet) => reactions.onAgentReaction(packet),
		resync: () => reactions.refresh(),
	};

	// ---- steps, cards, questions with buttons ---------------------------------------------------
	const lastFrame = new WeakMap(); // steps -> the frame that made them, for the running line
	const steps = {
		take(state, packet) {
			const next = window.NaotaSteps.nhan(state, packet);
			if (next && typeof next === 'object') lastFrame.set(next, packet);
			return next;
		},
		count: (state) => window.NaotaSteps.tomTat(state).so,
		worth: (state) => window.NaotaSteps.tomTat(state).hien,
		current: (state) =>
			state && lastFrame.has(state) ? window.NaotaSteps.nhanDong(lastFrame.get(state)) : '',
		plan: (state) => window.NaotaSteps.planLine(state),
		draw: (old, state, running) => window.NaotaSteps.ve(old, state, running),
	};
	const cardKind = (owner, field) => ({
		split(text) {
			const part = window[owner];
			if (!part) return null;
			const got = part.tach(text);
			const data = got[field];
			return { text: got.clean, data: Array.isArray(data) && !data.length ? null : data };
		},
		draw(data, el) {
			(Array.isArray(data) ? data : [data]).forEach((one) => window[owner].ve(el, one));
		},
	});
	const cards = {
		kinds: [
			cardKind('NaotaViec', 'viec'),
			cardKind('NaotaResonance', 'cards'),
			cardKind('NaotaNho', 'nho'),
			cardKind('NaotaDoi', 'doi'),
		],
	};
	let keepAskForLater = null; // app.js: while an answer is read aloud its buttons wait for the end
	const asks = {
		split(text) {
			const got = window.NaotaAsk.extract(text);
			return { text: got.clean, ask: got.ask };
		},
		draw: (ask, { live, el }) => {
			if (!keepAskForLater(el, ask)) window.NaotaAsk.render(el, ask, live);
			return null;
		},
		lockAll: () => window.NaotaAsk.freezeAll(),
	};

	// ---- a question kept until the plan opens again ------------------------------------------------
	function resumeCard() {
		if (!card && window.NaotaResumeCard)
			card = window.NaotaResumeCard.create({
				send: (packet) => window.NaotaWsSend(packet),
				lastBubble() {
					const last = frame().lastAnswer();
					return last ? last.querySelector('.bubble') || last : null;
				},
				currentChat: () => window.NaotaSessions.current() || '',
			});
		return card;
	}
	const resume = {
		frame(packet, where) {
			const el = where && where.el;
			resumeCard().handle(packet, {
				chat: where && where.sid,
				bubble: (el && el.querySelector('.bubble')) || el || null,
			});
		},
		hello: (resumes) => resumeCard().handle({ type: 'hello', resumes: resumes || [] }),
		opened: (chatId, busy) => resumeCard().opened(chatId, { busy }),
		turnDone: (chatId) => resumeCard().turnEnded(chatId),
	};

	// ---- slash commands, goals, partners -------------------------------------------------------------
	const commands = {
		parse(text) {
			const got = window.NaotaSlash.route(text);
			switch (got.type) {
				case 'skill':
					return { type: 'skill', message: got.message };
				case 'system':
					return { type: 'command', cmd: got.cmd, arg: got.arg };
				case 'session':
					return { type: 'session', name: got.cmd };
				case 'agent':
				case 'workflow':
					return { type: got.type === 'agent' ? 'partner' : 'workflow', slug: got.slug, message: got.message };
				default:
					return { type: 'text' };
			}
		},
		looksUnknown: (text) => has(window.NaotaSlash, 'lamMoi') && window.NaotaSlash.coLenhLa(text),
		reload: () => window.NaotaSlash.lamMoi(),
		forget: () => window.NaotaSlash.boCache(),
		run: (cmd, arg) => window.NaotaLenh.chay(cmd, arg),
	};
	const lenh = () => window.NaotaLenh;
	const goal = {
		active: (chatId) => lenh().dangCoMucTieu(chatId),
		sent(chatId, text, options) {
			if (options && options.prefix) lenh().daGui(chatId, options);
			else lenh().chenNgang(chatId, text);
		},
		steered: (chatId, text) => lenh().gopBoSung(chatId, text),
		steerRead: (chatId) => lenh().boSungDaDoc(chatId),
		pause: (chatId) => lenh().tamDungVi(chatId),
		stop: () => lenh().dungMucTieu(),
		failed: (chatId) => lenh().baoLoi(chatId),
		splitEnd(text) {
			const got = lenh().tachMucTieu(text);
			return { text: got.clean, end: got.goal };
		},
		roundEnded: (chatId, end, asked) => lenh().ghiNhan(chatId, end, !!asked),
		async turnDone(chatId, why) {
			// The answer came while the line was down: its closing line is on the server only.
			if (why === 'lost' && lenh().dangCoMucTieu(chatId)) await readRound(chatId);
			lenh().hetLuot(chatId);
		},
		readRound: (text) => lenh().docVong(text),
		drawRound(rec) {
			const el = document.createElement('div');
			el.className = 'msg tin-muctieu-vong';
			el.innerHTML = lenh().vongHtml(rec.goalRound, !!rec.born && lenh().dangCoMucTieu());
			return el;
		},
	};
	async function readRound(chatId) {
		try {
			const got = await fetch(`/sessions/${encodeURIComponent(chatId)}?limit=1&tools=0`);
			const last = ((await got.json()).messages || []).pop();
			if (!last || last.role !== 'assistant') return;
			const parts = lenh().tachMucTieu(last.content || '');
			lenh().ghiNhan(chatId, parts.goal, !!window.NaotaAsk.extract(parts.clean).ask);
		} catch (err) {
			// No answer from the server: the goal decides without it.
		}
	}

	const partners = () => window.NaotaWorkspace;
	const team = {
		ready: () => !partners() || partners().canSend(),
		async open({ kind, slug }) {
			if (!partners()) {
				if (!window.NaotaNapCham) return false;
				await window.NaotaNapCham.cho('congviec');
			}
			if (!partners()) return false;
			return partners().openCommand(kind === 'partner' ? 'agent' : 'workflow', slug);
		},
		workflowEvent: (packet) => partners() && partners().onWfEvent(packet),
		turnDone: (chatId) => partners() && partners().onTurnDone(chatId),
	};
	const bind = {
		project: (chatId) => (window.NaotaProjects && window.NaotaProjects.claim(chatId)) || null,
		model(chatId) {
			window.NaotaModelBar.claimPending(chatId);
		},
		repo: (chatId) => (window.NaotaGithubRepos && window.NaotaGithubRepos.claimPending(chatId)) || null,
		route: (packet) => window.NaotaModelBar.noteRoute(packet.session_id, packet),
		sent(chatId) {
			window.NaotaModelBar.noteStamped(chatId);
		},
	};

	// ---- suggestions in the empty box ---------------------------------------------------------------
	const box = () => byId('chatInput');
	const suggestion = {
		async ask({ sid, messages }) {
			if (!suggest) return;
			await suggest.suggest(messages.map((m) => ({ role: roleOf(m), text: m.text })));
			if (window.NaotaSessions.current() !== sid) suggest.discard();
		},
		drop: () => suggest && suggest.discard(),
		redraw: () => suggest && suggest.redraw(),
		key: (event) => !!suggest && suggest.handleKey(event),
	};
	function startSuggest(voice) {
		if (!window.NaotaSuggest) return;
		suggest = window.NaotaSuggest.attach({
			field: box,
			composing: () => !!enterWatch && enterWatch.busy(),
			maxHeight: () =>
				document.body.classList.contains('on-chat') ? Math.round(window.innerHeight * 0.4) : 200,
			// Nothing is proposed while dictation or a call types into the box, or nobody types there.
			quiet: () =>
				voice.inCall() ||
				!!document.querySelector('#hudVoice.dictating') ||
				document.activeElement !== box(),
		});
	}

	// ---- everything else ----------------------------------------------------------------------------
	const page = () => {
		try {
			return window.Alpine.store('nav').active || '';
		} catch (err) {
			return '';
		}
	};
	const PAGE_NAMES = { connections: 'mcp' };
	const openPage = (name) => {
		const id = PAGE_NAMES[name] || name;
		try {
			window.Alpine.store('nav').go(id);
		} catch (err) {
			location.hash = '#p=' + id;
		}
	};

	function build(app) {
		const { picker } = app;
		keepAskForLater = app.keepAsk;
		return {
			md,
			scroll,
			msg,
			reactions: reacting,
			steps,
			cards,
			asks,
			resume,
			commands,
			goal,
			team,
			bind,
			suggest: suggestion,
			voice: app.voice,
			brain: {
				current: () => app.brain(),
				has: (value) => [...picker.options].some((option) => option.value === value),
				nameOf(value) {
					const option = [...picker.options].find((one) => one.value === value);
					return option ? option.dataset.brainName || option.textContent.trim() : '';
				},
				select(value) {
					picker.value = value;
					picker.dispatchEvent(new Event('change'));
				},
			},
			page: { current: page, borrowed: () => app.borrowed() },
			nav: { go: openPage },
			upload: {
				async send(job) {
					const got = await window.naotaUpload.send(job);
					if (!got.answered) return got;
					let body = null;
					try {
						body = JSON.parse(got.body);
					} catch (err) {
						// An error page instead of JSON.
					}
					return { ...got, body };
				},
			},
			paste: { ask: (job) => window.askLongPaste(job) },
			store: window.NaotaChatCache,
			misc: {
				tell: (text) => alert(text),
				openLogin: (expired) => app.openLogin(expired),
				reportError(place, error) {
					if (window.NaotaLoiMayKhach) window.NaotaLoiMayKhach.report('chat.' + place, error);
				},
				costLine: (el, packet) => app.costLine(el, packet),
				readBatch: (chatId) => window.NaotaFetchGop.visit('chat', { sid: chatId }),
				chatRead: (chatId) => window.NaotaInbox && window.NaotaInbox.docPhien(chatId),
				bell(packet) {
					const here = packet.session_id && packet.session_id === window.NaotaSessions.current();
					if (window.NaotaInbox && !here) window.NaotaInbox.refresh();
				},
				uiAction: (packet) => window.NaotaUiActions.handle(packet),
				mascot(mood) {
					if (has(window.NaotaPet, 'react')) window.NaotaPet.react(mood);
				},
				learn: () => app.learn(),
				inviteStar: () => window.NaotaStar && window.NaotaStar.moment('work'),
				limitRing: () => window.NaotaPlanLimit && window.NaotaPlanLimit.refresh(),
				closeModelMenus() {
					const models = byId('mbPop');
					if (models) models.hidden = true;
				},
				refreshJobs: () => window.NaotaBackground && window.NaotaBackground.refresh(),
				clearJobs: () => window.NaotaBackground && window.NaotaBackground.reset(),
				refreshUsage: () => app.usage(),
				forgetPages: () => window.NaotaFetchGop.forget(),
			},
		};
	}

	// ---- the message tools borrow from the chat ----------------------------------------------------------
	function connectTools(area) {
		const host = () => window.NaotaChatPinHost;
		window.NaotaChatKit.connect({
			chatId: () => window.NaotaSessions.current(),
			hasOlder: () => host().hasOlder(),
			loadingOlder: () => host().busy(),
			async loadOlder() {
				const more = await host().loadOlder();
				// Nothing came although more exist: that page did not arrive.
				if (!more && host().hasOlder()) throw new Error('older messages did not load');
				return more;
			},
			setPinMark: (mid, on) => host().mark(mid, on),
			assistantName: () =>
				(has(partners(), 'currentName') && partners().currentName()) || '',
			stripHidden: (text) => window.NaotaVisibleMarkdown(text),
			brain: () => window.NaotaSessions.brain(),
			saveRecords: () => frame().save(),
			stopFollowing: () => follow.release(),
		});
		tools().attach(); // "Xem tiếp" and the labels, for every chat on the page
		reactions = window.NaotaChatReactions.create({
			scroller: area,
			liveBubble() {
				const { turns, room } = frame().cx;
				const turn = turns.live.get(room.cur.sid);
				return (turn && ((turn.rec && turn.rec.el) || turn.bubble)) || null;
			},
		});
		// Phones: hold the reaction corner for the six emoji, swipe a message left to quote it.
		window.NaotaMessageGestures.attach(area, {
			hold: window.NaotaHoldSheet.holder(
				(node) => node.closest('.camxuc-tro .nmsg-rx-btn'),
				(corner) => {
					const el = corner.closest('.msg');
					return {
						message: el,
						bubble: el.querySelector('.bubble'),
						reactions: {
							value: reactions.valueOf(el),
							pick: (value, target) => reactions.choose(target, value),
						},
						find: (mid) =>
							[...area.querySelectorAll('.msg-naota[data-mid]')].find((one) => one.dataset.mid === mid),
					};
				},
			),
			swipe: {
				message: window.NaotaMessageGestures.hasQuote('.msg'),
				fire: window.NaotaMessageGestures.pressQuote,
			},
		});
	}

	// A new message rises 6px into place (fadeIn in style.css), and the chat gets a little shorter on
	// every frame of it. Looking on each frame lets chat-follow.js see that it is not the owner
	// scrolling up.
	function watchRise(area) {
		let endsAt = 0;
		const look = () => {
			follow.isFollowing();
			if (performance.now() < endsAt) requestAnimationFrame(look);
		};
		area.addEventListener('animationstart', (event) => {
			if (event.animationName !== 'fadeIn') return;
			const idle = endsAt < performance.now();
			endsAt = performance.now() + 300;
			if (idle) requestAnimationFrame(look);
		});
	}

	function start(app) {
		const area = byId('chatArea');
		follow = window.followChat(area, {
			message: '.msg',
			tools: '.tin-lam, .camxuc-tro',
			key: 'data-mid',
			id: 'moiTinNut',
		});
		watchRise(area);
		connectTools(area);
		window.NaotaChatFrame.setAiWords({
			openFile:
				'Đây là file người dùng ĐANG LÀM VIỆC TRÊN ĐÓ - coi như đầu vào của cuộc trò chuyện này. Đọc nó trước khi trả lời. Khi được yêu cầu sửa/viết thêm/dọn lại mà không nói rõ file nào thì ghi thẳng vào chính file này.',
			readFiles:
				'Mặc định: chỉ đọc file rồi trả lời, KHÔNG tự lưu đi đâu.\nCHỈ khi user yêu cầu rõ (vd "lưu vào source", "ingest", "ghi vào second brain") thì mới: chuyển thành .md (ảnh thì đọc hiểu + mô tả) lưu vào Sources="{sources}" (ảnh gốc chuyển vào Attachments="{attachments}"), kèm frontmatter source.',
			fileOnly: 'Hãy đọc (các) file trên và phản hồi / tóm tắt nội dung chính.',
		});
		window.NaotaChatFrame.start(build(app));
		startSuggest(app.voice);
	}

	// app.js looks at the voice several times a second; the buttons are set again only on a change.
	let seen = '';
	function syncButtons() {
		const door = frame().voice;
		const { voice } = frame().hosts || {};
		if (!door || !voice) return;
		const now = `${voice.inCall()} ${voice.speakerBusy()}`;
		if (now === seen) return;
		seen = now;
		door.sync();
	}

	window.NaotaChatWiring = {
		start,
		syncButtons,
		grew: () => follow && follow.grew(),
	};
})();
