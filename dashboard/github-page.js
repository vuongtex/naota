/* Puts the GitHub scripts (github-kit, -account, -repos, -work) onto the pages of the dashboard.
 *
 * It hands them what only the page has (icons, dialogs, the open chat, the plus menu) and gives the
 * other scripts two small doors: NaotaGithubRepos for the main chat, the Connections page and the
 * brain backup, NaotaTeamGithub for team chats, projects and assistants. */
(function () {
	'use strict';
	const { NaotaGH } = window;
	const { t, esc, svg, api } = NaotaGH.kit;

	const ask = (read, otherwise) => {
		try {
			return read() || otherwise;
		} catch (_e) {
			return otherwise;
		}
	};
	const chatBrain = () => ask(() => window.NaotaSessions.brain(), 'brain');
	const SAME = { 'square-terminal': 'terminal', 'message-square-more': 'message-circle' }; // the page's own drawings
	const icon = (name) => (window.ic ? window.ic(SAME[name] || name) : '');
	const info = (text) =>
		text && window.NaotaInfo ? window.NaotaInfo.btn(t('info.more')) + window.NaotaInfo.body(esc(text)) : '';

	// A dialog over any page, in the frame every other dialog of the dashboard uses.
	let layer = null;
	function closeModal() {
		if (!layer) return;
		const { el, onClose, keys } = layer;
		layer = null;
		document.removeEventListener('keydown', keys);
		el.remove();
		if (onClose) onClose();
	}
	function openModal({ title, info: more, body, width, onClose }) {
		closeModal();
		const el = document.createElement('div');
		el.className = 'mdon-phu2 open';
		el.innerHTML =
			`<div class="mdon-hop" role="dialog" aria-modal="true" aria-label="${esc(title)}" style="max-width:min(${width || 520}px, 94vw)">` +
			`<div class="mdon-dau"><div class="mdon-tde">${esc(title)}${info(more)}</div>` +
			`<button type="button" class="mdon-x" aria-label="${esc(t('common.close'))}">${icon('x')}</button></div>${body}</div>`;
		const keys = (event) => {
			// an (i) popup above the dialog takes the first Escape
			if (event.key === 'Escape' && !document.querySelector('.chuthich-noi')) closeModal();
		};
		el.querySelector('.mdon-x').onclick = closeModal;
		document.addEventListener('keydown', keys);
		document.body.append(el);
		layer = { el, onClose, keys };
		return el;
	}

	function goConnect() {
		closeModal();
		try {
			window.Alpine.store('nav').go('mcp');
		} catch (_e) {
			location.hash = '#p=mcp';
		}
	}

	NaotaGH.setup({
		icon,
		info,
		openModal,
		closeModal,
		goConnect,
		pageBrain: () => ask(() => window.currentBrainPath(), chatBrain()),
		chat: () => ({ sid: ask(() => window.NaotaSessions.current(), ''), brain: chatBrain() }),
		openMenu: () => window.NaotaComposerMenu && window.NaotaComposerMenu.openItem('github'),
		confirm: (text) => window.confirm(text),
		say: (text) => window.NaotaAttach && window.NaotaAttach.note(text),
		phone: () => window.matchMedia('(max-width: 860px)').matches,
	});

	// ---- the list for a chat of a team, or for a project or an assistant that only keeps names
	const picking = new WeakMap();
	function panel(box, opts) {
		const before = picking.get(box);
		if (before) before.destroy();
		const tell = async (sid) => {
			const view = await load(sid, opts.brain());
			if (view && opts.changed) opts.changed(view);
		};
		const names = () => (opts.current() || []).slice();
		const change = async (path, form) => {
			const sid = opts.sid();
			if (!sid) return { ok: false, error: t('gh.err_net') };
			const got = await api('POST', `/github/session/${encodeURIComponent(sid)}${path}`, { brain: opts.brain(), ...form });
			if (got.ok) await tell(sid);
			return got;
		};
		const where = opts.save
			? {
					names: names(),
					async saveAll(next) {
						const got = (await opts.save(next)) || { ok: false };
						if (got.ok === false) return { ok: false, error: got.error || t('gh.err_net') };
						if (opts.changed) opts.changed({ repos: got.repos || [], icon: null });
						return { ok: true, names: names() };
					},
				}
			: {
					selected: names,
					add: (name) => change('/repos', { add: name }),
					remove: (name, force) => change('/detach', { full_name: name, force: force ? 1 : undefined }),
					ask: opts.ask ? { full_name: opts.ask.name, risk: opts.ask.risk, count: opts.ask.count } : null,
				};
		const mine = NaotaGH.repos.picker(box, {
			...where,
			brain: opts.brain(),
			close: opts.close,
			goConnect: opts.connections || goConnect,
		});
		picking.set(box, mine);
		return mine;
	}
	async function load(sid, brain) {
		const got = await api('GET', `/github/session/${encodeURIComponent(sid)}`, { brain });
		return got.ok ? got : null;
	}

	const logo = svg('logo', 'hopc-hinh');
	window.NaotaGithubRepos = {
		logo,
		mount: (el) =>
			el &&
			NaotaGH.account.mountCard({
				el,
				heading: document.getElementById('connCount'),
				empty: document.querySelector('#connList > .mdon-trong'),
			}),
		connect: () => NaotaGH.account.openConnect(),
		claimPending: (sid) => NaotaGH.repos.claim(sid, chatBrain()),
		decorate: NaotaGH.work.decorate,
		openDetail: NaotaGH.work.openPanel,
		whyText: (answer) => NaotaGH.account.readStatus(answer).reason || t('gh.err_net'),
	};
	window.NaotaTeamGithub = {
		load,
		panel,
		detach: (sid, brain, name, force) => NaotaGH.repos.detach(sid, brain, name, force),
		openStatus: NaotaGH.work.openPanel,
		chipText: (names, max) => NaotaGH.repos.chipText((names || []).map((name) => ({ full_name: name })), max),
	};

	function start() {
		if (window.NaotaComposerMenu) {
			let open = null;
			window.NaotaComposerMenu.register({
				id: 'github',
				order: NaotaGH.repos.menuOrder,
				icon: logo,
				label: 'gh.menu',
				hint: NaotaGH.repos.hint,
				panel(box, menu) {
					if (open) open.destroy();
					open = NaotaGH.repos.panel(box, menu);
				},
			});
		}
		NaotaGH.repos.mountChip();
	}
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
	else start();
})();
