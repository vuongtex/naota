// boot-splash.js: the screen shown while Naota starts.
//
// One start-up screen from the first paint until the interface is ready to use. #bootSplash is
// plain HTML at the top of <body>, so it is there before any script runs; this file only decides
// when to take it away:
//
// - console.js calls NaotaBoot.pageStarted() once the first page is open;
// - from then on the splash stays while a "Loading..." line (.pg-loading) is visible, so the page
//   shows with its data and not just its frame;
// - that wait is capped at DATA_MAX_MS (2026-11-12). Slow lists used to keep the splash up for the
//   whole MAX_MS and Naota looked slow; now the app comes up within seconds and the slow list keeps
//   its own "Loading..." line, as on any later page;
// - nothing (a script error, a page that never starts) keeps it past MAX_MS;
// - only a loader really in view counts (2026-11-12): the "Loading more..." line at the bottom of
//   the endless chat list sits below its list's fold and held every start for DATA_MAX_MS;
// - the dictionary is part of the first page (2026-11-12): within the same DATA_MAX_MS the splash
//   also waits for the words, so an early app never shows raw keys.
//
// Timing of the hand-over (2026-11-12, local server: data in at 0.29 s, splash gone at 0.70 s):
// the page is looked at every CHECK_MS, the splash goes after QUIET_MS without a loader (it used to
// be two 120 ms looks in a row), and the fade takes FADE_MS (it was 250 ms; console.css matches).
//
// When the server has been up for less than JUST_STARTED_S (after an update or a restart: `up` in
// the naota-fresh block) a second line says the first open is a little slower while it warms up.
// The pure helpers are exported so tests can call them.
(() => {
	'use strict';

	const MAX_MS = 12000; // hard limit on how long the splash can cover the app
	const DATA_MAX_MS = 4000; // once the first page is open, how long its data may hold the splash
	const CHECK_MS = 40; // interval between looks for a visible "Loading..." line
	const QUIET_MS = 80; // loader-free time needed before leaving (lists can load one after another)
	const FADE_MS = 150; // same as the .boot-splash transition in console.css
	const JUST_STARTED_S = 120;

	// Screen size from the test environment when given, otherwise from the window.
	function screenSize(env, key, windowKey) {
		if (env[key] != null) return env[key];
		if (typeof window === 'undefined') return 0;
		return window[windowKey];
	}

	// Does this element cut off what overflows it (a scrolling or clipping box)?
	function clipsContent(element) {
		try {
			const { overflowX, overflowY } = getComputedStyle(element);
			return overflowY !== 'visible' || overflowX !== 'visible';
		} catch (err) {
			return false;
		}
	}

	const noOverlap = (inner, outer) =>
		inner.bottom <= outer.top ||
		inner.top >= outer.bottom ||
		inner.right <= outer.left ||
		inner.left >= outer.right;

	// Can the owner actually see this element? (2026-11-12) Having a box is not enough: a line below
	// the fold of its scrolling list is not something anyone waits for. Tests pass `env` as
	// { w, h, clips(el) }. When the geometry cannot be read, the element counts as visible.
	function onScreen(element, env) {
		if (!element.getBoundingClientRect) return true;
		const rect = element.getBoundingClientRect();
		if (!rect) return true;
		const settings = env || {};
		const width = screenSize(settings, 'w', 'innerWidth');
		const height = screenSize(settings, 'h', 'innerHeight');
		const viewportBox = { top: 0, left: 0, bottom: height, right: width };
		if (width && height && noOverlap(rect, viewportBox)) return false;
		const cutsOff = settings.clips || clipsContent;
		let ancestor = element.parentElement;
		while (ancestor) {
			const hiddenHere =
				ancestor.getBoundingClientRect &&
				cutsOff(ancestor) &&
				noOverlap(rect, ancestor.getBoundingClientRect());
			if (hiddenHere) return false;
			ancestor = ancestor.parentElement;
		}
		return true;
	}

	// Loaders nobody waits for: the ones inside the splash, and lines marked data-boot-skip that are
	// meant to stay (the "Loading more..." line closing an endless list).
	function skipped(n) {
		if (!n.closest) return false;
		return Boolean(n.closest('#bootSplash') || n.closest('[data-boot-skip]'));
	}

	// Is any "Loading..." line in sight outside the splash? `nodes` is a list of elements.
	function loaderVisible(nodes, env) {
		for (const node of nodes) {
			if (skipped(node)) continue;
			const hasBox = node.getClientRects && node.getClientRects().length;
			if (hasBox && onScreen(node, env)) return true;
		}
		return false;
	}

	function justStarted(fresh) {
		const uptime = fresh ? Number(fresh.up) : fresh;
		if (!isFinite(uptime)) return false;
		return uptime >= 0 && uptime < JUST_STARTED_S;
	}

	// Should the splash leave now? `startedAt` is when the first page opened (0 means not yet) and
	// `quietSince` is when the last loader went away (0 means one is showing). All on one ms clock.
	function shouldHide(now, startedAt, quietSince) {
		if (!startedAt) return false;
		const dataWaitOver = now - startedAt >= DATA_MAX_MS;
		if (dataWaitOver) return true;
		if (!quietSince) return false;
		return now - quietSince >= QUIET_MS;
	}

	// Is the dictionary in? Without it every label a script draws is a raw key (`page.chat.label`).
	// No i18n module, or one that fails, counts as ready; DATA_MAX_MS caps this wait as well.
	function wordsReady(w) {
		try {
			const dictionary = w && w.NaotaI18n;
			const canAsk = Boolean(dictionary) && typeof dictionary.ready === 'function';
			return canAsk ? Boolean(dictionary.ready()) : true;
		} catch (err) {
			return true;
		}
	}

	const api = {
		loaderVisible,
		onScreen,
		wordsReady,
		justStarted,
		shouldHide,
		MAX_MS,
		DATA_MAX_MS,
		QUIET_MS,
		FADE_MS,
		JUST_STARTED_S,
	};
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
	if (typeof window === 'undefined' || typeof document === 'undefined') return;

	const splash = document.getElementById('bootSplash');
	let finished = !splash;
	let openedAt = 0;
	let calmSince = 0;
	let ticker = 0;

	function hide() {
		if (finished) return;
		finished = true;
		clearInterval(ticker);
		splash.classList.add('boot-out');
		splash.setAttribute('aria-busy', 'false');
		const removeLater = () => {
			const parent = splash.parentNode;
			if (parent) parent.removeChild(splash);
		};
		setTimeout(removeLater, FADE_MS + 10);
	}

	function busy() {
		return loaderVisible(document.querySelectorAll('.pg-loading')) || !wordsReady(window);
	}

	function check() {
		if (finished || !openedAt) return;
		const now = Date.now();
		if (busy()) calmSince = 0;
		else calmSince = calmSince || now;
		if (shouldHide(now, openedAt, calmSince)) hide();
	}

	api.pageStarted = () => {
		if (finished || openedAt) return;
		openedAt = Date.now();
		// Look once right away: a page with nothing to load starts its quiet time now.
		check();
		ticker = setInterval(check, CHECK_MS);
	};
	api.hide = hide;
	window.NaotaBoot = api;

	// Tell the owner the server has only just started, if the fingerprint block says so.
	function noteFreshStart() {
		try {
			const fingerprint = document.getElementById('naota-fresh') || {};
			const info = JSON.parse(fingerprint.textContent || '{}');
			if (!justStarted(info)) return;
			const secondLine = document.getElementById('bootSub');
			if (secondLine) secondLine.hidden = false;
		} catch (err) {
			// No readable block: nothing extra to show.
		}
	}

	if (!finished) {
		setTimeout(hide, MAX_MS);
		noteFreshStart();
	}
})();
