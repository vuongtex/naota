/* The Chatbot page: four tabs, the pulse that keeps the inbox fresh, and the names other files call. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, L = I.list, T = I.thread;
  const G = I.page = {};

  const TABS = [
    ["inbox", "messages-square", "ib.tab_inbox", "ib.who_you"],
    ["bot", "headset", "ht.tab_bot"],
    ["kenh", "plug", "ib.tab_kenh", "ib.kn_jobs"],
    ["thongke", "chart-column", "ib.tab_stats"],
  ];
  const tabId = (id) => (id === "chatbot" ? "bot" : TABS.some((x) => x[0] === id) ? id : "");

  let page = null, body = null, tab = "inbox", watcher = null, waiting = null;
  const parts = { bot: () => root.NaotaChatbots, kenh: () => root.NaotaChannelDeskHost, thongke: () => root.NaotaShopStatsTab };

  // ---- Head
  function tabCount(id) {
    if (id === "inbox") { const c = I.shop.counts || {}; return c.you_total ?? c.you ?? 0; }
    if (id !== "kenh" || !parts.kenh() || !parts.kenh().count) return 0;
    try { return parts.kenh().count(I.shop.accounts) || 0; } catch (_) { return 0; }
  }
  function drawHead() {
    if (!page) return;
    I.draw(page.querySelector(".hthoai-tde"), h`${ic("messages-square")}<span>${t("page.conversations.label")}</span>`);
    I.draw(page.querySelector(".ht-tabs"), h`${TABS.map(([id, icon, key, hint]) => {
      const n = tabCount(id), name = t(key);
      return h`<button type="button" class="hthoai-the2${id === tab && " on"}" data-t="${id}" title="${name}"${at("aria-current", id === tab && "page")}>${ic(icon)}<span class="ht-tab-t">${name}</span>${n > 0 && h`<span class="hthoai-huy" title="${t(hint)}">${n}</span>`}</button>`;
    })}`);
  }
  G.countsChanged = drawHead;
  /* The desk draws its own numbers, so it is told when they moved. */
  G.syncDesk = () => {
    if (page && tab === "kenh" && parts.kenh() && parts.kenh().sync) parts.kenh().sync();
  };
  G.accountsChanged = (changed) => {
    drawHead();
    // The first list may have been asked with accounts that no longer exist.
    if (L.st.f && L.liveAccs().join() !== L.st.accs) L.choose();
    else L.draw();
    if (changed && page) {
      T.draw();
      G.syncDesk();
    }
  };

  // ---- Tabs
  function leaveTab() {
    G.closeFloating();
    if (tab === "inbox") {
      I.mic.cancel();
      L.unmount();
      I.side.unmount();
      T.unmount();
    }
    const part = parts[tab] && parts[tab]();
    const bye = part && (part.close || part.leave);
    if (bye) try { bye.call(part); } catch (err) { root.console.error(err); }
  }
  G.closeFloating = () => {
    I.menu.close();
    I.pops.close();
    I.mode.closeSheet();
    I.act.closeProfile();
  };

  function fillTab() {
    body.textContent = "";
    if (tab === "inbox") { mountInbox(); return; }
    let host = body;
    if (tab === "bot") {
      body.innerHTML = '<div class="ht-tab-bot"><div class="ht-bot-ds"></div></div>';
      host = body.querySelector(".ht-bot-ds");
    }
    const part = parts[tab](), mine = tab;
    const fail = (err) => { if (tab === mine && host.isConnected) host.innerHTML = String(I.blank("triangle-alert", h`<b>${(err && err.message) || String(err)}</b>`)); };
    if (!part) { host.innerHTML = String(h`<div class="hthoai-trong">${t("cs.mod_not_ready", { ten: I.ports.partFile(tab) })}</div>`); return; }
    try {
      const work = tab === "bot" ? part.render(host) : tab === "kenh" ? part.open(host, G.tools) : part.render(host, G.tools);
      if (work && work.catch) work.catch(fail);
    } catch (err) { fail(err); }
  }

  function mountInbox() {
    body.innerHTML = '<div class="hthoai-bao hthu-v5"><div class="hthoai-than"><div class="hthoai-listcol"></div><div class="hthoai-luong"></div><div class="hthoai-tin2" hidden></div></div></div>';
    const frame = body.querySelector(".hthoai-bao");
    L.mount(body.querySelector(".hthoai-listcol"), frame);
    I.side.mount(body.querySelector(".hthoai-tin2"));
    T.mount(body.querySelector(".hthoai-luong"), frame);
    I.ai.resume();
  }

  G.selectTab = (id) => {
    id = tabId(id);
    if (!id || (id === tab && page)) return;
    if (page) leaveTab();
    tab = id;
    if (!page) return;
    drawHead();
    fillTab();
    pulse.back();
  };

  // ---- Page life
  G.render = (host) => {
    if (page) G.leave();
    host.innerHTML = '<div class="khungtrang-phan hthoai-trang"><div class="hthoai-tren"><div class="hthoai-tde"></div><div class="ht-tabs"></div></div><div class="ht-tab-body"></div></div>';
    page = host.querySelector(".hthoai-trang");
    body = page.querySelector(".ht-tab-body");
    I.on(page.querySelector(".ht-tabs"), "click", (e) => {
      const b = e.target.closest("[data-t]");
      if (b) G.selectTab(b.dataset.t);
    });
    const place = waiting;
    waiting = null;
    if (place && (tabId(place.tab) || inInbox(place))) tab = inInbox(place) ? "inbox" : tabId(place.tab);
    drawHead();
    fillTab();
    I.reloadAccounts().catch(() => {});
    if (place && inInbox(place)) goPlace(place);
    else L.refresh();              // also from another tab: the number on the inbox tab comes with it
    if (T.current() && !(place && place.conv != null)) T.refresh();
    if (root.MutationObserver) {
      watcher = new root.MutationObserver(() => { if (page && !page.isConnected) G.leave(); });
      watcher.observe(document.body, { childList: true, subtree: true });
    }
    pulse.start();
  };
  /* Nobody announces that the page is left: its own frame going away is the sign. */
  G.leave = () => {
    if (!page) return;
    leaveTab();
    pulse.stop();
    if (watcher) watcher.disconnect();
    watcher = page = body = null;
  };

  const inInbox = (o) => o.conv != null || o.bot_id != null || !!o.account_key || !!o.channel;
  /* One chat, or the list cut down to one bot, account or channel; every other filter goes. */
  function goPlace(o) {
    L.only(o.conv != null ? {} : o.bot_id != null ? { bot: String(o.bot_id) }
      : o.account_key ? { accs: [String(o.account_key)] } : { channel: String(o.channel) });
    if (o.conv != null) T.open(o.conv);
  }
  G.go = (o = {}) => {
    if (!page) {
      waiting = o;
      I.ports.goPage();
      return;
    }
    if (!inInbox(o)) { G.selectTab(o.tab); return; }
    G.closeFloating();
    G.selectTab("inbox");
    goPlace(o);
  };
  G.chooseTab = (id, keepOnly) => {
    if (page || !tabId(id)) { G.selectTab(id); return; }
    tab = tabId(id);
    if (!keepOnly) I.ports.goPage();
  };

  G.makeBot = (c) => {
    const acc = I.accountOf(c);
    G.selectTab("bot");
    document.dispatchEvent(new root.CustomEvent("naota:chatbot-new", { detail: { account_id: acc ? acc.id : "" } }));
  };

  // ---- The pulse: told by the live line when there is one, asking by itself when there is not
  const GAP_MS = 1500, BEAT_MS = 3500, SURE_MS = 55000;
  const pulse = {
    news: { ids: new Set(), all: false, any: false }, timer: 0, beat: 0, last: 0, polled: 0, running: false,
    start() {
      this.stop();
      this.polled = Date.now();
      this.beat = setInterval(() => this.onBeat(), BEAT_MS);
    },
    stop() { clearInterval(this.beat); clearTimeout(this.timer); this.timer = 0; },
    onBeat() {
      if (page && !page.isConnected) { G.leave(); return; }
      if (!I.ports.live() || Date.now() - this.polled >= SURE_MS) this.note([], true);
      else if (this.news.any) this.soon();
    },
    note(ids, all) {
      ids.forEach((id) => this.news.ids.add(String(id)));
      this.news.all = this.news.all || all;
      this.news.any = true;
      this.soon();
    },
    soon() {
      if (!page || this.timer || !this.news.any) return;
      this.timer = setTimeout(() => { this.timer = 0; this.run(); }, Math.max(0, this.last + GAP_MS - Date.now()));
    },
    /* Work is kept, not lost, while nobody looks. */
    held: () => document.hidden || !I.isShown(page) || !["inbox", "kenh"].includes(tab) || !!document.querySelector(".hthoai-hop2"),
    async run() {
      if (!page || this.running || this.held()) return;
      const news = this.news;
      if (tab === "kenh") {
        this.last = this.polled = Date.now();
        this.running = true;
        news.any = false;           // what the inbox missed stays noted until it is shown again
        try { await G.tools.reloadAccounts(); } catch (_) { /* old numbers stay */ }
      } else {
        this.news = { ids: new Set(), all: false, any: false };
        this.last = Date.now();
        if (news.all) this.polled = this.last;
        this.running = true;
        const cur = T.current();
        await Promise.all([L.refresh(), cur && (news.all || news.ids.has(cur)) && T.refresh()]).catch(() => {});
      }
      this.running = false;
      this.soon();
    },
    back() {
      if (tab === "inbox" && (this.news.all || this.news.ids.size)) this.news.any = true;
      this.soon();
    },
  };
  G.pulse = pulse;
  G.changed = (ids, all = false) => pulse.note(ids, all);
  /* After the owner's own act: the open chat at once, the list at the next beat. */
  G.acted = (id) => {
    if (T.current() === String(id)) T.refresh();
    pulse.note([], false);
  };

  // ---- Heard once, for as long as the app lives
  I.on(root, "naota:conversations-changed", (e) => {
    const d = e.detail || {};
    pulse.note(d.ids || [], !!d.all);
  });
  I.on(root, "naota:i18n", () => {
    drawHead();
    if (page && tab === "inbox") { L.draw(); T.draw(); }
  });
  I.on(root, "resize", () => {
    if (!page || tab !== "inbox") return;
    I.side.resized();
    I.menu.follow();
  });
  I.on(document, "visibilitychange", () => { if (!document.hidden) pulse.soon(); });
  I.on(document, "drop", () => I.reply.endDrop());
  I.on(document, "dragend", () => I.reply.endDrop());
  document.addEventListener("pointerdown", L.newPress, true);
  document.addEventListener("click", (e) => {
    if (!page) return;
    if (L.eatClick(e)) { e.preventDefault(); e.stopPropagation(); return; }
    I.menu.outside(e.target);
    I.pops.outside(e.target);
    I.pins.outside(e.target);
  }, true);
  document.addEventListener("keydown", (e) => {
    if (!page) return;
    if (e.key === "Escape") {
      if (I.ports.appBox()) return;
      // The layer on top goes first, and only that one. A box of the app's own minds itself.
      const card = I.act.closeProfile();
      if (!card && document.querySelector(".hthoai-hop2")) return;
      if (!(card || I.menu.close(true) || I.pops.escape(e.target) || I.mode.closeSheet(true) || I.pins.escape() || I.side.escape())) return;
      e.preventDefault();
      e.stopPropagation();
    } else if (I.mic.onKey(e)) e.stopPropagation();
  }, true);

  // ---- For the channel desk and the numbers tab
  G.tools = {
    api: I.api, fd: I.fd, esc: I.esc,
    ic: (name, opts) => I.ports.icon(name, opts),
    brain: () => I.ports.brain.current() || "",
    brainName: () => G.brainName(I.ports.brain.current() || ""),
    toast: (words, undo) => { I.toast(words, undo); },
    logo: (channel, size) => I.ports.logo(channel, size),
    channel: I.channel, channelName: I.channelName,
    avatar: (c, name) => String(I.avatar(c, name)),
    accounts: () => I.shop.accounts,
    youByAcc: () => (I.shop.counts || {}).you_by_account || {},
    allBrains: () => I.shop.allBrains,
    setAllBrains(on) {
      I.shop.allBrains = !!on;
      const asked = I.reloadAccounts();
      L.choose();
      return asked;
    },
    /* Done when the waiting numbers are new too; only the accounts can make it fail. */
    reloadAccounts: async () => { await Promise.all([I.reloadAccounts(), L.recount()]); },
    accountCard: (acc) => I.sidePart().accountCard(acc),
    addAccount: (...a) => I.sidePart().addAccount(...a),
    openBot(id) {
      G.selectTab("bot");
      document.dispatchEvent(new root.CustomEvent("naota:chatbot-open", { detail: { bot_id: id } }));
    },
    openChat: (id) => G.go({ conv: id }),
    goWho(who) {
      G.selectTab("inbox");
      L.setFilters((f) => { f.who = ["you", "ai", "owner"].includes(who) ? who : ""; });
    },
  };

  G.brainName = (key) => {
    const known = I.ports.brain.list().find((b) => String(b.id) === String(key));
    const name = known && String(known.name || "").replace(/\s*\(\d[^()]*\)\s*$/, "").trim();
    return name || String(key || "").replace(/[\\/]+$/, "").split(/[\\/]/).pop();
  };

  // ---- For the side panel (described in cach-noi.md)
  I.panel = {
    chat: () => T.chat(),
    isPublic: () => !!T.chat() && !!I.kind(T.chat()).comment,
    changed: (id, change) => I.mutate(id, change),
    refresh: () => { G.acted(T.current()); },
    footHtml: I.act.footHtml,
    run: I.act.run,
    /* choice: ai, draft, human, off, allow, dismiss */
    setReplier: (choice) => I.mode.choose({ off: { on: false }, dismiss: { on: false }, allow: { on: true } }[choice] || { mode: choice }),
    toast: I.toast,
    note: (words, bad) => I.reply.note(T.current(), words, bad),
    readStream: I.ai.readStream,
    open: I.side.open, close: I.side.close, setFace: I.side.setFace,
    makeBot: () => G.makeBot(T.chat()),
    tags: () => I.shop.tags,
    tagsOfChatChanged: (id, tags) => { I.mutate(id, { tags }); G.acted(id); },
    /* The owner's tag list changed: gone ones leave the filters and every chat, others are renamed. */
    ownerTagsChanged(tags) {
      I.shop.tags = tags;
      const by = new Map(tags.map((g) => [String(g.id), g]));
      for (const c of I.allChats()) if (c.tags) c.tags = c.tags.filter((g) => by.has(String(g.id))).map((g) => ({ ...g, ...by.get(String(g.id)) }));
      const f = L.filters(), kept = (k) => f[k].filter((id) => by.has(id));
      const cut = kept("tagsAny").length < f.tagsAny.length || kept("tagsNone").length < f.tagsNone.length;
      if (cut) L.setFilters(() => { f.tagsAny = kept("tagsAny"); f.tagsNone = kept("tagsNone"); });
      L.draw();
      T.draw();
      G.changed([], false);
    },
    brain: G.tools.brain, brains: () => I.ports.brain.list(), brainName: G.brainName,
    selectTab: G.selectTab,
  };

  // ---- Names the rest of the app calls
  root.NaotaConversations = {
    render: G.render,
    mo: G.go,
    chonTab: G.chooseTab,
    tenBrain: G.brainName,
    themTaiKhoan: (...a) => I.sidePart().addAccount(...a),
    suaKenh: (...a) => I.sidePart().editAccount(...a),
    nhapTinCu: (...a) => I.sidePart().importOld(...a),
  };
  root.NaotaInboxV5 = { whoSentence: I.whoSentence };
})(typeof window === "undefined" ? globalThis : window);
