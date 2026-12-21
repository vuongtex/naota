// Cổng nghe dùng bộ nhận giọng sẵn có của trình duyệt, không tốn tiền. Cổng này không biết ai đang
// nói, cũng không khử tiếng ồn.
//
// Không có nút "Tập trung" và không bắt phải gọi tên. app.js chỉ bật cổng (enabled) khi gọi theo
// đường Live: im đủ lâu thì cắt nhà cung cấp để đỡ hao hạn mức, rồi câu nói thật đầu tiên (wakes)
// thì nối lại. Đường Cơ bản không có gì để cắt nên nghe suốt. Không nhờ Groq bắt tên: trình duyệt
// hay chép "Naota" thành "Nau ta", và chính bước bắt tên từng làm cuộc gọi không nối lại được.
((host) => {
	'use strict';

	const SILENCE_LIMIT_MS = 30 * 1000; // 20 giây từng bị chê là ngắn
	const CANDIDATE_LIMIT_MS = 2 * 60 * 1000;
	const MIN_WORDS_TO_RESUME = 2; // tiếng "ừ" hay tiếng ho chưa tính, "mở lịch" thì tính

	const salutation = '(?:(?:hey|hi|hello|ê|này|alo|chào)\\s+)?';
	const boundary = '(?=$|[\\s,.!?:;])';
	const buildPattern = (names) =>
		new RegExp('^' + salutation + '(?:' + names + ')' + boundary, 'iu');

	// Tên gọi đúng.
	const NAME_PATTERN = buildPattern('naota|nauta|naôta');
	// Những cách Web Speech chép lệch tên ("Nau ta ơi", "Nota"). Khớp mẫu này KHÔNG mở cổng, chỉ cho
	// gửi tiếng sang tai nghe chính để cổng xét lại trên chữ tai đó chép ra.
	const NEAR_NAME_PATTERN = buildPattern('nau\\s+ta|nota|nô\\s*ta|na\\s+ô\\s*ta|nao\\s+ta');

	const trimmed = (value) => String(value || '').trim();
	const mentionsName = (value) => NAME_PATTERN.test(trimmed(value));
	const countWords = (value) => (value.match(/\p{L}+/gu) || []).length;

	class Attention {
		constructor(options = {}) {
			const {
				now = Date.now,
				idleMs = SILENCE_LIMIT_MS,
				candidateMs = CANDIDATE_LIMIT_MS,
			} = options;
			this.now = now;
			this.idleMs = idleMs;
			this.candidateMs = candidateMs;
			this.enabled = true;
			this.stop();
		}

		// Dời hạn im lặng ra thêm một khoảng idleMs tính từ bây giờ.
		extendDeadline() {
			this.until = this.now() + this.idleMs;
		}

		start() {
			this.running = true;
			this.extendDeadline();
			this.candidateUntil = 0;
		}

		stop() {
			this.running = false;
			this.until = 0;
			this.candidateUntil = 0;
		}

		// Cổng đang đóng chờ người gọi: đã qua cả hạn im lặng lẫn hạn của câu đang nói dở.
		waiting() {
			if (this.running && this.enabled) {
				const openUntil = Math.max(this.until, this.candidateUntil);
				return this.now() >= openUntil;
			}
			return false;
		}

		keepActive() {
			if (!this.running) return;
			if (this.waiting()) return;
			this.extendDeadline();
		}

		preview(text) {
			if (trimmed(text) === '') {
				this.candidateUntil = 0;
				return false;
			}
			if (!this.running) return false;
			// Cổng đóng thì chữ tạm phải gọi tên; chữ chốt sau đó vẫn bị xét tên lại trong accept.
			if (this.waiting()) return mentionsName(text);
			// Ghim hạn một lần lúc câu bắt đầu: bộ nhận giọng kẹt chữ tạm không giữ cổng mở mãi được.
			if (this.candidateUntil === 0) this.candidateUntil = this.now() + this.candidateMs;
			return true;
		}

		wakeCandidate(text) {
			if (!this.running) return false;
			return NEAR_NAME_PATTERN.test(trimmed(text));
		}

		// Câu này có đủ thật để nối lại phiên Live đã cắt vì im lâu không: có gọi tên, hoặc đủ số chữ.
		wakes(text) {
			const sentence = trimmed(text);
			return NAME_PATTERN.test(sentence) || countWords(sentence) >= MIN_WORDS_TO_RESUME;
		}

		accept(text) {
			let allowed = false;
			if (this.running && trimmed(text) !== '') {
				allowed = this.waiting() ? mentionsName(text) : true;
			}
			this.candidateUntil = 0;
			if (allowed) this.extendDeadline();
			return allowed;
		}
	}

	// Phương án dự phòng khi trình duyệt không có (hoặc chặn) bộ nhận giọng: đo độ to của mic, to
	// hơn tiếng nền đủ lâu thì coi là có người nói. Tiếng nền chỉ học từ lúc yên và bị giới hạn trên,
	// vì học từ mẫu đầu (lúc người ta đang nói) sẽ làm bộ đo điếc luôn, như bộ bắt ngắt lời từng bị.
	class SpeechLevel {
		constructor(options = {}) {
			const { now = Date.now, minRms = 0.02, ratio = 3, holdMs = 350, floorCap = 0.03 } = options;
			this.now = now;
			this.minRms = minRms;
			this.ratio = ratio;
			this.holdMs = holdMs;
			this.floorCap = floorCap;
			this.floor = 0.004;
			this.since = 0;
		}

		feed(rms) {
			const at = this.now();
			const loudEnough = rms > Math.max(this.minRms, this.ratio * this.floor);
			if (!loudEnough) {
				// Trượt tiếng nền về phía mẫu yên này, nhưng không vượt trần.
				this.floor = Math.min(this.floorCap, 0.95 * this.floor + 0.05 * rms);
				this.since = 0;
				return false;
			}
			if (this.since === 0) this.since = at;
			return at - this.since >= this.holdMs;
		}
	}

	const exported = { Attention, SpeechLevel, IDLE_MS: SILENCE_LIMIT_MS };
	if (typeof module === 'object' && module.exports) {
		module.exports = exported;
	} else {
		host.NaotaVoiceAttention = exported;
	}
})(typeof window !== 'undefined' ? window : globalThis);
