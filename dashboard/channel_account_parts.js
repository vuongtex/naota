// Pieces shared by the add box and the edit box of a channel account: the key row and its check.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { warn } = root.ChannelZalo || require('./channel_zalo.js');
  const { esc } = kit;

  const str = (v) => (v === null || v === undefined ? '' : String(v));
  const identity = (x) => (x.external_id ? str(x.tien_to_ten) + x.external_id : '');
  const hasForm = (ch) => !!(ch && ch.token_form && ch.token_form.fields && ch.token_form.fields.length);

  // Not a password box on purpose: the browser would offer the app's own password here.
  const keyRow = (k) => `<div id="hthoaiTokenHang" class="bot-hang"><input id="htToken" type="text" data-secret autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${k.T('cb.ph_token')}">`
    + k.btn('s-btn-ghost', { text: k.t('cb.kiem_tra'), attrs: 'id="htCheck"' }) + '</div>';

  // Checking a key: remembers which key the answer was about, and forgets answers that come late.
  // o: {channel(), intro() -> html, accountId}
  function createChecker(k, box, o) {
    const { t, T } = k;
    const field = box.find('#htToken');
    const note = box.find('#htTokenNote');
    const button = box.find('#htCheck');
    let seq = 0;
    let known = null; // {token, username}
    let fresh = true;

    function reset() {
      seq++;
      known = null;
      fresh = true;
      button.disabled = false;
      note.innerHTML = o.intro();
    }

    function answer(r, token) {
      const ch = o.channel();
      const name = box.find('#htLabel');
      known = { token, username: str(r.username) };
      if (!name.value.trim()) name.value = str(r.bot_name || r.username);
      return `<span class="hinh-on">${k.ic('check')}</span> ${T('cb.dung_bot')} <b>${esc(str(ch.tien_to_ten) + known.username)}</b>${r.bot_name ? ` (${esc(r.bot_name)})` : ''}`
        + (!o.accountId && ch.id === 'zalo' && r.vao_duoc_nhom === false
          ? `<br><span class="bot-canh">${T('cb.zalo_khong_nhom', { goi: r.account_type || t('cb.goi_co_ban') })}</span>` : '');
    }

    async function check() {
      const token = field.value.trim();
      const ch = o.channel();
      fresh = false;
      if (!token) { note.innerHTML = T('cb.dan_token'); field.focus(); return; }
      const mine = ++seq;
      button.disabled = true;
      note.innerHTML = T('cb.dang_hoi', { kenh: ch.nhan });
      let html;
      try {
        const r = await k.post('/channels/verify-token', { channel: ch.id, token, account_id: o.accountId || '' });
        if (mine === seq) html = answer(r, token);
      } catch (e) { html = warn(k.why(e)); }
      if (mine !== seq) return;
      button.disabled = false;
      note.innerHTML = html;
    }

    box.life.on(button, 'click', check);
    // What was said about the old key is no longer about this one.
    box.life.on(field, 'input', () => { if (!fresh) reset(); });
    reset();
    return { reset, username: () => (known && known.token === field.value.trim() ? known.username : '') };
  }

  const api = { identity, hasForm, keyRow, createChecker, str };
  root.ChannelAccountParts = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
