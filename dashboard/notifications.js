/*
	Two feeds sit behind the navbar bell, and they stay apart on purpose.

	Mine (/inbox) holds private results: background jobs, scheduled reports. The server keeps their
	read state, so the phone and the desktop show one count, and a click returns to the chat that
	asked, where the whole answer is.
	News (/notifications) holds releases and community posts, the same for everyone. Its read state
	is on the server as well (/notifications/read); localStorage only keeps a copy, pushed up once.

	Merged into one list, a real job result would drown under a heap of changelog lines.
*/
(function () {
	var READ_KEY = 'naota.notifications.read';
	var INIT_KEY = 'naota.notifications.initialized';
	// News closed with its X. The changelog feed cannot drop an entry, so this device keeps the id and
	// never lists it again, not even under "Show read".
	var HIDE_KEY = 'naota.notifications.hidden';
	var FILTER_KEY = 'naota.notifications.filter';
	// A few dozen entries come in the feed, so remembering the newest 300 ids is plenty.
	var REMEMBERED_IDS = 300;
	// How long the pages get to redraw once the brain picker has changed.
	var BRAIN_SWITCH_WAIT_MS = 450;
	var FILTERS = ['need', 'done', 'remind', 'news'];
	// Inbox groups that wait for the owner (the "need" filter).
	var OWNER_GROUPS = { question: 1, chatbot: 1, connection: 1, incident: 1, cost: 1 };
	var HTML_ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

	// Shared with bell-panel.js. f: the filter (all, need, done, remind, news). view: list, filtered
	// (what Naota Core kept quiet) or filter (its settings). menu: the filter menu is open. pop: the
	// notice whose "..." menu is open. xemDaDoc: the "Show N read" link, for this opening only.
	// an: news ids hidden on this device.
	var state = {
		items: [],
		read: new Set(),
		loadedAt: 0,
		loading: false,
		thu: [],
		thuChuaDoc: 0,
		f: 'all',
		view: 'list',
		menu: false,
		pop: null,
		note: {},
		policy: null,
		xemDaDoc: false,
		an: new Set(),
		flash: '',
	};

	// The chat a notice belongs to, which the server writes as "agent:<slug>" or "workflow:<slug>".
	// Older notices carry no such channel: null, and they open the way they always did.
	function partnerOf(item) {
		var found = /^(agent|workflow):(.+)$/.exec(String((item && item.channel) || ''));
		return found ? { kind: found[1], slug: found[2] } : null;
	}

	const byId = (id) => document.getElementById(id);

	// Run `fn` and give `fallback` instead if it throws: a broken bell must never break the page.
	const quiet = (fn, fallback) => {
		try {
			return fn();
		} catch (e) {
			return fallback;
		}
	};

	// The same for an async step: it starts at once, and a failure goes to `onError` when given.
	const settle = (step, onError) =>
		step().catch((e) => {
			if (onError) onError(e);
		});

	// Dates use the language picked in the dashboard rather than a fixed "vi-VN".
	const locale = () => (window.NaotaI18n && NaotaI18n.locale()) || 'vi-VN';

	const escapeHtml = (value) =>
		String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => HTML_ESCAPES[ch]);

	const httpLinkOnly = (value) => {
		var link = String(value || '').trim();
		return /^https?:\/\//i.test(link) ? link : '';
	};

	const postJson = (url, body) =>
		fetch(url, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
			keepalive: true, // a notice read just before the page closes still counts as read
		});

	// ---------- which news has been read ----------

	const readIdSet = (key) =>
		quiet(() => {
			var saved = JSON.parse(localStorage.getItem(key) || '[]');
			return new Set(Array.isArray(saved) ? saved.map(String) : []);
		}, new Set());

	const writeIdSet = (key, ids) =>
		quiet(() => localStorage.setItem(key, JSON.stringify(Array.from(ids).slice(-REMEMBERED_IDS))));

	const sendNewsRead = (body) =>
		quiet(
			() =>
				postJson('/notifications/read', body)
					.then((reply) => reply.json())
					.catch(() => {}),
			Promise.resolve(),
		);

	// Keep the read set on this device, and send `freshIds` to the server so every device agrees.
	const persistRead = (freshIds) => {
		writeIdSet(READ_KEY, state.read);
		if (freshIds && freshIds.length) sendNewsRead({ ids: freshIds });
	};

	const mergeServerRead = (data) => {
		var remote = new Set(((data && data.read) || []).map(String));
		var localOnly = [...state.read].filter((id) => !remote.has(id));
		remote.forEach((id) => state.read.add(id));
		state.serverInit = !!(data && data.initialized);
		var seededHereOnly = !state.serverInit && localStorage.getItem(INIT_KEY) === '1';
		if (!localOnly.length && !seededHereOnly) return;
		state.serverInit = true;
		sendNewsRead({ ids: localOnly, initialized: true });
	};

	// The account's read set, joined with what this browser held before. Asked again whenever the bell
	// loads, so news read on another device is read here too; calls made together share one request.
	var serverReadSync = null;
	const syncNewsRead = () =>
		(serverReadSync =
			serverReadSync ||
			fetch('/notifications/read', { cache: 'no-store' })
				.then((reply) => reply.json())
				.then(mergeServerRead)
				.catch(() => {})
				.then(() => {
					serverReadSync = null;
				}));

	// Only high priority news starts out unread, and among releases only the current or a newer one.
	const startsUnread = (item) =>
		item.priority === 'high' &&
		(item.kind !== 'update' || item.is_current || item.update_available);

	// Without this the very first opening would turn the whole release history into hundreds of unread
	// rows.
	const seedFirstRun = (items) =>
		quiet(() => {
			if (state.serverInit || localStorage.getItem(INIT_KEY) === '1') return;
			items
				.filter((item) => !startsUnread(item))
				.forEach((item) => state.read.add(String(item.id)));
			localStorage.setItem(INIT_KEY, '1');
			state.serverInit = true;
			persistRead();
			sendNewsRead({ ids: Array.from(state.read), initialized: true });
		});

	// An installed release is never unread. New releases can arrive between "Read all" and an upgrade;
	// the owner then installs exactly those, and a bell still nagging about them is only noise.
	function isUnreadNews(item) {
		if (item.kind === 'update' && item.installed) return false;
		return !state.read.has(String(item.id));
	}

	const unreadNews = () => {
		return state.items.filter(isUnreadNews);
	};

	// Read one news entry (the server hears about it when it is new), hide it here too if asked, redraw.
	const takeNews = (key, hide) => {
		var fresh = !state.read.has(key);
		state.read.add(key);
		if (hide) writeIdSet(HIDE_KEY, state.an.add(key));
		persistRead(fresh ? [key] : null);
		redraw();
	};

	function markNewsRead(id) {
		takeNews(String(id), false);
	}

	// The X of a news card: it counts as read and this device never shows it again.
	function hideNews(id) {
		takeNews(String(id), true);
	}

	// ---------- kinds and counts ----------

	const categoryOf = (x) => {
		if (x.source === 'mytask' || x.source === 'habit' || x.group === 'reminder') return 'remind';
		if (OWNER_GROUPS[x.group] || x.level === 'urgent') return 'need';
		return x.channel === 'store:updates' || x.group === 'update' ? 'news' : 'done';
	};

	const countsIn = (x, filter) => !x.read && !x.filtered && categoryOf(x) === filter;

	// How many notices of one kind are unread; "all" is the number on the bell.
	const unreadOf = (filter) => {
		var newsCount = filter === 'all' || filter === 'news' ? unreadNews().length : 0;
		if (filter === 'all') return newsCount + state.thuChuaDoc;
		return newsCount + state.thu.filter((x) => countsIn(x, filter)).length;
	};

	const dropInboxUnread = (count) => {
		state.thuChuaDoc = Math.max(0, state.thuChuaDoc - count);
	};

	// "Read all" reads what the current filter shows: everything, or only the chosen kind.
	function readAllShown() {
		state.xemDaDoc = false;
		var filter = state.f;
		var before = unreadOf(filter);
		if (filter === 'all') {
			if (state.thuChuaDoc || state.thu.some((x) => !x.read)) {
				state.thu.forEach((x) => (x.read = true));
				state.thuChuaDoc = 0;
				sendInboxRead({ all: true }).then(redraw);
			}
		} else {
			var picked = state.thu.filter((x) => countsIn(x, filter));
			picked.forEach((x) => (x.read = true));
			var ids = picked.map((x) => x.id);
			if (ids.length) {
				dropInboxUnread(ids.length);
				sendInboxRead({ ids: ids }).then(redraw);
			}
		}
		if ((filter === 'all' || filter === 'news') && unreadNews().length) {
			state.items.forEach((item) => state.read.add(String(item.id)));
			persistRead();
			sendNewsRead({ all: true });
		}
		state.flash = window.t('noti.read_done', { count: before });
		redraw();
	}

	function markInboxRead(item) {
		if (!item.read) {
			item.read = true;
			dropInboxUnread(1);
		}
		sendInboxRead({ id: item.id }).then(redraw);
		redraw();
	}

	const showChangelog = () => {
		hidePanel();
		quiet(() => window.Alpine && Alpine.store('nav') && Alpine.store('nav').go('logs'));
	};

	const openNewsItem = (item) => {
		markNewsRead(item.id);
		var cta = item.cta;
		var action = item.action || (cta && cta.action);
		var link = httpLinkOnly(cta && cta.url);
		if (link) window.open(link, '_blank', 'noopener');
		else if (item.kind === 'update' || action === 'changelog') showChangelog();
	};

	// ---------- the private inbox ----------

	const timeLabel = (ts) => {
		var when = new Date((Number(ts) || 0) * 1000);
		if (!ts || isNaN(when.getTime())) return '';
		var seconds = (Date.now() - when.getTime()) / 1000;
		if (seconds < 60) return window.t('noti.ago_now');
		if (seconds < 3600) return window.t('noti.ago_min', { count: Math.floor(seconds / 60) });
		if (seconds < 86400) return window.t('noti.ago_hour', { count: Math.floor(seconds / 3600) });
		var day = when.toLocaleDateString(locale(), { day: '2-digit', month: '2-digit' });
		return day + ' ' + when.toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' });
	};

	// False only when it is certain: the inbox is loaded and either nothing is unread, or every unread
	// item is in the list held here and none of them belongs to this chat.
	function mayHaveUnreadFor(sid) {
		if (!state.thuTai) return true;
		if (!state.thuChuaDoc) return false;
		var pending = (state.thu || []).filter((x) => x && !x.read);
		return pending.length < state.thuChuaDoc || pending.some((x) => x.session_id === sid);
	}

	async function sendInboxRead(body) {
		closePushes((id) => id === body.id || (body.ids || []).indexOf(id) >= 0);
		await changeInbox(async () => {
			var reply = await (await postJson('/inbox/read', body)).json();
			if (typeof reply.unread === 'number') state.thuChuaDoc = reply.unread;
		});
	}

	// The other unread notices about the customer chat `item` is about.
	const CUSTOMER_CHAT = /^chatbot-chat:([1-9][0-9]{0,11})$/;
	const sameChat = (item) =>
		state.thu.filter((x) => x !== item && !x.read && x.channel === item.channel);

	// A notice is read without a click only while the owner has its very chat on screen: tab in front,
	// someone at it (push.js) and that chat drawn, not merely the last one opened.
	const drawn = (el) => !el || !el.getClientRects || el.getClientRects().length > 0;
	const ownerHere = () =>
		!document.hidden && quiet(() => !window.NaotaPush.present || window.NaotaPush.present(), true);
	const chatOnScreen = () =>
		quiet(() => (drawn(byId('chatArea')) ? window.NaotaSessions.current() || '' : ''), '');
	const customerOnScreen = () =>
		quiet(() => 'chatbot-chat:' + (window.NaotaConversations.shown() || ''), '');

	function readShownChat() {
		if (!state.thuChuaDoc || !state.thu.length || !ownerHere()) return;
		var sid = chatOnScreen();
		var customer = customerOnScreen();
		var seen = state.thu.filter(
			(x) => !x.read && ((sid && x.session_id === sid) || (x.channel && x.channel === customer)),
		);
		if (!seen.length) return;
		dropInboxUnread(seen.length);
		seen.forEach((x) => (x.read = true));
		sendInboxRead({ ids: seen.map((x) => x.id) }).then(redraw);
		redraw();
	}

	// Changes to the inbox still on their way to the server, and how many were ever started. A list the
	// server built before one of them landed would bring a read notice back as unread (see loadInbox).
	var inboxChange = null;
	var inboxChanges = 0;
	const changeInbox = (step, onError) => {
		inboxChanges++;
		var running = settle(step, onError);
		var all = Promise.all([inboxChange, running]).then(() => {
			if (inboxChange === all) inboxChange = null;
		});
		inboxChange = all;
		return running;
	};

	// Take back this device's system notifications of notices that were read ("naota-<id>" is their tag).
	const closePushes = (isRead) =>
		settle(async () => {
			var worker = typeof navigator !== 'undefined' && navigator.serviceWorker;
			var reg = worker && worker.getRegistration && (await worker.getRegistration('/'));
			if (!reg || !reg.getNotifications) return;
			for (var shown of await reg.getNotifications()) {
				var tag = /^naota-([0-9a-f]{12})$/.exec(shown.tag || '');
				if (tag && isRead(tag[1])) shown.close();
			}
		});

	// A notice from another brain first moves the dashboard to that brain (on this click only, never when
	// a report comes in), so the chat opens where it belongs. True when the picker changed.
	const switchBrainFor = (item) => {
		var canLook = typeof document !== 'undefined' && document.getElementById;
		var picker = canLook ? document.getElementById('graphSource') : null;
		var wanted = item && item.brain_ui;
		if (!picker || !wanted || picker.value === wanted) return false;
		var options = picker.options || [];
		if (!Array.prototype.some.call(options, (option) => option.value === wanted)) return false;
		picker.value = wanted;
		picker.dispatchEvent(new Event('change'));
		return true;
	};

	const afterBrainSwitch = (item, fn) => {
		if (switchBrainFor(item)) setTimeout(fn, BRAIN_SWITCH_WAIT_MS);
		else fn();
	};

	// `fn` runs once the lazy group is in (nap-cham.js), or at once when there is no loader at all.
	const whenLoaded = (group, fn) =>
		window.NaotaNapCham ? window.NaotaNapCham.goi(group, fn) : fn();

	// A click returns to the chat that asked: all its context is there, and a new chat would mean
	// telling the story again. Notices without a chat of their own are copied into Naota Core.
	function openInboxItem(item) {
		item.read = true;
		var ids = [item.id];
		// Several notices about one customer: seeing the chat answers them all.
		if (CUSTOMER_CHAT.test(String(item.channel || ''))) {
			sameChat(item).forEach((x) => {
				x.read = true;
				ids.push(x.id);
			});
		}
		sendInboxRead(ids.length > 1 ? { ids: ids } : { id: item.id }).then(redraw);
		if (openStoreNotice(item) || openCustomerNotice(item)) return;
		// A reminder from "Mine" on the Tasks page opens that task, in its own brain.
		var task = taskRefOf(item);
		if (task) {
			hidePanel();
			afterBrainSwitch(item, () => openOwnerTask(task));
			return;
		}
		hidePanel();
		if (!item.session_id) {
			askCore('inbox', item.id);
			return;
		}
		afterBrainSwitch(item, () => openInboxChat(item));
	}

	// "Store has updates" opens the Store on the group of packs that can be updated.
	const openStoreNotice = (item) => {
		if (!(item.channel === 'store:updates' && (window.NaotaPacks || window.NaotaNapCham))) {
			return false;
		}
		hidePanel();
		whenLoaded('packs', () => {
			if (window.NaotaPacks && window.NaotaPacks.moKho) {
				window.NaotaPacks.moKho('all', '', '', '', true);
			}
		});
		return true;
	};

	// A bot that asks for a human opens that customer's chat.
	const openCustomerNotice = (item) => {
		var customer = CUSTOMER_CHAT.exec(String(item.channel || ''));
		if (!customer || !window.NaotaOpenConv) return false;
		hidePanel();
		window.NaotaOpenConv(+customer[1]);
		return true;
	};

	// `dedup` reads "appt|task|habit:<task id>:<day>" (my_tasks.py). The morning list carries no id and
	// only opens the page.
	function taskRefOf(item) {
		if (!item || (item.source !== 'mytask' && item.source !== 'habit')) return null;
		var match = /^(?:appt|task|habit):([\w.-]{1,80}):/.exec(String(item.dedup || ''));
		return { id: match ? 'm:' + match[1] : '' };
	}

	// Call `attempt` until it gives true, no more than `limit` times and `delayMs` apart.
	const keepTrying = (attempt, limit, delayMs) => {
		var made = 0;
		var tick = () => {
			if (attempt() || ++made >= limit) return;
			setTimeout(tick, delayMs);
		};
		tick();
	};

	const openOwnerTask = (ref) => {
		var moved = quiet(() => {
			Alpine.store('nav').go('tasks');
			return true;
		}, false);
		if (!moved || !ref || !ref.id) return;
		// tasks.js loads lazily, so wait for it to say its data is in.
		keepTrying(
			() => {
				var tasks = window.NaotaTasks;
				var ready = tasks && typeof tasks.ready === 'function' && tasks.ready();
				if (!ready || typeof tasks.openItem !== 'function') return false;
				quiet(() => tasks.openItem(ref.id));
				return true;
			},
			150,
			100,
		);
	};

	// A team notice ("team:<id>", a blocked team job say) opens that team on the Teams page, where the
	// fix is. In the main chat the next message would land in the team chat with no author. True when
	// the click was taken.
	const openTeamNotice = (teamId) => {
		if (!window.NaotaTeams && window.NaotaNapCham) {
			window.NaotaNapCham.goi(['congviec', 'teams'], () => {
				if (window.NaotaTeams && window.NaotaTeams.open) window.NaotaTeams.open(teamId);
			});
			return true;
		}
		if (!window.NaotaTeams || !window.NaotaTeams.open) return false;
		return quiet(() => {
			window.NaotaTeams.open(teamId);
			return true;
		}, false);
	};

	const openInboxChat = (item) => {
		var team = /^team:(.+)$/.exec(String(item.channel || ''));
		if (team && openTeamNotice(team[1])) return;
		var showInChat = () => {
			quiet(() => {
				var nav = window.Alpine && Alpine.store('nav');
				if (nav && nav.active !== 'home' && nav.active !== 'chat') nav.go('home');
			});
			quiet(() => window.NaotaSessions && window.NaotaSessions.open(item.session_id));
		};
		// An agent or workflow chat lives on the partners page. Put into the main chat, it is a chat the
		// owner cannot place, and their next message would go to that partner.
		var partner = partnerOf(item);
		if (!partner || !(window.NaotaWorkspace || window.NaotaNapCham)) return showInChat();
		whenLoaded('congviec', () => {
			var opened = quiet(() => {
				if (!window.NaotaWorkspace || !window.NaotaWorkspace.openCommand) return false;
				window.NaotaWorkspace.openCommand(partner.kind, partner.slug, item.session_id);
				return true;
			}, false);
			if (!opened) showInChat();
		});
	};

	// The notice is copied, with its source and time, into this person's Naota Core chat, which then
	// opens. The shared notice itself stays as it is.
	const askCore = async (src, id) => {
		var sessions = window.NaotaSessions;
		var brain = quiet(() => sessions && sessions.brain && sessions.brain(), '') || 'brain';
		await settle(async () => {
			var reply = await postJson('/naota-core/cite', { source: src, id: id, brain: brain });
			var cited = await reply.json();
			if (!cited || !cited.id) return;
			hidePanel();
			whenLoaded('congviec', () => {
				if (window.NaotaWorkspace && window.NaotaWorkspace.openCommand) {
					window.NaotaWorkspace.openCommand('agent', 'naota-core', cited.id);
				}
			});
		});
	};

	async function sendReaction(item, axis) {
		var current = item.reaction || {};
		// Pressing the lit button a second time takes the reaction back.
		var body = { id: item.id, value: '', axis: current.axis === axis ? '' : axis };
		try {
			var reply = await (await postJson('/inbox/react', body)).json();
			if (reply && reply.ok) keepReaction(item, body, reply);
			else state.note[item.id] = (reply && reply.error) || window.t('noti.react_err');
			redraw();
		} catch (e) {
			state.note[item.id] = window.t('noti.react_err');
			redraw();
		}
	}

	// A saved reaction shows what Naota Core learned. "Not needed" reads the notice as well, so its card
	// leaves the list now and that note moves above the list.
	const keepReaction = (item, body, reply) => {
		item.reaction = reply.reaction || null;
		state.note[item.id] = [window.t('noti.react_saved')].concat(reply.messages || []).join(' ');
		state.policy = null;
		if (body.axis === 'not_needed') {
			const saidNote = state.note[item.id];
			delete state.note[item.id];
			state.flash = saidNote;
			if (!item.read) {
				item.read = true;
				dropInboxUnread(1);
				sendInboxRead({ id: item.id }).then(redraw);
			}
		}
	};

	// A markdown link keeps only its words ("[Naota K8](https://...)" turns into "Naota K8"), an image its
	// alt text. The server strips links from new notices; this handles older ones, titles cut at 120
	// characters in the middle of a URL included, where the closing bracket never came.
	function linkWords(s) {
		return String(s || '').replace(/!?\[([^\]\n]+)\]\((?:[^)\s]*\)|[^)\s]*$)/g, '$1');
	}

	// The line under a card's title: the one-line summary from the server, otherwise the text without the
	// title it starts with. A line that only repeats the title gives "", so the card shows one line.
	function secondLine(item) {
		// Letters and digits only, in lower case, so "- **Check ...**" still matches the title "Check ...".
		var squash = (text) =>
			linkWords(text)
				.toLowerCase()
				.replace(/[^\p{L}\p{N}]+/gu, '');
		var title = squash(item.title);
		var repeatsTitle = (line) => {
			var bare = squash(line);
			return !!bare && !!title && (bare.indexOf(title) === 0 || title.indexOf(bare) === 0);
		};
		if (item.summary) return repeatsTitle(item.summary) ? '' : linkWords(item.summary);
		var text = String(item.body || '').trim();
		// The title is the first line cut at 120 characters: the whole line goes, so its cut-off tail
		// never shows as a line by itself.
		var cut = text.indexOf('\n');
		if (repeatsTitle(cut < 0 ? text : text.slice(0, cut))) {
			text = cut < 0 ? '' : text.slice(cut + 1).trim();
		}
		return linkWords(text.replace(/\*\*|__|`/g, ''));
	}

	// The X on an inbox card takes it out of the queue on every device (/inbox/delete). The card goes at
	// once; when the delete fails, the next load brings it back.
	const deleteInboxItem = async (item) => {
		state.thu = state.thu.filter((x) => x !== item);
		if (!item.read) dropInboxUnread(1);
		redraw();
		closePushes((id) => id === item.id);
		var failed = false;
		await changeInbox(
			async () => {
				var reply = await (await postJson('/inbox/delete', { id: item.id })).json();
				if (!reply || typeof reply.unread !== 'number') return;
				state.thuChuaDoc = reply.unread;
				redraw();
			},
			() => (failed = true),
		);
		if (failed) await loadInbox();
	};

	const closeExtras = () => {
		state.menu = false;
		state.pop = null;
		state.xemDaDoc = false;
		state.limit = 0;
	};

	const chooseFilter = (f) => {
		state.f = FILTERS.indexOf(f) >= 0 ? f : 'all';
		state.view = 'list';
		closeExtras();
		state.flash = '';
		quiet(() => localStorage.setItem(FILTER_KEY, state.f));
		redraw();
	};

	const chooseView = (view) => {
		state.view = view;
		closeExtras();
		redraw();
	};

	// What bell-panel.js draws with. It loads lazily (nap-cham.js group "bellpanel").
	var PANEL = {
		state: state,
		esc: escapeHtml,
		thoiGian: timeLabel,
		plainLinks: linkWords,
		dongPhu: secondLine,
		chuaDoc: isUnreadNews,
		catOf: categoryOf,
		unreadOf: unreadOf,
		moThu: openInboxItem,
		openItem: openNewsItem,
		readInboxItem: markInboxRead,
		markRead: markNewsRead,
		anTin: hideNews,
		xoaThu: deleteInboxItem,
		guiPhanHoi: sendReaction,
		setFilter: chooseFilter,
		setView: chooseView,
		render: () => redraw(),
	};

	const redraw = () => {
		var trigger = byId('thongbaoKich');
		var badge = byId('thongbaoHuy');
		if (!trigger || !badge) return;
		// The red dot counts both feeds: unread private notices plus unread news.
		var total = unreadNews().length + state.thuChuaDoc;
		var label = total > 99 ? '99+' : String(total);
		trigger.classList.toggle('has-unread', total > 0);
		for (var counter of [badge, byId('thongbaoDem')]) {
			if (!counter) continue;
			counter.hidden = total === 0;
			counter.textContent = label;
		}
		var panel = byId('thongbaoKhung');
		if (!panel || panel.hidden) return;
		if (window.NaotaBellPanel) window.NaotaBellPanel.draw(PANEL);
		else if (window.NaotaNapCham) window.NaotaNapCham.cho('bellpanel').then(afterBellPanelLoad);
	};

	// bell-panel.js has arrived: draw again. When it failed to load, say so rather than "Loading" forever.
	const afterBellPanelLoad = () => {
		if (window.NaotaBellPanel) return redraw();
		var list = byId('thongbaoDs');
		if (list) {
			list.innerHTML =
				'<div class="bao-trong">' + escapeHtml(window.t('noti.load_fail')) + '</div>';
		}
	};

	// The inbox loads by itself and more often than the news: a notice is something that just happened,
	// while the changelog moves every half hour or so. A shared rhythm would either hold notices back or
	// ask GitHub far too often.
	const loadInbox = () =>
		settle(async () => {
			var data, changesBefore;
			do {
				if (inboxChange) await inboxChange;
				changesBefore = inboxChanges;
				var reply = await fetch('/inbox?limit=40', { cache: 'no-store' });
				state.signedOut = reply.status === 401;
				// An error answer is JSON as well: read as a list it would empty the bell.
				if (reply.ok === false) throw new Error('HTTP ' + reply.status);
				data = await reply.json();
			} while (changesBefore !== inboxChanges);
			state.thu = Array.isArray(data.items) ? data.items : [];
			state.thuChuaDoc = Number(data.unread) || 0;
			state.thuTai = true;
			readShownChat();
			redraw();
			var read = new Set(state.thu.filter((x) => x.read).map((x) => String(x.id)));
			closePushes((id) => read.has(id));
			// The header status line (tthai-dong.js) is lazy: ask for it now there is something to show.
			if (window.NaotaNapCham) window.NaotaNapCham.cho('statusline');
			quiet(() =>
				window.dispatchEvent(new CustomEvent('naota:inbox', { detail: { items: state.thu } })),
			);
		});

	// The news feed. When it fails the inbox still shows, and the next opening tries again.
	const fetchNews = async () => {
		var response = await fetch('/notifications', { cache: 'no-store' });
		if (!response.ok) throw new Error('HTTP ' + response.status);
		var feed = await response.json();
		state.items = Array.isArray(feed.items) ? feed.items : [];
		state.loadedAt = Date.now();
		await syncNewsRead();
		seedFirstRun(state.items);
		redraw();
	};

	const loadAll = async (force) => {
		loadInbox();
		if (state.loading) return;
		if (!force && Date.now() - state.loadedAt < 300000) {
			syncNewsRead().then(redraw);
			return;
		}
		state.loading = true;
		await settle(fetchNews);
		state.loading = false;
	};

	// Show or hide the panel itself: hidden flag and aria state, the shade, the trigger's aria-expanded.
	const markPanel = (panel, shade, trigger, open) => {
		if (panel) {
			panel.hidden = !open;
			panel.setAttribute('aria-hidden', String(!open));
		}
		if (shade) shade.hidden = !open;
		if (trigger) trigger.setAttribute('aria-expanded', String(open));
	};

	const showPanel = () => {
		var panel = byId('thongbaoKhung');
		var shade = byId('notificationShade');
		var trigger = byId('thongbaoKich');
		if (!panel || !trigger) return;
		markPanel(panel, shade, trigger, true);
		redraw();
		loadAll(false);
		drawPushBox();
	};

	const hidePanel = () => {
		state.flash = '';
		closeExtras();
		markPanel(
			byId('thongbaoKhung'),
			byId('notificationShade'),
			byId('thongbaoKich'),
			false,
		);
	};

	// ---------- the push notification switch ----------

	// Per-account push settings behind a checkbox: row id, box id, how to read it, what to save.
	var PUSH_SETTINGS = [
		// Hide the message text in the push preview.
		[
			'notificationPushHideRow',
			'notificationPushHide',
			(push) => push.preview === 'hidden',
			(checked) => ({ preview: checked ? 'hidden' : 'full' }),
		],
		// Ring for every dashboard answer while the owner is not looking at that chat.
		[
			'notificationPushEveryRow',
			'notificationPushEvery',
			(push) => push.turn_done === 'all',
			(checked) => ({ turn_done: checked ? 'all' : 'long' }),
		],
	];

	// One setting: its row shows only while push is on, and its box is wired once.
	const wirePushSetting = async (setting, visible) => {
		var [rowId, boxId, isChecked, toData] = setting;
		var row = byId(rowId);
		var box = byId(boxId);
		if (!row || !box) return;
		row.hidden = !visible;
		if (box.dataset.wired) return;
		box.dataset.wired = '1';
		// Shares the start-up read of /settings (fetch-gop.js); saving clears it.
		try {
			var settings = await (await fetch('/settings')).json();
			box.checked = !!(settings.push && isChecked(settings.push));
		} catch (e) {}
		box.addEventListener('change', () => {
			var form = new FormData();
			form.append('section', 'push');
			form.append('data', JSON.stringify(toData(box.checked)));
			fetch('/settings', { method: 'POST', body: form }).catch(() => {});
		});
	};

	// `errorText`: when switching has just failed, the reason stays on screen. Drawing the default note
	// over it made a failed "Turn on" look exactly like a click that never happened.
	async function drawPushBox(errorText) {
		var box = byId('thongbaoDay');
		var toggle = byId('thongbaoDayBat');
		var note = byId('thongbaoDayGhi');
		var testButton = byId('thongbaoDayThu');
		if (!box || !toggle || !window.NaotaPush) return;
		box.hidden = false;
		var possible = NaotaPush.batDuoc();
		toggle.hidden = !possible;
		if (!possible) {
			// Push cannot work here: hide the buttons and say why, rather than a button that never works.
			if (testButton) testButton.hidden = true;
			if (note) note.textContent = errorText || NaotaPush.lyDo();
			return;
		}
		var on = await NaotaPush.dangBat();
		for (var setting of PUSH_SETTINGS) await wirePushSetting(setting, on);
		toggle.textContent = on ? window.t('noti.push_off') : window.t('noti.push_on');
		toggle.classList.toggle('primary', !on);
		if (testButton) testButton.hidden = !on;
		if (note) {
			note.textContent =
				errorText || (on ? window.t('noti.push_on_here') : window.t('noti.push_note'));
			note.classList.toggle('loi', !!errorText);
		}
		if (errorText || !on) return;
		// The switch is per device, so "on here" tells nothing about the phone: name how many devices the
		// server pushes to, and which one is failing.
		var devices = await NaotaPush.thietBi();
		if (note && devices.length) describeDevices(note, devices);
	}

	const describeDevices = (note, devices) => {
		var failing = devices.filter((device) => device.lan_cuoi && !device.ok_lan_cuoi);
		note.textContent = failing.length
			? window.t('noti.push_dev_err', {
					count: devices.length,
					dv: failing[0].dich_vu,
					loi: String(failing[0].loi_lan_cuoi || '').slice(0, 80),
				})
			: window.t('noti.push_dev_ok', { count: devices.length });
		note.classList.toggle('loi', failing.length > 0);
	};

	const wirePushButtons = () => {
		var toggle = byId('thongbaoDayBat');
		var note = byId('thongbaoDayGhi');
		var testButton = byId('thongbaoDayThu');
		if (toggle) {
			toggle.addEventListener('click', async () => {
				if (!window.NaotaPush) return;
				toggle.disabled = true;
				var wasOn = await NaotaPush.dangBat();
				var result = wasOn ? await NaotaPush.tat() : await NaotaPush.bat();
				toggle.disabled = false;
				await drawPushBox(result.ok ? '' : result.error || window.t('noti.push_err'));
			});
		}
		if (testButton) {
			testButton.addEventListener('click', async () => {
				testButton.disabled = true;
				var result = await NaotaPush.thu();
				testButton.disabled = false;
				if (!note) return;
				// Say how many devices got it: "sent" is true but useless when only the desktop rang.
				note.textContent = result.ok
					? window.t('noti.push_test_ok', { count: result.so || 1 })
					: result.error || window.t('noti.push_test_err');
				note.classList.toggle('loi', !result.ok);
			});
		}
	};

	// ---------- start-up, and links from a push ----------

	// Links from a push: /?mo_phien=<chat id> opens that chat and /?mo_thu=<id> that notice. The
	// parameters leave the address so a reload does not open them a second time.
	const openFromAddress = () =>
		quiet(() => {
			var params = new URLSearchParams(location.search);
			var sid = params.get('mo_phien');
			var noticeId = params.get('mo_thu');
			for (const [wanted, open] of [
				[sid, openChatById],
				[noticeId, openNoticeById],
			]) {
				if (!wanted) continue;
				setTimeout(async () => {
					// Signed out: leave the link in the address, the page reloads after the sign-in and opens it then.
					await loadInbox();
					if (state.signedOut) return;
					history.replaceState(null, '', location.pathname);
					open(wanted);
				}, 1200);
			}
		});

	const start = () => {
		var trigger = byId('thongbaoKich');
		if (!trigger) return;
		state.read = readIdSet(READ_KEY);
		state.an = readIdSet(HIDE_KEY);
		syncNewsRead().then(redraw);
		quiet(() => (state.f = localStorage.getItem(FILTER_KEY) || 'all'));
		trigger.addEventListener('click', () => {
			if (byId('thongbaoKhung').hidden) showPanel();
			else hidePanel();
		});
		var clicks = [
			['notificationClose', hidePanel],
			['notificationShade', hidePanel],
			['notificationReadAll', readAllShown],
			['notificationRefresh', () => loadAll(true)],
			['notificationOpenUpdates', showChangelog],
		];
		clicks.forEach(([id, onClick]) => byId(id).addEventListener('click', onClick));
		wirePushButtons();
		drawPushBox();
		document.addEventListener('keydown', (event) => {
			if (event.key === 'Escape') hidePanel();
		});
		document.addEventListener('visibilitychange', () => {
			if (!document.hidden) loadAll(false);
		});
		loadAll(true);
		openFromAddress();
	};

	// A "Naota has answered" push opens its chat; on a cold start the chat code may still be loading.
	const openChatById = (sid) =>
		keepTrying(
			() => {
				if (!window.NaotaSessions || !window.NaotaSessions.open) return false;
				quiet(() => window.NaotaSessions.open(sid));
				return true;
			},
			40,
			250,
		);

	const openNoticeById = async (id) => {
		await loadInbox();
		var wanted = String(id);
		var found = state.thu.find((x) => String(x.id) === wanted);
		if (found) openInboxItem(found);
		else showPanel();
	};

	const linkParam = (url, name) =>
		quiet(() => new URL(url, location.origin).searchParams.get(name) || '', '');

	// For the rest of the app: app.js calls refresh() when the WebSocket reports a new notice, and push.js
	// calls moTu() when the owner taps a system notification.
	window.NaotaInbox = {
		readShown: readShownChat,
		refresh() {
			loadInbox();
		},
		// The notices of the open chat count as read, or one result would be counted twice. Skipped when the
		// list held here says this chat has nothing unread: a chat switch used to cost two round trips.
		docPhien(sid) {
			if (!sid) return;
			if (!mayHaveUnreadFor(sid)) return;
			// Not looking at it right now: readShownChat reads them once the owner is back.
			if (!ownerHere() || !drawn(byId('chatArea'))) return;
			sendInboxRead({ session_id: sid }).then(() => loadInbox());
		},
		// For the header status line (tthai-dong.js).
		open() {
			state.f = 'all';
			state.view = 'list';
			showPanel();
		},
		items: () => (state.thuTai ? state.thu : null),
		// Open a chat from another page: {session_id, channel, brain_ui}, in its own brain and with its
		// own assistant.
		openChat: (item) => afterBrainSwitch(item, () => openInboxChat(item)),
		isOpen() {
			var panel = byId('thongbaoKhung');
			return !!(panel && !panel.hidden);
		},
		openItem(id) {
			openNoticeById(id);
		},
		openTask(id, brainUi) {
			var ref = { id: id ? 'm:' + id : '' };
			afterBrainSwitch({ brain_ui: brainUi }, () => openOwnerTask(ref));
		},
		lines: (item) => ({
			title: linkWords(item && item.title) || window.t('noti.msg_title'),
			sub: item ? secondLine(item) : '',
		}),
		moTu(url) {
			var sid = linkParam(url, 'mo_phien');
			var id = sid ? '' : linkParam(url, 'mo_thu');
			if (sid) openChatById(sid);
			else if (id && id !== 'test') openNoticeById(id);
			else showPanel();
		},
	};

	// The dictionary comes later (i18n/index.js fires "naota:i18n" once it is loaded), and the language
	// can change at any moment: redraw the cards, and the push box when it is showing.
	window.addEventListener('naota:i18n', () => {
		redraw();
		var box = byId('thongbaoDay');
		if (box && !box.hidden) drawPushBox();
	});

	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
})();
