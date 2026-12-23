/* The "..." menu of one row: a small box on a computer, a sheet from the bottom on a phone. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I;
  const EDGE = 8, SHEET_PX = 640, COPIED_MS = 1000;
  const M = I.menu = {};
  /* {id, el, level: "main"|"tags", err, copied, manual} while open */
  let m = null;

  M.openFor = () => (m ? m.id : null);

  function html(c) {
    let body;
    if (m.level === "tags") {
      const mine = (c.tags || []).map((g) => String(g.id));
      body = h`<button type="button" class="hthoai-xoa-it ht-rm-back" role="menuitem" data-act="back"><span class="hthoai-xoa-hinh">${ic("chevron-left")}</span><span class="hthoai-xoa-chu"><span>${t("ht.rm_back")}</span></span></button>${I.act.lineHtml({ line: true })}${
        I.shop.tags.map((g) => {
          const on = mine.includes(String(g.id));
          return h`<button type="button" class="hthoai-xoa-it hthoai-xoa-nhan${on && " on"}" role="menuitemcheckbox" aria-checked="${on ? "true" : "false"}" data-act="tag" data-tag="${g.id}"><span class="hthoai-nhan-kiem">${on && ic("check")}</span>${I.tagHtml(g)}</button>`;
        })}${!I.shop.tags.length && h`<div class="hthoai-xoa-khong">${t("ht.rm_tags_none")}</div>`}${
        I.act.lineHtml({ line: true })}${I.act.lineHtml({ act: "tag_new", icon: "plus", words: t("ht.rm_tag_new") })}`;
    } else {
      body = I.act.menuLines(c).map((x) => {
        if (x.act !== "copy") return I.act.lineHtml(x);
        if (m.manual) {
          return h`<div class="hthoai-xoa-chep"><div>${t("ht.rm_copy_manual")}</div><input class="hthoai-xoa-copyval" readonly value="${x.sub}" aria-label="${x.words}"></div>`;
        }
        return I.act.lineHtml(m.copied ? { ...x, icon: "check", words: t("ht.rm_copied"), done: true } : x);
      });
    }
    const sheet = m.el.classList.contains("ht-rsheet");
    return h`${sheet && h`<div class="hthoai-rsheet-dauh"><span class="hthoai-rsheet-cam"></span><b>${I.chatName(c)}</b></div>`}${body}${
      m.err && h`<div class="hthoai-xoa-loi" role="alert">${ic("triangle-alert")}<span>${t("ht.rm_err", { err: m.err })}</span></div>`}`;
  }

  /* Redraws and puts the menu back beside its row; closes when the row is gone. */
  M.follow = () => {
    if (!m) return;
    const c = I.chat(m.id), row = I.list.rowOf(m.id);
    if (!c || !row) { M.close(); return; }
    shape();
    m.el.setAttribute("aria-label", t("ht.rm_menu", { name: I.chatName(c) }));
    I.draw(m.el, html(c));
    place(row.querySelector(".hthoai-rmore"));
  };

  function shape() {
    const sheet = I.narrow(SHEET_PX), bg = document.getElementById("htRowMenuBg");
    m.el.classList.toggle("ht-rsheet", sheet);
    if (sheet && !bg) {
      const el = document.createElement("div");
      el.id = "htRowMenuBg";
      el.className = "hthoai-rsheet-nen";
      I.on(el, "click", () => M.close(true));
      document.body.insertBefore(el, m.el);
    } else if (!sheet && bg) bg.remove();
  }

  function place(anchor) {
    const s = m.el.style;
    if (m.el.classList.contains("ht-rsheet")) { s.left = s.top = ""; return; }
    const a = anchor.getBoundingClientRect(), w = m.el.offsetWidth, tall = m.el.offsetHeight;
    const within = (v, max) => Math.max(EDGE, Math.min(v, max - EDGE));
    const fitsBelow = a.bottom + tall <= root.innerHeight - EDGE;
    s.left = within(a.right - w, root.innerWidth - w) + "px";
    s.top = within(fitsBelow ? a.bottom : a.top - tall, root.innerHeight - tall) + "px";
  }

  const focusFirst = () => {
    const b = m.el.querySelector("button");
    if (b) b.focus({ preventScroll: true });
  };

  M.toggle = (id, byKey) => (m && m.id === String(id) ? M.close(true) : M.open(id, byKey));
  M.open = (id, byKey) => {
    M.close();
    I.pops.close();
    if (!I.list.rowOf(id)) return;
    const el = document.createElement("div");
    el.id = "htRowMenu";
    el.className = "hthoai-rmenu";
    el.setAttribute("role", "menu");
    m = { id: String(id), el, level: "main", err: "", copied: false, manual: false };
    I.on(el, "click", onClick);
    I.on(el, "keydown", onKey);
    I.on(el, "contextmenu", (e) => e.preventDefault());
    document.body.appendChild(el);
    M.follow();
    I.list.mark();
    if (byKey || el.classList.contains("ht-rsheet")) focusFirst();
  };
  M.close = (backToButton) => {
    if (!m) return false;
    const row = I.list.rowOf(m.id), bg = document.getElementById("htRowMenuBg");
    m.el.remove();
    if (bg) bg.remove();
    m = null;
    I.list.draw();        // a chat hidden from its own menu leaves the list now
    if (backToButton && row) row.querySelector(".hthoai-rmore").focus();
    return true;
  };
  M.outside = (target) => {
    if (!m || m.el.contains(target)) return;
    const row = I.list.rowOf(m.id), more = row && row.querySelector(".hthoai-rmore");
    if (!more || !more.contains(target)) M.close();
  };

  function goLevel(level) {
    const from = m.level;
    m.level = level;
    m.err = "";
    M.follow();
    const at = level === "main" && from === "tags" ? m.el.querySelector('[data-act="tags"]') : null;
    if (at) at.focus(); else focusFirst();
  }

  /* Runs a quick job. The menu closes when it worked and tells why when it did not. */
  async function quick(work) {
    const mine = m;
    m.err = "";
    try {
      await work();
      if (m === mine && mine.level === "main") M.close(true);
    } catch (err) {
      if (m !== mine) return;
      m.err = err.message;
      M.follow();
    }
  }

  async function copy(c) {
    const mine = m;
    const ok = await I.copy(String(c.contact));
    if (m !== mine) return;
    m.copied = ok;
    m.manual = !ok;
    M.follow();
    if (ok) setTimeout(() => { if (m === mine) M.close(true); }, COPIED_MS);
    else {
      const box = m.el.querySelector(".hthoai-xoa-copyval");
      box.focus();
      box.select();
    }
  }

  function onClick(e) {
    const b = e.target.closest("[data-act]");
    if (!b || !m) return undefined;
    const id = m.id, act = b.dataset.act, c = I.chat(id), A = I.act;
    if (act.startsWith("mode_")) return quick(() => A.setReplier(id, { mode: act.slice(5) }));
    switch (act) {
      case "read": case "unread": return quick(() => A.setRead(id, act === "read"));
      case "pin": case "unpin": return quick(() => A.setPin(id, act === "pin"));
      case "hide": case "unhide": return quick(() => A.setHidden(id, act === "hide"));
      case "tags": return goLevel("tags");
      case "back": return goLevel("main");
      case "copy": return copy(c);
      case "tag": {
        const tag = I.shop.tags.find((g) => String(g.id) === b.dataset.tag);
        return tag && quick(() => A.setTag(id, tag, b.getAttribute("aria-checked") !== "true"));
      }
      case "tag_new":
        M.close();
        return I.thread.open(id, { tags: true });
      default:
        M.close(true);
        return A.run(act, id);
    }
  }

  function onKey(e) {
    if (I.menuKeys(e, m.el)) return;
    const act = document.activeElement && document.activeElement.dataset.act;
    if (e.key === "ArrowRight" && act === "tags") { e.preventDefault(); goLevel("tags"); }
    else if (e.key === "ArrowLeft" && m.level === "tags") { e.preventDefault(); goLevel("main"); }
    else if (e.key === "Tab") { e.preventDefault(); M.close(true); }
  }
})(typeof window === "undefined" ? globalThis : window);
