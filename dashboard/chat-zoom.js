// chat-zoom.js: nút "phóng to" khung chat.
//
// Ngày trước: nút dựng một lớp nổi đè lên cockpit, MƯỢN đúng các node #chatArea/#attachBar/#modelBar/
// #hudVoice của HUD rồi trả lại khi bấm Esc. Lớp đó sống song song với trang "Trò chuyện" (renderChat
// trong console.js), trang vốn mượn ĐÚNG bốn node ấy và có sẵn cột lịch sử. Hai chỗ tranh nhau một bộ
// node nên phải rải các đoạn "đang mở thì thu lại" khắp navigateTo/openFilesAt/renderChat, còn người
// dùng thì có hai khung chat trông na ná mà cư xử khác nhau (một cái Esc là thoát, một cái là trang
// thật).
//
// Bây giờ: bỏ hẳn lớp nổi. Phóng to nghĩa là CHUYỂN sang trang Trò chuyện; ở đó có nút thu nhỏ để về
// màn Naota. Một khung chat, một lối vào, hết tranh node.
//
// Vẫn giữ tên window.NaotaChatStage vì console.js và sessions-ui.js còn gọi: isOpen() giờ luôn trả
// false nên các đoạn "thu lại" ở nơi khác tự thành vô hại, khỏi phải sửa lan ra.
(() => {
	'use strict';

	const SIDE_DRAWER_BELOW_PX = 860;
	const SIDE_DELAY_MS = 60;

	// Alpine chưa nạp xong hoặc chưa có store thì coi như chưa có thanh điều hướng.
	const nav = () => {
		let store = null;
		try {
			store = (window.Alpine && window.Alpine.store && window.Alpine.store('nav')) || null;
		} catch (_early) {
			store = null;
		}
		return store;
	};

	// true khi sau lệnh gọi người dùng đang đứng ở trang `id`, kể cả khi vốn đã ở đó sẵn.
	const goTo = (id) => {
		const store = nav();
		if (!store) return false;
		let arrived = true;
		try {
			if (store.active === id) return arrived;
			store.go(id);
		} catch (_refused) {
			arrived = false;
		}
		return arrived;
	};

	const expand = () => goTo('chat');
	const goHome = () => goTo('home');
	const chatIsActive = () => (nav() || {}).active === 'chat';

	const openDrawerIfNarrow = () => {
		const page = document.getElementById('chatPage');
		if (page && window.innerWidth < SIDE_DRAWER_BELOW_PX) page.classList.add('side-open');
	};

	const bindZoomButton = () => {
		const zoom = document.getElementById('troPhongNut');
		if (zoom) zoom.addEventListener('click', () => expand());
	};

	if (document.readyState !== 'loading') bindZoomButton();
	else document.addEventListener('DOMContentLoaded', bindZoomButton);

	window.NaotaChatStage = {
		expand,
		goHome,
		toggle: () => (chatIsActive() ? goHome() : expand()),
		// Hết lớp nổi nên chẳng còn gì để thu lại, xem isOpen().
		collapse: () => {},
		// Lúc nào cũng false vì không lớp nổi nào mượn node của HUD nữa. Nhờ thế mấy chỗ gọi
		// "isOpen() thì collapse()" thành không làm gì, chứ không đá người dùng về trang chủ.
		isOpen: () => false,
		// Nút "Lịch sử" ở trên đầu: sang trang Trò chuyện, ở đó cột lịch sử nằm cố định bên trái. Màn
		// hẹp thì kéo ngăn lịch sử ra.
		showSide: () => {
			const moved = expand();
			setTimeout(openDrawerIfNarrow, SIDE_DELAY_MS);
			return moved;
		},
	};
})();
