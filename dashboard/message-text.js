/* Text rules shared by every chat screen. Pure: no page, no clock, runs in Node. */
(function (root) {
  'use strict';

  const QUOTE_MAX = 1200;
  const CUT_MARK = ' …';
  const PREVIEW_MAX = 90;
  const FOLD_LINES = 10;
  const FOLD_CHARS = 900;
  const PARTIAL_MIN = 24;
  const PARTIAL_SHARE = 3;
  const SECONDS_BELOW = 1e11; // as seconds this is year 5138, as milliseconds it is 1973

  const str = (v) => (v == null ? '' : String(v));

  // ---- time ----------------------------------------------------------------
  function toDate(ts) {
    if (ts == null || ts === '' || typeof ts === 'boolean') return null;
    let ms;
    if (ts instanceof Date) ms = ts.getTime();
    else if (typeof ts === 'number' || /^\s*\d+(\.\d+)?\s*$/.test(ts)) {
      const n = Number(ts);
      ms = n < SECONDS_BELOW ? n * 1000 : n;
    } else ms = Date.parse(str(ts).trim().replace(/^(\d{4}-\d\d-\d\d) (?=\d)/, '$1T'));
    if (!(ms > 0)) return null;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  /** Viewer-local time of a message, or null when the stored time is missing or broken. */
  function clock(ts) {
    const d = toDate(ts);
    if (!d) return null;
    const two = (n) => String(n).padStart(2, '0');
    return {
      time: two(d.getHours()) + ':' + two(d.getMinutes()),
      weekday: d.getDay(),
      day: two(d.getDate()),
      month: two(d.getMonth() + 1),
      year: String(d.getFullYear()),
    };
  }

  // ---- cutting ---------------------------------------------------------------
  const segmenter = typeof Intl !== 'undefined' && Intl.Segmenter
    ? new Intl.Segmenter(undefined, { granularity: 'grapheme' }) : null;

  /** Characters as a reader counts them: an accented letter or a family emoji is one. */
  function letters(text) {
    if (segmenter) return Array.from(segmenter.segment(text), (s) => s.segment);
    return text.match(/\P{M}(?:\p{M}|\u200d\P{M})*|\p{M}/gu) || [];
  }

  function clip(text, max, mark) {
    const tail = mark || '…';
    if (text.length <= max) return text;
    const all = letters(text);
    if (all.length <= max) return text;
    let kept = all.slice(0, max - tail.length).join('');
    if (!/^\s/.test(all[max - tail.length])) {
      const space = kept.search(/\s\S*$/);
      // One endless word must not cost the reader most of the text.
      if (space >= kept.length / 2) kept = kept.slice(0, space);
    }
    return kept.trimEnd() + tail;
  }

  const oneLine = (text) => str(text).replace(/\s+/g, ' ').trim();
  const clipLine = (text, max) => clip(oneLine(text), max);

  // ---- markdown to words -------------------------------------------------------
  const FENCE = '(?:^|\\n)[ \\t>]*(`{3,}|~{3,})[^\\n`]*(?:\\n([\\s\\S]*?))??(?:\\n[ \\t>]*\\1[`~]*[ \\t]*(?=\\n|$)|$)';
  const BLOCKS = new RegExp(FENCE + '|<!--[\\s\\S]*?(?:-->|$)', 'g');
  const WORD = '\\p{L}\\p{N}';
  const HAS_WORDS = new RegExp('[' + WORD + '\\p{Extended_Pictographic}]', 'u');
  const RULE = /^\s*(?:\|?\s*:?-{2,}:?\s*(?:\|\s*:?-+:?\s*)*\|?|([-*_])(?:\s*\1){2,}|=+)\s*$/;
  const LEAD = /^\s*(?:#{1,6}(?:\s+|$)|>\s?|[-*+](?:\s+|$)|\d{1,9}[.)](?:\s+|$)|\[[ xX]\]\s+)/;
  const EMPHASIS = [
    /(\*\*|~~)(?=\S)([^\n]*?\S)\1/g,
    new RegExp('(^|[^' + WORD + '_])__(?=\\S)(.*?\\S)__(?![' + WORD + '_])', 'gu'),
    new RegExp('(^|[^' + WORD + '*])\\*(?=\\S)([^*]*?\\S)\\*(?![' + WORD + '*])', 'gu'),
    new RegExp('(^|[^' + WORD + '_])_(?=\\S)([^_]*?\\S)_(?![' + WORD + '_])', 'gu'),
  ];

  function plainLine(line) {
    let s = line;
    while (LEAD.test(s)) s = s.replace(LEAD, '');
    const kept = [];
    const keep = (text) => '\u0001' + (kept.push(text) - 1) + '\u0002';
    // Code and escaped signs are literal: hide them from the passes below.
    s = s.replace(/(`+)(?!`)(.+?)\1(?!`)/g, (m, tick, code) => keep(code.trim()))
      .replace(/\\([\\`*_{}[\]()#+.!|~>-])/g, (m, sign) => keep(sign));
    if (/^\s*\|/.test(s)) s = s.replace(/^\s*\|/, '').replace(/\|\s*$/, '').replace(/\s*\|\s*/g, ' · ');
    s = s.replace(/!?\[\[([^\]|]*\|)?([^\]]*)\]\]/g, '$2')
      .replace(/!?\[([^\]]*)\]\((?:[^()\s]|\([^()]*\))*(?:\s+"[^"]*")?(?:\)|\s*…?$)/g, '$1')
      .replace(/!?\[([^\]]+)\]\[[^\]]*\]/g, '$1')
      .replace(/<(https?:[^>\s]+)>/g, '$1');
    s = s.replace(EMPHASIS[0], '$2');
    for (let i = 1; i < EMPHASIS.length; i++) s = s.replace(EMPHASIS[i], '$1$2');
    // A pair cut in half by the server's length limit leaves one opening mark behind.
    s = s.replace(/(^|[\s(])(?:\*\*|__|~~|`+|\*)(?=\S)/g, '$1');
    return oneLine(s.replace(/\u0001(\d+)\u0002/g, (m, i) => kept[i]));
  }

  /** Lines of an answer that carry words, as [{text, heading}]. */
  function readable(md, opts) {
    const o = opts || {};
    let text = str(md).replace(/\r\n?/g, '\n');
    if (o.stripHidden) {
      try { text = str(o.stripHidden(text)); } catch (e) { /* the built-in pass below still runs */ }
    }
    text = text.replace(BLOCKS, (m, tick, code) => (tick && o.keepCode && code ? '\n' + code : '\n'))
      .replace(/<!-?$/, '');
    const lines = text.split('\n');
    const out = [];
    for (let i = 0; i < lines.length; i++) {
      if (RULE.test(lines[i])) continue;
      const clean = plainLine(lines[i]);
      if (!HAS_WORDS.test(clean)) continue;
      out.push({
        text: clean,
        heading: /^\s{0,3}#{1,6}\s/.test(lines[i]) || /^=+\s*$/.test(lines[i + 1] || ''),
      });
      if (o.firstOnly) break;
    }
    return out;
  }

  const firstLine = (md, stripHidden) => (readable(md, { stripHidden, firstOnly: true })[0] || { text: '' }).text;

  function titleOf(md, stripHidden) {
    const lines = readable(md, { stripHidden });
    const best = lines.find((l) => l.heading) || lines[0];
    return best ? best.text : '';
  }

  // ---- quoting -----------------------------------------------------------------
  /** What travels in a message when `quote` is the passage and `question` is what was typed. */
  function composeQuote(quote, question) {
    const ask = str(question);
    const tidy = str(quote).replace(/\r\n?/g, '\n').replace(/[ \t]+$/gm, '')
      .replace(/\n{3,}/g, '\n\n').replace(/^\n+/, '').trimEnd();
    if (!tidy.trim()) return ask;
    const head = clip(tidy, QUOTE_MAX, CUT_MARK).split('\n').map((l) => (l ? '> ' + l : '>')).join('\n');
    return ask.trim() ? head + '\n\n' + ask.replace(/^(?:[ \t]*\r?\n)+/, '') : head;
  }

  function splitQuote(text) {
    const all = str(text);
    const m = /^(?:>[^\n]*(?:\n|$))+/.exec(all);
    if (!m) return { quote: '', rest: all };
    const quote = m[0].replace(/\r/g, '').replace(/\n$/, '').split('\n').map((l) => l.replace(/^> ?/, '')).join('\n').trim();
    if (!quote) return { quote: '', rest: all };
    return { quote, rest: all.slice(m[0].length).replace(/^(?:[ \t]*\r?\n)+/, '') };
  }

  function previewQuote(quote) {
    const lines = readable(quote, { keepCode: true }).map((l) => l.text);
    return clipLine(lines.length ? lines.join(' ') : quote, PREVIEW_MAX);
  }

  function isLong(text) {
    const s = str(text).trimEnd();
    if (s.split(/\r\n|\r|\n/).length > FOLD_LINES) return true;
    return s.length > FOLD_CHARS && Array.from(s).length > FOLD_CHARS;
  }

  // ---- finding a passage ---------------------------------------------------------
  const NOISE = /[^\p{L}\p{N}\p{M}\p{Extended_Pictographic}]+|\ufe0f/gu;
  const lower = (text) => text.normalize('NFC').toLowerCase();
  const fold = (text, literal) => lower(text).replace(literal ? /\s+/g : NOISE, '');

  /** Same letters as fold(), plus where each one came from in `text`. */
  function foldMap(text, literal) {
    const from = [];
    const to = [];
    let out = '';
    const parts = /\P{M}\p{M}*|\p{M}+/gu;
    for (let m = parts.exec(text); m; m = parts.exec(text)) {
      const f = fold(m[0], literal);
      for (let i = 0; i < f.length; i++) { from.push(m.index); to.push(m.index + m[0].length); }
      out += f;
    }
    return { text: out, from, to };
  }

  /** Prepare a passage once, then try it on many texts. */
  function prepareQuote(quote) {
    const raw = str(quote);
    const plain = readable(raw, { keepCode: true }).map((l) => l.text).join('\n');
    let literal = false;
    let needles = [fold(plain), fold(raw)].filter(Boolean);
    if (!needles.length) { // nothing but signs, for instance "???"
      literal = true;
      needles = [fold(raw.replace(/…\s*$/, ''), true)].filter(Boolean);
    }
    return { literal, needles: Array.from(new Set(needles)) };
  }

  function longestRun(needle, hay) {
    const least = Math.max(PARTIAL_MIN, Math.ceil(needle.length / PARTIAL_SHARE));
    if (needle.length <= least) return null;
    // Any run of `least` letters covers one whole block of this size, so a few lookups are enough.
    const step = Math.floor(least / 2);
    let best = null;
    for (let i = 0; i + step <= needle.length; i += step) {
      if (best && i + step <= best.needleEnd) continue;
      const seed = needle.slice(i, i + step);
      for (let at = hay.indexOf(seed); at >= 0; at = hay.indexOf(seed, at + step)) {
        let a = 0;
        while (i - a > 0 && at - a > 0 && needle[i - a - 1] === hay[at - a - 1]) a++;
        let b = step;
        while (i + b < needle.length && needle[i + b] === hay[at + b]) b++;
        if (a + b >= least && (!best || a + b > best.end - best.start)) {
          best = { start: at - a, end: at + b, needleEnd: i + b };
        }
      }
    }
    return best;
  }

  /**
   * Where a prepared passage sits in `text`: {rank, start, end} with offsets in `text`, or null.
   * rank 3 whole passage, 2 whole but only inside longer words, 1 a long enough part of it.
   */
  function findQuote(prepared, text) {
    const source = str(text);
    const hay = fold(source, prepared.literal);
    let map = null;
    const answer = (rank, start, end) => {
      map = map || foldMap(source, prepared.literal);
      return { rank, start: map.from[start], end: map.to[end - 1] };
    };
    const wordChar = (i) => i >= 0 && i < source.length && HAS_WORDS.test(source[i]);
    let inside = null;
    for (const needle of prepared.needles) {
      for (let at = hay.indexOf(needle); at >= 0; at = hay.indexOf(needle, at + 1)) {
        const hit = answer(3, at, at + needle.length);
        // Only a short passage can sit inside a longer word by accident.
        if (needle.length >= PARTIAL_MIN || (!wordChar(hit.start - 1) && !wordChar(hit.end))) return hit;
        inside = inside || Object.assign(hit, { rank: 2 });
      }
    }
    if (inside || prepared.literal) return inside;
    let best = null;
    for (const needle of prepared.needles) {
      const run = longestRun(needle, hay);
      if (run && (!best || run.end - run.start > best.end - best.start)) best = run;
    }
    return best && answer(1, best.start, best.end);
  }

  const api = {
    QUOTE_MAX, PARTIAL_MIN, clock, clip, clipLine, oneLine, readable, firstLine, titleOf,
    composeQuote, splitQuote, previewQuote, isLong, prepareQuote, findQuote, fold,
  };
  root.NaotaMessageText = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
