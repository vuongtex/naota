/* Spec 2 (hop-thu-doc-tin): opening a chat, messages, pictures, pins, frame of the side panel. */
"use strict";
const assert = require("assert");
const { open, shop, run, settle, chat, msg, TAGS, seeAll, gate, range, refuse, row, live } = require("./fake_inbox_page.js");
const { deepStrictEqual: eq, ok } = assert;
const same = (a, b) => eq(JSON.parse(JSON.stringify(a)), JSON.parse(JSON.stringify(b)));
const mids = (p) => p.$$(".hthoai-cactin [data-mid]").map((x) => Number(x.dataset.mid));
const el = (p, id) => p.$(`.hthoai-cactin [data-mid="${id}"]`);
const news = async (p, ms = 1500) => { live(p, { all: true }); await p.clock.pass(ms); };
/* Opens chat 1 holding these messages. `o.c` changes the chat itself. */
const start = async (list = range(1, 5).map((i) => msg(i)), o = {}) => {
  const p = shop({ saved: seeAll, chats: [chat(1, o.c), chat(2)], msgs: { 1: list, 2: [msg(900)] }, ...o });
  await p.render();
  await p.click(row(p, 1));
  return p;
};
const say = (text, more) => msg(1, { text, ...more });
const FB = { channel: "messenger", external_chat_id: "cmt:1", channel_account_id: 3 };
const sideOf = (log) => ({ renderInfo: (h, c) => log.push("info" + c.id), renderAgent: (h, c, o) => log.push("agent" + c.id + (o.focus ? "!" : "")), update: (c) => log.push("up" + c.title), release: () => log.push("bye"), openTags: () => log.push("tags") });

run({
  // ---- §5 media, alone
  async "§5 the four media doors work with only their own file loaded; §14.1"() {
    const M = open({ files: ["media"] }).win.NaotaHtMedia, t = (k) => (k === "ht.anh" ? "Ảnh" : k);
    eq(M.tomTat("[Ảnh đã tải về: /data/inbox/a1.jpg] còn màu này không", t), "Ảnh: còn màu này không");
    eq([M.tomTat("[File DOWNLOADED TO: C:\\in\\báo giá.pdf]", t), M.tomTat("https://a.vn/x.png?z=1", t), M.tomTat("https://f1.zdn.vn/abc", t), M.tomTat("[Hình ảnh]", t), M.tomTat("[ok] nhé", t), M.tomTat("xem https://a.vn/x.png", t)], ["báo giá.pdf", "Ảnh", "Ảnh", "Ảnh", "[ok] nhé", "xem https://a.vn/x.png"]);
    eq([M.tenAnh("/conversations/1/media?p=%2Fdata%2Finbox%2Fa%201.jpg&dl=1"), M.tenAnh("https://a.vn/b/c%20d.png?x=1")], ["a 1.jpg", "c d.png"]);
    eq([M.chuThich("[Ảnh đã tải về: /x/a.jpg] đẹp"), M.chuThich("[Ảnh]"), M.chuThich("https://a.vn/a.gif"), M.chuThich("chào")], ["đẹp", "", "", "chào"]);
    same(M.phanTich({ text: "[Ảnh đã tải về: /data/inbox/a1.jpg] còn không", message_type: "text" }, 5), { anh: "/conversations/5/media?p=%2Fdata%2Finbox%2Fa1.jpg", file: null, chu: "còn không" });
  },
  async "§5 every source of a picture or file, sizes, captions, no server path in words"() {
    const M = open({ files: ["media"] }).win.NaotaHtMedia, of = (text, message_type, metadata) => M.phanTich({ text, message_type, metadata, conversation_id: 5 });
    same(of("x.pdf", "file", { sent_file: { p: "/s/x.pdf", name: "x.pdf", size: 2048 } }), { anh: "", file: { href: "/conversations/5/media?p=%2Fs%2Fx.pdf&dl=1", ten: "x.pdf", coDung: "2 KB" }, chu: "" });
    eq([of("", "file", { sent_file: { p: "/s/a.HEIC", name: "a.HEIC" } }).anh !== "", of("nè", "image", { image_url: "https://a/b" }).anh, of("https://a/b", "image").anh, of("", "image", { image_url: "http://a/b" }).anh], [true, "https://a/b", "https://a/b", ""]);
    const size = (n) => of("", "file", { attachment: { url: "https://a/f.zip", name: "f.zip", size: n } }).file.coDung;
    eq([size(1023), size(1024), size(1572864), size(undefined), size("x")], ["1023 B", "1 KB", "1.5 MB", "", ""]);
    eq(of("", "file", { attachment: { url: "javascript:1", name: "f" } }).file, null);
    eq(of("[File đã tải về: http://x/y.pdf]", "file").file, null);
    const odd = of("[File đã tải về: /data/in/a [1] b.pdf] gửi em", "file");
    eq([odd.file.ten, odd.chu], ["a [1] b.pdf", "gửi em"]);
    for (const s of ["[File đã tải về: /data/in/a.pdf", "xem [File đã tải về: /data/in/a.pdf] nhé [Ảnh đã tải về: /data/in/b.png]"]) ok(!(M.tomTat(s, (k) => k) + M.chuThich(s)).includes("/data"));
    eq(of("[ok]", "text").chu, "[ok]");
  },
  // ---- §2 opening
  async "§2 nothing chosen, loading, newest at the bottom, read in the same question, frame of the column"() {
    const p = shop({ saved: seeAll, chats: [chat(1, { unread_count: 3 })], msgs: { 1: range(1, 200).map((i) => msg(i)) } }), slow = gate(), was = p.answers["GET /messages"];
    await p.render();
    eq(p.$(".hthoai-luong .hthoai-luong-trong div").textContent, "ht.chon_mot");
    p.answers["GET /messages"] = async (...a) => { await slow.wait; return was(...a); };
    await p.click(row(p, 1));
    eq([p.$(".hthoai-luong .pg-loading").textContent, row(p, 1).classList.contains("unread")], ["common.loading", false]);
    slow.go(); await settle();
    const q = p.sent("GET", "/messages")[0].query, box = p.$(".hthoai-cactin");
    ok(q.read === "1" && Number(q.limit) >= 40 && p.sent("POST", "/read").length === 0);
    eq([mids(p).pop(), box.scrollTop], [200, box.scrollHeight - box.clientHeight]);
    eq(p.$(".hthoai-luong").children.map((x) => x.className.split(" ")[0]), ["hthoai-dau", "hthu-aibar", "hthoai-pinbar", "hthoai-cactin", "hthoai-compose", "hthu-msheet"]);
    p.S.msgs[1].push(msg(201)); await news(p);
    eq([p.sent("GET", "/messages").pop().query.read, mids(p).pop()], [undefined, 201]);
  },
  async "§2 L3-1 only the last click shows; a remembered chat shows at once; errors of others stay away"() {
    const p = await start(), slow = gate(), was = p.answers["GET /messages"];
    p.answers["GET /messages"] = async (q, c) => { if (c.path.includes("/1/")) { await slow.wait; return refuse("lỗi A"); } return was(q, c); };
    p.click(row(p, 2)); p.click(row(p, 1));
    eq(mids(p), [1, 2, 3, 4, 5]);
    await p.click(row(p, 2));
    slow.go(); await settle();
    eq([mids(p), p.$(".hthoai-dau strong").textContent, p.$(".hthoai-luong").textContent.includes("lỗi A")], [[900], "Khách 2", false]);
  },
  async "§2 L3-7 failure to load says why and heals; a chat gone at the server is forgotten"() {
    const p = shop({ saved: seeAll }), was = p.answers["GET /messages"];
    await p.render();
    p.win.NaotaConversations.mo({ conv: 77 }); await settle();
    eq(p.$(".hthoai-luong").textContent, "ht.loi_taimất rồi");
    p.answers["GET /messages"] = () => refuse("bận");
    await p.click(row(p, 1));
    eq(p.$(".hthoai-luong").textContent, "ht.loi_taibận");
    p.answers["GET /messages"] = was; p.S.msgs[1] = [msg(1)];
    await news(p);
    eq(mids(p), [1]);
    p.S.chats = [chat(2)]; await news(p);
    eq(p.$(".hthoai-luong").textContent, "ht.loi_taimất rồi");
  },
  async "§2 back closes the chat and the panel"() {
    const log = [], p = await start(undefined, { width: 800 });
    p.side = sideOf(log);
    await p.click(".hthu-tin2-nut");
    await p.click(".hthoai-luong .hthoai-lui");
    eq([p.$(".hthoai-tin2").hidden, p.$(".hthoai-bao.thread-on"), log, p.doc.activeElement === row(p, 1)], [true, null, ["info1", "bye"], true]);
  },
  // ---- §3 head and cards
  async "§3 head: tags, kind line, buttons, follows changes without redrawing messages"() {
    const p = await start(undefined, { c: { tags: [...TAGS, { id: 4, name: "D" }], chat_type: "group" } });
    eq([p.$(".hthoai-dau small").textContent, p.$(".hthu-htags .hthoai-nhan-them").textContent, p.$$(".hthu-htags .hthoai-nhan").length], ["Zalo · Nick A · ht.nhom · sess.msgs(3)", "+1", 3]);
    eq(p.$(".hthoai-the u").dataset.size, "13");
    const first = el(p, 1), html = first.innerHTML;
    p.I.panel.tagsOfChatChanged(1, [TAGS[1]]);
    eq([p.$$(".hthu-htags .hthoai-nhan").length, el(p, 1) === first, first.innerHTML === html], [1, true, true]);
    p.S.chats[0].title = "Tên mới"; await news(p);
    eq(p.$(".hthoai-dau strong").textContent, "Tên mới");
    const q = await start(undefined, { c: { channel: "threads" } });
    eq(q.$(".hthoai-the").textContent, "ht.th_comment");
  },
  async "§3 post card and advert card: https only, broken picture, comments of the post"() {
    const post = { url: "https://fb.com/1", text: "Bài <b>", image: "https://i/1.jpg" };
    let p = await start(undefined, { c: { ...FB, metadata: { post } } });
    eq([p.$("a.hthu-bai").href, p.$(".hthu-bai-x").textContent, p.$(".hthu-bai small").textContent], ["https://fb.com/1", "Bài <b>", "ht.post_under"]);
    p.S.conv = { metadata: { post } }; p.S.chats[0].metadata = { blocked: true }; await news(p);     // list rows carry less
    ok(p.$("a.hthu-bai") && p.I.chat(1).metadata.post);
    p.$(".hthu-bai img").fire("error", { bubbles: false });
    ok(!p.$(".hthu-bai img") && p.$('.hthu-bai-anh [data-ic="file-text"]'));
    p = await start(undefined, { c: { ...FB, metadata: { post: { url: "javascript:1", text: "" , image: "http://x" } } } });
    ok(p.$("div.hthu-bai") && !p.$("a.hthu-bai") && !p.$(".hthu-bai img") && p.$(".hthu-bai-x").textContent === "ht.post_open");
    const ad = { id: "12_34", url: "https://fb.com/ad", text: "", title: "Sale" };
    p = await start(undefined, { width: 800, c: { channel: "messenger", metadata: { ad, post } } });
    eq([p.$(".hthu-ad small").textContent, p.$(".hthu-ad .hthu-bai-x").textContent, p.$$(".hthu-ad a").length], ["ht.ad_from · Sale", "Sale", 2]);
    await p.click(".ib-ad-cmt");
    eq([p.$(".hthoai-tim").value, p.$(".hthoai-bao.thread-on")], ["12_34", null]);
    p = await start(undefined, { c: { channel: "messenger", metadata: { ad: { id: "12" } } } });
    ok(!p.$(".ib-ad-cmt") && p.$("span.hthu-bai-a"));
  },
  // ---- §4 one message
  async "§4 who speaks: icons, vague names, customer name only where it helps"() {
    const list = [say("a", { sender_name: "Bà Tư" }), msg(2, { sender_type: "ai", sender_name: "BOT", metadata: { bot_icon: "bot" } }), msg(3, { sender_type: "ai", sender_name: "Mai", metadata: { bot_icon: "heart" } }), msg(4, { sender_type: "human", sender_name: "You" }), msg(5, { sender_type: "system" })];
    const p = await start(list, { c: { bot_icon: "leaf" } }), who = (i) => (el(p, i).querySelector(".hthoai-ai b") || {}).textContent, icon = (i) => el(p, i).querySelector(".hthoai-ai i").dataset.ic;
    eq([who(1), who(2), who(3), who(4)], [undefined, "Lan", "Mai", "ht.ban"]);
    eq([icon(2), icon(3), icon(4)], ["leaf", "heart", "user-round"]);
    eq([el(p, 5), p.$$(".hthoai-tin.hethong .hthoai-mpin").length, p.$$(".hthoai-tin").map((x) => x.classList.list()[1])], [null, 0, ["khach", "bot", "bot", "nguoi", "hethong"]]);
    const g = await start(list, { c: { chat_type: "group" } });
    ok(el(g, 1).querySelector(".ht-msg-h").textContent.startsWith("Bà Tư · "));
    const s = await start([msg(1, { sender_type: "ai", metadata: { bot_icon: "robot" } })], { c: { bot_name: "" } });
    eq([s.$(".hthoai-ai i").dataset.ic, s.$(".hthoai-ai b").textContent], ["sparkles", "ht.bot"]);
  },
  async "§4 L3-2 markup in words, names, files, links and reasons stays words"() {
    const bad = '<img src=x onerror="a">\'"', p = await start([say(bad), msg(2, { message_type: "file", text: "", metadata: { attachment: { url: 'https://a/"onx=1', name: bad }, loi: bad } }), msg(3, { message_type: "image", metadata: { image_url: 'https://a/"><b>.png' } }), msg(4, { sender_type: "ai", text: bad })], { c: { title: bad, metadata: {} } });
    p.S.silence = { reason: bad }; await news(p);
    eq([el(p, 1).querySelector(".hthoai-bubble").textContent, el(p, 2).querySelector(".hthoai-tep-ten2").textContent, el(p, 2).querySelector(".ht-msg-loi").textContent, el(p, 3).querySelector("a").href, el(p, 4).querySelector("p").textContent, p.$(".hthoai-silent span").textContent], [bad, bad, bad, 'https://a/"><b>.png', bad, `ht.silent(${bad})`]);
    p.I.use({ markdown() { throw new Error("x"); } });
    p.S.msgs[1].push(msg(5, { sender_type: "ai", text: "*a*" })); await news(p);
    eq(el(p, 5).querySelector(".hthoai-bubble").textContent, "*a*");
  },
  async "§4 delivery states and reasons, sends to other chats, labels without content"() {
    const z = (id, state, reason, error) => msg(id, { sender_type: "ai", metadata: { zalo_delivery: { state, reason, error } } });
    const p = await start([z(1, "sending"), z(2, "cancelled", "superseded"), z(3, "failed", "lạ", "đứt <b>"), z(4, "unknown", "stale"), z(5, "accepted"), z(6, "mới"),
      msg(7, { metadata: { sends: [{ status: "sent", to: "Kho", message_id: "m1" }, { status: "failed", tool: "zalo_send", reason: "hết hạn" }, { status: "unknown" }, { status: "x" }] } }), msg(8, { message_type: "audio", text: "[Tin thoại]" }), msg(9, { message_type: "image", text: "" })]);
    const lines = (i) => el(p, i).children.slice(1).map((x) => [x.className, x.textContent]).filter((x) => !/^\d/.test(x[1]) && !x[1].startsWith("Lan") && !x[1].startsWith("ht.who") && !x[1].includes("ht.who_ai"));
    eq(range(1, 6).map((i) => lines(i)), [[["ht-msg-h", "ht.zalo_sending"]], [["ht-msg-h", "ht.zalo_cancelled · ht.zalo_why.superseded"]], [["ht-msg-loi", "ht.zalo_failed · đứt <b>"]], [["ht-msg-loi", "ht.zalo_unknown · ht.zalo_why.stale"]], [], []]);
    eq(lines(7).map((x) => x[1]), ["ht.send_sent(Kho) · m1", "ht.send_failed(zalo_send) · hết hạn", "ht.send_unknown(?)"]);
    eq([el(p, 8).querySelector(".hthoai-bubble").textContent, el(p, 8).querySelector(".hthoai-loai i").dataset.ic, el(p, 9).querySelector(".hthoai-loai").textContent], ["ib.kind_audio", "mic", "ht.anh"]);
  },
  async "§4 §14.6 reactions: small line, who, quote cut near 80, taken back, no pin"() {
    const r = (id, reaction, more) => msg(id, { message_type: "reaction", text: "", metadata: { reaction }, ...more });
    const p = await start([r(1, { emoji: "❤", target_text: "giá\n" + "x".repeat(100) }), r(2, { code: "/-heart" }, { sender_name: "Ba" }), r(3, { emoji: "❤", removed: true }, { sender_type: "ai" })], { c: { chat_type: "group" } });
    const words = (i) => el(p, i).querySelector(".ht-react-txt").textContent.replace(/ · [^·]*$/, "");
    ok(words(1).startsWith("ht.react_on(ht.react_cust,“giá xxx") && words(1).endsWith("x…”)") && Array.from(words(1).split("“")[1].split("”")[0]).length === 80);
    eq([words(2), el(p, 2).querySelector(".ht-react-emoji").textContent, words(3), el(p, 3).className, p.$$(".hthoai-mpin").length], ["ht.react_any(Ba)", "/-heart", "ht.react_off(Lan)", "hthoai-tin hthoai-camxuc bot off", 0]);
    const q = await start([r(1, { emoji: "❤" })]);
    ok(q.$(".ht-react-txt").textContent.startsWith("ht.react_any(Khách 1)"));
  },
  async "§4 a private message kept in a comment thread opens the private chat, or says it is gone"() {
    const p = await start([msg(1, { sender_type: "human", text: "giá đây", metadata: { private_reply_to: "c9" } })], { c: FB });
    eq([p.$(".hthoai-priv-mo").textContent, p.$(".hthoai-priv-mo u").dataset.size], ["ht.priv_sent: “giá đây”ht.cmt_priv_open", "14"]);
    p.answers["GET /private-chat"] = {};
    await p.click(".hthoai-priv-mo");
    eq([p.toast(), p.sent("GET", "/private-chat")[0].query.comment_id], ["ht.cmt_priv_gone", "c9"]);
    p.answers["GET /private-chat"] = () => refuse("hỏng");
    await p.click(".hthoai-priv-mo");
    eq(p.toast(), "hỏng");
    p.answers["GET /private-chat"] = { dm_conversation_id: 2 };
    await p.click(".hthoai-priv-mo");
    eq(p.$(".hthoai-dau strong").textContent, "Khách 2");
  },
  async "§5 picture click opens the viewer with every picture; modifier keys and broken ones go the usual way"() {
    const seen = [], pic = (i) => msg(i, { message_type: "image", text: "", metadata: { image_url: `https://a/${i}.png` } });
    const p = await start([pic(1), pic(2), pic(3)], { ports: { openImage: (a, list) => seen.push([a.href, list.length]) } }), a = (i) => el(p, i).querySelector("a.hthoai-anh");
    a(3).querySelector("img").fire("error", { bubbles: false });
    ok(a(3).classList.contains("hong") && a(1).querySelector("img").getAttribute("referrerpolicy") === "no-referrer");
    ok((await p.click(a(1))).defaultPrevented);
    ok(!(await p.click(a(1), { ctrlKey: true })).defaultPrevented && !(await p.click(a(1), { button: 1 })).defaultPrevented && !(await p.click(a(3))).defaultPrevented);
    eq(seen, [["https://a/1.png", 2]]);
  },
  // ---- §6
  async "§6 buttons under a customer's comment, by platform; the reply label"() {
    const list = [msg(1), msg(2, { metadata: { private_sent: true } }), msg(3, { sender_type: "human", metadata: { reply_to_comment: "x1", reply_to_name: "Ba" } }), msg(4, { external_message_id: "" })];
    let p = await start(list, { c: FB });
    eq([el(p, 1).querySelector("[data-cmt-priv]").textContent, el(p, 2).querySelector("[data-cmt-priv]").textContent, el(p, 3).querySelector(".hthoai-dap-nhan").textContent, !!el(p, 4).querySelector(".hthoai-binhluan-lam"), el(p, 1).querySelector("[data-cmt-priv] u").dataset.logo], ["ht.priv_private", "ht.cmt_priv_open", "ht.cmt_replied_to(Ba)", false, "messenger"]);
    p = await start(list, { c: { channel: "threads" } });
    ok(el(p, 1).querySelector("[data-cmt-reply]") && !p.$("[data-cmt-priv]"));
  },
  async "§6 §14.4 why the A.I. is silent: words, score, when asking is allowed; new words come above it"() {
    const p = await start([msg(1)], {});
    p.S.silence = { code: "low", score: 0.42, threshold: 0.6 }; await news(p);
    eq([p.$(".hthoai-silent span").textContent, !!p.$(".hthu-silent-hoi")], ["ht.silent(low score (0.42 / 0.60))", true]);
    p.S.msgs[1].push(msg(2)); await news(p);
    ok(p.$(".hthoai-cactin").children.pop().classList.contains("hthoai-silent"));
    await p.click(".hthoai-silent-lydo");
    same(p.log.rules, { id: 7, name: "Lan" });
    p.S.silence = { code: "zzz", score: null, threshold: 1 }; p.S.msgs[1].push(msg(3, { sender_type: "human" })); await news(p);
    eq([p.$(".hthoai-silent span").textContent, p.$(".hthu-silent-hoi")], ["ht.silent(zzz)", null]);
    for (const c of [{ mode: "draft" }, { ai_allowed: false }]) {
      const q = await start([msg(1)], { c }); q.S.silence = { reason: "x" }; await news(q);
      ok(q.$(".hthoai-silent") && !q.$(".hthu-silent-hoi"));
    }
    const n = await start([msg(1)], { c: { bot_id: null } }); n.S.silence = { reason: "x" }; await news(n);
    ok(!n.$(".hthoai-silent"));
  },
  // ---- §7
  async "§7 §14.2 new messages: follow at the bottom, stand still above, nothing old redrawn, never twice"() {
    const p = await start(range(1, 40).map((i) => msg(i))), box = p.$(".hthoai-cactin"), end = () => box.scrollHeight - box.clientHeight, first = el(p, 1);
    p.S.msgs[1].push(msg(41)); await news(p);
    eq(box.scrollTop, end());
    box.scrollTop = 1000; box.fire("scroll", { bubbles: false });
    p.stats.changes = 0;
    p.S.msgs[1].push(msg(42));
    p.I.thread.refresh(); p.I.thread.refresh(); await settle();
    eq([box.scrollTop, el(p, 1) === first, mids(p).length, new Set(mids(p)).size], [1000, true, 42, 42]);
    ok(p.stats.changes < 25, String(p.stats.changes));
    box.scrollTop = end() - 48; box.fire("scroll", { bubbles: false });
    p.S.msgs[1].push(msg(43)); await news(p);
    eq(box.scrollTop, end());
  },
  async "§7 a delivery in progress is asked again until settled; L3-8 an old one is not"() {
    const going = (id) => msg(id, { sender_type: "ai", metadata: { zalo_delivery: { state: "sending" } } });
    const p = await start([msg(1), going(2)]), asks = () => p.sent("GET", "/messages").filter((c) => c.query.limit === "30").length;
    await news(p);
    eq(asks(), 1);
    p.S.msgs[1][1] = msg(2, { sender_type: "ai", metadata: { zalo_delivery: { state: "failed", error: "mạng" } } });
    await news(p);
    eq([el(p, 2).querySelector(".ht-msg-loi").textContent, asks()], ["ht.zalo_failed · mạng", 2]);
    await news(p);
    eq(asks(), 2);
    const q = await start([going(1), ...range(2, 31).map((i) => msg(i))]); await news(q);
    eq(q.sent("GET", "/messages").filter((c) => c.query.limit === "30").length, 0);
  },
  async "§7 older messages: scroll, button, place kept, failure gives the button back, L3-4 not into another chat"() {
    const p = await start(range(1, 200).map((i) => msg(i))), box = p.$(".hthoai-cactin");
    eq(mids(p)[0], 141);
    box.scrollTop = 200; const was = el(p, 145).getBoundingClientRect().top;
    box.fire("scroll", { bubbles: false }); await settle();
    eq([mids(p)[0], el(p, 145).getBoundingClientRect().top, p.sent("GET", "/messages").pop().query.limit], [101, was, "40"]);
    const good = p.answers["GET /messages"], slow = gate();
    p.answers["GET /messages"] = async () => { await slow.wait; return refuse("x"); };
    await p.click(".hthoai-cu");
    ok(p.$(".hthoai-cu.busy").disabled && p.$(".hthoai-cu").textContent === "common.loading");
    slow.go(); await settle();
    ok(!p.$(".hthoai-cu").disabled);
    const slow2 = gate();
    p.answers["GET /messages"] = async (q, c) => { if (q.before) await slow2.wait; return good(q, c); };
    p.click(".hthoai-cu"); await p.click(row(p, 2)); slow2.go(); await settle();
    eq(mids(p), [900]);
  },
  async "§7 a chat shorter than its frame fetches on, a hidden frame does not; L3-6 more than 200 new ones"() {
    const all = range(1, 130).map((i) => msg(i));
    let p = await start(all, { heights: { "hthoai-tin": 2 } });
    eq(mids(p).length, 130);
    p = await start(all, { heights: { "hthoai-tin": 2, "hthoai-cactin": 0 } });
    eq(mids(p).length, 60);
    p = await start([msg(1)]);
    p.S.msgs[1] = range(1, 451).map((i) => msg(i)); await news(p);
    eq(mids(p), range(1, 451));
  },
  async "§7 pinning: one click one call, undo, limit, other error; bar and mark only"() {
    const p = await start(), slow = gate(), pin = (i) => ({ message_id: i, sender_type: "customer", message_type: "text", text: "tin " + i });
    let bar = null;
    p.I.use({ pinBar: { render: (h, o) => { bar = o; return true; }, keys() {} } });
    p.answers["POST /pins"] = async (f) => { await slow.wait; p.S.pins = f.action === "unpin" ? [] : [pin(f.message_id)]; return { pins: p.S.pins }; };
    ok(p.$(".hthoai-pinbar").hidden);
    p.click('[data-mpin="2"]'); p.click('[data-mpin="2"]'); slow.go(); await settle();
    eq([p.sent("POST", "/pins").map((c) => c.form), el(p, 2).classList.contains("pinned"), p.$('[data-mpin="2"]').getAttribute("aria-pressed"), p.$(".hthoai-pinbar").hidden], [[{ message_id: "2", action: "pin" }], true, "true", false]);
    eq([bar.nameOf(bar.pins[0]), bar.contentOf({ text: "[Ảnh đã tải về: /data/a.png] nè", message_type: "image" }).text], ["Khách 1", "nè"]);
    await p.click('[data-mpin="2"]');
    eq([p.toast(), p.$(".hthoai-pinbar").hidden], ["pin.unpinned", true]);
    await p.click("#ibToast button");
    eq([p.sent("POST", "/pins").length, p.toast(), el(p, 2).classList.contains("pinned")], [3, "", true]);
    p.answers["POST /pins"] = () => refuse("too_many"); await p.click('[data-mpin="1"]');
    eq(p.toast(), "pin.too_many(20)");
    p.answers["POST /pins"] = () => refuse("khác"); await p.click('[data-mpin="1"]');
    eq(p.toast(), "pin.err(khác)");
    p.S.pins = [pin(4)]; const three = el(p, 3); await news(p);
    ok(el(p, 4).classList.contains("pinned") && el(p, 3) === three);
  },
  async "§7 L3-3 a pin answered after leaving is not drawn into the new chat"() {
    const p = await start(), slow = gate();
    p.answers["POST /pins"] = async () => { await slow.wait; return { pins: [{ message_id: 900 }] }; };
    p.click('[data-mpin="2"]'); await p.click(row(p, 2)); slow.go(); await settle();
    ok(!el(p, 900).classList.contains("pinned") && p.$(".hthoai-pinbar").hidden);
  },
  async "§7 pin bar: list, one menu, Escape step by step, outside clicks"() {
    const p = await start(), bar = () => p.$(".hthoai-pinbar");
    p.I.use({ pinBar: { keys() {}, render(h, o) { h.innerHTML = `<button class="${o.open ? "ghim-less" : "ghim-them"}"></button>` + o.pins.map((x) => `<button data-pin-go="${x.message_id}"></button><button data-pin-menu="${x.message_id}"></button>`).join("") + (o.menu ? `<div class="ghim-bang"><button data-pin-act="top" data-mid="${o.menu}"></button></div>` : ""); return true; } } });
    p.S.pins = [{ message_id: 1 }, { message_id: 2 }]; await news(p);
    await p.click(".ghim-them");
    ok(bar().classList.contains("open"));
    await p.click('[data-pin-menu="2"]', { detail: 0 });
    ok(p.doc.activeElement.getAttribute("data-pin-act") === "top");
    await p.key(null, "Escape");
    ok(!p.$(".ghim-bang") && bar().classList.contains("open") && p.doc.activeElement.getAttribute("data-pin-menu") === "2");
    await p.key(null, "Escape");
    ok(!bar().classList.contains("open") && p.$(".hthoai-dau"));
    await p.click('[data-pin-menu="1"]'); await p.click(".ghim-them");
    ok(!p.$(".ghim-bang"));
    await p.click('[data-pin-menu="1"]'); await p.click(".hthoai-dau strong");
    ok(!p.$(".ghim-bang") && !bar().classList.contains("open"));
    await p.click('[data-pin-menu="2"]'); await p.click("[data-pin-act]");
    eq(p.sent("POST", "/pins")[0].form, { message_id: "2", action: "top" });
  },
  async "§7 §14.7 going to a pin 5,000 messages away, flash for two seconds, gone ones"() {
    const p = await start(range(1, 5000).map((i) => msg(i))), slow = gate(), was = p.answers["GET /messages"];
    p.S.pins = [{ message_id: 3 }, { message_id: 4, gone: true }, { message_id: 9999 }]; await news(p);
    p.answers["GET /messages"] = async (...a) => { await slow.wait; return was(...a); };
    const go = p.I.pins.goTo("3"); await settle();
    eq(p.toast(), "pin.finding");
    await p.clock.pass(20000);
    eq(p.toast(), "pin.finding");
    slow.go(); await go;
    const at = el(p, 3);
    same([p.toast(), at.shown_, at.classList.contains("pin-flash")], ["", { block: "center", behavior: "smooth" }, true]);
    await p.clock.pass(1999); ok(at.classList.contains("pin-flash"));
    await p.clock.pass(1); ok(!at.classList.contains("pin-flash"));
    await p.I.pins.goTo("4"); eq(p.toast(), "pin.gone");
    p.I.hideToast();
    await p.I.pins.goTo("9999"); eq(p.toast(), "pin.gone");
  },
  async "§7 long press card: pin and copy; none on system lines and reactions"() {
    let items = null;
    const p = await start([msg(1, { text: "[Ảnh đã tải về: /data/a.png] nè" }), msg(2, { message_type: "image", text: "" }), msg(3, { message_type: "reaction" }), msg(4, { sender_type: "system" })], { ports: { holdCard: (box, f) => { items = f; } } });
    const names = (n) => { const got = items(n); return got && got.items.map((x) => x.label); };
    same([names(el(p, 1)), names(el(p, 2)), names(el(p, 3)), names(p.$(".hethong"))], [["pin.pin", "pin.copy"], ["pin.pin"], null, null]);
    await items(el(p, 1)).items[1].run();
    eq(p.log.copied, "nè");
  },
  // ---- §8 side panel frame
  async "§8 wide: closed at first, remembered, faces, aria, update without rebuild, L3-9 next chat"() {
    const log = [], p = await start();
    p.side = sideOf(log);
    const host = p.$(".hthoai-tin2"), info = () => p.$(".hthu-tin2-nut").getAttribute("aria-expanded");
    ok(host.hidden && info() === "false");
    await p.click(".hthu-tin2-nut");
    eq([host.hidden, p.store.get("naota_ib_info"), info(), log, host.children[0].className], [false, "1", "true", ["info1"], "hthu-ih hthu-ih-cacthe"]);
    p.S.chats[0].title = "Mới"; await news(p); await news(p);
    eq(log, ["info1", "upMới"]);
    await p.click(".hthu-troly-nut");
    eq([log.slice(2), host.classList.contains("ag-on"), host.children[1].className, p.$('.hthu-ptab[data-tab="agent"]').getAttribute("aria-selected"), info()], [["bye", "agent1!"], true, "trolyc-o2", "true", "false"]);
    await p.click(row(p, 2));
    eq([log.slice(4), host.hidden], [["bye", "agent2"], false]);
    await p.click(".hthu-troly-nut");
    eq([host.hidden, p.store.get("naota_ib_info")], [true, "0"]);
  },
  async "§8 no bot means the info face; no agent part too"() {
    const log = [], p = await start(undefined, { c: { bot_id: null }, saved: { ...seeAll, naota_ib_info: "1" } });
    ok(!p.$(".hthu-ptabs") && p.$(".hthu-ih span").textContent === "ib.info" && !p.$(".hthu-troly-nut"));
    p.side = { renderInfo: () => log.push("info") };
    await p.click(row(p, 2)); await p.click(".hthu-troly-nut");
    eq(log, ["info"]);
  },
  async "§8 from 1200px down: covers, leaves memory alone, focus in and back, follows a resize"() {
    const p = await start(undefined, { width: 1200 }), host = p.$(".hthoai-tin2");
    await p.click(".hthu-tin2-nut");
    ok(!host.hidden && p.doc.activeElement === p.$(".hthu-x") && p.store.get("naota_ib_info") === undefined);
    await p.click(".hthu-x");
    ok(host.hidden && p.doc.activeElement === p.$(".hthu-tin2-nut"));
    p.size.gone = (n) => n.classList.contains("hthu-tin2-nut");
    await p.click(".hthu-tin2-nut"); await p.key(null, "Escape");
    ok(p.doc.activeElement === p.$(".hthu-mchip"));
    await p.click(".hthu-tin2-nut"); await p.click(row(p, 2));
    ok(host.hidden);
    await p.click(".hthu-tin2-nut");
    p.width = 1201; p.win.dispatchEvent({ type: "resize" });
    ok(host.hidden);
  },
  async "§8 Escape on a narrow screen: the panel's own layer first, then the panel; an older panel as before; wide untouched"() {
    const p = await start(undefined, { width: 1200 }), host = p.$(".hthoai-tin2");
    let layers = 1, asked = 0;
    p.side = { renderInfo() {}, escape: () => { asked++; return layers-- > 0; } };
    await p.key(null, "Escape");
    eq(asked, 0);
    await p.click(".hthu-tin2-nut");
    const e = await p.key(null, "Escape");
    eq([host.hidden, asked, e.defaultPrevented], [false, 1, true]);
    await p.key(null, "Escape");
    eq([host.hidden, asked], [true, 2]);
    p.side = { renderInfo() {} };
    await p.click(".hthu-tin2-nut"); await p.key(null, "Escape");
    ok(host.hidden);
    const q = await start(undefined, { saved: { ...seeAll, naota_ib_info: "1" } });
    q.side = { renderInfo() {}, escape: () => { asked++; return true; } };
    ok(!(await q.key(null, "Escape")).defaultPrevented && !q.$(".hthoai-tin2").hidden && asked === 2);
  },
  async "§8 Escape while a box of the app is open belongs to that box"() {
    let box = true;
    const p = await start(undefined, { width: 1200, ports: { appBox: () => box } });
    await p.click(".hthu-tin2-nut");
    const e = await p.key(null, "Escape");
    ok(!e.defaultPrevented && !e.stopped && !p.$(".hthoai-tin2").hidden);
    box = false; await p.key(null, "Escape");
    ok(p.$(".hthoai-tin2").hidden);
  },
  async "§9 flags written 0 and 1 draw exactly like false and true, everywhere"() {
    const page = async (no, yes) => {
      const c = { pinned: no, hidden: no, ai_allowed: no, tags: TAGS, metadata: { blocked: no, left: no } };
      const list = [msg(1, { sender_type: "human", metadata: { reply_to_comment: no } }), msg(2, { message_type: "reaction", metadata: { reaction: { emoji: "x", removed: no } } }),
        msg(3, { message_type: "reaction", metadata: { reaction: { emoji: "x", removed: yes } } }), msg(4, { metadata: { private_dm: no, private_sent: no } })];
      const p = shop({ saved: { ...seeAll, naota_ib_info: "1" }, chats: [chat(1, c), chat(2, { ...FB, pinned: yes, ai_allowed: yes, bot_id: null }), chat(3, { channel: "web", ai_allowed: yes })], msgs: { 1: list, 2: list, 3: list },
        answers: { "GET /channels/accounts": { accounts: [], channels: [{ id: "web", nhan: "Web", nang_luc: { tra_loi_tu_naota: no, gui_file: no } }] } } });
      p.side = { renderInfo: (h, x) => { h.appendChild(p.doc.createElement("p")).textContent = JSON.stringify([x.pinned, x.hidden, x.ai_allowed]); } };
      await p.render();
      const seen = [p.doc.body.innerHTML];
      for (const id of [1, 2, 3]) {
        await p.click(row(p, id)); seen.push(p.doc.body.innerHTML);
        await p.click(row(p, id).querySelector(".hthoai-rmore")); seen.push(p.doc.body.innerHTML);
      }
      p.I.panel.changed(1, { pinned: no, hidden: no }); seen.push(p.doc.body.innerHTML);
      return [seen, p];
    };
    const [asBool] = await page(false, true), [asNumber, p] = await page(0, 1);
    eq(asNumber, asBool);
    eq([row(p, 1).className, row(p, 2).classList.contains("ghim"), !!row(p, 1).querySelector(".hthoai-ghim"), !!p.$(".hthoai-chan")], ["hthoai-muc w-ai", true, false, true]);
    p.answers["POST /pin"] = { ok: 0, error: "không" };
    await assert.rejects(p.I.act.setPin(1, true), /không/);
  },
  // ---- §12
  async "§12 one new message costs the same in a chat of 400 as in one of 40; reopening shows 60 at once"() {
    // Counted, not timed: a busy machine must not turn this red.
    const work = async (n) => {
      const p = await start(range(1, n).map((i) => msg(i, { text: "x".repeat(i % 50 ? 80 : 8000) })));
      while (p.$(".hthoai-cu")) await p.click(".hthoai-cu");
      eq(mids(p).length, n);
      const count = (f) => { Object.assign(p.stats, { changes: 0, made: 0 }); f(); return [p.stats.made, p.stats.changes]; };
      const rec = p.I.thread.record();
      rec.msgs = [...rec.msgs, msg(n + 1)];
      const added = count(p.I.thread.draw);
      eq(mids(p).length, n + 1);
      await p.click(row(p, 2));
      const again = count(() => p.I.thread.open(1));   // looked at before any answer can arrive
      return { added, again, shown: mids(p).length };
    };
    const small = await work(40), big = await work(400), middle = await work(100);
    eq(big.added, small.added);
    ok(big.added[0] > 0);
    eq([big.shown, big.again], [60, middle.again]);
  },
});
