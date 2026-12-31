/* models-cards.js: the compact cards of the Models page, so every provider fits on one screen.

   console.js draws each provider card whole (head, model and Effort chips, sign-in, version,
   accounts, buttons) and wires it. This file then folds the card: only its head stays on screen
   (logo, name, one status line, badges, plan ring, order arrows, menu) and the rest moves, handlers
   included, into a box that a tap on the head opens. A card that needs the owner (out of quota,
   locked, signed out, a token about to end, its CLI missing) says so under its head with one button.

   Lazy group "models" (nap-cham.js). Without this file the cards simply stay open, as console.js drew
   them. The open card, and the arrow to focus again after a move, live on the tab element
   (`el._ordUi`), because every change redraws the tab. */
(function () {
	'use strict';

	const RINGED = ['anthropic-cli', 'openai-oauth'];
	const TOKEN_SOON_DAYS = 14;
	const HEAD_ONLY = 'button, a, input, label, summary, select, textarea';

	/* The account of a plan card that runs now, by the server's own rule (plan_accounts.current): a
	   locked one first, then the first ready one, then the first signed in, even while resting. */
	const runningAccount = (list, now) => {
		const live = (acct) => acct.enabled && acct.signed_in;
		return (
			list.find((acct) => acct.locked) ||
			list.find((acct) => live(acct) && !(acct.resting_until > now)) ||
			list.find(live) ||
			null
		);
	};

	/* The one thing on a plan card's accounts that waits for the owner, worst first; null when none. */
	const accountTrouble = (list) => {
		const on = list.filter((acct) => acct.enabled);
		const pick = (kind, test) => {
			const acct = on.find(test);
			return acct ? { kind, acct } : null;
		};
		return (
			pick('locked', (acct) => acct.locked) ||
			pick('out', (acct) => !acct.signed_in) ||
			pick('token', (acct) => {
				if (!acct.token_expires_at) return false;
				return acct.token_expired || (acct.token_days_left || 0) <= TOKEN_SOON_DAYS;
			})
		);
	};

	/* What the ring shows: the fuller of the two meters. null when the plan reported no number. */
	const ringOf = (meters) => {
		const windows = meters ? [meters.five_hour, meters.seven_day].filter(Boolean) : [];
		if (!windows.length) return null;
		const pct = Math.max(...windows.map((entry) => entry.pct || 0));
		return { pct, tone: meters.meter_muc || meters.muc || 'ok' };
	};

	const api = { runningAccount, accountTrouble, ringOf };
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
	if (typeof document === 'undefined') return;

	const t = (key, vars) => (window.t ? window.t(key, vars) : key);
	const ic = (name) => (window.ic ? window.ic(name) : '');
	const onPhone = () => window.matchMedia('(max-width: 600px)').matches;
	const make = (tag, cls, html) => {
		const node = document.createElement(tag);
		node.className = cls;
		if (html) node.innerHTML = html;
		return node;
	};
	const button = (cls, text) => {
		const node = make('button', cls);
		node.type = 'button';
		if (text) node.textContent = text;
		return node;
	};

	const provIdOf = (card) => card.dataset.p || card.dataset.offp;
	const cardsOf = (el) => [...el.querySelectorAll('.nguon-the3[data-p], .nguon-the3[data-offp]')];
	const accountName = (acct, index) =>
		acct.label || t(acct.main ? 'models.pacct_main' : 'models.pacct_n', { n: index + 1 });

	// ---- opening and closing ----

	const setOpen = (card, open) => {
		card.classList.toggle('mdl-mo', open);
		card.querySelector('.mdl-than').hidden = !open;
		card.querySelector('.mdl-nut').setAttribute('aria-expanded', String(open));
	};

	/* One card open at a time: the others stay small, so the list never gets long again. */
	const openCard = (el, card) => {
		cardsOf(el).forEach((other) => setOpen(other, other === card));
		el._ordUi.card = card ? provIdOf(card) : '';
		if (!card) return;
		card.scrollIntoView({ block: 'nearest' });
	};

	const toggleCard = (el, card) => {
		const opening = card.querySelector('.mdl-than').hidden;
		openCard(el, opening ? card : null);
		// A computer types at once in a card still to connect; a phone keeps its keyboard down.
		const first = opening && card.dataset.offp && card.querySelector('.mdl-than .nhap-o');
		if (first && !onPhone()) first.focus({ preventScroll: true });
	};

	// ---- folding one card ----

	const fold = (el, card) => {
		const provId = provIdOf(card);
		const head = card.querySelector('.nguon-dau');
		const body = make('div', 'mdl-than');
		body.id = 'mdl-' + provId;
		// The quota line stays outside, and so does the text of the (i) in the head, which must follow it.
		const info = head.querySelector('.chuthich-i') && card.querySelector(':scope > .chuthich-than');
		[...card.children].forEach((part) => {
			const stays = part === head || part === info || part.classList.contains('xep-limit');
			if (!stays) body.appendChild(part);
		});
		card.appendChild(body);

		const side = make('div', 'mdl-phai');
		[
			body.querySelector('.xep-badges-m'),
			...head.querySelectorAll('.xep-swap'),
			head.querySelector('.xep-cmenu'),
		].forEach((part) => part && side.appendChild(part));
		if (side.childElementCount) head.appendChild(side);

		const toggle = button('xep-ib mdl-nut');
		toggle.innerHTML = ic('chevron-down');
		const label = card.querySelector('.nguon-ten').firstChild.textContent.trim();
		toggle.setAttribute('aria-label', t('page.settings.label') + ' · ' + label);
		toggle.setAttribute('aria-controls', body.id);
		head.appendChild(toggle);
		head.addEventListener('click', (ev) => {
			if (toggle.contains(ev.target) || !ev.target.closest(HEAD_ONLY)) toggleCard(el, card);
		});
		// "Check again" in the card's menu presses the button inside: its answer shows there, so open up.
		body.addEventListener('click', (ev) => {
			if (body.hidden && ev.target.closest('[data-agycheck], [data-grokcheck]')) openCard(el, card);
		});
		setOpen(card, el._ordUi.card === provId);
	};

	// ---- cards that need the owner ----

	const pressWhenThere = (el, card, selector) => {
		// The Claude box draws after /claude/status answers.
		let tries = 20;
		const look = () => {
			const found = card.querySelector(selector);
			if (found) found.click();
			else if (card.isConnected && tries--) setTimeout(look, 250);
		};
		openCard(el, card);
		look();
	};

	/* { text, label, run } for the line under a card's head, or null. */
	const troubleOf = (el, card) => {
		const { c, planSheet } = el._ordKit;
		const provId = provIdOf(card);
		const prov = c.connList.concat(c.offList).find((entry) => entry.id === provId) || {};
		const details = { label: t('gh.view'), run: () => openCard(el, card) };
		const warning = card.querySelector('.mdl-than > .nguon-ghi.warn > div');
		const byPlan = c.multiPlan.includes(provId) && prov.auth_mode !== 'api_key';
		const list = (card.dataset.p && byPlan && c.accts[provId]) || [];
		const found = accountTrouble(list);
		// A CLI still to install matters outside only when the card would otherwise look connected.
		if (warning && prov.configured && provId !== 'anthropic-cli')
			return { text: warning.textContent.trim(), ...details };
		if (!found) return null;

		const { kind, acct } = found;
		const name = accountName(acct, list.indexOf(acct));
		const say = (words) => (list.length > 1 ? name + ' · ' : '') + words;
		const signIn = (btn) => planSheet(btn, provId, acct.id, acct.label || '');
		if (kind === 'locked') {
			const row = [...card.querySelectorAll('.xep-acct')].find((li) => li.dataset.id === acct.id);
			const menu = row && row.querySelector('[data-acct-menu]');
			return {
				text: say(t('models.pacct_lock')),
				label: details.label,
				run: () => (menu ? menu.click() : details.run()),
			};
		}
		if (kind === 'out')
			return {
				text: say(t('models.pacct_out')),
				label: t('models.pacct_relogin'),
				run: acct.main ? details.run : signIn,
			};
		const day = new Date(acct.token_expires_at * 1000).toLocaleDateString(
			(window.NaotaI18n && window.NaotaI18n.locale()) || 'vi-VN',
			{ dateStyle: 'medium' },
		);
		const left = { ngay: day, n: Math.max(0, acct.token_days_left || 0) };
		const words = acct.token_expired
			? t('models.tok_expired')
			: 'Token ' + t('models.tok_until', left);
		if (!acct.main) return { text: say(words), label: t('models.pacct_relogin'), run: signIn };
		// Where the token cannot be made from here (Windows) it is pasted.
		const makes = prov.auth_token_auto !== false;
		return {
			text: say(words),
			label: t(makes ? 'models.tok_new' : 'models.tok_paste'),
			run: () => pressWhenThere(el, card, makes ? '[data-tok-get]' : '[data-tok-paste]'),
		};
	};

	const flag = (el, card) => {
		if (card.querySelector(':scope > .xep-limit')) return; // out of quota, with "Use again now"
		const trouble = troubleOf(el, card);
		if (trouble) {
			const line = make('div', 'xep-limit', ic('triangle-alert') + '<span></span>');
			line.querySelector('span').textContent = trouble.text;
			const act = button('gcard-btn ghost', trouble.label);
			act.onclick = () => trouble.run(act);
			line.appendChild(act);
			card.insertBefore(line, card.querySelector('.mdl-than'));
			return;
		}
		if (!card.dataset.offp) return;
		// Not signed in: the one button is Connect, which opens the card (or switches it back on).
		const back = card.querySelector('[data-agyon]');
		const go = button('gcard-btn mdl-noi', t(back ? 'models.reconnect' : 'models.connect'));
		go.onclick = () => {
			if (!back) return toggleCard(el, card);
			openCard(el, card);
			back.click();
		};
		card.querySelector('.nguon-dau').insertBefore(go, card.querySelector('.mdl-nut'));
	};

	// ---- plan rings ----

	const ringNode = (ring) => {
		const node = button('mdl-vong');
		node.dataset.muc = ring.tone;
		const fill = Math.max(3, Math.min(100, ring.pct));
		node.innerHTML =
			'<svg viewBox="0 0 36 36" aria-hidden="true"><circle class="lim-bg" cx="18" cy="18" r="15.9"/>' +
			`<circle class="lim-fg" cx="18" cy="18" r="15.9" pathLength="100" stroke-dasharray="${fill} 100"/></svg>` +
			`<span>${ring.pct}%</span>`;
		return node;
	};

	const openMeters = (el, btn, card, name) => {
		const { c, shell, opened, closePop, logoOf } = el._ordKit;
		const provId = provIdOf(card);
		closePop();
		const label = (c.connList.find((entry) => entry.id === provId) || {}).label || provId;
		const sheet = shell(null, 'ord-msheet', label, name, logoOf(provId));
		sheet.pop.setAttribute('role', 'dialog');
		sheet.pop.setAttribute('aria-label', t('lim.title'));
		const pane = make('div', 'mdl-hanmuc');
		sheet.body.appendChild(pane);
		opened(btn, sheet);
		window.NaotaPlanLimit.paintFor(pane, provId, c.prof(provId).model);
	};

	const drawRings = (el) => {
		const { c } = el._ordKit;
		el.querySelectorAll('.mdl-vong').forEach((old) => old.remove());
		RINGED.forEach((provId) => {
			const card = el.querySelector(`.ord-card[data-p="${provId}"]`);
			const view = window.NaotaPlanLimit.viewOf(provId, c.prof(provId).model);
			const ring = card && view.brain && ringOf(view.d);
			if (!ring) return;
			const list = c.accts[provId] || [];
			const acct = runningAccount(list, Date.now() / 1000);
			const name = acct ? accountName(acct, list.indexOf(acct)) : '';
			const place = (parent, before) => {
				const node = ringNode(ring);
				node.setAttribute('aria-label', `${t('lim.title')} ${name} ${ring.pct}%`);
				node.setAttribute('aria-haspopup', 'dialog');
				node.onclick = () => openMeters(el, node, card, name);
				parent.insertBefore(node, before);
			};
			const side = card.querySelector('.mdl-phai');
			place(side, side.querySelector('.xep-swap, .xep-cmenu'));
			// The plan reports one pair of meters, of the account that ran last. Claude's are kept per
			// account; ChatGPT's name no account, so its row gets a ring only when no other can own them.
			const owned = provId === 'anthropic-cli' || list.filter((row) => row.signed_in).length === 1;
			const row = [...card.querySelectorAll('.xep-acct')].find((li) => acct && li.dataset.id === acct.id);
			if (row && owned) {
				const tools = row.querySelector('.xep-actl');
				place(tools, tools.firstChild);
			}
		});
	};

	// ---- after a move with the arrows ----

	const keepFocus = (el) => {
		cardsOf(el).forEach((card) =>
			card.querySelectorAll('.xep-swap').forEach((arrow, down) =>
				arrow.addEventListener('click', () => (el._ordUi.arrow = [provIdOf(card), down])),
			),
		);
		const [provId, down] = el._ordUi.arrow || [];
		el._ordUi.arrow = null;
		const card = provId && el.querySelector(`.ord-card[data-p="${provId}"]`);
		if (!card) return;
		const arrows = card.querySelectorAll('.xep-swap');
		const next = arrows[down] && !arrows[down].disabled ? arrows[down] : arrows[1 - down];
		if (next) next.focus({ preventScroll: true });
		card.scrollIntoView({ block: 'nearest' });
	};

	const dress = (el) => {
		if (!el._ordKit || el.querySelector('.mdl-than')) return;
		el.classList.add('mdl-gon');
		cardsOf(el).forEach((card) => {
			fold(el, card);
			flag(el, card);
		});
		keepFocus(el);
		// An error about the model list lands in the ChatGPT card on its own: open the card with it.
		const said = el.querySelector('.ord-card #oauthMsg');
		if (said)
			new MutationObserver(() => {
				const card = said.closest('.nguon-the3');
				if (said.textContent.trim() && card.querySelector('.mdl-than').hidden) openCard(el, card);
			}).observe(said, { childList: true });
		if (!window.NaotaPlanLimit || !window.NaotaPlanLimit.viewOf) return;
		drawRings(el);
		const drawn = el.firstElementChild;
		window.NaotaPlanLimit.refresh().then(() => {
			if (el.isConnected && el.firstElementChild === drawn) drawRings(el);
		});
	};

	api.dress = dress;
	window.NaotaModelCards = api;
})();
