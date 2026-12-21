/* gate-brain.js: the Naota Gate card on the Connections page.
 *
 * An outside AI (claude.ai, ChatGPT) cannot tell Naota Gate which brain it means. Calls that named
 * no brain used to land in whichever brain had the latest chat, so personal notes could end up in
 * a secondary brain. This card offers a single select: the brain Gate falls back to in that case.
 * Its first entry, "Brain used last", keeps the old behaviour and is the default, so nothing moves
 * until the owner chooses. The rules are in server/gate_brain.py; here we only render the card
 * (GET /gate/brains) and store the choice (POST /gate/default-brain). Without the Naota Gate
 * package there is no card. The pure helpers are exported for the node tests.
 */
(function () {
	'use strict';

	var ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

	function escapeHtml(value) {
		var text = value === null || value === undefined ? '' : String(value);
		return text.replace(/[&<>"']/g, function (ch) {
			return ESCAPES[ch];
		});
	}

	// Entries for the select: "Brain used last" (empty value) first, then each brain under the name
	// the owner knows. If the saved brain has since been deleted it is still listed, selected and
	// flagged as gone, so the select never pretends a different choice is stored (the server then
	// falls back to the brain used last).
	function options(state, tr) {
		var data = state || {};
		var chosen = String(data['default'] || '');
		var entries = (data.brains || []).map(function (brain) {
			return {
				value: String(brain.folder),
				label: String(brain.name || brain.folder),
				selected: chosen !== '' && brain.folder === chosen,
			};
		});
		entries.unshift({ value: '', label: tr('gate.brain_last'), selected: chosen === '' });
		var matched = entries.some(function (entry) {
			return entry.selected;
		});
		if (chosen && !matched) {
			entries.push({
				value: chosen,
				label: tr('gate.brain_gone', { name: chosen }),
				selected: true,
			});
		}
		return entries;
	}

	function optionTag(entry) {
		var mark = entry.selected ? ' selected' : '';
		return (
			'<option value="' +
			escapeHtml(entry.value) +
			'"' +
			mark +
			'>' +
			escapeHtml(entry.label) +
			'</option>'
		);
	}

	function pageLink(page, helpers) {
		if (!page) return '';
		var hint = escapeHtml(helpers.tr('gate.open_page'));
		return [
			'<a class="cong2-mo" href="',
			escapeHtml(page),
			'" target="_blank" rel="noopener" aria-label="',
			hint,
			'" title="',
			hint,
			'">',
			helpers.ic('external-link'),
			'</a>',
		].join('');
	}

	// `helpers` = { tr, ic, infoBtn, infoBody } from the page, injected so node tests can render it.
	function cardHtml(state, helpers) {
		var tr = helpers.tr;
		var choices = options(state, tr).map(optionTag).join('');
		var head = [
			'<div class="nguon-dau"><span class="noi-hinh">',
			helpers.ic('log-in'),
			'</span><div class="nguon-tin2"><div class="nguon-ten">Naota Gate</div>',
			'<div class="nguon-tthai ke-clamp2">',
			escapeHtml(tr('gate.card_desc')),
			'</div></div>',
			pageLink(state && state.page, helpers),
			'</div>',
		].join('');
		var row = [
			'<div class="cong2-nao-hang"><span class="cong2-nao-nhan2"><label for="gateBrainSel">',
			escapeHtml(tr('gate.brain_label')),
			'</label>',
			helpers.infoBtn(),
			'</span><select id="gateBrainSel" class="nhap-o gate-brain-sel" data-gate-brain>',
			choices,
			'</select></div>',
		].join('');
		return (
			'<div class="nguon-the3 noi-the3 cong2-the3">' +
			head +
			row +
			helpers.infoBody(escapeHtml(tr('gate.brain_info'))) +
			'<div class="khoa-tin gate-brain-msg" role="status" aria-live="polite" data-gate-msg></div></div>'
		);
	}

	var exported = { options: options, cardHtml: cardHtml };
	if (typeof module !== 'undefined' && module.exports) module.exports = exported;
	if (typeof document === 'undefined') return;

	function translate(key, vars) {
		return window.t ? window.t(key, vars) : key;
	}

	var pageHelpers = {
		tr: translate,
		ic: function (name) {
			return typeof window.ic === 'function' ? window.ic(name) : '';
		},
		infoBtn: function () {
			return window.NaotaInfo ? window.NaotaInfo.btn(translate('info.more')) : '';
		},
		infoBody: function (html) {
			if (window.NaotaInfo) return window.NaotaInfo.body(html);
			return '<div class="chuthich-than">' + html + '</div>';
		},
	};

	var container = null;
	var noticeTimer = 0;
	var NOTICE_MS = 2500;

	function showNotice(box, text, good) {
		if (!box) return;
		box.className = good ? 'khoa-tin gate-brain-msg ok' : 'khoa-tin gate-brain-msg';
		box.textContent = text;
	}

	function saveChoice(brain) {
		var request = {
			method: 'POST',
			credentials: 'same-origin',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ brain: brain }),
		};
		var failed = { ok: false };
		return fetch('/gate/default-brain', request)
			.then(function (res) {
				return res.json().catch(function () {
					return failed;
				});
			})
			.catch(function () {
				return failed;
			});
	}

	function render(state) {
		// Nothing to configure without the Naota Gate package (the Store installs it): no card.
		if (!state || !state.ok || !state.installed) {
			container.innerHTML = '';
			return;
		}
		container.innerHTML = cardHtml(state, pageHelpers);
		var select = container.querySelector('[data-gate-brain]');
		var notice = container.querySelector('[data-gate-msg]');
		if (!select) return;
		var stored = select.value;
		// Takes effect on change, like a checkbox; no Save button (docs/dev/design-style.md, section 6).
		select.onchange = function () {
			var wanted = select.value;
			select.disabled = true;
			saveChoice(wanted).then(function (reply) {
				select.disabled = false;
				clearTimeout(noticeTimer);
				if (!(reply && reply.ok)) {
					// Errors stay visible until the next change.
					select.value = stored;
					showNotice(notice, (reply && reply.error) || translate('gate.err_save'), false);
					return;
				}
				stored = wanted;
				showNotice(notice, translate('gate.saved'), true);
				// Only a confirmation, so it may fade once read.
				noticeTimer = setTimeout(function () {
					if (notice) notice.textContent = '';
				}, NOTICE_MS);
			});
		};
	}

	function refresh() {
		if (!container) return;
		var target = container;
		fetch('/gate/brains', { credentials: 'same-origin' })
			.then(function (res) {
				return res.json();
			})
			.then(function (state) {
				if (container === target) render(state);
			})
			.catch(function () {
				if (container === target) target.innerHTML = '';
			});
	}

	window.NaotaGateBrain = {
		mount: function (el) {
			container = el || null;
			if (container) refresh();
		},
	};
})();
