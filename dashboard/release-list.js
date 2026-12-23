// The list of releases, twenty at a time, and the store both it and the
// version card read from, so the two can never tell different stories.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit;
  const PER_PAGE = 20;
  const PULL = 'docker compose up -d --pull always';

  // ---- one answer per page, asked once

  let pages = new Map();
  const forget = () => { pages = new Map(); };
  // The reply of the server for one page; a failed one is not remembered.
  function page(number, refresh) {
    if (refresh) forget();
    if (!pages.has(number)) {
      const store = pages;
      const asked = kit.call(`/changelog?limit=${PER_PAGE}&offset=${number * PER_PAGE}${refresh ? '&refresh=1' : ''}`)
        .then(reply => { if (!reply.ok) store.delete(number); return reply; });
      store.set(number, asked);
    }
    return pages.get(number);
  }

  // ---- hand-written Markdown: bold and code only, links keep their label

  function inline(text) {
    return String(text).split(/(`[^`]+`|\*\*.+?\*\*|!?\[[^\]]*\]\([^)]*\))/).map(part => {
      if (/^`[^`]+`$/.test(part)) return html`<code>${part.slice(1, -1)}</code>`;
      if (/^\*\*.+\*\*$/.test(part)) return html`<b>${inline(part.slice(2, -2))}</b>`;
      const link = /^!?\[([^\]]*)\]\([^)]*\)$/.exec(part);
      return link ? html`${inline(link[1])}` : html`${part.replace(/\*\*|`/g, '')}`;
    });
  }

  const ICONS = [
    [/^(thêm mới|added)$/, 'sparkles'], [/^(sửa lỗi|fixed)$/, 'wrench'], [/^(cải thiện|improved)$/, 'zap'],
    [/^(bảo mật|security)$/, 'lock'], [/^(tài liệu|docs)$/, 'book-open'],
  ];
  function iconOf(title) {
    const known = ICONS.find(([names]) => names.test(String(title).trim().normalize('NFC').toLowerCase()));
    return known ? kit.ic(known[1]) : '•';
  }
  const section = s => html`<section class="upd-group"><h4>${s.title}</h4><ul class="upd-items">${s.items.map(item =>
    html`<li><span class="upd-bullet" aria-hidden="true">${iconOf(s.title)}</span><span>${inline(item)}</span></li>`)}</ul></section>`;
  const release = r => html`<article class="upd-release ${r.is_current ? 'upd-now' : r.installed ? '' : 'upd-ahead'}">
    <h3 class="upd-version">v${r.version} <span class="upd-date">${r.date}</span>
      ${r.is_current ? html`<span class="upd-tag upd-tag-ok">${t('cs.cl_current')}</span>`
        : !r.installed && html`<span class="upd-tag upd-tag-new">${t('cs.cl_new')}</span>`}</h3>
    ${(r.sections || []).length ? r.sections.map(section) : html`<p class="theg-phu">${t('cs.cl_no_detail')}</p>`}</article>`;

  function render(host, deps = {}) {
    let number = 0, data = null, failed = false, turn = 0;

    const pager = () => {
      const last = Math.ceil(data.total / PER_PAGE);
      const step = (to, label) => html`<button type="button" class="upd-turn" data-fast data-do="go" data-id="${to}" ${
        to < 0 || to >= last ? kit.raw('disabled') : ''}>${label}</button>`;
      return last > 1 && html`<nav class="upd-pager">${step(number - 1, `‹ ${t('cs.cl_newer')}`)}
        <span>${t('cs.cl_pg_info', { trang: number + 1, tong: last, so: data.total })}</span>
        ${step(number + 1, `${t('cs.cl_older')} ›`)}</nav>`;
    };
    const draw = () => {
      if (!data) {
        return failed ? html`<div class="khungtrang-placeholder" role="status">${t('cs.cl_load_err')}</div>`
          : html`<div class="pg-loading pg-page" role="status">${t('cs.cl_loading')}</div>`;
      }
      if (!data.total) {
        return html`<div class="khungtrang-placeholder">${t('cs.cl_empty_a')} <code>CHANGELOG.md</code> ${t('cs.cl_empty_b')}</div>`;
      }
      return html`<div class="upd-head" tabindex="-1"><span>${t('cs.cl_installed')} <b>v${data.current}</b></span>
          ${data.update_available ? html`<span class="upd-pill upd-pill-new">${t('cs.cl_badge_new', { ver: data.latest })}</span>`
            : html`<span class="upd-pill upd-pill-ok">${t('cs.cl_badge_ok')}</span>`}</div>
        ${data.update_available && html`<p class="upd-hint">${t('cs.cl_upnote_a')} <b>Redeploy</b> ${t('cs.cl_upnote_b')} ${kit.code(PULL)}.</p>`}
        <div class="upd-releases">${data.releases.map(release)}</div>${pager()}`;
    };

    async function show(to, moved) {
      const mine = ++turn; // of two quick presses only the last one is drawn
      const reply = await page(to);
      if (mine !== turn || !list.alive()) return;
      if (reply.ok) { data = reply.data; number = to; failed = false; } else { data = null; failed = true; }
      list.draw();
      const head = moved && list.root.querySelector('.upd-head');
      if (head) { head.focus({ preventScroll: true }); if (head.scrollIntoView) head.scrollIntoView({ block: 'start' }); }
    }
    const list = kit.view(host, 'upd-list', draw, { go: el => show(Number(el.dataset.id), true) }, deps.isCurrent);
    return { show, ready: show(0) };
  }

  window.NaotaReleaseList = { render, page, forget, inline, PULL };
})();
