/* Pinned messages: the bar, its list and menus, and travelling to a pinned message. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { t } = I, T = I.thread;
  const X = I.pins = {};
  const FLASH_MS = 2000, SEEK_STEP = 200, MAX_PINS = 20;

  let open = false, menu = "", seek = 0, finding = null;
  const busy = new Set();
  const bar = () => (T.column() ? T.column().querySelector(".hthoai-pinbar") : null);
  const button = (mid) => bar() && [...bar().querySelectorAll("[data-pin-menu]")].find((b) => b.getAttribute("data-pin-menu") === mid);

  X.reset = () => {
    open = false;
    menu = "";
    ++seek;
    I.hideToast(finding || {});
    finding = null;
  };

  /* What a pinned message holds, for the bar: {kind, name, text}. Never a server path. */
  function read(pin, chatId) {
    const got = root.NaotaHtMedia.phanTich(pin, chatId);
    if (got.anh) return { kind: "image", name: "", text: got.chu };
    if (got.file) return { kind: pin.message_type === "audio" ? "audio" : "file", name: got.file.ten, text: got.chu };
    return { kind: pin.message_type || "text", name: "", text: got.chu };
  }

  X.draw = (host, c, rec) => {
    const { pins } = rec;
    if (pins.length < 2) open = false;
    if (menu && !pins.some((p) => String(p.message_id) === menu)) menu = "";
    host.hidden = !pins.length;
    host.classList.toggle("open", open);
    if (!pins.length) { host.textContent = ""; return false; }
    return I.ports.pinBar.render(host, {
      pins, open, menu, nameOf: (p) => I.msg.speaker(p, c), contentOf: (p) => read(p, c.id),
    });
  };
  const draw = () => { if (T.chat() && bar()) T.draw(); };

  /* action: pin, unpin, top. A second click on the same message waits for nothing: it is dropped. */
  X.change = async (mid, action, quiet) => {
    const id = T.current(), rec = T.record(), key = id + "/" + mid;
    if (!rec || busy.has(key)) return;
    busy.add(key);
    try {
      const res = await I.convApi(id, "/pins", { form: { message_id: mid, action } });
      rec.pins = res.pins || [];
      rec.pinStamp = I.stamp();
      if (T.current() === id) draw();
      if (action === "unpin" && !quiet) {
        I.toast(t("pin.unpinned"), () => {
          if (T.current() === id) X.change(mid, "pin", true);
          else I.convApi(id, "/pins", { form: { message_id: mid, action: "pin" } }).catch(sayError);
        });
      }
    } catch (err) { sayError(err); } finally { busy.delete(key); }
  };
  const sayError = (err) => I.toast(err.message === "too_many" ? t("pin.too_many", { n: MAX_PINS }) : t("pin.err", { err: err.message }));
  const isPinned = (mid) => T.record().pins.some((p) => String(p.message_id) === String(mid));

  X.goTo = async (mid) => {
    const mine = ++seek, rec = T.record();
    const pin = rec.pins.find((p) => String(p.message_id) === mid);
    open = false;
    menu = "";
    draw();
    const lost = () => I.toast(t("pin.gone"));
    if (pin && pin.gone) return lost();
    if (!T.find(mid)) {
      finding = I.toast(t("pin.finding"), null, true);
      try {
        while (mine === seek && !T.find(mid) && await T.loadOlder(SEEK_STEP));
      } catch (err) {
        if (mine === seek) { X.reset(); sayError(err); }
        return undefined;
      }
      if (mine !== seek) return undefined;
      I.hideToast(finding);
      finding = null;
      if (!T.find(mid)) return lost();
    }
    const el = T.find(mid), calm = root.matchMedia("(prefers-reduced-motion: reduce)").matches;
    T.freeScroll();
    el.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
    el.classList.remove("pin-flash");
    void el.offsetWidth;                     // lets the same animation start over
    el.classList.add("pin-flash");
    clearTimeout(el.__flash);
    el.__flash = setTimeout(() => el.classList.remove("pin-flash"), FLASH_MS);
    return undefined;
  };

  /* Lines of the long-press card of a message, or null when it has none. */
  X.holdItems = (target) => {
    const el = target.closest(".hthoai-tin[data-mid]"), m = el && T.message(el.getAttribute("data-mid"));
    if (!m || !I.msg.canPin(m)) return null;
    const on = isPinned(m.id), words = root.NaotaHtMedia.phanTich(m, T.current()).chu;
    const items = [{ icon: on ? "pin-off" : "pin", label: t(on ? "pin.unpin" : "pin.pin"), run: () => X.change(String(m.id), on ? "unpin" : "pin") }];
    if (words) items.push({ icon: "copy", label: t("pin.copy"), run: () => I.copy(words) });
    return { target: el, items };
  };

  const setMenu = (mid) => { menu = mid; draw(); };
  const setOpen = (on) => { open = on; menu = ""; draw(); };
  X.outside = (target) => {
    if (!open && !menu) return;
    if (!bar() || !bar().contains(target)) setOpen(false);
    else if (menu && !target.closest(".ghim-bang, [data-pin-menu]")) setMenu("");
  };
  X.escape = () => {
    if (menu) {
      const back = menu;
      setMenu("");
      if (button(back)) button(back).focus();
      return true;
    }
    if (!open) return false;
    setOpen(false);
    return true;
  };

  X.mount = (col) => {
    I.on(col, "click", (e) => {
      const pin = e.target.closest("[data-mpin]");
      if (pin) { X.change(pin.dataset.mpin, isPinned(pin.dataset.mpin) ? "unpin" : "pin"); return; }
      if (!e.target.closest(".hthoai-pinbar")) return;
      const hit = (sel) => e.target.closest(sel);
      let b;
      if ((b = hit("[data-pin-act]"))) {
        const mid = b.getAttribute("data-mid"), act = b.getAttribute("data-pin-act");
        setMenu("");
        X.change(mid, act);
      } else if ((b = hit("[data-pin-menu]"))) {
        const mid = b.getAttribute("data-pin-menu");
        setMenu(menu === mid ? "" : mid);
        // A click made by the keyboard has no pointer count.
        const first = menu && e.detail === 0 && bar().querySelector(".ghim-bang button");
        if (first) first.focus();
      } else if (hit(".ghim-less")) {
        setOpen(false);
        const more = bar().querySelector(".ghim-them");
        if (more) more.focus();
      } else if (hit(".ghim-them")) setOpen(!open);
      else if ((b = hit("[data-pin-go]"))) X.goTo(b.getAttribute("data-pin-go"));
    });
    I.on(col, "keydown", (e) => {
      const box = e.target.closest(".ghim-bang");
      if (box) I.ports.pinBar.keys(e, box);
    });
  };
})(typeof window === "undefined" ? globalThis : window);
