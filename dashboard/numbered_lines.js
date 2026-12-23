/* Continues "1. " / "1) " lists when the owner types a line break in a chat box.
 * Load with a plain script tag before the page's main script. No public surface. */
(function () {
  "use strict";

  const BOXES = "#chatInput, .doi-o, .hthu-cin textarea, .hthu-nhap-chu, .cviec-tua-o5, #cbTryText";
  const BREAK_TYPES = new Set(["insertLineBreak", "insertParagraph"]);
  // Ten digits and more are phone numbers, not list numbers.
  const ITEM = /^([ \t]*)(\d{1,9})([.)])([ \t]+)/;
  const MAX_RECORDS = 100; // line breaks we can undo in one go, per box

  let before = null; // box state just before the current input
  let travel = null; // undo or redo that starts at one of our edits
  let editing = null; // our own edit in progress
  let composing = null; // box whose input method has a word open
  let midWord = false; // the latest typed text or break began inside such a word
  const records = new WeakMap(); // box -> our recent edits, oldest first

  function parseItem(line) {
    const m = ITEM.exec(line);
    return m && { indent: m[1], digits: m[2], mark: m[3], size: m[0].length };
  }

  function isNext(a, b) {
    return a.indent === b.indent && a.mark === b.mark && Number(a.digits) + 1 === Number(b.digits);
  }

  function lineEnd(text, from) {
    const at = text.indexOf("\n", from);
    return at < 0 ? text.length : at;
  }

  /* `caret` sits right after the new break. Returns the replacement that finishes it, or null. */
  function planEdit(text, caret) {
    const start = text.lastIndexOf("\n", caret - 2) + 1;
    const current = parseItem(text.slice(start, caret - 1));
    if (!current) return null;
    const end = lineEnd(text, caret);

    if (current.size === caret - 1 - start) {
      if (start === 0 || text.slice(caret, end).trim()) return null;
      const above = parseItem(text.slice(text.lastIndexOf("\n", start - 2) + 1, start - 1));
      if (!above || !isNext(above, current)) return null;
      return { from: start, to: end, insert: "", caret: start };
    }

    let insert = current.indent + (Number(current.digits) + 1) + current.mark + " ";
    const plan = { from: caret, to: caret, insert, caret: caret + insert.length };
    let last = current;
    for (let pos = end + 1; pos <= text.length; ) {
      const stop = lineEnd(text, pos);
      const item = parseItem(text.slice(pos, stop));
      if (!item || !isNext(last, item)) break;
      const digitsAt = pos + item.indent.length;
      insert += text.slice(plan.to, digitsAt) + (Number(item.digits) + 1);
      plan.to = digitsAt + item.digits.length;
      last = item;
      pos = stop + 1;
    }
    plan.insert = insert;
    return plan;
  }

  function scrollKeeper(box) {
    const saved = [];
    for (let el = box; el; el = el.parentElement) saved.push([el, el.scrollTop, el.scrollLeft]);
    return () => saved.forEach(([el, top, left]) => {
      if (el.scrollTop !== top) el.scrollTop = top;
      if (el.scrollLeft !== left) el.scrollLeft = left;
    });
  }

  function runCommand(box, plan) {
    // The command edits whatever has focus, so never run it for another box.
    if (document.activeElement !== box) return;
    try {
      if (plan.to > plan.from) box.setSelectionRange(plan.from, plan.to);
      document.execCommand(plan.insert ? "insertText" : "delete", false, plan.insert);
    } catch (_) { /* The caller checks the text and repairs it. */ }
  }

  /* Browsers add typing to the open undo step until the selection really moves. */
  function closeUndoStep(box) {
    if (document.activeElement !== box) return false;
    const [start, end] = [box.selectionStart, box.selectionEnd];
    box.setSelectionRange(start - 1, start - 1);
    box.setSelectionRange(start, end);
    return true;
  }

  function continueList(box, prior) {
    const { value: text, selectionStart: at } = box;
    const plan = planEdit(text, at);
    if (!plan) return;
    const target = text.slice(0, plan.from) + plan.insert + text.slice(plan.to);
    // A full box would cut the owner's last characters to make room for the number.
    if (box.maxLength > 0 && target.length > box.maxLength) return;

    const start = prior && prior.closed ? prior : { text, start: at, end: at };
    if (start !== prior) closeUndoStep(box);
    const restoreScroll = scrollKeeper(box);
    editing = { box, reported: null };
    try {
      runCommand(box, plan);
      // The page may already have changed the box in response, so trust what was reported.
      const done = editing.reported === target || box.value === target;
      if (!done) box.value = target;
      if (box.value === target) box.setSelectionRange(plan.caret, plan.caret);
      if (editing.reported !== target) box.dispatchEvent(new Event("input", { bubbles: true }));
      // Replacing a long run leaves the view at its end; one insertion is revealed natively.
      if (!done || (plan.insert && plan.to > plan.from)) restoreScroll();
      if (!done) return;
      // At worst the browser undoes the break, the removal and each inserted line separately.
      const steps = plan.insert.split("\n").length + 2;
      const made = { start, target, caret: plan.caret, steps };
      records.set(box, [...(records.get(box) || []), made].slice(-MAX_RECORDS));
    } finally {
      editing = null;
    }
  }

  function hasArrived(text, undo, { start, target, caret }) {
    if (undo) return text === start.text;
    // Words typed right after the number may belong to the same step.
    return text.length >= target.length && text.startsWith(target.slice(0, caret)) && text.endsWith(target.slice(caret));
  }

  /* The browser made one step; take the remaining pieces of the same line break too. */
  function finishTravel({ box, undo, record, seen }) {
    if (box.value !== seen || document.activeElement !== box) return;
    const { start, target, caret } = record;
    const restoreScroll = scrollKeeper(box);
    editing = { box, reported: seen };
    try {
      for (let left = record.steps - 1, last = null; left > 0 && box.value !== last; left--) {
        last = box.value;
        // Without the words before the break we are already past it.
        if (hasArrived(last, undo, record) || !last.startsWith(start.text.slice(0, start.start))) break;
        document.execCommand(undo ? "undo" : "redo");
      }
      if (undo && box.value === start.text) box.setSelectionRange(start.start, start.end);
      if (!undo && box.value === target) box.setSelectionRange(caret, caret);
      if (!undo) restoreScroll();
      if (editing.reported !== box.value) box.dispatchEvent(new Event("input", { bubbles: true }));
    } finally {
      editing = null;
    }
  }

  function isBox(el) {
    return Boolean(el) && el.tagName === "TEXTAREA" && el.matches(BOXES);
  }

  function isTypedBreak(event, box, prior) {
    const caret = box.selectionStart;
    if (caret !== box.selectionEnd || box.value[caret - 1] !== "\n") return false;
    if (BREAK_TYPES.has(event.inputType)) return true;
    // Some on-screen keyboards deliver Enter as ordinary text.
    if (event.inputType !== "insertText") return false;
    if (event.data === "\n") return true;
    // Exactly one character went in at the caret, and it is the break.
    return Boolean(prior) && prior.box === box && caret === prior.start + 1 &&
      box.value.length === prior.text.length - (prior.end - prior.start) + 1;
  }

  document.addEventListener("compositionstart", (event) => { composing = event.target; }, true);
  document.addEventListener("compositionend", () => { composing = null; }, true);

  document.addEventListener("beforeinput", (event) => {
    const box = event.target;
    if (editing || !isBox(box)) return;
    const { value: text, selectionStart: start, selectionEnd: end } = box;
    const type = event.inputType;
    const list = records.get(box) || [];
    travel = null; // a page may cancel an undo, leaving this set
    if (type === "historyUndo" || type === "historyRedo") {
      const undo = type === "historyUndo";
      const record = list.findLast((r) => (undo ? r.target : r.start.text) === text);
      travel = record && { box, undo, record };
      return;
    }
    // A new edit from here replaces whatever could be redone from here.
    records.set(box, list.filter((r) => r.start.text !== text));
    before = { box, text, start, end, closed: false };
    const isBreak = BREAK_TYPES.has(type) || (type === "insertText" && event.data === "\n");
    // Shift+Enter reports isComposing false inside a word, and the word is closed before `input`.
    if (isBreak || type === "insertText") midWord = event.isComposing || composing === box;
    if (!isBreak || midWord) return;
    if (planEdit(text.slice(0, start) + "\n" + text.slice(end), start + 1)) before.closed = closeUndoStep(box);
  }, true);

  // Capture phase: the number is in place before the page's own input listeners run.
  document.addEventListener("input", (event) => {
    const box = event.target;
    if (editing && box === editing.box) editing.reported = box.value;
    if (editing || !isBox(box)) return;
    const [prior, trip] = [before, travel];
    before = travel = null;
    if (trip && trip.box === box) {
      // The browser is still filing this step; running another now would mix up their order.
      setTimeout(finishTravel, 0, { ...trip, seen: box.value });
    } else if (!event.isComposing && !midWord && composing !== box && isTypedBreak(event, box, prior)) {
      continueList(box, prior && prior.box === box ? prior : null);
    }
  }, true);
})();
