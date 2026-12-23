/* Spec 1 (hop-thu-danh-sach): frame, tabs, list, filters, refresh. "§" is a section of the spec. */
"use strict";
const assert = require("assert");
const { open, shop, run, settle, chat, msg, TAGS, ACCOUNTS, seeAll, gate, range, refuse, ids, row, live, lists, last } = require("./fake_inbox_page.js");
const { deepStrictEqual: eq, ok } = assert;
const same = (a, b) => eq(JSON.parse(JSON.stringify(a)), JSON.parse(JSON.stringify(b)));
const F = (saved) => open({}).I.filters.clean(saved);
const texts = (list) => list.map((x) => x.textContent);

run({
  async "§14 loading the files draws nothing, asks nothing, starts no clock"() {
    const p = open({});
    eq([p.callsAtLoad, p.clock.count(), p.doc.host.children.length], [0, 0, 0]);
  },
  // ---- §3 tabs
  async "§3 frame, tab names, waiting count, hidden zero"() {
    const p = shop({ saved: seeAll, chats: [chat(1, { who: "you" }), chat(2)] });
    await p.render();
    eq(p.$$(".hthoai-the2").map((b) => [b.dataset.t, b.title]), [["inbox", "ib.tab_inbox"], ["bot", "ht.tab_bot"], ["kenh", "ib.tab_kenh"], ["thongke", "ib.tab_stats"]]);
    const n = p.$$(".ht-tabs .hthoai-huy");
    eq([n.length, n[0].textContent, n[0].title, p.$(".hthoai-the2.on").getAttribute("aria-current")], [1, "1", "ib.who_you", "page"]);
    eq(p.$(".hthoai-than").children.map((c) => c.className), ["hthoai-listcol", "hthoai-luong", "hthoai-tin2"]);
  },
  async "§3 missing part, throwing part, leaving a tab, old code, unknown code"() {
    const p = shop({ saved: seeAll }), seen = [], go = async (t) => { p.win.NaotaConversations.chonTab(t); await settle(); };
    await p.render();
    await go("chatbot");
    ok(p.$(".ht-tab-bot .ht-bot-ds").textContent.startsWith("cs.mod_not_ready"));
    p.win.NaotaChannelDeskHost = { open(h, tools) { seen.push("open"); h.textContent = "desk"; ok(tools.api); }, close: () => seen.push("close"), sync() {}, count: (a) => a.length };
    p.win.NaotaShopStatsTab = { render() { throw new Error("<b>vỡ"); }, leave: () => seen.push("leave") };
    await go("kenh"); await go("lạ");
    eq([p.$(".hthoai-the2.on").dataset.t, p.$('.hthoai-the2[data-t="kenh"] .hthoai-huy').textContent], ["kenh", "4"]);
    await go("thongke");
    eq(p.$(".ht-tab-body b").textContent, "<b>vỡ");
    await go("inbox");
    eq(seen, ["open", "close", "leave"]);
  },
  async "§3 language change renames tabs, keeps focus and the open tab"() {
    const p = shop({ saved: seeAll });
    await p.render();
    const b = p.$('[data-t="bot"]'), rowEl = row(p, 1);
    b.focus();
    p.I.use({ t: (k) => "New " + k });
    p.win.dispatchEvent({ type: "naota:i18n" });
    eq([b.title, p.doc.activeElement === b, row(p, 1) === rowEl], ["New ht.tab_bot", true, true]);
  },
  async "§3 L3-8 opening twice keeps one pulse; leaving stops it and closes the menu"() {
    const p = shop({ saved: seeAll });
    await p.render();
    await p.render();
    eq(p.clock.count(), 1);
    await p.click(row(p, 1).querySelector(".hthoai-rmore"));
    p.doc.host.textContent = "";
    await p.clock.pass(3500);
    eq([p.clock.count(), p.$("#htRowMenu")], [0, null]);
  },
  // ---- §4 who
  async "§4 §15.1 first time opens on waiting for you"() {
    const p = shop({ chats: [chat(1, { who: "you" })] });
    await p.render();
    eq([last(p).who, p.$(".ib-who-t").textContent, p.$(".hthu-whobtn .hthu-qn.you").textContent], ["you", "ib.wq_you", "1"]);
    ok(p.$(".hthu-whobtn.w-you"));
  },
  async "§4 who menu: order, all counts watched-only chats, choosing, arrows, Escape"() {
    const p = shop({ chats: [chat(1, { who: "you" }), chat(2), chat(3, { who: "log" })] });
    await p.render();
    await p.click(".hthu-whobtn");
    eq(p.$$(".hthu-wm-o5").map((b) => [b.dataset.who, b.querySelector(".hthu-qn").textContent]), [["you", "1"], ["ai", "1"], ["owner", "0"], ["", "3"]]);
    eq([p.doc.activeElement.dataset.who, p.$(".hthu-whobtn").getAttribute("aria-expanded")], ["you", "true"]);
    await p.key(null, "ArrowUp");
    ok(p.doc.activeElement.classList.contains("all"));
    await p.key(null, "Escape");
    ok(p.$(".hthu-wm").hidden && p.doc.activeElement === p.$(".hthu-whobtn"));
    await p.click(".hthu-whobtn");
    await p.click(".hthu-wm-o5.all");
    eq([last(p).who, ids(p).length, JSON.parse(p.store.get("naota.inbox.filters")).who], [undefined, 3, ""]);
  },
  async "§4 one panel at a time; outside click closes; a refresh never redraws it"() {
    const p = shop({ saved: seeAll });
    await p.render();
    await p.click(".hthu-whobtn");
    await p.click(".hthu-picker");
    ok(p.$(".hthu-wm").hidden && !p.$(".hthu-pk").hidden && p.doc.activeElement.classList.contains("hthu-pk-q"));
    const html = p.$(".hthu-pk").innerHTML;
    p.S.chats.push(chat(9, { who: "you" }));
    live(p, { all: true }); await p.clock.pass(1500);
    eq([p.$(".hthu-pk").innerHTML, ids(p).length], [html, 3]);
    await p.click(".hthoai-tde");
    ok(p.$(".hthu-pk").hidden);
  },
  // ---- §4 channels
  async "§4 channel picker: ticks, a group tick covers accounts the search hides, names, titles"() {
    const p = shop({ saved: seeAll });
    await p.render();
    const name = () => [p.$(".hthu-pk-tt b").textContent, p.$(".hthu-picker").title], accs = () => p.$$(".ib-pk-acc").map((x) => x.dataset.k);
    eq([name(), p.$$(".hthu-stack u").map((u) => u.dataset.logo)], [["ib.pk_all", "ib.pk_all: ib.pk_merge(3)"], ["zalo_personal", "messenger"]]);
    await p.click(".hthu-picker");
    eq(accs(), ["zalo:1", "zalo:2", "fb:3"]);
    await p.type(".hthu-pk-q", "nick b");
    eq([accs().length, p.$(".hthu-pk-q").value, p.$(".hthu-pk-gn").textContent], [1, "nick b", "1"]);
    await p.tick(p.$('.ib-pk-ch[data-ch="zalo_personal"]'), true);
    eq([last(p).account_ids, name(), p.$(".ib-pk-done").textContent], ["zalo:1,zalo:2", ["ib.pk_n(2)", "ib.pk_n(2): Nick A, Nick B"], "ib.pk_done (2)"]);
    await p.type(".hthu-pk-q", "LAN");
    eq(accs(), ["zalo:1"]);
    await p.tick(p.$(".ib-pk-acc"), false);
    const group = p.$(".ib-pk-ch");
    eq([last(p).account_ids, group.checked, group.indeterminate, name()[1]], ["zalo:2", false, true, "Nick B: Zalo"]);
    await p.tick(p.$(".ib-pk-all"), true);
    eq([last(p).account_ids, p.$$(".hthu-fchip").length], [undefined, 0]);
    await p.click(".ib-pk-done");
    await p.click(".hthu-picker");
    eq(p.$(".hthu-pk-q").value, "");
    await p.click(".ib-pk-manage");
    eq(p.$(".hthoai-the2.on").dataset.t, "kenh");
  },
  async "§5 the row title drops the account name when exactly one is picked"() {
    const p = shop({ saved: { "naota.inbox.filters": '{"who":"","accs":["zalo:1"]}' } });
    await p.render();
    eq(row(p, 1).title, "ib.who_ai: ib.wc_ai");
  },
  // ---- §4 filters
  async "§4 filter panel: every category in order, counts, options, calendar"() {
    let cal = null;
    const dates = { open: (b, v, done) => { cal = done; }, close() {}, owns: (x) => x.id === "cal", presets: () => [{ code: "today", label: "Hôm nay" }, { code: "d7", label: "7 ngày" }], label: (w) => w.from + ".." + w.to, range: (w) => (w.from ? w : { from: "2026-12-23", to: "2026-12-23" }), valid: () => true };
    const p = shop({ saved: seeAll, ports: { dates } }), words = () => texts(p.$$(".hthu-fm-o5")), pick = (v) => p.tick(p.$(`.hthu-fm-o5 input[value="${v}"]`), true);
    await p.render();
    await p.click(".hthu-fbtn");
    eq(p.$$(".hthu-fm-loai").map((b) => b.dataset.cat), ["time", "tagsAny", "tagsNone", "type", "bot", "status", "last", "contact"]);
    eq([p.doc.activeElement.dataset.cat, words()], ["time", ["nperiod.all", "Hôm nay", "7 ngày"]]);
    await pick("today");
    eq([last(p).from, last(p).to], ["2026-12-23", "2026-12-23"]);
    await p.click(".hthu-fm-cal");
    const inCal = p.doc.createElement("div"); inCal.id = "cal"; p.doc.body.appendChild(inCal);
    await p.click(inCal); await p.key(inCal, "Escape");
    ok(!p.$(".hthu-fm").hidden);
    cal({ from: "2026-12-05", to: "2026-12-01" }); await settle();
    eq([last(p).from, p.$(".hthu-fm-cal.on span").textContent, p.$(".hthu-fchip span").textContent], ["2026-12-01", "2026-12-01..2026-12-05", "ib.fc_time(2026-12-01..2026-12-05)"]);
    await p.click('[data-cat="tagsAny"]');
    eq(p.$$(".hthu-fm-o5 .hthoai-nhan").map((x) => x.dataset.c), ["red", "gray", "blue"]);
    await pick("1"); await pick("3");
    eq([last(p).tags_any, p.$(".hthu-fbtn-so").textContent, p.$('[data-cat="tagsAny"] .hthu-fm-so').textContent], ["1,3", "3", "2"]);
    await p.click('[data-cat="type"]');
    eq(words(), ["ht.f_type_all", "ht.f_type_group(1)", "ht.f_type_private(4)"]);
    await p.click('[data-cat="bot"]');
    eq(words(), ["ht.f_bot_all(2)", "Lan (3)", "Mai (1)", "ht.f_bot_none(2)"]);
    await p.click('[data-cat="status"]');
    eq(words(), ["ht.f_st_all", "ht.f_st_unread(3)", "ht.f_st_wait(2)", "ht.f_st_hidden(1)"]);
    await pick("waiting");
    eq([last(p).status, last(p).sort], ["need_reply", "waiting"]);
    await p.click('[data-cat="last"]');
    eq(words(), ["ib.f_last_any", "ib.f_last_customer", "ib.f_last_ai", "ib.f_last_you"]);
    await p.click('[data-cat="contact"]');
    eq(words(), ["ht.f_st_contact(5)", "ib.f_pinned"]);
    await p.click(".ib-fm-clear");
    eq([Object.keys(last(p)).sort().join(), p.$(".hthu-fbtn-so").hidden], ["brain,channels,limit", true]);
  },
  async "§4 chips say every filter and take one value off"() {
    const saved = { who: "", channel: "messenger", tagsAny: ["1", "77"], tagsNone: ["2"], type: "group", bot: "-", status: "unread", lastBy: "human", contact: "1", pinned: "1" };
    const p = shop({ saved: { "naota.inbox.filters": JSON.stringify(saved) } });
    await p.render();
    eq(texts(p.$$(".hthu-fchip span")), ["Messenger", "ib.fc_tag(VIP)", "ib.fc_tag(#77)", "ib.fc_notag(Sỉ)", "ib.fc_group", "ib.fc_nobot", "ib.fc_st_unread", "ib.fc_last_human", "ib.fc_contact", "ib.fc_pinned"]);
    await p.click('.hthu-fchip button[data-v="77"]');
    const q = last(p);
    eq([q.tags_any, q.bot_id, q.chat_type, q.channel, q.has_contact, q.last_by, q.pinned, q.tags_none, q.status], ["1", "-", "group", "messenger", "1", "human", "1", "2", "unread"]);
  },
  async "§4 §15.3 phone numbers: complete ones only, every sentence"() {
    const p = shop({ saved: seeAll }), { phoneIn, phoneLines } = p.I.filters;
    eq(["0912.345.678", "+84 912 345 678", "(09) 1234-5678", "091234567", "0212345678", "09123456789", "84312345678"].map(phoneIn), ["0912345678", "0912345678", "0912345678", "", "", "", "0312345678"]);
    const say = (...results) => [...phoneLines("09", { results })];
    eq([...phoneLines("09", null)], ["ht.sdt_dang_tim(09)"]);
    eq([say({ uid: "1", name: "An", account_label: "A" }), say({ uid: "1", name: "", account_label: "A", has_chat: true, shown: false }), say({ uid: "1", has_chat: true, shown: true }), say({ error: "hết phiên", account_label: "A" }), say(), say({ uid: "" })],
      [["ht.sdt_chua_chat(09,An,A)"], ["ht.sdt_bi_loc(09,ht.sdt_nguoi,A)"], [], ["ht.sdt_loi(A,hết phiên)"], [], ["ht.sdt_khong_co(09)"]]);
    p.answers["GET /conversations"] = () => ({ items: [], total: 0, phone_lookup: { phone: "0912345678", results: [{ uid: "1", name: "An", account_label: "A" }] } });
    await p.render();
    await p.type(".hthoai-tim", "0912.345.678");
    eq(p.$(".hthoai-sdt").textContent, "ht.sdt_dang_tim(0912345678)");
    await p.clock.pass(300);
    eq(p.$(".hthoai-sdt").textContent, "ht.sdt_chua_chat(0912345678,An,A)");
    await p.type(".hthoai-tim", "an");
    ok(p.$(".hthoai-sdt").hidden);
  },
  // ---- §5 rows
  async "§5 every mark of a row"() {
    const big = chat(1, { title: "", customer_name: "an <b>", who: "you", who_code: "pending", ai_pending: 0, unread_count: 2, pinned: true, hidden: true, contact: "a@b.vn", last_sender_type: "ai", last_message: "[Ảnh đã tải về: /data/inbox/a1.jpg] còn không", tags: [...TAGS, { id: 4, name: "D" }] });
    const p = shop({ saved: { "naota.inbox.filters": '{"who":"","status":"hidden"}' }, chats: [big, chat(2, { hidden: true, chat_type: "group", contact: "091", last_sender_type: "human" })] });
    await p.render();
    const r = row(p, 1), g = row(p, 2), at = (s) => r.querySelector(s);
    eq([r.className, at("strong").textContent, at(".hthoai-muc-anhdd2").textContent, r.title], ["hthoai-muc w-you unread ghim hid", "an <b>", "A", "Nick A · ib.who_you: ib.wc_pending(1)"]);
    eq([at(".hthoai-muc-duoi small").textContent, at(".hthoai-huy").textContent, at(".hthoai-dem").textContent], ["ib.pre_ai ht.anh: còn không", "2", "sess.msgs(3)"]);
    eq([r.querySelectorAll(".hthoai-nhan").length, at(".hthoai-nhan-them").textContent, at(".hthoai-nhan-them").title], [2, "+2", "Nợ, D"]);
    ok(at('.hthoai-has-contact [data-ic="mail"]') && at(".hthoai-hid-dau2") && at(".ht-item-ava-dot") && at(".hthoai-ghim.on"));
    ok(g.querySelector('.hthoai-muc-anhdd2.g [data-ic="users"]') && g.querySelector('[data-ic="phone"]') && !g.querySelector(".hthoai-ghim"));
    ok(g.querySelector(".hthoai-muc-duoi small").textContent.startsWith("ib.pre_you "));
  },
  async "§5 §9 kinds, logos, reasons; L3-6 broken records still draw"() {
    const p = shop({ saved: seeAll }), { kind, whoSentence, who } = p.I;
    const k = (channel, external_chat_id, chat_type) => { const x = kind({ channel, external_chat_id, chat_type }); return [x.id, x.logo]; };
    eq([k("messenger", "cmt:1"), k("messenger", "igc:1"), k("messenger", "ig:1"), k("messenger", "9"), k("threads"), k("zalo_personal", "1"), k("zalo_personal", "1", "group"), k("telegram")],
      [["fbc", "fbcomment"], ["igc", "igcomment"], ["ig", "instagram"], ["fb", undefined], ["thc", "thcomment"], ["zalo", undefined], ["zaloGroup", undefined], ["other", undefined]]);
    for (const c of ["ai", "bot_off", "bot_off_waiting", "draft_mode", "draft_ready", "no_bot", "no_bot_wanted", "not_allowed", "waiting", "waiting_you", "you"]) eq(whoSentence({ who_code: c }), "ib.wc_" + c);
    eq([whoSentence({ who_code: "pending", ai_pending: 3 }), whoSentence({ who_code: "ai", chat_type: "group", reply_when: "auto" }), whoSentence({ who_code: "zzz" }), who({ who: "zzz" })], ["ib.wc_pending(3)", "ib.wc_ai_group(ib.khi_auto)", "ib.wc_not_allowed", "log"]);
    eq(p.win.NaotaInboxV5.whoSentence, whoSentence);
    p.S.chats = [{ id: 5 }, { id: 6, title: "", metadata: null, who: "lạ", external_chat_id: "u6" }];
    await p.render();
    eq([ids(p), row(p, 6).querySelector("strong").textContent, row(p, 6).className], [[5, 6], "u6", "hthoai-muc w-log"]);
  },
  async "§5 §13 time of today and another day, one formatter for all rows"() {
    const p = open({}), now = p.clock.now() / 1000;
    let built = 0;
    p.win.Intl = { DateTimeFormat: function (...a) { built++; return new Intl.DateTimeFormat(...a); } };
    ok(p.I.time(now).length < p.I.time(now - 86400 * 40).length && p.I.time(0) === "");
    range(1, 200).forEach((i) => p.I.time(now - i));
    eq(built, 2);
  },
  async "§5 clicks: open, unpin, menu; keys on the small buttons; §6 a click repaints no row"() {
    const p = shop({ saved: seeAll, chats: [chat(1, { pinned: true }), chat(2)] });
    await p.render();
    await p.key(row(p, 1).querySelector(".hthoai-ghim"), "Enter");
    eq([p.sent("POST", "/1/pin")[0].form, p.$$(".hthoai-dau").length], [{ pinned: "0" }, 0]);
    await p.key(row(p, 2).querySelector(".hthoai-rmore"), "ArrowDown");
    eq(p.doc.activeElement.dataset.act, "unread");
    await p.key(null, "Escape");
    ok(!p.$("#htRowMenu") && p.doc.activeElement === row(p, 2).querySelector(".hthoai-rmore"));
    await p.key(row(p, 2), "F10", { shiftKey: true });
    ok(p.$("#htRowMenu"));
    const inside = row(p, 2).querySelector("strong");
    await p.click(row(p, 2));
    ok(!p.$("#htRowMenu") && row(p, 2).classList.contains("on") && p.$(".hthoai-bao.thread-on") && row(p, 2).querySelector("strong") === inside);
    row(p, 1).fire("contextmenu"); await settle();
    eq(p.I.menu.openFor(), "1");
  },
  async "§5 long press opens the menu, not the chat"() {
    const p = shop({ saved: seeAll });
    await p.render();
    const r = row(p, 1), down = () => r.fire("pointerdown", { pointerType: "touch", clientX: 0, clientY: 0 });
    down(); r.fire("pointermove", { clientX: 11, clientY: 0 }); await p.clock.pass(600);
    ok(!p.$("#htRowMenu"));
    down(); await p.clock.pass(499);
    ok(!p.$("#htRowMenu"));
    await p.clock.pass(1);
    await p.click(r);
    ok(p.$("#htRowMenu") && !p.$(".hthoai-dau"));
  },
  async "§5 more pages: ahead of the end, not while hidden, button back after a failure, no double row"() {
    const chats = range(1, 130).map((i) => chat(i));
    const p = shop({ saved: seeAll, chats, heights: { "hthoai-muc": 5 } });
    await p.render();
    eq(ids(p).length, 130);                         // 50 rows of 5px cannot scroll in 600px
    const h = shop({ saved: seeAll, chats, heights: { "ht-list": 0 } });
    await h.render();
    eq(ids(h).length, 50);
    const q = shop({ saved: seeAll, chats });
    await q.render();
    ok(ids(q).length === 50 && Number(last(q).limit) >= 40);
    q.answers["GET /conversations"] = () => { throw new Error("x"); };
    await q.click(".ht-more-b");
    eq([q.$(".ht-more-b").disabled, ids(q).length], [false, 50]);
    q.answers["GET /conversations"] = () => ({ items: [50, 51, 52].map((i) => chat(i)) });
    await q.click(".ht-more-b");
    eq([last(q).offset, ids(q).length, new Set(ids(q)).size], ["50", 52, 52]);
  },
  async "§5 the empty list: hidden by who, by filters, nothing yet, no account"() {
    const none = (who_counts) => ({ "GET /conversations": () => ({ items: [], total: 0, who_counts, tags: [], bots: [] }) });
    let p = shop({ answers: none({ you: 0, ai: 3 }) });
    await p.render();
    eq([p.$(".ht-list .hthoai-trong").children[0].dataset.ic, p.$(".ht-list b").textContent], ["circle-check", "ib.empty_you"]);
    await p.click(".ib-see-all");
    eq([last(p).who, p.$(".ht-list b").textContent], [undefined, "ht.chua_co"]);
    p = shop({ saved: { "naota.inbox.filters": '{"who":"","type":"group"}' }, answers: none({ you: 1 }) });
    await p.render();
    eq(p.$(".ht-list b").textContent, "ht.khong_khop");
    await p.click(".ib-empty-clear");
    eq(last(p).chat_type, undefined);
    p = shop({ saved: seeAll, answers: { ...none({}), "GET /channels/accounts": { accounts: [], channels: [] } } });
    await p.render();
    ok(p.$(".ht-list b .i-btn") && p.$(".ht-list .i-block").textContent === "ht.chua_co_goi_y");
    await p.click(".ht-mo-kenh");
    eq(p.$(".hthoai-the2.on").dataset.t, "kenh");
  },
  async "§5 column handle and the small card of the folded list"() {
    let h = null;
    const card = [], p = shop({ saved: seeAll, chats: [chat(1, { unread_count: 4 })], ports: { resizer: (o) => { h = o; }, nameCard: { show: (r, c) => card.push(c), hide: () => card.push("hide") } } });
    await p.render();
    eq([h.storageKey, h.cssVar, h.min, h.max, h.keepFree, h.folded, h.label, h.column.className], ["naota_ht_list_w", "--ht-list-w", 260, 560, 420, 72, "ht.resize_list", "hthoai-listcol"]);
    row(p, 1).fire("mouseover");
    h.onFold(true);
    ok(!card.length && p.$(".hthoai-bao.hthoai-nho"));
    row(p, 1).fire("mouseover");
    eq([card[0].initial, card[0].name, card[0].last, card[0].unread], ["K", "Khách 1", "chào 1", "ht.chua_doc_title(4)"]);
    h.onFold(false);
    eq(card[1], "hide");
  },
  async "§3 the filter button sits inside the search frame, after the box"() {
    const p = shop({ saved: seeAll });
    await p.render();
    eq(p.$(".hthu-srow").children.map((x) => x.className), ["hthu-swrap"]);
    eq(p.$(".hthu-swrap").children.map((x) => x.className || x.dataset.ic), ["search", "hthoai-tim", "hthu-fbtn"]);
  },
  async "§4 only the button outside marks the number of who waits; the menu has plain ones"() {
    const p = shop({ saved: {}, chats: [chat(1, { who: "you" })] });
    await p.render();
    await p.click(".hthu-whobtn");
    eq([p.$(".hthu-whobtn .hthu-qn").className, p.$$(".hthu-wm .hthu-qn").map((x) => x.className)], ["hthu-qn you", ["hthu-qn", "hthu-qn", "hthu-qn", "hthu-qn"]]);
  },
  async "§4 a phone number: no account to ask says nothing, nobody has it says so"() {
    for (const [phone_lookup, words] of [[undefined, ""], [{ phone: "0912345678", results: [] }, ""], [{ results: [{ account_label: "A", uid: "" }] }, "ht.sdt_khong_co(0912345678)"]]) {
      const p = shop({ saved: seeAll, extra: phone_lookup ? { phone_lookup } : {} });
      await p.render();
      await p.type(".hthoai-tim", "0912345678"); await p.clock.pass(300);
      eq([p.$(".hthoai-sdt").textContent, p.$(".hthoai-sdt").hidden], [words, !words]);
    }
  },
  async "§5 empty while no account records: the way to connect stays while searching or picking a channel, not under panel filters"() {
    const answers = { "GET /conversations": { items: [], total: 0, who_counts: {}, tags: [], bots: [] }, "GET /channels/accounts": { ...ACCOUNTS, accounts: ACCOUNTS.accounts.map((a) => ({ ...a, ghi: 0 })) } };
    const face = async (f, q) => {
      const p = shop({ saved: { "naota.inbox.filters": JSON.stringify({ who: "", ...f }) }, answers });
      await p.render();
      if (q) { await p.type(".hthoai-tim", q); await p.clock.pass(300); }
      const has = (s) => !!p.$(".ht-list " + s);
      return [p.$(".ht-list b").textContent, has("b .i-btn"), has(".i-block"), has(".ht-mo-kenh"), has(".ib-empty-clear")];
    };
    eq(await face({}), ["ht.chua_co", true, true, true, false]);
    for (const [f, q] of [[{}, "an"], [{ accs: ["zalo:1"] }], [{ channel: "messenger" }]]) eq(await face(f, q), ["ht.khong_khop", true, true, true, false]);
    eq(await face({ type: "group" }, "an"), ["ht.khong_khop", false, false, false, true]);
  },
  // ---- §6 refreshing
  async "§6 live news at once, then never closer than 1.5s; other tab, dialog, hidden browser hold it back"() {
    const p = shop({ saved: seeAll });
    await p.render();
    const start = lists(p).length, n = () => lists(p).length - start;
    live(p, { ids: [2] }); await p.clock.pass(0);
    eq(n(), 1);
    range(1, 9).forEach(() => live(p, { ids: [2] }));
    await p.clock.pass(1499);
    eq(n(), 1);
    await p.clock.pass(1);
    eq([n(), last(p).channels], [2, "0"]);
    const box = p.doc.createElement("div"); box.className = "hthoai-hop2"; p.doc.body.appendChild(box);
    live(p, { ids: [1] }); await p.clock.pass(3000);
    eq(n(), 2);
    box.remove(); await p.clock.pass(3500);
    eq(n(), 3);
    p.win.NaotaConversations.chonTab("bot"); live(p, { ids: [1] }); await p.clock.pass(9000);
    eq(n(), 3);
    p.win.NaotaConversations.chonTab("inbox"); await p.clock.pass(0);
    eq(n(), 4);
    p.doc.hidden = true; live(p, { all: true }); await p.clock.pass(9000);
    eq(n(), 4);
    p.doc.hidden = false; p.doc.dispatchEvent({ type: "visibilitychange" }); await p.clock.pass(0);
    eq(n(), 5);
  },
  async "§6 line up: again within a minute; line down: within 5s; channels tab reloads accounts"() {
    const p = shop({ saved: seeAll }), accs = () => p.sent("GET", "/channels/accounts").length;
    await p.render();
    let n = lists(p).length;
    await p.clock.pass(50000);
    eq(lists(p).length, n);
    await p.clock.pass(10000);
    eq(lists(p).length, n + 1);
    p.live = false; n = lists(p).length;
    await p.clock.pass(5000);
    ok(lists(p).length > n);
    p.win.NaotaConversations.chonTab("kenh"); await settle();
    n = accs();
    await p.clock.pass(5000);
    ok(accs() > n);
  },
  async "§6 a hung turn frees the next after 30s"() {
    const p = shop({ saved: seeAll }), was = p.answers["GET /conversations"];
    await p.render();
    p.answers["GET /conversations"] = () => new Promise(() => {});
    live(p, { ids: [1] }); await p.clock.pass(100);
    p.answers["GET /conversations"] = was;
    p.S.chats.push(chat(3));
    live(p, { ids: [1] }); await p.clock.pass(29000);
    eq(ids(p).length, 2);
    await p.clock.pass(3000);
    eq(ids(p).length, 3);
  },
  async "§6 a quiet refresh: nothing redrawn, focus and scroll kept, only the changed row touched"() {
    const p = shop({ saved: seeAll, chats: range(1, 200).map((i) => chat(i)) });
    await p.render();
    for (let i = 0; i < 3; i++) await p.click(".ht-more-b");
    const list = p.$(".ht-list"), dots = row(p, 60).querySelector(".hthoai-rmore"), top = () => row(p, 60).getBoundingClientRect().top;
    dots.focus(); list.scrollTop = 3000;
    const was = top();
    p.stats.changes = 0;
    live(p, { all: true }); await p.clock.pass(0);
    eq([p.stats.changes, last(p).limit], [0, "200"]);
    const r7 = row(p, 7);
    p.S.chats = [{ ...p.S.chats[6], last_message: "mới", last_message_at: 1782199999 }, ...p.S.chats.filter((c) => c.id !== 7)];
    live(p, { ids: [7] }); await p.clock.pass(1500);
    eq([ids(p)[0], row(p, 7) === r7, p.doc.activeElement === dots, top()], [7, true, true, was]);
    p.answers["GET /conversations"] = () => { throw new Error("mạng"); };
    live(p, { all: true }); await p.clock.pass(1500);
    eq([ids(p).length, p.said], [200, []]);
  },
  async "§6 the deep part survives a refresh; a new chat on top makes no double row"() {
    const p = shop({ saved: seeAll, chats: range(1, 260).map((i) => chat(i)) });
    await p.render();
    while (p.$(".ht-more-b")) await p.click(".ht-more-b");
    eq(ids(p).length, 260);
    p.S.chats = [chat(999, { last_message_at: 1782199999 }), ...p.S.chats.filter((c) => c.id !== 5)];
    live(p, { all: true }); await p.clock.pass(0);
    const now = ids(p);
    eq([now.length, new Set(now).size, now[0], now.includes(5), now.includes(200), now.includes(260)], [260, 260, 999, false, true, true]);
  },
  async "§6 §15.5 an old answer never lands on a new choice; L3-4 the last click wins"() {
    const p = shop({ saved: seeAll }), slow = gate(), was = p.answers["GET /conversations"];
    await p.render();
    p.answers["GET /conversations"] = async (q) => { if (q.q !== "an") return was(q); await slow.wait; return { items: [chat(77)], total: 1 }; };
    await p.type(".hthoai-tim", "an"); await p.clock.pass(300);
    await p.type(".hthoai-tim", ""); await p.clock.pass(300);
    slow.go(); await settle();
    eq(ids(p), [1, 2]);
    await p.click(".hthu-fbtn"); await p.click('[data-cat="type"]');
    p.tick(p.$('input[value="group"]'), true); p.tick(p.$('input[value="private"]'), true); await settle();
    eq([last(p).chat_type, p.I.list.filters().type], ["private", "private"]);
  },
  async "§6 §9 a failure is told in the server's words or ours, never the browser's"() {
    const p = shop({ saved: seeAll, answers: { "GET /conversations": () => refuse("hỏng <i>") } }), words = () => p.$(".ht-list").textContent;
    await p.render();
    eq(words(), "ht.loi_taihỏng <i>");
    p.answers["GET /conversations"] = () => refuse("", 500);
    p.I.list.choose(); await settle();
    ok(words().endsWith("cb.loi_ma(500)"));
    p.answers["GET /conversations"] = () => { throw new TypeError("Failed to fetch"); };
    p.I.list.choose(); await settle();
    ok(words().endsWith("cb.net_down"));
  },
  async "§6 asks before accounts are known, draws after; ticks of dead accounts do not empty the inbox"() {
    const slow = gate(), p = shop({ saved: { "naota.inbox.filters": '{"who":"","accs":["zalo:gone"]}' }, answers: { "GET /channels/accounts": async () => { await slow.wait; return ACCOUNTS; } } });
    await p.render();
    eq([lists(p).length, last(p).account_ids, ids(p)], [1, "zalo:gone", []]);
    slow.go(); await settle();
    eq([last(p).account_ids, ids(p), JSON.parse(p.store.get("naota.inbox.filters")).accs], [undefined, [1, 2], ["zalo:gone"]]);
  },
  async "L3-9 another brain: old answers dropped, the next question carries it; §9 all brains"() {
    const p = shop({ saved: seeAll }), slow = gate(), was = p.answers["GET /conversations"];
    await p.render();
    p.answers["GET /conversations"] = async (q) => { if (q.brain !== "b1") return was(q); await slow.wait; return { items: [chat(77)], total: 1 }; };
    live(p, { all: true }); await p.clock.pass(0);
    p.brain = "b2"; slow.go(); await settle();
    ok(!ids(p).includes(77));
    live(p, { all: true }); await p.clock.pass(1500);
    eq([last(p).brain, p.sent("GET", "/channels/accounts").pop().query.brain], ["b2", "b2"]);
    await p.I.page.tools.setAllBrains(true); await settle();
    eq([last(p).brain, p.sent("GET", "/channels/accounts").pop().query.tat_ca], [undefined, "1"]);
  },
  async "L3-1 leaving and coming back keeps search, filters and the open chat"() {
    const p = shop({ saved: seeAll, msgs: { 1: [msg(1)] } }), N = p.win.NaotaConversations;
    await p.render();
    await p.type(".hthoai-tim", "chào"); await p.clock.pass(300);
    await p.click(row(p, 1));
    N.chonTab("bot"); N.chonTab("inbox"); await settle();
    eq([p.$(".hthoai-tim").value, p.$(".hthoai-dau strong").textContent, row(p, 1).classList.contains("on")], ["chào", "Khách 1", true]);
    await p.render();
    eq([p.$(".hthoai-tim").value, last(p).q, p.$(".hthoai-dau strong").textContent], ["chào", "chào", "Khách 1"]);
  },
  // ---- §9 stored filters
  async "§9 §15.2 filters written by older versions"() {
    same([{ status: "need_reply" }, { status: "human" }, { status: "contact" }, { tag: "5" }, { status: "need_reply", who: "" }, null].map(F).map((f) => [f.who, f.status, f.contact, f.tagsAny]),
      [["you", "", "", []], ["owner", "", "", []], ["you", "", "1", []], ["you", "", "", ["5"]], ["", "", "", []], ["you", "", "", []]]);
  },
  async "§9 a bad value goes alone, a good one stays; blocked storage still works"() {
    const accs = range(1, 200).map((i) => "zalo:" + i), tags = range(1, 50).map(String);
    const f = F({ who: "boss", type: "group", status: 5, bot: { a: 1 }, channel: "a b", contact: 1, pinned: "yes", lastBy: "ai", accs: [...accs, 'x"y', null, "a_b.c:d@e+f-g"], tagsAny: [...tags, "x"], tagsNone: "7", when: { from: "2026-02-30", to: "2026-03-01" } });
    same([f.who, f.type, f.status, f.bot, f.channel, f.contact, f.pinned, f.lastBy, f.accs.length, f.tagsAny.length, f.tagsNone, f.when], ["you", "group", "", "", "", "1", "", "ai", 201, 50, [], null]);
    same([F({ when: { from: "2026-03-05", to: "2026-03-01" } }).when, F({ when: { preset: "zz" } }).when, F([1]).who], [{ from: "2026-03-01", to: "2026-03-05" }, null, "you"]);
    for (const preset of ["today", "yesterday", "d7", "d30", "d90", "last_month", "week", "month"]) same(F({ when: { preset } }).when, { preset });
    same([F({ status: "waiting" }).status, F({ bot: "-" }).bot, F({ tagsAny: ["1"], tagsNone: ["1", "2"] }).tagsNone], ["waiting", "-", ["2"]]);
    const p = shop({}); p.noStore = true; await p.render();
    eq(last(p).who, "you");
    const q = shop({ saved: { "naota.inbox.filters": "{hỏng" } }); await q.render();
    eq(ids(q).length, 2);
  },
  // ---- §10 doors
  async "§10 §15.6 mo: before the page exists, one filter only, one chat, a tab"() {
    const saved = { "naota.inbox.filters": '{"who":"you","tagsAny":["1"]}' };
    const p = shop({ saved }), N = p.win.NaotaConversations, mo = async (o) => { N.mo(o); await settle(); };
    await mo({ bot_id: 8 });
    eq([p.log.goPage, p.calls.length], [1, 0]);
    await p.render();
    eq([last(p).bot_id, last(p).tags_any, last(p).who], ["8", undefined, undefined]);
    await p.type(".hthoai-tim", "abc"); await p.clock.pass(300);
    await mo({ account_key: "fb:3" });
    eq([last(p).account_ids, last(p).bot_id, last(p).q, p.$(".hthoai-tim").value], ["fb:3", undefined, undefined, ""]);
    await mo({ tab: "kenh" }); await mo({ conv: 2 });
    eq([p.$(".hthoai-the2.on").dataset.t, p.$(".hthoai-dau strong").textContent, last(p).account_ids], ["inbox", "Khách 2", undefined]);
    await mo({ channel: "messenger" });
    eq(last(p).channel, "messenger");
    const q = shop({ saved }); q.win.NaotaConversations.chonTab("thongke", true);
    eq(q.log.goPage, undefined);
    await q.render();
    eq([q.$(".hthoai-the2.on").dataset.t, lists(q).length], ["thongke", 1]);
    const r = shop({ saved: seeAll }); r.win.NaotaConversations.mo({ conv: 2 }); await r.render();
    eq(r.$(".hthoai-dau strong").textContent, "Khách 2");
  },
  async "§10 L3-10 brain names; doors to the side part"() {
    const p = shop({ saved: seeAll }), N = p.win.NaotaConversations, seen = [];
    p.side = { addAccount: (x) => seen.push("add" + x), editAccount: (x) => seen.push("edit" + x), importOld: (x) => seen.push("old" + x) };
    N.themTaiKhoan(1); N.suaKenh(2); N.nhapTinCu(3);
    eq([seen, ["b1", "D:\\nao\\Shop Trà", "/srv/brains/tra/", ""].map(N.tenBrain)], [["add1", "edit2", "old3"], ["Shop Hoa", "Shop Trà", "tra", ""]]);
  },
  async "§10 the tool box for the desk: names, form, counts, doors, desk told of changes"() {
    const p = shop({ saved: seeAll }), events = [];
    p.doc.addEventListener("naota:chatbot-open", (e) => events.push(e.detail.bot_id));
    p.win.NaotaChannelDeskHost = { open() {}, close() {}, sync: () => events.push("sync"), count: () => 0 };
    await p.render();
    const x = p.I.page.tools;
    for (const n of "api fd esc ic brain brainName toast logo channel channelName avatar accounts youByAcc allBrains setAllBrains reloadAccounts accountCard addAccount openBot openChat goWho".split(" ")) eq([n, typeof x[n]], [n, "function"]);
    same([x.fd({ a: 1, b: null, c: "" }).v, x.esc(`<'">&`), x.youByAcc(), x.channelName("messenger"), x.brainName(), x.accounts().length, x.channel("x")], [{ a: "1", c: "" }, "&lt;&#39;&quot;&gt;&amp;", { "zalo:1": 2 }, "Messenger", "Shop Hoa", 4, null]);
    ok(x.avatar(chat(1), "bà").includes(">B<") && x.logo("a", 9).includes('data-size="9"'));
    x.openBot(7); await settle();
    p.win.NaotaConversations.chonTab("kenh");
    await x.reloadAccounts();
    p.answers["GET /channels/accounts"] = { accounts: [], channels: [] };
    await x.reloadAccounts();
    x.goWho("ai"); await settle();
    eq([events, last(p).who, p.$(".hthoai-the2.on").dataset.t], [[7, "sync"], "ai", "inbox"]);
    p.answers["GET /channels/accounts"] = () => refuse("hỏng");
    await assert.rejects(x.reloadAccounts(), /hỏng/);
  },
  async "§10 reloadAccounts brings the waiting numbers too; their failure keeps the old ones; news on the desk does the same"() {
    let you = 1, bad = false, sync = 0;
    const p = shop({ saved: { "naota.inbox.filters": '{"who":"ai","type":"group"}' } }), x = p.I.page.tools, base = p.answers["GET /conversations"];
    p.answers["GET /conversations"] = (q) => {
      if (bad) return refuse("hỏng");
      return { ...base(q), who_counts: { you: q.who ? 77 : you, ai: 5, you_total: you, you_by_account: { "zalo:1": you } } };
    };
    p.win.NaotaChannelDeskHost = { open() {}, close() {}, sync: () => { sync++; }, count: () => 0 };
    await p.render();
    p.win.NaotaConversations.chonTab("kenh"); await settle();
    const now = () => [x.youByAcc()["zalo:1"], p.$('[data-t="inbox"] .hthoai-huy').textContent];
    eq(now(), [1, "1"]);
    you = 4; await x.reloadAccounts();
    eq([now(), sync, last(p).chat_type, last(p).who, p.I.shop.counts.you], [[4, "4"], 1, undefined, undefined, 77]);
    you = 6; bad = true; await x.reloadAccounts();
    eq(now(), [4, "4"]);
    bad = false; live(p, { ids: [1] }); await p.clock.pass(1500);
    eq([now(), sync], [[6, "6"], 2]);
  },
  async "§10 the owner's tags change: gone ones leave filters and rows, renamed ones follow"() {
    const p = shop({ saved: { "naota.inbox.filters": '{"who":"","tagsAny":["1","2"]}' }, chats: [chat(1, { tags: TAGS.slice(0, 2) })] });
    await p.render();
    p.I.panel.ownerTagsChanged([{ id: 2, name: "Sỉ lớn", color: "pink" }]);
    eq([row(p, 1).querySelectorAll(".hthoai-nhan").map((x) => [x.textContent, x.dataset.c]), texts(p.$$(".hthu-fchip span"))], [[["Sỉ lớn", "pink"]], ["ib.fc_tag(Sỉ lớn)"]]);
    await settle();
    eq(last(p).tags_any, "2");
  },
  async "L3-7 logos learnt late show at the next drawing"() {
    const p = shop({ saved: seeAll });
    await p.render();
    eq(p.log.logos.length, 4);
    p.I.use({ logo: (c) => `<u data-logo="new-${c}"></u>` });
    p.I.list.draw();
    ok(row(p, 1).querySelector('[data-logo="new-zalo_personal"]'));
  },
  async "§13 redrawing 200 unchanged rows builds and changes nothing, and looks grow no faster than rows"() {
    // Counted, not timed: a busy machine must not turn this red.
    const work = async (n) => {
      const p = shop({ saved: seeAll, chats: range(1, n).map((i) => chat(i, { title: "Tên dài ".repeat(15), tags: TAGS })) });
      await p.render();
      while (p.$(".ht-more-b")) await p.click(".ht-more-b");
      eq(ids(p).length, n);
      Object.assign(p.stats, { changes: 0, made: 0, looks: 0 });
      p.I.list.draw();
      return { ...p.stats };
    };
    const half = await work(100), full = await work(200);
    eq([full.changes, full.made], [0, 0]);
    ok(full.looks <= 2 * half.looks, JSON.stringify([half, full]));
  },
});
