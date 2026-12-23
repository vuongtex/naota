/* Repositories of a chat: the picker, the branch list, the chip, and the table of downloaded ones. */
(function (root) {
  'use strict';
  const NGH = root.NaotaGH;
  const { app, t, esc, svg, link, button, warn, tell, busy, none, cut, api, paint, bind, dialog, repeat, emit, on, off } = NGH.kit;
  const REFRESH_MS = 30000;                  // imposed
  const ROWS = 100;                          // drawn at once: one page as GitHub gives it, quick on a weak machine (thu_con_so.js)
  const CHIP = 44, CHIP_PHONE = 28, HINT = 18;           // imposed
  const low = (name) => String(name || '').toLowerCase();
  const short = (name) => String(name || '').split('/').pop();

  /* Lines shown for a search: chosen ones first, also those GitHub no longer lists. */
  function arrange(items, chosen, query) {
    const want = low(query).trim();
    const picked = new Set(chosen.map(low));
    const known = new Map(items.map((i) => [low(i.full_name), i]));
    const top = chosen.map((name) => known.get(low(name)) || { full_name: name, lost: true });
    const rest = items.filter((i) => !picked.has(low(i.full_name)));
    const fits = (i) => !want || low(i.full_name).includes(want);
    return { chosen: top.filter(fits), rest: rest.filter(fits) };
  }

  /* Text of the chip: the first repository and how many more. */
  const chipText = (repos, max = CHIP) => (repos.length ? cut(short(repos[0].full_name), max) + (repos.length > 1 ? ` +${repos.length - 1}` : '') : '');
  const otherBase = (repo) => (repo && repo.base_branch && repo.base_branch !== repo.default_branch ? repo.base_branch : '');

  /* ---- what is attached now: from the server for a chat, held here before the first message */

  const held = { brain: '', repos: [] };
  const now = { sid: '', brain: '', repos: [], icon: null, turn: 0, busy: false, ask: null };
  const chat = () => app.chat() || {};

  function holding() {
    if (held.brain !== (chat().brain || '')) { held.brain = chat().brain || ''; held.repos = []; }
    return held;
  }
  const attached = () => (chat().sid ? (now.sid === chat().sid ? now.repos : []) : holding().repos);

  function changed(sid, repos) {
    if (sid && sid === chat().sid) Object.assign(now, { sid, brain: chat().brain, repos });
    drawChip();
    emit('naota:github-repos-changed', { sid, repos });
  }

  async function sessionRepos(sid, brain) {
    const got = await api('GET', `/github/session/${encodeURIComponent(sid)}`, { brain });
    return got.ok ? got.repos || [] : [];
  }

  async function detach(sid, brain, name, force) {
    const got = await api('POST', `/github/session/${encodeURIComponent(sid)}/detach`, { brain, full_name: name, force: force ? 1 : undefined });
    if (got.ok) changed(sid, sid === now.sid ? now.repos.filter((r) => low(r.full_name) !== low(name)) : await sessionRepos(sid, brain));
    return got;
  }

  /* The chat just got its id: hand over what was held, one by one, before the first turn runs. */
  async function claim(sid, brain) {
    const mine = held.brain === brain ? held.repos.splice(0) : [];
    const errors = [];
    let repos = null;
    for (const repo of mine) {
      const path = `/github/session/${encodeURIComponent(sid)}`;
      let got = await api('POST', `${path}/repos`, { brain, add: repo.full_name });
      if (got.ok && repo.base_branch && repo.base_branch !== repo.default_branch) {
        repos = got.repos;
        got = await api('POST', `${path}/base`, { brain, full_name: repo.full_name, branch: repo.base_branch });
      }
      if (got.ok) repos = got.repos; else errors.push(`${repo.full_name}: ${got.error}`);
    }
    if (repos) changed(sid, repos);
    if (errors.length) app.say(errors.join('\n'));
    return errors;
  }

  /* add and remove for the open chat, whether it has an id yet or not */
  const chatStore = {
    selected: () => attached().map((r) => r.full_name),
    async add(name, item) {
      const { sid, brain } = chat();
      if (!sid) {
        holding().repos.push({ full_name: name, default_branch: item.default_branch || '', base_branch: item.default_branch || '' });
        changed('', held.repos);
        return { ok: true };
      }
      const got = await api('POST', `/github/session/${encodeURIComponent(sid)}/repos`, { brain, add: name });
      if (got.ok) changed(sid, got.repos);
      return got;
    },
    async remove(name, force) {
      const { sid, brain } = chat();
      if (sid) return detach(sid, brain, name, force);
      holding().repos = held.repos.filter((r) => low(r.full_name) !== low(name));
      changed('', held.repos);
      return { ok: true };
    },
  };

  /* ---- the picker. o: {brain, selected(), add(name, item), remove(name, force)} or {brain, names, saveAll(names)},
     ask: {full_name, risk, count}, close(), goConnect() */

  const nameHtml = (item) => {
    const [owner, name] = item.full_name.split('/');
    const tag = item.lost ? t('ngh.lost') : item.cloned ? t('gh.cloned') : item.private ? t('gh.private') : '';
    return `<span class="gh-two"><span class="gh-owner">${esc(owner)}${tag && ` · ${esc(tag)}`}</span><span class="gh-name">${esc(name)}</span></span>`;
  };

  function rowHtml(item, picked, view) {
    const name = item.full_name, key = low(name), doing = view.doing.get(key);
    const wait = doing ? `<span class="gh-busy" role="status">${esc(t(doing))}</span>` : '';
    if (!picked) {
      return `<button type="button" class="hopc-mi gh-repo" data-act="add" data-arg="${esc(name)}" data-key="add${esc(name)}" title="${esc(name)}" aria-label="${esc(t('gh.add_one', { name }))}"
        ${doing ? 'disabled' : ''}>${nameHtml(item)}${wait || `<span class="gh-add">${svg('plus')}</span>`}</button>`;
    }
    const { ask } = view, asking = ask && low(ask.full_name) === key, dirty = asking && ask.risk === 'dirty';
    return `<div class="gh-sel${doing ? ' is-busy' : ''}${asking ? ' is-asking' : ''}"><div class="hopc-mi gh-repo gh-on" title="${esc(name)}">${nameHtml(item)}${
      wait || button('remove', '', { cls: 'gh-row-x', arg: name, html: svg('x'), label: t('gh.remove_one', { name }) })}</div>
      ${asking ? `<div class="gh-ask" role="alertdialog" aria-label="${esc(name)}"><p class="gh-ask-t">${
        esc(dirty ? t('gh.ask_dirty') : t('gh.ask_unpushed', { n: ask.count < 0 ? '?' : ask.count }))}</p><div class="gh-ask-act">
        ${button('leave', t('gh.ask_keep'), { cls: 'gh-ask-keep' })}${button('force', t(dirty ? 'gh.ask_drop' : 'gh.ask_go'), { cls: 'gh-ask-go', arg: name })}</div></div>` : ''}</div>`;
  }

  const group = (title, rows) => (rows.length ? `<div class="gh-sec">${esc(t(title))}</div><div class="gh-group">${rows.join('')}</div>` : '');
  const search = (words) => `<input class="hopc-tim" type="search" data-key="find" autocomplete="off" placeholder="${esc(t(words))}" aria-label="${esc(t(words))}">`;
  const moreButton = (left) => (left > 0 ? button('more', t('ngh.show_more', { n: left }), { cls: 'hopc-mi' }) : '');

  function picker(el, o) {
    const view = { items: null, error: '', query: '', doing: new Map(), errors: new Map(), ask: o.ask || null, state: 'load', reason: '', status: {}, limit: ROWS };
    let names = [...(o.names || [])], line = Promise.resolve(), alive = true, turn = 0;
    const store = o.saveAll ? {
      selected: () => names,
      add: (name) => save([...names, name]),
      remove: (name) => save(names.filter((n) => low(n) !== low(name))),
    } : o;
    async function save(next) {
      const got = (await o.saveAll(next)) || { ok: true };
      if (got.ok !== false) names = got.names || next;
      return got;
    }
    el.innerHTML = `${search('gh.search_ph')}<div class="cp-results gh-results" role="group" aria-label="${esc(t('gh.apply_pick'))}" tabindex="-1"></div>
      <div class="ngh-tell"></div><div class="gh-foot"></div>`;
    const list = el.querySelector('.gh-results'), said = el.querySelector('.ngh-tell'), foot = el.querySelector('.gh-foot'), find = el.querySelector('input');

    function draw() {
      if (!alive) return;
      const ready = view.state === 'on';
      find.hidden = foot.hidden = !ready;
      paint(said, ready ? `${[...view.errors.values()].map((e) => `<p class="hopc-ghim-loi" role="alert">${esc(e)}</p>`).join('')}${
        [...view.doing].some(([key, word]) => word === 'gh.adding' && !(view.items || []).some((i) => i.cloned && low(i.full_name) === key))
          ? `<p class="hopc-ghim-loi" role="status">${esc(t('gh.cloning'))}</p>` : ''}` : '');
      if (view.state === 'load') { paint(list, busy(t('gh.loading'))); return; }
      if (view.state === 'off') {
        paint(list, `<p class="hopc-trong">${esc(t('gh.panel_not_connected'))}</p>${button('connections', '', { cls: 'hopc-mi',
          html: `${svg('logo')}<span class="hopc-mi-nhan2">${esc(t('gh.open_connections'))}</span>` })}`);
        return;
      }
      if (!ready) {
        paint(list, `<p class="hopc-trong">${esc(t('gh.panel_unknown'))}</p><p class="hopc-trong">${esc(view.reason)}</p>${button('retry', t('common.retry'))}`);
        return;
      }
      const { chosen, rest } = arrange(view.items || [], store.selected(), view.query);
      paint(list, chosen.length || rest.length ? group('gh.sec_selected', chosen.map((i) => rowHtml(i, true, view)))
        + group('gh.sec_repos', rest.slice(0, view.limit).map((i) => rowHtml(i, false, view))) + moreButton(rest.length - view.limit)
        : `<p class="hopc-trong">${esc(t('gh.none_found'))}</p>`);
      const words = (key) => `${svg('plus')}<span class="hopc-mi-nhan2">${esc(t(key))}</span>`;
      paint(foot, view.status.source === 'app' ? link(view.status.install_url, words('gh.add_on_github'), 'hopc-mi gh-more-conn ngh-plain')
        : button('connections', '', { cls: 'hopc-mi gh-more-conn', html: words('gh.connect_more') }));
    }

    async function load(refresh) {
      const mine = ++turn;
      const status = await api('GET', '/github/status');
      const read = NGH.account.readStatus(status);
      if (!alive || mine !== turn) return;
      Object.assign(view, { status, state: read.state, reason: read.reason });
      if (read.state === 'on') {
        const got = await api('GET', '/github/repos', { brain: o.brain, refresh: refresh ? 1 : undefined });
        if (!alive || mine !== turn) return;
        if (got.ok) view.items = got.items; else if (!view.items) Object.assign(view, { state: 'unknown', reason: got.error });
      }
      draw();
      if (refresh || view.state !== 'on') return;
      const at = view.ask ? list.querySelector('.gh-ask button') : find;     // a question raises no keyboard on a phone
      if (at && at.focus) at.focus({ preventScroll: !view.ask });
    }

    /* One after the other in the order they were pressed; every one ends, whatever happens. */
    function queue(name, word, job) {
      const key = low(name);
      if (view.doing.has(key)) return;
      view.doing.set(key, word);
      view.errors.delete(key);
      view.ask = null;
      draw();
      line = line.then(async () => {
        let got;
        try { got = await job(); } catch (_e) { got = { ok: false, error: t('ngh.bad_answer') }; }
        view.doing.delete(key);
        if (got && got.ok === false) {
          if (got.code === 'work_at_risk') view.ask = { full_name: name, risk: got.risk, count: got.count };
          else view.errors.set(key, String(got.error).includes(name) ? got.error : `${name}: ${got.error}`);
        }
        draw();
      });
    }

    bind(el, {
      add: (n) => queue(n.dataset.arg, 'gh.adding', () => store.add(n.dataset.arg, (view.items || []).find((i) => i.full_name === n.dataset.arg) || {})),
      remove: (n) => queue(n.dataset.arg, 'gh.removing', () => store.remove(n.dataset.arg, false)),
      force: (n) => queue(n.dataset.arg, 'gh.removing', () => store.remove(n.dataset.arg, true)),
      leave: () => { view.ask = null; draw(); },
      more: () => { view.limit += ROWS; draw(); },
      retry: () => { view.state = 'load'; draw(); return load(true); },
      connections: () => { if (o.close) o.close(); (o.goConnect || app.goConnect)(); },
    });
    find.addEventListener('input', () => { view.query = find.value; view.limit = ROWS; draw(); });
    const back = () => { if (alive && el.isConnected !== false) load(true); };
    on('focus', back);
    on('naota:github-connected', back);
    draw();
    const ready = load(false);
    return { ready, draw, idle: () => line, destroy() {
      alive = false;
      off('focus', back);
      off('naota:github-connected', back);
    } };
  }

  /* ---- base branch. o: {close()} */

  function branches(el, o) {
    const view = { repo: '', items: null, query: '', error: '', busy: false, limit: ROWS };
    let alive = true;
    const line = (act, name, hint, icon, end, more) => button(act, '', { cls: `hopc-mi${act === 'branch' ? ' gh-branch' : ''}`, arg: name, disabled: view.busy,
      html: `${icon}<span class="hopc-mi-nhan2" title="${esc(name)}">${esc(name)}</span>${hint ? `<span class="hopc-mi-nhac">${esc(hint)}</span>` : ''}${end}`, ...more });
    function draw() {
      if (!alive) return;
      const repos = attached(), repo = repos.find((r) => r.full_name === view.repo) || {};
      paint(head, view.repo ? `${esc(t('gh.branch_of', { name: view.repo }))}${app.info(t('gh.branch_how'))}` : esc(t('gh.branch_which')));
      find.hidden = !view.repo;
      paint(said, view.busy || view.error ? `<p class="hopc-ghim-loi" role="${view.error ? 'alert' : 'status'}">${esc(view.error || t('gh.branch_switching'))}</p>` : '');
      if (!view.repo) {
        paint(list, `<div class="gh-group">${repos.map((r) => line('repo', r.full_name, r.base_branch, svg('logo'), svg('right', 'hopc-mui'))).join('')}</div>`);
        return;
      }
      if (!view.items) { paint(list, busy(t('gh.loading'))); return; }
      const rows = view.items.filter((b) => low(b).includes(low(view.query).trim())), at = repo.base_branch || repo.default_branch;
      paint(list, rows.length ? `<div class="gh-group">${rows.slice(0, view.limit).map((b) => line('branch', b, b === view.main ? t('gh.branch_default') : '',
        svg('branch'), b === at ? svg('tick', 'gh-tick') : '')).join('')}</div>${moreButton(rows.length - view.limit)}`
        : view.error ? '' : `<p class="hopc-trong">${esc(t('gh.branch_none'))}</p>`);
    }
    async function open(name) {
      Object.assign(view, { repo: name, items: null, error: '' });
      draw();
      const got = await api('GET', '/github/branches', { full_name: name });
      if (!alive || view.repo !== name) return;
      Object.assign(view, got.ok ? { items: got.items, main: got.default } : { items: [], error: got.error });
      draw();
      find.focus({ preventScroll: true });
    }
    el.innerHTML = `<div class="gh-sec"></div>${search('gh.branch_search_ph')}<div class="cp-results gh-results" tabindex="-1"></div><div class="ngh-tell"></div>`;
    const head = el.querySelector('.gh-sec'), list = el.querySelector('.gh-results'), said = el.querySelector('.ngh-tell'), find = el.querySelector('input');
    find.addEventListener('input', () => { view.query = find.value; view.limit = ROWS; draw(); });
    bind(el, {
      repo: (n) => open(n.dataset.arg),
      more: () => { view.limit += ROWS; draw(); },
      branch: async (n) => {
        const { sid, brain } = chat(), branch = n.dataset.arg, name = view.repo;
        if (!sid) {
          holding().repos.forEach((r) => { if (r.full_name === name) r.base_branch = branch; });
          changed('', held.repos);
        } else {
          Object.assign(view, { busy: true, error: '' });
          draw();
          const got = await api('POST', `/github/session/${encodeURIComponent(sid)}/base`, { brain, full_name: name, branch });
          view.busy = false;
          if (!got.ok) { view.error = got.error; draw(); return; }
          changed(sid, got.repos);
        }
        if (!alive) return;
        alive = false;
        o.close();
      },
    });
    if (attached().length === 1) open(attached()[0].full_name); else draw();
    /* true when one step back stays inside this list */
    return { destroy() { alive = false; }, back() { if (!view.repo || attached().length < 2) return false; view.repo = ''; draw(); return true; } };
  }

  /* ---- the GitHub entry of the plus menu */

  const hint = () => (attached().length ? cut(short(attached()[0].full_name), HINT) : '');

  /* o: {close, back}. The menu's own way back stands above our cell and hides while one of ours shows. */
  function panel(el, o) {
    let part = null, inner = false;
    const { ask } = now;
    now.ask = null;                              // asked once: the next time it is the plain menu
    const above = (hidden) => {
      const theirs = el.parentElement && [...el.parentElement.children].find((c) => c.dataset.back !== undefined);
      [theirs, theirs && theirs.nextElementSibling].forEach((n) => { if (n && (n === theirs || n.classList.contains('hopc-ngan'))) n.hidden = hidden; });
    };
    const over = () => { if (part) part.destroy(); part = null; };
    const quit = () => { over(); above(false); o.close(); };
    function screen(make) {
      over();
      inner = attached().length > 0;
      above(inner);
      el.innerHTML = `${inner ? `${button('up', '', { cls: 'hopc-mi hopc-lui gh-back', html: `${svg('left')}<span class="hopc-mi-nhan2">${esc(t('gh.menu'))}</span>` })}
        <div class="hopc-ngan"></div>` : ''}<div class="ngh-part"></div>`;
      part = make(el.querySelector('.ngh-part'));
    }
    const pick = (question) => screen((cell) => picker(cell, { ...chatStore, brain: chat().brain, ask: question, close: quit }));
    function top() {
      const repos = attached();
      if (!repos.length) { pick(); return; }
      over();
      above(inner = false);
      const line = (act, icon, key, side) => button(act, '', { cls: 'hopc-mi', html: `${icon}<span class="hopc-mi-nhan2">${esc(t(key))}</span>${
        side ? `<span class="hopc-mi-nhac">${esc(side)}</span>` : ''}${svg('right', 'hopc-mui')}` });
      const state = chat().sid && NGH.work ? NGH.work.iconHtml(now.icon, true) : '';
      paint(el, line('repos', svg('logo'), 'gh.change_repo', hint())
        + line('branches', svg('branch'), 'gh.change_branch', repos.length > 1 ? t('gh.repos_n', { n: repos.length }) : otherBase(repos[0]) || t('gh.branch_default'))
        + (state && line('see', state, 'gh.view_status')));
      el.querySelector('.hopc-mi').focus({ preventScroll: true });
    }
    bind(el, {
      up: () => { if (!(part && part.back && part.back())) top(); },
      see: () => { quit(); NGH.work.openPanel(chat().sid); },
      repos: () => pick(),
      branches: () => screen((cell) => branches(cell, { close: quit })),
    });
    if (ask && ask.sid === chat().sid) pick(ask); else top();
    return { destroy() { over(); above(false); }, picker: () => part };
  }

  /* ---- the chip beside the input box */

  let tray = null, chip = null;

  /* The x: repositories leave one by one; the first with unfinished work stops it and is asked about in the menu, once. */
  async function clearChip() {
    const { sid } = chat();
    now.busy = true;
    drawChip();
    let got = { ok: true };
    for (const repo of [...attached()]) {
      got = await chatStore.remove(repo.full_name, false);
      if (got.ok === false) { got.full_name = repo.full_name; break; }
    }
    now.busy = false;
    drawChip();
    if (got.ok !== false) return;
    if (got.code !== 'work_at_risk') { app.say(got.error); return; }
    now.ask = { sid, full_name: got.full_name, risk: got.risk, count: got.count };
    app.openMenu();
  }

  function chipHtml(repos, icon, max, wait) {
    const names = repos.map((r) => r.full_name).join(', '), base = repos.length === 1 ? otherBase(repos[0]) : '';
    const label = t('gh.chip_label', { names }) + (base ? `. ${t('gh.chip_branch', { branch: base })}` : '');
    const drop = repos.length > 1 ? t('gh.remove_all', { n: repos.length }) : t('gh.remove_chat', { name: names });
    return `${button('menu', '', { cls: 'hopc-ghim-mo', label, html: `${svg('logo')}<span>${esc(chipText(repos, max))}</span>${
      base ? `<span class="gh-chip-br">${svg('branch')}${esc(base)}</span>` : ''}` })}${icon && NGH.work ? NGH.work.iconHtml(icon) : ''}${
      button('clear', '', { cls: 'hopc-ghim-x', label: drop, html: svg('x'), disabled: wait })}`;
  }

  function drawChip() {
    if (!tray) return;
    const repos = attached();
    if (!chip) {
      chip = root.document.createElement('span');
      chip.id = 'ghChip';
      bind(chip, { menu: () => app.openMenu(), clear: clearChip, icon: () => NGH.work.openPanel(chat().sid) });
    }
    if (repos.length) {
      if (chip.parentElement !== tray) tray.append(chip);
      chip.className = `hopc-ghim gh-chip${now.busy ? ' is-busy' : ''}`;
      paint(chip, chipHtml(repos, chat().sid ? now.icon : null, app.phone() ? CHIP_PHONE : CHIP, now.busy));
    } else chip.remove();
    const full = [...tray.children].filter((c) => !c.hidden).length;
    tray.classList.toggle('is-two', full > 1);
    tray.hidden = !full;
  }

  async function refreshChip() {
    const { sid, brain } = chat(), mine = ++now.turn;
    if (sid !== now.sid) Object.assign(now, { sid: '', repos: [], icon: null, ask: null });
    if (!sid) { drawChip(); return; }
    const got = await api('GET', `/github/session/${encodeURIComponent(sid)}`, { brain });
    if (mine !== now.turn || sid !== chat().sid) return;        // the person is in another chat already
    if (got.ok) Object.assign(now, { sid, brain, repos: got.repos || [], icon: got.icon });
    drawChip();
  }

  function mountChip() {
    tray = root.document.querySelector('#hopcCanh2');
    ['naota:sessions-changed', 'naota:github-panel-changed'].forEach((name) => on(name, refreshChip));
    ['naota:i18n', 'naota:pinned-folder-changed', 'resize'].forEach((name) => on(name, drawChip));
    repeat(REFRESH_MS, () => true, () => (chat().sid && attached().length ? refreshChip() : null));
    return refreshChip();
  }

  /* ---- downloaded repositories: a line in the GitHub card, a table, a sheet for each */

  async function cardRow(slot) {
    const brain = app.pageBrain();
    const got = await api('GET', '/github/local', { brain });
    if (slot.isConnected === false || !got.ok) return;
    const chats = got.items.reduce((sum, r) => sum + (r.chats || 0), 0);
    const piece = (key, n) => `<span class="bot-st-the">${esc(t(key, { n }))}</span>`;
    paint(slot, got.items.length ? button('table', '', { cls: 'bot-st gh-more', html: `<span class="bot-st-cacthe2">${piece('gh.repos_n', got.items.length)}${
      chats ? piece('gh.local_chats', chats) : ''}</span><span class="bot-st-them">${esc(t('gh.view'))} ${svg('right')}</span>` }) : '');
    bind(slot, { table: () => openTable(brain, () => cardRow(slot)) });
  }

  async function openTable(brain, whenDone) {
    let got = await api('GET', '/github/local', { brain }), wait = false, error = '';
    const chats = (r) => `<span>${app.icon('message-square-more')} ${esc(t('gh.local_chats', { n: r.chats || 0 }))}</span>`;
    const title = () => (got.ok ? t('gh.local_head', { n: got.items.length }) : t('gh.menu'));
    const box = dialog(title(), { width: 720, info: t('gh.local_how'), onClose: whenDone });
    const draw = () => {
      if (!box.alive()) return;
      if (title() !== box.title) box.show(title(), t('gh.local_how'));
      paint(box.body, got.ok ? `${warn(error)}${got.items.length ? `<div class="gh-rlist">${got.items.map((r, i) => {
        const [owner, name] = r.full_name.split('/');
        return `<div class="gh-rrow${r.auto_merge ? '' : ' off'}"><span class="gh-rav">${svg('logo')}</span><div class="gh-rbody">
          <div class="gh-rti" title="${esc(r.full_name)}"><span class="gh-rown">${esc(owner)}/</span>${esc(name)}</div>
          <div class="gh-rmeta" data-state="${i}">${chats(r)}</div></div>
          <span class="ngh-cell" data-switch="${i}"></span>${button('sheet', '', { cls: 'gh-dots', arg: i, html: app.icon('ellipsis'), disabled: wait,
            label: `${t('gh.more')}: ${r.full_name}` })}</div>`;
      }).join('')}</div>` : none(t('ngh.no_local'))}${wait ? tell(t('gh.removing')) : ''}` : warn(got.error) + button('retry', t('common.retry')));
      (got.items || []).forEach((r, i) => NGH.work && NGH.work.cells(box.body.querySelector(`[data-state="${i}"]`), box.body.querySelector(`[data-switch="${i}"]`), r, brain, chats(r)));
    };
    const load = async () => { got = await api('GET', '/github/local', { brain }); draw(); };
    async function remove(name) {
      if (!await app.confirm(t('gh.remove_q', { name }))) return;
      wait = true;
      draw();
      const done = await api('POST', '/github/local/remove', { brain, full_name: name });
      wait = false;
      error = done.ok ? '' : done.error;
      if (done.ok) { refreshChip(); await load(); } else draw();
    }
    bind(box.body, { retry: load, sheet: (n) => {
      const r = got.items[Number(n.dataset.arg)];
      openSheet(r.full_name, [...(NGH.work ? NGH.work.sheetItems(r, brain, () => openTable(brain, whenDone)) : []).map((i) => ({ ...i, run: () => { box.close(); i.run(); } })),
        { label: t('gh.remove_brain'), icon: 'trash-2', danger: true, run: () => remove(r.full_name) }]);
    } });
    draw();
    return box;
  }

  /* Lies over the dialog that is open. Escape, the shade and the x close this layer only. */
  function openSheet(title, items) {
    const before = root.document.activeElement, shade = root.document.createElement('div');
    shade.className = 'gh-sheet-scrim';
    shade.innerHTML = `<div class="gh-sheet" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="gh-sheet-h"><b title="${esc(title)}">${esc(title)}</b>
      ${button('close', '', { cls: 'gh-x', html: svg('x'), label: t('gh.close') })}</div><div class="gh-sheet-b">${items.map((i, at) =>
        button('item', '', { cls: `gh-mi${i.danger ? ' danger' : ''}`, arg: at, html: `${app.icon(i.icon)}<span>${esc(i.label)}</span>` })).join('')}</div></div>`;
    const keys = (e) => {
      if (e.key !== 'Escape' && e.key !== 'Tab') return;
      const stops = [...shade.querySelectorAll('button')], at = stops.indexOf(root.document.activeElement);
      e.preventDefault();
      e.stopImmediatePropagation();              // the dialog below has an Escape of its own
      if (e.key === 'Escape') close(); else stops[(at + (e.shiftKey ? stops.length - 1 : 1)) % stops.length].focus();
    };
    const close = () => {
      root.removeEventListener('keydown', keys, true);
      shade.remove();
      if (before && before.isConnected && before.focus) before.focus({ preventScroll: true });
    };
    root.addEventListener('keydown', keys, true);
    shade.addEventListener('click', (e) => { if (e.target === shade) close(); });
    bind(shade, { close, item: (n) => { close(); items[Number(n.dataset.arg)].run(); } });
    root.document.body.append(shade);
    shade.querySelector('.gh-mi').focus();
    return { el: shade, close };
  }

  NGH.repos = { arrange, chipText, picker, branches, panel, hint, mountChip, refreshChip, claim, detach, sessionRepos, attached, cardRow, openTable, clearChip, menuOrder: 25 };
  if (typeof module !== 'undefined') module.exports = NGH;
}(typeof window !== 'undefined' ? window : globalThis));
