// team-github.js: GitHub repos linked to a team chat.
//
// A team chat is an ordinary conversation underneath (team.session_id), so it talks to the same
// server routes as the main composer (github-connect.js):
//   GET  /github/session/{sid}?brain=       the chat's repos, with branch and status icon
//   POST /github/session/{sid}/repos        add=<name>: link one more (cloned when absent, own worktree)
//   POST /github/session/{sid}/detach       full_name: unlink one; refused when work would be lost, unless force
// The Work/Help steps of a job change the team's worktree; when the JOB ends Naota checks, commits,
// pushes and opens the PR (server: main._team_job_done). Here lives the picker that teams.js opens
// from its "+" menu and its chip. Pure helpers are exported for node tests. No em dash in this file.
(() => {
	'use strict';

	// Pure helpers, usable without a browser.

	// Repo name without the owner, cut to `max` characters with a trailing "…" when longer.
	const clip = (text, max) => (text.length > max ? text.slice(0, max - 1) + '…' : text);
	const shortName = (full, max) =>
		clip(
			String(full || '')
				.split('/')
				.pop(),
			max,
		);

	// Chip label: short name of the first repo, then "+N" counting the others.
	const chipText = (names, max) => {
		const [first, ...others] = (names || []).filter(Boolean);
		if (!first) return '';
		const suffix = others.length > 0 ? ` +${others.length}` : '';
		return shortName(first, max) + suffix;
	};

	// Signed in through the Naota GitHub app, a repo only appears once the app may see it, so the
	// "+" row links to the app's page on GitHub to tick more (same row as in github-connect.js). A
	// pasted token sees every repo already: no link then, and the row goes to Connections.
	const addReposUrl = (st) =>
		st && st.source === 'app' && st.install_url ? String(st.install_url) : '';

	const pure = { shortName, chipText, addReposUrl };
	if (typeof module !== 'undefined' && module.exports) module.exports = pure;
	if (typeof document === 'undefined') return;

	const HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	const asString = (value) => (value == null ? '' : String(value));
	const escapeHtml = (value) => asString(value).replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);
	const tw = (key, vars) => (window.t ? window.t(key, vars) : key);

	// Call one of the GitHub routes. With `fields` it is a POST of those fields as a form. Always
	// resolves: a reply that is not JSON gives {ok: false}, a network failure adds the reason.
	function request(url, fields) {
		const init = { credentials: 'same-origin' };
		if (fields) {
			const form = new FormData();
			for (const name of Object.keys(fields)) {
				const value = fields[name];
				form.append(name, value == null ? '' : value);
			}
			init.method = 'POST';
			init.body = form;
		}
		const notJson = () => ({ ok: false });
		const offline = () => ({ ok: false, error: tw('gh.err_net') });
		return fetch(url, init)
			.then((response) => response.json().catch(notJson))
			.catch(offline);
	}

	const chatRoute = (sid, tail) => `/github/session/${encodeURIComponent(asString(sid))}${tail}`;

	// The chat's repos as {repos: [...], icon}; null when the server could not be reached.
	const readChatRepos = async (sid, brain) => {
		if (!sid) return { repos: [] };
		const reply = await request(chatRoute(sid, '?brain=' + encodeURIComponent(asString(brain))));
		if (!reply || reply.ok === false) return null;
		return { repos: reply.repos || [], icon: reply.icon || null };
	};

	// Link one more repo and keep the rest (the list's "+"), or unlink one (its X). The server says
	// no to an unlink while the chat's worktree holds unsaved work (code "work_at_risk"); `force`
	// unlinks it regardless.
	const linkRepo = (sid, brain, name) =>
		request(chatRoute(sid, '/repos'), { brain: brain, add: name });

	function detach(sid, brain, name, force) {
		const fields = { brain: brain, full_name: name, force: force ? '1' : '' };
		return request(chatRoute(sid, '/detach'), fields);
	}

	const notice = (html) => `<div class="hopc-trong">${html}</div>`;
	const actionButton = (attr, text) =>
		`<button type="button" class="hopc-mi" ${attr}="1"><span class="hopc-mi-nhan2">${escapeHtml(text)}</span></button>`;

	const goToConnections = (opts) => {
		opts.close();
		if (opts.connections) opts.connections();
	};

	// Fill `box` with a message and a single button that runs `onPress`.
	const showMessage = (box, html, attr, buttonText, onPress) => {
		box.innerHTML = notice(html) + actionButton(attr, buttonText);
		box.querySelector(`[${attr}]`).onclick = onPress;
	};

	// The picker inside `box`. opts: {sid(), brain(), current() -> [full names], changed(view),
	// close(), connections()}. The list itself belongs to the main chat (github-connect.js,
	// NaotaGithubRepos.list): a linked repo has an X, any other is one tap away, and each change is
	// its own request.
	// 2026-11-15: `opts.save(names)` can replace the chat routes, so the same picker also sets the
	// repos of a PROJECT or an ASSISTANT (the drawer in sessions-ui.js). It returns a promise of the
	// server's answer ({ok, repos} or {ok: false, error}). When the status check fails (network, an
	// expired Naota session, a reply that is not JSON) the box says "Could not check" with a retry,
	// as the main composer does (NaotaGithubRepos.statusState); it used to say "not connected", as
	// if GitHub were really signed out.
	async function openPicker(box, opts, fresh) {
		box.innerHTML = `<div class="hopc-trong pg-loading">${escapeHtml(tw('gh.loading'))}</div>`;
		const st = await request(fresh ? '/github/status?refresh=1' : '/github/status');
		if (!box.isConnected) return;
		const G = window.NaotaGithubRepos;
		const state = G && G.statusState ? G.statusState(st) : 'unknown';
		if (state === 'unknown') {
			const reason = G && G.whyText ? G.whyText(st) : tw('gh.err_net');
			const html = escapeHtml(tw('gh.panel_unknown')) + '<br>' + escapeHtml(reason);
			const retry = () => openPicker(box, opts, true);
			showMessage(box, html, 'data-tg-retry', tw('common.retry'), retry);
		} else if (state === 'off') {
			const html = escapeHtml(tw('gh.panel_not_connected'));
			const leave = () => goToConnections(opts);
			showMessage(box, html, 'data-tg-conn', tw('gh.open_connections'), leave);
		} else {
			drawRepoList(box, opts, addReposUrl(st));
		}
	}

	function drawRepoList(box, opts, addUrl) {
		const G = window.NaotaGithubRepos;
		if (!G || !G.list) {
			box.innerHTML = notice(escapeHtml(tw('gh.err_net')));
			return;
		}
		const chosen = () => (opts.current() || []).slice();
		// A project or an assistant only keeps names. With no worktree, unlinking cannot lose work.
		const afterSave = (reply) => {
			const accepted = reply && reply.ok !== false;
			if (accepted && opts.changed)
				opts.changed({ repos: reply.repos || [], icon: reply.icon || null });
			return reply || { ok: false };
		};
		const store = (names) => Promise.resolve(opts.save(names)).then(afterSave);
		// A chat: after the change, read its repos again so chip and list agree with the server.
		const changeChat = async (change) => {
			const sid = opts.sid();
			if (!sid) return { ok: false };
			const reply = await change(sid);
			if (!reply || reply.ok === false) return reply || { ok: false };
			const view = await readChatRepos(sid, opts.brain());
			if (view && opts.changed) opts.changed(view);
			return { ok: true };
		};
		G.list(box, {
			brain: opts.brain,
			current: chosen,
			addUrl: addUrl,
			ask: opts.ask || null,
			add(name) {
				if (opts.save) {
					var now = chosen();
					return store(now.indexOf(name) < 0 ? now.concat([name]) : now);
				}
				return changeChat((sid) => linkRepo(sid, opts.brain(), name));
			},
			remove(name, force) {
				if (opts.save) {
					return store(chosen().filter((other) => other !== name));
				}
				return changeChat((sid) => detach(sid, opts.brain(), name, force));
			},
			connections() {
				goToConnections(opts);
			},
		});
	}

	// Status of what the team chat pushed, in the same detail box a private chat uses.
	const openStatus = (sid) => {
		const repos = window.NaotaGithubRepos;
		if (repos && repos.openDetail) repos.openDetail(sid);
	};

	window.NaotaTeamGithub = {
		load: readChatRepos,
		panel: openPicker,
		detach,
		openStatus,
		chipText,
		shortName,
	};
})();
