// The box that connects a new account. It is the only one in the app; the bot form opens it too.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { openDialog, showSecret } = root.ChannelDialog || require('./channel_dialog.js');
  const { createTokenForm } = root.ChannelTokenForm || require('./channel_token_form.js');
  const { hasForm, keyRow, createChecker, str } = root.ChannelAccountParts || require('./channel_account_parts.js');
  const zalo = root.ChannelZalo || require('./channel_zalo.js');
  const { esc, same, patch } = kit;

  const ASK_MS = 400;

  // shared: {k, ports, doc, refresh(), complain(e), path(id, rest), remove(account)}
  function openAdd(shared, onDone) {
    const { k, ports, doc } = shared;
    const { t, T, btn } = k;
    const channels = ports.channels() || [];
    const bots = channels.filter((c) => c.kind === 'bot');
    const others = channels.filter((c) => c.kind !== 'bot');
    const works = kit.gate();
    let ch = null;
    let form = null;
    let saved = false; // then the caller is told after the list was read again, not on closing
    let told = false;
    let hook = null; // what the server said about the webhook of this channel
    let hookSeq = 0;
    let later = null;
    let site = null;
    let grant = null;
    let grantNow = null;

    const tell = (account) => { if (!told) { told = true; if (onDone) onDone(account || null); } };

    const row = (c) => `<button type="button" class="bot-kenh-o5" data-k="${esc(c.id)}" aria-pressed="false"><span class="bot-kenh-logo">${ports.channelLogo(c, 26)}</span>`
      + `<b>${esc(c.nhan)}</b><small>${esc(c.tom_tat)}</small></button>`;
    const other = (c) => `<div class="hthoai-nguon"><span class="hthoai-nguon-hinh">${ports.channelLogo(c, 18)}</span><span class="hthoai-nguon-chu"><strong>${esc(c.nhan)}</strong>`
      + `<small>${esc(c.tom_tat)} ${T(c.kind === 'account' ? 'ht.kenh_noi_o_ket_noi' : 'ht.kenh_sap_co')}</small></span>`
      + (c.kind === 'account' ? btn('s-btn-ghost ht-di-ket-noi', { text: t('ht.mo_ket_noi') }) : '') + '</div>';

    const box = openDialog(k, doc, {
      title: t('ht.them_tk'),
      first: '.bot-kenh-o5', // the first channel is the chosen one
      body: `<label>${T('ht.lb_loai_kenh')}</label>` + (bots.length ? `<div class="bot-kenh">${bots.map(row).join('')}</div>` : '')
        + (others.length ? `<div class="hthoai-kenh-khac">${others.map(other).join('')}</div>` : '')
        + '<div id="htCardHint" class="bot-nhac hthoai-the3-nhac" hidden></div><div id="hthoaiTokenPart"><label id="htTokenLabel" for="htToken"></label>'
        + `<div id="htFormTK" hidden></div>${keyRow(k)}<div id="htTokenNote" class="bot-nhac" role="status"></div>`
        + `<div id="htWebhook" class="bot-nhac ht-webhook" hidden></div><label for="htLabel">${T('ht.lb_nhan_tk')}</label><input id="htLabel" type="text" autocomplete="off"></div>`,
      actions: btn('s-btn hthoai-luu', { text: t('common.save') }),
      onClose() { drop(); if (!saved) tell(null); },
    });
    const at = (id) => box.find('#' + id);
    const saveButton = box.find('.hthoai-luu');

    function drop() {
      if (form) form.dispose();
      if (grant) grant.stop();
      if (later) later();
      form = null;
      grant = null;
      later = null;
      hookSeq++;
    }

    const checker = createChecker(k, box, {
      channel: () => ch,
      intro: () => (ch ? esc(ch.lay_token) + (ch.khoa_tu_sinh ? '' : ' ' + T('cb.token_rieng')) : ''),
    });

    function toConnections(channelId) {
      box.close();
      if (channelId === undefined) ports.openConnections(); else ports.openConnectionForm(channelId);
    }

    // ---- another channel: everything below the list changes with it ----
    function choose(next) {
      drop();
      ch = next;
      hook = null;
      site = { text: '', file: '', err: '', busy: false };
      grantNow = { busy: false, note: '' };
      at('htToken').value = '';
      checker.reset();
      for (const b of box.el.querySelectorAll('.bot-kenh-o5')) {
        const on = !!ch && same(b.getAttribute('data-k'), ch.id);
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      }
      const own = hasForm(ch);
      const away = !!(ch && ch.the_ket_noi);
      const label = at('htTokenLabel');
      const old = box.find('[data-hint]');
      if (old) old.remove();
      at('hthoaiTokenPart').hidden = away;
      saveButton.hidden = away;
      at('htCardHint').hidden = !away;
      at('htCardHint').innerHTML = away ? `${T('ht.the_ket_noi', { kenh: ch.nhan })} ` + btn('s-btn hthoai-mo4-the', { text: t('ht.mo_the', { kenh: ch.nhan }) }) : '';
      at('hthoaiTokenHang').hidden = !ch || own || !!ch.khoa_tu_sinh;
      at('htTokenNote').hidden = !ch || own;
      at('htFormTK').hidden = !own;
      at('htFormTK').textContent = '';
      at('htWebhook').hidden = true;
      at('htWebhook').textContent = '';
      at('htLabel').placeholder = ch ? t(ch.khoa_tu_sinh ? 'ht.ph_nhan_api' : 'ht.ph_nhan_tk') : '';
      if (!ch) { label.innerHTML = T('ht.khong_kenh_token'); return; }
      if (ch.khoa_tu_sinh) label.innerHTML = T('ht.khoa_lb');
      else {
        const guide = kit.safeUrl(ports.guideUrl && ports.guideUrl(ch));
        label.innerHTML = `Token ${esc(ch.nhan)}` + (guide ? ` · <a class="ht-guide" href="${esc(guide)}" target="_blank" rel="noopener">${T('ht.huong_dan')} ↗</a>` : '');
      }
      if (away) return;
      if (own) {
        const hint = k.info('key-' + ch.id, `${str(ch.lay_token)} ${t('cb.token_rieng')}`);
        label.insertAdjacentHTML('beforeend', ' ' + hint.button);
        label.insertAdjacentHTML('afterend', hint.panel);
        label.nextElementSibling.setAttribute('data-hint', '1');
        form = createTokenForm(k, ports, {
          el: at('htFormTK'), channel: ch, channels, account: null,
          onParams() { if (later) later(); later = box.life.after(ASK_MS, askHook); },
          goConnections: () => toConnections(),
        });
      }
      if (ch.webhook) askHook();
    }

    // ---- webhook address, for channels that call us ----
    async function askHook() {
      if (!ch || !ch.webhook || ch.the_ket_noi) return;
      const mine = ++hookSeq;
      const q = new URLSearchParams({ channel: ch.id, config_only: '1' });
      for (const [name, key] of Object.entries((ch.token_form && ch.token_form.webhook_params) || {})) {
        const v = form ? form.value(key) : '';
        if (v) q.set(name, v);
      }
      let got;
      try { got = await ports.api('/channels/webhook-info?' + q); } catch (e) { got = { failed: k.why(e) }; }
      if (mine !== hookSeq || !box.isOpen()) return;
      hook = got;
      const [code] = got.site_codes || [];
      if (code && !site.file) site.file = `/zalo_verifier${code}.html`;
      if (got.oauth_redirect && !grant) {
        grant = zalo.createGrant(k, ports, {
          needKey: true,
          brain: ports.brain(),
          credentials: () => (form ? form.key(true) : at('htToken').value.trim()),
          label: () => at('htLabel').value.trim(),
          draw(busy, note) { grantNow = { busy, note }; drawHook(); },
          done: (account) => finish({ account }),
        });
      }
      drawHook();
    }

    function drawHook() {
      if (!box.isOpen() || !hook) return;
      const line = (name, v) => `<div><b>${esc(name)}</b> <code>${esc(v)}</code></div>`;
      const el = at('htWebhook');
      el.hidden = false;
      if (hook.failed) { patch(el, zalo.warn(hook.failed)); return; }
      patch(el, line(t('ht.wh_url'), hook.webhook_url) + (hook.verify_token ? line(t('ht.wh_token'), hook.verify_token) : '')
        + (hook.extra || []).map((x) => line(x.label, x.value)).join('')
        + (hook.https ? '' : `<div>${zalo.warn(t(hook.site_verify ? 'ht.zo_can_https' : 'ht.wh_can_https'))}</div>`)
        + (hook.warning ? `<div>${zalo.warn(hook.warning)}</div>` : '')
        + (hook.site_verify ? zalo.siteHtml(k, site) : '')
        + (hook.oauth_redirect ? zalo.grantHtml(k, { redirect: hook.oauth_redirect, ...grantNow }) : ''));
    }

    // ---- saving ----
    async function finish(r) {
      saved = true;
      box.close();
      if (r.secret) showSecret(k, doc, r.secret); // first of all: it exists nowhere else
      await shared.refresh();
      const id = (r.account && r.account.id) || r.id;
      tell(r.account || (ports.accounts() || []).find((a) => same(a.id, id)) || (id ? { id } : null));
    }

    function save() {
      if (!ch) return ports.alert(t('ht.khong_kenh_token'));
      const problem = form ? form.problem() : '';
      if (problem) return ports.alert(problem);
      const token = form ? form.key() : (ch.khoa_tu_sinh ? '' : at('htToken').value.trim());
      if (!token && !ch.khoa_tu_sinh) return ports.alert(`${t('cb.dan_token_kenh', { kenh: ch.nhan })}\n\n${str(ch.lay_token)}`);
      const data = { channel: ch.id, token, label: at('htLabel').value.trim(), brain: ports.brain() };
      const username = form ? '' : checker.username();
      if (username) data.bot_username = username;
      if (form && form.ack()) data.dup_ack = form.ack();
      return works.run('save', async () => {
        saveButton.disabled = true;
        let r = null;
        try { r = await k.post('/channels/accounts', data); } catch (e) { shared.complain(e); }
        saveButton.disabled = false;
        if (r) await finish(r);
      });
    }

    box.life.on(box.el, 'click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      const is = (c) => b.classList.contains(c);
      if (is('bot-kenh-o5')) {
        const id = b.getAttribute('data-k');
        if (!same(id, ch.id)) choose(bots.find((c) => same(c.id, id)));
      } else if (is('ht-di-ket-noi')) toConnections();
      else if (is('hthoai-mo4-the')) toConnections(ch.id);
      else if (is('hthoai-luu')) save();
      else if (b.id === 'htZoSiteLuu') zalo.saveSite(k, ports, site, drawHook);
      else if (b.id === 'htZoOauth') grant.start();
    });
    box.life.on(box.el, 'input', (e) => { if (e.target.id === 'htZoSite') site.text = e.target.value; });
    choose(bots[0] || null);
    return box;
  }

  const api = { openAdd };
  root.ChannelAccountAdd = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
