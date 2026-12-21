// chat-scroll.js: keeps a chat list on its newest message. Shared by the main chat (app.js) and
// the Team chat, so the two scroll the same way.
//
// - New content is followed only while the reader sits at the end (within `near` px); someone
//   reading higher up is never dragged down.
// - A round "jump to latest" button shows the moment the reader leaves the end (scrolling a long
//   chat back by hand was too slow). If something new lands meanwhile it grows into a "New
//   messages" pill. Back at the end the button hides and the pill goes away.
// - With a mouse, following waits while the pointer rests on a message's action row or reaction
//   (`hold`), or keeps moving over a message (moved within HOLD_MOVE_MS), so the Copy button does
//   not slip out from under the cursor. Once that ends the list catches up.
// - keep(fn) runs fn, which adds older messages ABOVE, and leaves the reader on the same message.
// - When the list gets shorter (phone keyboard, taller composer) the end stays visible while
//   following.
//
// attach(area, opts) returns a controller. opts: button (an existing element, else one is made),
// buttonClass, msg (message selector, ".msg"), hold (selectors that pause following on hover),
// near (px, 90), suspended() (true while the caller is inserting older messages: no scrolling),
// key (attribute naming each message, the anchor for keep()), followLoads (an image finishing
// while at the end keeps the end in view). The caller puts the button in place (last child of the
// area, so `position: sticky; bottom` pins it); until it has a parent it is not touched.
// Controller: toBottom(force), update(), draw(hasNew), stuck(), setStuck(v), nearEnd(),
// holding(), keep(fn), detach().
(() => {
	'use strict';

	const HOLD_MOVE_MS = 1200;
	const NEAR_PX = 90;
	const RETRY_MS = 250;
	const MOUSE_QUERY = '(hover: hover) and (pointer: fine)';

	function tw(key) {
		if (typeof window !== 'undefined' && window.t) return window.t(key);
		try {
			return require('./i18n/vi.json')[key] || key;
		} catch (err) {
			return key;
		}
	}

	// ".msg, .doi-tin" becomes ".msg:hover, .doi-tin:hover".
	const hoveredVersion = (selectors) =>
		selectors
			.split(',')
			.map((one) => `${one.trim()}:hover`)
			.join(', ');

	function makeButton(area, opts) {
		if (opts.button) return opts.button;
		const created = area.ownerDocument.createElement('button');
		created.type = 'button';
		if (opts.buttonClass) created.className = opts.buttonClass;
		return created;
	}

	function attach(area, options) {
		const opts = options || {};
		const win = opts.win || (typeof window !== 'undefined' ? window : null);
		const near = opts.near || NEAR_PX;
		const msgSelector = opts.msg || '.msg';
		const hoverMsgSelector = hoveredVersion(msgSelector);
		const holdSelector = opts.hold || '';
		const now = opts.now || (() => Date.now());
		const button = makeButton(area, opts);
		const arrow = win && typeof win.ic === 'function' ? win.ic('chevron-down') : '↓';

		let stuck = true; // following the end
		let lastMoveAt = 0;
		let retry = null; // timer waiting for a hover hold to end
		let shownLook = null; // last look drawn: true = "New messages", false = plain arrow

		const isSuspended = () => Boolean(opts.suspended && opts.suspended());
		const buttonPlaced = () => Boolean(button.parentNode);
		const scrollToEnd = () => {
			area.scrollTop = area.scrollHeight;
		};
		const followIfStuck = () => {
			if (stuck && !isSuspended()) scrollToEnd();
		};

		// The button has two looks: reading back (small round arrow) or new content waiting ("New
		// messages"). While following this runs on every streamed flush, so the markup is only
		// touched when the look really changes (2026-11-10): writing the same innerHTML again still
		// invalidated the layout the next line had to measure.
		function draw(hasNew, force) {
			const withNews = Boolean(hasNew);
			if (shownLook === withNews && !force) return;
			shownLook = withNews;
			button.classList.toggle('has-new', withNews);
			if (withNews) {
				button.innerHTML = arrow + ' ' + tw('app.new_msg');
				button.title = tw('app.new_msg_title');
			} else {
				button.innerHTML = arrow;
				button.title = tw('app.scroll_bottom');
			}
			button.setAttribute('aria-label', button.title);
		}

		const hideButton = () => {
			button.classList.remove('show');
			draw(false);
		};

		const nearEnd = () => area.scrollHeight - area.scrollTop - area.clientHeight < near;

		function update() {
			// Before the first message the button is not on the page yet.
			if (!buttonPlaced()) return;
			if (stuck) {
				hideButton();
			} else {
				button.classList.add('show');
			}
		}

		function usesMouse() {
			try {
				return Boolean(win && win.matchMedia && win.matchMedia(MOUSE_QUERY).matches);
			} catch (err) {
				return false;
			}
		}

		function holding() {
			if (!usesMouse()) return false;
			if (holdSelector && area.querySelector(holdSelector)) return true;
			const movingNow = now() - lastMoveAt < HOLD_MOVE_MS;
			return movingNow && Boolean(area.querySelector(hoverMsgSelector));
		}

		const waitForRelease = () => {
			if (holding()) {
				retry = setTimeout(waitForRelease, RETRY_MS);
				return;
			}
			retry = null;
			toBottom();
		};

		// force: jump to the end and stay there (own message sent, button pressed, chat opened).
		// Without it, only follow while stuck to the end; higher up the button becomes "New messages".
		function toBottom(force) {
			if (isSuspended()) return;
			if (force) stuck = true;
			if (stuck && !force && holding()) {
				if (!retry) retry = setTimeout(waitForRelease, RETRY_MS);
			} else if (stuck) {
				scrollToEnd();
				hideButton();
			} else if (buttonPlaced()) {
				draw(true);
				button.classList.add('show');
			}
		}

		const allMessages = () => area.querySelectorAll(msgSelector);

		// Older messages go in ABOVE the visible part. With opts.key (an attribute naming each
		// message, such as "data-mid") the first message in view is the anchor, and once fn() has
		// redrawn, the view shifts so that message is back at the same height (this survives a full
		// rebuild with images below still loading). Without a key, or when the anchor is gone, count
		// from the BOTTOM: the list grew by exactly what was added on top.
		function anchorInView() {
			if (!opts.key) return null;
			const top = area.getBoundingClientRect().top;
			for (const message of allMessages()) {
				const rect = message.getBoundingClientRect();
				if (rect.bottom > top) return { key: message.getAttribute(opts.key), y: rect.top - top };
			}
			return null;
		}

		function findByKey(key) {
			for (const message of allMessages()) {
				if (message.getAttribute(opts.key) === key) return message;
			}
			return null;
		}

		function keep(fn) {
			const fromBottom = area.scrollHeight - area.scrollTop;
			const anchor = anchorInView();
			try {
				fn();
			} finally {
				const same = anchor && anchor.key != null ? findByKey(anchor.key) : null;
				if (same) {
					const drift = same.getBoundingClientRect().top - area.getBoundingClientRect().top;
					area.scrollTop += drift - anchor.y;
				} else {
					area.scrollTop = area.scrollHeight - fromBottom;
				}
			}
		}

		// Images finish loading after the list is drawn and push the end down; follow them.
		const onLoad = (e) => {
			const loaded = e.target;
			const isImage = Boolean(loaded) && loaded.tagName === 'IMG';
			if (opts.followLoads && isImage) followIfStuck();
		};

		// Leaving the end shows the button at once, no new message needed.
		const onScroll = () => {
			stuck = nearEnd();
			update();
		};

		// The list can SHRINK without any scroll event: the phone keyboard opens, or the composer
		// grows (reply bar, file chips, a note line) or is drawn after the messages. scrollTop stays
		// put, so the newest message would hide under the composer. While following, stay at the end.
		let knownHeight = area.clientHeight;
		let resizeWatcher = null;
		const onResize = () => {
			const height = area.clientHeight;
			if (height === knownHeight) return;
			knownHeight = height;
			followIfStuck();
		};
		if (win && typeof win.ResizeObserver === 'function') {
			resizeWatcher = new win.ResizeObserver(onResize);
			resizeWatcher.observe(area);
		}

		const onMove = (e) => {
			const over = e.target;
			if (over && over.closest && over.closest(msgSelector)) lastMoveAt = now();
		};
		const onLeave = () => {
			lastMoveAt = 0;
		};
		const onClick = () => toBottom(true);
		const onLang = () => draw(button.classList.contains('has-new'), true);

		// load does not bubble, hence the capture listener.
		const areaListeners = [
			['scroll', onScroll, false],
			['load', onLoad, true],
			['mousemove', onMove, false],
			['mouseleave', onLeave, false],
		];
		for (const [type, handler, capture] of areaListeners) {
			if (capture) area.addEventListener(type, handler, true);
			else area.addEventListener(type, handler);
		}
		button.addEventListener('click', onClick);
		if (win && win.addEventListener) win.addEventListener('naota:i18n', onLang);
		draw(false);

		function detach() {
			clearTimeout(retry);
			retry = null;
			for (const [type, handler, capture] of areaListeners) {
				if (capture) area.removeEventListener(type, handler, true);
				else area.removeEventListener(type, handler);
			}
			button.removeEventListener('click', onClick);
			if (win && win.removeEventListener) win.removeEventListener('naota:i18n', onLang);
			if (resizeWatcher) {
				resizeWatcher.disconnect();
				resizeWatcher = null;
			}
		}

		return {
			button,
			toBottom,
			update,
			draw,
			keep,
			nearEnd,
			holding,
			stuck: () => stuck,
			setStuck(value) {
				stuck = Boolean(value);
				update();
			},
			detach,
		};
	}

	const API = { attach, HOLD_MOVE_MS, NEAR_PX };
	if (typeof window !== 'undefined') window.NaotaChatScroll = API;
	if (typeof module !== 'undefined' && module.exports) module.exports = API;
})();
