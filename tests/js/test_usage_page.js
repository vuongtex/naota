/* Behaviour of the usage page, driven through its frame: what is drawn, what is called, in which order. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..", "..");
const SOURCE = fs.readFileSync(path.join(ROOT, "dashboard", "usage_page.js"), "utf8");
const WORDS = Object.fromEntries(["vi", "en"].map((lang) =>
  [lang, JSON.parse(fs.readFileSync(path.join(ROOT, "dashboard", "i18n", `${lang}.json`), "utf8"))]));

const LONG = "x".repeat(80);
const day = (i, start = "2026-06-01") => new Date(Date.parse(`${start}T00:00:00Z`) + i * 864e5).toISOString().slice(0, 10);
const series = (n, start) => Array.from({ length: n }, (_, i) =>
  ({ day: day(i, start), claude: 10, codex: 5, api: i, total: 15 + i, turns: i }));
const row = (key, tokens, more) => ({ key, tokens, sessions: 2, turns: 3, cost: 0.5, ...more });
const summary = (more) => ({
  kpi: { tokens: 2400000, delta_pct: 12.4, turns: 12345, avg_per_turn: 1500, sessions: 7, avg_per_session: 24000000, cache_hit: 0.641 },
  timeseries: series(10), waste: { requests: 3, cold: { count: 1, tokens: 90000, pct: 38.3 }, model_switch: {}, long: { pct: 5 } },
  by_source: [row("manual", 100), row("naota", 1)], by_activity: [row("chat", 5), row("background", 2)],
  by_provider: [row("claude", 9), row("newcomer", 1)], by_model: [row("anthropic/claude-opus-5", 850), row("gpt-5", 1, { cost: 0 })],
  by_project: [row("shop", 5)], ...more });
const overview = (more) => ({
  cau: "Tháng này <b>", ten_ky: "Tháng Này", engine: { thue_bao: true },
  tien: { that: { usd: 1.5, usd_thang: 1.5, openrouter: { remaining: 7 } }, goi: { gia_thang_usd: 0 } },
  ngan_sach: { co: false, da_tieu: 1.5, tu_phanh: false, dang_phanh: { bat: false } },
  tiet_kiem: { du_du_lieu: true, token: 60000, so_luot: 5, phan_tram: 60, nhan_muc: "Cân bằng", suy_doan: true, tien: { usd: 0.18 } },
  cua_so: { tokens: 5000, dinh: 10000, tran_khai: 0 }, cache: { usd: 45 }, du_bao: { co: true, tokens: 3e6, con_ngay: 20 },
  nhip_engine: [{ provider: "grok-cli", activity: "background", moi_luot: 900, turns: 4, cost_moi_luot: 0.0123 }], bao_cao_tuan: "",
  moc: [{ day: "2026-06-03", loai: "muc", nhan: "Mức <1>" }, { day: "2026-06-03", loai: "model", nhan: "hai" }], ...more });
const hour = (i) => (15 + i) % 24;
const hours = (more) => ({
  gio_24: Array.from({ length: 24 }, (_, i) => ({ gio: hour(i), claude: i === 23 ? 35000 : 0, total: i === 23 ? 35000 : 0, turns: i === 23 ? 3 : 0 })),
  cua_so: Array.from({ length: 24 }, (_, i) => ({ gio: hour(i), tokens: i * 100000 })), moc: { tokens: 2500000, loai: "dinh" },
  nhiet_7: { so_ngay: 5, tb_moi_gio: Array.from({ length: 24 }, (_, i) => (i >= 22 || i === 0 ? 100 : i < 5 ? 0 : 20)) }, ...more });
const levels = (more) => ({
  muc: "balanced", tu_chon: true, danh_sach: [{ id: "off", nhan: "Tắt", mo_ta: "đủ" }, { id: "balanced", nhan: "Cân <bằng>", mo_ta: "vừa" }],
  uoc_tinh: { muc: { off: { token_moi_request: 20000, phan_tram: 0 }, balanced: { token_moi_request: 8000, phan_tram: 60, ap_dung: false } } }, ...more });
const loops = (n) => ({ brains: [{ path: "D:/b", name: "Shop", loops: Array.from({ length: n }, (_, i) =>
  ({ slug: `l${i}`, name: `Loop ${i}`, enabled: i === n - 1, interval_min: 30, mode: "full" })) }] });

/** A browser window as small as the page needs. */
function makeWorld(answers = {}) {
  const calls = [], listeners = {}, gates = {}, state = { lang: "vi" };
  const replies = { "/usage/summary": summary(), "/usage/insights": { items: [] }, "/usage/tong-quan": overview(), "/usage/theo-gio": hours(),
    "/runtime/muc": levels(), "/viec/all": loops(2), "/cache-keepwarm": { enabled: true }, "/usage/refresh": {}, ...answers };
  const style = [];
  const win = {
    ic: (name, { cls }) => `<svg data-ic="${name}" class="${cls}"></svg>`,
    t(key, vars = {}) {
      const words = WORDS[state.lang];
      const text = ("count" in vars && words[`${key}.${vars.count === 1 ? "one" : "other"}`]) || words[key];
      assert.ok(text, `unknown word ${key}`);
      return text.replace(/\{(\w+)\}/g, (all, name) => (name in vars ? vars[name] : assert.fail(`${key} lacks ${name}`)));
    },
    NaotaI18n: { locale: () => (state.lang === "vi" ? "vi-VN" : "en-US") },
    addEventListener: (type, run) => { listeners[type] = run; },
    document: { activeElement: null, head: { appendChild: (node) => style.push(node) }, createElement: () => ({}),
      getElementById: (id) => style.find((node) => node.id === id) || null },
    async fetch(url, options) {
      const place = url.split("?")[0];
      calls.push({ url, place, method: options?.method || "GET", body: options?.body && String(options.body) });
      const answer = replies[place];
      if (gates[place]) await gates[place];
      const value = typeof answer === "function" ? await answer(url, options) : answer;
      if (value instanceof Error) throw value;
      const status = value?.$status || 200;
      return { ok: status < 400, status, json: async () => JSON.parse(JSON.stringify(value)) };
    },
  };
  win.window = win;
  vm.runInNewContext(SOURCE, Object.assign(win, { URLSearchParams, console, Intl }));
  return { win, calls, replies, gates, listeners, state, style, places: () => calls.map((call) => call.place) };
}

function makeRoot() {
  const handlers = {}, drawn = [];
  const root = {
    isConnected: true, drawn, label: {},
    get innerHTML() { return drawn[drawn.length - 1] || ""; },
    set innerHTML(html) { drawn.push(html); },
    addEventListener: (type, run) => { (handlers[type] ||= []).push(run); },
    querySelector: (what) => (what.includes("refresh") ? root.label : null), querySelectorAll: () => [], contains: () => false,
    /** Send an event from the element whose attributes contain all the given pieces. */
    async fire(type, attribute, name, more = {}, ...pieces) {
      const tags = root.innerHTML.match(/<(button|select|input)\b[^>]*>/g) || [];
      const tag = tags.find((text) => [`data-${attribute}="${name}"`, ...pieces].every((piece) => text.includes(piece)));
      assert.ok(tag, `nothing on the page for ${name} ${pieces}`);
      const dataset = Object.fromEntries([...tag.matchAll(/data-(\w+)="([^"]*)"/g)].map(([, key, value]) => [key, value]));
      const target = { dataset, name: /name="([^"]*)"/.exec(tag)?.[1], disabled: / disabled/.test(tag), ...more };
      target.closest = (what) => (what.slice(6, -1) in dataset ? target : null);
      await Promise.all((handlers[type] || []).map((run) => run({ target })));
      return target;
    },
    click: (name, ...pieces) => root.fire("click", "act", name, {}, ...pieces),
    type: (name, value) => root.fire("input", "change", "draft", { value }, `name="${name}"`),
    tick: (name, checked) => root.fire("change", "change", name === "warm" ? "warm" : "draft", { type: "checkbox", checked }, `name="${name}"`),
  };
  return root;
}
const settle = () => new Promise((done) => setTimeout(done, 5));
async function opened(answers) {
  const world = makeWorld(answers), root = makeRoot();
  await world.win.NaotaUsage.render(root);
  return { ...world, root, html: () => root.innerHTML, text: () => plain(root.innerHTML) };
}
const plain = (html) => html.replace(/<[^>]*>/g, " ").replace(/&#(\d+);/g, (_, code) => String.fromCharCode(code)).replace(/\s+/g, " ");
const has = (text, ...pieces) => pieces.forEach((piece) => assert.ok(text.includes(piece), `missing: ${piece}\nin: ${text.slice(0, 6000)}`));
const lacks = (text, ...pieces) => pieces.forEach((piece) => assert.ok(!text.includes(piece), `unwanted: ${piece}`));
const gate = (world, place) => { let open; world.gates[place] = new Promise((done) => { open = done; }); return () => { delete world.gates[place]; open(); }; };
const block = (html, start, end) => html.slice(html.indexOf(start), end ? html.indexOf(end, html.indexOf(start)) : undefined);

/** What the page's own style says for one selector, on a wide screen or added on a phone. */
function styled(world, selector, phone) {
  const [wide, narrow] = world.style[0].textContent.split("@media (max-width:640px){");
  const found = {};
  for (const [, names, body] of (phone ? narrow : wide).matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (!names.split(",").some((name) => name.trim() === selector)) continue;
    for (const part of body.split(";").filter(Boolean)) found[part.slice(0, part.indexOf(":"))] = part.slice(part.indexOf(":") + 1);
  }
  return found;
}
const looks = (world, selector, wanted) => {
  const found = styled(world, selector);
  for (const [name, value] of Object.entries(wanted)) assert.equal(found[name], value, `${selector} ${name}`);
};
const YELLOW = "var(--yellow,#e8b500)";

const tests = {
  async "points 6 7 8: width, section titles, card titles"() {
    const world = await opened();
    looks(world, ".ud-page", { width: "100%", "max-width": "1000px", "box-sizing": "border-box" });
    looks(world, ".ud-page .ud-sec", { "font-family": "inherit", "font-size": "11.5px", "font-weight": "600", "letter-spacing": "1px" });
    looks(world, ".ud-card-top>b:first-child", { "font-weight": "600" });
    assert.equal(world.html().split('<div class="ud-card-top"><b>').length - 1, 3);
  },
  async "point 9: the level line is one run of text between two columns"() {
    const world = await opened(), strip = block(world.html(), "ud-strip-say", '<span class="ud-strip-end');
    has(strip, '</b> <b class="ud-accent">-60%</b> · 8.000 token');
    assert.equal(strip.split("<span").length, 1);
    lacks(JSON.stringify(styled(world, ".ud-strip")), "wrap");
    looks(world, ".ud-strip", { display: "flex", "align-items": "center" });
    looks(world, ".ud-strip-say", { "min-width": "0" });
    looks(world, ".ud-strip-end", { flex: "none", "margin-left": "auto" });
  },
  async "points 10 11: level cards centred, the hint below them"() {
    const world = await opened();
    looks(world, ".ud-level", { "flex-direction": "column", "justify-content": "center" });
    assert.equal(styled(world, ".ud-level-grid")["align-items"], undefined); // the grid stretches them to one height
    looks(world, ".ud-page .thongke-muc3-chua3", { "margin-top": "6px" });
  },
  async "points 12 13: phones keep the sizes of the filters, the button and the number boxes"() {
    const world = await opened();
    looks(world, ".ud-page .ud-filters button", { "font-size": "12.5px", padding: "6px 12px", height: "28px", "min-height": "0" });
    looks(world, ".ud-page .ud-refresh", { "font-size": "13px", padding: "6px 13px", height: "31px", "min-height": "0" });
    looks(world, ".ud-page .ud-field input", { "font-size": "13px" });
    assert.deepEqual([".ud-filters button", ".ud-field input"].map((name) => Object.keys(styled(world, name, true)).length), [0, 0]);
    assert.deepEqual(styled(world, ".ud-refresh", true), { order: "1" });
    assert.equal(styled(world, ".ud-select select", true)["font-size"], "16px");
  },
  async "points 14 15: the guess needs tokens, savings are always priced"() {
    const page = async (more) => (await opened({ "/usage/tong-quan": overview({ tiet_kiem: { du_du_lieu: true, suy_doan: true, so_luot: 5,
      phan_tram: -1, nhan_muc: "Cân bằng", token: 0, tien: { usd: 0 }, ...more } }) }));
    const world = await page();
    lacks(world.text(), "Naota chưa thấy bạn đổi mức lần nào");
    has(world.text(), "Quy theo giá API khoảng $0.00 .");
    has(world.html(), "token không phải gửi, qua 5 lượt của Naota. Chế độ <b>Cân bằng</b> cắt -1% chi phí cố định mỗi lượt.</span>");
    has((await page({ token: 1 })).text(), "Naota chưa thấy bạn đổi mức lần nào");
    lacks((await page({ token: 1, suy_doan: false })).text(), "Naota chưa thấy bạn đổi mức lần nào");
  },
  async "points 16 17 18: marks and charts of the last day"() {
    const world = await opened(), html = world.html();
    looks(world, ".ud-limit em", { color: YELLOW });
    has(styled(world, ".ud-limit")["border-top"], YELLOW);
    const [five, each] = html.split("ud-cells-bars");
    has(five, "ud-axis");
    lacks(each, "ud-axis");
    assert.equal(html.split('class="ud-axis"').length - 1, 1);
    has(five, 'class="ud-frame ud-frame-bare"');
    has(each, '<i style="height:100.00%', 'class="ud-hours ud-hours-bare"><span>15h');
    looks(world, ".ud-frame-bare", { "border-left": "0" });
    looks(world, ".ud-hours-bare", { "margin-left": "0" });
    looks(world, ".ud-card-wide .ud-card-top", { "flex-wrap": "nowrap" });
    looks(world, ".ud-heat-key", { flex: "none" });
  },
  async "points 20 21: legend spaces, advice cards"() {
    const world = await opened({ "/usage/insights": { items: [{ level: "warn", title: "A", detail: "B" }] } });
    has(world.html(), '<span class="ud-legend-marks"><svg data-ic="zap" class="ud-mark"></svg> đổi chế độ · <svg data-ic="brain" class="ud-mark"></svg> đổi model</span>');
    looks(world, ".ud-legend .ud-legend-marks", { display: "block" });
    looks(world, ".ud-legend", { gap: "14px" });
    looks(world, ".ud-page .ud-tip-icon", { color: YELLOW, height: "16px", margin: "2px 0 0" });
    assert.deepEqual(styled(world, ".ud-page .ud-tip-warn .ud-tip-icon"), {});
    looks(world, ".ud-tip", { padding: "11px 13px", "margin-bottom": "9px", border: "1px solid var(--glass-brd)" });
    looks(world, ".ud-tip b", { display: "block", "font-size": "13.5px", "line-height": "1.5" });
    looks(world, ".ud-page .ud-tip p", { "margin-top": "2px", "font-size": "12.5px", "line-height": "1.5" });
    assert.equal(2 * (11 + 1) + 13.5 * 1.5 + 2 + 12.5 * 1.5, 65);
  },
  "loading the file does nothing, one public name"() {
    const { win, calls, style } = makeWorld();
    assert.deepEqual([calls.length, style.length, Object.keys(win.NaotaUsage)], [0, 0, ["render"]]);
    vm.runInNewContext(SOURCE, {}); // no window, no document
  },
  async "P1 waiting frame, everything read at once, scan only after"() {
    const world = makeWorld(), root = makeRoot(), open = gate(world, "/usage/summary");
    const done = world.win.NaotaUsage.render(root);
    has(root.innerHTML, "khungtrang-placeholder", "cho-hinh", 'data-ic="loader"', "Đang dựng chỉ số token...");
    assert.equal(new Set(world.places()).size, 7);
    await settle();
    lacks(world.places().join(), "/usage/refresh");
    open();
    await done;
    assert.deepEqual([world.calls.length, world.calls[7].place, root.drawn.length], [8, "/usage/refresh", 2]);
    has(world.calls[0].url + world.calls.map((call) => call.url).join(), "/usage/summary?period=this_month&provider=&refresh=0");
    await world.win.NaotaUsage.render(makeRoot());
    assert.equal(world.style.length, 1);
  },
  async "P1 news from the scan draws again, only in the same frame"() {
    for (const [found, reads] of [[{ claude_files: 1 }, 2], [{ codex_files: 1 }, 2], [{ api_events: 1 }, 2], [{ quet_lai: true }, 2],
      [{ improvement_events: 4, quet_lai: false }, 1]]) {
      const world = await opened({ "/usage/refresh": found });
      assert.equal(world.places().filter((place) => place === "/usage/summary").length, reads, JSON.stringify(found));
    }
    const world = makeWorld({ "/usage/refresh": { claude_files: 1 } }), root = makeRoot(), open = gate(world, "/usage/refresh");
    const done = world.win.NaotaUsage.render(root);
    await settle();
    root.isConnected = false;
    open();
    await done;
    assert.equal(root.drawn.length, 2);
  },
  async "P2 P3 choices are kept, old numbers first, late answers do not cover"() {
    const world = await opened({ "/usage/summary": (url) => summary({ kpi: { tokens: url.includes("today") ? 1111 : 2222000 } }) });
    has(world.text(), "2.2M");
    lacks(world.html(), "ud-level-grid", "ud-form");
    await world.root.fire("change", "change", "period", { value: "today" });
    has(world.text(), "1.1k");
    const open = gate(world, "/usage/summary"), late = world.root.fire("change", "change", "period", { value: "this_month" });
    has(world.text(), "2.2M");
    delete world.gates["/usage/summary"];
    await world.root.fire("change", "change", "period", { value: "today" });
    open();
    await late;
    has(world.text(), "1.1k");
    has(world.html(), '<option value="today" selected>');
    const again = makeRoot();
    await world.win.NaotaUsage.render(again);
    has(again.innerHTML, '<option value="today" selected>');
    world.replies["/usage/summary"] = new TypeError("Failed to fetch");
    await again.click("refresh");
    has(plain(again.innerHTML), "1.1k");
  },
  async "P4 errors, never zero tokens, retry"() {
    for (const [answer, words] of [[{ $status: 401 }, "Phiên đăng nhập đã hết hạn"], [{ $status: 403 }, "Phiên đăng nhập đã hết hạn"],
      [{ $status: 500 }, "Máy chủ trả lỗi 500."], [new TypeError("Failed to fetch"), "Không tải được số liệu token."],
      [null, "Không tải được số liệu token."]]) {
      const world = await opened({ "/usage/summary": answer });
      has(world.text(), words, "Thử lại");
      has(world.html(), 'data-ic="chart-column"', "khungtrang-placeholder");
      lacks(world.text(), "$0.00", "0 token", "Failed");
      lacks(world.places().join(), "/usage/refresh");
      world.replies["/usage/summary"] = summary();
      await world.root.click("retry");
      has(world.text(), "Tổng token");
    }
  },
  async "side answers may be missing"() {
    const broken = Object.fromEntries(["/usage/insights", "/usage/tong-quan", "/usage/theo-gio", "/runtime/muc", "/viec/all", "/cache-keepwarm",
      "/usage/refresh"].map((place) => [place, new Error("x")]));
    const world = await opened(broken);
    has(world.text(), "Tổng token", "Token theo ngày", "Model ngốn nhất");
    lacks(world.html(), "ud-strip", "ud-hero", "ud-box", "ud-card", "Việc nền đang chạy", "undefined", "NaN");
    const bare = await opened({ ...Object.fromEntries(Object.keys(broken).map((place) => [place, {}])), "/usage/summary": {},
      "/usage/theo-gio": { gio_24: [{}] }, "/runtime/muc": { danh_sach: [{}] }, "/viec/all": { brains: [{ loops: [{}] }] } });
    lacks(bare.html(), "undefined", "NaN", "null");
  },
  async "P5 typed text survives drawing, closing drops it"() {
    const world = await opened({ "/usage/tong-quan": overview({ tien: { goi: { gia_thang_usd: 200 } }, cua_so: { tran_khai: 9 } }) });
    await world.root.click("form");
    has(world.html(), 'name="gia_goi_thang_usd" data-change="draft" data-key="f-gia_goi_thang_usd" placeholder="V&#237; d&#7909; 200" value="200"'
      .replace(/&#\d+;/g, (code) => plain(code)));
    await world.root.type("gia_goi_thang_usd", "");
    await world.root.type("ngan_sach_thang_usd", "30");
    await world.root.tick("tu_phanh", true);
    await world.root.fire("change", "change", "period", { value: "today" });
    const field = (name) => new RegExp(`<input[^>]*name="${name}"[^>]*`).exec(world.html())[0];
    has(field("gia_goi_thang_usd"), 'value=""');
    has(field("ngan_sach_thang_usd"), 'value="30"');
    has(field("tran_5h"), 'value="9"', 'step="1000"', 'min="0"');
    has(field("tu_phanh"), " checked");
    await world.root.click("form");
    await world.root.click("form");
    has(field("gia_goi_thang_usd"), 'value="200"');
    lacks(field("tu_phanh"), " checked");
  },
  async "P6 K1 changing the level: locked, told once, reread"() {
    const world = await opened({ "/runtime/preset": { ok: true, nhan: "Tắt", canh_bao: ["Chú ý A."] } });
    await world.root.click("levels");
    const open = gate(world, "/runtime/preset"), done = world.root.click("level", 'data-value="off"');
    has(block(world.html(), "ud-level-grid", "</button>"), "ud-busy", " disabled");
    open();
    await done;
    assert.equal(world.calls.find((call) => call.place === "/runtime/preset").body, "level=off");
    assert.equal(world.places().filter((place) => place === "/runtime/muc").length, 2);
    has(world.text(), 'Đã chuyển sang mức "Tắt". Có hiệu lực ngay. Chú ý A.');
    has(world.html(), "ud-note-ok");
    assert.ok(world.html().indexOf("ud-note") > world.html().indexOf("ud-level-grid"));
    await world.root.click("levels");
    lacks(world.html(), "ud-note", "ud-busy");
    for (const [answer, words] of [[{ ok: false, error: "kẹt" }, "Đổi mức thất bại: kẹt"], [new TypeError("Failed"), "Đổi mức thất bại."]]) {
      world.replies["/runtime/preset"] = answer;
      await world.root.click("levels");
      await world.root.click("level", 'data-value="off"');
      has(world.text(), words);
      has(world.html(), "ud-note-bad");
      await world.root.click("levels");
    }
  },
  async "P7 refresh button: one scan at a time, always rereads"() {
    const world = await opened();
    const open = gate(world, "/usage/refresh"), first = world.root.click("refresh");
    assert.equal(world.root.label.textContent, "Đang quét...");
    await world.root.click("refresh");
    open();
    await first;
    assert.equal(world.places().filter((place) => place === "/usage/refresh").length, 2);
    assert.equal(world.places().filter((place) => place === "/usage/summary").length, 2);
    has(world.text(), "↻ Làm mới");
    world.replies["/usage/refresh"] = new Error("x");
    await world.root.click("refresh");
    assert.equal(world.places().filter((place) => place === "/usage/summary").length, 3);
    const drawn = world.root.drawn.length; // a quiet scan without news only changes the label
    const quiet = makeWorld(), root = makeRoot(), let_go = gate(quiet, "/usage/refresh"), done = quiet.win.NaotaUsage.render(root);
    await settle();
    assert.equal(root.label.textContent, "Đang quét...");
    let_go();
    await done;
    assert.deepEqual([root.label.textContent, root.drawn.length, drawn > 0], ["↻ Làm mới", 2, true]);
  },
  async "P8 another language"() {
    const world = await opened();
    world.state.lang = "en";
    world.listeners["naota:i18n"]();
    await settle();
    has(world.text(), "All tokens", "12,345", "Tokens per day");
    const before = world.calls.length;
    world.root.isConnected = false;
    world.listeners["naota:i18n"]();
    await settle();
    assert.equal(world.calls.length, before);
  },
  async "P9 everything from outside is escaped"() {
    const evil = '"><img src=x onerror=1>';
    const world = await opened({ "/usage/summary": summary({ by_model: [row(evil, 5)], by_project: [row(evil, 5)], by_provider: [row(evil, 5)] }),
      "/usage/insights": { items: [{ level: "warn", title: evil, detail: evil }] }, "/runtime/preset": { ok: false, error: evil },
      "/runtime/muc": levels({ danh_sach: [{ id: "balanced", nhan: evil, mo_ta: evil }] }),
      "/usage/tong-quan": overview({ cau: evil, ten_ky: evil, tiet_kiem: { du_du_lieu: true, nhan_muc: evil }, moc: [{ day: "2026-06-02", nhan: evil }] }),
      "/viec/all": { brains: [{ path: evil, name: evil, loops: [{ slug: evil, name: evil, enabled: true, mode: evil }] }] } });
    await world.root.click("levels");
    await world.root.click("level");
    lacks(world.html(), "<img", 'onerror=1>"');
  },
  async "K1 strip, levels, measured numbers"() {
    const real = { du_du_lieu: true, tb_cu: 20000, tb_moi: 8000, so_luot_cu: 1, so_luot_moi: 9, phan_tram: 59.6, gio_do: 48, token_tiet_kiem: 60000,
      token_thang: 9e5, tien: { usd_thang: 2.7, gia_1m_usd: 3, nguon_gia: "bang" } };
    const world = await opened({ "/runtime/muc": levels({ do_duoc: real, tu_chon: false, engine: { loai: "Gói thuê bao" } }) });
    has(world.text(), "Chế độ tiết kiệm token: Cân <bằng> -60% · 8.000 token mỗi lượt Đổi");
    await world.root.click("levels");
    has(world.text(), "Thu lại", "-60% token", "không áp cho model đang dùng", "đang dùng", "20k", "8.0k", "60%", "số thật đo trong 48 giờ qua",
      "~$2.70", "900k", "theo giá tham khảo của model đang dùng ($3 cho 1 triệu token vào)", "gói thuê bao", "gia_input_1m", "settings.json");
    has(world.html(), "<b>Tắt</b>", "<b>đo được</b>", "<code>model</code>", 'class="thongke-muc3-chua3"', "chuthich-than", 'data-ic="chevron-up"');
    assert.equal(world.html().split("ud-pill").length - 1, 1);
  },
  async "K2 choices and the company filter"() {
    const world = await opened();
    assert.deepEqual([...block(world.html(), "<select", "</select>").matchAll(/value="(\w+)"/g)].map((found) => found[1]),
      ["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "last_3_months", "this_year"]);
    await world.root.click("filter", 'data-value="codex"');
    has(world.calls.map((call) => call.url).join(), "/usage/summary?period=this_month&provider=codex&refresh=0");
    has(world.html(), 'data-value="codex" data-key="filter-codex" aria-pressed="true" class="ud-on"');
    has(world.text(), "Tất cả Claude Code ChatGPT API");
  },
  async "K3 K4 money box"() {
    const box = async (more) => block((await opened({ "/usage/tong-quan": overview(more) })).html(), "ud-boxes", "Cửa sổ 5 giờ");
    let html = await box();
    has(plain(html), "$1.50", "tháng này, tiền mặt thật (nhánh dùng API key)", "OpenRouter còn $7.00", "Đặt ngân sách");
    has(plain(await box({ ten_ky: "", tien: {} })), "$0.00", "kỳ này, tiền mặt thật, chưa đặt trần tháng");
    const budget = (muc_do, ty_le) => ({ ngan_sach: { co: true, da_tieu: 1234.5, tran: 2000, con: 765.5, ty_le, muc_do, du_bao_vuot: true, dang_phanh: { bat: true } } });
    for (const [level, share, ink, fill, width] of [["ok", 0.5, "--green", "--green", "50.0"], ["sap_het", 0.8, "--accent-ink", "--accent", "80.0"],
      ["het", 3, "--red", "--red", "100.0"]]) {
      html = await box(budget(level, share));
      has(html, `color:var(${ink})`, `width:${width}%;background:var(${fill})`);
      has(plain(html), "$1,235", "trên trần $2,000 tháng này, còn $765.50. Theo nhịp này sẽ vượt trần.", "Đang phanh");
    }
    const world = await opened();
    has(world.text(), "Tháng này <b>", "Naota chưa thấy bạn đổi mức lần nào", "Ghi tiền gói mỗi tháng");
  },
  async "K4 five hour cap and savings"() {
    const text = async (cua_so, more) => {
      const html = (await opened({ "/usage/tong-quan": overview({ cua_so, ...more }) })).html();
      return block(html, "Cửa sổ 5 giờ", "ud-kpis").split("24 giờ qua")[0];
    };
    for (const [tokens, ink] of [[69, "--green"], [70, "--accent-ink"], [90, "--red"]]) {
      const html = await text({ tokens, tran_khai: 100 });
      has(html, `color:var(${ink})`);
      has(plain(html), `${tokens}%`, `${tokens} token trong 5 giờ qua, trên trần bạn khai 100.`);
    }
    has(plain(await text({ tokens: 300, tran_khai: 100 })), "100%");
    let html = await text({ tokens: 9900, dinh: 10000 });
    has(plain(html), "9.9k", "Đây đang là 5 giờ bận nhất", "Ghi trần của gói");
    lacks(html, "--red");
    has(plain(await text({ tokens: 5000, dinh: 10000 })), "Bằng 50% mức cao nhất bạn từng chạm (10k).");
    has(plain(await text({ tokens: 0, dinh: 0 }, { engine: { loai: "API" } })), "Chưa đủ lịch sử", "API key không có trần gói");
    has(plain(await text({}, {})), "60k", "qua 5 lượt của Naota", "Chế độ Cân bằng cắt 60% chi phí", "khoảng $0.18");
    has(plain(await text({}, { tiet_kiem: { khong_do_duoc: true } })), "Đã tiết kiệm - Mỗi đường đang do bạn");
    has(plain(await text({}, { tiet_kiem: {} })), "Đã tiết kiệm - Chưa có lượt nào");
  },
  async "K5 P10 saving the budget"() {
    const world = await opened({ "/usage/ngan-sach": { ok: true, canh_bao: ["Cảnh báo B."] } });
    await world.root.click("form");
    await world.root.type("ngan_sach_thang_usd", "30");
    await world.root.tick("bao_cao_tuan", true);
    const open = gate(world, "/usage/ngan-sach"), done = world.root.click("save");
    has(block(world.html(), 'class="ud-save"', ">"), " disabled");
    open();
    await done;
    assert.equal(world.calls.find((call) => call.place === "/usage/ngan-sach").body,
      "gia_goi_thang_usd=0&ngan_sach_thang_usd=30&tran_5h=0&tu_phanh=0&bao_cao_tuan=auto");
    lacks(world.html(), "ud-form");
    has(world.html(), 'ud-note-plain" role="status">C');
    await world.root.click("form");
    lacks(world.html(), "ud-note");
    await world.root.type("tran_5h", "77");
    for (const [answer, words] of [[{ ok: false, error: "hỏng" }, "Chưa lưu được: hỏng"], [{ $status: 403 }, "Chưa lưu được: máy chủ từ chối"],
      [{ $status: 500, detail: [{}] }, "Chưa lưu được: máy chủ từ chối"], [new TypeError("Failed"), "Chưa lưu được: Không tải được số liệu token."]]) {
      world.replies["/usage/ngan-sach"] = answer;
      await world.root.click("save");
      has(world.text(), words);
      has(world.html(), 'value="77"', "ud-note-bad");
    }
  },
  async "P10 a chosen chat address is not replaced"() {
    const world = await opened({ "/usage/tong-quan": overview({ bao_cao_tuan: "chat-9" }), "/usage/ngan-sach": { ok: true } });
    await world.root.click("form");
    await world.root.click("save");
    has(world.calls.find((call) => call.place === "/usage/ngan-sach").body, "bao_cao_tuan=chat-9");
    await world.root.click("form");
    await world.root.tick("bao_cao_tuan", false);
    await world.root.click("save");
    has(world.calls.filter((call) => call.place === "/usage/ngan-sach")[1].body, "bao_cao_tuan=off");
  },
  async "P11 keeping the cache warm works at once"() {
    const world = await opened({ "/cache-keepwarm": (url, options) => ({ enabled: options ? JSON.parse(options.body).enabled : true }) });
    await world.root.click("form");
    has(/name="warm"[^>]*/.exec(world.html())[0], " checked");
    assert.equal((await world.root.tick("warm", false)).checked, false);
    assert.equal(world.calls[world.calls.length - 1].body, '{"enabled":false}');
    world.replies["/cache-keepwarm"] = { $status: 500 };
    assert.equal((await world.root.tick("warm", true)).checked, false);
  },
  async "K6 the last 24 hours"() {
    const world = await opened(), text = world.text(), html = block(world.html(), "ud-two-cards", "ud-kpis");
    has(text, "2.3M · 92%", "Mốc đã dùng tới 92%", "mức cao nhất từng chạm 2.5M", "Giờ tốn nhất: 14h với 35k token.",
      "Cao điểm 22h-1h. Thưa nhất 1h-5h: giờ hợp để xếp việc nền (tính 5 ngày).", "2.8M 1.4M 0", "15h 21h 3h 9h 14h");
    has(html, "color:var(--red)", 'title="14h&#58; '.replace("&#58;", ":"), "35k token · 3", "ud-heat4", "trung b");
    assert.equal(html.split('class="ud-heat4" title').length - 1, 3);
    assert.equal(html.split('class="ud-heat0" title').length - 1, 4);
    const near = (await opened({ "/usage/theo-gio": hours({ moc: { tokens: 3000000, loai: "tran" } }) }));
    has(near.text(), "trần bạn khai 3.0M", "Đang ở 77% mốc so sánh");
    has(near.html(), "stroke:var(--accent)", 'style="color:var(--accent-ink)">2.3M');
    const none = await opened({ "/usage/theo-gio": hours({ moc: { tokens: 0 }, nhiet_7: {}, gio_24: [{ gio: 1 }] }) });
    has(none.text(), "Không có mốc để đối chiếu", "24 giờ qua chưa có lượt nào.", "Chưa đủ dữ liệu, cần ít nhất một ngày trọn.");
    lacks((await opened({ "/usage/theo-gio": hours({ gio_24: [] }) })).text(), "24 giờ qua");
  },
  async "K7 cards"() {
    const world = await opened();
    has(world.text(), "2.4M ▲ 12% vs kỳ trước", "12.345 1.5k token mỗi lượt", "$45.00 nhờ dùng lại ngữ cảnh (64%)", "7 tb 24M/phiên", "3.0M còn 20 ngày nữa");
    has(world.html(), "color:var(--red)\">▲", "<b>tiền mặt</b>", "<b>quy đổi</b>");
    const kpi = (delta_pct) => opened({ "/usage/summary": summary({ kpi: { delta_pct } }), "/usage/tong-quan": overview({ du_bao: { co: false } }) });
    has((await kpi(-3)).html(), "color:var(--green)\">▼ 3%");
    const without = await kpi(null);
    has(without.text(), "kỳ trước chưa có số");
    lacks(without.text(), "Hết kỳ ước chừng");
  },
  async "K8 days, labels and marks"() {
    const labels = async (n, start) => {
      const html = (await opened({ "/usage/summary": summary({ timeseries: series(n, start) }) })).html();
      assert.equal(html.split("ud-day-bars")[1].split("ud-day-names")[0].split("<span title=").length - 1, n);
      return [...block(html, "ud-day-names", "ud-day-marks").matchAll(/<span[^>]*>([^<]*)<\/span>/g)].map((found) => plain(found[1]));
    };
    const shown = (list) => list.map((text, i) => [i, text]).filter(([, text]) => text);
    assert.equal(shown(await labels(16)).length, 16);
    assert.deepEqual(shown(await labels(31, "2026-05-01")).map(([i]) => i), [0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30]);
    assert.deepEqual(shown(await labels(30)).map(([i]) => i), [0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 29]);
    assert.deepEqual(shown(await labels(27)).map(([, text]) => text), ["1", "4", "7", "10", "13", "16", "19", "22", "25", "27"]); // point 19
    assert.deepEqual(shown(await labels(17)).map(([, text]) => text), ["1", "4", "7", "10", "13", "16", "17"]);
    assert.deepEqual(shown(await labels(32)).map(([, text]) => text), ["1", "8", "15", "22", "29", "2"]);
    assert.equal(shown(await labels(63)).length, 3);
    const names = block((await opened({ "/usage/summary": summary({ timeseries: series(27) }) })).html(), "ud-day-names", "ud-day-marks");
    assert.deepEqual([...names.matchAll(/class="ud-(start|end)">(\d*)/g)].map((found) => found.slice(1).join()), ["start,1", "end,27"]);
    assert.deepEqual(shown(await labels(62)).map(([i]) => i), [0, 7, 14, 21, 28, 35, 42, 49, 56, 61]);
    const month = (number) => new Intl.DateTimeFormat("vi-VN", { month: "short", timeZone: "UTC" }).format(new Date(Date.UTC(2026, number - 1, 1)));
    assert.deepEqual(shown(await labels(90, "2026-03-13")).map(([, text]) => text), [3, 4, 5, 6].map(month));
    assert.deepEqual(shown(await labels(90, "2026-03-20")).map(([, text]) => text), [4, 5, 6].map(month));
    assert.deepEqual(shown(await labels(365, "2026-01-01")).map(([, text]) => text), [1, 3, 5, 7, 9, 11].map(month));
    const world = await opened(), marks = block(world.html(), "ud-day-marks", "ud-legend");
    has(marks, 'title="3/6: Mức &#60;1&#62; · hai"', 'data-ic="zap"');
    lacks(marks, 'data-ic="brain"');
    has(world.html(), 'title="3/6: 17 token, 2 lượt"');
    has(world.text(), "Claude ChatGPT API đổi chế độ · đổi model");
    lacks((await opened({ "/usage/summary": summary({ timeseries: [] }) })).text(), "Token theo ngày");
  },
  async "K9 K10 tables and shares"() {
    const world = await opened(), text = world.text();
    has(text, "Cache nguội, đọc lại cả mạch 1 90k 38.3%", "Bạn gõ tay 100", "Nền (loop/lịch) 2", "Claude Code 9", "newcomer 1", "opus-5 850 $0.50 Đổi model",
      "5 1 - Đổi model", "shop 5 2");
    has(world.html(), "width:2.0%;background:var(--accent)", 'title="anthropic/claude-opus-5"');
    await world.root.click("models"); // no page store: nothing happens
    const went = [];
    world.win.Alpine = { store: (name) => ({ go: (page) => went.push(name, page) }) };
    await world.root.click("models");
    assert.deepEqual(went, ["nav", "models"]);
    const empty = await opened({ "/usage/summary": summary({ waste: { requests: 0 }, by_model: [], by_project: [], by_source: [], by_activity: [], by_provider: [] }) });
    lacks(empty.text(), "Vì sao tốn token");
    assert.equal(empty.text().split("Chưa có dữ liệu.").length - 1, 5);
    const many = await opened({ "/usage/summary": summary({ by_model: Array.from({ length: 9 }, (_, i) => row(`claude-${LONG}${i}`, 9)) }) });
    assert.equal(many.html().split('data-act="models"').length - 1, 8);
    has(many.text(), ` ${"x".repeat(26)} `);
  },
  async "K11 background work"() {
    const world = await opened({ "/viec/all": loops(10), "/loops/toggle": { ok: true } });
    const names = [...world.text().matchAll(/Loop (\d)/g)].map((found) => found[1]);
    assert.deepEqual(names, ["9", "0", "1", "2", "3", "4", "5", "6"]);
    has(world.text(), "Loop 9 Shop · mỗi 30 phút · full đang chạy Tắt", "đã tắt Bật");
    const open = gate(world, "/loops/toggle"), done = world.root.click("loop", 'data-value="9"');
    open();
    world.replies["/viec/all"] = loops(0);
    await done;
    assert.equal(world.calls.find((call) => call.place === "/loops/toggle").body, "slug=l9&brain=D%3A%2Fb");
    lacks(world.text(), "Việc nền đang chạy");
    const stuck = await opened({ "/loops/toggle": { $status: 500 } });
    assert.equal((await stuck.root.click("loop")).disabled, false);
  },
  async "K12 K13 engines and advice"() {
    const world = await opened({ "/usage/insights": { items: [{ level: "warn", title: "A", detail: "B" }, { title: "C", detail: "D" }] } });
    has(world.text(), "Grok Build Nền (loop/lịch) 900 4 $0.012", "Đề xuất A B C D");
    has(world.html(), "ud-tip-warn", 'data-ic="triangle-alert"', 'data-ic="lightbulb"');
    const none = await opened({ "/usage/tong-quan": overview({ nhip_engine: [] }) });
    lacks(none.text(), "Cùng một loại việc", "Đề xuất");
  },
  async "numbers as people read them"() {
    const shown = async (tokens, cost) => (await opened({ "/usage/summary": summary({ by_model: [row("m", tokens, { cost })] }) })).text();
    for (const [tokens, cost, words] of [[24000000, 0.004, "24M <$0.01"], [850, 1234.4, "850 $1,234"], [2.5e9, 999.99, "2.5B $999.99"], [999960, 0.01, "1.0M $0.01"]]) {
      has(await shown(tokens, cost), `m ${words}`);
    }
  },
  async "English words, info buttons, a year in time"() {
    const world = makeWorld({ "/usage/summary": summary({ timeseries: series(365, "2026-01-01") }) }), root = makeRoot();
    world.state.lang = "en";
    world.win.NaotaInfo = { btn: (label) => `<i-btn>${label}</i-btn>`, body: (html) => `<i-body>${html}</i-body>`, pair: (html, label) => `<i-pair ${label}>${html}</i-pair>` };
    await world.win.NaotaUsage.render(root);
    await root.click("levels");
    await root.click("form");
    has(root.innerHTML, "<i-pair Read more>", "<i-btn>Read more</i-btn>", "<i-body>");
    lacks(root.innerHTML, "chuthich-than");
    const started = performance.now();
    for (let i = 0; i < 10; i++) await root.click("levels");
    const each = (performance.now() - started) / 10;
    console.log(`  drawing a year: ${each.toFixed(1)} ms`);
    assert.ok(each < 100);
  },
};

(async () => {
  let failed = 0;
  for (const [name, test] of Object.entries(tests)) {
    try { await test(); } catch (error) { failed++; console.log("FAIL", name, "\n ", error.stack); }
  }
  console.log(`${Object.keys(tests).length - failed}/${Object.keys(tests).length} passed`);
  process.exitCode = failed ? 1 : 0;
})();
