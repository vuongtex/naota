// Rào nghe của chế độ gọi Live. Chỉ dựa vào bộ nhận giọng có sẵn trong trình duyệt (miễn phí), nên
// nó không phân biệt được ai đang nói và cũng không lọc tiếng ồn.
//
// Cách app.js dùng: chỉ đường Live mới bật rào (enabled). Im lặng đủ lâu thì app.js ngắt nhà cung
// cấp cho đỡ tốn hạn mức; câu nói thật đầu tiên sau đó (wakes) thì nối lại. Đường Cơ bản không có gì
// để ngắt nên cứ nghe liên tục. Không có nút "Tập trung", không bắt gọi tên, và không nhờ Groq dò
// tên: trình duyệt hay chép "Naota" thành "Nau ta", và chính bước dò tên đó từng làm cuộc gọi kẹt.
((root) => {
	'use strict';

	// Bao lâu không ai nói thì rào đóng. 20 giây trước đây bị chê là ngắn quá.
	const IDLE_MS = 30 * 1000;
	// Một câu đang nói dở giữ rào mở tối đa chừng này, kể cả khi chữ tạm cứ kẹt mãi.
	const SENTENCE_MS = 2 * 60 * 1000;
	// Số chữ tối thiểu để nối lại cuộc gọi đã ngắt: "ừ" hay tiếng ho không đủ, "mở lịch" thì đủ.
	const RESUME_WORDS = 2;

	// ---- Nhận ra câu gọi tên Naota ------------------------------------------------------------
	// Câu có thể mở đầu bằng một lời chào ("ê Naota", "hey Naota"), rồi tới tên, rồi hết câu hoặc
	// một dấu ngắt. "Naotacript" vì thế không tính là gọi tên.
	const GREETINGS = ['hey', 'hi', 'hello', 'ê', 'này', 'alo', 'chào'];

	function callPattern(spellings) {
		const greeting = `(?:(?:${GREETINGS.join('|')})\\s+)?`;
		const name = `(?:${spellings.join('|')})`;
		const end = '(?=$|[\\s,.!?:;])';
		return new RegExp(`^${greeting}${name}${end}`, 'iu');
	}

	const wake = {
		// Cách viết đúng của tên.
		exact: callPattern(['naota', 'nauta', 'naôta']),
		// Những cách Web Speech chép trật ("Nau ta ơi", "Nota"). Khớp ở đây KHÔNG mở rào; nó chỉ cho
		// phép gửi tiếng sang tai nghe chính để rào xét lại trên chữ do tai đó chép.
		near: callPattern(['nau\\s+ta', 'nota', 'nô\\s*ta', 'na\\s+ô\\s*ta', 'nao\\s+ta']),
	};

	const clean = (text) => String(text || '').trim();
	const callsName = (text) => wake.exact.test(clean(text));
	const wordsIn = (text) => (text.match(/\p{L}+/gu) || []).length;

	// ---- Rào thời gian ------------------------------------------------------------------------
	// until          hạn im lặng: qua mốc này mà không ai nói thì rào đóng
	// candidateUntil hạn của câu đang nói dở (0 = không có câu nào dở)
	// Rào đóng nghĩa là: đang chạy, đang bật, và đã qua CẢ HAI hạn. Khi đóng, chỉ câu gọi tên mới lọt.
	class Attention {
		constructor({ now = Date.now, idleMs = IDLE_MS, candidateMs = SENTENCE_MS } = {}) {
			Object.assign(this, { now, idleMs, candidateMs, enabled: true });
			this.stop();
		}

		start() {
			this.running = true;
			this.candidateUntil = 0;
			this._pushIdleDeadline();
		}

		stop() {
			Object.assign(this, { running: false, until: 0, candidateUntil: 0 });
		}

		_pushIdleDeadline() {
			this.until = this.now() + this.idleMs;
		}

		waiting() {
			if (!this.running || !this.enabled) return false;
			const closesAt = Math.max(this.until, this.candidateUntil);
			return this.now() >= closesAt;
		}

		// Có chuyện xảy ra trong cuộc gọi (Naota đang đọc, người dùng bấm gì đó): rào còn mở thì
		// giữ mở thêm. Rào đã đóng thì không tự mở lại được bằng đường này.
		keepActive() {
			const open = this.running && !this.waiting();
			if (open) this._pushIdleDeadline();
		}

		// Chữ tạm của một câu đang nói. Trả về true nếu chữ đó được hiện ra như lời nói với Naota.
		preview(text) {
			if (!clean(text)) {
				this.candidateUntil = 0;
				return false;
			}
			if (this.running !== true) return false;
			// Rào đóng: chữ tạm phải gọi tên. Chữ chốt về sau vẫn bị accept xét tên lại lần nữa.
			if (this.waiting()) return callsName(text);
			// Hạn của câu chỉ ghim MỘT lần, lúc câu bắt đầu, để chữ tạm kẹt không giữ rào mở mãi.
			if (this.candidateUntil === 0) this.candidateUntil = this.now() + this.candidateMs;
			return true;
		}

		// Câu này nghe GẦN giống gọi tên, đáng để tai nghe chính chép lại rồi xét tiếp.
		wakeCandidate(text) {
			return this.running && wake.near.test(clean(text));
		}

		// Câu này đủ thật để nối lại cuộc gọi Live đã ngắt vì im lâu: có gọi tên, hoặc đủ số chữ.
		wakes(text) {
			const said = clean(text);
			return wake.exact.test(said) || wordsIn(said) >= RESUME_WORDS;
		}

		// Câu đã chốt. Trả về true nếu câu được tính là nói với Naota; khi đó rào được gia hạn.
		accept(text) {
			const heard = this.running && clean(text) !== '';
			const ok = heard && (!this.waiting() || callsName(text));
			this.candidateUntil = 0;
			if (ok) this._pushIdleDeadline();
			return ok;
		}
	}

	// ---- Dự phòng khi trình duyệt không có (hoặc chặn) bộ nhận giọng ---------------------------
	// Đo độ to của mic: to hơn tiếng nền một mức đủ lâu thì coi như có người nói. Tiếng nền chỉ được
	// học trong lúc yên và bị chặn trần. Học từ những mẫu đầu tiên (lúc người ta đang nói dở) thì
	// bộ đo tự làm mình điếc, đúng lỗi bộ bắt ngắt lời từng mắc.
	class SpeechLevel {
		constructor(options) {
			const given = options || {};
			this.now = given.now ?? Date.now;
			this.minRms = given.minRms ?? 0.02; // dưới mức này luôn là yên, dù phòng yên tới đâu
			this.ratio = given.ratio ?? 3; // to gấp mấy lần tiếng nền thì tính là nói
			this.holdMs = given.holdMs ?? 350; // tiếng to phải kéo dài chừng này
			this.floorCap = given.floorCap ?? 0.03; // trần của tiếng nền
			// Tiếng nền ban đầu của một phòng yên, và lúc tiếng to bắt đầu (0 = đang yên).
			Object.assign(this, { floor: 0.004, since: 0 });
		}

		// Một mẫu độ to (RMS 0..1). Trả về true khi tiếng to đã kéo dài đủ holdMs.
		feed(rms) {
			const at = this.now();
			const bar = Math.max(this.minRms, this.ratio * this.floor);
			if (rms > bar) {
				if (!this.since) this.since = at;
				return at - this.since >= this.holdMs;
			}
			// Yên: kéo tiếng nền dần về phía mẫu này (5% mỗi mẫu), không vượt trần.
			const drifted = 0.95 * this.floor + 0.05 * rms;
			Object.assign(this, { floor: Math.min(drifted, this.floorCap), since: 0 });
			return false;
		}
	}

	const exported = { Attention, SpeechLevel, IDLE_MS };
	const inNode = typeof module === 'object' && Boolean(module.exports);
	if (inNode) module.exports = exported;
	else root.NaotaVoiceAttention = exported;
})(typeof window === 'undefined' ? globalThis : window);
