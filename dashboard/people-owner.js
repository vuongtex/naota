/* The way from the dashboard to staff accounts (/people).

   A card on the Account page is the one place an owner without staff sees. Once somebody was invited, the Teams page
   shows a button too. Everything else lives on /people (people.js). */
(function () {
	'use strict';

	function esc(value) {
		return String(value).replace(/[&<>"']/g, function (ch) {
			return '&#' + ch.charCodeAt(0) + ';';
		});
	}
	function card(slot) {
		if (!slot) return;
		slot.innerHTML =
			'<div class="khungtrang-phan"><h3>' + esc(window.t('people.staff')) + '</h3><div class="theg" style="max-width:560px"><div class="theg-phu">' +
			esc(window.t('people.card')) + '</div><button type="button" class="gcard-btn">' + esc(window.t('people.invite_head')) + '</button></div></div>';
		slot.querySelector('button').onclick = function () {
			location.href = '/people#staff';
		};
	}
	async function strip(slot) {
		if (!slot) return;
		try {
			var response = await fetch('/people/api/users');
			var answer = response.ok ? await response.json() : {};
			if (!(answer.users || []).length || !slot.isConnected) return;
		} catch (offline) {
			return;
		}
		slot.innerHTML = '<button type="button" class="kgian-nut">' + esc(window.t('people.groups_with_people')) + '</button>';
		slot.hidden = false;
		slot.querySelector('button').onclick = function () {
			location.href = '/people';
		};
	}
	window.NaotaPeople = { card: card, strip: strip };
})();
