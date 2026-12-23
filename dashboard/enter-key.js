/* What Enter means in a chat box, safe with Vietnamese and other input methods. */
(function (root) {
  'use strict';

  const SETTLE_MS = 50;

  /** True when a finger is the main pointer. Unknown counts as a desktop. */
  function isTouchFirst() {
    try { return !!root.matchMedia('(pointer: coarse)').matches; } catch (e) { return false; }
  }

  /** Follow word composition in one box, or in an area whose boxes get redrawn. */
  function watch(area) {
    let el = null;
    let endedAt = -Infinity;
    let endedIn = null;
    const start = (e) => { el = e.target; };
    const end = (e) => { endedIn = e.target; endedAt = e.timeStamp; el = null; };
    const leave = (e) => { if (e.target === el) el = null; };
    const pairs = [['compositionstart', start], ['compositionupdate', start], ['compositionend', end], ['focusout', leave]];
    pairs.forEach(([type, fn]) => area.addEventListener(type, fn, true));
    return {
      /** Without an event: is a word being composed right now? With one: also counts the Enter that ended it. */
      busy(e) {
        if (el && !el.isConnected) el = null; // the page redrew the box in the middle of a word
        return e ? el === e.target || (endedIn === e.target && e.timeStamp - endedAt < SETTLE_MS) : !!el;
      },
      dispose: () => pairs.forEach(([type, fn]) => area.removeEventListener(type, fn, true)),
    };
  }

  const isEnter = (e, watcher) => e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229
    && !(watcher && watcher.busy(e)) && !isTouchFirst();

  /** Would this Enter send? Only answers; the event is left alone. A key held down is not a new Enter. */
  const isSend = (e, watcher) => isEnter(e, watcher) && !e.repeat;

  /**
   * Ask on every keydown: true means send now. Handles the event itself: the line break is
   * stopped when sending and when Enter is held down; otherwise the key does its normal job.
   */
  function shouldSend(e, watcher) {
    if (!isEnter(e, watcher)) return false;
    e.preventDefault();
    return !e.repeat;
  }

  const api = { isTouchFirst, watch, isSend, shouldSend };
  root.NaotaEnterKey = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
