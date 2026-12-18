(function () {
	'use strict';

	const LOC = () => (window.NaotaI18n && NaotaI18n.locale()) || 'vi-VN';
	const _taiLaiKhiSan = () =>
		window.NaotaReloadWhenReady ? window.NaotaReloadWhenReady() : location.reload();
	const APP_VERSION = '1.0.0'; // fallback hiển thị tức thời; nguồn thật là /version (file VERSION)

	const VIEW_ICON = {
		home: 'hexagon',
		chat: 'message-circle',
		settings: 'settings',
		workspace: 'bot',
		// Nhóm chat team: nhiều trợ lý cùng một khung chat, cạnh trang Cộng sự.
		teams: 'users',
		chatbots: 'headset',
		conversations: 'messages-square',
		skills: 'puzzle',
		files: 'folder-tree',
		selfimprove: 'repeat',
		// webhooks are their own page under Work (they were a section of the scheduled-jobs page).
		webhooks: 'webhook',
		learn: 'brain',
		kanban: 'square-kanban',
		// the Tasks page (tasks.js) replaces Kanban and Scheduled under Work.
		tasks: 'list-checks',
		// the Office page (office.js): each department's digital staff and what is broken.
		office: 'gauge',
		terminal: 'terminal',
		// The Browser page (browser-panel.js): a real Chromium on the Naota machine, shown here.
		browser: 'globe',
		coding: 'code-xml',
		models: 'cpu',
		channels: 'send',
		mcp: 'plug',
		plugins: 'toolbox',
		packs: 'package',
		// Cập nhật: tên lửa = "bản mới cất cánh", khác hẳn icon nhật ký cũ.
		logs: 'rocket',
		account: 'circle-user',
		usage: 'chart-column',
		// Trang Avatar (trước gọi là Linh vật, anh Vương đổi tên 02/11/2026): icon chân dung
		// trong khung bo góc, đúng nghĩa "ảnh đại diện". Khuôn mặt cam "naota-pet" vẫn nằm trong
		// RIENG của dashboard/icons.js cho chỗ nào cần chính con pet.
		pet: 'user-square-rounded',
		share: 'share-2',
		// login vault, the owner's stored sign-ins (login-vault.js). Renamed Cookies, cookie icon.
		logins: 'cookie',
	};
	const ICON = Object.fromEntries(
		Object.entries(VIEW_ICON).map(([key, label]) => [key, ic(label)]),
	);

	const GICON = {
		bo_nao: ic('brain'),
		nang_luc: ic('lightbulb'),
		viec: ic('clipboard-check'),
		ket_noi: ic('link'),
		he_thong: ic('sliders-horizontal'),
		nang_cao: ic('wrench'),
	};
	const COLLAPSE_ICON = ic('panel-left');

	const WARN_ICON = ic('triangle-alert', { cls: 'ic-warn' });
	const UPD_WAIT_MS = 10 * 60 * 1000;
	const UPD_LONG_MS = 45 * 1000; // quá mốc này thì nói rõ là vẫn đang kéo, chưa phải lỗi
	const OK_ICON = ic('circle-check', { cls: 'ic-ok' });
	const CHECK_ICON = ic('check', { cls: 'ic-ok' });
	const SAVE_ICON = ic('save');
	const X_ICON = ic('x');

	const RAIL_ITEMS = [
		'home',
		'chat',
		'settings',
		'workspace',
		'teams',
		'skills',
		'chatbots',
		'conversations',
		'files',
		'terminal',
		'coding',
		'browser',
		'tasks',
		'webhooks',
		'learn',
		'office',
		'models',
		'channels',
		'mcp',
		'plugins',
		'packs',
		'logs',
		'account',
		'usage',
		'logins',
		'pet',
		'share',
	].map((key) => ({
		id: key,
		icon: ICON[key],
		get label() {
			return t(`page.${key}.label`);
		},
		// The sidebar may carry its own shorter name (rail.lbl.<id>); page titles keep page.<id>.label.
		get railLabel() {
			const kk = `rail.lbl.${key}`,
				value = t(kk);
			return value === kk ? this.label : value;
		},
	}));

	// ---- Nhóm theo chức năng, cho lệnh bằng lời (open_group). Thanh bên vẽ theo RAIL_SECTIONS. ----
	// RAIL_ITEMS vẫn là nguồn icon/label + tra cứu cho go().
	const RAIL_GROUPS = [
		// `id` là tên máy đọc của nhóm, dùng cho lệnh bằng lời (`naota_ui` action open_group).
		// Nhãn đổi theo ngôn ngữ nên KHÔNG dùng nhãn làm khoá tra cứu được.
		// Nhóm "Trợ lý" đã BỎ: nó chỉ chứa Đồ thị + Trò chuyện, mà cả hai đều là cách
		// NHÌN vào chính bộ não (đồ thị là khoang não, trò chuyện là nói với bộ não đó), nên
		// đứng thành một tầng riêng ngang hàng với Bộ não là thừa một bậc. Hai mục dồn xuống
		// "Bộ não" và đứng đầu nhóm, vì đó là hai trang được mở nhiều nhất.
		{
			id: 'bo_nao',
			get label() {
				return t('nav.group.bo_nao');
			},
			icon: GICON.bo_nao,
			ids: ['home', 'chat', 'files', 'learn'],
		},
		{
			id: 'nang_luc',
			get label() {
				return t('nav.group.nang_luc');
			},
			icon: GICON.nang_luc,
			ids: ['workspace', 'teams', 'conversations', 'skills', 'browser'],
		},
		{
			id: 'viec',
			get label() {
				return t('nav.group.viec');
			},
			icon: GICON.viec,
			ids: ['tasks', 'office'],
		},
		{
			id: 'ket_noi',
			get label() {
				return t('nav.group.ket_noi');
			},
			icon: GICON.ket_noi,
			ids: ['mcp', 'packs', 'channels'],
		},
		// The pages a beginner rarely opens: they sit in the account menu (RAIL_MENU_ADV below).
		{
			id: 'nang_cao',
			get label() {
				return t('nav.group.nang_cao');
			},
			icon: GICON.nang_cao,
			ids: ['terminal', 'plugins', 'webhooks', 'logins', 'share'],
		},
		{
			id: 'he_thong',
			get label() {
				return t('nav.group.he_thong');
			},
			icon: GICON.he_thong,
			ids: ['models', 'settings', 'account', 'logs'],
		},
	];
	const RAIL_BY_ID = Object.fromEntries(RAIL_ITEMS.map((idx) => [idx.id, idx]));

	// Trang CÓ THẬT nhưng KHÔNG hiện trên thanh bên. Bỏ hẳn khỏi `RAIL_ITEMS` thì không dùng
	// được, vì đó mới là nguồn icon và nhãn; nên chỗ ẩn nằm ở đây.
	// Rỗng. Trước đây Naota Store bị ẩn với lý do "nó không phải một chức năng ngang
	// hàng với Trợ lý hay Kỹ năng, đường vào đúng là cái tab trên chính trang bạn đang đứng".
	// Lập luận đó đúng khi kho chỉ có vài gói và ai cũng tới nó từ một trang năng lực. Nó sai
	// ngay khi kho thành chỗ chứa PHẦN LỚN kết nối của Naota (16 khuôn đã dọn ra kho):
	// một người mới cài, chưa đấu gì, không có trang nào để mà bấm tab - họ cần thấy lối vào
	// ngay trên thanh bên. Nên đưa ra, và đặt cạnh Kết nối.
	// "chatbots": trang Chatbot gộp vào trang Hội thoại làm tab thứ ba. Id còn đó để
	// lệnh nói / bookmark cũ đi tới đúng tab, nhưng không còn là một mục trên thanh bên.
	// Các id cũ vẫn dùng được qua lệnh UI và lối tắt, nhưng mở tab trong Cài đặt.
	// "coding": coding happens in any chat with a folder attached, so the Coding page left
	// the rail with the Code group; its id still opens it.
	// "logs" (Cập nhật) ra lại thanh bên dưới Tài khoản: người dùng phải
	// THẤY có bản mới thì mới cập nhật đều, nên nó không còn là một tab chìm trong Cài đặt.
	const RAIL_AN = new Set(['chatbots', 'usage', 'pet', 'coding']);

	// What the rail DRAWS, top to bottom: one flat column, nothing to unfold (owner 03/11/2026: as
	// plain as Claude), with a small quiet name over each section after the first so a newcomer sees
	// what belongs together. RAIL_GROUPS above still names the groups for voice commands
	// (open_group). Pages in RAIL_MENU sit in the account menu at the foot of the rail instead, the
	// advanced ones under their own small label there.
	// The brain map leads the column (owner 03/11/2026: the brain is what matters, top left).
	const RAIL_SECTIONS = [
		{ ids: ['home', 'chat', 'tasks', 'office'] },
		{
			lbl: 'nav.group.nang_luc',
			ids: ['workspace', 'teams', 'conversations', 'skills', 'browser'],
		},
		{ lbl: 'nav.sec.kien_thuc', ids: ['learn', 'files'] },
		{ lbl: 'nav.group.ket_noi', ids: ['mcp', 'channels', 'packs'] },
		// Account sits under Settings again, as in 1.2.1; the foot box is only "Advanced" now.
		{ lbl: 'nav.group.he_thong', ids: ['models', 'settings', 'account'] },
	];
	const RAIL_MENU = [];
	const RAIL_MENU_ADV = ['terminal', 'plugins', 'webhooks', 'logins', 'share'];
	// Reached from the Update button by the version at the foot, so it sits in no list (owner 03/11/2026:
	// one place per item).
	const RAIL_FOOT = ['logs'];
	const _railPick = (keys, visited) =>
		keys
			.map((key) => {
				if (visited) visited.add(key);
				return RAIL_AN.has(key) ? null : RAIL_BY_ID[key];
			})
			.filter(Boolean);
	// Trả về [{label, items:[...]}], bỏ id không tồn tại. Mục nào chưa xếp chỗ → dồn vào khúc cuối.
	function railGroups() {
		const visited = new Set([...RAIL_MENU, ...RAIL_MENU_ADV, ...RAIL_FOOT]);
		const clusters = RAIL_SECTIONS.map((str) => ({
			get label() {
				return str.lbl ? t(str.lbl) : '';
			},
			items: _railPick(str.ids, visited),
		})).filter((grp) => grp.items.length);
		const remaining = RAIL_ITEMS.filter((idx) => !visited.has(idx.id) && !RAIL_AN.has(idx.id));
		if (remaining.length) clusters[clusters.length - 1].items.push(...remaining);
		return clusters;
	}
	function railMenu() {
		return { main: _railPick(RAIL_MENU), adv: _railPick(RAIL_MENU_ADV) };
	}

	const VIEW_META = Object.fromEntries(
		[
			'home',
			'chat',
			'settings',
			'workspace',
			'teams',
			'skills',
			'files',
			'terminal',
			'coding',
			'browser',
			'tasks',
			'webhooks',
			'chatbots',
			'conversations',
			'learn',
			'office',
			'models',
			'channels',
			'mcp',
			'plugins',
			'packs',
			'logs',
			'account',
			'usage',
			'pet',
			'share',
			'logins',
		].map((key) => [
			key,
			{
				icon: VIEW_ICON[key],
				get label() {
					const rieng = t(`page.${key}.title`);
					return rieng === `page.${key}.title` ? t(`page.${key}.label`) : rieng;
				},
				get sub() {
					const value = t(`page.${key}.sub`);
					return value === `page.${key}.sub` ? '' : value;
				},
			},
		]),
	);

	// Trang tách từ Studio cũ - render container rồi gọi loader trong studio.js (window.NaotaStudio).
	const STUDIO_PAGES = ['skills'];

	let _settings = null;
	let _renderGen = 0; // token chống race: mỗi lần đổi trang tăng 1; render async cũ tự bỏ
	let _fmPending = null; // { dir, file } - vị trí mở sẵn cho trang Tệp tin (khi bấm link file/thư mục trong chat)
	let _fmSauKhiDong = null; // việc trang Tệp tin cần làm khi đóng trình sửa (nạp lại danh sách)
	let graphEnabled = true;
	const isNarrow = () => window.matchMedia('(max-width: 860px)').matches;
	// Màn hẹp KHÔNG còn tự tắt đồ thị. Lệnh tắt đó có từ trước khi đồ thị biết tự thôi vẽ lúc đứng yên
	// (autoPauseRedraw). Nó còn chạy ngay sau khi đồ thị dựng xong, tức là dừng TRƯỚC khung vẽ đầu
	// tiên, nên trên điện thoại khoang não trống trơn, chỉ còn tên các cụm . Giờ đồ thị đứng
	const liteMode = () => !graphEnabled;

	const SECRET_ATTRS =
		'type="text" data-secret autocomplete="off" autocapitalize="off" spellcheck="false"';
	const esc = (str) =>
		(str || '')
			.toString()
			.replace(/&/g, '&amp;')
			.replace(/</g, '&lt;')
			.replace(/>/g, '&gt;')
			.replace(/"/g, '&quot;')
			.replace(/'/g, '&#39;');
	const _updCause = (stat) =>
		stat && stat.cause
			? ' ' + esc(window.t('cs.upd_rb_cause')) + ' <code>' + esc(stat.cause) + '</code>.'
			: '';
	const _infoLabel = () => (typeof window.t === 'function' ? window.t('info.more') : 'i');
	function infoBtn() {
		const JSONX = typeof window !== 'undefined' && window.NaotaInfo;
		return JSONX ? JSONX.btn(_infoLabel()) : '';
	}
	function infoBody(markup) {
		const JSONX = typeof window !== 'undefined' && window.NaotaInfo;
		return JSONX ? JSONX.body(markup) : '<div class="info-body">' + markup + '</div>';
	}
	function infoPair(markup) {
		const JSONX = typeof window !== 'undefined' && window.NaotaInfo;
		return JSONX ? JSONX.pair(markup, _infoLabel()) : '<div class="info-body">' + markup + '</div>';
	}
	const safeHref = (user) => {
		const str = (user || '').toString().trim();
		if (/^https?:\/\//i.test(str)) return str;
		if (/^\/(?!\/)/.test(str)) return str;
		return '#';
	};
	const _shield = (enabled) =>
		enabled
			? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V5l8-3z"/><path d="M9 12l2 2 4-4"/></svg>'
			: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V5l8-3z"/></svg>';
	const body = () => document.getElementById('cviewBody');

	function pager(box, list, perPage, renderPage, emptyMarkup, opts) {
		if (!box) return;
		const all = list || [];
		if (!all.length) {
			box.innerHTML =
				emptyMarkup ||
				`<div class="dim" style="color:var(--text3)">${window.t('common.none')}</div>`;
			return;
		}
		const pages = Math.max(1, Math.ceil(all.length / perPage));
		let page = (opts && opts.page) || 0;
		const draw = () => {
			page = Math.min(Math.max(0, page), pages - 1);
			if (opts && typeof opts.onPage === 'function') opts.onPage(page);
			const navBar =
				pages > 1
					? `<div class="nt-pager">
          <button class="s-btn-ghost" data-pg="prev"${page === 0 ? ' disabled' : ''}>← ${window.t('cs.pager_prev')}</button>
          <span class="nt-pager-n">${window.t('cs.pager_info', { trang: page + 1, tong: pages, so: all.length })}</span>
          <button class="s-btn-ghost" data-pg="next"${page >= pages - 1 ? ' disabled' : ''}>${window.t('cs.pager_next')} →</button>
        </div>`
					: '';
			const inner = renderPage(all.slice(page * perPage, page * perPage + perPage));
			if (inner && inner.nodeType) {
				box.innerHTML = '';
				box.appendChild(inner);
				if (navBar) box.insertAdjacentHTML('beforeend', navBar);
			} else {
				box.innerHTML = (inner || '') + navBar;
			}
			const entry = box.querySelector('[data-pg="prev"]'),
				count = box.querySelector('[data-pg="next"]');
			if (entry)
				entry.onclick = () => {
					page--;
					draw();
				};
			if (count)
				count.onclick = () => {
					page++;
					draw();
				};
		};
		draw();
	}
	window.NaotaPager = pager;

	function recomputeGraph() {
		const current = window.Alpine ? Alpine.store('nav').active : 'home';
		if (current === 'home') {
			try {
				if (window.NaotaCockpit) window.NaotaCockpit.veManChinh();
			} catch {}
		}
		const grp = window.__naotaGraph;
		if (!grp) return;
		const studioShow = !!document.getElementById('studio')?.classList.contains('open');
		const shouldRun = !liteMode() && current === 'home' && !studioShow;
		if (shouldRun) grp.wake();
		else grp.pause();
	}
	window.NaotaRecomputeGraph = recomputeGraph;

	let _pageLeave = null;
	let _leaveGuard = null;
	function _leaveOk() {
		let message = '';
		try {
			message = _leaveGuard ? _leaveGuard() : '';
		} catch {
			message = '';
		}
		if (!message) return true;
		if (!confirm(message)) return false;
		_leaveGuard = null;
		return true;
	}
	if (typeof window !== 'undefined') {
		window.NaotaLeaveGuard = {
			set(func) {
				_leaveGuard = typeof func === 'function' ? func : null;
			},
			clear(func) {
				if (!func || _leaveGuard === func) _leaveGuard = null;
			},
			ok: _leaveOk,
		};
		window.addEventListener('beforeunload', (ev) => {
			let message = '';
			try {
				message = _leaveGuard ? _leaveGuard() : '';
			} catch {
				message = '';
			}
			if (message) {
				ev.preventDefault();
				ev.returnValue = message;
			}
		});
	}
	const TRANG_GOP = {
		runtime: 'usage',
		agents: 'workspace',
		workflows: 'workspace',
		kanban: 'tasks',
		selfimprove: 'tasks',
	};
	function deepLinkPage(frag) {
		const match = /^#p=([A-Za-z0-9_-]+)$/.exec(String(frag == null ? '' : frag));
		if (!match) return '';
		const id = match[1].toLowerCase();
		const has = (opt) => Object.prototype.hasOwnProperty.call(opt, id);
		return has(RAIL_BY_ID) || has(TRANG_GOP) ? id : '';
	}
	function deepLinkTask(frag) {
		const match = /^#task=([kmr]:[\w.-]{1,80})$/.exec(String(frag == null ? '' : frag));
		return match ? match[1] : '';
	}
	function deepLinkConv(frag) {
		const match = /^#ht=([1-9][0-9]{0,11})$/.exec(String(frag == null ? '' : frag));
		return match ? parseInt(match[1], 10) : 0;
	}
	async function openConvLink(key) {
		Alpine.store('nav').go('conversations');
		for (let idx = 0; idx < 150; idx++) {
			const CC = window.NaotaConversations;
			if (CC && typeof CC.mo === 'function') {
				CC.mo({ tab: 'inbox', conv: key });
				return true;
			}
			await new Promise((resp) => setTimeout(resp, 100));
		}
		return false;
	}
	async function openTaskLink(key) {
		Alpine.store('nav').go('tasks');
		for (let idx = 0; idx < 150; idx++) {
			const navEl2 = window.NaotaTasks;
			if (
				navEl2 &&
				typeof navEl2.ready === 'function' &&
				navEl2.ready() &&
				typeof navEl2.openItem === 'function'
			) {
				let visible = false;
				try {
					visible = await navEl2.openItem(key);
				} catch {}
				if (!visible) toast(t('nv.link_missing'), true);
				return visible;
			}
			await new Promise((resp) => setTimeout(resp, 100));
		}
		return false;
	}
	const TRANG_CUOI_KEY = 'naota_last_page';
	function khoiPhucTrang() {
		let key = 'home';
		try {
			const stored = localStorage.getItem(TRANG_CUOI_KEY);
			const settled = TRANG_GOP[stored] || stored;
			if (settled === 'chat' || settled === 'workspace') key = settled;
		} catch {}
		navigateTo(key);
	}
	function navigateTo(id) {
		// Trang Chatbot là TAB của trang Hội thoại: nhớ tab rồi đi tới trang đó.
		if (id === 'chatbots') {
			if (window.NaotaConversations && window.NaotaConversations.chonTab)
				window.NaotaConversations.chonTab('bot', true);
			else _tabHoiThoaiCho = 'bot';
			id = 'conversations';
		}
		if (id === 'selfimprove') {
			try {
				localStorage.setItem('naota.nv.view', 'rep');
			} catch {}
		}
		id = TRANG_GOP[id] || id;
		const store = Alpine.store('nav');
		// Tab "updates" cũ của Cài đặt giờ là trang Cập nhật riêng (id "logs") trên thanh bên.
		if (id === 'settings' && arguments[2] === 'updates') id = 'logs';
		const oldTab = { pet: 'pet', usage: 'usage' }[id];
		let tab = oldTab || (id === 'settings' ? arguments[2] || 'general' : null);
		if (tab && !['general', 'voice', 'pet', 'usage'].includes(tab)) tab = 'general';
		if (oldTab) id = 'settings';
		if (store.active === id && (!tab || store.settingsTab === tab)) return;
		if (window.NaotaLeaveGuard && !window.NaotaLeaveGuard.ok()) return;
		const swap = () => {
			const exit = _pageLeave;
			_pageLeave = null;
			if (exit) {
				try {
					exit();
				} catch {}
			} // dọn trang cũ trước khi thay nội dung
			store.active = id;
			if (tab) store.settingsTab = tab;
			if (id === 'chat' || id === 'workspace') {
				try {
					localStorage.setItem(TRANG_CUOI_KEY, id);
				} catch {}
			}
			if (id === 'home' || id === 'chat') refreshModelUi();
			// Nút điều khiển cockpit (cài đặt, giọng nói, làm mới) chỉ hiện ở trang Naota, không hiện navbar trang quản lý
			document.body.classList.toggle('in-console', id !== 'home');
			if (id !== 'settings') parkQuickSet(true);
			if (id !== 'home') renderPage(id);
			recomputeGraph();
		};
		swap();
	}

	// `#L66`, `#L66-L75`, `#L66-75`, `#L66C3-L70C1` at the end of a file link. Not a heading anchor.
	const LINE_SUFFIX_RE = /#L\d+(?:C\d+)?(?:-L?\d+(?:C\d+)?)?$/i;

	function openFilesAt(absPath) {
		const rawText = String(absPath == null ? '' : absPath);
		const tidy = rawText.replace(/^\.?\//, '').replace(/\/+$/, '');
		const idx = tidy.lastIndexOf('/');
		const root = idx >= 0 ? tidy.slice(idx + 1) : tidy;
		const container = idx >= 0 ? tidy.slice(0, idx) : '';
		const folder = /\/$/.test(rawText) || (root !== '' && root.indexOf('.') < 0); // gạch chéo cuối hoặc không có đuôi → thư mục
		_fmPending = folder ? { dir: tidy, file: '' } : { dir: container, file: root };
		const current = window.Alpine ? Alpine.store('nav').active : '';
		if (current === 'files')
			renderPage('files'); // đã ở trang Tệp tin → nạp lại để nhảy tới vị trí mới
		else navigateTo('files');
	}
	if (typeof window !== 'undefined') window.NaotaOpenFiles = openFilesAt;
	function _neCanDock() {
		let current = 'home';
		try {
			current = (window.Alpine && Alpine.store('nav').active) || 'home';
		} catch {}
		if (current === 'home') return true;
		const klass = document.body.classList;
		if (klass.contains('on-files')) return !!document.getElementById('fmEdit');
		return (
			(klass.contains('on-chat') || klass.contains('on-teams')) &&
			!!document.querySelector('[data-ne-host]')
		);
	}
	function openVaultPath(absPath) {
		absPath = _goFileUri(absPath);
		if (absPath != null) absPath = String(absPath).replace(LINE_SUFFIX_RE, '');
		const rawText = String(absPath == null ? '' : absPath);
		const tidy = rawText.replace(/^\.?\//, '').replace(/\/+$/, '');
		const root = tidy.split('/').pop();
		const laThuMuc = /\/$/.test(rawText) || !root || root.indexOf('.') < 0;
		const suffix = root.indexOf('.') >= 0 ? '.' + root.split('.').pop().toLowerCase() : '';
		if (!laThuMuc && VT_TEXT_EXTS.includes(suffix)) {
			if (!isNarrow() && _neCanDock() && typeof window.NaotaOpenNote === 'function') {
				window.NaotaOpenNote(tidy);
				return;
			}
			if (typeof window.NaotaEditFile === 'function') {
				window.NaotaEditFile(tidy);
				return;
			}
		}
		if (!laThuMuc && VT_IMG_EXTS.includes(suffix) && window.NaotaLightbox) {
			window.NaotaLightbox.open(_vtRaw(tidy), root);
			return;
		}
		openFilesAt(absPath);
	}
	if (typeof window !== 'undefined') window.NaotaOpenVaultPath = openVaultPath;
	function moCongSu(spec) {
		const match = /^(agent|workflow):([^:]+)(?::(.+))?$/.exec(
			String(spec == null ? '' : spec).trim(),
		);
		// Workspace.js is a lazy file, so "not loaded yet" is no longer "no such page": load, then open.
		if (!match || !(window.NaotaWorkspace || window.NaotaNapCham)) return false;
		_goiNhom('congviec', () => {
			if (!window.NaotaWorkspace) return;
			window.NaotaWorkspace.openCommand(match[1], match[2]).then((good) => {
				if (good && match[3] && window.NaotaSessions) window.NaotaSessions.open(match[3]);
			});
		});
		return true;
	}
	if (typeof window !== 'undefined') window.NaotaOpenCongSu = moCongSu;
	if (typeof window !== 'undefined') window.NaotaOpenConv = openConvLink;
	if (typeof window !== 'undefined') window.NaotaOpenTask = openTaskLink;
	function _goFileUri(entry) {
		const str = String(entry == null ? '' : entry);
		if (!/^file:/i.test(str)) return entry;
		if (typeof window.NaotaFileRef === 'function') {
			const resp = window.NaotaFileRef(str);
			if (resp && resp.path) return resp.path;
		}
		return str.replace(/^file:(?:\/\/[^/\\]*)?/i, '').replace(/^\/+/, '');
	}
	if (typeof window !== 'undefined')
		window.NaotaOpenNote = function (relInBrain) {
			relInBrain = _goFileUri(relInBrain);
			if (!relInBrain) return;
			if (isNarrow()) {
				toast(window.t('cs.note_mobile_off'));
				return;
			}
			const ceilingRel = _vtHome ? _vtHome + '/' + relInBrain : relInBrain; // ghép tiền tố trần như cây
			const label = relInBrain.split('/').pop();
			const suffix = label.includes('.') ? '.' + label.split('.').pop().toLowerCase() : '.md';
			openNote(ceilingRel, { name: label, ext: suffix, type: 'file' });
			try {
				_vtRevealInTree(ceilingRel);
			} catch {}
		};
	if (typeof window !== 'undefined')
		window.NaotaOpenNoteAt = function (topRel, label) {
			if (!topRel) return false;
			if (isNarrow()) return false;
			const editor = document.getElementById('noteEditor');
			if (!editor) return false;
			if (!editor.hidden && _neOpenRel && _neOpenRel === topRel) {
				if (document.body.classList.contains('on-chat')) _borrowNoteEditor();
				try {
					editor.scrollIntoView({ block: 'nearest' });
				} catch {}
				try {
					(document.getElementById('neWys') || document.getElementById('neText')).focus();
				} catch {}
				return true;
			}
			const fname = String(topRel).split('/').pop();
			const suffix = fname.includes('.') ? '.' + fname.split('.').pop().toLowerCase() : '.md';
			openNote(topRel, { name: label || fname, ext: suffix, type: 'file' });
			try {
				_vtRevealInTree(topRel);
			} catch {}
			return true;
		};
	if (typeof window !== 'undefined') window.NaotaRevealInTree = (pth) => _vtRevealInTree(pth);

	const NHOM_TRANG = {
		workspace: ['congviec'],
		teams: ['congviec', 'teams'],
		packs: ['packs'],
		plugins: ['packs'],
		mcp: ['packs'],
		conversations: ['hoithoai'],
		chatbots: ['hoithoai', 'congviec'],
		usage: ['usage'],
		webhooks: ['webhooks'],
		tasks: ['nhiemvu'],
		office: ['vanphong'],
		// studio.js and workspace.js load with "congviec", so every page in STUDIO_PAGES waits for it too.
		skills: ['congviec'],
		browser: ['browser'],
	};
	document.addEventListener(
		'pointerover',
		(ev) => {
			const btn =
				ev.target && ev.target.closest ? ev.target.closest('.rail-item[data-page]') : null;
			const group = btn && NHOM_TRANG[btn.dataset.page];
			if (group && window.NaotaNapCham && !window.NaotaNapCham.daXong(group))
				window.NaotaNapCham.cho(group);
		},
		{ passive: true },
	);
	let _tabHoiThoaiCho = '';
	const _goiNhom = (group, func) =>
		window.NaotaNapCham ? window.NaotaNapCham.goi(group, func) : Promise.resolve(func());

	const REDRAW_PAGES = new Set([
		'learn',
		'skills',
		'plugins',
		'mcp',
		'packs',
		'channels',
		'logins',
		'models',
		'settings',
		'usage',
		'share',
		'account',
		'webhooks',
	]);
	let _pageTouched = false,
		redrawTimer = 0;
	['click', 'keydown', 'input', 'change'].forEach((evt) =>
		document.addEventListener(
			evt,
			(ev) => {
				const view = document.getElementById('cview');
				if (view && ev.target && view.contains(ev.target)) _pageTouched = true;
			},
			true,
		),
	);
	window.addEventListener('naota:page-data', (ev) => {
		const key = ev && ev.detail && ev.detail.page;
		if (!key || !REDRAW_PAGES.has(key) || !window.Alpine || Alpine.store('nav').active !== key)
			return;
		clearTimeout(redrawTimer);
		redrawTimer = setTimeout(() => {
			const view = document.getElementById('cview'),
				hasFocus = document.activeElement;
			if (Alpine.store('nav').active !== key || _pageTouched) return;
			if (
				view &&
				hasFocus &&
				view.contains(hasFocus) &&
				/^(INPUT|TEXTAREA|SELECT)$/.test(hasFocus.tagName)
			)
				return;
			const upper = body() ? body().scrollTop : 0;
			const exit = _pageLeave;
			_pageLeave = null;
			if (exit) {
				try {
					exit();
				} catch {}
			}
			Promise.resolve(renderPage(key))
				.then(() => {
					const btn = body();
					if (btn && upper) btn.scrollTop = upper;
				})
				.catch(() => {});
		}, 120);
	});

	async function _fileOpError(href, form) {
		try {
			const resp = await fetch(href, { method: 'POST', body: form });
			const data = await resp.json().catch(() => ({}));
			return resp.ok && !data.error ? '' : data.error || window.t('app.err_net');
		} catch {
			return window.t('app.err_net');
		}
	}
	async function _askFileName(opt, submit) {
		const TEXT_EXT = window.NaotaTextEdit;
		if (TEXT_EXT && TEXT_EXT.open) {
			return TEXT_EXT.open({
				title: opt.title,
				value: opt.value || '',
				placeholder: opt.placeholder || '',
				saveLabel: opt.saveLabel,
				singleLine: true,
				max: 200,
				save: (label) => submit(label),
			});
		}
		const entered = (prompt(opt.title, opt.value || '') || '').trim();
		if (!entered || entered === (opt.value || '')) return false;
		const err = await submit(entered);
		if (err) {
			alert(err);
			return false;
		}
		return true;
	}
	function _newFileForm(pth) {
		const form = new FormData();
		form.append('brain', fbrain());
		form.append('path', pth);
		form.append('content', '');
		form.append('create', '1');
		return form;
	}

	async function renderPage(key) {
		let node = body();
		if (!node) return;
		// This visit's first read of each page key may come from the last visit's copy (fetch-gop.js).
		try {
			if (window.NaotaFetchGop && window.NaotaFetchGop.pageStart)
				window.NaotaFetchGop.pageStart(key);
		} catch {}
		_pageTouched = false;
		parkQuickSet();
		const latest = node.cloneNode(false);
		node.parentNode.replaceChild(latest, node);
		node = latest;
		node.removeAttribute('data-localdrop');
		const view = document.getElementById('cview');
		if (view)
			view.classList.toggle('cview-hoi-thoai', key === 'conversations' || key === 'chatbots');
		// the Tasks page carries its own title at the top of its left column, no page header.
		if (view) view.classList.toggle('cview-nv', key === 'tasks');
		// The Plugins page took the Tasks page's shape, its own title at the top of its left column.
		if (view) view.classList.toggle('cview-pl', key === 'plugins');
		if (view) view.classList.toggle('cview-tk', key === 'account' || key === 'webhooks');
		if (view) view.classList.toggle('cview-brw', key === 'browser');
		_renderGen++; // đổi trang → vô hiệu mọi render async đang dở (guard bổ sung cho renderer đã có)
		const neededGroup = NHOM_TRANG[key];
		if (neededGroup && window.NaotaNapCham) {
			const generation = _renderGen;
			node.innerHTML = `<div class="pg-loading pg-page">${esc(window.t('common.loading'))}</div>`;
			await window.NaotaNapCham.cho(neededGroup);
			if (generation !== _renderGen) return;
			node.innerHTML = '';
			if (key === 'conversations' && _tabHoiThoaiCho) {
				try {
					if (window.NaotaConversations && window.NaotaConversations.chonTab)
						window.NaotaConversations.chonTab(_tabHoiThoaiCho, true);
				} catch {}
			}
			_tabHoiThoaiCho = '';
		}
		if (key === 'chat') return renderChat(node);
		if (key === 'workspace') return renderWorkspace(node);
		if (STUDIO_PAGES.includes(key)) return renderStudioPage(node, key);
		if (key === 'settings') return renderSettingsPage(node);
		if (key === 'pet') return renderPetPage(node);
		if (key === 'share') return renderSharePage(node);
		if (key === 'models') return renderModels(node);
		if (key === 'mcp') return renderConnect(node);
		if (key === 'plugins') return renderPlugins(node);
		if (key === 'packs') {
			if (window.NaotaPacks) return window.NaotaPacks.render(node);
			node.innerHTML = placeholder('packs', window.t('cs.mod_not_ready', { ten: 'packs.js' }));
			return;
		}
		if (key === 'channels') return renderChannels(node);
		if (key === 'account') return renderAccount(node);
		if (key === 'files') return renderFiles(node);
		if (key === 'coding') return renderCoding(node);
		if (CODE_PAGES.includes(key)) return renderCode(node, key);
		if (key === 'tasks') {
			// the Tasks page lives in tasks.js (lazy group "nhiemvu").
			if (!window.NaotaTasks) {
				node.innerHTML = placeholder('tasks', window.t('cs.mod_not_ready', { ten: 'tasks.js' }));
				return;
			}
			_pageLeave = () => {
				try {
					window.NaotaTasks.unmount();
				} catch {}
			};
			return window.NaotaTasks.mount(node);
		}
		if (key === 'office') {
			// the Office page lives in office.js (lazy group "vanphong").
			if (!window.NaotaOffice) {
				node.innerHTML = placeholder('office', window.t('cs.mod_not_ready', { ten: 'office.js' }));
				return;
			}
			node.innerHTML = `<div class="cview-section"><div id="ofSection"></div></div>`;
			_pageLeave = () => {
				try {
					window.NaotaOffice.unmount();
				} catch {}
			};
			return window.NaotaOffice.mount(node.querySelector('#ofSection'), {
				current: () => fbrain(),
			});
		}
		if (key === 'webhooks') return renderWebhooks(node);
		if (key === 'logins') {
			// the Login vault page lives in login-vault.js, delegated like the Packs page.
			if (window.NaotaLoginVault) return window.NaotaLoginVault.mount(node);
			node.innerHTML = placeholder(
				'logins',
				window.t('cs.mod_not_ready', { ten: 'login-vault.js' }),
			);
			return;
		}
		if (key === 'chatbots') return renderChatbots(node);
		if (key === 'teams') {
			if (!window.NaotaTeams) {
				node.innerHTML = placeholder('teams', window.t('cs.mod_not_ready', { ten: 'teams.js' }));
				return;
			}
			node.classList.add('cview-flush');
			document.body.classList.add('on-teams');
			_returnNoteEditor();
			_pageLeave = () => {
				node.classList.remove('cview-flush');
				document.body.classList.remove('on-teams');
				_returnNoteEditor();
				try {
					if (window.NaotaTeams.leave) window.NaotaTeams.leave();
				} catch {}
			};
			return window.NaotaTeams.render(node);
		}
		if (key === 'conversations') return renderConversations(node);
		if (key === 'browser') {
			if (!window.NaotaBrowser) {
				node.innerHTML = placeholder(
					'browser',
					window.t('cs.mod_not_ready', { ten: 'browser-panel.js' }),
				);
				return;
			}
			node.classList.add('cview-flush');
			_pageLeave = () => {
				node.classList.remove('cview-flush');
				try {
					window.NaotaBrowser.leave();
				} catch {}
			};
			return window.NaotaBrowser.render(node);
		}
		if (key === 'learn') return renderLearn(node);
		if (key === 'logs') return renderLogs(node);
		if (key === 'usage') return renderUsage(node);
		node.innerHTML = placeholder(key);
	}

	const LOAI_KHO = { skills: 'skill', plugins: 'tool', mcp: 'connector' };
	const TEN_CUA_BAN = {
		get skills() {
			return window.t('store.tab_skills');
		},
		get plugins() {
			return window.t('store.tab_plugins');
		},
		get mcp() {
			return window.t('store.tab_mcp');
		},
	};

	function hangTabKho(key, local) {
		const type = LOAI_KHO[key];
		if (!type) return null;
		const line = document.createElement('div');
		line.className = 'cat-filter';
		line.style.margin = '0 0 14px';
		const set =
			local && local.length
				? local
				: [{ nhan: TEN_CUA_BAN[key] || window.t('store.tab_mine'), chon: true }];
		line.innerHTML =
			set
				.map(
					(val, idx) =>
						`<button class="tab-kho${val.chon ? ' on' : ''}" data-tab-cb="${idx}">${esc(val.nhan)}</button>`,
				)
				.join('') +
			`<button class="tab-kho" data-mo-kho="${type}">${ic('package')} ${esc(window.t('page.packs.label'))}</button>`;
		line.querySelectorAll('[data-tab-cb]').forEach(
			(btn) =>
				(btn.onclick = () => {
					const file = set[Number(btn.dataset.tabCb)];
					if (file && file.bam) file.bam();
				}),
		);
		const button = line.querySelector('[data-mo-kho]');
		button.onclick = () =>
			_goiNhom('packs', () => {
				if (window.NaotaPacks && window.NaotaPacks.moKho) {
					window.NaotaPacks.moKho(type, key, VIEW_META[key] ? VIEW_META[key].label : key);
				} else {
					const str = window.Alpine && Alpine.store('nav');
					if (str && str.go) str.go('packs');
				}
			});
		return line;
	}

	function renderStudioPage(node, key) {
		node.innerHTML = `<div class="stab-panel" id="panel-${key}"></div>`;
		const tabName = hangTabKho(key);
		if (tabName) node.insertBefore(tabName, node.firstChild);
		const func = window.NaotaStudio && window.NaotaStudio[key];
		if (func) {
			try {
				func();
			} catch (err) {
				node.innerHTML = placeholder(key, window.t('cs.err_load') + err.message);
			}
		} else node.innerHTML = placeholder(key, window.t('cs.mod_not_ready', { ten: 'studio.js' }));
	}

	const CODE_PAGES = ['terminal'];

	function renderCode(node, key) {
		const func = window.NaotaCode && window.NaotaCode.render;
		if (!func) {
			node.innerHTML = placeholder(key, window.t('cs.mod_not_ready', { ten: 'code-term.js' }));
			return;
		}
		_pageLeave = () => {
			node.classList.remove('cview-flush');
			try {
				window.NaotaCode.roi();
			} catch {}
		};
		try {
			func(node, key);
		} catch (err) {
			node.innerHTML = placeholder(key, window.t('cs.err_load') + err.message);
		}
	}

	function renderChatbots(node) {
		const func = window.NaotaChatbots && window.NaotaChatbots.render;
		if (func) {
			try {
				func(node);
			} catch (err) {
				node.innerHTML = placeholder('chatbots', window.t('cs.err_load') + err.message);
			}
		} else
			node.innerHTML = placeholder(
				'chatbots',
				window.t('cs.mod_not_ready', { ten: 'chatbots.js' }),
			);
	}

	function renderConversations(node) {
		const func = window.NaotaConversations && window.NaotaConversations.render;
		if (func) {
			try {
				func(node);
			} catch (err) {
				node.innerHTML = placeholder('conversations', window.t('cs.err_load') + err.message);
			}
		} else
			node.innerHTML = placeholder(
				'conversations',
				window.t('cs.mod_not_ready', { ten: 'conversations.js' }),
			);
	}

	function renderCoding(node) {
		if (!window.NaotaCoding) {
			node.innerHTML = placeholder('coding', window.t('cs.mod_not_ready', { ten: 'coding.js' }));
			return;
		}
		_injectChatCss();
		if (_chatSlots.length) _returnChatNodes();
		document.body.classList.add('on-chat');
		window.NaotaCoding.render(node, { borrow: _borrowChatNodes });
		_pageLeave = () => {
			try {
				if (window.NaotaCoding.roi) window.NaotaCoding.roi();
			} catch {}
			_returnChatNodes();
		};
	}

	function renderWorkspace(node) {
		if (!window.NaotaWorkspace) {
			node.innerHTML = placeholder(
				'workspace',
				window.t('cs.mod_not_ready', { ten: 'workspace.js' }),
			);
			return;
		}
		_injectChatCss();
		if (_chatSlots.length) _returnChatNodes();
		document.body.classList.add('on-chat');
		window.NaotaWorkspace.render(node, { borrow: _borrowChatNodes });
		_pageLeave = () => {
			try {
				if (window.NaotaWorkspace.roi) window.NaotaWorkspace.roi();
			} catch {}
			_returnChatNodes();
		};
	}

	function placeholder(key, memo) {
		const match = VIEW_META[key] || {};
		return `<div class="cview-placeholder">
      <div class="ph-ico">${ic(match.icon || 'sparkles', { cls: 'ic-xl' })}</div>
      <div><b>${esc(match.label || key)}</b> - ${window.t('cs.ph_dev')}</div>
      <div style="max-width:380px;font-size:14px;opacity:.7">${esc(memo || window.t('cs.ph_note'))}</div>
    </div>`;
	}

	let usageCss = false;
	function addUsageCss() {
		if (usageCss) return;
		usageCss = true;
		const style = `
    .uz-wrap{max-width:840px}
    .uz-cards{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:24px}
    .uz-card{flex:1 1 150px;background:var(--glass);border:1px solid var(--glass-brd);border-radius:12px;padding:14px 16px}
    .uz-card .uz-k{font-size:12px;color:var(--text3);letter-spacing:.3px}
    .uz-card .uz-v{font-size:23px;font-weight:700;color:var(--text);margin-top:4px;font-variant-numeric:tabular-nums}
    .uz-card .uz-sub{font-size:12px;color:var(--text2);margin-top:4px}
    .uz-card.accent .uz-v{color:var(--accent-ink)}
    .uz-sec-h{font-size:12px;color:var(--text3);text-transform:uppercase;letter-spacing:1px;margin:0 0 12px;font-weight:600}
    .uz-chart{display:flex;align-items:flex-end;gap:5px;height:150px;padding:6px 2px 0}
    .uz-bar-col{flex:1 1 0;display:flex;align-items:flex-end;justify-content:center;height:100%;min-width:0;cursor:default}
    .uz-bar{width:64%;max-width:24px;background:linear-gradient(180deg,var(--accent),var(--accent-ink));border-radius:4px 4px 0 0;transition:opacity .15s;min-height:3px}
    .uz-bar.empty{background:rgba(255,255,255,.07)}
    .uz-bar-col:hover .uz-bar{opacity:.75}
    .uz-xlabels{display:flex;gap:5px;border-top:1px solid var(--glass-brd);padding-top:5px;margin-bottom:26px}
    .uz-xl{flex:1 1 0;text-align:center;font-size:9.5px;color:var(--text3);white-space:nowrap;overflow:hidden}
    .uz-tbl{width:100%;border-collapse:collapse;font-size:13.5px}
    .uz-tbl th{text-align:left;color:var(--text3);font-weight:600;font-size:12px;padding:6px 10px;border-bottom:1px solid var(--glass-brd)}
    .uz-tbl td{padding:8px 10px;border-bottom:1px solid var(--surface-2);font-variant-numeric:tabular-nums}
    .uz-tbl td.num{text-align:right;color:var(--link-ink)}
    .uz-tbl .uz-prov{color:var(--text)}
    .uz-tbl .uz-mdl{color:var(--text3);font-size:12px}
    .uz-note{margin-top:20px;font-size:12px;color:var(--text3);line-height:1.55;max-width:640px}`;
		const str = document.createElement('style');
		str.textContent = style;
		document.head.appendChild(str);
	}
	const usageTok = (count) => {
		count = +count || 0;
		if (count >= 1e6) return (count / 1e6).toFixed(count >= 1e7 ? 0 : 1) + 'M';
		if (count >= 1e3) return (count / 1e3).toFixed(count >= 1e4 ? 0 : 1) + 'k';
		return '' + count;
	};
	const usageCost = (col) => (+col > 0 ? '$' + (+col).toFixed(+col < 0.01 ? 4 : 2) : '-');
	const _UZ_PROV = {
		cli: 'Claude Code',
		codex: 'ChatGPT',
		openrouter: 'OpenRouter',
		openai: 'OpenAI',
		'anthropic-api': 'Anthropic',
	};
	const usageModel = (match) =>
		(match || '')
			.split('/')
			.pop()
			.replace(/^(claude-|gpt-)/, '')
			.slice(0, 26);

	async function renderUsage(node) {
		// Trang Token nâng cấp (usage.js): index log thô Claude+Codex + lọc kỳ/provider + insight.
		// Ủy quyền sang module mới nếu đã nạp; nếu chưa thì rơi về bảng cũ (usage_store 30 ngày).
		// Tab Thống kê trong Cài đặt cũng gọi hàm này mà không đi qua renderPage: tự chờ usage.js.
		if (!window.NaotaUsage && window.NaotaNapCham) await window.NaotaNapCham.cho('usage');
		if (window.NaotaUsage && window.NaotaUsage.render) {
			try {
				return window.NaotaUsage.render(node);
			} catch {}
		}
		addUsageCss();
		node.innerHTML = `<div class="uz-wrap"><div class="cview-placeholder" style="min-height:200px"><div class="ph-ico">${ic('loader', { cls: 'ic-xl ic-spin' })}</div><div class="dim">${window.t('cs.uz_loading')}</div></div></div>`;
		let data;
		try {
			data = await (await fetch('/usage')).json();
		} catch {
			node.innerHTML = `<div class="uz-wrap"><div class="cview-placeholder"><div class="ph-ico">${ic('chart-column', { cls: 'ic-xl ic-dim' })}</div><div>${window.t('cs.uz_err')}</div></div></div>`;
			return;
		}
		const dayNote = data.daily || [];
		const todayStr = data.today || { items: [], total: { in: 0, out: 0, cost: 0, turns: 0 } };
		const every = data.all_time || { items: [], total: { in: 0, out: 0, cost: 0, turns: 0 } };
		const tr = todayStr.total,
			index = every.total;

		const orTile =
			data.openrouter && data.openrouter.remaining != null
				? `<div class="uz-card"><div class="uz-k">${window.t('cs.uz_or_left')}</div><div class="uz-v" style="color:var(--green)">$${(+data.openrouter.remaining).toFixed(2)}</div><div class="uz-sub">${window.t('cs.uz_used')} $${(+(data.openrouter.used || 0)).toFixed(2)}</div></div>`
				: '';
		const tiles = `<div class="uz-cards">
      <div class="uz-card accent"><div class="uz-k">${window.t('cs.uz_today')}</div><div class="uz-v">${usageTok(tr.in + tr.out)}</div><div class="uz-sub">${usageTok(tr.in)}↑ ${usageTok(tr.out)}↓ · ${window.t('cs.uz_turns', { count: tr.turns || 0 })}${tr.cost > 0 ? ' · $' + tr.cost.toFixed(2) : ''}</div></div>
      <div class="uz-card"><div class="uz-k">${window.t('cs.uz_total')}</div><div class="uz-v">${usageTok(index.in + index.out)}</div><div class="uz-sub">${usageTok(index.in)}↑ ${usageTok(index.out)}↓${index.cost > 0 ? ' · $' + index.cost.toFixed(2) : ''}</div></div>
      ${orTile}
    </div>`;

		const maxv = Math.max(1, ...dayNote.map((val) => val.in + val.out));
		const columns = dayNote
			.map((val) => {
				const value = val.in + val.out,
					hh = value > 0 ? Math.max(3, Math.round((value / maxv) * 100)) : 0;
				const hint = `${val.day}: ${usageTok(value)} token${val.cost > 0 ? ' · $' + val.cost.toFixed(2) : ''} · ${window.t('cs.uz_turns', { count: val.turns || 0 })}`;
				return `<div class="uz-bar-col" title="${esc(hint)}"><div class="uz-bar ${value > 0 ? '' : 'empty'}" style="height:${hh}%"></div></div>`;
			})
			.join('');
		const xlabels = dayNote
			.map((val) => `<div class="uz-xl">${esc(val.day.slice(8))}</div>`)
			.join('');
		const graph = dayNote.length
			? `<div class="uz-sec-h">${window.t('cs.uz_chart_head', { so: dayNote.length })}</div>
      <div class="uz-chart">${columns}</div><div class="uz-xlabels">${xlabels}</div>`
			: '';

		const area = todayStr.items.length
			? window.t('cs.uz_scope_today')
			: window.t('cs.uz_scope_all');
		const list = todayStr.items.length ? todayStr.items : every.items;
		const lines = list.length
			? list
					.map(
						(idx) => `<tr>
        <td><span class="uz-prov">${esc(_UZ_PROV[idx.provider] || idx.provider)}</span> <span class="uz-mdl">${esc(usageModel(idx.model))}</span></td>
        <td class="num">${usageTok(idx.in)}</td><td class="num">${usageTok(idx.out)}</td>
        <td class="num">${idx.turns || 0}</td><td class="num">${usageCost(idx.cost)}</td></tr>`,
					)
					.join('')
			: `<tr><td colspan="5" style="padding:16px;color:var(--text3)">${window.t('cs.uz_no_turns')}</td></tr>`;
		const grid = `<div class="uz-sec-h">${window.t('cs.uz_by_provider', { pv: area })}${infoBtn()}</div>
      <table class="uz-tbl"><thead><tr><th>${window.t('cs.uz_th_provider')}</th><th style="text-align:right">${window.t('cs.uz_th_in')}</th><th style="text-align:right">${window.t('cs.uz_th_out')}</th><th style="text-align:right">${window.t('cs.uz_th_turns')}</th><th style="text-align:right">${window.t('cs.uz_th_cost')}</th></tr></thead><tbody>${lines}</tbody></table>`;

		node.innerHTML = `<div class="uz-wrap">${tiles}${graph}${grid}
      ${infoBody(esc(window.t('cs.uz_note')))}
    </div>`;
	}

	let logCss = false;
	function addChangelogCss() {
		if (logCss) return;
		logCss = true;
		const style = `
    .cl-wrap{max-width:820px;margin:0 auto}
    .upd-card{margin-bottom:24px;padding:18px;border:1px solid rgba(255,107,43,.28);border-radius:16px;background:linear-gradient(135deg,rgba(255,107,43,.08),rgba(124,58,237,.05))}
    .upd-card .gcard-btn{width:auto}
    .upd-title{display:flex;align-items:center;justify-content:space-between;gap:12px}
    .upd-name{font-family:var(--font);font-size:17px;font-weight:700;color:var(--text)}
    .upd-changes{display:none;margin:10px 0;padding:10px 12px;border-left:3px solid var(--accent);background:rgba(120,140,160,.08);border-radius:7px;font-size:13px;line-height:1.55}
    /* Lý do máy này không có nút cập nhật. Có lệnh để copy nên phải cho ngắt dòng và cho bôi
       đen cả cụm - dòng lệnh mà đứt mất một chữ là chạy ra lỗi khó hiểu hơn cả lúc chưa có. */
    .upd-why{margin-top:8px;line-height:1.6;font-size:13.5px}
    /* Cách gỡ khi lệnh trên báo lỗi: cần có mặt, nhưng phải nhạt hơn lệnh chính để mắt đi đúng
       thứ tự - làm trước, chỉ đọc phần này khi vấp. */
    .upd-why-sub{margin-top:8px;padding-top:8px;border-top:1px solid var(--surface-3);
      font-size:12.5px;color:var(--text2)}
    .upd-why code{display:inline-block;margin:3px 0;padding:2px 7px;border-radius:6px;
      background:var(--surface-2);border:1px solid var(--glass-brd);user-select:all;
      overflow-wrap:anywhere;word-break:break-word}
    .upd-progress{display:none;margin-top:10px}
    .upd-rollback{display:none;margin-top:10px;padding:10px;border:1px solid var(--red);border-radius:8px;background:rgba(200,80,80,.08);font-size:13px;line-height:1.6}
    .cl-head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:6px}
    .cl-cur{font-size:15px;color:var(--text)}
    .cl-badge{padding:3px 11px;border-radius:20px;font-size:13px;font-weight:600;border:1px solid rgba(255,255,255,.14)}
    .cl-badge.up{background:rgba(120,180,255,.14);border-color:rgba(120,180,255,.5);color:var(--link-ink)}
    .cl-badge.ok{background:rgba(44,122,75,.15);border-color:var(--green);color:var(--green)}
    .cl-note{font-size:14px;color:var(--text3);margin:2px 0 18px}
    .cl-note code{background:var(--surface-2);padding:1px 6px;border-radius:5px}
    .cl-rel{position:relative;padding:0 0 6px 22px;border-left:2px solid rgba(120,180,255,.22);margin-left:6px}
    .cl-rel:last-child{border-left-color:transparent}
    .cl-rel:before{content:"";position:absolute;left:-8px;top:5px;width:12px;height:12px;border-radius:50%;background:var(--panel-solid);border:2px solid rgba(120,180,255,.5)}
    .cl-rel.cur:before{background:var(--green);border-color:var(--green);box-shadow:0 0 0 4px rgba(63,220,134,.14)}
    .cl-rel.new:before{background:var(--link-ink);border-color:var(--link-ink)}
    .cl-rtop{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px}
    .cl-ver{font-size:18px;font-weight:700;color:var(--text)}
    .cl-date{font-size:13px;color:var(--text3)}
    .cl-tag{font-size:12px;padding:2px 9px;border-radius:12px;font-weight:600}
    .cl-tag.cur{background:rgba(63,220,134,.16);color:var(--green)}
    .cl-tag.new{background:rgba(120,180,255,.16);color:var(--link-ink)}
    .cl-sec{margin:0 0 12px}
    .cl-sec h4{margin:8px 0 5px;font-size:14px;color:var(--text3);font-weight:600}
    .cl-sec ul{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:5px}
    .cl-sec li{font-size:14.5px;color:var(--text);line-height:1.5;padding-left:24px;position:relative}
    /* Đoạn mã trong dòng nhật ký thường là đường dẫn dài (07%20-%20Wiki/...). Không cho ngắt
       thì trên điện thoại nó đẩy ngang cả trang, mà trang đọc chữ thì tuyệt đối không được
       cuộn ngang. */
    .cl-sec li code,.upd-changes code{background:var(--surface-2);padding:1px 5px;border-radius:5px;
      font-size:.9em;overflow-wrap:anywhere;word-break:break-word}
    .cl-sec li strong{font-weight:650}
    .cl-sec li:before{position:absolute;left:0;top:0}
    .cl-sec li:before{content:"";display:inline-block;width:1em;height:1em;vertical-align:-.14em;background-color:currentColor;mask-position:center;mask-size:contain;mask-repeat:no-repeat;-webkit-mask-position:center;-webkit-mask-size:contain;-webkit-mask-repeat:no-repeat}
    .cl-sec.feat li:before{mask-image:var(--ic-sparkles);-webkit-mask-image:var(--ic-sparkles)}
    .cl-sec.fix li:before{mask-image:var(--ic-wrench);-webkit-mask-image:var(--ic-wrench)}
    .cl-sec.imp li:before{mask-image:var(--ic-zap);-webkit-mask-image:var(--ic-zap)}
    .cl-sec.sec li:before{mask-image:var(--ic-lock);-webkit-mask-image:var(--ic-lock)}
    .cl-sec.doc li:before{mask-image:var(--ic-book-open);-webkit-mask-image:var(--ic-book-open)}
    .cl-sec.other li:before{mask-image:none;content:"•";width:auto;height:auto;background:none}
    .cl-empty{color:var(--text3);font-size:15px}
    .cl-pager{display:flex;align-items:center;justify-content:center;gap:14px;margin:24px 0 6px;padding-top:16px;border-top:1px solid rgba(255,255,255,.07)}
    .cl-pg{background:var(--surface-2);border:1px solid var(--hairline);color:var(--text);font-size:13.5px;font-weight:600;padding:7px 15px;border-radius:9px;cursor:pointer;transition:background .15s,border-color .15s,color .15s}
    .cl-pg:hover:not(:disabled){background:rgba(120,180,255,.14);border-color:rgba(120,180,255,.45);color:var(--text)}
    .cl-pg:disabled{opacity:.32;cursor:default}
    .cl-pg-info{font-size:13px;color:var(--text3);min-width:130px;text-align:center}`;
		const str = document.createElement('style');
		str.textContent = style;
		document.head.appendChild(str);
	}
	function logSectionClass(heading) {
		const tm = (heading || '').toLowerCase();
		if (tm.includes('thêm') || tm.includes('mới')) return 'feat';
		if (tm.includes('sửa') || tm.includes('lỗi') || tm.includes('fix')) return 'fix';
		if (tm.includes('cải thiện') || tm.includes('improve')) return 'imp';
		if (tm.includes('bảo mật') || tm.includes('security')) return 'sec';
		if (tm.includes('tài liệu') || tm.includes('doc')) return 'doc';
		return 'other';
	}
	// Phân trang nhật ký: server trả ĐÚNG một trang, trang đã xem thì giữ lại trong bộ nhớ.
	// Vì sao không tải một lần cả danh sách như bản cũ (trang
	// "load khá chậm và có vẻ bị lỗi"): CHANGELOG.md dài hàng trăm phiên bản, tức 923 KB JSON cho
	// một trang chỉ vẽ 20 dòng. Tệ hơn, trang gọi /changelog HAI lần nối đuôi - khung trên gọi
	// một lần để khoe "có gì mới", danh sách gọi một lần nữa - nên phải đợi 1,8 MB về mới thấy
	// gì, và trong lúc đó ô danh sách chỉ nằm im ở chữ "Đang tải nhật ký cập nhật...".
	let _clData = null; // {current, latest, update_available, total}
	const _clPages = new Map(); // offset -> releases[] đã tải
	const _clInflight = new Map(); // offset -> Promise đang bay (gộp hai người gọi cùng lúc)
	const CL_PAGE_SIZE = 20; // số phiên bản hiển thị mỗi trang

	function _clReset() {
		_clData = null;
		_clPages.clear();
		_clInflight.clear();
	}

	// Một trang nhật ký. Hai chỗ cùng cần trang 0 (khung trên + danh sách) thì chia nhau ĐÚNG
	// một lời gọi mạng, nhờ sổ _clInflight.
	function _clFetchPage(skip, reload) {
		if (!reload && _clPages.has(skip)) return Promise.resolve(_clPages.get(skip));
		if (_clInflight.has(skip)) return _clInflight.get(skip);
		const entry = (async () => {
			const query =
				`/changelog?offset=${skip}&limit=${CL_PAGE_SIZE}` + (reload ? '&refresh=1' : '');
			const resp = await fetch(query, { cache: 'no-store' });
			const data = await resp.json();
			_clData = {
				current: data.current,
				latest: data.latest,
				update_available: data.update_available,
				// Server cũ chưa có `total` thì rơi về số bản nó trả (trang này vẫn vẽ được).
				total: data.total == null ? (data.releases || []).length : data.total,
			};
			const relPaths = data.releases || [];
			_clPages.set(skip, relPaths);
			return relPaths;
		})();
		_clInflight.set(skip, entry);
		entry.catch(() => {}).then(() => _clInflight.delete(skip));
		return entry;
	}

	// CHANGELOG.md là markdown, nhưng trang này in bằng esc() nên người dùng đọc thấy nguyên
	// `**Bấm vào link...**` kèm dấu sao và dấu huyền quanh mỗi tên file. Trên điện thoại thì
	// nặng hẳn: dòng ngắn, dấu nhiều, mắt phải tự lọc.
	// KHÔNG dùng mdToHtml: hàm đó là bộ dựng khối, nó bọc <p>, và tệ hơn là biến mọi đường dẫn
	// trông giống file trong vault thành link bấm mở - ở đây `dashboard/console.js` chỉ là tên
	// file được nhắc tới, bấm vào chỉ tổ 404.
	// esc() chạy TRƯỚC rồi mới dựng thẻ, nên dù CHANGELOG.md có chứa HTML cũng không có đường
	// nào chèn vào trang. Một lượt quét với hai luật thay vì hai lượt: dấu sao nằm TRONG một
	// đoạn mã bị nhánh code nuốt trước nên còn nguyên là dấu sao, khỏi cần chỗ giữ tạm.
	function _clInline(str) {
		return esc(String(str == null ? '' : str)).replace(
			/`([^`]+)`|\*\*([^*]+)\*\*/g,
			(_m, code, dam) =>
				code != null ? '<code>' + code + '</code>' : '<strong>' + dam + '</strong>',
		);
	}
	function logReleaseMarkup(relPath) {
		const klass = relPath.is_current ? 'cur' : relPath.installed ? '' : 'new';
		const badge = relPath.is_current
			? `<span class="cl-tag cur">${window.t('cs.cl_current')}</span>`
			: !relPath.installed
				? `<span class="cl-tag new">${window.t('cs.cl_new')}</span>`
				: '';
		const secs = (relPath.sections || [])
			.map((str) => {
				const list = (str.items || []).map((entry) => `<li>${_clInline(entry)}</li>`).join('');
				return `<div class="cl-sec ${logSectionClass(str.title)}"><h4>${esc(str.title)}</h4><ul>${list}</ul></div>`;
			})
			.join('');
		return `<div class="cl-rel ${klass}">
      <div class="cl-rtop"><span class="cl-ver">v${esc(relPath.version)}</span>${relPath.date ? `<span class="cl-date">${esc(relPath.date)}</span>` : ''}${badge}</div>
      ${secs || `<div class="cl-empty">${window.t('cs.cl_no_detail')}</div>`}
    </div>`;
	}

	async function _clRenderPage(node, pg) {
		const total0 = _clData ? _clData.total : 0;
		const pages0 = Math.max(1, Math.ceil((total0 || 1) / CL_PAGE_SIZE));
		const wanted = Math.min(Math.max(0, pg | 0), pages0 - 1);
		const skip = wanted * CL_PAGE_SIZE;
		if (!_clPages.has(skip)) {
			// Trang chưa tải: hiện chữ chờ rồi mới đi lấy, đừng để ô trống không nói gì.
			node.innerHTML = `<div class="cl-note">${window.t('cs.cl_loading')}</div>`;
			try {
				await _clFetchPage(skip);
			} catch {
				node.innerHTML = `<div class="cl-empty">${window.t('cs.cl_load_err')}</div>`;
				return;
			}
		}
		drawLogPage(node, wanted);
	}

	function drawLogPage(node, pg) {
		const data = _clData;
		if (!data) return;
		const now = data.current || '?';
		const upBadge = data.update_available
			? `<span class="cl-badge up">${window.t('cs.cl_badge_new', { ver: esc(data.latest) })}</span>`
			: `<span class="cl-badge ok">${window.t('cs.cl_badge_ok')}</span>`;
		const upNote = data.update_available
			? `<div class="cl-note">${window.t('cs.cl_upnote_a')} <b>Redeploy</b> ${window.t('cs.cl_upnote_b')} <code>docker compose up -d --pull always</code>.</div>`
			: '';
		const sum = data.total || 0;
		const views = Math.max(1, Math.ceil(sum / CL_PAGE_SIZE));
		pg = Math.min(Math.max(0, pg | 0), views - 1);
		const part = _clPages.get(pg * CL_PAGE_SIZE) || [];
		const history = part.length
			? part.map(logReleaseMarkup).join('')
			: `<div class="cl-empty">${window.t('cs.cl_empty_a')} <code>CHANGELOG.md</code> ${window.t('cs.cl_empty_b')}</div>`;
		const pager =
			views > 1
				? `<div class="cl-pager">
      <button class="cl-pg" data-clpage="${pg - 1}"${pg === 0 ? ' disabled' : ''}>‹ ${window.t('cs.cl_newer')}</button>
      <span class="cl-pg-info">${window.t('cs.cl_pg_info', { trang: pg + 1, tong: views, so: sum })}</span>
      <button class="cl-pg" data-clpage="${pg + 1}"${pg >= views - 1 ? ' disabled' : ''}>${window.t('cs.cl_older')} ›</button>
    </div>`
				: '';
		node.innerHTML = `<div class="cl-wrap">
      <div class="cl-head"><span class="cl-cur">${window.t('cs.cl_installed')} <b>v${esc(now)}</b></span>${upBadge}</div>
      ${upNote}
      ${history}
      ${pager}
    </div>`;
		node.querySelectorAll('.cl-pg[data-clpage]').forEach((btn) => {
			if (btn.disabled) return;
			btn.onclick = async () => {
				await _clRenderPage(node, parseInt(btn.dataset.clpage, 10) || 0);
				let count = node;
				while (count && count.scrollHeight <= count.clientHeight + 1) count = count.parentElement;
				if (count) count.scrollTop = 0; // đổi trang → cuộn lên đầu cho dễ đọc
			};
		});
	}

	async function renderLogs(el) {
		addChangelogCss();
		// Mở lại trang là nạp lại: tab để mở qua đêm mà vẫn thấy danh sách của hôm qua thì vô
		// duyên. Rẻ, vì server đã cache sẵn và mỗi trang chỉ còn ~30 KB.
		_clReset();
		const myGen = _renderGen;
		el.innerHTML = `<div class="cl-wrap">
      <section class="upd-card" aria-label="${window.t('cs.upd_aria')}">
        <div class="upd-title"><span class="upd-name">NAOTA</span><span class="gcard-tag" id="updVerTag">…</span></div>
        <div class="gcard-meta" id="updVerMeta">${window.t('cs.upd_checking')}</div>
        <div class="upd-changes" id="updVerChangelog"></div>
        <div class="js-actions"> <button class="gcard-btn ghost" id="updVerCheck">${window.t('qs.recheck')}</button>
          <button class="gcard-btn" id="updVerUpdate" style="display:none">${ic('upload-cloud')} ${window.t('cs.upd_now')}</button>
        </div> <div class="upd-progress" id="updVerProgress"></div>
        <div class="gcard-meta" id="updVerStatus"></div>
        <div class="upd-rollback" id="updVerRollback"></div>
        ${window.NaotaStar ? window.NaotaStar.theUngHo() : ''}
      </section>
      <div id="clTimeline"><div class="cl-note">${window.t('cs.cl_loading')}</div></div>
    </div>`;
		// Thẻ "Ủng hộ Naota" (star-nudge.js): ai muốn tặng sao lúc nào cũng tìm được ở đây.
		const _snGo = el.querySelector('.sn-ho .sn-go');
		if (_snGo) _snGo.onclick = () => window.NaotaStar.open();
		// Nút "Kiểm tra lại" PHẢI làm mới cả danh sách bên dưới, không chỉ khung trên.
		wireUpdateManager(el, napTimeline);
		await napTimeline();

		async function napTimeline() {
			try {
				// cache: "no-store" nằm trong _clFetchPage - KHÔNG phải đề phòng suông. Mọi lời gọi khác
				// ở trang này đều đã no-store; riêng dòng nạp danh sách phiên bản thì quên, nên nó là chỗ
				// duy nhất có thể ăn bản cũ trong bộ nhớ đệm trình duyệt. Triệu chứng: khung trên báo có bản mới, mà danh sách bên dưới không thấy bản đó đâu.
				await _clFetchPage(0);
			} catch {
				if (myGen !== _renderGen) return;
				const events = el.querySelector('#clTimeline');
				if (events) events.innerHTML = `<div class="cl-empty">${window.t('cs.cl_load_err')}</div>`;
				return;
			}
			if (myGen !== _renderGen) return; // đã đổi trang trong lúc chờ
			const history = el.querySelector('#clTimeline');
			if (history) await _clRenderPage(history, 0);
		}
	}

	const UPDATE_STEPS = [
		['preparing', 'cs.upd_step_prepare'],
		['pulling', 'cs.upd_step_pull'],
		['installing', 'cs.upd_step_install'],
		['restarting', 'cs.upd_step_restart'],
		['health_check', 'cs.upd_step_health'],
		['done', 'cs.upd_step_done'],
	];
	// mode "native" chạy trên cả Linux lẫn Mac - nhãn lấy theo platform server báo về
	const updateModeLabel = (jj) =>
		jj.mode === 'docker'
			? 'Docker / VPS'
			: jj.mode === 'windows'
				? 'Windows'
				: jj.platform === 'mac'
					? 'macOS'
					: 'Linux';

	// Vì sao máy này không có nút "Cập nhật ngay". Lỗi đã gặp: "một số máy VPS
	// không có nút update, anh không hiểu vì sao", rồi báo lại với các bản cài
	// Hostinger mới. Lần sau là lần quyết định: Watchtower ĐI KÈM SẴN trong compose,
	// nên máy nào rơi vào đây gần như chắc chắn đang chạy bằng một file compose CŨ.
	// Vì vậy câu chữ dưới đây nói ra ĐÚNG MỘT việc cần làm - lấy compose mới rồi dựng lại - chứ
	// không còn dạy cách bật thêm một service. Lệnh bật riêng vẫn giữ, làm đường lui cho ai chưa
	// muốn đổi file, nhưng nó không còn là câu trả lời chính.
	function _updVimSaoKhongCoNut(maLyDo) {
		if (maLyDo === 'watchtower_off') {
			// Short reason stays visible; the how-to folds into the (i) block.
			return (
				window.t('cs.upd_wt_a') +
				' <b>' +
				window.t('cs.upd_wt_b') +
				'</b>' +
				infoBtn() +
				infoBody(
					window.t('cs.upd_wt_c') +
						'<br><code>curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml</code>' +
						'<br><code>docker compose up -d --pull always</code><br>' +
						window.t('cs.upd_wt_d') +
						'<br><code>docker compose --profile update up -d</code><br>' +
						window.t('cs.upd_wt_e') +
						' <code>docker compose up -d --pull always</code>.' +
						// Người dùng gõ lệnh trên rồi lãnh "no configuration file provided: not found" - đứng sai
						// thư mục, vì tên thư mục tuỳ lúc clone (naota hay naota). Câu "ở thư mục chứa file
						// compose" đúng nhưng vô dụng khi người ta KHÔNG BIẾT nó nằm đâu. Docker biết, nên hỏi nó.
						'<div class="upd-why-sub">' +
						window.t('cs.upd_wt_f') +
						' <code>no configuration file provided: not found</code> ' +
						window.t('cs.upd_wt_g') +
						'<br>' +
						'<code>docker ps --format \'{{.Names}}\\t{{.Label "com.docker.compose.project.working_dir"}}\'</code>' +
						'</div>',
				)
			);
		}
		if (maLyDo === 'no_token') {
			return (
				window.t('cs.upd_nt_a') +
				' <b>' +
				window.t('cs.upd_nt_b') +
				'</b>' +
				infoBtn() +
				infoBody(
					window.t('cs.upd_nt_c') +
						' <b>Redeploy</b> ' +
						window.t('cs.upd_nt_d') +
						' <code>docker compose up -d --pull always</code>.',
				)
			);
		}
		// Rơi vào đây là mode lạ hoặc server cũ chưa trả mã lý do - giữ nguyên câu cũ, đừng đoán bừa.
		return (
			'↻ ' +
			window.t('cs.upd_fb_a') +
			' <b>Redeploy</b>' +
			window.t('cs.upd_fb_b') +
			' <code>docker compose up -d --pull always</code>.'
		);
	}

	function wireUpdateManager(root, loadAgain) {
		const q = (key) => root.querySelector('#' + key);
		const progress = (stage, additional) => {
			const pane = q('updVerProgress');
			if (!pane) return;
			pane.style.display = '';
			const normalized = stage === 'rolling_back' ? 'health_check' : stage;
			let index = UPDATE_STEPS.findIndex((val) => val[0] === normalized);
			if (index < 0) index = 0;
			pane.innerHTML = `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:13px">${UPDATE_STEPS.map(
				(str, idx) =>
					`<span style="${idx === index ? 'font-weight:600' : 'opacity:.7'}">${idx < index ? OK_ICON : idx === index ? ic('loader', { cls: 'ic-spin' }) : ic('circle', { cls: 'ic-dim' })} ${esc(window.t(str[1]))}</span>`,
			).join(
				'<span style="opacity:.4"> → </span>',
			)}</div>${stage === 'rolling_back' ? `<div style="margin-top:6px;color:var(--red)">↩ ${window.t('cs.upd_rolling')}</div>` : ''}${additional ? `<div style="margin-top:6px;opacity:.85">${esc(additional)}</div>` : ''}`;
		};
		const loadChanges = async () => {
			const pane = q('updVerChangelog');
			if (!pane) return;
			// Dùng CHUNG trang 0 với danh sách bên dưới: hai chỗ cùng cần đúng những bản mới nhất,
			// nên gọi mạng hai lần là trả tiền hai lần cho một câu trả lời.
			let relPaths = [];
			try {
				relPaths = await _clFetchPage(0);
			} catch {
				return;
			}
			const latest = relPaths.filter((resp) => !resp.installed).slice(0, 2);
			if (!latest.length) {
				pane.style.display = 'none';
				return;
			}
			pane.style.display = '';
			pane.innerHTML =
				'<b>' +
				window.t('cs.upd_whatsnew') +
				'</b>' +
				latest
					.map((resp) => {
						const list = (resp.sections || []).flatMap((str) => str.items || []).slice(0, 3);
						return `<div style="margin-top:5px">v${esc(resp.version)}${resp.date ? ' · ' + esc(resp.date) : ''}</div><ul style="margin:2px 0 0 16px;padding:0">${list.map((entry) => `<li>${_clInline(entry)}</li>`).join('')}</ul>`;
					})
					.join('');
		};
		const loadVersion = async () => {
			const badge = q('updVerTag'),
				info = q('updVerMeta'),
				applyUpdate = q('updVerUpdate'),
				diffs = q('updVerChangelog');
			if (!badge || !info || !applyUpdate) return;
			info.textContent = window.t('cs.upd_checking');
			let jj = {};
			try {
				jj = await (await fetch('/version', { cache: 'no-store' })).json();
			} catch {
				info.innerHTML = WARN_ICON + ' ' + window.t('cs.upd_check_err');
				return;
			}
			badge.textContent = 'v' + (jj.current || '?');
			root.dataset.currentVersion = jj.current || '';
			root.dataset.previousVersion = jj.previous_version || '';
			root.dataset.updateMode = jj.mode || '';
			if (diffs) {
				diffs.style.display = 'none';
				diffs.innerHTML = '';
			}
			const kind = updateModeLabel(jj) || jj.mode || '';
			if (jj.update_available) {
				const root = `🆕 ${window.t('cs.upd_have_new')} <b>v${esc(jj.latest)}</b> ${window.t('cs.upd_running', { ver: esc(jj.current) })} · ${esc(kind)}`;
				if (jj.can_self_update) {
					info.innerHTML = root;
					applyUpdate.style.display = '';
				} else {
					info.innerHTML =
						root + '<div class="upd-why">' + _updVimSaoKhongCoNut(jj.self_update_off) + '</div>';
					applyUpdate.style.display = 'none';
				}
				loadChanges();
			} else {
				info.innerHTML = jj.latest
					? `${OK_ICON} ${window.t('cs.upd_latest', { ver: esc(jj.current) })} · ${esc(kind)}`
					: `v${esc(jj.current)} · ${esc(kind)}${jj.error ? ' · ' + window.t('cs.upd_nocompare') : ''}`;
				applyUpdate.style.display = 'none';
			}
		};
		// Trước bản này nút chỉ gọi loadVersion, tức chỉ vẽ lại KHUNG TRÊN. Danh sách phiên bản
		// bên dưới chỉ được nạp ĐÚNG MỘT LẦN lúc mở trang, nên bấm "Kiểm tra lại" bao nhiêu lần
		// cũng không thấy bản mới hiện ra - phải rời trang rồi quay lại, hoặc F5. Đã gặp
		// đúng triệu chứng đó: "trên bản update anh chưa thấy bản 28".
		const verify = q('updVerCheck');
		if (verify)
			verify.onclick = async () => {
				// Dọn cache trang RỒI mới lấy lại trang 0 kèm refresh=1 (ép server bỏ cả bản GitHub nó
				// đang giữ 10 phút). Phải đi TRƯỚC loadVersion, không thì loadChanges kịp nạp lại bản cũ
				// vào cache và nút bấm bao nhiêu lần cũng ra y như cũ.
				_clReset();
				try {
					await _clFetchPage(0, true);
				} catch {}
				await loadVersion();
				if (typeof loadAgain === 'function') await loadAgain();
			};
		const refresh = q('updVerUpdate');
		if (refresh)
			refresh.onclick = async () => {
				if (!confirm(window.t('cs.upd_confirm'))) return;
				const stat = q('updVerStatus'),
					revert = q('updVerRollback');
				const prevCurrent = root.dataset.currentVersion || '';
				refresh.disabled = true;
				if (revert) {
					revert.style.display = 'none';
					revert.innerHTML = '';
				}
				progress('preparing', window.t('cs.upd_preparing'));
				stat.textContent = '';
				let res;
				try {
					res = await (await fetch('/update', { method: 'POST' })).json();
				} catch {
					res = { ok: true };
				}
				if (res && res.ok === false) {
					refresh.disabled = false;
					q('updVerProgress').style.display = 'none';
					stat.innerHTML =
						WARN_ICON +
						' ' +
						esc(res.error || window.t('cs.upd_failed')) +
						(res.manual
							? ' ' + window.t('cs.upd_run') + ' <code>' + esc(res.manual) + '</code>'
							: '');
					return;
				}
				stat.innerHTML = ic('loader', { cls: 'ic-spin' }) + ' ' + window.t('cs.upd_running_now');
				window.__naotaUpdating = true;
				const startAt = Date.now();
				let bigNote = false;
				const watch = setInterval(async () => {
					const elapsed = Date.now() - startAt;
					if (elapsed >= UPD_LONG_MS && !bigNote) {
						bigNote = true;
						stat.innerHTML =
							ic('loader', { cls: 'ic-spin' }) + ' ' + window.t('cs.upd_pulling_long');
					}
					let st = null;
					try {
						st = await (await fetch('/update/status', { cache: 'no-store' })).json();
					} catch {}
					if (st && st.state && st.state.phase) {
						const stage = st.state.phase,
							outcome = st.state.result;
						const saveAside = st.state.stashed
							? ic('package') + ' ' + window.t('cs.upd_stashed')
							: '';
						progress(stage, saveAside);
						if (outcome === 'success') {
							clearInterval(watch);
							stat.innerHTML = OK_ICON + ' ' + window.t('cs.upd_done_reload');
							setTimeout(_taiLaiKhiSan, 1500);
							return;
						}
						if (outcome === 'rolled_back') {
							clearInterval(watch);
							window.__naotaUpdating = false;
							stat.innerHTML =
								'↩ ' +
								window.t('cs.upd_rb_a') +
								' <b>' +
								window.t('cs.upd_rb_b') +
								'</b>.' +
								_updCause(st.state);
							refresh.disabled = false;
							return;
						}
						if (['pull_failed', 'rollback_failed', 'error'].includes(outcome)) {
							clearInterval(watch);
							window.__naotaUpdating = false;
							q('updVerProgress').style.display = 'none';
							stat.innerHTML =
								WARN_ICON +
								' ' +
								esc(st.state.error || window.t('cs.upd_err')) +
								' ' +
								window.t('cs.upd_see') +
								' <code>update.log</code>.';
							refresh.disabled = false;
							return;
						}
					}
					try {
						const value = await (await fetch('/version', { cache: 'no-store' })).json();
						const docker = root.dataset.updateMode === 'docker';
						if (
							(docker || !(st && st.state && st.state.phase)) &&
							value.update_available === false &&
							value.current &&
							value.current !== prevCurrent
						) {
							clearInterval(watch);
							stat.innerHTML = OK_ICON + ' ' + window.t('cs.upd_done_reload');
							setTimeout(_taiLaiKhiSan, 1500);
							return;
						}
					} catch {}
					if (elapsed >= UPD_WAIT_MS) {
						clearInterval(watch);
						window.__naotaUpdating = false;
						stat.innerHTML = WARN_ICON + ' ' + window.t('cs.upd_timeout');
						if (revert && root.dataset.updateMode === 'docker') {
							const previous = root.dataset.previousVersion || '';
							revert.style.display = '';
							revert.innerHTML =
								'<b>' +
								window.t('cs.upd_rb_docker') +
								'</b><br><code>docker compose pull && docker compose up -d</code>' +
								(previous
									? `<br>${window.t('cs.upd_pin_a')} <code>ghcr.io/vuongtex/naota:${esc(previous)}</code> ${window.t('cs.upd_pin_b')}`
									: '');
						}
						refresh.disabled = false;
					}
				}, 3000);
			};
		loadVersion();
	}

	const fbrain = () => (window.currentBrainPath ? currentBrainPath() : 'brain');

	function _dlGo(link) {
		const anchor = document.createElement('a');
		anchor.href = link;
		anchor.rel = 'noopener';
		anchor.style.display = 'none';
		document.body.appendChild(anchor);
		anchor.click();
		setTimeout(() => anchor.remove(), 0);
	}
	const _dlFileUrl = (relPath) =>
		`/files/raw?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(relPath)}&dl=1`;
	const _dlZipUrl = (relPath) =>
		`/files/zip?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(relPath)}`;
	const _dlFile = (relPath) => _dlGo(_dlFileUrl(relPath));
	const _dlFolder = (relPath, label) =>
		_goiNhom('folderdl', () =>
			window.NaotaFolderDownload.start({ url: _dlZipUrl(relPath), name: label, go: _dlGo }),
		);

	function _humanSize(count) {
		if (count < 1024) return count + ' B';
		if (count < 1048576) return (count / 1024).toFixed(1) + ' KB';
		return (count / 1048576).toFixed(1) + ' MB';
	}
	function _fileIcon(suffix) {
		return ic(fileIconName(suffix));
	}
	function fileIconName(suffix) {
		if (['.md', '.txt'].includes(suffix)) return 'file-text';
		if (['.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp'].includes(suffix)) return 'image';
		if (['.json', '.yaml', '.yml', '.toml', '.ini', '.env'].includes(suffix)) return 'settings';
		if (['.js', '.ts', '.py', '.sh', '.bat', '.css', '.html'].includes(suffix)) return 'file-code';
		if (['.mp3', '.wav', '.ogg'].includes(suffix)) return 'file-audio';
		if (suffix === '.pdf') return 'file-type';
		return 'file';
	}
	let fileMenuCss = false;
	function _injectExtraCss() {
		if (fileMenuCss) return;
		fileMenuCss = true;
		const style = `
    .fm-bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}
    .fm-crumb{flex:1;min-width:160px;font-size:15px;color:var(--text3)}
    .fm-crumb a{color:var(--link-ink);cursor:pointer;text-decoration:none} .fm-crumb a:hover{text-decoration:underline}
    .fm-actions{display:flex;gap:6px;flex-wrap:wrap}
    .fm-search-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:14px}
    .fm-search{flex:1 1 360px;max-width:700px;margin:0;padding:8px 11px;border-radius:10px}
    .fm-search input{font-size:14px}
    .fm-search-modes{margin:0;flex:none}
    .fm-search-meta{min-width:130px;color:var(--text3);font-size:12px}
    .fm-search-row{cursor:pointer}
    .fm-search-main{flex:1;min-width:0}
    .fm-search-name{display:flex;align-items:center;gap:8px;color:var(--text);font-size:15px}
    .fm-search-path,.fm-search-snip{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .fm-search-path{margin-top:2px;color:var(--text3);font-size:12px}
    .fm-search-snip{margin-top:3px;color:var(--text3);font-size:12px}
    .fm-search-kind{flex:none;color:var(--text3);font-size:11px;border:1px solid var(--hairline);border-radius:99px;padding:2px 7px}
    .fm-search-row .fm-row-act{opacity:1}
    .fm-uplabel{cursor:pointer}
    .fm-list{display:flex;flex-direction:column;border:1px solid var(--hairline);border-radius:10px;overflow:hidden}
    .fm-row{display:flex;align-items:center;gap:10px;padding:9px 12px;border-bottom:1px solid var(--surface-2);cursor:default}
    .fm-row:last-child{border-bottom:none} .fm-row:hover{background:rgba(120,180,255,.06)}
    .fm-ico{flex:none} .fm-name{flex:1;color:var(--text);font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .fm-row.is-dir .fm-ico,.fm-row.is-dir .fm-name{cursor:pointer}
    .fm-row.fm-target{box-shadow:inset 3px 0 0 var(--link-ink);background:rgba(120,180,255,.10);animation:fmFlash 1.7s ease}
    @keyframes fmFlash{0%,45%{background:rgba(120,180,255,.42)}100%{background:rgba(120,180,255,.10)}}
    .fm-size{color:var(--text3);font-size:13px;min-width:60px;text-align:right}
    .fm-row-act{display:flex;gap:5px;opacity:.6;transition:.15s} .fm-row:hover .fm-row-act,.fm-row:focus-within .fm-row-act{opacity:1}
    @media(hover:none){.fm-row-act{opacity:1}}
    .fm-row-act button{background:var(--surface-2);border:1px solid var(--hairline);color:var(--text3);cursor:pointer;font-size:13px;padding:3px 9px;border-radius:6px;white-space:nowrap} .fm-row-act button:hover{color:var(--text-hi);border-color:rgba(120,180,255,.5)}
    .fm-row-act button.danger:hover{color:var(--red);border-color:rgba(255,120,120,.5)}
    /* Mở file trong trang Tệp tin: trình sửa DÍNH vào đúng khung của trang, không popup nữa.
       Cùng một node #noteEditor mà trang Trò chuyện vẫn mượn - một trình sửa, một trải nghiệm. */
    .fm-edit{display:none;position:relative;min-height:0}
    .fm-page.edit-on{display:flex;flex-direction:column;height:100%}
    .fm-page.edit-on>.fm-browse{display:none}
    .fm-page.edit-on>.fm-edit{display:flex;flex:1 1 auto}
    .fm-edit>.note-editor:not(.ne-full){position:static;inset:auto;z-index:auto;flex:1 1 auto;min-height:0;border:1px solid var(--hairline);border-radius:12px;overflow:hidden}
    .fm-miss{margin-bottom:12px;padding:11px 13px;border:1px solid rgba(224,160,74,.45);border-radius:10px;background:rgba(224,160,74,.08);color:var(--warn-ink);font-size:13px;line-height:1.55}
    .fm-miss b{color:var(--text)}
    .fm-miss-hits{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
    .fm-miss-hits button{background:var(--surface-2);border:1px solid var(--hairline);color:var(--text2);cursor:pointer;font-size:12.5px;padding:4px 9px;border-radius:6px}
    .fm-miss-hits button:hover{color:var(--text-hi);border-color:var(--link-ink)}
    .fm-fix{margin-bottom:12px;padding:12px 14px;border:1px solid rgba(224,160,74,.45);border-radius:10px;background:rgba(224,160,74,.08);color:var(--text2);font-size:13px;line-height:1.6}
    .fm-fix.xong{border-color:rgba(63,220,134,.45);background:rgba(63,220,134,.08)}
    .fm-fix b{color:var(--text)}
    .fm-fix code{background:var(--surface-2);border-radius:4px;padding:1px 5px;font-size:12px}
    .fm-fix-list{margin:9px 0 2px;max-height:190px;overflow:auto;border:1px solid var(--hairline);border-radius:8px}
    .fm-fix-row{display:flex;align-items:center;gap:8px;padding:5px 10px;border-bottom:1px solid var(--surface-2);font-size:12.5px;color:var(--text3)}
    .fm-fix-row:last-child{border-bottom:none}
    .fm-fix-row span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text2)}
    .fm-fix-row em{flex:none;font-style:normal;font-size:11.5px;opacity:.8}
    .fm-fix-act{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
    @media(max-width:700px){.fm-fix-row em{display:none}}
    .si-grid{display:flex;flex-direction:column;gap:14px;max-width:640px}
    .si-field label{display:block;font-size:14px;color:var(--text3);margin-bottom:5px}
    .si-field select,.si-field input,.si-field textarea{width:100%;padding:8px 10px;border-radius:8px;border:1px solid var(--hairline);background:var(--field-bg);color:var(--text);font-size:15px;outline:none}
    .si-field textarea{min-height:80px;resize:vertical;font-family:inherit}
    .si-row{display:flex;gap:10px;flex-wrap:wrap}
    .si-chip{padding:7px 14px;border-radius:20px;border:1px solid var(--hairline);background:var(--surface-2);color:var(--text);cursor:pointer;font-size:14px}
    .si-chip.sel{border-color:var(--accent);background:rgba(255,138,60,.15);color:var(--accent-ink)}
    .si-level-note{flex-basis:100%;margin-top:6px;font-size:14px;line-height:1.45;color:var(--text2)}
    .si-level-note.is-full{color:var(--warn-ink, var(--text))}
    @media (pointer:coarse){.si-level-note{font-size:16px}}
    .si-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:4px}
    .si-status{margin-top:16px;padding:12px 14px;border-radius:10px;background:var(--surface-1);border:1px solid rgba(255,255,255,.07);font-size:15px;color:var(--text)}
    .si-log{margin-top:16px} .si-log .le{padding:10px 12px;border-left:2px solid rgba(120,180,255,.4);background:rgba(255,255,255,.02);margin-bottom:8px;border-radius:0 8px 8px 0;font-size:14px;white-space:pre-wrap;color:var(--text2)}
    .kn-health{display:grid;grid-template-columns:repeat(4,minmax(130px,1fr));gap:10px;margin:16px 0}
    .kn-kpi{padding:13px 14px;border:1px solid var(--hairline);border-radius:11px;background:var(--surface-1)}
    .kn-kpi b{display:block;font-size:22px;color:var(--text);margin-top:4px}.kn-kpi span{font-size:12px;color:var(--text3)}
    /* MỘT cột. Trước đây là lưới 2 cột, và nó chống lại chính thứ nó bày ra: khu Cần bạn xử
       lý nằm cột phải bị bóp còn ~1/3 bề ngang, nên mỗi việc kẹt phải cuộn trong một ô hẹp để
       đọc hết lý do - trong khi hai khu bên trái thường trống trơn. Xếp dọc thì mọi khu đều
       được cả bề ngang, và thứ tự đọc đúng thứ tự cần làm. */
    .kn-layout{display:flex;flex-direction:column;gap:14px;align-items:stretch}
    .kn-panel{border:1px solid var(--hairline);border-radius:12px;background:rgba(255,255,255,.018);overflow:hidden}
    .kn-panel-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 14px;border-bottom:1px solid rgba(255,255,255,.07)}
    .kn-panel-head b{font-size:14px;color:var(--text)}.kn-panel-head span{font-size:12px;color:var(--text3)}
    .kn-panel-head .kn-head-right{display:flex;align-items:center;gap:10px}
    .kn-wipe{background:none;border:none;padding:2px 4px;font:inherit;font-size:12px;color:var(--text3);
      cursor:pointer;border-radius:6px;text-decoration:underline;text-underline-offset:2px}
    .kn-wipe:hover{color:var(--red)}.kn-wipe[disabled]{opacity:.45;cursor:default;text-decoration:none}
    .kn-list{max-height:440px;overflow:auto}.kn-empty{padding:22px;text-align:center;color:var(--text3);font-size:13px}
    .kn-task{padding:12px 14px;border-bottom:1px solid rgba(255,255,255,.055);cursor:pointer;transition:.15s}
    .kn-task:last-child{border-bottom:none}.kn-task:hover{background:rgba(127,176,255,.055)}
    .kn-task-top{display:flex;gap:9px;align-items:flex-start}.kn-task-title{flex:1;color:var(--text);font-size:14px;font-weight:600;line-height:1.35}
    .kn-pill{flex:none;border-radius:99px;padding:2px 7px;font-size:10px;border:1px solid var(--hairline);color:var(--text3)}
    .kn-task-meta{display:flex;gap:7px;flex-wrap:wrap;margin-top:5px;color:var(--text3);font-size:11px}
    .kn-ask{margin-top:8px;padding:9px 10px;border:1px solid rgba(127,176,255,.35);border-radius:10px;background:rgba(127,176,255,.06);cursor:default}
    .kn-ask-q{color:var(--text);font-size:14px;line-height:1.45;white-space:pre-wrap}
    .kn-ask-row{display:flex;gap:6px;align-items:flex-end;margin-top:8px}
    .kn-ask-input{flex:1;min-width:0;resize:vertical;min-height:40px;padding:8px 10px;border-radius:8px;border:1px solid var(--hairline);background:var(--surface-1);color:var(--text);font:inherit;font-size:16px;line-height:1.4}
    .kn-ask-send{flex:none;padding:9px 12px;border-radius:8px;border:1px solid var(--link-ink);background:rgba(127,176,255,.14);color:var(--text-hi);font-size:14px;cursor:pointer}
    .kn-ask-send[disabled]{opacity:.5;cursor:default}
    .kn-qa{padding:8px 0;border-bottom:1px solid var(--surface-2)}.kn-qa b{color:var(--text)}
    .kn-badge{border-radius:99px;padding:1px 7px;border:1px solid var(--hairline);color:var(--text2)}
    .kn-badge.ok{border-color:rgba(63,220,134,.45);color:var(--green)}.kn-badge.warn{border-color:rgba(224,160,74,.5);color:var(--warn-ink)}
    .kn-hint{margin:0 0 12px;padding:11px 13px;border:1px solid rgba(127,176,255,.35);border-radius:10px;background:rgba(127,176,255,.06);color:var(--text);font-size:14px;line-height:1.5}
    .kn-more{display:block;margin:6px auto 10px;background:none;border:none;padding:4px 8px;font:inherit;font-size:13px;color:var(--link-ink);cursor:pointer;text-decoration:underline;text-underline-offset:2px}.kn-more[hidden]{display:none}
    .kn-follow-note{margin-top:6px;font-size:13px}
    .kn-task-calm{color:var(--text2);font-size:13px}.kn-tech{margin-top:8px;font-size:12px}.kn-tech summary{cursor:pointer;color:var(--text3)}
    .kn-task-result{margin-top:6px;color:var(--text3);font-size:12px;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    .kn-actions{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.kn-actions button{padding:3px 8px;border-radius:6px;border:1px solid var(--hairline);background:var(--surface-1);color:var(--text2);font-size:11px;cursor:pointer}.kn-actions button:hover{border-color:var(--link-ink);color:var(--text-hi)}.kn-actions button.danger{color:var(--red)}.kn-actions button.danger:hover{border-color:var(--red);color:var(--red)}
    .kn-dot{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:6px}.kn-dot.live{background:var(--green);box-shadow:0 0 0 4px rgba(63,220,134,.12)}.kn-dot.off{background:var(--text3)}
    .kn-drawer-backdrop{position:fixed;z-index:10000;inset:0;background:rgba(3,7,16,.58);backdrop-filter:blur(2px);opacity:0;pointer-events:none;transition:opacity .2s}.kn-drawer-backdrop.open{opacity:1;pointer-events:auto}
    .kn-drawer{position:fixed;z-index:10001;top:0;right:0;width:min(520px,94vw);height:100vh;height:100dvh;background:var(--bg2);border-left:1px solid rgba(127,176,255,.25);box-shadow:-20px 0 60px rgba(0,0,0,.45);transform:translateX(105%);transition:transform .2s;display:flex;flex-direction:column}
    .kn-drawer.open{transform:translateX(0)}.kn-drawer-head{position:sticky;top:0;z-index:2;padding:12px 12px 12px 17px;border-bottom:1px solid var(--hairline);background:var(--bg2);display:flex;align-items:center;gap:10px}.kn-drawer-head b{flex:1;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.kn-drawer-head button{width:36px;height:36px;display:grid;place-items:center;background:rgba(255,255,255,.035);border:1px solid var(--hairline);border-radius:8px;color:var(--text2);font-size:22px;line-height:1;cursor:pointer}.kn-drawer-head button:hover{border-color:var(--link-ink);color:var(--text-hi)}
    .kn-drawer-body{padding:16px 17px;overflow:auto;color:var(--text2);font-size:13px;line-height:1.5}.kn-detail-block{margin-top:16px}.kn-detail-block h4{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--text3);margin:0 0 7px}.kn-event{padding:8px 0;border-bottom:1px solid var(--surface-2)}
    @media(max-width:850px){.fm-search-tools{align-items:stretch}.fm-search{flex-basis:100%;max-width:none}.fm-search-meta{width:100%;min-width:0}.fm-search-kind{display:none}.kn-health{grid-template-columns:repeat(2,1fr)}.kn-list{max-height:none}}`;
		const stat = document.createElement('style');
		stat.textContent = style;
		document.head.appendChild(stat);
	}

	function _fmRoiTrang() {
		_neHideLocationSide();
		document.body.classList.remove('on-files');
		_fmSauKhiDong = null;
		_returnNoteEditor();
	}

	async function renderFiles(el) {
		_injectExtraCss();
		let cur = '';
		if (document.getElementById('fmEdit')) _fmRoiTrang();
		document.body.classList.add('on-files');
		_pageLeave = _fmRoiTrang;
		el.innerHTML = `<div class="fm-page">
      <div class="cview-section fm-browse"> <div class="fm-search-tools"> <div class="vault-search fm-search"> <span class="vs-ico">${ic('search')}</span>
          <input id="fmSearch" type="search" placeholder="${window.t('cs.fm_search_ph')}" spellcheck="false" autocomplete="off">
          <button class="vs-clear" id="fmSearchClear" title="${window.t('cs.fm_search_clear')}" hidden>${X_ICON}</button>
        </div> <div class="vault-modes fm-search-modes" aria-label="${window.t('cs.fm_search_scope')}">
          <button class="vs-chip active" id="fmSearchName" data-mode="name" title="${window.t('cs.fm_search_by_name')}">${window.t('vault.mode_name')}</button>
          <button class="vs-chip" id="fmSearchContent" data-mode="content" title="${window.t('cs.fm_search_in_content')}">${window.t('vault.mode_content')}</button>
        </div> <div class="fm-search-meta" id="fmSearchMeta">${window.t('cs.fm_meta_all')}</div>
      </div> <div class="fm-bar"> <div class="fm-crumb" id="fmCrumb"></div> <div class="fm-actions"> <button class="s-btn-ghost" id="fmUp">↑ ${window.t('cs.fm_up')}</button>
          <button class="s-btn-ghost" id="fmHome" title="${window.t('cs.fm_home_title')}">${ic('house')} ${esc(window.t('cs.fm_home_btn'))}</button>
          <button class="s-btn-ghost" id="fmNewDir">+ ${window.t('cs.fm_new_dir')}</button>
          <button class="s-btn-ghost" id="fmNewFile">+ File</button> <label class="s-btn-ghost fm-uplabel">⤒ ${window.t('cs.fm_upload')}<input type="file" id="fmUpload" hidden multiple></label>
          <button class="s-btn-ghost" id="fmZipCur" title="${window.t('cs.fm_zip_title')}">⤓ ${window.t('cs.fm_zip_btn')}</button>
          <button class="s-btn-ghost" id="fmRefresh">↻</button>
        </div> </div> <div id="fmFix"></div> <div id="fmMiss"></div> <div id="fmList" class="fm-list"><div class="pg-loading">${esc(window.t('common.loading'))}</div></div>
      </div> <div class="fm-edit" id="fmEdit"></div> </div>`;
		const listEl = el.querySelector('#fmList'),
			crumbNode = el.querySelector('#fmCrumb');
		const searchBox = el.querySelector('#fmSearch'),
			clearSearch = el.querySelector('#fmSearchClear');
		const searchInfo = el.querySelector('#fmSearchMeta'),
			missEl = el.querySelector('#fmMiss');
		const fixEl = el.querySelector('#fmFix');
		const TEXT_EDIT_EXTS = VT_TEXT_EXTS; // một danh sách duy nhất với trình sửa - hai bản sao là hai luật lệch nhau
		const IMG_EXTS = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico']; // .svg = sửa text
		const rawUrl = (relPath, download) =>
			`/files/raw?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(relPath)}${download ? '&dl=1' : ''}`;
		let findMode = 'name',
			searchDelay = null,
			searchRun = 0;
		let homeRel = ''; // tiền tố nhà brain (server trả trong /files/list) - để cắt cho gọn khi hiện đường dẫn

		function resetSearchUi() {
			if (searchDelay) clearTimeout(searchDelay);
			searchDelay = null;
			searchRun++;
			searchBox.value = '';
			clearSearch.hidden = true;
			searchInfo.textContent =
				findMode === 'content' ? window.t('cs.fm_meta_scan') : window.t('cs.fm_meta_all');
		}

		let upTarget = null;
		async function load(pth) {
			resetSearchUi();
			missEl.innerHTML = '';
			listEl.innerHTML = `<div class="pg-loading">${esc(window.t('common.loading'))}</div>`;
			const queryParams =
				pth === undefined || pth === null ? '' : `&path=${encodeURIComponent(pth)}`;
			let res, data;
			try {
				res = await fetch(`/files/list?brain=${encodeURIComponent(fbrain())}${queryParams}`);
				data = await res.json().catch(() => ({}));
			} catch (err) {
				listEl.innerHTML = `<div class="empty" style="padding:20px;color:var(--red)">${window.t('cs.fm_conn_err')} ${esc(err.message)}</div>`;
				return null;
			}
			if (!res.ok || data.error) {
				const message =
					data.error ||
					(res.status === 404
						? window.t('cs.fm_err_404')
						: res.status === 401
							? window.t('cs.fm_err_401')
							: window.t('cs.fm_err_server', { ma: res.status }));
				listEl.innerHTML = `<div class="empty" style="padding:20px;color:var(--red)">${WARN_ICON} ${esc(message)}</div>`;
				const back = String(pth || '');
				if (res.status === 400 && back.includes('/')) {
					const label = back.split('/').pop();
					const d2 = await load(back.slice(0, back.lastIndexOf('/')));
					if (d2) revealFile(label);
					return d2;
				}
				return null;
			}
			cur = data.path || '';
			upTarget = data.parent;
			homeRel = data.home || homeRel;
			const upButton = el.querySelector('#fmUp');
			if (upButton)
				upButton.style.display = upTarget === null || upTarget === undefined ? 'none' : '';
			crumb(data.root);
			const list = data.items || [];
			if (!list.length)
				listEl.innerHTML = `<div class="empty" style="padding:20px;text-align:center;color:var(--text3)">${window.t('cs.fm_empty_dir')}</div>`;
			else {
				listEl.innerHTML = '';
				list.forEach((entry) => listEl.appendChild(row(entry)));
			}
			if (data.missing) khongThayFile(data.missing, data.home);
			return data;
		}
		const trongBrain = (entry, homeDir) => {
			const hh = String(homeDir || '').replace(/\/+$/, '');
			const str = String(entry || '');
			return hh && str.indexOf(hh + '/') === 0 ? str.slice(hh.length + 1) : str;
		};
		async function khongThayFile(absent, homeDir) {
			const label = String(absent).split('/').pop() || absent;
			missEl.innerHTML = `<div class="fm-miss">${WARN_ICON} ${window.t('cs.fm_miss_a')} <b>${esc(trongBrain(absent, homeDir))}</b> ${window.t('cs.fm_miss_b')}
        <span id="fmMissWait">${window.t('cs.fm_miss_wait')}</span>
        <div class="fm-miss-hits" id="fmMissHits"></div></div>`;
			let list = [];
			try {
				const resp = await fetch(
					`/files/search?brain=${encodeURIComponent(fbrain())}&q=${encodeURIComponent(label)}&mode=name&limit=8`,
				);
				list = ((await resp.json()) || {}).items || [];
			} catch {}
			const pause = missEl.querySelector('#fmMissWait'),
				matches = missEl.querySelector('#fmMissHits');
			if (!pause || !matches) return;
			if (!list.length) {
				pause.textContent = window.t('cs.fm_miss_none');
				return;
			}
			pause.textContent =
				list.length === 1 ? window.t('cs.fm_miss_one') : window.t('cs.fm_miss_many');
			list.forEach((entry) => {
				const btn = document.createElement('button');
				btn.innerHTML = `${_fileIcon(entry.ext || '')} ${esc(trongBrain(entry.path, homeDir) || entry.name)}`;
				btn.onclick = () =>
					moTrongTrang(entry.path, { name: entry.name, ext: entry.ext || '', type: 'file' });
				matches.appendChild(btn);
			});
		}
		async function soiMdHong() {
			let list = [];
			try {
				const resp = await fetch(`/files/md-hong?brain=${encodeURIComponent(fbrain())}`);
				if (!resp.ok) return; // server cũ chưa có -> im lặng
				list = ((await resp.json()) || {}).items || [];
			} catch {
				return;
			}
			if (!list.length || !fixEl.isConnected) return;
			veBangSua(list);
		}
		function veBangSua(list) {
			const count = list.length;
			fixEl.innerHTML = `<div class="fm-fix">${WARN_ICON}
        <b>${window.t('cs.fm_fix_head', { so: count })}</b>${infoBtn()}
        ${infoBody(`${window.t('cs.fm_fix_why_a')} <code>---</code> ${window.t('cs.fm_fix_why_b')}
        <code>* * *</code> ${window.t('cs.fm_fix_why_c')}`)}
        <div class="fm-fix-list" id="fmFixList"></div> <div class="fm-fix-act"> <button class="s-btn" id="fmFixGo">${window.t('cs.fm_fix_go', { so: count })}</button>
          <button class="s-btn-ghost" id="fmFixNo">${window.t('cs.fm_fix_later')}</button>
        </div></div>`;
			const dataset = fixEl.querySelector('#fmFixList');
			list.slice(0, 12).forEach((entry) => {
				const data = document.createElement('div');
				data.className = 'fm-fix-row';
				data.innerHTML = `${_fileIcon('.md')} <span>${esc(trongBrain(entry.path, homeRel))}</span><em>${esc(entry.mo_ta || '')}</em>`;
				dataset.appendChild(data);
			});
			if (count > 12) {
				const data = document.createElement('div');
				data.className = 'fm-fix-row';
				data.textContent = window.t('cs.fm_fix_more', { so: count - 12 });
				dataset.appendChild(data);
			}
			fixEl.querySelector('#fmFixNo').onclick = () => {
				fixEl.innerHTML = '';
			};
			fixEl.querySelector('#fmFixGo').onclick = async (evt) => {
				const btn = evt.currentTarget;
				btn.disabled = true;
				btn.textContent = window.t('cs.fm_fixing');
				let data = {};
				try {
					const form = new FormData();
					form.append('brain', fbrain());
					form.append('paths', JSON.stringify(list.map((val) => val.path)));
					data = await (await fetch('/files/md-hong/sua', { method: 'POST', body: form })).json();
				} catch (err) {
					data = { error: err.message };
				}
				const finished = (data.da_sua || []).length,
					broken = (data.loi || []).length;
				fixEl.innerHTML = `<div class="fm-fix${broken || data.error ? '' : ' xong'}">${broken || data.error ? WARN_ICON : CHECK_ICON}
          ${
						data.error
							? `${window.t('cs.fm_fix_err')} ${esc(data.error)}`
							: `${window.t('cs.fm_fix_done_a')} <b>${finished} file</b>.${broken ? ` ${window.t('cs.fm_fix_done_b')} <b>${broken} file</b> ${window.t('cs.fm_fix_done_c')}` : ' ' + window.t('cs.fm_fix_done_d')}`
					}
        </div>`;
				if (finished) load(cur);
			};
		}
		function crumb(rootName) {
			const pieces = cur ? cur.split('/') : [];
			let account = '';
			let markup = `<a data-p="">${ic('house')} ${esc(rootName || 'brain')}</a>`;
			pieces.forEach((entry) => {
				account = account ? account + '/' + entry : entry;
				markup += ` / <a data-p="${esc(account)}">${esc(entry)}</a>`;
			});
			crumbNode.innerHTML = markup;
			crumbNode
				.querySelectorAll('a')
				.forEach((anchor) => (anchor.onclick = () => load(anchor.dataset.p)));
		}
		function setSearchMode(kind) {
			if (searchDelay) clearTimeout(searchDelay);
			searchDelay = null;
			findMode = kind === 'content' ? 'content' : 'name';
			el.querySelector('#fmSearchName').classList.toggle('active', findMode === 'name');
			el.querySelector('#fmSearchContent').classList.toggle('active', findMode === 'content');
			searchBox.placeholder =
				findMode === 'content' ? window.t('cs.fm_ph_content') : window.t('cs.fm_ph_name');
			if (searchBox.value.trim()) runSearch();
			else
				searchInfo.textContent =
					findMode === 'content' ? window.t('cs.fm_meta_scan') : window.t('cs.fm_meta_all');
			searchBox.focus();
		}
		async function runSearch() {
			searchDelay = null;
			const query = searchBox.value.trim();
			clearSearch.hidden = !query;
			if (!query) {
				await load(cur);
				return;
			}
			if (findMode === 'content' && query.length < 2) {
				searchRun++;
				listEl.innerHTML = `<div class="empty" style="padding:20px;text-align:center;color:var(--text3)">${window.t('cs.fm_min2')}</div>`;
				searchInfo.textContent = window.t('cs.fm_min2_meta');
				return;
			}
			const sequence = ++searchRun;
			listEl.innerHTML = `<div class="empty" style="padding:20px;text-align:center;color:var(--text3)">${window.t('cs.fm_searching')}</div>`;
			searchInfo.textContent =
				findMode === 'content' ? window.t('cs.fm_scanning') : window.t('cs.fm_by_name');
			let res, data;
			try {
				res = await fetch(
					`/files/search?brain=${encodeURIComponent(fbrain())}&q=${encodeURIComponent(query)}&mode=${findMode}&limit=100`,
				);
				data = await res.json().catch(() => ({}));
			} catch (err) {
				if (sequence !== searchRun) return;
				listEl.innerHTML = `<div class="empty" style="padding:20px;color:var(--red)">${window.t('cs.fm_search_err')} ${esc(err.message)}</div>`;
				searchInfo.textContent = window.t('cs.fm_search_failed');
				return;
			}
			if (sequence !== searchRun) return;
			if (!res.ok || data.error) {
				listEl.innerHTML = `<div class="empty" style="padding:20px;color:var(--red)">${WARN_ICON} ${esc(data.error || window.t('cs.fm_search_cant'))}</div>`;
				searchInfo.textContent = window.t('cs.fm_search_failed');
				return;
			}
			const list = data.items || [];
			searchInfo.textContent = window.t('cs.fm_results', {
				so: list.length,
				kieu: findMode === 'content' ? window.t('cs.fm_kind_content') : window.t('cs.fm_kind_name'),
			});
			if (!list.length) {
				listEl.innerHTML = `<div class="empty" style="padding:24px;text-align:center;color:var(--text3)">${window.t('cs.fm_no_match', { q: esc(query) })}</div>`;
				return;
			}
			listEl.innerHTML = '';
			list.forEach((entry) => listEl.appendChild(searchRow(entry)));
		}
		function searchRow(entry) {
			const block = document.createElement('div');
			block.className = 'fm-row fm-search-row';
			const dest = { name: entry.name, ext: entry.ext || '', type: 'file', size: 0 };
			const canEdit = TEXT_EDIT_EXTS.includes(dest.ext);
			const canView = IMG_EXTS.includes(dest.ext) || dest.ext === '.pdf';
			const hit =
				entry.match === 'content'
					? `${window.t('cs.fm_in_content')}${entry.line ? ' · ' + window.t('cs.fm_line', { so: entry.line }) : ''}`
					: window.t('cs.fm_match_name');
			block.innerHTML = `<span class="fm-ico">${_fileIcon(dest.ext)}</span>
        <span class="fm-search-main"> <span class="fm-search-name">${esc(entry.name)}</span>
          <span class="fm-search-path">${esc(entry.path || '')}</span>
          ${entry.snippet ? `<span class="fm-search-snip">${esc(entry.snippet)}</span>` : ''}
        </span> <span class="fm-search-kind">${esc(hit)}</span>
        <span class="fm-row-act"><button data-act="open">${window.t('cs.fm_open')}</button><button data-act="dl" title="${window.t('cs.fm_dl_title')}">⤓ ${window.t('cs.fm_dl')}</button><button data-act="loc">${window.t('cs.fm_loc')}</button></span>`;
			const showHit = () => {
				if (canEdit || canView) moTrongTrang(entry.path, dest);
				else window.open(rawUrl(entry.path), '_blank');
			};
			block.querySelector('.fm-search-main').onclick = showHit;
			block.querySelector('.fm-ico').onclick = showHit;
			block.querySelector('[data-act="open"]').onclick = (ev) => {
				ev.stopPropagation();
				showHit();
			};
			block.querySelector('[data-act="dl"]').onclick = (ev) => {
				ev.stopPropagation();
				_dlFile(entry.path);
			};
			block.querySelector('[data-act="loc"]').onclick = async (ev) => {
				ev.stopPropagation();
				const pieces = String(entry.path || '').split('/');
				const label = pieces.pop() || entry.name;
				await load(pieces.join('/'));
				revealFile(label);
			};
			return block;
		}
		function row(entry) {
			const block = document.createElement('div');
			block.className = 'fm-row' + (entry.type === 'dir' ? ' is-dir' : '');
			const relPath = cur ? cur + '/' + entry.name : entry.name;
			const canEdit = entry.type === 'file' && TEXT_EDIT_EXTS.includes(entry.ext);
			const canView =
				entry.type === 'file' && (IMG_EXTS.includes(entry.ext) || entry.ext === '.pdf');
			let actions = '';
			if (canEdit)
				actions += `<button data-act="edit" title="${window.t('cs.fm_edit_title')}">${window.t('common.edit')}</button>`;
			else if (canView)
				actions += `<button data-act="view" title="${window.t('cs.fm_view_title')}">${window.t('cs.fm_view')}</button>`;
			else if (entry.type === 'file')
				actions += `<button data-act="open" title="${window.t('cs.fm_open_tab_title')}">${window.t('cs.fm_open')}</button>`;
			actions += `<button data-act="ren" title="${window.t('cs.fm_rename_title')}">${window.t('cs.fm_rename')}</button>`;
			actions +=
				entry.type === 'dir'
					? `<button data-act="zip" title="${window.t('cs.fm_zipfolder_title')}">⤓ Zip</button>`
					: `<button data-act="dl" title="${window.t('cs.fm_dl_title')}">⤓ ${window.t('cs.fm_dl')}</button>`;
			actions += `<button data-act="del" class="danger" title="${window.t('common.delete')}">${window.t('common.delete')}</button>`;
			block.innerHTML = `<span class="fm-ico">${entry.type === 'dir' ? ic('folder') : _fileIcon(entry.ext)}</span>
        <span class="fm-name">${esc(entry.name)}</span>
        <span class="fm-size">${entry.type === 'dir' ? '' : _humanSize(entry.size)}</span>
        <span class="fm-row-act">${actions}</span>`;
			const nameGo =
				entry.type === 'dir'
					? () => load(relPath)
					: canEdit || canView
						? () => moTrongTrang(relPath, entry)
						: () => window.open(rawUrl(relPath), '_blank');
			block.querySelector('.fm-name').onclick = nameGo;
			block.querySelector('.fm-ico').onclick = nameGo;
			block.querySelectorAll('[data-act]').forEach(
				(btn) =>
					(btn.onclick = (ev) => {
						ev.stopPropagation();
						const anchor = btn.dataset.act;
						if (anchor === 'edit' || anchor === 'view') moTrongTrang(relPath, entry);
						else if (anchor === 'open') window.open(rawUrl(relPath), '_blank');
						else if (anchor === 'dl') _dlFile(relPath);
						else if (anchor === 'zip') _dlFolder(relPath, entry.name);
						else if (anchor === 'ren') doRename(relPath, entry.name);
						else if (anchor === 'del') doDelete(relPath, entry.name);
					}),
			);
			return block;
		}
		function moTrongTrang(relPath, entry) {
			const spot = el.querySelector('#fmEdit');
			if (!spot) {
				window.open(rawUrl(relPath), '_blank');
				return;
			}
			const label = (entry && entry.name) || String(relPath).split('/').pop();
			const suffix =
				(entry && entry.ext) ||
				(label.includes('.') ? '.' + label.split('.').pop().toLowerCase() : '');
			_fmSauKhiDong = () => {
				load(cur);
			}; // đóng trình sửa → danh sách khớp lại (file có thể vừa đổi tên/xoá)
			_borrowNoteEditor(spot);
			openNote(relPath, { name: label, ext: suffix, type: 'file' });
		}
		async function doRename(relPath, oldName) {
			const finished = await _askFileName(
				{
					title: window.t('cs.fm_rename_title'),
					value: oldName,
					saveLabel: window.t('cs.fm_rename_do'),
				},
				(num) => {
					const form = new FormData();
					form.append('brain', fbrain());
					form.append('path', relPath);
					form.append('newname', num);
					return _fileOpError('/files/rename', form);
				},
			);
			if (finished) load(cur);
		}
		async function doDelete(relPath, label) {
			if (!confirm(window.t('cs.fm_del_confirm', { ten: label }))) return;
			const form = new FormData();
			form.append('brain', fbrain());
			form.append('path', relPath);
			await fetch('/files/delete', { method: 'POST', body: form });
			load(cur);
		}
		searchBox.oninput = () => {
			clearSearch.hidden = !searchBox.value;
			if (searchDelay) clearTimeout(searchDelay);
			searchDelay = setTimeout(runSearch, 260);
		};
		searchBox.onkeydown = (ev) => {
			if (ev.key === 'Enter') {
				ev.preventDefault();
				if (searchDelay) clearTimeout(searchDelay);
				runSearch();
			} else if (ev.key === 'Escape' && searchBox.value) {
				ev.stopPropagation();
				load(cur);
			}
		};
		clearSearch.onclick = () => load(cur);
		el.querySelector('#fmSearchName').onclick = () => setSearchMode('name');
		el.querySelector('#fmSearchContent').onclick = () => setSearchMode('content');
		el.querySelector('#fmUp').onclick = () => {
			if (upTarget !== null && upTarget !== undefined) load(upTarget);
		};
		el.querySelector('#fmHome').onclick = () => load(undefined); // undefined = về brain (điểm vào mặc định)
		el.querySelector('#fmRefresh').onclick = () => load(cur);
		el.querySelector('#fmZipCur').onclick = () => _dlFolder(cur, cur.split('/').pop() || 'brain');
		el.querySelector('#fmNewDir').onclick = async () => {
			const finished = await _askFileName(
				{ title: window.t('cs.fm_new_dir_title'), saveLabel: window.t('cs.fm_create_do') },
				(count) => {
					const form = new FormData();
					form.append('brain', fbrain());
					form.append('path', cur);
					form.append('name', count);
					return _fileOpError('/files/mkdir', form);
				},
			);
			if (finished) load(cur);
		};
		el.querySelector('#fmNewFile').onclick = async () => {
			const finished = await _askFileName(
				{
					title: window.t('cs.fm_new_file_title'),
					placeholder: window.t('cs.fm_new_file_ph'),
					saveLabel: window.t('cs.fm_create_do'),
				},
				(count) => _fileOpError('/files/write', _newFileForm((cur ? cur + '/' : '') + count)),
			);
			if (finished) load(cur);
		};
		el.querySelector('#fmUpload').onchange = async (ev) => {
			for (const file of ev.target.files) {
				const form = new FormData();
				form.append('file', file);
				form.append('brain', fbrain());
				form.append('path', cur);
				await fetch('/files/upload', { method: 'POST', body: form });
			}
			load(cur);
		};
		function revealFile(label) {
			let match = null;
			listEl.querySelectorAll('.fm-row').forEach((resp) => {
				resp.classList.remove('fm-target');
				const nm = resp.querySelector('.fm-name');
				if (nm && nm.textContent === label) match = resp;
			});
			if (!match) return;
			match.classList.add('fm-target');
			try {
				match.scrollIntoView({ block: 'center', behavior: 'smooth' });
			} catch {}
		}
		async function showVaultTarget(dirInBrain, fname) {
			let homeDir = '';
			try {
				const info = await (
					await fetch(`/files/list?brain=${encodeURIComponent(fbrain())}`)
				).json();
				homeDir = info.home || '';
			} catch {}
			const whole = dirInBrain
				? homeDir
					? homeDir + '/' + dirInBrain
					: dirInBrain
				: homeDir || undefined;
			const data = await load(whole);
			if (data && data.focus) {
				revealFile(data.focus);
				moTrongTrang(cur ? cur + '/' + data.focus : data.focus, { name: data.focus });
				return;
			}
			if (!fname) return;
			revealFile(fname);
			if (!listEl.querySelector('.fm-row.fm-target'))
				khongThayFile(dirInBrain ? dirInBrain + '/' + fname : fname);
		}
		const pending = _fmPending;
		_fmPending = null;
		if (pending) showVaultTarget(pending.dir, pending.file);
		else load(); // undefined → điểm vào mặc định = brain (dù trần duyệt có thể là cả ổ đĩa)
		soiMdHong(); // chạy nền: im lặng nếu không có file nào hỏng
	}

	let _plView = 'all';
	let _ctTimer = null;
	function _injectPluginCss() {
		if (document.getElementById('pl-css')) return;
		const style = `
    .pl-root{position:relative;font-size:16px} .pl-root .ic{width:18px;height:18px;flex:none} .pl-desk{display:grid;grid-template-columns:240px minmax(0,1fr);gap:24px;align-items:start} .pl-side{position:sticky;top:0;display:flex;flex-direction:column;gap:2px;padding-bottom:12px} .pl-title{font-size:22px;font-weight:700;margin:4px 10px 10px} .pl-li{display:flex;align-items:center;gap:10px;width:100%;min-height:40px;padding:0 10px;border:0;border-radius:10px;background:none;color:var(--text);font:inherit;font-size:16px;text-align:left;cursor:pointer} .pl-li:hover{background:var(--surface-2)} .pl-li[aria-current="true"]{background:var(--surface-3);font-weight:600} .pl-li .ic{color:var(--text3)} .pl-li[aria-current="true"] .ic{color:var(--accent)} .pl-li.err,.pl-li.err .ic{color:var(--red)} .pl-lbl{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .pl-n{color:var(--text3);font-size:14px;font-variant-numeric:tabular-nums} .pl-sec{margin:16px 10px 6px;font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--text3)} .pl-sfoot{margin-top:14px;padding-top:12px;border-top:1px solid var(--hairline)} .pl-main{min-width:0;padding-bottom:calc(96px + env(safe-area-inset-bottom,0px))} .pl-top{position:sticky;top:-24px;z-index:3;margin-top:-24px;padding:24px 0 12px;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)} .pl-head{display:flex;align-items:center;gap:10px;margin-bottom:12px} .pl-head h2{flex:1;min-width:0;margin:0;font-size:21px} .pl-head h2 small{margin-left:8px;color:var(--text3);font-weight:500;font-size:16px;font-variant-numeric:tabular-nums} .pl-search{display:flex;align-items:center;gap:10px;padding:0 8px 0 14px;border:1px solid var(--hairline);border-radius:12px;background:var(--surface-1);color:var(--text3)} .pl-search:focus-within{border-color:var(--accent-line)} .pl-search input{flex:1;min-width:0;min-height:44px;border:0;outline:0;background:none;color:var(--text);font:inherit;font-size:16px} .pl-search input::-webkit-search-cancel-button{display:none} .pl-clear{flex:none;width:32px;height:32px;border:0;border-radius:8px;background:none;color:var(--text3);cursor:pointer;display:grid;place-items:center} .pl-clear:hover{background:var(--surface-2)} .pl-clear[hidden],.pl-search[hidden]{display:none} .pl-chips{display:none} .pl-btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:40px;padding:0 14px;border-radius:10px;border:1px solid var(--hairline);background:var(--surface-2);color:var(--text);font:inherit;font-weight:600;cursor:pointer;white-space:nowrap;text-decoration:none} .pl-btn:hover{background:var(--surface-3)} .pl-btn.sm{min-height:34px;padding:0 12px;font-size:14.5px} .pl-btn.pri{background:var(--accent-solid);border-color:var(--accent-solid);color:var(--on-accent)} .pl-btn.ghost{background:none} .pl-btn.danger{color:var(--red)} .pl-btn:disabled{opacity:.5;cursor:default} .pl-btn .ic{width:17px;height:17px} .pl-gate{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 12px;padding:10px 12px;border:1px solid var(--warn-line);border-radius:12px;background:var(--warn-wash);color:var(--warn-ink);font-size:15px} .pl-list{background:var(--surface-1);border:1px solid var(--hairline);border-radius:16px;overflow:hidden} .pl-row{display:flex;align-items:center;gap:6px;padding-right:6px;border-bottom:1px solid var(--hairline)} .pl-row:last-child{border-bottom:0} .pl-row:hover{background:var(--surface-1)} .pl-rmain{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px;padding:13px 6px 13px 16px;border:0;background:none;color:var(--text);font:inherit;text-align:left;cursor:pointer} .pl-nm{font-weight:600;font-size:16.5px;overflow-wrap:anywhere} .pl-row.off .pl-nm{color:var(--text3)} .pl-ds{color:var(--text2);font-size:14.5px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden} .pl-ds.two{-webkit-line-clamp:2} .pl-meta{display:flex;flex-wrap:wrap;align-items:center;gap:2px 12px;margin-top:1px;color:var(--text3);font-size:13.5px} .pl-meta > span{display:inline-flex;align-items:center;gap:6px} .pl-dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:none;background:currentColor} .p-readonly{color:var(--green)} .p-safe{color:var(--link-ink)} .p-full{color:var(--accent-ink)} .pl-tag{padding:1px 8px;border-radius:999px;font-weight:600;font-size:12.5px;background:var(--surface-2);color:var(--text2)} .pl-tag.mine{background:var(--accent-wash-2);color:var(--accent-ink)} .pl-tag.pack{background:var(--info-wash);color:var(--link-ink)} .pl-st{padding:1px 8px;border-radius:999px;font-weight:600;font-size:12.5px} .pl-st.warn{background:var(--warn-wash);color:var(--warn-ink)} .pl-st.bad{background:var(--danger-wash);color:var(--red)} .pl-sw{flex:none;display:flex;align-items:center;justify-content:center;width:56px;height:44px;padding:0;border:0;background:transparent;cursor:pointer} .pl-sw:focus-visible{outline:2px solid var(--accent-solid);outline-offset:2px;border-radius:8px} .pl-tr{position:relative;display:block;width:44px;height:26px;border-radius:999px;background:var(--surface-3);transition:background .15s} .pl-kn{position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(28,26,36,.3);transition:left .15s} .pl-sw[aria-checked="true"] .pl-tr{background:var(--accent-solid)} .pl-sw[aria-checked="true"] .pl-kn{left:21px} .pl-sw:disabled{opacity:.5;cursor:wait} .pl-bypack{flex:none;display:inline-flex;align-items:center;gap:2px;min-height:44px;padding:0 6px 0 10px;border:0;border-radius:10px;background:none;color:var(--text3);font:inherit;font-size:14px;cursor:pointer;white-space:nowrap} .pl-bypack:hover{background:var(--surface-2);color:var(--text)} .pl-bypack .ic{width:15px;height:15px} .pl-empty{padding:28px 16px;text-align:center;color:var(--text3)} .pl-empty .pl-btn{margin-top:10px} .pl-fold{display:flex;align-items:center;gap:8px;min-height:44px;margin:16px 4px 4px;border:0;background:none;color:var(--text3);font:inherit;font-size:15px;cursor:pointer} .pl-fold .ic{transition:transform .15s} .pl-fold[aria-expanded="true"] .ic{transform:rotate(90deg)} .pl-intro{margin:2px 4px 14px;max-width:640px;color:var(--text2);font-size:15px} .pl-mrow{display:flex;align-items:center;gap:14px;padding:14px 14px 14px 16px;border-bottom:1px solid var(--hairline)} .pl-mrow:last-child{border-bottom:0} .pl-mic{width:40px;height:40px;flex:none;border-radius:12px;background:var(--surface-2);color:var(--text2);display:grid;place-items:center} .pl-mic .ic{width:20px;height:20px} .pl-mbody{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px} .pl-mbody .pl-nm{display:flex;align-items:center;gap:6px} .pl-mst{display:inline-flex;align-items:center;gap:6px;font-size:13.5px} .pl-mst.ok{color:var(--green)} .pl-mst.busy{color:var(--info-ink)} .pl-mst.none{color:var(--text3)} .pl-why{color:var(--text3);font-size:13.5px;overflow-wrap:anywhere} .pl-why.busy{color:var(--info-ink)} .pl-why.bad{color:var(--red)} .pl-fab{display:none} .pl-scrim{position:fixed;inset:0;z-index:60;background:var(--scrim)} .pl-drawer{position:fixed;top:0;right:0;bottom:0;z-index:61;width:min(440px,100vw);overflow-y:auto;background:var(--panel-solid);border-left:1px solid var(--hairline);box-shadow:var(--shadow-3);padding:16px 22px calc(28px + env(safe-area-inset-bottom,0px));display:flex;flex-direction:column;gap:16px;font-size:16px;color:var(--text)} .pl-dh{display:flex;align-items:center;justify-content:space-between;gap:10px;color:var(--text3);font-size:14px} .pl-dh > span{display:inline-flex;align-items:center;gap:8px} .pl-x{width:40px;height:40px;flex:none;border:0;border-radius:10px;background:none;color:var(--text2);cursor:pointer;display:grid;place-items:center} .pl-x:hover{background:var(--surface-2)} .pl-dtitle{display:flex;align-items:flex-start;gap:12px} .pl-dtitle h3{flex:1;min-width:0;margin:6px 0 0;font-size:21px;line-height:1.3;overflow-wrap:anywhere} .pl-ddesc{margin:0;color:var(--text2);line-height:1.55;overflow-wrap:anywhere} .pl-note{padding:10px 12px;border-radius:12px;background:var(--surface-2);color:var(--text2);font-size:15px} .pl-note.bad{background:var(--danger-wash);color:var(--red);overflow-wrap:anywhere} .pl-blk{display:flex;flex-direction:column;gap:8px;padding-top:14px;border-top:1px solid var(--hairline)} .pl-cap{font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--text3)} .pl-permbox{display:flex;align-items:flex-start;gap:10px} .pl-permbox .ic{margin-top:3px} .pl-permbox b{display:block} .pl-permbox p{margin:2px 0 0;color:var(--text2);font-size:15px} .pl-cmds{display:flex;flex-wrap:wrap;gap:6px} .pl-cmd{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:8px;background:var(--surface-2);color:var(--text2);font-family:var(--mono);font-size:13px;overflow-wrap:anywhere} .pl-cmd .ic{width:13px;height:13px} .pl-kv{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:32px;font-size:15px} .pl-kv > span:first-child{flex:none;color:var(--text3)} .pl-kv > span:last-child{min-width:0;text-align:right;overflow-wrap:anywhere} .pl-kv code{font-family:var(--mono);font-size:13px} .pl-acts{display:flex;flex-wrap:wrap;gap:8px} .pl-sheet{position:fixed;z-index:61;left:50%;top:50%;transform:translate(-50%,-50%);width:min(420px,calc(100vw - 32px));max-height:86vh;overflow-y:auto;background:var(--panel-solid);border:1px solid var(--hairline);border-radius:18px;box-shadow:var(--shadow-3);padding:14px;font-size:16px;color:var(--text)} .pl-sheet-h{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:0 2px 0 6px} .pl-sheet-h b{font-size:18px;overflow-wrap:anywhere} .pl-opt{display:flex;align-items:flex-start;gap:14px;width:100%;padding:12px;border:0;border-radius:12px;background:none;color:var(--text);font:inherit;text-align:left;cursor:pointer} .pl-opt:hover{background:var(--surface-2)} .pl-opt .pl-mic{width:42px;height:42px} .pl-opt.first .pl-mic{background:var(--accent-wash-2);color:var(--accent)} .pl-opt b{display:block;font-size:16px} .pl-opt span span{color:var(--text3);font-size:14.5px} .pl-sheet-foot{display:flex;padding:8px 12px 2px;color:var(--text3);font-size:14px} .pl-confirm p{margin:6px 6px 14px;color:var(--text2)} .pl-confirm .pl-acts{justify-content:flex-end} .pl-toast{position:fixed;left:50%;bottom:calc(24px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:80;max-width:calc(100vw - 32px);padding:12px 16px;border-radius:12px;background:var(--text);color:var(--bg);font-size:15px;box-shadow:var(--shadow-2);display:flex;align-items:center;gap:14px} .pl-toast[hidden]{display:none} .pl-toast button{border:0;background:none;color:var(--accent);font:inherit;font-weight:700;cursor:pointer;padding:4px} @media (max-width: 860px){ .pl-desk{display:block} .pl-side{display:none} .pl-top{top:-16px;margin-top:-16px;padding-top:12px} .pl-head h2{font-size:22px} .pl-head .pl-addbtn{display:none} .pl-head .pl-btn{min-height:40px;padding:0 12px;font-size:15px} .pl-chips{display:flex;gap:8px;overflow-x:auto;margin:12px -14px 0;padding:0 14px 2px;scrollbar-width:none} .pl-chips::-webkit-scrollbar{display:none} .pl-chipf{flex:none;display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:0 14px;border:1px solid var(--hairline);border-radius:999px;background:var(--surface-1);color:var(--text2);font:inherit;font-size:15px;font-weight:600;cursor:pointer} .pl-chipf[aria-pressed="true"]{background:var(--text);border-color:var(--text);color:var(--bg)} .pl-chipf[aria-pressed="true"] .pl-n{color:inherit;opacity:.7} .pl-nm{font-size:17px} .pl-ds{font-size:15px;-webkit-line-clamp:2} .pl-rmain{padding:14px 4px 14px 14px} .pl-mrow{flex-wrap:wrap} .pl-mrow > .pl-btn{margin-left:54px} .pl-fab{display:grid;place-items:center;position:fixed;right:max(18px,env(safe-area-inset-right,0px));bottom:calc(18px + env(safe-area-inset-bottom,0px));z-index:20;width:56px;height:56px;border-radius:50%;border:0;background:var(--accent-solid);color:var(--on-accent);cursor:pointer;box-shadow:var(--shadow-2)} .pl-fab .ic{width:26px;height:26px} .pl-drawer{top:auto;left:0;width:100vw;max-height:88vh;border-left:0;border-top:1px solid var(--hairline);border-radius:20px 20px 0 0;padding-top:10px} .pl-toast{bottom:calc(90px + env(safe-area-inset-bottom,0px))} } @media (prefers-reduced-motion: reduce){.pl-tr,.pl-kn,.pl-fold .ic{transition:none}}`;
		const stat = document.createElement('style');
		stat.id = 'pl-css';
		stat.textContent = style;
		document.head.appendChild(stat);
	}

	async function renderPlugins(el) {
		_injectExtraCss();
		_injectPluginCss();
		const myGen = _renderGen; // a page switch bumps _renderGen: a late load must not draw into the next page
		el.innerHTML = `<div class="empty pg-loading">${esc(t('common.loading'))}</div>`;
		const tt = (key, opt) => window.t(key, opt);

		const PERM = {
			readonly: { label: 'cs.pl_perm_readonly', long: 'cs.pl_perm_readonly_long', icon: 'eye' },
			safe: { label: 'cs.pl_perm_safe', long: 'cs.pl_perm_safe_long', icon: 'pencil' },
			full: { label: 'cs.pl_perm_full', long: 'cs.pl_perm_full_long', icon: 'send' },
		};
		const permOf = (entry) => (PERM[entry.min_mode] ? entry.min_mode : 'readonly');
		const srcOf = (entry) =>
			entry.source === 'bundled' ? 'bundled' : entry.source === 'pack' ? 'pack' : 'mine';
		const stateOf = (entry) => (entry.error ? 'err' : entry.enabled ? 'on' : 'off');
		const VIEWS = [
			{ k: 'all', label: 'cs.pl_f_all', icon: 'layers' },
			{ k: 'on', label: 'cs.pl_f_on', icon: 'circle-check' },
			{ k: 'off', label: 'cs.pl_f_off', icon: 'circle' },
			{ k: 'err', label: 'cs.pl_f_err', icon: 'triangle-alert' },
			{ k: 'mine', label: 'cs.pl_grp_mine', icon: 'user', sec: 'cs.pl_sec_source' },
			{ k: 'pack', label: 'cs.pl_grp_pack', icon: 'package' },
			{ k: 'bundled', label: 'cs.pl_v_bundled', title: 'cs.pl_grp_bundled', icon: 'sparkle' },
			{
				k: 'machine',
				label: 'cs.pl_v_machine',
				chip: 'cs.pl_v_machine_short',
				icon: 'cpu',
				sec: 'cs.pl_sec_machine',
			},
		];
		const SRC_ICON = { mine: 'user', pack: 'package', bundled: 'sparkle' };
		const MIXED = new Set(['all', 'on', 'off', 'err']);
		const ui = { q: '', data: null, tools: [], refocus: '', rmOpen: false, openSlug: '' };

		const haystack = (entry) =>
			_vtNoAccent(
				[
					entry.name,
					entry.slug,
					entry.description,
					entry.author,
					(entry.tools || []).join(' '),
					(entry.hooks || []).join(' '),
				].join(' '),
			);
		const matches = (entry, tokens) => {
			const hh = haystack(entry);
			return tokens.every((ww) => hh.includes(ww));
		};
		const typed = () => _vtNoAccent(ui.q).split(/\s+/).filter(Boolean);
		const plugins = () => (ui.data && ui.data.plugins) || [];
		const findP = (handle) => plugins().find((entry) => entry.slug === handle);
		const inView = (entry, key) =>
			MIXED.has(key) ? key === 'all' || stateOf(entry) === key : srcOf(entry) === key;
		const count = (key) =>
			key === 'machine'
				? ui.tools.length
				: plugins().filter((entry) => !entry.removed && inView(entry, key)).length;

		let layer = null,
			lastFocus = null,
			toastEl = null,
			toastTimer = 0;
		function closeLayer(quiet) {
			if (!layer) return;
			layer.remove();
			layer = null;
			ui.openSlug = '';
			if (!quiet && lastFocus && lastFocus.isConnected) {
				try {
					lastFocus.focus({ preventScroll: true });
				} catch {}
			}
		}
		function openLayer(markup) {
			const retain = layer ? lastFocus : document.activeElement;
			closeLayer(true);
			lastFocus = retain;
			layer = document.createElement('div');
			layer.className = 'pl-layer';
			layer.innerHTML = `<div class="pl-scrim" data-close></div>${markup}`;
			layer.addEventListener('click', onClick);
			document.body.appendChild(layer);
			const file =
				layer.querySelector('[data-autofocus]') ||
				layer.querySelector('.pl-x') ||
				layer.querySelector('button');
			if (file) {
				try {
					file.focus({ preventScroll: true });
				} catch {}
			}
		}
		function toast(message, revert) {
			if (!toastEl || !toastEl.isConnected) {
				toastEl = document.createElement('div');
				toastEl.className = 'pl-toast';
				toastEl.setAttribute('role', 'status');
				document.body.appendChild(toastEl);
			}
			toastEl.innerHTML =
				`<span>${esc(message)}</span>` +
				(revert ? `<button type="button">${esc(tt('cs.pl_undo'))}</button>` : '');
			toastEl.hidden = false;
			const btn = toastEl.querySelector('button');
			if (btn)
				btn.onclick = () => {
					toastEl.hidden = true;
					revert();
				};
			clearTimeout(toastTimer);
			toastTimer = setTimeout(() => {
				if (toastEl) toastEl.hidden = true;
			}, 5000);
		}
		const onKey = (ev) => {
			if (ev.key !== 'Escape') return;
			if (layer) {
				ev.preventDefault();
				closeLayer();
			}
		};
		document.addEventListener('keydown', onKey);
		_pageLeave = () => {
			closeLayer(true);
			document.removeEventListener('keydown', onKey);
			clearTimeout(_ctTimer);
			_ctTimer = null;
			if (toastEl) toastEl.remove();
		};

		const swHtml = (entry) =>
			`<button type="button" class="pl-sw" role="switch" aria-checked="${entry.enabled ? 'true' : 'false'}" data-sw="${esc(entry.slug)}" title="${esc(tt(entry.enabled ? 'studio.tog_on' : 'studio.tog_off'))}" aria-label="${esc(tt('cs.pl_sw_aria', { ten: entry.name }))}"><span class="pl-tr"><span class="pl-kn"></span></span></button>`;
		function tagHtml(entry) {
			if (entry.source === 'vault')
				return `<span class="pl-tag mine">${esc(tt('cs.pl_src_vault'))}</span>`;
			if (!MIXED.has(_plView)) return '';
			if (srcOf(entry) === 'mine')
				return `<span class="pl-tag mine">${esc(tt('cs.pl_tag_mine'))}</span>`;
			if (srcOf(entry) === 'pack')
				return `<span class="pl-tag pack">${esc(tt('cs.pl_tag_pack'))}</span>`;
			return '';
		}
		function rowHtml(entry) {
			const packKey = permOf(entry);
			const status = stateOf(entry);
			const stat = entry.error
				? `<span class="pl-st bad">${esc(tt('cs.pl_st_err'))}</span>`
				: entry.gated
					? `<span class="pl-st warn">${esc(tt('cs.pl_st_gated'))}</span>`
					: entry.enabled && !entry.loaded
						? `<span class="pl-st warn">${esc(tt('cs.pl_st_idle'))}</span>`
						: '';
			const num = (entry.tools || []).length;
			const rightSide = entry.removed
				? `<button type="button" class="pl-btn sm ghost" data-restore="${esc(entry.slug)}">${ic('undo-2')}${esc(tt('store.reinstall'))}</button>`
				: entry.source === 'pack'
					? `<button type="button" class="pl-bypack" data-open="${esc(entry.slug)}">${esc(tt('cs.pl_by_pack'))}${ic('chevron-right')}</button>`
					: swHtml(entry);
			return (
				`<div class="pl-row${status === 'off' ? ' off' : ''}" data-slug="${esc(entry.slug)}">` +
				`<button type="button" class="pl-rmain" data-open="${esc(entry.slug)}">` +
				`<span class="pl-nm">${esc(entry.name)}</span>` +
				(entry.description ? `<span class="pl-ds">${esc(entry.description)}</span>` : '') +
				`<span class="pl-meta"><span class="p-${packKey}"><i class="pl-dot"></i>${esc(tt(PERM[packKey].label))}</span>` +
				`<span>${esc(tt('cs.pl_n_cmds', { count: num }))}${(entry.hooks || []).length ? ' · ' + esc(tt('cs.pl_has_hook')) : ''}</span>` +
				stat +
				tagHtml(entry) +
				`</span></button>${rightSide}</div>`
			);
		}

		function drawNav() {
			const aside = el.querySelector('#plSide'),
				pills = el.querySelector('#plChips');
			if (!aside || !pills) return;
			const screens = VIEWS.filter(
				(value) => !((value.k === 'err' || value.k === 'machine') && !count(value.k)),
			);
			if (!screens.some((value) => value.k === _plView)) _plView = 'all';
			let hh = `<div class="pl-title">${esc(tt('page.plugins.label'))}</div>`;
			screens.forEach((value) => {
				if (value.sec) hh += `<div class="pl-sec">${esc(tt(value.sec))}</div>`;
				hh += `<button type="button" class="pl-li${value.k === 'err' ? ' err' : ''}" data-view="${value.k}" aria-current="${_plView === value.k}">${ic(value.icon)}<span class="pl-lbl">${esc(tt(value.label))}</span><span class="pl-n">${count(value.k)}</span></button>`;
			});
			hh += `<div class="pl-sfoot"><button type="button" class="pl-li" data-store>${ic('package')}<span class="pl-lbl">${esc(tt('cs.pl_open_store'))}</span>${ic('chevron-right')}</button></div>`;
			aside.innerHTML = hh;
			pills.innerHTML = screens
				.map(
					(value) =>
						`<button type="button" class="pl-chipf" data-view="${value.k}" aria-pressed="${_plView === value.k}">${esc(tt(value.chip || value.label))}<span class="pl-n">${count(value.k)}</span></button>`,
				)
				.join('');
		}

		function drawMachine(mount) {
			const ST = {
				san_sang: ['ok', 'cs.ct_san_sang'],
				dang_cai: ['busy', 'cs.ct_dang_cai'],
				chua_cai: ['none', 'cs.ct_chua_cai'],
			};
			const ICON = { browser: 'globe', local_ear: 'mic' };
			mount.innerHTML =
				`<p class="pl-intro">${esc(tt('cs.ct_intro'))}</p><div class="pl-list">` +
				ui.tools
					.map((cnt) => {
						const str = ST[cnt.trang_thai] || ST.chua_cai;
						const bytes =
							cnt.dung_luong || (cnt.trang_thai === 'chua_cai' ? cnt.dung_luong_uoc : '') || '';
						const longD = (cnt.mo_ta || '').length > 100;
						const button =
							cnt.trang_thai === 'dang_cai'
								? `<button type="button" class="pl-btn sm ghost" disabled>${esc(tt('cs.ct_dang_cai'))}</button>`
								: cnt.go_duoc
									? `<button type="button" class="pl-btn sm ghost" data-mrm="${esc(cnt.id)}">${esc(tt('cs.ct_go'))}</button>`
									: cnt.trang_thai === 'chua_cai'
										? `<button type="button" class="pl-btn sm pri" data-minst="${esc(cnt.id)}">${esc(tt(cnt.loi ? 'cs.ct_cai_lai' : 'cs.ct_cai'))}</button>`
										: '';
						return (
							`<div class="pl-mrow"><span class="pl-mic">${ic(ICON[cnt.id] || 'cpu')}</span><div class="pl-mbody">` +
							`<span class="pl-nm">${esc(cnt.ten)}${longD ? infoBtn() : ''}</span>${longD ? infoBody(esc(cnt.mo_ta)) : ''}` +
							(cnt.mo_ta ? `<span class="pl-ds two">${esc(cnt.mo_ta)}</span>` : '') +
							`<span class="pl-mst ${str[0]}"><i class="pl-dot"></i>${esc(tt(str[1]))}${bytes ? ' · ' + esc(bytes) : ''}</span>` +
							(cnt.ly_do ? `<span class="pl-why">${esc(cnt.ly_do)}</span>` : '') +
							(cnt.tien_do && cnt.trang_thai === 'dang_cai'
								? `<span class="pl-why busy">${esc(cnt.tien_do)}</span>`
								: '') +
							(cnt.loi ? `<span class="pl-why bad">${esc(cnt.loi)}</span>` : '') +
							`</div>${button}</div>`
						);
					})
					.join('') +
				`</div>`;
		}

		function drawList() {
			const mount = el.querySelector('#plCards');
			if (!mount || !ui.data) return;
			drawNav();
			const heading = el.querySelector('#plTitle'),
				remove = el.querySelector('#plRemoved');
			const computer = _plView === 'machine';
			el.querySelector('#plSearchBox').hidden = computer;
			if (computer) {
				heading.textContent = tt('cs.pl_v_machine');
				remove.innerHTML = '';
				drawMachine(mount);
				return;
			}
			const tokens = typed();
			const every = plugins()
				.slice()
				.sort((anchor, btn) => (anchor.name || '').localeCompare(btn.name || '', LOC()));
			const visible = every.filter(
				(entry) =>
					!entry.removed && inView(entry, _plView) && (!tokens.length || matches(entry, tokens)),
			);
			const value = VIEWS.find((val) => val.k === _plView) || VIEWS[0];
			heading.innerHTML = `${esc(tt(value.title || value.label))}<small>${visible.length}</small>`;
			if (!every.some((entry) => !entry.removed)) {
				mount.innerHTML = `<div class="pl-empty">${esc(tt('cs.pl_empty_a'))} ${esc(ui.data.global_dir || tt('cs.pl_dir_fallback'))} ${esc(tt('cs.pl_empty_b'))}</div>`;
			} else if (!visible.length) {
				mount.innerHTML = tokens.length
					? `<div class="pl-empty">${esc(tt('cs.pl_no_match', { q: ui.q.trim() }))}<br><button type="button" class="pl-btn sm" data-clear>${esc(tt('cs.pl_clear'))}</button></div>`
					: _plView === 'mine'
						? `<div class="pl-empty">${esc(tt('cs.pl_empty_mine'))}<br><button type="button" class="pl-btn sm" data-ask-chat>${ic('message-circle')}${esc(tt('cs.pl_empty_mine_btn'))}</button></div>`
						: _plView === 'pack'
							? `<div class="pl-empty">${esc(tt('cs.pl_no_match_f'))}<br><button type="button" class="pl-btn sm" data-store>${ic('package')}${esc(tt('cs.pl_open_store'))}</button></div>`
							: `<div class="pl-empty">${esc(tt('cs.pl_no_match_f'))}</div>`;
			} else {
				mount.innerHTML = `<div class="pl-list">${visible.map(rowHtml).join('')}</div>`;
			}
			const removedList = every.filter(
				(entry) => entry.removed && (!tokens.length || matches(entry, tokens)),
			);
			remove.innerHTML = !removedList.length
				? ''
				: `<button type="button" class="pl-fold" data-fold aria-expanded="${ui.rmOpen}">${ic('chevron-right')}${esc(tt('cs.pl_removed_head'))} (${removedList.length})</button>` +
					(ui.rmOpen ? `<div class="pl-list">${removedList.map(rowHtml).join('')}</div>` : '');
			if (ui.refocus) {
				const toggle = el.querySelector(`.pl-row[data-slug="${CSS.escape(ui.refocus)}"] .pl-sw`);
				ui.refocus = '';
				if (toggle) toggle.focus({ preventScroll: true });
			}
		}

		function setQuery(query) {
			ui.q = query;
			const input = el.querySelector('#plSearch');
			if (input && input.value !== query) input.value = query;
			const val = el.querySelector('#plClear');
			if (val) val.hidden = !query;
			drawList();
		}

		function openDetail(entry) {
			const packKey = permOf(entry),
				origin = srcOf(entry);
			const header =
				entry.source === 'vault'
					? tt('cs.pl_src_vault')
					: tt(
							origin === 'mine'
								? 'cs.pl_grp_mine'
								: origin === 'pack'
									? 'cs.pl_grp_pack'
									: 'cs.pl_grp_bundled',
						);
			const cmds =
				(entry.tools || [])
					.map((val) => `<span class="pl-cmd">${ic('wrench')}${esc(val)}</span>`)
					.join('') +
				(entry.hooks || [])
					.map((val) => `<span class="pl-cmd">${ic('webhook')}${esc(val)}</span>`)
					.join('');
			const nCmds = (entry.tools || []).length + (entry.hooks || []).length;
			const memos =
				(entry.source === 'pack'
					? `<div class="pl-note">${esc(tt('cs.pl_d_pack_note'))}</div>`
					: '') +
				(origin === 'mine' && !entry.enabled && !entry.removed
					? `<div class="pl-note">${esc(tt('cs.pl_d_off_note'))}</div>`
					: '') +
				(entry.gated ? `<div class="pl-note">${esc(tt('cs.pl_gate_head'))}</div>` : '') +
				(entry.error ? `<div class="pl-note bad">${esc(entry.error)}</div>` : '');
			const kv = (key, value) =>
				`<div class="pl-kv"><span>${esc(tt(key))}</span><span>${value}</span></div>`;
			const factList =
				kv('cs.pl_d_slug', `<code>${esc(entry.slug)}</code>`) +
				(entry.version ? kv('cs.pl_d_version', esc(entry.version)) : '') +
				(entry.author ? kv('cs.pl_d_author', esc(entry.author)) : '') +
				(origin === 'mine' && entry.dir ? kv('cs.pl_d_dir', `<code>${esc(entry.dir)}</code>`) : '');
			const actions =
				(entry.page
					? `<a class="pl-btn" href="${esc(safeHref(entry.page))}" target="_blank" rel="noopener">${ic('external-link')}${esc(tt('cs.pl_open_page'))}</a>`
					: '') +
				(entry.source === 'pack'
					? `<button type="button" class="pl-btn" data-store>${ic('package')}${esc(tt('cs.pl_manage_store'))}</button>`
					: '') +
				(entry.removed
					? `<button type="button" class="pl-btn" data-restore="${esc(entry.slug)}">${ic('undo-2')}${esc(tt('store.reinstall'))}</button>`
					: '');
			const risky =
				entry.source === 'pack' || entry.removed
					? ''
					: `<div class="pl-blk"><div class="pl-acts"><button type="button" class="pl-btn ghost danger" data-rm="${esc(entry.slug)}">${ic('trash-2')}${esc(tt('cs.pl_d_remove'))}</button></div></div>`;
			openLayer(
				`<aside class="pl-drawer" role="dialog" aria-modal="true" aria-label="${esc(entry.name)}">` +
					`<div class="pl-dh"><span>${ic(SRC_ICON[origin])}${esc(header)}</span><button type="button" class="pl-x" data-close aria-label="${esc(tt('common.close'))}">${ic('x')}</button></div>` +
					`<div class="pl-dtitle"><h3>${esc(entry.name)}</h3>${entry.source === 'pack' || entry.removed ? '' : swHtml(entry)}</div>` +
					memos +
					(entry.description ? `<p class="pl-ddesc">${esc(entry.description)}</p>` : '') +
					`<div class="pl-blk"><span class="pl-cap">${esc(tt('cs.pl_d_perm'))}</span><div class="pl-permbox p-${packKey}">${ic(PERM[packKey].icon)}<div><b>${esc(tt(PERM[packKey].label))}</b><p>${esc(tt(PERM[packKey].long))}</p></div></div></div>` +
					(nCmds
						? `<div class="pl-blk"><span class="pl-cap">${esc(tt('cs.pl_d_cmds', { count: nCmds }))}</span><div class="pl-cmds">${cmds}</div></div>`
						: '') +
					`<div class="pl-blk">${factList}</div>` +
					(actions ? `<div class="pl-acts">${actions}</div>` : '') +
					risky +
					`</aside>`,
			);
			ui.openSlug = entry.slug;
		}

		function openAdd() {
			const folder = esc((ui.data && ui.data.global_dir) || '');
			openLayer(
				`<div class="pl-sheet" role="dialog" aria-modal="true" aria-label="${esc(tt('cs.pl_add'))}">` +
					`<div class="pl-sheet-h"><b>${esc(tt('cs.pl_add'))}</b><button type="button" class="pl-x" data-close aria-label="${esc(tt('common.close'))}">${ic('x')}</button></div>` +
					`<button type="button" class="pl-opt first" data-store data-autofocus><span class="pl-mic">${ic('package')}</span><span><b>${esc(tt('cs.pl_add_store_t'))}</b><span>${esc(tt('cs.pl_add_store_d'))}</span></span></button>` +
					`<button type="button" class="pl-opt" data-ask-chat><span class="pl-mic">${ic('message-circle')}</span><span><b>${esc(tt('cs.pl_add_chat_t'))}</b><span>${esc(tt('cs.pl_add_chat_d'))}</span></span></button>` +
					`<button type="button" class="pl-opt" data-zip><span class="pl-mic">${ic('file-up')}</span><span><b>${esc(tt('plzip.btn'))}</b><span>${esc(tt('cs.pl_add_zip_d'))}</span></span></button>` +
					`<div class="pl-sheet-foot">${infoPair(`${esc(tt('cs.pl_dir_a'))} <code>${folder}</code> ${esc(tt('cs.pl_dir_b'))} <code>plugin.yaml</code> + <code>plugin.py</code>${esc(tt('cs.pl_dir_c'))}<br>${esc(tt('cs.pl_intro_a'))} <b>tool</b> ${esc(tt('cs.pl_intro_b'))} <b>hook</b> ${esc(tt('cs.pl_intro_c'))}<br><br>${esc(tt('plzip.btn_info'))}`)}</div></div>`,
			);
		}

		function confirmSheet(heading, content, yesAttr, yesLabel) {
			openLayer(
				`<div class="pl-sheet pl-confirm" role="alertdialog" aria-modal="true" aria-label="${esc(heading)}">` +
					`<div class="pl-sheet-h"><b>${esc(heading)}</b></div><p>${esc(content)}</p>` +
					`<div class="pl-acts"><button type="button" class="pl-btn ghost" data-close data-autofocus>${esc(tt('common.cancel'))}</button>` +
					`<button type="button" class="pl-btn danger" ${yesAttr}>${ic('trash-2')}${esc(yesLabel)}</button></div></div>`,
			);
		}

		const post = async (href, inputs) => {
			const form = new FormData();
			Object.entries(inputs).forEach(([key, value]) => form.append(key, value));
			form.append('brain', fbrain());
			try {
				return await (await fetch(href, { method: 'POST', body: form })).json();
			} catch (err) {
				return { error: err.message };
			}
		};
		async function toggle(entry, button) {
			if (button) button.disabled = true;
			ui.refocus = entry.slug; // the row is redrawn: hand the keyboard focus to its new switch
			const resp = await post('/plugins/toggle', {
				slug: entry.slug,
				enabled: entry.enabled ? '0' : '1',
			});
			if (resp && resp.error) alert(resp.error);
			else if (resp && resp.note) alert(resp.note);
			else toast(tt(entry.enabled ? 'cs.pl_t_off' : 'cs.pl_t_on', { ten: entry.name }));
			await load();
		}
		async function setRemoved(entry, dropped) {
			const resp = await post('/plugins/remove', {
				slug: entry.slug,
				removed: dropped ? '1' : '0',
			});
			if (resp && resp.error) {
				alert(resp.error);
				return load();
			}
			if (dropped)
				toast(tt('cs.pl_t_removed', { ten: entry.name }), () => setRemoved(entry, false));
			else toast(tt('cs.pl_t_restored', { ten: entry.name }));
			await load();
		}
		async function machineAction(key, which) {
			try {
				await fetch(`/tools/optional/${which}`, {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ id: key }),
				});
			} catch {}
			await loadTools();
		}
		function pickZip() {
			if (!window.NaotaPacks || !window.NaotaPacks.caiPluginZip) return;
			window.NaotaPacks.caiPluginZip({
				brain: fbrain(),
				maxMb: (ui.data && ui.data.zip_max_mb) || 25,
				xong: (resp) => {
					_plView = 'all';
					setQuery('');
					if (resp && resp.kind === 'plugin' && resp.slug) ui.refocus = resp.slug;
					load();
				},
			});
		}
		const goStore = () =>
			_goiNhom('packs', () => {
				if (window.NaotaPacks && window.NaotaPacks.moKho)
					window.NaotaPacks.moKho(
						'tool',
						'plugins',
						VIEW_META.plugins ? VIEW_META.plugins.label : 'plugins',
					);
				else {
					const str = window.Alpine && Alpine.store('nav');
					if (str && str.go) str.go('packs');
				}
			});
		// "Ask Naota in chat": opens the chat with a started sentence, never sends it, and never overwrites a draft.
		function askInChat() {
			const str = window.Alpine && Alpine.store('nav');
			if (str && str.go) str.go('chat');
			setTimeout(() => {
				const input = document.getElementById('chatInput');
				if (!input) return;
				if (!input.value.trim()) {
					input.value = tt('cs.pl_chat_prompt');
					input.dispatchEvent(new Event('input', { bubbles: true }));
				}
				try {
					input.focus();
					input.setSelectionRange(input.value.length, input.value.length);
				} catch {}
			}, 150);
		}

		function onClick(ev) {
			const btn = ev.target.closest('button, [data-close]');
			if (!btn) return;
			const data = btn.dataset;
			if (data.view) {
				_plView = data.view;
				setQuery('');
				el.scrollTop = 0;
				return;
			}
			if (data.sw) {
				const entry = findP(data.sw);
				if (entry) toggle(entry, btn);
				return;
			}
			if (data.open) {
				const entry = findP(data.open);
				if (entry) openDetail(entry);
				return;
			}
			if (data.add !== undefined) {
				openAdd();
				return;
			}
			if (data.close !== undefined) {
				closeLayer();
				return;
			}
			if (data.zip !== undefined) {
				closeLayer(true);
				pickZip();
				return;
			}
			if (data.store !== undefined) {
				closeLayer(true);
				goStore();
				return;
			}
			if (data.askChat !== undefined) {
				closeLayer(true);
				askInChat();
				return;
			}
			if (data.rm) {
				const entry = findP(data.rm);
				if (entry)
					confirmSheet(
						tt('cs.pl_rm_q', { ten: entry.name }),
						tt('cs.pl_rm_body'),
						`data-rm-yes="${esc(entry.slug)}"`,
						tt('cs.ct_go'),
					);
				return;
			}
			if (data.rmYes) {
				const entry = findP(data.rmYes);
				closeLayer(true);
				if (entry) setRemoved(entry, true);
				return;
			}
			if (data.restore) {
				const entry = findP(data.restore);
				closeLayer(true);
				if (entry) setRemoved(entry, false);
				return;
			}
			if (data.fold !== undefined) {
				ui.rmOpen = !ui.rmOpen;
				drawList();
				const file = el.querySelector('[data-fold]');
				if (file) file.focus();
				return;
			}
			if (data.clear !== undefined) {
				setQuery('');
				return;
			}
			if (data.mrm) {
				const cnt = ui.tools.find((val) => val.id === data.mrm);
				if (cnt)
					confirmSheet(
						tt('cs.ct_rm_q', { ten: cnt.ten }),
						tt('cs.ct_rm_body'),
						`data-mrm-yes="${esc(cnt.id)}"`,
						tt('cs.ct_go'),
					);
				return;
			}
			if (data.mrmYes) {
				closeLayer(true);
				machineAction(data.mrmYes, 'remove');
				return;
			}
			if (data.minst) {
				btn.disabled = true;
				btn.textContent = tt('cs.ct_dang_cai');
				machineAction(data.minst, 'install');
				return;
			}
		}

		function buildShell() {
			const placeholder = esc(tt('cs.pl_search_ph'));
			el.innerHTML =
				`<div class="pl-root"><div class="pl-desk">` +
				`<nav class="pl-side" id="plSide" aria-label="${esc(tt('cs.pl_filter_aria'))}"></nav>` +
				`<div class="pl-main"><div class="pl-top">` +
				`<div class="pl-head"><h2 id="plTitle"></h2>` +
				`<button type="button" class="pl-btn" data-zip>${ic('file-up')}<span>${esc(tt('plzip.btn'))}</span></button>` +
				`<button type="button" class="pl-btn pri pl-addbtn" data-add>${ic('plus')}<span>${esc(tt('cs.pl_add'))}</span></button></div>` +
				`<label class="pl-search" id="plSearchBox">${ic('search')}<input type="search" id="plSearch" autocomplete="off" spellcheck="false" placeholder="${placeholder}" aria-label="${placeholder}">` +
				`<button type="button" class="pl-clear" id="plClear" aria-label="${esc(tt('cs.pl_clear'))}" title="${esc(tt('cs.pl_clear'))}" hidden>${ic('x')}</button></label>` +
				`<div class="pl-chips" id="plChips" role="group" aria-label="${esc(tt('cs.pl_filter_aria'))}"></div>` +
				`</div><div id="plGate"></div><div id="plCards"></div><div id="plRemoved"></div></div></div>` +
				`<button type="button" class="pl-fab" data-add aria-label="${esc(tt('cs.pl_add'))}">${ic('plus')}</button></div>`;
			el.addEventListener('click', onClick);
			const input = el.querySelector('#plSearch');
			input.addEventListener('input', () => setQuery(input.value));
			input.addEventListener('keydown', (ev) => {
				if (ev.key === 'Escape' && input.value) {
					ev.preventDefault();
					ev.stopPropagation();
					setQuery('');
				}
			});
			el.querySelector('#plClear').onclick = (ev) => {
				ev.stopPropagation();
				setQuery('');
				input.focus();
			};
		}

		async function loadTools() {
			clearTimeout(_ctTimer);
			_ctTimer = null;
			let data = null;
			try {
				data = await (await fetch('/tools/optional')).json();
			} catch {}
			if (myGen !== _renderGen) return;
			ui.tools = (data && data.ok && data.tools) || [];
			const installing = ui.tools.some((val) => val.trang_thai === 'dang_cai');
			if (installing) _ctTimer = setTimeout(loadTools, 2000);
			drawList();
		}

		async function load() {
			if (myGen !== _renderGen) return;
			let info = { plugins: [] };
			try {
				info = await (await fetch(`/plugins?brain=${encodeURIComponent(fbrain())}`)).json();
			} catch {}
			if (myGen !== _renderGen) return;
			const initial = !ui.data;
			ui.data = info;
			if (initial || !document.getElementById('plCards')) buildShell();
			const guard = el.querySelector('#plGate');
			if (guard)
				guard.innerHTML = !info.user_gate
					? `<div class="pl-gate">${WARN_ICON}<b>${esc(tt('cs.pl_gate_head'))}</b>${infoBtn()}${infoBody(`${esc(tt('cs.pl_gate_a'))} <code>NAOTA_ENABLE_USER_PLUGINS=false</code> ${esc(tt('cs.pl_gate_b'))}`)}</div>`
					: '';
			drawList();
			if (ui.openSlug && layer && layer.querySelector('.pl-drawer')) {
				const entry = findP(ui.openSlug);
				if (entry && !entry.removed) {
					openDetail(entry);
					const toggle = layer && layer.querySelector('.pl-sw');
					if (toggle) toggle.focus({ preventScroll: true });
				} else closeLayer(true);
			}
		}
		load();
		loadTools();
	}

	const WH_TAB_KEY = 'naota.webhooks.tab';
	async function renderWebhooks(node) {
		_injectExtraCss();
		const ownGen = _renderGen;
		if (!window.NaotaWebhooks) {
			node.innerHTML = placeholder(
				'webhooks',
				window.t('cs.mod_not_ready', { ten: 'webhooks.js' }),
			);
			return;
		}
		// one page for every door another app uses to call Naota: Webhook | Token API.
		let webhookTab = 'hooks';
		try {
			if (localStorage.getItem(WH_TAB_KEY) === 'tokens') webhookTab = 'tokens';
		} catch {}
		node.innerHTML = `
      <div class="wh-tabs-page"> <div class="ach-tabs tabs-top" role="tablist" aria-label="${esc(t('page.webhooks.label'))}">
          <button type="button" role="tab" data-wh-tab="hooks" aria-controls="whPanelHooks" aria-selected="${webhookTab === 'hooks'}" tabindex="${webhookTab === 'hooks' ? 0 : -1}">${ic('webhook')}<span>Webhook</span></button>
          <button type="button" role="tab" data-wh-tab="tokens" aria-controls="whPanelTokens" aria-selected="${webhookTab === 'tokens'}" tabindex="${webhookTab === 'tokens' ? 0 : -1}">${ic('key-round')}<span>${esc(t('cs.ac_tk_head'))}</span></button>
        </div> <div id="whPanelHooks" role="tabpanel" ${webhookTab === 'hooks' ? '' : 'hidden'}><div class="cview-section"><div id="whSection"></div></div></div>
        <div id="whPanelTokens" role="tabpanel" ${webhookTab === 'tokens' ? '' : 'hidden'}></div>
      </div>`;
		let tokensDrawn = false;
		const showWhTab = (k) => {
			try {
				localStorage.setItem(WH_TAB_KEY, k);
			} catch {}
			node.querySelectorAll('[data-wh-tab]').forEach((btn) => {
				const enabled = btn.dataset.whTab === k;
				btn.setAttribute('aria-selected', String(enabled));
				btn.tabIndex = enabled ? 0 : -1;
			});
			node.querySelector('#whPanelHooks').hidden = k !== 'hooks';
			node.querySelector('#whPanelTokens').hidden = k !== 'tokens';
			if (k === 'tokens' && !tokensDrawn) {
				tokensDrawn = true;
				renderTokenPanel(node.querySelector('#whPanelTokens'));
			}
		};
		node.querySelectorAll('[data-wh-tab]').forEach((btn) => {
			btn.onclick = () => showWhTab(btn.dataset.whTab);
		});
		showWhTab(webhookTab);
		let vaults = [];
		try {
			const data = await (await fetch('/brains')).json();
			vaults = (data.brains || []).map((btn) => ({
				name: btn.label || btn.name,
				path: btn.path,
				is_default: btn.is_default,
			}));
		} catch {}
		if (ownGen !== _renderGen) return;
		// the hook popup hangs off <body>; leaving the page closes it.
		_pageLeave = () => {
			try {
				window.NaotaWebhooks.unmount();
			} catch {}
		};
		window.NaotaWebhooks.mount(node.querySelector('#whSection'), {
			brains: () => vaults,
			current: () => fbrain(),
		});
	}

	async function renderLearn(el) {
		_injectExtraCss();
		el.innerHTML = `<div class="cview-section"><div class="empty pg-loading">${esc(t('common.loading'))}</div></div>`;
		let conf = {};
		try {
			conf = await (await fetch('/learn/config')).json();
		} catch {}
		const abilities = conf.capabilities || {};
		const MODE_LIST = [
			['dry-run', window.t('cs.ln_mode_dry'), window.t('cs.ln_mode_dry_desc')],
			['suggest', window.t('cs.ln_mode_suggest'), window.t('cs.ln_mode_suggest_desc')],
			['auto', window.t('cs.ln_mode_auto'), window.t('cs.ln_mode_auto_desc')],
		];
		const modeChips = MODE_LIST.map(
			([value, ln]) =>
				`<button class="si-chip ${conf.mode === value ? 'sel' : ''}" data-mode="${value}">${ln}</button>`,
		).join('');
		const modeDesc = (MODE_LIST.find((match) => match[0] === conf.mode) || MODE_LIST[0])[2];
		const capRow = [
			['memory', window.t('cs.ln_cap_memory')],
			['wiki', window.t('cs.ln_cap_wiki')],
			['skill', window.t('cs.ln_cap_skill')],
			['agent', window.t('cs.ln_cap_agent')],
			['workflow', window.t('cs.ln_cap_workflow')],
			['task', window.t('cs.ln_cap_task')],
		]
			.map(
				([key, ln]) =>
					`<button class="si-chip ${abilities[key] ? 'sel' : ''}" data-cap="${key}">${abilities[key] ? '● ' : '○ '}${ln}</button>`,
			)
			.join('');
		const gitWarn = conf.git_available
			? ''
			: `<div class="dim" style="color:var(--text3);font-size:13px;margin-top:6px">ℹ ${esc(window.t('cs.ln_gitwarn_a'))} <code>git</code>${infoBtn()}</div>${infoBody(esc(window.t('cs.ln_gitwarn_b')))}`;

		el.innerHTML = `<div class="cview-section">
      <div class="si-grid"> <div class="si-field"><label for="lnEnableNote">${esc(window.t('cs.ln_enable_label'))}${infoBtn()}</label>${infoBody(`${esc(window.t('cs.ln_intro_a'))} <b>${esc(window.t('cs.ln_intro_b'))}</b>${esc(window.t('cs.ln_intro_c'))} <b>${esc(window.t('cs.ln_intro_d'))}</b>, <b>${esc(window.t('cs.ln_intro_f'))}</b>, <b>${esc(window.t('cs.ln_intro_g'))}</b>, <b>${esc(window.t('cs.ln_intro_h'))}</b> ${esc(window.t('cs.ln_intro_i'))} <b>${esc(window.t('cs.ln_intro_j'))}</b> ${esc(window.t('cs.ln_intro_k'))} <b>${esc(window.t('cs.ln_intro_l'))}</b> ${esc(window.t('cs.ln_intro_m'))} <b>${esc(window.t('cs.ln_intro_n'))}</b>${esc(window.t('cs.ln_intro_o'))} <b>${esc(window.t('cs.ln_intro_p'))}</b>.`)}
          <button class="si-chip ${conf.enabled ? 'sel' : ''}" id="lnEnabled">${conf.enabled ? '● ' + esc(window.t('cs.ln_on')) : '○ ' + esc(window.t('cs.ln_off'))}</button>
          <div class="dim" id="lnEnableNote" style="font-size:13px;margin-top:6px;color:var(--text3)">${esc(window.t('cs.ln_enable_note'))}</div></div>
        <div class="si-field"><label>${esc(window.t('cs.ln_mode_label'))}</label><div class="si-row" id="lnModes">${modeChips}</div>
          <div class="dim" id="lnModeDesc" style="font-size:14px;margin-top:6px;color:var(--text3)">${esc(modeDesc)}</div>${gitWarn}</div> <div class="si-field"><label for="lnCaps">${esc(window.t('cs.ln_caps_label'))}${infoBtn()}</label><div class="si-row" id="lnCaps">${capRow}</div>
          ${infoBody(esc(window.t('cs.ln_caps_note')))}</div>
        <div class="si-field"><label>${esc(window.t('cs.ln_curator_label'))}</label>
          <button class="si-chip ${(conf.curator || {}).enabled ? 'sel' : ''}" id="lnCurator">${(conf.curator || {}).enabled ? '● ' + esc(window.t('settings.tag_on')) : '○ ' + esc(window.t('settings.tag_off'))}</button>
          <div class="dim" style="font-size:13px;margin-top:6px;color:var(--text3)">${esc(window.t('cs.ln_curator_note'))}</div></div>
        <div class="si-actions"> <button class="s-btn" id="lnSave">${SAVE_ICON} ${esc(window.t('cs.ln_save_cfg'))}</button>
          <button class="s-btn-ghost" id="lnRun">▶ ${esc(window.t('cs.ln_run_now'))}</button>
          <button class="s-btn-ghost" id="lnCuratorRun">${ic('brush-cleaning')} ${esc(window.t('cs.ln_curator_now'))}</button>
          <button class="s-btn-ghost" id="lnStop">■ ${esc(window.t('cs.ln_stop'))}</button>
          <button class="s-btn-ghost" id="lnUndo" style="color:var(--warn-ink)">↶ ${esc(window.t('cs.ln_undo'))}</button>
        </div> </div> <div class="si-status" id="lnMetrics"></div>

      <div class="si-log" id="lnBackupBox"> <h3 style="font-size:15px;color:var(--text)">⇅ ${esc(window.t('cs.bk_head'))}${infoBtn()}</h3>
        ${infoBody(`<p style="margin:0 0 8px">${esc(window.t('bl.info_fast'))}</p><p style="margin:0 0 8px">${esc(window.t('cs.bk_p_a'))} <b>${esc(window.t('cs.bk_p_b'))}</b> ${esc(window.t('cs.bk_p_c'))} <b>${esc(window.t('cs.bk_p_d'))}</b>${esc(window.t('cs.bk_p_e'))} <code>.conflict-*</code> ${esc(window.t('cs.bk_p_f'))} <a href="https://github.com/vuongtex/naota/blob/main/docs/18-sao-luu-github.md" target="_blank" style="color:var(--link-ink)">docs/18-sao-luu-github.md</a>.</p>
        <ol style="line-height:1.7;margin:0;padding-left:20px"> <li>${esc(window.t('cs.bk_li1_a'))} <b>Private</b> ${esc(window.t('cs.bk_li1_b'))} <code>naota-brain-backup</code>.</li>
          <li>${esc(window.t('cs.bk_li2_a'))} <b>Fine-grained tokens</b> ${esc(window.t('cs.bk_li2_b'))} <b>Contents: Read and write</b> ${esc(window.t('cs.bk_li2_c'))} <code>github_pat_...</code>).</li>
          <li>${esc(window.t('cs.bk_li3_a'))} <b>${esc(window.t('cs.bk_test_short'))}</b>${esc(window.t('cs.bk_li3_b'))} <b>${esc(window.t('cs.bk_sync_now'))}</b>${esc(window.t('cs.bk_li3_c'))}</li>
        </ol>`)} <div style="max-width:680px;margin:0 0 12px;color:var(--text3);font-size:13.5px;line-height:1.6"> <b style="color:var(--text)">${esc(window.t('cs.bk_media_head'))}</b>${infoBtn()}</div>
        ${infoBody(`${esc(window.t('cs.bk_media_a'))} (<code>.md .txt .html .csv .json .canvas .py</code>…). <b>${esc(window.t('cs.bk_media_b'))}</b>; ${esc(window.t('cs.bk_media_c'))}<p>${esc(window.t('cs.bk_media_d'))} <b>${esc(window.t('cs.bk_media_e'))}</b>${esc(window.t('cs.bk_media_f'))}</p><p>${esc(window.t('cs.bk_media_g'))} <b>${esc(window.t('cs.bk_media_h'))}</b> ${esc(window.t('cs.bk_media_i'))}</p>`)}
        <div class="bl-host" id="bkLink"><div class="pg-loading">${esc(window.t('common.loading'))}</div></div>
        <div class="si-grid" id="bkManual" hidden> <div class="si-field"><label for="bkRepo">${esc(window.t('cs.bk_repo_label'))}</label><input id="bkRepo" placeholder="${esc(window.t('cs.bk_repo_ph'))}">
            <div class="dim" id="bkWarn" style="font-size:16px;margin-top:6px;color:var(--warn-ink)">${WARN_ICON} ${esc(window.t('cs.bk_warn'))}</div></div>
          <div class="si-field"><label>${esc(window.t('cs.bk_token_label'))}</label><input id="bkToken" ${SECRET_ATTRS} placeholder="${esc(window.t('cs.bk_token_ph'))}"></div>
          <div class="si-field"><label>${esc(window.t('cs.bk_branch'))}</label><input id="bkBranch" value="main" style="max-width:120px"></div>
          <div class="si-actions"> <button class="s-btn" id="bkSave">${SAVE_ICON} ${esc(window.t('cs.ln_save_cfg'))}</button>
            <button class="s-btn-ghost" id="bkTest">${ic('plug')} ${esc(window.t('cs.bk_test_conn'))}</button>
            <button class="s-btn-ghost" id="bkManualClose">${esc(window.t('gh.cancel'))}</button>
          </div> </div> <div class="si-grid" id="bkCfg" hidden> <div class="si-row" style="gap:14px;flex-wrap:wrap"> <div class="si-field"><label>${esc(window.t('cs.bk_auto'))}</label><button class="si-chip" id="bkAuto">○ ${esc(window.t('settings.tag_off'))}</button></div>
            <div class="si-field"><label>${esc(window.t('cs.bk_interval'))}</label><input type="number" id="bkInterval" min="1" value="6" style="max-width:120px"></div>
            <div class="si-field"><label for="bkAnhRow">${esc(window.t('cs.bk_images'))}${infoBtn()}</label><button class="si-chip" id="bkAnh">○ ${esc(window.t('settings.tag_off'))}</button></div>
          </div> ${infoBody(`${esc(window.t('cs.bk_img_a'))} <b>${esc(window.t('cs.bk_img_b'))}</b> ${esc(window.t('cs.bk_img_c'))} <b>${esc(window.t('cs.bk_img_d'))}</b>${esc(window.t('cs.bk_img_e'))} <b>${esc(window.t('cs.bk_img_f'))}</b> ${esc(window.t('cs.bk_img_g'))}`)}
          <div class="si-actions"> <button class="s-btn" id="bkNow">⇅ ${esc(window.t('cs.bk_sync_now'))}</button>
          </div> </div> <div class="dim" id="bkStatus" style="font-size:14px;color:var(--text3);margin-top:8px"></div> </div>

      <div class="si-log"><h3 style="font-size:15px;color:var(--text)">${esc(window.t('improve.auto_title'))}${infoBtn()}</h3>${infoBody(esc(window.t('cs.ln_chat_note')))}<div id="lnChat"><div class="pg-loading">${esc(window.t('common.loading'))}</div></div></div>
      <div class="si-log"><h3 style="font-size:15px;color:var(--text)">${esc(window.t('cs.ln_review_head'))}</h3><div id="lnReview"><div class="pg-loading">${esc(window.t('common.loading'))}</div></div></div>
      <div class="si-log"><h3 style="font-size:15px;color:var(--text)">${esc(window.t('cs.ln_log_head'))}</h3><div id="lnLog"><div class="pg-loading">${esc(window.t('common.loading'))}</div></div></div>
    </div>`;

		let cur = {
			enabled: !!conf.enabled,
			mode: conf.mode || 'dry-run',
			caps: {
				memory: !!abilities.memory,
				wiki: !!abilities.wiki,
				skill: !!abilities.skill,
				agent: !!abilities.agent,
				workflow: !!abilities.workflow,
				task: !!abilities.task,
			},
			curator: !!(conf.curator || {}).enabled,
		};
		const modeDescNode = el.querySelector('#lnModeDesc');
		el.querySelectorAll('#lnModes .si-chip').forEach(
			(col) =>
				(col.onclick = () => {
					cur.mode = col.dataset.mode;
					el.querySelectorAll('#lnModes .si-chip').forEach((val) =>
						val.classList.toggle('sel', val === col),
					);
					modeDescNode.textContent = (MODE_LIST.find((match) => match[0] === cur.mode) ||
						MODE_LIST[0])[2];
				}),
		);
		el.querySelectorAll('#lnCaps .si-chip').forEach(
			(col) =>
				(col.onclick = () => {
					const key = col.dataset.cap;
					cur.caps[key] = !cur.caps[key];
					col.classList.toggle('sel', cur.caps[key]);
					col.textContent = (cur.caps[key] ? '● ' : '○ ') + col.textContent.slice(2);
				}),
		);
		const activeBtn = el.querySelector('#lnCurator');
		activeBtn.onclick = () => {
			cur.curator = !cur.curator;
			activeBtn.classList.toggle('sel', cur.curator);
			activeBtn.textContent = cur.curator
				? '● ' + window.t('settings.tag_on')
				: '○ ' + window.t('settings.tag_off');
		};
		const enableBtn = el.querySelector('#lnEnabled');
		enableBtn.onclick = async () => {
			if (!cur.enabled) {
				enableBtn.textContent = window.t('cs.ln_gitinit');
				let resp = {};
				try {
					resp = await (
						await fetch('/learn/enable', {
							method: 'POST',
							body: (() => {
								const file = new FormData();
								file.append('brain', fbrain());
								return file;
							})(),
						})
					).json();
				} catch {}
				cur.enabled = true;
				el.querySelector('#lnEnableNote').textContent = resp.note || window.t('cs.ln_enabled_ok');
			} else {
				cur.enabled = false;
				const file = new FormData();
				file.append('enabled', '0');
				file.append('brain', fbrain());
				await fetch('/learn/config', { method: 'POST', body: file });
			}
			enableBtn.classList.toggle('sel', cur.enabled);
			enableBtn.textContent = cur.enabled
				? '● ' + window.t('cs.ln_on')
				: '○ ' + window.t('cs.ln_off');
		};

		async function save() {
			const file = new FormData();
			file.append('enabled', cur.enabled ? '1' : '0');
			file.append('mode', cur.mode);
			file.append('cap_memory', cur.caps.memory ? '1' : '0');
			file.append('cap_wiki', cur.caps.wiki ? '1' : '0');
			file.append('cap_skill', cur.caps.skill ? '1' : '0');
			file.append('cap_agent', cur.caps.agent ? '1' : '0');
			file.append('cap_workflow', cur.caps.workflow ? '1' : '0');
			file.append('cap_task', cur.caps.task ? '1' : '0');
			file.append('curator_enabled', cur.curator ? '1' : '0');
			file.append('brain', fbrain());
			return (await fetch('/learn/config', { method: 'POST', body: file })).json();
		}
		el.querySelector('#lnSave').onclick = async () => {
			const btn = el.querySelector('#lnSave');
			btn.textContent = window.t('settings.saving');
			await save();
			btn.innerHTML = CHECK_ICON + ' ' + window.t('proj.instr_saved');
			setTimeout(() => (btn.innerHTML = SAVE_ICON + ' ' + window.t('cs.ln_save_cfg')), 1500);
		};
		const brainForm = () => {
			const file = new FormData();
			file.append('brain', fbrain());
			return file;
		};
		el.querySelector('#lnRun').onclick = async () => {
			const btn = el.querySelector('#lnRun');
			btn.disabled = true;
			btn.textContent = window.t('cs.ln_learning');
			await save();
			await fetch('/learn/run-now', { method: 'POST', body: brainForm() });
			setTimeout(() => {
				btn.disabled = false;
				btn.textContent = '▶ ' + window.t('cs.ln_run_now');
				loadAll();
			}, 2500);
		};
		el.querySelector('#lnCuratorRun').onclick = async () => {
			const btn = el.querySelector('#lnCuratorRun');
			btn.disabled = true;
			btn.textContent = window.t('cs.ln_cleaning');
			await fetch('/learn/curator-now', { method: 'POST', body: brainForm() });
			setTimeout(() => {
				btn.disabled = false;
				btn.innerHTML = ic('brush-cleaning') + ' ' + window.t('cs.ln_curator_now');
				loadAll();
			}, 2500);
		};
		el.querySelector('#lnStop').onclick = async () => {
			await fetch('/learn/stop', { method: 'POST' });
		};
		el.querySelector('#lnUndo').onclick = async () => {
			if (!confirm(window.t('cs.ln_undo_confirm'))) return;
			const btn = el.querySelector('#lnUndo');
			btn.disabled = true;
			btn.textContent = window.t('cs.ln_undoing');
			let resp = {};
			try {
				resp = await (await fetch('/learn/undo', { method: 'POST', body: brainForm() })).json();
			} catch (err) {
				resp = { error: err.message };
			}
			btn.disabled = false;
			btn.textContent = '↶ ' + window.t('cs.ln_undo');
			alert(
				resp.ok
					? window.t('cs.ln_undo_ok') + (resp.subject || resp.reverted)
					: window.t('cs.ln_undo_err') + (resp.error || '?'),
			);
			loadAll();
		};

		// Learning from chat: what Naota changed on its own; undo, or apply in "Đề xuất" mode.
		async function loadChat() {
			const pane = el.querySelector('#lnChat');
			let data = {};
			try {
				data = await (await fetch(`/auto-learning?brain=${encodeURIComponent(fbrain())}`)).json();
			} catch {}
			if (!data.ok) {
				pane.innerHTML = '';
				return;
			}
			const stat = data.stats || {},
				isOpen = Object.values(stat.mistakes || {}).reduce((anchor, btn) => anchor + btn, 0);
			const header = `<div class="dim" style="color:var(--text3)">${esc(
				window
					.t('improve.auto_stats')
					.replace('{p}', stat.pending || 0)
					.replace('{m}', isOpen),
			)}</div>`;
			const lines = (data.history || []).slice(0, 10);
			if (!lines.length) {
				pane.innerHTML =
					header +
					`<div class="dim" style="color:var(--text3)">${esc(window.t('improve.auto_empty'))}</div>`;
				return;
			}
			const KIND = {
				skill: window.t('improve.auto_kind_skill'),
				agent: window.t('improve.auto_kind_agent'),
				workflow: window.t('improve.auto_kind_workflow'),
			};
			const STATE = {
				undone: window.t('improve.auto_undone'),
				applied: window.t('improve.auto_applied'),
				proposed: window.t('improve.auto_proposed'),
				running: window.t('improve.auto_running'),
				failed: window.t('improve.auto_failed'),
				skipped: window.t('improve.auto_skipped'),
				kept: window.t('improve.auto_kept'),
			};
			pane.innerHTML =
				header +
				lines
					.map((resp) => {
						const which =
							(KIND[resp.kind] || resp.kind) +
							' ' +
							resp.slug +
							(resp.kind === 'workflow' ? ' #' + (resp.step + 1) : '');
						const st = resp.undone_at
							? 'undone'
							: resp.applied
								? 'applied'
								: resp.proposed
									? 'proposed'
									: resp.state === 'running'
										? 'running'
										: resp.state === 'failed'
											? 'failed'
											: resp.state === 'skipped'
												? 'skipped'
												: 'kept';
						const action = resp.proposed
							? `<button class="s-btn-ghost" data-al-apply="${esc(resp.id)}">${esc(window.t('improve.auto_apply'))}</button>`
							: resp.applied && !resp.undone_at
								? `<button class="s-btn-ghost" data-al-undo="${esc(resp.id)}">${esc(window.t('improve.auto_undo'))}</button>`
								: '';
						return `<div class="le">${esc(new Date(resp.started_at * 1000).toLocaleString())} · <b>${esc(which)}</b> · ${esc(STATE[st])} ${action}</div>`;
					})
					.join('');
			const post = async (key, action) => {
				await fetch(
					`/auto-learning/${encodeURIComponent(key)}/${action}?brain=${encodeURIComponent(fbrain())}`,
					{
						method: 'POST',
						headers: { 'Content-Type': 'application/json' },
						body: JSON.stringify({ event_key: `ln-${action}-${key}` }),
					},
				);
				loadChat();
			};
			pane
				.querySelectorAll('[data-al-apply]')
				.forEach((btn) => (btn.onclick = () => post(btn.dataset.alApply, 'apply')));
			pane
				.querySelectorAll('[data-al-undo]')
				.forEach((btn) => (btn.onclick = () => post(btn.dataset.alUndo, 'undo')));
		}
		async function loadMetrics() {
			let match = {};
			try {
				match = await (await fetch(`/learn/metrics?brain=${encodeURIComponent(fbrain())}`)).json();
			} catch {}
			el.querySelector('#lnMetrics').innerHTML =
				`<b>${esc(window.t('cs.ln_m_head'))}</b> · ${esc(window.t('cs.ln_m_facts'))}: <b>${match.facts ?? '?'}</b> · Wiki: <b>${match.wiki ?? '?'}</b> · MEMORY.md: ${match.memory_bytes || 0}B` +
				` · ${esc(window.t('cs.ln_m_fork'))}: ${match.fork_today ?? 0} · ${esc(window.t('cs.ln_m_token'))}: ${match.token_today ?? 0} · ${esc(window.t('cs.ln_m_commit'))}: ${match.learn_commits ?? 0}`;
		}
		async function loadReview() {
			let data = { commits: [] };
			try {
				data = await (
					await fetch(`/learn/review?brain=${encodeURIComponent(fbrain())}&limit=60`)
				).json();
			} catch {}
			const pane = el.querySelector('#lnReview');
			if (!data.git_repo) {
				pane.innerHTML = `<div class="dim" style="color:var(--warn-ink)">${esc(window.t('cs.ln_no_git'))}</div>`;
				return;
			}
			pager(
				pane,
				data.commits || [],
				6,
				(lines) =>
					lines
						.map((col) => {
							const time = col.ts ? new Date(col.ts * 1000).toLocaleString() : '';
							const fileList = (col.files || [])
								.slice(0, 6)
								.map((file) => `<code style="font-size:11px">${esc(file)}</code>`)
								.join(' ');
							return `<div class="le"><b>${esc(col.subject)}</b> <span class="dim" style="color:var(--text3)">${esc(col.hash)} · ${esc(time)}</span><br>${fileList}</div>`;
						})
						.join(''),
				`<div class="dim" style="color:var(--text3)">${esc(window.t('cs.ln_no_commit'))}</div>`,
			);
		}
		async function loadLog() {
			let data = { entries: [] };
			try {
				data = await (
					await fetch(`/learn/log?brain=${encodeURIComponent(fbrain())}&limit=200`)
				).json();
			} catch {}
			pager(
				el.querySelector('#lnLog'),
				data.entries || [],
				10,
				(lines) => lines.map((ev) => `<div class="le">${esc(ev)}</div>`).join(''),
				`<div class="dim" style="color:var(--text3)">${esc(window.t('cs.ln_no_learn_log'))}</div>`,
			);
		}
		let bkAutoOn = false,
			bkAnhOn = false,
			backupManualShow = false;
		const chipText = (enabled) =>
			enabled ? '● ' + window.t('settings.tag_on') : '○ ' + window.t('settings.tag_off');
		const backupAutoButton = el.querySelector('#bkAuto');
		const bkAnhBtn = el.querySelector('#bkAnh');
		backupAutoButton.onclick = async () => {
			bkAutoOn = !bkAutoOn;
			backupAutoButton.classList.toggle('sel', bkAutoOn);
			backupAutoButton.textContent = chipText(bkAutoOn);
			await bkSaveCfg();
		};
		bkAnhBtn.onclick = async () => {
			bkAnhOn = !bkAnhOn;
			bkAnhBtn.classList.toggle('sel', bkAnhOn);
			bkAnhBtn.textContent = chipText(bkAnhOn);
			await bkSaveCfg();
		};
		el.querySelector('#bkInterval').onchange = () => bkSaveCfg();
		function backupShowManual(enabled) {
			backupManualShow = !!enabled;
			el.querySelector('#bkManual').hidden = !backupManualShow;
			if (backupManualShow) el.querySelector('#bkRepo').focus();
		}
		el.querySelector('#bkManualClose').onclick = () => backupShowManual(false);
		async function bkSaveCfg() {
			const file = new FormData();
			file.append('repo_url', el.querySelector('#bkRepo').value.trim());
			const tok = el.querySelector('#bkToken').value.trim();
			if (tok && !tok.startsWith('••••')) file.append('token', tok); // chỉ gửi token mới, không gửi chuỗi che
			file.append('branch', el.querySelector('#bkBranch').value.trim() || 'main');
			file.append('interval_hours', el.querySelector('#bkInterval').value || '6');
			file.append('enabled', bkAutoOn ? '1' : '0');
			file.append('sync_images', bkAnhOn ? '1' : '0');
			return (await fetch('/backup/config', { method: 'POST', body: file })).json();
		}
		el.querySelector('#bkSave').onclick = async () => {
			const btn = el.querySelector('#bkSave');
			btn.textContent = window.t('settings.saving');
			if (el.querySelector('#bkRepo').value.trim()) bkAutoOn = true;
			await bkSaveCfg();
			el.querySelector('#bkToken').value = '';
			btn.innerHTML = SAVE_ICON + ' ' + window.t('cs.ln_save_cfg');
			backupShowManual(false);
			loadBackup();
		};
		el.querySelector('#bkTest').onclick = async () => {
			const btn = el.querySelector('#bkTest');
			btn.disabled = true;
			btn.textContent = window.t('cs.bk_checking');
			await bkSaveCfg();
			let resp = {};
			try {
				resp = await (await fetch('/backup/test', { method: 'POST' })).json();
			} catch (err) {
				resp = { error: err.message };
			}
			btn.disabled = false;
			btn.innerHTML = ic('plug') + ' ' + window.t('cs.bk_test_conn');
			el.querySelector('#bkStatus').innerHTML = resp.ok
				? `<span style="color:var(--green)">${CHECK_ICON} ${esc(window.t('cs.bk_test_ok'))}</span>`
				: `<span style="color:var(--red)">${ic('circle-x')} ${esc(resp.error || window.t('cs.bk_conn_err'))}</span>`;
		};
		async function bkSyncNow() {
			const btn = el.querySelector('#bkNow');
			btn.disabled = true;
			btn.textContent = window.t('cs.bk_syncing');
			el.querySelector('#bkStatus').textContent = window.t('cs.bk_syncing');
			let resp = {};
			try {
				resp = await (await fetch('/backup/now', { method: 'POST', body: brainForm() })).json();
			} catch (err) {
				resp = { error: err.message };
			}
			btn.disabled = false;
			btn.textContent = '⇅ ' + window.t('cs.bk_sync_now');
			if (resp.ok) {
				const pieces = [];
				if (resp.applied) pieces.push(window.t('cs.bk_applied', { so: resp.applied }));
				if (resp.deleted) pieces.push(window.t('cs.bk_deleted', { so: resp.deleted }));
				if (resp.pushed) pieces.push(window.t('cs.bk_pushed'));
				if (resp.restored) pieces.push(window.t('cs.bk_restored'));
				const cfgv = (resp.conflicts || []).length
					? ` · <span style="color:var(--warn-ink)">${WARN_ICON} ${esc(window.t('cs.bk_conflicts', { so: resp.conflicts.length }))} (${esc(window.t('cs.bk_see'))} ${esc(
							resp.conflicts
								.slice(0, 3)
								.map((col) => col.path)
								.join(', '),
						)}${resp.conflicts.length > 3 ? '...' : ''})</span>`
					: '';
				const mq = resp.media_bo_qua
					? `<div style="color:var(--text3);font-size:12.5px;margin-top:3px">${esc(window.t('cs.bk_skipped', { so: resp.media_bo_qua }))}${resp.media_bytes ? ' (' + _humanSize(resp.media_bytes) + ')' : ''} ${esc(bkAnhOn ? window.t('cs.bk_skip_why_img') : window.t('cs.bk_skip_why_txt'))}${esc(window.t('cs.bk_skip_tail'))}</div>`
					: '';
				el.querySelector('#bkStatus').innerHTML =
					`<span style="color:var(--green)">${CHECK_ICON} ${esc(window.t('cs.bk_sync_done'))}${pieces.length ? ' - ' + esc(pieces.join(', ')) : ' - ' + esc(window.t('cs.bk_synced_same'))}.</span>${cfgv}${mq}`;
			} else {
				el.querySelector('#bkStatus').innerHTML =
					`<span style="color:var(--red)">${ic('circle-x')} ${esc(resp.error || window.t('app.err_low'))}</span>`;
			}
		}
		el.querySelector('#bkNow').onclick = async () => {
			await bkSaveCfg();
			await bkSyncNow();
		};
		async function loadBackup(after) {
			let str = {},
				github = {};
			try {
				[str, github] = await Promise.all([
					fetch(`/backup/status?brain=${encodeURIComponent(fbrain())}`).then((resp) => resp.json()),
					fetch('/github/status')
						.then((resp) => resp.json())
						.catch(() => ({})),
				]);
			} catch {
				return;
			}
			if (!el.isConnected) return;
			el.querySelector('#bkRepo').value = str.repo_url || '';
			el.querySelector('#bkBranch').value = str.branch || 'main';
			el.querySelector('#bkInterval').value = str.interval_hours || 6;
			if (str.token_set && !el.querySelector('#bkToken').value)
				el.querySelector('#bkToken').placeholder = window.t('cs.bk_token_saved_ph');
			bkAutoOn = !!str.enabled;
			backupAutoButton.classList.toggle('sel', bkAutoOn);
			backupAutoButton.textContent = chipText(bkAutoOn);
			bkAnhOn = !!str.sync_images;
			bkAnhBtn.classList.toggle('sel', bkAnhOn);
			bkAnhBtn.textContent = chipText(bkAnhOn);
			el.querySelector('#bkCfg').hidden = !str.ready;
			if (str.repo_url && str.token_source === 'token' && !github.connected)
				backupManualShow = true;
			el.querySelector('#bkManual').hidden = !backupManualShow;
			if (window.NaotaBackupLink) {
				window.NaotaBackupLink.mount(el.querySelector('#bkLink'), str, github, {
					showManual: backupShowManual,
					onChange: () => loadBackup(),
					onLinked: () => {
						backupShowManual(false);
						loadBackup(() => bkSyncNow());
					},
				});
			}
			const time = str.last_backup
				? new Date(str.last_backup * 1000).toLocaleString()
				: window.t('cs.bk_never');
			const gitNote = str.has_git ? '' : ' · ' + WARN_ICON + ' ' + window.t('cs.bk_no_git');
			const brainsNote =
				str.brains_count != null
					? ` · ${window.t('cs.bk_brains_count', { so: str.brains_count })}`
					: '';
			el.querySelector('#bkStatus').innerHTML =
				str.repo_url || !str.has_git
					? `${esc(window.t('cs.bk_last'))} ${esc(time)}${str.last_status ? ' · ' + esc(str.last_status) : ''}${brainsNote}${gitNote}`
					: '';
			if (typeof after === 'function') after();
		}
		const backupOnGh = () => {
			if (el.isConnected) loadBackup();
			else window.removeEventListener('naota:github-connected', backupOnGh);
		};
		window.addEventListener('naota:github-connected', backupOnGh);

		function loadAll() {
			loadMetrics();
			loadChat();
			loadReview();
			loadLog();
			loadBackup();
		}
		loadAll();
	}

	async function freshSettings() {
		try {
			const control = new AbortController();
			const tm = setTimeout(() => control.abort(), 6000);
			const resp = await fetch('/settings', { signal: control.signal });
			clearTimeout(tm);
			_settings = await resp.json();
		} catch {
			/* giữ _settings cũ */
		}
		return _settings || {};
	}

	async function paintOverview(node) {
		node.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const str = await freshSettings();
		const match = str.model || {};
		const _mainP =
			(match.providers || []).find((entry) => entry.id === (match.main || {}).provider) || {};
		const eng =
			(_mainP.label || (match.main || {}).provider || '-') +
			(_mainP.kind === 'api'
				? ' ' + window.t('cs.ov_eng_api')
				: _mainP.kind
					? ' ' + window.t('cs.ov_eng_cli')
					: '');
		const activeModel = (match.main || {}).model || window.t('cs.ov_model_default');
		const tgInfo = str.telegram || {};
		const dash = str.dashboard || {};
		const googleOn = dash.graph_enabled !== false;
		node.innerHTML = `
      <div class="cview-section"> <h3>${esc(window.t('cs.ov_version'))}</h3>
        <div class="gcard" style="max-width:640px"> <div class="gcard-top"><span class="gcard-name">NAOTA</span><span class="gcard-tag" id="ovVerTag">…</span></div>
          <div class="gcard-meta" id="ovVerMeta">${esc(window.t('cs.ov_checking'))}</div>
          <div id="ovVerChangelog" style="display:none;margin:8px 0;padding:8px 10px;border-left:3px solid var(--accent,var(--accent));background:rgba(120,140,160,.08);border-radius:6px;font-size:13px;line-height:1.6"></div> <div class="js-actions"> <button class="gcard-btn ghost" id="ovVerCheck">${esc(window.t('cs.ov_recheck'))}</button>
            <button class="gcard-btn" id="ovVerUpdate" style="display:none">${ic('upload-cloud')} ${esc(window.t('cs.ov_update_now'))}</button>
          </div> <div id="ovVerProgress" style="display:none;margin-top:10px"></div> <div class="gcard-meta" id="ovVerStatus"></div> <div id="ovVerRollback" style="display:none;margin-top:10px;padding:10px;border:1px solid var(--red);border-radius:8px;background:rgba(200,80,80,.08);font-size:13px;line-height:1.6"></div> </div> </div> <div class="cview-section"> <h3>${esc(window.t('nav.group.he_thong'))}</h3>
        <div class="cgrid"> <div class="gcard"><div class="gcard-top"><span class="gcard-name">Engine</span></div><div class="gcard-meta">${esc(eng)}</div></div> <div class="gcard"><div class="gcard-top"><span class="gcard-name">Model</span></div><div class="gcard-meta">${esc(activeModel)}</div></div>
          <div class="gcard"><div class="gcard-top"><span class="gcard-name">${esc(window.t('cs.ac_ws_head'))}</span></div><div class="gcard-meta">${esc(str.workspace_name || 'NAOTA')}</div></div>
          <div class="gcard"><div class="gcard-top"><span class="gcard-name">Telegram</span></div><div class="gcard-meta">${tgInfo.enabled ? '● ' + esc(window.t('settings.tag_on')) : '○ ' + esc(window.t('settings.tag_off'))}${tgInfo.chat_id ? ' · ' + esc(tgInfo.chat_id) : ''}</div></div>
        </div> </div> <div class="cview-section"> <h3>${esc(window.t('cs.ov_perf'))}</h3>
        <div class="cgrid"> <div class="gcard"> <div class="gcard-top"><span class="gcard-name">${esc(window.t('cs.ov_graph'))}</span><span class="gcard-tag">${googleOn ? esc(window.t('cs.st_on_low')) : esc(window.t('cs.st_off_low'))}</span></div>
            <div class="gcard-meta">${esc(window.t('cs.ov_graph_desc'))}</div>
            <div class="js-actions"> <button class="gcard-btn ${googleOn ? 'ghost' : ''}" id="ovGraphToggle">${googleOn ? esc(window.t('cs.ov_graph_off')) : esc(window.t('cs.ov_graph_on'))}</button>
            </div> </div> </div> </div> <div class="cview-section" id="ovAutostartSec" style="display:none"> <h3>${esc(window.t('cs.ov_autostart'))}</h3>
        <div class="cgrid"> <div class="gcard"> <div class="gcard-top"><span class="gcard-name">${esc(window.t('cs.ov_autostart_name'))}</span><span class="gcard-tag" id="ovAutoTag">…</span></div>
            <div class="gcard-meta" id="ovAutoMeta">${esc(window.t('cs.ov_checking2'))}</div>
            <button class="gcard-btn" id="ovAutoToggle" style="display:none"></button> <div class="gcard-meta" id="ovAutoStatus" style="margin-top:8px"></div> </div> </div> </div> <div class="cview-section"> <h3>${esc(window.t('cs.ov_struct'))}</h3>
        <div class="cgrid"> <div class="gcard"> <div class="gcard-top"><span class="gcard-name">${esc(window.t('cs.ov_migrate_name'))}</span></div>
            <div class="gcard-meta">${esc(window.t('cs.ov_migrate_desc_a'))} <code>agents/ workflows/ memory/ skills/</code> ${esc(window.t('cs.ov_migrate_desc_b'))}</div>
            <button class="gcard-btn" id="ovMigrate">${esc(window.t('cs.ov_migrate_btn'))}</button>
            <div class="gcard-meta" id="ovMigrateResult" style="margin-top:8px"></div> </div> </div> </div>`;
		const modeLbl = (jj) =>
			jj.mode === 'docker'
				? 'Docker / VPS'
				: jj.mode === 'windows'
					? 'Windows'
					: jj.platform === 'mac'
						? 'macOS'
						: 'Linux';
		const UPD_STEPS = [
			{ key: 'preparing', label: window.t('cs.upd_step_prepare') },
			{ key: 'pulling', label: window.t('cs.upd_step_pull') },
			{ key: 'installing', label: window.t('cs.upd_step_install') },
			{ key: 'restarting', label: window.t('cs.upd_step_restart') },
			{ key: 'health_check', label: window.t('cs.upd_step_health') },
			{ key: 'done', label: window.t('cs.upd_step_done') },
		];
		function updateStepIndex(stage) {
			if (stage === 'rolling_back') return 4; // vẫn ở giai đoạn kiểm tra/khôi phục
			const idx = UPD_STEPS.findIndex((text) => text.key === stage);
			return idx < 0 ? 0 : idx;
		}
		function paintProgress(stage, additional) {
			const pane = document.getElementById('ovVerProgress');
			if (!pane) return;
			pane.style.display = '';
			const index = updateStepIndex(stage);
			const dots = UPD_STEPS.map((text, idx) => {
				const mark =
					idx < index
						? OK_ICON
						: idx === index
							? ic('loader', { cls: 'ic-spin' })
							: ic('circle', { cls: 'ic-dim' });
				const ww = idx === index ? 'font-weight:600' : 'opacity:.7';
				return `<span style="${ww}">${mark} ${esc(text.label)}</span>`;
			}).join('<span style="opacity:.4"> → </span>');
			pane.innerHTML =
				`<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:13px">${dots}</div>` +
				(stage === 'rolling_back'
					? `<div style="margin-top:6px;color:var(--red)">↩ ${esc(window.t('cs.upd_rolling'))}</div>`
					: '') +
				(additional ? `<div style="margin-top:6px;opacity:.85">${esc(additional)}</div>` : '');
		}
		async function ovLoadVersion() {
			const badge = document.getElementById('ovVerTag');
			const info = document.getElementById('ovVerMeta');
			const update = document.getElementById('ovVerUpdate');
			const classes = document.getElementById('ovVerChangelog');
			if (!badge) return;
			info.textContent = window.t('cs.upd_checking');
			let jj = {};
			try {
				jj = await (await fetch('/version', { cache: 'no-store' })).json();
			} catch {
				info.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ov_check_net'));
				return;
			}
			badge.textContent = 'v' + (jj.current || '?');
			window._ovVerCur = jj.current || '';
			window._ovVerPrev = jj.previous_version || '';
			window._ovVerMode = jj.mode || '';
			const modelList = modeLbl(jj) || jj.mode || '';
			if (classes) {
				classes.style.display = 'none';
				classes.innerHTML = '';
			}
			if (jj.update_available) {
				const root =
					'🆕 ' +
					esc(window.t('cs.upd_have_new')) +
					' <b>v' +
					esc(jj.latest) +
					'</b> ' +
					esc(window.t('cs.upd_running', { ver: jj.current })) +
					' · ' +
					esc(modelList);
				if (jj.can_self_update) {
					info.innerHTML = root;
					update.style.display = '';
					ovLoadChangelogSnippet(jj.current);
				} else {
					info.innerHTML =
						root +
						'<div style="margin-top:8px;line-height:1.55">↻ ' +
						esc(window.t('cs.ov_rd_a')) +
						' <b>Redeploy</b>' +
						esc(window.t('cs.ov_rd_b')) +
						' <b>Redeploy</b> ' +
						esc(window.t('cs.ov_rd_c')) +
						' <code>docker compose up -d --pull always</code>. ' +
						esc(window.t('cs.ov_rd_d')) +
						' <code>:' +
						esc(jj.previous_version || window.t('cs.ov_rd_oldver')) +
						'</code> ' +
						esc(window.t('cs.ov_rd_e')) +
						'</div>';
					update.style.display = 'none';
					ovLoadChangelogSnippet(jj.current);
				}
			} else if (jj.latest) {
				info.innerHTML =
					OK_ICON +
					' ' +
					esc(window.t('cs.upd_latest', { ver: jj.current })) +
					' · ' +
					esc(modelList);
				update.style.display = 'none';
			} else {
				info.innerHTML =
					'v' +
					esc(jj.current) +
					' · ' +
					esc(modelList) +
					(jj.error ? ' · ' + esc(window.t('cs.upd_nocompare')) : '');
				update.style.display = 'none';
			}
		}
		async function ovLoadChangelogSnippet(active) {
			const classes = document.getElementById('ovVerChangelog');
			if (!classes) return;
			let data = {};
			try {
				data = await (await fetch('/changelog', { cache: 'no-store' })).json();
			} catch {
				return;
			}
			const latest = (data.releases || []).filter((resp) => !resp.installed).slice(0, 3);
			if (!latest.length) return;
			classes.style.display = '';
			classes.innerHTML =
				'<b>' +
				esc(window.t('cs.upd_whatsnew')) +
				'</b><br>' +
				latest
					.map((resp) => {
						const list = (resp.sections || []).flatMap((text) => text.items || []).slice(0, 4);
						return (
							"<div style='margin-top:4px'>v" +
							esc(resp.version) +
							(resp.date ? ' · ' + esc(resp.date) : '') +
							'</div>' +
							"<ul style='margin:2px 0 0 16px;padding:0'>" +
							list.map((entry) => '<li>' + esc(entry) + '</li>').join('') +
							'</ul>'
						);
					})
					.join('');
		}
		const versionCheck = document.getElementById('ovVerCheck');
		if (versionCheck) versionCheck.onclick = ovLoadVersion;
		const versionUpdate = document.getElementById('ovVerUpdate');
		if (versionUpdate)
			versionUpdate.onclick = async () => {
				if (!confirm(window.t('cs.ov_upd_confirm'))) return;
				const stat = document.getElementById('ovVerStatus');
				const radio = document.getElementById('ovVerRollback');
				const prevCurrent = window._ovVerCur || '';
				versionUpdate.disabled = true;
				if (radio) {
					radio.style.display = 'none';
					radio.innerHTML = '';
				}
				paintProgress('preparing', window.t('cs.upd_preparing'));
				stat.textContent = '';
				let answer;
				try {
					answer = await (await fetch('/update', { method: 'POST' })).json();
				} catch {
					answer = { ok: true, _dropped: true };
				} // đứt kết nối = server đang restart
				if (answer && answer.ok === false) {
					versionUpdate.disabled = false;
					paintProgress('preparing', '');
					document.getElementById('ovVerProgress').style.display = 'none';
					stat.innerHTML =
						WARN_ICON +
						' ' +
						esc(answer.error || window.t('cs.upd_failed')) +
						(answer.manual
							? ' ' + esc(window.t('cs.upd_run')) + ' <code>' + esc(answer.manual) + '</code>'
							: '');
					return;
				}
				stat.innerHTML =
					ic('loader', { cls: 'ic-spin' }) + ' ' + esc(window.t('cs.upd_running_now'));
				window.__naotaUpdating = true;
				const startAt = Date.now();
				let bigNote = false;
				const watch = setInterval(async () => {
					const elapsed = Date.now() - startAt;
					if (elapsed >= UPD_LONG_MS && !bigNote) {
						bigNote = true;
						stat.innerHTML =
							ic('loader', { cls: 'ic-spin' }) + ' ' + esc(window.t('cs.upd_pulling_long'));
					}
					let text = null;
					try {
						text = await (await fetch('/update/status', { cache: 'no-store' })).json();
					} catch {
						text = null;
					}
					if (text && text.state && text.state.phase) {
						const placeholder = text.state.phase,
							resp = text.state.result;
						const stashNote = text.state.stashed
							? ic('package') + ' ' + window.t('cs.ov_stashed')
							: '';
						paintProgress(placeholder, stashNote);
						if (resp === 'success') {
							clearInterval(watch);
							stat.innerHTML = OK_ICON + ' ' + esc(window.t('cs.upd_done_reload'));
							setTimeout(_taiLaiKhiSan, 1500);
							return;
						}
						if (resp === 'rolled_back') {
							clearInterval(watch);
							window.__naotaUpdating = false;
							paintProgress('done', stashNote);
							stat.innerHTML =
								'↩ ' +
								esc(window.t('cs.upd_rb_a')) +
								' <b>' +
								esc(window.t('cs.upd_rb_b')) +
								'</b>.' +
								_updCause(text.state) +
								' ' +
								esc(window.t('cs.upd_see')) +
								' <code>update.log</code>.';
							versionUpdate.disabled = false;
							return;
						}
						if (resp === 'pull_failed' || resp === 'rollback_failed' || resp === 'error') {
							clearInterval(watch);
							window.__naotaUpdating = false;
							const progress = document.getElementById('ovVerProgress');
							if (progress) progress.style.display = 'none';
							stat.innerHTML =
								WARN_ICON +
								' ' +
								esc(text.state.error || window.t('cs.upd_err')) +
								' ' +
								esc(window.t('cs.upd_see')) +
								' <code>update.log</code>.';
							versionUpdate.disabled = false;
							return;
						}
					}
					try {
						const value = await (await fetch('/version', { cache: 'no-store' })).json();
						const flipOk =
							window._ovVerMode === 'docker' || !(text && text.state && text.state.phase);
						if (
							flipOk &&
							value &&
							value.update_available === false &&
							value.current &&
							value.current !== prevCurrent
						) {
							clearInterval(watch);
							stat.innerHTML = OK_ICON + ' ' + esc(window.t('cs.upd_done_reload'));
							setTimeout(_taiLaiKhiSan, 1500);
							return;
						}
					} catch {
						/* server đang restart - chờ tiếp */
					}
					if (elapsed >= UPD_WAIT_MS) {
						clearInterval(watch);
						window.__naotaUpdating = false;
						stat.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.upd_timeout'));
						if (radio && window._ovVerMode === 'docker') {
							const previous = window._ovVerPrev || '';
							radio.style.display = '';
							radio.innerHTML =
								'<b>' +
								esc(window.t('cs.ov_rb_head')) +
								'</b><br>' +
								esc(window.t('cs.ov_rb_pin')) +
								'<br><code>docker compose pull && docker compose up -d</code>' +
								(previous
									? '<br>' +
										esc(window.t('cs.ov_rb_img')) +
										' <code>ghcr.io/vuongtex/naota:' +
										esc(previous) +
										'</code> ' +
										esc(window.t('cs.upd_pin_b'))
									: '');
						}
						versionUpdate.disabled = false;
					}
				}, 3000);
			};
		ovLoadVersion();

		async function ovLoadAutostart() {
			const section = document.getElementById('ovAutostartSec');
			if (!section) return;
			let jj = {};
			try {
				jj = await (await fetch('/autostart', { cache: 'no-store' })).json();
			} catch {
				section.style.display = 'none';
				return;
			}
			if (!jj.supported) {
				section.style.display = 'none';
				return;
			} // Docker/Linux: ẩn hẳn
			section.style.display = '';
			const isOn = !!jj.enabled;
			document.getElementById('ovAutoTag').textContent = isOn
				? jj.ly_do
					? window.t('cs.ov_auto_broken')
					: window.t('cs.ov_auto_on')
				: window.t('cs.ov_auto_off');
			const info = document.getElementById('ovAutoMeta');
			info.innerHTML = isOn
				? esc(window.t('cs.ov_auto_meta_on_a')) +
					' <code>localhost:7777</code> ' +
					esc(window.t('cs.ov_auto_meta_on_b'))
				: esc(window.t('cs.ov_auto_meta_off'));
			if (jj.ly_do)
				info.innerHTML += '<br><span class="dim">' + WARN_ICON + ' ' + esc(jj.ly_do) + '</span>';
			const knob = document.getElementById('ovAutoToggle');
			knob.style.display = '';
			knob.disabled = false;
			const broken = isOn && !!jj.ly_do;
			knob.textContent = window.t(
				broken ? 'cs.ov_auto_btn_fix' : isOn ? 'cs.ov_auto_btn_off' : 'cs.ov_auto_btn_on',
			);
			knob.onclick = async () => {
				knob.disabled = true;
				const stat = document.getElementById('ovAutoStatus');
				stat.textContent = window.t('settings.saving');
				const form = new FormData();
				form.append('enabled', isOn && !broken ? '0' : '1');
				let resp = {};
				try {
					resp = await (await fetch('/autostart', { method: 'POST', body: form })).json();
				} catch (err) {
					resp = { ok: false, error: err.message };
				}
				if (resp.ok) {
					stat.textContent = '';
					ovLoadAutostart();
				} else {
					stat.innerHTML = Icons.warn(resp.error || window.t('app.err_cap'));
					knob.disabled = false;
				}
			};
		}
		ovLoadAutostart();

		const button = document.getElementById('ovGraphToggle');
		if (button)
			button.onclick = async () => {
				button.disabled = true;
				const following = !(str.dashboard && str.dashboard.graph_enabled !== false);
				await saveSetting('dashboard', { graph_enabled: following });
				graphEnabled = following;
				recomputeGraph();
				paintOverview(node);
			};
		const migration = document.getElementById('ovMigrate');
		if (migration)
			migration.onclick = async () => {
				const brainName = window.currentBrainPath ? currentBrainPath() : 'brain';
				if (!confirm(window.t('cs.ov_mig_confirm'))) return;
				migration.disabled = true;
				migration.textContent = window.t('cs.ov_mig_running');
				const form = new FormData();
				form.append('brain', brainName);
				let resp = {};
				try {
					resp = await (await fetch('/brain/migrate', { method: 'POST', body: form })).json();
				} catch (err) {
					resp = { ok: false, error: err.message };
				}
				const result = document.getElementById('ovMigrateResult');
				if (resp.ok)
					result.innerHTML =
						`${OK_ICON} ${(resp.moved || []).length ? esc(window.t('cs.ov_mig_moved')) + ' ' + esc(resp.moved.join(', ')) : esc(window.t('cs.ov_mig_nothing'))}` +
						((resp.skipped || []).length
							? `<br><span class="dim">${esc(window.t('cs.ov_mig_skipped'))} ${esc(resp.skipped.join('; '))}</span>`
							: '');
				else
					result.innerHTML =
						WARN_ICON +
						' ' +
						esc(window.t('app.err_cap')) +
						': ' +
						esc(resp.error || window.t('cs.ov_unknown'));
				migration.disabled = false;
				migration.textContent = window.t('cs.ov_migrate_btn');
			};
	}

	// ---- Trang Models: (A) Main Model + (B) Providers ----
	// ===== Trang Models: hai tab =====
	// Cloud (nhà cung cấp gọi qua mạng) và Local (Ollama chạy trên máy). Tách vì hai bên trả
	// lời hai câu hỏi khác nhau - "dùng khoá của ai" với "máy nào chạy, model nào vừa sức" -
	// và nhồi chung một trang thì phần Local bị đẩy xuống dưới mười cái card không liên quan.
	// Tab đang chọn giữ trong biến module: nó là chỗ đứng trên MỘT máy, không phải cấu hình.
	let _modelTab = 'cloud';

	async function renderModels(node) {
		const tab = (key, icon, label) =>
			`<button class="mtab${_modelTab === key ? ' act' : ''}" data-mtab="${key}" type="button">` +
			ic(icon) +
			' ' +
			esc(label) +
			'</button>';
		node.innerHTML =
			'<div class="mtabs">' +
			tab('cloud', 'globe', t('models.tab_cloud')) +
			tab('local', 'cpu', t('models.tab_local')) +
			'</div><div class="mtab-pane" id="mTabPane"></div>';
		node.querySelectorAll('.mtab').forEach((btn) => {
			btn.onclick = () => {
				_modelTab = btn.dataset.mtab;
				renderModels(node);
			};
		});
		const panel = node.querySelector('#mTabPane');
		if (_modelTab === 'local') await renderModelsLocalTab(panel);
		else await renderModelsCloudTab(panel);
	}

	// ===== Tab Local Model (Ollama chạy trên máy) =====
	// HAI trạng thái chứ không ba như bản demo. Demo có "đang cài Ollama" vì nó giả định Naota
	// tự chạy được lệnh cài trên máy người dùng - chỉ đúng khi Naota chạy native. Bản Docker/VPS
	// không có quyền, cũng không có đường, chạy lệnh trên máy vật lý của người ta. Nên ở đây
	// chỉ còn: CHƯA NỐI (hiện lệnh cài để người dùng tự chạy trong terminal máy thật) và ĐÃ NỐI.
	const OL_LENH = {
		linux: 'curl -fsSL https://ollama.com/install.sh | sh',
		mac: 'brew install ollama',
		windows: 'winget install Ollama.Ollama',
	};
	// Lệnh cài theo máy. Mac có thêm lời nhắc cách hai (tải .dmg) ở đuôi, viết dạng chú thích
	// shell nên dán nguyên vào terminal vẫn chạy; câu nhắc đi theo ngôn ngữ giao diện.
	function olLenhCai(stat) {
		const command = OL_LENH[stat.host_platform] || OL_LENH.linux;
		return stat.host_platform === 'mac' ? command + '   # ' + t('ol.mac_hint') : command;
	}
	// Bản Docker cần NHIỀU HƠN một lệnh cài. Bản cũ chỉ nói "cài trên máy thật rồi điền địa
	// chỉ", và người dùng dán ngay lệnh đó vào terminal của Naota - dễ hiểu, vì nút copy
	// nằm ngay cạnh mà app thì có sẵn một cái terminal. Nhưng kể cả cài đúng chỗ vẫn còn hai bức
	// tường nữa: Ollama mặc định chỉ nghe 127.0.0.1 nên container không với tới, và không ai
	// đoán được phải điền địa chỉ cầu nối Docker. Thiếu một trong hai là "không nối được" mà
	// không hiểu vì sao.
	// Gắn vào ĐÚNG địa chỉ cầu nối Docker chứ không phải 0.0.0.0: chỉ container trên máy này gọi
	// được, nên không cần bước tường lửa nào nữa. Vụ thật 02/09: Ollama trên VPS đã chạy sẵn,
	// thiếu đúng bước này; mà hướng dẫn cũ bảo mở 0.0.0.0 rồi bật ufw - VPS đó ufw đang tắt,
	// bật mù là có thể tự khoá luôn SSH. Dò không ra cổng thì mới rơi về 0.0.0.0, kèm cảnh báo.
	// Ghi bằng file override thay vì lệnh sửa unit của systemd (mở trình soạn thảo, không dán được).
	function olLenhNghe(stat) {
		const mount = (stat && stat.docker_gateway ? stat.docker_gateway : '0.0.0.0') + ':11434';
		return (
			'sudo mkdir -p /etc/systemd/system/ollama.service.d\n' +
			'printf \'[Service]\\nEnvironment="OLLAMA_HOST=' +
			mount +
			'"\\n\' | sudo tee /etc/systemd/system/ollama.service.d/override.conf\n' +
			'sudo systemctl daemon-reload && sudo systemctl restart ollama'
		);
	}
	// (Hằng OL_DIA_CHI_DOCKER = "http://172.17.0.1:11434" ĐÃ BỎ.) 172.17.0.1 là cổng của mạng
	// bridge MẶC ĐỊNH, chỉ đúng với `docker run` trần. Naota cài bằng compose thì nằm trên mạng
	// riêng của project (172.18.x trở đi), nên con số đó SAI với gần như mọi bản cài - điền
	// đúng theo hướng dẫn vẫn không nối được. Nay server dò cổng thật và trả về `goi_y_endpoint`.

	const OL_LENH_TIM_CONG = 'docker exec naota ip route | grep default';

	function olGb(count) {
		return Math.round((count || 0) * 10) / 10 + ' GB';
	}

	async function renderModelsLocalTab(node) {
		node.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		let stat = {};
		try {
			stat = await (await fetch('/ollama-local/status')).json();
		} catch {
			stat = {};
		}
		if (!stat.reachable) return olVeChuaNoi(node, stat);
		return olVeDaNoi(node, stat);
	}

	function olVeChuaNoi(el, stat) {
		const command = olLenhCai(stat);
		// Docker/VPS: máy chạy Naota KHÔNG phải máy người dùng, nên câu hướng dẫn phải khác hẳn -
		// bảo họ chạy lệnh "trên máy này" là bảo họ cài Ollama vào trong container.
		const far = stat.deploy_mode === 'docker';
		const lenhNghe = olLenhNghe(stat);
		el.innerHTML =
			'<div class="gcard ol-empty">' +
			'<div class="ol-empty-ico">' +
			ic('cpu', { cls: 'ic-xl' }) +
			'</div>' +
			// what Ollama is, the Docker caveat and the VPS how-to fold into (i) blocks.
			'<div class="ol-empty-title">' +
			esc(t('ol.title')) +
			infoBtn() +
			'</div>' +
			infoBody(
				'<div class="ol-empty-desc">' +
					esc(t('ol.desc')) +
					'</div>' +
					(far
						? '<div class="ol-note">' +
							ic('info') +
							'<span>' +
							esc(t('ol.note_docker')) +
							'</span></div>' +
							'<div class="ol-note ol-warn">' +
							ic('triangle-alert') +
							'<span>' +
							esc(t('ol.dk_cham')) +
							'</span></div>'
						: ''),
			) +
			(far
				? ''
				: '<div class="ol-note">' +
					ic('info') +
					'<span>' +
					esc(t('ol.note_native')) +
					'</span></div>') +
			(far
				? // The steps are the action itself, so they stay open; only the firewall caveat folds.
					'<div class="ol-step">' +
					esc(t('ol.dk_title')) +
					'</div>' +
					'<div class="ol-buoc">1. ' +
					esc(t('ol.dk_b1')) +
					'</div>' +
					'<div class="ol-buoc">2. ' +
					esc(t('ol.dk_b2')) +
					'</div>' +
					'<div class="ol-cmd"><code>' +
					esc(command) +
					'</code>' +
					'<button class="gcard-btn ol-copy" type="button">' +
					ic('copy') +
					' ' +
					esc(t('common.copy')) +
					'</button></div>' +
					'<div class="ol-buoc">3. ' +
					esc(t('ol.dk_b3')) +
					'</div>' +
					'<div class="ol-cmd"><code>' +
					esc(lenhNghe) +
					'</code>' +
					'<button class="gcard-btn ol-copy2" type="button">' +
					ic('copy') +
					' ' +
					esc(t('common.copy')) +
					'</button>' +
					infoBtn() +
					'</div>' +
					// The firewall caveat opens from its own (i) next to the command it is about.
					infoBody(
						'<div class="ol-note ol-warn">' +
							ic('shield') +
							'<span>' +
							esc(t('ol.dk_canh_bao')) +
							'</span></div>',
					) +
					'<div class="ol-step">' +
					esc(t('ol.dk_b4')) +
					'</div>'
				: '<div class="ol-step">1. ' +
					esc(t('ol.step_install')) +
					'</div>' +
					'<div class="ol-cmd"><code>' +
					esc(command) +
					'</code>' +
					'<button class="gcard-btn ol-copy" type="button">' +
					ic('copy') +
					' ' +
					esc(t('common.copy')) +
					'</button></div>' +
					'<div class="ol-step">2. ' +
					esc(t('ol.step_endpoint')) +
					'</div>') +
			// ĐIỀN SẴN chứ không để trong placeholder. Đã gặp: "ghi điền địa chỉ này
			// mà không biết là địa chỉ nào" - đúng, vì chữ xám trong ô nhập trông như gợi ý chứ
			// không như một giá trị, lại còn bị ô hẹp cắt cụt giữa chừng. Dò ra được thì điền
			// thẳng vào: người dùng chỉ việc bấm Kết nối.
			'<div class="ol-row">' +
			'<input class="ol-in ol-ep" placeholder="' +
			esc(window.t('cs.ol_ep_ph')) +
			'"' +
			(stat.goi_y_endpoint ? ' value="' + esc(stat.goi_y_endpoint) + '"' : '') +
			'>' +
			'<button class="gcard-btn primary ol-noi" type="button">' +
			esc(t('ol.connect')) +
			'</button>' +
			'</div>' +
			// Dò không ra cổng (mạng Docker lạ, hoặc chạy --network=host) thì nói thẳng là phải
			// tự tìm, kèm đúng một lệnh tìm. Im lặng để ô trống là đẩy người dùng vào ngõ cụt.
			// It is the only instruction for the empty box, so it stays open.
			(far && !stat.goi_y_endpoint
				? '<div class="ol-note ol-warn">' +
					ic('triangle-alert') +
					'<span>' +
					esc(t('ol.dk_khong_do_duoc')) +
					'</span></div>' +
					'<div class="ol-cmd"><code>' +
					esc(OL_LENH_TIM_CONG) +
					'</code>' +
					'<button class="gcard-btn ol-copy3" type="button">' +
					ic('copy') +
					' ' +
					esc(t('common.copy')) +
					'</button></div>'
				: '') +
			(stat.error
				? '<div class="ol-err">' +
					ic('triangle-alert') +
					'<span>' +
					esc(stat.error) +
					'</span>' +
					(far ? infoBtn() : '') +
					'</div>'
				: '') +
			// Đã lưu địa chỉ mà vẫn không nối được thì từ trong container Naota không phân biệt
			// nổi "chưa cài" với "đã chạy nhưng chỉ nghe 127.0.0.1". Máy chủ thì phân biệt được
			// bằng đúng một lệnh - đưa lệnh đó và cách đọc kết quả, thay vì để người dùng đoán.
			(stat.error && far
				? infoBody(
						'<div class="ol-note">' +
							ic('terminal') +
							'<span>' +
							esc(t('ol.dk_chan_doan')) +
							'</span></div>',
					)
				: '') +
			'</div>';
		const cop3 = el.querySelector('.ol-copy3');
		if (cop3)
			cop3.onclick = () => {
				try {
					navigator.clipboard.writeText(OL_LENH_TIM_CONG);
				} catch {}
			};
		const cop = el.querySelector('.ol-copy2');
		if (cop)
			cop.onclick = () => {
				try {
					navigator.clipboard.writeText(lenhNghe);
				} catch {}
			};
		const inp = el.querySelector('.ol-ep');
		const noi = async () => {
			const val = (inp.value || inp.placeholder || '').trim();
			if (!val) return;
			const btn = el.querySelector('.ol-noi');
			btn.disabled = true;
			btn.textContent = t('ol.connecting');
			const form = new FormData();
			form.append('endpoint', val);
			let resp = {};
			try {
				resp = await (await fetch('/ollama-local/endpoint', { method: 'POST', body: form })).json();
			} catch (err) {
				resp = { error: String(err) };
			}
			if (resp.reachable) {
				// Nối được rồi mới cảnh báo: Ollama không có mật khẩu, nên một địa chỉ công khai
				// nghĩa là cả Internet gọi được model đó. Nói lúc này thì người dùng còn nhớ mình
				// vừa gõ gì; nói trong đoạn hướng dẫn phía trên thì ai cũng lướt qua.
				if (resp.canh_bao_cong_khai) alert(t('ol.canh_bao_cong_khai'));
				return renderModelsLocalTab(el);
			}
			btn.disabled = false;
			btn.textContent = t('ol.connect');
			alert(resp.error || t('ol.err_connect'));
			// Địa chỉ đã được lưu dù chưa nối được; vẽ lại để /status trả lỗi kèm dòng chẩn đoán.
			renderModelsLocalTab(el);
		};
		el.querySelector('.ol-noi').onclick = noi;
		inp.onkeydown = (ev) => {
			if (ev.key === 'Enter') {
				ev.preventDefault();
				noi();
			}
		};
		el.querySelector('.ol-copy').onclick = () => {
			try {
				navigator.clipboard.writeText(command);
			} catch {}
		};
	}

	async function olVeDaNoi(node, stat) {
		node.innerHTML =
			'<div class="gcard ol-conn">' +
			'<span class="ol-dot on"></span>' +
			'<div class="grow"><div class="ol-conn-name">' +
			esc(t('ol.connected')) +
			'</div>' +
			'<div class="ol-conn-ep">' +
			esc(stat.endpoint) +
			'</div></div>' +
			'<button class="gcard-btn ol-doi" type="button">' +
			esc(t('ol.change_ep')) +
			'</button>' +
			'</div>' +
			'<div class="ol-sect" id="olSpecs"></div>' +
			'<div class="ol-sect" id="olRec"></div>' +
			'<div class="ol-sect" id="olInst"></div>' +
			'<div class="ol-sect" id="olSearch"></div>';
		node.querySelector('.ol-doi').onclick = async () => {
			if (!confirm(t('ol.confirm_change'))) return;
			const form = new FormData();
			form.append('endpoint', '');
			try {
				await fetch('/ollama-local/endpoint', { method: 'POST', body: form });
			} catch {}
			renderModelsLocalTab(node);
		};
		await Promise.all([olVeSpecs(node), olVeGoiY(node), olVeDaCai(node)]);
		olVeTimKiem(node);
	}

	async function olVeSpecs(node) {
		const mount = node.querySelector('#olSpecs');
		let data = {};
		try {
			data = await (await fetch('/ollama-local/specs')).json();
		} catch {
			return;
		}
		const spinner = data.specs || {};
		const from = spinner.source === 'auto';
		const chip = (icon, label) => '<span class="ol-chip">' + ic(icon) + esc(label) + '</span>';
		let core = '';
		if (spinner.source === 'unknown') {
			// Không đoán bừa: nói thẳng là chưa biết, và vì sao lại chưa biết được.
			// Folded into (i) next to the section title.
			core = infoBody(
				'<div class="ol-note">' +
					ic('triangle-alert') +
					'<span>' +
					esc(t('ol.specs_unknown')) +
					'</span></div>',
			);
		} else {
			core =
				'<div class="ol-chips">' +
				chip('cpu', t('ol.ram') + ': ' + olGb(spinner.ram_gb)) +
				(spinner.has_gpu
					? chip(
							'zap',
							spinner.vram_gb ? 'GPU ' + olGb(spinner.vram_gb) : spinner.gpu_name || 'GPU',
						)
					: chip('circle', t('ol.no_gpu'))) +
				chip(from ? 'circle-check' : 'pencil', from ? t('ol.specs_auto') : t('ol.specs_manual')) +
				'</div>';
		}
		mount.innerHTML =
			'<h3 class="ol-h">' +
			ic('cpu') +
			' ' +
			esc(t('ol.specs_title')) +
			(spinner.source === 'unknown' ? infoBtn() : '') +
			'</h3>' +
			core +
			'<div class="ol-row ol-specs-form">' +
			'<input class="ol-in ol-ram" type="number" min="0" step="1" placeholder="' +
			esc(t('ol.ram_ph')) +
			'" value="' +
			(spinner.ram_gb || '') +
			'">' +
			'<input class="ol-in ol-vram" type="number" min="0" step="1" placeholder="' +
			esc(t('ol.vram_ph')) +
			'" value="' +
			(spinner.vram_gb || '') +
			'">' +
			'<button class="gcard-btn ol-luu-specs" type="button">' +
			esc(t('ol.save_specs')) +
			'</button>' +
			'</div>' +
			'<div class="ol-hint">' +
			esc(t('ol.specs_hint')) +
			'</div>';
		mount.querySelector('.ol-luu-specs').onclick = async () => {
			const ram = parseFloat(mount.querySelector('.ol-ram').value || '0');
			const vram = parseFloat(mount.querySelector('.ol-vram').value || '0');
			const form = new FormData();
			form.append('ram_gb', ram);
			form.append('vram_gb', vram);
			form.append('has_gpu', vram > 0 ? '1' : '0');
			try {
				await fetch('/ollama-local/specs', { method: 'POST', body: form });
			} catch {}
			await olVeSpecs(node);
			await olVeGoiY(node); // gợi ý ăn theo cấu hình, đổi specs mà không vẽ lại là nói dối
		};
	}

	function olTheModel(match, context) {
		const button = match.installed
			? '<span class="ol-done">' + ic('circle-check') + ' ' + esc(t('ol.installed')) + '</span>'
			: '<button class="gcard-btn primary ol-tai" type="button" data-model="' +
				esc(match.name) +
				'">' +
				ic('download') +
				' ' +
				esc(t('ol.pull')) +
				'</button>';
		return (
			'<div class="ol-card" data-model="' +
			esc(match.name) +
			'">' +
			'<div class="ol-card-top"><span class="ol-card-name">' +
			esc(match.name) +
			'</span>' +
			'<span class="ol-card-size">' +
			olGb(match.size_gb) +
			'</span></div>' +
			'<div class="ol-card-desc">' +
			esc(match.description || '') +
			'</div>' +
			(match.note ? '<div class="ol-card-note">' + esc(match.note) + '</div>' : '') +
			'<div class="ol-tags">' +
			(match.tags || []).map((val) => '<span class="ol-tag">' + esc(val) + '</span>').join('') +
			'</div>' +
			'<div class="ol-card-act">' +
			button +
			'</div>' +
			'</div>'
		);
	}

	function olNoiNutTai(mount, finished) {
		mount.querySelectorAll('.ol-tai').forEach((btn) => {
			btn.onclick = () => olTai(btn, finished);
		});
	}

	/** Tải một model, đổ tiến độ ngay trên thẻ đó. Huỷ = đóng luồng; Ollama tự tiếp tục từ chỗ
	 *  dở ở lần tải sau nên không mất phần đã tải, và không có gì phải dọn. */
	function olTai(button, finished) {
		const the = button.closest('.ol-card') || button.parentElement;
		const mdl = button.dataset.model;
		const action = button.parentElement;
		action.innerHTML =
			'<div class="ol-prog"><div class="ol-prog-track"><div class="ol-prog-fill"></div></div>' +
			'<div class="ol-prog-lbl"><span class="ol-prog-txt">' +
			esc(t('ol.pulling')) +
			'</span>' +
			'<button class="gcard-btn ol-huy" type="button">' +
			esc(t('ol.cancel')) +
			'</button></div></div>';
		const fill = action.querySelector('.ol-prog-fill');
		const text = action.querySelector('.ol-prog-txt');
		const control = new AbortController();
		action.querySelector('.ol-huy').onclick = () => {
			control.abort();
		};

		const form = new FormData();
		form.append('model', mdl);
		fetch('/ollama-local/pull', { method: 'POST', body: form, signal: control.signal })
			.then(async (resp) => {
				const reader = resp.body.getReader();
				const dec = new TextDecoder();
				let count = '';
				for (;;) {
					const { done: complete, value: val } = await reader.read();
					if (complete) break;
					count += dec.decode(val, { stream: true });
					const close = count.split('\n');
					count = close.pop();
					for (const data of close) {
						if (!data.startsWith('data: ')) continue;
						let open = {};
						try {
							open = JSON.parse(data.slice(6));
						} catch {
							continue;
						}
						if (open.status === '__done__') continue;
						if (open.status === 'error') {
							text.textContent = open.error || t('ol.err_pull');
							continue;
						}
						if (open.total) {
							const percent = Math.round(((open.completed || 0) / open.total) * 100);
							fill.style.width = percent + '%';
							text.textContent = t('ol.pulling') + ' ' + percent + '%';
						} else if (open.status) {
							text.textContent = open.status;
						}
					}
				}
				if (typeof finished === 'function') finished();
			})
			.catch(() => {
				// Huỷ tay cũng rơi vào đây. Trả thẻ về nút Tải: người dùng bấm lại là Ollama tiếp tục
				// từ chỗ dở, không tải lại từ đầu.
				action.innerHTML =
					'<button class="gcard-btn primary ol-tai" type="button" data-model="' +
					esc(mdl) +
					'">' +
					ic('download') +
					' ' +
					esc(t('ol.pull')) +
					'</button>';
				olNoiNutTai(action, finished);
			});
	}

	async function olVeGoiY(node) {
		const mount = node.querySelector('#olRec');
		if (!mount) return;
		let data = {};
		try {
			data = await (await fetch('/ollama-local/recommended')).json();
		} catch {
			return;
		}
		const dataset = data.models || [];
		mount.innerHTML =
			'<h3 class="ol-h">' +
			ic('sparkles') +
			' ' +
			esc(t('ol.rec_title')) +
			'<span class="ol-h-sub">' +
			esc(t('ol.rec_sub')) +
			'</span></h3>' +
			(dataset.length
				? '<div class="ol-grid">' + dataset.map((match) => olTheModel(match)).join('') + '</div>'
				: '<div class="ol-empty-line">' + esc(t('ol.rec_none')) + '</div>') +
			(data.catalog_source === 'builtin'
				? '<div class="ol-hint">' + esc(t('ol.catalog_builtin')) + '</div>'
				: '');
		olNoiNutTai(mount, () => {
			olVeGoiY(node);
			olVeDaCai(node);
		});
	}

	async function olVeDaCai(node, vuaDat) {
		const mount = node.querySelector('#olInst');
		if (!mount) return;
		let data = {};
		try {
			data = await (await fetch('/ollama-local/installed')).json();
		} catch {
			return;
		}
		const set = data.models || [];
		// Tải model về xong mà vẫn phải mò sang tab Cloud, bấm Đặt Main Model, tìm nhà Ollama
		// trong danh sách dài mới chọn được nó - là tính năng nửa vời. Đặt ngay tại đây.
		let main = {};
		try {
			main = ((await freshSettings()).model || {}).main || {};
		} catch {}
		const laChinh = (label) => main.provider === 'ollama-local' && main.model === label;
		// Model embedding sinh vector cho tìm kiếm, KHÔNG sinh được câu trả lời, nên không có nút
		// đặt làm model chính. Câu trả lời đến từ SERVER (nó hỏi thẳng Ollama qua /api/show);
		// phép thử theo tên dưới đây chỉ là lưới đỡ khi server cũ chưa trả trường đó, và nó sai
		// cả hai chiều - `all-minilm`, `bge-m3` là model embedding mà tên không có chữ "embed".
		const chatDuoc = (match) =>
			match && typeof match.chat_duoc === 'boolean'
				? match.chat_duoc
				: !/embed/i.test((match && match.name) || '');
		mount.innerHTML =
			'<h3 class="ol-h">' +
			ic('database') +
			' ' +
			esc(t('ol.inst_title')) +
			'<span class="ol-h-sub">' +
			set.length +
			'</span></h3>' +
			(vuaDat
				? '<div class="ol-hint ol-ok">' + esc(t('ol.set_main_ok', { ten: vuaDat })) + '</div>'
				: '') +
			(set.length
				? '<div class="ol-list">' +
					set
						.map(
							(match) =>
								'<div class="ol-row-item">' +
								'<span class="ol-row-ico">' +
								ic('cpu') +
								'</span>' +
								'<span class="grow"><span class="ol-row-name">' +
								esc(match.name) +
								(laChinh(match.name)
									? '<span class="ol-badge ol-badge-main">' + esc(t('ol.is_main')) + '</span>'
									: '') +
								(match.loaded ? '<span class="ol-badge">' + esc(t('ol.loaded')) + '</span>' : '') +
								'</span>' +
								'<span class="ol-row-meta">' +
								olGb(match.size_gb) +
								'</span></span>' +
								// Đã gặp: người dùng hỏi "sao có 2 model mà chỉ 1 dùng được". Bản cũ chỉ LẶNG LẼ
								// bỏ nút đi, nên không có cách nào biết vì sao ngoài việc đi hỏi. Nói ra.
								(!chatDuoc(match)
									? '<span class="ol-row-note">' +
										ic('info') +
										' ' +
										esc(t('ol.embed_note')) +
										'</span>'
									: laChinh(match.name)
										? ''
										: '<button class="gcard-btn primary ol-main" type="button" data-model="' +
											esc(match.name) +
											'">' +
											ic('star') +
											' ' +
											esc(t('ol.use_main')) +
											'</button>') +
								'<button class="gcard-btn ol-go" type="button" data-model="' +
								esc(match.name) +
								'">' +
								ic('trash-2') +
								' ' +
								esc(t('ol.remove')) +
								'</button>' +
								'</div>',
						)
						.join('') +
					'</div>'
				: '<div class="ol-empty-line">' + esc(t('ol.inst_none')) + '</div>');
		mount.querySelectorAll('.ol-main').forEach((btn) => {
			btn.onclick = async () => {
				btn.disabled = true;
				await saveSetting('model', {
					main: { provider: 'ollama-local', model: btn.dataset.model },
				});
				olVeDaCai(node, btn.dataset.model);
			};
		});
		mount.querySelectorAll('.ol-go').forEach((btn) => {
			btn.onclick = async () => {
				if (!confirm(t('ol.confirm_remove', { ten: btn.dataset.model }))) return;
				const form = new FormData();
				form.append('model', btn.dataset.model);
				try {
					await fetch('/ollama-local/delete', { method: 'POST', body: form });
				} catch {}
				olVeDaCai(node);
				olVeGoiY(node);
			};
		});
	}

	function olVeTimKiem(el) {
		const mount = el.querySelector('#olSearch');
		if (!mount) return;
		const chip = (key, label) =>
			'<button class="ol-fchip" data-cap="' + key + '" type="button">' + esc(label) + '</button>';
		mount.innerHTML =
			'<h3 class="ol-h">' +
			ic('search') +
			' ' +
			esc(t('ol.find_title')) +
			'</h3>' +
			'<div class="ol-row"><input class="ol-in ol-q" placeholder="' +
			esc(t('ol.find_ph')) +
			'"></div>' +
			'<div class="ol-chips ol-filters">' +
			chip('', t('ol.cap_all')) +
			chip('tools', 'tools') +
			chip('thinking', 'thinking') +
			chip('vision', 'vision') +
			chip('embedding', 'embedding') +
			'</div>' +
			'<div class="ol-grid ol-kq"></div>';
		const kq = mount.querySelector('.ol-kq');
		const o = mount.querySelector('.ol-q');
		let cap = '';
		let tick = null;
		const chay = async () => {
			const entry = new URLSearchParams({ q: o.value.trim(), capability: cap });
			let data = {};
			try {
				data = await (await fetch('/ollama-local/search?' + entry)).json();
			} catch {
				return;
			}
			const dataset = data.models || [];
			kq.innerHTML = dataset.length
				? dataset.map((match) => olTheModel(match)).join('')
				: '<div class="ol-empty-line">' + esc(t('ol.find_none')) + '</div>';
			olNoiNutTai(kq, () => {
				olVeDaCai(el);
				chay();
			});
		};
		o.oninput = () => {
			clearTimeout(tick);
			tick = setTimeout(chay, 300);
		};
		mount.querySelectorAll('.ol-fchip').forEach((btn) => {
			btn.onclick = () => {
				cap = btn.dataset.cap;
				mount
					.querySelectorAll('.ol-fchip')
					.forEach((val) => val.classList.toggle('on', val === btn));
				chay();
			};
		});
		mount.querySelector('.ol-fchip[data-cap=""]').classList.add('on');
		chay();
	}

	// Cards that hold a list of gateways (an address and a key each), used top to bottom. "OpenAI
	// Compatible" carries the advanced API keys (the seller lists its models itself), "Claude Compatible" is the
	// Anthropic-compatible route. Two separate cards, two separate lists, several keys each.
	const GW_CARDS = ['openai-compat', 'anthropic-compat'];
	const GW_TEXT = {
		'openai-compat': {
			add: 'models.adv_add_note',
			base: 'models.oc_base_ph',
			key: 'models.oc_key_ph',
			needKey: false,
		},
		'anthropic-compat': {
			add: 'models.ac_add_note',
			base: 'models.ac_base_ph',
			key: 'models.ac_key_ph',
			needKey: true,
		},
	};
	const isGw = (provId) => GW_CARDS.indexOf(provId) >= 0;

	async function renderModelsCloudTab(el) {
		el.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const str = await freshSettings();
		const m = str.model || {};
		const provs = m.providers || [];
		// Đã kết nối xếp LÊN ĐẦU, chưa kết nối dồn xuống dưới; trong mỗi nhóm giữ nguyên thứ tự
		// gốc của PROVIDER_DEFS (sort có tiebreak theo chỉ số nên ổn định, không phụ thuộc engine).
		// Phải hỏi /claude/status mới biết Claude Code có đăng nhập thật không: nó không có
		// key_field nên server luôn trả configured=true, tin theo đó là Claude chưa đăng nhập vẫn
		// nằm chễm chệ trên cùng.
		// NHƯNG PHẢI CÓ TRẦN CHỜ (trang Models đứng ở "Đang tải..." rất lâu).
		// Lượt gọi này CHẶN nét vẽ đầu tiên, mà trước đây nó trần trụi không timeout - trong khi
		// `freshSettings()` ngay trên đã có AbortController 6 giây từ lâu, kèm đúng chú thích
		// "nếu /settings chậm/treo thì KHÔNG để panel kẹt Đang tải... mãi". Cùng một bài học,
		// chỗ này chưa học. Phía server `/claude/status` đẻ một tiến trình Node và bản nhớ của nó
		// nằm trong RAM nên NGUỘI SẠCH sau mỗi lần cập nhật, nên lần mở đầu tiên sau update chắc
		// chắn phải chờ tiến trình. Và `catch` không cứu được: fetch treo thì không hề reject.
		// 2,5 giây: đường ấm khoảng 3ms, đường nguội khoảng 750ms, nên trần này không cắt vào ca
		// thật nào. Quá hạn thì coi như chưa đăng nhập và VẼ TIẾP - thẻ có thể xếp thấp hơn thực
		// tế trong chốc lát, còn hơn để cả trang trắng. `refreshClaudeCard` ngay dưới vẫn hỏi lại
		// bất đồng bộ và ghi đúng trạng thái lên thẻ.
		let claudeState = null;
		try {
			const account = new AbortController();
			const remind = setTimeout(() => account.abort(), 2500);
			try {
				claudeState = await (await fetch('/claude/status', { signal: account.signal })).json();
			} finally {
				clearTimeout(remind);
			}
		} catch {}
		const claudeOn = !!(claudeState && claudeState.connected);
		// kind "cli" nay có ba bộ não (Claude Code, Grok Build, Antigravity). Chỉ Claude mới phải
		// hỏi /claude/status; hai cái kia đã có `configured` thật từ server (đọc file đăng nhập).
		const provOn = (entry) => (entry.id === 'anthropic-cli' ? claudeOn : !!entry.configured);
		const vendorList = provs
			.map((entry, idx) => ({ p: entry, i: idx }))
			.sort((anchor, btn) => provOn(btn.p) - provOn(anchor.p) || anchor.i - btn.i)
			.map((val) => val.p);
		// (model-routing-spec 2.1-2.4): the page draws the usage order the server keeps.
		// Only signed-in cards stand in it; the others wait behind "Connect another provider". The server counts Claude
		// Code as signed in whenever the binary exists, so a definite "not signed in" from /claude/status moves it out
		// (a timeout or an unknown answer keeps it where the server put it).
		const R = m.routing || {};
		MODEL_DEFAULTS = R.defaults || {};
		const pById = (key) => provs.find((entry) => entry.id === key);
		const claudeProv = pById('anthropic-cli') || {};
		const claudeOut = !!(
			claudeState &&
			!claudeState.connected &&
			!claudeState.unknown &&
			!claudeState.cli_missing &&
			!(claudeProv.auth_mode === 'api_key' && claudeProv.auth_api_key_set)
		);
		const ordering = (R.order || []).filter(
			(key) => pById(key) && !(key === 'anthropic-cli' && claudeOut),
		);
		const connList = ordering.map(pById);
		const disabledList = vendorList.filter((entry) => ordering.indexOf(entry.id) < 0);
		const prof = (key) => (R.profiles || {})[key] || { model: '', reasoning: 'high' };
		const multiKey = R.multi_key || [];
		const accts = m.accounts || {};
		ACCT_NAMES = {};
		ACCT_ITEMS = {};
		ACCT_KEYED = { 'anthropic-cli': claudeProv.auth_mode === 'api_key' };
		PLAN_CLI.forEach((provId) => {
			const ln = accts[provId] || [];
			ACCT_ITEMS[provId] = ln;
			const anchor = ln.find((val) => val.main || val.id === 'main');
			if (anchor && anchor.label) ACCT_NAMES[provId] = anchor.label;
		});
		const bgCfg = R.background || { provider: 'anthropic-cli', model: '', reasoning: 'high' };
		const bgP = pById(bgCfg.provider) || {};
		const bgUse = R.bg_in_use || null;
		const view = el._ordUi || (el._ordUi = { showOff: false, set: false });
		// First visit with nothing signed in: the connect list comes first and open. Once the owner
		// folds or opens it, that choice wins.
		const showOff = view.set ? view.showOff : !connList.length;

		const KEYFIELD = {
			'openrouter': 'openrouter_key',
			'anthropic-api': 'anthropic_api_key',
			'openai': 'openai_api_key',
			'gemini': 'gemini_api_key',
			'groq': 'groq_api_key',
			'deepseek': 'deepseek_api_key',
			'ollama': 'ollama_key',
			'openai-compat': 'openai_compat_key',
			'anthropic-compat': 'anthropic_compat_key',
		};
		// ---- Usage order cards. `ord` = {idx} for a card in the order, null for a card still to connect. ----
		const effName = (value) =>
			t((window.NaotaEffortSlider && window.NaotaEffortSlider.LABEL_KEY[value]) || 'eff.off');
		const FAST_BOLT =
			'<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M13 2 4 14h6l-1 8 9-12h-6l1-8z"/></svg>';
		const ORD_GRIP =
			'<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><circle cx="9" cy="6" r="1.7"/><circle cx="15" cy="6" r="1.7"/><circle cx="9" cy="12" r="1.7"/><circle cx="15" cy="12" r="1.7"/><circle cx="9" cy="18" r="1.7"/><circle cx="15" cy="18" r="1.7"/></svg>';
		const ORD_SWAP =
			'<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 4v16M7 4L3.5 7.5M7 4l3.5 3.5M17 20V4M17 20l-3.5-3.5M17 20l3.5-3.5"/></svg>';
		const chatLive = (entry, order) => !!order && order.idx > 0 && R.chat_in_use === entry.id;
		const ordGrip = (entry, order) =>
			order && connList.length > 1
				? `<button type="button" class="ord-grip" aria-label="${esc(t('models.ord_drag', { ten: entry.label }))}">${ORD_GRIP}</button>`
				: '';
		// the badges stand at the end of the
		// chip row on every screen, so the head keeps the name and status whole: MAIN or Fallback N, IN USE when chat
		// runs on a fallback right now, BACKGROUND on the card background work is set to.
		const isBg = (entry) => bgCfg.provider === entry.id;
		const ordBadges = (entry, order) =>
			!order
				? ''
				: `<div class="ord-badges-m">${
						order.idx === 0
							? `<span class="prov-badge">${ic('star')}${esc(t('models.ord_main'))}</span>`
							: `<span class="ord-pos">${esc(t('models.ord_backup', { n: order.idx }))}</span>`
					}${
						chatLive(entry, order)
							? `<span class="prov-badge ord-live">${ic('zap')}${esc(t('models.ord_live'))}</span>`
							: ''
					}${
						isBg(entry)
							? `<span class="prov-badge ord-bgb">${ic('workflow')}${esc(t('models.badge_bg'))}</span>`
							: ''
					}</div>`;
		// Fast mode is one setting for the whole app (the composer's bolt); a chip shows the bolt while it is on and the
		// card's model supports it, same rule as the composer (NaotaModelBar.fastNote).
		const fastOk = (provId, mdl) =>
			!!(
				window.NaotaModelBar &&
				window.NaotaModelBar.fastNote &&
				window.NaotaModelBar.fastNote(provId, mdl).supported
			);
		const effChip = (provId, level) => {
			const mdl = provId === '__bg' ? bgCfg.model : prof(provId).model;
			const vendor = provId === '__bg' ? bgCfg.provider : provId;
			return `<button type="button" class="cp-eff ord-echip" data-ordpop="eff" aria-expanded="false" title="${esc(t('eff.head'))}"><span class="ord-etxt">${esc(effName(level))}</span><span class="cp-eff-fast ord-fast" data-ok="${fastOk(vendor, mdl) ? 1 : 0}"${m.fast === true && fastOk(vendor, mdl) ? '' : ' hidden'}>${FAST_BOLT}</span><span class="mb-caret">▾</span></button>`;
		};
		const ordChips = (entry, order) => {
			if (!order) return '';
			const promise = prof(entry.id);
			return `<div class="ord-chips" data-p="${esc(entry.id)}">
          <button type="button" class="mb-chip ord-mchip" data-ordpop="model" aria-expanded="false" title="${esc(t('models.change_model'))}">${ic('cpu')}<span class="ord-mtxt">${esc(promise.model || defName(entry.id))}</span>${ic('chevron-up', { cls: 'ord-up' })}</button>
          ${entry.id === 'muse' ? '' : effChip(entry.id, promise.reasoning)}
          ${ordBadges(entry, order)}
        </div>`;
		};
		// every card in the order has a
		// ⋯ button that opens one sheet with all it can do (model, effort, make MAIN, move, add, check, disconnect).
		const cardMenuBtn = (entry, order) =>
			order
				? `<button type="button" class="ord-ib ord-cmenu" data-cmenu="${esc(entry.id)}" aria-haspopup="dialog" aria-label="${esc(t('models.card_menu', { ten: entry.label }))}">${ic('ellipsis')}</button>`
				: '';
		// A card the router skips because a quota refusal marked it: say so and until when, with "Use again now". Before,
		// the page only showed the next card as "in use" and the owner could not tell why MAIN was passed over.
		const limitedAt = R.limited || {};
		const limitLine = (entry, order) => {
			const user = order && limitedAt[entry.id];
			if (!user) return '';
			const gio = new Date(user * 1000).toLocaleString([], {
				hour: '2-digit',
				minute: '2-digit',
				day: '2-digit',
				month: '2-digit',
			});
			return `<div class="ord-limit">${WARN_ICON} <span>${esc(t('models.limited_until', { gio }))}</span>
          <button type="button" class="gcard-btn ghost" data-retry="${esc(entry.id)}">${esc(t('models.retry_now'))}</button></div>`;
		};
		const cardOpen = (entry, order) =>
			`<div class="prov-card${(order ? order.idx === 0 : entry.is_main) ? ' main' : ''}${order ? ' ord-card' : ''}${chatLive(entry, order) ? ' ord-inuse' : ''}"${order ? ` data-dnd="prov" data-p="${esc(entry.id)}"` : ` data-offp="${esc(entry.id)}"`}>`;
		// The account a provider runs on now: the first one switched on and not resting (model_routing.active_account).
		const nowS = Date.now() / 1000;
		const acctReady = (anchor) => anchor.enabled && !(anchor.resting_until > nowS);
		const ST_IC = { ready: 'circle-check', rest: 'clock', off: 'pause' };
		const acctList = (entry) => {
			const arr = accts[entry.id] || [];
			const count = arr.length;
			const current = arr.find(acctReady);
			const chatUse = R.chat_in_use === entry.id,
				bgOn = !!bgUse && bgUse.provider === entry.id;
			const lines = arr
				.map((anchor, idx) => {
					const isCurrent = !!current && current.id === anchor.id;
					const stat = !anchor.enabled
						? t('models.acct_off')
						: anchor.resting_until > nowS
							? t('models.acct_rest', {
									gio: new Date(anchor.resting_until * 1000).toLocaleTimeString([], {
										hour: '2-digit',
										minute: '2-digit',
									}),
								})
							: t('models.acct_ready');
					const klass = !anchor.enabled ? 'off' : anchor.resting_until > nowS ? 'rest' : 'ready';
					const chips =
						(isCurrent && chatUse
							? `<span class="ord-pill chat">${esc(t('models.acct_chat'))}</span>`
							: '') +
						(isCurrent && bgOn
							? `<span class="ord-pill bg">${esc(t('models.acct_bg'))}</span>`
							: '');
					return `<li class="ord-acct${anchor.enabled ? '' : ' off'}${isCurrent && chatUse ? ' inuse' : isCurrent && bgOn ? ' inuse-bg' : ''}" data-dnd="acct:${esc(entry.id)}" data-id="${esc(anchor.id)}">
            <span class="ord-ai">${ic('key-round')}</span>
            <span class="ord-atxt"><span class="ord-aname">${esc(anchor.label)}</span>
              <span class="ord-ast ${klass}">${ic(ST_IC[klass])}${anchor.key ? esc(anchor.key) + ' · ' : ''}${esc(stat)}</span>${chips}</span>
            <span class="ord-actl">
              <button type="button" class="ord-ib" data-acct-menu="1" aria-haspopup="dialog" aria-label="${esc(t('models.acct_menu', { ten: anchor.label }))}">${ic('ellipsis')}</button>
            </span> </li>`;
				})
				.join('');
			return `<ol class="ord-accts" data-p="${esc(entry.id)}">${lines}</ol>`;
		};
		const multiPlan = R.multi_plan || [];
		const planReady = (anchor) =>
			anchor.enabled && anchor.signed_in && !(anchor.resting_until > nowS);
		const ordStatus = (entry) => {
			if (multiPlan.indexOf(entry.id) >= 0) {
				const plan = accts[entry.id] || [];
				return plan.length > 1
					? ' · ' + t('models.pacct_keys', { ok: plan.filter(planReady).length, n: plan.length })
					: '';
			}
			if (multiKey.indexOf(entry.id) < 0) return '';
			const arr = accts[entry.id] || [];
			return ' · ' + t('models.ord_keys', { ok: arr.filter(acctReady).length, n: arr.length });
		};

		// ---- several accounts on a plan card (ChatGPT, Grok, Claude Code). Account 1 is the login above. ----
		const planAccts = (entry, order) => {
			if (!order || multiPlan.indexOf(entry.id) < 0) return '';
			if (entry.id === 'anthropic-cli' && entry.auth_mode === 'api_key') return ''; // Claude on an API key: no plan accounts
			const arr = accts[entry.id] || [];
			const count = arr.length;
			const current = arr.find(planReady);
			const chatUse = R.chat_in_use === entry.id,
				bgOn = !!bgUse && bgUse.provider === entry.id;
			const lines =
				count < 2
					? ''
					: arr
							.map((anchor, idx) => {
								const isCurrent = !!current && current.id === anchor.id;
								const title =
									anchor.label ||
									(anchor.main ? t('models.pacct_main') : t('models.pacct_n', { n: idx + 1 }));
								// A Claude account on a long-lived token also shows when the token ends (Anthropic gives a year).
								const tokEnd =
									anchor.signed_in && anchor.token_expires_at
										? ' · ' +
											(anchor.token_expired
												? t('models.tok_expired')
												: t('models.tok_until', {
														ngay: new Date(anchor.token_expires_at * 1000).toLocaleDateString(
															LOC(),
															{
																dateStyle: 'medium',
															},
														),
														n: Math.max(0, anchor.token_days_left || 0),
													}))
										: '';
								const stat =
									(!anchor.enabled
										? t('models.acct_off')
										: anchor.locked
											? t('models.pacct_lock')
											: !anchor.signed_in
												? t('models.pacct_out')
												: anchor.resting_until > nowS
													? t('models.acct_rest', {
															gio: new Date(anchor.resting_until * 1000).toLocaleTimeString([], {
																hour: '2-digit',
																minute: '2-digit',
															}),
														})
													: t('models.pacct_ok')) + tokEnd;
								const klass =
									!anchor.enabled || anchor.locked || !anchor.signed_in
										? 'off'
										: anchor.resting_until > nowS
											? 'rest'
											: 'ready';
								const chips =
									(isCurrent && chatUse
										? `<span class="ord-pill chat">${esc(t('models.acct_chat'))}</span>`
										: '') +
									(isCurrent && bgOn
										? `<span class="ord-pill bg">${esc(t('models.acct_bg'))}</span>`
										: '');
								return `<li class="ord-acct${anchor.enabled ? '' : ' off'}${isCurrent && chatUse ? ' inuse' : isCurrent && bgOn ? ' inuse-bg' : ''}" data-dnd="pacct:${esc(entry.id)}" data-id="${esc(anchor.id)}">
            <span class="ord-ai">${ic('user')}</span>
            <span class="ord-atxt"><span class="ord-aname">${esc(title)}</span>
              <span class="ord-ast ${klass}">${ic(ST_IC[klass])}${esc(stat)}</span>${chips}</span>
            <span class="ord-actl">
              <button type="button" class="ord-ib" data-acct-menu="1" aria-haspopup="dialog" aria-label="${esc(t('models.acct_menu', { ten: title }))}">${ic('ellipsis')}</button>
            </span> </li>`;
							})
							.join('');
			// Adding an account happens in a pull-up sheet (bindOrderCards); the card lists the accounts once there are two.
			return count > 1
				? `<div class="ord-pacct" data-p="${esc(entry.id)}">
          <div class="prov-auth-title">${esc(t('models.pacct_h'))}${infoBtn()}</div>${infoBody(esc(t(entry.id === 'antigravity-cli' ? 'models.agy_pacct_note' : 'models.pacct_note')))}
          <ol class="ord-accts">${lines}</ol>
        </div>`
				: '';
		};

		// withInfo: an (i) after the name; the card puts infoBody(...) right after this head.
		// The provider's own logo in a tile, with a dot for its state: green signed in, amber resting, grey otherwise
		// ("the cards need the providers' real logos"). Advanced API key holds keys of many sellers,
		// so it shows a key.
		const logoTile = (entry, enabled) => {
			const LBL = window.NaotaProviderLogos,
				svg = LBL ? LBL.svg(entry.id) : '';
			return `<span class="prov-logo${svg ? '' : ' ic-tile'}">${svg || ic('key-round')}<span class="prov-dot${limitedAt[entry.id] ? ' rest' : enabled ? ' on' : ''}"></span></span>`;
		};
		// The small tag after the name says what pays for the card: the plan, or an API key.
		const PLAN_TAG = {
			'openai-oauth': 'models.tag_chatgpt',
			'grok-cli': 'models.tag_xai',
			'antigravity-cli': 'models.tag_google',
			'anthropic-cli': 'models.tag_claude',
		};
		const kindTag = (entry) => {
			if (entry.id === 'muse') return t('models.tag_muse');
			if (entry.id === 'anthropic-cli' && entry.auth_mode === 'api_key') return t('models.tag_api');
			if (PLAN_TAG[entry.id])
				return entry.plan ? t('models.tag_plan', { goi: entry.plan }) : t(PLAN_TAG[entry.id]);
			if (isGw(entry.id))
				return t('models.tag_keys', {
					n: (accts[entry.id] || []).length || (entry.configured ? 1 : 0),
				});
			return t(entry.id === 'ollama-local' ? 'models.tag_addr' : 'models.tag_api');
		};
		// The button row under a card in the order, in the Tasks page's style: what the owner does most, with an icon
		// each, Disconnect last and in red. `o.check` is the attribute of the card's own check handler, `o.add` "plan"
		// (sign in another account) or "key" (another API key).
		const ordActs = (entry, order, opt) => {
			if (!order) return '';
			opt = opt || {};
			const canDisc = !(entry.id === 'anthropic-cli' && entry.auth_mode === 'api_key');
			return `<div class="ord-acts">
          ${isBg(entry) ? '' : `<button type="button" class="ord-act" data-setbg="${esc(entry.id)}">${ic('workflow')}<span>${esc(t('models.use_bg'))}</span></button>`}
          ${opt.check ? `<button type="button" class="ord-act" ${opt.check}="1">${ic('refresh-cw')}<span>${esc(t('models.check_short'))}</span></button>` : ''}
          ${opt.add === 'plan' ? `<button type="button" class="ord-act" data-addacc="${esc(entry.id)}">${ic('user-plus')}<span>${esc(t('models.pacct_add'))}</span></button>` : ''}
          ${opt.add === 'key' ? `<button type="button" class="ord-act" data-addkey="${esc(entry.id)}">${ic('plus')}<span>${esc(t('models.acct_add'))}</span></button>` : ''}
          ${opt.add === 'muse' ? `<button type="button" class="ord-act" data-museadd="1">${ic('user-plus')}<span>${esc(t('models.pacct_add'))}</span></button>` : ''}
          ${canDisc ? `<button type="button" class="ord-act danger" data-disccard="${esc(entry.id)}">${ic('log-out')}<span>${esc(t('models.disconnect'))}</span></button>` : ''}
        </div>`;
		};
		const statusIc = (entry, enabled) =>
			limitedAt[entry.id] ? ic('clock') : enabled ? ic('circle-check') : '';
		const provHead = (entry, enabled, kindLabel, statusText, withInfo, order) => `
        <div class="prov-head${order ? ' ord-head' : ''}">
          ${ordGrip(entry, order)}
          ${logoTile(entry, enabled)}
          <div class="prov-info">
            <div class="prov-name">${esc(entry.label)} <span class="prov-kind">${esc(kindTag(entry))}</span>${withInfo ? infoBtn() : ''}</div>
            <div class="prov-status ${limitedAt[entry.id] && order ? 'rest' : enabled ? 'on' : ''}">${statusIc(entry, enabled)}<span>${statusIc(entry, enabled) ? String(statusText).replace(/^●\s*/, '') : statusText}${order ? esc(ordStatus(entry)) : ''}</span></div>
          </div> ${cardMenuBtn(entry, order)}
        </div>${ordChips(entry, order)}${limitLine(entry, order)}`;
		// CLI chưa có trên máy (thẻ agy và grok). Bản Docker tự cài hai CLI này lúc khởi động,
		// nên trong lúc nó đang cài thì nói đúng như vậy, đừng đưa một dòng lệnh cho người cài qua
		// Hostinger không có chỗ nào để gõ. `tu_cai` rỗng = máy không tự cài (bản cài tay): giữ lệnh như cũ.
		const cliSetup = (entry, label) => {
			if (entry.cli_found) return '';
			if (entry.tu_cai === 'installing') {
				return `<div class="prov-steps"><div>${ic('loader', { cls: 'ic-spin' })} ${esc(t('models.cli_auto_installing', { ten: label }))}</div></div>`;
			}
			const header =
				entry.tu_cai === 'failed'
					? t('models.cli_auto_failed', { ten: label })
					: t('models.cli_install');
			return `<div class="prov-steps"><div>${esc(header)}<br><code>${esc(entry.cai_lenh || '')}</code></div></div>`;
		};
		// Muse: accounts are pasted cookies kept by Muse Gateway (server/muse.py); no Effort. Extra
		// model names go in the gateway sheet. Not connected: name, cookie, Connect, help and gateway folded.
		const MUSE_IC = { ready: 'circle-check', rest: 'circle-alert', off: 'pause' };
		const museRows = (arr) =>
			arr
				.map((anchor) => {
					const klass = !anchor.enabled ? 'off' : anchor.error && !anchor.online ? 'rest' : 'ready';
					const stat =
						klass === 'off'
							? t('models.acct_off')
							: klass === 'rest'
								? t('models.muse_acct_err')
								: t('models.acct_ready');
					const title = anchor.label || t('models.muse_acct_n');
					return `<li class="ord-acct${anchor.enabled ? '' : ' off'}" data-muse-acct="${esc(anchor.id)}">
          <span class="ord-ai">${ic('user')}</span>
          <span class="ord-atxt"><span class="ord-aname">${esc(title)}</span>
            <span class="ord-ast ${klass}">${ic(MUSE_IC[klass])}${esc(stat)}</span></span>
          <span class="ord-actl">
            <button type="button" class="ord-ib" data-muse-menu="${esc(anchor.id)}" aria-haspopup="dialog" aria-label="${esc(t('models.acct_menu', { ten: title }))}">${ic('ellipsis')}</button>
          </span> </li>`;
				})
				.join('');
		const museForm = (
			entry,
			museData,
		) => `<div class="prov-action muse-form" style="flex-wrap:wrap">
          <input class="js-input prov-acname" data-muse-f="label" maxlength="60" autocomplete="off" spellcheck="false" placeholder="${esc(t('models.acname_ph'))}">
          <textarea class="js-input muse-cookie" data-muse-f="cookie" rows="3" autocomplete="off" spellcheck="false" placeholder="${esc(t('models.muse_cookie_ph'))}"></textarea>
          <button class="gcard-btn" data-muse-connect="1">${esc(t('models.muse_connect'))}</button>
          <span id="museMsg" class="gcard-meta" style="flex:1;min-width:200px"></span>
        </div>
        <details class="prov-help"><summary>${esc(t('models.muse_cookie_q'))}</summary>
          <ol class="muse-steps"><li>${esc(t('models.muse_step1'))}</li><li>${esc(t('models.muse_step2'))}</li>
            <li>${esc(t('models.muse_step3'))}</li><li>${esc(t('models.muse_step4'))}</li></ol></details>
        <details class="prov-help"${museData.ok === false ? ' open' : ''}><summary>${esc(t('models.muse_gw_q'))}</summary>
          <div class="muse-gw">
            <input class="js-input" data-muse-f="base" inputmode="url" autocomplete="off" spellcheck="false" placeholder="${esc(t('models.muse_base_ph'))}" value="${esc(entry.muse_base || '')}">
            <input class="js-input" data-muse-f="key" ${SECRET_ATTRS} placeholder="${esc(t(museData.key_from === 'page' ? 'models.muse_key_keep' : 'models.muse_key_ph'))}">
            <div class="gcard-meta">${esc(t('models.muse_gw_note'))}</div>
          </div></details>`;
		const museCard = (entry, order) => {
			const museData = entry.muse || {};
			const isOn = !!entry.configured;
			const arr = museData.accounts || [];
			const good = arr.filter(
				(anchor) => anchor.enabled && !(anchor.error && !anchor.online),
			).length;
			const stat = isOn
				? t('models.st_connected') +
					(arr.length ? ' · ' + t('models.pacct_keys', { ok: good, n: arr.length }) : '')
				: t('models.st_not_connected');
			return `${cardOpen(entry, order)}
          ${provHead(entry, isOn, '', stat, true, order)}
          ${infoBody(esc(t('models.muse_note')))}
          ${museData.ok === false ? `<div class="prov-note warn"><div>${WARN_ICON} <b>${esc(t('models.muse_gw_down'))}</b></div><div>${esc(museData.error || '')}</div></div>` : ''}
          ${isOn && order && arr.length ? `<ol class="ord-accts" data-p="muse">${museRows(arr)}</ol>` : ''}
          ${ordActs(entry, order, { add: isOn && order ? 'muse' : '' })}
          ${isOn && order ? '' : museForm(entry, museData)}
        </div>`;
		};
		const provCard = (p, order) => {
			if (p.id === 'muse') return museCard(p, order);
			const on = p.configured;
			// Máy thiếu binary CLI thì nói TẠI ĐÂY, đừng để user đăng nhập xanh rồi vào chat mới
			// vỡ (báo cáo 16/08: người mới cài "kết nối được nhưng không sử dụng được").
			// cli_found === false mới cảnh báo - undefined nghĩa là thẻ không thuộc diện kiểm.
			// One install box, with only the path that fits this machine (Docker or manual). The old
			// single line listed both paths, and told a Claude Code card that "sign-in is done" while
			// it had never signed in: that card always reports configured, so `on` proves nothing there.
			const cliWarn = (label) => {
				if (p.cli_found !== false) return '';
				const signedIn = on && p.kind === 'oauth';
				// "Sign in" means nothing to a Claude card that runs on an API key.
				const firstKey = signedIn
					? 'models.cliw_on'
					: p.auth_mode === 'api_key'
						? 'models.cliw_off_key'
						: 'models.cliw_off';
				const how = p.docker
					? `<div>${esc(t('models.cliw_docker'))}</div>`
					: `<div>${esc(t('models.cliw_manual'))}</div>
             <div class="prov-cmd"><code>${esc(p.cai_lenh || '')}</code></div>
             <div>${esc(t(p.kind === 'cli' ? 'models.cliw_after' : 'models.cliw_after_plain'))}</div>
             <details class="prov-help"><summary>${esc(t('models.cliw_help_q'))}</summary>
               <div>${esc(t('models.cliw_help', { env: p.cli_env || '' }))}</div></details>`;
				return `<div class="prov-note warn" id="cliWarn-${label}">
            <div>${WARN_ICON} <b>${esc(t('models.cli_missing'))} <code>${label}</code></b></div>
            <div>${esc(t(firstKey))}</div>
            ${how}
          </div>`;
			};
			if (p.kind === 'oauth') {
				const stat = on
					? t('models.st_connected') +
						esc(acctLine(p.id, [p.plan])) +
						' · ' +
						p.models.length +
						' model'
					: t('models.st_not_connected') + ' · ' + p.models.length + ' model';
				return `${cardOpen(p, order)}
          ${provHead(p, on, 'Device code', stat, false, order)}
          ${cliWarn('codex')}
          ${p.cli_found === false ? '' : `<div class="prov-note" id="codexUpd" style="display:none"></div>`}
          ${on ? planAccts(p, order) : ''}
          ${ordActs(p, order, { add: on && order && multiPlan.indexOf(p.id) >= 0 ? 'plan' : '' })}
          <div class="prov-action" style="flex-wrap:wrap">
            ${
							on && order
								? ''
								: on
									? `<button class="gcard-btn ghost" data-oauth-disc="1">${esc(t('models.disconnect'))}</button>`
									: `${acctNameField(p.id)}<button class="gcard-btn" data-oauth-login="1">${esc(t('models.login_gpt'))}</button>
                 <button class="gcard-btn ghost" data-oauth-browser="1">${esc(t('models.via_browser'))}</button>`
						}
            <span id="oauthMsg" class="gcard-meta" style="margin-left:10px;flex:1;min-width:220px"></span>
          </div> </div>`;
			}
			if (p.id === 'grok-cli') {
				// Bộ não thứ 11. Đây là thẻ CLI DUY NHẤT có nút "Đăng nhập" thật sự bấm được trên VPS:
				// `grok login --device-auth` in ra một link và một mã rồi tự đứng hỏi máy chủ, nên
				// Naota chỉ cần bóc link + mã đưa lên đây, không phải giả lập terminal như bản `agy`
				// Từng thử (và tắc trên Windows vì không có pseudo-terminal).
				const down = p.dang_nhap || {};
				const stat = on
					? t('models.st_logged_in') +
						esc(acctLine(p.id, [p.account, p.plan])) +
						' · ' +
						p.models.length +
						' model'
					: p.cli_found
						? t('models.st_cli_no_login')
						: t('models.st_no_cli', { ten: 'Grok Build CLI' });
				return `${cardOpen(p, order)}
          ${provHead(p, on, 'MCP/skill', stat, true, order)}
          ${infoBody(esc(t('models.grok_note')))}
          ${cliSetup(p, 'Grok Build')}
          <div id="grokBox" class="prov-steps" style="display:none"></div>
          ${on ? planAccts(p, order) : ''}
          ${ordActs(p, order, { check: 'data-grokcheck', add: on && multiPlan.indexOf(p.id) >= 0 ? 'plan' : '' })}
          <div class="prov-action" style="flex-wrap:wrap">
            ${
							on && order
								? ''
								: on
									? `<button class="gcard-btn ghost" data-grokcheck="1">${esc(t('qs.recheck'))}</button>
                 <button class="gcard-btn ghost" data-grokdisc="1">${esc(t('models.disconnect'))}</button>`
									: `${acctNameField(p.id)}<button class="gcard-btn" data-groklogin="1">${esc(t('auth.submit'))}</button>
                 <button class="gcard-btn ghost" data-grokcheck="1">${esc(t('qs.recheck'))}</button>`
						}
            <span id="grokMsg" class="gcard-meta" style="margin-left:10px;flex:1;min-width:200px">${on ? '' : esc(p.auth_error || '')}</span>
          </div> </div>`;
			}
			if (p.id === 'antigravity-cli') {
				// Bộ não thứ 10. Không có nút "Đăng nhập" ở đây và đó là quyết định có lý do: đăng nhập
				// của `agy` là một giao diện bàn phím trong terminal, token thì nằm trong keyring hệ
				// điều hành chứ không phải file. Bản cũ có thử lái luồng đó qua một terminal
				// giả - chạy được trên Linux nhưng trên trang hiện ra một ô terminal bấm không ăn, còn
				// Windows không có pseudo-terminal nên luôn tắc. Người dùng `agy` vốn là dân code, gõ
				// một lệnh nhanh hơn hẳn. Nên thẻ này chỉ đưa đúng lệnh cần gõ.
				// the card has Disconnect too. The keyring stays out of reach, so the server runs the
				// CLI's own sign-out when it has one and otherwise switches the card off in Naota; "Connect again" undoes it.
				const down = p.dang_nhap || {};
				const disabled = !!p.naota_off;
				const stat = on
					? t('models.st_logged_in') +
						esc(acctNameTag(p.id)) +
						(p.auth_method ? ' · ' + esc(p.auth_method) : '') +
						' · ' +
						p.models.length +
						' model'
					: disabled
						? t('models.agy_off')
						: p.cli_found
							? t('models.st_cli_no_login')
							: t('models.st_no_cli', { ten: 'Antigravity CLI' });
				return `${cardOpen(p, order)}
          ${provHead(p, on, 'MCP/skill', stat, true, order)}
          ${infoBody(esc(t('models.agy_note')))}
          ${cliSetup(p, 'Antigravity CLI')}
          ${
						on || disabled
							? ''
							: `<div class="prov-steps">
            <div><b>${esc(t('models.agy_login'))}</b> <code>${esc(down.dang_nhap || 'agy')}</code>${down.ghi_chu || down.cuu_ho ? infoBtn() : ''}</div>
            ${down.ghi_chu || down.cuu_ho ? infoBody(esc(down.ghi_chu || '') + (down.cuu_ho ? `<div>${esc(down.cuu_ho)}</div>` : '')) : ''}
            <div>${esc(t('models.agy_done'))}</div>
          </div>`
					}
          ${disabled ? `<div class="ord-offnote">${ic('info')}<span>${esc(t('models.agy_off_note'))}</span></div>` : ''}
          ${on ? planAccts(p, order) : ''}
          ${ordActs(p, order, { check: 'data-agycheck', add: on && multiPlan.indexOf(p.id) >= 0 ? 'plan' : '' })}
          <div class="prov-action" style="flex-wrap:wrap">
            ${
							disabled
								? `<button class="gcard-btn" data-agyon="1">${ic('plug-zap')} ${esc(t('models.reconnect'))}</button>`
								: on && order
									? ''
									: `${on ? '' : acctNameField(p.id)}<button class="gcard-btn ghost" data-agycheck="1">${esc(t('qs.recheck'))}</button>
                 ${on ? `<button class="gcard-btn ghost" data-agydisc="1">${esc(t('models.disconnect'))}</button>` : ''}`
						}
            <span id="agyMsg" class="gcard-meta" style="margin-left:10px;flex:1;min-width:200px">${on || disabled ? '' : esc(p.auth_error || '')}</span>
          </div> </div>`;
			}
			if (p.kind === 'cli') {
				// Claude Code - trạng thái + login/logout nạp động qua /claude/status
				// Ô chọn nguồn xác thực. Cả hai lựa chọn giữ NGUYÊN năng lực (Bash, WebFetch, MCP, nối
				// phiên cũ); khác nhau ở chỗ ai trả tiền và ai chịu rủi ro. Naota cố ý không tắt cứng
				// đường subscription - chủ máy tự cân, nhưng phải cân khi đã BIẾT, nên có cảnh báo.
				// One way in. Connecting gets a long-lived (1-year) token with a link and a code, the same
				// steps the old sign-in took, and it is never signed out midway; an Anthropic API key has its own card
				// ("Anthropic (API)"). The buttons are drawn by refreshClaudeCard once /claude/status answers. A machine still
				// set to the API key here keeps that choice, checked, so it knows what runs and can move off it.
				const byKey = p.auth_mode === 'api_key';
				return `${cardOpen(p, order)}
          <div class="prov-head${order ? ' ord-head' : ''}">
            ${ordGrip(p, order)}
            ${logoTile(p, p.cli_found !== false)}
            <div class="prov-info">
              <div class="prov-name">${esc(p.label)} <span class="prov-kind">${esc(kindTag(p))}</span></div>
              <div class="prov-status" id="cliStatus">${esc(
								p.cli_found === false
									? t('models.st_no_cli', { ten: 'Claude Code' })
									: t('models.checking'),
							)}</div>
            </div> ${cardMenuBtn(p, order)}
          </div>${ordChips(p, order)}${limitLine(p, order)}
          ${cliWarn('claude')}
          <div id="cliAction"></div>
          <div class="prov-note" id="cliUpd"></div>
          ${
						byKey
							? `<div class="prov-auth">
            <div class="prov-auth-title">${esc(t('models.auth_title'))}${infoBtn()}</div>
            ${infoBody(`<div class="prov-auth-note"><b>${esc(t('models.auth_key'))}</b> ${esc(t('models.auth_key_d'))}</div>
              <div class="prov-auth-note">${esc(t('models.auth_key_gone'))}</div>`)}
            <label class="prov-auth-opt"><input type="radio" name="claudeAuth" value="subscription">
              <span><b>${esc(t('models.auth_sub'))}</b> ${esc(t('models.auth_sub_d'))}</span></label>
            <label class="prov-auth-opt"><input type="radio" name="claudeAuth" value="api_key" checked>
              <span><b>${esc(t('models.auth_key'))}</b>
              ${p.auth_api_key_set ? '' : ` <i>${esc(t('models.auth_key_none'))}</i>`}</span></label>
          </div>`
							: p.auth_warning
								? `<div class="prov-auth">
            <div class="prov-auth-warn">${WARN_ICON} ${esc(t('models.auth_warn_short'))}${infoBtn()}</div>
            ${infoBody(`<div class="prov-auth-warn">${WARN_ICON} ${esc(p.auth_warning)}</div>`)}
          </div>`
								: ''
					}
          ${planAccts(p, order)}
          ${ordActs(p, order, { check: 'data-cccheck', add: order && multiPlan.indexOf(p.id) >= 0 && !byKey ? 'plan' : '' })}
        </div>`;
			}
			const hidden = (m[KEYFIELD[p.id]] || '').slice(-4);
			// A gateway card in the order: its gateways as a list like the keys of an API card, each
			// with its own address; ⋯ edits one, "Add key" opens the form in a sheet.
			if (order && isGw(p.id)) {
				const gateways = accts[p.id] || [];
				const isReady = gateways.filter((grp) => grp.enabled && !(grp.resting_until > nowS));
				const lines = gateways
					.map((grp) => {
						const klass = !grp.enabled ? 'off' : grp.resting_until > nowS ? 'rest' : 'ready';
						const stat =
							klass === 'off'
								? t('models.acct_off')
								: klass === 'rest'
									? t('models.acct_rest', {
											gio: new Date(grp.resting_until * 1000).toLocaleTimeString([], {
												hour: '2-digit',
												minute: '2-digit',
											}),
										})
									: t('models.acct_ready');
						const isLive = !!isReady[0] && isReady[0].id === grp.id && R.chat_in_use === p.id;
						return `<li class="ord-acct${grp.enabled ? '' : ' off'}${isLive ? ' inuse' : ''}" data-dnd="adv:${esc(p.id)}" data-id="${esc(grp.id)}">
              <span class="ord-ai">${ic('key-round')}</span>
              <span class="ord-atxt"><span class="ord-aname">${esc(grp.label)}</span>
                <span class="ord-ast ${klass}">${ic(ST_IC[klass])}${esc(grp.host)}${grp.key ? ' · ' + esc(grp.key) : ''} · ${esc(stat)}</span></span>
              <span class="ord-actl"><button type="button" class="ord-ib" data-adv-menu="1" aria-haspopup="dialog" aria-label="${esc(t('models.acct_menu', { ten: grp.label }))}">${ic('ellipsis')}</button></span>
            </li>`;
					})
					.join('');
				return `${cardOpen(p, order)}
          ${provHead(p, on, '', esc(t('models.adv_status', { ok: isReady.length, n: gateways.length })), true, order)}
          ${infoBody(esc(t('models.adv_note')))}
          <ol class="ord-accts" data-p="${esc(p.id)}">${lines}</ol>
          ${ordActs(p, order, { add: 'key' })}
        </div>`;
			}
			if (p.id === 'openai-compat') {
				// OpenAI Compatible, the advanced API keys: any seller speaking the OpenAI API (NVIDIA Build, Kimi, OpenRouter
				// clones, LiteLLM, vLLM...). The key may be blank for a server that needs none; the model list comes from the
				// seller, and the model box opens only for a seller that lists none.
				return `${cardOpen(p, order)}
          ${provHead(p, on, 'MCP Naota', (on ? t('models.st_connected') : t('models.st_not_connected')) + ' · ' + p.models.length + ' model', true, order)}
          ${infoBody(esc(t('models.oc_note')))}
          <div class="prov-action" style="flex-wrap:wrap">
            <input class="js-input" id="ocLabel" spellcheck="false" style="flex:1 1 100%" placeholder="${esc(t('models.adv_label_ph'))}">
            <input class="js-input" id="ocBase" inputmode="url" spellcheck="false" style="flex:1 1 100%" value="${esc(m.openai_compat_base || '')}" placeholder="${esc(t('models.oc_base_ph'))}">
            <input class="js-input" id="ocModels" spellcheck="false" autocomplete="off" style="flex:1 1 100%;display:none" placeholder="${esc(t('models.adv_models_ph'))}">
            <input class="js-input" id="ocKey" ${SECRET_ATTRS} style="flex:1" placeholder="${on && hidden ? esc(t('models.key_change_ph', { duoi: hidden })) : esc(t('models.oc_key_ph'))}">
            <button class="gcard-btn" id="ocSave">${on ? esc(t('common.save')) : esc(t('models.connect'))}</button>
            ${on ? `<button class="gcard-btn ghost" data-disc="${p.id}">${esc(t('models.disconnect'))}</button>` : ''}
            <span id="ocMsg" class="gcard-meta" style="flex:1 1 100%"></span>
          </div> </div>`;
			}
			if (p.id === 'anthropic-compat') {
				// a gateway speaking the Anthropic Messages API. Most of them list no models, so
				// the card also takes the model names the seller gave (comma separated).
				const entered = (m.anthropic_compat_models || []).join(', ');
				return `${cardOpen(p, order)}
          ${provHead(p, on, 'MCP Naota', (on ? t('models.st_connected') : t('models.st_not_connected')) + ' · ' + p.models.length + ' model', true, order)}
          ${infoBody(esc(t('models.ac_note')))}
          <div class="prov-action" style="flex-wrap:wrap">
            <input class="js-input" id="acLabel" spellcheck="false" style="flex:1 1 100%" placeholder="${esc(t('models.adv_label_ph'))}">
            <input class="js-input" id="acBase" inputmode="url" spellcheck="false" style="flex:1 1 100%" value="${esc(m.anthropic_compat_base || '')}" placeholder="${esc(t('models.ac_base_ph'))}">
            <input class="js-input" id="acModels" list="acModelSug" spellcheck="false" autocomplete="off" style="flex:1 1 100%${entered ? '' : ';display:none'}" value="${esc(entered)}" placeholder="${esc(t('models.ac_models_ph'))}">
            <datalist id="acModelSug"></datalist>
            <input class="js-input" id="acKey" ${SECRET_ATTRS} style="flex:1" placeholder="${on && hidden ? esc(t('models.key_change_ph', { duoi: hidden })) : esc(t('models.ac_key_ph'))}">
            <button class="gcard-btn" id="acSave">${on ? esc(t('common.save')) : esc(t('models.connect'))}</button>
            ${on ? `<button class="gcard-btn ghost" data-disc="${p.id}">${esc(t('models.disconnect'))}</button>` : ''}
            <span id="acMsg" class="gcard-meta" style="flex:1 1 100%"></span>
          </div> </div>`;
			}
			return `${cardOpen(p, order)}
        ${provHead(p, on, p.kind === 'cli' ? 'MCP/skill' : 'MCP Naota', (on ? t('models.st_connected') : t('models.st_not_connected')) + ' · ' + p.models.length + ' model', false, order)}
        ${
					order && multiKey.indexOf(p.id) >= 0
						? acctList(p)
						: p.needs_key
							? `<div class="prov-action">${!on && multiKey.indexOf(p.id) >= 0 ? acctNameField(p.id) : ''}<input class="js-input" id="pk-${p.id}" ${SECRET_ATTRS} placeholder="${on ? esc(t('models.key_change_ph', { duoi: hidden })) : esc(t('models.key_ph'))}"><button class="gcard-btn" data-pk="${p.id}">${on ? esc(t('models.key_change')) : esc(t('models.connect'))}</button>${on && !order ? `<button class="gcard-btn ghost" data-disc="${p.id}">${esc(t('models.disconnect'))}</button>` : ''}</div>`
							: `<div class="prov-note">${esc(t('models.no_key_note'))}</div>`
				}
        ${ordActs(p, order, { add: order && multiKey.indexOf(p.id) >= 0 ? 'key' : '' })}
      </div>`;
		};

		const swapRow = (idx) =>
			`<div class="ord-swap-row"><button type="button" class="ord-swap" data-swap="${idx}" aria-label="${esc(t('models.ord_swap_aria', { a: connList[idx - 1].label, b: connList[idx].label }))}">${ORD_SWAP} ${esc(t('models.ord_swap'))}</button></div>`;
		const bgLabel = bgCfg.model || defName(bgCfg.provider);
		// Automatic (10/11/2026): Naota picks two models of MAIN's provider, one for its own work, one for handed-over jobs.
		const autoBg = !!bgCfg.auto;
		const bgAutoSub = autoBg
			? t('models.bg_auto_sub', {
					nha: bgP.label || bgCfg.provider,
					nhe: bgCfg.light || defName(bgCfg.provider),
					giua: bgLabel,
				})
			: '';
		const useP = bgUse ? pById(bgUse.provider) || {} : {};
		const bgLine = !bgUse
			? `<div class="aux-note warn">${WARN_ICON} ${esc(t('models.bg_none'))}</div>`
			: bgUse.step !== 'background'
				? `<div class="aux-note">${esc(
						t('models.bg_using', {
							bg: bgLabel,
							dung:
								(useP.label || bgUse.provider) + ' · ' + (bgUse.model || defName(bgUse.provider)),
						}),
					)}</div>`
				: '';
		const moreMarkup = disabledList.length
			? `<div class="cview-section${connList.length ? '' : ' ord-first'}">
        ${connList.length ? '' : `<div class="prov-note warn">${WARN_ICON} ${esc(t('models.ord_empty'))}</div>`}
        <button type="button" class="ord-more" id="ordMore" aria-controls="ordOff" aria-expanded="${showOff ? 'true' : 'false'}">
          <span class="ord-stack">${
						disabledList
							.filter(
								(entry) => window.NaotaProviderLogos && window.NaotaProviderLogos.has(entry.id),
							)
							.slice(0, 3)
							.map(
								(entry) =>
									`<span class="prov-logo mini">${window.NaotaProviderLogos.svg(entry.id)}</span>`,
							)
							.join('') || `<span class="prov-logo mini ic-tile">${ic('plug')}</span>`
					}</span>
          <span class="ord-more-t"><b>${esc(t('models.connect_more'))}</b><span>${esc(
						disabledList
							.slice(0, 4)
							.map((entry) => entry.label)
							.join(', ') +
							(disabledList.length > 4
								? ' ' + t('models.connect_more_n', { n: disabledList.length - 4 })
								: ''),
					)}</span></span>
          ${ic('chevron-down', { cls: 'ord-more-c' })}
        </button>
        <div class="prov-list ord-off" id="ordOff" ${showOff ? '' : 'hidden'}>${disabledList.map((entry) => provCard(entry, null)).join('')}</div>
      </div>`
			: '';
		el.innerHTML = `
      ${connList.length ? '' : moreMarkup}
      ${
				connList.length
					? `<div class="cview-section">
        <h3>◆ ${esc(t('models.h_order'))} <span style="opacity:.5">${esc(t('models.h_order_sub'))}</span>${infoBtn()}</h3>
        ${infoBody(esc(t('models.order_note')))}
        <div class="prov-list ord-list">${connList.map((entry, ix) => (ix ? swapRow(ix) : '') + provCard(entry, { idx: ix })).join('')}</div>
      </div>`
					: ''
			}
      <div class="cview-section"> <h3>◆ ${esc(t('models.h_aux'))} <span style="opacity:.5">${esc(t('models.h_aux_sub'))}</span>${infoBtn()}</h3>
        ${infoBody(esc(t('models.bg_note')))}
        <div class="gcard aux-card">
          <div class="aux-now">
            <span class="prov-logo ic-tile aux-ic">${ic('cpu')}</span>
            <div class="aux-now-txt">
              <div class="aux-now-model">${esc(autoBg ? t('models.bg_auto') : bgLabel)}</div>
              <div class="aux-now-prov">${esc(autoBg ? bgAutoSub : bgP.label || bgCfg.provider)}</div>
            </div> <div class="aux-now-act ord-chips" data-p="__bg">
              ${bgCfg.provider === 'muse' ? '' : effChip('__bg', bgCfg.reasoning)}
              <button type="button" class="gcard-btn" id="auxChange" aria-expanded="false">${esc(t('models.change_model'))}</button>
            </div> </div> ${ordering.indexOf(bgCfg.provider) < 0 ? `<div class="aux-note warn">${WARN_ICON} ${esc(t('models.bg_not_conn'))}</div>` : ''}
          ${bgLine}
        </div> </div> ${connList.length ? moreMarkup : ''}`;

		bindOrderCards(el, {
			order: ordering,
			connList,
			offList: disabledList,
			prof,
			accts,
			bgCfg,
			effName,
			multiKey,
			multiPlan,
			limited: limitedAt,
			fast: m.fast === true,
			kindTag,
			again: () => renderModelsCloudTab(el),
		});
		// Nguồn xác thực của gói Claude Code. Vẽ lại cả trang sau khi lưu vì cảnh báo phụ thuộc
		// cả lựa chọn này LẪN model việc nền - chỉ server mới ghép được hai thứ đó.
		el.querySelectorAll('input[name="claudeAuth"]').forEach((resp) => {
			resp.onchange = async () => {
				if (!resp.checked) return;
				await saveSetting('model', { claude_auth: resp.value });
				renderModelsCloudTab(el);
			};
		});

		el.querySelectorAll('.gcard-btn[data-pk]').forEach((btn) => {
			btn.onclick = async () => {
				const provId = btn.dataset.pk;
				const input = document.getElementById('pk-' + provId);
				const v = ((input && input.value) || '').trim();
				const label = takeAcctName(el, provId);
				if (label === null) return;
				if (!v) {
					if (input) input.focus();
					return;
				}
				btn.disabled = true;
				btn.textContent = t('settings.saving');
				await saveSetting(
					'model',
					label ? { [KEYFIELD[provId]]: v, key_label: label } : { [KEYFIELD[provId]]: v },
				);
				renderModelsCloudTab(el);
			};
		});
		const ollamaSave = document.getElementById('ocSave');
		if (ollamaSave)
			ollamaSave.onclick = async () => {
				const root = (document.getElementById('ocBase').value || '').trim();
				const k = (document.getElementById('ocKey').value || '').trim();
				const message = document.getElementById('ocMsg');
				if (!/^https?:\/\//i.test(root)) {
					message.textContent = t('models.oc_need_base');
					document.getElementById('ocBase').focus();
					return;
				}
				ollamaSave.disabled = true;
				ollamaSave.textContent = t('settings.checking');
				// The server reads {base}/models with this key (the seller's own model list) and saves only on success. A seller
				// that lists none gets the model box opened, then one tiny chat call with the typed model.
				let resp;
				const lbl = ((document.getElementById('ocLabel') || {}).value || '').trim();
				const modelList = ((document.getElementById('ocModels') || {}).value || '').trim();
				try {
					resp = await postJson(
						'/provider/openai-compat/connect',
						{ base: root, key: k, models: modelList, label: lbl },
						60000,
					);
				} catch (err) {
					resp = { ok: false, error: String(err) };
				}
				if (!resp || !resp.ok) {
					ollamaSave.disabled = false;
					ollamaSave.textContent = t('models.connect');
					message.innerHTML = WARN_ICON + ' ' + esc((resp && resp.error) || t('app.err_cap'));
					if (resp && resp.need_models) {
						const pane = document.getElementById('ocModels');
						if (pane) {
							pane.style.display = '';
							pane.focus();
						}
					}
					return;
				}
				forgetModelLists();
				await freshSettings();
				renderModelsCloudTab(el);
			};
		const accountSave = document.getElementById('acSave');
		if (accountSave)
			accountSave.onclick = async () => {
				const root = (document.getElementById('acBase').value || '').trim();
				const k = (document.getElementById('acKey').value || '').trim();
				const modelList = (document.getElementById('acModels').value || '').trim();
				const message = document.getElementById('acMsg');
				if (!/^https?:\/\//i.test(root)) {
					message.textContent = t('models.oc_need_base');
					document.getElementById('acBase').focus();
					return;
				}
				accountSave.disabled = true;
				accountSave.textContent = t('settings.checking');
				// The server tries {base}/v1/models, else one tiny /v1/messages call with the first model; saves only on success.
				let resp;
				const lbl = ((document.getElementById('acLabel') || {}).value || '').trim();
				try {
					resp = await postJson(
						'/provider/anthropic-compat/connect',
						{ base: root, key: k, models: modelList, label: lbl },
						60000,
					);
				} catch (err) {
					resp = { ok: false, error: String(err) };
				}
				if (!resp || !resp.ok) {
					accountSave.disabled = false;
					accountSave.textContent = t('models.connect');
					message.innerHTML = WARN_ICON + ' ' + esc((resp && resp.error) || t('app.err_cap'));
					// the model box stays hidden (the list comes from the gateway, picked under Main model) until a
					// gateway turns out to list nothing. Then it opens with the usual names to pick from.
					if (resp && resp.need_models) {
						const pane = document.getElementById('acModels'),
							download = document.getElementById('acModelSug');
						if (download)
							download.innerHTML = (resp.suggest || [])
								.map((val) => `<option value="${esc(val)}"></option>`)
								.join('');
						if (pane) {
							pane.style.display = '';
							pane.focus();
						}
					}
					return;
				}
				forgetModelLists();
				await freshSettings();
				renderModelsCloudTab(el);
			};
		el.querySelectorAll('.gcard-btn[data-disc]').forEach((btn) => {
			btn.onclick = async () => {
				btn.disabled = true;
				btn.textContent = t('models.disconnecting');
				await saveSetting('model', { clear_key: btn.dataset.disc });
				renderModelsCloudTab(el);
			};
		});
		const local = el.querySelector('[data-oauth-login]');
		// The first sign-in waits for the account's name and saves it as account 1's label before the link opens.
		const named = (provId, run) => async () => {
			const label = takeAcctName(el, provId);
			if (label === null) return;
			try {
				await savePlanName(provId, label);
			} catch {}
			run();
		};
		if (local) local.onclick = named('openai-oauth', () => startOauthLogin(el));
		const obs = el.querySelector('[data-oauth-browser]');
		if (obs) obs.onclick = named('openai-oauth', () => startOauthBrowser(el));
		const agyKey = el.querySelector('[data-agycheck]');
		if (agyKey)
			agyKey.onclick = async () => {
				const message = el.querySelector('#agyMsg');
				// Antigravity signs in from a terminal, so its name is saved when the owner checks the card afterwards.
				const label = takeAcctName(el, 'antigravity-cli');
				if (label === null) return;
				try {
					await savePlanName('antigravity-cli', label);
				} catch {}
				agyKey.disabled = true;
				const cu2 = agyKey.textContent;
				agyKey.textContent = t('models.trying');
				if (message) message.textContent = t('models.testing');
				let resp = null;
				// Gửi kèm brain đang mở: phần `mcp` của câu trả lời soi cấu hình theo ĐÚNG brain đó
				// (header X-Naota-Vault khoá tool file/lịch vào một brain), nên hỏi trống là soi nhầm.
				const _br = window.currentBrainPath ? currentBrainPath() : 'brain';
				try {
					resp = await (
						await fetch(`/antigravity/check?brain=${encodeURIComponent(_br)}`, { method: 'POST' })
					).json();
				} catch {
					resp = { ok: false, error: t('common.net_err') };
				}
				agyKey.disabled = false;
				agyKey.textContent = cu2;
				// Nói RIÊNG chuyện tool của Naota. "Chat được" và "gọi được tool của Naota" là hai
				// chuyện khác nhau, và suốt các bản 0.30-0.42 cái thứ hai luôn hỏng trong khi cái thứ
				// nhất vẫn xanh - nên thẻ này chỉ báo "Dùng được" là báo thiếu đúng chỗ đau.
				const mcpTxt =
					resp && resp.mcp
						? resp.mcp.ok
							? ' · ' + esc(t('models.mcp_ok'))
							: resp.mcp.hub_bat === false
								? ' · ' + esc(t('models.mcp_off'))
								: ' · <b>' + esc(t('models.mcp_fail')) + '</b>'
						: '';
				if (resp && resp.ok) {
					if (message) message.innerHTML = OK_ICON + ' ' + esc(t('models.works')) + mcpTxt;
					_daHoiModel.delete('antigravity-cli');
					setTimeout(() => renderModelsCloudTab(el), 700);
				} else if (message)
					message.innerHTML = Icons.warn((resp && resp.error) || t('models.not_works')) + mcpTxt;
			};
		const agyData = el.querySelector('[data-agydisc]');
		if (agyData) agyData.onclick = () => disconnectCard(el, 'antigravity-cli', agyData);
		const agyOn = el.querySelector('[data-agyon]');
		if (agyOn)
			agyOn.onclick = async () => {
				const message = el.querySelector('#agyMsg');
				agyOn.disabled = true;
				agyOn.textContent = t('models.trying');
				let resp = null;
				try {
					resp = await (await fetch('/antigravity/reconnect', { method: 'POST' })).json();
				} catch {
					resp = { ok: false, error: t('common.net_err') };
				}
				_daHoiModel.delete('antigravity-cli');
				if (resp && resp.connected) {
					renderModelsCloudTab(el);
					return;
				}
				agyOn.disabled = false;
				agyOn.textContent = t('models.reconnect');
				if (message) message.innerHTML = Icons.warn((resp && resp.error) || t('models.not_works'));
				setTimeout(() => renderModelsCloudTab(el), 1500);
			};
		// ---- Muse: connect with one pasted cookie ----
		const mcpConn = el.querySelector('[data-muse-connect]');
		if (mcpConn)
			mcpConn.onclick = async () => {
				const box = (key) => el.querySelector(`[data-muse-f="${key}"]`);
				const val = (key) => ((box(key) || {}).value || '').trim();
				const message = el.querySelector('#museMsg');
				const muP = provs.find((entry) => entry.id === 'muse') || {};
				if (!val('cookie') && !((muP.muse || {}).accounts || []).length) {
					if (box('cookie')) box('cookie').focus();
					if (message) message.innerHTML = Icons.warn(t('models.muse_need_cookie'));
					return;
				}
				mcpConn.disabled = true;
				const old = mcpConn.textContent;
				mcpConn.textContent = t('models.trying');
				if (message) message.textContent = t('models.muse_testing');
				const resp = await postJson(
					'/provider/muse/connect',
					{ label: val('label'), cookie: val('cookie'), base: val('base'), key: val('key') },
					180000,
				);
				mcpConn.disabled = false;
				mcpConn.textContent = old;
				if (!resp || !resp.ok) {
					if (message) message.innerHTML = Icons.warn((resp && resp.error) || t('app.err_cap'));
					return;
				}
				_daHoiModel.delete('muse');
				if (resp.warn) toast(resp.warn, true);
				renderModelsCloudTab(el);
			};
		// No cached gateway view yet: ask once for a fresh one, then draw again.
		const museProv = provs.find((entry) => entry.id === 'muse');
		if (museProv && museProv.muse && museProv.muse.checking && !el._museAsked) {
			el._museAsked = true;
			fetch('/provider/muse/status')
				.then((resp) => resp.json())
				.then(() => {
					if (el.isConnected) renderModelsCloudTab(el);
				})
				.catch(() => {});
		} else if (museProv && museProv.muse && !museProv.muse.checking) el._museAsked = false;
		// ---- Grok Build CLI: đăng nhập device code ngay trên trang ----
		const gkLine = el.querySelector('[data-groklogin]');
		if (gkLine)
			gkLine.onclick = async () => {
				const msg = el.querySelector('#grokMsg'),
					pane = el.querySelector('#grokBox');
				const label = takeAcctName(el, 'grok-cli');
				if (label === null) return;
				try {
					await savePlanName('grok-cli', label);
				} catch {}
				gkLine.disabled = true;
				const old = gkLine.textContent;
				gkLine.textContent = t('models.opening');
				if (msg) msg.textContent = t('models.grok_ask');
				let resp = null;
				try {
					resp = await (await fetch('/grok/login-start', { method: 'POST' })).json();
				} catch {
					resp = { ok: false, error: t('common.net_err') };
				}
				gkLine.disabled = false;
				gkLine.textContent = old;
				if (!resp || !resp.ok) {
					if (msg) msg.innerHTML = Icons.warn((resp && resp.error) || t('models.cant_open'));
					return;
				}
				if (resp.xong) {
					renderModelsCloudTab(el);
					return;
				}
				// Link + mã hiện ra để người dùng mở trên MÁY CỦA HỌ - đây là cả lý do tồn tại của
				// đường device code: máy chạy Naota (VPS) không cần có trình duyệt.
				if (pane) {
					pane.style.display = '';
					pane.innerHTML =
						`<div>${esc(t('models.grok_open'))}<br><a href="${esc(resp.url)}" target="_blank" rel="noopener">${esc(resp.url)}</a></div>` +
						(resp.code
							? `<div>${esc(t('models.grok_code'))} <code>${esc(resp.code)}</code></div>`
							: '') +
						`<div>${esc(t('models.grok_back'))}</div>`;
				}
				if (msg) msg.textContent = t('models.wait_browser');
				// Vẽ lại phần "CLI đang nói gì" dưới link. Bản cũ chỉ có một dòng "đang chờ" quay
				// mãi, nên người dùng xác nhận xong trên accounts.x.ai mà thẻ vẫn im thì không ai biết
				// `grok login` đang kẹt ở đâu - đúng lỗi báo ngày 28/08/2026.
				const veLog = (data, finished) => {
					if (!pane || !data || !data.nhat_ky || !data.nhat_ky.length) return;
					const close = data.nhat_ky.filter((val) => !/^\[/.test(val));
					const last = close.length ? close[close.length - 1] : '';
					let hh = pane.querySelector('#grokLog');
					if (!hh) {
						hh = document.createElement('div');
						hh.id = 'grokLog';
						hh.className = 'gcard-meta';
						hh.style.marginTop = '6px';
						pane.appendChild(hh);
					}
					hh.innerHTML = finished
						? `${esc(t('models.grok_log'))}<br><code style="white-space:pre-wrap">${esc(data.nhat_ky.slice(-8).join('\n'))}</code>`
						: last
							? `Grok CLI: <code>${esc(last.slice(0, 160))}</code>`
							: '';
				};
				// Hỏi lại tới khi CLI báo xong. Trần 5 phút cho khớp vòng device code của xAI; hết giờ
				// thì nói thẳng là hết giờ chứ không quay mãi.
				const han = Date.now() + 300000;
				const quay = async () => {
					let data = null;
					try {
						data = await (await fetch('/grok/login-poll')).json();
					} catch {}
					if (data && data.connected) {
						_daHoiModel.delete('grok-cli');
						renderModelsCloudTab(el);
						return;
					}
					if (Date.now() > han) {
						if (msg) msg.innerHTML = Icons.warn(t('models.timeout_login'));
						veLog(data, true);
						return;
					}
					if (data && !data.dang_cho) {
						if (msg) msg.innerHTML = Icons.warn(data.error || t('models.login_incomplete'));
						veLog(data, true);
						return;
					}
					veLog(data, false);
					setTimeout(quay, 2000);
				};
				setTimeout(quay, 2000);
			};
		const gkDone = el.querySelector('[data-grokdisc]');
		if (gkDone)
			gkDone.onclick = async () => {
				gkDone.disabled = true;
				gkDone.textContent = t('models.disconnecting');
				try {
					await fetch('/grok/logout', { method: 'POST' });
				} catch {}
				_daHoiModel.delete('grok-cli');
				renderModelsCloudTab(el);
			};
		const gkCard = el.querySelector('[data-grokcheck]');
		if (gkCard)
			gkCard.onclick = async () => {
				const message = el.querySelector('#grokMsg');
				gkCard.disabled = true;
				const cu3 = gkCard.textContent;
				gkCard.textContent = t('models.trying');
				if (message) message.textContent = t('models.testing');
				let resp = null;
				// Gửi kèm brain đang mở, cùng lý do với nút của `agy`: phần `mcp` soi cấu hình theo
				// ĐÚNG brain đó, hỏi trống là soi nhầm chỗ.
				const _br2 = window.currentBrainPath ? currentBrainPath() : 'brain';
				try {
					resp = await (
						await fetch(`/grok/check?brain=${encodeURIComponent(_br2)}`, { method: 'POST' })
					).json();
				} catch {
					resp = { ok: false, error: t('common.net_err') };
				}
				gkCard.disabled = false;
				gkCard.textContent = cu3;
				// Nói RIÊNG chuyện tool của Naota: "chat được" và "gọi được tool của Naota" là hai
				// chuyện khác nhau, và cái thứ hai mới là chỗ đã ba lần hỏng câm với `agy`.
				const mcpTxt2 =
					resp && resp.mcp
						? resp.mcp.co_naota
							? ' · ' + esc(t('models.mcp_ok'))
							: resp.mcp.hub_bat === false
								? ' · ' + esc(t('models.mcp_off'))
								: ' · <b>' + esc(t('models.mcp_fail')) + '</b>'
						: '';
				if (resp && resp.ok) {
					if (message) message.innerHTML = OK_ICON + ' ' + esc(t('models.works')) + mcpTxt2;
					_daHoiModel.delete('grok-cli');
					setTimeout(() => renderModelsCloudTab(el), 700);
				} else if (message) {
					message.innerHTML = Icons.warn((resp && resp.error) || t('models.not_works')) + mcpTxt2;
					// Chưa dùng được thì hiện luôn chỗ Naota đã nhìn: binary nào, thư mục nào, trong đó
					// có file gì. Chỉ TÊN file và TÊN khoá - giá trị trong auth.json là token thật.
					const cooldown = resp && resp.chan_doan,
						pane2 = el.querySelector('#grokBox');
					if (cooldown && pane2) {
						pane2.style.display = '';
						const fs =
							(cooldown.files || []).map((val) => val.ten).join(', ') || t('models.diag_empty');
						pane2.innerHTML =
							`<div class="gcard-meta">${esc(t('models.diag_intro'))}<br>` +
							`binary <code>${esc(cooldown.cli_path || t('models.diag_missing'))}</code><br>` +
							`${esc(t('models.diag_dir'))} <code>${esc(cooldown.home || '')}</code> - ${esc(cooldown.home_ton_tai ? t('models.diag_yes') : t('models.diag_no_have'))}<br>` +
							`${esc(t('models.diag_files'))} <code>${esc(fs)}</code><br>` +
							`${esc(t('models.diag_token'))} <b>${esc(cooldown.co_token ? t('models.diag_yes') : t('models.diag_no'))}</b>` +
							(cooldown.khoa_cap_cao && cooldown.khoa_cap_cao.length
								? `<br>${esc(t('models.diag_keys'))} <code>${esc(cooldown.khoa_cap_cao.slice(0, 20).join(', '))}</code>`
								: '') +
							(cooldown.nhat_ky && cooldown.nhat_ky.length
								? `<br>${esc(t('models.diag_last'))}<br><code style="white-space:pre-wrap">${esc(cooldown.nhat_ky.slice(-8).join('\n'))}</code>`
								: '') +
							`</div>`;
					}
				}
			};
		const ordData = el.querySelector('[data-oauth-disc]');
		if (ordData)
			ordData.onclick = async () => {
				ordData.disabled = true;
				ordData.textContent = t('models.disconnecting');
				try {
					await fetch('/oauth/openai/disconnect', { method: 'POST' });
				} catch {}
				_daHoiModel.delete('openai-oauth');
				renderModelsCloudTab(el);
			};
		refreshClaudeCard(el); // nạp trạng thái đăng nhập Claude Code (bất đồng bộ)
		hoiModelConNo(el, vendorList); // thẻ "0 model" của provider đã kết nối: hỏi danh sách thật
		NaotaNapCham.goi('models', () =>
			NaotaCliUpdates.load(el, true, () => {
				_daHoiModel.delete('openai-oauth');
				renderModelsCloudTab(el);
			}),
		);
	}

	// Provider nào ĐÃ kết nối mà thẻ vẫn hiện "0 model" thì đi hỏi danh sách thật ngay tại đây.
	// Vì sao cần: con số trên thẻ đọc từ `model.catalog` trong settings, mà catalog chỉ được ghi
	// SAU một lần lấy live thành công. ChatGPT không có catalog mặc định (danh sách model do
	// Codex quyết, Naota cố ý không ghim version), nên trên máy mới đăng nhập xong là thẻ hiện
	// "● Đã kết nối · 0 model" và nằm im như vậy cho tới khi ai đó mở hộp chọn model - trông y
	// hệt đăng nhập hỏng. Máy cũ không thấy lỗi này chỉ vì catalog đã có sẵn từ lần trước.
	const _daHoiModel = new Set(); // hỏi HỤT thì thôi, không quay vòng vô tận
	async function hoiModelConNo(node, providers) {
		const rong = (providers || []).filter(
			(entry) => entry.configured && !(entry.models || []).length && !_daHoiModel.has(entry.id),
		);
		if (!rong.length) return;
		let coThem = false;
		for (const entry of rong) {
			_daHoiModel.add(entry.id);
			try {
				const resp = await (
					await fetch('/provider/models?provider=' + encodeURIComponent(entry.id) + '&refresh=1')
				).json();
				// `live` = vừa lấy được thật và server đã ghi vào catalog → vẽ lại là con số đúng.
				if (resp && resp.live && resp.models && resp.models.length) coThem = true;
				else if (resp && resp.error) {
					const pane = node.querySelector('#oauthMsg');
					if (pane && entry.kind === 'oauth' && !pane.textContent.trim())
						pane.innerHTML = Icons.warn(resp.error);
				}
			} catch {}
		}
		if (coThem && node.isConnected) renderModelsCloudTab(node);
	}

	// ---- Card Claude Code: status + login/logout (giống OpenAI OAuth) ----
	// what the Models page's usage order does (model-routing-spec 2.1-2.4). Called after
	// every draw of the tab; each change saves at once and draws the tab again from the server's answer.
	// "default" alone tells nothing, so it names the model it stands for when the server knows it.
	let MODEL_DEFAULTS = {};
	// the first sign-in of a card asks for the account's name, so two accounts never read alike. A plan
	// card keeps it as account 1's label (plan_accounts), an API card as its first key's label. Filled on every draw.
	let ACCT_NAMES = {}; // plan card id -> account 1's label
	let ACCT_ITEMS = {}; // plan card id -> its account list, so saving a name keeps order and on/off
	let ACCT_KEYED = {}; // plan card id -> true while it runs on an API key (no plan account is in use)
	const acctNameField = (
		provId,
	) => `<input class="js-input prov-acname" data-acname="${esc(provId)}" maxlength="60" autocomplete="off"
    spellcheck="false" placeholder="${esc(t('models.acname_ph'))}" value="${esc(ACCT_NAMES[provId] || '')}">`;
	// The typed name, "" when the card has no name box, or null after pointing at the empty box: the sign-in waits.
	function takeAcctName(node, provId) {
		const input = node.querySelector(`[data-acname="${provId}"]`);
		if (!input) return '';
		const val = input.value.trim();
		if (!val) {
			input.classList.add('need');
			input.placeholder = t('models.acname_need');
			input.focus();
			return null;
		}
		input.classList.remove('need');
		return val;
	}
	async function savePlanName(provId, title) {
		if (!title || title === ACCT_NAMES[provId]) return;
		const list = (
			ACCT_ITEMS[provId] && ACCT_ITEMS[provId].length
				? ACCT_ITEMS[provId]
				: [{ id: 'main', label: '', enabled: true }]
		).map((anchor) => ({
			id: anchor.id,
			label: anchor.id === 'main' ? title : anchor.label || '',
			enabled: anchor.enabled !== false,
		}));
		ACCT_NAMES[provId] = title;
		await saveSetting('model', { accounts: { provider: provId, items: list } });
	}
	// " · name" for a plan card's status line, "" when account 1 has none yet.
	const acctNameTag = (provId) => (ACCT_NAMES[provId] ? ' · ' + ACCT_NAMES[provId] : '');
	// The EXTRA account a plan card runs on now (the first one switched on, signed in and not resting), or null while
	// account 1 runs. The status line then names that account, its e-mail and its plan: it used to keep showing account
	// 1's, so a card running on a Max account still read "Pro" (owner's video, 10/11/2026).
	const acctInUse = (provId) => {
		const nowSec = Date.now() / 1000;
		const ln = ACCT_KEYED[provId] ? [] : ACCT_ITEMS[provId] || [];
		const current =
			ln.length > 1
				? ln.find(
						(anchor) => anchor.enabled && anchor.signed_in && !(anchor.resting_until > nowSec),
					)
				: null;
		return current && !(current.main || current.id === 'main') ? current : null;
	};
	// " · name · e-mail · plan" of the account in use. `own` is what the card's own login (account 1) reports.
	const acctLine = (provId, mine) => {
		const current = acctInUse(provId);
		if (!current)
			return (
				acctNameTag(provId) +
				(mine || [])
					.filter(Boolean)
					.map((val) => ' · ' + val)
					.join('')
			);
		const no = (ACCT_ITEMS[provId] || []).indexOf(current) + 1;
		return [current.label || t('models.pacct_n', { n: no }), current.email, current.plan]
			.filter(Boolean)
			.map((val) => ' · ' + val)
			.join('');
	};
	// A subscription CLI with nothing set picks its own model by plan, which Naota cannot read: say so instead of "default".
	const PLAN_CLI = ['anthropic-cli', 'openai-oauth', 'grok-cli', 'antigravity-cli'];
	const defName = (provId) =>
		MODEL_DEFAULTS[provId]
			? t('models.mp_default_is', { m: MODEL_DEFAULTS[provId] })
			: PLAN_CLI.indexOf(provId) >= 0
				? t('models.mp_default_cli')
				: t('models.mp_default');

	function bindOrderCards(el, c) {
		const OPEN_MARK = window.NaotaModelsOrder;
		const save = async (diff) => {
			await saveSetting('model', diff);
			c.again();
		};
		const items = (provId) =>
			(c.accts[provId] || []).map((anchor) => ({
				id: anchor.id,
				label: anchor.label,
				enabled: !!anchor.enabled,
			}));
		// `removed` names the accounts to delete; one merely missing from `list` (a stale page) is kept by the server.
		const saveAcc = (provId, arr, dropped) =>
			save({ accounts: { provider: provId, items: arr, removed: dropped || [] } });

		el.querySelectorAll('.ord-swap[data-swap]').forEach(
			(btn) =>
				(btn.onclick = () => {
					btn.disabled = true;
					save({ order: OPEN_MARK.swapAt(c.order, Number(btn.dataset.swap)) });
				}),
		);
		OPEN_MARK.bindDrag(el, {
			onDrop: (k, src, dest) => {
				if (k === 'prov') save({ order: OPEN_MARK.move(c.order, src, dest) });
				else if (k.indexOf('acct:') === 0)
					saveAcc(k.slice(5), OPEN_MARK.move(items(k.slice(5)), src, dest));
				else if (k.indexOf('pacct:') === 0)
					saveAcc(k.slice(6), OPEN_MARK.move(items(k.slice(6)), src, dest));
				else if (k.indexOf('adv:') === 0)
					save({
						adv_keys: { provider: k.slice(4), items: OPEN_MARK.move(items(k.slice(4)), src, dest) },
					});
			},
		});

		// ---- pull-up sheets: every picker, menu, form and confirmation of this page ----
		// A phone used to get a bottom sheet and a computer a popover under the chip. The owner asked
		// for the Tasks page style everywhere: "use pull up, not drop down" (approved design:
		// The model list, the Effort slider, the background model, a card's ⋯, a
		// key's or an account's ⋯, the add forms and the Disconnect question all slide up from the bottom on every
		// screen, with a title and a close button; nothing unfolds inside a card any more.
		let openPop = null;
		const closePop = () => {
			if (!openPop) return;
			const opt = openPop;
			openPop = null;
			if (opt.slider) opt.slider.destroy();
			if (opt.onClose) opt.onClose();
			opt.el.remove();
			if (opt.back) opt.back.remove();
			if (opt.btn) opt.btn.setAttribute('aria-expanded', 'false');
		};
		// A phone keeps its keyboard down until a box is tapped; a computer types at once.
		const phone = () => window.matchMedia('(max-width: 600px)').matches;
		const shell = (wrapper, klass, heading, subtitle, brandIcon) => {
			const backBtn = document.createElement('div');
			backBtn.className = 'ord-sheet-back';
			const popover = document.createElement('div');
			popover.className = 'ord-pop ord-sheet ' + klass;
			popover.setAttribute('aria-modal', 'true');
			popover.innerHTML = `<div class="ord-sheet-grab" aria-hidden="true"></div>
        <div class="ord-sheet-head">${brandIcon || ''}<b>${esc(heading)}${subtitle ? `<small>${esc(subtitle)}</small>` : ''}</b>
          <button type="button" class="ord-sheet-x" aria-label="${esc(t('common.close'))}">${X_ICON}</button></div>
        <div class="ord-sheet-body"></div>`;
			document.body.appendChild(backBtn);
			document.body.appendChild(popover);
			popover.querySelector('.ord-sheet-x').onclick = () => closePop();
			return {
				pop: popover,
				body: popover.querySelector('.ord-sheet-body'),
				sheet: true,
				back: backBtn,
			};
		};
		el._ordClose = closePop;
		// One pair of document listeners for every visit of the page (2026-11-10): `el` is a new element each time, and
		// a pair bound per element stayed on the document with its old page for good. They act on the page drawn last.
		OPEN_MARK._closeOwner = el;
		if (!OPEN_MARK._closeBound) {
			OPEN_MARK._closeBound = true;
			document.addEventListener(
				'pointerdown',
				(ev) => {
					const opt = OPEN_MARK._closeOwner;
					if (
						opt &&
						opt._ordClose &&
						!(ev.target.closest && ev.target.closest('.ord-chips, .ord-pop'))
					)
						opt._ordClose();
				},
				true,
			);
			document.addEventListener('keydown', (ev) => {
				const opt = OPEN_MARK._closeOwner;
				if (ev.key === 'Escape' && opt && opt._ordClose) opt._ordClose();
			});
		}
		const opened = (button, sheet, range, onHide) => {
			openPop = {
				el: sheet.pop,
				btn: button || null,
				slider: range || null,
				back: sheet.back || null,
				onClose: onHide || null,
			};
			if (button) button.setAttribute('aria-expanded', 'true');
		};
		const cardOf = (provId) =>
			c.connList.concat(c.offList || []).find((entry) => entry.id === provId) || {
				id: provId,
				label: provId,
			};
		const logoOf = (provId) => {
			const LBL = window.NaotaProviderLogos,
				str = LBL ? LBL.svg(provId) : '';
			return `<span class="prov-logo sm${str ? '' : ' ic-tile'}">${str || ic('key-round')}</span>`;
		};
		// A menu in the Tasks page's style: groups of finger-sized rows, an icon tile in front, a short line under the
		// label, the risky one in red at the end. Row: { ic, label, sub, tone, danger, sel, run }. A falsy row is skipped.
		const menuSheet = (button, heading, clusters, subtitle, brandIcon) => {
			closePop();
			const sheet = shell(null, 'ord-msheet', heading, subtitle, brandIcon);
			sheet.pop.setAttribute('role', 'dialog');
			sheet.pop.setAttribute('aria-label', heading);
			const flatList = [];
			sheet.body.innerHTML = clusters
				.map((grp) => (grp || []).filter(Boolean))
				.filter((grp) => grp.length)
				.map(
					(grp) =>
						`<div class="ord-mgrp">${grp
							.map((match) => {
								flatList.push(match);
								return `<button type="button" class="ord-mi${match.danger ? ' danger' : ''}${match.tone ? ' ' + match.tone : ''}" data-mi="${flatList.length - 1}"${match.sel ? ' aria-current="true"' : ''}><span class="ord-mic">${ic(match.ic)}</span><span class="ord-mt">${esc(match.label)}${match.sub ? `<span class="ord-ms">${esc(match.sub)}</span>` : ''}</span></button>`;
							})
							.join('')}</div>`,
				)
				.join('');
			sheet.body.onclick = (ev) => {
				const btn = ev.target.closest('.ord-mi[data-mi]');
				if (!btn) return;
				const match = flatList[Number(btn.dataset.mi)];
				if (match.sel) return;
				closePop();
				match.run();
			};
			opened(button, sheet);
			return sheet;
		};
		// The browser's confirm box is replaced by a sheet: Keep, and the risky button in red.
		const confirmSheet = (button, heading, str, okText, okIcon, run) => {
			closePop();
			const sheet = shell(null, 'ord-msheet', heading);
			sheet.pop.setAttribute('role', 'alertdialog');
			sheet.pop.setAttribute('aria-label', heading);
			sheet.body.innerHTML = `<p class="ord-cq">${esc(str)}</p>
        <div class="ord-btns"><button type="button" class="ord-btn" data-cf="no">${esc(t('models.keep'))}</button>
          <button type="button" class="ord-btn red" data-cf="yes">${ic(okIcon)}${esc(okText)}</button></div>`;
			sheet.body.onclick = (ev) => {
				const btn = ev.target.closest('[data-cf]');
				if (!btn) return;
				closePop();
				if (btn.dataset.cf === 'yes') run();
			};
			opened(button, sheet);
		};
		// A small form in a sheet. `fields`: [{ f, ph, secret, mode, value }]. `onSave(val)` returns nothing when done (the
		// sheet closes), an error text to show, or true to stay open quietly (it focused the box that needs filling).
		const formSheet = (button, heading, subtitle, inputs, okText, onSave, memo) => {
			closePop();
			const sh = shell(null, 'ord-msheet', heading, subtitle);
			sh.pop.setAttribute('role', 'dialog');
			sh.pop.setAttribute('aria-label', heading);
			sh.body.innerHTML = `<div class="ord-sform">${inputs.map((val) => `<input class="js-input" data-f="${val.f}"${val.secret ? ' ' + SECRET_ATTRS : ''}${val.mode ? ` inputmode="${val.mode}" spellcheck="false"` : ''} placeholder="${esc(val.ph)}" value="${esc(val.value || '')}">`).join('')}
        ${memo ? `<div class="ord-offnote">${ic('info')}<span>${esc(memo)}</span></div>` : ''}
        <div class="ord-sfmsg gcard-meta"></div>
        <div class="ord-btns"><button type="button" class="ord-btn" data-sf="cancel">${esc(t('common.cancel'))}</button>
          <button type="button" class="ord-btn pri" data-sf="save">${ic('check')}${esc(okText)}</button></div></div>`;
			const box = (file) => sh.body.querySelector(`[data-f="${file}"]`);
			const val = (file) => ((box(file) || {}).value || '').trim();
			sh.body.onclick = async (ev) => {
				const btn = ev.target.closest('[data-sf]');
				if (!btn) return;
				if (btn.dataset.sf === 'cancel') {
					closePop();
					return;
				}
				btn.disabled = true;
				const error = await onSave(val, box);
				if (error) {
					btn.disabled = false;
					if (error !== true)
						sh.body.querySelector('.ord-sfmsg').innerHTML = WARN_ICON + ' ' + esc(error);
					return;
				}
				closePop();
			};
			opened(button, sh);
			if (!phone()) {
				const file = sh.body.querySelector('input');
				if (file) file.focus();
			}
			return sh;
		};
		const need = (pane, file) => {
			const val = pane(file);
			if (val) val.focus();
			return true;
		};

		// ---- the keys of an API card ----
		const addKeySheet = (button, provId) =>
			formSheet(
				button,
				t('models.acct_add'),
				cardOf(provId).label,
				[
					{ f: 'label', ph: t('models.acct_label_ph') },
					{ f: 'key', ph: t('models.acct_key_ph'), secret: 1 },
				],
				t('common.save'),
				(value, pane) => {
					if (!value('key')) return need(pane, 'key');
					const ln = items(provId);
					ln.push({
						label: value('label') || t('models.acct_n', { n: ln.length + 1 }),
						enabled: true,
						key: value('key'),
					});
					saveAcc(provId, ln);
				},
				t('models.acct_add_note'),
			);
		el.querySelectorAll('[data-addkey]').forEach(
			(btn) =>
				(btn.onclick = () =>
					isGw(btn.dataset.addkey)
						? advSheet(btn, null, btn.dataset.addkey)
						: addKeySheet(btn, btn.dataset.addkey)),
		);

		// ---- Muse: every change goes through /provider/muse/ ----
		const museInfo = () => cardOf('muse').muse || {};
		const musePost = (href, content) => postJson(href, content, 180000);
		const museAddSheet = (button) =>
			formSheet(
				button,
				t('models.pacct_add'),
				'Muse',
				[
					{ f: 'label', ph: t('models.acname_ph') },
					{ f: 'cookie', ph: t('models.muse_cookie_ph'), secret: 1 },
				],
				t('models.muse_connect_short'),
				async (value, pane) => {
					if (!value('cookie')) return need(pane, 'cookie');
					const resp = await musePost('/provider/muse/account', {
						op: 'add',
						label: value('label'),
						cookie: value('cookie'),
					});
					if (!resp || !resp.ok) return (resp && resp.error) || t('app.err_cap');
					setTimeout(c.again, 0);
					return resp.warn || undefined;
				},
				t('models.muse_add_note'),
			);
		const museGwSheet = (button) =>
			formSheet(
				button,
				t('models.muse_gw_t'),
				museInfo().base || '',
				[
					{
						f: 'base',
						ph: t('models.muse_base_ph'),
						mode: 'url',
						value: cardOf('muse').muse_base || '',
					},
					{
						f: 'key',
						ph: t(museInfo().key_from === 'page' ? 'models.muse_key_keep' : 'models.muse_key_ph'),
						secret: 1,
					},
					{
						f: 'models',
						ph: t('models.muse_models_ph'),
						value: (cardOf('muse').muse_models || []).join(', '),
					},
				],
				t('common.save'),
				async (value) => {
					const resp = await musePost('/provider/muse/gateway', {
						base: value('base'),
						key: value('key'),
						models: value('models'),
					});
					if (!resp || !resp.ok) return (resp && resp.error) || t('app.err_cap');
					forgetModelLists();
					try {
						await fetch('/provider/models?provider=muse&refresh=1');
					} catch {}
					setTimeout(c.again, 0);
				},
				t('models.muse_gw_note'),
			);
		const museCookieSheet = (button, anchor) =>
			formSheet(
				button,
				t('models.muse_recookie'),
				anchor.label || 'Muse',
				[{ f: 'cookie', ph: t('models.muse_cookie_ph'), secret: 1 }],
				t('common.save'),
				async (value, pane) => {
					if (!value('cookie')) return need(pane, 'cookie');
					const resp = await musePost('/provider/muse/account', {
						op: 'cookie',
						id: anchor.id,
						cookie: value('cookie'),
					});
					if (!resp || !resp.ok) return (resp && resp.error) || t('app.err_cap');
					setTimeout(c.again, 0);
					return resp.warn || undefined;
				},
			);
		el.querySelectorAll('[data-museadd]').forEach((btn) => (btn.onclick = () => museAddSheet(btn)));
		el.querySelectorAll('[data-muse-menu]').forEach(
			(btn) =>
				(btn.onclick = () => {
					const arr = museInfo().accounts || [];
					const a = arr.find((val) => val.id === btn.dataset.museMenu) || {
						id: btn.dataset.museMenu,
					};
					const title = a.label || t('models.muse_acct_n');
					const act = async (content) => {
						const resp = await musePost(
							'/provider/muse/account',
							Object.assign({ id: a.id }, content),
						);
						if (!resp || !resp.ok) toast((resp && resp.error) || t('app.err_cap'), true);
						c.again();
					};
					menuSheet(
						btn,
						title,
						[
							[
								{
									ic: a.enabled ? 'pause' : 'play',
									label: t(a.enabled ? 'models.acct_disable' : 'models.acct_enable'),
									sub: a.enabled ? t('models.muse_off_d') : '',
									run: () => act({ op: a.enabled ? 'off' : 'on' }),
								},
								{
									ic: 'cookie',
									label: t('models.muse_recookie'),
									sub: a.error || t('models.muse_recookie_d'),
									run: () => museCookieSheet(btn, a),
								},
							],
							[
								{
									ic: 'trash-2',
									label: t('models.acct_rm'),
									danger: true,
									run: () =>
										confirmSheet(
											btn,
											t('models.rm_t', { ten: title }),
											t(arr.length > 1 ? 'models.muse_rm_q' : 'models.muse_rm_last_q', {
												ten: title,
											}),
											t('models.acct_rm'),
											'trash-2',
											() => act({ op: 'remove' }),
										),
								},
							],
						],
						a.error || '',
					);
				}),
		);

		// ---- A gateway card (OpenAI Compatible or Claude Compatible): one gateway
		// = a name, an address, a key and (for a seller that lists none) model names. The server checks the address and
		// the key before it saves (/provider/<card>/connect). ----
		const advSheet = (button, grp, ADVANCED) =>
			formSheet(
				button,
				t(grp ? 'models.adv_edit' : 'models.acct_add'),
				grp ? grp.label : cardOf(ADVANCED).label,
				[
					{ f: 'label', ph: t('models.adv_label_ph'), value: grp ? grp.label : '' },
					{ f: 'base', ph: t(GW_TEXT[ADVANCED].base), mode: 'url', value: grp ? grp.base : '' },
					{
						f: 'key',
						ph:
							grp && grp.key
								? t('models.key_change_ph', { duoi: grp.key.slice(-4) })
								: t(GW_TEXT[ADVANCED].key),
						secret: 1,
					},
					{
						f: 'models',
						ph: t('models.adv_models_ph'),
						value: grp ? (grp.models || []).join(', ') : '',
					},
				],
				t(grp ? 'common.save' : 'models.connect'),
				async (value, pane) => {
					if (!/^https?:\/\//i.test(value('base'))) {
						pane('base').focus();
						return t('models.oc_need_base');
					}
					if (!grp && GW_TEXT[ADVANCED].needKey && !value('key')) return need(pane, 'key');
					let resp;
					try {
						resp = await postJson(
							'/provider/' + ADVANCED + '/connect',
							{
								id: grp ? grp.id : '',
								add: !grp,
								label: value('label'),
								base: value('base'),
								key: value('key'),
								models: value('models'),
							},
							60000,
						);
					} catch (err) {
						resp = { ok: false, error: String(err) };
					}
					if (!resp || !resp.ok) {
						if (resp && resp.need_models) pane('models').focus();
						return (resp && resp.error) || t('app.err_cap');
					}
					forgetModelLists();
					setTimeout(c.again, 0);
				},
				t(GW_TEXT[ADVANCED].add),
			);
		el.querySelectorAll('.ord-acct[data-dnd^="adv:"]').forEach((listItem) => {
			const id = listItem.dataset.id,
				ADV = listItem.dataset.dnd.slice(4);
			const idx = () => items(ADV).findIndex((anchor) => anchor.id === id);
			listItem.querySelector('[data-adv-menu]').onclick = (evt) => {
				const button = evt.currentTarget,
					grp = (c.accts[ADV] || []).find((val) => val.id === id) || {};
				const ix = idx(),
					count = items(ADV).length;
				const saveAdv = (arr, dropped) =>
					save({ adv_keys: { provider: ADV, items: arr, removed: dropped || [] } });
				menuSheet(
					button,
					grp.label || id,
					[
						[
							{
								ic: grp.enabled ? 'pause' : 'play',
								label: t(grp.enabled ? 'models.acct_disable' : 'models.acct_enable'),
								sub: grp.enabled ? t('models.acct_disable_d') : '',
								run: () => {
									const ln = items(ADV);
									ln[idx()].enabled = !ln[idx()].enabled;
									saveAdv(ln);
								},
							},
							{
								ic: 'pencil',
								label: t('models.adv_edit'),
								sub: t('models.adv_edit_d'),
								run: () => advSheet(button, grp, ADV),
							},
							ix > 0 && {
								ic: 'arrow-up',
								label: t('models.move_up'),
								run: () => saveAdv(OPEN_MARK.move(items(ADV), idx(), idx() - 1)),
							},
							ix < count - 1 && {
								ic: 'arrow-down',
								label: t('models.move_down'),
								run: () => saveAdv(OPEN_MARK.move(items(ADV), idx(), idx() + 1)),
							},
						],
						[
							{
								ic: 'trash-2',
								label: t('models.acct_rm'),
								danger: true,
								run: () =>
									confirmSheet(
										button,
										t('models.rm_t', { ten: grp.label }),
										t(count > 1 ? 'models.acct_rm_q' : 'models.acct_rm_last_q', { ten: grp.label }),
										t('models.acct_rm'),
										'trash-2',
										() => {
											if (count > 1) {
												const ln = items(ADV);
												ln.splice(idx(), 1);
												saveAdv(ln, [id]);
											} else disconnectCard(el, ADV, null, cardOf(ADV).label, true);
										},
									),
							},
						],
					],
					grp.host,
				);
			};
		});
		el.querySelectorAll('.ord-acct[data-dnd^="acct:"]').forEach((listItem) => {
			const pid = listItem.dataset.dnd.slice(5),
				id = listItem.dataset.id;
			const idx = () => items(pid).findIndex((anchor) => anchor.id === id);
			listItem.querySelector('[data-acct-menu]').onclick = (evt) => {
				const button = evt.currentTarget,
					anchor = items(pid)[idx()] || {},
					ix = idx(),
					count = items(pid).length;
				const title = anchor.label || t('models.acct_n', { n: ix + 1 });
				menuSheet(
					button,
					title,
					[
						[
							{
								ic: anchor.enabled ? 'pause' : 'play',
								label: t(anchor.enabled ? 'models.acct_disable' : 'models.acct_enable'),
								sub: anchor.enabled ? t('models.acct_disable_d') : '',
								run: () => {
									const ln = items(pid);
									ln[idx()].enabled = !ln[idx()].enabled;
									saveAcc(pid, ln);
								},
							},
							{
								ic: 'pencil',
								label: t('models.acct_rename'),
								run: () =>
									formSheet(
										button,
										t('models.acct_rename'),
										title,
										[{ f: 'label', ph: t('models.acct_label_ph'), value: anchor.label }],
										t('common.save'),
										(value, pane) => {
											if (!value('label')) return need(pane, 'label');
											const ln = items(pid);
											ln[idx()].label = value('label');
											saveAcc(pid, ln);
										},
									),
							},
							{
								ic: 'key-round',
								label: t('models.acct_rekey'),
								sub: t('models.acct_rekey_d'),
								run: () =>
									formSheet(
										button,
										t('models.acct_rekey'),
										title,
										[{ f: 'key', ph: t('models.acct_key_ph'), secret: 1 }],
										t('common.save'),
										(value, pane) => {
											if (!value('key')) return need(pane, 'key');
											const ln = items(pid);
											ln[idx()].key = value('key');
											saveAcc(pid, ln);
										},
									),
							},
							ix > 0 && {
								ic: 'arrow-up',
								label: t('models.move_up'),
								run: () => saveAcc(pid, OPEN_MARK.move(items(pid), idx(), idx() - 1)),
							},
							ix < count - 1 && {
								ic: 'arrow-down',
								label: t('models.move_down'),
								run: () => saveAcc(pid, OPEN_MARK.move(items(pid), idx(), idx() + 1)),
							},
						],
						[
							{
								ic: 'trash-2',
								label: t('models.acct_rm'),
								danger: true,
								run: () =>
									confirmSheet(
										button,
										t('models.rm_t', { ten: title }),
										t(count > 1 ? 'models.acct_rm_q' : 'models.acct_rm_last_q', { ten: title }),
										t('models.acct_rm'),
										'trash-2',
										() => {
											const ln = items(pid);
											ln.splice(idx(), 1);
											saveAcc(pid, ln);
										},
									),
							},
						],
					],
					cardOf(pid).label,
				);
			};
		});

		// ---- the accounts of a plan card: order, on/off, sign in again, rename, remove, add ----
		// A new account needs its name before the sign-in starts (accounts must never read alike).
		const needLabel = (pane) => {
			const input = pane.querySelector('[data-f="label"]');
			if (!input || input.value.trim()) return true;
			input.classList.add('need');
			input.placeholder = t('models.acname_need');
			input.focus();
			return false;
		};
		// Rename one account of a plan card; account 1 too, which is the card's own sign-in.
		const renamePlan = (button, provId, key, title, text) =>
			formSheet(
				button,
				t('models.acct_rename'),
				title,
				[{ f: 'label', ph: t('models.pacct_label_ph'), value: text || '' }],
				t('common.save'),
				(value, pane) => {
					if (!value('label')) return need(pane, 'label');
					const ln = items(provId),
						val = ln.find((anchor) => anchor.id === key);
					if (val) val.label = value('label');
					saveAcc(provId, ln);
				},
			);
		async function planLogin(pid, box) {
			const msg = box.querySelector('.ord-addmsg'),
				stage = box.querySelector('.ord-pstep');
			const run = box.querySelector('[data-pacct-go]');
			// Signed in: the sheet closes (without cancelling the finished sign-in) and the card draws the new account.
			const done = () => {
				delete box.dataset.acc;
				closePop();
				c.again();
			};
			if (!box.dataset.re && !needLabel(box)) return;
			run.disabled = true;
			msg.textContent = t('models.opening');
			let r;
			const updText = Date.now();
			for (;;) {
				try {
					r = await postJson(
						'/plan-accounts/login-start',
						{
							provider: pid,
							account_id: box.dataset.re || '',
							label: box.querySelector('[data-f="label"]').value.trim(),
						},
						60000,
					);
				} catch (err) {
					r = { ok: false, error: String(err) };
				}
				// An old Claude Code is updated in the background first; the sheet asks again every few seconds.
				if (!(r && r.updating) || !box.isConnected || Date.now() - updText > 8 * 60 * 1000) break;
				msg.textContent = r.error || t('models.opening');
				await new Promise((resp) => setTimeout(resp, 4000));
			}
			run.disabled = false;
			msg.textContent = '';
			if (!r || !r.ok) {
				msg.innerHTML = WARN_ICON + ' ' + esc((r && r.error) || t('app.err_cap'));
				return;
			}
			if (r.connected) {
				done();
				return;
			}
			box.dataset.acc = r.account_id;
			run.hidden = true;
			stage.innerHTML =
				`<div>${esc(t('models.pacct_open'))}</div>
        <div class="ord-plink"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.url)}</a></div>` +
				(r.code
					? `<div>${esc(t('models.pacct_code'))} <code class="ord-pcode">${esc(r.code)}</code></div>`
					: '') +
				(r.needs_code
					? `<div class="prov-action" style="margin-top:0"><input class="js-input" data-f="code" autocomplete="off" placeholder="${esc(t('models.pacct_paste'))}">
              <button type="button" class="gcard-btn" data-pacct-code="1">${esc(t('models.pacct_confirm'))}</button></div>`
					: `<div class="gcard-meta">${ic('loader', { cls: 'ic-spin' })} ${esc(t('models.pacct_wait'))}</div>`);
			if (r.needs_code) {
				const button = stage.querySelector('[data-pacct-code]');
				button.onclick = async () => {
					const codeText = stage.querySelector('[data-f="code"]').value.trim();
					if (!codeText) {
						stage.querySelector('[data-f="code"]').focus();
						return;
					}
					button.disabled = true;
					let data;
					try {
						data = await postJson(
							'/plan-accounts/login-code',
							{ provider: pid, account_id: r.account_id, code: codeText },
							60000,
						);
					} catch (err) {
						data = { ok: false, error: String(err) };
					}
					button.disabled = false;
					if (data && data.ok) {
						done();
						return;
					}
					msg.innerHTML = WARN_ICON + ' ' + esc((data && data.error) || t('app.err_cap'));
				};
				// Claude (2026-11-22, `claude setup-token`): a browser on the machine running Naota finishes it without a
				// code, so the sheet also asks, like ChatGPT and Grok below.
				if (pid !== 'anthropic-cli') return;
			}
			// ChatGPT and Grok finish on the web: ask every 3 seconds, for up to 15 minutes (the code's lifetime).
			const han = Date.now() + 15 * 60 * 1000;
			const tick = async () => {
				if (!box.isConnected || box.dataset.acc !== r.account_id) return;
				let data = null;
				try {
					data = await (
						await fetch(
							'/plan-accounts/login-poll?provider=' +
								encodeURIComponent(pid) +
								'&account_id=' +
								encodeURIComponent(r.account_id),
						)
					).json();
				} catch {}
				if (data && data.connected) {
					done();
					return;
				}
				if (data && data.ok === false && data.error) {
					msg.innerHTML = WARN_ICON + ' ' + esc(data.error);
					return;
				}
				if (Date.now() < han) setTimeout(tick, 3000);
				else msg.innerHTML = WARN_ICON + ' ' + esc(t('models.timeout_login'));
			};
			setTimeout(tick, 3000);
		}
		// Add (or sign in again) an account of a plan card, in a sheet. Closing it stops a sign-in that never finished.
		const planSheet = (button, provId, idRe, labelRe) => {
			if (provId === 'antigravity-cli') return agySheet(button, idRe, labelRe);
			closePop();
			const sheet = shell(
				null,
				'ord-msheet',
				t(idRe ? 'models.pacct_relogin' : 'models.pacct_add'),
				cardOf(provId).label,
				logoOf(provId),
			);
			sheet.pop.setAttribute('role', 'dialog');
			sheet.body.innerHTML = `<div class="ord-addbox ord-sform" data-pacct-box="${esc(provId)}">
          <input class="js-input" data-f="label" placeholder="${esc(t('models.pacct_label_ph'))}" value="${esc(labelRe || '')}">
          <div class="ord-offnote">${ic('info')}<span>${esc(t('models.pacct_warn'))} ${esc(t('models.pacct_warn2'))}</span></div>
          <div class="ord-pstep"></div>
          <span class="gcard-meta ord-addmsg"></span>
          <div class="ord-btns"><button type="button" class="ord-btn" data-pacct-cancel="1">${esc(t('common.cancel'))}</button>
            <button type="button" class="ord-btn pri" data-pacct-go="${esc(provId)}">${ic('external-link')}${esc(t('models.pacct_get_link'))}</button></div>
        </div>`;
			const pane = sheet.body.querySelector('.ord-addbox');
			if (idRe) pane.dataset.re = idRe;
			pane.querySelector('[data-pacct-go]').onclick = () => planLogin(provId, pane);
			pane.querySelector('[data-pacct-cancel]').onclick = () => closePop();
			opened(button, sheet, null, () => {
				if (pane.dataset.acc)
					postJson('/plan-accounts/login-cancel', {
						provider: provId,
						account_id: pane.dataset.acc,
					}).catch(() => {});
			});
			if (idRe) planLogin(provId, pane);
		};
		// An extra Google account for Antigravity (Linux only, plan_accounts). agy signs in on a keyboard screen, so the
		// sheet copies this account's sign-in command for Naota's Terminal page, then waits for its token file.
		const agySheet = (button, idRe, labelRe) => {
			const pid = 'antigravity-cli';
			closePop();
			const sheet = shell(
				null,
				'ord-msheet',
				t(idRe ? 'models.pacct_relogin' : 'models.agy_acc_add'),
				cardOf(pid).label,
				logoOf(pid),
			);
			sheet.pop.setAttribute('role', 'dialog');
			sheet.body.innerHTML = `<div class="ord-addbox ord-sform" data-pacct-box="${pid}">
          <input class="js-input" data-f="label" placeholder="${esc(t('models.agy_acc_label_ph'))}" value="${esc(labelRe || '')}">
          <div class="ord-offnote">${ic('triangle-alert')}<span>${esc(t('models.agy_acc_warn'))}</span></div>
          <div class="ord-mgrp ord-steps">
            <div class="ord-mi"><span class="ord-mic">${ic('terminal')}</span><span class="ord-mt">${esc(t('models.agy_step1'))}<span class="ord-ms">${esc(t('models.agy_step1_d'))}</span></span></div>
            <div class="ord-mi"><span class="ord-mic">${ic('log-in')}</span><span class="ord-mt">${esc(t('models.agy_step2'))}<span class="ord-ms">${esc(t('models.agy_step2_d'))}</span></span></div>
            <div class="ord-mi"><span class="ord-mic">${ic('circle-check')}</span><span class="ord-mt">${esc(t('models.agy_step3'))}<span class="ord-ms">${esc(t('models.agy_step3_d'))}</span></span></div>
          </div> <div class="ord-pstep"></div>
          <div class="ord-offnote">${ic('info')}<span>${esc(t('models.agy_acc_note'))}</span></div>
          <span class="gcard-meta ord-addmsg"></span>
          <div class="ord-btns"><button type="button" class="ord-btn" data-pacct-cancel="1">${esc(t('common.cancel'))}</button>
            <button type="button" class="ord-btn pri" data-pacct-go="${pid}">${ic('terminal')}${esc(t('models.agy_open_term'))}</button></div>
        </div>`;
			const box = sheet.body.querySelector('.ord-addbox');
			if (idRe) box.dataset.re = idRe;
			const msg = box.querySelector('.ord-addmsg'),
				stage = box.querySelector('.ord-pstep');
			box.querySelector('[data-pacct-cancel]').onclick = () => closePop();
			box.querySelector('[data-pacct-go]').onclick = async (evt) => {
				const run = evt.currentTarget;
				if (!box.dataset.re && !needLabel(box)) return;
				run.disabled = true;
				let r;
				try {
					r = await postJson(
						'/plan-accounts/login-start',
						{
							provider: pid,
							account_id: box.dataset.re || '',
							label: box.querySelector('[data-f="label"]').value.trim(),
						},
						30000,
					);
				} catch (err) {
					r = { ok: false, error: String(err) };
				}
				run.disabled = false;
				if (!r || !r.ok || !r.terminal) {
					msg.innerHTML = WARN_ICON + ' ' + esc((r && r.error) || t('app.err_cap'));
					return;
				}
				box.dataset.acc = r.account_id;
				let copied = false;
				try {
					await navigator.clipboard.writeText(r.terminal);
					copied = true;
				} catch {}
				stage.innerHTML = `<div>${esc(t(copied ? 'models.agy_copied' : 'models.agy_copy_this'))}</div><code class="ord-cmd">${esc(r.terminal)}</code>`;
				run.hidden = true;
				// Wait for the account's token file for up to 15 minutes, also while the owner is on the Terminal page.
				const job = { live: true };
				const han = Date.now() + 15 * 60 * 1000;
				const tick = async () => {
					if (!job.live) return;
					let data = null;
					try {
						data = await (
							await fetch(
								'/plan-accounts/login-poll?provider=' +
									pid +
									'&account_id=' +
									encodeURIComponent(r.account_id),
							)
						).json();
					} catch {}
					if (data && data.connected) {
						job.live = false;
						delete box.dataset.acc;
						if (box.isConnected) closePop();
						if (el.isConnected) c.again();
						return;
					}
					if (Date.now() < han) setTimeout(tick, 3000);
					else {
						job.live = false;
						if (box.isConnected) msg.innerHTML = WARN_ICON + ' ' + esc(t('models.timeout_login'));
					}
				};
				setTimeout(tick, 3000);
				box._job = job;
				// Going to the Terminal page closes the sheet but keeps the sign-in waiting; back on this page the new account
				// shows once agy has written its token.
				stage.insertAdjacentHTML(
					'beforeend',
					`<button type="button" class="ord-btn pri" data-open-term="1">${ic('terminal')}${esc(t('models.agy_open_term'))}</button>`,
				);
				stage.querySelector('[data-open-term]').onclick = () => {
					delete box.dataset.acc; // closing must not cancel the sign-in now
					closePop();
					try {
						window.NaotaNav.go('terminal');
					} catch {}
				};
			};
			opened(button, sheet, null, () => {
				if (!box.dataset.acc) return;
				if (box._job) box._job.live = false;
				postJson('/plan-accounts/login-cancel', {
					provider: pid,
					account_id: box.dataset.acc,
				}).catch(() => {});
			});
		};
		el.querySelectorAll('[data-addacc]').forEach(
			(btn) => (btn.onclick = () => planSheet(btn, btn.dataset.addacc)),
		);
		el.querySelectorAll('.ord-acct[data-dnd^="pacct:"]').forEach((listItem) => {
			const pid = listItem.dataset.dnd.slice(6),
				id = listItem.dataset.id;
			const idx = () => items(pid).findIndex((anchor) => anchor.id === id);
			listItem.querySelector('[data-acct-menu]').onclick = (evt) => {
				const button = evt.currentTarget,
					anchor = (c.accts[pid] || []).find((val) => val.id === id) || {};
				const startIdx = idx(),
					count = items(pid).length;
				const title =
					anchor.label ||
					(anchor.main ? t('models.pacct_main') : t('models.pacct_n', { n: startIdx + 1 }));
				const lines = [
					{
						ic: anchor.enabled ? 'pause' : 'play',
						label: t(anchor.enabled ? 'models.acct_disable' : 'models.acct_enable'),
						sub: anchor.enabled ? t('models.acct_disable_d') : '',
						run: () => {
							const ln = items(pid);
							ln[idx()].enabled = !ln[idx()].enabled;
							saveAcc(pid, ln);
						},
					},
				];
				// Account 1 is the machine's own sign-in: it can be turned off here, not removed or signed in again.
				lines.push({
					ic: 'pencil',
					label: t('models.acct_rename'),
					run: () => renamePlan(button, pid, id, title, anchor.label),
				});
				if (!anchor.main)
					lines.push({
						ic: 'log-in',
						label: t('models.pacct_relogin'),
						run: () => planSheet(button, pid, id, anchor.label || ''),
					});
				if (startIdx > 0)
					lines.push({
						ic: 'arrow-up',
						label: t('models.move_up'),
						run: () => saveAcc(pid, OPEN_MARK.move(items(pid), idx(), idx() - 1)),
					});
				if (startIdx < count - 1)
					lines.push({
						ic: 'arrow-down',
						label: t('models.move_down'),
						run: () => saveAcc(pid, OPEN_MARK.move(items(pid), idx(), idx() + 1)),
					});
				menuSheet(
					button,
					title,
					[
						lines,
						anchor.main
							? []
							: [
									{
										ic: 'trash-2',
										label: t('models.acct_rm'),
										danger: true,
										run: () =>
											confirmSheet(
												button,
												t('models.rm_t', { ten: title }),
												t('models.pacct_rm_q', { ten: title }),
												t('models.acct_rm'),
												'trash-2',
												() => {
													const ln = items(pid),
														ix = idx();
													const removedList = ln.splice(ix, 1)[0];
													saveAcc(pid, ln, [removedList.id]);
												},
											),
									},
								],
					],
					cardOf(pid).label,
				);
			};
		});

		// ---- "Connect another provider": one tap unfolds every provider not signed in yet, right under the button, and
		// a second tap folds them ("no popup there, a click should just open all the connections"). ----
		const more = el.querySelector('#ordMore');
		const showOff = (isOpen) => {
			const pane = el.querySelector('#ordOff');
			if (!pane) return null;
			pane.hidden = !isOpen;
			el._ordUi.showOff = isOpen;
			el._ordUi.set = true;
			if (more) more.setAttribute('aria-expanded', String(isOpen));
			return pane;
		};
		if (more)
			more.onclick = () => {
				const pane = showOff(el.querySelector('#ordOff').hidden);
				if (pane && !pane.hidden) more.scrollIntoView({ block: 'start', behavior: 'smooth' });
			};

		el.querySelectorAll('[data-ordpop]').forEach(
			(button) =>
				(button.onclick = () => {
					const before = !!openPop && openPop.btn === button;
					closePop();
					if (before) return;
					const wrapper = button.closest('.ord-chips'),
						pid = wrapper.dataset.p,
						background = pid === '__bg';
					const cur = background ? c.bgCfg : c.prof(pid);
					const currentProvider = background ? c.bgCfg.provider : pid;
					if (button.dataset.ordpop === 'eff') {
						const SS = window.NaotaEffortSlider;
						const caption = background
							? t('models.h_aux')
							: (c.connList.find((entry) => entry.id === pid) || {}).label || pid;
						const sheet = shell(wrapper, 'eff-pop', t('models.eff_title'), caption);
						sheet.pop.setAttribute('role', 'dialog');
						sheet.pop.setAttribute('aria-label', t('eff.head'));
						const locked = SS.isLocked(currentProvider, cur.model);
						let timeout = 0;
						// Fast mode: the composer's bolt ("the bolt is missing"). One setting for the whole app; it
						// is greyed out on a model without Fast mode, same rule as the composer (NaotaModelBar.fastNote).
						const func =
							window.NaotaModelBar && window.NaotaModelBar.fastNote
								? window.NaotaModelBar.fastNote(currentProvider, cur.model)
								: { supported: false, note: 'fast.none' };
						const range = SS.mount(sheet.body, {
							value: cur.reasoning,
							locked: locked,
							lockedValue: locked ? SS.lockedLevel(cur.model) : '',
							fast: {
								supported: func.supported,
								on: c.fast,
								title: () => 'Fast mode\n' + t(func.note),
								onToggle: async (enabled) => {
									c.fast = enabled;
									el.querySelectorAll('.ord-echip .ord-fast').forEach((val) => {
										val.hidden = !(enabled && val.dataset.ok === '1');
									});
									await saveSetting('model', { fast: enabled });
									window.dispatchEvent(
										new CustomEvent('naota:fast-changed', { detail: { on: enabled } }),
									);
								},
							},
							onChange: (value) => {
								cur.reasoning = value;
								button.querySelector('.ord-etxt').textContent = c.effName(value);
								clearTimeout(timeout);
								timeout = setTimeout(
									() =>
										saveSetting(
											'model',
											background
												? { auxiliary: { reasoning: value } }
												: { profile: { provider: pid, reasoning: value } },
										),
									300,
								);
							},
						});
						opened(button, sheet, range);
						if (range.focus && !phone()) range.focus();
						return;
					}
					// One card's own models: "Default" (the provider picks) first, then the model in use, then the rest A-Z, so a
					// long catalog (Groq lists dozens of odd ids) never buries the one row people look for.
					const text = (c.connList.find((entry) => entry.id === pid) || {}).label || pid;
					const sh = shell(wrapper, 'mb-pop', text);
					const popover = sh.pop;
					popover.setAttribute('role', 'listbox');
					sh.body.innerHTML =
						`<input class="mb-search" type="search" enterkeyhint="search" placeholder="${esc(t('mpick.search_ph'))}">` +
						`<div class="ord-mlist"></div>`;
					const MLIST = window.NaotaModelList;
					// Every open asks the server again. It
					// used to open on `peek` and ask only when nothing was in hand, so a list kept from earlier stayed for good: 3
					// models of a switched-off account while the account in use had 10. What is in hand is drawn at once, with a
					// "loading" line under it, and the fresh list replaces it when it comes.
					let ids = MLIST ? MLIST.peek(pid) : [],
						q = '',
						loading = !!MLIST;
					const row = (key) => {
						const enabled = key === (cur.model || '');
						return `<div class="mb-item${enabled ? ' cur' : ''}" role="option" tabindex="0" aria-selected="${enabled}" data-m="${esc(key)}"><span class="tick">${enabled ? ic('check', { cls: 'ic-ok' }) : ''}</span><span class="ord-mname">${esc(key || defName(pid))}</span></div>`;
					};
					const wait = `<div class="mb-empty pg-loading">${esc(t('mpick.loading'))}</div>`;
					const draw = () => {
						const pane = sh.body.querySelector('.ord-mlist');
						if (ids == null) {
							pane.innerHTML = wait;
							return;
						}
						const f = q.trim().toLowerCase();
						const hit = (key) => !f || (key || defName(pid)).toLowerCase().includes(f);
						const current = cur.model || '';
						const remaining = ids
							.filter((key) => key && key !== current)
							.sort((anchor, btn) => anchor.localeCompare(btn));
						const upper = [''].concat(current ? [current] : []).filter(hit);
						const every = remaining.filter(hit);
						pane.innerHTML =
							(!upper.length && !every.length
								? `<div class="mb-empty">${esc(t('mpick.no_match'))}</div>`
								: upper.map(row).join('') +
									(every.length
										? `<div class="mb-prov ord-msec"><span>${esc(t('models.sheet_all'))}</span></div>` +
											every.slice(0, 200).map(row).join('')
										: '')) + (loading ? wait : ''); // last, so the rows above never jump when the fresh list lands
					};
					draw();
					opened(button, sh);
					if (MLIST)
						MLIST.refresh(pid).then((val) => {
							loading = false;
							// An empty answer does not wipe a list already in hand (the server or the network failed this once).
							if ((val && val.length) || ids == null) ids = val || [];
							if (openPop && openPop.el === popover) draw();
						});
					const input = sh.body.querySelector('.mb-search');
					input.oninput = () => {
						q = input.value;
						draw();
					};
					sh.body.onclick = (ev) => {
						const entry = ev.target.closest('.mb-item[data-m]');
						if (!entry) return;
						const middle = entry.dataset.m;
						closePop();
						button.querySelector('.ord-mtxt').textContent = middle || defName(pid);
						save({ profile: { provider: pid, model: middle } });
					};
					sh.body.onkeydown = (ev) => {
						if (ev.key === 'Enter' && ev.target.classList.contains('mb-item')) ev.target.click();
					};
					// A computer types at once; a phone keeps the keyboard down until the search box is tapped.
					if (!phone()) input.focus();
				}),
		);

		// Background model: the composer-style list in a pull-up sheet on every screen (05/11/2026; the two-column picker only
		// when that list did not load). Both list signed-in providers only (spec 2.4.4).
		const auxChange = el.querySelector('#auxChange');
		if (auxChange)
			auxChange.onclick = () => {
				if (!window.NaotaModelList) {
					closePop();
					openModelPicker(
						c.connList,
						{ provider: c.bgCfg.provider, model: c.bgCfg.model },
						c.again,
						{
							title: t('models.aux_title'),
							note: t('models.aux_note2'),
							save: (vendor, module) =>
								saveSetting('model', { auxiliary: { provider: vendor, model: module } }),
						},
					);
					return;
				}
				const before = !!openPop && openPop.btn === auxChange;
				closePop();
				if (before) return;
				const sh = shell(auxChange.closest('.ord-chips'), 'mb-pop ord-bgpop', t('models.h_aux'));
				const pop = sh.pop;
				pop.setAttribute('role', 'listbox');
				pop.setAttribute('aria-label', t('models.h_aux'));
				opened(auxChange, sh);
				const st = { expanded: c.bgCfg.provider, filter: '' };
				const draw = async () => {
					const opt = {
						providers: c.connList,
						connectedOnly: true,
						expanded: st.expanded,
						filter: st.filter,
						noWait: true,
						selected: c.bgCfg.auto
							? { provider: '', model: '' }
							: { provider: c.bgCfg.provider, model: c.bgCfg.model },
						searchId: 'ordBgSearch',
					};
					const markup = await window.NaotaModelList.render(opt);
					if (!openPop || openPop.el !== pop) return;
					const typing = document.activeElement && document.activeElement.id === 'ordBgSearch';
					// First row: back to Automatic. Picking any model below is a choice by hand, which Naota then never replaces.
					const autoRow =
						`<div class="mb-item ${c.bgCfg.auto ? 'cur' : ''}" data-bgauto="1" role="option"><span class="tick">` +
						`${c.bgCfg.auto ? ic('check', { cls: 'ic-ok' }) : ''}</span><span>${esc(t('models.bg_auto_pick'))}</span></div>`;
					sh.body.innerHTML = autoRow + markup;
					const input = sh.body.querySelector('#ordBgSearch');
					if (input) {
						input.oninput = () => {
							st.filter = input.value;
							draw();
						};
						if (typing) {
							input.focus();
							input.setSelectionRange(input.value.length, input.value.length);
						}
					}
					if (opt.cho.length)
						Promise.all(opt.cho).then(() => {
							if (openPop && openPop.el === pop) draw();
						});
				};
				sh.body.onclick = (ev) => {
					if (ev.target.closest('[data-goto]')) {
						closePop();
						return;
					} // "fix it on the Models page": this IS that page
					if (ev.target.closest('[data-bgauto]')) {
						closePop();
						save({ auxiliary: { auto: true } });
						return;
					}
					const entry = ev.target.closest('.mb-item[data-model]');
					if (entry) {
						closePop();
						save({ auxiliary: { provider: entry.dataset.prov, model: entry.dataset.model } });
						return;
					}
					const hh = ev.target.closest('.mb-prov[data-prov]');
					if (hh && hh.dataset.prov) {
						st.expanded = st.expanded === hh.dataset.prov ? '' : hh.dataset.prov;
						draw();
					}
				};
				draw();
			};

		// ---- "Use again now" on a card the router skips for a quota refusal ----
		const retry = async (provId) => {
			const form = new FormData();
			form.append('provider', provId);
			try {
				await fetch('/routing/retry', { method: 'POST', body: form });
			} catch {}
			c.again();
		};
		el.querySelectorAll('[data-retry]').forEach(
			(btn) =>
				(btn.onclick = () => {
					btn.disabled = true;
					retry(btn.dataset.retry);
				}),
		);

		// ---- background work runs on this card ("the card should say which one does background work") --
		const setBg = (provId) =>
			save({ auxiliary: { provider: provId, model: c.prof(provId).model || '' } });
		el.querySelectorAll('[data-setbg]').forEach(
			(btn) =>
				(btn.onclick = () => {
					btn.disabled = true;
					setBg(btn.dataset.setbg);
				}),
		);
		el.querySelectorAll('[data-cccheck]').forEach(
			(btn) => (btn.onclick = () => refreshClaudeCard(el, true)),
		);

		// ---- Disconnect asks in a sheet first; each provider then leaves its own way (disconnectCard) ----
		const discSheet = (button, provId) => {
			const entry = cardOf(provId);
			const query =
				provId === 'anthropic-cli'
					? t('models.cc_logout_confirm')
					: t(provId === 'antigravity-cli' ? 'models.agy_disc_q' : 'models.disc_q', {
							ten: entry.label,
						});
			confirmSheet(
				button,
				t('models.disc_t', { ten: entry.label }),
				query,
				t('models.disconnect'),
				'log-out',
				() => disconnectCard(el, provId, button, entry.label, true),
			);
		};
		el.querySelectorAll('[data-disccard]').forEach(
			(btn) => (btn.onclick = () => discSheet(btn, btn.dataset.disccard)),
		);

		// ---- a card's ⋯: every action of the card in one pull-up sheet, grouped as in the approved design ----
		el.querySelectorAll('[data-cmenu]').forEach(
			(btn) =>
				(btn.onclick = () => {
					const pid = btn.dataset.cmenu,
						entry = cardOf(pid);
					const idx = c.order.indexOf(pid),
						count = c.order.length;
					const card = btn.closest('.prov-card');
					const q = (picker) => card && card.querySelector(picker);
					const chip = (key) => () => {
						const val = q(`.ord-chips[data-p="${pid}"] [data-ordpop="${key}"]`);
						if (val) val.click();
					};
					const promise = c.prof(pid);
					const verify = q('[data-agycheck], [data-grokcheck]');
					const until = c.limited[pid]
						? new Date(c.limited[pid] * 1000).toLocaleString([], {
								hour: '2-digit',
								minute: '2-digit',
								day: '2-digit',
								month: '2-digit',
							})
						: '';
					menuSheet(
						btn,
						entry.label,
						[
							[
								{
									ic: 'cpu',
									label: t('models.change_model').replace(/\s*▾$/, ''),
									sub: promise.model || defName(pid),
									run: chip('model'),
								},
								{
									ic: 'gauge',
									label: t('models.eff_title'),
									sub: c.effName(promise.reasoning),
									run: chip('eff'),
								},
							],
							[
								c.limited[pid] && {
									ic: 'rotate-cw',
									label: t('models.retry_now'),
									sub: t('models.retry_now_d', { gio: until }),
									tone: 'warn',
									run: () => retry(pid),
								},
							],
							[
								c.bgCfg.provider === pid
									? {
											ic: 'workflow',
											label: t('models.bg_running'),
											sub: t('models.bg_d'),
											tone: 'bgsel',
											sel: true,
										}
									: {
											ic: 'workflow',
											label: t('models.use_bg'),
											sub: t('models.bg_d'),
											run: () => setBg(pid),
										},
							],
							[
								idx > 0 && {
									ic: 'star',
									label: t('models.make_main'),
									sub: t('models.make_main_d'),
									tone: 'acc',
									run: () => save({ order: OPEN_MARK.move(c.order, idx, 0) }),
								},
								idx > 1 && {
									ic: 'arrow-up',
									label: t('models.move_up'),
									run: () => save({ order: OPEN_MARK.move(c.order, idx, idx - 1) }),
								},
								idx >= 0 &&
									idx < count - 1 && {
										ic: 'arrow-down',
										label: t('models.move_down'),
										run: () => save({ order: OPEN_MARK.move(c.order, idx, idx + 1) }),
									},
							],
							[
								q('[data-addkey]') && {
									ic: 'key-round',
									label: t('models.acct_add'),
									sub: t('models.acct_add_d'),
									run: () => (isGw(pid) ? advSheet(btn, null, pid) : addKeySheet(btn, pid)),
								},
								q('[data-museadd]') && {
									ic: 'user-plus',
									label: t('models.pacct_add'),
									sub: t('models.muse_add_note'),
									run: () => museAddSheet(btn),
								},
								pid === 'muse' && {
									ic: 'plug-zap',
									label: t('models.muse_gw_t'),
									sub: museInfo().base || '',
									run: () => museGwSheet(btn),
								},
								q('[data-addacc]') && {
									ic: 'user-plus',
									label: t('models.pacct_add'),
									sub: t('models.pacct_add_d'),
									run: () => planSheet(btn, pid),
								},
								// A plan card with one account has no list to rename it from: its name is edited here.
								PLAN_CLI.indexOf(pid) >= 0 &&
									(c.accts[pid] || []).length < 2 &&
									!(pid === 'anthropic-cli' && entry.auth_mode === 'api_key') && {
										ic: 'pencil',
										label: t('models.acname_edit'),
										sub: ACCT_NAMES[pid] || t('models.acname_none'),
										run: () => renamePlan(btn, pid, 'main', entry.label, ACCT_NAMES[pid]),
									},
								pid === 'anthropic-cli'
									? {
											ic: 'refresh-cw',
											label: t('qs.recheck'),
											sub: t('models.check_d'),
											run: () => refreshClaudeCard(el, true),
										}
									: verify && {
											ic: 'refresh-cw',
											label: t('qs.recheck'),
											sub: t('models.check_d'),
											run: () => verify.click(),
										},
							],
							// Claude Code on an API key: the key is chosen with the card's own switch, there is no plan login to drop.
							[
								!(pid === 'anthropic-cli' && entry.auth_mode === 'api_key') && {
									ic: 'log-out',
									label: t('models.disconnect_full'),
									sub: t('models.disc_d'),
									danger: true,
									run: () => discSheet(btn, pid),
								},
							],
						],
						idx === 0
							? 'MAIN · ' + c.kindTag(entry)
							: t('models.ord_backup', { n: idx }) + ' · ' + c.kindTag(entry),
						logoOf(pid),
					);
				}),
		);
	}

	// One Disconnect for every card ("check that every model card can be disconnected"). Each
	// provider keeps its own way out: a plan logs out, an API card forgets its keys, a home Ollama forgets its address,
	// Antigravity runs its own sign-out when it has one and is switched off in Naota either way. The card then leaves
	// the usage order and the next card becomes MAIN.
	const DISC_URL = {
		'anthropic-cli': '/claude/logout',
		'openai-oauth': '/oauth/openai/disconnect',
		'grok-cli': '/grok/logout',
		'antigravity-cli': '/antigravity/logout',
	};
	// `sure`: the Models page already asked in its own sheet.
	async function disconnectCard(node, provId, button, text, sure) {
		const query =
			provId === 'anthropic-cli'
				? t('models.cc_logout_confirm')
				: t(provId === 'antigravity-cli' ? 'models.agy_disc_q' : 'models.disc_q', {
						ten: text || provId,
					});
		if (!sure && !window.confirm(query)) return;
		if (button) {
			button.disabled = true;
			button.textContent = t('models.disconnecting');
		}
		try {
			if (DISC_URL[provId]) await fetch(DISC_URL[provId], { method: 'POST' });
			else if (provId === 'ollama-local') {
				const form = new FormData();
				form.append('endpoint', '');
				await fetch('/ollama-local/endpoint', { method: 'POST', body: form });
			} else await saveSetting('model', { clear_key: provId });
		} catch {}
		_daHoiModel.delete(provId);
		if (node.isConnected) renderModelsCloudTab(node);
	}

	async function refreshClaudeCard(el, ep) {
		const stat = el.querySelector('#cliStatus'),
			act = el.querySelector('#cliAction');
		if (!stat || !act) {
			el._cliRedrawn = false;
			return;
		}
		let d;
		try {
			d = await (await fetch('/claude/status' + (ep ? '?refresh=1' : ''))).json();
		} catch {
			el._cliRedrawn = false;
			stat.textContent = t('models.cant_check');
			return;
		}
		veCapNhatClaude(el, d);
		// The install box is drawn with the card from the provider list. A check made later can
		// disagree (installed or removed meanwhile), so redraw the tab once; the flag stops a loop
		// when the two sources keep disagreeing.
		const hasPane = !!el.querySelector('#cliWarn-claude');
		if (hasPane !== !!d.cli_missing && !el._cliRedrawn) {
			el._cliRedrawn = true;
			renderModelsCloudTab(el);
			return;
		}
		el._cliRedrawn = false;
		if (d.cli_missing) {
			// Nothing to sign in to yet: the box above says how to install, so the card offers only
			// Check again. A login button here could only fail with the same message again.
			stat.className = 'prov-status';
			stat.textContent = t('models.st_no_cli', { ten: 'Claude Code' });
			act.innerHTML = `<div class="prov-action">
          <button class="gcard-btn ghost" id="cliRecheck">${esc(t('models.recheck'))}</button></div>`;
			el.querySelector('#cliRecheck').onclick = () => refreshClaudeCard(el, true);
			return;
		}
		const inOrd = !!(act.closest && act.closest('.ord-card'));
		const box = (kind) => {
			act.innerHTML = `<div class="prov-tok" id="cliTok">${claudeTokenBox(d, kind, inOrd)}</div>`;
			bindClaudeToken(el, d, kind);
		};
		// A machine still on an Anthropic API key here: its choice above says what runs.
		if (d.auth_mode === 'api_key') {
			stat.className = 'prov-status' + (d.connected ? ' on' : '');
			stat.textContent = d.connected
				? t('models.st_connected') + ' · ' + t('models.auth_key')
				: t('models.st_no_login');
			act.innerHTML = '';
			return;
		}
		if (d.auth_mode === 'token' && d.auth_token && d.auth_token.set) {
			stat.className = 'prov-status' + (d.auth_token.expired ? '' : ' on');
			// While the claude.ai sign-in runs (token as backup) the line names its e-mail and
			// plan, as the plain sign-in does. It used to show nothing, so a sign-in on another account than the token's
			// went unseen.
			stat.textContent = d.auth_token.expired
				? t('models.tok_expired')
				: t('models.st_connected') +
					acctLine('anthropic-cli', d.auth_runs_on === 'login' ? [d.email, d.plan] : []);
			box('saved');
			return;
		}
		// KHÔNG hỏi được KHÁC hẳn "chưa đăng nhập", và trước bản này hai thứ đó vẽ y như nhau: một
		// lần hết giờ (hay gặp lúc đổi Main Model, khi trang cùng lúc gọi mấy tiến trình con) là
		// thẻ bày ra nút Đăng nhập, người dùng tưởng mất tài khoản rồi đi nối lại - trong khi
		// chẳng có gì mất cả. Chưa biết thì nói là chưa biết.
		if (!d.connected && d.unknown) {
			stat.className = 'prov-status';
			stat.textContent = t('models.st_unknown');
			box('gate');
			act.insertAdjacentHTML(
				'beforeend',
				`<div class="prov-steps">
          ${esc(t('models.cli_unk1'))} <b>${esc(t('models.cli_unk2'))}</b>
          ${esc(t('models.cli_unk3'))}
        </div>`,
			);
			return;
		}
		if (d.connected) {
			// On the CLI's own sign-in with no token behind it: one button adds the token.
			stat.className = 'prov-status on';
			stat.textContent =
				t('models.st_connected') +
				acctLine('anthropic-cli', [d.email, d.plan]) +
				(d.stale ? ' · ' + t('models.st_stale') : '');
			box('switch');
			return;
		}
		// The status line stays short; a CLI error (it can run to several sentences) goes in the
		// message line under the buttons, where it has the full width of the card.
		stat.className = 'prov-status';
		stat.textContent = t('models.st_no_login');
		box('gate');
	}

	// Version, daily-update switch, Update button: an old `claude` lists no new models (claude_update.py).
	function veCapNhatClaude(node, data) {
		const pane = node.querySelector('#cliUpd');
		if (!pane) return;
		node._ccDraw = () => veCapNhatClaude(node, data);
		// No CLI here: nothing to version or update (the last update's record outlives an uninstall).
		pane.style.display = data.cli_missing ? 'none' : '';
		if (data.cli_missing) {
			pane.innerHTML = '';
			return;
		}
		// Docker: the explanation folds into (i) next to the product name.
		if (data.cap_nhat_docker) {
			pane.innerHTML = `<div>Claude Code${infoBtn()}</div>${infoBody(esc(t('models.cc_upd_docker')))}`;
			return;
		}
		const conn = data.cap_nhat || {};
		// NAOTA_CLAUDE_AUTO_UPDATE=0 on the server: the switch shows off and locked.
		const envDisabled = !!data.auto_update_env_off,
			autoOn = data.auto_update !== false && !envDisabled;
		const pieces = [];
		const version = ((node._cliUpd || {}).claude || {}).installed || conn.sau;
		if (version) pieces.push(t('models.cc_upd_ver', { v: version }));
		if (conn.ts)
			pieces.push(
				t('models.cc_upd_last', {
					luc: new Date(conn.ts * 1000).toLocaleString(LOC(), {
						dateStyle: 'short',
						timeStyle: 'short',
					}),
				}),
			);
		// The Claude Agent SDK package follows the same switch (server/sdk_update.py). The running server keeps the
		// version it started with, so a newer one on disk is announced as waiting for a restart.
		const kit = data.sdk || {};
		const sdkRun = kit.loaded || kit.installed;
		if (sdkRun) pieces.push(t('models.cc_sdk_ver', { v: sdkRun }));
		const sdkWait =
			kit.restart_needed && kit.installed
				? `<div>${esc(t('models.cc_sdk_restart', { v: kit.installed }))}</div>`
				: '';
		pane.innerHTML = `${pieces.length ? `<div>${esc(pieces.join(' · '))}</div>` : ''}${sdkWait}
      <div class="cc-auto-row" style="display:flex;align-items:center;gap:10px;margin-top:8px;font-size:16px">
        <label for="cliAutoUpd" style="flex:1;cursor:pointer">${esc(t('models.cc_auto_label'))}${infoBtn()}</label>
        <label class="toggle"><input type="checkbox" id="cliAutoUpd"${autoOn ? ' checked' : ''}${envDisabled ? ' disabled' : ''}><span></span></label>
      </div> ${infoBody(esc(t('models.cc_auto_info')))}
      ${envDisabled ? `<div>${esc(t('models.cc_auto_env_off'))}</div>` : ''}
      <div class="prov-action">
        <button class="gcard-btn ghost" id="cliUpdBtn">${esc(t('models.cc_upd_btn'))}</button>
      </div> <div id="cliUpdMsg" class="prov-msg"></div>`;
		if (globalThis.NaotaCliUpdates) NaotaCliUpdates.claude(node, pane, conn);
		const button = pane.querySelector('#cliUpdBtn'),
			message = pane.querySelector('#cliUpdMsg');
		const toggle = pane.querySelector('#cliAutoUpd');
		if (toggle)
			toggle.onchange = async () => {
				const wanted = !!toggle.checked;
				toggle.disabled = true;
				const resp = await saveSetting('model', { claude_auto_update: wanted });
				toggle.disabled = false;
				if (!resp || resp.ok === false) {
					toggle.checked = !wanted; // not saved: put the switch back so it shows the real state
					message.innerHTML = Icons.warn(t('models.cc_auto_save_fail'));
					return;
				}
				message.textContent = t(wanted ? 'models.cc_auto_on_done' : 'models.cc_auto_off_done');
			};
		button.onclick = async () => {
			button.disabled = true;
			message.textContent = t('models.cc_upd_running');
			let resp;
			try {
				resp = await (await fetch('/claude/update', { method: 'POST' })).json();
			} catch {
				button.disabled = false;
				message.textContent = t('common.net_err');
				return;
			}
			button.disabled = false;
			// The same press also looked for a newer Agent SDK: say so after the Claude Code result, whatever that was.
			const skill = resp.sdk || {};
			const sdkHint = skill.changed
				? ' ' + t('models.cc_sdk_done', { truoc: skill.from || '?', sau: skill.to || '' })
				: skill.ok === false && !skill.docker && skill.error
					? ' ' + t('models.cc_sdk_fail') + ' ' + skill.error
					: '';
			if (!resp.ok) {
				message.innerHTML = Icons.warn(
					t('models.cc_upd_fail') + ' ' + (resp.error || '') + sdkHint,
				);
				return;
			}
			if (!resp.doi) {
				message.textContent = t('models.cc_upd_same', { v: resp.sau || '' }) + sdkHint;
				return;
			}
			const fresh = (resp.model_moi || []).join(', ');
			message.innerHTML =
				CHECK_ICON +
				' ' +
				esc(
					t('models.cc_upd_done', { truoc: resp.truoc || '?', sau: resp.sau }) +
						(fresh ? ' ' + t('models.cc_upd_new', { ds: fresh }) : '') +
						sdkHint,
				);
		};
	}

	// ---- Long-lived Claude token: `claude setup-token` run by Naota, or a token pasted ----
	// `mode`: "gate" (not connected), "saved" (a token saved), "switch" (signed in, no token). `d`: /claude/status.
	// `inOrd`: the card sits in the usage order, whose own row already has Disconnect.
	function claudeTokenBox(data, kind, inOrder) {
		const tok = data.auth_token || {};
		const automatic = data.auth_token_auto !== false;
		// Full sign-in first, the token as its backup (server: claude_auth.login_then_token)
		const initial = data.auth_login_first === true;
		// Where `setup-token` cannot run from here (Windows), Connect Claude is the full sign-in and the token
		// is made in a terminal on this machine, then pasted.
		const hint = infoBody(`${esc(
			t(
				!automatic
					? kind === 'gate'
						? 'models.tok_info_manual'
						: 'models.tok_info_manual_on'
					: kind === 'switch'
						? initial
							? 'models.tok_backup_info'
							: 'models.tok_switch_info'
						: initial && kind === 'gate'
							? 'models.tok_first_info'
							: 'models.tok_info',
			),
		)}
      <div class="prov-cmd"><code>claude setup-token</code></div>
      <div>${esc(t('models.tok_info_plan'))}</div>`);
		const pasted = `<div class="prov-action prov-code" id="cliTokPaste" hidden>
        <input class="js-input" id="cliTokIn" ${SECRET_ATTRS} placeholder="${esc(t('models.tok_ph'))}"
          autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done">
        <button class="gcard-btn ghost" type="button" data-tok-save="1">${esc(t('models.tok_save'))}</button>
      </div>`;
		const disconnect = inOrder
			? ''
			: `<button class="gcard-btn ghost danger" type="button" id="cliLogout">${esc(t('models.disconnect'))}</button>`;
		const pasteButton = `<button class="gcard-btn ghost" type="button" data-tok-paste="1">${esc(t('models.tok_paste'))}</button>`;
		if (kind === 'saved') {
			// Anthropic ends each token after a year and only a new sign-in makes another, so the card shows the date (owner
			// 22/11/2026: "since it is the rule, keep showing the date"), turns amber in the last two weeks, and the bell
			// reminds a week before.
			const day = tok.expires_at
				? new Date(tok.expires_at * 1000).toLocaleDateString(LOC(), { dateStyle: 'medium' })
				: '';
			const warning = !!tok.expires_at && (tok.expired || (tok.days_left || 0) <= 14);
			const time = !tok.expires_at
				? ''
				: tok.expired
					? t('models.tok_expired')
					: t('models.tok_until', { ngay: day, n: Math.max(0, tok.days_left || 0) });
			// Only the full sign-in carries claude.ai connectors; with one it runs, the token is its backup.
			const connection = data.auth_connectors === true;
			const linkRow =
				data.auth_connectors === undefined
					? ''
					: `<div class="prov-tok-row${connection ? '' : ' warn'}">${ic(connection ? 'plug' : 'unplug')}
          <span>${esc(t(connection ? 'models.conn_on' : 'models.conn_off'))}</span></div>`;
			// Which claude.ai account the turns run on, and a way to change it: a new token only replaces the backup, the
			// sign-in keeps running (Pro sign-in in front of a Max token).
			const person = connection ? [data.email, data.plan].filter(Boolean).join(' · ') : '';
			const whoRow = person
				? `<div class="prov-tok-row">${ic('user')}<span>${esc(t('models.conn_who', { who: person }))}</span></div>`
				: '';
			return `<div class="prov-tok-row${warning ? ' warn' : ''}">${ic(warning ? 'triangle-alert' : 'key-round')}
          <span>${esc(t('models.tok_saved', { tail: tok.tail || '' }))}${time ? ' · ' + esc(time) : ''}</span>${infoBtn()}</div>
        ${linkRow}
        ${whoRow}
        ${hint}
        <div class="prov-action">
          ${connection || data.auth_connectors === undefined ? '' : `<button class="gcard-btn" type="button" data-conn-login="1">${esc(t('models.conn_btn'))}</button>`}
          ${connection ? `<button class="gcard-btn ghost" type="button" data-conn-switch="1">${esc(t('models.conn_switch'))}</button>` : ''}
          ${automatic ? `<button class="gcard-btn${warning ? '' : ' ghost'}" type="button" data-tok-get="1">${esc(t('models.tok_new'))}</button>` : ''}
          ${pasteButton}${disconnect}
        </div> ${pasted}
        <div id="cliTokMsg" class="prov-msg"></div>`;
		}
		if (kind === 'switch') {
			// first: signed in, no token behind it (Later on step 2): amber row, one button for the token.
			// Same row where the card cannot make the token itself (Windows): the card showed only "Paste token",
			// so a machine running on the sign-in alone, with no one-year date anywhere, looked like nothing was missing.
			const noBackup = initial || !automatic;
			return `${noBackup ? `<div class="prov-tok-row warn">${ic('triangle-alert')}<span>${esc(t('models.tok_backup_off'))}</span>${infoBtn()}</div>` : ''}
        <div class="prov-action">
          ${automatic ? `<button class="gcard-btn${initial ? '' : ' ghost'}" type="button" data-tok-get="1">${esc(t(initial ? 'models.tok_backup_btn' : 'models.tok_switch'))}</button>` : pasteButton}
          ${initial ? pasteButton : noBackup ? '' : infoBtn()}${disconnect}
        </div> ${hint}
        ${pasted}
        <div id="cliTokMsg" class="prov-msg"></div>`;
		}
		// A Claude Code too old to sign in (claude_update.MIN_SIGNIN): Connect Claude updates it first, the row says so.
		const oldRow = data.cli_outdated
			? `<div class="prov-tok-row warn">${ic('triangle-alert')}
        <span>${esc(t('models.cc_old', { v: data.cli_version || '?' }))}</span></div>`
			: '';
		return `${oldRow}<div class="prov-action">
        ${acctNameField('anthropic-cli')}<button class="gcard-btn" type="button" data-tok-get="1">${esc(t('models.tok_connect'))}</button>
        ${pasteButton}
        <button class="gcard-btn ghost" type="button" id="cliRecheck">${esc(t('models.recheck'))}</button>${infoBtn()}
      </div> ${hint}
      ${pasted}
      <div id="cliTokMsg" class="prov-msg">${data.error ? Icons.warn(data.error) : ''}</div>`;
	}

	function bindClaudeToken(el, data, kind) {
		const box = el.querySelector('#cliTok');
		if (!box) return;
		const msg = () => box.querySelector('#cliTokMsg');
		const done = () => {
			renderModelsCloudTab(el);
		};
		const pasteButton = box.querySelector('[data-tok-paste]');
		if (pasteButton)
			pasteButton.onclick = () => {
				const line = box.querySelector('#cliTokPaste');
				if (!line) return;
				line.hidden = false;
				const field = line.querySelector('#cliTokIn');
				if (field) field.focus();
			};
		const input = box.querySelector('#cliTokIn');
		const saveButton = box.querySelector('[data-tok-save]');
		if (input && saveButton)
			input.addEventListener('keydown', (ev) => {
				if (ev.key === 'Enter') {
					ev.preventDefault();
					saveButton.click();
				}
			});
		if (saveButton)
			saveButton.onclick = async () => {
				const v = ((input && input.value) || '').replace(/\s+/g, '');
				if (!v) {
					if (input) input.focus();
					return;
				}
				saveButton.disabled = true;
				const form = new FormData();
				form.append('token', v);
				let resp;
				try {
					resp = await (await fetch('/claude/token', { method: 'POST', body: form })).json();
				} catch {
					saveButton.disabled = false;
					const found = msg();
					if (found) found.textContent = t('common.net_err');
					return;
				}
				saveButton.disabled = false;
				if (resp && resp.ok) {
					done();
					return;
				}
				const match = msg();
				if (match) match.innerHTML = Icons.warn((resp && resp.error) || t('models.tok_bad'));
			};
		const disconnectBtn = box.querySelector('#cliLogout');
		if (disconnectBtn)
			disconnectBtn.onclick = async () => {
				// Disconnecting drops the token (and the CLI's own sign-in); only connecting again brings it back.
				if (!confirm(t('models.cc_logout_confirm'))) return;
				disconnectBtn.disabled = true;
				disconnectBtn.textContent = t('models.disconnecting');
				try {
					await fetch('/claude/logout', { method: 'POST' });
				} catch {}
				done();
			};
		const regex = box.querySelector('#cliRecheck');
		if (regex) regex.onclick = () => refreshClaudeCard(el, true);
		const getButton = box.querySelector('[data-tok-get]');
		if (getButton)
			getButton.onclick = async () => {
				const label = takeAcctName(el, 'anthropic-cli');
				if (label === null) return;
				try {
					await savePlanName('anthropic-cli', label);
				} catch {}
				// Linux: full sign-in, then the token. A Mac: the token. No pseudo-terminal (Windows): the full sign-in alone,
				// the one way in that runs there (`setup-token` needs a terminal).
				const automatic = data.auth_token_auto !== false;
				const process =
					kind === 'gate' && data.auth_login_first === true
						? 'first'
						: automatic
							? 'token'
							: 'signin';
				startClaudeToken(el, box, process, data.cli_outdated ? data.cli_version || '?' : '');
			};
		const linkButton = box.querySelector('[data-conn-login]');
		if (linkButton) linkButton.onclick = () => startClaudeToken(el, box, 'login');
		const swButton = box.querySelector('[data-conn-switch]');
		if (swButton) swButton.onclick = () => startClaudeToken(el, box, 'relogin');
	}

	// `flow`: "token" runs `claude setup-token` (one-year token); "login" `claude auth login` (claude.ai connectors).
	const CLAUDE_FLOWS = {
		token: {
			start: '/claude/token/start',
			poll: '/claude/token/poll',
			code: '/claude/token/code',
			s1: 'models.tok_s1',
			done: (data) => !!(data && data.token),
		},
		login: {
			start: '/claude/login-start',
			poll: '/claude/login-poll',
			code: '/claude/login-code',
			s1: 'models.conn_s1',
			done: (data) => !!(data && data.connected),
		},
	};
	// Connect Claude = full sign-in, then the token (claude.ai already signed in: one Authorize)
	CLAUDE_FLOWS.first = {
		...CLAUDE_FLOWS.login,
		s1: 'models.conn_s1_first',
		step: 'models.tok_step1',
		next: 'backup',
	};
	CLAUDE_FLOWS.backup = {
		...CLAUDE_FLOWS.token,
		s1: 'models.tok_s1_backup',
		step: 'models.tok_step2',
		later: true,
	};
	// No pseudo-terminal (Windows): Connect Claude is the full sign-in alone
	CLAUDE_FLOWS.signin = { ...CLAUDE_FLOWS.login, s1: 'models.conn_s1_first' };
	// A new claude.ai sign-in on another account replaces the one the turns run on
	CLAUDE_FLOWS.relogin = { ...CLAUDE_FLOWS.login, s1: 'models.conn_s1_switch' };

	// `oldVer`: the installed Claude Code is too old to sign in; the server updates it before the link (1-2 minutes).
	async function startClaudeToken(el, box, process, prevVer) {
		const F = CLAUDE_FLOWS[process] || CLAUDE_FLOWS.token;
		const firstMatch = box.querySelector('#cliTokMsg') || box.querySelector('#cliTokMsg2');
		if (firstMatch)
			firstMatch.textContent = prevVer
				? t('models.cc_upd_first', { v: prevVer })
				: t('models.getting_link');
		// Step 1 of Connect Claude (the full sign-in) did not go through: the token alone still runs Claude Code, without
		// the claude.ai connectors, so it is one button away instead of a dead end.
		let abortRun = null; // the running sign-in's poll, stopped when the owner moves to the token
		const skipTo = (match) => {
			if (!match || process !== 'first') return;
			match.insertAdjacentHTML(
				'beforeend',
				`<div class="prov-action"><button class="gcard-btn ghost" type="button" data-tok-skip="1">${esc(t('models.tok_skip'))}</button></div>`,
			);
			const btn = match.querySelector('[data-tok-skip]');
			if (btn)
				btn.onclick = () => {
					if (abortRun) abortRun();
					startClaudeToken(el, box, 'token');
				};
		};
		// An old Claude Code is updated in the background before the sign-in (`updating`): ask again every few seconds, so
		// no request waits minutes (a tunnel cuts it at about 100 s).
		let resp;
		const updText = Date.now();
		for (;;) {
			try {
				resp = await (await fetch(F.start, { method: 'POST' })).json();
			} catch {
				if (firstMatch) firstMatch.textContent = t('common.net_err');
				return;
			}
			if (!(resp && resp.updating) || !el.isConnected || Date.now() - updText > 8 * 60 * 1000)
				break;
			if (firstMatch)
				firstMatch.textContent = t('models.cc_upd_first', { v: resp.version || prevVer || '?' });
			await new Promise((result) => setTimeout(result, 4000));
		}
		if (!resp || !resp.ok) {
			const fault = (resp && resp.error) || t('models.cant_start');
			if (firstMatch && F.later) {
				// Step 2 (the backup token) after a full sign-in that DID go through: say step 1 is done, offer a retry and
				// Later, which draws the card connected. It used to show only the error under step 1's own form, with the card
				// still reading "Not signed in", and the owner took the whole sign-in for failed.
				firstMatch.innerHTML =
					Icons.warn(t('models.tok_backup_fail', { err: fault })) +
					`<div class="prov-action"><button class="gcard-btn" type="button" data-tok-retry="1">${esc(t('models.tok_again'))}</button>` +
					`<button class="gcard-btn ghost" type="button" data-tok-done="1">${esc(t('models.tok_later'))}</button></div>`;
				const retry = firstMatch.querySelector('[data-tok-retry]'),
					finished = firstMatch.querySelector('[data-tok-done]');
				if (retry) retry.onclick = () => startClaudeToken(el, box, process);
				if (finished) finished.onclick = () => renderModelsCloudTab(el);
				return;
			}
			if (firstMatch) {
				firstMatch.innerHTML = Icons.warn(fault);
				skipTo(firstMatch);
			}
			return;
		}
		box.innerHTML = `
      <div class="prov-note" style="line-height:1.7">
        ${resp.cli_updated ? `<div class="prov-tok-row">${ic('circle-check')}<span>${esc(t('models.cc_upd_signin', { truoc: resp.cli_updated.from || '?', sau: resp.cli_updated.to || '' }))}</span></div>` : ''}
        ${F.step ? `<b>${esc(t(F.step))}</b><br>` : ''}
        <b>1)</b> ${esc(t(F.s1))}<br>
        <a href="${esc(safeHref(resp.url))}" target="_blank" rel="noopener" style="color:var(--link-ink);word-break:break-all">${esc(resp.url || t('models.no_link'))}</a><br>
        <b>2)</b> ${esc(t('models.cli_s2'))}
        <div class="gcard-meta">${esc(t('models.cli_s2_nocode'))}</div>
        <div class="prov-action prov-code">
          <input class="js-input" id="cliTokCode" placeholder="${esc(t('models.code_ph'))}"
            autocomplete="one-time-code" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done">
          <button class="gcard-btn" type="button" id="cliTokCodeBtn">${esc(t('models.code_send'))}</button>
          ${F.later ? `<button class="gcard-btn ghost" type="button" id="cliTokLater">${esc(t('models.tok_later'))}</button>` : ''}
        </div> <span id="cliTokMsg2" class="gcard-meta"></span>
      </div>`;
		const m2 = box.querySelector('#cliTokMsg2');
		const colIdx = box.querySelector('#cliTokCode'),
			callback = box.querySelector('#cliTokCodeBtn');
		let stopped = false,
			busy = false,
			timer = 0;
		const t0 = Date.now();
		const finish = () => {
			if (F.next) startClaudeToken(el, box, F.next);
			else renderModelsCloudTab(el);
		};
		// On a machine with a browser the command finishes by itself after the sign-in (the page shows no code),
		// so the card asks the command itself, and asks again the moment the owner comes back here.
		const stop = () => {
			stopped = true;
			clearTimeout(timer);
			window.removeEventListener('focus', now);
			document.removeEventListener('visibilitychange', now);
		};
		abortRun = stop;
		const poll = async () => {
			if (stopped || busy) return;
			clearTimeout(timer);
			if (!el.isConnected || Date.now() - t0 > 15 * 60 * 1000) {
				stop();
				return;
			}
			busy = true;
			let data = null;
			try {
				data = await (await fetch(F.poll)).json();
			} catch {}
			busy = false;
			if (stopped) return;
			if (F.done(data)) {
				stop();
				finish();
				return;
			}
			if (data && data.ended) {
				stop();
				if (m2) {
					m2.innerHTML = Icons.warn(data.error || t('models.login_incomplete'));
					skipTo(m2);
				}
				return;
			}
			timer = setTimeout(poll, 2500);
		};
		const now = () => {
			if (!document.hidden) poll();
		};
		window.addEventListener('focus', now);
		document.addEventListener('visibilitychange', now);
		timer = setTimeout(poll, 2500);
		const anchor = box.querySelector('a[href]');
		if (anchor && colIdx)
			anchor.addEventListener('click', () => setTimeout(() => colIdx.focus(), 300));
		const afterwards = box.querySelector('#cliTokLater');
		if (afterwards)
			afterwards.onclick = () => {
				stop();
				renderModelsCloudTab(el);
			};
		if (colIdx && callback)
			colIdx.addEventListener('keydown', (ev) => {
				if (ev.key === 'Enter') {
					ev.preventDefault();
					callback.click();
				}
			});
		if (callback)
			callback.onclick = async () => {
				const codeText = ((colIdx && colIdx.value) || '').replace(/\s+/g, '');
				if (!codeText) {
					if (m2) m2.textContent = t('models.code_empty');
					if (colIdx) colIdx.focus();
					return;
				}
				if (colIdx) colIdx.value = codeText;
				if (m2) m2.textContent = t('models.confirming');
				callback.disabled = true;
				const form = new FormData();
				form.append('code', codeText);
				let resp2;
				try {
					resp2 = await (await fetch(F.code, { method: 'POST', body: form })).json();
				} catch {
					callback.disabled = false;
					if (m2) m2.textContent = t('common.net_err');
					return;
				}
				callback.disabled = false;
				if (resp2 && resp2.ok) {
					stop();
					finish();
					return;
				}
				// After a refused code Claude wants a fresh sign-in, so the way on is a new link, right under the reason.
				if (m2) {
					m2.innerHTML =
						Icons.warn((resp2 && resp2.error) || t('models.code_wrong')) +
						`<div class="prov-action"><button class="gcard-btn ghost" type="button" data-tok-again="1">${esc(t('models.tok_again'))}</button></div>`;
					const retry = m2.querySelector('[data-tok-again]');
					if (retry)
						retry.onclick = () => {
							stop();
							startClaudeToken(el, box, process);
						};
					skipTo(m2);
				}
			};
	}

	// ---- ChatGPT OAuth device-code: lấy mã → mở link → poll tới khi kết nối ----
	async function startOauthLogin(el) {
		const msg = el.querySelector('#oauthMsg');
		if (msg) msg.textContent = t('models.initing');
		let data;
		try {
			data = await (await fetch('/oauth/openai/start', { method: 'POST' })).json();
		} catch {
			if (msg) msg.textContent = t('models.server_err');
			return;
		}
		if (data.error) {
			if (msg) msg.textContent = t('models.err') + ' ' + data.error;
			return;
		}
		try {
			window.open(data.verification_uri, '_blank');
		} catch {}
		if (msg)
			msg.innerHTML = `${esc(t('models.oauth_open'))} <a href="${esc(safeHref(data.verification_uri))}" target="_blank">${esc(data.verification_uri)}</a> ${esc(t('models.oauth_enter'))} <b style="font-size:1.15em;letter-spacing:1px">${esc(data.user_code)}</b> <span style="opacity:.6">${esc(t('models.oauth_wait'))}</span>`;
		const iv = Math.max(2, data.interval || 5) * 1000;
		const t0 = Date.now();
		const poll = async () => {
			if (Date.now() - t0 > 16 * 60 * 1000) {
				if (msg) msg.textContent = t('models.expired');
				return;
			}
			let entry;
			try {
				entry = await (await fetch('/oauth/openai/poll', { method: 'POST' })).json();
			} catch {
				setTimeout(poll, iv);
				return;
			}
			if (entry.status === 'connected') {
				if (msg) msg.innerHTML = CHECK_ICON + ' ' + esc(t('models.oauth_done'));
				_daHoiModel.delete('openai-oauth'); // vừa đăng nhập xong: cho phép hỏi lại danh sách
				renderModelsCloudTab(el);
				return;
			}
			if (entry.status === 'error') {
				if (msg) msg.textContent = t('models.err') + ' ' + (entry.error || '');
				return;
			}
			setTimeout(poll, iv);
		};
		setTimeout(poll, iv);
	}

	// ---- ChatGPT OAuth qua trình duyệt: mở link → user dán lại URL callback → đổi token ----
	async function startOauthBrowser(node) {
		const message = node.querySelector('#oauthMsg');
		if (message) message.textContent = t('models.initing');
		let data;
		try {
			data = await (await fetch('/oauth/openai/browser/start', { method: 'POST' })).json();
		} catch {
			if (message) message.textContent = t('models.server_err');
			return;
		}
		if (data.error) {
			if (message) message.textContent = t('models.err') + ' ' + data.error;
			return;
		}
		if (!data.authorize_url) {
			if (message) message.textContent = t('models.no_feature');
			return;
		}
		try {
			window.open(data.authorize_url, '_blank');
		} catch {}
		if (message)
			message.innerHTML =
				`${esc(t('models.br_1'))} <a href="${esc(safeHref(data.authorize_url))}" target="_blank">${esc(t('models.br_link'))}</a>. ` +
				`${esc(t('models.br_2'))}` +
				`<div style="display:flex;gap:6px;margin-top:6px">` +
				`<input id="oauthCb" class="js-input" placeholder="${esc(t('models.cb_ph'))}" style="flex:1;min-width:180px">` +
				`<button class="gcard-btn" id="oauthCbBtn">${esc(t('models.confirm'))}</button></div>` +
				`<div id="oauthCbMsg" class="gcard-meta" style="margin-top:4px;opacity:.75"></div>`;
		const button = node.querySelector('#oauthCbBtn');
		if (button)
			button.onclick = async () => {
				const handler = (node.querySelector('#oauthCb').value || '').trim();
				const match2 = node.querySelector('#oauthCbMsg');
				if (!handler) {
					if (match2) match2.textContent = t('models.cb_first');
					return;
				}
				button.disabled = true;
				if (match2) match2.textContent = t('models.confirming');
				let entry;
				try {
					entry = await (
						await fetch('/oauth/openai/browser/finish', {
							method: 'POST',
							headers: { 'Content-Type': 'application/json' },
							body: JSON.stringify({ callback: handler }),
						})
					).json();
				} catch {
					if (match2) match2.textContent = t('common.net_err');
					button.disabled = false;
					return;
				}
				if (entry.status === 'connected') {
					if (message) message.innerHTML = CHECK_ICON + ' ' + esc(t('models.oauth_done'));
					_daHoiModel.delete('openai-oauth');
					renderModelsCloudTab(node);
					return;
				}
				if (match2) match2.innerHTML = Icons.warn(entry.error || t('models.not_yet'));
				button.disabled = false;
			};
	}

	// ---- Picker model (kiểu Hermes SET MAIN MODEL) ----
	function openModelPicker(providers, main, onDone, opts) {
		// opts (tuỳ chọn) để dùng lại hộp này cho MODEL VIỆC NỀN, không chỉ model chính:
		//   {title, note, save(provider, model)}. Thiếu opts = hành vi cũ (đổi model chính).
		opts = opts || {};
		const SAVE =
			opts.save ||
			((vendor, module) => saveSetting('model', { main: { provider: vendor, model: module } }));
		let filterQ = ''; // giữ chữ đang lọc qua mỗi lần vẽ lại (bấm provider là draw() dựng lại DOM)
		let modal = document.getElementById('modelPicker');
		if (!modal) {
			modal = document.createElement('div');
			modal.id = 'modelPicker';
			modal.className = 'mp-overlay';
			document.body.appendChild(modal);
		}
		let selProv = main.provider || (providers[0] && providers[0].id);
		// "đang chọn" phải so với main truyền vào, KHÔNG dùng p.is_main: is_main do server tính cho
		// MODEL CHÍNH, nên ở chế độ model việc nền nó sẽ đánh dấu nhầm nhà cung cấp của model chính.
		let selModel = selProv === main.provider ? main.model || null : null;
		const liveCache = {}; // pid -> {models:[], live:bool} - model load động từ API provider
		let loadingProv = null;

		const modelsFor = (provId) =>
			(liveCache[provId] && liveCache[provId].models) ||
			(providers.find((val) => val.id === provId) || {}).models ||
			[];
		const tagFor = (provId) => {
			if (loadingProv === provId && !liveCache[provId]) return ' · ' + t('models.mp_loading_tag');
			if (!liveCache[provId]) return '';
			return liveCache[provId].live ? ' · live' : ' · catalog';
		};

		async function ensureModels(provId) {
			if (liveCache[provId]) {
				draw();
				return;
			}
			loadingProv = provId;
			draw();
			let resp = null;
			try {
				const forced = provId === 'openai-oauth' ? '&refresh=1' : '';
				resp = await (
					await fetch('/provider/models?provider=' + encodeURIComponent(provId) + forced)
				).json();
			} catch {}
			const stat = (providers.find((val) => val.id === provId) || {}).models || [];
			liveCache[provId] =
				resp && resp.models && resp.models.length
					? { models: resp.models, live: !!resp.live }
					: // Rỗng thì GIỮ LẠI lý do server nói. Trước đây nuốt mất nên hộp chọn chỉ còn một câu
						// chung chung "chưa kết nối hoặc không có model", đọc xong vẫn không biết phải làm gì.
						{ models: stat, live: false, error: (resp && resp.error) || '' };
			if (loadingProv === provId) loadingProv = null;
			if (provId === selProv) {
				// model đang chọn không còn trong list mới → reset
				const millis = liveCache[provId].models;
				if (!selModel || millis.indexOf(selModel) < 0)
					selModel =
						provId === main.provider && millis.indexOf(main.model) >= 0
							? main.model
							: millis[0] || null;
			}
			draw();
		}

		const draw = () => {
			const modelList = modelsFor(selProv);
			modal.innerHTML = `
        <div class="mp-box">
          <div class="mp-head">
            <div><div class="mp-title">${esc(opts.title || 'SET MAIN MODEL')}</div><div class="mp-sub">${esc(t('models.mp_current'))} ${esc(main.model || defName(main.provider))} · ${esc(main.provider || '')}</div></div>
            <button class="mp-x" data-act="close">${X_ICON}</button>
          </div> <input class="mp-filter" placeholder="${esc(t('models.mp_filter'))}" value="${esc(filterQ)}">
          <div class="mp-body">
            <div class="mp-provs">${providers
							.map(
								(entry) => `
              <button class="mp-prov ${entry.id === selProv ? 'active' : ''}" data-prov="${entry.id}">
                <div class="mp-prov-l">${esc(entry.label)}</div>
                <div class="mp-prov-c">${esc(entry.id)}${entry.id === main.provider ? ' · ' + esc(t('models.mp_using')) : ''}${esc(tagFor(entry.id))}${entry.configured ? '' : ' · ' + WARN_ICON + ' ' + esc(t('models.mp_need_conn'))}</div>
              </button>`,
							)
							.join('')}</div>
            <div class="mp-models">${
							modelList.length
								? modelList
										.map(
											(module) => `
              <button class="mp-model ${module === selModel ? 'sel' : ''}" data-mod="${esc(module)}">${esc(module)}${selProv === main.provider && module === main.model ? ` <span class="mp-cur">${esc(t('models.mp_using'))}</span>` : ''}</button>`,
										)
										.join('')
								: loadingProv === selProv
									? '<div class="mp-empty">' + esc(t('models.mp_loading')) + '</div>'
									: '<div class="mp-empty">' +
										esc((liveCache[selProv] && liveCache[selProv].error) || t('models.mp_empty')) +
										'</div>'
						}</div>
          </div> <div class="mp-foot">
            <span class="mp-note">${esc(opts.note || t('models.mp_note'))}</span>
            <div><button class="mp-btn" data-act="close">${esc(t('common.cancel'))}</button><button class="mp-btn primary" data-act="switch" ${selModel ? '' : 'disabled'}>${esc(opts.title ? t('models.mp_pick') : 'Switch')}</button></div>
          </div> </div>`;
			modal.querySelectorAll('.mp-prov').forEach(
				(btn) =>
					(btn.onclick = () => {
						selProv = btn.dataset.prov;
						const millis = modelsFor(selProv);
						selModel =
							selProv === main.provider && millis.indexOf(main.model) >= 0
								? main.model
								: liveCache[selProv]
									? millis[0] || null
									: null;
						ensureModels(selProv);
					}),
			);
			modal.querySelectorAll('.mp-model').forEach(
				(btn) =>
					(btn.onclick = () => {
						selModel = btn.dataset.mod;
						draw();
					}),
			);
			modal
				.querySelectorAll('[data-act="close"]')
				.forEach((btn) => (btn.onclick = () => modal.classList.remove('open')));
			const applyFilter = () => {
				const query = filterQ.toLowerCase();
				modal.querySelectorAll('.mp-prov,.mp-model').forEach((val) => {
					val.style.display = !query || val.textContent.toLowerCase().includes(query) ? '' : 'none';
				});
			};
			modal.querySelector('.mp-filter').oninput = (ev) => {
				filterQ = ev.target.value || '';
				applyFilter();
			};
			applyFilter(); // đổi provider xong vẫn giữ nguyên chữ đang lọc, khỏi gõ lại
			const toggle = modal.querySelector('[data-act="switch"]');
			if (toggle)
				toggle.onclick = async () => {
					if (!selModel) return;
					toggle.disabled = true;
					toggle.textContent = t('settings.saving');
					await SAVE(selProv, selModel);
					modal.classList.remove('open');
					if (onDone) onDone();
				};
		};
		ensureModels(selProv);
		modal.classList.add('open');
	}

	// ---- Trang MCP - quản lý server công cụ ngoài cho engine Claude Code ----
	async function postJson(href, record, limitMs) {
		const control = limitMs ? new AbortController() : null;
		const tick = control ? setTimeout(() => control.abort(), limitMs) : null;
		try {
			const resp = await fetch(href, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(record || {}),
				signal: control ? control.signal : undefined,
			});
			return await resp.json();
		} catch (err) {
			return {
				ok: false,
				error:
					control && err && err.name === 'AbortError'
						? t('common.timeout', { s: Math.round(limitMs / 1000) })
						: String(err),
			};
		} finally {
			if (tick) clearTimeout(tick);
		}
	}
	// ==== Trang Kết nối: kho connector + đa tài khoản (qua MCP hub) ====
	const PERM_META = {
		readonly: { key: 'cs.cn_perm_readonly', color: 'var(--link-ink)' },
		safe: { key: 'cs.cn_perm_safe', color: 'var(--warn-ink)' },
		full: { key: 'cs.cn_perm_full', color: 'var(--red)' },
	};
	// Nhãn cách đăng nhập bằng tiếng người - dân thường không cần biết OAuth là gì
	// "none" = connector KHÔNG cần thông tin đăng nhập nào (vd Shopify: endpoint công khai,
	// chỉ cần biết địa chỉ cửa hàng). Nhãn phải nói đúng chuyện đó, đừng để user đi tìm key.
	const AUTH_BADGE = {
		apikey: 'cs.cn_auth_apikey',
		qr: 'cs.cn_auth_qr',
		oauth: 'cs.cn_auth_oauth',
		none: 'cs.cn_auth_none',
	};
	let _connPoll = null;
	let _qrCancel = null;

	function closeConnModal() {
		const match = document.getElementById('connectModal');
		if (match) {
			match.classList.remove('open');
			match.onclick = null;
		}
		if (_connPoll) {
			clearInterval(_connPoll);
			_connPoll = null;
		}
		if (_qrCancel) {
			const halt = _qrCancel;
			_qrCancel = null;
			try {
				halt();
			} catch {}
		}
	}
	function connModal(markup, maxw, pickerModal) {
		let match = document.getElementById('connectModal');
		if (!match) {
			match = document.createElement('div');
			match.id = 'connectModal';
			document.body.appendChild(match);
		}
		match.className = 'mp-overlay open' + (pickerModal ? ' pkm-lop' : '');
		match.innerHTML =
			'<div class="mp-box' +
			(pickerModal ? ' pkm' : '') +
			(pickerModal ? '"' : '" style="max-width:min(' + (maxw || 520) + 'px, 94vw)"') +
			'>' +
			(pickerModal ? '<div class="pkm-nam"></div>' : '') +
			markup +
			'</div>';
		match.querySelectorAll('[data-act="close"]').forEach((btn) => (btn.onclick = closeConnModal));
		match.onclick = pickerModal
			? (ev) => {
					if (ev.target === match) closeConnModal();
				}
			: null;
		return match;
	}
	function mHead(heading) {
		return (
			'<div class="mp-head"><div class="mp-title">' +
			heading +
			'</div><button class="mp-x" data-act="close">' +
			X_ICON +
			'</button></div>'
		);
	}
	// #2289: the provider returns to http://127.0.0.1 only (`r.paste`); the box for that page's address loads on demand.
	function openOauthPaste(node, resp) {
		if (!resp || !resp.paste) return false;
		window.NaotaNapCham.goi('oauthpaste', () =>
			window.NaotaOauthPaste.open(() => {
				if (node) renderConnect(node);
			}),
		);
		return true;
	}
	window.NaotaConnModal = { open: connModal, head: mHead, close: closeConnModal };
	function permChip(entry) {
		const match = PERM_META[entry] || PERM_META.full;
		return (
			'<span class="perm-chip" style="color:' +
			match.color +
			';border-color:' +
			match.color +
			'55">' +
			esc(window.t(match.key)) +
			'</span>'
		);
	}
	function iconInner(cn) {
		const source = (cn && cn.icon) || 'plug';
		if (/^(https?:|\/)/.test(source)) {
			return '<img class="ico-img" src="' + esc(source) + '" alt="" loading="lazy">';
		}
		return Icons.has(source) ? ic(source) : esc(source);
	}
	function linkChip(col) {
		return (
			'<button class="conn-chip' +
			(col.enabled ? '' : ' off') +
			'" data-conn="' +
			col.id +
			'">' +
			'<span class="cdot' +
			(col.enabled ? ' on' : '') +
			'">●</span> ' +
			esc(col.label || col.name || '?') +
			(col.is_default ? ' <span class="cstar">' + ic('star', { cls: 'ic-fill' }) + '</span>' : '') +
			' ' +
			permChip(col.perm) +
			'</button>'
		);
	}

	// ── Connection health: chip dots from /connect/health + Reconnect button. `checked_at` is Unix seconds. ──
	function _lucNao(stamp) {
		const str = Math.max(0, Math.floor(Date.now() / 1000 - Number(stamp || 0)));
		if (str < 60) return window.t('noti.ago_now');
		if (str < 3600) return window.t('noti.ago_min', { count: Math.floor(str / 60) });
		if (str < 86400) return window.t('noti.ago_hour', { count: Math.floor(str / 3600) });
		return window.t('noti.ago_day', { count: Math.floor(str / 86400) });
	}

	let _healthTimer = null;
	async function refreshConnHealth(node, links, lookup) {
		if (!document.body.contains(node)) {
			clearInterval(_healthTimer);
			_healthTimer = null;
			return;
		}
		let hh = {};
		try {
			hh = (await (await fetch('/connect/health')).json()).health || {};
		} catch {
			return;
		}
		node.querySelectorAll('.conn-chip[data-conn]').forEach((pill) => {
			const bullet = pill.querySelector('.cdot');
			if (!bullet) return;
			if (pill.classList.contains('off')) {
				pill.title = window.t('cs.cn_h_off');
				return;
			}
			const record = hh[pill.dataset.conn];
			bullet.classList.remove('hok', 'herr', 'hunk');
			if (!record) {
				bullet.classList.add('hunk');
				pill.title = window.t('cs.cn_h_unchecked');
				return;
			}
			let time = record.checked_at
				? ' · ' + window.t('cs.cn_h_checked') + ' ' + _lucNao(record.checked_at)
				: '';
			if (record.expiry_note) time += ' · ' + record.expiry_note; // a sign-in Naota cannot renew (oauth_expiry.py)
			if (record.ok) {
				bullet.classList.add('hok');
				pill.title = window.t('cs.cn_h_ok', { so: record.tools || 0 }) + time;
			} else if (record.kind === 'starting') {
				// Still in its first start (often an npx download): not an error yet, so amber, not red.
				bullet.classList.add('hunk');
				pill.title = (record.message || window.t('cs.cn_h_unchecked')) + time;
			} else {
				bullet.classList.add('herr');
				pill.title = (record.message || window.t('app.err_cap')) + time;
			}
		});
		// Connection chết vì HẾT PHIÊN ĐĂNG NHẬP → nút sửa ngay trên card, khỏi mò vào menu
		node.querySelectorAll('.conn-fix').forEach((btn) => btn.remove());
		(links || []).forEach((col) => {
			const record = hh[col.id];
			// A link connection the owner added and that answers 401 gets Sign in, also while it is off: chat leaves it off
			// until the first sign-in (naota_add_mcp), and an expired chat link must not strand it there.
			const mine =
				(col.connector_id || 'custom') === 'custom' &&
				!!col.url &&
				record &&
				!record.ok &&
				record.kind === 'auth';
			if (
				!record ||
				!(col.enabled || mine) ||
				!((!record.ok && record.kind === 'auth') || record.expires_soon)
			)
				return;
			const pill = node.querySelector('.conn-chip[data-conn="' + col.id + '"]');
			if (!pill) return;
			const repair = document.createElement('button');
			repair.className = 'conn-chip conn-fix';
			repair.innerHTML = mine
				? ic('log-in') + ' ' + esc(window.t('cs.cn_sign_in')) + ' ' + esc(col.label || '')
				: ic('repeat') + ' ' + esc(window.t('cs.cn_reconnect')) + ' ' + esc(col.label || '');
			repair.onclick = () =>
				mine ? signInOwn(node, col) : reconnectAccount(node, col, lookup[col.connector_id]);
			pill.after(repair);
		});
	}

	// Sign in on a link connection the owner added (card button): browser sign-in when the server offers MCP OAuth, its
	// edit form (where an API key goes) when it does not. The tab opens inside the click, before any await.
	async function signInOwn(node, col) {
		const ww = window.open('', '_blank');
		let resp = null;
		try {
			if (col.auth !== 'oauth') {
				const user = await postJson('/mcp/update', { id: col.id, auth: 'oauth' });
				if (!user || user.ok === false)
					throw new Error((user && user.error) || window.t('cs.cn_error_low'));
			}
			resp = await postJson('/connect/oauth/start', { id: col.id, enable: true });
		} catch {
			resp = null;
		}
		if (resp && resp.ok && resp.url) {
			if (ww) ww.location = resp.url;
			else window.open(resp.url, '_blank');
			if (!openOauthPaste(node, resp))
				window.addEventListener('focus', () => renderConnect(node), { once: true });
			return;
		}
		if (ww) ww.close();
		openMcpForm(node, Object.assign({}, col, { auth: (resp && resp.auth) || 'header' }));
	}

	// Kết nối lại GIỮ NGUYÊN connection (id, label, quyền, deny) - không xoá tạo lại.
	// `ctx` comes only from the account menu ("sign in again / change key"): there an OAuth account whose form takes a
	// client ID and secret (every Google OAuth service) opens a form to change or borrow the key first. The red
	// "Reconnect" chip passes no ctx and keeps its one-tap sign-in.
	function reconnectAccount(node, col, cn, context) {
		// Kết nối TỰ THÊM không có ô key khai trong catalog để "thay key", nên kết nối lại chính là
		// mở lại form của nó ở chế độ Sửa (đổi URL, header, lệnh, env).
		if ((col.connector_id || 'custom') === 'custom' && col.auth !== 'oauth') {
			closeConnModal();
			return openMcpForm(node, col);
		}
		// Zalo: no key to change; a new QR scan renews this connection in place (zalo_login).
		if (cn && cn.auth_type === 'qr' && !cn.qr_login) {
			closeConnModal();
			return openQrFlow(node, cn, false, col);
		}
		if (context && cn && cn.auth_type === 'oauth' && hasClientFields(cn))
			return openOauthReKey(node, col, cn, context);
		if ((col.auth || '') === 'oauth' || (cn && cn.auth_type === 'oauth')) {
			postJson('/connect/oauth/start', { id: col.id }).then((resp) => {
				if (!resp || resp.ok === false) {
					alert(
						window.t('cs.cn_signin_fail') +
							' ' +
							((resp && resp.error) || window.t('cs.cn_error_low')),
					);
					return;
				}
				window.open(resp.url, '_blank');
				if (openOauthPaste(node, resp)) return;
				// Đăng nhập xong quay lại tab này: vẽ lại để đèn và nút "Kết nối lại" cập nhật ngay.
				window.addEventListener('focus', () => renderConnect(node), { once: true });
			});
			return;
		}
		openReKey(node, col, cn, context);
	}
	// Donors for a form that changes THIS account's key: every other account of the family.
	function otherAccounts(context, col) {
		return context
			? { conns: (context.conns || []).filter((val) => val.id !== col.id), byId: context.byId }
			: null;
	}
	function openReKey(node, col, cn, context) {
		const fieldList = (cn && cn.fields) || [];
		const lines = fieldList
			.map(
				(file) =>
					'<label class="mcp-lb">' +
					esc(file.label || file.key) +
					'<input class="js-input" data-rk="' +
					esc(file.key) +
					'" placeholder="' +
					esc(window.t('cs.cn_keep_old_ph')) +
					'"' +
					(/secret|password|token|key/i.test(file.key) ? ' ' + SECRET_ATTRS : '') +
					'></label>',
			)
			.join('');
		const match = connModal(
			mHead(esc(window.t('cs.cn_rekey_head')) + ' ' + esc(col.label || '')) +
				'<div class="conn-form">' +
				(cn ? reuseHtml(reuseDonors(cn, otherAccounts(context, col)), cn) : '') +
				'<div class="mp-note">' +
				esc(window.t('cs.cn_rekey_note')) +
				'</div>' +
				(lines || '<div class="mp-note">' + esc(window.t('cs.cn_rekey_nofield')) + '</div>') +
				'<div class="mp-note" id="rkErr" style="color:var(--red)"></div></div>' +
				'<div class="mp-foot"><button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button>' +
				(lines
					? '<button class="mp-btn primary" id="rkGo">' +
						esc(window.t('cs.cn_save_check')) +
						'</button>'
					: '') +
				'</div>',
		);
		wireReuse(match, cn, otherAccounts(context, col));
		const run = match.querySelector('#rkGo');
		if (run)
			run.onclick = async () => {
				const inputs = {};
				match.querySelectorAll('[data-rk]').forEach((idx) => {
					if (idx.value.trim()) inputs[idx.dataset.rk] = idx.value.trim();
				});
				if (!Object.keys(inputs).length && !match._reuseFrom) {
					match.querySelector('#rkErr').textContent = window.t('cs.cn_no_new_value');
					return;
				}
				run.disabled = true;
				run.textContent = window.t('settings.checking');
				await postJson('/connect/update', {
					id: col.id,
					fields: inputs,
					reuse_from: match._reuseFrom || '',
				});
				const resp = await postJson('/connect/health/check', { id: col.id });
				if (resp && resp.ok) {
					closeConnModal();
					renderConnect(node);
					return;
				}
				run.disabled = false;
				run.textContent = window.t('cs.cn_save_check');
				match.querySelector('#rkErr').innerHTML = Icons.warn(
					(resp && resp.message) || window.t('cs.cn_still_fail'),
				);
			};
	}
	// Change the key of a Google OAuth account (Gmail, Calendar, Analytics, Ads, Tag Manager...), or borrow one saved
	// for another Google service, then sign in again. Before this the menu could only sign in again with the key it had,
	// so a client whose secret was replaced in Google Cloud could only be fixed by deleting the account.
	function openOauthReKey(node, col, cn, context) {
		const fieldList = (cn.fields || []).filter(
			(file) => file.key === 'client_id' || file.key === 'client_secret',
		);
		const lines = fieldList
			.map(
				(file) =>
					'<label class="mcp-lb">' +
					esc(file.label || file.key) +
					'<input class="js-input" data-f="' +
					esc(file.key) +
					'" placeholder="' +
					esc(window.t('cs.cn_keep_old_ph')) +
					'"' +
					(file.key === 'client_secret' ? ' ' + SECRET_ATTRS : '') +
					'></label>',
			)
			.join('');
		const match = connModal(
			mHead(esc(window.t('cs.cn_rekey_head')) + ' ' + esc(col.label || '')) +
				'<div class="conn-form">' +
				reuseHtml(reuseDonors(cn, otherAccounts(context, col)), cn) +
				'<div class="mp-note">' +
				esc(window.t('cs.cn_rekey_note')) +
				'</div>' +
				jsonDropHtml(cn) +
				lines +
				'<button class="mp-btn primary" id="orkGo">' +
				esc(window.t('cs.cn_oauth_save_open')) +
				'</button></div>' +
				'<div class="mp-foot"><span class="mp-note" id="orkErr"></span><button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
		);
		wireWizCommon(match);
		wireJsonDrop(match);
		wireReuse(match, cn, otherAccounts(context, col));
		match.querySelector('#orkGo').onclick = async () => {
			const fault = match.querySelector('#orkErr'),
				run = match.querySelector('#orkGo');
			const inputs = {};
			match.querySelectorAll('[data-f]').forEach((idx) => {
				if (idx.value.trim()) inputs[idx.dataset.f] = idx.value.trim();
			});
			run.disabled = true;
			fault.textContent = '';
			const resp = await postJson('/connect/oauth/start', {
				id: col.id,
				connector_id: col.connector_id,
				fields: inputs,
				reuse_from: match._reuseFrom || '',
			});
			run.disabled = false;
			if (!resp || resp.ok === false) {
				fault.textContent = (resp && resp.error) || window.t('app.err_cap');
				return;
			}
			window.open(resp.url, '_blank');
			if (openOauthPaste(node, resp)) return;
			fault.textContent = window.t('cs.cn_oauth_after');
			window.addEventListener('focus', () => renderConnect(node), { once: true });
		};
	}
	function connectorCard(cn, links) {
		const pills =
			links.map(linkChip).join('') +
			'<button class="conn-chip add" data-addacc="' +
			esc(cn.id) +
			'">＋ ' +
			esc(window.t('cs.cn_add_account')) +
			'</button>';
		// Catalog descriptions run up to ~320 chars: two clamped lines, the full text in (i).
		const long = (cn.description || '').length > 100;
		return (
			'<div class="prov-card conn-card">' +
			'<div class="prov-head"><span class="conn-ico">' +
			iconInner(cn) +
			'</span>' +
			'<div class="prov-info"><div class="prov-name">' +
			esc(cn.name || cn.id) +
			(long ? infoBtn() : '') +
			'</div>' +
			'<div class="prov-status j-clamp2">' +
			esc(cn.description || '') +
			'</div>' +
			(long ? infoBody(esc(cn.description)) : '') +
			(cn.guide_url
				? '<a class="cat-doc" href="' +
					esc(safeHref(cn.guide_url)) +
					'" target="_blank" rel="noopener">' +
					esc(window.t('cs.cn_guide_github')) +
					' ↗</a>'
				: '') +
			'</div></div>' +
			'<div class="conn-accounts">' +
			pills +
			'</div>' +
			'</div>'
		);
	}

	// Tên danh mục trong catalog là tiếng Việt và là KHOÁ lọc (`data-cat`), nên chỉ dịch lúc vẽ
	// chip/nhãn; xem `NaotaI18n.catLabel`. Không có bộ dịch (test chạy tách file) thì giữ nguyên.
	function nhanDanhMuc(val) {
		const idx = window.NaotaI18n;
		return idx && typeof idx.catLabel === 'function' ? idx.catLabel(val) : val || '';
	}

	// ── Nhóm connector (khối B): mọi dịch vụ Google gom về MỘT card, bấm vào chọn dịch vụ ──
	const GROUP_META = {
		google: {
			name: 'Google',
			icon: '<span class="gico">G</span>',
			category: 'Văn phòng',
			desc_key: 'cs.cn_g_google',
		},
		// Built in, a default connection next to GitHub: two ways in, token or web sign-in.
		// No category here: the card takes its members' category from the catalog, so the filter chip matches it.
		cloudflare: {
			name: 'Cloudflare',
			icon: iconInner({ icon: '/static/logos/cloudflare.jpg' }),
			desc_key: 'cs.cn_g_cloudflare',
		},
	};
	function catSolo(category) {
		return category.filter((col) => !col.group);
	}
	function groupCards(section, links) {
		const grouped = {};
		section.forEach((col) => {
			if (col.group) (grouped[col.group] = grouped[col.group] || []).push(col);
		});
		return Object.keys(grouped)
			.map((grp) => {
				const info = Object.assign(
					{ name: grp, icon: ic('plug'), category: grouped[grp][0].category || 'Khác', desc: '' },
					GROUP_META[grp] || {},
				);
				const keys = grouped[grp].map((col) => col.id);
				const connCount = (links || []).filter((val) => keys.includes(val.connector_id)).length;
				const groupDesc = info.desc_key ? window.t(info.desc_key) : info.desc || '';
				const long = groupDesc.length > 100;
				return (
					'<div class="cat-card" data-cat="' +
					esc(info.category) +
					'">' +
					'<div class="cat-ico">' +
					info.icon +
					'</div>' +
					'<div class="cat-name">' +
					esc(info.name) +
					' <span class="prov-kind">' +
					esc(window.t('cs.cn_services', { so: grouped[grp].length })) +
					'</span>' +
					(connCount
						? ' <span class="prov-kind" style="color:var(--green)">' +
							esc(window.t('cs.cn_linked_n', { so: connCount })) +
							'</span>'
						: '') +
					(long ? infoBtn() : '') +
					'</div>' +
					'<div class="cat-desc j-clamp2">' +
					esc(groupDesc) +
					'</div>' +
					(long ? infoBody(esc(groupDesc)) : '') +
					'<button class="gcard-btn" data-groupopen="' +
					esc(grp) +
					'">' +
					esc(window.t('cs.cn_pick_service')) +
					'</button>' +
					'</div>'
				);
			})
			.join('');
	}
	function openGroupPicker(node, grp, list, context, first) {
		const info = GROUP_META[grp] || { name: grp };
		const lines = list
			.map((col) => {
				const account = (context.conns || []).filter((val) => val.connector_id === col.id);
				const chip =
					col.auth_type === 'oauth'
						? esc(window.t('cs.cn_signin_with', { ten: info.name }))
						: esc(window.t(col.auth_type === 'qr' ? 'cs.cn_auth_qr' : 'cs.cn_auth_apikey'));
				const short = (col.name || col.id).replace(/^Google\s+/, '');
				return (
					'<button class="conn-menu-btn gp-row" data-gp="' +
					esc(col.id) +
					'">' +
					'<span class="gp-ico">' +
					iconInner(col) +
					'</span>' +
					'<span class="gp-main"><span class="gp-name">' +
					esc(short) +
					(col.status === 'beta'
						? ' <span class="prov-kind" style="color:var(--warn-ink)">beta</span>'
						: '') +
					(account.length
						? ' <span class="prov-kind" style="color:var(--green)">' +
							esc(window.t('cs.cn_linked_n', { so: account.length })) +
							'</span>'
						: '') +
					'</span><span class="mp-note">' +
					esc(col.group_line || col.description || '') +
					'</span></span>' +
					'<span class="prov-kind">' +
					chip +
					'</span></button>'
				);
			})
			.join('');
		const match = connModal(
			mHead(esc(info.name.toUpperCase()) + ' - ' + esc(window.t('cs.cn_pick_service_head'))) +
				'<div class="conn-menu">' +
				lines +
				'</div>' +
				'<div class="mp-foot"><span class="mp-note">' +
				esc(window.t('cs.cn_reuse_note')) +
				'</span>' +
				'<button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
			560,
		);
		match.querySelectorAll('[data-gp]').forEach(
			(btn) =>
				(btn.onclick = () => {
					const cn = list.find((val) => val.id === btn.dataset.gp);
					closeConnModal();
					openAddFlow(node, cn, first, context);
				}),
		);
	}

	function catalogCard(cn) {
		const later = cn.status === 'soon';
		const long = (cn.description || '').length > 100; // long: clamp + full text in (i)
		const chip =
			'<span class="prov-kind">' +
			esc(AUTH_BADGE[cn.auth_type] ? window.t(AUTH_BADGE[cn.auth_type]) : cn.auth_type || '') +
			'</span>' +
			(cn.status === 'beta'
				? ' <span class="prov-kind" style="color:var(--warn-ink)">beta</span>'
				: '') +
			(later ? ' <span class="prov-kind">' + esc(window.t('cs.cn_soon_badge')) + '</span>' : '');
		// Nút gỡ: dọn kho cho gọn. KHÔNG xoá file trong system/ (cây code read-only trên Docker,
		// và git pull sẽ mọc lại) - chỉ ghi vào STATE_DIR/core-off.json, nên cài lại được.
		// Thẻ "Tự thêm (nâng cao)" không có nút này: nó là lối vào, không phải một dịch vụ.
		const buttonGo =
			cn.id === 'custom'
				? ''
				: '<button class="cat-x" data-coreoff="' +
					esc(cn.id) +
					'" title="' +
					esc(window.t('cs.cn_core_off_title')) +
					'">' +
					ic('x') +
					'</button>';
		return (
			'<div class="cat-card' +
			(later ? ' soon' : '') +
			'" data-cat="' +
			esc(cn.category || 'Khác') +
			'">' +
			buttonGo +
			'<div class="cat-ico">' +
			iconInner(cn) +
			'</div>' +
			'<div class="cat-name">' +
			esc(cn.name) +
			' ' +
			chip +
			(long ? infoBtn() : '') +
			'</div>' +
			'<div class="cat-desc j-clamp2">' +
			esc(cn.description || '') +
			'</div>' +
			(long ? infoBody(esc(cn.description)) : '') +
			(later
				? '<button class="gcard-btn" disabled style="opacity:.5">' +
					esc(window.t('cs.cn_soon_btn')) +
					'</button>' +
					(cn.guide_url
						? ' <a class="cat-doc" href="' +
							esc(safeHref(cn.guide_url)) +
							'" target="_blank" rel="noopener">docs ↗</a>'
						: '')
				: '<button class="gcard-btn" data-connect="' +
					esc(cn.id) +
					'">' +
					esc(window.t('models.connect')) +
					'</button>' +
					(cn.guide_url
						? ' <a class="cat-doc" href="' +
							esc(safeHref(cn.guide_url)) +
							'" target="_blank" rel="noopener">' +
							esc(window.t('cs.cn_guide')) +
							' ↗</a>'
						: '')) +
			'</div>'
		);
	}

	// Connector này cần một công cụ tuỳ chọn mà máy chưa có? Nói ngay trong form đấu nối.
	// Nhận biết theo LỆNH chứ không theo id, để connector đến từ gói hay tự thêm tay đều được
	// nhắc như nhau (đúng cách mcp_store nhận biết ở phía server).
	async function nhacCongCuThieu(match, cn) {
		const opt = match && match.querySelector('#ctNhac');
		if (!opt) return;
		const dau = ((cn.command || '') + ' ' + (cn.args || []).join(' ')).toLowerCase();
		if (dau.indexOf('playwright') < 0) return;
		let data = null;
		try {
			data = await (await fetch('/tools/optional')).json();
		} catch {
			return;
		}
		const cnt = ((data && data.tools) || []).find((val) => val.id === 'browser');
		if (!cnt || cnt.trang_thai === 'san_sang') return;
		opt.innerHTML =
			'<div class="conn-risk">' +
			WARN_ICON +
			' ' +
			esc(window.t('cs.ct_nhac_browser')) +
			' <a href="#" id="ctDiToi">' +
			esc(window.t('cs.ct_toi_trang')) +
			' ↗</a></div>';
		const anchor = opt.querySelector('#ctDiToi');
		if (anchor)
			anchor.onclick = (ev) => {
				ev.preventDefault();
				try {
					match.remove();
				} catch {}
				_plView = 'machine'; // land on "Software on this machine", where the browser is installed
				try {
					Alpine.store('nav').go('plugins');
				} catch {}
			};
	}

	function openAddFlow(node, cn, first, context) {
		if (!cn) return;
		if (cn.id === 'custom') return openMcpForm(node);
		if (cn.auth_type === 'qr') return openQrFlow(node, cn, first);
		if (cn.auth_type === 'oauth') return openOauthFlow(node, cn, context);
		openApikeyFlow(node, cn, first, context);
	}

	// Ô đăng nhập của connector. `default` điền SẴN vào ô: có connector đòi một giá trị kỹ
	// thuật mà người thường không thể tự biết (vd URL hồ sơ agent UCP của Shopify) - để trống
	// thì họ đứng hình, mà ghi cứng trong code thì hết đổi được. Điền sẵn + cho sửa là vừa.
	function fieldsHtml(cn, lines) {
		return (cn.fields || [])
			.map(
				(file) =>
					'<label class="mcp-lb">' +
					esc(file.label || file.key) +
					(file.multiline
						? '<textarea class="js-input" data-f="' +
							esc(file.key) +
							'" rows="' +
							lines +
							'" placeholder="' +
							esc(file.placeholder || '') +
							'">' +
							esc(file.default || '') +
							'</textarea>'
						: '<input class="js-input" data-f="' +
							esc(file.key) +
							'" placeholder="' +
							esc(file.placeholder || '') +
							'" value="' +
							esc(file.default || '') +
							'">') +
					'</label>',
			)
			.join('');
	}

	function openApikeyFlow(node, cn, first, context) {
		const withSteps = cn.steps && cn.steps.length;
		const inputs = fieldsHtml(cn, 5);
		const match = connModal(
			mHead(esc(window.t('cs.cn_connect_head')) + ' ' + esc((cn.name || '').toUpperCase())) +
				'<div class="conn-form">' +
				// Cảnh báo rủi ro phải hiện NGAY LÚC QUYẾT ĐỊNH, không đợi tới hộp thoại đổi quyền.
				(cn.risk ? '<div class="conn-risk">' + WARN_ICON + ' ' + esc(cn.risk) + '</div>' : '') +
				// Chỗ NHẮC công cụ tuỳ chọn còn thiếu. Đặt ngay đây vì lúc người ta đấu Playwright mới
				// là lúc phát hiện ra máy chưa có trình duyệt - bắt họ tự mò sang trang khác thì kết
				// nối đấu xong vẫn không chạy và không ai hiểu vì sao.
				'<div id="ctNhac"></div>' +
				// A key saved for another Google service comes FIRST: with it, most of the setup steps below are already done.
				reuseHtml(reuseDonors(cn, context), cn) +
				// Có steps thì wizard từng bước THAY guide tường chữ (guide giữ làm fallback catalog cũ)
				(withSteps
					? stepsHtml(cn)
					: cn.guide
						? '<div class="conn-guide">' +
							esc(cn.guide) +
							(cn.guide_url
								? ' <a href="' +
									esc(safeHref(cn.guide_url)) +
									'" target="_blank" rel="noopener">' +
									esc(window.t('cs.cn_guide')) +
									' ↗</a>'
								: '') +
							'</div>'
						: '') +
				oauthWizard(cn) + // nút mở trang ngoài (vd "Tạo App Password") khi catalog khai auth.setup.links
				jsonDropHtml(cn) +
				inputs +
				'<label class="mcp-lb">' +
				esc(window.t('cs.cn_label_long')) +
				'<input class="js-input" id="cLabel"></label>' +
				'</div>' +
				'<div class="mp-foot"><span class="mp-note" id="cErr"></span><div><button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button><button class="mp-btn primary" id="cGo">' +
				esc(window.t('models.connect')) +
				'</button></div></div>',
		);
		wireWizCommon(match);
		wireJsonDrop(match);
		wireReuse(match, cn, context);
		nhacCongCuThieu(match, cn);
		match.querySelector('#cGo').onclick = async () => {
			const fieldValues = {};
			match.querySelectorAll('[data-f]').forEach((input) => {
				fieldValues[input.dataset.f] = input.value.trim();
			});
			const absent = missingField(match, cn);
			const fault = match.querySelector('#cErr'),
				run = match.querySelector('#cGo');
			if (absent) {
				fault.textContent = window.t('cs.cn_missing') + ' ' + absent;
				return;
			}
			run.disabled = true;
			run.textContent = window.t('cs.cn_checking_key');
			fault.textContent = '';
			const resp = await postJson('/connect/add', {
				connector_id: cn.id,
				fields: fieldValues,
				label: match.querySelector('#cLabel').value.trim(),
				reuse_from: match._reuseFrom || '',
				force: !!match._forceAdd,
			});
			if (!resp.ok) {
				fault.textContent = resp.error || window.t('app.err_cap');
				// can_force = server chặn có lý do (vd connector cần trình duyệt trên máy chạy Naota
				// mà đang mở qua domain public ). Bấm lần nữa là xác nhận vẫn muốn đấu.
				if (resp.can_force) {
					match._forceAdd = true;
					run.textContent = window.t('cs.cn_force_add');
				} else {
					run.textContent = window.t('models.connect');
				}
				run.disabled = false;
				return;
			}
			match.querySelector('.conn-form').innerHTML =
				'<div class="conn-ok">' +
				CHECK_ICON +
				' ' +
				esc(window.t('cs.cn_added')) +
				' <b>' +
				esc(resp.label || cn.name) +
				'</b> (' +
				esc(window.t('cs.cn_tools_n', { so: resp.tools || 0 })) +
				')' +
				(first ? '<div class="conn-hint">' + esc(window.t('cs.cn_hint_pos')) + '</div>' : '') +
				'</div>';
			run.style.display = 'none';
			setTimeout(() => {
				closeConnModal();
				renderConnect(node);
			}, 1600);
		};
	}

	// Open the consent screen of a connector's companion store pack. Returns what `caiGoiKho` returned,
	// or "" when there is nothing to offer. Never installs anything by itself.
	async function moiGoiDiKem(node, bundle) {
		if (bundle && !window.NaotaPacks && window.NaotaNapCham) await window.NaotaNapCham.cho('packs'); // nạp chậm
		if (!bundle || !window.NaotaPacks || typeof window.NaotaPacks.caiGoiKho !== 'function')
			return '';
		return window.NaotaPacks.caiGoiKho(bundle, {
			batSan: true,
			sauKhiCai: () => renderConnect(node),
		});
	}

	// QR sign-in. Zalo keeps its own endpoints. A connector that declares its own sign-in command (`qr_login`,
	// e.g. the WhatsApp Store pack) goes through /connect/qr/*: its `warnings` sit behind (i) next to the short risk
	// line, and the QR button stays off until the owner ticks that they read them.
	// `again`: a saved Zalo connection whose session the scan renews (Reconnect).
	function openQrFlow(node, cn, first, retry) {
		const common = !!cn.qr_login;
		const root = common ? '/connect/qr' : '/connect/zalo';
		if (common) retry = null;
		const alerts = common && Array.isArray(cn.warnings) ? cn.warnings.filter(Boolean) : [];
		const alertList = alerts.length
			? '<ol class="conn-warn-list">' +
				alerts.map((ww) => '<li>' + esc(ww) + '</li>').join('') +
				'</ol>'
			: '';
		const warnText =
			alertList && window.NaotaInfo
				? window.NaotaInfo.pair(alertList, window.t('cs.cn_qr_warnings'))
				: alertList;
		const hazard =
			cn.risk || warnText
				? '<div class="conn-risk">' +
					WARN_ICON +
					' ' +
					esc(cn.risk || '') +
					(warnText ? ' ' + warnText : '') +
					'</div>'
				: '';
		const manual = cn.guide
			? '<div class="conn-guide">' +
				esc(cn.guide) +
				(cn.guide_url
					? ' <a href="' +
						esc(safeHref(cn.guide_url)) +
						'" target="_blank" rel="noopener">' +
						esc(window.t('cs.cn_guide_full')) +
						' ↗</a>'
					: '') +
				'</div>'
			: '';
		const ack = alerts.length
			? '<label class="conn-ack"><input type="checkbox" id="qAck"> ' +
				esc(window.t('cs.cn_qr_ack')) +
				'</label>'
			: '';
		const match = connModal(
			mHead(
				retry
					? esc(window.t('cs.cn_qr_relogin_head')) + ' ' + esc(retry.label || cn.name || '')
					: esc(window.t('cs.cn_connect_head')) + ' ' + esc((cn.name || '').toUpperCase()),
			) +
				'<div class="conn-form">' +
				hazard +
				manual +
				(retry
					? '<div class="mp-note">' + esc(window.t('cs.cn_qr_relogin_note')) + '</div>'
					: '<label class="mcp-lb">' +
						esc(window.t('cs.cn_label_short')) +
						'<input class="js-input" id="qLabel"></label>') +
				ack +
				'<button class="mp-btn primary" id="qGo"' +
				(alerts.length ? ' disabled' : '') +
				'>' +
				esc(window.t(cn.risk ? 'cs.cn_qr_risk' : 'cs.cn_qr_show')) +
				'</button>' +
				'<div id="qrZone"></div></div>' +
				'<div class="mp-foot"><span class="mp-note" id="qErr"></span><button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
		);
		const ackCheck = match.querySelector('#qAck');
		if (ackCheck)
			ackCheck.onchange = () => {
				match.querySelector('#qGo').disabled = !ackCheck.checked;
			};
		match.querySelector('#qGo').onclick = async () => {
			const fault = match.querySelector('#qErr');
			fault.textContent = '';
			const text = retry ? '' : match.querySelector('#qLabel').value.trim();
			const resp = await postJson(
				root + '/start',
				common
					? { connector_id: cn.id, label: text }
					: retry
						? { conn_id: retry.id }
						: { label: text },
			);
			if (!resp.ok) {
				fault.textContent = resp.error || window.t('app.err_cap');
				return;
			}
			_qrCancel = () => postJson(root + '/cancel', { sid: resp.sid });
			match.querySelector('#qGo').style.display = 'none';
			const area = match.querySelector('#qrZone');
			area.innerHTML =
				'<div class="mp-note" style="margin-top:8px">' +
				esc(window.t('cs.cn_qr_booting')) +
				'</div>';
			_connPoll = setInterval(async () => {
				let stat;
				try {
					stat = await (await fetch(root + '/status?sid=' + encodeURIComponent(resp.sid))).json();
				} catch {
					return;
				}
				if (stat.state === 'qr' && stat.qr) {
					area.innerHTML =
						'<img class="qr-img" src="' +
						esc(stat.qr) +
						'"><div class="mp-note">' +
						esc(window.t(common ? 'cs.cn_qr_howto_app' : 'cs.cn_qr_howto')) +
						'</div>';
				} else if (stat.state === 'scanned') {
					area.innerHTML =
						'<div class="mp-note" style="margin-top:8px">' +
						esc(window.t('cs.cn_qr_scanned')) +
						'</div>';
				} else if (stat.state === 'done') {
					clearInterval(_connPoll);
					_connPoll = null;
					_qrCancel = null;
					area.innerHTML =
						'<div class="conn-ok">' +
						CHECK_ICON +
						' ' +
						esc(window.t(stat.renewed ? 'cs.cn_renewed' : 'cs.cn_signed_in')) +
						' <b>' +
						esc(stat.label || cn.name || '') +
						'</b>' +
						(first && !stat.renewed
							? '<div class="conn-hint">' +
								esc(
									common
										? window.t('cs.cn_hint_qr', { name: cn.name || '' })
										: window.t('cs.cn_hint_zalo'),
								) +
								'</div>'
							: '') +
						'</div>';
					setTimeout(() => {
						closeConnModal();
						renderConnect(node);
						// the extra tools of this service (Zalo: send images, tag people, read group images)
						// live in a store pack. Offer it right away, through the pack's own consent screen, with
						// "run now" pre-set: the user just connected this very service on purpose.
						if (!stat.renewed) moiGoiDiKem(node, cn.companion_pack);
					}, 1800);
				} else if (stat.state === 'error') {
					clearInterval(_connPoll);
					_connPoll = null;
					_qrCancel = null;
					area.innerHTML = '';
					fault.textContent = stat.error || window.t('cs.cn_signin_err');
					match.querySelector('#qGo').style.display = '';
				}
			}, 1500);
		};
	}

	// Wizard cài đặt cho connector tự-tạo-app (Facebook/Meta): nút mở thẳng trang Developer
	// + ô Redirect URI kèm nút sao chép. Chỉ hiện khi connector khai auth.setup trong catalog.
	function oauthWizard(cn) {
		// Có steps (wizard từng bước) thì steps thay hẳn khối setup links cũ
		if (cn.steps && cn.steps.length) return '';
		const str = cn.setup || {};
		const hasLinks = Array.isArray(str.links) && str.links.length;
		if (!hasLinks && !str.redirect) return '';
		let hh = '<div class="conn-wizard">';
		if (hasLinks) {
			hh +=
				'<div class="wiz-links">' +
				str.links
					.map(
						(ln) =>
							'<button type="button" class="mp-btn wiz-open" data-url="' +
							esc(ln.url) +
							'">' +
							esc(ln.label) +
							' ↗</button>',
					)
					.join('') +
				'</div>';
		}
		if (str.redirect) {
			hh +=
				'<label class="mcp-lb">' +
				esc(window.t('cs.cn_redirect_lbl')) +
				'<div class="wiz-copy"><input class="js-input" id="wizRedirect" readonly value="' +
				esc(_redirectUri()) +
				'">' +
				'<button type="button" class="mp-btn wiz-copy-btn" id="wizCopy">' +
				esc(window.t('cs.cn_copy')) +
				'</button></div></label>';
		}
		return hh + '</div>';
	}

	// ── Khối B: wizard từng bước + kéo thả JSON + dùng lại key (nhóm Google) ──
	function _redirectUri() {
		// Theo ĐÚNG địa chỉ đang mở: VPS có tên miền thì ra https://<tên-miền>/... (trước đây
		// ghi cứng localhost nên người chạy Hostinger dán vào là hỏng). Riêng 127.0.0.1 ép về
		// localhost vì Meta chỉ miễn HTTP cho host 'localhost'.
		return location.origin.replace('://127.0.0.1', '://localhost') + '/connect/oauth/callback';
	}
	function redirectCopyBox() {
		const address = _redirectUri();
		return (
			'<div class="wiz-copy"><input class="js-input" readonly value="' +
			esc(address) +
			'">' +
			'<button type="button" class="mp-btn wiz-copy-btn">' +
			esc(window.t('cs.cn_copy')) +
			'</button></div>'
		);
	}
	// Ô sao chép TÊN MIỀN trần (không https, không /) - cho ô "Miền ứng dụng"
	// (App Domains) của Facebook. Cũng động theo địa chỉ đang mở như redirect.
	function domainCopyBox() {
		const mount = location.hostname === '127.0.0.1' ? 'localhost' : location.hostname;
		return (
			'<div class="wiz-copy"><input class="js-input" readonly value="' +
			esc(mount) +
			'">' +
			'<button type="button" class="mp-btn wiz-copy-btn">' +
			esc(window.t('cs.cn_copy')) +
			'</button></div>'
		);
	}
	function stepsHtml(cn) {
		const stat = cn.steps || [];
		if (!stat.length) return '';
		return (
			'<ol class="conn-steps">' +
			stat
				.map(
					(str) =>
						'<li>' +
						esc(str.text) +
						(str.link
							? ' <button type="button" class="mp-btn wiz-open step-link" data-url="' +
								esc(str.link) +
								'">' +
								esc(str.link_label || window.t('cs.cn_open_page')) +
								' ↗</button>'
							: '') +
						(str.copy === 'redirect'
							? redirectCopyBox()
							: str.copy === 'domain'
								? domainCopyBox()
								: '') +
						'</li>',
				)
				.join('') +
			'</ol>'
		);
	}
	function wireWizCommon(match) {
		match.querySelectorAll('.wiz-open').forEach((btn) => {
			btn.onclick = () => window.open(btn.dataset.url, '_blank', 'noopener');
		});
		match.querySelectorAll('.wiz-copy-btn').forEach(
			(button) =>
				(button.onclick = async () => {
					const input = button.parentElement.querySelector('input');
					if (!input) return;
					try {
						await navigator.clipboard.writeText(input.value);
					} catch {
						input.select();
						try {
							document.execCommand('copy');
						} catch {}
					}
					button.innerHTML = esc(window.t('cs.ac_copied')) + ' ' + CHECK_ICON;
					setTimeout(() => {
						button.textContent = window.t('cs.cn_copy');
					}, 1400);
				}),
		);
	}
	function hasClientFields(cn) {
		const keySet = (cn.fields || []).map((file) => file.key);
		return keySet.includes('client_id') && keySet.includes('client_secret');
	}
	function jsonDropHtml(cn) {
		// CHỈ nhóm Google: Facebook/Meta cũng đặt tên field client_id/client_secret (nhãn App ID)
		// nhưng không hề có file JSON để tải - từng mọc nhầm ô "tải từ Google" sang form Facebook.
		// The Google key family, not the display group: Ads, Analytics and Tag Manager download the same JSON.
		if (!hasClientFields(cn) || cn.key_family !== 'google') return '';
		return (
			'<div class="json-drop" id="jsonDrop"><span id="jdMsg">' +
			ic('file-code') +
			' ' +
			esc(window.t('cs.cn_jsondrop')) +
			'</span>' +
			'<input type="file" accept=".json,application/json" style="display:none"></div>'
		);
	}
	function wireJsonDrop(m) {
		const z = m.querySelector('#jsonDrop');
		if (!z) return;
		const fileItem = z.querySelector('input[type="file"]');
		const msg = z.querySelector('#jdMsg');
		const fill = (text) => {
			let col = null;
			try {
				const data = JSON.parse(text);
				col = data.web || data.installed || data;
			} catch {}
			if (!col || !col.client_id) {
				z.classList.remove('ok');
				z.classList.add('bad');
				msg.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.cn_json_bad'));
				return;
			}
			const idI = m.querySelector('[data-f="client_id"]'),
				scI = m.querySelector('[data-f="client_secret"]');
			if (idI) idI.value = col.client_id || '';
			if (scI) scI.value = col.client_secret || '';
			z.classList.remove('bad');
			z.classList.add('ok');
			msg.innerHTML =
				CHECK_ICON +
				' ' +
				esc(window.t('cs.cn_json_ok')) +
				' (' +
				esc((col.client_id || '').slice(0, 28)) +
				'…)' +
				(col.client_secret ? '' : ' ' + esc(window.t('cs.cn_json_nosecret')));
		};
		z.onclick = () => fileItem.click();
		fileItem.onchange = () => {
			if (fileItem.files[0]) fileItem.files[0].text().then(fill);
		};
		z.ondragover = (ev) => {
			ev.preventDefault();
			z.classList.add('over');
		};
		z.ondragleave = () => z.classList.remove('over');
		z.ondrop = (ev) => {
			ev.preventDefault();
			z.classList.remove('over');
			const file = ev.dataTransfer.files && ev.dataTransfer.files[0];
			if (file) file.text().then(fill);
		};
	}
	// Sign-in keys one service of a key family can lend another, each lent as a whole set. Same list as
	// REUSABLE_KEY_SETS in server/mcp_store.py, which does the copying: the browser never sees a key.
	const REUSE_SETS = [['client_id', 'client_secret'], ['service_account']];
	function reuseSets(cn) {
		const keySet = ((cn && cn.fields) || []).map((file) => file.key);
		return REUSE_SETS.filter((str) => str.every((key) => keySet.includes(key)));
	}
	// The keys both forms carry, so the right inputs grey out and count as given.
	function sharedReuseKeys(cn, donorCon) {
		const theirs = reuseSets(donorCon).map((str) => str.join(','));
		return reuseSets(cn)
			.filter((str) => theirs.includes(str.join(',')))
			.reduce((anchor, str) => anchor.concat(str), []);
	}
	// Donors: accounts of any service of the same key family (key_family, from the server) that hold a key this form
	// takes. Google Ads, Analytics and Search Console sit outside the Google card yet share its keys, so the display
	// group is not enough. Google shows a client secret only once; a key kept here is the only copy many owners have.
	function reuseDonors(cn, context) {
		if (!context || !cn.key_family || !reuseSets(cn).length) return [];
		return (context.conns || []).filter((val) => {
			const cc = (context.byId || {})[val.connector_id] || {};
			return cc.key_family === cn.key_family && sharedReuseKeys(cn, cc).length > 0;
		});
	}
	// What to check when a borrowed key fails, by how this form signs in. Behind (i): it is only needed when it fails.
	function reuseInfoKey(cn) {
		if (!hasClientFields(cn)) return 'cs.cn_reuse_info_sa';
		return cn.auth_type === 'oauth' ? 'cs.cn_reuse_info_oauth' : 'cs.cn_reuse_info_local';
	}
	function reuseHtml(donors, cn) {
		if (!donors.length) return '';
		return (
			'<div class="reuse-row"><span class="mp-note">' +
			esc(window.t('cs.cn_reuse_row')) +
			infoBtn() +
			'</span>' +
			infoBody(esc(window.t(reuseInfoKey(cn || {})))) +
			'<select class="js-input" id="reuseSel">' +
			donors
				.map(
					(data) =>
						'<option value="' + esc(data.id) + '">' + esc(data.label || data.id) + '</option>',
				)
				.join('') +
			'</select>' +
			'<button type="button" class="mp-btn" id="reuseBtn">' +
			esc(window.t('cs.cn_reuse_btn')) +
			'</button></div>'
		);
	}
	function wireReuse(match, cn, context) {
		const button = match.querySelector('#reuseBtn');
		if (!button) return;
		button.onclick = () => {
			match._reuseFrom = match.querySelector('#reuseSel').value;
			const donor =
				((context && context.conns) || []).find((val) => val.id === match._reuseFrom) || {};
			match._reuseKeys = sharedReuseKeys(
				cn || {},
				((context && context.byId) || {})[donor.connector_id] || {},
			);
			match._reuseKeys.forEach((key) => {
				match.querySelectorAll('[data-f="' + key + '"], [data-rk="' + key + '"]').forEach((idx) => {
					idx.value = '';
					idx.placeholder = window.t('cs.cn_reuse_ph');
					idx.disabled = true;
				});
			});
			button.innerHTML = CHECK_ICON + ' ' + esc(window.t('cs.cn_reuse_ok'));
			button.disabled = true;
		};
	}
	// Field client_id/secret coi như ĐÃ CÓ khi user chọn dùng lại key
	function missingField(match, cn) {
		let absent = '';
		match.querySelectorAll('[data-f]').forEach((input) => {
			const kk = input.dataset.f,
				val = input.value.trim();
			const form = (cn.fields || []).find((elt) => elt.key === kk) || {};
			const reused = match._reuseFrom && (match._reuseKeys || []).includes(kk);
			if (!val && !form.optional && !reused) absent = form.label || kk;
		});
		return absent;
	}

	function openOauthFlow(node, cn, context) {
		// Provider không tự đăng ký client (vd Google) khai sẵn fields client_id/secret user tự tạo.
		// Có ô multiline (vd google-ads cho dán sẵn file ADC làm đường lui) nên render y như luồng
		// apikey, đừng ép hết thành input 1 dòng.
		const withSteps = cn.steps && cn.steps.length;
		const inputs = fieldsHtml(cn, 4);
		const match = connModal(
			mHead(esc(window.t('cs.cn_connect_head')) + ' ' + esc((cn.name || '').toUpperCase())) +
				'<div class="conn-form">' +
				// Cảnh báo rủi ro phải hiện NGAY LÚC QUYẾT ĐỊNH, không đợi tới hộp thoại đổi quyền.
				(cn.risk ? '<div class="conn-risk">' + WARN_ICON + ' ' + esc(cn.risk) + '</div>' : '') +
				// A key saved for another Google service comes FIRST: with it, most of the setup steps below are already done.
				reuseHtml(reuseDonors(cn, context), cn) +
				(withSteps
					? stepsHtml(cn)
					: '<div class="conn-guide">' +
						esc(cn.guide || window.t('cs.cn_oauth_guide')) +
						(cn.guide_url
							? ' <a href="' +
								esc(safeHref(cn.guide_url)) +
								'" target="_blank" rel="noopener">' +
								esc(window.t('cs.cn_guide')) +
								' ↗</a>'
							: '') +
						'</div>') +
				oauthWizard(cn) +
				jsonDropHtml(cn) +
				inputs +
				'<button class="mp-btn primary" id="oGo">' +
				esc(window.t(inputs ? 'cs.cn_oauth_save_open' : 'cs.cn_oauth_open')) +
				'</button></div>' +
				'<div class="mp-foot"><span class="mp-note" id="oErr"></span><button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
		);
		wireWizCommon(match);
		wireJsonDrop(match);
		wireReuse(match, cn, context);
		match.querySelector('#oGo').onclick = async () => {
			const fault = match.querySelector('#oErr'),
				run = match.querySelector('#oGo');
			const fieldValues = {};
			match.querySelectorAll('[data-f]').forEach((input) => {
				fieldValues[input.dataset.f] = input.value.trim();
			});
			const absent = missingField(match, cn);
			if (absent) {
				fault.textContent = window.t('cs.cn_missing') + ' ' + absent;
				return;
			}
			run.disabled = true;
			fault.textContent = '';
			const resp = await postJson('/connect/oauth/start', {
				connector_id: cn.id,
				fields: fieldValues,
				reuse_from: match._reuseFrom || '',
			});
			run.disabled = false;
			if (!resp.ok) {
				fault.textContent = resp.error || window.t('app.err_cap');
				return;
			}
			window.open(resp.url, '_blank');
			if (openOauthPaste(node, resp)) return;
			fault.textContent = window.t('cs.cn_oauth_after');
		};
	}

	function openPermPicker(node, col, cn) {
		const DESC = { readonly: 'cs.cn_pd_readonly', safe: 'cs.cn_pd_safe', full: 'cs.cn_pd_full' };
		const options = ['readonly', 'safe', 'full']
			.map(
				(entry) =>
					'<button class="conn-menu-btn" data-p="' +
					entry +
					'">' +
					permChip(entry) +
					' <span class="mp-note">' +
					esc(window.t(DESC[entry])) +
					'</span></button>',
			)
			.join('');
		const match = connModal(
			mHead(esc(window.t('cs.cn_perm_head')) + ' ' + esc(col.label || '')) +
				'<div class="conn-menu">' +
				options +
				'</div>' +
				'<div class="mp-foot"><button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button></div>',
		);
		match.querySelectorAll('[data-p]').forEach(
			(btn) =>
				(btn.onclick = async () => {
					const entry = btn.dataset.p;
					if (entry === 'full') return showFullAck(node, col, cn);
					await postJson('/connect/update', { id: col.id, perm: entry });
					closeConnModal();
					renderConnect(node);
				}),
		);
	}
	function showFullAck(node, col, cn) {
		const str = cn && cn.risk ? cn.risk : window.t('cs.cn_full_risk');
		const match = connModal(
			mHead(WARN_ICON + ' ' + esc(window.t('cs.cn_full_head'))) +
				'<div class="conn-form"><div class="conn-risk">' +
				esc(str) +
				'</div>' +
				'<label style="display:flex;gap:8px;align-items:center;cursor:pointer;font-size:14px"><input type="checkbox" id="ackChk"> ' +
				esc(window.t('cs.cn_full_ack')) +
				'</label></div>' +
				'<div class="mp-foot"><button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button><button class="mp-btn primary" id="ackGo" disabled>' +
				esc(window.t('cs.cn_full_btn')) +
				'</button></div>',
		);
		match.querySelector('#ackChk').onchange = (ev) => {
			match.querySelector('#ackGo').disabled = !ev.target.checked;
		};
		match.querySelector('#ackGo').onclick = async () => {
			await postJson('/connect/update', { id: col.id, perm: 'full' });
			closeConnModal();
			renderConnect(node);
		};
	}

	function openAccountMenu(node, col, cn, context) {
		// A custom API connection (catalog `internal` http_api) shows its API map first: api-map-menu.js, loaded with
		// this page's lazy group "packs".
		const apiMap = window.NaotaApiMap ? window.NaotaApiMap.html(cn) : '';
		const match = connModal(
			mHead(esc(col.label || window.t('cs.cn_account_fallback'))) +
				'<div class="conn-menu">' +
				apiMap +
				((col.connector_id || 'custom') === 'custom'
					? '<button class="conn-menu-btn" data-m="edit">' +
						ic('settings') +
						' ' +
						esc(window.t('cs.mf_menu_edit')) +
						'</button>'
					: '') +
				'<button class="conn-menu-btn" data-m="test">' +
				ic('rotate-cw') +
				' ' +
				esc(window.t('cs.cn_menu_test')) +
				'</button>' +
				'<button class="conn-menu-btn" data-m="rekey">' +
				ic('repeat') +
				' ' +
				esc(window.t('cs.cn_menu_rekey')) +
				'</button>' +
				'<button class="conn-menu-btn" data-m="default"' +
				(col.is_default ? ' disabled' : '') +
				'>' +
				ic('star') +
				' ' +
				esc(window.t('cs.cn_menu_default')) +
				'</button>' +
				'<button class="conn-menu-btn" data-m="rename">' +
				ic('pencil') +
				' ' +
				esc(window.t('cs.fm_rename')) +
				'</button>' +
				'<button class="conn-menu-btn" data-m="perm">' +
				ic('shield') +
				' ' +
				esc(window.t('cs.cn_menu_perm')) +
				' (' +
				esc(PERM_META[col.perm] ? window.t(PERM_META[col.perm].key) : col.perm) +
				')</button>' +
				'<button class="conn-menu-btn" data-m="deny">' +
				ic('ban') +
				' ' +
				esc(window.t('cs.cn_menu_deny')) +
				((col.deny_tools || []).length ? ' (' + col.deny_tools.length + ')' : '') +
				'</button>' +
				(cn && cn.cred_dir
					? '<button class="conn-menu-btn" data-m="relogin">' +
						ic('key') +
						' ' +
						esc(window.t('cs.cn_menu_relogin')) +
						'</button>'
					: '') +
				'<button class="conn-menu-btn" data-m="audit">' +
				ic('scroll') +
				' ' +
				esc(window.t('cs.cn_menu_audit')) +
				'</button>' +
				'<button class="conn-menu-btn" data-m="toggle">' +
				esc(
					col.enabled ? '○ ' + window.t('cs.cn_menu_pause') : '● ' + window.t('cs.cn_menu_resume'),
				) +
				'</button>' +
				'<button class="conn-menu-btn danger" data-m="del">' +
				ic('trash-2') +
				' ' +
				esc(window.t('cs.cn_menu_del')) +
				'</button>' +
				'</div><div class="mp-foot"><span class="mp-note" id="cmNote"></span><button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
		);
		const memo = match.querySelector('#cmNote');
		match.querySelectorAll('[data-m]').forEach(
			(btn) =>
				(btn.onclick = async () => {
					const action = btn.dataset.m;
					if (action === 'test') {
						memo.textContent = window.t('cs.cn_testing');
						const resp = await postJson('/connect/test', { id: col.id });
						memo.innerHTML = resp.ok
							? CHECK_ICON +
								' OK - ' +
								esc(window.t('cs.cn_tools_n', { so: resp.tools || 0 })) +
								(resp.label ? ' (' + esc(resp.label) + ')' : '')
							: WARN_ICON + ' ' + esc(resp.error || window.t('cs.cn_error_low'));
					} else if (action === 'edit') {
						closeConnModal();
						openMcpForm(node, col);
					} else if (action === 'rekey') {
						closeConnModal();
						reconnectAccount(node, col, cn, context);
					} else if (action === 'default') {
						await postJson('/connect/default', { id: col.id });
						closeConnModal();
						renderConnect(node);
					} else if (action === 'rename') {
						const value = prompt(window.t('cs.fm_new_name'), col.label || '');
						if (value === null) return;
						await postJson('/connect/update', { id: col.id, label: value.trim() });
						closeConnModal();
						renderConnect(node);
					} else if (action === 'perm') {
						openPermPicker(node, col, cn);
					} else if (action === 'deny') {
						const value = prompt(window.t('cs.cn_deny_prompt'), (col.deny_tools || []).join(', '));
						if (value === null) return;
						await postJson('/connect/update', {
							id: col.id,
							deny_tools: value
								.split(',')
								.map((val) => val.trim())
								.filter(Boolean),
						});
						closeConnModal();
						renderConnect(node);
					} else if (action === 'relogin') {
						// Nguồn tự giữ token ngoài Naota (workspace-mcp): nút Kết nối lại chỉ lưu key chứ không
						// đụng được token, nên token cấp thiếu quyền là thiếu mãi. Đây là đường duy nhất bắt nó
						// hỏi lại quyền.
						if (!confirm(window.t('cs.cn_relogin_confirm', { ten: col.label || '' }))) return;
						memo.textContent = window.t('cs.cn_deleting');
						const resp = await postJson('/connect/relogin', { id: col.id });
						memo.innerHTML =
							(resp && resp.ok ? CHECK_ICON : WARN_ICON) +
							' ' +
							esc((resp && (resp.message || resp.error)) || window.t('app.err_cap'));
					} else if (action === 'audit') {
						openAuditModal(col);
					} else if (action === 'toggle') {
						await postJson('/connect/toggle', { id: col.id });
						closeConnModal();
						renderConnect(node);
					} else if (action === 'del') {
						closeConnModal();
						openPurgeModal(node, col, cn);
					}
				}),
		);
		// After the loop above, so the refresh button gets its own handler instead of the generic one.
		if (apiMap) window.NaotaApiMap.wire(match, col, { postJson, esc, ic, WARN_ICON });
	}

	function _dungLuong(btn) {
		btn = Number(btn || 0);
		if (!btn) return '';
		if (btn < 1024) return btn + ' B';
		if (btn < 1024 * 1024) return Math.round(btn / 1024) + ' KB';
		return (btn / 1024 / 1024).toFixed(1) + ' MB';
	}

	// Đầu hộp thoại kiểu pkm: icon của dịch vụ, tiêu đề, dòng phụ, nút đóng. Cùng khuôn với
	// hộp gỡ gói ở trang Kho (packs.js pkmDau) - hai màn hình "sắp xoá một thứ" nên trông như
	// một, không phải hai thiết kế rời nhau.
	function pgDau(tieuDe, phu, cn) {
		return (
			'<div class="pkm-dau">' +
			'<span class="pkm-ico">' +
			iconInner(cn || { icon: 'plug' }) +
			'</span>' +
			'<div class="pkm-chu"><div class="pkm-ten">' +
			tieuDe +
			'</div>' +
			(phu ? '<div class="pkm-phu">' + phu + '</div>' : '') +
			'</div>' +
			'<button class="mp-x" data-act="close" title="' +
			esc(window.t('common.close')) +
			'">' +
			X_ICON +
			'</button></div>'
		);
	}

	/** Chân hộp thoại pkm: gắn THẲNG vào .mp-box chứ không nằm trong thân.
	 *  Nằm trong thân thì nó cuộn đi mất cùng nội dung, và với một hộp thoại xoá thì cái nút
	 *  phải luôn ở đáy, luôn nhìn thấy. Gọi lại nhiều lần cũng chỉ còn một chân. */
	function pgChan(jumpBox, markup) {
		if (!jumpBox) return null;
		const old = jumpBox.querySelector('.pkm-chan');
		if (old) old.remove();
		const node = document.createElement('div');
		node.className = 'pkm-chan';
		node.innerHTML = markup;
		jumpBox.appendChild(node);
		node.querySelectorAll('[data-act="close"]').forEach((btn) => (btn.onclick = closeConnModal));
		return node;
	}

	function pgPhu(label, dichVu) {
		return esc(label || '') + (dichVu ? ' <span class="pkm-nhe">· ' + esc(dichVu) + '</span>' : '');
	}

	async function openPurgeModal(el, c, cn) {
		// Hộp này VẼ TỪ /connect/purge-plan chứ không tự liệt kê. Lý do: danh sách "sẽ mất những
		// gì" viết tay trong JS thì sau vài tháng nó lệch khỏi việc server thật sự làm, mà lệch
		// theo hướng nguy hiểm - người dùng đọc thấy ít hơn thực tế. Server đi một vòng quét thật
		// rồi trả về đúng cái nó sắp xoá.
		// Vỏ hộp là .pkm (console.css) chứ KHÔNG phải .mp-body. `.mp-body` là lưới HAI CỘT dựng
		// cho bộ chọn model, nên màn hình đọc-từ-trên-xuống này bị nó bẻ làm đôi: danh sách "sẽ
		// mất" dạt sang cột phải, ô tích rơi ra khỏi mạch đọc, và mọi khoảng cách là của một bố
		// cục khác. Đúng lỗi đã gặp - bản .pkm đã được thiết kế sẵn từ trang Kho mà
		// màn này chưa hề dùng tới.
		let data;
		connModal(
			pgDau(esc(window.t('cs.cn_pg_head')), pgPhu(c.label, cn && cn.name), cn) +
				'<div class="pkm-than" id="pgBody"><div class="pkm-danh"><div class="pkm-quay"></div>' +
				'<div>' +
				esc(window.t('cs.cn_pg_checking')) +
				'</div></div></div>',
			0,
			true,
		);
		try {
			data = await (await fetch('/connect/purge-plan?id=' + encodeURIComponent(c.id))).json();
		} catch (err) {
			data = { ok: false, error: String(err) };
		}
		const body = document.getElementById('pgBody');
		if (!body) return;
		const hop = body.parentNode;

		// Hai lối cụt (đọc hỏng, kết nối đang bận): vẫn phải có nút đóng, không thì người dùng
		// mắc lại trong một hộp chỉ có mỗi dòng chữ.
		function cut(color, text) {
			body.innerHTML =
				'<div class="pkm-canh ' +
				color +
				'">' +
				'<div class="pkm-canh-tieu">' +
				ic('triangle-alert') +
				esc(window.t('cs.cn_pg_head')) +
				'</div><div>' +
				esc(text) +
				'</div></div>';
			pgChan(
				hop,
				'<button class="mp-btn" data-act="close">' + esc(window.t('common.close')) + '</button>',
			);
		}
		if (!data || !data.ok) {
			cut('do', (data && data.error) || window.t('cs.cn_pg_read_err'));
			return;
		}
		if (data.busy) {
			cut('vang', window.t('cs.cn_pg_busy'));
			return;
		}

		const muc = (data.items || [])
			.map(function (idx) {
				const has = _dungLuong(idx.bytes);
				return (
					'<li>' +
					esc(idx.label) +
					(idx.n > 1 ? ' <b>&times;' + idx.n + '</b>' : '') +
					(has ? ' <span class="pkm-nhe">(' + has + ')</span>' : '') +
					(idx.note ? '<div class="pkm-o-phu">' + esc(idx.note) + '</div>' : '') +
					'</li>'
				);
			})
			.join('');

		// Cảnh báo lấy từ CATALOG (trường purge_warning), không viết cứng ở đây: mất phiên quét QR
		// là tính chất của connector, nên nó phải đi cùng connector chứ không nằm trong giao diện.
		const heavy = !!data.warning;
		body.innerHTML =
			(heavy
				? '<div class="pkm-canh vang"><div class="pkm-canh-tieu">' +
					ic('triangle-alert') +
					esc(window.t('cs.cn_pg_warn_head')) +
					'</div><div>' +
					esc(data.warning) +
					'</div></div>'
				: '') +
			'<div class="pkm-canh do"><div class="pkm-canh-tieu">' +
			ic('trash-2') +
			esc(window.t('cs.cn_pg_lost')) +
			'</div><ul class="pkm-mat">' +
			muc +
			'</ul></div>' +
			// Hàng gạt thay cho ô tích 13px: bấm được cả dải, và câu phụ nói thẳng mặc định là GIỮ
			// nhật ký. Một ô tích trần thì người ta phải đoán bật hay tắt mới là an toàn.
			'<button class="pkm-gat" id="pgAudit" type="button" aria-pressed="false">' +
			'<span><span class="pkm-gat-t">' +
			esc(window.t('cs.cn_pg_audit')) +
			'</span>' +
			'<span class="pkm-gat-s">' +
			esc(window.t('cs.cn_pg_audit_note')) +
			'</span></span>' +
			'<span class="pkm-cong"><span></span></span></button>' +
			(heavy
				? '<div class="pkm-canh do"><div class="pkm-canh-tieu">' +
					ic('pen-line') +
					esc(window.t('cs.cn_pg_type_a')) +
					' ' +
					esc(data.label) +
					' ' +
					esc(window.t('cs.cn_pg_type_b')) +
					'</div>' +
					'<input class="mp-input" id="pgName" placeholder="' +
					esc(window.t('cs.cn_pg_type_ph')) +
					'"></div>'
				: '');

		pgChan(
			hop,
			'<span class="mp-note" id="pgNote"></span>' +
				'<button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button>' +
				'<button class="mp-btn danger" id="pgTrash">' +
				esc(window.t(heavy ? 'cs.cn_pg_trash' : 'cs.cn_menu_del')) +
				'</button>' +
				(heavy
					? '<button class="mp-btn danger" id="pgHard">' +
						esc(window.t('cs.cn_pg_hard')) +
						'</button>'
					: ''),
		);

		const gat = document.getElementById('pgAudit');
		if (gat)
			gat.onclick = () =>
				gat.setAttribute(
					'aria-pressed',
					gat.getAttribute('aria-pressed') === 'true' ? 'false' : 'true',
				);

		const note = document.getElementById('pgNote');
		async function chay(hard) {
			note.textContent = window.t('cs.cn_deleting');
			const resp = await postJson('/connect/delete', {
				id: c.id,
				hard: !!hard,
				purge_audit: !!(gat && gat.getAttribute('aria-pressed') === 'true'),
			});
			if (!resp || !resp.ok) {
				note.innerHTML = WARN_ICON + ' ' + esc((resp && resp.error) || window.t('app.err_cap'));
				return;
			}
			closeConnModal();
			renderConnect(el);
		}
		const buttonTrash = document.getElementById('pgTrash');
		if (buttonTrash) buttonTrash.onclick = () => chay(false);
		const buttonHard = document.getElementById('pgHard');
		if (buttonHard)
			buttonHard.onclick = () => {
				const val = (document.getElementById('pgName') || {}).value || '';
				if (val.trim() !== (data.label || '').trim()) {
					note.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.cn_pg_name_mismatch'));
					return;
				}
				chay(true);
			};
	}

	async function openAuditModal(col) {
		const match = connModal(
			mHead(esc(window.t('cs.cn_audit_head')) + ' ' + esc(col.label || '')) +
				'<div class="conn-audit" id="audBody">' +
				esc(window.t('common.loading')) +
				'</div>' +
				'<div class="mp-foot"><button class="mp-btn" data-act="close">' +
				esc(window.t('common.close')) +
				'</button></div>',
			640,
		);
		let data;
		try {
			data = await (await fetch('/connect/audit?limit=80&id=' + encodeURIComponent(col.id))).json();
		} catch {
			data = { entries: [] };
		}
		const lines = (data.entries || [])
			.map(
				(ev) =>
					'<div class="aud-row' +
					(ev.ok ? '' : ' bad') +
					'"><span class="aud-ts">' +
					esc((ev.ts || '').replace('T', ' ')) +
					'</span> ' +
					esc(ev.tool || '') +
					' <span class="mp-note">' +
					esc(ev.mode || '') +
					'/' +
					esc(ev.cls || '') +
					' · ' +
					(ev.ms || 0) +
					'ms</span>' +
					(ev.ok ? '' : '<div class="aud-err">' + esc(ev.err || '') + '</div>') +
					'</div>',
			)
			.join('');
		match.querySelector('#audBody').innerHTML =
			lines || '<div class="mp-note">' + esc(window.t('cs.cn_audit_empty')) + '</div>';
	}
	// Built-in MCP of a CLI (Claude Code / Codex), display only. "claude.ai Supabase" and
	// "plugin:engineering:slack" read as "Supabase" and "slack"; the raw name stays in the tooltip.
	function ambientName(label) {
		const count = String(label || '');
		if (/^claude\.ai /i.test(count)) return count.slice(10);
		if (count.startsWith('plugin:')) return count.split(':').pop() || count;
		return count;
	}
	function ambientHost(str) {
		const user = str.url || '';
		if (!user) return str.command || '';
		try {
			return new URL(user).host;
		} catch {
			return user;
		}
	}
	function ambientCard(str, type) {
		const good = str.connected;
		const mount = ambientHost(str);
		return (
			'<div class="prov-card amb-card' +
			(good ? '' : ' amb-off') +
			'" title="' +
			esc(str.name) +
			'">' +
			'<div class="prov-head"><span class="prov-shield ' +
			(good ? 'on' : '') +
			'">' +
			_shield(good) +
			'</span>' +
			'<div class="prov-info"><div class="prov-name">' +
			esc(ambientName(str.name)) +
			' <span class="prov-kind">' +
			esc(type || 'claude code') +
			'</span></div>' +
			'<div class="prov-status ' +
			(good ? 'on' : '') +
			'">' +
			(good
				? ic('circle', { cls: 'ic-fill ic-ok' }) + ' ' + esc(window.t('cs.cn_amb_ok'))
				: WARN_ICON + ' ' + esc(str.status)) +
			(mount ? ' <span class="amb-host">· ' + esc(mount) + '</span>' : '') +
			'</div></div></div></div>'
		);
	}
	// Only the working ones: a source still waiting for its sign-in does nothing for the brain,
	// so the list stays short. The rest sit behind one "Show" line.
	function ambientList(arr, type, emptyKey) {
		if (!arr.length) return '<div class="mp-empty">' + esc(window.t(emptyKey)) + '</div>';
		const enabled = arr.filter((str) => str.connected);
		const disabled = arr.filter((str) => !str.connected);
		return (
			enabled.map((str) => ambientCard(str, type)).join('') +
			(enabled.length
				? ''
				: '<div class="mp-empty">' + esc(window.t('cs.cn_amb_none_ok')) + '</div>') +
			(disabled.length
				? '<div class="amb-hidden"><span>' +
					esc(window.t('cs.cn_amb_off_n', { count: disabled.length })) +
					'</span>' +
					'<button class="mp-btn" type="button" data-amb-show>' +
					esc(window.t('cs.cn_amb_show')) +
					'</button></div>' +
					'<div class="amb-off-list" hidden>' +
					disabled.map((str) => ambientCard(str, type)).join('') +
					'</div>'
				: '')
		);
	}
	// Tab đang mở của trang Kết nối. Để NGOÀI renderConnect vì trang tự vẽ lại sau mỗi lần
	// đấu, ngắt hay gỡ dịch vụ - giữ trong hàm thì mỗi thao tác lại quăng người dùng về tab đầu.
	let _mcpTab = 'danoi';

	async function renderConnect(el) {
		el.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		let data;
		try {
			data = await (await fetch('/connect/catalog')).json();
		} catch {
			el.innerHTML = placeholder('mcp', window.t('cs.cn_load_err'));
			return;
		}
		const section = data.catalog || [];
		const links = data.connections || [];
		const lookup = {};
		section.forEach((col) => (lookup[col.id] = col));
		lookup.custom = {
			id: 'custom',
			name: window.t('cs.cn_custom_name'),
			icon: 'star',
			category: 'Khác',
			description: window.t('cs.cn_custom_desc'),
			auth_type: 'apikey',
		};
		const stat = await freshSettings();
		const primary = (stat.model && stat.model.main) || {};
		const provs = (stat.model && stat.model.providers) || [];
		// MỌI provider Naota hỗ trợ đều gọi được kho Kết nối: hai CLI (Claude Code, Codex) đi
		// native, bốn provider API đi qua vòng gọi tool + hub trong _api_stream_mcp. Gemini từng
		// thiếu trong danh sách này nên khách chạy Gemini bị banner vàng "chưa hỗ trợ gọi công cụ"
		// dù bên dưới đã chạy MCP ngon - nhánh vàng giờ chỉ còn để chặn provider lạ.
		const MCP_PROVIDERS = [
			'anthropic-cli',
			'openrouter',
			'openai',
			'anthropic-api',
			'gemini',
			'groq',
			'deepseek',
			'ollama',
			'ollama-local',
			'openai-compat',
			'anthropic-compat',
			'muse',
		];
		const mainLabel =
			(provs.find((entry) => entry.id === primary.provider) || {}).label || primary.provider || '-';
		let warning = '';
		// Only a problem is worth a banner here. The green "your engine uses the Connections store"
		// notes were noise on every visit.
		if (primary.provider !== 'openai-oauth' && !MCP_PROVIDERS.includes(primary.provider)) {
			warning = `<div class="gcard" style="border:1px solid var(--warn-ink);background:rgba(185,130,31,.10);max-width:740px;margin-bottom:14px"><div class="gcard-meta" style="opacity:1">${WARN_ICON} ${esc(window.t('cs.cn_w_notool_a'))} <b>${esc(mainLabel)}</b> ${esc(window.t('cs.cn_w_notool_b'))} <b>Models</b>.</div></div>`;
		}
		const clusters = {};
		links.forEach((col) => {
			const key = col.connector_id || 'custom';
			(clusters[key] = clusters[key] || []).push(col);
		});
		const connectedMarkup = Object.keys(clusters)
			.map((convId) =>
				connectorCard(
					lookup[convId] || { id: convId, name: convId, icon: 'plug' },
					clusters[convId],
				),
			)
			.join('');
		const cats = Array.from(new Set(section.map((col) => col.category || 'Khác')));
		const dropped = data.removed || [];
		const strays = data.orphans || [];
		// Kết nối mất khuôn thì `mcp_store.resolved` từ chối dựng dial spec, tức nó IM. Phải nói ra
		// thay vì để người dùng ngồi đoán vì sao một nguồn đang có mà Naota bảo không có.
		// Hai nguyên nhân, hai lối thoát khác hẳn nhau - trộn làm một là đẩy người dùng đi sai
		// đường ở đúng lúc họ đang hoảng:
		//   `co_trong_kho`  người dùng vừa tự gỡ dịch vụ đó → cài lại ở khu "Đã gỡ" ngay dưới.
		//   không có        dịch vụ đã DỌN RA Naota Store (đã dọn 16 cái) → cài lại từ kho.
		// Câu cũ ở nhánh thứ hai xui người dùng nâng cấp app hoặc bỏ kết nối đi. Nó
		// vừa sai vừa nguy hiểm: nâng cấp không mọc lại dịch vụ nữa, còn bỏ kết nối là vứt luôn
		// credential họ đã đấu - trong khi thứ họ cần chỉ là bấm cài một gói.
		const storeOrphans = strays.filter((opt) => !opt.co_trong_kho);
		const orphanNote = strays.length
			? '<div class="conn-guide" style="border-left:3px solid var(--warn,#e0a33e);padding-left:10px;margin-bottom:12px">' +
				WARN_ICON +
				' <b>' +
				esc(window.t('cs.cn_orphan_head', { count: strays.length })) +
				'</b> ' +
				strays.map((opt) => esc(opt.label)).join(', ') +
				'. ' +
				(strays.some((opt) => opt.co_trong_kho) ? esc(window.t('cs.cn_orphan_local')) + ' ' : '') +
				(storeOrphans.length
					? // Why and what reinstalling does: in (i); the reinstall buttons stay visible.
						infoBtn() +
						infoBody(esc(window.t('cs.cn_orphan_store'))) +
						// Nút xếp NGANG và chỉ rộng bằng chữ. `.gcard-btn` mặc định chiếm trọn hàng, nên
						// để trần thì hai ba nút thành hai ba dải to đùng chồng lên nhau, trông như lỗi.
						'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">' +
						Array.from(new Set(storeOrphans.map((opt) => opt.connector_id)))
							.map(
								(convId) =>
									'<button class="gcard-btn" style="width:auto;flex:none" data-mocoi="' +
									esc(convId) +
									'">' +
									esc(window.t('cs.cn_orphan_btn', { ten: convId })) +
									'</button>',
							)
							.join('') +
						'</div>'
					: '') +
				'</div>'
			: '';
		// A connected service whose extra tools moved to a store pack the machine does not have yet
		// (Zalo -> naota.zalo). Naota never installs a pack silently, so it has to be said here.
		const banDiKem = (data.companions || [])
			.filter((col) => col.state !== 'installed')
			.map(
				(col) =>
					'<div class="conn-guide" style="border-left:3px solid var(--warn,#e0a33e);padding-left:10px;margin-bottom:12px">' +
					WARN_ICON +
					' ' +
					esc(
						window.t(
							col.state === 'disabled' ? 'cs.cn_companion_disabled' : 'cs.cn_companion_missing',
							{ ten: col.name, goi: col.pack },
						),
					) +
					'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;align-items:center">' +
					'<button class="gcard-btn" style="width:auto;flex:none" data-dikem="' +
					esc(col.pack) +
					'" data-dikem-tt="' +
					esc(col.state) +
					'">' +
					esc(
						window.t(
							col.state === 'disabled' ? 'cs.cn_companion_enable' : 'cs.cn_companion_install',
						),
					) +
					'</button>' +
					'<span class="mp-note" data-dikem-note="' +
					esc(col.pack) +
					'"></span></div></div>',
			)
			.join('');
		const removedNote = dropped.length
			? '<details class="cview-section"><summary><h3 style="display:inline">◆ ' +
				esc(window.t('cs.cn_removed_head')) +
				' ' +
				'<span style="opacity:.5">' +
				esc(window.t('cs.cn_removed_n', { count: dropped.length })) +
				'</span></h3></summary>' +
				'<div class="gcard-meta" style="max-width:740px;margin-top:10px">' +
				esc(window.t('cs.cn_removed_desc')) +
				'</div>' +
				'<div class="prov-list" style="margin-top:12px">' +
				dropped
					.map(
						(resp) =>
							'<div class="prov-row"><div class="prov-ico">' +
							iconInner(resp) +
							'</div>' +
							'<div class="prov-main"><div class="prov-name">' +
							esc(resp.name) +
							'</div>' +
							'<div class="prov-meta">' +
							esc(nhanDanhMuc(resp.category)) +
							'</div></div>' +
							'<button class="gcard-btn" data-coreon="' +
							esc(resp.id) +
							'">' +
							esc(window.t('store.reinstall')) +
							'</button></div>',
					)
					.join('') +
				'</div></details>'
			: '';
		el.innerHTML =
			warning +
			orphanNote +
			banDiKem +
			// Hai TAB, không phải một mạch cuộn. Trang này gộp hai danh sách rất khác nhau:
			// thứ đang chạy, và thứ có thể đấu thêm. Gộp lại thì người đã đấu vài chục tài
			// khoản phải cuộn qua hết đống đó mới tới chỗ đấu cái mới.
			// Cả hai khối đều NẰM TRONG DOM, chỉ ẩn đi - phần dây nối bên dưới tìm theo id và
			// chạy một lần cho cả hai, nên đổi tab không phải vẽ lại hay nối lại gì cả.
			'<div id="mcpTabDaNoi"' +
			(_mcpTab === 'danoi' ? '' : ' hidden') +
			'>' +
			'<div class="cview-section"><h3>◆ ' +
			esc(window.t('cs.cn_connected_head')) +
			' <span style="opacity:.5" id="connCount" data-n="' +
			links.length +
			'">' +
			esc(window.t('cs.cn_account_n', { so: links.length })) +
			'</span>' +
			infoBtn() +
			'</h3>' +
			infoBody(esc(window.t('cs.cn_intro'))) +
			(links.length > 3
				? '<input class="js-input conn-search" id="connQ" type="search" placeholder="' +
					esc(window.t('cs.cn_conn_search_ph')) +
					'">'
				: '') +
			'<div class="gcard-meta" style="max-width:740px">' +
			'<label style="cursor:pointer"><input type="checkbox" id="mcpStrict" ' +
			(data.strict ? 'checked' : '') +
			'> ' +
			esc(window.t('cs.cn_strict')) +
			'</label></div>' +
			// GitHub is built into Naota (github-connect.js): its card is always first, connected or not.
			'<div class="prov-list" id="mcpGithub" style="margin-top:12px"></div>' +
			'<div class="prov-list" id="connList" style="margin-top:12px">' +
			(connectedMarkup ||
				'<div class="mp-empty">' +
					esc(window.t('cs.cn_empty_a')) +
					' <b>' +
					esc(window.t('cs.cn_tab_sanco')) +
					'</b> ' +
					esc(window.t('cs.cn_empty_b')) +
					'</div>') +
			'</div>' +
			// Connected Facebook Pages (messenger-connect.js), one card in this same list, drawn only once a Page is
			// connected. It used to be a section of its own further down, with the form open in the page.
			'<div class="prov-list" id="mcpMessenger"></div>' +
			// The Naota Gate card (gate-brain.js): the brain the Gate uses when ChatGPT or Claude names none. Drawn
			// only while the Naota Gate package is installed.
			'<div class="prov-list" id="mcpGate"></div>' +
			'<div class="mp-empty" id="connNone" hidden>' +
			esc(window.t('cs.cn_conn_search_none')) +
			'</div></div>' +
			// Lối đi tiếp, đặt ngay dưới danh sách. Không có nó thì tab này là ngõ cụt với
			// người chưa đấu gì: họ nhìn một ô trống mà không biết bước kế tiếp ở đâu.
			'<div class="conn-guide" style="border:1px dashed var(--border);border-radius:12px;' +
			'padding:14px 16px;margin-top:14px;display:flex;flex-wrap:wrap;align-items:center;gap:12px">' +
			'<span style="flex:1;min-width:240px">' +
			esc(window.t('cs.cn_more_services')) +
			'</span>' +
			'<button class="mp-btn" id="mcpDiSanCo">' +
			esc(window.t('cs.cn_tab_sanco')) +
			'</button>' +
			'<button class="mp-btn primary" id="mcpDiKho">' +
			esc(window.t('page.packs.label')) +
			'</button></div>' +
			'<details class="cview-section amb-details" id="ambWrap"><summary><h3 style="display:inline">◆ ' +
			esc(window.t('cs.cn_amb_head')) +
			' <span style="opacity:.5">' +
			esc(window.t('cs.cn_amb_hint')) +
			'</span></h3></summary>' +
			'<div class="gcard-meta" style="max-width:740px;margin-top:10px">' +
			esc(window.t('cs.cn_amb_desc_a')) +
			' <code>codex mcp</code>' +
			esc(window.t('cs.cn_amb_desc_b')) +
			'</div>' +
			'<div class="prov-list" id="mcpAmbient" style="margin-top:12px"><div class="mp-empty">' +
			esc(window.t('cs.cn_amb_click')) +
			'</div></div>' +
			'<div class="prov-list" id="mcpAmbientCodex" style="margin-top:12px"></div></details>' +
			'</div>' +
			'<div id="mcpTabSanCo"' +
			(_mcpTab === 'sanco' ? '' : ' hidden') +
			'>' +
			'<div class="cview-section"><h3>◆ ' +
			esc(window.t('cs.cn_tab_sanco')) +
			'</h3>' +
			'<div class="cat-tools"><input class="js-input" id="catQ" placeholder="' +
			esc(window.t('cs.cn_search_ph')) +
			'" style="max-width:220px">' +
			'<span class="cat-filter"><button class="cat-chip on" data-catf="">' +
			esc(window.t('studio.all')) +
			'</button>' +
			cats
				.map(
					(val) =>
						'<button class="cat-chip" data-catf="' +
						esc(val) +
						'">' +
						esc(nhanDanhMuc(val)) +
						'</button>',
				)
				.join('') +
			'</span></div>' +
			'<div class="cat-grid" id="catGrid">' +
			catalogCard(lookup.custom) +
			groupCards(section, links) +
			// Facebook Messenger is set up by its own form (messenger-connect.js), but it sits in this grid like every
			// other service, filed under the same category as Zalo so the category chips find it.
			(window.NaotaMessenger && window.NaotaMessenger.catCard
				? window.NaotaMessenger.catCard(
						(section.find((col) => col.id === 'zalo') || {}).category || '',
					)
				: '') +
			catSolo(section).map(catalogCard).join('') +
			'</div></div>' +
			// Hai khu kết nối sẵn của CLI: GẬP mặc định (dân thường không cần thấy) + LAZY:
			// chỉ gọi /mcp/ambient (chậm - phải health check) khi người dùng thật sự mở ra.
			'</div>';
		// Ba tab. Hai tab đầu chỉ đổi khối hiển thị trong trang; tab thứ ba ĐIỀU HƯỚNG sang kho
		// cài đặt - nơi có cả connector không nằm trong bản app.
		const switchTab = (value) => {
			_mcpTab = value;
			const anchor = document.getElementById('mcpTabDaNoi');
			const btn = document.getElementById('mcpTabSanCo');
			if (anchor) anchor.hidden = value !== 'danoi';
			if (btn) btn.hidden = value !== 'sanco';
			el.querySelectorAll('[data-tab-cb]').forEach((val, idx) =>
				val.classList.toggle('on', idx === (value === 'danoi' ? 0 : 1)),
			);
			// Đổi tab xong mà vẫn đang ở giữa trang cũ thì người dùng tưởng không có gì xảy ra.
			try {
				el.scrollTop = 0;
			} catch {}
		};
		const tabStore = hangTabKho('mcp', [
			{
				nhan: window.t('cs.cn_connected_head'),
				chon: _mcpTab === 'danoi',
				bam: () => switchTab('danoi'),
			},
			{
				nhan: window.t('cs.cn_tab_sanco'),
				chon: _mcpTab === 'sanco',
				bam: () => switchTab('sanco'),
			},
		]);
		if (tabStore) el.insertBefore(tabStore, el.firstChild);
		// messenger-connect.js opens its form in this page's shared connection dialog.
		window.NaotaConnModal = { open: connModal, head: mHead, close: closeConnModal };
		if (window.NaotaMessenger) window.NaotaMessenger.mount(document.getElementById('mcpMessenger'));
		if (window.NaotaGithubRepos)
			window.NaotaGithubRepos.mount(document.getElementById('mcpGithub'));
		if (window.NaotaGateBrain) window.NaotaGateBrain.mount(document.getElementById('mcpGate'));
		el.querySelectorAll('#catGrid [data-msc-open]').forEach(
			(btn) =>
				(btn.onclick = () => {
					if (window.NaotaMessenger && window.NaotaMessenger.openForm)
						window.NaotaMessenger.openForm(null);
				}),
		);
		el.querySelectorAll('#catGrid [data-th-open]').forEach(
			(btn) =>
				(btn.onclick = () => {
					if (window.NaotaMessenger && window.NaotaMessenger.openThreadsForm)
						window.NaotaMessenger.openThreadsForm();
				}),
		);
		const builtInTabBtn = document.getElementById('mcpDiSanCo');
		if (builtInTabBtn) builtInTabBtn.onclick = () => switchTab('sanco');
		// Từ banner mồ côi sang thẳng gói cần cài, ô tìm điền sẵn id connector. Thả người dùng vào
		// một kho ba chục mục rồi bảo tự tìm cái vừa biến mất là bắt họ làm việc của mình.
		el.querySelectorAll('[data-dikem]').forEach(
			(btn) =>
				(btn.onclick = async () => {
					const bundle = btn.dataset.dikem;
					const memo = el.querySelector('[data-dikem-note="' + bundle + '"]');
					if (btn.dataset.dikemTt === 'disabled') {
						const resp = await postJson('/packs/toggle', { id: bundle, enabled: true });
						if (resp && resp.ok) renderConnect(el);
						else if (memo) memo.textContent = (resp && resp.error) || window.t('app.err_cap');
						return;
					}
					const result = await moiGoiDiKem(el, bundle);
					if (result === 'khong_co' && memo)
						memo.textContent = window.t('cs.cn_companion_unavail', { goi: bundle });
					else if (result === 'need_password' && memo)
						memo.textContent = window.t('cs.cn_companion_need_password');
					else if (result === 'da_cai' || result === 'da_tat') renderConnect(el);
				}),
		);
		el.querySelectorAll('[data-mocoi]').forEach(
			(btn) =>
				(btn.onclick = () => {
					if (window.NaotaPacks && window.NaotaPacks.moKho) {
						window.NaotaPacks.moKho(
							'connector',
							'mcp',
							VIEW_META.mcp ? VIEW_META.mcp.label : window.t('page.mcp.label'),
							btn.dataset.mocoi,
						);
					}
				}),
		);
		const buttonStore = document.getElementById('mcpDiKho');
		if (buttonStore)
			buttonStore.onclick = () => {
				if (window.NaotaPacks && window.NaotaPacks.moKho) {
					window.NaotaPacks.moKho(
						'connector',
						'mcp',
						VIEW_META.mcp ? VIEW_META.mcp.label : window.t('page.mcp.label'),
					);
				}
			};
		document.getElementById('mcpStrict').onchange = (ev) =>
			postJson('/mcp/strict', { strict: ev.target.checked });
		// Gỡ một dịch vụ có sẵn. Luồng hỏi lại nằm trong `NaotaPacks.goApp` chứ không viết lại ở
		// đây: dấu × trên thẻ và nút Gỡ trong kho là CÙNG một hành động, nên phải hỏi y hệt nhau -
		// hai bản sao thì sớm muộn cũng lệch, mà lệch ở đúng chỗ hỏi trước khi xoá.
		el.querySelectorAll('[data-coreoff]').forEach(
			(btn) =>
				(btn.onclick = async (evt) => {
					evt.stopPropagation();
					const cn = lookup[btn.dataset.coreoff] || {};
					if (!window.NaotaPacks && window.NaotaNapCham) await window.NaotaNapCham.cho('packs'); // nạp chậm
					if (!window.NaotaPacks || !window.NaotaPacks.goApp) {
						alert(window.t('cs.cn_reload_retry'));
						return;
					}
					const resp = await window.NaotaPacks.goApp(
						cn.name || btn.dataset.coreoff,
						btn.dataset.coreoff,
					);
					if (resp.ok) renderConnect(el);
					else if (!resp.huy) alert(resp.error);
				}),
		);
		el.querySelectorAll('[data-coreon]').forEach(
			(btn) =>
				(btn.onclick = async () => {
					const resp = await postJson('/connect/core-toggle', {
						id: btn.dataset.coreon,
						off: false,
					});
					if (resp && resp.ok) renderConnect(el);
					else alert((resp && resp.error) || window.t('cs.cn_reinstall_err'));
				}),
		);
		// Sức khoẻ kết nối: tô ngay khi mở trang + làm tươi mỗi 60s (tự dừng khi rời trang)
		clearInterval(_healthTimer);
		refreshConnHealth(el, links, lookup);
		_healthTimer = setInterval(() => refreshConnHealth(el, links, lookup), 60000);
		const first = links.length === 0;
		const context = { conns: links, byId: lookup }; // cho flow biết tài khoản sẵn có (dùng lại key, đếm đã nối)
		el.querySelectorAll('[data-connect]').forEach(
			(btn) => (btn.onclick = () => openAddFlow(el, lookup[btn.dataset.connect], first, context)),
		);
		el.querySelectorAll('[data-addacc]').forEach(
			(btn) => (btn.onclick = () => openAddFlow(el, lookup[btn.dataset.addacc], false, context)),
		);
		el.querySelectorAll('[data-groupopen]').forEach(
			(btn) =>
				(btn.onclick = () =>
					openGroupPicker(
						el,
						btn.dataset.groupopen,
						section.filter((col) => col.group === btn.dataset.groupopen),
						context,
						first,
					)),
		);
		el.querySelectorAll('[data-conn]').forEach(
			(btn) =>
				(btn.onclick = () => {
					const col = links.find((val) => val.id === btn.dataset.conn);
					if (col) openAccountMenu(el, col, lookup[col.connector_id], context);
				}),
		);
		const applyFilter = () => {
			const query = (document.getElementById('catQ').value || '').toLowerCase();
			const onChip = el.querySelector('.cat-chip.on');
			const conf = onChip ? onChip.dataset.catf || '' : '';
			el.querySelectorAll('#catGrid .cat-card').forEach((tile) => {
				const passesQuery = !query || tile.textContent.toLowerCase().includes(query);
				const okC = !conf || tile.dataset.cat === conf;
				tile.style.display = passesQuery && okC ? '' : 'none';
			});
		};
		document.getElementById('catQ').oninput = applyFilter;
		// Search on the Connected tab: service name, account labels and the built-in sources that
		// are loaded. Typing opens the built-in section so a match there is not hidden in a fold.
		function filterConnected() {
			const qNode = document.getElementById('connQ');
			const query = qNode ? qNode.value.trim().toLowerCase() : '';
			let matches = 0;
			el.querySelectorAll('#connList .conn-card').forEach((tile) => {
				const passesQuery = !query || tile.textContent.toLowerCase().includes(query);
				tile.style.display = passesQuery ? '' : 'none';
				if (passesQuery) matches++;
			});
			el.querySelectorAll('#ambWrap .amb-card').forEach((tile) => {
				const passesQuery =
					!query || (tile.textContent + ' ' + (tile.title || '')).toLowerCase().includes(query);
				tile.style.display = passesQuery ? '' : 'none';
				if (passesQuery && query && !tile.classList.contains('amb-off')) matches++;
			});
			// The Messenger card and the "more services" strip stay out of the way while searching,
			// unless the Messenger card itself matches.
			const message = document.getElementById('mcpMessenger');
			if (message) {
				const okM = !query || message.textContent.toLowerCase().includes(query);
				message.style.display = okM ? '' : 'none';
				if (okM && query && message.textContent.trim()) matches++;
			}
			// The Naota Gate card follows the same rule.
			const guard = document.getElementById('mcpGate');
			if (guard) {
				const okG = !query || guard.textContent.toLowerCase().includes(query);
				guard.style.display = okG ? '' : 'none';
				if (okG && query && guard.textContent.trim()) matches++;
			}
			const tabName = document.getElementById('mcpTabDaNoi');
			if (tabName) tabName.classList.toggle('searching', !!query);
			const nothing = document.getElementById('connNone');
			if (nothing) nothing.hidden = !query || matches > 0;
		}
		const connQuery = document.getElementById('connQ');
		if (connQuery)
			connQuery.oninput = () => {
				const ww = document.getElementById('ambWrap');
				if (connQuery.value.trim() && ww && !ww.open) ww.open = true;
				filterConnected();
			};
		el.querySelectorAll('.cat-chip').forEach(
			(char) =>
				(char.onclick = () => {
					el.querySelectorAll('.cat-chip').forEach((val) => val.classList.remove('on'));
					char.classList.add('on');
					applyFilter();
				}),
		);
		// Lazy: chỉ tải danh sách ambient khi người dùng mở khu gập (lần đầu)
		const ambientWrap = document.getElementById('ambWrap');
		if (ambientWrap)
			ambientWrap.addEventListener('toggle', () => {
				if (!ambientWrap.open || ambientWrap._loaded) return;
				ambientWrap._loaded = true;
				const pane = document.getElementById('mcpAmbient');
				if (pane)
					pane.innerHTML = '<div class="mp-empty">' + esc(window.t('cs.cn_amb_loading')) + '</div>';
				fetch('/mcp/ambient')
					.then((resp) => resp.json())
					.then((anchor) => {
						if (pane) {
							const arr = anchor.servers || [];
							pane.innerHTML = ambientList(arr, 'claude code', 'cs.cn_amb_none_claude');
						}
						const checkbox = document.getElementById('mcpAmbientCodex');
						if (checkbox) {
							const clist = anchor.codex_servers || [];
							checkbox.innerHTML = ambientList(clist, 'codex', 'cs.cn_amb_none_codex');
						}
						ambientWrap.querySelectorAll('[data-amb-show]').forEach(
							(button) =>
								(button.onclick = () => {
									const remaining = button.parentNode.nextElementSibling;
									if (remaining) remaining.hidden = !remaining.hidden;
									button.textContent = window.t(
										remaining && !remaining.hidden ? 'cs.cn_amb_hide' : 'cs.cn_amb_show',
									);
								}),
						);
						filterConnected();
					})
					.catch(() => {
						ambientWrap._loaded = false; // mở lại sẽ thử tải lại
						['mcpAmbient', 'mcpAmbientCodex'].forEach((key) => {
							const btn = document.getElementById(key);
							if (btn)
								btn.innerHTML =
									'<div class="mp-empty">' + esc(window.t('cs.cn_load_err')) + '</div>';
						});
					});
			});
	}
	// ---- Form "Tự thêm MCP" (thêm mới + SỬA) ----
	// Làm lại sau phản hồi: "thêm MCP hơi khó, ví dụ Composio thì thêm API key
	// như nào, và thêm xong không có chỗ sửa lại". Ba lỗ của bản cũ:
	//   1. Key phải gõ thành dòng "Tên-header: giá-trị" trong một ô văn bản thô, không ai nói cho
	//      người dùng biết tên header là gì. Composio đưa `x-consumer-api-key`, người ta dán mỗi
	//      cái key vào là hỏng mà không có lỗi gì.
	//   2. Chế độ Sửa có sẵn trong hàm này nhưng KHÔNG nút nào gọi tới: menu "Kết nối lại" của
	//      kết nối tự thêm rơi vào hộp "không có trường key để thay".
	//   3. Lưu xong là đóng, không thử kết nối, nên sai URL/key chỉ lộ ra lúc đang chat.
	// Giờ: dán nguyên cấu hình của nhà cung cấp (URL, JSON mcpServers, lệnh `claude mcp add`,
	// `npx ...`) là tự điền; key nhập theo từng dòng tên + giá trị; lưu xong kiểm tra luôn.
	// Phần đọc cấu hình nằm ở mcp-form-parse.js (thuần, có test node).
	function openMcpForm(node, srv) {
		const P = window.NaotaMcpParse;
		let editingId = srv ? srv.id : '';
		let savedEndpointUrl = srv ? srv.url || '' : '';
		// Kết nối đã chuyển sang OAuth thì Lưu phải GIỮ chế độ đó: gửi auth=header là token thôi
		// được gắn, máy chủ trả 401 và người dùng bị đẩy đi đăng nhập lại vô cớ.
		let inOauth = !!(srv && srv.auth === 'oauth');
		let perform = null; // add mode: what /mcp/probe said about the pasted link
		const eyeButton =
			'<button type="button" class="mcpf-eye" data-eye title="' +
			esc(window.t('cs.mf_show')) +
			'">' +
			ic('eye') +
			'</button>';
		const dongKey = (label, saved) => {
			const phV = saved ? window.t('cs.mf_saved_ph') : window.t('cs.mf_key_val_ph');
			return (
				'<div class="mcpf-dong">' +
				'<input class="js-input mcpf-k" list="mcpfGoiY" autocomplete="off" spellcheck="false" value="' +
				esc(label || '') +
				'" placeholder="' +
				esc(window.t('cs.mf_key_name_ph')) +
				'">' +
				'<span class="mcpf-gt"><input class="js-input mcpf-v" ' +
				SECRET_ATTRS +
				' data-daluu="' +
				(saved ? '1' : '') +
				'" placeholder="' +
				esc(phV) +
				'">' +
				eyeButton +
				'</span>' +
				'<button type="button" class="mcpf-xoa" data-xoa title="' +
				esc(window.t('cs.mf_remove_row')) +
				'">' +
				ic('x') +
				'</button>' +
				'<div class="mcpf-nhac" hidden></div></div>'
			);
		};
		// Add mode: one paste box, a Connect button, the rest folded under one "Advanced". Naota probes
		// the URL first (/mcp/probe, the same probe naota_add_mcp uses) and asks only for what that server needs: nothing,
		// a browser sign-in, or one API key. Edit mode keeps every field open, the owner came to change one of them.
		const proto =
			'<label class="mcpf-nhan" for="mfGiao">' +
			esc(window.t('cs.mf_proto')) +
			'</label>' +
			'<select class="js-input" id="mfGiao"><option value="http">' +
			esc(window.t('cs.mf_proto_http')) +
			'</option><option value="sse">SSE</option></select>';
		const m = connModal(
			pgDau(
				esc(window.t(srv ? 'cs.mf_edit_head' : 'cs.mf_add_head')),
				srv ? pgPhu(srv.label || srv.name, '') : esc(window.t('cs.mf_sub')),
				{ icon: 'plug' },
			) +
				'<div class="pkm-than mcpf">' +
				(srv
					? ''
					: '<div class="mcpf-dan"><label class="mcpf-nhan" for="mfDan">' +
						ic('clipboard-paste') +
						esc(window.t('cs.mf_paste_lbl')) +
						'</label>' +
						'<textarea class="js-input" id="mfDan" rows="3" spellcheck="false" placeholder="' +
						esc(window.t('cs.mf_paste_ph')) +
						'"></textarea>' +
						'<div class="mcpf-dan-kq" id="mfDanKq">' +
						esc(window.t('cs.mf_paste_hint')) +
						'</div></div>' +
						'<div id="mfKeyKhoi" hidden><label class="mcpf-nhan" for="mfApiKey">' +
						esc(window.t('cs.mf_api_key')) +
						'</label>' +
						'<span class="mcpf-gt"><input class="js-input mcpf-v" id="mfApiKey" ' +
						SECRET_ATTRS +
						' placeholder="' +
						esc(window.t('cs.mf_key_val_ph')) +
						'">' +
						eyeButton +
						'</span></div>') +
				'<label class="mcpf-nhan" for="mfTen">' +
				esc(window.t('cs.mf_name')) +
				'</label>' +
				'<input class="js-input" id="mfTen" placeholder="' +
				esc(window.t('cs.mf_name_ph')) +
				'">' +
				(srv
					? ''
					: '<details class="mcpf-nc mcpf-nc-all" id="mfNangCao"><summary>' +
						esc(window.t('cs.mf_adv')) +
						'</summary>') +
				'<div class="mcpf-nhan">' +
				esc(window.t('cs.mf_kind')) +
				'</div>' +
				'<div class="mcpf-kieu" role="tablist">' +
				'<button type="button" data-kieu="url">' +
				ic('link') +
				'<span><b>' +
				esc(window.t('cs.mf_kind_url')) +
				'</b><small>' +
				esc(window.t('cs.mf_kind_url_d')) +
				'</small></span></button>' +
				'<button type="button" data-kieu="stdio">' +
				ic('terminal') +
				'<span><b>' +
				esc(window.t('cs.mf_kind_cmd')) +
				'</b><small>' +
				esc(window.t('cs.mf_kind_cmd_d')) +
				'</small></span></button></div>' +
				'<div id="mfUrlKhoi"><label class="mcpf-nhan" for="mfUrl">' +
				esc(window.t('cs.mf_url')) +
				'</label>' +
				'<input class="js-input" id="mfUrl" inputmode="url" spellcheck="false" placeholder="' +
				esc(window.t('cs.mf_url_ph')) +
				'">' +
				(srv
					? '<details class="mcpf-nc"><summary>' +
						esc(window.t('cs.mf_adv')) +
						'</summary>' +
						proto +
						'</details>'
					: proto) +
				'</div>' +
				'<div id="mfCmdKhoi" hidden><label class="mcpf-nhan" for="mfCmd">' +
				esc(window.t('cs.mf_cmd')) +
				'</label>' +
				'<input class="js-input" id="mfCmd" spellcheck="false" placeholder="' +
				esc(window.t('cs.mf_cmd_ph')) +
				'"></div>' +
				'<div class="mcpf-nhan" id="mfKeyNhan"></div>' +
				'<div class="mcpf-goi-y" id="mfKeyGoiY"></div>' +
				'<div id="mfDongUrl" class="mcpf-ds"></div><div id="mfDongCmd" class="mcpf-ds" hidden></div>' +
				'<button type="button" class="mp-btn mcpf-them" id="mfThemDong">' +
				ic('plus') +
				esc(window.t('cs.mf_add_row')) +
				'</button>' +
				'<datalist id="mcpfGoiY">' +
				(P ? P.HEADER_GOI_Y : []).map((hh) => '<option value="' + esc(hh) + '">').join('') +
				'</datalist>' +
				(srv ? '' : '</details>') +
				'<div id="mfKq"></div>' +
				'</div>',
			0,
			true,
		);
		m.onclick = null; // form có ô đang gõ key: bấm trượt ra nền KHÔNG được đóng mất chữ
		const jumpBox = m.querySelector('.mp-box');
		const $ = (str) => m.querySelector(str);
		const channel = pgChan(
			jumpBox,
			'<span class="mp-note" id="mfErr"></span>' +
				'<button class="mp-btn" data-act="close">' +
				esc(window.t('common.cancel')) +
				'</button>' +
				'<button class="mp-btn primary" id="mfLuu">' +
				esc(window.t(srv ? 'cs.mf_save_test' : 'cs.mf_connect')) +
				'</button>',
		);
		const saveKey = srv ? 'cs.mf_save_test' : 'cs.mf_connect';
		let kieu = 'url';
		// Mỗi kiểu một khung dòng riêng, chỉ ẩn/hiện: đổi qua lại giữa URL và Lệnh không mất chữ đã gõ.
		const box = () => $(kieu === 'url' ? '#mfDongUrl' : '#mfDongCmd');

		function ganDong(pane) {
			pane.querySelectorAll('.mcpf-dong').forEach((data) => {
				data.querySelector('[data-xoa]').onclick = () => {
					data.remove();
					capNhatGoiY();
				};
				data.querySelector('[data-eye]').onclick = () => {
					const value = data.querySelector('.mcpf-v');
					value.dataset.secret = value.dataset.secret === 'shown' ? '' : 'shown';
				};
				const k = data.querySelector('.mcpf-k'),
					v = data.querySelector('.mcpf-v'),
					n = data.querySelector('.mcpf-nhac');
				const soat = () => {
					const thieu = kieu === 'url' && P && P.thieuBearer(k.value, v.value);
					n.hidden = !thieu;
					if (thieu) n.textContent = window.t('cs.mf_bearer_hint');
				};
				k.oninput = soat;
				v.oninput = soat;
			});
		}
		function veDong(limit) {
			box().innerHTML = limit.map((val) => dongKey(val[0], val[1])).join('');
			ganDong(box());
		}
		function docDong() {
			return Array.from(box().querySelectorAll('.mcpf-dong')).map((data) => ({
				k: data.querySelector('.mcpf-k').value.trim(),
				v: data.querySelector('.mcpf-v').value.trim(),
				daLuu: !!data.querySelector('.mcpf-v').dataset.daluu,
			}));
		}
		function capNhatGoiY() {
			const vendor = kieu === 'url' && P ? P.nhaCungCap($('#mfUrl').value.trim()) : null;
			// Khoá dịch viết tường minh cho từng nhà: ghép chuỗi động thì test i18n không soát được.
			const HINT_NCC = { composio: 'cs.mf_hint_composio' };
			$('#mfKeyGoiY').textContent =
				vendor && HINT_NCC[vendor.ten]
					? window.t(HINT_NCC[vendor.ten], { h: vendor.header })
					: window.t(kieu === 'url' ? 'cs.mf_hint_header' : 'cs.mf_hint_env');
		}
		function datKieu(key) {
			kieu = key;
			m.querySelectorAll('[data-kieu]').forEach((btn) =>
				btn.setAttribute('aria-pressed', btn.dataset.kieu === key ? 'true' : 'false'),
			);
			$('#mfUrlKhoi').hidden = key !== 'url';
			$('#mfCmdKhoi').hidden = key !== 'stdio';
			$('#mfDongUrl').hidden = key !== 'url';
			$('#mfDongCmd').hidden = key !== 'stdio';
			if (!box().children.length) veDong([['', false]]);
			$('#mfKeyNhan').textContent = window.t(
				key === 'url' ? 'cs.mf_keys_header' : 'cs.mf_keys_env',
			);
			capNhatGoiY();
		}
		m.querySelectorAll('[data-kieu]').forEach(
			(btn) => (btn.onclick = () => datKieu(btn.dataset.kieu)),
		);
		$('#mfThemDong').onclick = () => {
			box().insertAdjacentHTML('beforeend', dongKey('', false));
			ganDong(box());
			const dataset = box().querySelectorAll('.mcpf-k');
			dataset[dataset.length - 1].focus();
		};
		$('#mfUrl').oninput = () => {
			if (P) $('#mfGiao').value = P.doanTransport($('#mfUrl').value.trim());
			capNhatGoiY();
		};

		// Nạp một bản nháp (từ ô Dán hoặc từ kết nối đang sửa) vào form.
		function fillDraft(data, doneSaveKeys) {
			if (data.name && !$('#mfTen').value.trim()) $('#mfTen').value = data.name;
			const isA = data.transport === 'stdio' ? 'stdio' : 'url';
			datKieu(isA);
			if (isA === 'url') {
				$('#mfUrl').value = data.url || '';
				$('#mfGiao').value = data.transport === 'sse' ? 'sse' : 'http';
			} else
				$('#mfCmd').value = P
					? P.ghepLenh(data.command, data.args)
					: [data.command].concat(data.args || []).join(' ');
			const table = isA === 'url' ? data.headers || {} : data.env || {};
			const limit = Object.keys(table).map((key) => [
				key,
				!!(doneSaveKeys && doneSaveKeys.includes(key)),
			]);
			veDong(limit.length ? limit : [['', false]]);
			// Giá trị có sẵn trong khối dán (vd key đã nằm trong JSON) thì điền luôn.
			box()
				.querySelectorAll('.mcpf-dong')
				.forEach((resp) => {
					const key = resp.querySelector('.mcpf-k').value;
					if (table[key]) resp.querySelector('.mcpf-v').value = table[key];
				});
			capNhatGoiY();
		}

		if (srv) {
			const isA = srv.transport === 'stdio' ? 'stdio' : srv.transport || 'http';
			fillDraft(
				{
					name: srv.label || srv.name,
					transport: isA,
					url: srv.url || '',
					command: srv.command || '',
					args: srv.args || [],
					headers: Object.fromEntries((srv.header_keys || []).map((key) => [key, ''])),
					env: Object.fromEntries((srv.env_keys || []).map((key) => [key, ''])),
				},
				(srv.header_keys || []).concat(srv.env_keys || []),
			);
		} else {
			datKieu('url');
			const paste = $('#mfDan'),
				result = $('#mfDanKq');
			const thuDoc = () => {
				const text = paste.value.trim();
				if (!text) {
					result.className = 'mcpf-dan-kq';
					result.textContent = window.t('cs.mf_paste_hint');
					return;
				}
				const data = P ? P.docCauHinh(text) : null;
				if (!data) {
					result.className = 'mcpf-dan-kq loi';
					result.textContent = window.t('cs.mf_paste_bad');
					return;
				}
				$('#mfTen').value = '';
				fillDraft(data);
				const count = Object.keys(data.transport === 'stdio' ? data.env : data.headers).length;
				perform = null;
				$('#mfKeyKhoi').hidden = true;
				// A bare link with no key in it: ask the server what it needs instead of showing header rows.
				if (data.transport !== 'stdio' && !count && data.url) {
					doThu(data.url);
					return;
				}
				result.className = 'mcpf-dan-kq ok';
				result.textContent = window.t(
					data.transport === 'stdio' ? 'cs.mf_paste_ok_cmd' : 'cs.mf_paste_ok_url',
					{ so: count },
				);
				// Còn ô key trống thì mở Nâng cao và đưa con trỏ tới đó: bước duy nhất người dùng còn phải làm.
				const trong = Array.from(box().querySelectorAll('.mcpf-v')).find((idx) => !idx.value);
				if (trong) {
					$('#mfNangCao').open = true;
					trong.focus();
				}
			};
			// Probe verdict of the pasted link: {kind: open|oauth|key|unknown, name, url}. A new paste drops the old one.
			const doThu = async (href) => {
				const probeTurn = (doThu.n = (doThu.n || 0) + 1);
				result.className = 'mcpf-dan-kq';
				result.textContent = window.t('cs.mf_probing');
				let resp;
				try {
					resp = await postJson('/mcp/probe', { url: href });
				} catch {
					resp = null;
				}
				if (probeTurn !== doThu.n) return;
				perform = Object.assign({ kind: 'unknown', name: '' }, resp || {}, { url: href });
				if (perform.name && !$('#mfTen').value.trim()) $('#mfTen').value = perform.name;
				const KQ = {
					open: 'cs.mf_probe_open',
					oauth: 'cs.mf_probe_oauth',
					key: 'cs.mf_probe_key',
					unknown: 'cs.mf_probe_unknown',
				};
				result.className = 'mcpf-dan-kq' + (perform.kind === 'unknown' ? '' : ' ok');
				result.textContent = window.t(KQ[perform.kind] || KQ.unknown);
				$('#mfKeyKhoi').hidden = perform.kind !== 'key';
				if (perform.kind === 'key') $('#mfApiKey').focus();
			};
			m.querySelector('#mfKeyKhoi [data-eye]').onclick = () => {
				const value = $('#mfApiKey');
				value.dataset.secret = value.dataset.secret === 'shown' ? '' : 'shown';
			};
			paste.oninput = () => {
				clearTimeout(paste._t);
				paste._t = setTimeout(thuDoc, 250);
			};
		}

		function baoKq(color, tieu, text) {
			$('#mfKq').innerHTML =
				'<div class="pkm-canh ' +
				color +
				'"><div class="pkm-canh-tieu">' +
				ic(color === 'tin' ? 'circle-check' : 'triangle-alert') +
				esc(tieu) +
				'</div>' +
				(text ? '<div>' + esc(text) + '</div>' : '') +
				'</div>';
			$('#mfKq').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
		}

		// Browser sign-in (MCP OAuth) for the connection being saved; `w` is the tab opened inside the click, or null.
		async function startOAuthSignIn(ww) {
			const syncAuth = async () => {
				try {
					const payload = await (await fetch('/mcp/list')).json();
					const active = (payload.servers || []).find((col) => col.id === editingId);
					if (active) inOauth = active.auth === 'oauth';
				} catch {
					/* keep the last known state until the connection can be read */
				}
			};
			try {
				const changed = await postJson('/mcp/update', { id: editingId, auth: 'oauth' });
				if (!changed || changed.ok === false) {
					throw new Error((changed && changed.error) || window.t('cs.cn_error_low'));
				}
				inOauth = true;
				const resp = await postJson('/connect/oauth/start', { id: editingId });
				if (!resp || resp.ok === false) {
					// A failed start may restore header auth, or retain OAuth when a token already
					// exists. Follow the server's resulting state before the user saves again.
					if (resp && resp.auth) inOauth = resp.auth === 'oauth';
					else await syncAuth();
					if (ww) ww.close();
					baoKq(
						'do',
						window.t('cs.cn_signin_fail'),
						(resp && resp.error) || window.t('cs.cn_error_low'),
					);
					return;
				}
				if (ww) ww.location = resp.url;
				else window.open(resp.url, '_blank');
				if (openOauthPaste(node, resp)) return;
				baoKq('tin', window.t('cs.cn_oauth_after'), '');
				// Quay lại tab này sau khi đăng nhập xong thì tự kiểm tra lại, khỏi bắt bấm Lưu lần nữa.
				window.addEventListener(
					'focus',
					async () => {
						let later;
						try {
							later = await postJson('/connect/test', { id: editingId });
						} catch {
							later = null;
						}
						if (later && later.ok) {
							baoKq('tin', window.t('cs.mf_ok', { so: later.tools || 0 }), '');
							channel.querySelector('#mfLuu').textContent = window.t('common.close');
							channel.querySelector('#mfLuu').onclick = () => {
								closeConnModal();
								renderConnect(node);
							};
						}
					},
					{ once: true },
				);
			} catch (err) {
				await syncAuth();
				if (ww) ww.close();
				baoKq('do', window.t('cs.cn_signin_fail'), String(err));
			}
		}

		const save = $('#mfLuu'),
			fault = $('#mfErr');
		// The probe verdict drives the Connect button only while the owner left Advanced alone and the link is unchanged.
		const followProbe = () =>
			!srv &&
			perform &&
			!($('#mfNangCao') && $('#mfNangCao').open) &&
			kieu === 'url' &&
			$('#mfUrl').value.trim() === perform.url;
		save.onclick = async () => {
			fault.textContent = '';
			$('#mfKq').innerHTML = '';
			if (!editingId && !$('#mfTen').value.trim()) {
				let autoTitle = (perform && perform.name) || '';
				if (!autoTitle && kieu === 'url') {
					try {
						autoTitle = new URL($('#mfUrl').value.trim()).hostname.replace(/^(www|mcp|api)\./, '');
					} catch {
						/* typed link is checked below */
					}
				}
				if (autoTitle) $('#mfTen').value = autoTitle;
			}
			const label = $('#mfTen').value.trim();
			if (!label) {
				fault.textContent = window.t('cs.cn_mcp_need_name');
				$('#mfTen').focus();
				return;
			}
			if (inOauth && kieu !== 'url') {
				fault.textContent = window.t('cs.mf_oauth_origin_locked');
				return;
			}
			const content = { name: label, transport: kieu === 'url' ? $('#mfGiao').value : 'stdio' };
			const line = docDong().filter((val) => val.k);
			const table = {};
			for (const val of line) {
				if (!val.v && !val.daLuu) {
					fault.textContent = window.t('cs.mf_need_val', { k: val.k });
					return;
				}
				table[val.k] = val.v; // rỗng + đã lưu = giữ giá trị cũ (server bỏ qua giá trị rỗng)
			}
			if (followProbe() && perform.kind === 'key') {
				const apiKey = $('#mfApiKey')
					.value.trim()
					.replace(/^bearer\s+/i, '');
				if (!apiKey) {
					fault.textContent = window.t('cs.mf_need_key');
					$('#mfApiKey').focus();
					return;
				}
				table.Authorization = 'Bearer ' + apiKey;
			}
			if (kieu === 'url') {
				content.url = $('#mfUrl').value.trim();
				if (!/^https?:\/\//i.test(content.url)) {
					fault.textContent = window.t('cs.mf_need_url');
					$('#mfUrl').focus();
					return;
				}
				// Existing OAuth credentials must stay on their original server origin.
				if (inOauth) {
					let sameOrigin = false;
					try {
						const currentEndpoint = new URL(savedEndpointUrl);
						const newEndpoint = new URL(content.url);
						sameOrigin =
							currentEndpoint.origin === newEndpoint.origin &&
							!newEndpoint.username &&
							!newEndpoint.password;
					} catch {
						/* Invalid endpoints are rejected before any update. */
					}
					if (!sameOrigin) {
						fault.textContent = window.t('cs.mf_oauth_origin_locked');
						$('#mfUrl').focus();
						return;
					}
				}
				content.auth = inOauth ? 'oauth' : 'header';
				content.headers = table;
				if (editingId) content.env = {};
			} else {
				const token = P
					? P.tachLenh($('#mfCmd').value)
					: $('#mfCmd').value.trim().split(/\s+/).filter(Boolean);
				if (!token.length) {
					fault.textContent = window.t('cs.mf_need_cmd');
					$('#mfCmd').focus();
					return;
				}
				content.command = token[0];
				content.args = token.slice(1);
				content.auth = 'env';
				content.env = table;
				content.url = '';
				if (editingId) content.headers = {};
			}
			// Sign-in server: open the tab NOW, still inside the click with no await before it (a tab opened after an
			// await is blocked as a popup). Every check above has passed, so the tab is never left blank by a typo.
			const loginTab =
				followProbe() && perform.kind === 'oauth' ? window.open('', '_blank') || 'blocked' : null;
			save.disabled = true;
			save.textContent = window.t('settings.saving');
			let resp;
			if (editingId) {
				content.id = editingId;
				content.prune = true;
				resp = await postJson('/mcp/update', content);
			} else {
				resp = await postJson('/mcp/add', content);
				// Lưu được thì từ đây form là form SỬA của kết nối vừa tạo: bấm Lưu lần nữa sau khi
				// chữa key không được đẻ ra một bản trùng.
				if (resp && resp.ok && resp.id) {
					editingId = resp.id;
					box()
						.querySelectorAll('.mcpf-v')
						.forEach((idx) => {
							if (idx.value) {
								idx.dataset.daluu = '1';
							}
						});
				}
			}
			if (!resp || !resp.ok) {
				if (loginTab && loginTab !== 'blocked') loginTab.close();
				save.disabled = false;
				save.textContent = window.t(saveKey);
				fault.textContent = (resp && resp.error) || window.t('app.err_cap');
				return;
			}
			savedEndpointUrl = content.url || '';
			if (loginTab) {
				// The probe already saw the 401 and the sign-in metadata: no test, no red "could not connect", straight in.
				save.disabled = false;
				save.textContent = window.t(saveKey);
				await startOAuthSignIn(loginTab === 'blocked' ? null : loginTab);
				return;
			}
			save.textContent = window.t('cs.cn_testing');
			let tm;
			try {
				tm = await postJson('/connect/test', { id: editingId });
			} catch (err) {
				tm = { ok: false, error: String(err) };
			}
			try {
				await postJson('/connect/health/check', { id: editingId });
			} catch {
				/* chỉ để đèn đổi màu */
			}
			save.disabled = false;
			save.textContent = window.t(saveKey);
			if (tm && tm.ok) {
				baoKq('tin', window.t('cs.mf_ok', { so: tm.tools || 0 }), '');
				channel.querySelector('#mfLuu').textContent = window.t('common.close');
				channel.querySelector('#mfLuu').onclick = () => {
					closeConnModal();
					renderConnect(node);
				};
				return;
			}
			// Server trả 401 = đòi đăng nhập OAuth (chuẩn MCP Authorization, như Claude/ChatGPT tự làm).
			// Form này mặc định auth=header nên trước đây không có đường nào mở trang đăng nhập.
			const canOauth = kieu === 'url' && /\b401\b|unauthori[sz]ed/i.test((tm && tm.error) || '');
			baoKq(
				'do',
				window.t('cs.mf_fail_head'),
				((tm && tm.error) || '') +
					' ' +
					window.t(canOauth ? 'cs.mf_oauth_hint' : 'cs.mf_fail_tail'),
			);
			if (canOauth) {
				const obs = document.createElement('button');
				obs.type = 'button';
				obs.className = 'mp-btn primary';
				obs.style.marginTop = '8px';
				obs.innerHTML = ic('external-link') + esc(window.t('cs.mf_oauth_btn'));
				obs.onclick = async () => {
					// Mở tab NGAY trong cú bấm: mở sau await là trình duyệt chặn popup.
					const ww = window.open('', '_blank');
					obs.disabled = true;
					try {
						await startOAuthSignIn(ww);
					} finally {
						obs.disabled = false;
					}
				};
				$('#mfKq .pkm-canh').appendChild(obs);
			}
			channel.querySelector('[data-act="close"]').textContent = window.t('common.close');
			channel.querySelector('[data-act="close"]').onclick = () => {
				closeConnModal();
				renderConnect(node);
			};
		};
		setTimeout(() => {
			const file = $('#mfDan') || $('#mfTen');
			if (file) file.focus();
		}, 50);
	}

	// ---- Trang Kênh Admin: mỗi kênh một tab ----
	// Kênh ADMIN là đường CHỦ nói chuyện với Naota qua app chat, đủ quyền như dashboard. Bot trả lời
	// KHÁCH nằm ở trang Chatbot, và tên trang nói rõ điều đó vì hai thứ từng bị nhầm.
	// Mỗi tab cùng một khuôn, và khuôn đó sửa đúng chỗ người dùng vấp ở bản cũ:
	//   - Đầu tab là CÔNG TẮC Bật/Tắt có tác dụng ngay. Bản cũ là một ô checkbox phải nhớ bấm Lưu
	//     mới ăn, trong khi nút bên dưới lại ghi "Lưu & bật": bỏ tích rồi bấm "Lưu & bật" thì kênh
	//     TẮT. Hai điều khiển nói hai ý ngược nhau.
	//   - Trạng thái (nhãn màu + một câu nói việc cần làm tiếp) đứng ngay dưới tên kênh, không nằm
	//     lọt thỏm dưới hai nút như trước.
	//   - Hai bước đánh số: 1. Kết nối, 2. Ai được dùng. Nút Lưu ở CUỐI, ghi đúng việc nó làm
	//     ("Lưu và bật kênh" khi đang tắt, "Lưu thay đổi" khi đang chạy).
	// Một cột, nút xuống cuối: trang cài đặt phải đọc được trên điện thoại.
	const ADMIN_CH = [
		{
			key: 'telegram',
			set: 'telegram',
			api: '/telegram',
			title: 'Telegram',
			fields: [['token', true, '123456:ABC...']],
			allowKey: 'chat_id',
			openAllow: true,
		},
		{
			key: 'zalo',
			set: 'zalo_bot',
			api: '/zalo-bot',
			title: 'Zalo',
			fields: [['token', true, '123456789:abc-xyz']],
			allowKey: 'chat_id',
			queue: true,
		},
		{
			key: 'lark',
			set: 'lark',
			api: '/lark',
			title: 'Lark / Feishu',
			tab: 'Lark',
			guide: 'lark',
			fields: [
				['domain', 'select', ['lark', 'feishu']],
				['app_id', false, 'cli_a1b2c3...'],
				['app_secret', true, ''],
			],
			allowKey: 'allow',
			queue: true,
		},
		{
			key: 'discord',
			set: 'discord',
			api: '/discord',
			title: 'Discord',
			guide: 'discord',
			fields: [['bot_token', true, 'MTIz...']],
			allowKey: 'allow',
			queue: true,
		},
		{
			key: 'slack',
			set: 'slack',
			api: '/slack',
			title: 'Slack',
			guide: 'slack',
			fields: [
				['bot_token', true, 'xoxb-...'],
				['app_token', true, 'xapp-...'],
			],
			allowKey: 'allow',
			queue: true,
		},
		{
			key: 'whatsapp',
			set: 'whatsapp',
			api: '/whatsapp',
			title: 'WhatsApp',
			guide: 'whatsapp',
			fields: [
				['phone_number_id', false, '123456789012345'],
				['access_token', true, 'EAA...'],
				['app_secret', true, ''],
			],
			allowKey: 'allow',
			queue: true,
			webhook: true,
		},
	];
	const DOC_GUIDE = {
		slack: '29-slack-whatsapp.md',
		whatsapp: '29-slack-whatsapp.md',
		discord: '30-discord-lark.md',
		lark: '30-discord-lark.md',
	};
	const docGuideUrl = (key) =>
		'https://github.com/vuongtex/naota/blob/main/docs/' +
		(window.NaotaI18n && window.NaotaI18n.lang() === 'vi' ? '' : 'en/') +
		DOC_GUIDE[key];
	const ACH_TAB_KEY = 'naota.adminChannelTab';
	const ACH_PILL = {
		setup: 'ach.pill_setup',
		off: 'ach.pill_off',
		run: 'ach.pill_run',
		start: 'ach.pill_start',
		err: 'ach.pill_err',
		stop: 'ach.pill_stop',
	};

	function achState(spec, data) {
		data = data || {};
		const configured =
			spec.key === 'telegram' || spec.key === 'zalo' ? !!data.token_set : !!data.configured;
		let st = 'stop';
		if (!configured) st = 'setup';
		else if (!data.enabled) st = 'off';
		else if (data.status === 'polling') st = 'run';
		else if (data.status === 'starting') st = 'start';
		else if (data.status === 'error' || data.status === 'conflict') st = 'err';
		return {
			state: st,
			configured,
			on: !!data.enabled,
			ids: data.chat_ids || data.allow_ids || [],
			d: data,
		};
	}

	function achLine(spec, stat) {
		const data = stat.d;
		const tr = (key, entry) => esc(window.t(key, entry));
		let ln;
		if (stat.state === 'setup')
			ln = ic('circle', { cls: 'ic-dim' }) + ' ' + tr('ach.st_setup_line');
		else if (stat.state === 'off')
			ln = ic('circle', { cls: 'ic-dim' }) + ' ' + tr('ach.st_off_line');
		else if (stat.state === 'start')
			ln = ic('loader', { cls: 'ic-spin' }) + ' ' + tr('cs.ch_st_starting');
		else if (stat.state === 'err') {
			ln =
				WARN_ICON +
				' ' +
				(data.status === 'conflict'
					? '409: ' +
						esc(data.last_error || window.t('cs.ch_tg_st_conflict')) +
						' ' +
						tr('cs.ch_tg_st_conflict2')
					: tr('cs.ch_st_boterr') + ' ' + esc(data.last_error || ''));
		} else if (stat.state === 'run') {
			const num = stat.ids.length;
			const person = num
				? tr('cs.ch_n_ids', { count: num })
				: spec.openAllow
					? '<b>' + tr('cs.ch_st_everyone') + '</b>'
					: tr('cs.ch_zl_st_noallow');
			ln =
				ic('circle', { cls: 'ic-fill ic-ok' }) +
				' ' +
				tr('ach.st_run_line') +
				(data.bot_name ? ' (' + esc(data.bot_name) + ')' : '') +
				' - ' +
				person +
				'.';
		} else ln = ic('circle', { cls: 'ic-dim' }) + ' ' + tr('cs.ch_st_stopped');
		if (data.loi_danh_tinh && data.loi_danh_tinh !== data.last_error)
			ln += '<br>' + WARN_ICON + ' ' + esc(data.loi_danh_tinh);
		else if (stat.state !== 'err' && data.last_error && stat.on)
			ln += '<br>' + WARN_ICON + ' ' + esc(data.last_error);
		return ln;
	}

	async function achFetch(spec) {
		try {
			return await (await fetch(spec.api + '/status')).json();
		} catch {
			return null;
		}
	}

	async function renderChannels(el) {
		el.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const [s, ...stats] = await Promise.all([freshSettings(), ...ADMIN_CH.map(achFetch)]);
		const state = {};
		ADMIN_CH.forEach((spec, idx) => {
			state[spec.key] = achState(spec, stats[idx]);
		});
		let cur = '';
		try {
			cur = localStorage.getItem(ACH_TAB_KEY) || '';
		} catch {}
		if (!ADMIN_CH.some((col) => col.key === cur)) {
			const isLive = ADMIN_CH.find((col) => ['run', 'err', 'start'].includes(state[col.key].state));
			cur = isLive ? isLive.key : 'telegram';
		}
		el.innerHTML = `
      <div class="ach"> <div class="ach-intro">${infoPair(`${esc(window.t('ach.intro'))} <a href="#" data-ach-go="chatbots">${esc(window.t('ach.intro_link'))} →</a>`)}</div>
        <div class="ach-tabs" role="tablist" aria-label="${esc(t('page.channels.title'))}">
          ${ADMIN_CH.map(
						(
							col,
						) => `<button type="button" role="tab" id="ach-tab-${col.key}" data-ach-tab="${col.key}"
            aria-controls="ach-panel" aria-selected="${col.key === cur}" tabindex="${col.key === cur ? 0 : -1}">
            ${Icons.kenh(col.key, { size: '18px' })}<span>${esc(col.tab || col.title)}</span><i class="ach-dot st-${state[col.key].state}" aria-hidden="true"></i></button>`,
					).join('')}
        </div> <section id="ach-panel" class="ach-panel" role="tabpanel" tabindex="0"></section> <div class="ach-opt"><label for="achTrace"><input type="checkbox" id="achTrace"${(s.chat || {}).tool_trace === true ? ' checked' : ''}> ${esc(t('ach.tool_trace'))}</label>${infoBtn()}</div>
        ${infoBody(esc(t('ach.tool_trace_h')))}
      </div>`;
		el.querySelector('#achTrace').onchange = async (ev) => {
			const col = ev.target,
				good = (await saveSetting('chat', { tool_trace: col.checked })).ok;
			if (!good) col.checked = !col.checked;
			toast(t(good ? 'ach.tool_trace_saved' : 'ach.tool_trace_fail'), !good);
		};
		const run = el.querySelector('[data-ach-go]');
		if (run)
			run.onclick = (ev) => {
				ev.preventDefault();
				navigateTo('chatbots');
			};
		const keyList = ADMIN_CH.map((col) => col.key);
		const panel = el.querySelector('#ach-panel');
		const select = (k, focus) => {
			cur = k;
			try {
				localStorage.setItem(ACH_TAB_KEY, k);
			} catch {}
			el.querySelectorAll('[data-ach-tab]').forEach((b) => {
				const enabled = b.dataset.achTab === k;
				b.setAttribute('aria-selected', String(enabled));
				b.tabIndex = enabled ? 0 : -1;
				if (enabled && focus) {
					b.focus({ preventScroll: true });
					b.scrollIntoView({ block: 'nearest', inline: 'nearest' });
				}
				if (enabled && !focus) {
					const bar = b.parentElement;
					const reveal = () => {
						if (!bar.clientWidth) return false;
						const disabled = b.getBoundingClientRect().left - bar.getBoundingClientRect().left;
						if (disabled < 0 || disabled + b.offsetWidth > bar.clientWidth)
							bar.scrollLeft += disabled - 12;
						return true;
					};
					if (!reveal() && window.ResizeObserver) {
						const readOnly = new ResizeObserver(() => {
							if (reveal()) readOnly.disconnect();
						});
						readOnly.observe(bar);
					}
				}
			});
			panel.setAttribute('aria-labelledby', 'ach-tab-' + k);
			achPanel(
				panel,
				ADMIN_CH.find((col) => col.key === k),
				s,
				state,
				el,
			);
		};
		el.querySelectorAll('[data-ach-tab]').forEach((button) => {
			button.onclick = () => select(button.dataset.achTab, true);
			button.onkeydown = (ev) => {
				const idx = keyList.indexOf(button.dataset.achTab);
				const following =
					ev.key === 'ArrowRight'
						? (idx + 1) % keyList.length
						: ev.key === 'ArrowLeft'
							? (idx + keyList.length - 1) % keyList.length
							: ev.key === 'Home'
								? 0
								: ev.key === 'End'
									? keyList.length - 1
									: -1;
				if (following >= 0) {
					ev.preventDefault();
					select(keyList[following], true);
				}
			};
		});
		select(cur, false);
	}

	function achPanel(pane, def, str, stateMap, root) {
		const c = str[def.set] || {};
		const stat = stateMap[def.key];
		const id = (file) => `ach_${def.key}_${file}`;
		const tr = (key, entry) => esc(window.t(key, entry));
		const lbl = (file) => window.t(`ach.${def.key}_${file}`);
		const inputs = def.fields
			.map(([file, type, placeholder]) => {
				if (type === 'select') {
					const val = c[file] || placeholder[0];
					return `<label class="js-lbl" for="${id(file)}">${esc(lbl(file))}</label>
          <select class="js-input" id="${id(file)}">${placeholder.map((opt) => `<option value="${opt}" ${opt === val ? 'selected' : ''}>${esc(window.t(`ach.${def.key}_${file}_${opt}`))}</option>`).join('')}</select>`;
				}
				const hiddenVal = type === true;
				const isSet = hiddenVal && !!(c[file + '_set'] || (file === 'token' && c.token_set));
				const value = hiddenVal ? '' : esc(c[file] || '');
				const pholder = esc(isSet ? window.t('ach.secret_keep') : placeholder);
				return `<label class="js-lbl" for="${id(file)}">${esc(lbl(file))}${isSet ? ' <span class="ach-saved">' + ic('check') + ' ' + tr('ach.saved_badge') + '</span>' : ''}</label>
        <input class="js-input" id="${id(file)}" ${hiddenVal ? SECRET_ATTRS : 'type="text" autocomplete="off" spellcheck="false"'} value="${value}" placeholder="${pholder}">`;
			})
			.join('');
		const guideLink = DOC_GUIDE[def.guide]
			? ` <a href="${docGuideUrl(def.guide)}" target="_blank" rel="noopener">${tr('cs.oc_guide_link')} ↗</a>`
			: '';
		const allowVal = def.allowKey === 'chat_id' ? c.chat_id || '' : c.allow || '';
		pane.innerHTML = `
      <div class="ach-card"> <div class="ach-head"> <div class="ach-name">${Icons.kenh(def.key, { size: '26px' })}<b>${esc(def.title)}</b>${infoBtn()}
            <span class="ach-pill st-${stat.state}" id="${id('pill')}">${esc(window.t(ACH_PILL[stat.state]))}</span></div>
          <label class="ach-switch" title="${tr('ach.switch_title')}">
            <input type="checkbox" role="switch" id="${id('on')}" ${stat.on ? 'checked' : ''}>
            <span class="ach-track" aria-hidden="true"></span> <span class="ach-sw-lbl">${tr('ach.switch_label')}</span>
          </label> </div> <div class="ach-status" id="${id('status')}" role="status">${achLine(def, stat)}</div>
        ${infoBody(tr(`ach.${def.key}_intro`))}

        <div class="ach-step"> <h4><span class="ach-num">1</span>${tr('ach.step_connect')}${infoBtn()}</h4>
          ${infoBody(tr(`ach.${def.key}_guide`) + guideLink)} ${inputs}
          ${def.webhook ? `<div class="ach-hook" id="${id('hook')}"></div>` : ''}
        </div>

        <div class="ach-step"> <h4><span class="ach-num">2</span>${tr('ach.step_who')}${infoBtn()}</h4>
          ${infoBody(tr(`ach.${def.key}_who`))} <label class="js-lbl" for="${id('allow')}">${esc(lbl('allow'))}</label>
          <input class="js-input" id="${id('allow')}" value="${esc(allowVal)}" placeholder="${esc(window.t(`ach.${def.key}_allow_ph`))}" autocomplete="off" spellcheck="false">
          ${
						def.key === 'telegram'
							? `<label class="js-lbl" for="${id('owner')}">${tr('ach.telegram_owner')}${infoBtn()}</label>
          <select class="js-input" id="${id('owner')}">${['']
						.concat(
							String(allowVal || '')
								.split(/[\s,]+/)
								.filter(Boolean),
						)
						.map(
							(value) =>
								`<option value="${esc(value)}" ${value === (c.owner_chat_id || '') ? 'selected' : ''}>${esc(value || window.t('ach.telegram_owner_auto'))}</option>`,
						)
						.join('')}</select>
          ${infoBody(tr('ach.telegram_owner_hint'))}`
							: ''
					}
          <div id="${id('cho')}"></div>
        </div>

        <div class="ach-actions"> <button class="gcard-btn ghost" id="${id('test')}">${tr('cs.ch_send_test')}</button>
          <button class="gcard-btn ach-primary" id="${id('save')}">${tr(stat.on ? 'ach.save_on' : 'ach.save_off')}</button>
        </div> <div class="ach-msg" id="${id('msg')}" role="status"></div>
      </div>`;

		const $id = (file) => document.getElementById(id(file));
		const msg = $id('msg');
		const sw = $id('on');

		function paint(newState) {
			stateMap[def.key] = newState;
			const chip = $id('pill');
			if (!chip) return; // đã sang tab khác
			chip.className = 'ach-pill st-' + newState.state;
			chip.textContent = window.t(ACH_PILL[newState.state]);
			$id('status').innerHTML = achLine(def, newState);
			sw.checked = newState.on;
			$id('save').textContent = window.t(newState.on ? 'ach.save_on' : 'ach.save_off');
			const probe = $id('test');
			probe.disabled = newState.state !== 'run';
			probe.title = probe.disabled ? window.t('ach.test_need_run') : '';
			const bullet = root.querySelector(`#ach-tab-${def.key} .ach-dot`);
			if (bullet) bullet.className = 'ach-dot st-' + newState.state;
			const wait = $id('cho');
			const query = (def.queue && newState.d.cho) || [];
			wait.innerHTML = query.length
				? '<div class="ach-queue"><b>' +
					tr('cs.ch_zl_wait_head') +
					'</b>' +
					query
						.map(
							(grp) => `<div class="zl-cho" data-cid="${esc(grp.chat_id)}">
              <div><b>${esc(grp.ten || grp.chat_id)}</b> <span class="dim">${tr('cs.ch_zl_code')} ${esc(grp.ma)}</span></div>
              <div class="dim">${tr('cs.ch_zl_sent_n', { count: Number(grp.lan) || 1 })} ${tr('cs.ch_zl_verify')}</div>
              <div class="js-actions"><button class="gcard-btn zl-ok">${tr('cs.ch_zl_allow')}</button><button class="gcard-btn ghost zl-bo">${tr('cs.ch_zl_skip')}</button></div>
            </div>`,
						)
						.join('') +
					'</div>'
				: '';
			wait.querySelectorAll('.zl-cho').forEach((count) => {
				const cid = count.dataset.cid;
				const send = async (enabled) => {
					const file = new FormData();
					file.append('chat_id', cid);
					file.append('on', enabled ? '1' : '0');
					try {
						await fetch(def.api + '/allow', { method: 'POST', body: file });
					} catch {}
					const input = $id('allow');
					if (enabled && input) input.value = input.value ? input.value + ', ' + cid : cid;
					refresh();
				};
				count.querySelector('.zl-ok').onclick = () => send(true);
				count.querySelector('.zl-bo').onclick = () => send(false);
			});
			const hook = $id('hook');
			const data = newState.d;
			if (hook && data.webhook_url) {
				hook.innerHTML =
					`<b>${tr('cs.oc_wa_hook_url')}</b> <code>${esc(data.webhook_url)}</code><br>` +
					`<b>${tr('cs.oc_wa_hook_token')}</b> <code>${esc(data.verify_token || '')}</code><br>` +
					tr('cs.oc_wa_hook_field') +
					(data.https ? '' : '<br>' + WARN_ICON + ' ' + tr('cs.oc_wa_need_https'));
			}
		}

		async function refresh() {
			const data = await achFetch(def);
			if (!data) return;
			const newState = achState(def, data);
			paint(newState);
			if (msg.dataset.cho === '1' && newState.state !== 'start') {
				msg.textContent = '';
				msg.dataset.cho = '';
			}
		}
		paint(stat);

		function collect() {
			const payload = {};
			def.fields.forEach(([file, type]) => {
				const val = $id(file).value.trim();
				if (val || type !== true) payload[file] = val;
			});
			payload[def.allowKey] = $id('allow').value.trim();
			// the owner's own Telegram chat, where reports without a chat of their own go.
			if (def.key === 'telegram' && $id('owner')) payload.owner_chat_id = $id('owner').value.trim();
			return payload;
		}
		function missingField(payload) {
			for (const [file, type] of def.fields) {
				if (type === 'select') continue;
				const stored = type === true && !!(c[file + '_set'] || (file === 'token' && c.token_set));
				if (!payload[file] && !stored && !(type === false && c[file])) return file;
			}
			return '';
		}

		$id('save').onclick = async () => {
			const payload = collect();
			const missing = missingField(payload);
			if (missing) {
				msg.innerHTML = WARN_ICON + ' ' + tr('ach.need_field', { field: lbl(missing) });
				$id(missing).focus();
				return;
			}
			payload.enabled = true;
			msg.textContent = window.t('settings.saving');
			const resp = await saveSetting(def.set, payload);
			if (!resp.ok) {
				msg.innerHTML = WARN_ICON + ' ' + tr('cs.ch_save_err');
				return;
			}
			def.fields.forEach(([file, type]) => {
				if (type === true && payload[file]) {
					c[file + '_set'] = true;
					if (file === 'token') c.token_set = true;
					$id(file).value = '';
					$id(file).placeholder = window.t('ach.secret_keep');
				}
			});
			msg.innerHTML = OK_ICON + ' ' + tr('cs.ch_saved_starting');
			msg.dataset.cho = '1';
			paint(
				achState(
					def,
					Object.assign({}, stateMap[def.key].d, {
						enabled: true,
						status: 'starting',
						token_set: true,
						configured: true,
					}),
				),
			);
			setTimeout(refresh, 1800);
			setTimeout(refresh, 5000);
		};

		sw.onchange = async () => {
			const wanted = sw.checked;
			if (wanted && !stateMap[def.key].configured) {
				sw.checked = false;
				msg.innerHTML = WARN_ICON + ' ' + tr('ach.need_connect_first');
				const initial = def.fields.find(([, key]) => key !== 'select');
				if (initial) $id(initial[0]).focus();
				return;
			}
			sw.disabled = true;
			msg.textContent = window.t('settings.saving');
			const resp = await saveSetting(def.set, { enabled: wanted });
			sw.disabled = false;
			if (!resp.ok) {
				sw.checked = !wanted;
				msg.innerHTML = WARN_ICON + ' ' + tr('cs.ch_save_err');
				return;
			}
			msg.innerHTML = OK_ICON + ' ' + tr(wanted ? 'ach.turned_on' : 'ach.turned_off');
			msg.dataset.cho = wanted ? '1' : '';
			paint(
				achState(
					def,
					Object.assign({}, stateMap[def.key].d, {
						enabled: wanted,
						status: wanted ? 'starting' : 'stopped',
					}),
				),
			);
			setTimeout(refresh, 1800);
		};

		$id('test').onclick = async () => {
			msg.textContent = window.t('cs.ch_sending_test');
			try {
				const resp = await (await fetch(def.api + '/test', { method: 'POST' })).json();
				msg.innerHTML = resp.ok
					? resp.total > 1
						? `${OK_ICON} ${tr('cs.ch_test_sent_n', { sent: Number(resp.sent) || 0, tong: Number(resp.total) || 0 })}` +
							(resp.error ? ' ' + tr('app.err_cap') + ': ' + esc(resp.error) : '')
						: OK_ICON + ' ' + tr('cs.ch_test_sent')
					: Icons.warn(resp.error || window.t('cs.ch_no_bot_cfg'));
			} catch {
				msg.innerHTML = WARN_ICON + ' ' + tr('cs.ch_net_err');
			}
		};
	}

	async function renderForgot(pane) {
		if (!pane) return;
		let hh = {};
		try {
			hh = await (await fetch('/auth/reset-help')).json();
		} catch {
			hh = {};
		}
		if (!document.body.contains(pane)) return;
		const text = t('cs.ac_forgot');
		const fileItem = hh.file || '';
		const JSONX = window.NaotaInfo || {
			pair: (markup) => '<div class="info-body">' + markup + '</div>',
		};
		const li = (key, entry) => '<li>' + esc(t(key, entry)) + '</li>';
		if (hh.can_open) {
			pane.innerHTML =
				`<div class="ac-forgot-row"><button type="button" class="ac-forgot-btn" id="acForgotOpen">${ic('folder-open')}<span>${esc(text)}</span></button>${infoBtn()}</div>` +
				infoBody(
					'<ol class="ac-forgot-steps">' +
						li('cs.ac_forgot_desk1', { file: fileItem }) +
						li('cs.ac_forgot_desk2') +
						li('cs.ac_forgot_desk3') +
						'</ol>',
				) +
				'<div class="gcard-meta" id="acForgotStatus" role="status"></div>';
			const stat = document.getElementById('acForgotStatus');
			document.getElementById('acForgotOpen').onclick = async () => {
				stat.textContent = t('common.loading');
				try {
					const resp = await (await fetch('/auth/reset-help/open', { method: 'POST' })).json();
					stat.innerHTML = resp.ok
						? OK_ICON + ' ' + esc(t('cs.ac_forgot_opened', { file: resp.file || fileItem }))
						: Icons.warn(resp.error || t('cs.ac_err_dot'));
				} catch {
					stat.innerHTML = WARN_ICON + ' ' + esc(t('cs.ch_net_err'));
				}
			};
			return;
		}
		const steps =
			hh.kind === 'docker'
				? JSONX.pair(
						'<ol class="ac-forgot-steps">' +
							li('cs.ac_forgot_docker1') +
							li('cs.ac_forgot_docker2') +
							li('cs.ac_forgot_docker3') +
							'</ol>',
						text,
					)
				: hh.kind === 'linux'
					? JSONX.pair(
							'<ol class="ac-forgot-steps">' +
								li('cs.ac_forgot_linux1') +
								li('cs.ac_forgot_linux2') +
								li('cs.ac_forgot_linux3') +
								'</ol>',
							text,
						)
					: JSONX.pair(
							'<ol class="ac-forgot-steps">' +
								li('cs.ac_forgot_far1', { file: fileItem }) +
								li('cs.ac_forgot_desk2') +
								li('cs.ac_forgot_desk3') +
								'</ol>',
							text,
						);
		pane.innerHTML = '<div class="ac-forgot-row">' + steps + '</div>';
	}

	async function renderAccount(node) {
		node.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const str = await freshSettings();
		const login = str.auth || {};
		// Security has its own tab: account state, 2FA, devices signed in, sign-in history.
		let accountTab = 'account';
		try {
			if (localStorage.getItem(AC_TAB_KEY) === 'security') accountTab = 'security';
		} catch {}
		node.innerHTML = `
      <div class="ach ac-page"> <div class="ach-tabs tabs-top" role="tablist" aria-label="${esc(t('page.account.label'))}">
        <button type="button" role="tab" data-ac-tab="account" aria-controls="acPanelAccount" aria-selected="${accountTab === 'account'}" tabindex="${accountTab === 'account' ? 0 : -1}">${ic('user')}<span>${esc(t('sec.tab_account'))}</span></button>
        <button type="button" role="tab" data-ac-tab="security" aria-controls="acPanelSecurity" aria-selected="${accountTab === 'security'}" tabindex="${accountTab === 'security' ? 0 : -1}">${ic('shield')}<span>${esc(t('sec.tab_security'))}</span><i class="ach-dot" id="secTabDot" aria-hidden="true"></i></button>
      </div> <div id="acPanelAccount" role="tabpanel" ${accountTab === 'account' ? '' : 'hidden'}>
      <div class="cview-section"> <h3>${esc(window.t('cs.ac_ws_head'))}</h3>
        <div class="gcard" style="max-width:560px"> <label class="js-lbl">${esc(window.t('cs.ac_ws_name'))}</label>
          <input class="js-input" id="acWs" value="${esc(str.workspace_name || 'NAOTA')}">
          <button class="gcard-btn" id="acWsSave">${esc(window.t('common.save'))}</button>
          <div class="gcard-meta" id="acWsStatus"></div> </div> </div> <div class="cview-section"> <h3>${esc(window.t('cs.ac_login_head'))}</h3>
        <div class="gcard" style="max-width:560px"> <div class="gcard-meta" id="acAuthMeta">${login.has_password ? ic('lock') + ' ' + esc(window.t('cs.ac_pw_set')) + ' <b>' + esc(login.username || 'admin') + '</b>' : esc(window.t('cs.ac_pw_none'))}</div>
          <form class="cred-form" onsubmit="return false"> <label class="js-lbl">${esc(window.t('common.account'))}</label><input class="js-input" id="acUser" value="${esc(login.username || '')}" placeholder="${esc(window.t('cs.ac_user_ph'))}" autocomplete="username">
          ${login.has_password ? '<label class="js-lbl">' + esc(window.t('cs.ac_cur_pw')) + '</label><input class="js-input" id="acCur" type="password" placeholder="' + esc(window.t('cs.ac_cur_pw_ph')) + '" autocomplete="current-password">' : ''}
          <label class="js-lbl">${esc(window.t(login.has_password ? 'cs.ac_new_pw' : 'cs.ac_pw'))}</label><input class="js-input" id="acPass" type="password" autocomplete="new-password" placeholder="${esc(window.t(login.has_password ? 'cs.ac_new_pw_ph' : 'cs.ac_pw_ph'))}">
          <label class="js-lbl">${esc(window.t(login.has_password ? 'cs.ac_new_pw2' : 'cs.ac_pw2'))}</label><input class="js-input" id="acPass2" type="password" autocomplete="new-password" placeholder="${esc(window.t('cs.ac_pw2_ph'))}">
          </form> <div class="js-actions"> <button class="gcard-btn" id="acSave">${esc(window.t(login.has_password ? 'cs.ac_change_pw' : 'cs.ac_set_pw'))}</button>
            ${login.has_password ? '<button class="gcard-btn ghost" id="acLogout">' + esc(window.t('cs.ac_logout')) + '</button><button class="gcard-btn ghost" id="acDisable">' + esc(window.t('cs.ac_disable')) + '</button>' : ''}
          </div> <div class="gcard-meta" id="acStatus"></div> ${login.has_password ? '<div class="ac-forgot" id="acForgot"></div>' : ''}
        </div> </div> </div> <div id="acPanelSecurity" role="tabpanel" ${accountTab === 'security' ? '' : 'hidden'}>
        <div class="cview-section"> <div class="gcard sec-card" style="max-width:560px" id="secOverview"><div class="gcard-meta pg-loading">${esc(t('common.loading'))}</div></div>
        </div> ${
					login.has_password
						? `
        <div class="cview-section"> <h3>${esc(window.t('cs.ac_2fa_head'))} <span style="opacity:.5">${esc(window.t('cs.ac_2fa_sub'))}</span></h3>
          <div class="gcard tfa-card" style="max-width:560px" id="tfaCard"> <div class="gcard-meta" id="tfaHead">${esc(window.t('settings.checking'))}</div>
            <div id="tfaBody"></div> <div class="gcard-meta" id="tfaStatus"></div> </div> </div>`
						: ''
				}
        <div class="cview-section"> <h3 id="secDevHead">${esc(t('sec.devices_head'))}${infoBtn()}</h3>
          ${infoBody(esc(t('sec.devices_info')))}
          <div class="gcard" style="max-width:560px"> <div id="secSessions" class="sec-list"></div> <div class="js-actions"><button class="gcard-btn ghost" id="secRevokeOthers">${esc(t('sec.revoke_others'))}</button></div>
            <div class="gcard-meta" id="secSessStatus"></div> </div> </div> <div class="cview-section"> <h3>${esc(t('sec.log_head'))}${infoBtn()}</h3>
          ${infoBody(esc(t('sec.log_info')))}
          <div class="gcard" style="max-width:560px"> <div class="sec-filters" role="group" aria-label="${esc(t('sec.log_head'))}">
              ${[
								['all', t('sec.filter_all')],
								['login', t('sec.filter_login')],
								['change', t('sec.filter_change')],
								['warn', t('sec.filter_warn')],
							]
								.map(
									([file, text]) =>
										`<button type="button" class="sec-chip" data-sec-filter="${file}" aria-pressed="${file === 'all'}">${esc(text)}</button>`,
								)
								.join('')}
            </div> <div id="secLog" class="sec-list"></div> </div> </div> </div> </div>`;
		node.querySelectorAll('[data-ac-tab]').forEach((btn) => {
			btn.onclick = () => {
				const k = btn.dataset.acTab;
				try {
					localStorage.setItem(AC_TAB_KEY, k);
				} catch {}
				node.querySelectorAll('[data-ac-tab]').forEach((val) => {
					const enabled = val.dataset.acTab === k;
					val.setAttribute('aria-selected', String(enabled));
					val.tabIndex = enabled ? 0 : -1;
				});
				document.getElementById('acPanelAccount').hidden = k !== 'account';
				document.getElementById('acPanelSecurity').hidden = k !== 'security';
				if (k === 'security') renderSecurity();
			};
		});
		renderSecurity();
		renderForgot(document.getElementById('acForgot'));
		const wsStatus = document.getElementById('acWsStatus');
		document.getElementById('acWsSave').onclick = async () => {
			wsStatus.textContent = window.t('settings.saving');
			const resp = await saveSetting('general', {
				workspace_name: document.getElementById('acWs').value.trim(),
			});
			wsStatus.innerHTML = resp.ok
				? OK_ICON + ' ' + esc(window.t('cs.ac_saved'))
				: WARN_ICON + ' ' + esc(window.t('cs.ac_err_dot'));
			const warnNode = document.getElementById('workspaceName');
			if (warnNode) warnNode.textContent = document.getElementById('acWs').value.trim() || 'NAOTA';
		};
		const accountStatus = document.getElementById('acStatus');
		document.getElementById('acSave').onclick = async () => {
			const account = document.getElementById('acUser').value.trim() || 'admin';
			const pwd = document.getElementById('acPass').value;
			// the new password is typed twice, so one typo cannot lock the owner out.
			const pass2 = document.getElementById('acPass2').value;
			const currentEl = document.getElementById('acCur');
			if (login.has_password) {
				const current = currentEl ? currentEl.value : '';
				if (!current) {
					accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_need_cur'));
					return;
				}
				if (pwd && pwd.length < 8) {
					accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_pw_min_new'));
					return;
				}
				if (pwd !== pass2) {
					accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_pw_mismatch'));
					return;
				}
				if (!pwd && account === (login.username || '')) {
					accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_nochange'));
					return;
				}
				accountStatus.textContent = window.t('settings.saving');
				const formData = new FormData();
				formData.append('current_password', current);
				formData.append('username', account);
				if (pwd) formData.append('password', pwd);
				try {
					const resp = await (
						await fetch('/auth/password', { method: 'POST', body: formData })
					).json();
					if (!resp.ok) {
						accountStatus.innerHTML = Icons.warn(resp.error || window.t('cs.ac_err_dot'));
						return;
					}
					login.username = resp.username || account;
					if (currentEl) currentEl.value = '';
					document.getElementById('acPass').value = '';
					document.getElementById('acPass2').value = '';
					document.getElementById('acUser').value = login.username;
					const info = document.getElementById('acAuthMeta');
					if (info)
						info.innerHTML =
							ic('lock') +
							' ' +
							esc(window.t('cs.ac_pw_set')) +
							' <b>' +
							esc(login.username) +
							'</b>';
					accountStatus.innerHTML =
						OK_ICON + ' ' + esc(window.t(pwd ? 'cs.ac_pw_changed' : 'cs.ac_user_changed'));
				} catch {
					accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ch_net_err'));
				}
				return;
			}
			if (!pwd || pwd.length < 8) {
				accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_pw_min'));
				return;
			}
			if (pwd !== pass2) {
				accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ac_pw_mismatch'));
				return;
			}
			accountStatus.textContent = window.t('settings.saving');
			const form = new FormData();
			form.append('username', account);
			form.append('password', pwd);
			try {
				const resp = await (await fetch('/auth/setup', { method: 'POST', body: form })).json();
				accountStatus.innerHTML = resp.ok
					? OK_ICON + ' ' + esc(window.t('cs.ac_saved_acc'))
					: Icons.warn(resp.error || window.t('cs.ac_err_dot'));
				if (resp.ok) renderAccount(node);
			} catch {
				accountStatus.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ch_net_err'));
			}
		};
		const low = document.getElementById('acLogout');
		if (low)
			low.onclick = async () => {
				await fetch('/auth/logout', { method: 'POST' });
				// chats kept in this browser for a quick first paint (chat-cache.js) leave with the session.
				try {
					if (window.NaotaChatCache) await window.NaotaChatCache.clear();
				} catch {}
				location.reload();
			};
		const disabled = document.getElementById('acDisable');
		if (disabled) {
			fetch('/auth/status')
				.then((resp) => resp.json())
				.then((anchor) => {
					if (anchor.require_login) disabled.hidden = true;
				})
				.catch(() => {});
			disabled.onclick = async () => {
				const currentEl = document.getElementById('acCur');
				if (!window.__naotaDisableLogin) {
					accountStatus.innerHTML = Icons.warn(window.t('cs.ac_err_dot'));
					return;
				}
				const resp = await window.__naotaDisableLogin(currentEl ? currentEl.value : '');
				if (resp.ok) {
					renderAccount(node);
					return;
				}
				if (resp.error) accountStatus.innerHTML = Icons.warn(resp.error);
			};
		}
		renderTfa(node);
	}

	const AC_TAB_KEY = 'naota.account.tab';
	const SEC_EVENT_GROUP = {
		login_ok: 'login',
		login_new_network: 'login',
		login_fail: 'login',
		login_2fa_fail: 'login',
		login_recovery_code: 'login',
		login_locked: 'login',
		logout: 'login',
		sessions_revoked: 'login',
		setup: 'change',
		username_changed: 'change',
		password_changed: 'change',
		'2fa_enabled': 'change',
		'2fa_disabled': 'change',
		'2fa_recovery_regenerated': 'change',
		token_created: 'change',
		token_revoked: 'change',
		login_disabled: 'change',
		env_account_created: 'change',
		env_account_reset: 'change',
		env_2fa_reset: 'change',
		auth_changed_outside: 'change',
		agent_secret_blocked: 'change',
		setup_blocked: 'change',
		account_clear_blocked: 'change',
		github_connected: 'change',
		github_changed: 'change',
		github_disconnected: 'change',
	};
	let _secFilter = 'all';

	function secDevice(ua) {
		ua = String(ua || '');
		if (!ua) return t('sec.dev_unknown');
		const has = (key) => ua.toLowerCase().includes(key.toLowerCase());
		const brEl = [
			['Edg/', 'Edge'],
			['OPR/', 'Opera'],
			['Zalo', 'Zalo'],
			['Chrome/', 'Chrome'],
			['Firefox/', 'Firefox'],
			['Safari/', 'Safari'],
			['curl/', 'curl'],
			['python', 'Python'],
		].find(([key]) => has(key));
		const platform = [
			['iPhone', 'iPhone'],
			['iPad', 'iPad'],
			['Android', 'Android'],
			['Windows', 'Windows'],
			['Mac OS', 'macOS'],
			['Linux', 'Linux'],
		].find(([key]) => ua.includes(key));
		return (
			[brEl && brEl[1], platform && platform[1]].filter(Boolean).join(' · ') || ua.slice(0, 40)
		);
	}
	const secWhen = (stamp) => {
		if (!(Number(stamp) > 0)) return '';
		const data = new Date(Number(stamp) * 1000);
		const another = data.getFullYear() !== new Date().getFullYear();
		if (String(LOC()).startsWith('vi')) {
			const p2 = (count) => String(count).padStart(2, '0');
			return `${p2(data.getHours())}:${p2(data.getMinutes())} ${p2(data.getDate())}/${p2(data.getMonth() + 1)}${another ? '/' + data.getFullYear() : ''}`;
		}
		const opt = { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' };
		if (another) opt.year = 'numeric';
		return data.toLocaleString(LOC(), opt);
	};
	const SEC_DETAIL = {
		'unknown username': 'sec.d_unknown_user',
		'wrong password': 'sec.d_wrong_pw',
		'password': 'sec.d_pw',
		'password+2fa': 'sec.d_pw_2fa',
		'setup': 'sec.d_setup',
	};
	const secDetail = (value) => (SEC_DETAIL[value] ? t(SEC_DETAIL[value]) : value || '');

	async function renderSecurity() {
		const pane = document.getElementById('secOverview');
		if (!pane) return;
		let data;
		try {
			data = await (await fetch('/auth/security')).json();
		} catch {
			pane.innerHTML = `<div class="gcard-meta">${WARN_ICON} ${esc(t('cs.ch_net_err'))}</div>`;
			return;
		}
		if (!data || !data.ok) {
			pane.innerHTML = `<div class="gcard-meta">${WARN_ICON} ${esc((data && data.error) || t('sec.read_err'))}</div>`;
			return;
		}
		const rows = [];
		const row = (good, text, val) =>
			rows.push(`<div class="sec-row ${good === false ? 'sec-bad' : good === null ? 'sec-warn' : ''}">
      <span class="sec-ico">${good === false ? WARN_ICON : good === null ? ic('triangle-alert') : OK_ICON}</span>
      <span class="sec-lbl">${esc(text)}</span><span class="sec-val">${val}</span></div>`);
		if (data.outside_change) row(false, t('sec.ov_outside'), esc(secWhen(data.outside_change.ts)));
		if (!data.has_password) row(false, t('sec.ov_password'), esc(t('sec.ov_password_none')));
		row(
			data.totp_broken ? false : data.totp_enabled ? true : data.public ? false : null,
			t('sec.ov_2fa'),
			esc(
				t(data.totp_broken ? 'sec.ov_2fa_broken' : data.totp_enabled ? 'sec.ov_on' : 'sec.ov_off'),
			),
		);
		const session = data.sessions || [];
		row(true, t('sec.ov_devices'), `<b>${session.length}</b>`);
		const final = data.last_login;
		row(
			true,
			t('sec.ov_last'),
			final
				? esc([secWhen(final.ts), final.ip, secDevice(final.ua)].filter(Boolean).join(' · '))
				: esc(t('sec.none')),
		);
		row(data.fails_7d > 0 ? null : true, t('sec.ov_fails'), `<b>${Number(data.fails_7d || 0)}</b>`);
		row(true, t('sec.ov_tokens'), `<b>${Number(data.tokens || 0)}</b>`);
		if (data.env_password_set) row(null, t('sec.ov_env_pw'), esc(t('sec.ov_env_pw_v')));
		if (data.reset_2fa_env_set) row(null, t('sec.ov_env_reset'), esc(t('sec.ov_env_reset_v')));
		pane.innerHTML =
			rows.join('') + `<div class="gcard-meta">${infoPair(esc(t('sec.ov_info')))}</div>`;
		const bullet = document.getElementById('secTabDot');
		const bad = !!data.outside_change || data.totp_broken || (data.public && !data.totp_enabled);
		if (bullet)
			bullet.className = 'ach-dot ' + (bad ? 'st-err' : data.totp_enabled ? 'st-run' : 'st-start');

		const sidebar = document.getElementById('secSessions');
		if (sidebar) {
			sidebar.innerHTML = session.length
				? session
						.map(
							(val) => `<div class="sec-item">
          <div class="sec-item-main"><b>${esc(secDevice(val.ua))}</b>${val.current ? ` <span class="sec-tag">${esc(t('sec.this_device'))}</span>` : ''}${val.remember === false ? ` <span class="sec-tag">${esc(t('sec.not_remembered'))}</span>` : ''}
            <span class="sec-meta">${esc([val.last_ip || val.ip, t('sec.last_active') + ' ' + secWhen(val.last), t('sec.signed_in') + ' ' + secWhen(val.created)].filter(Boolean).join(' · '))}</span></div>
          ${val.current ? '' : `<button class="gcard-btn ghost sec-end" data-id="${esc(val.id)}">${esc(t('sec.end_one'))}</button>`}
        </div>`,
						)
						.join('')
				: `<div class="gcard-meta">${esc(t('sec.no_devices'))}</div>`;
			sidebar.querySelectorAll('.sec-end').forEach((btn) => {
				btn.onclick = async () => {
					const form = new FormData();
					form.append('id', btn.dataset.id || '');
					try {
						await fetch('/auth/sessions/revoke', { method: 'POST', body: form });
					} catch {}
					renderSecurity();
				};
			});
		}
		const readOnly = document.getElementById('secRevokeOthers');
		if (readOnly) {
			readOnly.disabled = session.filter((val) => !val.current).length === 0;
			readOnly.onclick = async () => {
				if (!confirm(t('sec.revoke_others_confirm'))) return;
				const stat = document.getElementById('secSessStatus');
				const form = new FormData();
				form.append('others', '1');
				try {
					const resp = await (
						await fetch('/auth/sessions/revoke', { method: 'POST', body: form })
					).json();
					if (stat)
						stat.innerHTML = resp.ok
							? OK_ICON + ' ' + esc(t('sec.revoked_n', { n: Number(resp.ended || 0) }))
							: Icons.warn(resp.error || t('cs.ac_err_dot'));
				} catch {
					if (stat) stat.innerHTML = WARN_ICON + ' ' + esc(t('cs.ch_net_err'));
				}
				renderSecurity();
			};
		}

		const paintLog = () => {
			const lbl = document.getElementById('secLog');
			if (!lbl) return;
			const evs = (data.events || []).filter(
				(ev) =>
					_secFilter === 'all' ||
					(_secFilter === 'warn' ? ev.level !== 'info' : SEC_EVENT_GROUP[ev.event] === _secFilter),
			);
			lbl.innerHTML = evs.length
				? evs
						.slice(0, 100)
						.map((ev) => {
							const k = 'sec.ev.' + ev.event;
							const label = t(k) === k ? ev.event : t(k);
							const info = [
								secWhen(ev.ts),
								ev.ip,
								ev.ua ? secDevice(ev.ua) : '',
								ev.user,
								secDetail(ev.detail),
							]
								.filter(Boolean)
								.join(' · ');
							return `<div class="sec-item sec-lv-${esc(ev.level || 'info')}">
          <div class="sec-item-main"><b>${ev.level === 'info' ? '' : WARN_ICON + ' '}${esc(label)}</b><span class="sec-meta">${esc(info)}</span></div></div>`;
						})
						.join('')
				: `<div class="gcard-meta">${esc(t('sec.log_empty'))}</div>`;
		};
		document.querySelectorAll('[data-sec-filter]').forEach((btn) => {
			btn.setAttribute('aria-pressed', String(btn.dataset.secFilter === _secFilter));
			btn.onclick = () => {
				_secFilter = btn.dataset.secFilter;
				document
					.querySelectorAll('[data-sec-filter]')
					.forEach((val) => val.setAttribute('aria-pressed', String(val === btn)));
				paintLog();
			};
		});
		paintLog();
	}

	async function renderTfa(rootNode) {
		const header = document.getElementById('tfaHead');
		const content = document.getElementById('tfaBody');
		const st = document.getElementById('tfaStatus');
		if (!header || !content) return;
		let anchor = {};
		try {
			anchor = await (await fetch('/auth/status')).json();
		} catch {
			header.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.tfa_read_err'));
			return;
		}
		const bao = (match, error) => {
			if (st) st.innerHTML = (error ? WARN_ICON : OK_ICON) + ' ' + esc(match);
		};

		if (anchor.totp_broken) {
			header.innerHTML =
				WARN_ICON +
				' <b>' +
				esc(window.t('cs.tfa_broken_a')) +
				'</b> ' +
				esc(window.t('cs.tfa_broken_b')) +
				' <code>.secret_key</code> ' +
				esc(window.t('cs.tfa_broken_c')) +
				' <b>' +
				esc(window.t('cs.tfa_broken_d')) +
				'</b>. ' +
				esc(window.t('cs.tfa_broken_e'));
			content.innerHTML = `<div class="js-actions"><button class="gcard-btn" id="tfaOn">${esc(window.t('cs.tfa_reenable'))}</button></div>`;
			const reEnableBtn = document.getElementById('tfaOn');
			if (reEnableBtn)
				reEnableBtn.onclick = async () => {
					const resp = await (await fetch('/auth/2fa/start', { method: 'POST' })).json();
					if (!resp.ok) {
						bao(resp.error || window.t('cs.tfa_start_err'), true);
						return;
					}
					batLuong2Fa(content, resp, bao, rootNode);
				};
			return;
		}

		if (anchor.totp_enabled) {
			const cn = Number(anchor.totp_recovery_left || 0);
			header.innerHTML =
				ic('shield') +
				' <b>' +
				esc(window.t('cs.tfa_on_a')) +
				'</b> ' +
				esc(window.t('cs.tfa_on_b')) +
				` ${esc(window.t('cs.tfa_rec_pre'))} <b>${cn}</b> ${esc(window.t('cs.tfa_rec_left'))}` +
				(cn <= 2 ? ' <span class="tfa-warn">' + esc(window.t('cs.tfa_rec_low')) + '</span>' : '');
			content.innerHTML = `
        <label class="js-lbl">${esc(window.t('cs.tfa_pw_lbl'))}</label>
        <form class="cred-form" onsubmit="return false"> <input class="js-input" id="tfaPw" type="password" placeholder="${esc(window.t('cs.ac_cur_pw_ph'))}">
        <label class="js-lbl">${esc(window.t('cs.tfa_code_lbl'))}</label>
        <input class="js-input" id="tfaCode" inputmode="numeric" placeholder="${esc(window.t('cs.tfa_code_ph'))}">
        </form> <div class="js-actions"> <button class="gcard-btn" id="tfaRegen">${esc(window.t('cs.tfa_regen'))}</button>
          <button class="gcard-btn ghost" id="tfaOff">${esc(window.t('cs.tfa_off'))}</button>
        </div>`;
			document.getElementById('tfaRegen').onclick = async () => {
				const password = document.getElementById('tfaPw').value;
				if (!password) {
					bao(window.t('cs.tfa_need_pw'), true);
					return;
				}
				const form = new FormData();
				form.append('password', password);
				const resp = await (
					await fetch('/auth/2fa/recovery', { method: 'POST', body: form })
				).json();
				if (!resp.ok) {
					bao(resp.error || window.t('cs.ac_err_dot'), true);
					return;
				}
				hienMaKhoiPhuc(content, resp.recovery, window.t('cs.tfa_regen_note'));
				bao(window.t('cs.tfa_regen_ok'));
			};
			document.getElementById('tfaOff').onclick = async () => {
				if (!confirm(window.t('cs.tfa_off_confirm'))) return;
				const form = new FormData();
				form.append('password', document.getElementById('tfaPw').value);
				form.append('code', document.getElementById('tfaCode').value.trim());
				const resp = await (
					await fetch('/auth/2fa/disable', { method: 'POST', body: form })
				).json();
				if (!resp.ok) {
					bao(resp.error || window.t('cs.ac_err_dot'), true);
					return;
				}
				renderTfa(rootNode);
			};
			return;
		}

		header.innerHTML = anchor.totp_suggested
			? ic('shield') +
				' <b>' +
				esc(window.t('cs.tfa_sug_a')) +
				'</b> ' +
				esc(window.t('cs.tfa_sug_b'))
			: ic('shield') + ' ' + esc(window.t('cs.tfa_off_note'));
		content.innerHTML = `<div class="js-actions"><button class="gcard-btn" id="tfaOn">${esc(window.t('cs.tfa_on_btn'))}</button></div>`;
		document.getElementById('tfaOn').onclick = async () => {
			const resp = await (await fetch('/auth/2fa/start', { method: 'POST' })).json();
			if (!resp.ok) {
				bao(resp.error || window.t('cs.tfa_start_err'), true);
				return;
			}
			batLuong2Fa(content, resp, bao, rootNode);
		};
	}

	function batLuong2Fa(content, resp, report, rootNode) {
		content.innerHTML = `
      <div class="tfa-steps"> <div class="tfa-step"><b>1.</b> ${esc(window.t('cs.tfa_s1'))}</div>
        <div class="tfa-qr">${resp.qr_svg || '<div class="gcard-meta">' + esc(window.t('cs.tfa_no_qr')) + '</div>'}</div>
        <div class="tfa-step"><b>2.</b> ${esc(window.t('cs.tfa_s2'))}
          <code class="tfa-secret">${esc(resp.secret)}</code></div>
        <div class="tfa-step"><b>3.</b> ${esc(window.t('cs.tfa_s3'))}</div>
        <input class="js-input" id="tfaVerify" inputmode="numeric" placeholder="${esc(window.t('cs.tfa_code6_ph'))}">
        <div class="js-actions"> <button class="gcard-btn" id="tfaConfirm">${esc(window.t('cs.tfa_confirm'))}</button>
          <button class="gcard-btn ghost" id="tfaCancel">${esc(window.t('common.cancel'))}</button>
        </div> </div>`;
		const input = document.getElementById('tfaVerify');
		input.focus();
		const xacNhan = async () => {
			const form = new FormData();
			form.append('code', input.value.trim());
			const data = await (await fetch('/auth/2fa/enable', { method: 'POST', body: form })).json();
			if (!data.ok) {
				report(data.error || window.t('cs.tfa_bad_code'), true);
				input.select();
				return;
			}
			hienMaKhoiPhuc(content, data.recovery, window.t('cs.tfa_saved_note'));
			report(window.t('cs.tfa_enabled_ok'));
		};
		document.getElementById('tfaConfirm').onclick = xacNhan;
		input.addEventListener('keydown', (ev) => {
			if (ev.key === 'Enter') xacNhan();
		});
		document.getElementById('tfaCancel').onclick = () => renderTfa(rootNode);
	}

	function hienMaKhoiPhuc(content, dataset, loiNhan) {
		content.innerHTML = `
      <div class="tfa-rec"> <div class="tfa-rec-note">${esc(loiNhan)}</div> <div class="tfa-rec-grid">${(dataset || []).map((match) => `<code>${esc(match)}</code>`).join('')}</div>
        <div class="js-actions"> <button class="gcard-btn" id="tfaCopy">${esc(window.t('cs.tfa_copy_all'))}</button>
          <button class="gcard-btn ghost" id="tfaDone">${esc(window.t('cs.tfa_done'))}</button>
        </div> </div>`;
		document.getElementById('tfaCopy').onclick = async () => {
			try {
				await navigator.clipboard.writeText((dataset || []).join('\n'));
			} catch {}
			document.getElementById('tfaCopy').textContent = window.t('cs.ac_copied');
		};
		document.getElementById('tfaDone').onclick = () => location.reload();
	}

	// moved from the Account page to the Integrations page ("Tích hợp"), tab Token API. A token is a door for
	// another program (the `naota` CLI, a script, cron) to call Naota, like a webhook, not part of the owner's own sign-in.
	function renderTokenPanel(pane) {
		if (!pane) return;
		pane.innerHTML = `
      <div class="cview-section"> <div class="gcard-meta tk-intro">${infoPair(`${esc(window.t('cs.ac_tk_intro_a'))} <b>Naota CLI</b> ${esc(window.t('cs.ac_tk_intro_b'))}`)}</div>
        <div class="gcard" style="max-width:560px"> <label class="js-lbl">${esc(window.t('cs.ac_tk_name'))}</label>
          <input class="js-input" id="tkName" placeholder="${esc(window.t('cs.ac_tk_name_ph'))}">
          <label class="js-lbl">${esc(window.t('cs.ac_tk_scope'))}</label>
          <select class="js-input" id="tkScope"> <option value="chat">${esc(window.t('cs.ac_tk_scope_chat'))}</option>
            <option value="full">${esc(window.t('cs.ac_tk_scope_full'))}</option>
          </select> <div class="js-actions"><button class="gcard-btn" id="tkCreate">${esc(window.t('cs.ac_tk_create'))}</button></div>
          <div class="gcard-meta" id="tkStatus"></div> <div id="tkNew"></div> <div id="tkList" class="tk-list"></div> <div class="tk-docs"> <a href="https://github.com/vuongtex/naota/blob/main/docs/24-cli-terminal.md" target="_blank" rel="noopener">${esc(window.t('cs.ac_doc_cli'))} ↗</a>
            <a href="https://github.com/vuongtex/naota/blob/main/docs/14-bao-mat-tai-khoan.md" target="_blank" rel="noopener">${esc(window.t('cs.ac_doc_sec'))} ↗</a>
          </div> </div> </div> `;
		renderTokens();
		document.getElementById('tkCreate').onclick = async () => {
			const stat = document.getElementById('tkStatus');
			stat.textContent = window.t('cs.ac_creating');
			const form = new FormData();
			form.append('name', document.getElementById('tkName').value.trim());
			form.append('scope', document.getElementById('tkScope').value);
			let resp;
			try {
				resp = await (await fetch('/auth/tokens', { method: 'POST', body: form })).json();
			} catch {
				stat.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.ch_net_err'));
				return;
			}
			if (!resp.ok) {
				stat.innerHTML = Icons.warn(resp.error || window.t('cs.ac_tk_fail'));
				return;
			}
			stat.textContent = '';
			document.getElementById('tkName').value = '';
			document.getElementById('tkNew').innerHTML = `
        <div class="tk-new"> <div class="tk-new-hd">${OK_ICON} ${esc(window.t('cs.ac_tk_new_hd'))}</div>
          <code class="tk-code" id="tkRaw">${esc(resp.token || '')}</code>
          <div class="js-actions"> <button class="gcard-btn" id="tkCopy">Copy</button> <button class="gcard-btn ghost" id="tkHide">${esc(window.t('cs.ac_tk_hide'))}</button>
          </div> <div class="gcard-meta">${esc(window.t('cs.ac_tk_paste'))} <code>naota login ${esc(location.origin)} --token &lt;token&gt;</code></div>
          <div class="gcard-meta">${esc(window.t('cs.ac_tk_nocli'))} <code>pip install naota-cli</code> · <a class="tk-doclink" href="https://github.com/vuongtex/naota/blob/main/docs/24-cli-terminal.md" target="_blank" rel="noopener">${esc(window.t('cs.ac_tk_seedoc'))} ↗</a></div>
        </div>`;
			document.getElementById('tkCopy').onclick = () => {
				const col = document.getElementById('tkCopy');
				try {
					navigator.clipboard.writeText(resp.token || '');
					col.textContent = window.t('cs.ac_copied');
				} catch {
					col.textContent = window.t('cs.ac_copy_manual');
				}
			};
			document.getElementById('tkHide').onclick = () => {
				document.getElementById('tkNew').innerHTML = '';
			};
			renderTokens();
		};
	}

	async function renderTokens() {
		const pane = document.getElementById('tkList');
		if (!pane) return;
		let data;
		try {
			data = await (await fetch('/auth/tokens')).json();
		} catch {
			pane.innerHTML = `<div class="gcard-meta">${WARN_ICON} ${esc(window.t('cs.tk_read_err'))}</div>`;
			return;
		}
		const set = data.tokens || [];
		if (!set.length) {
			pane.innerHTML = '<div class="gcard-meta">' + esc(window.t('cs.tk_empty')) + '</div>';
			return;
		}
		pane.innerHTML = set
			.map((tm) => {
				const dung =
					Number(tm.last_used_at) > 0
						? window.t('cs.tk_last_used') +
							' ' +
							new Date(Number(tm.last_used_at) * 1000).toLocaleString(LOC())
						: window.t('cs.tk_never_used');
				const pv = window.t(
					tm.scope === 'chat'
						? 'cs.tk_scope_chat'
						: tm.scope === 'sync'
							? 'cs.tk_scope_sync'
							: 'cs.tk_scope_full',
				);
				return `<div class="tk-row">
        <div class="tk-info"> <b>${esc(tm.name || window.t('cs.tk_noname'))}</b>
          <span class="tk-meta"><code>${esc(tm.prefix || '')}…</code> · ${esc(pv)} · ${esc(dung)}</span>
        </div> <button class="gcard-btn ghost tk-del" data-id="${esc(tm.id || '')}">${esc(window.t('cs.tk_revoke'))}</button>
      </div>`;
			})
			.join('');
		pane.querySelectorAll('.tk-del').forEach((btn) => {
			btn.onclick = async () => {
				if (!confirm(window.t('cs.tk_revoke_confirm'))) return;
				const form = new FormData();
				form.append('id', btn.dataset.id || '');
				try {
					await fetch('/auth/tokens/revoke', { method: 'POST', body: form });
				} catch {}
				renderTokens();
			};
		});
	}

	let _toastTimer = 0;
	function toast(str, failed) {
		const prior = document.getElementById('csToast');
		if (prior) prior.remove();
		clearTimeout(_toastTimer);
		const count = document.createElement('div');
		count.id = 'csToast';
		count.className = 'mp-toast';
		count.setAttribute('role', failed ? 'alert' : 'status');
		if (failed) count.style.background = 'var(--danger, #b42318)';
		count.textContent = String(str || '');
		document.body.appendChild(count);
		_toastTimer = setTimeout(
			() => count.remove(),
			Math.min(9000, Math.max(failed ? 5000 : 2500, count.textContent.length * 60)),
		);
	}
	window.NaotaToast = toast;

	async function saveSetting(part, dataObj) {
		const form = new FormData();
		form.append('section', part);
		form.append('data', JSON.stringify(dataObj));
		let resp;
		try {
			resp = await (await fetch('/settings', { method: 'POST', body: form })).json();
		} catch {
			resp = { ok: false };
		}
		if (part === 'model') {
			forgetModelLists();
			refreshModelUi();
		}
		return resp;
	}

	function forgetModelLists() {
		try {
			if (window.NaotaModelList) window.NaotaModelList.clearCache();
		} catch {}
	}

	function refreshModelUi() {
		try {
			if (window.initModelBar) window.initModelBar();
		} catch {}
		try {
			if (window.NaotaStudio && window.NaotaStudio.quenForm) window.NaotaStudio.quenForm();
		} catch {}
	}
	if (typeof window !== 'undefined') window.NaotaRefreshModelUi = refreshModelUi;

	function parkQuickSet(resetDrafts = false) {
		const params = document.getElementById('quickSet');
		const container = document.getElementById('quickSetHolder');
		if (params && resetDrafts) {
			delete params.dataset.generalReady;
			params
				.querySelectorAll('[data-settings-ready]')
				.forEach((el) => delete el.dataset.settingsReady);
		}
		if (params && container && params.parentNode !== container) container.appendChild(params);
	}

	// ---- Trang Cài đặt: nhúng #quickSet + bộ chọn nhà cung cấp giọng đọc ----
	// Dòng trạng thái 2FA trong khối "Tài khoản đăng nhập" cũ (#quickSet, index.html).
	// Vì sao cần: Naota có HAI bề mặt cài đặt tài khoản - trang Tài khoản (đủ thứ, gồm cả 2FA)
	// và khối cũ này nhúng trong trang Cài đặt (chỉ đổi mật khẩu). Ai mở Cài đặt trước sẽ thấy
	// một khối tài khoản không nhắc gì tới 2FA và kết luận Naota không có, rồi thôi.
	// Đây CHỈ là trạng thái + lối đi. Nút bấm mang data-settings-go="account" nên nó dùng chung
	// đúng đường chuyển trang với mấy nút còn lại, không tự gọi navigateTo.
	async function renderTfaRow() {
		const line = document.getElementById('setTfaRow');
		if (!line) return; // index.html bản cũ (cache) → bỏ qua, không làm sập trang
		let anchor = {};
		try {
			anchor = await (await fetch('/auth/status')).json();
		} catch {
			line.hidden = true;
			return;
		}
		// Chưa đặt mật khẩu thì chưa có gì để chồng lớp thứ hai lên. Nói thẳng thứ tự phải làm,
		// thay vì hiện một nút bấm vào rồi mới biết là chưa tới lượt.
		if (anchor.needs_setup) {
			line.hidden = false;
			line.innerHTML = `${ic('shield')} ${esc(window.t('cs.ac_2fa_head'))}: <b>${esc(window.t('cs.tfa_row_needpw_a'))}</b> ${esc(window.t('cs.tfa_row_needpw_b'))}`;
			return;
		}
		const cn = Number(anchor.totp_recovery_left || 0);
		line.hidden = false;
		// totp_broken đứng TRƯỚC: khoá hỏng mà hiện "chưa bật" là chủ tưởng cập nhật đè mất
		// 2FA, trong khi thật ra cổng đang đòi mã khôi phục .
		line.innerHTML = anchor.totp_broken
			? `${ic('shield')} ${esc(window.t('cs.ac_2fa_head'))}: <b class="tfa-low">${esc(window.t('cs.tfa_row_broken'))}</b>` +
				` ${esc(window.t('cs.tfa_row_broken_b'))}` +
				` <button class="s-btn" data-settings-go="account" data-ac-open="security">${esc(window.t('cs.tfa_row_fix'))}</button>`
			: anchor.totp_enabled
				? `${ic('shield')} ${esc(window.t('cs.ac_2fa_head'))}: <b class="tfa-on">${esc(window.t('cs.tfa_row_on'))}</b>` +
					` · ${esc(window.t('cs.tfa_row_left', { so: cn }))}` +
					(cn <= 2 ? ` <b class="tfa-low">${esc(window.t('cs.tfa_row_low'))}</b>` : '') +
					` <button class="s-btn-ghost" data-settings-go="account" data-ac-open="security">${esc(window.t('cs.tfa_row_manage'))}</button>`
				: `${ic('shield')} ${esc(window.t('cs.ac_2fa_head'))}: <b class="tfa-off">${esc(window.t('cs.tfa_row_off'))}</b>` +
					` ${esc(window.t('cs.tfa_off_note2'))}` +
					` <button class="s-btn" data-settings-go="account" data-ac-open="security">${esc(window.t('cs.tfa_row_enable'))}</button>`;
	}

	// ---- Thẻ GIỌNG NÓI (voice-call-spec mục 5) ----
	// Ba ô: dòng "Đang dùng", Giọng Naota (danh sách đổi theo đường gọi), Tập trung. Nâng cao: Đường
	// gọi, Tốc độ đọc, ElevenLabs. MỌI Ô TỰ LƯU khi đổi, không còn nút Lưu. Khung là node tĩnh trong
	// index.html (#voiceCard); hàm này chỉ đổ lựa chọn và nối tay bắt, nên gọi lại bao nhiêu lần
	// cũng được (mỗi lần mở tab Giọng nói, mỗi lần đổi đường gọi).
	// Đọc /voice/options?brains=0: bỏ danh sách bộ não giọng (máy tự chọn) nên không phải chờ
	// `agy models`, có khi tới 30 giây.
	const OPENAI_TTS_VOICES = [
		'alloy',
		'ash',
		'ballad',
		'coral',
		'echo',
		'fable',
		'nova',
		'onyx',
		'sage',
		'shimmer',
		'verse',
	];
	const LIVE_API_NAMES = { gemini: 'Gemini', openai: 'OpenAI', 'gpt-live': 'GPT-Live' };
	// Mã lý do -> khoá i18n viết ĐỦ (test_i18n quét khoá tĩnh, không đọc được khoá ghép chuỗi).
	const CALL_REASON = {
		auto_api: 'settings.vc_reason_auto_api',
		auto_basic: 'settings.vc_reason_auto_basic',
		chosen_unavailable: 'settings.vc_reason_chosen_unavailable',
	};
	const CHATGPT_DETAIL = {
		no_cli: 'settings.vc_detail_no_cli',
		no_login: 'settings.vc_detail_no_login',
		old_cli: 'settings.vc_detail_old_cli',
		quota: 'settings.vc_detail_quota',
		locked: 'settings.vc_detail_locked',
	};

	async function renderVoiceCard() {
		const generation = _renderGen;
		const $ = (key) => document.getElementById(key);
		if (!$('voiceCard')) return;
		// Mic and speaker lists (audio-devices.js): names appear once the mic is allowed, so read them again here.
		try {
			if (window.NaotaAudioDevices) window.NaotaAudioDevices.refresh();
		} catch {}
		let obj = null;
		try {
			obj = await (await fetch('/voice/options?brains=0', { cache: 'no-store' })).json();
		} catch {
			obj = null;
		}
		if (generation !== _renderGen) return;
		if (!obj || !obj.ok) {
			$('vcNow').textContent = t('settings.v2_load_fail');
			return;
		}
		const invoke = obj.call || {},
			speech = obj.tts || {},
			vv = obj.voice || {};
		const opt = (value, text, current) =>
			`<option value="${esc(value)}"${value === current ? ' selected' : ''}>${esc(text)}</option>`;

		// Dòng "Đang dùng": tên đường gọi, bộ não trả lời nhanh khi ở đường Cơ bản, và lý do khi
		// máy đang ở đường dự phòng (chưa nối ChatGPT, Codex cũ, thiếu key...).
		const engineLabel =
			invoke.engine === 'chatgpt'
				? 'ChatGPT Live'
				: invoke.engine === 'api'
					? t('call.engine_api', { provider: LIVE_API_NAMES[invoke.live_provider] || 'API' })
					: t('call.engine_basic');
		// the engine line moved into "what you will hear" (capNhatNghe below); the why stays as a dim line.
		const pieces = [];
		if (invoke.engine === 'basic' && obj.voice_brain && obj.voice_brain.id)
			pieces.push(t('settings.vc_now_brain', { brain: obj.voice_brain.label }));
		if (CALL_REASON[invoke.reason]) pieces.push(t(CALL_REASON[invoke.reason]));
		if (
			invoke.engine !== 'chatgpt' &&
			['auto', 'chatgpt'].includes(invoke.setting || 'auto') &&
			CHATGPT_DETAIL[invoke.detail]
		)
			pieces.push(t(CHATGPT_DETAIL[invoke.detail]));
		const nowExtra = pieces.join(' ');

		const luuGiong = async (payload) => {
			const stat = $('vcStatus');
			stat.textContent = t('settings.saving');
			const resp = await saveSetting('voice', payload);
			stat.textContent = resp && resp.ok ? t('settings.vc_saved') : t('settings.save_failed');
			_settings = null;
			try {
				if (window.NaotaVoiceMode) window.NaotaVoiceMode.refresh();
			} catch {}
			return resp;
		};

		// Giọng Naota: mỗi đường gọi một bộ giọng.
		const picker = $('vcVoice'),
			retryBtn = $('vcTry');
		const edgePicker = $('voiceSel');
		const simple = invoke.engine === 'basic';
		const VOICE_CFG = window.NaotaVoiceCatalog || {
			gioiCua: () => 'n',
			tenDep: (val) => val,
			nhomTheoGioi: (data) => ({ f: [], m: [], n: data || [] }),
			lechGioi: () => null,
			giongCungGioi: () => '',
		};
		const genderName = (grp) =>
			grp === 'f' ? t('settings.vc_g_f') : grp === 'm' ? t('settings.vc_g_m') : '';
		// "Juniper · Nữ": the live voices are bare names, so the gender word is what tells them apart.
		const nhanGiong = (val) =>
			VOICE_CFG.tenDep(val) +
			(genderName(VOICE_CFG.gioiCua(val)) ? ' · ' + genderName(VOICE_CFG.gioiCua(val)) : '');
		const theoGioi = (dataset, cur, val = (val) => val) => {
			const g = VOICE_CFG.nhomTheoGioi(dataset);
			const nhom = (key, text) =>
				g[key].length
					? `<optgroup label="${esc(text)}">${g[key].map((elt) => opt(val(elt), nhanGiong(elt), cur)).join('')}</optgroup>`
					: '';
			return (
				nhom('f', t('settings.vc_grp_f')) +
				nhom('m', t('settings.vc_grp_m')) +
				nhom('n', t('settings.vc_grp_other'))
			);
		};
		// Reading voice (Edge, OpenAI, ElevenLabs): reads chat answers and voice notes, and is the call
		// voice on the Basic path. On ChatGPT Live / Live over an API the list above holds the
		// live voices, so the reading voice gets its own row (#vcReadVoice) instead of disappearing.
		const readSelect = simple ? picker : $('vcReadVoice');
		// the Edge voice saved on the server first; this browser's copy only when there is none.
		const edgeNow = speech.edge_voice || (edgePicker ? edgePicker.value : '');
		const simpleVoice =
			speech.provider === 'openai'
				? 'openai:' + (speech.openai_voice || 'alloy')
				: speech.provider === 'elevenlabs'
					? 'elevenlabs'
					: 'edge:' + edgeNow;
		const basicList = () => {
			const edgeOpts = edgePicker
				? Array.from(edgePicker.options)
						.map((val) => opt('edge:' + val.value, val.textContent, simpleVoice))
						.join('')
				: '';
			const oaOn = speech.openai_key_set || speech.provider === 'openai';
			return (
				`<optgroup label="${esc(t('settings.vc_group_edge'))}">${edgeOpts}</optgroup>` +
				(oaOn
					? `<optgroup label="OpenAI">${OPENAI_TTS_VOICES.map((val) => opt('openai:' + val, nhanGiong(val), simpleVoice)).join('')}</optgroup>`
					: '') +
				`<optgroup label="ElevenLabs">${opt('elevenlabs', t('settings.vc_eleven_opt'), simpleVoice)}</optgroup>`
			);
		};
		let voicesLive = [];
		if (invoke.engine === 'chatgpt') {
			const entry = (obj.live_providers || []).find((val) => val.id === 'chatgpt') || {};
			voicesLive = entry.voices || [];
			picker.innerHTML = theoGioi(voicesLive, obj.chatgpt_voice || entry.default_voice);
		} else if (invoke.engine === 'api') {
			const entry = (obj.live_providers || []).find((val) => val.id === invoke.live_provider) || {};
			voicesLive = entry.voices || [];
			const current = voicesLive.includes(vv.live_voice)
				? vv.live_voice
				: entry.default_voice || voicesLive[0] || '';
			picker.innerHTML = theoGioi(voicesLive, current);
		}
		// Đường Cơ bản: giọng Edge (miễn phí), giọng OpenAI khi đã có key ở trang Models, và giọng
		// ElevenLabs riêng. Chọn giọng là chọn luôn nhà cung cấp.
		readSelect.innerHTML = basicList();
		$('vcReadRow').hidden = simple;
		// The first row says what it is for: one voice for everything on Basic, the call's own voice otherwise.
		$('vcVoiceLbl').textContent = simple ? t('settings.vc_voice') : t('settings.vc_voice_call');
		$('vcVoiceSub').textContent = simple
			? t('settings.vc_voice_sub_basic')
			: t('settings.vc_voice_sub_live', { engine: engineLabel });
		retryBtn.hidden = invoke.engine === 'api'; // giọng của Live qua API không có mẫu thu sẵn
		$('vcVoiceNote').hidden = !(simple && readSelect.value.startsWith('edge:'));
		$('vcRateRow').hidden = !simple; // tốc độ đọc chỉ áp cho giọng đọc của đường Cơ bản
		$('vcOpenaiNote').hidden = !!speech.openai_key_set;
		$('vcEleven').hidden = readSelect.value !== 'elevenlabs';
		$('vcElKeySet').hidden = !speech.elevenlabs_key_set;
		$('vcElVoice').value = speech.elevenlabs_voice || '';

		// Lines that say what you will hear, and a warning when the call and the reading voice are not the same
		// gender, with a one-click fix that picks a call voice of the reading voice's gender.
		const chuChon = (str) => {
			const opt2 = Array.from(str.options || []).find((val) => val.value === str.value);
			return opt2 ? opt2.textContent : '';
		};
		const capNhatNghe = () => {
			const docLabel = chuChon(readSelect);
			$('vcNow').innerHTML =
				(simple
					? `<div>${esc(t('settings.vc_hear_basic', { voice: docLabel }))}</div>`
					: `<div>${esc(t('settings.vc_hear_call', { engine: engineLabel, voice: chuChon(picker) }))}</div>` +
						`<div>${esc(t('settings.vc_hear_read', { voice: docLabel }))}</div>`) +
				(nowExtra ? `<div class="vc-now-why">${esc(nowExtra)}</div>` : '');
			const skew = simple
				? null
				: VOICE_CFG.lechGioi(
						picker.value,
						readSelect.value.startsWith('edge:') ? readSelect.value.slice(5) : readSelect.value,
					);
			const pane = $('vcMismatch');
			const switchTo = skew ? VOICE_CFG.giongCungGioi(voicesLive, skew.doc) : '';
			pane.hidden = !(skew && switchTo);
			if (skew && switchTo) {
				$('vcMismatchTxt').textContent = t('settings.vc_mismatch', {
					call: genderName(skew.goi).toLowerCase(),
					read: genderName(skew.doc).toLowerCase(),
				});
				const repair = $('vcMismatchFix');
				repair.textContent = t('settings.vc_mismatch_fix', { voice: nhanGiong(switchTo) });
				repair.onclick = () => {
					picker.value = switchTo;
					picker.onchange();
				};
			}
		};
		// "Saved" right beside the field that changed: the old status line sat at the bottom of the card, far
		// from where the owner was looking, so a save looked like nothing happened.
		const daLuu = (node, resp) => {
			if (!node) return;
			node.textContent =
				resp && resp.ok === false ? t('settings.save_failed') : t('settings.vc_saved_short');
			node.classList.toggle('bad', !!(resp && resp.ok === false));
			node.classList.add('on');
			clearTimeout(node._tm);
			node._tm = setTimeout(() => node.classList.remove('on'), 2600);
		};
		const savedNode = (str) => (str === picker ? $('vcVoiceSaved') : $('vcReadSaved'));
		const pickReading = async (v) => {
			$('vcVoiceNote').hidden = !(simple && v.startsWith('edge:'));
			$('vcEleven').hidden = v !== 'elevenlabs';
			let resp = { ok: true };
			if (v.startsWith('edge:')) {
				// Giọng Edge sống ở máy này (localStorage, app.js nghe sự kiện change của #voiceSel), và
				// cả trên máy chủ để máy khác và ghi chú giọng nói dùng đúng giọng này.
				if (edgePicker) {
					edgePicker.value = v.slice(5);
					edgePicker.dispatchEvent(new Event('change'));
				}
				resp = await luuGiong({ tts_provider: 'edge', edge_voice: v.slice(5) });
				speech.provider = 'edge';
				speech.edge_voice = v.slice(5);
			} else if (v.startsWith('openai:')) {
				resp = await luuGiong({ tts_provider: 'openai', openai_tts_voice: v.slice(7) });
				speech.provider = 'openai';
			} else {
				resp = await luuGiong({ tts_provider: 'elevenlabs' });
				speech.provider = 'elevenlabs';
				if (!speech.elevenlabs_key_set) $('vcElKey').focus();
				else loadElevenVoices();
			}
			daLuu(savedNode(readSelect), resp);
			capNhatNghe();
		};
		picker.onchange = async () => {
			const v = picker.value;
			if (invoke.engine === 'chatgpt' || invoke.engine === 'api') {
				const resp = await luuGiong(
					invoke.engine === 'chatgpt' ? { chatgpt_voice: v } : { live_voice: v },
				);
				daLuu(savedNode(picker), resp);
				capNhatNghe();
				return;
			}
			await pickReading(v);
		};
		if (!simple) readSelect.onchange = () => pickReading(readSelect.value);
		capNhatNghe();
		// Nghe thử: ChatGPT Live phát mẫu thu sẵn (dashboard/voices/<giọng>.mp3, không mở phiên
		// realtime nào); đường Cơ bản đọc một câu bằng giọng đang chọn (app.js NaotaVoiceSample).
		retryBtn.onclick = () => {
			try {
				if (window._vcSample) window._vcSample.pause();
				if (invoke.engine === 'chatgpt') {
					window._vcSample = new Audio(
						'/static/voices/' + encodeURIComponent(picker.value) + '.mp3',
					);
					window._vcSample.play().catch(() => {});
				} else if (window.NaotaVoiceSample) window.NaotaVoiceSample();
			} catch {}
		};
		$('vcReadTry').onclick = () => {
			try {
				if (window.NaotaVoiceSample) window.NaotaVoiceSample();
			} catch {}
		};

		// Live over an API key: TV filter and reply pace. ChatGPT Live and the basic path
		// decide turn-taking themselves, so the box only shows when the call really runs on an API key.
		const liveEl = $('vcLiveBox');
		if (liveEl) {
			liveEl.hidden = invoke.engine !== 'api';
			$('vcLiveProactive').value = vv.live_proactive === false ? 'off' : 'on';
			$('vcLiveTurn').value = vv.live_turn || 'normal';
			$('vcLiveProactive').onchange = () =>
				luuGiong({ live_proactive: $('vcLiveProactive').value === 'on' });
			$('vcLiveTurn').onchange = () => luuGiong({ live_turn: $('vcLiveTurn').value });
		}

		$('vcEngine').value = invoke.setting || 'auto';
		$('vcEngine').onchange = async () => {
			await luuGiong({ call_engine: $('vcEngine').value });
			renderVoiceCard(); // dòng "Đang dùng" và danh sách giọng đổi theo đường mới
		};

		// Bộ não trả lời nhanh của đường Cơ bản (cho phép tự chỉnh). Tự động
		// là bộ não đầu tiên đang sẵn trên gói (voice_brain.auto_brain); Bộ não chính là tin từ mic đi
		// như gõ chữ (mode standard). ChatGPT Live không dùng ô này: ChatGPT tự nghe và tự trả lời.
		// cả khối (bộ não + Model) CHỈ hiện khi đường đang dùng THẬT là Cơ bản, kể cả khi Tự
		// động rơi xuống Cơ bản. Góp ý: đường gọi ChatGPT Live mà ô dưới ghi Antigravity
		// thì đọc như Antigravity đang trả lời, trong khi câu trả lời vẫn là ChatGPT.
		const brainEl = $('vcBrainBox');
		if (brainEl) brainEl.hidden = !simple;
		const brainPicker = $('vcBrain');
		const picks = obj.brain_choices || [];
		const currentBrain = vv.mode === 'standard' ? 'main' : vv.brain_provider || 'auto';
		const autoChoose = picks.find((btn) => btn.id === obj.brain_auto);
		brainPicker.innerHTML =
			opt(
				'auto',
				autoChoose
					? t('settings.vc_brain_auto_pick', { brain: autoChoose.label })
					: t('settings.vc_brain_auto'),
				currentBrain,
			) +
			opt('main', t('settings.vc_brain_main'), currentBrain) +
			picks
				.map((btn) =>
					opt(
						btn.id,
						btn.available ? btn.label : t('settings.vc_brain_unavailable', { brain: btn.label }),
						currentBrain,
					),
				)
				.join('');
		brainPicker.onchange = async () => {
			const v = brainPicker.value;
			const vendor = v === 'auto' || v === 'main' ? '' : v;
			if (v === 'main') await luuGiong({ mode: 'standard', brain_provider: '' });
			else await luuGiong({ mode: 'fast', brain_provider: vendor });
			renderVoiceCard(); // dòng "Đang dùng" và ô Model đổi theo bộ não mới
		};

		// Model của bộ não đang dùng. Mỗi bộ não nhớ model riêng (brain_models), vì tên model
		// chỉ có nghĩa với đúng hãng của nó. Tự động thì chỉnh model của bộ não máy đang chọn. Danh
		// sách tải riêng cho đúng một bộ não (/voice/brain-models): `agy models` có khi tới 30 giây.
		const modelRow = $('vcBrainModelRow'),
			modelPicker = $('vcBrainModel');
		const modelOf =
			currentBrain === 'main' ? '' : currentBrain === 'auto' ? obj.brain_auto || '' : currentBrain;
		let activeModel = (vv.brain_models || {})[modelOf] || '';
		const populateModels = (arr, busy) => {
			const choose = picks.find((btn) => btn.id === modelOf) || {};
			const spec = choose.default_model
				? t('settings.vc_brain_model_default_named', { model: choose.default_model })
				: t('settings.vc_brain_model_default');
			const keys = arr.map((match) => match.id);
			// Model đã lưu mà danh sách không còn (hãng đổi tên, gói bị bớt): vẫn hiện để người dùng thấy và đổi.
			const absent =
				activeModel && !keys.includes(activeModel)
					? opt(
							activeModel,
							busy ? activeModel : t('settings.vc_brain_model_missing', { model: activeModel }),
							activeModel,
						)
					: '';
			modelPicker.innerHTML =
				opt('', spec, activeModel) +
				absent +
				arr.map((match) => opt(match.id, match.label || match.id, activeModel)).join('') +
				(busy
					? `<option value="" disabled>${esc(t('settings.vc_brain_model_loading'))}</option>`
					: '');
		};
		modelRow.hidden = !modelOf;
		if (modelOf && simple) {
			// khối đang ẩn thì đừng chạy `agy models` (có khi 30 giây)
			populateModels([], true);
			modelPicker.onchange = () => {
				activeModel = modelPicker.value;
				return luuGiong({ brain_model_for: modelOf, brain_model: activeModel });
			};
			// Không await: các ô bên dưới phải dùng được ngay trong lúc chờ danh sách.
			fetch('/voice/brain-models?provider=' + encodeURIComponent(modelOf), { cache: 'no-store' })
				.then((resp) => resp.json())
				.catch(() => null)
				.then((modelList) => {
					if (generation === _renderGen)
						populateModels((modelList && modelList.ok && modelList.models) || [], false);
				});
		}

		// ElevenLabs: key chỉ gửi khi gõ key MỚI (ô để trống là giữ key cũ), Voice ID lưu khi rời ô.
		$('vcElKey').onchange = async () => {
			const k = $('vcElKey').value.trim();
			if (!k) return;
			const resp = await luuGiong({ elevenlabs_key: k });
			if (resp && resp.ok) {
				$('vcElKey').value = '';
				speech.elevenlabs_key_set = true;
				$('vcElKeySet').hidden = false;
				loadElevenVoices();
			}
		};
		$('vcElVoice').onchange = () => luuGiong({ elevenlabs_voice: $('vcElVoice').value.trim() });
		// the account's voices by name, the raw Voice ID box only when the list cannot load.
		const elevenSel = $('vcElVoiceSel'),
			elevenMsg = $('vcElVoiceMsg');
		function loadElevenVoices() {
			if (!speech.elevenlabs_key_set) return;
			elevenMsg.textContent = t('settings.vc_el_loading');
			fetch('/voice/elevenlabs/voices', { cache: 'no-store' })
				.then((resp) => resp.json())
				.catch(() => null)
				.then((data) => {
					if (generation !== _renderGen) return;
					if (!data || !data.ok || !(data.voices || []).length) {
						elevenSel.hidden = true;
						$('vcElVoice').hidden = false;
						elevenMsg.textContent = (data && data.error) || t('settings.vc_el_load_fail');
						return;
					}
					const cur = speech.elevenlabs_voice || '';
					const row = (val) =>
						opt(
							val.id,
							[val.name, [val.gender, val.accent].filter(Boolean).join(', ')]
								.filter(Boolean)
								.join(' · '),
							cur,
						);
					const own = data.voices.filter((val) => val.category !== 'premade'),
						builtIn = data.voices.filter((val) => val.category === 'premade');
					const familiar = data.voices.some((val) => val.id === cur);
					elevenSel.innerHTML =
						(cur && !familiar ? opt(cur, t('settings.vc_el_custom', { id: cur }), cur) : '') +
						(own.length
							? `<optgroup label="${esc(t('settings.vc_el_mine'))}">${own.map(row).join('')}</optgroup>`
							: '') +
						(builtIn.length
							? `<optgroup label="${esc(t('settings.vc_el_premade'))}">${builtIn.map(row).join('')}</optgroup>`
							: '');
					if (!cur) elevenSel.value = data.voices[0].id;
					elevenSel.hidden = false;
					$('vcElVoice').hidden = true;
					elevenMsg.textContent = '';
				});
		}
		elevenSel.onchange = () => {
			speech.elevenlabs_voice = elevenSel.value;
			$('vcElVoice').value = elevenSel.value;
			return luuGiong({ elevenlabs_voice: elevenSel.value });
		};
		const EL_MODEL_LABEL = {
			eleven_flash_v2_5: 'settings.vc_el_model_flash',
			eleven_v3: 'settings.vc_el_model_v3',
			eleven_turbo_v2_5: 'settings.vc_el_model_turbo',
			eleven_multilingual_v2: 'settings.vc_el_model_v2',
		};
		const elevenModels = (speech.elevenlabs_models || []).filter((match) => match.id);
		const elevenModelNow = speech.elevenlabs_model || 'eleven_flash_v2_5';
		$('vcElModel').innerHTML = elevenModels
			.map((match) =>
				opt(
					match.id,
					EL_MODEL_LABEL[match.id] ? t(EL_MODEL_LABEL[match.id]) : match.id,
					elevenModelNow,
				),
			)
			.join('');
		$('vcElModel').onchange = () => luuGiong({ elevenlabs_model: $('vcElModel').value });
		if (!$('vcEleven').hidden) loadElevenVoices();

		// Lỗi gần nhất khiến câu nói rơi về bộ não chính (server nhớ tới khi một lượt chạy tốt).
		// Không có dòng này thì người dùng chỉ thấy mic "đi thẳng vào bộ não chính" mà không biết vì sao.
		const lineEl = obj.last_error || {},
			elevenErr = $('v2LastErr');
		elevenErr.hidden = !lineEl.error;
		if (lineEl.error) {
			const phut = Math.max(0, Math.round((Date.now() / 1000 - Number(lineEl.at || 0)) / 60));
			elevenErr.innerHTML =
				WARN_ICON +
				' ' +
				esc(
					t('settings.v2_last_error', {
						brain: lineEl.label || lineEl.provider || '?',
						error: lineEl.error,
						min: phut,
					}),
				);
		}
	}

	const SHARE_PER_PAGE = 20;
	// Ô tìm hiện từ link thứ HAI (có thêm tìm kiếm và phân trang).
	const SHARE_SEARCH_MIN = 1;

	async function renderSharePage(el) {
		const generation = _renderGen;
		const state = { query: '', filter: 'all', sort: 'new', page: 0 };
		try {
			const stored = JSON.parse(localStorage.getItem('naota.share.view') || '{}');
			if (['all', 'file', 'chat', 'unseen'].indexOf(stored.filter) >= 0)
				state.filter = stored.filter;
			if (['new', 'views', 'recent'].indexOf(stored.sort) >= 0) state.sort = stored.sort;
		} catch {}
		el.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		let links = [];
		try {
			const resp = await fetch('/share/list');
			const data = await resp.json();
			links = (data && data.items) || [];
		} catch {
			el.innerHTML = `<div class="settings-page"><div class="settings-card compact"><p>${esc(t('app.err_net'))}</p></div></div>`;
			return;
		}
		if (generation !== _renderGen) return;
		const stats = (match) => match.stats || { views: 0, visitors: 0, last: 0, week: 0, days: [] };
		const num = (count) => Number(count || 0).toLocaleString();
		draw();

		function remember() {
			try {
				localStorage.setItem(
					'naota.share.view',
					JSON.stringify({ filter: state.filter, sort: state.sort }),
				);
			} catch {}
		}
		function plain(val) {
			return String(val || '')
				.normalize('NFD')
				.replace(/[̀-ͯ]/g, '')
				.replace(/[đĐ]/g, 'd')
				.toLowerCase();
		}
		function visible() {
			const tokens = plain(state.query).trim().split(/\s+/).filter(Boolean);
			let result = links.filter((match) => {
				if (state.filter === 'file' && match.loai === 'hoi_thoai') return false;
				if (state.filter === 'chat' && match.loai !== 'hoi_thoai') return false;
				if (state.filter === 'unseen' && stats(match).views > 0) return false;
				if (!tokens.length) return true;
				const hay = plain((match.ten || '') + ' ' + (match.path || '') + ' ' + (match.slug || ''));
				return tokens.every((ww) => hay.indexOf(ww) >= 0);
			});
			const via = {
				new: (anchor, btn) => (btn.tao_luc || 0) - (anchor.tao_luc || 0),
				views: (anchor, btn) =>
					stats(btn).views - stats(anchor).views || (btn.tao_luc || 0) - (anchor.tao_luc || 0),
				recent: (anchor, btn) =>
					(stats(btn).last || 0) - (stats(anchor).last || 0) ||
					(btn.tao_luc || 0) - (anchor.tao_luc || 0),
			}[state.sort];
			return result.slice().sort(via);
		}

		function draw() {
			if (!links.length) {
				el.innerHTML = `<div class="settings-page"><div class="settings-card compact">
          <p>${esc(t('share.empty'))}</p></div></div>`;
				return;
			}
			const JI = window.NaotaInfo;
			const infoBtn = () => (JI ? JI.btn(t('info.more')) : '');
			const infoBody = (hh) => (JI ? JI.body(hh) : '<div class="info-body">' + hh + '</div>');
			const sum = links.reduce((str, match) => str + stats(match).views, 0);
			const weekNo = links.reduce((str, match) => str + stats(match).week, 0);
			const showSearch = links.length > SHARE_SEARCH_MIN;
			const chip = (value, k) =>
				`<button type="button" class="share-chip${state.filter === value ? ' on' : ''}" data-share-filter="${value}" aria-pressed="${state.filter === value}">${esc(t(k))}</button>`;
			const opt = (value, k) =>
				`<option value="${value}"${state.sort === value ? ' selected' : ''}>${esc(t(k))}</option>`;
			el.innerHTML = `<div class="settings-page"><div class="settings-card share-card">
        <div class="share-sum"> <span class="share-stat"><b class="share-total">${links.length}</b> ${esc(t('share.live_links'))}</span>
          <span class="share-stat">${ic('eye')}<b>${num(sum)}</b> ${esc(t('share.views'))}</span>
          <span class="share-stat">${ic('trending-up')}<b>${num(weekNo)}</b> ${esc(t('share.in_7_days'))}</span>
          ${infoBtn()} </div> ${infoBody(esc(t('share.warn')) + '<br><br>' + esc(t('share.stats_info')))}
        ${
					showSearch
						? `<input id="shareSearch" class="share-search" type="search" spellcheck="false"
          autocomplete="off" placeholder="${esc(t('share.search_ph'))}" value="${esc(state.query)}">`
						: ''
				}
        <div class="share-tools"> <div class="share-chips" role="group">${chip('all', 'share.f_all')}${chip('file', 'share.f_file')}${chip('chat', 'share.f_chat')}${chip('unseen', 'share.f_unseen')}</div>
          <label class="share-sort">${ic('arrow-up-down')}<select id="shareSort" aria-label="${esc(t('share.sort'))}">${opt('new', 'share.s_new')}${opt('views', 'share.s_views')}${opt('recent', 'share.s_recent')}</select></label>
        </div> <div class="share-count" id="shareCount"></div> <div class="share-list" id="shareList"></div> </div></div>`;
			drawList();
			const pane = el.querySelector('#shareSearch');
			if (pane)
				pane.oninput = () => {
					state.query = pane.value;
					state.page = 0;
					drawList();
				};
			el.querySelectorAll('[data-share-filter]').forEach((btn) => {
				btn.onclick = () => {
					state.filter = btn.dataset.shareFilter;
					state.page = 0;
					remember();
					draw();
				};
			});
			const picker = el.querySelector('#shareSort');
			if (picker)
				picker.onchange = () => {
					state.sort = picker.value;
					state.page = 0;
					remember();
					drawList();
				};
		}

		// Filter, sort, then page with the shared pager (window.NaotaPager, same as Skills and the log panel).
		function drawList() {
			const pane = el.querySelector('#shareList');
			if (!pane) return;
			const lines = visible();
			const total = el.querySelector('#shareCount');
			if (total)
				total.textContent =
					state.query.trim() || state.filter !== 'all'
						? t('share.count', { so: lines.length, tong: links.length })
						: '';
			const blank = `<div class="share-empty">${esc(t('share.no_match'))}</div>`;
			const PV = (typeof window !== 'undefined' && window.NaotaPager) || null;
			if (PV) {
				PV(pane, lines, SHARE_PER_PAGE, (pg) => pg.map(row).join(''), blank, {
					page: state.page,
					onPage: (entry) => {
						state.page = entry;
					},
				});
			} else {
				pane.innerHTML = lines.length ? lines.map(row).join('') : blank;
			}
			pane.onclick = (ev) => {
				const btn =
					ev && ev.target && ev.target.closest
						? ev.target.closest(
								'[data-share-revoke],[data-share-copy],[data-share-qr],[data-share-edit]',
							)
						: null;
				if (!btn || btn.disabled) return undefined;
				if (btn.dataset.shareRevoke) return revoke(btn);
				if (btn.dataset.shareCopy) return copy(btn);
				if (btn.dataset.shareQr) return qr(btn.dataset.shareQr);
				return edit(btn.dataset.shareEdit);
			};
		}

		function ago(section) {
			const str = Math.max(0, Date.now() / 1000 - section);
			if (str < 60) return t('share.ago_now');
			if (str < 3600) return t('share.ago_min', { n: Math.floor(str / 60) });
			if (str < 86400) return t('share.ago_hour', { n: Math.floor(str / 3600) });
			if (str < 30 * 86400) return t('share.ago_day', { n: Math.floor(str / 86400) });
			return when(section);
		}
		function when(section) {
			try {
				return new Date(section * 1000).toLocaleDateString();
			} catch {
				return '';
			}
		}
		function spark(dayCount) {
			const upper = Math.max.apply(null, (dayCount || []).concat([0]));
			if (!upper) return '';
			return `<span class="share-spark" title="${esc(t('share.chart'))}" aria-hidden="true">${dayCount
				.map(
					(count) =>
						`<i style="height:${count ? Math.max(12, Math.round((count / upper) * 100)) : 4}%"${count ? '' : ' class="z"'}></i>`,
				)
				.join('')}</span>`;
		}

		function row(match) {
			const href = location.origin + match.url;
			const name =
				match.ten ||
				String(match.path || '')
					.split('/')
					.pop() ||
				match.path;
			const stat = stats(match);
			const chatEl = match.loai === 'hoi_thoai';
			const spot = chatEl
				? ic('messages-square') + ' ' + esc(t('share.chat_label'))
				: esc(match.path || '');
			const visited = stat.views
				? `<span class="share-views">${ic('eye')}<b>${num(stat.views)}</b></span>` +
					`<span>${esc(t('share.visitors', { n: num(stat.visitors) }))}</span>` +
					`<span>${esc(t('share.week', { n: num(stat.week) }))}</span>` +
					(stat.last ? `<span>${esc(t('share.last_seen', { t: ago(stat.last) }))}</span>` : '')
				: `<span class="share-views none">${ic('eye-off')}${esc(t('share.never'))}</span>`;
			const b = (attribute, value, glyph, k, klass) =>
				`<button type="button" class="share-ib${klass ? ' ' + klass : ''}" ${attribute}="${esc(value)}" aria-label="${esc(t(k) + ': ' + name)}" title="${esc(t(k))}">${ic(glyph)}</button>`;
			return `<div class="share-row" data-token="${esc(match.token)}">
        <div class="share-info"> <div class="share-name">${esc(name)}</div> <div class="share-path">${spot}${match.tao_luc ? ' · ' + esc(when(match.tao_luc)) : ''}</div>
          <a class="share-url" href="${esc(href)}" target="_blank" rel="noopener">${esc(href)}</a>
          <div class="share-meta">${visited}${spark(stat.days)}</div>
        </div> <div class="share-acts"> <a class="share-ib" href="${esc(href)}" target="_blank" rel="noopener" aria-label="${esc(t('share.a_open') + ': ' + name)}" title="${esc(t('share.a_open'))}">${ic('external-link')}</a>
          ${b('data-share-copy', href, 'copy', 'share.a_copy')}
          ${b('data-share-qr', match.token, 'qr-code', 'share.a_qr')}
          ${b('data-share-edit', match.token, 'pencil', 'share.a_edit')}
          ${b('data-share-revoke', match.token, 'trash-2', 'share.a_revoke', 'bad')}
        </div> </div>`;
		}

		function copy(b) {
			const href = b.dataset.shareCopy;
			const done = () => {
				b.innerHTML = ic('check');
				b.classList.add('ok');
				b.title = t('common.copied');
				setTimeout(() => {
					b.innerHTML = ic('copy');
					b.classList.remove('ok');
					b.title = t('share.a_copy');
				}, 1400);
			};
			writeClipboard(href, done);
		}
		function copyText(href, btn) {
			writeClipboard(href, () => {
				const before = btn.innerHTML;
				btn.innerHTML = ic('check') + ' ' + esc(t('common.copied'));
				setTimeout(() => {
					btn.innerHTML = before;
				}, 1400);
			});
		}
		function writeClipboard(href, finished) {
			if (navigator.clipboard && window.isSecureContext) {
				navigator.clipboard
					.writeText(href)
					.then(finished)
					.catch(() => {});
			} else {
				const opt = document.createElement('textarea');
				opt.value = href;
				document.body.appendChild(opt);
				opt.select();
				try {
					document.execCommand('copy');
					finished();
				} catch {}
				opt.remove();
			}
		}

		function qr(token) {
			const match = links.find((val) => val.token === token);
			if (!match) return;
			const href = location.origin + match.url;
			const src = (format, download) =>
				'/share/qr?token=' +
				encodeURIComponent(token) +
				'&origin=' +
				encodeURIComponent(location.origin) +
				'&fmt=' +
				format +
				(download ? '&dl=1' : '');
			const dlg = document.createElement('div');
			dlg.className = 'share-dlg-wrap';
			dlg.innerHTML = `<div class="share-dlg-scrim" data-dlg="close"></div>
        <div class="share-dlg share-qr-dlg" role="dialog" aria-modal="true" aria-label="${esc(t('share.qr_title'))}">
          <div class="share-dlg-h"><b>${esc(match.ten || t('share.qr_title'))}</b>
            <button type="button" class="share-ib" data-dlg="close" aria-label="${esc(t('common.cancel'))}">${ic('x')}</button></div>
          <img class="share-qr-img" src="${esc(src('svg'))}" alt="${esc(t('share.qr_title') + ': ' + href)}" width="240" height="240">
          <div class="share-qr-url">${esc(href)}</div>
          <div class="share-dlg-acts"> <button type="button" class="gcard-btn ghost" data-dlg="copy">${ic('copy')} ${esc(t('share.a_copy'))}</button>
            <a class="gcard-btn" data-dlg="png" href="${esc(src('png', true))}" download>${ic('download')} ${esc(t('share.qr_png'))}</a>
          </div> </div>`;
			document.body.appendChild(dlg);
			const close = () => {
				document.removeEventListener('keydown', onKey);
				dlg.remove();
			};
			const onKey = (ev) => {
				if (ev.key === 'Escape') close();
			};
			document.addEventListener('keydown', onKey);
			dlg.querySelectorAll('[data-dlg="close"]').forEach((val) => {
				val.onclick = close;
			});
			const copy = dlg.querySelector('[data-dlg="copy"]');
			if (copy) copy.onclick = () => copyText(href, copy);
		}

		function edit(token) {
			const m = links.find((val) => val.token === token);
			if (!m) return;
			const dlg = document.createElement('div');
			dlg.className = 'share-dlg-wrap';
			dlg.innerHTML = `<div class="share-dlg-scrim" data-dlg="close"></div>
        <div class="share-dlg" role="dialog" aria-modal="true" aria-label="${esc(t('share.edit_title'))}">
          <div class="share-dlg-h"><b>${esc(t('share.edit_title'))}</b>
            <button type="button" class="share-ib" data-dlg="close" aria-label="${esc(t('common.cancel'))}">${ic('x')}</button></div>
          <label class="share-fld"><span>${esc(t('share.f_name'))}</span>
            <input type="text" data-dlg-name="1" maxlength="120" value="${esc(m.ten || '')}" placeholder="${esc(t('share.f_name_ph'))}"></label>
          <label class="share-fld"><span>${esc(t('share.f_slug'))}</span>
            <span class="share-slug"><span class="share-slug-pre">/s/</span> <input type="text" data-dlg-slug="1" maxlength="64" spellcheck="false" autocapitalize="off" autocomplete="off" value="${esc(m.slug || '')}" placeholder="${esc(t('share.f_slug_ph'))}"></span></label>
          <div class="share-dlg-note">${esc(t('share.slug_note'))}</div>
          <div class="share-dlg-note">${esc(t('share.token_url'))}: <span class="share-tok">${esc(location.origin + (m.token_url || '/s/' + m.token))}</span></div>
          <div class="share-dlg-err" data-dlg-err="1" role="alert"></div> <div class="share-dlg-acts"> <button type="button" class="gcard-btn ghost" data-dlg="close">${esc(t('common.cancel'))}</button>
            <button type="button" class="gcard-btn" data-dlg="save">${esc(t('common.save'))}</button>
          </div> </div>`;
			document.body.appendChild(dlg);
			const nameIn = dlg.querySelector('[data-dlg-name]');
			const slugIn = dlg.querySelector('[data-dlg-slug]');
			const err = dlg.querySelector('[data-dlg-err]');
			const close = () => {
				document.removeEventListener('keydown', onKey);
				dlg.remove();
			};
			const onKey = (ev) => {
				if (ev.key === 'Escape') close();
				else if (ev.key === 'Enter' && ev.target && ev.target.tagName === 'INPUT') save();
			};
			document.addEventListener('keydown', onKey);
			dlg.querySelectorAll('[data-dlg="close"]').forEach((val) => {
				val.onclick = close;
			});
			const saveBtn = dlg.querySelector('[data-dlg="save"]');
			if (saveBtn) saveBtn.onclick = () => save();
			if (nameIn && nameIn.focus) nameIn.focus();
			async function save() {
				if (saveBtn) saveBtn.disabled = true;
				try {
					const resp = await (
						await fetch('/share/rename', {
							method: 'POST',
							headers: { 'Content-Type': 'application/json' },
							body: JSON.stringify({
								token,
								nhan: nameIn ? nameIn.value : m.ten,
								slug: slugIn ? slugIn.value : m.slug,
							}),
						})
					).json();
					if (resp && resp.ok) {
						m.ten = resp.ten;
						m.slug = resp.slug || '';
						if (resp.url) m.url = resp.url;
						close();
						drawList();
						return;
					}
					if (err) err.textContent = (resp && resp.error) || t('share.rename_fail');
				} catch {
					if (err) err.textContent = t('share.rename_fail');
				}
				if (saveBtn) saveBtn.disabled = false;
			}
		}

		async function revoke(btn) {
			const tok = btn.dataset.shareRevoke;
			const match = links.find((val) => val.token === tok);
			if (!window.confirm(t('share.revoke_ask', { ten: (match && match.ten) || tok }))) return;
			btn.disabled = true;
			try {
				await fetch('/share/revoke', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ token: tok }),
				});
				links = links.filter((val) => val.token !== tok);
				draw();
			} catch {
				btn.disabled = false;
			}
		}
	}

	async function renderPetPage(node) {
		const generation = _renderGen;
		parkQuickSet();
		node.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const str = await freshSettings();
		if (generation !== _renderGen) return;
		// MỘT CỘT, không phải lưới hai ô. Đã chốt: kiểu hai hàng hai ô trên điện
		// thoại rất khó xem, và trang này hay được mở trên điện thoại (chỉnh con pet đang nằm ở
		// mép màn hình đó). Một cột thì thứ tự đọc trên mọi khổ màn là như nhau.
		node.innerHTML =
			'<div class="settings-page"><div class="settings-group-body pet-page-body" id="petPageBody"></div>' +
			'<div class="settings-group-body pet-page-body" id="petMenuBody"></div></div>';
		renderPetCard(node.querySelector('#petPageBody'), (str.dashboard || {}).pet);
		// Mascot menu (pet-menu.js): add features and reorder them, last on the page. Its own host, so redrawing the
		// look editor above never throws away a menu draft.
		if (window.NaotaPetMenu) window.NaotaPetMenu.renderSettings(node.querySelector('#petMenuBody'));
	}

	function renderPetCard(host, fromServer) {
		if (!host) return;
		const P = window.NaotaPet;
		if (!P) {
			// pet.js chưa nạp (cache index.html cũ)
			host.innerHTML = `<div class="settings-card compact"><p>${esc(t('settings.pet_missing'))}</p></div>`;
			return;
		}
		if (fromServer) P.hydrate(fromServer);
		// Bộ chỉnh diện mạo (hình dáng, cỡ, màu thân, màu mắt, cỡ mắt) nằm ở pet.js, dùng CHUNG
		// với cài đặt avatar trợ lý: hai chỗ là một bộ, không lệch nhau được. Ở đây chỉ
		// còn khối nút Lưu / Tắt / Đặt lại.
		// Kích cỡ và cỡ mắt là THANH TRƯỢT: lúc kéo (tam = true) con pet đổi ngay nhưng chưa ghi
		// máy chủ, thả tay mới ghi. Màu thân và màu mắt có thêm ô TỰ CHỌN kèm ô gõ mã màu.
		// image: the "Own picture" block (upload, back to the Naota face, use as tab icon) sits first on this page only.
		const OPTS_ED = { size: true, vanh: true, image: true };
		const ve = () => {
			const current = P.get();
			// Thứ tự: HÌNH DÁNG trước (thứ người ta tới đây để đổi), rồi cỡ, màu, màu mắt, và CUỐI
			// CÙNG mới tới khối nút Lưu / Tắt / Đặt lại.
			// What the pet does and how to handle it fold into (i) by the heading. Tests run
			// this body on its own, so the (i) helpers are local copies here.
			const JI = window.NaotaInfo;
			const infoBtn = () => (JI ? JI.btn(t('info.more')) : '');
			const infoBody = (hh) => (JI ? JI.body(hh) : '<div class="info-body">' + hh + '</div>');
			host.innerHTML = `<div class="settings-card"><div class="pet-editor" data-pet-editor>${P.editorHtml(current, OPTS_ED)}</div></div>
      <div class="settings-card">
        <div class="settings-card-head"><b>${esc(t(current.enabled ? 'settings.pet_state_on' : 'settings.pet_state_off'))}${infoBtn()}</b></div>
        ${infoBody(esc(t('settings.pet_desc')) + '<br>' + esc(t('settings.pet_hint')))}
        <div class="js-actions"> <button class="gcard-btn" id="setPetSave">${SAVE_ICON} ${esc(t('settings.pet_save'))}</button>
          <button class="gcard-btn ${current.enabled ? 'ghost' : ''}" id="setPetToggle">${esc(current.enabled ? t('settings.pet_off') : t('settings.pet_on'))}</button>
          <button class="gcard-btn ghost" id="setPetReset">${esc(t('settings.pet_reset'))}</button>
        </div> <div class="gcard-meta" id="setPetStatus"></div>
      </div>`;
			// Nút Lưu. Mỗi cú bấm chọn hình/cỡ/màu đã tự gửi lên máy chủ rồi, nên nút này KHÔNG
			// phải chỗ duy nhất để lưu - nó là chỗ NÓI RA kết quả: đã vào máy chủ thật hay chưa.
			// Trước đây không có gì trả lời câu đó, nên một khoá bị bộ lọc phía server bỏ qua thì
			// im lặng tuyệt đối cho tới lần tải lại trang sau.
			const speechToText = host.querySelector('#setPetStatus');
			host.querySelector('#setPetSave').onclick = async (ev) => {
				const button = ev.currentTarget;
				button.disabled = true;
				speechToText.textContent = t('settings.pet_saving');
				const resp = await P.luu();
				button.disabled = false;
				if (resp.ok) {
					speechToText.innerHTML = OK_ICON + ' ' + esc(t('settings.pet_saved'));
					return;
				}
				// Khoá nào không vào được thì gọi tên nó ra: "không lưu được" chung chung thì người
				// dùng không biết bỏ cái gì đi cho xong.
				speechToText.innerHTML = Icons.warn(
					t('settings.pet_save_fail') + (resp.lech.length ? ' (' + resp.lech.join(', ') + ')' : ''),
				);
			};
			host.querySelector('#setPetToggle').onclick = () => {
				P.setEnabled(!current.enabled);
				ve();
			};
			host.querySelector('#setPetReset').onclick = () => {
				P.setCfg({
					shape: 'square',
					palette: 'naota',
					size: 72,
					side: 'right',
					pos: 0.62,
					eye: 'den',
					eyeSize: 1,
					enabled: true,
					image: '',
					favicon: true,
				});
				ve();
			};
			P.editorBind(
				host.querySelector('[data-pet-editor]'),
				current,
				(diff, tam) => P.setCfg(diff, tam),
				OPTS_ED,
			);
		};
		ve();
	}

	// TÔNG MÀU: Tối / Sáng / Tự động theo giờ. Mọi thứ nằm ở theme.js và localStorage
	// của MÁY NÀY, không gọi server: điện thoại để tự động còn máy bàn ghim tối là hợp lệ. Thẻ tự
	// vẽ lại khi tông đổi từ chỗ khác (nút trên thanh trên cùng, đồng hồ tự động, tab khác), nên
	// dòng "bây giờ đang nền..." không bao giờ nói sai tông đang thấy.
	function themeNowText(TT) {
		const index = TT.nextChange();
		if (!index) return t('settings.theme.now_flat');
		const lightMode = TT.isLight();
		return t('settings.theme.now_auto', {
			cur: t(lightMode ? 'settings.theme.cur_light' : 'settings.theme.cur_dark'),
			next: t(lightMode ? 'settings.theme.cur_dark' : 'settings.theme.cur_light'),
			at: index,
		});
	}
	function renderThemeBox(pane) {
		const TT = window.naotaTheme;
		if (!pane || !TT || !TT.mode) return;
		const kind = TT.mode();
		const plan = TT.schedule();
		// Khoá viết rõ từng cái (không ghép chuỗi) để test_i18n soát được chúng có trong từ điển.
		const segButton = (
			value,
			lbl,
			data,
		) => `<button type="button" class="seg-btn ${kind === value ? 'sel' : ''}" data-theme-mode="${value}"
      aria-pressed="${kind === value}"><span class="seg-lb">${esc(lbl)}</span>
      <span class="seg-d">${esc(data)}</span></button>`;
		const current = kind === 'auto' ? themeNowText(TT) : '';
		// (i) helpers as local copies: a test runs this body on its own.
		const JI = window.NaotaInfo;
		const infoBtn = () => (JI ? JI.btn(t('info.more')) : '');
		const infoBody = (hh) => (JI ? JI.body(hh) : '<div class="info-body">' + hh + '</div>');
		// Hai ô giờ chỉ VẼ khi đang tự động, không dùng thuộc tính hidden: .qs-field là flex và
		// display của nó đè hidden (đã cắn một lần ở thẻ giọng nói).
		pane.innerHTML = `
      <div class="popover-label">${esc(t('settings.theme.title'))}${infoBtn()}</div>
      ${infoBody(esc(t('settings.theme.hint')))}
      <div class="seg" role="group" aria-label="${esc(t('settings.theme.title'))}">
        ${segButton('dark', t('settings.theme.dark'), t('settings.theme.dark_d'))}
        ${segButton('light', t('settings.theme.light'), t('settings.theme.light_d'))}
        ${segButton('auto', t('settings.theme.auto'), t('settings.theme.auto_d'))}
      </div> ${
				kind === 'auto'
					? `
      <div class="qs-field">
        <label class="qs-lbl" for="vpThemeLight">${esc(t('settings.theme.light_from'))}</label>
        <input type="time" class="js-input" id="vpThemeLight" value="${esc(plan.light)}">
      </div> <div class="qs-field">
        <label class="qs-lbl" for="vpThemeDark">${esc(t('settings.theme.dark_from'))}</label>
        <input type="time" class="js-input" id="vpThemeDark" value="${esc(plan.dark)}">
      </div> <div class="qs-hint" role="status">${esc(current)}</div>`
					: ''
			}`;
		pane.querySelectorAll('[data-theme-mode]').forEach((btn) => {
			btn.onclick = () => TT.setMode(btn.dataset.themeMode); // sự kiện naota-theme-change vẽ lại thẻ
		});
		const inLight = pane.querySelector('#vpThemeLight');
		const inDark = pane.querySelector('#vpThemeDark');
		const saveSchedule = () => {
			if (!TT.setSchedule(inLight.value, inDark.value)) {
				toast(t('settings.theme.bad_time'), true);
				return;
			}
			// Ô giờ còn giữ con trỏ nên thẻ không vẽ lại (xem bộ nghe bên dưới): chỉ thay dòng trạng thái.
			const stat = pane.querySelector('[role=status]');
			if (stat) stat.textContent = themeNowText(TT);
		};
		if (inLight) inLight.onchange = saveSchedule;
		if (inDark) inDark.onchange = saveSchedule;
	}
	// Đăng ký MỘT lần cho cả phiên; thẻ không có trên trang thì bỏ qua. Đang gõ dở ô giờ thì
	// không vẽ lại, kẻo đồng hồ tự động hay tab khác giật mất ô người dùng đang sửa.
	window.addEventListener('naota-theme-change', () => {
		const pane = document.getElementById('vpThemeBox');
		if (!pane || (pane.contains(document.activeElement) && document.activeElement.type === 'time'))
			return;
		renderThemeBox(pane);
	});

	async function renderSettingsPage(node) {
		const tabList = ['general', 'voice', 'pet', 'usage'];
		const tabName = Alpine.store('nav').settingsTab || 'general';
		node.innerHTML = `<div class="settings-tabs-page">
      <div class="settings-tabs" role="tablist" aria-label="${esc(t('page.settings.label'))}">
        ${tabList
					.map(
						(key) => `<button type="button" role="tab" id="settings-tab-${key}"
          data-settings-tab="${key}" aria-controls="settings-panel" aria-selected="${key === tabName}"
          tabindex="${key === tabName ? 0 : -1}">${esc(t(`settings.tab.${key}`))}</button>`,
					)
					.join('')}
      </div> <section id="settings-panel" class="settings-tab-content" role="tabpanel"
        aria-labelledby="settings-tab-${tabName}" tabindex="0" data-settings-tab="${tabName}"></section>
    </div>`;
		const select = (key) => {
			navigateTo('settings', true, key);
			const button = document.getElementById('settings-tab-' + key);
			if (button) {
				button.focus({ preventScroll: true });
				button.scrollIntoView({ block: 'nearest', inline: 'nearest' });
			}
		};
		node.querySelectorAll('[role=tab]').forEach((button) => {
			button.onclick = () => select(button.dataset.settingsTab);
			button.onkeydown = (ev) => {
				const idx = tabList.indexOf(button.dataset.settingsTab);
				const following =
					ev.key === 'ArrowRight'
						? (idx + 1) % tabList.length
						: ev.key === 'ArrowLeft'
							? (idx + tabList.length - 1) % tabList.length
							: ev.key === 'Home'
								? 0
								: ev.key === 'End'
									? tabList.length - 1
									: -1;
				if (following >= 0) {
					ev.preventDefault();
					select(tabList[following]);
				}
			};
		});
		const pane = node.querySelector('#settings-panel');
		try {
			if (tabName === 'pet') await renderPetPage(pane);
			else if (tabName === 'usage') await renderUsage(pane);
			else await renderSettings(pane, tabName);
		} catch {
			if (pane.isConnected)
				pane.innerHTML = `<div class="cview-placeholder">${esc(t('app.err_net'))}</div>`;
		}
	}

	// Interface languages for the two pickers (Settings and the rail): the languages the server speaks
	// plus dashboard-only dictionaries, a community `dashboard/i18n/xx.json` (German).
	function uiLangChoices(str) {
		return (str && (str.ui_lang_list || str.lang_list)) || [];
	}

	function uiLangForServer(code, str) {
		const whole = (str && str.lang_list) || [];
		if (whole.some((ln) => ln.ma === code)) return code;
		return whole.some((ln) => ln.ma === 'en') ? 'en' : code;
	}

	async function renderSettings(node, tabName = 'general') {
		const generation = _renderGen; // chốt token: nếu user đổi trang trong lúc await → bỏ render này
		parkQuickSet(); // giữ #quickSet an toàn TRƯỚC khi ghi đè cviewBody
		node.innerHTML = `<div class="pg-loading pg-page">${esc(t('common.loading'))}</div>`;
		const str = await freshSettings();
		if (generation !== _renderGen) return; // đã sang trang khác → KHÔNG ghi đè trang mới bằng nội dung cũ
		const mdl = str.model || {};
		const tgram = str.telegram || {};
		const dash = str.dashboard || {};
		const showGraph = dash.graph_enabled !== false;
		const dropC2pa = !!(str.image || {}).strip_c2pa;
		const primaryProvId =
			mdl.main?.provider || (mdl.engine === 'openrouter' ? 'openrouter' : 'anthropic-cli');
		const mainProvider = (mdl.providers || []).find((entry) => entry.id === primaryProvId);
		const brainEngine =
			mainProvider?.label ||
			{
				'openrouter': 'OpenRouter',
				'openai': 'OpenAI API',
				'openai-oauth': 'ChatGPT OAuth',
				'anthropic-cli': 'Claude CLI',
			}[primaryProvId] ||
			primaryProvId;
		const currentModel =
			mdl.main?.model ||
			(primaryProvId === 'openrouter' ? mdl.openrouter_model : mdl.claude_model) ||
			t('common.default');
		const opt = (value, text, current) =>
			`<option value="${esc(value)}"${value === current ? ' selected' : ''}>${esc(text)}</option>`;
		// Language here is the INTERFACE's only (owner, 2026-11-15): Naota replies in the language of whoever writes,
		// like Claude or ChatGPT, so the "Naota replies in" picker is gone. A fixed reply language is said in the chat or
		// written in the profile.
		const lower = str.locale || {};
		const uiLang = (window.NaotaI18n && NaotaI18n.lang()) || 'vi';
		// Timezone: what "today", "yesterday", reminders and report periods mean for Naota. Lives with the language
		// pickers because both are "where and how I live", but it is saved separately (locale.tz), never inferred from language.
		const zoneName = lower.tz || (str.locale_fmt && str.locale_fmt.tz) || 'Asia/Ho_Chi_Minh';
		// MỘT thẻ cho cả hai ô ngôn ngữ. Trước là hai thẻ riêng nằm cạnh nhau trong lưới,
		// mỗi thẻ đúng một ô chọn - hai cái khung cho hai dòng chữ.
		const langMarkup = `
      <div class="qs-block">
        <div class="popover-label">${esc(t('settings.grp_lang'))}</div>
        <div class="qs-field">
          <label class="qs-lbl" for="vpUiLang">${esc(t('settings.ui_lang.title'))}${infoBtn()}</label>
          <select class="js-input" id="vpUiLang">
            ${uiLangChoices(str)
							.map((ln) => opt(ln.ma, ln.ten, uiLang))
							.join('')}
          </select> </div> ${infoBody(`${esc(t('settings.ui_lang.hint'))}
          <b>${esc(t('settings.ui_lang.beta'))}</b>`)}
        <div class="qs-field">
          <label class="qs-lbl" for="vpTz">${esc(t('settings.tz.title'))}${infoBtn()}</label>
          <select class="js-input" id="vpTz">
            ${window.NaotaTz ? NaotaTz.options(zoneName) : opt(zoneName, zoneName, zoneName)}
          </select> </div> ${infoBody(esc(t('settings.tz.hint')))}
        <div class="gcard-meta" id="vpTzNow"></div>
      </div>`;

		node.innerHTML = `<div class="settings-page">
      <div class="settings-group ts-box" data-settings-section="general" id="vpTextSizeBox"></div>
      <details class="settings-group" data-settings-section="general" open>
        <summary><span><b>${esc(t('settings.grp_system'))}</b><small>${esc(t('settings.grp_system_sub'))}</small></span><span class="settings-caret">${ic('chevron-down')}</span></summary>
        <div class="settings-group-body">
          <div class="settings-status-grid">
            <div><span>Engine</span><b>${esc(brainEngine)}</b></div>
            <div><span>Model</span><b>${esc(currentModel)}</b></div>
            <div><span>Workspace</span><b>${esc(str.workspace_name || 'NAOTA')}</b></div>
            <div><span>Telegram</span><b>${esc(tgram.enabled ? t('settings.on') : t('settings.off'))}</b></div>
          </div> <div class="settings-links">
            <button data-settings-go="models"><span>◈</span><b>${esc(t('page.models.label'))}</b><small>${esc(t('settings.link_models_sub'))}</small></button>
            <button data-settings-go="channels"><span>${ic('send')}</span><b>${esc(t('page.channels.label'))}</b><small>${esc(t('settings.link_channels_sub'))}</small></button>
          </div> </div> </details>

      <details class="settings-group" data-settings-section="general" open>
        <summary><span><b>${esc(t('settings.grp_ui'))}</b><small>${esc(t('settings.grp_ui_sub'))}</small></span><span class="settings-caret">${ic('chevron-down')}</span></summary>
        <div class="settings-group-body settings-two-col">
          <div class="settings-card">
            <div class="settings-card-head"><b>${esc(t('settings.graph'))}</b><span class="gcard-tag">${esc(showGraph ? t('settings.tag_on') : t('settings.tag_off'))}</span></div>
            <p>${esc(t('settings.graph_desc'))}</p>
            <div class="js-actions"> <button class="gcard-btn ${showGraph ? 'ghost' : ''}" id="setGraphToggle">${esc(showGraph ? t('settings.graph_off') : t('settings.graph_on'))}</button>
            </div> </div> <div class="settings-card">
            <div class="settings-card-head"><b>${esc(t('settings.migrate'))}${infoBtn()}</b></div>
            ${infoBody(esc(t('settings.migrate_desc')))}
            <button class="gcard-btn ghost" id="setBrainMigrate">${esc(t('settings.migrate_btn'))}</button>
            <div class="gcard-meta" id="setBrainMigrateResult"></div>
          </div> <div class="settings-card">
            <div class="settings-card-head"><b>${esc(t('settings.c2pa'))}${infoBtn()}</b><span class="gcard-tag">${esc(dropC2pa ? t('settings.c2pa_stripping') : t('settings.c2pa_keeping'))}</span></div>
            ${infoBody(esc(t('settings.c2pa_desc')))}
            <div class="js-actions"> <button class="gcard-btn ${dropC2pa ? 'ghost' : ''}" id="setC2paKeep">${esc(t('settings.c2pa_keep'))}</button>
              <button class="gcard-btn ${dropC2pa ? '' : 'ghost'}" id="setC2paStrip">${esc(t('settings.c2pa_strip'))}</button>
            </div> <div class="gcard-meta" id="setC2paMeta">${esc(
							dropC2pa ? t('settings.c2pa_meta_strip') : t('settings.c2pa_meta_keep'),
						)}</div>
          </div> </div> </details>

      <div class="cs-host"></div>

      <details class="settings-group" data-settings-section="general" id="setAutostartSec" style="display:none">
        <summary><span><b>${esc(t('settings.grp_autostart'))}</b><small>${esc(t('settings.grp_autostart_sub'))}</small></span><span class="settings-caret">${ic('chevron-down')}</span></summary>
        <div class="settings-group-body">
          <div class="settings-card compact">
            <div class="settings-card-head"><b>${esc(t('settings.autostart'))}</b><span class="gcard-tag" id="setAutoTag">…</span></div>
            <p id="setAutoMeta">${esc(t('settings.checking'))}</p>
            <button class="gcard-btn ghost" id="setAutoToggle" style="display:none"></button>
            <div class="gcard-meta" id="setAutoStatus"></div>
          </div> </div> </details>
    </div>`;
		// Text size box: drawn by text-size-box.js (lazy group "textsize"), so start-up does not carry it.
		if (window.NaotaNapCham)
			window.NaotaNapCham.goi('textsize', () =>
				window.NaotaTextSizeBox.render(node.querySelector('#vpTextSizeBox')),
			);
		const mount = node.querySelector('.cs-host');
		const params = document.getElementById('quickSet');
		if (params && mount) mount.appendChild(params); // nhúng bộ điều khiển cũ vào trang (giữ handler)
		// Phải chạy TRƯỚC vòng nối [data-settings-go] bên dưới: nút "Bật ngay" nằm trong khối vừa
		// nhúng, và nó dựa vào chính vòng đó để nối hành động chuyển trang.
		await renderTfaRow();
		if (generation !== _renderGen) return;
		// Khối tài khoản vừa nhúng do app.js nuôi, và đường vào trang này KHÔNG đi qua
		// openSettings() - không gọi cái này thì ô "Tài khoản" trống trơn, ô mật khẩu hiện tại
		// không hiện ra, và nút Lưu tưởng là chưa có tài khoản nên bấm không ăn.
		if (window.__naotaRefreshAuthRow) {
			try {
				await window.__naotaRefreshAuthRow();
			} catch {}
		}
		if (generation !== _renderGen) return;
		if (
			tabName === 'general' &&
			params &&
			!params.dataset.generalReady &&
			window.__naotaRefreshExtras
		) {
			try {
				window.__naotaRefreshExtras();
				params.dataset.generalReady = 'true';
			} catch {}
		}
		const langHost = document.getElementById('replyLangHost');
		if (langHost) {
			langHost.innerHTML = `<div class="qs-block" id="vpThemeBox"></div>` + langMarkup;
			renderThemeBox(document.getElementById('vpThemeBox'));
			const tzPicker = document.getElementById('vpTz');
			const tzNow = document.getElementById('vpTzNow');
			const showTzNow = () => {
				if (tzNow && tzPicker && window.NaotaTz)
					tzNow.textContent = t('tz.now_there').replace('{time}', NaotaTz.nowIn(tzPicker.value));
			};
			showTzNow();
			if (tzPicker)
				tzPicker.onchange = async () => {
					const resp = await saveSetting('locale', { tz: tzPicker.value });
					if (resp && resp.ok) {
						showTzNow();
						toast(t('settings.tz.saved'));
					} else {
						tzPicker.value = zoneName;
						showTzNow();
						toast((resp && resp.error) || t('settings.save_failed'), true);
					}
				};
			const uiPicker = document.getElementById('vpUiLang');
			if (uiPicker)
				uiPicker.onchange = async () => {
					// Đổi NGAY trên máy này trước, rồi mới lưu lên server. Ngôn ngữ giao diện là lựa chọn
					// THEO THIẾT BỊ (người dùng mở Naota từ nhiều máy), nên trải nghiệm phải tức thì và
					// không được phụ thuộc vào việc gọi mạng có thành công hay không.
					try {
						await NaotaI18n.setLang(uiPicker.value);
					} catch {
						/* noop */
					}
					await saveSetting('locale', { ui_lang: uiLangForServer(uiPicker.value, str) });
					// Vẽ lại trang Cài đặt bằng từ điển mới - không thì phần khung (tiêu đề nhóm, thẻ,
					// nút) vẫn tiếng cũ tới lần mở sau, nhìn như đổi ngôn ngữ "không ăn".
					reloadSettings();
				};
		}
		// Thẻ Giọng nói: khung tĩnh trong index.html, mọi ô tự lưu nên không có bản nháp
		// nào phải giữ khi chuyển tab; mỗi lần mở tab là đọc lại trạng thái thật từ máy chủ.
		if (tabName === 'voice') renderVoiceCard();

		node.querySelectorAll('[data-settings-go]').forEach((button) => {
			button.onclick = () => {
				// 2FA now lives in Account > Security: open that tab, not the one visited last.
				if (button.dataset.acOpen) {
					try {
						localStorage.setItem(AC_TAB_KEY, button.dataset.acOpen);
					} catch {}
				}
				navigateTo(button.dataset.settingsGo);
			};
		});
		const reloadSettings = () => {
			if (generation !== _renderGen) return;
			_settings = null;
			renderPage('settings');
		};
		const graphSwitch = document.getElementById('setGraphToggle');
		if (graphSwitch)
			graphSwitch.onclick = async () => {
				graphSwitch.disabled = true;
				const following = !showGraph;
				await saveSetting('dashboard', { graph_enabled: following });
				graphEnabled = following;
				recomputeGraph();
				reloadSettings();
			};
		// Gỡ dấu nguồn gốc AI: hỏi lại một lần khi BẬT (tắt thì cho về thẳng, vì về mặc định
		// an toàn thì không cần cản). Chỉ đổi ảnh tạo MỚI, ảnh cũ giữ nguyên.
		const setC2pa = async (remove) => {
			if (remove && !confirm(window.t('cs.c2pa_confirm'))) return;
			await saveSetting('image', { strip_c2pa: !!remove });
			reloadSettings();
		};
		const c2paKeep = document.getElementById('setC2paKeep');
		const c2paStrip = document.getElementById('setC2paStrip');
		if (c2paKeep) c2paKeep.onclick = () => setC2pa(false);
		if (c2paStrip) c2paStrip.onclick = () => setC2pa(true);

		const moveOver = document.getElementById('setBrainMigrate');
		if (moveOver)
			moveOver.onclick = async () => {
				if (!confirm(window.t('cs.st_mig_confirm'))) return;
				moveOver.disabled = true;
				moveOver.textContent = window.t('cs.ov_mig_running');
				const form = new FormData();
				form.append('brain', fbrain());
				let resp = {};
				try {
					resp = await (await fetch('/brain/migrate', { method: 'POST', body: form })).json();
				} catch (err) {
					resp = { ok: false, error: err.message };
				}
				const outcome = document.getElementById('setBrainMigrateResult');
				if (outcome)
					outcome.innerHTML = resp.ok
						? `${OK_ICON} ${(resp.moved || []).length ? esc(window.t('cs.ov_mig_moved')) + ' ' + (resp.moved || []).map(esc).join(', ') : esc(window.t('cs.st_mig_ok'))}${(resp.skipped || []).length ? `<br><span class="dim">${esc(window.t('cs.ov_mig_skipped'))} ${(resp.skipped || []).map(esc).join('; ')}</span>` : ''}`
						: WARN_ICON + ' ' + esc(resp.error || window.t('cs.st_mig_err'));
				moveOver.disabled = false;
				moveOver.textContent = window.t('cs.ov_migrate_btn');
			};

		const loadAutostart = async () => {
			const part = document.getElementById('setAutostartSec');
			if (!part) return;
			let jj = {};
			try {
				jj = await (await fetch('/autostart', { cache: 'no-store' })).json();
			} catch {
				return;
			}
			if (generation !== _renderGen || !jj.supported) return;
			part.style.display = '';
			part.open = true;
			const isOn = !!jj.enabled;
			document.getElementById('setAutoTag').textContent = isOn
				? jj.ly_do
					? window.t('cs.st_auto_broken')
					: window.t('cs.st_auto_on')
				: window.t('cs.st_auto_off');
			// Lý do do SERVER tính (`ly_do`), không dựng lại ở đây: cùng trạng thái này hiện ở cả
			// trang Tổng quan lẫn trang Cài đặt, viết hai bản thì sớm muộn hai bản nói khác nhau.
			// Bản trước trang này bỏ qua hẳn cờ `stale`, nên cùng một máy hỏng mà hai trang nói khác nhau.
			document.getElementById('setAutoMeta').innerHTML =
				(isOn
					? esc(window.t('cs.st_auto_meta_on_a')) +
						' <code>localhost:7777</code> ' +
						esc(window.t('cs.st_auto_meta_on_b'))
					: esc(window.t('cs.st_auto_meta_off'))) +
				(jj.ly_do ? '<br><span class="dim">' + WARN_ICON + ' ' + esc(jj.ly_do) + '</span>' : '');
			const btn = document.getElementById('setAutoToggle');
			// Cùng luật với thẻ ở trang Tổng quan (ovLoadAutostart): đang hỏng thì nút là Bật lại.
			const broken = isOn && !!jj.ly_do;
			btn.style.display = '';
			btn.disabled = false;
			btn.textContent = window.t(
				broken ? 'cs.ov_auto_btn_fix' : isOn ? 'cs.ov_auto_btn_off' : 'cs.ov_auto_btn_on',
			);
			btn.onclick = async () => {
				btn.disabled = true;
				document.getElementById('setAutoStatus').textContent = window.t('settings.saving');
				const form = new FormData();
				form.append('enabled', isOn && !broken ? '0' : '1');
				let resp = {};
				try {
					resp = await (await fetch('/autostart', { method: 'POST', body: form })).json();
				} catch (err) {
					resp = { ok: false, error: err.message };
				}
				if (generation !== _renderGen) return;
				if (resp.ok) {
					document.getElementById('setAutoStatus').textContent = '';
					loadAutostart();
				} else {
					document.getElementById('setAutoStatus').innerHTML =
						WARN_ICON + ' ' + esc(resp.error || window.t('app.err_cap'));
					btn.disabled = false;
				}
			};
		};
		if (tabName === 'general') loadAutostart();
	}

	const CHAT_NODE_IDS = ['callBar', 'chatArea', 'goalBar', 'modelBar', 'hudVoice'];
	let _chatSlots = []; // vị trí gốc từng node để trả về đúng chỗ trong HUD

	function _injectChatCss() {
		if (document.getElementById('cp-css')) return;
		const style = `
    body.on-chat .cview-head{ display:none; }
    body.on-chat .cview-body{ padding:0; overflow:hidden; } /* Ẩn hẳn THÂN HUD (metrics/graph/panels) khi ở tab chat. cview fade-in 200ms của Alpine
       + canvas WebGL bị đẩy lớp compositing có thể để lộ HUD phía sau (loé orb) lúc mở tab. Giữ
       .hud-top (thanh trên toàn cục) hiển thị. Rời tab (bỏ .on-chat) HUD tự hiện lại + graph thức. */
    body.on-chat .hud-body{ visibility:hidden; } .chatpage{ display:flex; height:100%; min-height:0; position:relative; } .chatpage-side{ width:var(--cp-side-w, 280px); flex:none; display:flex; flex-direction:column; gap:10px; min-height:0; padding:14px 12px; border-right:1px solid var(--glass-brd); background:var(--surface-1); } .chatpage-main{ flex:1 1 auto; min-width:0; display:flex; flex-direction:column; min-height:0; padding:14px 20px 8px; } .chatpage-bar{ display:flex; align-items:center; gap:10px; padding:0 4px 10px; flex:none; } /* Chip project lùi hẳn về mép phải: thanh này giờ chỉ còn hai nút bên trái, để chip
       dính ngay sau chúng thì nó trông như nút thứ ba chứ không phải nhãn của cuộc chat. */
    .chatpage-bar .proj-chip-host{ margin-left:auto; } .cp-ico-btn{ background:none; border:1px solid var(--border); color:var(--text2); border-radius:8px; padding:4px 10px; cursor:pointer; font-size:14px; line-height:1; } .cp-ico-btn:hover{ color:var(--accent-ink); border-color:var(--accent); }
    .cp-ico-btn .ic{ vertical-align:-2px; } /* Thu gọn cột Hội thoại/Thư mục như sidebar : desktop thu về dải
       hẹp chỉ còn nút mở lại (.side-thu, có nhớ), màn hẹp giữ drawer như cũ. Nút thu nằm
       ngay góc panel (cùng icon panel-left với nút thu rail).
       The clock button on the title bar duplicated that corner button, so on a
       computer it is gone; on a phone the title bar keeps a panel-left button that opens the
       drawer, and the same corner button closes it. */
    .cp-side-toggle{ display:none; } .cside-thu-btn, .cside-expand{ display:none; } .chatpage-side .cside-tabs{ padding-right:34px; } .cside-thu-btn{ display:flex; align-items:center; justify-content:center; position:absolute; top:16px; right:10px; width:27px; height:27px; border-radius:7px; border:1px solid var(--border); background:none; color:var(--text3); cursor:pointer; } .cside-thu-btn:hover{ color:var(--accent-ink); border-color:var(--accent); }
    @media (min-width:861px){ .chatpage-side{ position:relative; } .chatpage.side-thu .chatpage-side{ width:46px; padding:14px 8px; align-items:center; overflow:hidden; } .chatpage.side-thu .chatpage-side > :not(.cside-expand){ display:none; } .chatpage.side-thu .chatpage-side > .cside-expand{ display:flex; align-items:center; justify-content:center; width:30px; height:30px; flex:none; border-radius:8px; border:1px solid var(--border); background:none; color:var(--text2); cursor:pointer; } .chatpage.side-thu .chatpage-side > .cside-expand:hover{ color:var(--accent-ink); border-color:var(--accent); }
    } .cp-min{ display:inline-flex; align-items:center; gap:5px; font-family:var(--font); }
    /* conversation name beside the collapse button. Quiet by default (no border, a hairline
       divider in front) so it reads as the page's heading rather than a third button. It shrinks
       before the chips on the right do. Hover shows a soft background and the pencil that says a
       click renames it. Long names end in an ellipsis. */
    .cp-conv-host{ flex:0 100 auto; min-width:0; display:flex; align-items:center; gap:8px; } .cp-conv-host:empty{ display:none; } .cp-conv-host::before{ content:""; flex:none; width:1px; height:18px; background:var(--border); } .cp-conv{ display:inline-flex; align-items:center; gap:6px; min-width:0; max-width:100%; background:none; border:0; border-radius:8px; padding:4px 8px; margin-left:-4px; cursor:pointer; color:var(--text); font:500 16px/1.3 var(--font); transition:background .15s ease; animation:cpConvIn .22s ease; } .cp-conv-t{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; } .cp-conv .ic{ flex:none; color:var(--text3); opacity:0; transition:opacity .15s ease; } .cp-conv:hover{ background:var(--surface-1); } .cp-conv:hover .ic, .cp-conv:focus-visible .ic{ opacity:1; } .cp-conv.is-new{ color:var(--text3); font-weight:400; cursor:default; } .cp-conv.is-new:hover{ background:none; } @keyframes cpConvIn{ from{ opacity:0; transform:translateY(2px); } to{ opacity:1; transform:none; } } @media (prefers-reduced-motion:reduce){ .cp-conv{ animation:none; } } .chatpage-slot{ flex:1 1 auto; min-height:0; display:flex; flex-direction:column; gap:10px; } /* Mở file từ tab Thư mục (desktop): trình sửa bên TRÁI, khung chat co thành CỘT PHẢI
       y như màn Naota - hội thoại ở trên, ô nhập dưới đáy cột (bản xếp
       chồng dọc trước đó để chat nằm TRÊN trình sửa theo thứ tự DOM, nhìn ngược). Grid
       đặt chỗ theo ô nên thứ tự DOM không còn quyết định vị trí. Màn hẹp giữ lối cũ:
       trình sửa chiếm chỗ (luật display:none nằm trong khối @media 860px bên dưới),
       node chat còn nguyên nên đóng trình sửa là chat về đủ. */
    /* flex-direction COLUMN chứ không để mặc định row: trình sửa là MỘT khối xếp dọc trong
       khung này. Để row thì nó thành item của một hàng ngang, và item hàng ngang có
       min-width:auto = min-content -> nó TỪ CHỐI co lại, tràn sang phải đè lên cột hội thoại (lỗi: chữ bên phải bị cắt mất mép trái). min-width:0 ở cả hai tầng
       là chốt thật của chuyện đó. */
    .chatpage-edit{ display:none; position:relative; flex:1 1 auto; min-height:0; flex-direction:column; min-width:0; } .chatpage-main.edit-on > .chatpage-edit{ display:flex; } .cedit-thu-btn, .cedit-expand{ display:none; } /* Icon panel-left lật gương = panel-right: bộ icon chưa đóng gói panel-right, và thêm
       icon mới cần chạy gen_icons (tải mạng) - lật CSS rẻ hơn mà cùng nghĩa. */
    .cedit-thu-btn svg, .cedit-expand svg{ transform:scaleX(-1); } @media (min-width:861px){ /* Bản trước nhét CẢ cụm nhập (file chip + thanh model + ô nhập) vào cột phải 340px
         nên chật cứng - chỉnh lại: y như màn Naota, các thanh đó phải TRẢI DÀI TOÀN BỀ
         RỘNG dưới cùng (ở màn Naota chúng nằm NGOÀI .hud-body, vắt ngang đáy), chỉ có
         HỘI THOẠI đứng cột phải. Slot tan vào lưới bằng display:contents để từng con của
         nó tự nhận ô grid riêng. */
      .chatpage-main.edit-on{ display:grid; column-gap:14px; grid-template-columns:minmax(0,1fr) 340px; grid-template-rows:auto minmax(0,1fr) auto auto auto auto; } .chatpage-main.edit-on > .chatpage-bar{ grid-row:1; grid-column:1 / -1; } .chatpage-main.edit-on > .chatpage-edit{ grid-row:2; grid-column:1; min-width:0; } .chatpage-main.edit-on > .chatpage-slot{ display:contents; } .chatpage-main.edit-on > .chatpage-slot > *{ max-width:none; } .chatpage-main.edit-on > .chatpage-slot > .transcript{ grid-row:2; grid-column:2; min-height:0; overflow-y:auto; border-left:1px solid var(--border); padding-left:12px; } .chatpage-main.edit-on > .chatpage-slot > .attach-bar{ grid-row:4; grid-column:1 / -1; } .chatpage-main.edit-on > .chatpage-slot > .model-bar{ grid-row:5; grid-column:1 / -1; } .chatpage-main.edit-on > .chatpage-slot > .hud-voice{ grid-row:6; grid-column:1 / -1; } /* Nút thu khung hội thoại phải - đè lên góc trên-phải cột hội thoại (grid cho phép
         hai item cùng ô; slot display:contents nên không dùng position:absolute được). */
      /* z-index 6, above the chat outline strip (#chatMarks, z-index 4, chat-marks.js): that strip runs the full height of
         the right edge, so at 3 it covered this button, a hover opened the outline and a click never reached the button. */
      .chatpage-main.edit-on > .chatpage-slot > .cedit-thu-btn{ display:flex; grid-row:2; grid-column:2; justify-self:end; align-self:start; z-index:6; margin:2px 2px 0 0; align-items:center; justify-content:center; width:26px; height:26px; border-radius:7px; border:1px solid var(--border); background:var(--bg2); color:var(--text3); cursor:pointer; } .chatpage-main.edit-on > .chatpage-slot > .cedit-thu-btn:hover{ color:var(--accent-ink); border-color:var(--accent); }
      /* Thu: chỉ CỘT HỘI THOẠI co vào phải - ô nhập vẫn trải dài dưới cùng. */
      .chatpage-main.edit-on.echat-thu{ grid-template-columns:minmax(0,1fr) 44px; } .chatpage-main.edit-on.echat-thu > .chatpage-slot > .transcript,
      .chatpage-main.edit-on.echat-thu > .chatpage-slot > .cedit-thu-btn{ display:none; } .chatpage-main.edit-on.echat-thu > .chatpage-slot > .cedit-expand{ display:flex; grid-row:2; grid-column:2; justify-self:center; align-self:start; align-items:center; justify-content:center; width:30px; height:30px; border-radius:8px; border:1px solid var(--border); background:none; color:var(--text2); cursor:pointer; } .chatpage-main.edit-on.echat-thu > .chatpage-slot > .cedit-expand:hover{ color:var(--accent-ink); border-color:var(--accent); }
    } /* Trình sửa vốn là lớp nổi neo trong .hud-center; ở đây nó là một khối bình thường của
       cột chat, nên gỡ inset/z-index đi kẻo nó bung ra ngoài khung. TRỪ khi đang phóng to
       (.ne-full) - lúc đó nó cố ý phủ kín màn hình, và :not() giữ cho khối CSS này không
       vô hiệu hoá nút phóng to (hai selector cùng độ ưu tiên, khối này nạp sau nên thắng). */
    .chatpage-edit > .note-editor:not(.ne-full){ position:static; inset:auto; z-index:auto; flex:1 1 auto; min-height:0; min-width:0; border-radius:12px; } .chatpage-slot > *{ width:100%; max-width:900px; margin-left:auto; margin-right:auto; } .chatpage-slot .transcript{ flex:1 1 auto; min-height:0; max-height:none; background:transparent; } /* Khung nhập giữ NGUYÊN bộ mặt của thanh nhập ở màn Naota (--bg2 + bo 18px). Trước đây
       gõ cứng rgba(24,24,34,.6) nên tông sáng lòi ra một dải xám đen giữa nền giấy. */
    .chatpage-slot .hud-voice{ background:var(--bg2); border:1px solid var(--border); border-radius:24px; } .chatpage-slot .attach-bar{ flex:none; } /* Màn hẹp: cả hàng tiêu đề phải nằm gọn MỘT dòng. Trước đây tiêu đề "Trò chuyện với Naota"
       xuống bốn dòng và chữ "Thu nhỏ" xuống hai dòng, đẩy khung chat tụt hẳn xuống - đã gặp
       đúng cảnh đó. Nay hàng này nhẹ hẳn: tiêu đề tĩnh và nhãn engine đều đã bỏ, chỉ
       còn hai nút (rút về icon) và chip project ở mép phải (tự cắt, xem style.css). */
    @media (max-width:860px){ /* Màn hẹp không đủ chỗ xếp chồng trình sửa + chat → trình sửa chiếm chỗ như cũ. */
      .chatpage-main.edit-on > .chatpage-slot{ display:none; } .chatpage-bar{ gap:6px; min-width:0; } .cp-min span{ display:none; }
      .cp-min{ padding:4px 8px; }
      .cp-side-toggle{ display:inline-flex; align-items:center; padding:4px 8px; } .cside-thu-btn{ width:34px; height:34px; top:12px; } .chatpage-side .cside-tabs{ padding-right:42px; } .chatpage-side{ position:absolute; left:0; top:0; bottom:0; z-index:6; width:min(84vw,300px); transform:translateX(-105%); transition:transform .2s ease; box-shadow:10px 0 40px var(--shadow-veil); background:var(--bg); } .chatpage.side-open .chatpage-side{ transform:none; } /* NỀN MỜ. Ngăn kéo này trước đây mở ra mà không có nền, và đóng lại được đúng ba đường -
         cả ba đều TẮT khi mở một file để sửa: nút bật/tắt nằm trên thanh tiêu đề thì bị chính
         ngăn kéo (84vw) che, chạm vào khung chat thì khung chat đang bị ẩn nhường chỗ cho
         trình sửa, còn chạm một dòng hội thoại thì đang ở tab Thư mục làm gì có dòng nào.
         Kết quả: ngăn kéo dính cứng giữa màn hình, không cách nào đóng.
         Nền mờ vừa nói cho mắt biết "chạm ra ngoài là đóng", vừa là chỗ hứng cú chạm đó.
         z-index 5: trên nội dung, dưới chính ngăn kéo (6). */
      .chatpage.side-open::before{ content:""; position:absolute; inset:0; z-index:5; background:var(--scrim); } .chatpage-main{ padding:10px 12px 12px; } }`;
		const stat = document.createElement('style');
		stat.id = 'cp-css';
		stat.textContent = style;
		document.head.appendChild(stat);
	}

	function _neoCuon() {
		const caEl = document.getElementById('chatArea');
		if (!caEl) return null;
		if (caEl.scrollHeight - caEl.scrollTop - caEl.clientHeight < 90) return { day: true };
		const above = caEl.getBoundingClientRect().top;
		for (let idx = 0; idx < caEl.children.length; idx++) {
			const count = caEl.children[idx],
				resp = count.getBoundingClientRect();
			if (resp.bottom > above) return { day: false, node: count, lech: resp.top - above };
		}
		return { day: true };
	}
	function _thaCuon(neo) {
		if (!neo) return;
		const dat = () => {
			const caEl = document.getElementById('chatArea');
			if (!caEl) return;
			if (neo.day || !neo.node || !neo.node.isConnected) {
				caEl.scrollTop = caEl.scrollHeight;
				return;
			}
			caEl.scrollTop +=
				neo.node.getBoundingClientRect().top - caEl.getBoundingClientRect().top - neo.lech;
		};
		dat();
		try {
			requestAnimationFrame(dat);
		} catch {}
	}

	function _borrowChatNodes(dest) {
		const anchor = _neoCuon();
		_chatSlots = [];
		CHAT_NODE_IDS.forEach((key) => {
			const count = document.getElementById(key);
			if (!count) return;
			_chatSlots.push({ node: count, parent: count.parentNode, next: count.nextSibling });
			dest.appendChild(count);
		});
		_thaCuon(anchor);
	}
	let _neSlot = null;
	let _narrowWatchOn = false;
	function _watchNarrowOnce() {
		if (_narrowWatchOn) return;
		_narrowWatchOn = true;
		try {
			window.matchMedia('(max-width: 860px)').addEventListener('change', (ev) => {
				if (ev.matches) return;
				document
					.querySelectorAll('[data-cot-trai-da-neo="1"].side-open')
					.forEach((entry) => entry.classList.remove('side-open'));
			});
		} catch {}
	}
	function _neoCotTrai(page, sideNode, spot) {
		if (!page || page.dataset.cotTraiDaNeo === '1') return function () {};
		page.dataset.cotTraiDaNeo = '1';
		const hep = () => window.matchMedia('(max-width: 860px)').matches;
		const dong = () => {
			if (hep()) page.classList.remove('side-open');
		};
		if (spot) spot.addEventListener('click', dong);
		page.addEventListener('click', (ev) => {
			if (ev.target === page) dong();
		});
		if (sideNode)
			sideNode.addEventListener('click', (ev) => {
				if (ev.target.closest('.cside-item')) dong();
			});
		_watchNarrowOnce();
		return function bat() {
			if (hep()) {
				page.classList.toggle('side-open');
				return;
			}
			const probe = !page.classList.contains('side-thu');
			page.classList.toggle('side-thu', probe);
			try {
				localStorage.setItem('naota_chatside_thu', probe ? '1' : '0');
			} catch {}
		};
	}
	if (typeof window !== 'undefined') window.NaotaNeoCotTrai = _neoCotTrai;

	function _setSideFolded(pg, collapsed) {
		pg.classList.toggle('side-thu', collapsed);
		try {
			localStorage.setItem('naota_chatside_thu', collapsed ? '1' : '0');
		} catch {}
	}
	function _addSideFoldButtons(pg, sideNode) {
		if (!pg || !sideNode) return;
		sideNode
			.querySelectorAll(':scope > .cside-thu-btn, :scope > .cside-expand')
			.forEach((count) => count.remove());
		const narrow = () => window.matchMedia('(max-width: 860px)').matches;
		const foldButton = document.createElement('button');
		foldButton.className = 'cside-thu-btn';
		foldButton.type = 'button';
		foldButton.title = window.t('cs.cp_side_collapse');
		foldButton.dataset.i18nTitle = 'cs.cp_side_collapse';
		foldButton.setAttribute('aria-label', foldButton.title);
		foldButton.dataset.i18nAria = 'cs.cp_side_collapse';
		foldButton.innerHTML = ic('panel-left');
		foldButton.onclick = () => {
			if (narrow()) pg.classList.remove('side-open');
			else _setSideFolded(pg, true);
		};
		const openButton = document.createElement('button');
		openButton.className = 'cside-expand';
		openButton.type = 'button';
		openButton.title = window.t('cs.cp_side_expand');
		openButton.dataset.i18nTitle = 'cs.cp_side_expand';
		openButton.setAttribute('aria-label', openButton.title);
		openButton.dataset.i18nAria = 'cs.cp_side_expand';
		openButton.innerHTML = ic('panel-left');
		openButton.onclick = () => _setSideFolded(pg, false);
		sideNode.appendChild(foldButton);
		sideNode.appendChild(openButton);
	}
	if (typeof window !== 'undefined') window.NaotaSideFoldButtons = _addSideFoldButtons;

	function _borrowNoteEditor(dest) {
		const editor = document.getElementById('noteEditor');
		dest = dest || document.querySelector('[data-ne-host]');
		if (!editor || !dest) return false;
		if (!_neSlot) _neSlot = { node: editor, parent: editor.parentNode, next: editor.nextSibling };
		dest.appendChild(editor);
		const primary = dest.parentNode;
		if (primary && primary.classList) primary.classList.add('edit-on');
		try {
			const _cp = document.getElementById('chatPage');
			if (_cp && window.matchMedia('(max-width: 860px)').matches) _cp.classList.remove('side-open');
		} catch {}
		return true;
	}
	function _returnNoteEditor() {
		const str = _neSlot;
		if (!str || !str.parent) return;
		const dest = str.node.parentNode;
		const primary = dest && dest.parentNode;
		if (primary && primary.classList) primary.classList.remove('edit-on');
		if (str.next && str.next.parentNode === str.parent) str.parent.insertBefore(str.node, str.next);
		else str.parent.appendChild(str.node);
		_neSlot = null;
		_neSyncFull();
	}

	let _vaultSlot = null;
	function takeVaultPanel(dest) {
		const count = document.querySelector('.hud-left');
		if (!count || !dest) return false;
		if (_vaultSlot && _vaultSlot.node === count) {
			dest.appendChild(count);
			return true;
		}
		_vaultSlot = { node: count, parent: count.parentNode, next: count.nextSibling };
		dest.appendChild(count);
		try {
			renderVaultTree();
		} catch {}
		return true;
	}
	function _returnVaultPanel() {
		const str = _vaultSlot;
		if (!str || !str.parent) return;
		if (str.next && str.next.parentNode === str.parent) str.parent.insertBefore(str.node, str.next);
		else str.parent.appendChild(str.node);
		_vaultSlot = null;
	}
	if (typeof window !== 'undefined') {
		window.NaotaVaultPanel = { borrow: takeVaultPanel, giveBack: _returnVaultPanel };
		function _navStore() {
			try {
				return window.Alpine && window.Alpine.store('nav');
			} catch {
				return null;
			}
		}
		window.NaotaNav = {
			// For the mascot menu (pet-menu.js): the rail icon of a page, and whether this Naota has that page at all.
			iconName(key) {
				return VIEW_ICON[key] || '';
			},
			has(key) {
				return Object.prototype.hasOwnProperty.call(VIEW_META, key);
			},
			go(key) {
				const str = _navStore();
				if (str && typeof str.go === 'function') str.go(key);
				else navigateTo(key);
			},
			// Cho THẤY một nhóm trên thanh bên mà KHÔNG đổi trang. Mọi mục đã nằm sẵn trên cột trái,
			// nên chỉ cần bung thanh bên; nhóm có trang nằm trong menu tài khoản (Nâng cao, Hệ thống)
			// thì mở menu đó. Trả false nếu không có nhóm đó.
			openGroup(groupId) {
				const grp = RAIL_GROUPS.find((groupRow) => groupRow.id === groupId);
				const str = _navStore();
				if (!grp || !str) return false;
				if (str.collapsed) str.toggleCollapsed(); // đang thu gọn thì bung ra, không thì mục vẫn vô hình
				const inMenu = [...RAIL_MENU, ...RAIL_MENU_ADV];
				if ((grp.ids || []).some((key) => inMenu.includes(key))) str.advOpen = true;
				return true;
			},
			setCollapsed(probe) {
				const str = _navStore();
				if (!str) return false;
				if (!!str.collapsed !== !!probe) str.toggleCollapsed();
				return true;
			},
			groupIds() {
				return RAIL_GROUPS.map((grp) => grp.id).filter(Boolean);
			},
			active() {
				const str = _navStore();
				return (str && str.active) || 'home';
			},
			giuKhungChat() {
				return _chatSlots.length > 0 && TRANG_GIU_CHAT.includes(this.active());
			},
		};
	}

	const TRANG_GIU_CHAT = ['workspace', 'coding'];

	function _returnChatNodes() {
		_returnNoteEditor();
		_returnVaultPanel();
		const anchor = _neoCuon(); // đường VỀ cũng dời node, cũng mất chỗ đọc - xem _neoCuon
		for (let idx = _chatSlots.length - 1; idx >= 0; idx--) {
			const str = _chatSlots[idx];
			if (!str.parent) continue;
			if (str.next && str.next.parentNode === str.parent)
				str.parent.insertBefore(str.node, str.next);
			else str.parent.appendChild(str.node);
		}
		_chatSlots = [];
		document.body.classList.remove('on-chat');
		_thaCuon(anchor);
	}

	function renderChat(node) {
		_injectChatCss();
		if (_chatSlots.length) _returnChatNodes();
		document.body.classList.add('on-chat');
		node.innerHTML =
			'<div class="chatpage" id="chatPage">' +
			'<aside class="chatpage-side" id="chatPageSide"></aside>' +
			'<div class="chatpage-main">' +
			'<div class="chatpage-bar">' +
			'<button class="cp-ico-btn cp-side-toggle" type="button" data-i18n-title="cs.cp_side_open" data-i18n-aria="cs.cp_side_open" ' +
			'title="' +
			esc(window.t('cs.cp_side_open')) +
			'" aria-label="' +
			esc(window.t('cs.cp_side_open')) +
			'">' +
			ic('panel-left') +
			'</button>' +
			// Chữ nằm trong <span> để màn hẹp ẩn được, giữ lại icon. Để chữ trần thì không
			// có cách nào ẩn mà không mất luôn cả nút.
			'<button class="cp-ico-btn cp-min" type="button" id="cpMinBtn" data-i18n-title="cs.cp_min_title" data-i18n-aria="cs.cp_min_title" ' +
			'title="' +
			esc(window.t('cs.cp_min_title')) +
			'" aria-label="' +
			esc(window.t('cs.cp_min_title')) +
			'">' +
			ic('chevron-left') +
			'<span data-i18n="cs.cp_min">' +
			esc(window.t('cs.cp_min')) +
			'</span></button>' +
			// the open conversation's name (sessions-ui.js renderTitle draws it).
			'<span class="cp-conv-host"></span>' +
			'<span class="proj-chip-host"></span>' +
			'</div>' +
			'<div class="chatpage-slot" id="chatPageSlot"></div>' +
			'<div class="chatpage-edit" id="chatPageEdit" data-ne-host></div>' +
			'</div>' +
			'</div>';
		const page = node.querySelector('#chatPage');
		const spot = node.querySelector('#chatPageSlot');
		_borrowChatNodes(spot);

		try {
			if (window.NaotaChatSide) window.NaotaChatSide.mount(node.querySelector('#chatPageSide'));
		} catch {}
		try {
			if (window.NaotaChatSide) window.NaotaChatSide.chip();
		} catch {}

		const sideNode = node.querySelector('#chatPageSide');
		const datSideThu = (probe) => _setSideFolded(page, probe);
		try {
			if (localStorage.getItem('naota_chatside_thu') === '1') page.classList.add('side-thu');
		} catch {}
		_addSideFoldButtons(page, sideNode);
		// Cột Hội thoại/Thư mục kéo được ở đường biên phải (col-resize.js); màn hẹp là ngăn kéo, CSS ẩn tay kéo.
		if (sideNode && window.NaotaColResize) {
			// let go narrower than the fold point and the column folds away, as its collapse button does.
			const otherSide = {
				host: page,
				varName: '--cp-side-w',
				key: 'naota_cp_side_w',
				min: 220,
				max: 560,
				edge: 'right',
				label: 'common.resize_chatside',
				keep: 420,
				total: () => page.clientWidth,
				collapse: { below: window.NaotaColResize.FOLD_AT(220), run: () => datSideThu(true) },
			};
			window.NaotaColResize.apply(otherSide);
			window.NaotaColResize.attach(sideNode, otherSide);
		}
		node.querySelector('.cp-side-toggle').onclick = _neoCotTrai(page, sideNode, spot);
		const mainNode = node.querySelector('.chatpage-main');
		if (mainNode && spot) {
			const datEditThu = (probe) => {
				mainNode.classList.toggle('echat-thu', probe);
				try {
					localStorage.setItem('naota_editchat_thu', probe ? '1' : '0');
				} catch {}
			};
			try {
				if (localStorage.getItem('naota_editchat_thu') === '1') mainNode.classList.add('echat-thu');
			} catch {}
			const evType = document.createElement('button');
			evType.className = 'cedit-thu-btn';
			evType.type = 'button';
			evType.title = window.t('cs.cp_chat_collapse');
			evType.dataset.i18nTitle = 'cs.cp_chat_collapse';
			evType.innerHTML = ic('panel-left');
			evType.onclick = () => datEditThu(true);
			const emEl = document.createElement('button');
			emEl.className = 'cedit-expand';
			emEl.type = 'button';
			emEl.title = window.t('cs.cp_chat_expand');
			emEl.dataset.i18nTitle = 'cs.cp_chat_expand';
			emEl.innerHTML = ic('panel-left');
			emEl.onclick = () => datEditThu(false);
			spot.appendChild(evType);
			spot.appendChild(emEl);
		}
		// Đường VỀ. Nút phóng to ở màn Naota nay dẫn thẳng sang trang này (lớp nổi .chat-stage đã
		// bỏ), nên trang này phải có nút thu nhỏ, nếu không người dùng chỉ còn cách bấm rail.
		node.querySelector('#cpMinBtn').onclick = () => navigateTo('home');
		const caEl = document.getElementById('chatArea');
		if (caEl) caEl.scrollTop = caEl.scrollHeight;
		const colIdx = document.getElementById('chatInput');
		if (colIdx) {
			try {
				colIdx.focus();
			} catch {}
		}

		_pageLeave = _returnChatNodes; // rời tab → trả node về HUD trước khi cviewBody bị ghi đè
	}

	document.addEventListener('alpine:init', () => {
		Alpine.store('nav', {
			active: 'home',
			items: RAIL_ITEMS,
			updAvail: false, // máy chủ báo có bản mới (/version), vẽ chấm trên mục Cập nhật
			advOpen: false, // danh sách Nâng cao (dưới Tài khoản) đang xổ
			collapsed: (() => {
				try {
					return localStorage.getItem('naota_rail_collapsed') === '1';
				} catch {
					return false;
				}
			})(),
			collapseIcon: COLLAPSE_ICON,
			i18nTick: 0,
			unread: {},
			groupUnread(grp) {
				return !!(grp && grp.items && grp.items.some((entry) => this.unread[entry.id]));
			},
			get groups() {
				void this.i18nTick;
				return railGroups();
			},
			get menu() {
				void this.i18nTick;
				return railMenu();
			},
			get meta() {
				void this.i18nTick;
				return VIEW_META[this.active] || VIEW_META.home;
			},
			// Trang đang mở là một trang Nâng cao: khi danh sách gập, dòng Nâng cao sáng lên thay cho nó.
			get menuActive() {
				return RAIL_MENU.includes(this.active) || RAIL_MENU_ADV.includes(this.active);
			},
			// Xổ/gập Nâng cao. Xổ ra thì cuộn cột tới dòng cuối (Cộng đồng NAOTA), kẻo nó nằm khuất dưới hàng phiên bản.
			toggleAdv(button) {
				this.advOpen = !this.advOpen;
				if (!this.advOpen || !button) return;
				setTimeout(() => {
					const final =
						button.parentElement &&
						button.parentElement.querySelector('.rail-adv-items > :last-child');
					if (final) final.scrollIntoView({ block: 'nearest' });
				}, 60);
			},
			toggleCollapsed() {
				// thu/mở sidebar: thu → chỉ còn icon; mở → đầy chữ. Nhớ lựa chọn qua localStorage.
				this.collapsed = !this.collapsed;
				try {
					localStorage.setItem('naota_rail_collapsed', this.collapsed ? '1' : '0');
				} catch {}
			},
			go(key) {
				const entry = RAIL_ITEMS.find((idx) => idx.id === key);
				if (RAIL_MENU_ADV.includes(key)) this.advOpen = true; // mở trang Nâng cao từ chỗ khác: cho thấy nó nằm đâu
				if (entry && entry.launch) {
					entry.launch();
					recomputeGraph();
					return;
				} // launcher: không đổi view
				navigateTo(key);
			},
		});
	});

	const VT_IMG_EXTS = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico'];
	const VT_FRAME_EXTS = ['.pdf']; // trình duyệt tự hiện được -> xem tại chỗ, không mời tải về
	const VT_TEXT_EXTS = [
		'.md',
		'.txt',
		'.json',
		'.yaml',
		'.yml',
		'.csv',
		'.js',
		'.ts',
		'.py',
		'.html',
		'.css',
		'.toml',
		'.ini',
		'.log',
		'.sh',
		'.bat',
		'.xml',
		'.svg',
		'.env',
	];
	let _vtHome = ''; // đường dẫn (theo trần duyệt) của gốc brain
	let _vtCache = new Map(); // key -> items[] (cache con thư mục đã nạp)
	let _vtActivePath = null; // file .md đang mở (để tô sáng trong cây)
	let _vtWired = false; // đã gắn handler search/toolbar chưa
	let _vtIndex = null; // chỉ mục file toàn vault (crawl client) - cho tìm theo Tên không cần server restart
	let _neSaveFn = null; // hàm lưu của editor đang mở (cho Ctrl+S), trả true nếu lưu được
	let _nePz = null; // zoom and pan of a picture open in the editor (pan-zoom.js), dropped on the next open
	function _neDropPz() {
		if (_nePz) {
			try {
				_nePz.destroy();
			} catch {}
			_nePz = null;
		}
	}
	let _neOpenRel = ''; // file đang mở trong trình sửa (đường dẫn theo TRẦN DUYỆT)
	let _neLayNoiDung = null; // () -> nội dung ĐANG soạn (markdown nếu là .md ở chế độ Sửa)
	let _neGocText = null; // nội dung lúc VỪA MỞ, để biết có sửa gì chưa (xem _neCoSuaChua)
	// Autosave and the dictation mic of the open text file (editor-autosave.js, editor-dictate.js).
	let _neAuto = null;
	let _neMic = null;
	function _neDropAssist(dropIt) {
		const automatic = _neAuto,
			microphone = _neMic;
		_neAuto = null;
		_neMic = null;
		if (microphone) {
			try {
				microphone.destroy();
			} catch {}
		}
		return automatic ? automatic.close(dropIt) : Promise.resolve(true);
	}
	let _neLichSu = []; // [{rel, name, ext}] theo thứ tự đi
	let _neViTri = -1; // vị trí đang đứng trong _neLichSu
	let _neDangDiLichSu = false;
	const NE_LICH_SU_MAX = 50; // vệt là để quay lại chỗ vừa đọc, không phải nhật ký cả phiên
	const _vtRaw = (relPath, download) =>
		`/files/raw?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(relPath)}${download ? '&dl=1' : ''}`;
	const _vtNoAccent = (str) =>
		(str || '').toString().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[đĐ]/g, 'd').toLowerCase();

	async function _vtList(pth) {
		const k = pth == null ? '\0home' : pth;
		if (_vtCache.has(k)) return _vtCache.get(k);
		const queryParams = pth == null ? '' : `&path=${encodeURIComponent(pth)}`;
		let list = [];
		try {
			const data = await (
				await fetch(`/files/list?brain=${encodeURIComponent(fbrain())}${queryParams}`)
			).json();
			if (data && !data.error) {
				list = data.items || [];
				if (pth == null && data.home != null) _vtHome = data.home;
			}
		} catch {}
		_vtCache.set(k, list);
		return list;
	}

	async function _vtRebuildReExpand(showDir, keepCache) {
		const treeEl = document.getElementById('vaultTree');
		if (!treeEl) return;
		const wanted = new Map();
		const want = (relPath, pinned) => {
			const k = (pinned == null ? '' : pinned ? 'p:' : 't:') + relPath;
			if (!wanted.has(k)) wanted.set(k, { rel: relPath, pin: pinned });
		};
		treeEl.querySelectorAll('.vt-branch > .vt-children:not(.vt-hidden)').forEach((pane) => {
			const el = pane.previousElementSibling;
			if (el && el.dataset && el.dataset.rel) want(el.dataset.rel, !!el.closest('.vt-pins'));
		});
		const latest = !treeEl.querySelector('.vt-node'); // never drawn yet: the folders open by default still apply
		if (showDir != null && showDir !== '') {
			let innerEl;
			if (_vtHome && showDir.indexOf(_vtHome + '/') === 0)
				innerEl = showDir.slice(_vtHome.length + 1);
			else if (!_vtHome) innerEl = showDir;
			else innerEl = showDir === _vtHome ? '' : showDir;
			const pinned = window.NaotaVaultPins;
			pinned
				.chain(innerEl, pinned.current(fbrain()), _vtHome || '')
				.forEach((relPath) => want(relPath, null));
		}
		if (!keepCache) {
			_vtCache.clear();
			_vtIndex = null;
		}
		await renderVaultTree({ keepState: !latest });
		await _vtOpenPaths(
			[...wanted.values()].sort(
				(anchor, btn) => anchor.rel.split('/').length - btn.rel.split('/').length,
			),
		);
	}

	async function _vtOpenPaths(arr) {
		const treeEl = document.getElementById('vaultTree');
		if (!treeEl) return;
		const escPicker = (str) =>
			window.CSS && CSS.escape ? CSS.escape(str) : str.replace(/"/g, '\\"');
		for (const item of arr) {
			const relPath = typeof item === 'string' ? item : item.rel;
			const pinned = typeof item === 'string' ? null : item.pin;
			const els = [...treeEl.querySelectorAll(`.vt-node[data-rel="${escPicker(relPath)}"]`)];
			const el =
				(pinned == null ? null : els.find((count) => !!count.closest('.vt-pins') === pinned)) ||
				els[0];
			if (!el) continue;
			const pane = el.parentElement && el.parentElement.querySelector(':scope > .vt-children');
			if (pane && pane.classList.contains('vt-hidden')) {
				el.click();
				for (
					let idx = 0;
					idx < 25 && (pane.classList.contains('vt-hidden') || !pane.children.length);
					idx++
				)
					await new Promise((resp) => setTimeout(resp, 30));
			}
		}
	}

	function _vtCreateMenu(btn, relPath, folder) {
		_vtMenu(btn, [
			{
				icon: 'file-text',
				label: window.t('cs.vt_create_file'),
				run: () => _vtAddFile(relPath, folder),
			},
			{
				icon: 'folder',
				label: window.t('cs.vt_create_dir'),
				run: () => _vtAddFolder(relPath, folder),
			},
		]);
	}

	function _vtRowMenu(btn, relPath, entry, folder) {
		_vtMenu(btn, [
			{
				icon: 'file-text',
				label: window.t(folder ? 'cs.vt_create_file' : 'cs.vt_create_file_here'),
				run: () => _vtAddFile(relPath, folder),
			},
			{
				icon: 'folder-plus',
				label: window.t(folder ? 'cs.vt_create_dir' : 'cs.vt_create_dir_here'),
				run: () => _vtAddFolder(relPath, folder),
			},
			..._vtPinItems(relPath, folder),
			{ sep: true },
			{
				icon: 'download',
				label: window.t(folder ? 'cs.fm_zip_btn' : 'common.download'),
				run: () => {
					if (folder) _dlFolder(relPath, entry.name);
					else _dlFile(relPath);
				},
			},
			{
				icon: 'pencil',
				label: window.t('cs.fm_rename'),
				run: () => _vtRename(relPath, entry.name),
			},
			{
				icon: 'trash-2',
				label: window.t('common.delete'),
				danger: true,
				run: () => _vtDelete(relPath, entry.name, folder),
			},
		]);
	}

	function _vtPinItems(relPath, folder) {
		const pinList = window.NaotaVaultPins;
		const pth = folder ? pinList.toBrain(relPath, _vtHome || '') : null;
		if (!pth) return [];
		const preferences = pinList.current(fbrain());
		const starred = pinList.has(preferences.pinned, pth),
			stayOpen = pinList.has(preferences.open, pth);
		return [
			{ sep: true },
			{
				icon: starred ? 'pin-off' : 'pin',
				label: window.t(starred ? 'cs.vt_unpin' : 'cs.vt_pin'),
				run: () => _vtTogglePref(relPath, pth, 'pinned'),
			},
			{
				icon: stayOpen ? 'folder' : 'folder-open',
				label: window.t(stayOpen ? 'cs.vt_open_off' : 'cs.vt_open_on'),
				run: () => _vtTogglePref(relPath, pth, 'open'),
			},
		];
	}

	async function _vtTogglePref(relPath, pth, input) {
		const pinned = window.NaotaVaultPins,
			brainName = fbrain();
		const following = pinned.toggled(pinned.current(brainName), input, pth);
		const enabledNow = pinned.has(following[input], pth);
		const storing = pinned.save(brainName, following); // the tree redraws from the new lists right away, the request follows
		await _vtRebuildReExpand(input === 'open' && enabledNow ? relPath : null, true);
		const treeEl = document.getElementById('vaultTree');
		if (treeEl && input === 'pinned' && enabledNow) treeEl.scrollTop = 0; // show where the folder went
		if (!(await storing)) {
			alert(window.t('app.err_net'));
			await _vtRebuildReExpand(null, true); // the lists went back to what the server has
		}
	}

	function _vtMenu(btn, list) {
		document.getElementById('vtCreateMenu')?.remove();
		const popup = document.createElement('div');
		popup.id = 'vtCreateMenu';
		popup.className = 'vt-create-menu';
		popup.setAttribute('popover', 'auto');
		popup.setAttribute('role', 'menu');
		popup.innerHTML = list
			.map((entry, position) =>
				entry.sep
					? '<hr>'
					: `<button type="button" role="menuitem" data-i="${position}"${entry.danger ? ' class="danger"' : ''}>${ic(entry.icon)} ${esc(entry.label)}</button>`,
			)
			.join('');
		popup.querySelectorAll('button').forEach((entry) => {
			entry.onclick = () => {
				popup.remove();
				list[Number(entry.dataset.i)].run();
			};
		});
		document.body.appendChild(popup);
		popup.showPopover();
		const box = btn.getBoundingClientRect(),
			ww = popup.offsetWidth,
			hh = popup.offsetHeight;
		const under = box.bottom + 4;
		const upper = under + hh <= window.innerHeight - 8 ? under : box.top - hh - 4;
		popup.style.left = Math.max(8, Math.min(box.left, window.innerWidth - ww - 8)) + 'px';
		popup.style.top = Math.max(8, Math.min(upper, window.innerHeight - hh - 8)) + 'px';
		popup.querySelector('button').focus();
		popup.addEventListener('toggle', () => {
			if (!popup.matches(':popover-open')) popup.remove();
		});
	}

	async function _vtAddFolder(relPath, folder) {
		const dirPath = folder
			? relPath
			: relPath.includes('/')
				? relPath.slice(0, relPath.lastIndexOf('/'))
				: '';
		let label = '';
		const finished = await _askFileName(
			{ title: window.t('cs.fm_new_dir_title'), saveLabel: window.t('cs.fm_create_do') },
			(entered) => {
				label = entered;
				const form = new FormData();
				form.append('brain', fbrain());
				form.append('path', dirPath);
				form.append('name', label);
				return _fileOpError('/files/mkdir', form);
			},
		);
		if (finished) await _vtRevealInTree(dirPath ? dirPath + '/' + label : label, true);
	}

	async function _vtAddFile(relPath, folder) {
		const dirPath = folder
			? relPath
			: relPath.includes('/')
				? relPath.slice(0, relPath.lastIndexOf('/'))
				: '';
		let count = '',
			pth = '';
		const finished = await _askFileName(
			{
				title: window.t('cs.fm_new_file_title'),
				placeholder: window.t('cs.vt_new_file_ph'),
				saveLabel: window.t('cs.fm_create_do'),
			},
			(entered) => {
				count = /\.[a-z0-9]+$/i.test(entered) ? entered : entered + '.md'; // mặc định file markdown
				pth = dirPath ? dirPath + '/' + count : count;
				return _fileOpError('/files/write', _newFileForm(pth));
			},
		);
		if (!finished) return; // closed, or the name is taken: nothing was written and no other file is opened
		await _vtRebuildReExpand(dirPath); // giữ thư mục đang mở + bung tới thư mục vừa tạo
		const suffix = '.' + count.split('.').pop().toLowerCase();
		openNote(pth, { name: count, ext: suffix, type: 'file' });
	}

	async function _vtRename(relPath, oldName) {
		const finished = await _askFileName(
			{
				title: window.t('cs.fm_rename_title'),
				value: oldName,
				saveLabel: window.t('cs.fm_rename_do'),
			},
			(num) => {
				const form = new FormData();
				form.append('brain', fbrain());
				form.append('path', relPath);
				form.append('newname', num);
				return _fileOpError('/files/rename', form);
			},
		);
		if (!finished) return;
		await _vtReloadPins();
		await _vtRebuildReExpand(null); // giữ nguyên các thư mục đang mở
	}
	async function _vtDelete(relPath, label, folder) {
		if (!confirm(window.t(folder ? 'cs.vt_del_dir' : 'cs.vt_del_file', { ten: label }))) return;
		if (
			_vtActivePath === relPath ||
			(_neOpenRel && (_neOpenRel === relPath || _neOpenRel.startsWith(relPath + '/')))
		)
			await _neDropAssist(true);
		const form = new FormData();
		form.append('brain', fbrain());
		form.append('path', relPath);
		try {
			await fetch('/files/delete', { method: 'POST', body: form });
		} catch {}
		if (_vtActivePath === relPath) closeNote();
		await _vtReloadPins();
		await _vtRebuildReExpand(null); // giữ nguyên các thư mục đang mở
	}
	async function _vtReloadPins() {
		const pinList = window.NaotaVaultPins,
			preferences = pinList.current(fbrain());
		if (preferences.pinned.length || preferences.open.length) await pinList.load(fbrain(), true);
	}

	function _vtRowEl(entry, parentDir, level, pinSource) {
		const relPath = parentDir ? parentDir + '/' + entry.name : entry.name;
		const folder = entry.type === 'dir';
		const pinList = window.NaotaVaultPins;
		const vaultPath = folder ? pinList.toBrain(relPath, _vtHome || '') : null; // null: not a folder of this brain
		const starred = !!vaultPath && pinList.has(pinList.current(fbrain()).pinned, vaultPath);
		const wrapper = document.createElement('div');
		wrapper.className = 'vt-branch';
		const el = document.createElement('div');
		el.className = 'vt-node';
		el.dataset.rel = relPath;
		el.dataset.name = entry.name;
		el.style.paddingLeft = 6 + level * 13 + 'px';
		el.innerHTML =
			`<span class="vt-chev ${folder ? '' : 'leaf'}">▸</span>` +
			`<span class="vt-ico">${folder ? ic('folder') : _fileIcon(entry.ext)}</span>` +
			`<span class="vt-name">${esc(entry.name)}${pinSource ? ` <span class="vt-from">${esc(pinSource)}</span>` : ''}</span>` +
			(starred
				? `<span class="vt-pinmark" title="${esc(window.t('cs.vt_pinned'))}">${ic('pin')}</span>`
				: '') +
			`<span class="vt-act"><button type="button" data-a="more" aria-haspopup="menu" title="${esc(window.t('cs.vt_more'))}" aria-label="${esc(window.t('cs.vt_more'))}">${ic('ellipsis')}</button></span>`;
		if (!folder && relPath === _vtActivePath) el.classList.add('active');
		const extra = el.querySelector('.vt-act button[data-a="more"]');
		extra.onclick = (ev) => {
			ev.stopPropagation();
			_vtRowMenu(extra, relPath, entry, folder);
		};
		wrapper.appendChild(el);
		if (folder) {
			const kidsBox = document.createElement('div');
			kidsBox.className = 'vt-children vt-hidden';
			wrapper.appendChild(kidsBox);
			let ready = false;
			el.onclick = async () => {
				const chevron = el.querySelector('.vt-chev');
				const opening = kidsBox.classList.contains('vt-hidden');
				kidsBox.classList.toggle('vt-hidden', !opening);
				chevron.classList.toggle('open', opening);
				if (opening && !ready) {
					ready = true;
					const children = await _vtList(relPath);
					if (!children.length)
						kidsBox.innerHTML = `<div class="vt-info" style="padding-left:${18 + level * 13}px">${esc(window.t('cs.vt_empty_dir'))}</div>`;
					else children.forEach((key) => kidsBox.appendChild(_vtRowEl(key, relPath, level + 1)));
				}
			};
		} else {
			el.onclick = () => openNote(relPath, entry);
		}
		return wrapper;
	}

	async function _vtBuildIndex() {
		if (_vtIndex) return _vtIndex;
		const SKIP = new Set(['.git', 'node_modules', '__pycache__', '.obsidian', '.trash', '.venv']);
		if (!_vtHome && !_vtCache.has(' home')) await _vtList(null);
		const result = [];
		const pendingList = [_vtHome || ''];
		let protect = 0;
		while (pendingList.length && result.length < 3000 && protect < 600) {
			protect++;
			const folder = pendingList.shift();
			const list = await _vtList(folder);
			for (const entry of list) {
				const relPath = folder ? folder + '/' + entry.name : entry.name;
				if (entry.type === 'dir') {
					if (!entry.name.startsWith('.') && !SKIP.has(entry.name)) {
						result.push({ name: entry.name, type: 'dir', ext: '', path: relPath, dir: folder });
						pendingList.push(relPath);
					}
				} else result.push({ name: entry.name, ext: entry.ext, path: relPath, dir: folder });
			}
		}
		_vtIndex = result;
		return result;
	}

	function _vtRelHome(folder) {
		if (!folder) return '';
		if (_vtHome && folder === _vtHome) return '';
		if (_vtHome && folder.indexOf(_vtHome + '/') === 0) return folder.slice(_vtHome.length + 1);
		return folder;
	}

	async function _vtRevealInTree(pth, folder = false) {
		const entry = String(pth || '');
		const dirPath = folder
			? entry
			: entry.includes('/')
				? entry.slice(0, entry.lastIndexOf('/'))
				: _vtHome || '';
		const field = document.getElementById('vaultSearch');
		if (field) field.value = '';
		const found = document.getElementById('vaultResults');
		if (found) found.hidden = true;
		const clearButton = document.getElementById('vaultSearchClear');
		if (clearButton) clearButton.hidden = true;
		const treeEl = document.getElementById('vaultTree');
		if (treeEl) treeEl.hidden = false;
		await _vtRebuildReExpand(dirPath);
		_vtMarkActive(entry);
		const picker = window.CSS && CSS.escape ? CSS.escape(entry) : entry.replace(/"/g, '\\"');
		const el = treeEl && treeEl.querySelector(`.vt-node[data-rel="${picker}"]`);
		if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center' });
	}

	function _vtRenderResults(pane, arr, withSnippet) {
		pane.innerHTML = '';
		arr.forEach((entry) => {
			const node = document.createElement('div');
			node.className = 'vr-item';
			const folder = entry.type === 'dir';
			const subtitle = withSnippet ? entry.snippet || '' : _vtRelHome(entry.dir);
			node.innerHTML =
				`<div class="vr-name"><span class="vt-ico">${folder ? ic('folder') : _fileIcon(entry.ext)}</span><span class="vr-label" title="${esc(entry.name)}">${esc(entry.name)}</span>` +
				`<button class="vr-loc" type="button" title="${esc(window.t('cs.vt_loc_title'))}">${esc(window.t('cs.fm_loc'))}</button></div>` +
				(subtitle ? `<div class="vr-snip">${esc(subtitle)}</div>` : '');
			node.onclick = () =>
				folder
					? _vtRevealInTree(entry.path, true)
					: openNote(entry.path, { name: entry.name, ext: entry.ext, type: 'file' });
			node.querySelector('.vr-loc').onclick = (ev) => {
				ev.stopPropagation();
				_vtRevealInTree(entry.path, folder);
			};
			pane.appendChild(node);
		});
	}

	async function _vtNameSearch(query) {
		const pane = document.getElementById('vaultResults');
		if (!pane) return;
		pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_searching'))}</div>`;
		let matches = null;
		try {
			const resp = await fetch(
				`/files/search?brain=${encodeURIComponent(fbrain())}` +
					`&q=${encodeURIComponent(query)}&mode=name&include_dirs=true&limit=120`,
			);
			if (resp.ok) {
				const data = await resp.json().catch(() => ({}));
				if (data && !data.error)
					matches = (data.items || []).map((entry) => ({
						name: entry.name,
						ext: entry.ext,
						path: entry.path,
						type: entry.type || 'file',
						dir: String(entry.path || '').includes('/')
							? entry.path.slice(0, entry.path.lastIndexOf('/'))
							: '',
					}));
			}
		} catch {
			/* mất mạng chốc lát → thử đường bò bên dưới */
		}
		if (matches === null) {
			const index = await _vtBuildIndex();
			const nq = _vtNoAccent(query);
			matches = index.filter((file) => _vtNoAccent(file.name).includes(nq)).slice(0, 120);
		}
		if (!matches.length) {
			pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_no_name', { q: query }))}</div>`;
			return;
		}
		_vtRenderResults(pane, matches, false);
	}

	async function _vtSearchContent(query) {
		const pane = document.getElementById('vaultResults');
		if (!pane) return;
		pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_searching'))}</div>`;
		let res,
			data = {};
		try {
			res = await fetch(
				`/files/search?brain=${encodeURIComponent(fbrain())}&q=${encodeURIComponent(query)}&limit=60`,
			);
			data = await res.json().catch(() => ({}));
		} catch {
			res = null;
		}
		if (!res || res.status === 404) {
			pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_need_restart_a'))} <b>${esc(window.t('cs.vt_need_restart_b'))}</b> ${esc(window.t('cs.vt_need_restart_c'))} <b>${esc(window.t('cs.vt_need_restart_d'))}</b>.</div>`;
			return;
		}
		if (!res.ok) {
			pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_search_err', { ma: res.status }))}</div>`;
			return;
		}
		const list = (data && data.items) || [];
		if (!list.length) {
			pane.innerHTML = `<div class="vr-empty">${esc(window.t('cs.vt_no_content', { q: query }))}</div>`;
			return;
		}
		_vtRenderResults(pane, list, true);
	}

	const _VT_DAILY_RE = /^(\d+\s*[-_.]\s*)?daily(\s*log)?$/i;
	function _vtTodayDate(data) {
		data = data || new Date();
		const p = (count) => String(count).padStart(2, '0');
		return data.getFullYear() + '-' + p(data.getMonth() + 1) + '-' + p(data.getDate());
	}
	function _vtDailyFolder(list) {
		const match = (list || []).find(
			(entry) =>
				entry && entry.type === 'dir' && _VT_DAILY_RE.test(String(entry.name || '').trim()),
		);
		return match ? match.name : '01 - Daily Log';
	}
	function _vtDailyTemplate(day) {
		const [yy, match, data] = day.split('-').map(Number);
		let dayOfWeek = '';
		try {
			dayOfWeek = new Date(yy, match - 1, data).toLocaleDateString(LOC(), { weekday: 'long' });
		} catch {}
		dayOfWeek = dayOfWeek ? dayOfWeek.charAt(0).toUpperCase() + dayOfWeek.slice(1) : '';
		return (
			'---\ntype: daily\ndate: ' +
			day +
			'\ntags: [daily]\n---\n\n' +
			'# ' +
			day +
			(dayOfWeek ? ' - ' + dayOfWeek : '') +
			'\n\n' +
			'## ' +
			window.t('cs.vt_daily_tasks') +
			'\n\n- [ ] \n\n' +
			'## ' +
			window.t('cs.vt_daily_notes') +
			'\n\n'
		);
	}
	let _vtDailyOpening = false;
	async function _vtOpenTodayNote() {
		if (_vtDailyOpening) return; // a held key or a double click does not create twice
		_vtDailyOpening = true;
		try {
			const rootItems = await _vtList(null);
			const dir = _vtDailyFolder(rootItems);
			const day = _vtTodayDate();
			const relPath = (_vtHome ? _vtHome + '/' : '') + dir + '/' + day + '.md';
			let present;
			try {
				const resp = await fetch(
					`/files/read?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(relPath)}`,
				);
				present = resp.status !== 404;
			} catch {
				alert(window.t('cs.vt_daily_fail'));
				return;
			}
			if (!present) {
				const form = new FormData();
				form.append('brain', fbrain());
				form.append('path', relPath);
				form.append('content', _vtDailyTemplate(day));
				form.append('create', '1'); // another tab made the note meanwhile: the server keeps it (409) and it opens below
				let good = false;
				try {
					const ww = await fetch('/files/write', { method: 'POST', body: form });
					good = ww.ok || ww.status === 409;
				} catch {}
				if (!good) {
					alert(window.t('cs.vt_daily_fail'));
					return;
				}
				_vtCache.clear();
				_vtIndex = null;
				try {
					await _vtRebuildReExpand((_vtHome ? _vtHome + '/' : '') + dir);
				} catch {}
			}
			openNote(relPath, { name: day + '.md', ext: '.md', type: 'file' }, { inPlace: true });
			try {
				_vtRevealInTree(relPath);
			} catch {}
		} finally {
			_vtDailyOpening = false;
		}
	}
	function _vtDailyKey(ev) {
		const mac = /Mac|iPhone|iPad/.test(navigator.platform || '');
		if (!(mac ? ev.metaKey : ev.ctrlKey) || ev.shiftKey || ev.altKey || ev.code !== 'KeyD') return;
		if (!(ev.target && ev.target.closest && ev.target.closest('#noteEditor, .hud-left'))) return;
		ev.preventDefault();
		if (ev.repeat) return;
		_vtOpenTodayNote();
	}
	document.addEventListener('keydown', _vtDailyKey);

	function _vtWire() {
		if (_vtWired) return;
		_vtWired = true;
		const input = document.getElementById('vaultSearch');
		const clearBtn = document.getElementById('vaultSearchClear');
		const chipName = document.getElementById('vsModeName');
		const chipContent = document.getElementById('vsModeContent');
		const tree = document.getElementById('vaultTree');
		const results = document.getElementById('vaultResults');
		if (!input || !tree) return;
		let mode = 'name',
			tm = null;
		const apply = () => {
			const query = input.value.trim();
			if (clearBtn) clearBtn.hidden = !query;
			if (!query) {
				results.hidden = true;
				tree.hidden = false;
				return;
			} // rỗng → về cây
			tree.hidden = true;
			results.hidden = false;
			if (mode === 'name') _vtNameSearch(query);
			else _vtSearchContent(query);
		};
		const deb = () => {
			clearTimeout(tm);
			tm = setTimeout(apply, mode === 'name' ? 150 : 280);
		};
		input.addEventListener('input', deb);
		input.addEventListener('keydown', (ev) => {
			if (ev.key === 'Enter') {
				clearTimeout(tm);
				apply();
			} else if (ev.key === 'Escape') {
				input.value = '';
				apply();
			}
		});
		if (clearBtn)
			clearBtn.onclick = () => {
				input.value = '';
				apply();
				input.focus();
			};
		const setMode = (match) => {
			mode = match;
			chipName.classList.toggle('active', match === 'name');
			chipContent.classList.toggle('active', match === 'content');
			apply();
		};
		chipName.onclick = () => setMode('name');
		chipContent.onclick = () => setMode('content');
		const notFound = document.getElementById('vtNewFile'),
			nodeEl = document.getElementById('vtNewDir'),
			refresh = document.getElementById('vtRefresh');
		const down = document.getElementById('vtDaily');
		if (down) down.onclick = () => _vtOpenTodayNote();
		if (refresh)
			refresh.onclick = () => {
				_vtCache.clear();
				_vtIndex = null;
				renderVaultTree();
			};
		if (notFound) notFound.onclick = () => _vtCreateMenu(notFound, _vtHome || '', true);
		if (nodeEl)
			nodeEl.onclick = async () => {
				const finished = await _askFileName(
					{ title: window.t('cs.fm_new_dir_title'), saveLabel: window.t('cs.fm_create_do') },
					(count) => {
						const form = new FormData();
						form.append('brain', fbrain());
						form.append('path', _vtHome || '');
						form.append('name', count);
						return _fileOpError('/files/mkdir', form);
					},
				);
				if (finished) {
					_vtCache.clear();
					renderVaultTree();
				}
			};
		const voiceCfg = document.getElementById('vtCollapse'),
			draw = document.getElementById('vtExpand');
		const datVaultThu = (probe) => {
			document.body.classList.toggle('vault-thu', probe);
			try {
				localStorage.setItem('naota_vault_thu', probe ? '1' : '0');
			} catch {}
		};
		if (voiceCfg) voiceCfg.onclick = () => datVaultThu(true);
		if (draw) draw.onclick = () => datVaultThu(false);
	}

	async function renderVaultTree(options) {
		const treeEl = document.getElementById('vaultTree');
		if (!treeEl) return;
		_vtWire();
		treeEl.hidden = false;
		const found = document.getElementById('vaultResults');
		if (found) found.hidden = true;
		treeEl.innerHTML = `<div class="vt-info pg-loading">${esc(window.t('common.loading'))}</div>`;
		const pinList = window.NaotaVaultPins,
			latest = !(options && options.keepState);
		const [list, preferences] = await Promise.all([_vtList(null), pinList.load(fbrain(), latest)]);
		treeEl.innerHTML = '';
		if (!list.length) {
			treeEl.innerHTML = `<div class="vt-info">${esc(window.t('cs.vt_vault_empty'))}</div>`;
			return;
		}
		const homeDir = _vtHome || '';
		const pieces = pinList.splitRoot(list, preferences, homeDir);
		if (pieces.pinned.length) {
			const area = document.createElement('div');
			area.className = 'vt-pins';
			pieces.pinned.forEach((entry) =>
				area.appendChild(
					_vtRowEl(entry.item, entry.parent, 0, pinList.toBrain(entry.parent, homeDir) || ''),
				),
			);
			treeEl.appendChild(area);
		}
		pieces.rest.forEach((entry) => treeEl.appendChild(_vtRowEl(entry, homeDir, 0)));
		if (latest) await _vtOpenPaths(pinList.openPlan(preferences, homeDir));
	}

	function _vtMarkActive(relPath) {
		_vtActivePath = relPath;
		const treeEl = document.getElementById('vaultTree');
		if (!treeEl) return;
		treeEl.querySelectorAll('.vt-node.active').forEach((count) => count.classList.remove('active'));
		if (relPath) {
			const picker = window.CSS && CSS.escape ? CSS.escape(relPath) : relPath.replace(/"/g, '\\"');
			treeEl
				.querySelectorAll(`.vt-node[data-rel="${picker}"]`)
				.forEach((count) => count.classList.add('active'));
		}
	}

	function _neKeyHandler(ev) {
		const editor = document.getElementById('noteEditor');
		if (!editor || editor.hidden) return;
		if ((ev.ctrlKey || ev.metaKey) && (ev.key === 's' || ev.key === 'S')) {
			ev.preventDefault();
			if (_neSaveFn) _neSaveFn();
		} else if (ev.altKey && ev.key === 'ArrowLeft') {
			ev.preventDefault();
			_neDiLichSu(-1);
		} else if (ev.altKey && ev.key === 'ArrowRight') {
			ev.preventDefault();
			_neDiLichSu(1);
		} else if (ev.key === 'Escape') {
			if (_neOTextNgoai(ev.target)) return;
			ev.preventDefault();
			ev.stopPropagation();
			closeNote();
		}
	}
	function _neOTextNgoai(node) {
		if (!node || _neTrongEditor(node)) return false;
		return !!(node.hasAttribute && node.hasAttribute('data-esc'));
	}
	function _neTrongEditor(dest) {
		const editor = document.getElementById('noteEditor');
		return !!(editor && !editor.hidden && editor.contains(dest));
	}
	document.addEventListener('mousedown', (ev) => {
		if ((ev.button === 3 || ev.button === 4) && _neTrongEditor(ev.target)) ev.preventDefault();
	});
	document.addEventListener('auxclick', (ev) => {
		if (!_neTrongEditor(ev.target)) return;
		if (ev.button === 3) {
			ev.preventDefault();
			_neDiLichSu(-1);
		} else if (ev.button === 4) {
			ev.preventDefault();
			_neDiLichSu(1);
		}
	});
	function _neSyncFull() {
		const editor = document.getElementById('noteEditor');
		document.body.classList.toggle(
			'ne-full-on',
			!!(editor && !editor.hidden && editor.classList.contains('ne-full')),
		);
	}

	function closeNote() {
		_neHideLocationSide();
		const editor = document.getElementById('noteEditor');
		if (!editor) return;
		_neDropPz();
		editor.hidden = true;
		editor.classList.remove('ne-full');
		_neSyncFull();
		_returnNoteEditor();
		_neDropAssist(); // closing writes what is still unsaved, read before the editor is emptied
		document.getElementById('neBody').innerHTML = '';
		document.getElementById('neActions').innerHTML = '';
		const noteShortcut = document.getElementById('neShare');
		if (noteShortcut) {
			noteShortcut.innerHTML = '';
			noteShortcut.hidden = true;
		}
		_neSaveFn = null;
		_neOpenRel = '';
		_neLayNoiDung = null;
		_neGocText = null;
		document.removeEventListener('keydown', _neKeyHandler, true);
		_vtMarkActive(null);
		if (typeof _fmSauKhiDong === 'function') {
			const file = _fmSauKhiDong;
			_fmSauKhiDong = null;
			try {
				file();
			} catch {}
		}
		try {
			recomputeGraph();
		} catch {} // chạy lại não (đã gate active===home + không lite + studio đóng)
	}
	if (typeof window !== 'undefined') window.NaotaCloseNote = closeNote;
	async function _neRenameCur(relPath, entry) {
		const oldName = (entry && entry.name) || relPath.split('/').pop();
		const num = prompt(window.t('cs.fm_new_name'), oldName);
		if (!num || num === oldName) return;
		if (_neSaveFn) {
			try {
				await _neSaveFn();
			} catch {}
		}
		const form = new FormData();
		form.append('brain', fbrain());
		form.append('path', relPath);
		form.append('newname', num);
		const renameErr = await _fileOpError('/files/rename', form);
		if (renameErr) {
			toast(renameErr, true);
			return;
		}
		await _vtRebuildReExpand(null);
		const folder = relPath.includes('/') ? relPath.slice(0, relPath.lastIndexOf('/')) : '';
		const newPath = folder ? folder + '/' + num : num;
		const suffix = num.includes('.') ? '.' + num.split('.').pop().toLowerCase() : '.md';
		_neLichSu.forEach((count) => {
			if (count.rel === relPath) {
				count.rel = newPath;
				count.name = num;
				count.ext = suffix;
			}
		});
		openNote(newPath, { name: num, ext: suffix, type: 'file' });
	}
	async function _neDeleteCur(relPath, entry) {
		const label = (entry && entry.name) || relPath.split('/').pop();
		if (!confirm(window.t('cs.vt_del_file', { ten: label }))) return;
		await _neDropAssist(true); // a pending autosave must not recreate the file after it is deleted
		const form = new FormData();
		form.append('brain', fbrain());
		form.append('path', relPath);
		try {
			await fetch('/files/delete', { method: 'POST', body: form });
		} catch {}
		// Ghim trỏ tới file vừa xoá thì bỏ, đừng để Naota đi mở một đường dẫn không còn tồn tại.
		try {
			const item = window.NaotaPin && window.NaotaPin.get();
			if (item && item.rel === relPath) window.NaotaPin.clear();
		} catch {}
		const before = _neLichSu.slice(0, _neViTri + 1).filter((count) => count.rel !== relPath).length;
		_neLichSu = _neLichSu.filter((count) => count.rel !== relPath);
		_neViTri = Math.min(before - 1, _neLichSu.length - 1);
		closeNote();
		await _vtRebuildReExpand(null);
	}
	function _neHideLocationSide() {
		const aside = document.getElementById('neLocationSide');
		if (aside) {
			_returnVaultPanel();
			aside.remove();
		}
	}

	async function _neShowLocation(relPath) {
		const editorEl = document.getElementById('noteEditor');
		if (editorEl) {
			editorEl.classList.remove('ne-full');
			_neSyncFull();
		}
		const workspace = document.getElementById('wsPage');
		const chatEl = document.getElementById('chatPage');
		const fileList = document.getElementById('fmEdit');
		if (workspace) {
			if (window.NaotaNav && window.NaotaNav.go) {
				window.NaotaNav.go('files');
				await new Promise((resp) => setTimeout(resp, 350));
			}
			document.body.classList.remove('vault-thu');
		} else if (chatEl) {
			window.NaotaChatSide?.tab('files');
			chatEl.classList.remove('side-thu');
			chatEl.classList.add('side-open');
		} else if (fileList) {
			let aside = document.getElementById('neLocationSide');
			if (!aside) {
				aside = document.createElement('aside');
				aside.id = 'neLocationSide';
				aside.className = 'ne-location-side cside-pane';
				const shut = document.createElement('button');
				shut.type = 'button';
				shut.className = 'ws-ico';
				shut.innerHTML = X_ICON;
				shut.setAttribute('aria-label', window.t('common.close'));
				shut.onclick = _neHideLocationSide;
				aside.appendChild(shut);
				fileList.prepend(aside);
				takeVaultPanel(aside);
			}
		} else {
			document.body.classList.remove('vault-thu');
		}
		await _vtRevealInTree(relPath);
	}

	function _neCommonBtns(acts, relPath, entry) {
		const mk = (text, heading, func) => {
			const btn = document.createElement('button');
			btn.innerHTML = text;
			if (heading) btn.title = heading;
			btn.onclick = func;
			return btn;
		};
		const editor = document.getElementById('noteEditor');
		// Chép đường dẫn file đang mở. Đứng đầu hàng nút vì nó nói về CHÍNH file này chứ không
		// sửa gì nó, và vì đây là thứ hay cần nhất khi đang đọc một file rồi muốn nhắc tới nó ở
		// chỗ khác. Chép đúng chuỗi `rel` (đường dẫn trong brain) - thứ NaotaOpenNoteAt, wikilink
		// và mọi tool đọc file của Naota nhận vào.
		const copyBtn = mk(ic('copy'), window.t('common.copy_path') + ': ' + relPath, () => {
			if (window.NaotaCopy) window.NaotaCopy(relPath, copyBtn);
		});
		acts.appendChild(copyBtn);
		const locationButton = mk(
			ic('folder') + ' ' + esc(window.t('cs.ne_file_location')),
			window.t('cs.ne_file_location'),
			() => _neShowLocation(relPath),
		);
		locationButton.type = 'button';
		acts.appendChild(locationButton);
		acts.appendChild(
			mk(ic('pencil'), window.t('cs.ne_rename_file'), () => _neRenameCur(relPath, entry)),
		);
		acts.appendChild(
			mk(ic('trash-2'), window.t('cs.ne_del_file'), () => _neDeleteCur(relPath, entry)),
		);
		// CHIA SE: cung cai nut cua trinh sua modal (window.NaotaShareBtn), chi khac cho ve thanh
		// link ra la #neShare cua khung nay. Truoc day nut chi co o modal, nen nguoi dung
		if (window.NaotaShareBtn) {
			const jumpBox = document.getElementById('neShare');
			if (jumpBox) {
				jumpBox.innerHTML = '';
				jumpBox.hidden = true;
			}
			acts.appendChild(window.NaotaShareBtn(fbrain(), relPath, jumpBox, ''));
		}
		acts.appendChild(
			mk('↗', window.t('cs.ne_open_tab'), () => window.open(_vtRaw(relPath), '_blank')),
		);
		acts.appendChild(
			mk('⤓ ' + esc(window.t('cs.fm_dl')), window.t('cs.fm_dl_title'), () => _dlFile(relPath)),
		);
		acts.appendChild(
			mk(ic('maximize'), window.t('cs.ne_zoom'), () => {
				editor.classList.toggle('ne-full');
				_neSyncFull();
			}),
		);
		acts.appendChild(mk(X_ICON, window.t('cs.ne_close'), closeNote));
	}
	function _neRenderDownload(content, acts, relPath, entry) {
		content.className = 'ne-body';
		content.innerHTML =
			`<div class="ne-dl"><div class="ne-dl-ico">${_fileIcon(entry.ext)}</div>` +
			`<div>${esc(window.t('cs.ne_dl_note'))}<br><b>${esc(entry.name)}</b></div>` +
			`<div><a href="${_vtRaw(relPath, 1)}">⤓ ${esc(window.t('cs.ne_dl_link'))}</a> &nbsp;·&nbsp; <a href="${_vtRaw(relPath)}" target="_blank">↗ ${esc(window.t('cs.ne_open_tab'))}</a></div></div>`;
		_neCommonBtns(acts, relPath, entry);
	}
	function _neRenderMissing(content, acts, relPath, entry, error) {
		content.className = 'ne-body';
		content.innerHTML =
			`<div class="ne-dl"><div class="ne-dl-ico">${_fileIcon(entry.ext)}</div>` +
			`<div><b>${esc(error || window.t('cs.ne_notfound'))}</b><br>` +
			`${esc(window.t('cs.ne_miss_a'))} <code>${esc(relPath)}</code> ${esc(window.t('cs.ne_miss_b'))}<br>` +
			`${esc(window.t('cs.ne_miss_c'))}</div>` +
			`<div class="ne-hits" id="neMissHits"><span class="dim">${esc(window.t('cs.ne_miss_wait'))}</span></div></div>`;
		const editor = document.getElementById('noteEditor');
		acts.innerHTML = '';
		const btn = document.createElement('button');
		btn.innerHTML = X_ICON;
		btn.title = window.t('cs.ne_close');
		btn.onclick = closeNote;
		acts.appendChild(btn);
		if (editor) editor.classList.remove('ne-full');
		_neSyncFull();
		_neTimFileGan(String(relPath).split('/').pop(), content.querySelector('#neMissHits'));
	}
	async function _neTimFileGan(label, mount) {
		if (!mount || !label) return;
		let list = [];
		try {
			const resp = await fetch(
				`/files/search?brain=${encodeURIComponent(fbrain())}&q=${encodeURIComponent(label)}&mode=name&limit=8`,
			);
			list = ((await resp.json()) || {}).items || [];
		} catch {}
		if (!mount.isConnected) return;
		if (!list.length) {
			mount.innerHTML = `<span class="dim">${esc(window.t('cs.ne_miss_none'))}</span>`;
			return;
		}
		mount.innerHTML = `<span class="dim">${esc(window.t(list.length === 1 ? 'cs.fm_miss_one' : 'cs.fm_miss_many'))}</span>`;
		list.forEach((match) => {
			const btn = document.createElement('button');
			btn.type = 'button';
			const tag =
				_vtHome && String(match.path || '').indexOf(_vtHome + '/') === 0
					? match.path.slice(_vtHome.length + 1)
					: match.path || match.name;
			btn.innerHTML = `${_fileIcon(match.ext || '')} ${esc(tag)}`;
			btn.onclick = () => {
				openNote(match.path, { name: match.name, ext: match.ext || '', type: 'file' });
				try {
					_vtRevealInTree(match.path);
				} catch {}
			};
			mount.appendChild(btn);
		});
	}

	let _tdPromise = null,
		_td = null;
	function _ensureTurndown() {
		if (window.TurndownService) return Promise.resolve();
		if (_tdPromise) return _tdPromise;
		const load = (source) =>
			new Promise((resp) => {
				const str = document.createElement('script');
				str.src = source;
				str.onload = resp;
				str.onerror = resp;
				document.head.appendChild(str);
			});
		_tdPromise = load('https://unpkg.com/turndown@7.2.0/dist/turndown.js').then(() =>
			load('https://unpkg.com/turndown-plugin-gfm@1.0.2/dist/turndown-plugin-gfm.js'),
		);
		return _tdPromise;
	}
	function _mdFromHtml(markup) {
		if (!window.TurndownService) return null;
		if (!_td) {
			_td = new window.TurndownService({
				headingStyle: 'atx',
				bulletListMarker: '-',
				codeBlockStyle: 'fenced',
				emDelimiter: '*',
			});
			try {
				if (window.turndownPluginGfm) _td.use(window.turndownPluginGfm.gfm);
			} catch {}
			_td.addRule('wikilink', {
				filter: (count) => count.nodeName === 'A' && count.getAttribute('data-vault-path') != null,
				replacement: (col, count) => {
					const entry = count.getAttribute('data-vault-path');
					const klass = count.getAttribute('class') || '';
					if (count.querySelector && count.querySelector('img')) return col; // ảnh vault bọc link: giữ ![[..]] từ luật ảnh
					if (klass.indexOf('nt-fcode') >= 0) return col; // đường dẫn trong inline code: giữ nguyên `..`
					if (klass.indexOf('nt-wikilink') >= 0) {
						// wikilink thật: giữ [[path]] / [[path|alias]]
						const nick = count.getAttribute('data-wiki-alias');
						return '[[' + entry + (nick ? '|' + nick : '') + ']]';
					}
					return (
						'[' +
						(col || entry) +
						'](' +
						entry +
						(count.getAttribute('data-vault-line') || '') +
						')'
					);
				},
			});
			_td.addRule('wikiimg', {
				filter: (count) =>
					count.nodeName === 'IMG' && count.getAttribute('data-vault-path') != null,
				replacement: (col, count) => {
					const entry = count.getAttribute('data-vault-path');
					const bytes = count.getAttribute('data-img-size');
					const nick = count.getAttribute('data-img-alias');
					if (bytes) return '![[' + entry + '|' + bytes + ']]';
					if (count.getAttribute('data-img-wiki') === '1')
						return '![[' + entry + (nick ? '|' + nick : '') + ']]';
					return '![' + (count.getAttribute('alt') || '') + '](' + entry.replace(/ /g, '%20') + ')';
				},
			});
			_td.addRule('jvfrontmatter', {
				filter: (count) => count.nodeName === 'DIV' && count.classList.contains('nt-fm'),
				replacement: (col, count) => {
					let tm = count.getAttribute('data-fm') || '';
					try {
						tm = decodeURIComponent(tm);
					} catch {}
					return tm.replace(/\s+$/, ''); // turndown tự chèn dòng trống ngăn cách khối
				},
			});
			_td.addRule('jvdataview', {
				filter: (count) => count.nodeName === 'DIV' && count.classList.contains('nt-dataview'),
				replacement: (col, count) => {
					let query = count.getAttribute('data-dv-q') || '';
					try {
						query = decodeURIComponent(query);
					} catch {}
					return (
						'\n\n```' +
						(count.getAttribute('data-dv-lang') || 'dataview') +
						'\n' +
						query +
						'\n```\n\n'
					);
				},
			});
			_td.addRule('jvcodewrap', {
				filter: (count) => count.nodeName === 'DIV' && count.classList.contains('code-wrap'),
				replacement: (col, count) => {
					const preEl = count.querySelector('pre.code-block');
					let language = (
						count.querySelector('.code-lang') || { textContent: '' }
					).textContent.trim();
					if (language === 'text') language = '';
					return '\n\n```' + language + '\n' + (preEl ? preEl.textContent : '') + '\n```\n\n';
				},
			});
			_td.addRule('jvartifact', {
				filter: (count) => count.nodeName === 'DIV' && count.classList.contains('nt-art'),
				replacement: (col, count) => {
					const artifact =
						window.NaotaArtifacts &&
						window.NaotaArtifacts.get &&
						window.NaotaArtifacts.get(count.getAttribute('data-art'));
					if (!artifact) return col; // registry mất (hiếm): giữ chữ, còn hơn mất trắng
					return (
						'\n\n```' +
						(artifact.lang || (artifact.type === 'code' ? '' : artifact.type)) +
						'\n' +
						artifact.code +
						'\n```\n\n'
					);
				},
			});
		}
		try {
			return _td.turndown(markup);
		} catch {
			return null;
		}
	}

	function _neBuildToolbar(mount, context) {
		if (!mount) return;
		const ECODE = window.NaotaEditorCmds;
		if (!ECODE) {
			mount.innerHTML = '';
			return;
		} // index.html nạp editor-cmds.js TRƯỚC console.js
		mount.innerHTML = '';
		ECODE.CMDS.forEach((col) => {
			const button = document.createElement('button');
			button.type = 'button';
			button.title = ECODE.btnTitle(col); // nhãn kèm phím tắt, vd "Checkbox (Ctrl+Shift+9)"
			button.innerHTML = ECODE.btnHtml(col);
			if (col.btn.style) button.style.cssText += col.btn.style;
			button.onmousedown = (ev) => ev.preventDefault();
			button.onclick = () => {
				ECODE.run(col.id, context);
				if (context.onChange) context.onChange();
			};
			mount.appendChild(button);
		});
	}

	function _neGanDemTu(mount, doc, nguon) {
		if (!mount || !window.NaotaWordCount) return () => {};
		const el = document.createElement('span');
		el.className = 'ne-count';
		let large = 'vi';
		try {
			large = window.NaotaI18n.lang();
		} catch {}
		const loc = large === 'en' ? 'en-US' : 'vi-VN';
		const so = (count) => Number(count || 0).toLocaleString(loc);
		const ve = () => {
			let resp;
			try {
				const data = doc();
				resp = window.NaotaWordCount.dem(data.text, { md: data.md });
			} catch {
				return;
			}
			el.textContent = window.t('cs.ne_count', { words: so(resp.words), chars: so(resp.chars) });
			el.title = window.t('cs.ne_count_title', { nospace: so(resp.charsNoSpace) });
		};
		let timer = null;
		const hen = () => {
			clearTimeout(timer);
			timer = setTimeout(ve, 250);
		};
		(nguon || []).forEach((count) => {
			if (count) count.addEventListener('input', hen);
		});
		mount.appendChild(el);
		ve();
		return hen;
	}

	if (typeof window !== 'undefined') {
		window.NaotaNoteEditor = {
			ensureTurndown: _ensureTurndown,
			mdFromHtml: _mdFromHtml,
			buildToolbar: _neBuildToolbar,
			ganDemTu: _neGanDemTu, // bộ đếm từ + ký tự, khung sửa trong chat dùng chung
		};
	}

	function _neVetMoi(history, location, button, upper) {
		if (!button || !button.rel) return { lichSu: history, viTri: location };
		if (location >= 0 && history[location] && history[location].rel === button.rel) {
			const leave = history.slice();
			leave[location] = button;
			return { lichSu: leave, viTri: location };
		}
		const out = history.slice(0, location + 1);
		out.push(button);
		while (out.length > upper) out.shift();
		return { lichSu: out, viTri: out.length - 1 };
	}

	function _neDayLichSu(relPath, entry) {
		const button = {
			rel: relPath || '',
			name:
				(entry && entry.name) ||
				String(relPath || '')
					.split('/')
					.pop(),
			ext: (entry && entry.ext) || '',
		};
		const result = _neVetMoi(_neLichSu, _neViTri, button, NE_LICH_SU_MAX);
		_neLichSu = result.lichSu;
		_neViTri = result.viTri;
	}

	function _neCoSuaChua() {
		if (!_neSaveFn || !_neLayNoiDung || _neGocText == null) return false;
		try {
			return _neLayNoiDung() !== _neGocText;
		} catch {
			return false;
		}
	}

	function _neVeNutLui() {
		const mount = document.getElementById('neNav');
		if (!mount) return;
		const before = _neViTri > 0 ? _neLichSu[_neViTri - 1] : null;
		const after = _neViTri >= 0 && _neViTri < _neLichSu.length - 1 ? _neLichSu[_neViTri + 1] : null;
		mount.innerHTML = '';
		[
			[before, -1, 'chevron-left', window.t('cs.ne_back'), window.t('cs.ne_back_none'), 'Alt+←'],
			[after, 1, 'chevron-right', window.t('cs.ne_fwd'), window.t('cs.ne_fwd_none'), 'Alt+→'],
		].forEach(([translate, step, glyph, label, khiTrong, key]) => {
			const btn = document.createElement('button');
			btn.type = 'button';
			btn.innerHTML = ic(glyph);
			btn.disabled = !translate;
			btn.title = translate ? `${label}: ${translate.name} (${key})` : `${khiTrong} (${key})`;
			btn.setAttribute('aria-label', btn.title);
			btn.onclick = () => _neDiLichSu(step);
			mount.appendChild(btn);
		});
	}

	async function _neDiLichSu(step) {
		const translate = _neLichSu[_neViTri + step];
		if (!translate) return;
		if (_neCoSuaChua() && (await _neSaveFn()) === false) return;
		_neViTri += step;
		_neDangDiLichSu = true;
		openNote(translate.rel, { name: translate.name, ext: translate.ext, type: 'file' });
		try {
			_vtRevealInTree(translate.rel);
		} catch {}
	}

	async function openNote(rel, entry, options) {
		const editor = document.getElementById('noteEditor');
		if (!editor) return;
		entry = entry || {};
		const suffix = (entry.ext || '').toLowerCase();
		if (_neOpenRel && _neOpenRel !== (rel || '') && _neCoSuaChua()) {
			if ((await _neSaveFn()) === false) return; // lưu hỏng thì ở lại, lỗi hiện trên nút Lưu
		}
		await _neDropAssist();
		const fromHistory = _neDangDiLichSu;
		_neDangDiLichSu = false;
		if (!fromHistory) _neDayLichSu(rel, entry);
		_neVeNutLui();
		const wasOpen = !editor.hidden;
		editor.hidden = false;
		if (options && options.full) editor.classList.add('ne-full');
		else if (!wasOpen || (options && options.inPlace)) editor.classList.remove('ne-full');
		_neSyncFull();
		_neOpenRel = rel || ''; // để chip "file đang mở" biết có cần nạp lại hay chỉ cần đưa mắt về
		_neLayNoiDung = null;
		_neGocText = null; // file mới: mốc so sánh dựng lại ở dưới
		if (document.body.classList.contains('on-chat') || document.body.classList.contains('on-teams'))
			_borrowNoteEditor();
		else if (document.body.classList.contains('on-files'))
			_borrowNoteEditor(document.getElementById('fmEdit'));
		document.removeEventListener('keydown', _neKeyHandler, true);
		document.addEventListener('keydown', _neKeyHandler, true);
		try {
			if (window.__naotaGraph && window.__naotaGraph.pause) window.__naotaGraph.pause();
		} catch {}
		document.getElementById('neTitle').innerHTML =
			`<span class="vt-ico">${_fileIcon(suffix)}</span>${esc(entry.name || rel)}`;
		const acts = document.getElementById('neActions');
		const inner = document.getElementById('neBody');
		_neDropPz();
		acts.innerHTML = '';
		inner.innerHTML = '';
		inner.className = 'ne-body';
		_neSaveFn = null;

		if (VT_IMG_EXTS.includes(suffix)) {
			inner.innerHTML = `<div class="ne-img"><img src="${_vtRaw(rel)}" alt="${esc(entry.name || '')}" draggable="false"></div>`;
			// zoom and pan (pan-zoom.js) once the picture knows its size; the page itself cannot pinch-zoom.
			const image = inner.querySelector('.ne-img img');
			image.onload = () => {
				if (!window.NaotaPanZoom || !image.isConnected || !image.naturalWidth) return;
				_nePz = window.NaotaPanZoom.attach(image.parentNode, image, {
					w: image.naturalWidth,
					h: image.naturalHeight,
				});
			};
			_neCommonBtns(acts, rel, entry);
			_vtMarkActive(null);
			return;
		}
		if (VT_FRAME_EXTS.includes(suffix)) {
			inner.innerHTML =
				`<div class="ne-pdf"><iframe class="ne-frame" src="${_vtRaw(rel)}"></iframe></div>` +
				`<button type="button" class="pdf-float-close" title="${esc(window.t('cs.ne_close'))}" aria-label="${esc(window.t('cs.ne_close'))}">${X_ICON}</button>`;
			inner.querySelector('.pdf-float-close').onclick = closeNote;
			_neCommonBtns(acts, rel, entry);
			_vtMarkActive(null);
			return;
		}
		if (VT_TEXT_EXTS.includes(suffix)) {
			inner.innerHTML = `<div class="vt-info" style="padding:16px">${esc(window.t('cs.ne_opening'))}</div>`;
			let res,
				data = {};
			try {
				res = await fetch(
					`/files/read?brain=${encodeURIComponent(fbrain())}&path=${encodeURIComponent(rel)}`,
				);
				data = await res.json().catch(() => ({}));
			} catch {
				_neRenderDownload(inner, acts, rel, entry);
				return;
			}
			if (res.status === 404) {
				_neRenderMissing(inner, acts, rel, entry, data.error);
				return;
			}
			if (!res.ok || data.error || data.content == null) {
				_neRenderDownload(inner, acts, rel, entry);
				return;
			}
			try {
				if (window.NaotaPin && data.abs)
					window.NaotaPin.set({ name: data.name || entry.name || rel, rel, abs: data.abs });
			} catch {}
			const isMarkdown = suffix === '.md';
			if (isMarkdown) {
				try {
					await _ensureTurndown();
				} catch {}
			} // để lưu bản render (WYSIWYG) → markdown
			const richOk = isMarkdown && !!window.TurndownService;
			inner.className =
				'ne-body' +
				(isMarkdown ? (richOk ? ' ne-md mode-wys' : ' ne-md mode-source') : ' mode-source');
			inner.innerHTML = isMarkdown
				? `<div class="ne-fmt"></div><div class="ne-panes"><div class="ne-prev ne-wys" id="neWys" contenteditable="true" spellcheck="false"></div><div class="ne-src"><textarea id="neText" spellcheck="false"></textarea></div></div>`
				: `<div class="ne-src"><textarea id="neText" spellcheck="false"></textarea></div>`;
			const ta = document.getElementById('neText');
			ta.value = data.content || '';
			let mdGetter = null;
			let automatic = null; // this file's autosave, created below
			const pokeAuto = () => {
				if (automatic) automatic.poke();
			};
			let setText = (text) => {
				ta.value = text;
			}; // puts a restored draft into the editor
			let micDest = () => ({ kind: 'ta', el: ta });
			if (isMarkdown) {
				const wys = document.getElementById('neWys');
				const neThuMuc = rel.includes('/') ? rel.slice(0, rel.lastIndexOf('/')) : '';
				wys.innerHTML = window.mdToHtml
					? window.mdToHtml(ta.value, null, { trinhSua: true, thuMuc: neThuMuc })
					: esc(ta.value);
				let activeMode = richOk ? 'wys' : 'source';
				wys.addEventListener('nt-task-toggle', () => {
					if (_neSaveFn) _neSaveFn();
				});
				const wysToSrc = () => {
					const markdown = _mdFromHtml(wys.innerHTML);
					if (markdown != null) ta.value = markdown;
				};
				const srcToWys = () => {
					wys.innerHTML = window.mdToHtml
						? window.mdToHtml(ta.value, null, { trinhSua: true, thuMuc: neThuMuc })
						: esc(ta.value);
				};
				setText = (text) => {
					ta.value = text;
					srcToWys();
					if (recount) recount();
				};
				micDest = () => (activeMode === 'wys' ? { kind: 'wys', el: wys } : { kind: 'ta', el: ta });
				let recount = null;
				_neBuildToolbar(inner.querySelector('.ne-fmt'), {
					mode: () => activeMode,
					ta,
					wys,
					onChange: () => {
						if (recount) recount();
						pokeAuto();
					},
				}); // thanh công cụ chạy cả 2 chế độ
				recount = _neGanDemTu(
					inner.querySelector('.ne-fmt'),
					() =>
						activeMode === 'wys'
							? { text: wys.innerText, md: false }
							: { text: ta.value, md: true },
					[ta, wys],
				);
				mdGetter = () =>
					activeMode === 'wys'
						? _mdFromHtml(wys.innerHTML) != null
							? _mdFromHtml(wys.innerHTML)
							: ta.value
						: ta.value;
				const segment = document.createElement('span');
				segment.className = 'ne-seg';
				[
					[window.t('common.edit'), 'mode-wys'],
					[window.t('cs.ne_source'), 'mode-source'],
				].forEach(([label, klass]) => {
					const btn = document.createElement('button');
					btn.textContent = label;
					btn.classList.toggle(
						'active',
						klass === (activeMode === 'wys' ? 'mode-wys' : 'mode-source'),
					);
					btn.onclick = () => {
						const toSource = klass === 'mode-source';
						if (toSource && activeMode === 'wys') wysToSrc();
						else if (!toSource && activeMode === 'source') srcToWys();
						activeMode = toSource ? 'source' : 'wys';
						inner.className = 'ne-body ne-md ' + klass;
						if (recount) recount();
						segment.querySelectorAll('button').forEach((val) => val.classList.remove('active'));
						btn.classList.add('active');
					};
					segment.appendChild(btn);
				});
				acts.appendChild(segment);
			} else {
				try {
					const highlightLang = window.NaotaCodeHL ? window.NaotaCodeHL.langFromPath(rel) : '';
					if (highlightLang) window.NaotaCodeHL.attach(ta, highlightLang);
				} catch {}
				// File chữ khác không có thanh định dạng: bộ đếm đứng đầu thanh nút phía trên, đếm nguyên văn.
				_neGanDemTu(acts, () => ({ text: ta.value, md: false }), [ta]);
				// .html: opens on the PREVIEW, like an artifact, with a Code tab (html-preview.js).
				if (window.NaotaHtmlPreview && window.NaotaHtmlPreview.isHtmlPath(rel))
					_neHtmlTabs(inner, acts, ta, rel);
			}
			const saveButton = document.createElement('button');
			saveButton.innerHTML = SAVE_ICON + ' ' + esc(window.t('common.save'));
			saveButton.title = window.t('cs.ne_save_title');
			const getter = () => (mdGetter ? mdGetter() : ta.value);
			_neLayNoiDung = getter;
			try {
				_neGocText = _neLayNoiDung();
			} catch {
				_neGocText = null;
			}
			const write = async (text, opt) => {
				const form = new FormData();
				form.append('brain', fbrain());
				form.append('path', rel);
				form.append('content', text);
				try {
					const resp = await (
						await fetch('/files/write', {
							method: 'POST',
							body: form,
							keepalive: !!(opt && opt.keepalive),
						})
					).json();
					if (resp.ok) {
						if (_neLayNoiDung === getter) _neGocText = text; // vừa lưu = mốc mới, không thì rời file lại lưu lần nữa
						return true;
					}
				} catch {
					/* the autosave keeps the words and tries again */
				}
				return false;
			};
			// The button shows the autosave state, like Google Docs: Save, Saving..., Saved, or the error.
			const drawSave = (stat) => {
				saveButton.classList.toggle('ne-saved', stat === 'saved');
				saveButton.classList.toggle('ne-save-err', stat === 'error');
				saveButton.innerHTML =
					stat === 'saved'
						? CHECK_ICON + ' ' + esc(window.t('cs.ne_saved'))
						: stat === 'saving'
							? SAVE_ICON + ' ' + esc(window.t('cs.ne_saving'))
							: stat === 'error'
								? WARN_ICON + ' ' + esc(window.t('cs.ne_save_err'))
								: SAVE_ICON + ' ' + esc(window.t('common.save'));
				saveButton.title = window.t(stat === 'error' ? 'cs.ne_save_err_title' : 'cs.ne_save_title');
			};
			if (window.NaotaAutosave) {
				automatic = window.NaotaAutosave.attach({
					key: fbrain() + '::' + rel,
					original: data.content || '',
					get: getter,
					baseline: _neGocText,
					save: write,
					sources: [ta, document.getElementById('neWys')],
					apply: setText,
					onStatus: drawSave,
					onRestored: () => {
						try {
							toast(window.t('cs.ne_draft_restored'));
						} catch {}
					},
				});
				_neAuto = automatic;
				_neSaveFn = () => automatic.flush();
			} else {
				_neSaveFn = async () => {
					const good = await write(getter());
					drawSave(good ? 'saved' : 'error');
					return good;
				};
			}
			saveButton.onclick = () => _neSaveFn();
			acts.appendChild(saveButton);
			if (window.NaotaEditorDictate && (isMarkdown || suffix === '.txt')) {
				_neMic = window.NaotaEditorDictate.attach({
					host: inner.querySelector('.ne-fmt') || acts,
					target: micDest,
					onChange: pokeAuto,
				});
				if (!inner.querySelector('.ne-fmt')) acts.insertBefore(_neMic.button, saveButton);
			}
			_neCommonBtns(acts, rel, entry);
			_vtMarkActive(isMarkdown ? rel : null);
			if (!inner.classList.contains('mode-preview')) ta.focus(); // a preview needs no keyboard (phones)
			return;
		}
		_neRenderDownload(inner, acts, rel, entry);
		_vtMarkActive(null);
	}

	function _neHtmlTabs(content, acts, ta, rel) {
		const HP = window.NaotaHtmlPreview;
		const prev = document.createElement('div');
		prev.className = 'ne-prev ne-html-prev';
		content.appendChild(prev);
		content.className = 'ne-body mode-preview';
		let shown = null;
		const draw = () => {
			if (shown === ta.value) return;
			shown = ta.value;
			HP.render(prev, ta.value, rel, (entry) => _vtRaw(entry));
		};
		const segment = document.createElement('span');
		segment.className = 'ne-seg';
		[
			['preview', window.t('crender.ap_preview')],
			['source', window.t('crender.ap_source')],
		].forEach(([kind, label]) => {
			const btn = document.createElement('button');
			btn.type = 'button';
			btn.textContent = label;
			btn.classList.toggle('active', kind === 'preview');
			btn.onclick = () => {
				content.className = 'ne-body mode-' + kind;
				segment
					.querySelectorAll('button')
					.forEach((val) => val.classList.toggle('active', val === btn));
				if (kind === 'preview') draw();
				else ta.focus();
			};
			segment.appendChild(btn);
		});
		acts.insertBefore(segment, acts.firstChild);
		draw();
	}

	window.addEventListener('naota:i18n', () => {
		try {
			const stat = window.Alpine && Alpine.store('nav');
			if (stat) stat.i18nTick++;
		} catch {
			/* Alpine chưa dựng xong - lát nữa nó đọc từ điển đã đầy rồi */
		}
		try {
			const stat = window.Alpine && Alpine.store('nav');
			if (
				stat &&
				stat.active === 'workspace' &&
				window.NaotaWorkspace &&
				window.NaotaWorkspace.dungKhiChuaCoTuDien &&
				window.NaotaWorkspace.dungKhiChuaCoTuDien()
			) {
				renderPage('workspace');
			}
		} catch {
			/* dựng lại hỏng thì giữ khung cũ, phần quét nhãn tĩnh bên dưới vẫn phải chạy */
		}
		try {
			window.NaotaI18n && NaotaI18n.applyDom();
		} catch {
			/* noop */
		}
		// Both interface language pickers (sidebar and Settings) follow the language in use, no reload needed.
		try {
			for (const key of ['railLang', 'vpUiLang']) {
				const picker = document.getElementById(key);
				if (picker && window.NaotaI18n && picker.value !== NaotaI18n.lang())
					picker.value = NaotaI18n.lang();
			}
		} catch {
			/* noop */
		}
	});

	function initRailTooltip() {
		const navBar = document.querySelector('.rail-nav');
		if (!navBar) return;
		let hint = document.getElementById('railTip');
		if (!hint) {
			hint = document.createElement('div');
			hint.id = 'railTip';
			hint.className = 'rail-tip';
			document.body.appendChild(hint);
		}
		let tick = null,
			current = null;
		const collapsed = () => document.body.classList.contains('rail-collapsed');
		navBar.addEventListener('mouseover', (ev) => {
			const button = ev.target.closest('.rail-item');
			if (!button || !collapsed() || button === current) return;
			current = button;
			if (button.hasAttribute('title')) {
				button.dataset.tip = button.getAttribute('title');
				button.removeAttribute('title');
			} // chặn tooltip native chậm
			clearTimeout(tick);
			tick = setTimeout(() => {
				const text = button.dataset.tip || '';
				if (!text) return;
				const resp = button.getBoundingClientRect();
				hint.textContent = text;
				hint.style.top = resp.top + resp.height / 2 + 'px';
				hint.style.left = resp.right + 8 + 'px';
				hint.classList.add('show');
			}, 90);
		});
		navBar.addEventListener('mouseout', (ev) => {
			const button = ev.target.closest('.rail-item');
			if (!button) return;
			if (ev.relatedTarget && button.contains(ev.relatedTarget)) return;
			clearTimeout(tick);
			hint.classList.remove('show');
			if (button.dataset.tip && !button.hasAttribute('title'))
				button.setAttribute('title', button.dataset.tip); // trả title cho accessibility
			if (button === current) current = null;
		});
	}

	let _engineDead = [];
	async function refreshEngineBanner() {
		const btn = document.getElementById('engineBanner');
		if (!btn) return;
		let data;
		try {
			const resp = await fetch('/connect/health', { cache: 'no-store' });
			if (!resp.ok) return; // chưa đăng nhập dashboard thì thôi, đừng nháy lỗi
			data = await resp.json();
		} catch {
			return;
		}
		_engineDead = Object.entries(data.engines || {}).filter(
			([, record]) => record && record.ok === false,
		);
		drawEngineBanner();
	}

	function drawEngineBanner() {
		const btn = document.getElementById('engineBanner');
		if (!btn) return;
		const gone = _engineDead;
		if (!gone.length) {
			btn.hidden = true;
			return;
		}
		btn.innerHTML = WARN_ICON + ' ' + esc(window.t('cs.eng_nomodel'));
		const [label, record] = gone[0];
		btn.title =
			window.t('cs.eng_dead', { ten: label, loi: record.message || window.t('cs.eng_noresp') }) +
			' ' +
			window.t('cs.eng_gotomodels');
		btn.hidden = false;
	}
	window.addEventListener('naota:i18n', drawEngineBanner);

	function boot() {
		document.body.classList.add('has-rail');
		try {
			if (localStorage.getItem('naota_vault_thu') === '1') document.body.classList.add('vault-thu');
		} catch {}
		const ccText = document.getElementById('chatColThu'),
			ccModel = document.getElementById('chatColMo');
		const datChatColThu = (probe) => {
			document.body.classList.toggle('chatcol-thu', probe);
			try {
				localStorage.setItem('naota_chatcol_thu', probe ? '1' : '0');
			} catch {}
		};
		if (ccText) ccText.onclick = () => datChatColThu(true);
		if (ccModel) ccModel.onclick = () => datChatColThu(false);
		try {
			if (localStorage.getItem('naota_chatcol_thu') === '1')
				document.body.classList.add('chatcol-thu');
		} catch {}
		refreshEngineBanner();
		setInterval(refreshEngineBanner, 90000);
		const _eb = document.getElementById('engineBanner');
		if (_eb) _eb.addEventListener('click', () => navigateTo('models'));
		const release = document.getElementById('railVersion');
		if (release) {
			// Hiện tạm, thay ngay bằng phiên bản thật từ server. Số tạm lấy từ khối naota-fresh mà index.html (luôn mới) mang
			// theo: /version mà trượt (máy chủ đang khởi động) thì vẫn đúng số, không phải con số dự phòng cũ như từng thấy.
			let tempVer = APP_VERSION;
			try {
				tempVer =
					JSON.parse(document.getElementById('naota-fresh').textContent).version || APP_VERSION;
			} catch {}
			release.textContent = 'NAOTA v' + tempVer;
			fetch('/version')
				.then((resp) => resp.json())
				.then((data) => {
					if (data && data.current) release.textContent = 'NAOTA v' + data.current;
					// Có bản mới thì mục Cập nhật trên thanh bên mang chấm "Mới" cho tới khi cập nhật xong.
					Alpine.store('nav').updAvail = !!(data && data.update_available);
				})
				.catch(() => {});
		}
		const stat = document.getElementById('studio');
		if (stat)
			new MutationObserver(recomputeGraph).observe(stat, {
				attributes: true,
				attributeFilter: ['class'],
			});
		window.matchMedia('(max-width: 860px)').addEventListener('change', recomputeGraph);
		const gState = document.getElementById('graphSource');
		if (gState)
			gState.addEventListener('change', () => {
				const current = Alpine.store('nav').active;
				if (current !== 'home') renderPage(current);
				_vtCache.clear();
				_vtIndex = null;
				_vtActivePath = null;
				renderVaultTree();
				// Ghim của brain cũ trỏ ra ngoài brain mới → bỏ, kẻo Naota sửa nhầm file brain khác.
				try {
					if (window.NaotaPin) window.NaotaPin.clear();
				} catch {}
				_neLichSu = [];
				_neViTri = -1;
				_neVeNutLui();
			});

		renderVaultTree();
		initRailTooltip(); // tooltip nhanh cho rail thu gọn
		khoiPhucTrang();
		// the start-up screen waits from here for the first page's own "Loading..." lines to go (boot-splash.js).
		try {
			if (window.NaotaBoot) window.NaotaBoot.pageStarted();
		} catch {}
		try {
			if (window.NaotaCockpit && window.NaotaCockpit.firstPage)
				window.NaotaCockpit.firstPage(Alpine.store('nav').active);
		} catch {}

		let deepHashDone = null;
		const runDeepLink = () => {
			const hh = location.hash || '';
			if (hh === deepHashDone) return;
			deepHashDone = hh;
			try {
				const match = /^#open=(.+)$/.exec(hh);
				if (match) openVaultPath(decodeURIComponent(match[1]));
				const col = /^#cs=(.+)$/.exec(hh);
				if (col) moCongSu(decodeURIComponent(col[1]));
				const entry = deepLinkPage(hh);
				if (entry) Alpine.store('nav').go(entry);
				const tok = deepLinkTask(hh);
				if (tok) openTaskLink(tok);
				const view = deepLinkConv(hh);
				if (view) openConvLink(view);
			} catch {}
		};
		window.addEventListener('hashchange', runDeepLink);

		freshSettings().then(async (str) => {
			try {
				const IC = window.NaotaI18n;
				const langs0 = str.lang_list || [];
				const server = String((str.locale && str.locale.ui_lang) || '');
				const srvChon = server && (str.locale && str.locale.ui_lang_nguon) !== 'tu_dong';
				if (IC && !IC.daChon()) {
					if (srvChon && langs0.some((ln) => ln.ma === server)) {
						if (server !== IC.lang()) await IC.setLang(server);
					} else if (!server && uiLangChoices(str).some((ln) => ln.ma === IC.lang())) {
						saveSetting('locale', { ui_lang: uiLangForServer(IC.lang(), str), tu_dong: true });
					}
				}
			} catch {
				/* lỗi thì giữ ngôn ngữ đang hiện, không chặn phần còn lại */
			}
			// Interface language picker at the foot of the sidebar. Same list as Settings (uiLangChoices); shown only with
			// two or more languages, since a single option is decoration.
			try {
				const wrapper = document.getElementById('railLangWrap');
				const picker = document.getElementById('railLang');
				const languages = uiLangChoices(str);
				if (wrapper && picker && languages.length > 1) {
					const current = (window.NaotaI18n && NaotaI18n.lang()) || 'vi';
					picker.innerHTML = languages
						.map(
							(ln) =>
								`<option value="${esc(ln.ma)}"${ln.ma === current ? ' selected' : ''}>${esc(ln.ten)}</option>`,
						)
						.join('');
					picker.onchange = async () => {
						// Apply on this device first, then save: the interface language is per device and must not wait on the network.
						try {
							await NaotaI18n.setLang(picker.value);
						} catch {
							/* noop */
						}
						saveSetting('locale', { ui_lang: uiLangForServer(picker.value, str) });
					};
					wrapper.hidden = false;
				}
			} catch {
				/* missing picker must not break the sidebar */
			}
			graphEnabled = !(str.dashboard && str.dashboard.graph_enabled === false);
			recomputeGraph();
			runDeepLink();
		});
	}

	if (window.Alpine && Alpine.version)
		boot(); // Alpine đã sẵn (hiếm)
	else document.addEventListener('alpine:initialized', boot);
})();
