/* reorder-dialog.js - one "Reorder" box for all the lists the owner puts in order by hand.

   It mirrors the Reorder mode of the brain picker (brain-picker.js: drag by the handle or press
   the up and down arrows, then Done), so all of these lists act the same:
     - chat panel projects (sessions-ui.js, POST /projects/order),
     - pinned chats (sessions-ui.js, POST /sessions/pin-order),
     - Partners and Teams tags (workspace.js, teams.js, POST /ui/order),
     - the left menu (console.js, POST /ui/order scope "rail"), which also uses the optional parts below.
   NaotaReorder.open({title, hint, items: [{id, label, icon}], save(ids) -> Promise<"" | error text>}).
   Optional: an item with `fixed` is a section name (no handle, arrows or eye; other rows pass over it),
   `html` is a ready-made icon; toggle {isOff(items, i), apply(items, i) -> items, onLabel, offLabel}
   adds an eye to each row; reset {label, items()} adds a button that fills in the default list.
   NaotaReorder.rank(scope, key) and sortTags(list, scope, keyOf, nameOf) look up the stored tag
   orders (GET /ui/order, read once and again after every save). Pure helpers are exported for node. */
((root) => {
	'use strict';

	const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);

	// ---- pure helpers (they run under node) ----

	// A copy of `list` with the entry at `from` shifted to `to` (kept in range). A bad `from` is a no-op.
	const moveItem = (list, from, to) => {
		const out = list.slice();
		if (from >= 0 && from < out.length) {
			const [taken] = out.splice(from, 1);
			out.splice(Math.min(out.length, Math.max(0, to)), 0, taken);
		}
		return out;
	};

	// `list` in the stored `order` (of keys): keys that were saved come first, in saved order, and the
	// others follow, sorted by `nameOf` with Vietnamese collation.
	const sortBy = (list, order, keyOf, nameOf) => {
		const place = {};
		(order || []).forEach((key, i) => {
			if (!own(place, key)) place[key] = i;
		});
		const byOrder = (a, b) => {
			const ka = keyOf(a);
			const kb = keyOf(b);
			const inA = own(place, ka);
			const inB = own(place, kb);
			if (inA && inB) return place[ka] - place[kb];
			if (inA || inB) return inA ? -1 : 1;
			return String(nameOf(a)).localeCompare(String(nameOf(b)), 'vi');
		};
		return (list || []).slice().sort(byOrder);
	};

	const sameOrder = (a, b) => {
		const x = a || [];
		const y = b || [];
		return x.length === y.length && x.every((v, i) => v === b[i]);
	};

	let savedOrders = {};

	const rank = (scope, key) => {
		const at = (savedOrders[scope] || []).indexOf(key);
		return at < 0 ? null : at;
	};

	// The stored order of one scope, or undefined while the server has not answered yet.
	const saved = (scope) => savedOrders[scope];

	const sortTags = (list, scope, keyOf, nameOf) =>
		sortBy(list, savedOrders[scope] || [], keyOf, nameOf);

	const api = {
		moveItem,
		sortBy,
		sameOrder,
		saved,
		rank,
		sortTags,
		_setOrders: (value) => {
			savedOrders = value || {};
		},
	};
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
	if (!root || typeof document === 'undefined') return;
	root.NaotaReorder = api;

	// Lookups that must never throw, whatever the page's own helpers do.
	const safely = (fn, fallback) => {
		try {
			return fn();
		} catch (err) {
			return fallback;
		}
	};
	const t = (key, vars) => safely(() => (root.t ? root.t(key, vars) : key), key);
	const icon = (name) => safely(() => (root.ic ? root.ic(name) : ''), '');

	const ENTITY = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };
	const esc = (v) => (v == null ? '' : String(v)).replace(/[&<>"]/g, (c) => ENTITY[c]);

	const announce = () => {
		try {
			const detail = { orders: savedOrders };
			root.dispatchEvent(new CustomEvent('naota:order-changed', { detail }));
		} catch (err) {
			/* no CustomEvent: each page just keeps the order it has */
		}
	};

	const jsonOrEmpty = (resp) => resp.json().catch(() => ({}));

	// The stored tag orders, read once at start; pages sorting tags redraw when they change.
	const loadOrders = () =>
		fetch('/ui/order', { credentials: 'same-origin' })
			.then(jsonOrEmpty)
			.then((data) => {
				if (!(data && data.orders)) return;
				savedOrders = data.orders;
				announce();
			})
			.catch(() => {});

	// POST a form; resolves {ok, d}, where ok needs an HTTP success as well as `d.ok`.
	const post = (url, body) => {
		const form = new FormData();
		for (const name of Object.keys(body)) form.append(name, body[name]);
		return fetch(url, { method: 'POST', body: form, credentials: 'same-origin' })
			.then((resp) => jsonOrEmpty(resp).then((d) => ({ ok: resp.ok && d && d.ok, d })))
			.catch(() => ({ ok: false, d: { error: t('reorder.save_err') } }));
	};

	// Store the order of one tag list: (scope, keys) -> Promise<"" | error text>.
	const saveTags = (scope, keys) =>
		post('/ui/order', { scope, order: JSON.stringify(keys) }).then((res) => {
			const d = res.d;
			if (!res.ok) return (d && d.error) || t('reorder.save_err');
			savedOrders[scope] = (d && d.order) || keys;
			announce();
			return '';
		});

	Object.assign(api, { load: loadOrders, saveTags, post });

	// Where the dragged row ends up: beyond the midpoint of a row above it or below it.
	const dropIndex = (mids, from, y) => {
		const above = mids.findIndex((mid, i) => i < from && y < mid);
		let landing = above < 0 ? from : above;
		for (let i = mids.length - 1; i > from; i -= 1) {
			if (y > mids[i]) return i;
		}
		return landing;
	};

	// Drag one ".chonnao-hang" of `list` by its ".chonnao-cam": that row tracks the pointer while the others
	// move out of the way once it passes their midpoint. When it lands somewhere new `onDrop(from, to)`
	// runs, then `after()` (the redraw). pet-menu.js uses it as well, so hand-sorted lists move alike.
	const dragRow = (e, list, onDrop, after) => {
		const grip = e.target.closest && e.target.closest('.chonnao-cam');
		if (!grip || !list.contains(grip)) return false;
		const held = grip.closest('.chonnao-hang');
		e.preventDefault();
		const rows = Array.from(list.querySelectorAll('.chonnao-hang'));
		const from = rows.indexOf(held);
		const startY = e.clientY;
		const mids = rows.map((row) => {
			const box = row.getBoundingClientRect();
			return box.top + box.height / 2;
		});
		const height = held.getBoundingClientRect().height;
		let to = from;
		held.classList.add('dragging');
		try {
			grip.setPointerCapture(e.pointerId);
		} catch (err) {
			/* pointer capture is a nice-to-have */
		}

		const shiftOf = (i) => {
			if (from < to && i > from && i <= to) return -height;
			return from > to && i < from && i >= to ? height : 0;
		};

		const onMove = (ev) => {
			const dy = ev.clientY - startY;
			held.style.transform = 'translateY(' + dy + 'px)';
			to = dropIndex(mids, from, mids[from] + dy);
			rows.forEach((row, i) => {
				if (row === held) return;
				const shift = shiftOf(i);
				row.style.transform = shift ? 'translateY(' + shift + 'px)' : '';
			});
		};

		const stops = ['pointerup', 'pointercancel'];
		const onEnd = () => {
			grip.removeEventListener('pointermove', onMove);
			for (const type of stops) grip.removeEventListener(type, onEnd);
			for (const row of rows) row.style.transform = '';
			held.classList.remove('dragging');
			if (to !== from && onDrop) onDrop(from, to);
			if (after) after();
		};

		grip.addEventListener('pointermove', onMove);
		for (const type of stops) grip.addEventListener(type, onEnd);
		return true;
	};
	api.dragRow = dragRow;

	// ---- the dialog ----

	const shellHtml = (opts) => {
		const title = esc(opts.title);
		const cancel = esc(t('reorder.cancel'));
		const head =
			`<div class="mdon-dau"><div class="mdon-tde">${title}</div>` +
			`<button class="mdon-x" type="button" data-ro-x="1" aria-label="${cancel}">×</button></div>`;
		const foot =
			'<div class="xepl-chan">' +
			(opts.reset
				? `<button type="button" class="kgian-nut xepl-goc" data-ro-reset="1">${esc(opts.reset.label)}</button>`
				: '') +
			`<button type="button" class="kgian-nut" data-ro-x="1">${cancel}</button>` +
			`<button type="button" class="kgian-nut primary" data-ro-done="1">${esc(t('reorder.done'))}</button></div>`;
		return (
			`<div class="mdon-hop xepl-hop" role="dialog" aria-modal="true" aria-label="${title}">` +
			head +
			`<div class="xepl-nhac">${esc(opts.hint || t('reorder.hint'))}</div>` +
			'<div class="bp-list ro-list"></div><div class="xepl-loi" role="status" hidden></div>' +
			foot +
			'</div>'
		);
	};

	const arrowHtml = (step, labelKey, iconName, disabled) =>
		`<button type="button" class="chonnao-muiten" data-move="${step}" aria-label="${esc(t(labelKey))}"` +
		`${disabled ? ' disabled' : ''}>${icon(iconName)}</button>`;

	const eyeHtml = (toggle, off) => {
		const text = esc(off ? toggle.onLabel : toggle.offLabel);
		return (
			`<button type="button" class="chonnao-muiten xepl-mat" data-toggle="1" title="${text}"` +
			` aria-label="${text}">${icon(off ? 'eye-off' : 'eye')}</button>`
		);
	};

	const rowHtml = (item, index, count, toggle, off) => {
		if (item.fixed)
			return `<div class="chonnao-hang xepl-nhom" data-i="${index}">${esc(item.label)}</div>`;
		const mark = item.html || (item.icon ? icon(item.icon) : '');
		const lead = mark ? `<span class="xepl-hinh">${mark}</span>` : '';
		return (
			`<div class="chonnao-hang chonnao-move${off ? ' xepl-an' : ''}" data-i="${index}">` +
			`<span class="chonnao-cam" title="${esc(t('reorder.drag'))}">${icon('arrow-up-down')}</span>` +
			lead +
			`<span class="chonnao-ten"><span class="chonnao-nhan2">${esc(item.label)}</span></span>` +
			(toggle ? eyeHtml(toggle, off) : '') +
			arrowHtml(-1, 'reorder.up', 'arrow-up', index === 0) +
			arrowHtml(1, 'reorder.down', 'arrow-down', index === count - 1) +
			'</div>'
		);
	};

	const idsOf = (items) => items.map((item) => item.id);
	const nearest = (target, selector) => (target.closest ? target.closest(selector) : null);

	const open = (opts) => {
		close();
		let items = (opts.items || []).slice();
		const initial = idsOf(items);
		let busy = false;
		const overlay = document.createElement('div');
		overlay.id = 'reorderBox';
		overlay.className = 'mdon-phu2 open';
		overlay.innerHTML = shellHtml(opts);
		document.body.appendChild(overlay);
		const list = overlay.querySelector('.ro-list');
		const errorBox = overlay.querySelector('.xepl-loi');
		const doneBtn = overlay.querySelector('[data-ro-done]');

		const render = () => {
			const { toggle } = opts;
			list.innerHTML = items
				.map((item, i) =>
					rowHtml(item, i, items.length, toggle, !!toggle && !item.fixed && toggle.isOff(items, i)),
				)
				.join('');
		};
		const showError = (text) => {
			errorBox.textContent = text;
			errorBox.hidden = false;
		};
		const setBusy = (flag) => {
			busy = flag;
			doneBtn.disabled = flag;
		};

		const finish = () => {
			if (busy) return;
			const ids = idsOf(items);
			if (sameOrder(ids, initial)) return close();
			setBusy(true);
			errorBox.hidden = true;
			const saved = (message) => {
				setBusy(false);
				if (message) showError(message);
				else close();
			};
			const failed = () => {
				setBusy(false);
				showError(t('reorder.save_err'));
			};
			Promise.resolve(opts.save(ids)).then(saved, failed);
		};

		const nudge = (arrow) => {
			const i = +arrow.closest('.chonnao-hang').dataset.i;
			const step = +arrow.dataset.move;
			items = moveItem(items, i, i + step);
			render();
			// Focus stays on the same arrow of the row that moved, so pressing again keeps moving it.
			const again = list.querySelector(
				`.chonnao-hang[data-i="${i + step}"] .chonnao-muiten[data-move="${step}"]`,
			);
			if (again && !again.disabled) again.focus();
		};

		overlay.addEventListener('click', (e) => {
			if (e.target === overlay || nearest(e.target, '[data-ro-x]')) return close();
			if (busy) return;
			const eye = nearest(e.target, '[data-toggle]');
			if (eye) {
				const { id } = items[+eye.closest('.chonnao-hang').dataset.i];
				items = opts.toggle.apply(items, idsOf(items).indexOf(id));
				render();
				const row = list.querySelector(`.chonnao-hang[data-i="${idsOf(items).indexOf(id)}"]`);
				row.scrollIntoView({ block: 'nearest' });
				row.querySelector('[data-toggle]').focus({ preventScroll: true });
				return;
			}
			if (nearest(e.target, '[data-ro-reset]')) {
				items = opts.reset.items();
				return render();
			}
			const arrow = nearest(e.target, '.chonnao-muiten');
			if (arrow) nudge(arrow);
			else if (nearest(e.target, '[data-ro-done]')) finish();
		});
		overlay.addEventListener('keydown', (e) => {
			if (e.key !== 'Escape') return;
			e.stopPropagation();
			close();
		});
		// The handle drags with mouse, pen or finger, like in the brain picker.
		const dropped = (from, to) => {
			items = moveItem(items, from, to);
		};
		list.addEventListener('pointerdown', (e) => dragRow(e, list, dropped, render));

		render();
		const firstArrow = list.querySelector('.chonnao-muiten:not([disabled])');
		if (firstArrow) firstArrow.focus();
	};

	const close = () => {
		const overlay = document.getElementById('reorderBox');
		if (overlay) overlay.remove();
	};

	api.open = open;
	api.close = close;

	loadOrders();
})(typeof window !== 'undefined' ? window : null);
