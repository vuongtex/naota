// Channel accounts: the card of one account, and what can be done to it. Lists and boxes borrow from here.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { openAdd } = root.ChannelAccountAdd || require('./channel_account_add.js');
  const { openEdit } = root.ChannelAccountEdit || require('./channel_account_edit.js');
  const { identity } = root.ChannelAccountParts || require('./channel_account_parts.js');
  const { esc, same } = kit;

  const ERR_SHOWN = 200;
  const STATES = {
    running: ['ht.tk_dang_chay', 'ok'], starting: ['ht.tk_khoi_dong', 'wait'], error: ['ht.tk_loi', 'err'],
    off: ['ht.tk_tat', 'off'], chua_gan: ['ht.tk_chua_gan', 'off'],
  };
  const CAN = [['nhom', 'users', 'ht.nl_nhom'], ['gui_file', 'paperclip', 'ht.nl_file'], ['tra_loi_tu_naota', 'send', 'ht.nl_tra_loi']];
  const COLOR = /^(#[0-9a-f]{3,8}|[a-z]{3,30}|(rgb|hsl)a?\([\d\s.,%/]+\))$/i;

  function createChannelAccounts(ports) {
    const k = kit.create(ports);
    const { t, T, ic, btn } = k;
    const works = kit.gate();
    const doc = () => ports.document || root.document;
    const path = (id, rest) => '/channels/accounts/' + encodeURIComponent(id) + rest;
    const channelOf = (acc) => (ports.channels() || []).find((c) => same(c.id, acc.channel)) || { id: acc.channel, nhan: acc.channel };
    const nameOf = (acc) => acc.label || identity(acc) || String(acc.id);
    const brainName = (key) => (key ? ports.brainName(key) || String(key) : '');

    // The tab that is open redraws even when reading the list again failed.
    async function refresh() {
      try { await ports.reload({ quiet: true }); } catch (_) { /* the next read will tell */ }
      ports.changed();
    }
    const complain = (e) => ports.alert(t('ht.loi_doi') + ' ' + k.why(e));
    const shared = () => ({ k, ports, doc: doc(), refresh, complain, path, remove });

    // ---- card ----
    function botLine(acc) {
      if (acc.bot_id) {
        const icon = acc.bot_icon && (!ports.hasIcon || ports.hasIcon(acc.bot_icon)) ? acc.bot_icon : 'headset';
        return `<span>${ic(icon) || ic('headset')} ${T('ht.tk_bot_truc')} <b>${esc(acc.bot_name)}</b>`
          + (acc.bot_enabled === false || acc.bot_enabled === 0 ? ` <span class="hthoai-canh">(${T('ht.bot_tat')})</span>` : '') + '</span>';
      }
      return acc.kind === 'bot' ? `<span class="hthoai-canh">${ic('triangle-alert')} ${T('ht.tk_chua_bot')}</span>`
        : `<span>${ic('user-round')} ${T('ht.tk_cua_ban')}</span>`;
    }

    function brainLine(acc) {
      if (acc.kind !== 'bot') return '';
      let words = '';
      if (!acc.brain) words = T('ht.tk_chua_brain');
      else if (acc.bot_id && acc.bot_brain && !same(acc.bot_brain, acc.brain)) words = T('ht.tk_bot_brain_khac', { brain: brainName(acc.bot_brain) });
      else if (ports.allBrains() || !same(acc.brain, ports.brain())) words = T('ht.o_brain', { brain: brainName(acc.brain) });
      return words ? ` <span class="hthoai-nhe">${ic('brain')} ${words}</span>` : '';
    }

    function buttons(acc) {
      const personal = acc.kind !== 'bot';
      const can = acc.nang_luc || {};
      const b = (name, key, icon) => btn('s-btn-ghost ht-acc-' + name, { icon, text: t(key) });
      return (personal ? `<label class="hthoai-cong4"><input type="checkbox" class="ht-watch"${acc.watch ? ' checked' : ''}> <span>${T('ht.ghi_hoi_thoai')}</span></label>` : '')
        + (personal && can.nhap_lich_su ? b('nhap-cu', 'ht.nhap_cu', 'history') : '')
        + b('inbox', 'ht.tab_inbox', 'messages-square')
        + (acc.bot_id ? '' : b('tao-bot', 'ht.tk_tao_bot', 'headset'))
        + (acc.sua_duoc ? b('sua', 'common.edit') : '')
        + (personal ? b('ket-noi', 'ht.mo_ket_noi', 'plug') : b('xoa', 'common.delete'));
    }

    function cardHtml(acc) {
      const ch = channelOf(acc);
      const [words, tone] = STATES[acc.state] || STATES.off;
      const err = acc.loi ? String(acc.loi) : '';
      const who = identity(acc);
      const can = CAN.filter(([key]) => (acc.nang_luc || {})[key]);
      const color = COLOR.test(String(acc.mau || '').trim()) ? String(acc.mau).trim() : 'var(--accent)';
      return `<div class="hthoai-tk-dau"><span class="hthoai-tk-logo" style="--kenh:${esc(color)}">${ports.channelLogo(ch, 22)}</span>`
        + `<span class="hthoai-tk-tde"><strong title="${esc(nameOf(acc))}">${esc(nameOf(acc))}</strong><small>${esc(ch.nhan)}${who ? ' · ' + esc(who) : ''}</small></span>`
        + `<span class="bot-cham ${tone}" title="${esc(err || t(words))}"></span><span class="bot-trthai">${T(words)}</span></div>`
        + `<div class="hthoai-tk-phu">${botLine(acc)}${brainLine(acc)}</div>`
        + `<div class="hthoai-tk-phu"><span>${ic('messages-square')} ${T('ht.n_hoi_thoai', { count: acc.so_hoi_thoai || 0 })}`
        + (acc.chua_doc ? ` · <b>${T('ht.n_chua_doc', { count: acc.chua_doc })}</b>` : '') + '</span>'
        + (acc.lan_cuoi ? ` <span>${T('ht.doc_luc', { luc: k.time(acc.lan_cuoi) })}</span>` : '') + '</div>'
        + (can.length ? `<div class="hthoai-tk-nl">${can.map(([, icon, key]) => `<span>${ic(icon)} ${T(key)}</span>`).join('')}</div>` : '')
        + (err ? `<div class="hthoai-tk-loi3" title="${esc(err)}">${ic('triangle-alert')} <span>${esc(err.slice(0, ERR_SHOWN))}</span></div>` : '')
        + `<div class="hthoai-tk-lam">${buttons(acc)}</div>`;
    }

    async function makeBot(acc) {
      const d = doc();
      await ports.openBotTab(); // does nothing when that tab is already open
      k.emit(d, 'naota:chatbot-new', { account_id: acc.id });
    }

    async function watch(acc, box) {
      const on = box.checked;
      box.disabled = true;
      try { await k.post(path(acc.id, '/watch'), { on: on ? '1' : '0', channel: acc.channel }); } catch (e) {
        box.checked = !on;
        complain(e);
      }
      box.disabled = false;
      await refresh();
    }

    function card(acc) {
      const el = doc().createElement('div');
      el.className = 'hthoai-tk';
      el.setAttribute('data-id', acc.id);
      el.innerHTML = cardHtml(acc);
      el.addEventListener('change', (e) => { if (e.target.classList.contains('ht-watch')) watch(acc, e.target); });
      el.addEventListener('click', (e) => {
        const b = e.target.closest('button');
        if (!b) return;
        const is = (c) => b.classList.contains('ht-acc-' + c);
        if (is('nhap-cu')) importHistory(acc, b);
        else if (is('inbox')) ports.openInbox(acc.id);
        else if (is('tao-bot')) makeBot(acc);
        else if (is('sua')) edit(acc.id);
        else if (is('xoa')) remove(acc);
        else if (is('ket-noi')) ports.openConnections();
      });
      return el;
    }

    // ---- actions ----
    function remove(acc) {
      return works.run('del ' + acc.id, async () => {
        const words = { ten: nameOf(acc), bot: acc.bot_name || '', brain: brainName(acc.bot_brain || acc.brain) || '?' };
        const key = !acc.bot_id ? 'ht.xn_xoa_tk' : (acc.bot_mot_tk ? 'ht.xoa_go_bot_cuoi' : 'ht.xoa_go_bot');
        if (!(await k.ask(t(key, words)))) return;
        try {
          const r = await k.post(path(acc.id, '/delete'), acc.bot_id ? { go_khoi_bot: '1' } : {});
          await refresh();
          if (r && r.bot_tat) await ports.alert(t('ht.da_tat_bot', { bot: words.bot }));
        } catch (e) { complain(e); }
      });
    }

    function importHistory(acc, button) {
      return works.run('old ' + acc.id, async () => {
        if (!(await k.ask(t('ht.xn_nhap_cu', { ten: nameOf(acc) })))) return;
        const was = button ? button.innerHTML : '';
        if (button) { button.disabled = true; button.textContent = t('ht.dang_nhap_cu'); }
        let words;
        try {
          const r = await k.post(path(acc.id, '/import-history'), { channel: acc.channel });
          words = r.so_tin ? t('ht.da_nhap_cu', { tin: r.so_tin, chat: r.so_cuoc_chat || 0 }) : t('ht.khong_co_tin_cu');
          if (r.het_tran) words += '\n' + t('ht.nhap_cu_het_tran');
        } catch (e) { words = t('ht.loi_nhap_cu') + ' ' + k.why(e); }
        if (button) { button.disabled = false; button.innerHTML = was; }
        await ports.alert(words);
        await refresh();
      });
    }

    function add(onDone) {
      return works.run('open', async () => {
        if (!(ports.channels() || []).length) {
          try { await ports.reload({ quiet: false }); } catch (e) {
            await ports.alert(k.why(e));
            if (onDone) onDone(null);
            return;
          }
        }
        openAdd(shared(), onDone);
      });
    }

    function edit(id) {
      return works.run('open', async () => {
        const find = () => (ports.accounts() || []).find((a) => same(a.id, id));
        if (!find()) { try { await ports.reload({ quiet: true }); } catch (_) { return; } }
        const acc = find();
        if (acc && acc.sua_duoc) openEdit(shared(), acc);
      });
    }

    return { card, add, edit, remove, importHistory };
  }

  const api = { createChannelAccounts };
  root.ChannelAccounts = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
