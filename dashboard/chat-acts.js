// chat-acts.js: the row of small buttons under every message in the Naota chat.
// Each bubble has one. Under a USER message: send time, rewind, quote, copy. Under a NAOTA message:
// send time, quote, copy, pin to the table of contents, read aloud. The row stays HIDDEN (opacity 0)
// until the pointer rests on the message on a computer, or the message is tapped on a phone
// (.acts-on).
// Only the PURE part sits here (no real DOM needed), which lets node test it:
//   node dashboard/test_chat_acts.js
// app.js keeps the click wiring, because sendMessage and chatInput belong to it.
// This file must never contain an em dash character.
(() => {
	'use strict';

	const inBrowser = () => typeof window !== 'undefined';

	// Run `job` and hand back its result, or `otherwise` when it throws. Every browser API touched
	// below (clipboard, execCommand, matchMedia, getSelection) can be missing or refuse, and none of
	// those failures should reach the chat.
	function attempt(job, otherwise) {
		try {
			return job();
		} catch (err) {
			return otherwise;
		}
	}

	// Dictionary keys of the weekday names, indexed like Date#getDay() (0 is Sunday).
	const WEEKDAY_KEYS = [
		'cact.thu_cn',
		'cact.thu_2',
		'cact.thu_3',
		'cact.thu_4',
		'cact.thu_5',
		'cact.thu_6',
		'cact.thu_7',
	];

	// The file runs in the browser and under node (tests require it). Node has no window, hence no
	// ic(); an empty icon keeps the logic testable without the icon layer. In the browser icons.js
	// is already loaded (index.html fixes the order and a test watches it).
	const ic = inBrowser() && window.ic ? window.ic : () => '';

	// Words come from the dictionary: window.t in the browser (i18n/index.js loads first), and under
	// node vi.json read from disk, so tests see real words instead of bare keys.
	function tw(key) {
		if (typeof window !== 'undefined' && window.t) return window.t(key);
		return attempt(() => require('./i18n/vi.json')[key] || key, key);
	}

	const HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const asString = (value) => (value == null ? '' : String(value));
	const escapeHtml = (value) => asString(value).replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);
	const pad2 = (number) => (number < 10 ? `0${number}` : String(number));

	// Older versions saved messages without a timestamp. Those get no date (null) and show no time
	// at all: printing the current time in its place would be making it up.
	function parseStamp(ts) {
		const date = ts ? new Date(ts) : null;
		return date && !Number.isNaN(date.getTime()) ? date : null;
	}

	function fmtTime(ts) {
		const date = parseStamp(ts);
		return date ? `${pad2(date.getHours())}:${pad2(date.getMinutes())}` : '';
	}

	function fmtTimeFull(ts) {
		const date = parseStamp(ts);
		if (!date) return '';
		const day = `${pad2(date.getDate())}/${pad2(date.getMonth() + 1)}/${date.getFullYear()}`;
		return `${tw(WEEKDAY_KEYS[date.getDay()])}, ${day} ${fmtTime(ts)}`;
	}

	// What stands under a message: the hour alone for today, the day in front for an older one, the
	// year too when it is not this year. Same order as the full time in the tooltip.
	function fmtTimeShort(ts, now) {
		const date = parseStamp(ts);
		if (!date) return '';
		const today = now ? new Date(now) : new Date();
		if (date.toDateString() === today.toDateString()) return fmtTime(ts);
		const day = `${pad2(date.getDate())}/${pad2(date.getMonth() + 1)}`;
		const year = date.getFullYear() === today.getFullYear() ? '' : `/${date.getFullYear()}`;
		return `${day}${year} ${fmtTime(ts)}`;
	}

	const actionButton = (act, titleKey, face) =>
		`<button class="tin-lam1" type="button" data-act="${act}" title="${escapeHtml(tw(titleKey))}">${face}</button>`;

	// role is "user" or "naota".
	// Of the basic buttons, only time and copy are left under a NAOTA message. The old "answer the
	// question above again" button is GONE: it sat next to copy, the most used button under an
	// answer, so a single slip reran the turn, spent money and could wipe the answer being read. To
	// ask again, type the question again or press "Rewind" on your own question, which stays.
	// canResend=false says there is no TEXT to send again (an image without words), so rewind is
	// left out instead of drawn as a dead button. Leaving the argument off still draws it, which
	// keeps older callers as they were.
	function actsHtml(role, ts, canResend) {
		const fromUser = role === 'user';
		const hasText = canResend !== false;
		const fromNaota = role === 'naota';
		const time = fmtTimeShort(ts);
		const timeChip = time
			? `<span class="tin-gio" title="${escapeHtml(fmtTimeFull(ts))}">${escapeHtml(time)}</span>`
			: '';
		// A false entry is a button this message does not get.
		const buttons = [
			// "Send again" and "Edit" merged into ONE Rewind button: it removes this message and
			// every later one, puts the question back in the composer to change or resend, and the
			// chat goes on from there. Resending is simply rewind and then send.
			fromUser && hasText && actionButton('rewind', 'cact.rewind', '↺'),
			// Quote places this passage above the composer for a follow-up without retyping. Both
			// sides get it and a slip costs nothing (it only adds a chip). A user message holding
			// only an image has nothing to quote, so, like rewind, it is left out.
			(!fromUser || hasText) && actionButton('quote', 'cact.quote', ic('quote')),
			actionButton('copy', 'cact.copy', '⧉'),
			// Under an answer: PIN it to the chat's table of contents (the "≡ n/m" button) and a
			// SPEAKER that reads it aloud. Pin shows only once the bubble has a message id (CSS
			// .msg-naota[data-mid]); an answer still streaming is unsaved and cannot be pinned yet.
			fromNaota && actionButton('pin', 'cact.pin', ic('pin')),
			fromNaota && actionButton('speak', 'cact.speak', ic('volume-2')),
		];
		return `<div class="tin-lam">${timeChip}${buttons.filter(Boolean).join('')}</div>`;
	}

	const isUserMsg = (el) => Boolean(el && el.classList) && el.classList.contains('tin-nguoi2');

	// Where each environment object comes from when a test did not pass its own.
	const REAL_ENV = {
		doc: () => (typeof document === 'undefined' ? null : document),
		nav: () => (typeof navigator === 'undefined' ? null : navigator),
		win: () => (inBrowser() ? window : {}),
	};
	const resolveEnv = (given, kind) => given || REAL_ENV[kind]();

	// The old way to copy: a hidden textarea plus execCommand. true when the browser reports that it
	// copied.
	function copyWithTextarea(doc, value) {
		const page = doc && doc.body;
		if (!page) return false;
		const field = doc.createElement('textarea');
		field.value = value;
		field.style.cssText = 'position:fixed;opacity:0';
		page.appendChild(field);
		field.select();
		const copied = attempt(() => doc.execCommand('copy') !== false, false);
		field.remove();
		return copied;
	}

	// Put text on the clipboard: one helper shared by the main chat, the Team chat and the Copy
	// button of code blocks. The clipboard API wants a secure context, so on plain HTTP (a LAN, a VPS
	// without https) or with the permission refused it falls back to a hidden textarea. Resolves
	// true once the text is copied, false when nothing worked; it never rejects. `env` (doc, nav,
	// win) is there for tests.
	function copy(text, env) {
		const given = env || {};
		const doc = resolveEnv(given.doc, 'doc');
		const nav = resolveEnv(given.nav, 'nav');
		const win = resolveEnv(given.win, 'win');
		const value = asString(text);
		const fallback = () => copyWithTextarea(doc, value);
		// A clipboard API that is absent or throws leaves this null, and the textarea takes over.
		const viaApi = attempt(() => {
			const clipboard = nav && nav.clipboard;
			const usable = clipboard && clipboard.writeText && win.isSecureContext;
			return usable ? Promise.resolve(clipboard.writeText(value)).then(() => true, fallback) : null;
		}, null);
		return viaApi || Promise.resolve().then(fallback);
	}

	// Enter in a chat composer, the main chat and the Team chat alike.
	//  - An IME (Vietnamese typing included) may fire keydown Enter before compositionend; sending
	//    and emptying the box right then makes the browser drop the composed letters into the empty
	//    box. isComposing is not reliable everywhere, so callers also track compositionstart /
	//    compositionend themselves (trackComposition) and pass that flag in.
	//  - When the MAIN pointer is a finger, Enter starts a new line as in any messaging app: an
	//    on-screen keyboard has no Shift+Enter, so sending on Enter would make multi-line messages
	//    impossible. The pointer decides (coarse), not the screen width, so a touch laptop with a
	//    mouse still sends on Enter.
	//  - On a computer, Shift+Enter is a new line.
	// `win` is there for tests.
	function touchMain(win) {
		const view = win || (inBrowser() ? window : null);
		return attempt(
			() => Boolean(view && view.matchMedia) && Boolean(view.matchMedia('(pointer: coarse)').matches),
			false,
		);
	}

	function enterSends(e, composing, win) {
		if (!e || composing) return false;
		const midComposition = e.isComposing || e.keyCode === 229;
		const plainEnter = e.key === 'Enter' && !e.shiftKey;
		return plainEnter && !midComposition && !touchMain(win);
	}

	// Follows compositionstart / compositionend on `root` (the input itself, or a container whose
	// inputs get redrawn, since the events bubble) and returns a function telling whether an IME
	// composition is in progress.
	function trackComposition(root) {
		let composing = false;
		const canListen = Boolean(root && root.addEventListener);
		if (canListen) {
			root.addEventListener('compositionstart', () => (composing = true));
			root.addEventListener('compositionend', () => (composing = false));
		}
		return () => composing;
	}

	// The trimmed text selected INSIDE `el` (a chat message), or "" when nothing in it is selected.
	// Quoting a message while part of it is selected quotes only that part (main and Team chat).
	// `win` is there for tests.
	function selectedIn(el, win) {
		const view = win || (inBrowser() ? window : null);
		// No selection API here: nothing counts as selected.
		return attempt(() => {
			const selection = view && view.getSelection && view.getSelection();
			const usable = el && selection && !selection.isCollapsed && selection.rangeCount;
			if (!usable) return '';
			const inside = el.contains(selection.getRangeAt(0).commonAncestorContainer);
			return inside ? String(selection.toString() || '').trim() : '';
		}, '');
	}

	// Long user messages fold to ten lines behind "Show more" in both chats: past CLAMP_LINES lines
	// or CLAMP_CHARS characters. The text sits in `.utext` (class `clamped` while folded) and the
	// toggle is a `button.gon2-them` in the same bubble; the one delegated listener below serves
	// every chat on the page.
	const CLAMP_LINES = 10;
	const CLAMP_CHARS = 900;

	function isLongText(text) {
		const body = asString(text);
		return body !== '' && (body.length > CLAMP_CHARS || body.split('\n').length > CLAMP_LINES);
	}

	const clampLabel = (open) => tw(open ? 'app.show_less' : 'app.show_more');

	const clampButtonHtml = (open) =>
		`<button class="gon2-them" type="button">${escapeHtml(clampLabel(open))}</button>`;

	// Fold or unfold the long message holding this button; true when it ends up unfolded.
	function toggleClamp(btn) {
		const bubble = (btn.closest && btn.closest('.bubble, .doi-bubble')) || btn.parentNode;
		const body = bubble && bubble.querySelector('.utext');
		if (!body) return false;
		body.classList.toggle('clamped');
		const unfolded = !body.classList.contains('clamped');
		btn.textContent = clampLabel(unfolded);
		return unfolded;
	}

	function onPageClick(e) {
		const clicked = e.target;
		if (clicked && clicked.classList && clicked.classList.contains('gon2-them')) toggleClamp(clicked);
	}

	if (typeof document !== 'undefined' && document.addEventListener) {
		document.addEventListener('click', onPageClick);
	}

	const exported = {
		copy,
		isLongText,
		clampButtonHtml,
		toggleClamp,
		selectedIn,
		enterSends,
		touchMain,
		trackComposition,
		fmtTime,
		fmtTimeFull,
		fmtTimeShort,
		actsHtml,
		isUserMsg,
	};

	if (inBrowser()) window.NaotaActs = exported;
	if (typeof module !== 'undefined' && module.exports) module.exports = exported;
})();
