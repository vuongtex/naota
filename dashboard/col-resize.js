/* col-resize.js - widen or narrow a column by dragging its edge.

   Pages that use it: the graph page (Vault column on the left, chat column on the right), the
   Chat page (Conversations / Folders column), Teams and the inbox. The Partners page began with a
   copy of its own in workspace.js and keeps to the same rules.

   Each width is a CSS variable set on `host` (say --hud-left-w); the column's CSS reads it and
   falls back to the old default while it is unset. A width the user dragged to is saved in
   localStorage. The handle is a labelled separator: mouse or finger drags it, the Left / Right
   arrows move it 16px at a time, a double click puts it back. Narrow layouts are left alone, as
   their CSS hides the handle.

   Options the Partners page shares:
   - `collapse: { below, run }`: let go narrower than `below` and the column folds away using the
     page's own collapse (`run`, usually a click on its collapse button); the width it had before
     is saved for the next time it opens.
   - `snap: { below, to, onSnap(on) }`: narrower than `below` jumps to `to` px (an avatar strip);
     `onSnap(true|false)` tells the page to switch its compact look on or off.
   - `miniTip`: the name card next to an avatar of a snapped strip, a single element
     (#wsMiniTip / .ws-mini-tip) for all pages. */
(() => {
	'use strict';

	const KEY_STEP = 16;
	const DEFAULT_KEEP = 360; // px always left over for the middle area
	const inBrowser = typeof window !== 'undefined';

	const t = (key, vars) => (inBrowser && window.t ? window.t(key, vars) : key);

	// Where a column with minimum `min` folds: 60px under it, matching the Partners list
	// (min 220, snaps at 160).
	const FOLD_AT = (min) => min - 60;

	const storage = {
		get(key) {
			try {
				return localStorage.getItem(key);
			} catch (err) {
				return null;
			}
		},
		set(key, value) {
			try {
				if (value == null) localStorage.removeItem(key);
				else localStorage.setItem(key, String(value));
			} catch (err) {
				/* storage is blocked: the width simply is not saved */
			}
		},
	};

	// Keep `w` within [min, max], and leave the middle `keep` px (less the other column, if any).
	const chan = (o, w) => {
		let limit = typeof o.max === 'function' ? o.max() : o.max;
		const room = o.total ? o.total() : 0;
		if (room)
			limit = Math.min(limit, room - (o.other ? o.other() || 0 : 0) - (o.keep || DEFAULT_KEEP));
		return Math.max(o.min, Math.min(limit, Math.round(w)));
	};

	// The width once the snap rule is applied: under snap.below it is the strip, else the clamp.
	const fit = (o, w) => (o.snap && w < o.snap.below ? o.snap.to : chan(o, w));

	const tellSnap = (o, on) => {
		if (o.snap && o.snap.onSnap) o.snap.onSnap(on);
	};

	const setWidth = (o, w) => {
		o.host.style.setProperty(o.varName, w + 'px');
		if (o.snap) tellSnap(o, w === o.snap.to);
	};

	// Put the saved width back (runs while the page is being built).
	const apply = (o) => {
		const saved = parseInt(storage.get(o.key) || '0', 10) || 0;
		if (saved) setWidth(o, fit(o, saved));
	};

	const measure = (el) => el.getBoundingClientRect().width;

	const NOOP = () => {};

	// Give `col` a drag handle. `edge` "right" puts it on the column's right edge (dragging right
	// widens), "left" on the left edge. The returned function takes the handle off again.
	const attach = (col, o) => {
		if (!col || col.querySelector(':scope > .col-resize')) return NOOP;
		const sign = o.edge === 'left' ? -1 : 1;
		const handle = document.createElement('div');
		handle.className = 'col-resize col-resize-' + (sign < 0 ? 'left' : 'right');
		handle.setAttribute('role', 'separator');
		handle.setAttribute('aria-orientation', 'vertical');
		handle.tabIndex = 0;
		// Hover and focus set the labels again, since the graph page attaches before i18n loads.
		const relabel = () => {
			handle.setAttribute('aria-label', t(o.label || 'common.resize_col'));
			handle.title = t('common.resize_hint');
		};
		relabel();
		handle.addEventListener('pointerenter', relabel);
		handle.addEventListener('focus', relabel);
		col.appendChild(handle);

		let start = null; // {x, w} captured on pointer down
		let wanted = 0; // width the pointer asked for before clamping, decides a fold on release
		const folding = (on) => {
			if (!col.classList) return;
			if (on === null) col.classList.remove('col-resize-folding');
			else col.classList.toggle('col-resize-folding', on);
		};
		const changed = () => {
			if (o.onChange) o.onChange();
		};
		const save = () => storage.set(o.key, Math.round(measure(col)));

		const resizeTo = (w) => {
			wanted = w;
			setWidth(o, fit(o, w));
			// Below the fold point CSS dims the column until the pointer moves back out.
			if (o.collapse) folding(w < o.collapse.below);
			changed();
		};

		const listeners = {
			pointerdown(e) {
				if (e.button !== 0) return;
				e.preventDefault();
				start = { x: e.clientX, w: measure(col) };
				try {
					handle.setPointerCapture(e.pointerId);
				} catch (err) {
					/* pointer capture is a nice-to-have */
				}
				document.body.classList.add('col-resizing');
			},
			pointermove(e) {
				if (start) resizeTo(start.w + (e.clientX - start.x) * sign);
			},
			pointerup() {
				if (!start) return;
				const original = start.w;
				start = null;
				document.body.classList.remove('col-resizing');
				folding(null);
				if (!(o.collapse && wanted < o.collapse.below)) return save();
				// Fold the column away, saving its pre-drag width so it reopens the same.
				const back = chan(o, original);
				setWidth(o, back);
				storage.set(o.key, Math.round(back));
				o.collapse.run();
			},
			keydown(e) {
				if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
				const by = e.key === 'ArrowLeft' ? -KEY_STEP : KEY_STEP;
				e.preventDefault();
				resizeTo(measure(col) + by * sign);
				save();
			},
			dblclick() {
				o.host.style.removeProperty(o.varName);
				storage.set(o.key, null);
				tellSnap(o, false);
				changed();
			},
		};
		handle.addEventListener('pointerdown', listeners.pointerdown);
		handle.addEventListener('pointermove', listeners.pointermove);
		handle.addEventListener('pointerup', listeners.pointerup);
		handle.addEventListener('pointercancel', listeners.pointerup);
		handle.addEventListener('keydown', listeners.keydown);
		handle.addEventListener('dblclick', listeners.dblclick);
		return () => {
			if (handle.parentNode) handle.parentNode.removeChild(handle);
		};
	};

	// ---- name card next to an avatar of a snapped strip ----
	// `d`: {ava (html), name, time, sub, stText, st}. The app has one card that moves from row to
	// row; while it shows, the row's own tooltip is parked, and hiding the card brings it back.

	let tipRow = null;

	const cardElement = () => {
		const found = document.getElementById('wsMiniTip');
		if (found) return found;
		const el = document.createElement('div');
		el.id = 'wsMiniTip';
		el.className = 'ws-mini-tip';
		el.setAttribute('role', 'tooltip');
		el.hidden = true;
		document.body.appendChild(el);
		return el;
	};

	const HTML_ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => HTML_ESC[c]);

	const tipHtml = (d) => {
		const ava = d.ava ? `<span class="ws-mini-tip-ava">${d.ava}</span>` : '';
		const when = d.time ? `<span class="ws-mini-tip-time">${esc(d.time)}</span>` : '';
		let out = `<div class="ws-mini-tip-head">${ava}<strong>${esc(d.name)}</strong>${when}</div>`;
		if (d.sub) out += `<div class="ws-mini-tip-sub">${esc(d.sub)}</div>`;
		if (d.stText) {
			out +=
				'<div class="ws-mini-tip-st" data-st="' + esc(d.st || '') + '">' + esc(d.stText) + '</div>';
		}
		return out;
	};

	// Move an attribute's value to another attribute name (used to park and restore `title`).
	const moveAttr = (node, from, to) => {
		if (!node.hasAttribute(from)) return;
		node.setAttribute(to, node.getAttribute(from));
		node.removeAttribute(from);
	};

	const tipHide = () => {
		const card = document.getElementById('wsMiniTip');
		if (card) card.hidden = true;
		if (tipRow) moveAttr(tipRow, 'data-tip-title', 'title');
		tipRow = null;
	};

	const tipShow = (row, d) => {
		tipHide();
		const card = cardElement();
		card.innerHTML = tipHtml(d);
		moveAttr(row, 'title', 'data-tip-title');
		tipRow = row;
		card.hidden = false;
		const box = row.getBoundingClientRect();
		const tall = card.getBoundingClientRect().height;
		const middle = box.top + box.height / 2 - tall / 2;
		card.style.left = Math.round(box.right + 8) + 'px';
		card.style.top =
			Math.round(Math.max(8, Math.min(window.innerHeight - tall - 8, middle))) + 'px';
	};

	// Let go under the fold point and the column folds by clicking its own button.
	const press = (selector) => () => {
		const btn = document.querySelector(selector);
		if (btn) btn.click();
	};

	// Graph page: the Vault column (.hud-left) and the chat column (.hud-right) of .hud-body. The
	// variables are set on <html> so every .hud-body grid rule (a column folded to 44px too) sees them.
	const hud = () => {
		const body = document.querySelector('.hud-body');
		if (!body) return;
		const vaultCol = body.querySelector(':scope > .hud-left');
		const chatCol = body.querySelector(':scope > .hud-right');
		const widthOrZero = (el) => (el ? measure(el) : 0);
		const base = () => ({
			host: document.documentElement,
			total: () => body.clientWidth,
			keep: DEFAULT_KEEP,
		});
		const vault = Object.assign(base(), {
			varName: '--hud-left-w',
			key: 'naota_hud_left_w',
			min: 200,
			max: 560,
			edge: 'right',
			label: 'common.resize_vault',
			other: () => widthOrZero(chatCol),
			collapse: { below: FOLD_AT(200), run: press('#vtCollapse') },
		});
		const chat = Object.assign(base(), {
			varName: '--hud-right-w',
			key: 'naota_hud_right_w',
			min: 280,
			max: 820,
			edge: 'left',
			label: 'common.resize_chatcol',
			other: () => widthOrZero(vaultCol),
			collapse: { below: FOLD_AT(280), run: press('#chatColThu') },
		});
		apply(vault);
		apply(chat);
		attach(vaultCol, vault);
		attach(chatCol, chat);
	};

	const api = {
		attach,
		apply,
		chan,
		fit,
		hud,
		FOLD_AT,
		miniTip: { show: tipShow, hide: tipHide, html: tipHtml },
	};
	if (inBrowser) {
		window.NaotaColResize = api;
		if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', hud);
		else hud();
	}
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
