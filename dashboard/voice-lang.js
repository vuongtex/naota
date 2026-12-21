// Picks the Edge voice for the "Auto by language" option of the basic call path. No DOM here.
//
// What decides the voice is the script of the text about to be read aloud: Vietnamese tone marks,
// kana, Han, Hangul, Thai, Cyrillic, and plain Latin for the rest. The language Whisper reports is
// useless for this: recognition is locked to the UI language (vi-VN or en-US) so a short Vietnamese
// sentence is never mistranslated, which means that field just echoes the lock. And the speaker
// reads the reply, not the question, so the reply is what counts.
//
// To stop the voice jumping back and forth: a chunk under 3 words ("OK.", "Dạ.") never changes it,
// and a new language must show up in 2 chunks running, unless one chunk is 6 words or longer.
(() => {
	'use strict';

	// Language code to Edge voice. Latin text that is not Vietnamese is read by Emma, a multilingual
	// voice that handles French, Spanish and German well too.
	const VOICES = {
		vi: 'vi-VN-HoaiMyNeural',
		en: 'en-US-EmmaMultilingualNeural',
		ja: 'ja-JP-NanamiNeural',
		zh: 'zh-CN-XiaoxiaoNeural',
		ko: 'ko-KR-SunHiNeural',
		th: 'th-TH-PremwadeeNeural',
		ru: 'ru-RU-SvetlanaNeural',
	};
	const SHORT_CHUNK_WORDS = 3; // fewer words than this never move the voice
	const LONG_CHUNK_WORDS = 6; // this many words move it straight away
	const SHARED_MARK_RATIO = 0.06;

	// Letters that, among Latin-script languages, only Vietnamese writes.
	const VIETNAMESE_ONLY = /[đĐưƯơƠăĂ]|[ạảấầẩẫậắằẳẵặẹẻẽếềểễệỉĩịọỏốồổỗộớờởỡợụủũứừửữựỳỵỷỹ]/i;
	// Marks Vietnamese shares with French or Spanish. "Chào anh, em là Naota." has nothing but à, so
	// when these are frequent enough and no letter foreign to Vietnamese appears, it is Vietnamese.
	const SHARED_MARKS = /[àáâãèéêìíòóôõùúý]/gi;
	const FOREIGN_LATIN =
		/[\u00e7\u0153\u00eb\u00ef\u00ff\u00f1\u00df\u00fc\u00f6\u00e4\u00bf\u00a1]/i;
	const ANY_LATIN = /[A-Za-z\u00c0-\u024f\u1e00-\u1eff]/g;
	const ASCII_LETTER = /[A-Za-z]/g;
	const CYRILLIC = /[\u0400-\u04ff]/g;
	const DENSE_CHAR = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0e00-\u0e7f]/g;
	const WORD_RUN = /[A-Za-z\u00c0-\u024f\u1e00-\u1eff\u0400-\u04ff]+/g;
	const LATIN_TOKEN = /[A-Za-z\u00c0-\u024f\u1e00-\u1eff]+(?:['\u2019][A-Za-z]+)*/g;
	const NON_ASCII = /[\u0080-\uffff]/;

	// Checked top to bottom. Kana is only ever Japanese, so it has to win over Han.
	const SCRIPT_ORDER = [
		['ja', /[\u3040-\u30ff]/],
		['ko', /[\uac00-\ud7af]/],
		['th', /[\u0e00-\u0e7f]/],
		['zh', /[\u3400-\u9fff]/],
	];

	const asText = (value) => String(value || '');
	const hits = (pattern, text) => (text.match(pattern) || []).length;

	// Rough count of spoken words: each Latin or Cyrillic word is one, CJK and Thai characters go two
	// to a word.
	function words(text) {
		const source = asText(text);
		return hits(WORD_RUN, source) + Math.ceil(hits(DENSE_CHAR, source) / 2);
	}

	function looksVietnamese(text) {
		if (VIETNAMESE_ONLY.test(text)) return true;
		const latin = hits(ANY_LATIN, text);
		if (latin === 0 || FOREIGN_LATIN.test(text)) return false;
		return hits(SHARED_MARKS, text) / latin >= SHARED_MARK_RATIO;
	}

	function detect(text) {
		const source = asText(text);
		const script = SCRIPT_ORDER.find((entry) => entry[1].test(source));
		if (script) return script[0];
		if (hits(CYRILLIC, source) > hits(ASCII_LETTER, source)) return 'ru';
		if (looksVietnamese(source)) return 'vi';
		return hits(ANY_LATIN, source) > 0 ? 'en' : '';
	}

	// Short English words that give an English message away. Read aloud (owner) uses the language of
	// the WHOLE message: an English answer is read as English, a Vietnamese one keeps the Vietnamese
	// way of saying the English words in it. phien_am.is_english_text on the server follows the same
	// rule. Left out on purpose because they are also Vietnamese words: to, in, do, so, no, an, a, me,
	// he.
	const ENGLISH_MARKERS = Object.fromEntries(
		[
			'the is are was were been will would can could should does did have has had not',
			'of for with from and but if than then that this these those there here',
			"you your yours we our they their them it's its i'm i've i'll don't doesn't can't",
			'what when where why how who which please just also very about into over',
		]
			.flatMap((line) => line.split(' '))
			.map((word) => [word, 1]),
	);

	function messageLang(text) {
		const source = asText(text);
		let marked = 0;
		let english = 0;
		for (const token of source.match(LATIN_TOKEN) || []) {
			if (NON_ASCII.test(token)) marked += 1;
			if (ENGLISH_MARKERS[token.toLowerCase().replace('\u2019', "'")]) english += 1;
		}
		if (english >= 2 && english >= marked) return 'en';
		if (marked > 0 && detect(source) === 'vi') return 'vi';
		return '';
	}

	// Value of the `en` parameter read aloud passes to /tts: "1" English, "0" Vietnamese, "" unsure.
	const TTS_FLAG = { en: '1', vi: '0' };
	const englishFlag = (text) => TTS_FLAG[messageLang(text)] || '';

	const voiceFor = (lang, fallback) => VOICES[lang] || fallback || VOICES.en;

	// Each NaotaVoice keeps one of these. `start` is the language spoken until a chunk says otherwise.
	class Tracker {
		constructor(start) {
			this.lang = VOICES[start] ? start : 'vi';
			this.candidate = '';
			// Every chunk is asked for twice back to back (preload, then play), so remember the last one.
			this._memoText = null;
			this._memoVoice = '';
		}

		reset(start) {
			if (VOICES[start]) this.lang = start;
			this.candidate = '';
			this._memoText = null;
		}

		_follow(heard, size) {
			if (heard === this.lang) {
				this.candidate = '';
				return;
			}
			if (!heard || size < SHORT_CHUNK_WORDS) return;
			const switchNow = size >= LONG_CHUNK_WORDS || heard === this.candidate;
			if (switchNow) this.lang = heard;
			this.candidate = switchNow ? '' : heard;
		}

		pick(text) {
			const chunk = asText(text);
			if (chunk !== this._memoText) {
				this._follow(detect(chunk), words(chunk));
				this._memoText = chunk;
				this._memoVoice = voiceFor(this.lang);
			}
			return this._memoVoice;
		}
	}

	const api = { VOICES, detect, messageLang, englishFlag, words, voiceFor, Tracker };
	if (typeof window !== 'undefined') window.NaotaVoiceLang = api;
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
