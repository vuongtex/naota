// API map block of the account menu, for custom API connections only.
// Loads in Node without a page: nothing here touches `document` at load time.
(function (root) {
  'use strict';

  var KINDS = { openapi3: 'OpenAPI 3', swagger2: 'Swagger 2', postman: 'Postman' };
  var REASONS = { several: 'cs.api_map_auth_several', pack: 'cs.api_map_auth_pack', unsupported: 'cs.api_map_auth_unsupported' };
  var STATUS_URL = '/connect/api-map?id=';
  var REFRESH_URL = '/connect/api-map/refresh';

  function t(key, vars) { return root.t(key, vars); }

  // The status row holds only the text and the (i) button, so the text gets the whole width of a phone.
  // The explanation comes right after the row (plain text when the page has no NaotaInfo), then the button.
  function html(con) {
    if (!con || !con.api_gateway) return '';
    var info = root.NaotaInfo, shared = info && info.btn && info.body, text = t('cs.api_map_info');
    return '<div class="noi-apimap">' +
      '<div id="cmMap" class="mdon-ghi"></div>' + (shared ? info.btn(t('info.more')) : '') +
      '</div>' +
      (shared ? info.body(text) : '<div class="chuthich-than">' + text + '</div>') +
      '<button type="button" class="noi-bang-nut" data-m="apimap">' + root.ic('refresh-cw') + ' ' + t('cs.api_map_refresh') + '</button>';
  }

  // Second line: which machine gets the key, then how the key is sent or why that is unknown.
  function keyLine(s) {
    var parts = [];
    if (s.host) parts.push(t('cs.api_map_key_to', { host: s.host }));
    if (s.auth_owner) parts.push(t('cs.api_map_auth_owner'));
    else if (s.auth_style) parts.push(t(s.auth_applied ? 'cs.api_map_auth' : 'cs.api_map_auth_hint', { style: s.auth_style }));
    else if (Object.prototype.hasOwnProperty.call(REASONS, s.auth_reason)) parts.push(t(REASONS[s.auth_reason]));
    return parts.join(' · ');
  }

  function errorHtml(answer, deps) {
    return deps.WARN_ICON + ' ' + deps.esc((answer && answer.error) || t('app.err_cap'));
  }

  // Every string from the server was written by a stranger, so it goes through esc().
  function statusHtml(s, deps) {
    if (!s || s.ok === false) return errorHtml(s, deps);
    var top = s.exists && s.operations
      ? t('cs.api_map_count', { n: s.operations, kind: Object.prototype.hasOwnProperty.call(KINDS, s.kind) ? KINDS[s.kind] : s.kind, v: s.verified })
      : t('cs.api_map_none');
    return '<div>' + deps.esc(top) + '</div><div>' + deps.esc(keyLine(s)) + '</div>';
  }

  function getJson(url, deps) {
    if (deps.getJson) return deps.getJson(url);
    return root.fetch(url, { credentials: 'same-origin' }).then(function (r) { return r.json(); });
  }

  function wire(modal, c, deps) {
    var box = modal.querySelector('#cmMap');
    var button = modal.querySelector('[data-m="apimap"]');
    var note = modal.querySelector('#cmNote');
    if (!box) return;
    function say(html) { if (note) note.innerHTML = html; }

    Promise.resolve()
      .then(function () { return getJson(STATUS_URL + encodeURIComponent(c.id), deps); })
      .then(function (s) { box.innerHTML = statusHtml(s, deps); })
      .catch(function () { box.innerHTML = ''; });   // offline: stay quiet, no red text

    if (!button) return;
    button.addEventListener('click', function () {
      if (button.disabled) return;
      button.disabled = true;
      say(deps.esc(t('cs.api_map_refreshing')));
      return Promise.resolve()
        .then(function () { return deps.postJson(REFRESH_URL, { id: c.id }); })
        .then(function (r) {
          if (r && r.ok) { box.innerHTML = statusHtml(r, deps); say(''); }
          else say(errorHtml(r, deps));
        })
        .catch(function () { say(errorHtml(null, deps)); })
        .then(function () { button.disabled = false; });
    });
  }

  var api = { html: html, wire: wire };
  if (root) root.NaotaApiMap = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis.window || globalThis : null));
