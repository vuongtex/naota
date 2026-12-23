/* Run: node tests/js/test_numbered_lines.js. Drives the script only through a small fake textarea. */
"use strict";
const vm = require("vm"), assert = require("assert").strict;
const source = require("fs").readFileSync(__dirname + "/../../dashboard/numbered_lines.js", "utf8");

/* command: "ok" | "none" (returns false) | "broken" (cuts text) | "silent" (no event)
 * | "split" (removal and each inserted line are separate undo steps, as seen in Chromium).
 * Undo: edits join the open step until the selection really moves. */
function makePage(command = "ok") {
  const listeners = {}, timers = [];
  const document = {
    activeElement: null, commands: 0,
    addEventListener: (type, fn) => (listeners[type] = listeners[type] || []).push(fn),
    execCommand(name, _ui, text) {
      const box = document.activeElement;
      document.commands++;
      if (command === "none") return false;
      if (name === "undo" || name === "redo") return box.travel(name);
      const pieces = command === "split" ? ["", ...text.split(/(?=\n)/)] : [command === "broken" ? text.slice(0, 1) : text];
      for (const piece of name === "delete" ? [""] : pieces) {
        box.replace(piece);
        if (pieces.length > 2) box.open = false;
      }
      box.scrollTop = 999;
      if (command !== "silent") fire(box, "input", { inputType: "insertText", data: text });
      return true;
    },
  };
  function fire(box, type, init = {}) {
    const event = { type, target: box, isComposing: false, data: null, ...init };
    for (const fn of listeners[type] || []) fn(event);
    if (type === "input" && box.onInput) box.onInput(event);
  }
  class Event { constructor(type, init) { Object.assign(this, init, { type }); } }
  class Box {
    constructor(marked, selector = "#chatInput", tag = "TEXTAREA") {
      const parts = marked.split("|");
      this.text = parts.join("");
      this.selectionStart = parts[0].length;
      this.selectionEnd = parts[0].length + (parts.length > 2 ? parts[1].length : 0);
      Object.assign(this, { selector, tagName: tag, maxLength: -1, scrollTop: 40, scrollLeft: 0, undo: [], redo: [], open: false });
      this.parentElement = { scrollTop: 7, scrollLeft: 0, parentElement: null };
      this.onInput = () => { this.draft = this.text; }; // what the page would have saved
      document.activeElement = this;
    }
    get value() { return this.text; }
    set value(v) { this.text = v; this.selectionStart = this.selectionEnd = v.length; this.scrollTop = 0; }
    matches(list) { return list.split(",").some((s) => s.trim() === this.selector); }
    setSelectionRange(a, b) {
      if (a !== this.selectionStart || b !== this.selectionEnd) this.open = false;
      this.selectionStart = a; this.selectionEnd = b;
    }
    dispatchEvent(e) { fire(this, e.type, e); }
    get state() { return [this.text, this.selectionStart, this.selectionEnd]; }
    travel(name) {
      if (!this[name].length) return false;
      this[name === "undo" ? "redo" : "undo"].push(this.state);
      [this.text, this.selectionStart, this.selectionEnd, this.open] = [...this[name].pop(), false];
      fire(this, "input", { inputType: name === "undo" ? "historyUndo" : "historyRedo" });
      return true;
    }
    write(s) { for (const c of s) c === "\n" ? this.enter() : this.type(c, "insertText", { data: c }); return this; }
    replace(s) {
      if (!this.open) this.undo.push(this.state);
      Object.assign(this, { open: true, redo: [] });
      const at = this.selectionStart;
      this.text = this.text.slice(0, at) + s + this.text.slice(this.selectionEnd);
      this.selectionStart = this.selectionEnd = at + s.length;
    }
    type(s, inputType, init = {}, withBefore = true) {
      if (withBefore) fire(this, "beforeinput", { inputType, ...init });
      this.replace(s);
      fire(this, "input", { inputType, ...init });
      return this;
    }
    enter() { return this.type("\n", "insertLineBreak"); }
    press(name) {
      fire(this, "beforeinput", { inputType: name === "undo" ? "historyUndo" : "historyRedo" });
      this.travel(name);
      timers.splice(0).forEach((fn) => fn());
      return this.shown;
    }
    get shown() { return this.text.slice(0, this.selectionStart) + "|" + this.text.slice(this.selectionEnd); }
  }
  vm.runInNewContext(source, { document, Event, setTimeout: (fn, _ms, arg) => timers.push(() => fn(arg)) });
  return { Box, document, fire, timers };
}

let passed = 0;
function test(name, fn) {
  try { fn(); passed++; } catch (e) { process.exitCode = 1; console.log("FAIL " + name + "\n" + e.message); }
}

const TABLE = [
  ["H1", "1. gọi khách|", "1. gọi khách\n2. |"], ["H1", "9) a|", "9) a\n10) |"], ["H1", "  3. a|", "  3. a\n  4. |"],
  ["H1 tab", "1.\ta|", "1.\ta\n2. |"], ["H1 two spaces", "1.  a|", "1.  a\n2. |"],
  ["H1 tab indent", "\t1. a|", "\t1. a\n\t2. |"], ["H1 leading zero", "01. a|", "01. a\n2. |"],
  ["H1 four digits", "2026. kế hoạch|", "2026. kế hoạch\n2027. |"],
  ["H1 nine digits", "123456789. a|", "123456789. a\n123456790. |"], ["H2 space", "1. abc| def", "1. abc\n2. | def"],
  ["H3 leading zero", "01. a|\n02. b", "01. a\n2. |\n3. b"], ["H4 below", "1. a\n2. |\n3. b", "1. a\n|\n3. b"],
  ["H4 indent", "  1. a\n  2. |", "  1. a\n|"], ["H2", "1. abc|def", "1. abc\n2. |def"],
  ["H3", "1. a|\n2. b\n3. c\nchào", "1. a\n2. |\n3. b\n4. c\nchào"],
  ["H3 middle", "x\n1. a|z\n2. b", "x\n1. a\n2. |z\n3. b"], ["H3 gap", "1. a|\n5. b", "1. a\n2. |\n5. b"],
  ["H3 note", "1. a|\n2. b\nghi chú\n3. c", "1. a\n2. |\n3. b\nghi chú\n3. c"],
  ["H3 other mark", "1. a|\n2) b", "1. a\n2. |\n2) b"], ["H3 other indent", "1. a|\n  2. b", "1. a\n2. |\n  2. b"],
  ["H3 spacing", "1. a|\n2.   b", "1. a\n2. |\n3.   b"], ["H4", "1. a\n2. |\nchào", "1. a\n|\nchào"],
  ["H4 at end", "1. a\n2. |", "1. a\n|"], ["H4 not next", "1. a\n5. |", "1. a\n5. \n|"],
  ["H4 other mark", "1) a\n2. |", "1) a\n2. \n|"], ["H5 alone", "1. |", "1. \n|"],
  ["H5 under text", "xin chào\n1. |", "xin chào\n1. \n|"], ["H5 before text", "1. |abc", "1. \n|abc"],
  ["H5 before text in list", "1. a\n2. |abc", "1. a\n2. \n|abc"],
  ["H1 past nine digits", "999999999. a|", "999999999. a\n1000000000. |"], ["H6 selection", "1. a|bc|", "1. a\n2. |"],
  ["H6 selection over lines", "1. a|b\n2. c|d\n3. e", "1. a\n2. |d\n3. e"],
  ...["Giá 1.200.000", "1.5 triệu", "2026 là năm", "Giá 10. ok", "1.gọi", "0912345678. chị Hoa", ""]
    .map((s) => ["H5 plain", s + "|", s + "\n|"]),
];
for (const command of ["ok", "none", "broken", "silent", "split"]) {
  for (const [code, from, to] of TABLE) {
    test(`${code} [${command}] ${JSON.stringify(from)}`, () => {
      const box = new (makePage(command).Box)(from).enter();
      assert.deepEqual([box.shown, box.draft], [to, box.text]); // H8: last report equals final text
    });
  }
}

test("H6 paste, drop, replace, delete, undo stay plain", () => {
  for (const type of ["insertFromPaste", "insertFromDrop", "insertReplacementText", "deleteContentBackward",
    "historyUndo", "historyRedo", undefined]) {
    const box = new (makePage().Box)("1. a|");
    assert.equal(box.type("\n", type).shown, "1. a\n|", String(type));
  }
  assert.equal(new (makePage().Box)("|").type("1. x\n", "insertText", { data: "1. x\n" }).shown, "1. x\n|");
});
test("H6 break while composing: no number, not even once it ends", () => {
  for (const type of ["insertCompositionText", "insertLineBreak", "insertText"]) {
    const page = makePage(), box = new page.Box("1. a|");
    box.type("\n", type, { isComposing: true, data: "\n" });
    page.fire(box, "compositionend"); // timers stay empty: nothing is due later
    assert.deepEqual([box.shown, page.timers.length], ["1. a\n|", 0], type);
  }
});
for (const [type, data] of [["insertLineBreak", null], ["insertText", "\n"], ["insertText", null]]) {
  const page = makePage(), box = new page.Box("1. |"), word = { isComposing: true, data: "a" };
  const compose = (s) => { page.fire(box, "compositionstart"); box.type(s, "insertCompositionText", word); };
  test(`H6 ${type} ${data} inside a word, isComposing false: plain break`, () => {
    compose("a");
    page.fire(box, "beforeinput", { inputType: type, data });
    box.type("", "insertCompositionText", word); // the browser commits the word first
    page.fire(box, "compositionend");
    box.type("\n", type, { data }, false);
    assert.deepEqual([box.shown, box.draft, page.timers.length, page.document.commands], ["1. a\n|", "1. a\n", 0, 0]);
  });
  test("H6 word finished, then a break: numbered", () => {
    compose("1. b");
    page.fire(box, "compositionend");
    assert.equal(box.type("\n", type, { data }).shown, "1. a\n1. b\n2. |");
  });
}
for (const command of ["ok", "split", "silent"]) {
  test(`H7 [${command}] typed list: one line break per undo, redo walks back`, () => {
    const box = new (makePage(command).Box)("|").write("1. goi A\ngoi B\ngoi C\n");
    const stops = [box.shown];
    while (box.undo.length) stops.push(box.press("undo"));
    const lines = ["1. goi A|", "1. goi A\n2. goi B|", "1. goi A\n2. goi B\n3. goi C|", "1. goi A\n2. goi B\n3. goi C\n4. |"];
    for (const line of lines) assert.ok(stops.includes(line), line);
    assert.equal(stops.at(-1), "|");
    if (command === "ok") assert.equal(stops.length, 5);
    while (box.redo.length) assert.ok(stops.includes(box.press("redo")), box.shown);
    assert.deepEqual([box.shown, box.draft], [lines[3], box.text]);
  });
  for (const [from, to] of TABLE.filter(([code]) => /^H[1-46]/.test(code)).map((row) => row.slice(1))) {
    test(`H7 [${command}] one undo, one redo ${JSON.stringify(from)}`, () => {
      const box = new (makePage(command).Box)(from), start = box.state;
      box.enter().press("undo");
      assert.deepEqual([box.state, box.draft], [start, start[0]]);
      assert.deepEqual([box.press("redo"), box.draft], [to, box.text]);
    });
  }
}
test("H7 redo after a new edit follows the new edit", () => {
  const box = new (makePage("split").Box)("1. a|\n2. b\n3. c").enter();
  box.press("undo");
  box.write("x\n").press("undo");
  assert.deepEqual(["undo", "redo", "redo"].map((name) => box.press(name)),
    ["1. a|\n2. b\n3. c", "1. ax|\n2. b\n3. c", "1. ax\n2. |\n3. b\n4. c"]);
});
test("H7 H9 hidden Enter key: undo stops at the break", () => {
  const box = new (makePage().Box)("|").write("1. a");
  box.type("\n", "insertText", { data: null });
  assert.deepEqual([box.shown, box.press("undo")], ["1. a\n2. |", "1. a\n|"]);
});
test("H7 one command whatever the list length; scroll kept", () => {
  const page = makePage(), box = new page.Box("1. a|\n2. b\n3. c").enter();
  assert.equal(page.document.commands, 1);
  assert.deepEqual([box.scrollTop, box.parentElement.scrollTop, page.document.activeElement === box], [40, 7, true]);
});
test("H7 focus elsewhere: other box untouched", () => {
  const page = makePage(), box = new page.Box("1. a|"), other = new page.Box("x|");
  assert.deepEqual([box.enter().shown, other.text, page.document.activeElement === other], ["1. a\n2. |", "x", true]);
});
test("H8 H10 the page never hears unnumbered text; page reply is respected", () => {
  const box = new (makePage().Box)("1. a|"), heard = new Set();
  box.onInput = () => heard.add(box.text);
  box.enter();
  assert.deepEqual([...heard], ["1. a\n2. "]);
  const cleared = new (makePage().Box)("1. a|");
  cleared.onInput = () => { cleared.value = ""; };
  assert.equal(cleared.enter().text, "");
});
test("H9 keyboards that hide the key", () => {
  for (const init of [{ data: "\n" }, { data: null }, { data: "a\n" }]) {
    const box = new (makePage().Box)("1. a|\n2. b");
    box.type("\n", "insertText", init);
    assert.equal(box.shown, "1. a\n2. |\n3. b");
  }
  assert.equal(new (makePage().Box)("1. a|").type("\n", "insertLineBreak", {}, false).shown, "1. a\n2. |");
});
test("H11 999 items inside a 60,000 character box", () => {
  const list = (n, from) => Array.from({ length: n }, (_, i) => `${i + from}. ${"x".repeat(60)}`).join("\n");
  const box = new (makePage().Box)(`1. a|\n${list(998, 2)}`);
  const started = performance.now(), spent = box.enter() && performance.now() - started;
  assert.equal(box.text, `1. a\n2. \n${list(998, 3)}`);
  assert.ok(spent < 100, spent + " ms");
});
test("contract: the six boxes only, new boxes included", () => {
  const page = makePage();
  for (const s of ["#chatInput", ".doi-o", ".hthu-cin textarea", ".hthu-nhap-chu", ".cviec-tua-o5", "#cbTryText"]) {
    assert.equal(new page.Box("1. a|", s).enter().shown, "1. a\n2. |", s);
  }
  for (const other of [[".other"], [".doi-o", "INPUT"]]) assert.equal(new page.Box("1. a|", ...other).enter().shown, "1. a\n|");
});
test("N1 box limited to 2000 characters", () => {
  for (const [body, added] of [[1993, "2. "], [1994, ""]]) {
    const box = new (makePage().Box)(`1. ${"x".repeat(body)}|`, "#cbTryText");
    box.maxLength = 2000; // 3 + body + break + "2. "
    assert.equal(box.enter().text, `1. ${"x".repeat(body)}\n${added}`);
  }
});
test("no em dash", () => assert.ok(!source.includes("\u2014")));
console.log(`${passed} passed`);
