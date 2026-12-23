/* The head of the list: who looks after, which channels, which filters. One panel open at a time.
   Panels are drawn by the owner's own clicks only, never by a refresh. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, F = I.filters, L = I.list;

  const PANELS = { who: [".hthu-wm", ".hthu-whobtn"], pick: [".hthu-pk", ".hthu-picker"], filter: [".hthu-fm", ".hthu-fbtn"] };
  let el = null, open = "", cat = "time", search = "";
  const X = I.pops = {};
  const panel = (name = open) => el.querySelector(PANELS[name][0]);
  const opener = (name = open) => el.querySelector(PANELS[name][1]);

  // ---- Who looks after
  const WHO = ["you", "ai", "owner", ""];
  const dot = (who) => (who ? h`<span class="hthu-cham w-${who}"></span>` : ic("inbox"));
  const whoCount = (who, cls) => {
    const c = I.shop.counts;
    if (!c) return "";
    const n = who ? c[who] || 0 : ["you", "ai", "owner", "log"].reduce((sum, w) => sum + (c[w] || 0), 0);
    return h`<span class="hthu-qn${cls}">${n}</span>`;
  };
  const whoButton = (who) => h`${dot(who)}<span class="ib-who-t">${t("ib.wq_" + (who || "all"))}</span>${whoCount(who, who === "you" && " you")}${ic("chevron-down")}`;
  const whoMenu = (now) => WHO.map((w) => h`<button type="button" class="hthu-wm-o5${!w && " all"}${w === now && " on"}" role="menuitemradio" aria-checked="${w === now ? "true" : "false"}" data-who="${w}">${dot(w)}<span class="hthu-wm-chu"><b>${t("ib.wq_" + (w || "all"))}</b><small>${t(`ib.wq_${w || "all"}_d`)}</small></span>${whoCount(w)}<span class="hthu-wm-ck">${w === now && ic("check")}</span></button>`);

  // ---- Channels
  const accounts = () => I.shop.accounts.filter((a) => a.account_key);
  function pickerButton() {
    const picked = L.liveAccs(), all = accounts();
    const shown = picked.length ? all.filter((a) => picked.includes(a.account_key)) : all;
    const kinds = [...new Set(shown.map((a) => a.channel))].slice(0, 3);
    const name = !picked.length ? t("ib.pk_all") : picked.length === 1 && shown[0] ? shown[0].label : t("ib.pk_n", { n: picked.length });
    const more = !picked.length ? t("ib.pk_merge", { n: all.length })
      : picked.length === 1 && shown[0] ? I.channelName(shown[0].channel) : shown.map((a) => a.label).join(", ");
    return {
      title: `${name}: ${more}`,
      html: h`<span class="hthu-stack">${kinds.map((c) => I.logo(c, 18))}</span><span class="hthu-pk-tt"><b>${name}</b></span>${ic("chevron-down")}`,
    };
  }
  function pickerPanel() {
    const picked = L.liveAccs(), all = accounts(), waiting = (I.shop.counts || {}).you_by_account || {};
    const find = search.trim().toLowerCase();
    const fits = (a) => !find || [a.label, a.bot_name].some((s) => String(s || "").toLowerCase().includes(find));
    const count = (n) => n > 0 && h`<span class="hthu-cnt">${n}</span>`;
    const total = all.reduce((sum, a) => sum + (Number(waiting[a.account_key]) || 0), 0);
    const groups = [...new Set(all.map((a) => a.channel))].map((ch) => {
      const mine = all.filter((a) => a.channel === ch), shown = mine.filter(fits);
      if (!shown.length) return "";
      const words = t("ib.pk_grp_all", { channel: I.channelName(ch) });
      return h`<label class="hthu-pk-grp" title="${words}"><span class="hthu-pk-glogo">${I.logo(ch, 20)}</span><span class="hthu-pk-gname">${I.channelName(ch)}</span><span class="hthu-pk-gn">${shown.length}</span><input type="checkbox" class="ib-pk-ch" data-ch="${ch}" data-key="ch-${ch}" aria-label="${words}"${at("checked", mine.every((a) => picked.includes(a.account_key)))}></label>${
        shown.map((a) => {
          const on = picked.includes(a.account_key);
          return h`<label class="hthu-pk-it${on && " on"}" data-key="${a.account_key}"><input type="checkbox" class="ib-pk-acc" data-k="${a.account_key}"${at("checked", on)}><span class="hthu-pk-logo">${I.logo(ch, 20)}</span><span class="hthu-pk-chu"><b>${a.label}</b><small>${a.bot_name ? t("ib.pk_ai", { bot: a.bot_name }) : t("ib.pk_no_ai")}</small></span>${count(waiting[a.account_key])}</label>`;
        })}`;
    });
    return h`<div class="hthu-pk-tim"><span class="hthu-sicon">${ic("search")}</span><input type="search" class="hthu-pk-q" placeholder="${t("ib.pk_search")}" aria-label="${t("ib.pk_search")}" autocomplete="off"></div><label class="hthu-pk-it${!picked.length && " on"}"><input type="checkbox" class="ib-pk-all"${at("checked", !picked.length)}><span class="hthu-pk-logo">${ic("layers")}</span><span class="hthu-pk-chu"><b>${t("ib.pk_all")}</b><small>${t("ib.pk_all_sub")}</small></span>${count(total)}</label>${groups}<div class="hthu-pk-chan"><button type="button" class="hthu-lk ib-pk-manage">${ic("plus")}${t("ib.pk_manage")}</button><span class="hthu-pk-lam">${
      picked.length > 0 && h`<button type="button" class="s-btn-ghost ib-pk-clear">${t("ib.pk_clear")}</button>`}<button type="button" class="s-btn ib-pk-done">${t("ib.pk_done")}${picked.length > 0 && ` (${picked.length})`}</button></span></div>`;
  }
  function pick(change) {
    const next = new Set(L.liveAccs());
    change(next);
    drawAfter(L.setFilters((f) => {
      f.accs = [...next];
      f.channel = "";       // one channel picker at a time, or the two could exclude each other
    }));
  }

  // ---- Filters
  const CATS = [
    ["time", "calendar", "ib.f_time", ["when"]],
    ["tagsAny", "tag", "ib.f_tags_any", ["tagsAny"]],
    ["tagsNone", "tag", "ib.f_tags_none", ["tagsNone"]],
    ["type", "users", "ib.f_type", ["type"]],
    ["bot", "headset", "ib.f_bot", ["bot"]],
    ["status", "mail", "ib.f_status", ["status"]],
    ["last", "message-circle", "ib.f_last", ["lastBy"]],
    ["contact", "phone", "ib.f_info", ["contact", "pinned"]],
  ];
  const option = (type, name, value, on, words) => h`<label class="hthu-fm-o5"><input type="${type}"${type === "radio" && h` name="ib-f-${name}"`} data-k="${name}" value="${value}"${at("checked", on)}><span>${words}</span></label>`;
  const radios = (name, now, list) => list.map(([value, words]) => option("radio", name, value, now === value, words));

  const OPTIONS = {
    time(f) {
      const own = !!(f.when && f.when.from), now = own ? null : (f.when && f.when.preset) || "";
      return [h`<button type="button" class="s-btn-ghost hthu-fm-cal${own && " on"}">${ic("calendar")}<span>${own ? I.ports.dates.label(f.when) : t("ib.f_time_pick")}</span></button>`,
        radios("when", now, [["", t("nperiod.all")], ...I.ports.dates.presets().map((p) => [p.code, p.label])])];
    },
    tagsAny: (f) => tagTicks(f, "tagsAny"),
    tagsNone: (f) => tagTicks(f, "tagsNone"),
    type: (f, n) => radios("type", f.type, [["", t("ht.f_type_all")],
      ["group", t("ht.f_type_group", { n: (n.type || {}).group || 0 })], ["private", t("ht.f_type_private", { n: (n.type || {}).private || 0 })]]),
    bot(f, n) {
      const none = ((n.bots || {})[""] || {}).tong || 0;
      const bots = [...I.shop.bots].sort((a, b) => String(a.name).localeCompare(String(b.name), "vi"));
      return radios("bot", f.bot, [["", t("ht.f_bot_all", { n: n.tong || 0 })],
        ...bots.map((b) => [String(b.id), `${b.name} (${b.tong || 0})`]),
        ...(none || f.bot === "-" ? [["-", t("ht.f_bot_none", { n: none })]] : [])]);
    },
    status(f, n) {
      const s = n.status || {};
      return radios("status", f.status, [["", t("ht.f_st_all")], ["unread", t("ht.f_st_unread", { n: s.unread || 0 })],
        ["waiting", t("ht.f_st_wait", { n: s.need_reply || 0 })], ["hidden", t("ht.f_st_hidden", { n: s.hidden || 0 })]]);
    },
    last: (f) => radios("lastBy", f.lastBy, [["", t("ib.f_last_any")], ["customer", t("ib.f_last_customer")],
      ["ai", t("ib.f_last_ai")], ["human", t("ib.f_last_you")]]),
    contact: (f, n) => [option("checkbox", "contact", "1", !!f.contact, t("ht.f_st_contact", { n: n.has_contact || 0 })),
      option("checkbox", "pinned", "1", !!f.pinned, t("ib.f_pinned"))],
  };
  const tagTicks = (f, k) => (I.shop.tags.length
    ? I.shop.tags.map((g) => option("checkbox", k, String(g.id), f[k].includes(String(g.id)), I.tagHtml(g)))
    : h`<div class="hthu-fm-khong">${t("ib.f_no_tags")}</div>`);

  function filterPanel() {
    const f = L.filters();
    return h`<div class="ib-fm-cats"><div class="hthu-fm-dauh">${t("ib.f_title")}</div>${CATS.map(([id, icon, key, fields]) => {
      const n = F.count(f, fields);
      return h`<button type="button" class="hthu-fm-loai${id === cat && " on"}" data-cat="${id}">${ic(icon)}<span>${t(key)}</span>${n > 0 && h`<span class="hthu-fm-so">${n}</span>`}</button>`;
    })}</div><div class="hthu-fm-opts" data-cat="${cat}">${OPTIONS[cat](f, L.st.facets || {})}</div><div class="hthu-fm-ft"><button type="button" class="hthu-lk ib-fm-clear">${t("ib.f_clear")}</button><button type="button" class="s-btn ib-fm-done">${t("ib.f_done")}</button></div>`;
  }

  // ---- Opening, closing, drawing
  function drawPanel() {
    if (!open) return;
    const box = panel();
    I.draw(box, open === "who" ? h`${whoMenu(L.filters().who)}` : open === "pick" ? pickerPanel() : filterPanel());
    if (open !== "pick") return;
    const picked = L.liveAccs();
    for (const input of box.querySelectorAll(".ib-pk-ch")) {
      const mine = accounts().filter((a) => a.channel === input.dataset.ch).filter((a) => picked.includes(a.account_key));
      input.indeterminate = mine.length > 0 && !input.checked;
    }
  }
  /* The tick shows at once; the numbers follow when the list has answered. */
  const drawAfter = (asked) => { drawPanel(); return asked; };

  X.openName = () => open;
  X.open = (name) => {
    X.close();
    I.menu.close();
    open = name;
    search = "";
    const box = panel();
    box.hidden = false;
    opener().setAttribute("aria-expanded", "true");
    drawPanel();
    const first = box.querySelector({ who: ".hthu-wm-o5.on", pick: ".hthu-pk-q", filter: ".hthu-fm-loai.on" }[name]);
    if (first) first.focus();
  };
  X.close = (backToButton) => {
    if (!open || !el) { open = ""; return; }
    const box = panel(), btn = opener();
    open = "";
    box.hidden = true;
    box.innerHTML = "";
    box.__html = null;
    btn.setAttribute("aria-expanded", "false");
    I.ports.dates.close();
    if (backToButton) btn.focus();
  };
  X.outside = (target) => {
    if (open && !panel().contains(target) && !opener().contains(target) && !I.ports.dates.owns(target)) X.close();
  };
  X.escape = (target) => {
    if (!open || I.ports.dates.owns(target)) return false;
    X.close(true);
    return true;
  };

  X.drawHead = () => {
    if (!el) return;
    const f = L.filters(), who = opener("who"), pk = opener("pick"), fb = opener("filter");
    I.draw(who, whoButton(f.who));
    who.classList.toggle("w-you", f.who === "you");
    const face = pickerButton();
    I.draw(pk, face.html);
    const chips = F.chips(f, I.shop);
    I.draw(fb, h`${ic("sliders-horizontal")}<span class="hthu-fbtn-so"${at("hidden", !chips.length)}>${chips.length}</span>`);
    fb.classList.toggle("on", chips.length > 0);
    I.draw(el.querySelector(".hthu-activef"), h`${chips.map((c) => h`<span class="hthu-fchip" data-key="${c.k}:${c.v}"><span>${c.text}</span><button type="button" data-k="${c.k}" data-v="${c.v}" aria-label="${t("ib.fc_remove", { f: c.text })}">${ic("x")}</button></span>`)}`);
    const names = [[who, "aria-label", t("ib.quick_aria")], [pk, "title", face.title], [pk, "aria-label", face.title],
      [fb, "aria-label", t("ib.f_aria")], [fb, "title", t("ib.f_aria")], [panel("who"), "aria-label", t("ib.quick_aria")],
      [panel("pick"), "aria-label", t("ib.pk_aria")], [panel("filter"), "aria-label", t("ib.f_title")]];
    for (const [node, attr, words] of names) if (node.getAttribute(attr) !== words) node.setAttribute(attr, words);
  };

  X.mount = (column) => {
    el = column;
    open = "";
    for (const name of Object.keys(PANELS)) I.on(opener(name), "click", () => (open === name ? X.close(true) : X.open(name)));

    I.on(el.querySelector(".hthu-activef"), "click", (e) => {
      const b = e.target.closest("button[data-k]");
      if (b) L.setFilters((f) => F.drop(f, b.dataset.k, b.dataset.v));
    });

    I.on(panel("who"), "click", (e) => {
      const b = e.target.closest("[data-who]");
      if (!b) return;
      X.close(true);
      if (b.dataset.who !== L.filters().who) L.setFilters((f) => { f.who = b.dataset.who; });
    });
    I.on(panel("who"), "keydown", (e) => {
      if (e.key === "Tab") X.close();
      else I.menuKeys(e, panel("who"));
    });

    const pk = panel("pick");
    I.on(pk, "input", (e) => {
      if (!e.target.classList.contains("hthu-pk-q")) return;
      search = e.target.value;
      drawPanel();
    });
    I.on(pk, "change", (e) => {
      const b = e.target, on = b.checked;
      if (b.classList.contains("ib-pk-all")) pick((s) => s.clear());
      else if (b.classList.contains("ib-pk-acc")) pick((s) => (on ? s.add(b.dataset.k) : s.delete(b.dataset.k)));
      else if (b.classList.contains("ib-pk-ch")) {
        pick((s) => accounts().filter((a) => a.channel === b.dataset.ch).forEach((a) => (on ? s.add(a.account_key) : s.delete(a.account_key))));
      }
    });
    I.on(pk, "click", (e) => {
      if (e.target.closest(".ib-pk-done")) X.close(true);
      else if (e.target.closest(".ib-pk-clear")) { pick((s) => s.clear()); pk.querySelector(".ib-pk-done").focus(); }
      else if (e.target.closest(".ib-pk-manage")) { X.close(); I.page.selectTab("kenh"); }
    });

    const fm = panel("filter");
    I.on(fm, "click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.cat) { cat = b.dataset.cat; drawPanel(); }
      else if (b.classList.contains("ib-fm-done")) X.close(true);
      else if (b.classList.contains("ib-fm-clear")) drawAfter(L.setFilters(F.clearPanel));
      else if (b.classList.contains("hthu-fm-cal")) {
        I.ports.dates.open(b, L.filters().when, (when) => {
          const next = F.clean({ who: "", when }).when;
          drawAfter(L.setFilters((f) => { f.when = next; }));
        });
      }
    });
    I.on(fm, "change", (e) => {
      const { k } = e.target.dataset, { value, checked } = e.target;
      if (!k) return;
      drawAfter(L.setFilters((f) => {
        if (k === "when") f.when = value ? { preset: value } : null;
        else if (Array.isArray(f[k])) {
          f[k] = checked ? [...f[k], value] : f[k].filter((x) => x !== value);
          const other = k === "tagsAny" ? "tagsNone" : "tagsAny";
          if (checked) f[other] = f[other].filter((x) => x !== value);
        } else f[k] = e.target.type === "checkbox" && !checked ? "" : value;
      }));
    });
    X.drawHead();
  };
})(typeof window === "undefined" ? globalThis : window);
