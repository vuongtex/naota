"""Reading a tool result: pure functions shared by shaping and by naota_query.

Nothing here touches the disk. Everything may be slow on many megabytes, so
callers run it away from the event loop.
"""
import json
import re
from collections import deque, namedtuple

LEAD_MAX = 240          # imposed: words a server may put before its JSON
DOCS_MAX = 5000         # imposed: JSON values printed one after another
READ_MAX = 30_000_000   # imposed: longest text read as JSON
LIST_DEPTH = 5          # path length: a list inside four nested envelope objects
PIECE_MAX = 480         # see quyet-dinh.md: head + tail + notes fit 1,500 characters
SHORT_FIELD = 140       # a title or a link up to this length is never shortened
SIDE = 4                # field names, envelope, error words: each at most this fraction of an answer
FIRST_ITEMS = 20        # of a list inside an outline, see quyet-dinh.md

Parsed = namedtuple("Parsed", "lead value many start")
MISSING = object()

_SPACE = re.compile(r"[ \t\r\n]*")
_TOKENS = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|[^\s"]+', re.S)
_SURROGATE = re.compile("[\ud800-\udfff]")
_JSON_HEAD = re.compile(r'\{\s*["}]|\[\s*[\[{"\]]')


def _float(text):
    number = float(text)
    return number if number - number == 0 else text  # 1e999 stays readable JSON


_DECODER = json.JSONDecoder(parse_float=_float, parse_constant=str)


def dump(value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if _SURROGATE.search(text):  # half an emoji cannot be sent on as UTF-8
        text = json.dumps(value, separators=(",", ":"))
    return text


def read(text):
    """K-1. Parsed, or None when the result is plain text."""
    if not isinstance(text, str) or len(text) > READ_MAX or not text.rstrip().endswith(("}", "]")):
        return None
    first = len(text) - len(text.lstrip())
    spot = first
    while True:
        found = [at for at in (text.find("{", spot), text.find("[", spot)) if at >= 0]
        if not found or len(text[first:min(found)].rstrip()) > LEAD_MAX:
            return None
        start = min(found)
        docs = _documents(text, start)
        if docs:
            many = len(docs) > 1
            return Parsed(text[first:start].strip(), docs if many else docs[0], many, start)
        if _JSON_HEAD.match(text, start):
            return None  # broken JSON: an inner part must not pass for the whole
        spot = start + 1


def _documents(text, at):
    docs = []
    while at < len(text):
        if text[at] not in "{[" or len(docs) == DOCS_MAX:
            return None
        try:
            value, at = _DECODER.raw_decode(text, at)
        except (ValueError, RecursionError):
            return None
        docs.append(value)
        at = _SPACE.match(text, at).end()
    return docs


def minify(text, start=0):
    """Drop the whitespace between JSON tokens from `start`; every token stays as written."""
    return text[:start] + "".join(_TOKENS.findall(text, start))


def find_records(value):
    """K-2. (JSON pointer, list) of the largest list of records, or None."""
    found = list(_record_lists(value, "", 0))
    if len(found) < 2:
        return found[0] if found else None
    return max(found, key=lambda item: len(json.dumps(item[1], ensure_ascii=False)))  # ties: first


def _record_lists(node, path, depth):
    if isinstance(node, list):
        if any(isinstance(item, (dict, list)) for item in node):
            yield path, node
    elif isinstance(node, dict) and depth < LIST_DEPTH:
        for key, child in node.items():
            if isinstance(child, (dict, list)):
                yield from _record_lists(child, path + "/" + escape(key), depth + 1)


def escape(key):
    return key.replace("~", "~0").replace("/", "~1")


def follow(value, path):
    """K-3. The value at a JSON pointer, or MISSING."""
    if not path:
        return value
    if not path.startswith("/"):
        return MISSING
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif (isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", part)
              and len(part) <= len(str(len(value))) and int(part) < len(value)):
            value = value[int(part)]
        else:
            return MISSING
    return value


def cut(text, limit):
    """The text, or its beginning and its real length in at most `limit` characters."""
    if len(text) <= limit:
        return text
    mark = "... [text, %d chars]" % len(text)
    return text[:max(0, limit - len(mark))] + mark


def most(render, limit, low, high):
    """(n, text): the largest n from low to high whose render(n) fits in `limit`; (0, "") when none does.
    Doubling first, so the price follows the limit and not `high`."""
    best, over, n = (0, ""), None, low
    while True:
        text = render(n)
        if len(text) <= limit:
            best = n, text
        else:
            over = n
        if over == low or best[0] == high:
            return best
        if over is None:
            n = min(high, n * 2)
        elif over - best[0] > 1:
            n = (over + best[0]) // 2
        else:
            return best


def names_within(names, room):
    """The first names that fit, then how many are missing."""
    def some(count):
        return names[:count] + (["[%d more]" % (len(names) - count)] if count < len(names) else [])
    return some(most(lambda count: dump(some(count)), room, 1, len(names))[0]) if names else []


def _gist(value):
    if isinstance(value, dict) and value:
        return "[object, %d fields]" % len(value)
    if isinstance(value, list) and value:
        return "[list, %d items]" % len(value)
    return cut(value, SHORT_FIELD) if isinstance(value, str) else value


def outline(value, max_chars):
    """K-4. Widen level by level while there is room, so outer names always win."""
    top = _gist(value)
    if len(dump(top)) > max_chars:
        text = str(top)
        while text and len(dump(text)) > max_chars:
            text = text[:len(text) // 2]
        return text
    room = max_chars - len(dump(top))
    holder = [top]
    queue = deque([(holder, 0, value)])
    while queue:
        parent, slot, node = queue.popleft()
        if not isinstance(node, (dict, list)) or not node:
            continue
        is_map = isinstance(node, dict)
        more = "[%d more %s]" % (len(node), "fields" if is_map else "items")
        budget = room + len(dump(parent[slot])) - len(dump({more: True} if is_map else [more]))
        shown, used = [], 0
        for key, child in (node.items() if is_map else enumerate(node[:FIRST_ITEMS])):
            cost = len(dump(_gist(child))) + 1 + (len(dump(key)) + 1 if is_map else 0)
            if used + cost > budget:
                break
            used += cost
            shown.append((key, child))
        if not shown:
            continue
        left = len(node) - len(shown)
        if is_map:
            new = {key: _gist(child) for key, child in shown}
            if left:
                new["[%d more fields]" % left] = True
        else:
            new = [_gist(child) for _, child in shown] + (["[%d more items]" % left] if left else [])
        room += len(dump(parent[slot])) - len(dump(new))
        parent[slot] = new
        queue.extend((new, key, child) for key, child in shown)
    return holder[0]


def is_blank(value):
    return value is None or (isinstance(value, (str, list, dict)) and not value)


def has_value(value):
    """Would drop_empty leave anything of this field?"""
    return any(map(has_value, value.values())) if isinstance(value, dict) else not is_blank(value)


def drop_empty(value, in_list=False):
    """K-5. Blank fields go away inside records; the envelope and list items stay."""
    if isinstance(value, list):
        return [drop_empty(item, True) for item in value]
    if not isinstance(value, dict):
        return value
    out = {}
    for key, child in value.items():
        child = drop_empty(child, in_list) if isinstance(child, (dict, list)) else child
        if not (in_list and is_blank(child)):
            out[key] = child
    return out


def field_names(records, limit=None):
    """K-6. (names in order of appearance, how many more there are). No limit: all of them."""
    names = {}
    for record in records:
        if isinstance(record, dict):
            names.update(dict.fromkeys(record))
    names = list(names)
    return names[:limit], len(names) - len(names[:limit])


def split_lines(text, keepends=False):
    """K-7. Lines, long ones in pieces. With keepends the pieces join back to the exact text."""
    out = []
    for line in _newlines(text):
        at = 0
        while len(line) - at > PIECE_MAX:
            cut = line.rfind(" ", at, at + PIECE_MAX) + 1 or at + PIECE_MAX
            out.append(line[at:cut])
            at = cut
        out.append(line[at:])
    return out if keepends else [line[:-1] if line.endswith("\n") else line for line in out]


def _newlines(text):
    # Only "\n" ends a line: splitlines() would also break at characters inside a line.
    parts = text.split("\n")
    last = parts.pop()
    return [part + "\n" for part in parts] + ([last] if last else [])


_FAILED = {"error", "failed", "failure"}


def envelope_objects(value):
    """Every object reachable without passing through a list, outermost first."""
    queue = deque([value])
    while queue:
        node = queue.popleft()
        if isinstance(node, dict):
            yield node
            queue.extend(node.values())


def value_is_error(value):
    for node in envelope_objects(value):
        code, status = node.get("status_code"), node.get("status")
        if (node.get("isError") is True or node.get("success") is False or node.get("successful") is False
                or node.get("error") or node.get("errors")
                or (isinstance(status, str) and status.strip().lower() in _FAILED)
                or (isinstance(code, (int, float)) and not isinstance(code, bool) and code >= 400)):
            return True
    return False


def says_error(text):
    return isinstance(text, str) and re.match(r"\s*ERROR:", text) is not None


def is_error(text):
    """K-8. A record that failed is data; an envelope that failed is an error."""
    if says_error(text):
        return True
    parsed = read(text)
    return bool(parsed) and value_is_error(parsed.value)


_ERROR_WORDS = ("error", "errors", "message", "msg", "detail", "reason", "error_description")


def error_words(value, max_chars):
    """What the source itself said went wrong, short enough to keep next to an outline."""
    words = []
    for node in envelope_objects(value):
        for key in _ERROR_WORDS:
            if not is_blank(node.get(key)) and node[key] not in words:
                words.append(node[key])
    text = "; ".join(word if isinstance(word, str) else dump(outline(word, max_chars)) for word in words)
    return text[:max_chars]


# What sources call their paging marks, compared without case, "-" and "_".
_MARKS = {
    "total": ("totalcount", "totalentries", "totalrecords", "totalitems", "total"),
    "total_pages": ("totalpages", "pagecount", "pages"),
    "page": ("currentpage", "pagenumber", "page"),
    "cursor": ("nextcursor", "nextpagetoken", "endcursor", "after"),
    "has_more": ("hasmore", "hasnext", "hasnextpage"),
}


MARK_NAMES = {name for names in _MARKS.values() for name in names}


def plain_name(name):
    return re.sub(r"[-_]", "", str(name)).lower()


def as_count(value):
    """A whole number from 1, "1" or 1.0; None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and re.fullmatch(r"\s*\d{1,15}\s*", value):
        return int(value)
    if isinstance(value, (int, float)) and value >= 0 and value == int(value):
        return int(value)
    return None


def page_marks(value):
    """What the source says about paging, looking up to two objects deep in the envelope."""
    seen = {}
    level = [value] if isinstance(value, dict) else []
    for _ in range(3):  # imposed: the envelope and two levels inside it
        for node in level:
            for key, child in node.items():
                seen.setdefault(plain_name(key), []).append(child)
        level = [child for node in level for child in node.values() if isinstance(child, dict)]
    marks = {}
    for mark, names in _MARKS.items():
        for found in (value for name in names for value in seen.get(name, ())):
            if mark == "has_more":
                found = found if isinstance(found, bool) else None
            elif mark == "cursor":
                found = found if isinstance(found, (str, int)) and not isinstance(found, bool) else None
                found = None if found == "" else found
            else:
                found = as_count(found)
            if found is not None:
                marks[mark] = found
                break
    return marks
