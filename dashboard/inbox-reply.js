/* The reply box: words and files kept per box, sending, comments and the private first message. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t, tip } = I, T = I.thread;
  const R = I.reply = {};
  const MAX_MB = 25;

  // Key of a box: the chat id, or "id#comment" for the private message to one comment.
  const boxes = new Map();         // key -> {text, files: [{file, url, name}]}
  const notes = new Map();         // chat id -> {words, bad}
  const sending = new Set();       // keys
  let priv = null;                 // {ext, name, quote} while the private frame is shown
  let target = null;               // {mid, name, quote}: the comment being answered in public
  let over = false, asking = false;

  R.priv = () => priv;
  R.boxKey = () => (priv ? `${T.current()}#${priv.ext}` : String(T.current()));
  const boxOf = (key) => {
    if (!boxes.has(key)) boxes.set(key, { text: "", files: [] });
    return boxes.get(key);
  };
  const area = () => (T.column() ? T.column().querySelector(".hthu-cin textarea") : null);
  const shownArea = (key) => (T.current() && R.boxKey() === key ? area() : null);

  // ---- Words
  R.textOf = (key) => boxOf(key).text;
  R.text = () => R.textOf(R.boxKey());
  R.setText = (key, text) => {
    boxOf(key).text = text;
    const ta = shownArea(key);
    if (ta && ta.value !== text) { ta.value = text; R.grow(ta); }
  };
  /* Takes the words that were used out of a box and keeps what was typed after them. */
  R.takeSent = (key, sent) => {
    const { text } = boxOf(key);
    if (text.startsWith(sent)) R.setText(key, text.slice(sent.length).trimStart());
  };
  R.addText = (key, text, first) => {
    const has = boxOf(key).text;
    R.setText(key, !has.trim() ? text : first ? `${text}\n${has}` : `${has}\n${text}`);
  };
  /* A dropped draft gives its order back, but never over words already typed. */
  R.giveBack = (id, text) => {
    if (boxOf(id).text.trim()) return;
    R.setText(id, text);
    if (shownArea(id)) R.focusEnd();
  };
  R.grow = (ta) => {
    ta.style.height = "auto";
    ta.style.height = ta.scrollHeight + ta.offsetHeight - ta.clientHeight + "px";
  };
  R.focusEnd = () => {
    const ta = area();
    if (!ta) return;
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  };

  // ---- The line above the box
  R.note = (id, words, bad) => {
    if (words) notes.set(String(id), { words, bad: !!bad });
    else if (!notes.delete(String(id))) return;
    if (T.current() === String(id)) T.draw();
  };

  /* Leaving a chat closes what was half open; typed words and waiting files stay. */
  R.leave = (id) => {
    I.mic.cancel();
    I.mode.forgetSheet();
    I.ai.forget(id);
    notes.delete(id);
    priv = target = null;
    over = false;
  };
  R.drop = (id) => {
    for (const [key, b] of [...boxes]) {
      if (key !== id && !key.startsWith(id + "#")) continue;
      b.files.forEach(free);
      boxes.delete(key);
    }
    notes.delete(id);
    I.ai.forget(id);
  };

  // ---- What this chat may send
  const can = (c) => (I.channel(c.channel) || {}).nang_luc || {};
  R.canReply = (c) => !!(can(c).tra_loi_tu_naota ?? true);
  /* "any", "image" or "none" */
  R.fileRule = (c, inPrivate) => (inPrivate ? "none" : I.kind(c).files || (can(c).gui_file ? "any" : "none"));
  R.hint = (c, now = { priv, target }) => {
    if (now.priv) return t("ht.priv_ph");
    if (now.target) return t("ht.cmt_reply_ph", { name: now.target.name || t("ht.cmt_someone") });
    if ((I.channel(c.channel) || {}).kind === "account") {
      return t(c.bot_id ? "ib.cin_ph_as_ai" : "ib.cin_ph_as", { ten: I.accountName(c) || I.channelName(c.channel) });
    }
    return t(c.bot_id ? "ib.cin_ph_ai" : I.ports.enter.touch() ? "ib.cin_ph_touch" : "ht.gui_ph");
  };

  // ---- Files
  const isImage = (f) => /^image\//.test(f.type || "") || (!f.type && /\.(png|jpe?g|gif|webp|bmp|heic)$/i.test(f.name || ""));
  function free(x) { if (x.url) I.ports.blob.free(x.url); }
  async function takeFiles(list, copyNow) {
    const c = T.chat(), rule = R.fileRule(c, priv), key = R.boxKey(), id = T.current(), bad = [];
    const good = [...list].filter((f) => {
      if (rule === "image" && !isImage(f)) bad.push(t("ht.file_img_only", { ten: f.name }));
      else if (f.size > MAX_MB * 1024 * 1024) bad.push(t("ht.file_big", { ten: f.name, mb: MAX_MB }));
      else return true;
      return false;
    });
    // Phones let a pasted or dropped file be read only right now, so its bytes are copied at once.
    const own = !copyNow ? good : await Promise.all(good.map(async (f) => {
      try { return new root.File([await f.arrayBuffer()], f.name, { type: f.type }); } catch (_) { return f; }
    }));
    if (I.isGone(id)) return;
    for (const f of own) boxOf(key).files.push({ file: f, name: f.name, url: isImage(f) ? I.ports.blob.make(f) : "" });
    T.draw();
    if (bad.length) I.ports.tell(bad.join("\n"));
  }
  const dropFile = (key, x) => {
    const b = boxOf(key);
    b.files = b.files.filter((f) => f !== x);
    free(x);
  };

  // ---- Sending
  R.send = async () => {
    if (I.mic.finishThenSend()) return;
    const c = T.chat();
    if (!c || !R.canReply(c)) return;
    const key = R.boxKey(), id = T.current(), from = priv, about = target;
    const { text, files } = boxOf(key), waiting = from ? [] : [...files];
    if (sending.has(key) || (!text.trim() && !waiting.length)) return;
    const post = (tail, form) => I.convApi(id, tail, { form });
    sending.add(key);
    T.draw();
    let err = null, res = {};
    try {
      if (from) res = await post("/private-reply", { text, comment_id: from.ext });
      else if (!waiting.length) await post("/reply", { text, reply_to: about ? about.mid : null });
      for (const [i, x] of waiting.entries()) {
        await post("/send-file", { file: x.file, text: i ? "" : text });
        dropFile(key, x);
        if (!i) R.takeSent(key, text);          // the words went with the first file
      }
      if (!waiting.length) R.takeSent(key, text);
    } catch (e) { err = e; }
    sending.delete(key);
    if (I.isGone(id)) return;
    if (!err) {
      if (target === about) target = null;      // unless another comment was picked meanwhile
      R.note(id, "");
      if (from && priv === from) {
        priv = null;
        if (res.dm_conversation_id) T.open(res.dm_conversation_id);
      }
    }
    T.draw();
    const now = document.activeElement;
    if (shownArea(key) && (!now || now === document.body || now === area())) area().focus();
    I.page.acted(id);
    if (err) I.ports.tell(I.failure("ht.loi_gui", err));
  };

  // ---- Comments and the private first message
  const quoteOf = (m) => I.quote(root.NaotaHtMedia.phanTich(m, T.current()).chu);
  /* One question at a time; an answer for a chat already left is ignored. */
  async function withPrivate(ext, use, bad) {
    if (asking) return;
    const id = T.current();
    asking = true;
    let res = null, err = null;
    try { res = await I.convApi(id, "/private-chat?" + new URLSearchParams({ comment_id: ext })); } catch (e) { err = e; }
    asking = false;
    if (T.current() !== id || priv) return;
    if (err) I.toast(bad(err));
    else use(res);
  }
  const openPrivate = (m) => withPrivate(m.external_message_id, (res) => {
    if (res.dm_conversation_id) { T.open(res.dm_conversation_id); return; }
    if (!res.can_send) { I.toast(t("ht.cmt_priv_used")); return; }
    I.mic.cancel();
    I.pins.reset();
    I.mode.forgetSheet();
    priv = { ext: String(m.external_message_id), name: res.name || m.sender_name || t("ht.cmt_someone"), quote: quoteOf(m) };
    T.draw();
    R.focusEnd();
  }, (err) => I.failure("ht.loi_gui", err));
  const openOldPrivate = (ext) => withPrivate(ext, (res) => {
    if (res.dm_conversation_id) T.open(res.dm_conversation_id);
    else I.toast(t("ht.cmt_priv_gone"));
  }, (err) => err.message);
  R.closePriv = () => {
    I.mic.cancel();
    priv = null;
    T.draw();
  };

  const curly = (s) => s && h`<i>“${s}”</i>`;
  R.privHtml = (c, p) => {
    const ig = I.kind(c).id === "igc", acc = I.accountName(c), info = I.ports.info(t("ht.priv_how"));
    const dm = { id: c.id, title: p.name, channel: "messenger", external_chat_id: ig ? "ig:" : "" };
    return h`<div class="hthoai-dau hthoai-priv-dau"><button type="button" class="s-btn-ghost hthoai-lui"${tip(t("ht.priv_back"))}>${ic("arrow-left")}</button>${I.avatar(dm)}<div class="hthoai-dau-chu"><span class="hthu-hname"><strong>${p.name}</strong></span><small>${T.kindHtml(dm)}${acc && " · " + acc}</small></div>${I.raw(info.button)}${I.raw(info.block)}</div><div class="hthoai-cactin ht-priv-msgs"><div class="hthoai-priv-tu">${I.kindLogo(c, 16)}<span>${t("ht.priv_from", { name: p.name })}</span>${curly(p.quote)}</div><div class="hthoai-trong hthoai-priv-trong">${I.kindLogo(dm, 30)}<b>${t("ht.priv_none", { name: p.name })}</b><span>${t("ht.priv_none_d")}</span></div></div>${R.html(c)}`;
  };

  // ---- Drawing
  function stripHtml() {
    if (!target || priv) return "";
    const MARK = "\u0001";       // finds the name inside the sentence whatever the word order
    const [before, after = ""] = t("ht.cmt_reply_to", { name: MARK }).split(MARK);
    return h`<div class="hthoai-binhluan-target">${ic("reply")}<span class="hthoai-binhluan-tt">${before}<b>${target.name || t("ht.cmt_someone")}</b>${after} ${curly(target.quote)}</span><button type="button" class="s-btn-ghost hthoai-binhluan-x"${tip(t("common.close"))}>${ic("x")}</button></div>`;
  }

  R.html = (c) => {
    if (!R.canReply(c)) return h`<div class="hthoai-chan">${t("ht.kenh_khong_gui", { kenh: I.kindName(c) })}</div>`;
    const key = R.boxKey(), b = boxOf(key), rule = R.fileRule(c, priv), busy = sending.has(key), job = I.ai.job();
    const note = notes.get(String(c.id)), draft = I.ai.boxHtml(c, key), mine = job && job.key === key;
    return h`<div class="hthoai-compose${draft && " has-draft"}${over && " is-drop"}"${at("data-localdrop", rule !== "none")}>${
      note && h`<div class="hthu-ghi${note.bad && " err"}" role="status">${ic(note.bad ? "triangle-alert" : "info")}<span>${note.words}</span></div>`}${stripHtml()}<div class="hthu-cbox">${draft}${
      b.files.length > 0 && h`<div class="ib-files">${b.files.map((x, i) => h`<span class="hthu-tep" title="${x.name}">${x.url ? h`<img src="${x.url}" alt="">` : h`<span class="ib-file-ico">${ic("paperclip")}</span><span class="ib-file-n">${x.name}</span>`}<button type="button" class="ib-file-x" data-i="${i}"${at("disabled", busy)} aria-label="${t("ht.file_remove")}">${ic("x")}</button></span>`)}</div>`}<div class="hthu-cin"><textarea rows="1" aria-label="${t("ib.cin_aria")}" placeholder="${R.hint(c)}"${at("disabled", busy)}${at("readonly", I.mic.busy(key))}></textarea>${I.mic.buttonHtml(key, busy)}${
      rule !== "none" && h`<button type="button" class="s-btn-ghost hthu-cong2"${at("disabled", busy)}${tip(t(rule === "image" ? "ht.file_add_img" : "ht.file_add"))}>${ic("plus")}</button><input class="ib-plus-in" type="file" multiple hidden${at("accept", rule === "image" && "image/*")}>`}${
      !!c.bot_id && h`<button type="button" class="s-btn-ghost hthu-hoi hthu-hinh-nut"${at("disabled", !!job || busy)} aria-label="${t(job ? "ib.ai_busy" : "ib.ai_reply")}" title="${t("ib.ai_reply")}: ${t(priv ? "ht.priv_ai_t" : "ib.ai_reply_t")}">${mine ? I.spin() : ic("sparkles")}</button>`}<button type="button" class="s-btn hthoai-gui hthu-hinh-nut"${at("disabled", busy)}${tip(t("ht.gui"))}>${ic("send")}</button></div></div></div>`;
  };

  /* Puts the kept words into boxes that were just built; boxes already there are left alone. */
  R.fillBoxes = (col) => {
    const ta = area(), c = T.chat();
    if (ta && !ta.__ready) {
      ta.__ready = true;
      ta.value = R.text();
      I.ports.enter.watch(ta);
      R.grow(ta);
    }
    if (c) I.ai.fillBoxes(col, c);
  };

  // ---- Page parts
  R.endDrop = () => {
    if (!over) return;
    over = false;
    T.draw();
  };
  R.mount = (col) => {
    const inBox = (e) => e.target.closest && e.target.closest(".hthoai-compose");
    const takesFiles = () => R.fileRule(T.chat(), priv) !== "none";
    // Capturing also hears "input" sent by other parts without bubbling.
    col.addEventListener("input", (e) => {
      const ta = e.target;
      if (ta.classList.contains("hthu-nhap-chu")) I.ai.onInput(e);
      else if (ta === area() && !I.mic.busy(R.boxKey())) {
        boxOf(R.boxKey()).text = ta.value;
        R.grow(ta);
      }
    }, true);
    I.on(col, "change", (e) => {
      if (e.target.classList.contains("ib-dr-learn-c")) I.ai.onInput(e);
      if (!e.target.classList.contains("ib-plus-in")) return;
      const files = [...e.target.files];
      e.target.value = "";                       // so the same file can be picked again
      takeFiles(files);
    });
    I.on(col, "keydown", (e) => {
      if (e.target !== area() || !I.ports.enter.sends(e)) return;
      e.preventDefault();
      R.send();
    });
    I.on(col, "click", (e) => {
      const hit = (cls) => e.target.closest(cls);
      let b;
      if ((b = hit("[data-cmt-reply]"))) {
        const m = T.message(b.dataset.cmtReply);
        target = { mid: String(m.id), name: m.sender_name, quote: quoteOf(m) };
        T.draw();
        if (area()) area().focus();
      } else if ((b = hit("[data-cmt-priv]"))) openPrivate(T.message(b.dataset.cmtPriv));
      else if ((b = hit("[data-cmt-open]"))) openOldPrivate(b.dataset.cmtOpen);
      else if (hit(".hthoai-binhluan-x")) { target = null; T.draw(); area().focus(); }
      else if (hit(".hthoai-gui")) R.send();
      else if (hit(".hthu-mic")) I.mic.toggle();
      else if (hit(".hthu-cong2")) col.querySelector(".ib-plus-in").click();
      else if ((b = hit(".ib-file-x"))) {
        dropFile(R.boxKey(), boxOf(R.boxKey()).files[Number(b.dataset.i)]);
        T.draw();
        area().focus();
      } else I.ai.onClick(e);
    });
    I.on(col, "paste", (e) => {
      const data = e.clipboardData, files = data ? [...data.files] : [];
      // Office copies carry a picture beside the words: words win.
      if (!files.length || !inBox(e) || data.getData("text/plain") || !takesFiles()) return;
      e.preventDefault();
      takeFiles(files, true);
    });
    const carries = (e) => inBox(e) && e.dataTransfer && [...e.dataTransfer.types].includes("Files") && takesFiles();
    I.on(col, "dragover", (e) => {
      if (!carries(e)) return;
      e.preventDefault();
      if (!over) { over = true; T.draw(); }
    });
    I.on(col, "dragleave", (e) => {
      const box = inBox(e);
      if (box && !(e.relatedTarget && box.contains(e.relatedTarget))) R.endDrop();
    });
    I.on(col, "drop", (e) => {
      if (!carries(e)) return;
      e.preventDefault();
      takeFiles([...e.dataTransfer.files], true);
      R.endDrop();
    });
  };
})(typeof window === "undefined" ? globalThis : window);
