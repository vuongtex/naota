/* The left column: search, the rows, paging, and quiet refreshing. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I;
  const F = I.filters;

  const PAGE = 50, KEEP_FRESH = 200, TYPING_MS = 300, HOLD_MS = 500, HOLD_SLIP = 10;

  // Outlives the drawing: leaving the page and coming back finds the same list.
  const st = {
    f: null, q: "", order: [], total: 0, facets: null, more: false, err: null, loaded: false,
    turn: 0, applied: 0, brain: null, accs: "", paging: false, pageFailed: false, phone: null,
    choosing: false, again: false,
  };
  let el = null, outer = null, listEl = null, typing = 0, ctl = null, hold = null, swallow = false, tipFor = null;

  const L = I.list = { st };
  const filters = L.filters = () => (st.f = st.f || F.load());
  /* Ticked accounts that still exist. Dead ones stay remembered but must not empty the inbox. */
  const liveAccs = L.liveAccs = () => (I.shop.loaded
    ? filters().accs.filter((k) => I.shop.accounts.some((a) => a.account_key === k)) : filters().accs);

  // ---- Asking
  const ask = (limit, offset, signal) => I.api("/conversations?" + F.query(filters(), {
    q: st.q, limit, offset, accs: liveAccs(), brain: I.shop.allBrains ? "" : I.brainKey(),
    skipChannels: I.shop.channels.length > 0,
  }), { signal });

  /* The choice changed: back to page one. Older answers, and their errors, no longer count. */
  L.choose = async () => {
    const turn = ++st.turn, since = I.stamp();
    clearTimeout(typing);
    typing = 0;
    st.choosing = true;
    if (ctl) ctl.abort();
    ctl = new root.AbortController();
    F.save(filters());
    if (st.brain !== null && st.brain !== I.brainKey()) I.reloadAccounts().catch(() => {});
    st.brain = I.brainKey();
    st.accs = liveAccs().join();
    st.paging = st.pageFailed = false;
    st.phone = null;
    L.drawHead();
    const giveUp = setTimeout((c) => { c.signal.late = true; c.abort(); }, I.TURN_MS, ctl);
    let res = null, err = null;
    try { res = await ask(PAGE, 0, ctl.signal); } catch (e) { err = e; }
    clearTimeout(giveUp);
    // Rows name their account, so drawing waits for the accounts. Asking did not.
    await I.shop.ready;
    if (turn !== st.turn) return undefined;
    st.choosing = false;
    if (st.brain !== I.brainKey()) return L.choose();
    if (err) Object.assign(st, { err, order: [], more: false, loaded: true });
    else take(res, PAGE, since, false);
    if (listEl) listEl.scrollTop = 0;
    L.draw();
    fill();
    const { again } = st;
    st.again = false;
    return again ? L.refresh() : undefined;
  };

  /* Same choice, fresh numbers. A failure keeps the old list and says nothing. */
  L.refresh = async (signal = I.turn()) => {
    if (typing) return undefined;   // a new question is about to be asked
    if (st.choosing) { st.again = true; return undefined; }
    if (!st.loaded || st.brain !== I.brainKey()) return L.choose();
    const turn = st.turn, since = I.stamp();
    const limit = Math.min(KEEP_FRESH, Math.max(PAGE, st.order.length));
    let res;
    try { res = await ask(limit, 0, signal); } catch (_) { return undefined; }
    if (turn !== st.turn || since < st.applied || st.brain !== I.brainKey()) return undefined;
    take(res, limit, since, true);
    L.draw();
    fill();
    return undefined;
  };

  function take(res, limit, since, keepDeep) {
    const items = res.items || [];
    const head = items.map((c) => I.put(c, since, true)).filter(Boolean).map((c) => String(c.id));
    st.total = Number(res.total) || 0;
    const beyond = res.total == null ? items.length >= limit : st.total > items.length;
    let deep = [];
    if (keepDeep && beyond && head.length) {
      // A row missing from the fresh part either slid below it, or left the list for good.
      const last = I.chat(head[head.length - 1]), up = filters().status === "waiting" ? -1 : 1;
      const fresh = new Set(head);
      deep = st.order.filter((id) => {
        const c = !fresh.has(id) && I.chat(id);
        return c && !(c.pinned && !last.pinned) && up * ((last.last_message_at || 0) - (c.last_message_at || 0)) >= 0;
      });
    }
    st.order = head.concat(deep);
    st.more = beyond && (res.total == null || st.total > st.order.length);
    Object.assign(st, { err: null, loaded: true, applied: since, pageFailed: false });
    if (res.who_counts) I.shop.counts = res.who_counts;
    if (res.facets) st.facets = res.facets;
    if (res.bots) I.shop.bots = res.bots;
    if (res.tags) I.shop.tags = res.tags;
    if (res.phone_lookup) st.phone = res.phone_lookup;
    else if (!keepDeep) st.phone = F.phoneIn(st.q) ? { results: [] } : null;
    I.learnChannels(res.channels);
    I.page.countsChanged();
  }

  /* Only the numbers of who waits, for the whole inbox. The counts beside the filters belong
     to the list's own question, so they are left alone. A failure keeps the old numbers. */
  let recounted = 0;
  L.recount = async () => {
    const since = I.stamp(), brain = I.brainKey();
    let c;
    try {
      c = (await I.api("/conversations?" + F.query(F.empty(), {
        limit: 1, brain: I.shop.allBrains ? "" : brain, skipChannels: I.shop.channels.length > 0,
      }), { signal: I.turn() })).who_counts;
    } catch (_) { return; }
    if (!c || brain !== I.brainKey() || since < Math.max(st.applied, recounted)) return;
    recounted = since;
    const old = I.shop.counts || c, you_by_account = c.you_by_account || old.you_by_account;
    I.shop.counts = { ...old, you_total: c.you_total ?? c.you, you_by_account };
    I.page.countsChanged();
    if (JSON.stringify(you_by_account) !== JSON.stringify(old.you_by_account)) I.page.syncDesk();
  };

  L.nextPage = async () => {
    if (st.paging || !st.more) return;
    const turn = st.turn, since = I.stamp(), offset = st.order.length;
    st.paging = true;
    L.draw();
    let res = null;
    try { res = await ask(PAGE, offset, I.turn()); } catch (_) { /* the button comes back */ }
    if (turn !== st.turn) return;
    st.paging = false;
    st.pageFailed = !res;
    if (res) {
      const have = new Set(st.order), items = res.items || [];
      for (const c of items) if (I.put(c, since, true) && !have.has(String(c.id))) st.order.push(String(c.id));
      st.more = items.length > 0 && (st.total ? offset + items.length < st.total : items.length >= PAGE);
    }
    L.draw();
    if (res) fill();
  };

  /* Less than one screen left below: fetch ahead. A hidden list (height 0) never does. */
  function fill() {
    if (!listEl || !listEl.clientHeight || st.pageFailed) return undefined;
    if (listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight < listEl.clientHeight) return L.nextPage();
    return undefined;
  }

  // ---- Records changing elsewhere
  const belongs = (c) => !!c && (!!st.q.trim() || String(c.id) === I.menu.openFor() || !!c.hidden === (filters().status === "hidden"));
  L.rows = () => st.order.map(I.chat).filter(belongs);
  L.chatChanged = (id) => { if (st.order.includes(id)) L.draw(); };
  L.drop = (id) => {
    if (!st.order.includes(id)) return;
    st.order = st.order.filter((x) => x !== id);
    L.draw();
  };

  // ---- Drawing
  function rowHtml(c) {
    const name = I.chatName(c), who = I.who(c), acc = I.accountName(c), id = String(c.id);
    const why = `${I.whoName(c)}: ${I.whoSentence(c)}`;
    const by = { ai: "ib.pre_ai", human: "ib.pre_you" }[c.last_sender_type];
    const unread = Number(c.unread_count) || 0, msgs = Number(c.message_count) || 0;
    const tags = c.tags || [];
    return h`<button type="button" class="hthoai-muc w-${who}${unread > 0 && " unread"}${c.pinned && " ghim"}${c.hidden && " hid"}" data-id="${id}" title="${acc && liveAccs().length !== 1 ? `${acc} · ${why}` : why}">${I.avatar(c, name, unread > 0)}<span class="hthoai-muc-chu"><span class="hthoai-muc-tren"><strong>${name}</strong>${
      c.contact && h`<span class="hthoai-has-contact" title="${t("ht.contact_left", { v: c.contact })}">${ic(String(c.contact).includes("@") ? "mail" : "phone")}</span>`}${
      c.hidden && h`<span class="hthoai-hid-dau2" title="${t("ht.rm_hidden_mark")}">${ic("eye-off")}</span>`}${
      c.pinned && h`<span class="hthoai-ghim on" role="button" tabindex="0"${I.tip(t("proj.pin_off"))}>${ic("pin")}</span>`}<small class="hthoai-muc-gio">${I.time(c.last_message_at)}</small><span class="hthoai-rmore" role="button" tabindex="0" aria-haspopup="menu" aria-expanded="false" aria-label="${t("ht.rm_more", { name })}" title="${t("ht.rm_more_short")}">${ic("ellipsis")}</span></span><span class="hthoai-muc-duoi"><small>${
      by && h`<span class="hthu-pre">${t(by)} </span>`}${root.NaotaHtMedia.tomTat(c.last_message, t)}</small>${
      msgs > 0 && h`<span class="hthoai-dem" title="${t("ht.so_tin_title", { count: msgs })}">${t("sess.msgs", { count: msgs })}</span>`}${
      unread > 0 && h`<span class="hthoai-huy" title="${t("ht.chua_doc_title", { count: unread })}">${unread}</span>`}</span>${
      tags.length > 0 && h`<span class="hthoai-muc-utags">${I.tagsHtml(tags, 2)}</span>`}</span></button>`;
  }

  function emptyHtml() {
    const f = filters(), c = I.shop.counts || {};
    if (st.err) return h`<div class="hthoai-trong">${ic("triangle-alert")}<b>${t("ht.loi_tai")}</b><span>${st.err.message}</span></div>`;
    const panel = F.count(f), narrowed = panel || f.channel || liveAccs().length || st.q.trim();
    if (!narrowed && f.who && ["you", "ai", "owner", "log"].some((w) => c[w] > 0)) {
      return I.blank(f.who === "you" ? "circle-check" : "messages-square", h`<b>${t("ib.empty_" + f.who)}</b><button type="button" class="s-btn-ghost ib-see-all">${t("ib.see_all")}</button>`);
    }
    const words = t(narrowed ? "ht.khong_khop" : "ht.chua_co");
    if (panel) return I.blank("messages-square", h`<b>${words}</b><button type="button" class="s-btn-ghost ib-empty-clear">${t("ib.f_clear")}</button>`);
    if (!I.shop.loaded || I.shop.accounts.some((a) => a.ghi)) return I.blank("messages-square", h`<b>${words}</b>`);
    const info = I.ports.info(t("ht.chua_co_goi_y"));
    return I.blank("messages-square", h`<b>${words}${I.raw(info.button)}</b>${I.raw(info.block)}<button type="button" class="s-btn ht-mo-kenh">${ic("plug")}${t("ht.them_tk")}</button>`);
  }

  L.draw = () => {
    if (!listEl) return;
    L.drawHead();
    if (!st.loaded) return;
    const rows = L.rows();
    const out = rows.map((c) => ({ key: "c" + c.id, html: rowHtml(c) }));
    if (!rows.length) out.push({ key: "empty", html: emptyHtml() });
    if (st.more) {
      out.push({ key: "more", html: h`<div class="hthoai-them"><button type="button" class="s-btn-ghost ht-more-b"${at("disabled", st.paging)}>${t(st.paging ? "common.loading" : "ht.xem_them")}</button></div>` });
    }
    const go = () => { I.drawRows(listEl, out); mark(); };
    if (listEl.scrollTop > 0) I.keepPlace(listEl, go); else go();
    I.menu.follow();
  };

  /* Which row is open, which has its menu open: put on by hand so a click repaints nothing else. */
  const mark = L.mark = () => {
    if (!listEl) return;
    const open = I.thread.current(), menu = I.menu.openFor();
    for (const row of listEl.querySelectorAll(".hthoai-muc")) {
      row.classList.toggle("on", row.dataset.id === open);
      row.classList.toggle("menu-on", row.dataset.id === menu);
      const more = row.querySelector(".hthoai-rmore"), shown = String(row.dataset.id === menu);
      if (more.getAttribute("aria-expanded") !== shown) more.setAttribute("aria-expanded", shown);
    }
  };
  L.rowOf = (id) => (listEl ? [...listEl.querySelectorAll(".hthoai-muc")].find((r) => r.dataset.id === String(id)) || null : null);

  L.drawHead = () => {
    if (!el) return;
    const typed = F.phoneIn(st.q), sdt = el.querySelector(".hthoai-sdt");
    I.draw(sdt, I.h`${F.phoneLines(typed, st.phone).map((s) => h`<div>${ic("search")}${s}</div>`)}`);
    sdt.hidden = !typed || !sdt.firstChild;
    I.pops.drawHead();
  };

  // ---- Changing the choice
  /* Runs `change` on the filters, then asks again. */
  L.setFilters = (change) => {
    change(filters());
    return L.choose();
  };
  const setBox = (q) => {
    st.q = q;
    if (el) el.querySelector(".hthoai-tim").value = q;
  };
  /* A clean slate with only these filters, set from another part of the app. */
  L.only = (values) => {
    st.f = { ...F.empty(), ...values };
    setBox("");
    return L.choose();
  };
  L.setSearch = (q) => {
    setBox(q);
    return L.choose();
  };
  function typed(q) {
    if (q === st.q) return;
    st.q = q;
    st.phone = null;
    ++st.turn;                      // whatever is on its way answers an older question
    if (ctl) ctl.abort();
    st.paging = st.choosing = false;
    L.drawHead();
    clearTimeout(typing);
    typing = setTimeout(L.choose, TYPING_MS);
  }

  // ---- Page parts
  L.mount = (column, frame) => {
    el = column;
    outer = frame;
    el.innerHTML = String(h`<div class="hthu-lhead"><div class="hthu-srow"><span class="hthu-swrap">${ic("search")}<input class="hthoai-tim" type="search" placeholder="${t("ib.search_ph")}" aria-label="${t("ib.search_ph")}" autocomplete="off"><button type="button" class="hthu-fbtn" aria-haspopup="dialog" aria-expanded="false"></button></span></div><div class="hthu-lrow"><button type="button" class="hthu-whobtn" aria-haspopup="menu" aria-expanded="false"></button><button type="button" class="hthu-picker" aria-haspopup="dialog" aria-expanded="false"></button></div><div class="hthu-activef"></div><div class="hthu-noi hthu-wm" role="menu" hidden></div><div class="hthu-noi hthu-pk" role="dialog" hidden></div><div class="hthu-noi hthu-fm" role="dialog" hidden></div></div><div class="hthoai-sdt" role="status" hidden></div><div class="ht-list"><div class="hthoai-trong pg-loading">${t("common.loading")}</div></div>`);
    listEl = el.querySelector(".ht-list");
    listEl.style.overflowAnchor = "none";   // we keep the place ourselves; both at once would jump
    const search = el.querySelector(".hthoai-tim");
    search.value = st.q;
    I.on(search, "input", () => typed(search.value));
    I.pops.mount(el);
    listen();
    if (I.ports.resizer) {
      I.ports.resizer({
        column: el, frame: outer, storageKey: "naota_ht_list_w", cssVar: "--ht-list-w",
        min: 260, max: 560, keepFree: 420, folded: 72, label: t("ht.resize_list"),
        onFold(folded) { outer.classList.toggle("hthoai-nho", folded); if (!folded) hideTip(); },
      });
    }
    L.draw();
  };
  L.unmount = () => {
    cancelHold();
    hideTip();
    I.pops.close();
    el = outer = listEl = null;
  };

  function listen() {
    const rowAt = (e) => e.target.closest && e.target.closest(".hthoai-muc");
    const act = (e) => {
      const has = (cls) => e.target.closest(cls);
      const row = rowAt(e);
      if (row && has(".hthoai-ghim")) return I.act.unpinFromRow(row.dataset.id);
      if (row && has(".hthoai-rmore")) return I.menu.toggle(row.dataset.id, e.type === "keydown");
      if (e.type === "keydown") return undefined;
      if (row) { hideTip(); return I.thread.open(row.dataset.id); }
      if (has(".ht-more-b")) return L.nextPage();
      if (has(".ib-see-all")) return L.setFilters((f) => { f.who = ""; });
      if (has(".ib-empty-clear")) return L.setFilters(F.clearPanel);
      if (has(".ht-mo-kenh")) return I.page.selectTab("kenh");
      return undefined;
    };
    I.on(listEl, "click", act);
    I.on(listEl, "scroll", () => { cancelHold(); fill(); I.menu.follow(); });
    I.on(listEl, "keydown", (e) => {
      const row = rowAt(e);
      if (!row) return;
      const small = e.target.closest(".hthoai-ghim, .hthoai-rmore");
      if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
        e.preventDefault();
        I.menu.open(row.dataset.id, true);
      } else if (small && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        e.stopPropagation();
        act(e);
      } else if (e.key === "ArrowDown" && small && small.classList.contains("hthoai-rmore")) {
        e.preventDefault();
        I.menu.open(row.dataset.id, true);
      }
    });
    I.on(listEl, "contextmenu", (e) => {
      const row = rowAt(e);
      if (!row) return;
      e.preventDefault();
      if (hold) swallow = true;     // a finger's own long press, told by the browser first
      cancelHold();
      if (I.menu.openFor() !== row.dataset.id) I.menu.open(row.dataset.id, false);
    });
    // iPhones send no contextmenu on a long press, so it is timed here.
    I.on(listEl, "pointerdown", (e) => {
      cancelHold();
      const row = rowAt(e);
      if (!row || e.pointerType !== "touch") return;
      hold = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
        hold = null;
        swallow = true;             // the finger lifting off must do nothing more
        if (I.menu.openFor() !== row.dataset.id) I.menu.open(row.dataset.id, false);
      }, HOLD_MS) };
    });
    I.on(listEl, "pointermove", (e) => {
      if (hold && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > HOLD_SLIP) cancelHold();
    });
    I.on(listEl, "pointerup", cancelHold);
    I.on(listEl, "pointercancel", cancelHold);
    // Folded to a strip of pictures: a small card names the row under the pointer.
    const showTip = (e) => {
      const row = rowAt(e);
      if (!row || !outer.classList.contains("hthoai-nho") || tipFor === row) return;
      const c = I.chat(row.dataset.id), unread = Number(c && c.unread_count) || 0;
      if (!c) return;
      tipFor = row;
      I.ports.nameCard.show(row, {
        initial: I.initial(I.chatName(c)), name: I.chatName(c), time: I.time(c.last_message_at),
        last: root.NaotaHtMedia.tomTat(c.last_message, t),
        unread: unread > 0 ? t("ht.chua_doc_title", { count: unread }) : "",
      });
    };
    const leaveTip = (e) => { if (tipFor && !(e.relatedTarget && tipFor.contains(e.relatedTarget))) hideTip(); };
    I.on(listEl, "mouseover", showTip);
    I.on(listEl, "focusin", showTip);
    I.on(listEl, "mouseout", leaveTip);
    I.on(listEl, "focusout", leaveTip);
  }
  function cancelHold() { if (hold) clearTimeout(hold.timer); hold = null; }
  function hideTip() { if (tipFor) I.ports.nameCard.hide(); tipFor = null; }
  /* True once, for the click that ends a long press, wherever it lands: on a phone the menu
     that just opened lies over the row. Some browsers send no such click, so a new press
     forgets it, and a click made by the keyboard (no pointer count) is never taken for it. */
  L.eatClick = (e) => {
    const eat = swallow && e.detail !== 0;
    swallow = false;
    return eat;
  };
  L.newPress = () => { swallow = false; };
})(typeof window === "undefined" ? globalThis : window);
