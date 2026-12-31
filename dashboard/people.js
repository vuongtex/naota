/* Staff groups and tasks: the page of the staff (/staff) and of the owner (/people).

   One page for both. Everything it shows comes from the API of its side, which decides again on every call; hiding a
   button here is only courtesy. Text written by people always goes through esc() before it reaches innerHTML.

   The page polls /state with the last `rev` it saw (3 s, 30 s in the background). The server answers "same" until
   something changed, so an idle page costs one tiny read. */
(function () {
	'use strict';

	var OWNER_SIDE = location.pathname === '/people';
	var API = OWNER_SIDE ? '/people/api' : '/staff/api';
	var JOIN = /^\/staff\/join\/([\w-]+)$/.exec(location.pathname);
	var app = document.getElementById('app');
	var box = document.getElementById('box');
	var noteEl = document.getElementById('note');
	var view = {
		tab: 'groups',
		rev: -1,
		state: null,
		groupId: '',
		group: null,
		messages: [],
		more: false,
		reply: null,
		files: [],
		drafts: {},
		tasks: [],
		found: null,
		signedIn: false,
	};
	var timer = 0;
	var knownNotice = 0;

	function esc(value) {
		return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
			return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
		});
	}
	function $(selector, root) {
		return (root || app).querySelector(selector);
	}
	function when(seconds) {
		var date = new Date(seconds * 1000);
		var today = new Date().toDateString() === date.toDateString();
		return date.toLocaleString(
			(window.NaotaI18n && NaotaI18n.locale && NaotaI18n.locale()) || undefined,
			today
				? { hour: '2-digit', minute: '2-digit' }
				: { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' },
		);
	}
	function note(text) {
		noteEl.textContent = text;
		noteEl.hidden = !text;
		clearTimeout(note.timer);
		note.timer = setTimeout(function () {
			noteEl.hidden = true;
		}, 5000);
	}

	// ---- Talking to the server ----
	async function call(method, path, body) {
		var options = { method: method, credentials: 'same-origin', headers: {} };
		if (body instanceof FormData) options.body = body;
		else if (body !== undefined) {
			options.body = JSON.stringify(body);
			options.headers['Content-Type'] = 'application/json';
		}
		var answer;
		try {
			var response = await fetch(API + path, options);
			answer = await response.json().catch(function () {
				return {};
			});
			answer.code = response.status;
			answer.ok = response.ok && answer.ok !== false;
		} catch (offline) {
			answer = { ok: false, code: 0, error: t('people.offline') };
		}
		if (answer.code === 401 && view.signedIn) signedOut();
		return answer;
	}
	// A change asked for by the user: says what went wrong, or refreshes.
	async function act(method, path, body) {
		var answer = await call(method, path, body);
		if (!answer.ok) note(answer.error || t('people.failed'));
		else await refresh(true);
		return answer;
	}

	function signedOut() {
		view.signedIn = false;
		view.state = null;
		view.rev = -1;
		clearTimeout(timer);
		if (box.open) box.close();
		if (OWNER_SIDE) location.href = '/';
		else drawLogin();
	}

	// ---- Signing in ----
	function signShell(inner) {
		app.innerHTML =
			'<form class="sign"><img src="/brand-logo" alt="">' + inner + '<p class="bad" id="err" role="alert"></p></form>';
		return $('form');
	}
	function drawLogin(username) {
		var form = signShell(
			'<h1>' + esc(t('people.sign_in')) + '</h1><label>' + esc(t('people.username')) +
				'<input name="username" autocomplete="username" autocapitalize="none" required value="' + esc(username || '') +
				'"></label><label>' + esc(t('people.password')) +
				'<input name="password" type="password" autocomplete="current-password" required></label><button class="go">' +
				esc(t('people.sign_in')) + '</button><p class="dim">' + esc(t('people.forgot')) + '</p>',
		);
		form.onsubmit = async function (event) {
			event.preventDefault();
			var button = $('button', form);
			button.disabled = true;
			var answer = await call('POST', '/login', { username: form.username.value, password: form.password.value });
			button.disabled = false;
			if (answer.ok) enter();
			else $('#err').textContent = answer.error || t('people.failed');
		};
	}
	async function drawJoin(token) {
		var link = await call('GET', '/link/' + token);
		if (link.state !== 'open') {
			// Used and reloaded: go straight in when this browser is already signed in.
			if (link.state === 'used') {
				if ((await call('GET', '/state')).ok) return enter();
				return drawLogin(link.username);
			}
			signShell(
				'<h1>' + esc(t('people.link_gone')) + '</h1><p>' +
					esc(link.ok ? t('people.link_ask') : link.error || t('people.failed')) + '</p><a href="/staff">' +
					esc(t('people.sign_in')) + '</a>',
			);
			return undefined;
		}
		var form = signShell(
			'<h1>' + esc(t('people.hello', { name: link.name })) + '</h1><p>' + esc(t('people.your_username')) + ' <b>' +
				esc(link.username) + '</b></p><input name="username" autocomplete="username" value="' + esc(link.username) +
				'" hidden><label>' + esc(t('people.choose_password')) +
				'<input name="password" type="password" autocomplete="new-password" minlength="8" required></label><label>' +
				esc(t('people.password_again')) +
				'<input name="again" type="password" autocomplete="new-password" required></label><button class="go">' +
				esc(t('people.start')) + '</button>',
		);
		form.onsubmit = async function (event) {
			event.preventDefault();
			if (form.password.value !== form.again.value) {
				$('#err').textContent = t('people.password_differs');
				return;
			}
			var button = $('button', form);
			button.disabled = true;
			var answer = await call('POST', '/link/' + token, { password: form.password.value });
			button.disabled = false;
			if (answer.ok) enter();
			else $('#err').textContent = answer.error || t('people.failed');
		};
		return undefined;
	}
	function enter() {
		if (JOIN) history.replaceState(null, '', '/staff');
		view.signedIn = true;
		view.rev = -1;
		drawShell();
		refresh(true);
	}

	// ---- The frame and the poll ----
	function drawShell() {
		var tabs = [
			['groups', t('people.groups')],
			['tasks', t('people.tasks')],
		];
		if (OWNER_SIDE) tabs.push(['staff', t('people.staff')]);
		app.innerHTML =
			'<div class="shell"><div class="top"><img src="/brand-logo" alt=""><div class="row grow" role="tablist">' +
			tabs
				.map(function (tab) {
					return '<button class="bare" role="tab" data-tab="' + tab[0] + '" aria-selected="' + (view.tab === tab[0]) + '">' + esc(tab[1]) + '</button>';
				})
				.join('') +
			'</div><button class="bare" data-do="notices">' + esc(t('people.notices')) + ' <span class="badge" id="bell" hidden></span></button>' +
			(OWNER_SIDE
				? '<a class="dim" href="/">' + esc(t('people.back_home')) + '</a>'
				: '<button class="bare" data-do="me"><span class="name" id="me"></span> ' + esc(t('people.account')) + '</button>') +
			'</div><div class="body" id="body"></div></div>';
		drawTab();
	}
	async function refresh(now) {
		clearTimeout(timer);
		if (!view.signedIn) return;
		var answer = await call('GET', '/state?rev=' + (now ? -1 : view.rev));
		if (!view.signedIn) return;
		if (answer.ok && !answer.same) {
			view.rev = answer.rev;
			view.state = answer;
			drawTop();
			await loadTab();
		}
		clearTimeout(timer);
		timer = setTimeout(refresh, document.hidden ? 30000 : 3000);
	}
	document.addEventListener('visibilitychange', function () {
		if (!document.hidden) refresh();
	});

	function noticeText(item) {
		var words = { name: item.by, group: item.group, title: item.title };
		if (item.kind === 'mention') return t('people.n_mention', words);
		if (item.kind === 'added') return t('people.n_added', words);
		if (item.kind === 'assigned') return t('people.n_assigned', words);
		if (item.kind === 'done') return t('people.n_done', words);
		if (item.kind === 'blocked') return t('people.n_blocked', words);
		if (item.kind === 'reminder') return t('people.n_reminder', words);
		return t('people.n_overdue', words);
	}
	function drawTop() {
		var fresh = view.state.notices.filter(function (item) {
			return !item.read;
		});
		var bell = $('#bell');
		bell.textContent = fresh.length;
		bell.hidden = !fresh.length;
		if ($('#me')) $('#me').textContent = view.state.me.name;
		var unread = view.state.groups.reduce(function (sum, group) {
			return sum + (group.muted ? 0 : group.unread);
		}, 0);
		document.title = (unread + fresh.length ? '(' + (unread + fresh.length) + ') ' : '') + 'NAOTA';
		var newest = fresh.length ? fresh[0].id : 0;
		if (knownNotice && newest > knownNotice && document.hidden && !fresh[0].quiet) {
			try {
				if (Notification.permission === 'granted') new Notification('NAOTA', { body: noticeText(fresh[0]) });
			} catch (unsupported) {
				/* phones without page notifications: the badge is enough */
			}
		}
		knownNotice = Math.max(knownNotice, newest, view.state.notices.length ? view.state.notices[0].id : 0, 1);
	}
	function drawTab() {
		app.querySelectorAll('[data-tab]').forEach(function (button) {
			button.setAttribute('aria-selected', String(button.dataset.tab === view.tab));
		});
		var body = $('#body');
		body.className = 'body';
		if (view.tab === 'groups') {
			body.innerHTML = '<nav class="groups" id="groups"></nav><section class="chat" id="chat"></section>';
			drawChatFrame();
		} else body.innerHTML = '<div class="page"><div id="page"></div></div>';
	}
	async function loadTab() {
		if (view.tab === 'groups') {
			drawGroups();
			if (view.groupId) await loadGroup();
		} else if (view.tab === 'tasks') await loadTasks();
		else await loadStaff();
	}

	// ---- Groups and chat ----
	function groupRow(group) {
		var last = group.last ? group.last.name + ': ' + (group.last.text || t('people.a_file')) : '';
		if (group.last && group.last.kind === 'ai') last = t('people.assistant') + ': ' + group.last.text;
		return (
			'<button data-group="' + esc(group.id) + '" aria-current="' + (group.id === view.groupId) + '"><span class="row"><b class="line grow">' +
			esc(group.name) + '</b>' +
			(group.unread ? '<span class="badge' + (group.muted ? ' quiet' : '') + '">' + group.unread + '</span>' : '') +
			'</span><span class="dim line" style="display:block">' + esc(last) + '</span></button>'
		);
	}
	function drawGroups() {
		var nav = $('#groups');
		if (!nav || !view.state) return;
		nav.innerHTML =
			view.state.groups.map(groupRow).join('') +
			(view.state.groups.length ? '' : '<p>' + esc(OWNER_SIDE ? t('people.no_groups_owner') : t('people.no_groups')) + '</p>') +
			(OWNER_SIDE ? '<button data-do="new-group">+ ' + esc(t('people.new_group')) + '</button>' : '');
	}
	function openGroup(id) {
		if (view.groupId) view.drafts[view.groupId] = ($('#text') || {}).value || '';
		Object.assign(view, { groupId: id, group: null, messages: [], more: false, reply: null, files: [], found: null });
		drawGroups();
		drawChatFrame();
		if (id) loadGroup(true);
	}
	function drawChatFrame() {
		var chat = $('#chat');
		$('#body').classList.toggle('open', !!view.groupId);
		if (!view.groupId) {
			chat.innerHTML = '<p class="empty">' + esc(t('people.pick_group')) + '</p>';
			return;
		}
		chat.innerHTML =
			'<div class="head" id="head"></div><div class="list" id="list" aria-live="polite"></div>' +
			'<form class="compose" id="compose"><div class="names" id="names" hidden></div><div id="extra"></div>' +
			'<div class="row"><textarea id="text" class="grow" rows="1" maxlength="8000" placeholder="' + esc(t('people.write')) +
			'"></textarea><button class="go">' + esc(t('people.send')) + '</button></div>' +
			'<div class="row"><button type="button" class="bare" data-do="attach">' + esc(t('people.attach')) + '</button>' +
			'<button type="button" class="bare" data-do="new-task">' + esc(t('people.give_task')) + '</button>' +
			'<span id="ai" class="row dim"></span><input type="file" id="files" multiple hidden></div></form>';
		$('#text').value = view.drafts[view.groupId] || '';
		$('#compose').onsubmit = function (event) {
			event.preventDefault();
			send();
		};
		$('#files').onchange = function (event) {
			view.files = view.files.concat(Array.from(event.target.files)).slice(0, 10);
			event.target.value = '';
			drawExtra();
		};
		$('#text').addEventListener('input', onType);
		$('#text').addEventListener('keydown', onKey);
		$('#list').addEventListener('scroll', markSeen);
	}
	async function loadGroup(first) {
		var id = view.groupId;
		var answers = await Promise.all([call('GET', '/groups/' + id), call('GET', '/groups/' + id + '/messages')]);
		if (id !== view.groupId || view.tab !== 'groups') return;
		if (!answers[0].ok || !answers[1].ok) {
			if (answers[0].code === 404) openGroup('');
			else note(answers[0].error || answers[1].error);
			return;
		}
		view.group = answers[0].group;
		// Pages of older messages the reader opened stay above the fresh last page.
		var from = answers[1].messages.length ? answers[1].messages[0].id : 0;
		var older = view.messages.filter(function (item) {
			return item.id < from;
		});
		view.messages = older.concat(answers[1].messages);
		if (!older.length) view.more = answers[1].more;
		drawHead();
		drawAi();
		drawMessages(first);
		markSeen();
	}
	function drawHead() {
		$('#head').innerHTML =
			'<button class="bare back" data-do="back" aria-label="' + esc(t('people.back')) + '">&larr;</button><div class="grow"><h3 class="line">' + esc(view.group.name) +
			'</h3><span class="dim">' + esc(t('people.members_n', { n: view.group.members.length })) + '</span></div>' +
			'<button class="bare" data-do="find">' + esc(t('people.find')) + '</button><button class="bare" data-do="group-tasks">' + esc(t('people.tasks')) +
			'</button><button class="bare" data-do="members">' + esc(t('people.members')) + '</button>';
	}
	function drawAi() {
		var slot = $('#ai');
		var ai = view.state.ai;
		if (!view.group.ai_on || !ai.on) {
			slot.innerHTML = '';
			return;
		}
		var chosen = ($('#model') || {}).value;
		slot.innerHTML =
			esc(t('people.ai_hint', { at: '@' + ai.handle })) +
			(ai.models.length > 1
				? ' <select id="model" aria-label="' + esc(t('people.model')) + '">' +
					ai.models
						.map(function (model) {
							return '<option value="' + esc(model.id) + '"' + (model.id === chosen ? ' selected' : '') + '>' + esc(model.name) + '</option>';
						})
						.join('') + '</select>'
				: '');
	}

	// Plain text to safe HTML: links open in a new tab, names of the people called stand out.
	function rich(text) {
		return esc(text)
			.replace(/https?:\/\/[^\s<]+[^\s<.,;:!?)]/g, function (url) {
				return '<a href="' + url + '" target="_blank" rel="noopener noreferrer nofollow">' + url + '</a>';
			})
			.replace(/(^|\s)(@[\w.-]+)/g, '$1<b class="at">$2</b>');
	}
	function systemText(item) {
		var words = { name: item.meta.name };
		if (item.meta.op === 'join') return t('people.s_join', words);
		if (item.meta.op === 'left') return t('people.s_left', words);
		if (item.meta.op === 'lead') return t('people.s_lead', words);
		return t('people.s_out', words);
	}
	function fileHtml(file) {
		var url = API + '/files/' + encodeURIComponent(file.id);
		if (file.image) return '<a href="' + url + '" target="_blank" rel="noopener"><img loading="lazy" src="' + url + '" alt="' + esc(file.name) + '"></a>';
		return '<a class="file" href="' + url + '" download>' + esc(file.name) + ' (' + Math.max(1, Math.round(file.size / 1024)) + ' KB)</a>';
	}
	function messageHtml(item) {
		if (item.kind === 'system') return '<div class="system">' + esc(systemText(item)) + '</div>';
		var me = item.by === view.state.me.id;
		var inner;
		if (item.removed) inner = '<span class="dim">' + esc(t('people.removed')) + '</span>';
		else if (item.kind === 'ai' && item.meta.state === 'thinking') inner = '<span class="dim">' + esc(t('people.thinking')) + '</span>';
		else if (item.kind === 'ai' && item.meta.state === 'error') inner = '<span class="dim">' + esc(t('people.ai_failed')) + '</span>';
		else {
			inner =
				(item.reply
					? '<div class="quote line">' + esc(item.reply.name || t('people.assistant')) + ': ' + esc(item.reply.removed ? t('people.removed') : item.reply.text) + '</div>'
					: '') + rich(item.text) + item.files.map(fileHtml).join('');
		}
		var acts = item.removed || item.kind === 'task'
			? ''
			: '<div class="acts"><button class="bare" data-reply="' + item.id + '">' + esc(t('people.reply')) + '</button>' +
				(item.can_remove ? '<button class="bare" data-remove="' + item.id + '">' + esc(t('people.remove')) + '</button>' : '') + '</div>';
		var name = item.kind === 'ai' ? t('people.assistant') : item.name;
		return (
			'<div class="msg' + (me ? ' me' : '') + (item.kind === 'ai' ? ' ai' : '') + '" data-id="' + item.id + '"><div class="who"><b>' + esc(name) + '</b> ' +
			esc(when(item.at)) + '</div>' + (item.task ? taskHtml(item.task) : '<div class="bubble">' + inner + '</div>') + acts + '</div>'
		);
	}
	function drawMessages(first) {
		var list = $('#list');
		if (!list) return;
		var atEnd = first || list.scrollHeight - list.scrollTop - list.clientHeight < 80;
		var shown = view.found || view.messages;
		var html =
			(view.found
				? '<div class="system">' + esc(t('people.found_n', { n: view.found.length })) + ' <button class="bare" data-do="unfind">' + esc(t('people.close')) + '</button></div>'
				: view.more
					? '<div class="system"><button class="bare" data-do="older">' + esc(t('people.older')) + '</button></div>'
					: '') + shown.map(messageHtml).join('');
		if (list.dataset.html === html) return;
		var top = list.scrollTop;
		list.dataset.html = '';
		list.innerHTML = html;
		list.dataset.html = html.length < 200000 ? html : '';
		list.scrollTop = atEnd && !view.found ? list.scrollHeight : top;
	}
	function markSeen() {
		var list = $('#list');
		var last = view.messages[view.messages.length - 1];
		if (!list || !last || document.hidden || view.found) return;
		if (list.scrollHeight - list.scrollTop - list.clientHeight > 80) return;
		var group = view.state.groups.find(function (item) {
			return item.id === view.groupId;
		});
		if (!group || !group.unread || view.seen === last.id) return;
		view.seen = last.id;
		call('POST', '/groups/' + view.groupId + '/read', { upto: last.id });
	}
	async function loadOlder() {
		var id = view.groupId;
		var list = $('#list');
		var height = list.scrollHeight;
		var answer = await call('GET', '/groups/' + id + '/messages?before=' + view.messages[0].id);
		if (!answer.ok || id !== view.groupId) return;
		view.messages = answer.messages.concat(view.messages);
		view.more = answer.more;
		drawMessages();
		list.scrollTop = list.scrollHeight - height;
	}

	// ---- Writing ----
	function drawExtra() {
		$('#extra').innerHTML =
			(view.reply
				? '<div class="row"><span class="quote line grow">' + esc(view.reply.name || t('people.assistant')) + ': ' + esc(view.reply.text || t('people.a_file')) +
					'</span><button type="button" class="bare" data-do="unreply">' + esc(t('people.close')) + '</button></div>'
				: '') +
			view.files
				.map(function (file, index) {
					return '<div class="row dim"><span class="line grow">' + esc(file.name) + '</span><button type="button" class="bare" data-unfile="' + index + '">' + esc(t('people.close')) + '</button></div>';
				})
				.join('');
	}
	async function send() {
		var area = $('#text');
		var id = view.groupId;
		if (view.sending || (!area.value.trim() && !view.files.length)) return;
		var form = new FormData();
		form.append('text', area.value);
		if (view.reply) form.append('reply_to', view.reply.id);
		if ($('#model')) form.append('model', $('#model').value);
		view.files.forEach(function (file) {
			form.append('files', file);
		});
		view.sending = true;
		$('.go', $('#compose')).disabled = true;
		var answer = await call('POST', '/groups/' + id + '/messages', form);
		view.sending = false;
		var button = $('#compose .go');
		if (button) button.disabled = false;
		if (!answer.ok) {
			note(answer.error || t('people.failed')); // the words stay in the box
			return;
		}
		if (answer.note) note(answer.note);
		if (id !== view.groupId) return;
		area.value = '';
		area.style.height = '';
		view.reply = null;
		view.files = [];
		drawExtra();
		$('#list').scrollTop = $('#list').scrollHeight;
		refresh(true);
	}
	function callable() {
		var list = view.group ? [view.group.owner].concat(view.group.members) : [];
		if (view.group && view.group.ai_on && view.state.ai.on) list.unshift({ name: t('people.assistant'), username: view.state.ai.handle });
		return list.filter(function (person) {
			return person.id !== view.state.me.id;
		});
	}
	function plain(text) {
		return String(text).normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\u0111/g, 'd').replace(/\u0110/g, 'D').toLowerCase();
	}
	function onType() {
		var area = $('#text');
		area.style.height = 'auto';
		area.style.height = Math.min(area.scrollHeight + 2, 160) + 'px';
		var typed = /(^|\s)@([^\s@]*)$/.exec(area.value.slice(0, area.selectionStart));
		var names = $('#names');
		var hits = typed
			? callable()
					.filter(function (person) {
						return plain(person.username).startsWith(plain(typed[2])) || plain(person.name).includes(plain(typed[2]));
					})
					.slice(0, 6)
			: [];
		names.hidden = !hits.length;
		names.innerHTML = hits
			.map(function (person, index) {
				return '<button type="button" class="' + (index ? '' : 'on') + '" data-name="' + esc(person.username) + '">' + esc(person.name) + ' <span class="dim">@' + esc(person.username) + '</span></button>';
			})
			.join('');
	}
	function putName(username) {
		var area = $('#text');
		var before = area.value.slice(0, area.selectionStart).replace(/@[^\s@]*$/, '@' + username + ' ');
		area.value = before + area.value.slice(area.selectionStart);
		area.setSelectionRange(before.length, before.length);
		$('#names').hidden = true;
		area.focus();
	}
	function onKey(event) {
		if (event.isComposing) return;
		var first = $('#names .on');
		if (!$('#names').hidden && first && (event.key === 'Enter' || event.key === 'Tab')) {
			event.preventDefault();
			putName(first.dataset.name);
		} else if (event.key === 'Escape') $('#names').hidden = true;
		else if (event.key === 'Enter' && !event.shiftKey && matchMedia('(pointer: fine)').matches) {
			event.preventDefault();
			send();
		}
	}

	// ---- Tasks ----
	function statusName(status) {
		if (status === 'todo') return t('people.st_todo');
		if (status === 'doing') return t('people.st_doing');
		if (status === 'blocked') return t('people.st_blocked');
		if (status === 'done') return t('people.st_done');
		return t('people.st_cancelled');
	}
	var shownTasks = {};
	function taskHtml(task) {
		shownTasks[task.id] = task;
		var bits = [];
		if (task.assignee !== task.creator || task.group_id) bits.push(task.assignee_name);
		if (task.due) bits.push(t('people.due_at', { at: when(task.due) }));
		if (task.repeat) bits.push(task.repeat === 'day' ? t('people.every_day') : task.repeat === 'week' ? t('people.every_week') : t('people.every_month'));
		if (task.private) bits.push(t('people.private'));
		var state = task.can_status && task.status !== 'cancelled'
			? '<select data-status="' + esc(task.id) + '" aria-label="' + esc(t('people.status')) + '">' +
				['todo', 'doing', 'blocked', 'done']
					.map(function (status) {
						return '<option value="' + status + '"' + (status === task.status ? ' selected' : '') + '>' + esc(statusName(status)) + '</option>';
					})
					.join('') + '</select>'
			: '<span class="dim">' + esc(statusName(task.status)) + '</span>';
		return (
			'<div class="task' + (task.overdue ? ' late' : '') + (task.status === 'done' ? ' done' : '') + '"><div class="row"><span class="title grow">' + esc(task.title) + '</span>' + state +
			'</div><div class="dim">' + esc(bits.filter(Boolean).join(' · ')) + (task.overdue ? ' <b class="bad">' + esc(t('people.late')) + '</b>' : '') + '</div>' +
			(task.reason ? '<div class="bad">' + esc(t('people.stuck_on', { why: task.reason })) + '</div>' : '') +
			(task.note ? '<div class="dim" style="white-space:pre-wrap">' + esc(task.note) + '</div>' : '') +
			(task.children.length ? '<div class="kids">' + task.children.map(taskHtml).join('') + '</div>' : '') +
			(task.can_edit || (task.can_status && !task.parent_id)
				? '<div class="row">' +
					(task.parent_id || task.status === 'cancelled' ? '' : '<button class="bare" data-sub="' + esc(task.id) + '">' + esc(t('people.add_part')) + '</button>') +
					(task.can_edit && task.status !== 'cancelled' ? '<button class="bare" data-edit="' + esc(task.id) + '">' + esc(t('people.edit')) + '</button><button class="bare" data-cancel="' + esc(task.id) + '">' + esc(t('people.drop')) + '</button>' : '') +
					'</div>'
				: '') + '</div>'
		);
	}
	async function loadTasks() {
		var answer = await call('GET', '/tasks');
		if (view.tab !== 'tasks' || !answer.ok) return;
		var mine = answer.tasks.filter(function (task) {
			return task.assignee === view.state.me.id;
		});
		var given = answer.tasks.filter(function (task) {
			return task.assignee !== view.state.me.id;
		});
		$('#page').innerHTML =
			'<div class="row" style="margin-bottom:14px"><h2 class="grow">' + esc(t('people.my_tasks')) + '</h2><button class="go" data-do="own-task">' + esc(t('people.add_task')) + '</button></div>' +
			(mine.map(taskHtml).join('') || '<p class="dim">' + esc(t('people.no_tasks')) + '</p>') +
			(given.length ? '<h2 style="margin:24px 0 14px">' + esc(t('people.given')) + '</h2>' + given.map(taskHtml).join('') : '');
	}
	async function setStatus(id, status) {
		if (status !== 'blocked') return act('PATCH', '/tasks/' + id, { status: status });
		var done = false;
		ask(t('people.st_blocked'), '<label>' + esc(t('people.what_blocks')) + '<input name="reason" maxlength="500" required></label>', async function (form) {
			done = (await act('PATCH', '/tasks/' + id, { status: 'blocked', reason: form.reason.value })).ok;
			return done;
		}, function () {
			if (!done) refresh(true); // put the old choice back
		});
		return undefined;
	}
	function localInput(seconds) {
		if (!seconds) return '';
		var date = new Date(seconds * 1000);
		return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
	}
	function fromInput(value) {
		return value ? new Date(value).getTime() / 1000 : null;
	}
	// kind: a task to edit, {parent: task} for a part of it, {group: true} in the open group, {} for one's own list.
	function taskForm(task, options) {
		var parent = options.parent;
		var inGroup = options.group || (task || parent || {}).group_id;
		var people = [];
		if (inGroup) {
			var group = view.group && view.group.id === (options.group ? view.groupId : (task || parent).group_id) ? view.group : null;
			people = group ? group.members.concat([group.owner]) : [];
		}
		var chosen = task ? task.assignee : '';
		ask(
			task ? t('people.edit') : parent ? t('people.add_part') : inGroup ? t('people.give_task') : t('people.add_task'),
			'<label>' + esc(t('people.what')) + '<input name="title" maxlength="300" required value="' + esc((task || {}).title) + '"></label>' +
				(people.length
					? '<label>' + esc(t('people.who')) + '<select name="assignee">' +
						people
							.map(function (person) {
								return '<option value="' + esc(person.id) + '"' + (person.id === chosen ? ' selected' : '') + '>' + esc(person.name) + '</option>';
							})
							.join('') + '</select></label>'
					: '') +
				'<label>' + esc(t('people.due')) + '<input name="due" type="datetime-local" value="' + localInput((task || {}).due) + '"></label>' +
				'<label>' + esc(t('people.remind')) + '<input name="remind" type="datetime-local" value="' + localInput((task || {}).remind) + '"></label>' +
				(parent || (task && task.parent_id)
					? ''
					: '<label>' + esc(t('people.repeat')) + '<select name="repeat">' +
						[['', t('people.no_repeat')], ['day', t('people.every_day')], ['week', t('people.every_week')], ['month', t('people.every_month')]]
							.map(function (item) {
								return '<option value="' + item[0] + '"' + (item[0] === ((task || {}).repeat || '') ? ' selected' : '') + '>' + esc(item[1]) + '</option>';
							})
							.join('') + '</select></label>') +
				'<label>' + esc(t('people.note')) + '<textarea name="note" rows="2" maxlength="4000">' + esc((task || {}).note) + '</textarea></label>' +
				(!task && !parent && !inGroup ? '<label class="tick"><input type="checkbox" name="private"> ' + esc(t('people.private_tick')) + '</label>' : ''),
			async function (form) {
				var data = { title: form.title.value, note: form.note.value, due: fromInput(form.due.value), remind: fromInput(form.remind.value) };
				if (form.repeat) data.repeat = form.repeat.value;
				if (form.assignee) data.assignee = form.assignee.value;
				if (task) return (await act('PATCH', '/tasks/' + task.id, data)).ok;
				if (form.private) data.private = form.private.checked;
				if (parent) data.parent_id = parent.id;
				else if (options.group) data.group_id = view.groupId;
				return (await act('POST', '/tasks', data)).ok;
			},
		);
	}

	// ---- Small windows ----
	// `save(form)` returns true to close. Without it the window only shows something.
	function ask(title, inner, save, closed, saveText) {
		box.innerHTML =
			'<form method="dialog"><h2>' + esc(title) + '</h2>' + inner + '<div class="foot"><button type="button" data-do="close">' + esc(t('people.close')) + '</button>' +
			(save ? '<button class="go">' + esc(saveText || t('people.save')) + '</button>' : '') + '</div></form>';
		var form = $('form', box);
		form.onsubmit = async function (event) {
			event.preventDefault();
			if (!save) return;
			var button = $('.go', form);
			button.disabled = true;
			if (await save(form)) box.close();
			else button.disabled = false;
		};
		box.onclose = closed || null;
		if (!box.open) box.showModal();
	}
	function sure(text, button, run) {
		ask(text, '', async function () {
			await run();
			return true;
		}, null, button);
	}

	function membersBox() {
		var group = view.group;
		var me = view.state.me;
		var rows = group.members
			.map(function (person) {
				var out = group.lead && person.id !== me.id && (OWNER_SIDE || !person.lead);
				return (
					'<div class="row"><span class="grow">' + esc(person.name) + (person.lead ? ' <span class="dim">' + esc(t('people.leader')) + '</span>' : '') + '</span>' +
					(OWNER_SIDE ? '<button type="button" class="bare" data-lead="' + esc(person.id) + '" data-on="' + (person.lead ? '' : '1') + '">' + esc(person.lead ? t('people.lead_off') : t('people.lead_on')) + '</button>' : '') +
					(out ? '<button type="button" class="bare bad" data-out="' + esc(person.id) + '">' + esc(t('people.take_out')) + '</button>' : '') + '</div>'
				);
			})
			.join('');
		var add = (group.others || []).length
			? '<label>' + esc(t('people.add_member')) + '<select data-add><option value=""></option>' +
				group.others
					.map(function (person) {
						return '<option value="' + esc(person.id) + '">' + esc(person.name) + '</option>';
					})
					.join('') + '</select></label>'
			: '';
		ask(
			group.name,
			rows + add + '<div class="row" style="margin-top:14px"><button type="button" data-do="mute">' + esc(group.muted ? t('people.unmute') : t('people.mute')) + '</button>' +
				(group.lead ? '<button type="button" data-do="rename">' + esc(t('people.rename')) + '</button>' : '') +
				(OWNER_SIDE
					? '<button type="button" data-do="group-ai">' + esc(t('people.assistant')) + '</button><button type="button" class="bad" data-do="close-group">' + esc(t('people.close_group')) + '</button>'
					: '<button type="button" class="bad" data-do="leave">' + esc(t('people.leave')) + '</button>') + '</div>',
		);
	}
	async function changeMembers(method, path, body) {
		if (!(await act(method, '/groups/' + view.groupId + path, body)).ok) return;
		if (view.group) membersBox();
		else box.close();
	}
	function noticesBox() {
		var list = view.state.notices
			.map(function (item) {
				return (
					'<p' + (item.read ? ' class="dim"' : '') + '><button type="button" class="bare" data-notice="' + esc(item.group_id) + '" style="text-align:left">' + esc(noticeText(item)) +
					' <span class="dim">' + esc(when(item.at)) + '</span></button></p>'
				);
			})
			.join('');
		var canAsk = window.Notification && Notification.permission === 'default';
		ask(
			t('people.notices'),
			(list || '<p class="dim">' + esc(t('people.no_notices')) + '</p>') + (canAsk ? '<button type="button" data-do="allow-notices">' + esc(t('people.allow_notices')) + '</button>' : ''),
		);
		if (list) call('POST', '/notices/read', {});
	}
	function meBox() {
		ask(
			view.state.me.name,
			'<p>' + esc(t('people.your_username')) + ' <b>' + esc(view.state.me.username) + '</b></p><label>' + esc(t('people.current_password')) +
				'<input name="current" type="password" autocomplete="current-password" required></label><label>' + esc(t('people.new_password')) +
				'<input name="new" type="password" autocomplete="new-password" minlength="8" required></label><button type="button" data-do="sign-out" style="margin-top:14px">' + esc(t('people.sign_out')) + '</button>',
			async function (form) {
				var answer = await call('POST', '/password', { current: form.current.value, new: form.new.value });
				note(answer.ok ? t('people.password_changed') : answer.error);
				return answer.ok;
			},
			null,
			t('people.change_password'),
		);
	}

	// ---- The owner's page: accounts, who does what, the assistant ----
	async function loadStaff() {
		var answers = await Promise.all([call('GET', '/users'), call('GET', '/overview'), call('GET', '/ai')]);
		if (view.tab !== 'staff' || !answers[0].ok || !answers[1].ok || !answers[2].ok) return;
		view.users = answers[0].users;
		view.aiSettings = answers[2];
		var typed = ($('#invite input') || {}).value || '';
		$('#page').innerHTML =
			'<div class="card"><h3>' + esc(t('people.invite_head')) + '</h3>' +
			(answers[0].password_set
				? '<form id="invite" class="row" style="margin-top:10px"><input class="grow" name="name" maxlength="60" required placeholder="' + esc(t('people.invite_name')) + '"><button class="go">' + esc(t('people.invite')) + '</button></form>' +
					(answers[0].public ? '' : '<p class="dim">' + esc(t('people.only_here')) + '</p>')
				: '<p>' + esc(t('people.need_password')) + '</p>') + '</div>' +
			answers[1].people.map(personCard).join('') +
			'<div class="card"><h3>' + esc(t('people.assistant')) + '</h3><p class="dim">' + esc(answers[2].on ? t('people.ai_is_on', { n: answers[2].models.length }) : t('people.ai_is_off')) +
			'</p><button data-do="ai-settings">' + esc(t('people.set_up')) + '</button></div>';
		if ($('#invite')) {
			$('#invite').name.value = typed;
			$('#invite').onsubmit = async function (event) {
				event.preventDefault();
				var made = await call('POST', '/users', { name: event.target.name.value });
				if (!made.ok) return note(made.error);
				event.target.name.value = '';
				linkBox(made);
				refresh(true);
				return undefined;
			};
		}
	}
	function personCard(person) {
		var user = view.users.find(function (item) {
			return item.id === person.id;
		}) || {};
		var state = person.status === 'locked' ? t('people.is_locked') : person.status === 'invited' ? t('people.is_invited') : person.last_seen ? t('people.seen_at', { at: when(person.last_seen) }) : '';
		var part = function (title, list, bad) {
			return list.length ? '<p class="' + (bad ? 'bad' : '') + '" style="margin:10px 0 4px"><b>' + esc(title) + '</b></p>' + list.map(taskHtml).join('') : '';
		};
		var id = esc(person.id);
		return (
			'<div class="card"><div class="row"><h3 class="grow">' + esc(person.name) + ' <span class="dim">' + esc(user.username) + '</span></h3><span class="dim">' + esc(state) + '</span></div>' +
			part(t('people.late'), person.late, true) +
			part(t('people.st_blocked'), person.blocked.filter(function (task) { return !task.overdue; }), true) +
			part(t('people.st_doing'), person.doing.filter(function (task) { return !task.overdue; })) +
			part(t('people.st_todo'), person.todo.filter(function (task) { return !task.overdue; })) +
			(person.private ? '<p class="dim">' + esc(t('people.private_n', { n: person.private })) + '</p>' : '') +
			'<div class="row" style="margin-top:8px">' +
			(person.status === 'locked'
				? '<button class="bare" data-lock="' + id + '">' + esc(t('people.unlock')) + '</button>'
				: '<button class="bare" data-link="' + id + '">' + esc(person.status === 'invited' ? t('people.new_link') : t('people.reset_password')) + '</button><button class="bare" data-lock="' + id + '" data-on="1">' + esc(t('people.lock')) + '</button>') +
			'<button class="bare bad" data-delete="' + id + '">' + esc(t('people.delete')) + '</button></div></div>'
		);
	}
	function linkBox(made) {
		var url = location.origin + '/staff/join/' + made.link.token;
		ask(
			made.name,
			'<p>' + esc(t('people.send_link')) + '</p><input readonly id="link" value="' + esc(url) + '"><p class="dim">' + esc(t('people.link_until', { at: when(made.link.expires) })) + '</p>' +
				'<p>' + esc(t('people.their_username')) + ' <b>' + esc(made.username) + '</b></p>',
			async function () {
				$('#link', box).select();
				try {
					await navigator.clipboard.writeText(url);
				} catch (plainHttp) {
					document.execCommand('copy');
				}
				note(t('people.copied'));
				return false;
			},
			null,
			t('people.copy'),
		);
	}
	function newGroupBox() {
		call('GET', '/users').then(function (answer) {
			var people = (answer.users || []).filter(function (user) {
				return user.status !== 'locked';
			});
			ask(
				t('people.new_group'),
				'<label>' + esc(t('people.group_name')) + '<input name="name" maxlength="60" required></label><label>' + esc(t('people.members')) + '</label>' +
					(people.length
						? '<div class="picks">' +
							people
								.map(function (user) {
									return '<label class="tick"><input type="checkbox" name="user" value="' + esc(user.id) + '"> ' + esc(user.name) + '</label>';
								})
								.join('') + '</div><label>' + esc(t('people.leader')) + '<select name="lead"><option value=""></option>' +
							people
								.map(function (user) {
									return '<option value="' + esc(user.id) + '">' + esc(user.name) + '</option>';
								})
								.join('') + '</select></label>'
						: '<p class="dim">' + esc(t('people.nobody_yet')) + '</p>'),
				async function (form) {
					var chosen = Array.from(form.querySelectorAll('[name="user"]:checked')).map(function (tick) {
						return tick.value;
					});
					var lead = form.lead ? form.lead.value : '';
					if (lead && chosen.indexOf(lead) < 0) chosen.push(lead);
					var made = await act('POST', '/groups', { name: form.name.value, users: chosen, lead: lead });
					if (made.ok) openGroup(made.id);
					return made.ok;
				},
			);
		});
	}
	function aiBox() {
		var ai = view.aiSettings;
		ask(
			t('people.assistant'),
			'<p>' + esc(t('people.ai_what')) + '</p><p class="bad">' + esc(t('people.ai_risk')) + '</p><label class="tick"><input type="checkbox" name="on"' + (ai.on ? ' checked' : '') + '> ' + esc(t('people.ai_switch')) +
				'</label><label>' + esc(t('people.ai_models')) + '</label>' +
				(ai.choices.length
					? '<div class="picks">' +
						ai.choices
							.map(function (model) {
								return '<label class="tick"><input type="checkbox" name="model" value="' + esc(model.id) + '"' + (ai.models.indexOf(model.id) >= 0 ? ' checked' : '') + '> ' + esc(model.name) + '</label>';
							})
							.join('') + '</div>'
					: '<p class="dim">' + esc(t('people.ai_none')) + '</p>'),
			async function (form) {
				var models = Array.from(form.querySelectorAll('[name="model"]:checked')).map(function (tick) {
					return tick.value;
				});
				return (await act('POST', '/ai', { on: form.on.checked, models: models })).ok;
			},
		);
	}
	async function groupAiBox() {
		var ai = await call('GET', '/ai');
		var group = view.group;
		if (!ai.ok) return note(ai.error);
		ask(
			t('people.assistant'),
			(ai.on ? '' : '<p class="bad">' + esc(t('people.ai_first')) + '</p>') + '<label class="tick"><input type="checkbox" name="on"' + (group.ai_on ? ' checked' : '') + '> ' + esc(t('people.ai_group')) +
				'</label><label>' + esc(t('people.ai_folder')) + '<select name="folder"><option value="">' + esc(t('people.ai_no_folder')) + '</option>' +
				ai.folders
					.map(function (folder) {
						return '<option value="' + esc(folder.path) + '"' + (folder.path === group.ai_folder ? ' selected' : '') + '>' + esc(folder.name) + '</option>';
					})
					.join('') + '</select></label><p class="dim">' + esc(t('people.ai_folder_note')) + '</p>',
			async function (form) {
				return (await act('POST', '/groups/' + group.id + '/ai', { on: form.on.checked, folder: form.folder.value })).ok;
			},
		);
		return undefined;
	}

	// ---- Clicks ----
	var DO = {
		notices: noticesBox,
		me: meBox,
		close: function () {
			box.close();
		},
		back: function () {
			openGroup('');
		},
		attach: function () {
			$('#files').click();
		},
		'new-task': function () {
			if (view.group) taskForm(null, { group: true });
		},
		'own-task': function () {
			taskForm(null, {});
		},
		members: membersBox,
		older: loadOlder,
		unreply: function () {
			view.reply = null;
			drawExtra();
		},
		find: function () {
			ask(t('people.find'), '<label>' + esc(t('people.find_what')) + '<input name="q" minlength="2" required></label>', async function (form) {
				var answer = await call('GET', '/groups/' + view.groupId + '/search?q=' + encodeURIComponent(form.q.value));
				if (!answer.ok) note(answer.error);
				else {
					view.found = answer.messages;
					drawMessages();
				}
				return answer.ok;
			}, null, t('people.find'));
		},
		unfind: function () {
			view.found = null;
			drawMessages(true);
		},
		'group-tasks': async function () {
			var answer = await call('GET', '/tasks?group=' + view.groupId);
			if (answer.ok) ask(t('people.tasks'), answer.tasks.map(taskHtml).join('') || '<p class="dim">' + esc(t('people.no_tasks')) + '</p>');
			else note(answer.error);
		},
		mute: async function () {
			await changeMembers('POST', '/mute', { muted: !view.group.muted });
		},
		rename: function () {
			ask(t('people.rename'), '<label>' + esc(t('people.group_name')) + '<input name="name" maxlength="60" required value="' + esc(view.group.name) + '"></label>', async function (form) {
				return (await act('PATCH', '/groups/' + view.groupId, { name: form.name.value })).ok;
			});
		},
		leave: function () {
			sure(t('people.leave_sure'), t('people.leave'), async function () {
				await act('DELETE', '/groups/' + view.groupId + '/members/' + view.state.me.id);
			});
		},
		'close-group': function () {
			sure(t('people.close_group_sure'), t('people.close_group'), async function () {
				await act('DELETE', '/groups/' + view.groupId);
			});
		},
		'new-group': newGroupBox,
		'group-ai': groupAiBox,
		'ai-settings': aiBox,
		'allow-notices': function () {
			Notification.requestPermission().then(function () {
				box.close();
			});
		},
		'sign-out': async function () {
			await call('POST', '/logout', {});
			signedOut();
		},
	};
	function onClick(event) {
		var hit = event.target.closest('button');
		if (!hit) return;
		var data = hit.dataset;
		var find = function (id) {
			return (view.found || view.messages).concat(view.messages).find(function (item) {
				return String(item.id) === id;
			});
		};
		if (data.do) DO[data.do]();
		else if (data.tab) {
			view.tab = data.tab;
			drawTab();
			if (view.state) loadTab();
		} else if (data.group) openGroup(data.group);
		else if (data.name) putName(data.name);
		else if (data.reply) {
			view.reply = find(data.reply);
			drawExtra();
			$('#text').focus();
		} else if (data.remove)
			sure(t('people.remove_sure'), t('people.remove'), async function () {
				await act('DELETE', '/groups/' + view.groupId + '/messages/' + data.remove);
			});
		else if (data.unfile) {
			view.files.splice(Number(data.unfile), 1);
			drawExtra();
		} else if (data.sub) taskForm(null, { parent: shownTasks[data.sub] });
		else if (data.edit) taskForm(shownTasks[data.edit], {});
		else if (data.cancel)
			sure(t('people.drop_sure'), t('people.drop'), async function () {
				await act('PATCH', '/tasks/' + data.cancel, { status: 'cancelled' });
			});
		else if (data.out) changeMembers('DELETE', '/members/' + data.out);
		else if (data.lead) changeMembers('POST', '/lead', { user_id: data.lead, lead: !!data.on });
		else if ('notice' in data) {
			box.close();
			view.tab = data.notice ? 'groups' : 'tasks';
			drawTab();
			if (data.notice) openGroup(data.notice);
			else loadTab();
		} else if (data.link)
			sure(t('people.reset_sure'), t('people.new_link'), function () {
				setTimeout(async function () {
					var made = await call('POST', '/users/' + data.link + '/link', {});
					if (made.ok) linkBox(made);
					else note(made.error);
					refresh(true);
				}, 0);
			});
		else if (data.lock) act('POST', '/users/' + data.lock + '/lock', { locked: !!data.on });
		else if (data.delete)
			sure(t('people.delete_sure'), t('people.delete'), async function () {
				await act('DELETE', '/users/' + data.delete);
			});
	}
	function onChange(event) {
		var data = event.target.dataset;
		if (data.status) setStatus(data.status, event.target.value);
		else if ('add' in data && event.target.value) changeMembers('POST', '/members', { user_id: event.target.value });
	}
	[app, box].forEach(function (root) {
		root.addEventListener('click', onClick);
		root.addEventListener('change', onChange);
	});
	// A closed window keeps nothing behind, neither an invitation link nor a typed password.
	box.addEventListener('close', function () {
		if (!box.open) box.innerHTML = '';
	});

	async function start() {
		if (start.done) return;
		start.done = true;
		if (location.hash === '#staff' && OWNER_SIDE) view.tab = 'staff';
		if (JOIN) return void drawJoin(JOIN[1]);
		if ((await call('GET', '/state')).ok) enter();
		else if (OWNER_SIDE) location.href = '/';
		else drawLogin();
	}
	if (window.NaotaI18n && NaotaI18n.ready()) start();
	else window.addEventListener('naota:i18n', start, { once: true });
})();
