// The box that edits a connected account. A saved key is never shown: an empty box keeps it.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { openDialog, showSecret } = root.ChannelDialog || require('./channel_dialog.js');
  const { createTokenForm } = root.ChannelTokenForm || require('./channel_token_form.js');
  const { identity, hasForm, keyRow, createChecker, str } = root.ChannelAccountParts || require('./channel_account_parts.js');
  const zalo = root.ChannelZalo || require('./channel_zalo.js');
  const { esc, same, patch } = kit;

  function openEdit(shared, acc) {
    const { k, ports, doc } = shared;
    const { t, T, btn } = k;
    const ch = (ports.channels() || []).find((c) => same(c.id, acc.channel)) || { id: acc.channel, nhan: acc.channel };
    const works = kit.gate();
    const bot = acc.kind === 'bot';
    const self = !!ch.khoa_tu_sinh;
    const own = !self && hasForm(ch);
    const again = ch.id === 'zalo_oa';
    const meta = acc.meta || {};
    const limits = ch.cai_dat_tk || [];
    const kept = (s) => str(meta[s.key] === undefined || meta[s.key] === null ? s.default : meta[s.key]);
    let form = null;
    let grant = null;
    let checker = null;

    function keyPart() {
      if (self) {
        return `<label>${T('ht.khoa_lb')}</label><div class="bot-hang"><code id="htKhoaDau">${esc(meta.key_prefix)}…</code>`
          + btn('s-btn-ghost', { text: t('ht.khoa_xoay'), attrs: 'id="htXoayKhoa"' }) + `</div><div class="bot-nhac">${T('ht.khoa_tran')}</div>`;
      }
      return (own ? '<div id="htFormTK"></div>' : `<label id="htTokenLabel" for="htToken">Token ${esc(ch.nhan)} ${T('cb.token_de_trong')}</label>${keyRow(k)}`
        + '<div id="htTokenNote" class="bot-nhac" role="status"></div>') + (again ? '<div id="htZoAgain"></div>' : '');
    }

    function limitRow(s) {
      const id = 'htCd_' + esc(s.key);
      return `<label for="${id}">${esc(s.nhan)}</label><input id="${id}" class="ht-cai-dat" type="number" data-k="${esc(s.key)}" min="${esc(s.min)}" max="${esc(s.max)}" value="${esc(kept(s))}">`;
    }

    // A saved brain that is gone from the list stays chosen, or saving would quietly change the owner.
    function brainPart() {
      const list = (ports.brains() || []).map((b) => [b.key, b.name]);
      if (acc.brain && !list.some(([key]) => same(key, acc.brain))) list.push([acc.brain, ports.brainName(acc.brain) || acc.brain]);
      return `<label for="htBrain">${T('ht.lb_brain_tk')}</label><select id="htBrain"><option value="">${T('ht.brain_chua_gan')}</option>`
        + list.map(([key, name]) => `<option value="${esc(key)}"${same(key, acc.brain) ? ' selected' : ''}>${esc(name)}</option>`).join('')
        + `</select><div class="bot-nhac">${T('ht.hint_brain_tk')}</div>`;
    }

    const box = openDialog(k, doc, {
      title: `${t('ht.sua_tk')} - ${acc.label || identity(acc) || acc.id}`,
      body: `<label for="htLabel">${T('ht.lb_nhan_tk')}</label><input id="htLabel" type="text" autocomplete="off" value="${esc(acc.label)}">`
        + keyPart() + limits.map(limitRow).join('')
        + (acc.bot_id ? `<div class="bot-nhac">${T('ht.tk_doi_token_bot', { bot: str(acc.bot_name) })}</div>` : '') + (bot ? brainPart() : ''),
      first: '#htLabel',
      before: bot ? btn('s-btn-ghost ht-xoa-tk', { text: t('ht.xoa_kenh') }) : '',
      actions: btn('s-btn hthoai-luu', { text: t('common.save') }),
      onClose() { if (form) form.dispose(); if (grant) grant.stop(); },
    });

    if (own) {
      form = createTokenForm(k, ports, {
        el: box.find('#htFormTK'), channel: ch, channels: ports.channels(), account: acc,
        goConnections() { box.close(); ports.openConnections(); },
      });
    } else if (!self) {
      checker = createChecker(k, box, { channel: () => ch, accountId: acc.id, intro: () => `${T('cb.dang_dung')} ${esc(identity(acc))}` });
    }
    if (again && !self) {
      const draw = (busy, note) => { if (box.isOpen()) patch(box.find('#htZoAgain'), zalo.grantHtml(k, { again: true, busy, note })); };
      grant = zalo.createGrant(k, ports, {
        accountId: acc.id,
        brain: str(acc.brain),
        credentials: () => (form ? form.key(true) : box.find('#htToken').value.trim()),
        label: () => box.find('#htLabel').value.trim(),
        draw,
        done() { box.close(); shared.refresh(); },
      });
      draw(false, '');
    }

    function collect() {
      const data = { label: box.find('#htLabel').value.trim() };
      const token = form ? form.key() : (checker ? box.find('#htToken').value.trim() : '');
      if (token) {
        data.token = token;
        if (checker && checker.username()) data.bot_username = checker.username();
        if (form && form.ack()) data.dup_ack = form.ack();
      }
      if (bot) data.brain = box.find('#htBrain').value;
      const settings = {};
      for (const s of limits) {
        const v = box.find(`.ht-cai-dat[data-k="${s.key}"]`).value;
        if (v !== '' && v !== kept(s)) settings[s.key] = Number(v);
      }
      if (Object.keys(settings).length) data.settings = JSON.stringify(settings);
      return data;
    }

    function save() {
      const problem = form ? form.problem() : '';
      if (problem) return ports.alert(problem);
      return works.run('save', async () => {
        const b = box.find('.hthoai-luu');
        b.disabled = true;
        let ok = false;
        try { await k.post(shared.path(acc.id, '/update'), collect()); ok = true; } catch (e) { shared.complain(e); }
        b.disabled = false;
        if (ok) { box.close(); await shared.refresh(); }
      });
    }

    // The old key dies at once, so this asks first.
    const rotate = () => works.run('rotate', async () => {
      if (!(await k.ask(t('ht.khoa_xn_xoay')))) return;
      const b = box.find('#htXoayKhoa');
      b.disabled = true;
      let r = null;
      try { r = await k.post(shared.path(acc.id, '/rotate-key')); } catch (e) { shared.complain(e); }
      b.disabled = false;
      if (!r) return;
      const head = r.account && r.account.meta && r.account.meta.key_prefix;
      if (head) box.find('#htKhoaDau').textContent = head + '…';
      showSecret(k, doc, r.secret);
      shared.refresh();
    });

    box.life.on(box.el, 'click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.classList.contains('hthoai-luu')) save();
      else if (b.classList.contains('ht-xoa-tk')) { box.close(); shared.remove(acc); } else if (b.id === 'htXoayKhoa') rotate();
      else if (b.id === 'htZoOauth') grant.start();
    });
    return box;
  }

  const api = { openEdit };
  root.ChannelAccountEdit = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
