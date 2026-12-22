// chat-paste.js: how a long paste into a chat box is handled.
//
// Both chat boxes once turned any paste over 1,500 characters or 25 lines into a
// van-ban-dan-*.txt chip on their own. A Vietnamese report gets that long fast, and the owner then
// had no idea what had gone in. Now a paste inside INLINE_CHARS and INLINE_LINES is just text. Past
// either limit a dialog shows the whole paste with three buttons: put it in the chat, attach it as
// a .txt, or cancel. Nothing changes form without the owner choosing it.
//
// Used by app.js (main chat) and teams.js (team chat). isLong and lineCount need no browser and are
// covered by tests/js/test_chat_paste.js.
((host) => {
	'use strict';

	const INLINE_CHARS = 12000;
	const INLINE_LINES = 150;

	// English wording for when the dictionary has no entry for a key.
	const FALLBACK = {
		'paste.title': 'Preview pasted text',
		'paste.note':
			'{chars} characters · {lines} lines. Paste it into the chat or attach it as a file. Nothing is cut.',
		'paste.preview': 'Full pasted text',
		'paste.cancel': 'Cancel',
		'paste.attach': 'Send as .txt file',
		'paste.inline': 'Paste right in',
	};

	const unixLines = (value) => String(value ?? '').replace(/\r\n?/g, '\n');

	const lineCount = (value) => unixLines(value).split('\n').length;

	const isLong = (value) => {
		const pasted = unixLines(value);
		return pasted.length > INLINE_CHARS || lineCount(pasted) > INLINE_LINES;
	};

	function fillTemplate(template, vars) {
		return template.replace(/\{(\w+)\}/g, (whole, name) => {
			const value = vars ? vars[name] : undefined;
			return value == null ? '' : String(value);
		});
	}

	function label(key, vars) {
		const hasDictionary = typeof window !== 'undefined' && typeof window.t === 'function';
		if (hasDictionary) {
			const translated = window.t(key, vars);
			if (translated && translated !== key) return translated;
		}
		return fillTemplate(String(FALLBACK[key] || key), vars);
	}

	function element(tag, className) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		return node;
	}

	// Build the dialog parts that only show the paste: heading, size line and read-only preview.
	function buildPreview(text) {
		const heading = element('h2');
		heading.textContent = label('paste.title');
		const summary = element('p');
		const sizes = { chars: text.length.toLocaleString(), lines: lineCount(text).toLocaleString() };
		summary.textContent = label('paste.note', sizes);
		// A read-only textarea keeps the paste exactly as it came, never read as HTML.
		const preview = element('textarea', 'nt-paste-preview');
		preview.value = text;
		preview.readOnly = true;
		preview.setAttribute('aria-label', label('paste.preview'));
		return { heading, summary, preview };
	}

	// Open the dialog with the whole paste and let the owner pick. onInline(text) or onFile(text) is
	// called after the dialog is gone; Cancel, Escape and a click on the backdrop just close it.
	function offer(rawText, onInline, onFile) {
		if (typeof document === 'undefined') return false;
		const text = unixLines(rawText);
		const focusBefore = document.activeElement;
		const backdrop = element('div', 'nt-paste-overlay');
		const dialog = element('div', 'nt-paste-dialog');
		dialog.setAttribute('role', 'dialog');
		dialog.setAttribute('aria-modal', 'true');
		dialog.setAttribute('aria-label', label('paste.title'));
		const { heading, summary, preview } = buildPreview(text);
		const buttonRow = element('div', 'nt-paste-actions');

		const close = () => {
			document.removeEventListener('keydown', handleKey, true);
			backdrop.remove();
			if (focusBefore && focusBefore.focus) focusBefore.focus();
		};

		// Keep Tab and Shift+Tab cycling through the preview and the buttons.
		const cycleFocus = (e) => {
			const stops = [preview, ...buttonRow.querySelectorAll('button')];
			const current = document.activeElement;
			let next = null;
			if (e.shiftKey && current === stops[0]) next = stops[stops.length - 1];
			if (!e.shiftKey && current === stops[stops.length - 1]) next = stops[0];
			if (next) {
				e.preventDefault();
				next.focus();
			}
		};

		function handleKey(e) {
			if (e.key === 'Escape') {
				e.preventDefault();
				e.stopPropagation();
				close();
				return;
			}
			if (e.key === 'Tab') cycleFocus(e);
		}

		const choices = [
			['paste.cancel', 'gcard-btn ghost', null],
			['paste.attach', 'gcard-btn ghost', onFile],
			['paste.inline', 'gcard-btn', onInline],
		];
		const buttons = choices.map(([key, className, choose]) => {
			const button = element('button', className);
			button.type = 'button';
			button.textContent = label(key);
			button.addEventListener('click', () => {
				close();
				if (choose) choose(text);
			});
			buttonRow.appendChild(button);
			return button;
		});

		dialog.append(heading, summary, preview, buttonRow);
		backdrop.appendChild(dialog);
		backdrop.addEventListener('click', (e) => {
			if (e.target === backdrop) close();
		});
		document.body.appendChild(backdrop);
		document.addEventListener('keydown', handleKey, true);
		buttons[buttons.length - 1].focus();
		return true;
	}

	// Put the text where the caret was at paste time, the way the browser would have.
	function insertAt(field, caret, value) {
		const usable = Boolean(field) && field.isConnected;
		if (!usable) return;
		field.focus();
		field.setRangeText(value, caret.start, caret.end, 'end');
		field.dispatchEvent(new Event('input', { bubbles: true }));
	}

	// The file "Attach .txt" adds, with the usual name van-ban-dan-HHMMSS.txt.
	function textFile(contents) {
		const at = new Date();
		const stamp = [at.getHours(), at.getMinutes(), at.getSeconds()]
			.map((part) => String(part).padStart(2, '0'))
			.join('');
		const blob = new Blob([contents], { type: 'text/plain' });
		return new File([blob], `van-ban-dan-${stamp}.txt`, { type: 'text/plain' });
	}

	const api = { INLINE_CHARS, INLINE_LINES, isLong, lineCount, offer, insertAt, textFile };
	if (host) host.NaotaPaste = api;
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : null);
