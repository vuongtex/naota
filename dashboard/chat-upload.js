// chat-upload.js: một lần POST /upload có tiến độ và phát hiện đứng hình, dùng chung cho chat chính
// và chat Team.
//
// Tách khỏi app.js (guiUpload) để chat Team hết chờ mãi một lần tải đã chết. Người dùng báo: "thi
// thoảng gửi ảnh hoặc file lên nó cứ bị quay mãi". fetch trơn không có tiến độ, và khi kết nối chết
// giữa chừng (Wi-Fi chuyển mạng, proxy giữ một socket đã chết) nó quay tới khi trình duyệt bỏ cuộc vài
// phút sau. Ở đây:
//   - tiến độ số byte ĐÃ GỬI (fetch không báo được nên dùng XHR), cộng một lúc riêng "máy chủ đang
//     lưu" khi đã gửi đủ 100%, để người dùng thấy chậm là do mạng hay do máy chủ;
//   - canh ĐỨNG HÌNH thay cho trần cứng: file lớn trên đường truyền chậm vẫn chạy tiếp khi byte còn
//     đi; không byte nào trong STALL_MS thì cắt ("stall"), máy chủ im SERVER_WAIT_MS sau byte cuối thì
//     cắt ("server").
// Nơi gọi tự quyết thử lại (RETRIES là số lần của chat chính: stall và net thì thử lại, server và
// client thì không).
//
// send(fd, onProgress, opt) trả về { status, text } hoặc từ chối bằng một Error có `kind`: "stall",
// "server", "net" hay "client" (trình duyệt ném lỗi lúc dựng request; `detail` giữ thông điệp).
// onProgress(loaded, total) ở mỗi sự kiện tiến độ và onProgress(-1, -1) một lần khi đã gửi hết.
// opt.XHR / opt.clock / opt.stallMs / opt.waitMs / opt.url dành cho test.
(() => {
	'use strict';

	const STALL_MS = 30000; // không byte nào đi trong chừng này: kết nối đã chết
	const SERVER_WAIT_MS = 90000; // đã gửi hết mà máy chủ im chừng này: bỏ cuộc
	const RETRIES = 2; // số lần tự thử lại sau đứng hình hay rớt mạng (ngoài lần đầu)
	const WATCH_EVERY_MS = 2000;

	// Bọc trong hàm là cố ý: gọi một `setInterval` trần cất trong object làm trình duyệt coi object đó
	// là `this` và ném "Illegal invocation" trước khi gửi được gì.
	const realClock = () => ({
		now: () => Date.now(),
		setInterval: (fn, ms) => setInterval(fn, ms),
		clearInterval: (id) => clearInterval(id),
	});

	function uploadError(kind) {
		const error = new Error(kind);
		error.kind = kind;
		return error;
	}

	function send(fd, onProgress, opt) {
		const options = opt || {};
		const Request = options.XHR || XMLHttpRequest;
		const clock = options.clock || realClock();
		const stallMs = options.stallMs || STALL_MS;
		const waitMs = options.waitMs || SERVER_WAIT_MS;
		return new Promise((resolve, reject) => {
			const xhr = new Request();
			let lastActivity = clock.now();
			let allSent = false;
			let settled = false;
			let cutReason = null;
			const cut = (kind) => {
				if (settled) return;
				cutReason = kind;
				try {
					xhr.abort();
				} catch (_ignored) {
					// abort lỗi thì thôi, lần kiểm sau sẽ cắt lại
				}
			};
			const watcher = clock.setInterval(() => {
				const quiet = clock.now() - lastActivity;
				if (!allSent && quiet > stallMs) cut('stall');
				else if (allSent && quiet > waitMs) cut('server');
			}, WATCH_EVERY_MS);
			const settle = (callback, value) => {
				if (settled) return;
				settled = true;
				clock.clearInterval(watcher);
				callback(value);
			};
			xhr.upload.onprogress = (event) => {
				lastActivity = clock.now();
				if (onProgress && event.lengthComputable) onProgress(event.loaded, event.total);
			};
			xhr.upload.onload = () => {
				allSent = true;
				lastActivity = clock.now();
				if (onProgress) onProgress(-1, -1);
			};
			xhr.onload = () => settle(resolve, { status: xhr.status, text: xhr.responseText });
			xhr.onerror = () => settle(reject, uploadError('net'));
			xhr.onabort = () => settle(reject, uploadError(cutReason || 'net'));
			try {
				xhr.open('POST', options.url || '/upload');
				xhr.send(fd);
			} catch (thrown) {
				const error = uploadError('client');
				error.detail = (thrown && thrown.message) || String(thrown);
				settle(reject, error);
			}
		});
	}

	/* ---- bản nhẹ của ảnh trước khi gửi ----
	 *
	 * lighten(file) trả về ảnh cạnh dài tối đa MAX_SIDE, hoặc chính file đó khi không cần hay không làm
	 * được (không phải ảnh, GIF, SVG, ảnh động, ảnh đã nhẹ, trình duyệt không mở nổi). Không bao giờ từ chối.
	 *
	 * Kết quả là JPEG hoặc PNG chứ không phải WebP: chính file này còn được gửi tiếp sang Zalo, Instagram,
	 * Facebook, và không phải nơi nào cũng nhận WebP. Ảnh PNG (thường là ảnh chụp màn hình) thử cả hai rồi
	 * lấy bản nhẹ hơn; ảnh có chỗ trong suốt chỉ làm PNG.
	 */
	const MAX_SIDE = 1920;
	const LONG_SHAPE = 2.4; // ảnh chụp cuộn rất dài: giữ nguyên cỡ, thu theo cạnh dài thì hết đọc được chữ
	const LIGHT_ENOUGH = 300 * 1024;
	const JPEG_QUALITY = 0.92;
	const LIGHTEN_WAIT_MS = 15000;

	function targetSize(width, height) {
		const long = Math.max(width, height);
		const short = Math.min(width, height);
		if (long <= MAX_SIDE || long / short > LONG_SHAPE) return { width, height };
		const scale = MAX_SIDE / long;
		return { width: Math.round(width * scale), height: Math.round(height * scale) };
	}

	// Ảnh động (WebP có khối ANIM, PNG có khối acTL trước dữ liệu ảnh) vẽ ra canvas chỉ còn khung đầu.
	async function isAnimated(file) {
		const bytes = new Uint8Array(await file.slice(0, 65536).arrayBuffer());
		const text = Array.from(bytes, (byte) => String.fromCharCode(byte)).join('');
		return file.type === 'image/webp' ? text.slice(0, 64).includes('ANIM') : text.includes('acTL');
	}

	const toBlob = (canvas, type) => new Promise((done) => canvas.toBlob(done, type, JPEG_QUALITY));

	function drawn(picture, size, white) {
		const canvas = document.createElement('canvas');
		canvas.width = size.width;
		canvas.height = size.height;
		const ctx = canvas.getContext('2d');
		if (white) {
			ctx.fillStyle = '#ffffff';
			ctx.fillRect(0, 0, size.width, size.height);
		}
		ctx.imageSmoothingQuality = 'high';
		ctx.drawImage(picture, 0, 0, size.width, size.height);
		return canvas;
	}

	function seeThrough(canvas) {
		const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
		for (let i = 3; i < data.length; i += 4) if (data[i] < 250) return true;
		return false;
	}

	async function lightCopy(file) {
		if (file.type !== 'image/jpeg' && (await isAnimated(file))) return file;
		const picture = await createImageBitmap(file);
		try {
			const size = targetSize(picture.width, picture.height);
			const shrinks = size.width < picture.width;
			if (!shrinks && file.size <= LIGHT_ENOUGH) return file;
			const blobs = [];
			let clear = false;
			if (file.type !== 'image/jpeg') {
				const canvas = drawn(picture, size, false);
				clear = seeThrough(canvas);
				blobs.push(await toBlob(canvas, 'image/png'));
			}
			if (!clear) blobs.push(await toBlob(drawn(picture, size, true), 'image/jpeg'));
			const best = blobs.filter(Boolean).sort((a, b) => a.size - b.size)[0];
			if (!best || best.size > file.size * 0.9) return file;
			const suffix = best.type === 'image/png' ? '.png' : '.jpg';
			const name = String(file.name || 'paste').replace(/\.[^.]*$/, '') + suffix;
			return new File([best], name, { type: best.type, lastModified: file.lastModified });
		} finally {
			picture.close();
		}
	}

	async function lighten(file) {
		if (!file || !/^image\/(jpeg|png|webp|bmp)$/.test(file.type || '')) return file;
		let timer;
		const late = new Promise((done) => {
			timer = setTimeout(() => done(file), LIGHTEN_WAIT_MS);
		});
		try {
			return await Promise.race([lightCopy(file), late]);
		} catch (_ignored) {
			return file; // ảnh hỏng, hết bộ nhớ: gửi file gốc như trước
		} finally {
			clearTimeout(timer);
		}
	}

	const API = { send, lighten, targetSize, STALL_MS, SERVER_WAIT_MS, RETRIES };
	if (typeof window !== 'undefined') window.NaotaUpload = API;
	if (typeof module !== 'undefined' && module.exports) module.exports = API;
})();
