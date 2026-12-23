/* Shared date period picker. Public surface: window.NaotaPeriod (see the bottom).
   Loading this file touches nothing on screen; DOM work starts in open(). */
(function () {
  "use strict";
  // The file may be listed by two pages: a second load must not orphan an open panel.
  if (window.NaotaPeriod) return;

  const MS_PER_DAY = 86400000;
  const PHONE = "(max-width: 640px)";
  const CELLS = 42; // six weeks, so the panel never changes height between months
  const EARLIEST_MONTH = 1000 * 12 + 1; // four-digit years only, with room for the left month

  const say = (key, vars) => (typeof window.t === "function" ? String(window.t(key, vars)) : key);

  /* ---------- Calendar days as whole numbers ----------
     A day is its count since 1970-01-01. Whole-number arithmetic cannot be
     upset by 23 or 25 hour days; UTC is only used as a neutral calendar. */
  const dayNumber = (year, month, day) => Date.UTC(year, month, day) / MS_PER_DAY;

  function today() {
    const now = new Date();
    return dayNumber(now.getFullYear(), now.getMonth(), now.getDate());
  }

  function parts(day) {
    const date = new Date(day * MS_PER_DAY);
    return { year: date.getUTCFullYear(), month: date.getUTCMonth(), day: date.getUTCDate() };
  }

  const pad = (number, size) => String(number).padStart(size, "0");

  function toIso(day) {
    const p = parts(day);
    return pad(p.year, 4) + "-" + pad(p.month + 1, 2) + "-" + pad(p.day, 2);
  }

  function toText(day) {
    const p = parts(day);
    return pad(p.day, 2) + "/" + pad(p.month + 1, 2) + "/" + pad(p.year, 4);
  }

  function fromIso(text) {
    const match = typeof text === "string" && /^([1-9]\d{3})-(\d\d)-(\d\d)$/.exec(text);
    if (!match) return null;
    const day = dayNumber(+match[1], +match[2] - 1, +match[3]);
    // 30 February rolls over to March, so a real date is one that survives the round trip.
    return toIso(day) === text ? day : null;
  }

  const weekdayOf = (day) => (((day + 3) % 7) + 7) % 7; // Monday is 0
  const monthOf = (day) => parts(day).year * 12 + parts(day).month;
  const firstOf = (month) => dayNumber(Math.floor(month / 12), month % 12, 1);

  function sameDayIn(month, day) {
    return Math.min(firstOf(month) + parts(day).day - 1, firstOf(month + 1) - 1);
  }

  /* ---------- Periods ---------- */
  const PRESETS = [
    { code: "today", key: "nperiod.preset.today", span: (now) => [now, now] },
    { code: "yesterday", key: "nperiod.preset.yesterday", span: (now) => [now - 1, now - 1] },
    { code: "d7", key: "nperiod.preset.d7", span: (now) => [now - 6, now] },
    { code: "d30", key: "nperiod.preset.d30", span: (now) => [now - 29, now] },
    { code: "d90", key: "nperiod.preset.d90", span: (now) => [now - 89, now] },
    {
      code: "last_month",
      key: "nperiod.preset.last_month",
      span: (now) => [firstOf(monthOf(now) - 1), firstOf(monthOf(now)) - 1],
    },
    { code: "week", key: "nperiod.preset.week", span: (now) => [now - weekdayOf(now), now] },
    { code: "month", key: "nperiod.preset.month", span: (now) => [firstOf(monthOf(now)), now] },
  ];

  const presetOf = (code) => PRESETS.find((preset) => preset.code === code);

  function clean(value, fallback) {
    if (value && typeof value === "object") {
      if (value.preset !== undefined) {
        if (presetOf(value.preset)) return { preset: value.preset };
      } else {
        const from = fromIso(value.from);
        const to = fromIso(value.to);
        if (from !== null && to !== null && from <= to) return { from: value.from, to: value.to };
      }
    }
    return fallback === undefined || fallback === null ? null : clean(fallback);
  }

  function spanOf(value) {
    const period = clean(value);
    if (!period) return null;
    return period.preset
      ? presetOf(period.preset).span(today())
      : [fromIso(period.from), fromIso(period.to)];
  }

  function dates(value) {
    const span = spanOf(value);
    return span && { from: toIso(span[0]), to: toIso(span[1]) };
  }

  const spanText = (span) =>
    span[0] === span[1] ? toText(span[0]) : toText(span[0]) + " - " + toText(span[1]);

  function datesLabel(value) {
    const span = spanOf(value);
    return span ? spanText(span) : "";
  }

  function label(value) {
    const period = clean(value);
    if (!period) return say("nperiod.all");
    return period.preset ? say(presetOf(period.preset).key) : datesLabel(period);
  }

  const presets = () =>
    PRESETS.map((preset) => ({
      code: preset.code,
      value: { preset: preset.code },
      label: say(preset.key),
    }));

  /* ---------- Words for the calendar ---------- */
  const MONTHS = [
    "nperiod.month.1", "nperiod.month.2", "nperiod.month.3", "nperiod.month.4",
    "nperiod.month.5", "nperiod.month.6", "nperiod.month.7", "nperiod.month.8",
    "nperiod.month.9", "nperiod.month.10", "nperiod.month.11", "nperiod.month.12",
  ];
  const WEEKDAYS_SHORT = [
    "nperiod.short.mon", "nperiod.short.tue", "nperiod.short.wed", "nperiod.short.thu",
    "nperiod.short.fri", "nperiod.short.sat", "nperiod.short.sun",
  ];
  const WEEKDAYS_FULL = [
    "nperiod.full.mon", "nperiod.full.tue", "nperiod.full.wed", "nperiod.full.thu",
    "nperiod.full.fri", "nperiod.full.sat", "nperiod.full.sun",
  ];

  const monthTitle = (month) => say(MONTHS[month % 12], { year: Math.floor(month / 12) });

  /* ---------- The panel ----------
     live is the one open panel, or null:
       choice  undefined = nothing chosen, null = all time, else a clean period
       first   the first clicked day while the other end is missing, else null
       view    the right-hand month; the left one is hidden on phones
       cursor  the one day that Tab reaches; arrow keys move it */
  let live = null;
  // What each event meant when it started. Remembered because the panel may
  // already be closed by the time another listener asks about the same event.
  const verdicts = new WeakMap();

  const page = () => window.document || document;

  function setText(element, text) {
    // Rewriting identical text would make a live region speak again.
    if (element.textContent !== text) element.textContent = text;
  }

  function make(tag, className, parent, attributes) {
    const element = page().createElement(tag);
    if (className) element.className = className;
    for (const name in attributes) element.setAttribute(name, attributes[name]);
    if (parent) parent.appendChild(element);
    return element;
  }

  function makeButton(className, parent, onPress) {
    const button = make("button", className, parent, { type: "button" });
    button.addEventListener("click", () => {
      // Safari does not focus a clicked button by itself.
      if (page().activeElement !== button) button.focus({ preventScroll: true });
      onPress();
    });
    return button;
  }

  function makeIconButton(parent, sign, name, onPress) {
    const button = makeButton("npk-icon", parent, onPress);
    button.setAttribute("aria-label", name);
    make("span", "", button, { "aria-hidden": "true" }).textContent = sign;
    return button;
  }

  const isPhone = () =>
    typeof window.matchMedia === "function"
      ? window.matchMedia(PHONE).matches
      : window.innerWidth <= 640;
  const firstShownMonth = () => (isPhone() ? live.view : live.view - 1);
  // A stored period may end in the future; it must still be possible to look at it.
  const lastDay = () => Math.max(today(), live.latest);
  const lastMonth = () => monthOf(lastDay());

  function buildPanel(allowAll) {
    const layer = make("div", "npk-layer");
    const panel = make("div", "npk-panel", layer, {
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": "npk-title",
      "aria-describedby": "npk-status",
      tabindex: "-1",
    });

    const head = make("div", "npk-head", panel);
    make("h2", "npk-title", head, { id: "npk-title" }).textContent = say("nperiod.title");
    const closeButton = makeIconButton(head, "\u00d7", say("nperiod.close"), close);

    const body = make("div", "npk-body", panel);
    const quick = make("div", "npk-quick", body, {
      role: "group",
      "aria-label": say("nperiod.quick"),
    });
    const quickButtons = [];
    const addQuick = (value, text) => {
      const button = makeButton("npk-quick-item", quick, () => choose(value));
      button.textContent = text;
      quickButtons.push({ button, code: value && value.preset });
    };
    if (allowAll) addQuick(null, say("nperiod.all"));
    presets().forEach((preset) => addQuick(preset.value, preset.label));

    const calendar = make("div", "npk-calendar", body);
    const nav = make("div", "npk-nav", calendar);
    const step = (sign, name, months) =>
      makeIconButton(nav, sign, name, () => turnTo(live.view + months));
    const back = [
      step("\u00ab", say("nperiod.nav.year_back"), -12),
      step("\u2039", say("nperiod.nav.month_back"), -1),
    ];
    const titles = make("div", "npk-months-title", nav, { "aria-live": "polite" });
    const forth = [
      step("\u203a", say("nperiod.nav.month_forward"), 1),
      step("\u00bb", say("nperiod.nav.year_forward"), 12),
    ];

    const grids = make("div", "npk-months", calendar);
    const months = ["npk-month-left", "npk-month-right"].map((id) => {
      const title = make("div", "npk-month-title " + id, titles, { id });
      const table = make("table", "npk-month " + id, grids, { role: "grid", "aria-labelledby": id });
      const headRow = make("tr", "", make("thead", "", table));
      WEEKDAYS_SHORT.forEach((key, index) => {
        const cell = make("th", "", headRow, {
          scope: "col",
          "aria-label": say(WEEKDAYS_FULL[index]),
        });
        cell.textContent = say(key);
      });
      const rows = make("tbody", "", table);
      const cells = [];
      let row;
      for (let index = 0; index < CELLS; index++) {
        if (index % 7 === 0) row = make("tr", "", rows);
        const box = make("td", "", row, { role: "gridcell" });
        const cell = { box, day: null, dim: false, marks: false };
        cell.button = makeButton("npk-day", box, () => pressDay(cell.day));
        cells.push(cell);
      }
      return { title, cells };
    });

    const foot = make("div", "npk-foot", panel);
    const status = make("div", "npk-status", foot, {
      id: "npk-status",
      role: "status",
      "aria-atomic": "true",
    });
    const statusDates = make("div", "npk-status-dates", status);
    const statusHint = make("div", "npk-status-hint", status);
    const applyButton = makeButton("s-btn npk-apply", foot, apply);
    applyButton.textContent = say("nperiod.apply");

    return {
      layer, panel, closeButton, quickButtons, back, forth, months,
      statusDates, statusHint, applyButton,
    };
  }

  /* Bring the whole panel in line with the state. Elements are updated in
     place, never replaced, so keyboard focus survives every action. */
  function paint() {
    const { ui, choice, first, view } = live;
    const shown = shownCells();
    const firstMonth = firstShownMonth();
    const now = today();
    const half = first !== null;
    const span = half ? [first, first] : spanOf(choice);
    live.paintedOn = now;

    ui.quickButtons.forEach(({ button, code }) => {
      const on = !half && (code === null ? choice === null : !!choice && choice.preset === code);
      button.setAttribute("aria-pressed", String(on));
    });

    ui.months.forEach((month, side) => {
      const index = view - 1 + side;
      const start = firstOf(index);
      setText(month.title, monthTitle(index));
      month.cells.forEach((cell, position) => {
        const day = start - weekdayOf(start) + position;
        // Days before the earliest month could not be stored as four-digit years.
        cell.day = day < firstOf(EARLIEST_MONTH - 1) ? null : day;
        const home = monthOf(day);
        cell.dim = home !== index;
        // A dim copy speaks for its day only while the day's own month is off screen.
        cell.marks = shown.includes(cell) && (!cell.dim || home < firstMonth || home > view);
      });
    });
    const stop = cursorCell();
    allCells().forEach((cell) => {
      if (cell.day === null) blankCell(cell);
      else paintDay(cell, now, cell.marks ? span : null, half, cell === stop);
    });

    ui.back.forEach((b) => b.setAttribute("aria-disabled", String(view <= EARLIEST_MONTH)));
    ui.forth.forEach((b) => b.setAttribute("aria-disabled", String(view >= lastMonth())));

    let summary = say("nperiod.none");
    let hint = say("nperiod.hint.start");
    if (half) [summary, hint] = [spanText(span), say("nperiod.hint.other_end")];
    else if (span) [summary, hint] = [spanText(span), ""];
    else if (choice === null) [summary, hint] = [say("nperiod.all"), ""];
    setText(ui.statusDates, summary);
    setText(ui.statusHint, hint);
    ui.applyButton.disabled = !isReady();
  }

  function blankCell({ box, button }) {
    box.removeAttribute("aria-selected");
    button.hidden = true;
    button.tabIndex = -1;
    setText(button, "");
    ["data-day", "data-dim", "data-mark", "aria-label", "aria-current", "aria-disabled"].forEach((name) =>
      button.removeAttribute(name)
    );
  }

  function markOf(day, span, half) {
    if (!span || day < span[0] || day > span[1]) return ["", ""];
    if (half) return ["half", say("nperiod.day.first_end")];
    if (span[0] === span[1]) return ["only", say("nperiod.day.only")];
    if (day === span[0]) return ["start", say("nperiod.day.start")];
    if (day === span[1]) return ["end", say("nperiod.day.end")];
    return ["between", say("nperiod.day.between")];
  }

  /* A dim cell repeats a day of the month before or after. It can be pressed
     like any day. Today and the period are drawn (and spoken) in exactly one
     visible cell of a day: its own month's, or the dim copy when that is all there is. */
  function paintDay({ box, button, day, dim, marks }, now, span, half, isStop) {
    const [mark, spokenMark] = markOf(day, span, half);
    const isToday = day === now && marks;
    const spoken = [
      say("nperiod.day.read", {
        weekday: say(WEEKDAYS_FULL[weekdayOf(day)]),
        day: parts(day).day,
        month: monthTitle(monthOf(day)),
      }),
    ];
    if (isToday) spoken.push(say("nperiod.day.today"));
    if (spokenMark) spoken.push(spokenMark);

    box.setAttribute("aria-selected", String(mark !== ""));
    button.hidden = false;
    button.tabIndex = isStop ? 0 : -1;
    setText(button, String(parts(day).day));
    button.setAttribute("data-day", toIso(day));
    button.setAttribute("data-mark", mark);
    if (dim) button.setAttribute("data-dim", "true");
    else button.removeAttribute("data-dim");
    button.setAttribute("aria-label", spoken.join(", "));
    // Not the disabled attribute: a future day must stay readable, and a press on it still counts as inside.
    button.setAttribute("aria-disabled", String(day > now));
    if (isToday) button.setAttribute("aria-current", "date");
    else button.removeAttribute("aria-current");
  }

  /* ---------- Choosing ---------- */
  const isReady = () => live.first === null && live.choice !== undefined;

  function choose(value) {
    live.choice = value;
    live.first = null;
    const span = spanOf(value);
    if (span) {
      live.view = monthOf(span[1]);
      live.cursor = span[1];
    }
    paint();
  }

  function pressDay(day) {
    if (day === null || day > today()) return;
    live.cursor = day;
    if (live.first === null) {
      live.first = day;
    } else {
      const ends = [live.first, day].sort((a, b) => a - b);
      live.choice = { from: toIso(ends[0]), to: toIso(ends[1]) };
      live.first = null;
    }
    paint();
  }

  function apply() {
    if (!live || !isReady()) return;
    const done = live;
    close();
    try {
      if (typeof done.onApply === "function") done.onApply(clean(done.choice));
    } finally {
      // The page often redraws the very button that just got the focus back.
      if (!live && focusIsLost()) focusAnchor(done);
    }
  }

  /* ---------- Moving around ---------- */
  function turnTo(month) {
    live.view = Math.min(Math.max(month, EARLIEST_MONTH), lastMonth());
    keepCursorShown();
    paint();
  }

  // The day Tab reaches must sit in a month that is on screen.
  function keepCursorShown() {
    const month = monthOf(live.cursor);
    if (month < firstShownMonth() || month > live.view) {
      live.cursor = Math.min(sameDayIn(live.view, live.cursor), lastDay());
    }
  }

  function moveCursor(day) {
    live.cursor = Math.min(Math.max(day, firstOf(EARLIEST_MONTH)), lastDay());
    const month = monthOf(live.cursor);
    if (month > live.view) live.view = month;
    else if (month < firstShownMonth()) live.view = isPhone() ? month : month + 1;
    paint();
    focusCursor();
  }

  const allCells = () => live.ui.months[0].cells.concat(live.ui.months[1].cells);
  // The phone hides the left month, so its cells must never hold the focus.
  const shownCells = () => (isPhone() ? live.ui.months[1].cells : allCells());

  // The cursor's day in its own month; a dim copy only when that month is not shown.
  function cursorCell() {
    const cells = shownCells().filter((cell) => cell.day === live.cursor);
    return cells.find((cell) => !cell.dim) || cells[0];
  }

  function focusCursor() {
    const cell = cursorCell();
    if (cell) cell.button.focus();
  }

  function focusedCell() {
    const active = page().activeElement;
    return allCells().find((cell) => cell.day !== null && cell.button === active);
  }

  function moveByKey(event) {
    const cell = focusedCell();
    if (!cell || event.ctrlKey || event.metaKey || event.altKey) return;
    const day = cell.day;
    const monday = day - weekdayOf(day);
    const months = event.shiftKey ? 12 : 1;
    let target;
    switch (event.key) {
      case "ArrowLeft": target = day - 1; break;
      case "ArrowRight": target = day + 1; break;
      case "ArrowUp": target = day - 7; break;
      case "ArrowDown": target = day + 7; break;
      case "Home": target = monday; break;
      case "End": target = monday + 6; break;
      case "PageUp": target = sameDayIn(monthOf(day) - months, day); break;
      case "PageDown": target = sameDayIn(monthOf(day) + months, day); break;
      default: return;
    }
    event.preventDefault();
    moveCursor(target);
  }

  function keepTabInside(event) {
    const { ui } = live;
    const calendarStop = cursorCell().button;
    const stops = [ui.closeButton, ...ui.quickButtons.map((item) => item.button)];
    stops.push(...ui.back, ...ui.forth, calendarStop);
    if (!ui.applyButton.disabled) stops.push(ui.applyButton);

    const active = page().activeElement;
    // Any focused day stands for the calendar's single Tab stop.
    const at = stops.indexOf(focusedCell() ? calendarStop : active);
    const last = stops.length - 1;
    let target = null;
    if (event.shiftKey) {
      if (at <= 0) target = stops[last];
    } else if (at === last || (at < 0 && !ui.panel.contains(active))) {
      target = stops[0];
    }
    if (!target) return; // the browser's own Tab order is right everywhere else
    event.preventDefault();
    target.focus();
  }

  /* ---------- Place on screen ---------- */
  function place() {
    const anchor = findAnchor(live);
    if (anchor) {
      const box = anchor.getBoundingClientRect();
      // A hidden button measures zero: keep the last place that made sense.
      if (box.width || box.height) live.box = box;
    }
    const { panel } = live.ui;
    const gap = 4;
    const edge = 8;
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const roomX = page().documentElement.clientWidth || window.innerWidth;
    const roomY = window.innerHeight;
    const box = live.box || { left: (roomX - width) / 2, top: 0, bottom: (roomY - height) / 2 };

    let y = box.bottom + gap;
    if (y + height > roomY - edge) {
      const above = box.top - gap - height;
      // The remembered button may itself be off screen after a resize.
      y = above < edge ? roomY - edge - height : Math.min(above, roomY - edge - height);
    }
    const x = Math.min(box.left, roomX - edge - width);
    // Variables rather than left/top: the phone layout can then simply ignore them.
    panel.style.setProperty("--npk-x", Math.round(Math.max(x, edge)) + "px");
    panel.style.setProperty("--npk-y", Math.round(Math.max(y, edge)) + "px");
  }

  function onResize() {
    const cell = focusedCell();
    if (cell && !shownCells().includes(cell)) {
      // Turning to one month would hide the focused day: follow it instead.
      moveCursor(cell.day);
    } else {
      // Phones also resize when the address bar slides away: a dim day in use must stay put.
      if (!cursorCell()) keepCursorShown();
      paint();
    }
    place();
  }

  /* ---------- The button that opened the panel ---------- */
  function findAnchor(state) {
    let element = typeof state.anchor === "function" ? state.anchor() : state.anchor;
    if (element && !element.isConnected && element.id) element = page().getElementById(element.id);
    return element && element.isConnected ? element : null;
  }

  function focusIsLost() {
    const active = page().activeElement;
    return !active || active === page().body || active.isConnected === false;
  }

  function focusAnchor(state) {
    const element = findAnchor(state);
    if (element) element.focus({ preventScroll: true });
  }

  /* ---------- Events ---------- */
  function judge(event) {
    if (verdicts.has(event)) return verdicts.get(event);
    if (!live) return false;
    if (String(event.type).startsWith("key")) return true;
    const path = typeof event.composedPath === "function" ? event.composedPath() : [];
    // The path was fixed when the event started, so it is right even if the target was redrawn.
    return path.length ? path.includes(live.ui.layer) : live.ui.layer.contains(event.target);
  }

  const owns = (event) => !!event && typeof event === "object" && judge(event);

  function onKeyDown(event) {
    verdicts.set(event, judge(event));
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      keepTabInside(event);
    } else {
      moveByKey(event);
    }
  }

  function onMouseDown(event) {
    const mine = judge(event);
    verdicts.set(event, mine);
    if (mine && event.target !== live.ui.layer) return;
    // Otherwise the browser would take the focus away again from the opening button.
    if (mine) event.preventDefault();
    close();
  }

  // Window capture runs before the pages' own document listeners.
  const LISTENERS = [
    ["keydown", onKeyDown, true],
    ["mousedown", onMouseDown, true],
    ["resize", onResize, false],
    ["popstate", close, false],
  ];

  /* ---------- Open and close ---------- */
  function open(options) {
    const { anchor, value, allowAll = false, onApply } = options || {};
    if (live) dismantle();

    const period = clean(value);
    const span = spanOf(period);
    const end = span ? span[1] : today();
    live = {
      anchor,
      onApply,
      choice: period || (allowAll ? null : undefined),
      first: null,
      view: Math.max(monthOf(end), EARLIEST_MONTH),
      cursor: end,
      latest: end,
      box: null,
      ui: null,
      timer: 0,
      paintedOn: 0,
    };
    live.ui = buildPanel(allowAll);
    paint();
    page().body.appendChild(live.ui.layer);
    place();

    LISTENERS.forEach(([type, run, capture]) => window.addEventListener(type, run, capture));
    // Past midnight "today" and the preset dates on screen would be a day old.
    live.timer = setInterval(() => {
      if (live.paintedOn !== today()) paint();
    }, 60000);
    if (live.timer && live.timer.unref) live.timer.unref(); // Node: never keep a test process alive

    const pressed = live.ui.quickButtons.find(
      ({ button }) => button.getAttribute("aria-pressed") === "true"
    );
    if (pressed) pressed.button.focus();
    else if (span) focusCursor();
    else live.ui.quickButtons[0].button.focus();
  }

  function dismantle() {
    const state = live;
    live = null;
    clearInterval(state.timer);
    LISTENERS.forEach(([type, run, capture]) => window.removeEventListener(type, run, capture));
    state.ui.layer.remove();
    return state;
  }

  function close() {
    if (!live) return;
    // If the person has already moved on to something else, leave the focus there.
    const giveBack = focusIsLost() || live.ui.layer.contains(page().activeElement);
    const state = dismantle();
    if (giveBack) focusAnchor(state);
  }

  window.NaotaPeriod = Object.freeze({
    open,
    close: () => close(),
    isOpen: () => live !== null,
    owns,
    clean,
    dates,
    label,
    datesLabel,
    presets,
  });
})();
