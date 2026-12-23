/* What can be done to one chat: shared by the row menu, the head of the chat and the side panel. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I;
  const A = I.act = {};
  const post = (id, tail, form = {}) => I.convApi(id, tail, { form });
  const flag = (on) => (on ? "1" : "0");
  const nameVars = (c) => ({ ten: I.chatName(c) });
  const refresh = (id) => I.page.acted(id);
  const sayError = (err) => I.ports.tell(t("ht.rm_err", { err: err.message }));

  /* Shows the change first, asks the server, and takes it back when refused. */
  async function optimistic(id, change, ask) {
    const c = I.chat(id), before = {};
    for (const k of Object.keys(change)) before[k] = c[k];
    I.mutate(id, change);
    try { await ask(); } catch (err) { I.mutate(id, before); throw err; }
    I.mutate(id, {});       // answers asked for before this moment are already old
    refresh(id);
  }

  A.setRead = (id, read) => optimistic(id, { unread_count: read ? 0 : Math.max(1, I.chat(id).unread_count || 0) }, () => post(id, read ? "/read" : "/unread"));
  A.setPin = (id, on) => optimistic(id, { pinned: on }, () => post(id, "/pin", { pinned: flag(on) }));
  A.setHidden = (id, on) => optimistic(id, { hidden: on }, () => post(id, "/hide", { hidden: flag(on) }));
  A.unpinFromRow = (id) => A.setPin(id, false).catch((err) => I.toast(t("ht.rm_err", { err: err.message })));

  /* Ticks tags one after another; the server's list counts once no tick is waiting. */
  const tagJobs = new Map();
  A.setTag = async (id, tag, on) => {
    const c = I.chat(id), key = String(id), sure = c.tags || [];
    const others = sure.filter((g) => String(g.id) !== String(tag.id));
    I.mutate(id, { tags: on ? [...others, tag] : others });
    tagJobs.set(key, (tagJobs.get(key) || 0) + 1);
    let res = null, err = null;
    try { res = await I.chain("tags" + key, () => post(id, "/tags", { tag_id: tag.id, on: flag(on) })); } catch (e) { err = e; }
    tagJobs.set(key, tagJobs.get(key) - 1);
    if (err) {
      const now = (I.chat(id) || {}).tags || [], rest = now.filter((g) => String(g.id) !== String(tag.id));
      I.mutate(id, { tags: on ? rest : [...rest, tag] });
      throw err;
    }
    if (!tagJobs.get(key)) { I.mutate(id, { tags: res.tags || [] }); refresh(id); }
  };

  // ---- Who answers. `want`: {on, mode}; what is left out stays as it is.
  const mode = A.mode = (c) => (["draft", "human"].includes(c.mode) ? c.mode : "ai");
  A.setReplier = (id, want, quiet) => I.chain("mode" + id, async () => {
    const c = I.chat(id);
    if (!c) return;
    const was = { on: !!c.ai_allowed, mode: mode(c) };
    const next = { on: want.on ?? (want.mode ? true : was.on), mode: want.mode || was.mode };
    const dismiss = !was.on && want.on === false && !want.mode;
    if (!dismiss && next.on === was.on && next.mode === was.mode) return;
    const bot = c.bot_name || t("ht.bot");
    I.mutate(id, { ai_allowed: next.on, mode: next.mode });
    const undone = { ai_allowed: was.on, mode: was.mode };
    try {
      if (dismiss || next.on !== was.on) {
        await post(id, "/ai", { on: flag(next.on) });
        undone.ai_allowed = next.on;
      }
      if (next.mode !== was.mode) await post(id, "/mode", { mode: next.mode });
    } catch (err) {
      I.mutate(id, undone);
      refresh(id);
      throw err;
    }
    I.mutate(id, {});
    refresh(id);
    if (quiet) return;
    const back = () => A.setReplier(id, was, true).catch((err) => I.reply.note(id, t("ht.act_fail", { err: err.message }), true));
    if (dismiss) I.toast(t("ib.t_dismissed"));
    else I.toast(t(next.on === was.on ? "ib.t_mode_" + next.mode : next.on ? "ib.t_ai_on" : "ib.t_ai_off", { bot }), back);
  });

  // ---- Jobs that ask first, or have a box of their own. Return true when done.
  const asked = (work) => async (id) => {
    const c = I.chat(id);
    if (!c) return false;
    try { return await work(c, id) !== false; } catch (err) { sayError(err); return false; }
  };
  const sure = async (key, c) => !!(await I.ports.ask(t(key, nameVars(c))));

  A.block = asked(async (c, id) => {
    const reach = I.kind(c).block;
    if (!await sure("ht.block_q_" + reach, c)) return false;
    await post(id, "/block");
    I.mutate(id, { hidden: true, mode: "human", metadata: { ...I.meta(I.chat(id)), blocked: true } });
    refresh(id);
    I.ports.tell(t(reach === "local" ? "ht.blocked_local" : "ht.blocked", nameVars(c)));
    return true;
  });
  A.unblock = asked(async (c, id) => {
    if (!await sure("ht.unblock_q", c)) return false;
    const res = await post(id, "/unblock");
    const now = res.conversation || {};
    I.mutate(id, { hidden: false, ...now, metadata: { ...I.meta(I.chat(id)), ...now.metadata, blocked: false } });
    refresh(id);
    return true;
  });
  const vanish = (key, tail, form, done) => asked(async (c, id) => {
    const vars = nameVars(c);
    if (!await sure(typeof key === "function" ? key(c) : key, c)) return false;
    const res = await post(id, tail, form);
    I.forget(id);
    if (Array.isArray(res.chats)) res.chats.forEach((x) => I.forget(x.id ?? x));
    refresh(id);
    I.toast(t(done, { ...vars, n: Array.isArray(res.chats) ? res.chats.length : res.chats }));
    return true;
  });
  A.leave = vanish("ht.leave_q", "/leave", {}, "ht.left");
  A.remove = vanish((c) => "ht.del_q_" + I.kind(c).del, "/delete", {}, "ht.deleted");
  A.erase = vanish("ht.erase_q", "/erase-customer", { confirm: 1 }, "ht.erased");

  const remoteWay = (c) => (["title", "alias"].includes(c.rename_remote) ? c.rename_remote : "local");
  A.rename = (id) => {
    const c = I.chat(id);
    if (!c) return;
    const kind = I.kindName(c);
    I.ports.editLine({
      title: t("ht.rename_t", nameVars(c)), value: I.chatName(c), max: 120, placeholder: t("ht.rename_ph"),
      note: t("ht.rename_hint_" + remoteWay(c), { kenh: kind }), saveLabel: t("ht.rename_save"),
      /* The box stays open with the reason when this fails. */
      async save(value) {
        const res = await post(id, "/rename", { name: value });
        if (res.unchanged) return;
        I.mutate(id, res.conversation || { title: value });
        refresh(id);
        if (res.warning) I.ports.tell(res.warning);
        else I.toast(t(res.remote ? "ht.renamed_remote" : "ht.renamed", { ten: I.chatName(I.chat(id) || { title: value }), kenh: kind }));
      },
    });
  };

  // ---- Profile card
  let card = null;
  A.closeProfile = () => {
    if (!card) return false;
    const { el, back } = card;
    card = null;
    el.remove();
    if (back && back.isConnected) back.focus();
    return true;
  };
  A.profile = async (id) => {
    const c = I.chat(id);
    if (!c) return;
    A.closeProfile();
    const el = document.createElement("div"), mine = card = { el, back: document.activeElement };
    el.className = "hthoai-hop2";
    el.innerHTML = String(h`<div class="hthoai-phieu hthoai-prof" role="dialog" aria-modal="true" aria-label="${t("ht.rm_profile")}"><div class="hthoai-prof-than">${I.spin()} ${t("ht.prof_loading")}</div><div class="hthoai-phieu-lam"><button type="button" class="s-btn-ghost ht-close">${t("common.close")}</button></div></div>`);
    I.on(el, "click", (e) => { if (e.target === el || e.target.closest(".ht-close")) A.closeProfile(); });
    document.body.appendChild(el);
    el.querySelector(".ht-close").focus();
    let html;
    try {
      const p = await I.convApi(id, "/profile");
      const pic = I.linkTo(p.picture), url = I.linkTo(p.url), name = p.name || I.chatName(c);
      html = h`${pic ? h`<img class="hthoai-prof-pic" src="${pic}" referrerpolicy="no-referrer" alt="">` : h`<span class="hthoai-prof-pic hthoai-prof-khong">${I.initial(name)}</span>`}<div class="hthoai-prof-ten"><b>${name}</b>${p.username && h`<small>@${p.username}</small>`}</div>${
        p.phone && h`<div class="hthoai-prof-hang">${ic("phone")}${p.phone}</div>`}${
        url && h`<a class="s-btn hthoai-prof-mo" href="${url}" target="_blank" rel="noopener noreferrer">${ic("external-link")}${t("ht.prof_open")}</a>`}${
        p.note && h`<div class="hthoai-prof-ghi">${p.note}</div>`}`;
    } catch (err) {
      html = h`<div class="hthoai-prof-ghi">${ic("triangle-alert")}${err.message}</div>`;
    }
    if (card === mine) I.draw(el.querySelector(".hthoai-prof-than"), html);
  };

  // ---- The jobs as menu lines: {act, icon, words, sub, on, role, danger, end} or {line, title}
  const blockLine = (c) => (I.meta(c).blocked
    ? { act: "unblock", icon: "circle-check", words: t("ht.rm_unblock") }
    : { act: "block", icon: "ban", words: t("ht.rm_block"), sub: t("ht.rm_block_sub_" + I.kind(c).block) });
  const lastLines = (c) => {
    const k = I.kind(c), out = [];
    if (k.leave && !I.meta(c).left) out.push({ act: "leave", icon: "log-out", words: t("ht.rm_leave"), sub: t("ht.rm_leave_sub"), danger: true });
    out.push({ act: "delete", icon: "trash-2", words: t("ht.rm_delete"), sub: t("ht.rm_delete_sub_" + k.delSub), danger: true });
    return out;
  };

  A.menuLines = (c) => {
    const k = I.kind(c), out = [], tags = c.tags || [];
    out.push(Number(c.unread_count) > 0 ? { act: "read", icon: "mail-open", words: t("ht.rm_read") } : { act: "unread", icon: "mail", words: t("ht.rm_unread") });
    out.push(c.pinned ? { act: "unpin", icon: "pin-off", words: t("ht.rm_unpin") } : { act: "pin", icon: "pin", words: t("ht.rm_pin") });
    out.push({ act: "tags", icon: "tag", words: t("ht.rm_tags"), sub: tags.map((g) => g.name).join(", "), popup: true, end: "chevron-right" });
    out.push({ act: "rename", icon: "pencil", words: t("ht.rm_rename"), sub: t("ht.rm_rename_sub_" + remoteWay(c), { kenh: I.kindName(c) }) });
    if (c.bot_id && c.ai_allowed) {
      out.push({ line: true, title: t("ht.rm_mode") });
      const now = mode(c);
      for (const [m, icon, key] of [["ai", "sparkles", "ht.rm_mode_ai"], ["draft", "pen-line", "ib.m_draft"], ["human", "hand", "ht.rm_mode_human"]]) {
        out.push({ act: "mode_" + m, icon, words: t(key), role: "menuitemradio", on: m === now, end: m === now && "check" });
      }
    }
    if (c.contact) {
      const mail = String(c.contact).includes("@");
      out.push({ line: true }, { act: "copy", icon: mail ? "mail" : "phone", words: t(mail ? "ht.rm_copy_email" : "ht.rm_copy_phone"), sub: c.contact });
    }
    out.push({ line: true }, c.hidden ? { act: "unhide", icon: "eye", words: t("ht.rm_unhide") }
      : { act: "hide", icon: "eye-off", words: t("ht.rm_hide"), sub: t("ht.rm_hide_sub") });
    if (k.profile) out.push({ act: "profile", icon: "circle-user", words: t("ht.rm_profile") });
    return out.concat(blockLine(c), lastLines(c));
  };

  /* The lines at the foot of the side panel. */
  A.footLines = (c) => {
    const out = [blockLine(c), ...lastLines(c)];
    if (c.chat_type !== "group" && !I.kind(c).comment) {
      out.push({ act: "erase", icon: "eraser", words: t("ht.rm_erase"), sub: t("ht.rm_erase_sub"), danger: true });
    }
    return out;
  };

  /* `menu`: false outside a menu, where the menu roles would be a lie. */
  A.lineHtml = (x, menu = true) => {
    if (x.line) return h`<div class="hthoai-xoa-ngan" role="separator"></div>${x.title && h`<div class="hthoai-xoa-dauh">${x.title}</div>`}`;
    const role = x.role || "menuitem";
    return h`<button type="button" class="hthoai-xoa-it${x.on && " on"}${x.done && " done"}${x.danger && " danger"}"${menu && at("role", role)} data-act="${x.act}"${menu && role !== "menuitem" && at("aria-checked", x.on ? "true" : "false")}${menu && x.popup && at("aria-haspopup", "menu")}><span class="hthoai-xoa-hinh">${ic(x.icon)}</span><span class="hthoai-xoa-chu"><span>${x.words}</span>${x.sub && h`<small>${x.sub}</small>`}</span>${x.end && h`<span class="hthoai-xoa-end">${ic(x.end)}</span>`}</button>`;
  };
  A.footHtml = (c) => h`${A.footLines(c).map((x) => A.lineHtml(x, false))}`;

  /* Jobs that leave the menu and speak for themselves. */
  A.run = (act, id) => ({
    rename: A.rename, profile: A.profile, block: A.block, unblock: A.unblock, leave: A.leave, delete: A.remove, erase: A.erase,
  }[act] || (() => false))(id);
})(typeof window === "undefined" ? globalThis : window);
