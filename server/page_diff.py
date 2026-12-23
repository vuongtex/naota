"""Compare two visits of a page without any AI: what is new, renumbered, or gone."""
import re
import unicodedata
from collections import Counter, defaultdict, deque

from ago_text import without_time
from page_text import LINE_CHARS, PAGE_LINES

EDGE = 20             # a difference this close to the cut is probably only the cut moving

_AMOUNT = re.compile(r"(?:us)?\$?\s?[0-9]+(?:[.,:/][0-9]+)*"
                     r"(?:\s?(?:đồng|vnđ|vnd|đ|₫|usd|\$|triệu|nghìn|ngàn|tr(?:[0-9]+)?|k)(?![^\W\d_]))*")
_WON_GAP = re.compile(r"(?<=[0-9]) (?=(?:đ|₫|đồng|vnđ|vnd)(?!\w))")
_WORD = re.compile(r"\b[a-z]{3,}\b", re.A)
_FORMS = {"people": "person", "children": "child", "are": "is", "were": "was", "have": "has"}
# Words that say "this is a price" but not of what.
_LABEL = re.compile(r"\b(?:giá|bán|sale|gốc|cũ|mới|niêm yết|khuyến mãi|km|chỉ|từ|còn|price|now|from|only|was|vnđ|vnd|đồng"
                    r"|usd)\b")


def _stem(m):
    word = _FORMS.get(m.group(), m.group())
    word = re.sub(r"(?<![sui])s$", "", word)
    return re.sub(r"y$", "i", re.sub(r"e$", "", word))


def is_nameless(line):
    """True for a line of numbers, signs or labels, with no name of its own."""
    rest = _LABEL.sub("", _AMOUNT.sub("", line.casefold()))
    return not any(ch.isalpha() for ch in rest)


def is_bare(line):
    """True for a nameless line with a number, such as a price standing alone."""
    return any(ch.isdigit() for ch in line) and is_nameless(line)


class _Side:
    """One visit, with everything the comparison asks about a line."""

    def __init__(self, lines):
        self.lines = lines
        self.cut = [len(line) >= LINE_CHARS for line in lines]
        plain = [" ".join(unicodedata.normalize("NFC", line).casefold().split()) if not cut
                 else unicodedata.normalize("NFC", line).casefold() for line, cut in zip(lines, self.cut)]
        keys, self.timed = without_time(plain, self.cut.__getitem__)
        self.keys = [_WON_GAP.sub("", " ".join(k.split())) for k in keys]
        self.full = len(lines) >= PAGE_LINES
        # A line that was nothing but time never counts, coming or going.
        self.left = {i for i, k in enumerate(self.keys)
                     if not (i in self.timed and not any(c.isalnum() for c in k))}
        self.bare = {i for i in self.left if self.keys[i] and is_bare(self.keys[i])}
        self.shapes = {}

    def shape(self, i):
        if i not in self.shapes:
            key = self.keys[i]
            text = _AMOUNT.sub("#", key)
            self.shapes[i] = (_WORD.sub(_stem, text) if text != key else None, _AMOUNT.findall(key))
        return self.shapes[i]


def _chain(pairs, weight):
    """Heaviest run of pairs that rise on both sides: the lines that did not move."""
    if not pairs:
        return []
    tree, size = {}, max(j for _, j in pairs) + 2
    best = []
    for at, (i, j) in enumerate(pairs):
        top, k = (0, -1), j
        while k > 0:
            top = max(top, tree.get(k, (0, -1)))
            k -= k & -k
        mine = (top[0] + weight(i), at)
        best.append(top[1])
        k = j + 1
        while k <= size:
            tree[k] = max(tree.get(k, (0, -1)), mine)
            k += k & -k
    at, kept = max(tree.values())[1], []
    while at >= 0:
        kept.append(pairs[at])
        at = best[at]
    return kept[::-1]


def _same(old, new, i, j):
    old.left.discard(i)
    new.left.discard(j)


def _match_equal(old, new, rows_old, rows_new):
    """Pair equal keys one to one. Position does not matter, the count does."""
    where, pairs = defaultdict(deque), []
    for i in rows_old:
        where[old.keys[i]].append(i)
    for j in rows_new:
        if where.get(new.keys[j]):
            pairs.append((where[new.keys[j]].popleft(), j))
    for i, j in pairs:
        _same(old, new, i, j)
    return pairs


def _by_beginning(old, new, text_old, text_new):
    """Pairs where one text begins the other and the shorter one was cut when stored."""
    items = sorted([(t, 0, i) for i, t in text_old.items()] + [(t, 1, j) for j, t in text_new.items()])
    pairs, used, stack = [], set(), []
    for text, side, at in items:
        while stack and not text.startswith(stack[-1][0]):
            stack.pop()
        for n in range(len(stack) - 1, -1, -1):
            _, other, there = stack[n]
            if other != side and (other, there) not in used:
                used.update(((other, there), (side, at)))
                pairs.append((there, at) if side else (at, there))
                del stack[n]
                break
        else:
            if (new if side else old).cut[at]:
                stack.append((text, side, at))
    return pairs


def _items(side):
    """[(names above, bare lines)]: a run of named lines and the prices standing under it."""
    items = [([], [])]
    for at in range(len(side.lines)):
        if at in side.bare:
            items[-1][1].append(at)
        elif at in side.named and not is_nameless(side.keys[at]):
            if items[-1][1]:
                items.append(([], []))
            items[-1][0].append(at)
    return items


def _pair_items(old, new, matched):
    """Which item of one visit is which of the other, judged by the lines they share.

    The nearest line above is the best witness, unless something else stands right above it
    now: then it is a label ("Còn hàng") that stayed while the product changed."""
    items_old, items_new = _items(old), _items(new)
    seat = {i: (n, len(names) - k, k > 0 and names[k - 1] not in matched)
            for n, (names, _) in enumerate(items_old) for k, i in enumerate(names)}
    there = {j: i for i, j in matched.items()}
    scores = []
    for n, (names, _) in enumerate(items_new):
        for k, j in enumerate(names):
            if there.get(j) in seat:
                m, far, odd_old = seat[there[j]]
                odd_new = k > 0 and names[k - 1] not in there
                if not (odd_old and odd_new):
                    scores.append((-(0.5 if odd_old or odd_new else 1) / (far + len(names) - k), n, m))
    if not items_old[0][0] and not items_new[0][0]:
        scores.append((-1, 0, 0))     # numbers above the first name
    done_old, done_new = set(), set()
    for _, n, m in sorted(scores):
        if n not in done_new and m not in done_old:
            done_new.add(n)
            done_old.add(m)
            yield items_old[m][1], items_new[n][1]


def _pair_bare(old, new, matched):
    """Prices standing alone follow the item above them, not their own old value."""
    if Counter(old.keys[i] for i in old.bare) == Counter(new.keys[j] for j in new.bare):
        old.left -= old.bare          # the same values in another order
        new.left -= new.bare
        return []
    changed = []
    for rows_old, rows_new in _pair_items(old, new, matched):
        _match_equal(old, new, rows_old, rows_new)
        waiting = defaultdict(deque)
        for i in rows_old:
            if i in old.left:
                waiting[old.shape(i)[0]].append(i)
        for j in rows_new:
            if j in new.left and waiting[new.shape(j)[0]]:
                changed.append((waiting[new.shape(j)[0]].popleft(), j))
    # Pairs that only pass existing values around in a ring are a reordering.
    links = defaultdict(set)
    for i, j in changed:
        links[old.keys[i]].add(new.keys[j])
        links[new.keys[j]].add(old.keys[i])
    values_old, values_new = Counter(old.keys), Counter(new.keys)
    todo = [k for k in links if values_old[k] != values_new[k]]
    alive = set(todo)
    while todo:
        fresh = links[todo.pop()] - alive
        alive |= fresh
        todo.extend(fresh)
    for i, j in changed:
        _same(old, new, i, j)
    rest_old, rest_new = sorted(old.left & old.bare), sorted(new.left & new.bare)
    _match_equal(old, new, rest_old, rest_new)
    if max(values_old.values(), default=1) == 1 == max(values_new.values(), default=1):
        # Storing drops repeats, so a value seen anywhere on the other page may be this one.
        old.left -= {i for i in rest_old if values_new[old.keys[i]]}
        new.left -= {j for j in rest_new if values_old[new.keys[j]]}
    return [(i, j) for i, j in changed if old.keys[i] in alive]


def _drop_off_page(old, new, last):
    """Forget lines that only slid over the bottom of a page stored in part."""
    i0, j0 = last
    if new.full:
        old.left -= {i for i in old.left if i > i0 and j0 + i - i0 >= PAGE_LINES}
    if old.full:
        new.left -= {j for j in new.left if j > j0 and i0 + j - j0 >= PAGE_LINES}


def _near_cut(old, new, i, j):
    """True when both lines agree up to the last few characters before the cut."""
    a, b = old.keys[i], new.keys[j]
    if not (old.cut[i] or new.cut[j]):
        return False
    reach = min(len(a), len(b)) - EDGE
    return reach > 0 and a[:reach] == b[:reach]


def _pair_numbers(old, new):
    """Lines whose words stayed and whose numbers did not."""
    rows_old = [i for i in sorted(old.left) if old.shape(i)[0]]
    rows_new = [j for j in sorted(new.left) if new.shape(j)[0]]
    where, pairs = defaultdict(deque), []
    for i in rows_old:
        where[old.shape(i)[0]].append(i)
    for j in rows_new:
        if where.get(new.shape(j)[0]):
            pairs.append((where[new.shape(j)[0]].popleft(), j))
    taken_old, taken_new = {i for i, _ in pairs}, {j for _, j in pairs}
    pairs += _by_beginning(old, new, {i: old.shape(i)[0] for i in rows_old if i not in taken_old},
                           {j: new.shape(j)[0] for j in rows_new if j not in taken_new})
    changed = []
    for i, j in pairs:
        if any(a.strip() != b.strip() for a, b in zip(old.shape(i)[1], new.shape(j)[1])):
            _same(old, new, i, j)
            changed.append((i, j))
        elif old.keys[i].replace(" ", "") == new.keys[j].replace(" ", ""):
            _same(old, new, i, j)     # "5 đ" became "5đ"
    return changed


def compare(old_lines, new_lines):
    """What really changed between two visits, as indexes into the two lists.

    {"changed": [(old, new)], "new": [new], "gone": [old], "edge": {...}}, each list in page
    order. "edge" holds the entries ("new", j), ("gone", i) that differ only beside the cut."""
    old_lines, new_lines = list(old_lines or []), list(new_lines or [])
    if Counter(old_lines) == Counter(new_lines):
        return {"changed": [], "new": [], "gone": [], "edge": set()}
    old, new = _Side(old_lines), _Side(new_lines)
    old.named, new.named = old.left - old.bare, new.left - new.bare
    pairs = _match_equal(old, new, sorted(old.named), sorted(new.named))
    cut_pairs = _by_beginning(old, new, {i: old.keys[i] for i in old.left - old.bare},
                              {j: new.keys[j] for j in new.left - new.bare})
    for i, j in cut_pairs:
        _same(old, new, i, j)
    known_old, known_new = {k: i for i, k in enumerate(old.keys)}, {k: j for j, k in enumerate(new.keys)}
    timed = {old.keys[i] for i in old.timed} | {new.keys[j] for j in new.timed}
    old.left -= {i for i in old.left if old.keys[i] in timed and old.keys[i] in known_new}
    new.left -= {j for j in new.left if new.keys[j] in timed and new.keys[j] in known_old}

    steady = _chain(sorted(pairs + cut_pairs), lambda i: len(old.keys[i]))
    _drop_off_page(old, new, steady[-1] if steady else (-1, -1))
    bare = (old.left & old.bare, new.left & new.bare)
    old.left -= bare[0]
    new.left -= bare[1]
    changed = _pair_numbers(old, new)
    old.left |= bare[0]
    new.left |= bare[1]
    matched = dict(pairs + cut_pairs + changed)
    changed += _pair_bare(old, new, matched)

    result = {"changed": sorted(changed, key=lambda p: p[1]),
              "new": sorted(new.left), "gone": sorted(old.left)}
    result["edge"] = _edges(old, new, result)
    return result


def _edges(old, new, result):
    """Entries that are probably noise of the cut; the report puts them last."""
    edge = {("changed", j) for i, j in result["changed"] if _near_cut(old, new, i, j)}
    heads = defaultdict(list)
    for i in result["gone"]:
        heads[old.keys[i][:LINE_CHARS // 2]].append(i)
    for j in result["new"]:
        for i in heads.get(new.keys[j][:LINE_CHARS // 2], ())[:EDGE]:
            if _near_cut(old, new, i, j):
                edge.update((("new", j), ("gone", i)))
    return edge


def number_changes(old_line, new_line):
    """[(old number, start, end)]: where the numbers that changed stand in new_line."""
    was, now = _Side([old_line]).shape(0)[1], _Side([new_line]).shape(0)[1]
    found, at = [], 0
    # The line still has its times, which the compared numbers leave out: walk both in step.
    for m in _AMOUNT.finditer(new_line.casefold()):
        text = _WON_GAP.sub("", m.group()).strip()
        if at < len(now) and text == now[at].strip():
            if at < len(was) and was[at].strip() != text:
                found.append((was[at].strip(), m.start() + len(m.group()) - len(m.group().lstrip()), m.end()))
            at += 1
    return found
