// The second factor on the Security tab, and its one-line state in the old
// settings box (#datTfaHang).
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const FEW = 2; // recovery codes left when we suggest new ones
  const TYPED_MOST = 64; // the server reads no more than this (two_factor.py)
  const readStatus = () => kit.call('/auth/status');

  // deps: confirm(text), isCurrent(), reload(), onChange()
  function render(slot, deps = {}) {
    let state = null, failed = false, setup = null, codes = null, codesNote = '';

    const code = (label, hint) => html`<label class="nhap-nhan2" for="acsTfaCode">${label}</label>
      <input class="nhap-o" id="acsTfaCode" data-keep="code" inputmode="numeric" autocomplete="one-time-code"
        maxlength="${TYPED_MOST}" placeholder="${hint}">`;
    const button = (action, label, ghost) =>
      html`<button type="button" class="gcard-btn ${ghost ? 'ghost' : ''}" data-do="${action}">${label}</button>`;
    // The picture goes in as an image, where nothing in it can run.
    const qr = svg => html`<div class="acs-qr"><img alt="QR" src="data:image/svg+xml,${encodeURIComponent(svg)}"></div>`;

    // What is true of the account: on top of the card, also while setting up.
    const standing = () => html`<p class="theg-phu">${state.totp_broken
      ? html`${kit.mark.warn()} <b>${t('cs.tfa_broken_a')}</b> ${t('cs.tfa_broken_b')}
        <code>.secret_key</code> ${t('cs.tfa_broken_c')} <b>${t('cs.tfa_broken_d')}</b>. ${t('cs.tfa_broken_e')}`
      : state.totp_enabled
        ? html`${kit.ic('shield')} <b>${t('cs.tfa_on_a')}</b> ${t('cs.tfa_on_b')}
          ${t('cs.tfa_rec_pre')} <b>${state.totp_recovery_left}</b> ${t('cs.tfa_rec_left')}
          ${state.totp_recovery_left <= FEW && html`<b class="acs-warn acs-low">${t('cs.tfa_rec_low')}</b>`}`
        : html`${kit.ic('shield')} ${state.totp_suggested
          ? html`<b>${t('cs.tfa_sug_a')}</b> ${t('cs.tfa_sug_b')}` : t('cs.tfa_off_note')}`}</p>`;
    const turnOn = () => html`<div class="nhap-lam">${button('start', state.totp_broken ? t('cs.tfa_reenable') : t('cs.tfa_on_btn'))}</div>`;
    const manage = () => html`<form class="matkhau-phieu">
        <label class="nhap-nhan2" for="acsTfaPw">${t('cs.tfa_pw_lbl')}</label>
        <input class="nhap-o" id="acsTfaPw" data-keep="password" type="password" autocomplete="current-password" placeholder="${t('cs.ac_cur_pw_ph')}">
        ${code(t('cs.tfa_code_lbl'), t('cs.tfa_code_ph'))}
        <div class="nhap-lam">${button('regen', t('cs.tfa_regen'))}${button('off', t('cs.tfa_off'), true)}</div>
      </form>`;
    const steps = () => html`<div class="acs-steps" data-enter="confirm">
      <div class="acs-step"><b>1.</b> ${t('cs.tfa_s1')}</div>${setup.qr_svg ? qr(setup.qr_svg) : html`<div class="theg-phu">${t('cs.tfa_no_qr')}</div>`}
      <div class="acs-step"><b>2.</b> ${t('cs.tfa_s2')} <code class="acs-secret">${setup.secret}</code></div>
      <div class="acs-step"><b>3.</b> ${t('cs.tfa_s3')}</div>
      <div>${code(t('cs.tfa_code_lbl'), t('cs.tfa_code6_ph'))}
        <div class="nhap-lam">${button('confirm', t('cs.tfa_confirm'))}${button('cancel', t('common.cancel'), true)}</div></div>
      </div>`;
    const sheet = v => html`<p class="acs-care">${t(codesNote)}</p>
      <div class="acs-codes">${codes.map(c => html`<code>${c}</code>`)}</div>
      <div class="nhap-lam">${v.copyButton(t('cs.tfa_copy_all'))}${button('done', t('cs.tfa_done'), true)}</div>`;

    const body = v => (failed ? html`<p class="theg-phu">${t('cs.tfa_read_err')}</p>`
      : !state ? html`<p class="theg-phu">${t('settings.checking')}</p>`
        : html`${standing()}${codes ? sheet(v) : setup ? steps()
          : state.totp_enabled && !state.totp_broken ? manage() : turnOn()}${v.note('main', 'theg-phu')}`);
    const box = name => page.root.querySelector(`[data-keep="${name}"]`);
    const wrong = (reply, key) => page.say('main', kit.why(reply, t(key)), 'bad');

    async function load() {
      const reply = await readStatus();
      if (!page.alive()) return;
      failed = !reply.ok;
      state = reply.ok ? reply.data : null;
      page.draw();
    }
    async function showCodes(list, note, news) {
      codes = list; codesNote = note; setup = null;
      page.newCopy();
      page.draw();
      page.say('main', t(news));
      if (deps.onChange) await deps.onChange();
    }

    const page = kit.view(slot, 'khungtrang-phan', v => html`
      <h3>${t('cs.ac_2fa_head')} <span class="acs-head-sub">${t('cs.ac_2fa_sub')}</span></h3>
      <div class="theg acs-card">${body(v)}</div>`, {
      async start() {
        page.say('main', '');
        const reply = await kit.call('/auth/2fa/start', {});
        if (!page.alive()) return;
        if (!reply.ok || !reply.data.secret) return wrong(reply, 'cs.tfa_start_err');
        setup = reply.data;
        page.draw();
        box('code').focus();
      },
      async confirm() {
        const reply = await kit.call('/auth/2fa/enable', { code: box('code').value });
        if (!page.alive()) return;
        if (reply.ok && Array.isArray(reply.data.recovery)) {
          return showCodes(reply.data.recovery, 'cs.tfa_saved_note', 'cs.tfa_enabled_ok');
        }
        wrong(reply, 'cs.tfa_bad_code');
        box('code').focus();
        box('code').select();
      },
      cancel() { setup = null; page.say('main', ''); return load(); },
      async regen() {
        if (!box('password').value) { page.say('main', t('cs.tfa_need_pw'), 'bad'); return box('password').focus(); }
        const reply = await kit.call('/auth/2fa/recovery', { password: box('password').value });
        if (!page.alive()) return;
        if (reply.ok && Array.isArray(reply.data.recovery)) {
          return showCodes(reply.data.recovery, 'cs.tfa_regen_note', 'cs.tfa_regen_ok');
        }
        wrong(reply, 'cs.ac_err_dot');
      },
      async off() {
        if (!await kit.ask(deps, t('cs.tfa_off_confirm'))) return;
        const reply = await kit.call('/auth/2fa/disable', { password: box('password').value, code: box('code').value });
        if (!page.alive()) return;
        if (!reply.ok) return wrong(reply, 'cs.ac_err_dot');
        page.say('main', '');
        await load();
        if (deps.onChange) await deps.onChange();
      },
      copy: () => page.copy(codes.join('\n'), page.root.querySelector('.acs-codes')),
      done() { (deps.reload || (() => window.location.reload()))(); },
    }, deps.isCurrent);
    return load();
  }

  // deps: open() goes to the Security tab. Unreadable state: the row stays hidden.
  async function fillOldRow(deps = {}) {
    const host = document.getElementById('datTfaHang');
    if (!host) return;
    const reply = await readStatus();
    if (!reply.ok) return;
    const s = reply.data;
    const row = () => {
      const [text, note, action] = s.needs_setup ? [t('cs.tfa_row_needpw_a'), t('cs.tfa_row_needpw_b'), '']
        : s.totp_broken ? [t('cs.tfa_row_broken'), t('cs.tfa_row_broken_b'), t('cs.tfa_row_fix')]
          : s.totp_enabled ? [t('cs.tfa_row_on'), t('cs.tfa_row_left', { so: s.totp_recovery_left })
            + (s.totp_recovery_left <= FEW ? ` ${t('cs.tfa_row_low')}` : ''), t('cs.tfa_row_manage')]
            : [t('cs.tfa_row_off'), t('cs.tfa_off_note2'), t('cs.tfa_row_enable')];
      return html`<div class="acs-grow"><b>${t('cs.ac_2fa_head')}</b> ${text} <div class="acs-sub">${note}</div></div>
        ${action && html`<button type="button" class="s-btn s-btn-ghost" data-do="open">${action}</button>`}`;
    };
    kit.view(host, 'acs-old', row, { open: () => deps.open && deps.open() });
    host.hidden = false;
    if (host.style.display === 'none') host.style.display = '';
  }

  window.NaotaTwoFactor = { render, fillOldRow };
})();
