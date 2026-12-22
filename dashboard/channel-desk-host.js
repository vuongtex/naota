/* Puts the channel desk (channel-desk.js) on the Channels tab of the Chatbot page.
 * window.NaotaChannelDeskHost = { open, sync, close, count }
 * The page hands over the helpers it already owns; this file turns them into the desk's ports
 * and makes sure only one desk is alive, so leaving and coming back never doubles a press. */
(function (root) {
  'use strict';

  const WHO_COLOURS = { you: 'var(--ib-you)', ai: 'var(--ib-ai)', owner: 'var(--ib-owner)' };
  const QUIET_COLOUR = 'var(--ib-log)';
  const ICON_NAMES = { plus: 'plus', back: 'arrow-left', chat: 'messages-square' };

  let live = null; // { page, box, tab, loaded } of the desk on screen

  const listed = (page) => (page.accounts() || []).filter((a) => a && a.account_key);

  /** A fresh element around markup the page's own helpers produce (logos, icons, avatars). */
  function holder(tag, cls, markup) {
    const node = document.createElement(tag);
    node.className = cls;
    if (markup) node.innerHTML = markup;
    return node;
  }

  const chatLabel = (chat) => chat.title || chat.customer_name || chat.external_chat_id || '?';

  /** The desk names a place by its id; the server files the chats under the account key. */
  function chatListPath(path, page) {
    const cut = path.indexOf('?');
    if (cut < 0 || path.slice(0, cut) !== '/conversations') return path;
    const query = new URLSearchParams(path.slice(cut + 1));
    const place = listed(page).find((a) => String(a.id) === query.get('account_ids'));
    if (!place) return path;
    query.set('account_ids', place.account_key);
    return '/conversations?' + query.toString();
  }

  function portsFor(state) {
    const page = state.page;
    return {
      api: (method, path, form) => page.api(chatListPath(path, page),
        method === 'GET' ? undefined : { method, body: page.fd(form || {}) }),
      toast: (text, undo) => page.toast(text, undo),
      // null until the list arrived once: a load that failed must not read as "no channels".
      accounts: () => (state.loaded ? listed(page) : null),
      reloadAccounts: () => Promise.resolve(page.reloadAccounts()).then(() => { state.loaded = true; }),
      waiting: () => page.youByAcc() || {},
      brain: () => ({ id: page.brain(), name: page.brainName(), all: !!page.allBrains() }),
      setAllBrains: (on) => page.setAllBrains(on),
      channel: (code) => ({ name: page.channelName(code), logo: holder('span', 'chdh-logo', page.logo(code, '24px')),
        personal: (page.channel(code) || {}).kind === 'account' }),
      avatar: (chat) => holder('span', 'chdh-ava hthu-v5', page.avatar(chat, chatLabel(chat))),
      handler: (chat) => ({ text: root.NaotaInboxV5 ? root.NaotaInboxV5.whoSentence(chat) : '',
        color: WHO_COLOURS[chat.who] || QUIET_COLOUR }),
      icon: (name) => holder('span', 'chdh-icon', page.ic(ICON_NAMES[name] || name)),
      accountCard: (account) => {
        const wrap = holder('div', 'chdh-card hthu-v5');
        const card = page.accountCard(account);
        if (card) wrap.append(card);
        return wrap;
      },
      connect: () => page.addAccount(),
      openChat: (chat) => page.openChat(chat.id),
      openBot: (id) => page.openBot(id),
    };
  }

  /** Draw the tab into `pane`. `page` is the helper set the Chatbot page gives its tabs. */
  function open(pane, page) {
    close();
    const box = holder('div', 'chdh-box');
    pane.replaceChildren(box);
    const state = { page, box, tab: null, loaded: listed(page).length > 0 };
    live = state;
    const ports = portsFor(state);
    state.tab = root.NaotaChannelDesk.mount(box, ports);
    ports.reloadAccounts().then(
      () => { if (live === state) state.tab.refresh(); },
      (err) => { if (live === state) page.toast(root.t('chd.loadFailed', { error: String((err && err.message) || err) })); },
    );
  }

  /** The page calls this each time it has loaded the account list. */
  function sync() {
    if (!live) return;
    if (!live.box.isConnected) {
      close();
      return;
    }
    live.loaded = true;
    live.tab.refresh();
  }

  /** The owner left the tab: let go of every listener and popup. */
  function close() {
    if (!live) return;
    const gone = live;
    live = null;
    gone.tab.destroy();
  }

  /** The number on the tab outside; works before the tab was ever opened. */
  const count = (accounts) => root.NaotaChannelDesk.countAttention(accounts || []);

  root.NaotaChannelDeskHost = { open, sync, close, count };
})(typeof window !== 'undefined' ? window : globalThis);
