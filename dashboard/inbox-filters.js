/* The inbox filters: what is remembered, what is asked of the server, what the chips say. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const KEY = "naota.inbox.filters";

  const CHOICES = {
    status: ["unread", "waiting", "hidden"],
    type: ["group", "private"],
    who: ["you", "ai", "owner"],
    lastBy: ["customer", "ai", "human"],
  };
  const PRESETS = ["today", "yesterday", "d7", "d30", "d90", "last_month", "week", "month"];
  const FLAGS = ["contact", "pinned"];
  const ID = /^[\p{L}\p{N}_.:@+-]+$/u;

  const empty = () => ({
    bot: "", status: "", type: "", channel: "", contact: "", who: "",
    accs: [], tagsAny: [], tagsNone: [], when: null, lastBy: "", pinned: "",
  });

  const text = (v) => (typeof v === "string" || typeof v === "number" ? String(v) : "");
  const listOf = (v, ok) => (Array.isArray(v) ? [...new Set(v.map(text).filter((x) => ok.test(x)))] : []);

  function cleanWhen(w) {
    if (!w || typeof w !== "object") return null;
    if (PRESETS.includes(w.preset)) return { preset: w.preset };
    const day = (d) => typeof d === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d) && I.ports.dates.valid(d);
    if (!day(w.from) || !day(w.to)) return null;
    return w.from <= w.to ? { from: w.from, to: w.to } : { from: w.to, to: w.from };
  }

  /* Turns anything found in storage into usable filters. Each bad value is dropped alone. */
  function clean(saved) {
    const s = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
    const f = empty();
    for (const [k, allowed] of Object.entries(CHOICES)) if (allowed.includes(s[k])) f[k] = s[k];
    for (const k of FLAGS) if (["1", 1, true].includes(s[k])) f[k] = "1";
    for (const k of ["bot", "channel"]) if (ID.test(text(s[k]))) f[k] = text(s[k]);
    f.accs = listOf(s.accs, ID);
    f.tagsAny = listOf(s.tagsAny, /^\d+$/);
    f.tagsNone = listOf(s.tagsNone, /^\d+$/);
    f.when = cleanWhen(s.when);

    // Older versions kept one tag, and mixed "who" and "contact" into the status.
    const oldTag = text(s.tag);
    if (/^\d+$/.test(oldTag) && !f.tagsAny.includes(oldTag)) f.tagsAny.push(oldTag);
    if (s.status === "contact") f.contact = "1";
    f.tagsNone = f.tagsNone.filter((id) => !f.tagsAny.includes(id));   // both at once matches nothing
    const chosen = s.who === "" || CHOICES.who.includes(s.who);
    if (!chosen) f.who = s.status === "human" ? "owner" : "you";
    return f;
  }

  function load() {
    try { return clean(JSON.parse(root.localStorage.getItem(KEY))); } catch (_) { return clean(null); }
  }
  function save(f) {
    try { root.localStorage.setItem(KEY, JSON.stringify(f)); } catch (_) { /* storage blocked: lives in the page only */ }
  }

  /* The question for GET /conversations. `accs` are the ticked accounts that still exist. */
  function query(f, { q = "", limit, offset = 0, brain = "", accs = f.accs, skipChannels = false }) {
    const p = new URLSearchParams();
    const add = (k, v) => { if (v !== "" && v != null) p.set(k, v); };
    add("limit", limit);
    add("offset", offset || "");
    add("q", q.trim());
    add("brain", brain);
    add("bot_id", f.bot);
    add("status", f.status === "waiting" ? "need_reply" : f.status);
    if (f.status === "waiting") add("sort", "waiting");
    add("chat_type", f.type);
    add("channel", f.channel);
    add("has_contact", f.contact);
    add("who", f.who);
    add("account_ids", accs.join(","));
    add("tags_any", f.tagsAny.join(","));
    add("tags_none", f.tagsNone.join(","));
    const days = f.when && I.ports.dates.range(f.when);   // worked out on every ask: "today" moves
    if (days) { add("from", days.from); add("to", days.to); }
    add("last_by", f.lastBy);
    add("pinned", f.pinned);
    if (skipChannels) add("channels", "0");
    return p.toString();
  }

  const PANEL = ["when", "tagsAny", "tagsNone", "type", "bot", "status", "lastBy", "contact", "pinned"];
  const isOn = (v) => (Array.isArray(v) ? v.length > 0 : !!v);

  /* How many values of these fields are on. */
  const count = (f, keys = PANEL) => keys.reduce((n, k) => n + (Array.isArray(f[k]) ? f[k].length : isOn(f[k]) ? 1 : 0), 0);

  function clearPanel(f) {
    const none = empty();
    for (const k of PANEL) f[k] = none[k];
  }

  /* Takes one value off, as its chip does. */
  function drop(f, k, v) {
    if (Array.isArray(f[k])) f[k] = f[k].filter((x) => x !== v);
    else f[k] = empty()[k];
  }

  function chips(f, { tags = [], bots = [] }) {
    const { t } = I, out = [];
    const add = (k, v, words) => out.push({ k, v, text: words });
    const tagName = (id) => (tags.find((g) => String(g.id) === id) || { name: "#" + id }).name;
    if (f.channel) add("channel", f.channel, I.channelName(f.channel));
    if (f.when) add("when", "", t("ib.fc_time", { t: I.ports.dates.label(f.when) }));
    for (const id of f.tagsAny) add("tagsAny", id, t("ib.fc_tag", { t: tagName(id) }));
    for (const id of f.tagsNone) add("tagsNone", id, t("ib.fc_notag", { t: tagName(id) }));
    if (f.type) add("type", f.type, t("ib.fc_" + f.type));
    if (f.bot === "-") add("bot", f.bot, t("ib.fc_nobot"));
    else if (f.bot) add("bot", f.bot, t("ib.fc_bot", { bot: (bots.find((b) => String(b.id) === f.bot) || { name: f.bot }).name }));
    if (f.status) add("status", f.status, t("ib.fc_st_" + f.status));
    if (f.lastBy) add("lastBy", f.lastBy, t("ib.fc_last_" + f.lastBy));
    if (f.contact) add("contact", "1", t("ib.fc_contact"));
    if (f.pinned) add("pinned", "1", t("ib.fc_pinned"));
    return out;
  }

  /* The mobile number in what was typed, written 0xxxxxxxxx; empty while it is incomplete. */
  function phoneIn(typed) {
    const m = /^(?:0|84)([35789]\d{8})$/.exec(String(typed || "").trim().replace(/^\+/, "").replace(/[\s.()-]/g, ""));
    return m ? "0" + m[1] : "";
  }

  /* The lines under the search box: what Zalo knows about that number. */
  function phoneLines(phone, lookup) {
    const { t } = I;
    if (!phone) return [];
    if (!lookup) return [t("ht.sdt_dang_tim", { so: phone })];
    const results = lookup.results || [], out = [];
    if (!results.length) return [];      // no account to ask with, so nothing is known either way
    let known = false;
    for (const r of results) {
      if (r.error) { out.push(t("ht.sdt_loi", { tk: r.account_label, loi: r.error })); continue; }
      if (!r.uid && !r.has_chat) continue;
      known = true;
      const who = { so: phone, ten: r.name || t("ht.sdt_nguoi"), tk: r.account_label };
      if (!r.has_chat) out.push(t("ht.sdt_chua_chat", who));
      else if (!r.shown) out.push(t("ht.sdt_bi_loc", who));
    }
    if (!known && !out.length) out.push(t("ht.sdt_khong_co", { so: phone }));
    return out;
  }

  I.filters = { empty, clean, load, save, query, count, clearPanel, drop, chips, phoneIn, phoneLines, PRESETS };
})(typeof window === "undefined" ? globalThis : window);
