"""Replace one passage of a text, without touching the disk.

The passage is looked for word for word first. Failing that, lines are compared by
their canonical form (code_strings.canon), where only layout is ignored. There is no
"close enough": anything else is a refusal with a reason.
"""
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from difflib import SequenceMatcher

from code_strings import CURLY, QUOTES, canon, in_string, lang_for, pieces, spans

BOM = "\ufeff"
DASH = "\u2014"
KEEP_PLACES = 40_000      # places remembered in detail; beyond it only the total is counted
PLACES = 8              # imposed: places named when a passage stands more than once; no more are proven one by one
_BLEND_LIMIT = 32_000_000  # product of the two sizes above which old and new are not aligned
_NUMBERED = re.compile(r"\s*(\d+)\|(.*)$", re.S)
_ESCAPE = re.compile(r"\\(.)", re.S)
_ESCAPED_CR = re.compile(r"\\r(?=\\n)")
_CLOSER = re.compile(r"\s*([)\]}]|</)")
_MAYBE_OPEN = re.compile(r"\s*([-*+] |\d+[.)] |<\w)|.*([,\\=+(\[&|]|=>|\b(do|then|else|begin|try|repeat|ensure|rescue))\s*$")
_WORD_OPEN = re.compile(r"\s*(def|class|module|if|unless|while|until|case|for|begin|function|local function)\b")


class Edit:
    """Outcome. `why` is empty on success, else one of the reason codes used by edit_report."""

    def __init__(self, why="", **kw):
        self.why, self.text, self.count, self.cuts, self.how = why, None, 0, [], set()
        self.places, self.src, self.line = [], None, 0
        self.__dict__.update(kw)

    @property
    def ok(self):
        return not self.why


class Source:
    """A text seen with plain line feeds, able to map back to the text as stored."""

    def __init__(self, raw, name=""):
        self.raw, self.lang, self.name = raw, lang_for(name), name
        self.text = raw.replace("\r\n", "\n")
        self.crs = []
        if len(self.text) != len(raw):
            pos = raw.find("\r\n")
            while pos >= 0:
                self.crs.append(pos - len(self.crs))
                pos = raw.find("\r\n", pos + 2)
        self.lines = self.text.split("\n")
        self.final_newline = len(self.lines) > 1 and not self.lines[-1]
        if self.final_newline:
            self.lines.pop()
        self.starts, at = [], 0
        for line in self.lines:
            self.starts.append(at)
            at += len(line) + 1
        self._canon = self._unit = None

    def line_at(self, pos):
        return max(0, bisect_right(self.starts, pos) - 1)

    def raw_at(self, pos):
        return pos + bisect_left(self.crs, pos)

    def eol_at(self, pos):
        """The kind of line end used where `pos` stands."""
        nl = self.text.find("\n", pos)
        if nl < 0:
            nl = self.text.rfind("\n", 0, pos)
        k = bisect_left(self.crs, nl)
        return "\r\n" if nl >= 0 and k < len(self.crs) and self.crs[k] == nl else "\n"

    def canonical(self):
        """(joined canonical text, start offset of each line in it, state before each line)."""
        if self._canon is None:
            state, out, states, starts, at = (), [], [], [], 1
            for line in self.lines:
                states.append(state)
                text, state = canon(line, state, self.lang)
                out.append(text)
                starts.append(at)
                at += len(text) + 1
            self._canon = "\n" + "\n".join(out) + "\n", starts, states
        return self._canon

    def unit(self):
        """The file's own indentation step as (character, count), or None when unclear."""
        if self._unit is None:
            self._unit = (self._find_unit(),)
        return self._unit[0]

    def _find_unit(self):
        steps, before = Counter(), None     # the first line has nothing above it, so its depth proves no step
        for line, state in zip(self.lines, self.canonical()[2]):
            if line.strip() and not in_string(state):
                ind = indent(line)
                if before is not None and len(ind) > len(before) and ind.startswith(before) and len(set(ind)) == 1:
                    steps[ind[0], len(ind) - len(before)] += 1
                before = ind
        best = steps.most_common(1)
        return best[0][0] if best and best[0][1] * 2 > sum(steps.values()) else None


def indent(line):
    return line[:len(line) - len(line.lstrip(" \t"))]


def positions(hay, needle, step=1):
    """(first places, total) of needle in hay; overlapping ones count unless step is its length."""
    out, pos = [], hay.find(needle)
    while pos >= 0 and len(out) < KEEP_PLACES:
        out.append(pos)
        pos = hay.find(needle, pos + step)
    if pos < 0:
        return out, len(out)
    if step == len(needle):
        return out, hay.count(needle)
    # Knuth-Morris-Pratt: repeated find() would be quadratic on one line said a million times.
    fail, k = [0] * len(needle), 0
    for i in range(1, len(needle)):
        while k and needle[i] != needle[k]:
            k = fail[k - 1]
        k += needle[i] == needle[k]
        fail[i] = k
    total, k, size = 0, 0, len(needle)
    for ch in hay:
        while k and (k == size or ch != needle[k]):
            k = fail[k - 1]
        k += ch == needle[k]
        total += k == size
    return out, total


def replace_text(text, old, new, replace_all=False, name=""):
    """Replace `old` by `new` in `text`; `name` (a file name) tells which language it is."""
    bom = BOM if text.startswith(BOM) else ""
    src = Source(text[len(bom):], name)
    old, new = (s[s.startswith(BOM):].replace("\r\n", "\n") for s in (old, new))
    if not old:
        return Edit("empty", src=src)
    if old == new:
        return Edit("same", src=src)
    done = _exact(src, old, new, replace_all) or _loose(src, old, new, replace_all)
    done.src = src
    if done.ok and all(_stands(src, *cut) for cut in done.cuts) and len(done.cuts) == done.count:
        done.why = "nothing"
    if done.ok:
        if done.text is None:
            done.text = _apply(src, done.cuts)
        done.text = bom + done.text
        if done.text == text:
            done.why = "nothing"
    return done


def _stands(src, a, b, s):
    """`s` keeps the text at a..b and adds to it: does the file already read like that around this place?"""
    text, was = src.text, src.text[a:b]
    ln, rows = src.line_at(a), set()
    for k in positions(s, was)[0]:
        lead, tail = s[:k], s[k + len(was):]
        if "\n" in lead + tail:
            rows.add(ln - lead.count("\n"))
        elif text.startswith(s, a - k) and a >= k and (lead or tail) \
                and not (lead and _is_word(s[0]) and _is_word(text[a - k - 1:a - k])) \
                and not (tail and _is_word(s[-1]) and _is_word(text[b + len(tail):b + len(tail) + 1])):
            return True
    if not rows:
        return False
    whole = was.endswith("\n")      # then nothing of the next line belongs to this place
    end = b if whole else text.find("\n", b)
    want = (text[src.starts[ln]:a] + s + text[b:end if end >= 0 else len(text)]).split("\n")
    if whole and s.endswith("\n"):
        want.pop()
    have, states = src.lines + [""] * src.final_newline, src.canonical()[2] + [()]

    def like(w, k):
        return k < len(have) and (w == have[k] or (indent(w) == indent(have[k]) or not w.strip())
                                  and canon(w, states[k], src.lang)[0] == canon(have[k], states[k], src.lang)[0])
    return any(first >= 0 and all(like(w, first + j) for j, w in enumerate(want)) for first in rows)


def _done_at(src, pos, old, new):
    """The same question for a word for word place, whichever way the added lines were indented."""
    if old not in new:
        return False
    fitted, ways = _fit_exact(src, pos, old, new), [new]
    if not isinstance(fitted, Edit):
        ways.append(fitted)
    elif not _margin_after_blank(new.split("\n")[1:]):
        ways.append(new.replace("\n", "\n" + indent(src.lines[src.line_at(pos)])))
    return any(_stands(src, pos, pos + len(old), s) for s in ways)


def _apply(src, cuts):
    out, pos = [], 0
    for a, b, s in cuts:
        # What both sides share is not written again, so its line ends stay as they were.
        was, eol = src.text[a:b], src.eol_at(a)
        p, top = 0, min(len(was), len(s))
        while p < top and was[p] == s[p]:
            p += 1
        q = 0
        while q < top - p and was[-1 - q] == s[-1 - q]:
            q += 1
        a, b, s = a + p, b - q, s[p:len(s) - q]
        if eol != "\n":
            s = s.replace("\n", eol)
        ra, rb = src.raw_at(a), src.raw_at(b)
        out += [src.raw[pos:ra], s]
        pos = rb
    return "".join(out) + src.raw[pos:]


# ---------------------------------------------------------------- word for word

def _exact(src, old, new, every):
    found, total = positions(src.text, old, len(old) if every else 1)
    if not found:
        return None
    if len(found) == total and all(_done_at(src, p, old, new) for p in found):
        return Edit("nothing", count=total)
    if not every and total > 1:
        return Edit("many", count=total, places=[(p, p + len(old)) for p in found])
    if every:
        other = _other_indent(src, old, found)
        if other is not None:
            return Edit("mixed_indent", line=other + 1)
        if "\n" not in old + new:
            return Edit(text=src.raw.replace(old, new), count=total,
                        cuts=[(p, p + len(old), new) for p in found])
        found = []
        pos = src.text.find(old)
        while pos >= 0:
            found.append(pos)
            pos = src.text.find(old, pos + len(old))
    cuts = []
    for pos in found:
        fitted = _fit_exact(src, pos, old, new)
        if isinstance(fitted, Edit):
            return fitted
        cuts.append((pos, pos + len(old), fitted))
    return Edit(count=len(cuts), cuts=cuts)


def _other_indent(src, old, found):
    """A line where the same passage stands with another indentation (it would be left behind)."""
    body = old[:-1] if old.endswith("\n") else old
    want = [s.strip() for s in body.split("\n")]
    if (len(want) == 1 and not indent(old)) or not any(want):
        return None
    taken = {src.line_at(p) + (src.text[p] == "\n") for p in found}
    for ln in _line_hits(src, body.split("\n"))[0]:
        # Word for word yet not taken: it only overlaps a place that is replaced.
        if ln not in taken and not src.text.startswith(body, src.starts[ln]) and [s.strip() for s in src.lines[ln:ln + len(want)]] == want:
            return ln
    return None


def _drop_last_newline(src, end, old, new):
    """A file without a final newline keeps doing without one."""
    if end == len(src.text) and not src.final_newline and new.endswith("\n") \
            and not old.endswith("\n") and new != old + "\n":
        return new[:-1]
    return new


def _fit_exact(src, pos, old, new):
    new = _drop_last_newline(src, pos + len(old), old, new)
    ln = src.line_at(pos)
    before = src.text[src.starts[ln]:pos]
    olines, nlines = old.split("\n"), new.split("\n")
    if len(nlines) < 2 or not before or before.strip() or not old.strip():
        return new
    o0 = indent(old)
    if any(s.strip() for s in olines[1:]):
        # An added line set like the cut-off first line: nothing tells its real indentation.
        lost = _set_at(nlines[1:], o0) and not _set_at(olines[1:], o0)
        return Edit("from_line_start", line=ln + 1) if lost else new
    rest = _follow(src, ln, before + o0, o0, nlines)
    if rest is None:
        return Edit("from_line_start", line=ln + 1)
    return "\n".join(nlines[:1] + rest)


def _set_at(lines, ind):
    return any(s.strip() and indent(s) == ind for s in lines)


def _margin_after_blank(lines):
    return any(s.strip() and not indent(s) and not above.strip() for above, s in zip(lines, lines[1:]))


def _follow(src, ln, f0, o0, nlines):
    """Lines after the first when the old text was a single line, moved to the file's indentation."""
    rest = nlines[1:]
    if not any(s.strip() for s in rest):
        return rest
    reading = _reading(src, f0, nlines[0], rest) if not o0 else "shift"
    if reading == "keep":
        return rest
    if reading is None or (o0 and indent(nlines[0]) != o0):
        return None
    state = src.canonical()[2][ln]
    for line in nlines:
        if in_string(state) and line.strip():
            return None
        state = spans(line, state, src.lang)[1]
    table = _indent_table({o0: f0}, [indent(s) for s in rest if s.strip()], src.unit())
    if table is None:
        return None
    return [table[indent(s)] + s[len(indent(s)):] if s.strip() else s for s in rest]


def _reading(src, f0, first, rest):
    """Were the added lines written with the file's indentation ("keep") or from the margin ("shift")?"""
    if _margin_after_blank(rest):
        return None     # a new block of its own, or one more line of this block
    seen = [s for s in rest if s.strip()]
    x = indent(seen[0])
    if not x:
        return "shift"
    unit = src.unit()
    size = unit[1] if unit else 0
    head = first.rstrip()
    after = seen[0].strip()
    even = all(head.count(a) == head.count(b) for a, b in ("()", "[]", "{}"))
    if head.endswith((":", "{")):
        opens = "yes"
    elif (even and head.endswith(",")) or re.match(r"\s*<\w.*(</[\w-]+>|/>)$", head):
        opens = "no"        # a finished entry or element: what follows stands beside it
    elif _MAYBE_OPEN.match(head) or after[0] in ".?&|+" \
            or (_WORD_OPEN.match(head) and not src.name.lower().endswith((".py", ".js", ".ts"))
                and not head.endswith((";", ",", "}"))):
        opens = "maybe"
    else:
        opens = "no"

    def fits(step, free):
        if step == 0:
            return opens != "yes" or bool(_CLOSER.match(seen[0]))
        return step > 0 and opens != "no" and (step == size or not size or (free and opens == "maybe"))

    keep = x.startswith(f0) and fits(len(x) - len(f0), True)
    shift = fits(len(x), False)
    if keep and any(not indent(s).startswith(f0) for s in seen):
        return None     # it then steps out of the block: cannot tell a new block from the margin reading
    return None if keep == shift else "keep" if keep else "shift"


# ---------------------------------------------------------------- indentation

def _pure(*texts):
    chars = set("".join(texts))
    return chars.pop() if len(chars) == 1 else "" if not chars else None


def _indent_table(known, wanted, unit):
    """Extend the seen indentation pairs {given: real} to `wanted`; None when not certain."""
    table = dict(known)
    todo = sorted({w for w in wanted if w not in table}, key=len)
    if not todo:
        return table
    if all(o == f for o, f in known.items()):
        return {**table, **{w: w for w in todo}}
    co, cf = _pure(*known, *todo), _pure(*known.values())
    if co is None or cf is None:
        # Mixed tabs and spaces: only a prefix common to every pair is certain.
        gaps = {f[:len(f) - len(o)] if f.endswith(o) else None for o, f in known.items()}
        gap = gaps.pop()
        return None if gaps or gap is None else {**table, **{w: gap + w for w in todo}}
    cf = cf or (unit[0] if unit else co)
    pairs = sorted((len(o), len(f)) for o, f in known.items())
    if len(pairs) > 1:
        (o1, f1), (o2, f2) = pairs[0], pairs[-1]
        up, run = f2 - f1, o2 - o1
        if up <= 0 or any((f - f1) * run != (o - o1) * up for o, f in pairs):
            return None
        sizes = [divmod((len(w) - o1) * up + f1 * run, run) for w in todo]
        if any(rest or size < 0 for size, rest in sizes):
            return None
        return {**table, **{w: cf * size for w, (size, _) in zip(todo, sizes)}}
    o, f = pairs[0]
    for w in todo:
        size = _one_pair(o, f, len(w) - o, co == cf, cf, unit, min(abs(len(t) - o) for t in todo))
        if size is None or size < 0:
            return None
        table[w] = cf * size
    return table


def _one_pair(o, f, d, same_char, cf, unit, smallest):
    """Real width of a line `d` deeper than the only known pair (o given, f real)."""
    step = unit[1] if unit and unit[0] == cf else 0
    if same_char:
        if not step:
            return f + d if not o else None
        moved = f + d if d % step == 0 else None
        scaled = (o + d) * f // o if o and (o + d) * f % o == 0 and (o + d) * f // o % step == 0 else None
        if moved is None or scaled is None or moved == scaled:
            return scaled if moved is None else moved
        near = [s for s in (moved, scaled) if d > 0 and s - f == step]
        return near[0] if len(near) == 1 else None
    if cf == "\t":      # spaces given, tabs in the file
        level = o // f if o and f and o % f == 0 else smallest
        known = level in (2, 3, 4) or (o and f and level == 8)
        return f + d // level if known and d % level == 0 and o % level == 0 else None
    return f + d * step if step else None


# ---------------------------------------------------------------- layout ignored

def _loose(src, old, new, every):
    if not old.strip():
        return Edit("missing")
    readings, blocked = [(old, new, 0, set())], ""
    if DASH in old:
        readings.append((old.replace(DASH, "--"), new.replace(DASH, "--"), 0, {"typography"}))
    plain = _unescape(src, old, new)
    if isinstance(plain, tuple):
        readings.append(plain + (0, {"escapes"}))
    elif plain:
        blocked = "escapes"
    for o, n, _, how in list(readings):
        got = _strip_numbers(src, o, n)
        if isinstance(got, tuple):
            readings.append(got + (how | {"numbers"},))
        elif got:
            blocked = blocked or got
    results = []
    for o, n, first, how in readings:
        if o == n:
            continue
        got = _exact(src, o, n, every) if how and "numbers" not in how else None
        got = got or _try(src, o, n, every, first)
        if got:
            got.how |= how
            results.append(got)
    if len(results) > 1:
        return Edit("unclear")
    if results:
        return results[0]
    if not blocked and _same_in_unicode(src, old):
        blocked = "unicode"
    return Edit(blocked or "missing")


def _strip_numbers(src, old, new):
    """Undo line numbers copied from a read result: (old, new, first number), a reason, or ''."""
    def split(text):
        body = text[:-1] if text.endswith("\n") else text
        rows = [_NUMBERED.match(s) for s in body.split("\n")]
        full = [m for s, m in zip(body.split("\n"), rows) if s.strip()]
        if not any(full):
            return None
        first = next(int(m.group(1)) - i for i, m in enumerate(rows) if m)
        good = all(full) and all(not m or int(m.group(1)) == first + i for i, m in enumerate(rows))
        clean = "\n".join(m.group(2) if m else "" for m in rows) + text[len(body):]
        return clean if good else None, first

    was = split(old)
    if not was:
        return ""
    will = split(new) if new.strip() else None
    if was[0] is None or was[1] < 1 or not was[0].strip() or (will and (will[0] is None or will[1] != was[1])):
        return "numbers"
    return was[0], will[0] if will else new, was[1]


def _unescape(src, old, new):
    """Read \\n, \\t and \\" as real characters: (old, new), True when unclear, False when absent."""
    real = {"n": "\n", "t": "\t", '"': '"', "'": "'"}
    old, new = (_ESCAPED_CR.sub("", s) for s in (old, new))
    kinds = set(_ESCAPE.findall(old))
    if not kinds & set(real):
        return False

    def read(text):
        seen = set(_ESCAPE.findall(text))
        if not seen:
            return text
        if seen - set(real) or ("n" in seen and "\n" in text.rstrip("\n")):
            return None
        bare = _ESCAPE.sub("", text)
        if any(q in seen and q in bare for q in "\"'"):
            return None
        out = _ESCAPE.sub(lambda m: real[m.group(1)], text)
        # A line feed or tab that lands inside a string literal may just as well be meant literally.
        state = ()
        for line in _ESCAPE.sub(lambda m: "\x03" if m.group(1) == "t" else real[m.group(1)], text).split("\n"):
            got, state = spans(line, state, src.lang)
            closed = not got or got[-1][1] < len(line) or line[-1] in "\"'`" and got[-1][1] - got[-1][0] > 1
            if in_string(state) or not closed or any("\x03" in line[a:b] for a, b in got):
                return None
        return out

    pair = read(old), read(new)
    return True if None in pair else pair


def _same_in_unicode(src, old):
    want = unicodedata.normalize("NFC", old.strip())
    return (want != old.strip() or not unicodedata.is_normalized("NFC", src.text)) \
        and want in unicodedata.normalize("NFC", src.text)


def _line_hits(src, lines):
    """(line indexes where the whole lines stand, total), each read in the string state found there."""
    joined, starts, states = src.canonical()
    found, total = set(), 0
    for state in set(states):
        now, want = state, []
        for line in lines:
            text, now = canon(line, now, src.lang)
            want.append(text)
        places, count = positions(joined, "\n" + "\n".join(want) + "\n")
        good = [ln for ln in (bisect_left(starts, p + 1) for p in places) if states[ln] == state]
        # An empty canonical line shares its offset with nothing else, so bisect finds the right one.
        found.update(good)
        total += len(good) if count == len(places) else count
    return sorted(found), total


def _try(src, old, new, every, first):
    """Look for `old` with its layout ignored. `first` is the line number the caller copied, or 0."""
    ends = old.endswith("\n")
    olines = (old[:-1] if ends else old).split("\n")
    size = len(olines)
    hits, total = _line_hits(src, olines)
    parts, spare = ([], 0) if first or ends or size > 1 else _part_hits(src, old, set(hits), every)
    total += spare
    if not hits and not parts:
        return None

    def place(ln):
        end = src.starts[ln + size - 1] + len(src.lines[ln + size - 1])
        return src.starts[ln], end

    if first:
        if every and total > 1:
            return Edit("unclear")
        if first - 1 not in hits:
            return Edit("number_place", places=[place(ln) for ln in hits], count=total)
        hits, total = [first - 1], 1
    def done(ln):
        a, b = place(ln)
        got = _rebuild(src, ln, olines, new, ends, set())
        return not isinstance(got, Edit) and _stands(src, a, b + (ends and b < len(src.text)), got[0])

    if not every and total + len(parts) > 1:
        if old in new and len(hits) == total and not parts and all(map(done, hits)):
            return Edit("nothing", count=total)
        both = [place(ln) for ln in hits] + [p[:2] for p in parts]
        return Edit("many", count=total + len(parts), places=sorted(both))
    if spare:
        return Edit("unclear")      # too many to prove one by one, and replacing only some is not an option
    if every and total > len(hits):
        hits = _all_hits(src, olines)
    cuts, how, shape, free = [], set(), None, 0
    for ln in hits:
        if ln < free:
            continue
        free = ln + size
        got = _rebuild(src, ln, olines, new, ends, how)
        if isinstance(got, Edit):
            return got
        text, pairs = got
        if shape not in (None, pairs) and (size > 1 or indent(old)):
            return Edit("mixed_indent", line=ln + 1)
        shape = pairs
        a, b = place(ln)
        if ends:
            if b < len(src.text):
                b += 1
            else:
                how.add("end")
                text = text[:-1] if text.endswith("\n") else text
                a -= not text and a > 0
        cuts.append((a, b, _drop_last_newline(src, b, old, text)))
    for a, b, whole, was in parts:
        if not whole:
            return Edit("cut", line=src.line_at(a) + 1)
        if "\n" in new:
            return Edit("whole_line", line=src.line_at(a) + 1)
        text = _part_text(src, old, new, was, how)
        if text is None:
            return Edit("quotes")
        cuts.append((a, b, text))
    cuts.sort()
    return Edit(count=len(cuts), cuts=cuts, how=how)


def _all_hits(src, olines):
    joined, starts, states = src.canonical()
    want, now = [], ()
    for line in olines:
        text, now = canon(line, now, src.lang)
        want.append(text)
    want = "\n" + "\n".join(want) + "\n"
    out, pos = [], joined.find(want)
    while pos >= 0:
        ln = bisect_left(starts, pos + 1)
        if not states[ln]:
            out.append(ln)
        pos = joined.find(want, pos + len(want) - 1)
    return out


def _is_word(ch):
    return ch.isalnum() or ch == "_"


def _part_hits(src, old, whole_lines, every):
    """([(start, end, stands on its own, pieces)] where a one-line text is part of a line, unproven rest)."""
    joined, starts, states = src.canonical()
    body = old.strip()
    want, _ = canon(body, (), src.lang)
    mine = [p for p in pieces(body, (), src.lang)]
    out, cache = [], {}
    places, total = positions(joined, want)
    if every and total > len(places):
        return out, total
    for n, p in enumerate(places):
        if len(out) >= PLACES and not every:
            return out, total - n
        ln = bisect_right(starts, p) - 1
        if ln in whole_lines or (_is_word(want[0]) and _is_word(joined[p - 1])) \
                or (_is_word(want[-1]) and _is_word(joined[p + len(want)])):
            continue
        if ln not in cache:
            row, at, rawat, index = pieces(src.lines[ln], states[ln], src.lang), 0, 0, {}
            for i, piece in enumerate(row):
                if piece[0]:
                    index[at] = i, rawat
                at += len(piece[0])
                rawat += len(piece[1])
            cache[ln] = row, index
        row, index = cache[ln]
        col = p - starts[ln] - (joined[starts[ln]] == "\x02")
        if col not in index:
            continue
        i, rawat = index[col]
        theirs = row[i:i + len(mine)]
        if [x[0] for x in theirs] != [x[0] for x in mine] or any(
                x[2] and x[1] != y[1] and (x[3] or y[3]) for x, y in zip(theirs, mine)):
            continue
        a = src.starts[ln] + rawat
        end = a + sum(len(x[1]) for x in theirs)
        left = joined[starts[ln]:p].strip("\x02 ")
        right = joined[p + len(want):joined.find("\n", p)]
        out.append((a, end, src.lang.prose or _stands_alone(left, body, right), theirs))
    return out, 0


def _stands_alone(left, body, right):
    """Is this a whole expression, not one torn off its neighbour?"""
    for a, b in ("()", "[]", "{}"):
        if body.count(a) != body.count(b):
            return False
    if left and not (left[-1] in "([{,;:" or _is_word(left[-1])
                     or (left[-1] == "=" and left[-2:-1] not in ("=", "!", "<", ">"))):
        return False
    after = right.strip()
    return not after or after[0] in ")]},;:#=" or after[:2] == "//" or (right[0] == " " and _is_word(after[0]))


def _part_text(src, old, new, theirs, how):
    lead, tail = old[:len(old) - len(old.lstrip())], old[len(old.rstrip()):]
    body = old.strip()
    if lead and new.startswith(lead):
        new = new[len(lead):]
    if tail and new.endswith(tail):
        new = new[:len(new) - len(tail)]
    mine = pieces(body, (), src.lang)
    return _blend(src, theirs, mine, pieces(new, (), src.lang), new, how)


def _sign_class(piece):
    raw = piece[1]
    if raw == piece[0]:
        return ""
    return "quote" if raw in CURLY else "sign"


def _blend(src, theirs, mine, wanted, new, how):
    """The new text, keeping the file's own writing wherever the caller changed nothing."""
    fix = set()
    for t, m in zip(theirs, mine):
        if t[1] == m[1]:
            continue
        if t[2]:
            how.add("spaces")
        else:
            how.add("typography")
            if _sign_class(m) and not _sign_class(t):
                fix.add(_sign_class(m))
    code_quotes = _code_quotes(new, src.lang) if "quote" in fix else set()
    offsets, at, keys = [], 0, []
    for w in wanted:
        offsets.append(at)
        # A curly quote that is content of a string must not be taken for one that stood for a code quote.
        content = "quote" in fix and code_quotes is not False and _sign_class(w) == "quote" and at not in code_quotes
        keys.append(w[1] + "\0" if content else w[1])
        at += len(w[1])
    aligned = len(theirs) == len(mine) and len(mine) * len(wanted) <= _BLEND_LIMIT
    ops = _align([m[1] for m in mine], keys) if aligned else [("replace", 0, len(mine), 0, len(wanted))]
    out, kept = [], False       # kept: a quote of the file took the place of the caller's own
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                t, w = theirs[i], wanted[j]
                if t[1] != w[1] and t[0] in ("'", '"'):
                    if not _apostrophe(theirs, i):
                        kept = True
                    elif not _apostrophe(wanted, j):
                        t = w       # it stands for a code quote now
                out.append(t[1])
            continue
        for j in range(j1, j2):
            w = wanted[j]
            kind = _sign_class(w) if not w[2] else ""
            if kind == "sign" and "sign" in fix:
                out.append(w[0])
            elif kind == "quote" and "quote" in fix:
                if code_quotes is False:
                    return None
                out.append(w[0] if offsets[j] in code_quotes else w[1])
            elif w[2] and "sign" in fix and not w[3] and "\n" not in w[1] and w[1].strip(" \t") == w[1] and w[1]:
                out.append(" ")     # a typographic space
            else:
                out.append(w[1])
    out = "".join(out)
    if any(t[1] != m[1] and t[0] in ("'", '"') for t, m in zip(theirs, mine)) and _torn(out, src.lang, kept) \
            and (kept or not _torn("".join(t[1] for t in theirs), src.lang, False)):
        return None
    return out


def _align(a, b):
    """Opcodes with both ends matched first, so a closing quote meets the closing one, not one in the middle."""
    p, top = 0, min(len(a), len(b))
    while p < top and a[p] == b[p]:
        p += 1
    q = 0
    while q < top - p and a[-1 - q] == b[-1 - q]:
        q += 1
    mid = SequenceMatcher(None, a[p:len(a) - q], b[p:len(b) - q], False).get_opcodes()
    return [("equal", 0, p, 0, p)] + [(t, i1 + p, i2 + p, j1 + p, j2 + p) for t, i1, i2, j1, j2 in mid] \
        + [("equal", len(a) - q, len(a), len(b) - q, len(b))]


def _apostrophe(row, i):
    return 0 < i < len(row) - 1 and row[i - 1][1][-1:].isalpha() and row[i + 1][1][:1].isalpha()


def _torn(text, lang, strict):
    """Does a string open with one kind of quote and close with another, or never close on its line?

    Unless `strict`, a curly quote inside a complete string is content.
    """
    state = ()
    for line in text.split("\n"):
        got, after = spans(line, state, lang)
        goes_on = in_string(after)      # a string over several lines
        if any(line[b - 1] != line[a] or b - a < 2 for a, b in got
               if line[a] in "\"'" and not in_string(state) and not (goes_on and b == len(line))):
            return True
        flat, _ = spans(line.translate(QUOTES), state, lang)
        if any((line[a] in CURLY) != (line[b - 1] in CURLY) and (strict or not any(x <= a and b <= y for x, y in got))
               for a, b in flat):
            return True
        state = after
    return False


def _code_quotes(new, lang):
    """Offsets of the curly quotes that stand for code quotes; False when that is unclear."""
    if lang.prose:
        return {i for i, c in enumerate(new) if c in CURLY}
    found, state, base = set(), (), 0
    for line in new.split("\n"):
        got, state = spans(line, state, lang)
        opened = None
        for i, c in enumerate(line):
            if c not in CURLY or any(a <= i < b for a, b in got):
                continue
            plain = "'" if c in "\u2018\u2019\u201a\u201b\u2032" else '"'
            if plain == "'" and 0 < i < len(line) - 1 and line[i - 1].isalpha() and line[i + 1].isalpha():
                if opened is None:
                    found.add(base + i)     # an apostrophe
                continue
            if opened is None:
                opened = plain, i
            elif opened[0] != plain or plain in line[opened[1]:i] or (c in "\u2018\u201c" and line[opened[1]] in "\u2018\u201c"):
                return False
            else:
                found |= {base + opened[1], base + i}
                opened = None
        if opened:
            return False
        base += len(line) + 1
    return found


def _rebuild(src, ln, olines, new, ends, how):
    """Text that replaces the lines from `ln` on, or a refusal. Also returns the indentation pairs."""
    states = src.canonical()[2]
    flines = src.lines[ln:ln + len(olines)]
    tail = "\n" if ends and new.endswith("\n") else ""
    nlines = (new[:-1] if tail else new).split("\n")
    pairs = [(indent(o), indent(f)) for o, f, k in zip(olines, flines, range(ln, ln + len(olines)))
             if o.strip() and not in_string(states[k])]
    if any(o != f for o, f in pairs):
        how.add("indent")
    if any(o[len(o.rstrip()):] != f[len(f.rstrip()):] for o, f in zip(olines, flines)):
        how.add("spaces")       # trailing white space
    if not new:
        return "", tuple(pairs)
    nstates, state = [], states[ln]
    for line in nlines:
        nstates.append(state)
        state = spans(line, state, src.lang)[1]
    if len(olines) * len(nlines) <= _BLEND_LIMIT:
        ops = SequenceMatcher(None, olines, nlines, False).get_opcodes()
    else:
        ops = [("replace", 0, len(olines), 0, len(nlines))]
    fresh = [j for tag, _, _, j1, j2 in ops if tag != "equal" for j in range(j1, j2) if nlines[j].strip()]
    inds = _place(src, ln, pairs, nlines, fresh, nstates)
    if inds is None:
        behind = len(pairs) == 1 and not pairs[0][0]
        return Edit("from_line_start" if behind else "indent", line=ln + 1)
    out = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            out += flines[i1:i2]
        elif j2 > j1:
            theirs = _block(flines[i1:i2], states[ln + i1:ln + i2], src.lang)
            mine = _block(olines[i1:i2], states[ln + i1:ln + i2], src.lang)
            text = "\n".join(_body(s, st) for s, st in zip(nlines[j1:j2], nstates[j1:j2]))
            got = _blend(src, theirs, mine, _block(nlines[j1:j2], nstates[j1:j2], src.lang), text, how)
            if got is None:
                return Edit("quotes")
            for j, body in zip(range(j1, j2), got.split("\n")):
                out.append(inds.get(j, "") + body if body.strip() or in_string(nstates[j]) else body)
    for (tag, i1, i2, _, _) in ops:
        if tag == "equal":
            _note(how, olines[i1:i2], flines[i1:i2])
    return "\n".join(out) + tail, tuple(pairs)


def _note(how, olines, flines):
    for o, f in zip(olines, flines):
        if o.strip() != f.strip():
            same = [c for c in o if not c.isspace()] == [c for c in f if not c.isspace()]
            how.add("spaces" if same else "typography")


def _body(line, state):
    return line if in_string(state) else line.lstrip(" \t") if line.strip() else ""


def _block(lines, states, lang):
    out = []
    for k, (line, state) in enumerate(zip(lines, states)):
        if k:
            out.append(("\n", "\n", True, False))
        out += [p for p in pieces(_body(line, state), state, lang) if p[0] or p[1].strip() or in_string(state)]
    return out


def _place(src, ln, pairs, nlines, fresh, nstates):
    """{index of a changed line: its indentation in the file}, or None when that is not certain."""
    fresh = [j for j in fresh if not in_string(nstates[j])] if all(o == f for o, f in pairs) else fresh
    if any(in_string(nstates[j]) for j in fresh):
        return None
    given = {j: indent(nlines[j]) for j in fresh}
    if not pairs or not fresh or all(o == f for o, f in pairs):
        return given
    (o0, f0), rest = pairs[0], pairs[1:]
    if o0 != f0 and not o0 and all(o == f for o, f in rest):
        # Only the first line was copied without its indentation; the others tell their own.
        if given.get(0) or (rest and any(j and not ind for j, ind in given.items()) and all(o for o, _ in rest)):
            return None
        if not rest:
            moved = _follow(src, ln, f0, o0, nlines)
            if moved is None:
                return None
            given = {j: indent(moved[j - 1]) if j else f0 for j in fresh}
        elif 0 in given:
            given[0] = f0
        return given
    known = {}
    for o, f in pairs:
        if known.setdefault(o, f) != f:
            return None
    table = _indent_table(known, list(given.values()), src.unit())
    return table and {j: table[ind] for j, ind in given.items()}
