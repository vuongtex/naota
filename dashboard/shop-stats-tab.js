/* The Chatbot page shows its Stats tab through this file.
 * window.NaotaShopStatsTab.render(pane, host) draws shop-stats.js into the pane. `host` is what the page hands to
 * its sub tabs: api(path, init), fd(fields), toast(text), ic(name), logo(channel, size), goWho(code).
 * window.NaotaShopStatsTab.leave() ends the tab that is showing. The page calls it before it empties the pane, so a
 * tab the owner left never keeps listening. */
(function (root) {
  'use strict';

  let showing = null;

  function leave() {
    const tab = showing;
    showing = null;
    if (tab) tab.destroy();
  }

  function render(pane, host) {
    leave();
    const stats = root.NaotaShopStats;
    if (!stats) throw new Error(root.t('cs.mod_not_ready', { ten: 'shop-stats.js' }));
    showing = stats.mount(pane, {
      api: (path, form) => (form ? host.api(path, { method: 'POST', body: host.fd(form) }) : host.api(path)),
      // The page's toast takes an Undo action second, so only the words go through.
      toast: (text) => host.toast(text),
      icon: (name) => host.ic(name),
      logo: (channel) => host.logo(channel, '18px'),
      openWaiting: () => host.goWho('you'),
    });
  }

  root.NaotaShopStatsTab = { render, leave };
})(window);
