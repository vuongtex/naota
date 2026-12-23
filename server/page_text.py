"""Turn a web page into text, and text into the lines NAOTA stores.

Both the line breaking and the stored form are a contract with data already on
customers' machines: a different split would report every watched page as changed.
"""
import html as _entities
import re

LINE_CHARS = 300      # imposed: longest stored line
PAGE_LINES = 1500     # imposed: most stored lines
TITLE_CHARS = 300

BREAKS = frozenset(
    "article blockquote br button dd div dt footer h1 h2 h3 h4 h5 h6 header label li ol"
    " option p pre section table td th tr ul".split())
HIDDEN = frozenset("head iframe noscript script style svg template".split())

_NAME = re.compile(r"[a-zA-Z][^\t\n\r\f />]*")
_ATTR = re.compile(r"=\s*([\"'])|>")
_RAW_END = {t: re.compile(rf"</{t}(?=[\s/>])", re.I | re.A) for t in ("script", "style", "title")}
_LONG_CHARREF = re.compile(r"&#0*([0-9]{8})[0-9]*")


def _decode(text):
    if "&" not in text:
        return text
    # A number with thousands of digits makes html.unescape raise.
    return _entities.unescape(_LONG_CHARREF.sub(r"&#\1", text))


class _Scanner:
    """One left-to-right pass. Every search that fails is remembered, so a hostile
    page cannot force the same scan to the end twice."""

    def __init__(self, page):
        self.page = page
        self.missing = set()
        self.last_quote = {q: page.rfind(q) for q in "\"'"}
        self.trust_quotes = True

    def after(self, marker, pos):
        """Index just past the next marker, or -1."""
        if marker in self.missing:
            return -1
        at = self.page.find(marker, pos)
        if at < 0:
            self.missing.add(marker)
            return -1
        return at + len(marker)

    def tag_end(self, pos):
        """Index just past the '>' closing a tag, skipping quoted attribute values."""
        at = pos
        while self.trust_quotes:
            m = _ATTR.search(self.page, at)
            if m is None:
                self.trust_quotes = False
            elif m.group() == ">":
                return m.end()
            elif self.last_quote[m.group(1)] < m.end():
                at = m.end()          # a quote that never closes is an ordinary character
            else:
                at = self.page.find(m.group(1), m.end()) + 1
        return self.after(">", pos)

    def raw_end(self, tag, pos):
        """Where the closing tag of a raw element starts, or -1."""
        if tag in self.missing:
            return -1
        m = _RAW_END[tag].search(self.page, pos)
        if m is None:
            self.missing.add(tag)
            return -1
        return m.start()


def read_page(page):
    """(title, text) of an HTML page. Line breaks in the text are what the eye sees."""
    page = page or ""
    if "<" not in page:
        return "", page
    # A page that opens head and never leaves it would otherwise read as empty.
    hidden = HIDDEN if re.search(r"</head|<body", page, re.I) else HIDDEN - {"head"}
    scan, out, inside, title, pos, size = _Scanner(page), [], [], "", 0, len(page)
    in_open_head = False              # past a head that never ends and so is not hidden
    while pos < size:
        lt = page.find("<", pos)
        if lt < 0:
            lt = size
        if lt > pos and not inside:
            out.append(_decode(page[pos:lt]))
        if lt == size:
            break
        closing = page.startswith("/", lt + 1)
        name = _NAME.match(page, lt + 1 + closing)
        if name is None:
            if page.startswith("<!--", lt):
                pos = scan.after("-->", lt + 2)
            elif page.startswith("<![CDATA[", lt):
                pos = scan.after("]]>", lt)
            elif closing or page[lt + 1:lt + 2] in ("!", "?"):
                pos = scan.after(">", lt)
            else:                     # a bare "<" in running text
                if not inside:
                    out.append("<")
                pos = lt + 1
                continue
            if pos < 0:
                pos = scan.after(">", lt)
            if pos < 0:
                break
            continue
        tag = name.group().lower()
        end = scan.tag_end(name.end())
        if end < 0:                   # cut in the middle of a tag
            break
        pos = end
        empty = page[end - 2] == "/"
        if closing:
            if tag in inside:
                last = len(inside) - 1 - inside[::-1].index(tag)
                del inside[last:]
        elif tag == "title" and not empty and inside in ([], ["head"]):
            stop = scan.raw_end("title", end)
            if stop < 0:
                stop = page.find("<", end)
                stop = size if stop < 0 else stop
            words = _decode(page[end:stop])
            title = title or " ".join(words.split())
            if not inside and not in_open_head:
                out.append(words)     # stored pages without a head have their title as a line
            pos = stop
            continue
        elif tag in ("script", "style") and not empty:
            pos = scan.raw_end(tag, end)
            if pos < 0:
                break
            continue
        elif tag in hidden and not empty:
            inside.append(tag)
        elif tag == "body" and "head" in inside:
            inside.clear()            # the closing tag of head was forgotten
        elif tag == "head":
            in_open_head = not empty
        if tag in BREAKS and not inside:
            out.append("\n")
    return title[:TITLE_CHARS], "".join(out)


def stored_lines(text):
    """The lines of a page in the form kept on disk."""
    seen = {}
    for raw in (text or "").splitlines():
        line = " ".join(raw.split())[:LINE_CHARS]
        if line and line not in seen:
            seen[line] = None
            if len(seen) == PAGE_LINES:
                break
    return list(seen)
