"""A short, readable difference between two lists of lines, with real line numbers."""
from difflib import SequenceMatcher

AROUND = 1          # unchanged lines shown on each side of a change
CONTEXT = 3         # imposed: the same in a unified difference
LINE_CAP = 250      # characters of one shown line
WORD = 30           # characters that hold any one word


def _clip(line, other, cap=LINE_CAP):
    line = line.rstrip("\r")
    if len(line) <= cap:
        return line
    # On a very long line show the part that differs.
    p = 0
    if other is not None:
        top = min(len(line), len(other))
        while p < top and line[p] == other[p]:
            p += 1
    a = max(0, p - WORD)       # the word before stays in sight
    return ("..." if a else "") + line[a:a + cap] + ("..." if a + cap < len(line) else "")


def opcodes(old, new):
    """Changed ranges [(i1, i2, j1, j2)]. Equal ends are cut off first, so a large file stays cheap."""
    p, top = 0, min(len(old), len(new))
    while p < top and old[p] == new[p]:
        p += 1
    q = 0
    while q < top - p and old[-1 - q] == new[-1 - q]:
        q += 1
    a, b = old[p:len(old) - q], new[p:len(new) - q]
    return [(i1 + p, i2 + p, j1 + p, j2 + p)
            for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b).get_opcodes() if tag != "equal"]


def render(old, new, cap, cut_note, changes):
    """Lines as `-12|text`, `+12|text`, ` 12|text`; stops at `cap` characters and says so."""
    out, size, shown = [], 0, 0

    def add(mark, number, line, other=None):
        nonlocal size
        text = "%s%d|%s" % (mark, number, _clip(line, other))
        size += len(text) + 1
        out.append(text)
        return size <= cap

    for k, (i1, i2, j1, j2) in enumerate(changes):
        start = max(shown, j1 - AROUND)
        if out and start > shown:
            out.append("...")
            size += 4
        stop = min(changes[k + 1][2] if k + 1 < len(changes) else len(new), j2 + AROUND)
        fine = all(add(" ", j + 1, new[j]) for j in range(start, j1)) \
            and all(add("-", i + 1, old[i], new[j1 + i - i1] if i - i1 < j2 - j1 else None) for i in range(i1, i2)) \
            and all(add("+", j + 1, new[j], old[i1 + j - j1] if j - j1 < i2 - i1 else None) for j in range(j1, j2)) \
            and all(add(" ", j + 1, new[j]) for j in range(j2, stop))
        if not fine:
            out.pop()
            return "\n".join(out + [cut_note])
        shown = stop
    return "\n".join(out)


def unified(old, new, old_name, new_name):
    """The standard unified difference, '' when no line differs. Not difflib's own: that one compares whole files."""
    out, group = [], []

    def flush():
        i, j = max(0, group[0][0] - CONTEXT), max(0, group[0][2] - CONTEXT)
        end = min(len(old), group[-1][1] + CONTEXT)
        rows, at = [], i
        for i1, i2, j1, j2 in group:
            rows += [" " + s for s in old[at:i1]] + ["-" + s for s in old[i1:i2]] + ["+" + s for s in new[j1:j2]]
            at = i2
        rows += [" " + s for s in old[at:end]]
        sizes = (i, end - i), (j, end - group[-1][1] + group[-1][3] - j)
        out.append("@@ -%s +%s @@" % tuple(str(a + 1) if n == 1 else "%d,%d" % (a + (n > 0), n) for a, n in sizes))
        out.extend(rows)

    for change in opcodes(old, new):
        if group and change[0] - group[-1][1] > 2 * CONTEXT:
            flush()
            group = []
        group.append(change)
    if group:
        flush()
    return "\n".join(["--- " + old_name, "+++ " + new_name] + out) if out else ""
