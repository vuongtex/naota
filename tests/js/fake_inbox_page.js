/* A tiny page for node: just enough DOM, layout, clock and server to drive the inbox through its public face. */
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");

const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" };
const decode = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (_, e) => ENT[e]);
const encode = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const VOID = new Set(["INPUT", "IMG", "BR"]);

function makeDom(heights) {
  const stats = { changes: 0, made: 0, looks: 0 };   // edits of the page, elements built, elements examined
  let doc;
  class Emitter {
    constructor() { this.ears = []; }
    addEventListener(type, fn, capture) { this.ears.push({ type, fn, capture: capture === true }); }
    removeEventListener(type, fn) { this.ears = this.ears.filter((x) => x.type !== type || x.fn !== fn); }
    hear(e, capture) {
      e.currentTarget = this;
      for (const x of [...this.ears]) if (x.type === e.type && x.capture === capture) x.fn.call(this, e);
    }
    dispatchEvent(e) {
      e.target = e.target || this;
      const line = [];
      for (let n = this; n; n = n.parentNode) line.push(n);
      for (const n of [...line].reverse()) { if (e.stopped) break; n.hear(e, true); }
      for (const n of line) { if (e.stopped || (n !== this && !e.bubbles)) break; n.hear(e, false); }
      return !e.defaultPrevented;
    }
  }
  class Node extends Emitter {
    constructor(type) { super(); this.nodeType = type; this.childNodes = []; this.parentNode = null; }
    get firstChild() { return this.childNodes[0] || null; }
    get nextSibling() { const all = this.parentNode ? this.parentNode.childNodes : []; return all[all.indexOf(this) + 1] || null; }
    get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === doc; }
    contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
    insertBefore(n, ref) {
      stats.changes++;
      if (n === ref) return n;
      const kids = n.nodeType === 11 ? [...n.childNodes] : [n];
      for (const k of kids) {
        k.remove();
        this.childNodes.splice(ref ? this.childNodes.indexOf(ref) : this.childNodes.length, 0, k);
        k.parentNode = this;
      }
      return n;
    }
    appendChild(n) { return this.insertBefore(n, null); }
    remove() {
      if (!this.parentNode) return;
      stats.changes++;
      if (doc && this.contains(doc.activeElement)) doc.activeElement = doc.body;
      this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1);
      this.parentNode = null;
    }
    get textContent() { return this.nodeType === 3 ? this.data : this.childNodes.map((c) => c.textContent).join(""); }
    set textContent(s) { [...this.childNodes].forEach((c) => c.remove()); if (s !== "") this.appendChild(text(s)); }
    get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
    get firstElementChild() { return this.children[0] || null; }
    all(out = []) { for (const c of this.children) { out.push(c); c.all(out); } return out; }
    querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); }
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
    getElementById(id) { return this.all().find((e) => e.id === id) || null; }
  }
  const text = (s) => { const n = new Node(3); let d = String(s); Object.defineProperty(n, "data", { get: () => d, set(v) { stats.changes++; d = v; } }); return n; };

  const cache = new Map();
  const compile = (sel) => {
    if (!cache.has(sel)) {
      cache.set(sel, sel.split(",").map((one) => one.trim().split(/\s+(?![^[]*\])/).map((part) => {
        const tests = [];
        part.replace(/^[a-z][\w-]*|\.[\w-]+|#[\w-]+|\[([\w-]+)(?:="([^"]*)")?\]/gi, (m, name, value) => {
          if (m[0] === ".") tests.push((e) => e.classList.contains(m.slice(1)));
          else if (m[0] === "#") tests.push((e) => e.id === m.slice(1));
          else if (m[0] === "[") tests.push((e) => (value === undefined ? e.hasAttribute(name) : e.getAttribute(name) === value));
          else tests.push((e) => e.nodeName === m.toUpperCase());
          return "";
        });
        return (e) => tests.every((x) => x(e));
      })));
    }
    return cache.get(sel);
  };

  class Element extends Node {
    constructor(tag) {
      super(1);
      stats.made++;
      this.nodeName = this.tagName = tag.toUpperCase();
      this.attrs = new Map();
      this.style = {};
      this.top_ = 0;
      const el = this;
      this.dataset = new Proxy({}, { get: (_, k) => el.getAttribute("data-" + String(k).replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())) ?? undefined });
      this.classList = {
        list: () => (el.getAttribute("class") || "").split(/\s+/).filter(Boolean),
        contains(c) { return this.list().includes(c); },
        toggle(c, on = !this.contains(c)) { if (on !== this.contains(c)) el.setAttribute("class", (on ? [...this.list(), c] : this.list().filter((x) => x !== c)).join(" ")); return on; },
        add(c) { this.toggle(c, true); }, remove(c) { this.toggle(c, false); },
        [Symbol.iterator]() { return this.list()[Symbol.iterator](); },
      };
      if (tag.toLowerCase() === "template") this.content = new Node(11);
    }
    get attributes() { return [...this.attrs].map(([name, value]) => ({ name, value })); }
    getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
    hasAttribute(n) { return this.attrs.has(n); }
    setAttribute(n, v) { stats.changes++; this.attrs.set(n, String(v)); if (n === "disabled" && doc.activeElement === this) doc.activeElement = doc.body; }
    removeAttribute(n) { if (this.attrs.delete(n)) stats.changes++; }
    get className() { return this.getAttribute("class") || ""; }
    set className(v) { this.setAttribute("class", v); }
    get checked() { return this.on_ ?? this.hasAttribute("checked"); }
    set checked(v) { this.on_ = !!v; }
    get value() { return this.val_ ?? (this.nodeName === "TEXTAREA" ? this.textContent : this.getAttribute("value") ?? ""); }
    set value(v) { this.val_ = String(v); }
    set innerHTML(html) {
      const into = this.content || this;
      [...into.childNodes].forEach((c) => c.remove());
      parse(String(html), into);
    }
    get innerHTML() { return this.childNodes.map((c) => (c.nodeType === 3 ? encode(c.data) : c.outerHTML)).join(""); }
    get outerHTML() {
      const tag = this.nodeName.toLowerCase(), at = this.attributes.map((a) => ` ${a.name}="${encode(a.value)}"`).join("");
      return VOID.has(this.nodeName) ? `<${tag}${at}>` : `<${tag}${at}>${this.innerHTML}</${tag}>`;
    }
    matches(sel) {
      stats.looks++;
      return compile(sel).some((chain) => {
        if (!chain[chain.length - 1](this)) return false;
        let i = chain.length - 2;
        for (let n = this.parentNode; n && n.nodeType === 1 && i >= 0; n = n.parentNode) if (chain[i](n)) i--;
        return i < 0;
      });
    }
    closest(sel) { for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (n.matches(sel)) return n; return null; }
    focus() { if (this.isConnected && !this.disabled) { doc.activeElement = this; this.fire("focusin"); } }
    blur() { if (doc.activeElement === this) doc.activeElement = doc.body; }
    select() { this.selected_ = true; }
    setSelectionRange(a, b) { this.caret = [a, b]; }
    fire(type, more = {}) {
      const e = { type, bubbles: true, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; }, ...more };
      this.dispatchEvent(e);
      return e;
    }
    click(more) { return this.disabled ? null : this.fire("click", { button: 0, detail: 1, ...more }); }
    // Layout: only heights matter. A box's own height comes from `heights`, by class.
    get h_() { const c = [...this.classList].find((x) => heights[x] !== undefined); return c ? heights[c] : 20; }
    get clientHeight() { return this.isConnected ? this.h_ : 0; }
    get offsetHeight() { return this.h_; }
    get offsetWidth() { return 200; }
    get scrollHeight() { return Math.max(this.clientHeight, this.children.reduce((s, c) => s + c.h_, 0)); }
    get scrollTop() { return this.top_; }
    set scrollTop(v) { this.top_ = Math.max(0, Math.min(v, this.scrollHeight - this.clientHeight)); }
    getBoundingClientRect() {
      if (this.rect_) return this.rect_;
      const p = this.parentNode;
      let top = 0;
      if (p && p.nodeType === 1) { for (const s of p.children) { if (s === this) break; top += s.h_; } top += -p.top_ + (heights.shift || 0); }
      return { top, bottom: top + this.h_, left: 100, right: 300 };
    }
    getClientRects() { return heights.gone && heights.gone(this) ? [] : [1]; }
    scrollIntoView(o) { this.shown_ = o; }
  }
  for (const n of ["id", "title", "href", "name", "type"]) Object.defineProperty(Element.prototype, n, { get() { return this.getAttribute(n) || ""; }, set(v) { this.setAttribute(n, v); } });
  for (const n of ["hidden", "disabled"]) Object.defineProperty(Element.prototype, n, { get() { return this.hasAttribute(n); }, set(v) { if (v) { if (!this.hasAttribute(n)) this.setAttribute(n, ""); } else this.removeAttribute(n); } });

  function parse(html, root) {
    let at = root;
    const re = /<\/([\w-]+)>|<([\w-]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)|</g;
    for (let m; (m = re.exec(html));) {
      if (m[1]) { if (at.nodeName !== m[1].toUpperCase()) throw new Error(`bad nesting </${m[1]}> in ${at.nodeName}`); at = at.parentNode; } else if (m[2]) {
        const el = new Element(m[2]);
        for (const a of (m[3] || "").matchAll(/([\w-]+)(?:="([^"]*)")?/g)) {
          if (el.attrs.has(a[1])) throw new Error("attribute twice: " + a[1]);
          el.attrs.set(a[1], decode(a[2] || ""));
        }
        at.childNodes.push(el);
        el.parentNode = at;
        if (!VOID.has(el.nodeName)) at = el;
      } else if (m[4]) { const n = text(decode(m[4])); at.childNodes.push(n); n.parentNode = at; } else throw new Error("loose < in " + html.slice(m.index, m.index + 60));
    }
    if (at !== root) throw new Error("not closed: " + at.nodeName);
  }

  doc = new Node(9);
  doc.createElement = (tag) => new Element(tag);
  doc.body = new Element("body");
  doc.appendChild(doc.body);
  doc.activeElement = doc.body;
  doc.hidden = false;
  doc.execCommand = () => false;
  return { doc, Emitter, stats };
}

/* A clock the test moves by hand. */
function makeClock(start) {
  let now = start, seq = 0;
  const jobs = new Map();
  const add = (fn, ms, every, args) => { jobs.set(++seq, { fn, at: now + (ms || 0), every, args }); return seq; };
  class FakeDate extends Date { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } }
  return {
    Date: FakeDate, now: () => now,
    setTimeout: (fn, ms, ...a) => add(fn, ms, 0, a), setInterval: (fn, ms, ...a) => add(fn, ms, ms, a),
    clear: (id) => jobs.delete(id), count: () => [...jobs.values()].filter((j) => j.every).length,
    async pass(ms) {
      const end = now + ms;
      for (;;) {
        const due = [...jobs].filter(([, j]) => j.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
        if (!due) break;
        const [id, j] = due;
        now = Math.max(now, j.at);
        if (j.every) j.at += j.every; else jobs.delete(id);
        j.fn(...j.args);
        await settle();
      }
      now = end;
      await settle();
    },
  };
}
const settle = async () => { for (let i = 0; i < 12; i++) await new Promise((r) => setImmediate(r)); };

const FILES = ["media", "core", "filters", "list", "popovers", "actions", "row-menu", "messages", "thread", "pins", "side", "mode", "ai", "mic", "reply", "page"];

/* Opens a fresh app. `answers`: {"METHOD path": body | fn(form, query, call)} looked up by the longest match. */
function open({ saved = {}, answers = {}, width = 1400, ports = {}, heights = {}, files = FILES, start = Date.UTC(2026, 11, 23, 5) } = {}) {
  const size = { "ht-list": 600, "hthoai-cactin": 500, "hthoai-muc": 60, "hthoai-tin": 50, "hthoai-them": 40, "hthoai-cu": 30, "hthoai-silent": 40, ...heights };
  const { doc, Emitter, stats } = makeDom(size), clock = makeClock(start), store = new Map(Object.entries(saved)), calls = [], said = [], log = {};
  const win = new Emitter();
  class Form { constructor() { this.v = {}; } append(k, v) { this.v[k] = typeof v === "object" ? v : String(v); } }
  class CustomEvent { constructor(type, o) { Object.assign(this, { type, detail: o && o.detail, bubbles: false, preventDefault() {}, stopPropagation() {} }); } }
  const media = (q) => { const m = /max-width: (\d+)px/.exec(q); return { matches: m ? page.width <= Number(m[1]) : false }; };
  const page = { doc, win, clock, store, calls, said, log, stats, size, answers, width, live: true, brain: "b1", ask: true, lang: "vi-VN", form: Form };
  const reply = (status, body, type = "application/json") => ({
    ok: status < 400, status, headers: { get: () => type }, text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
  });
  page.reply = reply;
  const fetch = (url, init = {}) => new Promise((resolve, reject) => {
    const [p, q = ""] = url.split("?"), method = init.method || "GET";
    const call = { method, path: p, query: Object.fromEntries(new URLSearchParams(q)), form: init.body ? init.body.v : null, signal: init.signal };
    calls.push(call);
    const abort = () => reject(Object.assign(new Error("aborted by browser"), { name: "AbortError" }));
    if (init.signal) { if (init.signal.aborted) return abort(); init.signal.addEventListener("abort", abort); }
    const key = Object.keys(answers).filter((k) => { const [m, a] = k.split(" "); return m === method && p.endsWith(a); }).sort((a, b) => b.length - a.length)[0];
    const make = async () => {
      const a = key ? answers[key] : { ok: true };
      const out = typeof a === "function" ? await a(call.form || call.query, call) : a;
      return out && out.headers ? out : reply(200, out === undefined ? { ok: true } : out);
    };
    make().then(resolve, reject);
  });
  Object.assign(win, {
    document: doc, fetch, FormData: Form, AbortController, CustomEvent, URLSearchParams, TextDecoder, console, Intl, innerWidth: 1400, innerHeight: 800, matchMedia: media,
    File: class { constructor(parts, name, o) { Object.assign(this, { parts, name, type: o.type, size: 1, copied: true }); } },
    navigator: { clipboard: { writeText: async (s) => { if (page.noClipboard) throw new Error("no"); log.copied = s; } } },
    localStorage: { getItem: (k) => { if (page.noStore) throw new Error("blocked"); return store.has(k) ? store.get(k) : null; }, setItem: (k, v) => { if (page.noStore) throw new Error("blocked"); store.set(k, v); } },
    setTimeout: clock.setTimeout, setInterval: clock.setInterval, clearTimeout: clock.clear, clearInterval: clock.clear, Date: clock.Date,
  });
  win.window = win;
  vm.createContext(win);
  for (const f of files) {
    const file = path.join(__dirname, "../../dashboard", `inbox-${f}.js`);
    vm.runInContext(fs.readFileSync(file, "utf8"), win, { filename: file });
  }
  page.callsAtLoad = calls.length;
  const T = (key, v) => (v ? `${key}(${Object.values(v).join(",")})` : key);
  let blob = 0;
  if (win.NaotaInbox) {
    win.NaotaInbox.use({
      t: T, lang: () => page.lang, icon: (n, o) => `<i data-ic="${n}"${o && o.cls ? ` class="${o.cls}"` : ""}></i>`,
      hasIcon: (n) => ["heart", "bot", "leaf"].includes(n), logo: (c, s) => `<u data-logo="${c}" data-size="${s}"></u>`,
      info: (w) => ({ button: '<button type="button" class="i-btn"></button>', block: `<div class="i-block">${w}</div>` }),
      ask: (q) => { said.push("ask " + q); return page.ask; }, tell: (s) => said.push("tell " + s),
      brain: { current: () => page.brain, list: () => [{ id: "b1", name: "Shop Hoa (12 notes)" }] },
      goPage: () => { log.goPage = (log.goPage || 0) + 1; }, live: () => page.live, markdown: (s) => `<p>${encode(s)}</p>`,
      silence: { label: (c) => (c === "low" ? "low score" : ""), openRules: (b) => { log.rules = b; } },
      learnLogos: (c) => { log.logos = c; }, blob: { make: () => "blob:" + ++blob, free: (u) => { (log.freed = log.freed || []).push(u); } },
      side: () => page.side, ...ports,
    });
  }
  doc.host = doc.createElement("div");
  doc.body.appendChild(doc.host);
  page.I = win.NaotaInbox;
  page.t = T;
  page.render = async () => { win.NaotaConversations.render(doc.host); await settle(); };
  page.$ = (sel) => doc.querySelector(sel);
  page.$$ = (sel) => doc.querySelectorAll(sel);
  page.click = async (sel, more) => {
    const el = typeof sel === "string" ? doc.querySelector(sel) : sel;
    if (!el) throw new Error("nothing to click: " + sel);
    const e = el.click(more);
    await settle();
    return e;
  };
  page.key = async (el, key, more) => { const e = (el || doc.activeElement).fire("keydown", { key, ...more }); await settle(); return e; };
  page.type = async (el, words) => { el = typeof el === "string" ? doc.querySelector(el) : el; el.value = words; el.fire("input"); await settle(); };
  page.tick = async (el, on) => { el.checked = on; el.fire("change"); await settle(); };
  page.sent = (method, tail) => calls.filter((c) => c.method === method && c.path.endsWith(tail));
  page.toast = () => { const el = doc.getElementById("ibToast"); return el ? el.querySelector("span").textContent : ""; };
  return page;
}

/* Runs named cases one by one; a name starts with the behaviour it proves. */
async function run(cases) {
  let bad = 0;
  for (const [name, fn] of Object.entries(cases)) {
    try { await fn(); console.log("ok   " + name); } catch (err) { bad++; console.log("FAIL " + name + "\n     " + (err.stack || err).split("\n").slice(0, 24).join("\n     ")); }
  }
  console.log(`${Object.keys(cases).length - bad}/${Object.keys(cases).length}`);
  process.exitCode = bad ? 1 : 0;
}

/* A shop with `n` chats, answering like the server does. */
const chat = (id, more = {}) => ({
  id, title: "Khách " + id, customer_name: "", external_chat_id: "u" + id, channel: "zalo_personal", channel_label: "Zalo", channel_account_id: 1,
  account_name: "", chat_type: "private", last_message: "chào " + id, last_message_at: 1782190000 - id, last_sender_type: "customer", message_count: 3, unread_count: 0,
  pinned: false, hidden: false, tags: [], contact: "", bot_id: 7, bot_name: "Lan", ai_allowed: true, mode: "ai", who: "ai", who_code: "ai", metadata: {}, ...more,
});
const msg = (id, more = {}) => ({ id, sender_type: "customer", sender_name: "", text: "tin " + id, message_type: "text", created_at: 1782190000 + id, external_message_id: "x" + id, metadata: {}, ...more });
const TAGS = [{ id: 1, name: "VIP", color: "red", count: 2 }, { id: 2, name: "Sỉ", color: "lime", count: 1 }, { id: 3, name: "Nợ", color: "blue", count: 1 }];
const ACCOUNTS = {
  accounts: [{ id: 1, account_key: "zalo:1", channel: "zalo_personal", label: "Nick A", bot_name: "Lan", ghi: true }, { id: 2, account_key: "zalo:2", channel: "zalo_personal", label: "Nick B", bot_name: "", ghi: true },
    { id: 3, account_key: "fb:3", channel: "messenger", label: "Page C", bot_name: "Mai", ghi: true }, { id: 9, account_key: "", channel: "web", label: "Không khoá" }],
  channels: [{ id: "zalo_personal", nhan: "Zalo", kind: "account", nang_luc: { tra_loi_tu_naota: true, gui_file: true } }, { id: "messenger", nhan: "Messenger", kind: "page", nang_luc: { tra_loi_tu_naota: true, gui_file: true } },
    { id: "threads", nhan: "Threads", kind: "page", nang_luc: { tra_loi_tu_naota: true } }, { id: "web", nhan: "Web", kind: "web", nang_luc: { tra_loi_tu_naota: false } }],
};
/* `shop.chats`, `shop.msgs[id]` may be changed by a test at any time. */
function shop({ chats = [chat(1), chat(2)], msgs = {}, extra = {}, conv = {}, ...rest } = {}) {
  const S = { chats, msgs, conv, reads: [] };
  const find = (call) => S.chats.find((c) => String(c.id) === call.path.split("/")[2]);
  const answers = {
    "GET /conversations": (q) => {
      const from = Number(q.offset || 0), items = S.chats.slice(from, from + Number(q.limit)).map((c) => ({ ...c }));
      if (q.offset) return { items };
      const n = (w) => S.chats.filter((c) => c.who === w).length;
      return { items, total: S.chats.length, who_counts: { you: n("you"), ai: n("ai"), owner: n("owner"), log: n("log"), you_total: n("you"), you_by_account: { "zalo:1": 2 } }, facets: { tong: S.chats.length, type: { group: 1, private: 4 }, status: { unread: 3, need_reply: 2, hidden: 1 }, bots: { "": { tong: 2 } }, has_contact: 5 }, bots: [{ id: 8, name: "Mai", tong: 1 }, { id: 7, name: "Lan", tong: 3 }], tags: TAGS, ...extra };
    },
    "GET /channels/accounts": () => ACCOUNTS,
    "GET /messages": (q, call) => {
      const c = find(call), all = S.msgs[c && c.id] || [];
      if (!c) return { headers: { get: () => "" }, ok: false, status: 404, text: async () => '{"error":"mất rồi"}' };
      if (q.read) S.reads.push(c.id);
      const out = q.after ? all.filter((m) => m.id > Number(q.after)).slice(0, Number(q.limit)) : all.filter((m) => !q.before || m.id < Number(q.before)).slice(-Number(q.limit));
      return { conversation: { ...c, ...S.conv }, messages: out.map((m) => ({ ...m })), pins: S.pins || [], bot_silence: S.silence || null, bot_running: true, has_more: q.after ? false : out.length > 0 && all.indexOf(out[0]) > 0 };
    },
    "POST /mode": (f, call) => { find(call).mode = f.mode; },
    "POST /ai": (f, call) => { find(call).ai_allowed = f.on === "1"; },
    ...rest.answers,
  };
  const p = open({ ...rest, answers });
  p.S = S;
  return p;
}
const all = JSON.stringify({ who: "" });
const seeAll = { "naota.inbox.filters": all };
const gate = () => { let go, no; const wait = new Promise((a, b) => { go = a; no = b; }); return { wait, go, no }; };
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

const refuse = (error, status = 200) => ({ headers: { get: () => "" }, ok: status < 400, status, text: async () => JSON.stringify({ ok: false, error }) });
const ids = (p) => p.$$(".hthoai-muc").map((r) => Number(r.dataset.id));
const row = (p, id) => p.$(`.hthoai-muc[data-id="${id}"]`);
const live = (p, detail) => { p.win.dispatchEvent({ type: "naota:conversations-changed", detail }); };
const lists = (p) => p.calls.filter((c) => c.path === "/conversations");
const last = (p) => lists(p).pop().query;

module.exports = { open, shop, run, settle, chat, msg, TAGS, ACCOUNTS, seeAll, gate, range, refuse, ids, row, live, lists, last };
