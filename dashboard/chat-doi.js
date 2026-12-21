/* chat-doi.js - draws the short "Đã tạo lịch · Hoàn tác" receipt under an answer.

   When a chat turn makes, changes or drops a schedule, loop, partner, workflow or skill, the server
   (server/change_receipt.py) adds a one-line message carrying a hidden block:
       <!-- NAOTA_DOI: {"brain": "<brain key>", "items": [{"kind", "id", "title", "act": "new|updated|removed"}]} -->
   This file cuts that block out of the text and renders the receipt. Freshly created items get an
   Undo button that calls the delete route each kind already has (a reminder is cancelled, the rest
   are deleted). The block is saved with the message, so a page reload renders the same receipt.

   `tach` and `lineHtml` touch no DOM, which lets node test them. */
(() => {
	'use strict';

	const BLOCK_RE = /<!--\s*NAOTA_DOI:\s*([\s\S]*?)\s*-->\s*/;
	const ROW_LIMIT = 6;
	// One entry per kind the receipt knows: [dictionary key of the kind name, icon, delete route].
	// `chat_project` is this very chat: filed alone into a project ("moved", Undo takes it back out)
	// or matching a project it could join ("suggest", a button files it). `id` = chat, `pid` = project.
	const KIND_INFO = {
		reminder: ['doi.k_reminder', 'alarm-clock', '/reminders/cancel'],
		loop: ['doi.k_loop', 'repeat', '/loops/delete'],
		agent: ['doi.k_agent', 'bot', '/agents/delete'],
		workflow: ['doi.k_workflow', 'workflow', '/workflows/delete'],
		skill: ['doi.k_skill', 'book-open', '/skills/delete'],
		chat_project: ['doi.k_project', 'folder', ''],
	};
	const KINDS = Object.keys(KIND_INFO);
	const ACTS = {
		new: 'doi.new',
		updated: 'doi.updated',
		removed: 'doi.removed',
		moved: 'doi.moved',
		suggest: 'doi.suggest',
	};
	// Undo for a new item reuses the route that already removes its kind, posted as a form.
	const UNDO = {};
	for (const kind of KINDS) if (KIND_INFO[kind][2]) UNDO[kind] = KIND_INFO[kind][2];

	const tw = (key, vars) => {
		if (typeof window !== 'undefined' && window.t) return window.t(key, vars);
		let template;
		try {
			template = require('./i18n/vi.json')[key] || key;
		} catch (e) {
			return key;
		}
		return String(template).replace(/\{(\w+)\}/g, (whole, name) =>
			vars && vars[name] != null ? String(vars[name]) : whole,
		);
	};

	const ENTITY = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ENTITY[c]);

	const isKnownAct = (act) => Object.prototype.hasOwnProperty.call(ACTS, act);
	const tidy = (raw) => ({
		kind: raw.kind,
		id: String(raw.id || ''),
		title: String(raw.title || raw.id || ''),
		act: isKnownAct(raw.act) ? raw.act : 'updated',
		pid: String(raw.pid || ''),
	});

	const parseBlock = (json) => {
		try {
			return JSON.parse(json);
		} catch (e) {
			return null;
		}
	};

	function tach(text) {
		const source = String(text == null ? '' : text);
		const hit = source.match(BLOCK_RE);
		if (!hit) return { clean: source, doi: null };
		const clean = (source.slice(0, hit.index) + source.slice(hit.index + hit[0].length)).replace(
			/^\s+|\s+$/g,
			'',
		);
		const block = parseBlock(hit[1]);
		const raws =
			block && typeof block === 'object' && Array.isArray(block.items) ? block.items : [];
		const items = raws
			.filter((raw) => raw && KINDS.indexOf(raw.kind) >= 0)
			.slice(0, ROW_LIMIT)
			.map(tidy);
		return items.length
			? { clean, doi: { brain: String(block.brain || ''), items } }
			: { clean, doi: null };
	}

	const button = (cls, attrs, label) =>
		`<button type="button" class="ghinho-hoan ${cls}"` +
		attrs.map(([name, value]) => ` data-${name}="${esc(value)}"`).join('') +
		`>${esc(label)}</button>`;

	function actionButton(item) {
		if (item.kind === 'chat_project' && item.id) {
			// moved: Undo pulls the chat out of the project again; suggest: one button files it
			const offer = item.act === 'suggest';
			return button(
				'doi-proj',
				[
					['id', item.id],
					['pid', offer ? item.pid : ''],
				],
				tw(offer ? 'doi.apply' : 'nho.undo'),
			);
		}
		if (item.act !== 'new' || !item.id) return '';
		return button(
			'doi-undo',
			[
				['kind', item.kind],
				['id', item.id],
			],
			tw('nho.undo'),
		);
	}

	function rowHtml(item) {
		const [nameKey, icon] = KIND_INFO[item.kind];
		const glyph = typeof ic === 'function' ? ic(icon || 'check') : '';
		const said = tw(ACTS[item.act], { kind: tw(nameKey) });
		return (
			`<div class="ghinho-hang"><span class="ghinho-hinh" aria-hidden="true">${glyph}</span>` +
			`<span class="ghinho-chu">${esc(said)}: <strong>${esc(item.title)}</strong></span>` +
			actionButton(item) +
			'</div>'
		);
	}

	const lineHtml = (doi) =>
		'<div class="ghinho-dong" role="status">' + (doi.items || []).map(rowHtml).join('') + '</div>';

	// POST the form; on success swap the row text for `doneKey` and remove the button,
	// on failure re-enable the button and let it say so.
	function post(btn, url, form, accepted, doneKey, after) {
		btn.disabled = true;
		const succeed = () => {
			const row = btn.parentNode;
			const text = row && row.querySelector('.ghinho-chu');
			if (text) text.textContent = tw(doneKey);
			if (row) row.removeChild(btn);
			if (after) after();
		};
		fetch(url, { method: 'POST', credentials: 'same-origin', body: form })
			.then((r) => {
				if (!accepted(r.status)) throw new Error(String(r.status));
				succeed();
			})
			.catch(() => {
				btn.disabled = false;
				btn.textContent = tw('nho.undo_err');
			});
	}

	const brainForm = (pairs, brain) => {
		const form = new FormData();
		for (const [name, value] of pairs) form.append(name, value);
		form.append('brain', brain || 'brain');
		return form;
	};

	function undo(btn, brain) {
		const kind = btn.getAttribute('data-kind');
		const route = UNDO[kind];
		if (!route) return;
		const field = kind === 'reminder' ? 'id' : 'slug';
		const form = brainForm([[field, btn.getAttribute('data-id')]], brain);
		post(btn, route, form, (status) => status === 200 || status === 404, 'doi.undone');
	}

	const announceSessions = () => {
		try {
			window.dispatchEvent(new CustomEvent('naota:sessions-changed'));
		} catch (e) {}
	};

	// File the chat into project `pid`, or out of any project with "", via the chat list's route.
	function setProject(btn, brain) {
		const id = btn.getAttribute('data-id');
		const pid = btn.getAttribute('data-pid') || '';
		const form = brainForm([['project_id', pid]], brain);
		const done = pid ? 'doi.applied' : 'doi.undone';
		post(
			btn,
			'/sessions/' + encodeURIComponent(id) + '/project',
			form,
			(status) => status === 200,
			done,
			announceSessions,
		);
	}

	const wire = (root, selector, handler, brain) => {
		for (const btn of root.querySelectorAll(selector)) {
			btn.addEventListener('click', () => handler(btn, brain));
		}
	};

	function ve(msgEl, doi) {
		if (!msgEl || !doi) return msgEl;
		msgEl.classList.add('tin-nho');
		const bubble = msgEl.querySelector('.bubble');
		if (bubble) bubble.innerHTML = lineHtml(doi);
		const acts = msgEl.querySelector('.tin-lam');
		if (acts && acts.parentNode) acts.parentNode.removeChild(acts);
		wire(msgEl, '.doi-undo', undo, doi.brain);
		wire(msgEl, '.doi-proj', setProject, doi.brain);
		return msgEl;
	}

	const API = { tach, ve, lineHtml, UNDO };
	if (typeof window !== 'undefined') window.NaotaDoi = API;
	if (typeof module !== 'undefined' && module.exports) module.exports = API;
})();
