/* The small "i" button that reveals an explanation.

   The Settings tab of an assistant holds a lot of text, so explanations stay tucked behind a little
   (i) button and open only on demand. Every section keeps on screen what has to be read or clicked
   (status, numbers, choices); the explanation waits in a hidden `.chuthich-than` block just under the
   title, and the `.chuthich-i` button next to the title shows or hides it.

   Inside a module that renders HTML:
     the title:  '<div class="...">Section name' + NaotaInfo.btn(label) + '</div>'
     then (a later sibling, maybe a few elements on): NaotaInfo.body(escapedHtml)
   A button picks the FIRST `.chuthich-than` that follows its own element (or follows the closest parent
   that has one). That block is never shown in place: a click opens a popup beside the button (a
   bottom sheet on a phone) carrying exactly the block's content, see the end of this file. A module
   that runs without this file (Node tests) renders the explanation open itself, so no text goes missing.

   The rule applies to the whole dashboard (explanations live behind the (i) button, not spread open
   on the page); docs/quy-uoc-dev.md states it and tests/python/test_info_tip_rule.py checks it.
     NaotaInfo.pair(html, label)  a button plus its hidden block, for places with no title next to it.
   In static HTML: <button type="button" class="chuthich-i" aria-expanded="false" data-i18n-aria="info.more" data-i18n-title="info.more"><i data-ic="info"></i></button>
   then (a sibling, or a sibling of a parent up to three levels higher) <div class="chuthich-than" hidden>...</div>. */
(() => {
	const SEARCH_DEPTH = 3;
	const GAP = 8;
	const HTML_ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

	const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => HTML_ESC[c]);
	const glyph = (name, plain) => (typeof window.ic === 'function' ? window.ic(name) : plain);

	const button = (label, extraClass, inner) => {
		const name = esc(label);
		return (
			`<button type="button" class="chuthich-i${extraClass}" aria-expanded="false" ` +
			`aria-label="${name}" title="${name}">${glyph('info', 'i')}${inner}</button>`
		);
	};
	const btn = (label) => button(label, '', '');
	const body = (html) => '<div class="chuthich-than" hidden>' + html + '</div>';
	// A lone round icon reads as decoration, so the pair's button spells out its label as well
	// ("Xem giải thích").
	const pair = (html, label) =>
		`<span class="chuthich-pair">${button(label, ' with-text', `<span>${esc(label)}</span>`)}</span>` +
		body(html);

	const isBlock = (node) => !!(node.classList && node.classList.contains('chuthich-than'));

	const firstBlockAfter = (node) => {
		let sib = node.nextElementSibling;
		while (sib && !isBlock(sib)) sib = sib.nextElementSibling;
		return sib || null;
	};

	// The button can live inside a child of the title (the name span of a title row), so walk up to
	// three parents and, at each, take the first explanation block that comes after.
	const blockFor = (trigger) => {
		let node = trigger;
		for (let depth = 0; node && depth <= SEARCH_DEPTH; depth++) {
			const hit = firstBlockAfter(node);
			if (hit) return hit;
			node = node.parentElement;
		}
		return null;
	};

	// Clicking an (i) opens a popup, never a tooltip below it.
	// The text appears in ONE popup next to the button (a bottom sheet on a phone) instead of opening
	// inside the page and shoving the rest down. The `.chuthich-than` stays hidden and only supplies the
	// popup, so modules still write btn() + body() as they always did. The popup goes away with its x,
	// with Escape (focus goes back to the button), with a click elsewhere, or when a redraw removes
	// the button from the page.
	const shown = { pop: null, shade: null, trigger: null };

	const onPhone = () => {
		try {
			return window.matchMedia('(max-width: 600px)').matches;
		} catch (e) {
			return false;
		}
	};

	const place = () => {
		const { pop, trigger } = shown;
		if (!pop || !trigger) return;
		if (!document.body.contains(trigger)) return close(false);
		if (onPhone()) {
			pop.classList.add('sheet');
			pop.style.left = pop.style.top = '';
			return;
		}
		pop.classList.remove('sheet');
		const r = trigger.getBoundingClientRect();
		const w = pop.offsetWidth;
		const h = pop.offsetHeight;
		const x = Math.min(Math.max(GAP, r.left + r.width / 2 - w / 2), window.innerWidth - w - GAP);
		const under = r.bottom + GAP;
		const y = under + h <= window.innerHeight - GAP ? under : Math.max(GAP, r.top - GAP - h);
		pop.style.left = Math.round(x) + 'px';
		pop.style.top = Math.round(y) + 'px';
	};

	const close = (refocus) => {
		if (!shown.pop) return;
		const trigger = shown.trigger;
		shown.pop.remove();
		if (shown.shade) shown.shade.remove();
		shown.pop = shown.shade = shown.trigger = null;
		if (!trigger) return;
		trigger.setAttribute('aria-expanded', 'false');
		trigger.classList.remove('on');
		if (refocus && document.body.contains(trigger)) trigger.focus();
	};

	const closeBack = () => close(true);

	const open = (trigger, block) => {
		close(false);
		shown.trigger = trigger;
		const shade = document.createElement('div');
		shade.className = 'chuthich-noi-nen';
		shade.addEventListener('click', closeBack);
		const pop = document.createElement('div');
		pop.className = 'chuthich-noi';
		pop.setAttribute('role', 'dialog');
		pop.setAttribute('aria-label', trigger.getAttribute('aria-label') || '');
		pop.tabIndex = -1;
		const xLabel = esc(window.t ? window.t('common.close') : 'Close');
		pop.innerHTML =
			`<button type="button" class="chuthich-noi-x" aria-label="${xLabel}">${glyph('x', 'x')}</button>` +
			`<div class="chuthich-noi-c">${block.innerHTML}</div>`;
		pop.querySelector('.chuthich-noi-x').addEventListener('click', closeBack);
		shown.shade = shade;
		shown.pop = pop;
		document.body.appendChild(shade);
		document.body.appendChild(pop);
		trigger.setAttribute('aria-expanded', 'true');
		trigger.classList.add('on');
		place();
		try {
			pop.focus({ preventScroll: true });
		} catch (e) {
			pop.focus();
		}
	};

	const nearest = (target, selector) => target && target.closest && target.closest(selector);

	const onDocClick = (ev) => {
		const trigger = nearest(ev.target, 'button.chuthich-i');
		if (!trigger) {
			// clicking outside the popup closes it (a phone has the backdrop, a computer does not)
			if (shown.pop && !nearest(ev.target, '.chuthich-noi')) close(false);
			return;
		}
		const block = blockFor(trigger);
		if (!block) return;
		ev.preventDefault();
		ev.stopPropagation();
		if (shown.pop && shown.trigger === trigger) close(false);
		else open(trigger, block);
	};

	const onEscape = (ev) => {
		if (ev.key !== 'Escape' || !shown.pop) return;
		ev.stopPropagation();
		close(true);
	};

	if (typeof document !== 'undefined') {
		document.addEventListener('click', onDocClick);
		document.addEventListener('keydown', onEscape, true);
		window.addEventListener('resize', place);
		// a scroll anywhere (the page or one of its panels) shifts the button: follow it, or close
		// when it has gone
		document.addEventListener('scroll', place, true);
	}
	window.NaotaInfo = { btn: btn, body: body, pair: pair, close: close };
})();
