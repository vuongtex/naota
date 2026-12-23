"use strict";
/* The undo panel on a small hand-made DOM (hoan-tac-luot H18, H19, L3-12..L3-20). Run: node tests/js/test_undo.js */
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const HOME = path.join(__dirname, "..", "..");
const CODE = fs.readFileSync(path.join(HOME, "dashboard", "undo.js"), "utf8");
const CSS = fs.readFileSync(path.join(HOME, "dashboard", "undo.css"), "utf8");
// The panel's own words, all of them used while something fails.
const words = (lang) => Object.fromEntries(Object.entries(JSON.parse(fs.readFileSync(path.join(HOME, "dashboard", "i18n", lang + ".json"), "utf8")))
  .filter(([key]) => key.startsWith("undo.")));
const WORDS = { vi: words("vi"), en: words("en") };

// Words the page already has; the stand-in text is the key with its values.
const THERE = ["cp.undo"].concat("item empty title close loading nothing note st_added st_modified st_deleted diff no_diff restore confirm done kept"
  .split(" ").map((k) => "coding.undo_" + k));
const said = (k, v = {}) => "[" + [k.replace("coding.undo_", ""), ...Object.values(v)].join(" ") + "]";

class Node {
  constructor(tag, doc) {
    Object.assign(this, { tag, doc, kids: [], attrs: {}, on: {}, className: "", own: "", parent: null, disabled: false, html: "" });
  }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map((k) => k.textContent).join(""); }
  set innerHTML(v) { this.html = v; }
  append(...n) { n.forEach((k) => { if (typeof k === "string") { const s = new Node("#text", this.doc); s.own = k; k = s; } k.remove(); k.parent = this; this.kids.push(k); }); }
  replaceChildren(...n) { this.kids.forEach((k) => { k.parent = null; }); this.kids = []; this.own = ""; this.append(...n); }
  remove() { if (this.parent) { this.parent.kids = this.parent.kids.filter((k) => k !== this); this.parent = null; } }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(k, f) { (this.on[k] = this.on[k] || []).push(f); }
  removeEventListener(k, f) { this.on[k] = (this.on[k] || []).filter((g) => g !== f); }
  focus() { this.doc.activeElement = this; }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  querySelectorAll(tag) { return this.all().filter((n) => tag.split(", ").includes(n.tag)); }
  byClass(c) { return this.all().filter((n) => n.className.split(" ").includes(c)); }
  fire(k, e = {}) {
    const ev = { type: k, target: this, stopped: false, preventDefault() { this.stopped = true; }, stopPropagation() {}, ...e };
    (this.on[k] || []).slice().forEach((f) => f(ev));
    return ev;
  }
  click() { if (!this.disabled) this.fire("click"); }
}

function page(answers, opts = {}) {
  const doc = new Node("#document");
  doc.createElement = (tag) => new Node(tag, doc);
  doc.body = doc.createElement("body");
  doc.activeElement = doc.body;
  const calls = [], asked = [], menu = [];
  const win = {
    t: (k, v = {}) => { assert(THERE.includes(k) || (WORDS.vi[k] && WORDS.en[k]), "no word for " + k); return WORDS.vi[k] || said(k, v); },
    ic: (n) => "<svg " + n + ">", confirm: (s) => { asked.push(s); return opts.confirm !== false; },
  };
  if (!opts.noMenu) win.NaotaComposerMenu = { register: (m) => menu.push(m) };
  vm.runInNewContext(CODE, { window: win, document: doc, Promise, Date, FormData: class {}, encodeURIComponent, Array, console });
  const api = (url, o) => {
    calls.push([(o && o.method) || "GET", url]);
    const a = answers(url, o, calls.length);
    return a && a.then ? a : Promise.resolve(a);
  };
  win.NaotaUndo.init({ api, session: () => ("sid" in opts ? opts.sid : "c 1") });
  return { doc, win, calls, asked, menu, U: win.NaotaUndo, text: () => doc.body.textContent, cls: (c) => doc.body.byClass(c) };
}
const json = (data, ok = true) => ({ ok, json: () => Promise.resolve(data) });
const rest = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
const MARK = { id: "m1", ws: "/w", luc: 1000, luot: 1, ly_do: "sửa <b>trang</b>" };
const FILES = { ws: "/w", file: [{ trang_thai: "A", file: "moi.js" }, { trang_thai: "M", file: "<img src=x>.html" },
  { trang_thai: "D", file: "gia.csv", vi_sao: "nặng" }] };
const DONE = { ok: true, da_tra: ["a", "b"], giu_nguyen: ["gia-moi.csv (<i>chủ</i> sửa)"], moc_truoc_khi_hoan_tac: "m2" };
const server = (url, o) => (o && o.method === "POST" ? json(DONE) : url.includes("file=") ? json({ diff: "-<b>cu</b>\n+moi" })
  : url.endsWith("/undo") ? json({ moc: [MARK] }) : json(FILES));
async function opened(answers = server, opts) {
  const p = page(answers, opts);
  p.U.open(MARK);
  await rest();
  return p;
}

const CASES = {
  "H18 L3-12 the menu entry, and the list with time and first action": async () => {
    const p = page(server), m = p.menu[0];
    assert.deepStrictEqual([m.id, m.order, m.icon, m.label, m.emptyKey], ["undo", 25, "<svg undo-2>", "cp.undo", "coding.undo_empty"]);
    const rows = await m.submenu();
    assert.strictEqual(rows.length, 1);
    assert.strictEqual(rows[0].hint, MARK.ly_do);
    assert.strictEqual(rows[0].label, "[item " + new Date(1e6).toLocaleString() + "]");
    assert.deepStrictEqual(p.calls[0], ["GET", "/coding/session/c%201/undo"]);
    rows[0].run();
    await rest();
    assert(p.text().includes("moi.js"));
    page(server, { noMenu: true });
  },
  "L3-14 no chat, no network or an error: an empty list, never a failure": async () => {
    const empty = async (a, o) => assert.strictEqual((await page(a, o).menu[0].submenu()).length, 0);
    await empty(server, { sid: "" });
    await empty(() => Promise.reject(new TypeError("Failed to fetch")));
    await empty(() => json({ ok: false, error: "x" }, false));
    await empty(() => ({ ok: true, json: () => Promise.reject(new SyntaxError("bad")) }));
  },
  "D4 the coding page draws from list(); there is no second list panel": async () => {
    const p = page(server);
    assert.strictEqual((await p.U.list())[0].hint, MARK.ly_do);
    assert.strictEqual(p.U.openList, undefined);
    assert.strictEqual((await page(() => Promise.reject(new Error("x"))).U.list()).length, 0);
  },
  "D5 D6 H19 one scrolling panel: head, note, files, button, result; labels without signs, no reasons": async () => {
    const p = await opened(), box = p.cls("undo-box")[0], body = p.cls("undo-body")[0];
    assert.deepStrictEqual(box.kids.map((k) => k.className), ["undo-head", "undo-body"]);
    assert.deepStrictEqual(body.kids.map((k) => k.className), ["undo-note", "undo-files", "undo-btn undo-go", "undo-result"]);
    assert.deepStrictEqual(box.kids[0].kids.map((k) => k.className), ["undo-title", "undo-x"]);
    assert.strictEqual(p.cls("undo-title")[0].textContent, "[title " + new Date(1e6).toLocaleString() + "]");
    assert.deepStrictEqual(p.cls("undo-kind").map((k) => k.textContent), ["[st_added]", "[st_modified]", "[st_deleted]"]);
    assert.deepStrictEqual(p.cls("undo-line")[0].kids.map((k) => k.tag), ["span", "code", "button"]);
    assert(!p.text().includes("nặng"), "vi_sao stays in the API");
    assert.strictEqual(p.cls("undo-x")[0].html, "<svg x>");
  },
  "D5 loading, nothing and failure: the head and one sentence, no note, no way back": async () => {
    const only = (p, ...want) => {
      assert.deepStrictEqual(p.cls("undo-body")[0].kids.map((k) => k.textContent), want);
      assert.strictEqual(p.cls("undo-go").length + p.cls("undo-note").length, 0);
    };
    let p = page(() => new Promise(() => {}));
    p.U.open(MARK);
    only(p, "[loading]");
    only(await opened(() => json({ ws: "/w", file: [] })), "[nothing]");
    only(await opened(() => Promise.reject(new TypeError("Failed to fetch"))), WORDS.vi["undo.err_open"], WORDS.vi["undo.retry"]);
  },
  "H19 L3-16 differences open and fold again under their file; foreign text never becomes HTML": async () => {
    const p = await opened(), li = p.cls("undo-files")[0].kids[1], see = li.byClass("undo-btn")[0];
    see.click();
    await rest();
    assert.strictEqual(li.kids[1].textContent, "-<b>cu</b>\n+moi");
    assert.strictEqual(see.textContent, "[diff]", "the button keeps its word");
    assert.strictEqual(p.calls[1][1], "/coding/session/c%201/undo/m1?file=%3Cimg%20src%3Dx%3E.html");
    see.click();
    assert.strictEqual(p.cls("undo-diff").length, 0);
    assert.deepStrictEqual(p.doc.body.all().filter((n) => n.html).map((n) => n.className), ["undo-x"]);
    assert(p.cls("undo-name")[1].textContent === "<img src=x>.html");
    const q = await opened((u, o) => (u.includes("file=") ? json({ diff: "" }) : server(u, o)));
    q.cls("undo-line")[0].kids[2].click();
    await rest();
    assert.strictEqual(q.cls("undo-diff")[0].textContent, "[no_diff]");
  },
  "H19 L3-15 going back: asked first, once however often pressed, then the result under the button": async () => {
    const p = await opened(), go = p.cls("undo-go")[0];
    for (let i = 0; i < 5; i++) go.fire("click");
    assert.deepStrictEqual(p.asked, ["[confirm]"]);
    assert(go.disabled && p.cls("undo-result")[0].textContent === "[loading]");
    await rest();
    assert.strictEqual(p.calls.filter((c) => c[0] === "POST").length, 1);
    const out = p.cls("undo-result")[0].kids;
    assert.deepStrictEqual(out.map((k) => [k.tag, k.textContent]), [["div", "[done 2]"], ["div", "[kept]"], ["ul", DONE.giu_nguyen[0]]]);
    assert.strictEqual(out[2].kids[0].kids[0].tag, "code");
    assert.strictEqual(p.cls("undo-path")[0].textContent, DONE.giu_nguyen[0].split(" (")[0], "the name alone may break at any letter");
    assert.strictEqual(p.cls("undo-files")[0].kids.length, 3, "the list of files stays");
    assert(go.disabled);
    const q = await opened(server, { confirm: false });
    q.cls("undo-go")[0].click();
    await rest();
    assert.strictEqual(q.calls.length, 1);
  },
  "L3-14 failures say plain words, never the browser's, and can be tried again": async () => {
    let down = true;
    const p = await opened((u, o) => (down ? Promise.reject(new TypeError("Failed to fetch")) : server(u, o)));
    assert(p.text().includes("Kiểm tra mạng") && !p.text().includes("Failed"));
    down = false;
    p.cls("undo-body")[0].byClass("undo-btn")[0].click();
    await rest();
    down = true;
    const see = p.cls("undo-line")[0].kids[2];
    see.click();
    p.cls("undo-go")[0].click();
    await rest();
    assert(p.text().includes(WORDS.vi["undo.err_diff"]) && p.text().includes(WORDS.vi["undo.err_back"]) && !p.text().includes("Failed"));
    assert(!p.cls("undo-go")[0].disabled);
    down = false;
    see.click();
    p.cls("undo-go")[0].click();
    await rest();
    assert(p.text().includes("[done 2]") && p.cls("undo-diff")[0].textContent.includes("+moi"));
    const q = await opened(() => json({ ok: false, error: "không có mốc đó trong phiên này" }, false));
    assert(q.text().includes("không có mốc đó trong phiên này"));
  },
  "L3-15 an answer that comes late never lands in another panel": async () => {
    const wait = [];
    const p = page((u) => (u.includes("cham") ? new Promise((r) => wait.push(r)) : server(u)));
    p.U.open({ id: "cham", luc: 5 });
    await rest();
    p.U.open(MARK);
    await rest();
    wait[0](json({ file: [{ trang_thai: "A", file: "cu-rich.txt" }] }));
    await rest();
    assert(!p.text().includes("cu-rich") && p.text().includes("moi.js"));
    p.U.open({ id: "cham", luc: 5 });
    await rest();
    p.U.close();
    wait[1](json(FILES));
    await rest();
    assert.strictEqual(p.text(), "");
  },
  "H19 L3-20 dialog role, focus in, Tab stays inside, Escape, outside and button close, focus back": async () => {
    const p = page(server), from = p.doc.createElement("button");
    const openIt = async () => { from.focus(); p.U.open(MARK); await rest(); return p.cls("undo-box")[0]; };
    let box = await openIt();
    assert.deepStrictEqual([box.attrs.role, box.attrs["aria-modal"], box.attrs["aria-labelledby"]], ["dialog", "true", "undo-title"]);
    assert.strictEqual(p.doc.activeElement, box);
    const all = box.querySelectorAll("button").filter((b) => !b.disabled);
    p.doc.fire("keydown", { key: "Tab" });
    assert.strictEqual(p.doc.activeElement, all[0]);
    p.doc.fire("keydown", { key: "Tab", shiftKey: true });
    assert.strictEqual(p.doc.activeElement, all[all.length - 1]);
    p.doc.fire("keydown", { key: "Tab" });
    assert.strictEqual(p.doc.activeElement, all[0]);
    p.cls("undo-line")[0].kids[2].click();
    p.cls("undo-diff")[0].focus();
    assert(!p.doc.fire("keydown", { key: "Tab" }).stopped, "from an open difference Tab goes on to the next button");
    p.doc.fire("keydown", { key: "Escape" });
    assert.strictEqual(p.cls("undo-box").length, 0);
    assert.strictEqual(p.doc.activeElement, from);
    box = await openIt();
    box.parent.fire("mousedown", { target: box });
    assert.strictEqual(p.cls("undo-box").length, 1);
    box.parent.fire("mousedown");
    assert.strictEqual(p.cls("undo-box").length, 0);
    await openIt();
    p.cls("undo-x")[0].click();
    assert.strictEqual(p.cls("undo-box").length, 0);
    assert.strictEqual(p.doc.on.keydown.length, 0);
  },
  "D1 L3-13 every word exists in both languages with the same places to fill": () => {
    const keys = Object.keys(WORDS.vi);
    assert.deepStrictEqual(keys, Object.keys(WORDS.en));
    const holes = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
    keys.forEach((k) => { assert.strictEqual(holes(WORDS.vi[k]), holes(WORDS.en[k]), k); assert(CODE.includes('"' + k + '"'), k); });
    assert.deepStrictEqual(keys.sort(), ["undo.err_back", "undo.err_diff", "undo.err_open", "undo.retry"]);
    THERE.forEach((k) => assert(CODE.includes('"' + k + '"'), k + " is not used"));
  },
  "D7 L3-17 L3-18 L3-19 imposed sizes, wrapping, page colours only, no motion": () => {
    const rule = (s) => CSS.split("\n").join(" ").split(s + " {")[1].split("}")[0].replace(/\s+/g, " ");
    const want = {
      ".undo-veil": "padding: 16px; z-index: 70;",
      ".undo-box": "max-width: 720px; max-height: min(86vh, 900px); padding: 16px; background: var(--bg2); border: 1px solid var(--border); "
        + "border-radius: 14px; box-shadow: 0 16px 40px var(--shadow-veil); font-size: var(--fs-body); line-height: 1.5; overflow-y: auto;",
      ".undo-head": "gap: 12px; margin-bottom: 10px;",
      ".undo-x": "width: 40px; height: 40px; padding: 6px; border: 0; border-radius: 8px; color: var(--text2);",
      ".undo-x:hover": "background: var(--surface-2);", ".undo-note": "color: var(--text2); margin-bottom: 12px;",
      ".undo-files": "gap: 8px;", ".undo-line": "gap: 8px;",
      ".undo-name": "flex: 1 1 200px; font-size: var(--fs-ui); word-break: break-all;", ".undo-path": "word-break: break-all;",
      ".undo-kind": "padding: 2px 8px; font-size: var(--fs-md); border: 1px solid var(--border); border-radius: 999px; color: var(--text);",
      ".undo-add": "color: var(--ok-ink); border-color: var(--ok-line);", ".undo-del": "color: var(--red);",
      ".undo-btn": "min-height: 40px; padding: 8px 14px; font-size: var(--fs-body); background: var(--surface-2); "
        + "border: 1px solid var(--border); border-radius: 9px;",
      ".undo-go": "margin: 14px 0 0 auto; color: var(--warn-ink); border-color: var(--warn-line); font-weight: 600;",
      ".undo-go:disabled": "opacity: .5;", ".undo-result": "margin-top: 10px; overflow-wrap: anywhere;", ".undo-title": "overflow-wrap: anywhere;",
      ".undo-diff": "max-height: 50vh; margin: 8px 0 0; padding: 10px; font-size: var(--fs-md); line-height: 1.45; background: var(--bg); "
        + "border: 1px solid var(--border); border-radius: 8px; white-space: pre-wrap; overflow-wrap: anywhere; overflow: auto;",
    };
    for (const [s, all] of Object.entries(want)) {
      all.split(";").map((d) => d.trim()).filter(Boolean).forEach((d) => assert(rule(s).includes(" " + d + ";"), s + " lacks " + d));
    }
    const known = ("--text --text2 --bg --bg2 --surface-2 --border --ok-ink --ok-line --red --warn-ink --warn-line --shadow-veil "
      + "--fs-body --fs-ui --fs-md").split(" ");
    (CSS.match(/--[\w-]+/g) || []).forEach((v) => assert(known.includes(v), v));
    assert(!/#[0-9a-f]{3,8}\b|rgb/i.test(CSS));
    assert(CSS.includes("transition: none") && CSS.includes(":focus-visible"));
  },
};

(async () => {
  let bad = 0;
  for (const [name, run] of Object.entries(CASES)) {
    try { await run(); console.log("ok    " + name); } catch (e) { bad++; console.log("FAIL  " + name + "\n" + e.stack); }
  }
  console.log(Object.keys(CASES).length + " cases, " + bad + " failed");
  process.exit(bad ? 1 : 0);
})();
