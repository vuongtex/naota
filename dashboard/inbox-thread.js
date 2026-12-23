/* The middle column: opening a chat, its messages, what is new, what is older. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t, tip } = I;
  const T = I.thread = {};

  const OPEN = 60, NEWER = 200, OLDER = 40, TAIL = 30, KEEP_CHATS = 30, KEEP_MSGS = 60, BOTTOM = 48;

  // Opened chats: {msgs, pins, silence, running, more, ready, older, olderFailed, pinStamp}
  const recs = new Map();
  let cur = null, turn = 0, err = null, wantTags = false, busy = null, again = false;
  let col = null, outer = null, stuck = true, top = 0;

  T.current = () => cur;
  T.chat = () => (cur && recs.get(cur) && recs.get(cur).ready ? I.chat(cur) || null : null);
  T.record = () => (cur ? recs.get(cur) || null : null);
  T.column = () => col;

  // ---- Opening and closing
  T.open = (id, opts = {}) => {
    id = String(id);
    I.menu.close();
    wantTags = !!opts.tags;
    if (id !== cur) {
      leave();
      cur = id;
      stuck = true;
    }
    err = null;
    const rec = recs.get(id) || { msgs: [], pins: [], silence: null, running: false, more: false, ready: false };
    recs.delete(id);              // last opened goes last, the oldest is forgotten first
    recs.set(id, rec);
    for (const old of recs.keys()) {
      if (recs.size <= KEEP_CHATS) break;
      recs.delete(old);
    }
    if (Number((I.chat(id) || {}).unread_count) > 0) I.mutate(id, { unread_count: 0 });
    I.list.mark();
    T.draw();
    return ask(id, rec, true);
  };
  T.close = () => {
    leave();
    cur = null;
    err = null;
    I.list.mark();
    T.draw();
  };
  T.drop = (id) => {
    recs.delete(id);
    if (cur === id) T.close();
  };

  /* Everything half done belongs to the chat being left; only typed words and files stay. */
  function leave() {
    ++turn;
    if (cur === null) return;
    const rec = recs.get(cur);
    if (rec && rec.msgs.length > KEEP_MSGS) {
      rec.msgs = rec.msgs.slice(-KEEP_MSGS);
      rec.more = true;
    }
    if (rec) Object.assign(rec, { older: null, olderFailed: false });
    I.pins.reset();
    I.reply.leave(cur);
    I.side.chatLeft();
  }

  // ---- Asking
  const messages = (id, args, signal) => I.convApi(id, "/messages?" + new URLSearchParams(args), { signal });

  /* The newest part of the chat, on opening and after a failed opening. */
  async function ask(id, rec, opening, signal = I.turn()) {
    const mine = turn, since = I.stamp();
    let res;
    try { res = await messages(id, { limit: OPEN, ...((opening || !rec.ready) && { read: 1 }) }, signal); } catch (e) {
      if (mine !== turn) return;
      failed(id, rec, e);
      return;
    }
    if (mine !== turn || I.isGone(id)) return;
    accept(rec, res, since);
    tail(rec, res.messages || [], res.has_more);
    rec.ready = true;
    T.draw();
    fill();
  }
  function failed(id, rec, e) {
    if (e.status === 404) recs.set(id, Object.assign(rec, { ready: false, msgs: [], pins: [] }));
    if (rec.ready) return;        // what was remembered is better than an error
    err = e;
    T.draw();
  }
  function accept(rec, res, since) {
    err = null;
    if (res.conversation) I.put(res.conversation, since);
    if (res.pins && !(rec.pinStamp > since)) rec.pins = res.pins;
    rec.silence = res.bot_silence || null;
    if (res.bot_running !== undefined) rec.running = !!res.bot_running;
  }

  /* Keeps the same object for a message that did not change, so it is not drawn again. */
  const keepSame = (rec, items) => {
    const have = new Map(rec.msgs.map((m) => [String(m.id), m]));
    return items.map((m) => {
      const old = have.get(String(m.id));
      return old && JSON.stringify(old) === JSON.stringify(m) ? old : m;
    });
  };
  const idOf = (m) => Number(m.id);
  /* The server's newest part replaces ours from its first message on. */
  function tail(rec, items, more) {
    const fresh = keepSame(rec, items);
    if (!fresh.length) { if (more != null && !more) { rec.msgs = []; rec.more = false; } return; }
    const older = rec.msgs.filter((m) => idOf(m) < idOf(fresh[0]));
    const joined = older.length < rec.msgs.length || !more;      // else there is a hole in between
    const newer = rec.msgs.filter((m) => idOf(m) > idOf(fresh[fresh.length - 1]));
    if (!older.length || !joined) rec.more = !!more;
    rec.msgs = [...(joined ? older : []), ...fresh, ...newer];
  }
  function append(rec, items) {
    const have = new Set(rec.msgs.map((m) => String(m.id)));
    rec.msgs = rec.msgs.concat(items.filter((m) => !have.has(String(m.id))));
  }
  const sending = (rec) => rec.msgs.slice(-TAIL).some((m) => (I.meta(m).zalo_delivery || {}).state === "sending");

  T.refresh = () => {
    if (!cur) return Promise.resolve();
    if (busy) { again = true; return busy; }
    busy = refresh().finally(() => {
      busy = null;
      if (again) { again = false; return T.refresh(); }
      return undefined;
    });
    return busy;
  };
  async function refresh() {
    const id = cur, rec = recs.get(id), signal = I.turn();
    if (!rec.ready || !rec.msgs.length) return ask(id, rec, false, signal);
    const mine = turn;
    try {
      const watch = sending(rec);
      for (;;) {
        const since = I.stamp(), last = rec.msgs[rec.msgs.length - 1];
        const res = await messages(id, { after: last.id, limit: NEWER }, signal);
        if (mine !== turn || I.isGone(id)) return undefined;
        const items = res.messages || [], before = rec.msgs.length;
        accept(rec, res, since);
        append(rec, items);
        T.draw();
        if (items.length < NEWER || rec.msgs.length === before) break;
      }
      if (watch) {
        const res = await messages(id, { limit: TAIL }, signal);
        if (mine !== turn || I.isGone(id)) return undefined;
        tail(rec, res.messages || [], res.has_more);
        T.draw();
      }
    } catch (e) {
      if (mine === turn) failed(id, rec, e);
    }
    return undefined;
  }

  /* Fetches one step back. Returns whether older messages came. */
  T.loadOlder = (limit = OLDER) => {
    const rec = recs.get(cur);
    if (!rec || !rec.ready || !rec.more || !rec.msgs.length) return Promise.resolve(false);
    if (!rec.older) {
      rec.older = Promise.resolve([cur, rec, limit]).then(fetchOlder);
      T.draw();
    }
    return rec.older;
  };
  async function fetchOlder([id, rec, limit]) {
    const mine = turn;
    let res = null, e = null;
    try { res = await messages(id, { before: rec.msgs[0].id, limit }, I.turn()); } catch (x) { e = x; }
    if (mine !== turn) return false;
    rec.older = null;
    rec.olderFailed = !res;
    const items = res ? res.messages || [] : [];
    if (res) {
      const have = new Set(rec.msgs.map((m) => String(m.id)));
      const news = items.filter((m) => !have.has(String(m.id)));
      rec.msgs = news.concat(rec.msgs);
      rec.more = !!res.has_more && news.length > 0;
    }
    T.draw();
    if (e) throw e;
    fill();
    return items.length > 0;
  }
  const older = () => T.loadOlder().catch(() => {});       // the button is back: that is the message
  /* A chat shorter than its frame cannot be scrolled, so it asks by itself. */
  function fill() {
    const b = box(), rec = T.record();
    if (b && b.clientHeight && rec && rec.more && !rec.olderFailed && b.scrollHeight <= b.clientHeight) older();
  }

  // ---- Drawing
  const box = () => (col ? [...col.children].find((n) => n.__own && n.classList.contains("hthoai-cactin")) || null : null);
  const atBottom = (b) => b.scrollHeight - b.scrollTop - b.clientHeight <= BOTTOM;

  T.chatChanged = (id) => { if (id === cur && col) T.draw(); };

  T.headTags = (c) => h`<span class="hthu-htags">${I.tagsHtml(c.tags, 3)}<button type="button" class="hthu-htag-them2" aria-label="${t("ht.tag_title")}" title="${t("ht.tag_title")}">${ic("plus")}<span>${t("ht.tag_btn")}</span></button></span>`;
  T.kindHtml = (c, logo, name) => h`<span class="hthoai-the">${logo || I.kindLogo(c, 13)}${name || I.kindName(c)}</span>`;

  function headHtml(c) {
    const n = Number(c.message_count) || 0, acc = I.accountName(c);
    const more = [acc, c.chat_type === "group" && t("ht.nhom"), n > 0 && t("sess.msgs", { count: n })].filter(Boolean);
    return h`<div class="hthoai-dau"><button type="button" class="s-btn-ghost hthoai-lui" aria-label="${t("ib.back")}">${ic("arrow-left")}</button>${I.avatar(c)}<div class="hthoai-dau-chu"><span class="hthu-hname"><strong>${I.chatName(c)}</strong>${T.headTags(c)}</span><small>${T.kindHtml(c)}${more.map((s) => " · " + s)}</small></div>${I.mode.headHtml(c)}${
      !!c.bot_id && h`<button type="button" class="s-btn-ghost hthu-troly-nut" aria-expanded="${I.side.shows("agent") ? "true" : "false"}"${tip(t("ib.ag_open"))}>${ic("messages-square")}</button>`}<button type="button" class="s-btn-ghost hthu-tin2-nut" aria-expanded="${I.side.shows("info") ? "true" : "false"}"${tip(t("ib.info_t"))}>${ic("info")}</button></div>`;
  }

  const emptyCol = (...body) => h`<div class="hthoai-trong hthoai-luong-trong">${body}</div>`;

  T.draw = () => {
    if (!col) return;
    outer.classList.toggle("thread-on", cur !== null);
    const c = T.chat(), rec = T.record(), priv = c && I.reply.priv();
    const face = !c ? "blank" : cur + (priv ? "#" + priv.ext : "");
    const fresh = col.__face !== face;
    if (fresh) {
      col.textContent = "";
      col.__html = null;
      col.__face = face;
    }
    if (!c) {
      I.draw(col, cur === null ? emptyCol(ic("messages-square"), h`<div>${t("ht.chon_mot")}</div>`)
        : err ? emptyCol(ic("triangle-alert"), h`<b>${t("ht.loi_tai")}</b><span>${err.message}</span>`)
          : h`<div class="hthoai-trong hthoai-luong-trong pg-loading">${t("common.loading")}</div>`);
      I.side.sync(null);
      return;
    }
    if (priv) I.draw(col, I.reply.privHtml(c, priv));
    else {
      const b = box(), hold = b && b.clientHeight ? atBottom(b) : stuck;
      const all = () => {
        I.draw(col, h`${headHtml(c)}${I.msg.cardHtml(c)}${I.mode.barHtml(c)}<div class="hthoai-pinbar" hidden></div><div class="hthoai-cactin"></div>${I.reply.html(c)}${I.mode.sheetHtml(c)}`);
        if (fresh) own();
        I.pins.draw(col.querySelector(".hthoai-pinbar"), c, rec);
        drawMessages(c, rec);
      };
      if (!fresh && !hold && b.clientHeight) I.keepPlace(b, all); else all();
      const now = box();
      if (hold) now.scrollTop = now.scrollHeight;
      else if (fresh) now.scrollTop = top;
      stuck = hold;
    }
    I.reply.fillBoxes(col);
    I.side.sync(c);
    if (wantTags) {
      wantTags = false;
      I.side.openTags({ focusNew: true });
    }
  };

  /* The pin bar and the message box are drawn by their own code, not by the column's. */
  function own() {
    const b = col.querySelector(".hthoai-cactin");
    b.__own = col.querySelector(".hthoai-pinbar").__own = true;
    b.style.overflowAnchor = "none";
    if (I.ports.holdCard) I.ports.holdCard(b, I.pins.holdItems);
  }

  function drawMessages(c, rec) {
    const pinned = new Set(rec.pins.map((p) => String(p.message_id))), context = I.msg.context(c), rows = [];
    if (rec.more) rows.push({ key: "older", html: h`<button type="button" class="hthoai-cu${rec.older && " busy"}"${at("disabled", !!rec.older)}>${t(rec.older ? "common.loading" : "ht.tin_cu")}</button>` });
    for (const m of rec.msgs) rows.push({ key: "m" + m.id, html: I.msg.html(m, c, pinned.has(String(m.id)), context) });
    const silent = String(I.msg.silenceHtml(c, rec, I.ai.job()));
    if (silent) rows.push({ key: "silent", html: silent });
    I.drawRows(box(), rows);
  }

  T.find = (mid) => (box() ? [...box().children].find((n) => n.getAttribute("data-mid") === String(mid)) || null : null);
  T.message = (mid) => ((T.record() || { msgs: [] }).msgs).find((m) => String(m.id) === String(mid)) || null;
  T.freeScroll = () => { stuck = false; };

  // ---- Page parts
  T.mount = (column, frame) => {
    col = column;
    outer = frame;
    col.__face = null;
    I.on(col, "click", onClick);
    col.addEventListener("scroll", (e) => {
      if (e.target !== box() || !e.target.clientHeight) return;
      const b = e.target, rec = T.record();
      stuck = atBottom(b);
      top = b.scrollTop;
      if (b.scrollTop < b.clientHeight / 2 && rec && rec.more && !rec.olderFailed) older();
    }, true);
    // A picture growing under a reader at the bottom would push the newest words out of sight.
    col.addEventListener("load", (e) => {
      const b = box();
      if (stuck && b && b.contains(e.target)) b.scrollTop = b.scrollHeight;
    }, true);
    col.addEventListener("error", (e) => {
      if (e.target.nodeName !== "IMG") return;
      const link = e.target.closest(".hthoai-anh");
      I.msg.markBroken(e.target.getAttribute("src"));
      if (link) link.classList.add("hong");
      else if (e.target.closest(".hthu-bai-anh")) e.target.remove();
    }, true);
    I.mode.mount(col);
    I.reply.mount(col);
    I.pins.mount(col);
    T.draw();
  };
  T.unmount = () => { col = outer = null; };

  function onClick(e) {
    const hit = (cls) => e.target.closest(cls);
    let b;
    if (hit(".hthoai-lui")) {
      if (I.reply.priv()) return I.reply.closePriv();
      const back = I.list.rowOf(cur);
      T.close();
      return back && back.focus({ preventScroll: true });
    }
    if (hit(".hthu-htag-them2")) return I.side.openTags({}, hit(".hthu-htag-them2"));
    if ((b = hit(".hthu-tin2-nut"))) return I.side.toggle("info", b);
    if ((b = hit(".hthu-troly-nut"))) return I.side.toggle("agent", b);
    if (hit(".hthoai-cu")) return older();
    if (hit(".hthoai-silent-lydo")) {
      const c = T.chat();
      return I.ports.silence.openRules({ id: c.bot_id, name: c.bot_name || "" });
    }
    if (hit(".hthu-silent-hoi")) return I.ai.answerNow();
    if ((b = hit(".ib-ad-cmt"))) {
      if (I.narrow(900)) T.close();
      return I.list.setSearch(b.dataset.post);
    }
    if ((b = hit("a.hthoai-anh"))) {
      const plain = e.button === 0 || e.button === undefined;
      if (!plain || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || b.classList.contains("hong") || !I.ports.openImage) return undefined;
      e.preventDefault();
      return I.ports.openImage(b, [...box().querySelectorAll("a.hthoai-anh")].filter((a) => !a.classList.contains("hong")));
    }
    return undefined;
  }
})(typeof window === "undefined" ? globalThis : window);
