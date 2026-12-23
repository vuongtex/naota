/* Spec 3 (hop-thu-tra-loi): who answers, drafts, the reply box, files, voice, comments, short notices. */
"use strict";
const assert = require("assert");
const { shop, run, settle, chat, msg, seeAll, gate, refuse, row, live } = require("./fake_inbox_page.js");
const { deepStrictEqual: eq, ok } = assert;
const box = (p) => p.$(".hthu-cin textarea"), nhap = (p) => p.$(".hthu-nhap-chu"), note = (p) => (p.$(".hthu-ghi span") || {}).textContent;
const news = async (p) => { live(p, { all: true }); await p.clock.pass(1500); };
const start = async (o = {}) => {
  const p = shop({ saved: seeAll, chats: [chat(1, o.c), chat(2)], msgs: { 1: [msg(1, { sender_name: "Ba", text: "giá sao shop" }), msg(2)], 2: [msg(900)] }, ...o });
  await p.render();
  await p.click(row(p, 1));
  return p;
};
const D = (text = "Dạ còn ạ", more) => ({ draft: { text, instruction: "", ts: 5, ...more } });
const FB = { channel: "messenger", external_chat_id: "cmt:1", channel_account_id: 3 }, IG = { ...FB, external_chat_id: "igc:1" };
const file = (name, type = "", size = 10, broken) => ({ name, type, size, arrayBuffer: async () => { if (broken) throw new Error("x"); return new ArrayBuffer(1); } });
const pick = async (p, ...files) => { const i = p.$(".ib-plus-in"); i.files = files; i.value = "C:\\fake"; i.fire("change"); await settle(); return i; };
const paste = async (p, files, text = "") => { const e = box(p).fire("paste", { clipboardData: { files, getData: () => text } }); await settle(); return e; };
const waiting = (p) => p.$$(".hthu-tep").map((x) => x.title);
/* A streamed answer, cut into the given byte pieces. `end`: "cut" drops the line. */
const stream = (pieces, end) => { let i = 0; return { ok: true, status: 200, headers: { get: () => "text/event-stream; charset=utf-8" }, body: { getReader: () => ({ read: async () => { const x = pieces[i++]; if (x) return { value: x.wait ? (await x.wait, x.bytes) : x, done: false }; if (end === "cut") throw new TypeError("network"); return { done: true }; } }) } }; };
const bytes = (s) => new TextEncoder().encode(s);
const ev = (o) => bytes(`data: ${JSON.stringify(o)}\n\n`);
const done = (body, status = 200) => ev({ type: "done", status, body });
const ear = (o = {}) => {
  const E = { join: (a, b) => (a ? a.trimEnd() + " " + b : b), log: [], create(x) { E.x = x; return { start() { E.log.push("start"); if (o.throws) throw new Error("x"); }, stop() { E.log.push("stop"); }, cancel() { E.log.push("cancel"); } }; } };
  return E;
};

run({
  // ---- §2 who answers
  async "§2 three buttons, chip, bar hidden unless the owner is needed"() {
    let p = await start({ c: { mode: "lạ", who: "ai" } });
    eq([p.$$(".hthu-m").map((b) => [b.dataset.m, b.getAttribute("aria-pressed"), b.querySelector("i").dataset.ic]), p.$(".hthu-mchip.m-ai").getAttribute("aria-label")], [[["ai", "true", "sparkles"], ["draft", "false", "pen-line"], ["human", "false", "hand"]], "ib.mchip_aria(ib.m_ai_s)"]);
    ok(p.$(".hthu-aibar").hidden);
    p = await start({ c: { who: "you", who_code: "waiting", mode: "human" } });
    ok(!p.$(".hthu-aibar.w-you").hidden && p.$(".ib-back-ai") && p.$(".hthu-say").textContent === "ib.who_you: ib.wc_waiting");
    const bar = async (c) => { const q = await start({ c }); return [q.$(".hthu-aibar").hidden, q.$$(".hthu-aibar button").map((b) => b.textContent), q.$(".hthu-hmode")]; };
    eq(await bar({ ai_allowed: false, ai_pending: 2 }), [false, ["ib.allow", "ib.dismiss"], null]);
    eq(await bar({ ai_allowed: false }), [false, ["ib.allow_here"], null]);
    eq(await bar({ bot_id: null }), [false, ["ib.make_bot"], null]);
    eq(await bar({ bot_id: null, who_code: "no_bot_wanted" }), [false, [], null]);
  },
  async "§2 changing mode: notice, undo without another notice, same mode does nothing; L3-6 undo from another chat"() {
    const p = await start();
    await p.click('.hthu-m[data-m="ai"]');
    eq(p.sent("POST", "/mode").length, 0);
    await p.click('.hthu-m[data-m="draft"]');
    eq([p.sent("POST", "/mode")[0].form, p.toast(), p.$(".hthu-m.on").dataset.m, p.$("#ibToast button").textContent], [{ mode: "draft" }, "ib.t_mode_draft(Lan)", "draft", "ib.undo"]);
    await p.click(row(p, 2)); await p.click("#ibToast button");
    eq([p.sent("POST", "/1/mode").pop().form, p.toast(), p.$(".hthu-m.on").dataset.m, p.I.chat(1).mode], [{ mode: "ai" }, "", "ai", "ai"]);
  },
  async "§2 §13.6 allowing, turning off, dismissing, undo brings back right and mode"() {
    const p = await start();
    await p.I.panel.setReplier("off"); await settle();
    eq([p.sent("POST", "/ai")[0].form, p.sent("POST", "/mode").length, p.toast(), p.I.chat(1).mode], [{ on: "0" }, 0, "ib.t_ai_off(Lan)", "ai"]);
    await p.click("#ibToast button");
    eq([p.sent("POST", "/ai")[1].form, p.I.chat(1).ai_allowed], [{ on: "1" }, true]);
    let q = await start({ c: { ai_allowed: false, ai_pending: 1 } });
    await q.click('.ib-allow[data-on="0"]');
    eq([q.sent("POST", "/ai")[0].form, q.toast(), q.$("#ibToast button")], [{ on: "0" }, "ib.t_dismissed", null]);
    q = await start({ c: { ai_allowed: false, bot_name: "" } });
    await q.I.panel.setReplier("draft"); await settle();
    eq([q.calls.filter((c) => c.method === "POST").map((c) => c.path.split("/").pop()), q.toast()], [["ai", "mode"], "ib.t_ai_on(ht.bot)"]);
    await q.click("#ibToast button");
    eq([q.sent("POST", "/ai").pop().form, q.sent("POST", "/mode").pop().form], [{ on: "0" }, { mode: "ai" }]);
  },
  async "§2 half refused: right stays, mode does not, the reason is above the box"() {
    const p = await start({ c: { ai_allowed: false }, answers: { "POST /mode": () => refuse("cấm <b>"), "POST /ai": () => { p.S.chats[0].ai_allowed = true; } } });
    await p.I.panel.setReplier("human"); await settle();
    eq([note(p), p.I.chat(1).ai_allowed, p.I.chat(1).mode, !!p.$(".hthu-ghi.err")], ["ht.act_fail(cấm <b>)", true, "ai", true]);
    p.answers["POST /mode"] = { ok: true }; await p.click('.hthu-m[data-m="draft"]');
    eq(note(p), undefined);
  },
  async "§2 L3-7 sheet: focus in and round, choose, Escape, details button, follows another machine, leaves with the chat"() {
    const p = await start({ width: 800 }), sheet = () => p.$(".hthu-msheet");
    ok(sheet().hidden);
    await p.click(".hthu-mchip");
    ok(p.doc.activeElement.dataset.m === "ai" && sheet().querySelector(".hthu-msheet-hop").getAttribute("aria-labelledby") === "ibMsheetH");
    p.S.chats[0].mode = "draft"; await news(p);
    eq([sheet().hidden, p.$(".hthu-mso.on").dataset.m], [false, "draft"]);
    p.$(".hthu-mso-tin2").focus(); await p.key(null, "Tab");
    eq(p.doc.activeElement.dataset.m, "ai");
    await p.key(null, "Tab", { shiftKey: true });
    ok(p.doc.activeElement === p.$(".hthu-mso-tin2"));
    await p.key(null, "Escape");
    ok(sheet().hidden && p.doc.activeElement === p.$(".hthu-mchip"));
    await p.click(".hthu-mchip"); await p.click(".hthu-msheet-nen");
    ok(sheet().hidden);
    await p.click(".hthu-mchip"); await p.click('.hthu-mso[data-m="human"]');
    eq([sheet().hidden, p.sent("POST", "/mode")[0].form.mode], [true, "human"]);
    await p.click(".hthu-mchip"); await p.click(".hthu-mso-tin2");
    ok(sheet().hidden && !p.$(".hthoai-tin2").hidden);
    await p.click(".hthu-x"); await p.click(".hthu-mchip"); await p.click(row(p, 2));
    ok(sheet().hidden);
  },
  async "§2 making a bot carries the account"() {
    const p = await start({ c: { bot_id: null } }), got = [];
    p.doc.addEventListener("naota:chatbot-new", (e) => got.push(e.detail.account_id, p.$(".hthoai-the2.on").dataset.t));
    await p.click(".ib-make-bot");
    const q = await start({ c: { bot_id: null, channel_account_id: 55 } });
    q.doc.addEventListener("naota:chatbot-new", (e) => got.push(e.detail.account_id));
    await q.click(".ib-make-bot");
    eq(got, [1, "bot", ""]);
  },
  // ---- §3 draft
  async "§3 draft: shown in any mode, edits survive news and tabs, a new one replaces them"() {
    const p = await start({ c: { ...D(), mode: "human" } });
    ok(p.$(".hthoai-compose.has-draft") && p.$(".hthu-nhap-dauh span").textContent === "ib.dr_ready" && p.$(".hthu-dr-learn").hidden);
    const ta = nhap(p);
    eq(ta.value, "Dạ còn ạ");
    ta.focus(); await p.type(ta, "Dạ còn 3");
    ok(!p.$(".hthu-dr-learn").hidden);
    await p.tick(p.$(".ib-dr-learn-c"), false); await news(p);
    ok(nhap(p) === ta && ta.value === "Dạ còn 3" && !p.$(".ib-dr-learn-c").checked);
    p.win.NaotaConversations.chonTab("bot"); p.win.NaotaConversations.chonTab("inbox"); await settle();
    eq(nhap(p).value, "Dạ còn 3");
    box(p).focus(); await p.type(box(p), "đang gõ"); const cin = box(p);
    p.S.chats[0].draft = { text: "Nháp hai", instruction: "nói <b>", ts: 6 }; await news(p);
    eq([nhap(p).value, p.$(".hthu-nhap-dauh span").title, p.$(".hthu-nhap-dauh span").textContent, box(p) === cin, p.doc.activeElement === cin, cin.value], ["Nháp hai", "nói <b>", "ib.dr_cmd", true, true, "đang gõ"]);
    await p.click(row(p, 2)); await p.click(row(p, 1));
    eq([nhap(p).value, box(p).value], ["Nháp hai", "đang gõ"]);
  },
  async "§3 sending a draft: learn flag, learnt notice, empty, failure keeps the words"() {
    const p = await start({ c: D() });
    p.answers["POST /draft"] = () => refuse("đứt");
    await p.type(nhap(p), "sửa"); await p.click(".ib-dr-send");
    eq([p.sent("POST", "/draft")[0].form, note(p), nhap(p).value], [{ action: "send", text: "sửa", learn: "1" }, "ht.act_fail(đứt)", "sửa"]);
    await p.type(nhap(p), "  "); await p.click(".ib-dr-send");
    eq(p.sent("POST", "/draft").length, 1);
    p.answers["POST /draft"] = () => { p.S.chats[0].draft = null; return { learned: true, conversation: { id: 1, draft: null } }; };
    await p.type(nhap(p), "Dạ còn ạ"); await p.click(".ib-dr-send");
    eq([p.sent("POST", "/draft")[1].form.learn, nhap(p), p.toast(), note(p)], ["0", null, "ib.t_learned", undefined]);
  },
  async "§3 §13.2 dropping: notice, the order goes back unless words are there, failure keeps it"() {
    const gone = (p) => () => { p.S.chats[0].draft = null; return { conversation: { id: 1, draft: null } }; };
    let p = await start({ c: D("x", { instruction: "báo còn 3" }) });
    p.answers["POST /draft"] = () => refuse("đứt"); await p.click(".ib-dr-drop");
    ok(nhap(p) && note(p) === "ht.act_fail(đứt)");
    p.answers["POST /draft"] = gone(p); await p.click(".ib-dr-drop");
    eq([box(p).value, box(p).caret, p.doc.activeElement === box(p), p.toast(), p.sent("POST", "/draft")[1].form], ["báo còn 3", [9, 9], true, "ib.t_dropped", { action: "discard" }]);
    p = await start({ c: D("x", { instruction: "báo còn 3" }) }); p.answers["POST /draft"] = gone(p);
    await p.type(box(p), "khác"); await p.click(".ib-dr-drop");
    eq(box(p).value, "khác");
  },
  // ---- §4 the box
  async "§4 hints of the box by channel, bot and device"() {
    const p = await start(), { hint } = p.I.reply, c = (x) => chat(1, { channel: "messenger", channel_account_id: 3, ...x }), none = {};
    eq([hint(chat(1), none), hint(chat(1, { bot_id: null }), none), hint(chat(1, { bot_id: null, channel_account_id: null }), none), hint(c(), none), hint(c({ bot_id: null }), none), hint(c(), { priv: {} }), hint(c(), { target: { name: "" } })],
      ["ib.cin_ph_as_ai(Nick A)", "ib.cin_ph_as(Nick A)", "ib.cin_ph_as(Zalo)", "ib.cin_ph_ai", "ht.gui_ph", "ht.priv_ph", "ht.cmt_reply_ph(ht.cmt_someone)"]);
    p.I.use({ enter: { ...p.I.ports.enter, touch: () => true } });
    eq(hint(c({ bot_id: null }), none), "ib.cin_ph_touch");
  },
  async "§4 L3-3 L3-5 sending: once, as typed, locked meanwhile, then empty with the caret; failure keeps all"() {
    const slow = gate(), p = await start(), long = "Dạ\nem 😊" + "x".repeat(8000);
    p.answers["POST /reply"] = async () => { await slow.wait; p.S.msgs[1].push(msg(3, { sender_type: "human", text: "gửi" })); p.S.chats[0].mode = "human"; };
    box(p).focus(); await p.type(box(p), long);
    p.key(box(p), "Enter"); p.click(".hthoai-gui"); await p.key(box(p), "Enter");
    ok(box(p).disabled && p.$(".hthoai-gui").disabled);
    slow.go(); await settle();
    eq([p.sent("POST", "/reply").map((c) => c.form), box(p).value, p.doc.activeElement === box(p), box(p).disabled], [[{ text: long }], "", true, false]);
    ok(p.$('[data-mid="3"]') && p.$(".hthu-m.on").dataset.m === "human" && p.$(".ib-back-ai"));     // §2, §13.3
    p.answers["POST /reply"] = () => refuse("dài quá"); await p.type(box(p), "nữa"); await p.click(".hthoai-gui");
    eq([p.said, box(p).value], [["tell ht.loi_gui dài quá"], "nữa"]);
    await p.key(box(p), "Enter", { shiftKey: true }); await p.type(box(p), "  "); await p.click(".hthoai-gui");
    eq(p.sent("POST", "/reply").length, 2);
  },
  async "§4 leaving while sending: the other box is free, the old one loses only what was sent; §2 §14.5 words per chat"() {
    const slow = gate(), p = await start();
    p.answers["POST /reply"] = async () => { await slow.wait; };
    await p.type(box(p), "Dạ em"); p.click(".hthoai-gui");
    await p.click(row(p, 2)); box(p).focus(); await p.type(box(p), "chào B");
    ok(!box(p).disabled);
    p.I.reply.setText("1", "Dạ em gửi thêm");
    p.doc.body.focus(); slow.go(); await settle();
    eq(box(p).value, "chào B");
    ok(p.doc.activeElement !== box(p));
    await p.click(row(p, 1));
    eq(box(p).value, "gửi thêm");
  },
  async "L3-1 words and waiting files survive tabs and leaving the page; input sent by others is heard; box grows"() {
    const p = await start();
    await pick(p, file("a.png", "image/png"));
    const ta = box(p);
    ta.value = "Dạ em"; ta.fire("input", { bubbles: false });
    ok(/px$/.test(ta.style.height));
    p.win.NaotaConversations.chonTab("thongke"); p.win.NaotaConversations.chonTab("inbox"); await settle();
    eq([box(p).value, waiting(p)], ["Dạ em", ["a.png"]]);
    await p.render();
    eq([box(p).value, waiting(p)], ["Dạ em", ["a.png"]]);
  },
  // ---- §4 files
  async "§4 what each chat may carry; L3-13 a channel that cannot be answered from here"() {
    const rule = async (c) => { const p = await start({ c }); const i = p.$(".ib-plus-in"); return [!!p.$(".hthu-cong2"), i && i.getAttribute("accept"), p.$(".hthoai-compose").hasAttribute("data-localdrop"), i && p.$(".hthu-cong2").title]; };
    eq([await rule({}), await rule(FB), await rule(IG), await rule({ channel: "threads" })], [[true, null, true, "ht.file_add"], [true, "image/*", true, "ht.file_add_img"], [false, null, false, null], [false, null, false, null]]);
    const p = await start({ c: { channel: "web", channel_label: "Web", ...D() } });
    eq([p.$(".hthoai-chan").textContent, box(p), nhap(p), p.$$(".hthu-m").length], ["ht.kenh_khong_gui(Web)", null, null, 3]);
    await p.click('.hthu-m[data-m="human"]');
    eq(p.sent("POST", "/mode").length, 1);
  },
  async "§4 §13.7 limits: 25MB, pictures only; the good ones still go in; L3-4 the same file again; preview freed"() {
    const p = await start(), mb = 1024 * 1024;
    const input = await pick(p, file("vừa.zip", "", 25 * mb), file("to.zip", "", 25 * mb + 1));
    eq([waiting(p), p.said, input.value], [["vừa.zip"], ["tell ht.file_big(to.zip,25)"], ""]);
    await pick(p, file("a.png", "image/png"));
    eq(p.$(".hthu-tep img").getAttribute("src"), "blob:1");
    await p.click('.ib-file-x[data-i="1"]'); await pick(p, file("a.png", "image/png"));
    eq([waiting(p), p.log.freed], [["vừa.zip", "a.png"], ["blob:1"]]);
    const q = await start({ c: FB });
    ok((await paste(q, [file("b.jpg", "image/jpeg"), file("c.pdf", "application/pdf")])).defaultPrevented);
    eq([waiting(q), q.said], [["b.jpg"], ["tell ht.file_img_only(c.pdf)"]]);
  },
  async "§4 paste and drop: bytes copied at once, words win, other chats left to the browser; L3-10 the mark goes"() {
    const p = await start();
    await paste(p, [file("a.png", "image/png"), file("b.png", "image/png", 5, true)]);
    await p.click(".hthoai-gui");
    eq(p.sent("POST", "/send-file").map((c) => !!c.form.file.copied), [true, false]);
    ok(!(await paste(p, [file("x.png", "image/png")], "chữ")).defaultPrevented && !(await paste(p, [])).defaultPrevented);
    const drag = (type, more) => p.$(".hthu-cbox").fire(type, { dataTransfer: { types: ["Files"], files: [file("d.txt")] }, ...more }), over = () => !!p.$(".hthoai-compose.is-drop");
    ok(drag("dragover").defaultPrevented && over());
    drag("dragleave", { relatedTarget: box(p) }); ok(over());
    drag("dragleave", { relatedTarget: null }); ok(!over());
    drag("dragover"); p.doc.body.fire("drop"); ok(!over());
    drag("dragover"); ok(drag("drop").defaultPrevented); await settle();
    ok(!over()); eq(waiting(p), ["d.txt"]);
    ok(!p.$(".hthu-cbox").fire("dragover", { dataTransfer: { types: ["text/plain"], files: [] } }).defaultPrevented);
    const q = await start({ c: IG }); ok(!(await paste(q, [file("a.png", "image/png")])).defaultPrevented);
  },
  async "§4 §13.4 files go one by one, words with the first; a break leaves only what was not sent"() {
    const p = await start(); let n = 0;
    p.answers["POST /send-file"] = () => (++n === 2 ? refuse("đứt") : { ok: true });
    await pick(p, file("1.png", "image/png"), file("2.png", "image/png"), file("3.png", "image/png"));
    await p.type(box(p), "mẫu đây"); await p.click(".hthoai-gui");
    eq([p.sent("POST", "/send-file").map((c) => [c.form.file.name, c.form.text]), waiting(p), box(p).value, p.said], [[["1.png", "mẫu đây"], ["2.png", ""]], ["2.png", "3.png"], "", ["tell ht.loi_gui đứt"]]);
    n = 1; await p.type(box(p), "chữ"); await p.click(".hthoai-gui");
    eq([waiting(p), box(p).value], [["2.png", "3.png"], "chữ"]);
  },
  // ---- §4 voice
  async "§4 voice: states, words after the typed ones, never sent alone, context given"() {
    const E = ear(), p = await start({ ports: { dictation: E } }), mic = () => p.$(".hthu-mic");
    await p.type(box(p), "Dạ"); await p.click(".hthu-mic");
    eq([mic().title, mic().getAttribute("aria-pressed"), mic().classList.contains("is-rec"), box(p).hasAttribute("readonly"), [...E.x.context.map((x) => x.text)].join()], ["ib.mic_stop", "true", true, true, "giá sao shop,tin 2"]);
    E.x.onText("còn", false); eq(box(p).value, "Dạ còn");
    E.x.onText("còn hàng", false); await p.click(".hthu-mic"); E.x.onState("converting"); await settle();
    ok(mic().disabled && mic().title === "ib.mic_busy");
    E.x.onText("còn hàng ạ", true); E.x.onState("idle"); await settle();
    eq([box(p).value, p.I.reply.text(), mic().title, p.doc.activeElement === box(p), p.sent("POST", "/reply").length, E.log], ["Dạ còn hàng ạ", "Dạ còn hàng ạ", "ib.mic", true, 0, ["start", "stop"]]);
  },
  async "§4 voice: Enter and send wait for the last words; Enter elsewhere is not taken"() {
    const E = ear(), p = await start({ ports: { dictation: E } });
    await p.click(".hthu-mic");
    ok(!(await p.key(p.$(".hthoai-tim"), "Enter")).defaultPrevented);
    ok((await p.key(p.doc.body, "Enter")).defaultPrevented);
    await p.click(".hthoai-gui");
    eq([E.log, p.sent("POST", "/reply").length], [["start", "stop"], 0]);
    E.x.onText("chào chị", true); E.x.onState("idle"); await settle();
    eq(p.sent("POST", "/reply").map((c) => c.form.text), ["chào chị"]);
  },
  async "§4 L3-11 voice: dropped with the chat, errors by code, phones show the end only"() {
    const E = ear(), p = await start({ ports: { dictation: E } });
    await p.click(".hthu-mic"); E.x.onText("nghe", false); const old = E.x;
    await p.click(row(p, 2)); old.onText("nghe dở", true); old.onState("idle"); await settle();
    eq([box(p).value, E.log.pop(), p.I.reply.textOf("1")], ["", "cancel", ""]);
    for (const [code, word, ios, words] of [["denied", 0, false, "dict.denied"], ["denied", 0, true, "dict.denied_ios"], ["service", 0, true, "dict.service_ios"], ["unsupported", 0, false, "dict.unsupported"], ["nothing", 0, false, "dict.nothing"], ["nothing", "dict.quiet", false, "dict.quiet"], ["zz", 0, false, "dict.failed"]]) {
      p.I.use({ isIos: () => ios });
      await p.click(".hthu-mic"); E.x.onError(code, word); await settle();
      eq([note(p), box(p).hasAttribute("readonly")], [words, false]);
    }
    p.I.use({ enter: { ...p.I.ports.enter, touch: () => true } });
    await p.click(".hthu-mic");
    eq(note(p), undefined);
    E.x.onText("dở", false); eq(box(p).value, "");
    E.x.onText("xong", true); E.x.onState("idle"); eq(box(p).value, "xong");
    p.I.use({ dictation: ear({ throws: true }) }); await p.click(".hthu-mic"); eq(note(p), "dict.failed");
    p.I.use({ dictation: null }); await p.click(".hthu-mic"); eq(note(p), "dict.unsupported");
  },
  // ---- §5 the A.I.
  async "§8 stream reader: cut packets, cut letters, broken lines, last event without blank line, cut line, listener's fault"() {
    const p = await start(), read = p.I.panel.readStream, all = [], full = bytes('data: {"type":"stage","stage":"đọc"}\n\ndata: hỏng\r\n\r\n: x\ndata: {"type":"done","status":200,"body":{"text":"Dạ còn ạ"}}');
    const plain = (x) => JSON.parse(JSON.stringify(x));
    eq(plain(await read(stream([...full].map((b) => new Uint8Array([b]))), (e) => { all.push(e.stage || e.type); throw new Error("x"); })), { status: 200, body: { text: "Dạ còn ạ" }, cut: false });
    eq([all, (await read(stream([ev({ type: "stage" })]))).cut, (await read(stream([ev({ type: "stage" })], "cut"))).cut, (await read(stream([done({ ok: true })], "cut"))).cut], [["đọc", "done"], true, true, false]);
    eq(plain(await read(p.reply(409, { ok: false, error: "bận" }))), { status: 409, body: { ok: false, error: "bận" }, cut: false });
    await assert.rejects(read({ headers: { get: () => "text/event-stream" }, body: { getReader: () => ({ read: async () => { throw Object.assign(new Error("a"), { name: "AbortError" }); } }) } }), /a/);
  },
  async "§5 §13.1 writing: stages, seconds, 30s comfort, box still usable, ends as a draft and an empty box"() {
    const g1 = gate(), g2 = gate(), p = await start();
    p.answers["POST /ai-reply"] = () => stream([{ wait: g1.wait, bytes: ev({ type: "stage", stage: "lạ" }) }, { wait: g2.wait, bytes: done({ ok: true, text: "Dạ còn 3 cái" }) }]);
    await p.type(box(p), "báo còn 3 <b>"); await p.click(".hthu-hoi");
    const cin = box(p), st = () => p.$(".hthu-aiw-st").textContent;
    eq([p.sent("POST", "/ai-reply")[0].form, st(), p.$(".hthu-aiw-o5").textContent, p.$(".hthu-aiw-cham2").hidden, p.$(".hthu-hoi").disabled], [{ mode: "draft", instruction: "báo còn 3 <b>", stream: "1" }, "ib.aiw_read", "ib.aiw_order(báo còn 3 <b>)", true, true]);
    g1.go(); await settle(); await p.clock.pass(29000);
    eq([st(), p.$(".hthu-aiw-s").textContent, p.$(".hthu-aiw-cham2").hidden], ["ib.aiw_think", "ib.aiw_secs(29)", true]);
    await p.clock.pass(1000); ok(!p.$(".hthu-aiw-cham2").hidden);
    cin.focus(); await p.type(cin, "báo còn 3 <b> và nữa");
    p.S.chats[0].draft = { text: "Dạ còn 3 cái", instruction: "báo còn 3 <b>", ts: 9 }; g2.go(); await settle();
    eq([nhap(p).value, box(p).value, box(p) === cin, p.$(".hthu-aiw"), p.sent("POST", "/reply").length], ["Dạ còn 3 cái", "và nữa", true, null, 0]);
    await p.click(".ib-dr-redo");
    eq(p.sent("POST", "/ai-reply")[1].form.instruction, "báo còn 3 <b>");
  },
  async "§5 L3-2 other chats: job locks their A.I. button, no error line there, order cleared in its own box"() {
    let g = gate(); const p = await start();
    p.answers["POST /ai-reply"] = async () => { await g.wait; return p.reply(500, { ok: false, error: "hết hạn" }); };
    await p.type(box(p), "lệnh"); await p.click(".hthu-hoi"); await p.click(row(p, 2));
    ok(p.$(".hthu-hoi").disabled && !p.$(".hthu-aiw"));
    g.go(); await settle();
    eq([note(p), p.$(".hthu-hoi").disabled], [undefined, false]);
    await p.click(row(p, 1));
    eq([note(p), box(p).value], ["ht.act_fail(hết hạn)", "lệnh"]);
    g = gate(); p.answers["POST /ai-reply"] = async () => { await g.wait; p.S.chats[0].draft = { text: "N", instruction: "lệnh", ts: 3 }; return { ok: true, text: "N" }; };
    await p.click(".hthu-hoi"); await p.click(row(p, 2)); await p.type(box(p), "lệnh"); g.go(); await settle();
    eq(box(p).value, "lệnh"); await p.click(row(p, 1)); eq([box(p).value, nhap(p).value], ["", "N"]);
  },
  async "§5 silent, cut off, and L3-12 the chat deleted meanwhile"() {
    const p = await start();
    p.answers["POST /ai-reply"] = { ok: true, silent: true }; await p.type(box(p), "lệnh"); await p.click(".hthu-hoi");
    eq([note(p), p.$(".hthu-ghi.err"), box(p).value], ["ib.ai_silent", null, "lệnh"]);
    p.answers["POST /ai-reply"] = () => stream([ev({ type: "stage", stage: "write" })]); await p.click(".hthu-hoi");
    eq(note(p), "ht.act_fail(ib.aiw_lost)");
    const g = gate(); p.answers["POST /ai-reply"] = async () => { await g.wait; return refuse("mất"); };
    await p.click(".hthu-hoi"); await p.I.act.remove(1); const said = p.said.length; g.go(); await settle();
    eq([p.said.length, p.$$(".hthoai-muc").map((r) => r.dataset.id), p.$(".hthu-ghi")], [said, ["2"], null]);
  },
  async "§5 answer now: sent, taught, silent, written but not sent"() {
    const p = await start(); p.S.silence = { reason: "x" }; await news(p);
    const ask = async (a) => { p.answers["POST /ai-reply"] = a; await p.click(".hthu-silent-hoi"); };
    await ask({ ok: true, text: "a" }); eq([p.toast(), p.sent("POST", "/ai-reply")[0].form.mode], ["ib.t_sent", "send"]);
    await ask({ ok: true, taught: true }); eq(p.toast(), "ib.t_sent_taught");
    await ask({ ok: true, silent: true }); eq(note(p), "ib.ai_silent");
    await ask(() => refuse("chung")); eq(note(p), "ht.act_fail(chung)");
    await ask(() => p.reply(502, { ok: false, text: "Dạ đây", error: "mạng" })); eq([note(p), box(p).value], ["ht.act_send_failed(mạng)", "Dạ đây"]);
    const g = gate(); p.click(".hthu-silent-hoi"); p.answers["POST /ai-reply"] = async () => { await g.wait; }; await settle(); await p.click(".hthu-silent-hoi");
    ok(p.$(".hthu-silent-hoi").disabled && p.$(".hthu-silent-hoi").textContent === "ib.ai_busy"); g.go();
  },
  // ---- §6
  async "§6 public answer to one comment: strip, target sent, words kept, a newer choice kept"() {
    const p = await start({ c: FB }), g = gate();
    p.answers["POST /reply"] = async () => { await g.wait; };
    await p.type(box(p), "dạ"); await p.click('[data-cmt-reply="1"]');
    eq([p.$(".hthoai-binhluan-target b").textContent, p.$(".hthoai-binhluan-tt i").textContent, box(p).getAttribute("placeholder"), p.doc.activeElement === box(p), box(p).value], ["Ba", "“giá sao shop”", "ht.cmt_reply_ph(Ba)", true, "dạ"]);
    await p.click(".hthoai-gui"); await p.click('[data-cmt-reply="2"]'); g.go(); await settle();
    eq([p.sent("POST", "/reply")[0].form, p.$(".hthoai-binhluan-target b").textContent], [{ text: "dạ", reply_to: "1" }, "ht.cmt_someone"]);
    await p.type(box(p), "nữa"); await p.click(".hthoai-gui");
    eq([p.sent("POST", "/reply")[1].form.reply_to, p.$(".hthoai-binhluan-target")], ["2", null]);
    await p.type(box(p), "giữ"); await p.click('[data-cmt-reply="1"]'); await p.click(".hthoai-binhluan-x");
    eq([p.$(".hthoai-binhluan-target"), box(p).value], [null, "giữ"]);
  },
  async "§6 private: existing chat, used up, asking fails"() {
    const p = await start({ c: FB, answers: { "GET /private-chat": { can_send: false } } }), priv = () => p.click('[data-cmt-priv="1"]');
    await priv(); eq([p.toast(), p.sent("GET", "/private-chat")[0].query.comment_id], ["ht.cmt_priv_used", "x1"]);
    p.answers["GET /private-chat"] = () => refuse("đứt"); await priv(); eq(p.toast(), "ht.loi_gui đứt");
    p.answers["GET /private-chat"] = { dm_conversation_id: 2, can_send: false }; await priv(); eq(p.$(".hthoai-dau strong").textContent, "Khách 2");
  },
  async "§6 §13.5 private frame: its own words, back to the comments, news does not move it, sends once then the real chat"() {
    const p = await start({ c: IG, answers: { "GET /private-chat": { can_send: true, name: "Ba <i>" } } });
    await p.type(box(p), "công khai"); await p.click('[data-cmt-priv="1"]');
    eq([p.$(".hthoai-priv-dau strong").textContent, p.$(".hthoai-priv-dau .hthu-kl u").dataset.logo, p.$(".hthoai-the").textContent, p.$(".hthoai-priv-tu i").textContent, p.$(".hthoai-priv-trong > u, .hthoai-priv-trong u").dataset.size, box(p).value, box(p).getAttribute("placeholder"), p.$(".hthu-cong2"), p.$(".hthu-hoi").title], ["Ba <i>", "instagram", "Instagram", "“giá sao shop”", "30", "", "ht.priv_ph", null, "ib.ai_reply: ht.priv_ai_t"]);
    await p.type(box(p), "riêng"); const ta = box(p);
    p.S.msgs[1].push(msg(3)); await news(p);
    ok(box(p) === ta && !p.$('[data-mid="3"]'));
    await p.click(".hthoai-lui");
    eq([box(p).value, !!p.$('[data-mid="3"]'), p.$(".hthoai-bao.thread-on") !== null], ["công khai", true, true]);
    await p.click('[data-cmt-priv="1"]'); eq(box(p).value, "riêng");
    p.answers["POST /private-reply"] = () => refuse("đứt"); await p.click(".hthoai-gui");
    eq([box(p).value, !!p.$(".hthoai-priv-dau")], ["riêng", true]);
    p.answers["POST /private-reply"] = { dm_conversation_id: 2 }; await p.click(".hthoai-gui");
    eq([p.sent("POST", "/private-reply")[1].form, p.$(".hthoai-dau strong").textContent], [{ text: "riêng", comment_id: "x1" }, "Khách 2"]);
  },
  async "§5 §6 the A.I. in the private frame fills that box, not a public draft, even after leaving"() {
    const g = gate(), p = await start({ c: { ...FB, ...D("công khai") }, answers: { "GET /private-chat": { can_send: true, name: "Ba" } } });
    p.answers["POST /ai-reply"] = async () => { await g.wait; return { ok: true, private: true, text: "Chào Ba" }; };
    p.answers["POST /private-reply"] = {};
    await p.click('[data-cmt-priv="1"]'); ok(!nhap(p));
    await p.type(box(p), "mời"); await p.click(".hthu-hoi"); eq(p.sent("POST", "/ai-reply")[0].form.private_to, "x1");
    await p.click(".hthoai-lui"); g.go(); await settle();
    eq([box(p).value, nhap(p).value], ["", "công khai"]);
    await p.click('[data-cmt-priv="1"]'); eq(box(p).value, "Chào Ba");
    await p.click(".hthoai-gui"); ok(!p.$(".hthoai-priv-dau") && nhap(p));
  },
  // ---- §7
  async "§7 one notice at a time, six seconds, undo closes first, own button words, hidden on request"() {
    const p = await start(), seen = [];
    p.I.toast("một"); p.I.toast("hai <b>", () => seen.push(p.toast()));
    eq([p.$$("#ibToast").length, p.toast(), p.$("#ibToast").getAttribute("role")], [1, "hai <b>", "status"]);
    await p.clock.pass(5999); eq(p.toast(), "hai <b>");
    await p.click("#ibToast button"); eq(seen, [""]);
    p.I.toast("ba", { label: "Mở", run() {} }); eq(p.$("#ibToast button").textContent, "Mở");
    await p.clock.pass(6000); eq(p.toast(), "");
    p.I.toast("bốn"); p.I.hideToast(); eq(p.toast(), "");
  },
  async "§7 the line above the box: survives news without touching the box, goes with the chat; the side part may set it"() {
    const p = await start(), ta = box(p);
    ta.focus(); p.I.panel.note("chú ý"); await news(p);
    eq([note(p), p.$(".hthu-ghi.err"), box(p) === ta, p.doc.activeElement === ta], ["chú ý", null, true, true]);
    await p.click(row(p, 2)); await p.click(row(p, 1)); eq(note(p), undefined);
  },
});
