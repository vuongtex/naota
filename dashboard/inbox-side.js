/* The frame of the side panel: open or closed, which face, and its head. The body is another part's. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, T = I.thread;
  const X = I.side = {};
  const KEY = "naota_ib_info", COVER_PX = 1200;

  let host = null, face = "info", over = false, opener = null, body = "", seen = "", wide = null;
  const isWide = () => !I.narrow(COVER_PX);
  const part = I.sidePart;

  function remembered() {
    try { return root.localStorage.getItem(KEY) === "1"; } catch (_) { return X.kept === "1"; }
  }
  function remember(on) {
    X.kept = on ? "1" : "0";        // for a browser that refuses to store
    try { root.localStorage.setItem(KEY, X.kept); } catch (_) { /* kept above */ }
  }
  const isOpen = () => !!T.chat() && (isWide() ? remembered() : over);
  const faceOf = (c) => (face === "agent" && c.bot_id && part().renderAgent ? "agent" : "info");
  X.shows = (name) => isOpen() && faceOf(T.chat()) === name;

  function headHtml(c, now) {
    const tab = (id, icon, key) => h`<button type="button" class="hthu-ptab" role="tab" data-tab="${id}" aria-selected="${now === id ? "true" : "false"}">${ic(icon)}<span>${t(key)}</span></button>`;
    return h`${c.bot_id ? h`<div class="hthu-ptabs" role="tablist" aria-label="${t("ib.info_t")}">${tab("info", "user-round", "ib.info")}${tab("agent", "messages-square", "ib.ag_tab")}</div>`
      : h`${ic("user-round")}<span>${t("ib.info")}</span>`}<button type="button" class="s-btn-ghost hthu-x" aria-label="${t("common.close")}">${ic("x")}</button>`;
  }

  const clear = () => {
    if (!body) return;
    body = "";
    if (part().release) part().release();
    if (host) host.textContent = "";
  };

  /* Brings the panel in line with the open chat. An update is told to the body, never redrawn. */
  X.sync = (c, focusAgent) => {
    if (!host) return;
    const show = !!c && isOpen();
    host.hidden = !show;
    if (!show) { host.classList.remove("ag-on"); clear(); return; }
    const now = faceOf(c), want = c.id + "/" + now, news = JSON.stringify(c);
    host.classList.toggle("ag-on", now === "agent");
    if (body !== want) {
      clear();
      const head = document.createElement("div");
      head.className = "hthu-ih hthu-ih-cacthe";
      host.appendChild(head);
      I.draw(head, headHtml(c, now));
      body = want;
      seen = news;
      try {
        if (now === "agent") {
          const box = document.createElement("div");
          box.className = "trolyc-o2";
          host.appendChild(box);
          part().renderAgent(box, c, { focus: !!focusAgent });
        } else if (part().renderInfo) part().renderInfo(host, c);
      } catch (err) { root.console.error(err); }     // the chat must stay usable without its panel
      return;
    }
    I.draw(host.firstElementChild, headHtml(c, now));
    if (news !== seen) {
      seen = news;
      if (part().update) part().update(c);
    }
  };

  X.open = (name, from) => {
    const c = T.chat();
    if (!c) return;
    const was = isOpen();
    face = name;
    if (isWide()) remember(true); else over = true;
    if (!was) opener = from || document.activeElement;
    X.sync(c, isWide());
    T.draw();
    if (!isWide() && !was) host.querySelector(".hthu-x").focus();
  };
  X.close = () => {
    if (!isOpen()) return;
    if (isWide()) remember(false); else over = false;
    X.sync(T.chat());
    T.draw();
    const cls = opener && [...(opener.classList || [])].find((x) => /^hthu-(troly-nut|tin2-nut|htag-them2)$/.test(x));
    const back = opener && opener.isConnected ? opener : cls && T.column().querySelector("." + cls);
    const chip = T.column() && T.column().querySelector(".hthu-mchip");
    const to = I.isShown(back) && back !== document.body ? back : I.isShown(chip) ? chip : null;
    if (to) to.focus();
    opener = null;
  };
  X.toggle = (name, from) => (X.shows(name) ? X.close() : X.open(name, from));
  /* opts: {focusNew}: the cursor goes to the name of a new tag. */
  X.openTags = (opts, from) => {
    if (!X.shows("info")) X.open("info", from);
    if (X.shows("info") && part().openTags) part().openTags(opts);
  };
  X.setFace = (name) => { if (isOpen()) X.open(name); };
  /* On a narrow screen the panel covers the chat, so it goes away with it. */
  X.chatLeft = () => { over = false; opener = null; };
  X.resized = () => {
    const now = isWide();
    if (wide === now) return;
    wide = now;
    over = false;
    T.draw();
  };
  X.escape = () => {
    if (isWide() || !isOpen()) return false;
    if (part().escape && part().escape()) return true;     // it closed a layer of its own
    X.close();
    return true;
  };

  X.mount = (el) => {
    host = el;
    body = "";
    wide = isWide();
    host.hidden = true;
    I.on(host, "click", (e) => {
      const head = e.target.closest(".hthu-ih");
      if (!head || head !== host.firstElementChild) return;
      const tab = e.target.closest(".hthu-ptab");
      if (e.target.closest(".hthu-x")) X.close();
      else if (tab) X.open(tab.dataset.tab);
    });
    I.on(host, "keydown", (e) => {
      const tab = e.target.closest(".hthu-ptab");
      if (!tab || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const to = tab.dataset.tab === "info" ? "agent" : "info";
      X.open(to);
      host.querySelector(`.hthu-ptab[data-tab="${to}"]`).focus();
    });
  };
  X.unmount = () => { clear(); host = null; };
})(typeof window === "undefined" ? globalThis : window);
