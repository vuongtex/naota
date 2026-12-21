// chat-acts.js: the little button row under each message of the Naota chat.
//
// Every bubble carries one. A USER message has: time sent, rewind, quote, copy. A NAOTA message
// has: time sent, quote, copy, pin to the table of contents, read aloud. The row stays HIDDEN
// (opacity 0) until the mouse is over the message on a computer, or the message is tapped on a
// phone (.acts-on).
//
// Only the PURE part lives here (it needs no real DOM), so node can test it:
//   node dashboard/test_chat_acts.js
// The click wiring stays in app.js, which owns sendMessage and chatInput.
//
// No em dash character may appear in this file.
(() => {
	'use strict';

	const inBrowser = () => typeof window !== 'undefined';

	// Dictionary keys of the weekday names, in Date#getDay() order (Sunday is 0).
	const WEEKDAY_KEYS = [
		'cact.thu_cn',
		'cact.thu_2',
		'cact.thu_3',
		'cact.thu_4',
		'cact.thu_5',
		'cact.thu_6',
		'cact.thu_7',
	];

	// This file runs in the browser and under node (tests require it). Node has no window and so
	// no ic(); an empty icon keeps the logic testable without the icon layer. In the browser
	// icons.js has already loaded (index.html fixes the order and a test guards it).
	const ic = inBrowser() && window.ic ? window.ic : () => '';

	// Words come from the dictionary: window.t in the browser (i18n/index.js is loaded first), and
	// vi.json read straight from disk under node so tests still see real words, not bare keys.
	function tw(key) {
		if (typeof window !== 'undefined' && window.t) return window.t(key);
		try {
			return require('./i18n/vi.json')[key] || key;
		} catch (err) {
			return key;
		}
	}

	const HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const asString = (value) => (value == null ? '' : String(value));
	const escapeHtml = (value) => asString(value).replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);
	const pad2 = (number) => (number < 10 ? `0${number}` : String(number));

	// Messages saved by older versions have no timestamp. Then there is no date (null) and the
	// time is not shown at all: showing the current time instead would be inventing it.
	function parseStamp(ts) {
		if (!ts) return null;
		const date = new Date(ts);
		return Number.isNaN(date.getTime()) ? null : date;
	}

	function fmtTime(ts) {
		const date = parseStamp(ts);
		return date ? `${pad2(date.getHours())}:${pad2(date.getMinutes())}` : '';
	}

	function fmtTimeFull(ts) {
		const date = parseStamp(ts);
		if (!date) return '';
		const weekday = tw(WEEKDAY_KEYS[date.getDay()]);
		const calendar = `${pad2(date.getDate())}/${pad2(date.getMonth() + 1)}/${date.getFullYear()}`;
		return `${weekday}, ${calendar} ${fmtTime(ts)}`;
	}

	const actionButton = (act, titleKey, face) =>
		`<button class="msg-act" type="button" data-act="${act}" title="${escapeHtml(tw(titleKey))}">${face}</button>`;

	// role is "user" or "naota".
	//
	// Under a NAOTA message only time and copy remain of the basic buttons. The old "answer the
	// question above again" button is GONE: it sat beside copy, the button used most under an
	// answer, so one slip reran the turn, spent money and could wipe the answer being read. To
	// ask again, type the question again or use "Rewind" on your own question, which stays.
	//
	// canResend=false means there is no TEXT to send again (an image without words): rewind is
	// left out rather than drawn as a button that does nothing. Omitting the argument still draws
	// it, so older callers are unchanged.
	function actsHtml(role, ts, canResend) {
		const fromUser = role === 'user';
		const hasText = canResend !== false;
		const time = fmtTime(ts);
		let html = '<div class="msg-acts">';
		if (time) {
			const fullTime = escapeHtml(fmtTimeFull(ts));
			html += `<span class="msg-time" title="${fullTime}">${escapeHtml(time)}</span>`;
		}
		// "Send again" and "Edit" became ONE Rewind button: it deletes this message and all after
		// it, puts the question back in the composer to change or resend, and the chat continues
		// from there. Resending is just rewind followed by send.
		if (fromUser && hasText) html += actionButton('rewind', 'cact.rewind', '↺');
		// Quote sets this passage above the composer for a follow-up without retyping. Both sides
		// get it and a slip costs nothing (it only adds a chip). A user message that is only an
		// image has nothing to quote, so like rewind it is left out.
		if (!fromUser || hasText) html += actionButton('quote', 'cact.quote', ic('quote'));
		html += actionButton('copy', 'cact.copy', '⧉');
		// Under an answer: PIN it to the chat's table of contents (the "≡ n/m" button) and a
		// SPEAKER that reads it aloud. Pin appears only once the bubble has a message id (CSS
		// .msg-naota[data-mid]); an answer still streaming is not saved and cannot be pinned yet.
		if (role === 'naota') {
			html += actionButton('pin', 'cact.pin', ic('pin'));
			html += actionButton('speak', 'cact.speak', ic('volume-2'));
		}
		return html + '</div>';
	}

	const isUserMsg = (el) => Boolean(el && el.classList) && el.classList.contains('msg-user');

	// The environment object to use: the one a test passed in, or the real global.
	function resolveEnv(given, kind) {
		if (given) return given;
		switch (kind) {
			case 'doc':
				return typeof document === 'undefined' ? null : document;
			case 'nav':
				return typeof navigator === 'undefined' ? null : navigator;
			default:
				return inBrowser() ? window : {};
		}
	}

	// Old-style copy through a hidden textarea and execCommand. true when the browser says it
	// copied.
	function copyWithTextarea(doc, value) {
		if (!doc || !doc.body) return false;
		const field = doc.createElement('textarea');
		field.value = value;
		field.style.cssText = 'position:fixed;opacity:0';
		doc.body.appendChild(field);
		field.select();
		let copied = false;
		try {
			copied = doc.execCommand('copy') !== false;
		} catch (err) {
			copied = false;
		}
		field.remove();
		return copied;
	}

	// Put text on the clipboard. One helper for the main chat, the Team chat and the Copy button
	// of code blocks. The clipboard API needs a secure context, so over plain HTTP (a LAN, a VPS
	// without https) or with the permission denied it falls back to a hidden textarea. Resolves
	// true when the text was copied, false when nothing worked; it never rejects. `env` (doc,
	// nav, win) exists for tests.
	function copy(text, env) {
		const given = env || {};
		const doc = resolveEnv(given.doc, 'doc');
		const nav = resolveEnv(given.nav, 'nav');
		const win = resolveEnv(given.win, 'win');
		const value = asString(text);
		const fallback = () => copyWithTextarea(doc, value);
		try {
			const clipboard = nav && nav.clipboard;
			const canUseApi = clipboard && clipboard.writeText && win.isSecureContext;
			if (canUseApi) return Promise.resolve(clipboard.writeText(value)).then(() => true, fallback);
		} catch (err) {
			// Clipboard API unusable: the textarea below takes over.
		}
		return Promise.resolve().then(fallback);
	}

	// Enter in a chat composer, for the main chat and the Team chat alike.
	//  - An IME (Vietnamese typing included) can send keydown Enter before compositionend;
	//    sending and clearing the box at that point makes the browser drop the composed letters
	//    into the empty box. isComposing is not reliable everywhere, so callers also follow
	//    compositionstart / compositionend themselves (trackComposition) and pass that flag.
	//  - When the MAIN pointer is a finger, Enter is a new line as in any messaging app: an
	//    on-screen keyboard has no Shift+Enter, so sending on Enter would rule out multi-line
	//    messages. Decided by pointer: coarse, not by screen width, so a touch laptop with a mouse
	//    still sends on Enter.
	//  - On a computer, Shift+Enter is a new line.
	// `win` exists for tests.
	function touchMain(win) {
		const view = win || (inBrowser() ? window : null);
		try {
			const canAsk = Boolean(view && view.matchMedia);
			return canAsk && Boolean(view.matchMedia('(pointer: coarse)').matches);
		} catch (err) {
			return false;
		}
	}

	function enterSends(e, composing, win) {
		if (!e || composing) return false;
		const midComposition = e.isComposing || e.keyCode === 229;
		const plainEnter = e.key === 'Enter' && !e.shiftKey;
		if (midComposition || !plainEnter) return false;
		return !touchMain(win);
	}

	// Watches compositionstart / compositionend on `root` (the input, or a container whose inputs
	// get redrawn, since the events bubble) and returns a function that says whether an IME
	// composition is under way.
	function trackComposition(root) {
		const state = { composing: false };
		if (root && root.addEventListener) {
			root.addEventListener('compositionstart', () => {
				state.composing = true;
			});
			root.addEventListener('compositionend', () => {
				state.composing = false;
			});
		}
		return () => state.composing;
	}

	// The trimmed text selected INSIDE `el` (a chat message), or "" when nothing there is
	// selected. Quoting a message with part of it selected quotes just that part (main and Team
	// chat). `win` exists for tests.
	function selectedIn(el, win) {
		const view = win || (inBrowser() ? window : null);
		try {
			const selection = view && view.getSelection && view.getSelection();
			const usable = el && selection && !selection.isCollapsed && selection.rangeCount;
			if (!usable) return '';
			const inside = el.contains(selection.getRangeAt(0).commonAncestorContainer);
			return inside ? String(selection.toString() || '').trim() : '';
		} catch (err) {
			// No selection API here.
			return '';
		}
	}

	// Long user messages fold to ten lines with "Show more" in both chats: past CLAMP_LINES lines
	// or CLAMP_CHARS characters. The text is in `.utext` (class `clamped` while folded) and the
	// toggle is a `button.clamp-more` in the same bubble; one delegated listener below serves
	// every chat on the page.
	const CLAMP_LINES = 10;
	const CLAMP_CHARS = 900;

	function isLongText(text) {
		const body = asString(text);
		if (body === '') return false;
		if (body.length > CLAMP_CHARS) return true;
		return body.split('\n').length > CLAMP_LINES;
	}

	const clampLabel = (open) => tw(open ? 'app.show_less' : 'app.show_more');

	const clampButtonHtml = (open) =>
		`<button class="clamp-more" type="button">${escapeHtml(clampLabel(open))}</button>`;

	// Unfold or fold the long message this button sits in; true when it ends up unfolded.
	function toggleClamp(btn) {
		const bubble = (btn.closest && btn.closest('.bubble, .tm-bubble')) || btn.parentNode;
		const body = bubble && bubble.querySelector('.utext');
		if (!body) return false;
		body.classList.toggle('clamped');
		const unfolded = !body.classList.contains('clamped');
		btn.textContent = clampLabel(unfolded);
		return unfolded;
	}

	if (typeof document !== 'undefined' && document.addEventListener) {
		document.addEventListener('click', (e) => {
			const clicked = e.target;
			const isToggle = clicked && clicked.classList && clicked.classList.contains('clamp-more');
			if (isToggle) toggleClamp(clicked);
		});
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
		actsHtml,
		isUserMsg,
	};

	if (inBrowser()) window.NaotaActs = exported;
	if (typeof module !== 'undefined' && module.exports) module.exports = exported;
})();
