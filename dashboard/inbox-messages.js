/* How one message, a post card, and the "why the A.I. is silent" line look. Drawing only. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t, tip } = I;
  const X = I.msg = {};

  const SIDES = { customer: "khach", ai: "bot", human: "nguoi" };
  const VAGUE = ["", "bot", "bạn", "you"];
  const ZALO_WHY = ["superseded", "silent", "image_unconfirmed", "bot_stopped", "interrupted", "stale"];
  const KIND_ICON = { image: "image", audio: "mic", file: "paperclip" };
  const KIND_WORD = { image: "ht.anh", audio: "ib.kind_audio", file: "ib.kind_file" };
  const REACT_QUOTE = 80;
  const broken = new Set();       // pictures that failed once, so a redraw does not flash them again

  const side = X.side = (m) => SIDES[m.sender_type] || "hethong";
  const failLine = (words) => h`<div class="ht-msg-loi">${ic("triangle-alert")}${words}</div>`;
  const because = (why) => (why ? " · " + why : "");
  const curly = (s) => (s ? `“${s}”` : "");

  X.markBroken = (src) => broken.add(src);

  /* Who said it, for people. Vague stored names give way to the bot's name or "you". */
  X.speaker = (m, c) => {
    const name = String(m.sender_name || "").trim(), vague = VAGUE.includes(name.toLowerCase());
    if (m.sender_type === "ai") return vague ? c.bot_name || t("ht.bot") : name;
    if (m.sender_type === "human") return vague ? t("ht.ban") : name;
    return name || (c.chat_type === "group" ? "" : I.chatName(c));
  };

  // A robot picture would tell the owner nothing; any unknown or robot name falls to the spark.
  const botIcon = (m, c) => [I.meta(m).bot_icon, c.bot_icon].find((n) => n && !/(^|-)(ro)?bot(-|$)/.test(n) && I.ports.hasIcon(n)) || "sparkles";

  function whoHtml(m, c) {
    const name = X.speaker(m, c);
    if (m.sender_type === "ai") return h`<span class="hthoai-ai ai" title="${t("ht.who_ai_tip")}">${ic(botIcon(m, c))}<b>${name}</b><span class="hthoai-ai-nhan">${t("ht.who_ai")}</span></span>`;
    if (m.sender_type === "human") return h`<span class="hthoai-ai human" title="${t("ht.who_human_tip")}">${ic("user-round")}<b>${name}</b></span>`;
    if (m.sender_type === "customer" && (c.chat_type === "group" || I.kind(c).comment)) return name;
    return "";
  }

  function mediaHtml(got) {
    const caption = got.chu && h`<div class="hthoai-chu2-thich">${got.chu}</div>`;
    if (got.anh) {
      return h`<a class="hthoai-anh${broken.has(got.anh) && " hong"}" href="${got.anh}" target="_blank" rel="noopener noreferrer" aria-label="${t("ht.anh")}"><img src="${got.anh}" loading="lazy" referrerpolicy="no-referrer" alt=""><span class="hthoai-anh-hong">${ic("image")}${t("ht.anh_hong")}</span></a>${caption}`;
    }
    const f = got.file;
    return h`<a class="hthoai-tep" href="${f.href}" download="${f.ten}" target="_blank" rel="noopener noreferrer"><span class="hthoai-tep-hinh">${ic("paperclip")}</span><span class="hthoai-tep-tin2"><span class="hthoai-tep-ten2">${f.ten}</span><span class="hthoai-tep-phu">${f.coDung && f.coDung + " · "}${t("ht.tai_ve")}</span></span><span class="hthoai-tep-tai">${ic("download")}</span></a>${caption}`;
  }

  function rich(text) {
    try { if (I.ports.markdown) return I.raw(I.ports.markdown(text)); } catch (_) { /* plain words below */ }
    return text;
  }

  function bodyHtml(m, c) {
    const type = m.message_type || "text", meta = I.meta(m);
    const label = !!meta.reply_to_comment && h`<span class="hthoai-loai hthoai-dap-nhan">${ic("reply")}${t("ht.cmt_replied_to", { name: meta.reply_to_name || t("ht.cmt_someone") })}</span>`;
    if (m.sender_type !== "customer" && type === "text" && !meta.sent_file) {
      return [label, m.sender_type === "ai" ? rich(m.text || "") : m.text];
    }
    const got = root.NaotaHtMedia.phanTich(m, c.id);
    if (got.anh || got.file) return [label, mediaHtml(got)];
    const kind = type !== "text" && h`<span class="hthoai-loai">${ic(KIND_ICON[type] || "paperclip")}${t(KIND_WORD[type] || KIND_WORD.file)}</span>`;
    return [label, kind, got.chu];
  }

  function deliveryHtml(m) {
    const d = m.sender_type === "ai" && I.meta(m).zalo_delivery;
    if (!d) return "";
    const why = because(ZALO_WHY.includes(d.reason) ? t("ht.zalo_why." + d.reason) : d.error);
    if (d.state === "sending" || d.state === "cancelled") return h`<div class="ht-msg-h">${t("ht.zalo_" + d.state)}${why}</div>`;
    if (d.state === "failed" || d.state === "unknown") return failLine(t("ht.zalo_" + d.state) + why);
    return "";
  }

  const sendsHtml = (m) => (Array.isArray(I.meta(m).sends) ? I.meta(m).sends : []).map((s) => {
    const to = s.to || s.tool || "?";
    if (s.status === "sent") return h`<div class="ht-msg-h">${ic("send")}${t("ht.send_sent", { to })}${because(s.message_id || s.reason)}</div>`;
    if (s.status === "failed" || s.status === "unknown") return failLine(t("ht.send_" + s.status, { to }) + because(s.reason || s.message_id));
    return "";
  });

  function reactionHtml(m, c) {
    const r = I.meta(m).reaction || {};
    const who = m.sender_type !== "customer" ? X.speaker(m, c)
      : String(m.sender_name || "").trim() || (c.chat_type === "group" ? t("ht.react_cust") : I.chatName(c));
    const quote = I.quote(r.target_text, REACT_QUOTE);
    const words = r.removed ? t("ht.react_off", { who }) : quote ? t("ht.react_on", { who, quote: curly(quote) }) : t("ht.react_any", { who });
    return h`<div class="hthoai-tin hthoai-camxuc ${side(m)}${!!r.removed && " off"}" data-mid="${m.id}"><div class="ht-react-row"><span class="ht-react-emoji">${r.emoji || r.code}</span><span class="ht-react-txt">${words}${because(I.time(m.created_at))}</span></div></div>`;
  }

  const oldPrivateHtml = (m, c) => {
    const ig = I.kind(c).id === "igc", quote = I.quote(m.text);
    return h`<div class="hthoai-tin hethong hthoai-priv-old"><button type="button" class="hthoai-priv-mo" data-cmt-open="${I.meta(m).private_reply_to}">${I.logo(ig ? "instagram" : "messenger", 14)}<span>${t(ig ? "ht.priv_sent_ig" : "ht.priv_sent")}${quote && ": " + curly(quote)}</span><b>${t("ht.cmt_priv_open")}</b></button></div>`;
  };

  function commentHtml(m, c) {
    const k = I.kind(c), meta = I.meta(m);
    if (!k.comment || m.sender_type !== "customer" || !m.external_message_id) return "";
    return h`<div class="hthoai-binhluan-lam"><button type="button" class="hthoai-binhluan-lam1" data-cmt-reply="${m.id}">${ic("reply")}<span>${t("ht.cmt_reply")}</span></button>${
      k.dm && h`<button type="button" class="hthoai-binhluan-lam1" data-cmt-priv="${m.id}">${I.logo(k.dm, 15)}<span>${t(meta.private_dm || meta.private_sent ? "ht.cmt_priv_open" : "ht.priv_private")}</span></button>`}</div>`;
  }

  X.canPin = (m) => side(m) !== "hethong" && m.message_type !== "reaction" && !I.meta(m).private_reply_to;

  function build(m, c, pinned) {
    if (I.meta(m).private_reply_to) return oldPrivateHtml(m, c);
    if (m.message_type === "reaction") return reactionHtml(m, c);
    const s = side(m), who = whoHtml(m, c), when = I.time(m.created_at), pinTip = t(pinned ? "pin.unpin" : "pin.pin");
    return h`<div class="hthoai-tin ${s}${pinned && " pinned"}"${s !== "hethong" && at("data-mid", m.id)}><div class="hthoai-bubble">${bodyHtml(m, c)}</div>${
      I.meta(m).loi && failLine(I.meta(m).loi)}${deliveryHtml(m)}${sendsHtml(m)}<div class="ht-msg-h">${who}${who && when && " · "}${when}${
      X.canPin(m) && h`<button type="button" class="hthoai-mpin" data-mpin="${m.id}" aria-pressed="${pinned ? "true" : "false"}"${tip(pinTip)}>${ic("pin")}</button>`}</div>${commentHtml(m, c)}</div>`;
  }

  /* Everything outside the message that its drawing depends on. */
  X.context = (c) => [I.ports.lang(), c.id, c.channel, c.chat_type, I.chatName(c), c.bot_name, c.bot_icon, new Date(Date.now()).toDateString()].join("|");
  const drawn = new WeakMap();
  X.html = (m, c, pinned, context) => {
    const key = context + (pinned ? "|p" : ""), had = drawn.get(m);
    if (had && had.key === key) return had.html;
    const html = String(build(m, c, pinned));
    drawn.set(m, { key, html });
    return html;
  };

  // ---- Post and advert cards above the messages
  const picture = (link) => { const src = I.linkTo(link); return src && !broken.has(src) && h`<img src="${src}" loading="lazy" referrerpolicy="no-referrer" alt="">`; };
  const NEW_TAB = I.raw(' target="_blank" rel="noopener noreferrer"');
  X.cardHtml = (c) => {
    const comment = I.kind(c).comment, post = comment && I.meta(c).post, ad = !comment && I.meta(c).ad;
    if (post && (post.url || post.text || post.image)) {
      const url = I.linkTo(post.url);
      const inside = h`<span class="hthu-bai-anh">${ic("file-text")}${picture(post.image)}</span><span class="hthu-bai-chu"><small>${t("ht.post_under")}</small><span class="hthu-bai-x">${post.text || t("ht.post_open")}</span></span>`;
      return url ? h`<a class="hthu-bai" href="${url}"${NEW_TAB} title="${t("ht.post_open")}">${inside}<span class="hthu-bai-di">${ic("external-link")}</span></a>`
        : h`<div class="hthu-bai">${inside}</div>`;
    }
    if (!ad) return "";
    const url = I.linkTo(ad.url), id = String(ad.id || "");
    const inside = h`<span class="hthu-bai-anh">${ic("image")}${picture(ad.image)}</span><span class="hthu-bai-chu"><small>${t("ht.ad_from")}${because(ad.title)}</small><span class="hthu-bai-x">${ad.text || ad.title || t("ht.ad_open")}</span></span>`;
    return h`<div class="hthu-bai hthu-ad">${url ? h`<a class="hthu-bai-a" href="${url}"${NEW_TAB} title="${t("ht.ad_open")}">${inside}</a>` : h`<span class="hthu-bai-a">${inside}</span>`}${
      /^\d+_\d+$/.test(id) && h`<button type="button" class="hthu-bai-di ib-ad-cmt" data-post="${id}"${tip(t("ht.ad_comments"))}>${ic("message-circle")}</button>`}${
      url && h`<a class="hthu-bai-di" href="${url}"${NEW_TAB}${tip(t("ht.ad_open"))}>${ic("external-link")}</a>`}</div>`;
  };

  /* `job`: the A.I. job running anywhere on the page, or null. */
  X.silenceHtml = (c, rec, job) => {
    const s = rec.silence;
    if (!c.bot_id || !s || !(s.code || s.reason)) return "";
    let why = s.code ? I.ports.silence.label(s.code) || s.code : s.reason;
    if (typeof s.score === "number" && typeof s.threshold === "number") why += ` (${s.score.toFixed(2)} / ${s.threshold.toFixed(2)})`;
    const last = rec.msgs[rec.msgs.length - 1];
    const mayAsk = c.ai_allowed && I.act.mode(c) === "ai" && rec.running && last && last.sender_type === "customer";
    const mine = job && job.mode === "send" && job.id === String(c.id);
    return h`<div class="hthoai-silent">${ic("info")}<span>${t("ht.silent", { why })}</span><button type="button" class="hthoai-silent-lydo">${t("ht.silent_why")}</button>${
      mayAsk && h`<button type="button" class="hthu-silent-hoi"${at("disabled", !!job)}>${mine ? h`${I.spin()}${t("ib.ai_busy")}` : t("ib.ask_ai_now")}</button>`}</div>`;
  };
})(typeof window === "undefined" ? globalThis : window);
