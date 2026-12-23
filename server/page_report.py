"""Describe a page change in a few phone-sized lines."""
from ago_text import without_time
from fill_text import fill
from money_text import prices_in
from page_diff import is_bare, is_nameless, number_changes

REPORT_CHARS = 850    # imposed: the inbox keeps 1,000 with the first line of the message
WIDTHS = (300, 187, 117, 73)
MISSES = 5            # lines in a row that do not fit before giving up on finding a shorter one
PARTNERS = 40         # lines of the other visit looked at to find what a long line was before
GAP = " … "


def clip(text, width):
    """Text cut at a word where possible, never longer than width."""
    if len(text) <= width:
        return text
    kept = text[:max(1, width - 1)]
    word = kept.rfind(" ")
    return (kept[:word] if word > width * 2 // 3 else kept).rstrip() + "…"


def excerpt(line, width, spots=()):
    """The start of a long line plus the places that matter, most important spot first."""
    if len(line) <= width:
        return line
    head = clip(line, width * 2 // 5)[:-1].rstrip()
    inside = width - len(GAP)
    spots = [(s, e) for s, e in spots if e > len(head)]
    if not spots or max(e for _, e in spots) + 10 <= inside:
        return clip(line, width)
    room = width - len(head)
    count = max(1, min(len(spots), 3, room // 22))
    size = room // count - len(GAP) - 1
    out, last = head, len(head)
    for s, e in sorted(spots[:count]):
        if e <= last:
            continue
        start = max(last, s - max(0, min(size // 3, size - (e - s))))
        if last < start < s:          # begin at a word, unless that would hide the spot
            word = line.find(" ", start, s)
            start = word + 1 if word >= 0 else start
        stop = min(len(line), start + size)
        out += (GAP if start > last + 1 else "") + line[start:stop]
        last = stop
    return out[:width - 1].rstrip() + ("…" if last < len(line) or len(out) >= width else "")


def item_names(lines, skip=()):
    """For every line the nearest one above with a name of its own: the item a standalone price belongs to."""
    def only_time(row, rest, timed):
        return row in timed and not any(ch.isalpha() for ch in rest[row])

    low, names, name = [line.casefold() for line in lines], [], ""
    page = without_time(low, lambda _: False)
    for k, line in enumerate(lines):
        names.append(name)
        if k in skip or is_nameless(line) or only_time(k, *page):
            continue
        # Storing keeps a repeated number once, so "phút trước" may have lost the one above it.
        if not only_time(0, *without_time(["1 " + low[k]], lambda _: False)):
            name = line
    return names


def _named(price, name, width, tail=""):
    price = clip(price, max(20, width // 2 - len(tail))) + tail
    return f"{clip(name.rstrip(), width - len(price) - 2)}: {price}" if name else price


def _shared(a, b):
    """Lengths of the common beginning and the common end of two lines."""
    short, head, tail = min(len(a), len(b)), 0, 0
    while head < short and a[head] == b[head]:
        head += 1
    while tail < short - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    return head, tail


def _edited_spot(line, at, others, other_rows):
    """Where a long line differs from the version of it on the other visit, if there is one."""
    best, spot = len(line) // 2, None
    for k in sorted(other_rows, key=lambda k: abs(k - at))[:PARTNERS]:
        head, tail = _shared(line, others[k])
        if head + tail > best:
            best, spot = head + tail, (head, max(head + 1, len(line) - tail))
    if spot is None:
        return []
    start = line.rfind(" ", 0, spot[0]) + 1 if spot[0] - line.rfind(" ", 0, spot[0]) < 20 else spot[0]
    # Only the beginning of a long edit must be seen: that is where the versions part.
    return [(start, min(spot[1], spot[0] + 12))]


def _line_view(lines, at, others, other_rows, names):
    line = lines[at]

    def view(width):
        if is_bare(line):
            return _named(line, names[at], width)
        if len(line) <= width:
            return line
        prices = [(s, e) for _, _, s, e in prices_in(line)]
        return excerpt(line, width, _edited_spot(line, at, others, other_rows) + prices)
    return view


def _changed_view(old, new, i, j, names, was):
    def view(width):
        moves = number_changes(old[i], new[j])
        tail = f" ({was} {', '.join(clip(m[0], 24) for m in moves[:2])})" if moves else ""
        if is_bare(new[j]):
            return _named(new[j], names[j], width, tail)
        return excerpt(new[j], width - len(tail), [m[1:] for m in moves]) + tail
    return view


def _layout(groups, chosen, width, more):
    """The text showing the chosen entries, with the count of those left out."""
    parts = []
    for n, (title, entries) in enumerate(groups):
        if not entries:
            continue
        shown = [k for k in range(len(entries)) if (n, k) in chosen]
        parts.append(f"{title}:")
        parts += [f"- {entries[k][1](width)}" for k in shown]
        left = len(entries) - len(shown)
        if left:
            parts.append(fill(more, n=left))
    return "\n".join(parts)


def describe(diff, old_lines, new_lines, pick, words):
    """A page change for the owner, or "" when nothing changed. Never over REPORT_CHARS.

    words(key) gives a sentence of the word files."""
    old, new, edge = list(old_lines or []), list(new_lines or []), diff["edge"]
    names_old = item_names(old, {i for i, _ in diff["changed"]})
    names_new = item_names(new, {j for _, j in diff["changed"]})
    was, more = pick("trước", "was"), words("ww.m.more")
    groups = [
        (pick("Cập nhật", "Updated"), [(("changed", j) in edge, _changed_view(old, new, i, j, names_new, was))
                                       for i, j in diff["changed"]]),
        (pick("Mới", "New"), [(("new", j) in edge, _line_view(new, j, old, diff["gone"], names_new))
                              for j in diff["new"]]),
        (pick("Đã xoá", "Removed"), [(("gone", i) in edge, _line_view(old, i, new, diff["new"], names_old))
                                     for i in diff["gone"]]),
    ]
    order = sorted((is_edge, k, n) for n, (_, entries) in enumerate(groups)
                   for k, (is_edge, _) in enumerate(entries))
    everything = {(n, k) for _, k, n in order}
    if len(order) <= REPORT_CHARS // 4:       # "- x" and a line break: more can never fit
        for width in WIDTHS:
            text = _layout(groups, everything, width, more)
            if len(text) <= REPORT_CHARS:
                return text
    # Too much to tell: real changes first, one of each kind in turn, then those beside the cut.
    chosen, misses = set(), 0
    text = _layout(groups, chosen, WIDTHS[-1], more)
    first = [next((e for e in order if e[2] == n and not e[0]), None) for n in range(3)]
    for is_edge, k, n in [e for e in first if e] + [e for e in order if e not in first]:
        trial = _layout(groups, chosen | {(n, k)}, WIDTHS[-1], more)
        if len(trial) <= REPORT_CHARS:
            chosen.add((n, k))
            text, misses = trial, 0
        else:
            misses += 1
            if misses == MISSES or is_edge:
                break
    return text


def price_context(lines, price):
    """The line a found price stands on, with its item, for the message of a price watch."""
    for at, line in enumerate(lines):
        for amount, currency, start, end in prices_in(line):
            if (amount, currency) == price:
                if is_bare(line):
                    return _named(line, item_names(lines)[at], WIDTHS[1])
                return excerpt(line, WIDTHS[1], [(start, end)])
    return ""
