// NAOTA light / dark tone, chosen by the user or flipped by the clock.
// Each device keeps its choice in localStorage "naota.theme": "light", "dark" or "auto".
// A device that has never chosen is light (the 1.0.0 default); a stored value always wins.
// "auto" reads the span in "naota.theme.schedule" ("06:00-18:00"): light from the first time
// until the second, dark the rest of the day. The span may run past midnight.
// Light puts data-theme="light" on <html>; dark takes the attribute off, so the :root defaults
// are dark even before this file runs. index.html has a pre-paint snippet at the top that
// applies the same rule so nothing flashes; keep the two in step.
// The old "dim" value counts as dark and is rewritten once during start-up.
// Canvas layers cannot read CSS variables, so they listen for "naota-theme-change".
(() => {
	const MODE_KEY = 'naota.theme';
	const SPAN_KEY = 'naota.theme.schedule';
	const DEFAULT_SPAN = { light: '06:00', dark: '18:00' };
	const root = document.documentElement;

	const storage = {
		get(key) {
			try {
				return localStorage.getItem(key) || '';
			} catch (err) {
				return '';
			}
		},
		set(key, value) {
			try {
				localStorage.setItem(key, value);
			} catch (err) {
				/* private mode or a full quota: the choice is simply not kept */
			}
		},
	};

	// "HH:MM" as minutes since midnight, or -1 if the text is no valid time.
	const minutesOf = (text) => {
		const m = /^(\d{1,2}):(\d{2})$/.exec(String(text || '').trim());
		if (!m) return -1;
		const [h, min] = [Number(m[1]), Number(m[2])];
		return h > 23 || min > 59 ? -1 : h * 60 + min;
	};

	const pad = (n) => (n < 10 ? '0' : '') + n;
	const clockText = (total) => pad(Math.floor(total / 60)) + ':' + pad(total % 60);

	// "auto" only if the user chose it; the old "dim" is dark; everything else is light.
	const mode = () => {
		const stored = storage.get(MODE_KEY);
		if (stored === 'auto') return 'auto';
		return stored === 'dark' || stored === 'dim' ? 'dark' : 'light';
	};

	const schedule = () => {
		const [from, until] = storage.get(SPAN_KEY).split('-');
		const a = minutesOf(from);
		const b = minutesOf(until);
		return a < 0 || b < 0
			? { light: DEFAULT_SPAN.light, dark: DEFAULT_SPAN.dark }
			: { light: clockText(a), dark: clockText(b) };
	};

	// Two equal times leave no light part at all, so the whole day stays dark.
	const lightAt = (date, win) => {
		const a = minutesOf(win.light);
		const b = minutesOf(win.dark);
		if (a === b) return false;
		const now = date.getHours() * 60 + date.getMinutes();
		const afterStart = now >= a;
		const beforeEnd = now < b;
		return a < b ? afterStart && beforeEnd : afterStart || beforeEnd; // second case: overnight
	};

	const wantLight = () => {
		const m = mode();
		return m === 'auto' ? lightAt(new Date(), schedule()) : m === 'light';
	};

	const isLight = () => root.getAttribute('data-theme') === 'light';

	// Colour of the mobile browser bar, the header background (--bg2) of each tone.
	const paintBrowserBar = (light) => {
		let meta = document.querySelector('meta[name="theme-color"]');
		if (!meta) {
			meta = document.createElement('meta');
			meta.setAttribute('name', 'theme-color');
			document.head.appendChild(meta);
		}
		meta.setAttribute('content', light ? '#ffffff' : '#161a21');
	};

	// English text shown until the i18n dictionary is in (this file runs very early).
	const BEFORE_I18N = {
		'top.theme_auto_light': 'Auto by time, light now - click to pick dark by hand',
		'top.theme_auto_dark': 'Auto by time, dark now - click to pick light by hand',
		'top.theme_light': 'Light theme is on - click to switch to dark',
		'top.theme_dark': 'Dark theme is on - click to switch to light',
	};

	const labelButton = (light) => {
		const btn = document.getElementById('themeToggle');
		if (!btn) return;
		btn.setAttribute('aria-pressed', String(!!light));
		const key = (mode() === 'auto' ? 'top.theme_auto_' : 'top.theme_') + (light ? 'light' : 'dark');
		const said = window.t ? window.t(key) : key;
		btn.title = said === key ? BEFORE_I18N[key] : said;
		btn.setAttribute('aria-label', btn.title);
	};
	// Label again when the dictionary has arrived.
	window.addEventListener('naota:i18n', () => labelButton(isLight()));

	const announce = (light) => {
		try {
			const detail = { light, mode: mode() };
			window.dispatchEvent(new CustomEvent('naota-theme-change', { detail }));
			return;
		} catch (err) {
			/* no CustomEvent constructor: use the old API below */
		}
		try {
			const old = document.createEvent('Event');
			old.initEvent('naota-theme-change', false, false);
			window.dispatchEvent(old);
		} catch (err2) {
			/* nothing left to try */
		}
	};

	// Put a tone on screen. Unless `always` is set, repainting the tone already shown is quiet,
	// so the auto check every 30 s does not redraw the graph and mascot twice a minute.
	const render = (light, always) => {
		const changed = light !== isLight();
		if (light) root.setAttribute('data-theme', 'light');
		else root.removeAttribute('data-theme');
		paintBrowserBar(light);
		labelButton(light);
		if (changed || always) announce(light);
	};

	// The old public form apply(light, persist): a call from outside counts as a manual choice.
	const apply = (light, persist) => {
		if (persist) storage.set(MODE_KEY, light ? 'light' : 'dark');
		render(!!light, true);
	};

	const setMode = (choice) => {
		storage.set(MODE_KEY, choice === 'light' || choice === 'dark' ? choice : 'auto');
		render(wantLight(), true);
	};

	function setSchedule(light, dark) {
		const a = minutesOf(light);
		const b = minutesOf(dark);
		if (a < 0 || b < 0) return false;
		storage.set(SPAN_KEY, clockText(a) + '-' + clockText(b));
		if (mode() === 'auto') render(wantLight(), true);
		else announce(isLight()); // the Settings status line refreshes on this
		return true;
	}

	// When the tone flips next ("HH:MM"); only says something in auto mode.
	const nextChange = () => {
		const win = mode() === 'auto' ? schedule() : null;
		if (!win || win.light === win.dark) return '';
		return isLight() ? win.dark : win.light;
	};

	// The top-bar button always picks the opposite tone by hand, from auto as well; going back
	// to auto happens in Settings, so a single click always gives the tone the user is after.
	const toggle = () => apply(!isLight(), true);

	// Add a redraw callback; it is also called at once with the tone shown now.
	const on = (callback) => {
		if (typeof callback !== 'function') return;
		window.addEventListener('naota-theme-change', (evt) => {
			callback(!!(evt && evt.detail ? evt.detail.light : isLight()));
		});
		try {
			callback(isLight());
		} catch (err) {
			/* one faulty listener must not break start-up */
		}
	};

	window.naotaTheme = {
		isLight,
		apply,
		toggle,
		mode,
		setMode,
		schedule,
		setSchedule,
		nextChange,
		lightAt,
		on,
	};

	// Auto mode checks again every 30 s and each time the tab comes back. A timer set for the
	// exact switch moment would slip with sleep or background throttling; comparing is cheap.
	const recheck = () => {
		if (mode() === 'auto') render(wantLight(), false);
	};

	const start = () => {
		if (storage.get(MODE_KEY) === 'dim') storage.set(MODE_KEY, 'dark'); // migrate once
		render(wantLight(), true);
		const btn = document.getElementById('themeToggle');
		if (btn) btn.addEventListener('click', toggle);
		setInterval(recheck, 30000);
		document.addEventListener('visibilitychange', () => {
			if (!document.hidden) recheck();
		});
		window.addEventListener('focus', recheck);
		// Every open tab follows a change made in any of them.
		window.addEventListener('storage', (evt) => {
			if (evt.key === MODE_KEY || evt.key === SPAN_KEY) render(wantLight(), true);
		});
	};

	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
})();
