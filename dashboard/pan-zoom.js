/* pan-zoom.js - zooming and panning an image or diagram inside a frame.

   index.html turns off pinch zoom for the page (user-scalable=no), which would leave a wide
   diagram tiny on a phone for good. A viewer whose content is bigger than its frame attaches this:

     var view = window.NaotaPanZoom.attach(frame, item, { w: 1200, h: 400 });
     view.fit(); view.zoomBy(1.25); view.destroy();

   `frame` is the box on screen, `item` the element that is moved and scaled in it (an <svg> or
   <img>), and `w`/`h` the natural size of the item. Mouse: the wheel zooms around the cursor and a
   drag pans. Touch: two fingers pinch, one finger pans. A double click or double tap zooms 2x on
   that spot, or goes back to fit if already zoomed. A little - / % / + / Fit bar sits in the corner.
   The maths lives in pure functions (fitState, zoomAt, pinchStep, clampState) so node can test it. */
(() => {
	'use strict';

	const MIN_OF_FIT = 0.5; // zooming out ends at half the fitted size
	const MAX_SCALE = 8; // zooming in ends at 8x the natural size
	const DOUBLE_TAP_MS = 320;

	const label = (key) => (window.t ? window.t(key) : key);
	const icon = (name) => (window.ic ? window.ic(name) : '');

	// The item centred in the viewport, made smaller to fit but never larger than its natural size.
	const fitState = (size) => {
		const w = size.w > 0 ? size.w : 1;
		const h = size.h > 0 ? size.h : 1;
		let scale = Math.min(size.vw / w, size.vh / h, 1);
		if (!(scale > 0)) scale = 1;
		return { scale, x: (size.vw - w * scale) / 2, y: (size.vh - h * scale) / 2 };
	};

	// Some of the item must stay on screen: it may slide off until only a quarter of the frame
	// (or of the item, if that is smaller) is left.
	const clampState = (state, size) => {
		const spanX = size.w * state.scale;
		const spanY = size.h * state.scale;
		const keepX = Math.min(spanX, size.vw) / 4;
		const keepY = Math.min(spanY, size.vh) / 4;
		const within = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
		return {
			scale: state.scale,
			x: within(state.x, keepX - spanX, size.vw - keepX),
			y: within(state.y, keepY - spanY, size.vh - keepY),
		};
	};

	// Scale by `factor` keeping the viewport point (px, py) where it is.
	const zoomAt = (state, factor, px, py, size) => {
		const fitted = fitState(size).scale;
		const lo = fitted * MIN_OF_FIT;
		const hi = Math.max(MAX_SCALE, fitted);
		const scale = Math.max(lo, Math.min(hi, state.scale * factor));
		const k = scale / state.scale;
		return clampState({ scale, x: px - (px - state.x) * k, y: py - (py - state.y) * k }, size);
	};

	// Two fingers moved from `from` to `to` (each the {x, y} midpoint plus their `distance`):
	// scale by how the gap changed and travel with the midpoint.
	const pinchStep = (state, from, to, size) => {
		if (!(from.distance > 0)) return state;
		const z = zoomAt(state, to.distance / from.distance, from.x, from.y, size);
		const moved = { scale: z.scale, x: z.x + (to.x - from.x), y: z.y + (to.y - from.y) };
		return clampState(moved, size);
	};

	// An <svg>'s natural size: its viewBox, else its width/height attributes, else how big it is drawn.
	const svgSize = (svg) => {
		const vb = svg.viewBox && svg.viewBox.baseVal;
		if (vb && vb.width > 0 && vb.height > 0) return { w: vb.width, h: vb.height };
		const w = parseFloat(svg.getAttribute('width'));
		const h = parseFloat(svg.getAttribute('height'));
		if (w > 0 && h > 0) return { w, h };
		const rect = svg.getBoundingClientRect();
		return { w: rect.width || 800, h: rect.height || 600 };
	};

	const barButton = (action, key, iconName) => {
		const said = label(key);
		const attrs = 'data-pz="' + action + '" aria-label="' + said + '" title="' + said + '"';
		return `<button type="button" ${attrs}>${icon(iconName)}</button>`;
	};

	const insideBar = (target) => target.closest && target.closest('.nt-pz-bar');

	const attach = (box, content, nat) => {
		let state = { scale: 1, x: 0, y: 0 };
		const touches = {}; // pointers that are down, by id, in frame coordinates
		let lastPinch = null;
		let panFrom = null;
		let lastTap = 0;
		let moved = false;

		box.classList.add('nt-pz');
		content.classList.add('nt-pz-item');
		const css = content.style;
		Object.assign(css, {
			width: nat.w + 'px',
			height: nat.h + 'px',
			maxWidth: 'none',
			maxHeight: 'none',
		});
		const bar = document.createElement('div');
		bar.className = 'nt-pz-bar';
		bar.innerHTML =
			barButton('out', 'pz.out', 'minus') +
			'<span class="nt-pz-pct" aria-live="polite"></span>' +
			barButton('in', 'pz.in', 'plus') +
			barButton('fit', 'pz.fit', 'maximize');
		box.appendChild(bar);
		const pct = bar.querySelector('.nt-pz-pct');

		const size = () => ({
			w: nat.w,
			h: nat.h,
			vw: box.clientWidth || 1,
			vh: box.clientHeight || 1,
		});

		const show = (next) => {
			state = next;
			css.transform = `translate(${state.x}px,${state.y}px) scale(${state.scale})`;
			pct.textContent = Math.round(state.scale * 100) + '%';
		};

		const fit = () => show(fitState(size()));

		const zoomBy = (factor, px, py) => {
			const s = size();
			show(zoomAt(state, factor, px == null ? s.vw / 2 : px, py == null ? s.vh / 2 : py, s));
		};

		const local = (evt) => {
			const r = box.getBoundingClientRect();
			return { x: evt.clientX - r.left, y: evt.clientY - r.top };
		};

		const midpoint = () => {
			const [a, b] = Object.keys(touches).map((id) => touches[id]);
			return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) };
		};

		// Already zoomed in beyond fit: fit again. Else zoom 2x around the point.
		const toggleZoom = (px, py) => {
			if (state.scale > fitState(size()).scale * 1.05) fit();
			else zoomBy(2, px, py);
		};

		function onWheel(evt) {
			evt.preventDefault();
			const p = local(evt);
			// Trackpad pinches arrive as ctrl+wheel with small deltas; one mouse notch is about 100.
			zoomBy(Math.exp(-evt.deltaY * (evt.ctrlKey ? 0.01 : 0.002)), p.x, p.y);
		}

		function onDown(evt) {
			if (insideBar(evt.target)) return;
			if (evt.pointerType === 'mouse' && evt.button !== 0) return;
			try {
				box.setPointerCapture(evt.pointerId);
			} catch (err) {
				/* pointer capture is a nice-to-have */
			}
			touches[evt.pointerId] = local(evt);
			moved = false;
			const n = Object.keys(touches).length;
			if (n === 2) {
				lastPinch = midpoint();
				panFrom = null;
			} else if (n === 1) panFrom = touches[evt.pointerId];
			box.classList.add('nt-pz-grab');
		}

		function onMove(evt) {
			if (!touches[evt.pointerId]) return;
			const p = local(evt);
			touches[evt.pointerId] = p;
			const n = Object.keys(touches).length;
			if (n >= 2 && lastPinch) {
				const now = midpoint();
				const next = pinchStep(state, lastPinch, now, size());
				lastPinch = now;
				moved = true;
				return show(next);
			}
			if (n !== 1 || !panFrom) return;
			const dx = p.x - panFrom.x;
			const dy = p.y - panFrom.y;
			if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
			panFrom = p;
			show(clampState({ scale: state.scale, x: state.x + dx, y: state.y + dy }, size()));
		}

		function onUp(evt) {
			const gone = touches[evt.pointerId];
			if (!gone) return;
			delete touches[evt.pointerId];
			const rest = Object.keys(touches);
			if (rest.length < 2) lastPinch = null;
			panFrom = rest.length === 1 ? touches[rest[0]] : null;
			if (!rest.length) box.classList.remove('nt-pz-grab');
			// Touch screens send no dblclick: two fast taps that did not move count instead.
			if (evt.pointerType === 'mouse' || moved || rest.length) return;
			const t = Date.now();
			const isDouble = t - lastTap < DOUBLE_TAP_MS;
			lastTap = isDouble ? 0 : t;
			if (isDouble) toggleZoom(gone.x, gone.y);
		}

		function onDbl(evt) {
			if (insideBar(evt.target)) return;
			const p = local(evt);
			toggleZoom(p.x, p.y);
		}

		function onBarClick(evt) {
			const hit = evt.target.closest && evt.target.closest('[data-pz]');
			if (!hit) return;
			evt.stopPropagation();
			const action = hit.dataset.pz;
			const factor = action === 'in' ? 1.25 : action === 'out' ? 0.8 : 0;
			if (factor) zoomBy(factor);
			else fit();
		}

		const handlers = [
			['pointerdown', onDown],
			['pointermove', onMove],
			['pointerup', onUp],
			['pointercancel', onUp],
			['dblclick', onDbl],
		];
		box.addEventListener('wheel', onWheel, { passive: false });
		for (const [type, fn] of handlers) box.addEventListener(type, fn);
		bar.addEventListener('click', onBarClick);

		// When the frame changes size (phone turned, window resized) fit again, unless the user zoomed.
		let watcher = null;
		if (window.ResizeObserver) {
			let first = true;
			watcher = new ResizeObserver(() => {
				const fitted = fitState(size());
				if (first || Math.abs(state.scale - fitted.scale) < 1e-6) show(fitted);
				first = false;
			});
			watcher.observe(box);
		}
		fit();

		const destroy = () => {
			if (watcher) watcher.disconnect();
			box.removeEventListener('wheel', onWheel);
			for (const [type, fn] of handlers) box.removeEventListener(type, fn);
			if (bar.parentNode) bar.parentNode.removeChild(bar);
			box.classList.remove('nt-pz', 'nt-pz-grab');
		};

		return { fit, zoomBy, destroy, state: () => state };
	};

	const api = { attach, svgSize, fitState, zoomAt, pinchStep, clampState };
	if (typeof window !== 'undefined') window.NaotaPanZoom = api;
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
