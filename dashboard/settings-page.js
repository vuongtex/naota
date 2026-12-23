// The frame of the Settings page: four tabs and what goes where. The block
// #quickSet belongs to the HTML page; we only move it in and back out.
(function () {
  'use strict';
  const kit = window.NaotaPageKit, { html, t } = kit, blocks = window.NaotaSettingsGeneral;
  const TABS = [
    ['general', () => t('settings.tab.general')], ['voice', () => t('settings.tab.voice')],
    ['pet', () => t('settings.tab.pet')], ['usage', () => t('settings.tab.usage')],
  ];
  let lastRead = null; // settings from the last good read of this visit
  let quick = null; // #quickSet itself, held so that a wiped page cannot lose it
  let extrasFresh = false; // domain and logo already read again since entering
  let byKeyboard = false;

  const attempt = run => { try { const p = run(); if (p && p.catch) p.catch(() => {}); } catch { /* another unit's trouble */ } };
  const currentTab = () => {
    const store = window.Alpine && window.Alpine.store('nav');
    const asked = store && store.settingsTab;
    return TABS.some(([id]) => id === asked) ? asked : 'general';
  };

  function giveBack() {
    const holder = document.getElementById('quickSetHolder');
    if (quick && holder && quick.parentNode !== holder) holder.append(quick);
  }
  // The app calls this before it replaces the page or leaves Settings.
  function leave() { giveBack(); extrasFresh = false; }

  function borrow(slot, tab) {
    quick = quick || document.getElementById('quickSet');
    if (!quick) return;
    slot.append(quick);
    quick.hidden = false;
    for (const part of quick.querySelectorAll('[data-settings-section]')) part.hidden = part.dataset.settingsSection !== tab;
    if (!extrasFresh && window.__naotaRefreshExtras) attempt(() => window.__naotaRefreshExtras());
    extrasFresh = true;
    if (window.__naotaRefreshAuthRow) attempt(() => window.__naotaRefreshAuthRow());
  }

  function drawGeneral(panel, settings, deps) {
    const ctx = { settings, deps };
    const add = (host, name) => { const el = document.createElement('div'); el.className = name || ''; host.append(el); return el; };
    const size = add(panel, 'caidat-nhom soviec-hop'); // the size box brings no frame of its own
    if (window.NaotaNapCham) attempt(() => window.NaotaNapCham.goi('textsize', () => window.NaotaTextSizeBox.render(size)));
    blocks.machine(blocks.group(panel, () => t('settings.grp_system'), () => t('settings.grp_system_sub'), 'cds-flush').body, ctx);
    const grid = add(blocks.group(panel, () => t('settings.grp_ui'), () => t('settings.grp_ui_sub'), 'cds-cards').body, 'cds-grid');
    blocks.brainMap(add(grid), ctx);
    blocks.cleanUp(add(grid), ctx);
    blocks.imageMark(add(grid));

    borrow(add(panel), 'general');
    const first = quick && quick.querySelector('#dapNguChua');
    if (first) {
      first.replaceChildren();
      const theme = add(first);
      if (deps.drawTheme) attempt(() => deps.drawTheme(theme));
      blocks.languageAndZone(add(first), ctx);
    }

    if (!deps.drawAutostart) return;
    const auto = blocks.group(panel, () => t('settings.grp_autostart'), () => t('settings.grp_autostart_sub'));
    auto.box.hidden = true;
    attempt(async () => { auto.box.hidden = !await deps.drawAutostart(auto.body); });
  }

  // deps: go(page, tab), readSettings(), save(section, data), toast(text, isError), brain(),
  // showGraph(on), drawTheme(el), fillVoice(settings), drawPet(el), drawUsage(el),
  // drawAutostart(el) -> supported?, openSecurity(), confirm(text), isCurrent()
  async function render(container, deps) {
    giveBack();
    const tab = currentTab(), root = document.createElement('div');
    root.className = 'cds-page'; // full width for the tabs; the column is below them
    const tabsAt = document.createElement('div'), panel = document.createElement('div');
    tabsAt.className = 'cds-tabs-at';
    panel.id = 'cdsPanel';
    panel.className = 'caidat-trang cds-panel';
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', `cdsTab-${tab}`);
    root.append(tabsAt, panel);
    container.replaceChildren(root);

    const open = id => { if (id !== tab) deps.go('settings', id); };
    const tabs = kit.view(tabsAt, 'cds-tabs', v => {
      v.root.setAttribute('aria-label', t('page.settings.label'));
      return html`${TABS.map(([id, label]) => html`<button type="button" role="tab"
      class="cds-tab" id="cdsTab-${id}" data-fast data-do="tab" data-id="${id}" aria-controls="cdsPanel"
      aria-selected="${String(id === tab)}" tabindex="${id === tab ? 0 : -1}">${label()}</button>`)}`;
    }, { tab: el => open(el.dataset.id) });
    tabs.root.setAttribute('role', 'tablist');
    tabs.root.addEventListener('keydown', ev => {
      const here = TABS.findIndex(([id]) => id === tab);
      const to = { ArrowLeft: here - 1, ArrowRight: here + 1, Home: 0, End: TABS.length - 1 }[ev.key];
      if (to === undefined) return;
      ev.preventDefault();
      byKeyboard = true;
      open(TABS[(to + TABS.length) % TABS.length][0]);
    });
    const chosen = tabs.root.querySelector('[aria-selected="true"]');
    if (byKeyboard) chosen.focus({ preventScroll: true });
    byKeyboard = false;
    if (chosen.scrollIntoView) chosen.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    attempt(() => window.NaotaTwoFactor && window.NaotaTwoFactor.fillOldRow({ open: deps.openSecurity }));

    let trouble = false;
    const waiting = kit.view(panel, '', () => (trouble
      ? html`<div class="khungtrang-placeholder" role="status">${t('app.err_net')}</div>` : kit.loading()));
    let settings = null;
    try { settings = await deps.readSettings(); } catch { /* the last good one serves */ }
    // Slow news of a tab or page already left must not cover what is shown now.
    if (!root.isConnected || (deps.isCurrent && !deps.isCurrent())) return;
    if (settings) lastRead = settings;
    settings = lastRead;
    if (!settings) { trouble = true; return waiting.draw(); }
    panel.replaceChildren();
    const body = panel.appendChild(document.createElement('div'));
    if (tab === 'general') drawGeneral(panel, settings, deps);
    else if (tab === 'voice') { borrow(body, 'voice'); if (deps.fillVoice) attempt(() => deps.fillVoice(settings)); }
    else if (tab === 'pet') attempt(() => deps.drawPet(body));
    else attempt(() => deps.drawUsage(body));
  }

  window.NaotaSettingsPage = {
    render, leave, languages: blocks.languages, languageToSave: blocks.languageToSave,
  };
})();
