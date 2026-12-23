"""Find string literals in source lines, and reduce a line to its canonical form.

White space inside a string literal is content; everywhere else it is layout.
A wrong guess here must lean towards "content", because that only costs a refusal.
"""
import re

QUOTES = str.maketrans({**{c: "'" for c in "\u2018\u2019\u201a\u201b\u2032"},
                         **{c: '"' for c in "\u201c\u201d\u201e\u201f\u2033"}})
_SIGNS = str.maketrans({**{c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"}, "\u2026": "..."})
CURLY = "\u2018\u2019\u201a\u201b\u2032\u201c\u201d\u201e\u201f\u2033"
_WS = re.compile(r"\s+")
_PIECE = re.compile(r"\w+|\s+|\.\.\.|.", re.S)
_CLOSE = {
    '"""': re.compile(r'\\.|"""', re.S), "'''": re.compile(r"\\.|'''", re.S),
    '"': re.compile(r'\\.|"', re.S), "'": re.compile(r"\\.|'", re.S),
    "`": re.compile(r"\\.|\$\{|`", re.S), "``": re.compile("`"),
}
# An apostrophe right after a word is a contraction (don't) unless the word is a prefix or keyword.
_OPENS_AFTER = re.compile(
    r"(?:^|\W)(?:[rbuft]|[rbft]{2}|return|case|in|of|print|echo|and|or|not|is|if|else|elif|import|from"
    r"|yield|await|throw|typeof|when|then|puts)$", re.I)
_REGEX_AFTER = re.compile(r"(?:^|[(,=:\[!&|?{};+*%~^>-]|\b(?:return|typeof|case|in|of))\s*$")
_BACK = 8       # characters looked at before a mark: the longest word above, its edge and a blank
_YAML_BLOCK = re.compile(r"(?:^|[:\-]|\s)\s*[|>][+-]?\d?[+-]?\s*(?:#.*)?$")


class Lang:
    """What the scanner must know about one family of files."""

    def __init__(self, line="", block=(), triple=False, tick="", span="", regex=False,
                 heredoc=False, yaml=False, prose=False):
        self.block, self.tick, self.span = block, tick, span
        self.heredoc, self.yaml, self.prose, self.regex = heredoc, yaml, prose, regex
        parts = ['"""', "'''"] if triple else []
        if regex:
            parts.append(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\[])+/\w*")
        parts += [re.escape(c) for c in ([line] if line else []) + list(block[:1])]
        parts += ['"', "'"] + (["`", r"[{}]"] if tick else [])
        if heredoc:
            parts.append(r"<<[-~]?\s*['\"]?[A-Za-z_]\w*")
        self.line = line
        self.code = re.compile("|".join(sorted(parts, key=lambda p: not p.startswith("<<"))))


def _family(names, **kw):
    lang = Lang(**kw)
    return {n: lang for n in names.split()}


_C = ("/*", "*/")
_LANGS = {
    **_family("js jsx ts tsx mjs cjs", line="//", block=_C, tick="`", regex=True),
    **_family("vue svelte html htm xml svg", block=("<!--", "-->"), tick="`", prose=True),
    **_family("go", line="//", block=_C, tick="``"),
    **_family("java kt kts swift scala dart groovy cs c h cc cpp hpp css scss less proto", line="//", block=_C,
              triple=True),
    **_family("rs", line="//", block=_C, span='"'),
    **_family("php", line="//", block=_C, span="'\"", heredoc=True),
    **_family("py pyi pyw toml r tf ini cfg conf env", line="#", triple=True),
    **_family("yaml yml", line="#", yaml=True),
    **_family("jl ex exs", line="#", triple=True, span='"'),
    **_family("sh bash zsh rb pl", line="#", span="'\"", heredoc=True),
    **_family("sql lua", line="--", block=_C, span="'\""),
    **_family("md markdown txt rst csv tsv log", prose=True),
    **_family("json jsonl", line=""),
}
_DEFAULT = Lang(triple=True, tick="`")


def lang_for(name):
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base.startswith(".env"):
        return _LANGS["env"]
    return _LANGS.get(base.rpartition(".")[2], _DEFAULT)


def in_string(state):
    return bool(state) and state[-1] not in ("*", "{")


def _indent_len(line):
    return len(line) - len(line.lstrip())


def spans(line, state, lang):
    """Return (string spans of this line, state after it). A state is a tuple, () is plain code."""
    out, i, n, pending = [], 0, len(line), None
    begin = 0 if in_string(state) else None
    if state and state[-1][0] == "<":
        return ([], state[:-1]) if line.strip().rstrip(";") == state[-1][1:] else ([(0, n)], state)
    if state and state[-1][0] == "|":
        if not line.strip() or _indent_len(line) > int(state[-1][1:]):
            return [(0, n)], state
        state, begin = state[:-1], None
    while True:
        top = state[-1] if state else ""
        if top == "*":
            j = line.find(lang.block[1], i)
            if j < 0:
                break
            i, state = j + len(lang.block[1]), state[:-1]
        elif top in _CLOSE:
            end = next((m for m in _CLOSE[top].finditer(line, i) if m.group()[0] != "\\"), None)
            if end is None:
                out.append((begin, n))
                carries = (n - len(line.rstrip("\\"))) % 2
                if top in ('"', "'") and top not in lang.span and not carries:
                    state = state[:-1]
                break
            out.append((begin, end.end()))
            i, begin = end.end(), None
            state = state + ("{",) if end.group() == "${" else state[:-1]
        else:
            m = lang.code.search(line, i)
            if not m:
                break
            tok, j = m.group(), m.start()
            i = m.end()
            if tok == lang.line:
                break
            if lang.block and tok == lang.block[0]:
                state += ("*",)
            elif tok[:2] == "<<":
                pending = "<" + re.search(r"\w+$", tok).group()
            elif tok == "{":
                state += ("{",) if state else ()
            elif tok == "}":
                state = state[:-1]
                begin = i if in_string(state) else None
            elif tok[0] == "/":
                if _REGEX_AFTER.search(line[max(0, j - _BACK):j]):
                    out.append((j, i))
                else:
                    i = j + 1
            elif tok == "'" and j and (line[j - 1].isalnum() or line[j - 1] == "_") \
                    and not _OPENS_AFTER.search(line[max(0, j - _BACK):j]):
                continue
            else:
                state, begin = state + (lang.tick if tok == "`" else tok,), j
    if pending:
        state += (pending,)
    if lang.yaml and not state and _YAML_BLOCK.search(line):
        state = ("|%d" % _indent_len(line),)
    return out, state


def _string_spans(flat, state, lang):
    """Spans seen from the real state joined with those of a fresh scan: a lost scan stays careful."""
    got, after = spans(flat, state, lang)
    if state:
        got = sorted(got + spans(flat, (), lang)[0])
        merged = []
        for a, b in got:
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        got = merged
    return got, after


def canon(line, state, lang):
    """Return (the line without its layout, state after it)."""
    flat = line.translate(QUOTES)
    if not state and not lang.yaml and not lang.code.search(flat):
        return " ".join(flat.split()).translate(_SIGNS), state
    got, after = _string_spans(flat, state, lang)
    out, pos = [], 0
    for a, b in got:
        out += [_WS.sub(" ", flat[pos:a]), flat[a:b]]
        pos = b
    out.append(_WS.sub(" ", flat[pos:]))
    if not (got and got[0][0] == 0):
        out[0] = out[0].lstrip()
        if not out[0] and len(out) == 1:
            return ("\x02" if in_string(state) else ""), after
    if not (got and got[-1][1] == len(flat)):
        out[-1] = out[-1].rstrip()
    return ("\x02" if in_string(state) else "") + "".join(out).translate(_SIGNS), after


def pieces(line, state, lang):
    """Return [(canonical text, text as written, is it white space, is it inside a string)]."""
    flat = line.translate(QUOTES)
    got, _ = _string_spans(flat, state, lang)
    out, k = [], 0
    for m in _PIECE.finditer(line):
        a, raw = m.start(), m.group()
        while k < len(got) and got[k][1] <= a:
            k += 1
        # A run of white space can start outside a string but never crosses its opening quote.
        inside = k < len(got) and got[k][0] <= a
        space = raw.isspace()
        text = raw if space and inside else " " if space else raw.translate(QUOTES).translate(_SIGNS)
        if space and not inside and (a == 0 or m.end() == len(line)):
            text = ""
        out.append((text, raw, space, inside))
    return out
