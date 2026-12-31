/* private-keys.js: the private key box above the chat input, and the "Private keys" card on the
 * Connections page.
 *
 * When Naota needs a key it opens the box in that chat (frame `private_key`, or GET /private-keys
 * after a reload). The value goes straight to POST /private-keys/save and never into the chat; then
 * the page sends one ordinary message so Naota goes on. Rules: server/private_keys.py. The markup
 * helpers are exported for the node tests.
 */
(function () {
	'use strict';

	var ENTITY = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	function safe(value) {
		return String(value === null || value === undefined ? '' : value).replace(/[&<>"']/g, function (c) {
			return ENTITY[c];
		});
	}

	// One input per field. `off` keeps browsers and password managers from offering to save it.
	function inputHtml(field, tr) {
		var label = field.label || tr('pk.field');
		var attrs =
			' data-pk-field="' + safe(field.key) + '" class="nhap-o' + (field.secret ? ' pk-secret' : '') + '"' +
			' placeholder="' + safe(label) + '" aria-label="' + safe(label) + '"' +
			' autocomplete="off" autocapitalize="off" spellcheck="false" data-1p-ignore data-lpignore="true"';
		return field.multiline ? '<textarea rows="3"' + attrs + '></textarea>' : '<input type="text"' + attrs + '>';
	}

	function fieldsOf(item) {
		return item.fields && item.fields.length ? item.fields : [{ key: 'value', label: '', secret: true }];
	}

	function boxHtml(request, h) {
		if (!request) return '';
		var tr = h.tr;
		var title = request.connector
			? tr('pk.box_conn', { name: request.connector_name })
			: tr(request.have ? 'pk.box_more' : 'pk.box_title', { name: request.name });
		var lines = [];
		if (request.purpose) lines.push(safe(request.purpose));
		if (request.hosts && request.hosts.length && !request.connector) {
			lines.push(safe(tr('pk.hosts', { hosts: request.hosts.join(', ') })));
		}
		if (request.programs && !request.connector) lines.push(safe(tr('pk.programs')));
		var inputs = request.have ? '' : fieldsOf(request).map(function (f) { return inputHtml(f, tr); }).join('');
		return (
			'<form class="pk-form" data-pk-form>' +
			'<div class="pk-head">' + h.ic('key-round') + '<b>' + safe(title) + '</b>' + h.infoBtn() + '</div>' +
			h.infoBody(safe(tr('pk.info'))) +
			lines.map(function (line) { return '<div class="pk-line">' + line + '</div>'; }).join('') +
			inputs +
			'<div class="pk-acts"><button type="submit" class="s-btn">' +
			safe(tr(request.have ? 'pk.allow' : 'pk.save')) + '</button>' +
			'<button type="button" class="s-btn-ghost" data-pk-close>' + safe(tr('pk.later')) + '</button></div>' +
			'<div class="khoa-tin" role="status" aria-live="polite" data-pk-msg></div></form>'
		);
	}

	function rowHtml(item, open, h) {
		var tr = h.tr;
		var where = item.connection
			? tr('pk.in_conn', { name: item.connection })
			: item.hosts.length ? tr('pk.hosts', { hosts: item.hosts.join(', ') }) : '';
		var html =
			'<div class="pk-row" data-pk-name="' + safe(item.name) + '"><div class="pk-who"><b>' + safe(item.name) + '</b>' +
			(where ? '<span class="pk-line">' + safe(where) + '</span>' : '') +
			(item.leaked ? '<span class="khoa-tin">' + safe(tr('pk.leaked', { file: item.leaked })) + '</span>' : '') +
			'</div><div class="pk-acts"><button type="button" class="s-btn-ghost" data-pk-replace>' +
			safe(tr('pk.replace')) + '</button><button type="button" class="s-btn-ghost" data-pk-delete>' +
			safe(tr('pk.delete')) + '</button></div></div>';
		if (!open) return html;
		return (
			html + '<form class="pk-form" data-pk-new="' + safe(item.name) + '">' +
			fieldsOf(item).map(function (f) { return inputHtml(f, tr); }).join('') +
			'<div class="pk-acts"><button type="submit" class="s-btn">' + safe(tr('pk.save')) + '</button></div>' +
			'<div class="khoa-tin" role="status" aria-live="polite" data-pk-msg></div></form>'
		);
	}

	// No key saved yet: no card.
	function cardHtml(keys, openName, h) {
		if (!keys || !keys.length) return '';
		return (
			'<div class="nguon-the3 noi-the3 pk-card"><div class="nguon-dau"><span class="noi-hinh">' + h.ic('key-round') +
			'</span><div class="nguon-tin2"><div class="nguon-ten">' + safe(h.tr('pk.card')) + '</div>' +
			'<div class="nguon-tthai ke-clamp2">' + safe(h.tr('pk.card_desc')) + '</div></div></div>' +
			keys.map(function (item) { return rowHtml(item, item.name === openName, h); }).join('') +
			'</div>'
		);
	}

	if (typeof module !== 'undefined' && module.exports) {
		module.exports = { boxHtml: boxHtml, cardHtml: cardHtml };
	}
	if (typeof document === 'undefined') return;

	function tr(key, vars) {
		return window.t ? window.t(key, vars) : key;
	}
	var helpers = {
		tr: tr,
		ic: function (name) { return typeof window.ic === 'function' ? window.ic(name) : ''; },
		infoBtn: function () { return window.NaotaInfo ? window.NaotaInfo.btn(tr('info.more')) : ''; },
		infoBody: function (html) { return window.NaotaInfo ? window.NaotaInfo.body(html) : ''; },
	};

	function send(path, body) {
		return fetch(path, {
			method: 'POST',
			credentials: 'same-origin',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		})
			.then(function (res) { return res.json(); })
			.catch(function () { return { ok: false, error: tr('brw.net_error') }; });
	}
	function load(sid) {
		return fetch('/private-keys?session_id=' + encodeURIComponent(sid || ''), { credentials: 'same-origin' })
			.then(function (res) { return res.ok ? res.json() : {}; })
			.catch(function () { return {}; });
	}

	function valuesIn(form) {
		var out = {};
		form.querySelectorAll('[data-pk-field]').forEach(function (el) {
			out[el.getAttribute('data-pk-field')] = el.value;
		});
		return out;
	}
	function submitting(form, path, body, done) {
		var button = form.querySelector('[type=submit]');
		button.disabled = true;
		send(path, body).then(function (answer) {
			button.disabled = false;
			if (answer.ok) return done(answer);
			form.querySelector('[data-pk-msg]').textContent = answer.error || tr('brw.net_error');
		});
	}

	/* ---- the box above the chat input ---- */

	var requests = {}; // chat id -> the box open in it
	var drawn = '';

	function chatNow() {
		try {
			return (window.NaotaSessions && window.NaotaSessions.current()) || '';
		} catch (err) {
			return '';
		}
	}

	function drawBox() {
		var host = document.getElementById('keyBox');
		if (!host) return;
		var request = requests[chatNow()] || null;
		var mark = request ? request.id : '';
		if (mark === drawn) return; // the same box: keep what is being typed
		drawn = mark;
		host.innerHTML = boxHtml(request, helpers);
		host.hidden = !request;
		if (!request) return;
		var form = host.querySelector('[data-pk-form]');
		form.onsubmit = function (ev) {
			ev.preventDefault();
			var body = { session_id: request.session_id, id: request.id, fields: valuesIn(form) };
			submitting(form, '/private-keys/save', body, function () {
				delete requests[request.session_id];
				drawBox();
				if (chatNow() === request.session_id && typeof window.NaotaSend === 'function') {
					window.NaotaSend(tr('pk.saved_msg', { name: request.name }));
				}
			});
		};
		host.querySelector('[data-pk-close]').onclick = function () {
			delete requests[request.session_id];
			drawBox();
			send('/private-keys/action', { action: 'close', session_id: request.session_id });
		};
		var first = host.querySelector('[data-pk-field]');
		if (first) first.focus({ preventScroll: true });
	}

	window.addEventListener('naota:private-key', function (ev) {
		var pkt = ev.detail || {};
		if (pkt.request) requests[pkt.session_id] = pkt.request;
		else delete requests[pkt.session_id];
		drawBox();
	});

	// A reload or another device: ask the server once for each chat that gets opened.
	var asked = {};
	function chatChanged() {
		var sid = chatNow();
		drawBox();
		if (!sid || asked[sid]) return;
		asked[sid] = true;
		load(sid).then(function (state) {
			if (state.request && !requests[sid]) {
				requests[sid] = state.request;
				drawBox();
			}
		});
	}
	window.addEventListener('naota:sessions-changed', chatChanged);
	window.addEventListener('naota:i18n', function () {
		drawn = '';
		drawBox();
		drawCard();
	});

	/* ---- the card on the Connections page ---- */

	var card = null;
	var keys = [];
	var openName = '';

	function refreshCard() {
		return load('').then(function (state) {
			keys = state.keys || [];
			drawCard();
		});
	}
	function drawCard() {
		if (!card) return;
		card.innerHTML = cardHtml(keys, openName, helpers);
		card.querySelectorAll('[data-pk-name]').forEach(function (row) {
			var name = row.getAttribute('data-pk-name');
			var item = keys.filter(function (one) { return one.name === name; })[0];
			row.querySelector('[data-pk-replace]').onclick = function () {
				openName = openName === name ? '' : name;
				drawCard();
				var first = card.querySelector('[data-pk-field]');
				if (first) first.focus();
			};
			row.querySelector('[data-pk-delete]').onclick = function () {
				var question = tr('pk.delete_ask', { name: name });
				if (item.connection) question += ' ' + tr('pk.delete_conn', { name: item.connection });
				if (!window.confirm(question)) return;
				send('/private-keys/action', { action: 'delete', name: name }).then(refreshCard);
			};
		});
		var form = card.querySelector('[data-pk-new]');
		if (!form) return;
		form.onsubmit = function (ev) {
			ev.preventDefault();
			var body = { action: 'replace', name: openName, fields: valuesIn(form) };
			submitting(form, '/private-keys/action', body, function () {
				openName = '';
				refreshCard();
			});
		};
	}

	window.NaotaPrivateKeys = {
		mount: function (el) {
			card = el;
			openName = '';
			if (el) refreshCard();
		},
	};
	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chatChanged);
	else chatChanged();
})();
