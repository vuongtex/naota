/* Finds the message a quoted passage came from, scrolls there and lights up exactly those words. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const T = root.NaotaMessageText || require('./message-text.js');
  const A = root.NaotaMessageActions || require('./message-actions.js');

  const PAGES = 8;
  const LIT_MS = 2600;
  const HEAD_ROOM = 48;
  const LOST_MS = 2200;
  const LIT = 'nmsg-source';
  const NEVER = '.na-uquote, button, .tin-lam, .camxuc-tro';
  const INLINE = new Set(['A', 'ABBR', 'B', 'CODE', 'DEL', 'EM', 'I', 'KBD', 'MARK', 'S', 'SMALL', 'SPAN', 'STRONG', 'SUB', 'SUP', 'U']);

  const boxOf = (o) => (typeof o.scroller === 'function' ? o.scroller() : o.scroller);
  const listOf = (v) => Array.from((typeof v === 'function' ? v() : v) || []);

  /** Everything above `message`; a message still waiting to be sent is below all of them. */
  function above(all, message) {
    const list = listOf(all);
    const at = list.indexOf(message);
    return at < 0 ? list : list.slice(0, at);
  }

  /** The visible words of some elements as one string, remembering which node holds what. */
  function gather(els, skip) {
    const pieces = [];
    let text = '';
    const walk = (node) => {
      if (node.nodeType === 3) {
        pieces.push({ node, at: text.length });
        text += node.nodeValue;
      } else if (node.nodeType === 1 && !node.matches(NEVER) && !(skip && node.matches(skip))) {
        const block = !INLINE.has(String(node.tagName).toUpperCase());
        if (block) text += '\n';
        node.childNodes.forEach(walk);
        if (block) text += '\n';
      }
    };
    els.forEach(walk);
    return { text, pieces };
  }

  /** Node and offset holding the letter at `index`. */
  function spot(pieces, index) {
    let p = pieces[0];
    for (const next of pieces) {
      if (next.at > index) break;
      p = next;
    }
    return [p.node, index - p.at];
  }

  /** Best source among the messages on the page now, or null. Among equals the nearest wins, or with `ranked` the first in the list. */
  function locate(o, prepared, tried) {
    const quote = prepared || T.prepareQuote(o.quote);
    const list = listOf(o.messages);
    if (o.ranked) list.reverse();
    let best = null;
    for (let i = list.length - 1; i >= 0 && !(best && best.rank === 3); i--) {
      const msg = list[i];
      let hit = tried && tried.get(msg);
      if (hit === undefined) {
        const part = o.textOf ? o.textOf(msg) : msg;
        const words = gather(!part ? [] : part.nodeType ? [part] : Array.from(part), o.skip);
        const found = T.findQuote(quote, words.text);
        hit = null;
        if (found) {
          const [node, offset] = spot(words.pieces, found.end - 1);
          hit = { message: msg, rank: found.rank, from: spot(words.pieces, found.start), to: [node, offset + 1] };
        }
        if (tried) tried.set(msg, hit);
      }
      if (hit && (!best || hit.rank > best.rank)) best = hit;
    }
    return best;
  }

  // The dry run and the real jump both go through here, so they always agree.
  async function seek(o) {
    const prepared = T.prepareQuote(o.quote);
    if (!prepared.needles.length) return null;
    const tried = new WeakMap();
    const res = await K.pageBack({
      limit: PAGES,
      load: o.loadOlder || null,
      more: o.hasOlder,
      alive: o.alive,
      find: () => locate(o, prepared, tried),
    });
    return res.hit || null;
  }

  function rangeOf(hit) {
    const range = root.document.createRange();
    range.setStart(hit.from[0], hit.from[1]);
    range.setEnd(hit.to[0], hit.to[1]);
    return range;
  }

  let putOut = null;
  function light(hit, flashClass) {
    if (putOut) putOut();
    const marks = root.CSS && root.CSS.highlights;
    if (!marks || !root.Highlight) {
      K.flash(hit.message, flashClass || 'quote-flash', LIT_MS);
      return;
    }
    marks.set(LIT, new root.Highlight(rangeOf(hit)));
    const timer = K.later(() => putOut(), LIT_MS);
    putOut = () => { root.clearTimeout(timer); marks.delete(LIT); putOut = null; };
  }

  function show(o, hit) {
    const folded = hit.from[0].parentNode.closest('.clamped');
    if (folded) A.setFolded(folded.closest('.bubble, .doi-bubble') || folded.parentNode, false);
    if (o.beforeScroll) K.safely(() => o.beforeScroll(hit.message));
    K.reveal(boxOf(o), rangeOf(hit).getBoundingClientRect(), HEAD_ROOM);
    light(hit, o.flashClass);
  }

  let running = null;
  /**
   * o: {quote, messages, ranked, textOf, skip, scroller, loadOlder, hasOlder, alive, beforeScroll, flashClass, notFound}.
   * `scroller` may be a function when the page replaces the box while old messages load.
   * Resolves true when the words were found and shown. A second call while one runs does nothing.
   */
  async function jump(o) {
    if (running && !(running.alive && !running.alive())) return false; // one search at a time, unless that chat was left
    running = o;
    try {
      const hit = await seek(o);
      if (o.alive && !o.alive()) return false;
      if (hit) show(o, hit);
      else K.say(o.notFound || K.word('nmsg.source_gone'), LOST_MS);
      return !!hit;
    } finally { if (running === o) running = null; }
  }

  /** Same search with no message, no scrolling and no light. */
  const probe = async (o) => !!(await seek(o));

  const api = { above, locate, probe, jump };
  root.NaotaQuoteJump = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
