/* Shared ground of the customer inbox: handed-in parts, server calls, drawing, chat records. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};

  // ---- Parts handed in by the app. Looked up when used, so load order does not matter.
  const P = I.ports = {
    t: (key) => key,
    lang: () => undefined,
    icon: () => "",
    hasIcon: () => false,
    logo: () => "",
    learnLogos() {},
    info: () => ({ button: "", block: "" }),
    dates: {
      open() {}, close() {}, owns: () => false, presets: () => [], label: (w) => w.preset || `${w.from} - ${w.to}`,
      range: (w) => (w.from ? w : null),
      valid(day) {
        const d = new Date(day + "T00:00:00Z");
        return !isNaN(d) && d.toISOString().slice(0, 10) === day;
      },
    },
    editLine() {},
    resizer: null,
    nameCard: { show() {}, hide() {} },
    ask: (q) => root.confirm(q),
    tell: (s) => root.alert(s),
    brain: { current: () => "", list: () => [] },
    goPage() {},
    live: () => false,
    fetch: (url, init) => root.fetch(url, init),
    markdown: null,
    silence: { label: () => "", openRules() {} },
    openImage: null,
    pinBar: { render: () => false, keys: () => false },
    holdCard: null,
    appBox: () => false,
    enter: { watch() {}, sends: (e) => e.key === "Enter" && !e.shiftKey && !e.isComposing, touch: () => false },
    isIos: () => false,
    dictation: null,
    blob: { make: (f) => root.URL.createObjectURL(f), free: (u) => root.URL.revokeObjectURL(u) },
    side: () => null,
    partFile: (tab) => ({ bot: "NaotaChatbots", kenh: "NaotaChannelDeskHost", thongke: "NaotaShopStatsTab" })[tab],
  };
  I.use = (parts) => Object.assign(P, parts);
  const t = I.t = (key, vars) => P.t(key, vars);
  I.sidePart = () => (typeof P.side === "function" ? P.side() : P.side) || {};

  // ---- HTML that escapes by itself. Only `raw` lets markup through.
  class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
  const ENT = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = I.esc = (s) => (s == null ? "" : String(s).replace(/[&<>"']/g, (c) => ENT[c]));
  const raw = I.raw = (s) => new Raw(s == null ? "" : String(s));
  const put = (v) => {
    if (v == null || v === false || v === true) return "";
    if (v instanceof Raw) return v.s;
    return Array.isArray(v) ? v.map(put).join("") : esc(v);
  };
  const h = I.h = (parts, ...vals) => {
    let s = parts[0];
    for (let i = 0; i < vals.length; i++) s += put(vals[i]) + parts[i + 1];
    return new Raw(s);
  };
  /* An attribute, or nothing when the value is null or false. */
  const at = I.at = (name, v) => (v == null || v === false ? "" : raw(` ${name}="${v === true ? "" : esc(v)}"`));
  const tip = I.tip = (words) => h` aria-label="${words}" title="${words}"`;
  const ic = I.ic = (name, cls) => raw(P.icon(name, cls ? { cls } : undefined));
  const spin = I.spin = () => ic("loader", "ic-spin");
  const logo = I.logo = (channel, size) => raw(P.logo(channel, size));
  /* The sentence of `key` ends with its own colon. */
  I.failure = (key, err) => `${t(key)} ${err.message}`;
  I.blank = (icon, ...body) => h`<div class="hthoai-trong">${ic(icon)}${body}</div>`;

  /* One line, cut with an ellipsis. Counts by character so an emoji is never halved. */
  I.quote = (text, max = 70) => {
    const chars = Array.from(String(text || "").replace(/\s+/g, " ").trim());
    return chars.length > max ? chars.slice(0, max - 1).join("").trimEnd() + "…" : chars.join("");
  };

  // ---- Patching the page: only what differs is touched, so focus, typed words and
  // loaded pictures survive. Textarea words belong to whoever types, never to the drawing.
  const SIGN = ["data-key", "data-id", "data-mid", "id", "data-act", "data-tag", "data-k", "data-v", "data-cat", "value"];
  const sign = (n) => (n.nodeType === 1
    ? n.nodeName + "|" + (n.getAttribute("class") || "").split(" ")[0] + "|" + SIGN.map((a) => n.getAttribute(a) || "").join("|")
    : "#" + n.nodeType);

  function parse(html) {
    const tpl = document.createElement("template");
    tpl.innerHTML = String(html);
    return tpl.content;
  }

  function patch(live, next) {
    if (live.nodeType !== 1) {
      if (live.data !== next.data) live.data = next.data;
      return;
    }
    if (live.__own) return;
    for (const { name, value } of [...next.attributes]) {
      if (live.getAttribute(name) !== value) live.setAttribute(name, value);
    }
    for (const { name } of [...live.attributes]) {
      if (name !== "style" && !next.hasAttribute(name)) live.removeAttribute(name);
    }
    if (live.nodeName === "INPUT") live.checked = next.hasAttribute("checked");
    if (live.nodeName !== "TEXTAREA") patchChildren(live, next);
  }

  function patchChildren(live, next) {
    const todo = [...next.childNodes];
    const signs = todo.map(sign);
    let cur = live.firstChild;
    todo.forEach((n, i) => {
      let hit = cur;
      while (hit && sign(hit) !== signs[i]) hit = hit.nextSibling;
      // Drop dead nodes in between first: moving a node that is being typed in would blur it.
      while (hit && cur !== hit && !signs.includes(sign(cur), i + 1)) {
        const dead = cur;
        cur = cur.nextSibling;
        dead.remove();
      }
      if (!hit) live.insertBefore(n, cur);
      else {
        if (hit === cur) cur = cur.nextSibling;
        else live.insertBefore(hit, cur);
        patch(hit, n);
      }
    });
    while (cur) {
      const dead = cur;
      cur = cur.nextSibling;
      dead.remove();
    }
  }

  const keepFocus = I.keepFocus = (work) => {
    const was = document.activeElement;
    work();
    if (was && was !== document.activeElement && was !== document.body && was.isConnected) was.focus({ preventScroll: true });
  };

  /* Makes the inside of `el` match `html`. Returns whether anything had to change. */
  I.draw = (el, html) => {
    const s = String(html);
    if (!el || el.__html === s) return false;
    el.__html = s;
    keepFocus(() => patchChildren(el, parse(s)));
    return true;
  };

  /* Long lists: rows {key, html}; a row whose html is unchanged is not looked at again. */
  I.drawRows = (host, rows) => {
    let changed = false;
    keepFocus(() => {
      const have = new Map();
      for (const n of [...host.childNodes]) (n.__key && !have.has(n.__key) ? have.set(n.__key, n) : n.remove());
      let cur = host.firstChild;
      const wanted = new Set(rows.map((r) => r.key));
      for (const [key, n] of have) {
        if (wanted.has(key)) continue;
        if (n === cur) cur = n.nextSibling;
        n.remove();
        changed = true;
      }
      for (const { key, html } of rows) {
        const s = String(html);
        let n = have.get(key);
        if (!n) {
          n = parse(s).firstChild;
          changed = true;
        } else if (n.__html !== s) {
          patch(n, parse(s).firstChild);
          changed = true;
        }
        n.__key = key;
        n.__html = s;
        if (n === cur) cur = cur.nextSibling;
        else { host.insertBefore(n, cur); changed = true; }
      }
    });
    return changed;
  };

  /* Runs `work` and keeps what the eye rests on in place. A row that jumped to the top
     must not drag the view along, so the visible row that moved least decides. */
  I.keepPlace = (box, work) => {
    const topOf = (n) => n.getBoundingClientRect().top;
    const start = topOf(box), end = start + box.clientHeight;
    const seen = [];
    for (const n of box.children) {
      const r = n.getBoundingClientRect();
      if (r.bottom <= start) continue;
      if (r.top >= end) break;
      seen.push([n, r.top]);
    }
    work();
    let best = null;
    for (const [n, was] of seen) {
      if (!n.isConnected) continue;
      const moved = topOf(n) - was;
      if (best === null || Math.abs(moved) < Math.abs(best)) best = moved;
    }
    if (best) box.scrollTop += best;
  };

  I.on = (el, type, fn) => el.addEventListener(type, fn);
  I.isShown = (el) => !!el && el.isConnected && el.getClientRects().length > 0;
  I.narrow = (px) => root.matchMedia(`(max-width: ${px}px)`).matches;

  /* Arrow keys of a menu. Returns true when the key was used. */
  I.menuKeys = (e, box, picker = "button") => {
    const all = [...box.querySelectorAll(picker)].filter((b) => !b.disabled && !b.hidden);
    const now = all.indexOf(document.activeElement);
    const to = { ArrowDown: now + 1, ArrowUp: now < 0 ? all.length - 1 : now - 1, Home: 0, End: all.length - 1 }[e.key];
    if (to === undefined || !all.length) return false;
    e.preventDefault();
    all[(to + all.length) % all.length].focus();
    return true;
  };

  // ---- Server calls
  I.fd = (obj) => {
    const form = new root.FormData();
    for (const [k, v] of Object.entries(obj)) if (v != null) form.append(k, v);
    return form;
  };

  /* A signal that gives up by itself, so a hung turn cannot block the next one. */
  I.TURN_MS = 30000;
  I.turn = () => {
    const ctl = new root.AbortController();
    setTimeout(() => { ctl.signal.late = true; ctl.abort(); }, I.TURN_MS);
    return ctl.signal;
  };

  const netError = (err, signal) => {
    if (err && err.name === "AbortError" && !(signal && signal.late)) return err;
    return Object.assign(new Error(t("cb.net_down")), { offline: true });
  };

  I.request = async (path, opts = {}) => {
    const { form, ...init } = opts;
    if (form) Object.assign(init, { method: "POST", body: I.fd(form) });
    if (init.body && !init.method) init.method = "POST";
    try { return await P.fetch(path, init); } catch (err) { throw netError(err, init.signal); }
  };

  I.fault = (status, body) => Object.assign(
    new Error((body && body.error && String(body.error)) || t("cb.loi_ma", { ma: status })), { status, body });

  I.refused = (body) => body.ok === false || body.ok === 0;

  const api = I.api = async (path, opts = {}) => {
    const res = await I.request(path, opts);
    let text;
    try { text = await res.text(); } catch (err) { throw netError(err, opts.signal); }
    let body = null;
    try { body = JSON.parse(text); } catch (_) { /* told apart below */ }
    if (!res.ok || !body || I.refused(body)) throw I.fault(res.status, body);
    return body;
  };
  I.convApi = (id, tail, opts) => api(`/conversations/${encodeURIComponent(id)}${tail}`, opts);

  /* Same-chat jobs run in the order they were clicked. */
  const lines = new Map();
  I.chain = (key, job) => {
    const next = (lines.get(key) || Promise.resolve()).catch(() => {}).then(job);
    lines.set(key, next);
    const done = () => { if (lines.get(key) === next) lines.delete(key); };
    next.then(done, done);
    return next;
  };

  // ---- Time. Building a formatter is slow, so there are two for the whole page.
  let fmtLang = null, hourFmt = null, dayFmt = null;
  I.time = (sec) => {
    if (!(sec > 0)) return "";
    const lang = P.lang();
    if (!hourFmt || fmtLang !== lang) {
      fmtLang = lang;
      const hm = { hour: "2-digit", minute: "2-digit" };
      hourFmt = new Intl.DateTimeFormat(lang, hm);
      dayFmt = new Intl.DateTimeFormat(lang, { day: "2-digit", month: "2-digit", ...hm });
    }
    const today = new Date(Date.now()).toDateString() === new Date(sec * 1000).toDateString();
    return (today ? hourFmt : dayFmt).format(sec * 1000);
  };

  // ---- Chat records: one per chat, read by the list, the column and the side panel.
  const chats = new Map(), gone = new Set(), stamps = new Map();
  let clock = 0;
  I.stamp = () => ++clock;
  I.chat = (id) => chats.get(String(id));
  I.isGone = (id) => gone.has(String(id));
  /* The server may write its flags as 0 and 1; drawn as they come, a 0 would show. */
  const FLAGS = ["pinned", "hidden", "ai_allowed"];
  const tidy = (rec) => {
    const out = { ...rec };
    for (const k of FLAGS) if (k in out) out[k] = !!out[k];
    return out;
  };
  /* Takes a server record asked at `since`; ignored when the chat changed here after that. */
  I.put = (conv, since = clock, isRow = false) => {
    const id = String(conv.id);
    if (gone.has(id)) return null;
    const old = chats.get(id);
    if (old && (stamps.get(id) || 0) > since) return old;
    // A list row knows only "blocked" and "left"; the post or advert read with the chat must stay.
    const metadata = isRow && old ? { ...old.metadata, blocked: undefined, left: undefined, ...conv.metadata } : conv.metadata;
    const now = Object.assign(old || {}, tidy(conv), metadata && { metadata });
    chats.set(id, now);
    return now;
  };
  I.touched = (id) => {
    I.list.chatChanged(String(id));
    I.thread.chatChanged(String(id));
  };
  I.mutate = (id, change) => {
    const c = I.chat(id);
    if (!c) return;
    Object.assign(c, tidy(change));
    stamps.set(String(id), ++clock);
    I.touched(id);
  };
  I.forget = (id) => {
    gone.add(String(id));
    chats.delete(String(id));
    I.list.drop(String(id));
    I.thread.drop(String(id));
    I.reply.drop(String(id));
  };
  I.allChats = () => chats.values();
  I.meta = (c) => (c && c.metadata) || {};

  // ---- What kind of chat. The only place that knows channel names.
  // profile, leave: the platform can. block, del: how far it reaches. files: what a reply may carry.
  const KINDS = {
    fbc: { logo: "fbcomment", word: "ht.fb_comment", comment: true, dm: "messenger", files: "image", del: "fbc", delSub: "cmt" },
    igc: { logo: "igcomment", word: "ht.ig_comment", comment: true, dm: "instagram", files: "none", del: "igc", delSub: "cmt" },
    thc: { logo: "thcomment", word: "ht.th_comment", comment: true, files: "none", profile: true, del: "thc", delSub: "th" },
    ig: { logo: "instagram", name: "Instagram", profile: true, del: "meta" },
    fb: { profile: true, block: "fb", del: "meta" },
    zalo: { profile: true, block: "zalo", del: "zalo", delSub: "zalo" },
    zaloGroup: { leave: true, del: "zalo", delSub: "zalo" },
    other: { del: "local" },
  };
  for (const [id, k] of Object.entries(KINDS)) KINDS[id] = { id, block: "local", delSub: "local", ...k };
  I.kind = (c) => {
    const ext = String(c.external_chat_id || "");
    if (c.channel === "threads") return KINDS.thc;
    if (c.channel === "messenger") {
      return KINDS[ext.startsWith("cmt:") ? "fbc" : ext.startsWith("igc:") ? "igc" : ext.startsWith("ig:") ? "ig" : "fb"];
    }
    if (c.channel === "zalo_personal") return KINDS[c.chat_type === "group" ? "zaloGroup" : "zalo"];
    return KINDS.other;
  };
  I.kindLogo = (c, size) => logo(I.kind(c).logo || c.channel, size);
  I.kindName = (c) => {
    const k = I.kind(c);
    return k.word ? t(k.word) : k.name || c.channel_label || I.channelName(c.channel);
  };

  // ---- Accounts and channels
  const S = I.shop = { accounts: [], channels: [], tags: [], bots: [], counts: null, allBrains: false, ready: null, loaded: false };
  I.channel = (id) => S.channels.find((c) => c.id === id) || null;
  I.channelName = (id) => (I.channel(id) || {}).nhan || id || "";
  I.learnChannels = (channels) => {
    if (!Array.isArray(channels) || !channels.length) return;
    S.channels = channels;
    P.learnLogos(channels);
  };
  I.accountOf = (c) => {
    const id = c.channel_account_id;
    if (id == null || id === "") return null;
    const same = (a) => String(a.id) === String(id) || a.account_key === id;
    return S.accounts.find((a) => same(a) && a.channel === c.channel) || S.accounts.find(same) || null;
  };
  I.accountName = (c) => c.account_name || (I.accountOf(c) || {}).label || "";
  /* "*" while the owner looks at every brain. */
  I.brainKey = () => (S.allBrains ? "*" : P.brain.current() || "");

  let accountTurn = 0;
  I.reloadAccounts = () => {
    const turn = ++accountTurn, brain = I.brainKey();
    const ask = api("/channels/accounts?" + new URLSearchParams(
      S.allBrains ? { brain: P.brain.current() || "", tat_ca: 1 } : { brain }), { signal: I.turn() })
      .then((res) => {
        if (turn !== accountTurn || brain !== I.brainKey()) return;
        const before = JSON.stringify(S.accounts);
        S.accounts = res.accounts || [];
        S.loaded = true;
        I.learnChannels(res.channels);
        I.page.accountsChanged(before !== JSON.stringify(S.accounts));
      });
    S.ready = ask.catch(() => {});
    return ask;
  };

  // ---- Who looks after a chat, and why
  const WHO = ["you", "ai", "owner"];
  const WHY = ["ai", "bot_off", "bot_off_waiting", "draft_mode", "draft_ready", "no_bot", "no_bot_wanted",
    "not_allowed", "waiting", "waiting_you", "you"];
  I.who = (c) => (WHO.includes(c.who) ? c.who : "log");
  I.whoName = (c) => t("ib.who_" + I.who(c));
  I.whoSentence = (c) => {
    if (c.who_code === "pending") return t("ib.wc_pending", { n: Math.max(1, Number(c.ai_pending) || 1) });
    if (c.who_code === "ai" && c.chat_type === "group" && ["mention", "auto", "always"].includes(c.reply_when)) {
      return t("ib.wc_ai_group", { khi: t("ib.khi_" + c.reply_when) });
    }
    return t("ib.wc_" + (WHY.includes(c.who_code) ? c.who_code : "not_allowed"));
  };

  // ---- Small shared drawings
  const COLORS = I.tagColors = ["gray", "red", "orange", "yellow", "green", "teal", "blue", "purple", "pink"];
  I.tagHtml = (g) => h`<span class="hthoai-nhan" data-c="${COLORS.includes(g.color) ? g.color : "gray"}" title="${g.name}">${g.name}</span>`;
  I.tagsHtml = (tags, max) => {
    const all = tags || [], rest = all.slice(max);
    return [all.slice(0, max).map(I.tagHtml),
      rest.length > 0 && h`<span class="hthoai-nhan-them" title="${rest.map((g) => g.name).join(", ")}">+${rest.length}</span>`];
  };
  I.chatName = (c) => c.title || c.customer_name || String(c.external_chat_id || c.id || "");
  const initial = I.initial = (name) => (Array.from(String(name || "").trim())[0] || "?").toLocaleUpperCase();
  I.avatar = (c, name = I.chatName(c), dot = false) => {
    const group = c.chat_type === "group";
    return h`<span class="hthoai-muc-anhdd2${group && " g"}" aria-hidden="true">${group ? ic("users") : initial(name)}<span class="hthu-kl">${I.kindLogo(c, 21)}</span>${dot && h`<span class="ht-item-ava-dot"></span>`}</span>`;
  };
  I.linkTo = (href) => (/^https:\/\/[^\s]+$/i.test(String(href || "")) ? String(href) : "");

  I.copy = async (text) => {
    try {
      await root.navigator.clipboard.writeText(text);
      return true;
    } catch (_) { /* no clipboard on a plain http page: try the old way */ }
    const box = document.createElement("textarea");
    box.value = text;
    box.style.position = "fixed";
    document.body.appendChild(box);
    let ok = false;
    keepFocus(() => {
      box.select();
      try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
      box.remove();
    });
    return ok;
  };

  // ---- Short notice at the bottom of the page
  I.TOAST_MS = 6000;
  let toastTimer = 0;
  I.hideToast = (only) => {
    const el = document.getElementById("ibToast");
    if (!el || (only && el.__token !== only)) return;
    clearTimeout(toastTimer);
    el.remove();
  };
  /* `undo`: a function, or {label, run}. `hold`: stays until hidden by the token returned. */
  I.toast = (words, undo, hold) => {
    I.hideToast();
    const el = document.createElement("div");
    el.id = "ibToast";
    el.className = "hthu-bao2";
    el.setAttribute("role", "status");
    const run = typeof undo === "function" ? undo : undo && undo.run;
    el.innerHTML = String(h`<span>${words}</span>${run && h`<button type="button">${undo.label || t("ib.undo")}</button>`}`);
    if (run) I.on(el.querySelector("button"), "click", () => { I.hideToast(el.__token); run(); });
    document.body.appendChild(el);
    el.__token = {};
    if (!hold) toastTimer = setTimeout(() => I.hideToast(el.__token), I.TOAST_MS);
    return el.__token;
  };
})(typeof window === "undefined" ? globalThis : window);
