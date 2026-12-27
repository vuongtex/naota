/* Usage page. The whole page is one string built from state; one set of listeners on the frame.
   What the owner is typing lives in state, so drawing again never loses it. */
(function () {
  "use strict";
  const win = typeof window !== "undefined" ? window : globalThis;

  const PERIODS = [["today", "hom_nay"], ["yesterday", "hom_qua"], ["this_week", "tuan_nay"],
    ["last_week", "tuan_truoc"], ["this_month", "thang_nay"], ["last_month", "thang_truoc"],
    ["last_3_months", "ba_thang"], ["this_year", "nam_nay"]];
  const FILTERS = [["", null], ["claude", "Claude Code"], ["codex", "ChatGPT"], ["api", "API"]];
  const ENGINES = {
    claude: ["Claude Code", "var(--accent)"], codex: ["ChatGPT/Codex", "var(--green)"],
    api: ["API (OpenRouter...)", "var(--link-ink)"], "grok-cli": ["Grok Build", "var(--accent)"],
    "antigravity-cli": ["Antigravity CLI", "var(--accent)"], local: ["Ollama (Local)", "var(--accent)"],
  };
  const MARK_ICONS = { muc: "zap", model: "brain", ngan_sach: "shield" };
  const NUMBER_FIELDS = ["gia_goi_thang_usd", "ngan_sach_thang_usd", "tran_5h"];

  const state = {
    root: null, period: "this_month", provider: "", levelsOpen: false, formOpen: false,
    draft: {},            // what is typed in the budget form and not saved
    notice: null,         // {place: "level"|"budget", tone: "ok"|"plain"|"bad", text}
    levels: null, loops: null, keepWarm: null, sharedRead: false,
    levelBusy: false, saving: false, scanning: null, failure: null,
  };
  const memory = new Map(); // "period|provider" -> {summary, insights, overview, hours, turn}
  let turn = 0;             // number of the newest reading round

  /* ---------- text and numbers ---------- */

  const num = (value) => (Number.isFinite(Number(value)) ? Number(value) : 0);
  const list = (value) => (Array.isArray(value) ? value : []);
  const obj = (value) => (value && typeof value === "object" && !Array.isArray(value) ? value : {});
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const t = (key, vars) => (typeof win.t === "function" ? win.t(key, vars) : key);
  const te = (key, vars) => esc(t(key, vars));

  /** A translated sentence with some parts as HTML: escaped first, HTML put in after. */
  function rich(key, html, vars) {
    const names = Object.keys(html);
    const slots = Object.fromEntries(names.map((name, i) => [name, `@@${i}@@`]));
    return te(key, { ...vars, ...slots }).replace(/@@(\d+)@@/g, (all, i) => html[names[i]] ?? all);
  }
  const bold = (text) => `<b>${esc(text)}</b>`;
  const locale = () => {
    try { return win.NaotaI18n.locale() || undefined; } catch { return undefined; }
  };
  const whole = (value) => num(value).toLocaleString(locale(), { maximumFractionDigits: 0 });
  const pct = (value) => Math.round(num(value));

  function tok(value) {
    const n = num(value);
    for (const [size, unit] of [[1e9, "B"], [1e6, "M"], [1e3, "k"]]) {
      if (n >= size * 0.9995) return (n / size < 9.95 ? (n / size).toFixed(1) : (n / size).toFixed(0)) + unit;
    }
    return String(Math.round(n));
  }
  function usd(value) {
    const n = num(value);
    if (n > 0 && n < 0.01) return "<$0.01";
    return n >= 999.995 ? "$" + n.toLocaleString("en-US", { maximumFractionDigits: 0 }) : "$" + n.toFixed(2);
  }
  const modelName = (name) => String(name ?? "").split("/").pop().replace(/^(claude|gpt)-/, "").slice(0, 26);
  const engine = (name) => (Object.hasOwn(ENGINES, name) ? ENGINES[name] : [String(name ?? ""), "var(--accent)"]);
  const shortDay = (day) => String(day ?? "").split("-").slice(1).reverse().map(Number).join("/");
  const icon = (name, cls) => (typeof win.ic === "function" ? win.ic(name, { cls: cls || "hinh-nho5" }) : "");

  const info = {
    btn: () => (win.NaotaInfo ? win.NaotaInfo.btn(t("info.more")) : ""),
    body: (html) => (win.NaotaInfo ? win.NaotaInfo.body(html) : `<div class="chuthich-than">${html}</div>`),
    pair: (html) => (win.NaotaInfo ? win.NaotaInfo.pair(html, t("info.more")) : info.body(html)),
  };

  /* ---------- talking to the server ---------- */

  class HttpError extends Error {
    constructor(status, body) { super("http"); this.status = status; this.body = body; }
  }
  async function call(url, options) {
    const reply = await win.fetch(url, options);
    if (!reply.ok) throw new HttpError(reply.status, await reply.json().catch(() => null));
    return reply.json();
  }
  const optional = (url) => call(url).catch(() => null);
  const post = (url, fields) => call(url, { method: "POST", body: fields && new URLSearchParams(fields) });
  /** A reason the server wrote for people; never a raw browser error. */
  const reasonOf = (body) => [obj(body).error, obj(body).detail].find((text) => typeof text === "string" && text) || "";

  const keyNow = () => `${state.period}|${state.provider}`;
  const onScreen = (root) => !!root && state.root === root && root.isConnected !== false;

  async function readShared() {
    const [levels, brains, warm] = await Promise.all(
      [optional("/runtime/muc"), optional("/viec/all"), optional("/cache-keepwarm")]);
    state.levels = levels ?? state.levels;
    if (brains) takeLoops(brains);
    state.keepWarm = warm ? !!warm.enabled : state.keepWarm;
    state.sharedRead = true;
  }
  function takeLoops(answer) {
    state.loops = list(obj(answer).brains).flatMap((brain) =>
      list(obj(brain).loops).map((loop) => ({ ...obj(loop), brain: brain.path, brainName: brain.name })));
  }

  /** Read everything at once and draw. Returns whether the main numbers arrived. */
  async function load(root) {
    const mine = ++turn, key = keyNow(), period = encodeURIComponent(state.period);
    if (memory.has(key)) draw(false); else drawWaiting();
    const shared = state.sharedRead ? null : readShared();
    const main = call(`/usage/summary?period=${period}&provider=${encodeURIComponent(state.provider)}&refresh=0`)
      .then((summary) => {
        if (!summary || typeof summary !== "object" || Array.isArray(summary)) throw new Error("shape");
        return { summary };
      }).catch((error) => ({ error }));
    const [{ summary, error }, insights, overview, hours] = await Promise.all([main,
      optional(`/usage/insights?period=${period}`), optional(`/usage/tong-quan?period=${period}`),
      optional("/usage/theo-gio"), shared]);
    if (summary && mine > (memory.get(key)?.turn ?? 0)) memory.set(key, { summary, insights, overview, hours, turn: mine });
    // A late answer for another choice stays in memory only.
    if (onScreen(root) && key === keyNow() && (mine === turn || summary)) {
      state.failure = summary || memory.has(key) ? null : error;
      if (state.failure) drawFailure(); else draw(true);
    }
    return !!summary;
  }

  /** One scan at a time, whoever asks. */
  function scan() {
    if (!state.scanning) {
      state.scanning = post("/usage/refresh").catch(() => null).then((found) => {
        state.scanning = null;
        return found;
      });
      labelRefresh();
    }
    return state.scanning;
  }
  const isNews = (found) => ["claude_files", "codex_files", "api_events", "quet_lai"].some((name) => !!obj(found)[name]);
  const refreshLabel = () => t(state.scanning ? "usage.dang_quet" : "noti.refresh");
  function labelRefresh() {
    const button = state.root?.querySelector?.('[data-act="refresh"]');
    if (!button) return;
    button.textContent = refreshLabel();
    button.setAttribute?.("aria-busy", String(!!state.scanning));
  }

  async function open(root) {
    if (!(await load(root)) || !onScreen(root)) return;
    const found = await scan(); // only now: together they would slow the first numbers down
    if (!onScreen(root)) return;
    if (isNews(found)) await load(root); else labelRefresh();
  }

  /* ---------- what the owner does ---------- */

  function say(place, tone, text) { state.notice = { place, tone, text }; }

  const actions = {
    retry: () => open(state.root),
    async refresh() {
      if (state.scanning) return;
      const root = state.root;
      await scan();
      if (onScreen(root)) { labelRefresh(); await load(root); }
    },
    filter(target) {
      if (state.provider === target.dataset.value) return;
      state.provider = target.dataset.value;
      return load(state.root);
    },
    levels() { state.levelsOpen = !state.levelsOpen; draw(true); },
    async level(target) {
      if (state.levelBusy) return;
      const root = state.root, id = target.dataset.value;
      state.levelBusy = true;
      draw(false);
      try {
        const reply = obj(await post("/runtime/preset", { level: id }));
        if (reply.ok === false || !Object.hasOwn(reply, "ok")) throw new HttpError(200, reply);
        const known = list(obj(state.levels).danh_sach).find((row) => row.id === id);
        const name = reply.nhan || obj(known).nhan || id;
        say("level", "ok", [t("usage.muc.ok", { ten: name }), ...list(reply.canh_bao)].join(" "));
        state.levels = (await optional("/runtime/muc")) ?? state.levels;
      } catch (error) {
        const reason = reasonOf(error.body);
        say("level", "bad", reason ? `${t("usage.muc.err2")} ${reason}` : t("usage.muc.err"));
      }
      state.levelBusy = false;
      if (!onScreen(root)) return;
      if (state.notice?.tone === "ok") await load(root); else draw(true);
    },
    form() { state.formOpen = !state.formOpen; state.draft = {}; draw(true); },
    async save() {
      if (state.saving) return;
      const root = state.root, now = formValues(), fields = {};
      for (const name of NUMBER_FIELDS) fields[name] = String(now[name]).trim() || "0";
      fields.tu_phanh = now.tu_phanh ? "1" : "0";
      // A chat address chosen elsewhere is kept as long as the box stays ticked.
      const address = savedValues().address;
      fields.bao_cao_tuan = !now.bao_cao_tuan ? "off" : address && address !== "auto" ? address : "auto";
      state.saving = true;
      draw(false);
      let failure = "";
      try {
        const reply = obj(await post("/usage/ngan-sach", fields));
        if (reply.ok !== true) throw new HttpError(200, reply);
        const warnings = list(reply.canh_bao).filter(Boolean);
        state.notice = null;
        if (warnings.length) say("budget", "plain", warnings.join(" "));
        state.formOpen = false;
        state.draft = {};
      } catch (error) {
        failure = error instanceof HttpError ? reasonOf(error.body) || t("usage.ns.err_tu_choi") : t("usage.err.tai");
        say("budget", "bad", `${t("usage.ns.err")} ${failure}`);
      }
      state.saving = false;
      if (!onScreen(root)) return;
      if (failure) draw(true); else await load(root);
    },
    models() {
      try { win.Alpine.store("nav").go("models"); } catch { /* this app has no such page store */ }
    },
    async loop(target) {
      const root = state.root, loop = list(state.loops)[Number(target.dataset.value)];
      if (!loop || target.disabled) return;
      target.disabled = true;
      try {
        await post("/loops/toggle", { slug: loop.slug ?? "", brain: loop.brain ?? "" });
        const brains = await optional("/viec/all");
        if (brains) takeLoops(brains);
        if (onScreen(root)) draw(true);
      } catch { /* the button works again below */ }
      target.disabled = false;
    },
  };

  const changes = {
    period(target) { state.period = target.value; return load(state.root); },
    async warm(target) {
      const before = state.keepWarm;
      state.keepWarm = target.checked;
      try {
        const reply = await call("/cache-keepwarm", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: target.checked }) });
        state.keepWarm = !!obj(reply).enabled;
      } catch { state.keepWarm = before; }
      target.checked = !!state.keepWarm;
      const shown = state.root?.querySelector?.('[data-change="warm"]'); // may have been drawn again meanwhile
      if (shown) shown.checked = !!state.keepWarm;
    },
    draft(target) { state.draft[target.name] = target.type === "checkbox" ? target.checked : target.value; },
  };

  const bound = new WeakSet();
  function listen(root) {
    if (bound.has(root)) return;
    bound.add(root);
    const on = (type, attribute, table) => root.addEventListener(type, (event) => {
      const target = event.target?.closest?.(`[data-${attribute}]`);
      if (target && state.root === root) return table[target.dataset[attribute]]?.(target);
    });
    on("click", "act", actions);
    on("change", "change", changes);
    on("input", "change", { draft: changes.draft });
  }

  /* ---------- budget form values ---------- */

  function savedValues() {
    const view = obj(memory.get(keyNow())?.overview), money = obj(obj(view.tien).goi);
    const address = typeof view.bao_cao_tuan === "string" ? view.bao_cao_tuan : "";
    return {
      gia_goi_thang_usd: money.gia_thang_usd || "", ngan_sach_thang_usd: obj(view.ngan_sach).tran || "",
      tran_5h: obj(view.cua_so).tran_khai || "", tu_phanh: !!obj(view.ngan_sach).tu_phanh,
      bao_cao_tuan: !!address, address,
    };
  }
  const formValues = () => ({ ...savedValues(), ...state.draft });

  /* ---------- small pieces ---------- */

  const section = (key, extra) => `<h3 class="ud-sec">${te(key)}${extra || ""}</h3>`;
  const bar = (share, color, least) => `<span class="ud-bar"><i style="width:${
    Math.min(Math.max(num(share) * 100, least || 0), 100).toFixed(1)}%;background:${color}"></i></span>`;
  const table = (heads, rows, kinds) => {
    const cls = (i) => (kinds[i] ? ` class="ud-${kinds[i]}"` : "");
    return `<div class="ud-wrap"><table class="ud-table"><thead><tr>${
      heads.map((head, i) => `<th${cls(i)}>${head}</th>`).join("")}</tr></thead><tbody>${
      rows.map((row) => `<tr>${row.map((cell, i) => `<td${cls(i)}>${cell}</td>`).join("")}</tr>`).join("")
    }</tbody></table></div>`;
  };
  const empty = () => `<p class="ud-none">${te("usage.chua_du_lieu")}</p>`;
  const notice = (place) => (state.notice?.place === place
    ? `<div class="ud-note ud-note-${state.notice.tone}" role="status">${esc(state.notice.text)}</div>` : "");
  const toneOf = (share) => (share >= 0.9 ? "bad" : share >= 0.7 ? "near" : "good");
  const INK = { good: "var(--green)", near: "var(--accent-ink)", bad: "var(--red)", plain: "var(--text)" };
  const FILL = { good: "var(--green)", near: "var(--accent)", bad: "var(--red)", plain: "var(--accent-solid)" };

  /* ---------- K1 saving level ---------- */

  function levelStrip() {
    const data = obj(state.levels), levels = list(data.danh_sach);
    if (!levels.length) return "";
    const costs = obj(obj(data.uoc_tinh).muc), current = levels.find((level) => level.id === data.muc);
    const cost = obj(costs[data.muc]), open = state.levelsOpen;
    const perTurn = (row) => te("usage.token_moi_luot", { n: whole(row.token_moi_request) });
    let html = `<div class="ud-levels"><button type="button" class="ud-strip" data-act="levels" data-key="levels" aria-expanded="${
      open}">${icon("zap", "hinh-nho5 hinh-nhan5")}<span class="ud-strip-say">${
      rich("usage.muc.strip", { ten: bold(obj(current).nhan || data.muc) })}${
      cost.phan_tram ? ` <b class="ud-accent">-${pct(cost.phan_tram)}%</b>` : ""}${
      cost.token_moi_request ? ` · ${perTurn(cost)}` : ""}</span><span class="ud-strip-end">${
      te(open ? "usage.muc.thu_lai" : "usage.muc.doi")}${icon(open ? "chevron-up" : "chevron-down")}</span></button>`;
    if (!open) return `${html}${notice("level")}</div>`;
    html += `<div class="ud-level-grid${state.levelBusy ? " ud-busy" : ""}">${levels.map((level) => {
      const row = obj(costs[level.id]), on = level.id === data.muc;
      return `<button type="button" class="ud-level${on ? " ud-on" : ""}" data-act="level" data-value="${esc(level.id)
        }" data-key="level-${esc(level.id)}" aria-pressed="${on}"${state.levelBusy ? " disabled" : ""}><span class="ud-level-top"><b>${
        esc(level.nhan)}</b>${level.id !== "off" && row.phan_tram ? `<b class="ud-accent">-${pct(row.phan_tram)}% token</b>` : ""
        }</span>${row.token_moi_request ? `<span class="ud-level-cost">${perTurn(row)}</span>` : ""
        }<span class="ud-level-text">${esc(row.ghi_chu || level.mo_ta)}</span>${
        row.ap_dung === false ? `<span class="ud-level-na">${te("usage.muc.na")}</span>` : ""}${
        on ? `<span class="ud-pill">${te("usage.muc.dang_dung")}</span>` : ""}</button>`;
    }).join("")}</div>${notice("level")}${measured(data)}${
      info.pair(rich("usage.muc.note", { tat: `<b>${te("usage.muc.tat")}</b>` }))}`;
    if (!data.tu_chon) html += `<p class="thongke-muc3-chua3">${te("usage.muc.chua_chon")}</p>`;
    return `${html}</div>`;
  }

  /** What was really counted, and next to it what is only an estimate. */
  function measured(data) {
    const real = obj(data.do_duoc), money = obj(real.tien), hours = { gio: whole(real.gio_do) };
    if (!real.du_du_lieu) return "";
    const cell = (label, value, sub, color) => `<div><span class="ud-m-label">${te(label)}</span><b class="ud-m-value"${
      color ? ` style="color:${color}"` : ""}>${esc(value)}</b><span class="ud-m-sub">${sub}</span></div>`;
    let html = `<div class="ud-measure">${
      cell("usage.muc.day_du", tok(real.tb_cu), te("usage.muc.do_sub", { count: num(real.so_luot_cu) }))}${
      cell("usage.muc.khi_tk", tok(real.tb_moi), te("usage.muc.do_sub", { count: num(real.so_luot_moi) }))}${
      cell("usage.muc.giam", `${pct(real.phan_tram)}%`, te("usage.muc.do_trong", hours), "var(--accent-ink)")}</div>`;
    if (!real.token_tiet_kiem) return html;
    const source = { tay: "usage.gia.tay", bang: "usage.gia.bang" }[money.nguon_gia] || "usage.gia.pho_bien";
    const code = (text) => `<code>${text}</code>`;
    const parts = [rich("usage.tien.note", {
      do_duoc: `<b>${te("usage.tien.do_duoc")}</b>`, uoc_luong: `<b>${te("usage.tien.uoc_luong")}</b>`,
    }, { ...hours, cach: t(source), gia: String(num(money.gia_1m_usd)) })];
    if (onPlan(obj(data.engine))) parts.push(rich("usage.tien.thue_bao", { goi: `<b>${te("usage.tien.goi")}</b>` }));
    parts.push(rich("usage.tien.hop_dong", { a: code("gia_input_1m"), b: code("settings.json"), c: code("model") }));
    html += `<div class="ud-measure ud-measure-money">${
      cell("usage.tk.tieu_de", tok(real.token_tiet_kiem), te("usage.tien.token_trong_gio", hours))}${
      cell("usage.tien.theo_nhip", tok(real.token_thang), te("usage.tien.token_thang"))}${
      cell("usage.tien.quy_ra_tien", `~${usd(money.usd_thang)}`, te("usage.tien.moi_thang_gia_api"), "var(--accent2)")}</div>${
      info.pair(parts.join(" "))}`;
    return html;
  }
  const onPlan = (data) => data.thue_bao === true || data.loai === "Gói thuê bao";

  /* ---------- K2 to K5 ---------- */

  function toolbar() {
    return `<div class="ud-tools"><span class="ud-select"><select data-change="period" data-key="period" aria-label="${
      te("usage.ky.chon")}">${PERIODS.map(([id, key]) => `<option value="${id}"${
      id === state.period ? " selected" : ""}>${te(`usage.ky.${key}`)}</option>`).join("")
    }</select></span><span class="ud-filters" role="group">${FILTERS.map(([id, name]) => {
      const on = id === state.provider;
      return `<button type="button" data-act="filter" data-value="${id}" data-key="filter-${id}" aria-pressed="${on}"${
        on ? ' class="ud-on"' : ""}>${name ? esc(name) : te("studio.all")}</button>`;
    }).join("")}</span><button type="button" class="ud-refresh" data-act="refresh" data-key="refresh" aria-busy="${
      !!state.scanning}">${esc(refreshLabel())}</button></div>`;
  }

  function headline(view) {
    const saved = obj(view.tiet_kiem), hints = [];
    if (saved.suy_doan && num(saved.token) > 0) hints.push(te("usage.hero.suy_doan"));
    if (!num(obj(obj(view.tien).goi).gia_thang_usd)) hints.push(te("usage.hero.khai_gia_goi"));
    return `<div class="ud-hero"><p>${esc(view.cau)}</p>${
      hints.length ? `<p class="ud-hero-sub">${hints.join(" ")}</p>` : ""}</div>`;
  }

  const box = (iconName, title, value, tone, lines) => `<div class="ud-box"><span class="ud-box-title">${
    icon(iconName)}${te(title)}</span><b class="ud-big" style="color:${INK[tone]}">${esc(value)}</b>${lines.join("")}</div>`;
  const line = (html, cls) => `<span class="ud-line${cls ? ` ${cls}` : ""}">${html}</span>`;

  function moneyBox(view) {
    const budget = obj(view.ngan_sach), real = obj(obj(view.tien).that), lines = [];
    let value = real.usd, tone = "plain";
    if (budget.co) {
      tone = { het: "bad", sap_het: "near" }[budget.muc_do] || "good";
      value = budget.da_tieu;
      lines.push(bar(budget.ty_le, FILL[tone]));
      lines.push(line(te("usage.tien.tren_tran", { tran: usd(budget.tran), con: usd(budget.con) })
        + (budget.du_bao_vuot ? `. ${te("usage.tien.se_vuot")}` : "")));
    } else {
      const name = String(view.ten_ky || t("usage.tien.ky_nay")).toLowerCase();
      lines.push(line(`${esc(name)}, ${te("usage.tien.tien_that")}${
        num(real.usd) > 0 ? ` ${te("usage.tien.nhanh_api")}` : `, ${te("usage.tien.chua_tran")}`}`));
    }
    const left = obj(real.openrouter).remaining;
    if (Number.isFinite(left)) {
      lines.push(line(rich("usage.tien.or_con", { tien: `<b style="color:var(--green)">${esc(usd(left))}</b>` })));
    }
    if (obj(budget.dang_phanh).bat) lines.push(line(te("usage.tien.dang_phanh"), "ud-accent"));
    lines.push(`<button type="button" class="ud-small" data-act="form" data-key="form" aria-expanded="${state.formOpen}">${
      te(state.formOpen ? "common.close" : "usage.tien.dat_ns")}</button>`);
    return box("shield", "usage.tien.tieu_de", usd(value), tone, lines);
  }

  function capBox(view) {
    const window5 = obj(view.cua_so), used = num(window5.tokens), cap = num(window5.tran_khai), lines = [];
    const plan = obj(view.engine), apiKey = Object.keys(plan).length && !onPlan(plan)
      ? [line(te("usage.tran.api_key"))] : [];
    if (cap > 0) {
      const share = used / cap, tone = toneOf(share);
      return box("chart-column", "usage.tran.tieu_de", `${Math.min(pct(share * 100), 100)}%`, tone, [
        bar(share, FILL[tone]), line(`${esc(tok(used))} ${te("usage.tran.tren_khai", { tran: tok(cap) })}`), ...apiKey]);
    }
    // Without a cap the only yardstick is the owner's own record, so nothing here is good or bad.
    const peak = num(window5.dinh), share = peak ? used / peak : 0;
    const compare = !peak ? te("usage.tran.chua_du_ls") : share >= 0.99 ? te("usage.tran.ban_nhat")
      : te("usage.tran.so_dinh", { pc: `${pct(share * 100)}%`, dinh: tok(peak) });
    lines.push(bar(share, FILL.plain), line(`${te("usage.tran.trong_5h")} ${compare}`), line(te("usage.tran.khai_tran")));
    return box("chart-column", "usage.tran.tieu_de", tok(used), "plain", [...lines, ...apiKey]);
  }

  function savedBox(view) {
    const saved = obj(view.tiet_kiem);
    if (!saved.du_du_lieu) {
      return box("sparkles", "usage.tk.tieu_de", "-", "plain",
        [line(te(saved.khong_do_duoc ? "usage.tk.chinh_tay" : "usage.tk.chua_luot"))]);
    }
    return box("sparkles", "usage.tk.tieu_de", tok(saved.token), "near", [
      line(`${te("usage.tk.qua_luot", { count: num(saved.so_luot) })} ${
        rich("usage.tk.che_do", { ten: bold(saved.nhan_muc) }, { pc: pct(saved.phan_tram) })}`),
      line(rich("usage.tk.quy_gia", { tien: bold(usd(obj(saved.tien).usd)) }))]);
  }

  function budgetForm() {
    const now = formValues();
    const field = (name, label, hint, step) => `<label class="ud-field"><span>${te(label)}</span><input type="number" min="0" step="${
      step}" inputmode="decimal" name="${name}" data-change="draft" data-key="f-${name}" placeholder="${te(hint)}" value="${
      esc(now[name])}"></label>`;
    const tick = (name, label, extra) => `<div class="ud-tick"><label><input type="checkbox" name="${name}" ${
      name === "warm" ? 'data-change="warm"' : 'data-change="draft"'} data-key="f-${name}"${
      (name === "warm" ? state.keepWarm : now[name]) ? " checked" : ""}><span>${te(label)}</span></label>${extra || ""}</div>`;
    return `<div class="ud-form"><div class="ud-fields">${
      field("gia_goi_thang_usd", "usage.ns.gia_goi", "usage.ns.ph_gia_goi", 1)}${
      field("ngan_sach_thang_usd", "usage.ns.tran_api", "usage.ns.ph_tran_api", 1)}${
      field("tran_5h", "usage.ns.tran_5h", "usage.ns.ph_tran_5h", 1000)}</div>${
      tick("tu_phanh", "usage.ns.tu_phanh")}${tick("bao_cao_tuan", "usage.ns.bao_cao_tuan")}${
      tick("warm", "usage.kw.label", info.btn())}${info.body(te("usage.kw.hint"))
      }<div class="ud-buttons"><button type="button" class="ud-save" data-act="save" data-key="save"${
      state.saving ? " disabled" : ""}>${te("common.save")}</button><button type="button" class="ud-small" data-act="form" data-key="cancel">${
      te("common.cancel")}</button>${info.btn()}</div>${
      info.body(rich("usage.ns.hint", { nen: `<b>${te("usage.ns.viec_nen")}</b>` }))}</div>`;
  }

  /* ---------- K6 the last 24 hours ---------- */

  const hourLabels = (rows, cls) => `<div class="ud-hours${cls || ""}">${rows.map((row, i) =>
    `<span>${i % 6 === 0 || i === rows.length - 1 ? `${num(row.gio)}h` : ""}</span>`).join("")}</div>`;
  const axis = (top) => `<div class="ud-axis"><span>${tok(top)}</span><span>${tok(top / 2)}</span><span>0</span></div>`;
  const stack = (row, top) => [["api", ENGINES.api[1]], ["codex", ENGINES.codex[1]], ["claude", ENGINES.claude[1]]]
    .filter(([name]) => num(row[name]) > 0)
    .map(([name, color]) => `<i style="height:${(num(row[name]) / top * 100).toFixed(2)}%;background:${color}"></i>`).join("");

  function windowChart(hours) {
    const rows = list(hours.cua_so), mark = obj(hours.moc), limit = num(mark.tokens);
    const top = 1.1 * Math.max(...rows.map((row) => num(row.tokens)), limit) || 1;
    const now = num(rows[rows.length - 1]?.tokens), share = limit ? now / limit : 0, tone = toneOf(share);
    const color = !limit || tone === "near" ? "var(--accent)" : FILL[tone];
    const x = (i) => ((i + 0.5) / rows.length * 100).toFixed(2), y = (value) => (100 - value / top * 100).toFixed(2);
    const points = rows.map((row, i) => `${x(i)},${y(num(row.tokens))}`).join(" ");
    const pc = pct(share * 100);
    return `<div class="ud-card"><div class="ud-card-top"><b>${te("usage.gio.cs_tieu_de")}</b><b class="ud-card-num" style="color:${
      limit ? INK[tone] : "var(--accent-ink)"}">${tok(now)}${limit ? ` · ${pc}%` : ""}</b></div><div class="ud-plot">${axis(top)
      }<div class="ud-frame"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polygon points="${
      x(0)},100 ${points} ${x(rows.length - 1)},100" style="fill:${color};opacity:.14"/><polyline points="${points
      }" style="fill:none;stroke:${color};stroke-width:2.2px" vector-effect="non-scaling-stroke"/></svg>${
      limit ? `<span class="ud-limit" style="top:${y(limit)}%"><em>${
        te(mark.loai === "tran" ? "usage.gio.moc_tran" : "usage.gio.moc_dinh")} ${tok(limit)}</em></span>` : ""
      }<span class="ud-dot" style="left:${x(rows.length - 1)}%;top:${y(now)}%;background:${color}"></span><div class="ud-cells">${
      rows.map((row) => `<span title="${esc(`${num(row.gio)}h: ${tok(row.tokens)} ${t("usage.gio.trong_5h")}`)}"></span>`).join("")
      }</div></div></div>${hourLabels(rows)}<p class="ud-say">${
      !limit ? te("usage.gio.cs_chua_moc") : te(share >= 0.9 ? "usage.gio.cs_sat" : "usage.gio.cs_on", { pc })}</p></div>`;
  }

  function hourChart(rows) {
    const total = rows.reduce((sum, row) => sum + num(row.total), 0);
    const best = rows.reduce((a, b) => (num(b.total) > num(a.total) ? b : a), rows[0]), top = num(best.total) || 1;
    return `<div class="ud-card"><div class="ud-card-top"><b>${te("usage.gio.g24_tieu_de")}</b><b class="ud-card-num">${
      tok(total)}</b></div><div class="ud-plot"><div class="ud-frame ud-frame-bare"><div class="ud-cells ud-cells-bars">${
      rows.map((row) => `<span title="${esc(`${num(row.gio)}h: ${tok(row.total)} token · ${
        t("usage.gio.luot", { count: num(row.turns) })}`)}">${stack(row, top)}</span>`).join("")}</div></div></div>${
      hourLabels(rows, " ud-hours-bare")}<p class="ud-say">${
      total ? te("usage.gio.g24_dinh", { gio: `${num(best.gio)}h`, tok: tok(best.total) }) : te("usage.gio.g24_trong")}</p></div>`;
  }

  /** Start of the heaviest (or lightest) run of hours around the clock; the earliest start wins a tie. */
  function stretch(hours, length, better) {
    let best = 0, bestSum = null;
    for (let start = 0; start < 24; start++) {
      let sum = 0;
      for (let i = 0; i < length; i++) sum += hours[(start + i) % 24];
      if (bestSum === null || better(sum, bestSum)) { best = start; bestSum = sum; }
    }
    return `${best}h-${(best + length) % 24}h`;
  }

  function busyHours(week) {
    const hours = Array.from({ length: 24 }, (_, i) => num(list(week.tb_moi_gio)[i])), top = Math.max(...hours);
    const step = (value) => (value > 0 ? Math.min(Math.ceil(value / top * 4), 4) : 0), days = num(week.so_ngay);
    const sentence = days ? te("usage.gio.nhiet_cau", { cao: stretch(hours, 3, (a, b) => a > b),
      vang: stretch(hours, 4, (a, b) => a < b), so: days }) : te("usage.gio.nhiet_chua");
    return `<div class="ud-card ud-card-wide"><div class="ud-card-top"><b>${te("usage.gio.nhiet_tieu_de")
      }</b><span class="ud-heat-key">${te("usage.gio.it")}${[1, 2, 3, 4].map((n) => `<i class="ud-heat${n}"></i>`).join("")}${
      te("usage.gio.nhieu")}</span></div><div class="ud-heat">${hours.map((value, i) => `<span class="ud-heat${step(value)}" title="${
      esc(`${i}h: ${t("usage.gio.nhiet_tip", { tok: tok(value) })}`)}">${i}</span>`).join("")}</div><p class="ud-say">${sentence}</p></div>`;
  }

  function lastDay(hours) {
    const rows = list(hours.gio_24);
    if (!rows.length) return "";
    return `${section("usage.gio.sec")}<div class="ud-two-cards">${
      list(hours.cua_so).length ? windowChart(hours) : ""}${hourChart(rows)}${busyHours(obj(hours.nhiet_7))}</div>`;
  }

  /* ---------- K7 to K9 ---------- */

  function cards(summary, view) {
    const kpi = obj(summary.kpi), forecast = obj(view.du_bao), delta = kpi.delta_pct;
    const card = (label, value, sub, extra) => `<div class="ud-kpi"><span class="ud-kpi-label">${te(label)}${extra || ""
      }</span><b${extra ? ' class="ud-accent"' : ""}>${esc(value)}</b><span class="ud-kpi-sub">${sub}</span></div>`;
    const change = delta === null || delta === undefined ? te("usage.ky_truoc_trong")
      : `<span style="color:var(--${num(delta) >= 0 ? "red" : "green"})">${num(delta) >= 0 ? "▲" : "▼"} ${
        Math.abs(pct(delta))}%</span> ${te("usage.vs_ky_truoc")}`;
    const spared = obj(view.cache).usd;
    return `<div class="ud-kpis">${card("usage.card.tong_token", tok(kpi.tokens), change, info.btn())}${
      card("usage.card.so_luot", whole(kpi.turns), te("usage.token_moi_luot", { n: tok(kpi.avg_per_turn) }))}${
      card("usage.card.cache", Number.isFinite(spared) ? usd(spared) : "-",
        te("usage.card.cache_sub", { pc: `${pct(num(kpi.cache_hit) * 100)}%` }))}${
      card("usage.card.phien", whole(kpi.sessions), te("usage.card.phien_sub", { n: tok(kpi.avg_per_session) }))}${
      forecast.co ? card("usage.card.du_bao", tok(forecast.tokens),
        te("usage.card.con_ngay", { count: num(forecast.con_ngay) })) : ""}</div>${
      info.body(rich("usage.note", { tien_mat: `<b>${te("usage.note_tien_mat")}</b>`,
        quy_doi: `<b>${te("usage.note_quy_doi")}</b>` },
      { tong: t("usage.card.tong_token"), cache: t("usage.card.cache") }))}`;
  }

  /** Label under every day: [text, side], side keeps text inside the frame. */
  function dayLabels(days) {
    const n = days.length, last = n - 1, step = n <= 16 ? 1 : n <= 31 ? 3 : 7;
    const month = n > 62 ? new Intl.DateTimeFormat(locale(), { month: "short", timeZone: "UTC" }) : null;
    return days.map((day, i) => {
      const [, monthNumber, date] = String(day.day).split("-").map(Number);
      if (!month) return [i % step === 0 || i === last ? String(date) : "", i === 0 ? "start" : i === last ? "end" : ""];
      const shown = (date === 1 && (n <= 200 || monthNumber % 2 === 1)) || (i === 0 && date < 20);
      return [shown ? month.format(new Date(`${day.day}T00:00:00Z`)) : "", i > 0 && i > last - n * 0.085 ? "end" : "start"];
    });
  }

  function dayChart(summary, view) {
    const days = list(summary.timeseries).filter((day) => /^\d{4}-\d\d-\d\d$/.test(obj(day).day));
    if (!days.length) return "";
    const top = Math.max(...days.map((day) => num(day.total))) || 1, n = days.length, marks = new Map();
    for (const mark of list(view.moc)) marks.set(mark.day, [...(marks.get(mark.day) || []), mark]);
    const row = (cls, cells) => `<div class="ud-days ${cls}">${cells.join("")}</div>`;
    const labels = dayLabels(days), key = ([, color], name) => `<span><i class="ud-key" style="background:${color}"></i>${name}</span>`;
    return `${section("usage.sec.theo_ngay")}<div class="ud-chart${n > 120 ? " ud-tight" : n > 45 ? " ud-close" : ""
      }" style="--ud-n:${n}">${row("ud-day-bars", days.map((day) => `<span title="${te("usage.chart.tip",
        { ngay: shortDay(day.day), tok: tok(day.total), count: num(day.turns) })}"><span>${stack(day, top)}</span></span>`))}${
      row("ud-day-names", labels.map(([text, side]) => `<span${side ? ` class="ud-${side}"` : ""}>${esc(text)}</span>`))}${
      row("ud-day-marks", days.map((day) => {
        const found = marks.get(day.day);
        return found ? `<span title="${esc(`${shortDay(day.day)}: ${found.map((mark) => mark.nhan).join(" · ")}`)}">${
          icon(MARK_ICONS[found[0].loai] || "info", "ud-mark")}</span>` : "<span></span>";
      }))}</div><div class="ud-legend">${key(ENGINES.claude, "Claude")}${key(ENGINES.codex, "ChatGPT")}${key(ENGINES.api, "API")
      }<span class="ud-legend-marks">${icon("zap", "ud-mark")} ${te("usage.legend.doi_muc")} · ${icon("brain", "ud-mark")} ${te("usage.legend.doi_nao")}</span></div>`;
  }

  function reasons(summary) {
    const waste = obj(summary.waste);
    if (!num(waste.requests)) return "";
    const rows = ["cold", "model_switch", "long"].map((name) => {
      const row = obj(waste[name]);
      return [te(`usage.waste.${name}`), whole(row.count), tok(row.tokens), `${num(row.pct).toFixed(1)}%`];
    });
    return `${section("usage.sec.waste", info.btn())}${info.body(te("usage.waste.hint"))}${
      table([te("usage.th.nguyen_nhan"), te("usage.th.lan"), "Token", te("usage.th.ty_le_vao")], rows, ["", "num", "num", "num"])}`;
  }

  /* ---------- K10 to K13 ---------- */

  function shares(rows, describe) {
    const top = Math.max(...rows.map((row) => num(row.tokens)), 0);
    if (!rows.length) return empty();
    return rows.map((row) => {
      const [name, color] = describe(row.key);
      return `<div class="ud-share"><span class="ud-share-name" title="${esc(name)}">${esc(name)}</span>${
        bar(top ? num(row.tokens) / top : 0, color, 2)}<span class="ud-share-num">${tok(row.tokens)}</span></div>`;
    }).join("");
  }
  const activityName = (key) => ({ chat: "Chat", background: t("usage.hd.nen"), subagent: "Subagent",
    manual: t("usage.hd.thu_cong") }[key] || String(key ?? ""));

  function breakdowns(summary) {
    const sourceName = (key) => ({ manual: t("usage.nguon.tay"), naota: t("usage.nguon.naota") }[key] || String(key ?? ""));
    const models = list(summary.by_model).slice(0, 8).map((row) => [
      `<span title="${esc(row.key)}">${esc(modelName(row.key))}</span>`, tok(row.tokens), num(row.cost) ? esc(usd(row.cost)) : "-",
      `<button type="button" class="ud-small ud-cell" data-act="models">${te("usage.btn_doi_model")}</button>`]);
    const brains = list(summary.by_project).slice(0, 8).map((row) => [esc(row.key), tok(row.tokens), whole(row.sessions)]);
    return `<div class="ud-two"><div>${section("usage.sec.nguon_tieu")}${
      shares(list(summary.by_source), (key) => [sourceName(key), "var(--accent)"])}${section("usage.sec.hoat_dong")}${
      shares(list(summary.by_activity), (key) => [activityName(key), "var(--link-ink)"])}</div><div><h3 class="ud-sec">Provider</h3>${
      shares(list(summary.by_provider), engine)}</div></div><div class="ud-two ud-two-next"><div>${section("usage.sec.model_ngon")}${
      models.length ? table(["Model", "Token", te("usage.th.quy_doi"), ""], models, ["", "num", "num", "act"]) : empty()
      }</div><div>${section("usage.sec.brain_ngon")}${
      brains.length ? table([te("usage.th.brain"), "Token", te("usage.th.phien")], brains, ["", "num", "num"]) : empty()}</div></div>`;
  }

  function background() {
    const loops = list(state.loops).map((loop, index) => ({ ...loop, index }));
    if (!loops.length) return "";
    const rows = [...loops.filter((loop) => loop.enabled), ...loops.filter((loop) => !loop.enabled)].slice(0, 8).map((loop) => {
      const about = [loop.brainName, t("usage.loop.moi_phut", { count: num(loop.interval_min) }), loop.mode].filter(Boolean);
      return [`${esc(loop.name || loop.slug)}<span class="ud-under">${esc(about.join(" · "))}</span>`,
        te(loop.enabled ? "usage.loop.on" : "usage.loop.off"),
        `<button type="button" class="ud-small ud-cell${loop.enabled ? "" : " ud-start-it"}" data-act="loop" data-value="${loop.index
        }" data-key="loop-${loop.index}">${te(loop.enabled ? "usage.loop.btn_tat" : "usage.loop.btn_bat")}</button>`];
    });
    return section("usage.sec.viec_nen") + table(["Loop", te("usage.th.trang_thai"), ""], rows, ["", "num", "act"]);
  }

  function engines(view) {
    const rows = list(view.nhip_engine).slice(0, 6).map((row) => {
      const cost = num(row.cost_moi_luot);
      return [esc(engine(row.provider)[0]), esc(activityName(row.activity)), tok(row.moi_luot), whole(row.turns),
        !cost ? "-" : cost < 0.0005 ? "&lt;$0.001" : `$${cost.toFixed(3)}`];
    });
    return rows.length ? section("usage.sec.engine") + table(["bo_nao", "viec", "token_luot", "luot", "quy_doi_luot"]
      .map((name) => te(`usage.th.${name}`)), rows, ["", "", "num", "num", "num"]) : "";
  }

  function advice(answer) {
    const items = list(obj(answer).items);
    return items.length ? section("usage.sec.de_xuat") + items.map((item) => {
      const warn = item.level === "warn";
      return `<div class="ud-tip${warn ? " ud-tip-warn" : ""}">${icon(warn ? "triangle-alert" : "lightbulb",
        warn ? "ud-tip-icon ic-warn" : "ud-tip-icon")}<div><b>${esc(item.title)}</b><p>${esc(item.detail)}</p></div></div>`;
    }).join("") : "";
  }

  /* ---------- drawing ---------- */

  function page(data) {
    const summary = obj(data.summary), view = data.overview ? obj(data.overview) : null, known = view || {};
    return `<div class="ud-page">${levelStrip()}${toolbar()}${view ? `${headline(view)}<div class="ud-boxes">${moneyBox(view)}${
      capBox(view)}${savedBox(view)}</div>` : ""}${notice("budget")}${view && state.formOpen ? budgetForm() : ""}${
      data.hours ? lastDay(obj(data.hours)) : ""}${cards(summary, known)}${dayChart(summary, known)}${reasons(summary)}${
      breakdowns(summary)}${background()}${engines(known)}${advice(data.insights)}</div>`;
  }

  /** Put HTML in the frame; keyboard focus and the text cursor stay where they were. */
  function show(html) {
    const root = state.root, active = win.document?.activeElement;
    const key = active && root.contains?.(active) ? active.dataset?.key : "";
    let range = null;
    try { range = [active.selectionStart, active.selectionEnd]; } catch { /* not a text box */ }
    root.innerHTML = html;
    const again = key && [...root.querySelectorAll("[data-key]")].find((node) => node.dataset.key === key);
    if (!again) return;
    again.focus({ preventScroll: true });
    try { if (range && range[0] !== null) again.setSelectionRange(...range); } catch { /* number boxes have no range */ }
  }

  /** `last` is false for a passing picture (old numbers, a locked button): it does not use the notice up. */
  function draw(last) {
    const data = memory.get(keyNow());
    if (!data || !onScreen(state.root)) return;
    show(page(data));
    if (last) state.notice = null;
  }
  const frame = (html) => show(`<div class="ud-page"><div class="khungtrang-placeholder ud-wait">${html}</div></div>`);
  function drawWaiting() {
    frame(`<span class="cho-hinh">${icon("loader", "hinh-lon3 ic-spin")}</span><div class="dim" role="status">${te("usage.dang_dung")}</div>`);
  }
  function drawFailure() {
    const status = state.failure?.status;
    const text = status === 401 || status === 403 ? t("usage.err.het_phien")
      : status ? t("usage.err.http", { ma: status }) : t("usage.err.tai");
    frame(`<span class="cho-hinh">${icon("chart-column", "hinh-lon3 ic-dim")}</span><div class="dim" role="alert">${esc(text)
      }</div><button type="button" class="ud-small ud-retry" data-act="retry" data-key="retry">${te("common.retry")}</button>`);
  }

  function render(root) {
    if (!root) return undefined;
    addStyle();
    state.root = root;
    state.notice = null;
    listen(root);
    return open(root);
  }

  let languageTurn = null;
  function onLanguage() {
    if (languageTurn) return; // the event may reach us twice, through document and window
    languageTurn = Promise.resolve().then(() => { languageTurn = null; });
    // Sentences written by the server are in the old language: read them again.
    const key = keyNow(), shown = memory.get(key);
    memory.clear();
    state.sharedRead = false;
    if (!onScreen(state.root)) return;
    if (shown) memory.set(key, shown);
    load(state.root);
  }
  if (typeof win.addEventListener === "function") win.addEventListener("naota:i18n", onLanguage);
  if (typeof win.document?.addEventListener === "function") win.document.addEventListener("naota:i18n", onLanguage);

  /* ---------- look ---------- */

  const CSS = `
.ud-page{box-sizing:border-box;width:100%;max-width:1000px;margin:0 auto;overflow-x:hidden;overflow-x:clip;color:var(--text);font-variant-numeric:tabular-nums}
.ud-page *{box-sizing:border-box}
.ud-page button,.ud-page select,.ud-page input{font-family:inherit}
.ud-page button{cursor:pointer}
.ud-page button:focus-visible,.ud-page input:focus-visible,.ud-page select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.ud-page p{margin:0}
.ud-accent{color:var(--accent-ink)}
.ud-page .ud-sec{margin:22px 0 12px;font-family:inherit;font-size:11.5px;font-weight:600;letter-spacing:1px;text-transform:uppercase;color:var(--text3)}
.ud-small{align-self:flex-start;padding:5px 11px;border:1px solid var(--glass-brd);border-radius:8px;background:transparent;color:var(--text2);font-size:12px}
.ud-small:hover{color:var(--text);border-color:var(--accent)}
.ud-small.ud-cell{padding:3px 10px;border-radius:7px;font-size:11.5px;white-space:nowrap}
.ud-small.ud-start-it{border-color:var(--green);color:var(--green)}
.ud-page button:disabled{cursor:default;opacity:.55}
.ud-note{margin-top:10px;padding:9px 13px;border:1px solid var(--glass-brd);border-radius:10px;font-size:13px;overflow-wrap:anywhere}
.ud-note-ok{border-color:var(--accent)}
.ud-note-bad{color:var(--red)}
.ud-wait{min-height:220px;text-align:center}
.ud-retry{align-self:center;margin-top:12px}
.ud-bar{display:block;height:8px;border-radius:5px;background:var(--surface-2);overflow:hidden}
.ud-bar i{display:block;height:100%;border-radius:5px;transition:width .3s}

.ud-levels{margin-bottom:14px}
.ud-strip{display:flex;align-items:center;gap:9px;width:100%;padding:9px 14px;border:1px solid var(--glass-brd);border-radius:11px;background:var(--glass);color:var(--text2);font-size:13px;text-align:left}
.ud-strip:hover,.ud-level:hover{border-color:var(--accent)}
.ud-strip svg{flex:none}
.ud-strip-say{min-width:0;overflow-wrap:anywhere}
.ud-strip b{color:var(--text)}
.ud-strip b.ud-accent{color:var(--accent-ink);font-weight:700}
.ud-strip-end{display:inline-flex;flex:none;align-items:center;gap:5px;margin-left:auto;font-size:12px;color:var(--text3)}
.ud-level-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:10px;margin-top:10px}
.ud-level{display:flex;flex-direction:column;align-items:flex-start;justify-content:center;min-width:0;padding:13px 15px;border:1px solid var(--glass-brd);border-radius:12px;background:var(--glass);color:var(--text);text-align:left;transition:border-color .12s,opacity .12s}
.ud-level.ud-on{border-color:var(--accent);background:var(--accent-wash-2)}
.ud-level-top{display:flex;justify-content:space-between;gap:8px;width:100%;font-size:14px;overflow-wrap:anywhere}
.ud-level-top .ud-accent{font-size:13px;white-space:nowrap}
.ud-level-cost{margin:2px 0 5px;font-size:11.5px;color:var(--text3)}
.ud-level-text{font-size:12px;line-height:1.5;color:var(--text2);overflow-wrap:anywhere}
.ud-level-na{margin-top:8px;font-size:11px;color:var(--text3)}
.ud-pill{margin-top:8px;padding:1px 8px;border-radius:99px;background:var(--accent-solid);color:var(--on-accent);font-size:11px}
.ud-page .thongke-muc3-chua3{margin-top:6px}
.ud-measure{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-top:14px;padding:13px 15px;border:1px solid var(--glass-brd);border-radius:12px;background:var(--glass)}
.ud-measure-money{margin-top:10px}
.ud-measure>div>*{display:block}
.ud-m-label{font-size:12px;color:var(--text2)}
.ud-m-value{margin-top:3px;font-size:22px}
.ud-m-sub{margin-top:2px;font-size:11px;color:var(--text3)}

.ud-tools{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:18px}
.ud-select{position:relative;display:inline-flex;min-width:0;color:var(--text)}
.ud-select::after{content:"";position:absolute;right:12px;top:50%;margin-top:-2.5px;border:5px solid transparent;border-top-color:currentColor;border-bottom-width:0;pointer-events:none}
.ud-select select{appearance:none;-webkit-appearance:none;max-width:100%;padding:7px 32px 7px 12px;border:1px solid var(--glass-brd);border-radius:9px;background:var(--glass);color:inherit;font-size:13.5px;font-weight:600}
.ud-select option{background:var(--bg2);color:var(--text)}
.ud-filters{display:inline-flex;border:1px solid var(--glass-brd);border-radius:9px;overflow:hidden}
.ud-page .ud-filters button{height:28px;min-height:0;padding:6px 12px;border:0;background:transparent;color:var(--text2);font-size:12.5px;line-height:1.2}
.ud-page .ud-filters button.ud-on{background:var(--glass);color:var(--text);font-weight:600}
.ud-page .ud-filters button:focus-visible{outline-offset:-2px}
.ud-page .ud-refresh{height:31px;min-height:0;margin-left:auto;padding:6px 13px;border:1px solid var(--glass-brd);border-radius:9px;background:var(--glass);color:var(--text2);font-size:13px;line-height:1.2;white-space:nowrap}
.ud-page .ud-refresh:hover{color:var(--text)}

.ud-hero{margin-bottom:14px;padding:16px 18px;border:1px solid var(--glass-brd);border-radius:14px;background:var(--glass);font-size:15px;line-height:1.65;overflow-wrap:anywhere}
.ud-page .ud-hero-sub{margin-top:8px;font-size:12.5px;line-height:1.55;color:var(--text3)}
.ud-boxes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:12px;margin-bottom:18px}
.ud-box{display:flex;flex-direction:column;gap:7px;min-width:0;padding:15px 17px;border:1px solid var(--glass-brd);border-radius:14px;background:var(--glass)}
.ud-box-title{display:flex;align-items:center;gap:7px;font-size:12px;letter-spacing:.4px;text-transform:uppercase;color:var(--text3)}
.ud-big{font-size:27px;line-height:1.1}
.ud-line{font-size:12.5px;line-height:1.5;color:var(--text2);overflow-wrap:anywhere}
.ud-line.ud-accent{color:var(--accent-ink)}
.ud-box .ud-small{margin-top:2px}
.ud-boxes+.ud-note{margin-top:-8px;margin-bottom:18px}
.ud-form{margin:-6px 0 18px;padding:14px 16px;border:1px solid var(--glass-brd);border-radius:12px;background:var(--glass)}
.ud-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:12px}
.ud-field span{display:block;margin-bottom:4px;font-size:12px;color:var(--text2)}
.ud-page .ud-field input{width:100%;padding:7px 10px;border:1px solid var(--glass-brd);border-radius:8px;background:var(--surface-2);color:var(--text);font-size:13px;font-variant-numeric:tabular-nums}
.ud-tick{display:flex;align-items:center;gap:8px;margin-top:11px;font-size:12.5px;color:var(--text2)}
.ud-tick label{display:flex;align-items:center;gap:8px;min-width:0;cursor:pointer}
.ud-tick input{flex:none;width:15px;height:15px;margin:0;accent-color:var(--accent-solid)}
.ud-buttons{display:flex;align-items:center;gap:8px;margin-top:12px}
.ud-buttons .ud-small{align-self:center}
.ud-save{padding:7px 15px;border:0;border-radius:9px;background:var(--accent-solid);color:var(--on-accent);font-size:13px;font-weight:600}

.ud-two-cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-bottom:6px}
.ud-card{min-width:0;padding:14px 16px;border:1px solid var(--glass-brd);border-radius:14px;background:var(--glass)}
.ud-card-wide{grid-column:1/-1}
.ud-card-top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 10px;margin-bottom:10px;font-size:14px}
.ud-card-top>b:first-child{min-width:0;font-weight:600}
.ud-card-num{font-size:16px}
.ud-plot{display:flex;gap:8px;height:150px}
.ud-axis{display:flex;flex:none;flex-direction:column;justify-content:space-between;width:38px;font-size:11px;line-height:1;text-align:right;color:var(--text3)}
.ud-frame{position:relative;flex:1;min-width:0;border-left:1px solid var(--glass-brd);border-bottom:1px solid var(--glass-brd)}
.ud-frame-bare{border-left:0}
.ud-frame svg{position:absolute;inset:0;width:100%;height:100%}
.ud-cells{position:absolute;inset:0;display:flex}
.ud-cells span{display:flex;flex:1 1 0;flex-direction:column;justify-content:flex-end;min-width:0}
.ud-cells span:hover,.ud-day-bars>span:hover{background:rgba(127,127,127,.12)}
.ud-cells-bars{gap:2px}
.ud-cells-bars i:first-child{border-radius:2px 2px 0 0}
.ud-dot{position:absolute;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;box-shadow:0 0 0 3px var(--bg2)}
.ud-limit{position:absolute;left:0;right:0;border-top:1.5px dashed var(--yellow,#e8b500)}
.ud-limit em{position:absolute;right:0;bottom:2px;max-width:100%;padding:0 4px;border-radius:4px;background:var(--bg2);color:var(--yellow,#e8b500);font-size:11px;font-style:normal;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ud-hours{display:flex;margin:5px 0 0 47px;font-size:11px;color:var(--text3)}
.ud-hours-bare{gap:2px;margin-left:0}
.ud-hours span{flex:1 1 0;min-width:0;white-space:nowrap}
.ud-page .ud-say{margin-top:10px;font-size:13px;line-height:1.5;color:var(--text2)}
.ud-heat{display:grid;grid-template-columns:repeat(24,minmax(0,1fr));gap:3px}
.ud-heat span{display:flex;align-items:flex-end;justify-content:center;height:34px;padding-bottom:3px;border-radius:6px;font-size:10.5px;line-height:1;color:var(--text3)}
.ud-card-wide .ud-card-top{flex-wrap:nowrap}
.ud-heat-key{display:flex;flex:none;white-space:nowrap;align-items:center;gap:3px;font-size:11.5px;color:var(--text3)}
.ud-heat-key i{width:12px;height:12px;border-radius:3px}
.ud-page .ud-heat0{background:var(--surface-2)}
.ud-page .ud-heat1{background:rgba(253,97,0,.18)}
.ud-page .ud-heat2{background:rgba(253,97,0,.38)}
.ud-page .ud-heat3{background:rgba(253,97,0,.62);color:var(--text)}
.ud-page .ud-heat4{background:rgba(253,97,0,.9);color:#fff}

.ud-kpis{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 22px}
.ud-kpi{flex:1 1 140px;min-width:140px;padding:13px 15px;border:1px solid var(--glass-brd);border-radius:12px;background:var(--glass)}
.ud-kpi>*{display:block}
.ud-kpi-label{font-size:11.5px;letter-spacing:.3px;text-transform:uppercase;color:var(--text3)}
.ud-kpi>b{margin-top:5px;font-size:22px;color:var(--text)}
.ud-kpi>b.ud-accent{color:var(--accent-ink)}
.ud-kpi-sub{margin-top:3px;font-size:12px;color:var(--text2)}

.ud-chart{--ud-gap:3px}
.ud-close{--ud-gap:1px}
.ud-tight{--ud-gap:0px}
.ud-days{display:grid;grid-template-columns:repeat(var(--ud-n),minmax(0,1fr));gap:var(--ud-gap);padding:0 2px}
.ud-day-bars{height:160px;padding-top:6px;border-bottom:1px solid var(--glass-brd)}
.ud-day-bars>span{display:flex;justify-content:center;min-width:0;height:100%}
.ud-day-bars>span>span{display:flex;flex-direction:column;justify-content:flex-end;width:100%;max-width:40px;height:100%}
.ud-day-bars i{display:block;flex:none}
.ud-day-names{margin-top:5px;font-size:11px;line-height:1.3;min-height:14px;color:var(--text3)}
.ud-day-names span,.ud-day-marks span{display:flex;justify-content:center;min-width:0;white-space:nowrap}
.ud-day-names .ud-start{justify-content:flex-start}
.ud-day-names .ud-end{justify-content:flex-end}
.ud-day-marks{height:14px;margin-top:2px;color:var(--accent-ink)}
.ud-page .ud-mark{flex:none;width:11px;height:11px;color:var(--accent-ink)}
.ud-legend{display:flex;flex-wrap:wrap;gap:14px;margin-top:9px;font-size:12px;color:var(--text2)}
.ud-legend span{display:inline-flex;align-items:center;gap:5px}
.ud-legend .ud-legend-marks{display:block}
.ud-legend-marks .ud-mark{display:inline-block;vertical-align:-1px}
.ud-key{width:9px;height:9px;border-radius:2px}

.ud-wrap{max-width:100%}
.ud-table{width:100%;border-collapse:collapse;font-size:13px}
.ud-table th{padding:5px 8px;border-bottom:1px solid var(--glass-brd);font-size:11.5px;font-weight:600;text-align:left;color:var(--text3)}
.ud-table td{padding:7px 8px;border-bottom:1px solid var(--surface-2);overflow-wrap:anywhere}
.ud-table th.ud-num,.ud-table td.ud-num{text-align:right;overflow-wrap:normal}
.ud-table td.ud-num{color:var(--link-ink)}
.ud-table .ud-act{width:1%;text-align:right;white-space:nowrap}
.ud-under{display:block;font-size:11px;color:var(--text3)}
.ud-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 26px}
.ud-two-next{margin-top:6px}
.ud-share{display:flex;align-items:center;gap:9px;margin-bottom:9px;font-size:13px}
.ud-share-name{flex:none;width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text2)}
.ud-share .ud-bar{flex:1;min-width:0;height:9px}
.ud-share-num{flex:none;width:56px;text-align:right}
.ud-none{font-size:13px;color:var(--text3)}
.ud-tip{display:flex;gap:10px;margin-top:8px;margin-bottom:9px;padding:11px 13px;border:1px solid var(--glass-brd);border-left:3px solid var(--link-ink);border-radius:10px;background:var(--glass);overflow-wrap:anywhere}
.ud-tip+.ud-tip{margin-top:0}
.ud-tip-warn{border-left-color:var(--red)}
.ud-tip>div{min-width:0}
.ud-page .ud-tip-icon{flex:none;width:16px;height:16px;margin:2px 0 0;color:var(--yellow,#e8b500)}
.ud-tip b{display:block;font-size:13.5px;font-weight:600;line-height:1.5}
.ud-page .ud-tip p{margin-top:2px;font-size:12.5px;line-height:1.5;color:var(--text2)}

@media (max-width:760px){.ud-two-cards{grid-template-columns:minmax(0,1fr)}}
@media (max-width:640px){
.ud-two{grid-template-columns:minmax(0,1fr)}
.ud-heat{grid-template-columns:repeat(12,minmax(0,1fr))}
.ud-select{flex:1 1 0;max-width:max-content}
.ud-select select{min-height:42px;font-size:16px}
.ud-refresh{order:1}
.ud-filters{order:2}
.ud-kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
.ud-kpi{min-width:0;overflow-wrap:anywhere}
.ud-kpi:last-child:nth-child(odd){grid-column:1/-1}}
@media (prefers-reduced-motion:reduce){.ud-page *{animation:none!important;transition:none!important}}
`;
  function addStyle() {
    const doc = win.document;
    if (!doc?.head || doc.getElementById("usage-page-style")) return;
    const node = doc.createElement("style");
    node.id = "usage-page-style";
    node.textContent = CSS;
    doc.head.appendChild(node);
  }

  win.NaotaUsage = { render };
})();
