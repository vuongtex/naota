/* The GitHub card on the Data connections page and the dialog that connects the account. */
(function (root) {
  'use strict';
  const NGH = root.NaotaGH;
  const { app, t, esc, svg, link, button, warn, dim, tell, busy, row, api, wantsLogin, paint, bind, dialog, repeat, emit, on, BUSY_MS } = NGH.kit;

  /* TK5. Only a real answer of the server says on or off. */
  function readStatus(data) {
    if (data && data.ok === true && typeof data.connected === 'boolean' && !wantsLogin(data)) {
      return { state: data.connected ? 'on' : 'off', reason: '' };
    }
    return { state: 'unknown', reason: wantsLogin(data) ? t('gh.unknown_signed_out') : (data && data.error) || t('gh.err_net') };
  }

  /* Every card writes its share into its own data attribute of the heading; the sum is what shows. */
  function showCount(heading, empty, count) {
    if (!heading) return 0;
    heading.dataset.gh = String(count);
    const total = Object.values(heading.dataset).reduce((sum, v) => sum + (/^\d+$/.test(v) ? Number(v) : 0), 0);
    heading.textContent = t('cs.cn_account_n', { so: total });
    if (empty) empty.hidden = total > 0;
    return total;
  }

  function cardHtml(data, error) {
    const { state, reason } = readStatus(data);
    const frame = (line, info, inner) => `<section class="nguon-the3 noi-the3 gh-card"><div class="nguon-dau">
      <span class="noi-hinh gh-logo">${svg('logo')}</span><div class="nguon-tin2"><div class="nguon-ten">GitHub${info ? app.info(t('gh.intro')) : ''}</div>
      <div class="nguon-tthai ke-clamp2" title="${esc(line)}">${esc(line)}</div></div></div>${inner}</section>`;
    const pills = (...items) => `<div class="noi-accounts">${items.join('')}</div>`;
    const pill = (act, words, more) => button(act, words, { cls: `noi-the${more || ''}` });
    if (state === 'unknown') return frame(t('gh.status_unknown'), false, warn(reason) + pills(pill('retry', t('common.retry'))));
    if (state === 'off') {
      const lost = data.source === 'backup' ? t('ngh.backup_gone') : data.source === 'app' ? t('ngh.session_over') : '';
      return frame(t('gh.not_connected'), true, warn(lost) + (data.has_git ? '' : warn(t('gh.no_git_auto')))
        + pills(pill('connect', `＋ ${t('gh.connect')}`, ' add')));
    }
    const scopes = (data.missing || []).join(', '), byApp = data.source === 'app', nowhere = byApp && data.installs === 0;
    const way = data.source === 'backup' ? t('gh.uses_backup') : byApp ? t('gh.uses_app') : '';
    return frame(t('gh.card_desc') + (way && ` · ${way}`), true, (scopes ? warn(t('gh.missing_scopes', { scopes })) : '')
      + (nowhere ? warn(t('gh.no_install')) : '') + (data.has_git ? '' : warn(t('gh.no_git'))) + warn(error)
      + `<div class="ngh-slot"></div>${pills(
        `<span class="noi-the gh-acc" title="@${esc(data.login)}"><span class="na-cdot hok" aria-hidden="true">●</span>@${esc(data.login)}</span>`,
        nowhere ? link(data.install_url, esc(t('gh.pick_repos')), 'noi-the add ngh-plain') : '',
        data.has_git ? '' : pill('git', t('gh.git_install'), ' add'),
        pill('connect', t(byApp ? 'gh.change_account' : 'gh.change_token')), pill('disconnect', t('gh.disconnect')))}`);
  }

  /* where: {el, heading, empty}. Returns the reload function. */
  function mountCard(where) {
    let data = null, error = '', turn = 0;
    const draw = () => {
      if (!data) return;                         // nothing flashes in another size before the first answer
      paint(where.el, cardHtml(data, error));
      const { state } = readStatus(data);
      if (state !== 'unknown') showCount(where.heading, where.empty, state === 'on' ? 1 : 0);
      const slot = state === 'on' && where.el.querySelector('.ngh-slot');
      if (slot && NGH.repos) NGH.repos.cardRow(slot, draw);
    };
    async function load(refresh) {
      const mine = ++turn;
      const got = await api('GET', '/github/status', refresh ? { refresh: 1 } : {});
      if (mine !== turn) return;
      data = got;
      error = '';
      draw();
    }
    bind(where.el, {
      retry: () => load(true),
      connect: () => openConnect(),
      git: () => openConnect({ gitOnly: true, done: () => load(true) }),
      disconnect: async () => {
        if (!await app.confirm(t('gh.disconnect_q'))) return;
        const got = await api('POST', '/github/disconnect');
        error = got.ok ? '' : got.error;
        if (got.ok) { data = got; turn += 1; emit('naota:github-disconnected', {}); }
        draw();
      },
    });
    on('naota:github-connected', () => load(true));
    on('naota:i18n', draw);
    on('focus', () => { if (data && data.installs === 0) load(true); });      // back from choosing repositories on GitHub
    load(false);
    return load;
  }

  /* ---- the dialog: git first, then how to sign in, then the code, then choosing repositories */

  function gitHtml(git, gitOnly) {
    if (!git) return busy(t('gh.git_checking'));
    const lost = git.ok === false || typeof git.has_git !== 'boolean';
    if (!lost && git.has_git) {
      return `<p class="gh-git-ok">${app.icon('check')} ${esc(t('ngh.git_ready', { v: git.version || '' }))}</p>${row(button('done', t('gh.done'), { cls: 's-btn' }))}`;
    }
    if (git.install === 'installing') return busy(t(git.wait_user ? 'gh.git_wait_apple' : 'gh.git_installing')) + dim(t('gh.git_bg'));
    const again = !lost && git.can_install ? ['install', t('gh.git_retry')] : ['recheck', t('gh.git_recheck')];
    const why = lost ? git.error || t('gh.err_net') : git.can_install ? `${t('gh.git_failed')} ${git.error || ''}`.trim() : t('gh.git_manual');
    return `<div class="gh-git">${warn(why, 'div')}${git.manual ? `${dim(t('gh.git_cmd', { btn: again[1] }), 'div')}<pre class="gh-git-cmd" tabindex="0">${esc(git.manual)}</pre>` : ''}
      ${row(button(...again, { cls: 's-btn' }), git.manual_url ? link(git.manual_url, esc(t('gh.git_page')), 's-btn-ghost ngh-plain') : '',
        gitOnly ? '' : button('skip', t('gh.git_skip')))}</div>`;
  }

  function chooseHtml(status, step) {
    const off = step.busy ? { disabled: true } : {};
    return `${step.gitDone !== null ? `<p class="gh-git-ok">${app.icon('check')} ${esc(t('gh.git_ok', { v: step.gitDone }))}</p>` : ''}
      ${status.app_signin ? `<div class="gh-signin">${button('signin', t('gh.signin'), { ...off, cls: 's-btn gh-signin-btn', icon: svg('logo') })}${app.info(t('gh.signin_how'))}</div>
      ${dim(t('gh.signin_sub'))}<div class="gh-or"><span>${esc(t('gh.or_token'))}</span></div>` : ''}
      <div class="dong-truong"><label for="nghToken">${esc(t('gh.token'))}${app.info(t('gh.token_how'))}</label>
      <input class="nhap-o" id="nghToken" type="text" data-secret autocomplete="off" autocapitalize="off" spellcheck="false" data-key="token" data-enter="token"
        placeholder="${esc(t('gh.token_ph'))}"${step.busy ? ' disabled' : ''}></div>
      ${row(button('token', t('gh.connect'), off), status.backup_token ? button('backup', t('gh.use_backup'), off) : '', button('cancel', t('gh.cancel')),
        tell(step.busy ? t('gh.checking') : step.error))}`;
  }

  /* A code that no longer works stays on screen with the reason, and the copy button becomes one for a new code. */
  const codeHtml = (code, step) => `${dim(t('gh.code_how'))}<output class="gh-code" tabindex="0" data-key="code" aria-label="${esc(t('gh.code_label'))}">${esc(code.user_code)}</output>
    ${row(link(code.verification_uri, esc(t('gh.open_github')), 's-btn ngh-plain', ' data-act="open" data-key="open"'),
      step.error ? button('signin', t('ngh.new_code'), { disabled: step.busy }) : button('copy', t('gh.copy')),
      button('cancel', t('gh.cancel')), tell(step.error || t(step.copied ? 'gh.copied' : 'gh.waiting')))}`;

  const pickHtml = (status) => dim(t('gh.pick_repos_how')) + row(link(status.install_url, esc(t('gh.pick_repos')), 's-btn ngh-plain'), button('done', t('gh.done')));

  /* TK6. Opens from anywhere. opts: {gitOnly, done}. */
  async function openConnect(opts = {}) {
    const step = { name: 'load', busy: false, error: '', copied: false, gitDone: null, tried: false };
    let status = {}, git = null, code = null, stop = () => {};
    const box = dialog(t(opts.gitOnly ? 'gh.git_head' : 'gh.dialog_head'), { width: 560, cls: 'noi-phieu gh-form', onClose: () => {
      stop();
      if (step.name === 'code' && !step.error) api('POST', '/github/oauth/cancel');
      if (opts.done) opts.done();
    } });
    const draw = () => {
      if (!box.alive()) return;
      paint(box.body, { load: () => busy(t('gh.checking')), git: () => gitHtml(git, opts.gitOnly), choose: () => chooseHtml(status, step),
        code: () => codeHtml(code, step), pick: () => pickHtml(status), lost: () => warn(step.error) + row(button('start', t('common.retry'))) }[step.name]());
    };
    const go = (name) => {
      stop();
      step.name = name;
      const title = name === 'git' ? t('gh.git_head') : name === 'pick' ? t('gh.signed_in', { login: status.login || '' }) : opts.gitOnly ? box.title : t('gh.dialog_head');
      if (title !== box.title) box.show(title);
      draw();
    };
    const copy = async () => {
      try { await root.navigator.clipboard.writeText(code.user_code); step.copied = true; } catch (_e) { step.copied = false; }
    };

    /* No git: it is installed at once, without another question. */
    async function askGit() {
      const got = await api('GET', '/github/git');
      if (!box.alive() || step.name !== 'git') return;
      stop();
      git = got;
      if (got.ok !== false && got.has_git && !opts.gitOnly) {
        step.gitDone = got.version ? ` ${got.version}` : '';
        go('choose');
        return;
      }
      if (got.ok !== false && got.has_git === false && got.can_install && !step.tried && (got.install || 'idle') === 'idle') { await install(); return; }
      draw();
      if (got.install === 'installing') stop = repeat(BUSY_MS, () => box.alive() && step.name === 'git', askGit);
    }
    async function install() {
      step.tried = true;
      git = { ...git, ok: true, has_git: false, install: 'installing' };
      draw();
      const got = await api('POST', '/github/git/install');
      if (!box.alive() || step.name !== 'git') return;
      git = got.ok === false ? { ...git, install: 'failed', can_install: true, error: got.error } : { ...git, ...got };
      draw();
      if (got.ok !== false) stop = repeat(BUSY_MS, () => box.alive() && step.name === 'git', askGit);
    }

    async function finished(got) {
      status = got;
      emit('naota:github-connected', { login: got.login });
      if (got.source === 'app' && got.installs === 0) go('pick'); else { step.name = 'over'; box.close(); }
    }

    async function connect(params) {
      Object.assign(step, { busy: true, error: '' });
      draw();
      const got = await api('POST', '/github/connect', params);
      if (!box.alive()) return;
      step.busy = false;
      if (got.ok) { await finished(got); return; }
      step.error = got.error;
      draw();
    }

    async function begin() {
      go('load');
      status = await api('GET', '/github/status');
      if (!box.alive()) return;
      const { state, reason } = readStatus(status);
      if (state === 'unknown') { step.error = reason; go('lost'); return; }
      step.error = '';
      if (status.has_git && !opts.gitOnly) go('choose'); else { go('git'); await askGit(); }
    }

    bind(box.body, {
      start: begin, install, recheck: askGit,
      skip: () => go('choose'),
      cancel: () => box.close(),
      signin: async () => {
        Object.assign(step, { busy: true });
        draw();
        const got = await api('POST', '/github/oauth/start');
        if (!box.alive()) { if (got.ok) api('POST', '/github/oauth/cancel'); return; }
        Object.assign(step, { busy: false, error: got.ok ? '' : got.error });
        if (!got.ok) { draw(); return; }
        code = got;
        await copy();
        go('code');
        stop = repeat((code.interval || 5) * 1000, () => box.alive() && step.name === 'code' && !step.error, async () => {
          const answer = await api('POST', '/github/oauth/poll');
          if (!box.alive() || step.name !== 'code') return;
          if (answer.status === 'connected') await finished(answer);
          else if (!answer.offline && !answer.auth_required && answer.status !== 'pending') { stop(); step.error = answer.error; draw(); }
        });
      },
      copy: async () => { await copy(); draw(); },
      open: () => { if (!step.error) copy().then(draw); },             // the link itself opens the page
      backup: () => connect({ use_backup: 1 }),
      token: () => {
        const input = box.body.querySelector('input'), token = input.value.trim();
        input.value = '';
        if (!token) { step.error = t('ngh.token_empty'); draw(); return null; }
        return connect({ token });
      },
      done: () => { if (step.name === 'pick') emit('naota:github-connected', {}); step.name = 'over'; box.close(); },
    });
    await begin();
    return box;
  }

  NGH.account = { readStatus, showCount, cardHtml, gitHtml, mountCard, openConnect, logo: svg('logo') };
  if (typeof module !== 'undefined') module.exports = NGH;
}(typeof window !== 'undefined' ? window : globalThis));
