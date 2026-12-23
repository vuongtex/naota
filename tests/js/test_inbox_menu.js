/* Spec 1 (hop-thu-danh-sach) §7 and §8: the menu of a chat, and the jobs that ask first. */
"use strict";
const assert = require("assert");
const { shop, run, settle, chat, msg, TAGS, seeAll, gate, refuse, ids, row, live } = require("./fake_inbox_page.js");
const { deepStrictEqual: eq, ok } = assert;
const openMenu = async (p, id) => { await p.click(row(p, id).querySelector(".hthoai-rmore")); return p.$("#htRowMenu"); };
const acts = (p) => p.$$("#htRowMenu [data-act]").map((b) => b.dataset.act);
const act = (p, a) => p.click(`#htRowMenu [data-act="${a}"]`);
const start = async (o = {}) => { const p = shop({ saved: seeAll, ...o }); await p.render(); return p; };
const resize = (p, w) => { p.width = w; p.win.dispatchEvent({ type: "resize" }); };

run({
  async "§7 lines, order and words by kind of chat; §15.4"() {
    const p = await start(), lines = (c) => p.I.act.menuLines(chat(1, c)).filter((x) => x.act).map((x) => x.act).join(" ");
    const sub = (c, a) => p.I.act.menuLines(chat(1, c)).find((x) => x.act === a).sub;
    const three = "mode_ai mode_draft mode_human";
    eq(lines({}), `unread pin tags rename ${three} hide profile block delete`);
    eq(lines({ chat_type: "group" }), `unread pin tags rename ${three} hide block leave delete`);
    eq(lines({ chat_type: "group", metadata: { left: true }, bot_id: null, unread_count: 1, pinned: true, hidden: true, contact: "09" }), "read unpin tags rename copy unhide block delete");
    const fb = (x) => ({ channel: "messenger", external_chat_id: x });
    for (const [c, profile, block, del] of [[fb("1"), 1, "fb", "local"], [fb("ig:1"), 1, "local", "local"], [fb("cmt:1"), 0, "local", "cmt"], [fb("igc:1"), 0, "local", "cmt"], [{ channel: "threads" }, 1, "local", "th"], [{}, 1, "zalo", "zalo"], [{ chat_type: "group" }, 0, "local", "zalo"], [{ channel: "telegram" }, 0, "local", "local"]]) {
      eq([+lines(c).includes("profile"), sub(c, "block"), sub(c, "delete")], [profile, "ht.rm_block_sub_" + block, "ht.rm_delete_sub_" + del]);
    }
    ok(lines({ metadata: { blocked: true } }).includes("unblock"));
    eq([sub({ rename_remote: "alias" }, "rename"), sub({}, "rename"), sub({ tags: TAGS }, "tags")], ["ht.rm_rename_sub_alias(Zalo)", "ht.rm_rename_sub_local(Zalo)", "VIP, Sỉ, Nợ"]);
    eq(p.I.act.menuLines(chat(1, { mode: "lạ" })).find((x) => x.on).act, "mode_ai");
  },
  async "§7 place beside the dots, above when low, 8px from the edge, sheet from 640px down"() {
    const p = await start(), dots = row(p, 1).querySelector(".hthoai-rmore");
    dots.rect_ = { left: 280, right: 300, top: 100, bottom: 120 };
    const m = await openMenu(p, 1);
    eq([m.style.left, m.style.top, m.getAttribute("role"), m.getAttribute("aria-label"), dots.getAttribute("aria-expanded"), row(p, 1).classList.contains("menu-on")], ["100px", "120px", "menu", "ht.rm_menu(Khách 1)", "true", true]);
    dots.rect_ = { left: 50, right: 90, top: 780, bottom: 795 };
    p.$(".ht-list").fire("scroll");
    eq([m.style.left, m.style.top], ["8px", "760px"]);
    resize(p, 640);
    ok(m.classList.contains("ht-rsheet") && m.querySelector(".hthoai-rsheet-dauh b").textContent === "Khách 1" && p.$("#htRowMenuBg").nextSibling === m);
    resize(p, 641);
    ok(!p.$("#htRowMenuBg"));
    resize(p, 640);
    await p.click("#htRowMenuBg");
    ok(!p.$("#htRowMenu") && !p.$("#htRowMenuBg"));
  },
  async "§5 §7 on a phone the click of the lifting finger does nothing, wherever it lands; the next one is ordinary"() {
    const p = await start({ width: 390 }), touch = { pointerType: "touch", clientX: 0, clientY: 0 };
    const line = '#htRowMenu [data-act="unread"]', posts = () => p.calls.filter((c) => c.method === "POST").length;
    const hold = async (told) => {
      row(p, 1).fire("pointerdown", touch);
      if (told) { row(p, 1).fire("contextmenu"); await settle(); } else await p.clock.pass(500);
      row(p, 1).fire("pointerup", touch);
      ok(p.$("#htRowMenu.ht-rsheet") && p.$("#htRowMenuBg"));
    };
    const still = () => eq([p.I.menu.openFor(), posts(), p.$(".hthoai-dau")], ["1", 0, null]);
    for (const told of [false, true]) {
      for (const place of ["#htRowMenuBg", line, '#htRowMenu [data-act="tags"]', '.hthoai-muc[data-id="2"]']) {
        await hold(told);
        await p.click(place);
        still();
        eq(acts(p)[0], "unread");
        await p.click("#htRowMenuBg");
        ok(!p.$("#htRowMenu"), place);
      }
    }
    // No click came with the lifting: the next touch, or a key, is not taken for it.
    await hold();
    p.$("#htRowMenuBg").fire("pointerdown", touch);
    await p.click("#htRowMenuBg");
    ok(!p.$("#htRowMenu"));
    await hold();
    await p.click(line, { detail: 0 });
    eq([p.$("#htRowMenu"), posts()], [null, 1]);
  },
  async "§7 keys go round, the tag branch opens and returns, Tab and dots close"() {
    const p = await start(), on = () => p.doc.activeElement.dataset.act;
    await openMenu(p, 1);
    await p.key(p.$('#htRowMenu [data-act="unread"]'), "Home");
    eq(on(), "unread");
    await p.key(null, "ArrowUp");
    eq(on(), "delete");
    for (let i = 0; i < 3; i++) await p.key(null, "ArrowDown");
    await p.key(null, "ArrowRight");
    eq([on(), acts(p)], ["back", ["back", "tag", "tag", "tag", "tag_new"]]);
    await p.key(null, "ArrowLeft");
    eq(on(), "tags");
    await p.key(null, "Tab");
    ok(!p.$("#htRowMenu"));
    await openMenu(p, 1); await openMenu(p, 1);
    ok(!p.$("#htRowMenu"));
    await openMenu(p, 1); await p.click(".hthoai-tde");
    ok(!p.$("#htRowMenu"));
  },
  async "§7 quick jobs show at once, close when done, tell and undo when refused"() {
    const slow = gate(), p = await start({ answers: { "POST /unread": async () => { await slow.wait; }, "POST /hide": () => refuse("cấm") } });
    await openMenu(p, 1); await act(p, "unread");
    ok(row(p, 1).classList.contains("unread") && p.$("#htRowMenu"));
    p.S.chats[0].unread_count = 1;
    slow.go(); await settle();
    ok(!p.$("#htRowMenu"));
    await openMenu(p, 2); await act(p, "hide");
    eq([p.$(".hthoai-xoa-loi span").textContent, ids(p), row(p, 2).classList.contains("hid")], ["ht.rm_err(cấm)", [1, 2], false]);
    p.answers["POST /hide"] = { ok: true };
    await act(p, "hide");
    eq([ids(p), p.sent("POST", "/2/hide").pop().form], [[1], { hidden: "1" }]);
    const posts = () => p.calls.filter((c) => c.method === "POST").length, n = posts();
    await openMenu(p, 1); await act(p, "mode_ai");
    eq([p.$("#htRowMenu"), posts()], [null, n]);
    await openMenu(p, 1); await act(p, "mode_human");
    eq([p.sent("POST", "/mode")[0].form, p.toast()], [{ mode: "human" }, "ib.t_mode_human(Lan)"]);
  },
  async "§4 §7 a chat hidden during a search stays, with its mark"() {
    const p = await start();
    await p.type(".hthoai-tim", "chào"); await p.clock.pass(300);
    await openMenu(p, 2); await act(p, "hide");
    ok(row(p, 2).classList.contains("hid"));
  },
  async "§7 L3-5 tags: branch stays, fast ticks end right, news moves the row under the menu"() {
    const p = await start(), slow = gate();
    p.answers["POST /tags"] = async (f) => {
      if (f.tag_id === "1") await slow.wait;
      const c = p.S.chats.find((x) => x.id === 2), rest = c.tags.filter((g) => String(g.id) !== f.tag_id);
      c.tags = f.on === "1" ? [...rest, TAGS.find((g) => String(g.id) === f.tag_id)] : rest;
      return { tags: c.tags };
    };
    await openMenu(p, 2); await act(p, "tags");
    p.$('[data-tag="1"]').focus();
    await p.click('[data-tag="1"]'); await p.click('[data-tag="3"]');
    eq([p.sent("POST", "/tags").length, p.$$('#htRowMenu [aria-checked="true"]').length, p.doc.activeElement.dataset.tag], [1, 2, "1"]);
    slow.go(); await settle();
    eq([p.sent("POST", "/tags").map((c) => c.form.tag_id), row(p, 2).querySelectorAll(".hthoai-nhan").map((x) => x.textContent)], [["1", "3"], ["VIP", "Nợ"]]);
    p.S.chats.reverse(); live(p, { all: true }); await p.clock.pass(1500);
    eq([ids(p), p.I.menu.openFor(), acts(p)[0]], [[2, 1], "2", "back"]);
    p.S.chats = [p.S.chats[1]]; live(p, { all: true }); await p.clock.pass(1500);
    ok(!p.$("#htRowMenu"));
  },
  async "§7 copying, by hand when refused; a new tag opens the chat with the tag panel"() {
    const p = shop({ saved: seeAll, chats: [chat(1, { contact: "0912" })] }), seen = [];
    p.side = { renderInfo: () => seen.push("info"), openTags: (o) => seen.push(JSON.stringify(o)), release() {} };
    await p.render();
    await openMenu(p, 1); await act(p, "copy");
    eq([p.log.copied, p.$(".hthoai-xoa-it.done").textContent], ["0912", "ht.rm_copied0912"]);
    await p.clock.pass(1000);
    ok(!p.$("#htRowMenu"));
    p.noClipboard = true;
    await openMenu(p, 1); await act(p, "copy");
    const box = p.$(".hthoai-xoa-chep .hthoai-xoa-copyval");
    eq([box.value, box.selected_, box.getAttribute("aria-label"), box.hasAttribute("readonly")], ["0912", true, "ht.rm_copy_phone", true]);
    await p.key(null, "Escape");
    await openMenu(p, 1); await act(p, "tags"); await act(p, "tag_new");
    eq(seen, ["info", '{"focusNew":true}']);
    await p.click(".hthu-htag-them2");
    eq(seen[2], "{}");
  },
  // ---- §8
  async "§8 blocking asks first, says how far it reached; unblocking follows the server"() {
    const p = await start();
    p.ask = false;
    await openMenu(p, 1); await act(p, "block");
    eq([p.said, p.sent("POST", "/block").length], [["ask ht.block_q_zalo(Khách 1)"], 0]);
    p.ask = true;
    await p.I.act.block(1);
    eq([ids(p), p.I.chat(1).mode, p.I.chat(1).metadata.blocked, p.said.pop()], [[2], "human", true, "tell ht.blocked(Khách 1)"]);
    p.answers["POST /unblock"] = { conversation: { id: 1, mode: "draft", hidden: false } };
    await p.I.act.unblock(1);
    eq([ids(p), p.I.chat(1).mode, p.I.chat(1).metadata.blocked, p.said.pop()], [[1, 2], "draft", false, "ask ht.unblock_q(Khách 1)"]);
    p.answers["POST /block"] = () => refuse("no");
    eq([await p.I.act.block(1), p.said.pop(), ids(p)], [false, "tell ht.rm_err(no)", [1, 2]]);
  },
  async "§8 L3-3 a deleted chat never comes back, a new one does; erase tells the count"() {
    const p = await start({ msgs: { 1: [msg(1)] }, chats: [chat(1), chat(2), chat(3)] }), slow = gate(), was = p.answers["GET /conversations"];
    await p.click(row(p, 1));
    p.answers["GET /conversations"] = async (q) => { const r = was(q); await slow.wait; return r; };
    live(p, { all: true }); await p.clock.pass(0);
    ok(await p.I.act.remove(1));
    eq([ids(p), p.toast(), p.$(".hthoai-dau"), p.said[0]], [[2, 3], "ht.deleted(Khách 1,)", null, "ask ht.del_q_zalo(Khách 1)"]);
    slow.go(); await settle();
    eq(ids(p), [2, 3]);
    p.S.chats.push(chat(10)); live(p, { all: true }); await p.clock.pass(1500);
    eq(ids(p), [2, 3, 10]);
    p.answers["POST /erase-customer"] = { chats: 2 };
    await p.I.act.erase(2);
    eq([p.sent("POST", "/erase-customer")[0].form, p.toast()], [{ confirm: "1" }, "ht.erased(Khách 2,2)"]);
    const q = (channel, external_chat_id = "") => p.I.kind({ channel, external_chat_id }).del;
    eq([q("messenger", "cmt:"), q("messenger", "igc:"), q("threads"), q("messenger"), q("messenger", "ig:"), q("web")], ["fbc", "igc", "thc", "meta", "meta", "local"]);
  },
  async "§8 leaving a group; foot lines carry no menu role; erase only for one person's chat"() {
    const p = await start({ chats: [chat(1, { chat_type: "group" })] }), foot = (c) => String(p.I.panel.footHtml(chat(1, c)));
    ok(!foot({}).includes("role=") && foot({}).includes('data-act="erase"'));
    ok(!foot({ chat_type: "group" }).includes("erase") && !foot({ channel: "threads" }).includes("erase"));
    ok(await p.I.panel.run("leave", 1));
    eq([p.toast(), ids(p)], ["ht.left(Khách 1,)", []]);
  },
  async "§8 rename box: limit, words, results, stays open on failure"() {
    let box = null;
    const p = await start({ chats: [chat(1, { rename_remote: "alias" })], ports: { editLine: (o) => { box = o; } } });
    await openMenu(p, 1); await act(p, "rename");
    eq([box.title, box.value, box.max, box.placeholder, box.note, box.saveLabel], ["ht.rename_t(Khách 1)", "Khách 1", 120, "ht.rename_ph", "ht.rename_hint_alias(Zalo)", "ht.rename_save"]);
    p.answers["POST /rename"] = () => refuse("trùng");
    await assert.rejects(box.save("X"), /trùng/);
    p.answers["POST /rename"] = { conversation: { id: 1, title: "Bà Tư" }, remote: true };
    await box.save("Bà Tư");
    eq([row(p, 1).querySelector("strong").textContent, p.toast()], ["Bà Tư", "ht.renamed_remote(Bà Tư,Zalo)"]);
    p.answers["POST /rename"] = { conversation: { id: 1, title: "B" }, warning: "chỉ đổi ở đây" };
    await box.save("B");
    eq(p.said, ["tell chỉ đổi ở đây"]);
    p.I.hideToast();
    p.answers["POST /rename"] = { unchanged: true };
    await box.save("B");
    eq([p.toast(), p.said.length], ["", 1]);
  },
  async "§8 profile card: loading, shown, https only, failure, closing"() {
    const slow = gate(), p = await start({ answers: { "GET /profile": async () => { await slow.wait; return { name: "An<i>", username: "an", picture: "javascript:x", phone: "09", url: "https://x.vn/a", note: "ghi" }; } } });
    p.I.act.profile(1); await settle();
    ok(p.$(".hthoai-hop2 .hthoai-prof .ic-spin"));
    slow.go(); await settle();
    const text = (s) => p.$(s).textContent;
    eq([text(".hthoai-prof-ten"), text(".hthoai-prof-khong"), p.$(".hthoai-prof-mo").href, text(".hthoai-prof-hang"), text(".hthoai-prof-ghi")], ["An<i>@an", "A", "https://x.vn/a", "09", "ghi"]);
    await p.click(".ht-close");
    ok(!p.$(".hthoai-hop2"));
    p.answers["GET /profile"] = () => refuse("khoá");
    p.I.act.profile(1); await settle();
    eq(text(".hthoai-prof-ghi"), "khoá");
    await p.click(".hthoai-hop2");
    ok(!p.$(".hthoai-hop2"));
  },
  async "L3-2 unpinning from the mark that fails says so and stays"() {
    const p = await start({ chats: [chat(1, { pinned: true })], answers: { "POST /pin": () => refuse("bận") } });
    await p.click(".hthoai-ghim");
    eq([p.toast(), !!p.$(".hthoai-ghim")], ["ht.rm_err(bận)", true]);
  },
});
