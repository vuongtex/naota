// chat-ask.js: the "ask back with buttons" block in the Naota chat.
//
// An answer from Naota can finish with a hidden comment:
//   <!-- NAOTA_ASK: {"question":"...","header":"...","options":[{"label":"..","desc":".."}]} -->
// Here that comment is lifted out of the answer, turned into a row of chips under the bubble, and
// a click on a chip sends its label exactly as if the user had typed it.
//
// Same route as the NAOTA_METRICS block in app.js. No MCP hub and no particular engine is needed:
// the system prompt alone makes it work on every brain.
//
// All text inside the block comes from the model, so every bit of it is escaped before it becomes
// HTML. This file must stay free of the em dash character.
(() => {
	'use strict';

	// Words come from the dictionary: window.t in the browser, where i18n/index.js is loaded first.
	// Tests require() this file under node, where `window` does not exist at all and touching
	// window.t would throw a ReferenceError, hence the typeof check. Under node vi.json is read
	// directly so the result is still a real sentence and not a bare key.
	function tw(key, vars) {
		if (typeof window !== 'undefined' && window.t) return window.t(key, vars);
		try {
			const wording = require('./i18n/vi.json')[key] || key;
			return String(wording).replace(/\{(\w+)\}/g, (placeholder, name) => {
				const value = vars ? vars[name] : undefined;
				return value == null ? placeholder : String(value);
			});
		} catch (err) {
			return key;
		}
	}

	const BLOCK_PATTERN = /<!--\s*NAOTA_ASK:\s*([\s\S]*?)\s*-->/;
	const OPTION_LIMIT = 4;
	const LABEL_LIMIT = 40;
	const HTML_ENTITIES = {
		'&': '&amp;',
		'<': '&lt;',
		'>': '&gt;',
		'"': '&quot;',
		"'": '&#39;',
	};

	const asString = (value) => (value == null ? '' : String(value));
	const escapeHtml = (value) => asString(value).replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);
	const stripped = (value) => asString(value).trim();

	// Keep a label within LABEL_LIMIT characters. The "…" only appears when text was really dropped;
	// a label of exactly LABEL_LIMIT characters is left alone.
	function shortenLabel(value) {
		const label = String(value || '');
		if (label.length > LABEL_LIMIT) return label.slice(0, LABEL_LIMIT - 1) + '…';
		return label;
	}

	const usableOption = (item) =>
		Boolean(item) && typeof item.label === 'string' && item.label.trim();

	function readOptions(block) {
		const raw = block && Array.isArray(block.options) ? block.options : [];
		const kept = raw.filter(usableOption).slice(0, OPTION_LIMIT);
		return kept.map((item) => ({
			label: shortenLabel(String(item.label).trim()),
			desc: stripped(item.desc),
		}));
	}

	function readAsk(payload) {
		const block = JSON.parse(payload);
		const options = readOptions(block);
		const question = block && typeof block.question === 'string' ? block.question.trim() : '';
		if (!question || options.length === 0) return null;
		return { question, header: stripped(block && block.header), options };
	}

	// Lift the NAOTA_ASK block out of the answer. `clean` NEVER contains it, even when its JSON is
	// broken, so a bad block can never eat Naota's reply.
	//
	// Labels are shortened HERE, on the data, not while drawing. The chip is the last thing the user
	// reads before its text leaves as their own message. Shortening only on screen would show one
	// string and send the full one, so text the user never saw (say, from an injected source) could
	// go out in their name. Doing it here makes what is shown and what is sent the same string.
	function extract(text) {
		if (typeof text !== 'string') return { clean: '', ask: null };
		const match = BLOCK_PATTERN.exec(text);
		if (match === null) return { clean: text, ask: null };
		const clean = text
			.replace(BLOCK_PATTERN, '')
			.replace(/\n{3,}/g, '\n\n')
			.trim();
		let ask = null;
		try {
			ask = readAsk(match[1]);
		} catch (err) {
			ask = null;
		}
		return { clean, ask };
	}

	// One chip. Its label was already shortened by extract(), so it is drawn as is: what is drawn
	// and what is sent stay identical. desc is a second line inside the chip, because a title only
	// shows on hover and phones have none.
	function chipHtml(option, index) {
		const label = `<span class="nt-ask-chip-label">${escapeHtml(option.label)}</span>`;
		const detail = option.desc
			? `<span class="nt-ask-chip-desc">${escapeHtml(option.desc)}</span>`
			: '';
		const hover = escapeHtml(option.desc || option.label);
		return `<button class="nt-ask-chip" type="button" data-i="${index}" title="${hover}">${label}${detail}</button>`;
	}

	// Put the chip row at the end of the .bubble of a Naota message. With live=false the row is
	// drawn already frozen (restoring history).
	function render(msgEl, ask, live) {
		const hasOptions = Boolean(ask && ask.options && ask.options.length);
		if (!msgEl || !hasOptions) return null;
		const target = msgEl.querySelector('.bubble') || msgEl;
		// Drawing again swaps the old row out instead of adding a second one.
		const oldRow = target.querySelector('.nt-ask');
		if (oldRow) oldRow.parentNode.removeChild(oldRow);
		const row = document.createElement('div');
		row.className = live ? 'nt-ask' : 'nt-ask nt-ask-done';
		const header = ask.header ? `<span class="nt-ask-tag">${escapeHtml(ask.header)}</span>` : '';
		const typeOwn = `<button class="nt-ask-chip nt-ask-other" type="button" data-other="1">${escapeHtml(tw('cask.other'))}</button>`;
		const chips = ask.options.map(chipHtml).join('');
		row.innerHTML = `<div class="nt-ask-q">${header}${escapeHtml(ask.question)}</div><div class="nt-ask-row">${chips}${typeOwn}</div>`;
		// The click handler reads the (already shortened) label from here.
		row._ask = ask;
		target.appendChild(row);
		return row;
	}

	// Freeze every row still open. Runs whenever a new message goes out (chip or typed): answering
	// an old question further up would send the conversation sideways.
	function freezeAll() {
		if (typeof document === 'undefined') return;
		for (const row of document.querySelectorAll('.nt-ask:not(.nt-ask-done)')) {
			row.classList.add('nt-ask-done');
		}
	}

	function onChipClick(e) {
		const chip = e.target.closest ? e.target.closest('.nt-ask-chip') : null;
		if (!chip) return;
		const row = chip.closest('.nt-ask');
		// A frozen row (history) ignores clicks.
		if (!row || row.classList.contains('nt-ask-done')) return;
		e.preventDefault();
		if (chip.dataset.other) {
			// "Something else": the user will type, so nothing is sent.
			const input = document.getElementById('chatInput');
			if (input) input.focus();
			return;
		}
		const chosen = row._ask && row._ask.options[Number(chip.dataset.i)];
		if (!chosen) return;
		// Mark it before sending, since NaotaSend freezes the whole row.
		chip.classList.add('nt-ask-picked');
		if (typeof window.NaotaSend === 'function') window.NaotaSend(chosen.label);
	}

	if (typeof document !== 'undefined') document.addEventListener('click', onChipClick);
	if (typeof window !== 'undefined') window.NaotaAsk = { extract, render, freezeAll };
	if (typeof module !== 'undefined' && module.exports) module.exports = { extract, render };
})();
