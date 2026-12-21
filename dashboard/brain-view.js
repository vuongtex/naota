// brain-view.js: hai nút nằm trên bộ não, nút mắt và nút chiếu lại.
// Nút mắt giấu nhãn thư mục, số % và thanh Agents/Skills/Workflows. Đồ thị với trạng thái thì để yên.
(() => {
	const STORAGE_KEY = 'naota.brainOverlaysHidden';
	const OFF_CLASS = 'brain-overlays-hidden';
	const say = (key) => window.t(key);

	// Trình duyệt chặn bộ nhớ thì coi như chưa từng lưu, lúc ghi thì bỏ qua.
	const guarded = (job, fallback) => {
		try {
			return job();
		} catch (_blocked) {
			return fallback;
		}
	};
	const readPref = () => guarded(() => localStorage.getItem(STORAGE_KEY) === '1', false);
	const writePref = (off) => guarded(() => localStorage.setItem(STORAGE_KEY, off ? '1' : '0'));

	function wireEye(stage, eye) {
		const apply = (off) => {
			stage.classList.toggle(OFF_CLASS, off);
			eye.setAttribute('aria-pressed', String(off));
			eye.setAttribute('aria-label', say(off ? 'bview.overlay_show_aria' : 'orb.overlay_aria'));
			eye.title = say(off ? 'bview.overlay_show_title' : 'orb.overlay_title');
		};
		const current = () => stage.classList.contains(OFF_CLASS);

		apply(readPref());
		// Từ điển i18n về bằng fetch, tức là SAU DOMContentLoaded. Lần apply() ngay trên chạy lúc
		// window.t() còn trả lại chính cái khoá, nên aria-label và title của nút mắt sẽ kẹt ở chuỗi
		// "bview.overlay_show_aria". Bắt "naota:i18n" để ghi lại bằng chữ thật. Đổi ngôn ngữ giao diện
		// cũng bắn sự kiện này.
		window.addEventListener('naota:i18n', () => apply(current()));
		eye.addEventListener('click', () => {
			const next = !current();
			apply(next);
			writePref(next);
		});
		// Mở Naota ở mấy tab thì tab này theo tab kia.
		window.addEventListener('storage', (change) => {
			if (change.key === STORAGE_KEY) apply(change.newValue === '1');
		});
	}

	// Nút "cuộc đời bộ não": chiếu lại cảnh các note mọc dần theo ngày tạo.
	function wireTimelapse(play) {
		const paint = (on) => {
			play.classList.toggle('playing', on);
			play.setAttribute('aria-pressed', String(on));
			play.title = say(on ? 'bview.timelapse_stop_title' : 'orb.timelapse_title');
		};
		const press = () => {
			const graph = window.__naotaGraph;
			const ready = graph && typeof graph.startTimelapse === 'function';
			if (!ready) play.title = say('bview.graph_not_ready');
			// Đang chiếu thì dừng. Sự kiện kết thúc ở dưới tự đưa nút về nghỉ.
			else if (graph.timelapseRunning) graph.stopTimelapse();
			else if (graph.startTimelapse()) paint(true);
		};

		play.addEventListener('click', press);
		// Phim hết, hoặc bị bấm dừng, thì nút về nghỉ.
		window.addEventListener('naota-timelapse-end', () => paint(false));
		// Giống nút mắt: chú thích do JS ghi thì phải ghi lại khi từ điển về hay khi đổi ngôn ngữ.
		window.addEventListener('naota:i18n', () => paint(play.classList.contains('playing')));
	}

	function boot() {
		const stage = document.querySelector('.hud-center');
		const eye = document.getElementById('brainOverlayToggle');
		if (!stage || !eye) return;
		wireEye(stage, eye);
		const play = document.getElementById('graphTimelapseBtn');
		if (play) wireTimelapse(play);
	}

	if (document.readyState !== 'loading') boot();
	else document.addEventListener('DOMContentLoaded', boot);
})();
