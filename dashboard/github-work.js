/* The state icon beside a chat, the panel with everything about its jobs, and the settings of a repository. */
(function (root) {
  'use strict';
  const NGH = root.NaotaGH;
  const { app, t, esc, svg, link, button, toggle, warn, dim, tell, busy, none, row, api, paint, bind, dialog, repeat, emit, on, BUSY_MS } = NGH.kit;
  const LIST_MS = 30000;                     // imposed
  const MANY = 500;                          // imposed: chats per question

  /* ---- the icon. Four shapes, so that color is never the only sign. */

  const NAMES = { working: 'gh.st_working', ready: 'gh.st_ready', merged: 'gh.st_merged', broken: 'gh.st_broken' };
  const SUBS = { waiting_ci: 'gh.sub_waiting_ci', waiting_review: 'gh.sub_waiting_review', stuck: 'gh.sub_stuck' };

  const iconText = (icon) => [NAMES[icon.state], SUBS[icon.sub], icon.merged_warning && 'gh.st_post_red'].filter(Boolean).map((k) => t(k)).join(' · ');

  /* XD5. "" when the chat has no job. picture: only the shape, for a line that already is a button. */
  function iconHtml(icon, picture) {
    if (!icon || !NAMES[icon.state]) return '';
    const label = esc(iconText(icon)), sub = SUBS[icon.sub] ? ` gh-sub-${icon.sub}` : '';
    return `<span class="gh-st gh-${icon.state}${sub}${icon.merged_warning ? ' gh-warn' : ''}" title="${label}"${
      picture ? ' aria-hidden="true"' : ` role="button" tabindex="0" data-act="icon" data-key="icon" aria-label="${label}"`}>${svg(icon.state)}${
      icon.state === 'working' && icon.running > 1 ? `<b>${Number(icon.running)}</b>` : ''}</span>`;
  }

  const list = { icons: {}, el: null, turn: 0, stop: null };

  function drawList() {
    if (!list.el) return;
    list.el.querySelectorAll('[data-sid]').forEach((line) => {
      const html = iconHtml(list.icons[line.dataset.sid]), old = line.nghIcon;
      line.classList.toggle('has-gh', !!html);
      if (old && old.html === html && line.contains(old.node)) return;
      if (old) old.node.remove();
      line.nghIcon = null;
      if (!html) return;
      const spot = root.document.createElement('span');
      spot.innerHTML = html;
      const node = spot.children[0];
      const open = (e) => {
        if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
        e.preventDefault();
        e.stopPropagation();                     // the line itself would open the chat
        openPanel(line.dataset.sid);
      };
      node.addEventListener('click', open);
      node.addEventListener('keydown', open);
      line.append(node);
      line.nghIcon = { html, node };
    });
  }

  async function askList() {
    if (!list.el) return;
    const sids = [...new Set([...list.el.querySelectorAll('[data-sid]')].map((r) => r.dataset.sid))].slice(0, MANY);
    const mine = ++list.turn;
    if (!sids.length) return;
    const got = await api('GET', '/github/icons', { sids: sids.join(',') });
    if (mine !== list.turn || !got.ok) return;   // a late answer never covers a newer one
    list.icons = got.icons || {};
    drawList();
  }

  /* Call again whenever the list was drawn anew. */
  function decorate(el) {
    list.el = el;
    drawList();
    if (!list.stop) {
      list.stop = repeat(LIST_MS, () => true, askList);
      on('naota:github-panel-changed', askList);
      on('naota:i18n', drawList);
    }
    return askList();
  }

  /* ---- the panel */

  /* Which buttons fit a repository right now, in the order they stand. */
  function buttonsOf(w) {
    const open = (w.review_open || []).length > 0, pull = !!w.pr_number;
    if (w.integ === 'merged') return pull ? ['see'] : [];
    const out = pull ? ['see'] : [], calm = !w.reviewing && !w.merging;
    if (open && !w.reviewing) out.push('fix', 'skip');
    if (calm && !open && ['green', 'no_ci'].includes(w.ci) && (['ready', 'merge_failed'].includes(w.integ) || (w.integ === 'pr_open' && w.ci === 'no_ci'))) out.push('merge');
    if (pull && calm) out.push('review');
    if (w.gate && w.gate.ship_failed) out.push('push');
    return out;
  }

  const CI = { none: 'gh.ci_none', pending: 'gh.ci_pending', running: 'gh.ci_running', green: 'gh.ci_green', red: 'gh.ci_red', no_ci: 'gh.ci_no_ci', cancelled: 'gh.ci_cancelled' };
  const INTEG = { no_pr: 'gh.in_no_pr', pr_open: 'gh.in_pr_open', ready: 'gh.in_ready', merged: 'gh.in_merged', conflict: 'gh.in_conflict', merge_failed: 'gh.in_merge_failed' };
  const DOING = { merge: 'gh.merging', skip: 'gh.merging', review: 'gh.reviewing', push: 'gh.pushing', fix: 'gh.review_fixing' };

  function checkHtml(check) {
    const end = String(check.conclusion || 'pending');
    return `<li class="gh-chk gh-chk-${esc(end.replace(/\W/g, ''))}">${link(check.url, esc(check.name))} · ${esc(end)}</li>`;
  }

  /* view: {doing: {repository: button}, notes: {repository: {text, bad}}, chosen, reviewers} */
  function jobHtml(w, view) {
    const part = w.gate && w.gate.review_partial;
    const name = w.full_name, note = view.notes[name] || {}, pressed = view.doing[name], found = w.review_open || [], blocks = w.integ === 'merged' ? [] : w.merge_block || [];
    const press = (act, key, cls) => button(act, t(key), { arg: name, cls, disabled: !!pressed });
    const make = {
      see: () => link(w.pr_url, esc(t('gh.open_pr', { n: w.pr_number })), 's-btn-ghost'),
      fix: () => press('fix', 'gh.review_fix', 's-btn'),
      skip: () => press('skip', 'gh.review_skip'),
      merge: () => press('merge', 'gh.merge', 's-btn'),
      review: () => `<span class="gh-rv-now"><select class="nhap-o" data-reviewer="${esc(name)}" data-key="who${esc(name)}" aria-label="${esc(t('gh.review_by'))}">
        <option value="">${esc(t('gh.review_default'))}</option>${(view.reviewers || []).map((r) =>
          `<option value="${esc(r.provider)}"${view.chosen[name] === r.provider ? ' selected' : ''}>${esc(r.label)}</option>`).join('')}</select>${press('review', 'gh.review_now')}</span>`,
      push: () => press('push', 'gh.push_again', 's-btn'),
    };
    const state = [w.integ === 'merged' ? '' : CI[w.ci] && t(CI[w.ci]), INTEG[w.integ] && t(INTEG[w.integ]), w.post_merge === 'red' && t('gh.st_post_red'),
      w.fix_rounds && t('gh.rounds', { n: w.fix_rounds })].filter(Boolean).join(' · ');
    const doing = w.merging ? DOING.merge : w.reviewing ? DOING.review : DOING[pressed];
    return `<section class="gh-row"><div class="gh-row-head"><b>${esc(name)}</b> <code>${esc(w.branch || '')}</code></div><div class="gh-row-state">${esc(state)}</div>
      ${warn(w.stuck_reason)}${blocks.length ? warn(`${t('gh.needs_person')} ${blocks.map((b) => `${b.path}${b.line ? `:${b.line}` : ''} (${b.kind})`).join(', ')}`) : ''}
      ${(w.checks_summary || []).length ? `<ul class="gh-checks">${w.checks_summary.map(checkHtml).join('')}</ul>` : ''}
      ${found.length ? `<div class="gh-findings"><b>${esc(t('gh.review_found', { n: found.length }))}</b><ul>${found.map((f) =>
        `<li><code>${esc(f.file)}:${esc(f.line)}</code> ${esc(f.problem)} (${esc(f.scenario)})</li>`).join('')}</ul></div>` : ''}
      ${part && w.gate.review_head === w.head_sha ? dim(t('ngh.review_partial', { cut: part.unread, skip: part.skipped })) : ''}
      ${row(...buttonsOf(w).map((a) => make[a]()), doing ? tell(t(doing)) : note.bad ? `<span class="khoa-tin" role="alert">${esc(note.text)}</span>` : tell(note.text))}</section>`;
  }

  async function openPanel(sid) {
    const view = { data: null, error: '', notes: {}, doing: {}, chosen: {}, reviewers: null, turn: 0 };
    let stop = () => {}, fast = null;
    const box = dialog(t('gh.detail_head'), { width: 640, cls: 'gh-detail-body', onClose: () => stop() });
    const draw = () => {
      if (!box.alive()) return;
      const { data } = view, work = (data && data.work) || [], queue = (data && data.queue) || [], at = box.body.scrollTop;
      paint(box.body, `${view.error ? warn(view.error) + button('retry', t('common.retry')) : ''}${data ? work.map((w) => jobHtml(w, view)).join('') || none(t('gh.no_work'))
        : view.error ? '' : busy(t('gh.loading'))}
        ${queue.length ? `<div class="gh-queue"><div class="gh-local-head">${esc(t('gh.queue_head'))}</div>${queue.map((q) =>
          `<div class="gh-local-row"><span class="gh-local-meta">${esc(q.text)}</span>${button('drop', t('gh.queue_cancel'), { arg: q.id })}</div>`).join('')}</div>` : ''}${warn(view.queueNote)}`);
      box.body.scrollTop = at;
      pace();
    };
    const load = async () => {
      const mine = ++view.turn;
      const got = await api('GET', `/github/session/${encodeURIComponent(sid)}`, { brain: (app.chat() || {}).brain });
      if (!box.alive() || mine !== view.turn) return;
      view.error = got.ok ? '' : got.error;
      if (got.ok) view.data = got;
      draw();
    };
    const pace = () => {
      const now = ((view.data && view.data.work) || []).some((w) => w.merging || w.reviewing || view.doing[w.full_name]);
      if (now === fast) return;
      fast = now;
      stop();
      stop = repeat(now ? BUSY_MS : LIST_MS, box.alive, load);
    };
    const base = `/github/session/${encodeURIComponent(sid)}`;
    const press = (act, path, extra) => async (node) => {
      const name = node.dataset.arg;
      view.doing[name] = act;
      view.notes[name] = {};
      draw();
      const got = await api('POST', base + path, { full_name: name, ...(extra ? extra(name) : {}) });
      delete view.doing[name];
      view.notes[name] = got.ok ? { text: got.reviewer ? t('gh.review_started', { who: got.reviewer }) : got.note } : { text: got.error, bad: true };
      emit('naota:github-panel-changed', { sid });
      draw();
      await load();
    };
    bind(box.body, {
      retry: load, merge: press('merge', '/merge'), push: press('push', '/push'), fix: press('fix', '/review/fix'), skip: press('skip', '/review/skip'),
      review: press('review', '/review', (name) => ({ provider: view.chosen[name] || '' })),
      drop: async (node) => {
        const got = await api('POST', `${base}/next`, { cancel: node.dataset.arg });
        view.queueNote = got.ok ? '' : got.error;
        await load();
      },
    });
    box.body.addEventListener('change', (e) => { if (e.target.dataset.reviewer) view.chosen[e.target.dataset.reviewer] = e.target.value; });
    draw();
    api('GET', '/github/reviewers').then((got) => { if (got.ok) { view.reviewers = got.items; draw(); } });
    await load();
    return box;
  }

  /* ---- two cells on a downloaded repository (XD6) */

  /* before: what the line says itself. Our pieces follow it in the same element, so that they wrap one by one. */
  function cells(stateEl, switchEl, line, brain, before = '') {
    let error = '', wait = false;
    const draw = () => {
      const piece = (good, icon, key) => `<span${good ? ' class="gh-on"' : ''}>${icon} ${esc(t(key))}</span>`;
      paint(stateEl, `${before}${piece(line.auto_merge, svg('branch'), line.auto_merge ? 'gh.auto_merge' : 'gh.auto_merge_off')}${
        line.review && line.review.on ? piece(true, app.icon('eye'), 'gh.review_on_meta') : ''}${warn(error)}`);
      paint(switchEl, toggle('auto', line.auto_merge, `${t('gh.auto_merge')}: ${line.full_name}`, wait));
      const whole = stateEl.closest('.gh-rrow');
      if (whole) whole.classList.toggle('off', !line.auto_merge);
    };
    bind(switchEl, { auto: async () => {
      const want = !line.auto_merge;
      line.auto_merge = want;
      wait = true;
      error = '';
      draw();
      const got = await api('POST', '/github/local/automerge', { brain, full_name: line.full_name, on: want ? 1 : 0 });
      wait = false;
      line.auto_merge = got.ok ? got.auto_merge : !want;         // never shows "off" while the server still merges
      error = got.ok ? '' : got.error;
      draw();
    } });
    draw();
  }

  /* ---- entries of the sheet (XD7) and the three dialogs behind them */

  const sheetItems = (line, brain, back) => [
    { label: t('gh.checks'), icon: 'square-terminal', run: () => openChecks(line, brain, back) },
    { label: t('gh.review'), icon: 'eye', run: () => openReview(line, brain, back) },
    { label: t('gh.metrics'), icon: 'chart-column', run: () => openNumbers(line, back) }];

  /* One command a line; one of several lines shows " \" at the end of each but the last. The server knows what was shown. */
  const commandsText = (items) => items.map((i) => i.run.split('\n').map((line, at, all) => (
    at === all.length - 1 || /\\*$/.exec(line)[0].length % 2 ? line : `${line} \\`)).join('\n')).join('\n');

  /* Loads, draws, saves, goes back to the table. What was typed stays when saving fails. html(view) draws the fields. */
  function settingsDialog(title, o) {
    const view = { data: null, error: '', wait: false };
    const box = dialog(title, { width: o.width, info: o.info, cls: o.cls });
    const draw = () => box.alive() && paint(box.body, view.data ? o.html(view) : view.error ? warn(view.error) + button('retry', t('common.retry')) : busy(t('gh.loading')));
    const take = (got) => { if (!box.alive()) return; view.error = got.ok ? '' : got.error; if (got.ok) view.data = got; draw(); };
    const leave = () => { box.close(); o.back(); };
    view.send = async (path, params) => {
      Object.assign(view, { wait: true, error: '' });
      draw();
      const got = await api('POST', path, params);
      view.wait = false;
      return got;
    };
    bind(box.body, { back: leave, retry: async () => take(await o.load()), ...(o.acts ? o.acts({ view, box, draw, take, leave }) : {}) });
    draw();
    return { box, view, ready: o.load().then(take) };
  }
  const ends = (view, ...more) => row(button('save', t('gh.save'), { cls: 's-btn', disabled: view.wait }), ...more, button('back', t('gh.cancel')), tell(view.error));

  function openChecks(line, brain, back) {
    const where = { brain, full_name: line.full_name }, path = '/github/local/checks';
    let typed = null;
    const it = settingsDialog(t('gh.checks_head', { name: line.full_name }), { width: 640, cls: 'noi-phieu gh-form', back, load: () => api('GET', path, where),
      html: (view) => `<div class="dong-truong"><label for="nghChecks">${esc(t('gh.checks_label'))}${app.info(t('gh.checks_how'))}</label>
        <textarea class="nhap-o gh-checks-box" id="nghChecks" rows="8" spellcheck="false" autocapitalize="off" data-key="cmd">${esc(typed ?? commandsText(view.data.checks))}</textarea></div>
        ${dim(t(view.data.custom ? 'gh.checks_custom' : 'gh.checks_suggested'))}${ends(view, button('reset', t('gh.checks_reset'), { disabled: view.wait }))}`,
      acts: ({ view, box, draw, take, leave }) => ({
        save: async () => {
          typed = box.body.querySelector('textarea').value;
          const got = await view.send(path, { ...where, commands: typed });
          if (got.ok) { if (box.alive()) leave(); } else { view.error = got.error; draw(); }
        },
        reset: async () => {
          const got = await view.send(path, { ...where, reset: 1 });
          if (got.ok) typed = null;
          take(got);
        },
      }) });
    it.box.body.addEventListener('input', (e) => { typed = e.target.value; });
    return it;
  }

  /* Switch and model count only once saved. */
  function openReview(line, brain, back) {
    const want = { on: false, provider: '', ...(line.review || {}) };
    const it = settingsDialog(t('gh.review_head', { name: line.full_name }), { width: 560, cls: 'noi-phieu gh-form', back, load: () => api('GET', '/github/reviewers'),
      html: (view) => {
        const { items } = view.data, at = want.provider;
        return `<div class="gh-rv-line"><span>${esc(t('gh.review_switch'))}${app.info(t('gh.review_how'))}</span>${toggle('on', want.on, t('gh.review_switch'), view.wait)}</div>
          <div class="dong-truong"><label for="nghReviewer">${esc(t('gh.review_by'))}</label><select class="nhap-o" id="nghReviewer" data-key="who"${view.wait ? ' disabled' : ''}>
          <option value="">${esc(t('gh.review_default'))}</option>${at && !items.some((i) => i.provider === at) ? `<option value="${esc(at)}" selected>${esc(t('ngh.reviewer_gone', { name: at }))}</option>` : ''}
          ${items.map((i) => `<option value="${esc(i.provider)}"${i.provider === at ? ' selected' : ''}>${esc(i.label)}</option>`).join('')}</select></div>${ends(view)}`;
      },
      acts: ({ view, box, draw, leave }) => ({
        on: () => { want.on = !want.on; draw(); },
        save: async () => {
          const got = await view.send('/github/local/review', { brain, full_name: line.full_name, on: want.on ? 1 : 0, provider: want.provider });
          if (got.ok) { line.review = got.review; if (box.alive()) leave(); } else { view.error = got.error; draw(); }
        },
      }) });
    it.box.body.addEventListener('change', (e) => { want.provider = e.target.value; });
    return it;
  }

  function numbersHtml(rows) {
    if (!rows.length) return none(t('gh.m_none'));
    const cols = [['gh.m_model', (r) => [r.engine, r.model].filter(Boolean).join(' · ') || '?'], ['gh.m_jobs', (r) => r.jobs], ['gh.m_first', (r) => `${r.first_push_green_pct}%`],
      ['gh.m_rounds', (r) => r.avg_fix_rounds], ['gh.m_findings', (r) => r.review_findings], ['gh.m_minutes', (r) => r.avg_minutes]];
    return `<div class="gh-table-wrap" tabindex="0"><table class="gh-table"><thead><tr>${cols.map(([k]) => `<th scope="col">${esc(t(k))}</th>`).join('')}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${cols.map(([, f]) => `<td>${esc(f(r))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }

  const openNumbers = (line, back) => settingsDialog(t('gh.metrics_head', { name: line.full_name }), { width: 680, info: t('gh.metrics_how'), back,
    load: () => api('GET', '/github/local/metrics', { full_name: line.full_name }), html: ({ data }) => numbersHtml(data.rows) + row(button('back', t('gh.back'))) });

  NGH.work = { iconHtml, iconText, decorate, buttonsOf, jobHtml, openPanel, cells, sheetItems, commandsText, numbersHtml, openChecks, openReview, openNumbers };
  if (typeof module !== 'undefined') module.exports = NGH;
}(typeof window !== 'undefined' ? window : globalThis));
