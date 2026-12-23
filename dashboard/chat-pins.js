/* chat-pins.js - pinned answers shown as a bar over the main chat (Partners / Cộng sự, and Chat).

   The Chatbot page already puts this bar over customer chats (pin-bar.js); here the same bar sits
   over the main chat so a pinned answer is a single tap away. Pinning existed before (the pin under
   an answer, app.js doiGhim), yet pins only appeared as ticks in the outline rail (chat-marks.js).
   The bar adds the Zalo layout: the latest pin, "+N pinned" opening the full list, "..." holding
   "Move to top" and "Unpin", and a tap that scrolls to the answer, paging back if it is not loaded.

   GET /sessions/<id>/pins gives the list newest first, so pins further back than the loaded part
   of the chat are listed as well. It is read again whenever another chat opens and whenever a pin
   is saved (app.js fires "nt-pins-saved" on #chatArea).

   Where it lives: INSIDE #chatArea, sticky at the top, the same spot as the outline rail
   (chat-marks.js decision 2). Partners and Chat pass that one node between them, so the bar travels
   along and is never put back by hand. It is only added while the chat has a pin: the empty-chat
   prompt is `.transcript:empty::after`, and a child that is always there would hide it (the same
   catch as #moiTinNut). What only app.js knows arrives through window.NaotaChatPinHost. */
(() => {
	'use strict';

	const NEAR_BOTTOM_PX = 80; // nearer than this to the end means the reader follows the newest
	const PAGE_LIMIT = 60;
	const GLOW_MS = 2000;
	const TARGETS = '[data-pin-go],.ghim-them,.ghim-less,[data-pin-menu],[data-pin-act]';
	const state = { sid: null, pins: [], open: false, menu: '', seq: 0, sig: null };
	let started = false;
	let mutateTimer = null;

	const tw = (key, vars) => (window.t ? window.t(key, vars) : key);
	const icon = (name) => (window.ic ? window.ic(name) : '');
	const pinHost = () => window.NaotaChatPinHost || null;
	const chatArea = () => document.getElementById('chatArea');
	const pinBar = () => {
		const area = chatArea();
		return area && area.querySelector(':scope > .tro-pinbar');
	};
	const hostSid = () => (pinHost() ? pinHost().sid() : null);
	const nearest = (target, selector) => (target.closest ? target.closest(selector) : null);

	// Who wrote the pin: the partner open on the Partners page, else Naota.
	const who = (pin) => {
		if (pin.role === 'user') return tw('ht.ban');
		const ws = window.NaotaWorkspace;
		return (ws && ws.currentName && ws.currentName()) || 'Naota';
	};

	const preview = (pin) => ({
		icon: '',
		text: window.NaotaPinBar ? window.NaotaPinBar.plain(pin.text) : String(pin.text || ''),
	});

	const signature = () => {
		const pb = window.NaotaPinBar;
		return [pb ? pb.sig(state.pins) : '', state.open ? 1 : 0, state.menu, who({})].join('|');
	};

	const collapse = () => {
		state.open = false;
		state.menu = '';
	};

	const redraw = () => draw(true);

	const makeBar = (area) => {
		const bar = document.createElement('div');
		bar.className = 'tro-pinbar';
		bar.addEventListener('click', onClick);
		bar.addEventListener('keydown', onKey);
		area.insertBefore(bar, area.firstChild);
		return bar;
	};

	// Paint the bar, or take it away; a reader parked at the bottom of the chat stays parked.
	const draw = (force) => {
		const area = chatArea();
		const pb = window.NaotaPinBar;
		if (!area || !pb) return;
		let bar = pinBar();
		if (!state.pins.length) {
			if (bar) bar.remove();
			state.sig = null;
			return;
		}
		if (bar && !force && state.sig === signature()) return;
		const parked = area.scrollHeight - area.scrollTop - area.clientHeight < NEAR_BOTTOM_PX;
		bar = bar || makeBar(area);
		state.sig = signature();
		const opts = { open: state.open, menu: state.menu, ic: icon, who, preview };
		bar.innerHTML = pb.barHtml(state.pins, opts);
		bar.classList.toggle('open', state.open && state.pins.length > 1);
		if (parked) area.scrollTop = area.scrollHeight;
	};

	// Read the open chat's pins; if another chat opened in the meantime its newer read wins.
	const load = () => {
		const sid = hostSid();
		const ticket = ++state.seq;
		if (sid !== state.sid) collapse();
		state.sid = sid;
		if (!sid) {
			state.pins = [];
			draw();
			return Promise.resolve();
		}
		const listed = (data) => {
			if (ticket !== state.seq) return;
			state.pins = (data && data.pins) || [];
			if (state.pins.length < 2) state.open = false;
			draw();
		};
		return fetch('/sessions/' + encodeURIComponent(sid) + '/pins')
			.then((resp) => (resp.ok ? resp.json() : { pins: [] }))
			.then(listed)
			.catch(() => {
				/* offline: the bar on screen stays as it is */
			});
	};

	async function savePin(mid, body) {
		const route =
			`/sessions/${encodeURIComponent(state.sid)}` + `/messages/${encodeURIComponent(mid)}/pin`;
		const resp = await fetch(route, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		});
		const data = await resp.json().catch(() => ({}));
		if (resp.ok && data.ok) return data;
		throw data.error || resp.status;
	}

	const act = (mid, what) => {
		const host = pinHost();
		const unpin = what === 'unpin';
		state.menu = '';
		const saved = () => {
			if (host && unpin) host.mark(mid, false);
			return load();
		};
		const failed = (err) => {
			redraw();
			try {
				alert(tw('pin.err', { err: String(err) }));
			} catch (e) {
				/* dialogs are blocked */
			}
		};
		savePin(mid, unpin ? { pinned: false } : { pinned: true, top: true }).then(saved, failed);
	};

	const messageNode = (mid) => {
		const area = chatArea();
		if (!area) return null;
		const wanted = String(mid);
		const found = Array.from(area.querySelectorAll('.msg[data-mid]')).find(
			(el) => String(el.dataset.mid) === wanted,
		);
		return found || null;
	};

	const glow = (node) => {
		if (window.NaotaSessions && window.NaotaSessions.hold) window.NaotaSessions.hold();
		node.scrollIntoView({ block: 'center', behavior: 'smooth' });
		node.classList.remove('pin-flash');
		void node.offsetWidth; // tapping the same pin again restarts the glow
		node.classList.add('pin-flash');
		setTimeout(() => node.classList.remove('pin-flash'), GLOW_MS);
	};

	const pause = (ms) => new Promise((done) => setTimeout(done, ms));

	// Go to a pinned answer: page back through older messages until it shows, then centre and glow.
	const goTo = (mid) => {
		const host = pinHost();
		const sid = state.sid;
		let tries = 0;
		const attempt = () => {
			if (state.sid !== sid) return;
			const node = messageNode(mid);
			if (node) return glow(node);
			if (!host || !host.hasOlder() || tries > PAGE_LIMIT) return;
			tries += 1;
			const step = host.busy() ? pause(150) : Promise.resolve(host.loadOlder());
			step.then(attempt, attempt);
		};
		attempt();
	};

	const firstIn = (selector) => {
		const bar = pinBar();
		return bar && bar.querySelector(selector);
	};

	const toggleMenu = (target, e) => {
		const id = target.dataset.pinMenu;
		state.menu = state.menu === id ? '' : id;
		redraw();
		const entry = state.menu && firstIn('.ghim-bang .ghim-mi');
		// Opened from the keyboard (detail 0): focus goes into the menu.
		if (entry && e.detail === 0) entry.focus();
	};

	const onClick = (e) => {
		const target = nearest(e.target, TARGETS);
		if (!target) return;
		e.preventDefault();
		if (target.hasAttribute('data-pin-act')) return act(target.dataset.mid, target.dataset.pinAct);
		if (target.hasAttribute('data-pin-menu')) return toggleMenu(target, e);
		const list = target.classList;
		if (list.contains('ghim-them')) {
			state.open = !state.open;
			state.menu = '';
			return redraw();
		}
		if (list.contains('ghim-less')) {
			collapse();
			redraw();
			const more = firstIn('.ghim-them');
			if (more) more.focus();
			return;
		}
		if (state.open || state.menu) {
			collapse();
			redraw();
		}
		goTo(target.dataset.pinGo);
	};

	const onKey = (e) => {
		if (e.key !== 'Escape' || !(state.menu || state.open)) return;
		e.preventDefault();
		e.stopPropagation();
		const openMenu = state.menu;
		state.menu = '';
		if (!openMenu) state.open = false;
		redraw();
		const opener = openMenu && firstIn('[data-pin-menu="' + openMenu + '"]');
		if (opener) opener.focus();
	};

	// A press anywhere outside shuts the menu and the opened list.
	const onOutside = (ev) => {
		if (!(state.menu || state.open)) return;
		const bar = pinBar();
		if (!bar || !bar.contains(ev.target)) {
			collapse();
			redraw();
		} else if (state.menu && !nearest(ev.target, '.ghim-bang, [data-pin-menu]')) {
			state.menu = '';
			redraw();
		}
	};

	// The children of #chatArea change when a chat opens, empties or repaints: another chat is
	// read fresh, while the same chat gets its bar back after a repaint dropped it.
	const onMutate = () => {
		clearTimeout(mutateTimer);
		mutateTimer = setTimeout(() => {
			if (hostSid() !== state.sid) load();
			else if (state.pins.length && !pinBar()) redraw();
		}, 120);
	};

	const start = () => {
		const area = chatArea();
		if (!area || started) return;
		started = true;
		try {
			new MutationObserver(onMutate).observe(area, { childList: true });
		} catch (err) {
			/* old browser: no bar at all */
		}
		area.addEventListener('nt-pins-saved', () => load());
		document.addEventListener('mousedown', onOutside, true);
		load();
	};

	if (typeof document !== 'undefined') {
		if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
		else start();
	}
	if (typeof window !== 'undefined') window.NaotaChatPins = { reload: () => load() };
})();
