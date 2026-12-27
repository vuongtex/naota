/* Behaviour tests for period-picker.js, through window.NaotaPeriod and the
   rendered panel only. Run: node tests/js/test_period_picker.js
   The file runs itself once per time zone. [H..]/[L..] name the covered behaviour. */
"use strict";
require('./_sample_words.js');
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { spawnSync } = require("child_process");

const ZONES = ["Asia/Ho_Chi_Minh", "America/New_York", "UTC"];
if (!process.env.NPK_TEST_CHILD) {
  let failed = false;
  for (const TZ of ZONES) {
    console.log("\n== TZ " + TZ);
    const run = spawnSync(process.execPath, [__filename], {
      env: { ...process.env, TZ, NPK_TEST_CHILD: "1" },
      stdio: "inherit",
    });
    if (run.status !== 0) failed = true;
  }
  process.exit(failed ? 1 : 0);
}

/* ---------- Clock ---------- */
const RealDate = Date;
let nowMs = 0;
class TestDate extends RealDate {
  constructor(...args) {
    if (args.length) super(...args);
    else super(nowMs);
  }
  static now() { return nowMs; }
}
globalThis.Date = TestDate;
const setNow = (y, m, d, h = 10, min = 0) => { nowMs = new RealDate(y, m - 1, d, h, min).getTime(); };

let ticks = new Map();
globalThis.setInterval = (run) => { const id = ticks.size + 1; ticks.set(id, run); return id; };
globalThis.clearInterval = (id) => { ticks.delete(id); };

/* ---------- A small DOM ---------- */
class Target {
  constructor() { this.listeners = []; }
  addEventListener(type, run, capture) { this.listeners.push({ type, run, capture: !!capture }); }
  removeEventListener(type, run, capture) {
    this.listeners = this.listeners.filter(
      (l) => !(l.type === type && l.run === run && l.capture === !!capture)
    );
  }
}
class Element extends Target {
  constructor(tag, doc) {
    super();
    Object.assign(this, { tag, doc, kids: [], parent: null, attrs: {}, className: "", hidden: false, disabled: false, own: "" });
    this.style = { vars: {}, setProperty(name, value) { this.vars[name] = value; } };
    this.rect = { left: 0, top: 0, bottom: 0, right: 0, width: 0, height: 0 };
    this.offsetWidth = 700;
    this.offsetHeight = 400;
  }
  get id() { return this.attrs.id || ""; }
  set id(value) { this.attrs.id = value; }
  get tabIndex() { return "tabindex" in this.attrs ? Number(this.attrs.tabindex) : this.tag === "button" ? 0 : -1; }
  set tabIndex(value) { this.attrs.tabindex = String(value); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  removeAttribute(name) { delete this.attrs[name]; }
  get textContent() { return this.own + this.kids.map((kid) => kid.textContent).join(""); }
  set textContent(value) { this.kids = []; this.own = String(value); }
  set innerHTML(value) { throw new Error("innerHTML must not be used"); }
  appendChild(kid) { kid.remove(); kid.parent = this; this.kids.push(kid); return kid; }
  remove() {
    if (!this.parent) return;
    if (this.contains(this.doc.activeElement)) this.doc.activeElement = this.doc.body;
    this.parent.kids = this.parent.kids.filter((kid) => kid !== this);
    this.parent = null;
  }
  contains(other) {
    for (let e = other; e; e = e.parent) if (e === this) return true;
    return false;
  }
  get isConnected() { return this.doc.documentElement.contains(this); }
  getBoundingClientRect() { return this.rect; }
  focus() { if (this.isConnected && !this.hidden && !this.disabled) this.doc.activeElement = this; }
  all(test) {
    return this.kids.flatMap((kid) => (test(kid) ? [kid] : []).concat(kid.all(test)));
  }
}

function fire(world, target, type, init = {}) {
  const chain = [];
  for (let e = target; e; e = e.parent) chain.push(e);
  if (chain.includes(world.doc.documentElement)) chain.push(world.doc);
  if (target !== world.win) chain.push(world.win);
  let dispatching = true;
  const event = {
    type, target, defaultPrevented: false, ...init,
    preventDefault() { this.defaultPrevented = true; },
    composedPath: () => (dispatching ? chain.slice() : []),
  };
  const run = (node, capture) =>
    node.listeners.filter((l) => l.type === type && l.capture === capture).forEach((l) => l.run(event));
  chain.slice().reverse().forEach((node) => run(node, true));
  chain.forEach((node) => run(node, false));
  dispatching = false;
  return event;
}

const DASHBOARD = path.join(__dirname, "..", "..", "dashboard");
// The app's own dictionaries, narrowed to the picker's words.
const dictionary = (lang) =>
  Object.fromEntries(
    Object.entries(
      JSON.parse(fs.readFileSync(path.join(DASHBOARD, "i18n", lang + ".json"), "utf8"))
    ).filter(([key]) => key.startsWith("nperiod."))
  );
const DICT = { vi: dictionary("vi"), en: dictionary("en") };
const translator = (words) => (key, vars) =>
  key in words ? words[key].replace(/\{(\w+)\}/g, (_, name) => String((vars || {})[name])) : key;
const SOURCE = fs.readFileSync(path.join(DASHBOARD, "period-picker.js"), "utf8");
const load = (win) => new Function("window", SOURCE)(win);

function makeWorld({ width = 1200, height = 800, lang = "vi", words } = {}) {
  const win = new Target();
  const doc = new Target();
  doc.createElement = (tag) => new Element(tag, doc);
  doc.documentElement = new Element("html", doc);
  doc.body = doc.documentElement.appendChild(new Element("body", doc));
  doc.activeElement = doc.body;
  doc.getElementById = (id) => doc.documentElement.all((e) => e.id === id)[0] || null;
  win.document = doc;
  win.t = translator(words || DICT[lang]);
  const world = { win, doc, received: [] };
  world.size = (w, h) => {
    win.innerWidth = w;
    win.innerHeight = h;
    doc.documentElement.clientWidth = w;
  };
  world.size(width, height);
  win.matchMedia = () => ({ matches: win.innerWidth <= 640 });
  load(win);
  world.api = win.NaotaPeriod;
  world.addButton = (id) => {
    const button = doc.body.appendChild(new Element("button", doc));
    if (id) button.id = id;
    button.rect = { left: 100, top: 50, bottom: 80, right: 200, width: 100, height: 30 };
    return button;
  };
  world.opener = world.addButton();
  world.open = (value, more = {}) =>
    world.api.open({ anchor: world.opener, value, onApply: (v) => world.received.push(v), ...more });

  world.dialogs = () => doc.body.all((e) => e.getAttribute("role") === "dialog");
  const find = (test) => world.dialogs()[0].all(test);
  world.buttons = () => find((e) => e.tag === "button" && !e.hidden);
  const nameOf = (e) => e.getAttribute("aria-label") || e.textContent;
  world.button = (key) => world.buttons().find((e) => nameOf(e) === win.t(key));
  // cells: every day button; days: those in their own month; dim: the faint copies (H29).
  world.cells = () => world.buttons().filter((e) => e.getAttribute("data-day"));
  world.days = () => world.cells().filter((e) => !e.getAttribute("data-dim"));
  world.dim = (iso) => world.cells().filter((e) => e.getAttribute("data-dim") && e.getAttribute("data-day") === iso);
  world.day = (iso) => {
    const found = world.days().filter((e) => e.getAttribute("data-day") === iso);
    assert.ok(found.length <= 1, iso + " is shown more than once in its own month");
    return found[0];
  };
  world.marked = () => world.cells().filter((e) => e.getAttribute("data-mark"));
  world.apply = () => world.button("nperiod.apply");
  world.quick = () => world.buttons().filter((e) => e.getAttribute("aria-pressed") !== null);
  world.pressed = () => world.quick().filter((e) => e.getAttribute("aria-pressed") === "true").map((e) => e.textContent);
  world.status = () => find((e) => e.getAttribute("role") === "status")[0].textContent;
  world.focusedDay = () => doc.activeElement.getAttribute("data-day");

  world.click = (element) => {
    assert.ok(element, "nothing to click");
    const down = fire(world, element, "mousedown");
    if (!down.defaultPrevented) {
      let holder = element;
      while (holder && holder.tabIndex < 0 && !("tabindex" in holder.attrs)) holder = holder.parent;
      if (holder && holder.isConnected) holder.focus();
      else if (element.isConnected) doc.activeElement = doc.body;
    }
    if (element.isConnected && !element.disabled) fire(world, element, "click");
  };
  world.key = (key, init = {}) => {
    const active = doc.activeElement;
    const event = fire(world, active, "keydown", { key, ...init });
    if (event.defaultPrevented) return event;
    if ((key === "Enter" || key === " ") && active.tag === "button") fire(world, active, "click");
    if (key === "Tab") {
      const order = doc.body.all((e) => e.tag === "button" && !e.hidden && !e.disabled && (e.tabIndex >= 0 || e === active));
      const at = order.indexOf(active);
      const next = order[at + (init.shiftKey ? -1 : 1)];
      if (next) next.focus();
    }
    return event;
  };
  return world;
}

/* ---------- Runner ---------- */
let count = 0;
let red = 0;
function test(name, run) {
  setNow(2027, 3, 11);
  ticks = new Map();
  count++;
  try {
    run();
    console.log("ok   " + name);
  } catch (error) {
    red++;
    console.log("FAIL " + name + "\n     " + (error.stack || error));
  }
}
const same = (a, b, message) => assert.deepStrictEqual(a, b, message);
const P = (preset) => ({ preset });
const R = (from, to) => ({ from, to });

/* ---------- Periods, without any page ---------- */
function bare(words = DICT.vi) {
  const win = { t: translator(words) };
  load(win);
  return win.NaotaPeriod;
}

test("[section 6] loads with only window.t, twice, adding one global", () => {
  const win = { t: () => { throw new Error("t must not run at load time"); } };
  load(win);
  const first = win.NaotaPeriod;
  load(win);
  assert.strictEqual(win.NaotaPeriod, first);
  same(Object.keys(win).filter((key) => key !== "t"), ["NaotaPeriod"]);
  same(first.dates(P("today")), R("2027-03-11", "2027-03-11"));
  assert.strictEqual(first.isOpen(), false);
  first.close();
  assert.strictEqual(first.owns({ type: "keydown" }), false);
});

test("[H18] the eight presets, their order and dates", () => {
  const api = bare();
  same(api.presets().map((p) => [p.code, api.dates(p.value).from, api.dates(p.value).to]), [
    ["today", "2027-03-11", "2027-03-11"],
    ["yesterday", "2027-03-10", "2027-03-10"],
    ["d7", "2027-03-05", "2027-03-11"],
    ["d30", "2027-02-10", "2027-03-11"],
    ["d90", "2026-12-12", "2027-03-11"],
    ["last_month", "2027-02-01", "2027-02-28"],
    ["week", "2027-03-08", "2027-03-11"],
    ["month", "2027-03-01", "2027-03-11"],
  ]);
  api.presets().forEach((p) => {
    same(p.value, P(p.code));
    assert.strictEqual(p.label, api.label(p.value));
  });
});

test("[H18] presets at year, leap month and week edges", () => {
  const api = bare();
  setNow(2027, 1, 1);
  same(api.dates(P("yesterday")), R("2026-12-31", "2026-12-31"));
  same(api.dates(P("last_month")), R("2026-12-01", "2026-12-31"));
  same(api.dates(P("month")), R("2027-01-01", "2027-01-01"));
  setNow(2028, 3, 31);
  same(api.dates(P("last_month")), R("2028-02-01", "2028-02-29"));
  setNow(2027, 3, 14);
  same(api.dates(P("week")), R("2027-03-08", "2027-03-14"));
  setNow(2027, 3, 15);
  same(api.dates(P("week")), R("2027-03-15", "2027-03-15"));
});

test("[5.4] the day follows the local clock, right after and right before midnight", () => {
  const api = bare();
  setNow(2027, 3, 11, 1, 10);
  same(api.dates(P("today")), R("2027-03-11", "2027-03-11"));
  setNow(2027, 3, 11, 23, 59);
  same(api.dates(P("today")), R("2027-03-11", "2027-03-11"));
});

test("[5.4] counting is right across clock changes (New York: 14/03 and 07/11/2027)", () => {
  const api = bare();
  for (const hour of [0, 23]) {
    setNow(2027, 3, 16, hour, 30);
    same(api.dates(P("d7")), R("2027-03-10", "2027-03-16"));
    setNow(2027, 11, 9, hour, 30);
    same(api.dates(P("d7")), R("2027-11-03", "2027-11-09"));
    same(api.dates(P("week")), R("2027-11-08", "2027-11-09"));
  }
});

test("[L6] a stored preset moves with the day", () => {
  const api = bare();
  setNow(2027, 3, 12);
  same(api.dates(JSON.parse('{"preset":"d30"}')), R("2027-02-11", "2027-03-12"));
});

test("[H15] names of periods in both languages", () => {
  for (const lang of ["vi", "en"]) {
    const api = bare(DICT[lang]);
    assert.strictEqual(api.label(R("2027-02-04", "2027-02-20")), "04/02/2027 - 20/02/2027");
    assert.strictEqual(api.label(R("2027-03-09", "2027-03-09")), "09/03/2027");
    assert.strictEqual(api.label(P("d7")), DICT[lang]["nperiod.preset.d7"]);
    assert.strictEqual(api.label(null), DICT[lang]["nperiod.all"]);
    assert.strictEqual(api.datesLabel(P("d7")), "05/03/2027 - 11/03/2027");
    assert.strictEqual(api.datesLabel(null), "");
  }
});

const BROKEN = [
  P("quy_2"), P("toString"), P(null), P(7), {}, [], "d7", 5, true, undefined,
  R("2027-02-30", "2027-03-02"), R("2027-03-02"), { to: "2027-03-02" }, R("2027-03-05", "2027-03-02"),
  R("2027-3-1", "2027-03-02"), R("2027-03-01T00:00", "2027-03-02"), R(1, 2), R("2027-13-01", "2027-13-02"),
  R("0050-01-01", "0050-01-02"),
];
test("[L1] [L2] broken values: no dates, recognisable, name and dates agree", () => {
  const api = bare();
  for (const value of BROKEN) {
    const shown = JSON.stringify(value);
    assert.strictEqual(api.clean(value), null, shown);
    assert.strictEqual(api.dates(value), null, shown);
    assert.strictEqual(api.label(value), "Mọi lúc", shown);
    same(api.clean(value, P("d7")), P("d7"), shown);
  }
  same(api.clean(null, P("d7")), P("d7"));
  const range = R("2027-02-04", "2027-02-20");
  same(api.clean(range, P("d7")), range);
  assert.notStrictEqual(api.clean(range), range);
});

/* ---------- The panel ---------- */
test("[H4] open and apply at once returns the same value, same kind", () => {
  for (const value of [P("d7"), P("last_month"), R("2027-02-04", "2027-02-20"), null]) {
    const w = makeWorld();
    w.open(value, { allowAll: true });
    w.click(w.apply());
    same(JSON.parse(JSON.stringify(w.received)), [value]);
  }
});

test("[H5] [H3] two clicks in either order, then apply reports once, already closed", () => {
  const w = makeWorld();
  let openDuring;
  w.open(P("d7"), { onApply: (v) => { openDuring = w.api.isOpen(); w.received.push(v); } });
  w.click(w.day("2027-02-20"));
  assert.strictEqual(w.apply().disabled, true);
  w.click(w.day("2027-02-04"));
  const button = w.apply();
  same(w.received, []);
  w.click(button);
  fire(w, button, "click");
  same(w.received, [R("2027-02-04", "2027-02-20")]);
  assert.strictEqual(openDuring, false);
  assert.strictEqual(w.dialogs().length, 0);
});

test("[H5] the same day twice is a one-day period", () => {
  const w = makeWorld();
  w.open(P("d7"));
  w.click(w.day("2027-03-09"));
  w.click(w.day("2027-03-09"));
  assert.strictEqual(w.status(), "09/03/2027");
  w.click(w.apply());
  same(w.received, [R("2027-03-09", "2027-03-09")]);
});

test("[H6] [H7] [H9] a click after a full period starts again and says what is missing", () => {
  const w = makeWorld();
  w.open(R("2027-02-04", "2027-02-20"));
  assert.ok(w.status().includes("04/02/2027 - 20/02/2027"));
  w.click(w.button("nperiod.nav.month_forward"));
  w.click(w.day("2027-03-01"));
  assert.ok(w.status().includes("01/03/2027"));
  assert.ok(w.status().includes(DICT.vi["nperiod.hint.other_end"]));
  assert.ok(!w.status().includes("20/02/2027"));
  assert.strictEqual(w.apply().disabled, true);
  same(w.marked().map((e) => e.getAttribute("data-day")), ["2027-03-01"]);
});

test("[H8] future days cannot be chosen", () => {
  const w = makeWorld();
  w.open(P("d7"));
  const future = w.day("2027-03-12");
  assert.strictEqual(future.getAttribute("aria-disabled"), "true");
  assert.strictEqual(w.day("2027-03-11").getAttribute("aria-disabled"), "false");
  w.click(future);
  assert.strictEqual(w.apply().disabled, false);
  same(w.pressed(), ["7 ngày gần nhất"]);
});

test("[H10] today, both ends, between; every day in one place only", () => {
  const w = makeWorld();
  w.open(R("2027-02-27", "2027-03-02"));
  same(w.marked().map((e) => [e.getAttribute("data-day"), e.getAttribute("data-mark")]), [
    ["2027-02-27", "start"], ["2027-02-28", "between"], ["2027-03-01", "between"], ["2027-03-02", "end"],
  ]);
  same(w.days().filter((e) => e.getAttribute("aria-current")).map((e) => e.getAttribute("data-day")), ["2027-03-11"]);
  assert.strictEqual(w.days().length, 28 + 31);
  w.days().forEach((e) => w.day(e.getAttribute("data-day")));
});

test("[H12] opens on the end of the period, also a long time ago", () => {
  const w = makeWorld();
  w.open(R("2024-11-20", "2025-01-15"));
  assert.ok(w.day("2025-01-15") && w.day("2024-12-01"));
});

test("[H13] months and years both ways, selection kept, never past the current month", () => {
  const w = makeWorld();
  w.open(P("d7"));
  w.click(w.day("2027-03-02"));
  w.click(w.button("nperiod.nav.year_back"));
  assert.ok(w.day("2026-03-02") && w.day("2026-02-02"));
  w.click(w.button("nperiod.nav.month_back"));
  assert.ok(w.day("2026-01-31"));
  assert.ok(w.dialogs()[0].textContent.includes("Tháng 2 năm 2026"));
  w.click(w.button("nperiod.nav.month_forward"));
  w.click(w.button("nperiod.nav.year_forward"));
  const forward = w.button("nperiod.nav.month_forward");
  assert.strictEqual(forward.getAttribute("aria-disabled"), "true");
  w.click(forward);
  assert.ok(w.day("2027-03-11"));
  assert.strictEqual(w.doc.activeElement, forward);
  w.click(w.day("2027-03-05"));
  w.click(w.apply());
  same(w.received, [R("2027-03-02", "2027-03-05")]);
});

test("[H14] weeks start on Monday and columns are named", () => {
  const w = makeWorld();
  w.open(P("d7"));
  const heads = w.dialogs()[0].all((e) => e.tag === "th").slice(0, 7);
  same(heads.map((e) => e.textContent), ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]);
  const row = w.day("2027-03-08").parent.parent;
  same(row.kids.map((e) => e.textContent), ["8", "9", "10", "11", "12", "13", "14"]);
});

test("[H16] a preset shows its dates and does not apply yet", () => {
  const w = makeWorld();
  w.open(P("today"));
  w.click(w.button("nperiod.preset.last_month"));
  assert.strictEqual(w.status(), "01/02/2027 - 28/02/2027");
  assert.strictEqual(w.marked().length, 28);
  same(w.received, []);
  assert.strictEqual(w.api.isOpen(), true);
  w.click(w.apply());
  same(w.received, [P("last_month")]);
});

test("[H17] [H19] all time: first in the list, highlighted, no day marked", () => {
  const w = makeWorld();
  w.open(null, { allowAll: true });
  same(w.quick().map((e) => e.textContent), ["Mọi lúc"].concat(w.api.presets().map((p) => p.label)));
  same(w.pressed(), ["Mọi lúc"]);
  same(w.marked(), []);
  w.api.close();
  w.open(P("d30"));
  same(w.quick().map((e) => e.textContent), w.api.presets().map((p) => p.label));
  same(w.pressed(), ["30 ngày gần nhất"]);
  w.api.close();
  w.open(P("d7"), { allowAll: true });
  w.click(w.button("nperiod.all"));
  w.click(w.apply());
  same(w.received, [null]);
});

test("[H2] close button, Escape and an outside press change nothing", () => {
  const ways = [
    (w) => w.click(w.button("nperiod.close")),
    (w) => w.key("Escape"),
    (w) => w.click(w.doc.body),
    (w) => w.click(w.dialogs()[0].parent),
  ];
  for (const way of ways) {
    const w = makeWorld();
    w.open(P("yesterday"));
    w.click(w.day("2027-03-02"));
    way(w);
    same(w.received, []);
    assert.strictEqual(w.api.isOpen(), false);
    assert.strictEqual(w.dialogs().length, 0);
    assert.strictEqual(w.win.listeners.length, 0);
    assert.strictEqual(ticks.size, 0);
  }
});

test("[H1] a second open replaces the first without applying it", () => {
  const w = makeWorld();
  w.open(P("d7"));
  const other = w.addButton();
  const second = [];
  w.open(P("today"), { anchor: other, onApply: (v) => second.push(v) });
  assert.strictEqual(w.dialogs().length, 1);
  w.click(w.apply());
  same([w.received, second], [[], [P("today")]]);
  assert.strictEqual(w.doc.activeElement, other);
});

test("[H26] focus starts on the choice in use and returns to the opening button", () => {
  const w = makeWorld();
  w.open(P("d30"));
  assert.strictEqual(w.doc.activeElement.textContent, "30 ngày gần nhất");
  w.key("Escape");
  assert.strictEqual(w.doc.activeElement, w.opener);
  w.open(R("2027-02-04", "2027-02-20"));
  assert.strictEqual(w.focusedDay(), "2027-02-20");
  w.click(w.dialogs()[0].parent);
  assert.strictEqual(w.doc.activeElement, w.opener);
});

test("[H26] [H27] choosing and applying by keyboard alone, focus stays on the day", () => {
  const w = makeWorld();
  w.open(R("2027-03-01", "2027-03-10"));
  w.key("ArrowUp");
  assert.strictEqual(w.focusedDay(), "2027-03-03");
  w.key("Enter");
  assert.strictEqual(w.focusedDay(), "2027-03-03");
  w.key("ArrowLeft"); w.key("ArrowLeft"); w.key("ArrowLeft");
  assert.strictEqual(w.focusedDay(), "2027-02-28");
  w.key("PageUp");
  assert.strictEqual(w.focusedDay(), "2027-01-28");
  w.key("Home");
  assert.strictEqual(w.focusedDay(), "2027-01-25");
  w.key(" ");
  w.key("Tab");
  assert.strictEqual(w.doc.activeElement, w.apply());
  w.key("Enter");
  same(w.received, [R("2027-01-25", "2027-03-03")]);
  assert.strictEqual(w.doc.activeElement, w.opener);
});

test("[H26] [H8] keys: end of week, years, month lengths, stop at today", () => {
  const w = makeWorld();
  w.open(R("2027-03-01", "2027-03-10"));
  w.key("End");
  assert.strictEqual(w.focusedDay(), "2027-03-11");
  w.key("ArrowDown");
  assert.strictEqual(w.focusedDay(), "2027-03-11");
  w.key("PageUp", { shiftKey: true });
  assert.strictEqual(w.focusedDay(), "2026-03-11");
  w.key("PageDown", { shiftKey: true });
  assert.strictEqual(w.focusedDay(), "2027-03-11");
  w.api.close();
  w.open(R("2027-01-01", "2027-01-31"));
  w.key("PageDown");
  assert.strictEqual(w.focusedDay(), "2027-02-28");
});

test("[H26] Tab reaches every control and never leaves the panel", () => {
  for (const shiftKey of [false, true]) {
    const w = makeWorld();
    w.open(P("d7"), { allowAll: true });
    const expected = w.buttons().filter((e) => e.tabIndex >= 0).length;
    const seen = new Set();
    for (let i = 0; i < expected; i++) {
      seen.add(w.doc.activeElement);
      assert.ok(w.dialogs()[0].contains(w.doc.activeElement));
      w.key("Tab", { shiftKey });
    }
    assert.strictEqual(seen.size, expected);
    assert.strictEqual(w.doc.activeElement.textContent, "7 ngày gần nhất");
  }
});

test("[H27] focus stays on whatever was clicked; one day remains reachable by Tab", () => {
  const w = makeWorld();
  w.open(P("d7"));
  for (const key of ["nperiod.preset.month", "nperiod.nav.year_back", "nperiod.nav.month_back"]) {
    const button = w.button(key);
    w.click(button);
    assert.strictEqual(w.doc.activeElement, button);
    assert.strictEqual(w.days().filter((e) => e.tabIndex === 0).length, 1);
  }
});

test("[H28] dialog name, button names, day names and states, hidden signs", () => {
  const w = makeWorld({ lang: "en" });
  w.open(R("2027-03-04", "2027-03-11"));
  const dialog = w.dialogs()[0];
  assert.strictEqual(w.doc.getElementById(dialog.getAttribute("aria-labelledby")).textContent, "Choose the dates to view");
  assert.ok(w.buttons().every((e) => (e.getAttribute("aria-label") || e.textContent).trim()));
  assert.strictEqual(
    w.day("2027-03-11").getAttribute("aria-label"),
    "Thursday, 11 March 2027, today, last day of the period"
  );
  assert.strictEqual(w.day("2027-03-05").parent.getAttribute("aria-selected"), "true");
  assert.strictEqual(w.day("2027-03-01").parent.getAttribute("aria-selected"), "false");
  const signs = dialog.all((e) => /[\u00ab\u00bb\u2039\u203a\u00d7]/.test(e.own));
  assert.ok(signs.length === 5 && signs.every((e) => e.getAttribute("aria-hidden") === "true"));
  w.click(w.day("2027-03-02"));
  assert.ok(w.day("2027-03-02").getAttribute("aria-label").includes("missing"));
});

test("[H11] phone: the keyboard only uses the one month on screen, also after turning the device", () => {
  const w = makeWorld({ width: 390, height: 780 });
  w.open(R("2027-03-01", "2027-03-02"));
  w.key("ArrowUp");
  assert.strictEqual(w.focusedDay(), "2027-02-23");
  const right = () => w.dialogs()[0].all((e) => e.tag === "table")[1];
  assert.ok(right().contains(w.doc.activeElement));
  w.api.close();
  w.size(1000, 700);
  w.open(R("2027-02-01", "2027-03-02"));
  w.key("PageUp");
  assert.strictEqual(w.focusedDay(), "2027-02-02");
  w.size(390, 780);
  fire(w, w.win, "resize");
  assert.strictEqual(w.focusedDay(), "2027-02-02");
  assert.ok(right().contains(w.doc.activeElement));
});

const spot = (w) => {
  const { vars } = w.dialogs()[0].style;
  return [parseInt(vars["--npk-x"], 10), parseInt(vars["--npk-y"], 10)];
};
test("[H22] below the button, above it near the bottom, inside every edge, again after resize", () => {
  const w = makeWorld();
  w.open(P("d7"));
  same(spot(w), [100, 84]);
  w.api.close();
  w.opener.rect = { left: 1150, top: 750, bottom: 780, right: 1190, width: 40, height: 30 };
  w.open(P("d7"));
  same(spot(w), [492, 346]);
  w.size(900, 420);
  fire(w, w.win, "resize");
  same(spot(w), [192, 12]);
  w.size(720, 300);
  fire(w, w.win, "resize");
  same(spot(w), [12, 8]);
});

test("[L3] the page redraws while the panel is open", () => {
  const w = makeWorld();
  w.opener.id = "stats-period";
  w.open(P("d7"));
  w.click(w.day("2027-03-02"));
  const before = spot(w);
  w.opener.remove();
  const twin = w.addButton("stats-period");
  w.click(w.day("2027-03-04"));
  same(spot(w), before);
  w.click(w.apply());
  same(w.received, [R("2027-03-02", "2027-03-04")]);
  assert.strictEqual(w.doc.activeElement, twin);
  w.open(P("d7"), { anchor: twin });
  twin.remove();
  fire(w, w.win, "resize");
  same(spot(w), before);
  w.key("Escape");
  assert.strictEqual(w.api.isOpen(), false);
});

test("[H26] [L3] focus follows a button that onApply redraws", () => {
  const w = makeWorld();
  let current = w.opener;
  w.open(P("d7"), { anchor: () => current, onApply: () => { current.remove(); current = w.addButton(); } });
  w.click(w.apply());
  assert.notStrictEqual(current, w.opener);
  assert.strictEqual(w.doc.activeElement, current);
});

test("[L4] close() from outside and the browser's back button", () => {
  const w = makeWorld();
  w.open(P("d7"));
  w.api.close();
  assert.strictEqual(w.dialogs().length, 0);
  w.api.close();
  w.open(P("d7"));
  fire(w, w.win, "popstate");
  assert.strictEqual(w.dialogs().length, 0);
  same(w.received, []);
});

test("[2.4] owns(event) is right for a filter listening before or after the picker", () => {
  for (const early of [true, false]) {
    const w = makeWorld();
    let filterOpen = true;
    const listen = (event) => {
      if (w.api.owns(event)) return;
      if (event.type === "mousedown" || event.key === "Escape") filterOpen = false;
    };
    const install = () => ["mousedown", "keydown"].forEach((type) =>
      (early ? w.win : w.doc).addEventListener(type, listen, early));
    if (early) install();
    w.open(P("d7"), { allowAll: true });
    if (!early) install();
    w.click(w.day("2027-03-02"));
    w.click(w.button("nperiod.preset.d30"));
    assert.ok(w.api.isOpen() && filterOpen);
    w.key("Escape");
    assert.ok(!w.api.isOpen() && filterOpen, "one Escape closes only the picker");
    w.key("Escape");
    assert.strictEqual(filterOpen, false);
    filterOpen = true;
    w.open(P("d7"));
    w.click(w.dialogs()[0].parent);
    assert.ok(!w.api.isOpen() && filterOpen);
    w.click(w.doc.body);
    assert.strictEqual(filterOpen, false);
  }
});

test("[2.4] owns(event) still answers after the pressed element is gone", () => {
  const w = makeWorld();
  let answer;
  w.doc.addEventListener("mousedown", (event) => { event.target.remove(); answer = w.api.owns(event); });
  w.open(P("d7"));
  const down = fire(w, w.day("2027-03-02"), "mousedown");
  assert.strictEqual(answer, true);
  w.api.close();
  assert.strictEqual(w.api.owns(down), true);
});

/* ---------- H29: days of the month before and after ---------- */
// The phone shows only the second month table.
const phoneMonth = (w) => w.dialogs()[0].all((e) => e.tag === "table")[1];
const phoneCells = (w) => phoneMonth(w).all((e) => e.tag === "button" && e.getAttribute("data-day"));
const iso = (e) => e.getAttribute("data-day");

test("[H29] phone 360px: a period across two months without turning, dim day as either end", () => {
  for (const [first, second] of [["dim", "plain"], ["plain", "dim"]]) {
    setNow(2027, 4, 15);
    const w = makeWorld({ width: 360, height: 640 });
    w.open(P("today"));
    const pick = { dim: () => w.dim("2027-03-30")[0], plain: () => w.day("2027-04-02") };
    assert.ok(phoneMonth(w).contains(pick.dim()), "30/03 is shown faint in April");
    w.click(pick[first]());
    assert.ok(w.status().includes(DICT.vi["nperiod.hint.other_end"]));
    assert.strictEqual(w.apply().disabled, true);
    w.click(pick[second]());
    assert.strictEqual(w.status(), "30/03/2027 - 02/04/2027");
    assert.ok(phoneMonth(w).contains(w.day("2027-04-30")), "still on April");
    w.click(w.apply());
    same(w.received, [R("2027-03-30", "2027-04-02")]);
  }
});

test("[H29] [H7] phone 360px: a dim day after a full period starts a new one, focus stays on it", () => {
  setNow(2027, 4, 15);
  const w = makeWorld({ width: 360, height: 640 });
  w.open(R("2027-04-01", "2027-04-05"));
  const dim = w.dim("2027-03-29")[0];
  w.click(dim);
  assert.strictEqual(w.doc.activeElement, dim);
  assert.strictEqual(w.focusedDay(), "2027-03-29");
  same(phoneCells(w).filter((e) => e.tabIndex === 0), [dim]);
  assert.ok(w.status().includes("29/03/2027") && !w.status().includes("05/04/2027"));
  assert.strictEqual(w.apply().disabled, true);
  assert.strictEqual(dim.getAttribute("data-mark"), "half"); // H30: March is not on screen
  w.key("Enter");
  assert.strictEqual(w.doc.activeElement, dim);
  w.key("Tab");
  w.key("Enter");
  same(w.received, [R("2027-03-29", "2027-03-29")]);
});

test("[H29] phone 360px: dim cells are the same buttons as plain days, six full weeks", () => {
  setNow(2027, 4, 15);
  const w = makeWorld({ width: 360, height: 640 });
  w.open(P("today"));
  const cells = phoneCells(w);
  same(cells.map(iso).slice(0, 4), ["2027-03-29", "2027-03-30", "2027-03-31", "2027-04-01"]);
  same(cells.map(iso).slice(-2), ["2027-05-08", "2027-05-09"]);
  assert.strictEqual(cells.length, 42);
  assert.strictEqual(cells.filter((e) => e.getAttribute("data-dim")).length, 3 + 9);
  const plain = w.day("2027-04-02");
  for (const cell of cells) {
    same([cell.tag, cell.className, cell.hidden], [plain.tag, plain.className, false]);
    assert.strictEqual(cell.textContent, String(Number(iso(cell).slice(8))));
  }
});

test("[H29] [H8] a dim day can be pressed up to today, not from tomorrow on", () => {
  const w = makeWorld();
  w.open(P("d7"));
  const [today, tomorrow, nextMonth] = ["2027-03-11", "2027-03-12", "2027-04-01"].map((d) => w.dim(d)[0]);
  same([today, tomorrow, nextMonth].map((e) => e.getAttribute("aria-disabled")), ["false", "true", "true"]);
  w.click(tomorrow);
  w.click(nextMonth);
  same([w.pressed(), w.apply().disabled], [["7 ngày gần nhất"], false]);
  w.click(today);
  assert.strictEqual(w.apply().disabled, true);
  w.click(today);
  w.click(w.apply());
  same(w.received, [R("2027-03-11", "2027-03-11")]);
});

test("[H29] [H10] two months: period, today and spoken state only in the day's own month when it is shown", () => {
  const w = makeWorld();
  w.open(R("2027-02-27", "2027-03-02"));
  const selected = () => w.cells().filter((e) => e.parent.getAttribute("aria-selected") === "true").map(iso);
  same(w.marked().map((e) => [iso(e), e.getAttribute("data-mark")]), [
    ["2027-02-27", "start"], ["2027-02-28", "between"], ["2027-03-01", "between"], ["2027-03-02", "end"],
  ]);
  same(selected(), ["2027-02-27", "2027-02-28", "2027-03-01", "2027-03-02"]);
  for (const day of ["2027-03-01", "2027-03-02", "2027-03-11"]) {
    const copies = w.dim(day);
    assert.strictEqual(copies.length, 1, day);
    same([copies[0].getAttribute("data-mark"), copies[0].getAttribute("aria-current")], ["", null]);
    assert.strictEqual(copies[0].getAttribute("aria-label"), w.day(day).getAttribute("aria-label").split(", ").slice(0, 3).join(", "));
  }
  assert.ok(w.day("2027-03-02").getAttribute("aria-label").includes(DICT.vi["nperiod.day.end"]));
  same(w.cells().filter((e) => e.getAttribute("aria-current")), [w.day("2027-03-11")]);
  w.click(w.dim("2027-03-05")[0]);
  same(w.marked(), [w.day("2027-03-05")]);
  same(selected(), ["2027-03-05"]);
});

test("[H29] [H28] a dim cell is read with its own month", () => {
  const w = makeWorld({ lang: "en" });
  w.open(P("d7"));
  assert.strictEqual(w.dim("2027-04-01")[0].getAttribute("aria-label"), "Thursday, 1 April 2027");
  assert.strictEqual(w.dim("2027-03-11")[0].getAttribute("aria-label"), "Thursday, 11 March 2027");
});

test("[H29] [H27] two months: focus stays on the pressed dim cell, always one Tab stop", () => {
  setNow(2027, 5, 20);
  const w = makeWorld();
  w.open(P("today"));
  const stops = () => w.cells().filter((e) => e.tabIndex === 0);
  const shownTwice = w.dim("2027-05-03")[0]; // faint in April, plain in May
  w.click(shownTwice);
  assert.strictEqual(w.doc.activeElement, shownTwice);
  same(stops(), [w.day("2027-05-03")]);
  const shownOnce = w.dim("2027-03-30")[0]; // March itself is not on screen
  w.click(shownOnce);
  assert.strictEqual(w.doc.activeElement, shownOnce);
  same(stops(), [shownOnce]);
  assert.ok(w.day("2027-05-20"), "the months did not turn");
  w.click(w.apply());
  same(w.received, [R("2027-03-30", "2027-05-03")]);
});

test("[H29] [H26] arrow keys from a dim cell go on to the day's own month", () => {
  setNow(2027, 5, 20);
  const w = makeWorld();
  w.open(P("today"));
  w.click(w.dim("2027-03-30")[0]);
  w.key("ArrowRight");
  assert.strictEqual(w.doc.activeElement, w.day("2027-03-31"));
  w.key("Tab");
  w.key("Tab", { shiftKey: true });
  assert.strictEqual(w.doc.activeElement, w.day("2027-03-31"));
});

/* ---------- H30: a dim copy is marked when it is all there is ---------- */
const visible = (w) => (w.win.innerWidth <= 640 ? phoneCells(w) : w.cells());
// Every visible cell that shows or says it is chosen: [day, mark, dim or plain].
function chosen(w) {
  const cells = visible(w).filter((e) => e.getAttribute("data-mark"));
  same(cells, visible(w).filter((e) => e.parent.getAttribute("aria-selected") === "true"));
  same(w.marked(), cells, "nothing is marked in the month the phone hides");
  return cells.map((e) => [iso(e).slice(5), e.getAttribute("data-mark"), e.getAttribute("data-dim") ? "dim" : "plain"]);
}

test("[H30] phone: a pressed dim day is marked at once, twice in place is one day", () => {
  setNow(2027, 4, 15);
  const w = makeWorld({ width: 360, height: 640, lang: "en" });
  w.open(P("today"));
  const cell = w.dim("2027-03-30")[0];
  w.click(cell);
  same(chosen(w), [["03-30", "half", "dim"]]);
  same([iso(cell), cell.textContent], ["2027-03-30", "30"]);
  assert.strictEqual(cell.getAttribute("aria-label"), "Tuesday, 30 March 2027, chosen, the other end is still missing");
  w.click(cell);
  same(chosen(w), [["03-30", "only", "dim"]]);
  w.click(cell);
  w.click(w.day("2027-04-02"));
  same(chosen(w), [
    ["03-30", "start", "dim"], ["03-31", "between", "dim"], ["04-01", "between", "plain"], ["04-02", "end", "plain"],
  ]);
  w.click(w.apply());
  same(w.received, [R("2027-03-30", "2027-04-02")]);
});

test("[H30] two months: the dim copy is marked only outside the months on screen", () => {
  setNow(2027, 5, 20);
  const w = makeWorld();
  w.open(P("today"));
  w.click(w.dim("2027-03-30")[0]);
  same(chosen(w), [["03-30", "half", "dim"]]);
  w.click(w.dim("2027-05-01")[0]); // faint in April, plain in May
  same(chosen(w).filter((c) => c[2] === "dim"), [["03-30", "start", "dim"], ["03-31", "between", "dim"]]);
  same(chosen(w).length, 2 + 30 + 1);
  same(chosen(w).pop(), ["05-01", "end", "plain"]);
});

test("[H30] same rule for a preset, the period at opening, turning months and resizing", () => {
  setNow(2027, 4, 3);
  const w = makeWorld({ width: 360, height: 640 });
  const week = [["03-29", "start", "dim"], ["03-30", "between", "dim"], ["03-31", "between", "dim"],
    ["04-01", "between", "plain"], ["04-02", "between", "plain"], ["04-03", "end", "plain"]];
  w.open(P("week"));
  same(chosen(w), week);
  w.click(w.button("nperiod.preset.today"));
  w.click(w.button("nperiod.preset.week"));
  same(chosen(w), week);
  w.click(w.button("nperiod.nav.month_back"));
  const turned = week.map(([day, mark], i) => [day, mark, i < 3 ? "plain" : "dim"]);
  same(chosen(w), turned);
  w.click(w.button("nperiod.nav.month_forward"));
  w.size(1000, 700);
  fire(w, w.win, "resize");
  same(chosen(w), week.map(([day, mark]) => [day, mark, "plain"]));
  w.size(360, 640);
  fire(w, w.win, "resize");
  same(chosen(w), week);
  w.api.close();
  w.open(null, { allowAll: true });
  same(chosen(w), []);
});

test("[H30] [H27] phone: a resize while standing on a dim day changes no day", () => {
  setNow(2027, 4, 15);
  const w = makeWorld({ width: 360, height: 640 });
  w.open(P("today"));
  const cell = w.dim("2027-03-30")[0];
  w.click(cell);
  w.size(360, 700); // the address bar slid away
  fire(w, w.win, "resize");
  same([iso(cell), w.doc.activeElement === cell, cell.tabIndex], ["2027-03-30", true, 0]);
  same(chosen(w), [["03-30", "half", "dim"]]);
  w.click(w.button("nperiod.preset.today"));
  w.click(cell);
  w.click(w.button("nperiod.close"));
  same(w.received, []);
});

test("[H30] today is marked on its dim copy when its month is not on screen", () => {
  setNow(2027, 4, 1);
  const w = makeWorld({ width: 360, height: 640, lang: "en" });
  w.open(P("last_month"));
  const current = () => visible(w).filter((e) => e.getAttribute("aria-current") === "date");
  same(current(), w.dim("2027-04-01"));
  assert.strictEqual(current()[0].getAttribute("aria-label"), "Thursday, 1 April 2027, today");
  w.click(w.button("nperiod.nav.month_forward"));
  same(current(), [w.day("2027-04-01")]);
});

/* ---------- The style sheet: a small cascade, enough for one flat file ---------- */
const CSS = fs.readFileSync(path.join(DASHBOARD, "period-picker.css"), "utf8").replace(/\/\*[^]*?\*\//g, "");
const RULES = [];
(function read(text, media) {
  for (let at = 0; ;) {
    const open = text.indexOf("{", at);
    if (open < 0) return;
    let end = open + 1;
    for (let depth = 1; depth; end++) depth += text[end] === "{" ? 1 : text[end] === "}" ? -1 : 0;
    const head = text.slice(at, open).trim();
    const inside = text.slice(open + 1, end - 1);
    if (head[0] === "@") read(inside, head);
    else for (const selector of head.split(",")) {
      const own = inside.split(";").map((d) => d.split(/:([^]*)/).slice(0, 2).map((x) => x.trim())).filter((d) => d[1]);
      RULES.push({ media, selector: selector.trim(), own, weight: (selector.match(/[.[]/g) || []).length });
    }
    at = end;
  }
})(CSS, "");
function fits(element, simple) {
  if (simple.includes(":")) return false; // hover, focus and pseudo elements are not the resting state
  return simple.match(/\[[^\]]+\]|\.[\w-]+|[\w-]+|\*/g).every((part) => {
    if (part === "*") return true;
    if (part[0] === ".") return element.className.split(" ").includes(part.slice(1));
    if (part[0] !== "[") return element.tag === part;
    const [name, value] = part.slice(1, -1).split("=");
    const has = element.getAttribute(name);
    return value === undefined ? has !== null : has === value.replace(/"/g, "");
  });
}
function matches(element, selector) {
  const parts = selector.split(/\s+/);
  if (!fits(element, parts.pop())) return false;
  for (let e = element.parent; e && parts.length; e = e.parent) if (fits(e, parts[parts.length - 1])) parts.pop();
  return parts.length === 0;
}
function styleOf(w, element, finger) {
  const applies = (media) => !media || (media.includes("max-width")
    ? w.win.innerWidth <= parseInt(media.split("max-width:")[1], 10) : media.includes("coarse") && finger);
  const style = {};
  RULES.filter((r) => applies(r.media) && matches(element, r.selector))
    .sort((a, b) => a.weight - b.weight) // stable: later rules win
    .forEach((r) => r.own.forEach(([name, value]) => { style[name] = value; }));
  return style;
}
const least = (style, side) => Math.max(parseFloat(style[side]) || 0, parseFloat(style["min-" + side]) || 0);

test("[H31] every press area is at least as large as customers have today", () => {
  for (const lang of ["vi", "en"]) for (const finger of [false, true]) for (const width of [320, 360, 640, 641, 860, 861, 1200]) {
    const w = makeWorld({ width, lang });
    w.open(P("d7"), { allowAll: true });
    const phone = width <= 640;
    const css = (e) => styleOf(w, e, finger);
    const atLeast = (e, wide, high) => {
      const got = [least(css(e), "width"), least(css(e), "height")];
      assert.ok(got[0] >= wide && got[1] >= high, [width, finger, e.className, got].join(" "));
    };
    const panel = css(w.dialogs()[0]);
    const cell = parseFloat(panel["--npk-cell"]);
    const pad = 2 * parseFloat(css(w.quick()[0].parent.parent).padding);
    const table = css(phoneMonth(w));
    if (phone) {
      assert.strictEqual(table.width, "100%");
      const asked = { 320: 39.7, 360: 45.4, 640: 85.4 }[width];
      assert.ok((width - pad) / 7 >= asked);
    } else {
      assert.strictEqual(table.width, "calc(var(--npk-cell) * 7)");
      assert.ok(cell >= 40);
      const months = 14 * cell + 16;
      const column = css(w.quick()[0].parent).flex.match(/(\d+)px/);
      assert.strictEqual(!!column, width > 860);
      if (column) assert.ok(Number(column[1]) >= 211);
      assert.ok(months + (column ? Number(column[1]) + 16 : 0) + pad + 2 <= width - 16, "fits " + width);
    }
    assert.ok(cell >= 38);
    visible(w).forEach((e) => same([css(e).height, css(e).width], ["var(--npk-cell)", "100%"]));
    w.quick().forEach((e) => atLeast(e, phone ? 116 : width > 860 ? 0 : 173, phone ? 38 : 42));
    ["year_back", "month_back", "month_forward", "year_forward"].forEach((k) => atLeast(w.button("nperiod.nav." + k), 30, 32));
    atLeast(w.button("nperiod.close"), 53, 36);
    atLeast(w.apply(), 74, 36);
  }
});

const THEMES = {
  light: { "--panel-solid": "#ffffff", "--text": "#0e1116", "--text2": "#3c414a", "--text3": "#5c616b" },
  dark: { "--panel-solid": "#0e1116", "--text": "#f4f3ef", "--text2": "#c9cbd0", "--text3": "#9a9ea8" },
};
const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const luminance = (rgb) => rgb.map((v) => v / 255)
  .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
const contrast = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
// Luminance of an element's text on the panel, its opacity included.
function ink(style, theme) {
  const under = channels(theme["--panel-solid"]);
  const top = channels(theme[style.color.slice(4, -1)]);
  const opacity = Number(style.opacity || 1);
  return luminance(top.map((v, i) => v * opacity + under[i] * (1 - opacity)));
}

test("[H32] a locked arrow still reads as an arrow, and as locked", () => {
  const w = makeWorld();
  w.open(P("d7"));
  const open = w.button("nperiod.nav.month_back");
  const locked = w.button("nperiod.nav.month_forward");
  same([open, locked].map((e) => e.getAttribute("aria-disabled")), ["false", "true"]);
  for (const [name, theme] of Object.entries(THEMES)) {
    const panel = luminance(channels(theme["--panel-solid"]));
    const [on, off] = [open, locked].map((e) => ink(styleOf(w, e), theme));
    assert.ok(contrast(off, panel) >= 3, name + " " + contrast(off, panel));
    assert.ok(contrast(on, off) >= 2, name + " differs only " + contrast(on, off));
  }
});

test("[H30] [H29] colours: a marked dim day looks like a marked plain day, the rest stay faint", () => {
  setNow(2027, 4, 3);
  const w = makeWorld({ width: 360, height: 640 });
  w.open(P("week"));
  const look = (e) => { const { color, background } = styleOf(w, e); return [color, background]; };
  same(look(w.dim("2027-03-30")[0]), look(w.day("2027-04-02")));
  same(look(w.dim("2027-03-29")[0]), look(w.day("2027-04-03")));
  w.click(w.button("nperiod.preset.today"));
  same(look(w.dim("2027-03-30")[0]), ["var(--text3)", "transparent"]);
  same(look(w.day("2027-04-02")), ["var(--text)", "transparent"]);
});

test("[L1] a broken value opens with nothing chosen and can be repaired", () => {
  for (const value of BROKEN.concat([null])) {
    const w = makeWorld();
    w.open(value);
    same([w.pressed(), w.marked(), w.apply().disabled], [[], [], true]);
    assert.ok(w.status().includes("Chưa chọn ngày nào"));
    w.click(w.button("nperiod.preset.d7"));
    w.click(w.apply());
    same(w.received, [P("d7")]);
  }
});

test("[L5] dictionary text is never read as HTML", () => {
  const evil = Object.fromEntries(Object.keys(DICT.vi).map((key) => [key, "<img onerror=x>" + key]));
  const w = makeWorld({ words: evil }); // the stand-in throws on innerHTML
  w.open(null, { allowAll: true });
  assert.ok(w.dialogs()[0].textContent.includes("<img onerror=x>nperiod.title"));
  same(w.dialogs()[0].all((e) => e.tag === "img"), []);
});

test("[L6] a panel left open past midnight moves on by itself", () => {
  const w = makeWorld();
  w.open(P("d7"));
  setNow(2027, 3, 12, 0, 5);
  ticks.forEach((run) => run());
  assert.strictEqual(w.status(), "06/03/2027 - 12/03/2027");
  assert.strictEqual(w.day("2027-03-12").getAttribute("aria-disabled"), "false");
  w.click(w.apply());
  same(w.received, [P("d7")]);
});

test("[section 6] a stored period in the future can be seen and kept", () => {
  const w = makeWorld();
  w.open(R("2027-05-01", "2027-05-10"));
  assert.strictEqual(w.focusedDay(), "2027-05-10");
  w.click(w.apply());
  same(w.received, [R("2027-05-01", "2027-05-10")]);
});

test("[section 6] both dictionaries hold the same keys, no tags, no long dashes", () => {
  same(Object.keys(DICT.vi), Object.keys(DICT.en));
  for (const text of Object.values(DICT.vi).concat(Object.values(DICT.en))) {
    assert.ok(text && !/[<>\u2013\u2014]/.test(text), text);
  }
});

test("[section 6] every word asked for exists in both dictionaries", () => {
  for (const lang of ["vi", "en"]) {
    const w = makeWorld({ lang });
    const missing = [];
    const real = w.win.t;
    w.win.t = (key, vars) => { if (!(key in DICT[lang])) missing.push(key); return real(key, vars); };
    w.open(undefined, { allowAll: true });
    w.click(w.day("2027-03-02"));
    for (let i = 0; i < 12; i++) w.click(w.button("nperiod.nav.month_back"));
    w.api.close();
    w.open(undefined);
    same(missing, []);
  }
});

console.log(count - red + "/" + count + " passed");
process.exit(red ? 1 : 0);
