// The dialog box used by the channel account screens, and the box that shows a new key once.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc } = kit;

  let serial = 0;
  const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled])';

  // o: {title, body, before, actions, sticky, first, onClose}; `first` picks what gets the focus (none there: the box itself); `before` and `actions` stand around Cancel. A sticky box closes only through its own button.
  function openDialog(k, doc, o) {
    const life = kit.scope();
    const opener = doc.activeElement;
    const over = doc.createElement('div');
    const id = 'htHop' + (++serial);
    let open = true;
    let pressedOutside = false;
    over.className = 'hthoai-hop2';
    over.innerHTML = `<div class="hthoai-phieu" role="dialog" aria-modal="true" aria-labelledby="${id}" tabindex="-1"><h3 id="${id}">${esc(o.title)}</h3>${o.body}`
      + `<div class="hthoai-phieu-lam">${o.before || ''}${o.sticky ? '' : k.btn('s-btn-ghost ht-close', { text: k.t('common.cancel') })}${o.actions || ''}</div></div>`;
    const sheet = over.firstElementChild;

    function close() {
      if (!open) return;
      open = false;
      life.dispose();
      for (const x of over.querySelectorAll('input')) x.value = ''; // no key stays behind in the page
      over.remove();
      if (opener && opener.isConnected && opener !== doc.body) opener.focus();
      if (o.onClose) o.onClose();
    }

    const onTop = () => { const all = doc.querySelectorAll('.hthoai-hop2'); return all[all.length - 1] === over; };

    // On the window, ahead of every other listener: only the top box may answer.
    life.on(doc.defaultView || doc, 'keydown', (e) => {
      if (!onTop() || kit.isComposing(e)) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        if (!o.sticky) close();
      } else if (e.key === 'Tab') {
        const all = [...sheet.querySelectorAll(FOCUSABLE)].filter((x) => !x.closest('[hidden]'));
        if (!all.length) return;
        const at = all.indexOf(doc.activeElement);
        const to = e.shiftKey ? (at <= 0 ? all.length - 1 : -1) : (at < 0 || at === all.length - 1 ? 0 : -1);
        if (to >= 0) { e.preventDefault(); all[to].focus(); }
      }
    }, true);
    life.on(over, 'mousedown', (e) => { pressedOutside = e.target === over; });
    life.on(over, 'click', (e) => {
      if (e.target === over) { if (pressedOutside && !o.sticky) close(); } else if (e.target.closest('.ht-close')) close();
    });

    doc.body.appendChild(over);
    // A box taller than the screen opens at its top: the focus must not scroll it.
    (sheet.querySelector(o.first || 'input:not([type="file"]),select') || sheet).focus({ preventScroll: true });
    return { el: sheet, life, close, isOpen: () => open, find: (sel) => sheet.querySelector(sel) };
  }

  // The server keeps no copy of this key: it is shown once and closes only by its own button.
  function showSecret(k, doc, secret) {
    const box = openDialog(k, doc, {
      title: k.t('ht.khoa_moi'),
      sticky: true,
      body: `<div class="bot-hang"><input id="htKhoa" type="text" readonly value="${esc(secret)}" aria-label="${k.T('ht.khoa_moi')}">`
        + k.btn('s-btn-ghost', { text: k.t('ht.khoa_chep'), attrs: 'id="htKhoaCopy"' }) + '</div>'
        + `<div class="bot-nhac bot-canh">${k.T('ht.khoa_mot_lan')}</div>`,
      actions: k.btn('s-btn ht-close', { text: k.t('ht.khoa_da_luu') }),
    });
    box.life.on(box.find('#htKhoaCopy'), 'click', async () => {
      const ok = await k.copy(secret);
      if (!box.isOpen()) return;
      box.find('#htKhoaCopy').textContent = k.t(ok ? 'ht.khoa_da_chep' : 'ht.khoa_chep_tay');
      if (!ok) { box.find('#htKhoa').focus(); box.find('#htKhoa').select(); }
    });
    return box;
  }

  const api = { openDialog, showSecret };
  root.ChannelDialog = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
