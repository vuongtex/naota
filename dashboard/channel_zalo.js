// Zalo OA extras: proving the web domain, and granting access through Zalo's own page in another tab.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc } = kit;

  const POLL_MS = 2000;
  const LIMIT_MS = 15 * 60 * 1000; // how long the server keeps a sign-in waiting

  const warn = (words) => `<span class="bot-canh">${esc(words)}</span>`;

  // ---- domain proof ----
  function siteHtml(k, site) {
    return `<div class="ht-zo-site" data-key="zo-site"><b>${k.T('ht.zo_site_lb')}</b><div class="bot-hang"><input id="htZoSite" type="text" autocomplete="off" spellcheck="false"`
      + ` placeholder="${k.T('ht.zo_site_ph')}" aria-label="${k.T('ht.zo_site_lb')}" value="${esc(site.text)}">`
      + k.btn('s-btn-ghost', { text: k.t('ht.zo_site_luu'), attrs: 'id="htZoSiteLuu"', off: site.busy }) + '</div>'
      + `<div id="htZoSiteNote" role="status">${site.err ? warn(site.err) : (site.file ? k.T('ht.zo_site_da', { file: site.file }) : '')}</div></div>`;
  }

  async function saveSite(k, ports, site, paint) {
    const code = site.text.trim();
    if (!code || site.busy) return;
    site.busy = true;
    paint();
    try {
      site.file = (await ports.api('/zalo-oa/site-verification', { method: 'POST', json: { code } })).file;
      site.err = '';
    } catch (e) { site.err = k.why(e); }
    site.busy = false;
    paint();
  }

  // ---- access through Zalo ----
  function grantHtml(k, o) {
    const hint = k.info('zalo-' + (o.again ? 'again' : 'new'), k.t(o.again ? 'ht.zo_oauth_lai_hd' : 'ht.zo_oauth_hd'));
    const button = k.btn(o.again ? 's-btn-ghost' : 's-btn', { text: k.t(o.again ? 'ht.zo_oauth_lai' : 'ht.zo_oauth_nut'), attrs: 'id="htZoOauth"', off: o.busy });
    return `<div class="${o.again ? 'bot-nhac ' : ''}hthoai-zo-oauth" data-key="zo-grant">`
      + (o.again ? '' : `<b>${k.T('ht.zo_oauth_cb')}</b> <code>${esc(o.redirect)}</code>`)
      + `<div>${button}${hint.button}</div>${hint.panel}<div id="htZoOauthNote" role="status">${o.note}</div></div>`;
  }

  // o: {credentials(), needKey, accountId, brain, label(), draw(busy, noteHtml), done(account)}
  // One run at a time: pressing again while Zalo's page is open starts over.
  function createGrant(k, ports, o) {
    const { t } = k;
    let life = kit.scope();
    let busy = false;
    let run = 0;

    const say = (html, working) => { busy = !!working; o.draw(busy, html); };

    async function start() {
      if (busy) return;
      const credentials = o.credentials();
      if (o.needKey && !credentials) { say(warn(t('ht.zo_oauth_can_khoa'))); return; }
      life.dispose();
      life = kit.scope();
      const mine = ++run;
      const tab = ports.openTab(); // right inside the press, or the browser blocks it
      if (tab) { try { tab.opener = null; } catch (_) { /* already cut */ } }
      say(esc(t('ht.zo_oauth_dang')), true);
      try {
        const r = await ports.api('/zalo-oa/oauth/start', {
          method: 'POST', json: { credentials, account_id: o.accountId || '', brain: o.brain, label: o.label() },
        });
        if (mine !== run) { if (tab) tab.close(); return; }
        if (!/^https:\/\//i.test(r.url || '')) throw new Error(t('ht.zo_oauth_het'));
        let link = '';
        if (tab && !tab.closed) tab.location.href = r.url;
        else link = ` <a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(t('ht.zo_oauth_mo'))} ↗</a>`;
        say(esc(t('ht.zo_oauth_cho')) + link);
        wait(mine, r.state, Date.now());
      } catch (e) {
        if (tab) tab.close();
        if (mine === run) say(warn(k.why(e)));
      }
    }

    function wait(mine, state, since) {
      life.after(POLL_MS, async () => {
        let r = { status: 'pending' };
        try { r = await ports.api('/zalo-oa/oauth/result?state=' + encodeURIComponent(state)); } catch (_) { /* a shaky line does not cost the sign-in */ }
        if (mine !== run) return;
        if (r.status === 'ready') { finish(mine, state, r); return; }
        if (r.status !== 'pending' || Date.now() - since >= LIMIT_MS) { say(warn(r.error || t('ht.zo_oauth_het'))); return; }
        wait(mine, state, since);
      });
    }

    async function finish(mine, state, r) {
      say(esc(t('ht.zo_oauth_luu', { oa: r.oa_name || r.oa_id || '' })), true);
      try {
        const { account } = await ports.api('/zalo-oa/oauth/finish', { method: 'POST', json: { state } });
        o.done(account);
      } catch (e) { if (mine === run) say(warn(k.why(e))); }
    }

    return { start, stop() { run++; life.dispose(); } };
  }

  const api = { siteHtml, saveSite, grantHtml, createGrant, warn };
  root.ChannelZalo = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
