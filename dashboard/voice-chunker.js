/* voice-chunker.js - turns streamed reply text into natural pieces to speak (Voice V3, appendix A2).

   Pure logic: no DOM and no TTS calls. app.js hands over each streamed fragment and gets back
   the pieces worth saying, one TTS request apiece. Passing every tiny stream frame to TTS made
   the voice stutter and kept setting off the "slow network" notice; every lane now runs through here.

   How a piece is cut, strongest rule first:
     1. A line break, or the last sentence stop there is (. ! ? and CJK stops), closes a piece;
        a few short sentences go out together to save requests.
     2. A turn's first piece is short so the sound starts early: from `firstWords` words it ends
        at a comma or a linking word, and at `firstMaxWords` at the last space no matter what.
     3. Pieces after that are longer; a cut inside a sentence only happens past `maxChars`.
     4. If nothing new comes in for `staleMs` while the speaker is quiet, what is held goes out
        (at least `minStaleWords` words) at the best cut close by. A busy speaker loses nothing
        by waiting, so then nothing is pushed.
   Code fences are never read aloud: an open ``` block waits until it closes and is then thrown
   away. The NAOTA_ASK `<!-- ... -->` block always ends an answer, so all from `<!--` on is dropped. */
(() => {
	'use strict';

	const DEFAULTS = {
		firstWords: 6, // first piece: end at a comma or linking word once this many words are in
		firstMaxWords: 12, // first piece: end at a space once this many words are in
		maxChars: 220, // later pieces: end inside a sentence past this length (server SPEAK_MAX)
		staleMs: 400, // quiet time before a silent speaker is handed the held text
		minStaleWords: 5, // ...but only when at least this many words are held
	};

	// A Latin stop only counts before whitespace or the end ("1.5" and "2.10.3" carry on);
	// CJK stops (。！？) need no space after them and close a sentence on their own.
	const SENTENCE_STOP = /[.!?…]+["'”’)\]]*(?=\s|$)|[。！？]+["'”’」』）)\]]*/g;

	// Linking words: a cut lands right BEFORE them. English "so" and "or" are left out on
	// purpose, as they clash with Vietnamese ("so với", "hay").
	const LINK_WORDS = 'và nhưng rồi nên thì mà vì còn hoặc hay để tuy'
		.split(' ')
		.concat(['and', 'but', 'then', 'because', 'while', 'although']);

	const FENCE = '```';
	const PASS_LIMIT = 50;

	const asText = (v) => (v == null ? '' : String(v));
	const hasWord = (s) => /[\p{L}\p{N}]/u.test(String(s || ''));

	function countWords(s) {
		const words = String(s || '')
			.trim()
			.match(/\S+/g);
		return words ? words.length : 0;
	}

	// Every match of a global regex in `text`, as an array.
	const allMatches = (re, text) => Array.from(text.matchAll(re));

	// The best cut within the first `limit` characters of `s`: just after , ; : with a space
	// behind it, or just before a linking word. -1 if there is none.
	function lastNiceCut(s, limit) {
		const head = s.slice(0, limit);
		const afterMarks = allMatches(/[,;:]\s/g, head).map((m) => m.index + 1);
		const beforeLinks = allMatches(/\s(\S+)/g, head)
			.filter((m) => m.index !== 0)
			.filter((m) => LINK_WORDS.includes(m[1].toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')))
			.map((m) => m.index);
		return Math.max(-1, ...afterMarks, ...beforeLinks);
	}

	// The first `n` words of `text`, keeping the spacing and punctuation between them (V3 shows
	// the bubble text in time with the speech). n <= 0 gives "", n past the word count gives it all.
	function takeWords(text, n) {
		const source = asText(text);
		if (n <= 0) return '';
		const words = allMatches(/\S+/g, source).slice(0, Math.ceil(n));
		const last = words[words.length - 1];
		return last ? source.slice(0, last.index + last[0].length) : '';
	}

	const lastSpace = (s, limit) => s.lastIndexOf(' ', Math.min(limit, s.length) - 1);

	// Where the last sentence stop that starts before `limit` ends, or -1.
	function lastSentenceEnd(s, limit) {
		let end = -1;
		SENTENCE_STOP.lastIndex = 0;
		for (let m = SENTENCE_STOP.exec(s); m && m.index < limit; m = SENTENCE_STOP.exec(s)) {
			end = m.index + m[0].length;
		}
		return end;
	}

	class Chunker {
		constructor(opts) {
			const merged = Object.assign({}, DEFAULTS);
			const given = opts || {};
			for (const name in given) {
				if (given[name] != null) merged[name] = given[name];
			}
			this.opts = merged;
			this.reset();
		}

		reset() {
			this.held = '';
			this.first = true; // nothing handed out yet this turn
			this.lastInputAt = 0; // ms time of the latest fragment
			this.muted = false; // `<!--` was seen: the rest of the turn is ignored
		}

		pending() {
			return this.held;
		}

		hasPending() {
			return hasWord(this.held);
		}

		// One more stream fragment. Gives back the pieces ready to say now (often none).
		push(delta, now) {
			const fragment = this.muted ? '' : asText(delta);
			if (!fragment) return [];
			this.held += fragment;
			this.lastInputAt = now || Date.now();
			const ask = this.held.indexOf('<!--');
			if (ask >= 0) {
				this.held = this.held.slice(0, ask);
				this.muted = true;
			}
			return this._collect(false);
		}

		// Turn over: give out the tail, then begin the next turn clean (short first piece again).
		flush() {
			const out = this._collect(true);
			this.reset();
			return out;
		}

		// Clock tick: a quiet speaker is handed the held text once it has been still for staleMs.
		tick(now, speakerIdle) {
			const o = this.opts;
			const ready =
				speakerIdle &&
				hasWord(this.held) &&
				!((now || Date.now()) - this.lastInputAt < o.staleMs) &&
				!this._insideFence() &&
				!(countWords(this.held) < o.minStaleWords);
			if (!ready) return [];
			const len = this.held.length;
			const nice = lastNiceCut(this.held, len);
			const cut = nice < 0 ? lastSpace(this.held, len) : nice;
			if (cut <= 0) return [];
			const piece = this.held.slice(0, cut);
			this.held = this.held.slice(cut);
			this.lastInputAt = now || Date.now();
			if (!hasWord(piece)) return [];
			this.first = false;
			return [piece];
		}

		_insideFence() {
			return (this.held.split(FENCE).length - 1) % 2 === 1;
		}

		// Take the first `size` characters off the buffer; keep them only when they hold a word.
		_take(pieces, size) {
			const piece = this.held.slice(0, size);
			this.held = this.held.slice(size);
			if (!hasWord(piece)) return;
			pieces.push(piece);
			this.first = false;
		}

		// Where the opening piece may stop, or 0 if it should wait some more.
		_openingCut() {
			const text = this.held;
			const words = countWords(text);
			const nice = words >= this.opts.firstWords ? lastNiceCut(text, text.length) : -1;
			if (nice > 0 && countWords(text.slice(0, nice)) >= 2) return nice;
			const space = words >= this.opts.firstMaxWords ? lastSpace(text, text.length) : -1;
			return space > 0 ? space + 1 : 0;
		}

		// Where a later piece that grew too long may stop, or 0 if it can wait.
		_longCut() {
			const cap = this.opts.maxChars;
			if (this.held.length < cap) return 0;
			let cut = lastNiceCut(this.held, cap);
			if (cut <= 20) cut = lastSpace(this.held, cap) + 1;
			return cut > 20 ? cut : 0;
		}

		// One step of _collect: the size of the next piece to take, or a word on what to do.
		// 'skip' = a fence block was dropped, look again; 'stop' = wait for more text.
		_nextStep(final) {
			const held = this.held;
			const fenceAt = held.indexOf(FENCE);
			// A fence right at the start: wait until it closes, then throw the block away.
			// Text in front of a fence is said first; the fence is a hard edge.
			if (fenceAt >= 0 && !held.slice(0, fenceAt).trim()) {
				const closeAt = held.indexOf(FENCE, fenceAt + FENCE.length);
				if (closeAt < 0) {
					if (final) this.held = '';
					return 'stop';
				}
				const past = closeAt + FENCE.length;
				this.held = held.slice(held.charAt(past) === '\n' ? past + 1 : past);
				return 'skip';
			}
			const edge = fenceAt < 0 ? held.length : fenceAt;
			const nl = held.indexOf('\n');
			if (nl >= 0 && nl < edge) return nl + 1;
			const sentence = lastSentenceEnd(held, edge);
			if (sentence > 0) return sentence;
			if (fenceAt >= 0) return fenceAt;
			if (final) return held.length;
			return (this.first ? this._openingCut() : this._longCut()) || 'stop';
		}

		_collect(final) {
			const pieces = [];
			for (let pass = 0; pass < PASS_LIMIT && this.held; pass += 1) {
				const step = this._nextStep(final);
				if (step === 'stop') break;
				if (step === 'skip') continue;
				// a final take empties the buffer, which also ends the loop
				this._take(pieces, step);
			}
			return pieces;
		}
	}

	// A finished text cut into whole sentences, each with its stop and the spaces that follow.
	// voice.js uses it for TTS, with the very sentence rule of the streaming path.
	function splitSentences(text) {
		const source = asText(text);
		const parts = [];
		let from = 0;
		SENTENCE_STOP.lastIndex = 0;
		for (let m = SENTENCE_STOP.exec(source); m; m = SENTENCE_STOP.exec(source)) {
			let to = m.index + m[0].length;
			while (to < source.length && /\s/.test(source.charAt(to))) to += 1;
			parts.push(source.slice(from, to));
			from = to;
			SENTENCE_STOP.lastIndex = to;
		}
		if (from < source.length) parts.push(source.slice(from));
		return parts.filter((part) => part !== '');
	}

	const api = { Chunker, DEFAULTS, countWords, lastNiceCut, takeWords, splitSentences };
	if (typeof window !== 'undefined') window.NaotaVoiceChunker = api;
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
