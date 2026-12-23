/* Who answers this chat: three buttons, the chip and sheet of a narrow screen, the status bar. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, T = I.thread;
  const X = I.mode = {};
  const MODES = [["ai", "sparkles"], ["draft", "pen-line"], ["human", "hand"]];
  let sheet = false;

  const choosable = X.choosable = (c) => !!c.bot_id && !!c.ai_allowed;
  const why = (c) => h`<b>${I.whoName(c)}:</b> ${I.whoSentence(c)}`;

  X.headHtml = (c) => {
    if (!choosable(c)) return "";
    const now = I.act.mode(c), icon = MODES.find((m) => m[0] === now)[1];
    return h`<span class="hthu-hmode" title="${I.whoName(c)}: ${I.whoSentence(c)}"><span class="hthu-chedo-l">${t("ib.ai_lbl")}</span><span class="hthu-chedo" role="group" aria-label="${t("ib.ai_lbl")}">${
      MODES.map(([m, i]) => h`<button type="button" class="hthu-m m-${m}${m === now && " on"}" data-m="${m}" aria-pressed="${m === now ? "true" : "false"}">${ic(i)}<span class="hthu-l-long">${t("ib.m_" + m)}</span><span class="hthu-l-short">${t(`ib.m_${m}_s`)}</span></button>`)}</span></span><button type="button" class="hthu-mchip m-${now}" aria-haspopup="dialog" aria-label="${t("ib.mchip_aria", { mode: t(`ib.m_${now}_s`) })}">${ic(icon)}<span>${t(`ib.m_${now}_s`)}</span>${ic("chevron-down")}</button>`;
  };

  X.barHtml = (c) => {
    const three = choosable(c), who = I.who(c);
    let does = "";
    if (three) does = I.act.mode(c) === "human" && h`<button type="button" class="hthu-lk ib-back-ai">${t("ib.back_ai")}</button>`;
    else if (c.bot_id && c.ai_pending) does = h`<button type="button" class="s-btn ib-allow" data-on="1">${ic("check")}${t("ib.allow")}</button><button type="button" class="s-btn-ghost ib-allow" data-on="0">${t("ib.dismiss")}</button>`;
    else if (c.bot_id) does = h`<button type="button" class="s-btn ib-allow" data-on="1">${ic("sparkles")}${t("ib.allow_here")}</button>`;
    else if (c.who_code !== "no_bot_wanted") does = h`<button type="button" class="s-btn-ghost ib-make-bot">${ic("plus")}${t("ib.make_bot")}</button>`;
    return h`<div class="hthu-aibar w-${who}"${at("hidden", three && who !== "you")}><span class="hthu-say"><span class="hthu-cham w-${who}"></span><span>${why(c)}</span></span>${does}</div>`;
  };

  X.sheetHtml = (c) => {
    if (!choosable(c)) sheet = false;
    if (!sheet) return h`<div class="hthu-msheet" hidden></div>`;
    const now = I.act.mode(c);
    return h`<div class="hthu-msheet"><div class="hthu-msheet-nen" data-close></div><div class="hthu-msheet-hop" role="dialog" aria-modal="true" aria-labelledby="ibMsheetH"><span class="hthu-msheet-cam" aria-hidden="true"></span><h3 id="ibMsheetH">${t("ib.msheet_h")}</h3>${
      MODES.map(([m, i]) => h`<button type="button" class="hthu-mso m-${m}${m === now && " on"}" role="menuitemradio" aria-checked="${m === now ? "true" : "false"}" data-m="${m}"><span class="hthu-mso-hinh">${ic(i)}</span><span class="hthu-wm-chu"><b>${t(`ib.m_${m}_s`)}</b><small>${t(`ib.m_${m}_d`)}</small></span><span class="hthu-wm-ck">${m === now && ic("check")}</span></button>`)}<button type="button" class="hthu-mso-tin2">${ic("info")}<span>${t("ib.info_t")}</span></button></div></div>`;
  };

  const chip = () => T.column() && T.column().querySelector(".hthu-mchip");
  X.closeSheet = (back) => {
    if (!sheet) return false;
    sheet = false;
    T.draw();
    if (back && chip()) chip().focus();
    return true;
  };
  X.forgetSheet = () => { sheet = false; };

  /* From this column: a refusal is told above the reply box, next to the true state. */
  X.choose = (want) => {
    const id = T.current();
    return I.act.setReplier(id, want).then(() => I.reply.note(id, ""), (err) => I.reply.note(id, t("ht.act_fail", { err: err.message }), true));
  };

  X.mount = (col) => {
    I.on(col, "click", (e) => {
      const hit = (sel) => e.target.closest(sel);
      let b;
      if ((b = hit(".hthu-m"))) X.choose({ mode: b.dataset.m });
      else if (hit(".ib-back-ai")) X.choose({ mode: "ai" });
      else if ((b = hit(".ib-allow"))) X.choose({ on: b.dataset.on === "1" });
      else if (hit(".ib-make-bot")) I.page.makeBot(T.chat());
      else if (hit(".hthu-mchip")) {
        sheet = true;
        T.draw();
        col.querySelector(".hthu-mso.on").focus();
      } else if (hit("[data-close]")) X.closeSheet(true);
      else if ((b = hit(".hthu-mso"))) { X.closeSheet(true); X.choose({ mode: b.dataset.m }); }
      else if (hit(".hthu-mso-tin2")) { X.closeSheet(true); I.side.open("info", chip()); }
    });
    I.on(col, "keydown", (e) => {
      const box = e.target.closest(".hthu-msheet-hop");
      if (!box || I.menuKeys(e, box)) return;
      if (e.key !== "Tab") return;
      // Focus goes round inside the sheet while it covers the chat.
      const all = [...box.querySelectorAll("button")], last = all.length - 1, now = all.indexOf(document.activeElement);
      if (now === (e.shiftKey ? 0 : last)) {
        e.preventDefault();
        all[e.shiftKey ? last : 0].focus();
      }
    });
  };
})(typeof window === "undefined" ? globalThis : window);
