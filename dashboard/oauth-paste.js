// oauth-paste.js: hoàn tất một lần đăng nhập mà nhà cung cấp chỉ trả về địa chỉ của chính máy này,
// mở khi cần.
//
// Máy chủ đăng nhập nào từ chối địa chỉ công khai của Naota (đăng nhập web của Webcake Landing) vẫn
// nhận địa chỉ loopback, nên /connect/oauth/start trả `paste: true` và nhà cung cấp đưa trình duyệt
// về http://127.0.0.1/... Ở máy khác máy chạy Naota thì trang đó không mở được, mà địa chỉ của nó là
// đường về duy nhất: chủ dán nó vào đây và POST /connect/oauth/paste hoàn tất việc đăng nhập.
// `openOauthPaste` trong console.js chỉ nạp file này (nhóm nạp chậm "oauthpaste") vào lúc đó, nên code
// lúc khởi động không phải mang một hộp thoại hầu như không ai mở.
//
//   window.NaotaOauthPaste.open(done)   done(): gọi khi kết nối đã lưu, để vẽ lại trang Kết nối.
(() => {
	const HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const CLOSE_AFTER_MS = 1200;
	const esc = (raw) => String(raw == null ? '' : raw).replace(/[&<>"']/g, (c) => HTML_ENTITIES[c]);
	const label = (key) => (window.t ? window.t(key) : key);
	const icon = (name, opts) => (typeof window.ic === 'function' ? window.ic(name, opts) : '');

	// Lỗi mạng cũng trả về cùng dạng với lỗi của máy chủ, để nơi gọi chỉ phải xét một kiểu.
	const postJson = (url, payload) =>
		fetch(url, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(payload || {}),
		})
			.then((reply) => reply.json())
			.catch((error) => ({ ok: false, error: String(error) }));

	function sheetMarkup(modal) {
		const why = window.NaotaInfo
			? window.NaotaInfo.pair(esc(label('cs.cn_paste_why')), label('info.more'))
			: '';
		return [
			modal.head(esc(label('cs.cn_paste_head'))),
			`<div class="noi-phieu"><div class="mdon-ghi">${esc(label('cs.cn_paste_note'))}${why}</div>`,
			`<label class="mcpk-lb">${esc(label('cs.cn_paste_lbl'))}`,
			`<input class="nhap-o" id="opUrl" autocomplete="off" spellcheck="false" placeholder="${esc(label('cs.cn_paste_ph'))}"></label>`,
			`<button class="mdon-nut primary" id="opGo">${esc(label('cs.cn_paste_go'))}</button></div>`,
			`<div class="mdon-chan"><span class="mdon-ghi" id="opErr"></span>`,
			`<button class="mdon-nut" data-act="close">${esc(label('common.close'))}</button></div>`,
		].join('');
	}

	function open(done) {
		const modal = window.NaotaConnModal;
		if (!modal) return;
		const sheet = modal.open(sheetMarkup(modal));
		const [submit, note, input] = ['#opGo', '#opErr', '#opUrl'].map((sel) =>
			sheet.querySelector(sel),
		);

		// Mỗi nhánh trả về việc cần làm với dòng trạng thái sau khi máy chủ đáp.
		const settle = (result) => {
			if (result && result.retry_url) {
				// Nhà cung cấp gạt một quyền, Naota xin lại mà bỏ quyền đó ra: thành một lần đăng nhập
				// mới, vẫn dán như lần trước.
				window.open(result.retry_url, '_blank');
				input.value = '';
				note.textContent = label('cs.cn_paste_again');
			} else if (!result || !result.ok) {
				const message = (result && result.error) || label('app.err_cap');
				note.innerHTML = window.Icons ? window.Icons.warn(message) : esc(message);
			} else {
				note.innerHTML = `${icon('check', { cls: 'hinh-on' })} ${esc(label('cs.cn_paste_done'))}`;
				setTimeout(() => {
					modal.close();
					if (done) done();
				}, CLOSE_AFTER_MS);
			}
		};

		submit.onclick = async () => {
			const url = input.value.trim();
			if (!url) return void (note.textContent = label('cs.cn_paste_empty'));
			submit.disabled = true;
			note.textContent = label('settings.checking');
			const result = await postJson('/connect/oauth/paste', { url });
			submit.disabled = false;
			settle(result);
		};
	}

	window.NaotaOauthPaste = { open };
})();
